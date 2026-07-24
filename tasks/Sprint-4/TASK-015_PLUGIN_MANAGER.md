# TASK-015: Plugin Manager — Engineering Specification

**Status:** READY  
**Date:** 2026-07-21  
**Author:** Platform Engineer  
**Version:** 1.0  

---

## 1. Executive Summary

The Plugin Manager is the generic, domain-agnostic plugin infrastructure for DocShort AI. It discovers, validates, loads, registers, and manages plugins that extend platform capabilities — LLM providers, TTS providers, renderer providers, validators, exporters, asset loaders, templates, CLI commands, and any future extension point. The Plugin Manager never knows what a plugin does. It only knows that a plugin declares metadata, provides a concrete class with a zero-arg constructor, and can be loaded, enabled, disabled, and health-checked. Plugins declare their metadata (id, name, version, author, capabilities, dependencies, API version) in a standard descriptor format. The Plugin Manager resolves dependency graphs, checks version compatibility, enforces isolation boundaries, and provides deterministic loading order. It uses inversion of control — the manager calls plugins, never the reverse. There is no singleton, no global registry, and no plugin execution during discovery. Each `PluginManager` instance is self-contained and testable in isolation.

**Module:** `docshort.plugins`  
**Source path:** `src/docshort/plugins/`  
**Language:** Python 3.10+  
**Layer:** Orchestration (Layer 2)  
**Dependencies:** Configuration (Layer 1) only

---

## 2. Responsibilities

### 2.1 In Scope

- Discover plugins from filesystem paths by scanning for descriptor files
- Validate plugin metadata (required fields, version format, API compatibility)
- Load plugin modules lazily via entry points
- Register plugins in an instance-scoped registry
- Resolve plugin dependency graphs with deterministic ordering
- Check version compatibility (semver ranges)
- Provide capability-based lookup (find all plugins that satisfy a capability)
- Manage enable/disable state per plugin
- Report plugin health (loaded, enabled, error, unloaded)
- Isolate plugin failures (one plugin crash does not crash the manager)
- Support deterministic loading order (alphabetical by ID, then version)
- Support future third-party plugins without changing the Plugin Manager

### 2.2 Not in Scope

- Plugin execution logic (plugins define their own behavior)
- Hook point management (handled by the consuming module, e.g., Workflow Engine)
- Plugin configuration UI
- Remote plugin loading
- Plugin marketplace or distribution
- Plugin sandboxing (process-level isolation)
- Plugin hot-reloading
- Plugin versioning and auto-updates
- Plugin logging (deferred to cross-cutting concern)

---

## 3. Overall Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     PluginManager                                │
│  (orchestration — owns PluginRegistry + CapabilityRegistry)      │
└──────────────────────────┬──────────────────────────────────────┘
                           │
            ┌──────────────┼──────────────┐
            │              │              │
            ▼              ▼              ▼
    ┌──────────────┐ ┌──────────┐ ┌──────────────┐
    │   Plugin     │ │ Plugin   │ │  Plugin      │
    │   Discovery  │ │ Loader   │ │  Validator   │
    │  (scan dirs) │ │ (import) │ │ (metadata)   │
    └──────┬───────┘ └────┬─────┘ └──────┬───────┘
           │              │              │
           ▼              ▼              ▼
    ┌──────────────────────────────────────────────┐
    │              PluginRegistry                   │
    │  id → PluginState (metadata, instance, status)│
    └──────────────────────┬───────────────────────┘
                           │
                           ▼
    ┌──────────────────────────────────────────────┐
    │           CapabilityRegistry                  │
    │  capability_type → list[PluginState]          │
    └──────────────────────────────────────────────┘
```

### 3.1 Separation of Concerns

| Component | Responsibility | Knows About |
|---|---|---|
| `PluginManager` | Orchestration, public API | All internal components |
| `PluginDiscovery` | Scan filesystem for descriptors | Filesystem, descriptor format |
| `PluginLoader` | Import plugin modules | Python importlib |
| `PluginValidator` | Validate metadata, API version | Semver, metadata schema |
| `PluginRegistry` | Store loaded plugin states | PluginState, PluginMetadata |
| `CapabilityRegistry` | Lookup by capability type | Capability type strings |
| `PluginDependencyResolver` | Resolve dependency graph | PluginMetadata.dependencies |

### 3.2 Import Rules

The `plugins` module has strict import boundaries:

**ALLOWED imports:**
- `docshort.config` (Configuration for plugin paths)
- `docshort.plugins.*` (internal modules)

**FORBIDDEN imports (architecture enforced via tests):**
- `docshort.script_generator`
- `docshort.ai_director`
- `docshort.renderer`
- `docshort.narration`
- `docshort.validate`
- `docshort.timeline_generator`
- `docshort.workflow`
- `docshort.planner`
- `docshort.cache`
- `docshort.project_manager`
- `docshort.cli`

The Plugin Manager is generic. It must never import any domain-specific module.

---

## 4. Module Layout

```
src/docshort/plugins/
├── __init__.py                 # Module exports, __all__
├── models.py                   # PluginMetadata, PluginState, PluginCapability, enums
├── exceptions.py               # Exception hierarchy
├── descriptor.py               # PluginDescriptor protocol, descriptor loading
├── discovery.py                # PluginDiscovery — scan filesystem
├── loader.py                   # PluginLoader — import plugin modules
├── validator.py                # PluginValidator — metadata + API version validation
├── registry.py                 # PluginRegistry — instance-scoped storage
├── capability_registry.py      # CapabilityRegistry — capability-based lookup
├── dependency_resolver.py      # PluginDependencyResolver — graph resolution
├── plugin_manager.py           # PluginManager — orchestration class
└── providers/                  # Concrete capability protocols (future)
    └── __init__.py
```

---

## 5. Public API

```python
# ---------------------------------------------------------------------------
# Core orchestration class
# ---------------------------------------------------------------------------

