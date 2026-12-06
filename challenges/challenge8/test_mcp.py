"""Offline decisions, actual SDK subprocess/HTTP traffic, temporary local effects."""
import asyncio
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
os.environ['AWS_EC2_METADATA_DISABLED'] = 'true'
import jwt
from agent_loop.engine import run
from agent_loop.limits import Limits
from mcp_client.config import MCPConfig, load_config
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from mcp_ops.auth import JWTVerifier
from mcp_ops.service import MeridianService
from model import DeskError
from protocol_spike import request


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def stop_process(process):
    # Windows virtualenv launchers may own a real-interpreter child holding log files.
    if os.name == 'nt' and process.poll() is None:
        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    elif process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


@contextmanager
def http_server(folder, *, port=None, audience=None, outbox=None):
    port = port or free_port()
    key_file = folder/'dev-key.txt'
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(48), encoding='utf-8')
    key = key_file.read_text(encoding='utf-8')
    issuer = 'http://127.0.0.1:8766'
    audience = audience or f'http://127.0.0.1:{port}/mcp'
    env = {**os.environ, 'PYTHONPATH': str(ROOT/'src'),
           'MERIDIAN_MCP_KEY_FILE': str(key_file), 'MERIDIAN_MCP_ISSUER': issuer,
           'MERIDIAN_MCP_AUDIENCE': audience}
    command = [sys.executable, '-m', 'mcp_ops', '--transport', 'streamable-http', '--port', str(port),
               '--outbox', str(outbox or folder/'outbox')]
    fixture = ROOT/'data/challenge7/customer-workflow.fixture.json'
    if fixture.exists():
        command.extend(['--fixture', str(fixture)])
    with (folder/f'http-{port}.log').open('wb') as log:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic()+45
            while True:
                if process.poll() is not None:
                    raise RuntimeError('Meridian HTTP server exited; inspect '+str(folder/f'http-{port}.log'))
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.2):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError('Meridian HTTP startup timeout')
                    time.sleep(.1)
            yield {'port': port, 'url': f'http://127.0.0.1:{port}/mcp',
                   'audience': audience, 'issuer': issuer, 'key': key}
        finally:
            stop_process(process)


def token(server, scope, **overrides):
    now = int(time.time())
    claims = {'iss': server['issuer'], 'aud': server['audience'], 'iat': now,
              'exp': now+600, 'sub': 'local-test-client', 'scope': scope, **overrides}
    return jwt.encode(claims, server['key'], algorithm='HS256')


