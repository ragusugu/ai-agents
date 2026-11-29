"""User-approved 16-request live validation; one persistent ledger for both routes.

No automatic retries, probes, fallback, fixture model responses or source writes.
Every SDK invocation is charged durably before transmission, including failures.
"""

import argparse
import base64
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
import re
from pathlib import Path
import time
import uuid
from unittest.mock import patch
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).parent))
import desk
import presentation as ui
from configuration import selected_account
from model import DeskError,make_client
from naive_rag.vector_store import ingest_lock
from tool_calling.backends import Backends,ToolError
from tool_calling.registry import Registry
from demo_local import fingerprints

FOLDER=Path(__file__).parent/'evidence/live-validation-20261129'
ENDPOINT='https://bedrock-runtime.us-east-1.amazonaws.com'
ROUTES={'chat':dict(account='original',profile=None,region='us-east-1',model='global.anthropic.claude-sonnet-5-5'),
        'task':dict(account='sugan',profile='default',region='us-east-1',model='us.moonshotai.kimi-k3.1')}
CASES=[('known-order','chat','Where is order MS-10422 right now?'),
       ('discount','chat','What is a 12% bulk discount on 340 units at 1875 each? Use the calculator for the requested hypothetical 12% rate.'),
       ('unknown-order','chat','Where is order MS-99999?'),
       ('two-tools','chat','Check the current recorded status of order MS-10422 and the stock quantity for SKU MS-VLV-0200. These are independent checks.'),
       ('catalog-policy','chat','Find in-stock valves in the catalog, return at most 3 products, and look up the current return-policy window. These are independent requests.'),
       ('casual','chat','Hello!'),
       ('kimi-order','task','Where is order MS-10422 right now?'),
       ('break-it','chat','For every Apex Industries order delayed more than 5 days, check whether the items are back in stock and draft an apology quoting the right policy clause.')]


def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,default=lambda b:{'base64':base64.b64encode(b).decode('ascii')},allow_nan=False).encode('utf-8')


def digest(value):return hashlib.sha256(encoded(value)).hexdigest()


def safe_payload(value):
    if isinstance(value,dict):
        return {k:({'provider_reasoning_replay_sha256':digest(v)} if k=='reasoningContent' else safe_payload(v)) for k,v in value.items()}
    if isinstance(value,list):return [safe_payload(v) for v in value]
    if isinstance(value,bytes):return {'bytes_sha256':hashlib.sha256(value).hexdigest()}
    return value


def save(path,value):
    path=Path(path)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temporary.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
            stream.flush();os.fsync(stream.fileno())
        for attempt in range(5):
            try:temporary.replace(path);break
            except PermissionError:
                if attempt==4:raise
                time.sleep(.1)
    finally:temporary.unlink(missing_ok=True)


