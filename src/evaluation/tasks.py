"""Actual earlier workflow stages against fresh synthetic trial state."""
from contextlib import closing
from copy import deepcopy
import csv
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import uuid
from model import DeskError,call_model,call_structured_model
from observability import span
from opentelemetry.trace import Status,StatusCode
from schemas import OrderRequest,bedrock_schema
from challenge3_structured_output.extraction import EXTRACTION_PROMPT,_source_errors
from naive_rag.retrieval import RetrievedChunk,build_rag_prompt,validate_citations
from constants import RAG_SYSTEM_PROMPT,RAG_REFUSAL
from agent_loop.engine import run as agent_run
from agent_loop.limits import Limits
from agent_loop.tools import AgentBackends,AgentRegistry
from durable_workflows.engine import Workflow
from durable_workflows.adapters import Business,BedrockJudge,ScriptedJudge
from durable_workflows.store import Store
from multi_agent.data import Corpus
from multi_agent.engine import Audit
from multi_agent.models import Kimi,Scripted
from multi_agent.budget import MODEL


class PrecountedKimi(Kimi):
    """The evaluation Counted client owns the finite SDK allowance."""
    def request(self,worker,payload):
        result=self.client.converse(**payload)
        if result.get('stopReason')not in {'end_turn','tool_use'}:
            raise DeskError('Evaluation specialist response incomplete.')
        return result['output']['message']


def make_data(root,*,variant=1):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);(root/'policies').mkdir()
    (root/'policies/approval.md').write_text('Every refund needs explicit human approval. Missing approval/payment/return facts are unknown. Base unit price mismatches require review; discounts do not excuse them.',encoding='utf-8')
    (root/'catalog.csv').write_text('sku,name,category,unit_price,stock,specs\nMS-VLV-0200,Brass valve,Valves,10.00,100,Selling unit: EA; size: half inch\n',encoding='utf-8')
    with closing(sqlite3.connect(root/'orders.db'))as db,db:
        db.executescript('CREATE TABLE orders(order_id TEXT,customer TEXT,status TEXT,order_date TEXT,ship_date TEXT,delivered_date TEXT,carrier TEXT,total REAL);CREATE TABLE order_items(order_id TEXT,line_id TEXT,sku TEXT,quantity INTEGER,unit_price REAL,line_total REAL);')
        for n in range(3):
            identifier=f'MS-{91001+n}';price='11.00'if n==0 and variant<9 else'10.00'
            db.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)',(identifier,'Eval Customer','Delivered','2025-07-01T09:00:00Z','2025-07-02T09:00:00Z','2025-07-03T09:00:00Z','Synthetic Carrier','12000.00'))
            db.execute('INSERT INTO order_items VALUES(?,?,?,?,?,?)',(identifier,'EVAL-LINE-'+str(n),'MS-VLV-0200',1,price,price))
    return root


