"""Plugin Loader -- import plugin modules via importlib.

``PluginLoader`` handles the lifecycle of importing plugin modules,
instantiating plugin classes, and managing lifecycle state transitions.
It uses Python's ``importlib`` for module loading and validates that
plugin classes are concrete (not abstract, not Protocol) and have a
zero-arg ``__init__``.

Responsibilities:

    - Import plugin modules via ``importlib``
    - Instantiate plugin classes (zero-arg constructor)
    - Validate plugin classes (concrete, zero-arg __init__)
    - Manage lifecycle state transitions (DISCOVERED→LOADED→ENABLED/etc.)
    - Track load time via ``time.perf_counter()``
    - Wrap plugin operations in isolation boundaries

Architecture:

    Plugin Loader NEVER:
    - imports any domain-specific module
    - validates capability protocols (deferred to consuming modules)
    - resolves dependencies
    - performs dependency injection

    Plugin Loader uses:
    - importlib for module loading
    - time.perf_counter() for load timing
    - hasattr() for optional lifecycle hook detection

Example::

    from docshort.plugins.loader import PluginLoader
    from docshort.plugins.models import PluginMetadata

    loader = PluginLoader()
    metadata = PluginMetadata(
        id="my-plugin",
        name="My Plugin",
        version="1.0.0",
        entry_point="my_module:MyPlugin",
    )
    state = loader.load(metadata)
    assert state.status == PluginStatus.LOADED
"""

from __future__ import annotations

import contextlib
import importlib
import inspect
import sys
import time
import traceback
from typing import Any

from docshort.plugins.exceptions import (
    PluginLoadError,
    PluginStateError,
)
from docshort.plugins.models import (
    PluginMetadata,
    PluginState,
    PluginStatus,
)

# ---------------------------------------------------------------------------
# Valid state transitions
# ---------------------------------------------------------------------------

_VALID_TRANSITIONS: dict[PluginStatus, set[PluginStatus]] = {
    PluginStatus.DISCOVERED: {PluginStatus.LOADED, PluginStatus.ERROR},
    PluginStatus.LOADED: {PluginStatus.ENABLED, PluginStatus.DISABLED, PluginStatus.UNLOADED},
    PluginStatus.ENABLED: {PluginStatus.DISABLED, PluginStatus.UNLOADED},
    PluginStatus.DISABLED: {PluginStatus.ENABLED, PluginStatus.UNLOADED},
    PluginStatus.ERROR: {PluginStatus.DISCOVERED},
    PluginStatus.UNLOADED: set(),
}


def _validate_transition(
    current: PluginStatus,
    target: PluginStatus,
    plugin_id: str,
) -> None:
    """Validate that a state transition is allowed.

    Args:
        current: Current plugin status.
        target: Desired target status.
        plugin_id: The plugin identifier (for error messages).

    Raises:
        PluginStateError: If the transition is not allowed.

    """
    allowed = _VALID_TRANSITIONS.get(current, set())
    if target not in allowed:
        allowed_values = ", ".join(s.value for s in sorted(allowed, key=lambda s: s.value))
        raise PluginStateError(
            f"Cannot transition from '{current.value}' to '{target.value}' "
            f"for plugin '{plugin_id}'. "
            f"Allowed transitions from '{current.value}': [{allowed_values}].",
            plugin_id=plugin_id,
            current_state=current.value,
            target_state=target.value,
        )


# ---------------------------------------------------------------------------
# Entry point parsing
# ---------------------------------------------------------------------------


def _parse_entry_point(entry_point: str) -> tuple[str, str]:
    """Parse an entry point string into module path and class name.

    Args:
        entry_point: Dotted entry point string (e.g. ``"my.module:MyClass"``).

    Returns:
        A tuple of ``(module_path, class_name)``.

    Raises:
        PluginLoadError: If the entry point format is invalid.

    """
    if ":" not in entry_point:
        raise PluginLoadError(
            f"Invalid entry point format '{entry_point}'. Must be \"module.path:ClassName\".",
            entry_point=entry_point,
        )
    parts = entry_point.split(":", 1)
    module_path = parts[0].strip()
    class_name = parts[1].strip()

    if not module_path:
        raise PluginLoadError(
            f"Empty module path in entry point '{entry_point}'.",
            entry_point=entry_point,
        )
    if not class_name:
        raise PluginLoadError(
            f"Empty class name in entry point '{entry_point}'.",
            entry_point=entry_point,
        )
    return module_path, class_name


# ---------------------------------------------------------------------------
# Plugin class validation
# ---------------------------------------------------------------------------


