"""Feature-scoped read-only enumeration, isolated fixture adapter and outbox tool."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from pydantic import Field
from model import DeskError
from tool_calling.backends import Backends, ROOT, ToolError
from tool_calling.contracts import Input, DEFINITIONS
from tool_calling.registry import Registry
from .drafting import DraftInput, write_draft


class ListInput(Input):
    customer: str = Field(min_length=1, max_length=200, description='Exact customer name supplied by the user/context; never guess.')
    cursor: int = Field(default=0, ge=0, le=1000000)
    limit: int = Field(default=20, ge=1, le=20)
    delayed_more_than_days: int | None = Field(default=None, ge=0, le=3650,
        description='Optional strict elapsed-24-hour-day delay filter. Requires explicit promised dates; unknown dates remain unknown.')


EXTRA = {
    'list_orders': (ListInput, 'List one exact customer’s local orders with bounded deterministic pages, totals and continuation. In isolated fixture mode, returns labelled synthetic promised dates and fixed UTC reference time; current canonical DB has no promises, so lateness is unknown. Never infer delay from order age. Read every matching page or report partial coverage; no writes.'),
    'draft_email': (DraftInput, 'Save an apology/email as a local UTF-8 outbox draft ONLY; NEVER send it. Use an explicit known recipient, subject and full body with real returned policy citations. Missing recipient requires clarification. Returns sent=false and a durable content-deduplicated receipt. No network, overwrite, attachments or email sending.'),
}


def tool_config(definitions=None):
    return {'tools': [{'toolSpec': {'name': name, 'description': description,
            'inputSchema': {'json': contract.model_json_schema()}}}
            for name, (contract, description) in (definitions if definitions is not None else {**DEFINITIONS, **EXTRA}).items()]}


class AgentBackends(Backends):
    def __init__(self, *, fixture_path=None, outbox=None, **kwargs):
        super().__init__(**kwargs)
        self.fixture_path = Path(fixture_path).resolve() if fixture_path else None
        self.fixture = None
        if self.fixture_path is not None:
            try:
                self.fixture = json.loads(self.fixture_path.read_text(encoding='utf-8'))
                f = self.fixture
                if not isinstance(f, dict) or f.get('kind') != 'isolated_synthetic_C7_test_fixture' or f.get('schema_version') != 1:
                    raise ValueError('unrecognized fixture')
                for key in ('orders', 'order_items', 'stock_snapshots'):
                    if not isinstance(f.get(key), list) or any(not isinstance(r, dict) for r in f[key]): raise ValueError('invalid fixture rows')
                if not isinstance(f.get('customer'), str) or not isinstance(f.get('recipient_provenance'), dict) or not isinstance(f.get('synthetic_promised_delivery_at'), dict):
                    raise ValueError('missing fixture context')
                for value in [f['reference_time'], *f['synthetic_promised_delivery_at'].values()]:
                    if value is not None and datetime.fromisoformat(value.replace('Z', '+00:00')).tzinfo is None:
                        raise ValueError('fixture timestamp must include timezone')
            except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError) as exc:
                raise DeskError('Invalid/unavailable C7 fixture; no fallback to canonical data and no source mutation.') from exc
        self.outbox = Path(outbox) if outbox else ROOT/'save'/'outbox'
        self.receipts = []
        self.uncertain_effects = []
        self.before_write = None
        self.policy_check = None
        self._pinned = self.fingerprints()

    def fingerprints(self):
        files = [self.data_dir/'orders.db', self.data_dir/'catalog.csv', *sorted((self.data_dir/'policies').glob('*.md'))]
        if self.fixture_path: files.append(self.fixture_path)
        # Snapshot the index manifest; C5 checks its config/source/chunk snapshot.
        from advanced_rag.ingest import advanced_directory
        directory = advanced_directory(self.db_dir)
        files.append(directory/'desk-policies.json')
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}

    def assert_snapshot(self):
        if self.fingerprints() != self._pinned:
            raise ToolError('source_changed', 'Run source snapshot changed; stop and explicitly start a new run.')

    def accept_ingest_snapshot(self, receipt):
        """Accept only a host-validated ingest update to this run's bound index.

        Keep every other original source pin, even if it changes during this check.
        This is called by the local workflow boundary, never by a model/tool result.
        """
        from advanced_rag.ingest import advanced_directory
        directory = advanced_directory(self.db_dir)
        manifest = directory/'desk-policies.json'
        key = str(manifest)
        current = self.fingerprints()
        others = lambda values: {k: v for k, v in values.items() if k != key}
        if others(current) != others(self._pinned):
            raise ToolError('source_changed', 'Unrelated source changed during local ingest; run stopped.')
        try:
            if not isinstance(receipt, dict) or receipt.get('local_only') is not True:
                raise ValueError('ingest receipt is not a local completion')
            target = Path(receipt['db_dir']).resolve()
            bound = target == directory.resolve()
            if not bound and current.get(key) != self._pinned.get(key):
                raise ValueError('another ingest target cannot refresh this bound index')
            raw = (target/'desk-policies.json').read_bytes()
            saved = json.loads(raw)
            if (not isinstance(saved, dict) or not isinstance(receipt.get('fingerprint'), str)
                    or saved.get('fingerprint') != receipt['fingerprint']
                    or (bound and hashlib.sha256(raw).hexdigest() != current.get(key))):
                raise ValueError('ingest manifest/receipt changed or did not match')
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise ToolError('source_changed', 'Could not verify the local ingest index update; run stopped.') from exc
        if bound:
            self._pinned[key] = current[key]

    def provenance(self):
        return {'kind': 'isolated synthetic test supplement', 'file': self.fixture_path.name,
                'sha256': self._pinned[str(self.fixture_path)],
                'warning': 'Promised dates and controlled stock are synthetic; not canonical/historical/live inventory.'}

    def get_order(self, order_id):
        if not self.fixture: return super().get_order(order_id)
        row = next((r for r in self.fixture['orders'] if r['order_id'] == order_id), None)
        if row is None: raise ToolError('not_found', 'No order in the selected isolated fixture.')
        return {'order': row, 'items': [r for r in self.fixture['order_items'] if r['order_id'] == order_id],
                'promised_delivery_at': self.fixture['synthetic_promised_delivery_at'].get(order_id),
                'source': self.provenance()}

    def check_stock(self, sku):
        if not self.fixture: return super().check_stock(sku)
        row = next((r for r in self.fixture['stock_snapshots'] if r['sku'] == sku), None)
        if row is None: raise ToolError('not_found', 'No stock snapshot for that SKU in the selected fixture.')
        return {'sku': sku, 'quantity': row['fixture_stock_qty'], 'selling_unit': row['selling_unit'],
                'source': self.provenance(), 'origin': row['origin'], 'stock_kind': 'controlled TEST snapshot, no restock history'}

    def search_policies(self, query):
        result = super().search_policies(query)
        # Diagnostic ranks/provenance are not source passages. Preserve them
        # completely on disk, keeping every returned passage unchanged in replay.
        trace = result.pop('trace')
        raw = json.dumps(trace, ensure_ascii=False, allow_nan=False).encode('utf-8')
        digest = hashlib.sha256(raw).hexdigest()
        directory = ROOT/'.desk/agent-retrieval'
        directory.mkdir(parents=True, exist_ok=True)
        path = directory/(uuid.uuid4().hex+'.json')
        with path.open('xb') as stream:
            stream.write(raw); stream.flush()
            import os
            os.fsync(stream.fileno())
        result['retrieval'] = {'query': query, 'selected': [p['id'] for p in result['passages']],
            'diagnostic_trace_artifact': path.name, 'diagnostic_trace_sha256': digest,
            'diagnostic_trace_bytes': len(raw), 'passages_unchanged': True}
        return result

    def list_orders(self, customer, cursor, limit, delayed_more_than_days):
        if self.fixture:
            orders = [r for r in self.fixture['orders'] if r['customer'] == customer]
            reference = self.fixture['reference_time']
            promises = self.fixture['synthetic_promised_delivery_at']
            recipient = self.fixture['recipient_provenance'] if customer == self.fixture['customer'] else None
            source = self.provenance()
        else:
            with closing(sqlite3.connect((self.data_dir/'orders.db').resolve().as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
                db.row_factory = sqlite3.Row
                orders = [dict(r) for r in db.execute('SELECT order_id,customer,status,order_date,ship_date,delivered_date FROM orders WHERE customer=? ORDER BY order_id', (customer,))]
            reference = datetime.now(timezone.utc).isoformat()
            promises, recipient = {}, None
            source = {'kind': 'canonical read-only SQLite; no promised-delivery/recipient fields'}
        reference_date = datetime.fromisoformat(reference.replace('Z', '+00:00'))
        rows, unknown = [], 0
        for row in sorted(orders, key=lambda r: r['order_id']):
            promised = promises.get(row['order_id'])
            active = row['status'] in {'Pending', 'Processing', 'Shipped'}
            seconds = (reference_date-datetime.fromisoformat(promised.replace('Z', '+00:00'))).total_seconds() if promised else None
            if active and seconds is None: unknown += 1
            if delayed_more_than_days is not None and (not active or seconds is None or seconds <= delayed_more_than_days*86400): continue
            rows.append({**row, 'promised_delivery_at': promised, 'delay_seconds': seconds,
                         'delay_known': seconds is not None, 'active': active})
        return {'orders': rows[cursor:cursor+limit], 'total_matches': len(rows),
                'returned': len(rows[cursor:cursor+limit]), 'next_cursor': cursor+limit if cursor+limit < len(rows) else None,
                'unknown_active_promises': unknown, 'source_customer_orders': len(orders),
                'reference_time': reference, 'recipient': recipient, 'source': source}

    def draft_email(self, to, subject, body):
        if self.policy_check: self.policy_check(body)
        try:
            receipt = write_draft(self.outbox, DraftInput(to=to, subject=subject, body=body), before_publish=self.before_write)
        except ToolError as exc:
            if exc.code == 'draft_write_failed':
                self.uncertain_effects.append({'tool': 'draft_email', 'state': 'inspect_outbox_before_resume', 'sent': False})
            raise
        self.receipts.append(receipt)  # Survives a later result-log/synthesis failure.
        return receipt


class AgentRegistry(Registry):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.definitions = {**DEFINITIONS, **EXTRA}

    def record(self, event):
        # No full draft body or retrieved text is dumped to the audit trace.
        value = dict(event)
        for key in ('input', 'result'):
            if key in value:
                raw = json.dumps(value[key], ensure_ascii=False, allow_nan=False).encode('utf-8')
                value[key+'_bytes'] = len(raw)
                if key == 'result' or value.get('tool') == 'draft_email' or len(raw) > 1200:
                    value[key] = {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        super().record(value)
