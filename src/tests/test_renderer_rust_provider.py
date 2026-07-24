"""Tests for M3.2 refactored Rust Renderer subprocess provider.

This test file covers the refactored ``RustRendererProvider`` — the
subprocess-based ``RendererProvider`` that communicates with the
Rust renderer via stdin/stdout JSON.

The provider was refactored in M3.2 to:

1. Delegate all IPC to ``RendererProcess`` + ``IpcClient``
2. Fix the ``--input``/``--output`` bug: command is now
   ``[exe, --render]`` only, request JSON goes via stdin
3. Add ``validate()``, ``inspect()``, and ``is_healthy`` property
4. Use ``CancellationToken`` instead of ``threading.Event``
5. Remove ``_deterministic_json()`` (now in ``ipc/serializer.py``)

All subprocess calls are mocked.  No Rust binary is required.

Sections:
    1.  Constructor
    2.  RustProviderConfig
    3.  Executable discovery
    4.  Executable validation
    5.  Version detection
    6.  Health check
    7.  Render — successful
    8.  Render — IPC errors
    9.  Error result translation
    10. Render — timeout
    11. Render — cancellation
    12. Command construction — bug fix
    13. IPC request building
    14. Deep copy
    15. Object immutability
    16. Architecture compliance
    17. Public API surface
    18. Forbidden imports
    19. No mutable globals
    20. No TODO/FIXME/HACK
    21. Module docstring
    22. Provider protocol compliance
    23. is_healthy property
    24. Validate method
    25. Inspect method
    26. Repeated calls
    27. Thread safety
    28. Edge cases
"""

from __future__ import annotations

import ast
import inspect as stdlib_inspect
import pathlib
import threading
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.renderer.exceptions import (
    RendererProviderError,
    RendererTimeoutError,
)
from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcRequest,
    IpcRequestOptions,
    IpcSuccessResult,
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
from docshort.renderer.provider import (
    RendererProvider,
)
from docshort.renderer.providers import (
    RustProviderConfig,
    RustRendererProvider,
)
from docshort.renderer.providers.base import (
    DEFAULT_EXECUTABLE_NAME,
    DEFAULT_HEALTH_FLAG,
    DEFAULT_RENDER_FLAG,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_VERSION_FLAG,
)

# ---------------------------------------------------------------------------
# Module-level constant (not a ClassVar) to avoid issues
# ---------------------------------------------------------------------------

