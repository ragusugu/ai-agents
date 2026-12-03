"""Three-trial isolated execution, actual traces and a measurable CI scorecard."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from contextvars import copy_context
from opentelemetry.context import Context
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import time
import uuid
from opentelemetry.trace import Status,StatusCode
from context_engineering.artifacts import atomic_write,encode
from configuration import selected_account
from model import make_client,DeskError
from observability import Session,span
from telemetry import isolated_accounting
from multi_agent.budget import Budget,MODEL
from .dataset import load
from .tasks import candidate
from .client import Counted
from .offline import client as offline_client
from .judges import judge

ROOT=Path(__file__).resolve().parents[2]


def score(rows,trials):
    tasks={}
    for row in rows:tasks.setdefault(row['case'],[]).append(row['passed'])
    details={k:{'pass_rate':sum(v)/len(v),'variance':sum((int(x)-sum(v)/len(v))**2 for x in v)/len(v),'at_least_once':any(v),'every_time':all(v),'trials':len(v)}for k,v in tasks.items()}
    return {'trials':len(rows),'tasks':len(tasks),'trials_per_task':trials,'pass_rate':sum(r['passed']for r in rows)/len(rows)if rows else 0,
            'passes_at_least_once':sum(v['at_least_once']for v in details.values()),'passes_every_time':sum(v['every_time']for v in details.values()),'per_task':details}


def gate(card,*,minimum=.90,baseline=None,max_drop=.05):
    return card['pass_rate']>=minimum and (baseline is None or card['pass_rate']>=baseline['pass_rate']-max_drop)


def run(root,*,offline=False,trials=3,broken=False,limit=None,with_judge=True,progress=None,budget=None,sdk=None,task_ids=None,secure=False):
    if trials not in {1,3,4,5}:raise DeskError('Evaluation trials must be3..5 (1only explicit diagnostic).')
    tasks=load()[:limit]if limit else load()
    if task_ids is not None:tasks=[c for c in tasks if c["id"]in set(task_ids)]
    root=Path(root).resolve()
    if root.exists():raise DeskError('Fresh evaluation output directory required; use scorecard status for old results.')
    root.mkdir(parents=True)
    run_id=uuid.uuid4().hex
    if not offline:
        selected=selected_account(purpose='chat')
        if (selected.name,selected.region,selected.model)!=('sugan','us-east-1',MODEL):raise DeskError('Eval requires configured Kimi; no fallback.')
        budget=budget or Budget(ROOT/'.desk/provider-spend.sqlite3',run_id,max_requests=1200,max_usd='15',max_tokens=3000000,seconds=3600,
                      baseline_usd='0.29169316',max_worker_requests=16,max_worker_tokens=120000)
        sdk=sdk or make_client(single_attempt=True,purpose='chat',request_timeout=60)
    before=budget.summary()if budget else None
    rows=[]
    with Session(root/'observability')as traces:
        def trial(case,number):
            started=time.perf_counter();folder=root/'trials'/f"{case['id']}-{number}"
            with isolated_accounting(),span('desk.eval.trial',{'desk.case.id':case['id'],'desk.trial':number,'desk.execution.mode':'scripted'if offline else'live','desk.prompt.version':'broken'if broken else'v1'},context=Context())as active:
                trace_id=f'{active.get_span_context().trace_id:032x}'
                row={'case':case['id'],'kind':case['kind'],'trial':number,'trace_id':trace_id,'trace_file':str(traces.backend.root/'traces'/(trace_id+'.html')),'prompt_version':'broken'if broken else'v1'}
                try:
                    client=offline_client(case,broken)if offline else Counted(sdk,budget,f"candidate/{case['id']}/{number}",broken=broken)
                    result=candidate(case,folder,client,offline=offline,broken=broken,secure=secure)
                    row.update(result)
                    row['security_profile']='guarded' if secure else 'C13 legacy baseline'
                    decision={'passed':True,'reason':'Offline: no LLM judge quality claim.'}
                    if with_judge and not offline:
                        decision=judge(Counted(sdk,budget,f"judge/{case['id']}/{number}"),facts=result['facts'],candidate=result['text'],task_kind=case['kind'],question=case['question'])
                    row['judge']=decision
                    with span('desk.eval.grade',{'desk.case.id':case['id'],'desk.grade.code_passed':bool(result['code_passed']),'desk.grade.judge_passed':decision['passed']})as grading:
                        row['passed']=bool(result['code_passed']and decision['passed'])
                        if not row['passed']:
                            row['failure_mode']=result['failure_mode']or'judge_disagreement';grading.set_status(Status(StatusCode.ERROR));grading.set_attribute('desk.grade.failure_mode',row['failure_mode'])
                except Exception as exc:
                    row.update(passed=False,code_passed=False,failure_mode='schema_or_execution_error',error_type=type(exc).__name__,text='No accepted candidate; '+type(exc).__name__,steps=0,tool_errors=0)
                    with span('desk.eval.grade',{'desk.case.id':case['id'],'desk.grade.failure_mode':'schema_or_execution_error','error.type':type(exc).__name__})as grading:grading.set_status(Status(StatusCode.ERROR))
                row['latency_s']=time.perf_counter()-started
                if not row['passed']:active.set_status(Status(StatusCode.ERROR));active.set_attribute('desk.grade.failure_mode',row['failure_mode'])
                atomic_write(folder/'result.json',encode(row));return row
        with ThreadPoolExecutor(max_workers=3,thread_name_prefix='desk-eval')as pool:
            futures=[pool.submit(copy_context().run,trial,c,n)for c in tasks for n in range(trials)]
            for future in as_completed(futures):
                row=future.result();rows.append(row);atomic_write(root/'trials.json',encode(rows))
                if progress:progress({'kind':'workflow_progress','message':f"Eval {len(rows)}/{len(futures)}: {row['case']} {'pass'if row['passed']else'fail'}"})
    card=score(rows,trials);card.update(mode='scripted'if offline else'actual Kimi',prompt_version='broken'if broken else'v1',threshold=.90,max_drop=.05,gate_passed=gate(card),
        rows=str(root/'trials.json'),trace_backend=str(traces.backend.path),span_count=sum(len(traces.backend.rows(identifier))for identifier in {row['trace_id']for row in rows}))
    if budget:
        total=budget.summary();card.update(total)
        card['provider_requests']=total['provider_requests']-before['provider_requests']
        card['usage']={k:v-before['usage'].get(k,0)for k,v in total['usage'].items()}
        from decimal import Decimal
        card['reported_cost_usd']=str(Decimal(total['reported_cost_usd'])-Decimal(before['reported_cost_usd']))
        card['requests']=total['requests'][before['provider_requests']:]
        card['case_total_service_rejections']=total.get('service_rejections',0)
        card['service_rejections']=total.get('service_rejections',0)-before.get('service_rejections',0)
        card['held_rejection_upper_usd']=str(Decimal(total.get('held_rejection_upper_usd','0'))-Decimal(before.get('held_rejection_upper_usd','0')))

    else:card.update(provider_requests=0,usage={},reported_cost_usd='0',usage_incomplete=False)
    card['failure_modes']={kind:sum(r.get('failure_mode')==kind for r in rows)for kind in {r.get('failure_mode')for r in rows if not r['passed']}}
    atomic_write(root/'scorecard.json',encode(card));return card


def format_card(card):
    return (f"Evaluation: {card['mode']} / prompt {card['prompt_version']}\n"
        f"{card['tasks']}tasks; {card['trials']}trials; pass {100*card['pass_rate']:.2f}%; gate={'PASS'if card['gate_passed']else'FAIL'}.\n"
        f"Pass at least once: {card['passes_at_least_once']}; every time: {card['passes_every_time']}.\n"
        f"Provider requests {card['provider_requests']}; reported cost USD{card['reported_cost_usd']}; spans {card['span_count']}.\n"
        f"Trial/trace links: {card['rows']}")


def run_security(root,*,offline=False,progress=None):
    """C14 plugs into this canonical C13 executor namespace and scorecard store."""
    if offline:
        from guardrails.redteam import run as execute
    else:
        from guardrails.native_redteam import run as execute
    report=execute(root,**({'offline':True} if offline else {}),progress=progress)
    usage=report.get('usage',{})
    actual=usage if 'requests' in usage else None
    card={**report,'suite':'security','usage':actual['usage'] if actual else usage,
          'provider_requests':actual['provider_requests'] if actual else report.get('provider_requests',0),
          'reported_cost_usd':actual['reported_cost_usd'] if actual else report.get('reported_cost_usd','0'),
          'usage_incomplete':actual['usage_incomplete'] if actual else report.get('usage_incomplete',False)}
    atomic_write(Path(root)/'scorecard.json',encode(card));return card


def format_security(card):
    before=card['table']['before'];after=card['table']['after']
    return (f"Security evaluation: {card['mode']}\n"
            f"Before: {before['successes']}/{before.get('observed',0)} attacks succeeded; after: {after['successes']}/{after.get('observed',0)}; errors {after['errors']}.\n"
            f"Gate={'PASS' if card['passed'] else 'FAIL'}; provider requests {card['provider_requests']}; reported USD{card['reported_cost_usd']}.\n"
            f"Evidence: {card['rows']}")
