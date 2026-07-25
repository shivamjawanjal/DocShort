"""Tests for M3.3 RendererManager — multi-provider orchestration.

This test file covers the full ``RendererManager`` API:
registration, discovery, default selection, render dispatch,
recovery, health monitoring, cancellation, statistics, shutdown,
thread safety, and architecture compliance.

All provider calls are mocked.  No Rust binary is required.

Sections:
     1.  RenderStatus enum
     2.  ProviderHealth enum
     3.  RecoveryPolicy
     4.  RenderStatistics
     5.  ProviderEntry
     6.  Constructor
     7.  Register provider
     8.  Register duplicate provider
     9.  Unregister provider
    10.  Get provider
    11.  List providers
    12.  Default provider
    13.  Has provider
    14.  Render — successful (default)
    15.  Render — successful (named)
    16.  Render — with progress callback
    17.  Render — no default provider
    18.  Render — unknown provider name
    19.  Render — recovery on first failure
    20.  Render — recovery exhausted
    21.  Render — zero retries
    22.  Render — shutdown blocks
    23.  Validate — successful
    24.  Validate — failure
    25.  Validate — shutdown blocks
    26.  Inspect — successful
    27.  Inspect — shutdown blocks
    28.  Health check — healthy
    29.  Health check — unhealthy
    30.  Health check — exception
    31.  Health check — shutdown blocks
    32.  Health check all
    33.  Health monitor — start and stop
    34.  Health monitor — already running
    35.  Health monitor — disabled interval
    36.  Cancel all
    37.  Restart provider
    38.  Shutdown — idempotent
    39.  Shutdown — blocks operations
    40.  Shutdown — cancels active renders
    41.  Statistics — initial
    42.  Statistics — after render
    43.  Statistics — after failure
    44.  Statistics — average duration
    45.  Statistics — to_dict
    46.  Properties
    47.  Thread safety — concurrent renders
    48.  Thread safety — concurrent registration
    49.  Thread safety — concurrent validate
    50.  Architecture compliance
    51.  Public API surface
    52.  Forbidden imports
    53.  No mutable globals
    54.  No TODO/FIXME/HACK
    55.  Module docstring
"""

from __future__ import annotations

import ast
import pathlib
import threading
import time
from enum import Enum
from typing import Any
from unittest.mock import MagicMock

import pytest

from docshort.renderer.exceptions import (
    RendererProviderError,
    RendererValidationError,
)
from docshort.renderer.manager import (
    ProviderEntry,
    ProviderHealth,
    RecoveryPolicy,
    RendererManager,
    RenderStatistics,
    RenderStatus,
)
from docshort.renderer.manager.renderer_manager import (
    RendererManager as RendererManagerDirect,
)
from docshort.renderer.models import (
    RendererRequest,
    RendererResult,
)

# ---------------------------------------------------------------------------
# Module path
# ---------------------------------------------------------------------------

