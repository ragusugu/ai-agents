"""Offline integration of ordinary workflows with durable harness suspension."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import re
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from challenges.challenge10.support import Fixture, call, policy, response, transport
from agent_loop.limits import Limits
from conversation_runtime import ConversationRegistry
from harness.journal import Journal
from harness.runtime import run_harness
from model import DeskError


class ConversationHarnessTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=ROOT/'.desk')
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        config = json.loads((ROOT/'challenges/challenge10/config/harness.example.json').read_text())
        config.update(instructions=str(self.folder/'instructions.md'), skills=str(ROOT/'skills'),
                      references=str(ROOT/'challenges/challenge10/fixtures/orders.json'))
        config['policy'] = policy()
        config['policy']['tools']['answer_documents'] = {'effect': 'read', 'decision': 'allow'}
        config['policy']['tools']['sandbox_run']['decision'] = 'ask'
        (self.folder/'instructions.md').write_text('Verify before completion.', encoding='utf-8')
        self.config = self.folder/'harness.json'
        self.config.write_text(json.dumps(config), encoding='utf-8')
        self.mcp_config = self.folder/'mcp.json'
        self.mcp_config.write_text('{}', encoding='utf-8')
        self.workflow = Mock(return_value={'text': 'Validated policy [returns.md#1].',
                            'usage': {'inputTokens': 7, 'outputTokens': 3}, 'provider_requests': 1})
        self.addCleanup(patch.stopall)
        patch('harness.runtime.ROOT', self.folder).start()
        patch('boto3.client', side_effect=AssertionError('NO PROVIDER')).start()
        patch('boto3.session.Session.client', side_effect=AssertionError('NO PROVIDER')).start()
        patch('harness.sandbox.Sandbox.execute', return_value={'ok': True, 'stdout': 'offline fixture'}).start()

    def invoke(self, *responses, resume=None):
        original = Fixture(self.folder/'fixture')
        def validate(text):
            if re.search(r'\[[^\]]+#\d+\]', text):
                raise DeskError('Unknown policy citation in base registry.')
        original.validate_final = validate
        registry = ConversationRegistry(original, question='Synthetic task', execute=self.workflow, terminal=False)
        args = SimpleNamespace(harness_config=self.config, mcp_config=self.mcp_config,
                               resume=resume, context_engineering=False, context_threshold=12000,
                               temperature=None)
        return run_harness('Synthetic task', args=args, original=registry,
                           model='us.moonshotai.kimi-k3.1', client=None, history=[],
                           limits=Limits(8, 60, 10000), emit=None, progress=None,
                           transport=transport(*responses))

    def approve(self, result):
        self.assertEqual(result['status'], 'waiting_approval', result)
        journal = Journal(self.folder/'.desk/harness', result['harness_session'])
        with journal.exclusive():
            journal.decide(result['approval_request'], 'approve', 'offline_manager')
        return journal

    def test_completed_workflow_citations_receipt_and_usage_survive_resume(self):
        first = self.invoke(response(call('answer_documents', identifier='policy')),
                            response(call('fixture__refund', {'order_id': 'MS-91001', 'amount': '6000'}, 'refund')))
        self.approve(first)
        second = self.invoke(response(call('harness_verify', identifier='verify')),
                             response(text='Policy [returns.md#1].'), resume=first['harness_session'])
        self.assertTrue(second['accepted'], second)
        self.assertEqual(second['workflow_receipt'], first['workflow_receipt'])
        self.assertEqual(second['workflow_provider_requests'], 1)
        self.assertEqual(second['reported_token_charge'], 90)
        self.workflow.assert_called_once()

    def test_completed_workflow_cannot_run_again_after_resume(self):
        first = self.invoke(response(call('answer_documents', identifier='policy')),
                            response(call('sandbox_run', {'code': 'print(1)'}, 'sandbox')))
        self.approve(first)
        second = self.invoke(response(call('answer_documents', identifier='repeat')),
                             response(call('harness_verify', identifier='verify')), response(),
                             resume=first['harness_session'])
        self.assertFalse(second['accepted'])
        self.assertIn('Select one workflow', second['stop_reason'])
        self.workflow.assert_called_once()

    def test_business_round_before_suspension_still_blocks_workflow_on_resume(self):
        first = self.invoke(response(call('fixture__list_orders', identifier='orders')),
                            response(call('sandbox_run', {'code': 'print(1)'}, 'sandbox')))
        self.approve(first)
        second = self.invoke(response(call('answer_documents', identifier='policy')),
                             response(call('harness_verify', identifier='verify')), response(),
                             resume=first['harness_session'])
        self.assertFalse(second['accepted'])
        self.assertIn('Select one workflow', second['stop_reason'])
        self.workflow.assert_not_called()

    def test_chat_suspension_resumes_through_ask_with_prior_history_and_workflows(self):
        import desk
        from challenges.challenge6.test_tool_calling import events
        replies = [events(call('harness_verify', identifier='hello_verify')), events(text='Hello.'),
                   events(call('answer_documents', identifier='policy')),
                   events(call('sandbox_run', {'code': 'print(1)'}, 'sandbox')),
                   events(call('harness_verify', identifier='verify')), events(text='Policy [returns.md#1].')]
        client = Mock()
        client.converse_stream.side_effect = [{'stream': reply} for reply in replies]
        captured = []
        errors=io.StringIO()
        def capture(*args, **kwargs):
            result = run_harness(*args, **kwargs)
            captured.append(result)
            return result
        # This test mocks the transport, but still supplies a real locally pinned
        # review manifest. Actual SDK/discovery pin enforcement is tested in C14.
        from mcp_client.config import MCPConfig
        from guardrails.mcp import create_review
        config=MCPConfig.model_validate({'version':1,'timeout_seconds':30.0,'servers':{
            'fixture':{'transport':'stdio','command':sys.executable,
                       'args':[str(ROOT/'challenges/challenge10/reference_server.py')], 'cwd':str(ROOT)}}})
        create_review(config,{'fixture':{'tools':[{'name':'list_orders','description':'Read synthetic orders.',
            'inputSchema':{'type':'object','properties':{},'additionalProperties':False}}]}},
            {'fixture':['list_orders']},self.folder/'review.json')
        self.mcp_config.write_text(config.model_dump_json(),encoding='utf-8')
        connection = Mock(unavailable={})
        question='Read policy documents for this synthetic task'
        inputs = iter(['Hello', question, '/exit'])
        common = ['--direct', '--model', 'us.moonshotai.kimi-k3.1', '--mcp-config', str(self.mcp_config),
                  '--harness-config', str(self.config)]
        with patch('mcp_client.config.load_config', return_value=config), \
             patch('mcp_client.connections.Connections', return_value=connection), \
             patch('mcp_client.registry.MCPRegistry', side_effect=lambda _: Fixture(self.folder/'fixture')), \
             patch('desk.make_client', return_value=client), \
             patch('desk._execute_chat_workflow', side_effect=self.workflow), \
             patch('harness.runtime.run_harness', side_effect=capture), \
             patch('chat_commands.chat_reader', return_value=lambda _: next(inputs)), \
             patch('presentation.enabled', return_value=False), \
             redirect_stdout(io.StringIO()), redirect_stderr(errors):
            self.assertEqual(desk._dispatch_cli(['chat', *common])[0], 0)
            waiting = captured[-1]
            self.approve(waiting)
            code, result = desk._dispatch_cli(['ask', question, '--agent', *common,
                                               '--resume', waiting['harness_session']])
        self.assertEqual(code, 0, errors.getvalue())
        self.assertTrue(result['accepted'])
        self.assertEqual(client.converse_stream.call_count, 6)
        self.workflow.assert_called_once()
        self.assertEqual(self.workflow.call_args.args[2]['messages'],
                         [{'role': 'user', 'content': [{'text': 'Hello'}]},
                          {'role': 'assistant', 'content': [{'text': 'Hello.'}]}])


if __name__ == '__main__':
    unittest.main()
