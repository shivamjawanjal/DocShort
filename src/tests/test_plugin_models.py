"""Comprehensive tests for Plugin Manager models (TASK-015 Milestone 1).

Tests cover:

    - PluginStatus enum
    - PluginCapabilityType enum
    - PluginMetadata (construction, validation, serialization, round-trip)
    - PluginCapability (construction, serialization, round-trip)
    - PluginDescriptor (construction, to_metadata, serialization, round-trip)
    - PluginRegistration (construction, serialization, round-trip)
    - PluginStatistics (construction, serialization, round-trip)
    - PluginState (construction, mutable fields, serialization, round-trip)
    - Module exports (__all__)
    - Architecture boundaries (forbidden imports)
    - Edge cases

Target: 50-60 tests.
"""

from __future__ import annotations

import ast
import pathlib
from typing import Any

import pytest

from docshort.plugins import (
    PluginCapability,
    PluginCapabilityType,
    PluginDescriptor,
    PluginMetadata,
    PluginRegistration,
    PluginState,
    PluginStatistics,
    PluginStatus,
)

# ============================================================================
# Constants
# ============================================================================

PLUGINS_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "plugins"

FORBIDDEN_IMPORTS: tuple[str, ...] = (
    "docshort.script_generator",
    "docshort.ai_director",
    "docshort.renderer",
    "docshort.narration",
    "docshort.validate",
    "docshort.timeline_generator",
    "docshort.workflow",
    "docshort.planner",
    "docshort.cache",
    "docshort.project_manager",
    "docshort.cli",
)


# ============================================================================
# Helpers
# ============================================================================


def _valid_metadata(**overrides: Any) -> PluginMetadata:
    """Create a valid PluginMetadata with optional overrides."""
    defaults: dict[str, Any] = {
        "id": "test-plugin",
        "name": "Test Plugin",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
    }
    defaults.update(overrides)
    return PluginMetadata(**defaults)


def _valid_descriptor(**overrides: Any) -> PluginDescriptor:
    """Create a valid PluginDescriptor with optional overrides."""
    defaults: dict[str, Any] = {
        "plugin_id": "test-plugin",
        "name": "Test Plugin",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
    }
    defaults.update(overrides)
    return PluginDescriptor(**defaults)


# ============================================================================
# PluginStatus enum tests
# ============================================================================


class TestPluginStatus:
    """Tests for the PluginStatus enum."""

    def test_all_values(self) -> None:
        """All expected status values exist."""
        expected = {"discovered", "loaded", "enabled", "disabled", "error", "unloaded"}
        actual = {s.value for s in PluginStatus}
        assert actual == expected

    def test_string_enum(self) -> None:
        """PluginStatus is a string enum."""
        assert PluginStatus.DISCOVERED == "discovered"
        assert isinstance(PluginStatus.DISCOVERED, str)

    def test_members_count(self) -> None:
        """Exactly 6 status values."""
        assert len(PluginStatus) == 6


# ============================================================================
# PluginCapabilityType enum tests
# ============================================================================


class TestPluginCapabilityType:
    """Tests for the PluginCapabilityType enum."""

    def test_all_values(self) -> None:
        """All expected capability type values exist."""
        expected = {
            "llm_provider",
            "tts_provider",
            "renderer_provider",
            "validator",
            "exporter",
            "asset_loader",
            "template",
            "cli_command",
            "timeline_provider",
            "narration_provider",
        }
        actual = {ct.value for ct in PluginCapabilityType}
        assert actual == expected

    def test_string_enum(self) -> None:
        """PluginCapabilityType is a string enum."""
        assert PluginCapabilityType.LLM_PROVIDER == "llm_provider"
        assert isinstance(PluginCapabilityType.LLM_PROVIDER, str)

    def test_members_count(self) -> None:
        """Exactly 10 capability type values."""
        assert len(PluginCapabilityType) == 10


# ============================================================================
# PluginMetadata tests
# ============================================================================


