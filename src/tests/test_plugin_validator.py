"""Comprehensive tests for Plugin Manager validator (TASK-015 Milestone 1).

Tests cover:

    - validate_plugin_metadata() (all validation rules)
    - validate_plugin_descriptor() (all validation rules)
    - validate_plugin_registration() (all validation rules)
    - Identifier format validation
    - Version format validation
    - Entry point format validation
    - Required field validation
    - Edge cases
    - Error messages and plugin_id propagation

Target: 50-60 tests.
"""

from __future__ import annotations

import pytest

from docshort.plugins.exceptions import PluginValidationError
from docshort.plugins.models import (
    PluginDescriptor,
    PluginMetadata,
    PluginRegistration,
    PluginStatus,
)
from docshort.plugins.validator import (
    validate_plugin_descriptor,
    validate_plugin_metadata,
    validate_plugin_registration,
)

# ============================================================================
# Helpers
# ============================================================================


def _valid_metadata(**overrides: object) -> PluginMetadata:
    """Create a valid PluginMetadata with optional overrides."""
    defaults: dict[str, object] = {
        "id": "test-plugin",
        "name": "Test Plugin",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
    }
    defaults.update(overrides)
    return PluginMetadata(**defaults)  # type: ignore[arg-type]


def _valid_descriptor(**overrides: object) -> PluginDescriptor:
    """Create a valid PluginDescriptor with optional overrides."""
    defaults: dict[str, object] = {
        "plugin_id": "test-plugin",
        "name": "Test Plugin",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
    }
    defaults.update(overrides)
    return PluginDescriptor(**defaults)  # type: ignore[arg-type]


def _valid_registration(**overrides: object) -> PluginRegistration:
    """Create a valid PluginRegistration with optional overrides."""
    defaults: dict[str, object] = {
        "metadata": _valid_metadata(),
    }
    defaults.update(overrides)
    return PluginRegistration(**defaults)  # type: ignore[arg-type]


def _unsafe_metadata(**overrides: object) -> PluginMetadata:
    """Create a PluginMetadata bypassing __post_init__ validation.

    Used to test the validator with metadata that would fail
    dataclass-level checks but should still be caught by the
    dedicated validation functions.
    """
    defaults: dict[str, object] = {
        "id": "test-plugin",
        "name": "Test Plugin",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
        "author": "",
        "description": "",
        "api_version": ">=1.0.0",
        "capabilities": (),
        "dependencies": (),
        "enabled": True,
        "min_python": "3.10",
        "license": "",
        "homepage": "",
        "tags": (),
        "metadata": None,
    }
    defaults.update(overrides)
    m = object.__new__(PluginMetadata)
    for key, val in defaults.items():
        object.__setattr__(m, key, val)
    return m


# ============================================================================
# validate_plugin_metadata tests
# ============================================================================


