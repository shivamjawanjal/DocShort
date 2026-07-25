"""End-to-end integration tests for the Renderer module.

Milestone 3.4 — connects all Python components into one complete
rendering pipeline:

    RendererManager
      -> RustRendererProvider
        -> IpcClient
          -> RendererProcess
            -> Rust CLI  (mocked at subprocess boundary)

Only ``subprocess.Popen``, ``subprocess.run``, and ``Path`` are
mocked.  Everything above the subprocess boundary is real.

Sections
--------
1. Helpers and fixtures
2. WI-1: Full render pipeline integration
3. WI-2: End-to-end validate flow
4. WI-3: End-to-end inspect flow
5. WI-4: Progress propagation
6. WI-5: Cancellation propagation
7. WI-6: Timeout handling
8. WI-7: Restart and recovery
9. WI-8: Cross-layer integration
10. Architecture compliance
"""

from __future__ import annotations

import ast
import json
import subprocess as _subprocess
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.renderer.exceptions import (
    RendererProviderError,
    RendererTimeoutError,
)
from docshort.renderer.manager import (
    ProviderHealth,
    RecoveryPolicy,
    RendererManager,
    RenderStatus,
)
from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)
from docshort.renderer.process.renderer_process import CancellationToken
from docshort.renderer.providers.base import RustProviderConfig
from docshort.renderer.providers.rust_provider import RustRendererProvider

# ===================================================================
# Constants
# ===================================================================

_FAKE_EXE = "/usr/bin/docshort-renderer"

_MOD_POPEN = "docshort.renderer.process.renderer_process.subprocess.Popen"
_MOD_SRUN = "docshort.renderer.providers.rust_provider.subprocess.run"
_MOD_PATH = "docshort.renderer.providers.rust_provider.Path"
_MANAGER_SRC = str(
    Path(__file__).resolve().parent.parent
    / "docshort"
    / "renderer"
    / "manager"
    / "renderer_manager.py"
)


# ===================================================================
# Section 1 — Helpers
# ===================================================================


def _req(
    input_path: str = "/project/input.aitl",
    output_path: str = "/project/output.mp4",
    options: dict[str, Any] | None = None,
) -> RendererRequest:
    """Create a ``RendererRequest`` with sensible defaults."""
    return RendererRequest(
        input_path=input_path,
        output_path=output_path,
        options=options,
    )


def _ok_json(
    output_path: str = "/project/output.mp4",
    duration: float = 2.5,
    frames: int = 60,
    metadata: dict[str, Any] | None = None,
) -> str:
    """Build a CLI success JSON response string."""
    data: dict[str, Any] = {
        "success": True,
        "output_path": output_path,
        "duration_seconds": duration,
        "total_frames": frames,
    }
    if metadata is not None:
        data["metadata"] = metadata
    return json.dumps(data, sort_keys=True)


def _err_json(
    message: str = "render failed",
    stage: str = "render",
) -> str:
    """Build a CLI error JSON response string."""
    error: dict[str, Any] = {"message": message, "stage": stage}
    return json.dumps(
        {"success": False, "error": error},
        sort_keys=True,
    )


def _prog_json(stage: str, current: int, total: int) -> str:
    """Build a CLI progress JSON line."""
    return json.dumps(
        {"stage": stage, "current": current, "total": total},
    )


def _lines(*parts: str) -> str:
    """Join multiple stdout lines with newlines."""
    return "\n".join(parts)


def _mock_popen(
    stdout: str = "",
    rc: int = 0,
    pid: int = 12345,
) -> MagicMock:
    """Create a mock ``subprocess.Popen`` instance."""
    proc = MagicMock()
    proc.pid = pid
    proc.returncode = rc
    proc.stdin = MagicMock()
    proc.stdout = MagicMock()
    proc.stderr = MagicMock()
    proc.communicate.return_value = (stdout, "")
    return proc


def _mock_popen_raising(
    exc: Exception,
    pid: int = 12345,
) -> MagicMock:
    """Create a mock Popen whose ``communicate()`` raises *exc*.

    This is used to test recovery paths.  The exception flows through
    ``RendererProcess.communicate()`` → ``IpcClient.send_request()``
    → ``RustRendererProvider.render()`` → ``RendererManager`` recovery
    loop.

    """
    proc = MagicMock()
    proc.pid = pid
    proc.returncode = 1
    proc.stdin = MagicMock()
    proc.communicate.side_effect = exc
    return proc


def _mock_run(
    stdout: str = "",
    stderr: str = "",
    rc: int = 0,
) -> MagicMock:
    """Create a mock ``subprocess.run`` result."""
    result = MagicMock()
    result.stdout = stdout
    result.stderr = stderr
    result.returncode = rc
    return result


