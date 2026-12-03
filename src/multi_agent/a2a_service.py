"""Official A2A1.0 SDK, owned loopback HTTP service and authenticated client."""
import asyncio
import os
# Use explicit project spans in C13; disable SDK1.4 deprecated legacy auto tracing.
os.environ.setdefault("OTEL_INSTRUMENTATION_A2A_SDK_ENABLED", "false")
from contextlib import contextmanager
import json
import secrets
import socket
import threading
import time
import uuid
import httpx
import uvicorn
from starlette.applications import Starlette
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.server.routes import create_jsonrpc_routes,create_agent_card_routes
from a2a.client import ClientFactory,ClientConfig
from a2a.types.a2a_pb2 import AgentCard,AgentCapabilities,AgentSkill,AgentInterface,Message,Part,Role,SendMessageRequest
from a2a.helpers.proto_helpers import get_message_text
from model import DeskError
from observability import span
from opentelemetry import propagate


class PricingExecutor(AgentExecutor):
    def __init__(self,execute):self.execute_job=execute

    async def execute(self,context,event_queue):
        value=context.get_user_input()
        if len(value.encode('utf-8'))>2048:raise DeskError('A2A handle request too large.')
        job=json.loads(value)
        if set(job)!={'handle','sha256'}:raise DeskError('A2A pricing accepts only a bound artefact handle/hash.')
        result=await asyncio.to_thread(self.execute_job,job)
        raw=json.dumps(result,ensure_ascii=False)
        if len(raw.encode('utf-8'))>16000:raise DeskError('A2A compact report limit exceeded.')
        await event_queue.enqueue_event(Message(message_id=uuid.uuid4().hex,role=Role.ROLE_AGENT,parts=[Part(text=raw)]))

    async def cancel(self,context,event_queue):
        raise DeskError('Immediate bounded pricing jobs cannot be cancelled after their local execution.')


class Auth:
    def __init__(self,app,token):self.app=app;self.token=token
    async def __call__(self,scope,receive,send):
        if scope['type']=='http':
            headers=dict(scope.get('headers',[]))
            if not secrets.compare_digest(headers.get(b'authorization',b''),('Bearer '+self.token).encode()):
                await send({'type':'http.response.start','status':401,'headers':[]})
                await send({'type':'http.response.body','body':b'Unauthorized'})
                return
        if scope['type']=='http':
            carrier={k.decode():v.decode()for k,v in scope.get('headers',[])}
            with span('invoke_agent a2a-pricing',{'gen_ai.operation.name':'invoke_agent','gen_ai.agent.name':'pricing-a2a'},context=propagate.extract(carrier)):
                await self.app(scope,receive,send)
        else:await self.app(scope,receive,send)


class PricingService:
    def __init__(self,execute):self.execute=execute;self.token=secrets.token_urlsafe(32);self.requests=0

    def __enter__(self):
        self.socket=socket.socket();self.socket.bind(('127.0.0.1',0));self.socket.listen(32)
        self.url=f'http://127.0.0.1:{self.socket.getsockname()[1]}'
        card=AgentCard(name='Desk pricing auditor',description='Read-only bounded synthetic pricing batch auditor',version='1.0.0',
            supported_interfaces=[AgentInterface(url=self.url+'/a2a',protocol_binding='JSONRPC',protocol_version='1.0')],
            capabilities=AgentCapabilities(streaming=False,push_notifications=False),default_input_modes=['text/plain'],default_output_modes=['text/plain'],
            skills=[AgentSkill(id='audit-pricing',name='Audit pricing',description='Compare assigned base unit prices with catalog; no write tools',tags=['pricing','read-only'])])
        def execute(job):self.requests+=1;return self.execute(job)
        handler=DefaultRequestHandler(PricingExecutor(execute),InMemoryTaskStore(),card)
        app=Starlette(routes=create_agent_card_routes(card)+create_jsonrpc_routes(handler,'/a2a'))
        self.server=uvicorn.Server(uvicorn.Config(Auth(app,self.token),log_level='error',access_log=False,lifespan='off'))
        self.thread=threading.Thread(target=lambda:self.server.run(sockets=[self.socket]),daemon=True)
        self.thread.start();deadline=time.monotonic()+10
        while not self.server.started and self.thread.is_alive() and time.monotonic()<deadline:time.sleep(.01)
        if not self.server.started:
            self.server.should_exit=True;self.thread.join(timeout=3);self.socket.close()
            raise DeskError('Owned A2A service failed startup.')
        return self

    def call(self,job):
        return asyncio.run(self._call(job))

    async def _call(self,job):
        headers={'Authorization':'Bearer '+self.token};propagate.inject(headers)
        async with httpx.AsyncClient(headers=headers,timeout=75,trust_env=False) as http:
            factory=ClientFactory(ClientConfig(streaming=False,httpx_client=http))
            client=await factory.create_from_url(self.url)
            try:
                request=SendMessageRequest(message=Message(message_id=uuid.uuid4().hex,role=Role.ROLE_USER,parts=[Part(text=json.dumps(job))]))
                async for event in client.send_message(request):
                    if event.HasField('message'):
                        text=get_message_text(event.message)
                        if len(text.encode('utf-8'))>16000:raise DeskError('A2A response too large.')
                        return json.loads(text)
                raise DeskError('A2A returned no compact pricing report.')
            finally:await client.close()

    def __exit__(self,*exc):
        self.server.should_exit=True;self.thread.join(timeout=10);self.socket.close()
        if self.thread.is_alive():raise DeskError('Owned A2A service cleanup did not complete.')