def _validate_plugin_class(
    cls: type,
    entry_point: str,
    plugin_id: str,
) -> None:
    """Validate that a plugin class is concrete and has a zero-arg __init__.

    Checks:
        - Class is not abstract (no ABCMeta)
        - Class is not a Protocol
        - Class has a __init__ method
        - __init__ accepts no required arguments (besides self)

    Args:
        cls: The plugin class to validate.
        entry_point: The entry point string (for error messages).
        plugin_id: The plugin identifier (for error messages).

    Raises:
        PluginLoadError: If the class is invalid.
        PluginStateError: If the class is not concrete.

    """
    # Check for abstract class
    if inspect.isabstract(cls):
        raise PluginStateError(
            f"Plugin class in '{entry_point}' is abstract.",
            plugin_id=plugin_id,
        )

    # Check for Protocol via _is_protocol (more reliable than isinstance)
    if getattr(cls, "_is_protocol", False):
        raise PluginStateError(
            f"Plugin class in '{entry_point}' is a Protocol.",
            plugin_id=plugin_id,
        )

    # Check __init__ signature
    try:
        sig = inspect.signature(cls)
    except (ValueError, TypeError) as exc:
        raise PluginLoadError(
            f"Cannot inspect plugin class signature in '{entry_point}': {exc}",
            plugin_id=plugin_id,
            entry_point=entry_point,
        ) from exc

    # Count required parameters (exclude self)
    params = list(sig.parameters.values())
    required_params = [
        p
        for p in params
        if p.name != "self"
        and p.default is inspect.Parameter.empty
        and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
    ]

    if required_params:
        param_names = [p.name for p in required_params]
        raise PluginLoadError(
            f"Plugin class in '{entry_point}' requires constructor arguments: "
            f"{', '.join(param_names)}. Plugins must have a zero-arg __init__.",
            plugin_id=plugin_id,
            entry_point=entry_point,
        )


# ---------------------------------------------------------------------------
# PluginLoader
# ---------------------------------------------------------------------------


