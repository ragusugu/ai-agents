"""Tenant-scoped PostgreSQL authority for sessions, data, jobs, effects and spend."""
from contextlib import contextmanager
from datetime import datetime,timezone
from decimal import Decimal
import hashlib,json,uuid
from pathlib import Path
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from identity import Principal,AccessError
from model import DeskError

class Conflict(DeskError):pass
class Cancelled(DeskError):pass

def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),default=str)
def digest(value):return hashlib.sha256(encoded(value).encode()).hexdigest()
def j(value):return Jsonb(value,dumps=encoded)
def uid(value):return str(uuid.UUID(str(value)))


def accepted_messages(previous,question,answer):
    from session import _validate_session
    messages=previous+[{'role':'user','content':[{'text':question}]},{'role':'assistant','content':[{'text':answer}]}]
    _validate_session({'messages':messages,'model':'service-kimi','total_in':0,'total_out':0})
    if len(encoded(messages).encode('utf-8'))>1_000_000:
        raise DeskError('Conversation storage budget reached; previous accepted history is preserved. Start a new session.')
    return messages

class Store:
    def __init__(self,dsn,*,worker_dsn=None,max_size=20,worker_max_size=8):
        if type(max_size)is not int or not 1<=max_size<=20 or type(worker_max_size)is not int or not 1<=worker_max_size<=8:
            raise ValueError('Database pool bounds rejected.')
        self.pool=ConnectionPool(dsn,min_size=1,max_size=max_size,kwargs={'autocommit':True,'row_factory':dict_row},open=True)
        self.worker_pool=ConnectionPool(worker_dsn,min_size=1,max_size=worker_max_size,kwargs={'autocommit':True,'row_factory':dict_row},open=True) if worker_dsn else None
        self.pool.wait(timeout=15)
    def close(self):
        self.pool.close()
        if self.worker_pool:self.worker_pool.close()
    @contextmanager
    def tx(self,p,*,repeatable_read=False,read_only=False):
        with self.pool.connection() as c,c.transaction():
            if repeatable_read:c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            if read_only:c.execute('SET TRANSACTION READ ONLY')
            c.execute("SELECT set_config('sugan.tenant_id',%s,true),set_config('sugan.user_id',%s,true)",(p.tenant,p.user))
            yield c
    @contextmanager
    def worker_tx(self,tenant=None,user=None):
        if not self.worker_pool:raise AccessError('Worker storage credential unavailable.')
        with self.worker_pool.connection() as c,c.transaction():
            if tenant:c.execute("SELECT set_config('sugan.tenant_id',%s,true),set_config('sugan.user_id',%s,true)",(str(tenant),user or 'worker'))
            yield c
    def membership(self,user,tenant=None):
        if tenant:uid(tenant)
        with self.pool.connection() as c,c.transaction():
            c.execute("SELECT set_config('sugan.user_id',%s,true)",(user,))
            rows=c.execute('SELECT * FROM sugan_memberships WHERE user_id=%s AND active AND (%s::uuid IS NULL OR tenant_id=%s::uuid)',(user,tenant,tenant)).fetchall()
        if len(rows)!=1:raise AccessError('A unique authorized tenant membership is required.',401)
        return rows[0]
    def memberships(self,user):
        with self.pool.connection() as c,c.transaction():
            c.execute("SELECT set_config('sugan.user_id',%s,true)",(user,))
            return c.execute('SELECT tenant_id,tenant_name,customer,scopes FROM sugan_memberships WHERE user_id=%s AND active ORDER BY tenant_id',(user,)).fetchall()
    def job_principal(self,tenant,user):
        with self.worker_tx(tenant,user) as c:member=c.execute('SELECT * FROM sugan_memberships WHERE tenant_id=%s AND user_id=%s AND active',(tenant,user)).fetchone()
        if not member:raise AccessError('Job owner permission was revoked.')
        return Principal(user=user,tenant=str(tenant),customer=member.get('customer'),refund_account=member.get('refund_account'),recipients=tuple(member['recipients']),domains=tuple(member['domains']),scopes=frozenset(member['scopes']))
    def session(self,p,identifier=None):
        create=identifier is None
        identifier=uid(identifier or uuid.uuid4())
        with self.tx(p) as c:
            if not create:
                row=c.execute('SELECT * FROM sugan_sessions WHERE id=%s AND user_id=%s',(identifier,p.user)).fetchone()
                if row:
                    if row['authority_scope']!=p.authority_key:raise AccessError('Session authority changed or is unbound; start a new session. Previous data is preserved.')
                    return row
                raise AccessError('Unknown session.',404)
            return c.execute('INSERT INTO sugan_sessions(tenant_id,id,user_id,authority_scope) VALUES(%s,%s,%s,%s) RETURNING *',(p.tenant,identifier,p.user,p.authority_key)).fetchone()
    def save_turn(self,p,session_id,question,answer,state=None):
        with self.tx(p) as c:
            row=c.execute('SELECT messages,authority_scope FROM sugan_sessions WHERE id=%s AND user_id=%s FOR UPDATE',(uid(session_id),p.user)).fetchone()
            if not row:raise AccessError('Unknown session.',404)
            if row['authority_scope']!=p.authority_key:raise AccessError('Session authority changed; prior conversation preserved.')
            messages=accepted_messages(row['messages'],question,answer)
            c.execute('UPDATE sugan_sessions SET messages=%s,state=%s WHERE id=%s',(j(messages),j(state or {}),uid(session_id)))
    def put_document(self,p,name,body,embedding):
        p.require('documents:write')
        if '/' in name or '\\' in name or not name.endswith('.md') or len(body.encode())>256000:raise DeskError('A bounded UTF-8 Markdown document name is required.')
        vector='['+','.join(str(float(x)) for x in embedding)+']'
        if len(embedding)!=384:raise DeskError('Embedding contract requires384dimensions.')
        with self.tx(p) as c:
            return c.execute('INSERT INTO sugan_documents(tenant_id,id,name,body,embedding,source_hash) VALUES(%s,%s,%s,%s,%s::vector,%s) ON CONFLICT(tenant_id,name) DO UPDATE SET body=excluded.body,embedding=excluded.embedding,source_hash=excluded.source_hash RETURNING id,name,source_hash',(p.tenant,str(uuid.uuid4()),name,body,vector,digest(body))).fetchone()
    def documents(self,p,embedding=None):
        p.require('documents:read')
        with self.tx(p) as c:
            if embedding is None:return c.execute('SELECT id,name,body,source_hash FROM sugan_documents ORDER BY name LIMIT 100').fetchall()
            vector='['+','.join(str(float(x)) for x in embedding)+']'
            return c.execute('SELECT id,name,body,source_hash,1-(embedding<=>%s::vector) AS score FROM sugan_documents ORDER BY embedding<=>%s::vector LIMIT 8',(vector,vector)).fetchall()
    def document(self,p,identifier):
        p.require('documents:read')
        with self.tx(p) as c:row=c.execute('SELECT id,name,body,source_hash FROM sugan_documents WHERE id=%s',(uid(identifier),)).fetchone()
        if not row:raise AccessError('Unknown document.',404)
        return row
    def memory(self,p,key,value=None):
        p.require('memory:write' if value is not None else 'memory:read')
        if not key or len(key)>100:raise DeskError('Invalid memory key.')
        key=self.memory_key(p,key)
        with self.tx(p) as c:
            if value is not None:c.execute('INSERT INTO sugan_memory(tenant_id,user_id,key,value) VALUES(%s,%s,%s,%s) ON CONFLICT(tenant_id,user_id,key) DO UPDATE SET value=excluded.value,updated_at=now()',(p.tenant,p.user,key,j(value)))
            row=c.execute('SELECT value FROM sugan_memory WHERE user_id=%s AND key=%s',(p.user,key)).fetchone()
        return row['value'] if row else None
    @staticmethod
    def memory_key(p,key):
        # Legacy unassigned preferences remain available only to unassigned
        # users. Never guess which customer an old value was intended for.
        return 'customer:'+hashlib.sha256(p.customer.encode()).hexdigest()+':'+key if p.customer else key
    def order(self,p,identifier):
        p.require('orders:read')
        with self.tx(p) as c:row=c.execute('SELECT data FROM sugan_orders WHERE id=%s',(identifier,)).fetchone()
        if not row:raise AccessError('Unknown order.',404)
        if p.customer and row['data'].get('customer')!=p.customer and 'orders:read:any' not in p.scopes:raise AccessError('Unknown order.',404)
        return row['data']
    def orders(self,p,customer=None):
        p.require('orders:read')
        if p.customer and customer and customer!=p.customer and 'orders:read:any' not in p.scopes:raise AccessError()
        with self.tx(p) as c:return [r['data'] for r in c.execute("SELECT data FROM sugan_orders WHERE (%s::text IS NULL OR data->>'customer'=%s) ORDER BY id LIMIT 1000",(customer or p.customer,customer or p.customer)).fetchall()]
    def catalog(self,p):
        p.require('catalog:read')
        with self.tx(p) as c:return [r['data'] for r in c.execute('SELECT data FROM sugan_catalog ORDER BY sku LIMIT 2000').fetchall()]
    def submit(self,p,kind,payload,request_key,*,runtime=None):
        p.require('jobs:create')
        if not request_key or len(request_key)>128:raise DeskError('A bounded idempotency key is required.')
        session_id=uid(payload['session_id']) if kind=='chat' else None
        if session_id:self.session(p,session_id)  # Current tenant and owner, before queue admission.
        runtime=runtime or {}
        fingerprint=digest({'kind':kind,'payload':payload,'runtime':runtime});identifier=str(uuid.uuid4())
        with self.tx(p) as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(p.tenant+'|'+p.user+'|'+request_key,))
            old=c.execute('SELECT * FROM sugan_jobs WHERE user_id=%s AND request_key=%s',(p.user,request_key)).fetchone()
            if old:
                # Server release selection may change between HTTP retries.
                # Preserve the original job/runtime for identical caller input.
                if old['authority_scope']!=p.authority_key:raise AccessError('Job authority changed; prior state is preserved.',404)
                if old['kind']!=kind or old['payload']!=payload:raise Conflict('Idempotency key has different arguments.')
                return old
            row=c.execute('INSERT INTO sugan_jobs(tenant_id,id,user_id,kind,request_key,request_hash,payload,runtime,authority_scope) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *',(p.tenant,identifier,p.user,kind,request_key,fingerprint,j(payload),j(runtime),p.authority_key)).fetchone()
            c.execute('INSERT INTO sugan_queue(tenant_id,job_id,user_id,session_id) VALUES(%s,%s,%s,%s)',(p.tenant,identifier,p.user,session_id))
            self._event(c,p,identifier,'accepted',{'job_id':identifier,'status':'queued'})
            return row
    def job(self,p,identifier):
        with self.tx(p) as c:row=c.execute('SELECT * FROM sugan_jobs WHERE id=%s',(uid(identifier),)).fetchone()
        if not row or (row['user_id']!=p.user and 'jobs:read:any' not in p.scopes):raise AccessError('Unknown job.',404)
        if row['user_id']==p.user and row['authority_scope']!=p.authority_key and 'jobs:read:any' not in p.scopes:raise AccessError('Job authority changed; prior state is preserved.',404)
        return row

    def submit_chat(self,p,message,session_id,request_key,delivery='background',*,runtime=None):
        """Create a session and job under one idempotent admission transaction."""
        p.require('chat');p.require('jobs:create')
        runtime=runtime or {}
        if not isinstance(request_key,str) or not 1<=len(request_key)<=128:raise DeskError('A bounded idempotency key is required.')
        with self.tx(p) as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(p.tenant+'|'+p.user+'|'+request_key,))
            old=c.execute('SELECT * FROM sugan_jobs WHERE user_id=%s AND request_key=%s',(p.user,request_key)).fetchone()
            if old:
                if old['authority_scope']!=p.authority_key:raise AccessError('Job authority changed; prior state is preserved.',404)
                if old['kind']!='chat' or old['payload']['message']!=message or old['payload'].get('delivery','background')!=delivery or (session_id and str(old['payload']['session_id'])!=uid(session_id)):
                    raise Conflict('Idempotency key has different chat arguments.')
                return old
            if session_id:
                session_id=uid(session_id)
                waiting=c.execute("SELECT 1 FROM sugan_jobs WHERE kind='chat' AND user_id=%s AND status='waiting_approval' AND payload->>'session_id'=%s LIMIT 1",(p.user,session_id)).fetchone()
                if waiting:raise Conflict('This conversation has a suspended task; approve/reconnect or reset before a new turn.')
                saved=c.execute('SELECT authority_scope FROM sugan_sessions WHERE id=%s AND user_id=%s',(session_id,p.user)).fetchone()
                if not saved:raise AccessError('Unknown session.',404)
                if saved['authority_scope']!=p.authority_key:raise AccessError('Session authority changed; start a new session.')
            else:
                session_id=str(uuid.uuid4())
                c.execute('INSERT INTO sugan_sessions(tenant_id,id,user_id,authority_scope) VALUES(%s,%s,%s,%s)',(p.tenant,session_id,p.user,p.authority_key))
            payload={'message':message,'session_id':session_id,'delivery':delivery};identifier=str(uuid.uuid4())
            row=c.execute('''INSERT INTO sugan_jobs(tenant_id,id,user_id,kind,request_key,request_hash,payload,runtime,authority_scope)
                VALUES(%s,%s,%s,'chat',%s,%s,%s,%s,%s) RETURNING *''',(p.tenant,identifier,p.user,request_key,digest({'kind':'chat','payload':payload,'runtime':runtime}),j(payload),j(runtime),p.authority_key)).fetchone()
            c.execute('INSERT INTO sugan_queue(tenant_id,job_id,user_id,session_id) VALUES(%s,%s,%s,%s)',(p.tenant,identifier,p.user,session_id))
            self._event(c,p,identifier,'accepted',{'job_id':identifier,'status':'queued','session_id':session_id})
            return row
    @staticmethod
    def _event(c,p,job,event,data):
        current=c.execute('SELECT id,cancel_requested FROM sugan_jobs WHERE id=%s FOR UPDATE',(job,)).fetchone()
        if event=='delta' and current and current['cancel_requested']:raise Cancelled('Chat was interrupted; draft not accepted.')
        row=c.execute('SELECT COALESCE(max(seq),0)+1 AS seq FROM sugan_events WHERE job_id=%s',(job,)).fetchone()
        c.execute('INSERT INTO sugan_events(tenant_id,job_id,seq,event,data) VALUES(%s,%s,%s,%s,%s)',(p.tenant,job,row['seq'],event,j(data)))
        return row['seq']
    def event(self,p,job,event,data,lease=None):
        with self.tx(p) as c:
            if lease:self._fence(c,job,lease)
            return self._event(c,p,job,event,data)
    def events(self,p,job,after=0):
        self.job(p,job)
        with self.tx(p) as c:return c.execute('SELECT seq,event,data,created_at FROM sugan_events WHERE job_id=%s AND seq>%s ORDER BY seq LIMIT 500',(uid(job),after)).fetchall()
    def claim(self,worker,lease_seconds=45,tenant=None):
        if type(lease_seconds) is not int or not 1<=lease_seconds<=120 or not isinstance(worker,str) or not 1<=len(worker)<=120:
            raise DeskError('Bounded worker identity/lease required.')
        with self.worker_tx() as c:
            candidates=c.execute('''SELECT q.* FROM sugan_queue q
                WHERE q.available_at<=now() AND (q.lease_until IS NULL OR q.lease_until<now())
                AND (%s::uuid IS NULL OR q.tenant_id=%s::uuid)
                AND (q.session_id IS NULL OR NOT EXISTS(SELECT 1 FROM sugan_queue busy
                    WHERE busy.tenant_id=q.tenant_id AND busy.session_id=q.session_id AND busy.lease_until>now()))
                ORDER BY q.available_at FOR UPDATE OF q SKIP LOCKED LIMIT 20''',(tenant,tenant)).fetchall()
            row=None
            for candidate in candidates:
                if candidate['session_id']:
                    key=str(candidate['tenant_id'])+'|session|'+str(candidate['session_id'])
                    if not c.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS ok',(key,)).fetchone()['ok']:continue
                    if c.execute('''SELECT 1 FROM sugan_queue WHERE tenant_id=%s AND session_id=%s
                        AND lease_until>now()''',(candidate['tenant_id'],candidate['session_id'])).fetchone():continue
                row=candidate;break
            if row is None:return None
            token=str(uuid.uuid4());c.execute("UPDATE sugan_queue SET lease_owner=%s,lease_token=%s,lease_until=now()+make_interval(secs=>%s) WHERE job_id=%s",(worker,token,lease_seconds,row['job_id']))
            c.execute("SELECT set_config('sugan.tenant_id',%s,true),set_config('sugan.user_id',%s,true)",(str(row['tenant_id']),row['user_id']))
            job=c.execute("UPDATE sugan_jobs SET status='running',attempts=attempts+1,updated_at=now() WHERE id=%s RETURNING *",(row['job_id'],)).fetchone()
            if not job:
                c.execute('DELETE FROM sugan_queue WHERE job_id=%s',(row['job_id'],));return None
            return {**job,'lease_token':token,'lease_owner':worker}
    @staticmethod
    def _fence(c,job,lease):
        row=c.execute("SELECT lease_token,lease_until>now() AS valid FROM sugan_queue WHERE job_id=%s AND tenant_id=nullif(current_setting('sugan.tenant_id',true),'')::uuid FOR UPDATE",(job,)).fetchone()
        if not row or str(row['lease_token'])!=str(lease) or not row['valid']:raise Conflict('Worker lease is stale; no effect accepted.')
    def heartbeat(self,job,lease,seconds=45):
        with self.worker_tx() as c:
            row=c.execute('UPDATE sugan_queue SET lease_until=now()+make_interval(secs=>%s) WHERE job_id=%s AND lease_token=%s AND lease_until>now() RETURNING job_id',(seconds,uid(job),uid(lease))).fetchone()
        return bool(row)
    def checkpoint(self,p,job,data,lease):
        with self.tx(p) as c:
            self._fence(c,uid(job),lease)
            c.execute('UPDATE sugan_jobs SET checkpoint=%s,updated_at=now() WHERE id=%s',(j(data),uid(job)))

    @staticmethod
    def _usage_totals(c,p,job,session=None):
        # Use the settled gateway ledger, including work before a restart.
        # The literal UUID prefix and tenant/user predicates exclude other jobs.
        selector = "u.request_key LIKE %s"
        parameters = [p.tenant,p.user,'job:'+job+':%']
        if session is not None:
            selector = """EXISTS (SELECT 1 FROM sugan_jobs prior
                WHERE prior.tenant_id=u.tenant_id AND prior.user_id=u.user_id
                AND prior.kind='chat' AND (prior.status='complete' OR prior.id=%s)
                AND prior.payload->>'session_id'=%s
                AND u.request_key LIKE 'job:'||prior.id::text||':%%')"""
            parameters = [p.tenant,p.user,job,session]
        row=c.execute(f"""SELECT coalesce(sum(input_tokens),0) AS input_tokens,
            coalesce(sum(output_tokens),0) AS output_tokens,
            coalesce(sum(cache_read_tokens),0) AS cache_read_tokens,
            coalesce(sum(cache_write_tokens),0) AS cache_write_tokens,
            coalesce(sum(cost),0) AS cost,
            count(*) FILTER (WHERE state IN ('settled','settled_overrun')) AS reported_requests,
            count(*) FILTER (WHERE state IN ('reserved','unknown')) AS pending_requests
            FROM sugan_usage u WHERE tenant_id=%s AND user_id=%s AND {selector}""",parameters).fetchone()
        return {key: str(value) if key=='cost' else int(value) for key,value in row.items()}

    @classmethod
    def _completion_metrics(cls,c,p,job,session=None):
        timing=c.execute("""SELECT extract(epoch FROM clock_timestamp()-created_at) AS elapsed
            FROM sugan_jobs WHERE id=%s AND tenant_id=%s AND user_id=%s""",(job,p.tenant,p.user)).fetchone()
        metrics={'elapsed_seconds':max(0.0,float(timing['elapsed'])), 'usage':cls._usage_totals(c,p,job)}
        if session is not None:
            metrics['session_usage']=cls._usage_totals(c,p,job,session)
        return metrics

    def finish(self,p,job,result,lease,*,status='complete'):
        if status not in {'complete','failed','cancelled'}:raise DeskError('Invalid terminal job state.')
        with self.tx(p) as c:
            self._fence(c,uid(job),lease)
            result={**result,'metrics':self._completion_metrics(c,p,uid(job))}
            c.execute('UPDATE sugan_jobs SET status=%s,result=%s,updated_at=now() WHERE id=%s',(status,j(result),uid(job)))
            self._event(c,p,uid(job),'final',{'status':status,'result':result})
            self._observe(c,p,uid(job),status,result)
            c.execute('DELETE FROM sugan_queue WHERE job_id=%s',(uid(job),))

    def finish_chat(self,p,job,session_id,question,answer,state,lease):
        """Accepted turn and final job event commit together, never twice after a kill."""
        identifier=uid(job);session_id=uid(session_id)
        with self.tx(p) as c:
            self._fence(c,identifier,lease)
            current=c.execute('SELECT cancel_requested FROM sugan_jobs WHERE id=%s FOR UPDATE',(identifier,)).fetchone()
            if current and current['cancel_requested']:raise Cancelled('Chat was interrupted; draft not accepted.')
            row=c.execute('SELECT messages,authority_scope FROM sugan_sessions WHERE id=%s AND user_id=%s FOR UPDATE',(session_id,p.user)).fetchone()
            if not row:raise AccessError('Unknown session.',404)
            if row['authority_scope']!=p.authority_key:raise AccessError('Session authority changed; draft rejected.')
            messages=accepted_messages(row['messages'],question,answer)
            c.execute('UPDATE sugan_sessions SET messages=%s,state=%s WHERE id=%s',(j(messages),j(state or {}),session_id))
            result={'accepted':True,'text':answer,'session_id':session_id,'state':state or {}}
            result['metrics']=self._completion_metrics(c,p,identifier,session_id)
            c.execute("UPDATE sugan_jobs SET status='complete',result=%s,updated_at=now() WHERE id=%s",(j(result),identifier))
            self._event(c,p,identifier,'final',{'status':'complete','result':result})
            self._observe(c,p,identifier,'complete',result)
            c.execute('DELETE FROM sugan_queue WHERE job_id=%s',(identifier,))
            return result

    @staticmethod
    def _observe(c,p,job,status,result):
        # Stable ~10% sampling; code checks execution state, not answer meaning.
        # A user vote or this grader never becomes a human-reviewed gold label.
        if int(uuid.UUID(str(job)).hex[-2:],16)%10:return
        assessment={'grader':'execution-contract-v1','kind':'code-reviewed operational outcome; semantic quality unverified',
            'passed':status=='complete' and result.get('accepted',True) is not False and not result.get('usage_incomplete',False),
            'status':status,'result_sha256':digest(result),'provider_requests':0,'reviewed':False}
        c.execute('INSERT INTO sugan_online_evals(tenant_id,job_id,user_id,assessment) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                  (p.tenant,job,p.user,j(assessment)))

    def cancel(self,p,job):
        self.job(p,job)
        with self.tx(p) as c:
            row=c.execute('''UPDATE sugan_jobs SET cancel_requested=true,updated_at=now()
                WHERE id=%s AND status IN ('queued','running') AND NOT cancel_requested RETURNING id''',(uid(job),)).fetchone()
            if row:self._event(c,p,uid(job),'progress',{'phase':'cancellation_requested','draft_rejected':True})
        return {'job_id':uid(job),'cancel_requested':bool(row)}

    def suspend(self,p,job,request_id,assessment,checkpoint,lease):
        with self.tx(p) as c:
            self._fence(c,uid(job),lease)
            old=c.execute('SELECT assessment FROM sugan_approvals WHERE job_id=%s AND request_id=%s',(uid(job),request_id)).fetchone()
            if old and old['assessment']!=assessment:raise Conflict('Approval assessment changed.')
            c.execute('''INSERT INTO sugan_approvals(tenant_id,job_id,request_id,assessment) VALUES(%s,%s,%s,%s)
                ON CONFLICT DO NOTHING''',(p.tenant,uid(job),request_id,j(assessment)))
            c.execute("UPDATE sugan_jobs SET status='waiting_approval',checkpoint=%s,updated_at=now() WHERE id=%s",(j(checkpoint),uid(job)))
            self._event(c,p,uid(job),'approval_required',{'request_id':request_id,**assessment})
            c.execute('DELETE FROM sugan_queue WHERE job_id=%s',(uid(job),))

    def approve(self,p,job,request_id,action,amount=None):
        p.require('approvals:write')
        from durable_workflows.contracts import money
        if action not in {'approve','reject','edit'} or (action=='edit')!=(amount is not None):
            raise DeskError('Explicit approve/reject/edit decision required.')
        value={'action':action,'actor':p.user,'amount':money(amount) if amount is not None else None}
        with self.tx(p) as c:
            current=c.execute('SELECT * FROM sugan_jobs WHERE id=%s FOR UPDATE',(uid(job),)).fetchone()
            row=c.execute('SELECT * FROM sugan_approvals WHERE job_id=%s AND request_id=%s FOR UPDATE',(uid(job),request_id)).fetchone()
            if not current or not row:raise AccessError('Unknown pending approval.',404)
            if row['decision'] is not None:
                if row['decision']!=value:raise Conflict('Approval decision cannot be overwritten.')
                return row['decision']
            if current['status']!='waiting_approval':raise Conflict('Job is not waiting for this approval.')
            if row['assessment'].get('kind')=='sandbox_operation' and action=='edit':raise DeskError('Sandbox operation approval supports approve or reject, not an amount edit.')
            if action=='edit' and Decimal(value['amount'])>Decimal(money(row['assessment']['amount'])):
                raise DeskError('Edited amount exceeds the assessed request.')
            c.execute('UPDATE sugan_approvals SET decision=%s,actor=%s WHERE job_id=%s AND request_id=%s',(j(value),p.user,uid(job),request_id))
            c.execute("UPDATE sugan_jobs SET status='queued',updated_at=now() WHERE id=%s",(uid(job),))
            c.execute('INSERT INTO sugan_queue(tenant_id,job_id,user_id) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',(p.tenant,uid(job),current['user_id']))
            self._event(c,p,uid(job),'progress',{'phase':'approval_decided','action':action})
            return value

    def approval(self,p,job,request_id):
        with self.tx(p) as c:
            row=c.execute('SELECT decision FROM sugan_approvals WHERE job_id=%s AND request_id=%s',(uid(job),request_id)).fetchone()
            return row['decision'] if row else None

    def feedback(self,p,job,passed,reason):
        self.job(p,job)
        if type(passed) is not bool or not isinstance(reason,str) or not 1<=len(reason)<=2000:
            raise DeskError('Bounded feedback and explicit pass/fail required.')
        from guardrails.policy import redact,reject_secrets
        reject_secrets(reason)
        with self.tx(p) as c:
            identifier=str(uuid.uuid4())
            c.execute('INSERT INTO sugan_feedback(tenant_id,id,user_id,job_id,passed,reason) VALUES(%s,%s,%s,%s,%s,%s)',
                      (p.tenant,identifier,p.user,uid(job),passed,redact(reason)))
            return {'id':identifier,'reviewed':False}
    def effect(self,p,job,key,kind,payload,lease):
        with self.tx(p) as c:
            self._fence(c,uid(job),lease);old=c.execute('SELECT * FROM sugan_effects WHERE job_id=%s AND key=%s',(uid(job),key)).fetchone();hashed=digest(payload)
            if old:
                if old['payload_hash']!=hashed:raise Conflict('Effect key argument conflict.')
                return old['receipt']
            receipt={**payload,'id':str(uuid.uuid4()),'mock':True,'sent':False}
            c.execute('INSERT INTO sugan_effects(tenant_id,job_id,key,kind,payload_hash,receipt) VALUES(%s,%s,%s,%s,%s,%s)',(p.tenant,uid(job),key,kind,hashed,j(receipt)))
            return receipt
    def reserve(self,p,request_key,provider,model,task,upper,*,user_usd=Decimal('10'),tenant_usd=Decimal('50'),rpm=60):
        upper=Decimal(upper)
        if not upper.is_finite() or upper<=0:raise DeskError('Invalid usage reservation.')
        with self.tx(p) as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(p.tenant,))
            old=c.execute('SELECT * FROM sugan_usage WHERE user_id=%s AND request_key=%s AND provider=%s',(p.user,request_key,provider)).fetchone()
            if old:raise Conflict('Provider request already reserved; inspect its durable receipt before replay.')
            sums=c.execute("SELECT COALESCE(sum(CASE WHEN state IN ('settled','settled_overrun') THEN cost WHEN state='not_dispatched' THEN 0 ELSE reserved END),0) AS tenant,COALESCE(sum(CASE WHEN user_id=%s THEN CASE WHEN state IN ('settled','settled_overrun') THEN cost WHEN state='not_dispatched' THEN 0 ELSE reserved END ELSE 0 END),0) AS usr,count(*) FILTER(WHERE user_id=%s AND created_at>now()-interval '1 minute') AS recent FROM sugan_usage WHERE created_at>now()-interval '1 day'",(p.user,p.user)).fetchone()
            if sums['tenant']+upper>tenant_usd or sums['usr']+upper>user_usd or sums['recent']>=rpm:raise AccessError('Inference budget or rate limit exceeded.',429)
            identifier=str(uuid.uuid4());c.execute('INSERT INTO sugan_usage(tenant_id,id,user_id,request_key,provider,model,task,reserved) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(p.tenant,identifier,p.user,request_key,provider,model,task,upper));return identifier
    def settle(self,p,identifier,usage,cost,metadata=None,receipt=None):
        cost=Decimal(cost)
        with self.tx(p) as c:
            row=c.execute('SELECT * FROM sugan_usage WHERE id=%s AND user_id=%s FOR UPDATE',(uid(identifier),p.user)).fetchone()
            if not row or row['state']!='reserved' or not cost.is_finite() or cost<0:raise Conflict('Usage cannot settle; reservation remains held.')
            from agent_loop.limits import usage_charge
            usage_charge(usage)
            overrun=cost>row['reserved']
            state='settled_overrun' if overrun else 'settled'
            data={**(metadata or {}),'reservation_overrun':overrun}
            c.execute("UPDATE sugan_usage SET state=%s,cost=%s,input_tokens=%s,output_tokens=%s,cache_read_tokens=%s,cache_write_tokens=%s,metadata=%s WHERE id=%s",(state,cost,usage['inputTokens'],usage['outputTokens'],usage.get('cacheReadInputTokens',0),usage.get('cacheWriteInputTokens',0),j(data),uid(identifier)))
            if receipt and not overrun:
                key,hashed,response=receipt
                c.execute('INSERT INTO sugan_gateway_responses(tenant_id,user_id,request_key,payload_hash,response) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(p.tenant,p.user,key,hashed,j(response)))
        # Commit reported billing facts before stopping; do not lose them by
        # raising inside the transaction and leaving only an estimate behind.
        if overrun:raise AccessError('Reported cost exceeded its reservation; actual usage recorded and response blocked.',429)
    def uncertain(self,p,identifier,error_type,*,known_not_dispatched=False):
        with self.tx(p) as c:c.execute('UPDATE sugan_usage SET state=%s,metadata=%s WHERE id=%s AND user_id=%s AND state=\'reserved\'',('not_dispatched' if known_not_dispatched else 'unknown',j({'error_type':error_type,'held':not known_not_dispatched}),uid(identifier),p.user))
    def cache(self,p,key,payload_hash,response=None):
        with self.tx(p) as c:
            if response is not None:
                c.execute('INSERT INTO sugan_gateway_responses(tenant_id,user_id,request_key,payload_hash,response) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(p.tenant,p.user,key,payload_hash,j(response)))
            row=c.execute('SELECT * FROM sugan_gateway_responses WHERE user_id=%s AND request_key=%s',(p.user,key)).fetchone()
            if row and row['payload_hash']!=payload_hash:raise Conflict('Request key has different payload/version.')
            return row['response'] if row else None
    def costs(self,p,start,end):
        p.require('costs:read')
        if start.tzinfo is None or end.tzinfo is None or end<=start:raise DeskError('Explicit increasing UTC-aware interval required.')
        with self.tx(p) as c:return c.execute("SELECT user_id,provider,model,task,count(*) AS requests,sum(cost) AS reported_usd,sum(CASE WHEN state IN ('reserved','unknown') THEN reserved ELSE 0 END) AS held_usd,sum(input_tokens) AS input_tokens,sum(output_tokens) AS output_tokens,sum(cache_read_tokens) AS cache_read_tokens,sum(cache_write_tokens) AS cache_write_tokens,count(*) FILTER(WHERE state='settled_overrun') AS reservation_overruns FROM sugan_usage WHERE created_at>=%s AND created_at<%s GROUP BY user_id,provider,model,task ORDER BY user_id",(start,end)).fetchall()
