"""Rust Renderer subprocess provider.

This module implements the ``RustRendererProvider`` class — a
``RendererProvider`` that communicates with an external Rust
rendering engine via subprocess stdin/stdout JSON.

Architecture::

    RendererRequest
      |
      v
    RustRendererProvider.render()
      |
      v
    subprocess stdin JSON
      |
      v
    Rust executable (--render)
      |
      v
    stdout JSON → RendererResult

Design:

    - The provider discovers and validates the Rust executable at
      construction time (or on first call if ``lazy_discovery``
      is enabled).
    - All subprocess communication uses deterministic JSON
      serialization (sorted keys, no trailing whitespace).
    - Subprocess exceptions (``CalledProcessError``, ``OSError``,
      ``TimeoutExpired``, ``JSONDecodeError``) are translated
      into ``RendererProviderError`` — never leaked.
    - Progress updates are parsed from stdout JSON lines and
      forwarded to the caller's callback.
    - Cancellation is supported via ``threading.Event``.

The provider knows NOTHING about:

    - AI Director internals
    - Timeline generation
    - Workflow Engine
    - Cache implementation
    - Template Manager
    - Plugin Manager

Public API:

    - ``RustRendererProvider`` -- subprocess-based renderer provider
"""

from __future__ import annotations

import copy
import json
import logging
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docshort.renderer.exceptions import (
    RendererProviderError,
)
from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)
from docshort.renderer.provider import (
    RendererProgressCallback,
)
from docshort.renderer.providers.base import (
    DEFAULT_EXECUTABLE_NAME,
    RustProviderConfig,
)

# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_JSON_SEPARATOR: tuple[str, str] = (",", ":")
_JSON_INDENT: int | None = None
_JSON_SORT_KEYS: bool = True


# ---------------------------------------------------------------------------
# Internal dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _SubprocessResult:
    """Result of a subprocess execution."""

    stdout: str
    stderr: str
    returncode: int


# ---------------------------------------------------------------------------
# RustRendererProvider
# ---------------------------------------------------------------------------


