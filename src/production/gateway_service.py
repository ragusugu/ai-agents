"""Authenticated internal native gateway, separate from API/tool credentials."""
from contextlib import asynccontextmanager
from pathlib import Path
import uuid
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse
from starlette.routing import Route
from gateway import Gateway, GatewayRequest
from identity import verify_service
from observability import Session, span,tracer,remote_context,monitored_route
from opentelemetry import trace
from opentelemetry.trace import Status,StatusCode
from production.http import body, error, response, sse
from production.providers import backends as configured_backends
from production.store import Store
from production.releases import Releases


def create_app(settings, *, store=None, backends=None, profiles=None):
    owned = store is None
    owned_backends=backends is None
    store = store or Store(settings.gateway_database_url or settings.database_url,max_size=settings.database_pool_size)
    if backends is None: backends, profiles = configured_backends(settings)
    gateway = Gateway(store, backends, profiles=profiles)
    releases=Releases(store,allow_initial=settings.environment=='local',namespace=settings.release_namespace)

    def selected_gateway(principal,value):
        release=releases.resolve(value.release,principal.key)
        return Gateway(store,backends,profiles=profiles,release=release['name'])

    @asynccontextmanager
    async def lifespan(app):
        with Session(settings.root/'traces'/('gateway-'+uuid.uuid4().hex),batch=True,render=False):
            yield
        if owned: store.close()
        if owned_backends:
            for backend in backends.values():
                close=getattr(backend,'close',None)
                if close:close()

    async def authenticate(request):
        return await run_in_threadpool(verify_service, request.headers.get('authorization', ''),
            settings.internal_public_key, store, 'sugan-gateway', 'inference')

    async def converse(request):
        try:
            principal = await authenticate(request)
            value = GatewayRequest.model_validate(await body(request,limit=270000))
            selected=await run_in_threadpool(selected_gateway,principal,value)
            result = await run_in_threadpool(selected.converse, principal, value)
            return response(result)
        except Exception as exc: return error(exc)

    async def stream(request):
        try:
            principal = await authenticate(request)
            value = GatewayRequest.model_validate(await body(request))
            selected=await run_in_threadpool(selected_gateway,principal,value)
        except Exception as exc: return error(exc)

        def generate():
            current=tracer().start_span('desk.gateway.stream',context=remote_context(request.headers))
            source = selected.stream(principal, value)
            try:
                while True:
                    # Starlette may advance a sync generator on different pool
                    # threads. Never carry a ContextVar token across a yield.
                    with trace.use_span(current,end_on_exit=False,record_exception=False,set_status_on_exception=False):
                        try:event=next(source)
                        except StopIteration:break
                    yield sse('native',event)
                yield sse('end', {'validated': True})
            except Exception as exc:
                current.set_attribute('error.type',type(exc).__name__)
                current.set_status(Status(StatusCode.ERROR))
                yield sse('error', {'code': type(exc).__name__, 'message': 'Gateway response rejected; inspect its usage receipt.'})
            finally:
                try:source.close()
                finally:current.end()
        return StreamingResponse(generate(), media_type='text/event-stream',
            headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})

    async def health(request): return response({'ready': True, 'component': 'sugan-gateway'})
    app = Starlette(routes=[monitored_route(r) for r in [Route('/health', health), Route('/v1/converse', converse, methods=['POST']),
                           Route('/v1/converse-stream', stream, methods=['POST'])]], lifespan=lifespan)
    app.state.gateway = gateway
    return app
