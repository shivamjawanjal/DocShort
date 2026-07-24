"""Tests for Rust Renderer subprocess provider.

This test file covers the ``RustRendererProvider`` — the
subprocess-based ``RendererProvider`` that communicates with the
Rust renderer via stdin/stdout JSON.

All subprocess calls are mocked.  No Rust binary is required.

Sections:
    1.  Constructor
    2.  RustProviderConfig
    3.  Executable discovery
    4.  Executable validation
    5.  Version detection
    6.  Health check
    7.  Render — successful
    8.  Render — subprocess errors
    9.  Render — JSON parsing
    10. Render — timeout
    11. Render — cancellation
    12. Render — command construction
    13. Deterministic JSON serialization
    14. Progress callbacks
    15. Error translation
    16. Deep copy verification
    17. Object immutability
    18. Architecture compliance
    19. Public API surface
    20. Forbidden imports
    21. No mutable globals
    22. No TODO/FIXME/HACK
    23. Module docstring
    24. Provider protocol compliance
    25. Configurable executable path
    26. Repeated calls
    27. Deterministic output
    28. Edge cases
"""

from __future__ import annotations

import ast
import json
import pathlib
import threading
from typing import Any, ClassVar
from unittest.mock import MagicMock, patch

import pytest

from docshort.renderer.exceptions import (
    RendererProviderError,
)
from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)
from docshort.renderer.provider import (
    RendererProvider,
)
from docshort.renderer.providers import (
    RustProviderConfig,
    RustRendererProvider,
    _deterministic_json,
)
from docshort.renderer.providers.base import (
    DEFAULT_EXECUTABLE_NAME,
    DEFAULT_HEALTH_FLAG,
    DEFAULT_RENDER_FLAG,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_VERSION_FLAG,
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


def _make_success_response(
    output_path: str = "/tmp/test.mp4",
    duration: float = 1.5,
    total_frames: int = 36,
    metadata: dict[str, Any] | None = None,
) -> str:
    """Build a successful JSON response string."""
    data: dict[str, Any] = {
        "success": True,
        "output_path": output_path,
        "duration_seconds": duration,
        "total_frames": total_frames,
    }
    if metadata is not None:
        data["metadata"] = metadata
    return json.dumps(data, sort_keys=True)


def _make_error_response(message: str = "render failed") -> str:
    """Build an error JSON response string."""
    return json.dumps(
        {"success": False, "error": message},
        sort_keys=True,
    )


def _make_progress_line(
    stage: str = "rendering",
    current: int = 10,
    total: int = 100,
) -> str:
    """Build a progress JSON line."""
    return json.dumps(
        {"type": "progress", "stage": stage, "current": current, "total": total},
        sort_keys=True,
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

    def test_constructor_creates_cancel_event(self) -> None:
        """Should create a threading.Event for cancellation."""
        provider = RustRendererProvider()
        assert isinstance(provider._cancel_event, threading.Event)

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

    def test_custom_values(self) -> None:
        """Should accept custom values."""
        config = RustProviderConfig(
            executable_path="/usr/bin/renderer",
            timeout_seconds=30.0,
            search_paths=(pathlib.Path("/opt"),),
            version_flag="-V",
            health_flag="-H",
            render_flag="-R",
        )
        assert config.executable_path == "/usr/bin/renderer"
        assert config.timeout_seconds == 30.0
        assert config.search_paths == (pathlib.Path("/opt"),)
        assert config.version_flag == "-V"
        assert config.health_flag == "-H"
        assert config.render_flag == "-R"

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

    def test_to_dict_basic(self) -> None:
        """Should serialize basic fields."""
        config = RustProviderConfig()
        d = config.to_dict()
        assert d["timeout_seconds"] == DEFAULT_TIMEOUT_SECONDS
        assert d["version_flag"] == DEFAULT_VERSION_FLAG
        assert d["health_flag"] == DEFAULT_HEALTH_FLAG
        assert d["render_flag"] == DEFAULT_RENDER_FLAG

    def test_to_dict_with_executable(self) -> None:
        """Should include executable_path when set."""
        config = RustProviderConfig(executable_path="/usr/bin/r")
        d = config.to_dict()
        assert d["executable_path"] == "/usr/bin/r"

    def test_to_dict_without_executable(self) -> None:
        """Should omit executable_path when None."""
        config = RustProviderConfig()
        d = config.to_dict()
        assert "executable_path" not in d

    def test_to_dict_with_search_paths(self) -> None:
        """Should include search_paths when non-empty."""
        config = RustProviderConfig(
            search_paths=(pathlib.Path("/opt"), pathlib.Path("/usr")),
        )
        d = config.to_dict()
        search_paths = d["search_paths"]
        assert len(search_paths) == 2
        # Normalize for platform comparison
        normalized = [str(pathlib.Path(p)) for p in search_paths]
        assert str(pathlib.Path("/opt")) in normalized
        assert str(pathlib.Path("/usr")) in normalized

    def test_to_dict_without_search_paths(self) -> None:
        """Should omit search_paths when empty."""
        config = RustProviderConfig()
        d = config.to_dict()
        assert "search_paths" not in d

    def test_to_dict_returns_dict(self) -> None:
        """to_dict() should return a dict."""
        config = RustProviderConfig()
        assert isinstance(config.to_dict(), dict)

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
            # Should only call shutil.which once due to caching
            # (first call discovers, second call returns cached)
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

            # Mock pathlib.Path so that /opt/docshort-renderer exists
            real_is_file = pathlib.Path.is_file
            real_exists = pathlib.Path.exists

            def patched_is_file(self_p: pathlib.Path) -> bool:
                if (
                    str(self_p)
                    .replace("\\", "/")
                    .endswith(
                        DEFAULT_EXECUTABLE_NAME,
                    )
                ):
                    return True
                return real_is_file(self_p)

            def patched_exists(self_p: pathlib.Path) -> bool:
                if (
                    str(self_p)
                    .replace("\\", "/")
                    .endswith(
                        DEFAULT_EXECUTABLE_NAME,
                    )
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

            # Mock Path for validation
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


# ===========================================================================
# 5. Version Detection
# ===========================================================================


class TestVersionDetection:
    """Tests for version detection."""

    def test_detect_version(self) -> None:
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


# ===========================================================================
# 7. Render — Successful
# ===========================================================================


class TestRenderSuccessful:
    """Tests for successful render execution."""

    def test_render_returns_renderer_result(self) -> None:
        """Should return a RendererResult."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert isinstance(result, RendererResult)

    def test_render_success_flag(self) -> None:
        """Should set success=True on successful render."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.success is True

    def test_render_output_path(self) -> None:
        """Should include output path from response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(
                    output_path="/custom/output.mp4",
                ),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.output_path == "/custom/output.mp4"

    def test_render_total_frames(self) -> None:
        """Should include total_frames from response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(total_frames=500),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.total_frames == 500

    def test_render_duration(self) -> None:
        """Should include duration from response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(duration=2.5),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.duration_seconds == 2.5

    def test_render_falls_back_to_request_output(self) -> None:
        """Should use request output_path when response omits it."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(output_path="/fallback.mp4")

            response_data = {
                "success": True,
                "duration_seconds": 1.0,
            }
            mock_result = _mock_subprocess_run(
                stdout=json.dumps(response_data, sort_keys=True),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.output_path == "/fallback.mp4"

    def test_render_with_metadata(self) -> None:
        """Should include metadata from response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(
                    metadata={"renderer": "rust", "version": "1.0"},
                ),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.metadata is not None
                assert result.metadata["renderer"] == "rust"

    def test_render_passes_correct_command(self) -> None:
        """Should build correct subprocess command."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(
                input_path="/in.aitl",
                output_path="/out.mp4",
            )

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                call_args = mock_run.call_args
                cmd = call_args[0][0]
                assert cmd[0] == "/usr/bin/docshort-renderer"
                assert "--render" in cmd
                assert "--input" in cmd
                assert "/in.aitl" in cmd
                assert "--output" in cmd
                assert "/out.mp4" in cmd

    def test_render_with_options_includes_json(self) -> None:
        """Should include options as JSON in command."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(options={"fps": 30, "width": 1920})

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                call_args = mock_run.call_args
                cmd = call_args[0][0]
                assert "--options" in cmd
                # Find the options argument
                idx = cmd.index("--options")
                options_json = cmd[idx + 1]
                parsed = json.loads(options_json)
                assert parsed["fps"] == 30
                assert parsed["width"] == 1920


# ===========================================================================
# 8. Render — Subprocess Errors
# ===========================================================================


class TestRenderSubprocessErrors:
    """Tests for subprocess error handling."""

    def test_non_zero_exit_raises_provider_error(self) -> None:
        """Non-zero exit code should raise RendererProviderError."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="",
                stderr="fatal error in renderer",
                returncode=1,
            )

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    return_value=mock_result,
                ),
                pytest.raises(
                    RendererProviderError,
                    match="exited with code 1",
                ),
            ):
                provider.render(request)

    def test_file_not_found_raises_provider_error(self) -> None:
        """FileNotFoundError should be translated."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=FileNotFoundError("not found"),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="not found",
                ),
            ):
                provider.render(request)

    def test_os_error_raises_provider_error(self) -> None:
        """OSError should be translated."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=OSError("permission denied"),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="OS error",
                ),
            ):
                provider.render(request)

    def test_error_has_cause(self) -> None:
        """Translated errors should preserve __cause__."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            original = OSError("disk full")
            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                side_effect=original,
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.__cause__ is original

    def test_error_has_stage(self) -> None:
        """Translated errors should have stage metadata."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                side_effect=OSError("fail"),
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.stage == "subprocess"


