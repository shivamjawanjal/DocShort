"""Tests for the lightweight internal telemetry module (TASK-043 M3).

Telemetry is log-based by design: no external services, no storage.
These tests verify the emission contract (metric/value/unit extras on
the ``docshort.telemetry`` logger).
"""

from __future__ import annotations

import logging
import time

import pytest

from docshort.telemetry import LOGGER_NAME, emit_metric, timed_emit, track


@pytest.fixture
def telemetry_caplog(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """Capture records emitted on the telemetry logger only."""
    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        yield caplog


def _records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == LOGGER_NAME]


def test_emit_metric_emits_structured_event(telemetry_caplog: pytest.LogCaptureFixture) -> None:
    """Structured event carries metric/value/unit extras."""
    emit_metric("workflow.duration_ms", 1234.5, labels="unit-test")

    assert len(_records(telemetry_caplog)) == 1
    record = _records(telemetry_caplog)[0]
    assert record.metric == "workflow.duration_ms"  # type: ignore[attr-defined]
    assert record.value == 1234.5  # type: ignore[attr-defined]
    assert record.unit == "ms"  # type: ignore[attr-defined]
    assert record.labels == {"labels": "unit-test"}  # type: ignore[attr-defined]


def test_emit_metric_custom_unit(telemetry_caplog: pytest.LogCaptureFixture) -> None:
    """Custom unit is forwarded to the log record."""
    emit_metric("renderer.fps", 24.0, unit="fps")

    record = _records(telemetry_caplog)[0]
    assert record.metric == "renderer.fps"  # type: ignore[attr-defined]
    assert record.unit == "fps"  # type: ignore[attr-defined]


def test_timed_emit_emits_duration(telemetry_caplog: pytest.LogCaptureFixture) -> None:
    """Context manager emits a non-trivial duration."""
    with timed_emit("assets.download_ms"):
        time.sleep(0.01)

    assert len(_records(telemetry_caplog)) == 1
    record = _records(telemetry_caplog)[0]
    assert record.metric == "assets.download_ms"  # type: ignore[attr-defined]
    assert record.value >= 5.0  # type: ignore[attr-defined]


def test_track_emits_duration_on_success(telemetry_caplog: pytest.LogCaptureFixture) -> None:
    """Decorator emits duration after successful completion."""
    @track("narration.duration_ms")
    def work() -> int:
        time.sleep(0.01)
        return 42

    assert work() == 42

    assert len(_records(telemetry_caplog)) == 1
    record = _records(telemetry_caplog)[0]
    assert record.metric == "narration.duration_ms"  # type: ignore[attr-defined]
    assert record.value >= 5.0  # type: ignore[attr-defined]


def test_track_emits_duration_on_exception(telemetry_caplog: pytest.LogCaptureFixture) -> None:
    """Decorator emits duration even when the wrapped function raises."""
    @track("music.duration_ms")
    def fail() -> None:
        msg = "boom"
        raise RuntimeError(msg)

    with pytest.raises(RuntimeError, match="boom"):
        fail()

    assert len(_records(telemetry_caplog)) == 1
    assert _records(telemetry_caplog)[0].metric == "music.duration_ms"  # type: ignore[attr-defined]


def test_track_preserves_function_metadata() -> None:
    """Decorator keeps function name and docstring."""
    @track("x.duration_ms")
    def documented() -> None:
        """Docstring preserved."""

    assert documented.__name__ == "documented"
    assert documented.__doc__ == "Docstring preserved."
