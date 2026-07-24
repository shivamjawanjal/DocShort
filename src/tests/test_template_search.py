"""Comprehensive tests for Template Manager search engine (TASK-016 Milestone 2).

Tests cover:

    - TemplateSearchEngine construction
    - search() — structured search queries
    - search_text() — free text search
    - filter() — multi-dimensional filtering
    - Text matching (case-insensitive, multi-word AND)
    - Tag matching
    - Version range filtering
    - Pagination (limit/offset)
    - Deterministic ordering
    - Edge cases (empty query, no results, special characters)

Target: 45 tests.
"""

from __future__ import annotations

import pytest

from docshort.templates.models import (
    Template,
    TemplateMetadata,
    TemplateSearchQuery,
    TemplateSource,
    TemplateStatus,
    TemplateSummary,
    TemplateType,
    TemplateVisibility,
)
from docshort.templates.registry import TemplateRegistry
from docshort.templates.search_engine import TemplateSearchEngine

# ============================================================================
# Helpers
# ============================================================================


def _make_metadata(
    template_id: str = "test-template",
    name: str = "Test Template",
    description: str = "A test template",
    template_type: TemplateType = TemplateType.PROJECT,
    source: TemplateSource = TemplateSource.USER,
    status: TemplateStatus = TemplateStatus.ACTIVE,
    visibility: TemplateVisibility = TemplateVisibility.PUBLIC,
    tags: tuple[str, ...] = ("test",),
    author: str = "Test Author",
    version: str = "1.0.0",
) -> TemplateMetadata:
    """Create a valid TemplateMetadata."""
    return TemplateMetadata(
        id=template_id,
        name=name,
        version=version,
        template_type=template_type,
        source=source,
        status=status,
        visibility=visibility,
        tags=tags,
        author=author,
        description=description,
    )


def _make_template(
    template_id: str = "test-template",
    name: str = "Test Template",
    description: str = "A test template",
    template_type: TemplateType = TemplateType.PROJECT,
    source: TemplateSource = TemplateSource.USER,
    status: TemplateStatus = TemplateStatus.ACTIVE,
    visibility: TemplateVisibility = TemplateVisibility.PUBLIC,
    tags: tuple[str, ...] = ("test",),
    author: str = "Test Author",
    version: str = "1.0.0",
) -> Template:
    """Create a valid Template."""
    meta = _make_metadata(
        template_id=template_id,
        name=name,
        description=description,
        template_type=template_type,
        source=source,
        status=status,
        visibility=visibility,
        tags=tags,
        author=author,
        version=version,
    )
    return Template(metadata=meta, content={"key": "value"})


def _register_templates(registry: TemplateRegistry, *templates: Template) -> None:
    """Register multiple templates in the registry."""
    for template in templates:
        from docshort.templates.models import TemplateState

        state = TemplateState(template=template, source=template.metadata.source)
        registry.add(state)


def _make_engine(*templates: Template) -> tuple[TemplateSearchEngine, TemplateRegistry]:
    """Create a search engine with pre-registered templates."""
    registry = TemplateRegistry()
    _register_templates(registry, *templates)
    return TemplateSearchEngine(registry), registry


# ============================================================================
# SECTION 1: Construction
# ============================================================================


class TestSearchEngineConstruction:
    """Test TemplateSearchEngine construction."""

    def test_construction(self) -> None:
        """Can construct with a registry."""
        registry = TemplateRegistry()
        engine = TemplateSearchEngine(registry)
        assert engine is not None


# ============================================================================
# SECTION 2: search_text()
# ============================================================================