MODULE_PATH = str(
    pathlib.Path(__file__).resolve().parent.parent
    / "docshort"
    / "renderer"
    / "providers"
    / "rust_provider.py"
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_request(
    input_path: str = "/tmp/test.aitl.json",
    output_path: str = "/tmp/test.mp4",
    **kwargs: Any,
) -> RendererRequest:
    """Create a RendererRequest with defaults."""
    return RendererRequest(
        input_path=input_path,
        output_path=output_path,
        **kwargs,
    )


def _make_ipc_success(
    output_path: str = "/tmp/test.mp4",
    duration: float = 1.5,
    total_frames: int = 36,
    metadata: dict[str, Any] | None = None,
) -> IpcSuccessResult:
    """Build a successful IPC result."""
    return IpcSuccessResult(
        success=True,
        output_path=output_path,
        duration_seconds=duration,
        total_frames=total_frames,
        metadata=metadata,
    )


def _make_ipc_error(
    message: str = "render failed",
    stage: str = "render",
    cause: str | None = None,
) -> IpcErrorResult:
    """Build an error IPC result."""
    return IpcErrorResult(
        success=False,
        message=message,
        stage=stage,
        cause=cause,
    )


def _mock_subprocess_run(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
) -> MagicMock:
    """Create a mock for subprocess.run."""
    mock_proc = MagicMock()
    mock_proc.stdout = stdout
    mock_proc.stderr = stderr
    mock_proc.returncode = returncode
    return mock_proc


def _setup_render_mocks(
    mock_which: MagicMock,
    mock_rp_cls: MagicMock,
    mock_ipc_cls: MagicMock,
    *,
    executable: str = "/usr/bin/docshort-renderer",
    ipc_result: IpcSuccessResult | IpcErrorResult | None = None,
) -> tuple[MagicMock, MagicMock]:
    """Set up common render mocks and return (mock_process, mock_ipc)."""
    mock_which.return_value = executable

    mock_process = MagicMock(spec=RendererProcess)
    mock_rp_cls.return_value = mock_process

    mock_ipc = MagicMock()
    if ipc_result is None:
        ipc_result = _make_ipc_success()
    mock_ipc.send_request.return_value = ipc_result
    mock_ipc_cls.return_value = mock_ipc

    return mock_process, mock_ipc


# ===========================================================================
# 1. Constructor
# ===========================================================================


class TestConstructor:
    """Tests for RustRendererProvider.__init__."""

    def test_default_constructor(self) -> None:
        """Should accept no arguments."""
        provider = RustRendererProvider()
        assert provider is not None

    def test_constructor_with_config(self) -> None:
        """Should accept a RustProviderConfig."""
        config = RustProviderConfig(timeout_seconds=100.0)
        provider = RustRendererProvider(config=config)
        assert provider.config.timeout_seconds == 100.0

    def test_constructor_stores_config(self) -> None:
        """Should store the provided config."""
        config = RustProviderConfig(timeout_seconds=42.0)
        provider = RustRendererProvider(config=config)
        assert provider.config.timeout_seconds == 42.0

    def test_constructor_default_config(self) -> None:
        """Should use default config when None."""
        provider = RustRendererProvider(config=None)
        assert provider.config.timeout_seconds == DEFAULT_TIMEOUT_SECONDS

    def test_constructor_no_resolved_executable(self) -> None:
        """Should start with unresolved executable."""
        provider = RustRendererProvider()
        assert provider.resolved_executable is None

    def test_constructor_not_discovered(self) -> None:
        """Should start in undiscovered state."""
        provider = RustRendererProvider()
        assert provider._discovered is False

    def test_constructor_not_cancelled(self) -> None:
        """Should start in non-cancelled state."""
        provider = RustRendererProvider()
        assert provider.is_cancelled is False

    def test_constructor_creates_cancellation_token(self) -> None:
        """Should create a CancellationToken."""
        provider = RustRendererProvider()
        assert isinstance(provider._cancellation, CancellationToken)

    def test_constructor_creates_ipc_client(self) -> None:
        """Should create an IpcClient."""
        provider = RustRendererProvider()
        assert provider._ipc_client is not None
        from docshort.renderer.ipc.client import IpcClient

        assert isinstance(provider._ipc_client, IpcClient)

    def test_constructor_independent_instances(self) -> None:
        """Multiple instances should be independent."""
        p1 = RustRendererProvider(
            config=RustProviderConfig(timeout_seconds=10.0),
        )
        p2 = RustRendererProvider(
            config=RustProviderConfig(timeout_seconds=20.0),
        )
        assert p1.config.timeout_seconds == 10.0
        assert p2.config.timeout_seconds == 20.0
        assert p1._cancellation is not p2._cancellation
        assert p1._ipc_client is not p2._ipc_client


# ===========================================================================
# 2. RustProviderConfig
# ===========================================================================


class TestRustProviderConfig:
    """Tests for RustProviderConfig."""

    def test_default_values(self) -> None:
        """Should have correct defaults."""
        config = RustProviderConfig()
        assert config.executable_path is None
        assert config.timeout_seconds == DEFAULT_TIMEOUT_SECONDS
        assert config.search_paths == ()
        assert config.version_flag == DEFAULT_VERSION_FLAG
        assert config.health_flag == DEFAULT_HEALTH_FLAG
        assert config.render_flag == DEFAULT_RENDER_FLAG
        assert config.validate_flag == "--validate"
        assert config.inspect_flag == "--inspect"
        assert config.verbose is False
        assert config.trace is False
        assert config.max_recovery_attempts == 2

    def test_custom_values(self) -> None:
        """Should accept custom values."""
        config = RustProviderConfig(
            executable_path="/usr/bin/renderer",
            timeout_seconds=30.0,
            render_timeout_seconds=900.0,
            search_paths=(pathlib.Path("/opt"),),
            version_flag="-V",
            health_flag="-H",
            render_flag="-R",
            verbose=True,
            trace=True,
            max_recovery_attempts=5,
        )
        assert config.executable_path == "/usr/bin/renderer"
        assert config.timeout_seconds == 30.0
        assert config.render_timeout_seconds == 900.0
        assert config.search_paths == (pathlib.Path("/opt"),)
        assert config.version_flag == "-V"
        assert config.health_flag == "-H"
        assert config.render_flag == "-R"
        assert config.verbose is True
        assert config.trace is True
        assert config.max_recovery_attempts == 5

    def test_frozen(self) -> None:
        """Should be frozen (immutable)."""
        config = RustProviderConfig()
        with pytest.raises(AttributeError):
            config.timeout_seconds = 999  # type: ignore[misc]

    def test_timeout_zero_raises(self) -> None:
        """Should raise ValueError for timeout <= 0."""
        with pytest.raises(ValueError, match="timeout_seconds"):
            RustProviderConfig(timeout_seconds=0.0)

    def test_timeout_negative_raises(self) -> None:
        """Should raise ValueError for negative timeout."""
        with pytest.raises(ValueError, match="timeout_seconds"):
            RustProviderConfig(timeout_seconds=-1.0)

    def test_timeout_positive_ok(self) -> None:
        """Should accept positive timeout."""
        config = RustProviderConfig(timeout_seconds=0.1)
        assert config.timeout_seconds == 0.1

    def test_render_timeout_zero_raises(self) -> None:
        """Should raise ValueError for render_timeout_seconds <= 0."""
        with pytest.raises(ValueError, match="render_timeout_seconds"):
            RustProviderConfig(render_timeout_seconds=0.0)

    def test_max_recovery_negative_raises(self) -> None:
        """Should raise ValueError for negative max_recovery_attempts."""
        with pytest.raises(ValueError, match="max_recovery_attempts"):
            RustProviderConfig(max_recovery_attempts=-1)

    def test_to_dict_basic(self) -> None:
        """Should serialize basic fields."""
        config = RustProviderConfig()
        d = config.to_dict()
        assert d["timeout_seconds"] == DEFAULT_TIMEOUT_SECONDS
        assert d["version_flag"] == DEFAULT_VERSION_FLAG
        assert d["health_flag"] == DEFAULT_HEALTH_FLAG
        assert d["render_flag"] == DEFAULT_RENDER_FLAG
        assert d["validate_flag"] == "--validate"
        assert d["inspect_flag"] == "--inspect"
        assert d["verbose"] is False
        assert d["trace"] is False
        assert d["max_recovery_attempts"] == 2

    def test_to_dict_deterministic(self) -> None:
        """to_dict() should produce identical output for same input."""
        config = RustProviderConfig(timeout_seconds=5.0)
        d1 = config.to_dict()
        d2 = config.to_dict()
        assert d1 == d2


# ===========================================================================
# 3. Executable Discovery
# ===========================================================================


class TestExecutableDiscovery:
    """Tests for executable discovery."""

    def test_discover_explicit_path(self) -> None:
        """Should use explicit executable_path."""
        with patch(
            "docshort.renderer.providers.rust_provider.Path",
        ) as mock_path_cls:
            mock_path = MagicMock()
            mock_path.exists.return_value = True
            mock_path.is_file.return_value = True
            mock_path.resolve.return_value = mock_path
            mock_path.__str__ = lambda s: "/explicit/path"
            mock_path_cls.return_value = mock_path

            config = RustProviderConfig(
                executable_path="/explicit/path",
            )
            provider = RustRendererProvider(config=config)
            result = provider.discover_executable()
            assert result is not None

    def test_discover_searches_path(self) -> None:
        """Should search system PATH when no explicit path."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            result = provider.discover_executable()

            assert result == "/usr/bin/docshort-renderer"
            mock_which.assert_called_once_with(DEFAULT_EXECUTABLE_NAME)

    def test_discover_not_found_raises(self) -> None:
        """Should raise RendererProviderError when not found."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = None

            provider = RustRendererProvider()
            with pytest.raises(
                RendererProviderError,
                match="not found",
            ):
                provider.discover_executable()

    def test_discover_caches_result(self) -> None:
        """Should cache the discovered executable."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            result1 = provider.discover_executable()
            result2 = provider.discover_executable()

            assert result1 == result2
            assert mock_which.call_count == 1

    def test_discover_sets_resolved_executable(self) -> None:
        """Should set resolved_executable property."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            provider.discover_executable()

            assert provider.resolved_executable == "/usr/bin/docshort-renderer"

    def test_discover_sets_discovered_flag(self) -> None:
        """Should set _discovered flag."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            provider.discover_executable()

            assert provider._discovered is True

    def test_discover_search_paths(self) -> None:
        """Should search in configured search_paths."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = None

            real_is_file = pathlib.Path.is_file
            real_exists = pathlib.Path.exists

            def patched_is_file(self_p: pathlib.Path) -> bool:
                if (
                    str(self_p)
                    .replace("\\", "/")
                    .endswith(DEFAULT_EXECUTABLE_NAME)
                ):
                    return True
                return real_is_file(self_p)

            def patched_exists(self_p: pathlib.Path) -> bool:
                if (
                    str(self_p)
                    .replace("\\", "/")
                    .endswith(DEFAULT_EXECUTABLE_NAME)
                ):
                    return True
                return real_exists(self_p)

            def patched_resolve(self_p: pathlib.Path) -> pathlib.Path:
                return self_p

            with (
                patch.object(pathlib.Path, "is_file", patched_is_file),
                patch.object(pathlib.Path, "exists", patched_exists),
                patch.object(pathlib.Path, "resolve", patched_resolve),
            ):
                config = RustProviderConfig(
                    search_paths=(pathlib.Path("/opt"),),
                )
                provider = RustRendererProvider(config=config)
                result = provider.discover_executable()
                assert result is not None


# ===========================================================================
# 4. Executable Validation
# ===========================================================================


class TestExecutableValidation:
    """Tests for executable validation."""

    def test_validate_after_discovery(self) -> None:
        """Should validate after successful discovery."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            provider.discover_executable()

            with patch(
                "docshort.renderer.providers.rust_provider.Path",
            ) as mock_path_cls:
                mock_path = MagicMock()
                mock_path.exists.return_value = True
                mock_path.is_file.return_value = True
                mock_path_cls.return_value = mock_path

                assert provider.validate_executable() is True

    def test_validate_missing_file(self) -> None:
        """Should raise for missing executable."""
        with patch(
            "docshort.renderer.providers.rust_provider.Path",
        ) as mock_path_cls:
            mock_path = MagicMock()
            mock_path.exists.return_value = False
            mock_path_cls.return_value = mock_path

            config = RustProviderConfig(
                executable_path="/nonexistent/path",
            )
            provider = RustRendererProvider(config=config)

            with pytest.raises(
                RendererProviderError,
                match="not found",
            ):
                provider.discover_executable()

    def test_validate_not_a_file(self) -> None:
        """Should raise when path is not a file."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            provider.discover_executable()

            with patch(
                "docshort.renderer.providers.rust_provider.Path",
            ) as mock_path_cls:
                mock_path = MagicMock()
                mock_path.exists.return_value = True
                mock_path.is_file.return_value = False
                mock_path_cls.return_value = mock_path

                with pytest.raises(
                    RendererProviderError,
                    match="not a file",
                ):
                    provider.validate_executable()


# ===========================================================================
# 5. Version Detection
# ===========================================================================


class TestVersionDetection:
    """Tests for version detection."""

    def test_detect_version_success(self) -> None:
        """Should detect version from subprocess."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            mock_result = _mock_subprocess_run(
                stdout="1.0.0\n",
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                version = provider.detect_version()
                assert version == "1.0.0"

    def test_detect_version_error(self) -> None:
        """Should raise RendererProviderError on failure."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            mock_result = _mock_subprocess_run(
                stdout="",
                stderr="error",
                returncode=1,
            )

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    return_value=mock_result,
                ),
                pytest.raises(
                    RendererProviderError,
                    match="non-zero",
                ),
            ):
                provider.detect_version()

    def test_detect_version_timeout(self) -> None:
        """Should raise RendererProviderError on timeout."""
        import subprocess as sp_mod

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=sp_mod.TimeoutExpired("cmd", 1.0),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="timed out",
                ),
            ):
                provider.detect_version()

    def test_detect_version_os_error(self) -> None:
        """Should raise RendererProviderError on OS error."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=OSError("fail"),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="OS error",
                ),
            ):
                provider.detect_version()


# ===========================================================================
# 6. Health Check
# ===========================================================================


class TestHealthCheck:
    """Tests for health check."""

    def test_health_check_success(self) -> None:
        """Should return True on healthy state."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            mock_result = _mock_subprocess_run(
                stdout="ok",
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                assert provider.health_check() is True

    def test_health_check_failure(self) -> None:
        """Should return False on non-zero exit."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            mock_result = _mock_subprocess_run(
                stdout="",
                stderr="unhealthy",
                returncode=1,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                assert provider.health_check() is False

    def test_health_check_timeout(self) -> None:
        """Should raise RendererProviderError on timeout."""
        import subprocess as sp_mod

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=sp_mod.TimeoutExpired("cmd", 1.0),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="timed out",
                ),
            ):
                provider.health_check()

    def test_health_check_os_error(self) -> None:
        """Should raise RendererProviderError on OS error."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=OSError("fail"),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="OS error",
                ),
            ):
                provider.health_check()


