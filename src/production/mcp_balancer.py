"""Bounded stateless read MCP balancing; never retry an ambiguous response."""
import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
import httpx
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route
from production.http import body, response, error
from model import DeskError


def create_app(targets):
    targets=tuple(targets)
    if not 2<=len(targets)<=4 or len(set(targets))!=len(targets):raise DeskError('Configure two to four distinct read MCP replicas.')
    for target in targets:
        u=urlsplit(target)
        if not u.hostname or u.username or u.password or u.query or u.fragment or u.path.rstrip('/')!='/mcp' or (
            u.scheme!='https' and not(u.scheme=='http' and u.hostname in {'127.0.0.1','localhost','::1'})):
            raise DeskError('MCP replica destination rejected.')
    client=httpx.AsyncClient(timeout=httpx.Timeout(20,connect=2),follow_redirects=False,trust_env=False)
    counts=[0]*len(targets);index=0;lock=asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        yield
        await client.aclose()

    async def forward(request):
        nonlocal index
        try:
            if not request.headers.get('authorization','').startswith('Bearer '):return response({'error':'Unauthorized'},401)
            payload=await body(request)
            async with lock:start=index;index=(index+1)%len(targets)
            headers={key:request.headers[key] for key in ['authorization','accept','content-type','mcp-protocol-version','mcp-session-id','mcp-method','mcp-name','traceparent','tracestate'] if key in request.headers}
            for n in range(len(targets)):
                position=(start+n)%len(targets)
                try:
                    # Only failure to establish a connection permits the next
                    # read replica. Timeout/partial responses are not replayed.
                    async with client.stream('POST',targets[position],json=payload,headers=headers) as upstream:
                        chunks=[];size=0
                        async for chunk in upstream.aiter_bytes():
                            size+=len(chunk)
                            if size>2_000_000:raise DeskError('MCP replica response exceeds its byte limit.')
                            chunks.append(chunk)
                        counts[position]+=1
                        allowed={k:v for k,v in upstream.headers.items() if k.lower() in {'content-type','mcp-protocol-version','www-authenticate'}}
                        return Response(b''.join(chunks),status_code=upstream.status_code,headers=allowed)
                except httpx.ConnectError:
                    if n==len(targets)-1:raise DeskError('No configured MCP read replica is reachable.') from None
            raise DeskError('No MCP response.')
        except Exception as exc:return error(exc)

    async def health(request):return response({'component':'sugan-read-balancer','requests_by_replica':list(counts)})
    app=Starlette(routes=[Route('/mcp',forward,methods=['POST']),Route('/health',health)],lifespan=lifespan)
    app.state.counts=counts
    return app
