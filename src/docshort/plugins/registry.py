"""Plugin Registry -- instance-scoped plugin storage.

The ``PluginRegistry`` stores plugin metadata and state.  It provides
registration, lookup, and statistics.  It does NOT load plugins,
instantiate plugins, or import plugin modules.

Responsibilities:

    - Registration and unregistration
    - Lookup by plugin ID
    - Deterministic ordering (sorted by ID, then version)
    - Duplicate prevention
    - Statistics aggregation

Architecture:

    Each ``PluginManager`` instance has its own ``PluginRegistry``.
    No singletons.  No global registry.  No shared state.

    Plugin Manager OWNS:
    - plugin metadata
    - registration
    - lookup
    - registry
    - statistics

    Plugin Manager NEVER:
    - loads plugins
    - instantiates plugins
    - imports plugin modules
"""

from __future__ import annotations

from docshort.plugins.exceptions import (
    PluginRegistrationError,
    PluginStateError,
)
from docshort.plugins.models import (
    PluginMetadata,
    PluginRegistration,
    PluginState,
    PluginStatistics,
    PluginStatus,
)


class PluginRegistry:
    """Instance-scoped plugin storage.

    Each ``PluginManager`` instance creates its own ``PluginRegistry``.
    No class-level state.  No singletons.  No shared state.

    The registry stores ``PluginState`` objects keyed by plugin ID.
    All lookups return deterministic results sorted by plugin ID.

    Example::

        registry = PluginRegistry()
        registry.register(metadata)
        state = registry.get("my-plugin")
        registry.unregister("my-plugin")

    """

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._plugins: dict[str, PluginState] = {}
        self._loading_order: list[str] = []

    def register(self, metadata: PluginMetadata) -> PluginState:
        """Register a new plugin by its metadata.

        Creates a ``PluginState`` with status ``DISCOVERED`` and
        stores it in the registry.  Duplicate plugin IDs are rejected.

        Args:
            metadata: The plugin metadata to register.

        Returns:
            The newly created ``PluginState``.

        Raises:
            PluginRegistrationError: If a plugin with the same ID
                is already registered.

        """
        if metadata.id in self._plugins:
            raise PluginRegistrationError(
                f"Plugin '{metadata.id}' is already registered.",
                plugin_id=metadata.id,
            )

        state = PluginState(metadata=metadata, status=PluginStatus.DISCOVERED)
        self._plugins[metadata.id] = state
        self._loading_order.append(metadata.id)
        return state

    def unregister(self, plugin_id: str) -> None:
        """Unregister a plugin by ID.

        Removes the plugin from the registry and the loading order.
        If the plugin is not registered, this is a no-op.

        Args:
            plugin_id: The unique plugin identifier.

        """
        if plugin_id in self._plugins:
            del self._plugins[plugin_id]
            if plugin_id in self._loading_order:
                self._loading_order.remove(plugin_id)

    def get(self, plugin_id: str) -> PluginState:
        """Get the state of a plugin by ID.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The ``PluginState`` for the plugin.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        if plugin_id not in self._plugins:
            raise PluginStateError(
                f"Plugin '{plugin_id}' is not registered.",
                plugin_id=plugin_id,
            )
        return self._plugins[plugin_id]

    def contains(self, plugin_id: str) -> bool:
        """Check if a plugin is registered.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            ``True`` if the plugin is registered.

        """
        return plugin_id in self._plugins

    def all_plugins(self) -> list[PluginState]:
        """List all registered plugins.

        Returns are sorted deterministically by plugin ID.

        Returns:
            List of ``PluginState`` for all plugins.

        """
        return [self._plugins[pid] for pid in self.sorted_ids()]

    def count(self) -> int:
        """Return the number of registered plugins.

        Returns:
            The count of registered plugins.

        """
        return len(self._plugins)

    def clear(self) -> None:
        """Remove all registered plugins.

        Resets the registry to an empty state.

        """
        self._plugins.clear()
        self._loading_order.clear()

    def sorted_ids(self) -> list[str]:
        """Return all plugin IDs in deterministic order.

        Deterministic ordering: sorted alphabetically by plugin ID.

        Returns:
            Sorted list of plugin IDs.

        """
        return sorted(self._plugins.keys())

    def statistics(self) -> PluginStatistics:
        """Compute aggregate statistics for the registry.

        Returns:
            A ``PluginStatistics`` snapshot.

        """
        by_status: dict[str, int] = {}
        enabled_count = 0
        disabled_count = 0
        error_count = 0
        total_capabilities = 0

        for state in self._plugins.values():
            status_key = state.status.value
            by_status[status_key] = by_status.get(status_key, 0) + 1

            if state.enabled:
                enabled_count += 1
            else:
                disabled_count += 1

            if state.status == PluginStatus.ERROR:
                error_count += 1

            total_capabilities += len(state.metadata.capabilities)

        return PluginStatistics(
            total_plugins=len(self._plugins),
            by_status=by_status,
            enabled_count=enabled_count,
            disabled_count=disabled_count,
            error_count=error_count,
            total_capabilities=total_capabilities,
        )

    def registrations(self) -> list[PluginRegistration]:
        """Return frozen registration records for all plugins.

        Returns are sorted deterministically by plugin ID.

        Returns:
            List of ``PluginRegistration`` snapshots.

        """
        return [state.to_registration() for state in self.all_plugins()]

    def update_state(self, plugin_id: str, state: PluginState) -> None:
        """Replace the state for a registered plugin.

        Used by the loader to update a plugin's state after loading,
        enabling, or disabling.

        Args:
            plugin_id: The unique plugin identifier.
            state: The new ``PluginState`` to store.

        Raises:
            PluginStateError: If plugin_id is not registered.

        """
        if plugin_id not in self._plugins:
            raise PluginStateError(
                f"Plugin '{plugin_id}' is not registered.",
                plugin_id=plugin_id,
            )
        self._plugins[plugin_id] = state

    def ids_by_status(self, status: PluginStatus) -> list[str]:
        """Return plugin IDs filtered by status.

        Results are sorted deterministically by plugin ID.

        Args:
            status: The status to filter by.

        Returns:
            Sorted list of plugin IDs with the given status.

        """
        return sorted(pid for pid, state in self._plugins.items() if state.status == status)
