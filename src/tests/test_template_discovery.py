"""Comprehensive tests for Template Manager discovery (TASK-016 Milestone 2).

Tests cover:

    - TemplateDiscovery construction
    - discover_from() — single directory scanning
    - discover_from_many() — multi-directory scanning
    - discover_builtin() — preset directory scanning
    - File detection (YAML, JSON, mixed)
    - Metadata extraction
    - Hidden file skipping
    - Non-template file skipping
    - Non-existent directory handling
    - Empty directory handling
    - Duplicate ID handling
    - Deterministic ordering
    - File size limits
    - Edge cases

Target: 35 tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docshort.templates.discovery import TemplateDiscovery
from docshort.templates.models import TemplateSource, TemplateType

# ============================================================================
# Helpers
# ============================================================================

VALID_YAML_TEMPLATE = """\
metadata:
  id: "test-template"
  name: "Test Template"
  version: "1.0.0"
  template_type: "project"
  source: "user"
content:
  key: "value"
"""

VALID_JSON_TEMPLATE = """\
{
  "metadata": {
    "id": "json-template",
    "name": "JSON Template",
    "version": "1.0.0",
    "template_type": "script",
    "source": "user"
  },
  "content": {
    "scene_count": 5
  }
}
"""

VALID_TEMPLATE_2 = """\
metadata:
  id: "second-template"
  name: "Second Template"
  version: "2.0.0"
  template_type: "scene"
  source: "user"
content:
  tracks: []
"""

TEMPLATE_MISSING_ID = """\
metadata:
  name: "No ID Template"
  version: "1.0.0"
  template_type: "project"
content:
  key: "value"
"""

TEMPLATE_MISSING_METADATA = """\
content:
  key: "value"
"""

TEMPLATE_EMPTY_CONTENT = """\
metadata:
  id: "empty-content"
  name: "Empty Content"
  version: "1.0.0"
  template_type: "project"
content: {}
"""


def _write_yaml(dir_path: Path, filename: str, content: str) -> Path:
    """Write a YAML template file."""
    path = dir_path / filename
    path.write_text(content, encoding="utf-8")
    return path


def _write_json(dir_path: Path, filename: str, content: str) -> Path:
    """Write a JSON template file."""
    path = dir_path / filename
    path.write_text(content, encoding="utf-8")
    return path


# ============================================================================
# SECTION 1: Construction
# ============================================================================


class TestDiscoveryConstruction:
    """Test TemplateDiscovery construction."""

    def test_default_construction(self) -> None:
        """Default construction uses 10MB max file size."""
        discovery = TemplateDiscovery()
        assert discovery is not None

    def test_custom_max_file_size(self) -> None:
        """Custom max file size is accepted."""
        discovery = TemplateDiscovery(max_file_size=1024)
        assert discovery is not None


# ============================================================================
# SECTION 2: discover_from()
# ============================================================================


class TestDiscoverFrom:
    """Test single-directory discovery."""

    def test_discover_yaml_file(self, tmp_path: Path) -> None:
        """Discovers a single YAML template file."""
        _write_yaml(tmp_path, "test.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1
        assert result[0].id == "test-template"

    def test_discover_json_file(self, tmp_path: Path) -> None:
        """Discovers a single JSON template file."""
        _write_json(tmp_path, "test.json", VALID_JSON_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1
        assert result[0].id == "json-template"

    def test_discover_mixed_formats(self, tmp_path: Path) -> None:
        """Discovers both YAML and JSON files."""
        _write_yaml(tmp_path, "a.yaml", VALID_YAML_TEMPLATE)
        _write_json(tmp_path, "b.json", VALID_JSON_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 2

    def test_discover_yml_extension(self, tmp_path: Path) -> None:
        """Discovers .yml extension files."""
        _write_yaml(tmp_path, "test.yml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1

    def test_discover_deterministic_order(self, tmp_path: Path) -> None:
        """Results are sorted by (id, version)."""
        _write_yaml(tmp_path, "b.yaml", VALID_TEMPLATE_2)
        _write_yaml(tmp_path, "a.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        ids = [m.id for m in result]
        assert ids == sorted(ids)

    def test_discover_nonexistent_directory(self, tmp_path: Path) -> None:
        """Non-existent directory returns empty list."""
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path / "nonexistent")
        assert result == []

    def test_discover_empty_directory(self, tmp_path: Path) -> None:
        """Empty directory returns empty list."""
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert result == []

    def test_discover_skips_hidden_files(self, tmp_path: Path) -> None:
        """Hidden files (starting with .) are skipped."""
        _write_yaml(tmp_path, ".hidden.yaml", VALID_YAML_TEMPLATE)
        _write_yaml(tmp_path, "visible.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1

    def test_discover_skips_non_template_files(self, tmp_path: Path) -> None:
        """Non-template files are silently skipped."""
        (tmp_path / "readme.txt").write_text("hello", encoding="utf-8")
        (tmp_path / "script.py").write_text("pass", encoding="utf-8")
        _write_yaml(tmp_path, "template.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1

    def test_discover_skips_subdirectories(self, tmp_path: Path) -> None:
        """Subdirectories are not scanned (non-recursive)."""
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        _write_yaml(subdir, "nested.yaml", VALID_YAML_TEMPLATE)
        _write_yaml(tmp_path, "top.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1
        assert result[0].id == "test-template"

    def test_discover_skips_invalid_yaml(self, tmp_path: Path) -> None:
        """Invalid YAML files are skipped gracefully."""
        (tmp_path / "bad.yaml").write_text("{{invalid yaml", encoding="utf-8")
        _write_yaml(tmp_path, "good.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1

    def test_discover_skips_missing_metadata(self, tmp_path: Path) -> None:
        """Files without metadata section are skipped."""
        _write_yaml(tmp_path, "no-meta.yaml", TEMPLATE_MISSING_METADATA)
        _write_yaml(tmp_path, "good.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1
        assert result[0].id == "test-template"

    def test_discover_skips_missing_id(self, tmp_path: Path) -> None:
        """Files with missing ID in metadata are skipped."""
        _write_yaml(tmp_path, "no-id.yaml", TEMPLATE_MISSING_ID)
        _write_yaml(tmp_path, "good.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1

    def test_discover_metadata_fields(self, tmp_path: Path) -> None:
        """Discovered metadata contains correct fields."""
        _write_yaml(tmp_path, "test.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        meta = result[0]
        assert meta.id == "test-template"
        assert meta.name == "Test Template"
        assert meta.version == "1.0.0"
        assert meta.template_type == TemplateType.PROJECT

    def test_discover_duplicate_ids_first_wins(self, tmp_path: Path) -> None:
        """When duplicate IDs exist, first file wins."""
        template_v2 = """\