class TestValidatePluginMetadata:
    """Tests for validate_plugin_metadata()."""

    def test_valid_metadata_passes(self) -> None:
        """Valid metadata passes validation."""
        m = _valid_metadata()
        validate_plugin_metadata(m)  # Should not raise

    def test_empty_id(self) -> None:
        """Empty ID raises PluginValidationError."""
        m = _unsafe_metadata(id="")
        with pytest.raises(PluginValidationError, match="id must be non-empty"):
            validate_plugin_metadata(m)

    def test_empty_name(self) -> None:
        """Empty name raises PluginValidationError."""
        m = _unsafe_metadata(name="")
        with pytest.raises(PluginValidationError, match="name must be non-empty"):
            validate_plugin_metadata(m)

    def test_empty_version(self) -> None:
        """Empty version raises PluginValidationError."""
        m = _unsafe_metadata(version="")
        with pytest.raises(PluginValidationError, match="version must be non-empty"):
            validate_plugin_metadata(m)

    def test_empty_entry_point(self) -> None:
        """Empty entry_point raises PluginValidationError."""
        m = _unsafe_metadata(entry_point="")
        with pytest.raises(PluginValidationError, match="entry_point must be non-empty"):
            validate_plugin_metadata(m)

    def test_invalid_id_uppercase(self) -> None:
        """Uppercase in ID raises PluginValidationError."""
        m = _valid_metadata(id="MyPlugin")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_invalid_id_with_spaces(self) -> None:
        """Spaces in ID raises PluginValidationError."""
        m = _valid_metadata(id="my plugin")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_invalid_id_with_dots(self) -> None:
        """Dots in ID raises PluginValidationError."""
        m = _valid_metadata(id="my.plugin")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_invalid_id_starts_with_digit(self) -> None:
        """ID starting with digit raises PluginValidationError."""
        m = _valid_metadata(id="1plugin")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_invalid_id_starts_with_hyphen(self) -> None:
        """ID starting with hyphen raises PluginValidationError."""
        m = _valid_metadata(id="-plugin")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_valid_id_with_hyphens(self) -> None:
        """ID with hyphens passes validation."""
        m = _valid_metadata(id="my-plugin-v2")
        validate_plugin_metadata(m)

    def test_valid_id_with_underscores(self) -> None:
        """ID with underscores passes validation."""
        m = _valid_metadata(id="my_plugin_v2")
        validate_plugin_metadata(m)

    def test_valid_id_single_char(self) -> None:
        """Single character ID passes validation."""
        m = _valid_metadata(id="a")
        validate_plugin_metadata(m)

    def test_id_too_long(self) -> None:
        """ID longer than 64 characters raises PluginValidationError."""
        m = _valid_metadata(id="a" * 65)
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_id_exactly_64_chars(self) -> None:
        """ID of exactly 64 characters passes validation."""
        m = _valid_metadata(id="a" * 64)
        validate_plugin_metadata(m)

    def test_invalid_version_no_patch(self) -> None:
        """Version without patch component raises PluginValidationError."""
        m = _valid_metadata(version="1.0")
        with pytest.raises(PluginValidationError, match="not valid semver"):
            validate_plugin_metadata(m)

    def test_invalid_version_letters(self) -> None:
        """Version with letters raises PluginValidationError."""
        m = _valid_metadata(version="1.0.beta")
        with pytest.raises(PluginValidationError, match="not valid semver"):
            validate_plugin_metadata(m)

    def test_invalid_version_leading_zero(self) -> None:
        """Version with leading zero raises PluginValidationError."""
        m = _valid_metadata(version="1.02.0")
        with pytest.raises(PluginValidationError, match="not valid semver"):
            validate_plugin_metadata(m)

    def test_valid_version_zero(self) -> None:
        """Version 0.0.0 passes validation."""
        m = _valid_metadata(version="0.0.0")
        validate_plugin_metadata(m)

    def test_valid_version_large(self) -> None:
        """Version with large numbers passes validation."""
        m = _valid_metadata(version="999.999.999")
        validate_plugin_metadata(m)

    def test_invalid_entry_point_no_colon(self) -> None:
        """Entry point without colon raises PluginValidationError."""
        m = _valid_metadata(entry_point="module.ClassName")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_invalid_entry_point_lowercase_class(self) -> None:
        """Entry point with lowercase class name raises PluginValidationError."""
        m = _valid_metadata(entry_point="module:classname")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_invalid_entry_point_empty_module(self) -> None:
        """Entry point with empty module raises PluginValidationError."""
        m = _valid_metadata(entry_point=":ClassName")
        with pytest.raises(PluginValidationError, match="not valid"):
            validate_plugin_metadata(m)

    def test_valid_entry_point_deep_module(self) -> None:
        """Entry point with deep module path passes validation."""
        m = _valid_metadata(entry_point="a.b.c.d:ClassName")
        validate_plugin_metadata(m)

    def test_valid_entry_point_underscore_class(self) -> None:
        """Entry point with underscore in class name passes validation."""
        m = _valid_metadata(entry_point="module:My_Class")
        # This passes because the regex allows underscores in class names
        # Actually, let me check the regex: r"^[a-zA-Z_][a-zA-Z0-9_.]*:[A-Z][a-zA-Z0-9_]*$"
        # My_Class matches: starts with uppercase M, then y_, then Class
        # Wait, the class name part is [A-Z][a-zA-Z0-9_]* so My_Class works
        validate_plugin_metadata(m)

    def test_error_includes_plugin_id(self) -> None:
        """Error includes the plugin_id."""
        m = _unsafe_metadata(id="bad-plugin", name="")
        with pytest.raises(PluginValidationError) as exc_info:
            validate_plugin_metadata(m)
        assert exc_info.value.plugin_id == "bad-plugin"

    def test_error_includes_field(self) -> None:
        """Error includes the field name."""
        m = _unsafe_metadata(name="")
        with pytest.raises(PluginValidationError) as exc_info:
            validate_plugin_metadata(m)
        assert exc_info.value.field == "name"

    def test_capabilities_not_validated(self) -> None:
        """Capability type values are NOT validated by the Plugin Manager."""
        m = _valid_metadata(capabilities=("custom_type", "unknown"))
        validate_plugin_metadata(m)  # Should not raise

    def test_dependencies_not_validated(self) -> None:
        """Dependency existence is NOT validated by the Plugin Manager."""
        m = _valid_metadata(dependencies=("nonexistent-plugin",))
        validate_plugin_metadata(m)  # Should not raise

    def test_api_version_not_validated(self) -> None:
        """API version range format is NOT validated in Milestone 1."""
        m = _valid_metadata(api_version="not-a-range")
        validate_plugin_metadata(m)  # Should not raise (structural only)


