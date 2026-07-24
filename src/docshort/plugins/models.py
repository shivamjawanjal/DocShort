"""Plugin Manager data models.

This module implements the public data models for the Plugin Manager
infrastructure.  All immutable models are frozen dataclasses.
``PluginState`` is intentionally mutable for lifecycle management.

Models:

    Enums:
        PluginStatus         -- lifecycle status of a plugin
        PluginCapabilityType -- supported capability type strings

    Frozen dataclasses:
        PluginMetadata       -- static metadata from plugin descriptor
        PluginCapability     -- a capability declared by a plugin
        PluginDescriptor     -- raw descriptor data from plugin.toml
        PluginRegistration   -- registration record
        PluginStatistics     -- aggregate statistics

    Mutable dataclass:
        PluginState          -- mutable lifecycle state of a plugin

All models support deterministic round-trip serialization via
``to_dict()`` / ``from_dict()``.

Architecture:

    Plugin Manager owns metadata, registration, lookup, registry,
    and statistics.  It never imports any domain-specific module.
"""

from __future__ import annotations

import copy
import enum
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Enumeration types
# ---------------------------------------------------------------------------


class PluginStatus(str, enum.Enum):  # noqa: UP042
    """Lifecycle status of a plugin.

    Members:

        DISCOVERED: Descriptor found, not yet loaded.
        LOADED:     Module imported, instance created.
        ENABLED:    Plugin is active and available.
        DISABLED:   Plugin loaded but inactive.
        ERROR:      Plugin failed to load or initialize.
        UNLOADED:   Plugin was loaded then unloaded.

    """

    DISCOVERED = "discovered"
    """Descriptor found, not yet loaded."""

    LOADED = "loaded"
    """Module imported, instance created."""

    ENABLED = "enabled"
    """Plugin is active and available."""

    DISABLED = "disabled"
    """Plugin loaded but inactive."""

    ERROR = "error"
    """Plugin failed to load or initialize."""

    UNLOADED = "unloaded"
    """Plugin was loaded then unloaded."""


