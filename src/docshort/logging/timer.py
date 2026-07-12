"""Performance timing utilities for automated latency logging."""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, TypeVar, cast

from docshort.logging.manager import get_logger

T = TypeVar("T", bound=Callable[..., Any])


def _resolve_level(level: int | str) -> int:
    """Map string levels like 'INFO' or 'SUCCESS' to standard logging integer levels."""
    if isinstance(level, int):
        return level
    level_str = level.upper()
    numeric_level = getattr(logging, level_str, None)
    if numeric_level is None:
        if level_str == "SUCCESS":
            return 25
        if level_str == "FATAL":
            return logging.CRITICAL
        return logging.INFO
    return cast(int, numeric_level)


@contextmanager
def log_timer(label: str, level: str | int = "INFO") -> Generator[None, None, None]:
    """Context manager to measure and log the execution time of a block.

    Args:
        label: Descriptive label of the execution block.
        level: Logger level string or int to log under.

    """
    start = time.perf_counter()
    yield
    duration_ms = int((time.perf_counter() - start) * 1000)
    logger = get_logger("docshort.timer")
    logger.log(
        _resolve_level(level),
        f"{label} completed in {duration_ms}ms",
        extra={"duration_ms": duration_ms},
    )


def log_duration(label: str | None = None, level: str | int = "INFO") -> Callable[[T], T]:
    """Decorate a function to measure and log its execution time.

    Args:
        label: Custom label for the function (defaults to function __name__).
        level: Logger level string or int.

    Returns:
        Decorated function.

    """

    def decorator(func: T) -> T:
        func_name = label or func.__name__

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                duration_ms = int((time.perf_counter() - start) * 1000)
                logger = get_logger("docshort.timer")
                logger.log(
                    _resolve_level(level),
                    f"{func_name} completed in {duration_ms}ms",
                    extra={"duration_ms": duration_ms},
                )

        return cast(T, wrapper)

    return decorator