# ===========================================================================
# 9. Render — JSON Parsing
# ===========================================================================


class TestRenderJsonParsing:
    """Tests for JSON response parsing."""

    def test_invalid_json_raises_provider_error(self) -> None:
        """Invalid JSON should raise RendererProviderError."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="not valid json {{{",
                stderr="",
                returncode=0,
            )

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    return_value=mock_result,
                ),
                pytest.raises(
                    RendererProviderError,
                    match="Invalid JSON",
                ),
            ):
                provider.render(request)

    def test_json_error_preserves_cause(self) -> None:
        """JSON error should preserve JSONDecodeError as cause."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="{bad json",
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.__cause__ is not None

    def test_json_error_has_response_parse_stage(self) -> None:
        """JSON error should have stage='response_parse'."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="trash",
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.stage == "response_parse"


# ===========================================================================
# 10. Render — Timeout
# ===========================================================================


class TestRenderTimeout:
    """Tests for subprocess timeout handling."""

    def test_timeout_raises_provider_error(self) -> None:
        """TimeoutExpired should be translated to RendererProviderError."""
        import subprocess as sp_subprocess

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider(
                config=RustProviderConfig(timeout_seconds=5.0),
            )
            request = _make_request()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=sp_subprocess.TimeoutExpired(
                        cmd="renderer",
                        timeout=5.0,
                    ),
                ),
                pytest.raises(
                    RendererProviderError,
                    match="timed out",
                ),
            ):
                provider.render(request)

    def test_timeout_preserves_cause(self) -> None:
        """Timeout should preserve TimeoutExpired as cause."""
        import subprocess as sp_subprocess

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            original = sp_subprocess.TimeoutExpired(
                cmd="renderer",
                timeout=600.0,
            )
            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                side_effect=original,
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.__cause__ is original

    def test_timeout_has_correct_stage(self) -> None:
        """Timeout error should have stage='timeout'."""
        import subprocess as sp_subprocess

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                side_effect=sp_subprocess.TimeoutExpired(
                    cmd="r",
                    timeout=1.0,
                ),
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.stage == "timeout"


# ===========================================================================
# 11. Render — Cancellation
# ===========================================================================


class TestRenderCancellation:
    """Tests for cancellation support."""

    def test_cancel_sets_event(self) -> None:
        """cancel() should set the cancel event."""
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
        """reset_cancel() should clear the cancel event."""
        provider = RustRendererProvider()
        provider.cancel()
        provider.reset_cancel()
        assert provider.is_cancelled is False

    def test_is_cancelled_property(self) -> None:
        """is_cancelled should reflect event state."""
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


# ===========================================================================
# 12. Render — Command Construction
# ===========================================================================


class TestCommandConstruction:
    """Tests for subprocess command construction."""

    def test_build_command_basic(self) -> None:
        """Should build command with required flags."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(
                input_path="/in.aitl",
                output_path="/out.mp4",
            )

            command = provider._build_command(
                "/usr/bin/docshort-renderer",
                request,
            )

            assert command[0] == "/usr/bin/docshort-renderer"
            assert "--render" in command
            assert "--input" in command
            assert "/in.aitl" in command
            assert "--output" in command
            assert "/out.mp4" in command

    def test_build_command_with_options(self) -> None:
        """Should include --options JSON when options provided."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(options={"fps": 30})

            command = provider._build_command(
                "/usr/bin/docshort-renderer",
                request,
            )

            assert "--options" in command
            idx = command.index("--options")
            options_json = command[idx + 1]
            parsed = json.loads(options_json)
            assert parsed["fps"] == 30

    def test_build_command_no_options(self) -> None:
        """Should not include --options when options is None."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(options=None)

            command = provider._build_command(
                "/usr/bin/docshort-renderer",
                request,
            )

            assert "--options" not in command