def _mock_path() -> MagicMock:
    """Create a mock ``Path`` class that says exe exists."""
    cls = MagicMock(spec=Path)
    inst = MagicMock()
    inst.exists.return_value = True
    inst.is_file.return_value = True
    inst.resolve.return_value = Path(_FAKE_EXE)
    cls.return_value = inst
    return cls


def _provider(
    config: RustProviderConfig | None = None,
) -> RustRendererProvider:
    """Create a ``RustRendererProvider`` with a fake exe."""
    if config is None:
        config = RustProviderConfig(executable_path=_FAKE_EXE)
    return RustRendererProvider(config=config)


def _manager_and_provider(
    recovery: RecoveryPolicy | None = None,
    interval: float = 0.0,
) -> tuple[RendererManager, RustRendererProvider]:
    """Create a manager with one registered Rust provider."""
    mgr = RendererManager(
        recovery_policy=recovery,
        health_check_interval=interval,
    )
    prv = _provider()
    mgr.register_provider("rust", prv, is_default=True)
    return mgr, prv


@contextmanager
def _sub(
    popen: MagicMock | None = None,
    run: MagicMock | None = None,
) -> Generator[tuple[MagicMock, MagicMock, MagicMock], None, None]:
    """Context manager that patches subprocess at the boundary.

    Yields:
        A tuple of (popened class mock, subprocess.run mock,
        Path mock) for call-argument inspection.

    """
    p = popen or _mock_popen(_ok_json())
    r = run or _mock_run()
    with (
        patch(_MOD_POPEN, return_value=p) as popen_cls,
        patch(_MOD_SRUN, return_value=r) as srun_cls,
        patch(_MOD_PATH, _mock_path()) as path_cls,
    ):
        yield popen_cls, srun_cls, path_cls


# ===================================================================
# Section 2 — WI-1: Full render pipeline integration
# ===================================================================


