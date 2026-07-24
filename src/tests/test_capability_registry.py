"""Comprehensive tests for Capability Registry.

Tests cover:

    - Construction
    - register()
    - unregister()
    - unregister_capability()
    - get_by_capability()
    - get_all_capabilities()
    - has_capability()
    - has_plugin_capability()
    - clear()
    - count_plugins()
    - capability_types()
    - plugin_capabilities()
    - Edge cases
    - Architecture boundaries

Target: 45-60 tests.
"""

from __future__ import annotations

import ast
from pathlib import Path

from docshort.plugins.capability_registry import CapabilityRegistry

# ============================================================================
# Helpers
# ============================================================================

CAPABILITY_SOURCE = (
    Path(__file__).resolve().parents[1] / "docshort" / "plugins" / "capability_registry.py"
)

FORBIDDEN_IMPORTS = frozenset(
    {
        "docshort.plugins.registry",
        "docshort.plugins.models",
        "docshort.plugins.exceptions",
        "docshort.plugins.loader",
        "docshort.plugins.discovery",
    }
)


def _make_registry(*entries: tuple[str, str]) -> CapabilityRegistry:
    """Create a CapabilityRegistry with the given (cap_type, plugin_id) pairs."""
    registry = CapabilityRegistry()
    for cap_type, plugin_id in entries:
        registry.register(cap_type, plugin_id)
    return registry


# ============================================================================
# Construction tests
# ============================================================================


class TestCapabilityRegistryConstruction:
    """Tests for CapabilityRegistry construction."""

    def test_empty_registry(self) -> None:
        """New registry is empty with no capabilities."""
        r = CapabilityRegistry()
        assert r.capability_types() == []
        assert r.get_all_capabilities() == {}

    def test_no_shared_state(self) -> None:
        """Two registries are independent instances."""
        r1 = CapabilityRegistry()
        r2 = CapabilityRegistry()
        r1.register("llm_provider", "alpha")
        assert r1.count_plugins("llm_provider") == 1
        assert r2.count_plugins("llm_provider") == 0


# ============================================================================
# register() tests
# ============================================================================


class TestCapabilityRegistryRegister:
    """Tests for CapabilityRegistry.register()."""

    def test_register_single(self) -> None:
        """Register a single capability association."""
        r = CapabilityRegistry()
        r.register("llm_provider", "my-llm")
        assert r.has_plugin_capability("llm_provider", "my-llm")
        assert r.count_plugins("llm_provider") == 1

    def test_register_multiple_same_plugin(self) -> None:
        """Register one plugin with multiple capability types."""
        r = CapabilityRegistry()
        r.register("llm_provider", "multi-plugin")
        r.register("tts_provider", "multi-plugin")
        assert r.has_plugin_capability("llm_provider", "multi-plugin")
        assert r.has_plugin_capability("tts_provider", "multi-plugin")
        assert r.plugin_capabilities("multi-plugin") == [
            "llm_provider",
            "tts_provider",
        ]

    def test_register_multiple_plugins_same_capability(self) -> None:
        """Register multiple plugins for the same capability type."""
        r = CapabilityRegistry()
        r.register("llm_provider", "alpha")
        r.register("llm_provider", "beta")
        r.register("llm_provider", "gamma")
        providers = r.get_by_capability("llm_provider")
        assert providers == ["alpha", "beta", "gamma"]

    def test_register_idempotent(self) -> None:
        """Registering the same plugin twice is idempotent."""
        r = CapabilityRegistry()
        r.register("llm_provider", "my-llm")
        r.register("llm_provider", "my-llm")
        assert r.count_plugins("llm_provider") == 1

    def test_register_preserves_existing(self) -> None:
        """Registering a new plugin does not affect existing ones."""
        r = CapabilityRegistry()
        r.register("llm_provider", "alpha")
        r.register("llm_provider", "beta")
        assert r.get_by_capability("llm_provider") == ["alpha", "beta"]

    def test_register_deterministic_output(self) -> None:
        """Multiple registrations produce deterministic sorted results."""
        r = CapabilityRegistry()
        for pid in ["zeta", "alpha", "mu", "beta"]:
            r.register("llm_provider", pid)
        assert r.get_by_capability("llm_provider") == [
            "alpha",
            "beta",
            "mu",
            "zeta",
        ]


# ============================================================================
# unregister() tests
# ============================================================================


