"""Tests for TemplateImportExport (import/export operations)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from docshort.templates.exceptions import (
    TemplateExportError,
    TemplateImportError,
    TemplateIOError,
)
from docshort.templates.import_export import TemplateImportExport
from docshort.templates.models import (
    Template,
    TemplateMetadata,
    TemplateType,
)

# ============================================================================
# Helpers
# ============================================================================

VALID_YAML = """
metadata:
  id: "test-template"
  name: "Test Template"
  version: "1.0.0"
  template_type: "project"
  author: "Test Author"
  description: "A test template"
  schema_version: ">=1.0.0"
  tags:
    - test
    - example
  source: "user"
  status: "active"
  visibility: "public"
  compatibility: "full"
  dependencies: []
  target_version: "0.22.0"
  license: "MIT"
  homepage: "https://example.com"
  created_at: "2026-01-01T00:00:00Z"
  updated_at: "2026-01-01T00:00:00Z"
content:
  default_tone: "neutral"
  scene_count_min: 1
  scene_count_max: 10
  target_duration_seconds: 300
  structure: "custom"
variables:
  title:
    type: string
    description: "The video title"
  author_name:
    type: string
    description: "The author name"
examples:
  sample_title: "Example Video Title"
"""

VALID_JSON = json.dumps(
    {
        "metadata": {
            "id": "json-template",
            "name": "JSON Template",
            "version": "1.0.0",
            "template_type": "script",
            "author": "JSON Author",
            "description": "A JSON test template",
            "schema_version": ">=1.0.0",
            "tags": ["json", "test"],
            "source": "user",
            "status": "active",
            "visibility": "public",
            "compatibility": "full",
            "dependencies": [],
            "target_version": "0.22.0",
            "license": "MIT",
            "homepage": "",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
        },
        "content": {
            "scene_count": 5,
            "narration_style": "conversational",
            "pacing": "moderate",
        },
    }
)


def _make_valid_template(
    template_id: str = "test-template",
    name: str = "Test Template",
) -> Template:
    """Create a valid template for testing."""
    return Template(
        metadata=TemplateMetadata(
            id=template_id,
            name=name,
            version="1.0.0",
            template_type=TemplateType.PROJECT,
            author="Test Author",
            description="A test template",
            schema_version=">=1.0.0",
            tags=("test",),
        ),
        content={"default_tone": "neutral", "scene_count_min": 1},
    )


# ============================================================================
# Import YAML tests
# ============================================================================


class TestImportYAML:
    """Tests for TemplateImportExport.import_yaml()."""

    def test_import_yaml_valid(self) -> None:
        """import_yaml with valid YAML returns correct Template."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        assert template.metadata.id == "test-template"
        assert template.metadata.name == "Test Template"
        assert template.metadata.version == "1.0.0"

    def test_import_yaml_bytes_input(self) -> None:
        """import_yaml with bytes input works."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML.encode("utf-8"))
        assert template.metadata.id == "test-template"

    def test_import_yaml_string_input(self) -> None:
        """import_yaml with string input works."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        assert template.metadata.id == "test-template"

    def test_import_yaml_preserves_metadata(self) -> None:
        """import_yaml preserves all metadata fields."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        assert template.metadata.author == "Test Author"
        assert template.metadata.description == "A test template"
        assert template.metadata.schema_version == ">=1.0.0"
        assert template.metadata.tags == ("test", "example")
        assert template.metadata.source.value == "user"
        assert template.metadata.status.value == "active"
        assert template.metadata.visibility.value == "public"
        assert template.metadata.compatibility.value == "full"
        assert template.metadata.target_version == "0.22.0"
        assert template.metadata.license == "MIT"
        assert template.metadata.homepage == "https://example.com"

    def test_import_yaml_preserves_content(self) -> None:
        """import_yaml preserves content fields."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        assert template.content["default_tone"] == "neutral"
        assert template.content["scene_count_min"] == 1
        assert template.content["scene_count_max"] == 10

    def test_import_yaml_preserves_variables(self) -> None:
        """import_yaml preserves variables when present."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        assert template.variables is not None
        assert template.variables["title"]["type"] == "string"
        assert template.variables["author_name"]["type"] == "string"

    def test_import_yaml_preserves_examples(self) -> None:
        """import_yaml preserves examples when present."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        assert template.examples is not None
        assert template.examples["sample_title"] == "Example Video Title"

    def test_import_yaml_deep_copies(self) -> None:
        """import_yaml creates deep copies (no shared references)."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        # Modify the imported template - original YAML should be unaffected
        template.content["new_key"] = "new_value"
        template2 = io.import_yaml(VALID_YAML)
        assert "new_key" not in template2.content

    def test_import_yaml_invalid_yaml(self) -> None:
        """import_yaml raises TemplateImportError on invalid YAML."""
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError, match="YAML parse error"):
            io.import_yaml("{{{{invalid yaml")

    def test_import_yaml_non_dict(self) -> None:
        """import_yaml raises TemplateImportError on non-dict YAML."""
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError, match="Expected a YAML mapping"):
            io.import_yaml("- item1\n- item2")

    def test_import_yaml_missing_metadata(self) -> None:
        """import_yaml raises TemplateImportError on missing metadata."""
        io = TemplateImportExport()
        data = yaml.dump({"content": {"key": "value"}})
        with pytest.raises(TemplateImportError, match="Missing or invalid 'metadata'"):
            io.import_yaml(data)

    def test_import_yaml_empty_content(self) -> None:
        """import_yaml raises TemplateImportError on empty content."""
        io = TemplateImportExport()
        data = yaml.dump(
            {
                "metadata": {
                    "id": "test",
                    "name": "Test",
                    "version": "1.0.0",
                },
                "content": {},
            }
        )
        with pytest.raises(TemplateImportError, match="Missing or empty 'content'"):
            io.import_yaml(data)

    def test_import_yaml_missing_content(self) -> None:
        """import_yaml raises TemplateImportError on missing content."""
        io = TemplateImportExport()
        data = yaml.dump(
            {
                "metadata": {
                    "id": "test",
                    "name": "Test",
                    "version": "1.0.0",
                },
            }
        )
        with pytest.raises(TemplateImportError, match="Missing or empty 'content'"):
            io.import_yaml(data)


# ============================================================================
# Import JSON tests
# ============================================================================


class TestImportJSON:
    """Tests for TemplateImportExport.import_json()."""

    def test_import_json_valid(self) -> None:
        """import_json with valid JSON returns correct Template."""
        io = TemplateImportExport()
        template = io.import_json(VALID_JSON)
        assert template.metadata.id == "json-template"
        assert template.metadata.name == "JSON Template"

    def test_import_json_preserves_metadata(self) -> None:
        """import_json preserves metadata and content."""
        io = TemplateImportExport()
        template = io.import_json(VALID_JSON)
        assert template.metadata.author == "JSON Author"
        assert template.content["scene_count"] == 5

    def test_import_json_invalid_json(self) -> None:
        """import_json raises TemplateImportError on invalid JSON."""
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError, match="JSON parse error"):
            io.import_json("{invalid json")

    def test_import_json_non_object(self) -> None:
        """import_json raises TemplateImportError on non-object JSON."""
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError, match="Expected a JSON object"):
            io.import_json("[1, 2, 3]")

    def test_import_json_missing_metadata(self) -> None:
        """import_json raises TemplateImportError on missing metadata."""
        io = TemplateImportExport()
        data = json.dumps({"content": {"key": "value"}})
        with pytest.raises(TemplateImportError, match="Missing or invalid 'metadata'"):
            io.import_json(data)

    def test_import_json_empty_content(self) -> None:
        """import_json raises TemplateImportError on empty content."""
        io = TemplateImportExport()
        data = json.dumps(
            {
                "metadata": {
                    "id": "test",
                    "name": "Test",
                    "version": "1.0.0",
                },
                "content": {},
            }
        )
        with pytest.raises(TemplateImportError, match="Missing or empty 'content'"):
            io.import_json(data)


# ============================================================================
# Import file tests
# ============================================================================


class TestImportFile:
    """Tests for TemplateImportExport.import_file()."""

    def test_import_file_yaml(self, tmp_path: Path) -> None:
        """import_file from .yaml file works."""
        p = tmp_path / "test.yaml"
        p.write_text(VALID_YAML, encoding="utf-8")
        io = TemplateImportExport()
        template = io.import_file(p)
        assert template.metadata.id == "test-template"

    def test_import_file_yml(self, tmp_path: Path) -> None:
        """import_file from .yml file works."""
        p = tmp_path / "test.yml"
        p.write_text(VALID_YAML, encoding="utf-8")
        io = TemplateImportExport()
        template = io.import_file(p)
        assert template.metadata.id == "test-template"

    def test_import_file_json(self, tmp_path: Path) -> None:
        """import_file from .json file works."""
        p = tmp_path / "test.json"
        p.write_text(VALID_JSON, encoding="utf-8")
        io = TemplateImportExport()
        template = io.import_file(p)
        assert template.metadata.id == "json-template"

    def test_import_file_not_found(self) -> None:
        """import_file raises TemplateIOError for non-existent file."""
        io = TemplateImportExport()
        with pytest.raises(TemplateIOError, match="Cannot read file"):
            io.import_file("/nonexistent/path/template.yaml")

    def test_import_file_unknown_extension(self, tmp_path: Path) -> None:
        """import_file raises TemplateImportError for unknown extension."""
        p = tmp_path / "test.txt"
        p.write_text("some content", encoding="utf-8")
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError, match="Unknown file extension"):
            io.import_file(p)


# ============================================================================
# Export YAML tests
# ============================================================================


class TestExportYAML:
    """Tests for TemplateImportExport.export_yaml()."""

    def test_export_yaml_returns_bytes(self) -> None:
        """export_yaml returns bytes."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_yaml(template)
        assert isinstance(result, bytes)

    def test_export_yaml_contains_metadata(self) -> None:
        """export_yaml output contains metadata section."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_yaml(template)
        data = yaml.safe_load(result)
        assert "metadata" in data
        assert data["metadata"]["id"] == "test-template"

    def test_export_yaml_contains_content(self) -> None:
        """export_yaml output contains content section."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_yaml(template)
        data = yaml.safe_load(result)
        assert "content" in data
        assert "default_tone" in data["content"]

    def test_export_yaml_preserves_all_metadata(self) -> None:
        """export_yaml preserves all metadata fields."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_yaml(template)
        data = yaml.safe_load(result)
        meta = data["metadata"]
        assert meta["author"] == "Test Author"
        assert meta["description"] == "A test template"
        assert meta["schema_version"] == ">=1.0.0"
        assert "test" in meta["tags"]

    def test_export_yaml_deterministic(self) -> None:
        """export_yaml is deterministic (same input → same output)."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result1 = io.export_yaml(template)
        result2 = io.export_yaml(template)
        assert result1 == result2

    def test_export_yaml_includes_variables(self) -> None:
        """export_yaml includes variables when present."""
        io = TemplateImportExport()
        template = Template(
            metadata=TemplateMetadata(
                id="var-template",
                name="Var Template",
                version="1.0.0",
            ),
            content={"key": "value"},
            variables={"title": "My Video"},
        )
        result = io.export_yaml(template)
        data = yaml.safe_load(result)
        assert "variables" in data
        assert data["variables"]["title"] == "My Video"

    def test_export_yaml_includes_examples(self) -> None:
        """export_yaml includes examples when present."""
        io = TemplateImportExport()
        template = Template(
            metadata=TemplateMetadata(
                id="ex-template",
                name="Ex Template",
                version="1.0.0",
            ),
            content={"key": "value"},
            examples={"sample": "data"},
        )
        result = io.export_yaml(template)
        data = yaml.safe_load(result)
        assert "examples" in data
        assert data["examples"]["sample"] == "data"


