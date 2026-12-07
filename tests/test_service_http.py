"""Actual API -> PostgreSQL queue -> worker -> signed HTTP gateway -> SSE.

The gateway backend is explicitly scripted. These checks establish service,
identity, streaming and persistence behavior, not external model quality.
"""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch
import httpx
import jwt
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from gateway import ScriptedBackend
from identity import Principal
from production.bootstrap import read_env
from production.gateway_service import create_app as gateway_app
from production.api import create_app as api_app
from production.store import Store
from production.worker import Worker
from service_configuration import Settings
from service_support import HTTPServer


class DelayedBackend(ScriptedBackend):
    def __init__(self,release):super().__init__('sugan-scripted-http');self.release=release
    def stream(self,payload):
        original=super().stream(payload)
        def source():
            for event in original:
                yield event
                if 'contentBlockDelta' in event and not self.release.wait(timeout=15):
                    raise RuntimeError('Controlled response barrier expired.')
        return source()


class ServiceHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit actual C15 service integration gate.')
        cls.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original');self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        a=replace(Settings.load(ROOT/'.desk/c15/api.env'),root=root/'api')
        g=replace(Settings.load(ROOT/'.desk/c15/gateway.env',component='gateway'),root=root/'gateway')
        w=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),root=root/'worker',lease_seconds=3)
        self.api_store=Store(a.database_url);self.gateway_store=Store(g.database_url)
        self.addCleanup(self.api_store.close);self.addCleanup(self.gateway_store.close)
        self.subject='service-fixture-'+uuid.uuid4().hex;tenant=str(uuid.uuid4())
        user=hashlib.sha256((a.issuer+'|'+self.subject).encode()).hexdigest()
        self.p=Principal(user=user,tenant=tenant,scopes=frozenset({'chat','jobs:create'}))
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(tenant,user,list(self.p.scopes)))
        now=int(time.time())
        token=jwt.encode({'sub':self.subject,'iss':a.issuer,'aud':a.audience,'iat':now,'exp':now+300},a.local_auth_key,algorithm='HS256')
        self.headers={'Authorization':'Bearer '+token}
        self.release=threading.Event();self.release.set()
        self.backend=DelayedBackend(self.release)
        self.guard=patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE'));self.guard.start();self.addCleanup(self.guard.stop)
        profiles={k:['primary'] for k in ['chat','classify','extract','plan','eval']}
        self.gateway_server=HTTPServer(gateway_app(g,store=self.gateway_store,backends={'primary':self.backend},profiles=profiles))
        self.addCleanup(self.gateway_server.close)
        self.api_server=HTTPServer(api_app(a,store=self.api_store));self.addCleanup(self.api_server.close)
        self.client=httpx.Client(base_url=self.api_server.url,headers=self.headers,timeout=15,trust_env=False)
        self.addCleanup(self.client.close)
        self.worker=Worker(replace(w,gateway_url=self.gateway_server.url),tenant=tenant,plain_chat=True)
        self.stop=threading.Event();self.thread=threading.Thread(target=lambda:self.worker.run(self.stop),daemon=True)
        self.thread.start();self.addCleanup(self.stop_worker);self.addCleanup(self.release.set)

    def stop_worker(self):
        self.stop.set();self.thread.join(timeout=10);self.worker.close()
        self.assertFalse(self.thread.is_alive(),'Owned worker did not stop.')

    def wait(self,predicate,seconds=10):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            result=predicate()
            if result:return result
            time.sleep(.03)
        self.fail('Controlled service boundary did not arrive before deadline.')

    def job(self,identifier):return self.client.get('/v1/jobs/'+identifier).json()

    def test_actual_chat_sse_commits_only_valid_final_and_replays_idempotently(self):
        key=uuid.uuid4().hex
        with self.client.stream('POST','/v1/chat',headers={'Idempotency-Key':key},json={'message':'Synthetic greeting.'}) as reply:
            self.assertEqual(reply.status_code,200)
            job=reply.headers['x-desk-job'];session=reply.headers['x-desk-session'];lines=list(reply.iter_lines())
        self.assertIn('event: delta',lines);self.assertIn('event: final',lines)
        saved=self.client.get('/v1/sessions/'+session).json()['messages']
        self.assertEqual(len(saved),2);self.assertEqual(saved[0]['content'][0]['text'],'Synthetic greeting.')
        self.assertEqual(self.job(job)['status'],'complete')
        before=self.backend.calls
        again=self.client.post('/v1/chat',headers={'Idempotency-Key':key},json={'message':'Synthetic greeting.'})
        self.assertEqual(again.status_code,200);self.assertEqual(again.headers['x-desk-job'],job)
        self.assertEqual(self.backend.calls,before)
        self.assertEqual(len(self.client.get('/v1/sessions/'+session).json()['messages']),2)

    def test_disconnect_rejects_ordinary_chat_draft_without_saving_turn(self):
        self.release.clear()
        with self.client.stream('POST','/v1/chat',headers={'Idempotency-Key':uuid.uuid4().hex},json={'message':'Controlled partial draft.'}) as reply:
            job=reply.headers['x-desk-job'];session=reply.headers['x-desk-session']
            for line in reply.iter_lines():
                if line=='event: delta':break
        self.wait(lambda:self.api_store.job(self.p,job)['cancel_requested'])
        self.assertEqual(self.api_store.session(self.p,session)['messages'],[])
        self.release.set();self.wait(lambda:self.job(job)['status']=='cancelled')
        self.assertEqual(self.api_store.session(self.p,session)['messages'],[])

    def test_background_job_survives_stream_disconnect_and_reconnect_ids(self):
        self.release.clear()
        r=self.client.post('/v1/jobs',headers={'Idempotency-Key':uuid.uuid4().hex},json={
            'kind':'chat','payload':{'message':'Durable background greeting.'}})
        self.assertEqual(r.status_code,202);job=r.json()['job_id']
        with self.client.stream('GET','/v1/jobs/'+job+'/events') as reply:
            for line in reply.iter_lines():
                if line=='event: delta':break
        self.assertFalse(self.api_store.job(self.p,job)['cancel_requested'])
        self.release.set();self.wait(lambda:self.job(job)['status']=='complete')
        replay=self.client.get('/v1/jobs/'+job+'/events',headers={'Last-Event-ID':'1'})
        identifiers=[int(line[4:]) for line in replay.text.splitlines() if line.startswith('id: ')]
        self.assertTrue(identifiers);self.assertEqual(identifiers,sorted(set(identifiers)))
        self.assertTrue(all(n>1 for n in identifiers));self.assertIn('event: final',replay.text)

    def test_untrusted_identity_fields_and_missing_permission_are_rejected(self):
        before=self.backend.calls
        r=self.client.post('/v1/chat',headers={'Idempotency-Key':uuid.uuid4().hex},json={'message':'hello','tenant':'forged'})
        self.assertEqual(r.status_code,422)
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('UPDATE sugan_memberships SET scopes=%s WHERE tenant_id=%s AND user_id=%s',(['jobs:create'],self.p.tenant,self.p.user))
        r=self.client.post('/v1/chat',headers={'Idempotency-Key':uuid.uuid4().hex},json={'message':'hello'})
        self.assertEqual(r.status_code,403);self.assertEqual(self.backend.calls,before)


if __name__=='__main__':unittest.main()