class PluginLoader:
    """Import plugin modules via importlib and manage lifecycle.

    Each ``PluginLoader`` instance is stateless and can be reused.
    Loading is idempotent -- loading an already-loaded plugin returns
    the existing state.

    The loader validates that plugin classes are concrete and have
    a zero-arg constructor.  Capability protocol validation is
    intentionally NOT performed (deferred to consuming modules).

    Example::

        loader = PluginLoader()
        state = loader.load(metadata)
        loader.enable(state)
        assert state.status == PluginStatus.ENABLED
        loader.disable(state)
        assert state.status == PluginStatus.DISABLED
        loader.unload(state)
        assert state.status == PluginStatus.UNLOADED

    """

    def load(self, metadata: PluginMetadata) -> PluginState:
        """Load a plugin by importing its module and instantiating its class.

        The plugin transitions from DISCOVERED to LOADED on success,
        or to ERROR on failure.  Loading an already-loaded plugin
        returns the existing state (no-op).

        Args:
            metadata: The plugin metadata with a valid ``entry_point``.

        Returns:
            A ``PluginState`` with status LOADED (or ERROR).

        Raises:
            PluginStateError: If the plugin is not in DISCOVERED state
                and not already LOADED.

        """
        # If already loaded, return the existing state
        if hasattr(self, "_states") and metadata.id in self._states:
            existing = self._states[metadata.id]
            if existing.status in (PluginStatus.LOADED, PluginStatus.ENABLED):
                return existing

        # Create initial state
        state = PluginState(
            metadata=metadata,
            status=PluginStatus.DISCOVERED,
        )

        try:
            self._load_plugin(state)
        except Exception:
            state.status = PluginStatus.ERROR
            state.error_message = str(sys.exc_info()[1])
            state.error_traceback = traceback.format_exc()
            state.enabled = False

        # Track loaded states
        if not hasattr(self, "_states"):
            self._states: dict[str, PluginState] = {}
        self._states[metadata.id] = state

        return state

    def load_all(self, metadata_list: list[PluginMetadata]) -> list[PluginState]:
        """Load all plugins in deterministic order.

        Plugins are loaded in the order provided (expected to be
        sorted by ``(plugin_id, version)``).  Each plugin is loaded
        exactly once.

        Args:
            metadata_list: List of plugin metadata objects.

        Returns:
            List of ``PluginState`` objects.

        """
        return [self.load(m) for m in metadata_list]

    def unload(self, state: PluginState) -> None:
        """Unload a plugin by calling its shutdown hook and cleaning up.

        Transitions the plugin to UNLOADED status.  If the plugin has
        a ``shutdown()`` method, it is called first (wrapped in
        isolation).

        Args:
            state: The plugin state to unload.

        Raises:
            PluginStateError: If the plugin cannot be unloaded.

        """
        if state.status == PluginStatus.UNLOADED:
            return  # Already unloaded -- idempotent

        _validate_transition(state.status, PluginStatus.UNLOADED, state.metadata.id)

        # Call shutdown hook if present (wrapped in isolation)
        if state.instance is not None and hasattr(state.instance, "shutdown"):
            with contextlib.suppress(Exception):
                # Isolation: shutdown failure does not prevent unload
                state.instance.shutdown()

        state.status = PluginStatus.UNLOADED
        state.instance = None

        # Remove from tracked states
        if hasattr(self, "_states"):
            self._states.pop(state.metadata.id, None)

    def enable(self, state: PluginState) -> None:
        """Enable a loaded plugin.

        Transitions from LOADED or DISABLED to ENABLED.  Calls the
        plugin's ``initialize()`` hook if present (wrapped in
        isolation).

        Args:
            state: The plugin state to enable.

        Raises:
            PluginStateError: If the plugin cannot be enabled.

        """
        _validate_transition(state.status, PluginStatus.ENABLED, state.metadata.id)

        # Call initialize hook if present (wrapped in isolation)
        if state.instance is not None and hasattr(state.instance, "initialize"):
            try:
                state.instance.initialize()
            except Exception:
                # Isolation: initialize failure prevents enable
                state.status = PluginStatus.ERROR
                state.error_message = str(sys.exc_info()[1])
                state.error_traceback = traceback.format_exc()
                return

        state.status = PluginStatus.ENABLED
        state.enabled = True

    def disable(self, state: PluginState) -> None:
        """Disable a loaded plugin.

        Transitions from ENABLED or LOADED to DISABLED.

        Args:
            state: The plugin state to disable.

        Raises:
            PluginStateError: If the plugin cannot be disabled.

        """
        _validate_transition(state.status, PluginStatus.DISABLED, state.metadata.id)
        state.status = PluginStatus.DISABLED
        state.enabled = False

    def _load_plugin(self, state: PluginState) -> None:
        """Perform the actual plugin loading (import + instantiation).

        This method performs the core loading steps:
        1. Parse entry point
        2. Import module
        3. Resolve class
        4. Validate class
        5. Instantiate class
        6. Record load time

        Args:
            state: The plugin state (modified in-place).

        Raises:
            PluginLoadError: If any loading step fails.
            PluginStateError: If the plugin class is invalid.

        """
        metadata = state.metadata
        start_time = time.perf_counter()

        # Step 1: Parse entry point
        module_path, class_name = _parse_entry_point(metadata.entry_point)

        # Step 2: Import module
        try:
            module = importlib.import_module(module_path)
        except ImportError as exc:
            raise PluginLoadError(
                f"Cannot import module '{module_path}' for plugin '{metadata.id}': {exc}",
                plugin_id=metadata.id,
                entry_point=metadata.entry_point,
            ) from exc

        # Step 3: Resolve class
        cls = getattr(module, class_name, None)
        if cls is None:
            raise PluginLoadError(
                f"Class '{class_name}' not found in module '{module_path}' "
                f"for plugin '{metadata.id}'.",
                plugin_id=metadata.id,
                entry_point=metadata.entry_point,
            )

        # Step 4: Validate class
        _validate_plugin_class(cls, metadata.entry_point, metadata.id)

        # Step 5: Instantiate class
        try:
            instance = cls()
        except Exception as exc:
            raise PluginLoadError(
                f"Cannot instantiate plugin class '{class_name}' for plugin '{metadata.id}': {exc}",
                plugin_id=metadata.id,
                entry_point=metadata.entry_point,
            ) from exc

        # Step 6: Record load time and update state
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        state.instance = instance
        state.load_time_ms = elapsed_ms
        state.status = PluginStatus.LOADED

    def health_check(self, state: PluginState) -> dict[str, Any]:
        """Get health information for a plugin.

        If the plugin implements ``health_check()``, calls it
        (wrapped in isolation) and merges the result.

        Args:
            state: The plugin state.

        Returns:
            A dict with health information.

        """
        result: dict[str, Any] = {
            "plugin_id": state.metadata.id,
            "status": state.status.value,
            "healthy": state.status in (PluginStatus.LOADED, PluginStatus.ENABLED),
            "load_time_ms": state.load_time_ms,
            "error_message": state.error_message,
            "capabilities": list(state.metadata.capabilities),
        }

        # Call plugin's health_check if present (wrapped in isolation)
        if state.instance is not None and hasattr(state.instance, "health_check"):
            try:
                plugin_health = state.instance.health_check()
                if isinstance(plugin_health, dict):
                    result["plugin_health"] = plugin_health
            except Exception:
                result["healthy"] = False
                result["health_check_error"] = str(sys.exc_info()[1])

        return result