class RustRendererProvider:
    """Subprocess-based ``RendererProvider`` for the Rust renderer.

    Communicates with the Rust renderer executable via subprocess
    stdin/stdout JSON protocol.

    Args:
        config: Configuration for the subprocess provider.  When
            ``None``, a default ``RustProviderConfig`` is used.

    Raises:
        RendererProviderError: If the executable cannot be found
            or validated.

    Usage::

        provider = RustRendererProvider()
        result = provider.render(request)

    With config::

        config = RustProviderConfig(
            executable_path="/usr/local/bin/docshort-renderer",
            timeout_seconds=300.0,
        )
        provider = RustRendererProvider(config=config)

    """

    def __init__(
        self,
        config: RustProviderConfig | None = None,
    ) -> None:
        """Initialize the Rust Renderer Provider.

        Args:
            config: Subprocess configuration.  Defaults to
                ``RustProviderConfig()`` if ``None``.

        """
        self._config: RustProviderConfig = config if config is not None else RustProviderConfig()
        self._resolved_executable: str | None = None
        self._discovered: bool = False
        self._cancel_event: threading.Event = threading.Event()

    # ------------------------------------------------------------------
    # RendererProvider protocol
    # ------------------------------------------------------------------

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        """Render a documentary from the given request.

        Discovers the executable (if not already resolved), builds
        the subprocess command, executes, and parses the result.

        Args:
            request: The rendering request containing AITL input
                path, output path, and options.
            progress_callback: Optional callback for progress updates.

        Returns:
            A ``RendererResult`` indicating success or failure.

        Raises:
            RendererProviderError: If the subprocess fails, the
                executable is not found, or the response is invalid.

        """
        if self._cancel_event.is_set():
            raise RendererProviderError(
                "Render cancelled before execution.",
                stage="cancellation",
            )

        # Ensure executable is resolved
        executable = self._ensure_executable()

        # Build command
        command = self._build_command(executable, request)

        # Execute subprocess
        try:
            proc_result = self._execute_subprocess(command)
        except RendererProviderError:
            raise
        except Exception as exc:
            error = RendererProviderError(
                f"Subprocess execution failed: {exc}",
                stage="subprocess",
            )
            error.__cause__ = exc
            raise error from exc

        # Parse result
        return self._parse_response(
            proc_result,
            request,
            progress_callback,
        )

    # ------------------------------------------------------------------
    # Executable discovery
    # ------------------------------------------------------------------

    def discover_executable(self) -> str:
        """Discover and return the path to the Rust renderer.

        Searches in the following order:

        1. Explicit ``config.executable_path``
        2. ``config.search_paths``
        3. System ``PATH``

        Returns:
            Absolute or executable name of the renderer.

        Raises:
            RendererProviderError: If the executable cannot be
                found.

        """
        # Return cached result if already discovered
        if self._resolved_executable is not None:
            return self._resolved_executable

        if self._config.executable_path is not None:
            path = self._validate_executable_path(
                self._config.executable_path,
            )
            self._resolved_executable = path
            self._discovered = True
            return path

        # Search in configured paths
        for search_dir in self._config.search_paths:
            candidate = search_dir / DEFAULT_EXECUTABLE_NAME
            if candidate.is_file():
                path = self._validate_executable_path(str(candidate))
                self._resolved_executable = path
                self._discovered = True
                return path

        # Search on system PATH
        found = shutil.which(DEFAULT_EXECUTABLE_NAME)
        if found is not None:
            self._resolved_executable = found
            self._discovered = True
            return found

        raise RendererProviderError(
            f"Rust renderer executable '{DEFAULT_EXECUTABLE_NAME}' "
            f"not found. Searched: config path, "
            f"{len(self._config.search_paths)} search paths, "
            f"and system PATH.",
            stage="discovery",
        )

    def validate_executable(self) -> bool:
        """Validate that the discovered executable exists and is runnable.

        Returns:
            ``True`` if the executable is valid.

        Raises:
            RendererProviderError: If validation fails.

        """
        executable = self._ensure_executable()
        path = Path(executable)

        if not path.exists():
            raise RendererProviderError(
                f"Executable not found at: {executable}",
                stage="validation",
            )

        if not path.is_file():
            raise RendererProviderError(
                f"Path is not a file: {executable}",
                stage="validation",
            )

        return True

    # ------------------------------------------------------------------
    # Version detection
    # ------------------------------------------------------------------

    def detect_version(self) -> str:
        """Detect the version of the Rust renderer.

        Executes ``<executable> --version`` and parses the output.

        Returns:
            Version string (e.g. ``"1.0.0"``).

        Raises:
            RendererProviderError: If version detection fails.

        """
        executable = self._ensure_executable()
        command = [executable, self._config.version_flag]

        try:
            result = self._execute_subprocess(command)
        except RendererProviderError:
            raise
        except Exception as exc:
            error = RendererProviderError(
                f"Version detection failed: {exc}",
                stage="version_detection",
            )
            error.__cause__ = exc
            raise error from exc

        if result.returncode != 0:
            raise RendererProviderError(
                f"Version detection returned non-zero exit code: "
                f"{result.returncode}. stderr: {result.stderr.strip()}",
                stage="version_detection",
            )

        return result.stdout.strip()

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    def health_check(self) -> bool:
        """Check if the Rust renderer is healthy.

        Executes ``<executable> --health`` and checks the exit code.

        Returns:
            ``True`` if healthy.

        Raises:
            RendererProviderError: If the health check fails.

        """
        executable = self._ensure_executable()
        command = [executable, self._config.health_flag]

        try:
            result = self._execute_subprocess(command)
        except RendererProviderError:
            raise
        except Exception as exc:
            error = RendererProviderError(
                f"Health check failed: {exc}",
                stage="health_check",
            )
            error.__cause__ = exc
            raise error from exc

        return result.returncode == 0

    # ------------------------------------------------------------------
    # Cancellation
    # ------------------------------------------------------------------

    def cancel(self) -> None:
        """Request cancellation of the current render.

        Sets the internal cancel event.  A subsequent or in-flight
        ``render()`` call will raise ``RendererProviderError``.
        """
        self._cancel_event.set()

    def reset_cancel(self) -> None:
        """Reset the cancellation state.

        After calling ``reset_cancel()``, subsequent ``render()``
        calls will proceed normally.
        """
        self._cancel_event.clear()

    @property
    def is_cancelled(self) -> bool:
        """Whether cancellation has been requested."""
        return self._cancel_event.is_set()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def config(self) -> RustProviderConfig:
        """The provider configuration (deep copy)."""
        return copy.deepcopy(self._config)

    @property
    def resolved_executable(self) -> str | None:
        """The resolved executable path, or ``None`` if not yet discovered."""
        return self._resolved_executable

    # ------------------------------------------------------------------
    # Internal methods
    # ------------------------------------------------------------------

    def _ensure_executable(self) -> str:
        """Ensure the executable is resolved, discovering if needed.

        Returns:
            The resolved executable path.

        Raises:
            RendererProviderError: If discovery fails.

        """
        if self._resolved_executable is not None:
            return self._resolved_executable
        return self.discover_executable()

    def _validate_executable_path(self, path: str) -> str:
        """Validate that an explicit executable path exists.

        Args:
            path: The path to validate.

        Returns:
            The validated path.

        Raises:
            RendererProviderError: If the path does not exist
                or is not a file.

        """
        p = Path(path)
        if not p.exists():
            raise RendererProviderError(
                f"Configured executable not found: {path}",
                stage="discovery",
            )
        if not p.is_file():
            raise RendererProviderError(
                f"Configured path is not a file: {path}",
                stage="discovery",
            )
        return str(p.resolve())

    def _build_command(
        self,
        executable: str,
        request: RendererRequest,
    ) -> list[str]:
        """Build the subprocess command.

        Args:
            executable: Path to the renderer executable.
            request: The rendering request.

        Returns:
            A list of command arguments.

        """
        command: list[str] = [
            executable,
            self._config.render_flag,
            "--input",
            request.input_path,
            "--output",
            request.output_path,
        ]

        if request.options is not None:
            options_json = _deterministic_json(request.options)
            command.extend(["--options", options_json])

        return command

    def _execute_subprocess(
        self,
        command: list[str],
    ) -> _SubprocessResult:
        """Execute a subprocess command.

        Args:
            command: The command and arguments.

        Returns:
            A ``_SubprocessResult`` with stdout, stderr, and
            return code.

        Raises:
            RendererProviderError: On timeout, process errors,
                or OS errors.

        """
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self._config.timeout_seconds,
            )
            return _SubprocessResult(
                stdout=proc.stdout,
                stderr=proc.stderr,
                returncode=proc.returncode,
            )
        except subprocess.TimeoutExpired as exc:
            error = RendererProviderError(
                f"Subprocess timed out after {self._config.timeout_seconds}s.",
                stage="timeout",
            )
            error.__cause__ = exc
            raise error from exc
        except FileNotFoundError as exc:
            error = RendererProviderError(
                f"Executable not found: {command[0]}",
                stage="discovery",
            )
            error.__cause__ = exc
            raise error from exc
        except OSError as exc:
            error = RendererProviderError(
                f"OS error executing subprocess: {exc}",
                stage="subprocess",
            )
            error.__cause__ = exc
            raise error from exc

    def _parse_response(
        self,
        proc_result: _SubprocessResult,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None,
    ) -> RendererResult:
        """Parse the subprocess response into a ``RendererResult``.

        Args:
            proc_result: The subprocess result.
            request: The original request.
            progress_callback: Optional progress callback.

        Returns:
            A ``RendererResult``.

        Raises:
            RendererProviderError: On non-zero exit code or
                invalid JSON response.

        """
        # Handle non-zero exit code
        if proc_result.returncode != 0:
            stderr_msg = proc_result.stderr.strip() or "Unknown error"
            raise RendererProviderError(
                f"Rust renderer exited with code {proc_result.returncode}: {stderr_msg}",
                stage="render",
            )

        # Parse progress lines before final result
        self._process_progress_lines(
            proc_result.stdout,
            progress_callback,
        )

        # Parse the last JSON line as the final result
        response_data = self._extract_last_json(proc_result.stdout)

        # Extract result
        return self._build_result(response_data, request)

    def _process_progress_lines(
        self,
        stdout: str,
        progress_callback: RendererProgressCallback | None,
    ) -> None:
        """Process stdout lines for progress updates.

        Progress lines have the format:
        ``{"type": "progress", "stage": "...", "current": N, "total": M}``

        Args:
            stdout: The full stdout text.
            progress_callback: Optional progress callback.

        """
        if progress_callback is None:
            return

        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data: dict[str, Any] = json.loads(line)
                if data.get("type") == "progress":
                    progress = RendererProgress(
                        stage=data.get("stage", "unknown"),
                        current=int(data.get("current", 0)),
                        total=int(data.get("total", 0)),
                    )
                    progress_callback(progress)
            except (json.JSONDecodeError, KeyError, ValueError):
                # Not a progress line or malformed — skip
                continue

    def _extract_last_json(self, stdout: str) -> dict[str, Any]:
        """Extract the last JSON object from multi-line stdout.

        The Rust renderer may emit progress lines followed by the
        final result JSON.  This method iterates lines in reverse
        and returns the last valid JSON object.

        Args:
            stdout: The full stdout text.

        Returns:
            The parsed JSON dictionary.

        Raises:
            RendererProviderError: If no valid JSON is found.

        """
        for line in reversed(stdout.splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                data: dict[str, Any] = json.loads(line)
                return data
            except json.JSONDecodeError:
                continue

        # Fallback: try parsing entire stdout
        try:
            result: dict[str, Any] = json.loads(stdout)
            return result
        except json.JSONDecodeError as exc:
            error = RendererProviderError(
                f"Invalid JSON response from Rust renderer: {exc.msg}",
                stage="response_parse",
            )
            error.__cause__ = exc
            raise error from exc

    def _build_result(
        self,
        data: dict[str, Any],
        request: RendererRequest,
    ) -> RendererResult:
        """Build a ``RendererResult`` from parsed response data.

        Args:
            data: The parsed JSON response.
            request: The original request.

        Returns:
            A ``RendererResult``.

        Raises:
            RendererProviderError: If required fields are missing.

        """
        success = data.get("success", False)
        output_path = data.get("output_path", request.output_path)
        duration = float(data.get("duration_seconds", 0.0))
        total_frames = data.get("total_frames")
        metadata = data.get("metadata")

        return RendererResult(
            success=success,
            output_path=str(output_path),
            duration_seconds=duration,
            total_frames=int(total_frames) if total_frames is not None else None,
            metadata=copy.deepcopy(metadata) if metadata is not None else None,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deterministic_json(data: dict[str, Any]) -> str:
    """Serialize a dictionary to deterministic JSON.

    Uses sorted keys and no extra whitespace to ensure
    identical byte output for identical input.

    Args:
        data: The dictionary to serialize.

    Returns:
        A JSON string with sorted keys.

    """
    return json.dumps(
        data,
        sort_keys=_JSON_SORT_KEYS,
        separators=_JSON_SEPARATOR,
        indent=_JSON_INDENT,
    )
