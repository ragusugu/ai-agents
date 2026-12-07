"""C11's code-owned graph with shared checkpoints and fenced MOCK receipts."""
from contextlib import contextmanager
from decimal import Decimal
import json
import time
import uuid
import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from durable_workflows.engine import Workflow
from durable_workflows.adapters import ScriptedJudge,SCHEMAS,PROMPT
from durable_workflows.contracts import money
from guardrails.policy import outgoing,reject_secrets
from identity import AccessError,bind
from model import DeskError
from production.gateway_client import GatewayClient
from production.mcp_service import ReadService,source_snapshot
from production.store import Conflict,j,digest


class Business:
    fixture=False  # Tenant data never enables a synthetic auto-approval policy.
    def __init__(self,store,p):self.store,self.p=store,p
    def principal(self):
        p=self.store.job_principal(self.p.tenant,self.p.user)
        for scope in ('refunds:request','orders:read','documents:read'):p.require(scope)
        return p
    def binding(self):
        p=self.principal()
        with self.store.tx(p,repeatable_read=True,read_only=True) as c:return {'tenant_source':source_snapshot(c,p)}
    def order(self,identifier):return self.store.order(self.principal(),identifier)
    def policies(self,state):
        with bind(self.principal()):result,_=ReadService(self.store).call('search_policies',{'query':'refund approval original payment '+state['request']})
        return result['data']['passages']


class Journal:
    def __init__(self,settings,store,p,job):
        self.settings,self.store,self.p,self.job=settings,store,p,job
        self.run=job['id'].hex;self.started=time.monotonic()
    def check_run(self,run):
        if run!=self.run:raise AccessError('Workflow namespace does not match its admitted job.')
    def bind(self,run,binding,*,create=False):
        self.check_run(run)
        with self.store.tx(self.p) as c:
            self.store._fence(c,self.job['id'],self.job['lease_token'])
            row=c.execute('SELECT checkpoint FROM sugan_jobs WHERE id=%s FOR UPDATE',(self.job['id'],)).fetchone()
            old=row['checkpoint'].get('workflow_binding')
            if old is None:
                if not create:raise DeskError('No bound refund workflow.')
                c.execute('UPDATE sugan_jobs SET checkpoint=checkpoint||%s WHERE id=%s',(j({'workflow_binding':binding}),self.job['id']))
            elif create or old!=binding:raise DeskError('Refund workflow source/config changed; do not resume it.')
    def event(self,run,node,event,**data):
        self.check_run(run)
        if time.monotonic()-self.started>1200:raise DeskError('Refund task wall limit reached.')
        # Graph transitions are real progress. Raw model/source payloads are not
        # copied into this audit channel.
        safe={k:v for k,v in data.items() if k in {'status','error','request_id','order_id','amount','currency'}}
        self.store.event(self.p,str(self.job['id']),'progress',{'phase':'refund','node':node,'event':event,**safe},self.job['lease_token'])
    def assert_settled(self,run):self.check_run(run)  # Worker verifies the central usage/cache ledger before dispatch.
    def decision(self,run,request):
        self.check_run(run);return self.store.approval(self.p,str(self.job['id']),request)
    @contextmanager
    def exclusive(self,run):
        self.check_run(run);key=self.p.tenant+'|refund|'+run
        with self.store.pool.connection() as c:
            if not c.execute('SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok',(key,)).fetchone()['ok']:
                raise Conflict('Another worker still owns this graph execution.')
            try:yield
            finally:c.execute('SELECT pg_advisory_unlock(hashtextextended(%s,0))',(key,))
    @contextmanager
    def saver(self):
        with psycopg.connect(self.settings.worker_database_url,autocommit=True,prepare_threshold=0,row_factory=dict_row) as c:
            yield PostgresSaver(c,serde=JsonPlusSerializer(pickle_fallback=False,allowed_msgpack_modules=[]))

    def effect(self,run,kind,payload):
        self.check_run(run)
        p=self.store.job_principal(self.p.tenant,self.p.user);p.require('refunds:request')
        job=self.job['id'];hashed=digest(payload)
        with self.store.tx(p) as c:
            self.store._fence(c,job,self.job['lease_token'])
            existing=c.execute('SELECT payload_hash,receipt FROM sugan_effects WHERE job_id=%s AND key=%s',(job,kind)).fetchone()
            if existing:
                if existing['payload_hash']!=hashed:raise Conflict('Mock effect arguments changed.')
                return existing['receipt']
            order=c.execute('SELECT data FROM sugan_orders WHERE id=%s FOR UPDATE',(payload['order_id'],)).fetchone()
            if not order:raise AccessError('Unknown order.',404)
            source=order['data'];p.refund(source,p.refund_account)
            if source.get('currency')!=payload['currency']:raise DeskError('Refund currency must match the source order.')
            approved=c.execute('SELECT assessment,decision FROM sugan_approvals WHERE job_id=%s AND decision IS NOT NULL',(job,)).fetchall()
            if len(approved)!=1 or approved[0]['decision']['action'] not in {'approve','edit'}:raise AccessError('Matching recorded approval is required.')
            assessment,decision=approved[0]['assessment'],approved[0]['decision']
            amount=money(payload['amount'])
            expected=money(decision['amount']) if decision['action']=='edit' else money(assessment['amount'])
            if amount!=expected or any(assessment.get(k)!=payload.get(k) for k in ('order_id','currency')):
                raise DeskError('Mock effect differs from its approved assessment.')
            if kind=='refund':
                if payload.get('customer')!=p.customer:raise AccessError('Refund customer does not match authority.')
                prior=c.execute("SELECT receipt FROM sugan_effects WHERE kind='refund' AND receipt->>'order_id'=%s",(payload['order_id'],)).fetchall()
                refunded=sum((Decimal(money(r['receipt']['amount'])) for r in prior),Decimal(0))
                if refunded+Decimal(amount)>Decimal(money(source['total'])):raise DeskError('Refund exceeds remaining mock paid balance.')
            elif kind=='notification':
                refund=c.execute("SELECT receipt FROM sugan_effects WHERE job_id=%s AND key='refund'",(job,)).fetchone()
                if not refund or any(refund['receipt'].get(k)!=payload.get(k) for k in ('order_id','amount','currency')) or refund['receipt']['receipt']!=payload.get('refund_receipt'):
                    raise DeskError('Notice requires the successful matching local refund receipt.')
                outgoing(p,payload['recipient'],payload['subject']+'\n'+payload['body'])
            else:raise DeskError('Unknown local refund effect.')
            receipt={**payload,'receipt':uuid.uuid4().hex,'mock':True,'sent':False}
            c.execute('INSERT INTO sugan_effects(tenant_id,job_id,key,kind,payload_hash,receipt) VALUES(%s,%s,%s,%s,%s,%s)',
                      (p.tenant,job,kind,kind,hashed,j(receipt)))
            self.store._event(c,p,job,'progress',{'phase':kind,'event':'local_effect_committed','receipt':receipt['receipt'],'mock':True,'sent':False})
            return receipt


