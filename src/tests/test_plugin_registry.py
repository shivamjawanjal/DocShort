"""Comprehensive tests for Plugin Registry (TASK-015 Milestone 1).

Tests cover:

    - PluginRegistry construction
    - register() (success, duplicate prevention)
    - unregister() (success, idempotent)
    - get() (success, not found)
    - contains()
    - all_plugins() (deterministic ordering)
    - count()
    - clear()
    - sorted_ids()
    - statistics()
    - registrations()
    - ids_by_status()
    - Deterministic ordering (sorted by ID)
    - Edge cases

Target: 45-55 tests.
"""

from __future__ import annotations

import pytest

from docshort.plugins.exceptions import (
    PluginRegistrationError,
    PluginStateError,
)
from docshort.plugins.models import (
    PluginMetadata,
    PluginState,
    PluginStatus,
)
from docshort.plugins.registry import PluginRegistry

# ============================================================================
# Helpers
# ============================================================================


def _valid_metadata(plugin_id: str = "test-plugin", **overrides: object) -> PluginMetadata:
    """Create a valid PluginMetadata with optional overrides."""
    defaults: dict[str, object] = {
        "id": plugin_id,
        "name": f"Plugin {plugin_id}",
        "version": "1.0.0",
        "entry_point": "test_module:TestPlugin",
    }
    defaults.update(overrides)
    return PluginMetadata(**defaults)  # type: ignore[arg-type]


def _make_registry(*plugin_ids: str) -> PluginRegistry:
    """Create a PluginRegistry with the given plugin IDs."""
    registry = PluginRegistry()
    for pid in plugin_ids:
        registry.register(_valid_metadata(plugin_id=pid))
    return registry


# ============================================================================
# Construction tests
# ============================================================================


class TestPluginRegistryConstruction:
    """Tests for PluginRegistry construction."""

    def test_empty_registry(self) -> None:
        """New registry is empty."""
        r = PluginRegistry()
        assert r.count() == 0
        assert r.all_plugins() == []
        assert r.sorted_ids() == []

    def test_no_shared_state(self) -> None:
        """Two registries are independent."""
        r1 = PluginRegistry()
        r2 = PluginRegistry()
        r1.register(_valid_metadata(plugin_id="a"))
        assert r1.count() == 1
        assert r2.count() == 0


# ============================================================================
# register() tests
# ============================================================================


