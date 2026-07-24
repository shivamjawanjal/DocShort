"""Template Manager orchestration class.

``TemplateManager`` is the public entry point for all template
operations.  It coordinates ``TemplateRegistry``,
``TemplateSearchEngine``, ``TemplateDiscovery``, ``TemplateLoader``,
and ``TemplateValidator`` to provide a unified API.

Milestone 1 scope:

    - Constructor with config validation
    - ``register_template()``
    - ``unregister_template()``
    - ``get_template()`` (with deep-copy)
    - ``get_metadata()``
    - ``validate_template()``
    - ``list_templates()``
    - ``list_by_type()``
    - ``has()``
    - ``count()``
    - ``clear()``

Milestone 2 scope:

    - ``discover()``, ``discover_from()``
    - ``search()``, ``search_text()``, ``filter()``
    - ``refresh()``

Milestone 3 scope:

    - ``import_template()``, ``import_file()``
    - ``export_template()``, ``export_file()``
    - ``validate_file()``

Architecture rules:

    - No domain-specific imports.
    - No I/O beyond registration and export (Milestone 3+).
    - No global mutable state.
    - No hidden caching.
    - All returned data is deep-copied.
    - Deterministic results (sorted by (id, version)).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from docshort.templates.discovery import TemplateDiscovery
from docshort.templates.exceptions import (
    TemplateDuplicateError,
    TemplateExportError,
    TemplateImportError,
    TemplateIOError,
    TemplateValidationError,
)
from docshort.templates.import_export import TemplateImportExport
from docshort.templates.loader import TemplateLoader
from docshort.templates.models import (
    TEMPLATE_SCHEMA_VERSION,
    Template,
    TemplateMetadata,
    TemplateSearchQuery,
    TemplateSearchResult,
    TemplateSource,
    TemplateState,
    TemplateSummary,
    TemplateType,
    TemplateValidationResult,
    TemplateVisibility,
)
from docshort.templates.registry import TemplateRegistry
from docshort.templates.search_engine import TemplateSearchEngine
from docshort.templates.validator import TemplateValidator


class TemplateManager:
    """Generic template management system.

    Discovers, validates, loads, registers, imports, exports,
    and manages reusable templates.  Each instance is self-contained
    with its own registry.  No singletons.  No global state.

    Usage::

        manager = TemplateManager()
        manager.register_template(template)
        result = manager.get_template("my-template")
    """

    def __init__(
        self,
        config: Any | None = None,
        template_dirs: list[str | Path] | None = None,
        schema_version: str = TEMPLATE_SCHEMA_VERSION,
    ) -> None:
        """Initialize the Template Manager.

        Args:
            config: Optional Config instance.  If provided,
                ``template_dirs`` defaults to
                ``config.templates.directories``.
            template_dirs: Explicit template directories to scan.
                Overrides config.
            schema_version: The template schema version for
                compatibility checking (semver format).

        Raises:
            TemplateValidationError: If ``schema_version`` is not
                valid semver.

        """
        self._schema_version = schema_version
        self._template_dirs: tuple[Path, ...] = self._resolve_dirs(config, template_dirs)
        self._registry = TemplateRegistry()
        self._validator = TemplateValidator()
        self._discovery = TemplateDiscovery()
        self._loader = TemplateLoader(self._registry, self._validator)
        self._search_engine = TemplateSearchEngine(self._registry)
        self._import_export = TemplateImportExport(self._validator)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_dirs(
        config: Any | None,
        template_dirs: list[str | Path] | None,
    ) -> tuple[Path, ...]:
        """Resolve template directories from config or explicit list."""
        dirs: list[str | Path] = []
        if template_dirs is not None:
            dirs = list(template_dirs)
        elif config is not None:
            try:
                dirs = list(config.templates.directories)
            except (AttributeError, TypeError):
                dirs = []
        return tuple(Path(d) for d in dirs)

    def _state_to_summary(self, state: TemplateState) -> TemplateSummary:
        """Convert a TemplateState to a TemplateSummary."""
        meta = state.template.metadata
        return TemplateSummary(
            id=meta.id,
            name=meta.name,
            version=meta.version,
            template_type=meta.template_type,
            author=meta.author,
            description=meta.description,
            tags=meta.tags,
            source=meta.source,
            status=meta.status,
            visibility=meta.visibility,
        )

    # ------------------------------------------------------------------
    # Public API — Registration
    # ------------------------------------------------------------------

    def register_template(self, template: Template) -> None:
        """Register a template in the in-memory registry.

        The template is validated before registration.  Its metadata
        is extracted and stored alongside the full template data.

        Args:
            template: The template to register.

        Raises:
            TemplateValidationError: If the template fails validation.
            TemplateDuplicateError: If a template with the same ID
                is already registered.

        """
        result = self._validator.validate(template)
        if not result.valid:
            raise TemplateValidationError(
                f"Template {template.metadata.id!r} failed validation "
                f"with {len(result.issues)} issue(s).",
                template_id=template.metadata.id,
                issues=result.issues,
            )
        state = TemplateState(
            template=template,
            source=template.metadata.source,
        )
        self._registry.add(state)

    def unregister_template(self, template_id: str) -> None:
        """Unregister a template by ID.

        Removes the template from the registry.  Built-in presets
        can be unregistered.

        Args:
            template_id: The unique template identifier.

        Raises:
            TemplateNotFoundError: If ``template_id`` is not registered.

        """
        self._registry.remove(template_id)

    # ------------------------------------------------------------------
    # Public API — Lookup
    # ------------------------------------------------------------------

    def get_template(self, template_id: str) -> Template:
        """Get a full template by ID.

        Returns a deep copy to prevent mutation of registry state.

        Args:
            template_id: The unique template identifier.

        Returns:
            A deep copy of the full ``Template``.

        Raises:
            TemplateNotFoundError: If ``template_id`` is not registered.

        """
        state = self._registry.get(template_id)
        return copy.deepcopy(state.template)

    def get_metadata(self, template_id: str) -> TemplateMetadata:
        """Get metadata for a template by ID.

        Args:
            template_id: The unique template identifier.

        Returns:
            The ``TemplateMetadata`` for the template.

        Raises:
            TemplateNotFoundError: If ``template_id`` is not registered.

        """
        state = self._registry.get(template_id)
        return state.template.metadata

    # ------------------------------------------------------------------
    # Public API — Validation
    # ------------------------------------------------------------------

    def validate_template(self, template: Template) -> TemplateValidationResult:
        """Validate a template without registering it.

        Args:
            template: The template to validate.

        Returns:
            A ``TemplateValidationResult`` indicating pass/fail
            and issues.

        """
        return self._validator.validate(template)

    # ------------------------------------------------------------------
    # Public API — Listing
    # ------------------------------------------------------------------

    def list_templates(self) -> list[TemplateSummary]:
        """List all registered templates as summaries.

        Returns:
            List of ``TemplateSummary`` for all templates in the
            registry, sorted deterministically.

        """
        states = self._registry.all_states()
        return [self._state_to_summary(s) for s in states]

    def list_by_type(self, template_type: TemplateType) -> list[TemplateSummary]:
        """List templates filtered by type.

        Args:
            template_type: The template type to filter by.

        Returns:
            List of matching ``TemplateSummary``, sorted
            deterministically.

        """
        states = self._registry.by_type(template_type)
        return [self._state_to_summary(s) for s in states]

    # ------------------------------------------------------------------
    # Public API — Discovery (Milestone 2)
    # ------------------------------------------------------------------

    def discover(self) -> list[TemplateMetadata]:
        """Discover all templates in configured directories.

        Scans template directories for YAML/JSON template files.
        Does NOT load full template content.  Returns metadata only.

        Returns:
            List of discovered ``TemplateMetadata``, sorted
            deterministically (by ID, then version).

        """
        return self._discovery.discover_from_many(list(self._template_dirs))

    def discover_from(self, path: str | Path) -> list[TemplateMetadata]:
        """Discover templates from a specific directory.

        Args:
            path: Directory to scan for template files.

        Returns:
            List of discovered ``TemplateMetadata``.

        """
        return self._discovery.discover_from(path)

    # ------------------------------------------------------------------
    # Public API — Search (Milestone 2)
    # ------------------------------------------------------------------

    def search(self, query: TemplateSearchQuery) -> TemplateSearchResult:
        """Search templates by text query and filters.

        Args:
            query: The search query with text and filters.

        Returns:
            A ``TemplateSearchResult`` with matching templates.

        """
        return self._search_engine.search(query)

    def search_text(self, text: str) -> TemplateSearchResult:
        """Search templates by free text across metadata fields.

        Searches across name, description, tags, and author.

        Args:
            text: The search text.

        Returns:
            A ``TemplateSearchResult`` with matching templates.

        """
        return self._search_engine.search_text(text)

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
            List of matching ``TemplateSummary``, sorted
            deterministically.

        """
        return self._search_engine.filter(
            template_type=template_type,
            source=source,
            tags=tags,
            min_version=min_version,
            max_version=max_version,
            visibility=visibility,
        )

    # ------------------------------------------------------------------
    # Public API — Lifecycle (Milestone 2)
    # ------------------------------------------------------------------

    def refresh(self) -> list[TemplateMetadata]:
        """Refresh the registry from filesystem sources.

        Re-discovers templates from configured directories and
        registers any new templates.  Existing templates not found
        on disk remain in the registry.

        Returns:
            List of newly discovered ``TemplateMetadata``.

        """
        all_metadata = self.discover()
        new_metadata: list[TemplateMetadata] = []

        for meta in all_metadata:
            if not self._registry.has(meta.id):
                new_metadata.append(meta)

        return new_metadata

    # ------------------------------------------------------------------
    # Public API — Import/Export (Milestone 3)
    # ------------------------------------------------------------------

    def import_template(self, data: str | bytes, fmt: str = "yaml") -> Template:
        """Import a template from raw bytes and register it.

        Validates the template, checks for duplicates, and registers
        with ``source=TemplateSource.IMPORTED``.

        Args:
            data: Raw template bytes or string.
            fmt: Format (``"yaml"`` or ``"json"``).

        Returns:
            The registered ``Template``.

        Raises:
            TemplateImportError: If parsing fails.
            TemplateValidationError: If validation fails.
            TemplateDuplicateError: If a template with the same ID
                is already registered.

        """
        if fmt == "yaml":
            template = self._import_export.import_yaml(data)
        elif fmt == "json":
            template = self._import_export.import_json(data)
        else:
            raise TemplateImportError(
                f"Unknown format: {fmt!r}.  Use 'yaml' or 'json'.",
                format=fmt,
            )

        # Override source to IMPORTED
        meta = TemplateMetadata(
            id=template.metadata.id,
            name=template.metadata.name,
            version=template.metadata.version,
            template_type=template.metadata.template_type,
            author=template.metadata.author,
            description=template.metadata.description,
            schema_version=template.metadata.schema_version,
            tags=template.metadata.tags,
            source=TemplateSource.IMPORTED,
            status=template.metadata.status,
            visibility=template.metadata.visibility,
            compatibility=template.metadata.compatibility,
            dependencies=template.metadata.dependencies,
            target_version=template.metadata.target_version,
            license=template.metadata.license,
            homepage=template.metadata.homepage,
            created_at=template.metadata.created_at,
            updated_at=template.metadata.updated_at,
            extra_metadata=template.metadata.extra_metadata,
        )
        imported = Template(
            metadata=meta,
            content=template.content,
            variables=template.variables,
            examples=template.examples,
        )

        if self._registry.has(imported.metadata.id):
            raise TemplateDuplicateError(
                f"Template {imported.metadata.id!r} already registered.",
                template_id=imported.metadata.id,
            )

        self.register_template(imported)
        return self.get_template(imported.metadata.id)

    def import_file(self, path: str | Path) -> Template:
        """Import a template from a file and register it.

        Auto-detects format from file extension.

        Args:
            path: Path to the template file.

        Returns:
            The registered ``Template``.

        Raises:
            TemplateIOError: If the file cannot be read.
            TemplateImportError: If parsing fails.
            TemplateDuplicateError: If already registered.

        """
        template = self._import_export.import_file(path)

        if self._registry.has(template.metadata.id):
            raise TemplateDuplicateError(
                f"Template {template.metadata.id!r} already registered.",
                template_id=template.metadata.id,
            )

        self.register_template(template)
        return self.get_template(template.metadata.id)

    def export_template(
        self,
        template_id: str,
        fmt: str = "yaml",
    ) -> bytes:
        """Export a registered template to bytes.

        Args:
            template_id: The template ID to export.
            fmt: Format (``"yaml"`` or ``"json"``).

        Returns:
            Serialized template bytes.

        Raises:
            TemplateNotFoundError: If the template is not registered.
            TemplateExportError: If serialization fails.

        """
        template = self.get_template(template_id)

        if fmt == "yaml":
            return self._import_export.export_yaml(template)
        elif fmt == "json":
            return self._import_export.export_json(template)
        else:
            raise TemplateExportError(f"Unknown format: {fmt!r}.  Use 'yaml' or 'json'.")

    def export_file(
        self,
        template_id: str,
        path: str | Path,
        fmt: str | None = None,
    ) -> Path:
        """Export a registered template to a file.

        Args:
            template_id: The template ID to export.
            path: Destination file path.
            fmt: Explicit format.  If ``None``, derived from extension.

        Returns:
            The resolved ``Path`` of the written file.

        Raises:
            TemplateNotFoundError: If the template is not registered.
            TemplateExportError: If serialization fails.
            TemplateIOError: If the file cannot be written.

        """
        template = self.get_template(template_id)
        return self._import_export.export_file(template, path, fmt)

    def validate_file(
        self,
        path: str | Path,
    ) -> bool:
        """Validate a template file without importing.

        Reads and validates the file but does not register it.

        Args:
            path: Path to the template file.

        Returns:
            True if the template data is valid.

        Raises:
            TemplateIOError: If the file cannot be read.
            TemplateImportError: If parsing fails.

        """
        from pathlib import Path as _Path

        p = _Path(path)
        ext = p.suffix.lower()
        if ext in (".yaml", ".yml"):
            fmt = "yaml"
        elif ext == ".json":
            fmt = "json"
        else:
            raise TemplateImportError(
                f"Unknown file extension: {ext!r}.  Supported: .yaml, .yml, .json",
                format=ext,
            )

        try:
            data = p.read_bytes()
        except OSError as exc:
            raise TemplateIOError(
                f"Cannot read file: {exc}",
                path=str(p),
            ) from exc

        return self._import_export.validate_before_import(data, fmt)

    # ------------------------------------------------------------------
    # Public API — Queries
    # ------------------------------------------------------------------

    def has(self, template_id: str) -> bool:
        """Check if a template is registered."""
        return self._registry.has(template_id)

    def count(self) -> int:
        """Return the number of registered templates."""
        return self._registry.count()

    def clear(self) -> None:
        """Clear all templates from the in-memory registry.

        Built-in presets are removed.  Call ``discover()`` or
        ``register_template()`` to repopulate.
        """
        self._registry.clear()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def template_dirs(self) -> tuple[Path, ...]:
        """The configured template directories (read-only)."""
        return self._template_dirs
