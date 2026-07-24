"""Built-in template management.

``BuiltinTemplates`` provides read-only access to the 13 preset
templates shipped with DocShort.  User templates override built-ins
with the same ID.

Architecture rules:

    - No domain-specific imports.
    - Read-only filesystem access (no writes).
    - No global mutable state.
    - No hidden caching.
"""

from __future__ import annotations

import logging
from pathlib import Path

from docshort.templates.discovery import TemplateDiscovery
from docshort.templates.exceptions import (
    TemplateCompatibilityError,
    TemplateNotFoundError,
)
from docshort.templates.loader import TemplateLoader
from docshort.templates.models import (
    Template,
    TemplateMetadata,
    TemplateSource,
)
from docshort.templates.registry import TemplateRegistry
from docshort.templates.validator import TemplateValidator
from docshort.templates.versioning import VersionChecker

logger = logging.getLogger(__name__)

# The directory containing built-in YAML template files.
# This module lives at docshort/templates/builtin.py, so the
# data files are in docshort/templates/builtin/.
_BUILTIN_DIR_NAME: str = "builtin"

# User-specified built-in template IDs (canonical order).
BUILTIN_TEMPLATE_IDS: tuple[str, ...] = (
    "blank",
    "cinematic",
    "documentary",
    "educational",
    "motivational",
    "news",
    "podcast",
    "presentation",
    "product-review",
    "slideshow",
    "storytelling",
    "tutorial",
    "youtube-short",
)


class BuiltinTemplates:
    """Read-only access to built-in preset templates.

    Discovers, validates, and loads the 13 built-in templates
    shipped with DocShort.  Templates are loaded on demand from
    YAML files in the ``builtin/`` subdirectory.

    Built-in templates have ``source=TemplateSource.BUILTIN`` and
    ``visibility=TemplateVisibility.PUBLIC``.

    Usage::

        builtins = BuiltinTemplates()
        ids = builtins.list_ids()  # ["blank", "cinematic", ...]
        template = builtins.load("youtube-short")
    """

    def __init__(
        self,
        schema_version: str = "1.0.0",
        registry: TemplateRegistry | None = None,
    ) -> None:
        """Initialise built-in template manager.

        Args:
            schema_version: The manager's schema version for
                compatibility checking.
            registry: Optional shared ``TemplateRegistry``.  If ``None``,
                a new internal registry is created.

        """
        self._builtin_dir = self._resolve_builtin_dir()
        self._version_checker = VersionChecker(schema_version)
        self._validator = TemplateValidator()
        self._discovery = TemplateDiscovery()
        self._loader = TemplateLoader(
            registry or TemplateRegistry(),
            self._validator,
        )
        self._schema_version = schema_version

    @property
    def builtin_dir(self) -> Path:
        """The resolved path to the built-in templates directory."""
        return self._builtin_dir

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------

    def discover(self) -> list[TemplateMetadata]:
        """Discover all built-in templates.

        Returns:
            List of ``TemplateMetadata`` for each discovered
            built-in template, sorted by ID.

        """
        metadata = self._discovery.discover_from(self._builtin_dir)
        valid: list[TemplateMetadata] = []
        for meta in metadata:
            path = self._resolve_path(meta.id)
            try:
                self._validate_schema(path)
                valid.append(meta)
            except TemplateCompatibilityError as exc:
                logger.warning("Skipping built-in %s: %s", meta.id, exc)
                continue
        return sorted(valid, key=lambda m: m.id)

    # ------------------------------------------------------------------
    # Listing
    # ------------------------------------------------------------------

    def list_ids(self) -> tuple[str, ...]:
        """List all built-in template IDs.

        Returns:
            Tuple of built-in template ID strings, sorted.

        """
        return tuple(sorted(BUILTIN_TEMPLATE_IDS))

    def get_metadata(self, template_id: str) -> TemplateMetadata:
        """Get metadata for a specific built-in template.

        Args:
            template_id: The built-in template ID.

        Returns:
            The ``TemplateMetadata`` for the template.

        Raises:
            TemplateNotFoundError: If the built-in template is not found.

        """
        path = self._resolve_path(template_id)
        if not path.exists():
            raise TemplateNotFoundError(
                f"Built-in template not found: {template_id!r}",
                template_id=template_id,
            )
        self._validate_schema(path)
        metadata_list = self._discovery.discover_from(self._builtin_dir)
        for meta in metadata_list:
            if meta.id == template_id:
                return meta
        raise TemplateNotFoundError(
            f"Built-in template metadata not found: {template_id!r}",
            template_id=template_id,
        )

    def get_all_metadata(self) -> list[TemplateMetadata]:
        """Get metadata for all built-in templates.

        Returns:
            List of ``TemplateMetadata``, sorted by ID.

        """
        return self.discover()

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load(self, template_id: str) -> Template:
        """Load a specific built-in template.

        Validates schema compatibility and returns a deep copy.

        Args:
            template_id: The built-in template ID.

        Returns:
            A deep-copied ``Template`` with
            ``source=TemplateSource.BUILTIN``.

        Raises:
            TemplateNotFoundError: If the template is not found.
            TemplateCompatibilityError: If schema version is
                incompatible.

        """
        path = self._resolve_path(template_id)
        if not path.exists():
            raise TemplateNotFoundError(
                f"Built-in template not found: {template_id!r}",
                template_id=template_id,
            )
        self._validate_schema(path)
        state = self._loader.load_file(path, source=TemplateSource.BUILTIN)
        return state.template

    def load_all(self) -> list[Template]:
        """Load all built-in templates.

        Returns:
            List of ``Template`` objects, sorted by ID.

        """
        templates: list[Template] = []
        for template_id in sorted(BUILTIN_TEMPLATE_IDS):
            try:
                template = self.load(template_id)
                templates.append(template)
            except Exception as exc:
                logger.warning("Failed to load built-in %s: %s", template_id, exc)
                continue
        return templates

    # ------------------------------------------------------------------
    # Path resolution
    # ------------------------------------------------------------------

    def get_builtins_path(self) -> Path:
        """Return the path to the built-in templates directory."""
        return self._builtin_dir

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_builtin_dir() -> Path:
        """Resolve the built-in templates directory path."""
        return Path(__file__).parent / _BUILTIN_DIR_NAME

    def _resolve_path(self, template_id: str) -> Path:
        """Resolve a template ID to its YAML file path."""
        return self._builtin_dir / f"{template_id}.yaml"

    def _validate_schema(self, path: Path) -> None:
        """Validate schema compatibility for a template file."""
        try:
            import yaml
        except ImportError:
            return

        try:
            raw_bytes = path.read_bytes()
            data = yaml.safe_load(raw_bytes)
            if isinstance(data, dict):
                meta = data.get("metadata", {})
                if isinstance(meta, dict):
                    schema_version = str(meta.get("schema_version", ">=1.0.0"))
                    self._version_checker.check(schema_version)
        except TemplateCompatibilityError:
            raise
        except Exception as exc:
            logger.warning("Schema validation skipped for %s: %s", path.name, exc)