# ===========================================================================
# 7. Render — Successful
# ===========================================================================


class TestRenderSuccessful:
    """Tests for successful render execution."""

    def _render_with_mocks(
        self,
        *,
        request: RendererRequest | None = None,
        ipc_result: IpcSuccessResult | None = None,
        progress_callback: Any = None,
    ) -> tuple[RendererResult, MagicMock, MagicMock]:
        """Helper to run a render with mocks, returning (result, process, ipc)."""
        if request is None:
            request = _make_request()
        if ipc_result is None:
            ipc_result = _make_ipc_success()

        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_result,
            )
            provider = RustRendererProvider()
            result = provider.render(request, progress_callback=progress_callback)
            return result, mock_process, mock_ipc

    def test_returns_renderer_result(self) -> None:
        """Should return a RendererResult."""
        result, _, _ = self._render_with_mocks()
        assert isinstance(result, RendererResult)

    def test_success_flag(self) -> None:
        """Should set success=True on successful render."""
        result, _, _ = self._render_with_mocks()
        assert result.success is True

    def test_output_path(self) -> None:
        """Should include output path from IPC result."""
        ipc = _make_ipc_success(output_path="/custom/output.mp4")
        result, _, _ = self._render_with_mocks(ipc_result=ipc)
        assert result.output_path == "/custom/output.mp4"

    def test_total_frames(self) -> None:
        """Should include total_frames from IPC result."""
        ipc = _make_ipc_success(total_frames=500)
        result, _, _ = self._render_with_mocks(ipc_result=ipc)
        assert result.total_frames == 500

    def test_duration(self) -> None:
        """Should include duration from IPC result."""
        ipc = _make_ipc_success(duration=2.5)
        result, _, _ = self._render_with_mocks(ipc_result=ipc)
        assert result.duration_seconds == 2.5

    def test_with_metadata(self) -> None:
        """Should include metadata from IPC result."""
        ipc = _make_ipc_success(
            metadata={"renderer": "rust", "version": "1.0"},
        )
        result, _, _ = self._render_with_mocks(ipc_result=ipc)
        assert result.metadata is not None
        assert result.metadata["renderer"] == "rust"
        assert result.metadata["version"] == "1.0"

    def test_creates_process_with_correct_command(self) -> None:
        """Should create RendererProcess with [exe, --render] command."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.render(_make_request())

            call_kwargs = mock_rp_cls.call_args
            command = call_kwargs.kwargs.get("command") or call_kwargs[1].get("command")
            assert command == ["/usr/bin/docshort-renderer", "--render"]

    def test_builds_ipc_request(self) -> None:
        """Should build IpcRequest from RendererRequest."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            request = _make_request(
                input_path="/in.aitl",
                output_path="/out.mp4",
            )
            provider.render(request)

            ipc_request = mock_ipc.send_request.call_args[0][1]
            assert isinstance(ipc_request, IpcRequest)
            assert ipc_request.input_path == "/in.aitl"
            assert ipc_request.output_path == "/out.mp4"

    def test_calls_start_and_shutdown(self) -> None:
        """Should call process.start() and process.shutdown()."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.render(_make_request())

            mock_process.start.assert_called_once()
            mock_process.shutdown.assert_called_once()

    def test_passes_progress_callback(self) -> None:
        """Should pass progress_callback to ipc_client.send_request."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            callback = MagicMock()
            provider.render(_make_request(), progress_callback=callback)

            _, kwargs = mock_ipc.send_request.call_args
            assert kwargs.get("progress_callback") is callback or mock_ipc.send_request.call_args[0][2] is callback


