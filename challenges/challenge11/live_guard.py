"""One fresh, finite C11 validation allowance; old ledgers are never opened."""
from decimal import Decimal
import json
from pathlib import Path
import threading
import time
from agent_loop.limits import price_charge,usage_charge
from context_engineering.artifacts import atomic_write,encode
from model import DeskError

MODEL='us.moonshotai.kimi-k3.1'
PRICES={k:Decimal(v) for k,v in {'inputTokens':'4.40','outputTokens':'22','cacheReadInputTokens':'.22','cacheWriteInputTokens':'5.50'}.items()}
BINDING={'scope':'C11 one synthetic refund plus sequential 500-seed-order Break It','model':MODEL,'max_requests':16,'tokens':250000,'usd':'1.80','wire_bytes':64000,'max_output':1024,'seconds':1200,'retries':0,'fallback':False,'data':'synthetic mock/local unsent refund; read-only synthetic seed orders/catalog/policies only'}


class GuardedClient:
    def __init__(self,client,folder,*,clock=time.time):
        self.client=client;self.path=Path(folder)/'allowance.json';self.clock=clock;self.lock=threading.Lock()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():raise DeskError('Fresh C11 allowance already exists; no automatic rerun.')
        self.value={'binding':BINDING,'started':clock(),'requests':[]}
        self.save()

    def save(self):atomic_write(self.path,encode(self.value))

    def converse(self,**payload):
        # Serial SDK calls only in this finite validation; graph overlap is tested separately.
        with self.lock:
            raw=encode(payload);rows=self.value['requests'];output=payload.get('inferenceConfig',{}).get('maxTokens')
            if payload.get('modelId')!=MODEL or type(output) is not int or not 1<=output<=1024 or len(raw)>64000:
                raise DeskError('C11 exact route/output/input guard rejected request.')
            if any(r['state']!='settled' for r in rows) or len(rows)>=16 or self.clock()-self.value['started']>1200:
                raise DeskError('C11 allowance exhausted, expired or uncertain; no further inference.')
            tokens=sum(usage_charge(r['usage']) for r in rows)
            cost=sum((price_charge(r['usage'],PRICES) for r in rows),Decimal(0))
            reserved=len(raw)+2048+output
            if tokens+reserved>250000 or cost+(Decimal(len(raw)+2048)*Decimal('5.50')+Decimal(output)*Decimal('22'))/Decimal(1000000)>Decimal('1.80'):
                raise DeskError('C11 next-request reservation exceeds checkpoint.')
            row={'sequence':len(rows)+1,'state':'reserved','wire_bytes':len(raw),'output_limit':output}
            rows.append(row);self.save()
            response=self.client.converse(**payload)
            usage=response.get('usage');charge=usage_charge(usage)
            row.update(state='settled' if charge<=reserved and usage['outputTokens']<=output else 'over_reservation',usage=usage,cost_usd=str(price_charge(usage,PRICES)))
            self.save()
            if row['state']!='settled':raise DeskError('C11 usage exceeded reservation; no continuation.')
            return response
