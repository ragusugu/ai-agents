"""Fsynced append-only hash chain and OS-released single-writer session lock."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

from context_engineering.artifacts import encode
from model import DeskError


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


class Journal:
    MAX_EVENT = 2_000_000
    MAX_LOG = 100_000_000

    def __init__(self, root, identifier=None):
        identifier = identifier or uuid.uuid4().hex
        if not re.fullmatch('[0-9a-f]{32}', identifier):
            raise DeskError('Session ID must be 32 hexadecimal characters.')
        self.id = identifier
        self.folder = Path(root).resolve()/identifier
        if self.folder.is_symlink() or self.folder.is_junction():
            raise DeskError('Session directory cannot be a link.')
        self.folder.mkdir(parents=True,exist_ok=True)
        self.path = self.folder/'events.jsonl'
        self.locked = False

    @contextmanager
    def exclusive(self):
        if self.locked:raise DeskError('Session lock is not reentrant.')
        path=self.folder/'writer.lock'
        if path.is_symlink():raise DeskError('Session lock cannot be a link.')
        stream=path.open('a+b')
        try:
            try:
                if path.stat().st_size==0:
                    stream.write(b'0');stream.flush()
                stream.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:raise DeskError('Session is active in another process.') from exc
            self.locked=True
            yield self
        finally:
            if self.locked:
                stream.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(),fcntl.LOCK_UN)
                self.locked=False
            stream.close()

    def read(self):
        if not self.path.exists():return []
        if self.path.is_symlink() or self.path.stat().st_size>self.MAX_LOG:
            raise DeskError('Session log link/size rejected.')
        raw=self.path.read_bytes()
        if raw and not raw.endswith(b'\n'):
            raise DeskError('Interrupted final journal record; manual inspection required, never silently truncate.')
        rows=[];previous='0'*64
        try:
            for line in raw.splitlines():
                row=json.loads(line)
                content={k:v for k,v in row.items() if k!='sha256'}
                if row['sequence']!=len(rows)+1 or row['previous']!=previous or row['sha256']!=digest(content):
                    raise ValueError('chain')
                rows.append(row);previous=row['sha256']
        except (KeyError,ValueError,TypeError) as exc:raise DeskError('Session journal integrity failed.') from exc
        return rows

    def append(self,event,**data):
        if not self.locked:raise DeskError('Session writes require exclusive ownership.')
        rows=self.read()
        value={'sequence':len(rows)+1,'previous':rows[-1]['sha256'] if rows else '0'*64,
            'at':datetime.now(timezone.utc).isoformat(),'event':event,**data}
        value['sha256']=digest(value)
        raw=encode(value)+b'\n'
        size=self.path.stat().st_size if self.path.exists() else 0
        if len(raw)>self.MAX_EVENT or size+len(raw)>self.MAX_LOG:
            raise DeskError('Session event/log storage limit reached.')
        with self.path.open('ab',buffering=0) as stream:
            if stream.write(raw)!=len(raw):raise DeskError('Incomplete journal write; no further execution.')
            os.fsync(stream.fileno())
        return value

    def bind(self,binding):
        rows=self.read()
        if not rows:self.append('session_started',binding=binding)
        elif rows[0].get('binding')!=binding:
            raise DeskError('Resume binding changed (task/model/policy/skills/instructions/MCP/budgets). Start a new session.')

    def checkpoint(self):
        return next((r['state'] for r in reversed(self.read()) if r['event']=='checkpoint'),None)

    def operation(self,call):
        key=digest(call)
        records=[r for r in self.read() if r.get('call_id')==call['toolUseId'] and r['event'] in {'tool_intent','tool_committed'}]
        if any(r['call_sha256']!=key for r in records):raise DeskError('Resumed native call ID changed arguments.')
        completed=next((r for r in reversed(records) if r['event']=='tool_committed'),None)
        if completed:return completed['result']
        if records:raise DeskError('Uncertain interrupted tool effect; inspect before resuming. Automatic replay forbidden.')
        return None

    def approval(self,call,policy_hash):
        request=digest({'call':call,'policy':policy_hash})
        decisions=[r for r in self.read() if r['event']=='approval_decision' and r['request']==request]
        if decisions:return request,decisions[-1]['decision']
        if not any(r['event']=='approval_requested' and r['request']==request for r in self.read()):
            self.append('approval_requested',request=request,call_id=call['toolUseId'],tool=call['name'],
                arguments_sha256=digest(call['input']))
        return request,None

    def decide(self,request,decision,actor):
        if decision not in {'approve','deny'} or not re.fullmatch('[A-Za-z0-9_-]{1,64}',actor):
            raise DeskError('Explicit approve/deny and a local actor label are required.')
        rows=self.read()
        if not any(r['event']=='approval_requested' and r['request']==request for r in rows):
            raise DeskError('No matching approval request in this session.')
        if any(r['event']=='approval_decision' and r['request']==request for r in rows):
            raise DeskError('Approval already decided; decisions cannot be overwritten.')
        self.append('approval_decision',request=request,decision=decision,actor=actor,
            identity='local operator simulation; not authenticated manager identity')
