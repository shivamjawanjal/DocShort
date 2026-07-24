# TASK-016: Template Manager — Engineering Specification

**Status:** READY  
**Date:** 2026-07-22  
**Author:** Platform Engineer  
**Version:** 1.0

---

## 1. Executive Summary

The Template Manager is the domain-agnostic template infrastructure for DocShort AI. It discovers, validates, loads, registers, imports, exports, versions, and manages reusable templates consumed throughout the pipeline — project templates, script templates, scene templates, timeline templates, narration templates, renderer presets, and export presets. The Template Manager never knows what a template does at runtime. It only knows that a template declares structured metadata and content, can be serialized to and from YAML/JSON, and can be discovered from filesystem directories or registered programmatically.

Templates are purely structured data. The Template Manager never executes templates, never modifies projects, never generates AI content, never renders media, and never invokes workflows. It provides frozen template objects that consuming modules (Script Generator, Scene Planner, Timeline Generator, AI Director, Renderer, CLI) interpret according to their own domain logic. This separation ensures the Template Manager remains completely independent from AI providers, rendering, workflow execution, plugins, and caching.

Each `TemplateManager` instance is self-contained, stateless, deterministic, and testable in isolation. There is no singleton, no global registry, and no mutable shared state. All returned template data is deep-copied to prevent mutation leakage. Templates discovered from the filesystem are loaded on demand and validated against a schema before registration.

**Module:** `docshort.templates`  
**Source path:** `src/docshort/templates/`  
**Language:** Python 3.10+  
**Layer:** Orchestration (Layer 2)  
**Dependencies:** Configuration (Layer 1) only

---

## 2. Responsibilities

### 2.1 In Scope

- Discover templates from filesystem paths by scanning for YAML/JSON template files
- Validate template metadata and content (required fields, version format, schema version)
- Load template data from disk into frozen model instances
- Register templates in an instance-scoped registry (in-memory)
- Provide template lookup by ID, type, source, and tags
- Search templates by text query across name, description, tags, and author
- Filter templates by type, source, status, visibility, tags, version, and compatibility
- Import templates from YAML/JSON bytes or files
- Export templates to YAML/JSON bytes or files
- Version templates with semver and track compatibility levels
- Provide built-in presets shipped with DocShort
- Support user templates stored in user-configurable directories
- Support programmatic template registration (for testing and plugin use)
- Unregister templates from the in-memory registry
- Refresh the registry from filesystem sources
- Produce deterministic, serializable, immutable output models
- Deep-copy all returned template data to prevent mutation

### 2.2 Not in Scope

- Template execution or rendering logic (consumers interpret template data)
- Project modification (templates are data, not actions)
- AI generation from templates (handled by Script Generator, AI Director)
- Workflow orchestration (handled by WorkflowEngine)
- Rendering or media processing (handled by Renderer, FFmpeg Engine)
- Plugin loading or hook management (handled by PluginManager)
- Template inheritance or composition (future extension)
- Template marketplace or distribution (future extension)
- Template hot-reloading (future extension)
- Logging (deferred to a cross-cutting concern)
- Caching of templates (deferred to a cross-cutting concern)

---

## 3. Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     TemplateManager                              │
│  (orchestration — owns TemplateRegistry + TemplateSearchEngine)  │
└──────────────────────────┬──────────────────────────────────────┘
                           │
            ┌──────────────┼──────────────┐
            │              │              │
            ▼              ▼              ▼
    ┌──────────────┐ ┌──────────┐ ┌──────────────┐
    │  Template    │ │ Template │ │  Template    │
    │  Discovery   │ │ Loader   │ │  Validator   │
    │ (scan dirs)  │ │ (YAML/   │ │ (metadata +  │
    │              │ │  JSON)   │ │  content)    │
    └──────┬───────┘ └────┬─────┘ └──────┬───────┘
           │              │              │
           ▼              ▼              ▼
    ┌──────────────────────────────────────────────┐
    │              TemplateRegistry                  │
    │  id → TemplateState (template, source, status)│
    └──────────────────────┬───────────────────────┘
                           │
                           ▼
    ┌──────────────────────────────────────────────┐
    │           TemplateSearchEngine                │
    │  query → list[TemplateSummary]                │
    └──────────────────────────────────────────────┘
```

### 3.1 Separation of Concerns

| Component | Responsibility | Knows About |
|---|---|---|
| `TemplateManager` | Orchestration, public API | All internal components |
| `TemplateDiscovery` | Scan filesystem for template files | Filesystem, YAML/JSON format |
| `TemplateLoader` | Parse YAML/JSON into template models | yaml, json, models |
| `TemplateValidator` | Validate metadata and content structure | Schema rules, models |
| `TemplateRegistry` | Store and retrieve template states | TemplateState, TemplateMetadata |
| `TemplateSearchEngine` | Text search and filtering | Models, search query syntax |

### 3.2 Import Rules

The `templates` module has strict import boundaries:

**ALLOWED imports:**
- `docshort.config` (Configuration for template directories)
- `docshort.templates.*` (internal modules)
- Standard library: `yaml`, `json`, `copy`, `dataclasses`, `enum`, `pathlib`, `typing`, `re`, `hashlib`, `time`

**FORBIDDEN imports (architecture enforced via tests):**
- `docshort.script_generator`
- `docshort.ai_director`
- `docshort.renderer`
- `docshort.narration`
- `docshort.validate`
- `docshort.timeline_generator`
- `docshort.timeline_engine`
- `docshort.workflow`
- `docshort.planner`
- `docshort.cache`
- `docshort.project_manager`
- `docshort.cli`
- `docshort.plugins`
- Any LLM SDK (`openai`, `anthropic`, `google`, `httpx`)
- Any rendering library (`PIL`, `numpy`, `opencv`)
- Any subprocess module (`ffmpeg`, `subprocess`)

The Template Manager is generic. It must never import any domain-specific module.

---

## 4. Module Layout

```
src/docshort/templates/
├── __init__.py                 # Module exports, __all__
├── models.py                   # TemplateMetadata, Template, TemplateSummary,
│                               #   TemplateCollection, enums, frozen dataclasses
├── exceptions.py               # Exception hierarchy
├── validator.py                # TemplateValidator — metadata + content validation
├── discovery.py                # TemplateDiscovery — scan filesystem
├── loader.py                   # TemplateLoader — YAML/JSON parsing
├── registry.py                 # TemplateRegistry — instance-scoped storage
├── search_engine.py            # TemplateSearchEngine — text search + filtering
├── import_export.py            # TemplateImportExport — import/export logic
├── template_manager.py         # TemplateManager — orchestration class
└── presets/                    # Built-in template presets (YAML files)
    ├── __init__.py
    ├── documentary_project.yaml
    ├── educational_project.yaml
    ├── cinematic_project.yaml
    ├── documentary_script.yaml
    ├── educational_script.yaml
    ├── documentary_scene.yaml
    ├── educational_scene.yaml
    ├── default_timeline.yaml
    ├── cinematic_timeline.yaml
    ├── default_narration.yaml
    ├── cinematic_renderer.yaml
    ├── youtube_export.yaml
    └── vimeo_export.yaml
```

---

## 5. Public API

```python
# ---------------------------------------------------------------------------
# Core orchestration class
# ---------------------------------------------------------------------------

