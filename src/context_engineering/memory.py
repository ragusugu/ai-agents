"""Customer-bound SQLite operational preferences and transactional revision audit."""
from datetime import datetime, timezone
from contextlib import contextmanager
import hashlib
from pathlib import Path
import re
import sqlite3


ALLOWED = {
    'preferred_courier': ('DHL', 'FedEx', 'UPS', 'USPS', 'Royal Mail', 'DTDC', 'Blue Dart'),
    'contact_channel': ('email', 'phone'),
    'delivery_window': ('morning', 'afternoon', 'business_hours'),
}


class Memory:
    def __init__(self, database, customer):
        if not isinstance(customer, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', customer):
            raise ValueError('Configure an explicit 1–64 character customer scope, never infer it from the prompt.')
        self.scope = hashlib.sha256(customer.encode('utf-8')).hexdigest()
        configured_path = Path(database)
        if configured_path.is_symlink():
            raise ValueError('Memory database cannot be a symbolic link.')
        self.database = configured_path.resolve()
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS preferences (scope TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, revision INTEGER NOT NULL, source_session TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(scope,key))')
            db.execute('CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, scope TEXT NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL, operation TEXT NOT NULL, value_sha256 TEXT NOT NULL, source_session TEXT NOT NULL, at TEXT NOT NULL)')

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA synchronous=FULL')
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def validate_key(key):
        if key not in ALLOWED:
            raise ValueError('Only explicitly allowed operational preference fields may be stored/read.')

    def read(self, key):
        self.validate_key(key)
        with self.connect() as db:
            row = db.execute('SELECT key,value,revision,source_session,updated_at FROM preferences WHERE scope=? AND key=?', (self.scope, key)).fetchone()
        return {'found': row is not None, 'preference': dict(row) if row else None}

    def write(self, key, value, source_session, *, expected_revision=0):
        self.validate_key(key)
        if value not in ALLOWED[key]:
            raise ValueError('Value is outside the closed operational preference vocabulary. Raw messages, addresses, credentials, payment data and private reasoning must never be stored.')
        # Provenance is an opaque generated session ID, not arbitrary source text.
        if not isinstance(source_session, str) or not re.fullmatch(r'[0-9a-f]{32}', source_session):
            raise ValueError('source_session must be an opaque 32-character hexadecimal session ID.')
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError('Expected revision must be a nonnegative integer.')
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT revision FROM preferences WHERE scope=? AND key=?', (self.scope, key)).fetchone()
            revision = previous['revision'] if previous else 0
            if revision != expected_revision:
                raise ValueError('Memory revision conflict; read the current value before updating. No write occurred.')
            revision += 1
            db.execute('INSERT INTO preferences VALUES (?,?,?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET value=excluded.value,revision=excluded.revision,source_session=excluded.source_session,updated_at=excluded.updated_at',
                       (self.scope, key, value, revision, source_session, now))
            db.execute('INSERT INTO audit(scope,key,revision,operation,value_sha256,source_session,at) VALUES (?,?,?,?,?,?,?)',
                       (self.scope, key, revision, 'create' if revision == 1 else 'update', hashlib.sha256(value.encode()).hexdigest(), source_session, now))
        return {'key': key, 'value': value, 'revision': revision, 'source_session': source_session, 'updated_at': now, 'stored': True}

    def audit(self, after=0, limit=20):
        if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError('Audit page must use after>=0 and limit 1..20.')
        with self.connect() as db:
            rows = db.execute('SELECT id,key,revision,operation,value_sha256,source_session,at FROM audit WHERE scope=? AND id>? ORDER BY id LIMIT ?', (self.scope, after, limit+1)).fetchall()
        return {'entries': [dict(r) for r in rows[:limit]], 'next_after': rows[limit-1]['id'] if len(rows) > limit else None}