def rpc(url, method, params=None, bearer=None, ident=1, meta=None):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
               'MCP-Protocol-Version': '2026-07-28', 'Mcp-Method': method}
    if params and 'name' in params:
        headers['Mcp-Name'] = params['name']
    elif params and 'uri' in params:
        headers['Mcp-Name'] = params['uri']
    if bearer:
        headers['Authorization'] = 'Bearer '+bearer
    payload = request(method, params, ident)
    payload['params']['_meta'].update(meta or {})
    req = Request(url, json.dumps(payload).encode(), headers=headers)
    try:
        response = urlopen(req, timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read().decode('utf-8')
        try:
            body = json.loads(raw)
        except ValueError:
            body = {'raw': raw}
        return response.status, dict(response.headers), body


def config_for_stdio(*, synthetic=False, aliases=('meridian',), count=12):
    servers = {}
    for alias in aliases:
        if synthetic:
            args = [str(ROOT/'challenges/challenge8/reference_server.py'), '--marker', alias, '--count', str(count)]
        else:
            args = ['-m', 'mcp_ops']
        servers[alias] = {'transport': 'stdio', 'command': sys.executable, 'args': args,
            'cwd': str(ROOT), 'env': {'PYTHONPATH': str(ROOT/'src'), 'AWS_EC2_METADATA_DISABLED': 'true'},
            'trusted': not synthetic, **({'prompt': 'delay-apology'} if not synthetic else {})}
    return MCPConfig.model_validate({'version': 1, 'timeout_seconds': 45.0, 'servers': servers})


class MCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT/'challenges/challenge8/evidence').mkdir(parents=True, exist_ok=True)
        base = ROOT/'.desk/c8-tests'
        base.mkdir(parents=True, exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(prefix='run-', dir=base)
        cls.folder = Path(cls.temp.name)
        cls.server_context = http_server(cls.folder)
        cls.server = cls.server_context.__enter__()
        cls.rw = token(cls.server, 'meridian:read meridian:write')
        cls.ro = token(cls.server, 'meridian:read')
        cls.auth_results = []

    @classmethod
    def tearDownClass(cls):
        cls.server_context.__exit__(None, None, None)
        evidence = ROOT/'challenges/challenge8/evidence'
        evidence.mkdir(exist_ok=True)
        (evidence/'auth-matrix.json').write_text(json.dumps(cls.auth_results, indent=2)+'\n', encoding='utf-8')
        cls.temp.cleanup()

    def setUp(self):
        self.a = patch('boto3.client', side_effect=AssertionError('NO INFERENCE')).start()
        self.b = patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE')).start()

    def tearDown(self):
        patch.stopall()

    def call(self, method, params=None, bearer=None):
        return rpc(self.server['url'], method, params, bearer)

    def test_authentication_matrix(self):
        wrong_signature = jwt.encode({'iss': self.server['issuer'], 'aud': self.server['audience'],
             'iat': int(time.time()), 'exp': int(time.time())+600, 'sub': 'test', 'scope': 'meridian:read'},
             secrets.token_urlsafe(48), algorithm='HS256')
        for case, bearer in [('missing', None), ('malformed', 'invalid'),
                ('expired', token(self.server, 'meridian:read', exp=int(time.time())-30)),
                ('wrong_audience', token(self.server, 'meridian:read', aud='http://127.0.0.1:1/other')),
                ('wrong_issuer', token(self.server, 'meridian:read', iss='http://127.0.0.1:1')),
                ('wrong_signature', wrong_signature)]:
            with self.subTest(case=case):
                status, headers, body = self.call('tools/list', bearer=bearer)
                self.auth_results.append({'case': case, 'http_status': status, 'rejected': status == 401})
                self.assertEqual(status, 401, body)

    def test_direct_read_token_write_denied_without_effect(self):
        outbox = self.folder/'outbox'
        before = set(outbox.glob('*.json'))
        status, _, body = self.call('tools/call', {'name': 'draft_email', 'arguments': {
            'to': 'test@example.com', 'subject': 'DENIED TEST', 'body': 'No publication allowed.'}}, self.ro)
        self.assertTrue(status == 403 or body.get('error', {}).get('message') == 'insufficient_scope', body)
        self.assertEqual(before, set(outbox.glob('*.json')))
        self.auth_results.append({'case': 'read_token_write', 'http_status': status,
                                  'protocol_error': body.get('error'), 'outbox_unchanged': True})

    def test_write_scope_is_independent(self):
        write_only = token(self.server, 'meridian:write')
        _, _, body = self.call('tools/call', {'name': 'get_order', 'arguments': {'order_id': 'MS-10099'}}, write_only)
        self.assertEqual(body.get('error', {}).get('message'), 'insufficient_scope', body)
        _, _, body = self.call('tools/call', {'name': 'draft_email', 'arguments': {
            'to': 'test@example.com', 'subject': 'WRITE ONLY', 'body': 'Local synthetic draft.'}}, write_only)
        self.assertFalse(body['result']['isError'], body)

    def test_stale_snapshot_and_expired_deadline_cannot_publish(self):
        outbox = self.folder/'outbox'
        for metadata, code in [({'desk/snapshot': '0'*64}, 'source_changed'),
                               ({'desk/deadline-unix': time.time()-1}, 'deadline_expired')]:
            before = set(outbox.glob('*.json'))
            _, _, body = rpc(self.server['url'], 'tools/call', {'name': 'draft_email', 'arguments': {
                'to': 'test@example.com', 'subject': 'MUST NOT WRITE', 'body': 'Test boundary.'}}, self.rw,
                meta=metadata)
            self.assertTrue(body['result']['isError'], body)
            self.assertEqual(body['result']['structuredContent']['error']['code'], code)
            self.assertEqual(before, set(outbox.glob('*.json')))

    def test_invalid_citation_and_extra_argument_are_rejected(self):
        before = set((self.folder/'outbox').glob('*.json'))
        _, _, body = self.call('tools/call', {'name': 'draft_email', 'arguments': {
            'to': 'test@example.com', 'subject': 'BAD CITATION', 'body': 'Unknown [shipping.md#999999].'}}, self.rw)
        self.assertTrue(body['result']['isError'], body)
        self.assertEqual(before, set((self.folder/'outbox').glob('*.json')))
        _, _, body = self.call('tools/call', {'name': 'calculate', 'arguments': {
            'expression': '2+2', 'unexpected': True}}, self.ro)
        self.assertTrue('error' in body or body.get('result', {}).get('isError'), body)

    def test_self_contained_tool_structured_annotations(self):
        # First call on this HTTP request; deliberately no initialize/discover.
        status, headers, body = self.call('tools/call', {'name': 'calculate', 'arguments': {'expression': '0.1 + 0.2'}}, self.ro)
        self.assertEqual(status, 200, body)
        self.assertFalse(any(k.lower() == 'mcp-session-id' for k in headers))
        self.assertEqual(body['result']['structuredContent']['data']['result'], '0.3')
        _, _, listing = self.call('tools/list', bearer=self.ro)
        tools = {t['name']: t for t in listing['result']['tools']}
        self.assertTrue(tools['get_order']['annotations']['readOnlyHint'])
        self.assertFalse(tools['draft_email']['annotations']['readOnlyHint'])
        self.assertIn('outputSchema', tools['calculate'])

    def test_catalog_default_factory_and_strict_filter_contract(self):
        _, _, result = self.call('tools/call', {'name': 'search_catalog', 'arguments': {
            'query': 'MS-SAF-0210'}}, self.ro)
        self.assertFalse(result['result']['isError'], result)
        product = result['result']['structuredContent']['data']['products'][0]
        self.assertIsInstance(product['unit_price'], str)
        _, _, result = self.call('tools/call', {'name': 'search_catalog', 'arguments': {
            'query': 'MS-SAF-0210', 'filters': {'min_price': '20.00', 'max_price': '1.00'}}}, self.ro)
        self.assertTrue('error' in result or result.get('result', {}).get('isError'), result)

    def test_resources_and_prompt(self):
        _, _, listing = self.call('resources/list', bearer=self.ro)
        resources = listing['result']['resources']
        self.assertEqual(len(resources), len(list((ROOT/'data/policies').glob('*.md'))))
        resource = resources[0]
        _, _, body = self.call('resources/read', {'uri': resource['uri']}, self.ro)
        self.assertEqual(body['result']['contents'][0]['text'],
                         (ROOT/'data/policies'/resource['name']).read_bytes().decode('utf-8'))
        _, _, body = self.call('resources/read', {'uri': 'meridian://policies/../../.env'}, self.ro)
        self.assertIn('error', body)
        _, _, body = self.call('prompts/get', {'name': 'delay-apology', 'arguments': {'customer': 'Alder Packaging LLC'}}, self.ro)
        self.assertIn('Alder Packaging LLC', json.dumps(body['result']))

    def test_resource_discovery_hash_rejects_changed_source(self):
        base = self.folder/'resource-change'
        policies = base/'policies'
        policies.mkdir(parents=True, exist_ok=True)
        source = policies/'test.md'
        source.write_bytes(b'# First version\n')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        service = MeridianService(data_dir=base)
        self.assertEqual(service.read_policy('test.md', digest), '# First version\n')
        source.write_bytes(b'# Changed version\n')
        with self.assertRaises(ValueError) as caught:
            service.read_policy('test.md', digest)
        self.assertEqual(caught.exception.code, 'source_changed')

    def test_fresh_request_draft_deduplicates(self):
        args = {'to': 'test@example.com', 'subject': 'Fresh client',
                'body': 'A synthetic local draft.'}
        receipts = []
        for ident in [101, 102]:
            status, _, body = rpc(self.server['url'], 'tools/call',
                {'name': 'draft_email', 'arguments': args}, self.rw, ident)
            self.assertEqual(status, 200, body)
            self.assertFalse(body['result']['isError'], body)
            receipts.append(body['result']['structuredContent']['data'])
        self.assertEqual(receipts[0]['draft_id'], receipts[1]['draft_id'])
        self.assertFalse(receipts[0]['sent'])
        self.assertTrue(receipts[1]['reused'])

    def test_stdio_sdk_discovery_and_exact_decimal(self):
        from conversation_runtime import ConversationRegistry
        with Connections(config_for_stdio()) as connections:
            registry = MCPRegistry(connections, log_path=self.folder/'stdio.jsonl')
            wrapped = ConversationRegistry(registry, question='Calculate using the configured server',
                execute=lambda call: self.fail('No host workflow was requested.'))
            self.assertEqual(connections.discovery['meridian']['protocol_version'], '2026-07-28')
            result = wrapped.execute({'name': 'meridian__calculate', 'toolUseId': 'stdio1', 'input': {'expression': '340 * 1875 * (1 - 12 / 100)'}})
            value = result['toolResult']['content'][0]['json']['data']['structuredContent']['data']
            self.assertEqual(value['result'], '561000.00')
            self.assertIn('Meridian', wrapped.prompt_suffix)
            with self.assertRaises(DeskError):
                wrapped.validate_final('Invented source [unknown.md#1].')
            wrapped.validate_final('The actual result is 561000.00.')

    def test_unknown_config_only_and_same_name_routing_native_loop(self):
        with Connections(config_for_stdio(synthetic=True, aliases=('first', 'second'))) as connections:
            registry = MCPRegistry(connections, log_path=self.folder/'generic.jsonl')
            for alias in ['first', 'second']:
                value = registry.execute({'name': alias+'__probe_0', 'toolUseId': alias,
                                          'input': {'value': 'new-capability'}})
                raw = value['toolResult']['content'][0]['json']['data']
                data = raw.get('structuredContent')
                if data is None:
                    data = json.loads(raw['content'][0]['text'])
                self.assertEqual(data['marker'], alias)
            responses = iter([
                {'message': {'role': 'assistant', 'content': [{'toolUse': {'name': 'first__probe_1', 'toolUseId': 'native_1', 'input': {'value': 'loop-test'}}}]}, 'stop': 'tool_use', 'usage': {'inputTokens': 10, 'outputTokens': 10}},
                {'message': {'role': 'assistant', 'content': [{'text': 'Completed using the returned synthetic identity.'}]}, 'stop': 'end_turn', 'usage': {'inputTokens': 10, 'outputTokens': 10}}])
            def transport(*args, **kwargs):
                return next(responses)
            activity = []
            result = run('Call the unfamiliar capability.', client=object(), model='SCRIPTED',
                         registry=registry, limits=Limits(max_steps=8, seconds=120, token_budget=64000),
                         transport=transport, progress=activity.append)
            self.assertTrue(result['accepted'], result)
            self.assertEqual(result['completed_operations'], 1)
            self.assertEqual(result['provider_requests'], 0)
            self.assertEqual([event['status'] for event in activity if 'status' in event], ['running', 'completed'])
            self.assertEqual([event['call_id'] for event in activity if 'status' in event], ['native_1', 'native_1'])
            # An arbitrary server's output schema must not trigger remote schema retrieval.
            original = deepcopy(connections.discovery['first']['tools'])
            connections.discovery['first']['tools'][0]['outputSchema'] = {
                '$ref': 'https://must-not-contact.invalid/schema.json'}
            try:
                with self.assertRaises(DeskError):
                    MCPRegistry(connections, log_path=self.folder/'rejected-schema.jsonl')
            finally:
                connections.discovery['first']['tools'] = original

    def test_config_rejects_bad_references_before_launch(self):
        path = self.folder/'bad.json'
        path.write_text(json.dumps({'version': 1, 'servers': {'bad': {'transport': 'streamable-http',
            'url': 'https://example.com/mcp', 'bearer_env': 'NONEXISTENT_C8_SECRET_312'}}}), encoding='utf-8')
        with self.assertRaises(DeskError):
            load_config(path)

    def test_sdk_http_client_with_explicit_token(self):
        config = MCPConfig.model_validate({'version': 1, 'timeout_seconds': 45.0, 'servers': {
            'remote': {'transport': 'streamable-http', 'url': self.server['url'],
                'bearer_env': 'C8_TEST_BEARER', 'trusted': True, 'prompt': 'delay-apology'}}})
        with patch.dict(os.environ, {'C8_TEST_BEARER': self.ro}), Connections(config) as connections:
            registry = MCPRegistry(connections, log_path=self.folder/'http-sdk.jsonl')
            output = registry.execute({'name': 'remote__calculate', 'toolUseId': 'http-native',
                                      'input': {'expression': '2 * 3'}})
            self.assertTrue(output['toolResult']['content'][0]['json']['ok'])

    def test_two_instance_round_robin_shared_durable_outbox(self):
        hits = []
        proxy_port = free_port()
        audience = f'http://127.0.0.1:{proxy_port}/mcp'
        with http_server(self.folder, audience=audience) as one, http_server(self.folder, audience=audience) as two:
            targets = [one['url'], two['url']]
            class Proxy(BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass
                def do_POST(self):
                    target = targets[len(hits) % 2]
                    hits.append(target)
                    body = self.rfile.read(int(self.headers['Content-Length']))
                    headers = {key: value for key, value in self.headers.items()
                               if key.lower() not in {'host', 'content-length', 'connection'}}
                    try:
                        response = urlopen(Request(target, body, headers=headers), timeout=30)
                    except HTTPError as exc:
                        response = exc
                    with response:
                        payload = response.read()
                        self.send_response(response.status)
                        self.send_header('Content-Type', response.headers.get('Content-Type', 'application/json'))
                        self.send_header('Content-Length', str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
            proxy = ThreadingHTTPServer(('127.0.0.1', proxy_port), Proxy)
            worker = threading.Thread(target=proxy.serve_forever, daemon=True)
            worker.start()
            try:
                receipts = []
                for _ in range(2):
                    _, headers, result = rpc(audience, 'tools/call', {'name': 'draft_email', 'arguments': {
                        'to': 'test@example.com', 'subject': 'ROUND ROBIN', 'body': 'Shared local durable draft.'}},
                        token(one, 'meridian:read meridian:write'))
                    self.assertFalse(any(key.lower() == 'mcp-session-id' for key in headers))
                    receipts.append(result['result']['structuredContent']['data'])
                self.assertEqual(receipts[0]['draft_id'], receipts[1]['draft_id'])
                self.assertTrue(receipts[1]['reused'])
                self.assertEqual(hits, targets)
                (ROOT/'challenges/challenge8/evidence/round-robin.json').write_text(json.dumps({
                    'instances': 2, 'consecutive_distinct_targets': True, 'sticky_sessions': False,
                    'same_draft_id': True, 'second_receipt_reused': True,
                    'sent': False, 'actual_provider_requests': 0}, indent=2)+'\n', encoding='utf-8')
            finally:
                proxy.shutdown()
                proxy.server_close()
                worker.join(timeout=5)

    def test_generic_engine_has_no_business_dispatch(self):
        for path in ['src/agent_loop/engine.py', 'src/conversation_runtime.py']:
            source = (ROOT/path).read_text(encoding='utf-8')
            for name in ['search_policies', 'draft_email', 'get_order', 'check_stock', 'AgentBackends', 'policy_chunks']:
                with self.subTest(path=path, business_name=name):
                    self.assertNotIn(name, source)

    def test_ordinary_chat_keeps_dynamic_mcp_tools_and_natural_workflows(self):
        import contextlib
        import io
        from unittest.mock import Mock
        from challenges.challenge6.test_tool_calling import events, call
        import desk
        with Connections(config_for_stdio(synthetic=True, aliases=('first',))) as connections:
            from guardrails.mcp import create_review
            create_review(connections.config,connections.discovery,{'first':['probe_1']},self.folder/'ordinary-review.json')
            client = Mock()
            client.converse_stream.side_effect = [
                {'stream': events(call('first__probe_1', {'value': 'ordinary chat'}, 'private-native'))},
                {'stream': events(text='Returned the actual synthetic server identity.')},
            ]
            args = desk.build_parser().parse_args(['chat', '--model', 'offline', '--mcp-config', 'configured-by-fixture'])
            self.assertFalse(args.agent)
            args._mcp_connections = connections
            inputs = iter(['Use the discovered capability.', '/exit'])
            output = io.StringIO()
            with patch('desk.make_client', return_value=client), \
                 patch('chat_commands.chat_reader', return_value=lambda _: next(inputs)), \
                 patch('presentation.enabled', return_value=False), contextlib.redirect_stdout(output):
                desk.cmd_chat(args)
            names = {item['toolSpec']['name'] for item in client.converse_stream.call_args_list[0].kwargs['toolConfig']['tools']}
            self.assertIn('first__probe_1', names)
            self.assertIn('answer_documents',names)
            self.assertTrue({'ingest_policies','structured_output'}.isdisjoint(names))
            self.assertNotIn('get_order', names)  # No hardcoded C7 business registry replaces discovery.
            request = client.converse_stream.call_args_list[0].kwargs
            prompt = json.dumps(request['system'])
            for absent in ['search_policies', 'draft_email', 'get_order', 'check_stock']:
                self.assertNotIn(absent, prompt)
            replay = client.converse_stream.call_args_list[1].kwargs['messages']
            native = replay[-1]['content'][0]['toolResult']
            self.assertEqual(native['toolUseId'], 'private-native')
            self.assertEqual(native['status'], 'success')
            self.assertIn('first', json.dumps(native))
            self.assertEqual(client.converse_stream.call_count, 2)
            self.assertIn('Probe 1 (first)', output.getvalue())
            self.assertNotIn('private-native', output.getvalue())

    def test_mcp_default_save_outbox_and_explicit_override(self):
        default_root = self.folder/'default-draft-root'
        args = {'to': 'fixture@example.com', 'subject': 'Offline MCP path check', 'body': 'Local offline fixture.'}
        with patch('agent_loop.tools.ROOT', default_root):
            value, _ = MeridianService().call('draft_email', args)
        self.assertTrue(value['ok'], value)
        self.assertTrue((default_root/'save'/'outbox'/value['data']['file']).is_file())
        custom = self.folder/'explicit-custom-outbox'
        first, _ = MeridianService(outbox=custom).call('draft_email', args)
        second, _ = MeridianService(outbox=custom).call('draft_email', args)
        self.assertTrue(first['ok']); self.assertTrue(second['data']['reused'])
        self.assertTrue((custom/first['data']['file']).is_file())
        self.assertFalse(first['data']['sent'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