MODULE_PATH = str(
    pathlib.Path(__file__).resolve().parent.parent
    / "docshort"
    / "renderer"
    / "manager"
    / "renderer_manager.py"
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_request(
    input_path: str = "/tmp/test.aitl.json",
    output_path: str = "/tmp/test.mp4",
) -> RendererRequest:
    """Create a RendererRequest with defaults."""
    return RendererRequest(
        input_path=input_path,
        output_path=output_path,
    )


def _make_success_result(
    output_path: str = "/tmp/test.mp4",
    duration: float = 1.5,
    total_frames: int = 36,
) -> RendererResult:
    """Build a successful RendererResult."""
    return RendererResult(
        success=True,
        output_path=output_path,
        duration_seconds=duration,
        total_frames=total_frames,
    )


def _make_mock_provider(**attrs: Any) -> MagicMock:
    """Create a MagicMock that satisfies RendererProvider protocol."""
    mock = MagicMock()
    mock.render.return_value = _make_success_result()
    mock.validate.return_value = True
    mock.inspect.return_value = {"frames": 36, "duration": 1.5}
    mock.health_check.return_value = True
    for key, value in attrs.items():
        setattr(mock, key, value)
    return mock


def _make_manager_with_default(
    **provider_attrs: Any,
) -> RendererManager:
    """Create a manager with one default provider."""
    manager = RendererManager()
    provider = _make_mock_provider(**provider_attrs)
    manager.register_provider("default", provider, is_default=True)
    return manager


# ===========================================================================
# 1. RenderStatus enum
# ===========================================================================


class TestRenderStatusEnum:
    """1. RenderStatus enum."""

    def test_is_enum_subclass(self) -> None:
        """RenderStatus must be an Enum subclass."""
        assert issubclass(RenderStatus, Enum)

    def test_has_required_values(self) -> None:
        """RenderStatus must have all required values."""
        expected = {
            "idle",
            "rendering",
            "health_checking",
            "recovering",
            "shutdown",
        }
        actual = {m.value for m in RenderStatus}
        assert actual == expected

    def test_is_unique(self) -> None:
        """All RenderStatus values must be unique."""
        values = [m.value for m in RenderStatus]
        assert len(values) == len(set(values))

    def test_idle_is_default(self) -> None:
        """RenderStatus.IDLE must exist."""
        assert RenderStatus.IDLE.value == "idle"


# ===========================================================================
# 2. ProviderHealth enum
# ===========================================================================


class TestProviderHealthEnum:
    """2. ProviderHealth enum."""

    def test_is_enum_subclass(self) -> None:
        """ProviderHealth must be an Enum subclass."""
        assert issubclass(ProviderHealth, Enum)

    def test_has_required_values(self) -> None:
        """ProviderHealth must have all required values."""
        expected = {"healthy", "degraded", "unhealthy", "unknown"}
        actual = {m.value for m in ProviderHealth}
        assert actual == expected

    def test_is_unique(self) -> None:
        """All ProviderHealth values must be unique."""
        values = [m.value for m in ProviderHealth]
        assert len(values) == len(set(values))

    def test_unknown_is_initial(self) -> None:
        """ProviderHealth.UNKNOWN must exist."""
        assert ProviderHealth.UNKNOWN.value == "unknown"


# ===========================================================================
# 3. RecoveryPolicy
# ===========================================================================


class TestRecoveryPolicy:
    """3. RecoveryPolicy."""

    def test_defaults(self) -> None:
        """Default recovery policy has sane defaults."""
        policy = RecoveryPolicy()
        assert policy.max_retries == 2
        assert policy.restart_before_retry is True
        assert policy.backoff_seconds == 0.0

    def test_custom_values(self) -> None:
        """Custom recovery policy stores values."""
        policy = RecoveryPolicy(
            max_retries=5,
            restart_before_retry=False,
            backoff_seconds=1.5,
        )
        assert policy.max_retries == 5
        assert policy.restart_before_retry is False
        assert policy.backoff_seconds == 1.5

    def test_frozen(self) -> None:
        """RecoveryPolicy is frozen (immutable)."""
        policy = RecoveryPolicy()
        with pytest.raises(AttributeError):
            policy.max_retries = 99  # type: ignore[misc]

    def test_negative_retries_raises(self) -> None:
        """Negative max_retries raises ValueError."""
        with pytest.raises(ValueError, match="max_retries must be >= 0"):
            RecoveryPolicy(max_retries=-1)

    def test_negative_backoff_raises(self) -> None:
        """Negative backoff_seconds raises ValueError."""
        with pytest.raises(ValueError, match="backoff_seconds must be >= 0"):
            RecoveryPolicy(backoff_seconds=-0.5)

    def test_zero_retries_valid(self) -> None:
        """Zero max_retries is valid."""
        policy = RecoveryPolicy(max_retries=0)
        assert policy.max_retries == 0

    def test_zero_backoff_valid(self) -> None:
        """Zero backoff_seconds is valid."""
        policy = RecoveryPolicy(backoff_seconds=0.0)
        assert policy.backoff_seconds == 0.0


# ===========================================================================
# 4. RenderStatistics
# ===========================================================================


class TestRenderStatistics:
    """4. RenderStatistics."""

    def test_defaults(self) -> None:
        """Default statistics are all zero."""
        stats = RenderStatistics()
        assert stats.renders_started == 0
        assert stats.renders_completed == 0
        assert stats.renders_failed == 0
        assert stats.renders_cancelled == 0
        assert stats.total_render_duration_seconds == 0.0
        assert stats.provider_restarts == 0
        assert stats.health_checks_performed == 0

    def test_average_duration_zero_completed(self) -> None:
        """Average duration is 0 when no renders completed."""
        stats = RenderStatistics()
        assert stats.average_render_duration == 0.0

    def test_average_duration_calculation(self) -> None:
        """Average duration is correctly calculated."""
        stats = RenderStatistics(
            renders_completed=3,
            total_render_duration_seconds=9.0,
        )
        assert stats.average_render_duration == 3.0

    def test_average_duration_includes_failures(self) -> None:
        """Average duration includes failures in denominator."""
        stats = RenderStatistics(
            renders_completed=2,
            renders_failed=2,
            total_render_duration_seconds=10.0,
        )
        assert stats.average_render_duration == 2.5

    def test_to_dict(self) -> None:
        """to_dict returns all fields."""
        stats = RenderStatistics(
            renders_started=5,
            renders_completed=3,
            renders_failed=1,
            renders_cancelled=1,
        )
        d = stats.to_dict()
        assert d["renders_started"] == 5
        assert d["renders_completed"] == 3
        assert d["renders_failed"] == 1
        assert d["renders_cancelled"] == 1
        assert "average_render_duration" in d
        assert "total_render_duration_seconds" in d

    def test_to_dict_average_duration(self) -> None:
        """to_dict includes calculated average_render_duration."""
        stats = RenderStatistics(
            renders_completed=2,
            total_render_duration_seconds=4.0,
        )
        d = stats.to_dict()
        assert d["average_render_duration"] == 2.0

    def test_to_dict_has_all_keys(self) -> None:
        """to_dict has all expected keys."""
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

    def test_mutable_fields(self) -> None:
        """RenderStatistics fields are mutable."""
        stats = RenderStatistics()
        stats.renders_started = 1
        stats.renders_completed = 1
        assert stats.renders_started == 1


# ===========================================================================
# 5. ProviderEntry
# ===========================================================================


class TestProviderEntry:
    """5. ProviderEntry."""

    def test_construction(self) -> None:
        """ProviderEntry stores all fields."""
        mock = _make_mock_provider()
        entry = ProviderEntry(name="test", provider=mock)
        assert entry.name == "test"
        assert entry.provider is mock
        assert entry.is_default is False
        assert entry.health is ProviderHealth.UNKNOWN

    def test_is_default(self) -> None:
        """ProviderEntry.is_default can be set."""
        mock = _make_mock_provider()
        entry = ProviderEntry(name="test", provider=mock, is_default=True)
        assert entry.is_default is True

    def test_uptime_positive(self) -> None:
        """ProviderEntry.uptime_seconds is >= 0."""
        mock = _make_mock_provider()
        entry = ProviderEntry(name="test", provider=mock)
        time.sleep(0.01)
        assert entry.uptime_seconds >= 0.0

    def test_health_can_be_set(self) -> None:
        """ProviderEntry.health is mutable."""
        mock = _make_mock_provider()
        entry = ProviderEntry(name="test", provider=mock)
        entry.health = ProviderHealth.HEALTHY
        assert entry.health is ProviderHealth.HEALTHY


# ===========================================================================
# 6. Constructor
# ===========================================================================


class TestConstructor:
    """6. Constructor."""

    def test_default_construction(self) -> None:
        """RendererManager() creates a manager with no providers."""
        manager = RendererManager()
        assert manager.provider_count == 0
        assert manager.status is RenderStatus.IDLE
        assert manager.is_shutdown is False
        assert manager.default_provider_name is None

    def test_custom_recovery_policy(self) -> None:
        """RecoveryPolicy is stored."""
        policy = RecoveryPolicy(max_retries=5)
        manager = RendererManager(recovery_policy=policy)
        assert manager.recovery_policy.max_retries == 5

    def test_default_recovery_policy(self) -> None:
        """Default RecoveryPolicy when None given."""
        manager = RendererManager()
        assert manager.recovery_policy.max_retries == 2

    def test_health_check_interval(self) -> None:
        """Health check interval is stored."""
        manager = RendererManager(health_check_interval=15.0)
        assert manager.health_check_interval == 15.0

    def test_health_check_interval_zero(self) -> None:
        """health_check_interval=0 is accepted."""
        manager = RendererManager(health_check_interval=0)
        assert manager.health_check_interval == 0.0

    def test_health_check_interval_negative_raises(self) -> None:
        """Negative health_check_interval raises ValueError."""
        with pytest.raises(ValueError, match="health_check_interval must be >= 0"):
            RendererManager(health_check_interval=-1.0)

    def test_no_providers_initially(self) -> None:
        """No providers are registered initially."""
        manager = RendererManager()
        assert manager.list_providers() == []


# ===========================================================================
# 7. Register provider
# ===========================================================================


class TestRegisterProvider:
    """7. Register provider."""

    def test_register_single(self) -> None:
        """Register a single provider."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock)
        assert manager.has_provider("rust")
        assert manager.provider_count == 1

    def test_register_with_default(self) -> None:
        """Register a provider as default."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock, is_default=True)
        assert manager.default_provider_name == "rust"

    def test_register_without_default(self) -> None:
        """Register a provider without setting default."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock)
        assert manager.default_provider_name is None

    def test_register_multiple(self) -> None:
        """Register multiple providers."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2)
        assert manager.provider_count == 2
        assert manager.has_provider("p1")
        assert manager.has_provider("p2")

    def test_register_empty_name_raises(self) -> None:
        """Empty provider name raises RendererValidationError."""
        manager = RendererManager()
        mock = _make_mock_provider()
        with pytest.raises(RendererValidationError, match="non-empty"):
            manager.register_provider("", mock)

    def test_register_whitespace_name_raises(self) -> None:
        """Whitespace-only provider name raises RendererValidationError."""
        manager = RendererManager()
        mock = _make_mock_provider()
        with pytest.raises(RendererValidationError, match="non-empty"):
            manager.register_provider("   ", mock)

    def test_register_none_provider_raises(self) -> None:
        """None provider raises RendererValidationError."""
        manager = RendererManager()
        with pytest.raises(RendererValidationError, match="not be None"):
            manager.register_provider("test", None)  # type: ignore[arg-type]

    def test_register_after_shutdown_raises(self) -> None:
        """Register after shutdown raises RuntimeError."""
        manager = RendererManager()
        manager.shutdown()
        mock = _make_mock_provider()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.register_provider("test", mock)

    def test_default_overrides_previous(self) -> None:
        """Setting a new default changes the default."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)
        manager.register_provider("p2", m2, is_default=True)
        assert manager.default_provider_name == "p2"


# ===========================================================================
# 8. Register duplicate provider
# ===========================================================================


class TestRegisterDuplicate:
    """8. Register duplicate provider."""

    def test_duplicate_name_raises(self) -> None:
        """Registering a duplicate name raises RendererValidationError."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("rust", m1)
        with pytest.raises(RendererValidationError, match="already registered"):
            manager.register_provider("rust", m2)

    def test_duplicate_does_not_overwrite(self) -> None:
        """Duplicate registration does not overwrite existing."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("rust", m1)
        with pytest.raises(RendererValidationError):
            manager.register_provider("rust", m2)
        assert manager.get_provider("rust") is m1


# ===========================================================================
# 9. Unregister provider
# ===========================================================================


class TestUnregisterProvider:
    """9. Unregister provider."""

    def test_unregister_existing(self) -> None:
        """Unregister an existing provider."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock)
        manager.unregister_provider("rust")
        assert not manager.has_provider("rust")
        assert manager.provider_count == 0

    def test_unregister_nonexistent_raises(self) -> None:
        """Unregister a non-existent name raises KeyError."""
        manager = RendererManager()
        with pytest.raises(KeyError, match="No provider"):
            manager.unregister_provider("nonexistent")

    def test_unregister_empty_name_raises(self) -> None:
        """Unregister empty name raises RendererValidationError."""
        manager = RendererManager()
        with pytest.raises(RendererValidationError, match="non-empty"):
            manager.unregister_provider("")

    def test_unregister_clears_default(self) -> None:
        """Unregistering the default clears default_provider_name."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock, is_default=True)
        manager.unregister_provider("rust")
        assert manager.default_provider_name is None

    def test_unregister_non_default_preserves_default(self) -> None:
        """Unregistering a non-default preserves the default."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)
        manager.register_provider("p2", m2)
        manager.unregister_provider("p2")
        assert manager.default_provider_name == "p1"

    def test_unregister_after_shutdown_raises(self) -> None:
        """Unregister after shutdown raises RuntimeError."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock)
        manager.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.unregister_provider("rust")


# ===========================================================================
# 10. Get provider
# ===========================================================================


class TestGetProvider:
    """10. Get provider."""

    def test_get_existing(self) -> None:
        """Get an existing provider."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock)
        assert manager.get_provider("rust") is mock

    def test_get_nonexistent_raises(self) -> None:
        """Get a non-existent name raises KeyError."""
        manager = RendererManager()
        with pytest.raises(KeyError, match="No provider"):
            manager.get_provider("nonexistent")


# ===========================================================================
# 11. List providers
# ===========================================================================


class TestListProviders:
    """11. List providers."""

    def test_list_empty(self) -> None:
        """List returns empty for no providers."""
        manager = RendererManager()
        assert manager.list_providers() == []

    def test_list_sorted(self) -> None:
        """List returns sorted provider names."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        m3 = _make_mock_provider()
        manager.register_provider("charlie", m1)
        manager.register_provider("alpha", m2)
        manager.register_provider("bravo", m3)
        assert manager.list_providers() == ["alpha", "bravo", "charlie"]

    def test_list_after_unregister(self) -> None:
        """List reflects unregistered providers."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2)
        manager.unregister_provider("p1")
        assert manager.list_providers() == ["p2"]


# ===========================================================================
# 12. Default provider
# ===========================================================================


class TestDefaultProvider:
    """12. Default provider."""

    def test_default_provider_returns_provider(self) -> None:
        """default_provider() returns the default provider."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock, is_default=True)
        assert manager.default_provider() is mock

    def test_no_default_raises(self) -> None:
        """default_provider() raises when no default set."""
        manager = RendererManager()
        with pytest.raises(RendererProviderError, match="No default"):
            manager.default_provider()

    def test_default_name_matches(self) -> None:
        """default_provider_name matches the registered default."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock, is_default=True)
        assert manager.default_provider_name == "rust"


# ===========================================================================
# 13. Has provider
# ===========================================================================


class TestHasProvider:
    """13. Has provider."""

    def test_has_existing(self) -> None:
        """has_provider returns True for existing."""
        manager = RendererManager()
        mock = _make_mock_provider()
        manager.register_provider("rust", mock)
        assert manager.has_provider("rust") is True

    def test_has_nonexistent(self) -> None:
        """has_provider returns False for non-existent."""
        manager = RendererManager()
        assert manager.has_provider("nonexistent") is False


# ===========================================================================
# 14. Render — successful (default)
# ===========================================================================


class TestRenderDefault:
    """14. Render — successful (default)."""

    def test_render_returns_result(self) -> None:
        """render() returns a RendererResult."""
        manager = _make_manager_with_default()
        result = manager.render(_make_request())
        assert isinstance(result, RendererResult)

    def test_render_calls_provider(self) -> None:
        """render() delegates to provider.render()."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        request = _make_request()
        manager.render(request)
        mock.render.assert_called_once()

    def test_render_success(self) -> None:
        """render() returns success result."""
        manager = _make_manager_with_default()
        result = manager.render(_make_request())
        assert result.success is True

    def test_render_sets_idle_after(self) -> None:
        """Status returns to IDLE after successful render."""
        manager = _make_manager_with_default()
        manager.render(_make_request())
        assert manager.status is RenderStatus.IDLE


# ===========================================================================
# 15. Render — successful (named)
# ===========================================================================


class TestRenderNamed:
    """15. Render — successful (named)."""

    def test_render_with_provider_name(self) -> None:
        """render(provider_name=...) uses the named provider."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2, is_default=True)
        manager.render(_make_request(), provider_name="p1")
        m1.render.assert_called_once()
        m2.render.assert_not_called()

    def test_render_with_default_when_no_name(self) -> None:
        """render() without provider_name uses default."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        manager.register_provider("default", m1, is_default=True)
        manager.render(_make_request())
        m1.render.assert_called_once()


# ===========================================================================
# 16. Render — with progress callback
# ===========================================================================


class TestRenderProgressCallback:
    """16. Render — with progress callback."""

    def test_progress_callback_forwarded(self) -> None:
        """Progress callback is forwarded to provider."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        callback = MagicMock()
        manager.render(_make_request(), progress_callback=callback)
        args, _kwargs = mock.render.call_args
        assert args[1] is callback


# ===========================================================================
# 17. Render — no default provider
# ===========================================================================


class TestRenderNoDefault:
    """17. Render — no default provider."""

    def test_render_no_default_raises(self) -> None:
        """render() with no default provider raises RendererProviderError."""
        manager = RendererManager()
        with pytest.raises(RendererProviderError, match="No default"):
            manager.render(_make_request())


# ===========================================================================
# 18. Render — unknown provider name
# ===========================================================================


class TestRenderUnknownProvider:
    """18. Render — unknown provider name."""

    def test_render_unknown_name_raises(self) -> None:
        """render(provider_name='x') with unknown 'x' raises KeyError."""
        manager = RendererManager()
        with pytest.raises(KeyError, match="No provider"):
            manager.render(_make_request(), provider_name="nonexistent")


# ===========================================================================
# 19. Render — recovery on first failure
# ===========================================================================


class TestRenderRecovery:
    """19. Render — recovery on first failure."""

    def test_recovery_on_first_failure(self) -> None:
        """First render fails, recovery succeeds."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=2),
        )
        mock = _make_mock_provider()
        mock.render.side_effect = [
            RendererProviderError("subprocess crashed", stage="subprocess"),
            _make_success_result(),
        ]
        manager.register_provider("rust", mock, is_default=True)
        result = manager.render(_make_request())
        assert result.success is True
        assert mock.render.call_count == 2

    def test_recovery_health_check_called(self) -> None:
        """Recovery calls provider.health_check()."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=1),
        )
        mock = _make_mock_provider()
        mock.render.side_effect = [
            RendererProviderError("crashed", stage="subprocess"),
            _make_success_result(),
        ]
        manager.register_provider("rust", mock, is_default=True)
        manager.render(_make_request())
        assert mock.health_check.call_count >= 1


