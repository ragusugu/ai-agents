"""Actual scoped HTTP dashboards, priced reports and unreviewed eval staging."""
from dataclasses import replace
from contextlib import redirect_stdout
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time
import tempfile
import unittest
import uuid
from unittest.mock import patch
import httpx
import jwt
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from identity import Principal
from production.api import create_app
from production.bootstrap import read_env
from production.client import Client
from production.store import Store
from production.terminal import conversation_job
from model import DeskError
from service_configuration import Settings
from service_support import HTTPServer


class OperationsService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit operations HTTP/PostgreSQL gate.')
    def setUp(self):
        self.settings=Settings.load(ROOT/'.desk/c15/api.env')
        self.api=Store(self.settings.database_url);self.addCleanup(self.api.close)
        worker=read_env(ROOT/'.desk/c15/worker.env')['DESK_WORKER_DATABASE_URL']
        self.worker=Store(worker,worker_dsn=worker);self.addCleanup(self.worker.close)
        self.gateway=Store(read_env(ROOT/'.desk/c15/gateway.env')['DESK_GATEWAY_DATABASE_URL']);self.addCleanup(self.gateway.close)
        self.principals=[];self.tokens=[]
        admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']
        with psycopg.connect(admin,autocommit=True) as c:
            for _ in range(2):
                subject='ops-'+uuid.uuid4().hex
                user=hashlib.sha256((self.settings.issuer+'|'+subject).encode()).hexdigest()
                p=Principal(user=user,tenant=str(uuid.uuid4()),scopes=frozenset({'chat','jobs:create','metrics:read','costs:read','eval:review'}))
                c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(p.tenant,p.user,list(p.scopes)))
                self.principals.append(p);now=int(time.time())
                self.tokens.append(jwt.encode({'sub':subject,'iss':self.settings.issuer,'aud':self.settings.audience,'iat':now,'exp':now+300},self.settings.local_auth_key,algorithm='HS256'))
        self.server=HTTPServer(create_app(self.settings,store=self.api));self.addCleanup(self.server.close)
        self.client=httpx.Client(base_url=self.server.url,timeout=15,trust_env=False);self.addCleanup(self.client.close)
        self.p=self.principals[0];session=str(self.api.session(self.p)['id'])
        identifier=uuid.UUID(uuid.uuid4().hex[:-2]+'00')
        with patch('production.store.uuid.uuid4',return_value=identifier):
            job=self.api.submit(self.p,'chat',{'session_id':session,'message':'Synthetic metrics question.'},'metrics-fixture')
        claimed=self.worker.claim('ops-fixture',30,self.p.tenant);self.job=str(job['id'])
        self.worker.event(self.p,self.job,'progress',{'kind':'agent_audit','record':{'event':'result','status':'error'}},claimed['lease_token'])
        self.worker.event(self.p,self.job,'delta',{'text':'Synthetic local delta.','draft':True},claimed['lease_token'])
        self.worker.finish_chat(self.p,self.job,session,'Synthetic metrics question.','Synthetic accepted response.',{},claimed['lease_token'])
        charge=self.gateway.reserve(self.p,'job:'+self.job+':fixture:1','fixture-not-provider','fixture','chat',Decimal('.1'))
        self.gateway.settle(self.p,charge,{'inputTokens':10,'outputTokens':5},Decimal('.01234567'))
        self.api.feedback(self.p,self.job,False,'Source answer requires further semantic review.')
    def get(self,path,index=0):return self.client.get(path,headers={'Authorization':'Bearer '+self.tokens[index]})
    def test_real_metrics_and_dashboard_report_actual_times_and_tool_error(self):
        response=self.get('/v1/metrics');self.assertEqual(response.status_code,200,response.text)
        value=response.json();self.assertEqual(value['jobs']['completed'],1);self.assertEqual(value['success_rate'],1)
        self.assertEqual(value['tools'],{'results':1,'errors':1});self.assertEqual(value['tool_error_rate'],1)
        self.assertIsNotNone(value['latency']['p95_first_delta_s'])
        self.assertEqual(Decimal(value['cost_per_task'][0]['reported_cost_per_task_usd']),Decimal('.01234567'))
        self.assertIn('tool_error_rate_high',{a['code'] for a in value['alerts']})
        page=self.get('/v1/dashboard');self.assertEqual(page.status_code,200);self.assertIn('Job p95',page.text)
        self.assertIn("default-src 'none'",page.headers['Content-Security-Policy'])
    def test_report_and_metrics_are_tenant_scoped_and_require_permissions(self):
        report=self.get('/v1/costs');self.assertEqual(report.status_code,200,report.text)
        self.assertEqual(Decimal(report.json()['priced_usage'][0]['reported_usd']),Decimal('.01234567'))
        self.assertEqual(self.get('/v1/costs',1).json()['priced_usage'],[])
        self.assertEqual(self.get('/v1/metrics',1).json()['jobs']['submitted'],0)
        forged=self.client.get('/v1/metrics',headers={'Authorization':'Bearer '+self.tokens[0],'X-Desk-Tenant':self.principals[1].tenant})
        self.assertIn(forged.status_code,{401,403})
        self.assertEqual(self.client.get('/v1/metrics').status_code,401)
        self.assertEqual(self.get('/v1/costs?start=2026-12-01').status_code,400)
    def test_feedback_and_sample_flow_to_staging_without_human_gold_claim(self):
        value=self.get('/v1/eval-candidates');self.assertEqual(value.status_code,200,value.text)
        cases=value.json()['cases'];self.assertEqual(len(cases),2)
        self.assertEqual({c['source'] for c in cases},{'user_feedback','sampled_execution_contract'})
        self.assertTrue(all(c['expected'] is None and c['reviewed'] is False for c in cases))
        self.assertEqual(self.get('/v1/eval-candidates',1).json()['cases'],[])

    def test_conversation_reports_and_feedback_use_real_scoped_api(self):
        with tempfile.TemporaryDirectory() as directory:
            client=Client(self.server.url,directory=directory,http=self.client)
            client.set_local_token(self.tokens[0],time.time()+300)
            def invoke(command):
                with redirect_stdout(io.StringIO()) as output:
                    conversation_job(client,command)
                return output.getvalue()
            self.assertEqual(json.loads(invoke('--metrics'))['jobs']['completed'],1)
            cost=json.loads(invoke('--costs'))['priced_usage'][0]
            self.assertEqual(Decimal(cost['reported_usd']),Decimal('.01234567'))
            self.assertIn('Feedback saved',invoke(f'--feedback {self.job} pass Checked against source.'))
            candidates=json.loads(invoke('--eval-candidates'))['cases']
            self.assertTrue(any(row.get('feedback',{}).get('reason')=='Checked against source.'
                and row['reviewed'] is False for row in candidates))
            with self.assertRaisesRegex(DeskError,'both START and END'):
                invoke('--metrics 2026-12-01T00:00:00Z')
            client.set_local_token(self.tokens[1],time.time()+300)
            self.assertEqual(json.loads(invoke('--costs'))['priced_usage'],[])
            with self.assertRaises(DeskError):
                invoke(f'--feedback {self.job} pass Wrong tenant.')


if __name__=='__main__':unittest.main()
