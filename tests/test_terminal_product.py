"""Real terminal subprocess -> authenticated API -> workers/gateway/MCP/Postgres."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import threading
import unittest
import uuid
import jwt
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
import test_agent_service as stack_support
from production.client import Client
from production.terminal import save,load
from production.bootstrap import read_env
from identity import AccessError
from model import DeskError


class TerminalProduct(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit full terminal/HTTP product gate.')
    def setUp(self):
        self.stack=stack_support.AgentService();self.stack.setUp();self.addCleanup(self.stack.doCleanups)
        self.origin=str(self.stack.client.base_url).rstrip('/')
        claims=jwt.decode(self.stack.client.headers['authorization'][7:],options={'verify_signature':False})
        self.profiles=self.stack.root/'local-profiles.json'
        self.profiles.write_text(json.dumps({'endpoint':self.origin,'profiles':{'owner':claims['sub']}}))
        self.state=self.stack.root/'terminal-state'
        self.restarted=[]
        self.stop=threading.Event();self.thread=threading.Thread(target=lambda:self.stack.worker.run(self.stop),daemon=True)
        self.thread.start();self.addCleanup(self.stop_worker)
    def stop_worker(self):
        self.stop.set();self.thread.join(timeout=10)
        self.assertFalse(self.thread.is_alive(),'Owned product worker did not stop.')
        for worker in self.restarted:worker.close()
    def cli(self,*args,input=None):
        # A separate terminal process cannot construct a provider SDK client.
        # All scripted requests must travel through the real hosted stack.
        code="import sys;from unittest.mock import patch;patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE')).start();import desk;raise SystemExit(desk.main(sys.argv[1:]))"
        env={**os.environ,'PYTHONPATH':str(ROOT/'src'),'AWS_EC2_METADATA_DISABLED':'true'}
        result=subprocess.run([sys.executable,'-B','-X','utf8','-c',code,*args],input=input,text=True,encoding='utf-8',
            cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
        # Synthetic test stdout only; the client must never print a token.
        if self.stack.client.headers['authorization'][7:] in result.stdout:raise AssertionError('Client exposed a bearer token.')
        with (ROOT/'.local-review/c15-original/terminal-subprocess-evidence.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'args':args,'input':input,'exit':result.returncode,'stdout':result.stdout},ensure_ascii=False)+'\n')
        return result
    def login(self):
        result=self.cli('service','login','--endpoint',self.origin,'--client-state',str(self.state),
            '--local-profile','owner','--profiles',str(self.profiles),'--api-env',str(ROOT/'.desk/c15/api.env'))
        self.assertEqual(result.returncode,0,result.stdout)
        self.assertIn('Signed in',result.stdout)
        self.assertNotIn(self.stack.client.headers['authorization'][7:],result.stdout)
        return result
    def test_real_terminal_login_stream_followup_save_reset_load_and_exit(self):
        # The default fake model reports zero usage. Exercise nonzero uncached
        # and cached input and verify they make it through the real ledger.
        stream=self.stack.backend.stream
        def counted(payload):
            for event in stream(payload):
                if 'metadata' in event:
                    event['metadata']['usage']={'inputTokens':123,'outputTokens':45,
                        'cacheReadInputTokens':10,'cacheWriteInputTokens':2,'totalTokens':180}
                yield event
        self.stack.backend.stream=counted
        self.login()
        result=self.cli('chat','--client-state',str(self.state),input='Check order MS-10422.\n/save terminal_case\n/reset\n/load terminal_case\nWhat is its status?\n/exit\n')
        self.assertEqual(result.returncode,0,result.stdout)
        self.assertIn('Backend · scripted',result.stdout)
        self.assertGreaterEqual(result.stdout.count('MS-10422'),2,result.stdout)
        self.assertIn('delayed',result.stdout);self.assertIn('Loaded terminal_case',result.stdout)
        self.assertIn('Tool · tenant__get_order · Completed',result.stdout)
        self.assertEqual(result.stdout.count('Usage · Input '),2,result.stdout)
        self.assertEqual(result.stdout.count('Session total · Input '),2,result.stdout)
        self.assertIn('Service latency ',result.stdout)
        self.assertIn('Usage · Input 405 tokens | Output 135 tokens | Cache read 30 / write 6',result.stdout)
        self.assertIn('Session total · Input 810 tokens | Output 270 tokens',result.stdout)
        connection=Client(self.origin,directory=self.state)
        try:
            accepted=connection.session();self.assertEqual(len(accepted['messages']),4)
            self.assertNotIn('pending',connection.state)
            job_id=re.findall(r'Job · ([0-9a-f-]{36})',result.stdout)[-1]
            job=self.stack.api_store.job(self.stack.p,job_id)
            metrics=job['result']['metrics']
            self.assertEqual(metrics['usage']['input_tokens'],369)
            self.assertEqual(metrics['usage']['output_tokens'],135)
            self.assertEqual(metrics['session_usage']['input_tokens'],738)
            self.assertGreater(metrics['elapsed_seconds'],0)
        finally:connection.close()
        self.assertEqual(self.stack.backend.calls,6)
    def test_real_cli_tenant_selection_and_logout_do_not_fall_back_to_sdk(self):
        self.login()
        tenants=self.cli('service','tenants','--client-state',str(self.state))
        self.assertEqual(tenants.returncode,0,tenants.stdout);self.assertIn(self.stack.p.tenant,tenants.stdout)
        wrong=self.cli('service','tenant',str(uuid.uuid4()),'--client-state',str(self.state))
        self.assertNotEqual(wrong.returncode,0);self.assertIn('not an active',wrong.stdout)
        logout=self.cli('service','logout','--client-state',str(self.state));self.assertEqual(logout.returncode,0,logout.stdout)
        failed=self.cli('ask','Check order MS-10422.','--client-state',str(self.state))
        self.assertNotEqual(failed.returncode,0);self.assertIn('Sign in',failed.stdout)
        self.assertEqual(self.stack.backend.calls,0)

    def test_terminal_ingest_and_cited_answer_use_the_same_authenticated_stack(self):
        from evaluation.offline import native_events
        self.login();source=self.stack.root/'terminal-policy.md'
        source.write_text('Synthetic unopened returns are accepted within30days. Approval is required before a refund.',encoding='utf-8')
        def controlled(payload):
            self.stack.backend.calls+=1
            tools={t['toolSpec']['name'] for t in payload.get('toolConfig',{}).get('tools',[])}
            results=[b['toolResult'] for b in payload['messages'][-1]['content'] if 'toolResult' in b]
            raw=next((b['json']['data']['structuredContent'] for r in results for b in r['content'] if 'structuredContent' in b.get('json',{}).get('data',{})),None)
            if raw and raw.get('data',{}).get('passages'):
                passage=raw['data']['passages'][0]
                return iter(native_events(passage['text']+' ['+passage['id']+']'))
            call={'name':'tenant__search_policies','input':{'query':'synthetic unopened returns'}} if 'tenant__search_policies' in tools else {'name':'context_search','input':{'query':'tenant__search_policies'}}
            events=native_events(call=call);events[1]['contentBlockStart']['start']['toolUse']['toolUseId']='policy-fixture-'+str(self.stack.backend.calls)
            return iter(events)
        self.stack.backend.stream=controlled
        result=self.cli('chat','--client-state',str(self.state),input='/ingest "'+str(source)+'"\nWhat is the synthetic returns period?\n/exit\n')
        self.assertEqual(result.returncode,0,result.stdout)
        self.assertIn('"embedded_chunks": 1',result.stdout);self.assertIn('[terminal-policy.md#1]',result.stdout)
        self.assertIn('within30days',result.stdout);self.assertEqual(self.stack.backend.calls,3)
        connection=Client(self.origin,directory=self.state)
        try:self.assertEqual(len(connection.session()['messages']),2)
        finally:connection.close()

    def test_terminal_refund_approval_suspends_then_resumes_once_without_real_effects(self):
        from dataclasses import replace
        from evaluation.offline import native_events
        from production.store import j
        p=replace(self.stack.p,customer='Fixture customer',refund_account='FIXTURE-ACCOUNT',recipients=('customer@example.test',),domains=('example.test',),
            scopes=self.stack.p.scopes|{'refunds:request','approvals:write'})
        admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']
        with psycopg.connect(admin,autocommit=True) as c:
            c.execute('UPDATE sugan_memberships SET scopes=%s,customer=%s,refund_account=%s,recipients=%s,domains=%s WHERE tenant_id=%s AND user_id=%s',
                (list(p.scopes),p.customer,p.refund_account,list(p.recipients),list(p.domains),p.tenant,p.user))
            c.execute('UPDATE sugan_orders SET data=data||%s WHERE tenant_id=%s AND id=%s',
                (j({'customer':p.customer,'refund_account':p.refund_account,'status':'Delivered','currency':'INR'}),p.tenant,'MS-10422'))
        self.stack.p=p;self.login()
        policy=self.stack.client.post('/v1/documents',json={'name':'refund-policy.md','body':'Synthetic damaged-goods refunds need manager approval and the original payment account.'})
        self.assertEqual(policy.status_code,201,policy.text)
        question='Refund INR600.00 for MS-10422 to customer@example.test.'
        def controlled(payload):
            self.stack.backend.calls+=1
            tools={t['toolSpec']['name'] for t in payload.get('toolConfig',{}).get('tools',[])}
            call={'name':'refund_workflow','input':{'request':question,'order_id':'MS-10422','amount':'600.00','currency':'INR','recipient':'customer@example.test'}} if 'refund_workflow' in tools else {'name':'context_search','input':{'query':'refund_workflow'}}
            events=native_events(call=call);events[1]['contentBlockStart']['start']['toolUse']['toolUseId']='terminal-refund-'+str(self.stack.backend.calls)
            return iter(events)
        self.stack.backend.stream=controlled
        asked=self.cli('chat','--client-state',str(self.state),input=question+'\n/exit\n')
        self.assertEqual(asked.returncode,0,asked.stdout)
        with self.stack.api_store.tx(p) as c:children=c.execute("SELECT id FROM sugan_jobs WHERE kind='refund'").fetchall()
        self.assertEqual(len(children),1);child=str(children[0]['id'])
        waiting=self.cli('service','job',child,'--follow','--client-state',str(self.state))
        self.assertEqual(waiting.returncode,0,waiting.stdout);self.assertIn('Approval required',waiting.stdout)
        event=next(r['data'] for r in self.stack.api_store.events(p,child) if r['event']=='approval_required')
        with self.stack.api_store.tx(p) as c:self.assertEqual(c.execute('SELECT count(*) AS n FROM sugan_effects').fetchone()['n'],0)
        approved=self.cli('chat','--client-state',str(self.state),
            input=f"/chat --decision {child} {event['request_id']} edit 450.25\n/chat --job {child}\n/exit\n")
        self.assertEqual(approved.returncode,0,approved.stdout);self.assertIn('Authenticated decision recorded',approved.stdout)
        self.assertIn(' · complete',approved.stdout);self.assertIn('450.25',approved.stdout)
        finished=self.cli('service','job',child,'--follow','--client-state',str(self.state))
        self.assertEqual(finished.returncode,0,finished.stdout)
        self.assertIn('replaying saved events',finished.stdout)
        self.assertIn('"status": "complete"',finished.stdout)
        self.assertIn('450.25',finished.stdout)
        row=self.stack.api_store.job(p,child);self.assertEqual(row['status'],'complete',row)
        self.assertEqual(row['result']['workflow']['refund']['amount'],'450.25');self.assertFalse(row['result']['workflow']['notification']['sent'])
        with self.stack.api_store.tx(p) as c:self.assertEqual(c.execute("SELECT count(*) AS n FROM sugan_effects WHERE kind='refund'").fetchone()['n'],1)
    def test_client_refuses_session_snapshot_from_other_tenant_and_preserves_current(self):
        self.login();connection=Client(self.origin,directory=self.state)
        self.addCleanup(connection.close)
        first=connection.new_session()['session_id'];path=save(connection,'scope')
        current=connection.new_session()['session_id']
        data=json.loads(path.read_text());data['tenant']=str(uuid.uuid4());path.write_text(json.dumps(data))
        with self.assertRaises(DeskError):load(connection,'scope')
        self.assertEqual(connection.state['session_id'],current);self.assertNotEqual(first,current)

    def test_terminal_explicit_preference_and_fresh_worker_recall_use_actual_scoped_memory(self):
        from evaluation.offline import native_events
        from production.worker import Worker
        self.login()
        order_backend=self.stack.backend.stream
        def controlled(payload):
            self.stack.backend.calls+=1
            tools={t['toolSpec']['name'] for t in payload.get('toolConfig',{}).get('tools',[])}
            question=next((' '.join(b.get('text','') for b in m['content']) for m in reversed(payload['messages'])
                if m.get('role')=='user' and any('text' in b for b in m['content'])), '')
            remember=question.lower().startswith('remember')
            results=[b['toolResult'] for b in payload['messages'][-1]['content'] if 'toolResult' in b]
            if results and any('structuredContent' in b.get('json',{}).get('data',{}) for b in results[0]['content']):
                raw=next(b['json']['data']['structuredContent'] for b in results[0]['content'] if 'structuredContent' in b.get('json',{}).get('data',{}))
                value=raw['data']['preferences']['preferred_courier']['value']
                return iter(native_events('Your stored preferred courier is '+value+'.'))
            name='remember_preference' if remember else 'tenant__memory_read'
            args={'key':'preferred_courier','value':'UPS'} if remember else {}
            call={'name':name,'input':args} if name in tools else {'name':'context_search','input':{'query':name}}
            events=native_events(call=call);events[1]['contentBlockStart']['start']['toolUse']['toolUseId']='memory-fixture-'+str(self.stack.backend.calls)
            return iter(events)
        self.stack.backend.stream=controlled
        first=self.cli('chat','--client-state',str(self.state),input='Remember UPS as my preferred courier.\n/exit\n')
        self.assertEqual(first.returncode,0,first.stdout);self.assertIn('Remembered preferred courier as UPS',first.stdout)
        self.assertEqual(self.stack.api_store.memory(self.stack.p,'preferred_courier')['value'],'UPS')
        self.stop.set();self.thread.join(timeout=10);self.assertFalse(self.thread.is_alive())
        fresh=Worker(self.stack.worker.settings,tenant=self.stack.p.tenant);self.restarted.append(fresh)
        self.stop=threading.Event();self.thread=threading.Thread(target=lambda:fresh.run(self.stop),daemon=True);self.thread.start()
        second=self.cli('chat','--client-state',str(self.state),input='What is my preferred courier?\n/exit\n')
        self.assertEqual(second.returncode,0,second.stdout);self.assertIn('Your stored preferred courier is UPS.',second.stdout)
        connection=Client(self.origin,directory=self.state)
        try:self.assertEqual(len(connection.session()['messages']),4)
        finally:connection.close()
        # Continue that SAME authenticated conversation through another source
        # workflow and MCP capability after a real worker replacement. Model
        # selection remains scripted; source/result/state checks are actual.
        policy=self.stack.root/'connected.md'
        policy.write_text('Synthetic unopened returns are accepted within30days.',encoding='utf-8')
        def combined(payload):
            question=next((' '.join(b.get('text','') for b in m['content']) for m in reversed(payload['messages'])
                if m.get('role')=='user' and any('text' in b for b in m['content'])), '')
            if 'preferred courier' in question:return controlled(payload)
            if 'returns period' not in question:return order_backend(payload)
            self.stack.backend.calls+=1
            tools={t['toolSpec']['name'] for t in payload.get('toolConfig',{}).get('tools',[])}
            results=[b['toolResult'] for b in payload['messages'][-1]['content'] if 'toolResult' in b]
            raw=next((b['json']['data']['structuredContent'] for r in results for b in r['content'] if 'structuredContent' in b.get('json',{}).get('data',{})),None)
            if raw and raw.get('data',{}).get('passages'):
                passage=raw['data']['passages'][0]
                return iter(native_events(passage['text']+' ['+passage['id']+']'))
            call={'name':'tenant__search_policies','input':{'query':'synthetic unopened returns'}} if 'tenant__search_policies' in tools else {'name':'context_search','input':{'query':'tenant__search_policies'}}
            events=native_events(call=call);events[1]['contentBlockStart']['start']['toolUse']['toolUseId']='connected-'+str(self.stack.backend.calls)
            return iter(events)
        self.stack.backend.stream=combined
        third=self.cli('chat','--client-state',str(self.state),input='/ingest "'+str(policy)+'"\nWhat is the returns period?\nCheck order MS-10422.\n/save connected\n/reset\n/load connected\nWhat is my preferred courier?\n/exit\n')
        self.assertEqual(third.returncode,0,third.stdout)
        for expected in ('[connected.md#1]','within30days','MS-10422','delayed','Your stored preferred courier is UPS.','Loaded connected'):
            self.assertIn(expected,third.stdout)
        connection=Client(self.origin,directory=self.state)
        try:self.assertEqual(len(connection.session()['messages']),10)
        finally:connection.close()


if __name__=='__main__':unittest.main()
