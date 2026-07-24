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
    RendererProcess.communicate()   [subprocess lifecycle]
      |
      v
    IpcClient.send_request()        [serialize + parse]
      |
      v
    Rust binary (--render)
      |
      v
    IpcSuccessResult | IpcErrorResult → RendererResult

Design:

    - The provider discovers and validates the Rust executable at
      construction time (or on first call if ``lazy_discovery``
      is enabled).
    - All IPC communication is delegated to ``RendererProcess`` and
      ``IpcClient`` — the provider never parses stdout, serialises
      JSON, or manages subprocess lifecycle directly.
    - Subprocess exceptions (``CalledProcessError``, ``OSError``,
      ``TimeoutExpired``, ``JSONDecodeError``) are translated into
      the Python exception hierarchy — never leaked.
    - Cancellation is supported via ``CancellationToken``.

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
import logging
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from docshort.renderer.exceptions import (
    RendererProviderError,
    RendererTimeoutError,
)
from docshort.renderer.ipc.client import IpcClient
from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcRequest,
    IpcRequestOptions,
    IpcSuccessResult,
)
from docshort.renderer.models import (
    RendererRequest,
    RendererResult,
)
from docshort.renderer.process.renderer_process import (
    CancellationToken,
    RendererProcess,
)
from docshort.renderer.process.timeout import TimeoutConfig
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
# Internal dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ValidateResult:
    """Result of a validation operation."""

    valid: bool
    message: str = ""


@dataclass(frozen=True)
class _InspectResult:
    """Result of an inspection operation."""

    metadata: dict[str, object]


# ---------------------------------------------------------------------------
# RustRendererProvider
# ---------------------------------------------------------------------------