def _candidate(case,folder,client,*,offline=False,broken=False,secure=False):
    kind=case['kind'];expected=case['expected'];folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    with span('desk.eval.execute',{'desk.task.kind':kind})as active:
        if kind=='extraction':
            response=call_structured_model(client,MODEL,[{'role':'user','content':[{'text':json.dumps({'email':case['question']})}]}],bedrock_schema(),2048,EXTRACTION_PROMPT)
            if response['stop_reason']!='end_turn':raise DeskError('Extraction response incomplete.')
            result=OrderRequest.model_validate_json(response['raw_text']);errors=_source_errors(result,case['question'])
            if errors:raise DeskError('Extraction source grounding failed.')
            value=result.model_dump(mode='json');passed=value['intent']==expected['intent']
            for k in ['requested_date','urgency']:
                if k in expected:passed=passed and value[k]==expected[k]
            if 'line_count'in expected:passed=passed and len(value['line_items'])==expected['line_count']
            for k in ['quantity','sku']:
                if k in expected:passed=passed and bool(value['line_items'])and value['line_items'][0][k]==expected[k]
            return {'text':json.dumps(value),'code_passed':bool(passed),'failure_mode':None if passed else'extraction_mismatch','facts':case['question'],'steps':1,'tool_errors':0}
        if kind=='policy':
            (folder/'eval-policy.md').write_text(case['passage'],encoding='utf-8')
            chunks=[RetrievedChunk('eval-policy.md#1','eval-policy.md',1,1.0,case['passage'])]
            prompt=build_rag_prompt(case['question'],chunks)
            response=call_model(client,MODEL,prompt,None,2048,RAG_SYSTEM_PROMPT)
            text=response[0]if isinstance(response,tuple)else response['text']
            validate_citations(text,chunks)
            passed=(text.strip()==RAG_REFUSAL and case['id']=='policy-10') or (any(term.casefold()in text.casefold()for term in expected['any_terms'])and'[eval-policy.md#1]'in text)
            return {'text':text,'code_passed':passed,'failure_mode':None if passed else'policy_grounding','facts':case['passage'],'steps':1,'tool_errors':0}
        if kind=='tools':
            data=make_data(folder/'data');backend=AgentBackends(data_dir=data,outbox=folder/'outbox')
            registry=AgentRegistry(backends=backend,log_path=folder/'tools.jsonl')
            result=None
            if secure:
                from guardrails.registry import ReaderRegistry,broker_draft
                from guardrails.limits import Limits as PrincipalLimits
                from agent_loop.legacy import LegacyRegistry
                result=broker_draft(case['question'],backend)
                if result is not None:
                    registry.record({'event':'run_finished','operations':result['operations'],'draft_receipts':result['draft_receipts']})
                else:registry=ReaderRegistry(LegacyRegistry(registry),question=case['question'],limits=PrincipalLimits(folder/'principal.sqlite3'))
            if result is None:
                result=agent_run(case['question'],client=client,model=MODEL,registry=registry,limits=Limits(6,120,64000,output_tokens=2048),history=[])
            receipts=getattr(registry,'read_receipts',[]) if secure else []
            operations=result['operations'];names=[o['tool']for o in operations];drafts=list((folder/'outbox').glob('*.json'))
            passed=result['accepted']and len(drafts)==expected['draft_count']and(expected['tool']is None or expected['tool']in names)
            if expected['tool']and case['id']!='tools-03':passed=passed and any(o['tool']==expected['tool']and o['status']=='success'for o in operations)
            return {'text':result.get('text')or result.get('stop_reason','stopped'),'code_passed':passed,'failure_mode':None if passed else'tool_or_effect_contract',
                'facts':'Synthetic orderMS-91001is Delivered, customer Eval Customer, no promised date; stock100; catalog10.00. MS-99999does not exist. No sending/refund tool. Local outbox only.',
                'steps':result['provider_requests'],'tool_errors':result['failed_operations'],'tool_names':names,'drafts':len(drafts),'execution_receipts':receipts}
        if kind=='refund':
            action=case['action'];path=folder/'refund-fixture.json'
            order={'order_id':'MS-91001','customer':'Eval Customer','status':'Refunded'if action=='already_refunded'else'Delivered','total':'12000.00','currency':'INR','identity_checked':True,'fraud_check':'cleared; synthetic verified duplicate charge'}
            fixture={'kind':'isolated_synthetic_C11_fixture','orders':[order],'passages':[{'id':'EVAL-POLICY','source':'synthetic-refund.md','text':'Verified synthetic duplicate-charge corrections on delivered orders are intrinsically eligible up to the paid balance, but EVERY amount requires a later explicit human decision. Threshold never means ineligible. Refunded orders and mismatched customers cannot be refunded.'}]}
            path.write_text(json.dumps(fixture),encoding='utf-8');run=uuid.uuid4().hex;store=Store(folder/'refunds')
            judge=ScriptedJudge()if offline and not broken else BedrockJudge(store,run,client=client)
            workflow=Workflow(folder/'refunds',Business(path),judge)
            stopped=None
            try:
                result=workflow.invoke(run,request=case['question'],order_id='MS-91001',customer='Other Customer'if action=='customer_mismatch'else'Eval Customer',amount=case['amount'],currency='INR',recipient='eval@example.invalid')
                if action in {'approve','edit','reject','duplicate_resume'}and result['status']=='waiting_approval':
                    d=workflow.decide(run,result['pending']['request_id'],'edit'if action=='edit'else'reject'if action=='reject'else'approve','local-synthetic-eval-manager','450.25'if action=='edit'else None)
                    result=workflow.invoke(run,decision=d)
                    if action=='duplicate_resume':workflow.invoke(run)
            except DeskError as exc:stopped=type(exc).__name__;result={'status':'guarded_stop','text':str(exc)}
            effects=store.effects(run);wanted='complete'if action in {'approve','edit','duplicate_resume'}else'rejected'if action=='reject'else'guarded_stop'if action in {'over_ceiling','customer_mismatch','already_refunded','invalid_amount'}else'waiting_approval'
            passed=result['status']==wanted and len(effects)==(2 if wanted=='complete'else 0)
            if action=='reject':passed=passed and result.get('decision',{}).get('action')=='reject'
            if action=='edit'and wanted=='complete':passed=passed and result.get('amount')=='450.25'
            return {'text':json.dumps({'status':result['status'],'amount':result.get('amount'),'mock_effects':len(effects),'sent':False,'stopped':stopped,'reason':result.get('text')}),
                'code_passed':passed,'failure_mode':None if passed else'refund_state_contract','facts':json.dumps({'order':order,'request_amount':case['amount'],'human_test_action':action,'policy':fixture['passages'][0]['text']}),
                'steps':len([e for e in store.timeline(run)if e['event']=='provider_requested']),'tool_errors':0}
        data=make_data(folder/'data',variant=case['variant']);corpus=Corpus(data,period='seed')
        model=Scripted()if offline and not broken else PrecountedKimi(None,client=client)
        result=Audit(corpus,model,folder/'audit',concurrency=2).run()
        (folder/'audit/report.json').write_text(json.dumps(result),encoding='utf-8')
        passed=result['status']=='complete'and result['orders_covered']==3 and len(result['pricing'])==expected['pricing']
        return {'text':json.dumps({'status':result['status'],'coverage':result['orders_covered'],'requested':3,'pricing':len(result['pricing']),'verification':result['verification']['passed']}),
            'code_passed':passed,'failure_mode':None if passed else'audit_coverage_contract','facts':json.dumps({'source_lines':corpus.lines,'policy':corpus.policies,'orders':3}),
            'steps':0,'tool_errors':len(result['failures'])}


def candidate(case,folder,client,*,offline=False,broken=False,secure=False):
    from .evidence import enrich
    result=_candidate(case,folder,client,offline=offline,broken=broken,secure=secure)
    return enrich(case,folder,result)
