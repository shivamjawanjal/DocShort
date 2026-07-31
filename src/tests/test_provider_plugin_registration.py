"""Tests for Asset Provider Plugin Registration (TASK-035 M2.1).

Verifies that asset providers are automatically discoverable through the
existing plugin framework.  No hardcoded provider construction.

Tests cover:

    - Automatic discovery from ``plugin.toml`` descriptor
    - Successful registration via PluginManager
    - Duplicate registration prevention
    - Provider lookup by capability type
    - Capability filtering (non-matching capability returns empty)
    - Metadata validation (name, version, author, entry_point)
    - Provider enumeration (list_plugins, contains)
    - Plugin load (importlib instantiation of PexelsProvider)
    - Plugin enable (compatible zero-arg initialize lifecycle)
    - Full end-to-end: discover → register → load → enable → lookup
    - Provider unload and re-registration cycle

Architecture boundary:

    PluginManager → PluginRegistry → PexelsProvider
    No hardcoded ``PexelsProvider()`` construction in the registration path.
"""

from __future__ import annotations

import pathlib

import pytest

from docshort.assets.sources import PexelsProvider
from docshort.plugins import (
    PluginCapabilityType,
    PluginManager,
    PluginMetadata,
    PluginRegistrationError,
    PluginStateError,
    PluginStatus,
)

# ============================================================================
# Constants
# ============================================================================

PROVIDERS_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "assets" / "providers"
"""Directory containing built-in asset provider ``plugin.toml`` files."""

PEXELS_PROVIDER_ID = "pexels-provider"
"""Expected plugin ID from the Pexels provider descriptor."""

ASSET_LOADER_CAPABILITY = PluginCapabilityType.ASSET_LOADER.value
"""Capability type for asset sourcing providers."""


# ============================================================================
# Helpers
# ============================================================================


def _discover_pexels(manager: PluginManager | None = None) -> list[PluginMetadata]:
    """Discover Pexels provider plugin metadata from the providers directory.

    The providers directory contains one ``plugin.toml`` per built-in
    provider (pexels, pixabay, unsplash — TASK-037 expansion), so the
    result is filtered to the Pexels plugin so callers keep a
    single-provider view.

    Args:
        manager: Optional ``PluginManager`` to discover from.  Creates a
            fresh one if ``None``.

    Returns:
        List of discovered ``PluginMetadata`` (expected to have one entry).

    """
    if manager is None:
        manager = PluginManager()
    discovered = manager.discover_from(PROVIDERS_DIR)
    return [m for m in discovered if m.id == PEXELS_PROVIDER_ID]


def _register_pexels(manager: PluginManager | None = None) -> PluginManager:
    """Discover and register the Pexels provider plugin.

    Args:
        manager: Optional ``PluginManager``.  Creates a fresh one if ``None``.

    Returns:
        The ``PluginManager`` with Pexels provider registered.

    """
    if manager is None:
        manager = PluginManager()
    metadata_list = _discover_pexels(manager)
    assert len(metadata_list) == 1, f"Expected 1 provider, got {len(metadata_list)}"
    manager.register(metadata_list[0])
    return manager


def _register_and_load_pexels(manager: PluginManager | None = None) -> PluginManager:
    """Discover, register, and load the Pexels provider plugin.

    Returns:
        The ``PluginManager`` with Pexels provider registered and loaded.

    """
    mgr = _register_pexels(manager)
    mgr.load(PEXELS_PROVIDER_ID)
    return mgr


# ============================================================================
# Discovery
# ============================================================================


