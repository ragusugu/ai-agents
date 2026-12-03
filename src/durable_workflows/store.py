"""Transactional local approvals, transitions and idempotent MOCK effects."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import uuid
from harness.journal import digest
from model import DeskError
from .contracts import money
from agent_loop.limits import usage_charge


def utc():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root/'workflow.sqlite3'
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,binding TEXT NOT NULL,created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,run TEXT NOT NULL,at TEXT NOT NULL,node TEXT NOT NULL,event TEXT NOT NULL,data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS decisions(request TEXT PRIMARY KEY,run TEXT NOT NULL,payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS effects(key TEXT PRIMARY KEY,run TEXT NOT NULL,kind TEXT NOT NULL,hash TEXT NOT NULL,payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS usage(run TEXT PRIMARY KEY,requests INTEGER NOT NULL,tokens INTEGER NOT NULL,unknown INTEGER NOT NULL);
            ''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA synchronous=FULL')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def bind(self, run, binding, *, create=False):
        encoded = json.dumps(binding, sort_keys=True)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT binding FROM runs WHERE id=?', (run,)).fetchone()
            if row is None:
                if not create:
                    raise DeskError('Unknown workflow run.')
                db.execute('INSERT INTO runs VALUES(?,?,?)', (run, encoded, utc()))
            elif create or row['binding'] != encoded:
                raise DeskError('Run already exists or workflow configuration/source changed; start a new run.')

    def event(self, run, node, event, **data):
        with self.db() as db:
            db.execute('INSERT INTO events(run,at,node,event,data) VALUES(?,?,?,?,?)',
                       (run, utc(), node, event, json.dumps(data, sort_keys=True)))

    def timeline(self, run):
        with self.db() as db:
            return [dict(r, data=json.loads(r['data'])) for r in db.execute('SELECT * FROM events WHERE run=? ORDER BY seq', (run,))]

    def decide(self, run, request, action, actor, amount=None):
        if action not in {'approve', 'reject', 'edit'} or not isinstance(actor, str) or not actor.strip() or len(actor)>200:
            raise DeskError('Explicit local actor and approve/reject/edit decision required.')
        if (action == 'edit') != (amount is not None):
            raise DeskError('Only edit decisions accept an amount.')
        value = {'action': action, 'actor': actor, 'amount': money(amount) if amount is not None else None}
        encoded = json.dumps(value, sort_keys=True)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT run,payload FROM decisions WHERE request=?', (request,)).fetchone()
            if row:
                if row['run'] != run or row['payload'] != encoded:
                    raise DeskError('Conflicting approval decision.')
                return json.loads(row['payload'])
            db.execute('INSERT INTO decisions VALUES(?,?,?)', (request, run, encoded))
        self.event(run, 'approval', 'decision', request=request, **value)
        return value

    def decision(self, run, request):
        with self.db() as db:
            row = db.execute('SELECT payload FROM decisions WHERE run=? AND request=?', (run, request)).fetchone()
            return json.loads(row['payload']) if row else None

    def effect(self, run, kind, payload):
        key = digest({'run': run, 'kind': kind})
        hashed = digest(payload)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT hash,payload FROM effects WHERE key=?', (key,)).fetchone()
            if row:
                if row['hash'] != hashed:
                    raise DeskError('Idempotency key argument conflict; no repeated effect.')
                return json.loads(row['payload'])
            if kind == 'refund':
                amount, ceiling = Decimal(money(payload['amount'])), Decimal(money(payload['ceiling']))
                prior = [json.loads(r['payload']) for r in db.execute("SELECT payload FROM effects WHERE kind='refund'")]
                refunded = sum((Decimal(r['amount']) for r in prior if r['order_key'] == payload['order_key']), Decimal(0))
                if amount + refunded > ceiling:
                    raise DeskError('Refund exceeds remaining mock paid balance.')
            elif kind == 'notification':
                receipt = db.execute("SELECT payload FROM effects WHERE run=? AND kind='refund'", (run,)).fetchone()
                if not receipt or json.loads(receipt['payload'])['receipt'] != payload['refund_receipt']:
                    raise DeskError('Notification requires a successful matching refund receipt.')
            else:
                raise DeskError('Unknown effect kind.')
            result = {**payload, 'receipt': uuid.uuid4().hex, 'mock': True, 'sent': False}
            db.execute('INSERT INTO effects VALUES(?,?,?,?,?)', (key, run, kind, hashed, json.dumps(result, sort_keys=True)))
            db.execute('INSERT INTO events(run,at,node,event,data) VALUES(?,?,?,?,?)',
                       (run, utc(), kind, 'effect_committed', json.dumps({'receipt': result['receipt'], 'idempotency_key': key})))
            return result

    def effects(self, run):
        with self.db() as db:
            return [dict(r, payload=json.loads(r['payload'])) for r in db.execute('SELECT * FROM effects WHERE run=?', (run,))]

    def reserve_request(self, run, limit=24, token_limit=100000):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM usage WHERE run=?', (run,)).fetchone()
            if row and (row['requests'] >= limit or row['tokens'] >= token_limit):
                raise DeskError('Workflow provider budget exhausted or prior usage uncertain.')
            if row:
                db.execute('UPDATE usage SET requests=requests+1,unknown=unknown+1 WHERE run=?', (run,))
            else:
                db.execute('INSERT INTO usage VALUES(?,1,0,1)', (run,))

    def settle_request(self, run, usage):
        if not isinstance(usage, dict) or any(type(usage.get(k)) is not int or usage[k]<0 for k in ('inputTokens', 'outputTokens')):
            raise DeskError('Provider usage missing; workflow budget frozen.')
        with self.db() as db:
            db.execute('UPDATE usage SET tokens=tokens+?,unknown=unknown-1 WHERE run=?', (usage_charge(usage), run))

    def assert_settled(self, run):
        with self.db() as db:
            row = db.execute('SELECT unknown FROM usage WHERE run=?', (run,)).fetchone()
            if row and row['unknown']:
                raise DeskError('Prior provider usage is uncertain; automatic continuation frozen.')
