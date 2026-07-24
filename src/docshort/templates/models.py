"""Template Manager data models and constants.

This module defines all public data models for the Template Manager:

    - 5 enums: TemplateType, TemplateSource, TemplateStatus,
      TemplateVisibility, CompatibilityLevel
    - 8 frozen dataclasses: TemplateMetadata, Template,
      TemplateSummary, TemplateCollection, TemplateSearchQuery,
      TemplateSearchResult, TemplateValidationResult,
      TemplateValidationIssue
    - 1 mutable dataclass: TemplateState (internal lifecycle state)
    - Module-level constants

All dataclasses (except TemplateState) are frozen — immutable after
construction.  All mutable fields use ``field(default_factory=...)``.

Deterministic serialization is provided via ``to_dict()`` /
``from_dict()`` with sorted keys.

Architecture rules:

    - No domain-specific imports.
    - No I/O.
    - No global mutable state.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

# ============================================================================
# Constants
# ============================================================================

TEMPLATE_FILE_EXTENSIONS: tuple[str, ...] = (".yaml", ".yml", ".json")

TEMPLATE_SCHEMA_VERSION: str = "1.0.0"

TEMPLATE_MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024

PRESETS_DIR_NAME: str = "presets"

DEFAULT_TEMPLATE_DIRS: tuple[str, ...] = ("templates/",)

DEFAULT_USER_TEMPLATE_DIR: str = "~/.docshort/templates/"

BUILTIN_TEMPLATE_IDS: tuple[str, ...] = (
    "documentary-project",
    "educational-project",
    "cinematic-project",
    "documentary-script",
    "educational-script",
    "documentary-scene",
    "educational-scene",
    "default-timeline",
    "cinematic-timeline",
    "default-narration",
    "cinematic-renderer",
    "youtube-export",
    "vimeo-export",
)

REQUIRED_METADATA_KEYS: tuple[str, ...] = (
    "id",
    "name",
    "version",
    "template_type",
)

CONTENT_STRUCTURE_BY_TYPE: dict[str, tuple[str, ...]] = {
    "project": (
        "default_tone",
        "scene_count_min",
        "scene_count_max",
        "target_duration_seconds",
        "structure",
    ),
    "script": ("scene_count", "narration_style", "pacing", "scene_structure"),
    "scene": ("tracks",),
    "timeline": ("tick_rate", "track_kinds", "segment_types"),
    "narration": ("voice", "pace"),
    "renderer": ("resolution", "fps", "video_codec", "audio_codec"),
    "export": ("format", "resolution", "fps", "video_codec", "audio_codec"),
}

ContentStructureByType = CONTENT_STRUCTURE_BY_TYPE

VALIDATION_RULE_PREFIX: str = "TV"


# ============================================================================
# Enums
# ============================================================================


class TemplateType(str, Enum):  # noqa: UP042
    """Type of template."""

    PROJECT = "project"
    """Project-level template: overall structure, scene count, tone defaults."""

    SCRIPT = "script"
    """Script template: scene structure, narration style, duration patterns."""

    SCENE = "scene"
    """Scene template: track layout, transition defaults, effect presets."""

    TIMELINE = "timeline"
    """Timeline template: track configuration, segment types, timing rules."""

    NARRATION = "narration"
    """Narration template: voice settings, pace, emphasis rules."""

    RENDERER = "renderer"
    """Renderer preset: resolution, codec, quality, frame rate."""

    EXPORT = "export"
    """Export preset: output format, bitrate, metadata embedding."""


class TemplateSource(str, Enum):  # noqa: UP042
    """Origin of a template."""

    BUILTIN = "builtin"
    """Shipped with DocShort (presets/ directory)."""

    USER = "user"
    """User-provided (user template directory)."""

    IMPORTED = "imported"
    """Imported via import_template() / import_file()."""

    PROGRAMMATIC = "programmatic"
    """Registered via register_template() in code."""

    PLUGIN = "plugin"
    """Registered by a plugin (future extension)."""


class TemplateStatus(str, Enum):  # noqa: UP042
    """Lifecycle status of a template."""

    ACTIVE = "active"
    """Template is available for use."""

    DEPRECATED = "deprecated"
    """Template is still available but not recommended."""

    DRAFT = "draft"
    """Template is under development, not recommended for production."""

    ARCHIVED = "archived"
    """Template is no longer maintained."""


class TemplateVisibility(str, Enum):  # noqa: UP042
    """Visibility level of a template."""

    PUBLIC = "public"
    """Visible to all consumers and included in search results."""

    PRIVATE = "private"
    """Visible only to the registering module; excluded from search."""

    INTERNAL = "internal"
    """Used for testing or internal purposes only."""


class CompatibilityLevel(str, Enum):  # noqa: UP042
    """Compatibility level between template versions."""

    FULL = "full"
    """Fully compatible — drop-in replacement."""

    PARTIAL = "partial"
    """Partially compatible — may require adjustment."""

    BREAKING = "breaking"
    """Breaking changes — not compatible with previous version."""


# ============================================================================
# Frozen dataclasses
# ============================================================================


def _sorted_dict(d: dict[str, Any]) -> dict[str, Any]:
    """Return a new dict with keys sorted alphabetically (recursive)."""
    result: dict[str, Any] = {}
    for key in sorted(d):
        value = d[key]
        if isinstance(value, dict):
            result[key] = _sorted_dict(value)
        elif isinstance(value, list):
            result[key] = [_sorted_dict(item) if isinstance(item, dict) else item for item in value]
        else:
            result[key] = value
    return result


def _deep_copy_dict(d: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of a dict."""
    return copy.deepcopy(d)