class TestPluginRegistryRegister:
    """Tests for PluginRegistry.register()."""

    def test_register_single(self) -> None:
        """Register a single plugin."""
        r = PluginRegistry()
        state = r.register(_valid_metadata(plugin_id="a"))
        assert state.metadata.id == "a"
        assert state.status == PluginStatus.DISCOVERED
        assert r.count() == 1

    def test_register_multiple(self) -> None:
        """Register multiple plugins."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="a"))
        r.register(_valid_metadata(plugin_id="b"))
        r.register(_valid_metadata(plugin_id="c"))
        assert r.count() == 3

    def test_register_duplicate_raises(self) -> None:
        """Registering a duplicate ID raises PluginRegistrationError."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="a"))
        with pytest.raises(PluginRegistrationError, match="already registered"):
            r.register(_valid_metadata(plugin_id="a"))

    def test_register_duplicate_includes_plugin_id(self) -> None:
        """Duplicate error includes the plugin_id."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="my-plugin"))
        with pytest.raises(PluginRegistrationError) as exc_info:
            r.register(_valid_metadata(plugin_id="my-plugin"))
        assert exc_info.value.plugin_id == "my-plugin"

    def test_register_returns_state(self) -> None:
        """register() returns a PluginState."""
        r = PluginRegistry()
        state = r.register(_valid_metadata(plugin_id="a"))
        assert isinstance(state, PluginState)
        assert state.metadata.id == "a"
        assert state.status == PluginStatus.DISCOVERED
        assert state.instance is None

    def test_register_preserves_metadata(self) -> None:
        """register() preserves all metadata fields."""
        r = PluginRegistry()
        m = _valid_metadata(
            plugin_id="a",
            author="Author",
            description="Desc",
            capabilities=("llm",),
        )
        state = r.register(m)
        assert state.metadata.author == "Author"
        assert state.metadata.description == "Desc"
        assert state.metadata.capabilities == ("llm",)


# ============================================================================
# unregister() tests
# ============================================================================


class TestPluginRegistryUnregister:
    """Tests for PluginRegistry.unregister()."""

    def test_unregister_existing(self) -> None:
        """Unregister an existing plugin."""
        r = _make_registry("a", "b")
        r.unregister("a")
        assert r.count() == 1
        assert not r.contains("a")
        assert r.contains("b")

    def test_unregister_nonexistent_noop(self) -> None:
        """Unregistering a nonexistent plugin is a no-op."""
        r = _make_registry("a")
        r.unregister("nonexistent")
        assert r.count() == 1

    def test_unregister_empty_registry(self) -> None:
        """Unregistering from an empty registry is a no-op."""
        r = PluginRegistry()
        r.unregister("nonexistent")
        assert r.count() == 0

    def test_unregister_removes_from_sorted_ids(self) -> None:
        """Unregistered ID is removed from sorted_ids()."""
        r = _make_registry("a", "b", "c")
        r.unregister("b")
        assert r.sorted_ids() == ["a", "c"]

    def test_unregister_all(self) -> None:
        """Unregister all plugins leaves an empty registry."""
        r = _make_registry("a", "b")
        r.unregister("a")
        r.unregister("b")
        assert r.count() == 0
        assert r.all_plugins() == []


# ============================================================================
# get() tests
# ============================================================================


class TestPluginRegistryGet:
    """Tests for PluginRegistry.get()."""

    def test_get_existing(self) -> None:
        """Get an existing plugin."""
        r = _make_registry("a")
        state = r.get("a")
        assert state.metadata.id == "a"

    def test_get_not_found(self) -> None:
        """Get a nonexistent plugin raises PluginStateError."""
        r = _make_registry("a")
        with pytest.raises(PluginStateError, match="not registered"):
            r.get("nonexistent")

    def test_get_not_found_includes_plugin_id(self) -> None:
        """Get error includes the plugin_id."""
        r = PluginRegistry()
        with pytest.raises(PluginStateError) as exc_info:
            r.get("missing")
        assert exc_info.value.plugin_id == "missing"

    def test_get_returns_same_object(self) -> None:
        """Multiple get() calls return the same object."""
        r = _make_registry("a")
        s1 = r.get("a")
        s2 = r.get("a")
        assert s1 is s2


# ============================================================================
# contains() tests
# ============================================================================


class TestPluginRegistryContains:
    """Tests for PluginRegistry.contains()."""

    def test_contains_existing(self) -> None:
        """contains() returns True for existing plugin."""
        r = _make_registry("a")
        assert r.contains("a") is True

    def test_contains_nonexistent(self) -> None:
        """contains() returns False for nonexistent plugin."""
        r = _make_registry("a")
        assert r.contains("nonexistent") is False

    def test_contains_empty_registry(self) -> None:
        """contains() returns False for empty registry."""
        r = PluginRegistry()
        assert r.contains("a") is False

    def test_contains_after_unregister(self) -> None:
        """contains() returns False after unregister."""
        r = _make_registry("a")
        r.unregister("a")
        assert r.contains("a") is False


# ============================================================================
# all_plugins() tests
# ============================================================================


class TestPluginRegistryAllPlugins:
    """Tests for PluginRegistry.all_plugins()."""

    def test_empty(self) -> None:
        """Empty registry returns empty list."""
        r = PluginRegistry()
        assert r.all_plugins() == []

    def test_single(self) -> None:
        """Single plugin returns a list of one."""
        r = _make_registry("a")
        plugins = r.all_plugins()
        assert len(plugins) == 1
        assert plugins[0].metadata.id == "a"

    def test_deterministic_ordering(self) -> None:
        """Results are sorted by plugin ID."""
        r = _make_registry("c", "a", "b")
        plugins = r.all_plugins()
        ids = [p.metadata.id for p in plugins]
        assert ids == ["a", "b", "c"]

    def test_deterministic_ordering_repeated(self) -> None:
        """Multiple calls produce the same order."""
        r = _make_registry("z", "m", "a")
        ids1 = [p.metadata.id for p in r.all_plugins()]
        ids2 = [p.metadata.id for p in r.all_plugins()]
        assert ids1 == ids2


# ============================================================================
# count() tests
# ============================================================================


class TestPluginRegistryCount:
    """Tests for PluginRegistry.count()."""

    def test_empty(self) -> None:
        """Empty registry has count 0."""
        r = PluginRegistry()
        assert r.count() == 0

    def test_after_register(self) -> None:
        """Count increases after register."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="a"))
        assert r.count() == 1
        r.register(_valid_metadata(plugin_id="b"))
        assert r.count() == 2

    def test_after_unregister(self) -> None:
        """Count decreases after unregister."""
        r = _make_registry("a", "b")
        r.unregister("a")
        assert r.count() == 1


