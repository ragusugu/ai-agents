"""Allowlisted execution and durable start/result records for every requested call."""

import json
import os
from pathlib import Path
import time
import uuid
from pydantic import ValidationError
from model import DeskError
from .backends import Backends, ROOT, ToolError
from .contracts import DEFINITIONS


class Registry:
    def __init__(self, *, backends=None, log_path=None, turn_id=None):
        self.backends = backends if backends is not None else Backends()
        self.turn_id = turn_id or uuid.uuid4().hex
        self.log_path = Path(log_path) if log_path is not None else ROOT/'.desk/tool-calls'/f'{self.turn_id}.jsonl'
        self.records = []
        self.definitions = DEFINITIONS

    def record(self, event):
        value = {"turn_id": self.turn_id, **event}
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open('a', encoding='utf-8', newline='\n') as stream:
                stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False)+'\n')
                stream.flush()
                os.fsync(stream.fileno())
        except (OSError, ValueError, TypeError) as exc:
            raise DeskError("Tool audit log could not be persisted; no completion was accepted.") from exc
        self.records.append(value)

    def execute(self, call):
        started = time.perf_counter()
        name = call['name']
        self.record({"event": "requested", "call_id": call['toolUseId'], "tool": name, "input": call['input']})
        try:
            if name not in self.definitions:
                raise ToolError('unknown_tool', 'This tool is not available; use one of the published tools.')
            args = self.definitions[name][0].model_validate(call['input'])
            kwargs = {key: getattr(args, key) for key in type(args).model_fields}
            data = getattr(self.backends, name)(**kwargs)
            result = {"ok": True, "data": data}
        except ValidationError:
            result = {"ok": False, "error": {"code": "invalid_arguments", "message": "Arguments do not match the published schema.", "retryable": False}}
        except ToolError as exc:
            result = {"ok": False, "error": {"code": exc.code, "message": str(exc), "retryable": exc.code == 'source_changed'}}
        except Exception:
            result = {"ok": False, "error": {"code": "tool_execution_failed", "message": "The local data source or tool is unavailable; no facts were fabricated.", "retryable": False}}
        try:
            # Bedrock's Document shape accepts JSON lists, not Python tuples.
            # Normalize containers without changing source strings/IDs/numbers.
            result = json.loads(json.dumps(result, ensure_ascii=False, allow_nan=False))
        except (TypeError, ValueError):
            result = {"ok": False, "error": {"code": "invalid_result", "message": "The tool did not produce a finite JSON-compatible result.", "retryable": False}}
        self.record({"event": "result", "call_id": call['toolUseId'], "tool": name,
                     "elapsed_s": time.perf_counter()-started, "result": result})
        return {"toolResult": {"toolUseId": call['toolUseId'], "status": "success" if result['ok'] else 'error',
                               "content": [{"json": result}]}}
