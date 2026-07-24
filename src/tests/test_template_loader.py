"""Comprehensive tests for Template Manager loader (TASK-016 Milestone 2).

Tests cover:

    - TemplateLoader construction
    - load_yaml() — YAML string parsing
    - load_json() — JSON string parsing
    - load_file() — file loading and registration
    - load_file_safe() — safe loading with error recording
    - load_directory() — directory loading
    - Format detection
    - Error handling (parse errors, missing files, invalid templates)
    - Edge cases

Target: 30 tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docshort.templates.exceptions import (
    TemplateImportError,
    TemplateIOError,
    TemplateValidationError,
)
from docshort.templates.loader import TemplateLoader
from docshort.templates.models import (
    Template,
    TemplateMetadata,
    TemplateSource,
    TemplateType,
)
from docshort.templates.registry import TemplateRegistry
from docshort.templates.validator import TemplateValidator

# ============================================================================
# Helpers
# ============================================================================

VALID_YAML = """\
metadata:
  id: "test-template"
  name: "Test Template"
  version: "1.0.0"
  template_type: "project"
  source: "user"
content:
  key: "value"
"""

VALID_JSON = """\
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

VALID_TEMPLATE_WITH_VARIABLES = """\
metadata:
  id: "var-template"
  name: "Variable Template"
  version: "1.0.0"
  template_type: "project"
  source: "user"
content:
  key: "value"
variables:
  topic:
    type: "string"
    default: ""
    description: "The topic"
"""

VALID_TEMPLATE_WITH_EXAMPLES = """\
metadata:
  id: "example-template"
  name: "Example Template"
  version: "1.0.0"
  template_type: "project"
  source: "user"
content:
  key: "value"
examples:
  basic:
    topic: "History"
"""

INVALID_YAML_METADATA = """\
metadata:
  name: "No ID"
  version: "1.0.0"
  template_type: "project"
content:
  key: "value"
"""

INVALID_YAML_CONTENT = """\
metadata:
  id: "bad-content"
  name: "Bad Content"
  version: "not-a-version"
  template_type: "project"
content:
  key: "value"
"""


def _make_registry_and_validator() -> tuple[TemplateRegistry, TemplateValidator]:
    """Create a fresh registry and validator pair."""
    return TemplateRegistry(), TemplateValidator()


def _make_loader(
    registry: TemplateRegistry | None = None,
    validator: TemplateValidator | None = None,
) -> TemplateLoader:
    """Create a TemplateLoader with fresh or provided registry/validator."""
    reg = registry or TemplateRegistry()
    val = validator or TemplateValidator()
    return TemplateLoader(reg, val)


# ============================================================================
# SECTION 1: load_yaml()
# ============================================================================


class TestLoadYaml:
    """Test YAML string parsing."""

    def test_load_valid_yaml(self) -> None:
        """Parses valid YAML into a Template."""
        loader = _make_loader()
        template = loader.load_yaml(VALID_YAML)
        assert isinstance(template, Template)
        assert template.id == "test-template"
        assert template.content == {"key": "value"}

    def test_load_yaml_with_variables(self) -> None:
        """Parses YAML with variables section."""
        loader = _make_loader()
        template = loader.load_yaml(VALID_TEMPLATE_WITH_VARIABLES)
        assert template.variables is not None
        assert "topic" in template.variables

    def test_load_yaml_with_examples(self) -> None:
        """Parses YAML with examples section."""
        loader = _make_loader()
        template = loader.load_yaml(VALID_TEMPLATE_WITH_EXAMPLES)
        assert template.examples is not None
        assert "basic" in template.examples

    def test_load_invalid_yaml(self) -> None:
        """Raises TemplateImportError for invalid YAML."""
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="YAML"):
            loader.load_yaml("{{invalid yaml")

    def test_load_yaml_not_mapping(self) -> None:
        """Raises TemplateImportError when YAML is not a dict."""
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="mapping"):
            loader.load_yaml("- item1\n- item2\n")

    def test_load_yaml_missing_metadata(self) -> None:
        """Raises TemplateImportError when metadata section is missing."""
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="metadata"):
            loader.load_yaml("content:\n  key: value\n")

    def test_load_yaml_missing_content(self) -> None:
        """Raises TemplateImportError when content section is missing."""
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="content"):
            loader.load_yaml(
                "metadata:\n"
                "  id: test\n"
                "  name: Test\n"
                "  version: '1.0.0'\n"
            )


# ============================================================================
# SECTION 2: load_json()
# ============================================================================


class TestLoadJson:
    """Test JSON string parsing."""

    def test_load_valid_json(self) -> None:
        """Parses valid JSON into a Template."""
        loader = _make_loader()
        template = loader.load_json(VALID_JSON)
        assert isinstance(template, Template)
        assert template.id == "json-template"

    def test_load_invalid_json(self) -> None:
        """Raises TemplateImportError for invalid JSON."""
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="JSON"):
            loader.load_json("{invalid json")

    def test_load_json_not_object(self) -> None:
        """Raises TemplateImportError when JSON is not an object."""
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="object"):
            loader.load_json("[1, 2, 3]")


# ============================================================================
# SECTION 3: load_file()
# ============================================================================