class TestPluginMetadata:
    """Tests for the PluginMetadata dataclass."""

    def test_construction(self) -> None:
        """Can construct a valid PluginMetadata."""
        m = _valid_metadata()
        assert m.id == "test-plugin"
        assert m.name == "Test Plugin"
        assert m.version == "1.0.0"
        assert m.entry_point == "test_module:TestPlugin"

    def test_frozen(self) -> None:
        """PluginMetadata is frozen (immutable)."""
        m = _valid_metadata()
        with pytest.raises(AttributeError):
            m.id = "new-id"  # type: ignore[misc]

    def test_post_init_empty_id(self) -> None:
        """Raises ValueError for empty id."""
        with pytest.raises(ValueError, match="id must be non-empty"):
            PluginMetadata(id="", name="X", version="1.0.0", entry_point="a:B")

    def test_post_init_empty_name(self) -> None:
        """Raises ValueError for empty name."""
        with pytest.raises(ValueError, match="name must be non-empty"):
            PluginMetadata(id="x", name="", version="1.0.0", entry_point="a:B")

    def test_post_init_empty_version(self) -> None:
        """Raises ValueError for empty version."""
        with pytest.raises(ValueError, match="version must be non-empty"):
            PluginMetadata(id="x", name="X", version="", entry_point="a:B")

    def test_post_init_empty_entry_point(self) -> None:
        """Raises ValueError for empty entry_point."""
        with pytest.raises(ValueError, match="entry_point must be non-empty"):
            PluginMetadata(id="x", name="X", version="1.0.0", entry_point="")

    def test_optional_defaults(self) -> None:
        """Optional fields have correct defaults."""
        m = _valid_metadata()
        assert m.author == ""
        assert m.description == ""
        assert m.api_version == ">=1.0.0"
        assert m.capabilities == ()
        assert m.dependencies == ()
        assert m.enabled is True
        assert m.min_python == "3.10"
        assert m.license == ""
        assert m.homepage == ""
        assert m.tags == ()
        assert m.metadata is None

    def test_capabilities_as_tuple(self) -> None:
        """Capabilities are stored as a tuple."""
        m = _valid_metadata(capabilities=("llm_provider", "tts_provider"))
        assert m.capabilities == ("llm_provider", "tts_provider")
        assert isinstance(m.capabilities, tuple)

    def test_dependencies_as_tuple(self) -> None:
        """Dependencies are stored as a tuple."""
        m = _valid_metadata(dependencies=("dep-a", "dep-b"))
        assert m.dependencies == ("dep-a", "dep-b")

    def test_metadata_dict(self) -> None:
        """Arbitrary metadata dict is preserved."""
        meta = {"key": "value", "nested": {"a": 1}}
        m = _valid_metadata(metadata=meta)
        assert m.metadata == meta

    def test_to_dict(self) -> None:
        """to_dict returns a sorted dictionary."""
        m = _valid_metadata(author="Author", description="Desc")
        d = m.to_dict()
        assert d["id"] == "test-plugin"
        assert d["name"] == "Test Plugin"
        assert d["version"] == "1.0.0"
        assert d["author"] == "Author"
        # Keys are sorted
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_capabilities_as_list(self) -> None:
        """to_dict serializes capabilities as a list."""
        m = _valid_metadata(capabilities=("llm",))
        d = m.to_dict()
        assert d["capabilities"] == ["llm"]

    def test_to_dict_with_metadata(self) -> None:
        """to_dict includes metadata when present."""
        m = _valid_metadata(metadata={"k": "v"})
        d = m.to_dict()
        assert d["metadata"] == {"k": "v"}

    def test_to_dict_without_metadata(self) -> None:
        """to_dict excludes metadata when None."""
        m = _valid_metadata()
        d = m.to_dict()
        assert "metadata" not in d

    def test_from_dict(self) -> None:
        """from_dict constructs a valid PluginMetadata."""
        d = {
            "id": "test-plugin",
            "name": "Test Plugin",
            "version": "1.0.0",
            "entry_point": "test_module:TestPlugin",
            "author": "Author",
        }
        m = PluginMetadata.from_dict(d)
        assert m.id == "test-plugin"
        assert m.author == "Author"

    def test_from_dict_defaults(self) -> None:
        """from_dict uses defaults for missing optional fields."""
        m = PluginMetadata.from_dict(
            {
                "id": "test-plugin",
                "name": "Test Plugin",
                "version": "1.0.0",
                "entry_point": "mod:Cls",
            }
        )
        assert m.id == "test-plugin"
        assert m.name == "Test Plugin"
        assert m.version == "1.0.0"
        assert m.entry_point == "mod:Cls"
        assert m.author == ""
        assert m.description == ""
        assert m.api_version == ">=1.0.0"
        assert m.enabled is True
        assert m.min_python == "3.10"

    def test_from_dict_rejects_missing_required(self) -> None:
        """from_dict with empty dict raises ValueError (required fields)."""
        with pytest.raises(ValueError):
            PluginMetadata.from_dict({})

    def test_round_trip(self) -> None:
        """to_dict -> from_dict preserves all fields."""
        original = _valid_metadata(
            author="Author",
            description="Desc",
            capabilities=("llm", "tts"),
            dependencies=("dep-a",),
            enabled=False,
            min_python="3.11",
            license="MIT",
            homepage="https://example.com",
            tags=("tag1", "tag2"),
            metadata={"key": "value"},
        )
        d = original.to_dict()
        restored = PluginMetadata.from_dict(d)
        assert restored.id == original.id
        assert restored.name == original.name
        assert restored.version == original.version
        assert restored.entry_point == original.entry_point
        assert restored.author == original.author
        assert restored.description == original.description
        assert restored.capabilities == original.capabilities
        assert restored.dependencies == original.dependencies
        assert restored.enabled == original.enabled
        assert restored.min_python == original.min_python
        assert restored.license == original.license
        assert restored.homepage == original.homepage
        assert restored.tags == original.tags
        assert restored.metadata == original.metadata

    def test_deep_copy_metadata(self) -> None:
        """Metadata dict is deep-copied to prevent aliasing."""
        meta = {"key": "value"}
        m = _valid_metadata(metadata=meta)
        d = m.to_dict()
        meta["key"] = "changed"
        # to_dict result should not be affected
        assert d["metadata"]["key"] == "value"

    def test_deterministic_serialization(self) -> None:
        """Multiple to_dict() calls produce identical results."""
        m = _valid_metadata(author="Author")
        d1 = m.to_dict()
        d2 = m.to_dict()
        assert d1 == d2


