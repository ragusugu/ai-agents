"""Fresh C10-only provider allowance; immutable binding, no retries/extensions."""
import base64
from contextlib import contextmanager
from datetime import datetime,timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time

from support import ROOT
from agent_loop.limits import price_charge,usage_charge
from context_engineering.artifacts import atomic_write,encode
from model import DeskError

MODEL='us.moonshotai.kimi-k3.1'
ENDPOINT='https://bedrock-runtime.us-east-1.amazonaws.com'
PRICES={'inputTokens':Decimal('4.40'),'outputTokens':Decimal('22.00'),
        'cacheReadInputTokens':Decimal('0.22'),'cacheWriteInputTokens':Decimal('5.50')}
CASES={f'trial-{i:02d}':6 for i in range(1,11)}
OUTPUT=512
WIRE_BYTES=32000
TOKENS=250000
USD=Decimal('1.80')
SECONDS=1800


def wire_encode(payload):
    return json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'),
        default=lambda value:base64.b64encode(value).decode('ascii')).encode('utf-8')


def binding():
    return {'scope':'C10 ten synthetic refund workflow observations','model':MODEL,
        'account_alias':'sugan','region':'us-east-1','endpoint':ENDPOINT,'cases':CASES,'cap':60,
        'max_output':OUTPUT,'max_wire_bytes':WIRE_BYTES,'reported_tokens':TOKENS,
        'reported_usd':str(USD),'overall_seconds':SECONDS,'trial_active_seconds':180,
        'sdk_stream_seconds':60,'prices_usd_per_million':{k:str(v) for k,v in PRICES.items()},
        'authorization':'Human explicitly authorized C10 live tests on 1 December 2026; no host installation or publication.',
        'payload':'Synthetic order MS-91001, INR6000, isolated local receipt/draft and local approval simulation only. No canonical sources, credentials, real payment or sending.'}