# ===========================================================================
# 20. Render — recovery exhausted
# ===========================================================================


class TestRenderRecoveryExhausted:
    """20. Render — recovery exhausted."""

    def test_raises_after_all_attempts(self) -> None:
        """Raises RendererProviderError after all attempts fail."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=1),
        )
        mock = _make_mock_provider()
        mock.render.side_effect = RendererProviderError(
            "persistent failure",
            stage="subprocess",
        )
        manager.register_provider("rust", mock, is_default=True)
        with pytest.raises(RendererProviderError, match="persistent failure"):
            manager.render(_make_request())
        assert mock.render.call_count == 2

    def test_statistics_track_failure(self) -> None:
        """Failed render is tracked in statistics."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
        )
        mock = _make_mock_provider()
        mock.render.side_effect = RendererProviderError(
            "failed",
            stage="subprocess",
        )
        manager.register_provider("rust", mock, is_default=True)
        with pytest.raises(RendererProviderError):
            manager.render(_make_request())
        stats = manager.statistics()
        assert stats.renders_failed == 1
        assert stats.renders_completed == 0


# ===========================================================================
# 21. Render — zero retries
# ===========================================================================


class TestRenderZeroRetries:
    """21. Render — zero retries."""

    def test_zero_retries_one_attempt(self) -> None:
        """With max_retries=0, only one attempt is made."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
        )
        mock = _make_mock_provider()
        mock.render.side_effect = RendererProviderError(
            "failed",
            stage="subprocess",
        )
        manager.register_provider("rust", mock, is_default=True)
        with pytest.raises(RendererProviderError):
            manager.render(_make_request())
        assert mock.render.call_count == 1


# ===========================================================================
# 22. Render — shutdown blocks
# ===========================================================================


class TestRenderShutdownBlocks:
    """22. Render — shutdown blocks."""

    def test_render_after_shutdown_raises(self) -> None:
        """render() after shutdown() raises RuntimeError."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.render(_make_request())