# ===========================================================================
# 8. Render — IPC Errors
# ===========================================================================


class TestRenderIPCErrors:
    """Tests for IPC error handling."""

    def test_ipc_error_result_returns_failure(self) -> None:
        """IpcErrorResult should return RendererResult with success=False."""
        ipc_err = _make_ipc_error(message="render failed", stage="render")
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.render(_make_request())
            assert result.success is False

    def test_preserves_request_output_path(self) -> None:
        """Error result should use request output_path."""
        ipc_err = _make_ipc_error(message="fail", stage="render")
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.render(
                _make_request(output_path="/expected.mp4"),
            )
            assert result.output_path == "/expected.mp4"

    def test_error_has_cause_in_metadata(self) -> None:
        """Error result metadata should include error_cause."""
        ipc_err = _make_ipc_error(
            message="fail",
            stage="render",
            cause="disk full",
        )
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.render(_make_request())
            assert result.metadata is not None
            assert result.metadata["error_cause"] == "disk full"

    def test_communication_exception_translated(self) -> None:
        """Generic exception should be translated to RendererProviderError."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            mock_process = MagicMock(spec=RendererProcess)
            mock_rp_cls.return_value = mock_process

            mock_ipc = MagicMock()
            mock_ipc.send_request.side_effect = RendererProviderError(
                "IPC communication failed: something broke",
                stage="subprocess",
            )
            mock_ipc_cls.return_value = mock_ipc

            provider = RustRendererProvider()
            with pytest.raises(RendererProviderError):
                provider.render(_make_request())

    def test_provider_error_not_wrapped(self) -> None:
        """RendererProviderError should propagate as-is."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            mock_process = MagicMock(spec=RendererProcess)
            mock_rp_cls.return_value = mock_process

            original = RendererProviderError("direct error", stage="test")
            mock_ipc = MagicMock()
            mock_ipc.send_request.side_effect = original
            mock_ipc_cls.return_value = mock_ipc

            provider = RustRendererProvider()
            with pytest.raises(RendererProviderError) as exc_info:
                provider.render(_make_request())
            assert exc_info.value is original

    def test_shutdown_always_called(self) -> None:
        """process.shutdown() should always be called, even on error."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            mock_process = MagicMock(spec=RendererProcess)
            mock_rp_cls.return_value = mock_process

            mock_ipc = MagicMock()
            mock_ipc.send_request.side_effect = Exception("boom")
            mock_ipc_cls.return_value = mock_ipc

            provider = RustRendererProvider()
            with pytest.raises(RendererProviderError):
                provider.render(_make_request())

            mock_process.shutdown.assert_called_once()


# ===========================================================================
# 9. Error Result Translation
# ===========================================================================


class TestErrorResultTranslation:
    """Tests for error result translation."""

    def test_zero_duration(self) -> None:
        """Error result should have zero duration."""
        ipc_err = _make_ipc_error()
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.render(_make_request())
            assert result.duration_seconds == 0.0

    def test_none_total_frames(self) -> None:
        """Error result should have None total_frames."""
        ipc_err = _make_ipc_error()
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.render(_make_request())
            assert result.total_frames is None

    def test_all_metadata_fields(self) -> None:
        """Error result metadata should contain all expected fields."""
        ipc_err = _make_ipc_error(
            message="oops",
            stage="encoding",
            cause="corrupt",
        )
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.render(_make_request())
            assert result.metadata is not None
            assert result.metadata["error_message"] == "oops"
            assert result.metadata["error_stage"] == "encoding"
            assert result.metadata["error_cause"] == "corrupt"


# ===========================================================================
# 10. Render — Timeout
# ===========================================================================


class TestRenderTimeout:
    """Tests for subprocess timeout handling."""

    def test_timeout_error_propagates(self) -> None:
        """RendererTimeoutError should propagate as-is."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            mock_process = MagicMock(spec=RendererProcess)
            mock_rp_cls.return_value = mock_process

            mock_ipc = MagicMock()
            mock_ipc.send_request.side_effect = RendererTimeoutError(
                "timed out",
                stage="timeout",
            )
            mock_ipc_cls.return_value = mock_ipc

            provider = RustRendererProvider()
            with pytest.raises(RendererTimeoutError, match="timed out"):
                provider.render(_make_request())


