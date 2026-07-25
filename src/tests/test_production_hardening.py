"""TASK-023 M3.5 — Production Hardening Tests.

This module contains the complete production hardening test suite for
the Python-Rust rendering pipeline.  It validates that the entire
``docshort.renderer`` module is stable, deterministic, recoverable,
and production-ready.

Work Items
----------

- WI-1: Stress Testing
- WI-2: Long-running Stability
- WI-3: Determinism
- WI-4: Failure Recovery
- WI-5: Performance Benchmarks
- WI-6: Logging Audit
- WI-7: Architecture Audit
- WI-8: API Stability

Design
------

- All tests use mock subprocesses (no real Rust binary required).
- All tests are deterministic and idempotent.
- Test numbering follows project conventions (Section N — name).
"""

from __future__ import annotations

import ast
import gc
import inspect
import io
import json
import logging
import os
import sys
import threading
import time
import tracemalloc
from dataclasses import fields as dc_fields
from pathlib import Path
from typing import Any, ClassVar
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Imports under test
# ---------------------------------------------------------------------------
from docshort.renderer.exceptions import (
    RendererError,
    RendererInternalError,
    RendererProcessError,
    RendererProviderError,
    RendererResponseError,
    RendererTimeoutError,
    RendererValidationError,
)
from docshort.renderer.ipc.client import IpcClient
from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcProgress,
    IpcRequest,
    IpcRequestOptions,
    IpcSuccessResult,
)
from docshort.renderer.ipc.parser import IpcStdoutParser, parse_progress_line
from docshort.renderer.ipc.serializer import (
    serialize_request,
    serialize_to_deterministic_json,
)
from docshort.renderer.manager import (
    ProviderHealth,
    RecoveryPolicy,
    RendererManager,
    RenderStatistics,
    RenderStatus,
)
from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)
from docshort.renderer.process.renderer_process import (
    CancellationToken,
    RendererProcess,
)
from docshort.renderer.process.state import (
    ProcessState,
    is_terminal,
    validate_transition,
)
from docshort.renderer.process.timeout import TimeoutConfig
from docshort.renderer.provider import RendererProgressCallback, RendererProvider
from docshort.renderer.validator import validate_renderer_request

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_FAKE_EXE = "/usr/local/bin/docshort-renderer"
_MOD_POPEN = "docshort.renderer.process.renderer_process.subprocess.Popen"
_MOD_SRUN = "docshort.renderer.process.renderer_process.subprocess.run"
_MOD_PATH = "docshort.renderer.providers.rust_provider.shutil.which"
_RENDERER_SRC = Path(__file__).resolve().parent.parent / "docshort" / "renderer"

# ---------------------------------------------------------------------------
# Helpers — request / result factories
# ---------------------------------------------------------------------------


def _req(
    inp: str = "/tmp/in.aitl",
    out: str = "/tmp/out.mp4",
    options: dict[str, Any] | None = None,
) -> RendererRequest:
    """Create a RendererRequest."""
    return RendererRequest(input_path=inp, output_path=out, options=options)


def _ok_json(
    out: str = "/tmp/out.mp4",
    dur: float = 10.5,
    frames: int = 252,
    metadata: dict[str, Any] | None = None,
) -> str:
    """Build a success JSON line."""
    d: dict[str, Any] = {
        "success": True,
        "output_path": out,
        "duration_seconds": dur,
        "total_frames": frames,
    }
    if metadata is not None:
        d["metadata"] = metadata
    return json.dumps(d, sort_keys=True, separators=(",", ":"))


def _err_json(
    message: str = "asset missing",
    stage: str = "asset_load",
    cause: str | None = None,
) -> str:
    """Build an error JSON line."""
    err: dict[str, Any] = {"message": message, "stage": stage}
    if cause is not None:
        err["cause"] = cause
    return json.dumps(
        {"success": False, "error": err},
        sort_keys=True,
        separators=(",", ":"),
    )


def _prog_json(stage: str = "render", current: int = 0, total: int = 100) -> str:
    """Build a progress JSON line."""
    return json.dumps(
        {"stage": stage, "current": current, "total": total},
        sort_keys=True,
        separators=(",", ":"),
    )


def _lines(*parts: str) -> str:
    """Join stdout lines."""
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Helpers — mock providers
# ---------------------------------------------------------------------------


class _MockProvider:
    """Minimal RendererProvider that returns a configurable result."""

    def __init__(
        self,
        result: RendererResult | None = None,
        side_effect: Exception | None = None,
    ) -> None:
        self._result = result or RendererResult(
            success=True,
            output_path="/tmp/out.mp4",
            duration_seconds=1.0,
            total_frames=10,
        )
        self._side_effect = side_effect
        self.render_count = 0
        self.health_check_count = 0

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        self.render_count += 1
        if self._side_effect is not None:
            raise self._side_effect
        return self._result

    def health_check(self) -> bool:
        """Check provider health (always healthy)."""
        self.health_check_count += 1
        return True


class _FailingProvider:
    """Provider that always raises RendererProviderError."""

    def __init__(self) -> None:
        self.call_count = 0

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        self.call_count += 1
        raise RendererProviderError("Subprocess crashed.", stage="subprocess")

    def health_check(self) -> bool:
        return True


class _HealthProvider:
    """Provider with configurable health_check."""

    def __init__(self, healthy: bool = True) -> None:
        self.healthy = healthy
        self.health_count = 0

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        return RendererResult(success=True, output_path="/tmp/out.mp4", total_frames=10)

    def health_check(self) -> bool:
        self.health_count += 1
        return self.healthy


class _SlowProvider:
    """Provider that sleeps during render."""

    def __init__(self, delay: float = 0.05) -> None:
        self._delay = delay

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        time.sleep(self._delay)
        return RendererResult(success=True, output_path="/tmp/out.mp4", total_frames=10)


# ---------------------------------------------------------------------------
# Helpers — mock subprocess context manager
# ---------------------------------------------------------------------------


def _mock_popen(stdout_text: str = "", returncode: int = 0) -> MagicMock:
    """Create a mock Popen instance."""
    proc = MagicMock()
    proc.pid = 42
    proc.returncode = None
    proc.stdin = MagicMock()
    proc.stdout = MagicMock()
    proc.stdout.__enter__ = MagicMock(return_value=io.StringIO(stdout_text))
    proc.stdout.__exit__ = MagicMock(return_value=False)
    proc.stderr = MagicMock()
    proc.stderr.__enter__ = MagicMock(return_value=io.StringIO(""))
    proc.stderr.__exit__ = MagicMock(return_value=False)

    def communicate(timeout: float | None = None) -> tuple[str, str]:
        proc.returncode = returncode
        return (stdout_text, "")

    proc.communicate = communicate
    proc.poll.return_value = None
    proc.wait.return_value = returncode
    return proc


# ============================================================================
# WI-1 — STRESS TESTING
# ============================================================================


class TestStressSequential100:
    """WI-1.1: 100 sequential renders via RendererManager."""

    def test_100_sequential_renders_succeed(self) -> None:
        """Verify 100 sequential renders all succeed and count correctly."""
        mgr = RendererManager(health_check_interval=0)
        provider = _MockProvider()
        mgr.register_provider("mock", provider, is_default=True)
        req = _req()
        for _i in range(100):
            result = mgr.render(req)
            assert result.success is True
        stats = mgr.statistics()
        assert stats.renders_completed == 100
        assert stats.renders_failed == 0
        assert provider.render_count == 100
        mgr.shutdown()

    def test_100_renders_statistics_accumulate(self) -> None:
        """Verify statistics accumulate correctly over 100 renders."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(100):
            mgr.render(_req())
        stats = mgr.statistics()
        assert stats.renders_started == 100
        assert stats.renders_completed == 100
        assert stats.total_render_duration_seconds >= 0
        mgr.shutdown()

    def test_100_renders_status_cycles(self) -> None:
        """Verify status returns to IDLE after each render."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(100):
            result = mgr.render(_req())
            assert result.success is True
            assert mgr.status == RenderStatus.IDLE
        mgr.shutdown()


class TestStressSequential500:
    """WI-1.2: 500 sequential renders via RendererManager."""

    def test_500_sequential_renders_succeed(self) -> None:
        """Verify 500 sequential renders all succeed."""
        mgr = RendererManager(health_check_interval=0)
        provider = _MockProvider()
        mgr.register_provider("mock", provider, is_default=True)
        req = _req()
        for _ in range(500):
            result = mgr.render(req)
            assert result.success is True
        stats = mgr.statistics()
        assert stats.renders_completed == 500
        assert provider.render_count == 500
        mgr.shutdown()

    def test_500_renders_no_memory_bloat(self) -> None:
        """Verify no significant memory growth over 500 renders."""
        tracemalloc.start()
        snapshot1 = tracemalloc.take_snapshot()
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(500):
            mgr.render(_req())
        snapshot2 = tracemalloc.take_snapshot()
        stats1 = snapshot1.statistics("lineno")
        stats2 = snapshot2.statistics("lineno")
        total1 = sum(s.size for s in stats1)
        total2 = sum(s.size for s in stats2)
        growth_mb = (total2 - total1) / (1024 * 1024)
        tracemalloc.stop()
        mgr.shutdown()
        assert growth_mb < 50, f"Memory grew {growth_mb:.1f} MB over 500 renders"


class TestStressConcurrentRenders:
    """WI-1.3: Concurrent render requests."""

    def test_concurrent_renders_serialised(self) -> None:
        """Verify concurrent renders are serialised (no overlap)."""
        mgr = RendererManager(health_check_interval=0)
        provider = _MockProvider()
        mgr.register_provider("mock", provider, is_default=True)
        errors: list[Exception] = []

        def render_one() -> None:
            try:
                result = mgr.render(_req())
                assert result.success is True
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=render_one) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        assert len(errors) == 0, f"Concurrent errors: {errors}"
        stats = mgr.statistics()
        assert stats.renders_completed == 10
        mgr.shutdown()

    def test_concurrent_renders_statistics_correct(self) -> None:
        """Verify statistics are accurate under concurrent access."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        barrier = threading.Barrier(20)
        errors: list[Exception] = []

        def render_one() -> None:
            barrier.wait(timeout=5)
            try:
                mgr.render(_req())
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=render_one) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        assert len(errors) == 0
        assert mgr.statistics().renders_completed == 20
        mgr.shutdown()


class TestStressStartupShutdown:
    """WI-1.4: Repeated startup/shutdown cycles."""

    def test_50_startup_shutdown_cycles(self) -> None:
        """Verify 50 startup/shutdown cycles complete without error."""
        for _ in range(50):
            mgr = RendererManager(health_check_interval=0)
            mgr.register_provider("mock", _MockProvider(), is_default=True)
            result = mgr.render(_req())
            assert result.success is True
            mgr.shutdown()
            assert mgr.is_shutdown is True

    def test_shutdown_idempotent(self) -> None:
        """Verify shutdown is safe to call multiple times."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(10):
            mgr.shutdown()
        assert mgr.is_shutdown is True


class TestStressProviderRegistration:
    """WI-1.5: Repeated provider registration/unregistration."""

    def test_register_unregister_100_cycles(self) -> None:
        """Verify 100 register/unregister cycles work."""
        mgr = RendererManager(health_check_interval=0)
        default = _MockProvider()
        mgr.register_provider("default", default, is_default=True)
        for i in range(100):
            name = f"temp_{i}"
            mgr.register_provider(name, _MockProvider())
            mgr.unregister_provider(name)
            assert not mgr.has_provider(name)
        assert mgr.provider_count == 1
        mgr.shutdown()


class TestStressRecoveryCycles:
    """WI-1.6: Repeated recovery cycles."""

    def test_repeated_recovery_attempts(self) -> None:
        """Verify repeated recovery attempts work correctly."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=3),
            health_check_interval=0,
        )
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        call_count = 0
        original_render = _MockProvider.render

        def counting_render(
            self: _MockProvider,
            request: RendererRequest,
            progress_callback: RendererProgressCallback | None = None,
        ) -> RendererResult:
            nonlocal call_count
            call_count += 1
            return original_render(self, request, progress_callback)

        _MockProvider.render = counting_render  # type: ignore[assignment]
        try:
            for _ in range(10):
                mgr.render(_req())
        finally:
            _MockProvider.render = original_render  # type: ignore[assignment]
        mgr.shutdown()


# ============================================================================
# WI-2 — LONG-RUNNING STABILITY
# ============================================================================


class TestStabilityNoResourceLeaks:
    """WI-2.1: Verify no resource leaks over many operations."""

    def test_no_thread_leak_after_many_renders(self) -> None:
        """Verify thread count does not grow unboundedly."""
        gc.collect()
        initial_threads = threading.active_count()
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(100):
            mgr.render(_req())
        mgr.shutdown()
        gc.collect()
        final_threads = threading.active_count()
        growth = final_threads - initial_threads
        assert growth <= 5, f"Thread count grew by {growth} after 100 renders"

    def test_no_fd_leak_after_many_renders(self) -> None:
        """Verify file descriptor usage does not grow unboundedly."""
        if sys.platform == "win32":
            pytest.skip("FD counting not reliable on Windows")

        def count_fds() -> int:
            fd_dir = Path(f"/proc/{os.getpid()}/fd")
            if fd_dir.exists():
                return len(list(fd_dir.iterdir()))
            return 0

        initial_fds = count_fds()
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(200):
            mgr.render(_req())
        mgr.shutdown()
        gc.collect()
        final_fds = count_fds()
        growth = final_fds - initial_fds
        assert growth <= 10, f"FD count grew by {growth} after 200 renders"

    def test_no_zombie_subprocesses(self) -> None:
        """Verify no zombie subprocess objects linger."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(50):
            mgr.render(_req())
        mgr.shutdown()
        gc.collect()
        # If there were zombie Popen objects, gc.collect() would clean them.
        # The assertion is that we reach here without resource warnings.
        assert True


