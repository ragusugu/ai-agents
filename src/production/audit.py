"""Tenant source adapter and durable batches for the existing C12 audit."""
from copy import deepcopy
from decimal import Decimal
from datetime import date as calendar_date
import json
import re
import time

from multi_agent.engine import Audit
from multi_agent.models import Kimi,Scripted,PROMPTS
from multi_agent.contracts import PricingReport,PolicyReport
from multi_agent.data import check_pricing,check_policy
from production.context import PostgresArtifacts
from production.gateway_client import GatewayClient
from production.mcp_service import source_snapshot
from production.store import digest,j
from model import DeskError


class Corpus:
    def __init__(self,store,p,period):
        self.store,self.p,self.period=store,p,period
        p.require('orders:read');p.require('catalog:read');p.require('documents:read')
        match=re.fullmatch(r'(\d{4})-Q([1-4])',period)
        if period!='seed' and not match:raise DeskError('Audit period must explicitly be seed or YYYY-Q1..Q4.')
        bounds=None
        if match:
            y,q=map(int,match.groups());bounds=(f'{y:04}-{(q-1)*3+1:02}-01',f'{y+1:04}-01-01' if q==4 else f'{y:04}-{q*3+1:02}-01')
        with store.tx(p,repeatable_read=True,read_only=True) as c:
            self.fingerprints={'tenant_source':source_snapshot(c,p)}
            customer=p.customer if 'orders:read:any' not in p.scopes else None
            rows=c.execute("SELECT id,data FROM sugan_orders WHERE (%s::text IS NULL OR data->>'customer'=%s) ORDER BY id",(customer,customer)).fetchmany(5001)
            catalog=c.execute('SELECT sku,data FROM sugan_catalog ORDER BY sku').fetchmany(10001)
            policies=c.execute('SELECT name,body FROM sugan_documents ORDER BY name').fetchmany(101)
        if len(rows)>5000 or len(catalog)>10000 or len(policies)>100:raise DeskError('Audit source exceeds reviewed corpus bounds.')
        self.policies={r['name']:r['body'] for r in policies}
        if not self.policies:raise DeskError('Tenant policy evidence is required.')
        prices={r['sku']:r['data'] for r in catalog};self.orders=[];self.lines=[]
        for row in rows:
            data=row['data'];date=data.get('order_date')
            if bounds:
                try:parsed=calendar_date.fromisoformat(date) if isinstance(date,str) else None
                except ValueError:parsed=None
                if parsed is None or not(bounds[0]<=parsed.isoformat()<bounds[1]):continue
            order={k:data.get(k) for k in ('customer','status','order_date','ship_date','delivered_date')}
            order['order_id']=row['id'];self.orders.append(order)
            items=data.get('items')
            if not isinstance(items,list) or not items:raise DeskError('Audit requires original item lines for every selected order.')
            for item in items:
                catalog_row=prices.get(item.get('sku'))
                if not catalog_row:raise DeskError('Audit line has no matching catalog source.')
                if item.get('unit')!=catalog_row.get('unit') or not item.get('unit'):raise DeskError('Audit cannot compare prices with missing or different units.')
                if not isinstance(item.get('line_id'),str) or not item['line_id']:raise DeskError('Stable source line ID required.')
                charged,base=item.get('unit_price'),catalog_row.get('unit_price')
                for value in [charged,base]:
                    if not isinstance(value,str) or not re.fullmatch(r'\d{1,12}(?:\.\d{1,8})?',value):raise DeskError('Exact decimal source price strings required.')
                self.lines.append({'order_id':row['id'],'line_id':item['line_id'],'sku':item['sku'],
                    'quantity':item.get('quantity'),'charged_price':charged,'catalog_price':base,'line_total':item.get('line_total')})
        if not self.orders:raise DeskError('No source orders match the explicitly selected period.')
        if len({r['line_id'] for r in self.lines})!=len(self.lines):raise DeskError('Audit line IDs must be unique.')
    def batch(self,start,count):
        orders=self.orders[start:start+count];ids={r['order_id'] for r in orders}
        return {'period':self.period,'orders':orders,'lines':[r for r in self.lines if r['order_id'] in ids],'policies':self.policies}
    def unchanged(self):
        p=self.store.job_principal(self.p.tenant,self.p.user)
        for scope in ('orders:read','catalog:read','documents:read'):p.require(scope)
        with self.store.tx(p,repeatable_read=True,read_only=True) as c:current={'tenant_source':source_snapshot(c,p)}
        if current!=self.fingerprints:raise DeskError('Tenant audit source/permissions changed; do not resume stale work.')


class Artifacts:
    def __init__(self,original):self.original=original
    def put(self,value,prefix='batch'):
        raw=json.dumps(value,ensure_ascii=False).encode('utf-8')
        if len(raw)>200000:raise DeskError('Audit batch exceeds artifact byte limit.')
        receipt=self.original.put(value)
        return {k:receipt[k] for k in ('handle','sha256')}
    def get(self,ref):
        if set(ref)!={'handle','sha256'} or ref['handle']!='payload_'+ref['sha256']:raise DeskError('Invalid audit artifact reference.')
        text=[];offset=0
        while offset is not None:
            row=self.original.read(ref['handle'],offset);text.append(row['text']);offset=row['next_offset']
            if sum(len(x.encode('utf-8')) for x in text)>200000:raise DeskError('Audit artifact exceeds read limit.')
        return json.loads(''.join(text))