class GatewayJudge:
    identity='gateway:aws-bedrock:us.moonshotai.kimi-k3.1'
    def __init__(self,settings,store,p,job):self.settings,self.store,self.p,self.job=settings,store,p,job
    def __call__(self,node,value):
        # Deterministic per-node payload keys make a completed but not-yet-
        # checkpointed response replay from the validated central cache.
        text=json.dumps({'schema':SCHEMAS[node].model_json_schema(),'data':value},ensure_ascii=False)
        reject_secrets(text)
        if len(text.encode('utf-8'))>48000:raise DeskError('Workflow judgement input limit exceeded.')
        prefix='job:'+str(self.job['id'])+':refund:'
        with self.store.tx(self.p) as c:
            used=c.execute('SELECT count(*) AS n FROM sugan_usage WHERE user_id=%s AND request_key LIKE %s',(self.p.user,prefix+'%')).fetchone()['n']
        if used>=16:raise DeskError('Refund job model-request checkpoint reached.')
        with_client=GatewayClient(self.settings,self.p,prefix+node+':'+digest(value),purpose='plan' if node=='policy' else 'extract')
        try:response=with_client.converse(modelId='us.moonshotai.kimi-k3.1',system=[{'text':PROMPT+'\n'+self.settings.prompt_suffix}],
            messages=[{'role':'user','content':[{'text':text}]}],inferenceConfig={'maxTokens':self.settings.output_tokens})
        finally:with_client.close()
        if response.get('stopReason') not in {'end_turn','stop_sequence'}:raise DeskError('Incomplete workflow judgement.')
        answer=''.join(b['text'] for b in response['output']['message']['content'] if 'text' in b)
        return SCHEMAS[node].model_validate_json(answer).model_dump()


class TenantWorkflow(Workflow):
    def fetch(self,state):
        result=super().fetch(state)
        result['order']={k:v for k,v in result['order'].items() if k in {'order_id','customer','status','currency','total','order_date','delivery_date'}}
        return result


def execute(settings,store,p,job,*,after_refund=None):
    from production.contracts import Refund
    p.require('refunds:request');payload=Refund.model_validate(job['payload'])
    if not p.customer or not p.refund_account:raise AccessError('Refund requires server-owned customer and account authority.')
    p.recipient(payload.recipient)
    journal=Journal(settings,store,p,job);business=Business(store,p)
    if settings.provider_mode=='scripted' and settings.environment=='local':judge=ScriptedJudge()
    elif settings.provider_mode=='bedrock':judge=GatewayJudge(settings,store,p,job)
    else:raise DeskError('Unapproved workflow judgement mode.')
    workflow=TenantWorkflow(None,business,judge,store=journal,checkpoint_factory=journal.saver,
        lock_factory=journal.exclusive,authority=p,after_refund=after_refund)
    workflow.binding['release']=settings.release
    run=job['id'].hex
    if job['checkpoint'].get('workflow_binding'):
        previous=workflow.peek(run)
        decision=journal.decision(run,previous['pending']['request_id']) if previous.get('status')=='waiting_approval' else None
        result=workflow.invoke(run,decision=decision)
    else:
        result=workflow.invoke(run,request=payload.request,order_id=payload.order_id,customer=p.customer,
            currency=payload.currency,amount=payload.amount,recipient=payload.recipient,payout_account=p.refund_account)
    if result['status']=='waiting_approval':
        pending=result['pending']
        # Preserve the immutable binding written before graph execution.
        current=store.job(p,str(job['id']))['checkpoint']
        store.suspend(p,str(job['id']),pending['request_id'],pending,current,job['lease_token'])
    else:
        store.finish(p,str(job['id']),{'workflow':result,'mock':True,'sent':False,
            'judgement':judge.identity},job['lease_token'])
    return result
