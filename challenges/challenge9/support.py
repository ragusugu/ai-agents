"""Shared local fixtures; scripted responses never represent provider inference."""
from copy import deepcopy
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
os.environ['AWS_EC2_METADATA_DISABLED'] = 'true'
from mcp_client.config import MCPConfig


def config(*, database=None, customer='customer-a', probes=False):
    servers = {}
    if probes:
        servers['unfamiliar'] = {'transport': 'stdio', 'command': sys.executable,
            'args': [str(ROOT/'challenges/challenge8/reference_server.py'), '--marker', 'c9', '--count', '60'],
            'cwd': str(ROOT), 'env': {'PYTHONPATH': str(ROOT/'src')}}
    if database:
        servers['preferences'] = {'transport': 'stdio', 'command': sys.executable,
            'args': ['-m', 'context_engineering.memory_server', '--database', str(database), '--customer', customer],
            'cwd': str(ROOT), 'env': {'PYTHONPATH': str(ROOT/'src')}}
    return MCPConfig.model_validate({'version': 1, 'timeout_seconds': 90.0, 'servers': servers})


def call(name, args=None, identifier='call_1'):
    return {'toolUseId': identifier, 'name': name, 'input': args or {}}


def response(*, native=None, text=None, reasoning=False, usage=None):
    blocks = []
    if reasoning:
        blocks.append({'reasoningContent': {'reasoningText': {'text': 'PRIVATE_FIXTURE_REASONING', 'signature': 'fixture-signature'}}})
    blocks.append({'toolUse': native} if native else {'text': text or 'Completed locally.'})
    return {'message': {'role': 'assistant', 'content': blocks}, 'stop': 'tool_use' if native else 'end_turn',
            'usage': usage or {'inputTokens': 0, 'outputTokens': 0}}


class LocalRegistry:
    """Unfamiliar pure local capability, for invariant tests without SDK traffic."""
    def __init__(self):
        self.receipts, self.uncertain_effects, self.records = [], [], []
        self.log_path = ROOT/'.desk/c9-unit-trace.jsonl'
        self.run_started_at = time.monotonic()
        self.prompt_suffix = ''
        self.calls = []

    def configuration(self):
        return {'tools': [{'toolSpec': {'name': 'remote__measure', 'description': 'Measure an unfamiliar payload',
            'inputSchema': {'json': {'type': 'object', 'properties': {'value': {'type': 'string'}},
                                    'required': ['value'], 'additionalProperties': False}}}}]}

    def record(self, value): self.records.append(deepcopy(value))
    def prepare(self, boundary, deadline): pass
    def boundary(self): pass
    def canonical(self, native):
        from context_engineering.artifacts import encode
        return native['name']+encode(native['input']).decode()
    def observe(self, native, result): return result.pop('_fatal', None)
    def validate_final(self, text): pass
    def execute(self, native):
        self.calls.append(deepcopy(native))
        return {'toolResult': {'toolUseId': native['toolUseId'], 'status': 'success',
            'content': [{'json': {'ok': True, 'data': {'value': native['input']['value']}}}]}}