# ============================================================================
# validate_plugin_descriptor tests
# ============================================================================


class TestValidatePluginDescriptor:
    """Tests for validate_plugin_descriptor()."""

    def test_valid_descriptor_passes(self) -> None:
        """Valid descriptor passes validation."""
        d = _valid_descriptor()
        validate_plugin_descriptor(d)  # Should not raise

    def test_empty_plugin_id(self) -> None:
        """Empty plugin_id raises PluginValidationError."""
        d = _valid_descriptor(plugin_id="")
        with pytest.raises(PluginValidationError):
            validate_plugin_descriptor(d)

    def test_empty_name(self) -> None:
        """Empty name raises PluginValidationError."""
        d = _valid_descriptor(name="")
        with pytest.raises(PluginValidationError):
            validate_plugin_descriptor(d)

    def test_empty_version(self) -> None:
        """Empty version raises PluginValidationError."""
        d = _valid_descriptor(version="")
        with pytest.raises(PluginValidationError):
            validate_plugin_descriptor(d)

    def test_empty_entry_point(self) -> None:
        """Empty entry_point raises PluginValidationError."""
        d = _valid_descriptor(entry_point="")
        with pytest.raises(PluginValidationError):
            validate_plugin_descriptor(d)

    def test_invalid_id(self) -> None:
        """Invalid ID format raises PluginValidationError."""
        d = _valid_descriptor(plugin_id="INVALID")
        with pytest.raises(PluginValidationError):
            validate_plugin_descriptor(d)

    def test_error_includes_plugin_id(self) -> None:
        """Error includes the plugin_id from descriptor."""
        d = _valid_descriptor(plugin_id="bad-plugin", name="")
        with pytest.raises(PluginValidationError) as exc_info:
            validate_plugin_descriptor(d)
        assert exc_info.value.plugin_id == "bad-plugin"


# ============================================================================
# validate_plugin_registration tests
# ============================================================================