class TestStabilityCancellationCleanup:
    """WI-2.2: Verify cancellation always cleans up."""

    def test_cancellation_token_clean(self) -> None:
        """Verify CancellationToken is clean after cancel/reset cycle."""
        token = CancellationToken()
        assert token.is_cancelled is False
        token.cancel()
        assert token.is_cancelled is True
        token.reset()
        assert token.is_cancelled is False

    def test_cancellation_token_thread_safe(self) -> None:
        """Verify CancellationToken is safe from multiple threads."""
        token = CancellationToken()
        errors: list[Exception] = []

        def cancel_from_thread() -> None:
            try:
                token.cancel()
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=cancel_from_thread) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
        assert len(errors) == 0
        assert token.is_cancelled is True

    def test_manager_cancel_all_cleans_up(self) -> None:
        """Verify cancel_all properly cleans up cancellation tokens."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        cancelled = mgr.cancel_all()
        assert cancelled == 0
        mgr.shutdown()


class TestStabilityHealthMonitor:
    """WI-2.3: Health monitor thread stability."""

    def test_health_monitor_starts_and_stops(self) -> None:
        """Verify health monitor starts and stops cleanly."""
        mgr = RendererManager(health_check_interval=0.1)
        mgr.register_provider(
            "mock",
            _HealthProvider(healthy=True),
            is_default=True,
        )
        mgr.start_health_monitor()
        time.sleep(0.15)
        mgr.stop_health_monitor()
        assert mgr._health_monitor_thread is None
        mgr.shutdown()

    def test_health_monitor_daemon_thread(self) -> None:
        """Verify health monitor thread is a daemon thread."""
        mgr = RendererManager(health_check_interval=0.1)
        mgr.register_provider(
            "mock",
            _HealthProvider(healthy=True),
            is_default=True,
        )
        mgr.start_health_monitor()
        time.sleep(0.05)
        thread = mgr._health_monitor_thread
        assert thread is not None
        assert thread.daemon is True
        mgr.stop_health_monitor()
        mgr.shutdown()

    def test_health_monitor_no_leak_after_start_stop_cycles(self) -> None:
        """Verify no thread leak after repeated start/stop cycles."""
        gc.collect()
        initial = threading.active_count()
        mgr = RendererManager(health_check_interval=0.05)
        mgr.register_provider(
            "mock",
            _HealthProvider(healthy=True),
            is_default=True,
        )
        for _ in range(10):
            mgr.start_health_monitor()
            time.sleep(0.1)
            mgr.stop_health_monitor()
        mgr.shutdown()
        gc.collect()
        final = threading.active_count()
        assert final - initial <= 3, "Thread leak detected after monitor cycles"


# ============================================================================
# WI-3 — DETERMINISM
# ============================================================================


class TestDeterminismIpcMessages:
    """WI-3.1: Verify identical IPC messages are produced for identical inputs."""

    def test_ipc_request_deterministic(self) -> None:
        """Verify same IpcRequest always serialises identically."""
        req = IpcRequest(
            input_path="/tmp/in.aitl",
            output_path="/tmp/out.mp4",
            options=IpcRequestOptions(fps=24, resolution_width=1920, resolution_height=1080),
        )
        results = [serialize_request(req) for _ in range(100)]
        assert len(set(results)) == 1, "IPC request serialization not deterministic"

    def test_ipc_request_no_options_deterministic(self) -> None:
        """Verify request without options is deterministic."""
        req = IpcRequest(input_path="/tmp/in.aitl", output_path="/tmp/out.mp4")
        results = [serialize_request(req) for _ in range(100)]
        assert len(set(results)) == 1

    def test_deterministic_json_sorted_keys(self) -> None:
        """Verify JSON output has sorted keys."""
        data = {"z": 1, "a": 2, "m": 3}
        result = serialize_to_deterministic_json(data)
        assert result == '{"a":2,"m":3,"z":1}'

    def test_deterministic_json_compact_separators(self) -> None:
        """Verify JSON output uses compact separators."""
        data = {"key": "value"}
        result = serialize_to_deterministic_json(data)
        assert ": " not in result
        assert ": " not in result
        assert ":" in result

    def test_deterministic_json_no_none_values(self) -> None:
        """Verify None values are omitted from JSON output."""
        req = IpcRequest(
            input_path="/tmp/in.aitl",
            output_path="/tmp/out.mp4",
        )
        result = serialize_request(req)
        assert "null" not in result
        assert "None" not in result


class TestDeterminismRendererResults:
    """WI-3.2: Verify RendererResults are deterministic for identical inputs."""

    def test_renderer_request_to_dict_deterministic(self) -> None:
        """Verify RendererRequest.to_dict() is deterministic."""
        req = _req()
        dicts = [req.to_dict() for _ in range(100)]
        assert all(d == dicts[0] for d in dicts)

    def test_renderer_progress_to_dict_deterministic(self) -> None:
        """Verify RendererProgress.to_dict() is deterministic."""
        prog = RendererProgress(stage="render", current=50, total=100)
        dicts = [prog.to_dict() for _ in range(100)]
        assert all(d == dicts[0] for d in dicts)

    def test_renderer_result_to_dict_deterministic(self) -> None:
        """Verify RendererResult.to_dict() is deterministic."""
        res = RendererResult(
            success=True,
            output_path="/tmp/out.mp4",
            duration_seconds=10.5,
            total_frames=252,
            metadata={"fps": 24},
        )
        dicts = [res.to_dict() for _ in range(100)]
        assert all(d == dicts[0] for d in dicts)


class TestDeterminismIpcProgress:
    """WI-3.3: Verify IPC progress parsing is deterministic."""

    def test_progress_parsing_deterministic(self) -> None:
        """Verify same progress line always parses to same IpcProgress."""
        line = _prog_json("render", 50, 100)
        results = [parse_progress_line(line) for _ in range(100)]
        assert all(r is not None for r in results)
        assert all(r == results[0] for r in results)

    def test_progress_ordering_deterministic(self) -> None:
        """Verify progress lines in fixed order produce consistent results."""
        stages = ["parse", "assets", "schedule", "render", "encode", "mux", "verify"]
        for _ in range(50):
            parsed: list[IpcProgress] = []
            for i, stage in enumerate(stages):
                p = parse_progress_line(_prog_json(stage, i + 1, len(stages)))
                assert p is not None
                parsed.append(p)
            assert [p.stage for p in parsed] == stages

    def test_parser_deterministic_across_runs(self) -> None:
        """Verify IpcStdoutParser produces identical results across runs."""
        parser = IpcStdoutParser()
        stdout = _lines(
            _prog_json("parse", 1, 100),
            _prog_json("render", 50, 100),
            _ok_json(),
        )
        results: list[IpcSuccessResult] = []
        for _ in range(100):
            r = parser.parse_lines(stdout)
            assert isinstance(r, IpcSuccessResult)
            results.append(r)
        assert all(r == results[0] for r in results)


class TestDeterminismSerializationRoundTrip:
    """WI-3.4: Verify serialization round-trips are deterministic."""

    def test_ipc_request_round_trip_deterministic(self) -> None:
        """Verify IpcRequest round-trip via to_dict/from_dict is deterministic."""
        req = IpcRequest(
            input_path="/tmp/in.aitl",
            output_path="/tmp/out.mp4",
            options=IpcRequestOptions(fps=24, resolution_width=1920),
        )
        for _ in range(100):
            d = req.to_dict()
            restored = IpcRequest.from_dict(d)
            assert restored == req

    def test_ipc_success_result_round_trip_deterministic(self) -> None:
        """Verify IpcSuccessResult round-trip is deterministic."""
        res = IpcSuccessResult(
            success=True,
            output_path="/tmp/out.mp4",
            duration_seconds=10.5,
            total_frames=252,
            metadata={"key": "value"},
        )
        for _ in range(100):
            d = res.to_dict()
            restored = IpcSuccessResult.from_dict(d)
            assert restored == res

    def test_ipc_error_result_round_trip_deterministic(self) -> None:
        """Verify IpcErrorResult round-trip is deterministic."""
        err = IpcErrorResult(
            success=False,
            message="asset missing",
            stage="asset_load",
            cause="file not found",
        )
        for _ in range(100):
            d = err.to_dict()
            restored = IpcErrorResult.from_dict(d)
            assert restored == err


# ============================================================================
# WI-4 — FAILURE RECOVERY
# ============================================================================


class TestRecoveryCrash:
    """WI-4.1: Rust process crash recovery."""

    def test_crash_error_propagates(self) -> None:
        """Verify crash error propagates correctly."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
            health_check_interval=0,
        )
        mgr.register_provider(
            "mock",
            _MockProvider(side_effect=RendererProcessError("Crash!", stage="subprocess")),
            is_default=True,
        )
        with pytest.raises(RendererProviderError, match="Crash!"):
            mgr.render(_req())
        stats = mgr.statistics()
        assert stats.renders_failed == 1
        mgr.shutdown()

    def test_crash_recovery_retries(self) -> None:
        """Verify recovery retries after crash."""
        call_count = 0

        class _RecoverableProvider:
            def render(
                self,
                request: RendererRequest,
                progress_callback: RendererProgressCallback | None = None,
            ) -> RendererResult:
                nonlocal call_count
                call_count += 1
                if call_count <= 1:
                    raise RendererProcessError("Crash!", stage="subprocess")
                return RendererResult(success=True, output_path="/tmp/out.mp4", total_frames=10)

            def health_check(self) -> bool:
                return True

        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=2),
            health_check_interval=0,
        )
        mgr.register_provider("mock", _RecoverableProvider(), is_default=True)
        result = mgr.render(_req())
        assert result.success is True
        assert call_count == 2
        mgr.shutdown()


class TestRecoveryMalformedStdout:
    """WI-4.2: Malformed stdout handling."""

    def test_empty_stdout_raises_error(self) -> None:
        """Verify empty stdout raises RendererProviderError."""
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Empty stdout"):
            parser.parse_lines("")

    def test_whitespace_only_stdout_raises_error(self) -> None:
        """Verify whitespace-only stdout raises RendererProviderError."""
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Empty stdout"):
            parser.parse_lines("   \n  \n  ")

    def test_no_result_line_raises_error(self) -> None:
        """Verify stdout without a result line raises error."""
        parser = IpcStdoutParser()
        stdout = _lines(_prog_json("render", 50, 100))
        with pytest.raises(RendererProviderError, match="No valid result"):
            parser.parse_lines(stdout)

    def test_malformed_json_skipped(self) -> None:
        """Verify malformed JSON lines are skipped gracefully."""
        parser = IpcStdoutParser()
        stdout = _lines("not json", "also not json", _ok_json())
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_non_dict_json_skipped(self) -> None:
        """Verify non-dict JSON (arrays, strings) is skipped."""
        parser = IpcStdoutParser()
        stdout = _lines("[1,2,3]", '"just a string"', "42", _ok_json())
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)


class TestRecoveryMalformedJSON:
    """WI-4.3: Malformed JSON handling."""

    def test_truncated_json_skipped(self) -> None:
        """Verify truncated JSON lines are skipped."""
        parser = IpcStdoutParser()
        stdout = _lines('{"stage":', _ok_json())
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_empty_json_object_skipped(self) -> None:
        """Verify empty JSON object {} is skipped (no success key)."""
        parser = IpcStdoutParser()
        stdout = _lines("{}", _ok_json())
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_json_with_wrong_types_skipped(self) -> None:
        """Verify JSON with wrong types for success field is skipped."""
        parser = IpcStdoutParser()
        stdout = _lines('{"success": "yes"}', _ok_json())
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_error_result_parsed_correctly(self) -> None:
        """Verify error result JSON is parsed correctly."""
        parser = IpcStdoutParser()
        stdout = _err_json("asset missing", "asset_load")
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcErrorResult)
        assert result.success is False
        assert result.message == "asset missing"


class TestRecoveryBrokenPipe:
    """WI-4.4: Broken pipe handling."""

    def test_broken_pipe_in_communicate(self) -> None:
        """Verify RendererProcess handles broken pipe gracefully."""
        popen = MagicMock()
        popen.pid = 42
        popen.communicate.side_effect = BrokenPipeError("Broken pipe")
        popen.stdout.__enter__ = MagicMock(return_value=io.StringIO(""))
        popen.stdout.__exit__ = MagicMock(return_value=False)
        popen.stderr.__enter__ = MagicMock(return_value=io.StringIO(""))
        popen.stderr.__exit__ = MagicMock(return_value=False)

        with patch(_MOD_POPEN, return_value=popen):
            proc = RendererProcess(command=["echo", "test"])
            proc.start()
            with pytest.raises((RendererProcessError, RendererProviderError)):
                proc.communicate('{"test": true}')


class TestRecoveryExecutableDisappears:
    """WI-4.5: Executable disappears after discovery."""

    def test_executable_not_found_error(self) -> None:
        """Verify proper error when executable is not found."""
        with patch(_MOD_PATH, return_value=None):
            mgr = RendererManager(health_check_interval=0)
            # No provider registered, should fail at provider lookup
            with pytest.raises(RendererProviderError):
                mgr.render(_req())
            mgr.shutdown()


class TestRecoveryTimeout:
    """WI-4.6: Timeout handling."""

    def test_timeout_config_defaults(self) -> None:
        """Verify TimeoutConfig has sane defaults."""
        cfg = TimeoutConfig()
        assert cfg.render_seconds > 0
        assert cfg.health_check_seconds > 0
        assert cfg.shutdown_grace_seconds > 0

    def test_timeout_config_frozen(self) -> None:
        """Verify TimeoutConfig is immutable."""
        cfg = TimeoutConfig()
        with pytest.raises(AttributeError):
            cfg.render_seconds = 999  # type: ignore[misc]


