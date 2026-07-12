"""Production Logging manager and setup functions."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, cast

from docshort.config.models import Config
from docshort.logging.context import ContextFilter
from docshort.logging.formatter import JSONFormatter

SUCCESS_LEVEL_NUM = 25
logging.addLevelName(SUCCESS_LEVEL_NUM, "SUCCESS")


class DocShortLogger(logging.Logger):
    """Custom logger class extending success and fatal capabilities."""

    def success(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log a success-level event (severity 25)."""
        if self.isEnabledFor(SUCCESS_LEVEL_NUM):
            self._log(SUCCESS_LEVEL_NUM, msg, args, **kwargs)

    def progress(self, stage: str, current: int, total: int) -> None:
        """Log stage step completion progress metrics."""
        self.info(
            f"Progress [{stage}]: {current}/{total}",
            extra={"progress": {"stage": stage, "current": current, "total": total}},
        )

    def _log(  # type: ignore[override]
        self,
        level: int,
        msg: str,
        args: Any,
        exc_info: Any = None,
        extra: dict[str, Any] | None = None,
        stack_info: bool = False,
        stacklevel: int = 1,
        **kwargs: Any,
    ) -> None:
        """Intercept extra keyword arguments and route them into standard record extras."""
        if extra is None:
            extra = {}
        for k in list(kwargs.keys()):
            extra[k] = kwargs.pop(k)
        super()._log(
            level,
            msg,
            args,
            exc_info=exc_info,
            extra=extra,
            stack_info=stack_info,
            stacklevel=stacklevel,
        )


def setup_logging(config: Config) -> None:
    """Initialize handlers, formatters, and filters based on config.

    Args:
        config: Loaded Configuration object.

    """
    # Register our custom logger class
    logging.setLoggerClass(DocShortLogger)

    root_logger = logging.getLogger()

    # Clear existing handlers
    for h in list(root_logger.handlers):
        root_logger.removeHandler(h)

    level_str = config.logging.level.upper()
    numeric_level = getattr(logging, level_str, None)
    if numeric_level is None:
        if level_str == "FATAL":
            numeric_level = logging.CRITICAL
        elif level_str == "SUCCESS":
            numeric_level = SUCCESS_LEVEL_NUM
        else:
            numeric_level = logging.INFO

    root_logger.setLevel(numeric_level)

    # Initialize shared context filter
    ctx_filter = ContextFilter()

    # Set up console logging stream
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.addFilter(ctx_filter)

    try:
        from rich.logging import RichHandler

        console_handler = RichHandler(  # type: ignore[assignment]
            level=numeric_level,
            show_time=True,
            show_level=True,
            show_path=False,
            markup=False,
            rich_tracebacks=True,
        )
        console_handler.addFilter(ctx_filter)
    except ImportError:
        console_format = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        console_handler.setFormatter(console_format)

    root_logger.addHandler(console_handler)

    # Set up rotating file logging if target output file is provided
    log_file = config.logging.file
    if log_file:
        try:
            log_path = Path(log_file).resolve()
            log_path.parent.mkdir(parents=True, exist_ok=True)

            file_handler = RotatingFileHandler(
                str(log_path),
                maxBytes=10 * 1024 * 1024,  # 10MB limit
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setLevel(numeric_level)
            file_handler.addFilter(ctx_filter)

            if config.logging.json_lines:
                file_handler.setFormatter(JSONFormatter())
            else:
                file_format = logging.Formatter(
                    fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
                file_handler.setFormatter(file_format)

            root_logger.addHandler(file_handler)
        except Exception as exc:
            print(f"Failed to setup file logging: {exc}", file=sys.stderr)


def get_logger(name: str) -> DocShortLogger:
    """Retrieve a custom DocShortLogger by namespace.

    Args:
        name: Name of the logger category.

    Returns:
        DocShortLogger subclass instance.

    """
    if logging.getLoggerClass() is not DocShortLogger:
        logging.setLoggerClass(DocShortLogger)
    return cast(DocShortLogger, logging.getLogger(name))
