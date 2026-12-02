"""One durable 24-call C7 allowance; every actual SDK invocation reserves first."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid

from model import DeskError
from naive_rag.vector_store import ingest_lock

ENDPOINT = 'https://bedrock-runtime.us-east-1.amazonaws.com'
ROUTES = {
    'chat': dict(account='original', profile=None, region='us-east-1', model='global.anthropic.claude-sonnet-5-5'),
    'task': dict(account='sugan', profile='default', region='us-east-1', model='us.moonshotai.kimi-k3.1'),
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
        default=lambda b: {'base64': base64.b64encode(b).decode('ascii')}).encode('utf-8')


def digest(value): return hashlib.sha256(encode(value)).hexdigest()


def safe_payload(value):
    if isinstance(value, dict):
        return {k: {'reasoning_replay_sha256': digest(v)} if k == 'reasoningContent' else safe_payload(v) for k, v in value.items()}
    if isinstance(value, list): return [safe_payload(v) for v in value]
    if isinstance(value, bytes): return {'bytes_sha256': hashlib.sha256(value).hexdigest()}
    return value


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
            stream.flush(); os.fsync(stream.fileno())
        # Retry only publication when Windows scanners briefly lock the ledger.
        # A failed reservation still stops before any provider invocation.
        for attempt in range(5):
            try:
                temp.replace(path)
                break
            except PermissionError as exc:
                if getattr(exc, 'winerror', None) not in (5, 32, 33) or attempt == 4:
                    raise
                time.sleep(.025 * (2 ** attempt))
    finally: temp.unlink(missing_ok=True)


class Budget:
    def __init__(self, folder, binding):
        self.folder, self.binding = Path(folder), binding
        if binding.get('cap') != 24 or binding.get('max_output_tokens') != 1024 or binding.get('automatic_retries') != 0:
            raise DeskError('C7 live allowance must remain 24 total calls /1024 output /zero retries.')
        self.folder.mkdir(parents=True, exist_ok=True); self.path = self.folder/'ledger.json'
        with ingest_lock(self.folder/'budget-lock'):
            if self.path.exists(): self.read()
            else: save(self.path, {'version': 1, 'binding': binding, 'requests': []})

    def read(self):
        value = json.loads(self.path.read_text(encoding='utf-8'))
        if value.get('version') != 1 or value.get('binding') != self.binding:
            raise DeskError('Existing C7 ledger binding differs; it was not reset.')
        rows = value['requests']
        if len(rows) > 24 or [r['sequence'] for r in rows] != list(range(1, len(rows)+1)):
            raise DeskError('Invalid C7 ledger; no inference permitted.')
        return value

    def reserve(self, case, purpose, payload):
        if case not in self.binding['cases'] or self.binding['cases'][case]['purpose'] != purpose:
            raise DeskError('Unapproved C7 live case/route.')
        if payload.get('modelId') != ROUTES[purpose]['model'] or payload.get('inferenceConfig', {}).get('maxTokens') != 1024:
            raise DeskError('C7 model/output binding differs from approval.')
        with ingest_lock(self.folder/'budget-lock'):
            value = self.read()
            if len(value['requests']) >= 24: raise DeskError('C7 live allowance exhausted: 24/24. No extra inference sent.')
            row = dict(sequence=len(value['requests'])+1, id=uuid.uuid4().hex, case=case, purpose=purpose,
                       model=payload['modelId'], payload_sha256=digest(payload), max_output_tokens=1024,
                       state='reserved', reserved_utc=datetime.now(timezone.utc).isoformat())
            value['requests'].append(row); save(self.path, value)
            save(self.folder/f"request-{row['sequence']:02d}.json", safe_payload(payload))
            return row

    def update(self, row, **fields):
        with ingest_lock(self.folder/'budget-lock'):
            value = self.read(); current = value['requests'][row['sequence']-1]
            if current['id'] != row['id']: raise DeskError('C7 ledger reservation identity changed.')
            current.update(fields); save(self.path, value)


class CountedClient:
    def __init__(self, client, budget, case, purpose):
        self.client, self.meta, self.budget, self.case, self.purpose = client, client.meta, budget, case, purpose
        if self.meta.endpoint_url != ENDPOINT or self.meta.config.retries.get('total_max_attempts') != 1:
            raise DeskError('C7 endpoint/retry binding differs; no inference permitted.')

    def converse_stream(self, **payload):
        row = self.budget.reserve(self.case, self.purpose, payload)
        try: response = self.client.converse_stream(**payload)
        except Exception as exc:
            code = getattr(exc, 'response', {}).get('Error', {}).get('Code', type(exc).__name__)
            message = getattr(exc, 'response', {}).get('Error', {}).get('Message', '')
            message = re.sub(r'\b\d{12}\b|arn:[^\s]+', '[redacted-identity]', message)[:1000]
            self.budget.update(row, state='sdk_error', error_code=code, error_message=message)
            raise DeskError('C7 provider request failed: '+code+'; no retry/fallback.') from exc
        self.budget.update(row, state='stream_open', request_id=response.get('ResponseMetadata', {}).get('RequestId'))
        source, budget = response['stream'], self.budget
        path = budget.folder/f"response-{row['sequence']:02d}.jsonl"
        class Stream:
            def __iter__(self):
                try:
                    with path.open('a', encoding='utf-8', newline='\n') as output:
                        for event in source:
                            output.write(json.dumps(safe_payload(event), ensure_ascii=False)+'\n'); output.flush()
                            if 'metadata' in event: budget.update(row, usage=event['metadata'].get('usage', {}))
                            if 'messageStop' in event: budget.update(row, stop=event['messageStop']['stopReason'])
                            yield event
                    budget.update(row, state='consumed')
                except BaseException as exc:
                    budget.update(row, state='stream_failed', error_type=type(exc).__name__); raise
            def close(self):
                close = getattr(source, 'close', None)
                if close: close()
        return {**response, 'stream': Stream()}