# ===========================================================================
# 11. Render — Cancellation
# ===========================================================================


class TestRenderCancellation:
    """Tests for cancellation support."""

    def test_cancel_sets_event(self) -> None:
        """cancel() should set the cancellation token."""
        provider = RustRendererProvider()
        provider.cancel()
        assert provider.is_cancelled is True

    def test_cancel_prevents_render(self) -> None:
        """Cancelled provider should raise on render()."""
        provider = RustRendererProvider()
        provider.cancel()
        request = _make_request()

        with pytest.raises(
            RendererProviderError,
            match="cancelled",
        ):
            provider.render(request)

    def test_reset_cancel(self) -> None:
        """reset_cancel() should clear the cancellation state."""
        provider = RustRendererProvider()
        provider.cancel()
        provider.reset_cancel()
        assert provider.is_cancelled is False

    def test_is_cancelled_property(self) -> None:
        """is_cancelled should reflect cancellation state."""
        provider = RustRendererProvider()
        assert provider.is_cancelled is False
        provider.cancel()
        assert provider.is_cancelled is True
        provider.reset_cancel()
        assert provider.is_cancelled is False

    def test_cancel_error_has_stage(self) -> None:
        """Cancellation error should have stage='cancellation'."""
        provider = RustRendererProvider()
        provider.cancel()
        request = _make_request()

        with pytest.raises(RendererProviderError) as exc_info:
            provider.render(request)
        assert exc_info.value.stage == "cancellation"

    def test_cancel_prevents_validate(self) -> None:
        """Cancelled provider should raise on validate()."""
        provider = RustRendererProvider()
        provider.cancel()

        with pytest.raises(
            RendererProviderError,
            match="cancelled",
        ):
            provider.validate(_make_request())

    def test_cancel_prevents_inspect(self) -> None:
        """Cancelled provider should raise on inspect()."""
        provider = RustRendererProvider()
        provider.cancel()

        with pytest.raises(
            RendererProviderError,
            match="cancelled",
        ):
            provider.inspect(_make_request())


# ===========================================================================
# 12. Command Construction — Bug Fix
# ===========================================================================


