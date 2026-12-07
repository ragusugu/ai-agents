"""C10 harness with PG ownership/checkpoints and a real per-session code sandbox."""
import base64
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import re

from context_engineering.artifacts import atomic_write,encode
from guardrails.policy import classify,reject_secrets,outgoing
from harness.journal import Journal,digest
from harness.policy import Policy
from harness.runtime import HarnessRegistry,reap_interrupted,LOCAL
from harness.sandbox import Sandbox
from harness.skills import Skills
from harness.verification import Verifier
from model import DeskError
from production.context import PostgresArtifacts
from production.extraction import read_artifact
from production.store import j

ROOT=Path(__file__).resolve().parents[2]


class PGJournal(Journal):
    def __init__(self,store,p,job,artifacts,work):
        self.store,self.p,self.job,self.artifacts,self.work=store,p,job,artifacts,work
        self.id=job['id'].hex;self.locked=True;self.folder=work.parent
    def read(self):
        with self.store.tx(self.p) as c:
            rows=[r['data'] for r in c.execute('SELECT data FROM sugan_harness_events WHERE job_id=%s AND user_id=%s ORDER BY sequence',(self.job['id'],self.p.user)).fetchall()]
        previous='0'*64
        for i,row in enumerate(rows):
            if row['sequence']!=i+1 or row['previous']!=previous or row['sha256']!=digest({k:v for k,v in row.items() if k!='sha256'}):
                raise DeskError('Shared harness journal integrity failed.')
            previous=row['sha256']
        return rows
    def append(self,event,**data):
        # Snapshot sandbox output before acknowledging a committed local write.
        # An interrupted intent without a committed receipt is never replayed.
        if event=='tool_committed' and data.get('effect')=='write':self.save_files()
        with self.store.tx(self.p) as c:
            self.store._fence(c,self.job['id'],self.job['lease_token'])
            row=c.execute('SELECT checkpoint FROM sugan_jobs WHERE id=%s FOR UPDATE',(self.job['id'],)).fetchone()
            previous=c.execute('SELECT sequence,data FROM sugan_harness_events WHERE job_id=%s ORDER BY sequence DESC LIMIT 1',(self.job['id'],)).fetchone()
            sequence=previous['sequence']+1 if previous else 1
            value={'sequence':sequence,'previous':previous['data']['sha256'] if previous else '0'*64,
                'at':datetime.now(timezone.utc).isoformat(),'event':event,**data}
            value['sha256']=digest(value)
            used=c.execute('SELECT COALESCE(sum(octet_length(data::text)),0) AS n FROM sugan_harness_events WHERE job_id=%s',(self.job['id'],)).fetchone()['n']
            if len(encode(value))>self.MAX_EVENT or used+len(encode(value))>self.MAX_LOG:raise DeskError('Shared harness journal budget exceeded.')
            c.execute('INSERT INTO sugan_harness_events(tenant_id,job_id,user_id,sequence,data) VALUES(%s,%s,%s,%s,%s)',(self.p.tenant,self.job['id'],self.p.user,sequence,j(value)))
            if event=='checkpoint':
                c.execute('UPDATE sugan_jobs SET checkpoint=%s WHERE id=%s',(j({**row['checkpoint'],'harness_state':data['state']}),self.job['id']))
        if event not in {'checkpoint','audit','tool_committed'}:
            self.store.event(self.p,str(self.job['id']),'progress',{'phase':'harness','event':event,
                **{k:v for k,v in data.items() if k in {'tool','call_id','request','decision','network','cleanup'}}},self.job['lease_token'])
        return value
    def approval(self,call,policy_hash):
        request=digest({'call':call,'policy':policy_hash})
        decision=self.store.approval(self.p,str(self.job['id']),request)
        if decision and not any(r['event']=='approval_decision' and r['request']==request for r in self.read()):
            self.append('approval_decision',request=request,decision='approve' if decision['action']=='approve' else 'deny',actor=decision['actor'],identity='authenticated server-owned membership')
        return super().approval(call,policy_hash)
    def save_files(self):
        files={};size=0
        for path in sorted(self.work.rglob('*')):
            if path.is_symlink() or path.is_junction():raise DeskError('Sandbox output link rejected.')
            if path.is_file():
                raw=path.read_bytes();size+=len(raw)
                if size>2_000_000 or len(files)>=100:raise DeskError('Shared sandbox artifact budget reached.')
                files[path.relative_to(self.work).as_posix()]=base64.b64encode(raw).decode('ascii')
        ref=self.artifacts.put({'files':files})
        state=self.store.job(self.p,str(self.job['id']))['checkpoint']
        self.store.checkpoint(self.p,str(self.job['id']),{**state,'sandbox_files':{'handle':ref['handle'],'sha256':ref['sha256']}},self.job['lease_token'])