# ===========================================================================
# 13. Deterministic JSON Serialization
# ===========================================================================


class TestDeterministicJson:
    """Tests for deterministic JSON serialization."""

    def test_sorted_keys(self) -> None:
        """JSON should have sorted keys."""
        data = {"z": 1, "a": 2, "m": 3}
        result = _deterministic_json(data)
        parsed = json.loads(result)
        keys = list(parsed.keys())
        assert keys == sorted(keys)

    def test_no_extra_whitespace(self) -> None:
        """JSON should have no extra whitespace."""
        data = {"key": "value"}
        result = _deterministic_json(data)
        assert ": " not in result or result.count(": ") == 1
        # Compact format: no newlines
        assert "\n" not in result

    def test_deterministic_output(self) -> None:
        """Same input should produce identical output."""
        data = {"b": 2, "a": 1, "c": {"z": 3, "a": 1}}
        r1 = _deterministic_json(data)
        r2 = _deterministic_json(data)
        assert r1 == r2

    def test_nested_sorted_keys(self) -> None:
        """Nested dicts should also have sorted keys."""
        data = {"outer": {"z": 1, "a": 2}}
        result = _deterministic_json(data)
        # The outer key is "outer", inner keys should be sorted
        assert '"a":2' in result
        assert '"z":1' in result