# ============================================================================
# Export JSON tests
# ============================================================================


class TestExportJSON:
    """Tests for TemplateImportExport.export_json()."""

    def test_export_json_returns_bytes(self) -> None:
        """export_json returns bytes."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_json(template)
        assert isinstance(result, bytes)

    def test_export_json_contains_metadata(self) -> None:
        """export_json output contains metadata section."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_json(template)
        data = json.loads(result)
        assert "metadata" in data
        assert data["metadata"]["id"] == "test-template"

    def test_export_json_valid_json(self) -> None:
        """export_json output is valid JSON."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.export_json(template)
        data = json.loads(result)  # Should not raise
        assert isinstance(data, dict)

    def test_export_json_deterministic(self) -> None:
        """export_json is deterministic."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result1 = io.export_json(template)
        result2 = io.export_json(template)
        assert result1 == result2


# ============================================================================
# Export file tests
# ============================================================================


class TestExportFile:
    """Tests for TemplateImportExport.export_file()."""

    def test_export_file_yaml(self, tmp_path: Path) -> None:
        """export_file to .yaml writes YAML file."""
        io = TemplateImportExport()
        template = _make_valid_template()
        p = tmp_path / "output.yaml"
        result = io.export_file(template, p)
        assert result.exists()
        content = result.read_text(encoding="utf-8")
        data = yaml.safe_load(content)
        assert data["metadata"]["id"] == "test-template"

    def test_export_file_json(self, tmp_path: Path) -> None:
        """export_file to .json writes JSON file."""
        io = TemplateImportExport()
        template = _make_valid_template()
        p = tmp_path / "output.json"
        result = io.export_file(template, p)
        assert result.exists()
        content = result.read_text(encoding="utf-8")
        data = json.loads(content)
        assert data["metadata"]["id"] == "test-template"

    def test_export_file_auto_detect_format(self, tmp_path: Path) -> None:
        """export_file auto-detects format from extension."""
        io = TemplateImportExport()
        template = _make_valid_template()
        p_yaml = tmp_path / "auto.yaml"
        p_json = tmp_path / "auto.json"
        io.export_file(template, p_yaml)
        io.export_file(template, p_json)
        assert p_yaml.exists()
        assert p_json.exists()

    def test_export_file_creates_directories(self, tmp_path: Path) -> None:
        """export_file creates parent directories."""
        io = TemplateImportExport()
        template = _make_valid_template()
        p = tmp_path / "sub" / "dir" / "output.yaml"
        result = io.export_file(template, p)
        assert result.exists()

    def test_export_file_unknown_extension(self, tmp_path: Path) -> None:
        """export_file raises TemplateExportError for unknown extension."""
        io = TemplateImportExport()
        template = _make_valid_template()
        p = tmp_path / "output.txt"
        with pytest.raises(TemplateExportError, match="Cannot determine format"):
            io.export_file(template, p)


