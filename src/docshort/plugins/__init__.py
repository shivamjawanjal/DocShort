"""Plugin Manager -- generic, domain-agnostic plugin infrastructure.

The ``docshort.plugins`` module provides the foundation for plugin
management in the DocShort platform.  It discovers, validates, loads,
registers, and manages plugins that extend platform capabilities.

Architecture::

    PluginManager
    ├── PluginRegistry     (instance-scoped storage)
    ├── PluginDiscovery    (filesystem scanning)
    ├── PluginLoader       (importlib-based loading)
    └── PluginValidator    (structural validation)

    Plugin Manager is generic.  It never imports any domain-specific
    module (script_generator, ai_director, renderer, narration,
    validate, timeline, workflow, planner, cache, project_manager,
    cli).

Usage::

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

    # Convenience functions
    from docshort.plugins import validate_plugin_metadata
    validate_plugin_metadata(metadata)

Module Layout::

    plugins/
    ├── __init__.py         # Module exports, __all__
    ├── exceptions.py       # Exception hierarchy
    ├── models.py           # Public data models
    ├── validator.py        # Structural validation functions
    ├── registry.py         # PluginRegistry class
    ├── discovery.py        # PluginDiscovery class
    ├── loader.py           # PluginLoader class
    └── manager.py          # PluginManager orchestration class

Public API:

    - ``PluginManager``                -- orchestration class
    - ``PluginRegistry``               -- instance-scoped storage
    - ``PluginDiscovery``              -- filesystem scanning
    - ``PluginLoader``                 -- importlib-based loading
    - ``PluginMetadata``               -- static plugin metadata
    - ``PluginCapability``             -- capability declaration
    - ``PluginDescriptor``             -- raw descriptor data
    - ``PluginRegistration``           -- registration record
    - ``PluginState``                  -- mutable lifecycle state
    - ``PluginStatistics``             -- aggregate statistics
    - ``PluginHealthReport``           -- plugin health information
    - ``CompatibilityReport``          -- API version compatibility
    - ``PluginStatus``                 -- lifecycle status enum
    - ``PluginCapabilityType``         -- capability type enum
    - ``validate_plugin_metadata()``   -- metadata validation
    - ``validate_plugin_descriptor()`` -- descriptor validation
    - ``validate_plugin_registration()`` -- registration validation
    - ``PLUGIN_DESCRIPTOR_FILE``       -- canonical descriptor filename

    - ``PluginManagerError``           -- base exception
    - ``PluginValidationError``        -- validation failure
    - ``PluginRegistrationError``      -- registration failure
    - ``PluginLoadError``              -- load failure
    - ``PluginStateError``             -- state transition error
"""

from docshort.plugins.capability_registry import CapabilityRegistry
from docshort.plugins.dependency_resolver import PluginDependencyResolver
from docshort.plugins.discovery import PLUGIN_DESCRIPTOR_FILE, PluginDiscovery
from docshort.plugins.exceptions import (
    PluginCompatibilityError,
    PluginDependencyError,
    PluginIsolationError,
    PluginLoadError,
    PluginManagerError,
    PluginRegistrationError,
    PluginStateError,
    PluginValidationError,
)
from docshort.plugins.loader import PluginLoader
from docshort.plugins.manager import PluginManager
from docshort.plugins.models import (
    CompatibilityReport,
    PluginCapability,
    PluginCapabilityType,
    PluginDescriptor,
    PluginHealthReport,
    PluginMetadata,
    PluginRegistration,
    PluginState,
    PluginStatistics,
    PluginStatus,
)
from docshort.plugins.registry import PluginRegistry
from docshort.plugins.validator import (
    validate_plugin_descriptor,
    validate_plugin_metadata,
    validate_plugin_registration,
)

__all__: list[str] = [  # noqa: RUF022
    "CapabilityRegistry",
    "CompatibilityReport",
    "PLUGIN_DESCRIPTOR_FILE",
    "PluginCapability",
    "PluginCapabilityType",
    "PluginCompatibilityError",
    "PluginDependencyError",
    "PluginDependencyResolver",
    "PluginDescriptor",
    "PluginDiscovery",
    "PluginHealthReport",
    "PluginIsolationError",
    "PluginLoadError",
    "PluginLoader",
    "PluginManager",
    "PluginManagerError",
    "PluginMetadata",
    "PluginRegistration",
    "PluginRegistrationError",
    "PluginRegistry",
    "PluginState",
    "PluginStateError",
    "PluginStatistics",
    "PluginStatus",
    "PluginValidationError",
    "validate_plugin_descriptor",
    "validate_plugin_metadata",
    "validate_plugin_registration",
]
