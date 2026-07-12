"""DocShort Production Logging Framework."""

from __future__ import annotations

from docshort.logging.context import clear_context, set_context
from docshort.logging.manager import DocShortLogger, get_logger, setup_logging
from docshort.logging.timer import log_duration, log_timer

__all__ = [
    "DocShortLogger",
    "clear_context",
    "get_logger",
    "log_duration",
    "log_timer",
    "set_context",
    "setup_logging",
]