# ===========================================================================
# 14. Progress Callbacks
# ===========================================================================


class TestProgressCallbacks:
    """Tests for progress callback support."""

    def test_progress_callback_called(self) -> None:
        """Should call progress_callback with RendererProgress."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            progress_line = _make_progress_line(
                stage="rendering",
                current=50,
                total=100,
            )
            success_response = _make_success_response()
            stdout = progress_line + "\n" + success_response

            mock_result = _mock_subprocess_run(
                stdout=stdout,
                stderr="",
                returncode=0,
            )

            received: list[RendererProgress] = []

            def callback(p: RendererProgress) -> None:
                received.append(p)

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                provider.render(request, progress_callback=callback)

            assert len(received) >= 1
            assert received[0].stage == "rendering"
            assert received[0].current == 50
            assert received[0].total == 100

    def test_no_callback_no_error(self) -> None:
        """Should succeed without progress callback."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.success is True

    def test_malformed_progress_line_skipped(self) -> None:
        """Malformed progress lines should be skipped."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            stdout = "not json\n" + _make_success_response()
            mock_result = _mock_subprocess_run(
                stdout=stdout,
                stderr="",
                returncode=0,
            )

            received: list[RendererProgress] = []

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                provider.render(
                    request,
                    progress_callback=lambda p: received.append(p),
                )

            # No progress from malformed lines
            assert len(received) == 0

    def test_non_progress_json_skipped(self) -> None:
        """Non-progress JSON lines should be skipped."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            non_progress = json.dumps({"status": "ok"})
            stdout = non_progress + "\n" + _make_success_response()
            mock_result = _mock_subprocess_run(
                stdout=stdout,
                stderr="",
                returncode=0,
            )

            received: list[RendererProgress] = []

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                provider.render(
                    request,
                    progress_callback=lambda p: received.append(p),
                )

            assert len(received) == 0

    def test_multiple_progress_lines(self) -> None:
        """Should handle multiple progress lines."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            lines = [
                _make_progress_line("parsing", 10, 100),
                _make_progress_line("rendering", 50, 100),
                _make_progress_line("encoding", 90, 100),
                _make_success_response(),
            ]
            stdout = "\n".join(lines)

            mock_result = _mock_subprocess_run(
                stdout=stdout,
                stderr="",
                returncode=0,
            )

            received: list[RendererProgress] = []

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                provider.render(
                    request,
                    progress_callback=lambda p: received.append(p),
                )

            assert len(received) == 3
            assert received[0].stage == "parsing"
            assert received[1].stage == "rendering"
            assert received[2].stage == "encoding"


# ===========================================================================
# 15. Error Translation
# ===========================================================================


class TestErrorTranslation:
    """Tests that all subprocess errors are translated."""

    @pytest.mark.parametrize(
        "exc_type,exc_args,expected_stage",
        [
            (FileNotFoundError, ("not found",), "discovery"),
            (OSError, ("permission denied",), "subprocess"),
        ],
    )
    def test_os_errors_translated(
        self,
        exc_type: type,
        exc_args: tuple[str, ...],
        expected_stage: str,
    ) -> None:
        """OS-level errors should become RendererProviderError."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                side_effect=exc_type(*exc_args),
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert exc_info.value.stage == expected_stage
                assert exc_info.value.__cause__ is not None

    def test_called_process_error_translated(self) -> None:
        """CalledProcessError (via non-zero exit) should be translated."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="",
                stderr="crash",
                returncode=134,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                with pytest.raises(RendererProviderError) as exc_info:
                    provider.render(request)
                assert "134" in str(exc_info.value)
                assert "crash" in str(exc_info.value)

    def test_never_leaks_subprocess_error(self) -> None:
        """Should never raise subprocess.CalledProcessError."""
        import subprocess as sp_mod

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=sp_mod.CalledProcessError(1, "cmd"),
                ),
                pytest.raises(RendererProviderError),
            ):
                provider.render(request)

    def test_never_leaks_timeout_expired(self) -> None:
        """Should never raise subprocess.TimeoutExpired."""
        import subprocess as sp_mod

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=sp_mod.TimeoutExpired("cmd", 1.0),
                ),
                pytest.raises(RendererProviderError),
            ):
                provider.render(request)

    def test_never_leaks_os_error(self) -> None:
        """Should never raise OSError."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    side_effect=OSError("fail"),
                ),
                pytest.raises(RendererProviderError),
            ):
                provider.render(request)

    def test_never_leaks_json_decode_error(self) -> None:
        """Should never raise json.JSONDecodeError."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="not json",
                stderr="",
                returncode=0,
            )

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    return_value=mock_result,
                ),
                pytest.raises(RendererProviderError),
            ):
                provider.render(request)


# ===========================================================================
# 16. Deep Copy Verification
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

    def test_config_mutation_does_not_affect_provider(self) -> None:
        """Mutating config copy should not affect provider."""
        config = RustProviderConfig(timeout_seconds=42.0)
        provider = RustRendererProvider(config=config)

        c1 = provider.config
        # Can't mutate frozen, but verify independence
        c2 = provider.config
        assert c1 == c2 == provider.config

    def test_result_metadata_deep_copy(self) -> None:
        """Result metadata should be deep-copied from response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            metadata = {"key": "value", "nested": {"a": 1}}
            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(metadata=metadata),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)

            assert result.metadata is not None
            assert result.metadata["key"] == "value"


