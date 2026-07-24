"""Capability Registry -- capability-based plugin lookup.

``CapabilityRegistry`` maps capability type strings to the plugin
IDs that provide them.  It supports deterministic lookup, update,
and removal of capabilities.

Responsibilities:

    - Register capability type → plugin ID associations
    - Look up plugins by capability type (returns only enabled plugins)
    - Remove capability associations when plugins are unregistered
    - Produce deterministic, sorted results

Architecture:

    Capability Registry is a pure data structure.  It knows nothing
    about plugin classes, protocols, or domain-specific capabilities.
    It maps strings to strings.

    Capability Registry NEVER:

    - imports domain-specific modules
    - validates capability protocols
    - executes plugin code

Example::

    from docshort.plugins.capability_registry import CapabilityRegistry

    registry = CapabilityRegistry()
    registry.register("llm_provider", "my-llm-plugin")
    providers = registry.get_by_capability("llm_provider")
    assert "my-llm-plugin" in providers
"""

from __future__ import annotations


class CapabilityRegistry:
    """Capability-based plugin lookup.

    Each ``CapabilityRegistry`` instance is independent and
    stateless.  No singletons.  No global state.

    The registry stores ``capability_type → set[plugin_id]`` mappings.
    Lookups return sorted, deterministic lists of plugin IDs.

    Thread safety: Not thread-safe.  Designed for single-threaded
    pipeline use.
    """

    def __init__(self) -> None:
        """Initialize an empty capability registry."""
        self._capabilities: dict[str, set[str]] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, capability_type: str, plugin_id: str) -> None:
        """Register a plugin as providing a capability.

        Args:
            capability_type: The capability type string
                (e.g., ``"llm_provider"``).
            plugin_id: The unique plugin identifier.

        """
        if capability_type not in self._capabilities:
            self._capabilities[capability_type] = set()
        self._capabilities[capability_type].add(plugin_id)

    def unregister(self, plugin_id: str) -> None:
        """Remove a plugin from all capability associations.

        Args:
            plugin_id: The unique plugin identifier to remove.

        """
        for plugin_ids in self._capabilities.values():
            plugin_ids.discard(plugin_id)

    def unregister_capability(self, capability_type: str, plugin_id: str) -> None:
        """Remove a specific capability association.

        Args:
            capability_type: The capability type string.
            plugin_id: The unique plugin identifier to remove.

        """
        if capability_type in self._capabilities:
            self._capabilities[capability_type].discard(plugin_id)

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get_by_capability(self, capability_type: str) -> list[str]:
        """Get all plugin IDs providing a capability.

        Results are sorted deterministically by plugin ID.

        Args:
            capability_type: The capability type string.

        Returns:
            Sorted list of plugin IDs providing this capability.

        """
        if capability_type not in self._capabilities:
            return []
        return sorted(self._capabilities[capability_type])

    def get_all_capabilities(self) -> dict[str, list[str]]:
        """Get all capability associations.

        Returns:
            Dict mapping capability type to sorted list of plugin IDs.

        """
        return {
            cap_type: sorted(plugin_ids)
            for cap_type, plugin_ids in sorted(self._capabilities.items())
            if plugin_ids
        }

    def has_capability(self, capability_type: str) -> bool:
        """Check if any plugin provides a capability.

        Args:
            capability_type: The capability type string.

        Returns:
            ``True`` if at least one plugin provides this capability.

        """
        return capability_type in self._capabilities and bool(self._capabilities[capability_type])

    def has_plugin_capability(self, capability_type: str, plugin_id: str) -> bool:
        """Check if a specific plugin provides a capability.

        Args:
            capability_type: The capability type string.
            plugin_id: The unique plugin identifier.

        Returns:
            ``True`` if the plugin provides this capability.

        """
        return (
            capability_type in self._capabilities
            and plugin_id in self._capabilities[capability_type]
        )

    # ------------------------------------------------------------------
    # Management
    # ------------------------------------------------------------------

    def clear(self) -> None:
        """Remove all capability associations."""
        self._capabilities.clear()

    def count_plugins(self, capability_type: str) -> int:
        """Count plugins providing a capability.

        Args:
            capability_type: The capability type string.

        Returns:
            Number of plugins providing this capability.

        """
        if capability_type not in self._capabilities:
            return 0
        return len(self._capabilities[capability_type])

    def capability_types(self) -> list[str]:
        """List all registered capability types.

        Returns:
            Sorted list of capability type strings.

        """
        return sorted(self._capabilities.keys())

    def plugin_capabilities(self, plugin_id: str) -> list[str]:
        """List all capabilities provided by a plugin.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            Sorted list of capability type strings.

        """
        result = [
            cap_type
            for cap_type, plugin_ids in self._capabilities.items()
            if plugin_id in plugin_ids
        ]
        return sorted(result)
