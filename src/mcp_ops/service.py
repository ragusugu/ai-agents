"""Server-owned Meridian operations. No model clients or inference."""
from contextvars import ContextVar
import hashlib
import json
from pathlib import Path
import re
import time

from pydantic import ValidationError
from agent_loop.tools import AgentBackends, EXTRA
from agent_loop.drafting import DraftInput, write_draft
from tool_calling.backends import ToolError
from tool_calling.contracts import DEFINITIONS
from model import DeskError

DEFINITIONS = {**DEFINITIONS, **EXTRA}
META_KEY = 'desk/evidence-v1'
REQUEST_SNAPSHOT = ContextVar('meridian_request_snapshot', default=None)
REQUEST_DEADLINE = ContextVar('meridian_request_deadline', default=None)

WORKFLOW = '''You are helping with a Meridian customer request. Use the discovered tools
to enumerate every matching order page and inspect each relevant order and item.
Use actual returned stock snapshots and policy passages; preserve IDs, exact decimals,
units, source versions and explicitly synthetic fixture dates. Unknown promised dates
are unknown; order age does not establish lateness. Active overdue orders are Pending,
Processing or Shipped, strictly beyond the requested elapsed-day threshold. Stock is
a snapshot, not restock history or live availability. Use calculation results for maths;
stored discounted totals need not equal base price times quantity.
For a requested apology, save one consolidated customer-level draft unless the user
requests another cardinality. Use an explicit source-supported recipient; ask if absent.
Quote only actual returned policy text and cite [file.md#N]. Never invent a policy rule,
promise or ETA. Local drafting does not send email. Report actual receipts and partial
failures. Keep all requested item facts while keeping tool arguments concise.
Existing extraction/ingest workflows remain explicit Desk slash commands.
'''


class MeridianService:
    def __init__(self, *, fixture=None, outbox=None, db_dir=None, data_dir=None):
        self.options = dict(fixture_path=fixture, outbox=outbox, db_dir=db_dir, data_dir=data_dir)
        self.data_dir = Path(data_dir) if data_dir else Path(__file__).resolve().parents[2]/'data'
        self.db_dir = db_dir

    def inventory(self):
        directory = (self.data_dir/'policies').resolve()
        return {p.name: p for p in sorted(directory.glob('*.md'))
                if p.is_file() and not p.is_symlink() and p.resolve().parent == directory}

    def read_policy(self, filename, expected_sha=None):
        path = self.inventory().get(filename)
        if path is None:
            raise ToolError('not_found', 'Unknown policy resource; paths are not accepted.')
        raw = path.read_bytes()
        if expected_sha is not None and hashlib.sha256(raw).hexdigest() != expected_sha:
            raise ToolError('source_changed', 'Policy changed since resource discovery; restart the server.')
        return raw.decode('utf-8')

    def policy_evidence(self):
        # Resolve authoritative indexed citation IDs afresh; never rely on search-call memory.
        from advanced_rag.ingest import advanced_directory, inspect_snapshot
        from naive_rag.vector_store import PolicyStore, ingest_lock
        directory = advanced_directory(self.db_dir)
        with ingest_lock(directory):
            store = PolicyStore(directory)
            saved = json.loads(store.manifest_path.read_text(encoding='utf-8'))
            files, records, provenance = inspect_snapshot(store, saved['config'])
            for name, item in files.items():
                if item.get('kind') == 'policy' or any(
                        provenance[cid].get('kind') == 'policy' for cid in item['chunk_ids']):
                    raw = Path(item['source_path']).read_bytes()
                    if hashlib.sha256(raw).hexdigest() != item['sha256']:
                        raise ToolError('source_changed', 'Policy source changed; re-ingest before drafting.')
            return {cid: {'id': cid, 'text': text, 'source': meta['source_file'],
                          'sha256': hashlib.sha256(text.encode()).hexdigest()}
                    for cid, (text, meta) in records.items() if provenance[cid]['kind'] == 'policy'}

    def call(self, name, arguments, *, expected_snapshot=None):
        expected_snapshot = expected_snapshot or REQUEST_SNAPSHOT.get()
        metadata = {'version': 1, 'evidence': [], 'receipts': [], 'uncertain_effects': []}
        try:
            if name not in DEFINITIONS:
                raise ToolError('unknown_tool', 'Unknown Meridian operation.')
            contract = DEFINITIONS[name][0]
            args = contract.model_validate(arguments)
            # Fresh request-local backend: no session, remembered search or accumulated receipts.
            backend = AgentBackends(**self.options)
            def boundary():
                deadline = REQUEST_DEADLINE.get()
                if deadline is not None and time.time() >= deadline:
                    raise ToolError('deadline_expired', 'Request deadline expired; no new effect was started.')
                backend.assert_snapshot()
            snapshot = hashlib.sha256(json.dumps(backend._pinned, sort_keys=True).encode()).hexdigest()
            metadata['snapshot'] = snapshot
            if expected_snapshot is not None and expected_snapshot != snapshot:
                raise ToolError('source_changed', 'Run source snapshot changed; start a new run.')
            boundary()
            if name == 'draft_email':
                cited = set(re.findall(r'\[([^\[\]\r\n]+#\d+)\]', args.body))
                if cited:
                    allowed = self.policy_evidence()
                    if not cited <= allowed.keys():
                        raise ToolError('invalid_citation', 'Draft cites an unknown authoritative policy passage.')
                result = write_draft(backend.outbox, DraftInput(**args.model_dump()),
                                     before_publish=boundary)
                metadata['receipts'].append(result)
            else:
                kwargs = {key: getattr(args, key) for key in type(args).model_fields}
                result = getattr(backend, name)(**kwargs)
            boundary()
            for passage in result.get('passages', []):
                metadata['evidence'].append({'id': passage['id'], 'text': passage['text'],
                    'sha256': hashlib.sha256(passage['text'].encode()).hexdigest(),
                    'source': passage['source']})
            return {'ok': True, 'data': result}, metadata
        except ValidationError:
            error = {'code': 'invalid_arguments', 'message': 'Arguments do not match the published schema.'}
        except (ToolError, DeskError, OSError, ValueError, KeyError) as exc:
            code = getattr(exc, 'code', 'source_unavailable')
            error = {'code': code, 'message': str(exc)}
            if code in {'draft_write_failed', 'draft_conflict', 'unsafe_outbox'}:
                metadata['fatal'] = code
                metadata['uncertain_effects'].append({'operation': name, 'state': 'inspect_outbox_before_resume'})
        return {'ok': False, 'error': {**error, 'retryable': False}}, metadata