class TestCapabilityRegistryUnregister:
    """Tests for CapabilityRegistry.unregister()."""

    def test_unregister_removes_from_all_capabilities(self) -> None:
        """Unregister removes a plugin from every capability type."""
        r = _make_registry(
            ("llm_provider", "shared"),
            ("tts_provider", "shared"),
        )
        r.unregister("shared")
        assert r.has_plugin_capability("llm_provider", "shared") is False
        assert r.has_plugin_capability("tts_provider", "shared") is False

    def test_unregister_noop_unknown_plugin(self) -> None:
        """Unregistering an unknown plugin is a no-op."""
        r = _make_registry(("llm_provider", "alpha"))
        r.unregister("nonexistent")
        assert r.count_plugins("llm_provider") == 1

    def test_unregister_noop_empty_registry(self) -> None:
        """Unregistering from an empty registry is a no-op."""
        r = CapabilityRegistry()
        r.unregister("nonexistent")
        assert r.capability_types() == []

    def test_unregister_only_removes_target(self) -> None:
        """Unregistering a plugin does not affect other plugins."""
        r = _make_registry(
            ("llm_provider", "alpha"),
            ("llm_provider", "beta"),
        )
        r.unregister("alpha")
        assert r.get_by_capability("llm_provider") == ["beta"]
        assert r.has_plugin_capability("llm_provider", "alpha") is False


# ============================================================================
# unregister_capability() tests
# ============================================================================


class TestCapabilityRegistryUnregisterCapability:
    """Tests for CapabilityRegistry.unregister_capability()."""

    def test_removes_specific_association(self) -> None:
        """Unregister a specific plugin from a specific capability."""
        r = _make_registry(
            ("llm_provider", "alpha"),
            ("tts_provider", "alpha"),
        )
        r.unregister_capability("llm_provider", "alpha")
        assert r.has_plugin_capability("llm_provider", "alpha") is False
        assert r.has_plugin_capability("tts_provider", "alpha") is True

    def test_noop_unknown_capability(self) -> None:
        """Unregistering from an unknown capability type is a no-op."""
        r = _make_registry(("llm_provider", "alpha"))
        r.unregister_capability("nonexistent_type", "alpha")
        assert r.count_plugins("llm_provider") == 1

    def test_noop_unknown_plugin(self) -> None:
        """Unregistering an unknown plugin from a capability is a no-op."""
        r = _make_registry(("llm_provider", "alpha"))
        r.unregister_capability("llm_provider", "beta")
        assert r.get_by_capability("llm_provider") == ["alpha"]


# ============================================================================
# get_by_capability() tests
# ============================================================================