class TemplateManager:
    """Generic template management system.

    Discovers, validates, loads, registers, imports, exports,
    and manages reusable templates.
    Each instance is self-contained with its own registry.
    No singletons. No global state.
    """

    def __init__(
        self,
        config: Config | None = None,
        template_dirs: list[str | Path] | None = None,
        schema_version: str = "1.0.0",
    ) -> None:
        """Initialize the Template Manager.

        Args:
            config: Optional Config instance. If provided, template_dirs
                defaults to config.templates.directories.
            template_dirs: Explicit template directories to scan. Overrides
                config.
            schema_version: The template schema version for compatibility
                checking (semver format).

        Raises:
            TemplateValidationError: If schema_version is not valid semver.
        """

    # -- Discovery --

    def discover(self) -> list[TemplateMetadata]:
        """Discover all templates in configured directories.

        Scans template directories for YAML/JSON template files.
        Does NOT load full template content. Returns metadata only.

        Returns:
            List of discovered TemplateMetadata, sorted deterministically
            (by ID, then version).
        """

    def discover_from(self, path: str | Path) -> list[TemplateMetadata]:
        """Discover templates from a specific directory.

        Args:
            path: Directory to scan for template files.

        Returns:
            List of discovered TemplateMetadata.
        """

    # -- Listing --

    def list_templates(self) -> list[TemplateSummary]:
        """List all registered templates as summaries.

        Returns:
            List of TemplateSummary for all templates in the registry,
            sorted deterministically.
        """

    def list_by_type(self, template_type: TemplateType) -> list[TemplateSummary]:
        """List templates filtered by type.

        Args:
            template_type: The template type to filter by.

        Returns:
            List of matching TemplateSummary, sorted deterministically.
        """

    # -- Lookup --

    def get_template(self, template_id: str) -> Template:
        """Get a full template by ID.

        Returns a deep copy to prevent mutation of registry state.

        Args:
            template_id: The unique template identifier.

        Returns:
            A deep copy of the full Template.

        Raises:
            TemplateNotFoundError: If template_id is not registered.
        """

    def get_metadata(self, template_id: str) -> TemplateMetadata:
        """Get metadata for a template by ID.

        Args:
            template_id: The unique template identifier.

        Returns:
            The TemplateMetadata for the template.

        Raises:
            TemplateNotFoundError: If template_id is not registered.
        """

    # -- Registration --

    def register_template(self, template: Template) -> None:
        """Register a template in the in-memory registry.

        The template is validated before registration. Its metadata
        is extracted and stored alongside the full template data.

        Args:
            template: The template to register.

        Raises:
            TemplateValidationError: If the template fails validation.
            TemplateDuplicateError: If a template with the same ID
                is already registered.
        """

    def unregister_template(self, template_id: str) -> None:
        """Unregister a template by ID.

        Removes the template from the registry. Built-in presets
        can be unregistered.

        Args:
            template_id: The unique template identifier.

        Raises:
            TemplateNotFoundError: If template_id is not registered.
        """

    # -- Validation --

    def validate_template(self, template: Template) -> TemplateValidationResult:
        """Validate a template without registering it.

        Args:
            template: The template to validate.

        Returns:
            A TemplateValidationResult indicating pass/fail and issues.
        """

    def validate_file(self, path: str | Path) -> TemplateValidationResult:
        """Validate a template file without registering it.

        Args:
            path: Path to a YAML or JSON template file.

        Returns:
            A TemplateValidationResult.

        Raises:
            TemplateIOError: If the file cannot be read or parsed.
        """

    # -- Import / Export --

    def import_template(self, data: bytes, format: str = "yaml") -> Template:
        """Import a template from raw bytes.

        Parses the data, validates the template, and registers it.

        Args:
            data: Raw YAML or JSON bytes.
            format: Format string: "yaml" or "json".

        Returns:
            The imported and registered Template.

        Raises:
            TemplateImportError: If parsing fails.
            TemplateValidationError: If validation fails.
            TemplateDuplicateError: If a template with the same ID
                is already registered.
        """

    def import_file(self, path: str | Path) -> Template:
        """Import a template from a file.

        Reads the file, detects format from extension, parses,
        validates, and registers the template.

        Args:
            path: Path to a YAML or JSON template file.

        Returns:
            The imported and registered Template.

        Raises:
            TemplateIOError: If the file cannot be read.
            TemplateImportError: If parsing fails.
            TemplateValidationError: If validation fails.
            TemplateDuplicateError: If duplicate ID.
        """

    def export_template(
        self,
        template_id: str,
        format: str = "yaml",
    ) -> bytes:
        """Export a template as raw bytes.

        Args:
            template_id: The unique template identifier.
            format: Format string: "yaml" or "json".

        Returns:
            The template serialized as bytes.

        Raises:
            TemplateNotFoundError: If template_id is not registered.
        """

    def export_file(
        self,
        template_id: str,
        path: str | Path,
        format: str | None = None,
    ) -> None:
        """Export a template to a file.

        Format is auto-detected from file extension if not specified.

        Args:
            template_id: The unique template identifier.
            path: Output file path.
            format: Optional format override ("yaml" or "json").

        Raises:
            TemplateNotFoundError: If template_id is not registered.
            TemplateIOError: If the file cannot be written.
        """

    # -- Search --

    def search(self, query: TemplateSearchQuery) -> TemplateSearchResult:
        """Search templates by text query and filters.

        Args:
            query: The search query with text and filters.

        Returns:
            A TemplateSearchResult with matching templates.
        """

    def search_text(self, text: str) -> TemplateSearchResult:
        """Search templates by free text across name, description,
        tags, and author.

        Args:
            text: The search text.

        Returns:
            A TemplateSearchResult with matching templates.
        """

    def filter(
        self,
        template_type: TemplateType | None = None,
        source: TemplateSource | None = None,
        tags: tuple[str, ...] | None = None,
        min_version: str | None = None,
        max_version: str | None = None,
        visibility: TemplateVisibility | None = None,
    ) -> list[TemplateSummary]:
        """Filter templates by criteria.

        Args:
            template_type: Filter by template type.
            source: Filter by source (builtin, user, imported).
            tags: Filter by tags (all tags must match).
            min_version: Minimum version (inclusive, semver).
            max_version: Maximum version (inclusive, semver).
            visibility: Filter by visibility.

        Returns:
            List of matching TemplateSummary, sorted deterministically.
        """

    # -- Lifecycle --

    def refresh(self) -> list[TemplateMetadata]:
        """Refresh the registry from filesystem sources.

        Re-discovers templates from configured directories and
        re-registers any new or updated templates. Existing
        templates not found on disk remain in the registry.

        Returns:
            List of newly discovered TemplateMetadata.
        """

    def clear(self) -> None:
        """Clear all templates from the in-memory registry.

        Built-in presets are removed. Call discover() or
        register_template() to repopulate.
        """

    def count(self) -> int:
        """Return the number of registered templates."""

    def has(self, template_id: str) -> bool:
        """Check if a template is registered."""

    @property
    def template_dirs(self) -> tuple[Path, ...]:
        """The configured template directories (read-only)."""
```

### 5.1 Package Exports (`__all__`)

```python
__all__: list[str] = [
    # Core class
    "TemplateManager",
    # Models
    "Template",
    "TemplateMetadata",
    "TemplateSummary",
    "TemplateCollection",
    "TemplateSearchQuery",
    "TemplateSearchResult",
    "TemplateValidationResult",
    "TemplateValidationIssue",
    # Enums
    "TemplateType",
    "TemplateSource",
    "TemplateStatus",
    "TemplateVisibility",
    "CompatibilityLevel",
    # Exceptions
    "TemplateError",
    "TemplateNotFoundError",
    "TemplateValidationError",
    "TemplateDuplicateError",
    "TemplateImportError",
    "TemplateExportError",
    "TemplateIOError",
    "TemplateCompatibilityError",
    # Constants
    "TEMPLATE_FILE_EXTENSIONS",
    "TEMPLATE_SCHEMA_VERSION",
    "BUILTIN_TEMPLATE_IDS",
]
```

---

## 6. Data Models

### 6.1 Enums

```python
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
```

### 6.2 Data Models

```python
@dataclass(frozen=True)
class TemplateMetadata:
    """Static metadata for a template.

    Loaded during discovery or construction. Never changes after creation.

    Attributes:
        id:             Unique template identifier (e.g. "documentary-project-v1").
        name:           Human-readable name (e.g. "Documentary Project Template").
        version:        Template version (semver, e.g. "1.0.0").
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
        target_version: Target DocShort version this template is designed for.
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
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("TemplateMetadata.id must be non-empty.")
        if not self.name:
            raise ValueError("TemplateMetadata.name must be non-empty.")
        if not self.version:
            raise ValueError("TemplateMetadata.version must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateMetadata:
        """Deserialize from dictionary."""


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
        content:    The template content as a dict. Structure depends
                    on the template_type. Consuming modules are
                    responsible for interpreting content.
        variables:  Optional variable definitions for template
                    parameterization. Keys are variable names,
                    values are default values.
        examples:   Optional example data showing how to use the template.
    """
    metadata: TemplateMetadata = field()
    content: dict[str, Any] = field(default_factory=dict)
    variables: dict[str, Any] | None = None
    examples: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if not self.content:
            raise ValueError(
                "Template.content must be a non-empty dict."
            )

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Template:
        """Deserialize from dictionary."""

    @property
    def id(self) -> str:
        """Shortcut for metadata.id."""

    @property
    def name(self) -> str:
        """Shortcut for metadata.name."""

    @property
    def version(self) -> str:
        """Shortcut for metadata.version."""

    @property
    def template_type(self) -> TemplateType:
        """Shortcut for metadata.template_type."""


@dataclass(frozen=True)
class TemplateSummary:
    """Lightweight template summary for listing and search results.

    Contains only metadata fields needed for display and selection.
    The full Template is retrieved via get_template().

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
        if not self.id:
            raise ValueError("TemplateSummary.id must be non-empty.")
        if not self.name:
            raise ValueError("TemplateSummary.name must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateSummary:
        """Deserialize from dictionary."""


@dataclass(frozen=True)
class TemplateCollection:
    """A named collection of templates.

    Groups related templates together (e.g., a "documentary" collection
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
        if not self.id:
            raise ValueError("TemplateCollection.id must be non-empty.")
        if not self.name:
            raise ValueError("TemplateCollection.name must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        """Deterministic serialization (sorted keys)."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateCollection:
        """Deserialize from dictionary."""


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
        code:           Unique rule code (e.g. "TV-001").
        severity:       "error", "warning", or "info".
        field:          The field path where the issue was found.
        message:        Human-readable description of the issue.
        recommendation: Optional suggested fix.
    """
    code: str = field()
    severity: str = "error"
    field: str = ""
    message: str = field()
    recommendation: str | None = None

    def __post_init__(self) -> None:
        if not self.code:
            raise ValueError(
                "TemplateValidationIssue.code must be non-empty."
            )
        if not self.message:
            raise ValueError(
                "TemplateValidationIssue.message must be non-empty."
            )
        if self.severity not in ("error", "warning", "info"):
            raise ValueError(
                f"TemplateValidationIssue.severity must be one of "
                f"'error', 'warning', 'info'. Got: {self.severity!r}"
            )


@dataclass
class TemplateState:
    """Mutable state of a registered template.

    Wraps immutable Template with mutable registration state.
    The TemplateManager owns all TemplateState instances.

    NOTE: TemplateState is intentionally NOT frozen. Its fields
    (status, source_path, load_time_ms, error_message) must change
    during the template lifecycle. Only Template and TemplateMetadata
    are immutable.

    Attributes:
        template:       The immutable template.
        source:         How the template was registered.
        source_path:    Filesystem path (if loaded from disk).
        load_time_ms:   Time taken to load the template (or 0.0).
        error_message:  Error message if loading/validation failed.
        error_traceback: Traceback string if loading failed.
    """
    template: Template = field()
    source: TemplateSource = TemplateSource.USER
    source_path: str | None = None
    load_time_ms: float = 0.0
    error_message: str = ""
    error_traceback: str = ""
```

---

## 7. Exception Hierarchy

```
TemplateError (base)
├── TemplateNotFoundError          # Template ID not in registry
├── TemplateValidationError        # Invalid metadata, content, or schema
├── TemplateDuplicateError         # Template with same ID already registered
├── TemplateImportError            # Import parsing or format failure
├── TemplateExportError            # Export serialization failure
├── TemplateIOError                # Filesystem read/write failure
└── TemplateCompatibilityError     # Schema version incompatibility
```

**Rules:**
1. All errors are `TemplateError` subtypes — catchable by `except TemplateError:`
2. Every exception includes a human-readable `message` and optional `template_id`
3. `TemplateImportError` includes optional `format` (the format that failed to parse)
4. `TemplateIOError` includes optional `path` (the file path that failed)
5. `TemplateCompatibilityError` includes optional `required` and `actual` version strings
6. No silent failures — every error produces an exception

```python
class TemplateError(Exception):
    """Base exception for all Template Manager errors."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
    ) -> None:
        self.template_id = template_id
        super().__init__(message)


class TemplateNotFoundError(TemplateError):
    """Template ID not found in registry."""


class TemplateValidationError(TemplateError):
    """Invalid template metadata, content, or schema."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        field: str | None = None,
        issues: tuple[TemplateValidationIssue, ...] | None = None,
    ) -> None:
        self.field = field
        self.issues = issues or ()
        super().__init__(message, template_id=template_id)


class TemplateDuplicateError(TemplateError):
    """Template with same ID already registered."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        existing_source: str | None = None,
    ) -> None:
        self.existing_source = existing_source
        super().__init__(message, template_id=template_id)


