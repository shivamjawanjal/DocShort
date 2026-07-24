"""Plugin Manager validation functions.

Structural validation of plugin metadata, descriptors, and
registration records.  Validation is purely structural -- it does
NOT validate capability protocols, plugin behaviour, plugin
execution, or plugin dependencies.

Validation scope:

    - Required fields (non-empty)
    - Identifier format (lowercase, hyphens, letters/digits)
    - Version string (semver format)
    - Entry point format (``"module:ClassName"``)
    - Metadata structure
    - Registration structure

Architecture:

    Plugin Manager owns validation.  It never imports any
    domain-specific module.
"""

from __future__ import annotations

import re

from docshort.plugins.exceptions import PluginValidationError
from docshort.plugins.models import (
    PluginDescriptor,
    PluginMetadata,
    PluginRegistration,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_ENTRY_POINT_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_.]*:[A-Z][a-zA-Z0-9_]*$")


# ---------------------------------------------------------------------------
# Metadata validation
# ---------------------------------------------------------------------------


def validate_plugin_metadata(metadata: PluginMetadata) -> None:
    """Validate a ``PluginMetadata`` instance structurally.

    Checks required fields, identifier format, version format,
    and entry point format.  Does NOT validate capability types
    or dependencies.

    Args:
        metadata: The metadata to validate.

    Raises:
        PluginValidationError: If any structural rule is violated.

    """
    # Required fields
    if not metadata.id:
        raise PluginValidationError(
            "PluginMetadata.id must be non-empty.",
            field="id",
        )
    if not metadata.name:
        raise PluginValidationError(
            "PluginMetadata.name must be non-empty.",
            plugin_id=metadata.id,
            field="name",
        )
    if not metadata.version:
        raise PluginValidationError(
            "PluginMetadata.version must be non-empty.",
            plugin_id=metadata.id,
            field="version",
        )
    if not metadata.entry_point:
        raise PluginValidationError(
            "PluginMetadata.entry_point must be non-empty.",
            plugin_id=metadata.id,
            field="entry_point",
        )

    # Identifier format
    if not _ID_PATTERN.match(metadata.id):
        raise PluginValidationError(
            f"Plugin ID '{metadata.id}' is not valid. "
            "Must be lowercase, start with a letter, and contain only "
            "letters, digits, hyphens, and underscores (max 64 chars).",
            plugin_id=metadata.id,
            field="id",
        )

    # Version format
    if not _VERSION_PATTERN.match(metadata.version):
        raise PluginValidationError(
            f"Plugin version '{metadata.version}' is not valid semver. "
            "Must be in MAJOR.MINOR.PATCH format.",
            plugin_id=metadata.id,
            field="version",
        )

    # Entry point format
    if not _ENTRY_POINT_PATTERN.match(metadata.entry_point):
        raise PluginValidationError(
            f"Entry point '{metadata.entry_point}' is not valid. "
            'Must be in "module.path:ClassName" format.',
            plugin_id=metadata.id,
            field="entry_point",
        )


# ---------------------------------------------------------------------------
# Descriptor validation
# ---------------------------------------------------------------------------


def validate_plugin_descriptor(descriptor: PluginDescriptor) -> None:
    """Validate a ``PluginDescriptor`` structurally.

    Constructs metadata from the descriptor without triggering
    dataclass-level ``__post_init__`` checks, then runs the full
    structural validation on the resulting metadata.

    Args:
        descriptor: The descriptor to validate.

    Raises:
        PluginValidationError: If any structural rule is violated.

    """
    # Build metadata bypassing __post_init__ so the validator can
    # inspect potentially invalid fields and produce proper
    # PluginValidationError instances instead of raw ValueError.
    meta = object.__new__(PluginMetadata)
    object.__setattr__(meta, "id", descriptor.plugin_id)
    object.__setattr__(meta, "name", descriptor.name)
    object.__setattr__(meta, "version", descriptor.version)
    object.__setattr__(meta, "entry_point", descriptor.entry_point)
    object.__setattr__(meta, "author", descriptor.author)
    object.__setattr__(meta, "description", descriptor.description)
    object.__setattr__(meta, "api_version", descriptor.api_version)
    object.__setattr__(meta, "capabilities", descriptor.capabilities)
    object.__setattr__(meta, "dependencies", descriptor.dependencies)
    object.__setattr__(meta, "enabled", descriptor.enabled)
    object.__setattr__(meta, "min_python", descriptor.min_python)
    object.__setattr__(meta, "license", descriptor.license)
    object.__setattr__(meta, "homepage", descriptor.homepage)
    object.__setattr__(meta, "tags", descriptor.tags)
    object.__setattr__(meta, "metadata", descriptor.extra_metadata)
    validate_plugin_metadata(meta)


# ---------------------------------------------------------------------------
# Registration validation
# ---------------------------------------------------------------------------


def validate_plugin_registration(registration: PluginRegistration) -> None:
    """Validate a ``PluginRegistration`` structurally.

    Ensures the registration record has valid metadata and a
    consistent status.

    Args:
        registration: The registration to validate.

    Raises:
        PluginValidationError: If any structural rule is violated.

    """
    validate_plugin_registration_metadata(registration.metadata)

    # Status consistency
    if registration.error_message and registration.status.value not in (
        "error",
        "unloaded",
    ):
        raise PluginValidationError(
            f"Registration has error_message but status is '{registration.status.value}'. "
            "Expected 'error' or 'unloaded' status.",
            plugin_id=registration.metadata.id,
            field="status",
        )


def validate_plugin_registration_metadata(metadata: PluginMetadata) -> None:
    """Validate metadata within a registration record.

    Delegates to ``validate_plugin_metadata``.

    Args:
        metadata: The metadata to validate.

    Raises:
        PluginValidationError: If any structural rule is violated.

    """
    validate_plugin_metadata(metadata)
