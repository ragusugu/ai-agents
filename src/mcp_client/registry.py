"""Discovered MCP capabilities adapted to the provider-neutral loop contract."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid

from jsonschema import Draft202012Validator, ValidationError
from model import DeskError

META_KEY = 'desk/evidence-v1'
ROOT = Path(__file__).resolve().parents[2]


def _check_schema(schema, *, object_root=True):
    Draft202012Validator.check_schema(schema)
    if object_root and schema.get('type') != 'object':
        raise DeskError('MCP model tool input schemas must have an object root.')
    def walk(value):
        if isinstance(value, dict):
            if '$ref' in value and not value['$ref'].startswith('#/'):
                raise DeskError('Remote JSON Schema references are not supported.')
            if any(k in value for k in ('$dynamicRef', '$recursiveRef', 'contentSchema')):
                raise DeskError('This MCP schema uses a construct unsupported by the model adapter.')
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
    walk(schema)


def _defaults(value, schema, root):
    value = deepcopy(value)
    if '$ref' in schema:
        target = root
        for part in schema['$ref'][2:].split('/'):
            target = target[part.replace('~1', '/').replace('~0', '~')]
        schema = target
    if isinstance(value, dict):
        for key, definition in schema.get('properties', {}).items():
            if key not in value and 'default' in definition:
                value[key] = deepcopy(definition['default'])
            if key in value:
                value[key] = _defaults(value[key], definition, root)
    if isinstance(value, list) and isinstance(schema.get('items'), dict):
        value = [_defaults(item, schema['items'], root) for item in value]
    return value


class MCPRegistry:
    def __init__(self, connections, *, log_path=None, clock=time.monotonic, event_sink=None):
        self.connections = connections
        self.event_sink = event_sink
        self.clock = clock
        self.run_started_at = connections.started_at if connections.startup_pending else clock()
        connections.startup_pending = False
        self.deadline = None
        self.turn_id = uuid.uuid4().hex
        self.log_path = Path(log_path) if log_path else ROOT/'.desk/mcp-calls'/(self.turn_id+'.jsonl')
        self.records = []
        self.tools, self.routes, self.contracts = [], {}, {}
        self.output_contracts = {}
        self.receipts, self.uncertain_effects = [], []
        self.evidence, self.snapshots = {}, {}
        self.prompt_suffix = ''
        for alias, discovery in connections.discovery.items():
            server = connections.config.servers[alias]
            remote_names = set()
            for tool in discovery['tools']:
                remote = tool['name']
                if remote in remote_names:
                    raise DeskError('A server published duplicate tool names.')
                remote_names.add(remote)
                if server.allow_tools is not None and remote not in server.allow_tools:
                    continue
                self._add(alias, remote, tool['inputSchema'], tool.get('description') or remote,
                          output_schema=tool.get('outputSchema'))
            # Generic resource/prompt adapters; the server's capabilities are still discovered remotely.
            for operation, schema in {
                'resources_list': {'type': 'object', 'properties': {}, 'additionalProperties': False},
                'resource_read': {'type': 'object', 'properties': {'uri': {'type': 'string'}}, 'required': ['uri'], 'additionalProperties': False},
                'prompts_list': {'type': 'object', 'properties': {}, 'additionalProperties': False},
                'prompt_get': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'arguments': {'type': 'object', 'additionalProperties': {'type': 'string'}, 'default': {}}}, 'required': ['name'], 'additionalProperties': False},
            }.items():
                self._add(alias, operation, schema, 'MCP '+operation.replace('_', ' ')+' on '+alias,
                          operation=operation)
            prompt = discovery.get('prompt')
            if prompt:
                for message in prompt.get('messages', []):
                    content = message['content']
                    if content.get('type') != 'text':
                        raise DeskError('Configured MCP prompts must contain text supported by this model adapter.')
                    self.prompt_suffix += '\n'+content['text']
        if not self.tools:
            raise DeskError('No MCP tools are available.')
        if len(self.tools) > 256:
            raise DeskError('Discovered tools exceed the model adapter limit (256).')

    def _add(self, alias, remote, schema, description, *, operation=None, output_schema=None):
        _check_schema(schema)
        name = re.sub(r'[^A-Za-z0-9_-]', '_', alias+'__'+remote)
        if len(name) > 64:
            name = name[:47]+'_'+hashlib.sha256((alias+'\0'+remote).encode()).hexdigest()[:16]
        if name in self.routes:
            raise DeskError('MCP tool/provider name collision; change the configured alias.')
        self.routes[name] = (alias, remote, operation)
        self.contracts[name] = deepcopy(schema)
        self.tools.append({'toolSpec': {'name': name, 'description': description,
                                       'inputSchema': {'json': deepcopy(schema)}}})
        if output_schema is not None:
            _check_schema(output_schema, object_root=False)
            self.output_contracts[name] = deepcopy(output_schema)

    def configuration(self):
        return {'tools': deepcopy(self.tools)}

    def record(self, event):
        value = {'turn_id': self.turn_id, **event}
        for key in ('input', 'result'):
            if key in value:
                raw = json.dumps(value[key], ensure_ascii=False, allow_nan=False).encode()
                value[key] = {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        try:
            if self.event_sink is not None:
                self.event_sink(value)
                self.records.append(value)
                return
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open('a', encoding='utf-8', newline='\n') as stream:
                stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False)+'\n')
                stream.flush()
                os.fsync(stream.fileno())
        except (OSError, ValueError) as exc:
            raise DeskError('MCP audit log could not be persisted; no completion was accepted.') from exc
        self.records.append(value)

    def prepare(self, boundary, deadline):
        self.deadline = deadline
        self.record({'event': 'discovery', 'servers': {
            name: {'protocol': item['protocol_version'], 'tools': len(item['tools'])}
            for name, item in self.connections.discovery.items()},
            'unavailable': self.connections.unavailable})

    def boundary(self):
        if self.connections.closed or not self.connections.thread.is_alive():
            raise DeskError('MCP session runtime is closed; no local fallback.')

    def canonical(self, call):
        schema = self.contracts.get(call['name'])
        args = _defaults(call['input'], schema, schema) if schema else call['input']
        return call['name']+':'+json.dumps(args, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':'))

    def _metadata(self, alias, raw):
        if not self.connections.config.servers[alias].trusted:
            return None
        meta = (raw.get('_meta') or {}).get(META_KEY)
        if meta is None:
            return None
        if not isinstance(meta, dict) or meta.get('version') != 1:
            raise DeskError('Trusted MCP result metadata is invalid.')
        snapshot = meta.get('snapshot')
        if snapshot:
            previous = self.snapshots.setdefault(alias, snapshot)
            if snapshot != previous:
                raise DeskError('MCP source snapshot changed during the run.')
        for evidence in meta.get('evidence', []):
            key, text = evidence['id'], evidence['text']
            if hashlib.sha256(text.encode()).hexdigest() != evidence['sha256']:
                raise DeskError('MCP evidence hash does not match its content.')
            old = self.evidence.setdefault(key, text)
            if old != text:
                raise DeskError('MCP evidence ID changed content; stopped.')
        self.receipts.extend(deepcopy(meta.get('receipts', [])))
        self.uncertain_effects.extend(deepcopy(meta.get('uncertain_effects', [])))
        return meta.get('fatal')

    def execute(self, call):
        name = call['name']
        self.record({'event': 'requested', 'call_id': call['toolUseId'], 'tool': name, 'input': call['input']})
        fatal = None
        try:
            if name not in self.routes:
                raise ValueError('Unknown discovered tool.')
            schema = self.contracts[name]
            arguments = _defaults(call['input'], schema, schema)
            Draft202012Validator(schema).validate(arguments)
            alias, remote, operation = self.routes[name]
            def request(method, *args, **kwargs):
                remaining = self.deadline-self.clock() if self.deadline else None
                return self.connections.call(alias, method, *args, seconds=remaining, **kwargs)
            if operation == 'resources_list':
                raw = {'contents': request('_catalog', 'list_resources', 'resources')}
            elif operation == 'prompts_list':
                raw = {'contents': request('_catalog', 'list_prompts', 'prompts')}
            elif operation == 'resource_read':
                raw = request('read_resource', arguments['uri'], cache_mode='bypass')
            elif operation == 'prompt_get':
                raw = request('get_prompt', arguments['name'], arguments.get('arguments', {}))
            else:
                current = request('_catalog', 'list_tools', 'tools')
                original = self.connections.discovery[alias]['tools']
                def signature(tools):
                    return sorted((t['name'], json.dumps(t['inputSchema'], sort_keys=True),
                                   json.dumps(t.get('outputSchema'), sort_keys=True), t.get('description'), json.dumps(t.get('annotations'),sort_keys=True)) for t in tools)
                if signature(current) != signature(original):
                    raise DeskError('MCP tool schemas changed within the run; restart discovery explicitly.')
                meta = {'desk/snapshot': self.snapshots[alias]} if alias in self.snapshots else {}
                if self.deadline:
                    meta['desk/deadline-unix'] = time.time()+max(0, min(
                        self.connections.timeout, self.deadline-self.clock()))
                raw = request('call_tool', remote, arguments, meta=meta)
            fatal = self._metadata(alias, raw)
            if name in self.output_contracts and not raw.get('isError', False):
                try:
                    Draft202012Validator(self.output_contracts[name]).validate(raw.get('structuredContent'))
                except ValidationError as exc:
                    raise DeskError('MCP tool result does not match its published output schema.') from exc
            # Every returned block must be representable; never silently drop media.
            blocks = raw.get('content', raw.get('contents', []))
            if operation == 'prompt_get':
                blocks = [message['content'] for message in raw.get('messages', [])]
            for block in blocks:
                if 'type' in block and block['type'] not in {'text', 'resource_link', 'resource'}:
                    raise DeskError('MCP returned a media type unsupported by this model adapter.')
                if block.get('type') == 'resource' and 'blob' in block.get('resource', {}):
                    raise DeskError('Binary MCP resources are unsupported by this model adapter.')
            if operation == 'resource_read':
                for block in raw.get('contents', []):
                    if 'blob' in block:
                        raise DeskError('Binary MCP resources are unsupported by this model adapter.')
            envelope = {'ok': not raw.get('isError', False), 'data': raw}
        except (ValidationError, ValueError) as exc:
            envelope = {'ok': False, 'error': {'code': 'invalid_arguments', 'message': 'Arguments do not match a discovered tool.', 'retryable': False}}
        except DeskError as exc:
            self.uncertain_effects.append({'tool': name, 'state': 'inspect_remote_effects_before_resume'})
            raise
        json.dumps(envelope, ensure_ascii=False, allow_nan=False)
        result = {'toolResult': {'toolUseId': call['toolUseId'],
                  'status': 'success' if envelope['ok'] else 'error', 'content': [{'json': envelope}]}}
        if fatal:
            result['_fatal'] = fatal
        self.record({'event': 'result', 'call_id': call['toolUseId'], 'tool': name,
                     'status': result['toolResult']['status'], 'result': result})
        return result

    def observe(self, call, result):
        return result.pop('_fatal', None)

    def validate_final(self, text):
        cited = set(re.findall(r'\[([^\[\]\r\n]+#\d+)\]', text))
        if not cited <= self.evidence.keys() or (self.evidence and not cited):
            raise DeskError('Evidence citation-format validation failed; draft rejected and not saved.')