class GatewayModel(Kimi):
    identity='gateway:aws-bedrock:us.moonshotai.kimi-k3.1'
    def __init__(self,settings,store,p,job):
        self.settings,self.store,self.p,self.job=settings,store,p,job
        self.prompts={k:v+'\n'+settings.prompt_suffix for k,v in PROMPTS.items()};self.compactions=0;self.budget=self
        self.prefix='job:'+str(job['id'])+':audit:'
    def request(self,worker,payload):
        payload={**payload,'inferenceConfig':{**payload.get('inferenceConfig',{}),'maxTokens':self.settings.output_tokens}}
        with self.store.tx(self.p) as c:
            count=c.execute('SELECT count(*) AS n FROM sugan_usage WHERE user_id=%s AND request_key LIKE %s',(self.p.user,self.prefix+'%')).fetchone()['n']
        if count>=80:raise DeskError('Audit job request checkpoint reached.')
        client=GatewayClient(self.settings,self.p,self.prefix+worker+':'+digest(payload),purpose='plan' if worker=='lead' else 'extract')
        try:result=client.converse(**payload)
        finally:client.close()
        if result.get('stopReason') not in {'end_turn','tool_use'}:raise DeskError('Incomplete audit judgement.')
        return result['output']['message']
    def summary(self):
        with self.store.tx(self.p) as c:
            row=c.execute("SELECT count(*) AS provider_requests,COALESCE(sum(cost),0) AS cost,COALESCE(sum(input_tokens),0) AS input,COALESCE(sum(output_tokens),0) AS output,bool_or(state NOT IN ('settled','not_dispatched')) AS unknown FROM sugan_usage WHERE user_id=%s AND request_key LIKE %s",(self.p.user,self.prefix+'%')).fetchone()
        return {'provider_requests':row['provider_requests'],'usage':{'inputTokens':row['input'],'outputTokens':row['output']},
            'reported_cost_usd':str(row['cost']),'usage_incomplete':bool(row['unknown'])}


class DurableAudit(Audit):
    def __init__(self,store,p,job,*args,**kwargs):self.store,self.p,self.job=store,p,job;super().__init__(*args,**kwargs)
    def checkpoint(self,key,value):
        with self.store.tx(self.p) as c:
            self.store._fence(c,self.job['id'],self.job['lease_token'])
            row=c.execute('SELECT checkpoint FROM sugan_jobs WHERE id=%s FOR UPDATE',(self.job['id'],)).fetchone()
            data={**row['checkpoint'],'audit_results':{**row['checkpoint'].get('audit_results',{}),key:value}}
            c.execute('UPDATE sugan_jobs SET checkpoint=%s,updated_at=now() WHERE id=%s',(j(data),self.job['id']))
    def _work(self,role,ref,worker):
        self.corpus.unchanged();key=role+':'+ref['handle']
        current=self.store.job(self.p,str(self.job['id']))['checkpoint'].get('audit_results',{})
        if key in current:
            batch=self.artifacts.get(ref);report=current[key]
            if role=='pricing':return check_pricing(PricingReport.model_validate(report).model_dump(),batch)
            return check_policy(PolicyReport.model_validate(report).model_dump(),batch)
        result=super()._work(role,ref,worker);self.checkpoint(key,result)
        return result
    def finish(self,reports,failures,*,a2a_requests):
        result=super().finish(reports,failures,a2a_requests=a2a_requests)
        expected={r['line_id'] for r in self.corpus.lines if Decimal(r['charged_price'])!=Decimal(r['catalog_price'])}
        actual={r['line_id'] for r in result['pricing']}
        result['pricing_source_review']={'reviewer':'deterministic exact-decimal comparison, not human labels',
            'passed':actual==expected,'missing':sorted(expected-actual),'unsupported':sorted(actual-expected)}
        if actual!=expected:result['status']='partial'
        return result


def execute(settings,store,p,job,*,model=None,after_checkpoint=None):
    from production.contracts import AuditRequest
    payload=AuditRequest.model_validate(job['payload']);corpus=Corpus(store,p,payload.period)
    if model is None:
        if settings.provider_mode=='scripted' and settings.environment=='local':model=Scripted()
        elif settings.provider_mode=='bedrock':model=GatewayModel(settings,store,p,job)
        else:raise DeskError('Unapproved audit model mode.')
    with store.tx(p) as c:
        store._fence(c,job['id'],job['lease_token'])
        row=c.execute('SELECT checkpoint FROM sugan_jobs WHERE id=%s FOR UPDATE',(job['id'],)).fetchone()
        old=row['checkpoint'].get('audit_sources')
        if old is not None and old!=corpus.fingerprints:raise DeskError('Audit source differs from its durable checkpoint.')
        previous_release=row['checkpoint'].get('audit_release')
        if previous_release is not None and previous_release!=settings.release:raise DeskError('Audit release differs from its durable checkpoint.')
        c.execute('UPDATE sugan_jobs SET checkpoint=checkpoint||%s WHERE id=%s',(j({'audit_sources':corpus.fingerprints,'audit_release':settings.release}),job['id']))
        c.execute("INSERT INTO sugan_sessions(tenant_id,id,user_id,state,authority_scope) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                  (p.tenant,job['id'],p.user,j({'kind':'audit-artifacts'}),p.authority_key))
    started=time.monotonic()
    def event(value):
        if time.monotonic()-started>1200:raise DeskError('Audit wall checkpoint reached.')
        store.event(p,str(job['id']),'progress',{'phase':'audit','role':value['role'],'event':value['event']},job['lease_token'])
    audit=DurableAudit(store,p,job,corpus,model,settings.root/'audit-runtime',concurrency=2,
        artifacts=Artifacts(PostgresArtifacts(store,p,str(job['id']))),event_sink=event,report_sink=lambda report:None)
    if after_checkpoint:
        original=audit.checkpoint
        def checkpoint(key,value):original(key,value);after_checkpoint(key,value)
        audit.checkpoint=checkpoint
    result=audit.run()
    store.finish(p,str(job['id']),result,job['lease_token'],status='complete' if result['status']=='complete' else 'failed')
    return result
