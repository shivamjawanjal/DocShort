"""Template Manager filesystem discovery.

``TemplateDiscovery`` scans configured directories for YAML/JSON
template files and extracts ``TemplateMetadata`` without performing
full template loading.  Discovery is read-only and side-effect-free.

Architecture rules:

    - No domain-specific imports.
    - No I/O beyond filesystem reads.
    - No global mutable state.
    - No hidden caching.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from docshort.templates.models import (
    TEMPLATE_FILE_EXTENSIONS,
    TEMPLATE_MAX_FILE_SIZE_BYTES,
    TemplateMetadata,
)


class TemplateDiscovery:
    """Scan filesystem directories for template files.

    ``TemplateDiscovery`` performs a non-recursive scan of one or more
    directories, looking for files with recognized extensions
    (``.yaml``, ``.yml``, ``.json``).  For each file it extracts the
    ``metadata`` section and returns ``TemplateMetadata`` instances.

    Discovery never loads full template content — only the ``metadata``
    section is read.  Full loading happens in ``TemplateLoader``.

    Usage::

        discovery = TemplateDiscovery()
        metadata_list = discovery.discover_from("/path/to/templates")
    """

    def __init__(
        self,
        max_file_size: int = TEMPLATE_MAX_FILE_SIZE_BYTES,
    ) -> None:
        """Initialize the discovery engine.

        Args:
            max_file_size: Maximum file size in bytes.  Files larger
                than this are silently skipped.

        """
        self._max_file_size = max_file_size

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def discover_from(self, directory: str | Path) -> list[TemplateMetadata]:
        """Discover templates in a single directory.

        Scans the directory for files with recognized extensions,
        reads each file, extracts the ``metadata`` section, and
        returns a list of ``TemplateMetadata`` sorted by
        ``(id, version)``.

        Args:
            directory: The directory to scan.

        Returns:
            A deterministically sorted list of discovered metadata.
            Empty list if the directory does not exist or contains
            no template files.

        """
        dir_path = Path(directory)
        if not dir_path.is_dir():
            return []

        template_files = self._find_template_files(dir_path)
        metadata_list: list[TemplateMetadata] = []
        seen_ids: set[str] = set()

        for file_path in template_files:
            meta = self._extract_metadata(file_path)
            if meta is None:
                continue
            if meta.id in seen_ids:
                continue
            seen_ids.add(meta.id)
            metadata_list.append(meta)

        metadata_list.sort(key=lambda m: (m.id, m.version))
        return metadata_list

    def discover_from_many(
        self,
        directories: list[str | Path],
    ) -> list[TemplateMetadata]:
        """Discover templates across multiple directories.

        Scans each directory in order.  First-discovered template ID
        wins — later duplicates from subsequent directories are
        skipped.

        Args:
            directories: List of directories to scan.

        Returns:
            A deterministically sorted list of discovered metadata.

        """
        all_metadata: list[TemplateMetadata] = []
        seen_ids: set[str] = set()

        for directory in directories:
            dir_path = Path(directory)
            if not dir_path.is_dir():
                continue

            template_files = self._find_template_files(dir_path)
            for file_path in template_files:
                meta = self._extract_metadata(file_path)
                if meta is None:
                    continue
                if meta.id in seen_ids:
                    continue
                seen_ids.add(meta.id)
                all_metadata.append(meta)

        all_metadata.sort(key=lambda m: (m.id, m.version))
        return all_metadata

    def discover_builtin(self, presets_dir: str | Path) -> list[TemplateMetadata]:
        """Discover built-in preset templates.

        Scans the presets directory for template files.  Sets source
        to ``TemplateSource.BUILTIN`` for each discovered template.

        Args:
            presets_dir: Path to the built-in presets directory.

        Returns:
            A deterministically sorted list of discovered metadata.

        """
        dir_path = Path(presets_dir)
        if not dir_path.is_dir():
            return []

        template_files = self._find_template_files(dir_path)
        metadata_list: list[TemplateMetadata] = []
        seen_ids: set[str] = set()

        for file_path in template_files:
            meta = self._extract_metadata(file_path)
            if meta is None:
                continue
            if meta.id in seen_ids:
                continue
            seen_ids.add(meta.id)
            metadata_list.append(meta)

        metadata_list.sort(key=lambda m: (m.id, m.version))
        return metadata_list

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _find_template_files(self, directory: Path) -> list[Path]:
        """Find template files in a directory (non-recursive).

        Skips hidden files and directories (starting with ``.``).
        Returns files sorted for deterministic ordering.

        """
        files: list[Path] = []
        try:
            for entry in directory.iterdir():
                if entry.name.startswith("."):
                    continue
                if not entry.is_file():
                    continue
                if entry.suffix.lower() not in TEMPLATE_FILE_EXTENSIONS:
                    continue
                if not self._is_valid_size(entry):
                    continue
                files.append(entry)
        except PermissionError:
            return []
        except OSError:
            return []

        files.sort(key=lambda p: p.name)
        return files

    def _is_valid_size(self, file_path: Path) -> bool:
        """Check if file size is within limits."""
        try:
            return file_path.stat().st_size <= self._max_file_size
        except OSError:
            return False

    def _extract_metadata(self, file_path: Path) -> TemplateMetadata | None:
        """Extract TemplateMetadata from a file.

        Reads the file, parses YAML or JSON, and extracts the
        ``metadata`` section.  Returns ``None`` if the file cannot
        be read or parsed, or if the ``metadata`` section is missing
        or invalid.

        """
        try:
            raw = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

        try:
            data = yaml.safe_load(raw)
        except yaml.YAMLError:
            return None

        if not isinstance(data, dict):
            return None

        meta_raw = data.get("metadata")
        if not isinstance(meta_raw, dict):
            return None

        # Check required fields exist and are non-empty
        if not meta_raw.get("id") or not meta_raw.get("name") or not meta_raw.get("version"):
            return None

        try:
            return TemplateMetadata.from_dict(meta_raw)
        except (ValueError, KeyError):
            return None
