"""Offline activity checks for the agent's real registry and cached outcomes."""
import json
import unittest
from unittest.mock import patch

from challenges.challenge7 import test_agent_loop as fixtures
from tool_calling.activity import execute_with_progress
from tool_calling.backends import ToolError


class AgentActivityTests(unittest.TestCase):
    setUp = fixtures.AgentTests.setUp
    retrieve = fixtures.AgentTests.retrieve
    client = fixtures.AgentTests.client
    invoke = fixtures.AgentTests.invoke
    chat = fixtures.AgentTests.chat

    def test_agent_reuses_recorded_result_without_claiming_another_execution(self):
        activity = []
        result, _ = self.invoke(
            fixtures.events(fixtures.call('calculate', {'expression': '2+2'}, 'first')),
            fixtures.events(fixtures.call('calculate', {'expression': '2+2'}, 'second')),
            fixtures.events(text='Calculator result: 4.'), progress=activity.append)
        self.assertTrue(result['accepted'])
        states = [event['status'] for event in activity if 'status' in event]
        self.assertEqual(states, ['running', 'completed', 'reused'])
        self.assertTrue(all(event['message'] for event in activity))
        self.assertTrue(all('first' not in event['message'] and 'second' not in event['message'] for event in activity))
        self.assertEqual(sum(r['event'] == 'requested' for r in self.registry.records), 1)
        self.assertEqual(sum(r['event'] == 'reused_result' for r in self.registry.records), 1)

    def test_agent_chat_shows_readable_activity_without_ids(self):
        _, _, output, errors = self.chat([
            fixtures.events(fixtures.call('calculate', {'expression': '2+2'}, 'private-call')),
            fixtures.events(text='Calculator returned 4.')], ['Calculate 2+2', '/exit'])
        self.assertIn('Tool · Calculator · Running', output)
        self.assertIn('Tool · Calculator · Completed', output)
        self.assertNotIn('private-call', output)
        self.assertFalse(errors)

    def test_agent_backend_error_reports_failure_and_preserves_native_error(self):
        activity = []
        result, client = self.invoke(
            fixtures.events(fixtures.call('calculate', {'expression': '1/0'}, 'bad')),
            fixtures.events(text='Division by zero cannot be evaluated.'), progress=activity.append)
        self.assertTrue(result['accepted'])
        statuses = [event['status'] for event in activity if 'status' in event]
        self.assertEqual(statuses, ['running', 'failed'])
        native = client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']
        self.assertEqual(native['status'], 'error')
        self.assertEqual(native['content'][0]['json']['error']['code'], 'invalid_expression')

    def test_agent_unconfirmed_and_interrupted_execution_never_reports_success(self):
        for error, expected in [(KeyboardInterrupt(), 'interrupted'),
                                (ToolError('source_changed', 'Snapshot changed'), 'unconfirmed')]:
            with self.subTest(expected=expected):
                activity = []
                with patch.object(self.registry, 'execute', side_effect=error):
                    with self.assertRaises(type(error)):
                        execute_with_progress(self.registry,
                            fixtures.call('calculate', {'expression': '2+2'}), activity.append)
                self.assertEqual([e['status'] for e in activity], ['running', expected])


if __name__ == '__main__':
    unittest.main()
