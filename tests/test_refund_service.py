"""Real PostgreSQL graph checkpoints/approvals/mock receipts and process death."""
from dataclasses import replace
from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
import uuid
from unittest.mock import patch
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from identity import Principal,AccessError
from model import DeskError
from production.bootstrap import read_env
from production.store import Store,j
from production.worker import Worker
from production.refund import Journal,execute
from service_configuration import Settings


class RefundService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit shared refund integration gate.')
        cls.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        self.settings=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),lease_seconds=2,provider_mode='scripted')
        self.api=Store(read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL']);self.addCleanup(self.api.close)
        self.worker=Worker(self.settings,tenant=str(uuid.uuid4()));self.addCleanup(self.worker.close)
        self.p=Principal(user='refund-'+uuid.uuid4().hex,tenant=self.worker.tenant,customer='SYNTHETIC-CUSTOMER',refund_account='SYNTHETIC-ACCOUNT',
            recipients=('customer@example.test',),domains=('example.test',),scopes=frozenset({'jobs:create','orders:read','documents:read','documents:write','refunds:request'}))
        self.manager=replace(self.p,user='manager-'+uuid.uuid4().hex,scopes=frozenset({'approvals:write','jobs:read:any'}))
        with psycopg.connect(self.admin,autocommit=True) as c:
            for p in [self.p,self.manager]:c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes,customer,refund_account,recipients,domains) VALUES(%s,%s,%s,%s,%s,%s,%s)',
                (p.tenant,p.user,list(p.scopes),p.customer,p.refund_account,list(p.recipients),list(p.domains)))
            c.execute('INSERT INTO sugan_orders(tenant_id,id,data) VALUES(%s,%s,%s)',(self.p.tenant,'MS-10422',j({'order_id':'MS-10422','customer':self.p.customer,'refund_account':self.p.refund_account,'total':'1000.00','currency':'INR','status':'Delivered'})))
        from naive_rag.local_embeddings import configured_embeddings
        text='Synthetic refund policy: eligible damaged goods require human approval and the original payment account. Never send email.'
        vector=configured_embeddings(offline=True).embed_documents([text])[0]
        self.api.put_document(self.p,'refund-policy.md',text,vector)
        self.guard=patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE'));self.guard.start();self.addCleanup(self.guard.stop)

    def submit(self,amount='600.00',key=None):
        return self.api.submit(self.p,'refund',{'request':'Refund damaged order MS-10422.','order_id':'MS-10422',
            'amount':amount,'currency':'INR','recipient':'customer@example.test'},key or uuid.uuid4().hex)

    def pending(self,job):
        self.assertTrue(self.worker.run_once())
        row=self.api.job(self.p,str(job['id']));self.assertEqual(row['status'],'waiting_approval',row)
        events=self.api.events(self.p,str(job['id']))
        pending=next(r['data'] for r in events if r['event']=='approval_required')
        return pending

    def effects(self,job):
        with self.api.tx(self.p) as c:return c.execute('SELECT kind,receipt FROM sugan_effects WHERE job_id=%s ORDER BY created_at',(job['id'],)).fetchall()

    def test_durable_edit_is_required_before_one_refund_and_one_unsent_notice(self):
        job=self.submit();started=time.monotonic();pending=self.pending(job)
        self.assertLess(time.monotonic()-started,10)
        self.assertEqual(self.effects(job),[])
        with self.assertRaises(AccessError):self.api.approve(self.p,str(job['id']),pending['request_id'],'approve')
        self.api.approve(self.manager,str(job['id']),pending['request_id'],'edit','450.25')
        self.worker.run_once()
        result=self.api.job(self.p,str(job['id']))
        self.assertEqual(result['status'],'complete',result)
        effects=self.effects(job);self.assertEqual([r['kind'] for r in effects],['refund','notification'])
        self.assertEqual(effects[0]['receipt']['amount'],'450.25')
        self.assertEqual(effects[1]['receipt']['refund_receipt'],effects[0]['receipt']['receipt'])
        self.assertTrue(all(r['receipt']['mock'] and not r['receipt']['sent'] for r in effects))
        self.assertFalse(self.worker.run_once());self.assertEqual(self.effects(job),effects)

    def test_reject_and_cross_tenant_decision_produce_no_effect(self):
        job=self.submit();pending=self.pending(job)
        with self.assertRaises(AccessError):self.api.approve(replace(self.manager,tenant=str(uuid.uuid4())),str(job['id']),pending['request_id'],'approve')
        self.api.approve(self.manager,str(job['id']),pending['request_id'],'reject')
        self.worker.run_once()
        row=self.api.job(self.p,str(job['id']))
        self.assertEqual(row['status'],'complete');self.assertEqual(row['result']['workflow']['status'],'rejected')
        self.assertEqual(self.effects(job),[])

    def test_cumulative_balance_and_notification_without_receipt_fail(self):
        first=self.submit('600.00');pending=self.pending(first)
        self.api.approve(self.manager,str(first['id']),pending['request_id'],'approve');self.worker.run_once()
        second=self.submit('600.00');pending=self.pending(second)
        self.api.approve(self.manager,str(second['id']),pending['request_id'],'approve');self.worker.run_once()
        self.assertEqual(self.api.job(self.p,str(second['id']))['status'],'failed')
        self.assertEqual(self.effects(second),[])
        with self.api.tx(self.p) as c:
            amounts=c.execute("SELECT receipt->>'amount' AS amount FROM sugan_effects WHERE kind='refund'").fetchall()
        self.assertEqual(sum((Decimal(r['amount']) for r in amounts),Decimal(0)),Decimal('600.00'))

    def test_notice_without_committed_refund_receipt_is_rejected(self):
        job=self.submit();pending=self.pending(job)
        self.api.approve(self.manager,str(job['id']),pending['request_id'],'approve')
        claimed=self.worker.store.claim('notice-negative',30,self.p.tenant)
        journal=Journal(self.settings,self.worker.store,self.p,claimed)
        with self.assertRaisesRegex(DeskError,'matching local refund receipt'):
            journal.effect(job['id'].hex,'notification',{'order_id':'MS-10422','recipient':'customer@example.test',
                'amount':'600.00','currency':'INR','refund_receipt':'invented','subject':'Mock refund',
                'body':'Mock refund not issued; no real payment or email sent.'})
        self.assertEqual(self.effects(job),[])
        self.worker.store.finish(self.p,str(job['id']),{'negative_test':True},claimed['lease_token'],status='cancelled')

    def test_actual_process_exit_after_committed_refund_resumes_without_duplicate(self):
        job=self.submit();pending=self.pending(job)
        self.api.approve(self.manager,str(job['id']),pending['request_id'],'approve')
        result=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--crash-refund',self.p.tenant],
            cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
        self.assertEqual(result.returncode,73,result.stdout.decode('utf-8',errors='replace')[-3000:])
        self.assertEqual([r['kind'] for r in self.effects(job)],['refund'])
        time.sleep(2.1)  # Only the owned two-second lease is allowed to expire.
        fresh=Worker(self.settings,tenant=self.p.tenant)
        try:self.assertTrue(fresh.run_once())
        finally:fresh.close()
        row=self.api.job(self.p,str(job['id']))
        self.assertEqual(row['status'],'complete',row)
        effects=self.effects(job)
        self.assertEqual([r['kind'] for r in effects],['refund','notification'])
        self.assertEqual(len({r['receipt']['receipt'] for r in effects}),2)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--crash-refund':
        settings=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),lease_seconds=2,provider_mode='scripted')
        with patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE')):
            worker=Worker(settings,tenant=sys.argv[2])
            worker.handlers['refund']=lambda p,job,lost:execute(settings,worker.store,p,job,after_refund=lambda receipt:os._exit(73))
            try:worker.run_once()
            finally:worker.close()
        raise SystemExit(74)
    unittest.main()
