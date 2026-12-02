"""Only two newly authorized isolated Kimi approval-mechanics correction cases."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from support import ROOT
from agent_loop.limits import price_charge,usage_charge
from context_engineering.artifacts import atomic_write,encode
from live_budget import Ledger,PRICES,binding
from model import DeskError,make_client
from verify_live import FOLDER as ORIGINAL,trial,validate_route,old_hashes

FOLDER=Path(__file__).parent/'evidence/kimi-correction-20261201'
REPAIRS={'repair-05':6,'repair-10':6}


def preserved_hashes():
    paths=list(ORIGINAL.rglob('*.json'))+list(ORIGINAL.rglob('*.jsonl'))
    paths+=list((ROOT/'challenges/challenge9/evidence').rglob('ledger.json'))
    return {**old_hashes(),**{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}


class RepairLedger(Ledger):
    cases=REPAIRS
    maximum_requests=12
    token_checkpoint=60000
    usd_checkpoint=Decimal('0.30')
    seconds=600

    def __init__(self,folder,*,baseline_path=ORIGINAL/'ledger.json',**kwargs):
        self.baseline_path=Path(baseline_path)
        raw=self.baseline_path.read_bytes();self.baseline_hash=hashlib.sha256(raw).hexdigest()
        rows=json.loads(raw)['requests']
        if len(rows)!=46 or any(r['state']!='settled' for r in rows):
            raise DeskError('Repair requires the exact46 settled original C10 requests; no reset or extension.')
        self.prior_cost=sum((price_charge(r['usage'],PRICES) for r in rows),Decimal(0))
        if self.prior_cost!=Decimal('0.15374898'):raise DeskError('Original priced usage differs; inspect before spend.')
        super().__init__(folder,**kwargs)

    def binding(self):
        return {**binding(),'scope':'Two authorized fresh approval-mechanics corrections; not original-case retries',
            'cases':REPAIRS,'cap':12,'reported_tokens':60000,'reported_usd':'0.30','overall_seconds':600,
            'prior_requests':46,'cumulative_request_ceiling':58,'prior_priced_usd':str(self.prior_cost),
            'aggregate_usd_checkpoint':'1.80','preserved_ledger_sha256':self.baseline_hash,
            'authorization':'Human explicitly authorized only two correction cases, max6 calls each; no install/publication.'}

    def reserve(self,case,payload):
        if hashlib.sha256(self.baseline_path.read_bytes()).hexdigest()!=self.baseline_hash:
            raise DeskError('Original C10 ledger changed; no correction request.')
        rows=self.read()['requests']
        if 46+len(rows)>=58 or self.prior_cost+sum((price_charge(r.get('usage',{}),PRICES) for r in rows),Decimal(0))>=Decimal('1.80'):
            raise DeskError('Aggregate original C10 request/cost ceiling exhausted.')
        return super().reserve(case,payload)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');args=parser.parse_args()
    validate_route()
    if not args.execute:
        print(json.dumps({'plan_only':True,'cases':REPAIRS,'maximum_new_requests':12,'maximum_cumulative_requests':58,
            'new_reported_cost_checkpoint_usd':'0.30','aggregate_original_checkpoint_usd':'1.80',
            'output_per_request':512,'serialized_input_per_request':32000,'new_reported_tokens':60000,
            'active_trial_seconds':180,'sdk_stream_seconds':60,'new_overall_seconds':600,
            'old_ledger_time_not_extended':True},indent=2));return 0
    ledger=RepairLedger(FOLDER)
    with ledger.exclusive():
        if ledger.read()['requests'] or any((FOLDER/case).exists() for case in REPAIRS):
            raise DeskError('Correction already started; no retries/replay/reset.')
        baseline=preserved_hashes();atomic_write(FOLDER/'preserved-original-hashes.json',encode(baseline))
        results=[];failure=None;client=None
        try:
            client=make_client(single_attempt=True,purpose='task',request_timeout=60)
            for case in REPAIRS:
                observed=trial(case,ledger,client);results.append(observed)
                atomic_write(FOLDER/'report.json',encode({'cases':results,'complete':False}))
                print(json.dumps({'case':case,'requests':observed['requests'],'checks':observed['checks'],
                    'reported_cost_usd':observed['reported_cost_usd']}),flush=True)
                if not all(observed['checks'].values()):break
        except Exception as exc:failure=type(exc).__name__
        finally:
            if client is not None:client.close()
        rows=ledger.read()['requests'];ids=[r.get('request_id') for r in rows]
        cost=sum((price_charge(r.get('usage',{}),PRICES) for r in rows),Decimal(0))
        checks={'two_fresh_cases_passed':len(results)==2 and all(all(c['checks'].values()) for c in results),
            'all_original_c10_c9_evidence_unchanged':preserved_hashes()==baseline,
            'within12_new58_cumulative_requests':len(rows)<=12 and 46+len(rows)<=58,
            'new_and_aggregate_cost_checkpoints':cost<=Decimal('0.30') and ledger.prior_cost+cost<=Decimal('1.80'),
            'all_usage_settled_unique_ids':all(r['state']=='settled' for r in rows) and all(ids) and len(set(ids))==len(ids),
            'input_output_observed_time_guards':all(r['wire_bytes']<=32000 and r.get('usage',{}).get('outputTokens',513)<=512
                and r.get('elapsed_s',61)<60 for r in rows),'runner_exception_absent':failure is None}
        result={'cases':results,'checks':checks,'complete':all(checks.values()),'new_requests':len(rows),
            'cumulative_c10_requests':46+len(rows),'new_reported_tokens':sum(usage_charge(r['usage']) for r in rows if 'usage' in r),
            'new_reported_priced_cost_usd':str(cost),'cumulative_c10_priced_cost_usd':str(ledger.prior_cost+cost),
            'runner_error_type':failure,'original_observations':'unchanged8 successes/2 failures; fresh corrections are separate',
            'sandbox_gate':'still pending; no installation or skill-execution claim','publication_held':True}
        atomic_write(FOLDER/'report.json',encode(result));print(json.dumps({k:v for k,v in result.items() if k!='cases'},indent=2),flush=True)
        return 0 if result['complete'] else 1


if __name__=='__main__':raise SystemExit(main())
