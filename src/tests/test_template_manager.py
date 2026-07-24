"""Comprehensive tests for Template Manager orchestration class (TASK-016 M1+M2).

Tests cover:

    - TemplateManager construction
    - register_template()
    - unregister_template()
    - get_template() (deep-copy)
    - get_metadata()
    - validate_template()
    - list_templates()
    - list_by_type()
    - has()
    - count()
    - clear()
    - discover() / discover_from() (M2)
    - search() / search_text() (M2)
    - filter() (M2)
    - refresh() (M2)
    - Deep-copy verification
    - Determinism
    - Error handling
    - Architecture boundaries
    - Edge cases

Target: 60 tests.
"""

from __future__ import annotations

import ast
import pathlib
from typing import Any

import pytest

from docshort.templates import (
    Template,
    TemplateDuplicateError,
    TemplateManager,
    TemplateMetadata,
    TemplateNotFoundError,
    TemplateSearchQuery,
    TemplateSource,
    TemplateStatus,
    TemplateType,
    TemplateValidationError,
    TemplateValidationResult,
    TemplateVisibility,
)

# ============================================================================
# Constants
# ============================================================================

TEMPLATES_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "templates"

FORBIDDEN_IMPORTS: tuple[str, ...] = (
    "docshort.script_generator",
    "docshort.ai_director",
    "docshort.renderer",
    "docshort.narration",
    "docshort.validate",
    "docshort.timeline_generator",
    "docshort.timeline_engine",
    "docshort.workflow",
    "docshort.planner",
    "docshort.cache",
    "docshort.project_manager",
    "docshort.cli",
    "docshort.plugins",
)


# ============================================================================
# Helpers
# ============================================================================


def _make_metadata(**overrides: Any) -> TemplateMetadata:
    """Create a valid TemplateMetadata with optional overrides."""
    defaults: dict[str, Any] = {
        "id": "test-template",
        "name": "Test Template",
        "version": "1.0.0",
        "template_type": TemplateType.PROJECT,
    }
    defaults.update(overrides)
    return TemplateMetadata(**defaults)


def _make_template(**overrides: Any) -> Template:
    """Create a valid Template with optional overrides."""
    meta_overrides: dict[str, Any] = {}
    content = overrides.pop("content", {"key": "value"})
    for key in ("id", "name", "version", "template_type", "source"):
        if key in overrides:
            meta_overrides[key] = overrides.pop(key)
    meta = _make_metadata(**meta_overrides)
    return Template(metadata=meta, content=content)


def _manager() -> TemplateManager:
    """Create a TemplateManager instance."""
    return TemplateManager()


# ============================================================================
# SECTION 1: Construction
# ============================================================================


class TestManagerConstruction:
    """TemplateManager construction tests."""

    def test_construction_defaults(self) -> None:
        m = _manager()
        assert m.count() == 0

    def test_template_dirs_property(self) -> None:
        m = TemplateManager(template_dirs=["/tmp/templates"])
        assert len(m.template_dirs) == 1
        assert str(m.template_dirs[0]).endswith("templates")

    def test_multiple_template_dirs(self) -> None:
        m = TemplateManager(template_dirs=["/tmp/a", "/tmp/b"])
        assert len(m.template_dirs) == 2


# ============================================================================
# SECTION 2: register_template()
# ============================================================================


