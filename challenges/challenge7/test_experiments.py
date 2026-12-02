"""Offline checks for the explicit public-GET experiment and durable live budget."""
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'src'), str(Path(__file__).parent)]
from agent_loop.github_experiment import GitHubBackends, RepositoryInput, NoRedirect, enable_github
from agent_loop.tools import AgentRegistry, tool_config
from tool_calling.backends import ToolError
from model import DeskError
from validation_budget import Budget, CountedClient, ROUTES, ENDPOINT, save
from agent_loop.todo_experiment import enable_todo


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/'.desk', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup); self.folder = Path(self.temp.name)
        for name in ['boto3.client', 'boto3.session.Session.client']:
            p = patch(name, side_effect=AssertionError('NO PROVIDER')); p.start(); self.addCleanup(p.stop)

    def backend(self): return GitHubBackends(http_log=self.folder/'http.jsonl')

    def test_optional_tool_not_in_default_config(self):
        self.assertEqual(len(tool_config()['tools']), 7)
        registry = AgentRegistry(backends=self.backend(), log_path=self.folder/'tools.jsonl')
        enable_github(registry)
        self.assertEqual(len(tool_config(registry.definitions)['tools']), 8)

    def test_todo_is_bounded_in_memory_not_source_or_write(self):
        registry = AgentRegistry(backends=self.backend(), log_path=self.folder/'tools.jsonl')
        enable_todo(registry)
        result = registry.execute({'toolUseId': 'plan', 'name': 'todo_list', 'input': {'items': ['Inspect orders', 'Check stock']}})
        data = result['toolResult']['content'][0]['json']['data']
        self.assertEqual(data['items'], ['Inspect orders', 'Check stock']); self.assertFalse(data['persistent'])
        self.assertEqual(registry.backends.receipts, [])
        self.assertIn('before your first business lookup', registry.prompt_suffix)

    def test_real_ide_schema_probe_is_utf8_and_four_readonly_tools(self):
        bootstrap = ("import sys,runpy;from unittest.mock import patch;"
            "a=patch('boto3.client',side_effect=AssertionError('NO PROVIDER'));"
            "b=patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER'));"
            "a.start();b.start();p=sys.argv.pop(1);runpy.run_path(p,run_name='__main__')")
        child = subprocess.run([sys.executable, '-c', bootstrap, str(ROOT/'challenges/challenge7/ide_adapter.py'),
            '--fixture', str(ROOT/'data/challenge7/customer-workflow.fixture.json'),
            '--trace', str(self.folder/'ide.jsonl'), '--describe'], capture_output=True, text=True, encoding='utf-8', timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        names = {t['toolSpec']['name'] for t in json.loads(child.stdout)['tools']}
        self.assertEqual(names, {'get_order','check_stock','search_catalog','list_orders'})

    def test_invalid_owner_repo_never_forms_arbitrary_url(self):
        for owner, repo in [('https://evil.example', 'x'), ('python', '../../x'), ('python', '..'), ('a/b', 'repo')]:
            with self.assertRaises(ValueError): RepositoryInput(owner=owner, repo=repo)
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, '', {}, 'https://elsewhere.example'))

    def test_public_get_bounded_response_and_no_auth(self):
        response = Mock(status=200)
        response.read.return_value = json.dumps({'private': False, 'full_name': 'python/cpython', 'language': 'Python'}).encode()
        response.__enter__ = Mock(return_value=response); response.__exit__ = Mock(return_value=False)
        opener = Mock(); opener.open.return_value = response
        with patch('agent_loop.github_experiment.build_opener', return_value=opener):
            result = self.backend().get_public_repository('python', 'cpython')
        request = opener.open.call_args.args[0]
        self.assertEqual(request.method, 'GET'); self.assertEqual(request.full_url, 'https://api.github.com/repos/python/cpython')
        self.assertIsNone(request.get_header('Authorization')); self.assertEqual(opener.open.call_args.kwargs['timeout'], 10)
        self.assertEqual(result['full_name'], 'python/cpython')
        rows = [json.loads(s) for s in (self.folder/'http.jsonl').read_text().splitlines()]
        self.assertEqual([r['event'] for r in rows], ['http_requested', 'http_result'])

    def test_private_oversized_and_network_errors_are_structured_without_retry(self):
        for payload in [b'{"private":true}', b'x'*262145]:
            response = Mock(); response.read.return_value = payload
            response.__enter__ = Mock(return_value=response); response.__exit__ = Mock(return_value=False)
            opener = Mock(); opener.open.return_value = response
            with patch('agent_loop.github_experiment.build_opener', return_value=opener):
                with self.assertRaises(ToolError): self.backend().get_public_repository('python', 'cpython')
            self.assertEqual(opener.open.call_count, 1)

    def binding(self):
        return {'cap': 24, 'max_output_tokens': 1024, 'automatic_retries': 0, 'cases': {'case': {'purpose': 'chat'}}}

    def test_transient_windows_lock_preserves_complete_ledger_publication(self):
        path = self.folder/'publication.json'
        save(path, {'old': True})
        real_replace = Path.replace
        attempts = []
        locked = PermissionError('offline Windows lock'); locked.winerror = 32
        def publish(temporary, destination):
            attempts.append(1)
            if len(attempts) == 1:
                self.assertEqual(json.loads(path.read_text()), {'old': True})
                raise locked
            return real_replace(temporary, destination)
        with patch('validation_budget.Path.replace', autospec=True, side_effect=publish), patch('validation_budget.time.sleep'):
            save(path, {'new': True})
        self.assertEqual(json.loads(path.read_text()), {'new': True})
        self.assertEqual(len(attempts), 2)
        self.assertEqual(list(self.folder.glob('*.tmp')), [])

    def test_locked_reservation_leaves_old_ledger_and_never_invokes_provider(self):
        budget = Budget(self.folder/'budget', self.binding()); client = Mock()
        client.meta.endpoint_url = ENDPOINT; client.meta.config.retries = {'total_max_attempts': 1}
        wrapped = CountedClient(client, budget, 'case', 'chat')
        before = budget.path.read_bytes()
        locked = PermissionError('offline Windows lock'); locked.winerror = 5
        with patch('validation_budget.Path.replace', side_effect=locked), patch('validation_budget.time.sleep'), self.assertRaises(PermissionError):
            wrapped.converse_stream(modelId=ROUTES['chat']['model'], inferenceConfig={'maxTokens': 1024})
        client.converse_stream.assert_not_called()
        self.assertEqual(budget.path.read_bytes(), before)
        self.assertEqual(list(budget.folder.glob('*.tmp')), [])

    def test_budget_resume_reserves_before_sdk_and_stops_at_24(self):
        budget = Budget(self.folder/'budget', self.binding())
        payload = {'modelId': ROUTES['chat']['model'], 'inferenceConfig': {'maxTokens': 1024}}
        for i in range(24): self.assertEqual(budget.reserve('case', 'chat', payload)['sequence'], i+1)
        resumed = Budget(self.folder/'budget', self.binding())
        with self.assertRaises(DeskError): resumed.reserve('case', 'chat', payload)
        self.assertEqual(len(resumed.read()['requests']), 24)

    def test_binding_change_does_not_reset_and_wrong_output_rejected(self):
        budget = Budget(self.folder/'budget', self.binding())
        with self.assertRaises(DeskError): Budget(self.folder/'budget', {**self.binding(), 'different': True})
        with self.assertRaises(DeskError): budget.reserve('case', 'chat', {'modelId': ROUTES['chat']['model'], 'inferenceConfig': {'maxTokens': 1025}})
        self.assertEqual(len(budget.read()['requests']), 0)

    def test_failed_sdk_attempt_consumes_one_slot_no_retry(self):
        budget = Budget(self.folder/'budget', self.binding()); client = Mock()
        client.meta.endpoint_url = ENDPOINT; client.meta.config.retries = {'total_max_attempts': 1}
        client.converse_stream.side_effect = OSError('unavailable')
        wrapped = CountedClient(client, budget, 'case', 'chat')
        with self.assertRaises(DeskError): wrapped.converse_stream(modelId=ROUTES['chat']['model'], inferenceConfig={'maxTokens': 1024})
        self.assertEqual(client.converse_stream.call_count, 1)
        self.assertEqual(budget.read()['requests'][0]['state'], 'sdk_error')


if __name__ == '__main__': unittest.main(verbosity=2)