class TestRenderPipeline:
    """WI-1: Manager -> Provider -> IPC -> Process -> CLI."""

    def test_success_returns_renderer_result(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert isinstance(result, RendererResult)
            assert result.success is True

    def test_success_output_path_matches(self) -> None:
        out = "/output/movie.mp4"
        with _sub(popen=_mock_popen(_ok_json(output_path=out))):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req(output_path=out))
            assert result.output_path == out

    def test_success_duration_matches(self) -> None:
        with _sub(popen=_mock_popen(_ok_json(duration=10.0))):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.duration_seconds == 10.0

    def test_success_total_frames_matches(self) -> None:
        with _sub(popen=_mock_popen(_ok_json(frames=240))):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.total_frames == 240

    def test_success_with_metadata(self) -> None:
        meta = {"codec": "h264", "bitrate": 5000}
        with _sub(popen=_mock_popen(_ok_json(metadata=meta))):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.metadata is not None
            assert result.metadata["codec"] == "h264"

    def test_failure_returns_failed_result(self) -> None:
        with _sub(popen=_mock_popen(_err_json())):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.success is False

    def test_failure_error_metadata(self) -> None:
        with _sub(
            popen=_mock_popen(
                _err_json(
                    message="timeout during encode",
                    stage="encode",
                )
            )
        ):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.metadata is not None
            assert result.metadata["error_message"] == ("timeout during encode")
            assert result.metadata["error_stage"] == "encode"

    def test_without_default_provider_raises(self) -> None:
        mgr = RendererManager()
        with pytest.raises(
            RendererProviderError,
            match="No default provider",
        ):
            mgr.render(_req())

    def test_with_named_provider(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req(), provider_name="rust")
            assert result.success is True

    def test_blocks_after_shutdown(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            mgr.shutdown()
            with pytest.raises(RuntimeError, match="shut down"):
                mgr.render(_req())

    def test_updates_statistics(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            mgr.render(_req())
            stats = mgr.statistics()
            assert stats.renders_started == 1
            assert stats.renders_completed == 1

    def test_multiple_sequential(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            for i in range(5):
                r = mgr.render(_req(output_path=f"/out_{i}.mp4"))
                assert r.success is True
            assert mgr.statistics().renders_completed == 5

    def test_command_contains_render_flag(self) -> None:
        with _sub() as (popen_cls, _, _):
            mgr, _ = _manager_and_provider()
            mgr.render(_req())
            cmd = popen_cls.call_args[0][0]
            assert len(cmd) == 2
            assert cmd[-1] == "--render"
            assert cmd[0].endswith("docshort-renderer")

    def test_sends_json_via_stdin(self) -> None:
        popen = _mock_popen(_ok_json())
        with _sub(popen=popen):
            mgr, _ = _manager_and_provider()
            mgr.render(
                _req(input_path="/in.aitl", output_path="/out.mp4"),
            )
            data = popen.stdin.write.call_args[0][0]
            parsed = json.loads(data)
            assert parsed["input_path"] == "/in.aitl"
            assert parsed["output_path"] == "/out.mp4"

    def test_options_propagate_to_ipc(self) -> None:
        popen = _mock_popen(_ok_json())
        opts = {"fps": 24, "resolution_width": 1920}
        with _sub(popen=popen):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(options=opts))
            data = popen.stdin.write.call_args[0][0]
            parsed = json.loads(data)
            assert parsed["options"]["fps"] == 24

    def test_success_zero_frames(self) -> None:
        with _sub(popen=_mock_popen(_ok_json(frames=0))):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.success is True
            assert result.total_frames == 0


# ===================================================================
# Section 3 — WI-2: End-to-end validate flow
# ===================================================================


class TestValidatePipeline:
    """WI-2: Manager -> Provider -> CLI validate."""

    def test_success_returns_true(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            assert mgr.validate(_req()) is True

    def test_failure_returns_false(self) -> None:
        with _sub(
            popen=_mock_popen(
                _err_json(
                    message="invalid aitl",
                    stage="validation",
                )
            )
        ):
            mgr, _ = _manager_and_provider()
            assert mgr.validate(_req()) is False

    def test_without_default_provider_raises(self) -> None:
        mgr = RendererManager()
        with pytest.raises(
            RendererProviderError,
            match="No default provider",
        ):
            mgr.validate(_req())

    def test_blocks_after_shutdown(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            mgr.shutdown()
            with pytest.raises(RuntimeError, match="shut down"):
                mgr.validate(_req())

    def test_with_named_provider(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            assert (
                mgr.validate(
                    _req(),
                    provider_name="rust",
                )
                is True
            )

    def test_command_contains_validate_flag(self) -> None:
        with _sub() as (popen_cls, _, _):
            mgr, _ = _manager_and_provider()
            mgr.validate(_req())
            cmd = popen_cls.call_args[0][0]
            assert len(cmd) == 2
            assert cmd[-1] == "--validate"
            assert cmd[0].endswith("docshort-renderer")

    def test_sends_request_via_stdin(self) -> None:
        popen = _mock_popen(_ok_json())
        with _sub(popen=popen):
            mgr, _ = _manager_and_provider()
            mgr.validate(_req(input_path="/test.aitl"))
            data = popen.stdin.write.call_args[0][0]
            parsed = json.loads(data)
            assert parsed["input_path"] == "/test.aitl"

    def test_multiple_sequential(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            for _ in range(3):
                assert mgr.validate(_req()) is True


# ===================================================================
# Section 4 — WI-3: End-to-end inspect flow
# ===================================================================


class TestInspectPipeline:
    """WI-3: Manager -> Provider -> CLI inspect."""

    def test_success_returns_metadata(self) -> None:
        meta = {"frames": 36, "duration": 1.5}
        with _sub(
            popen=_mock_popen(
                _ok_json(metadata=meta),
            )
        ):
            mgr, _ = _manager_and_provider()
            result = mgr.inspect(_req())
            assert isinstance(result, dict)
            assert result["frames"] == 36

    def test_failure_returns_error_metadata(self) -> None:
        with _sub(
            popen=_mock_popen(
                _err_json(
                    message="inspect failed",
                    stage="inspect",
                )
            )
        ):
            mgr, _ = _manager_and_provider()
            result = mgr.inspect(_req())
            assert result["error"] is True
            assert result["message"] == "inspect failed"

    def test_without_default_provider_raises(self) -> None:
        mgr = RendererManager()
        with pytest.raises(
            RendererProviderError,
            match="No default provider",
        ):
            mgr.inspect(_req())

    def test_blocks_after_shutdown(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            mgr.shutdown()
            with pytest.raises(RuntimeError, match="shut down"):
                mgr.inspect(_req())

    def test_with_named_provider(self) -> None:
        with _sub(
            popen=_mock_popen(
                _ok_json(metadata={"scenes": 3}),
            )
        ):
            mgr, _ = _manager_and_provider()
            result = mgr.inspect(_req(), provider_name="rust")
            assert result["scenes"] == 3

    def test_command_contains_inspect_flag(self) -> None:
        with _sub() as (popen_cls, _, _):
            mgr, _ = _manager_and_provider()
            mgr.inspect(_req())
            cmd = popen_cls.call_args[0][0]
            assert len(cmd) == 2
            assert cmd[-1] == "--inspect"
            assert cmd[0].endswith("docshort-renderer")

    def test_empty_metadata_returns_empty_dict(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            result = mgr.inspect(_req())
            assert result == {}


# ===================================================================
# Section 5 — WI-4: Progress propagation
# ===================================================================


class TestProgressPropagation:
    """WI-4: CLI -> Parser -> Provider -> Manager -> App."""

    def test_single_callback_invoked(self) -> None:
        stdout = _lines(_prog_json("rendering", 10, 100), _ok_json())
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(), progress_callback=received.append)
            assert len(received) == 1

    def test_multiple_callbacks_in_order(self) -> None:
        stdout = _lines(
            _prog_json("rendering", 10, 100),
            _prog_json("rendering", 50, 100),
            _prog_json("rendering", 90, 100),
            _ok_json(),
        )
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(), progress_callback=received.append)
            assert len(received) == 3
            assert received[0].current == 10
            assert received[1].current == 50
            assert received[2].current == 90

    def test_stage_values_forwarded(self) -> None:
        stdout = _lines(
            _prog_json("encoding", 25, 50),
            _ok_json(),
        )
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(), progress_callback=received.append)
            assert received[0].stage == "encoding"

    def test_current_total_forwarded(self) -> None:
        stdout = _lines(
            _prog_json("rendering", 42, 200),
            _ok_json(),
        )
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(), progress_callback=received.append)
            assert received[0].current == 42
            assert received[0].total == 200

    def test_no_callback_no_error(self) -> None:
        stdout = _lines(
            _prog_json("rendering", 5, 10),
            _ok_json(),
        )
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.success is True

    def test_progress_before_success(self) -> None:
        lines = [_prog_json("rendering", i * 20, 100) for i in range(5)]
        lines.append(_ok_json())
        stdout = _lines(*lines)
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            r = mgr.render(
                _req(),
                progress_callback=received.append,
            )
            assert len(received) == 5
            assert r.success is True

    def test_progress_before_error(self) -> None:
        stdout = _lines(
            _prog_json("rendering", 30, 100),
            _err_json(message="failed", stage="render"),
        )
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            r = mgr.render(
                _req(),
                progress_callback=received.append,
            )
            assert len(received) == 1
            assert r.success is False

    def test_progress_zero_to_total(self) -> None:
        stdout = _lines(
            _prog_json("rendering", 0, 100),
            _prog_json("rendering", 100, 100),
            _ok_json(),
        )
        received: list[RendererProgress] = []
        with _sub(popen=_mock_popen(stdout)):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(), progress_callback=received.append)
            assert received[0].current == 0
            assert received[1].current == 100


# ===================================================================
# Section 6 — WI-5: Cancellation propagation
# ===================================================================


class TestCancellation:
    """WI-5: Manager -> Provider -> Process cancellation."""

    def test_cancel_returns_zero_with_no_active(self) -> None:
        mgr, _ = _manager_and_provider()
        assert mgr.cancel_all() == 0

    def test_cancel_cleans_up_tokens(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            mgr.render(_req())
            assert len(mgr._active_cancellation_tokens) == 0

    def test_token_is_thread_safe(self) -> None:
        token = CancellationToken()
        results: list[bool] = []

        def _do() -> None:
            token.cancel()
            results.append(token.is_cancelled)

        threads = [threading.Thread(target=_do) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert all(results)

    def test_provider_cancel_sets_token(self) -> None:
        prv = _provider()
        assert prv.is_cancelled is False
        prv.cancel()
        assert prv.is_cancelled is True

    def test_provider_cancel_before_render_raises(self) -> None:
        prv = _provider()
        prv.cancel()
        with pytest.raises(
            RendererProviderError,
            match="cancelled",
        ):
            prv.render(_req())

    def test_provider_reset_cancel(self) -> None:
        prv = _provider()
        prv.cancel()
        assert prv.is_cancelled is True
        prv.reset_cancel()
        assert prv.is_cancelled is False

    def test_cancel_stat_zero_when_no_active(self) -> None:
        mgr, _ = _manager_and_provider()
        mgr.cancel_all()
        assert mgr.statistics().renders_cancelled == 0

    def test_token_not_left_after_success(self) -> None:
        with _sub():
            prv = _provider()
            prv.render(_req())
            assert prv.is_cancelled is False


# ===================================================================
# Section 7 — WI-6: Timeout handling
# ===================================================================


class TestTimeout:
    """WI-6: Process -> Provider -> Manager timeout.

    Note: ``IpcClient.send_request()`` catches ALL exceptions from
    ``process.communicate()`` and wraps them in ``RendererProviderError``.
    The ``RendererTimeoutError`` type is therefore **erased** at the IPC
    layer — provider and manager tests must expect
    ``RendererProviderError`` and inspect ``__cause__`` for the
    original ``RendererTimeoutError``.

    """

    def _make_timeout_popen(self) -> MagicMock:
        proc = MagicMock()
        proc.pid = 12345
        proc.returncode = 0
        proc.stdin = MagicMock()
        proc.communicate.side_effect = _subprocess.TimeoutExpired(
            cmd=["test"],
            timeout=1.0,
        )
        return proc

    def test_raises_provider_error_on_timeout(self) -> None:
        """Provider wraps timeout in RendererProviderError."""
        with _sub(popen=self._make_timeout_popen()):
            prv = _provider()
            with pytest.raises(RendererProviderError) as exc_info:
                prv.render(_req())
            assert isinstance(exc_info.value.__cause__, RendererTimeoutError)

    def test_caught_by_manager(self) -> None:
        """Manager sees RendererProviderError (not RendererTimeoutError)."""
        with _sub(popen=self._make_timeout_popen()):
            mgr, _ = _manager_and_provider()
            with pytest.raises(RendererProviderError):
                mgr.render(_req())

    def test_timeout_cause_stage_is_timeout(self) -> None:
        """Original RendererTimeoutError has stage='timeout'."""
        with _sub(popen=self._make_timeout_popen()):
            prv = _provider()
            with pytest.raises(RendererProviderError) as exc_info:
                prv.render(_req())
            cause = exc_info.value.__cause__
            assert isinstance(cause, RendererTimeoutError)
            assert cause.stage == "timeout"

    def test_default_render_timeout(self) -> None:
        cfg = RustProviderConfig()
        assert cfg.render_timeout_seconds == 1800.0

    def test_custom_render_timeout(self) -> None:
        cfg = RustProviderConfig(
            executable_path=_FAKE_EXE,
            render_timeout_seconds=60.0,
        )
        prv = RustRendererProvider(config=cfg)
        assert prv.config.render_timeout_seconds == 60.0

    def test_timeout_triggers_recovery(self) -> None:
        """RendererTimeoutError IS RendererProviderError — triggers retry."""
        with _sub(popen=self._make_timeout_popen()):
            mgr, _ = _manager_and_provider(
                recovery=RecoveryPolicy(
                    max_retries=1,
                    restart_before_retry=False,
                ),
            )
            with pytest.raises(RendererProviderError):
                mgr.render(_req())
            # 1 initial + 1 retry = 2 attempts, both fail
            assert mgr.statistics().provider_restarts >= 1


# ===================================================================
# Section 8 — WI-7: Restart and recovery
# ===================================================================


class TestRestartRecovery:
    """WI-7: Manager -> Provider restart and recovery.

    Recovery is triggered by ``RendererProviderError`` **exceptions**,
    not by error JSON responses.  A ``{"success": false}`` response
    from the CLI becomes a ``RendererResult(success=False)`` — the
    manager counts it as a *completed* render, not a failed one.

    To test the recovery loop we therefore make the mock Popen raise
    a real exception (``OSError``) so the error propagates through
    ``RendererProcess`` → ``IpcClient`` → ``Provider`` → ``Manager``
    as a ``RendererProviderError``.

    """

    def test_recovery_after_single_failure(self) -> None:
        call_n = 0
        popen_fail = _mock_popen_raising(OSError("transient"))
        popen_ok = _mock_popen(_ok_json())

        def _make(*a: Any, **kw: Any) -> MagicMock:
            nonlocal call_n
            call_n += 1
            return popen_fail if call_n <= 1 else popen_ok

        with (
            patch(_MOD_POPEN, side_effect=_make),
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider(
                recovery=RecoveryPolicy(
                    max_retries=1,
                    restart_before_retry=False,
                    backoff_seconds=0.0,
                ),
            )
            result = mgr.render(_req())
            assert result.success is True

    def test_recovery_exhausted_raises(self) -> None:
        popen_err = _mock_popen_raising(OSError("permanent"))
        with _sub(popen=popen_err):
            mgr, _ = _manager_and_provider(
                recovery=RecoveryPolicy(
                    max_retries=2,
                    restart_before_retry=False,
                ),
            )
            with pytest.raises(RendererProviderError) as exc_info:
                mgr.render(_req())
            assert "permanent" in str(exc_info.value)

    def test_recovery_no_restart(self) -> None:
        call_n = 0
        popen_fail = _mock_popen_raising(OSError("fail"))
        popen_ok = _mock_popen(_ok_json())

        def _make(*a: Any, **kw: Any) -> MagicMock:
            nonlocal call_n
            call_n += 1
            return popen_fail if call_n <= 1 else popen_ok

        with (
            patch(_MOD_POPEN, side_effect=_make),
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider(
                recovery=RecoveryPolicy(
                    max_retries=1,
                    restart_before_retry=False,
                ),
            )
            assert mgr.render(_req()).success is True

    def test_recovery_increments_restarts(self) -> None:
        call_n = 0
        popen_fail = _mock_popen_raising(OSError("fail"))
        popen_ok = _mock_popen(_ok_json())

        def _make(*a: Any, **kw: Any) -> MagicMock:
            nonlocal call_n
            call_n += 1
            return popen_fail if call_n <= 1 else popen_ok

        with (
            patch(_MOD_POPEN, side_effect=_make),
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider(
                recovery=RecoveryPolicy(
                    max_retries=1,
                    restart_before_retry=False,
                ),
            )
            mgr.render(_req())
            assert mgr.statistics().provider_restarts >= 1

    def test_restart_success(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            assert mgr.restart_provider("rust") is True

    def test_restart_failure(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run(rc=1)),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            assert mgr.restart_provider("rust") is False

    def test_restart_not_registered(self) -> None:
        mgr = RendererManager()
        with pytest.raises(KeyError, match="nonexistent"):
            mgr.restart_provider("nonexistent")

    def test_health_check_healthy(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            assert mgr.health_check() is True

    def test_health_check_unhealthy(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run(rc=1)),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            assert mgr.health_check() is False

    def test_health_check_updates_entry(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            mgr.health_check()
            assert mgr.get_provider_health("rust") is (ProviderHealth.HEALTHY)

    def test_health_check_all_mixed(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr = RendererManager()
            p1, p2 = _provider(), _provider()
            mgr.register_provider("p1", p1, is_default=True)
            mgr.register_provider("p2", p2)
            results = mgr.health_check_all()
            assert results["p1"] is True
            assert results["p2"] is True

    def test_health_check_increments_stat(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            mgr.health_check()
            assert mgr.statistics().health_checks_performed == 1

    def test_default_recovery_policy(self) -> None:
        p = RecoveryPolicy()
        assert p.max_retries == 2
        assert p.restart_before_retry is True
        assert p.backoff_seconds == 0.0

    def test_custom_recovery_policy(self) -> None:
        p = RecoveryPolicy(max_retries=5, backoff_seconds=1.0)
        mgr = RendererManager(recovery_policy=p)
        assert mgr.recovery_policy.max_retries == 5


# ===================================================================
# Section 9 — WI-8: Cross-layer integration
# ===================================================================


class TestCrossLayer:
    """WI-8: Complete lifecycle and cross-layer interactions."""

    def test_full_lifecycle(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.success is True
            mgr.shutdown()
            assert mgr.is_shutdown is True

    def test_multiple_providers(self) -> None:
        c = 0
        p1 = _mock_popen(_ok_json(output_path="/a.mp4"))
        p2 = _mock_popen(_ok_json(output_path="/b.mp4"))

        def _make(*a: Any, **kw: Any) -> MagicMock:
            nonlocal c
            c += 1
            return p1 if c <= 1 else p2

        with (
            patch(_MOD_POPEN, side_effect=_make),
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr = RendererManager()
            r1, r2 = _provider(), _provider()
            mgr.register_provider("r1", r1, is_default=True)
            mgr.register_provider("r2", r2)
            result = mgr.render(_req())
            assert result.success is True
            assert mgr.provider_count == 2

    def test_statistics_accuracy(self) -> None:
        with _sub():
            mgr, _ = _manager_and_provider()
            for _ in range(3):
                mgr.render(_req())
            s = mgr.statistics()
            assert s.renders_started == 3
            assert s.renders_completed == 3

    def test_concurrent_renders(self) -> None:
        results: list[RendererResult] = []
        errors: list[Exception] = []

        def _do() -> None:
            try:
                results.append(mgr.render(_req()))
            except Exception as e:
                errors.append(e)

        with _sub():
            mgr, _ = _manager_and_provider()
            threads = [threading.Thread(target=_do) for _ in range(5)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert len(errors) == 0
            assert len(results) == 5
            assert all(r.success for r in results)

    def test_serialisation_roundtrip(self) -> None:
        popen = _mock_popen(_ok_json())
        opts = {"fps": 24, "resolution_width": 1920}
        with _sub(popen=popen):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(options=opts))
            data = popen.stdin.write.call_args[0][0]
            parsed = json.loads(data)
            assert isinstance(parsed, dict)
            assert "input_path" in parsed
            assert "options" in parsed

    def test_error_propagation(self) -> None:
        with _sub(
            popen=_mock_popen(
                _err_json("deep error", "encoding"),
            )
        ):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.success is False
            assert result.metadata is not None
            assert result.metadata["error_message"] == ("deep error")
            assert result.metadata["error_stage"] == "encoding"

    def test_status_transitions(self) -> None:
        popen = _mock_popen(_ok_json())
        statuses: list[RenderStatus] = []
        lock = threading.Lock()
        orig = RendererManager._render_with_recovery

        def _observing_rwr(
            self: RendererManager,
            *a: Any,
            **kw: Any,
        ) -> RendererResult:
            """Capture the manager's status mid-flight.

            ``_render_with_recovery`` is called AFTER ``render()``
            sets status to ``RENDERING`` and BEFORE it resets to
            ``IDLE``.

            """
            with lock:
                statuses.append(self.status)
            return orig(self, *a, **kw)  # type: ignore[no-any-return]

        with (
            patch(_MOD_POPEN, return_value=popen),
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
            patch.object(
                RendererManager,
                "_render_with_recovery",
                _observing_rwr,
            ),
        ):
            mgr, _ = _manager_and_provider()
            mgr.render(_req())
            assert RenderStatus.RENDERING in statuses
            assert mgr.status == RenderStatus.IDLE

    def test_registration_and_default(self) -> None:
        with _sub():
            mgr = RendererManager()
            prv = _provider()
            mgr.register_provider("rust", prv, is_default=True)
            assert mgr.default_provider_name == "rust"
            assert mgr.render(_req()).success is True

    def test_unregister_reregister(self) -> None:
        mgr = RendererManager()
        p1 = _provider()
        mgr.register_provider("rust", p1, is_default=True)
        mgr.unregister_provider("rust")
        assert mgr.provider_count == 0
        p2 = _provider()
        mgr.register_provider("rust", p2, is_default=True)
        assert mgr.provider_count == 1

    def test_avg_render_duration_zero(self) -> None:
        mgr = RendererManager()
        assert mgr.statistics().average_render_duration == 0.0

    def test_provider_health_unknown_initially(self) -> None:
        mgr, _ = _manager_and_provider()
        assert mgr.get_provider_health("rust") is (ProviderHealth.UNKNOWN)

    def test_manager_properties(self) -> None:
        p = RecoveryPolicy(max_retries=3)
        mgr = RendererManager(
            recovery_policy=p,
            health_check_interval=10.0,
        )
        assert mgr.is_shutdown is False
        assert mgr.status is RenderStatus.IDLE
        assert mgr.provider_count == 0
        assert mgr.default_provider_name is None
        assert mgr.recovery_policy.max_retries == 3
        assert mgr.health_check_interval == 10.0

    def test_provider_names_sorted(self) -> None:
        mgr = RendererManager()
        p1, p2 = _provider(), _provider()
        mgr.register_provider("zebra", p1)
        mgr.register_provider("alpha", p2)
        assert mgr.list_providers() == ["alpha", "zebra"]

    def test_has_provider(self) -> None:
        mgr, _ = _manager_and_provider()
        assert mgr.has_provider("rust") is True
        assert mgr.has_provider("x") is False

    def test_get_provider(self) -> None:
        mgr, _ = _manager_and_provider()
        assert isinstance(
            mgr.get_provider("rust"),
            RustRendererProvider,
        )

    def test_get_provider_unknown_raises(self) -> None:
        mgr = RendererManager()
        with pytest.raises(KeyError, match="unknown"):
            mgr.get_provider("unknown")

    def test_shutdown_idempotent(self) -> None:
        mgr, _ = _manager_and_provider()
        mgr.shutdown()
        mgr.shutdown()
        assert mgr.is_shutdown is True

    def test_ipc_parser_empty_lines(self) -> None:
        from docshort.renderer.ipc.parser import IpcStdoutParser

        parser = IpcStdoutParser()
        stdout = _lines("", "\n", _ok_json())
        result = parser.parse_lines(stdout)
        assert hasattr(result, "success")

    def test_ipc_serialisation_deterministic(self) -> None:
        from docshort.renderer.ipc.messages import (
            IpcRequest,
            IpcRequestOptions,
        )
        from docshort.renderer.ipc.serializer import (
            serialize_request,
        )

        req = IpcRequest(
            input_path="/in.aitl",
            output_path="/out.mp4",
            options=IpcRequestOptions(fps=24),
        )
        assert serialize_request(req) == serialize_request(req)

    def test_error_result_is_completed_not_failed(self) -> None:
        """Error JSON → RendererResult(success=False) is completed.

        ``renders_failed`` only increments on **exceptions** (e.g.
        ``RendererProviderError``).  An error JSON response is parsed
        into ``IpcErrorResult``, translated to
        ``RendererResult(success=False)``, and counted as
        ``renders_completed``.

        """
        with _sub(
            popen=_mock_popen(
                _err_json("error", "render"),
            )
        ):
            mgr, _ = _manager_and_provider()
            result = mgr.render(_req())
            assert result.success is False
            stats = mgr.statistics()
            assert stats.renders_completed == 1
            assert stats.renders_failed == 0

    def test_health_monitor_start_stop(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider(interval=0.1)
            mgr.start_health_monitor()
            time.sleep(0.2)
            mgr.stop_health_monitor()
            assert mgr.statistics().health_checks_performed >= 1

    def test_health_monitor_already_running(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider(interval=10.0)
            mgr.start_health_monitor()
            try:
                with pytest.raises(
                    RuntimeError,
                    match="already running",
                ):
                    mgr.start_health_monitor()
            finally:
                mgr.stop_health_monitor()

    def test_health_monitor_disabled(self) -> None:
        mgr, _ = _manager_and_provider(interval=0.0)
        with pytest.raises(RuntimeError, match="disabled"):
            mgr.start_health_monitor()

    def test_unhealthy_provider_entry(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run(rc=1)),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider()
            mgr.health_check()
            assert mgr.get_provider_health("rust") is (ProviderHealth.DEGRADED)

    def test_provider_names_method(self) -> None:
        mgr = RendererManager()
        p1, p2 = _provider(), _provider()
        mgr.register_provider("beta", p1)
        mgr.register_provider("alpha", p2)
        assert mgr.provider_names() == ["alpha", "beta"]

    def test_shutdown_stops_monitor(self) -> None:
        with (
            patch(_MOD_SRUN, return_value=_mock_run()),
            patch(_MOD_PATH, _mock_path()),
        ):
            mgr, _ = _manager_and_provider(interval=0.1)
            mgr.start_health_monitor()
            time.sleep(0.15)
            mgr.shutdown()
            assert mgr.is_shutdown is True

    def test_all_ipc_options(self) -> None:
        popen = _mock_popen(_ok_json())
        opts = {
            "fps": 30,
            "resolution_width": 3840,
            "resolution_height": 2160,
            "video_codec": "h265",
            "audio_codec": "aac",
            "quality": "high",
            "threads": 8,
        }
        with _sub(popen=popen):
            mgr, _ = _manager_and_provider()
            mgr.render(_req(options=opts))
            data = popen.stdin.write.call_args[0][0]
            parsed = json.loads(data)
            assert parsed["options"]["fps"] == 30
            assert parsed["options"]["video_codec"] == "h265"
            assert parsed["options"]["threads"] == 8


# ===================================================================
# Section 10 — Architecture compliance
# ===================================================================


class TestArchitecture:
    """Verify architectural rules for the manager."""

    @pytest.fixture(autouse=True)
    def _load(self) -> None:
        with open(_MANAGER_SRC, encoding="utf-8") as f:
            self._src = f.read()
        self._tree = ast.parse(self._src)

    def test_no_subprocess_import(self) -> None:
        for node in ast.walk(self._tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "subprocess"

    def test_no_json_import(self) -> None:
        for node in ast.walk(self._tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "json"

    def test_no_async(self) -> None:
        bad = (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith)
        for node in ast.walk(self._tree):
            assert not isinstance(node, bad)

    def test_no_print_calls(self) -> None:
        for node in ast.walk(self._tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id != "print"

    def test_docstring_exists(self) -> None:
        assert ast.get_docstring(self._tree) is not None

    def test_docstring_mentions_manager(self) -> None:
        doc = ast.get_docstring(self._tree)
        assert "RendererManager" in doc

    def test_no_mutable_globals(self) -> None:
        for node in ast.iter_child_nodes(self._tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        name = target.id
                        ok = name.isupper() or name.startswith("_") or name == "logger"
                        assert ok, f"Mutable global: {name}"

    def test_no_todo_fixme_hack(self) -> None:
        for n, line in enumerate(self._src.split("\n"), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                up = stripped.upper()
                assert "TODO" not in up, f"Line {n}"
                assert "FIXME" not in up, f"Line {n}"
                assert "HACK" not in up, f"Line {n}"