class TestSearchText:
    """Test free text search."""

    def test_empty_text_returns_all(self) -> None:
        """Empty text returns all templates."""
        t1 = _make_template(template_id="a", name="Alpha")
        t2 = _make_template(template_id="b", name="Beta")
        engine, _ = _make_engine(t1, t2)
        result = engine.search_text("")
        assert result.total_count == 2

    def test_text_matches_name(self) -> None:
        """Text search matches against name."""
        t1 = _make_template(template_id="doc", name="Documentary Project")
        t2 = _make_template(template_id="edu", name="Educational Project")
        engine, _ = _make_engine(t1, t2)
        result = engine.search_text("documentary")
        assert result.total_count == 1
        assert result.templates[0].id == "doc"

    def test_text_matches_description(self) -> None:
        """Text search matches against description."""
        t1 = _make_template(
            template_id="a", name="Template A", description="For cooking tutorials"
        )
        t2 = _make_template(
            template_id="b", name="Template B", description="For science videos"
        )
        engine, _ = _make_engine(t1, t2)
        result = engine.search_text("cooking")
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_text_matches_author(self) -> None:
        """Text search matches against author."""
        t1 = _make_template(template_id="a", name="A", author="Alice Smith")
        t2 = _make_template(template_id="b", name="B", author="Bob Jones")
        engine, _ = _make_engine(t1, t2)
        result = engine.search_text("alice")
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_text_matches_tags(self) -> None:
        """Text search matches against tags."""
        t1 = _make_template(template_id="a", name="A", tags=("documentary", "standard"))
        t2 = _make_template(template_id="b", name="B", tags=("educational", "quick"))
        engine, _ = _make_engine(t1, t2)
        result = engine.search_text("documentary")
        assert result.total_count == 1

    def test_text_case_insensitive(self) -> None:
        """Text search is case-insensitive."""
        t1 = _make_template(template_id="a", name="My Template")
        engine, _ = _make_engine(t1)
        result = engine.search_text("MY TEMPLATE")
        assert result.total_count == 1

    def test_text_multi_word_and(self) -> None:
        """Multi-word text requires all words to match."""
        t1 = _make_template(
            template_id="a", name="Documentary Project", description="Standard documentary"
        )
        t2 = _make_template(
            template_id="b", name="Educational Project", description="Standard educational"
        )
        engine, _ = _make_engine(t1, t2)
        result = engine.search_text("documentary standard")
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_text_no_match(self) -> None:
        """Text that matches nothing returns empty result."""
        t1 = _make_template(template_id="a", name="Alpha")
        engine, _ = _make_engine(t1)
        result = engine.search_text("zzz")
        assert result.total_count == 0
        assert len(result.templates) == 0

    def test_text_returns_summaries(self) -> None:
        """Search returns TemplateSummary objects."""
        t1 = _make_template(template_id="a", name="Alpha")
        engine, _ = _make_engine(t1)
        result = engine.search_text("alpha")
        assert len(result.templates) == 1
        assert isinstance(result.templates[0], TemplateSummary)

    def test_text_search_deterministic(self) -> None:
        """Same text search produces same results."""
        t1 = _make_template(template_id="a", name="Alpha")
        t2 = _make_template(template_id="b", name="Beta")
        engine, _ = _make_engine(t1, t2)
        r1 = engine.search_text("a")
        r2 = engine.search_text("a")
        assert [t.id for t in r1.templates] == [t.id for t in r2.templates]


# ============================================================================
# SECTION 3: search() — structured queries
# ============================================================================


