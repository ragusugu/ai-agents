"""Durable finite Kimi spending guard shared by specialist workers."""
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import time
import uuid
from agent_loop.limits import price_charge,usage_charge
from context_engineering.artifacts import encode
from model import DeskError

MODEL='us.moonshotai.kimi-k3.1'
PRICES={k:Decimal(v) for k,v in {'inputTokens':'4.40','outputTokens':'22','cacheReadInputTokens':'.22','cacheWriteInputTokens':'5.50'}.items()}


class Budget:
    def __init__(self,path,run,*,max_requests=90,max_usd='8',max_tokens=800000,seconds=1800,baseline_usd='0',max_worker_requests=3,max_worker_tokens=64000):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.run=run
        self.max_worker_requests=max_worker_requests;self.max_worker_tokens=max_worker_tokens
        self.max_requests=max_requests;self.max_usd=Decimal(max_usd);self.max_tokens=max_tokens;self.deadline=time.monotonic()+seconds
        with closing(self.db()) as db,db:
            db.executescript('''CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY,run TEXT,worker TEXT,state TEXT,reserved TEXT,cost TEXT,tokens INTEGER,metadata TEXT);CREATE TABLE IF NOT EXISTS budget_meta(key TEXT PRIMARY KEY,value TEXT);''')
            db.execute('INSERT OR IGNORE INTO budget_meta VALUES(?,?)',('prior_new_spend',str(baseline_usd)))
            if db.execute("SELECT 1 FROM calls WHERE run=? AND state NOT IN ('settled','rejected')",(run,)).fetchone():raise DeskError('Prior audit usage uncertain; no automatic rerun.')

    def db(self):
        db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row;db.execute('PRAGMA synchronous=FULL');return db

    def reserve(self,worker,payload):
        raw=encode(payload);output=payload.get('inferenceConfig',{}).get('maxTokens')
        if payload.get('modelId')!=MODEL or type(output)is not int or not 1<=output<=2048 or len(raw)>64000 or time.monotonic()>self.deadline:
            raise DeskError('Audit provider route/input/output/time guard rejected request.')
        reserved=(Decimal(len(raw)+2048)*Decimal('5.5')+Decimal(output)*Decimal('22'))/Decimal(1000000)
        with closing(self.db()) as db,db:
            db.execute('BEGIN IMMEDIATE');rows=db.execute('SELECT * FROM calls').fetchall();own=[r for r in rows if r['run']==self.run]
            prior=Decimal(db.execute("SELECT value FROM budget_meta WHERE key='prior_new_spend'").fetchone()[0])
            def charge(row):return Decimal(row['cost'] if row['state']=='settled' else row['reserved'])
            def token_charge(row):
                if row['state']=='settled':return row['tokens']
                # Concurrent workers must reserve context/output headroom too.
                # Byte-based input is an estimate, never reported provider usage.
                meta=json.loads(row['metadata'])
                return meta['input_bytes']+2048+meta['output_limit']
            if any(r['state'] in {'unknown','over_reservation'} for r in own):
                raise DeskError('Prior provider outcome uncertain; no further audit dispatch.')
            if len(own)>=self.max_requests or sum(r['worker']==worker for r in own)>=self.max_worker_requests or sum(token_charge(r) for r in own if r['worker']==worker)+len(raw)+2048+output>self.max_worker_tokens or sum(token_charge(r) for r in own)+len(raw)+2048+output>self.max_tokens or sum((charge(r) for r in own),Decimal(0))+reserved>self.max_usd or prior+sum((charge(r) for r in rows),Decimal(0))+reserved>Decimal('100'):
                raise DeskError('Audit worker/run/global spending allowance exhausted.')
            identifier=uuid.uuid4().hex
            db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?)',(identifier,self.run,worker,'reserved',str(reserved),'0',0,json.dumps({'input_bytes':len(raw),'output_limit':output,'model':MODEL})))
            return identifier

    def settle(self,identifier,usage,elapsed):
        tokens=usage_charge(usage);cost=price_charge(usage,PRICES)
        with closing(self.db()) as db,db:
            row=db.execute('SELECT * FROM calls WHERE id=?',(identifier,)).fetchone()
            meta=json.loads(row['metadata']);meta.update(usage=usage,elapsed_s=elapsed)
            state='settled' if cost<=Decimal(row['reserved']) and usage['outputTokens']<=meta['output_limit'] else 'over_reservation'
            db.execute('UPDATE calls SET state=?,cost=?,tokens=?,metadata=? WHERE id=?',(state,str(cost),tokens,json.dumps(meta),identifier))
            if state!='settled':raise DeskError('Audit provider usage exceeded reservation; stop.')

    def summary(self):
        with closing(self.db()) as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM calls WHERE run=?',(self.run,))]
        usage={k:sum(json.loads(r['metadata']).get('usage',{}).get(k,0) for r in rows) for k in PRICES}
        return {'provider_requests':len(rows),'usage':usage,'reported_cost_usd':str(sum((Decimal(r['cost']) for r in rows),Decimal(0))),
                'usage_incomplete':any(r['state'] not in {'settled','rejected'} for r in rows),'service_rejections':sum(r['state']=='rejected'for r in rows),'held_rejection_upper_usd':str(sum((Decimal(r['reserved'])for r in rows if r['state']=='rejected'),Decimal(0))),'requests':[r|{'metadata':json.loads(r['metadata'])} for r in rows],'model':MODEL}

    def fail(self,identifier):
        with closing(self.db()) as db,db:
            db.execute("UPDATE calls SET state='unknown' WHERE id=? AND state='reserved'",(identifier,))

    def reject(self,identifier,code,status,request_id=None):
        """Known quota denial, not an ambiguous model/stream outcome; hold reserve."""
        if code!='ThrottlingException' or status!=429:
            return self.fail(identifier)
        with closing(self.db())as db,db:
            row=db.execute('SELECT * FROM calls WHERE id=?',(identifier,)).fetchone()
            metadata=json.loads(row['metadata'])
            metadata.update(error_code=code,http_status=status,request_id=request_id,
                usage_basis='Request denied by service quota; no token counters returned. Reservation remains held as cost upper bound.')
            db.execute("UPDATE calls SET state='rejected',metadata=? WHERE id=? AND state='reserved'",(json.dumps(metadata),identifier))
