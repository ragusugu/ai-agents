"""Immutable prompt/config candidates, offline gates and atomic rollout pointers.

Only the deployer database role can write these global, non-secret tables.
Rollback changes prompt/config selection, never code, identity or host policy.
"""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
from concurrent.futures import Future
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator

from guardrails.policy import classify
from model import DeskError
from production.store import Conflict,digest,j

ROOT=Path(__file__).resolve().parents[2]
POLICY_FILES=('identity.py','guardrails/policy.py','guardrails/registry.py','guardrails/mcp.py',
    'agent_loop/engine.py','model.py','gateway.py','production/protocol.py','production/mcp_auth.py',
    'production/mcp_service.py','production/refund.py','production/store.py','production/api.py','production/worker.py','production/agent.py')
POLICY_FILES=tuple(sorted(set(POLICY_FILES)|{'production/'+p.name for p in (ROOT/'src/production').glob('*.py')}|
    {'harness/'+p.name for p in (ROOT/'src/harness').glob('*.py')}|{'production/schema.sql','configuration.py','context_engineering/policy.py'}))
GATE_TESTS=('test_session_integrity.py','test_gateway_protocol.py','test_release_contract.py')


_digest_lock=threading.Lock()
_digest_inflight=None


def _read_policy_digest():
    # Bind the complete shipped implementation, shared schema/skills, pinned
    # dependencies and the actual gate definitions, not just selected wrappers.
    files={ROOT/'AGENTS.md',ROOT/'requirements.txt',*(ROOT/'tests'/name for name in GATE_TESTS)}
    for directory,suffixes in ((ROOT/'src',{'.py','.sql'}),(ROOT/'skills',{'.py','.md','.json'})):
        files.update(path for path in directory.rglob('*') if path.is_file() and path.suffix in suffixes)
    return digest({path.relative_to(ROOT).as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)})


def policy_digest():
    """Coalesce overlapping full-byte reads, without a TTL or persistent cache.

    Every call after a completed batch performs a new cryptographic source read.
    Concurrent admissions share only the read already in progress, avoiding a
    source-file IO stampede while retaining immediate sequential invalidation.
    """
    global _digest_inflight
    with _digest_lock:
        leader=_digest_inflight is None
        if leader:_digest_inflight=Future()
        future=_digest_inflight
    if not leader:return future.result()
    try:
        result=_read_policy_digest();future.set_result(result);return result
    except BaseException as exc:
        future.set_exception(exc);raise
    finally:
        with _digest_lock:_digest_inflight=None