class TemplateImportError(TemplateError):
    """Import parsing or format failure."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        format: str | None = None,
    ) -> None:
        self.format = format
        super().__init__(message, template_id=template_id)


class TemplateExportError(TemplateError):
    """Export serialization failure."""


class TemplateIOError(TemplateError):
    """Filesystem read/write failure."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        path: str | None = None,
    ) -> None:
        self.path = path
        super().__init__(message, template_id=template_id)


class TemplateCompatibilityError(TemplateError):
    """Schema version incompatibility."""

    def __init__(
        self,
        message: str,
        template_id: str | None = None,
        required: str = "",
        actual: str = "",
    ) -> None:
        self.required = required
        self.actual = actual
        super().__init__(message, template_id=template_id)
```

---

## 8. Constants

```python
# File extensions recognized as template files
TEMPLATE_FILE_EXTENSIONS: tuple[str, ...] = (".yaml", ".yml", ".json")

# Default template schema version
TEMPLATE_SCHEMA_VERSION: str = "1.0.0"

# Maximum default template file size (10 MB)
TEMPLATE_MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024

# Built-in preset directory name
PRESETS_DIR_NAME: str = "presets"

# Default template directory paths
DEFAULT_TEMPLATE_DIRS: tuple[str, ...] = ("templates/",)
DEFAULT_USER_TEMPLATE_DIR: str = "~/.docshort/templates/"

# Built-in template IDs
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

# Metadata keys required in every template file
REQUIRED_METADATA_KEYS: tuple[str, ...] = (
    "id",
    "name",
    "version",
    "template_type",
)

# Content keys expected in each template type (documentation only)
CONTENT_STRUCTURE_BY_TYPE: dict[str, tuple[str, ...]] = {
    "project": (
        "default_tone", "scene_count_min", "scene_count_max",
        "target_duration_seconds", "structure",
    ),
    "script": (
        "scene_count", "narration_style", "pacing", "scene_structure",
    ),
    "scene": ("tracks",),
    "timeline": ("tick_rate", "track_kinds", "segment_types"),
    "narration": ("voice", "pace"),
    "renderer": ("resolution", "fps", "video_codec", "audio_codec"),
    "export": ("format", "resolution", "fps", "video_codec", "audio_codec"),
}

# Validation rule code prefixes
VALIDATION_RULE_PREFIX: str = "TV"
```

---

## 9. Storage Layout

### 9.1 Filesystem Layout

Templates are stored on the filesystem in a flat directory structure:

```
<template_dir>/
├── documentary-project.yaml        # Project template
├── educational-project.json        # Project template (JSON format)
├── cinematic-project.yaml
├── documentary-script.yaml
├── educational-script.yaml
├── documentary-scene.yaml
├── educational-scene.yaml
├── default-timeline.yaml
├── cinematic-timeline.yaml
├── default-narration.yaml
├── cinematic-renderer.yaml
├── youtube-export.yaml
├── vimeo-export.yaml
└── user-custom-template.yaml       # User templates in user directory
```

### 9.2 Directory Hierarchy

| Directory | Purpose | Source Type |
|---|---|---|
| `src/docshort/templates/presets/` | Built-in templates shipped with DocShort | `TemplateSource.BUILTIN` |
| `templates/` (project root) | Project-level template overrides | `TemplateSource.USER` |
| `~/.docshort/templates/` | User's personal template collection | `TemplateSource.USER` |

### 9.3 File Naming Rules

- Template files must have a recognized extension: `.yaml`, `.yml`, or `.json`
- File names are not used as template IDs (the `id` field in metadata is authoritative)
- Multiple templates can exist in the same directory
- Hidden files and directories (starting with `.`) are ignored
- Non-template files are silently skipped

### 9.4 In-Memory Storage

The `TemplateRegistry` stores templates in a Python dict keyed by template ID:

```
TemplateRegistry._templates: dict[str, TemplateState]
```

This is an in-memory store. There is no persistence layer in the Template Manager.
Templates are re-discovered from the filesystem on `refresh()` or `discover()`.

### 9.5 Serialization Storage

Templates can be persisted to disk via `export_file()`. The exported file
contains both `metadata` and `content` sections in a self-contained format.
The Template Manager does NOT automatically save templates to disk —
writes are explicit and limited to `export_file()`.

---

## 10. Template Discovery

### 10.1 File Format

Templates are discovered by scanning directories for YAML (`.yaml`, `.yml`) or JSON (`.json`) files containing a `metadata` key at the top level.

**YAML template format:**

```yaml
# Template file — Documented Template
metadata:
  id: "documentary-project-v1"
  name: "Documentary Project Template"
  version: "1.0.0"
  template_type: "project"
  author: "DocShort Team"
  description: "Standard documentary project structure"
  schema_version: ">=1.0.0"
  tags: ["documentary", "standard", "project"]
  source: "builtin"
  status: "active"
  visibility: "public"
  compatibility: "full"
  dependencies: []
  target_version: ">=1.0.0"
  license: "MIT"
  homepage: ""
  created_at: "2026-07-22T00:00:00Z"
  updated_at: "2026-07-22T00:00:00Z"

content:
  # Template-type-specific content (opaque to Template Manager)
  default_tone: "educational"
  scene_count_min: 3
  scene_count_max: 10
  target_duration_seconds: 120
  structure:
    - act: "introduction"
      proportion: 0.15
    - act: "body"
      proportion: 0.70
    - act: "conclusion"
      proportion: 0.15
  transitions:
    default: "fade"
    scene_change: "cross_dissolve"
  music:
    tone: "ambient"
    volume_db: -12

variables:
  topic:
    type: "string"
    default: ""
    description: "The documentary topic"
  duration:
    type: "integer"
    default: 120
    description: "Target duration in seconds"

examples:
  basic:
    topic: "The History of Computing"
    duration: 120
