"""C9 host invariants and real SDK memory restart; all inference factories blocked."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from support import ROOT, LocalRegistry, call, config, response
from agent_loop.engine import PROMPT, run
from agent_loop.limits import Limits, usage_charge
from context_engineering.artifacts import Artifacts, encode
from context_engineering.memory import Memory
from context_engineering.policy import ContextRegistry, meter
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from model import DeskError, stream_tool_turn, supports_agent_cache


class ContextTests(unittest.TestCase):
    def setUp(self):
        base = ROOT/'.desk/c9-tests'
        base.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=base)
        self.folder = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)
        self.a = patch('boto3.client', side_effect=AssertionError('NO INFERENCE')).start()
        self.b = patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE')).start()
        self.addCleanup(patch.stopall)

    def context(self, **kwargs):
        return ContextRegistry(LocalRegistry(), directory=self.folder/'context', **kwargs)

    def test_unicode_payload_pages_reconstruct_exact_values(self):
        store = Artifacts(self.folder/'payload')
        value = {'id': 'MS-10422', 'price': '0.10', 'units': '箱', 'source': 'shipping.md#2',
                 'text': 'தமிழ்🙂'*1800, 'unknown_date': None}
        descriptor = store.put(value)
        offset, chunks = 0, []
        while offset is not None:
            page = store.read(descriptor['handle'], offset, 431)
            chunks.append(page['text']); offset = page['next_offset']
        self.assertEqual(json.loads(''.join(chunks)), value)
        end = descriptor['characters']
        self.assertEqual(store.read(descriptor['handle'], end)['text'], '')
        for handle, offset, length in [('../.env', 0, 20), (descriptor['handle'], -1, 20),
                (descriptor['handle'], 0, 2049), (descriptor['handle'], True, 20),
                (descriptor['handle'], end+1, 20)]:
            with self.assertRaises(ValueError): store.read(handle, offset, length)

    def test_foreign_handle_and_edited_payload_are_rejected(self):
        first, second = Artifacts(self.folder/'one'), Artifacts(self.folder/'two')
        descriptor = first.put({'value': 'exact'})
        with self.assertRaises(ValueError): second.read(descriptor['handle'])
        path = first.directory/(descriptor['handle']+'.json')
        path.write_bytes(path.read_bytes().replace(b'exact', b'wrong'))
        with self.assertRaises(DeskError): first.read(descriptor['handle'])

    def test_storage_cap_and_failed_notes_are_not_silent(self):
        store = Artifacts(self.folder/'payload')
        good = {'decisions': ['retain MS-10422'], 'open_items': ['stock'], 'ids': ['shipping.md#2']}
        store.write_notes(good)
        with self.assertRaises(ValueError): store.write_notes({'decisions': ['x'*200], 'open_items': [], 'ids': []})
        self.assertEqual(store.read_notes(), good)
        with patch('context_engineering.artifacts.os.replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError): store.write_notes({'decisions': [], 'open_items': [], 'ids': []})
        self.assertEqual(store.read_notes(), good)
        store.MAX_ITEM = 10
        with self.assertRaises(DeskError): store.put('x'*20)

    def test_meter_counts_arguments_reasoning_results_once(self):
        message = response(native=call('remote__measure', {'value': 'a'*400}), reasoning=True)['message']
        result = LocalRegistry().execute(call('remote__measure', {'value': 'b'*1000}))
        measured = meter('system', {'tools': []}, [message, {'role': 'user', 'content': [result]}])
        self.assertEqual(measured['estimated_input_tokens'], sum(measured['categories'].values()))
        self.assertGreater(measured['categories']['tool_results'], measured['categories']['history'])
        self.assertIn('not provider', measured['method'])

    def test_binary_reasoning_is_metered_and_never_archived(self):
        registry = self.context(threshold=4000)
        messages = [{'role': 'user', 'content': [{'text': 'task'}]},
            {'role': 'assistant', 'content': [{'reasoningContent': {'redactedContent': b'PRIVATE_BINARY'*2000}},
                {'toolUse': call('remote__measure', {'value': 'exact'}, 'redacted_id')}]},
            {'role': 'user', 'content': [registry.original.execute(call('remote__measure', {'value': 'exact'}, 'redacted_id'))]}]
        registry.before_request(messages, question='task', output_tokens=1024, step=2)
        self.assertEqual(registry.compactions, 1)
        self.assertNotIn('reasoningContent', json.dumps(messages))
        for path in registry.artifacts.directory.glob('payload_*.json'):
            self.assertNotIn('PRIVATE_BINARY', path.read_text(encoding='utf-8'))

    def test_unicode_read_page_is_not_recursively_rearchived(self):
        registry = self.context()
        descriptor = registry.artifacts.put({'text': 'தமிழ்🙂'*5000})
        native = call('context_read', {'handle': descriptor['handle'], 'length': 2048})
        result = registry.execute(native)
        self.assertGreater(len(encode(result)), 4096)
        self.assertEqual(registry.reduce_result(native, deepcopy(result)), result)
        self.assertIsNotNone(result['toolResult']['content'][0]['json']['data']['next_offset'])

    def test_search_pages_evict_selected_definitions_without_executing(self):
        local = LocalRegistry()
        template = local.configuration()['tools'][0]
        definitions = []
        for i in range(30):
            item = deepcopy(template)
            item['toolSpec']['name'] = f'unfamiliar__measure_{i:02d}'
            definitions.append(item)
        local.configuration = lambda: {'tools': definitions}
        registry = ContextRegistry(local, directory=self.folder/'context')
        first = registry.execute(call('context_search', {'query': 'measure'}))
        data = first['toolResult']['content'][0]['json']['data']
        self.assertEqual(len(data['matches']), 8)
        self.assertEqual(data['next_offset'], 8)
        registry.execute(call('context_search', {'query': 'measure', 'offset': 8}))
        self.assertNotIn(data['matches'][0]['name'], registry.selected)
        self.assertEqual(len(registry.configuration()['tools']), 11)
        self.assertEqual(local.calls, [])

    def test_whole_multiple_call_batch_remains_paired_until_rebase(self):
        registry = self.context()
        registry.execute(call('context_search', {'query': 'measure'}))
        messages = [{'role': 'user', 'content': [{'text': 'task'}]}]
        registry.before_request(messages, question='task', output_tokens=1024, step=1)
        natives = [call('remote__measure', {'value': 'MS-1'}, 'first'), call('remote__measure', {'value': 'MS-2'}, 'second')]
        messages += [{'role': 'assistant', 'content': [{'toolUse': n} for n in natives]},
                     {'role': 'user', 'content': [registry.original.execute(n) for n in natives]}]
        expected = deepcopy(messages)
        registry.before_request(messages, question='task', output_tokens=1024, step=2)
        self.assertEqual(messages, expected)
        registry._compact(messages, reason='test_archive_pair_integrity')
        archive = next(registry.artifacts.directory.glob('payload_*.json'))
        saved = json.loads(archive.read_text(encoding='utf-8'))
        self.assertEqual([b['toolUse']['toolUseId'] for b in saved[1]['content']], ['first', 'second'])
        self.assertEqual([b['toolResult']['toolUseId'] for b in saved[2]['content']], ['first', 'second'])

    def test_compaction_keeps_latest_actual_progress_without_domain_schema(self):
        registry=self.context()
        registry.question='Continue the unfamiliar task.'
        registry.current_step=40
        native=call('remote__measure',{'index':37},'checkpoint_id')
        result={'toolResult':{'toolUseId':'checkpoint_id','status':'success','content':[{'json':{
            'ok':True,'paged':True,'handle':'payload_'+'a'*64,
            'preview':'{"index":37,"receipt":"checkpoint-37","detail":"..."}'}}]}}
        messages=[{'role':'user','content':[{'text':registry.question}]},
                  response(native=native,reasoning=True)['message'],{'role':'user','content':[result]}]
        registry._compact(messages,reason='progress-regression')
        self.assertEqual(registry.summary['recent_call_ids'][-1]['input'],{'index':37})
        recent=registry.summary['recent_tool_results'][-1]
        self.assertEqual(recent['call_id'],'checkpoint_id')
        self.assertIn('checkpoint-37',json.dumps(recent))
        self.assertNotIn('PRIVATE_FIXTURE_REASONING',json.dumps(messages))
        self.assertEqual(registry.summary['completed_model_responses'],39)
        self.assertEqual(registry.summary['next_model_response'],40)
        self.assertIn('Do not restart',registry.summary['continuation'])

    def test_search_is_required_and_bounded(self):
        registry = self.context()
        self.assertEqual(len(registry.configuration()['tools']), 3)
        denied = registry.execute(call('remote__measure', {'value': 'x'}))
        self.assertFalse(denied['toolResult']['content'][0]['json']['ok'])
        self.assertEqual(registry.original.calls, [])
        found = registry.execute(call('context_search', {'query': 'measure'}))
        self.assertIn('remote__measure', json.dumps(found))
        good = registry.execute(call('remote__measure', {'value': 'x'}))
        self.assertTrue(good['toolResult']['content'][0]['json']['ok'])
        registry.execute(call('context_search', {'query': 'no_matching_term_987'}))
        self.assertIn('remote__measure', registry.selected)

    def test_control_schema_rejects_extra_and_wrong_types(self):
        registry = self.context()
        for args in [{'query': 'measure', 'extra': True}, {'query': 'measure', 'offset': '0'},
                     {'query': ''}, {'query': 'x'*201}]:
            with self.subTest(args=args):
                result = registry.execute(call('context_search', args))
                self.assertFalse(result['toolResult']['content'][0]['json']['ok'])

    def test_result_hygiene_preserves_native_identity_and_host_fatal(self):
        registry = self.context()
        native = call('remote__measure', {'value': 'a'*8000})
        result = registry.original.execute(native)
        result['_fatal'] = 'source_changed'
        self.assertEqual(registry.observe(native, result), 'source_changed')
        compact = registry.reduce_result(native, result)
        self.assertEqual(compact['toolResult']['toolUseId'], native['toolUseId'])
        data = compact['toolResult']['content'][0]['json']
        self.assertTrue(data['paged'])
        self.assertLess(len(encode(compact)), 4096)
        pieces, offset = [], 0
        while offset is not None:
            page = registry.artifacts.read(data['handle'], offset)
            pieces.append(page['text']); offset = page['next_offset']
        self.assertEqual(json.loads(''.join(pieces)), result['toolResult']['content'][0]['json'])

    def test_threshold_preserves_goal_notes_and_exact_archive_without_reasoning(self):
        registry = self.context(threshold=4000)
        notes = {'decisions': ['Courier DHL; price 0.10 per box'], 'open_items': ['MS-10422 stock'], 'ids': ['shipping.md#2']}
        registry.artifacts.write_notes(notes)
        original = 'NEVER SEND. Reference C9-ORIGINAL-731'
        messages = [{'role': 'user', 'content': [{'text': original}]}]
        for i in range(7):
            messages.extend([response(native=call('remote__measure', {'value': str(i)+'x'*1800}, 'id_'+str(i)), reasoning=True)['message'],
                {'role': 'user', 'content': [registry.original.execute(call('remote__measure', {'value': 'y'*1800}, 'id_'+str(i)))]}])
        registry.before_request(messages, question=original, output_tokens=1024, step=8)
        self.assertEqual(messages[0]['content'][0]['text'], original)
        self.assertEqual(registry.summary['notes'], notes)
        self.assertNotIn('reasoningContent', json.dumps(messages))
        path = next(registry.artifacts.directory.glob('payload_*.json'))
        saved = path.read_text(encoding='utf-8')
        self.assertIn('id_0', saved)
        self.assertNotIn('PRIVATE_FIXTURE_REASONING', saved)
        self.assertLess(registry.meters[-1]['estimated_input_tokens']+1024, 4000)

    def test_unchanged_signed_prefix_is_replayed_exactly(self):
        registry = self.context()
        registry.execute(call('context_search', {'query': 'measure'}))
        messages = [{'role': 'user', 'content': [{'text': 'task'}]}]
        registry.before_request(messages, question='task', output_tokens=1024, step=1)
        messages.extend([response(native=call('remote__measure', {'value': 'x'}), reasoning=True)['message'],
                         {'role': 'user', 'content': [registry.original.execute(call('remote__measure', {'value': 'x'}))]}])
        expected = deepcopy(messages)
        registry.before_request(messages, question='task', output_tokens=1024, step=2)
        self.assertEqual(messages, expected)
        self.assertEqual(registry.compactions, 0)

    def test_schema_change_starts_unsigned_fresh_generation(self):
        registry = self.context()
        messages = [{'role': 'user', 'content': [{'text': 'task'}]}]
        registry.before_request(messages, question='task', output_tokens=1024, step=1)
        messages.extend([response(native=call('context_search', {'query': 'measure'}), reasoning=True)['message'],
                         {'role': 'user', 'content': [registry.execute(call('context_search', {'query': 'measure'}))]}])
        registry.before_request(messages, question='task', output_tokens=1024, step=2)
        self.assertEqual(registry.compactions, 1)
        self.assertNotIn('reasoningContent', json.dumps(messages))
        self.assertEqual(messages[0]['content'][0]['text'], 'task')

    def test_pinned_task_over_threshold_fails_before_inference(self):
        registry = self.context(threshold=4000)
        calls = []
        result = run('x'*20000, client=object(), model='SCRIPTED', registry=registry,
                     limits=Limits(3, 30, 10000), transport=lambda *a, **kw: calls.append(True))
        self.assertFalse(result['accepted'])
        self.assertEqual(calls, [])
        self.assertIn('threshold', result['stop_reason'])

    def test_duplicate_native_ids_still_fail_across_generations(self):
        registry = self.context()
        step = 0
        def transport(*args, **kwargs):
            nonlocal step
            step += 1
            return response(native=call('context_search' if step == 1 else 'remote__measure',
                {'query': 'measure'} if step == 1 else {'value': 'x'}, 'duplicate'), reasoning=True)
        result = run('task', client=object(), model='SCRIPTED', registry=registry,
                     limits=Limits(4, 30, 10000), transport=transport)
        self.assertFalse(result['accepted'])
        self.assertIn('reused', result['stop_reason'])
        self.assertEqual(registry.original.calls, [])

    def test_stateful_notes_are_reread_instead_of_reusing_cached_results(self):
        registry = self.context()
        steps = []
        activity = []
        def transport(client, model, messages, *args, **kwargs):
            steps.append(deepcopy(messages))
            n = len(steps)
            if n == 4: return response(text='done')
            notes = {'decisions': [str(n)], 'open_items': [], 'ids': []}
            return response(native=call('context_notes', {} if n in {1, 3} else {'notes': notes}, 'call_'+str(n)))
        result = run('task', client=object(), model='SCRIPTED', registry=registry,
                     limits=Limits(5, 30, 10000), transport=transport, progress=activity.append)
        self.assertTrue(result['accepted'])
        last = steps[-1][-1]['content'][0]['toolResult']['content'][0]['json']
        self.assertEqual(last['data']['notes']['decisions'], ['2'])
        self.assertFalse(any(operation['reused'] for operation in result['operations']))
        self.assertEqual([event['status'] for event in activity if 'status' in event],
                         ['running', 'completed'] * 3)
        self.assertTrue(all(event['message'] for event in activity))

    def test_archive_failure_does_not_relabel_executed_tool_as_pending(self):
        registry = self.context()
        count = 0
        def transport(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 1:
                return response(native=call('context_search', {'query': 'measure'}, 'search'))
            return response(native=call('remote__measure', {'value': 'x'*8000}, 'executed'))
        with patch.object(registry.artifacts, 'put', side_effect=OSError('local disk full')):
            result = run('task', client=object(), model='SCRIPTED', registry=registry,
                         limits=Limits(4, 30, 10000), transport=transport)
        self.assertFalse(result['accepted'])
        self.assertEqual(len(registry.original.calls), 1)
        self.assertEqual(result['completed_operations'], 2)  # Search plus executed remote call.
        self.assertEqual(result['pending'], [])
        self.assertEqual(result['operations'][-1]['call_id'], 'executed')
        self.assertGreater(result['operations'][-1]['original_result_bytes'], 4096)

    def test_cache_counterfactual_uses_four_rates(self):
        registry = self.context(cache_prompt=True)
        usage = {'inputTokens': 100, 'outputTokens': 20, 'cacheReadInputTokens': 800, 'cacheWriteInputTokens': 100}
        prices = dict(zip(usage, map(Decimal, ['3', '15', '0.3', '3.75'])))
        report = registry.context_report(usage=usage, prices=prices)
        self.assertEqual(usage_charge(usage), 1020)
        self.assertEqual(Decimal(report['reported_usage_cost_usd']), Decimal('0.001215'))
        self.assertEqual(Decimal(report['same_input_uncached_cost_usd']), Decimal('0.0033'))
        self.assertEqual(Decimal(report['cache_saving_usd']), Decimal('0.002085'))
        self.assertIsNone(registry.context_report(usage=usage)['cache_saving_usd'])

    def test_cache_request_shapes_and_default_off(self):
        class Client:
            def __init__(self): self.requests = []
            def converse_stream(self, **kwargs):
                self.requests.append(deepcopy(kwargs))
                return {'stream': iter([
                    {'contentBlockDelta': {'contentBlockIndex': 0, 'delta': {'text': 'done'}}},
                    {'contentBlockStop': {'contentBlockIndex': 0}}, {'messageStop': {'stopReason': 'end_turn'}},
                    {'metadata': {'usage': {'inputTokens': 5, 'outputTokens': 1, 'cacheReadInputTokens': 2}}}])}
        client, tools = Client(), LocalRegistry().configuration()
        for enabled in (False, True):
            result = stream_tool_turn(client, 'global.anthropic.claude-sonnet-5-5',
                [{'role': 'user', 'content': [{'text': 'task'}]}], 1024, 'stable system', tool_config=tools, prompt_cache=enabled)
            request = client.requests[-1]
            self.assertEqual(any('cachePoint' in b for b in request['system']), enabled)
            self.assertEqual(any('cachePoint' in b for b in request['toolConfig']['tools']), enabled)
            self.assertEqual(result['usage']['cacheReadInputTokens'], 2)
        self.assertFalse(any('cachePoint' in b for b in tools['tools']))
        for model in ['moonshotai.kimi-k3.1', 'anthropic.claude-sonnet-5-50',
                      'xanthropic.claude-sonnet-5-5', 'anthropic.claude-sonnet-5-5-custom']:
            with self.subTest(model=model), self.assertRaises(DeskError):
                stream_tool_turn(client, model, [], 1024, 'system', tool_config=tools, prompt_cache=True)
        for model in ['anthropic.claude-sonnet-5-5', 'global.anthropic.claude-sonnet-5-5',
                      'us.anthropic.claude-sonnet-5-5:0']:
            self.assertTrue(supports_agent_cache(model))
        self.assertEqual(len(client.requests), 2)

    def test_options_and_eight_slash_contract(self):
        from chat_commands import command_catalog
        from desk import _validate_context_options, build_parser
        parser = build_parser()
        self.assertEqual(set(command_catalog(parser)), {'ask', 'chat', 'reset', 'exit', 'load', 'save', 'structured-output', 'ingest'})
        for argv in [['ask', 'task', '--context-engineering'], ['chat', '--agent-cache'],
                     ['chat', '--agent', '--mcp-config', 'example.json', '--context-engineering', '--context-threshold', '0']]:
            with self.assertRaises(DeskError): _validate_context_options(parser.parse_args(argv))
        _validate_context_options(parser.parse_args(['chat', '--mcp-config', 'example.json',
                                  '--context-engineering']), conversation=True)

    def test_conversation_workflow_keeps_context_discovery_and_full_terminal_result(self):
        from conversation_runtime import ConversationRegistry
        executed = []
        def workflow(native):
            executed.append(native)
            return {'text': 'Validated output ' + 'x'*80000, 'provider_requests': 1,
                    'usage': {'inputTokens': 7, 'outputTokens': 3},
                    'requests': [{'usage': {'inputTokens': 7, 'outputTokens': 3}}]}
        registry = ContextRegistry(ConversationRegistry(LocalRegistry(), question='policy', execute=workflow),
                                   directory=self.folder/'conversation')
        self.assertIn('answer_documents', registry.catalog)
        registry.selected = ['answer_documents']
        result = run('policy', client=None, model='offline', registry=registry,
                     limits=Limits(max_steps=3, seconds=30, token_budget=10000, output_tokens=128),
                     transport=lambda *a, **kw: response(native=call('answer_documents')))
        self.assertTrue(result['accepted'], result)
        self.assertEqual(len(executed), 1)
        self.assertGreater(result['operations'][0]['result_bytes'], 80000)
        self.assertEqual(result['workflow_provider_requests'], 1)

    def test_customer_memory_revision_restart_isolation_and_never_store(self):
        path = self.folder/'memory.sqlite3'
        a, b = Memory(path, 'A'), Memory(path, 'B')
        written = a.write('preferred_courier', 'DHL', 'a'*32)
        self.assertEqual(written['revision'], 1)
        self.assertFalse(b.read('preferred_courier')['found'])
        self.assertEqual(Memory(path, 'A').read('preferred_courier')['preference']['value'], 'DHL')
        for key, value, source in [('raw_email', 'DHL', 'a'*32), ('preferred_courier', 'secret-token', 'a'*32),
                                  ('preferred_courier', 'DHL', 'raw email body')]:
            with self.assertRaises(ValueError): a.write(key, value, source)
        with self.assertRaises(ValueError): a.write('preferred_courier', 'UPS', 'a'*32)
        a.write('preferred_courier', 'UPS', 'b'*32, expected_revision=1)
        with self.assertRaises(ValueError): a.write('preferred_courier', 'DHL', 'b'*32, expected_revision=1)
        self.assertEqual(a.read('preferred_courier')['preference']['revision'], 2)
        self.assertEqual(len(a.audit()['entries']), 2)
        self.assertEqual(b.audit()['entries'], [])
        self.assertNotIn('value', a.audit()['entries'][0])

    def test_concurrent_memory_update_has_one_winner(self):
        store = Memory(self.folder/'memory.sqlite3', 'A')
        store.write('preferred_courier', 'DHL', 'a'*32)
        def update(value):
            try:
                return store.write('preferred_courier', value, 'b'*32, expected_revision=1)['revision']
            except ValueError:
                return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(update, ['UPS', 'FedEx']))
        self.assertCountEqual(results, [2, 'conflict'])
        self.assertEqual(len(store.audit()['entries']), 2)

    def test_memory_audit_pages_and_transaction_rollback(self):
        store = Memory(self.folder/'memory.sqlite3', 'A')
        store.write('preferred_courier', 'DHL', 'a'*32)
        store.write('contact_channel', 'email', 'a'*32)
        one = store.audit(limit=1)
        self.assertIsNotNone(one['next_after'])
        self.assertEqual(len(store.audit(after=one['next_after'])['entries']), 1)
        with store.connect() as db:
            db.execute("CREATE TRIGGER reject_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'disk fault fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            store.write('preferred_courier', 'UPS', 'b'*32, expected_revision=1)
        self.assertEqual(store.read('preferred_courier')['preference']['value'], 'DHL')

    def test_sdk_memory_restart_strict_direct_calls_and_config_only_discovery(self):
        path = self.folder/'sdk.sqlite3'
        with Connections(config(database=path)) as connections:
            registry = MCPRegistry(connections, log_path=self.folder/'first.jsonl')
            written = registry.execute(call('preferences__memory_write', {'key': 'preferred_courier', 'value': 'DHL'}))
            self.assertTrue(written['toolResult']['content'][0]['json']['ok'], written)
            bad = connections.call('preferences', 'call_tool', 'memory_read', {'key': 'preferred_courier', 'customer': 'B'})
            self.assertTrue(bad['isError'])
            for args in [{'key': 'preferred_courier', 'value': 'UPS', 'expected_revision': True},
                         {'key': 'preferred_courier', 'value': 'UPS', 'expected_revision': '1'}]:
                self.assertTrue(connections.call('preferences', 'call_tool', 'memory_update', args)['isError'])
            self.assertTrue(connections.call('preferences', 'call_tool', 'memory_write',
                {'key': 'contact_channel', 'value': 'email', 'source_session': 'a'*32})['isError'])
            rejected = registry.execute(call('preferences__memory_write', {'key': 'preferred_courier', 'value': 'secret-value'}, 'invalid'))
            self.assertFalse(rejected['toolResult']['content'][0]['json']['ok'])
        with Connections(config(database=path)) as connections:
            raw = connections.call('preferences', 'call_tool', 'memory_read', {'key': 'preferred_courier'})
            self.assertEqual(raw['structuredContent']['data']['preference']['value'], 'DHL')
        self.assertFalse(Memory(path, 'customer-b').read('preferred_courier')['found'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