@dataclass(frozen=True)
class TemplateMetadata:
    """Static metadata for a template.

    Loaded during discovery or construction.  Never changes after creation.

    Attributes:
        id:             Unique template identifier
                        (e.g. ``"documentary-project-v1"``).
        name:           Human-readable name
                        (e.g. ``"Documentary Project Template"``).
        version:        Template version (semver, e.g. ``"1.0.0"``).
        template_type:  The type of template (project, script, scene, etc.).
        author:         Template author name or email.
        description:    Short description of the template.
        schema_version: Required template schema version (semver range).
        tags:           Searchable tags for the template.
        source:         Origin of the template.
        status:         Lifecycle status.
        visibility:     Visibility level.
        compatibility:  Compatibility level with previous version.
        dependencies:   IDs of templates this template depends on.
        target_version: Target DocShort version this template is
                        designed for.
        license:        License identifier.
        homepage:       Homepage URL.
        created_at:     ISO-8601 creation timestamp.
        updated_at:     ISO-8601 last update timestamp.
        metadata:       Arbitrary extra metadata.

    """

    id: str = field()
    name: str = field()
    version: str = field()
    template_type: TemplateType = TemplateType.PROJECT
    author: str = ""
    description: str = ""
    schema_version: str = ">=1.0.0"
    tags: tuple[str, ...] = field(default_factory=tuple)
    source: TemplateSource = TemplateSource.USER
    status: TemplateStatus = TemplateStatus.ACTIVE
    visibility: TemplateVisibility = TemplateVisibility.PUBLIC
    compatibility: CompatibilityLevel = CompatibilityLevel.FULL
    dependencies: tuple[str, ...] = field(default_factory=tuple)
    target_version: str = ""
    license: str = ""
    homepage: str = ""
    created_at: str = ""
    updated_at: str = ""
    extra_metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate required metadata fields are non-empty."""
        if not self.id:
            raise ValueError("TemplateMetadata.id must be non-empty.")
        if not self.name:
            raise ValueError("TemplateMetadata.name must be non-empty.")
        if not self.version:
            raise ValueError("TemplateMetadata.version must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "template_type": self.template_type.value,
            "author": self.author,
            "description": self.description,
            "schema_version": self.schema_version,
            "tags": list(self.tags),
            "source": self.source.value,
            "status": self.status.value,
            "visibility": self.visibility.value,
            "compatibility": self.compatibility.value,
            "dependencies": list(self.dependencies),
            "target_version": self.target_version,
            "license": self.license,
            "homepage": self.homepage,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if self.extra_metadata is not None:
            d["metadata"] = _sorted_dict(self.extra_metadata)
        return _sorted_dict(d)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateMetadata:
        """Deserialize from dictionary."""
        tags_raw = data.get("tags", ())
        deps_raw = data.get("dependencies", ())
        tags = tuple(tags_raw) if isinstance(tags_raw, list) else tags_raw
        deps = tuple(deps_raw) if isinstance(deps_raw, list) else deps_raw
        extra = data.get("metadata")
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            template_type=TemplateType(str(data.get("template_type", "project"))),
            author=str(data.get("author", "")),
            description=str(data.get("description", "")),
            schema_version=str(data.get("schema_version", ">=1.0.0")),
            tags=tags,
            source=TemplateSource(str(data.get("source", "user"))),
            status=TemplateStatus(str(data.get("status", "active"))),
            visibility=TemplateVisibility(str(data.get("visibility", "public"))),
            compatibility=CompatibilityLevel(str(data.get("compatibility", "full"))),
            dependencies=deps,
            target_version=str(data.get("target_version", "")),
            license=str(data.get("license", "")),
            homepage=str(data.get("homepage", "")),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            extra_metadata=_deep_copy_dict(extra) if isinstance(extra, dict) else extra,
        )


@dataclass(frozen=True)
class Template:
    """A complete template with metadata and content.

    The template is the primary data unit returned by the Template Manager.
    It contains structured metadata and an opaque content dict that
    consuming modules interpret according to their domain.

    The Template Manager never interprets or executes the content.
    It only validates that the content is a non-empty dict.

    Attributes:
        metadata:   The immutable template metadata.
        content:    The template content as a dict.  Structure depends
                    on the ``template_type``.  Consuming modules are
                    responsible for interpreting content.
        variables:  Optional variable definitions for template
                    parameterization.
        examples:   Optional example data showing how to use the template.

    """

    metadata: TemplateMetadata = field()
    content: dict[str, Any] = field(default_factory=dict)
    variables: dict[str, Any] | None = None
    examples: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate content is a non-empty dict."""
        if not self.content:
            raise ValueError("Template.content must be a non-empty dict.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""
        d: dict[str, Any] = {
            "metadata": self.metadata.to_dict(),
            "content": _sorted_dict(_deep_copy_dict(self.content)),
        }
        if self.variables is not None:
            d["variables"] = _sorted_dict(_deep_copy_dict(self.variables))
        if self.examples is not None:
            d["examples"] = _sorted_dict(_deep_copy_dict(self.examples))
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Template:
        """Deserialize from dictionary."""
        meta_raw = data.get("metadata", {})
        content_raw = data.get("content", {})
        variables_raw = data.get("variables")
        examples_raw = data.get("examples")
        return cls(
            metadata=TemplateMetadata.from_dict(meta_raw),
            content=_deep_copy_dict(content_raw) if isinstance(content_raw, dict) else {},
            variables=_deep_copy_dict(variables_raw) if isinstance(variables_raw, dict) else None,
            examples=_deep_copy_dict(examples_raw) if isinstance(examples_raw, dict) else None,
        )

    @property
    def id(self) -> str:
        """Shortcut for ``metadata.id``."""
        return self.metadata.id

    @property
    def name(self) -> str:
        """Shortcut for ``metadata.name``."""
        return self.metadata.name

    @property
    def version(self) -> str:
        """Shortcut for ``metadata.version``."""
        return self.metadata.version

    @property
    def template_type(self) -> TemplateType:
        """Shortcut for ``metadata.template_type``."""
        return self.metadata.template_type


@dataclass(frozen=True)
class TemplateSummary:
    """Lightweight template summary for listing and search results.

    Contains only metadata fields needed for display and selection.
    The full Template is retrieved via ``get_template()``.

    Attributes:
        id:             The template identifier.
        name:           Human-readable name.
        version:        Template version.
        template_type:  The type of template.
        author:         Template author.
        description:    Short description.
        tags:           Searchable tags.
        source:         Template origin.
        status:         Lifecycle status.
        visibility:     Visibility level.

    """

    id: str = field()
    name: str = field()
    version: str = field()
    template_type: TemplateType = TemplateType.PROJECT
    author: str = ""
    description: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    source: TemplateSource = TemplateSource.USER
    status: TemplateStatus = TemplateStatus.ACTIVE
    visibility: TemplateVisibility = TemplateVisibility.PUBLIC

    def __post_init__(self) -> None:
        """Validate required summary fields are non-empty."""
        if not self.id:
            raise ValueError("TemplateSummary.id must be non-empty.")
        if not self.name:
            raise ValueError("TemplateSummary.name must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "template_type": self.template_type.value,
            "author": self.author,
            "description": self.description,
            "tags": list(self.tags),
            "source": self.source.value,
            "status": self.status.value,
            "visibility": self.visibility.value,
        }
        return _sorted_dict(d)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateSummary:
        """Deserialize from dictionary."""
        tags_raw = data.get("tags", ())
        tags = tuple(tags_raw) if isinstance(tags_raw, list) else tags_raw
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            template_type=TemplateType(str(data.get("template_type", "project"))),
            author=str(data.get("author", "")),
            description=str(data.get("description", "")),
            tags=tags,
            source=TemplateSource(str(data.get("source", "user"))),
            status=TemplateStatus(str(data.get("status", "active"))),
            visibility=TemplateVisibility(str(data.get("visibility", "public"))),
        )


