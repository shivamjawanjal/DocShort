"""JSON lines formatting and sanitization for structured file logging."""

from __future__ import annotations

import datetime
import json
import logging
import traceback
from typing import Any

from docshort.logging.context import get_context


class JSONFormatter(logging.Formatter):
    """Formats log records into structured, single-line JSON statements."""

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as a JSON string."""
        context = get_context().copy()

        # Gather any extra variables passed on the record's __dict__
        std_attrs = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "message",
        }

        for k, v in record.__dict__.items():
            if k not in std_attrs and not k.startswith("_"):
                context[k] = v

        duration_ms = getattr(record, "duration_ms", None)

        # Process tracebacks
        exc_text = None
        if record.exc_info:
            exc_text = "".join(traceback.format_exception(*record.exc_info))
        elif record.exc_text:
            exc_text = record.exc_text

        # Base log payload schema
        ts = datetime.datetime.fromtimestamp(record.created, datetime.timezone.utc).isoformat()  # noqa: UP017
        # Replace trailing +00:00 with Z for consistency
        if ts.endswith("+00:00"):
            ts = ts[:-6] + "Z"

        payload: dict[str, Any] = {
            "ts": ts,
            "level": record.levelname,
            "module": record.name,
            "msg": record.getMessage(),
        }

        if context:
            payload["context"] = _sanitize(context)
        if duration_ms is not None:
            payload["duration_ms"] = duration_ms
        if exc_text:
            payload["exception"] = exc_text

        return json.dumps(payload)


def _sanitize(data: Any) -> Any:
    """Recursively mask sensitive values (keys containing key, token, password)."""
    sensitive_keys = {
        "api_key",
        "api_key_secret",
        "password",
        "token",
        "key",
        "auth",
        "secret",
        "credential",
    }
    if isinstance(data, dict):
        result = {}
        for k, v in data.items():
            if k.lower() in sensitive_keys:
                result[k] = "***"
            else:
                result[k] = _sanitize(v)
        return result
    if isinstance(data, list):
        return [_sanitize(x) for x in data]
    return data
