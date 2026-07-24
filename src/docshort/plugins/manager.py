"""Plugin Manager -- orchestration layer for plugin registration and lookup.

The ``PluginManager`` is the top-level entry point for the plugin
infrastructure.  It orchestrates the ``PluginRegistry``,
``PluginDiscovery``, ``PluginLoader``, ``PluginValidator``,
``CapabilityRegistry``, and ``PluginDependencyResolver``.

Responsibilities:

    - Plugin discovery from filesystem paths
    - Plugin loading via importlib
    - Plugin enable/disable lifecycle management
    - Plugin registration and unregistration
    - Plugin lookup by ID
    - Plugin listing with deterministic ordering
    - Capability-based plugin lookup
    - Dependency graph resolution
    - Version compatibility checking
    - Health reporting
    - Aggregate statistics
    - Registry clearing

    Plugin Manager OWNS:
    - plugin metadata
    - registration
    - lookup
    - registry
    - statistics
    - discovery
    - loading
    - enable/disable lifecycle
    - capability registry
    - dependency resolver

    Plugin Manager NEVER:
    - imports Renderer
    - imports Narration
    - imports Workflow
    - imports AI Director
    - imports Script Generator
    - imports Timeline Generator
    - imports Validator
    - imports Cache
    - executes plugins
    - validates capability protocols
    - performs dependency injection
    - imports plugin SDKs

Architecture:

    Each ``PluginManager`` instance is self-contained with its own
    ``PluginRegistry``, ``PluginDiscovery``, ``PluginLoader``,
    ``CapabilityRegistry``, and ``PluginDependencyResolver``.
    No singletons.  No global state.  Multiple ``PluginManager``
    instances can coexist independently.

Example::

    from docshort.plugins import PluginManager, PluginMetadata

    manager = PluginManager()
    metadata = PluginMetadata(
        id="my-plugin",
        name="My Plugin",
        version="1.0.0",
        entry_point="my_module:MyPlugin",
    )
    manager.register(metadata)
    state = manager.get("my-plugin")
    manager.unregister("my-plugin")
"""

from __future__ import annotations

import contextlib
import pathlib
from collections.abc import Sequence

from docshort.plugins.capability_registry import CapabilityRegistry
from docshort.plugins.dependency_resolver import PluginDependencyResolver
from docshort.plugins.discovery import PluginDiscovery
from docshort.plugins.loader import PluginLoader
from docshort.plugins.models import (
    CompatibilityReport,
    PluginHealthReport,
    PluginMetadata,
    PluginRegistration,
    PluginState,
    PluginStatistics,
    PluginStatus,
)
from docshort.plugins.registry import PluginRegistry
from docshort.plugins.validator import (
    validate_plugin_metadata,
    validate_plugin_registration,
)


