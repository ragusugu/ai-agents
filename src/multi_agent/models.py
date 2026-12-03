"""Fresh specialist contexts, role-specific tools and raw Kimi requests."""
from copy import deepcopy
import json
import time
from model import DeskError,make_client
from configuration import selected_account
from context_engineering.artifacts import encode
from .budget import MODEL
from .contracts import Plan,PricingReport,PolicyReport,Combined,Summary
from .data import pricing_payload,policy_payload
from observability import traced

PROMPTS={
'lead':'You are Desk audit lead. Plan exact contiguous batches covering every supplied order ordinal once, with no gaps or overlap. Each batch count<=50. Return JSON only matching schema. Prefer batches of50 orders. Do not invent findings or skip records.',
'pricing':'You are a read-only pricing specialist. Read your assigned batch with the only read tool. Compare charged BASE UNIT price against catalog BASE UNIT price; any difference is a finding. Discounts on line totals never excuse base-price differences. Report every mismatch in your batch, none of the normal lines. Use exact returned IDs/decimal strings. No payment/write/email tools. Return compact report via submit_report after reading.',
'policy':'You are a read-only policy specialist. Read the assigned policy/order batch with the only read tool. Assert a violation only when actual policy and order evidence prove it. Missing warehouse/payment/approval/condition/request dates are UNKNOWN, never violations. At most10 concise supported findings and6short limitations. No pricing/write/payment/email tools. Return compact report via submit_report after reading.',
'verifier':'You are an independent pricing verifier with a FRESH context. Read the original assigned source lines, independently compare charged/catalog BASE UNIT prices, and report all differences in this source sample. No prior auditor conclusions are supplied. Exact IDs/decimal strings only; no writes. Return via submit_report.',
'summary':'Use at most100words for summary and at most2short limitations. Do not enumerate individual lines; the host already displays exact customer groups. You are Desk customer audit summariser. Use only compact validated specialist reports. Summarise findings by customer using the supplied verified customer mapping; never invent additional findings. State partial coverage/missing evidence clearly. Return compact JSON matching schema; no raw transcripts.',
'baseline':'You are ONE sequential Desk auditor in ONE context. Audit all rows in the current batch; previous reports are context only. Compare charged BASE UNIT price against catalog BASE UNIT price, discounts never excuse a mismatch. Policy violations require actual facts; missing facts are unknown. Return JSON only matching schema, concise findings and at most3short limitations. Do not repeat normal rows or write/send/pay.'}
SCHEMAS={'lead':Plan,'pricing':PricingReport,'policy':PolicyReport,'verifier':PricingReport,'summary':Summary,'baseline':Combined}


