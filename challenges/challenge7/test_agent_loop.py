"""Offline native streams with real local tools/outbox; both SDK factories blocked."""
import contextlib
from copy import deepcopy
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'challenges/challenge6'))
from test_tool_calling import events, call
import desk
from model import DeskError
from agent_loop.drafting import DraftInput, write_draft
from agent_loop.engine import run
from agent_loop.limits import Limits
from agent_loop.tools import AgentBackends, AgentRegistry, tool_config
from tool_calling.backends import ToolError

FIXTURE = ROOT/'data/challenge7/customer-workflow.fixture.json'


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/'.desk', ignore_cleanup_errors=True)
        self.folder = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        for target in ['boto3.client', 'boto3.session.Session.client']:
            guard = patch(target, side_effect=AssertionError('NO NETWORK IN C7 OFFLINE TEST'))
            guard.start(); self.addCleanup(guard.stop)
        self.backend = AgentBackends(fixture_path=FIXTURE, outbox=self.folder/'outbox', retriever=self.retrieve)
        self.registry = AgentRegistry(backends=self.backend, log_path=self.folder/'trace.jsonl')

    def retrieve(self, query, **kwargs):
        self.assertTrue(kwargs['policies_only']); self.assertFalse(kwargs['rewrite'])
        text = (ROOT/'data/policies/shipping.md').read_text(encoding='utf-8')
        chunk = SimpleNamespace(chunk_id='shipping.md#0', source_file='shipping.md', text=text)
        return SimpleNamespace(chunks=[chunk], trace={'attribution': 'source text, retrieval selection stubbed'})

    def client(self, *streams):
        client = Mock()
        client.converse_stream.side_effect = [{'stream': stream} for stream in streams]
        return client

    def invoke(self, *streams, limits=None, **kwargs):
        client = self.client(*streams)
        result = run('Original request', client=client, model='offline-sonnet', registry=self.registry,
                     limits=limits or Limits(8, 120, 64000), **kwargs)
        return result, client

    def test_native_multistep_calls_and_exact_replay(self):
        result, client = self.invoke(events(call('list_orders', {'customer': 'Alder Packaging LLC', 'delayed_more_than_days': 5}, 'a'), reasoning=True),
            events(call('get_order', {'order_id': 'MS-10099'}, 'b')),
            events(call('check_stock', {'sku': 'MS-FST-0201'}, 'c')), events(text='Two delayed test orders; stock snapshot quantity 0.'))
        self.assertTrue(result['accepted']); self.assertEqual(result['provider_requests'], 4)
        request = client.converse_stream.call_args_list[1].kwargs
        self.assertEqual(request['messages'][0]['content'][0]['text'], 'Original request')
        self.assertEqual(request['messages'][1]['content'][0]['reasoningContent']['reasoningText']['signature'], 'signature-original')
        listing = request['messages'][2]['content'][0]['toolResult']['content'][0]['json']['data']
        self.assertEqual([r['order_id'] for r in listing['orders']], ['MS-10099', 'MS-10179'])
        self.assertEqual(request['modelId'], 'offline-sonnet')
        self.assertNotIn('additionalModelRequestFields', request)
        self.assertNotIn('private reasoning', self.registry.log_path.read_text())

    def test_complete_draft_roundtrip_and_no_send(self):
        body = 'Test apology for MS-10099 and MS-10179. Stock snapshot only. [shipping.md#0]'
        result, client = self.invoke(events(call('search_policies', {'query': 'delayed shipment verified facts'}, 'p')),
            events(call('draft_email', {'to': 'purchasing@alderpackaging.example', 'subject': 'Delayed orders', 'body': body}, 'd')),
            events(text='One local draft saved, not sent. [shipping.md#0]'))
        self.assertTrue(result['accepted']); self.assertEqual(len(result['draft_receipts']), 1)
        envelope = json.loads(next((self.folder/'outbox').glob('*.json')).read_text())
        self.assertEqual(envelope['body'], body); self.assertIs(envelope['sent'], False)
        self.assertNotIn(body, self.registry.log_path.read_text())

    def test_step_zero_one_and_last_valid_final(self):
        for steps in (0, 1):
            with self.subTest(steps=steps):
                result, client = self.invoke(events(call()), limits=Limits(steps, 120, 64000))
                self.assertFalse(result['accepted']); self.assertEqual(client.converse_stream.call_count, steps)
                self.assertEqual(result['operations'], [])
        result, _ = self.invoke(events(text='Hello'), limits=Limits(1, 120, 64000))
        self.assertTrue(result['accepted'])

    def test_mixed_batch_errors_and_correlated_results(self):
        result, client = self.invoke(events(call('get_order', {'order_id': 'MS-99999'}, 'a'),
            call('calculate', {'expression': '2+2'}, 'b'), call('unavailable', {}, 'c'), call('get_order', {'order_id': 'bad'}, 'd')),
            events(text='Unknown order handled; calculator 4.'))
        self.assertTrue(result['accepted']); self.assertEqual(result['failed_operations'], 3)
        returned = client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content']
        self.assertEqual([r['toolResult']['toolUseId'] for r in returned], ['a', 'b', 'c', 'd'])
        self.assertEqual(returned[1]['toolResult']['status'], 'success')

    def test_repeat_defaults_normalized_and_no_backend_rerun(self):
        with patch.object(self.backend, 'list_orders', wraps=self.backend.list_orders) as lookup:
            result, client = self.invoke(events(call('list_orders', {'customer': 'Alder Packaging LLC'}, 'a')),
                events(call('list_orders', {'limit': 20, 'customer': 'Alder Packaging LLC', 'cursor': 0, 'delayed_more_than_days': None}, 'b')),
                events(call('list_orders', {'customer': 'Alder Packaging LLC'}, 'c')))
            self.assertEqual(result['stop_reason'], 'repeated_tool_arguments'); self.assertEqual(lookup.call_count, 1)
            self.assertEqual(client.converse_stream.call_count, 3)

    def test_changed_query_research_is_allowed(self):
        result, _ = self.invoke(events(call('search_policies', {'query': 'shipping promises'}, 'a')),
            events(call('search_policies', {'query': 'shipping delay apology'}, 'b')), events(text='See [shipping.md#0].'))
        self.assertTrue(result['accepted']); self.assertEqual(len(result['operations']), 2)

    def test_conversation_wrapper_preserves_legacy_policy_validation(self):
        from agent_loop.legacy import LegacyRegistry
        from conversation_runtime import ConversationRegistry
        legacy = LegacyRegistry(self.registry)
        wrapped = ConversationRegistry(legacy, question='Read the shipping policy',
            execute=lambda call: self.fail('No host workflow was requested.'))
        selected = {'name': 'search_policies', 'input': {'query': 'shipping'}, 'toolUseId': 'policy'}
        result = wrapped.execute(selected)
        wrapped.observe(selected, result)
        self.assertTrue(legacy.used_policy)
        with self.assertRaises(DeskError):
            wrapped.validate_final('Policy answer without a citation.')
        with self.assertRaises(DeskError):
            wrapped.validate_final('Invented source [unknown.md#1].')
        wrapped.validate_final('See the returned policy [shipping.md#0].')

    def test_policy_passages_unchanged_and_full_diagnostics_persisted(self):
        result = self.backend.search_policies('shipping')
        self.assertNotIn('trace', result)
        text = (ROOT/'data/policies/shipping.md').read_text(encoding='utf-8')
        self.assertEqual(result['passages'][0], {'id': 'shipping.md#0', 'source': 'shipping.md', 'text': text})
        metadata = result['retrieval']; artifact = ROOT/'.desk/agent-retrieval'/metadata['diagnostic_trace_artifact']
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(), metadata['diagnostic_trace_sha256'])
        self.assertEqual(json.loads(artifact.read_text()), {'attribution': 'source text, retrieval selection stubbed'})
        self.assertEqual(result['provider_calls'], 0)

    def test_compact_thinking_supported_entry_path_without_routing_change(self):
        for selected, fields in [('global.anthropic.claude-sonnet-5-5', {'thinking': {'type': 'between_tools'}, 'output_config': {'effort': 'low'}}),
                                 ('us.moonshotai.kimi-k3.1', {'reasoning_effort': 'none'})]:
            args = desk.build_parser().parse_args(['ask', '--agent', '--agent-thinking', 'compact', 'Hello'])
            with patch('agent_loop.tools.AgentBackends', return_value=self.backend), patch('agent_loop.tools.AgentRegistry', return_value=self.registry), \
                 patch('agent_loop.engine.run', return_value={}) as coordinator:
                desk._agent_run('Hello', args, client='same-client', model=selected, history=[], emit=None)
            self.assertEqual(coordinator.call_args.kwargs['model_fields'], fields)
            self.assertEqual(coordinator.call_args.kwargs['client'], 'same-client')

    def test_draft_schema_fits_both_configured_providers_no_truncation(self):
        self.assertEqual(DraftInput.model_json_schema()['properties']['body']['maxLength'], 10000)
        with self.assertRaises(ValueError): DraftInput(to='a@example.com', subject='Test', body='x'*10001)

    def test_same_key_within_batch_and_new_call_ids(self):
        with patch.object(self.backend, 'calculate', wraps=self.backend.calculate) as calculate:
            result, client = self.invoke(events(call('calculate', {'expression': '4+4'}, 'a'), call('calculate', {'expression': '4+4'}, 'b')),
                events(text='Calculator result 8.'))
            self.assertTrue(result['accepted']); self.assertEqual(calculate.call_count, 1)
            ids = [r['toolResult']['toolUseId'] for r in client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content']]
            self.assertEqual(ids, ['a', 'b'])

    def test_native_ids_invalid_before_any_effect(self):
        result, _ = self.invoke(events(call('calculate', {'expression': '1+1'}, 'same'), call('calculate', {'expression': '3+3'}, 'same')))
        self.assertFalse(result['accepted']); self.assertEqual(result['operations'], [])
        result, _ = self.invoke(events(call('calculate', {'expression': '1+1'}, 'same')),
            events(call('calculate', {'expression': '3+3'}, 'same')))
        self.assertFalse(result['accepted']); self.assertEqual(len(result['operations']), 1)

    def test_unknown_usage_and_provider_failure_stop(self):
        stream = events(text='Not accepted'); stream[-1] = {'metadata': {'usage': {}}}
        result, client = self.invoke(stream)
        self.assertFalse(result['accepted']); self.assertTrue(result['usage_incomplete'])
        self.assertEqual(result['provider_requests'], 1); self.assertEqual(client.converse_stream.call_count, 1)

    def test_empty_truncation_bad_json_and_interruption(self):
        bad = events(call()); bad[2]['contentBlockDelta']['delta']['toolUse']['input'] = '{broken'
        for stream in [events(text=''), events(text='cut', stop='max_tokens'), bad]:
            result, _ = self.invoke(stream)
            self.assertFalse(result['accepted']); self.assertEqual(result['operations'], [])
        result, _ = self.invoke(transport=Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(result['status'], 'interrupted'); self.assertTrue(result['usage_incomplete'])

    def test_token_checkpoint_and_reservation(self):
        result, client = self.invoke(events(text='Never requested'), limits=Limits(8, 120, 1000))
        self.assertEqual(result['provider_requests'], 0)
        self.assertEqual(result['stop_reason'], 'output_reservation_exceeds_token_checkpoint')
        stream = events(call()); stream[-1]['metadata']['usage'] = {'inputTokens': 2000, 'outputTokens': 5}
        result, _ = self.invoke(stream, limits=Limits(8, 120, 1500))
        self.assertEqual(result['stop_reason'], 'token_checkpoint'); self.assertEqual(result['operations'], [])

    def test_cache_reasoning_usage_not_double_counted(self):
        stream = events(text='Hello')
        stream[-1]['metadata']['usage'] = {'inputTokens': 10, 'outputTokens': 5, 'cacheReadInputTokens': 20,
            'cacheWriteInputTokens': 3, 'totalTokens': 38, 'reasoningTokens': 4}
        result, _ = self.invoke(stream)
        self.assertEqual(result['reported_token_charge'], 38)

    def test_deadline_before_call_and_during_tool(self):
        ticks = iter([0, 121, 122])
        result, client = self.invoke(events(text='not called'), clock=lambda: next(ticks))
        self.assertEqual(result['stop_reason'], 'wall_clock_timeout'); self.assertEqual(client.converse_stream.call_count, 0)
        now = [0]
        original = self.backend.calculate
        def slow(**kw):
            now[0] = 121
            return original(**kw)
        with patch.object(self.backend, 'calculate', side_effect=slow):
            result, client = self.invoke(events(call('calculate', {'expression': '2+2'}, 'a'), call('get_order', {'order_id': 'MS-10099'}, 'b')),
                clock=lambda: now[0])
        self.assertEqual(len(result['operations']), 1); self.assertEqual(len(result['pending']), 1)
        self.assertEqual(client.converse_stream.call_count, 1)

    def test_invalid_citations_and_arithmetic_reject_final(self):
        for text in ['Unsupported [fake.md#9]', '2 * 3 = 9']:
            result, _ = self.invoke(events(text=text))
            self.assertFalse(result['accepted'])

    def test_snapshot_mutation_stops_before_effect(self):
        with patch.object(self.backend, 'assert_snapshot', side_effect=ToolError('source_changed', 'Snapshot changed')):
            result, client = self.invoke(events(text='not called'))
        self.assertFalse(result['accepted']); self.assertEqual(client.converse_stream.call_count, 0)

    def test_receipt_survives_synthesis_failure(self):
        args = {'to': 'purchasing@alderpackaging.example', 'subject': 'Test', 'body': 'Test draft'}
        result, _ = self.invoke(events(call('draft_email', args, 'a')), events(text='cut', stop='max_tokens'))
        self.assertFalse(result['accepted']); self.assertEqual(len(result['draft_receipts']), 1)
        self.assertEqual(len(list((self.folder/'outbox').glob('*.json'))), 1)

    def test_draft_hash_dedup_new_run_and_no_overwrite(self):
        args = DraftInput(to='purchasing@alderpackaging.example', subject='Test', body=' Exact Unicode body தமிழ்\n')
        first = write_draft(self.folder/'drafts', args)
        path = self.folder/'drafts'/first['file']; original = path.read_bytes()
        second = write_draft(self.folder/'drafts', args)
        self.assertTrue(second['reused']); self.assertEqual(path.read_bytes(), original)
        self.assertEqual(json.loads(original)['body'], args.body)
        saved = json.loads(original); saved['body'] = 'conflict'; path.write_text(json.dumps(saved))
        with self.assertRaises(ToolError): write_draft(self.folder/'drafts', args)
        self.assertEqual(json.loads(path.read_text())['body'], 'conflict')

    def test_outbox_validation_and_publication_failure(self):
        for args in [dict(to='missing', subject='x', body='x'), dict(to='a@example.com', subject='x\r\nBcc: a', body='x'),
                     dict(to='a@example.com', subject='x', body='\x00')]:
            with self.assertRaises(ValueError): DraftInput(**args)
        args = DraftInput(to='a@example.com', subject='x', body='x')
        with patch('agent_loop.drafting.os.rename' if os.name == 'nt' else 'agent_loop.drafting.os.link', side_effect=OSError('disk/full/unsupported')):
            with self.assertRaises(ToolError): write_draft(self.folder/'drafts', args)
        self.assertEqual(list((self.folder/'drafts').iterdir()), [])

    def test_actual_publication_primitive_refuses_existing_destination(self):
        source, target = self.folder/'source.tmp', self.folder/'target.json'
        source.write_bytes(b'new'); target.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            if os.name == 'nt': os.rename(source, target)
            else: os.link(source, target)
        self.assertEqual(target.read_bytes(), b'original')

    def test_trace_failure_stops_and_write_receipt_is_retained(self):
        args = {'to': 'a@example.com', 'subject': 'Test', 'body': 'Test'}
        original = self.registry.record
        def fail_result(event):
            if event['event'] == 'result': raise DeskError('Audit persistence failed')
            original(event)
        with patch.object(self.registry, 'record', side_effect=fail_result):
            result, client = self.invoke(events(call('draft_email', args, 'a')))
        self.assertFalse(result['accepted']); self.assertEqual(len(result['draft_receipts']), 1)
        self.assertEqual(client.converse_stream.call_count, 1)

    def test_readonly_paging_and_unknown_promises(self):
        result = self.backend.list_orders('Alder Packaging LLC', 0, 1, 5)
        self.assertEqual(result['total_matches'], 2); self.assertEqual(result['next_cursor'], 1)
        self.assertEqual(self.backend.list_orders('Alder Packaging LLC', 1, 1, 5)['orders'][0]['order_id'], 'MS-10179')
        canonical = AgentBackends(outbox=self.folder/'other')
        result = canonical.list_orders('Alder Packaging LLC', 0, 20, 5)
        self.assertEqual(result['total_matches'], 0); self.assertGreater(result['unknown_active_promises'], 0)

    def test_cost_requires_prices_and_stops_before_output_reservation(self):
        with self.assertRaises(DeskError): Limits(8, 120, 64000, cost_budget=Decimal('1'))
        prices = {k: Decimal('1') for k in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens']}
        result, client = self.invoke(events(text='not called'), limits=Limits(8, 120, 64000, cost_budget=Decimal('.000001'), prices=prices))
        self.assertEqual(client.converse_stream.call_count, 0)
        self.assertEqual(result['stop_reason'], 'output_reservation_exceeds_cost_checkpoint')

    def test_failed_protocol_keeps_available_usage(self):
        result, _ = self.invoke(events(text='truncated', stop='max_tokens'))
        self.assertFalse(result['usage_incomplete'])
        self.assertEqual(result['reported_token_charge'], 15)
        self.assertEqual(result['usage']['inputTokens'], 10)

    def test_stopped_native_calls_are_logged_without_execution(self):
        result, _ = self.invoke(events(call('draft_email', {'to': 'a@example.com', 'subject': 'Test', 'body': 'private body'}, 'd')),
                                limits=Limits(1, 120, 64000))
        log = self.registry.log_path.read_text()
        self.assertIn('native_requested', log); self.assertNotIn('private body', log)
        self.assertEqual(result['draft_receipts'], []); self.assertFalse((self.folder/'outbox').exists())

    def test_uncertain_write_stops_without_another_model_call(self):
        with patch('agent_loop.tools.write_draft', side_effect=ToolError('draft_write_failed', 'Inspect outbox')):
            result, client = self.invoke(events(call('draft_email', {'to': 'a@example.com', 'subject': 'Test', 'body': 'Test'}, 'd')))
        self.assertEqual(result['stop_reason'], 'draft_write_failed')
        self.assertEqual(len(result['uncertain_effects']), 1); self.assertEqual(client.converse_stream.call_count, 1)

    def test_invalid_limit_values_and_sdk_retry_config(self):
        for kwargs in [{'max_steps': True}, {'max_steps': -1}, {'seconds': float('inf')}, {'token_budget': -1}, {'output_tokens': 0}]:
            with self.assertRaises(DeskError): Limits(**{**dict(max_steps=8, seconds=120, token_budget=64000), **kwargs})
        client = self.client(events(text='not requested')); client.meta.config.retries = {'total_max_attempts': 2}
        with self.assertRaises(DeskError):
            run('Test', client=client, model='offline', registry=self.registry, limits=Limits(8,120,64000))
        client.converse_stream.assert_not_called()

    def test_source_index_and_citation_body_conflicts_stop(self):
        count = [0]
        def changed(query, **kwargs):
            count[0] += 1
            return SimpleNamespace(chunks=[SimpleNamespace(chunk_id='shipping.md#0', source_file='shipping.md', text='different '+str(count[0]))], trace={})
        self.backend.retriever = changed
        result, client = self.invoke(events(call('search_policies', {'query': 'first'}, 'a')),
            events(call('search_policies', {'query': 'second'}, 'b')))
        self.assertFalse(result['accepted']); self.assertIn('changed content', result['stop_reason'])
        self.assertEqual(client.converse_stream.call_count, 2)

    def test_unknown_recipient_is_error_no_draft(self):
        result, _ = self.invoke(events(call('draft_email', {'subject': 'Test', 'body': 'Test'}, 'd')),
                                events(text='Please supply the recipient. No draft was created.'))
        self.assertTrue(result['accepted']); self.assertEqual(result['failed_operations'], 1)
        self.assertEqual(result['draft_receipts'], [])

    def test_save_load_reset_does_not_resume_native_or_draft_work(self):
        captured = []
        saved = {'messages': [{'role': 'user', 'content': [{'text': 'prior accepted question'}]},
                             {'role': 'assistant', 'content': [{'text': 'prior accepted answer'}]}], 'total_in': 1, 'total_out': 1}
        with patch('desk.load_session', return_value=deepcopy(saved)), patch('desk.save_session', side_effect=lambda n,s: captured.append(deepcopy(s)) or 'saved'):
            client, _, _, errors = self.chat([events(text='Hello')], ['/load existing', 'Hello', '/save first', '/reset', '/save empty', '/exit'])
        self.assertFalse(errors); self.assertEqual(client.converse_stream.call_count, 1)
        self.assertEqual(len(captured[0]['messages']), 4); self.assertEqual(captured[1]['messages'], [])
        self.assertEqual(self.backend.receipts, [])

    def test_agent_mode_skill_workflows_remain_direct_commands(self):
        names = [x['toolSpec']['name'] for x in tool_config()['tools']]
        self.assertNotIn('structured_output', names); self.assertNotIn('ingest_policies', names)
        result, _ = self.invoke(events(call('structured_output', {'source': 'data/emails'}, 's')),
                                events(text='Use /structured-output with your selected source.'))
        self.assertTrue(result['accepted']); self.assertEqual(result['failed_operations'], 1)

    def test_canonical_history_only_and_no_silent_trimming(self):
        for history in [[{'role': 'user', 'content': [{'text': 'unfinished'}]}],
                        [{'role': 'user', 'content': [{'toolResult': {}}]}, {'role': 'assistant', 'content': [{'text': 'x'}]}]]:
            with self.assertRaises(DeskError): self.invoke(events(text='not called'), history=history)

    def test_malformed_loaded_history_is_a_clear_error(self):
        for history in ['wrong', ['wrong'], [{'role': 'user', 'content': ['wrong']}]]:
            with self.assertRaises(DeskError): self.invoke(events(text='not called'), history=history)

    def test_invalid_fixture_never_silently_uses_canonical_data(self):
        path = self.folder/'invalid.json'
        for payload in ['{}', '[]', '{malformed']:
            path.write_text(payload)
            with self.assertRaises(DeskError): AgentBackends(fixture_path=path)
        with self.assertRaises(DeskError): AgentBackends(fixture_path=self.folder/'absent.json')

    def test_cli_parser_and_eight_commands(self):
        from chat_commands import command_catalog
        parser = desk.build_parser()
        args = parser.parse_args(['chat', '--agent'])
        self.assertTrue(args.agent); self.assertEqual(args.agent_steps, 8)
        self.assertEqual(args.agent_seconds, 120); self.assertEqual(args.agent_token_budget, 64000)
        self.assertFalse(parser.parse_args(['chat']).agent)
        self.assertEqual(len(command_catalog(parser)), 8)
        self.assertEqual(len(tool_config()['tools']), 7)

    def chat(self, streams, inputs):
        client = self.client(*streams)
        output, errors = io.StringIO(), io.StringIO()
        from agent_loop.engine import run as actual
        def local_run(question, args, **kwargs):
            return actual(question, registry=self.registry, limits=desk._agent_limits(args, kwargs['model']),
                          on_text=kwargs.pop('emit'), **kwargs)
        with patch('chat_commands.chat_reader', return_value=Mock(side_effect=inputs)), patch('desk.get_model', return_value='chat-sonnet'), \
             patch('desk.make_client', return_value=client) as factory, patch('desk._agent_run', side_effect=local_run), \
             patch('presentation.enabled', return_value=False), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            desk.cmd_chat(desk.build_parser().parse_args(['chat', '--direct', '--agent']))
        return client, factory, output.getvalue(), errors.getvalue()

    def test_actual_chat_no_double_selection_and_successful_session(self):
        captured = {}
        with patch('desk.save_session', side_effect=lambda name, state: captured.update(deepcopy(state)) or 'saved'):
            client, factory, output, errors = self.chat([events(call('calculate', {'expression': '2+2'}, 'a')), events(text='Calculator returned 4.')],
                                                       ['Calculate 2+2', '/save test', '/exit'])
        self.assertEqual(client.converse_stream.call_count, 2); self.assertEqual(factory.call_args.kwargs['purpose'], 'chat')
        self.assertEqual(len(captured['messages']), 2); self.assertEqual(captured['messages'][-1]['content'][0]['text'], 'Calculator returned 4.')
        self.assertFalse(errors)

    def test_chat_partial_not_saved_and_reset_local(self):
        captured = {}
        with patch('desk.save_session', side_effect=lambda name, state: captured.update(deepcopy(state)) or 'saved'):
            client, factory, output, errors = self.chat([events(text='Cut', stop='max_tokens')], ['Test', '/save test', '/reset', '/exit'])
        self.assertEqual(captured['messages'], []); self.assertIn('not saved', errors)
        self.assertEqual(client.converse_stream.call_count, 1)

    def test_explicit_agent_task_routing(self):
        client = self.client(events(text='A direct answer.'))
        with patch('desk.get_model', return_value='task-kimi') as model, patch('desk.make_client', return_value=client) as factory, \
             patch('presentation.enabled', return_value=False), patch('desk._agent_run', return_value={
                 'accepted': True, 'text': 'A direct answer.', 'usage': {'inputTokens': 1, 'outputTokens': 1}, 'provider_requests': 1, 'trace': 'local'}), \
             contextlib.redirect_stdout(io.StringIO()):
            desk.cmd_agent_ask(desk.build_parser().parse_args(['ask', '--agent', 'Hello']))
        self.assertEqual(model.call_args.kwargs['purpose'], 'task'); self.assertEqual(factory.call_args.kwargs['purpose'], 'task')

    def test_explicit_cli_actual_agent_pipeline(self):
        client = self.client(events(call('calculate', {'expression': '340 * 1875 * (1 - 12 / 100)'}, 'calc')),
                             events(text='Calculator result: 561000.00.'))
        with patch('desk.get_model', return_value='task-kimi'), patch('desk.make_client', return_value=client), \
             patch('agent_loop.tools.AgentBackends', return_value=self.backend), \
             patch('agent_loop.tools.AgentRegistry', return_value=self.registry), patch('presentation.enabled', return_value=False), \
             contextlib.redirect_stdout(io.StringIO()):
            result = desk.cmd_ask(desk.build_parser().parse_args(['ask', '--direct', '--agent', 'Calculate discount']))
        self.assertTrue(result['accepted']); self.assertEqual(result['provider_requests'], 2)
        self.assertEqual(client.converse_stream.call_args.kwargs['modelId'], 'task-kimi')


if __name__ == '__main__': unittest.main(verbosity=2)