class PluginManager:
    """Generic plugin management system.

    Orchestrates discovery, loading, registration, and lifecycle
    management.  Each instance is self-contained with its own
    registry, discovery, and loader.  No singletons.  No global state.

    Example::

        manager = PluginManager()
        metadata = PluginMetadata(
            id="my-plugin",
            name="My Plugin",
            version="1.0.0",
            entry_point="my_module:MyPlugin",
        )
        manager.register(metadata)
        assert manager.get("my-plugin").status == PluginStatus.DISCOVERED
        manager.unregister("my-plugin")

    """

    def __init__(self, api_version: str = "1.0.0") -> None:
        """Initialize the Plugin Manager.

        Creates empty instance-scoped registry, discovery, loader,
        capability registry, and dependency resolver.

        Args:
            api_version: The host application's API version for
                compatibility checking (semver format).

        Raises:
            PluginValidationError: If api_version is not valid semver.

        """
        self._api_version = api_version
        self._registry = PluginRegistry()
        self._discovery = PluginDiscovery()
        self._loader = PluginLoader()
        self._capability_registry = CapabilityRegistry()
        self._dependency_resolver = PluginDependencyResolver()

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------

    def discover_from(self, path: str | pathlib.Path) -> list[PluginMetadata]:
        """Discover plugins from a specific directory.

        Scans the directory for ``plugin.toml`` files and returns
        validated metadata.  Does NOT load plugin modules.

        Args:
            path: Directory to scan for plugin descriptors.

        Returns:
            List of discovered ``PluginMetadata``, sorted
            deterministically by ``(plugin_id, version)``.

        """
        dir_path = pathlib.Path(path) if isinstance(path, str) else path
        descriptors = self._discovery.discover(dir_path)
        metadata_list: list[PluginMetadata] = []
        for desc in descriptors:
            try:
                metadata = desc.to_metadata()
                validate_plugin_metadata(metadata)
                metadata_list.append(metadata)
            except Exception:
                # Skip invalid descriptors silently
                pass
        return metadata_list

    def discover_all(
        self,
        paths: Sequence[str | pathlib.Path],
    ) -> list[PluginMetadata]:
        """Discover plugins across multiple directories.

        Scans each directory in order.  Duplicate plugin IDs
        (discovered earlier) are skipped.

        Args:
            paths: Directories to scan for plugin descriptors.

        Returns:
            List of discovered ``PluginMetadata``, sorted
            deterministically by ``(plugin_id, version)``.

        """
        dir_paths = [pathlib.Path(p) if isinstance(p, str) else p for p in paths]
        descriptors = self._discovery.discover_all(dir_paths)
        metadata_list: list[PluginMetadata] = []
        for desc in descriptors:
            try:
                metadata = desc.to_metadata()
                validate_plugin_metadata(metadata)
                metadata_list.append(metadata)
            except Exception:
                # Skip invalid descriptors silently
                pass
        return metadata_list

    # ------------------------------------------------------------------
    # Registration (M1)
    # ------------------------------------------------------------------

    def register(self, metadata: PluginMetadata) -> PluginState:
        """Register a new plugin by its metadata.

        Validates the metadata structurally before registration.
        Creates a ``PluginState`` with status ``DISCOVERED``.

        Args:
            metadata: The plugin metadata to register.

        Returns:
            The newly created ``PluginState``.

        Raises:
            PluginValidationError: If metadata is structurally invalid.
            PluginRegistrationError: If a plugin with the same ID
                is already registered.

        """
        validate_plugin_metadata(metadata)
        return self._registry.register(metadata)

    def unregister(self, plugin_id: str) -> None:
        """Unregister a plugin by ID.

        Removes the plugin from the registry.  If the plugin is
        not registered, this is a no-op.

        Args:
            plugin_id: The unique plugin identifier.

        """
        self._registry.unregister(plugin_id)

    # ------------------------------------------------------------------
    # Loading (M2)
    # ------------------------------------------------------------------

    def load(self, plugin_id: str) -> PluginState:
        """Load a plugin by ID.

        Imports the plugin module and instantiates the plugin class.
        The plugin transitions from DISCOVERED to LOADED (or ERROR).

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The ``PluginState`` for the loaded plugin.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        state = self._registry.get(plugin_id)
        loaded_state = self._loader.load(state.metadata)
        # Update registry with the loaded state
        self._registry.update_state(plugin_id, loaded_state)
        return loaded_state

    def load_all(self) -> list[PluginState]:
        """Load all registered plugins in deterministic order.

        Returns:
            List of ``PluginState`` for all loaded plugins.

        """
        results: list[PluginState] = []
        for state in self._registry.all_plugins():
            if state.status == PluginStatus.DISCOVERED:
                loaded = self._loader.load(state.metadata)
                self._registry.update_state(state.metadata.id, loaded)
                results.append(loaded)
            else:
                results.append(state)
        return results

    def unload(self, plugin_id: str) -> None:
        """Unload a plugin by ID.

        Removes the plugin from the registry and releases resources.

        Args:
            plugin_id: The unique plugin identifier.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        state = self._registry.get(plugin_id)
        self._loader.unload(state)
        self._registry.unregister(plugin_id)

    # ------------------------------------------------------------------
    # Enable / Disable (M2)
    # ------------------------------------------------------------------

    def enable(self, plugin_id: str) -> PluginState:
        """Enable a loaded plugin.

        Transitions from LOADED or DISABLED to ENABLED.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The updated ``PluginState``.

        Raises:
            PluginStateError: If plugin_id is not registered or
                cannot be enabled from its current state.

        """
        state = self._registry.get(plugin_id)
        self._loader.enable(state)
        return state

    def disable(self, plugin_id: str) -> PluginState:
        """Disable a loaded plugin.

        Transitions from ENABLED or LOADED to DISABLED.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The updated ``PluginState``.

        Raises:
            PluginStateError: If plugin_id is not registered or
                cannot be disabled from its current state.

        """
        state = self._registry.get(plugin_id)
        self._loader.disable(state)
        return state

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get(self, plugin_id: str) -> PluginState:
        """Get the state of a plugin by ID.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The ``PluginState`` for the plugin.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        return self._registry.get(plugin_id)

    def list_plugins(self) -> list[PluginState]:
        """List all registered plugins.

        Returns are sorted deterministically by plugin ID.

        Returns:
            List of ``PluginState`` for all plugins (any status).

        """
        return self._registry.all_plugins()

    def list_enabled(self) -> list[PluginState]:
        """List all enabled plugins.

        Returns are sorted deterministically by plugin ID.

        Returns:
            List of ``PluginState`` with ENABLED status.

        """
        return self.list_by_status(PluginStatus.ENABLED)

    def statistics(self) -> PluginStatistics:
        """Compute aggregate statistics for the registry.

        Returns:
            A ``PluginStatistics`` snapshot.

        """
        return self._registry.statistics()

    def clear(self) -> None:
        """Remove all registered plugins.

        Resets the manager to an empty state.

        """
        self._registry.clear()

    def contains(self, plugin_id: str) -> bool:
        """Check if a plugin is registered.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            ``True`` if the plugin is registered.

        """
        return self._registry.contains(plugin_id)

    def count(self) -> int:
        """Return the number of registered plugins.

        Returns:
            The count of registered plugins.

        """
        return self._registry.count()

    def registrations(self) -> list[PluginRegistration]:
        """Return frozen registration records for all plugins.

        Returns are sorted deterministically by plugin ID.

        Returns:
            List of ``PluginRegistration`` snapshots.

        """
        return self._registry.registrations()

    def list_by_status(self, status: PluginStatus) -> list[PluginState]:
        """List plugins filtered by status.

        Results are sorted deterministically by plugin ID.

        Args:
            status: The status to filter by.

        Returns:
            List of ``PluginState`` with the given status.

        """
        ids = self._registry.ids_by_status(status)
        return [self._registry.get(pid) for pid in ids]

    def validate_registration(
        self,
        registration: PluginRegistration,
    ) -> None:
        """Validate a registration record structurally.

        Delegates to ``validate_plugin_registration``.

        Args:
            registration: The registration to validate.

        Raises:
            PluginValidationError: If any structural rule is violated.

        """
        validate_plugin_registration(registration)

    # ------------------------------------------------------------------
    # Health (M2)
    # ------------------------------------------------------------------

    def health(self, plugin_id: str) -> PluginHealthReport:
        """Get health information for a plugin.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            A ``PluginHealthReport``.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        state = self._registry.get(plugin_id)
        health_data = self._loader.health_check(state)
        return PluginHealthReport(
            plugin_id=state.metadata.id,
            status=state.status,
            healthy=health_data.get("healthy", False),
            load_time_ms=state.load_time_ms,
            error_message=state.error_message,
            capabilities=state.metadata.capabilities,
        )

    def health_all(self) -> dict[str, PluginHealthReport]:
        """Get health information for all plugins.

        Returns:
            Dict mapping ``plugin_id`` to ``PluginHealthReport``.

        """
        return {
            state.metadata.id: self.health(state.metadata.id)
            for state in self._registry.all_plugins()
        }

    # ------------------------------------------------------------------
    # Capability Lookup (M3)
    # ------------------------------------------------------------------

    def get_by_capability(self, capability_type: str) -> list[PluginState]:
        """Get all enabled plugins that provide a capability.

        Returns plugins from the capability registry that are also
        currently enabled in the plugin registry.  Results are
        sorted deterministically by plugin ID.

        Args:
            capability_type: The capability type string
                (e.g., ``"llm_provider"``).

        Returns:
            List of ``PluginState`` for matching enabled plugins,
            sorted deterministically.

        """
        plugin_ids = self._capability_registry.get_by_capability(capability_type)
        result: list[PluginState] = []
        for pid in plugin_ids:
            if self._registry.contains(pid):
                state = self._registry.get(pid)
                if state.status == PluginStatus.ENABLED:
                    result.append(state)
        return result

    def register_capabilities(self, plugin_id: str, capability_types: Sequence[str]) -> None:
        """Register capability types for a plugin.

        Args:
            plugin_id: The unique plugin identifier.
            capability_types: Capability type strings to register.

        """
        for cap_type in capability_types:
            self._capability_registry.register(cap_type, plugin_id)

    # ------------------------------------------------------------------
    # Dependency Resolution (M3)
    # ------------------------------------------------------------------

    def resolve_dependencies(self, plugin_ids: list[str] | None = None) -> list[str]:
        """Resolve dependency graph and return deterministic loading order.

        Args:
            plugin_ids: Specific plugins to resolve.  If ``None``,
                resolves all discovered plugins.

        Returns:
            Ordered list of plugin IDs in loading order (dependencies
            first).

        Raises:
            PluginDependencyError: If circular dependencies are detected.

        """
        all_metadata = [state.metadata for state in self._registry.all_plugins()]
        return self._dependency_resolver.get_load_order(all_metadata, plugin_ids)

    # ------------------------------------------------------------------
    # Version Compatibility (M3)
    # ------------------------------------------------------------------

    def check_compatibility(self, plugin_id: str) -> CompatibilityReport:
        """Check if a plugin is compatible with the host API version.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            A ``CompatibilityReport`` with the result.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        state = self._registry.get(plugin_id)
        return _check_compatibility(
            plugin_id=plugin_id,
            plugin_api_version=state.metadata.api_version,
            host_api_version=self._api_version,
        )

    # ------------------------------------------------------------------
    # Lifecycle (M3)
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Initialize the plugin manager.

        Resolves dependencies and loads all valid plugins.  Does NOT
        enable them.  Plugins with circular or missing dependencies,
        or incompatible API versions, are skipped.

        """
        all_metadata = [state.metadata for state in self._registry.all_plugins()]
        try:
            load_order = self._dependency_resolver.resolve(all_metadata)
        except Exception:
            # If resolution fails, load what we can in registry order
            load_order = [state.metadata.id for state in self._registry.all_plugins()]

        for pid in load_order:
            if not self._registry.contains(pid):
                continue
            state = self._registry.get(pid)
            if state.status != PluginStatus.DISCOVERED:
                continue
            # Check compatibility before loading
            report = self.check_compatibility(pid)
            if not report.compatible:
                continue
            # Check dependencies are satisfied
            meta = state.metadata
            deps_met = all(
                self._registry.contains(dep)
                and self._registry.get(dep).status in (PluginStatus.LOADED, PluginStatus.ENABLED)
                for dep in meta.dependencies
            )
            if not deps_met:
                continue
            with contextlib.suppress(Exception):
                self.load(pid)

    def shutdown(self) -> None:
        """Shutdown the plugin manager.

        Disables and unloads all plugins in reverse loading order.

        """
        all_plugins = self._registry.all_plugins()
        for state in reversed(all_plugins):
            pid = state.metadata.id
            if state.status == PluginStatus.ENABLED:
                with contextlib.suppress(Exception):
                    self.disable(pid)
            if state.status in (PluginStatus.LOADED, PluginStatus.DISABLED):
                with contextlib.suppress(Exception):
                    self.unload(pid)


