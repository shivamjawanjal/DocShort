"""Comprehensive tests for the Production Logging Framework."""

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Generator

import pytest

from docshort.config.models import Config
from docshort.logging import (
    clear_context,
    get_logger,
    log_duration,
    log_timer,
    set_context,
    setup_logging,
)
from docshort.logging.context import _CONTEXT
from docshort.logging.formatter import _sanitize


@pytest.fixture(autouse=True)
def clean_context() -> Generator[None, None, None]:
    """Ensure contextvars state is isolated and clean between tests."""
    token = _CONTEXT.set({})
    yield
    _CONTEXT.reset(token)


@pytest.fixture(autouse=True)
def shutdown_logging() -> Generator[None, None, None]:
    """Shutdown logging handlers to release file handles on Windows."""
    yield
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        try:
            handler.close()
        except Exception:
            pass
        root_logger.removeHandler(handler)


class TestCustomLogLevel:
    def test_success_level_num(self) -> None:
        assert logging.getLevelName(25) == "SUCCESS"

    def test_logger_has_success(self) -> None:
        logger = get_logger("test.success")
        assert hasattr(logger, "success")
        assert hasattr(logger, "fatal")
        assert hasattr(logger, "progress")


class TestJSONFormatter:
    def test_sanitize_secrets(self) -> None:
        sensitive = {
            "api_key": "sk-secret1234",
            "api_key_secret": "my-secret-key",
            "password": "my-password",
            "token": "bearer-token",
            "user": "admin",
        }
        sanitized = _sanitize(sensitive)
        assert sanitized["api_key"] == "***"
        assert sanitized["api_key_secret"] == "***"
        assert sanitized["password"] == "***"
        assert sanitized["token"] == "***"
        assert sanitized["user"] == "admin"


class TestContextPropagation:
    def test_context_set_clear(self) -> None:
        token = set_context(project_id="p-123", stage="narration")
        assert _CONTEXT.get()["project_id"] == "p-123"
        assert _CONTEXT.get()["stage"] == "narration"

        clear_context(token)
        assert _CONTEXT.get() == {}

    def test_context_nested(self) -> None:
        token1 = set_context(project_id="p-123")
        assert _CONTEXT.get()["project_id"] == "p-123"

        token2 = set_context(stage="render")
        assert _CONTEXT.get()["project_id"] == "p-123"
        assert _CONTEXT.get()["stage"] == "render"

        clear_context(token2)
        assert _CONTEXT.get()["project_id"] == "p-123"
        assert "stage" not in _CONTEXT.get()

        clear_context(token1)
        assert _CONTEXT.get() == {}


class TestPerformanceTiming:
    def test_log_timer(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.INFO):
            with log_timer("database_query"):
                pass
        # Assert timer log generated
        assert len(caplog.records) == 1
        record = caplog.records[0]
        assert "database_query completed in" in record.message
        assert hasattr(record, "duration_ms")
        assert isinstance(record.duration_ms, int)

    def test_log_duration_decorator(self, caplog: pytest.LogCaptureFixture) -> None:
        @log_duration(label="expensive_computation")
        def compute() -> int:
            return 42

        with caplog.at_level(logging.INFO):
            res = compute()

        assert res == 42
        assert len(caplog.records) == 1
        record = caplog.records[0]
        assert "expensive_computation completed in" in record.message
        assert hasattr(record, "duration_ms")


class TestLoggingSetup:
    def test_setup_logging_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_filepath = Path(tmpdir) / "test_json.log"
            config_dict = {
                "logging": {
                    "level": "DEBUG",
                    "file": str(log_filepath),
                    "json_lines": True,
                }
            }
            config = Config.model_validate(config_dict)
            setup_logging(config)

            logger = get_logger("test.json")
            set_context(project_id="proj-456")
            logger.info("Test message", value=100)

            # Assert log file written
            assert log_filepath.exists()
            lines = log_filepath.read_text("utf-8").strip().split("\n")
            assert len(lines) == 1

            log_entry = json.loads(lines[0])
            assert log_entry["level"] == "INFO"
            assert log_entry["module"] == "test.json"
            assert log_entry["msg"] == "Test message"
            assert log_entry["context"]["project_id"] == "proj-456"
            assert log_entry["context"]["value"] == 100
            assert "ts" in log_entry

            # Cleanup logging handlers inside temp block
            root_logger = logging.getLogger()
            for handler in list(root_logger.handlers):
                handler.close()
                root_logger.removeHandler(handler)

    def test_setup_logging_plain(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_filepath = Path(tmpdir) / "test_plain.log"
            config_dict = {
                "logging": {
                    "level": "INFO",
                    "file": str(log_filepath),
                    "json_lines": False,
                }
            }
            config = Config.model_validate(config_dict)
            setup_logging(config)

            logger = get_logger("test.plain")
            logger.warning("Plain test warning")

            # Assert log file written
            assert log_filepath.exists()
            content = log_filepath.read_text("utf-8")
            assert "[WARNING] test.plain: Plain test warning" in content

            # Cleanup logging handlers inside temp block
            root_logger = logging.getLogger()
            for handler in list(root_logger.handlers):
                handler.close()
                root_logger.removeHandler(handler)