# ===========================================================================
# 17. Object Immutability
# ===========================================================================


class TestObjectImmutability:
    """Tests for immutability guarantees."""

    def test_config_is_frozen(self) -> None:
        """RustProviderConfig should be frozen."""
        config = RustProviderConfig()
        with pytest.raises(AttributeError):
            config.timeout_seconds = 999  # type: ignore[misc]

    def test_provider_executable_read_only(self) -> None:
        """resolved_executable should be read-only property."""
        provider = RustRendererProvider()
        with pytest.raises(AttributeError):
            provider.resolved_executable = "/fake"  # type: ignore[misc]


# ===========================================================================
# 18. Architecture Compliance
# ===========================================================================


class TestArchitectureCompliance:
    """Tests for architecture compliance."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent
        / "docshort"
        / "renderer"
        / "providers"
        / "rust_provider.py"
    ).as_posix()

    def test_no_ai_director_imports(self) -> None:
        """Should not import AI Director."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "AIDirector" not in source
        assert "from docshort.director" not in source

    def test_no_workflow_imports(self) -> None:
        """Should not import Workflow Engine."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "WorkflowEngine" not in source
        assert "from docshort.workflow" not in source

    def test_no_cache_imports(self) -> None:
        """Should not import Cache module."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.cache" not in source

    def test_no_template_imports(self) -> None:
        """Should not import Template Manager."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.templates" not in source

    def test_no_plugin_imports(self) -> None:
        """Should not import Plugin Manager."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.plugins" not in source

    def test_no_timeline_imports(self) -> None:
        """Should not import Timeline Engine."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "from docshort.timeline" not in source

    def test_no_ffmpeg_imports(self) -> None:
        """Should not import FFmpeg."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "ffmpeg" not in source.lower()

    def test_no_opencv_imports(self) -> None:
        """Should not import OpenCV."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        assert "cv2" not in source

    def test_no_print_statements(self) -> None:
        """Should not contain print statements."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        lines = source.splitlines()
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            assert "print(" not in stripped, f"print() found at line {i}"

    def test_no_mutable_globals(self) -> None:
        """Should have no mutable module-level globals."""
        with open(self.MODULE_PATH, encoding="utf-8") as f:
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
        with open(self.MODULE_PATH, encoding="utf-8") as f:
            source = f.read()
        # Allow open() in docstring examples but not in code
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

    def test_docstring_mentions_subprocess(self) -> None:
        """Module docstring should mention subprocess."""
        import docshort.renderer.providers.rust_provider as mod

        assert "subprocess" in mod.__doc__.lower()  # type: ignore[union-attr]