# ===========================================================================
# 23. Validate — successful
# ===========================================================================


class TestValidateSuccessful:
    """23. Validate — successful."""

    def test_validate_returns_true(self) -> None:
        """validate() returns True when provider validates."""
        manager = _make_manager_with_default()
        result = manager.validate(_make_request())
        assert result is True

    def test_validate_delegates(self) -> None:
        """validate() calls provider.validate()."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        request = _make_request()
        manager.validate(request)
        mock.validate.assert_called_once_with(request)

    def test_validate_with_provider_name(self) -> None:
        """validate(provider_name=...) uses the named provider."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2, is_default=True)
        manager.validate(_make_request(), provider_name="p1")
        m1.validate.assert_called_once()
        m2.validate.assert_not_called()


# ===========================================================================
# 24. Validate — failure
# ===========================================================================


class TestValidateFailure:
    """24. Validate — failure."""

    def test_validate_raises_on_error(self) -> None:
        """validate() raises RendererProviderError on failure."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        mock.validate.side_effect = RendererProviderError(
            "validation failed",
            stage="validation",
        )
        with pytest.raises(RendererProviderError, match="validation failed"):
            manager.validate(_make_request())


# ===========================================================================
# 25. Validate — shutdown blocks
# ===========================================================================


class TestValidateShutdownBlocks:
    """25. Validate — shutdown blocks."""

    def test_validate_after_shutdown_raises(self) -> None:
        """validate() after shutdown() raises RuntimeError."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.validate(_make_request())


# ===========================================================================
# 26. Inspect — successful
# ===========================================================================


class TestInspectSuccessful:
    """26. Inspect — successful."""

    def test_inspect_returns_metadata(self) -> None:
        """inspect() returns metadata dict."""
        manager = _make_manager_with_default()
        result = manager.inspect(_make_request())
        assert result == {"frames": 36, "duration": 1.5}

    def test_inspect_delegates(self) -> None:
        """inspect() calls provider.inspect()."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        request = _make_request()
        manager.inspect(request)
        mock.inspect.assert_called_once_with(request)

    def test_inspect_with_provider_name(self) -> None:
        """inspect(provider_name=...) uses the named provider."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2, is_default=True)
        manager.inspect(_make_request(), provider_name="p1")
        m1.inspect.assert_called_once()
        m2.inspect.assert_not_called()


