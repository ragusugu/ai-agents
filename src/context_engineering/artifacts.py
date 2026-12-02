"""Bounded, atomic run artifacts. Handles never grant arbitrary file access."""
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid

from model import DeskError


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def atomic_write(path, raw):
    path = Path(path)
    temporary = path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.pending')
    try:
        if path.is_symlink():
            raise DeskError('Context artifact cannot be a symbolic link.')
        with temporary.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Windows scanners can briefly hold the destination after a read. Retry
        # only the atomic rename, never the write or any model/tool operation.
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                break
            except PermissionError as exc:
                if getattr(exc, 'winerror', None) not in (5, 32, 33) or attempt == 4:
                    raise
                time.sleep(0.025 * (2 ** attempt))
    finally:
        temporary.unlink(missing_ok=True)


class Artifacts:
    MAX_BYTES = 32_000_000
    MAX_ITEM = 4_000_000
    PAGE_CHARS = 2048

    @classmethod
    def restore(cls, directory):
        directory=Path(directory)
        if directory.is_symlink() or directory.is_junction():
            raise DeskError('Context resume directory cannot be a link.')
        instance=cls.__new__(cls)
        instance.directory=directory.resolve();instance.handles={};instance.written=0
        instance.notes_path=instance.directory/'notes.md'
        instance.read_notes()
        for path in directory.glob('payload_*.json'):
            handle=path.stem
            if path.is_symlink() or not re.fullmatch(r'payload_[0-9a-f]{64}',handle):
                raise DeskError('Invalid resumed payload file.')
            raw=path.read_bytes()
            if len(raw)>cls.MAX_ITEM or hashlib.sha256(raw).hexdigest()!=handle[8:]:
                raise DeskError('Resumed payload integrity failure.')
            instance.handles[handle]=(path,handle[8:],len(raw));instance.written+=len(raw)
        if instance.written>cls.MAX_BYTES:raise DeskError('Resumed context storage limit exceeded.')
        return instance

    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        # Each context run has a new UUID directory, never reuse another run's state.
        self.directory.mkdir(parents=True, exist_ok=False)
        self.handles = {}
        self.written = 0
        self.notes_path = self.directory/'notes.md'
        self.write_notes({'decisions': [], 'open_items': [], 'ids': []})

    def put(self, value):
        raw = encode(value)
        digest = hashlib.sha256(raw).hexdigest()
        handle = 'payload_'+digest
        if handle in self.handles:
            return {'handle': handle, 'sha256': digest, 'bytes': len(raw),
                    'characters': len(raw.decode('utf-8'))}
        if len(raw) > self.MAX_ITEM or self.written+len(raw) > self.MAX_BYTES:
            raise DeskError('Context artifact storage budget exceeded; no payload silently discarded.')
        path = self.directory/(handle+'.json')
        atomic_write(path, raw)
        self.handles[handle] = (path, digest, len(raw))
        self.written += len(raw)
        return {'handle': handle, 'sha256': digest, 'bytes': len(raw),
                'characters': len(raw.decode('utf-8'))}

    def read(self, handle, offset=0, length=PAGE_CHARS):
        if handle not in self.handles or not re.fullmatch(r'payload_[0-9a-f]{64}', handle):
            raise ValueError('Unknown run-scoped payload handle.')
        if type(offset) is not int or offset < 0 or type(length) is not int or not 1 <= length <= self.PAGE_CHARS:
            raise ValueError('Invalid character page offset/length.')
        path, digest, size = self.handles[handle]
        if path.is_symlink() or path.stat().st_size != size:
            raise DeskError('Context artifact integrity check failed.')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise DeskError('Context artifact integrity check failed.')
        text = raw.decode('utf-8')
        if offset > len(text):
            raise ValueError('Page offset exceeds payload characters.')
        end = min(offset+length, len(text))
        return {'handle': handle, 'sha256': digest, 'offset': offset, 'text': text[offset:end],
                'next_offset': end if end < len(text) else None, 'characters': len(text)}

    def write_notes(self, value):
        keys = {'decisions', 'open_items', 'ids'}
        if not isinstance(value, dict) or set(value) != keys or any(
            not isinstance(v, list) or len(v) > 12 or any(
                not isinstance(x, str) or not x.strip() or len(x) > 160 for x in v)
            for v in value.values()
        ) or len(encode(value)) > 4096:
            raise ValueError('Notes require decisions/open_items/ids lists, at most 12 short entries each and 4096 bytes total.')
        raw = b'# Run scratchpad (untrusted agent notes)\n\n'+encode(value)+b'\n'
        atomic_write(self.notes_path, raw)

    def read_notes(self):
        if self.notes_path.is_symlink() or self.notes_path.stat().st_size > 4300:
            raise DeskError('Scratchpad integrity/size check failed.')
        text = self.notes_path.read_text(encoding='utf-8')
        prefix = '# Run scratchpad (untrusted agent notes)\n\n'
        if not text.startswith(prefix):
            raise DeskError('Scratchpad format is invalid.')
        try:
            value = json.loads(text[len(prefix):])
            # Validation is shared with writes, without rewriting this read.
            if set(value) != {'decisions', 'open_items', 'ids'} or len(encode(value)) > 4096 or any(
                not isinstance(v, list) or len(v) > 12 or any(
                    not isinstance(x, str) or not x.strip() or len(x) > 160 for x in v)
                for v in value.values()):
                raise ValueError('Invalid notes')
            return value
        except (ValueError, TypeError, AttributeError) as exc:
            raise DeskError('Scratchpad format is invalid.') from exc