class TestCommandConstruction:
    """Tests for subprocess command construction (M3.2 bug fix)."""

    def test_no_input_output_flags(self) -> None:
        """Command must NOT contain --input or --output flags."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.render(
                _make_request(input_path="/in.aitl", output_path="/out.mp4"),
            )

            call_kwargs = mock_rp_cls.call_args
            command = call_kwargs.kwargs.get("command") or call_kwargs[1].get("command")
            assert "--input" not in command
            assert "--output" not in command
            assert "/in.aitl" not in command
            assert "/out.mp4" not in command

    def test_only_executable_and_flag(self) -> None:
        """Command should contain only the executable and render flag."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.render(_make_request())

            call_kwargs = mock_rp_cls.call_args
            command = call_kwargs.kwargs.get("command") or call_kwargs[1].get("command")
            assert command == ["/usr/bin/docshort-renderer", "--render"]

    def test_uses_config_render_flag(self) -> None:
        """Should use the configured render flag."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            config = RustProviderConfig(render_flag="--do-render")
            provider = RustRendererProvider(config=config)
            provider.render(_make_request())

            call_kwargs = mock_rp_cls.call_args
            command = call_kwargs.kwargs.get("command") or call_kwargs[1].get("command")
            assert command == ["/usr/bin/docshort-renderer", "--do-render"]


# ===========================================================================
# 13. IPC Request Building
# ===========================================================================


class TestIPCRequestBuilding:
    """Tests for IPC request building."""

    def test_basic_request(self) -> None:
        """Should map input_path and output_path."""
        provider = RustRendererProvider()
        request = _make_request(
            input_path="/in.aitl",
            output_path="/out.mp4",
        )
        ipc_request = provider._build_ipc_request(request)
        assert isinstance(ipc_request, IpcRequest)
        assert ipc_request.input_path == "/in.aitl"
        assert ipc_request.output_path == "/out.mp4"
        assert ipc_request.options is None

    def test_with_options(self) -> None:
        """Should map options to IpcRequestOptions."""
        provider = RustRendererProvider()
        request = _make_request(
            options={"fps": 30, "video_codec": "h264"},
        )
        ipc_request = provider._build_ipc_request(request)
        assert ipc_request.options is not None
        assert isinstance(ipc_request.options, IpcRequestOptions)
        assert ipc_request.options.fps == 30
        assert ipc_request.options.video_codec == "h264"

    def test_partial_options(self) -> None:
        """Should handle partial options dict."""
        provider = RustRendererProvider()
        request = _make_request(
            options={"threads": 4},
        )
        ipc_request = provider._build_ipc_request(request)
        assert ipc_request.options is not None
        assert ipc_request.options.threads == 4
        assert ipc_request.options.fps is None
        assert ipc_request.options.resolution_width is None


# ===========================================================================
# 14. Deep Copy
# ===========================================================================


class TestDeepCopy:
    """Tests for deep copy guarantees."""

    def test_config_returns_deep_copy(self) -> None:
        """Config property should return a deep copy."""
        config = RustProviderConfig(timeout_seconds=42.0)
        provider = RustRendererProvider(config=config)

        c1 = provider.config
        c2 = provider.config

        assert c1 is not c2
        assert c1 == c2

    def test_result_metadata_deep_copy(self) -> None:
        """Result metadata should be deep-copied from IPC result."""
        metadata = {"key": "value", "nested": {"a": 1}}
        ipc = _make_ipc_success(metadata=metadata)
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc,
            )
            provider = RustRendererProvider()
            result = provider.render(_make_request())

            assert result.metadata is not None
            assert result.metadata["key"] == "value"
            result.metadata["new_key"] = "new_val"
            assert "new_key" not in metadata


# ===========================================================================
# 15. Object Immutability
# ===========================================================================


class TestObjectImmutability:
    """Tests for immutability guarantees."""

    def test_config_is_frozen(self) -> None:
        """RustProviderConfig should be frozen."""
        config = RustProviderConfig()
        with pytest.raises(AttributeError):
            config.timeout_seconds = 999  # type: ignore[misc]

    def test_resolved_executable_read_only(self) -> None:
        """resolved_executable should be read-only property."""
        provider = RustRendererProvider()
        with pytest.raises(AttributeError):
            provider.resolved_executable = "/fake"  # type: ignore[misc]


# ===========================================================================
# 16. Architecture Compliance
# ===========================================================================


class TestArchitectureCompliance:
    """Tests for architecture compliance."""

    def test_no_ai_director_imports(self) -> None:
        """Should not import AI Director."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "AIDirector" not in source
        assert "from docshort.director" not in source

    def test_no_workflow_imports(self) -> None:
        """Should not import Workflow Engine."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "WorkflowEngine" not in source
        assert "from docshort.workflow" not in source

    def test_no_cache_imports(self) -> None:
        """Should not import Cache module."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.cache" not in source

    def test_no_template_imports(self) -> None:
        """Should not import Template Manager."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.templates" not in source

    def test_no_plugin_imports(self) -> None:
        """Should not import Plugin Manager."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.plugins" not in source

    def test_no_timeline_imports(self) -> None:
        """Should not import Timeline Engine."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.timeline" not in source

    def test_no_ffmpeg_imports(self) -> None:
        """Should not import FFmpeg."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "ffmpeg" not in source.lower()

    def test_no_opencv_imports(self) -> None:
        """Should not import OpenCV."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "cv2" not in source

    def test_no_print_statements(self) -> None:
        """Should not contain print statements."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        lines = source.splitlines()
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            assert "print(" not in stripped, f"print() found at line {i}"

    def test_no_mutable_globals(self) -> None:
        """Should have no mutable module-level globals."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            tree = ast.parse(f.read())

        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        name = target.id
                        if (
                            isinstance(node.value, (ast.Dict, ast.List))
                            and not name.startswith("_")
                            and not name.isupper()
                        ):
                            pytest.fail(
                                f"Mutable global: {name}",
                            )

    def test_no_file_io(self) -> None:
        """Should not perform direct file I/O."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        lines = source.splitlines()
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"'):
                continue
            assert "open(" not in stripped

    def test_docstring_exists(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.providers.rust_provider as mod

        assert mod.__doc__ is not None


# ===========================================================================
# 17. Public API Surface
# ===========================================================================


class TestPublicAPI:
    """Tests for the public API surface."""

    def test_render_method(self) -> None:
        """render() should be a public method."""
        assert hasattr(RustRendererProvider, "render")
        assert callable(RustRendererProvider.render)

    def test_discover_executable_method(self) -> None:
        """discover_executable() should be a public method."""
        assert hasattr(RustRendererProvider, "discover_executable")
        assert callable(RustRendererProvider.discover_executable)

    def test_validate_executable_method(self) -> None:
        """validate_executable() should be a public method."""
        assert hasattr(RustRendererProvider, "validate_executable")
        assert callable(RustRendererProvider.validate_executable)

    def test_detect_version_method(self) -> None:
        """detect_version() should be a public method."""
        assert hasattr(RustRendererProvider, "detect_version")
        assert callable(RustRendererProvider.detect_version)

    def test_health_check_method(self) -> None:
        """health_check() should be a public method."""
        assert hasattr(RustRendererProvider, "health_check")
        assert callable(RustRendererProvider.health_check)

    def test_cancel_method(self) -> None:
        """cancel() should be a public method."""
        assert hasattr(RustRendererProvider, "cancel")
        assert callable(RustRendererProvider.cancel)

    def test_reset_cancel_method(self) -> None:
        """reset_cancel() should be a public method."""
        assert hasattr(RustRendererProvider, "reset_cancel")
        assert callable(RustRendererProvider.reset_cancel)

    def test_validate_method(self) -> None:
        """validate() should be a public method."""
        assert hasattr(RustRendererProvider, "validate")
        assert callable(RustRendererProvider.validate)

    def test_inspect_method(self) -> None:
        """inspect() should be a public method."""
        assert hasattr(RustRendererProvider, "inspect")
        assert callable(RustRendererProvider.inspect)

    def test_config_property(self) -> None:
        """config should be a property."""
        assert isinstance(
            RustRendererProvider.config,
            property,
        )

    def test_resolved_executable_property(self) -> None:
        """resolved_executable should be a property."""
        assert isinstance(
            RustRendererProvider.resolved_executable,
            property,
        )

    def test_is_cancelled_property(self) -> None:
        """is_cancelled should be a property."""
        assert isinstance(
            RustRendererProvider.is_cancelled,
            property,
        )

    def test_is_healthy_property(self) -> None:
        """is_healthy should be a property."""
        assert isinstance(
            RustRendererProvider.is_healthy,
            property,
        )


# ===========================================================================
# 18. Forbidden Imports
# ===========================================================================


class TestForbiddenImports:
    """Tests for forbidden imports in the module."""

    FORBIDDEN_MODULES = [
        "docshort.director",
        "docshort.workflow",
        "docshort.cache",
        "docshort.templates",
        "docshort.plugins",
        "docshort.timeline",
        "docshort.script",
        "docshort.planner",
        "docshort.assets",
        "docshort.tts",
    ]

    def test_no_forbidden_imports(self) -> None:
        """Module should not import forbidden modules."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            tree = ast.parse(f.read())

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for forbidden in self.FORBIDDEN_MODULES:
                        assert not alias.name.startswith(forbidden), (
                            f"Forbidden import: {alias.name}"
                        )
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                for forbidden in self.FORBIDDEN_MODULES:
                    assert not node.module.startswith(forbidden), (
                        f"Forbidden import from: {node.module}"
                    )


# ===========================================================================
# 19. No Mutable Globals
# ===========================================================================


class TestNoMutableGlobals:
    """Tests for no mutable global state."""

    def test_no_mutable_module_level_dicts(self) -> None:
        """Should have no mutable module-level dicts."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()

        lines = source.split("\n")
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("import"):
                continue
            if stripped.startswith("class ") or stripped.startswith("def "):
                continue
            if stripped.startswith("{") and "=" in stripped:
                pytest.fail(f"Mutable dict at line {i}: {stripped}")

    def test_no_mutable_module_level_lists(self) -> None:
        """Should have no mutable module-level lists."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()

        lines = source.split("\n")
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("import"):
                continue
            if stripped.startswith("class ") or stripped.startswith("def "):
                continue
            if (
                stripped.startswith("[")
                and "=" in stripped
                and ": list[" not in stripped
                and ": tuple[" not in stripped
            ):
                pytest.fail(f"Mutable list at line {i}: {stripped}")


# ===========================================================================
# 20. No TODO/FIXME/HACK
# ===========================================================================


class TestNoTodoFixmeHack:
    """Tests for absence of TODO/FIXME/HACK markers."""

    def test_no_todo(self) -> None:
        """Module should contain no TODO markers."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "TODO" not in source

    def test_no_fixme(self) -> None:
        """Module should contain no FIXME markers."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "FIXME" not in source

    def test_no_hack(self) -> None:
        """Module should contain no HACK markers."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "HACK" not in source

    def test_no_xxx(self) -> None:
        """Module should contain no XXX markers."""
        with open(MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "XXX" not in source


# ===========================================================================
# 21. Module Docstring
# ===========================================================================


class TestModuleDocstring:
    """Tests for module-level documentation."""

    def test_module_has_docstring(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.providers.rust_provider as mod

        assert mod.__doc__ is not None

    def test_base_module_has_docstring(self) -> None:
        """Base module should have a docstring."""
        import docshort.renderer.providers.base as mod

        assert mod.__doc__ is not None

    def test_providers_init_has_docstring(self) -> None:
        """Providers __init__ should have a docstring."""
        import docshort.renderer.providers as mod

        assert mod.__doc__ is not None


# ===========================================================================
# 22. Provider Protocol Compliance
# ===========================================================================


class TestProviderProtocolCompliance:
    """Tests for RendererProvider protocol compliance."""

    def test_satisfies_protocol(self) -> None:
        """RustRendererProvider should satisfy RendererProvider."""
        provider = RustRendererProvider()
        assert isinstance(provider, RendererProvider)

    def test_has_render_method(self) -> None:
        """Should have a render() method."""
        provider = RustRendererProvider()
        assert hasattr(provider, "render")
        assert callable(provider.render)

    def test_render_signature(self) -> None:
        """render() should have the correct signature."""
        sig = stdlib_inspect.signature(RustRendererProvider.render)
        params = list(sig.parameters.keys())
        assert "request" in params
        assert "progress_callback" in params


# ===========================================================================
# 23. is_healthy Property
# ===========================================================================


class TestIsHealthyProperty:
    """Tests for the is_healthy property."""

    def test_returns_false_when_not_found(self) -> None:
        """Should return False when executable not found."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = None
            provider = RustRendererProvider()
            assert provider.is_healthy is False

    def test_returns_true_when_found(self) -> None:
        """Should return True when executable is found."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"
            provider = RustRendererProvider()
            assert provider.is_healthy is True

    def test_no_subprocess_spawned(self) -> None:
        """is_healthy should not spawn a subprocess."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
            ) as mock_run,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            provider = RustRendererProvider()
            _ = provider.is_healthy
            mock_run.assert_not_called()


# ===========================================================================
# 24. Validate Method
# ===========================================================================


class TestValidateMethod:
    """Tests for the validate() method."""

    def test_success_returns_true(self) -> None:
        """Should return True on IpcSuccessResult."""
        ipc_success = _make_ipc_success()
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_success,
            )
            provider = RustRendererProvider()
            assert provider.validate(_make_request()) is True

    def test_error_returns_false(self) -> None:
        """Should return False on IpcErrorResult."""
        ipc_err = _make_ipc_error()
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            assert provider.validate(_make_request()) is False

    def test_exception_translated(self) -> None:
        """Generic exception should be translated."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            mock_process = MagicMock(spec=RendererProcess)
            mock_rp_cls.return_value = mock_process

            mock_ipc = MagicMock()
            mock_ipc.send_request.side_effect = Exception("boom")
            mock_ipc_cls.return_value = mock_ipc

            provider = RustRendererProvider()
            with pytest.raises(RendererProviderError, match="Validate IPC failed"):
                provider.validate(_make_request())

    def test_shutdown_called(self) -> None:
        """process.shutdown() should always be called."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.validate(_make_request())
            mock_process.shutdown.assert_called_once()

    def test_uses_validate_flag(self) -> None:
        """Should use config.validate_flag."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.validate(_make_request())

            call_kwargs = mock_rp_cls.call_args
            command = call_kwargs.kwargs.get("command") or call_kwargs[1].get("command")
            assert command == ["/usr/bin/docshort-renderer", "--validate"]


# ===========================================================================
# 25. Inspect Method
# ===========================================================================


class TestInspectMethod:
    """Tests for the inspect() method."""

    def test_success_returns_metadata(self) -> None:
        """Should return metadata dict on IpcSuccessResult."""
        ipc_success = _make_ipc_success(
            metadata={"frames": 100, "bitrate": 5000},
        )
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_success,
            )
            provider = RustRendererProvider()
            result = provider.inspect(_make_request())
            assert result == {"frames": 100, "bitrate": 5000}

    def test_error_returns_error_info(self) -> None:
        """Should return error info dict on IpcErrorResult."""
        ipc_err = _make_ipc_error(message="bad request", stage="validation")
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_err,
            )
            provider = RustRendererProvider()
            result = provider.inspect(_make_request())
            assert result["error"] is True
            assert result["message"] == "bad request"
            assert result["stage"] == "validation"

    def test_exception_translated(self) -> None:
        """Generic exception should be translated."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_which.return_value = "/usr/bin/docshort-renderer"
            mock_process = MagicMock(spec=RendererProcess)
            mock_rp_cls.return_value = mock_process

            mock_ipc = MagicMock()
            mock_ipc.send_request.side_effect = Exception("boom")
            mock_ipc_cls.return_value = mock_ipc

            provider = RustRendererProvider()
            with pytest.raises(RendererProviderError, match="Inspect IPC failed"):
                provider.inspect(_make_request())

    def test_shutdown_called(self) -> None:
        """process.shutdown() should always be called."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.inspect(_make_request())
            mock_process.shutdown.assert_called_once()

    def test_uses_inspect_flag(self) -> None:
        """Should use config.inspect_flag."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            provider.inspect(_make_request())

            call_kwargs = mock_rp_cls.call_args
            command = call_kwargs.kwargs.get("command") or call_kwargs[1].get("command")
            assert command == ["/usr/bin/docshort-renderer", "--inspect"]

    def test_success_empty_metadata(self) -> None:
        """Should return empty dict when metadata is None."""
        ipc_success = _make_ipc_success(metadata=None)
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls, ipc_result=ipc_success,
            )
            provider = RustRendererProvider()
            result = provider.inspect(_make_request())
            assert result == {}


# ===========================================================================
# 26. Repeated Calls
# ===========================================================================


class TestRepeatedCalls:
    """Tests for repeated render() calls."""

    def test_repeated_renders_succeed(self) -> None:
        """Should succeed on repeated calls."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            request = _make_request()

            for _ in range(5):
                result = provider.render(request)
                assert isinstance(result, RendererResult)

    def test_repeated_renders_all_succeed(self) -> None:
        """All repeated calls should return success=True."""
        with (
            patch(
                "docshort.renderer.providers.rust_provider.shutil.which",
            ) as mock_which,
            patch(
                "docshort.renderer.providers.rust_provider.RendererProcess",
            ) as mock_rp_cls,
            patch(
                "docshort.renderer.providers.rust_provider.IpcClient",
            ) as mock_ipc_cls,
        ):
            mock_process, mock_ipc = _setup_render_mocks(
                mock_which, mock_rp_cls, mock_ipc_cls,
            )
            provider = RustRendererProvider()
            request = _make_request()

            for _ in range(3):
                result = provider.render(request)
                assert result.success is True


# ===========================================================================
# 27. Thread Safety
# ===========================================================================


class TestThreadSafety:
    """Tests for thread safety of cancellation."""

    def test_cancel_event_is_thread_safe(self) -> None:
        """CancellationToken should use threading.Event internally."""
        provider = RustRendererProvider()
        assert isinstance(provider._cancellation, CancellationToken)
        assert isinstance(provider._cancellation._event, threading.Event)

    def test_cancel_from_another_thread(self) -> None:
        """Should be able to cancel from another thread."""
        provider = RustRendererProvider()

        def cancel_in_thread() -> None:
            provider.cancel()

        thread = threading.Thread(target=cancel_in_thread)
        thread.start()
        thread.join()

        assert provider.is_cancelled is True

    def test_reset_from_another_thread(self) -> None:
        """Should be able to reset cancel from another thread."""
        provider = RustRendererProvider()
        provider.cancel()

        def reset_in_thread() -> None:
            provider.reset_cancel()

        thread = threading.Thread(target=reset_in_thread)
        thread.start()
        thread.join()

        assert provider.is_cancelled is False


# ===========================================================================
# 28. Edge Cases
# ===========================================================================


class TestEdgeCases:
    """Tests for edge cases."""

    def test_empty_options_dict(self) -> None:
        """Should handle empty options dict."""
        provider = RustRendererProvider()
        request = _make_request(options={})
        ipc_request = provider._build_ipc_request(request)
        assert ipc_request.options is not None
        assert ipc_request.options.fps is None

    def test_unicode_in_paths(self) -> None:
        """Should handle unicode characters in paths."""
        provider = RustRendererProvider()
        request = _make_request(
            input_path="/tmp/\u65e5\u672c\u8a9e.aitl.json",
            output_path="/tmp/\u30c6\u30b9\u30c8.mp4",
        )
        ipc_request = provider._build_ipc_request(request)
        assert ipc_request.input_path == "/tmp/\u65e5\u672c\u8a9e.aitl.json"
        assert ipc_request.output_path == "/tmp/\u30c6\u30b9\u30c8.mp4"

    def test_no_options(self) -> None:
        """Should handle None options."""
        provider = RustRendererProvider()
        request = _make_request(options=None)
        ipc_request = provider._build_ipc_request(request)
        assert ipc_request.options is None

    def test_config_none_uses_defaults(self) -> None:
        """Passing config=None should use default config."""
        provider = RustRendererProvider(config=None)
        assert provider.config.timeout_seconds == DEFAULT_TIMEOUT_SECONDS
        assert provider.config.render_flag == DEFAULT_RENDER_FLAG