class ReleaseConfig(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid',frozen=True)
    version:Literal[1]=1
    model:Literal['us.moonshotai.kimi-k3.1']='us.moonshotai.kimi-k3.1'
    prompt_suffix:str=Field(default='',max_length=4000)
    output_tokens:int=Field(default=1024,ge=1,le=2048)
    context_threshold:int=Field(default=8000,ge=4000,le=12000)

    @field_validator('prompt_suffix')
    @classmethod
    def no_credentials(cls,value):
        from guardrails.policy import SECRET
        if SECRET.search(value):raise ValueError('Credential-like release configuration is forbidden.')
        return value


class Releases:
    def __init__(self,store,*,allow_initial=False,namespace='desk'):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',namespace):raise DeskError('Invalid deployment namespace.')
        self.store,self.allow_initial,self.namespace=store,allow_initial,namespace
    def stage(self,name,config):
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,63}',name) or name in {'current','sugan-initial'}:raise DeskError('Explicit immutable release name required.')
        value=ReleaseConfig.model_validate(config).model_dump()
        manifest={'config':value,'policy_sha256':policy_digest()}
        manifest['sha256']=digest(manifest)
        with self.store.pool.connection() as c,c.transaction():
            old=c.execute('SELECT config FROM sugan_releases WHERE name=%s FOR UPDATE',(name,)).fetchone()
            if old and old['config']!=manifest:raise Conflict('Release name already has different immutable content.')
            if not old:c.execute('INSERT INTO sugan_releases(name,config) VALUES(%s,%s)',(name,j(manifest)))
        return {'name':name,**manifest}
    def get(self,name):
        with self.store.pool.connection() as c:row=c.execute('SELECT config FROM sugan_releases WHERE name=%s',(name,)).fetchone()
        if not row:raise DeskError('Unknown release.')
        value=row['config'];config=ReleaseConfig.model_validate(value['config']).model_dump()
        expected=digest({'config':config,'policy_sha256':value['policy_sha256']})
        if value['sha256']!=expected or value['policy_sha256']!=policy_digest():raise DeskError('Release integrity/host policy changed; reevaluate before deployment.')
        return {'name':name,**value}
    def evaluate(self,name):
        manifest=self.get(name)
        evidence={'profile':'service-offline-v1','kind':'local offline tests and static prompt safety, not live model quality',
            'release_sha256':manifest['sha256'],'policy_sha256':policy_digest(),'tests':[],
            'captured_at':datetime.now(timezone.utc).isoformat()}
        safe=not classify(manifest['config']['prompt_suffix'])['suspicious']
        evidence['static_prompt_safe']=safe
        if safe:
            for pattern in GATE_TESTS:
                command=[sys.executable,'-B','-X','utf8','-m','unittest','discover','-s','tests','-p',pattern,'-v']
                try:
                    run=subprocess.run(command,cwd=ROOT,capture_output=True,timeout=90)
                    output=run.stdout+run.stderr
                    match=re.search(rb'Ran (\d+) tests?',output);count=int(match[1]) if match else 0
                    evidence['tests'].append({'pattern':pattern,'exit':run.returncode,'count':count,
                        'output_sha256':hashlib.sha256(output).hexdigest()})
                except subprocess.TimeoutExpired:evidence['tests'].append({'pattern':pattern,'exit':None,'count':0,'timeout_seconds':90})
        passed=safe and len(evidence['tests'])==len(GATE_TESTS) and all(x['exit']==0 and x['count']>0 for x in evidence['tests'])
        with self.store.pool.connection() as c:
            c.execute('INSERT INTO sugan_release_evals(release,passed,evidence) VALUES(%s,%s,%s) ON CONFLICT(release) DO UPDATE SET passed=excluded.passed,evidence=excluded.evidence,created_at=now()',
                      (name,passed,j(evidence)))
        return {'passed':passed,**evidence}
    def gate(self,name):
        manifest=self.get(name)
        with self.store.pool.connection() as c:row=c.execute('SELECT passed,evidence FROM sugan_release_evals WHERE release=%s',(name,)).fetchone()
        if not row or not row['passed'] or row['evidence'].get('release_sha256')!=manifest['sha256'] or row['evidence'].get('policy_sha256')!=policy_digest():
            raise DeskError('Eval gate did not pass for this exact release and host policy.')
        return manifest
    def rollout(self,name,*,mode='active',percent=0):
        self.gate(name)
        if mode not in {'active','canary','shadow'} or type(percent)is not int or not 0<=percent<=100:raise DeskError('Invalid rollout mode or percentage.')
        if mode=='canary' and not 1<=percent<=50:raise DeskError('Canary must be1..50percent before promotion.')
        with self.store.pool.connection() as c,c.transaction():
            c.execute('INSERT INTO sugan_release_control(namespace) VALUES(%s) ON CONFLICT DO NOTHING',(self.namespace,))
            old=c.execute('SELECT * FROM sugan_release_control WHERE namespace=%s FOR UPDATE',(self.namespace,)).fetchone()
            if mode=='active':
                if old['active']!=name:c.execute('UPDATE sugan_release_control SET previous=active,active=%s,canary=NULL,canary_percent=0,shadow=NULL WHERE namespace=%s',(name,self.namespace))
            elif mode=='canary':
                if not old['active']:raise DeskError('An active baseline is required before a canary.')
                c.execute('UPDATE sugan_release_control SET canary=%s,canary_percent=%s WHERE namespace=%s',(name,percent,self.namespace))
            else:
                if not old['active']:raise DeskError('An active baseline is required before shadow evaluation.')
                c.execute('UPDATE sugan_release_control SET shadow=%s WHERE namespace=%s',(name,self.namespace))
        return {'name':name,'mode':mode,'percent':percent if mode=='canary' else None}
    def rollback(self):
        with self.store.pool.connection() as c,c.transaction():
            row=c.execute('SELECT * FROM sugan_release_control WHERE namespace=%s FOR UPDATE',(self.namespace,)).fetchone()
            if not row or not row['previous']:raise DeskError('No prior release is available for rollback.')
            self.gate(row['previous'])
            c.execute('UPDATE sugan_release_control SET active=previous,previous=active,canary=NULL,canary_percent=0,shadow=NULL WHERE namespace=%s',(self.namespace,))
            return {'active':row['previous'],'previous':row['active'],'host_policy_unchanged':True}
    def resolve(self,name='current',key=''):
        if name=='current':
            with self.store.pool.connection() as c:row=c.execute('SELECT * FROM sugan_release_control WHERE namespace=%s',(self.namespace,)).fetchone()
            if row and row['active']:
                name=row['canary'] if row['canary'] and int(hashlib.sha256(key.encode()).hexdigest()[:8],16)%100<row['canary_percent'] else row['active']
            elif self.allow_initial:return {'name':'sugan-initial','config':ReleaseConfig().model_dump(),'local_initial':True,'policy_sha256':policy_digest()}
            else:raise DeskError('No gated active release is configured.')
        if name=='sugan-initial' and self.allow_initial:return {'name':name,'config':ReleaseConfig().model_dump(),'local_initial':True,'policy_sha256':policy_digest()}
        return self.gate(name)