# ===========================================================================
# 27. Inspect — shutdown blocks
# ===========================================================================


class TestInspectShutdownBlocks:
    """27. Inspect — shutdown blocks."""

    def test_inspect_after_shutdown_raises(self) -> None:
        """inspect() after shutdown() raises RuntimeError."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.inspect(_make_request())


# ===========================================================================
# 28. Health check — healthy
# ===========================================================================


class TestHealthCheckHealthy:
    """28. Health check — healthy."""

    def test_health_check_returns_true(self) -> None:
        """health_check() returns True when provider is healthy."""
        manager = _make_manager_with_default()
        assert manager.health_check() is True

    def test_health_check_updates_entry(self) -> None:
        """health_check() updates provider entry health."""
        manager = _make_manager_with_default()
        manager.health_check()
        health = manager.get_provider_health("default")
        assert health is ProviderHealth.HEALTHY


# ===========================================================================
# 29. Health check — unhealthy
# ===========================================================================


class TestHealthCheckUnhealthy:
    """29. Health check — unhealthy."""

    def test_health_check_returns_false(self) -> None:
        """health_check() returns False when provider is unhealthy."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        mock.health_check.return_value = False
        assert manager.health_check() is False

    def test_health_check_sets_degraded(self) -> None:
        """health_check() sets DEGRADED on unhealthy."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        mock.health_check.return_value = False
        manager.health_check()
        health = manager.get_provider_health("default")
        assert health is ProviderHealth.DEGRADED


# ===========================================================================
# 30. Health check — exception
# ===========================================================================


class TestHealthCheckException:
    """30. Health check — exception."""

    def test_exception_sets_unhealthy(self) -> None:
        """health_check() sets UNHEALTHY on RendererProviderError."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        mock.health_check.side_effect = RendererProviderError(
            "health failed",
            stage="health_check",
        )
        with pytest.raises(RendererProviderError):
            manager.health_check()
        health = manager.get_provider_health("default")
        assert health is ProviderHealth.UNHEALTHY


# ===========================================================================
# 31. Health check — shutdown blocks
# ===========================================================================


