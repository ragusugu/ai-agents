"""Kimi-only task routing, durable usage/cache and bounded pre-token fallback."""
from dataclasses import dataclass
from decimal import Decimal
import json,threading,time
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from agent_loop.limits import price_charge
from guardrails.policy import reject_secrets
from identity import AccessError
from model import DeskError
from production.store import digest,Conflict
from production.protocol import StreamProtocol,validate_message
from agent_loop.limits import usage_charge

STRONG='us.moonshotai.kimi-k3.1'
CHEAP='moonshotai.kimi-k2.5'
RATES_STRONG={k:Decimal(v) for k,v in {'inputTokens':'4.40','outputTokens':'22','cacheReadInputTokens':'.22','cacheWriteInputTokens':'5.50'}.items()}
RATES_CHEAP={k:Decimal(v) for k,v in {'inputTokens':'.60','outputTokens':'3','cacheReadInputTokens':'.60','cacheWriteInputTokens':'.75'}.items()}

class GatewayRequest(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    request_id:str=Field(min_length=1,max_length=120,pattern=r'^[A-Za-z0-9:._-]+$')
    purpose:Literal['chat','classify','extract','plan','eval']='chat'
    payload:dict
    release:str='current'

@dataclass(frozen=True)
class Route:
    name:str
    provider:str
    model:str
    region:str='us-east-1'
    scripted:bool=False
    tariffs:dict|None=None
    def __post_init__(self):
        if self.model not in {STRONG,CHEAP}:raise DeskError('Gateway accepts only the approved Kimi model IDs.')
        if self.provider not in {'bedrock','scripted','azure-foundry'}:raise DeskError('Unapproved serving provider.')
    @property
    def prices(self):return {k:Decimal(v) for k,v in self.tariffs.items()} if self.tariffs else RATES_CHEAP if self.model==CHEAP else RATES_STRONG

class NotDispatched(DeskError):pass
class ProviderUnavailable(DeskError):pass

class Gateway:
    def __init__(self,store,backends,*,profiles=None,release='sugan-initial',redis_client=None):
        self.store=store;self.backends=backends;self.profiles=profiles or {'chat':['strong'],'plan':['strong'],'eval':['strong'],'classify':['cheap','strong'],'extract':['cheap','strong']}
        self.release=release;self.redis=redis_client
    def prepare(self,p,request):
        permission={'chat':'chat','classify':'jobs:create','extract':'jobs:create','plan':'jobs:create','eval':'eval:run'}[request.purpose]
        p.require(permission);payload=dict(request.payload)
        allowed={'modelId','messages','system','toolConfig','inferenceConfig','outputConfig','additionalModelRequestFields'}
        if payload.keys()-allowed:raise DeskError('Gateway payload contains an unsupported field.')
        reject_secrets(payload)
        output=payload.get('inferenceConfig',{}).get('maxTokens',1024)
        if type(output) is not int or not 1<=output<=2048:raise DeskError('Output reservation must be1..2048tokens.')
        # The shared email extractor accepts100k UTF-8 source bytes and includes
        # its authoritative schema/policy and bounded repair/verification data.
        # Ordinary chat keeps the smaller guard; monetary reservations still
        # cover the actual serialized payload before either route dispatches.
        input_limit=256000 if request.purpose=='extract' else 64000
        if len(json.dumps(payload,ensure_ascii=False).encode())>input_limit:raise DeskError('Gateway input limit exceeded.')
        if request.release not in {'current',self.release}:raise Conflict('Release changed; explicit request version required.')
        return payload,digest({'payload':payload,'purpose':request.purpose,'release':self.release,'authority':p.authority_key})
    @staticmethod
    def upper(payload,route):
        prices=route.prices
        return (Decimal(len(json.dumps(payload,ensure_ascii=False).encode())+2048)*max(prices[k] for k in ['inputTokens','cacheReadInputTokens','cacheWriteInputTokens'])+Decimal(payload.get('inferenceConfig',{}).get('maxTokens',1024))*prices['outputTokens'])/Decimal(1000000)
    @staticmethod
    def _cache_response(response):
        value=json.loads(json.dumps(response));value['usage']={k:0 for k in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens','totalTokens']}
        value['desk']={**value.get('desk',{}),'cache_hit':True,'provider_requests':0,'reported_cost_usd':'0'};return value
    def converse(self,p,request):
        payload,fingerprint=self.prepare(p,request)
        cached=self.store.cache(p,request.request_id,fingerprint)
        if cached:return self._cache_response(cached)
        attempted=[]
        for name in self.profiles[request.purpose]:
            backend=self.backends[name];route=backend.route;call={**payload,'modelId':route.model}
            identifier=self.store.reserve(p,request.request_id,route.name,route.model,request.purpose,self.upper(call,route))
            started=time.perf_counter()
            try:response=backend.converse(call)
            except NotDispatched:
                self.store.uncertain(p,identifier,'NotDispatched',known_not_dispatched=True);attempted.append(route.name);continue
            except BaseException as exc:
                self.store.uncertain(p,identifier,type(exc).__name__);raise ProviderUnavailable('Provider outcome uncertain; no automatic alternate generation.') from exc
            usage=response.get('usage',{})
            if route.model==CHEAP and any(usage.get(k,0) for k in ['cacheReadInputTokens','cacheWriteInputTokens']):
                self.store.uncertain(p,identifier,'UnverifiedCachePricing');raise ProviderUnavailable('Unexpected cache pricing; reservation held.')
            try:
                usage_charge(usage)
                cost=Decimal(0) if route.scripted else price_charge(usage,route.prices)
            except (DeskError,TypeError,ValueError):
                self.store.uncertain(p,identifier,'InvalidUsage')
                raise ProviderUnavailable('Provider usage invalid; reservation held.') from None
            response={**response,'desk':{'provider':route.name,'model':route.model,'mode':'scripted' if route.scripted else 'actual Kimi','provider_requests':0 if route.scripted else 1,
                'reported_cost_usd':str(cost),'cache_hit':False,'release':self.release,'latency_s':time.perf_counter()-started,'safe_predispatch_fallbacks':attempted}}
            self.store.settle(p,identifier,usage,cost,{'release':self.release,'mode':response['desk']['mode']})
            validate_message(response.get('output',{}).get('message'),response.get('stopReason'))
            self.store.cache(p,request.request_id,fingerprint,response)
            return response
        raise ProviderUnavailable('All approved routes unavailable before dispatch; no response invented.')
    def stream(self,p,request):
        payload,fingerprint=self.prepare(p,request)
        cached=self.store.cache(p,request.request_id,fingerprint)
        if cached:
            for event in cached['events']:
                event=json.loads(json.dumps(event))
                if 'metadata' in event:
                    event['metadata']['usage']={k:0 for k in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens','totalTokens']}
                    event['metadata']['desk']={'cache_hit':True,'provider_requests':0,'reported_cost_usd':'0','model':cached['model'],'release':self.release}
                yield event
            return
        for name in self.profiles[request.purpose]:
            backend=self.backends[name];route=backend.route;call={**payload,'modelId':route.model};identifier=self.store.reserve(p,request.request_id,route.name,route.model,request.purpose,self.upper(call,route))
            source=None;settled=False;events=[];usage=None
            protocol=StreamProtocol();invalid=None;size=0;started=time.monotonic()
            try:
                try:source=backend.stream(call)
                except NotDispatched:
                    self.store.uncertain(p,identifier,'NotDispatched',known_not_dispatched=True);continue
                for event in source:
                    size+=len(json.dumps(event,ensure_ascii=False,allow_nan=False).encode('utf-8'))
                    if size>2_000_000 or time.monotonic()-started>120:
                        raise ProviderUnavailable('Gateway stream size/time limit exceeded.')
                    try:protocol.observe(event)
                    except DeskError as exc:
                        if invalid is None:invalid=exc
                    if 'metadata' in event:
                        if settled:
                            invalid=invalid or DeskError('Duplicate gateway usage metadata.')
                            continue
                        usage=event['metadata'].get('usage',{})
                        usage_charge(usage)
                        if route.model==CHEAP and any(usage.get(k,0) for k in ['cacheReadInputTokens','cacheWriteInputTokens']):raise ProviderUnavailable('Unverified cache pricing.')
                        cost=Decimal(0) if route.scripted else price_charge(usage,route.prices)
                        event={**event,'metadata':{**event['metadata'],'desk':{'cache_hit':False,'provider_requests':0 if route.scripted else 1,'reported_cost_usd':str(cost),
                            'model':route.model,'provider':route.name,'mode':'scripted' if route.scripted else 'actual Kimi','release':self.release}}}
                        events.append(event)
                        self.store.settle(p,identifier,usage,cost,{'release':self.release})
                        settled=True
                    else:events.append(event)
                    yield event
                if not settled:raise ProviderUnavailable('Stream ended without usage; reservation held.')
                if invalid is not None:raise invalid
                protocol.finish()
                self.store.cache(p,request.request_id,fingerprint,{'events':events,'model':route.model})
                return
            except GeneratorExit:
                if not settled:self.store.uncertain(p,identifier,'ClientDisconnected')
                raise
            except BaseException as exc:
                if not settled:self.store.uncertain(p,identifier,type(exc).__name__)
                raise
            finally:
                if source is not None and hasattr(source,'close'):
                    try:source.close()
                    except Exception:pass  # Cleanup cannot erase billed/validated output or trigger replay.
        raise ProviderUnavailable('All approved streaming routes unavailable before dispatch.')

class ScriptedBackend:
    """Immediate portable fixture, never a live model-quality claim."""
    def __init__(self,name='sugan-fixture',model=STRONG):self.route=Route(name,'scripted',model,scripted=True);self.calls=0;self.available=True
    def converse(self,payload):
        if not self.available:raise NotDispatched('Controlled fixture route is stopped.')
        self.calls+=1
        messages=payload.get('messages',[]);last=messages[-1] if messages else {};content=last.get('content',[])
        tools={t['toolSpec']['name'] for t in payload.get('toolConfig',{}).get('tools',[])}
        user=' '.join(x.get('text','') for x in content)
        import re
        order=re.search(r'\bMS-\d{5}\b',user)
        original=' '.join(x.get('text','') for message in messages if message.get('role')=='user' for x in message.get('content',[]))
        order=re.search(r'\bMS-\d{5}\b',original)
        read=next((name for name in sorted(tools) if name=='get_order' or name.endswith('__get_order')),None)
        native=next((x['toolResult'] for x in content if 'toolResult' in x),None)
        search_result=bool(native and any('matches' in x.get('json',{}).get('data',{}) for x in native.get('content',[])))
        if order and read and (user or search_result):
            response=[{'toolUse':{'toolUseId':'sugan-call-'+digest(original+str(len(messages)))[:16],'name':read,'input':{'order_id':order[0]}}}];stop='tool_use'
        elif order and user and 'context_search' in tools:
            response=[{'toolUse':{'toolUseId':'sugan-search-'+digest(original)[:16],'name':'context_search','input':{'query':'get_order'}}}];stop='tool_use'
        elif any('toolResult' in x for x in content):
            native=next(x['toolResult'] for x in content if 'toolResult' in x);data=native['content'][0].get('json',{}).get('data',{})
            raw=native['content'][0].get('json',{})
            if 'structuredContent' in data:data=data['structuredContent'].get('data',{})
            order_data=data.get('order',{});text='Order '+str(order_data.get('order_id','unknown'))+' is recorded as '+str(order_data.get('status','unknown'))+'. No real payment or email sent.'
            response=[{'text':text}];stop='end_turn'
        else:response=[{'text':'Scripted local service reply. No real payment or email sent.'}];stop='end_turn'
        return {'output':{'message':{'role':'assistant','content':response}},'stopReason':stop,'usage':{'inputTokens':0,'outputTokens':0,'totalTokens':0}}
    def stream(self,payload):
        from evaluation.offline import native_events
        value=self.converse(payload);content=value['output']['message']['content'][0]
        if 'toolUse' in content:
            tool=content['toolUse'];events=list(native_events(call={'name':tool['name'],'input':tool['input']}))
            for event in events:
                if 'contentBlockStart' in event:event['contentBlockStart']['start']['toolUse']['toolUseId']=tool['toolUseId']
            return iter(events)
        return iter(native_events(content['text']))