# ============================================================================
# clear() tests
# ============================================================================


class TestPluginRegistryClear:
    """Tests for PluginRegistry.clear()."""

    def test_clear_nonempty(self) -> None:
        """Clear removes all plugins."""
        r = _make_registry("a", "b", "c")
        r.clear()
        assert r.count() == 0
        assert r.all_plugins() == []
        assert r.sorted_ids() == []

    def test_clear_empty(self) -> None:
        """Clear on empty registry is a no-op."""
        r = PluginRegistry()
        r.clear()
        assert r.count() == 0

    def test_can_register_after_clear(self) -> None:
        """Can register new plugins after clear."""
        r = _make_registry("a")
        r.clear()
        r.register(_valid_metadata(plugin_id="b"))
        assert r.count() == 1
        assert r.contains("b")


# ============================================================================
# sorted_ids() tests
# ============================================================================


class TestPluginRegistrySortedIds:
    """Tests for PluginRegistry.sorted_ids()."""

    def test_empty(self) -> None:
        """Empty registry returns empty list."""
        r = PluginRegistry()
        assert r.sorted_ids() == []

    def test_sorted_alphabetically(self) -> None:
        """IDs are sorted alphabetically."""
        r = _make_registry("z", "a", "m")
        assert r.sorted_ids() == ["a", "m", "z"]

    def test_after_unregister(self) -> None:
        """Unregistered ID is removed from sorted list."""
        r = _make_registry("a", "b", "c")
        r.unregister("b")
        assert r.sorted_ids() == ["a", "c"]


# ============================================================================
# statistics() tests
# ============================================================================


