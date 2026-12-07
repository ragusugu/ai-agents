"""Lease-fenced workers. Redis wakes a worker; PostgreSQL decides ownership."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from dataclasses import replace
import threading
import time
import uuid
import redis
from model import DeskError,stream_model
from constants import SYSTEM_PROMPT
from production.contracts import AdmittedChat
from production.gateway_client import GatewayClient
from production.store import Store,Conflict,Cancelled
from identity import Principal,AccessError
from telemetry import isolated_accounting


class Worker:
    def __init__(self,settings,*,store=None,tenant=None,identity=None,plain_chat=False):
        self.settings=settings;self.owned=store is None;self.tenant=tenant
        self.plain_chat=plain_chat  # Explicit integration fixture surface; service entry point uses the guarded agent.
        self.store=store or Store(settings.database_url,worker_dsn=settings.worker_database_url or settings.database_url,
            max_size=settings.database_pool_size,worker_max_size=settings.worker_database_pool_size)
        self.identity=identity or 'sugan-worker-'+uuid.uuid4().hex
        self.wake=redis.Redis.from_url(settings.redis_url,socket_timeout=2,socket_connect_timeout=1)
        self.handlers={'chat':self.chat,'refund':self.refund,'audit':self.audit,'ingest':self.ingest,'extract':self.extract}

    def close(self):
        self.wake.close()
        if self.owned:self.store.close()

    def job_settings(self,p,job):
        if job.get('authority_scope') not in (None,p.authority_key):raise DeskError('Job authority changed or was never bound; no automatic replay.')
        runtime=job.get('runtime') or {}
        if not runtime:
            if self.settings.environment=='local' and self.settings.provider_mode=='scripted':return self.settings
            raise DeskError('An unbound historical/local job cannot invoke a paid provider.')
        if runtime.get('provider_mode')!=self.settings.provider_mode or runtime.get('model')!='us.moonshotai.kimi-k3.1':
            raise DeskError('Job provider/model binding differs from this worker; no substitution allowed.')
        if runtime.get('authority_sha256')!=p.authority_key:raise DeskError('Job authority changed; no automatic replay under another permission/customer scope.')
        from production.releases import Releases
        selected=Releases(self.store,allow_initial=self.settings.environment=='local',namespace=self.settings.release_namespace).resolve(runtime['release'],p.key)
        if runtime.get('policy_sha256')!=selected['policy_sha256']:raise DeskError('Job host policy changed; explicit review required.')
        return replace(self.settings,release=selected['name'],**{k:selected['config'][k] for k in ('prompt_suffix','output_tokens','context_threshold')})

    def refund(self,p,job,lost):
        if lost.is_set():raise Conflict('Worker lease lost.')
        from production.refund import execute
        execute(self.job_settings(p,job),self.store,p,job)

    def audit(self,p,job,lost):
        if lost.is_set():raise Conflict('Worker lease lost.')
        from production.audit import execute
        execute(self.job_settings(p,job),self.store,p,job)

    def ingest(self,p,job,lost):
        if lost.is_set():raise Conflict('Worker lease lost.')
        from production.ingest import execute
        execute(self.job_settings(p,job),self.store,p,job)

    def extract(self,p,job,lost):
        if lost.is_set():raise Conflict('Worker lease lost.')
        from production.extraction import execute
        execute(self.job_settings(p,job),self.store,p,job)

    def chat(self,p,job,lost):
        p.require('chat');payload=AdmittedChat.model_validate(job['payload'])
        settings=self.job_settings(p,job)
        if payload.session_id is None:raise DeskError('Admitted chat session is missing.')
        saved=self.store.session(p,payload.session_id)
        # Production uses C9 compaction/artifacts to bound the model view while
        # preserving every accepted turn in PostgreSQL. Only the explicit
        # plain-chat transport fixture uses a small sliding input window.
        history=list(saved['messages'])
        if self.plain_chat:
            while history and len(str(history).encode('utf-8'))>30000:history=history[2:]
        messages=history+[{'role':'user','content':[{'text':payload.message}]}]
        def emit(text):
            if lost.is_set():raise Conflict('Worker lease lost; draft not accepted.')
            self.store.event(p,str(job['id']),'delta',{'text':text,'draft':True},job['lease_token'])
        with isolated_accounting():
            client=GatewayClient(settings,p,'job:'+str(job['id'])+':chat')
            try:
                if self.plain_chat:
                    text,usage,elapsed,first,attempts,stop=stream_model(client,'us.moonshotai.kimi-k3.1',messages,None,settings.output_tokens,SYSTEM_PROMPT+'\n'+settings.prompt_suffix,on_text=emit)
                else:
                    from production.agent import chat
                    result=chat(settings,self.store,p,job,client,history,emit)
                    if result.get('status')=='waiting_approval':return
                    if not result['accepted']:raise DeskError('Bounded agent rejected its draft: '+result['stop_reason'])
                    text,usage,attempts,stop=result['text'],result['usage'],result['model_attempts_reserved'],'end_turn'
            finally:client.close()
        if lost.is_set():raise Conflict('Worker lease lost; draft not accepted.')
        if stop!='end_turn' or not text.strip():raise DeskError('Incomplete chat response; draft rejected.')
        self.store.finish_chat(p,str(job['id']),payload.session_id,payload.message,text,
            {**saved['state'],'usage':usage,'logical_gateway_attempts':attempts,'mode':settings.provider_mode,'release':settings.release,
                **({k:result[k] for k in ('sandbox_files','sandbox_job') if k in result} if not self.plain_chat else {})},job['lease_token'])

    def run_once(self):
        job=self.store.claim(self.identity,self.settings.lease_seconds,self.tenant)
        if job is None:return False
        try:p=self.store.job_principal(str(job['tenant_id']),job['user_id'])
        except AccessError:
            owner=Principal(user=job['user_id'],tenant=str(job['tenant_id']))
            self.store.finish(owner,str(job['id']),{'accepted':False,'error':'PermissionRevoked'},job['lease_token'],status='failed')
            return True
        if job['cancel_requested']:
            self.store.finish(p,str(job['id']),{'accepted':False,'draft_rejected':True},job['lease_token'],status='cancelled')
            return True
        if job['attempts']>3:
            self.store.finish(p,str(job['id']),{'accepted':False,'error':'WorkerAttemptLimit'},job['lease_token'],status='failed')
            return True
        lost=threading.Event();done=threading.Event()
        def renew():
            while not done.wait(self.settings.lease_seconds/3):
                try:
                    if not self.store.heartbeat(str(job['id']),job['lease_token'],self.settings.lease_seconds):lost.set();return
                except Exception:lost.set();return
        heartbeat=threading.Thread(target=renew,name='sugan-lease-heartbeat',daemon=True);heartbeat.start()
        try:
            # A killed worker must never silently replay an uncertain generation.
            with self.store.tx(p) as c:
                uncertain=c.execute('''SELECT 1 FROM sugan_usage u WHERE u.user_id=%s AND u.request_key LIKE %s
                    AND u.state NOT IN ('not_dispatched') AND (u.state!='settled' OR NOT EXISTS(
                        SELECT 1 FROM sugan_gateway_responses r WHERE r.user_id=u.user_id AND r.request_key=u.request_key)) LIMIT 1''',
                    (p.user,'job:'+str(job['id'])+':%')).fetchone()
            if uncertain:raise DeskError('Prior provider result is uncertain or rejected; automatic generation replay frozen.')
            handler=self.handlers.get(job['kind'])
            if handler is None:raise DeskError('Job handler is not configured.')
            from observability import Session,span,remote_context
            with Session(self.settings.root/'traces'/('job-'+str(job['id'])),batch=True,render=False),span('desk.job',
                    {'desk.job.id':str(job['id']),'desk.task.kind':job['kind']},context=remote_context(job.get('runtime') or {})):
                handler(p,job,lost)
        except Cancelled:
            try:self.store.finish(p,str(job['id']),{'accepted':False,'draft_rejected':True},job['lease_token'],status='cancelled')
            except Conflict:pass
        except Conflict:
            # Stale ownership is not permission to overwrite the new worker's state.
            pass
        except Exception as exc:
            try:self.store.finish(p,str(job['id']),{'accepted':False,'error':type(exc).__name__,
                'message':'Job stopped; any displayed draft is rejected. Inspect the scoped events and usage ledger.'},job['lease_token'],status='failed')
            except Conflict:pass
        finally:
            done.set();heartbeat.join(timeout=2)
        return True

    def run(self,stop):
        def loop():
            while not stop.is_set():
                if self.run_once():continue
                try:self.wake.blpop('sugan:jobs:wakeup',timeout=1)
                except redis.RedisError:stop.wait(.2)
        from observability import Session
        with Session(self.settings.root/'traces'/('worker-'+uuid.uuid4().hex),batch=True,render=False),ThreadPoolExecutor(max_workers=self.settings.worker_concurrency,thread_name_prefix='sugan-job') as pool:
            futures=[pool.submit(loop) for _ in range(self.settings.worker_concurrency)]
            for future in futures:future.result()