metadata:
  id: "test-template"
  name: "Test Template V2"
  version: "2.0.0"
  template_type: "project"
content:
  key: "value2"
"""
        _write_yaml(tmp_path, "a.yaml", VALID_YAML_TEMPLATE)
        _write_yaml(tmp_path, "b.yaml", template_v2)
        discovery = TemplateDiscovery()
        result = discovery.discover_from(tmp_path)
        assert len(result) == 1
        assert result[0].version == "1.0.0"

    def test_discover_max_file_size_skip(self, tmp_path: Path) -> None:
        """Files exceeding max size are skipped."""
        discovery = TemplateDiscovery(max_file_size=50)
        _write_yaml(tmp_path, "big.yaml", VALID_YAML_TEMPLATE)
        result = discovery.discover_from(tmp_path)
        assert len(result) == 0


# ============================================================================
# SECTION 3: discover_from_many()
# ============================================================================


class TestDiscoverFromMany:
    """Test multi-directory discovery."""

    def test_discover_multiple_dirs(self, tmp_path: Path) -> None:
        """Discovers from multiple directories."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()
        _write_yaml(dir1, "a.yaml", VALID_YAML_TEMPLATE)
        _write_yaml(dir2, "b.yaml", VALID_TEMPLATE_2)
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many([dir1, dir2])
        assert len(result) == 2

    def test_discover_first_dir_wins(self, tmp_path: Path) -> None:
        """First directory takes priority for duplicate IDs."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()
        template_v2 = """\
metadata:
  id: "test-template"
  name: "Test Template V2"
  version: "2.0.0"
  template_type: "project"
content:
  key: "value2"
"""
        _write_yaml(dir1, "test.yaml", VALID_YAML_TEMPLATE)
        _write_yaml(dir2, "test.yaml", template_v2)
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many([dir1, dir2])
        assert len(result) == 1
        assert result[0].version == "1.0.0"

    def test_discover_empty_dirs_list(self, tmp_path: Path) -> None:
        """Empty directory list returns empty result."""
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many([])
        assert result == []

    def test_discover_nonexistent_dirs(self, tmp_path: Path) -> None:
        """Non-existent directories are silently skipped."""
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many([
            tmp_path / "nonexistent1",
            tmp_path / "nonexistent2",
        ])
        assert result == []

    def test_discover_deterministic_order(self, tmp_path: Path) -> None:
        """Results from multiple dirs are sorted by (id, version)."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()
        _write_yaml(dir2, "z.yaml", VALID_TEMPLATE_2)
        _write_yaml(dir1, "a.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_from_many([dir1, dir2])
        ids = [m.id for m in result]
        assert ids == sorted(ids)


# ============================================================================
# SECTION 4: discover_builtin()
# ============================================================================


class TestDiscoverBuiltin:
    """Test built-in preset discovery."""

    def test_discover_builtin_dir(self, tmp_path: Path) -> None:
        """Discovers templates from a presets directory."""
        _write_yaml(tmp_path, "preset.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_builtin(tmp_path)
        assert len(result) == 1

    def test_discover_builtin_nonexistent(self, tmp_path: Path) -> None:
        """Non-existent presets dir returns empty list."""
        discovery = TemplateDiscovery()
        result = discovery.discover_builtin(tmp_path / "nonexistent")
        assert result == []

    def test_discover_builtin_deterministic(self, tmp_path: Path) -> None:
        """Built-in discovery is deterministic."""
        _write_yaml(tmp_path, "b.yaml", VALID_TEMPLATE_2)
        _write_yaml(tmp_path, "a.yaml", VALID_YAML_TEMPLATE)
        discovery = TemplateDiscovery()
        result = discovery.discover_builtin(tmp_path)
        assert len(result) == 2
        assert result[0].id < result[1].id


# ============================================================================
# SECTION 5: Idempotency
# ============================================================================


class TestDiscoveryIdempotency:
    """Test that discovery is idempotent."""

    def test_discover_idempotent(self, tmp_path: Path) -> None:
        """Calling discover_from twice produces same results."""
        _write_yaml(tmp_path, "test.yaml", VALID_YAML_TEMPLATE)
        _write_json(tmp_path, "test.json", VALID_JSON_TEMPLATE)
        discovery = TemplateDiscovery()
        result1 = discovery.discover_from(tmp_path)
        result2 = discovery.discover_from(tmp_path)
        assert [m.id for m in result1] == [m.id for m in result2]
        assert [m.version for m in result1] == [m.version for m in result2]