class Ledger:
    binding=staticmethod(binding)
    cases=CASES
    maximum_requests=60
    token_checkpoint=TOKENS
    usd_checkpoint=USD
    seconds=SECONDS

    def __init__(self,folder,*,clock=time.time):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.path=self.folder/'ledger.json';self.clock=clock
        if not self.path.exists():
            atomic_write(self.path,encode({'version':1,'binding':self.binding(),'started_unix':clock(),'requests':[]}))
        self.read()

    @contextmanager
    def exclusive(self):
        path=self.folder/'run.lock'
        try:stream=path.open('x')
        except FileExistsError as exc:raise DeskError('C10 ledger in use/interrupted; inspect before any new inference.') from exc
        try:
            with stream:yield self
        finally:path.unlink(missing_ok=True)

    def read(self):
        value=json.loads(self.path.read_text(encoding='utf-8'));rows=value.get('requests',[])
        if (set(value)!={'version','binding','started_unix','requests'} or value['version']!=1 or value['binding']!=self.binding()
                or len(rows)>self.maximum_requests or [r['sequence'] for r in rows]!=list(range(1,len(rows)+1))
                or any(r['case'] not in self.cases for r in rows)):
            raise DeskError('C10 ledger binding/order changed; no inference.')
        return value

    def reserve(self,case,payload):
        if case not in self.cases or payload.get('modelId')!=MODEL or payload.get('inferenceConfig',{}).get('maxTokens')!=OUTPUT:
            raise DeskError('C10 exact Kimi/case/output guard rejected request before SDK.')
        if payload.get('serviceTier',{'type':'default'})!={'type':'default'}:
            raise DeskError('C10 Standard pricing tier required.')
        if 'cachePoint' in json.dumps(payload.get('system',[])+payload.get('toolConfig',{}).get('tools',[])):
            raise DeskError('C10 Kimi Converse explicit caching unsupported.')
        raw=wire_encode(payload)
        if len(raw)>WIRE_BYTES:raise DeskError('C10 request exceeds32000 serialized bytes.')
        value=self.read();rows=value['requests']
        if len(rows)>=self.maximum_requests or sum(r['case']==case for r in rows)>=self.cases[case]:
            raise DeskError('C10 request allowance exhausted; no retry/fallback.')
        if self.clock()-value['started_unix']>=self.seconds:raise DeskError('C10 overall allowance expired.')
        if any(r['state']!='settled' for r in rows):raise DeskError('C10 pending/unknown/over-limit usage freezes further requests.')
        tokens=sum(usage_charge(r['usage']) for r in rows)
        cost=sum((price_charge(r['usage'],PRICES) for r in rows),Decimal(0))
        reserve=len(raw)+2048
        reserved_usd=(Decimal(reserve)*max(PRICES[k] for k in PRICES if k!='outputTokens')+Decimal(OUTPUT)*PRICES['outputTokens'])/Decimal(1000000)
        if tokens+reserve+OUTPUT>self.token_checkpoint or cost+reserved_usd>self.usd_checkpoint:
            raise DeskError('C10 token/cost checkpoint cannot reserve next request.')
        rows.append({'sequence':len(rows)+1,'case':case,'state':'reserved','wire_bytes':len(raw),
            'payload_sha256':hashlib.sha256(raw).hexdigest(),'input_reserved_estimate':reserve,
            'output_reserved':OUTPUT,'cost_reserved_estimate_usd':str(reserved_usd),
            'reserved_utc':datetime.now(timezone.utc).isoformat()})
        atomic_write(self.path,encode(value));return rows[-1]['sequence']

    def update(self,sequence,**fields):
        value=self.read();value['requests'][sequence-1].update(fields);atomic_write(self.path,encode(value))

    def settle(self,sequence,usage):
        try:charge=usage_charge(usage)
        except DeskError:
            self.update(sequence,state='unknown_usage');raise
        value=self.read();row=value['requests'][sequence-1]
        if row['state']=='settled' and row.get('usage')!=usage:
            self.update(sequence,state='unknown_usage');raise DeskError('Conflicting provider usage metadata.')
        state='settled' if charge<=row['input_reserved_estimate']+OUTPUT and usage['outputTokens']<=OUTPUT else 'over_reservation'
        totals=[r['usage'] for r in value['requests'] if r['sequence']!=sequence and 'usage' in r]+[usage]
        if sum(usage_charge(u) for u in totals)>self.token_checkpoint or sum((price_charge(u,PRICES) for u in totals),Decimal(0))>self.usd_checkpoint:state='over_checkpoint'
        self.update(sequence,state=state,usage=usage,reported_cost_usd=str(price_charge(usage,PRICES)))


class CountedClient:
    def __init__(self, client, ledger, case):
        self.client, self.meta, self.ledger, self.case = client, client.meta, ledger, case
        if self.meta.endpoint_url != ENDPOINT or self.meta.config.retries.get('total_max_attempts') != 1:
            raise DeskError('C10 endpoint/retry guard failed before inference.')

    def converse_stream(self, **payload):
        began=time.monotonic()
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
                    if time.monotonic()-began>=60:
                        raise DeskError('C10 request stream deadline reached; no retry.')
                    event = next(self.iterator)
                    if 'metadata' in event:
                        self.usage = event['metadata'].get('usage')
                        ledger.settle(sequence, self.usage)
                    if time.monotonic()-began>=60:
                        ledger.update(sequence,state='over_deadline')
                        raise DeskError('C10 request exceeded stream deadline; freeze further calls.')
                    return event
                except BaseException:
                    self.close(); raise
            def close(self):
                if self.closed: return
                self.closed = True
                close = getattr(source, 'close', None)
                if close: close()
                ledger.update(sequence,elapsed_s=max(0,time.monotonic()-began))
                if self.usage is None:
                    ledger.update(sequence, state='unknown_usage')
        return {**response, 'stream': Stream()}
