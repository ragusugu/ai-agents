"""Opt-in real database concurrency, approval and accepted-turn invariants."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import sys
import unittest
import uuid
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from production.bootstrap import read_env
from production.store import Store,Conflict,Cancelled
from identity import Principal,AccessError
from model import DeskError


class JobState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit real PostgreSQL job integration gate.')
        cls.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        api=read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL']
        worker=read_env(ROOT/'.desk/c15/worker.env')['DESK_WORKER_DATABASE_URL']
        self.api=Store(api);self.worker=Store(worker,worker_dsn=worker)
        self.addCleanup(self.api.close);self.addCleanup(self.worker.close)
        self.p=Principal(user='jobs-'+uuid.uuid4().hex,tenant=str(uuid.uuid4()),scopes=frozenset({'chat','jobs:create'}))
        self.manager=replace(self.p,user='manager-'+uuid.uuid4().hex,scopes=frozenset({'approvals:write','jobs:read:any'}))
        self.other=replace(self.manager,tenant=str(uuid.uuid4()))
        with psycopg.connect(self.admin,autocommit=True) as c:
            for p in [self.p,self.manager,self.other]:c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(p.tenant,p.user,list(p.scopes)))

    def test_atomic_auto_session_chat_admission_and_replay(self):
        def submit(_):return self.api.submit_chat(self.p,'Synthetic question.',None,'one')['id']
        with ThreadPoolExecutor(max_workers=10) as pool:ids=list(pool.map(submit,range(10)))
        self.assertEqual(len(set(ids)),1)
        with self.api.tx(self.p) as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM sugan_sessions').fetchone()['n'],1)
        with self.assertRaises(Conflict):self.api.submit_chat(self.p,'Different question.',None,'one')
        with self.assertRaises(Conflict):self.api.submit_chat(self.p,'Synthetic question.',None,'one','stream')

    def test_concurrent_workers_serialize_same_session_without_blocking_others(self):
        session=str(self.api.session(self.p)['id'])
        first=self.api.submit_chat(self.p,'first',session,'one')
        second=self.api.submit_chat(self.p,'second',session,'two')
        third=self.api.submit_chat(self.p,'third',None,'three')
        with ThreadPoolExecutor(max_workers=2) as pool:
            claimed=list(pool.map(lambda n:self.worker.claim('worker-'+str(n),3,self.p.tenant),range(2)))
        actual={r['id'] for r in claimed if r}
        self.assertIn(first['id'],actual);self.assertIn(third['id'],actual);self.assertNotIn(second['id'],actual)
        owner=next(r for r in claimed if r['id']==first['id'])
        self.worker.finish_chat(self.p,str(first['id']),session,'first','First accepted answer.',{},owner['lease_token'])
        next_job=self.worker.claim('worker-next',3,self.p.tenant)
        self.assertEqual(next_job['id'],second['id'])

    def test_cancellation_cannot_publish_an_accepted_turn(self):
        job=self.api.submit_chat(self.p,'question',None,'cancel','stream')
        claimed=self.worker.claim('cancel-worker',3,self.p.tenant)
        self.api.cancel(self.p,str(job['id']))
        with self.assertRaises(Cancelled):
            self.worker.finish_chat(self.p,str(job['id']),job['payload']['session_id'],'question','Rejected draft',{},claimed['lease_token'])
        self.assertEqual(self.api.session(self.p,job['payload']['session_id'])['messages'],[])
        self.worker.finish(self.p,str(job['id']),{'accepted':False},claimed['lease_token'],status='cancelled')
        with self.assertRaises(Conflict):
            self.worker.finish_chat(self.p,str(job['id']),job['payload']['session_id'],'question','Duplicate',{},claimed['lease_token'])

    def test_scoped_approval_edit_and_immutable_replay_requeue_owner(self):
        job=self.api.submit(self.p,'refund',{'fixture':True},'refund')
        claim=self.worker.claim('refund-worker',3,self.p.tenant)
        self.worker.suspend(self.p,str(job['id']),'request-one',{'amount':'6000.00','order_id':'MS-91001'},{'phase':'approval'},claim['lease_token'])
        self.assertIsNone(self.worker.claim('waiting-worker',3,self.p.tenant))
        with self.assertRaises(AccessError):self.api.approve(self.other,str(job['id']),'request-one','approve')
        with self.assertRaises(AccessError):self.api.approve(self.p,str(job['id']),'request-one','approve')
        with self.assertRaises(DeskError):self.api.approve(self.manager,str(job['id']),'request-one','edit','6000.01')
        decision=self.api.approve(self.manager,str(job['id']),'request-one','edit','450.25')
        self.assertEqual(self.api.approve(self.manager,str(job['id']),'request-one','edit','450.25'),decision)
        with self.assertRaises(Conflict):self.api.approve(self.manager,str(job['id']),'request-one','reject')
        resumed=self.worker.claim('resumed-worker',3,self.p.tenant)
        self.assertEqual(resumed['user_id'],self.p.user)
        self.assertEqual(self.worker.approval(self.p,str(job['id']),'request-one')['amount'],'450.25')


    def test_storage_budget_rejects_new_turn_without_deleting_accepted_history(self):
        identifier=str(self.api.session(self.p)['id'])
        self.api.save_turn(self.p,identifier,'Accepted first question.','Accepted first answer.')
        before=self.api.session(self.p,identifier)['messages']
        with self.assertRaises(DeskError):self.api.save_turn(self.p,identifier,'Next question.','x'*1_000_000)
        self.assertEqual(self.api.session(self.p,identifier)['messages'],before)


if __name__=='__main__':unittest.main()
