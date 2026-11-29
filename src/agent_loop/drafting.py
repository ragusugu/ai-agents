"""Local-only UTF-8 drafts: exclusive publication, content dedup and recoverable receipts."""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
from datetime import datetime, timezone

from pydantic import Field, model_validator
from tool_calling.contracts import Input
from tool_calling.backends import ToolError


class DraftInput(Input):
    # Preserve the exact body rather than inheriting Input's whitespace stripping.
    model_config = {**Input.model_config, 'str_strip_whitespace': False}
    to: str = Field(min_length=3, max_length=254, pattern=r'^[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}$')
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10_000)

    @model_validator(mode='after')
    def controls(self):
        if not self.subject.strip() or not self.body.strip() or any(ord(c) < 32 or ord(c) == 127 for c in self.subject):
            raise ValueError('Invalid subject/body.')
        if any((ord(c) < 32 and c not in '\n\r\t') or ord(c) == 127 for c in self.body):
            raise ValueError('Invalid body control character.')
        return self


def safe_root(root):
    root = Path(root).absolute()
    for part in [*reversed(root.parents), root]:
        if part.exists():
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024):
                raise ToolError('unsafe_outbox', 'Outbox ancestors must not be links/reparse points.')
    root.mkdir(parents=True, exist_ok=True)
    return root


def write_draft(root, args, *, before_publish=None):
    payload = args.model_dump()
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    digest = hashlib.sha256(encoded).hexdigest()
    root = safe_root(root)
    path = root/(digest+'.json')
    envelope = {'schema_version': 1, 'payload_sha256': digest, 'sent': False,
                'created_at': datetime.now(timezone.utc).isoformat(), **payload}
    reused = False
    temp = None
    try:
        if before_publish: before_publish()
        if not path.exists():
            with tempfile.NamedTemporaryFile(mode='wb', dir=root, prefix='.pending-', suffix='.tmp', delete=False) as stream:
                temp = Path(stream.name)
                stream.write((json.dumps(envelope, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
                stream.flush()
                os.fsync(stream.fileno())
            if before_publish: before_publish()
            try:
                # Windows rename refuses an existing destination (unlike POSIX
                # rename); use a non-overwriting hard link on POSIX. Both publish
                # the already flushed complete file. Never use os.replace.
                if os.name == 'nt': os.rename(temp, path)
                else: os.link(temp, path)
            except FileExistsError:
                reused = True
        else:
            reused = True
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024):
            raise ToolError('unsafe_outbox', 'Draft receipt path is a link/reparse point.')
        saved = json.loads(path.read_text(encoding='utf-8'))
        if saved.get('sent') is not False or saved.get('payload_sha256') != digest or any(saved.get(k) != v for k, v in payload.items()):
            raise ToolError('draft_conflict', 'Existing draft content conflicts; nothing was overwritten.')
        return {'draft_id': digest, 'file': path.name, 'sent': False, 'reused': reused,
                'to': args.to, 'subject': args.subject, 'body_bytes': len(args.body.encode('utf-8')),
                'payload_sha256': digest}
    except (OSError, ValueError) as exc:
        raise ToolError('draft_write_failed', 'Draft publication/readback failed; inspect the outbox before resuming. No message was sent.') from exc
    finally:
        if temp is not None:
            try: temp.unlink(missing_ok=True)
            except OSError: pass  # Incomplete .pending files are never completed receipts.
