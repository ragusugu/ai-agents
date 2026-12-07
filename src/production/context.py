"""Owner-scoped C9 artifacts backed by PostgreSQL, reusable across workers."""
import hashlib
import re

from context_engineering.artifacts import Artifacts, encode
from identity import AccessError
from model import DeskError
from production.store import j, uid


def validate_notes(value):
    if not isinstance(value, dict) or set(value) != {'decisions', 'open_items', 'ids'} or any(
        not isinstance(v, list) or len(v) > 12 or any(
            not isinstance(x, str) or not x.strip() or len(x) > 160 for x in v) for v in value.values()
    ) or len(encode(value)) > 4096:
        raise ValueError('Scratchpad requires three bounded lists of short entries.')
    return value


class PostgresArtifacts:
    MAX_BYTES = Artifacts.MAX_BYTES
    MAX_ITEM = Artifacts.MAX_ITEM
    PAGE_CHARS = Artifacts.PAGE_CHARS

    def __init__(self, store, principal, session_id, *, read_only=False):
        self.store, self.p, self.session_id = store, principal, uid(session_id)
        # A locator for reports only. It grants no filesystem or database access.
        self.directory = 'postgres-context:'+self.session_id
        store.session(principal, self.session_id)
        with store.tx(principal) as c:
            if not read_only:
                c.execute('INSERT INTO sugan_contexts(tenant_id,session_id,user_id) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',
                          (principal.tenant, self.session_id, principal.user))
            self._context(c)

    def _context(self, c, lock=False):
        row = c.execute('SELECT * FROM sugan_contexts WHERE session_id=%s AND user_id=%s'+(' FOR UPDATE' if lock else ''),
                        (self.session_id, self.p.user)).fetchone()
        if not row: raise AccessError('Unknown context.', 404)
        return row

    def put(self, value):
        raw = encode(value)
        digest = hashlib.sha256(raw).hexdigest(); handle = 'payload_'+digest
        if len(raw) > self.MAX_ITEM: raise DeskError('Context artifact item exceeds storage budget.')
        with self.store.tx(self.p) as c:
            row = self._context(c, lock=True)
            old = c.execute('SELECT raw FROM sugan_context_payloads WHERE session_id=%s AND handle=%s AND user_id=%s',
                            (self.session_id, handle, self.p.user)).fetchone()
            if old:
                if bytes(old['raw']) != raw: raise DeskError('Context artifact integrity failure.')
            else:
                if row['written']+len(raw) > self.MAX_BYTES: raise DeskError('Context artifact storage budget exceeded.')
                c.execute('INSERT INTO sugan_context_payloads(tenant_id,session_id,user_id,handle,raw) VALUES(%s,%s,%s,%s,%s)',
                          (self.p.tenant, self.session_id, self.p.user, handle, raw))
                c.execute('UPDATE sugan_contexts SET written=written+%s WHERE session_id=%s AND user_id=%s',
                          (len(raw), self.session_id, self.p.user))
        return {'handle': handle, 'sha256': digest, 'bytes': len(raw), 'characters': len(raw.decode('utf-8'))}

    def read(self, handle, offset=0, length=PAGE_CHARS):
        if not isinstance(handle, str) or not re.fullmatch(r'payload_[0-9a-f]{64}', handle): raise ValueError('Unknown context handle.')
        if type(offset) is not int or offset < 0 or type(length) is not int or not 1 <= length <= self.PAGE_CHARS:
            raise ValueError('Invalid character page offset/length.')
        with self.store.tx(self.p) as c:
            self._context(c)
            row = c.execute('SELECT raw FROM sugan_context_payloads WHERE session_id=%s AND handle=%s AND user_id=%s',
                            (self.session_id, handle, self.p.user)).fetchone()
        if not row: raise ValueError('Unknown context handle.')
        raw = bytes(row['raw'])
        if len(raw) > self.MAX_ITEM or hashlib.sha256(raw).hexdigest() != handle[8:]: raise DeskError('Context artifact integrity failure.')
        text = raw.decode('utf-8')
        if offset > len(text): raise ValueError('Page offset exceeds payload characters.')
        end = min(offset+length, len(text))
        return {'handle': handle, 'sha256': handle[8:], 'offset': offset, 'text': text[offset:end],
                'next_offset': end if end < len(text) else None, 'characters': len(text)}

    def write_notes(self, value):
        validate_notes(value)
        with self.store.tx(self.p) as c:
            self._context(c, lock=True)
            c.execute('UPDATE sugan_contexts SET notes=%s WHERE session_id=%s AND user_id=%s',
                      (j(value), self.session_id, self.p.user))

    def read_notes(self):
        with self.store.tx(self.p) as c: value = self._context(c)['notes']
        try: return validate_notes(value)
        except (ValueError, TypeError) as exc: raise DeskError('Stored scratchpad is invalid.') from exc