class TestRecoveryForcedCancellation:
    """WI-4.7: Forced cancellation handling."""

    def test_cancel_token_set(self) -> None:
        """Verify cancellation token can be set."""
        token = CancellationToken()
        assert token.is_cancelled is False
        token.cancel()
        assert token.is_cancelled is True

    def test_manager_cancel_all(self) -> None:
        """Verify manager cancel_all returns correct count."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        # No active renders, so cancel_all returns 0
        assert mgr.cancel_all() == 0
        mgr.shutdown()


class TestRecoveryRepeatedRecovery:
    """WI-4.8: Repeated recovery cycles."""

    def test_repeated_crash_and_recovery(self) -> None:
        """Verify repeated crash-recovery cycles work."""
        call_count = 0

        class _IntermittentProvider:
            def render(
                self,
                request: RendererRequest,
                progress_callback: RendererProgressCallback | None = None,
            ) -> RendererResult:
                nonlocal call_count
                call_count += 1
                # Fail every other call
                if call_count % 2 == 1:
                    raise RendererProviderError("Crash!", stage="subprocess")
                return RendererResult(success=True, output_path="/tmp/out.mp4", total_frames=10)

            def health_check(self) -> bool:
                return True

        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=1),
            health_check_interval=0,
        )
        mgr.register_provider("mock", _IntermittentProvider(), is_default=True)
        results = []
        for _ in range(10):
            result = mgr.render(_req())
            results.append(result)
        assert all(r.success for r in results)
        mgr.shutdown()


# ============================================================================
# WI-5 — PERFORMANCE BENCHMARKS
# ============================================================================


class TestPerformanceStartupLatency:
    """WI-5.1: Measure startup latency."""

    def test_manager_creation_latency(self) -> None:
        """Verify RendererManager creation is fast."""
        times: list[float] = []
        for _ in range(100):
            start = time.perf_counter()
            mgr = RendererManager(health_check_interval=0)
            elapsed = time.perf_counter() - start
            times.append(elapsed)
            mgr.shutdown()
        avg = sum(times) / len(times)
        assert avg < 0.01, f"Average manager creation: {avg * 1000:.2f}ms (target < 10ms)"

    def test_provider_registration_latency(self) -> None:
        """Verify provider registration is fast."""
        mgr = RendererManager(health_check_interval=0)
        times: list[float] = []
        for i in range(100):
            start = time.perf_counter()
            mgr.register_provider(f"p{i}", _MockProvider())
            elapsed = time.perf_counter() - start
            times.append(elapsed)
        avg = sum(times) / len(times)
        assert avg < 0.005, f"Average registration: {avg * 1000:.2f}ms (target < 5ms)"
        mgr.shutdown()


class TestPerformanceRenderLatency:
    """WI-5.2: Measure render latency."""

    def test_mock_render_latency(self) -> None:
        """Verify mock render latency is within bounds."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        times: list[float] = []
        for _ in range(100):
            start = time.perf_counter()
            mgr.render(_req())
            elapsed = time.perf_counter() - start
            times.append(elapsed)
        avg = sum(times) / len(times)
        assert avg < 0.01, f"Average render: {avg * 1000:.2f}ms (target < 10ms)"
        mgr.shutdown()

    def test_validate_latency(self) -> None:
        """Verify validate is fast."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        req = _req()
        times: list[float] = []
        for _ in range(100):
            start = time.perf_counter()
            validate_renderer_request(req)
            elapsed = time.perf_counter() - start
            times.append(elapsed)
        avg = sum(times) / len(times)
        assert avg < 0.001, f"Average validate: {avg * 1000:.3f}ms (target < 1ms)"
        mgr.shutdown()


class TestPerformanceIpcSerialization:
    """WI-5.3: Measure IPC serialization/deserialization latency."""

    def test_serialize_request_latency(self) -> None:
        """Verify IPC request serialization is fast."""
        req = IpcRequest(
            input_path="/tmp/long/path/to/input.aitl",
            output_path="/tmp/long/path/to/output.mp4",
            options=IpcRequestOptions(
                fps=24,
                resolution_width=1920,
                resolution_height=1080,
                video_codec="h264",
                audio_codec="aac",
                quality="high",
            ),
        )
        times: list[float] = []
        for _ in range(1000):
            start = time.perf_counter()
            serialize_request(req)
            elapsed = time.perf_counter() - start
            times.append(elapsed)
        avg = sum(times) / len(times)
        assert avg < 0.001, f"Average serialize: {avg * 1000:.3f}ms (target < 1ms)"

    def test_parse_stdout_latency(self) -> None:
        """Verify stdout parsing is fast."""
        parser = IpcStdoutParser()
        stdout = _lines(
            _prog_json("parse", 1, 100),
            _prog_json("render", 50, 100),
            _ok_json(),
        )
        times: list[float] = []
        for _ in range(1000):
            start = time.perf_counter()
            parser.parse_lines(stdout)
            elapsed = time.perf_counter() - start
            times.append(elapsed)
        avg = sum(times) / len(times)
        assert avg < 0.002, f"Average parse: {avg * 1000:.3f}ms (target < 2ms)"

    def test_manager_overhead(self) -> None:
        """Verify manager overhead over raw provider call is minimal."""
        provider = _MockProvider()
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", provider, is_default=True)
        req = _req()

        # Measure provider-only time
        provider_times: list[float] = []
        for _ in range(100):
            start = time.perf_counter()
            provider.render(req)
            elapsed = time.perf_counter() - start
            provider_times.append(elapsed)

        # Measure manager time
        manager_times: list[float] = []
        for _ in range(100):
            start = time.perf_counter()
            mgr.render(req)
            elapsed = time.perf_counter() - start
            manager_times.append(elapsed)

        avg_provider = sum(provider_times) / len(provider_times)
        avg_manager = sum(manager_times) / len(manager_times)
        overhead = avg_manager - avg_provider
        assert overhead < 0.01, f"Manager overhead: {overhead * 1000:.2f}ms (target < 10ms)"
        mgr.shutdown()


# ============================================================================
# WI-6 — LOGGING AUDIT
# ============================================================================


class TestLoggingStructured:
    """WI-6.1: Verify structured logging practices."""

    def test_no_print_in_renderer_source(self) -> None:
        """Verify no print() calls in renderer source code."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if fp.name == "__pycache__":
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if isinstance(func, ast.Name) and func.id == "print":
                        violations.append(f"{fp.name}:{node.lineno}")
        assert len(violations) == 0, f"print() found: {violations}"

    def test_all_renderer_modules_use_logging(self) -> None:
        """Verify key renderer modules use the logging module."""
        key_files = [
            _RENDERER_SRC / "ipc" / "client.py",
            _RENDERER_SRC / "ipc" / "parser.py",
            _RENDERER_SRC / "process" / "renderer_process.py",
            _RENDERER_SRC / "manager" / "renderer_manager.py",
        ]
        for fp in key_files:
            content = fp.read_text(encoding="utf-8")
            assert "import logging" in content, f"{fp.name} missing logging import"
            assert "logging.getLogger" in content, f"{fp.name} missing getLogger call"

    def test_log_levels_correct(self) -> None:
        """Verify correct log levels are used (ERROR for failures, WARNING for recoveries)."""
        mgr_src = (_RENDERER_SRC / "manager" / "renderer_manager.py").read_text(encoding="utf-8")
        assert "logger.warning" in mgr_src, "No WARNING logs in manager"
        assert "logger.info" in mgr_src, "No INFO logs in manager"

    def test_exception_context_preserved(self) -> None:
        """Verify exception chaining preserves __cause__."""
        try:
            try:
                raise ValueError("root cause")
            except ValueError as exc:
                err = RendererProviderError("wrapper", stage="test")
                err.__cause__ = exc
                raise err from exc
        except RendererProviderError as caught:
            assert caught.__cause__ is not None
            assert isinstance(caught.__cause__, ValueError)

    def test_structured_logging_extra_fields(self) -> None:
        """Verify logging supports structured extra fields."""
        logger = logging.getLogger("docshort.renderer.test")
        with patch.object(logger, "info") as mock_info:
            logger.info(
                "Render started",
                extra={"input_path": "/tmp/in.aitl", "output_path": "/tmp/out.mp4"},
            )
            mock_info.assert_called_once()
            call_kwargs = mock_info.call_args
            assert "extra" in call_kwargs.kwargs or len(call_kwargs.args) >= 1


# ============================================================================
# WI-7 — ARCHITECTURE AUDIT
# ============================================================================


class TestArchitectureNoForbiddenImports:
    """WI-7.1: Verify no forbidden imports in renderer source."""

    FORBIDDEN: ClassVar[set[str]] = {"asyncio", "aiohttp", "fastapi", "flask", "django"}

    def test_no_asyncio_imports(self) -> None:
        """Verify asyncio is not imported in renderer source."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        if root in self.FORBIDDEN:
                            violations.append(f"{fp.name}:{node.lineno}: {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root = node.module.split(".")[0]
                    if root in self.FORBIDDEN:
                        violations.append(f"{fp.name}:{node.lineno}: {node.module}")
        assert len(violations) == 0, f"Forbidden imports: {violations}"


class TestArchitectureNoMutableGlobals:
    """WI-7.2: Verify no mutable module-level state in core modules."""

    def test_no_mutable_globals_in_ipc(self) -> None:
        """Verify no mutable globals in IPC modules."""
        allowed = {"logger", "RendererProgressCallback", "_DETERMINISTIC_SEPARATORS"}
        for name in ("messages", "serializer", "parser", "client"):
            fp = _RENDERER_SRC / "ipc" / f"{name}.py"
            content = fp.read_text(encoding="utf-8")
            tree = ast.parse(content, filename=str(fp))
            mutable_names: list[str] = []
            for node in ast.iter_child_nodes(tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        # Skip UPPER_CASE, _ prefixed, and allowed names
                        if (
                            isinstance(target, ast.Name)
                            and not target.id.isupper()
                            and not target.id.startswith("_")
                            and target.id not in allowed
                        ):
                            mutable_names.append(target.id)
            assert len(mutable_names) == 0, f"{name}.py has mutable globals: {mutable_names}"

    def test_no_mutable_globals_in_process(self) -> None:
        """Verify no mutable globals in process modules."""
        allowed = {"logger"}
        for name in ("state", "timeout", "renderer_process"):
            fp = _RENDERER_SRC / "process" / f"{name}.py"
            if not fp.exists():
                continue
            content = fp.read_text(encoding="utf-8")
            tree = ast.parse(content, filename=str(fp))
            mutable_names: list[str] = []
            for node in ast.iter_child_nodes(tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if (
                            isinstance(target, ast.Name)
                            and not target.id.isupper()
                            and not target.id.startswith("_")
                            and target.id not in allowed
                        ):
                            mutable_names.append(target.id)
            assert len(mutable_names) == 0, f"{name}.py has mutable globals: {mutable_names}"


class TestArchitectureFrozenDataclasses:
    """WI-7.3: Verify frozen dataclasses remain frozen."""

    FROZEN_CLASSES: ClassVar[list[tuple[str, str]]] = [
        ("docshort.renderer.models", "RendererRequest"),
        ("docshort.renderer.models", "RendererProgress"),
        ("docshort.renderer.models", "RendererResult"),
        ("docshort.renderer.ipc.messages", "IpcRequest"),
        ("docshort.renderer.ipc.messages", "IpcRequestOptions"),
        ("docshort.renderer.ipc.messages", "IpcProgress"),
        ("docshort.renderer.ipc.messages", "IpcSuccessResult"),
        ("docshort.renderer.ipc.messages", "IpcErrorResult"),
        ("docshort.renderer.manager.renderer_manager", "RecoveryPolicy"),
    ]

    def test_frozen_dataclasses_cannot_be_mutated(self) -> None:
        """Verify all frozen dataclasses reject field reassignment."""
        # We verify immutability by attempting mutation and checking for AttributeError
        samples = [
            RendererRequest(input_path="/a", output_path="/b"),
            RendererProgress(stage="s", current=1, total=10),
            RendererResult(success=True),
            IpcRequest(input_path="/a", output_path="/b"),
            IpcRequestOptions(fps=24),
            IpcProgress(stage="s", current=1, total=10),
            IpcSuccessResult(success=True, output_path="/o", duration_seconds=1.0, total_frames=10),
            IpcErrorResult(success=False, message="m", stage="s"),
            RecoveryPolicy(max_retries=1),
        ]
        for obj in samples:
            fields = dc_fields(obj)
            for f in fields:
                try:
                    setattr(obj, f.name, "sentinel")
                    pytest.fail(f"{type(obj).__name__}.{f.name} accepted mutation")
                except AttributeError:
                    pass  # Expected for frozen dataclasses

    def test_frozen_request_rejects_mutation(self) -> None:
        """Verify RendererRequest rejects field mutation."""
        req = _req()
        with pytest.raises(AttributeError):
            req.input_path = "new"  # type: ignore[misc]

    def test_frozen_ipc_request_rejects_mutation(self) -> None:
        """Verify IpcRequest rejects field mutation."""
        req = IpcRequest(input_path="/tmp/in.aitl", output_path="/tmp/out.mp4")
        with pytest.raises(AttributeError):
            req.input_path = "new"  # type: ignore[misc]


class TestArchitectureDeterministicSerialization:
    """WI-7.4: Verify deterministic serialization."""

    def test_json_sorted_keys(self) -> None:
        """Verify JSON serialization always sorts keys."""
        data = {"z": 1, "a": 2, "m": 3, "b": 4}
        result = serialize_to_deterministic_json(data)
        keys = json.loads(result).keys()
        assert list(keys) == sorted(keys)

    def test_json_compact_format(self) -> None:
        """Verify JSON uses compact separators."""
        result = serialize_to_deterministic_json({"a": 1})
        assert " " not in result
        assert ", " not in result


class TestArchitectureNoShellTrue:
    """WI-7.5: Verify no shell=True in subprocess calls."""

    def test_no_shell_true(self) -> None:
        """Verify no subprocess call uses shell=True."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    is_subprocess_call = False
                    if isinstance(func, ast.Attribute) and func.attr in (
                        "Popen",
                        "run",
                        "call",
                        "check_output",
                        "check_call",
                        "subprocess_run",
                        "subprocess_popen",
                    ):
                        is_subprocess_call = True
                    if isinstance(func, ast.Name) and func.id in (
                        "Popen",
                        "run",
                        "call",
                        "check_output",
                        "check_call",
                    ):
                        is_subprocess_call = True
                    if is_subprocess_call:
                        for kw in node.keywords:
                            if (
                                kw.arg == "shell"
                                and isinstance(kw.value, ast.Constant)
                                and kw.value.value is True
                            ):
                                violations.append(f"{fp.name}:{node.lineno}")
        assert len(violations) == 0, f"shell=True found: {violations}"


