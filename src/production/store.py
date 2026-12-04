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

def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),default=str)
def digest(value):return hashlib.sha256(encoded(value).encode()).hexdigest()
def j(value):return Jsonb(value,dumps=encoded)
def uid(value):return str(uuid.UUID(str(value)))

class Store:
    def __init__(self,dsn,*,worker_dsn=None,max_size=20):
        self.pool=ConnectionPool(dsn,min_size=1,max_size=max_size,kwargs={'autocommit':True,'row_factory':dict_row},open=True)
        self.worker_pool=ConnectionPool(worker_dsn,min_size=1,max_size=8,kwargs={'autocommit':True,'row_factory':dict_row},open=True) if worker_dsn else None
        self.pool.wait(timeout=15)
    def close(self):
        self.pool.close()
        if self.worker_pool:self.worker_pool.close()
    @contextmanager
    def tx(self,p):
        with self.pool.connection() as c,c.transaction():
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
                if row:return row
                raise AccessError('Unknown session.',404)
            return c.execute('INSERT INTO sugan_sessions(tenant_id,id,user_id) VALUES(%s,%s,%s) RETURNING *',(p.tenant,identifier,p.user)).fetchone()
    def save_turn(self,p,session_id,question,answer,state=None):
        with self.tx(p) as c:
            row=c.execute('SELECT messages FROM sugan_sessions WHERE id=%s AND user_id=%s FOR UPDATE',(uid(session_id),p.user)).fetchone()
            if not row:raise AccessError('Unknown session.',404)
            messages=row['messages']+[{'role':'user','content':[{'text':question}]},{'role':'assistant','content':[{'text':answer}]}]
            c.execute('UPDATE sugan_sessions SET messages=%s,state=%s WHERE id=%s',(j(messages[-80:]),j(state or {}),uid(session_id)))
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
        with self.tx(p) as c:
            if value is not None:c.execute('INSERT INTO sugan_memory(tenant_id,user_id,key,value) VALUES(%s,%s,%s,%s) ON CONFLICT(tenant_id,user_id,key) DO UPDATE SET value=excluded.value,updated_at=now()',(p.tenant,p.user,key,j(value)))
            row=c.execute('SELECT value FROM sugan_memory WHERE user_id=%s AND key=%s',(p.user,key)).fetchone()
        return row['value'] if row else None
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
    def submit(self,p,kind,payload,request_key):
        p.require('jobs:create')
        if not request_key or len(request_key)>128:raise DeskError('A bounded idempotency key is required.')
        fingerprint=digest({'kind':kind,'payload':payload});identifier=str(uuid.uuid4())
        with self.tx(p) as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(p.tenant+'|'+p.user+'|'+request_key,))
            old=c.execute('SELECT * FROM sugan_jobs WHERE user_id=%s AND request_key=%s',(p.user,request_key)).fetchone()
            if old:
                if old['request_hash']!=fingerprint:raise Conflict('Idempotency key has different arguments.')
                return old
            row=c.execute('INSERT INTO sugan_jobs(tenant_id,id,user_id,kind,request_key,request_hash,payload) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING *',(p.tenant,identifier,p.user,kind,request_key,fingerprint,j(payload))).fetchone()
            c.execute('INSERT INTO sugan_queue(tenant_id,job_id,user_id) VALUES(%s,%s,%s)',(p.tenant,identifier,p.user))
            self._event(c,p,identifier,'accepted',{'job_id':identifier,'status':'queued'})
            return row
    def job(self,p,identifier):
        with self.tx(p) as c:row=c.execute('SELECT * FROM sugan_jobs WHERE id=%s',(uid(identifier),)).fetchone()
        if not row or (row['user_id']!=p.user and 'jobs:read:any' not in p.scopes):raise AccessError('Unknown job.',404)
        return row
    @staticmethod
    def _event(c,p,job,event,data):
        c.execute('SELECT id FROM sugan_jobs WHERE id=%s FOR UPDATE',(job,))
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
        with self.worker_tx() as c:
            row=c.execute('SELECT * FROM sugan_queue WHERE available_at<=now() AND (lease_until IS NULL OR lease_until<now()) AND (%s::uuid IS NULL OR tenant_id=%s::uuid) ORDER BY available_at FOR UPDATE SKIP LOCKED LIMIT 1',(tenant,tenant)).fetchone()
            if not row:return None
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
    def finish(self,p,job,result,lease,*,status='complete'):
        if status not in {'complete','failed','cancelled'}:raise DeskError('Invalid terminal job state.')
        with self.tx(p) as c:
            self._fence(c,uid(job),lease)
            c.execute('UPDATE sugan_jobs SET status=%s,result=%s,updated_at=now() WHERE id=%s',(status,j(result),uid(job)))
            self._event(c,p,uid(job),'final',{'status':status,'result':result})
            c.execute('DELETE FROM sugan_queue WHERE job_id=%s',(uid(job),))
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
            sums=c.execute("SELECT COALESCE(sum(CASE WHEN state='settled' THEN cost ELSE reserved END),0) AS tenant,COALESCE(sum(CASE WHEN user_id=%s THEN CASE WHEN state='settled' THEN cost ELSE reserved END ELSE 0 END),0) AS usr,count(*) FILTER(WHERE user_id=%s AND created_at>now()-interval '1 minute') AS recent FROM sugan_usage WHERE created_at>now()-interval '1 day'",(p.user,p.user)).fetchone()
            if sums['tenant']+upper>tenant_usd or sums['usr']+upper>user_usd or sums['recent']>=rpm:raise AccessError('Inference budget or rate limit exceeded.',429)
            identifier=str(uuid.uuid4());c.execute('INSERT INTO sugan_usage(tenant_id,id,user_id,request_key,provider,model,task,reserved) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(p.tenant,identifier,p.user,request_key,provider,model,task,upper));return identifier
    def settle(self,p,identifier,usage,cost,metadata=None,receipt=None):
        cost=Decimal(cost)
        with self.tx(p) as c:
            row=c.execute('SELECT * FROM sugan_usage WHERE id=%s AND user_id=%s FOR UPDATE',(uid(identifier),p.user)).fetchone()
            if not row or row['state']!='reserved' or not cost.is_finite() or cost<0 or cost>row['reserved']:raise Conflict('Usage cannot settle; reservation remains held.')
            if any(type(usage.get(k)) is not int or usage[k]<0 for k in ['inputTokens','outputTokens']):raise DeskError('Missing usage; reservation remains held.')
            c.execute("UPDATE sugan_usage SET state='settled',cost=%s,input_tokens=%s,output_tokens=%s,cache_read_tokens=%s,cache_write_tokens=%s,metadata=%s WHERE id=%s",(cost,usage['inputTokens'],usage['outputTokens'],usage.get('cacheReadInputTokens',0),usage.get('cacheWriteInputTokens',0),j(metadata or {}),uid(identifier)))
            if receipt:
                key,hashed,response=receipt
                c.execute('INSERT INTO sugan_gateway_responses(tenant_id,user_id,request_key,payload_hash,response) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(p.tenant,p.user,key,hashed,j(response)))
    def uncertain(self,p,identifier,error_type,*,known_not_dispatched=False):
        with self.tx(p) as c:c.execute('UPDATE sugan_usage SET state=%s,metadata=%s WHERE id=%s AND user_id=%s AND state=\'reserved\'',('not_dispatched' if known_not_dispatched else 'unknown',j({'error_type':error_type,'held':True}),uid(identifier),p.user))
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
        with self.tx(p) as c:return c.execute("SELECT user_id,provider,model,task,count(*) AS requests,sum(cost) AS reported_usd,sum(CASE WHEN state!='settled' THEN reserved ELSE 0 END) AS held_usd,sum(input_tokens) AS input_tokens,sum(output_tokens) AS output_tokens FROM sugan_usage WHERE created_at>=%s AND created_at<%s GROUP BY user_id,provider,model,task ORDER BY user_id",(start,end)).fetchall()
