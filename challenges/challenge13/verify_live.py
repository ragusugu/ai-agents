"""Fresh C13 case: bounded capability check, real prompt regression,150trials, judge20."""
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from multi_agent.budget import Budget
from model import make_client
from evaluation.runner import run,format_card
from evaluation.client import Counted
from evaluation.judges import judge
from trace_backend import TraceBackend
from observability import Session,span
from context_engineering.artifacts import atomic_write,encode


def finish(folder,budget,sdk):
    bad=json.loads((folder/'bad-prompt/scorecard.json').read_text())
    failures=[r for r in json.loads((folder/'bad-prompt/trials.json').read_text())if not r['passed']]
    if bad['gate_passed']:raise RuntimeError('Bad prompt was not caught by gate.')
    extra=0
    while len(failures)<20 and extra<20:
        count=min(5,20-len(failures))
        diagnostic=folder/('extra-bad-'+str(extra))
        run(diagnostic,trials=1,limit=count,broken=True,with_judge=False,budget=budget,sdk=sdk)
        failures.extend(r for r in json.loads((diagnostic/'trials.json').read_text())if not r['passed'])
        extra+=count
    if len(failures)<20:raise RuntimeError('Fewer than20actual failed traces; no fabricated samples.')
    analysis=[]
    for row in failures[:20]:
        backend=TraceBackend(Path(row['trace_file']).parents[1])
        spans=backend.rows(row['trace_id']);errors=[{'span':s['name'],'attributes':s['attributes']}for s in spans if s['status']==2]
        analysis.append({'case':row['case'],'trace':row['trace_file'],'failure_mode':row['failure_mode'],'failed_steps':errors})
    atomic_write(folder/'failure-analysis.json',encode({'read_traces':analysis,'counts':dict(Counter(r['failure_mode']for r in analysis)),
        'original_bad_pass_rate':bad['pass_rate'],'extra_bad_observations':extra,
        'fix':'Roll back the deliberately empty-result prompt to source/schema/tool-specific v1. Only the required3trial fixed-version baseline follows.'}))
    print('20actual failed traces inspected/tagged; restore v1 for150trial baseline',flush=True)
    baseline=run(folder/'baseline',trials=3,budget=budget,sdk=sdk,progress=lambda e:print(e['message'],flush=True))
    print(format_card(baseline),flush=True)
    calibration=json.loads((Path(__file__).parent/'calibration.json').read_text());judgments=[]
    with Session(folder/'calibration-traces'):
        for sample in calibration['samples']:
            with span('desk.eval.calibration',{'desk.case.id':sample['id']}):
                value=judge(Counted(sdk,budget,'calibration/'+sample['id']),facts=sample['facts'],candidate=sample['candidate'])
            judgments.append({'id':sample['id'],**value})
    review=calibration['review'];agreement=None
    if review.get('status')=='approved':agreement=sum(j['passed']==s['human_pass']for j,s in zip(judgments,calibration['samples']))/20
    report={'baseline':baseline,'bad_prompt':bad,'judge_samples':judgments,'human_review':review,'judge_human_agreement':agreement,'total_case_usage':budget.summary()}
    atomic_write(folder/'report.json',encode(report))
    print(json.dumps({'baseline_pass_rate':baseline['pass_rate'],'gate':baseline['gate_passed'],'human_review':review['status'],'agreement':agreement,
        'requests':budget.summary()['provider_requests'],'usd':budget.summary()['reported_cost_usd']}),flush=True)
    print('Evidence: '+str(folder),flush=True)


def main():
    folder=Path(__file__).parent/'evidence'/('kimi-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir(parents=True,exist_ok=False)
    budget=Budget(ROOT/'.desk/provider-spend.sqlite3',uuid.uuid4().hex,max_requests=1200,max_usd='15',max_tokens=3000000,seconds=3600,baseline_usd='0.29169316',max_worker_requests=16,max_worker_tokens=120000)
    sdk=make_client(single_attempt=True,purpose='chat',request_timeout=60)
    try:
        spike=run(folder/'capability',trials=1,limit=1,budget=budget,sdk=sdk)
        if not spike['gate_passed']:raise RuntimeError('Native-schema/judge capability failed; no bulk spend.')
        run(folder/'bad-prompt',trials=1,limit=25,broken=True,with_judge=False,budget=budget,sdk=sdk)
        finish(folder,budget,sdk)
    except BaseException as exc:
        atomic_write(folder/'failure.json',encode({'error':type(exc).__name__,'message':str(exc),'usage':budget.summary()}));raise


if __name__=='__main__':main()