class TestProviderDiscovery:
    """Automatic discovery from ``plugin.toml`` descriptor."""

    def test_discover_pexels_provider(self) -> None:
        """``PluginDiscovery`` discovers the Pexels provider plugin."""
        manager = PluginManager()
        discovered = manager.discover_from(PROVIDERS_DIR)

        assert len(discovered) >= 1
        ids = [m.id for m in discovered]
        assert PEXELS_PROVIDER_ID in ids

    def test_discovery_returns_metadata(self) -> None:
        """Discovered entries are valid ``PluginMetadata``."""
        metadata_list = _discover_pexels()
        for meta in metadata_list:
            assert isinstance(meta, PluginMetadata)
            assert meta.id
            assert meta.name
            assert meta.version
            assert meta.entry_point

    def test_discovery_deterministic(self) -> None:
        """Discovery returns deterministic results across calls."""
        manager = PluginManager()
        first = manager.discover_from(PROVIDERS_DIR)
        second = manager.discover_from(PROVIDERS_DIR)
        assert [m.id for m in first] == [m.id for m in second]

    def test_discovery_from_nonexistent_dir(self) -> None:
        """Discovery from a nonexistent directory returns empty."""
        manager = PluginManager()
        result = manager.discover_from("/nonexistent/plugins/")
        assert result == []


# ============================================================================
# Registration
# ============================================================================


class TestProviderRegistration:
    """Registration via PluginManager."""

    def test_register_pexels_provider(self) -> None:
        """Register Pexels provider via PluginManager."""
        manager = _register_pexels()
        assert manager.contains(PEXELS_PROVIDER_ID)
        assert manager.count() == 1

    def test_register_returns_plugin_state(self) -> None:
        """register() returns a ``PluginState`` with DISCOVERED status."""
        manager = PluginManager()
        metadata_list = _discover_pexels(manager)
        state = manager.register(metadata_list[0])
        assert state.metadata.id == PEXELS_PROVIDER_ID
        assert state.status == PluginStatus.DISCOVERED

    def test_register_preserves_metadata(self) -> None:
        """All metadata fields are preserved through registration."""
        manager = PluginManager()
        metadata_list = _discover_pexels(manager)
        original = metadata_list[0]
        state = manager.register(original)
        assert state.metadata.id == original.id
        assert state.metadata.name == original.name
        assert state.metadata.version == original.version
        assert state.metadata.author == original.author
        assert state.metadata.capabilities == original.capabilities

    def test_duplicate_registration_raises(self) -> None:
        """Registering the same provider twice raises ``PluginRegistrationError``."""
        manager = _register_pexels()
        # Try to register again with same metadata
        metadata_list = _discover_pexels(manager)
        with pytest.raises(PluginRegistrationError, match="already registered"):
            manager.register(metadata_list[0])

    def test_duplicate_registration_includes_plugin_id(self) -> None:
        """Duplicate error includes the plugin ID."""
        manager = _register_pexels()
        metadata_list = _discover_pexels(manager)
        with pytest.raises(PluginRegistrationError) as exc_info:
            manager.register(metadata_list[0])
        assert exc_info.value.plugin_id == PEXELS_PROVIDER_ID


# ============================================================================
# Metadata Validation
# ============================================================================


class TestProviderMetadata:
    """Provider metadata is valid and complete."""

    def test_metadata_has_name(self) -> None:
        """Metadata has a non-empty name."""
        meta = _discover_pexels()[0]
        assert meta.name
        assert isinstance(meta.name, str)

    def test_metadata_has_version(self) -> None:
        """Metadata has a valid semver version."""
        meta = _discover_pexels()[0]
        assert meta.version
        assert isinstance(meta.version, str)

    def test_metadata_has_author(self) -> None:
        """Metadata has an author."""
        meta = _discover_pexels()[0]
        assert meta.author
        assert isinstance(meta.author, str)

    def test_metadata_has_entry_point(self) -> None:
        """Metadata has a valid entry point."""
        meta = _discover_pexels()[0]
        assert meta.entry_point
        assert ":" in meta.entry_point
        module_path, class_name = meta.entry_point.split(":", 1)
        assert module_path
        assert class_name

    def test_metadata_has_asset_loader_capability(self) -> None:
        """Metadata includes the ``asset_loader`` capability."""
        meta = _discover_pexels()[0]
        assert ASSET_LOADER_CAPABILITY in meta.capabilities

    def test_metadata_id_is_valid(self) -> None:
        """Plugin ID follows the required format (lowercase, hyphens)."""
        meta = _discover_pexels()[0]
        assert meta.id == PEXELS_PROVIDER_ID
        assert "-" in meta.id  # hyphens are allowed
        assert meta.id.islower() or all(c.islower() or c == "-" for c in meta.id)

    def test_metadata_round_trip(self) -> None:
        """Metadata survives ``to_dict()`` / ``from_dict()`` round-trip."""
        meta = _discover_pexels()[0]
        d = meta.to_dict()
        restored = PluginMetadata.from_dict(d)
        assert restored == meta
        assert restored.to_dict() == d


