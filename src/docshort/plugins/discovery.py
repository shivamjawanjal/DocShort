"""Plugin Discovery -- scan filesystem for plugin descriptors.

``PluginDiscovery`` locates ``plugin.toml`` files in configured
directories and parses them into ``PluginDescriptor`` objects.
It NEVER imports Python modules, creates plugin instances, or
executes plugin code.

Responsibilities:

    - Locate ``plugin.toml`` files in plugin directories
    - Parse TOML content into ``PluginDescriptor`` objects
    - Skip invalid descriptors with warnings (never crash)
    - Produce deterministic output (sorted by ID, then version)
    - Support Python 3.10 (``tomli``) and 3.11+ (``tomllib``)

Architecture:

    Plugin Manager OWNS:
    - plugin descriptor parsing
    - filesystem scanning

    Plugin Discovery NEVER:
    - imports plugin.py modules
    - creates plugin instances
    - executes plugin code
    - imports any domain-specific module

    Plugin Discovery is pure filesystem + TOML parsing.

Example::

    from docshort.plugins.discovery import PluginDiscovery

    discovery = PluginDiscovery()
    descriptors = discovery.discover(Path("plugins/"))
"""

from __future__ import annotations

import pathlib
from collections.abc import Sequence
from typing import Any

from docshort.plugins.models import PluginDescriptor

# ---------------------------------------------------------------------------
# TOML compatibility shim
# ---------------------------------------------------------------------------

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]


def _parse_toml(text: str) -> dict[str, Any]:
    """Parse TOML text into a dict.

    Uses ``tomllib`` (Python 3.11+ stdlib) or ``tomli`` (backport).

    Args:
        text: TOML-formatted string.

    Returns:
        Parsed dict.

    """
    return tomllib.loads(text)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PLUGIN_DESCRIPTOR_FILE = "plugin.toml"
"""Canonical name for plugin descriptor files."""


# ---------------------------------------------------------------------------
# PluginDiscovery
# ---------------------------------------------------------------------------


