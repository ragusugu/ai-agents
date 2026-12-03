"""Fresh finite C12 actual Kimi comparison; prior cases never rerun."""
import argparse
from datetime import datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import sys
import uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from multi_agent.data import Corpus,pricing_payload,policy_payload
from multi_agent.contracts import Combined
from multi_agent.budget import Budget
from multi_agent.models import Kimi,Scripted,PROMPTS
from multi_agent.engine import Audit
from context_engineering.artifacts import atomic_write,encode


def score(report,expected):
    found={(r['order_id'],r['line_id']) for r in report['pricing']}
    return {'planted':len(expected),'found':len(expected&found),'missed':sorted(expected-found),'false_positives':sorted(found-expected)}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');parser.add_argument('--offline',action='store_true');args=parser.parse_args()
    corpus=Corpus(period='seed')
    sizes=[]
    for start in range(0,len(corpus.orders),50):
        data=pricing_payload(corpus.batch(start,50))|policy_payload(corpus.batch(start,50))
        payload={'modelId':'us.moonshotai.kimi-k3.1','system':[{'text':PROMPTS['baseline']}],'messages':[{'role':'user','content':[{'text':json.dumps({'schema':Combined.model_json_schema(),'data':data},ensure_ascii=False,separators=(',',':'))}]}],'inferenceConfig':{'maxTokens':2048}}
        sizes.append(len(encode(payload)))
    assert max(sizes)<64000,sizes
    print(json.dumps({'orders':len(corpus.orders),'date_range':[corpus.orders[0]['order_date'],corpus.orders[-1]['order_date']],'largest_first_batch_request':max(sizes),'max_requests':90,'reported_usd_checkpoint':'8','tokens':800000,'timeout_s':1800,'worker_requests':3,'model':'Kimi only'}),flush=True)
    if not args.execute and not args.offline:return
    folder=Path(__file__).parent/'evidence'/('offline-'if args.offline else'kimi-')/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True,exist_ok=False)
    budget=Budget(ROOT/'.desk/provider-spend.sqlite3',uuid.uuid4().hex,baseline_usd='0.29169316') if args.execute else None
    reports={}
    try:
        for mode in ['single','multi']:
            model=Scripted() if args.offline else Kimi(budget,prefix=mode+"/")
            print('Starting '+mode,flush=True)
            before=budget.summary() if budget else {'provider_requests':0,'usage':{},'reported_cost_usd':'0'}
            r=Audit(corpus,model,folder/mode,concurrency=3,progress=lambda e:print(e['message'],flush=True)).run(mode=mode)
            if budget:
                total=budget.summary();r['provider_requests']=total['provider_requests']-before['provider_requests'];r['usage']={k:v-before['usage'].get(k,0) for k,v in total['usage'].items()};r['reported_cost_usd']=str(Decimal(total['reported_cost_usd'])-Decimal(before['reported_cost_usd']));r['requests']=total['requests'][before['provider_requests']:]
                atomic_write(folder/mode/'report.json',encode(r))
            reports[mode]=r
            print(json.dumps({k:r[k] for k in ['mode','status','orders_covered','wall_s','provider_requests','reported_cost_usd','a2a_requests']}),flush=True)
            if r['status']!='complete':raise RuntimeError(mode+' audit incomplete; preserve failure, no automatic rerun.')
        # Planted labels are loaded ONLY AFTER agent execution, never into prompts.
        planted=json.loads((ROOT/'data/pricing_mismatches.json').read_text());expected={(r['order_id'],r['line_id']) for r in planted}
        comparison={'model_decisions':'scripted' if args.offline else 'actual Kimi','single':score(reports['single'],expected),'multi':score(reports['multi'],expected),
            'wall_s':{k:v['wall_s'] for k,v in reports.items()},'speedup':reports['single']['wall_s']/reports['multi']['wall_s'],
            'token_multiple':sum(reports['multi']['usage'].values())/sum(reports['single']['usage'].values()) if reports['single']['usage'] else None,
            'reported_cost_usd':{k:v['reported_cost_usd'] for k,v in reports.items()},
            'fairness':'Identical500historical seed orders and same exact source fields/policies/output limits. Single sequential combined auditor vs lead+fresh scoped specialist contexts over A2A with concurrency3. Includes A2A/verification/summary overhead; not a production load benchmark.'}
        if args.execute:
            prompts=dict(PROMPTS);prompts['lead']=prompts['lead'].replace('Prefer batches of50 orders.','Prefer batches of25 orders.')
            changed=Kimi(budget,prompts=prompts,prefix="variant/")
            variant=Audit(corpus,changed,folder/'prompt-variant').plan()
            comparison['break_it']={'one_line_change':'Prefer batches of25 orders.','original_batches':len(reports['multi']['batches']),'changed_plan':variant,
                'observation':'Only lead-plan perturbation was executed; no full changed audit, so quality/wall-time effect is unknown. The changed fanout is attributable to the lead step.','actual_usage':budget.summary()}
        atomic_write(folder/'comparison.json',encode(comparison));print(json.dumps(comparison),flush=True)
    except BaseException as exc:
        atomic_write(folder/'failure.json',encode({'error':type(exc).__name__,'message':str(exc),'usage':budget.summary()if budget else{}}))
        raise
    print('Evidence: '+str(folder),flush=True)


if __name__=='__main__':main()
