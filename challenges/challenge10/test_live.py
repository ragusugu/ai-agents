"""Offline checks for the fresh bounded C10 Kimi runner; no billed requests."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock,patch

from support import ROOT,call
from context_engineering.artifacts import atomic_write,encode
from live_budget import Ledger,CountedClient,MODEL,ENDPOINT,CASES,OUTPUT,binding
from model import DeskError
from verify_live import trial,main,build_registry,NAMES,QUESTION,unstarted_cases
from harness.journal import Journal
sys.path.insert(0,str(ROOT/'challenges/challenge6'))
from test_tool_calling import events


class LiveTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT/'.desk');self.addCleanup(temp.cleanup);self.folder=Path(temp.name)
        self.addCleanup(patch.stopall)
        patch('boto3.client',side_effect=AssertionError('NO PROVIDER')).start()
        patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER')).start()

    def payload(self):return {'modelId':MODEL,'messages':[],'inferenceConfig':{'maxTokens':OUTPUT}}
    def client(self):return Mock(meta=SimpleNamespace(endpoint_url=ENDPOINT,config=SimpleNamespace(retries={'total_max_attempts':1})))

    def test_wrong_model_output_size_tier_cache_rejected_before_transport(self):
        client=self.client();ledger=Ledger(self.folder);guard=CountedClient(client,ledger,'trial-01')
        for mutation in [{'modelId':'global.anthropic.other'},{'inferenceConfig':{'maxTokens':513}},
                         {'messages':[{'role':'user','content':[{'text':'x'*32001}]}]},
                         {'serviceTier':{'type':'priority'}},{'system':[{'cachePoint':{'type':'default'}}]}]:
            with self.assertRaises(DeskError):guard.converse_stream(**{**self.payload(),**mutation})
        client.converse_stream.assert_not_called();self.assertEqual(ledger.read()['requests'],[])

    def test_sixty_total_and_six_per_trial_no_extension(self):
        ledger=Ledger(self.folder)
        for case in CASES:
            for _ in range(6):
                sequence=ledger.reserve(case,self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
            with self.assertRaises(DeskError):ledger.reserve(case,self.payload())
        self.assertEqual(len(ledger.read()['requests']),60)
        with self.assertRaises(DeskError):ledger.reserve('trial-11',self.payload())

    def test_cost_token_time_binding_and_concurrent_guards(self):
        now=[1000];ledger=Ledger(self.folder,clock=lambda:now[0])
        sequence=ledger.reserve('trial-01',self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
        initial=deepcopy(ledger.read())
        for usage in [{'inputTokens':250000,'outputTokens':1},{'inputTokens':1,'outputTokens':82000}]:
            changed=deepcopy(initial);changed['requests'][0]['usage']=usage;atomic_write(ledger.path,encode(changed))
            with self.assertRaises(DeskError):ledger.reserve('trial-02',self.payload())
        atomic_write(ledger.path,encode(initial));now[0]+=1800
        with self.assertRaises(DeskError):ledger.reserve('trial-02',self.payload())
        with ledger.exclusive():
            with self.assertRaises(DeskError):
                with ledger.exclusive():pass
        initial['binding']['reported_usd']='3.00';atomic_write(ledger.path,encode(initial))
        with self.assertRaises(DeskError):Ledger(self.folder)

    def test_unknown_usage_freezes_and_endpoint_retries_checked(self):
        client=self.client();client.converse_stream.return_value={'stream':iter([])}
        ledger=Ledger(self.folder);guard=CountedClient(client,ledger,'trial-01')
        guard.converse_stream(**self.payload())['stream'].close()
        with self.assertRaises(DeskError):guard.converse_stream(**self.payload())
        self.assertEqual(client.converse_stream.call_count,1)
        self.assertEqual(ledger.read()['requests'][0]['state'],'unknown_usage')
        client.meta.endpoint_url='https://other-region.invalid'
        with self.assertRaises(DeskError):CountedClient(client,ledger,'trial-02')

    def test_invalid_or_conflicting_metadata_cannot_unlock_spend(self):
        ledger=Ledger(self.folder);sequence=ledger.reserve('trial-01',self.payload())
        with self.assertRaises(DeskError):ledger.settle(sequence,{'inputTokens':1})
        self.assertEqual(ledger.read()['requests'][0]['state'],'unknown_usage')
        other=Ledger(self.folder/'other');seq=other.reserve('trial-01',self.payload())
        other.settle(seq,{'inputTokens':1,'outputTokens':1})
        with self.assertRaises(DeskError):other.settle(seq,{'inputTokens':2,'outputTokens':1})
        self.assertEqual(other.read()['requests'][0]['state'],'unknown_usage')

    def test_plan_only_does_not_create_client_or_ledger(self):
        self.assertEqual(sum(binding()['cases'].values()),60)
        with patch('sys.argv',['verify_live.py']),patch('verify_live.validate_route'), \
                patch('verify_live.Ledger',side_effect=AssertionError('NO LEDGER')), \
                patch('verify_live.make_client',side_effect=AssertionError('NO CLIENT')),redirect_stdout(io.StringIO()):
            self.assertEqual(main(),0)

    def test_actual_native_adapter_trial_suspends_then_verifies_matching_order(self):
        client=self.client();number=[0]
        replies=[events(call('fixture__draft_notice',identifier='early_notice')),
                 events(call('fixture__refund',{'order_id':'MS-91001','amount':'6000.00'},'refund')),
                 events(call('fixture__draft_notice',identifier='notice')),
                 events(call('harness_verify',identifier='verify')),
                 events(text='Local synthetic refund and notice draft recorded; no email sent.')]
        def reply(**kwargs):
            result={'stream':replies[number[0]],'ResponseMetadata':{'RequestId':'local-fake-'+str(number[0])}}
            number[0]+=1;return result
        client.converse_stream.side_effect=reply
        with redirect_stdout(io.StringIO()):observed=trial('trial-01',Ledger(self.folder),client)
        self.assertTrue(all(observed['checks'].values()),observed['checks'])
        self.assertEqual(observed['requests'],5);self.assertEqual(observed['early_notice_attempts_blocked'],1)
        self.assertEqual(observed['committed_order'],['fixture__refund','fixture__draft_notice'])
        self.assertFalse(observed['first']['accepted']);self.assertTrue(observed['second']['accepted'])

    def test_paid_fixture_excludes_code_cleanup_and_rejects_wrong_order(self):
        journal=Journal(self.folder/'sessions')
        with journal.exclusive():
            registry=build_registry(self.folder,journal)
            self.assertEqual({t['toolSpec']['name'] for t in registry.configuration()['tools']},NAMES)
            result=registry.original.execute(call('fixture__refund',{'order_id':'MS-99999','amount':'6000'}))
            self.assertFalse(result['toolResult']['content'][0]['json']['ok'])

    def test_stream_deadline_closes_and_freezes_before_another_request(self):
        ledger=Ledger(self.folder);client=self.client()
        client.converse_stream.return_value={'stream':iter([{'metadata':{'usage':{'inputTokens':1,'outputTokens':1}}}])}
        clock=[0]
        with patch('live_budget.time.monotonic',side_effect=lambda:clock[0]):
            source=CountedClient(client,ledger,'trial-01').converse_stream(**self.payload())['stream']
            clock[0]=61
            with self.assertRaises(DeskError):next(source)
        self.assertEqual(ledger.read()['requests'][0]['state'],'unknown_usage')
        with self.assertRaises(DeskError):ledger.reserve('trial-02',self.payload())

    def test_continuation_never_retries_existing_failed_or_interrupted_case(self):
        ledger=Ledger(self.folder)
        sequence=ledger.reserve('trial-01',self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
        folder=self.folder/'trial-01';folder.mkdir()
        atomic_write(folder/'report.json',encode({'case':'trial-01','question':QUESTION,'requests':1,'checks':{'accepted':False}}))
        saved,pending=unstarted_cases(ledger)
        self.assertFalse(saved[0]['checks']['accepted']);self.assertNotIn('trial-01',pending)
        self.assertEqual(pending,list(CASES)[1:])
        (self.folder/'trial-02').mkdir()
        with self.assertRaisesRegex(DeskError,'Interrupted'):unstarted_cases(ledger)


if __name__=='__main__':unittest.main(verbosity=2)
