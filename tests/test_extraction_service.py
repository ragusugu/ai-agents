"""Real authenticated HTTP/shared C3 pipeline; scripted native responses only."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
import uuid
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
import test_agent_service as support
from production.bootstrap import read_env
from production.client import Client
from production.extraction import execute
from production.worker import Worker
from challenge3_structured_output.grounding import candidate_fields,source_segments

EMAIL='Subject: Quotation\n\nQuote 7 units of ZX-49, steel clips. Do not place an order.\nThanks,\nLee Vale\nAcme Works'
VALUE=dict(customer='Acme Works',intent='other',line_items=[dict(sku='ZX-49',description='steel clips',quantity=7,unit='units')],requested_date=None,urgency=None,confidence=.8)


class ExtractionService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit actual HTTP/PG extraction gate.')
    def setUp(self):
        self.stack=support.AgentService();self.stack.setUp();self.addCleanup(self.stack.doCleanups)
        self.p=replace(self.stack.p,scopes=self.stack.p.scopes|{'extraction:run'})
        self.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('UPDATE sugan_memberships SET scopes=%s WHERE tenant_id=%s AND user_id=%s',(list(self.p.scopes),self.p.tenant,self.p.user))
        self.stack.p=self.p
        self.calls=[]
        def converse(payload):
            self.calls.append(payload)
            envelope=json.loads(payload['messages'][0]['content'][0]['text'])
            if 'candidate' in envelope:
                value={'verdict':'pass','field_checks':[{'path':path,'verdict':'supported','source_quotes':[envelope['email']],'explanation':'Scripted transport fixture, not semantic quality evidence'} for path in candidate_fields(envelope['candidate'])],
                    'source_checks':[{'segment':i,'verdict':'covered','candidate_paths':['/intent'],'explanation':'Scripted transport fixture'} for i,_ in enumerate(source_segments(envelope['email']))]}
            else:value=VALUE
            return {'output':{'message':{'role':'assistant','content':[{'text':json.dumps(value)}]}},'stopReason':'end_turn','usage':{'inputTokens':20,'outputTokens':30}}
        self.stack.backend.converse=converse
    def payload(self,count):
        files=[]
        for i in range(count):
            text='Synthetic fixture '+str(i)+'\n'+EMAIL
            files.append({'name':'mail-'+str(i)+'.txt','content':text,'sha256':hashlib.sha256(text.encode()).hexdigest()})
        return {'files':files,'max_tokens':1024}
    def submit(self,count):
        response=self.stack.client.post('/v1/jobs',headers={'Idempotency-Key':uuid.uuid4().hex},json={'kind':'extract','payload':self.payload(count)})
        self.assertEqual(response.status_code,202,response.text);return response.json()['job_id']
    def client(self):
        client=Client(str(self.stack.client.base_url).rstrip('/'),directory=self.stack.root/'download-state')
        self.addCleanup(client.close)
        client.set_local_token(self.stack.client.headers['authorization'][7:],__import__('time').time()+200)
        return client
    def test_all_sixteen_emails_validate_and_download_with_shared_schema_and_source_receipts(self):
        job=self.submit(16);self.stack.worker.run_once();row=self.stack.client.get('/v1/jobs/'+job).json()
        self.assertEqual(row['status'],'complete',row);self.assertEqual(row['result']['counts'],{'validated':16,'needs_review':0})
        self.assertEqual(len(self.calls),32);self.assertEqual(len(row['result']['records']),16)
        client=self.client()
        for name,ref in row['result']['records'].items():
            record=client.artifact(job,ref)
            self.assertEqual(record['data'],VALUE);self.assertEqual(set(record['data']),set(VALUE))
            self.assertEqual(record['source']['path'],name);self.assertEqual(record['verification']['errors'],[])
        self.assertTrue(all('outputConfig' in call for call in self.calls))
    def test_committed_email_survives_new_worker_root_without_repeating_gateway_calls(self):
        job=self.submit(2);worker=self.stack.worker
        claimed=worker.store.claim(worker.identity,45,self.p.tenant)
        class CheckpointStop(BaseException):pass
        def stop(name,record):raise CheckpointStop()
        with self.assertRaises(CheckpointStop):execute(worker.job_settings(self.p,claimed),worker.store,self.p,claimed,after_email=stop)
        self.assertEqual(len(self.calls),2)
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute("UPDATE sugan_queue SET lease_until=now()-interval '1second' WHERE job_id=%s",(job,))
        new=Worker(replace(worker.settings,root=self.stack.root/'fresh-worker'),tenant=self.p.tenant);self.addCleanup(new.close)
        self.assertTrue(new.run_once());row=self.stack.client.get('/v1/jobs/'+job).json()
        self.assertEqual(row['status'],'complete',row);self.assertEqual(len(self.calls),4)
        self.assertEqual(row['result']['counts']['validated'],2)

    def test_lost_admission_reply_recovers_exact_job_without_second_post(self):
        from unittest.mock import patch
        from model import DeskError
        client=self.client();original=client.request;posted=[]
        def lose_reply(method,path,**kwargs):
            result=original(method,path,**kwargs)
            if method=='POST' and path=='/v1/jobs':
                posted.append(result['job_id'])
                raise DeskError('Synthetic lost admission reply after committed server response.')
            return result
        with patch.object(client,'request',side_effect=lose_reply):
            with self.assertRaises(DeskError):client.submit_job('extract',self.payload(1))
        self.assertIn('pending_upload',client.state)
        with self.assertRaises(DeskError):client.new_session()
        recovered=client.recover_upload()
        self.assertEqual(recovered['job_id'],posted[0]);self.assertNotIn('pending_upload',client.state)
        self.assertEqual(len(posted),1);self.assertEqual(self.calls,[])
        self.stack.worker.run_once()
        self.assertEqual(client.job(recovered['job_id'])['status'],'complete')
        self.assertEqual(len(self.calls),2)
    def test_missing_extraction_permission_and_ambiguous_email_ids_fail_before_inference(self):
        self.p=replace(self.p,scopes=self.p.scopes-{'extraction:run'})
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute('UPDATE sugan_memberships SET scopes=%s WHERE tenant_id=%s AND user_id=%s',(list(self.p.scopes),self.p.tenant,self.p.user))
        denied=self.stack.client.post('/v1/jobs',headers={'Idempotency-Key':'denied'},json={'kind':'extract','payload':self.payload(1)})
        self.assertEqual(denied.status_code,403);self.assertEqual(self.calls,[])
        from production.contracts import ExtractRequest
        from pydantic import ValidationError
        payload=self.payload(2);payload['files'][1]['name']='MAIL-0.eml'
        with self.assertRaises(ValidationError):ExtractRequest.model_validate(payload)

    def test_terminal_structured_output_uploads_all_sources_and_exports_shared_results(self):
        import jwt
        import threading
        from test_terminal_product import TerminalProduct
        cli=TerminalProduct();cli.stack=self.stack;cli.origin=str(self.stack.client.base_url).rstrip('/')
        cli.state=self.stack.root/'terminal-extraction-state';cli.profiles=self.stack.root/'terminal-profiles.json'
        subject=jwt.decode(self.stack.client.headers['authorization'][7:],options={'verify_signature':False})['sub']
        cli.profiles.write_text(json.dumps({'endpoint':cli.origin,'profiles':{'owner':subject}}))
        stop=threading.Event();thread=threading.Thread(target=lambda:self.stack.worker.run(stop),daemon=True);thread.start()
        def close():stop.set();thread.join(timeout=10);self.assertFalse(thread.is_alive())
        self.addCleanup(close);cli.login()
        folder=self.stack.root/'client-emails';folder.mkdir();output=self.stack.root/'client-results'
        for item in self.payload(2)['files']:(folder/item['name']).write_text(item['content'],encoding='utf-8')
        result=cli.cli('chat','--client-state',str(cli.state),input='/structured-output "'+str(folder)+'" --output-dir "'+str(output)+'" --sample-size 1\n/exit\n')
        self.assertEqual(result.returncode,0,result.stdout)
        self.assertIn('Every selected email processed or reused · 2',result.stdout)
        self.assertEqual(result.stdout.count('"email": "mail-'),1,result.stdout)
        from challenge3_structured_output.extraction import read_run_history
        _,records=read_run_history(output)
        self.assertEqual(len(records),2);self.assertTrue(all(r['status']=='validated' for r in records))
        self.assertEqual({Path(r['source']['path']).parent for r in records},{folder})
        self.assertEqual(len(self.calls),4)


if __name__=='__main__':unittest.main()
