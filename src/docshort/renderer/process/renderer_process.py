"""Renderer process lifecycle manager.

This module provides ``RendererProcess``, which manages the full
lifecycle of a Rust renderer subprocess: spawn, communicate via
stdin/stdout JSON IPC, shutdown, and kill.

Architecture
------------

- ``RendererProcess`` manages **one subprocess** at a time.
- The process state is tracked via ``ProcessState`` and validated
  through ``validate_transition()``.
- Communication uses ``subprocess.Popen`` with ``shell=False``,
  ``stdin=PIPE``, ``stdout=PIPE``, ``stderr=PIPE``.
- Timeout is enforced via ``Popen.communicate(timeout=...)``.
- Graceful shutdown: SIGTERM -> wait -> SIGKILL.
- ``CancellationToken`` allows the caller to request cancellation.
- No mutable globals.  No async.  No external dependencies.

Public API
----------

- ``RendererProcess``   -- subprocess lifecycle manager
- ``CancellationToken`` -- thread-safe cancellation token
"""

from __future__ import annotations

import contextlib
import logging
import subprocess
import threading

from docshort.renderer.exceptions import (
    RendererProcessError,
    RendererTimeoutError,
)
from docshort.renderer.process.state import (
    ProcessState,
    validate_transition,
)
from docshort.renderer.process.timeout import TimeoutConfig

logger = logging.getLogger("docshort.renderer.process.renderer_process")


# ---------------------------------------------------------------------------
# Cancellation token
# ---------------------------------------------------------------------------


class CancellationToken:
    """Thread-safe cancellation token.

    Usage::

        token = CancellationToken()
        # In render thread:
        if token.is_cancelled:
            raise RendererProviderError("Cancelled.", stage="cancellation")
        # From another thread:
        token.cancel()

    This class is thread-safe -- ``cancel()`` may be called from any
    thread.
    """

    def __init__(self) -> None:
        """Initialise the token in the non-cancelled state."""
        self._event: threading.Event = threading.Event()

    def cancel(self) -> None:
        """Request cancellation."""
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        """Whether cancellation has been requested."""
        return self._event.is_set()

    def reset(self) -> None:
        """Reset the cancellation state."""
        self._event.clear()


# ---------------------------------------------------------------------------
# Renderer process
# ---------------------------------------------------------------------------