```

**JSON template format:**

```json
{
  "metadata": {
    "id": "youtube-export-v1",
    "name": "YouTube Export Preset",
    "version": "1.0.0",
    "template_type": "export",
    "author": "DocShort Team",
    "description": "YouTube-optimized export settings",
    "schema_version": ">=1.0.0",
    "tags": ["youtube", "export", "1080p"],
    "source": "builtin",
    "status": "active",
    "visibility": "public"
  },
  "content": {
    "resolution": {"width": 1920, "height": 1080},
    "fps": 30,
    "video_codec": "h264",
    "audio_codec": "aac",
    "bitrate_mbps": 8,
    "quality": "high"
  }
}
```

### 10.2 Discovery Process

1. Iterate over configured template directories (order matters for determinism)
2. For each directory, scan for `.yaml`, `.yml`, `.json` files (non-recursive by default)
3. Parse each file into a raw dict
4. Extract the `metadata` section into a `TemplateMetadata` instance
5. Perform basic structural checks (metadata key exists, `id`/`name`/`version` present — NOT full validation; schema and format validation happens during loading)
6. Return `list[TemplateMetadata]` sorted by `(id, version)` — deterministic order
7. **No full template loading during discovery** — only metadata is read

### 10.3 Discovery Rules

- Non-existent directories are silently skipped (logged at WARNING level in future)
- Invalid template files are skipped with a warning (never crash discovery)
- Duplicate template IDs: first discovered wins; later duplicates are logged as WARNING
- Empty directories produce an empty list
- Discovery is idempotent — calling discover() multiple times produces the same result
- Binary files, hidden files (starting with `.`), and non-template files are ignored
- Recursive scanning is NOT performed (templates must be at the top level of the directory)

---

## 11. Template Loading

### 11.1 Loading Process

1. Look up `TemplateMetadata` by template ID
2. Read the source file (if loaded from disk)
3. Parse the full file content (YAML/JSON)
4. Extract `metadata` section into `TemplateMetadata`
5. Extract `content` section into a dict
6. Extract optional `variables` section
7. Extract optional `examples` section
8. Construct a `Template` instance with all components
9. Validate the template (metadata + content structure)
10. Create a `TemplateState` with the loaded template
11. Store in `TemplateRegistry`
12. Record `load_time_ms` using `time.perf_counter()`
13. If any step fails, record the error in `TemplateState` with error details

### 11.2 Lazy Loading

- Templates are NOT loaded during discovery (only metadata is read)
- Templates are loaded on demand via `get_template()`
- Each template is loaded exactly once — subsequent requests return the cached state
- Loading order is deterministic when multiple templates are loaded (sorted by ID, then version)

### 11.3 Loading Rules

- Missing file → `TemplateIOError` with path in error
- Parse failure → `TemplateImportError` with format in error
- Missing required metadata fields → `TemplateValidationError`
- Empty content dict → `TemplateValidationError`
- Loading a template that is already loaded → returns existing state (no-op)
- Loading order is deterministic (alphabetical by ID)

---

## 12. Saving

### 12.1 Saving Model

The Template Manager has an explicit, write-limited persistence model:

| Operation | Writes to Disk? | Method |
|---|---|---|
| `discover()` | No | Read-only scan |
| `register_template()` | No | In-memory only |
| `import_template()` | No | In-memory only |
| `import_file()` | No | Read + in-memory |
| `export_template()` | No | Returns bytes (caller writes) |
| `export_file()` | **Yes** | Writes to specified path |
| `refresh()` | No | Read-only re-scan |
| `unregister_template()` | No | In-memory only |
| `clear()` | No | In-memory only |

### 12.2 Save Semantics

- `export_file()` is the ONLY method that writes to the filesystem
- All other operations are read-only or in-memory
- `export_file()` creates the output file with template content
- `export_file()` creates parent directories if they don't exist
- `export_file()` overwrites existing files at the target path
- The exported file is self-contained (metadata + content + variables + examples)
- The exported file format is deterministic (sorted keys, consistent formatting)

### 12.3 Auto-Save Policy

The Template Manager does NOT auto-save templates to disk:

- Templates registered via `register_template()` are in-memory only
- Templates imported via `import_template()` are in-memory only
- Users must explicitly call `export_file()` to persist templates
- Built-in presets are read-only and should not be modified on disk
- User templates should be saved to the user template directory

### 12.4 Persistence Strategy

Consuming modules that need persistent template storage should:

1. Register templates in-memory via `register_template()`
2. Call `export_file()` to persist important templates to disk
3. Use `refresh()` to reload templates from disk on startup
4. Store user templates in `~/.docshort/templates/`

---

## 13. Template Validation

### 13.1 Metadata Validation

| Rule | Severity | Check |
|---|---|---|
| `id` is non-empty | ERROR | Required field |
| `id` format is valid | ERROR | Lowercase, hyphens, letters/digits, underscores |
| `name` is non-empty | ERROR | Required field |
| `version` is valid semver | ERROR | MAJOR.MINOR.PATCH format |
| `template_type` is a valid TemplateType | ERROR | Must be one of the 7 types |
| `schema_version` is a valid semver range | ERROR | Semver range syntax |
| `source` is a valid TemplateSource | ERROR | Must be one of the source values |
| `status` is a valid TemplateStatus | ERROR | Must be one of the status values |
| `visibility` is a valid TemplateVisibility | ERROR | Must be one of the visibility values |
| `tags` is a tuple of strings | ERROR | Must be a tuple/list of non-empty strings |
| `dependencies` is a tuple of strings | ERROR | Must be a tuple/list of non-empty strings |
| `created_at` is valid ISO-8601 or empty | WARNING | Format check |
| `updated_at` is valid ISO-8601 or empty | WARNING | Format check |

### 13.2 Content Validation

| Rule | Severity | Check |
|---|---|---|
| `content` is a non-empty dict | ERROR | Must be a dict with at least one key |
| `content` contains no None values at root level | WARNING | Root values should not be None |
| `variables` is a dict if provided | ERROR | Must be a dict mapping str → dict |
| `variables` entries have `type` key | ERROR | Each variable must declare its type |
| `examples` is a dict if provided | ERROR | Must be a dict |

### 13.3 Validation Behavior

- Validation is performed during `register_template()` and `import_template()`
- Validation errors prevent registration but do not crash the manager
- Invalid templates are recorded with error details but NOT registered
- `validate_template()` returns a `TemplateValidationResult` without side effects
- Validation checks all metadata fields and content structure

### 13.4 Validation Rule Codes

| Code | Category | Description |
|---|---|---|
| TV-001 | metadata | Missing required metadata field |
| TV-002 | metadata | Invalid metadata field value |
| TV-003 | metadata | Invalid version format |
| TV-004 | metadata | Invalid template_type |
| TV-005 | metadata | Invalid schema_version range |
| TV-006 | metadata | Invalid source |
| TV-007 | metadata | Invalid status |
| TV-008 | metadata | Invalid visibility |
| TV-009 | content | Content is not a dict |
| TV-010 | content | Content is empty |
| TV-011 | content | Content has None root values |
| TV-012 | variables | Variables is not a dict |
| TV-013 | variables | Variable missing type key |
| TV-014 | examples | Examples is not a dict |
| TV-015 | metadata | ID format is invalid |
| TV-016 | metadata | Tag is not a string |
| TV-017 | metadata | Timestamp format invalid |

---

## 14. Template Registry

### 14.1 Registry Operations

The `TemplateRegistry` is an in-memory store for `TemplateState` instances.

```python
class TemplateRegistry:
    """Instance-scoped storage for registered templates."""

    def __init__(self) -> None:
        """Initialize an empty registry."""

    def add(self, state: TemplateState) -> None:
        """Register a template state.

        Raises:
            TemplateDuplicateError: If ID already exists.
        """

    def remove(self, template_id: str) -> TemplateState:
        """Remove and return a template state.

        Raises:
            TemplateNotFoundError: If ID not found.
        """

    def get(self, template_id: str) -> TemplateState:
        """Get a template state by ID.

        Raises:
            TemplateNotFoundError: If ID not found.
        """

    def has(self, template_id: str) -> bool:
        """Check if a template is registered."""

    def all_ids(self) -> tuple[str, ...]:
        """Get all registered template IDs (sorted deterministically)."""

    def all_states(self) -> tuple[TemplateState, ...]:
        """Get all template states (sorted by ID, then version)."""

    def count(self) -> int:
        """Number of registered templates."""

    def clear(self) -> None:
        """Remove all templates."""

    def by_type(self, template_type: TemplateType) -> tuple[TemplateState, ...]:
        """Get all states for a given template type."""

    def by_source(self, source: TemplateSource) -> tuple[TemplateState, ...]:
        """Get all states for a given source."""

    def by_tag(self, tag: str) -> tuple[TemplateState, ...]:
        """Get all states that have a specific tag."""
```

### 14.2 Registry Rules

- Each template ID is unique within a `TemplateManager` instance
- Registering a duplicate ID raises `TemplateDuplicateError`
- Registration preserves deterministic order (by ID, then version)
- The registry stores `TemplateState` — immutable template + mutable registration state
- Registry state is not shared between `TemplateManager` instances

### 14.3 Instance-Scoped Registry

- Each `TemplateManager` instance has its own `TemplateRegistry`
- No singletons, no global registry
- Multiple `TemplateManager` instances can coexist independently
- Registry state is not shared between instances

---

## 15. Search and Filtering

### 15.1 Search Engine

```python
class TemplateSearchEngine:
    """Text search and filtering engine for templates."""

    def __init__(self, registry: TemplateRegistry) -> None:
        """Initialize with a reference to the registry."""

    def search(self, query: TemplateSearchQuery) -> TemplateSearchResult:
        """Execute a structured search query.

        Applies text search across name, description, tags, and author.
        Then applies filters (type, source, tags, status, visibility,
        version range).
        Returns matching TemplateSummary objects sorted deterministically.
        """

    def search_text(self, text: str) -> TemplateSearchResult:
        """Execute a free-text search across all metadata fields."""

    def filter(
        self,
        template_type: TemplateType | None = None,
        source: TemplateSource | None = None,
        tags: tuple[str, ...] | None = None,
        min_version: str | None = None,
        max_version: str | None = None,
        visibility: TemplateVisibility | None = None,
    ) -> list[TemplateSummary]:
        """Filter templates by criteria."""

    def _text_matches(self, metadata: TemplateMetadata, text: str) -> bool:
        """Check if metadata matches a text query (case-insensitive)."""

    def _tags_match(
        self, metadata: TemplateMetadata, required_tags: tuple[str, ...]
    ) -> bool:
        """Check if metadata has all required tags."""

    def _version_in_range(
        self, version: str, min_v: str | None, max_v: str | None
    ) -> bool:
        """Check if version satisfies the range constraints."""
```

### 15.2 Text Search Rules

- Text search is case-insensitive
- Text search matches against: `name`, `description`, `tags` (each tag), `author`
- Match is a substring match (not full-word)
- Empty text matches all templates (no text filtering)
- Multiple words in text query are treated as AND (all words must match)
- Text search does NOT search content (only metadata)

### 15.3 Filter Rules

- `None` filter values are ignored (no filtering on that dimension)
- `tags` filter requires ALL specified tags to be present (AND logic)
- `min_version` and `max_version` use semver comparison (inclusive)
- Invalid semver in version filters raises `TemplateValidationError`
- Filters are applied in order: type → source → tags → status → visibility → version
- Results are always sorted deterministically (by ID, then version)

### 15.4 Pagination

- `limit=0` means unlimited results
- `offset` skips the first N results
- `total_count` reflects the total before pagination
- Default: `limit=0`, `offset=0` (all results)

---

## 16. Import and Export

### 16.1 Import Process

1. Accept raw bytes (YAML or JSON)
2. Detect format from `format` parameter or file extension
3. Parse bytes into a dict
4. Extract `metadata` section → `TemplateMetadata`
5. Extract `content` section → `dict`
6. Extract optional `variables` → `dict | None`
7. Extract optional `examples` → `dict | None`
8. Construct `Template` instance
9. Validate the template
10. Register in the registry with source `TemplateSource.IMPORTED`
11. Return the registered `Template`

### 16.2 Import Rules

- Format detection: `"yaml"` uses `yaml.safe_load()`, `"json"` uses `json.loads()`
- Unknown format → `TemplateImportError`
- Parse failure → `TemplateImportError` with format in error
- Import creates a deep copy of all data (no shared references)
- Import does NOT overwrite existing templates (duplicate check)
- Import does NOT execute any code from the template file
- Import does NOT access the filesystem (bytes-only input for `import_template()`)

### 16.3 Export Process

1. Look up template by ID
2. Serialize `Template` to dict via `to_dict()`
3. Serialize dict to bytes via YAML or JSON serializer
4. Return bytes

### 16.4 Export Rules

- Export produces a deep copy (no shared references)
- Export format: `"yaml"` uses `yaml.dump()` with `sort_keys=True`, `"json"` uses `json.dumps()` with `sort_keys=True`
- Export includes both `metadata` and `content` sections
- Export includes `variables` and `examples` if present
- Export is deterministic (sorted keys, consistent formatting)
- `export_file()` auto-detects format from file extension (`.yaml`/`.yml` → YAML, `.json` → JSON)
- `export_file()` creates parent directories if they don't exist

### 16.5 Serialization Format

The exported format is a complete, self-contained template file:

```yaml
metadata:
  id: "..."
  name: "..."
  version: "..."
  # ... all metadata fields
