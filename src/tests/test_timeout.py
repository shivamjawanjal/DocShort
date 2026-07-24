"""Tests for TimeoutConfig.

Sections:
    1.  Default values
    2.  Custom values
    3.  Validation
    4.  Frozen dataclass
    5.  Architecture compliance
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from docshort.renderer.process.timeout import TimeoutConfig


# ===========================================================================
# 1. Default values
# ===========================================================================


class TestTimeoutConfigDefaults:
    """Tests for TimeoutConfig default values."""

    def test_defaults(self) -> None:
        """TimeoutConfig uses sensible defaults."""
        cfg = TimeoutConfig()
        assert cfg.render_seconds == 1800.0
        assert cfg.health_check_seconds == 30.0
        assert cfg.version_seconds == 10.0
        assert cfg.shutdown_grace_seconds == 5.0


# ===========================================================================
# 2. Custom values
# ===========================================================================


class TestTimeoutConfigCustom:
    """Tests for TimeoutConfig with custom values."""

    def test_custom_values(self) -> None:
        """TimeoutConfig accepts custom values."""
        cfg = TimeoutConfig(
            render_seconds=600.0,
            health_check_seconds=15.0,
            version_seconds=5.0,
            shutdown_grace_seconds=10.0,
        )
        assert cfg.render_seconds == 600.0
        assert cfg.health_check_seconds == 15.0
        assert cfg.version_seconds == 5.0
        assert cfg.shutdown_grace_seconds == 10.0


# ===========================================================================
# 3. Validation
# ===========================================================================


class TestTimeoutConfigValidation:
    """Tests for TimeoutConfig validation."""

    def test_zero_render_seconds_raises(self) -> None:
        """Zero render_seconds raises ValueError."""
        with pytest.raises(ValueError, match="render_seconds"):
            TimeoutConfig(render_seconds=0)

    def test_negative_render_seconds_raises(self) -> None:
        """Negative render_seconds raises ValueError."""
        with pytest.raises(ValueError, match="render_seconds"):
            TimeoutConfig(render_seconds=-1.0)

    def test_zero_health_check_seconds_raises(self) -> None:
        """Zero health_check_seconds raises ValueError."""
        with pytest.raises(ValueError, match="health_check_seconds"):
            TimeoutConfig(health_check_seconds=0)

    def test_negative_health_check_seconds_raises(self) -> None:
        """Negative health_check_seconds raises ValueError."""
        with pytest.raises(ValueError, match="health_check_seconds"):
            TimeoutConfig(health_check_seconds=-1.0)

    def test_zero_version_seconds_raises(self) -> None:
        """Zero version_seconds raises ValueError."""
        with pytest.raises(ValueError, match="version_seconds"):
            TimeoutConfig(version_seconds=0)

    def test_negative_version_seconds_raises(self) -> None:
        """Negative version_seconds raises ValueError."""
        with pytest.raises(ValueError, match="version_seconds"):
            TimeoutConfig(version_seconds=-1.0)

    def test_zero_shutdown_grace_seconds_raises(self) -> None:
        """Zero shutdown_grace_seconds raises ValueError."""
        with pytest.raises(ValueError, match="shutdown_grace_seconds"):
            TimeoutConfig(shutdown_grace_seconds=0)

    def test_negative_shutdown_grace_seconds_raises(self) -> None:
        """Negative shutdown_grace_seconds raises ValueError."""
        with pytest.raises(ValueError, match="shutdown_grace_seconds"):
            TimeoutConfig(shutdown_grace_seconds=-1.0)


# ===========================================================================
# 4. Frozen dataclass
# ===========================================================================


class TestTimeoutConfigFrozen:
    """Tests for TimeoutConfig immutability."""

    def test_frozen(self) -> None:
        """TimeoutConfig is a frozen dataclass."""
        cfg = TimeoutConfig()
        with pytest.raises(FrozenInstanceError):
            cfg.render_seconds = 100.0  # type: ignore[misc]


# ===========================================================================
# 5. Architecture compliance
# ===========================================================================


class TestTimeoutConfigArchitecture:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state."""
        import docshort.renderer.process.timeout as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations"}:
                continue
            if callable(obj) or isinstance(obj, type):
                continue
            # Module should have no mutable globals.
            assert False, (
                f"Unexpected module-level attribute '{name}': {type(obj)}"
            )