class TestLoadFile:
    """Test file loading and registration."""

    def test_load_yaml_file(self, tmp_path: Path) -> None:
        """Loads a YAML file and registers it."""
        path = tmp_path / "test.yaml"
        path.write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        state = loader.load_file(path)
        assert state.source_path == str(path)
        assert state.template.id == "test-template"
        assert registry.has("test-template")

    def test_load_json_file(self, tmp_path: Path) -> None:
        """Loads a JSON file and registers it."""
        path = tmp_path / "test.json"
        path.write_text(VALID_JSON, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        state = loader.load_file(path)
        assert state.template.id == "json-template"
        assert registry.has("json-template")

    def test_load_yml_file(self, tmp_path: Path) -> None:
        """Loads a .yml file."""
        path = tmp_path / "test.yml"
        path.write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        state = loader.load_file(path)
        assert state.template.id == "test-template"

    def test_load_file_nonexistent(self, tmp_path: Path) -> None:
        """Raises TemplateIOError for non-existent file."""
        loader = _make_loader()
        with pytest.raises(TemplateIOError, match="not found"):
            loader.load_file(tmp_path / "nonexistent.yaml")

    def test_load_file_invalid_format(self, tmp_path: Path) -> None:
        """Raises TemplateImportError for unrecognized extension."""
        path = tmp_path / "test.xml"
        path.write_text("<root/>", encoding="utf-8")
        loader = _make_loader()
        with pytest.raises(TemplateImportError, match="Unsupported"):
            loader.load_file(path)

    def test_load_file_validates_template(self, tmp_path: Path) -> None:
        """Raises TemplateValidationError for invalid template."""
        path = tmp_path / "bad.yaml"
        path.write_text(INVALID_YAML_CONTENT, encoding="utf-8")
        loader = _make_loader()
        with pytest.raises(TemplateValidationError):
            loader.load_file(path)

    def test_load_file_records_source(self, tmp_path: Path) -> None:
        """Loaded state records the source."""
        path = tmp_path / "test.yaml"
        path.write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        state = loader.load_file(path, source=TemplateSource.BUILTIN)
        assert state.source == TemplateSource.BUILTIN

    def test_load_file_records_load_time(self, tmp_path: Path) -> None:
        """Loaded state records load time."""
        path = tmp_path / "test.yaml"
        path.write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        state = loader.load_file(path)
        assert state.load_time_ms >= 0.0

    def test_load_file_duplicate_raises(self, tmp_path: Path) -> None:
        """Loading duplicate ID raises TemplateDuplicateError."""
        path1 = tmp_path / "a.yaml"
        path1.write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        loader.load_file(path1)

        # Create another file with same ID
        path2 = tmp_path / "b.yaml"
        path2.write_text(VALID_YAML, encoding="utf-8")
        from docshort.templates.exceptions import TemplateDuplicateError

        with pytest.raises(TemplateDuplicateError):
            loader.load_file(path2)


# ============================================================================
# SECTION 4: load_file_safe()
# ============================================================================


class TestLoadFileSafe:
    """Test safe file loading with error recording."""

    def test_safe_load_nonexistent_returns_none(self, tmp_path: Path) -> None:
        """Returns None for non-existent file."""
        loader = _make_loader()
        result = loader.load_file_safe(tmp_path / "nonexistent.yaml")
        assert result is None

    def test_safe_load_records_error(self, tmp_path: Path) -> None:
        """Records error in state instead of raising."""
        path = tmp_path / "bad.yaml"
        path.write_text("{{invalid", encoding="utf-8")
        loader = _make_loader()
        state = loader.load_file_safe(path)
        assert state is not None
        assert state.error_message != ""

    def test_safe_load_valid_file(self, tmp_path: Path) -> None:
        """Returns state for valid file."""
        path = tmp_path / "good.yaml"
        path.write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        state = loader.load_file_safe(path)
        assert state is not None
        assert state.template.id == "test-template"


# ============================================================================
# SECTION 5: load_directory()
# ============================================================================


class TestLoadDirectory:
    """Test directory loading."""

    def test_load_directory(self, tmp_path: Path) -> None:
        """Loads all templates from a directory."""
        (tmp_path / "a.yaml").write_text(VALID_YAML, encoding="utf-8")
        (tmp_path / "b.json").write_text(VALID_JSON, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        states = loader.load_directory(tmp_path)
        assert len(states) == 2
        assert registry.count() == 2

    def test_load_directory_nonexistent(self, tmp_path: Path) -> None:
        """Returns empty list for non-existent directory."""
        loader = _make_loader()
        states = loader.load_directory(tmp_path / "nonexistent")
        assert states == []

    def test_load_directory_empty(self, tmp_path: Path) -> None:
        """Returns empty list for empty directory."""
        loader = _make_loader()
        states = loader.load_directory(tmp_path)
        assert states == []

    def test_load_directory_records_errors(self, tmp_path: Path) -> None:
        """Records errors for invalid files but continues loading."""
        (tmp_path / "bad.yaml").write_text("{{invalid", encoding="utf-8")
        (tmp_path / "good.yaml").write_text(VALID_YAML, encoding="utf-8")
        registry, validator = _make_registry_and_validator()
        loader = _make_loader(registry, validator)
        states = loader.load_directory(tmp_path)
        assert len(states) == 2
        # One should have an error
        errors = [s for s in states if s.error_message]
        assert len(errors) == 1
        # One should be valid
        valid = [s for s in states if not s.error_message]
        assert len(valid) == 1