class PluginCapabilityType(str, enum.Enum):  # noqa: UP042
    """Built-in capability type strings.

    Third-party plugins may define additional types.  The Plugin Manager
    does not validate capability type values -- it stores whatever the
    plugin declares.

    Members:

        LLM_PROVIDER       -- LLM API providers (OpenAI, Ollama, etc.)
        TTS_PROVIDER       -- Text-to-speech providers
        RENDERER_PROVIDER  -- Video renderer implementations
        VALIDATOR          -- Validation rules or stages
        EXPORTER           -- Export format implementations
        ASSET_LOADER       -- Asset sourcing implementations
        TEMPLATE           -- Documentary template definitions
        CLI_COMMAND        -- CLI command extensions
        TIMELINE_PROVIDER  -- Timeline generation strategies
        NARRATION_PROVIDER -- Narration generation strategies

    """

    LLM_PROVIDER = "llm_provider"
    TTS_PROVIDER = "tts_provider"
    RENDERER_PROVIDER = "renderer_provider"
    VALIDATOR = "validator"
    EXPORTER = "exporter"
    ASSET_LOADER = "asset_loader"
    TEMPLATE = "template"
    CLI_COMMAND = "cli_command"
    TIMELINE_PROVIDER = "timeline_provider"
    NARRATION_PROVIDER = "narration_provider"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a deep copy of *metadata*, or ``None``.

    Ensures callers cannot mutate internal state through shared
    references.

    """
    if metadata is None:
        return None
    return copy.deepcopy(metadata)


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PluginMetadata:
    """Static metadata from a plugin descriptor.

    Loaded from ``plugin.toml`` during discovery.  Never changes
    after creation.

    Attributes:
        id:             Unique plugin identifier (e.g. ``"my-llm-provider"``).
        name:           Human-readable name (e.g. ``"My LLM Provider"``).
        version:        Plugin version (semver, e.g. ``"1.2.3"``).
        author:         Plugin author name or email.
        description:    Short description of what the plugin does.
        api_version:    Required host API version (semver range).
        capabilities:   Capability type strings this plugin provides.
        dependencies:   Plugin IDs this plugin depends on.
        entry_point:    Python dotted path to the plugin class.
        enabled:        Whether the plugin is enabled by default.
        min_python:     Minimum Python version required.
        license:        Plugin license identifier.
        homepage:       Plugin homepage URL.
        tags:           Searchable tags.
        metadata:       Arbitrary extra metadata.

    """

    id: str = field()
    name: str = field()
    version: str = field()
    entry_point: str = field()
    author: str = ""
    description: str = ""
    api_version: str = ">=1.0.0"
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    dependencies: tuple[str, ...] = field(default_factory=tuple)
    enabled: bool = True
    min_python: str = "3.10"
    license: str = ""
    homepage: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.id:
            raise ValueError("PluginMetadata.id must be non-empty.")
        if not self.name:
            raise ValueError("PluginMetadata.name must be non-empty.")
        if not self.version:
            raise ValueError("PluginMetadata.version must be non-empty.")
        if not self.entry_point:
            raise ValueError("PluginMetadata.entry_point must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Keys are alphabetically sorted.  Mutable metadata is
        deep-copied to prevent aliasing.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "api_version": self.api_version,
            "author": self.author,
            "capabilities": list(self.capabilities),
            "dependencies": list(self.dependencies),
            "description": self.description,
            "enabled": self.enabled,
            "entry_point": self.entry_point,
            "homepage": self.homepage,
            "id": self.id,
            "license": self.license,
            "min_python": self.min_python,
            "name": self.name,
            "tags": list(self.tags),
            "version": self.version,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginMetadata:
        """Deserialize from a dictionary.

        Args:
            data: Dict with metadata fields.

        Returns:
            A new ``PluginMetadata`` instance.

        """
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            author=str(data.get("author", "")),
            description=str(data.get("description", "")),
            api_version=str(data.get("api_version", ">=1.0.0")),
            capabilities=tuple(str(c) for c in data.get("capabilities", ())),
            dependencies=tuple(str(d) for d in data.get("dependencies", ())),
            entry_point=str(data.get("entry_point", "")),
            enabled=bool(data.get("enabled", True)),
            min_python=str(data.get("min_python", "3.10")),
            license=str(data.get("license", "")),
            homepage=str(data.get("homepage", "")),
            tags=tuple(str(t) for t in data.get("tags", ())),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class PluginCapability:
    """A capability declared by a plugin.

    NOTE: The ``protocol`` field is informational only.  The Plugin
    Manager does NOT import or validate protocol classes.  It is
    provided for consuming modules to use when they validate that a
    plugin satisfies a specific capability protocol.

    Attributes:
        type:       Capability type string (e.g. ``"llm_provider"``).
        protocol:   Dotted path to the Protocol class this plugin
                    satisfies.  Informational -- not validated by
                    Plugin Manager.
        version:    Capability version (for future compatibility).

    """

    type: str = field()
    protocol: str = ""
    version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "protocol": self.protocol,
            "type": self.type,
            "version": self.version,
        }
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginCapability:
        """Deserialize from a dictionary.

        Args:
            data: Dict with capability fields.

        Returns:
            A new ``PluginCapability`` instance.

        """
        return cls(
            type=str(data.get("type", "")),
            protocol=str(data.get("protocol", "")),
            version=str(data.get("version", "1.0.0")),
        )


@dataclass(frozen=True)
class PluginDescriptor:
    """Raw descriptor data from a ``plugin.toml`` file.

    This is the intermediate representation between raw TOML and
    validated ``PluginMetadata``.  It captures the full descriptor
    structure before validation.

    Attributes:
        plugin_id:      Plugin identifier.
        name:           Human-readable name.
        version:        Plugin version (semver).
        author:         Plugin author.
        description:    Short description.
        api_version:    Required host API version range.
        entry_point:    Dotted path to plugin class.
        enabled:        Whether enabled by default.
        min_python:     Minimum Python version.
        license:        License identifier.
        homepage:       Homepage URL.
        tags:           Searchable tags.
        capabilities:   List of capability type strings.
        dependencies:   List of dependency IDs.
        extra_metadata: Arbitrary extra metadata from descriptor.

    """

    plugin_id: str = ""
    name: str = ""
    version: str = ""
    author: str = ""
    description: str = ""
    api_version: str = ">=1.0.0"
    entry_point: str = ""
    enabled: bool = True
    min_python: str = "3.10"
    license: str = ""
    homepage: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    dependencies: tuple[str, ...] = field(default_factory=tuple)
    extra_metadata: dict[str, Any] | None = None

    def to_metadata(self) -> PluginMetadata:
        """Convert this descriptor to a validated ``PluginMetadata``.

        Returns:
            A new ``PluginMetadata`` instance.

        """
        return PluginMetadata(
            id=self.plugin_id,
            name=self.name,
            version=self.version,
            author=self.author,
            description=self.description,
            api_version=self.api_version,
            capabilities=self.capabilities,
            dependencies=self.dependencies,
            entry_point=self.entry_point,
            enabled=self.enabled,
            min_python=self.min_python,
            license=self.license,
            homepage=self.homepage,
            tags=self.tags,
            metadata=_deep_copy_metadata(self.extra_metadata),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "api_version": self.api_version,
            "author": self.author,
            "capabilities": list(self.capabilities),
            "dependencies": list(self.dependencies),
            "description": self.description,
            "enabled": self.enabled,
            "entry_point": self.entry_point,
            "homepage": self.homepage,
            "license": self.license,
            "min_python": self.min_python,
            "name": self.name,
            "plugin_id": self.plugin_id,
            "tags": list(self.tags),
            "version": self.version,
        }
        meta = _deep_copy_metadata(self.extra_metadata)
        if meta is not None:
            d["extra_metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginDescriptor:
        """Deserialize from a dictionary.

        Args:
            data: Dict with descriptor fields.

        Returns:
            A new ``PluginDescriptor`` instance.

        """
        return cls(
            plugin_id=str(data.get("plugin_id", "")),
            name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            author=str(data.get("author", "")),
            description=str(data.get("description", "")),
            api_version=str(data.get("api_version", ">=1.0.0")),
            entry_point=str(data.get("entry_point", "")),
            enabled=bool(data.get("enabled", True)),
            min_python=str(data.get("min_python", "3.10")),
            license=str(data.get("license", "")),
            homepage=str(data.get("homepage", "")),
            tags=tuple(str(t) for t in data.get("tags", ())),
            capabilities=tuple(str(c) for c in data.get("capabilities", ())),
            dependencies=tuple(str(d) for d in data.get("dependencies", ())),
            extra_metadata=_deep_copy_metadata(data.get("extra_metadata")),
        )


@dataclass(frozen=True)
class PluginRegistration:
    """Registration record for a plugin.

    Captures the point-in-time registration information, including
    when the plugin was registered and its current status.

    Attributes:
        metadata:       The plugin metadata.
        status:         Current lifecycle status.
        registered_at:  Registration timestamp (seconds since epoch).
        load_time_ms:   Time taken to load the plugin (0.0 if not loaded).
        error_message:  Error message if status is ERROR.

    """

    metadata: PluginMetadata = field()
    status: PluginStatus = PluginStatus.DISCOVERED
    registered_at: float = 0.0
    load_time_ms: float = 0.0
    error_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "error_message": self.error_message,
            "load_time_ms": self.load_time_ms,
            "metadata": self.metadata.to_dict(),
            "registered_at": self.registered_at,
            "status": self.status.value,
        }
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginRegistration:
        """Deserialize from a dictionary.

        Args:
            data: Dict with registration fields.

        Returns:
            A new ``PluginRegistration`` instance.

        """
        return cls(
            metadata=PluginMetadata.from_dict(data.get("metadata", {})),
            status=PluginStatus(data.get("status", "discovered")),
            registered_at=float(data.get("registered_at", 0.0)),
            load_time_ms=float(data.get("load_time_ms", 0.0)),
            error_message=str(data.get("error_message", "")),
        )


@dataclass(frozen=True)
class PluginStatistics:
    """Aggregate statistics for the plugin registry.

    Provides a snapshot of registry health and composition.

    Attributes:
        total_plugins:       Total number of registered plugins.
        by_status:           Count by lifecycle status.
        enabled_count:       Number of enabled plugins.
        disabled_count:      Number of disabled plugins.
        error_count:         Number of plugins in error state.
        total_capabilities:  Total capability declarations.

    """

    total_plugins: int = 0
    by_status: dict[str, int] = field(default_factory=dict)
    enabled_count: int = 0
    disabled_count: int = 0
    error_count: int = 0
    total_capabilities: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "by_status": dict(sorted(self.by_status.items())),
            "disabled_count": self.disabled_count,
            "enabled_count": self.enabled_count,
            "error_count": self.error_count,
            "total_capabilities": self.total_capabilities,
            "total_plugins": self.total_plugins,
        }
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginStatistics:
        """Deserialize from a dictionary.

        Args:
            data: Dict with statistics fields.

        Returns:
            A new ``PluginStatistics`` instance.

        """
        return cls(
            total_plugins=int(data.get("total_plugins", 0)),
            by_status=dict(data.get("by_status", {})),
            enabled_count=int(data.get("enabled_count", 0)),
            disabled_count=int(data.get("disabled_count", 0)),
            error_count=int(data.get("error_count", 0)),
            total_capabilities=int(data.get("total_capabilities", 0)),
        )


# ---------------------------------------------------------------------------
# Report models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PluginHealthReport:
    """Health information for a plugin.

    Attributes:
        plugin_id:          The plugin identifier.
        status:             Current lifecycle status.
        healthy:            Whether the plugin is operational.
        load_time_ms:       Time taken to load.
        error_message:      Error message if unhealthy.
        capabilities:       Capabilities provided.
        dependencies_met:   Whether all dependencies are satisfied.

    """

    plugin_id: str = field()
    status: PluginStatus = PluginStatus.DISCOVERED
    healthy: bool = True
    load_time_ms: float = 0.0
    error_message: str = ""
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    dependencies_met: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "capabilities": list(self.capabilities),
            "dependencies_met": self.dependencies_met,
            "error_message": self.error_message,
            "healthy": self.healthy,
            "load_time_ms": self.load_time_ms,
            "plugin_id": self.plugin_id,
            "status": self.status.value,
        }
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginHealthReport:
        """Deserialize from a dictionary.

        Args:
            data: Dict with health report fields.

        Returns:
            A new ``PluginHealthReport`` instance.

        """
        return cls(
            plugin_id=str(data.get("plugin_id", "")),
            status=PluginStatus(data.get("status", "discovered")),
            healthy=bool(data.get("healthy", True)),
            load_time_ms=float(data.get("load_time_ms", 0.0)),
            error_message=str(data.get("error_message", "")),
            capabilities=tuple(str(c) for c in data.get("capabilities", ())),
            dependencies_met=bool(data.get("dependencies_met", True)),
        )


@dataclass(frozen=True)
class CompatibilityReport:
    """API version compatibility result.

    Attributes:
        plugin_id:      The plugin identifier.
        compatible:     Whether the plugin is compatible.
        required:       The required API version range.
        actual:         The host API version.
        reason:         Explanation if incompatible.

    """

    plugin_id: str = field()
    compatible: bool = True
    required: str = ""
    actual: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "actual": self.actual,
            "compatible": self.compatible,
            "plugin_id": self.plugin_id,
            "reason": self.reason,
            "required": self.required,
        }
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CompatibilityReport:
        """Deserialize from a dictionary.

        Args:
            data: Dict with compatibility report fields.

        Returns:
            A new ``CompatibilityReport`` instance.

        """
        return cls(
            plugin_id=str(data.get("plugin_id", "")),
            compatible=bool(data.get("compatible", True)),
            required=str(data.get("required", "")),
            actual=str(data.get("actual", "")),
            reason=str(data.get("reason", "")),
        )


# ---------------------------------------------------------------------------
# Mutable state model
# ---------------------------------------------------------------------------


@dataclass
class PluginState:
    """Mutable state of a registered plugin.

    Wraps immutable ``PluginMetadata`` with mutable lifecycle state.
    The ``PluginManager`` owns all ``PluginState`` instances.

    NOTE: ``PluginState`` is intentionally NOT frozen.  Its fields
    must change during the plugin lifecycle.  Only ``PluginMetadata``
    is immutable.

    Thread safety: ``PluginState`` is NOT thread-safe.  The Plugin
    Manager is designed for single-threaded pipeline use.

    Attributes:
        metadata:       The immutable plugin metadata.
        status:         Current lifecycle status.
        instance:       The instantiated plugin object (or None).
        load_time_ms:   Time taken to load the plugin (or 0.0).
        error_message:  Error message if status is ERROR.
        error_traceback: Traceback string if status is ERROR.
        enabled:        Whether the plugin is currently enabled.

    """

    metadata: PluginMetadata = field()
    status: PluginStatus = PluginStatus.DISCOVERED
    instance: Any = None
    load_time_ms: float = 0.0
    error_message: str = ""
    error_traceback: str = ""
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        The ``instance`` field is NOT serialized (it holds a live
        Python object).

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "enabled": self.enabled,
            "error_message": self.error_message,
            "error_traceback": self.error_traceback,
            "load_time_ms": self.load_time_ms,
            "metadata": self.metadata.to_dict(),
            "status": self.status.value,
        }
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginState:
        """Deserialize from a dictionary.

        NOTE: The ``instance`` field is always ``None`` after
        deserialization.

        Args:
            data: Dict with state fields.

        Returns:
            A new ``PluginState`` instance.

        """
        return cls(
            metadata=PluginMetadata.from_dict(data.get("metadata", {})),
            status=PluginStatus(data.get("status", "discovered")),
            instance=None,
            load_time_ms=float(data.get("load_time_ms", 0.0)),
            error_message=str(data.get("error_message", "")),
            error_traceback=str(data.get("error_traceback", "")),
            enabled=bool(data.get("enabled", True)),
        )

    def to_registration(self) -> PluginRegistration:
        """Convert to a frozen ``PluginRegistration`` snapshot.

        Returns:
            A new ``PluginRegistration`` instance.

        """
        return PluginRegistration(
            metadata=self.metadata,
            status=self.status,
            load_time_ms=self.load_time_ms,
            error_message=self.error_message,
        )