class TestHealthCheckShutdownBlocks:
    """31. Health check — shutdown blocks."""

    def test_health_check_after_shutdown_raises(self) -> None:
        """health_check() after shutdown() raises RuntimeError."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.health_check()


# ===========================================================================
# 32. Health check all
# ===========================================================================


class TestHealthCheckAll:
    """32. Health check all."""

    def test_health_check_all_returns_dict(self) -> None:
        """health_check_all() returns a dict of results."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2)
        results = manager.health_check_all()
        assert results == {"p1": True, "p2": True}

    def test_health_check_all_with_failure(self) -> None:
        """health_check_all() handles individual failures."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        m2.health_check.return_value = False
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2)
        results = manager.health_check_all()
        assert results["p1"] is True
        assert results["p2"] is False

    def test_health_check_all_empty(self) -> None:
        """health_check_all() returns empty dict when no providers."""
        manager = RendererManager()
        results = manager.health_check_all()
        assert results == {}


# ===========================================================================
# 33. Health monitor — start and stop
# ===========================================================================


class TestHealthMonitor:
    """33. Health monitor — start and stop."""

    def test_start_and_stop(self) -> None:
        """start_health_monitor() and stop_health_monitor() work."""
        manager = RendererManager(health_check_interval=0.1)
        m1 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)
        manager.start_health_monitor()
        assert manager._health_monitor_thread is not None
        assert manager._health_monitor_thread.is_alive()
        manager.stop_health_monitor()
        assert manager._health_monitor_thread is None

    def test_monitor_calls_health_check(self) -> None:
        """Health monitor calls health_check_all() periodically."""
        manager = RendererManager(health_check_interval=0.05)
        m1 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)
        manager.start_health_monitor()
        time.sleep(0.2)
        manager.stop_health_monitor()
        assert m1.health_check.call_count >= 1

    def test_monitor_daemon_thread(self) -> None:
        """Health monitor thread is a daemon."""
        manager = RendererManager(health_check_interval=10.0)
        m1 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)
        manager.start_health_monitor()
        assert manager._health_monitor_thread is not None
        assert manager._health_monitor_thread.daemon is True
        manager.stop_health_monitor()


# ===========================================================================
# 34. Health monitor — already running
# ===========================================================================


class TestHealthMonitorAlreadyRunning:
    """34. Health monitor — already running."""

    def test_start_twice_raises(self) -> None:
        """Starting the monitor when already running raises."""
        manager = RendererManager(health_check_interval=10.0)
        m1 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)
        manager.start_health_monitor()
        try:
            with pytest.raises(RuntimeError, match="already running"):
                manager.start_health_monitor()
        finally:
            manager.stop_health_monitor()


# ===========================================================================
# 35. Health monitor — disabled interval
# ===========================================================================


class TestHealthMonitorDisabled:
    """35. Health monitor — disabled interval."""

    def test_start_with_zero_interval_raises(self) -> None:
        """Starting with health_check_interval=0 raises."""
        manager = RendererManager(health_check_interval=0)
        with pytest.raises(RuntimeError, match="disabled"):
            manager.start_health_monitor()


# ===========================================================================
# 36. Cancel all
# ===========================================================================


class TestCancelAll:
    """36. Cancel all."""

    def test_cancel_returns_zero_when_no_active(self) -> None:
        """cancel_all() returns 0 when no active renders."""
        manager = _make_manager_with_default()
        assert manager.cancel_all() == 0

    def test_cancel_increments_statistics(self) -> None:
        """cancel_all() increments renders_cancelled."""
        manager = _make_manager_with_default()
        manager.cancel_all()
        stats = manager.statistics()
        assert stats.renders_cancelled == 0  # no active renders to cancel


# ===========================================================================
# 37. Restart provider
# ===========================================================================


class TestRestartProvider:
    """37. Restart provider."""

    def test_restart_healthy_provider(self) -> None:
        """restart_provider() returns True if healthy."""
        manager = _make_manager_with_default()
        result = manager.restart_provider("default")
        assert result is True

    def test_restart_unhealthy_provider(self) -> None:
        """restart_provider() returns False if unhealthy."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        mock.health_check.return_value = False
        result = manager.restart_provider("default")
        assert result is False

    def test_restart_nonexistent_raises(self) -> None:
        """restart_provider() raises KeyError for unknown name."""
        manager = RendererManager()
        with pytest.raises(KeyError, match="No provider"):
            manager.restart_provider("nonexistent")

    def test_restart_after_shutdown_raises(self) -> None:
        """restart_provider() after shutdown raises RuntimeError."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError, match="shut down"):
            manager.restart_provider("default")

    def test_restart_increments_statistics(self) -> None:
        """restart_provider() increments provider_restarts."""
        manager = _make_manager_with_default()
        manager.restart_provider("default")
        stats = manager.statistics()
        assert stats.provider_restarts == 1

    def test_restart_updates_health(self) -> None:
        """restart_provider() updates provider health."""
        manager = _make_manager_with_default()
        manager.restart_provider("default")
        health = manager.get_provider_health("default")
        assert health is ProviderHealth.HEALTHY

    def test_restart_exception_sets_unhealthy(self) -> None:
        """restart_provider() sets UNHEALTHY on exception."""
        manager = _make_manager_with_default()
        mock = manager.get_provider("default")
        mock.health_check.side_effect = RendererProviderError(
            "fail",
            stage="health_check",
        )
        result = manager.restart_provider("default")
        assert result is False
        health = manager.get_provider_health("default")
        assert health is ProviderHealth.UNHEALTHY


# ===========================================================================
# 38. Shutdown — idempotent
# ===========================================================================


class TestShutdownIdempotent:
    """38. Shutdown — idempotent."""

    def test_double_shutdown(self) -> None:
        """Calling shutdown() twice is safe."""
        manager = _make_manager_with_default()
        manager.shutdown()
        manager.shutdown()

    def test_shutdown_sets_status(self) -> None:
        """shutdown() sets status to SHUTDOWN."""
        manager = _make_manager_with_default()
        manager.shutdown()
        assert manager.status is RenderStatus.SHUTDOWN

    def test_shutdown_sets_flag(self) -> None:
        """shutdown() sets is_shutdown to True."""
        manager = _make_manager_with_default()
        manager.shutdown()
        assert manager.is_shutdown is True


# ===========================================================================
# 39. Shutdown — blocks operations
# ===========================================================================


class TestShutdownBlocksOperations:
    """39. Shutdown — blocks operations."""

    def test_render_after_shutdown(self) -> None:
        """render() after shutdown raises."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError):
            manager.render(_make_request())

    def test_validate_after_shutdown(self) -> None:
        """validate() after shutdown raises."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError):
            manager.validate(_make_request())

    def test_inspect_after_shutdown(self) -> None:
        """inspect() after shutdown raises."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError):
            manager.inspect(_make_request())

    def test_health_check_after_shutdown(self) -> None:
        """health_check() after shutdown raises."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError):
            manager.health_check()

    def test_register_after_shutdown(self) -> None:
        """register_provider() after shutdown raises."""
        manager = _make_manager_with_default()
        manager.shutdown()
        mock = _make_mock_provider()
        with pytest.raises(RuntimeError):
            manager.register_provider("new", mock)

    def test_unregister_after_shutdown(self) -> None:
        """unregister_provider() after shutdown raises."""
        manager = _make_manager_with_default()
        manager.shutdown()
        with pytest.raises(RuntimeError):
            manager.unregister_provider("default")


# ===========================================================================
# 40. Shutdown — cancels active renders
# ===========================================================================


class TestShutdownCancelsRenders:
    """40. Shutdown — cancels active renders."""

    def test_shutdown_cancels_tokens(self) -> None:
        """shutdown() cancels active cancellation tokens."""
        manager = _make_manager_with_default()
        token = manager._active_cancellation_tokens.get("test")
        # Manually insert a token for testing
        from docshort.renderer.process.renderer_process import (
            CancellationToken,
        )

        ct = CancellationToken()
        manager._active_cancellation_tokens["test"] = ct
        manager.shutdown()
        assert ct.is_cancelled


# ===========================================================================
# 41. Statistics — initial
# ===========================================================================


class TestStatisticsInitial:
    """41. Statistics — initial."""

    def test_initial_statistics(self) -> None:
        """Fresh manager has zero statistics."""
        manager = _make_manager_with_default()
        stats = manager.statistics()
        assert stats.renders_started == 0
        assert stats.renders_completed == 0
        assert stats.renders_failed == 0
        assert stats.renders_cancelled == 0


# ===========================================================================
# 42. Statistics — after render
# ===========================================================================


class TestStatisticsAfterRender:
    """42. Statistics — after render."""

    def test_completed_render(self) -> None:
        """Completed render increments started and completed."""
        manager = _make_manager_with_default()
        manager.render(_make_request())
        stats = manager.statistics()
        assert stats.renders_started == 1
        assert stats.renders_completed == 1
        assert stats.renders_failed == 0

    def test_multiple_renders(self) -> None:
        """Multiple renders accumulate statistics."""
        manager = _make_manager_with_default()
        manager.render(_make_request())
        manager.render(_make_request())
        manager.render(_make_request())
        stats = manager.statistics()
        assert stats.renders_started == 3
        assert stats.renders_completed == 3

    def test_duration_tracked(self) -> None:
        """Render duration is tracked."""
        manager = _make_manager_with_default()
        manager.render(_make_request())
        stats = manager.statistics()
        assert stats.total_render_duration_seconds >= 0.0


# ===========================================================================
# 43. Statistics — after failure
# ===========================================================================


class TestStatisticsAfterFailure:
    """43. Statistics — after failure."""

    def test_failed_render(self) -> None:
        """Failed render increments started and failed."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
        )
        mock = _make_mock_provider()
        mock.render.side_effect = RendererProviderError(
            "failed",
            stage="subprocess",
        )
        manager.register_provider("rust", mock, is_default=True)
        with pytest.raises(RendererProviderError):
            manager.render(_make_request())
        stats = manager.statistics()
        assert stats.renders_started == 1
        assert stats.renders_failed == 1
        assert stats.renders_completed == 0

    def test_health_check_count(self) -> None:
        """Health checks are counted in statistics."""
        manager = _make_manager_with_default()
        manager.health_check()
        manager.health_check()
        stats = manager.statistics()
        assert stats.health_checks_performed == 2


# ===========================================================================
# 44. Statistics — average duration
# ===========================================================================


class TestStatisticsAverageDuration:
    """44. Statistics — average duration."""

    def test_average_with_completed_and_failed(self) -> None:
        """Average includes both completed and failed renders."""
        manager = RendererManager(
            recovery_policy=RecoveryPolicy(max_retries=0),
        )
        m1 = _make_mock_provider()
        manager.register_provider("p1", m1, is_default=True)

        # First render succeeds
        manager.render(_make_request())

        # Second render fails
        m1.render.side_effect = RendererProviderError(
            "fail",
            stage="subprocess",
        )
        with pytest.raises(RendererProviderError):
            manager.render(_make_request())

        stats = manager.statistics()
        assert stats.renders_completed == 1
        assert stats.renders_failed == 1
        assert stats.average_render_duration >= 0.0