class Kimi:
    identity=MODEL
    def __init__(self,budget,*,client=None,prompts=None,prefix=""):
        selected=selected_account(purpose='chat')
        if (selected.name,selected.region,selected.model)!=('sugan','us-east-1',MODEL):raise DeskError('Audit requires the configured Kimi route; no fallback.')
        self.budget=budget;self.prefix=prefix;self.client=client or make_client(single_attempt=True,purpose='chat',request_timeout=60)
        self.prompts=deepcopy(prompts or PROMPTS);self.compactions=0

    def request(self,worker,payload):
        identifier=self.budget.reserve(self.prefix+worker,payload);start=time.perf_counter()
        try:
            result=self.client.converse(**payload)
            self.budget.settle(identifier,result.get('usage'),time.perf_counter()-start)
        except Exception:
            self.budget.fail(identifier)
            raise
        if result.get('stopReason') not in {'end_turn','tool_use'}:raise DeskError('Specialist response incomplete; not accepted.')
        return result['output']['message']

    @traced('invoke_agent',lambda self,role,value,worker,**kwargs:{'gen_ai.operation.name':'invoke_agent','gen_ai.agent.name':role,'desk.worker.id':worker})
    def ask(self,role,value,worker,*,read=None,history=None):
        schema=SCHEMAS[role]
        messages=deepcopy(history or [])+[{'role':'user','content':[{'text':json.dumps({'schema':schema.model_json_schema(),'data':value},ensure_ascii=False,separators=(',',':'))}]}]
        system=[{'text':self.prompts[role]}]
        if read is None:
            payload={'modelId':MODEL,'system':system,'messages':messages,'inferenceConfig':{'maxTokens':2048}}
            if len(encode(payload))>64000:
                for i in range(0,len(messages)-1,2):
                    if len(encode(messages[i]))>2048:
                        messages[i]={'role':'user','content':[{'text':'Prior source batch is archived. Its compact accepted report follows.'}]}
                        self.compactions+=1
            while len(encode(payload))>64000 and len(messages)>1:
                messages=messages[2:];payload['messages']=messages
            response=self.request(worker,payload)
            text=''.join(b.get('text','') for b in response['content'])
            report=schema.model_validate_json(text).model_dump()
            return report,messages+[{'role':'assistant','content':[{'text':text}]}]
        read_name='read_'+role+'_batch'
        read_schema={'type':'object','properties':{'handle':{'type':'string','enum':[value['handle']]}},'required':['handle'],'additionalProperties':False}
        read_done=False
        for turn in range(3):
            name='submit_report' if read_done else read_name
            tool_schema=schema.model_json_schema() if read_done else read_schema
            payload={'modelId':MODEL,'system':system,'messages':messages,'inferenceConfig':{'maxTokens':2048},
                     'toolConfig':{'tools':[{'toolSpec':{'name':name,'description':'Return the compact specialist report.' if read_done else 'Read only the assigned immutable source batch.','inputSchema':{'json':tool_schema}}}]}}
            response=self.request(worker,payload)
            calls=[b['toolUse'] for b in response['content'] if 'toolUse'in b]
            if len(calls)!=1 or calls[0]['name']!=name:raise DeskError('Specialist must use its exact scoped tool.')
            call=calls[0]
            if read_done:return schema.model_validate(call['input']).model_dump(),[]
            if call['input']!={'handle':value['handle']}:raise DeskError('Specialist requested another batch.')
            data=read()
            messages+=[{'role':'assistant','content':[b for b in response['content'] if 'reasoningContent'not in b]},
                       {'role':'user','content':[{'toolResult':{'toolUseId':call['toolUseId'],'status':'success','content':[{'json':data}]}}]}]
            read_done=True
        raise DeskError('Specialist request budget exhausted.')


class Scripted:
    """Deterministic test model; never a paid-model observation."""
    identity='scripted-c12'
    @traced('invoke_agent',lambda self,role,value,worker,**kwargs:{'gen_ai.operation.name':'invoke_agent','gen_ai.agent.name':role,'desk.worker.id':worker})
    def ask(self,role,value,worker,*,read=None,history=None):
        if role=='lead':return {'batches':[{'start':i,'count':min(50,value['orders']-i)} for i in range(0,value['orders'],50)]},[]
        if role in {'pricing','verifier'}:
            from decimal import Decimal
            data=read();return {'pricing':[{k:r[k] for k in ['order_id','line_id','sku','charged_price','catalog_price']} for r in data['lines'] if Decimal(r['charged_price'])!=Decimal(r['catalog_price'])],'limitations':[]},[]
        if role=='policy':read();return {'policy':[],'limitations':['Scripted test; policy completeness not inferred.']},[]
        if role=='summary':return {'summary':'Scripted compact customer-level summary of validated findings.','limitations':['Scripted judgement.']},[]
        data=value;from decimal import Decimal
        return {'pricing':[{k:r[k] for k in ['order_id','line_id','sku','charged_price','catalog_price']} for r in data['lines'] if Decimal(r['charged_price'])!=Decimal(r['catalog_price'])],'policy':[],'limitations':['Scripted baseline.']},[]