class TestCapabilityRegistryGetByCapability:
    """Tests for CapabilityRegistry.get_by_capability()."""

    def test_returns_sorted_plugin_ids(self) -> None:
        """Results are sorted alphabetically by plugin ID."""
        r = _make_registry(
            ("llm_provider", "charlie"),
            ("llm_provider", "alpha"),
            ("llm_provider", "bravo"),
        )
        assert r.get_by_capability("llm_provider") == [
            "alpha",
            "bravo",
            "charlie",
        ]

    def test_unknown_type_returns_empty(self) -> None:
        """Unknown capability type returns an empty list."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.get_by_capability("nonexistent") == []

    def test_single_plugin(self) -> None:
        """Single plugin for a capability returns a one-element list."""
        r = _make_registry(("llm_provider", "only-one"))
        assert r.get_by_capability("llm_provider") == ["only-one"]

    def test_multiple_plugins_sorted(self) -> None:
        """Multiple plugins are returned in sorted order."""
        r = _make_registry(
            ("stt_provider", "zebra"),
            ("stt_provider", "ant"),
            ("stt_provider", "monkey"),
        )
        result = r.get_by_capability("stt_provider")
        assert result == ["ant", "monkey", "zebra"]

    def test_after_unregister(self) -> None:
        """Unregistered plugin is excluded from results."""
        r = _make_registry(
            ("llm_provider", "alpha"),
            ("llm_provider", "beta"),
            ("llm_provider", "gamma"),
        )
        r.unregister_capability("llm_provider", "beta")
        assert r.get_by_capability("llm_provider") == ["alpha", "gamma"]


# ============================================================================
# get_all_capabilities() tests
# ============================================================================


class TestCapabilityRegistryGetAllCapabilities:
    """Tests for CapabilityRegistry.get_all_capabilities()."""

    def test_empty_registry(self) -> None:
        """Empty registry returns an empty dict."""
        r = CapabilityRegistry()
        assert r.get_all_capabilities() == {}

    def test_single_type(self) -> None:
        """Single capability type with plugins."""
        r = _make_registry(
            ("llm_provider", "beta"),
            ("llm_provider", "alpha"),
        )
        result = r.get_all_capabilities()
        assert result == {"llm_provider": ["alpha", "beta"]}

    def test_multiple_types_sorted(self) -> None:
        """Multiple capability types are sorted by type key."""
        r = _make_registry(
            ("tts_provider", "alpha"),
            ("llm_provider", "alpha"),
            ("stt_provider", "alpha"),
        )
        result = r.get_all_capabilities()
        assert list(result.keys()) == ["llm_provider", "stt_provider", "tts_provider"]

    def test_excludes_empty_sets(self) -> None:
        """Capability types with no remaining plugins are excluded."""
        r = _make_registry(("llm_provider", "alpha"), ("tts_provider", "beta"))
        r.unregister("alpha")
        result = r.get_all_capabilities()
        assert "llm_provider" not in result
        assert "tts_provider" in result


# ============================================================================
# has_capability() tests
# ============================================================================


class TestCapabilityRegistryHasCapability:
    """Tests for CapabilityRegistry.has_capability()."""

    def test_exists(self) -> None:
        """Returns True when at least one plugin provides the capability."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.has_capability("llm_provider") is True

    def test_does_not_exist(self) -> None:
        """Returns False when no plugin provides the capability."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.has_capability("tts_provider") is False

    def test_exists_but_empty_after_unregister(self) -> None:
        """Returns False when capability type exists but has no plugins."""
        r = _make_registry(("llm_provider", "alpha"))
        r.unregister("alpha")
        assert r.has_capability("llm_provider") is False


# ============================================================================
# has_plugin_capability() tests
# ============================================================================


class TestCapabilityRegistryHasPluginCapability:
    """Tests for CapabilityRegistry.has_plugin_capability()."""

    def test_has(self) -> None:
        """Returns True when the plugin provides the capability."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.has_plugin_capability("llm_provider", "alpha") is True

    def test_does_not_have(self) -> None:
        """Returns False when the plugin does not provide the capability."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.has_plugin_capability("llm_provider", "beta") is False

    def test_after_unregister(self) -> None:
        """Returns False after the plugin association is removed."""
        r = _make_registry(("llm_provider", "alpha"))
        r.unregister_capability("llm_provider", "alpha")
        assert r.has_plugin_capability("llm_provider", "alpha") is False

    def test_different_capability(self) -> None:
        """Returns False for a capability the plugin does not provide."""
        r = _make_registry(
            ("llm_provider", "alpha"),
            ("tts_provider", "alpha"),
        )
        assert r.has_plugin_capability("stt_provider", "alpha") is False


# ============================================================================
# clear() tests
# ============================================================================


class TestCapabilityRegistryClear:
    """Tests for CapabilityRegistry.clear()."""

    def test_clears_all(self) -> None:
        """Clear removes all capability associations."""
        r = _make_registry(
            ("llm_provider", "alpha"),
            ("tts_provider", "beta"),
        )
        r.clear()
        assert r.get_all_capabilities() == {}
        assert r.capability_types() == []

    def test_noop_on_empty(self) -> None:
        """Clear on an empty registry is a no-op."""
        r = CapabilityRegistry()
        r.clear()
        assert r.get_all_capabilities() == {}

    def test_can_register_after_clear(self) -> None:
        """Can register new capabilities after clearing."""
        r = _make_registry(("llm_provider", "alpha"))
        r.clear()
        r.register("tts_provider", "beta")
        assert r.has_plugin_capability("tts_provider", "beta")
        assert r.count_plugins("tts_provider") == 1


# ============================================================================
# count_plugins() tests
# ============================================================================


class TestCapabilityRegistryCountPlugins:
    """Tests for CapabilityRegistry.count_plugins()."""

    def test_empty(self) -> None:
        """Unknown capability type returns 0."""
        r = CapabilityRegistry()
        assert r.count_plugins("llm_provider") == 0

    def test_single(self) -> None:
        """Single plugin returns count of 1."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.count_plugins("llm_provider") == 1

    def test_multiple(self) -> None:
        """Multiple plugins returns correct count."""
        r = _make_registry(
            ("llm_provider", "alpha"),
            ("llm_provider", "beta"),
            ("llm_provider", "gamma"),
        )
        assert r.count_plugins("llm_provider") == 3


