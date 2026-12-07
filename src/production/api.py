"""Stateless authenticated HTTP/SSE admission; PostgreSQL owns long jobs."""
import asyncio
from contextlib import asynccontextmanager
import time
import uuid
import redis
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse,HTMLResponse
from starlette.routing import Route
from identity import Authenticator, AccessError
from observability import Session,span,trace_headers,monitored_route
from production.contracts import Chat, Job, Decision, Feedback, Document, Preference, Refund, AuditRequest, IngestRequest, ExtractRequest
from production.http import body,error,response,sse
from production.store import Store
from production.releases import Releases


def create_app(settings,*,store=None):
    owned=store is None
    store=store or Store(settings.database_url,max_size=settings.database_pool_size)
    auth=Authenticator(store,issuer=settings.issuer,audience=settings.audience,jwks_url=settings.jwks_url,
        local_key=settings.local_auth_key,allow_local=settings.environment=='local')
    wake=redis.Redis.from_url(settings.redis_url,socket_timeout=1,socket_connect_timeout=1)
    releases=Releases(store,allow_initial=settings.environment=='local',namespace=settings.release_namespace)

    @asynccontextmanager
    async def lifespan(app):
        with Session(settings.root/'traces'/('api-'+uuid.uuid4().hex),batch=True,render=False):
            yield
        wake.close()
        if owned:store.close()

    async def call(fn,*args,**kwargs):
        with span('desk.api.'+fn.__name__):
            return await run_in_threadpool(fn,*args,**kwargs)

    async def actor(request):
        return await call(auth.verify,request.headers.get('authorization',''),request.headers.get('x-desk-tenant'))

    def runtime(p):
        selected=releases.resolve('current',p.key)
        return {'release':selected['name'],'policy_sha256':selected['policy_sha256'],
                'provider_mode':settings.provider_mode,'model':selected['config']['model'],'authority_sha256':p.authority_key,
                **trace_headers()}

    def notify():
        try:wake.lpush('sugan:jobs:wakeup','ready');wake.ltrim('sugan:jobs:wakeup',0,9999)
        except redis.RedisError:pass  # Durable queue was already committed; workers also poll it.

    async def accepted_job(request,p,kind,payload):
        key=request.headers.get('idempotency-key')
        if not key:raise AccessError('An explicit Idempotency-Key is required.',400)
        result=await call(store.submit,p,kind,payload,key,runtime=await call(runtime,p))
        await call(notify)
        return result

    def public_job(row):
        return {'job_id':str(row['id']),'kind':row['kind'],'status':row['status'],
            'session_id':row['payload'].get('session_id') if row['kind']=='chat' else None,
            'attempts':row['attempts'],'result':row['result'],'created_at':row['created_at'],'updated_at':row['updated_at']}

    async def health(request):
        def check():
            try:
                with store.pool.connection(timeout=2) as c:c.execute('SELECT 1')
            except Exception:return False,False
            try:cache=bool(wake.ping())
            except redis.RedisError:cache=False
            return True,cache
        ready,cache=await call(check)
        return response({'ready':ready,'component':'sugan-api','durability':'postgres','redis_acceleration':cache},200 if ready else 503)

    async def client_config(request):
        # OAuth client IDs/scopes are public configuration, never credentials.
        return response({'environment':settings.environment,'provider_mode':settings.provider_mode,
            'issuer':settings.issuer,'audience':settings.audience,'public_client_id':settings.public_client_id,
            'scope':settings.api_scope,'model':'Kimi-K3.1-Pro' if settings.provider_mode=='foundry' else 'us.moonshotai.kimi-k3.1',
            'region':'eastus' if settings.provider_mode=='foundry' else 'us-east-1',
            'interactive_login_ready':bool(settings.public_client_id and settings.api_scope)})

    async def me(request):
        try:
            identity,subject=await call(auth.verify_identity,request.headers.get('authorization',''))
            members=await call(store.memberships,identity)
            return response({'identity':identity,'memberships':[{'id':str(r['tenant_id']),
                'name':r['tenant_name'] or str(r['tenant_id']),'customer':r['customer'],'permissions':r['scopes']} for r in members]})
        except Exception as exc:return error(exc)

    async def sessions(request):
        try:
            p=await actor(request);p.require('chat')
            if request.method=='POST':
                value=await body(request)
                if value:raise AccessError('Session identity is server-created; request an empty object.',400)
                row=await call(store.session,p)
            else:row=await call(store.session,p,request.path_params['session'])
            return response({'session_id':str(row['id']),'messages':row['messages']})
        except Exception as exc:return error(exc)

    async def jobs(request):
        try:
            p=await actor(request)
            if request.method=='GET':return response(public_job(await call(store.job,p,request.path_params['job'])))
            value=Job.model_validate(await body(request,limit=16_000_000))
            payload=value.payload
            if value.kind=='chat':
                p.require('chat');chat=Chat.model_validate(payload)
                row=await call(store.submit_chat,p,chat.message,chat.session_id,request.headers.get('idempotency-key'),runtime=await call(runtime,p))
                await call(notify)
                return response(public_job(row),202)
            elif value.kind=='refund':
                p.require('refunds:request');refund=Refund.model_validate(payload)
                p.recipient(refund.recipient)
                if not p.customer or not p.refund_account:raise AccessError('Server-owned refund authority is missing.')
                payload=refund.model_dump()
            elif value.kind=='ingest':
                p.require('documents:write');ingest=IngestRequest.model_validate(payload)
                if ingest.reset:p.require('documents:admin')
                payload=ingest.model_dump()
            elif value.kind=='extract':
                p.require('extraction:run');payload=ExtractRequest.model_validate(payload).model_dump()
            elif value.kind=='audit':
                for scope in ('orders:read','catalog:read','documents:read'):p.require(scope)
                payload=AuditRequest.model_validate(payload).model_dump()
            else:raise AccessError('This job handler is not yet enabled.',400)
            row=await accepted_job(request,p,value.kind,payload)
            return response(public_job(row),202)
        except Exception as exc:return error(exc)

    async def event_response(request,p,job_id,*,cancel_on_disconnect=False):
        await call(store.job,p,job_id)
        try:after=int(request.headers.get('last-event-id',request.query_params.get('after','0')))
        except ValueError:raise AccessError('A nonnegative event ID is required.',400) from None
        if after<0:raise AccessError('A nonnegative event ID is required.',400)
        async def generate():
            nonlocal after
            heartbeat=time.monotonic()
            terminal=False
            try:
                while True:
                    if await request.is_disconnected():return
                    rows=await call(store.events,p,job_id,after)
                    for row in rows:
                        after=row['seq'];yield sse(row['event'],row['data'],after)
                    current=await call(store.job,p,job_id)
                    if current['status'] in {'complete','failed','cancelled','waiting_approval'}:
                        # Re-read to include a final event committed between the two queries.
                        tail=await call(store.events,p,job_id,after)
                        for row in tail:
                            after=row['seq'];yield sse(row['event'],row['data'],after)
                        terminal=True;return
                    if time.monotonic()-heartbeat>=10:
                        yield sse('heartbeat',{'job_id':job_id});heartbeat=time.monotonic()
                    await asyncio.sleep(.1)
            finally:
                if cancel_on_disconnect and not terminal:
                    await asyncio.shield(run_in_threadpool(store.cancel,p,job_id))
        return StreamingResponse(generate(),media_type='text/event-stream',headers={
            'Cache-Control':'no-store','X-Accel-Buffering':'no','X-Desk-Job':job_id})

    async def events(request):
        try:return await event_response(request,await actor(request),request.path_params['job'])
        except Exception as exc:return error(exc)

    async def chat(request):
        try:
            p=await actor(request);p.require('chat')
            value=Chat.model_validate(await body(request))
            row=await call(store.submit_chat,p,value.message,value.session_id,request.headers.get('idempotency-key'),'stream',runtime=await call(runtime,p))
            await call(notify)
            result=await event_response(request,p,str(row['id']),cancel_on_disconnect=True)
            result.headers['X-Desk-Session']=str(row['payload']['session_id'])
            return result
        except Exception as exc:return error(exc)

    async def approvals(request):
        try:
            p=await actor(request);value=Decision.model_validate(await body(request))
            decision=await call(store.approve,p,request.path_params['job'],value.request_id,value.action,value.amount)
            await call(notify)
            return response({'decision':decision,'queued':True})
        except Exception as exc:return error(exc)

    async def feedback(request):
        try:
            p=await actor(request);value=Feedback.model_validate(await body(request))
            return response(await call(store.feedback,p,request.path_params['job'],value.passed,value.reason),202)
        except Exception as exc:return error(exc)

    async def request_status(request):
        try:
            p=await actor(request);key=request.path_params['key']
            if not 1<=len(key)<=128:raise AccessError('Unknown request.',404)
            def find():
                with store.tx(p) as c:row=c.execute('SELECT id FROM sugan_jobs WHERE user_id=%s AND request_key=%s',(p.user,key)).fetchone()
                if not row:raise AccessError('No admitted request found; retry only the exact source with its saved identity.',404)
                return public_job(store.job(p,str(row['id'])))
            return response(await call(find))
        except Exception as exc:return error(exc)

    async def artifact_manifest(request):
        try:
            p=await actor(request);row=await call(store.job,p,request.path_params['job'])
            if row['user_id']!=p.user:raise AccessError('Unknown artifacts.',404)
            return response({'job_id':str(row['id']),'status':row['status'],'records':row['checkpoint'].get('extraction_records',{})})
        except Exception as exc:return error(exc)

    async def artifact(request):
        try:
            p=await actor(request);row=await call(store.job,p,request.path_params['job'])
            # Job ownership and unchanged authority are checked before access.
            # Do not let an operator's read-any permission fetch another user's
            # source emails/artifacts through a guessed handle.
            if row['user_id']!=p.user:raise AccessError('Unknown artifact.',404)
            from production.context import PostgresArtifacts
            def read():
                artifacts=PostgresArtifacts(store,p,str(row['id']),read_only=True)
                return artifacts.read(request.path_params['handle'],int(request.query_params.get('offset','0')))
            return response(await call(read))
        except Exception as exc:return error(exc)

    async def documents(request):
        try:
            p=await actor(request)
            if request.method=='POST':
                p.require('documents:write');value=Document.model_validate(await body(request))
                from naive_rag.local_embeddings import configured_embeddings
                from guardrails.policy import SECRET
                if SECRET.search(value.body):raise AccessError('Credential-like source data rejected.',400)
                # Each admitted document is a bounded complete passage, with
                # the local tokenizer enforcing its actual embedding limit.
                embed=configured_embeddings(offline=True)
                vectors=await call(embed.embed_documents,[value.body])
                return response(await call(store.put_document,p,value.name,value.body,vectors[0]),201)
            return response(await call(store.document,p,request.path_params['document']))
        except Exception as exc:return error(exc)

    async def memory(request):
        try:
            p=await actor(request)
            if request.method=='POST':
                value=Preference.model_validate(await body(request))
                if value.key=='confirmation_channel' and value.value.lower() not in {'email','sms','phone','portal'}:
                    raise AccessError('Use an operational channel name without an address.',400)
                return response({'key':value.key,'preference':await call(store.memory,p,value.key,{'value':value.value,'source':'explicit authenticated preference'})})
            values={}
            for key in ('preferred_courier','confirmation_channel'):values[key]=await call(store.memory,p,key)
            return response({'preferences':values,'authority':'untrusted preferences; not permission'})
        except Exception as exc:return error(exc)

    async def operations(request):
        try:
            p=await actor(request)
            from production.operations import interval,metrics,dashboard,eval_candidates
            start,end=interval(request.query_params.get('start'),request.query_params.get('end'))
            if request.url.path.endswith('/costs'):
                rows=await call(store.costs,p,start,end)
                return response({'tenant':p.tenant,'start_utc':start,'end_utc':end,'priced_usage':rows,
                    'basis':'reported usage pricing, not a provider invoice; held estimates are separate'})
            if request.url.path.endswith('/eval-candidates'):return response(await call(eval_candidates,store,p,start,end))
            value=await call(metrics,store,p,start,end)
            if request.url.path.endswith('/dashboard'):return HTMLResponse(dashboard(value),headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"})
            return response(value)
        except Exception as exc:return error(exc)

    app=Starlette(routes=[monitored_route(r) for r in [Route('/health',health),Route('/v1/client-config',client_config),Route('/v1/me',me),Route('/v1/sessions',sessions,methods=['POST']),
        Route('/v1/sessions/{session}',sessions),Route('/v1/chat',chat,methods=['POST']),
        Route('/v1/jobs',jobs,methods=['POST']),Route('/v1/jobs/{job}',jobs),
        Route('/v1/jobs/{job}/events',events),Route('/v1/jobs/{job}/approvals',approvals,methods=['POST']),
        Route('/v1/jobs/{job}/artifacts/{handle}',artifact),
        Route('/v1/jobs/{job}/artifacts',artifact_manifest),Route('/v1/requests/{key}',request_status),
        Route('/v1/documents',documents,methods=['POST']),Route('/v1/documents/{document}',documents),
        Route('/v1/memory',memory,methods=['GET','POST']),
        Route('/v1/metrics',operations),Route('/v1/dashboard',operations),Route('/v1/costs',operations),Route('/v1/eval-candidates',operations),
        Route('/v1/jobs/{job}/feedback',feedback,methods=['POST'])]],lifespan=lifespan)
    app.state.store=store
    return app