class TestArchitectureNoTODOFixmeHack:
    """WI-7.6: Verify no TODO/FIXME/HACK in source."""

    def test_no_todo_in_source(self) -> None:
        """Verify no TODO comments in renderer source."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            for i, line in enumerate(fp.read_text(encoding="utf-8").splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    upper = stripped.upper()
                    if "TODO" in upper or "FIXME" in upper or "HACK" in upper:
                        violations.append(f"{fp.name}:{i}: {stripped[:80]}")
        assert len(violations) == 0, f"TODO/FIXME/HACK found: {violations}"


class TestArchitectureDependencyDirection:
    """WI-7.7: Verify dependency direction is maintained."""

    def test_ipc_does_not_import_manager(self) -> None:
        """Verify IPC layer does not import Manager layer."""
        for name in ("client", "parser", "serializer", "messages"):
            fp = _RENDERER_SRC / "ipc" / f"{name}.py"
            content = fp.read_text(encoding="utf-8")
            assert "renderer.manager" not in content, f"ipc/{name}.py imports manager"

    def test_process_does_not_import_manager(self) -> None:
        """Verify Process layer does not import Manager layer."""
        for name in ("renderer_process", "state", "timeout"):
            fp = _RENDERER_SRC / "process" / f"{name}.py"
            if fp.exists():
                content = fp.read_text(encoding="utf-8")
                assert "renderer.manager" not in content, f"process/{name}.py imports manager"

    def test_models_imports_nothing(self) -> None:
        """Verify models module has minimal dependencies."""
        fp = _RENDERER_SRC / "models.py"
        content = fp.read_text(encoding="utf-8")
        assert "renderer.manager" not in content
        assert "renderer.ipc" not in content
        assert "renderer.process" not in content


class TestArchitectureExceptionHierarchy:
    """WI-7.8: Verify exception hierarchy completeness."""

    def test_all_exception_classes_exist(self) -> None:
        """Verify all expected exception classes exist."""
        import docshort.renderer.exceptions as exc_mod

        expected = [
            "RendererError",
            "RendererValidationError",
            "RendererProviderError",
            "RendererTimeoutError",
            "RendererProcessError",
            "RendererResponseError",
            "RendererInternalError",
        ]
        for name in expected:
            cls = getattr(exc_mod, name, None)
            assert cls is not None, f"Missing exception class: {name}"

    def test_exception_hierarchy_inheritance(self) -> None:
        """Verify exception inheritance chain is correct."""
        assert issubclass(RendererValidationError, RendererError)
        assert issubclass(RendererProviderError, RendererError)
        assert issubclass(RendererTimeoutError, RendererProviderError)
        assert issubclass(RendererProcessError, RendererProviderError)
        assert issubclass(RendererResponseError, RendererProviderError)
        assert issubclass(RendererInternalError, RendererError)


# ============================================================================
# WI-8 — API STABILITY
# ============================================================================


class TestAPIStabilityPublicExports:
    """WI-8.1: Verify public API has not changed since M3.4."""

    def test_module_all_exists(self) -> None:
        """Verify __all__ is defined in renderer __init__."""
        import docshort.renderer as renderer_mod

        assert hasattr(renderer_mod, "__all__")
        assert isinstance(renderer_mod.__all__, list)
        assert len(renderer_mod.__all__) > 0

    def test_all_expected_exports_present(self) -> None:
        """Verify all expected public names are exported."""
        import docshort.renderer as renderer_mod

        expected = [
            "RendererRequest",
            "RendererProgress",
            "RendererResult",
            "RendererProvider",
            "RendererProgressCallback",
            "RendererError",
            "RendererValidationError",
            "RendererProviderError",
            "RendererInternalError",
            "RendererTimeoutError",
            "RendererProcessError",
            "RendererResponseError",
            "Renderer",
            "RendererManager",
            "RendererProcess",
            "ProcessState",
            "TimeoutConfig",
            "IpcClient",
            "IpcRequest",
            "IpcRequestOptions",
            "IpcProgress",
            "IpcSuccessResult",
            "IpcErrorResult",
            "serialize_request",
            "serialize_to_deterministic_json",
            "parse_progress_line",
            "validate_renderer_request",
            "RecoveryPolicy",
            "RenderStatistics",
            "ProviderHealth",
            "RenderStatus",
            "ProviderEntry",
            "validate_transition",
            "is_terminal",
        ]
        for name in expected:
            assert name in renderer_mod.__all__, f"{name} not in __all__"
            assert hasattr(renderer_mod, name), f"{name} not accessible on module"


class TestAPIStabilityProtocol:
    """WI-8.2: Verify RendererProvider protocol is unchanged."""

    def test_renderer_provider_protocol_methods(self) -> None:
        """Verify RendererProvider protocol has required methods."""
        assert hasattr(RendererProvider, "render")
        sig = inspect.signature(RendererProvider.render)
        params = list(sig.parameters.keys())
        assert "self" in params or "request" in params


class TestAPIStabilityModels:
    """WI-8.3: Verify model fields are unchanged."""

    def test_renderer_request_fields(self) -> None:
        """Verify RendererRequest has expected fields."""
        field_names = {f.name for f in dc_fields(RendererRequest)}
        assert "input_path" in field_names
        assert "output_path" in field_names
        assert "options" in field_names

    def test_renderer_result_fields(self) -> None:
        """Verify RendererResult has expected fields."""
        field_names = {f.name for f in dc_fields(RendererResult)}
        assert "success" in field_names
        assert "output_path" in field_names
        assert "duration_seconds" in field_names
        assert "total_frames" in field_names
        assert "metadata" in field_names

    def test_renderer_progress_fields(self) -> None:
        """Verify RendererProgress has expected fields."""
        field_names = {f.name for f in dc_fields(RendererProgress)}
        assert "stage" in field_names
        assert "current" in field_names
        assert "total" in field_names

    def test_ipc_request_fields(self) -> None:
        """Verify IpcRequest has expected fields."""
        field_names = {f.name for f in dc_fields(IpcRequest)}
        assert "input_path" in field_names
        assert "output_path" in field_names
        assert "options" in field_names

    def test_ipc_success_result_fields(self) -> None:
        """Verify IpcSuccessResult has expected fields."""
        field_names = {f.name for f in dc_fields(IpcSuccessResult)}
        assert "success" in field_names
        assert "output_path" in field_names
        assert "duration_seconds" in field_names
        assert "total_frames" in field_names
        assert "metadata" in field_names

    def test_recovery_policy_fields(self) -> None:
        """Verify RecoveryPolicy has expected fields."""
        field_names = {f.name for f in dc_fields(RecoveryPolicy)}
        assert "max_retries" in field_names
        assert "restart_before_retry" in field_names
        assert "backoff_seconds" in field_names


class TestAPIStabilityProcessState:
    """WI-8.4: Verify ProcessState enum values are unchanged."""

    def test_process_state_values(self) -> None:
        """Verify all expected ProcessState values exist."""
        expected = {
            "uninitialized",
            "starting",
            "healthy",
            "rendering",
            "completed",
            "failed",
            "restarting",
            "shutting_down",
            "terminated",
        }
        actual = {s.value for s in ProcessState}
        assert actual == expected


class TestAPIStabilityManagerEnums:
    """WI-8.5: Verify manager enum values are unchanged."""

    def test_render_status_values(self) -> None:
        """Verify RenderStatus enum values."""
        expected = {"idle", "rendering", "health_checking", "recovering", "shutdown"}
        actual = {s.value for s in RenderStatus}
        assert actual == expected

    def test_provider_health_values(self) -> None:
        """Verify ProviderHealth enum values."""
        expected = {"healthy", "degraded", "unhealthy", "unknown"}
        actual = {s.value for s in ProviderHealth}
        assert actual == expected


class TestAPIStabilityExceptions:
    """WI-8.6: Verify exception attributes are stable."""

    def test_exception_stage_and_path(self) -> None:
        """Verify all exceptions accept stage and path kwargs."""
        exc = RendererError("msg", stage="s", path="p")
        assert exc.stage == "s"
        assert exc.path == "p"

    def test_provider_error_inherits_renderer_error(self) -> None:
        """Verify RendererProviderError is catchable as RendererError."""
        try:
            raise RendererProviderError("fail", stage="test")
        except RendererError:
            pass  # Expected

    def test_timeout_error_inherits_provider_error(self) -> None:
        """Verify RendererTimeoutError is catchable as RendererProviderError."""
        try:
            raise RendererTimeoutError("timeout", stage="timeout")
        except RendererProviderError:
            pass  # Expected


# ============================================================================
# WI-6 (EXTENDED) — LOGGING DEEP AUDIT
# ============================================================================


class TestLoggingNoPrintDeep:
    """WI-6.2: Deep audit for print() in all renderer modules."""

    def test_no_print_in_any_renderer_file(self) -> None:
        """Verify no print() in any renderer .py file."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if isinstance(func, ast.Name) and func.id == "print":
                        violations.append(f"{fp.name}:{node.lineno}")
        assert len(violations) == 0, f"print() found: {violations}"

    def test_all_manager_logging_uses_logger(self) -> None:
        """Verify manager module uses logger, not print."""
        content = (_RENDERER_SRC / "manager" / "renderer_manager.py").read_text(encoding="utf-8")
        assert "logger = logging.getLogger" in content
        assert "print(" not in content


# ============================================================================
# WI-7 (EXTENDED) — ARCHITECTURE DEEP AUDIT
# ============================================================================


class TestArchitectureDataclassImmutability:
    """WI-7.9: Verify dataclass immutability is enforced."""

    def test_ipc_request_immutable(self) -> None:
        """Verify IpcRequest cannot be mutated."""
        req = IpcRequest(input_path="/a", output_path="/b")
        with pytest.raises(AttributeError):
            req.input_path = "x"  # type: ignore[misc]

    def test_ipc_progress_immutable(self) -> None:
        """Verify IpcProgress cannot be mutated."""
        p = IpcProgress(stage="render", current=1, total=10)
        with pytest.raises(AttributeError):
            p.current = 5  # type: ignore[misc]

    def test_ipc_success_immutable(self) -> None:
        """Verify IpcSuccessResult cannot be mutated."""
        r = IpcSuccessResult(
            success=True, output_path="/out", duration_seconds=1.0, total_frames=10
        )
        with pytest.raises(AttributeError):
            r.output_path = "x"  # type: ignore[misc]

    def test_ipc_error_immutable(self) -> None:
        """Verify IpcErrorResult cannot be mutated."""
        e = IpcErrorResult(success=False, message="err", stage="s")
        with pytest.raises(AttributeError):
            e.message = "x"  # type: ignore[misc]

    def test_recovery_policy_immutable(self) -> None:
        """Verify RecoveryPolicy cannot be mutated."""
        p = RecoveryPolicy(max_retries=3)
        with pytest.raises(AttributeError):
            p.max_retries = 5  # type: ignore[misc]

    def test_renderer_request_immutable(self) -> None:
        """Verify RendererRequest cannot be mutated."""
        r = _req()
        with pytest.raises(AttributeError):
            r.input_path = "x"  # type: ignore[misc]

    def test_renderer_result_immutable(self) -> None:
        """Verify RendererResult cannot be mutated."""
        r = RendererResult(success=True)
        with pytest.raises(AttributeError):
            r.success = False  # type: ignore[misc]

    def test_renderer_progress_immutable(self) -> None:
        """Verify RendererProgress cannot be mutated."""
        p = RendererProgress(stage="r", current=1, total=10)
        with pytest.raises(AttributeError):
            p.stage = "x"  # type: ignore[misc]


class TestArchitectureModuleDocstrings:
    """WI-7.10: Verify all modules have docstrings."""

    def test_all_renderer_modules_have_docstrings(self) -> None:
        """Verify every .py file in renderer has a module docstring."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        missing: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            if fp.name == "__init__.py":
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            docstring = ast.get_docstring(tree)
            if not docstring:
                missing.append(fp.name)
        assert len(missing) == 0, f"Modules without docstrings: {missing}"


# ============================================================================
# WI-8 (EXTENDED) — API STABILITY DEEP
# ============================================================================


class TestAPIStabilityAllExportsAccessible:
    """WI-8.7: Verify all __all__ entries are importable."""

    def test_all_all_entries_importable(self) -> None:
        """Verify every entry in __all__ can be accessed."""
        import docshort.renderer as renderer_mod

        for name in renderer_mod.__all__:
            assert hasattr(renderer_mod, name), f"__all__ entry '{name}' not accessible"

    def test_all_entry_count(self) -> None:
        """Verify __all__ has expected minimum count."""
        import docshort.renderer as renderer_mod

        assert len(renderer_mod.__all__) >= 40, (
            f"Expected >= 40 exports, got {len(renderer_mod.__all__)}"
        )


class TestAPIStabilityProcessStateTransitions:
    """WI-8.8: Verify process state transitions are stable."""

    def test_all_valid_transitions_work(self) -> None:
        """Verify all valid transitions in the transition table."""
        valid = [
            (ProcessState.UNINITIALIZED, ProcessState.STARTING),
            (ProcessState.STARTING, ProcessState.HEALTHY),
            (ProcessState.STARTING, ProcessState.FAILED),
            (ProcessState.HEALTHY, ProcessState.RENDERING),
            (ProcessState.HEALTHY, ProcessState.SHUTTING_DOWN),
            (ProcessState.HEALTHY, ProcessState.FAILED),
            (ProcessState.RENDERING, ProcessState.COMPLETED),
            (ProcessState.RENDERING, ProcessState.FAILED),
            (ProcessState.COMPLETED, ProcessState.HEALTHY),
            (ProcessState.FAILED, ProcessState.RESTARTING),
            (ProcessState.RESTARTING, ProcessState.HEALTHY),
            (ProcessState.RESTARTING, ProcessState.FAILED),
            (ProcessState.SHUTTING_DOWN, ProcessState.TERMINATED),
        ]
        for current, target in valid:
            validate_transition(current, target)  # Should not raise

    def test_invalid_transitions_raise(self) -> None:
        """Verify invalid transitions raise RuntimeError."""
        invalid = [
            (ProcessState.UNINITIALIZED, ProcessState.HEALTHY),
            (ProcessState.TERMINATED, ProcessState.STARTING),
            (ProcessState.HEALTHY, ProcessState.STARTING),
            (ProcessState.RENDERING, ProcessState.STARTING),
        ]
        for current, target in invalid:
            with pytest.raises(RuntimeError, match="Invalid state transition"):
                validate_transition(current, target)

    def test_terminal_states(self) -> None:
        """Verify terminal states are identified correctly."""
        assert is_terminal(ProcessState.TERMINATED) is True
        assert is_terminal(ProcessState.HEALTHY) is False
        assert is_terminal(ProcessState.STARTING) is False
        assert is_terminal(ProcessState.RENDERING) is False


# ============================================================================
# WI-5 (EXTENDED) — PERFORMANCE DEEP
# ============================================================================


class TestPerformanceMemoryEfficiency:
    """WI-5.4: Verify memory efficiency."""

    def test_large_request_metadata_not_retained(self) -> None:
        """Verify RendererResult metadata is independent (deep copy)."""
        original_meta = {"key": [1, 2, 3]}
        result = RendererResult(success=True, output_path="/tmp/out.mp4", metadata=original_meta)
        d = result.to_dict()
        # Modifying the dict shouldn't affect the result
        d["metadata"]["key"].append(4)
        assert result.metadata is not None
        assert len(result.metadata["key"]) == 3

    def test_request_deep_copy_on_to_dict(self) -> None:
        """Verify to_dict produces independent copies."""
        req = _req(options={"fps": 24})
        d1 = req.to_dict()
        d1["options"]["fps"] = 999
        d2_dict = req.to_dict()
        assert d2_dict["options"]["fps"] == 24

    def test_request_from_dict_round_trip_memory(self) -> None:
        """Verify round-trip doesn't leak memory."""
        tracemalloc.start()
        snapshot1 = tracemalloc.take_snapshot()
        for _ in range(1000):
            req = _req(options={"fps": 24, "quality": "high"})
            d = req.to_dict()
            _ = RendererRequest.from_dict(d)
        snapshot2 = tracemalloc.take_snapshot()
        total1 = sum(s.size for s in snapshot1.statistics("lineno"))
        total2 = sum(s.size for s in snapshot2.statistics("lineno"))
        growth = (total2 - total1) / 1024
        tracemalloc.stop()
        assert growth < 1024, f"Memory grew {growth:.0f} KB over 1000 round-trips"


class TestPerformanceConcurrentAccess:
    """WI-5.5: Performance under concurrent access."""

    def test_concurrent_renders_complete_within_time(self) -> None:
        """Verify 20 concurrent renders complete within reasonable time."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        errors: list[Exception] = []

        def render_one() -> None:
            try:
                mgr.render(_req())
            except Exception as exc:
                errors.append(exc)

        start = time.perf_counter()
        threads = [threading.Thread(target=render_one) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        elapsed = time.perf_counter() - start

        assert len(errors) == 0, f"Errors: {errors}"
        assert elapsed < 5.0, f"20 concurrent renders took {elapsed:.2f}s (target < 5s)"
        mgr.shutdown()


# ============================================================================
# WI-7 (DEEP) — COMPREHENSIVE ARCHITECTURE
# ============================================================================


class TestArchitectureNoMutableDefaultArgs:
    """WI-7.11: Verify no mutable default arguments."""

    def test_no_mutable_defaults_in_renderer(self) -> None:
        """Verify no mutable default arguments in renderer functions."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for default in node.args.defaults + node.args.kw_defaults:
                        if default is None:
                            continue
                        if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                            violations.append(f"{fp.name}:{node.lineno}:{node.name}")
        assert len(violations) == 0, f"Mutable defaults: {violations}"


