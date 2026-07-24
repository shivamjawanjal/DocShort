"""Dependency Resolver -- topological sort of plugin dependencies.

``PluginDependencyResolver`` builds a dependency graph from plugin
metadata and performs topological sorting with deterministic tie-breaking.
It detects circular dependencies and missing dependencies.

Responsibilities:

    - Build dependency graph from ``PluginMetadata.dependencies``
    - Topological sort (Kahn's algorithm) with deterministic ordering
    - Detect circular dependencies (raise ``PluginDependencyError``)
    - Detect missing dependencies (raise ``PluginDependencyError``)
    - Return ordered list of plugin IDs (dependencies first)

Architecture:

    Dependency Resolver is a pure algorithm module.  It knows nothing
    about plugin classes, protocols, or domain-specific capabilities.
    It operates on plugin ID strings and their declared dependencies.

    Dependency Resolver NEVER:

    - imports domain-specific modules
    - loads plugin modules
    - executes plugin code
    - imports importlib

Example::

    from docshort.plugins.dependency_resolver import PluginDependencyResolver

    resolver = PluginDependencyResolver()
    order = resolver.resolve(metadata_list)
    # ["base-plugin", "helper-plugin", "main-plugin"]
"""

from __future__ import annotations

import collections

from docshort.plugins.exceptions import PluginDependencyError
from docshort.plugins.models import PluginMetadata


class PluginDependencyResolver:
    """Topological sort of plugin dependencies.

    Each ``PluginDependencyResolver`` instance is independent and
    stateless.  No singletons.  No global state.

    The resolver builds an adjacency list from plugin metadata and
    uses Kahn's algorithm for topological sorting.  When multiple
    orderings are valid, plugins are sorted alphabetically by ID
    for determinism.
    """

    def resolve(
        self,
        metadata_list: list[PluginMetadata],
    ) -> list[str]:
        """Resolve dependency graph and return deterministic loading order.

        Builds a dependency graph from the provided metadata, performs
        topological sort, and returns plugin IDs in loading order
        (dependencies first).

        Args:
            metadata_list: List of plugin metadata to resolve.

        Returns:
            Ordered list of plugin IDs in loading order (dependencies
            first, dependents last).

        Raises:
            PluginDependencyError: If circular or missing dependencies
                are detected.

        """
        if not metadata_list:
            return []

        # Build lookup: plugin_id → metadata
        by_id: dict[str, PluginMetadata] = {}
        for meta in metadata_list:
            by_id[meta.id] = meta

        # Build adjacency list: plugin → set of plugins it depends on
        in_degree: dict[str, int] = {meta.id: 0 for meta in metadata_list}
        dependents: dict[str, list[str]] = {meta.id: [] for meta in metadata_list}

        # Track all declared dependencies (for missing check)
        all_declared_deps: set[str] = set()
        for meta in metadata_list:
            for dep_id in meta.dependencies:
                all_declared_deps.add(dep_id)
                if dep_id in by_id:
                    # dep_id is a dependency of meta.id
                    # So meta.id depends on dep_id
                    dependents[dep_id].append(meta.id)
                    in_degree[meta.id] += 1

        # Check for missing dependencies
        missing = all_declared_deps - set(by_id.keys())
        if missing:
            missing_sorted = sorted(missing)
            # Find which plugins declared the missing dependencies
            for meta in metadata_list:
                declared_missing = [d for d in meta.dependencies if d in missing]
                if declared_missing:
                    raise PluginDependencyError(
                        f"Plugin '{meta.id}' depends on missing "
                        f"plugin(s): {', '.join(sorted(declared_missing))}",
                        plugin_id=meta.id,
                        dependency=missing_sorted[0],
                    )

        # Kahn's algorithm with deterministic tie-breaking (alphabetical)
        queue: collections.deque[str] = collections.deque(
            sorted(pid for pid, deg in in_degree.items() if deg == 0)
        )
        result: list[str] = []

        while queue:
            current = queue.popleft()
            result.append(current)

            # Sort dependents for determinism
            for dependent in sorted(dependents[current]):
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    # Insert in sorted position for determinism
                    _insert_sorted(queue, dependent)

        # Check for circular dependencies
        if len(result) != len(metadata_list):
            remaining = sorted(set(by_id.keys()) - set(result))
            raise PluginDependencyError(
                f"Circular dependency detected among plugins: {', '.join(remaining)}",
                plugin_id=remaining[0] if remaining else None,
            )

        return result

    def detect_cycles(
        self,
        metadata_list: list[PluginMetadata],
    ) -> list[list[str]]:
        """Detect circular dependencies without raising.

        Args:
            metadata_list: List of plugin metadata to analyze.

        Returns:
            List of cycles found.  Each cycle is a list of plugin IDs.
            Empty list if no cycles.

        """
        if not metadata_list:
            return []

        by_id: dict[str, PluginMetadata] = {meta.id: meta for meta in metadata_list}

        # Build adjacency: plugin → list of dependencies
        adj: dict[str, list[str]] = {}
        for meta in metadata_list:
            adj[meta.id] = [dep for dep in meta.dependencies if dep in by_id]

        # DFS-based cycle detection
        color: dict[str, int] = {pid: 0 for pid in by_id}
        parent: dict[str, str | None] = {pid: None for pid in by_id}
        cycles: list[list[str]] = []

        def _dfs(node: str) -> None:
            color[node] = 1  # GRAY
            for neighbor in adj.get(node, []):
                if color[neighbor] == 1:  # GRAY
                    # Reconstruct cycle
                    cycle = [neighbor, node]
                    prev: str | None = node
                    while prev is not None and prev != neighbor:
                        prev = parent[prev]
                        if prev is not None:
                            cycle.append(prev)
                    cycles.append(list(reversed(cycle)))
                elif color[neighbor] == 0:  # WHITE
                    parent[neighbor] = node
                    _dfs(neighbor)
            color[node] = 2  # BLACK

        for pid in sorted(by_id.keys()):
            if color[pid] == 0:  # WHITE
                _dfs(pid)

        return cycles

    def get_load_order(
        self,
        metadata_list: list[PluginMetadata],
        target_ids: list[str] | None = None,
    ) -> list[str]:
        """Get load order for specific plugins and their dependencies.

        Resolves only the specified plugins and their transitive
        dependencies.  If target_ids is None, resolves all.

        Args:
            metadata_list: All available plugin metadata.
            target_ids: Specific plugins to resolve.  If ``None``,
                resolves all.

        Returns:
            Ordered list of plugin IDs in loading order.

        Raises:
            PluginDependencyError: If circular or missing dependencies
                are detected.

        """
        if target_ids is None:
            return self.resolve(metadata_list)

        by_id = {meta.id: meta for meta in metadata_list}
        needed: set[str] = set()

        def _collect(pid: str) -> None:
            if pid in needed:
                return
            needed.add(pid)
            if pid in by_id:
                for dep in by_id[pid].dependencies:
                    _collect(dep)

        for tid in target_ids:
            _collect(tid)

        filtered = [by_id[pid] for pid in sorted(needed) if pid in by_id]
        return self.resolve(filtered)


def _insert_sorted(queue: collections.deque[str], item: str) -> None:
    """Insert item into a deque maintaining sorted order.

    This is O(n) but acceptable for plugin counts (typically < 100).

    Args:
        queue: The deque to insert into.
        item: The item to insert.

    """
    for i, existing in enumerate(queue):
        if item < existing:
            queue.insert(i, item)
            return
    queue.append(item)
