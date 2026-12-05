"""Which visitor's case a request belongs to. Empty means the shared (owner) case."""
from contextvars import ContextVar

CASE: ContextVar[str] = ContextVar("case", default="")
