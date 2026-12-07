"""Small bounded HTTP helpers shared by authenticated service components."""
from datetime import date, datetime
from decimal import Decimal
import json
import logging
from uuid import UUID
from starlette.responses import JSONResponse
from pydantic import ValidationError
from identity import AccessError
from model import DeskError
from production.store import Conflict

# Access/usage receipts belong to the scoped service store. Per-request INFO
# from transport libraries serializes noisy URL logs under concurrent load;
# keep warnings and errors while excluding bearer/payload logging entirely.
for _name in ('httpx','httpx2','httpcore'):
    logging.getLogger(_name).setLevel(logging.WARNING)


def default(value):
    if isinstance(value, (Decimal, UUID)): return str(value)
    if isinstance(value, (datetime, date)): return value.isoformat()
    raise TypeError('Unsupported public response value.')


def encode(value):
    return json.dumps(value, default=default, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def response(value, status=200):
    return JSONResponse(json.loads(encode(value)), status_code=status)


def error(exc):
    status = exc.status if isinstance(exc, AccessError) else 409 if isinstance(exc, Conflict) else 422 if isinstance(exc, ValidationError) else 400 if isinstance(exc, DeskError) else 500
    message = str(exc) if isinstance(exc, DeskError) else 'Request does not match the published schema.' if isinstance(exc, ValidationError) else 'Operation failed; inspect scoped operator diagnostics.'
    return response({'error': {'code': type(exc).__name__, 'message': message}}, status)


async def body(request, limit=128000):
    raw = bytearray()
    async for part in request.stream():
        raw.extend(part)
        if len(raw) > limit: raise AccessError('Request body limit exceeded.', 413)
    try: value = json.loads(raw)
    except (ValueError, UnicodeError): raise DeskError('A UTF-8 JSON object is required.') from None
    if not isinstance(value, dict): raise DeskError('A JSON object is required.')
    return value


def sse(event, data, identifier=None):
    if event not in {'native', 'end', 'error', 'accepted', 'progress', 'delta', 'final', 'approval_required', 'heartbeat'}:
        raise DeskError('Unsupported SSE event type.')
    prefix = '' if identifier is None else 'id: '+str(int(identifier))+'\n'
    return (prefix+'event: '+event+'\ndata: '+encode(data)+'\n\n').encode('utf-8')
