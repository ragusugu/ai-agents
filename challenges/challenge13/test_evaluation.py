"""Trace export/parenting/privacy, finite budgets, grade variance and state reset."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from observability import Session,span,instrument_client
from evaluation.dataset import load
from evaluation.runner import score,gate
from evaluation.tasks import candidate,make_data
from evaluation.offline import client,native_events
from evaluation.client import Counted
from multi_agent.budget import Budget,MODEL
from multi_agent.a2a_service import PricingService
from tool_calling.activity import execute_with_progress
from model import DeskError


class EvalTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)

    def test_fifty_cases_have_five_domains(self):
        rows=load();self.assertEqual(len(rows),50);self.assertEqual(len({r['id']for r in rows}),50)
        self.assertEqual(Counter(r['kind']for r in rows),{k:10 for k in ['extraction','policy','tools','refund','audit']})
        self.assertTrue(all(r['expected']for r in rows))

    def test_grade_variance_and_regression_gate(self):
        card=score([{'case':'x','passed':p}for p in [True,False,True]],3)
        self.assertAlmostEqual(card['pass_rate'],2/3);self.assertEqual(card['passes_at_least_once'],1);self.assertEqual(card['passes_every_time'],0)
        self.assertAlmostEqual(card['per_task']['x']['variance'],2/9);self.assertFalse(gate(card))
        self.assertFalse(gate({'pass_rate':.91},baseline={'pass_rate':.98}))

    def test_actual_otlp_nested_model_and_tool_spans(self):
        fake=Mock();fake.converse.return_value={'usage':{'inputTokens':10,'outputTokens':5}}
        registry=Mock();registry.execute.return_value={'toolResult':{'status':'success','content':[{'json':{'ok':True}}]}};registry.last_execution_reused=False
        session=Session(self.root/'trace')
        with session:
            with span('desk.eval.trial',{'desk.case.id':'nested'}):
                instrument_client(fake).converse(modelId=MODEL)
                execute_with_progress(registry,{'name':'get_order','toolUseId':'x','input':{}},None)
        rows=session.backend.rows();self.assertEqual(len(rows),3);self.assertEqual(len({r['trace']for r in rows}),1)
        root=next(r for r in rows if r['name']=='desk.eval.trial')
        self.assertTrue(all(r['parent']==root['id']for r in rows if r is not root))
        self.assertEqual(session.backend.received,3)
        self.assertTrue(list((self.root/'trace/traces').glob('*.html')))

    def test_trace_attribute_allowlist_and_redaction(self):
        session=Session(self.root/'private')
        with session:
            with span('desk.eval.trial',{'desk.case.id':'person@example.invalid','gen_ai.input.messages':'secret prompt body','other.secret':'do-not-save'}):pass
        raw=json.dumps(session.backend.rows());self.assertNotIn('person@example.invalid',raw);self.assertNotIn('secret prompt body',raw);self.assertNotIn('do-not-save',raw)
        self.assertIn('REDACTED_EMAIL',raw)

    def test_real_a2a_w3c_parent_propagation(self):
        session=Session(self.root/'a2a')
        def execute(job):
            with span('desk.eval.execute',{'desk.case.id':'remote'}):return {'ok':True}
        with session:
            with span('desk.eval.trial',{'desk.case.id':'a2a-root'}):
                with PricingService(execute)as service:self.assertEqual(service.call({'handle':'assigned','sha256':'a'*64}),{'ok':True})
        rows=session.backend.rows();self.assertGreaterEqual(len(rows),4);self.assertEqual(len({r['trace']for r in rows}),1)
        self.assertTrue(any(r['name']=='invoke_agent a2a-pricing'for r in rows))

    def test_stream_metadata_and_close_once(self):
        class Events(list):
            closes=0
            def close(self):self.closes+=1
        stream=Events(native_events('Answer'));sdk=Mock();sdk.converse_stream.return_value={'stream':stream}
        session=Session(self.root/'stream')
        with session:
            response=instrument_client(sdk).converse_stream(modelId=MODEL)
            list(response['stream']);response['stream'].close();response['stream'].close()
        self.assertEqual(stream.closes,1)
        self.assertEqual(session.backend.rows()[0]['attributes']['gen_ai.usage.output_tokens'],0)

    def test_unknown_usage_freezes_before_next_sdk(self):
        budget=Budget(self.root/'budget.sqlite3','case',max_worker_requests=16,max_worker_tokens=120000)
        sdk=Mock();sdk.converse.side_effect=RuntimeError('injected unknown SDK outcome')
        counted=Counted(sdk,budget,'worker')
        payload={'modelId':MODEL,'messages':[],'inferenceConfig':{'maxTokens':1024}}
        with self.assertRaises(RuntimeError):counted.converse(**payload)
        with self.assertRaises(DeskError):counted.converse(**payload)
        self.assertEqual(sdk.converse.call_count,1);self.assertTrue(budget.summary()['usage_incomplete'])

    def test_missing_stream_releases_gate_and_records_unknown(self):
        sdk=Mock();sdk.converse_stream.return_value={}
        budget=Budget(self.root/'malformed.sqlite3','case')
        counted=Counted(sdk,budget,'worker')
        counted.gate=__import__('threading').BoundedSemaphore(1)
        with self.assertRaises(KeyError):
            counted.converse_stream(modelId=MODEL,inferenceConfig={'maxTokens':1024})
        self.assertTrue(counted.gate.acquire(blocking=False));counted.gate.release()
        self.assertTrue(budget.summary()['usage_incomplete'])
        with Session(self.root/'malformed-trace') as session:
            with self.assertRaises(KeyError):
                instrument_client(sdk).converse_stream(modelId=MODEL)
        self.assertEqual(session.backend.rows()[0]['status'],2)

    def test_known_quota_denial_holds_upper_bound_on_reopen(self):
        from botocore.exceptions import ClientError
        sdk=Mock();sdk.converse.side_effect=ClientError({'Error':{'Code':'ThrottlingException'},'ResponseMetadata':{'HTTPStatusCode':429}},'Converse')
        path=self.root/'denied.sqlite3';budget=Budget(path,'case')
        with self.assertRaises(ClientError):
            Counted(sdk,budget,'worker').converse(modelId=MODEL,inferenceConfig={'maxTokens':1024})
        reopened=Budget(path,'case').summary()
        self.assertFalse(reopened['usage_incomplete'])
        self.assertEqual(reopened['service_rejections'],1)
        self.assertGreater(float(reopened['held_rejection_upper_usd']),0)
        self.assertEqual(float(reopened['reported_cost_usd']),0)

    def test_native_tool_stage_executes_actual_read(self):
        case=next(c for c in load()if c['id']=='tools-01')
        result=candidate(case,self.root/'tool',client(case),offline=True)
        self.assertTrue(result['code_passed']);self.assertIn('get_order',result['tool_names'])

    def test_state_reset_uses_independent_databases(self):
        first=make_data(self.root/'one');second=make_data(self.root/'two')
        import sqlite3
        with closing(sqlite3.connect(first/'orders.db'))as db,db:db.execute("DELETE FROM orders")
        with closing(sqlite3.connect(second/'orders.db'))as db:self.assertEqual(db.execute('SELECT COUNT(*)FROM orders').fetchone()[0],3)


if __name__=='__main__':unittest.main()