class TestSearchStructured:
    """Test structured search queries."""

    def test_search_by_type(self) -> None:
        """Filter by template type."""
        t1 = _make_template(template_id="a", name="A", template_type=TemplateType.PROJECT)
        t2 = _make_template(template_id="b", name="B", template_type=TemplateType.SCRIPT)
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(template_type=TemplateType.PROJECT)
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_search_by_source(self) -> None:
        """Filter by source."""
        t1 = _make_template(template_id="a", name="A", source=TemplateSource.BUILTIN)
        t2 = _make_template(template_id="b", name="B", source=TemplateSource.USER)
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(source=TemplateSource.BUILTIN)
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_search_by_status(self) -> None:
        """Filter by status."""
        t1 = _make_template(template_id="a", name="A", status=TemplateStatus.ACTIVE)
        t2 = _make_template(template_id="b", name="B", status=TemplateStatus.DEPRECATED)
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(status=TemplateStatus.ACTIVE)
        result = engine.search(query)
        assert result.total_count == 1

    def test_search_by_visibility(self) -> None:
        """Filter by visibility."""
        t1 = _make_template(template_id="a", name="A", visibility=TemplateVisibility.PUBLIC)
        t2 = _make_template(template_id="b", name="B", visibility=TemplateVisibility.PRIVATE)
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(visibility=TemplateVisibility.PRIVATE)
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "b"

    def test_search_by_tags(self) -> None:
        """Filter by tags (AND logic)."""
        t1 = _make_template(template_id="a", name="A", tags=("doc", "standard"))
        t2 = _make_template(template_id="b", name="B", tags=("doc", "quick"))
        t3 = _make_template(template_id="c", name="C", tags=("edu", "standard"))
        engine, _ = _make_engine(t1, t2, t3)
        query = TemplateSearchQuery(tags=("doc", "standard"))
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_search_by_text_and_type(self) -> None:
        """Combine text search with type filter."""
        t1 = _make_template(
            template_id="a", name="Documentary Project", template_type=TemplateType.PROJECT
        )
        t2 = _make_template(
            template_id="b", name="Documentary Script", template_type=TemplateType.SCRIPT
        )
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(text="documentary", template_type=TemplateType.PROJECT)
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_search_version_min(self) -> None:
        """Filter by minimum version."""
        t1 = _make_template(template_id="a", name="A", version="1.0.0")
        t2 = _make_template(template_id="b", name="B", version="2.0.0")
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(min_version="2.0.0")
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "b"

    def test_search_version_max(self) -> None:
        """Filter by maximum version."""
        t1 = _make_template(template_id="a", name="A", version="1.0.0")
        t2 = _make_template(template_id="b", name="B", version="2.0.0")
        engine, _ = _make_engine(t1, t2)
        query = TemplateSearchQuery(max_version="1.5.0")
        result = engine.search(query)
        assert result.total_count == 1
        assert result.templates[0].id == "a"

    def test_search_version_range(self) -> None:
        """Filter by version range (inclusive)."""
        t1 = _make_template(template_id="a", name="A", version="1.0.0")
        t2 = _make_template(template_id="b", name="B", version="1.5.0")
        t3 = _make_template(template_id="c", name="C", version="2.0.0")
        engine, _ = _make_engine(t1, t2, t3)
        query = TemplateSearchQuery(min_version="1.0.0", max_version="1.5.0")
        result = engine.search(query)
        assert result.total_count == 2
        ids = [t.id for t in result.templates]
        assert "a" in ids
        assert "b" in ids

    def test_search_returns_query(self) -> None:
        """Search result includes the original query."""
        engine, _ = _make_engine()
        query = TemplateSearchQuery(text="test")
        result = engine.search(query)
        assert result.query == query

    def test_search_empty_returns_all(self) -> None:
        """Empty query returns all templates."""
        t1 = _make_template(template_id="a", name="A")
        t2 = _make_template(template_id="b", name="B")
        engine, _ = _make_engine(t1, t2)
        result = engine.search(TemplateSearchQuery())
        assert result.total_count == 2


# ============================================================================
# SECTION 4: filter()
# ============================================================================


class TestFilter:
    """Test filtering API."""

    def test_filter_by_type(self) -> None:
        """Filter by template type."""
        t1 = _make_template(template_id="a", name="A", template_type=TemplateType.PROJECT)
        t2 = _make_template(template_id="b", name="B", template_type=TemplateType.SCRIPT)
        engine, _ = _make_engine(t1, t2)
        result = engine.filter(template_type=TemplateType.PROJECT)
        assert len(result) == 1
        assert result[0].id == "a"

    def test_filter_by_source(self) -> None:
        """Filter by source."""
        t1 = _make_template(template_id="a", name="A", source=TemplateSource.BUILTIN)
        t2 = _make_template(template_id="b", name="B", source=TemplateSource.USER)
        engine, _ = _make_engine(t1, t2)
        result = engine.filter(source=TemplateSource.BUILTIN)
        assert len(result) == 1

    def test_filter_by_tags(self) -> None:
        """Filter by tags."""
        t1 = _make_template(template_id="a", name="A", tags=("doc",))
        t2 = _make_template(template_id="b", name="B", tags=("edu",))
        engine, _ = _make_engine(t1, t2)
        result = engine.filter(tags=("doc",))
        assert len(result) == 1

    def test_filter_by_version_range(self) -> None:
        """Filter by version range."""
        t1 = _make_template(template_id="a", name="A", version="1.0.0")
        t2 = _make_template(template_id="b", name="B", version="3.0.0")
        engine, _ = _make_engine(t1, t2)
        result = engine.filter(min_version="2.0.0")
        assert len(result) == 1
        assert result[0].id == "b"

    def test_filter_by_visibility(self) -> None:
        """Filter by visibility."""
        t1 = _make_template(template_id="a", name="A", visibility=TemplateVisibility.PUBLIC)
        t2 = _make_template(template_id="b", name="B", visibility=TemplateVisibility.PRIVATE)
        engine, _ = _make_engine(t1, t2)
        result = engine.filter(visibility=TemplateVisibility.PRIVATE)
        assert len(result) == 1

    def test_filter_no_criteria_returns_all(self) -> None:
        """No criteria returns all templates."""
        t1 = _make_template(template_id="a", name="A")
        t2 = _make_template(template_id="b", name="B")
        engine, _ = _make_engine(t1, t2)
        result = engine.filter()
        assert len(result) == 2

    def test_filter_deterministic(self) -> None:
        """Filter results are sorted deterministically."""
        t1 = _make_template(template_id="z", name="Z")
        t2 = _make_template(template_id="a", name="A")
        engine, _ = _make_engine(t1, t2)
        result = engine.filter()
        assert [t.id for t in result] == ["a", "z"]


