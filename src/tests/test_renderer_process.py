"""Tests for RendererProcess.

Sections:
    1.  Construction
    2.  State machine transitions
    3.  CancellationToken
    4.  Shutdown and kill
    5.  Architecture compliance
"""

from __future__ import annotations

import threading
from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, patch

import pytest

from docshort.renderer.exceptions import (
    RendererProcessError,
    RendererTimeoutError,
)
from docshort.renderer.process.renderer_process import (
    CancellationToken,
    RendererProcess,
)
from docshort.renderer.process.state import ProcessState
from docshort.renderer.process.timeout import TimeoutConfig


# ===========================================================================
# 1. Construction
# ===========================================================================


class TestRendererProcessConstruction:
    """Tests for RendererProcess construction."""

    def test_basic_construction(self) -> None:
        """RendererProcess can be constructed with a command."""
        proc = RendererProcess(command=["renderer", "--render"])
        assert proc.state == ProcessState.UNINITIALIZED

    def test_empty_command_raises(self) -> None:
        """Empty command raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            RendererProcess(command=[])

    def test_default_timeout_config(self) -> None:
        """Uses default TimeoutConfig when None."""
        proc = RendererProcess(command=["renderer"])
        assert proc.timeout_config == TimeoutConfig()

    def test_custom_timeout_config(self) -> None:
        """Accepts custom TimeoutConfig."""
        cfg = TimeoutConfig(render_seconds=600.0)
        proc = RendererProcess(command=["renderer"], timeout_config=cfg)
        assert proc.timeout_config.render_seconds == 600.0

    def test_default_cancellation_token(self) -> None:
        """Creates a CancellationToken when None."""
        proc = RendererProcess(command=["renderer"])
        assert isinstance(proc.cancellation, CancellationToken)

    def test_custom_cancellation_token(self) -> None:
        """Accepts custom CancellationToken."""
        token = CancellationToken()
        proc = RendererProcess(command=["renderer"], cancellation=token)
        assert proc.cancellation is token

    def test_pid_none_before_start(self) -> None:
        """PID is None before the process is started."""
        proc = RendererProcess(command=["renderer"])
        assert proc.pid is None


# ===========================================================================
# 2. State machine
# ===========================================================================


class TestRendererProcessStateMachine:
    """Tests for RendererProcess state transitions."""

    def test_start_transitions_to_healthy(self) -> None:
        """start() transitions UNINITIALIZED → STARTING → HEALTHY."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            assert proc.state == ProcessState.HEALTHY

    def test_start_os_error(self) -> None:
        """start() transitions to FAILED on OSError."""
        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            side_effect=OSError("not found"),
        ):
            proc = RendererProcess(command=["renderer"])
            with pytest.raises(RendererProcessError, match="Failed to start"):
                proc.start()
            assert proc.state == ProcessState.FAILED

    def test_start_wrong_state_raises(self) -> None:
        """start() raises RuntimeError if not UNINITIALIZED."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            with pytest.raises(RuntimeError, match="Invalid state transition"):
                proc.start()

    def test_pid_after_start(self) -> None:
        """PID is set after start()."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            assert proc.pid == 12345

    def test_communicate_wrong_state(self) -> None:
        """communicate() raises RendererProcessError if not HEALTHY."""
        proc = RendererProcess(command=["renderer"])
        with pytest.raises(RendererProcessError, match="Cannot communicate"):
            proc.communicate('{"input_path":"/in"}')

    def test_communicate_success(self) -> None:
        """communicate() transitions HEALTHY → RENDERING → COMPLETED → HEALTHY."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.communicate.return_value = ("response", "")
        mock_proc.returncode = 0

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            result = proc.communicate('{"input":"/in"}')
            assert result == "response"
            assert proc.state == ProcessState.HEALTHY

    def test_communicate_timeout(self) -> None:
        """communicate() raises RendererTimeoutError on timeout."""
        import subprocess

        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.communicate.side_effect = subprocess.TimeoutExpired(
            cmd="renderer", timeout=10.0,
        )
        mock_proc.kill.return_value = None
        mock_proc.wait.return_value = None

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            with pytest.raises(RendererTimeoutError, match="timed out"):
                proc.communicate('{"input":"/in"}', timeout=10.0)
            assert proc.state == ProcessState.FAILED

    def test_communicate_os_error(self) -> None:
        """communicate() raises RendererProcessError on OSError."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.communicate.side_effect = OSError("broken pipe")

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            with pytest.raises(RendererProcessError, match="communication failed"):
                proc.communicate('{"input":"/in"}')
            assert proc.state == ProcessState.FAILED


# ===========================================================================
# 3. CancellationToken
# ===========================================================================


class TestCancellationToken:
    """Tests for CancellationToken."""

    def test_initial_state(self) -> None:
        """Token is not cancelled by default."""
        token = CancellationToken()
        assert token.is_cancelled is False

    def test_cancel(self) -> None:
        """cancel() sets the cancelled state."""
        token = CancellationToken()
        token.cancel()
        assert token.is_cancelled is True

    def test_reset(self) -> None:
        """reset() clears the cancelled state."""
        token = CancellationToken()
        token.cancel()
        token.reset()
        assert token.is_cancelled is False

    def test_thread_safety(self) -> None:
        """cancel() is thread-safe."""
        token = CancellationToken()
        results: list[bool] = []

        def cancel_and_check() -> None:
            token.cancel()
            results.append(token.is_cancelled)

        threads = [threading.Thread(target=cancel_and_check) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert all(results)


# ===========================================================================
# 4. Shutdown and kill
# ===========================================================================


class TestRendererProcessShutdown:
    """Tests for RendererProcess shutdown and kill."""

    def test_shutdown_terminated(self) -> None:
        """shutdown() on TERMINATED process is a no-op."""
        proc = RendererProcess(command=["renderer"])
        proc.kill()  # Force to TERMINATED
        proc.shutdown()  # Should not raise

    def test_shutdown_graceful(self) -> None:
        """shutdown() performs graceful stop."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stderr = MagicMock()
        mock_proc.wait.return_value = None

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            proc.shutdown()
            mock_proc.terminate.assert_called_once()
            assert proc.state == ProcessState.TERMINATED

    def test_kill_immediate(self) -> None:
        """kill() immediately terminates the process."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stderr = MagicMock()
        mock_proc.wait.return_value = None

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            proc.kill()
            mock_proc.kill.assert_called_once()
            assert proc.state == ProcessState.TERMINATED

    def test_kill_already_terminated(self) -> None:
        """kill() on already terminated is a no-op."""
        proc = RendererProcess(command=["renderer"])
        proc.kill()
        proc.kill()  # Should not raise

    def test_pid_none_after_kill(self) -> None:
        """PID is None after kill()."""
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stderr = MagicMock()
        mock_proc.wait.return_value = None

        with patch(
            "docshort.renderer.process.renderer_process.subprocess.Popen",
            return_value=mock_proc,
        ):
            proc = RendererProcess(command=["renderer"])
            proc.start()
            proc.kill()
            assert proc.pid is None


# ===========================================================================
# 5. Architecture compliance
# ===========================================================================


class TestRendererProcessArchitecture:
    """Tests for architecture compliance."""

    def test_no_shell_true(self) -> None:
        """No subprocess.call(shell=True) in production code."""
        import ast
        import pathlib

        source = pathlib.Path(
            "src/docshort/renderer/process/renderer_process.py",
        ).read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if hasattr(node, "keywords"):
                    for kw in node.keywords:
                        if kw.arg == "shell":
                            assert kw.value is not ast.Constant(value=False), (
                                "shell=True found in subprocess call"
                            )