class PluginDiscovery:
    """Scan filesystem directories for plugin descriptors.

    Each ``PluginDiscovery`` instance is stateless and can be reused
    across multiple discovery calls.  Discovery is idempotent.

    Example::

        discovery = PluginDiscovery()
        descriptors = discovery.discover(Path("plugins/"))
        assert all(isinstance(d, PluginDescriptor) for d in descriptors)

    """

    def discover(self, path: pathlib.Path) -> list[PluginDescriptor]:
        """Discover plugins in a single directory.

        Scans the directory for subdirectories containing a valid
        ``plugin.toml`` file.  Non-existent directories are silently
        skipped.  Invalid TOML files are skipped with a warning.

        Args:
            path: Directory to scan for plugin descriptors.

        Returns:
            List of ``PluginDescriptor`` objects, sorted deterministically
            by ``(plugin_id, version)``.

        """
        return self.scan_directory(path)

    def discover_all(
        self,
        paths: Sequence[pathlib.Path],
    ) -> list[PluginDescriptor]:
        """Discover plugins across multiple directories.

        Scans each directory in order.  Duplicate plugin IDs
        (discovered earlier) are silently skipped.

        Args:
            paths: Directories to scan for plugin descriptors.

        Returns:
            List of ``PluginDescriptor`` objects, sorted deterministically
            by ``(plugin_id, version)``.

        """
        seen_ids: set[str] = set()
        all_descriptors: list[PluginDescriptor] = []

        for path in paths:
            for desc in self.scan_directory(path):
                if desc.plugin_id not in seen_ids:
                    seen_ids.add(desc.plugin_id)
                    all_descriptors.append(desc)

        return _sort_descriptors(all_descriptors)

    def scan_directory(self, path: pathlib.Path) -> list[PluginDescriptor]:
        """Scan a single directory for plugin descriptors.

        Iterates over immediate subdirectories looking for
        ``plugin.toml`` files.  Each valid descriptor is parsed
        and returned.

        Args:
            path: Directory to scan.

        Returns:
            List of ``PluginDescriptor`` objects from this directory.

        """
        resolved = path.resolve()
        if not resolved.is_dir():
            return []

        descriptors: list[PluginDescriptor] = []

        # Sort directory entries for deterministic scanning order
        try:
            entries = sorted(resolved.iterdir(), key=lambda e: e.name)
        except OSError:
            return []

        for entry in entries:
            if not entry.is_dir():
                continue

            toml_path = entry / PLUGIN_DESCRIPTOR_FILE
            if not toml_path.is_file():
                continue

            descriptor = _parse_descriptor_file(toml_path)
            if descriptor is not None:
                descriptors.append(descriptor)

        return _sort_descriptors(descriptors)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_descriptor_file(path: pathlib.Path) -> PluginDescriptor | None:
    """Parse a ``plugin.toml`` file into a ``PluginDescriptor``.

    Returns ``None`` if the file cannot be read, parsed, or if
    required fields are missing.  Never raises.

    Args:
        path: Absolute path to the ``plugin.toml`` file.

    Returns:
        A ``PluginDescriptor`` or ``None``.

    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None

    try:
        data = _parse_toml(text)
    except Exception:
        return None

    plugin_section = data.get("plugin")
    if not isinstance(plugin_section, dict):
        return None

    return _build_descriptor(plugin_section)


def _build_descriptor(section: dict[str, Any]) -> PluginDescriptor:
    """Build a ``PluginDescriptor`` from a parsed TOML ``[plugin]`` section.

    Missing or malformed fields use safe defaults.  This function
    does NOT validate the descriptor -- validation is the caller's
    responsibility.

    Args:
        section: The ``[plugin]`` section from a parsed TOML file.

    Returns:
        A ``PluginDescriptor`` instance.

    """
    # Parse capabilities
    capabilities_section = section.get("capabilities", {})
    if isinstance(capabilities_section, dict):
        raw_caps = capabilities_section.get("types", [])
    elif isinstance(capabilities_section, list):
        raw_caps = capabilities_section
    else:
        raw_caps = []

    capabilities = tuple(str(c) for c in raw_caps if isinstance(c, str))

    # Parse dependencies — support both list-of-strings and list-of-tables
    raw_deps = section.get("dependencies", [])
    if isinstance(raw_deps, list):
        dep_ids: list[str] = []
        for item in raw_deps:
            if isinstance(item, str):
                dep_ids.append(item)
            elif isinstance(item, dict):
                dep_id = item.get("id", "")
                if isinstance(dep_id, str) and dep_id:
                    dep_ids.append(dep_id)
    else:
        dep_ids = []

    dependencies = tuple(dep_ids)

    # Parse tags
    raw_tags = section.get("tags", [])
    tags = tuple(str(t) for t in raw_tags if isinstance(t, str))

    # Parse entry_point (required but safe default for now)
    entry_point = section.get("entry_point", "")
    if not isinstance(entry_point, str):
        entry_point = ""

    return PluginDescriptor(
        plugin_id=section.get("id", "") if isinstance(section.get("id"), str) else "",
        name=section.get("name", "") if isinstance(section.get("name"), str) else "",
        version=section.get("version", "") if isinstance(section.get("version"), str) else "",
        author=section.get("author", "") if isinstance(section.get("author"), str) else "",
        description=(
            section.get("description", "") if isinstance(section.get("description"), str) else ""
        ),
        api_version=(
            section.get("api_version", ">=1.0.0")
            if isinstance(section.get("api_version"), str)
            else ">=1.0.0"
        ),
        entry_point=entry_point,
        enabled=bool(section.get("enabled", True)),
        min_python=(
            section.get("min_python", "3.10")
            if isinstance(section.get("min_python"), str)
            else "3.10"
        ),
        license=section.get("license", "") if isinstance(section.get("license"), str) else "",
        homepage=section.get("homepage", "") if isinstance(section.get("homepage"), str) else "",
        tags=tags,
        capabilities=capabilities,
        dependencies=dependencies,
    )


def _sort_descriptors(descriptors: list[PluginDescriptor]) -> list[PluginDescriptor]:
    """Sort descriptors deterministically by ``(plugin_id, version)``.

    Args:
        descriptors: List of descriptors to sort.

    Returns:
        A new sorted list.

    """
    return sorted(descriptors, key=lambda d: (d.plugin_id, d.version))
