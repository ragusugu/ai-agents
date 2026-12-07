"""Terminal request identity survives interruption, login and final-cursor replay."""
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
import uuid
from unittest.mock import patch
import httpx
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from model import DeskError
from production.client import Client
from production.terminal import load


class ClientRecovery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original');self.addCleanup(temp.cleanup)
        self.calls=[];self.job=str(uuid.uuid4());self.tenant=str(uuid.uuid4())
        def handler(request):
            self.calls.append((request.method,request.url.path))
            if request.url.path=='/v1/jobs/'+self.job:
                return httpx.Response(200,json={'job_id':self.job,'status':'complete','result':{'accepted':True,'text':'Stored accepted fixture.'}})
            return httpx.Response(200,content=b'',headers={'Content-Type':'text/event-stream'})
        http=httpx.Client(transport=httpx.MockTransport(handler));self.addCleanup(http.close)
        self.client=Client('http://127.0.0.1:8870',directory=temp.name,http=http);self.addCleanup(self.client.close)
        self.client.state.update(identity='fixture-owner',tenant=self.tenant,session_id=str(uuid.uuid4()),
            access_token='synthetic-local-token',expires_at=time.time()+300)

    def test_final_cursor_reconnect_uses_saved_status_without_second_post(self):
        self.client.state['pending']={'job_id':self.job,'after':99,'key':'fixture-key','message':'fixture','session_id':self.client.state['session_id']}
        self.client.persist();events=[]
        result=self.client.ask('',reconnect=True,on_event=lambda k,v:events.append((k,v)))
        self.assertEqual(result['data']['result']['text'],'Stored accepted fixture.')
        self.assertEqual(self.calls,[('GET','/v1/jobs/'+self.job)])
        self.assertNotIn('pending',self.client.state);self.assertEqual([k for k,v in events],['final'])
        self.assertNotIn('pending',self.client.private.load())

    def test_load_and_new_chat_preserve_uncertain_upload(self):
        pending={'key':'uncertain-upload','kind':'extract','sha256':'a'*64}
        self.client.state['pending_upload']=pending
        with patch('production.terminal.snapshot_path',side_effect=AssertionError('No file read before request guard')):
            with self.assertRaises(DeskError):load(self.client,'saved')
        with patch.object(self.client,'session',side_effect=AssertionError('No admission before request guard')):
            with self.assertRaises(DeskError):self.client.ask('another task')
        self.assertEqual(self.client.state['pending_upload'],pending);self.assertEqual(self.calls,[])

    def login_fixture(self,identity):
        cache=SimpleNamespace(serialize=lambda:'synthetic-cache')
        app=SimpleNamespace(initiate_device_flow=lambda **k:{'user_code':'FIXTURE','verification_uri':'https://microsoft.com/devicelogin'},
            acquire_token_by_device_flow=lambda flow:{'access_token':'synthetic-new-token','expires_in':300},
            get_accounts=lambda:[{'home_account_id':'fixture-account'}])
        me={'identity':identity,'memberships':[{'id':self.tenant,'name':'Synthetic tenant'}]}
        config={'interactive_login_ready':True,'issuer':'https://login.microsoftonline.com/'+str(uuid.uuid4())+'/v2.0',
            'public_client_id':str(uuid.uuid4()),'scope':'api://'+str(uuid.uuid4())+'/Desk.Access'}
        with patch.object(self.client,'public_config',return_value=config),patch.object(self.client,'_msal',return_value=(app,cache)),patch.object(self.client,'me',return_value=me):
            return self.client.login(display=lambda value:None)

    def test_same_identity_reauthentication_preserves_pending_request(self):
        pending={'job_id':self.job,'key':'saved-request','after':9}
        session=self.client.state['session_id'];self.client.state['pending']=pending;self.client.persist()
        self.login_fixture('fixture-owner')
        self.assertEqual(self.client.state['pending'],pending);self.assertEqual(self.client.state['session_id'],session)
        self.assertEqual(self.client.private.load()['pending'],pending)

    def test_other_identity_cannot_silently_discard_interrupted_request(self):
        self.client.state['pending']={'job_id':self.job,'key':'saved-request','after':9};self.client.persist()
        before=json.loads(json.dumps(self.client.state))
        with self.assertRaises(DeskError):self.login_fixture('another-owner')
        self.assertEqual(self.client.state,before);self.assertEqual(self.client.private.load()['pending'],before['pending'])


if __name__=='__main__':unittest.main()