class PluginManager:
    """Generic plugin management system.

    Discovers, validates, loads, registers, and manages plugins.
    Each instance is self-contained with its own registry.
    No singletons. No global state.
    """

    def __init__(
        self,
        config: Config | None = None,
        plugin_dirs: list[str | Path] | None = None,
        api_version: str = "1.0.0",
    ) -> None:
        """Initialize the Plugin Manager.

        Args:
            config: Optional Config instance. If provided, plugin_dirs
                defaults to config.plugins.directories.
            plugin_dirs: Explicit plugin directories to scan. Overrides
                config.
            api_version: The host application's API version for
                compatibility checking (semver format).

        Raises:
            PluginValidationError: If api_version is not valid semver.
        """

    # -- Discovery --

    def discover(self) -> list[PluginMetadata]:
        """Discover all plugins in configured directories.

        Scans plugin directories for descriptor files (plugin.toml).
        Does NOT load plugin modules. Returns metadata only.

        Returns:
            List of discovered PluginMetadata, sorted deterministically
            (by ID, then version).
        """

    def discover_from(self, path: str | Path) -> list[PluginMetadata]:
        """Discover plugins from a specific directory.

        Args:
            path: Directory to scan for plugin descriptors.

        Returns:
            List of discovered PluginMetadata.
        """

    # -- Loading --

    def load(self, plugin_id: str) -> PluginState:
        """Load a plugin by ID.

        Imports the plugin module and instantiates the plugin class.
        The plugin is NOT enabled until enable() is called.

        Validation during load:
        - Module is importable
        - Class exists in module
        - Class is concrete (not abstract, not Protocol)
        - Class has zero-arg __init__

        NOTE: Capability protocol validation is NOT performed here.
        The Plugin Manager is generic and does not import domain-specific
        protocol classes. Protocol validation is deferred to the consuming
        module (e.g., Script Generator validates LLMProvider satisfaction
        when it uses the plugin).

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The PluginState for the loaded plugin.

        Raises:
            PluginNotFoundError: If plugin_id is not discovered.
            PluginLoadError: If the module cannot be imported.
            PluginValidationError: If the plugin class is invalid.
        """

    def load_all(self) -> list[PluginState]:
        """Load all discovered plugins in deterministic order.

        Returns:
            List of PluginState for all loaded plugins.
        """

    def unload(self, plugin_id: str) -> None:
        """Unload a plugin by ID.

        Removes the plugin from the registry and releases its resources.

        Args:
            plugin_id: The unique plugin identifier.

        Raises:
            PluginNotFoundError: If plugin_id is not loaded.
        """

    # -- Enable/Disable --

    def enable(self, plugin_id: str) -> PluginState:
        """Enable a loaded plugin.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The updated PluginState.

        Raises:
            PluginNotFoundError: If plugin_id is not loaded.
            PluginDependencyError: If required dependencies are not enabled.
        """

    def disable(self, plugin_id: str) -> PluginState:
        """Disable a loaded plugin.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The updated PluginState.

        Raises:
            PluginNotFoundError: If plugin_id is not loaded.
            PluginDependencyError: If other enabled plugins depend on this one.
        """

    # -- Lookup --

    def get(self, plugin_id: str) -> PluginState:
        """Get the state of a plugin by ID.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            The PluginState.

        Raises:
            PluginNotFoundError: If plugin_id is not registered.
        """

    def get_by_capability(self, capability_type: str) -> list[PluginState]:
        """Get all enabled plugins that provide a given capability.

        Args:
            capability_type: The capability type string
                (e.g. "llm_provider", "tts_provider").

        Returns:
            List of PluginState for matching enabled plugins,
            sorted deterministically.
        """

    def list_plugins(self) -> list[PluginState]:
        """List all registered plugins.

        Returns:
            List of PluginState for all plugins (any status).
        """

    def list_enabled(self) -> list[PluginState]:
        """List all enabled plugins.

        Returns:
            List of PluginState for enabled plugins only.
        """

    # -- Health --

    def health(self, plugin_id: str) -> PluginHealthReport:
        """Get health information for a plugin.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            A PluginHealthReport.

        Raises:
            PluginNotFoundError: If plugin_id is not registered.
        """

    def health_all(self) -> dict[str, PluginHealthReport]:
        """Get health information for all plugins.

        Returns:
            Dict mapping plugin_id to PluginHealthReport.
        """

    # -- Resolution --

    def resolve_dependencies(self, plugin_ids: list[str] | None = None) -> list[str]:
        """Resolve dependency graph and return deterministic loading order.

        Args:
            plugin_ids: Specific plugins to resolve. If None, resolves
                all discovered plugins.

        Returns:
            Ordered list of plugin IDs in loading order.

        Raises:
            PluginDependencyError: If circular dependencies are detected.
        """

    def check_compatibility(self, plugin_id: str) -> CompatibilityReport:
        """Check if a plugin is compatible with the host API version.

        Args:
            plugin_id: The unique plugin identifier.

        Returns:
            A CompatibilityReport.

        Raises:
            PluginNotFoundError: If plugin_id is not discovered.
        """

    # -- Lifecycle --

    def initialize(self) -> None:
        """Initialize the plugin manager.

        Discovers plugins, resolves dependencies, validates compatibility,
        and loads all valid plugins. Does NOT enable them.
        """

    def shutdown(self) -> None:
        """Shutdown the plugin manager.

        Disables and unloads all plugins in reverse loading order.
        """
```

### 5.2 Package Exports (`__all__`)

```python
__all__: list[str] = [
    # Core class
    "PluginManager",
    # Models
    "PluginMetadata",
    "PluginState",
    "PluginCapability",
    "PluginHealthReport",
    "CompatibilityReport",
    "PluginStatus",
    # Exceptions
    "PluginError",
    "PluginNotFoundError",
    "PluginLoadError",
    "PluginValidationError",
    "PluginDependencyError",
    "PluginCompatibilityError",
    "PluginIsolationError",
    # Constants
    "PLUGIN_DESCRIPTOR_FILE",
    "SUPPORTED_CAPABILITY_TYPES",
    "DEFAULT_API_VERSION",
]
```

---

## 6. Data Models

### 6.1 Enums

```python
class PluginStatus(str, Enum):
    """Lifecycle status of a plugin."""
    DISCOVERED = "discovered"    # Descriptor found, not yet loaded
    LOADED = "loaded"            # Module imported, instance created
    ENABLED = "enabled"          # Plugin is active and available
    DISABLED = "disabled"        # Plugin loaded but inactive
    ERROR = "error"              # Plugin failed to load or initialize
    UNLOADED = "unloaded"        # Plugin was loaded then unloaded


