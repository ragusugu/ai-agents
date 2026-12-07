"""Lead planning, bounded concurrent specialists, A2A and independent verification."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from contextvars import copy_context
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import threading
import time
import uuid
import httpx
from context_engineering.artifacts import atomic_write,encode
from model import DeskError
from observability import traced
from .a2a_service import PricingService
from .contracts import Plan,PricingReport,PolicyReport,Combined,Summary
from .data import Artifacts,pricing_payload,policy_payload,check_pricing,check_policy


def summary_input(reports,customers,covered,requested):
    grouped={}
    for f in [f for r in reports for f in r['pricing']]:
        grouped.setdefault(customers[f['order_id']],[]).append(f)
    return {'by_customer':grouped,'policy':[f for r in reports for f in r['policy']],
            'orders_covered':covered,'orders_requested':requested,
            'limitations':list(dict.fromkeys(x for r in reports for x in r['limitations']))[:10]}


class Audit:
    def __init__(self,corpus,model,root,*,concurrency=3,progress=None,artifacts=None,event_sink=None,report_sink=None):
        if type(concurrency)is not int or not 1<=concurrency<=8:raise DeskError('Audit concurrency must be1..8.')
        self.corpus,self.model=corpus,model
        self.root=Path(root).resolve()
        self.event_sink,self.report_sink=event_sink,report_sink
        if artifacts is None or event_sink is None or report_sink is None:self.root.mkdir(parents=True,exist_ok=True)
        self.artifacts=artifacts if artifacts is not None else Artifacts(self.root/'blackboard')
        self.concurrency=concurrency;self.progress=progress
        self.events=[];self.lock=threading.Lock();self.active=0;self.max_active=0

    def event(self,role,event,**data):
        with self.lock:
            row={'sequence':len(self.events)+1,'role':role,'event':event,'elapsed_monotonic':time.monotonic(),**data}
            self.events.append(row)
            if self.event_sink is not None:self.event_sink(row)
            else:atomic_write(self.root/'timeline.json',encode(self.events))
        if self.progress:self.progress({'kind':'workflow_progress','message':f'Audit {role}: {event}'})

    def _work(self,role,ref,worker):
        batch=self.artifacts.get(ref);self.corpus.unchanged()
        read=(lambda:pricing_payload(batch)) if role=='pricing' else (lambda:policy_payload(batch))
        report,_=self.model.ask(role,{'handle':ref['handle']},worker,read=read)
        schema=PricingReport if role=='pricing' else PolicyReport
        report=schema.model_validate(report).model_dump()
        return check_pricing(report,batch) if role=='pricing' else check_policy(report,batch)

    def plan(self):
        result,_=self.model.ask('lead',{'orders':len(self.corpus.orders),'period':self.corpus.period},'lead')
        plan=Plan.model_validate(result).model_dump()['batches']
        coverage=[i for b in plan for i in range(b['start'],b['start']+b['count'])]
        if sorted(coverage)!=list(range(len(self.corpus.orders))):raise DeskError('Lead plan has gaps, duplicates or out-of-range orders.')
        return plan

    @traced('invoke_agent',{'gen_ai.operation.name':'invoke_agent','gen_ai.agent.name':'orchestrator'})
    def run(self,*,mode='multi'):
        started=time.perf_counter();self.event('orchestrator','started',mode=mode)
        result=self._baseline() if mode=='single' else self._multi()
        self.corpus.unchanged()
        result.update(mode=mode,period=self.corpus.period,model=self.model.identity,wall_s=time.perf_counter()-started,
                      max_active=self.max_active,concurrency=self.concurrency,context_compactions=getattr(self.model,'compactions',0),source_fingerprints=self.corpus.fingerprints)
        if getattr(self.model,'budget',None)is not None:result.update(self.model.budget.summary())
        else:result.update(provider_requests=0,usage={},reported_cost_usd='0',usage_incomplete=False)
        self.event('orchestrator','completed',status=result['status'],coverage=result['orders_covered'])
        if self.report_sink is not None:self.report_sink(result)
        else:atomic_write(self.root/'report.json',encode(result))
        return result

    def _baseline(self):
        reports=[];history=[];failures=[]
        for start in range(0,len(self.corpus.orders),50):
            batch=self.corpus.batch(start,50);worker='baseline-'+str(start)
            self.event(worker,'started')
            try:
                report,history=self.model.ask('baseline',pricing_payload(batch)|policy_payload(batch),worker,history=history)
                report=Combined.model_validate(report).model_dump();check_pricing(report,batch);check_policy(report,batch)
                reports.append({'start':start,'count':len(batch['orders']),'pricing':report['pricing'],'policy':report['policy'],'limitations':report['limitations']})
                self.event(worker,'completed')
            except Exception as exc:
                failures.append({'worker':worker,'error':type(exc).__name__,'message':str(exc)});self.event(worker,'failed',error=type(exc).__name__)
                break
        return self.finish(reports,failures,a2a_requests=0)

    def _multi(self):
        plan=self.plan();self.event('lead','planned',batches=plan)
        jobs=[];batch_refs={}
        for ordinal,b in enumerate(plan):
            ref=self.artifacts.put(self.corpus.batch(b['start'],b['count']));batch_refs[ref['handle']]=(ordinal,b,ref)
            jobs.extend((role,ordinal,b,ref) for role in ['pricing','policy'])
        def remote(job):
            if job['handle'] not in batch_refs:raise DeskError('A2A handle is not assigned to this audit.')
            ordinal,b,ref=batch_refs[job['handle']]
            if ref!=job:raise DeskError('A2A assigned hash mismatch.')
            return self._work('pricing',ref,'pricing-'+str(ordinal))
        reports_by_batch={};failures=[]
        with PricingService(remote) as service:
            def execute(job):
                role,ordinal,b,ref=job;worker=role+'-'+str(ordinal)
                with self.lock:self.active+=1;self.max_active=max(self.max_active,self.active)
                self.event(worker,'started',source=ref)
                try:
                    if role=='pricing':
                        try:report=service.call(ref)
                        except httpx.ConnectError:
                            self.event(worker,'retry_pre_dispatch');time.sleep(.05);report=service.call(ref)
                    else:report=self._work(role,ref,worker)
                    self.event(worker,'completed',report=self.artifacts.put(report,'report'))
                    return ordinal,role,report
                finally:
                    with self.lock:self.active-=1
            with ThreadPoolExecutor(max_workers=self.concurrency,thread_name_prefix='desk-auditor') as pool:
                futures={pool.submit(copy_context().run,execute,j):j for j in jobs}
                for future in as_completed(futures):
                    job=futures[future];role,ordinal,b,ref=job
                    try:
                        index,role,report=future.result();reports_by_batch.setdefault(index,{})[role]=report
                    except Exception as exc:
                        failures.append({'worker':role+'-'+str(ordinal),'error':type(exc).__name__,'message':str(exc)})
                        self.event(role+'-'+str(ordinal),'failed',error=type(exc).__name__)
            a2a_requests=service.requests
        reports=[]
        for ordinal,b in enumerate(plan):
            pair=reports_by_batch.get(ordinal,{})
            if set(pair)!={'pricing','policy'}:continue
            reports.append({**b,'pricing':pair['pricing']['pricing'],'policy':pair['policy']['policy'],
                            'limitations':pair['pricing']['limitations']+pair['policy']['limitations']})
        return self.finish(reports,failures,a2a_requests=a2a_requests)

    def finish(self,reports,failures,*,a2a_requests):
        findings=[f for r in reports for f in r['pricing']];policy=[f for r in reports for f in r['policy']]
        sample=sorted(findings,key=lambda f:f['line_id'])[:min(5,len(findings))]
        verify={'sampled':len(sample),'passed':False,'independent':True}
        if sample:
            line_ids={f['line_id'] for f in sample};data={'period':self.corpus.period,'lines':[r for r in self.corpus.lines if r['line_id']in line_ids]}
            ref=self.artifacts.put(data,'verification')
            try:
                verified,_=self.model.ask('verifier',{'handle':ref['handle']},'verifier',read=lambda:pricing_payload(data))
                checked=PricingReport.model_validate(verified).model_dump();check_pricing(checked,data)
                verify.update(passed={f['line_id'] for f in checked['pricing']}==line_ids,report=checked)
            except Exception as exc:failures.append({'worker':'verifier','error':type(exc).__name__,'message':str(exc)})
        else:verify.update(passed=True,limitations=['No positive findings to sample; this does not establish recall.'])
        customers={r['order_id']:r['customer'] for r in self.corpus.orders}
        grouped={}
        for f in findings:grouped.setdefault(customers[f['order_id']],[]).append(f)
        summary={'summary':'No model summary available.','limitations':['Partial or failed specialist work must be reviewed.']}
        if not failures:
            try:
                summary,_=self.model.ask('summary',summary_input(reports,customers,sum(r['count'] for r in reports),len(self.corpus.orders)),'summary')
                summary=Summary.model_validate(summary).model_dump()
            except Exception as exc:failures.append({'worker':'summary','error':type(exc).__name__,'message':str(exc)})
        covered=sum(r['count'] for r in reports)
        return {'status':'complete' if not failures and verify['passed'] and covered==len(self.corpus.orders) else 'partial',
                'orders_requested':len(self.corpus.orders),'orders_covered':covered,'pricing':findings,'policy':policy,
                'by_customer':grouped,'summary':summary,'verification':verify,'failures':failures,'batches':reports,'a2a_requests':a2a_requests}