content:
  # ... all content fields
variables:
  # ... variable definitions (if any)
examples:
  # ... example data (if any)
```

---

## 17. Versioning

### 17.1 Version Format

Templates use semantic versioning (semver): `MAJOR.MINOR.PATCH`

- `MAJOR`: Breaking changes to template content structure
- `MINOR`: New features or content additions (backward-compatible)
- `PATCH`: Bug fixes or minor adjustments (backward-compatible)

### 17.2 Schema Version

Templates declare a `schema_version` range indicating which template schema versions they are compatible with:

| Range | Meaning |
|---|---|
| `">=1.0.0"` | Compatible with schema 1.0.0 and above |
| `"^1.0.0"` | Compatible with schema 1.x.x |
| `"~1.2.0"` | Compatible with schema 1.2.x |
| `"1.0.0"` | Only compatible with schema 1.0.0 |

### 17.3 Compatibility Levels

Each template declares a `compatibility` level indicating how it relates to previous versions:

| Level | Meaning | Example |
|---|---|---|
| `FULL` | Drop-in replacement | Patch fix, no content changes |
| `PARTIAL` | May require adjustment | New optional fields added |
| `BREAKING` | Not compatible | Content structure changed |

### 17.4 Version Checking

The Template Manager checks schema compatibility during loading:

1. Parse the template's `schema_version` range
2. Parse the manager's `schema_version` (set in `__init__`)
3. Check if manager version satisfies the template's range
4. If incompatible, raise `TemplateCompatibilityError`

### 17.5 Version Checking Rules

- Compatibility is checked during `get_template()` and `import_template()`
- Incompatible templates are not loaded (raise `TemplateCompatibilityError`)
- `discover()` skips incompatible templates with a WARNING log
- Manager version defaults to `"1.0.0"` if not specified
- Version parsing uses the `packaging` library for robust semver range support

---

## 18. Built-in Templates

### 18.1 Preset Directory

Built-in templates are shipped with DocShort in the `presets/` subdirectory:

```
src/docshort/templates/presets/
├── documentary_project.yaml      # Project template
├── educational_project.yaml      # Project template
├── cinematic_project.yaml        # Project template
├── documentary_script.yaml       # Script template
├── educational_script.yaml       # Script template
├── documentary_scene.yaml        # Scene template
├── educational_scene.yaml        # Scene template
├── default_timeline.yaml         # Timeline template
├── cinematic_timeline.yaml       # Timeline template
├── default_narration.yaml        # Narration template
├── cinematic_renderer.yaml       # Renderer preset
├── youtube_export.yaml           # Export preset
└── vimeo_export.yaml             # Export preset
```

### 18.2 Built-in Template IDs

```python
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
```

### 18.3 Built-in Template Rules

- Built-in templates are loaded from the `presets/` directory relative to the templates module
- Built-in templates have source `TemplateSource.BUILTIN`
- Built-in templates are loaded during `discover()` if the presets directory is in `template_dirs`
- Built-in templates can be unregistered (but not modified)
- Built-in templates are re-discovered on `refresh()`
- Built-in templates follow the standard template file format (YAML with `metadata` + `content`)

---

## 19. User Templates

### 19.1 User Template Directory

User templates are stored in a user-configurable directory:

| Config Key | Default | Description |
|---|---|---|
| `templates.directories` | `["templates/"]` | Template search directories |
| `templates.user_directory` | `~/.docshort/templates/` | User template directory |
| `templates.auto_discover` | `True` | Auto-discover on init |
| `templates.recursive` | `False` | Recursive directory scanning |
| `templates.schema_version` | `"1.0.0"` | Host schema version for compatibility |

### 19.2 User Template Rules

- User templates have source `TemplateSource.USER`
- User templates are loaded from `templates.user_directory` by default
- User templates can override built-in templates (same ID → user wins)
- User templates follow the standard template file format
- User templates are validated with the same rules as built-in templates
- User templates are re-discovered on `refresh()`

---

## 20. Template Content Structure

### 20.1 Content is Opaque

The Template Manager treats `content` as an opaque dict. It validates only that:
- `content` is a non-empty dict
- `content` does not contain None values at the root level

The actual structure of `content` depends on the `template_type` and is interpreted by consuming modules.

### 20.2 Content Structure by Type (Documentation Only)

The following content structures are documented for consuming modules. The Template Manager does NOT enforce these structures — it only enforces the minimum "non-empty dict" rule.

**Project Template (`TemplateType.PROJECT`):**

```yaml
content:
  default_tone: "educational"          # Default tone for the project
  scene_count_min: 3                   # Minimum number of scenes
  scene_count_max: 10                  # Maximum number of scenes
  target_duration_seconds: 120         # Default target duration
  structure:                           # Act structure
    - act: "introduction"
      proportion: 0.15
    - act: "body"
      proportion: 0.70
    - act: "conclusion"
      proportion: 0.15
  transitions:                         # Default transitions
    default: "fade"
    scene_change: "cross_dissolve"
  music:                               # Default music settings
    tone: "ambient"
    volume_db: -12
```

**Script Template (`TemplateType.SCRIPT`):**

```yaml
content:
  scene_count: 5                       # Number of scenes
  narration_style: "documentary"       # Narration style
  pacing: "moderate"                   # Script pacing
  scene_structure:                     # Per-scene template
    has_title: true
    has_narration: true
    has_visual_hint: true
    estimated_duration_seconds: 15.0
  language: "en"
```

**Scene Template (`TemplateType.SCENE`):**

```yaml
content:
  tracks:                              # Track layout template
    - kind: "video"
      segment_type: "image_clip"
      count: 1
    - kind: "audio"
      segment_type: "narration_clip"
      count: 1
    - kind: "caption"
      segment_type: "caption_segment"
      count: 1
  transitions:                         # Transition defaults
    default_type: "fade"
    default_duration_ticks: 30
  effects:                             # Effect presets
    - type: "drop_shadow"
      parameters: {}
```

**Timeline Template (`TemplateType.TIMELINE`):**

```yaml
content:
  tick_rate: 30                        # Ticks per second
  track_kinds:                         # Allowed track kinds
    - "video"
    - "audio"
    - "caption"
    - "effects"
  segment_types:                       # Allowed segment types per track
    video: ["image_clip", "video_clip", "gap"]
    audio: ["narration_clip", "music_clip", "gap"]
    caption: ["caption_segment", "gap"]
    effects: ["effect", "gap"]
  timing_rules:                        # Timing constraints
    min_segment_duration_ticks: 1
    max_segment_duration_ticks: 36000
```

**Narration Template (`TemplateType.NARRATION`):**

```yaml
content:
  voice: "default"
  pace: "moderate"                     # slow, moderate, fast
  emphasis_rules:                      # Narration emphasis
    - type: "pause"
      duration_ms: 500
    - type: "stress"
      words: []
  word_count_per_minute: 150           # Expected WPM
```

**Renderer Preset (`TemplateType.RENDERER`):**

```yaml
content:
  resolution:
    width: 1920
    height: 1080
  fps: 30
  video_codec: "h264"
  audio_codec: "aac"
  quality: "high"                      # draft, low, medium, high, production
  pixel_format: "yuv420p"
```

**Export Preset (`TemplateType.EXPORT`):**

```yaml
content:
  format: "mp4"
  resolution:
    width: 1920
    height: 1080
  fps: 30
  video_codec: "h264"
  audio_codec: "aac"
  bitrate_mbps: 8
  quality: "high"
  metadata:
    title: ""
    author: ""
    description: ""