# ============================================================================
# PluginCapability tests
# ============================================================================


class TestPluginCapability:
    """Tests for the PluginCapability dataclass."""

    def test_construction(self) -> None:
        """Can construct a valid PluginCapability."""
        c = PluginCapability(type="llm_provider")
        assert c.type == "llm_provider"
        assert c.protocol == ""
        assert c.version == "1.0.0"

    def test_frozen(self) -> None:
        """PluginCapability is frozen."""
        c = PluginCapability(type="llm_provider")
        with pytest.raises(AttributeError):
            c.type = "tts"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict returns a sorted dictionary."""
        c = PluginCapability(type="llm_provider", protocol="mod:Cls", version="2.0.0")
        d = c.to_dict()
        assert d["type"] == "llm_provider"
        assert d["protocol"] == "mod:Cls"
        assert d["version"] == "2.0.0"
        assert list(d.keys()) == sorted(d.keys())

    def test_from_dict(self) -> None:
        """from_dict constructs a valid PluginCapability."""
        c = PluginCapability.from_dict(
            {
                "type": "tts_provider",
                "protocol": "tts:TTS",
                "version": "1.2.0",
            }
        )
        assert c.type == "tts_provider"
        assert c.protocol == "tts:TTS"
        assert c.version == "1.2.0"

    def test_from_dict_defaults(self) -> None:
        """from_dict uses defaults for missing fields."""
        c = PluginCapability.from_dict({})
        assert c.type == ""
        assert c.protocol == ""
        assert c.version == "1.0.0"

    def test_round_trip(self) -> None:
        """to_dict -> from_dict preserves all fields."""
        original = PluginCapability(
            type="validator",
            protocol="val:Validator",
            version="3.0.0",
        )
        d = original.to_dict()
        restored = PluginCapability.from_dict(d)
        assert restored.type == original.type
        assert restored.protocol == original.protocol
        assert restored.version == original.version


# ============================================================================
# PluginDescriptor tests
# ============================================================================


class TestPluginDescriptor:
    """Tests for the PluginDescriptor dataclass."""

    def test_construction(self) -> None:
        """Can construct a valid PluginDescriptor."""
        desc = _valid_descriptor()
        assert desc.plugin_id == "test-plugin"
        assert desc.name == "Test Plugin"
        assert desc.version == "1.0.0"
        assert desc.entry_point == "test_module:TestPlugin"

    def test_frozen(self) -> None:
        """PluginDescriptor is frozen."""
        desc = _valid_descriptor()
        with pytest.raises(AttributeError):
            desc.plugin_id = "new"  # type: ignore[misc]

    def test_to_metadata(self) -> None:
        """to_metadata converts to a valid PluginMetadata."""
        desc = _valid_descriptor(
            author="Author",
            description="Desc",
            capabilities=("llm",),
            dependencies=("dep-a",),
        )
        m = desc.to_metadata()
        assert isinstance(m, PluginMetadata)
        assert m.id == desc.plugin_id
        assert m.name == desc.name
        assert m.version == desc.version
        assert m.entry_point == desc.entry_point
        assert m.author == desc.author
        assert m.description == desc.description
        assert m.capabilities == desc.capabilities
        assert m.dependencies == desc.dependencies

    def test_to_dict(self) -> None:
        """to_dict returns a sorted dictionary."""
        desc = _valid_descriptor()
        d = desc.to_dict()
        assert d["plugin_id"] == "test-plugin"
        assert list(d.keys()) == sorted(d.keys())

    def test_from_dict(self) -> None:
        """from_dict constructs a valid PluginDescriptor."""
        d = {
            "plugin_id": "x",
            "name": "X",
            "version": "1.0.0",
            "entry_point": "mod:Cls",
        }
        desc = PluginDescriptor.from_dict(d)
        assert desc.plugin_id == "x"
        assert desc.name == "X"

    def test_round_trip(self) -> None:
        """to_dict -> from_dict preserves all fields."""
        original = _valid_descriptor(
            author="Author",
            description="Desc",
            capabilities=("llm",),
            dependencies=("dep-a",),
            extra_metadata={"key": "value"},
        )
        d = original.to_dict()
        restored = PluginDescriptor.from_dict(d)
        assert restored.plugin_id == original.plugin_id
        assert restored.name == original.name
        assert restored.version == original.version
        assert restored.entry_point == original.entry_point
        assert restored.author == original.author
        assert restored.description == original.description
        assert restored.capabilities == original.capabilities
        assert restored.dependencies == original.dependencies
        assert restored.extra_metadata == original.extra_metadata

    def test_optional_defaults(self) -> None:
        """Optional fields have correct defaults."""
        desc = PluginDescriptor()
        assert desc.plugin_id == ""
        assert desc.name == ""
        assert desc.version == ""
        assert desc.author == ""
        assert desc.enabled is True
        assert desc.min_python == "3.10"
        assert desc.capabilities == ()
        assert desc.dependencies == ()
        assert desc.extra_metadata is None


# ============================================================================
# PluginRegistration tests
# ============================================================================


class TestPluginRegistration:
    """Tests for the PluginRegistration dataclass."""

    def test_construction(self) -> None:
        """Can construct a valid PluginRegistration."""
        r = PluginRegistration(metadata=_valid_metadata())
        assert r.metadata.id == "test-plugin"
        assert r.status == PluginStatus.DISCOVERED
        assert r.registered_at == 0.0
        assert r.load_time_ms == 0.0
        assert r.error_message == ""

    def test_frozen(self) -> None:
        """PluginRegistration is frozen."""
        r = PluginRegistration(metadata=_valid_metadata())
        with pytest.raises(AttributeError):
            r.status = PluginStatus.LOADED  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict returns a sorted dictionary."""
        r = PluginRegistration(
            metadata=_valid_metadata(),
            status=PluginStatus.LOADED,
            registered_at=1000.0,
            load_time_ms=50.0,
        )
        d = r.to_dict()
        assert d["status"] == "loaded"
        assert d["registered_at"] == 1000.0
        assert d["load_time_ms"] == 50.0
        assert list(d.keys()) == sorted(d.keys())

    def test_from_dict(self) -> None:
        """from_dict constructs a valid PluginRegistration."""
        d = {
            "metadata": {
                "id": "x",
                "name": "X",
                "version": "1.0.0",
                "entry_point": "m:C",
            },
            "status": "loaded",
            "registered_at": 1000.0,
            "load_time_ms": 50.0,
        }
        r = PluginRegistration.from_dict(d)
        assert r.metadata.id == "x"
        assert r.status == PluginStatus.LOADED
        assert r.registered_at == 1000.0
        assert r.load_time_ms == 50.0

    def test_round_trip(self) -> None:
        """to_dict -> from_dict preserves all fields."""
        original = PluginRegistration(
            metadata=_valid_metadata(),
            status=PluginStatus.ENABLED,
            registered_at=1000.0,
            load_time_ms=50.0,
            error_message="some error",
        )
        d = original.to_dict()
        restored = PluginRegistration.from_dict(d)
        assert restored.metadata.id == original.metadata.id
        assert restored.status == original.status
        assert restored.registered_at == original.registered_at
        assert restored.load_time_ms == original.load_time_ms
        assert restored.error_message == original.error_message

    def test_error_message_with_error_status(self) -> None:
        """Registration can have error_message with ERROR status."""
        r = PluginRegistration(
            metadata=_valid_metadata(),
            status=PluginStatus.ERROR,
            error_message="load failed",
        )
        assert r.error_message == "load failed"
        assert r.status == PluginStatus.ERROR