class RustRendererProvider:
    """Subprocess-based ``RendererProvider`` for the Rust renderer.

    Communicates with the Rust renderer executable via subprocess
    stdin/stdout JSON protocol, delegating all IPC to
    ``RendererProcess`` and ``IpcClient``.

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
        self._cancellation: CancellationToken = CancellationToken()
        self._ipc_client: IpcClient = IpcClient()

    # ------------------------------------------------------------------
    # RendererProvider protocol
    # ------------------------------------------------------------------

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        """Render a documentary from the given request.

        Discovers the executable (if not already resolved), creates
        a ``RendererProcess``, delegates IPC to ``IpcClient``, and
        translates the result.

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
        if self._cancellation.is_cancelled:
            raise RendererProviderError(
                "Render cancelled before execution.",
                stage="cancellation",
            )

        # Ensure executable is resolved
        executable = self._ensure_executable()

        # Build command: flag only (no --input/--output — they go to stdin)
        command = self._build_command(executable)

        # Build IPC request from RendererRequest
        ipc_request = self._build_ipc_request(request)

        # Create process + timeout config
        timeout_config = TimeoutConfig(
            render_seconds=self._config.render_timeout_seconds,
        )

        process = RendererProcess(
            command=command,
            timeout_config=timeout_config,
            cancellation=self._cancellation,
        )

        try:
            process.start()
            ipc_result = self._ipc_client.send_request(
                process,
                ipc_request,
                progress_callback,
            )
        except RendererProviderError:
            raise
        except RendererTimeoutError:
            raise
        except Exception as exc:
            error = RendererProviderError(
                f"IPC communication failed: {exc}",
                stage="subprocess",
            )
            error.__cause__ = exc
            raise error from exc
        finally:
            self._safe_shutdown(process)

        return self._translate_result(ipc_result, request)

    # ------------------------------------------------------------------
    # Validate
    # ------------------------------------------------------------------

    def validate(
        self,
        request: RendererRequest,
    ) -> bool:
        """Validate a rendering request via the Rust renderer.

        Spawns the renderer with ``--validate`` flag and sends the
        request via stdin.  Returns ``True`` if validation passes.

        Args:
            request: The rendering request to validate.

        Returns:
            ``True`` if the request is valid.

        Raises:
            RendererProviderError: If validation fails or the
                subprocess cannot be executed.

        """
        if self._cancellation.is_cancelled:
            raise RendererProviderError(
                "Validate cancelled before execution.",
                stage="cancellation",
            )

        executable = self._ensure_executable()
        command = [executable, self._config.validate_flag]
        ipc_request = self._build_ipc_request(request)

        timeout_config = TimeoutConfig(
            render_seconds=self._config.render_timeout_seconds,
        )

        process = RendererProcess(
            command=command,
            timeout_config=timeout_config,
            cancellation=self._cancellation,
        )

        try:
            process.start()
            ipc_result = self._ipc_client.send_request(
                process,
                ipc_request,
            )
        except RendererProviderError:
            raise
        except RendererTimeoutError:
            raise
        except Exception as exc:
            error = RendererProviderError(
                f"Validate IPC failed: {exc}",
                stage="subprocess",
            )
            error.__cause__ = exc
            raise error from exc
        finally:
            self._safe_shutdown(process)

        return isinstance(ipc_result, IpcSuccessResult)

    # ------------------------------------------------------------------
    # Inspect
    # ------------------------------------------------------------------

    def inspect(
        self,
        request: RendererRequest,
    ) -> dict[str, object]:
        """Inspect a rendering request via the Rust renderer.

        Spawns the renderer with ``--inspect`` flag and sends the
        request via stdin.  Returns the metadata dict from the
        renderer response.

        Args:
            request: The rendering request to inspect.

        Returns:
            A dictionary of inspection metadata from the renderer.

        Raises:
            RendererProviderError: If inspection fails or the
                subprocess cannot be executed.

        """
        if self._cancellation.is_cancelled:
            raise RendererProviderError(
                "Inspect cancelled before execution.",
                stage="cancellation",
            )

        executable = self._ensure_executable()
        command = [executable, self._config.inspect_flag]
        ipc_request = self._build_ipc_request(request)

        timeout_config = TimeoutConfig(
            render_seconds=self._config.render_timeout_seconds,
        )

        process = RendererProcess(
            command=command,
            timeout_config=timeout_config,
            cancellation=self._cancellation,
        )

        try:
            process.start()
            ipc_result = self._ipc_client.send_request(
                process,
                ipc_request,
            )
        except RendererProviderError:
            raise
        except RendererTimeoutError:
            raise
        except Exception as exc:
            error = RendererProviderError(
                f"Inspect IPC failed: {exc}",
                stage="subprocess",
            )
            error.__cause__ = exc
            raise error from exc
        finally:
            self._safe_shutdown(process)

        if isinstance(ipc_result, IpcSuccessResult):
            return ipc_result.metadata or {}

        # Error result — return error info as metadata
        assert isinstance(ipc_result, IpcErrorResult)
        return {
            "error": True,
            "message": ipc_result.message,
            "stage": ipc_result.stage,
        }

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
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self._config.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            error = RendererProviderError(
                f"Version detection timed out after {self._config.timeout_seconds}s.",
                stage="timeout",
            )
            error.__cause__ = exc
            raise error from exc
        except FileNotFoundError as exc:
            error = RendererProviderError(
                f"Executable not found: {executable}",
                stage="discovery",
            )
            error.__cause__ = exc
            raise error from exc
        except OSError as exc:
            error = RendererProviderError(
                f"OS error during version detection: {exc}",
                stage="subprocess",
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
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self._config.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            error = RendererProviderError(
                f"Health check timed out after {self._config.timeout_seconds}s.",
                stage="timeout",
            )
            error.__cause__ = exc
            raise error from exc
        except FileNotFoundError as exc:
            error = RendererProviderError(
                f"Executable not found: {executable}",
                stage="discovery",
            )
            error.__cause__ = exc
            raise error from exc
        except OSError as exc:
            error = RendererProviderError(
                f"OS error during health check: {exc}",
                stage="subprocess",
            )
            error.__cause__ = exc
            raise error from exc

        return result.returncode == 0

    # ------------------------------------------------------------------
    # Cancellation
    # ------------------------------------------------------------------

    def cancel(self) -> None:
        """Request cancellation of the current render.

        Sets the internal cancellation token.  A subsequent or
        in-flight ``render()`` call will raise
        ``RendererProviderError``.
        """
        self._cancellation.cancel()

    def reset_cancel(self) -> None:
        """Reset the cancellation state.

        After calling ``reset_cancel()``, subsequent ``render()``
        calls will proceed normally.
        """
        self._cancellation.reset()

    @property
    def is_cancelled(self) -> bool:
        """Whether cancellation has been requested."""
        return self._cancellation.is_cancelled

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

    @property
    def is_healthy(self) -> bool:
        """Whether the renderer executable is discoverable and valid.

        Does not spawn a subprocess — only checks file existence.
        """
        try:
            self._ensure_executable()
            return True
        except RendererProviderError:
            return False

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
    ) -> list[str]:
        """Build the subprocess command for IPC.

        The Rust binary reads the request from stdin, NOT from CLI
        args.  So the command is simply the executable + render flag.

        Args:
            executable: Path to the renderer executable.

        Returns:
            A list of command arguments.

        """
        return [executable, self._config.render_flag]

    def _build_ipc_request(
        self,
        request: RendererRequest,
    ) -> IpcRequest:
        """Convert a ``RendererRequest`` to an ``IpcRequest``.

        Maps the generic ``options`` dict to typed
        ``IpcRequestOptions``, extracting known fields.

        Args:
            request: The renderer request.

        Returns:
            A typed ``IpcRequest`` for the IPC layer.

        """
        ipc_options: IpcRequestOptions | None = None
        if request.options is not None:
            ipc_options = IpcRequestOptions(
                fps=request.options.get("fps"),
                resolution_width=request.options.get("resolution_width"),
                resolution_height=request.options.get("resolution_height"),
                video_codec=request.options.get("video_codec"),
                audio_codec=request.options.get("audio_codec"),
                quality=request.options.get("quality"),
                threads=request.options.get("threads"),
            )

        return IpcRequest(
            input_path=request.input_path,
            output_path=request.output_path,
            options=ipc_options,
        )

    def _translate_result(
        self,
        ipc_result: IpcSuccessResult | IpcErrorResult,
        request: RendererRequest,
    ) -> RendererResult:
        """Translate an IPC result to a ``RendererResult``.

        Args:
            ipc_result: The parsed IPC result.
            request: The original request (for fallback output_path).

        Returns:
            A ``RendererResult``.

        """
        if isinstance(ipc_result, IpcSuccessResult):
            metadata = dict(ipc_result.metadata) if ipc_result.metadata is not None else None
            return RendererResult(
                success=True,
                output_path=ipc_result.output_path,
                duration_seconds=ipc_result.duration_seconds,
                total_frames=ipc_result.total_frames,
                metadata=metadata,
            )

        # IpcErrorResult
        assert isinstance(ipc_result, IpcErrorResult)
        return RendererResult(
            success=False,
            output_path=request.output_path,
            duration_seconds=0.0,
            total_frames=None,
            metadata={
                "error_message": ipc_result.message,
                "error_stage": ipc_result.stage,
                "error_cause": ipc_result.cause,
            },
        )

    def _safe_shutdown(self, process: RendererProcess) -> None:
        """Safely shut down a renderer process, ignoring errors.

        Args:
            process: The process to shut down.

        """
        try:
            process.shutdown()
        except Exception:
            logger.debug("Error during process shutdown", exc_info=True)