def restore_files(artifacts,reference,work):
    if not reference:return
    value=read_artifact(artifacts,reference);size=0
    for name,encoded in value['files'].items():
        path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or ':' in name or '\\' in name:raise DeskError('Shared sandbox path rejected.')
        raw=base64.b64decode(encoded,validate=True);size+=len(raw)
        if size>2_000_000 or len(value['files'])>100:raise DeskError('Shared sandbox restore budget exceeded.')
        target=work.joinpath(*path.parts)
        if target.is_symlink() or target.is_junction():raise DeskError('Shared sandbox restore link rejected.')
        target.parent.mkdir(parents=True,exist_ok=True);atomic_write(target,raw)


def wrap(original,settings,store,p,job,history):
    question=job['payload']['message']
    explicit=re.match(r'(?is)^(?:run|execute|use)\b.{0,120}\b(?:python|code|skill|delay-apology|monthly-order-report)\b',question.strip())
    draft=re.match(r'(?is)^(?:draft|write|compose)\b.{0,120}\b(?:apology|monthly.order.report)\b',question.strip())
    if not (explicit or draft):return original,None
    p.require('sandbox:run')
    if classify(question)['suspicious'] or not settings.sandbox_image:raise DeskError('Explicit authorized sandbox configuration is required.')
    work=settings.root/'sandboxes'/p.authority_key/str(job['payload']['session_id'])/str(job['id'])/'work'
    work.mkdir(parents=True,exist_ok=True)
    if os.name!='nt':work.chmod(0o777)  # Only this isolated, non-secret work mount.
    artifacts=PostgresArtifacts(store,p,str(job['id']));journal=PGJournal(store,p,job,artifacts,work)
    current=store.job(p,str(job['id']))['checkpoint'];state=current.get('harness_state')
    saved=store.session(p,job['payload']['session_id'])
    # Accepted previous-turn files are optional input; rejected-turn files stay
    # isolated in that job's context. Resume restores exact committed job files.
    reference=current.get('sandbox_files') or saved['state'].get('sandbox_files')
    if reference:
        owner=current.get('sandbox_files') is not None
        restore_files(artifacts if owner else PostgresArtifacts(store,p,saved['state']['sandbox_job'],read_only=True),reference,work)
    skills=Skills(ROOT/'skills');instructions=(ROOT/'AGENTS.md').read_text(encoding='utf-8')
    if len(instructions.encode())>32768:raise DeskError('Startup project instructions exceed the harness budget.')
    rows=store.orders(p) if 'orders:read' in p.scopes else []
    references=work.parent/'references.json'
    atomic_write(references,encode({'orders':[{'id':r.get('order_id',r.get('id'))} for r in rows]}))
    permissions={t['toolSpec']['name']:{'effect':'read','decision':'allow'} for t in original.configuration()['tools']}
    permissions.update({name:{'effect':'read','decision':'allow'} for name in original.catalog})
    permissions.update({name:{'effect':'write' if name in {'sandbox_run','skill_run'} else 'read',
        'decision':'ask' if name in {'sandbox_run','skill_run'} else 'allow'} for name in LOCAL})
    policy=Policy({'version':1,'mode':'ask-on-write','tools':permissions})
    journal.bind({'authority':p.authority_key,'question':question,'history':digest(history),'release':settings.release,
        'policy':policy.hash,'skills':{k:v['sha256'] for k,v in skills.discover().items()},'instructions':digest(instructions),
        'references':digest(rows),'configuration':digest(original.configuration()),'image':settings.sandbox_image})
    sandbox=Sandbox(work,settings.sandbox_image,event=journal.append)
    if settings.docker_executable:sandbox.executable=settings.docker_executable
    sandbox.preflight();reap_interrupted(sandbox,journal.read())
    def before(call):
        reject_secrets(call['input'])
        if call['name']=='skill_run' and call['input'].get('name')=='delay-apology':
            args=call['input']['arguments'];store.order(p,args['order_id']);outgoing(p,args['recipient'],args['body'])
        if call['name']=='skill_run' and call['input'].get('name')=='monthly-order-report':
            args=call['input']['arguments'];month=args.get('month')
            if not isinstance(month,str) or month not in question:raise DeskError('A literal requested month is required.')
            expected=[]
            for row in rows:
                date=row.get('order_date') or row.get('date')
                if not date:raise DeskError('Order date is unknown; do not invent a month for the report.')
                if date[:7]==month:expected.append({'id':row.get('order_id',row.get('id')),'date':date,'currency':row['currency'],'total':row['total']})
            if sorted(args.get('orders',[]),key=lambda r:r['id'])!=sorted(expected,key=lambda r:r['id']):raise DeskError('Report rows differ from the complete authorized monthly source.')
        return call
    harness=HarnessRegistry(original,journal,policy,skills,sandbox,instructions,Verifier(references,work,False),pre_hooks=(before,))
    if state:
        skills.loaded=dict(state.get('loaded_skills',{}))
        for key,value in state.get('base_state',{}).items():setattr(original,key,deepcopy(value))
        for key,value in state.get('context_state',{}).items():setattr(original,key,deepcopy(value))
    harness.hosted_journal=journal
    return harness,state