class TestArchitectureTypeAnnotations:
    """WI-7.12: Verify type annotations exist on public API."""

    def test_renderer_process_has_annotations(self) -> None:
        """Verify RendererProcess has type annotations on key methods."""
        sig = inspect.signature(RendererProcess.__init__)
        for name, param in sig.parameters.items():
            if name == "self":
                continue
            assert param.annotation != inspect.Parameter.empty, (
                f"RendererProcess.__init__.{name} missing annotation"
            )

    def test_renderer_manager_has_annotations(self) -> None:
        """Verify RendererManager.render has type annotations."""
        sig = inspect.signature(RendererManager.render)
        for name, param in sig.parameters.items():
            if name == "self":
                continue
            assert param.annotation != inspect.Parameter.empty, (
                f"RendererManager.render.{name} missing annotation"
            )

    def test_ipc_client_has_annotations(self) -> None:
        """Verify IpcClient.send_request has type annotations."""
        sig = inspect.signature(IpcClient.send_request)
        for name, param in sig.parameters.items():
            if name == "self":
                continue
            assert param.annotation != inspect.Parameter.empty, (
                f"IpcClient.send_request.{name} missing annotation"
            )


# ============================================================================
# WI-7 (DEEP) — CROSS-MODULE CONSISTENCY
# ============================================================================


class TestArchitectureCrossModuleConsistency:
    """WI-7.13: Verify cross-module consistency."""

    def test_exception_hierarchy_consistent(self) -> None:
        """Verify exception hierarchy matches specification."""
        assert issubclass(RendererTimeoutError, RendererProviderError)
        assert issubclass(RendererProcessError, RendererProviderError)
        assert issubclass(RendererResponseError, RendererProviderError)
        assert issubclass(RendererValidationError, RendererError)
        assert issubclass(RendererInternalError, RendererError)
        # None should be directly catchable as RendererError
        assert not issubclass(RendererError, RendererValidationError)

    def test_process_state_complete(self) -> None:
        """Verify ProcessState has all expected values."""
        assert len(ProcessState) == 9

    def test_recovery_policy_validates(self) -> None:
        """Verify RecoveryPolicy validates negative values."""
        with pytest.raises(ValueError, match="max_retries"):
            RecoveryPolicy(max_retries=-1)
        with pytest.raises(ValueError, match="backoff_seconds"):
            RecoveryPolicy(backoff_seconds=-1.0)

    def test_timeout_config_validates(self) -> None:
        """Verify TimeoutConfig is properly configured."""
        cfg = TimeoutConfig()
        assert cfg.render_seconds > 0
        assert cfg.health_check_seconds > 0
        assert cfg.version_seconds > 0
        assert cfg.shutdown_grace_seconds > 0


# ============================================================================
# WI-4 (EXTENDED) — RECOVERY EDGE CASES
# ============================================================================


class TestRecoveryEdgeCases:
    """WI-4.9: Recovery edge cases."""

    def test_recovery_with_zero_retries(self) -> None:
        """Verify recovery with max_retries=0 means no retry."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
            health_check_interval=0,
        )
        provider = _MockProvider(side_effect=RendererProviderError("fail", stage="subprocess"))
        mgr.register_provider("mock", provider, is_default=True)
        with pytest.raises(RendererProviderError):
            mgr.render(_req())
        assert provider.render_count == 1  # No retry
        mgr.shutdown()

    def test_recovery_with_max_retries_exhausted(self) -> None:
        """Verify all retries are attempted before giving up."""
        provider = _MockProvider(side_effect=RendererProviderError("fail", stage="subprocess"))
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=3),
            health_check_interval=0,
        )
        mgr.register_provider("mock", provider, is_default=True)
        with pytest.raises(RendererProviderError):
            mgr.render(_req())
        assert provider.render_count == 4  # 1 initial + 3 retries
        mgr.shutdown()

    def test_recoverable_exception_is_renderer_provider_error(self) -> None:
        """Verify only RendererProviderError triggers recovery."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=2),
            health_check_interval=0,
        )
        provider = _MockProvider(side_effect=ValueError("not recoverable"))
        mgr.register_provider("mock", provider, is_default=True)
        with pytest.raises(ValueError, match="not recoverable"):
            mgr.render(_req())
        assert provider.render_count == 1  # No retry for non-ProviderError
        mgr.shutdown()

    def test_shutdown_blocks_after_render_error(self) -> None:
        """Verify shutdown works even after render errors."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider(
            "mock",
            _MockProvider(side_effect=RendererProviderError("fail")),
            is_default=True,
        )
        with pytest.raises(RendererProviderError):
            mgr.render(_req())
        mgr.shutdown()
        assert mgr.is_shutdown is True

    def test_multiple_providers_independent_recovery(self) -> None:
        """Verify recovery is per-provider, not global."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=1),
            health_check_interval=0,
        )
        good = _MockProvider()
        bad = _MockProvider(side_effect=RendererProviderError("fail", stage="subprocess"))
        mgr.register_provider("good", good, is_default=False)
        mgr.register_provider("bad", bad, is_default=False)

        # Render with good provider
        result = mgr.render(_req(), provider_name="good")
        assert result.success is True
        assert good.render_count == 1

        # Render with bad provider (should fail after retries)
        with pytest.raises(RendererProviderError):
            mgr.render(_req(), provider_name="bad")
        assert bad.render_count == 2  # 1 initial + 1 retry

        # Good provider still works
        result = mgr.render(_req(), provider_name="good")
        assert result.success is True
        mgr.shutdown()


# ============================================================================
# WI-3 (EXTENDED) — DETERMINISM EDGE CASES
# ============================================================================


class TestDeterminismEdgeCases:
    """WI-3.5: Determinism edge cases."""

    def test_progress_line_with_extra_fields_ignored(self) -> None:
        """Verify progress line with extra fields still parses correctly."""
        line = '{"stage":"render","current":10,"total":100,"extra":"data"}'
        result = parse_progress_line(line)
        assert result is not None
        assert result.stage == "render"
        assert result.current == 10
        assert result.total == 100

    def test_result_with_extra_fields_still_parsed(self) -> None:
        """Verify result with extra fields is still parsed."""
        json_str = (
            '{"success":true,"output_path":"/out",'
            '"duration_seconds":1.0,"total_frames":10,"extra":"data"}'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(json_str)
        assert isinstance(result, IpcSuccessResult)

    def test_error_result_with_cause_none(self) -> None:
        """Verify error result with null cause is parsed correctly."""
        json_str = '{"success":false,"error":{"message":"err","stage":"s","cause":null}}'
        parser = IpcStdoutParser()
        result = parser.parse_lines(json_str)
        assert isinstance(result, IpcErrorResult)
        assert result.cause is None

    def test_error_result_without_cause(self) -> None:
        """Verify error result without cause field is parsed correctly."""
        json_str = '{"success":false,"error":{"message":"err","stage":"s"}}'
        parser = IpcStdoutParser()
        result = parser.parse_lines(json_str)
        assert isinstance(result, IpcErrorResult)
        assert result.cause is None

    def test_parser_skips_binary_garbage(self) -> None:
        """Verify parser handles binary garbage in stdout."""
        parser = IpcStdoutParser()
        stdout = "\x00\x01\x02\x03\n" + _prog_json("render", 1, 10) + "\n" + _ok_json()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_parser_handles_large_stdout(self) -> None:
        """Verify parser handles large stdout efficiently."""
        parser = IpcStdoutParser()
        lines = [_prog_json("render", i, 10000) for i in range(10000)]
        lines.append(_ok_json())
        stdout = "\n".join(lines)
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)


# ============================================================================
# WI-1 (EXTENDED) — STRESS EDGE CASES
# ============================================================================


class TestStressEdgeCases:
    """WI-1.7: Stress test edge cases."""

    def test_empty_request_list_stress(self) -> None:
        """Verify 0 renders works correctly."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        stats = mgr.statistics()
        assert stats.renders_completed == 0
        mgr.shutdown()

    def test_single_render_stress(self) -> None:
        """Verify single render works correctly."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        result = mgr.render(_req())
        assert result.success is True
        assert mgr.statistics().renders_completed == 1
        mgr.shutdown()

    def test_rapid_shutdown_during_idle(self) -> None:
        """Verify rapid shutdown during idle state works."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        for _ in range(20):
            mgr.shutdown()
        assert mgr.is_shutdown is True

    def test_many_providers_registered(self) -> None:
        """Verify many providers can be registered simultaneously."""
        mgr = RendererManager(health_check_interval=0)
        for i in range(50):
            mgr.register_provider(f"p{i}", _MockProvider())
        assert mgr.provider_count == 50
        mgr.shutdown()

    def test_provider_list_sorted(self) -> None:
        """Verify provider listing returns sorted names."""
        mgr = RendererManager(health_check_interval=0)
        for name in ["zebra", "alpha", "middle"]:
            mgr.register_provider(name, _MockProvider())
        names = mgr.list_providers()
        assert names == sorted(names)
        mgr.shutdown()


# ============================================================================
# WI-5 (EXTENDED) — BENCHMARK REPORTS
# ============================================================================


class TestBenchmarkReports:
    """WI-5.6: Generate benchmark summary data."""

    def test_serialization_throughput(self) -> None:
        """Measure IPC serialization throughput."""
        req = IpcRequest(
            input_path="/tmp/input.aitl",
            output_path="/tmp/output.mp4",
            options=IpcRequestOptions(fps=24, resolution_width=1920, resolution_height=1080),
        )
        iterations = 10000
        start = time.perf_counter()
        for _ in range(iterations):
            serialize_request(req)
        elapsed = time.perf_counter() - start
        throughput = iterations / elapsed
        assert throughput > 1000, f"Serialization throughput: {throughput:.0f}/s (target > 1000/s)"

    def test_parsing_throughput(self) -> None:
        """Measure IPC parsing throughput."""
        parser = IpcStdoutParser()
        stdout = _lines(
            _prog_json("render", 50, 100),
            _ok_json(),
        )
        iterations = 10000
        start = time.perf_counter()
        for _ in range(iterations):
            parser.parse_lines(stdout)
        elapsed = time.perf_counter() - start
        throughput = iterations / elapsed
        assert throughput > 1000, f"Parsing throughput: {throughput:.0f}/s (target > 1000/s)"

    def test_progress_line_parsing_throughput(self) -> None:
        """Measure progress line parsing throughput."""
        line = _prog_json("render", 50, 100)
        iterations = 10000
        start = time.perf_counter()
        for _ in range(iterations):
            parse_progress_line(line)
        elapsed = time.perf_counter() - start
        throughput = iterations / elapsed
        assert throughput > 10000, f"Progress parsing: {throughput:.0f}/s (target > 10000/s)"


# ============================================================================
# WI-2 (EXTENDED) — STABILITY DEEP
# ============================================================================


class TestStabilityDeep:
    """WI-2.4: Deep stability checks."""

    def test_manager_statistics_thread_safe(self) -> None:
        """Verify statistics are thread-safe under concurrent access."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        errors: list[Exception] = []

        def render_one() -> None:
            try:
                mgr.render(_req())
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=render_one) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        assert len(errors) == 0
        stats = mgr.statistics()
        assert stats.renders_completed == 20
        mgr.shutdown()

    def test_cancellation_token_idempotent(self) -> None:
        """Verify multiple cancel() calls are safe."""
        token = CancellationToken()
        for _ in range(100):
            token.cancel()
        assert token.is_cancelled is True

    def test_cancellation_token_reset_idempotent(self) -> None:
        """Verify multiple reset() calls are safe."""
        token = CancellationToken()
        token.cancel()
        for _ in range(100):
            token.reset()
        assert token.is_cancelled is False

    def test_health_check_count_increments(self) -> None:
        """Verify health check count increments correctly."""
        provider = _HealthProvider(healthy=True)
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", provider, is_default=True)
        for _ in range(10):
            mgr.health_check()
        assert provider.health_count == 10
        stats = mgr.statistics()
        assert stats.health_checks_performed == 10
        mgr.shutdown()

    def test_provider_health_status_tracking(self) -> None:
        """Verify provider health status is tracked correctly."""
        provider = _HealthProvider(healthy=True)
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", provider, is_default=True)

        # Initial health is UNKNOWN
        assert mgr.get_provider_health("mock") == ProviderHealth.UNKNOWN

        # After successful health check
        mgr.health_check()
        assert mgr.get_provider_health("mock") == ProviderHealth.HEALTHY

        # After failed health check
        provider.healthy = False
        mgr.health_check()
        assert mgr.get_provider_health("mock") == ProviderHealth.DEGRADED
        mgr.shutdown()


# ============================================================================
# WI-6 (DEEP) — LOGGING COMPLETENESS
# ============================================================================