class RendererProcess:
    """Manage the lifecycle of a Rust renderer subprocess.

    Lifecycle::

        __init__()   -> UNINITIALIZED
        start()      -> STARTING -> HEALTHY
        communicate() -> RENDERING -> COMPLETED (-> HEALTHY)
        shutdown()   -> SHUTTING_DOWN -> TERMINATED

    Attributes:
        state:          Current lifecycle state.
        timeout_config: Timeout configuration.
        cancellation:   Cancellation token (optional).

    """

    def __init__(
        self,
        command: list[str],
        timeout_config: TimeoutConfig | None = None,
        cancellation: CancellationToken | None = None,
    ) -> None:
        """Initialise the renderer process.

        Args:
            command: The command to spawn (e.g.
                ``["renderer", "--render"]``).  Must not be empty.
            timeout_config: Timeout configuration.  Uses defaults
                if ``None``.
            cancellation: Optional cancellation token.

        Raises:
            ValueError: If ``command`` is empty.

        """
        if not command:
            raise ValueError("RendererProcess.command must not be empty.")

        self._command = tuple(command)
        self._timeout_config = timeout_config or TimeoutConfig()
        self._cancellation = cancellation or CancellationToken()
        self._state = ProcessState.UNINITIALIZED
        self._process: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()

    @property
    def state(self) -> ProcessState:
        """Current lifecycle state."""
        return self._state

    @property
    def timeout_config(self) -> TimeoutConfig:
        """Timeout configuration."""
        return self._timeout_config

    @property
    def cancellation(self) -> CancellationToken:
        """Cancellation token."""
        return self._cancellation

    @property
    def pid(self) -> int | None:
        """PID of the subprocess, or ``None`` if not running."""
        if self._process is not None:
            return self._process.pid
        return None

    # ------------------------------------------------------------------
    # State management
    # ------------------------------------------------------------------

    def _transition(self, target: ProcessState) -> None:
        """Transition to a new state.

        Args:
            target: The target state.

        Raises:
            RuntimeError: If the transition is invalid.

        """
        validate_transition(self._state, target)
        logger.debug(
            "State transition: %s -> %s",
            self._state.value,
            target.value,
        )
        self._state = target

    # ------------------------------------------------------------------
    # Start
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Spawn the subprocess and transition to HEALTHY.

        Transitions: UNINITIALIZED -> STARTING -> HEALTHY.

        Raises:
            RendererProcessError: If the process cannot be started.
            RuntimeError: If the state transition is invalid.

        """
        self._transition(ProcessState.STARTING)

        try:
            self._process = subprocess.Popen(
                list(self._command),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                shell=False,
            )
        except OSError as exc:
            self._transition(ProcessState.FAILED)
            raise RendererProcessError(
                f"Failed to start subprocess: {exc}",
                stage="subprocess",
            ) from exc

        logger.info(
            "Subprocess started (PID=%d)",
            self._process.pid,
        )
        self._transition(ProcessState.HEALTHY)

    # ------------------------------------------------------------------
    # Communicate
    # ------------------------------------------------------------------

    def communicate(
        self,
        stdin_data: str,
        timeout: float | None = None,
    ) -> str:
        """Write stdin_data to the subprocess and read stdout.

        Transitions: HEALTHY -> RENDERING -> COMPLETED.

        The subprocess must already be started (state == HEALTHY).

        Args:
            stdin_data:  Data to write to the subprocess's stdin.
            timeout:     Override timeout in seconds.  If ``None``,
                uses ``timeout_config.render_seconds``.

        Returns:
            The full stdout text from the subprocess.

        Raises:
            RendererTimeoutError: If the subprocess times out.
            RendererProcessError: If the subprocess crashes or
                cannot be communicated with.
            RendererProcessError: If the process is not in the
                HEALTHY state.
            RuntimeError: If the state transition is invalid.

        """
        if self._state != ProcessState.HEALTHY:
            raise RendererProcessError(
                f"Cannot communicate: process is in state {self._state.value} (expected HEALTHY).",
                stage="subprocess",
            )

        self._transition(ProcessState.RENDERING)

        effective_timeout = timeout or self._timeout_config.render_seconds

        try:
            assert self._process is not None
            assert self._process.stdin is not None
            assert self._process.stdout is not None

            self._process.stdin.write(stdin_data)
            self._process.stdin.flush()

            stdout_text, _stderr_text = self._process.communicate(
                timeout=effective_timeout,
            )

        except subprocess.TimeoutExpired as exc:
            logger.warning(
                "Subprocess timed out after %.1fs (PID=%d)",
                effective_timeout,
                self._process.pid if self._process else -1,
            )
            self._kill_process()
            self._transition(ProcessState.FAILED)
            raise RendererTimeoutError(
                f"Renderer timed out after {effective_timeout:.0f}s.",
                stage="timeout",
            ) from exc

        except OSError as exc:
            logger.error(
                "OSError during communicate: %s",
                exc,
            )
            self._transition(ProcessState.FAILED)
            raise RendererProcessError(
                f"Subprocess communication failed: {exc}",
                stage="subprocess",
            ) from exc

        except Exception:
            logger.exception("Unexpected error during communicate")
            self._transition(ProcessState.FAILED)
            raise

        # The process has exited. A non-zero exit code means the render
        # failed — RENDERING -> FAILED is the valid path (COMPLETED is a
        # success-only state whose only target is HEALTHY). The stdout is
        # still returned so the IPC parser can surface the renderer's real
        # error message.
        if self._process is not None and self._process.returncode == 0:
            self._transition(ProcessState.COMPLETED)
            self._transition(ProcessState.HEALTHY)
        else:
            self._transition(ProcessState.FAILED)

        return stdout_text or ""

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def shutdown(self) -> None:
        """Gracefully shut down the subprocess.

        Transitions: HEALTHY -> SHUTTING_DOWN -> TERMINATED.

        Shutdown sequence:
        1. Send SIGTERM (via ``Popen.terminate()``).
        2. Wait ``shutdown_grace_seconds``.
        3. If still running, send SIGKILL (via ``Popen.kill()``).
        4. Close pipes.

        Raises:
            RuntimeError: If the state transition is invalid.

        """
        if self._state == ProcessState.TERMINATED:
            return

        if self._state not in {
            ProcessState.HEALTHY,
            ProcessState.FAILED,
            ProcessState.COMPLETED,
        }:
            self._transition(ProcessState.FAILED)

        self._transition(ProcessState.SHUTTING_DOWN)

        if self._process is not None:
            self._graceful_stop()

        self._transition(ProcessState.TERMINATED)
        logger.info("Subprocess terminated.")

    def kill(self) -> None:
        """Immediately terminate the subprocess.

        Sends SIGKILL and closes pipes.  Transitions directly to
        TERMINATED.

        Raises:
            RuntimeError: If already terminated.

        """
        if self._state == ProcessState.TERMINATED:
            return

        if self._process is not None:
            try:
                self._process.kill()
                self._process.wait(timeout=5.0)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                self._close_pipes()
                self._process = None

        self._state = ProcessState.TERMINATED
        logger.info("Subprocess killed.")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _kill_process(self) -> None:
        """Kill the subprocess and close pipes."""
        if self._process is not None:
            try:
                self._process.kill()
                self._process.wait(timeout=5.0)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                self._close_pipes()
                self._process = None

    def _graceful_stop(self) -> None:
        """Perform a graceful stop: SIGTERM -> wait -> SIGKILL."""
        assert self._process is not None

        try:
            self._process.terminate()
        except OSError:
            self._close_pipes()
            self._process = None
            return

        try:
            self._process.wait(
                timeout=self._timeout_config.shutdown_grace_seconds,
            )
        except subprocess.TimeoutExpired:
            logger.warning(
                "Graceful shutdown timed out, sending SIGKILL (PID=%d)",
                self._process.pid,
            )
            try:
                self._process.kill()
                self._process.wait(timeout=5.0)
            except (OSError, subprocess.TimeoutExpired):
                pass
        finally:
            self._close_pipes()
            self._process = None

    def _close_pipes(self) -> None:
        """Close stdin/stdout/stderr pipes."""
        if self._process is None:
            return
        for stream in (
            self._process.stdin,
            self._process.stdout,
            self._process.stderr,
        ):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()
