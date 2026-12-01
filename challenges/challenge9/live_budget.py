"""Fresh C9 allowance: exact Kimi route, bounded requests, durable usage accounting."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time

from support import ROOT
from context_engineering.artifacts import atomic_write, encode
from agent_loop.limits import price_charge, usage_charge
from model import DeskError

MODEL = 'us.moonshotai.kimi-k3.1'
ENDPOINT = 'https://bedrock-runtime.us-east-1.amazonaws.com'
PRICES = {'inputTokens': Decimal('4.40'), 'outputTokens': Decimal('22.00'),
          'cacheReadInputTokens': Decimal('0.22'), 'cacheWriteInputTokens': Decimal('5.50')}
BASE_CASES = {'seed': 3, 'irrelevant': 1, 'recall': 3, 'long': 60,
         'cache': 3, 'cleanup': 3, 'code': 3}
REPAIR_CASES = {'seed_fix': 5, 'recall_fix': 3}
CASES = {**BASE_CASES, **REPAIR_CASES, 'long_fix':60}
CAP = sum(BASE_CASES.values())  # Original 76 preserved in the binding/ledger.
OUTPUT = 512
WIRE_BYTES = 48000
TOKEN_CHECKPOINT = 500000
USD_CHECKPOINT = Decimal('3.00')
SECONDS = 1800


def wire_encode(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
        default=lambda b: base64.b64encode(b).decode('ascii')).encode('utf-8')


def binding():
    return {'model': MODEL, 'account_alias': 'sugan', 'region': 'us-east-1', 'endpoint': ENDPOINT,
        'cap': CAP, 'cases': BASE_CASES, 'max_output': OUTPUT, 'max_wire_bytes': WIRE_BYTES,
        'reported_token_checkpoint': TOKEN_CHECKPOINT, 'reported_usd_checkpoint': str(USD_CHECKPOINT),
        'seconds': SECONDS, 'prices_usd_per_million': {k: str(v) for k,v in PRICES.items()},
        'authorization': 'Human delegated necessary C9 testing budget, then required Kimi only, 2026-12-01.',
        'payload_scope': 'Isolated synthetic checkpoint/catalog/order fixtures and operational courier preference only. No canonical data, old history, credentials, sending, deletion or code execution.'}


class Ledger:
    binding = staticmethod(binding)
    cases = CASES
    token_checkpoint = TOKEN_CHECKPOINT
    usd_checkpoint = USD_CHECKPOINT

    def __init__(self, folder, *, clock=time.time):
        self.folder, self.clock = Path(folder), clock
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder/'ledger.json'
        if self.path.exists():
            self.read()
        else:
            atomic_write(self.path, encode({'version': 1, 'binding': self.binding(), 'started_unix': clock(), 'requests': []}))

    @contextmanager
    def exclusive(self):
        path = self.folder/'run.lock'
        try:
            stream = path.open('x')
        except FileExistsError as exc:
            raise DeskError('Live ledger is already in use or interrupted; inspect its lock, never reset it automatically.') from exc
        try:
            with stream:
                yield self
        finally:
            path.unlink(missing_ok=True)

    def read(self):
        data = json.loads(self.path.read_text(encoding='utf-8'))
        rows = data.get('requests', [])
        repair = data.get('repair_allowance')
        if repair is not None and (repair.get('cases') != REPAIR_CASES or repair.get('extra_cap') != 8):
            raise DeskError('C9 repair allowance changed; no inference permitted.')
        long_repair=data.get('long_repair_allowance')
        if long_repair is not None and (long_repair.get('case')!='long_fix' or long_repair.get('cap')!=60 or long_repair.get('prior_used')!=50 or long_repair.get('effective_cap')!=110):
            raise DeskError('C9 bounded long-task repair allowance changed.')
        ceiling=110 if long_repair else CAP+(8 if repair else 0)
        if data.get('version') != 1 or data.get('binding') != self.binding() or len(rows) > ceiling or [r['sequence'] for r in rows] != list(range(1,len(rows)+1)):
            raise DeskError('C9 ledger binding/order changed; no provider request allowed.')
        return data

    def enable_memory_repair(self):
        value = self.read()
        if 'repair_allowance' in value: return
        # One documented short repair, preserving every prior request/binding.
        if not all(any(r['case']==case for r in value['requests']) for case in ('seed','recall')):
            raise DeskError('Memory repair requires the recorded initial seed/recall attempts.')
        value['repair_allowance'] = {'cases':REPAIR_CASES, 'extra_cap':8,
            'reason':'Observed seed cap stopped before memory write; dependent empty-store recall cannot pass. User delegated necessary testing budget; retain USD 3/global token/time guards.',
            'created_utc':datetime.now(timezone.utc).isoformat()}
        atomic_write(self.path,encode(value))

    def enable_long_repair(self):
        value=self.read()
        if value.get('long_repair_allowance'): return
        if len(value['requests'])!=50 or sum(r['case']=='long' for r in value['requests'])!=27 or any(r['state']!='settled' for r in value['requests']):
            raise DeskError('Long repair requires the exact observed 50-settled-request checkpoint; no arbitrary extension.')
        value['long_repair_allowance']={'case':'long_fix','cap':60,'prior_used':50,'effective_cap':110,
            'reason':'First task stopped at 27 on setup restart after compaction; explicit continuation state added and tested. Retire all old unused case quotas; permit one necessary fresh 60-response test under unchanged USD/token/time guards.',
            'created_utc':datetime.now(timezone.utc).isoformat()}
        atomic_write(self.path,encode(value))

    def allowance(self, value):
        rows = value['requests']
        allowed = {**BASE_CASES, **(REPAIR_CASES if value.get('repair_allowance') else {})}
        if value.get('long_repair_allowance'):
            allowed = {key:sum(r['case']==key for r in rows) for key in allowed}
            allowed['long_fix'] = 60
        return allowed, 110 if value.get('long_repair_allowance') else CAP+(8 if value.get('repair_allowance') else 0)

    def reserve(self, case, payload):
        # Pre-transport identity guard; do not rely on a caller's model default.
        if case not in self.cases or payload.get('modelId') != MODEL or payload.get('inferenceConfig',{}).get('maxTokens') != OUTPUT:
            raise DeskError('C9 Kimi-only case/model/output guard rejected request.')
        if payload.get('serviceTier', {'type': 'default'}) != {'type': 'default'}:
            raise DeskError('Only the priced Standard tier is allowed.')
        if 'cachePoint' in json.dumps(payload.get('system', [])+payload.get('toolConfig', {}).get('tools', [])):
            raise DeskError('Explicit Converse cache controls are unsupported for this Kimi deployment.')
        raw = wire_encode(payload)
        if len(raw) > WIRE_BYTES:
            raise DeskError('C9 serialized request exceeds 48000 bytes before transport.')
        value = self.read(); rows = value['requests']
        allowed, ceiling = self.allowance(value)
        if case not in allowed or len(rows) >= ceiling or sum(r['case'] == case for r in rows) >= allowed[case]:
            raise DeskError('C9 total or per-case request allowance exhausted; no retry/fallback.')
        if self.clock()-value['started_unix'] >= SECONDS:
            raise DeskError('C9 global time allowance expired.')
        if any(r.get('state') != 'settled' for r in rows):
            raise DeskError('Prior provider usage is unknown/pending or exceeded reservation; no further request.')
        tokens = sum(usage_charge(r['usage']) for r in rows)
        cost = sum((price_charge(r['usage'], PRICES) for r in rows), Decimal(0))
        # Conservative byte-sized reservation, not a model tokenizer or AWS billing cap.
        input_reserve = len(raw)+2048
        reserved_usd = (Decimal(input_reserve)*max(PRICES[k] for k in PRICES if k!='outputTokens')+
                        Decimal(OUTPUT)*PRICES['outputTokens'])/Decimal(1000000)
        if tokens+input_reserve+OUTPUT > self.token_checkpoint or cost+reserved_usd > self.usd_checkpoint:
            raise DeskError('C9 token/cost checkpoint has insufficient next-call reservation.')
        row = {'sequence':len(rows)+1, 'case':case, 'state':'reserved', 'wire_bytes':len(raw),
               'payload_sha256':hashlib.sha256(raw).hexdigest(), 'input_reserved_estimate': input_reserve,
               'output_reserved':OUTPUT, 'cost_reserved_estimate_usd':str(reserved_usd),
               'reserved_utc':datetime.now(timezone.utc).isoformat()}
        rows.append(row); atomic_write(self.path, encode(value))
        return row['sequence']

    def update(self, sequence, **fields):
        value = self.read()
        value['requests'][sequence-1].update(fields)
        atomic_write(self.path, encode(value))

    def settle(self, sequence, usage):
        charge = usage_charge(usage)
        row = self.read()['requests'][sequence-1]
        state = 'settled' if charge <= row['input_reserved_estimate']+OUTPUT and usage['outputTokens'] <= OUTPUT else 'over_reservation'
        self.update(sequence, state=state, usage=usage, reported_cost_usd=str(price_charge(usage, PRICES)))


class CountedClient:
    def __init__(self, client, ledger, case):
        self.client, self.meta, self.ledger, self.case = client, client.meta, ledger, case
        if self.meta.endpoint_url != ENDPOINT or self.meta.config.retries.get('total_max_attempts') != 1:
            raise DeskError('C9 endpoint/retry guard failed before inference.')

    def converse_stream(self, **payload):
        sequence = self.ledger.reserve(self.case, payload)
        try:
            response = self.client.converse_stream(**payload)
        except Exception as exc:
            self.ledger.update(sequence, state='unknown_usage', error_type=type(exc).__name__)
            raise DeskError('Kimi provider call failed; usage uncertain, no retry/fallback.') from exc
        self.ledger.update(sequence, request_id=response.get('ResponseMetadata',{}).get('RequestId'))
        ledger, source = self.ledger, response['stream']
        class Stream:
            def __init__(self):
                self.iterator = iter(source); self.usage = None; self.closed = False
            def __iter__(self): return self
            def __next__(self):
                try:
                    event = next(self.iterator)
                    if 'metadata' in event:
                        self.usage = event['metadata'].get('usage')
                        ledger.settle(sequence, self.usage)
                    return event
                except BaseException:
                    self.close(); raise
            def close(self):
                if self.closed: return
                self.closed = True
                close = getattr(source, 'close', None)
                if close: close()
                if self.usage is None:
                    ledger.update(sequence, state='unknown_usage')
        return {**response, 'stream': Stream()}
