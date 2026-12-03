"""Recover only failed baseline summary, then run unexecuted multi/lead variant."""
from datetime import datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import sys
import time
import uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from multi_agent.data import Corpus
from multi_agent.models import Kimi,PROMPTS
from multi_agent.budget import Budget
from multi_agent.engine import Audit,summary_input
from multi_agent.contracts import Summary
from context_engineering.artifacts import atomic_write,encode


def main():
    original=Path(__file__).parent/'evidence/kimi-/20261203T071221Z/single'
    baseline=json.loads((original/'report.json').read_text());timeline=json.loads((original/'timeline.json').read_text())
    assert baseline['orders_covered']==500 and baseline['verification']['passed'] and [f['worker'] for f in baseline['failures']]==['summary']
    corpus=Corpus(period='seed');assert corpus.fingerprints==baseline['source_fingerprints']
    folder=Path(__file__).parent/'evidence'/('recovery-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir(parents=True,exist_ok=False)
    budget=Budget(ROOT/'.desk/provider-spend.sqlite3',uuid.uuid4().hex,baseline_usd='0.29169316')
    model=Kimi(budget,prefix='recovered-single/')
    started=time.perf_counter()
    try:
        summary,_=model.ask('summary',summary_input(baseline['batches'],{r['order_id']:r['customer'] for r in corpus.orders},500,500),'summary')
        recovered={**baseline,'summary':Summary.model_validate(summary).model_dump(),'status':'complete','failures':[],
            'recovered_from':str(original/'report.json'),'recovery_summary_wall_s':time.perf_counter()-started,'original_status':'partial'}
        atomic_write(folder/'recovered-single.json',encode(recovered))
        print('Recovered only summary; original500-order outputs/verifier retained.',flush=True)
        before=budget.summary();multi_model=Kimi(budget,prefix='multi/')
        multi=Audit(corpus,multi_model,folder/'multi',concurrency=3,progress=lambda e:print(e['message'],flush=True)).run()
        after=budget.summary();multi['provider_requests']=after['provider_requests']-before['provider_requests'];multi['usage']={k:v-before['usage'].get(k,0) for k,v in after['usage'].items()};multi['reported_cost_usd']=str(Decimal(after['reported_cost_usd'])-Decimal(before['reported_cost_usd']));multi['requests']=after['requests'][before['provider_requests']:]
        atomic_write(folder/'multi/report.json',encode(multi))
        if multi['status']!='complete':raise RuntimeError('Multi audit partial; preserve failure.')
        expected={(r['order_id'],r['line_id']) for r in json.loads((ROOT/'data/pricing_mismatches.json').read_text())}
        def score(r):
            actual={(f['order_id'],f['line_id']) for f in r['pricing']}
            return {'found':len(actual&expected),'planted':len(expected),'missed':sorted(expected-actual),'false_positives':sorted(actual-expected)}
        first=min(e['elapsed_monotonic'] for e in timeline if e['role'].startswith('baseline-')and e['event']=='started')
        last=max(e['elapsed_monotonic'] for e in timeline if e['role'].startswith('baseline-')and e['event']=='completed')
        single_audit_wall=last-first
        current=json.loads((folder/'multi/timeline.json').read_text())
        mf=min(e['elapsed_monotonic'] for e in current if (e['role'].startswith('pricing-')or e['role'].startswith('policy-'))and e['event']=='started')
        ml=max(e['elapsed_monotonic'] for e in current if (e['role'].startswith('pricing-')or e['role'].startswith('policy-'))and e['event']=='completed')
        single_failed_summary=[r for r in baseline['requests']if r['worker']=='single/summary']
        accepted_usage={k:baseline['usage'].get(k,0)-sum(r['metadata'].get('usage',{}).get(k,0) for r in single_failed_summary)+before['usage'].get(k,0) for k in baseline['usage']}
        comparison={'single':score(recovered),'multi':score(multi),'single_audit_phase_wall_s':single_audit_wall,'multi_audit_phase_wall_s':ml-mf,
            'audit_phase_speedup':single_audit_wall/(ml-mf),'multi_complete_wall_s':multi['wall_s'],
            'multi_complete_faster_than_single_audit_alone':multi['wall_s']<single_audit_wall,
            'single_recovered_wall_note':'Original97.518s included a failed summary. Completed baseline was recovered with one new summary only; no fresh continuous complete-lifecycle baseline is claimed.',
            'accepted_work_token_multiple':sum(multi['usage'].values())/sum(accepted_usage.values()),'single_accepted_usage':accepted_usage,'multi_usage':multi['usage'],
            'costs_include_failures_separately':{'original_single_usd':baseline['reported_cost_usd'],'summary_recovery_usd':before['reported_cost_usd'],'multi_usd':multi['reported_cost_usd']}}
        prompts=dict(PROMPTS);prompts['lead']=prompts['lead'].replace('Prefer batches of50 orders.','Prefer batches of25 orders.')
        variant=Audit(corpus,Kimi(budget,prompts=prompts,prefix='variant/'),folder/'variant').plan()
        comparison['break_it']={'changed_line':'Prefer batches of25 orders.','original_batch_count':len(multi['batches']),'changed_plan':variant,'quality_effect':'unknown; only lead planning was rerun, no full changed audit.','usage':budget.summary()}
        atomic_write(folder/'comparison.json',encode(comparison));print(json.dumps(comparison),flush=True)
    except BaseException as exc:
        atomic_write(folder/'failure.json',encode({'error':type(exc).__name__,'message':str(exc),'usage':budget.summary()}));raise
    print('Evidence: '+str(folder),flush=True)


if __name__=='__main__':main()