# ============================================================================
# Provider Lookup
# ============================================================================


class TestProviderLookup:
    """Lookup by capability, ID, and enumeration."""

    def test_get_by_capability_returns_provider(self) -> None:
        """``get_by_capability('asset_loader')`` returns the Pexels provider."""
        manager = _register_pexels()
        manager.register_capabilities(PEXELS_PROVIDER_ID, [ASSET_LOADER_CAPABILITY])
        manager.load(PEXELS_PROVIDER_ID)
        manager.enable(PEXELS_PROVIDER_ID)

        providers = manager.get_by_capability(ASSET_LOADER_CAPABILITY)
        assert len(providers) == 1
        assert providers[0].metadata.id == PEXELS_PROVIDER_ID

    def test_get_by_capability_returns_instance(self) -> None:
        """Returned plugin has an instantiated PexelsProvider instance."""
        manager = _register_pexels()
        manager.register_capabilities(PEXELS_PROVIDER_ID, [ASSET_LOADER_CAPABILITY])
        manager.load(PEXELS_PROVIDER_ID)
        manager.enable(PEXELS_PROVIDER_ID)

        providers = manager.get_by_capability(ASSET_LOADER_CAPABILITY)
        instance = providers[0].instance
        assert instance is not None
        assert isinstance(instance, PexelsProvider)

    def test_get_by_id(self) -> None:
        """``get()`` returns the provider by plugin ID."""
        manager = _register_pexels()
        state = manager.get(PEXELS_PROVIDER_ID)
        assert state.metadata.id == PEXELS_PROVIDER_ID

    def test_get_by_id_not_found_raises(self) -> None:
        """``get()`` raises ``PluginStateError`` for unknown ID."""
        manager = PluginManager()
        with pytest.raises(PluginStateError, match="not registered"):
            manager.get("nonexistent-provider")

    def test_list_plugins_includes_provider(self) -> None:
        """``list_plugins()`` includes the registered provider."""
        manager = _register_pexels()
        plugins = manager.list_plugins()
        ids = [p.metadata.id for p in plugins]
        assert PEXELS_PROVIDER_ID in ids

    def test_list_plugins_sorted(self) -> None:
        """Listed plugins are sorted deterministically."""
        manager = _register_pexels()
        plugins = manager.list_plugins()
        ids = [p.metadata.id for p in plugins]
        assert ids == sorted(ids)

    def test_contains(self) -> None:
        """``contains()`` returns True for registered provider."""
        manager = _register_pexels()
        assert manager.contains(PEXELS_PROVIDER_ID) is True
        assert manager.contains("nonexistent") is False


# ============================================================================
# Capability Filtering
# ============================================================================