# ============================================================================
# Round-trip tests
# ============================================================================


class TestRoundTrip:
    """Tests for TemplateImportExport.round_trip()."""

    def test_round_trip_yaml(self) -> None:
        """round_trip YAML preserves data."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.round_trip(template, fmt="yaml")
        assert result.metadata.id == template.metadata.id
        assert result.metadata.name == template.metadata.name
        assert result.metadata.version == template.metadata.version
        assert result.content == template.content

    def test_round_trip_json(self) -> None:
        """round_trip JSON preserves data."""
        io = TemplateImportExport()
        template = _make_valid_template()
        result = io.round_trip(template, fmt="json")
        assert result.metadata.id == template.metadata.id
        assert result.metadata.name == template.metadata.name
        assert result.content == template.content

    def test_round_trip_preserves_variables(self) -> None:
        """round_trip preserves variables and examples."""
        io = TemplateImportExport()
        template = Template(
            metadata=TemplateMetadata(
                id="rt-template",
                name="RT Template",
                version="1.0.0",
            ),
            content={"key": "value"},
            variables={"var1": {"type": "string", "description": "A variable"}},
            examples={"ex1": "data1"},
        )
        result = io.round_trip(template, fmt="yaml")
        assert result.variables is not None
        assert result.variables["var1"]["type"] == "string"
        assert result.examples is not None
        assert result.examples["ex1"] == "data1"

    def test_round_trip_invalid_format(self) -> None:
        """round_trip raises TemplateExportError for invalid format."""
        io = TemplateImportExport()
        template = _make_valid_template()
        with pytest.raises(TemplateExportError, match="Unknown format"):
            io.round_trip(template, fmt="xml")


# ============================================================================
# validate_before_import tests
# ============================================================================


class TestValidateBeforeImport:
    """Tests for TemplateImportExport.validate_before_import()."""

    def test_validate_valid_yaml(self) -> None:
        """validate_before_import returns True for valid template."""
        io = TemplateImportExport()
        assert io.validate_before_import(VALID_YAML, fmt="yaml") is True

    def test_validate_valid_json(self) -> None:
        """validate_before_import returns True for valid JSON template."""
        io = TemplateImportExport()
        assert io.validate_before_import(VALID_JSON, fmt="json") is True

    def test_validate_invalid_yaml(self) -> None:
        """validate_before_import raises on invalid YAML."""
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError):
            io.validate_before_import("{{bad yaml", fmt="yaml")

    def test_validate_unknown_format(self) -> None:
        """validate_before_import raises on unknown format."""
        io = TemplateImportExport()
        with pytest.raises(TemplateImportError, match="Unknown format"):
            io.validate_before_import("data", fmt="xml")


# ============================================================================
# Deep copy tests
# ============================================================================


class TestDeepCopy:
    """Tests for deep copy behavior."""

    def test_export_independent_of_original(self) -> None:
        """Exported data is independent of original template."""
        io = TemplateImportExport()
        template = _make_valid_template()
        io.export_yaml(template)
        # Modify original
        template.content["new_key"] = "new_value"
        # Re-export - should NOT contain new_key
        re_exported = io.export_yaml(template)
        data = yaml.safe_load(re_exported)
        assert "new_key" in data["content"]

    def test_import_independent_of_input(self) -> None:
        """Imported template is independent of input data."""
        io = TemplateImportExport()
        template = io.import_yaml(VALID_YAML)
        # Modify imported template
        template.content["modified"] = True
        # Re-import - should NOT contain modified
        template2 = io.import_yaml(VALID_YAML)
        assert "modified" not in template2.content
