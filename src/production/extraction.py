"""Shared C3 extraction and repair with gateway I/O and durable per-email outcomes."""
import hashlib
import json
from pathlib import Path
import time

from challenge3_structured_output.batch import create_plan,execute_plan
from challenge3_structured_output.extraction import extract_email,append_result,read_run_history
from model import DeskError
from production.context import PostgresArtifacts
from production.contracts import ExtractRequest
from production.gateway_client import GatewayClient
from production.ingest import materialize
from production.store import j
from provider_context import bind_provider

MODEL='us.moonshotai.kimi-k3.1'


class Factory:
    def __init__(self,settings,p,job):self.settings,self.p,self.job=settings,p,job
    def provider_target(self,model):
        if model!=MODEL:raise DeskError('Hosted extraction requires the configured Kimi gateway route.')
        return {'provider':'azure-foundry' if self.settings.provider_mode=='foundry' else 'authenticated Desk gateway','model':MODEL,
            'region':'eastus' if self.settings.provider_mode=='foundry' else 'us-east-1','endpoint':self.settings.gateway_url}
    def __call__(self,*,source_sha=None):
        if not source_sha:raise DeskError('An extraction client requires a bound source.')
        return GatewayClient(self.settings,self.p,'job:'+str(self.job['id'])+':extract:'+source_sha,purpose='extract')


def read_artifact(artifacts,ref):
    if ref.get('handle')!='payload_'+ref.get('sha256',''):raise DeskError('Invalid extraction checkpoint reference.')
    text=[];offset=0
    while offset is not None:
        row=artifacts.read(ref['handle'],offset);text.append(row['text']);offset=row['next_offset']
    return json.loads(''.join(text))


def execute(settings,store,p,job,*,after_email=None):
    p.require('extraction:run');value=ExtractRequest.model_validate(job['payload'])
    root=settings.root/'jobs'/p.key/str(job['id']);sources=materialize(root/'sources',value.files)
    output=root/'output';factory=Factory(settings,p,job);started=time.monotonic()
    with store.tx(p) as c:
        store._fence(c,job['id'],job['lease_token'])
        c.execute('INSERT INTO sugan_sessions(tenant_id,id,user_id,state,authority_scope) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
            (p.tenant,job['id'],p.user,j({'kind':'extraction-artifacts'}),p.authority_key))
    artifacts=PostgresArtifacts(store,p,str(job['id']))
    checkpoint=store.job(p,str(job['id']))['checkpoint']
    receipts=dict(checkpoint.get('extraction_records',{}))
    hashes={r.name:r.sha256 for r in value.files}
    # Paths are worker-local implementation details. Restore each committed
    # record against this worker's admitted source bytes, never guessed paths.
    for name,ref in receipts.items():
        if name not in hashes:raise DeskError('Extraction checkpoint source set changed.')
        record=read_artifact(artifacts,ref)
        if record['source']['sha256']!=hashes[name]:raise DeskError('Extraction checkpoint source changed.')
        record['source']['path']=str((sources/name).resolve());append_result(record,output_dir=output)
    def checkpoint_record(name,record):
        saved={**record,'source':{**record['source'],'path':name}}
        ref=artifacts.put(saved);receipts[name]={'handle':ref['handle'],'sha256':ref['sha256']}
        current=store.job(p,str(job['id']))['checkpoint']
        store.checkpoint(p,str(job['id']),{**current,'extraction_records':receipts},job['lease_token'])
        if after_email:after_email(name,record)
    def extract(path,model,**kwargs):
        name=Path(path).name
        result=extract_email(path,model,client_factory=lambda:factory(source_sha=hashes[name]),**kwargs)
        checkpoint_record(name,result[1]);return result
    def progress(event):
        if time.monotonic()-started>1200:raise DeskError('Extraction task wall checkpoint reached; durable results preserved.')
        # Source text and raw model responses remain in scoped artifacts, not
        # progress/telemetry. Every email is processed; samples are client-only.
        store.event(p,str(job['id']),'progress',{'phase':'extract','event':event['kind'],
            **{k:v for k,v in event.items() if k in {'source_id','completed','total','status','counts'}}},job['lease_token'])
    with bind_provider(factory):
        plan_path,plan=create_plan(sources,MODEL,output_dir=output,max_tokens=value.max_tokens,retry_review=value.retry_review)
        _,manifest=execute_plan(plan_path,MODEL,output_dir=output,max_tokens=value.max_tokens,extractor=extract,progress=progress)
    # A reused worker-local result may have survived a crash before its PG
    # checkpoint. Recover it only after the shared history validator accepts it.
    _,records=read_run_history(output)
    for record in records:
        name=Path(record['source']['path']).name
        if name not in receipts:
            if record['status']=='validated':
                record['verification']=json.loads((output/'verifications'/(record['run_id']+'.json')).read_text(encoding='utf-8'))
            checkpoint_record(name,record)
    result={'status':manifest['status'],'source_count':plan['source_count'],'records':receipts,
        'counts':{status:sum(r['status']==status for r in manifest['sources']) for status in ('validated','needs_review')},
        'mode':settings.provider_mode,'schema_authority':'skills/structured-output','human_review':False}
    store.finish(p,str(job['id']),result,job['lease_token'])
    return result