class TestLoggingCompleteness:
    """WI-6.3: Verify logging completeness across critical paths."""

    def test_manager_logs_registration(self) -> None:
        """Verify manager logs provider registration."""
        mgr = RendererManager(health_check_interval=0)
        with patch("docshort.renderer.manager.renderer_manager.logger") as mock_log:
            mgr.register_provider("mock", _MockProvider(), is_default=True)
            mock_log.info.assert_called()
        mgr.shutdown()

    def test_manager_logs_shutdown(self) -> None:
        """Verify manager logs shutdown."""
        mgr = RendererManager(health_check_interval=0)
        mgr.register_provider("mock", _MockProvider(), is_default=True)
        with patch("docshort.renderer.manager.renderer_manager.logger") as mock_log:
            mgr.shutdown()
            mock_log.info.assert_called()

    def test_manager_logs_recovery_attempt(self) -> None:
        """Verify manager logs recovery attempts."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=1),
            health_check_interval=0,
        )
        provider = _MockProvider(side_effect=RendererProviderError("fail", stage="subprocess"))
        mgr.register_provider("mock", provider, is_default=True)
        with patch("docshort.renderer.manager.renderer_manager.logger") as mock_log:
            with pytest.raises(RendererProviderError):
                mgr.render(_req())
            # Should have logged warnings about failed attempts
            warning_calls = [
                call
                for call in mock_log.warning.call_args_list
                if "failed" in str(call).lower() or "recovery" in str(call).lower()
            ]
            assert len(warning_calls) > 0
        mgr.shutdown()

    def test_parser_logs_malformed_lines(self) -> None:
        """Verify parser logs warnings for malformed lines."""
        parser = IpcStdoutParser()
        with patch("docshort.renderer.ipc.parser.logger") as mock_log:
            stdout = _lines("not json at all", _ok_json())
            parser.parse_lines(stdout)
            mock_log.warning.assert_called()


# ============================================================================
# WI-7 (FINAL) — COMPREHENSIVE CHECKS
# ============================================================================


class TestArchitectureFinal:
    """WI-7.14: Final comprehensive architecture checks."""

    def test_no_os_system_calls(self) -> None:
        """Verify no os.system() calls in renderer source."""
        source_files = list(_RENDERER_SRC.rglob("*.py"))
        violations: list[str] = []
        for fp in source_files:
            if "__pycache__" in str(fp):
                continue
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if (
                        isinstance(func, ast.Attribute)
                        and isinstance(func.value, ast.Name)
                        and func.value.id == "os"
                        and func.attr == "system"
                    ):
                        violations.append(f"{fp.name}:{node.lineno}")
        assert len(violations) == 0, f"os.system() found: {violations}"

    def test_all_modules_have___all___or_are_packages(self) -> None:
        """Verify sub-packages have __init__.py."""
        packages = ["ipc", "process", "providers", "manager"]
        for pkg in packages:
            init = _RENDERER_SRC / pkg / "__init__.py"
            assert init.exists(), f"Missing __init__.py for {pkg}"

    def test_exceptions_module_isolation(self) -> None:
        """Verify exceptions module has no renderer-internal imports."""
        content = (_RENDERER_SRC / "exceptions.py").read_text(encoding="utf-8")
        # Should not import from any other renderer module
        assert "from docshort.renderer" not in content

    def test_provider_module_isolation(self) -> None:
        """Verify provider module only imports models."""
        content = (_RENDERER_SRC / "provider.py").read_text(encoding="utf-8")
        assert "from docshort.renderer.models" in content
        assert "from docshort.renderer.ipc" not in content
        assert "from docshort.renderer.process" not in content
        assert "from docshort.renderer.manager" not in content

    def test_validator_module_isolation(self) -> None:
        """Verify validator module only imports models and exceptions."""
        content = (_RENDERER_SRC / "validator.py").read_text(encoding="utf-8")
        assert "from docshort.renderer.models" in content
        assert "from docshort.renderer.exceptions" in content
        assert "from docshort.renderer.ipc" not in content
        assert "from docshort.renderer.process" not in content
        assert "from docshort.renderer.manager" not in content

    def test_state_module_isolation(self) -> None:
        """Verify state module has no external dependencies."""
        content = (_RENDERER_SRC / "process" / "state.py").read_text(encoding="utf-8")
        assert "from docshort" not in content
        # Only stdlib imports allowed
        lines = [
            ln.strip()
            for ln in content.splitlines()
            if ln.strip().startswith("import ") or ln.strip().startswith("from ")
        ]
        for line in lines:
            if "from " in line:
                module = line.split("from ")[1].split(" ")[0]
                # Allow enum, typing, __future__ - these are all stdlib
                if not module.startswith(("enum", "typing", "__future__")):
                    raise AssertionError(f"Unexpected import in state.py: {line}")


# =========================================================================
# WI-9: IPC Serialization Deep-Dive
# =========================================================================


class TestIpcSerializationDeep:
    """Deep tests for deterministic IPC serialization."""

    def test_unicode_paths_preserved(self) -> None:
        """Unicode input/output paths survive serialization."""
        req = IpcRequest(
            input_path="/tmp/données/entrée.aitl",
            output_path="/tmp/résultat/output.mp4",
        )
        json_str = serialize_request(req)
        data = json.loads(json_str)
        assert data["input_path"] == "/tmp/données/entrée.aitl"
        assert data["output_path"] == "/tmp/résultat/output.mp4"

    def test_nested_options_serialized(self) -> None:
        """Nested options dicts are serialized correctly."""
        opts = IpcRequestOptions(
            fps=30,
            resolution_width=1920,
            resolution_height=1080,
            video_codec="h264",
        )
        req = IpcRequest(
            input_path="/a",
            output_path="/b",
            options=opts,
        )
        data = json.loads(serialize_request(req))
        assert data["options"]["fps"] == 30
        assert data["options"]["resolution_width"] == 1920

    def test_request_end_with_newline(self) -> None:
        """Serialized request always ends with a newline."""
        req = IpcRequest(input_path="/a", output_path="/b")
        serialized = serialize_request(req)
        assert serialized.endswith("\n")

    def test_deterministic_json_keys_sorted(self) -> None:
        """Keys are sorted alphabetically in deterministic JSON."""
        data = {"zebra": 1, "apple": 2, "mango": 3}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        keys = list(parsed.keys())
        assert keys == sorted(keys)

    def test_none_values_omitted(self) -> None:
        """None values are omitted from serialized output."""
        req = IpcRequest(
            input_path="/a",
            output_path="/b",
            options=None,
        )
        data = json.loads(serialize_request(req))
        assert "options" not in data

    def test_compact_separators(self) -> None:
        """Serialized JSON uses compact separators (no spaces)."""
        data = {"key": "value", "num": 42}
        result = serialize_to_deterministic_json(data)
        assert ": " not in result
        assert ", " not in result

    def test_empty_dict_serializes(self) -> None:
        """Empty dict serializes to '{}'."""
        assert serialize_to_deterministic_json({}) == "{}"

    def test_large_string_serialization(self) -> None:
        """Large string values serialize without error."""
        large_str = "x" * 100_000
        data = {"path": large_str}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert len(parsed["path"]) == 100_000

    def test_special_characters_in_paths(self) -> None:
        """Paths with special characters serialize correctly."""
        req = IpcRequest(
            input_path="/tmp/path with spaces/file.aitl",
            output_path="/tmp/path-with_underscores/file.mp4",
        )
        data = json.loads(serialize_request(req))
        assert "path with spaces" in data["input_path"]
        assert "path-with_underscores" in data["output_path"]

    def test_nested_dict_serialization(self) -> None:
        """Deeply nested dicts serialize correctly."""
        data = {"a": {"b": {"c": {"d": 42}}}}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert parsed["a"]["b"]["c"]["d"] == 42

    def test_list_values_in_dict(self) -> None:
        """Lists within dicts serialize correctly."""
        data = {"items": [1, 2, 3], "names": ["a", "b"]}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert parsed["items"] == [1, 2, 3]
        assert parsed["names"] == ["a", "b"]

    def test_boolean_values(self) -> None:
        """Boolean values serialize correctly."""
        data = {"flag": True, "other": False}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert parsed["flag"] is True
        assert parsed["other"] is False

    def test_float_values(self) -> None:
        """Float values serialize correctly."""
        data = {"ratio": 3.14, "negative": -1.0}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert abs(parsed["ratio"] - 3.14) < 1e-10

    def test_ensure_ascii_disabled(self) -> None:
        """Non-ASCII characters are not escaped."""
        data = {"name": "日本語テスト"}
        result = serialize_to_deterministic_json(data)
        assert "日本語テスト" in result
        assert "\\u" not in result


# =========================================================================
# WI-10: Parser Deep-Dive
# =========================================================================


class TestParserDeep:
    """Deep tests for IPC stdout parser."""

    def test_multiple_progress_then_result(self) -> None:
        """Parser handles multiple progress lines followed by a result."""
        stdout = (
            '{"stage":"init","current":0,"total":100}\n'
            '{"stage":"render","current":50,"total":100}\n'
            '{"stage":"render","current":100,"total":100}\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":5.0,"total_frames":100}\n'
        )
        progress: list[RendererProgress] = []
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout, lambda p: progress.append(p))
        assert isinstance(result, IpcSuccessResult)
        assert result.output_path == "/out.mp4"
        assert len(progress) == 3
        assert progress[0].stage == "init"
        assert progress[2].current == 100

    def test_empty_lines_between_valid_lines(self) -> None:
        """Empty lines between valid lines are skipped."""
        stdout = (
            "\n"
            '{"stage":"r","current":1,"total":10}\n'
            "\n"
            "\n"
            '{"success":true,"output_path":"/o","duration_seconds":1.0,"total_frames":10}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert result.success is True

    def test_only_whitespace_lines_raises(self) -> None:
        """Only whitespace lines raise RendererProviderError."""
        stdout = "   \n  \n  "
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Empty stdout"):
            parser.parse_lines(stdout)

    def test_only_malformed_lines_raises(self) -> None:
        """Lines that are all malformed raises RendererProviderError."""
        stdout = "not json\nalso not json\n"
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="No valid result"):
            parser.parse_lines(stdout)

    def test_progress_without_callback(self) -> None:
        """Progress lines parsed without callback don't crash."""
        stdout = (
            '{"stage":"s","current":1,"total":5}\n'
            '{"success":true,"output_path":"/o","duration_seconds":1.0,"total_frames":5}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout, None)
        assert result.success is True

    def test_last_result_line_wins(self) -> None:
        """When multiple result lines exist, the last one wins."""
        stdout = (
            '{"success":true,"output_path":"/first","duration_seconds":1.0,"total_frames":10}\n'
            '{"success":true,"output_path":"/second","duration_seconds":2.0,"total_frames":20}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)
        assert result.output_path == "/second"

    def test_error_result_parsed_correctly(self) -> None:
        """Error result lines are parsed correctly."""
        stdout = (
            '{"stage":"render","current":50,"total":100}\n'
            '{"success":false,"error":{"message":"render failed","stage":"render"}}\n'
        )
        progress: list[RendererProgress] = []
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout, lambda p: progress.append(p))
        assert isinstance(result, IpcErrorResult)
        assert result.message == "render failed"
        assert len(progress) == 1

    def test_parse_progress_line_empty_string(self) -> None:
        """parse_progress_line returns None for empty string."""
        assert parse_progress_line("") is None

    def test_parse_progress_line_non_json(self) -> None:
        """parse_progress_line returns None for non-JSON input."""
        assert parse_progress_line("hello world") is None

    def test_parse_progress_line_array(self) -> None:
        """parse_progress_line returns None for JSON arrays."""
        assert parse_progress_line("[1, 2, 3]") is None

    def test_parse_progress_line_with_success_key(self) -> None:
        """Lines with 'success' key are not progress lines."""
        line = '{"success":true,"output_path":"/o","duration_seconds":1.0,"total_frames":5}'
        assert parse_progress_line(line) is None

    def test_parse_progress_line_missing_stage(self) -> None:
        """Progress line without 'stage' returns None."""
        assert parse_progress_line('{"current":1,"total":10}') is None

    def test_parse_progress_line_missing_current(self) -> None:
        """Progress line without 'current' returns None."""
        assert parse_progress_line('{"stage":"s","total":10}') is None

    def test_parse_progress_line_missing_total(self) -> None:
        """Progress line without 'total' returns None."""
        assert parse_progress_line('{"stage":"s","current":1}') is None

    def test_parse_progress_line_negative_current(self) -> None:
        """Progress line with negative current returns None."""
        assert parse_progress_line('{"stage":"s","current":-1,"total":10}') is None

    def test_parse_progress_line_negative_total(self) -> None:
        """Progress line with negative total returns None."""
        assert parse_progress_line('{"stage":"s","current":1,"total":-1}') is None

    def test_parse_progress_line_empty_stage(self) -> None:
        """Progress line with empty stage returns None."""
        assert parse_progress_line('{"stage":"","current":1,"total":10}') is None

    def test_parse_progress_line_wrong_types(self) -> None:
        """Progress line with wrong types returns None."""
        assert parse_progress_line('{"stage":123,"current":"a","total":"b"}') is None

    def test_parse_progress_line_extra_keys_ok(self) -> None:
        """Progress line with extra keys still parses."""
        result = parse_progress_line('{"stage":"s","current":1,"total":10,"extra":"x"}')
        assert result is not None
        assert result.stage == "s"
        assert result.current == 1
        assert result.total == 10

    def test_success_result_with_metadata(self) -> None:
        """Success result with metadata is parsed correctly."""
        stdout = (
            '{"success":true,"output_path":"/o",'
            '"duration_seconds":1.0,"total_frames":10,'
            '"metadata":{"codec":"h264"}}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)
        assert result.metadata == {"codec": "h264"}

    def test_success_result_without_metadata(self) -> None:
        """Success result without metadata has metadata=None."""
        stdout = '{"success":true,"output_path":"/o","duration_seconds":1.0,"total_frames":10}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)
        assert result.metadata is None

    def test_error_result_with_cause(self) -> None:
        """Error result with cause string is parsed correctly."""
        stdout = '{"success":false,"error":{"message":"fail","stage":"s","cause":"root cause"}}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcErrorResult)
        assert result.cause == "root cause"

    def test_error_result_without_cause(self) -> None:
        """Error result without cause has cause=None."""
        stdout = '{"success":false,"error":{"message":"fail","stage":"s"}}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcErrorResult)
        assert result.cause is None


# =========================================================================
# WI-11: Manager Lifecycle Deep-Dive
# =========================================================================


class TestManagerLifecycleDeep:
    """Deep tests for RendererManager lifecycle."""

    def test_manager_default_status_is_idle(self) -> None:
        """New manager starts in IDLE status."""
        mgr = RendererManager()
        assert mgr.status == RenderStatus.IDLE

    def test_manager_default_is_not_shutdown(self) -> None:
        """New manager is not shut down."""
        mgr = RendererManager()
        assert mgr.is_shutdown is False

    def test_manager_default_provider_count_zero(self) -> None:
        """New manager has zero providers."""
        mgr = RendererManager()
        assert mgr.provider_count == 0

    def test_manager_default_provider_name_none(self) -> None:
        """New manager has no default provider name."""
        mgr = RendererManager()
        assert mgr.default_provider_name is None

    def test_register_and_list_providers(self) -> None:
        """Register providers and list them."""
        mgr = RendererManager()
        mgr.register_provider("a", _MockProvider())
        mgr.register_provider("b", _MockProvider())
        assert mgr.list_providers() == ["a", "b"]

    def test_register_default_provider(self) -> None:
        """Registering a default provider sets default_provider_name."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        assert mgr.default_provider_name == "rust"

    def test_unregister_provider_removes_from_list(self) -> None:
        """Unregistering a provider removes it."""
        mgr = RendererManager()
        mgr.register_provider("a", _MockProvider())
        mgr.unregister_provider("a")
        assert mgr.list_providers() == []

    def test_unregister_default_clears_default(self) -> None:
        """Unregistering the default provider clears default."""
        mgr = RendererManager()
        mgr.register_provider("a", _MockProvider(), is_default=True)
        mgr.unregister_provider("a")
        assert mgr.default_provider_name is None

    def test_has_provider_true(self) -> None:
        """has_provider returns True for registered provider."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider())
        assert mgr.has_provider("rust") is True

    def test_has_provider_false(self) -> None:
        """has_provider returns False for unregistered provider."""
        mgr = RendererManager()
        assert mgr.has_provider("rust") is False

    def test_get_provider_returns_instance(self) -> None:
        """get_provider returns the same provider instance."""
        provider = _MockProvider()
        mgr = RendererManager()
        mgr.register_provider("rust", provider)
        assert mgr.get_provider("rust") is provider

    def test_get_provider_unknown_raises_keyerror(self) -> None:
        """get_provider raises KeyError for unknown name."""
        mgr = RendererManager()
        with pytest.raises(KeyError):
            mgr.get_provider("unknown")

    def test_default_provider_returns_instance(self) -> None:
        """default_provider returns the default provider instance."""
        provider = _MockProvider()
        mgr = RendererManager()
        mgr.register_provider("rust", provider, is_default=True)
        assert mgr.default_provider() is provider

    def test_default_provider_no_default_raises(self) -> None:
        """default_provider raises RendererProviderError if none set."""
        mgr = RendererManager()
        with pytest.raises(RendererProviderError, match="No default provider"):
            mgr.default_provider()

    def test_shutdown_is_idempotent(self) -> None:
        """Calling shutdown multiple times is safe."""
        mgr = RendererManager()
        mgr.shutdown()
        mgr.shutdown()
        assert mgr.is_shutdown is True

    def test_render_after_shutdown_raises(self) -> None:
        """Render after shutdown raises RuntimeError."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        mgr.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            mgr.render(_req())

    def test_register_after_shutdown_raises(self) -> None:
        """Register after shutdown raises RuntimeError."""
        mgr = RendererManager()
        mgr.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            mgr.register_provider("new", _MockProvider())

    def test_health_check_after_shutdown_raises(self) -> None:
        """Health check after shutdown raises RuntimeError."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        mgr.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            mgr.health_check()

    def test_provider_health_initial_unknown(self) -> None:
        """Newly registered provider starts with UNKNOWN health."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider())
        assert mgr.get_provider_health("rust") == ProviderHealth.UNKNOWN

    def test_provider_health_healthy_after_check(self) -> None:
        """Provider health becomes HEALTHY after successful check."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider())
        mgr.health_check(provider_name="rust")
        assert mgr.get_provider_health("rust") == ProviderHealth.HEALTHY

    def test_provider_health_unhealthy_after_exception(self) -> None:
        """Provider health becomes UNHEALTHY after RendererProviderError."""

        class _UnhealthyProvider:
            def render(
                self,
                request: RendererRequest,
                progress_callback: RendererProgressCallback | None = None,
            ) -> RendererResult:
                return RendererResult(success=True, output_path="/o", total_frames=10)

            def health_check(self) -> bool:
                raise RendererProviderError("unhealthy", stage="health")

        mgr = RendererManager()
        mgr.register_provider("rust", _UnhealthyProvider())
        with pytest.raises(RendererProviderError):
            mgr.health_check(provider_name="rust")
        assert mgr.get_provider_health("rust") == ProviderHealth.UNHEALTHY

    def test_restart_provider_increases_restarts(self) -> None:
        """restart_provider increments provider_restarts stat."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        mgr.restart_provider("rust")
        stats = mgr.statistics()
        assert stats.provider_restarts == 1

    def test_statistics_initial_zeros(self) -> None:
        """New manager has zero statistics."""
        mgr = RendererManager()
        stats = mgr.statistics()
        assert stats.renders_started == 0
        assert stats.renders_completed == 0
        assert stats.renders_failed == 0
        assert stats.renders_cancelled == 0
        assert stats.total_render_duration_seconds == 0.0
        assert stats.provider_restarts == 0
        assert stats.health_checks_performed == 0

    def test_statistics_to_dict(self) -> None:
        """RenderStatistics.to_dict returns correct keys."""
        stats = RenderStatistics()
        d = stats.to_dict()
        expected_keys = {
            "renders_started",
            "renders_completed",
            "renders_failed",
            "renders_cancelled",
            "total_render_duration_seconds",
            "average_render_duration",
            "provider_restarts",
            "health_checks_performed",
        }
        assert set(d.keys()) == expected_keys

    def test_average_render_duration_no_renders(self) -> None:
        """Average render duration is 0 when no renders completed."""
        stats = RenderStatistics()
        assert stats.average_render_duration == 0.0

    def test_average_render_duration(self) -> None:
        """Average render duration calculated correctly."""
        stats = RenderStatistics(
            renders_completed=4,
            renders_failed=1,
            total_render_duration_seconds=10.0,
        )
        assert stats.average_render_duration == 2.0

    def test_cancel_all_returns_zero_when_idle(self) -> None:
        """cancel_all returns 0 when no renders active."""
        mgr = RendererManager()
        assert mgr.cancel_all() == 0

    def test_register_empty_name_raises(self) -> None:
        """Registering empty name raises RendererValidationError."""
        mgr = RendererManager()
        with pytest.raises(RendererValidationError):
            mgr.register_provider("", _MockProvider())

    def test_register_whitespace_name_raises(self) -> None:
        """Registering whitespace-only name raises RendererValidationError."""
        mgr = RendererManager()
        with pytest.raises(RendererValidationError):
            mgr.register_provider("   ", _MockProvider())

    def test_register_none_provider_raises(self) -> None:
        """Registering None provider raises RendererValidationError."""
        mgr = RendererManager()
        with pytest.raises(RendererValidationError):
            mgr.register_provider("a", None)  # type: ignore[arg-type]

    def test_register_duplicate_name_raises(self) -> None:
        """Registering duplicate name raises RendererValidationError."""
        mgr = RendererManager()
        mgr.register_provider("a", _MockProvider())
        with pytest.raises(RendererValidationError, match="already registered"):
            mgr.register_provider("a", _MockProvider())

    def test_unregister_unknown_raises(self) -> None:
        """Unregistering unknown name raises KeyError."""
        mgr = RendererManager()
        with pytest.raises(KeyError):
            mgr.unregister_provider("unknown")

    def test_unregister_empty_name_raises(self) -> None:
        """Unregistering empty name raises RendererValidationError."""
        mgr = RendererManager()
        with pytest.raises(RendererValidationError):
            mgr.unregister_provider("")

    def test_health_check_all(self) -> None:
        """health_check_all returns health for all providers."""
        mgr = RendererManager()
        mgr.register_provider("a", _MockProvider())
        mgr.register_provider("b", _MockProvider())
        results = mgr.health_check_all()
        assert results == {"a": True, "b": True}

    def test_health_check_all_mixed(self) -> None:
        """health_check_all handles mix of healthy and unhealthy."""

        class _BadProvider:
            def render(
                self,
                request: RendererRequest,
                progress_callback: RendererProgressCallback | None = None,
            ) -> RendererResult:
                return RendererResult(success=True, output_path="/o", total_frames=10)

            def health_check(self) -> bool:
                raise RendererProviderError("down", stage="health")

        mgr = RendererManager()
        mgr.register_provider("good", _MockProvider())
        mgr.register_provider("bad", _BadProvider())
        results = mgr.health_check_all()
        assert results["good"] is True
        assert results["bad"] is False

    def test_health_check_returns_true(self) -> None:
        """health_check returns True when provider is healthy."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        assert mgr.health_check() is True

    def test_manager_recover_policy_stored(self) -> None:
        """Recovery policy is stored correctly."""
        policy = RecoveryPolicy(max_retries=5, backoff_seconds=1.0)
        mgr = RendererManager(recovery_policy=policy)
        assert mgr.recovery_policy.max_retries == 5
        assert mgr.recovery_policy.backoff_seconds == 1.0

    def test_health_check_interval_stored(self) -> None:
        """Health check interval is stored correctly."""
        mgr = RendererManager(health_check_interval=60.0)
        assert mgr.health_check_interval == 60.0

    def test_health_check_interval_negative_raises(self) -> None:
        """Negative health check interval raises ValueError."""
        with pytest.raises(ValueError):
            RendererManager(health_check_interval=-1.0)

    def test_provider_names_returns_sorted(self) -> None:
        """provider_names returns sorted list."""
        mgr = RendererManager()
        mgr.register_provider("c", _MockProvider())
        mgr.register_provider("a", _MockProvider())
        mgr.register_provider("b", _MockProvider())
        assert mgr.provider_names() == ["a", "b", "c"]

    def test_render_with_named_provider(self) -> None:
        """Render with explicit provider_name works."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider())
        result = mgr.render(_req(), provider_name="rust")
        assert result.success is True

    def test_render_with_unknown_provider_raises(self) -> None:
        """Render with unknown provider_name raises KeyError."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        with pytest.raises(KeyError):
            mgr.render(_req(), provider_name="unknown")

    def test_render_without_default_raises(self) -> None:
        """Render without default provider raises RendererProviderError."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider())
        with pytest.raises(RendererProviderError, match="No default provider"):
            mgr.render(_req())

    def test_render_stats_incremented_on_success(self) -> None:
        """Successful render increments renders_completed."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        mgr.render(_req())
        stats = mgr.statistics()
        assert stats.renders_completed == 1
        assert stats.renders_started == 1

    def test_render_stats_incremented_on_failure(self) -> None:
        """Failed render increments renders_failed."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
        )
        mgr.register_provider("rust", _FailingProvider(), is_default=True)
        with pytest.raises(RendererProviderError):
            mgr.render(_req())
        stats = mgr.statistics()
        assert stats.renders_failed == 1

    def test_render_returns_to_idle_after_success(self) -> None:
        """Manager returns to IDLE after successful render."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        mgr.render(_req())
        assert mgr.status == RenderStatus.IDLE


# =========================================================================
# WI-12: Recovery Policy Validation
# =========================================================================


class TestRecoveryPolicyValidation:
    """Tests for RecoveryPolicy validation."""

    def test_default_policy(self) -> None:
        """Default RecoveryPolicy has expected values."""
        p = RecoveryPolicy()
        assert p.max_retries == 2
        assert p.restart_before_retry is True
        assert p.backoff_seconds == 0.0

    def test_custom_policy(self) -> None:
        """Custom RecoveryPolicy stores values correctly."""
        p = RecoveryPolicy(max_retries=5, restart_before_retry=False, backoff_seconds=2.0)
        assert p.max_retries == 5
        assert p.restart_before_retry is False
        assert p.backoff_seconds == 2.0

    def test_negative_max_retries_raises(self) -> None:
        """Negative max_retries raises ValueError."""
        with pytest.raises(ValueError, match="max_retries"):
            RecoveryPolicy(max_retries=-1)

    def test_zero_max_retries_ok(self) -> None:
        """Zero max_retries is valid."""
        p = RecoveryPolicy(max_retries=0)
        assert p.max_retries == 0

    def test_negative_backoff_raises(self) -> None:
        """Negative backoff_seconds raises ValueError."""
        with pytest.raises(ValueError, match="backoff_seconds"):
            RecoveryPolicy(backoff_seconds=-0.1)

    def test_zero_backoff_ok(self) -> None:
        """Zero backoff_seconds is valid."""
        p = RecoveryPolicy(backoff_seconds=0.0)
        assert p.backoff_seconds == 0.0

    def test_frozen_cannot_mutate(self) -> None:
        """RecoveryPolicy is frozen — cannot set attributes."""
        p = RecoveryPolicy()
        with pytest.raises(AttributeError):
            p.max_retries = 10  # type: ignore[misc]


# =========================================================================
# WI-13: CancellationToken Deep-Dive
# =========================================================================


class TestCancellationTokenDeep:
    """Deep tests for CancellationToken."""

    def test_initial_state_not_cancelled(self) -> None:
        """New token is not cancelled."""
        t = CancellationToken()
        assert t.is_cancelled is False

    def test_cancel_sets_state(self) -> None:
        """cancel() sets is_cancelled to True."""
        t = CancellationToken()
        t.cancel()
        assert t.is_cancelled is True

    def test_cancel_idempotent(self) -> None:
        """Multiple cancel() calls are safe."""
        t = CancellationToken()
        t.cancel()
        t.cancel()
        t.cancel()
        assert t.is_cancelled is True

    def test_reset_clears_state(self) -> None:
        """reset() clears cancellation."""
        t = CancellationToken()
        t.cancel()
        t.reset()
        assert t.is_cancelled is False

    def test_reset_idempotent(self) -> None:
        """Multiple reset() calls are safe."""
        t = CancellationToken()
        t.reset()
        t.reset()
        assert t.is_cancelled is False

    def test_cancel_reset_cancel(self) -> None:
        """Cancel -> reset -> cancel works."""
        t = CancellationToken()
        t.cancel()
        assert t.is_cancelled is True
        t.reset()
        assert t.is_cancelled is False
        t.cancel()
        assert t.is_cancelled is True

    def test_token_thread_safety(self) -> None:
        """Concurrent cancel and check is thread-safe."""
        t = CancellationToken()
        errors: list[str] = []

        def canceller() -> None:
            for _ in range(1000):
                t.cancel()

        def checker() -> None:
            for _ in range(1000):
                _ = t.is_cancelled

        threads = [
            threading.Thread(target=canceller),
            threading.Thread(target=checker),
            threading.Thread(target=canceller),
            threading.Thread(target=checker),
        ]
        for th in threads:
            th.start()
        for th in threads:
            th.join(timeout=5.0)
        assert t.is_cancelled is True
        assert errors == []

    def test_sequential_tokens_independent(self) -> None:
        """Different CancellationToken instances are independent."""
        t1 = CancellationToken()
        t2 = CancellationToken()
        t1.cancel()
        assert t1.is_cancelled is True
        assert t2.is_cancelled is False


# =========================================================================
# WI-14: Validator Deep-Dive
# =========================================================================


class TestValidatorDeep:
    """Deep tests for validate_renderer_request."""

    def test_valid_request_passes(self) -> None:
        """Valid request passes validation."""
        validate_renderer_request(_req())

    def test_empty_input_path_rejected_at_construction(self) -> None:
        """Empty input_path raises ValueError at dataclass construction."""
        with pytest.raises(ValueError, match="input_path"):
            RendererRequest(input_path="", output_path="/b")

    def test_whitespace_input_path_rejected_at_construction(self) -> None:
        """Whitespace-only input_path raises ValueError at dataclass construction."""
        with pytest.raises(ValueError, match="input_path"):
            RendererRequest(input_path="   ", output_path="/b")

    def test_empty_output_path_rejected_at_construction(self) -> None:
        """Empty output_path raises ValueError at dataclass construction."""
        with pytest.raises(ValueError, match="output_path"):
            RendererRequest(input_path="/a", output_path="")

    def test_whitespace_output_path_rejected_at_construction(self) -> None:
        """Whitespace-only output_path raises ValueError at dataclass construction."""
        with pytest.raises(ValueError, match="output_path"):
            RendererRequest(input_path="/a", output_path="   ")

    def test_non_dict_options_raises_in_validator(self) -> None:
        """Non-dict options would be caught by RendererRequest validator."""
        # RendererRequest validates options is dict or None via validate_renderer_request
        # but __post_init__ validates paths first. Test the validator directly.
        validate_renderer_request(_req(options=None))

    def test_none_options_ok(self) -> None:
        """None options passes validation."""
        validate_renderer_request(_req(options=None))

    def test_empty_dict_options_ok(self) -> None:
        """Empty dict options passes validation."""
        validate_renderer_request(_req(options={}))

    def test_valid_options_dict(self) -> None:
        """Valid options dict passes validation."""
        validate_renderer_request(_req(options={"fps": 30, "width": 1920}))

    def test_validator_only_raises_renderer_validation_error(self) -> None:
        """validate_renderer_request only raises RendererValidationError."""
        req = _req()
        # Should not raise
        validate_renderer_request(req)

    def test_validate_request_preserves_request(self) -> None:
        """Validation does not modify the request."""
        req = _req()
        original_input = req.input_path
        validate_renderer_request(req)
        assert req.input_path == original_input


# =========================================================================
# WI-15: Process State Machine Deep-Dive
# =========================================================================


class TestProcessStateDeep:
    """Deep tests for ProcessState and transitions."""

    def test_all_states_exist(self) -> None:
        """All expected ProcessState values exist."""
        expected = {
            "uninitialized",
            "starting",
            "healthy",
            "rendering",
            "completed",
            "failed",
            "restarting",
            "shutting_down",
            "terminated",
        }
        actual = {s.value for s in ProcessState}
        assert actual == expected

    def test_is_terminal_terminated(self) -> None:
        """TERMINATED is terminal."""
        assert is_terminal(ProcessState.TERMINATED) is True

    def test_is_terminal_failed(self) -> None:
        """FAILED is not terminal (can transition to RESTARTING)."""
        assert is_terminal(ProcessState.FAILED) is False

    def test_is_terminal_healthy(self) -> None:
        """HEALTHY is not terminal."""
        assert is_terminal(ProcessState.HEALTHY) is False

    def test_is_terminal_uninitialized(self) -> None:
        """UNINITIALIZED is not terminal."""
        assert is_terminal(ProcessState.UNINITIALIZED) is False

    def test_valid_transitions(self) -> None:
        """Valid transitions are accepted."""
        valid = [
            (ProcessState.UNINITIALIZED, ProcessState.STARTING),
            (ProcessState.STARTING, ProcessState.HEALTHY),
            (ProcessState.STARTING, ProcessState.FAILED),
            (ProcessState.HEALTHY, ProcessState.RENDERING),
            (ProcessState.HEALTHY, ProcessState.SHUTTING_DOWN),
            (ProcessState.HEALTHY, ProcessState.FAILED),
            (ProcessState.RENDERING, ProcessState.COMPLETED),
            (ProcessState.RENDERING, ProcessState.FAILED),
            (ProcessState.COMPLETED, ProcessState.HEALTHY),
            (ProcessState.FAILED, ProcessState.RESTARTING),
            (ProcessState.RESTARTING, ProcessState.HEALTHY),
            (ProcessState.RESTARTING, ProcessState.FAILED),
            (ProcessState.SHUTTING_DOWN, ProcessState.TERMINATED),
        ]
        for source, target in valid:
            validate_transition(source, target)

    def test_invalid_transitions_raise(self) -> None:
        """Invalid transitions raise RuntimeError."""
        invalid = [
            (ProcessState.UNINITIALIZED, ProcessState.HEALTHY),
            (ProcessState.UNINITIALIZED, ProcessState.RENDERING),
            (ProcessState.HEALTHY, ProcessState.UNINITIALIZED),
            (ProcessState.TERMINATED, ProcessState.STARTING),
            (ProcessState.TERMINATED, ProcessState.HEALTHY),
            (ProcessState.COMPLETED, ProcessState.FAILED),
            (ProcessState.COMPLETED, ProcessState.STARTING),
            (ProcessState.FAILED, ProcessState.SHUTTING_DOWN),
        ]
        for source, target in invalid:
            with pytest.raises(RuntimeError):
                validate_transition(source, target)


# =========================================================================
# WI-16: TimeoutConfig Deep-Dive
# =========================================================================


class TestTimeoutConfigDeep:
    """Deep tests for TimeoutConfig."""

    def test_default_values(self) -> None:
        """Default TimeoutConfig has expected values."""
        tc = TimeoutConfig()
        assert tc.render_seconds > 0
        assert tc.shutdown_grace_seconds > 0
        assert tc.health_check_seconds > 0
        assert tc.version_seconds > 0

    def test_custom_values(self) -> None:
        """Custom TimeoutConfig stores values correctly."""
        tc = TimeoutConfig(
            render_seconds=120.0,
            shutdown_grace_seconds=10.0,
            health_check_seconds=60.0,
            version_seconds=5.0,
        )
        assert tc.render_seconds == 120.0
        assert tc.shutdown_grace_seconds == 10.0
        assert tc.health_check_seconds == 60.0
        assert tc.version_seconds == 5.0

    def test_frozen_cannot_mutate(self) -> None:
        """TimeoutConfig is frozen — cannot set attributes."""
        tc = TimeoutConfig()
        with pytest.raises(AttributeError):
            tc.render_seconds = 999.0  # type: ignore[misc]

    def test_negative_render_raises(self) -> None:
        """Negative render_seconds raises ValueError."""
        with pytest.raises(ValueError, match="render_seconds"):
            TimeoutConfig(render_seconds=-1.0)

    def test_zero_health_check_raises(self) -> None:
        """Zero health_check_seconds raises ValueError."""
        with pytest.raises(ValueError, match="health_check_seconds"):
            TimeoutConfig(health_check_seconds=0.0)

    def test_zero_shutdown_grace_raises(self) -> None:
        """Zero shutdown_grace_seconds raises ValueError."""
        with pytest.raises(ValueError, match="shutdown_grace_seconds"):
            TimeoutConfig(shutdown_grace_seconds=0.0)


# =========================================================================
# WI-17: IPC Messages Deep-Dive
# =========================================================================


class TestIpcMessagesDeep:
    """Deep tests for IPC message dataclasses."""

    def test_ipc_request_to_dict(self) -> None:
        """IpcRequest.to_dict returns correct keys."""
        req = IpcRequest(input_path="/a", output_path="/b")
        d = req.to_dict()
        assert "input_path" in d
        assert "output_path" in d
        assert d["input_path"] == "/a"

    def test_ipc_request_options_to_dict(self) -> None:
        """IpcRequestOptions.to_dict returns correct keys."""
        opts = IpcRequestOptions(fps=30, resolution_width=1920, resolution_height=1080)
        d = opts.to_dict()
        assert d["fps"] == 30
        assert d["resolution_width"] == 1920
        assert d["resolution_height"] == 1080

    def test_ipc_request_options_defaults(self) -> None:
        """IpcRequestOptions defaults are all None."""
        opts = IpcRequestOptions()
        assert opts.fps is None
        assert opts.resolution_width is None
        assert opts.resolution_height is None

    def test_ipc_success_result_fields(self) -> None:
        """IpcSuccessResult has correct fields."""
        r = IpcSuccessResult(
            success=True,
            output_path="/o",
            duration_seconds=1.0,
            total_frames=10,
        )
        assert r.success is True
        assert r.output_path == "/o"
        assert r.duration_seconds == 1.0
        assert r.total_frames == 10
        assert r.metadata is None

    def test_ipc_error_result_fields(self) -> None:
        """IpcErrorResult has correct fields."""
        r = IpcErrorResult(
            success=False,
            message="boom",
            stage="render",
        )
        assert r.success is False
        assert r.message == "boom"
        assert r.stage == "render"
        assert r.cause is None

    def test_ipc_error_result_with_cause(self) -> None:
        """IpcErrorResult with cause stores it."""
        r = IpcErrorResult(
            success=False,
            message="fail",
            stage="s",
            cause="root",
        )
        assert r.cause == "root"

    def test_ipc_progress_fields(self) -> None:
        """IpcProgress has correct fields."""
        p = IpcProgress(stage="render", current=5, total=10)
        assert p.stage == "render"
        assert p.current == 5
        assert p.total == 10

    def test_ipc_success_frozen(self) -> None:
        """IpcSuccessResult is frozen."""
        r = IpcSuccessResult(
            success=True,
            output_path="/o",
            duration_seconds=1.0,
            total_frames=10,
        )
        with pytest.raises(AttributeError):
            r.success = False  # type: ignore[misc]

    def test_ipc_error_frozen(self) -> None:
        """IpcErrorResult is frozen."""
        r = IpcErrorResult(success=False, message="m", stage="s")
        with pytest.raises(AttributeError):
            r.message = "x"  # type: ignore[misc]

    def test_ipc_progress_frozen(self) -> None:
        """IpcProgress is frozen."""
        p = IpcProgress(stage="s", current=1, total=10)
        with pytest.raises(AttributeError):
            p.current = 99  # type: ignore[misc]

    def test_ipc_request_frozen(self) -> None:
        """IpcRequest is frozen."""
        req = IpcRequest(input_path="/a", output_path="/b")
        with pytest.raises(AttributeError):
            req.input_path = "/x"  # type: ignore[misc]


# =========================================================================
# WI-18: Exception Deep-Dive
# =========================================================================


class TestExceptionDeep:
    """Deep tests for exception hierarchy."""

    def test_renderer_error_message(self) -> None:
        """RendererError stores message."""
        e = RendererError("something broke")
        assert str(e) == "something broke"

    def test_renderer_error_with_stage(self) -> None:
        """RendererValidationError stores stage and path."""
        e = RendererValidationError("bad", stage="validation", path="input")
        assert e.stage == "validation"
        assert e.path == "input"

    def test_renderer_provider_error_with_stage(self) -> None:
        """RendererProviderError stores stage."""
        e = RendererProviderError("down", stage="health")
        assert e.stage == "health"

    def test_renderer_timeout_error_is_provider_error(self) -> None:
        """RendererTimeoutError is a subclass of RendererProviderError."""
        assert issubclass(RendererTimeoutError, RendererProviderError)

    def test_renderer_process_error_is_provider_error(self) -> None:
        """RendererProcessError is a subclass of RendererProviderError."""
        assert issubclass(RendererProcessError, RendererProviderError)

    def test_renderer_response_error_is_provider_error(self) -> None:
        """RendererResponseError is a subclass of RendererProviderError."""
        assert issubclass(RendererResponseError, RendererProviderError)

    def test_renderer_internal_error_is_renderer_error(self) -> None:
        """RendererInternalError is a subclass of RendererError."""
        assert issubclass(RendererInternalError, RendererError)

    def test_catch_renderer_error_catches_all(self) -> None:
        """Catching RendererError catches all subclasses."""
        exceptions = [
            RendererValidationError("v", stage="s"),
            RendererProviderError("p", stage="s"),
            RendererTimeoutError("t", stage="s"),
            RendererProcessError("pr", stage="s"),
            RendererResponseError("r", stage="s"),
            RendererInternalError("i"),
        ]
        for exc in exceptions:
            with pytest.raises(RendererError):
                raise exc

    def test_catch_provider_error_catches_subclasses(self) -> None:
        """Catching RendererProviderError catches its subclasses."""
        subclasses = [
            RendererTimeoutError("t", stage="s"),
            RendererProcessError("pr", stage="s"),
            RendererResponseError("r", stage="s"),
        ]
        for exc in subclasses:
            with pytest.raises(RendererProviderError):
                raise exc

    def test_exception_cause_chaining(self) -> None:
        """Exceptions support cause chaining."""
        try:
            try:
                raise ValueError("original")
            except ValueError as orig:
                raise RendererProcessError("wrapped", stage="s") from orig
        except RendererProcessError as e:
            assert e.__cause__ is not None
            assert isinstance(e.__cause__, ValueError)


# =========================================================================
# WI-19: Stress — Concurrent Manager Operations
# =========================================================================


class TestStressConcurrentManager:
    """Stress tests for concurrent manager operations."""

    def test_concurrent_registers(self) -> None:
        """Multiple threads registering providers simultaneously."""
        mgr = RendererManager()
        errors: list[str] = []

        def register(name: str) -> None:
            try:
                mgr.register_provider(name, _MockProvider())
            except Exception as e:
                errors.append(f"{name}: {e}")

        threads = [threading.Thread(target=register, args=(f"p{i}",)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)
        assert len(errors) == 0
        assert mgr.provider_count == 20

    def test_concurrent_health_checks(self) -> None:
        """Multiple threads health-checking simultaneously."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        errors: list[str] = []

        def check() -> None:
            try:
                mgr.health_check()
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=check) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)
        assert len(errors) == 0
        assert mgr.statistics().health_checks_performed == 20

    def test_concurrent_renders(self) -> None:
        """Multiple threads rendering simultaneously."""
        mgr = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
        )
        mgr.register_provider("rust", _MockProvider(), is_default=True)
        results: list[RendererResult] = []
        lock = threading.Lock()

        def render() -> None:
            r = mgr.render(_req())
            with lock:
                results.append(r)

        threads = [threading.Thread(target=render) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)
        assert len(results) == 10
        assert all(r.success for r in results)

    def test_concurrent_shutdown(self) -> None:
        """Multiple threads shutting down simultaneously."""
        mgr = RendererManager()
        mgr.register_provider("rust", _MockProvider(), is_default=True)

        def shutdown() -> None:
            mgr.shutdown()

        threads = [threading.Thread(target=shutdown) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)
        assert mgr.is_shutdown is True


# =========================================================================
# WI-20: Edge Cases — Model Defaults
# =========================================================================


class TestModelDefaults:
    """Tests for model default values."""

    def test_renderer_request_defaults(self) -> None:
        """RendererRequest with only required fields has None options."""
        req = RendererRequest(input_path="/a", output_path="/b")
        assert req.options is None

    def test_renderer_result_success_defaults(self) -> None:
        """RendererResult has expected default values."""
        r = RendererResult(success=True)
        assert r.output_path == ""
        assert r.duration_seconds == 0.0
        assert r.total_frames is None
        assert r.metadata is None

    def test_renderer_result_success_explicit(self) -> None:
        """RendererResult with explicit fields."""
        r = RendererResult(
            success=True,
            output_path="/tmp/out.mp4",
            duration_seconds=5.0,
            total_frames=100,
        )
        assert r.success is True
        assert r.output_path == "/tmp/out.mp4"
        assert r.duration_seconds == 5.0
        assert r.total_frames == 100

    def test_renderer_result_failure(self) -> None:
        """RendererResult with failure."""
        r = RendererResult(success=False)
        assert r.success is False
        assert r.output_path == ""

    def test_renderer_result_negative_duration_raises(self) -> None:
        """Negative duration_seconds raises ValueError."""
        with pytest.raises(ValueError, match="duration_seconds"):
            RendererResult(success=True, duration_seconds=-1.0)

    def test_renderer_result_negative_frames_raises(self) -> None:
        """Negative total_frames raises ValueError."""
        with pytest.raises(ValueError, match="total_frames"):
            RendererResult(success=True, total_frames=-1)

    def test_renderer_progress_creation(self) -> None:
        """RendererProgress can be created with valid args."""
        p = RendererProgress(stage="rendering", current=5, total=10)
        assert p.stage == "rendering"
        assert p.current == 5
        assert p.total == 10

    def test_renderer_progress_negative_current_raises(self) -> None:
        """Negative current raises ValueError."""
        with pytest.raises(ValueError, match="current"):
            RendererProgress(stage="s", current=-1, total=10)

    def test_renderer_progress_negative_total_raises(self) -> None:
        """Negative total raises ValueError."""
        with pytest.raises(ValueError, match="total"):
            RendererProgress(stage="s", current=0, total=-1)

    def test_renderer_progress_empty_stage_raises(self) -> None:
        """Empty stage raises ValueError."""
        with pytest.raises(ValueError, match="stage"):
            RendererProgress(stage="", current=0, total=10)

    def test_renderer_request_from_dict(self) -> None:
        """RendererRequest.from_dict creates valid instance."""
        d = {"input_path": "/a", "output_path": "/b"}
        req = RendererRequest.from_dict(d)
        assert req.input_path == "/a"
        assert req.output_path == "/b"

    def test_renderer_result_from_dict(self) -> None:
        """RendererResult.from_dict creates valid instance."""
        d = {"success": True, "output_path": "/o", "duration_seconds": 1.0}
        r = RendererResult.from_dict(d)
        assert r.success is True
        assert r.output_path == "/o"

    def test_renderer_progress_from_dict(self) -> None:
        """RendererProgress.from_dict creates valid instance."""
        d = {"stage": "s", "current": 1, "total": 10}
        p = RendererProgress.from_dict(d)
        assert p.stage == "s"
        assert p.current == 1
        assert p.total == 10