class TestValidatePluginRegistration:
    """Tests for validate_plugin_registration()."""

    def test_valid_registration_passes(self) -> None:
        """Valid registration passes validation."""
        r = _valid_registration()
        validate_plugin_registration(r)  # Should not raise

    def test_discovered_status_passes(self) -> None:
        """DISCOVERED status passes validation."""
        r = _valid_registration(status=PluginStatus.DISCOVERED)
        validate_plugin_registration(r)

    def test_loaded_status_passes(self) -> None:
        """LOADED status passes validation."""
        r = _valid_registration(status=PluginStatus.LOADED)
        validate_plugin_registration(r)

    def test_enabled_status_passes(self) -> None:
        """ENABLED status passes validation."""
        r = _valid_registration(status=PluginStatus.ENABLED)
        validate_plugin_registration(r)

    def test_disabled_status_passes(self) -> None:
        """DISABLED status passes validation."""
        r = _valid_registration(status=PluginStatus.DISABLED)
        validate_plugin_registration(r)

    def test_error_status_with_message_passes(self) -> None:
        """ERROR status with error_message passes validation."""
        r = _valid_registration(
            status=PluginStatus.ERROR,
            error_message="load failed",
        )
        validate_plugin_registration(r)

    def test_error_message_without_error_status(self) -> None:
        """error_message with non-error status raises PluginValidationError."""
        r = _valid_registration(
            status=PluginStatus.LOADED,
            error_message="should not have error message",
        )
        with pytest.raises(PluginValidationError, match="error_message"):
            validate_plugin_registration(r)

    def test_error_message_with_discovered_status(self) -> None:
        """error_message with DISCOVERED status raises PluginValidationError."""
        r = _valid_registration(
            status=PluginStatus.DISCOVERED,
            error_message="error in discovered",
        )
        with pytest.raises(PluginValidationError, match="error_message"):
            validate_plugin_registration(r)

    def test_error_message_with_enabled_status(self) -> None:
        """error_message with ENABLED status raises PluginValidationError."""
        r = _valid_registration(
            status=PluginStatus.ENABLED,
            error_message="error in enabled",
        )
        with pytest.raises(PluginValidationError, match="error_message"):
            validate_plugin_registration(r)

    def test_unloaded_status_with_message_passes(self) -> None:
        """UNLOADED status with error_message passes validation."""
        r = _valid_registration(
            status=PluginStatus.UNLOADED,
            error_message="was unloaded due to error",
        )
        validate_plugin_registration(r)

    def test_invalid_metadata_in_registration(self) -> None:
        """Invalid metadata in registration raises PluginValidationError."""
        bad_metadata = _unsafe_metadata(id="")
        r = _valid_registration(metadata=bad_metadata)
        with pytest.raises(PluginValidationError):
            validate_plugin_registration(r)


# ============================================================================
# Edge cases
# ============================================================================


class TestValidatorEdgeCases:
    """Edge case tests for validators."""

    def test_metadata_with_all_optional_fields(self) -> None:
        """Metadata with all optional fields set passes validation."""
        m = _valid_metadata(
            author="Author",
            description="Description",
            api_version=">=1.0.0",
            capabilities=("llm_provider",),
            dependencies=("dep-a",),
            enabled=True,
            min_python="3.11",
            license="MIT",
            homepage="https://example.com",
            tags=("tag1",),
            metadata={"key": "value"},
        )
        validate_plugin_metadata(m)

    def test_descriptor_with_all_fields(self) -> None:
        """Descriptor with all fields set passes validation."""
        d = _valid_descriptor(
            author="Author",
            description="Description",
            api_version=">=1.0.0",
            capabilities=("llm_provider",),
            dependencies=("dep-a",),
            enabled=True,
            min_python="3.11",
            license="MIT",
            homepage="https://example.com",
            tags=("tag1",),
            extra_metadata={"key": "value"},
        )
        validate_plugin_descriptor(d)

    def test_multiple_validation_errors(self) -> None:
        """First validation error is raised (not all)."""
        m = _unsafe_metadata(id="", name="", version="", entry_point="")
        with pytest.raises(PluginValidationError) as exc_info:
            validate_plugin_metadata(m)
        # Should raise for the first empty field check
        assert exc_info.value.field is not None
