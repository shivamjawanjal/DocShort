"""Plugin Manager exception hierarchy.

All exceptions inherit from ``PluginManagerError``, following the
same hierarchy pattern established in other DocShort modules
(Project Manager, Asset Manager, Renderer, Validator, etc.).

Exception tree::

    PluginManagerError
    ├── PluginValidationError       # Invalid plugin metadata or descriptor
    ├── PluginRegistrationError     # Registration failures (duplicate, etc.)
    ├── PluginLoadError             # Module import or instantiation failure
    ├── PluginStateError            # Invalid state transition or access
    ├── PluginDependencyError       # Dependency resolution failure
    ├── PluginCompatibilityError    # API version incompatibility
    └── PluginIsolationError        # Plugin failure caught by isolation boundary

Exception Rules:

1. All errors are ``PluginManagerError`` subtypes -- catchable by
   ``except PluginManagerError:``.
2. Every exception includes a human-readable ``message`` and an
   optional ``plugin_id`` identifier.
3. Plugin isolation errors wrap the original exception as ``__cause__``.
4. No silent failures -- every error produces an exception.
5. Plugin failures never propagate beyond the PluginManager boundary.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class PluginManagerError(Exception):
    """Base exception for all Plugin Manager errors.

    Catchable by: ``except PluginManagerError:`` or ``except Exception:``.

    Attributes:
        message:   Human-readable error description.
        plugin_id: Optional plugin identifier where the error occurred.

    """

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            plugin_id: Optional plugin identifier.

        """
        self.plugin_id = plugin_id
        super().__init__(message)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class PluginValidationError(PluginManagerError):
    """Invalid plugin metadata or descriptor.

    Raised when:

        - Required fields are missing or empty.
        - Field values are outside valid ranges.
        - Identifier format is invalid.
        - Version string is not valid semver.

    Attributes:
        message:   Human-readable error description.
        plugin_id: Optional plugin identifier.
        field:     Optional name of the offending field.

    """

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        field: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the validation error.
            plugin_id: Optional plugin identifier.
            field: Optional name of the offending field.

        """
        self.field = field
        super().__init__(message, plugin_id=plugin_id)


# ---------------------------------------------------------------------------
# Registration errors
# ---------------------------------------------------------------------------


class PluginRegistrationError(PluginManagerError):
    """Plugin registration failure.

    Raised when:

        - A plugin with the same ID is already registered.
        - Registration conditions are not met.

    Attributes:
        message:   Human-readable error description.
        plugin_id: Optional plugin identifier.

    """


# ---------------------------------------------------------------------------
# Load errors
# ---------------------------------------------------------------------------


class PluginLoadError(PluginManagerError):
    """Plugin module import or instantiation failure.

    Raised when:

        - A module cannot be imported.
        - A class cannot be found in the module.
        - The plugin class cannot be instantiated.

    Attributes:
        message:      Human-readable error description.
        plugin_id:    Optional plugin identifier.
        entry_point:  Optional entry point string that failed.

    """

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        entry_point: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the load error.
            plugin_id: Optional plugin identifier.
            entry_point: Optional entry point string that failed.

        """
        self.entry_point = entry_point
        super().__init__(message, plugin_id=plugin_id)


# ---------------------------------------------------------------------------
# State errors
# ---------------------------------------------------------------------------


class PluginStateError(PluginManagerError):
    """Invalid state transition or state access.

    Raised when:

        - A requested state transition is not allowed.
        - Plugin state is inconsistent.
        - An operation requires a different plugin state.

    Attributes:
        message:       Human-readable error description.
        plugin_id:     Optional plugin identifier.
        current_state: Optional current state description.
        target_state:  Optional target state description.

    """

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        current_state: str | None = None,
        target_state: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the state error.
            plugin_id: Optional plugin identifier.
            current_state: Optional current state description.
            target_state: Optional target state description.

        """
        self.current_state = current_state
        self.target_state = target_state
        super().__init__(message, plugin_id=plugin_id)


# ---------------------------------------------------------------------------
# Dependency errors
# ---------------------------------------------------------------------------


class PluginDependencyError(PluginManagerError):
    """Dependency resolution failure.

    Raised when:

        - A required dependency is missing.
        - Circular dependencies are detected.
        - Dependency version constraints are not satisfied.

    Attributes:
        message:   Human-readable error description.
        plugin_id: Optional plugin identifier.
        dependency: Optional dependency plugin ID that caused the error.

    """

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        dependency: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the dependency error.
            plugin_id: Optional plugin identifier.
            dependency: Optional dependency plugin ID.

        """
        self.dependency = dependency
        super().__init__(message, plugin_id=plugin_id)


# ---------------------------------------------------------------------------
# Compatibility errors
# ---------------------------------------------------------------------------


class PluginCompatibilityError(PluginManagerError):
    """Plugin API version is incompatible with host.

    Raised when:

        - The plugin's ``api_version`` range does not include the
          host's API version.
        - Version parsing fails.

    Attributes:
        message:   Human-readable error description.
        plugin_id: Optional plugin identifier.
        required:  The required API version range string.
        actual:    The host API version string.

    """

    def __init__(
        self,
        message: str,
        plugin_id: str | None = None,
        required: str = "",
        actual: str = "",
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the compatibility error.
            plugin_id: Optional plugin identifier.
            required: The required API version range.
            actual: The host API version.

        """
        self.required = required
        self.actual = actual
        super().__init__(message, plugin_id=plugin_id)


# ---------------------------------------------------------------------------
# Isolation errors
# ---------------------------------------------------------------------------


class PluginIsolationError(PluginManagerError):
    """Plugin failure caught by isolation boundary.

    Wraps the original plugin exception as ``__cause__`` so the
    full traceback is preserved.

    Raised when:

        - A plugin's ``initialize()``, ``shutdown()``, or
          ``health_check()`` raises an unexpected exception.
        - A plugin's ``__init__()`` raises (beyond zero-arg check).

    Attributes:
        message:   Human-readable error description.
        plugin_id: Optional plugin identifier.

    """
