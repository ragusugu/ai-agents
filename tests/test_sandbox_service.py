"""Actual hosted ask gate, Docker execution, PG native replay and self-verification."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import unittest
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
import test_agent_service as support
from evaluation.offline import native_events
from production.bootstrap import read_env
from production.worker import Worker
from production.context import PostgresArtifacts
from production.extraction import read_artifact

IMAGE='sha256:1284ed9f6807edb3fb05db99bce501971395b964ea445bc6d19d4eb5712ffeb6'
DOCKER=str(Path.home()/'Programs/DockerDesktop/resources/bin/docker.exe')


class SandboxService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit real local sandbox gate.')
    def setUp(self):
        self.stack=support.AgentService();self.stack.setUp();self.addCleanup(self.stack.doCleanups)
        self.p=replace(self.stack.p,scopes=self.stack.p.scopes|{'sandbox:run','approvals:write'},recipients=('customer@example.test',),domains=('example.test',))
        self.stack.p=self.p
        with psycopg.connect(read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL'],autocommit=True) as c:
            c.execute('UPDATE sugan_memberships SET scopes=%s,recipients=%s,domains=%s WHERE tenant_id=%s AND user_id=%s',
                (list(self.p.scopes),list(self.p.recipients),list(self.p.domains),self.p.tenant,self.p.user))
        self.stack.worker.settings=replace(self.stack.worker.settings,sandbox_image=IMAGE,docker_executable=DOCKER)
        self.payloads=[]
    def controlled(self,steps):
        def stream(payload):
            self.stack.backend.calls+=1;self.payloads.append(payload)
            value=steps[self.stack.backend.calls-1]
            events=native_events(value) if isinstance(value,str) else native_events(call=value)
            if not isinstance(value,str):events[1]['contentBlockStart']['start']['toolUse']['toolUseId']='sandbox-native-'+str(self.stack.backend.calls)
            return iter(events)
        self.stack.backend.stream=stream
    def approve(self,job):
        row=self.stack.api_store.job(self.p,job)
        self.assertEqual(row['status'],'waiting_approval',row)
        self.assertEqual(self.stack.api_store.session(self.p,str(row['payload']['session_id']))['messages'],[])
        waiting=next(r['data'] for r in self.stack.api_store.events(self.p,job) if r['event']=='approval_required')
        self.assertEqual(waiting['kind'],'sandbox_operation')
        blocked=self.stack.client.post('/v1/jobs',headers={'Idempotency-Key':'during-wait'},json={'kind':'chat',
            'payload':{'message':'Must not race the suspended conversation.','session_id':str(row['payload']['session_id'])}})
        self.assertEqual(blocked.status_code,409)
        response=self.stack.client.post('/v1/jobs/'+job+'/approvals',json={'request_id':waiting['request_id'],'action':'approve','amount':None})
        self.assertEqual(response.status_code,200,response.text)
        fresh=Worker(replace(self.stack.worker.settings,root=self.stack.root/'fresh-sandbox-worker'),tenant=self.p.tenant)
        self.addCleanup(fresh.close);self.assertTrue(fresh.run_once())
        result=self.stack.api_store.job(self.p,job);self.assertEqual(result['status'],'complete',result)
        return fresh,result
    def test_actual_no_network_one_work_mount_approval_resume_and_validator(self):
        code="""import json,socket,pathlib
network=False
try:
 s=socket.create_connection(('1.1.1.1',443),timeout=1);s.close();network=True
except OSError:pass
result={'cwd':str(pathlib.Path.cwd()),'network':network,'outside':pathlib.Path('/work/../host-sentinel.txt').exists()}
pathlib.Path('isolation.json').write_text(json.dumps(result))
print(json.dumps(result))
"""
        self.controlled([{'name':'sandbox_run','input':{'code':code}},{'name':'harness_verify','input':{}},'Sandbox isolation checked; no network or external action occurred.'])
        job=self.stack.submit('Run Python code to check sandbox isolation.','sandbox-isolation')
        self.stack.worker.run_once();self.assertEqual(self.stack.backend.calls,1)
        current=self.stack.api_store.job(self.p,job)
        with self.stack.worker.store.tx(self.p) as c:
            events=[r['data'] for r in c.execute('SELECT data FROM sugan_harness_events WHERE job_id=%s ORDER BY sequence',(job,)).fetchall()]
        self.assertFalse(any(r['event']=='sandbox_started' for r in events))
        fresh,row=self.approve(job)
        self.assertEqual(self.stack.backend.calls,3,'Native approved call must replay without another selection request.')
        artifacts=PostgresArtifacts(fresh.store,self.p,job)
        files=read_artifact(artifacts,row['checkpoint']['sandbox_files'])['files']
        import base64
        result=json.loads(base64.b64decode(files['isolation.json']))
        self.assertEqual(result,{'cwd':'/work','network':False,'outside':False})
        with fresh.store.tx(self.p) as c:
            events=[r['data'] for r in c.execute('SELECT data FROM sugan_harness_events WHERE job_id=%s ORDER BY sequence',(job,)).fetchall()]
        self.assertTrue(any(r['event']=='self_verified' and r['passed'] for r in events))
        self.assertTrue(any(r['event']=='pre_finish_verified' for r in events))
        self.assertEqual(sum(r['event']=='sandbox_started' for r in events),1)
        self.assertEqual(len(self.stack.api_store.session(self.p,str(row['payload']['session_id']))['messages']),2)
    def test_discovered_folder_skill_actual_docker_draft_and_source_validator(self):
        self.controlled([{'name':'skill_load','input':{'name':'delay-apology'}},
            {'name':'skill_run','input':{'name':'delay-apology','arguments':{'order_id':'MS-10422','recipient':'customer@example.test','body':'MS-10422 is delayed. This is an unsent local draft.'}}},
            {'name':'harness_verify','input':{}},'Created a verified local draft for MS-10422; it was not sent.'])
        job=self.stack.submit('Run the delay-apology skill for MS-10422.','sandbox-skill')
        self.stack.worker.run_once();self.assertEqual(self.stack.backend.calls,2)
        fresh,row=self.approve(job)
        self.assertEqual(self.stack.backend.calls,4)
        files=read_artifact(PostgresArtifacts(fresh.store,self.p,job),row['checkpoint']['sandbox_files'])['files']
        import base64
        draft=json.loads(base64.b64decode(files['draft-apology.json']))
        self.assertEqual(draft['order_id'],'MS-10422');self.assertEqual(draft['delivery'],'local draft only; not sent')
        with fresh.store.tx(self.p) as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM sugan_effects').fetchone()['n'],0)
            self.assertFalse(c.execute("SELECT has_table_privilege('sugan_worker','sugan_harness_events','DELETE') AS permitted").fetchone()['permitted'])


if __name__=='__main__':unittest.main()