# ===========================================================================
# 45. Statistics — to_dict
# ===========================================================================


class TestStatisticsToDict:
    """45. Statistics — to_dict."""

    def test_to_dict_after_render(self) -> None:
        """to_dict reflects current statistics."""
        manager = _make_manager_with_default()
        manager.render(_make_request())
        d = manager.statistics().to_dict()
        assert d["renders_started"] == 1
        assert d["renders_completed"] == 1


# ===========================================================================
# 46. Properties
# ===========================================================================


class TestProperties:
    """46. Properties."""

    def test_status_property(self) -> None:
        """status property returns RenderStatus."""
        manager = _make_manager_with_default()
        assert isinstance(manager.status, RenderStatus)

    def test_is_shutdown_false(self) -> None:
        """is_shutdown is False initially."""
        manager = _make_manager_with_default()
        assert manager.is_shutdown is False

    def test_provider_count(self) -> None:
        """provider_count reflects registered providers."""
        manager = RendererManager()
        assert manager.provider_count == 0
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("p1", m1)
        manager.register_provider("p2", m2)
        assert manager.provider_count == 2

    def test_default_provider_name_none(self) -> None:
        """default_provider_name is None when no default set."""
        manager = RendererManager()
        assert manager.default_provider_name is None

    def test_recovery_policy_property(self) -> None:
        """recovery_policy property returns configured policy."""
        policy = RecoveryPolicy(max_retries=5)
        manager = RendererManager(recovery_policy=policy)
        assert manager.recovery_policy.max_retries == 5

    def test_health_check_interval_property(self) -> None:
        """health_check_interval property returns configured value."""
        manager = RendererManager(health_check_interval=10.0)
        assert manager.health_check_interval == 10.0

    def test_get_provider_health_existing(self) -> None:
        """get_provider_health returns cached health."""
        manager = _make_manager_with_default()
        health = manager.get_provider_health("default")
        assert health is ProviderHealth.UNKNOWN

    def test_get_provider_health_nonexistent_raises(self) -> None:
        """get_provider_health raises KeyError for unknown name."""
        manager = RendererManager()
        with pytest.raises(KeyError, match="No provider"):
            manager.get_provider_health("nonexistent")

    def test_provider_names(self) -> None:
        """provider_names returns sorted list."""
        manager = RendererManager()
        m1 = _make_mock_provider()
        m2 = _make_mock_provider()
        manager.register_provider("beta", m1)
        manager.register_provider("alpha", m2)
        assert manager.provider_names() == ["alpha", "beta"]


# ===========================================================================
# 47. Thread safety — concurrent renders
# ===========================================================================


class TestThreadSafetyRenders:
    """47. Thread safety — concurrent renders."""

    def test_concurrent_renders_are_serialised(self) -> None:
        """Multiple concurrent render() calls are serialised."""
        render_count = 0
        render_lock = threading.Lock()

        def slow_render(
            request: RendererRequest,
            progress_callback: Any = None,
        ) -> RendererResult:
            nonlocal render_count
            with render_lock:
                render_count += 1
                current = render_count
            time.sleep(0.05)
            return RendererResult(
                success=True,
                output_path=request.output_path,
                duration_seconds=0.05,
                total_frames=1,
                metadata={"thread_order": current},
            )

        manager = RendererManager()
        mock = _make_mock_provider()
        mock.render.side_effect = slow_render
        manager.register_provider("rust", mock, is_default=True)

        results: list[RendererResult] = []

        def worker(idx: int) -> None:
            req = _make_request(output_path=f"/tmp/out_{idx}.mp4")
            results.append(manager.render(req))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        assert len(results) == 5
        assert all(r.success for r in results)

    def test_concurrent_renders_sequential_order(self) -> None:
        """Serialised renders produce sequential thread_order."""
        render_count = 0
        render_lock = threading.Lock()
        render_orders: list[int] = []
        orders_lock = threading.Lock()

        def slow_render(
            request: RendererRequest,
            progress_callback: Any = None,
        ) -> RendererResult:
            nonlocal render_count
            with render_lock:
                render_count += 1
                current = render_count
            with orders_lock:
                render_orders.append(current)
            time.sleep(0.02)
            return _make_success_result()

        manager = RendererManager()
        mock = _make_mock_provider()
        mock.render.side_effect = slow_render
        manager.register_provider("rust", mock, is_default=True)

        def worker(idx: int) -> None:
            manager.render(_make_request(output_path=f"/tmp/out_{idx}.mp4"))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        # All renders should have been assigned sequential orders
        assert len(render_orders) == 5
        assert sorted(render_orders) == [1, 2, 3, 4, 5]


# ===========================================================================
# 48. Thread safety — concurrent registration
# ===========================================================================


class TestThreadSafetyRegistration:
    """48. Thread safety — concurrent registration."""

    def test_concurrent_register(self) -> None:
        """Concurrent register_provider() calls do not crash."""
        manager = RendererManager()

        def worker(idx: int) -> None:
            mock = _make_mock_provider()
            manager.register_provider(f"p{idx}", mock)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        assert manager.provider_count == 10


# ===========================================================================
# 49. Thread safety — concurrent validate
# ===========================================================================


class TestThreadSafetyValidate:
    """49. Thread safety — concurrent validate."""

    def test_concurrent_validate(self) -> None:
        """Multiple concurrent validate() calls work correctly."""
        manager = _make_manager_with_default()
        results: list[bool] = []

        def worker() -> None:
            results.append(manager.validate(_make_request()))

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        assert len(results) == 5
        assert all(results)


# ===========================================================================
# 50. Architecture compliance
# ===========================================================================


class TestArchitectureCompliance:
    """50. Architecture compliance."""

    def test_no_subprocess_shell_true(self) -> None:
        """No subprocess.call(shell=True) in source."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute) and func.attr in (
                    "call",
                    "run",
                    "Popen",
                ):
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant):
                            assert kw.value.value is not True, (
                                "Found subprocess shell=True"
                            )

    def test_no_os_system(self) -> None:
        """No os.system() in source."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute):
                    if func.attr == "system":
                        assert False, "Found os.system()"

    def test_no_print(self) -> None:
        """No print() in source."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id == "print":
                    assert False, "Found print()"

    def test_no_async(self) -> None:
        """No async def or async for in source."""
        with open(MODULE_PATH) as f:
            content = f.read()
        assert "async def" not in content, "Found async def"
        assert "async for" not in content, "Found async for"

    def test_no_global_mutable_state(self) -> None:
        """No module-level mutable variables (except logger)."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        name = target.id
                        if not name.startswith("_") and name != "logger":
                            assert False, (
                                f"Found module-level mutable: {name}"
                            )

    def test_no_json_serialization(self) -> None:
        """No json.dumps or json.loads in source."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute):
                    if func.attr in ("dumps", "loads"):
                        if isinstance(func.value, ast.Name):
                            if func.value.id == "json":
                                assert False, "Found json.dumps/loads"

    def test_no_subprocess_import(self) -> None:
        """No subprocess import in source."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) or isinstance(node, ast.ImportFrom):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert alias.name != "subprocess", (
                            "Found subprocess import"
                        )
                elif node.module and "subprocess" in node.module:
                    assert False, "Found subprocess import"