class TestManagerRegister:
    """register_template() tests."""

    def test_register_valid(self) -> None:
        m = _manager()
        t = _make_template()
        m.register_template(t)
        assert m.count() == 1
        assert m.has("test-template") is True

    def test_register_duplicate_raises(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        with pytest.raises(TemplateDuplicateError):
            m.register_template(_make_template())

    def test_register_invalid_raises(self) -> None:
        m = _manager()
        # Template with invalid version should fail validation
        t = _make_template(id="bad-id with spaces")
        with pytest.raises(TemplateValidationError):
            m.register_template(t)

    def test_register_stores_source(self) -> None:
        m = _manager()
        t = _make_template()
        m.register_template(t)
        state = m._registry.get("test-template")
        assert state.source == TemplateSource.USER


# ============================================================================
# SECTION 3: unregister_template()
# ============================================================================


class TestManagerUnregister:
    """unregister_template() tests."""

    def test_unregister_existing(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        m.unregister_template("test-template")
        assert m.has("test-template") is False
        assert m.count() == 0

    def test_unregister_nonexistent_raises(self) -> None:
        m = _manager()
        with pytest.raises(TemplateNotFoundError):
            m.unregister_template("missing")


# ============================================================================
# SECTION 4: get_template() — deep copy
# ============================================================================


class TestManagerGetTemplate:
    """get_template() tests with deep-copy verification."""

    def test_get_existing(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        result = m.get_template("test-template")
        assert result.id == "test-template"

    def test_get_nonexistent_raises(self) -> None:
        m = _manager()
        with pytest.raises(TemplateNotFoundError):
            m.get_template("missing")

    def test_returns_deep_copy(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        result1 = m.get_template("test-template")
        result2 = m.get_template("test-template")
        assert result1 is not result2
        assert result1.metadata.id == result2.metadata.id

    def test_mutated_copy_does_not_affect_registry(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        result = m.get_template("test-template")
        # Frozen dataclass — can't mutate directly, but to_dict is safe
        d = result.to_dict()
        d["content"]["x"] = "mutated"
        original = m.get_template("test-template")
        assert "x" not in original.content


# ============================================================================
# SECTION 5: get_metadata()
# ============================================================================


class TestManagerGetMetadata:
    """get_metadata() tests."""

    def test_get_existing(self) -> None:
        m = _manager()
        m.register_template(_make_template(name="My Template"))
        meta = m.get_metadata("test-template")
        assert meta.name == "My Template"

    def test_get_nonexistent_raises(self) -> None:
        m = _manager()
        with pytest.raises(TemplateNotFoundError):
            m.get_metadata("missing")


# ============================================================================
# SECTION 6: validate_template()
# ============================================================================


class TestManagerValidate:
    """validate_template() tests."""

    def test_validate_valid(self) -> None:
        m = _manager()
        t = _make_template()
        result = m.validate_template(t)
        assert result.valid is True
        assert isinstance(result, TemplateValidationResult)

    def test_validate_invalid(self) -> None:
        m = _manager()
        # Create a template with invalid data (spaces in ID)
        meta = _make_metadata(id="has spaces")
        t = Template(metadata=meta, content={"x": 1})
        result = m.validate_template(t)
        assert result.valid is False
        assert len(result.issues) > 0

    def test_validate_does_not_register(self) -> None:
        m = _manager()
        t = _make_template()
        m.validate_template(t)
        assert m.count() == 0


# ============================================================================
# SECTION 7: list_templates() and list_by_type()
# ============================================================================


class TestManagerList:
    """list_templates() and list_by_type() tests."""

    def test_list_empty(self) -> None:
        m = _manager()
        assert m.list_templates() == []

    def test_list_after_register(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        result = m.list_templates()
        assert len(result) == 1
        assert result[0].id == "test-template"

    def test_list_sorted_deterministically(self) -> None:
        m = _manager()
        m.register_template(_make_template(id="z-tpl"))
        m.register_template(_make_template(id="a-tpl"))
        m.register_template(_make_template(id="m-tpl"))
        result = m.list_templates()
        ids = [s.id for s in result]
        assert ids == ["a-tpl", "m-tpl", "z-tpl"]

    def test_list_by_type(self) -> None:
        m = _manager()
        m.register_template(_make_template(id="p1", template_type=TemplateType.PROJECT))
        m.register_template(_make_template(id="s1", template_type=TemplateType.SCENE))
        result = m.list_by_type(TemplateType.PROJECT)
        assert len(result) == 1
        assert result[0].id == "p1"

    def test_list_by_type_empty(self) -> None:
        m = _manager()
        m.register_template(_make_template(id="p1", template_type=TemplateType.PROJECT))
        result = m.list_by_type(TemplateType.SCENE)
        assert result == []


# ============================================================================
# SECTION 8: has(), count(), clear()
# ============================================================================


class TestManagerQueries:
    """has(), count(), clear() tests."""

    def test_has(self) -> None:
        m = _manager()
        assert m.has("x") is False
        m.register_template(_make_template())
        assert m.has("test-template") is True

    def test_count(self) -> None:
        m = _manager()
        assert m.count() == 0
        m.register_template(_make_template(id="a"))
        assert m.count() == 1
        m.register_template(_make_template(id="b"))
        assert m.count() == 2

    def test_clear(self) -> None:
        m = _manager()
        m.register_template(_make_template(id="a"))
        m.register_template(_make_template(id="b"))
        m.clear()
        assert m.count() == 0
        assert m.list_templates() == []


# ============================================================================
# SECTION 9: Determinism
# ============================================================================


class TestManagerDeterminism:
    """Verify deterministic behavior."""

    def test_list_deterministic(self) -> None:
        m = _manager()
        m.register_template(_make_template(id="b"))
        m.register_template(_make_template(id="a"))
        r1 = m.list_templates()
        r2 = m.list_templates()
        assert [s.id for s in r1] == [s.id for s in r2]

    def test_has_deterministic(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        assert m.has("test-template") is True
        assert m.has("test-template") is True


# ============================================================================
# SECTION 10: Error handling
# ============================================================================


class TestManagerErrors:
    """Error handling tests."""

    def test_not_found_error_has_id(self) -> None:
        m = _manager()
        with pytest.raises(TemplateNotFoundError) as exc_info:
            m.get_template("missing")
        assert exc_info.value.template_id == "missing"

    def test_duplicate_error_has_id(self) -> None:
        m = _manager()
        m.register_template(_make_template())
        with pytest.raises(TemplateDuplicateError) as exc_info:
            m.register_template(_make_template())
        assert exc_info.value.template_id == "test-template"

    def test_validation_error_has_issues(self) -> None:
        m = _manager()
        meta = _make_metadata(id="bad id")
        t = Template(metadata=meta, content={"x": 1})
        with pytest.raises(TemplateValidationError) as exc_info:
            m.register_template(t)
        assert len(exc_info.value.issues) > 0


# ============================================================================
# SECTION 11: discover() and discover_from() (M2)
# ============================================================================


class TestManagerDiscover:
    """discover() and discover_from() tests."""

    def test_discover_empty_dirs(self) -> None:
        """Discover with no configured dirs returns empty."""
        m = TemplateManager()
        result = m.discover()
        assert result == []

    def test_discover_from_directory(self, tmp_path: pathlib.Path) -> None:
        """Discover from a specific directory."""
        tpl = (
            'metadata:\n'
            '  id: "discovered"\n'
            '  name: "Discovered"\n'
            '  version: "1.0.0"\n'
            '  template_type: "project"\n'
            'content:\n'
            '  key: "value"\n'
        )
        (tmp_path / "test.yaml").write_text(tpl, encoding="utf-8")
        m = TemplateManager()
        result = m.discover_from(tmp_path)
        assert len(result) == 1
        assert result[0].id == "discovered"

    def test_discover_from_nonexistent(self, tmp_path: pathlib.Path) -> None:
        """Discover from non-existent dir returns empty."""
        m = TemplateManager()
        result = m.discover_from(tmp_path / "nope")
        assert result == []

    def test_discover_with_configured_dirs(self, tmp_path: pathlib.Path) -> None:
        """Discover scans configured template directories."""
        tpl = (
            'metadata:\n'
            '  id: "dir-tpl"\n'
            '  name: "Dir Template"\n'
            '  version: "1.0.0"\n'
            '  template_type: "project"\n'
            'content:\n'
            '  key: "value"\n'
        )
        (tmp_path / "t.yaml").write_text(tpl, encoding="utf-8")
        m = TemplateManager(template_dirs=[tmp_path])
        result = m.discover()
        assert len(result) == 1
        assert result[0].id == "dir-tpl"

    def test_discover_deterministic(self, tmp_path: pathlib.Path) -> None:
        """Discover returns deterministic results."""
        for i in range(5):
            tpl = (
                f'metadata:\n'
                f'  id: "tpl-{i}"\n'
                f'  name: "Template {i}"\n'
                f'  version: "1.0.0"\n'
                f'  template_type: "project"\n'
                f'content:\n'
                f'  key: "value"\n'
            )
            (tmp_path / f"t{i}.yaml").write_text(tpl, encoding="utf-8")
        m = TemplateManager(template_dirs=[tmp_path])
        r1 = m.discover()
        r2 = m.discover()
        assert [meta.id for meta in r1] == [meta.id for meta in r2]


# ============================================================================
# SECTION 12: search() and search_text() (M2)
# ============================================================================


class TestManagerSearch:
    """search() and search_text() tests."""

    def test_search_empty(self) -> None:
        """Search on empty registry returns empty result."""
        m = _manager()
        result = m.search_text("anything")
        assert result.total_count == 0

    def test_search_text_matches(self) -> None:
        """Text search finds matching templates."""
        m = _manager()
        m.register_template(_make_template(id="doc", name="Documentary"))
        m.register_template(_make_template(id="edu", name="Educational"))
        result = m.search_text("documentary")
        assert result.total_count == 1
        assert result.templates[0].id == "doc"

    def test_search_structured(self) -> None:
        """Structured search with type filter."""
        m = _manager()
        m.register_template(_make_template(id="p1", template_type=TemplateType.PROJECT))
        m.register_template(_make_template(id="s1", template_type=TemplateType.SCENE))
        query = TemplateSearchQuery(template_type=TemplateType.PROJECT)
        result = m.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "p1"

    def test_search_text_no_match(self) -> None:
        """Text search with no matches."""
        m = _manager()
        m.register_template(_make_template(name="Alpha"))
        result = m.search_text("zzz")
        assert result.total_count == 0

    def test_search_returns_summaries(self) -> None:
        """Search returns TemplateSummary objects."""
        m = _manager()
        m.register_template(_make_template())
        result = m.search_text("test")
        from docshort.templates.models import TemplateSummary

        assert isinstance(result.templates[0], TemplateSummary)


# ============================================================================
# SECTION 13: filter() (M2)
# ============================================================================


class TestManagerFilter:
    """filter() tests."""

    def test_filter_empty(self) -> None:
        """Filter on empty registry returns empty."""
        m = _manager()
        result = m.filter()
        assert result == []

    def test_filter_by_type(self) -> None:
        """Filter by template type."""
        m = _manager()
        m.register_template(_make_template(id="p1", template_type=TemplateType.PROJECT))
        m.register_template(_make_template(id="s1", template_type=TemplateType.SCENE))
        result = m.filter(template_type=TemplateType.PROJECT)
        assert len(result) == 1
        assert result[0].id == "p1"

    def test_filter_by_source(self) -> None:
        """Filter by source."""
        m = _manager()
        m.register_template(_make_template(id="a", source=TemplateSource.BUILTIN))
        m.register_template(_make_template(id="b", source=TemplateSource.USER))
        result = m.filter(source=TemplateSource.BUILTIN)
        assert len(result) == 1
        assert result[0].id == "a"

    def test_filter_by_tags(self) -> None:
        """Filter by tags."""
        m = _manager()
        meta_a = _make_metadata(id="a", tags=("doc", "std"))
        meta_b = _make_metadata(id="b", tags=("doc", "quick"))
        m.register_template(Template(metadata=meta_a, content={"k": "v"}))
        m.register_template(Template(metadata=meta_b, content={"k": "v"}))
        result = m.filter(tags=("doc", "std"))
        assert len(result) == 1
        assert result[0].id == "a"

    def test_filter_by_visibility(self) -> None:
        """Filter by visibility."""
        m = _manager()
        m.register_template(_make_template(id="a"))
        meta_b = _make_metadata(id="b", visibility=TemplateVisibility.PRIVATE)
        m.register_template(Template(metadata=meta_b, content={"k": "v"}))
        result = m.filter(visibility=TemplateVisibility.PRIVATE)
        assert len(result) == 1
        assert result[0].id == "b"

    def test_filter_no_criteria_returns_all(self) -> None:
        """No criteria returns all templates."""
        m = _manager()
        m.register_template(_make_template(id="a"))
        m.register_template(_make_template(id="b"))
        result = m.filter()
        assert len(result) == 2


# ============================================================================
# SECTION 14: refresh() (M2)
# ============================================================================


class TestManagerRefresh:
    """refresh() tests."""

    def test_refresh_empty_dirs(self) -> None:
        """Refresh with no dirs returns empty."""
        m = TemplateManager()
        result = m.refresh()
        assert result == []

    def test_refresh_returns_new_metadata(self, tmp_path: pathlib.Path) -> None:
        """Refresh discovers new templates."""
        tpl = (
            'metadata:\n'
            '  id: "refreshed"\n'
            '  name: "Refreshed"\n'
            '  version: "1.0.0"\n'
            '  template_type: "project"\n'
            'content:\n'
            '  key: "value"\n'
        )
        (tmp_path / "t.yaml").write_text(tpl, encoding="utf-8")
        m = TemplateManager(template_dirs=[tmp_path])
        result = m.refresh()
        assert len(result) == 1
        assert result[0].id == "refreshed"


# ============================================================================
# SECTION 15: Architecture boundaries
# ============================================================================


class TestArchitectureBoundaries:
    """Verify no forbidden imports in the templates module."""

    def test_no_forbidden_imports(self) -> None:
        """AST-parse every Python file in templates/ and check imports."""
        for py_file in TEMPLATES_DIR.rglob("*.py"):
            if py_file.name == "__pycache__":
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        for forbidden in FORBIDDEN_IMPORTS:
                            assert not alias.name.startswith(forbidden), (
                                f"{py_file.name}: imports forbidden module {alias.name!r}"
                            )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    for forbidden in FORBIDDEN_IMPORTS:
                        assert not node.module.startswith(forbidden), (
                            f"{py_file.name}: from-imports forbidden module {node.module!r}"
                        )