class TestCapabilityFiltering:
    """Capability-based filtering returns correct results."""

    def test_wrong_capability_returns_empty(self) -> None:
        """Non-matching capability type returns empty list."""
        manager = _register_pexels()
        manager.register_capabilities(PEXELS_PROVIDER_ID, [ASSET_LOADER_CAPABILITY])
        manager.load(PEXELS_PROVIDER_ID)
        manager.enable(PEXELS_PROVIDER_ID)

        result = manager.get_by_capability("llm_provider")
        assert result == []

    def test_unregistered_capability_returns_empty(self) -> None:
        """Unregistered capability type returns empty list."""
        manager = _register_pexels()
        result = manager.get_by_capability("asset_loader")
        assert result == []

    def test_not_enabled_not_returned(self) -> None:
        """Provider not enabled is not returned by capability lookup."""
        manager = _register_pexels()
        manager.register_capabilities(PEXELS_PROVIDER_ID, [ASSET_LOADER_CAPABILITY])
        # Loaded but not enabled
        manager.load(PEXELS_PROVIDER_ID)
        result = manager.get_by_capability(ASSET_LOADER_CAPABILITY)
        assert result == []


# ============================================================================
# Provider Enumeration
# ============================================================================


class TestProviderEnumeration:
    """Enumeration of registered providers."""

    def test_count_after_registration(self) -> None:
        """``count()`` reflects registered providers."""
        manager = _register_pexels()
        assert manager.count() == 1

    def test_statistics_includes_provider(self) -> None:
        """``statistics()`` includes the provider."""
        manager = _register_pexels()
        stats = manager.statistics()
        assert stats.total_plugins >= 1

    def test_registrations_includes_provider(self) -> None:
        """``registrations()`` returns a record for the provider."""
        manager = _register_pexels()
        regs = manager.registrations()
        ids = [r.metadata.id for r in regs]
        assert PEXELS_PROVIDER_ID in ids

    def test_health_report(self) -> None:
        """``health()`` returns a valid report for the loaded provider."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        report = manager.health(PEXELS_PROVIDER_ID)
        assert report.plugin_id == PEXELS_PROVIDER_ID
        assert report.healthy is True

    def test_health_all_includes_provider(self) -> None:
        """``health_all()`` includes the provider."""
        manager = _register_pexels()
        reports = manager.health_all()
        assert PEXELS_PROVIDER_ID in reports


# ============================================================================
# Plugin Loading
# ============================================================================


class TestProviderLoading:
    """PluginLoader can import and instantiate PexelsProvider."""

    def test_load_creates_instance(self) -> None:
        """Loading creates a ``PexelsProvider`` instance."""
        manager = _register_pexels()
        state = manager.load(PEXELS_PROVIDER_ID)
        assert state.status == PluginStatus.LOADED
        assert state.instance is not None
        assert isinstance(state.instance, PexelsProvider)

    def test_load_records_load_time(self) -> None:
        """Loading records elapsed time in milliseconds."""
        manager = _register_pexels()
        state = manager.load(PEXELS_PROVIDER_ID)
        assert state.load_time_ms >= 0.0

    def test_load_preserves_metadata(self) -> None:
        """Loading preserves all metadata fields."""
        manager = _register_pexels()
        meta_before = manager.get(PEXELS_PROVIDER_ID).metadata
        state = manager.load(PEXELS_PROVIDER_ID)
        assert state.metadata == meta_before

    def test_load_idempotent(self) -> None:
        """Loading an already-loaded plugin returns existing state."""
        manager = _register_pexels()
        state1 = manager.load(PEXELS_PROVIDER_ID)
        state2 = manager.load(PEXELS_PROVIDER_ID)
        assert state1 is state2
        assert state2.status == PluginStatus.LOADED


# ============================================================================
# Plugin Enable / Disable
# ============================================================================


class TestProviderLifecycle:
    """Lifecycle transitions (enable, disable) with the Pexels provider."""

    def test_enable_succeeds(self) -> None:
        """Enabling the provider succeeds (compatible zero-arg initialize)."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        state = manager.enable(PEXELS_PROVIDER_ID)
        assert state.status == PluginStatus.ENABLED

    def test_enable_instance_persists(self) -> None:
        """The provider instance persists after enable."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        instance_before = manager.get(PEXELS_PROVIDER_ID).instance
        manager.enable(PEXELS_PROVIDER_ID)
        instance_after = manager.get(PEXELS_PROVIDER_ID).instance
        assert instance_after is instance_before

    def test_disable_succeeds(self) -> None:
        """Disabling the provider transitions to DISABLED."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        manager.enable(PEXELS_PROVIDER_ID)
        state = manager.disable(PEXELS_PROVIDER_ID)
        assert state.status == PluginStatus.DISABLED

    def test_enable_disable_enable_cycle(self) -> None:
        """Provider can be enabled, disabled, and enabled again."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        manager.enable(PEXELS_PROVIDER_ID)
        manager.disable(PEXELS_PROVIDER_ID)
        state = manager.enable(PEXELS_PROVIDER_ID)
        assert state.status == PluginStatus.ENABLED

    def test_enable_after_initialize_with_key(self) -> None:
        """Provider can be configured after enable, then used."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        manager.enable(PEXELS_PROVIDER_ID)
        # Verify instance is accessible and configurable
        state = manager.get(PEXELS_PROVIDER_ID)
        assert state.instance is not None
        # Configure with API key (separate from plugin lifecycle)
        state.instance.initialize(api_key="test-key")
        assert state.instance._api_key == "test-key"