# ---------------------------------------------------------------------------
# Standalone helpers
# ---------------------------------------------------------------------------


def _check_compatibility(
    *,
    plugin_id: str,
    plugin_api_version: str,
    host_api_version: str,
) -> CompatibilityReport:
    """Check version compatibility using packaging library.

    Args:
        plugin_id: The plugin identifier.
        plugin_api_version: The plugin's required API version range.
        host_api_version: The host's API version.

    Returns:
        A ``CompatibilityReport``.

    """
    try:
        from packaging.specifiers import SpecifierSet

        spec = SpecifierSet(plugin_api_version)
        compatible = host_api_version in spec
    except Exception:
        # If we can't parse the version, treat as incompatible
        return CompatibilityReport(
            plugin_id=plugin_id,
            compatible=False,
            required=plugin_api_version,
            actual=host_api_version,
            reason=f"Cannot parse version range: {plugin_api_version}",
        )

    if compatible:
        return CompatibilityReport(
            plugin_id=plugin_id,
            compatible=True,
            required=plugin_api_version,
            actual=host_api_version,
        )

    return CompatibilityReport(
        plugin_id=plugin_id,
        compatible=False,
        required=plugin_api_version,
        actual=host_api_version,
        reason=(
            f"Host version {host_api_version} does not satisfy required range {plugin_api_version}"
        ),
    )