# ============================================================================
# PluginStatistics tests
# ============================================================================


class TestPluginStatistics:
    """Tests for the PluginStatistics dataclass."""

    def test_construction(self) -> None:
        """Can construct a valid PluginStatistics."""
        s = PluginStatistics()
        assert s.total_plugins == 0
        assert s.by_status == {}
        assert s.enabled_count == 0
        assert s.disabled_count == 0
        assert s.error_count == 0
        assert s.total_capabilities == 0

    def test_frozen(self) -> None:
        """PluginStatistics is frozen."""
        s = PluginStatistics()
        with pytest.raises(AttributeError):
            s.total_plugins = 5  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict returns a sorted dictionary."""
        s = PluginStatistics(
            total_plugins=3,
            by_status={"loaded": 2, "error": 1},
            enabled_count=2,
            disabled_count=0,
            error_count=1,
            total_capabilities=5,
        )
        d = s.to_dict()
        assert d["total_plugins"] == 3
        assert d["by_status"] == {"error": 1, "loaded": 2}
        assert list(d.keys()) == sorted(d.keys())

    def test_from_dict(self) -> None:
        """from_dict constructs a valid PluginStatistics."""
        d = {
            "total_plugins": 2,
            "by_status": {"loaded": 2},
            "enabled_count": 2,
        }
        s = PluginStatistics.from_dict(d)
        assert s.total_plugins == 2
        assert s.by_status == {"loaded": 2}
        assert s.enabled_count == 2

    def test_round_trip(self) -> None:
        """to_dict -> from_dict preserves all fields."""
        original = PluginStatistics(
            total_plugins=5,
            by_status={"loaded": 3, "error": 2},
            enabled_count=3,
            disabled_count=0,
            error_count=2,
            total_capabilities=10,
        )
        d = original.to_dict()
        restored = PluginStatistics.from_dict(d)
        assert restored.total_plugins == original.total_plugins
        assert restored.by_status == original.by_status
        assert restored.enabled_count == original.enabled_count
        assert restored.disabled_count == original.disabled_count
        assert restored.error_count == original.error_count
        assert restored.total_capabilities == original.total_capabilities


# ============================================================================
# PluginState tests
# ============================================================================


class TestPluginState:
    """Tests for the PluginState dataclass."""

    def test_construction(self) -> None:
        """Can construct a valid PluginState."""
        s = PluginState(metadata=_valid_metadata())
        assert s.metadata.id == "test-plugin"
        assert s.status == PluginStatus.DISCOVERED
        assert s.instance is None
        assert s.load_time_ms == 0.0
        assert s.error_message == ""
        assert s.error_traceback == ""
        assert s.enabled is True

    def test_mutable(self) -> None:
        """PluginState is mutable."""
        s = PluginState(metadata=_valid_metadata())
        s.status = PluginStatus.LOADED
        s.instance = "some_object"
        s.load_time_ms = 50.0
        s.error_message = "error"
        s.enabled = False
        assert s.status == PluginStatus.LOADED
        assert s.instance == "some_object"
        assert s.load_time_ms == 50.0
        assert s.error_message == "error"
        assert s.enabled is False

    def test_to_dict(self) -> None:
        """to_dict returns a sorted dictionary."""
        s = PluginState(
            metadata=_valid_metadata(),
            status=PluginStatus.LOADED,
            load_time_ms=50.0,
        )
        d = s.to_dict()
        assert d["status"] == "loaded"
        assert d["load_time_ms"] == 50.0
        # instance is NOT serialized
        assert "instance" not in d
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_excludes_instance(self) -> None:
        """to_dict does not serialize the instance field."""
        s = PluginState(metadata=_valid_metadata(), instance="object")
        d = s.to_dict()
        assert "instance" not in d

    def test_from_dict(self) -> None:
        """from_dict constructs a valid PluginState."""
        d = {
            "metadata": {
                "id": "x",
                "name": "X",
                "version": "1.0.0",
                "entry_point": "m:C",
            },
            "status": "loaded",
            "load_time_ms": 50.0,
        }
        s = PluginState.from_dict(d)
        assert s.metadata.id == "x"
        assert s.status == PluginStatus.LOADED
        assert s.load_time_ms == 50.0
        assert s.instance is None

    def test_from_dict_instance_always_none(self) -> None:
        """from_dict always sets instance to None."""
        d = {
            "metadata": {
                "id": "x",
                "name": "X",
                "version": "1.0.0",
                "entry_point": "m:C",
            },
        }
        s = PluginState.from_dict(d)
        assert s.instance is None

    def test_round_trip(self) -> None:
        """to_dict -> from_dict preserves all serialized fields."""
        original = PluginState(
            metadata=_valid_metadata(),
            status=PluginStatus.ERROR,
            load_time_ms=100.0,
            error_message="failed",
            error_traceback="Traceback...",
            enabled=False,
        )
        d = original.to_dict()
        restored = PluginState.from_dict(d)
        assert restored.metadata.id == original.metadata.id
        assert restored.status == original.status
        assert restored.load_time_ms == original.load_time_ms
        assert restored.error_message == original.error_message
        assert restored.error_traceback == original.error_traceback
        assert restored.enabled == original.enabled

    def test_to_registration(self) -> None:
        """to_registration creates a frozen registration snapshot."""
        s = PluginState(
            metadata=_valid_metadata(),
            status=PluginStatus.LOADED,
            load_time_ms=50.0,
            error_message="err",
        )
        r = s.to_registration()
        assert isinstance(r, PluginRegistration)
        assert r.metadata.id == "test-plugin"
        assert r.status == PluginStatus.LOADED
        assert r.load_time_ms == 50.0
        assert r.error_message == "err"

    def test_deterministic_serialization(self) -> None:
        """Multiple to_dict() calls produce identical results."""
        s = PluginState(metadata=_valid_metadata(), status=PluginStatus.LOADED)
        d1 = s.to_dict()
        d2 = s.to_dict()
        assert d1 == d2


# ============================================================================
# Architecture boundary tests
# ============================================================================


class TestArchitectureBoundaries:
    """Verify architecture rules via AST analysis."""

    def test_no_forbidden_imports_in_models(self) -> None:
        """models.py must not import any forbidden module."""
        source_file = PLUGINS_DIR / "models.py"
        tree = ast.parse(source_file.read_text())
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in FORBIDDEN_IMPORTS:
            assert forbidden not in imported_modules, (
                f"models.py imports forbidden module: {forbidden}"
            )

    def test_no_forbidden_imports_in_exceptions(self) -> None:
        """exceptions.py must not import any forbidden module."""
        source_file = PLUGINS_DIR / "exceptions.py"
        tree = ast.parse(source_file.read_text())
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in FORBIDDEN_IMPORTS:
            assert forbidden not in imported_modules, (
                f"exceptions.py imports forbidden module: {forbidden}"
            )

    def test_no_forbidden_imports_in_validator(self) -> None:
        """validator.py must not import any forbidden module."""
        source_file = PLUGINS_DIR / "validator.py"
        tree = ast.parse(source_file.read_text())
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in FORBIDDEN_IMPORTS:
            assert forbidden not in imported_modules, (
                f"validator.py imports forbidden module: {forbidden}"
            )

    def test_no_forbidden_imports_in_registry(self) -> None:
        """registry.py must not import any forbidden module."""
        source_file = PLUGINS_DIR / "registry.py"
        tree = ast.parse(source_file.read_text())
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in FORBIDDEN_IMPORTS:
            assert forbidden not in imported_modules, (
                f"registry.py imports forbidden module: {forbidden}"
            )

    def test_no_forbidden_imports_in_manager(self) -> None:
        """manager.py must not import any forbidden module."""
        source_file = PLUGINS_DIR / "manager.py"
        tree = ast.parse(source_file.read_text())
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        for forbidden in FORBIDDEN_IMPORTS:
            assert forbidden not in imported_modules, (
                f"manager.py imports forbidden module: {forbidden}"
            )


# ============================================================================
# Module exports tests
# ============================================================================


class TestModuleExports:
    """Verify __all__ exports are complete and importable."""

    def test_all_sorted(self) -> None:
        """__all__ is alphabetically sorted."""
        from docshort.plugins import __all__ as all_exports

        assert list(all_exports) == sorted(all_exports)

    def test_all_contains_core_classes(self) -> None:
        """__all__ contains all core classes."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "PluginManager",
            "PluginRegistry",
        ]:
            assert name in all_exports, f"Missing from __all__: {name}"

    def test_all_contains_models(self) -> None:
        """__all__ contains all model types."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "PluginCapability",
            "PluginCapabilityType",
            "PluginDescriptor",
            "PluginMetadata",
            "PluginRegistration",
            "PluginState",
            "PluginStatistics",
            "PluginStatus",
        ]:
            assert name in all_exports, f"Missing from __all__: {name}"

    def test_all_contains_exceptions(self) -> None:
        """__all__ contains all exception types."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "PluginLoadError",
            "PluginManagerError",
            "PluginRegistrationError",
            "PluginStateError",
            "PluginValidationError",
        ]:
            assert name in all_exports, f"Missing from __all__: {name}"

    def test_all_contains_validators(self) -> None:
        """__all__ contains all validation functions."""
        from docshort.plugins import __all__ as all_exports

        for name in [
            "validate_plugin_descriptor",
            "validate_plugin_metadata",
            "validate_plugin_registration",
        ]:
            assert name in all_exports, f"Missing from __all__: {name}"

    def test_all_importable(self) -> None:
        """All items in __all__ are importable."""
        import docshort.plugins as pkg
        from docshort.plugins import __all__ as all_exports

        for name in all_exports:
            assert hasattr(pkg, name), f"Cannot import: {name}"
