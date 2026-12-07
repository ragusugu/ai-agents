"""Real tenant sources/A2A/checkpoints with explicitly scripted audit decisions."""
from dataclasses import replace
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
from identity import Principal
from model import DeskError
from multi_agent.models import Scripted
from production.audit import execute
from production.bootstrap import read_env
from production.store import Store,j
from production.worker import Worker
from service_configuration import Settings


class AuditService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit real durable audit gate.')
        cls.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        self.settings=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),lease_seconds=2,provider_mode='scripted')
        self.worker=Worker(self.settings,tenant=str(uuid.uuid4()));self.addCleanup(self.worker.close)
        self.api=Store(read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL']);self.addCleanup(self.api.close)
        self.p=Principal(user='audit-'+uuid.uuid4().hex,tenant=self.worker.tenant,
            scopes=frozenset({'jobs:create','orders:read','catalog:read','documents:read','documents:write'}))
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(self.p.tenant,self.p.user,list(self.p.scopes)))
            c.execute('INSERT INTO sugan_catalog(tenant_id,sku,data) VALUES(%s,%s,%s)',(self.p.tenant,'TEST-ITEM',j({'sku':'TEST-ITEM','unit_price':'450.25','unit':'kg'})))
            for n in range(120):
                identifier='MS-'+str(10000+n)
                data={'order_id':identifier,'customer':'Fixture customer','status':'Delivered','order_date':'2026-01-15',
                    'items':[{'line_id':'LINE-'+str(n),'sku':'TEST-ITEM','quantity':'1','unit':'kg',
                              'unit_price':'460.25' if n%30==0 else '450.25','line_total':'460.25' if n%30==0 else '450.25'}]}
                c.execute('INSERT INTO sugan_orders(tenant_id,id,data) VALUES(%s,%s,%s)',(self.p.tenant,identifier,j(data)))
        self.api.put_document(self.p,'shipping.md','Shipping dates that are absent remain unknown.',[1.0]+[0.0]*383)
        self.guard=patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE'));self.guard.start();self.addCleanup(self.guard.stop)

    def submit(self,period='seed'):return self.api.submit(self.p,'audit',{'period':period},uuid.uuid4().hex)

    def test_actual_tenant_source_join_and_all_batch_checkpoints(self):
        job=self.submit();self.worker.run_once();row=self.api.job(self.p,str(job['id']))
        self.assertEqual(row['status'],'complete',row)
        result=row['result'];self.assertEqual(result['orders_covered'],120)
        self.assertEqual({f['line_id'] for f in result['pricing']},{'LINE-0','LINE-30','LINE-60','LINE-90'})
        self.assertTrue(result['pricing_source_review']['passed']);self.assertEqual(result['provider_requests'],0)
        self.assertEqual(len(row['checkpoint']['audit_results']),6)
        self.assertGreater(result['a2a_requests'],0)

    def test_omitted_finding_fails_complete_source_review(self):
        class Omitting(Scripted):
            def ask(self,role,value,worker,**kwargs):
                report,history=super().ask(role,value,worker,**kwargs)
                if role=='pricing':report['pricing']=[r for r in report['pricing'] if r['line_id']!='LINE-0']
                return report,history
        job=self.submit();claimed=self.worker.store.claim('audit-omission',30,self.p.tenant)
        result=execute(self.settings,self.worker.store,self.p,claimed,model=Omitting())
        self.assertEqual(result['status'],'partial');self.assertTrue(result['verification']['passed'])
        self.assertFalse(result['pricing_source_review']['passed']);self.assertEqual(result['pricing_source_review']['missing'],['LINE-0'])
        self.assertEqual(self.api.job(self.p,str(job['id']))['status'],'failed')

    def test_actual_process_exit_after_batch_checkpoint_resumes_all_sources(self):
        job=self.submit();started=time.monotonic()
        child=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--crash-audit',self.p.tenant],
            cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
        self.assertEqual(child.returncode,75,child.stdout.decode('utf-8',errors='replace')[-3000:])
        before=self.api.job(self.p,str(job['id']))['checkpoint']['audit_results']
        self.assertGreaterEqual(len(before),1)
        time.sleep(2.1);fresh=Worker(self.settings,tenant=self.p.tenant)
        try:self.assertTrue(fresh.run_once())
        finally:fresh.close()
        row=self.api.job(self.p,str(job['id']));self.assertEqual(row['status'],'complete',row)
        self.assertEqual(row['result']['orders_covered'],120);self.assertLess(time.monotonic()-started,90)
        self.assertTrue(all(row['checkpoint']['audit_results'][k]==v for k,v in before.items()))

    def test_empty_current_quarter_does_not_become_historical_seed(self):
        job=self.submit('2026-Q4');self.worker.run_once()
        row=self.api.job(self.p,str(job['id']));self.assertEqual(row['status'],'failed')
        self.assertNotIn('audit_results',row['checkpoint'])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--crash-audit':
        settings=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),lease_seconds=2,provider_mode='scripted')
        with patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE')):
            worker=Worker(settings,tenant=sys.argv[2])
            worker.handlers['audit']=lambda p,job,lost:execute(settings,worker.store,p,job,after_checkpoint=lambda key,value:os._exit(75))
            try:worker.run_once()
            finally:worker.close()
        raise SystemExit(76)
    unittest.main()
