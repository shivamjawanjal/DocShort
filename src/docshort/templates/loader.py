"""Template Manager file loading engine.

``TemplateLoader`` reads YAML/JSON template files from disk,
parses them into ``Template`` instances, and registers them
in the ``TemplateRegistry``.  Loading includes schema validation
and error recording.

Architecture rules:

    - No domain-specific imports.
    - No I/O beyond filesystem reads.
    - No global mutable state.
    - No hidden caching.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import yaml

from docshort.templates.exceptions import (
    TemplateImportError,
    TemplateIOError,
    TemplateValidationError,
)
from docshort.templates.models import (
    TEMPLATE_FILE_EXTENSIONS,
    Template,
    TemplateMetadata,
    TemplateSource,
    TemplateState,
)
from docshort.templates.registry import TemplateRegistry
from docshort.templates.validator import TemplateValidator


class TemplateLoader:
    """Load template files from disk into the registry.

    ``TemplateLoader`` reads YAML/JSON files, parses them into
    ``Template`` instances, validates them, and stores them in a
    ``TemplateRegistry``.

    Usage::

        loader = TemplateLoader(registry, validator)
        state = loader.load_file("/path/to/template.yaml")
    """

    def __init__(
        self,
        registry: TemplateRegistry,
        validator: TemplateValidator,
    ) -> None:
        """Initialize the loader.

        Args:
            registry: The template registry to store loaded templates.
            validator: The validator for schema checking.

        """
        self._registry = registry
        self._validator = validator

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_file(
        self,
        file_path: str | Path,
        source: TemplateSource = TemplateSource.USER,
    ) -> TemplateState:
        """Load a single template file and register it.

        Reads the file, parses YAML or JSON, extracts metadata
        and content, validates the template, and registers it
        in the registry.

        Args:
            file_path: Path to the template file.
            source: The source to attribute to the template.

        Returns:
            The registered ``TemplateState``.

        Raises:
            TemplateIOError: If the file cannot be read.
            TemplateImportError: If parsing fails.
            TemplateValidationError: If validation fails.

        """
        path = Path(file_path)
        template = self._read_and_parse(path)
        return self._validate_and_register(template, source, str(path))

    def load_file_safe(
        self,
        file_path: str | Path,
        source: TemplateSource = TemplateSource.USER,
    ) -> TemplateState | None:
        """Load a template file, recording errors instead of raising.

        Same as ``load_file`` but catches all errors and records them
        in the ``TemplateState``.  Returns ``None`` only if the file
        does not exist or is not a file.

        Args:
            file_path: Path to the template file.
            source: The source to attribute to the template.

        Returns:
            The ``TemplateState`` (with error details if loading
            failed), or ``None`` if the file does not exist.

        """
        path = Path(file_path)
        if not path.is_file():
            return None

        try:
            return self.load_file(path, source=source)
        except (TemplateIOError, TemplateImportError, TemplateValidationError) as exc:
            # Create an error state for the file
            start = time.perf_counter()
            try:
                template = self._read_and_parse(path)
                elapsed = (time.perf_counter() - start) * 1000
                state = TemplateState(
                    template=template,
                    source=source,
                    source_path=str(path),
                    load_time_ms=elapsed,
                    error_message=str(exc),
                )
            except Exception:
                elapsed = (time.perf_counter() - start) * 1000
                # Create a minimal template for the error state
                try:
                    meta = TemplateMetadata(
                        id=path.stem,
                        name=path.stem,
                        version="0.0.0",
                    )
                except ValueError:
                    meta = TemplateMetadata(
                        id="unknown",
                        name="unknown",
                        version="0.0.0",
                    )
                template = Template(
                    metadata=meta,
                    content={"_error": True},
                )
                state = TemplateState(
                    template=template,
                    source=source,
                    source_path=str(path),
                    load_time_ms=elapsed,
                    error_message=str(exc),
                )
            return state

    def load_directory(
        self,
        directory: str | Path,
        source: TemplateSource = TemplateSource.USER,
    ) -> list[TemplateState]:
        """Load all template files from a directory.

        Scans the directory for recognized template files and loads
        each one.  Errors are recorded per-file but do not stop
        the loading of other files.

        Args:
            directory: The directory to scan.
            source: The source to attribute to loaded templates.

        Returns:
            List of loaded ``TemplateState`` instances (including
            error states).

        """
        dir_path = Path(directory)
        if not dir_path.is_dir():
            return []

        states: list[TemplateState] = []
        files = self._find_template_files(dir_path)

        for file_path in files:
            state = self.load_file_safe(file_path, source=source)
            if state is not None:
                states.append(state)

        return states

    def load_yaml(self, raw: str) -> Template:
        """Parse a YAML string into a Template.

        Does not register the template — only parses and constructs.

        Args:
            raw: Raw YAML string.

        Returns:
            The parsed ``Template``.

        Raises:
            TemplateImportError: If parsing fails.

        """
        try:
            data = yaml.safe_load(raw)
        except yaml.YAMLError as exc:
            raise TemplateImportError(
                f"YAML parsing failed: {exc}",
                format="yaml",
            ) from exc

        if not isinstance(data, dict):
            raise TemplateImportError(
                "YAML document is not a mapping.",
                format="yaml",
            )

        return self._dict_to_template(data)

    def load_json(self, raw: str) -> Template:
        """Parse a JSON string into a Template.

        Does not register the template — only parses and constructs.

        Args:
            raw: Raw JSON string.

        Returns:
            The parsed ``Template``.

        Raises:
            TemplateImportError: If parsing fails.

        """
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise TemplateImportError(
                f"JSON parsing failed: {exc}",
                format="json",
            ) from exc

        if not isinstance(data, dict):
            raise TemplateImportError(
                "JSON document is not an object.",
                format="json",
            )

        return self._dict_to_template(data)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _read_and_parse(self, path: Path) -> Template:
        """Read a file and parse it into a Template."""
        if not path.is_file():
            raise TemplateIOError(
                f"Template file not found: {path}",
                path=str(path),
            )

        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise TemplateIOError(
                f"Cannot read template file: {path} — {exc}",
                path=str(path),
            ) from exc

        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            return self.load_yaml(raw)
        if suffix == ".json":
            return self.load_json(raw)

        raise TemplateImportError(
            f"Unsupported template format: {suffix}",
            format=suffix,
        )

    def _validate_and_register(
        self,
        template: Template,
        source: TemplateSource,
        source_path: str | None = None,
    ) -> TemplateState:
        """Validate a template and register it in the registry."""
        start = time.perf_counter()

        result = self._validator.validate(template)
        elapsed = (time.perf_counter() - start) * 1000

        if not result.valid:
            raise TemplateValidationError(
                f"Template {template.metadata.id!r} failed validation "
                f"with {len(result.issues)} issue(s).",
                template_id=template.metadata.id,
                issues=result.issues,
            )

        state = TemplateState(
            template=template,
            source=source,
            source_path=source_path,
            load_time_ms=elapsed,
        )
        self._registry.add(state)
        return state

    def _dict_to_template(self, data: dict[str, Any]) -> Template:
        """Convert a parsed dict to a Template instance."""
        meta_raw = data.get("metadata")
        if not isinstance(meta_raw, dict):
            raise TemplateImportError(
                "Template file missing required 'metadata' section.",
            )

        content_raw = data.get("content")
        if not isinstance(content_raw, dict):
            raise TemplateImportError(
                "Template file missing required 'content' section.",
            )

        variables_raw = data.get("variables")
        examples_raw = data.get("examples")

        return Template(
            metadata=TemplateMetadata.from_dict(meta_raw),
            content=content_raw,
            variables=variables_raw if isinstance(variables_raw, dict) else None,
            examples=examples_raw if isinstance(examples_raw, dict) else None,
        )

    def _find_template_files(self, directory: Path) -> list[Path]:
        """Find template files in a directory (non-recursive)."""
        files: list[Path] = []
        try:
            for entry in directory.iterdir():
                if entry.name.startswith("."):
                    continue
                if not entry.is_file():
                    continue
                if entry.suffix.lower() not in TEMPLATE_FILE_EXTENSIONS:
                    continue
                files.append(entry)
        except (PermissionError, OSError):
            return []

        files.sort(key=lambda p: p.name)
        return files