# ============================================================================
# SECTION 5: Pagination
# ============================================================================


class TestPagination:
    """Test search pagination (limit/offset)."""

    def test_limit(self) -> None:
        """Limit restricts number of results."""
        templates = [
            _make_template(template_id=f"t{i}", name=f"Template {i}")
            for i in range(10)
        ]
        engine, _ = _make_engine(*templates)
        query = TemplateSearchQuery(limit=3)
        result = engine.search(query)
        assert len(result.templates) == 3
        assert result.total_count == 10

    def test_offset(self) -> None:
        """Offset skips results."""
        templates = [
            _make_template(template_id=f"t{i}", name=f"Template {i}")
            for i in range(10)
        ]
        engine, _ = _make_engine(*templates)
        query = TemplateSearchQuery(offset=7)
        result = engine.search(query)
        assert len(result.templates) == 3
        assert result.total_count == 10

    def test_limit_and_offset(self) -> None:
        """Limit and offset work together."""
        templates = [
            _make_template(template_id=f"t{i}", name=f"Template {i}")
            for i in range(10)
        ]
        engine, _ = _make_engine(*templates)
        query = TemplateSearchQuery(limit=2, offset=3)
        result = engine.search(query)
        assert len(result.templates) == 2
        assert result.total_count == 10

    def test_offset_beyond_total(self) -> None:
        """Offset beyond total returns empty."""
        t1 = _make_template(template_id="a", name="A")
        engine, _ = _make_engine(t1)
        query = TemplateSearchQuery(offset=100)
        result = engine.search(query)
        assert len(result.templates) == 0
        assert result.total_count == 1


# ============================================================================
# SECTION 6: Edge cases
# ============================================================================


class TestSearchEdgeCases:
    """Test edge cases."""

    def test_search_empty_registry(self) -> None:
        """Search on empty registry returns empty result."""
        engine, _ = _make_engine()
        result = engine.search_text("anything")
        assert result.total_count == 0
        assert len(result.templates) == 0

    def test_search_no_match(self) -> None:
        """Search with no matches returns empty."""
        t1 = _make_template(template_id="a", name="Alpha")
        engine, _ = _make_engine(t1)
        query = TemplateSearchQuery(
            template_type=TemplateType.SCRIPT
        )  # t1 is PROJECT
        result = engine.search(query)
        assert result.total_count == 0

    def test_search_execution_time_recorded(self) -> None:
        """Search records execution time."""
        t1 = _make_template(template_id="a", name="A")
        engine, _ = _make_engine(t1)
        result = engine.search_text("a")
        assert result.execution_ms >= 0.0

    def test_search_special_characters_in_text(self) -> None:
        """Special characters in search text are handled."""
        t1 = _make_template(template_id="a", name="Template v1.0 (beta)")
        engine, _ = _make_engine(t1)
        result = engine.search_text("(beta)")
        assert result.total_count == 1

    def test_search_single_template(self) -> None:
        """Search with single template."""
        t1 = _make_template(
            template_id="solo",
            name="Solo Template",
            description="Only one",
            tags=("unique",),
        )
        engine, _ = _make_engine(t1)
        result = engine.search_text("solo")
        assert result.total_count == 1
        assert result.templates[0].id == "solo"