```

---

## 21. Metadata

### 21.1 Template Metadata Model

Template metadata is the structured description of a template that enables discovery, search, and validation. The `TemplateMetadata` dataclass (defined in Section 6.2) contains all metadata fields.

### 21.2 Required Metadata Fields

| Field | Type | Description |
|---|---|---|
| `id` | `str` | Unique identifier (lowercase, hyphens, e.g. `"documentary-project-v1"`) |
| `name` | `str` | Human-readable name |
| `version` | `str` | Semver version (e.g. `"1.0.3"`) |
| `template_type` | `TemplateType` | One of the 7 template types |

### 21.3 Optional Metadata Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `author` | `str` | `""` | Author name or email |
| `description` | `str` | `""` | Short description |
| `schema_version` | `str` | `">=1.0.0"` | Required schema version range |
| `tags` | `tuple[str, ...]` | `()` | Searchable tags |
| `source` | `TemplateSource` | `USER` | Origin of the template |
| `status` | `TemplateStatus` | `ACTIVE` | Lifecycle status |
| `visibility` | `TemplateVisibility` | `PUBLIC` | Visibility level |
| `compatibility` | `CompatibilityLevel` | `FULL` | Version compatibility |
| `dependencies` | `tuple[str, ...]` | `()` | Template IDs this depends on |
| `target_version` | `str` | `""` | Target DocShort version |
| `license` | `str` | `""` | License identifier |
| `homepage` | `str` | `""` | Homepage URL |
| `created_at` | `str` | `""` | ISO-8601 creation timestamp |
| `updated_at` | `str` | `""` | ISO-8601 update timestamp |
| `metadata` | `dict[str, Any]` | `None` | Arbitrary extra metadata |

### 21.4 ID Format Rules

- Must be lowercase
- May contain letters, digits, hyphens, underscores
- Must start with a letter or underscore
- Maximum 64 characters
- Must be unique within a `TemplateManager` instance

### 21.5 Version Format Rules

- Must follow semver format: `MAJOR.MINOR.PATCH`
- Each component must be a non-negative integer
- No leading zeros (e.g., `"1.02.0"` is invalid)
- Examples: `"1.0.0"`, `"0.1.0"`, `"2.3.1"`

---

## 22. Serialization

### 22.1 Serialization Model

All data models support deterministic round-trip serialization via `to_dict()` / `from_dict()`. Keys are alphabetically sorted. Mutable data (metadata dicts, variables, examples) is deep-copied.

### 22.2 Serialization Rules

- `to_dict()` returns a JSON-compatible dict with sorted keys
- `from_dict()` constructs the model from a dict
- Round-trip: `Model.from_dict(model.to_dict()) == model` (value equality)
- Deep copies prevent mutation of internal state
- Enum values are serialized as strings (not integers)
- Tuples are serialized as lists (JSON-compatible)
- None values are preserved in serialization

### 22.3 File Serialization

Templates can be serialized to YAML or JSON files:

| Format | Library | Options |
|---|---|---|
| YAML | `PyYAML` | `yaml.dump(sort_keys=True, default_flow_style=False)` |
| JSON | `json` | `json.dumps(sort_keys=True, indent=2)` |

### 22.4 Serialization Determinism

- Same template → same bytes (given same format and options)
- Sorted keys ensure deterministic output
- No timestamps or random values in serialized output
- Format options are fixed (no caller configuration)

### 22.5 Template File Format

A serialized template file contains four top-level sections:

```yaml
metadata:
  # ... all metadata fields (sorted keys)
content:
  # ... template content (sorted keys)
variables:
  # ... variable definitions (sorted keys, optional)
examples:
  # ... example data (sorted keys, optional)
```

---

## 23. Determinism Guarantees

### 23.1 Deterministic Operations

The following operations produce deterministic results given the same inputs:

- `discover()` — same directories produce same metadata list
- `list_templates()` — same registry state produces same summary list
- `get_template()` — same ID produces same Template (deep-copied)
- `search()` — same query and registry state produces same results
- `filter()` — same criteria and registry state produces same results
- `export_template()` — same template produces same bytes
- `validate_template()` — same template produces same validation result

### 23.2 Non-Deterministic Aspects

- `load_time_ms` varies by system load (excluded from determinism guarantees)
- `created_at` and `updated_at` timestamps vary by import time
- Filesystem discovery order depends on directory content (but results are sorted)

### 23.3 Determinism Rules

- No randomness, no timestamps in template data (except explicit `created_at`/`updated_at`)
- All sorted results use `(id, version)` as the sort key
- Serialization uses `sort_keys=True` for YAML and JSON
- Deep copies prevent shared references between returned data

---

## 24. Performance Requirements

| Metric | Target | Notes |
|---|---|---|
| Discovery (100 templates) | < 100ms | Filesystem scan + YAML/JSON parse |
| Load single template | < 50ms | File read + parse + validation |
| Load all (50 templates) | < 3s | Sequential, deterministic |
| Search (100 templates, text) | < 10ms | In-memory substring match |
| Filter (100 templates) | < 5ms | In-memory filtering |
| Import from bytes | < 20ms | Parse + validate + register |
| Export to bytes | < 10ms | Serialize |
| Validation | < 5ms | Per template |
| Memory per template | < 2MB | Excluding content data |
| Total manager overhead | < 100MB | For 100 loaded templates |
| Serialization round-trip | < 5ms | to_dict() / from_dict() |

---

## 25. Security Rules

### 25.1 Filesystem Safety

- Template files are read-only (no writes during discovery or loading)
- File paths are resolved to absolute paths (no path traversal)
- Hidden files and directories (starting with `.`) are ignored
- Binary files are ignored (only YAML/JSON)
- Template file size is limited to 10MB (configurable)
- No symlinks are followed during discovery

### 25.2 Input Validation

- All template metadata is validated before registration
- Content is validated as a non-empty dict (no arbitrary code execution)
- YAML loading uses `yaml.safe_load()` (no object deserialization)
- JSON loading uses `json.loads()` (no eval/exec)
- Version ranges are parsed and validated
- Import data is deep-copied before storage

### 25.3 Access Control

- Templates cannot access the `TemplateRegistry` directly
- Templates cannot access other templates' data directly
- The Template Manager never passes internal state to consuming modules
- All returned data is deep-copied to prevent mutation

### 25.4 External Dependencies

| Dependency | Version | Purpose | Required? |
|---|---|---|---|
| `PyYAML` | `>=6.0` | YAML parsing | Yes |
| `packaging` | `>=21.0` | Semver range parsing | Yes |

**Note:** Both `PyYAML` and `packaging` are lightweight, well-maintained, and widely used. `PyYAML` is used via `yaml.safe_load()` and `yaml.dump()` for safe YAML handling. `packaging` provides robust semver range parsing.

---

## 26. Configuration

### 26.1 Template Manager Configuration

| Key | Type | Default | Description |
|---|---|---|---|
| `templates.enabled` | `bool` | `True` | Enable template system |
| `templates.directories` | `list[str]` | `["templates/"]` | Template search directories |
| `templates.user_directory` | `str` | `"~/.docshort/templates/"` | User template directory |
| `templates.auto_discover` | `bool` | `True` | Auto-discover on init |
| `templates.recursive` | `bool` | `False` | Recursive directory scanning |
| `templates.schema_version` | `str` | `"1.0.0"` | Host schema version |
| `templates.max_file_size_mb` | `int` | `10` | Maximum template file size |
| `templates.presets_enabled` | `bool` | `True` | Include built-in presets |

### 26.2 Configuration Integration

- Template Manager reads configuration from `Config.templates` if available
- Constructor parameters override configuration values
- If no configuration is provided, defaults are used
- `template_dirs` is the merged list of `templates.directories` + `templates.user_directory`

---

## 27. Directory Structure (Complete)

```
src/docshort/templates/
├── __init__.py                 # Module exports, __all__ (40+ items)
├── models.py                   # 6 frozen dataclasses + 5 enums + TemplateState
├── exceptions.py               # 7 exception classes
├── validator.py                # TemplateValidator class + 17 rule codes
├── discovery.py                # TemplateDiscovery class
├── loader.py                   # TemplateLoader class (YAML/JSON)
├── registry.py                 # TemplateRegistry class
├── search_engine.py            # TemplateSearchEngine class
├── import_export.py            # TemplateImportExport class
├── template_manager.py         # TemplateManager orchestration class
└── presets/                    # Built-in template presets (13 YAML files)
    ├── __init__.py
    ├── documentary_project.yaml
    ├── educational_project.yaml
    ├── cinematic_project.yaml
    ├── documentary_script.yaml
    ├── educational_script.yaml
    ├── documentary_scene.yaml
    ├── educational_scene.yaml
    ├── default_timeline.yaml
    ├── cinematic_timeline.yaml
    ├── default_narration.yaml
    ├── cinematic_renderer.yaml
    ├── youtube_export.yaml
    └── vimeo_export.yaml