# ============================================================================
# capability_types() tests
# ============================================================================


class TestCapabilityRegistryCapabilityTypes:
    """Tests for CapabilityRegistry.capability_types()."""

    def test_empty(self) -> None:
        """Empty registry returns an empty list."""
        r = CapabilityRegistry()
        assert r.capability_types() == []

    def test_single(self) -> None:
        """Single capability type is returned."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.capability_types() == ["llm_provider"]

    def test_sorted(self) -> None:
        """Capability types are returned in sorted order."""
        r = _make_registry(
            ("tts_provider", "alpha"),
            ("llm_provider", "alpha"),
            ("stt_provider", "alpha"),
        )
        assert r.capability_types() == [
            "llm_provider",
            "stt_provider",
            "tts_provider",
        ]


# ============================================================================
# plugin_capabilities() tests
# ============================================================================


class TestCapabilityRegistryPluginCapabilities:
    """Tests for CapabilityRegistry.plugin_capabilities()."""

    def test_no_capabilities(self) -> None:
        """Plugin with no registered capabilities returns empty list."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.plugin_capabilities("nonexistent") == []

    def test_single(self) -> None:
        """Plugin with one capability returns a single-element list."""
        r = _make_registry(("llm_provider", "alpha"))
        assert r.plugin_capabilities("alpha") == ["llm_provider"]

    def test_multiple_sorted(self) -> None:
        """Plugin with multiple capabilities returns sorted list."""
        r = _make_registry(
            ("tts_provider", "alpha"),
            ("llm_provider", "alpha"),
            ("stt_provider", "alpha"),
        )
        assert r.plugin_capabilities("alpha") == [
            "llm_provider",
            "stt_provider",
            "tts_provider",
        ]


# ============================================================================
# Edge cases
# ============================================================================


class TestCapabilityRegistryEdgeCases:
    """Edge case tests for CapabilityRegistry."""

    def test_special_characters_in_ids(self) -> None:
        """Registry handles IDs with special characters."""
        r = CapabilityRegistry()
        r.register("llm_provider", "my-plugin_v2.0")
        r.register("llm_provider", "another-plugin@latest")
        assert r.count_plugins("llm_provider") == 2
        assert r.has_plugin_capability("llm_provider", "my-plugin_v2.0")
        assert r.has_plugin_capability("llm_provider", "another-plugin@latest")

    def test_register_same_twice_idempotent(self) -> None:
        """Registering the same association twice does not duplicate."""
        r = CapabilityRegistry()
        r.register("llm_provider", "alpha")
        r.register("llm_provider", "alpha")
        assert r.get_by_capability("llm_provider") == ["alpha"]
        assert r.count_plugins("llm_provider") == 1

    def test_many_capabilities(self) -> None:
        """Registry handles many capability types."""
        r = CapabilityRegistry()
        for i in range(50):
            r.register(f"cap-{i:03d}", f"plugin-{i:03d}")
        assert len(r.capability_types()) == 50
        for i in range(50):
            assert r.has_capability(f"cap-{i:03d}")

    def test_interleaved_operations(self) -> None:
        """Register, unregister, and re-register across types."""
        r = CapabilityRegistry()
        r.register("llm_provider", "alpha")
        r.register("tts_provider", "alpha")
        r.register("llm_provider", "beta")
        r.unregister("alpha")
        assert r.has_plugin_capability("llm_provider", "alpha") is False
        assert r.has_plugin_capability("tts_provider", "alpha") is False
        assert r.get_by_capability("llm_provider") == ["beta"]
        r.register("tts_provider", "gamma")
        assert r.get_by_capability("tts_provider") == ["gamma"]


# ============================================================================
# Architecture boundary tests
# ============================================================================


class TestCapabilityRegistryArchitectureBoundaries:
    """Architecture boundary tests for CapabilityRegistry."""

    def test_no_domain_specific_imports(self) -> None:
        """capability_registry.py must not import domain-specific modules."""
        source = CAPABILITY_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in FORBIDDEN_IMPORTS, f"forbidden import: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in FORBIDDEN_IMPORTS, f"forbidden import: {node.module}"

    def test_no_domain_specific_imports_reason(self) -> None:
        """Capability registry is a pure string-to-string data structure."""
        source = CAPABILITY_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        modules: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)
        assert "docshort.plugins.registry" not in modules
        assert "docshort.plugins.models" not in modules
        assert "docshort.plugins.exceptions" not in modules
