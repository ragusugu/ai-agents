"""Transport-independent request bindings shared by both MCP server adapters."""
from contextvars import ContextVar

REQUEST_SNAPSHOT=ContextVar('meridian_request_snapshot',default=None)
REQUEST_DEADLINE=ContextVar('meridian_request_deadline',default=None)