```

**Total source files:** 11 (+ 13 YAML presets)  
**Total source lines:** ~3,000 (estimated)

---

## 28. Testing Strategy

### 28.1 Unit Tests

| Test File | Target Module | Focus |
|---|---|---|
| `test_template_models.py` | `models.py` | Dataclass construction, validation, serialization, immutability |
| `test_template_exceptions.py` | `exceptions.py` | Exception hierarchy, attributes, construction |
| `test_template_validator.py` | `validator.py` | Metadata + content validation, all 17 rule codes |
| `test_template_discovery.py` | `discovery.py` | Directory scanning, file detection, edge cases |
| `test_template_loader.py` | `loader.py` | YAML/JSON parsing, format detection, error handling |
| `test_template_registry.py` | `registry.py` | Registration, lookup, enable/disable, duplicate detection |
| `test_template_search.py` | `search_engine.py` | Text search, filtering, pagination, determinism |
| `test_template_import_export.py` | `import_export.py` | Import/export round-trip, format handling, byte safety |
| `test_template_manager.py` | `template_manager.py` | Orchestration, all public API methods, integration |
| `test_template_presets.py` | `presets/` | Built-in template validation, content structure |

### 28.2 Integration Tests

| Test File | Focus |
|---|---|
| `test_template_manager_integration.py` | Full lifecycle: discover → register → search → export → import |
| `test_template_filesystem_integration.py` | File-based discovery, loading, import/export |
| `test_template_determinism_integration.py` | Determinism verification across all operations |

### 28.3 Test Fixtures

- `mock_template_metadata` — valid TemplateMetadata with all fields
- `mock_template` — valid Template with metadata and content
- `mock_template_yaml` — valid YAML template bytes
- `mock_template_json` — valid JSON template bytes
- `mock_template_directory` — temporary directory with valid templates
- `mock_minimal_template` — template with only required fields
- `mock_template_with_variables` — template with variables section
- `mock_template_with_examples` — template with examples section
- `mock_invalid_templates` — various invalid template configurations
- `mock_template_collection` — valid TemplateCollection

### 28.4 Test Categories

- **Constructor validation** — config, paths, schema version
- **Discovery** — scanning, parsing, sorting, edge cases
- **Loading** — file reading, YAML/JSON parsing, error handling, lazy loading
- **Registration** — add, remove, duplicate detection
- **Search** — text matching, filtering, pagination, determinism
- **Import/export** — round-trip, format handling, byte safety
- **Validation** — all 17 rule codes, metadata, content, variables, examples
- **Version compatibility** — semver range parsing, satisfaction checking
- **Determinism** — same input → same output (repeated verification)
- **Object identity** — deep copies, no shared references
- **Architecture separation** — no forbidden imports
- **Edge cases** — empty input, None values, large templates, special characters
- **Performance** — large directory scanning, bulk operations
- **Error handling** — all exception types, error messages, attributes
- **Serialization** — round-trip to_dict()/from_dict()

### 28.5 Test Counts (Estimated)

| Category | Estimated Tests |
|---|---|
| Models & Enums | 60 |
| Exceptions | 35 |
| Validator | 50 |
| Discovery | 35 |
| Loader | 30 |
| Registry | 30 |
| Search Engine | 45 |
| Import/Export | 40 |
| TemplateManager Orchestration | 65 |
| Presets | 30 |
| Integration | 40 |
| Determinism | 30 |
| Architecture | 20 |
| Edge Cases | 50 |
| **Total** | **~560** |

### 28.6 Test Approach

- **No external dependencies.** All file I/O is performed on temporary directories via `pytest.tmp_path`.
- **Determinism enforced.** Every test that performs an operation twice must get byte-identical results (excluding `load_time_ms`).
- **Edge cases required.** Every test section must include: empty input, single-element, max elements, None values, empty strings, special characters.
- **Architecture audit required.** Every source file must be AST-parsed to verify no forbidden imports.
- **Deep-copy verification.** Tests verify that returned data is distinct from registry state.
- **Factory pattern.** Factory functions for building test data:
  ```python
  def _make_template_metadata(
      template_id: str = "test-template",
      template_type: TemplateType = TemplateType.PROJECT,
  ) -> TemplateMetadata:
      """Create a minimal valid TemplateMetadata."""

  def _make_template(
      template_id: str = "test-template",
      template_type: TemplateType = TemplateType.PROJECT,
  ) -> Template:
      """Create a minimal valid Template."""

  def _make_search_query(text: str = "") -> TemplateSearchQuery:
      """Create a minimal search query."""
  ```

---

## 29. Milestones

### Milestone 1: Core Models, Validator, Registry, Public API

**Objective:** Establish the module skeleton, exception hierarchy, data models, validator, registry, and the core TemplateManager orchestration class with registration and lookup API.

**Deliverables:**
- `src/docshort/templates/__init__.py` — Module exports, `__all__`
- `src/docshort/templates/exceptions.py` — Exception hierarchy (7 classes)
- `src/docshort/templates/models.py` — All enums (5), frozen dataclasses (7), TemplateState
- `src/docshort/templates/validator.py` — TemplateValidator class (17 rule codes)
- `src/docshort/templates/registry.py` — TemplateRegistry class
- `src/docshort/templates/template_manager.py` — TemplateManager with core API
- `test_template_models.py` — Model tests
- `test_template_exceptions.py` — Exception tests
- `test_template_validator.py` — Validation tests
- `test_template_registry.py` — Registry tests
- `test_template_manager.py` — Orchestration tests (registration, lookup, validation)

**Tests (target: ~180):**
- Model construction, validation, immutability, serialization (60)
- Exception hierarchy, attributes, construction (35)
- Validator: all 17 rule codes, metadata, content, variables, examples (50)
- Registry: registration, lookup, duplicate detection, type/source filtering (30)
- TemplateManager: constructor, register, unregister, get, validate, has, count (40)
- Architecture boundaries: AST-based forbidden import check (15)
- Determinism verification (10)

**Acceptance criteria:**
1. All 5 enums have correct values, ordering, and docstrings
2. All 7 frozen dataclasses can be constructed, serialized, deserialized
3. `TemplateState` is mutable (for lifecycle state)
4. Exception hierarchy is correct with all attributes
5. `TemplateValidator` validates all 17 rule codes
6. `TemplateRegistry` registers, looks up, and filters templates
7. `TemplateManager` accepts constructor config and template_dirs
8. `register_template()` validates before registering
9. `get_template()` returns a deep copy
10. `unregister_template()` removes from registry
11. `has()` and `count()` are correct
12. `validate_template()` returns `TemplateValidationResult` without side effects
13. Architecture audit: no forbidden imports
14. Deterministic: same input → same output

**Quality gates:**
- `ruff check src/docshort/templates/` — All checks passed
- `ruff format --check src/docshort/templates/` — Already formatted
- `mypy --strict src/docshort/templates/` — Success: no issues found
- `pytest src/tests/test_template_models.py` — 100% pass
- `pytest src/tests/test_template_exceptions.py` — 100% pass
- `pytest src/tests/test_template_validator.py` — 100% pass
- `pytest src/tests/test_template_registry.py` — 100% pass
- `pytest src/tests/test_template_manager.py` — 100% pass

**Dependencies:** None (core module, self-contained).

---

### Milestone 2: Discovery, Loading, Saving, Search, Filtering

**Objective:** Implement filesystem discovery, YAML/JSON loading, search engine, and filtering to enable full template lifecycle from disk.

**Deliverables:**
- `src/docshort/templates/discovery.py` — TemplateDiscovery class
- `src/docshort/templates/loader.py` — TemplateLoader class
- `src/docshort/templates/search_engine.py` — TemplateSearchEngine class
- `src/docshort/templates/template_manager.py` — Updated with discover, list, search, filter, refresh
- `test_template_discovery.py` — Discovery tests
- `test_template_loader.py` — Loader tests
- `test_template_search.py` — Search tests

**Tests (target: ~180, cumulative: ~360):**
- Discovery: directory scanning, file detection, YAML/JSON handling, edge cases (35)
- Loader: YAML/JSON parsing, format detection, error handling, lazy loading (30)
- Search: text matching, filtering, pagination, determinism (45)
- TemplateManager: discover, discover_from, list_templates, list_by_type (20)
- TemplateManager: search, search_text, filter (20)
- TemplateManager: refresh, clear (10)
- Integration: discover → load → search → get (20)
- Edge cases: empty directories, invalid files, large directories (20)

**Acceptance criteria:**
1. Discovery scans configured directories for YAML/JSON files
2. Discovery extracts metadata without full loading
3. Loader parses YAML and JSON formats correctly
4. Loader handles parse errors gracefully
5. Search performs case-insensitive substring matching
6. Search supports all filter dimensions (type, source, tags, status, visibility, version)
7. Search results are sorted deterministically
8. Pagination (limit/offset) works correctly
9. `list_templates()` returns all registered templates as summaries
10. `list_by_type()` filters correctly
11. `refresh()` discovers new templates without removing existing ones
12. `clear()` empties the registry
13. Lazy loading: templates loaded on first `get_template()` call
14. All operations are deterministic
15. Architecture audit: no forbidden imports

**Quality gates:** Same as Milestone 1, plus regression: Milestone 1 tests still pass.

**Dependencies:** Milestone 1.

---

### Milestone 3: Import/Export, Compatibility, Version Migration, Metadata

**Objective:** Implement template import/export, version compatibility checking, built-in presets, and user template support.

**Deliverables:**
- `src/docshort/templates/import_export.py` — TemplateImportExport class
- `src/docshort/templates/template_manager.py` — Updated with import, export, version checking
- `src/docshort/templates/presets/` — 13 built-in YAML template files
- `test_template_import_export.py` — Import/export tests
- `test_template_presets.py` — Preset validation tests

**Tests (target: ~150, cumulative: ~510):**
- Import/export: byte round-trip, format handling, file round-trip (40)
- Import/export: error handling, duplicate detection (15)
- Import/export: determinism (5)
- Version compatibility: semver range parsing, satisfaction checking (20)
- Version compatibility: incompatible template handling (10)
- Built-in presets: all 13 presets validate correctly (25)
- Built-in presets: content structure matches expected type (20)
- User templates: directory loading, override behavior (15)
- TemplateManager: import_template, import_file, export_template, export_file (15)
- TemplateManager: validate_file (5)
- Integration: import → register → export → import round-trip (10)
- Integration: built-in preset discovery and loading (10)

**Acceptance criteria:**
1. `import_template()` parses YAML/JSON bytes and registers
2. `import_file()` reads file, detects format, parses, registers
3. `export_template()` serializes to YAML/JSON bytes
4. `export_file()` writes to file with correct format
5. Import/export round-trip preserves all data
6. Import rejects duplicate template IDs
7. Import validates template before registration
8. Schema version compatibility is checked during loading
9. Incompatible templates raise `TemplateCompatibilityError`
10. All 13 built-in presets validate correctly
11. Built-in presets have correct content structure per type
12. User templates are discovered from `user_directory`
13. User templates can override built-in templates
14. Import/export produces deterministic output (sorted keys)
15. All operations are deterministic

**Quality gates:** Same as Milestone 1, plus regression: Milestones 1-2 tests still pass.

**Dependencies:** Milestone 2.

---

### Milestone 4: Production Hardening, Performance, Documentation, Architecture Audit

**Objective:** Production hardening, performance benchmarks, full documentation, architecture audit, and production tests.

**Deliverables:**
- Performance benchmarks for large template sets (100+ templates)
- Full end-to-end integration tests
- Architecture boundary enforcement (AST-based import checking)
- Complete documentation and docstrings
- All documentation updates

**Tests (target: ~190, cumulative: ~700):**
- End-to-end: full lifecycle from discovery through import/export (20)
- Performance: large directory (100 templates) discovery < 100ms (5)
- Performance: search across 100 templates < 10ms (5)
- Performance: import 50 templates < 1s (5)
- Performance: export 50 templates < 500ms (5)
- Performance: serialization round-trip < 5ms per template (5)
- Architecture: forbidden imports audit for ALL modules (20)
- Architecture: no TODO/FIXME/HACK in source files (5)
- Determinism: repeated calls produce identical results (10)
- Public API contract: `__all__` complete and sorted (5)
- Module docstring content verification (5)
- Edge cases: very large content dicts, deeply nested structures (15)
- Edge cases: Unicode content, special characters in IDs (10)
- Regression: all Milestone 1-3 tests still pass (1)
- Integration: TemplateManager used by Script Generator pattern (10)
- Integration: TemplateManager used by Timeline Generator pattern (10)
- Integration: TemplateManager used by Renderer pattern (10)
- Error propagation: all error types, messages, attributes (15)
- Deep-copy verification: returned data never mutates registry (10)
- Thread safety: concurrent reads produce correct results (5)
- Configuration: all config keys, defaults, overrides (10)
- Content structure: all 7 template types documented and testable (15)

**Acceptance criteria:**
1. Large directory (100 templates) discovers in < 100ms
2. Search across 100 templates completes in < 10ms
3. All 700+ tests passing
4. No regressions from Milestones 1-3
5. All module quality gates pass
6. `__all__` is alphabetically sorted and complete
7. Architecture audit passes (no forbidden imports)
8. No TODO/FIXME/HACK in source files
9. All public methods have complete docstrings
10. All template types have documented content structure
11. Deterministic: repeated operations produce identical results
12. Deep-copy: returned data never mutates registry state
13. All error types produce meaningful messages
14. Configuration keys all documented and tested

**Quality gates:**
- `ruff check src/docshort/templates/` — All checks passed
- `ruff format --check src/docshort/templates/` — Already formatted
- `mypy --strict src/docshort/templates/` — Success: no issues found
- `pytest src/tests/` — 100% pass across all test files
- Performance: discovery < 100ms, search < 10ms, import < 1s
- `python -c "from docshort.templates import TemplateManager; m = TemplateManager(); print(m.count())"` — Executes without error

**Dependencies:** Milestone 3.

---

## 30. Test Plan

### Test Files

| File | Target Size | Content |
|---|---|---|
| `src/tests/test_template_models.py` | ~60 tests | Enums, frozen dataclasses, serialization, immutability, `__post_init__` |
| `src/tests/test_template_exceptions.py` | ~35 tests | Exception hierarchy, construction, attributes, catchability |
| `src/tests/test_template_validator.py` | ~50 tests | All 17 rule codes, metadata, content, variables, examples |
| `src/tests/test_template_discovery.py` | ~35 tests | Directory scanning, file detection, edge cases |
| `src/tests/test_template_loader.py` | ~30 tests | YAML/JSON parsing, format detection, error handling |
| `src/tests/test_template_registry.py` | ~30 tests | Registration, lookup, duplicate detection, filtering |
| `src/tests/test_template_search.py` | ~45 tests | Text search, filtering, pagination, determinism |
| `src/tests/test_template_import_export.py` | ~40 tests | Import/export round-trip, format handling, byte safety |
| `src/tests/test_template_manager.py` | ~105 tests | Orchestration, all public API methods, integration |
| `src/tests/test_template_presets.py` | ~30 tests | Built-in template validation, content structure |
| `src/tests/test_template_integration.py` | ~40 tests | Full lifecycle, filesystem, determinism integration |
| `src/tests/test_template_performance.py` | ~20 tests | Performance benchmarks, large datasets |
| `src/tests/test_template_architecture.py` | ~10 tests | Architecture boundary enforcement |
| **Total** | **~530** | |

### Test Section Organization (within test_template_manager.py)

```
===== SECTION 1: Module Structure =====
===== SECTION 2: Exception Hierarchy =====
===== SECTION 3: Public API (__all__) =====
===== SECTION 4: Enum Construction =====
===== SECTION 5: Model Construction & Serialization =====
===== SECTION 6: TemplateManager Constructor =====
===== SECTION 7: discover() =====
===== SECTION 8: discover_from() =====
===== SECTION 9: list_templates() =====
===== SECTION 10: list_by_type() =====
===== SECTION 11: get_template() =====
===== SECTION 12: get_metadata() =====
===== SECTION 13: register_template() =====
===== SECTION 14: unregister_template() =====
===== SECTION 15: validate_template() =====
===== SECTION 16: validate_file() =====
===== SECTION 17: import_template() =====
===== SECTION 18: import_file() =====
===== SECTION 19: export_template() =====
===== SECTION 20: export_file() =====
===== SECTION 21: search() =====
===== SECTION 22: search_text() =====
===== SECTION 23: filter() =====
===== SECTION 24: refresh() =====
===== SECTION 25: clear() / count() / has() =====
===== SECTION 26: Deep-Copy Verification =====
===== SECTION 27: Determinism =====
===== SECTION 28: Error Handling =====
===== SECTION 29: Architecture Boundaries =====
===== SECTION 30: Integration =====
```

---

## 31. Architecture Rules

1. **Generic** — Template Manager never imports any domain-specific module (script_generator, ai_director, renderer, narration, validate, timeline, workflow, planner, cache, project_manager, cli, plugins).
2. **Data Only** — Templates are structured data. The manager never interprets, executes, or acts on template content.
3. **No Execution** — The Template Manager never executes templates, modifies projects, generates AI content, renders media, or invokes workflows.
4. **No Singleton** — Each `TemplateManager` instance is independent. No class-level state.
5. **No Global Registry** — Registry is instance-scoped. No module-level registries.
6. **No Template Execution During Discovery** — Discovery reads file metadata only. No full loading during discover().
7. **Lazy Loading** — Templates are loaded on demand via `get_template()`.
8. **Deterministic Order** — All operations produce deterministic results (sorted by ID, then version).
9. **Deep-Copy Safety** — All returned template data is deep-copied to prevent mutation leakage.
10. **Immutable Metadata** — `TemplateMetadata` is a frozen dataclass. `TemplateState` is mutable (registration state).
11. **No Hidden State** — `TemplateManager` has no hidden instance state. All state is explicit (configuration and instance-scoped registry). No class-level state. No global state. No singletons.
12. **No Filesystem Writes Except Explicit** — The manager only writes files via `export_file()`. All other operations are read-only.
13. **Read-Only By Default** — The manager is read-only. Writes are explicit and limited to registration and export.
14. **Test-Verified Boundaries** — Architecture rules are enforced via automated tests (AST parsing, import checking).
15. **No Logging in Core** — Logging is deferred to a cross-cutting concern.
16. **No Retry Logic** — Template loading has no retries. Failed loads are recorded and reported.
17. **Safe YAML** — All YAML parsing uses `yaml.safe_load()` to prevent arbitrary code execution.
18. **Thread Safety** — The manager is designed for single-threaded pipeline use. Concurrent reads are safe; concurrent writes require external synchronization.

---

## 32. Risks

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| **Template schema changes during development** | High — consuming modules reference specific content keys | Medium | schema_version compatibility checking; consuming modules validate content themselves |
| **Cross-module content coupling** | Medium | Low | Strict import rule: templates/ imports nothing from domain modules; content is opaque dict |
| **Performance with large template sets** | Medium — 100+ templates | Low | Target: discover < 100ms, search < 10ms; in-memory operations only after loading |
| **YAML deserialization vulnerabilities** | High | Low | Use `yaml.safe_load()` exclusively; no `yaml.load()` with unsafe loaders |
| **Template ID collisions between built-in and user** | Low — user may override built-in | Low | User templates take precedence; built-in can be unregistered |
| **Content structure drift between template types** | Medium — consuming modules expect specific content keys | Medium | Document expected content structure; consuming modules validate their own content |
| **Determinism across platforms** | Low — file path separators, locale | Low | Use `pathlib.Path` for all paths; avoid locale-dependent comparisons |
| **Scope creep: template manager grows into a workflow engine** | Medium | Low | Strict non-responsibilities section; architecture audit prevents domain logic |

---

## 33. Future Extensions

1. **Template Inheritance** — Templates can extend other templates, inheriting and overriding content fields
2. **Template Composition** — Combine multiple templates into a single template (merge content)
3. **Template Marketplace** — Discover and install templates from a central repository
4. **Template Hot-Reloading** — Reload templates from disk without restarting the application
5. **Template Variables** — Runtime variable substitution in template content (already stubbed in model)
6. **Template Examples** — Built-in example data for each template type (already stubbed in model)
7. **Template Collections** — Group related templates into named collections (model exists, API pending)
8. **Remote Template Loading** — Load templates from URLs or package registries
9. **Template Versioning UI** — Browser-based template version management
10. **Template Testing Utilities** — Built-in test helpers for template authors
11. **Template Analytics** — Track template usage, popularity, error rates
12. **Template Auto-Update** — Automatically update templates to latest compatible version
13. **Template Validation Plugins** — Allow plugins to register custom validation rules
14. **Template Migration Scripts** — Version-specific migration logic for template content
15. **Template Diff** — Compare two template versions and report content differences

---

## 34. Recommended Next Step

1. This specification is now **DRAFT** — awaiting self-review and CTO review.
2. Self-review: verify no architectural contradictions, no missing sections, consistent terminology.
3. **Platform CTO** reviews the specification for architectural integrity.
4. **Platform Engineer** implements **Milestone 1** (Core Models, Validator, Registry, Public API):
   - Create the source files in `src/docshort/templates/`
   - Implement all models, enums, exceptions, validator, registry
   - Implement `TemplateManager` with core registration and lookup API
   - Write ~180 tests
   - Pass all quality gates
5. **QA Reviewer** validates against Milestone 1 acceptance criteria.
6. **Performance Reviewer** validates no regressions and acceptable performance.
7. Repeat for Milestones 2, 3, and 4.
8. Update `MODULES.md` section 19 with the final public API.
9. Update `CHANGELOG.md` with TASK-016 completion entry.

---

*End of specification.*