@dataclass(frozen=True)
class TemplateCollection:
    """A named collection of templates.

    Groups related templates together (e.g., a ``"documentary"`` collection
    might include a project template, script template, scene template,
    and renderer preset).

    Attributes:
        id:             Unique collection identifier.
        name:           Human-readable collection name.
        description:    Short description.
        template_ids:   Ordered tuple of template IDs in this collection.
        tags:           Searchable tags.
        author:         Collection author.
        version:        Collection version (semver).

    """

    id: str = field()
    name: str = field()
    description: str = ""
    template_ids: tuple[str, ...] = field(default_factory=tuple)
    tags: tuple[str, ...] = field(default_factory=tuple)
    author: str = ""
    version: str = "1.0.0"

    def __post_init__(self) -> None:
        """Validate required collection fields are non-empty."""
        if not self.id:
            raise ValueError("TemplateCollection.id must be non-empty.")
        if not self.name:
            raise ValueError("TemplateCollection.name must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "template_ids": list(self.template_ids),
            "tags": list(self.tags),
            "author": self.author,
            "version": self.version,
        }
        return _sorted_dict(d)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateCollection:
        """Deserialize from dictionary."""
        ids_raw = data.get("template_ids", ())
        tags_raw = data.get("tags", ())
        ids = tuple(ids_raw) if isinstance(ids_raw, list) else ids_raw
        tags = tuple(tags_raw) if isinstance(tags_raw, list) else tags_raw
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            description=str(data.get("description", "")),
            template_ids=ids,
            tags=tags,
            author=str(data.get("author", "")),
            version=str(data.get("version", "1.0.0")),
        )


