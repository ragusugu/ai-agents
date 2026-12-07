"""Foundry Kimi transport for Desk's correlated native tool/stream contract.

The historical Bedrock model ID is a logical Kimi3.1 alias at this boundary.
Actual model, deployment, provider and tariffs are recorded explicitly. No AWS
client, API key, credential-chain fallback or inference retry is used here.
"""
import json
import threading
import time
from urllib.parse import urlsplit
import httpx
from gateway import Route,STRONG,NotDispatched
from model import DeskError

RATES={'inputTokens':'2.30','outputTokens':'11.50','cacheReadInputTokens':'.23','cacheWriteInputTokens':'2.30'}


class ManagedIdentity:
    def __init__(self):self.token=None;self.expires=0;self.lock=threading.Lock()
    def __call__(self):
        with self.lock:
            if self.token and self.expires>time.time()+120:return self.token
            try:
                with httpx.Client(timeout=5,trust_env=False,follow_redirects=False) as client:
                    response=client.get('http://127.0.0.1:8890/token')
                    response.raise_for_status();value=response.json()
                token=value['access_token'];expires=int(value['expires_on'])
                if not isinstance(token,str) or not token or not time.time()+120<expires<time.time()+172800:raise ValueError()
                self.token,self.expires=token,expires;return token
            except Exception:raise NotDispatched('Foundry managed identity unavailable before generation; no credential fallback.') from None


def tokens(value):
    if not isinstance(value,dict):raise DeskError('Foundry omitted reported usage.')
    total,output=value.get('prompt_tokens'),value.get('completion_tokens')
    cached=(value.get('prompt_tokens_details') or {}).get('cached_tokens',0)
    if any(type(n)is not int or n<0 for n in (total,output,cached)) or cached>total:raise DeskError('Foundry usage counters rejected.')
    return {'inputTokens':total-cached,'outputTokens':output,'cacheReadInputTokens':cached,'cacheWriteInputTokens':0,'totalTokens':total+output}


def payload(native,deployment,stream):
    if native.get('modelId')!=STRONG:raise DeskError('Only the configured Kimi3.1 logical model is accepted.')
    messages=[];system=native.get('system',[])
    if isinstance(system,str):system=[{'text':system}]
    if system:messages.append({'role':'system','content':'\n'.join(b['text'] for b in system)})
    for message in native['messages']:
        blocks=message['content'];text='\n'.join(b['text'] for b in blocks if 'text' in b)
        if message['role']=='assistant':
            calls=[{'id':b['toolUse']['toolUseId'],'type':'function','function':{'name':b['toolUse']['name'],
                'arguments':json.dumps(b['toolUse']['input'],ensure_ascii=False,allow_nan=False)}} for b in blocks if 'toolUse' in b]
            row={'role':'assistant','content':text or None}
            reasoning=''.join(b.get('reasoningContent',{}).get('reasoningText',{}).get('text','') for b in blocks)
            if reasoning:row['reasoning_content']=reasoning
            if calls:row['tool_calls']=calls
            messages.append(row)
        else:
            for block in blocks:
                if 'toolResult' in block:
                    result=block['toolResult'];messages.append({'role':'tool','tool_call_id':result['toolUseId'],
                        'content':json.dumps(result['content'],ensure_ascii=False,allow_nan=False)})
            if text:messages.append({'role':'user','content':text})
    inference=native.get('inferenceConfig',{});limit=inference.get('maxTokens',1024)
    if type(limit)is not int or not 1<=limit<=2048:raise DeskError('Foundry output guard rejected.')
    result={'model':deployment,'messages':messages,'max_tokens':limit,'stream':stream,'reasoning_effort':'low'}
    if 'temperature' in inference:result['temperature']=inference['temperature']
    if stream:result['stream_options']={'include_usage':True}
    config=native.get('toolConfig',{});tools=config.get('tools',[])
    if tools:
        result['tools']=[{'type':'function','function':{'name':t['toolSpec']['name'],'description':t['toolSpec'].get('description',''),
            'parameters':t['toolSpec']['inputSchema']['json']}} for t in tools]
        choice=config.get('toolChoice',{})
        if 'any' in choice:result['tool_choice']='required'
        elif 'tool' in choice:result['tool_choice']={'type':'function','function':{'name':choice['tool']['name']}}
    output=native.get('outputConfig',{}).get('textFormat')
    if output:
        schema=output.get('structure',{}).get('jsonSchema',{}).get('schema')
        if not schema:raise DeskError('Unsupported Foundry structured-output configuration.')
        if isinstance(schema,str):schema=json.loads(schema)
        result['response_format']={'type':'json_schema','json_schema':{'name':'desk_output','schema':schema,'strict':False}}
    return result


def stop(reason):return {'stop':'end_turn','tool_calls':'tool_use','length':'max_tokens','content_filter':'guardrail_intervened'}.get(reason,'unknown')


