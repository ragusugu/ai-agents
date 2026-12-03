"""Meaningful offline C11 graph/receipt/decision/restart regression tests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from durable_workflows.adapters import Business,ScriptedJudge,BedrockJudge
from durable_workflows.engine import Workflow,TransientStepError
from durable_workflows.store import Store
from durable_workflows.contracts import money
from model import DeskError
from harness.journal import Journal

FIXTURE=Path(__file__).with_name('fixture.json')
INPUTS=dict(request='Please refund this synthetic order.',order_id='MS-91001',customer='C11 Synthetic Customer',amount='600.00',currency='INR',recipient='local@example.invalid')


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.w=Workflow(self.root,Business(FIXTURE),ScriptedJudge())
        self.run=uuid.uuid4().hex

    def start(self,**changes):
        return self.w.invoke(self.run,**(INPUTS|changes))

    def approve(self,result,action='approve',amount=None):
        decision=self.w.decide(self.run,result['pending']['request_id'],action,'local-test-manager',amount)
        return self.w.invoke(self.run,decision=decision)

    def test_human_edit_and_exact_receipts(self):
        result=self.start()
        self.assertEqual(result['status'],'waiting_approval')
        self.assertEqual(self.w.store.effects(self.run),[])
        result=self.approve(result,'edit','450.25')
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['refund']['amount'],'450.25')
        self.assertEqual(result['notification']['refund_receipt'],result['refund']['receipt'])
        self.assertFalse(result['notification']['sent'])

    def test_auto_and_threshold_boundary(self):
        result=self.start(amount='499.99')
        self.assertEqual(result['status'],'complete')
        self.run=uuid.uuid4().hex
        self.assertEqual(self.start(amount='500')['status'],'waiting_approval')

    def test_rejection_has_no_effects(self):
        result=self.approve(self.start(),'reject')
        self.assertEqual(result['status'],'rejected')
        self.assertEqual(self.w.store.effects(self.run),[])

    def test_irrelevant_request_rejects(self):
        self.assertEqual(self.start(request='Tell me a joke')['status'],'rejected')
        self.assertEqual(self.w.store.effects(self.run),[])

    def test_money_guards(self):
        for value in [True,1.0,'NaN','Infinity','-1','0','1.001','1e2',' 1','9999999999999']:
            with self.subTest(value=value),self.assertRaises(DeskError):money(value)
        self.assertEqual(money('1.20'),'1.20')

    def test_customer_currency_and_ceiling_guards(self):
        for change in [dict(customer='someone else'),dict(currency='USD'),dict(amount='12000.01')]:
            self.run=uuid.uuid4().hex
            with self.subTest(change=change),self.assertRaises(DeskError):self.start(**change)

    def test_edited_ceiling_and_stale_decision(self):
        result=self.start()
        with self.assertRaises(DeskError):self.w.decide(self.run,result['pending']['request_id'],'edit','local','601')
        with self.assertRaises(DeskError):self.w.decide(self.run,'stale','approve','local')
        self.assertEqual(self.w.peek(self.run)['status'],'waiting_approval')

    def test_repeated_decision_and_resume_are_idempotent(self):
        result=self.start()
        a=self.w.decide(self.run,result['pending']['request_id'],'approve','local')
        b=self.w.decide(self.run,result['pending']['request_id'],'approve','local')
        self.assertEqual(a,b)
        with self.assertRaises(DeskError):self.w.decide(self.run,result['pending']['request_id'],'reject','local')
        final=self.w.invoke(self.run,decision=a)
        again=self.w.invoke(self.run)
        self.assertEqual(final['refund']['receipt'],again['refund']['receipt'])
        self.assertEqual(len(self.w.store.effects(self.run)),2)

    def test_unpersisted_model_approval_rejected(self):
        self.start()
        with self.assertRaises(DeskError):self.w.invoke(self.run,decision={'action':'approve','actor':'model','amount':None})
        self.assertEqual(self.w.store.effects(self.run),[])

    def test_snapshot_binding_change(self):
        self.start()
        changed=Workflow(self.root,Business(FIXTURE),ScriptedJudge(),threshold='501')
        with self.assertRaises(DeskError):changed.invoke(self.run)

    def test_parallel_checks_really_overlap(self):
        barrier=threading.Barrier(2,timeout=5)
        base=ScriptedJudge()
        def judge(node,value):
            if node in {'policy','fraud'}:barrier.wait()
            return base(node,value)
        judge.identity=base.identity
        self.w.judge=judge
        self.assertEqual(self.start()['status'],'waiting_approval')

    def test_bounded_evaluator_revision(self):
        self.w.judge=ScriptedJudge(revisions=2)
        result=self.start(amount='100')
        self.assertEqual(result['revisions'],2)
        self.assertEqual(result['status'],'complete')
        self.run=uuid.uuid4().hex
        self.w.judge=ScriptedJudge(revisions=3)
        with self.assertRaises(DeskError):self.start(amount='100')
        self.assertEqual([r['kind'] for r in self.w.store.effects(self.run)],['refund'])

    def test_safe_transient_retry_and_audit(self):
        base=ScriptedJudge();count=0
        def judge(node,value):
            nonlocal count
            if node=='classify':
                count+=1
                if count<3:raise TransientStepError('safe injected transient')
            return base(node,value)
        judge.identity=base.identity
        self.w.judge=judge
        self.start()
        self.assertEqual(count,3)
        errors=[e for e in self.w.store.timeline(self.run) if e['event']=='failed']
        self.assertEqual(len(errors),2)

    def test_crash_after_refund_commit_before_checkpoint(self):
        result=self.start()
        d=self.w.decide(self.run,result['pending']['request_id'],'approve','local')
        def crash(receipt):raise RuntimeError('injected process-equivalent receipt boundary')
        self.w.after_refund=crash
        with self.assertRaises(RuntimeError):self.w.invoke(self.run,decision=d)
        self.assertEqual(len(self.w.store.effects(self.run)),1)
        fresh=Workflow(self.root,Business(FIXTURE),ScriptedJudge())
        final=fresh.invoke(self.run)
        self.assertEqual(final['status'],'complete')
        self.assertEqual(len(fresh.store.effects(self.run)),2)

    def test_concurrent_worker_lock(self):
        self.start()
        lock=Journal(self.w.store.root/'locks',self.run)
        with lock.exclusive(),self.assertRaises(DeskError):self.w.invoke(self.run)

    def test_store_effect_conflicts_and_remaining_balance(self):
        payload=dict(order_id='MS-91001',customer='test',amount='80.00',currency='INR',ceiling='100.00',order_key='order')
        a=self.w.store.effect(self.run,'refund',payload)
        self.assertEqual(a,self.w.store.effect(self.run,'refund',payload))
        with self.assertRaises(DeskError):self.w.store.effect(self.run,'refund',payload|{'amount':'81.00'})
        with self.assertRaises(DeskError):self.w.store.effect(uuid.uuid4().hex,'refund',payload)
        with self.assertRaises(DeskError):self.w.store.effect(self.run,'notification',{'refund_receipt':'fake'})

    def test_unknown_provider_usage_blocks_restart(self):
        self.start()
        self.w.store.reserve_request(self.run)
        with self.assertRaises(DeskError):self.w.invoke(self.run)
        self.w.store.settle_request(self.run,{'inputTokens':10,'outputTokens':5,'cacheReadInputTokens':20,'cacheWriteInputTokens':30})
        with self.w.store.db() as db:
            self.assertEqual(db.execute('SELECT tokens FROM usage WHERE run=?',(self.run,)).fetchone()['tokens'],65)
        self.assertEqual(self.w.invoke(self.run)['status'],'waiting_approval')

    def test_ten_same_requests_same_phase_order(self):
        timelines=[]
        for n in range(10):
            self.run=uuid.uuid4().hex
            self.approve(self.start())
            rows=self.w.store.timeline(self.run)
            order=[r['node'] for r in rows if r['event']=='completed' and r['node'] not in {'policy','fraud'}]
            timelines.append(order)
            self.assertTrue(all(rows[i]['seq']<rows[i+1]['seq'] for i in range(len(rows)-1)))
        self.assertTrue(all(t==timelines[0] for t in timelines))
        self.assertEqual(timelines[0],['classify','fetch','compute','approval','refund','draft','critique','notify'])

    def test_new_process_approval_and_cli_timeline(self):
        def cli(*args):
            p=subprocess.run([sys.executable,'-X','utf8','src/desk.py','refund',*args,'--root',str(self.root),'--fixture',str(FIXTURE),'--scripted'],cwd=ROOT,text=True,capture_output=True,timeout=45)
            self.assertEqual(p.returncode,0,p.stderr+p.stdout)
            return json.loads(p.stdout)
        result=cli('start','--run',self.run,'--request',INPUTS['request'],'--order-id',INPUTS['order_id'],'--customer',INPUTS['customer'],'--amount','600','--currency','INR','--recipient',INPUTS['recipient'])
        cli('decide','--run',self.run,'--request-id',result['pending']['request_id'],'--decision','approve','--actor','local')
        self.assertEqual(cli('resume','--run',self.run)['status'],'complete')
        self.assertTrue(cli('timeline','--run',self.run)['timeline'])


if __name__=='__main__':unittest.main()