class PluginAPIVersion(str, Enum):
    """API version format."""
    SEMVER = "semver"            # Semantic versioning (major.minor.patch)
```

### 6.2 Data Models

```python
@dataclass(frozen=True)
class PluginMetadata:
    """Static metadata from a plugin descriptor.

    Loaded from plugin.toml during discovery. Never changes after creation.

    Attributes:
        id:             Unique plugin identifier (e.g. "my-llm-provider").
        name:           Human-readable name (e.g. "My LLM Provider").
        version:        Plugin version (semver, e.g. "1.2.3").
        author:         Plugin author name or email.
        description:    Short description of what the plugin does.
        api_version:    Required host API version (semver range, e.g. ">=1.0.0").
        capabilities:   List of capability type strings this plugin provides.
        dependencies:   List of plugin IDs this plugin depends on.
        entry_point:    Python dotted path to the plugin class
                        (e.g. "my_plugin:MyProvider").
        enabled:        Whether the plugin is enabled by default (bool).
        min_python:     Minimum Python version required (e.g. "3.10").
        license:        Plugin license identifier.
        homepage:       Plugin homepage URL.
        tags:           Searchable tags.
        metadata:       Arbitrary extra metadata.
    """
    id: str = field()
    name: str = field()
    version: str = field()
    author: str = ""
    description: str = ""
    api_version: str = ">=1.0.0"
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    dependencies: tuple[str, ...] = field(default_factory=tuple)
    entry_point: str = field()
    enabled: bool = True
    min_python: str = "3.10"
    license: str = ""
    homepage: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("PluginMetadata.id must be non-empty.")
        if not self.name:
            raise ValueError("PluginMetadata.name must be non-empty.")
        if not self.version:
            raise ValueError("PluginMetadata.version must be non-empty.")
        if not self.entry_point:
            raise ValueError("PluginMetadata.entry_point must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginMetadata:
        """Deserialize from dictionary."""


@dataclass(frozen=True)
class PluginCapability:
    """A capability declared by a plugin.

    NOTE: The `protocol` field is informational only. The Plugin Manager
    does NOT import or validate protocol classes. It is provided for
    consuming modules (e.g., Script Generator) to use when they validate
    that a plugin satisfies a specific capability protocol.

    Attributes:
        type:       Capability type string (e.g. "llm_provider").
        protocol:   Dotted path to the Protocol class this plugin satisfies
                    (e.g. "docshort.script_generator.llm_provider:LLMProvider").
                    Informational — not validated by Plugin Manager.
        version:    Capability version (for future compatibility).
    """
    type: str = field()
    protocol: str = ""
    version: str = "1.0.0"


@dataclass
class PluginState:
    """Mutable state of a registered plugin.

    Wraps immutable PluginMetadata with mutable lifecycle state.
    The PluginManager owns all PluginState instances.

    NOTE: PluginState is intentionally NOT frozen. Its fields
    (status, instance, error_message, etc.) must change during the
    plugin lifecycle. Only PluginMetadata is immutable.

    Thread safety: PluginState is NOT thread-safe. The Plugin Manager
    is designed for single-threaded pipeline use. If multi-threaded
    access is needed, the consuming code must add synchronization.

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


@dataclass(frozen=True)
class PluginHealthReport:
    """Health information for a plugin.

    Attributes:
        plugin_id:          The plugin identifier.
        status:             Current lifecycle status.
        healthy:            Whether the plugin is operational.
        load_time_ms:       Time taken to load.
        error_message:      Error message if unhealthy.
        memory_mb:          Estimated memory usage (0.0 if unknown).
        capabilities:       Capabilities provided.
        dependencies_met:   Whether all dependencies are satisfied.
    """
    plugin_id: str = field()
    status: PluginStatus = PluginStatus.DISCOVERED
    healthy: bool = True
    load_time_ms: float = 0.0
    error_message: str = ""
    memory_mb: float = 0.0
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    dependencies_met: bool = True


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
```

---

## 7. Exception Hierarchy

```
PluginError (base)
├── PluginNotFoundError          # Plugin ID not in registry
├── PluginLoadError              # Module import or instantiation failure
├── PluginValidationError        # Invalid metadata or descriptor
├── PluginDependencyError        # Dependency resolution failure
├── PluginCompatibilityError     # API version incompatibility
└── PluginIsolationError         # Plugin failure caught by isolation boundary
```

**Rules:**
1. All errors are `PluginError` subtypes — catchable by `except PluginError:`
2. Every exception includes a human-readable `message` and optional `plugin_id`
3. Plugin isolation errors wrap the original exception as `__cause__`
4. No silent failures — every error produces an exception
5. Plugin failures never propagate beyond the PluginManager boundary

```python
class PluginError(Exception):
    """Base exception for all Plugin Manager errors."""

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
    ) -> None:
        self.plugin_id = plugin_id
        super().__init__(message)


class PluginNotFoundError(PluginError):
    """Plugin ID not found in registry."""


class PluginLoadError(PluginError):
    """Plugin module import or instantiation failure."""

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        entry_point: str | None = None,
    ) -> None:
        self.entry_point = entry_point
        super().__init__(message, plugin_id=plugin_id)


class PluginValidationError(PluginError):
    """Invalid plugin metadata or descriptor."""

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        field: str | None = None,
    ) -> None:
        self.field = field
        super().__init__(message, plugin_id=plugin_id)


class PluginDependencyError(PluginError):
    """Dependency resolution failure (missing, circular, version conflict)."""


class PluginCompatibilityError(PluginError):
    """Plugin API version is incompatible with host."""

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        required: str = "",
        actual: str = "",
    ) -> None:
        self.required = required
        self.actual = actual
        super().__init__(message, plugin_id=plugin_id)


class PluginIsolationError(PluginError):
    """Plugin failure caught by isolation boundary.

    Wraps the original plugin exception as __cause__.
    """
```

---

## 8. Plugin Discovery

### 8.1 Descriptor Format

Plugins are discovered by scanning directories for `plugin.toml` files.

```toml
# plugin.toml — Plugin Descriptor
[plugin]
id = "my-llm-provider"
name = "My LLM Provider"
version = "1.0.0"
author = "Author Name"
description = "A custom LLM provider for DocShort"
api_version = ">=1.0.0"
entry_point = "my_plugin:MyLLMProvider"
enabled = true
min_python = "3.10"
license = "MIT"
homepage = "https://example.com"
tags = ["llm", "provider"]

[plugin.capabilities]
types = ["llm_provider"]

[[plugin.dependencies]]
id = "another-plugin"
version = ">=1.0.0"
```

**TOML Parsing:**
- Python 3.11+: uses `tomllib` from stdlib
- Python 3.10: uses `tomli` package (external dependency)
- The Plugin Manager uses a compatibility shim to handle both cases

### 8.2 Discovery Process

1. Iterate over configured plugin directories (order matters for determinism)
2. For each directory, scan for `plugin.toml` files (non-recursive by default)
3. Parse each `plugin.toml` into a `PluginMetadata` instance
4. Validate metadata (required fields, version format)
5. Return `list[PluginMetadata]` sorted by `(id, version)` — deterministic order
6. **No plugin modules are imported during discovery**

### 8.3 Discovery Rules

- Non-existent directories are silently skipped (logged at WARNING level)
- Invalid `plugin.toml` files are skipped with a warning (never crash discovery)
- Duplicate plugin IDs: first discovered wins; later duplicates are logged as WARNING
- Empty directories produce an empty list
- Discovery is idempotent — calling discover() multiple times produces the same result

---

## 9. Plugin Registration

### 9.1 Registration Process

1. Plugin is discovered (metadata loaded from `plugin.toml`)
2. Plugin is loaded (module imported, class instantiated)
3. Plugin is validated (class is concrete, has zero-arg `__init__`)
4. Plugin is registered in `PluginRegistry` with status `LOADED`
5. Plugin can then be enabled/disabled

### 9.2 Registration Rules

- Each plugin ID is unique within a `PluginManager` instance
- Registering a duplicate ID raises `PluginValidationError`
- Registration preserves deterministic order (by ID, then version)
- The registry stores `PluginState` — immutable metadata + mutable lifecycle state
- Registration does NOT execute any plugin code beyond `__init__`

### 9.3 Instance-Scoped Registry

- Each `PluginManager` instance has its own `PluginRegistry`
- No singletons, no global registry
- Multiple `PluginManager` instances can coexist independently
- Registry state is not shared between instances

---

## 10. Plugin Loading

### 10.1 Loading Process

1. Look up `PluginMetadata` by plugin ID
2. Parse `entry_point` string (format: `"module_path:ClassName"`)
3. Import the module using `importlib.import_module()`
4. Resolve the class from the module
5. Instantiate the class (no arguments — plugins must have a zero-arg `__init__`)
6. Validate the instance is concrete and has zero-arg `__init__`
7. Record `load_time_ms` using `time.perf_counter()`
8. Create `PluginState` with status `LOADED`
9. Store in `PluginRegistry`
10. If any step fails, create `PluginState` with status `ERROR` and error details

### 10.2 Lazy Loading

- Plugins are NOT loaded during discovery
- Plugins are loaded on demand via `load()` or `load_all()`
- `load_all()` loads in deterministic order (sorted by ID, then version)
- Each plugin is loaded exactly once — subsequent `load()` calls return the existing state

### 10.3 Entry Point Format

```
"module.path.to.plugin:ClassName"
     ─────────────────────  ───────
            module           class
```

- Module path uses dots (Python dotted import syntax)
- Class name is separated by a colon
- Module must be importable from the Python path
- Class must be a concrete class (not abstract, not a Protocol)

### 10.4 Loading Rules

- Missing module → `PluginLoadError` with `entry_point` in error
- Missing class → `PluginLoadError` with `entry_point` in error
- Class is abstract or Protocol → `PluginValidationError`
- Class does not have zero-arg `__init__` → `PluginLoadError`
- Loading a plugin that is already loaded → returns existing state (no-op)
- Loading order is deterministic (alphabetical by ID)

**Known Limitation: Zero-Arg Constructor**

Plugins must have a zero-arg `__init__`. This means plugins cannot receive
configuration through constructor injection. This is a deliberate trade-off:

- **Pro:** Simple, secure (no injection of host internals), testable
- **Con:** Plugins must use alternative configuration mechanisms

Plugins that need configuration should use one of:
1. Module-level constants (simple cases)
2. Environment variables (runtime configuration)
3. A configuration file in the plugin directory (self-contained plugins)
4. Lazy initialization on first use (deferred configuration)

The Plugin Manager may extend this in the future to support optional
constructor parameters via a `configure()` lifecycle hook.

---

## 11. Plugin Unloading

### 11.1 Unloading Process

1. Look up `PluginState` by plugin ID
2. If plugin has a `shutdown()` method, call it (wrapped in isolation)
3. Remove from `PluginRegistry`
4. Remove from `CapabilityRegistry`
5. Set status to `UNLOADED`

### 11.2 Unloading Rules

- Unloading a plugin that depends on other enabled plugins → `PluginDependencyError`
- Unloading a plugin that is depended upon by other enabled plugins → `PluginDependencyError`
- Unloading a plugin that is already unloaded → no-op (idempotent)
- Plugin instances are garbage-collected after unloading
- Unloading order is reverse of loading order (for deterministic teardown)

---

## 12. Plugin Lifecycle

```
                    ┌─────────────┐
                    │  (not found)│
                    └──────┬──────┘
                           │ discover()
                           ▼
                    ┌─────────────┐
                    │ DISCOVERED  │
                    └──────┬──────┘
                           │ load()
                           ▼
              ┌────────────┴────────────┐
              │                         │
              ▼                         ▼
       ┌─────────────┐          ┌─────────────┐
       │   LOADED    │          │    ERROR    │
       └──────┬──────┘          └─────────────┘
              │ enable()
              ▼
       ┌─────────────┐
       │   ENABLED   │◄───────┐
       └──────┬──────┘        │
              │ disable()     │ enable()
              ▼               │
       ┌─────────────┐        │
       │  DISABLED   │────────┘
       └──────┬──────┘
              │ unload()
              ▼
       ┌─────────────┐
       │  UNLOADED   │
       └─────────────┘
```

### 12.1 State Transitions

| From | To | Trigger |
|---|---|---|
| — | DISCOVERED | `discover()` |
| DISCOVERED | LOADED | `load()` success |
| DISCOVERED | ERROR | `load()` failure |
| LOADED | ENABLED | `enable()` |
| LOADED | DISABLED | `disable()` |
| LOADED | UNLOADED | `unload()` |
| ENABLED | DISABLED | `disable()` |
| DISABLED | ENABLED | `enable()` |
| DISABLED | UNLOADED | `unload()` |
| ERROR | DISCOVERED | `reload()` (future) |

### 12.2 Lifecycle Hooks

Plugins may optionally implement these methods (detected via `hasattr`):

```python
class MyPlugin:
    def initialize(self) -> None:
        """Called after enable(). Optional."""

    def shutdown(self) -> None:
        """Called before unload(). Optional."""

    def health_check(self) -> dict[str, Any]:
        """Called by health(). Optional. Returns health data."""
```

- `initialize()` is called after `enable()` succeeds
- `shutdown()` is called before `unload()` processes
- `health_check()` is called by `health()` to get runtime health data
- All hooks are wrapped in isolation boundaries

---

## 13. Plugin Metadata

### 13.1 Required Fields

| Field | Type | Description |
|---|---|---|
| `id` | `str` | Unique identifier (lowercase, hyphens, e.g. `"my-plugin"`) |
| `name` | `str` | Human-readable name |
| `version` | `str` | Semver version (e.g. `"1.2.3"`) |
| `entry_point` | `str` | Dotted path to plugin class |

### 13.2 Optional Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `author` | `str` | `""` | Author name or email |
| `description` | `str` | `""` | Short description |
| `api_version` | `str` | `">=1.0.0"` | Required host API version |
| `capabilities` | `tuple[str, ...]` | `()` | Capability type strings |
| `dependencies` | `tuple[str, ...]` | `()` | Plugin IDs this plugin depends on |
| `enabled` | `bool` | `True` | Whether enabled by default |
| `min_python` | `str` | `"3.10"` | Minimum Python version |
| `license` | `str` | `""` | License identifier |
| `homepage` | `str` | `""` | Homepage URL |
| `tags` | `tuple[str, ...]` | `()` | Searchable tags |
| `metadata` | `dict[str, Any]` | `None` | Arbitrary extra metadata |

### 13.3 ID Format Rules

- Must be lowercase
- May contain letters, digits, hyphens, underscores
- Must start with a letter or underscore
- Maximum 64 characters
- Must be unique within a `PluginManager` instance

### 13.4 Version Format Rules

- Must follow semver format: `MAJOR.MINOR.PATCH`
- Each component must be a non-negative integer
- No leading zeros (e.g., `"1.02.0"` is invalid)
- Examples: `"1.0.0"`, `"0.1.0"`, `"2.3.1"`

---

## 14. Capability Registry

### 14.1 Capability Types

The Plugin Manager defines the following built-in capability types. Third-party plugins may define additional types.

```python
SUPPORTED_CAPABILITY_TYPES: tuple[str, ...] = (
    "llm_provider",        # LLM API providers (OpenAI, Ollama, Gemini, etc.)
    "tts_provider",        # Text-to-speech providers (Kokoro, Coqui, etc.)
    "renderer_provider",   # Video renderer implementations
    "validator",           # Validation rules or stages
    "exporter",            # Export format implementations
    "asset_loader",        # Asset sourcing implementations
    "template",            # Documentary template definitions
    "cli_command",         # CLI command extensions
    "timeline_provider",   # Timeline generation strategies
    "narration_provider",  # Narration generation strategies
)
```

### 14.2 Capability Lookup

```python
# Find all LLM provider plugins
llm_providers = plugin_manager.get_by_capability("llm_provider")

# Find all validator plugins
validators = plugin_manager.get_by_capability("validator")
```

### 14.3 Capability Rules

- A plugin may declare multiple capabilities
- Capability lookup returns only ENABLED plugins
- Results are sorted deterministically (by plugin ID, then version)
- Unknown capability types return an empty list (not an error)
- Capability types are case-sensitive strings

---

## 15. Dependency Resolution

### 15.1 Dependency Declaration

Plugins declare dependencies in their descriptor:

```toml
[[plugin.dependencies]]
id = "another-plugin"
version = ">=1.0.0"
```

Or simplified:

```toml
[plugin]
dependencies = ["another-plugin", "helper-plugin"]
```

### 15.2 Resolution Algorithm

1. Build a dependency graph from all discovered plugins
2. Perform topological sort (Kahn's algorithm)
3. Detect circular dependencies → raise `PluginDependencyError`
4. Check that all dependencies exist in the registry → raise `PluginDependencyError`
5. Check version compatibility for each dependency → raise `PluginCompatibilityError`
6. Return ordered list of plugin IDs (dependencies first)

### 15.3 Deterministic Order

- When multiple orderings are valid, sort alphabetically by plugin ID
- This ensures the same loading order across runs
- No randomness, no time-dependent ordering

### 15.4 Dependency Rules

- Dependencies are transitive (A depends on B depends on C → C loads first)
- Circular dependencies are detected and rejected
- Missing dependencies are detected and rejected
- Version conflicts are detected and rejected
- The Plugin Manager does NOT auto-install missing dependencies
- Dependencies are checked during `load_all()` and `enable()`

---

## 16. Version Compatibility

### 16.1 API Version Ranges

Plugins declare required host API version as a semver range:

| Range | Meaning |
|---|---|
| `">=1.0.0"` | Any version >= 1.0.0 |
| `"^1.0.0"` | Compatible with 1.x.x (>=1.0.0, <2.0.0) |
| `"~1.2.0"` | Compatible with 1.2.x (>=1.2.0, <1.3.0)` |
| `"1.0.0"` | Exactly version 1.0.0 |
| `">=1.0.0, <2.0.0"` | Range intersection |

### 16.2 Compatibility Check

1. Parse the plugin's `api_version` range
2. Parse the host's `api_version` (set in `PluginManager.__init__`)
3. Check if host version satisfies the range
4. Return `CompatibilityReport` with result

### 16.3 Compatibility Rules

- Compatibility is checked during `load()` and `check_compatibility()`
- Incompatible plugins are not loaded (raise `PluginCompatibilityError`)
- `load_all()` skips incompatible plugins with a WARNING log
- Host version defaults to `"1.0.0"` if not specified
- Version parsing uses the `packaging` library for robust semver range support

---

## 17. Plugin Validation

### 17.1 Descriptor Validation

| Rule | Severity | Check |
|---|---|---|
| `id` is non-empty | ERROR | Required field |
| `id` format is valid | ERROR | Lowercase, hyphens, letters/digits |
| `name` is non-empty | ERROR | Required field |
| `version` is valid semver | ERROR | MAJOR.MINOR.PATCH format |
| `entry_point` is non-empty | ERROR | Required field |
| `entry_point` format is valid | ERROR | `"module:ClassName"` format |
| `api_version` is valid range | ERROR | Semver range syntax |
| `capabilities` is a list | ERROR | Must be a list of strings |
| `dependencies` exist | WARNING | Checked during loading |

**Note:** The Plugin Manager does NOT validate capability type values.
It is generic and does not know which capability types are valid.
Capability type validation is deferred to consuming modules.

### 17.2 Instance Validation

| Rule | Severity | Check |
|---|---|---|
| Plugin class is concrete | ERROR | Not abstract, not Protocol |
| Plugin has zero-arg `__init__` | ERROR | Constructor signature |

**Note:** Capability protocol validation is NOT performed by the Plugin Manager.
The Plugin Manager is generic and does not import domain-specific protocol classes.
Protocol validation is deferred to the consuming module when it uses the plugin.

### 17.3 Validation Behavior

- Descriptor validation happens during discovery (before loading)
- Instance validation happens during loading (after import)
- Validation errors prevent loading but do not crash the manager
- Invalid plugins are recorded with status `ERROR` and error details

---

## 18. Security Rules

### 18.1 Isolation Boundaries

- Every plugin operation is wrapped in a try/except block
- Plugin failures never propagate beyond the PluginManager boundary
- `PluginIsolationError` wraps the original exception with `__cause__`
- One plugin's failure does not affect other plugins

### 18.2 Code Execution Limits

- Plugins are loaded via `importlib` (same Python process)
- No sandboxing in this version (future: process-level isolation)
- Plugin `__init__` is called with no arguments (no injection of host internals)
- Plugins receive only what they declare in their capability protocol

### 18.3 Access Control

- Plugins cannot access the `PluginRegistry` directly
- Plugins cannot access other plugins' instances directly
- Plugins interact with the host only through their declared capability protocol
- The Plugin Manager never passes internal state to plugins

### 18.4 Input Validation

- All plugin metadata is validated before use
- File paths are resolved to absolute paths (no path traversal)
- Entry points are validated before import
- Version ranges are parsed and validated

### 18.5 External Dependencies

| Dependency | Version | Purpose | Required? |
|---|---|---|---|
| `tomli` | `>=2.0.0` | TOML parsing for Python < 3.11 | Yes (Python < 3.11) |
| `tomllib` | stdlib | TOML parsing for Python >= 3.11 | Yes (Python >= 3.11) |
| `packaging` | `>=21.0` | Semver range parsing | Yes |

**Note:** For Python 3.11+, `tomllib` is in stdlib. For Python 3.10, `tomli` must be installed as a dependency. The `packaging` library provides robust semver range parsing. Both are lightweight, well-maintained, and widely used.

---

## 19. Configuration

### 19.1 Plugin Manager Configuration

| Key | Type | Default | Description |
|---|---|---|---|
| `plugins.enabled` | `bool` | `True` | Enable plugin system |
| `plugins.directories` | `list[str]` | `["plugins/"]` | Plugin search directories |
| `plugins.auto_discover` | `bool` | `True` | Auto-discover on init |
| `plugins.auto_load` | `bool` | `False` | Auto-load all discovered |
| `plugins.auto_enable` | `bool` | `False` | Auto-enable all loaded |
| `plugins.api_version` | `str` | `"1.0.0"` | Host API version |

### 19.2 Configuration Integration

- Plugin Manager reads configuration from `Config.plugins` if available
- Constructor parameters override configuration values
- If no configuration is provided, defaults are used

### 19.3 Required Python Dependencies

| Package | Version | Purpose |
|---|---|---|
| `tomli` | `>=2.0.0` | TOML parsing (Python < 3.11 only) |
| `packaging` | `>=21.0` | Semver range parsing |

**Note:** `tomllib` is in stdlib for Python 3.11+. The `packaging` library
provides robust semver parsing and is a lightweight, well-maintained dependency
already used by pip, setuptools, and many other Python tools.

---

## 20. Testing Strategy

### 20.1 Unit Tests

| Test File | Target Module | Focus |
|---|---|---|
| `test_plugin_models.py` | `models.py` | Dataclass construction, validation, serialization |
| `test_plugin_exceptions.py` | `exceptions.py` | Exception hierarchy, attributes |
| `test_plugin_discovery.py` | `discovery.py` | Directory scanning, descriptor parsing, edge cases |
| `test_plugin_loader.py` | `loader.py` | Module import, class instantiation, error handling |
| `test_plugin_validator.py` | `validator.py` | Metadata validation, API version checks |
| `test_plugin_registry.py` | `registry.py` | Registration, lookup, enable/disable |
| `test_capability_registry.py` | `capability_registry.py` | Capability lookup, filtering |
| `test_dependency_resolver.py` | `dependency_resolver.py` | Graph resolution, cycle detection |
| `test_plugin_manager.py` | `plugin_manager.py` | Orchestration, integration, end-to-end |

### 20.2 Integration Tests

| Test File | Focus |
|---|---|
| `test_plugin_manager_integration.py` | Full lifecycle: discover → load → enable → use → disable → unload |
| `test_plugin_dependencies_integration.py` | Multi-plugin dependency chains |
| `test_plugin_isolation_integration.py` | Plugin failure isolation |

### 20.3 Test Fixtures

- `mock_plugin_descriptor` — valid `plugin.toml` content
- `mock_plugin_class` — minimal class satisfying a capability protocol
- `mock_failing_plugin_class` — class that raises in `__init__`
- `mock_plugin_directory` — temporary directory with valid descriptors
- `mock_plugin_with_deps` — plugin declaring dependencies

### 20.4 Test Categories

- Constructor validation (config, paths, API version)
- Discovery (scanning, parsing, sorting, edge cases)
- Loading (import, instantiation, error handling, lazy loading)
- Registration (add, remove, duplicate detection)
- Enable/disable (state transitions, dependency checks)
- Dependency resolution (topological sort, cycle detection, missing deps)
- Version compatibility (range parsing, satisfaction checking)
- Capability lookup (type filtering, deterministic ordering)
- Isolation (plugin failure containment)
- Determinism (same input → same output)
- Architecture separation (no forbidden imports)

### 20.5 Test Counts (Estimated)

| Category | Estimated Tests |
|---|---|
| Models & Exceptions | 40 |
| Discovery | 30 |
| Loading | 35 |
| Validation | 25 |
| Registry | 25 |
| Capability Registry | 20 |
| Dependency Resolver | 30 |
| PluginManager Orchestration | 45 |
| Integration | 30 |
| **Total** | **~280** |

---

## 21. Architecture Rules

1. **Generic** — Plugin Manager never imports any domain-specific module (script_generator, ai_director, renderer, narration, validate, timeline, workflow, planner, cache, project_manager, cli).
2. **Protocol-Deferred** — The Plugin Manager does NOT validate capability protocols. Protocol validation is deferred to consuming modules (e.g., Script Generator validates LLMProvider satisfaction). The Plugin Manager only validates that plugin classes are concrete and have zero-arg constructors.
3. **Inversion of Control** — The manager calls plugins, never the reverse. Plugins cannot access the manager.
4. **No Singleton** — Each `PluginManager` instance is independent. No class-level state.
5. **No Global Registry** — Registry is instance-scoped. No module-level registries.
6. **No Plugin Execution During Discovery** — Discovery reads `plugin.toml` files only. No imports, no instantiation.
7. **Lazy Loading** — Plugins are loaded on demand, not all at once.
8. **Deterministic Order** — All operations produce deterministic results (sorted by ID, then version).
9. **Isolation** — Plugin failures are caught and wrapped. One plugin cannot crash the manager.
10. **Immutable Metadata** — `PluginMetadata` is a frozen dataclass. `PluginState` is mutable (lifecycle state changes).
11. **Test-Verified Boundaries** — Architecture rules are enforced via automated tests (AST parsing, import checking).
12. **No Retry Logic** — Plugin loading has no retries. Failed loads are recorded and reported.
13. **No Logging in Core** — Logging is deferred to a cross-cutting concern.

---

## 22. Performance Requirements

| Metric | Target | Notes |
|---|---|---|
| Discovery (100 plugins) | < 50ms | Filesystem scan + TOML parse |
| Load single plugin | < 100ms | Import + instantiation |
| Load all (50 plugins) | < 5s | Sequential, deterministic |
| Dependency resolution | < 10ms | Graph algorithms |
| Capability lookup | < 1ms | Dict-based lookup |
| Memory per plugin | < 5MB | Excluding plugin's own memory |
| Total manager overhead | < 50MB | For 100 loaded plugins |

---

## 23. Milestones

### Milestone 1: Public API & Models ✅ (Planned)

**Deliverables:**
- `models.py` — All dataclasses (PluginMetadata, PluginState, PluginCapability, PluginHealthReport, CompatibilityReport, enums)
- `exceptions.py` — Exception hierarchy (6 classes)
- `__init__.py` — Module exports, `__all__`
- `test_plugin_models.py` — Model tests
- `test_plugin_exceptions.py` — Exception tests

**Acceptance criteria:**
- All models are frozen dataclasses
- All models support `to_dict()` / `from_dict()` round-trip
- Exception hierarchy is correct
- `__all__` exports are complete and importable
- No forbidden imports

### Milestone 2: Discovery & Validation ✅ (Planned)

**Deliverables:**
- `descriptor.py` — `PluginDescriptor` protocol, descriptor loading
- `discovery.py` — `PluginDiscovery` class
- `validator.py` — `PluginValidator` class
- `test_plugin_discovery.py` — Discovery tests
- `test_plugin_validator.py` — Validation tests

**Acceptance criteria:**
- Discovers `plugin.toml` files in configured directories
- Parses TOML into `PluginMetadata`
- Validates required fields, version format, entry point format
- Skips invalid descriptors with warnings
- Deterministic ordering (sorted by ID, then version)
- No plugin modules imported during discovery

### Milestone 3: Loading & Registry ✅ (Planned)

**Deliverables:**
- `loader.py` — `PluginLoader` class
- `registry.py` — `PluginRegistry` class
- `capability_registry.py` — `CapabilityRegistry` class
- `test_plugin_loader.py` — Loading tests
- `test_plugin_registry.py` — Registry tests
- `test_capability_registry.py` — Capability tests

**Acceptance criteria:**
- Loads plugins via `importlib` from entry point strings
- Validates plugin class is concrete and has zero-arg `__init__`
- Registry stores `PluginState` with status tracking
- Enable/disable state management
- Capability-based lookup returns only enabled plugins
- Deterministic ordering in all lookups
- Plugin isolation (failures wrapped in `PluginIsolationError`)

### Milestone 4: Dependencies & Versioning ✅ (Planned)

**Deliverables:**
- `dependency_resolver.py` — `PluginDependencyResolver` class
- Version compatibility checking in `PluginValidator`
- `test_dependency_resolver.py` — Dependency tests
- Integration tests for multi-plugin scenarios

**Acceptance criteria:**
- Topological sort with deterministic tie-breaking
- Circular dependency detection
- Missing dependency detection
- Semver range parsing and satisfaction checking
- `PluginCompatibilityError` for incompatible plugins
- `load_all()` skips incompatible plugins gracefully

### Milestone 5: Orchestration & Production Readiness ✅ (Planned)

**Deliverables:**
- `plugin_manager.py` — `PluginManager` orchestration class
- `test_plugin_manager.py` — Orchestration tests
- `test_plugin_manager_integration.py` — Integration tests
- Architecture boundary tests (AST-based import checking)
- Performance benchmarks

**Acceptance criteria:**
- Full lifecycle: discover → load → enable → use → disable → unload
- `initialize()` and `shutdown()` methods
- Health reporting via `health()` and `health_all()`
- All architecture rules enforced via tests
- All performance targets met
- All 280+ tests passing

---

## 24. Future Extensions

1. **Hot-Reloading** — Reload plugins without restarting the application
2. **Process-Level Sandboxing** — Run plugins in separate processes for isolation
3. **Remote Plugin Loading** — Load plugins from URLs or package registries
4. **Plugin Configuration UI** — Browser-based plugin management interface
5. **Plugin Marketplace** — Discover and install plugins from a central repository
6. **Auto-Update** — Automatically update plugins to latest compatible version
7. **Plugin Analytics** — Track plugin usage, performance, error rates
8. **Plugin Dependencies Auto-Install** — Auto-install missing dependencies via pip
9. **Async Plugin Loading** — Non-blocking plugin loading with progress callbacks
10. **Plugin Composition** — Allow plugins to declare conflicting capabilities with priority
11. **Plugin Templates** — Scaffold new plugins from templates
12. **Plugin Testing Utilities** — Built-in test helpers for plugin authors

---

## 25. Predefined Hook Points

While the Plugin Manager itself does not manage hook points, the following hook points are defined by the consuming modules (Workflow Engine, etc.):

| Hook Point | Fires | Context |
|---|---|---|
| `before_pipeline` | Before any stage runs | Config, topic |
| `after_script_generation` | After script is generated | ScriptGenerationResult |
| `after_scene_planning` | After scenes are planned | StoryPlanningResult |
| `after_timeline_generation` | After timeline is generated | GenerationResult |
| `after_asset_selection` | After assets are resolved | Asset list |
| `after_narration` | After narration is generated | NarrationResult |
| `before_render` | Before rendering starts | Final AITL |
| `after_render` | After MP4 is produced | Output path, render report |
| `on_error` | On pipeline error | Error details, stage |

These hook points are defined by the Workflow Engine, not the Plugin Manager. The Plugin Manager only provides the plugin loading and capability infrastructure.

---

## 26. Example Plugin Authoring

### 26.1 Plugin Descriptor (`plugin.toml`)

```toml
[plugin]
id = "custom-ollama"
name = "Custom Ollama Provider"
version = "1.0.0"
author = "Plugin Author"
description = "A custom Ollama provider with retry logic"
api_version = ">=1.0.0"
entry_point = "custom_ollama:CustomOllamaProvider"
enabled = true

[plugin.capabilities]
types = ["llm_provider"]

[[plugin.dependencies]]
id = "base-ollama"
version = ">=1.0.0"
```

### 26.2 Plugin Implementation (`custom_ollama.py`)

```python
"""Custom Ollama provider plugin.

Plugins must have a zero-arg __init__. Configuration is loaded
from environment variables or a config file in the plugin directory.
"""

import os
from docshort.script_generator.llm_provider import LLMProvider


class CustomOllamaProvider:
    """A custom Ollama provider with retry logic."""

    def __init__(self) -> None:
        """Zero-arg constructor required by Plugin Manager.

        Configuration is loaded from environment variables.
        """
        self._base_url = os.environ.get(
            "OLLAMA_BASE_URL", "http://localhost:11434"
        )
        self._model = os.environ.get("OLLAMA_MODEL", "llama3")

    def generate(self, prompt: str) -> str:
        """Generate a response from Ollama."""
        # Custom implementation with retry logic
        ...

    def initialize(self) -> None:
        """Called after enable(). Optional lifecycle hook."""
        # Connect to Ollama server, verify availability
        ...

    def shutdown(self) -> None:
        """Called before unload(). Optional lifecycle hook."""
        # Close connections
        ...

    def health_check(self) -> dict:
        """Called by health(). Optional health reporting."""
        return {"status": "ok", "server": self._base_url}
```

### 26.3 Plugin Registration (by consumer)

```python
from docshort.plugins import PluginManager

# Initialize plugin manager
manager = PluginManager(plugin_dirs=["./plugins"])

# Discover plugins
plugins = manager.discover()

# Load and enable a specific plugin
state = manager.load("custom-ollama")
manager.enable("custom-ollama")

# Get the plugin instance
state = manager.get("custom-ollama")
provider = state.instance  # CustomOllamaProvider instance

# Use via capability lookup
providers = manager.get_by_capability("llm_provider")
for state in providers:
    result = state.instance.generate("Write a script...")
```

---

*End of specification.*