class TestPluginRegistryStatistics:
    """Tests for PluginRegistry.statistics()."""

    def test_empty_registry(self) -> None:
        """Empty registry returns zero statistics."""
        r = PluginRegistry()
        s = r.statistics()
        assert s.total_plugins == 0
        assert s.enabled_count == 0
        assert s.disabled_count == 0
        assert s.error_count == 0
        assert s.total_capabilities == 0

    def test_single_plugin(self) -> None:
        """Single plugin statistics."""
        r = _make_registry("a")
        s = r.statistics()
        assert s.total_plugins == 1
        assert s.enabled_count == 1
        assert s.by_status == {"discovered": 1}

    def test_multiple_plugins(self) -> None:
        """Multiple plugin statistics."""
        r = _make_registry("a", "b", "c")
        s = r.statistics()
        assert s.total_plugins == 3
        assert s.by_status == {"discovered": 3}

    def test_capabilities_counted(self) -> None:
        """Capabilities are counted in statistics."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="a", capabilities=("llm", "tts")))
        r.register(_valid_metadata(plugin_id="b", capabilities=("llm",)))
        s = r.statistics()
        assert s.total_capabilities == 3

    def test_statistics_returns_new_object(self) -> None:
        """statistics() returns a new PluginStatistics each time."""
        r = _make_registry("a")
        s1 = r.statistics()
        s2 = r.statistics()
        assert s1 is not s2
        assert s1.total_plugins == s2.total_plugins

    def test_statistics_is_frozen(self) -> None:
        """PluginStatistics is frozen."""
        r = _make_registry("a")
        s = r.statistics()
        with pytest.raises(AttributeError):
            s.total_plugins = 5  # type: ignore[misc]

    def test_statistics_deterministic(self) -> None:
        """Multiple statistics calls produce identical results."""
        r = _make_registry("c", "a", "b")
        s1 = r.statistics()
        s2 = r.statistics()
        assert s1.to_dict() == s2.to_dict()


# ============================================================================
# registrations() tests
# ============================================================================


class TestPluginRegistryRegistrations:
    """Tests for PluginRegistry.registrations()."""

    def test_empty(self) -> None:
        """Empty registry returns empty list."""
        r = PluginRegistry()
        assert r.registrations() == []

    def test_returns_frozen_snapshots(self) -> None:
        """registrations() returns PluginRegistration objects."""
        r = _make_registry("a")
        regs = r.registrations()
        assert len(regs) == 1
        assert regs[0].metadata.id == "a"
        assert regs[0].status == PluginStatus.DISCOVERED

    def test_deterministic_ordering(self) -> None:
        """Results are sorted by plugin ID."""
        r = _make_registry("c", "a", "b")
        regs = r.registrations()
        ids = [reg.metadata.id for reg in regs]
        assert ids == ["a", "b", "c"]


# ============================================================================
# ids_by_status() tests
# ============================================================================


class TestPluginRegistryIdsByStatus:
    """Tests for PluginRegistry.ids_by_status()."""

    def test_empty(self) -> None:
        """Empty registry returns empty list."""
        r = PluginRegistry()
        assert r.ids_by_status(PluginStatus.DISCOVERED) == []

    def test_filters_by_status(self) -> None:
        """Filters plugins by status."""
        r = _make_registry("a", "b", "c")
        r.get("a").status = PluginStatus.LOADED
        r.get("b").status = PluginStatus.DISCOVERED
        r.get("c").status = PluginStatus.LOADED
        discovered = r.ids_by_status(PluginStatus.DISCOVERED)
        loaded = r.ids_by_status(PluginStatus.LOADED)
        assert discovered == ["b"]
        assert loaded == ["a", "c"]

    def test_sorted_results(self) -> None:
        """Results are sorted by plugin ID."""
        r = _make_registry("c", "a", "b")
        r.get("c").status = PluginStatus.LOADED
        r.get("a").status = PluginStatus.LOADED
        r.get("b").status = PluginStatus.LOADED
        loaded = r.ids_by_status(PluginStatus.LOADED)
        assert loaded == ["a", "b", "c"]

    def test_no_match(self) -> None:
        """No matches returns empty list."""
        r = _make_registry("a")
        r.get("a").status = PluginStatus.DISCOVERED
        loaded = r.ids_by_status(PluginStatus.LOADED)
        assert loaded == []


# ============================================================================
# Edge cases
# ============================================================================


class TestPluginRegistryEdgeCases:
    """Edge case tests for PluginRegistry."""

    def test_register_unregister_re_register(self) -> None:
        """Can re-register after unregister."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="a"))
        r.unregister("a")
        r.register(_valid_metadata(plugin_id="a"))
        assert r.count() == 1
        assert r.contains("a")

    def test_many_plugins(self) -> None:
        """Registry handles many plugins."""
        r = PluginRegistry()
        for i in range(100):
            r.register(_valid_metadata(plugin_id=f"plugin-{i:03d}"))
        assert r.count() == 100
        ids = r.sorted_ids()
        assert len(ids) == 100
        assert ids == sorted(ids)

    def test_plugin_ids_with_special_chars(self) -> None:
        """Registry handles plugin IDs with hyphens and underscores."""
        r = PluginRegistry()
        r.register(_valid_metadata(plugin_id="my-plugin_v2"))
        r.register(_valid_metadata(plugin_id="another-plugin"))
        assert r.count() == 2
        assert r.contains("my-plugin_v2")
        assert r.contains("another-plugin")

    def test_state_mutation_affects_registry(self) -> None:
        """Mutating a PluginState from get() affects the registry."""
        r = _make_registry("a")
        state = r.get("a")
        state.status = PluginStatus.LOADED
        state.instance = "object"
        # The registry's state is the same object
        assert r.get("a").status == PluginStatus.LOADED
        assert r.get("a").instance == "object"
