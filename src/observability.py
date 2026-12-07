"""Opt-in OTel GenAI spans; no prompts, tool bodies, secrets or private reasoning."""
from contextlib import contextmanager
from decimal import Decimal
from functools import wraps
import threading
from urllib.parse import urlsplit
from opentelemetry import trace,propagate
from opentelemetry.trace import Status,StatusCode,SpanKind
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import SimpleSpanProcessor,BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from trace_backend import TraceBackend

_provider=None
_lock=threading.RLock()
_backend=None
_users=0


def tracer():return _provider.get_tracer('desk','13')if _provider else trace.get_tracer('desk')


@contextmanager
def span(name,attributes=None,*,context=None,kind=SpanKind.INTERNAL):
    with tracer().start_as_current_span(name,attributes=attributes or{},context=context,kind=kind,record_exception=False,set_status_on_exception=False)as s:
        try:yield s
        except BaseException as exc:
            if type(exc).__name__=='GraphInterrupt':s.set_attribute('desk.approval.status','pending')
            else:s.set_attribute('error.type',type(exc).__name__);s.set_status(Status(StatusCode.ERROR))
            raise


def traced(name,attributes=None):
    def decorate(fn):
        @wraps(fn)
        def wrapper(*args,**kwargs):
            attrs=attributes(*args,**kwargs)if callable(attributes)else attributes
            with span(name,attrs):return fn(*args,**kwargs)
        return wrapper
    return decorate


def usage_attributes(s,usage):
    if not isinstance(usage,dict)or not {'inputTokens','outputTokens'}<=usage.keys():
        s.set_attribute('desk.usage.incomplete',True);return
    keys={'inputTokens':'input_tokens','outputTokens':'output_tokens','cacheReadInputTokens':'cache_read.input_tokens','cacheWriteInputTokens':'cache_creation.input_tokens'}
    for key,name in keys.items():s.set_attribute('gen_ai.usage.'+name,usage.get(key,0))
    cost=sum((Decimal(usage.get(k,0))*v for k,v in {'inputTokens':Decimal('4.4'),'outputTokens':Decimal('22'),'cacheReadInputTokens':Decimal('.22'),'cacheWriteInputTokens':Decimal('5.5')}.items()),Decimal(0))/Decimal(1000000)
    s.set_attribute('desk.cost.usd',str(cost))


class Stream:
    def __init__(self,original,s):self.original=original;self.span=s;self.closed=False;self.ended=False;self.usage=False
    def __iter__(self):
        try:
            with trace.use_span(self.span,end_on_exit=False,record_exception=False,set_status_on_exception=False):
                for event in self.original:
                    if 'metadata'in event:
                        usage_attributes(self.span,event['metadata'].get('usage'));self.usage=True
                    yield event
        except BaseException as exc:
            self.span.set_attribute('error.type',type(exc).__name__);self.span.set_status(Status(StatusCode.ERROR));raise
        finally:self.end()
    def end(self):
        if not self.ended:
            if not self.usage:self.span.set_attribute('desk.usage.incomplete',True)
            self.span.end();self.ended=True
    def close(self):
        if self.closed:return
        self.closed=True
        try:
            if hasattr(self.original,'close'):self.original.close()
        finally:self.end()


class Client:
    def __init__(self,client):self.original=client
    def __getattr__(self,name):return getattr(self.original,name)
    def attributes(self,payload):
        result={'gen_ai.operation.name':'chat','gen_ai.provider.name':'aws.bedrock','gen_ai.request.model':payload.get('modelId','unknown')}
        endpoint=getattr(getattr(self.original,'meta',None),'endpoint_url',None)
        if isinstance(endpoint,str):result['server.address']=urlsplit(endpoint).hostname or'unknown'
        return result
    def converse(self,**payload):
        from guardrails.policy import reject_secrets
        reject_secrets(payload)
        if _provider is None:return self.original.converse(**payload)
        with span('chat '+payload.get('modelId','unknown'),self.attributes(payload),kind=SpanKind.CLIENT)as s:
            result=self.original.converse(**payload);usage_attributes(s,result.get('usage'));return result
    def converse_stream(self,**payload):
        from guardrails.policy import reject_secrets
        reject_secrets(payload)
        if _provider is None:return self.original.converse_stream(**payload)
        s=tracer().start_span('chat '+payload.get('modelId','unknown'),attributes=self.attributes(payload),kind=SpanKind.CLIENT)
        try:
            with trace.use_span(s,end_on_exit=False,record_exception=False,set_status_on_exception=False):
                result=self.original.converse_stream(**payload)
                source=result['stream']
        except BaseException as exc:
            s.set_attribute('error.type',type(exc).__name__);s.set_status(Status(StatusCode.ERROR));s.end();raise
        return {**result,'stream':Stream(source,s)}


def instrument_client(client):return client if isinstance(client,Client)else Client(client)


def trace_headers():
    """Propagate correlation only; never baggage or identity claims."""
    carrier={};propagate.inject(carrier)
    return {k:v for k,v in carrier.items() if k=='traceparent'}


def remote_context(headers):
    value=headers.get('traceparent','')
    return propagate.extract({'traceparent':value})


def monitored_route(route):
    """Trace endpoint admission without buffering an SSE response body."""
    original=route.endpoint
    @wraps(original)
    async def endpoint(request):
        with span('desk.http',{'desk.operation.name':original.__name__},context=remote_context(request.headers),kind=SpanKind.SERVER):
            return await original(request)
    # Rebuild through Starlette's public constructor so its ASGI adapter wraps
    # the monitored endpoint; changing endpoint alone would not update app.
    from starlette.routing import Route
    return Route(route.path,endpoint,methods=route.methods,name=route.name,include_in_schema=route.include_in_schema)


class Session:
    def __init__(self,root,*,batch=False,render=True):self.requested_root=root;self.batch=batch;self.render=render
    def __enter__(self):
        global _provider,_backend,_users
        with _lock:
            if _provider is None:
                self.backend=TraceBackend(self.requested_root)
                self.backend.__enter__()
                try:
                    self.provider=TracerProvider(resource=Resource.create({'service.name':'desk','service.version':'ch13'}))
                    exporter=OTLPSpanExporter(endpoint=self.backend.endpoint,timeout=5)
                    processor=BatchSpanProcessor(exporter,max_queue_size=8192,max_export_batch_size=256,schedule_delay_millis=200) if self.batch else SimpleSpanProcessor(exporter)
                    self.provider.add_span_processor(processor)
                    _provider=self.provider;_backend=self.backend
                except BaseException:
                    self.backend.__exit__(None,None,None)
                    raise
            else:self.provider=_provider;self.backend=_backend
            _users+=1
        return self
    def __exit__(self,*args):
        global _provider,_backend,_users
        with _lock:
            _users-=1;last=_users==0
            if last:_provider=None;_backend=None
        if last or self.render:self.provider.force_flush()
        if last:
            try:self.provider.shutdown()
            finally:self.backend.__exit__(*args)
        elif self.render:self.backend.render()


def sessioned(operation):
    """Default tracing at public Desk entry points; nested workflows share it."""
    def decorate(fn):
        @wraps(fn)
        def wrapper(*args,**kwargs):
            from pathlib import Path
            import uuid
            import os
            root=Path(os.environ.get('DESK_TRACE_ROOT') or Path(__file__).resolve().parents[1]/'.desk/traces')/uuid.uuid4().hex
            with Session(root),span('desk.operation',{'desk.operation.name':operation}):
                return fn(*args,**kwargs)
        return wrapper
    return decorate
