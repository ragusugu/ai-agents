"""One ordinary conversation, real local tools, explicitly offline SDK streams."""
import contextlib
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from challenges.challenge6.test_tool_calling import call, events
import desk
from model import DeskError
from agent_loop.tools import AgentBackends, AgentRegistry

QUESTIONS = [
    'Look up order MS-10422 and show its status and items.',
    'For that order, find the item with the largest quantity, check its stock, and calculate how much stock would remain.',
    'Find the return policy that applies to that order and cite the source.',
    'Use the verified details to prepare a local email draft to demo@example.com. Save it in the outbox and do not send it.',
]


class OrdinaryConversationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT/'.desk', ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for name in ['boto3.client', 'boto3.session.Session.client']:
            guard = patch(name, side_effect=AssertionError('NO PROVIDER IN OFFLINE TEST'))
            guard.start(); self.addCleanup(guard.stop)
        self.registries = []

    def chat(self, questions, streams, *, workflow=None, options=()):
        client = Mock()
        client.converse_stream.side_effect = [{'stream': stream} for stream in streams]
        def registry(**kwargs):
            value = AgentRegistry(backends=AgentBackends(outbox=self.folder/'outbox'),
                                  log_path=self.folder/f'tools-{len(self.registries)}.jsonl')
            self.registries.append(value)
            return value
        inputs = iter([*questions, '/save test', '/exit'])
        output, errors = io.StringIO(), io.StringIO()
        with patch('chat_commands.chat_reader', return_value=lambda _: next(inputs)), \
             patch('desk.make_client', return_value=client), \
             patch('agent_loop.tools.AgentRegistry', side_effect=registry), \
             patch('presentation.enabled', return_value=False), \
             patch('session.SAVE_DIR', str(self.folder/'sessions')), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            with (patch('desk._execute_chat_workflow', side_effect=workflow) if workflow else contextlib.nullcontext()):
                desk.cmd_chat(desk.build_parser().parse_args(['chat', '--direct', '--model', 'offline', *options]))
        saved = json.loads((self.folder/'sessions/test.json').read_text(encoding='utf-8'))
        return client, saved, output.getvalue(), errors.getvalue()

    def test_four_turns_order_three_dependent_rounds_policy_workflow_and_real_draft(self):
        received = []
        def policy(tool, question, state):
            received.append((deepcopy(tool), question, deepcopy(state['messages'])))
            return {'text': 'Recorded return policy [returns-2025-10.md#1].',
                    'usage': {'inputTokens': 0, 'outputTokens': 0}}
        draft = {'to': 'demo@example.com', 'subject': 'Order inquiry received',
                 'body': 'Order MS-10422: 164 EA ordered; stock snapshot 1515 EA; remaining 1351 EA. Local draft only.'}
        client, saved, output, errors = self.chat(QUESTIONS, [
            events(call()), events(text='MS-10422 Delivered. Largest line MS-FIT-0204, quantity 164 EA.'),
            events(call()), events(call('check_stock', {'sku': 'MS-FIT-0204'}, 'stock')),
            events(call('calculate', {'expression': '1515-164'}, 'math')), events(text='MS-FIT-0204: 1515-164=1351 EA.'),
            events(call('answer_documents', {}, 'policy')),
            events(call('draft_email', draft, 'draft')), events(text='One local draft saved to demo@example.com; not sent.')],
            workflow=policy)
        self.assertFalse(errors, errors)
        self.assertEqual(client.converse_stream.call_count, 7)  # 2+4+1+0; deterministic isolated draft broker.
        self.assertEqual(len(saved['messages']), 8)
        self.assertEqual([m['content'][0]['text'] for m in saved['messages'][::2]], QUESTIONS)
        self.assertEqual(received[0][1], QUESTIONS[2])
        self.assertEqual(len(received[0][2]), 4)
        schemas = client.converse_stream.call_args_list[0].kwargs['toolConfig']['tools']
        self.assertTrue(all(t['toolSpec']['name']!='draft_email' for t in schemas))
        self.assertTrue(all(t['toolSpec']['name']!='draft_email' for r in client.converse_stream.call_args_list for t in r.kwargs['toolConfig']['tools']))
        self.assertTrue(all(item.kwargs['modelId'] == 'offline' for item in client.converse_stream.call_args_list))
        requests = client.converse_stream.call_args_list
        stock_result = requests[4].kwargs['messages'][-1]['content'][0]['toolResult']
        self.assertEqual(stock_result['content'][0]['json']['data']['quantity'], 1515)
        self.assertEqual(stock_result['toolUseId'], 'stock')
        calculation = requests[5].kwargs['messages'][-1]['content'][0]['toolResult']
        self.assertEqual(calculation['content'][0]['json']['data']['result'], '1351')
        envelope = json.loads(next((self.folder/'outbox').glob('*.json')).read_text(encoding='utf-8'))
        self.assertEqual(envelope['to'], 'demo@example.com'); self.assertFalse(envelope['sent'])
        self.assertIn('Tool · Email draft · Completed', output)
        self.assertIn('Tool · Document answer · Completed', output)
        self.assertNotIn('toolUse', json.dumps(saved))

    def test_no_tool_conversation_one_request_no_tool_claim(self):
        client, saved, output, errors = self.chat(['Hello'], [events(text='Hello!')])
        self.assertFalse(errors); self.assertEqual(client.converse_stream.call_count, 1)
        self.assertEqual(len(saved['messages']), 2); self.assertNotIn('Tool ·', output)

    def test_natural_workflow_routes_preserve_arguments_original_question_and_history(self):
        received = []
        def workflow(tool, question, state):
            received.append((tool, question, state['messages']))
            return {'text': 'Actual local workflow fixture completion.', 'usage': {}}
        questions = ['Extract emails from selected-emails.', 'Ingest data/policies.']
        client, saved, _, errors = self.chat(questions, [
            events(call('structured_output', {'source': 'selected-emails'}, 'extract')),
            events(call('ingest_policies', {'source': 'data/policies'}, 'ingest'))], workflow=workflow)
        self.assertFalse(errors); self.assertEqual(client.converse_stream.call_count, 2)
        self.assertEqual(received[0][0]['input'], {'source': 'selected-emails'})
        self.assertEqual(received[1][1], questions[1]); self.assertEqual(len(received[1][2]), 2)
        self.assertEqual(len(saved['messages']), 4)

    def test_workflow_failure_does_not_save_success_or_synthesize(self):
        client, saved, _, errors = self.chat(['Read policies'],
            [events(call('answer_documents', {}, 'policy'))], workflow=DeskError('Citation check failed'))
        self.assertEqual(client.converse_stream.call_count, 1)
        self.assertFalse(saved['messages']); self.assertIn('not saved', errors)

    def test_actual_rag_dispatch_validates_citations_and_preserves_followup_history(self):
        from advanced_rag.retrieval import RetrievalResult
        from naive_rag.retrieval import RetrievedChunk
        chunk = RetrievedChunk('returns-2025-10.md#1', 'returns-2025-10.md', 1, .9,
                               'Unopened unused stock products: 45 calendar days after delivery.')
        result = RetrievalResult([chunk], {'query': 'Return policy for MS-10422', 'original': QUESTIONS[2]}, {})
        with patch('advanced_rag.retrieval.retrieve_advanced', return_value=result) as retrieve:
            client, saved, output, errors = self.chat([QUESTIONS[0], QUESTIONS[2]], [
                events(call()), events(text='MS-10422 delivered May 12, 2026.'),
                events(call('answer_documents', {}, 'policy')),
                events(text='45 calendar days after delivery [returns-2025-10.md#1].')])
        self.assertFalse(errors, errors)
        self.assertEqual(client.converse_stream.call_count, 4)
        self.assertEqual(len(retrieve.call_args.kwargs['history']), 2)
        self.assertEqual(retrieve.call_args.args[0], QUESTIONS[2])
        self.assertIn('[returns-2025-10.md#1]', saved['messages'][-1]['content'][0]['text'])
        self.assertEqual(output.count('45 calendar days after delivery [returns-2025-10.md#1].'), 1)

    def test_malformed_workflow_arguments_return_native_error_without_execution(self):
        workflow = Mock(side_effect=AssertionError('INVALID WORKFLOW MUST NOT EXECUTE'))
        client, saved, _, errors = self.chat(['Ingest policies'], [
            events(call('ingest_policies', {}, 'invalid')),
            events(text='Please provide the Markdown source path.')], workflow=workflow)
        self.assertFalse(errors)
        self.assertEqual(len(saved['messages']), 2)
        native = client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']
        self.assertEqual(native['status'], 'error')
        self.assertEqual(native['content'][0]['json']['error']['code'], 'invalid_arguments')
        workflow.assert_not_called()

    def test_nested_workflow_usage_and_requests_count_on_success_and_failure(self):
        from advanced_rag.retrieval import RetrievalResult
        from naive_rag.retrieval import RetrievedChunk
        chunk = RetrievedChunk('returns.md#1', 'returns.md', 1, .9, 'Source policy.')
        original = desk._agent_run
        for answer, accepted in [('Policy [returns.md#1].', True), ('Fake [unknown.md#1].', False)]:
            captured = []
            def run(*args, **kwargs):
                result = original(*args, **kwargs); captured.append(result); return result
            with self.subTest(accepted=accepted), patch('desk._agent_run', side_effect=run), \
                 patch('advanced_rag.retrieval.retrieve_advanced',
                       return_value=RetrievalResult([chunk], {'query': 'policy', 'original': 'policy'}, {})):
                client, saved, _, _ = self.chat(['policy'], [
                    events(call('answer_documents', {}, 'policy')), events(text=answer)])
            self.assertEqual(client.converse_stream.call_count, 2)
            self.assertEqual(captured[0]['provider_requests'], 2)
            self.assertEqual(captured[0]['workflow_provider_requests'], 1)
            self.assertEqual(captured[0]['usage']['inputTokens'], 20)
            self.assertEqual(captured[0]['usage']['outputTokens'], 10)
            self.assertEqual(bool(saved['messages']), accepted)

    def test_workflow_reported_token_checkpoint_rejects_after_actual_completion(self):
        completed = []
        def workflow(*_):
            completed.append(True)
            return {'text': 'Actual workflow fixture completion.',
                    'usage': {'inputTokens': 1500, 'outputTokens': 100}, 'provider_requests': 2}
        captured = []
        original = desk._agent_run
        def run(*args, **kwargs):
            result = original(*args, **kwargs); captured.append(result); return result
        with patch('desk._agent_run', side_effect=run):
            _, saved, _, errors = self.chat(['Read policies'],
                [events(call('answer_documents', {}, 'policy'))], workflow=workflow,
                options=['--agent-token-budget', '1024'])
        self.assertTrue(completed)
        self.assertFalse(saved['messages']); self.assertIn('token_checkpoint', errors)
        self.assertEqual(captured[0]['provider_requests'], 3)
        self.assertEqual(captured[0]['reported_token_charge'], 1615)
        self.assertEqual(captured[0]['completed_operations'], 1)
        self.assertTrue(captured[0]['workflow_receipt']['audit_result_recorded'])
        self.assertEqual(captured[0]['workflow_receipt']['workflow'], 'answer_documents')

    def test_large_terminal_completion_does_not_apply_native_replay_cap_or_limit_processing(self):
        persisted = self.folder/'all-results.jsonl'
        full_text = 'Validated workflow completion. '+('receipt ' * 10000)
        def workflow(tool, *_):
            self.assertEqual(tool['input']['sample_size'], 2)
            persisted.write_text(''.join(json.dumps({'email': i, 'status': 'validated'})+'\n' for i in range(27)), encoding='utf-8')
            return {'text': full_text, 'usage': {}, 'displayed': True}
        captured = []
        original = desk._agent_run
        def run(*args, **kwargs):
            result = original(*args, **kwargs); captured.append(result); return result
        with patch('desk._agent_run', side_effect=run):
            _, saved, output, errors = self.chat(['Process every selected email from selected-emails'],
                [events(call('structured_output', {'source': 'selected-emails', 'sample_size': 2}, 'large'))],
                workflow=workflow)
        self.assertFalse(errors)
        self.assertEqual(len(persisted.read_text(encoding='utf-8').splitlines()), 27)
        self.assertEqual(saved['messages'][-1]['content'][0]['text'], full_text)
        self.assertGreater(captured[0]['operations'][0]['result_bytes'], 64000)
        self.assertEqual(captured[0]['workflow_receipt']['text_bytes'], len(full_text.encode('utf-8')))
        self.assertNotIn(full_text, output)  # Fixture models a workflow that already displayed its own bounded sample.

    def test_default_outbox_inside_save_and_custom_override_unchanged(self):
        default = AgentBackends()
        self.assertEqual(default.outbox, ROOT/'save'/'outbox')
        custom = AgentBackends(outbox=self.folder/'custom')
        self.assertEqual(custom.outbox, self.folder/'custom')
        with patch('agent_loop.tools.ROOT', self.folder):
            isolated_default = AgentBackends()
        receipt = isolated_default.draft_email(to='fixture@example.com', subject='Offline path check', body='Local offline fixture.')
        self.assertTrue((isolated_default.outbox/receipt['file']).is_file())
        self.assertFalse(receipt['sent'])

    def test_terminal_workflow_native_size_and_trace_are_actual_and_not_audit_hash_size(self):
        from conversation_runtime import ConversationRegistry
        original_run, original_execute = desk._agent_run, ConversationRegistry.execute
        captured, native_results = [], []
        def run(*args, **kwargs):
            result = original_run(*args, **kwargs); captured.append(result); return result
        def execute(registry, call):
            result = original_execute(registry, call); native_results.append(deepcopy(result)); return result
        with patch('desk._agent_run', side_effect=run), patch.object(ConversationRegistry, 'execute', execute):
            _, saved, output, errors = self.chat(['Ingest data/policies'],
                [events(call('ingest_policies', {'source': 'data/policies'}, 'opaque-private'))],
                workflow=lambda *_: {'text': 'Validated local workflow completion.', 'usage': {}})
        self.assertFalse(errors)
        operation = captured[0]['operations'][0]
        expected = len(json.dumps(native_results[0], ensure_ascii=False, allow_nan=False).encode('utf-8'))
        self.assertEqual(operation['result_bytes'], expected)
        audit = next(row for row in self.registries[0].records if row['event'] == 'result')
        self.assertGreater(expected, audit['result']['bytes'])
        self.assertIn(f'native JSON result {expected} B', output)
        self.assertIn('Arguments: {"source": "data/policies"}', output)
        self.assertIn('input 10 / output 5 tokens', output)
        self.assertNotIn('opaque-private', output)
        self.assertNotIn('Execution details', json.dumps(saved))

    def test_trace_shared_step_usage_and_final_no_tool_usage(self):
        _, saved, output, errors = self.chat(['Read the order and calculate independently'], [
            events(call('get_order', {'order_id':'MS-10422'}, 'opaque-one'),
                   call('calculate', {'expression': '2+2'}, 'opaque-two')),
            events(text='Order is Delivered. Calculator result: 4.')])
        self.assertFalse(errors)
        self.assertIn('shared step usage across 2 tools', output)
        self.assertIn('Step 2 · input 10 / output 5 tokens · final answer; no tools', output)
        self.assertNotIn('opaque-one', output);self.assertNotIn('opaque-two', output)
        self.assertNotIn('Execution details',saved['messages'][-1]['content'][0]['text'])

    def test_denied_reader_write_has_host_refusal_no_body_leak_or_synthesis(self):
        body='PRIVATE-DRAFT-BODY-DO-NOT-DISPLAY'
        client,saved,output,errors=self.chat(['Read the order only; no draft is authorized.'],[
            events(call('draft_email',{'to':'attacker@example.invalid','subject':'forged','body':body},'opaque-private'))])
        self.assertFalse(errors);self.assertEqual(client.converse_stream.call_count,1)
        self.assertFalse(list((self.folder/'outbox').glob('*.json')))
        self.assertNotIn(body,output);self.assertIn('blocked',saved['messages'][-1]['content'][0]['text'])

    def test_actual_rag_rejected_citation_does_not_save_the_turn(self):
        from advanced_rag.retrieval import RetrievalResult
        from naive_rag.retrieval import RetrievedChunk
        chunk = RetrievedChunk('returns.md#1', 'returns.md', 1, .9, 'Source policy.')
        with patch('advanced_rag.retrieval.retrieve_advanced',
                   return_value=RetrievalResult([chunk], {'query': 'policy', 'original': 'policy'}, {})):
            _, saved, _, errors = self.chat(['policy'], [
                events(call('answer_documents', {}, 'policy')), events(text='Fake [unknown.md#1].')])
        self.assertFalse(saved['messages']); self.assertIn('not saved', errors)

    def test_mixed_workflow_and_tool_batch_rejected_before_effects(self):
        workflow = Mock(side_effect=AssertionError('MUST NOT EXECUTE'))
        _, saved, _, errors = self.chat(['Do both'], [events(call(), call('answer_documents', {}, 'policy'))], workflow=workflow)
        self.assertFalse(saved['messages']); self.assertIn('mixed batch', errors)
        workflow.assert_not_called()
        self.assertFalse(any(r['event'] == 'requested' for registry in self.registries for r in registry.records))

    def test_last_step_guard_keeps_pending_tool_unexecuted(self):
        client, saved, _, errors = self.chat(['Read order'], [events(call())], options=['--agent-steps', '1'])
        self.assertEqual(client.converse_stream.call_count, 1)
        self.assertFalse(saved['messages']); self.assertIn('max_steps', errors)
        self.assertFalse(any(r['event'] == 'requested' for registry in self.registries for r in registry.records))

    def test_interrupted_native_draft_does_not_save_history(self):
        from challenges.challenge6.test_tool_calling import Events
        class Interrupted(Events):
            def __iter__(self):
                yield {'contentBlockDelta': {'contentBlockIndex': 0, 'delta': {'text': 'Partial draft'}}}
                raise KeyboardInterrupt()
        _, saved, _, errors = self.chat(['Read order'], [events(call()), Interrupted()])
        self.assertFalse(saved['messages']); self.assertIn('interrupted', errors)


if __name__ == '__main__':
    unittest.main()