# ===========================================================================
# 19. Public API Surface
# ===========================================================================


class TestPublicAPI:
    """Tests for the public API surface."""

    def test_render_is_public(self) -> None:
        """render() should be public."""
        assert RustRendererProvider.render.__qualname__ == "RustRendererProvider.render"

    def test_discover_executable_is_public(self) -> None:
        """discover_executable() should be public."""
        assert (
            RustRendererProvider.discover_executable.__qualname__
            == "RustRendererProvider.discover_executable"
        )

    def test_validate_executable_is_public(self) -> None:
        """validate_executable() should be public."""
        assert (
            RustRendererProvider.validate_executable.__qualname__
            == "RustRendererProvider.validate_executable"
        )

    def test_detect_version_is_public(self) -> None:
        """detect_version() should be public."""
        assert (
            RustRendererProvider.detect_version.__qualname__
            == "RustRendererProvider.detect_version"
        )

    def test_health_check_is_public(self) -> None:
        """health_check() should be public."""
        assert RustRendererProvider.health_check.__qualname__ == "RustRendererProvider.health_check"

    def test_cancel_is_public(self) -> None:
        """cancel() should be public."""
        assert RustRendererProvider.cancel.__qualname__ == "RustRendererProvider.cancel"

    def test_reset_cancel_is_public(self) -> None:
        """reset_cancel() should be public."""
        assert RustRendererProvider.reset_cancel.__qualname__ == "RustRendererProvider.reset_cancel"

    def test_config_property_is_public(self) -> None:
        """Config should be a property."""
        assert isinstance(
            RustRendererProvider.config,
            property,
        )

    def test_resolved_executable_property_is_public(self) -> None:
        """resolved_executable should be a property."""
        assert isinstance(
            RustRendererProvider.resolved_executable,
            property,
        )

    def test_is_cancelled_property_is_public(self) -> None:
        """is_cancelled should be a property."""
        assert isinstance(
            RustRendererProvider.is_cancelled,
            property,
        )


# ===========================================================================
# 20. Forbidden Imports
# ===========================================================================


