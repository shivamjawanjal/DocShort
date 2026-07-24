"""Template import and export operations.

``TemplateImportExport`` handles serialization and deserialization
of templates between YAML/JSON bytes and ``Template`` objects.

All operations produce deep copies — no shared references between
the registry and exported/imported data.

Architecture rules:

    - No domain-specific imports.
    - No I/O beyond ``import_file()`` and ``export_file()``.
    - No global mutable state.
    - No hidden caching.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

from docshort.templates.exceptions import (
    TemplateExportError,
    TemplateImportError,
    TemplateIOError,
    TemplateValidationError,
)
from docshort.templates.models import (
    Template,
    TemplateMetadata,
)
from docshort.templates.validator import TemplateValidator

logger = logging.getLogger(__name__)


class TemplateImportExport:
    """Import and export templates as YAML or JSON.

    Produces deterministic, sorted-key serialization.  All data
    is deep-copied on import and export to prevent shared references.

    Usage::

        io = TemplateImportExport(validator)
        template = io.import_yaml(raw_bytes)
        exported = io.export_yaml(template)
    """

    def __init__(self, validator: TemplateValidator | None = None) -> None:
        """Initialise with an optional validator.

        Args:
            validator: Optional ``TemplateValidator`` for pre-registration
                validation during import.  If ``None``, validation is
                skipped during import.

        """
        self._validator = validator or TemplateValidator()

    # ------------------------------------------------------------------
    # Import — bytes in
    # ------------------------------------------------------------------

    def import_yaml(self, data: str | bytes) -> Template:
        """Import a template from YAML bytes.

        Args:
            data: Raw YAML bytes or string.

        Returns:
            A new ``Template`` with deep-copied data.

        Raises:
            TemplateImportError: If YAML parsing fails or required
                sections are missing.

        """
        try:
            import yaml
        except ImportError as exc:
            raise TemplateImportError(
                "PyYAML is required for YAML import.  Install with: pip install pyyaml",
                format="yaml",
            ) from exc

        try:
            raw = yaml.safe_load(data)
        except Exception as exc:
            raise TemplateImportError(
                f"YAML parse error: {exc}",
                format="yaml",
            ) from exc

        if not isinstance(raw, dict):
            raise TemplateImportError(
                f"Expected a YAML mapping, got {type(raw).__name__}",
                format="yaml",
            )

        return self._parse_dict(raw, "yaml")

    def import_json(self, data: str | bytes) -> Template:
        """Import a template from JSON bytes.

        Args:
            data: Raw JSON bytes or string.

        Returns:
            A new ``Template`` with deep-copied data.

        Raises:
            TemplateImportError: If JSON parsing fails or required
                sections are missing.

        """
        try:
            raw = json.loads(data)
        except Exception as exc:
            raise TemplateImportError(
                f"JSON parse error: {exc}",
                format="json",
            ) from exc

        if not isinstance(raw, dict):
            raise TemplateImportError(
                f"Expected a JSON object, got {type(raw).__name__}",
                format="json",
            )

        return self._parse_dict(raw, "json")

    def import_file(self, path: str | Path) -> Template:
        """Import a template from a file.

        Auto-detects format from file extension:
        ``.yaml`` / ``.yml`` → YAML, ``.json`` → JSON.

        Args:
            path: Path to the template file.

        Returns:
            A new ``Template`` with deep-copied data.

        Raises:
            TemplateIOError: If the file cannot be read.
            TemplateImportError: If parsing fails.

        """
        p = Path(path)
        try:
            raw_bytes = p.read_bytes()
        except OSError as exc:
            raise TemplateIOError(
                f"Cannot read file: {exc}",
                path=str(p),
            ) from exc

        ext = p.suffix.lower()
        if ext in (".yaml", ".yml"):
            return self.import_yaml(raw_bytes)
        elif ext == ".json":
            return self.import_json(raw_bytes)
        else:
            raise TemplateImportError(
                f"Unknown file extension: {ext!r}.  Supported: .yaml, .yml, .json",
                format=ext,
            )

    # ------------------------------------------------------------------
    # Export — bytes out
    # ------------------------------------------------------------------

    def export_yaml(self, template: Template) -> bytes:
        """Export a template as YAML bytes.

        Produces deterministic serialization with sorted keys.

        Args:
            template: The template to export.

        Returns:
            YAML bytes.

        Raises:
            TemplateExportError: If YAML serialization fails.

        """
        try:
            import yaml
        except ImportError as exc:
            raise TemplateExportError(
                "PyYAML is required for YAML export.  Install with: pip install pyyaml"
            ) from exc

        data = copy.deepcopy(template.to_dict())
        try:
            raw: str = yaml.dump(
                data,
                default_flow_style=False,
                sort_keys=True,
                allow_unicode=True,
            )
            return raw.encode("utf-8")
        except Exception as exc:
            raise TemplateExportError(f"YAML serialization error: {exc}") from exc

    def export_json(self, template: Template) -> bytes:
        """Export a template as JSON bytes.

        Produces deterministic serialization with sorted keys
        and 2-space indentation.

        Args:
            template: The template to export.

        Returns:
            JSON bytes.

        Raises:
            TemplateExportError: If JSON serialization fails.

        """
        data = copy.deepcopy(template.to_dict())
        try:
            raw = json.dumps(data, sort_keys=True, indent=2)
            return raw.encode("utf-8")
        except Exception as exc:
            raise TemplateExportError(f"JSON serialization error: {exc}") from exc

    def export_file(
        self,
        template: Template,
        path: str | Path,
        fmt: str | None = None,
    ) -> Path:
        """Export a template to a file.

        Auto-detects format from file extension if ``fmt`` is not given.
        Creates parent directories if they don't exist.

        Args:
            template: The template to export.
            path: Destination file path.
            fmt: Explicit format (``"yaml"`` or ``"json"``).
                If ``None``, derived from extension.

        Returns:
            The resolved ``Path`` of the written file.

        Raises:
            TemplateExportError: If format is unknown or serialization fails.
            TemplateIOError: If the file cannot be written.

        """
        p = Path(path)

        if fmt is None:
            ext = p.suffix.lower()
            if ext in (".yaml", ".yml"):
                fmt = "yaml"
            elif ext == ".json":
                fmt = "json"
            else:
                raise TemplateExportError(
                    f"Cannot determine format from extension {ext!r}.  "
                    f"Specify fmt='yaml' or fmt='json'."
                )

        if fmt == "yaml":
            raw = self.export_yaml(template)
        elif fmt == "json":
            raw = self.export_json(template)
        else:
            raise TemplateExportError(f"Unknown format: {fmt!r}.  Use 'yaml' or 'json'.")

        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        except OSError as exc:
            raise TemplateIOError(
                f"Cannot write file: {exc}",
                path=str(p),
            ) from exc

        return p

    # ------------------------------------------------------------------
    # Round-trip
    # ------------------------------------------------------------------

    def round_trip(
        self,
        template: Template,
        fmt: str = "yaml",
    ) -> Template:
        """Export and re-import a template to verify round-trip.

        Useful for testing serialization fidelity.

        Args:
            template: The template to round-trip.
            fmt: Format to use (``"yaml"`` or ``"json"``).

        Returns:
            A new ``Template`` reconstructed from the serialized data.

        """
        if fmt == "yaml":
            raw = self.export_yaml(template)
            return self.import_yaml(raw)
        elif fmt == "json":
            raw = self.export_json(template)
            return self.import_json(raw)
        else:
            raise TemplateExportError(f"Unknown format: {fmt!r}.  Use 'yaml' or 'json'.")

    # ------------------------------------------------------------------
    # Validation before import
    # ------------------------------------------------------------------

    def validate_before_import(self, data: str | bytes, fmt: str = "yaml") -> bool:
        """Validate template data without importing.

        Parses the data and validates the resulting template.
        Does NOT register in any registry.

        Args:
            data: Raw template bytes or string.
            fmt: Format (``"yaml"`` or ``"json"``).

        Returns:
            True if the template data is valid.

        Raises:
            TemplateImportError: If parsing fails.

        """
        if fmt == "yaml":
            template = self.import_yaml(data)
        elif fmt == "json":
            template = self.import_json(data)
        else:
            raise TemplateImportError(
                f"Unknown format: {fmt!r}",
                format=fmt,
            )

        result = self._validator.validate(template)
        return result.valid

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _parse_dict(self, raw: dict[str, Any], fmt: str) -> Template:
        """Parse a raw dict into a Template with deep copies."""
        meta_raw = raw.get("metadata")
        if not isinstance(meta_raw, dict):
            raise TemplateImportError(
                f"Missing or invalid 'metadata' section (got {type(meta_raw).__name__})",
                format=fmt,
            )

        content_raw = raw.get("content")
        if not isinstance(content_raw, dict) or not content_raw:
            raise TemplateImportError(
                "Missing or empty 'content' section",
                format=fmt,
            )

        variables_raw = raw.get("variables")
        examples_raw = raw.get("examples")

        template = Template(
            metadata=TemplateMetadata.from_dict(meta_raw),
            content=copy.deepcopy(content_raw),
            variables=copy.deepcopy(variables_raw) if isinstance(variables_raw, dict) else None,
            examples=copy.deepcopy(examples_raw) if isinstance(examples_raw, dict) else None,
        )

        result = self._validator.validate(template)
        if not result.valid:
            raise TemplateValidationError(
                f"Imported template {template.metadata.id!r} failed validation "
                f"with {len(result.issues)} issue(s).",
                template_id=template.metadata.id,
                issues=result.issues,
            )

        return template
