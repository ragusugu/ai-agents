"""Current Microsoft device URL and failed-login terminal route regressions.

OAuth token responses are fixtures; subprocesses must never create a provider.
"""
import contextlib,io,json,os,subprocess,sys,tempfile,unittest,uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import httpx
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from model import DeskError
from production.client import Client,device_verification_uri
from production import cli,terminal

ORIGIN='https://sugan-desk-c15.eastus.cloudapp.azure.com'

class DeviceLogin(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.folder=Path(folder.name)
        self.tenant=str(uuid.uuid4());self.identity='synthetic-owner'
        self.config={'interactive_login_ready':True,'issuer':'https://login.microsoftonline.com/'+str(uuid.uuid4())+'/v2.0',
                     'public_client_id':str(uuid.uuid4()),'scope':'api://'+str(uuid.uuid4())+'/Desk.Access'}
        self.me={'identity':self.identity,'memberships':[{'id':self.tenant,'name':'Synthetic tenant'}]}
        self.poll=Mock(return_value={'access_token':'synthetic-token-not-a-real-token','expires_in':300})
        self.app=SimpleNamespace(initiate_device_flow=Mock(return_value={'user_code':'SYNTHETIC','verification_uri':'https://login.microsoft.com/device'}),
            acquire_token_by_device_flow=self.poll,get_accounts=lambda:[{'home_account_id':'synthetic-account'}])
        def handle(request):
            if request.url.path=='/v1/client-config':return httpx.Response(200,json=self.config)
            self.assertEqual(request.url.path,'/v1/me')
            self.assertEqual(request.headers['authorization'],'Bearer synthetic-token-not-a-real-token')
            return httpx.Response(200,json=self.me)
        http=httpx.Client(transport=httpx.MockTransport(handle));self.addCleanup(http.close)
        self.client=Client(ORIGIN,directory=self.folder,http=http)
        self.cache=SimpleNamespace(serialize=lambda:'synthetic-refresh-cache')

    def test_current_microsoft_device_uri_completes_the_client_flow(self):
        displayed=[]
        with patch.object(self.client,'_msal',return_value=(self.app,self.cache)):
            result=self.client.login(display=displayed.append)
        self.assertEqual(result,self.me);self.poll.assert_called_once()
        self.assertIn('https://login.microsoft.com/device',displayed[0])
        self.assertNotIn('synthetic-token',displayed[0])
        self.assertEqual(self.client.private.load()['tenant'],self.tenant)

    def test_known_device_pages_are_exact_https_destinations(self):
        for uri in ('https://login.microsoft.com/device','https://microsoft.com/devicelogin','https://www.microsoft.com/devicelogin'):
            with self.subTest(uri=uri):self.assertEqual(device_verification_uri(uri),uri)
        for uri in ('http://login.microsoft.com/device','https://login.microsoft.com.attacker.test/device',
                    'https://attacker@login.microsoft.com/device','https://@login.microsoft.com/device','https://login.microsoft.com:8443/device',
                    'https://login.microsoft.com/device?token=synthetic','https://login.microsoft.com/device#synthetic',
                    'https://login.microsoft.com/other','https://microsoft.com/redirect',' https://login.microsoft.com/device',None):
            with self.subTest(uri=uri),self.assertRaises(DeskError):device_verification_uri(uri)

    def test_rejected_destination_never_polls_or_replaces_existing_private_state(self):
        self.client.state.update(identity='existing-owner',pending={'job_id':'existing-job'})
        self.client.persist();before=self.client.private.path.read_bytes()
        self.app.initiate_device_flow.return_value['verification_uri']='https://attacker.test/device'
        with patch.object(self.client,'_msal',return_value=(self.app,self.cache)),self.assertRaises(DeskError):self.client.login()
        self.poll.assert_not_called();self.assertEqual(self.client.private.path.read_bytes(),before)
        self.assertEqual(self.client.state['pending'],{'job_id':'existing-job'})

    def test_failed_login_retains_public_endpoint_and_followups_never_fall_back(self):
        args=SimpleNamespace(service_command='login',client_state=str(self.folder),local_profile=None)
        with patch.object(terminal,'client',return_value=self.client),patch.object(self.client,'login',side_effect=DeskError('Controlled sign-in failure')):
            with self.assertRaises(DeskError):cli.dispatch(args)
        self.assertEqual(terminal.configured_endpoint(SimpleNamespace(client_state=str(self.folder))),ORIGIN)
        self.assertFalse(self.client.private.path.exists())
        code="import sys;from unittest.mock import patch;patch('boto3.session.Session.client',side_effect=AssertionError('DIRECT_PROVIDER_FORBIDDEN')).start();import desk;raise SystemExit(desk.main(sys.argv[1:]))"
        env={k:v for k,v in os.environ.items() if not k.startswith('DESK_')};env.update(PYTHONPATH=str(ROOT/'src'),AWS_EC2_METADATA_DISABLED='true')
        for command in (['service','tenants'],['service','tenant',self.tenant],['chat']):
            with self.subTest(command=command):
                result=subprocess.run([sys.executable,'-B','-X','utf8','-c',code,*command,'--client-state',str(self.folder)],
                    cwd=ROOT,env=env,input='',capture_output=True,text=True,encoding='utf-8',timeout=30)
                output=result.stdout+result.stderr
                self.assertEqual(result.returncode,1,output)
                self.assertIn('Sign in with desk service login',output)
                self.assertNotIn('DIRECT_PROVIDER_FORBIDDEN',output)
                self.assertNotIn('Your customer-operations assistant',output)

    def test_offline_validator_rejects_external_connections_before_transport(self):
        import importlib.util,socket
        spec=importlib.util.spec_from_file_location('verify',ROOT/'ops/verify.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        original=Mock();guard=module.loopback_connect(original)
        sock=SimpleNamespace(family=socket.AF_INET)
        with self.assertRaises(AssertionError):guard(sock,('20.1.2.3',443))
        original.assert_not_called();guard(sock,('127.0.0.1',12345));original.assert_called_once()

    def test_chat_startup_recovers_confirmed_failed_job_without_posting(self):
        import time
        job=str(uuid.uuid4());calls=[]
        def handle(request):
            calls.append((request.method,request.url.path))
            if request.url.path=='/v1/me':return httpx.Response(200,json=self.me)
            if request.url.path=='/v1/client-config':return httpx.Response(200,json={'provider_mode':'foundry'})
            self.assertEqual(request.url.path,'/v1/jobs/'+job)
            return httpx.Response(200,json={'status':'failed','result':{'accepted':False,'message':'Synthetic rejected draft'}})
        with httpx.Client(transport=httpx.MockTransport(handle)) as http:
            c=Client(ORIGIN,directory=self.folder,http=http)
            c.state.update(access_token='synthetic-token',expires_at=time.time()+300,tenant=self.tenant,session_id='preserved-session',pending={'job_id':job,'after':7})
            c.persist();output=io.StringIO()
            with patch.object(terminal,'client',return_value=c),patch.object(terminal,'chat_reader',return_value=lambda _:'/exit'),contextlib.redirect_stdout(output):terminal.chat(SimpleNamespace())
            self.assertNotIn('pending',c.private.load());self.assertEqual(c.state['session_id'],'preserved-session')
            self.assertTrue(all(method=='GET' for method,path in calls));self.assertIn('Recovered previous failed request',output.getvalue())

    def test_minimal_environment_children_inherit_network_and_state_isolation(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('verify_child',ROOT/'ops/verify.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        bootstrap=self.folder/'guard';bootstrap.mkdir();state=self.folder/'isolated-state'
        (bootstrap/'sitecustomize.py').write_text(module.child_guard_source(),encoding='utf-8')
        code="import os,socket;from pathlib import Path;from production import terminal;assert socket.socket.connect.__module__=='sitecustomize';assert terminal.DEFAULT_STATE==Path(os.environ['DESK_VERIFY_STATE_DIR']);s=socket.socket();\ntry:s.connect(('20.1.2.3',443))\nexcept AssertionError:print('CHILD_NETWORK_DENIED_WITHOUT_DISPATCH')\nelse:raise AssertionError('Network guard missing')\nfinally:s.close()"
        env={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','PATH','TEMP','TMP') if k in os.environ}
        original=subprocess.Popen;guarded=module.isolated_popen(original,bootstrap,state)
        self.assertTrue(issubclass(guarded,original));self.assertIs(guarded[bytes].__origin__,guarded)
        with patch.object(subprocess,'Popen',guarded):
            result=subprocess.run([sys.executable,'-B','-X','utf8','-c',code],cwd=ROOT,env=env,capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr);self.assertIn('CHILD_NETWORK_DENIED_WITHOUT_DISPATCH',result.stdout)

if __name__=='__main__':unittest.main()