class TestForbiddenImports:
    """Tests for forbidden imports in the module."""

    FORBIDDEN_MODULES: ClassVar[list[str]] = [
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
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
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
# 21. No Mutable Globals
# ===========================================================================


class TestNoMutableGlobals:
    """Tests for no mutable global state."""

    def test_no_mutable_module_level_dicts(self) -> None:
        """Should have no mutable module-level dicts."""
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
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
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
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
# 22. No TODO/FIXME/HACK
# ===========================================================================


class TestNoTodoFixmeHack:
    """Tests for absence of TODO/FIXME/HACK markers."""

    def test_no_todo(self) -> None:
        """Module should contain no TODO markers."""
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
            source = f.read()
        assert "TODO" not in source

    def test_no_fixme(self) -> None:
        """Module should contain no FIXME markers."""
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
            source = f.read()
        assert "FIXME" not in source

    def test_no_hack(self) -> None:
        """Module should contain no HACK markers."""
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
            source = f.read()
        assert "HACK" not in source

    def test_no_xxx(self) -> None:
        """Module should contain no XXX markers."""
        with open(
            TestArchitectureCompliance.MODULE_PATH,
            encoding="utf-8",
        ) as f:
            source = f.read()
        assert "XXX" not in source


# ===========================================================================
# 23. Module Docstring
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
# 24. Provider Protocol Compliance
# ===========================================================================


class TestProviderProtocolCompliance:
    """Tests for RendererProvider protocol compliance."""

    def test_satisfies_protocol(self) -> None:
        """RustRendererProvider should satisfy RendererProvider."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"
            provider = RustRendererProvider()
            assert isinstance(provider, RendererProvider)

    def test_has_render_method(self) -> None:
        """Should have a render() method."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"
            provider = RustRendererProvider()
            assert hasattr(provider, "render")
            assert callable(provider.render)

    def test_render_signature_matches_protocol(self) -> None:
        """render() should have the correct signature."""
        import inspect

        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"
            provider = RustRendererProvider()

            sig = inspect.signature(provider.render)
            params = list(sig.parameters.keys())
            # Instance methods: 'self' is not in the signature
            # when accessed via instance
            assert "request" in params
            assert "progress_callback" in params


# ===========================================================================
# 25. Configurable Executable Path
# ===========================================================================


class TestConfigurableExecutablePath:
    """Tests for configurable executable path."""

    def test_explicit_path_used(self) -> None:
        """Explicit executable_path should be used."""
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

    def test_search_paths_used_when_no_explicit(self) -> None:
        """Should search search_paths when no explicit path."""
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
                    .endswith(
                        DEFAULT_EXECUTABLE_NAME,
                    )
                ):
                    return True
                return real_is_file(self_p)

            def patched_exists(self_p: pathlib.Path) -> bool:
                if (
                    str(self_p)
                    .replace("\\", "/")
                    .endswith(
                        DEFAULT_EXECUTABLE_NAME,
                    )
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

    def test_path_priority_explicit_over_search(self) -> None:
        """Explicit path should take priority over search_paths."""
        with patch(
            "docshort.renderer.providers.rust_provider.Path",
        ) as mock_path_cls:
            mock_path = MagicMock()
            mock_path.exists.return_value = True
            mock_path.is_file.return_value = True
            mock_path.resolve.return_value = mock_path
            mock_path.__str__ = lambda s: "/explicit"
            mock_path_cls.return_value = mock_path

            config = RustProviderConfig(
                executable_path="/explicit",
                search_paths=(pathlib.Path("/opt"),),
            )
            provider = RustRendererProvider(config=config)
            result = provider.discover_executable()
            assert result == "/explicit"


# ===========================================================================
# 26. Repeated Calls
# ===========================================================================


class TestRepeatedCalls:
    """Tests for repeated render() calls."""

    def test_repeated_renders_succeed(self) -> None:
        """Should succeed on repeated calls."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                for _ in range(5):
                    result = provider.render(request)
                    assert isinstance(result, RendererResult)

    def test_repeated_renders_all_succeed(self) -> None:
        """All repeated calls should return success=True."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                for _ in range(3):
                    result = provider.render(request)
                    assert result.success is True


# ===========================================================================
# 27. Deterministic Output
# ===========================================================================


class TestDeterministicOutput:
    """Tests for deterministic output."""

    def test_same_request_same_result_structure(self) -> None:
        """Same request should produce same result structure."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(
                    output_path="/out.mp4",
                    total_frames=36,
                ),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                r1 = provider.render(request)
                r2 = provider.render(request)

                assert r1.success == r2.success
                assert r1.output_path == r2.output_path
                assert r1.total_frames == r2.total_frames


# ===========================================================================
# 28. Edge Cases
# ===========================================================================


class TestEdgeCases:
    """Tests for edge cases."""

    def test_empty_stderr_on_error(self) -> None:
        """Should handle empty stderr on non-zero exit."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="",
                stderr="",
                returncode=1,
            )

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    return_value=mock_result,
                ),
                pytest.raises(
                    RendererProviderError,
                    match="Unknown error",
                ),
            ):
                provider.render(request)

    def test_large_options_dict(self) -> None:
        """Should handle large options dictionaries."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            options = {f"key_{i}": i for i in range(100)}
            request = _make_request(options=options)

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                call_args = mock_run.call_args
                cmd = call_args[0][0]
                assert "--options" in cmd

    def test_unicode_in_paths(self) -> None:
        """Should handle unicode characters in paths."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request(
                input_path="/tmp/日本語.aitl.json",
                output_path="/tmp/-output.mp4",
            )

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                call_args = mock_run.call_args
                cmd = call_args[0][0]
                assert "/tmp/日本語.aitl.json" in cmd

    def test_no_total_frames_in_response(self) -> None:
        """Should handle response without total_frames."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            response_data = {
                "success": True,
                "output_path": "/out.mp4",
                "duration_seconds": 1.0,
            }
            mock_result = _mock_subprocess_run(
                stdout=json.dumps(response_data, sort_keys=True),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.total_frames is None

    def test_zero_exit_with_error_json(self) -> None:
        """Should handle success exit code with error JSON."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_error_response("render failed"),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)
                assert result.success is False

    def test_config_none_uses_defaults(self) -> None:
        """Passing config=None should use default config."""
        provider = RustRendererProvider(config=None)
        assert provider.config.timeout_seconds == DEFAULT_TIMEOUT_SECONDS
        assert provider.config.render_flag == DEFAULT_RENDER_FLAG


# ===========================================================================
# 29. Subprocess Arguments
# ===========================================================================


