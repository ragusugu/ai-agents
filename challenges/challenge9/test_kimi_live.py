"""Offline guards for Kimi default/replay and the authorized live harness; no inference."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from support import ROOT, call, response
from live_budget import (Ledger, CountedClient, MODEL, ENDPOINT, OUTPUT, CAP, binding)
from model import DeskError, native_replay_messages


class KimiAcceptanceTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.desk/c9-live-tests';base.mkdir(parents=True,exist_ok=True)
        temp=tempfile.TemporaryDirectory(dir=base);self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.addCleanup(patch.stopall)
        patch('boto3.client',side_effect=AssertionError('NO INFERENCE')).start()
        patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE')).start()

    def payload(self):
        return {'modelId':MODEL,'messages':[{'role':'user','content':[{'text':'Synthetic question'}]}],
                'system':[{'text':'stable'}],'toolConfig':{'tools':[]},'inferenceConfig':{'maxTokens':OUTPUT}}

    def client(self):
        return Mock(meta=SimpleNamespace(endpoint_url=ENDPOINT,config=SimpleNamespace(retries={'total_max_attempts':1})))

    def test_kimi_replay_removes_reasoning_preserves_tool_pairs_without_mutation(self):
        native=call('fixture__advance_checkpoint',{'index':1},'native_id')
        messages=[{'role':'user','content':[{'text':'task'}]},response(native=native,reasoning=True)['message'],
                  {'role':'user','content':[{'toolResult':{'toolUseId':'native_id','content':[{'json':{'ok':True}}]}}]}]
        original=deepcopy(messages)
        actual=native_replay_messages(messages,MODEL)
        self.assertNotIn('reasoningContent',json.dumps(actual))
        self.assertEqual(actual[1]['content'],[{'toolUse':native}])
        self.assertEqual(actual[2],messages[2]);self.assertEqual(messages,original)
        self.assertEqual(native_replay_messages(messages,'global.anthropic.claude-sonnet-5-5'),original)
        self.assertEqual(native_replay_messages(messages,'us.moonshotai.kimi-k3.10'),original)

    def test_kimi_empty_replay_message_fails_before_transport(self):
        with self.assertRaises(DeskError):
            native_replay_messages([{'role':'assistant','content':[{'reasoningContent':{'redactedContent':b'x'}}]}],MODEL)

    def test_default_and_explicit_chat_entry_points_use_kimi_and_keep_override(self):
        import desk
        from configuration import project_values
        # Exercise the shipped public template, independent of a private .env.
        (self.folder/'.env').write_text((ROOT/'.env.example').read_text(encoding='utf-8'),encoding='utf-8')
        with patch('configuration.ROOT',self.folder):
            configured=project_values()
        self.assertEqual(configured.get('DESK_CHAT_ACCOUNT'),'sugan')
        self.assertEqual(configured.get('DESK_MODEL'),MODEL)
        for argv, expected in [([],MODEL),(['chat'],MODEL),(['chat','--model','explicit-user-model'],'explicit-user-model')]:
            with self.subTest(argv=argv):
                client=self.client()
                client.converse_stream.return_value={'stream':iter([
                    {'contentBlockDelta':{'contentBlockIndex':0,'delta':{'text':'Local normal conversation answer.'}}},
                    {'contentBlockStop':{'contentBlockIndex':0}}, {'messageStop':{'stopReason':'end_turn'}},
                    {'metadata':{'usage':{'inputTokens':1,'outputTokens':1}}}])}
                with patch('configuration.ROOT',self.folder), \
                     patch.dict('os.environ',{'DESK_AWS_ACCOUNT':'auto','DESK_CHAT_ACCOUNT':'sugan','DESK_SUGAN_MODEL':MODEL}), \
                     patch('desk.make_client',return_value=client),patch('presentation.enabled',return_value=False), \
                     patch('chat_commands.chat_reader',return_value=Mock(side_effect=['Hello, Desk.','/exit'])), \
                     redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
                    code,_=desk._dispatch_cli(argv,raise_errors=True)
                self.assertEqual(code,0)
                self.assertEqual(client.converse_stream.call_args.kwargs['modelId'],expected)

    def test_non_kimi_wrong_output_cache_and_large_payload_rejected_before_sdk(self):
        ledger=Ledger(self.folder);client=self.client();guard=CountedClient(client,ledger,'long')
        for mutation in [dict(modelId='global.anthropic.claude-sonnet-5-5'),dict(inferenceConfig={'maxTokens':OUTPUT+1}),
                dict(system=[{'cachePoint':{'type':'default'}}]),dict(messages=[{'role':'user','content':[{'text':'x'*50000}]}]),
                dict(serviceTier={'type':'priority'})]:
            with self.subTest(mutation=list(mutation)),self.assertRaises(DeskError):
                guard.converse_stream(**{**self.payload(),**mutation})
        client.converse_stream.assert_not_called();self.assertEqual(ledger.read()['requests'],[])

    def test_usage_is_settled_and_reservation_survives_reload(self):
        ledger=Ledger(self.folder);client=self.client()
        usage={'inputTokens':10,'outputTokens':2,'cacheReadInputTokens':80,'cacheWriteInputTokens':10}
        client.converse_stream.return_value={'stream':iter([{'metadata':{'usage':usage}}]),'ResponseMetadata':{'RequestId':'local-fake-id'}}
        source=CountedClient(client,ledger,'cache').converse_stream(**self.payload())['stream']
        list(source);source.close()
        saved=Ledger(self.folder).read()['requests'][0]
        self.assertEqual(saved['state'],'settled');self.assertEqual(saved['usage'],usage)
        self.assertEqual(saved['request_id'],'local-fake-id')

    def test_stream_without_usage_freezes_further_spend_even_if_not_iterated(self):
        ledger=Ledger(self.folder);client=self.client();client.converse_stream.return_value={'stream':iter([])}
        guard=CountedClient(client,ledger,'long')
        guard.converse_stream(**self.payload())['stream'].close()
        with self.assertRaises(DeskError):guard.converse_stream(**self.payload())
        self.assertEqual(client.converse_stream.call_count,1)
        self.assertEqual(ledger.read()['requests'][0]['state'],'unknown_usage')

    def test_case_cap_time_token_money_and_changed_binding_fail_closed(self):
        now=[1000.0];ledger=Ledger(self.folder,clock=lambda:now[0])
        seq=ledger.reserve('irrelevant',self.payload());ledger.settle(seq,{'inputTokens':1,'outputTokens':1})
        with self.assertRaises(DeskError):ledger.reserve('irrelevant',self.payload())
        now[0]+=1800
        with self.assertRaises(DeskError):ledger.reserve('long',self.payload())
        now[0]=1000.0
        value=ledger.read();value['requests'][0]['usage']={'inputTokens':500000,'outputTokens':1}
        from context_engineering.artifacts import atomic_write,encode
        atomic_write(ledger.path,encode(value))
        with self.assertRaises(DeskError):ledger.reserve('long',self.payload())
        value['requests'][0]['usage']={'inputTokens':1,'outputTokens':150000}
        atomic_write(ledger.path,encode(value))
        with self.assertRaises(DeskError):ledger.reserve('long',self.payload())
        value['binding']['model']='changed';atomic_write(ledger.path,encode(value))
        with self.assertRaises(DeskError):Ledger(self.folder)

    def test_ledger_lock_and_existing_pending_request_are_not_reset(self):
        ledger=Ledger(self.folder)
        with ledger.exclusive():
            with self.assertRaises(DeskError):
                with ledger.exclusive(): pass
        ledger.reserve('long',self.payload())
        with self.assertRaises(DeskError):Ledger(self.folder).reserve('long',self.payload())
        self.assertEqual(len(ledger.read()['requests']),1)

    def test_short_repair_is_explicit_once_and_preserves_original_requests(self):
        ledger=Ledger(self.folder)
        with self.assertRaises(DeskError):ledger.reserve('seed_fix',self.payload())
        with self.assertRaises(DeskError):ledger.enable_memory_repair()
        for case in ('seed','recall'):
            sequence=ledger.reserve(case,self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
        before=deepcopy(ledger.read()['requests'])
        ledger.enable_memory_repair();ledger.enable_memory_repair()
        self.assertEqual(ledger.read()['requests'],before)
        self.assertEqual(ledger.read()['binding'],binding())
        self.assertEqual(ledger.read()['repair_allowance']['extra_cap'],8)
        ledger.reserve('seed_fix',self.payload())

    def test_one_long_repair_retires_old_quotas_and_stops_at_110(self):
        ledger=Ledger(self.folder)
        with self.assertRaises(DeskError):ledger.enable_long_repair()
        def use(case,count):
            for _ in range(count):
                sequence=ledger.reserve(case,self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
        for case,count in [('seed',3),('irrelevant',1),('recall',3),('cache',3),('cleanup',3),('code',2)]:use(case,count)
        ledger.enable_memory_repair()
        for case,count in [('seed_fix',5),('recall_fix',3),('long',27)]:use(case,count)
        before=deepcopy(ledger.read()['requests'])
        ledger.enable_long_repair();ledger.enable_long_repair()
        self.assertEqual(ledger.read()['requests'],before)
        with self.assertRaises(DeskError):ledger.reserve('long',self.payload())
        with self.assertRaises(DeskError):ledger.reserve('code',self.payload())
        use('long_fix',60)
        self.assertEqual(len(ledger.read()['requests']),110)
        with self.assertRaises(DeskError):ledger.reserve('long_fix',self.payload())

    def test_plan_has_exact_minimum_case_sum_and_does_not_create_provider(self):
        from verify_live import main
        self.assertEqual(CAP,76)
        self.assertEqual(sum(binding()['cases'].values()),CAP)
        with patch('sys.argv',['verify_live.py']),patch('verify_live.make_client',side_effect=AssertionError('NO CLIENT')), \
             patch('verify_live.validate_route'),redirect_stdout(io.StringIO()):
            self.assertEqual(main(),0)

    def test_actual_fixture_sdk_paging_and_readonly_allowlist(self):
        from verify_live import configuration
        from mcp_client.connections import Connections
        from mcp_client.registry import MCPRegistry
        from context_engineering.policy import ContextRegistry
        folder=self.folder/'fixture';folder.mkdir()
        with Connections(configuration(folder,'long')) as connections:
            registry=ContextRegistry(MCPRegistry(connections,log_path=folder/'trace.jsonl'),directory=folder/'context')
            self.assertEqual(len(connections.discovery['fixture']['tools']),63)
            registry.execute(call('context_search',{'query':'advance_checkpoint'}))
            native=call('fixture__advance_checkpoint',{'index':1},'checkpoint_1')
            raw=registry.execute(native)
            self.assertTrue(raw['toolResult']['content'][0]['json']['ok'])
            reduced=registry.reduce_result(native,raw)['toolResult']['content'][0]['json']
            self.assertTrue(reduced['paged']);self.assertIn('index',reduced['preview'])
            self.assertEqual(json.loads((folder/'checkpoints.json').read_text())['completed'],[1])
        readonly=configuration(folder,'cleanup')
        self.assertEqual(readonly.servers['fixture'].allow_tools,['list_test_orders','catalog_summary'])


if __name__ == '__main__': unittest.main(verbosity=2)
