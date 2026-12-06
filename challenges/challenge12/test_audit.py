"""Focused C12 coverage, A2A, isolation, budget and partial-failure checks."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import Mock,patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from multi_agent.data import Corpus,Artifacts,check_pricing,pricing_payload
from multi_agent.models import Scripted,Kimi
from multi_agent.engine import Audit
from multi_agent.budget import Budget,MODEL
from multi_agent.conversation import dispatch
from model import DeskError


def fixture(root):
    root.mkdir();(root/'policies').mkdir();(root/'policies/approval.md').write_text('All refunds require explicit approval; missing approval facts are unknown.')
    (root/'catalog.csv').write_text('sku,unit_price\nMS-TEST-0200,10.00\n')
    c=sqlite3.connect(root/'orders.db')
    c.executescript('CREATE TABLE orders(order_id TEXT,customer TEXT,status TEXT,order_date TEXT,ship_date TEXT,delivered_date TEXT);CREATE TABLE order_items(order_id TEXT,line_id TEXT,sku TEXT,quantity INTEGER,unit_price REAL,line_total REAL);')
    for n in range(120):
        order=f'MS-{91000+n}';c.execute('INSERT INTO orders VALUES(?,?,?,?,?,?)',(order,'Synthetic Customer'+str(n%4),'Delivered','2025-07-01',None,'2025-07-03'))
        price='11.00' if n%20==0 else '10.00'
        c.execute('INSERT INTO order_items VALUES(?,?,?,?,?,?)',(order,'LINE-'+str(n),'MS-TEST-0200',1,price,price))
    c.commit();c.close();return Corpus(root,period='seed')


class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.corpus=fixture(self.root/'data')

    def test_complete_real_http_scoped_audit_and_verifier(self):
        audit=Audit(self.corpus,Scripted(),self.root/'audit',concurrency=3);r=audit.run()
        self.assertEqual(r['status'],'complete');self.assertEqual(r['orders_covered'],120)
        self.assertEqual(len(r['pricing']),6);self.assertEqual(r['a2a_requests'],3)
        self.assertTrue(r['verification']['passed']);self.assertEqual(r['verification']['sampled'],5)
        self.assertLessEqual(r['max_active'],3)

    def test_missing_or_duplicate_plan_rejected(self):
        class Bad(Scripted):
            def ask(self,role,value,worker,**kwargs):
                if role=='lead':return {'batches':[{'start':0,'count':50},{'start':0,'count':50}]},[]
                return super().ask(role,value,worker,**kwargs)
        with self.assertRaises(DeskError):Audit(self.corpus,Bad(),self.root/'bad').run()

    def test_partial_failure_preserves_coverage(self):
        class Fail(Scripted):
            def ask(self,role,value,worker,**kwargs):
                if worker=='policy-1':raise TimeoutError('injected bounded worker timeout')
                return super().ask(role,value,worker,**kwargs)
        r=Audit(self.corpus,Fail(),self.root/'partial').run()
        self.assertEqual(r['status'],'partial');self.assertEqual(r['orders_covered'],70)
        self.assertEqual(r['failures'][0]['worker'],'policy-1')

    def test_concurrent_worker_ceiling_and_real_overlap(self):
        class Delay(Scripted):
            def ask(self,role,value,worker,**kwargs):
                if role in {'pricing','policy'}:time.sleep(.1)
                return super().ask(role,value,worker,**kwargs)
        r=Audit(self.corpus,Delay(),self.root/'overlap',concurrency=2).run()
        self.assertEqual(r['max_active'],2)

    def test_artefact_hash_and_path_guards(self):
        a=Artifacts(self.root/'art');ref=a.put({'safe':True});self.assertEqual(a.get(ref),{'safe':True})
        with self.assertRaises(DeskError):a.get({'handle':'../outside','sha256':'0'*64})
        (a.root/(ref['handle']+'.json')).write_text('{}')
        with self.assertRaises(DeskError):a.get(ref)

    def test_source_mutation_and_false_finding_rejected(self):
        batch=self.corpus.batch(0,50)
        with self.assertRaises(DeskError):check_pricing({'pricing':[{'order_id':'MS-91001','line_id':'LINE-1','sku':'MS-TEST-0200','charged_price':'11.00','catalog_price':'10.00'}]},batch)
        (self.root/'data/catalog.csv').write_text('sku,unit_price\nMS-TEST-0200,99\n')
        with self.assertRaises(DeskError):self.corpus.unchanged()

    def test_quarter_filter_does_not_relabel_seed(self):
        with self.assertRaises(DeskError):Corpus(self.root/'data',period='2026-Q3')
        self.assertEqual(len(Corpus(self.root/'data',period='2025-Q3').orders),120)

    def test_single_context_baseline_complete(self):
        r=Audit(self.corpus,Scripted(),self.root/'single').run(mode='single')
        self.assertEqual(r['status'],'complete');self.assertEqual(len(r['pricing']),6);self.assertEqual(r['a2a_requests'],0)

    def test_conversation_dispatch_and_status_no_reexecution(self):
        model=Scripted();first=dispatch({'input':{'period':'seed'}},'Audit all historical seed orders.',{},corpus=self.corpus,model=model,root=self.root/'chat')
        run=next((self.root/'chat').iterdir()).name
        with patch.object(model,'ask',side_effect=AssertionError('no repeat')):
            saved=dispatch({'input':{'operation':'status','run':run}},'Show audit status',{},model=model,root=self.root/'chat')
        self.assertEqual(saved['provider_requests'],0);self.assertIn('120/120',saved['text'])

    def test_budget_worker_run_and_uncertainty(self):
        b=Budget(self.root/'budget.sqlite3','r',max_requests=1,max_usd='1')
        p={'modelId':MODEL,'messages':[],'inferenceConfig':{'maxTokens':2048}}
        identifier=b.reserve('worker',p);b.settle(identifier,{'inputTokens':10,'outputTokens':5,'cacheReadInputTokens':20},.1)
        self.assertEqual(b.summary()['usage']['cacheReadInputTokens'],20)
        with self.assertRaises(DeskError):b.reserve('worker',p)
        worker=Budget(self.root/'worker-limit.sqlite3','r')
        large=p|{'messages':[{'role':'user','content':[{'text':'x'*62000}]}]}
        with self.assertRaises(DeskError):worker.reserve('one',large)
        b=Budget(self.root/'uncertain.sqlite3','r');identifier=b.reserve('one',p);b.fail(identifier)
        with self.assertRaises(DeskError):b.reserve('two',p)

    def test_pending_reservations_charge_concurrent_token_budget(self):
        path=self.root/'pending-budget.sqlite3'
        first=Budget(path,'r',max_tokens=3000,max_usd='1')
        second=Budget(path,'r',max_tokens=3000,max_usd='1')
        payload={'modelId':MODEL,'messages':[],'inferenceConfig':{'maxTokens':32}}
        reserved=first.reserve('pricing-0',payload)
        with self.assertRaises(DeskError):
            second.reserve('policy-0',payload)
        first.settle(reserved,{'inputTokens':10,'outputTokens':5},.1)
        second.reserve('policy-0',payload)  # Settled actual usage releases unused reservation.

    def test_pending_reservations_charge_worker_context_ceiling(self):
        budget=Budget(self.root/'worker-pending.sqlite3','r',max_tokens=200000,max_usd='2')
        payload={'modelId':MODEL,'messages':[{'role':'user','content':[{'text':'x'*32000}]}],
                 'inferenceConfig':{'maxTokens':32}}
        reserved=budget.reserve('pricing-0',payload)
        with self.assertRaises(DeskError):budget.reserve('pricing-0',payload)
        budget.settle(reserved,{'inputTokens':10,'outputTokens':5},.1)
        budget.reserve('pricing-0',payload)

    def test_relative_quarter_cannot_silently_use_seed(self):
        with self.assertRaises(DeskError):
            dispatch({'input':{'period':'seed'}},'Audit all orders from last quarter.',{},corpus=self.corpus,model=Scripted(),root=self.root/'quarter')

    def test_actual_model_adapter_has_only_assigned_read_and_report_tools(self):
        budget=Budget(self.root/'sdk.sqlite3','r');client=Mock();seen=[]
        def sdk(**payload):
            seen.append(deepcopy(payload));name=payload['toolConfig']['tools'][0]['toolSpec']['name']
            args={'handle':'assigned'} if name.startswith('read_') else {'pricing':[],'limitations':[]}
            return {'usage':{'inputTokens':10,'outputTokens':5},'stopReason':'tool_use','output':{'message':{'role':'assistant','content':[{'toolUse':{'toolUseId':'native-'+str(len(seen)),'name':name,'input':args}}]}}}
        client.converse.side_effect=sdk
        with patch('multi_agent.models.selected_account',return_value=SimpleNamespace(name='sugan',region='us-east-1',model=MODEL)):
            model=Kimi(budget,client=client);read=Mock(return_value={'lines':[]})
            result,_=model.ask('pricing',{'handle':'assigned'},'worker',read=read)
        self.assertEqual(result['pricing'],[]);read.assert_called_once()
        self.assertEqual([p['toolConfig']['tools'][0]['toolSpec']['name'] for p in seen],['read_pricing_batch','submit_report'])
        self.assertEqual(len(seen[0]['messages']),1)
        self.assertEqual(budget.summary()['provider_requests'],2)


if __name__=='__main__':unittest.main()