class TestSubprocessArguments:
    """Tests for subprocess.run arguments."""

    def test_capture_output_enabled(self) -> None:
        """Subprocess should use capture_output=True."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                kwargs = mock_run.call_args[1]
                assert kwargs.get("capture_output") is True

    def test_text_mode_enabled(self) -> None:
        """Subprocess should use text=True."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                kwargs = mock_run.call_args[1]
                assert kwargs.get("text") is True

    def test_timeout_passed_to_subprocess(self) -> None:
        """Timeout should be passed to subprocess.run."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            config = RustProviderConfig(timeout_seconds=42.0)
            provider = RustRendererProvider(config=config)
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ) as mock_run:
                provider.render(request)

                kwargs = mock_run.call_args[1]
                assert kwargs.get("timeout") == 42.0


# ===========================================================================
# 30. Validate Executable Edge Cases
# ===========================================================================


class TestValidateExecutableEdgeCases:
    """Additional edge cases for executable validation."""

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

    def test_validate_missing_after_discover(self) -> None:
        """Should raise when executable disappears after discovery."""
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
                mock_path.exists.return_value = False
                mock_path_cls.return_value = mock_path

                with pytest.raises(
                    RendererProviderError,
                    match="not found",
                ):
                    provider.validate_executable()


# ===========================================================================
# 31. Version Detection Edge Cases
# ===========================================================================


class TestVersionDetectionEdgeCases:
    """Additional edge cases for version detection."""

    def test_version_detection_timeout(self) -> None:
        """Version detection should handle timeout."""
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

    def test_version_detection_os_error(self) -> None:
        """Version detection should handle OS errors."""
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
# 32. Health Check Edge Cases
# ===========================================================================


class TestHealthCheckEdgeCases:
    """Additional edge cases for health check."""

    def test_health_check_timeout(self) -> None:
        """Health check should handle timeout."""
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
        """Health check should handle OS errors."""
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
# 33. Threading and Concurrency
# ===========================================================================


class TestThreading:
    """Tests for threading behavior."""

    def test_cancel_event_is_thread_safe(self) -> None:
        """Cancel event should be a threading.Event."""
        provider = RustRendererProvider()
        assert isinstance(provider._cancel_event, threading.Event)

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
# 34. Metadata Deep Copy
# ===========================================================================


class TestMetadataDeepCopy:
    """Tests for metadata deep copy in results."""

    def test_metadata_not_shared_with_response(self) -> None:
        """Result metadata should not share references with response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            original_metadata = {"key": "value"}
            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(
                    metadata=original_metadata,
                ),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)

            assert result.metadata is not None
            assert result.metadata is not original_metadata

    def test_metadata_dict_independence(self) -> None:
        """Mutating result metadata should not affect response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            metadata = {"key": "value"}
            mock_result = _mock_subprocess_run(
                stdout=_make_success_response(
                    metadata=metadata,
                ),
                stderr="",
                returncode=0,
            )

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                result = provider.render(request)

            # Metadata should be a new dict
            assert result.metadata is not None
            result.metadata["new_key"] = "new_value"
            assert "new_key" not in metadata


# ===========================================================================
# 35. Progress Line Edge Cases
# ===========================================================================


class TestProgressEdgeCases:
    """Additional edge cases for progress parsing."""

    def test_progress_with_missing_fields(self) -> None:
        """Should handle progress lines with missing fields."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            progress_line = json.dumps(
                {"type": "progress"},
            )
            stdout = progress_line + "\n" + _make_success_response()
            mock_result = _mock_subprocess_run(
                stdout=stdout,
                stderr="",
                returncode=0,
            )

            received: list[RendererProgress] = []

            with patch(
                "docshort.renderer.providers.rust_provider.subprocess.run",
                return_value=mock_result,
            ):
                provider.render(
                    request,
                    progress_callback=lambda p: received.append(p),
                )

            assert len(received) == 1
            assert received[0].stage == "unknown"
            assert received[0].current == 0
            assert received[0].total == 0

    def test_empty_stdout_with_success(self) -> None:
        """Should handle empty stdout with success response."""
        with patch(
            "docshort.renderer.providers.rust_provider.shutil.which",
        ) as mock_which:
            mock_which.return_value = "/usr/bin/docshort-renderer"

            provider = RustRendererProvider()
            request = _make_request()

            mock_result = _mock_subprocess_run(
                stdout="",
                stderr="",
                returncode=0,
            )

            with (
                patch(
                    "docshort.renderer.providers.rust_provider.subprocess.run",
                    return_value=mock_result,
                ),
                pytest.raises(RendererProviderError),
            ):
                provider.render(request)
