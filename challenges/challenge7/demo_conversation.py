"""Review-only by default. One four-turn real conversation requires fresh approval."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'challenges/challenge6'))
import desk
import model
import presentation as ui
from configuration import selected_account
from botocore.config import Config
from model import DeskError
from live_validation import save, safe_payload, digest
from naive_rag.vector_store import ingest_lock

MODEL = 'us.moonshotai.kimi-k3.1'
ENDPOINT = 'https://bedrock-runtime.us-east-1.amazonaws.com'
CAP, OUTPUT = 16, 1024
FOLDER = Path(__file__).parent/'evidence/one-conversation-live-20261203'
QUESTIONS = [
    'Look up order MS-10422 and show its status and items.',
    'For that order, find the item with the largest quantity, check its stock, and calculate how much stock would remain.',
    'Find the return policy that applies to that order and cite the source.',
    'Use the verified details to prepare a local email draft to demo@example.com. Save it in the outbox and do not send it.',
]


def proposal():
    routes = {}
    for purpose in ('chat', 'task'):
        value = selected_account(purpose=purpose)
        if (value.name, value.model, value.region) != ('sugan', MODEL, 'us-east-1'):
            raise DeskError('Configured route differs from the proposed Kimi US East route.')
        routes[purpose] = {'account_alias': value.name, 'model': value.model, 'region': value.region}
    return {'status': 'proposal; not authorization and not executed', 'cap': CAP,
            'reviewed_branch': 'ch07', 'reviewed_commit_required_on_execution': True,
            'max_output_tokens_per_request': OUTPUT, 'endpoint': ENDPOINT, 'routes': routes,
            'automatic_retries': 0, 'questions': QUESTIONS, 'conversation': 'one ordinary chat, shared successful history',
            'payload_scope': 'These prompts and requested synthetic order/catalog/policy details; generated local draft to demo@example.com.',
            'local_effect': 'New requested draft under save/outbox; no sending, reservation, refund or source edits.',
            'native_limits': {'steps_per_turn': 6, 'seconds_per_turn': 180, 'token_checkpoint_per_turn': 64000},
            'global_budget_scope': 'All SDK Converse and ConverseStream attempts, including nested workflows and failures.'}


class Ledger:
    def __init__(self, folder, binding):
        self.folder, self.binding = Path(folder), binding
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder/'ledger.json'
        if self.path.exists(): self.read()
        else: save(self.path, {'binding': binding, 'requests': []})

    def read(self):
        value = json.loads(self.path.read_text(encoding='utf-8'))
        if value['binding'] != self.binding or len(value['requests']) > CAP:
            raise DeskError('Live ledger binding changed; no transmission.')
        return value

    def reserve(self, payload, method):
        limit = payload.get('inferenceConfig', {}).get('maxTokens')
        if payload.get('modelId') != MODEL or type(limit) is not int or not 1 <= limit <= OUTPUT:
            raise DeskError('Unapproved model or per-request output cap.')
        if len(json.dumps(safe_payload(payload), ensure_ascii=False).encode('utf-8')) > 131072:
            raise DeskError('Demo payload exceeds 128 KiB; no transmission.')
        with ingest_lock(self.folder/'budget-lock'):
            value = self.read()
            if any(row['state'] != 'settled' for row in value['requests']):
                raise DeskError('A previous attempt failed or has unknown usage; no continuation or replay.')
            if len(value['requests']) >= CAP:
                raise DeskError('Global 16-call budget exhausted; no transmission or retry.')
            number = len(value['requests'])+1
            value['requests'].append({'number': number, 'method': method, 'state': 'reserved',
                                      'max_output_tokens': limit, 'payload_sha256': digest(payload)})
            save(self.path, value)  # Durable charge before SDK transmission, including failures.
            save(self.folder/f'request-{number:02d}.json', safe_payload(payload))
        return number

    def update(self, number, **fields):
        with ingest_lock(self.folder/'budget-lock'):
            value = self.read(); value['requests'][number-1].update(fields); save(self.path, value)


class CountedClient:
    def __init__(self, client, ledger):
        self.client, self.ledger, self.meta = client, ledger, client.meta
        if self.meta.endpoint_url != ENDPOINT or self.meta.config.retries.get('total_max_attempts') != 1:
            raise DeskError('Endpoint/retry binding differs from the proposal.')

    def invoke(self, method, payload):
        number = self.ledger.reserve(payload, method)
        try:
            response = getattr(self.client, method)(**payload)
        except Exception as exc:
            self.ledger.update(number, state='sdk_error', error_type=type(exc).__name__)
            raise DeskError('Provider attempt failed; no automatic retry.') from exc
        if method == 'converse':
            save(self.ledger.folder/f'response-{number:02d}.json', safe_payload(response))
            self.ledger.update(number, state='settled', usage=response.get('usage', {}))
            return response
        source, ledger = response['stream'], self.ledger
        class Stream:
            def __iter__(self):
                usage = None
                try:
                    with (ledger.folder/f'response-{number:02d}.jsonl').open('w', encoding='utf-8') as output:
                        for event in source:
                            output.write(json.dumps(safe_payload(event), ensure_ascii=False)+'\n'); output.flush()
                            if 'metadata' in event: usage = event['metadata'].get('usage')
                            yield event
                    ledger.update(number, state='settled' if usage is not None else 'usage_unknown', usage=usage)
                except BaseException as exc:
                    ledger.update(number, state='stream_failed', error_type=type(exc).__name__, usage=usage)
                    raise
            def close(self):
                source.close()
        return {**response, 'stream': Stream()}

    def converse(self, **payload): return self.invoke('converse', payload)
    def converse_stream(self, **payload): return self.invoke('converse_stream', payload)
    def close(self): self.client.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--reviewed-commit', help='exact reviewed and published ch07 commit required with --execute')
    args = parser.parse_args(argv)
    binding = proposal()
    if not args.execute:
        print(json.dumps(binding, indent=2)); return 0
    current_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    current_branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=ROOT, text=True).strip()
    published = subprocess.check_output(['git', 'rev-parse', 'refs/remotes/origin/ch07'], cwd=ROOT, text=True).strip()
    if current_branch != 'ch07' or args.reviewed_commit != current_commit or current_commit != published:
        raise DeskError('Execute only on the exact reviewed, published ch07 commit; no branch switch or fallback.')
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT).strip():
        raise DeskError('Use a reviewed clean checkout; this runner will not change branches or reset work.')
    if (FOLDER/'ledger.json').exists():
        raise DeskError('This demonstration already has a ledger; no automatic rerun or reset.')
    binding['commit'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    binding['branch'] = subprocess.check_output(['git', 'branch', '--show-current'], cwd=ROOT, text=True).strip()
    binding['status'] = 'execution explicitly requested; original chat must supply direct approval'
    real_session = model.make_aws_session
    from agent_loop.tools import AgentRegistry
    logs = []
    def registry(**kwargs):
        path = FOLDER/f'tool-turn-{len(logs)+1}.jsonl'
        logs.append(str(path))
        return AgentRegistry(**kwargs, log_path=path)
    clients = []
    ledger = Ledger(FOLDER, binding)
    def session(selected):
        if (selected.name, selected.model, selected.region) != ('sugan', MODEL, 'us-east-1'):
            raise DeskError('Account/model/region changed; no alternate route.')
        original = real_session(selected)
        class Session:
            def client(self, service, *, config):
                if service != 'bedrock-runtime': raise DeskError('Only Bedrock runtime is approved.')
                config = config.merge(Config(retries={'total_max_attempts': 1, 'mode': 'standard'}))
                client = CountedClient(original.client(service, config=config), ledger)
                clients.append(client); return client
        return Session()
    inputs = iter([*QUESTIONS, '/save one-conversation', '/exit'])
    output, errors = io.StringIO(), io.StringIO()
    capture = (FOLDER/'conversation.txt').open('w', encoding='utf-8')
    class Tee:
        def __init__(self, visible, buffer): self.visible, self.buffer = visible, buffer
        def write(self, value):
            self.visible.write(value); self.buffer.write(value); capture.write(value)
            self.flush(); return len(value)
        def flush(self): self.visible.flush(); capture.flush()
        def isatty(self): return self.visible.isatty()
    def reader(_):
        value = next(inputs); print('> '+value); return value
    before_env = digest((ROOT/'.env').read_bytes())
    try:
        with ingest_lock(FOLDER/'run-lock'), patch('model.make_aws_session', side_effect=session), \
             patch('agent_loop.tools.AgentRegistry', side_effect=registry), \
             patch('model.MAX_ATTEMPTS', 1), patch.dict(os.environ, {'DESK_MAX_TOKENS': str(OUTPUT), 'HF_HUB_OFFLINE': '1'}), \
             patch('chat_commands.chat_reader', return_value=reader), patch.object(ui, 'enabled', return_value=False), \
             patch('session.SAVE_DIR', str(FOLDER/'sessions')), \
             contextlib.redirect_stdout(Tee(sys.stdout, output)), contextlib.redirect_stderr(Tee(sys.stderr, errors)):
            code, _ = desk._dispatch_cli(['chat', '--agent-steps', '6', '--agent-seconds', '180',
                '--agent-token-budget', '64000', '--agent-output-tokens', str(OUTPUT)])
    finally:
        capture.close()
        save(FOLDER/'report.json', {'binding': binding, 'requests': len(ledger.read()['requests']),
             'tool_logs': logs,
             'configuration_bytes_unchanged': digest((ROOT/'.env').read_bytes()) == before_env,
             'errors': errors.getvalue(), 'attribution': 'actual application output; no fixture model responses'})
        for client in clients: client.close()
    return code


if __name__ == '__main__': raise SystemExit(main())