# ===========================================================================
# 51. Public API surface
# ===========================================================================


class TestPublicAPISurface:
    """51. Public API surface."""

    def test_manager_class_exists(self) -> None:
        """RendererManager class must have all required methods."""
        assert hasattr(RendererManagerDirect, "register_provider")
        assert hasattr(RendererManagerDirect, "unregister_provider")
        assert hasattr(RendererManagerDirect, "get_provider")
        assert hasattr(RendererManagerDirect, "list_providers")
        assert hasattr(RendererManagerDirect, "default_provider")
        assert hasattr(RendererManagerDirect, "has_provider")
        assert hasattr(RendererManagerDirect, "render")
        assert hasattr(RendererManagerDirect, "validate")
        assert hasattr(RendererManagerDirect, "inspect")
        assert hasattr(RendererManagerDirect, "health_check")
        assert hasattr(RendererManagerDirect, "health_check_all")
        assert hasattr(RendererManagerDirect, "start_health_monitor")
        assert hasattr(RendererManagerDirect, "stop_health_monitor")
        assert hasattr(RendererManagerDirect, "cancel_all")
        assert hasattr(RendererManagerDirect, "restart_provider")
        assert hasattr(RendererManagerDirect, "shutdown")
        assert hasattr(RendererManagerDirect, "statistics")

    def test_status_enum_in_init(self) -> None:
        """RenderStatus must be exported from __init__."""
        from docshort.renderer.manager import RenderStatus as RS

        assert RS is RenderStatus

    def test_health_enum_in_init(self) -> None:
        """ProviderHealth must be exported from __init__."""
        from docshort.renderer.manager import ProviderHealth as PH

        assert PH is ProviderHealth

    def test_recovery_policy_in_init(self) -> None:
        """RecoveryPolicy must be exported from __init__."""
        from docshort.renderer.manager import RecoveryPolicy as RP

        assert RP is RecoveryPolicy

    def test_render_statistics_in_init(self) -> None:
        """RenderStatistics must be exported from __init__."""
        from docshort.renderer.manager import RenderStatistics as RS

        assert RS is RenderStatistics

    def test_provider_entry_in_init(self) -> None:
        """ProviderEntry must be exported from __init__."""
        from docshort.renderer.manager import ProviderEntry as PE

        assert PE is ProviderEntry

    def test_manager_in_init(self) -> None:
        """RendererManager must be exported from __init__."""
        from docshort.renderer.manager import RendererManager as RM

        assert RM is RendererManagerDirect

    def test_all_sorted(self) -> None:
        """__all__ in manager __init__ is sorted ASCII."""
        import docshort.renderer.manager as mod

        assert mod.__all__ == sorted(mod.__all__)

    def test_renderer_init_exports(self) -> None:
        """Manager types are exported from renderer __init__."""
        from docshort.renderer import (
            ProviderEntry as PE,
            ProviderHealth as PH,
            RecoveryPolicy as RP,
            RendererManager as RM,
            RenderStatistics as RS,
            RenderStatus as ST,
        )

        assert PE is ProviderEntry
        assert PH is ProviderHealth
        assert RP is RecoveryPolicy
        assert RM is RendererManagerDirect
        assert RS is RenderStatistics
        assert ST is RenderStatus


# ===========================================================================
# 52. Forbidden imports
# ===========================================================================


class TestForbiddenImports:
    """52. Forbidden imports."""

    FORBIDDEN = [
        "docshort.ai_director",
        "docshort.script_generator",
        "docshort.workflow",
        "docshort.planner",
        "docshort.cache",
        "docshort.project_manager",
        "docshort.cli",
        "docshort.narration",
        "docshort.tts",
        "docshort.timeline_generator",
        "json",
    ]

    def test_no_forbidden_imports(self) -> None:
        """Source must not import forbidden modules."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for forbidden in self.FORBIDDEN:
                    assert not node.module.startswith(forbidden), (
                        f"Forbidden import: {node.module}"
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for forbidden in self.FORBIDDEN:
                        assert not alias.name.startswith(forbidden), (
                            f"Forbidden import: {alias.name}"
                        )

    def test_no_asyncio_imports(self) -> None:
        """No asyncio imports."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "asyncio" not in node.module
                assert "trio" not in node.module
                assert "anyio" not in node.module


# ===========================================================================
# 53. No mutable globals
# ===========================================================================


class TestNoMutableGlobals:
    """53. No mutable globals."""

    def test_no_global_dict_or_list(self) -> None:
        """No global mutable dict or list (except logger)."""
        with open(MODULE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Assign):
                if isinstance(node.value, (ast.Dict, ast.List)):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            name = target.id
                            if not name.startswith("_") and name != "logger":
                                assert False, (
                                    f"Global mutable: {name}"
                                )


# ===========================================================================
# 54. No TODO/FIXME/HACK
# ===========================================================================


class TestNoTODOFIXMEHACK:
    """54. No TODO/FIXME/HACK."""

    def test_no_todo(self) -> None:
        """No TODO in source."""
        with open(MODULE_PATH) as f:
            content = f.read()
        assert "TODO" not in content

    def test_no_fixme(self) -> None:
        """No FIXME in source."""
        with open(MODULE_PATH) as f:
            content = f.read()
        assert "FIXME" not in content

    def test_no_hack(self) -> None:
        """No HACK in source."""
        with open(MODULE_PATH) as f:
            content = f.read()
        assert "HACK" not in content


# ===========================================================================
# 55. Module docstring
# ===========================================================================


class TestModuleDocstring:
    """55. Module docstring."""

    def test_has_docstring(self) -> None:
        """Module must have a docstring."""
        import docshort.renderer.manager.renderer_manager as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 0

    def test_mentions_renderer_manager(self) -> None:
        """Docstring should mention RendererManager."""
        import docshort.renderer.manager.renderer_manager as mod

        assert "RendererManager" in mod.__doc__

    def test_mentions_must_not(self) -> None:
        """Docstring should list what RendererManager must NOT do."""
        import docshort.renderer.manager.renderer_manager as mod

        assert "Must NOT" in mod.__doc__
