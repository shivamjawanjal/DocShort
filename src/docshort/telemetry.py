"""Lightweight internal telemetry — log-based metrics, no external services.

Emits structured metric events to the ``docshort.telemetry`` logger.
Consumers (log aggregators, CI gates) read the ``metric``/``value``/
``unit`` extra fields; no metrics are stored or shipped anywhere.

Usage::

    emit_metric("workflow.duration_ms", 1234.5)

    @track("narration.duration_ms")
    def synthesize(...): ...

    with timed_emit("assets.download_ms"):
        download(url)
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, TypeVar, cast

from docshort.logging.manager import get_logger

LOGGER_NAME = "docshort.telemetry"
"""Logger name for all telemetry events."""

T = TypeVar("T", bound=Callable[..., Any])


def emit_metric(metric: str, value: float, unit: str = "ms", **labels: Any) -> None:
    """Emit a single telemetry metric event.

    Args:
        metric: Dot-separated metric name, e.g. ``"workflow.duration_ms"``.
        value: Numeric value of the metric.
        unit: Unit of ``value`` (default ``"ms"``).
        **labels: Optional key/value labels attached to the event.

    """
    get_logger(LOGGER_NAME).info(
        "telemetry metric=%s value=%.3f unit=%s",
        metric,
        value,
        unit,
        extra={
            "metric": metric,
            "value": value,
            "unit": unit,
            "labels": labels,
        },
    )


@contextmanager
def timed_emit(metric: str, unit: str = "ms") -> Generator[None, None, None]:
    """Emit *metric* with the wall-clock duration of the wrapped block.

    Args:
        metric: Dot-separated metric name.
        unit: Unit for the emitted duration (default ``"ms"``).

    """
    start = time.perf_counter()
    yield
    emit_metric(metric, (time.perf_counter() - start) * 1000.0, unit)


def track(metric: str, unit: str = "ms") -> Callable[[T], T]:
    """Decorate a function to emit *metric* with its total duration.

    The metric is emitted on function exit, including exceptions.

    Args:
        metric: Dot-separated metric name.
        unit: Unit for the emitted duration (default ``"ms"``).

    Returns:
        Decorated function.

    """

    def decorator(func: T) -> T:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                emit_metric(metric, (time.perf_counter() - start) * 1000.0, unit)

        return cast(T, wrapper)

    return decorator