class FoundryBackend:
    def __init__(self,settings,*,http=None,credential=None):
        self.endpoint=settings.foundry_endpoint.rstrip('/');self.deployment=settings.foundry_deployment
        parsed=urlsplit(self.endpoint)
        if parsed.scheme!='https' or parsed.hostname!='sugan-desk-ai.services.ai.azure.com' or parsed.path!='/openai/v1' or parsed.query or parsed.fragment or parsed.username:
            raise DeskError('Foundry destination differs from the approved project endpoint.')
        if self.deployment!='sugan-kimi-k31':raise DeskError('Unapproved Foundry deployment.')
        self.route=Route('sugan-foundry-kimi','azure-foundry',STRONG,region='eastus',tariffs=RATES)
        self.http=http or httpx.Client(timeout=httpx.Timeout(120,connect=10),trust_env=False,follow_redirects=False)
        self.owned=http is None;self.credential=credential or ManagedIdentity()
    def close(self):
        if self.owned:self.http.close()
    def request(self,native,stream):
        body=payload(native,self.deployment,stream)
        request=self.http.build_request('POST',self.endpoint+'/chat/completions',headers={'Authorization':'Bearer '+self.credential()},json=body)
        try:response=self.http.send(request,stream=stream)
        except (httpx.ConnectError,httpx.ConnectTimeout):raise NotDispatched('Foundry connection failed before dispatch.') from None
        if response.status_code!=200:
            status=response.status_code;response.close();raise DeskError('Foundry generation rejected with HTTP'+str(status)+'; no retry or fallback.')
        return response
    def converse(self,native):
        response=self.request(native,False)
        try:
            value=response.json();choice=value['choices'][0];message=choice['message'];content=[]
            if message.get('reasoning_content'):content.append({'reasoningContent':{'reasoningText':{'text':message['reasoning_content']}}})
            if message.get('content'):content.append({'text':message['content']})
            for call in message.get('tool_calls',[]):content.append({'toolUse':{'toolUseId':call['id'],'name':call['function']['name'],'input':json.loads(call['function']['arguments'])}})
            return {'output':{'message':{'role':'assistant','content':content}},'stopReason':stop(choice['finish_reason']),
                'usage':tokens(value.get('usage')),'providerMetadata':{'provider':'azure-foundry','model':'Kimi-K3.1-Pro','deployment':self.deployment}}
        finally:response.close()
    def stream(self,native):
        response=self.request(native,True)
        def source():
            started=time.monotonic();size=0;text_index=None;reason_index=None;count=0;calls={};finished=False;metered=False;done=False
            try:
                yield {'messageStart':{'role':'assistant'}}
                for line in response.iter_lines():
                    size+=len(line.encode())
                    if size>4_000_000 or time.monotonic()-started>120:raise DeskError('Foundry stream byte/time checkpoint reached.')
                    if not line.startswith('data:'):continue
                    data=line[5:].strip()
                    if data=='[DONE]':done=True;break
                    value=json.loads(data)
                    for choice in value.get('choices',[]):
                        if choice.get('index',0)!=0:raise DeskError('Multiple Foundry choices rejected.')
                        delta=choice.get('delta') or {}
                        if delta.get('reasoning_content'):
                            if finished:raise DeskError('Foundry reasoning after completion.')
                            if reason_index is None:reason_index=count;count+=1
                            yield {'contentBlockDelta':{'contentBlockIndex':reason_index,'delta':{'reasoningContent':{'text':delta['reasoning_content']}}}}
                        if delta.get('content'):
                            if finished:raise DeskError('Foundry content after completion.')
                            if text_index is None:text_index=count;count+=1
                            yield {'contentBlockDelta':{'contentBlockIndex':text_index,'delta':{'text':delta['content']}}}
                        for call in delta.get('tool_calls',[]):
                            if finished:raise DeskError('Foundry tool after completion.')
                            row=calls.setdefault(call['index'],{'id':'','name':'','arguments':''})
                            row['id']+=call.get('id','');fn=call.get('function') or {};row['name']+=fn.get('name','');row['arguments']+=fn.get('arguments','')
                            if len(row['arguments'].encode())>64000 or len(calls)>32:raise DeskError('Foundry tool argument/count limit exceeded.')
                        reason=choice.get('finish_reason')
                        if reason:
                            if finished:raise DeskError('Duplicate Foundry completion.')
                            for index in sorted(i for i in (reason_index,text_index) if i is not None):yield {'contentBlockStop':{'contentBlockIndex':index}}
                            for key in sorted(calls):
                                call=calls[key];index=count;count+=1
                                yield {'contentBlockStart':{'contentBlockIndex':index,'start':{'toolUse':{'toolUseId':call['id'],'name':call['name']}}}}
                                yield {'contentBlockDelta':{'contentBlockIndex':index,'delta':{'toolUse':{'input':call['arguments']}}}}
                                yield {'contentBlockStop':{'contentBlockIndex':index}}
                            finished=True;yield {'messageStop':{'stopReason':stop(reason)}}
                    if value.get('usage') is not None:
                        if not finished or metered:raise DeskError('Foundry usage ordering rejected.')
                        metered=True;yield {'metadata':{'usage':tokens(value['usage']),'providerMetadata':{'provider':'azure-foundry','model':'Kimi-K3.1-Pro','deployment':self.deployment}}}
                if not(done and finished and metered):raise DeskError('Foundry stream incomplete; draft must not be cached.')
            finally:response.close()
        return source()