@dataclass(frozen=True)
class TemplateSearchQuery:
    """A structured search query for templates.

    Attributes:
        text:           Free text to search across name, description,
                        tags, author.
        template_type:  Filter by template type (optional).
        source:         Filter by source (optional).
        tags:           Filter by tags — all must match (optional).
        status:         Filter by status (optional).
        visibility:     Filter by visibility (optional).
        min_version:    Minimum version filter (optional, semver).
        max_version:    Maximum version filter (optional, semver).
        limit:          Maximum results to return (0 = unlimited).
        offset:         Pagination offset.

    """

    text: str = ""
    template_type: TemplateType | None = None
    source: TemplateSource | None = None
    tags: tuple[str, ...] | None = None
    status: TemplateStatus | None = None
    visibility: TemplateVisibility | None = None
    min_version: str | None = None
    max_version: str | None = None
    limit: int = 0
    offset: int = 0


@dataclass(frozen=True)
class TemplateSearchResult:
    """Result of a template search.

    Attributes:
        templates:      Matching templates as summaries.
        total_count:    Total number of matches (before pagination).
        query:          The original search query (for traceability).
        execution_ms:   Search execution time in milliseconds.

    """

    templates: tuple[TemplateSummary, ...] = field(default_factory=tuple)
    total_count: int = 0
    query: TemplateSearchQuery | None = None
    execution_ms: float = 0.0


@dataclass(frozen=True)
class TemplateValidationResult:
    """Result of template validation.

    Attributes:
        valid:          True if no ERROR or CRITICAL issues.
        template_id:    The template ID that was validated (if applicable).
        issues:         All validation issues found.
        checked_fields: Number of fields validated.
        execution_ms:   Validation time in milliseconds.

    """

    valid: bool = True
    template_id: str = ""
    issues: tuple[TemplateValidationIssue, ...] = ()
    checked_fields: int = 0
    execution_ms: float = 0.0


@dataclass(frozen=True)
class TemplateValidationIssue:
    """A single template validation finding.

    Attributes:
        code:           Unique rule code (e.g. ``"TV-001"``).
        severity:       ``"error"``, ``"warning"``, or ``"info"``.
        field:          The field path where the issue was found.
        message:        Human-readable description of the issue.
        recommendation: Optional suggested fix.

    """

    code: str = field()
    message: str = field()
    severity: str = "error"
    field: str = ""
    recommendation: str | None = None

    def __post_init__(self) -> None:
        """Validate required issue fields are non-empty."""
        if not self.code:
            raise ValueError("TemplateValidationIssue.code must be non-empty.")
        if not self.message:
            raise ValueError("TemplateValidationIssue.message must be non-empty.")
        if self.severity not in ("error", "warning", "info"):
            raise ValueError(
                f"TemplateValidationIssue.severity must be one of "
                f"'error', 'warning', 'info'. Got: {self.severity!r}"
            )


# ============================================================================
# Mutable dataclass (internal lifecycle state)
# ============================================================================


@dataclass
class TemplateState:
    """Mutable state of a registered template.

    Wraps immutable Template with mutable registration state.
    The TemplateManager owns all TemplateState instances.

    NOTE: TemplateState is intentionally NOT frozen.  Its fields
    (source, source_path, load_time_ms, error_message) must change
    during the template lifecycle.  Only Template and TemplateMetadata
    are immutable.

    Attributes:
        template:        The immutable template.
        source:          How the template was registered.
        source_path:     Filesystem path (if loaded from disk).
        load_time_ms:    Time taken to load the template (or 0.0).
        error_message:   Error message if loading/validation failed.
        error_traceback: Traceback string if loading failed.

    """

    template: Template = field()
    source: TemplateSource = TemplateSource.USER
    source_path: str | None = None
    load_time_ms: float = 0.0
    error_message: str = ""
    error_traceback: str = ""
