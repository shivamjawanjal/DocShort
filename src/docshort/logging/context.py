"""Context propagation utilities for structured logging."""

from __future__ import annotations

import contextvars
import logging
from typing import Any

# Global context dictionary stored per task/thread context
_CONTEXT: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "docshort_context", default=None
)


def set_context(**kwargs: Any) -> contextvars.Token[dict[str, Any] | None]:
    """Bind key-value variables to the active context.

    Args:
        kwargs: Key-value context pairs to set.

    Returns:
        Token that can be used to restore the context back to its previous state.

    """
    current = _CONTEXT.get() or {}
    new_context = {**current, **kwargs}
    return _CONTEXT.set(new_context)


def clear_context(token: contextvars.Token[dict[str, Any] | None]) -> None:
    """Clear context changes associated with the provided token.

    Args:
        token: The token returned from a previous set_context call.

    """
    _CONTEXT.reset(token)


def get_context() -> dict[str, Any]:
    """Retrieve the current active context dictionary.

    Returns:
        Dictionary of context key-values.

    """
    return _CONTEXT.get() or {}


class ContextFilter(logging.Filter):
    """Logging filter that injects active contextvars keys into every LogRecord."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Inject current context keys into record attributes."""
        ctx = get_context()
        for k, v in ctx.items():
            if not hasattr(record, k):
                setattr(record, k, v)
        return True