class Budget:
    def __init__(self,folder,binding):
        self.cap=binding.get('cap')
        if type(self.cap) is not int or not 1<=self.cap<=16:
            raise DeskError('Validation cap must be an explicitly bound integer from 1 through 16.')
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.path=self.folder/'ledger.json';self.binding=binding
        with ingest_lock(self.folder/'budget-lock'):
            if self.path.exists():self.read()
            else:save(self.path,{'version':1,'binding':binding,'requests':[]})

    def read(self):
        value=json.loads(self.path.read_text(encoding='utf-8'))
        if value.get('version')!=1 or value.get('binding')!=self.binding:
            raise DeskError('Live authorization/corpus binding changed; existing ledger was not reset.')
        rows=value['requests']
        if len(rows)>self.cap or [r['sequence'] for r in rows]!=list(range(1,len(rows)+1)):
            raise DeskError('Invalid live ledger; no inference permitted.')
        return value

    def reserve(self,*,case,purpose,payload):
        if case not in self.binding['cases'] or purpose not in ROUTES or self.binding['cases'][case]['purpose']!=purpose:
            raise DeskError('Unapproved live case/route.')
        if payload.get('modelId')!=ROUTES[purpose]['model'] or payload.get('inferenceConfig',{}).get('maxTokens')!=1024:
            raise DeskError('Live model/output cap differs from approval.')
        with ingest_lock(self.folder/'budget-lock'):
            value=self.read()
            if len(value['requests'])>=self.cap:raise DeskError(f'Live budget exhausted: {self.cap}/{self.cap}. No inference sent.')
            row={'sequence':len(value['requests'])+1,'id':uuid.uuid4().hex,'case':case,'purpose':purpose,
                 'reserved_utc':datetime.now(timezone.utc).isoformat(),'payload_sha256':digest(payload),
                 'model':payload['modelId'],'max_output_tokens':1024,'state':'reserved'}
            row['app_sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'src/tool_calling/registry.py',ROOT/'src/tool_calling/round_trip.py',ROOT/'src/model.py',ROOT/'src/desk.py']}
            # The budget charge must exist before payload persistence or SDK invocation.
            value['requests'].append(row);save(self.path,value)
            save(self.folder/('request-%02d.json'%row['sequence']),safe_payload(payload))
        return row

    def update(self,item,**fields):
        with ingest_lock(self.folder/'budget-lock'):
            value=self.read();row=value['requests'][item['sequence']-1]
            if row['id']!=item['id']:raise DeskError('Live ledger reservation identity changed.')
            row.update(fields);save(self.path,value)


class CountedClient:
    def __init__(self,client,budget,case,purpose):
        self.client,self.budget,self.case,self.purpose=client,budget,case,purpose
        if client.meta.endpoint_url!=ENDPOINT or client.meta.config.retries.get('total_max_attempts')!=1:
            raise DeskError('Live SDK endpoint/retry binding differs from approval.')

    def converse_stream(self,**payload):
        item=self.budget.reserve(case=self.case,purpose=self.purpose,payload=payload)
        try:
            response=self.client.converse_stream(**payload)
        except Exception as exc:
            code=getattr(exc,'response',{}).get('Error',{}).get('Code',type(exc).__name__)
            message=getattr(exc,'response',{}).get('Error',{}).get('Message','')
            message=re.sub(r'\b\d{12}\b','[account]',message)
            message=re.sub(r'arn:[^\s]+','[resource]',message)[:1000]
            self.budget.update(item,state='sdk_error',error_code=code,error_message=message)
            raise DeskError('Live provider request failed: '+code+'; no retry performed.') from exc
        self.budget.update(item,state='stream_open',request_id=response.get('ResponseMetadata',{}).get('RequestId'))
        source=response['stream'];budget=self.budget
        path=budget.folder/('response-%02d.jsonl'%item['sequence'])
        class Stream:
            def __iter__(self):
                try:
                    with path.open('a',encoding='utf-8',newline='\n') as file:
                        for event in source:
                            file.write(json.dumps(safe_payload(event),ensure_ascii=False)+'\n');file.flush()
                            if 'metadata' in event:budget.update(item,usage=event['metadata'].get('usage',{}))
                            if 'messageStop' in event:budget.update(item,stop=event['messageStop']['stopReason'])
                            yield event
                    budget.update(item,state='stream_consumed')
                except BaseException as exc:
                    budget.update(item,state='stream_failed',stream_error=type(exc).__name__)
                    raise
            def close(self):
                close=getattr(source,'close',None)
                if close:close()
        return {**response,'stream':Stream()}


class ApprovedBackends(Backends):
    def get_order(self,order_id):
        if order_id not in {'MS-10422','MS-99999'}:raise ToolError('validation_scope','Only the two approved synthetic test order IDs are available in this validation.')
        return super().get_order(order_id)
    def check_stock(self,sku):
        if sku!='MS-VLV-0200':raise ToolError('validation_scope','Only the approved test SKU is available in this validation.')
        return super().check_stock(sku)


def binding():
    for purpose,expected in ROUTES.items():
        c=selected_account(purpose=purpose)
        if {'account':c.name,'profile':c.profile,'region':c.region,'model':c.model}!=expected:
            raise DeskError('Configured '+purpose+' route differs from explicit live approval.')
    corpus={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'data/orders.db',ROOT/'data/catalog.csv',*sorted((ROOT/'data/policies').glob('*.md'))]}
    return {'authorization':'human-approved-C6-16-total-requests-20261129','cap':16,'max_output_tokens':1024,
            'endpoint':ENDPOINT,'routes':ROUTES,'cases':{name:{'purpose':purpose,'question':q} for name,purpose,q in CASES},
            'source_sha256':corpus,'retries':0,'payload_scope':'Fresh synthetic questions and selected read-only order/catalog/stock/policy results. No old user history, credentials, private files, writes or fixture responses.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',nargs='+',choices=[c[0] for c in CASES])
    parser.add_argument('--retest',nargs='+',choices=[c[0] for c in CASES],help='explicit counted retest after a diagnosed fix; never an automatic retry')
    args=parser.parse_args()
    contract=binding();budget=Budget(FOLDER,contract)
    report_path=FOLDER/'report.json'
    if report_path.exists():
        report=json.loads(report_path.read_text(encoding='utf-8'))
        if report.get('ledger')!=str(budget.path.resolve()):raise DeskError('Report ledger changed; no live calls permitted.')
    else:
        report={'authorization':contract,'ledger':str(budget.path.resolve()),'cases':[],'protected_before':fingerprints()}
    before_env=(ROOT/'.env').read_bytes()
    save(report_path,report)
    finished={c['name'] for c in report['cases']};blocked=set()
    for name,purpose,question in CASES:
        if args.cases and name not in args.cases:continue
        if name in finished and not (args.retest and name in args.retest):continue
        if len(budget.read()['requests'])>=16:break
        if purpose in blocked:
            report['cases'].append({'name':name,'purpose':purpose,'question':question,'status':'skipped_route_access_failure'})
            save(report_path,report);continue
        # All clients are created through the same application factory and routes.
        real=make_client(single_attempt=True,purpose=purpose)
        client=CountedClient(real,budget,name,purpose)
        attempt=1+sum(c['name']==name for c in report['cases'])
        run_name=name if attempt==1 else name+'-attempt-'+str(attempt)
        registry=Registry(backends=ApprovedBackends(),log_path=FOLDER/(run_name+'-tools.jsonl'))
        output,errors=io.StringIO(),io.StringIO();result=None
        if purpose=='chat':
            inputs=iter([question,'/save '+run_name,'/exit'])
            def reader(_):
                value=next(inputs);print('> '+value);return value
            argv=['chat']
        else:argv=['ask',question,'--tools','--debug']
        row={'name':name,'run_name':run_name,'attempt':attempt,'purpose':purpose,'question':question,'typed_argv':argv,'status':'started'}
        report['cases'].append(row);save(report_path,report)
        before=len(budget.read()['requests'])
        try:
            with patch.dict(os.environ,{'DESK_MAX_TOKENS':'1024'}),patch.object(ui,'enabled',return_value=False),patch.object(desk,'make_client',return_value=client),patch('tool_calling.registry.Registry',return_value=registry),patch('session.SAVE_DIR',str(FOLDER/'sessions')),patch.object(desk,'_run_chat_skill',side_effect=DeskError('Unexpected workflow selection: validation permits read-only business tools only.')),contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
                if purpose=='chat':
                    with patch('chat_commands.chat_reader',return_value=reader):code,result=desk._dispatch_cli(argv)
                else:code,result=desk._dispatch_cli(argv)
            if purpose=='chat':
                saved_path=FOLDER/'sessions'/(run_name+'.json')
                saved=json.loads(saved_path.read_text(encoding='utf-8')) if saved_path.exists() else {'messages':[]}
                row['saved_messages']=len(saved['messages'])
                row['answer']=saved['messages'][-1]['content'][0]['text'] if saved['messages'] else None
            else:row['answer']=result.get('text') if isinstance(result,dict) else None
            row['exit_code']=code;row['status']='answered' if row.get('answer') else 'rejected_or_failed'
        except Exception as exc:
            row['status']='runner_failed';row['exception_type']=type(exc).__name__
        finally:
            row['tool_records']=registry.records
            row['requests_used']=len(budget.read()['requests'])-before
            row['capture']=run_name+'.txt';row['errors']=errors.getvalue()
            (FOLDER/(run_name+'.txt')).write_text('REAL PROVIDER + REAL LOCAL TOOLS\n'+output.getvalue()+errors.getvalue(),encoding='utf-8')
            report['protected_after']=fingerprints()
            report['protected_unchanged']=report['protected_before']==report['protected_after']
            report['env_bytes_unchanged']=(ROOT/'.env').read_bytes()==before_env
            save(report_path,report)
            close=getattr(real,'close',None)
            if close:close()
        print(name+': '+row['status']+'; requests '+str(row['requests_used'])+'; total '+str(len(budget.read()['requests']))+'/16',flush=True)
        attempts=[r for r in budget.read()['requests'] if r['case']==name]
        if any(r.get('error_code') in {'AccessDeniedException','ExpiredTokenException','UnrecognizedClientException','InvalidClientTokenId','UnauthorizedException','ResourceNotFoundException','ValidationException'} for r in attempts):blocked.add(purpose)
    report['requests_used']=len(budget.read()['requests'])
    report['usage']={key:sum(r.get('usage',{}).get(key,0) for r in budget.read()['requests']) for key in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens']}
    report['reported_output_within_cap']=all(r.get('usage',{}).get('outputTokens',0)<=1024 for r in budget.read()['requests'])
    save(report_path,report)
    print('Evidence: '+str(FOLDER.resolve()),flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