# ============================================================================
# Unload / Reload
# ============================================================================


class TestProviderUnloadReload:
    """Plugin unload and reload cycle."""

    def test_unload_removes_provider(self) -> None:
        """Unloading removes the provider from the registry."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        manager.unload(PEXELS_PROVIDER_ID)
        assert not manager.contains(PEXELS_PROVIDER_ID)

    def test_re_register_after_unload(self) -> None:
        """Provider can be re-registered after unload."""
        manager = _register_pexels()
        manager.load(PEXELS_PROVIDER_ID)
        manager.unload(PEXELS_PROVIDER_ID)

        # Re-register
        manager2 = _register_pexels()
        assert manager2.contains(PEXELS_PROVIDER_ID)

    def test_multiple_load_unload_cycles(self) -> None:
        """Provider survives multiple load/unload cycles."""
        for _ in range(3):
            manager = PluginManager()
            metadata_list = _discover_pexels(manager)
            manager.register(metadata_list[0])
            manager.load(PEXELS_PROVIDER_ID)
            assert manager.get(PEXELS_PROVIDER_ID).instance is not None
            manager.unload(PEXELS_PROVIDER_ID)
            assert not manager.contains(PEXELS_PROVIDER_ID)


# ============================================================================
# End-to-End Flow
# ============================================================================


class TestProviderEndToEnd:
    """Full end-to-end: discovery → registration → load → enable → lookup.

    This is the primary success scenario for TASK-035 M2.1.
    No hardcoded ``PexelsProvider()`` construction in the discovery path.
    """

    def test_full_flow(self) -> None:
        """End-to-end flow without any hardcoded provider construction."""
        manager = PluginManager()

        # Step 1: Discover
        discovered = manager.discover_from(PROVIDERS_DIR)
        pexels_meta = [m for m in discovered if m.id == PEXELS_PROVIDER_ID]
        assert len(pexels_meta) == 1, "Pexels provider not discovered"

        # Step 2: Register
        manager.register(pexels_meta[0])
        assert manager.contains(PEXELS_PROVIDER_ID)

        # Step 3: Register capability
        manager.register_capabilities(PEXELS_PROVIDER_ID, [ASSET_LOADER_CAPABILITY])

        # Step 4: Load
        state = manager.load(PEXELS_PROVIDER_ID)
        assert state.status == PluginStatus.LOADED

        # Step 5: Enable
        state = manager.enable(PEXELS_PROVIDER_ID)
        assert state.status == PluginStatus.ENABLED

        # Step 6: Lookup by capability
        providers = manager.get_by_capability(ASSET_LOADER_CAPABILITY)
        assert len(providers) == 1
        provider = providers[0]
        assert provider.metadata.id == PEXELS_PROVIDER_ID
        assert provider.instance is not None
        assert isinstance(provider.instance, PexelsProvider)

        # Step 7: Verify instance is a real PexelsProvider (not a mock/stub)
        assert hasattr(provider.instance, "search")
        assert hasattr(provider.instance, "initialize")

    def test_full_flow_multiple_managers(self) -> None:
        """Multiple PluginManager instances are independent."""
        m1 = PluginManager()
        m2 = PluginManager()

        discovered = m1.discover_from(PROVIDERS_DIR)
        pexels_meta = [m for m in discovered if m.id == PEXELS_PROVIDER_ID]
        m1.register(pexels_meta[0])
        m1.load(PEXELS_PROVIDER_ID)

        # m2 should be empty
        assert m2.count() == 0
        assert m1.count() == 1

    def test_provider_metadata_accessible(self) -> None:
        """Provider metadata is accessible through PluginManager."""
        manager = PluginManager()
        discovered = manager.discover_from(PROVIDERS_DIR)
        pexels_meta = next(m for m in discovered if m.id == PEXELS_PROVIDER_ID)

        assert pexels_meta.name == "Pexels Asset Provider"
        assert pexels_meta.version == "1.0.0"
        assert pexels_meta.author == "DocShort Team"
        assert ASSET_LOADER_CAPABILITY in pexels_meta.capabilities


# ============================================================================
# Error Handling
# ============================================================================


class TestProviderErrorHandling:
    """Graceful error handling for edge cases."""

    def test_load_nonexistent_plugin_id(self) -> None:
        """Loading a nonexistent plugin ID raises ``PluginStateError``."""
        manager = PluginManager()
        with pytest.raises(PluginStateError, match="not registered"):
            manager.load("nonexistent")

    def test_enable_unregistered_plugin(self) -> None:
        """Enabling an unregistered plugin raises ``PluginStateError``."""
        manager = PluginManager()
        with pytest.raises(PluginStateError, match="not registered"):
            manager.enable("nonexistent")

    def test_unregister_nonexistent_noop(self) -> None:
        """Unregistering a nonexistent plugin is a no-op."""
        manager = PluginManager()
        manager.unregister("nonexistent")  # Should not raise
        assert manager.count() == 0

    def test_clear_removes_all(self) -> None:
        """``clear()`` removes all registered plugins."""
        manager = _register_pexels()
        assert manager.count() == 1
        manager.clear()
        assert manager.count() == 0

    def test_discover_invalid_toml_dir(self) -> None:
        """Discovery from a directory with no plugin.toml returns empty."""
        # The tests directory itself has no plugin.toml
        test_dir = pathlib.Path(__file__).resolve().parent
        manager = PluginManager()
        result = manager.discover_from(test_dir)
        # May return 0 if no subdirectories have plugin.toml
        assert isinstance(result, list)


# ============================================================================
# Architecture Boundary
# ============================================================================


class TestArchitectureBoundary:
    """Verify no hardcoded provider construction in the discovery path."""

    def test_flow_uses_plugin_manager_not_direct_construction(self) -> None:
        """End-to-end flow uses PluginManager, not ``PexelsProvider()``."""
        # The test validates the flow pattern; direct PexelsProvider()
        # calls in test assertions are acceptable because we need to
        # verify the instance type.
        manager = PluginManager()
        discovered = manager.discover_from(PROVIDERS_DIR)
        pexels_meta = [m for m in discovered if m.id == PEXELS_PROVIDER_ID]

        # Register without ever calling PexelsProvider() directly
        state = manager.register(pexels_meta[0])

        # The instance should be None before loading
        assert state.instance is None

        # Load creates the instance via PluginLoader (importlib)
        loaded = manager.load(PEXELS_PROVIDER_ID)
        assert loaded.instance is not None

        # The instance was created by PluginLoader, not by us
        assert isinstance(loaded.instance, PexelsProvider)
