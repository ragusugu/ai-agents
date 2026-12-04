"""A request-local provider override: never mutate process-wide clients per user."""
from contextlib import contextmanager
from contextvars import ContextVar
factory=ContextVar('desk_provider_factory',default=None)
@contextmanager
def bind_provider(value):
    token=factory.set(value)
    try:yield
    finally:factory.reset(token)
