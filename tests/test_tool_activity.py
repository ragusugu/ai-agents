"""Tool activity follows local execution; provider streams are offline fixtures."""

import contextlib
import io
import json
from unittest.mock import Mock, patch

from rich.console import Console

from challenges.challenge6 import test_tool_calling as fixtures
from challenges.challenge6.test_tool_calling import Offline, call, events
import desk
import presentation as ui
from model import DeskError
from tool_calling.backends import Backends, calculate
from tool_calling.round_trip import run


class ToolActivityTests(Offline):
    chat = fixtures.NaturalChatTests.chat

    def test_discount_chat_shows_real_calculator_and_keeps_memory_clean(self):
        client, registry, saved, output, errors = self.chat(
            ['What is a 12% discount on 340 units at 1875?'],
            [events(call('calculate', {'expression': '340*1875*(1-12/100)'}),
                    text='I will calculate that.'),
             events(text='Calculator total: 561000.00.')])
        self.assertIn('Tool · Calculator · Running', output)
        self.assertIn('Tool · Calculator · Completed', output)
        self.assertIn('I will calculate that.\nTool · Calculator · Running\n', output)
        self.assertLess(output.index('Running'), output.index('Completed'))
        self.assertLess(output.index('Completed'), output.index('Calculator total:'))
        self.assertNotIn('call-1', output)
        self.assertEqual(client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']['content'][0]['json']['data']['result'], '561000.00')
        self.assertEqual(saved['messages'][-1]['content'], [{'text': 'Calculator total: 561000.00.'}])
        self.assertNotIn('Tool ·', json.dumps(saved, ensure_ascii=False))
        self.assertFalse(errors)

    def test_casual_chat_has_no_tool_activity(self):
        client, registry, saved, output, errors = self.chat(
            ['Hello'], [events(text='Hello!')])
        self.assertNotIn('Tool ·', output)
        self.assertFalse(any(row['event'] == 'requested' for row in registry.records))
        self.assertEqual(client.converse_stream.call_count, 1)
        self.assertEqual(len(saved['messages']), 2)
        self.assertFalse(errors)

    def test_independent_batch_shows_each_actual_outcome(self):
        client, _, _, output, _ = self.chat(
            ['Check MS-99999 and calculate 2+2'],
            [events(call(value={'order_id': 'MS-99999'}),
                    call('calculate', {'expression': '2+2'}, 'calc-2')),
             events(text='Order not found. Calculator: 4.')])
        expected = ['Tool · Order lookup · Running',
                    'Tool · Order lookup · Failed (not found)',
                    'Tool · Calculator · Running', 'Tool · Calculator · Completed']
        positions = [output.index(value) for value in expected]
        self.assertEqual(positions, sorted(positions))
        native = client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content']
        self.assertEqual([r['toolResult']['toolUseId'] for r in native], ['call-1', 'calc-2'])
        self.assertNotIn('calc-2', output)

    def test_invalid_arguments_and_backend_errors_show_failure(self):
        for requested, reason in [
            (call(value={'order_id': 'invalid'}), 'invalid arguments'),
            (call('calculate', {'expression': '1/0'}), 'invalid expression'),
            (call('unpublished', {}), 'guardrail capability denied'),
        ]:
            with self.subTest(reason=reason):
                _, _, _, output, _ = self.chat(
                    ['Please check'], [events(requested), events(text='Please correct the request.')])
                self.assertIn(f'Failed ({reason})', output)
                self.assertNotIn('· Completed', output)

    def test_rejected_final_does_not_relabel_completed_tool_or_save_draft(self):
        _, _, saved, output, errors = self.chat(
            ['Calculate 1+1'],
            [events(call('calculate', {'expression': '1+1'})),
             events(text='Fake policy [unknown.md#1]')])
        self.assertIn('Tool · Calculator · Completed', output)
        self.assertIn('rejected and not saved', errors)
        self.assertFalse(saved['messages'])

    def test_interrupted_synthesis_keeps_only_tool_completion_visible(self):
        from challenges.challenge6.test_tool_calling import Events
        class Interrupted(Events):
            def __iter__(self):
                yield {'contentBlockDelta': {'contentBlockIndex': 0, 'delta': {'text': 'Partial'}}}
                raise KeyboardInterrupt()
        _, _, saved, output, errors = self.chat(
            ['Calculate 2+2'], [events(call('calculate', {'expression': '2+2'})), Interrupted()])
        self.assertIn('Tool · Calculator · Completed', output)
        self.assertIn('interrupted', errors)
        self.assertFalse(saved['messages'])

    def test_execution_interrupt_never_emits_completion_or_calls_synthesis(self):
        backend = Backends()
        backend.calculate = Mock(side_effect=KeyboardInterrupt)
        client = self.client(events(call('calculate', {'expression': '2+2'})))
        activity = []
        with self.assertRaises(KeyboardInterrupt):
            run('Calculate', client=client, model='offline', registry=self.registry(backend), progress=activity.append)
        self.assertEqual([e['status'] for e in activity if 'status' in e], ['running', 'interrupted'])
        self.assertEqual(client.converse_stream.call_count, 1)

    def test_unpersisted_result_never_shows_success(self):
        registry = self.registry()
        persist = registry.record
        def fail_result(event):
            if event['event'] == 'result':
                raise DeskError('Tool audit log could not be persisted; no completion was accepted.')
            persist(event)
        activity = []
        with patch.object(registry, 'record', side_effect=fail_result), self.assertRaises(DeskError):
            self.invoke(events(call('calculate', {'expression': '2+2'})), registry=registry, progress=activity.append)
        self.assertEqual([e['status'] for e in activity if 'status' in e], ['running', 'unconfirmed'])

    def test_running_precedes_execution_completion_follows_durable_result(self):
        activity = []
        backend = Backends()
        registry = self.registry(backend)
        def execute(expression):
            self.assertEqual(activity[-1]['status'], 'running')
            self.assertEqual([r['event'] for r in registry.records], ['requested'])
            return calculate(expression)
        backend.calculate = execute
        def progress(event):
            if event.get('status') == 'completed':
                self.assertEqual(registry.records[-1]['event'], 'result')
                persisted = json.loads(registry.log_path.read_text().splitlines()[-1])
                self.assertTrue(persisted['result']['ok'])
                self.assertEqual(persisted['call_id'], event['call_id'])
            activity.append(event)
        self.invoke(events(call('calculate', {'expression': '2+2'})), events(text='4.'),
                    registry=registry, progress=progress)
        self.assertEqual([e['status'] for e in activity if 'status' in e], ['running', 'completed'])

    def test_all_tool_names_and_uncertain_states_render_literally(self):
        output = io.StringIO()
        console = Console(file=output, width=100, color_system=None)
        with ui.use_console(console):
            for tool in ['get_order', 'search_catalog', 'check_stock', 'calculate', 'search_policies']:
                ui.progress_event({'kind': 'tool_call', 'tool': tool, 'status': 'running', 'call_id': 'private-id'})
            for status in ['interrupted', 'unconfirmed', 'waiting_approval']:
                ui.progress_event({'kind': 'tool_result', 'tool': 'calculate', 'status': status})
            ui.progress_event({'kind': 'tool_result', 'tool': 'remote__calculate', 'status': 'completed', 'call_id': 'native_1'})
            ui.progress_event({'kind': 'tool_call', 'tool': 'first__probe_1', 'status': 'running', 'call_id': 'native_2'})
        rendered = output.getvalue()
        for name in ['Order lookup', 'Catalog search', 'Stock check', 'Calculator', 'Policy search']:
            self.assertIn(name, rendered)
        self.assertIn('Interrupted', rendered)
        self.assertIn('Completion not confirmed', rendered)
        self.assertIn('Awaiting approval', rendered)
        self.assertNotIn('private-id', rendered)
        self.assertIn('Tool · Calculator (remote) · Completed', rendered)
        self.assertIn('Tool · Probe 1 (first) · Running', rendered)
        self.assertNotIn('native_1', rendered)
        self.assertNotIn('native_2', rendered)

    def test_rich_chat_activity_survives_live_draft_and_uses_separate_lines(self):
        for interactive in [False, True]:
            with self.subTest(interactive=interactive):
                output = io.StringIO()
                console = Console(file=output, force_terminal=interactive, force_interactive=interactive,
                                  color_system=None, width=100, record=True)
                client = self.client(
                    events(call('calculate', {'expression': '2+2'}), text='Checking now.'), events(text='Result: 4.'))
                inputs = iter(['What is 2+2?', '/exit'])
                with ui.use_console(console), patch('chat_commands.chat_reader', return_value=lambda _: next(inputs)), \
                     patch.object(desk, 'make_client', return_value=client), \
                     patch('agent_loop.tools.AgentRegistry', return_value=fixtures.AgentRegistry(backends=fixtures.AgentBackends(), log_path=self.folder/'rich.jsonl')), \
                     contextlib.redirect_stdout(io.StringIO()):
                    desk.cmd_chat(desk.build_parser().parse_args(['chat', '--direct', '--model', 'offline']))
                rendered = console.export_text()
                self.assertIn('Tool · Calculator · Running', rendered)
                self.assertIn('Tool · Calculator · Completed', rendered)
                self.assertIn('Result: 4.', rendered)
                self.assertNotIn('call-1', rendered)
                if not interactive:
                    self.assertIn('Checking now.\nTool · Calculator · Running\n', rendered)


if __name__ == '__main__':
    import unittest
    unittest.main()
