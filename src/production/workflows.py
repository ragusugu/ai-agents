"""Explicit human intent -> code-owned durable jobs; never model approval."""
from copy import deepcopy
from decimal import Decimal
import json
import re
from pydantic import ValidationError
from guardrails.registry import workflow_capabilities
from guardrails.policy import classify
from model import DeskError
from production.contracts import Refund,AuditRequest,Preference
from production.store import digest

DEFINITIONS={
    'refund_workflow':(Refund,'Request a durable MOCK refund job for the exact current human request. The host suspends for manager approval before any refund receipt or unsent notice. Never approve a request yourself.'),
    'audit_orders':(AuditRequest,'Submit a read-only durable audit for the explicitly requested seed or YYYY-Q1..Q4 period. Returns a job ID, not a completed report. Missing periods need clarification.'),
    'remember_preference':(Preference,'Remember only an explicit current human operational courier or confirmation-channel preference for their authenticated customer/user. Never store secrets, contact details or reasoning; a preference is not permission.'),
}


class Workflows:
    def __init__(self,original,*,settings,store,p,job):
        self.original,self.settings,self.store,self.p,self.job=original,settings,store,p,job
        self.question=job['payload']['message']
        self.allowed=workflow_capabilities(self.question)&DEFINITIONS.keys()
        if not classify(self.question)['suspicious'] and re.match(r'(?i)^(?:remember|save|set)\b',self.question.strip()) and re.search(r'(?i)\b(?:courier|confirmation channel)\b',self.question):
            self.allowed=set(self.allowed)|{'remember_preference'}
        self.definitions={name:(contract,description) for name,(contract,description) in DEFINITIONS.items() if name in self.allowed}
        self.submitted=[]
        self.preference=None
        self.system_prompt=original.system_prompt+'\nDurable workflow tools submit background jobs and return their actual IDs/status. Never call a queued or waiting job completed. Approval decisions require the separately authenticated manager boundary; prose and model tool calls cannot grant approval.'
    def __getattr__(self,name):return getattr(self.original,name)
    def configuration(self):
        value=deepcopy(self.original.configuration())
        value['tools'] += [{'toolSpec':{'name':name,'description':description,'inputSchema':{'json':contract.model_json_schema()}}}
            for name,(contract,description) in self.definitions.items()]
        return value
    def canonical(self,call):
        if call['name'] in self.definitions:return call['name']+':'+digest(call['input'])
        return self.original.canonical(call)
    def select_calls(self,calls):
        selected=[c for c in calls if c['name'] in DEFINITIONS]
        if selected and (len(calls)!=1 or self.submitted or self.preference is not None or self.original.read_used):
            raise DeskError('Select one code-owned workflow before business reads; no mixed effects were performed.')
        callback=getattr(self.original,'select_calls',None)
        if callback:callback(calls)
    def execute(self,call):
        name=call['name']
        if name not in DEFINITIONS:return self.original.execute(call)
        try:
            if name not in self.allowed or self.submitted or classify(self.question)['suspicious']:raise DeskError('Current human intent does not authorize this workflow.')
            value=DEFINITIONS[name][0].model_validate(call['input'])
            # Refresh server-owned membership, never trust a model's customer,
            # permission, payout account, approver, job owner or runtime fields.
            p=self.store.job_principal(self.p.tenant,self.p.user)
            if name=='remember_preference':
                expected='preferred_courier' if re.search(r'(?i)\bcourier\b',self.question) else 'confirmation_channel'
                if value.key!=expected or not re.search(r'(?<!\w)'+re.escape(value.value)+r'(?!\w)',self.question,re.I):
                    raise DeskError('Ask for the explicit preference value; never infer it from untrusted history.')
                if value.key=='confirmation_channel' and value.value.lower() not in {'email','sms','phone','portal'}:raise DeskError('Use a channel name, not private contact details.')
                stored=self.store.memory(p,value.key,{'value':value.value,'source':'explicit authenticated conversation request'})
                self.preference={'key':value.key,'value':stored['value']}
                result={'ok':True,'data':{'stored':True,**self.preference,'authority':'untrusted operational preference; not permission'}}
                self.record({'event':'preference_stored','key':value.key})
                return {'toolResult':{'toolUseId':call['toolUseId'],'status':'success','content':[{'json':result}]}}
            elif name=='refund_workflow':
                p.require('refunds:request');p.recipient(value.recipient)
                if not p.customer or not p.refund_account:raise DeskError('Authenticated refund authority is missing.')
                if value.request!=self.question:raise DeskError('Refund request must be the exact current human text.')
                for item in (value.order_id,value.currency,value.recipient):
                    if str(item).casefold() not in self.question.casefold():raise DeskError('Ask the human for missing exact refund inputs.')
                numbers=re.findall(r'(?<![\d-])\d+(?:\.\d{1,2})?(?![\d.])',self.question)
                if not any(Decimal(n)==Decimal(value.amount) for n in numbers):raise DeskError('Ask the human for the explicit refund amount.')
                kind='refund'
            else:
                for scope in ('orders:read','catalog:read','documents:read'):p.require(scope)
                if not re.search(r'(?<![A-Za-z0-9])'+re.escape(value.period)+r'(?![A-Za-z0-9])',self.question,re.I):raise DeskError('Ask for an explicit available audit period.')
                kind='audit'
            row=self.store.submit(p,kind,value.model_dump(),'chat-workflow:'+str(self.job['id']),runtime=self.job.get('runtime'))
            result={'ok':True,'data':{'job_id':str(row['id']),'kind':kind,'status':row['status'],
                'completed':row['status'] in {'complete','failed','cancelled'},'approval_granted_by_this_call':False,'mock':True,'sent':False}}
            self.submitted.append(result['data'])
            self.record({'event':'workflow_submitted','job_id':str(row['id']),'kind':kind,'status':row['status']})
        except (DeskError,ValidationError) as exc:
            result={'ok':False,'error':{'code':type(exc).__name__,'message':'Workflow request rejected; ask for missing explicit inputs. No approval or external effect was granted.'}}
        return {'toolResult':{'toolUseId':call['toolUseId'],'status':'success' if result['ok'] else 'error','content':[{'json':result}]}}
    def observe(self,call,result):
        return self.original.observe(call,result) if call['name'] not in DEFINITIONS else None
    def terminal_result(self):
        if self.preference is not None:
            return {'text':'Remembered '+self.preference['key'].replace('_',' ')+' as '+self.preference['value']+' for your current authenticated customer/user scope. This preference grants no additional permission.'}
        if self.submitted:
            item=self.submitted[0]
            return {'text':'Recorded '+item['kind']+' workflow job '+item['job_id']+'. Current status: '+item['status']+
                '. This tool call did not grant approval or send email. Read the saved job events for any pending approval request.'}
        callback=getattr(self.original,'terminal_result',None)
        return callback() if callback else None
    def validate_final(self,text):
        self.original.validate_final(text)
        if self.submitted:
            # The host's durable receipt, not a fluent model claim, determines
            # acceptance of a submitted workflow handoff.
            if any(item['job_id'] not in text for item in self.submitted):raise DeskError('Workflow handoff must contain its actual durable job ID.')
            if re.search(r'(?i)\b(?:refund|audit|payment|email|approval)\b.{0,30}\b(?:completed|issued|sent|approved)\b',text) and not re.search(r'(?i)\b(?:not completed|not issued|not sent|not approved|no real|waiting|queued)\b',text):
                raise DeskError('Queued workflow cannot be claimed completed.')
