"""Tests for RustProviderConfig extended fields.

Sections:
    1.  New default values
    2.  Custom values
    3.  Validation
    4.  to_dict() serialisation
    5.  Frozen dataclass
    6.  Architecture compliance
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from docshort.renderer.providers.base import (
    DEFAULT_EXECUTABLE_NAME,
    DEFAULT_HEALTH_FLAG,
    DEFAULT_RENDER_FLAG,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_VERSION_FLAG,
    RustProviderConfig,
)


# ===========================================================================
# 1. New default values
# ===========================================================================


class TestRustProviderConfigDefaults:
    """Tests for extended default values."""

    def test_new_defaults(self) -> None:
        """New config fields have sensible defaults."""
        cfg = RustProviderConfig()
        assert cfg.render_timeout_seconds == 1800.0
        assert cfg.validate_flag == "--validate"
        assert cfg.inspect_flag == "--inspect"
        assert cfg.verbose is False
        assert cfg.trace is False
        assert cfg.max_recovery_attempts == 2

    def test_existing_defaults_preserved(self) -> None:
        """Existing defaults are unchanged."""
        cfg = RustProviderConfig()
        assert cfg.timeout_seconds == DEFAULT_TIMEOUT_SECONDS
        assert cfg.version_flag == DEFAULT_VERSION_FLAG
        assert cfg.health_flag == DEFAULT_HEALTH_FLAG
        assert cfg.render_flag == DEFAULT_RENDER_FLAG


# ===========================================================================
# 2. Custom values
# ===========================================================================


class TestRustProviderConfigCustom:
    """Tests for custom config values."""

    def test_custom_new_fields(self) -> None:
        """New fields accept custom values."""
        cfg = RustProviderConfig(
            render_timeout_seconds=600.0,
            validate_flag="--validate-v2",
            inspect_flag="--inspect-v2",
            verbose=True,
            trace=True,
            max_recovery_attempts=5,
        )
        assert cfg.render_timeout_seconds == 600.0
        assert cfg.validate_flag == "--validate-v2"
        assert cfg.inspect_flag == "--inspect-v2"
        assert cfg.verbose is True
        assert cfg.trace is True
        assert cfg.max_recovery_attempts == 5


# ===========================================================================
# 3. Validation
# ===========================================================================


class TestRustProviderConfigValidation:
    """Tests for config validation."""

    def test_zero_timeout_raises(self) -> None:
        """Zero timeout_seconds raises ValueError."""
        with pytest.raises(ValueError, match="timeout_seconds"):
            RustProviderConfig(timeout_seconds=0)

    def test_negative_timeout_raises(self) -> None:
        """Negative timeout_seconds raises ValueError."""
        with pytest.raises(ValueError, match="timeout_seconds"):
            RustProviderConfig(timeout_seconds=-1.0)

    def test_zero_render_timeout_raises(self) -> None:
        """Zero render_timeout_seconds raises ValueError."""
        with pytest.raises(ValueError, match="render_timeout_seconds"):
            RustProviderConfig(render_timeout_seconds=0)

    def test_negative_render_timeout_raises(self) -> None:
        """Negative render_timeout_seconds raises ValueError."""
        with pytest.raises(ValueError, match="render_timeout_seconds"):
            RustProviderConfig(render_timeout_seconds=-1.0)

    def test_negative_recovery_attempts_raises(self) -> None:
        """Negative max_recovery_attempts raises ValueError."""
        with pytest.raises(ValueError, match="max_recovery_attempts"):
            RustProviderConfig(max_recovery_attempts=-1)

    def test_zero_recovery_attempts_ok(self) -> None:
        """Zero max_recovery_attempts is valid."""
        cfg = RustProviderConfig(max_recovery_attempts=0)
        assert cfg.max_recovery_attempts == 0


# ===========================================================================
# 4. to_dict() serialisation
# ===========================================================================


class TestRustProviderConfigToDict:
    """Tests for to_dict() serialisation."""

    def test_new_fields_in_dict(self) -> None:
        """to_dict() includes new fields."""
        cfg = RustProviderConfig()
        d = cfg.to_dict()
        assert "render_timeout_seconds" in d
        assert "validate_flag" in d
        assert "inspect_flag" in d
        assert "verbose" in d
        assert "trace" in d
        assert "max_recovery_attempts" in d

    def test_executable_path_in_dict(self) -> None:
        """to_dict() includes executable_path when set."""
        cfg = RustProviderConfig(executable_path="/usr/bin/renderer")
        d = cfg.to_dict()
        assert d["executable_path"] == "/usr/bin/renderer"

    def test_search_paths_in_dict(self) -> None:
        """to_dict() includes search_paths when set."""
        cfg = RustProviderConfig(search_paths=(Path("/opt"),))
        d = cfg.to_dict()
        assert "search_paths" in d
        assert len(d["search_paths"]) == 1

    def test_no_executable_path_in_dict(self) -> None:
        """to_dict() omits executable_path when None."""
        cfg = RustProviderConfig()
        d = cfg.to_dict()
        assert "executable_path" not in d


# ===========================================================================
# 5. Frozen dataclass
# ===========================================================================


class TestRustProviderConfigFrozen:
    """Tests for config immutability."""

    def test_frozen(self) -> None:
        """RustProviderConfig is a frozen dataclass."""
        cfg = RustProviderConfig()
        with pytest.raises(FrozenInstanceError):
            cfg.timeout_seconds = 100.0  # type: ignore[misc]

    def test_search_paths_immutable(self) -> None:
        """search_paths tuple is immutable."""
        cfg = RustProviderConfig(search_paths=(Path("/opt"),))
        assert isinstance(cfg.search_paths, tuple)


# ===========================================================================
# 6. Architecture compliance
# ===========================================================================


class TestRustProviderConfigArchitecture:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state."""
        import docshort.renderer.providers.base as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations"}:
                continue
            if callable(obj) or isinstance(obj, type):
                continue
            assert isinstance(obj, (str, float, int, tuple)), (
                f"Module-level attribute '{name}' is mutable: {type(obj)}"
            )
