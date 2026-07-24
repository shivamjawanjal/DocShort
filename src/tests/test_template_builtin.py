"""Comprehensive tests for BuiltinTemplates (docshort.templates.builtin).

Tests cover:

    - Constructor (default and custom schema_version, builtin_dir)
    - list_ids (count, sorting, specific IDs)
    - discover (count, sorting, metadata fields)
    - get_metadata (specific templates, missing template)
    - get_all_metadata (count, sorting)
    - load (specific templates, missing template, content validation)
    - load_all (count, sorting, content validation)
    - get_builtins_path (returns Path, directory exists)
    - Integration (all 13 loadable, schema_version, source, content)

Target: 38 tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docshort.templates.builtin import BuiltinTemplates
from docshort.templates.exceptions import TemplateNotFoundError
from docshort.templates.models import (
    Template,
    TemplateMetadata,
    TemplateSource,
    TemplateType,
)

# Canonical IDs in alphabetical order.
BUILTIN_IDS_SORTED: tuple[str, ...] = (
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

EXPECTED_COUNT: int = 13


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture()
def builtins() -> BuiltinTemplates:
    """Return a default BuiltinTemplates instance."""
    return BuiltinTemplates()


@pytest.fixture()
def builtins_custom() -> BuiltinTemplates:
    """Return a BuiltinTemplates instance with a custom schema_version."""
    return BuiltinTemplates(schema_version="2.0.0")


# ============================================================================
# 1. Constructor tests
# ============================================================================


class TestConstructor:
    """Tests for BuiltinTemplates construction."""

    def test_default_schema_version(self, builtins: BuiltinTemplates) -> None:
        assert builtins._schema_version == "1.0.0"

    def test_custom_schema_version(self, builtins_custom: BuiltinTemplates) -> None:
        assert builtins_custom._schema_version == "2.0.0"

    def test_builtin_dir_property_points_to_correct_directory(
        self, builtins: BuiltinTemplates
    ) -> None:
        expected = Path(__file__).resolve().parent.parent / "docshort" / "templates" / "builtin"
        assert builtins.builtin_dir == expected


# ============================================================================
# 2. list_ids tests
# ============================================================================


class TestListIds:
    """Tests for BuiltinTemplates.list_ids."""

    def test_returns_13_ids(self, builtins: BuiltinTemplates) -> None:
        assert len(builtins.list_ids()) == EXPECTED_COUNT

    def test_returns_sorted_tuple(self, builtins: BuiltinTemplates) -> None:
        ids = builtins.list_ids()
        assert isinstance(ids, tuple)
        assert ids == tuple(sorted(ids))

    def test_includes_youtube_short(self, builtins: BuiltinTemplates) -> None:
        assert "youtube-short" in builtins.list_ids()

    def test_includes_blank(self, builtins: BuiltinTemplates) -> None:
        assert "blank" in builtins.list_ids()

    def test_includes_documentary(self, builtins: BuiltinTemplates) -> None:
        assert "documentary" in builtins.list_ids()

    def test_includes_cinematic(self, builtins: BuiltinTemplates) -> None:
        assert "cinematic" in builtins.list_ids()

    def test_matches_canonical_ids(self, builtins: BuiltinTemplates) -> None:
        assert builtins.list_ids() == BUILTIN_IDS_SORTED


# ============================================================================
# 3. discover tests
# ============================================================================


class TestDiscover:
    """Tests for BuiltinTemplates.discover."""

    def test_returns_13_metadata_objects(self, builtins: BuiltinTemplates) -> None:
        assert len(builtins.discover()) == EXPECTED_COUNT

    def test_returns_sorted_by_id(self, builtins: BuiltinTemplates) -> None:
        metadata = builtins.discover()
        ids = [m.id for m in metadata]
        assert ids == sorted(ids)

    def test_metadata_has_correct_ids(self, builtins: BuiltinTemplates) -> None:
        metadata = builtins.discover()
        ids = {m.id for m in metadata}
        assert ids == set(BUILTIN_IDS_SORTED)

    def test_metadata_source_is_builtin(self, builtins: BuiltinTemplates) -> None:
        for meta in builtins.discover():
            assert meta.source == TemplateSource.BUILTIN

    def test_metadata_has_correct_template_type(self, builtins: BuiltinTemplates) -> None:
        for meta in builtins.discover():
            assert meta.template_type == TemplateType.PROJECT


# ============================================================================
# 4. get_metadata tests
# ============================================================================


class TestGetMetadata:
    """Tests for BuiltinTemplates.get_metadata."""

    def test_youtube_short_returns_correct_metadata(self, builtins: BuiltinTemplates) -> None:
        meta = builtins.get_metadata("youtube-short")
        assert meta.id == "youtube-short"
        assert meta.source == TemplateSource.BUILTIN

    def test_blank_returns_correct_metadata(self, builtins: BuiltinTemplates) -> None:
        meta = builtins.get_metadata("blank")
        assert meta.id == "blank"
        assert meta.source == TemplateSource.BUILTIN

    def test_raises_for_nonexistent_id(self, builtins: BuiltinTemplates) -> None:
        with pytest.raises(TemplateNotFoundError):
            builtins.get_metadata("nonexistent-template")

    def test_author_is_docshort(self, builtins: BuiltinTemplates) -> None:
        meta = builtins.get_metadata("youtube-short")
        assert meta.author == "DocShort"


# ============================================================================
# 5. get_all_metadata tests
# ============================================================================


class TestGetAllMetadata:
    """Tests for BuiltinTemplates.get_all_metadata."""

    def test_returns_13_items(self, builtins: BuiltinTemplates) -> None:
        assert len(builtins.get_all_metadata()) == EXPECTED_COUNT

    def test_is_sorted_by_id(self, builtins: BuiltinTemplates) -> None:
        metadata = builtins.get_all_metadata()
        ids = [m.id for m in metadata]
        assert ids == sorted(ids)


# ============================================================================
# 6. load tests
# ============================================================================


class TestLoad:
    """Tests for BuiltinTemplates.load."""

    def test_youtube_short_returns_correct_template(self, builtins: BuiltinTemplates) -> None:
        template = builtins.load("youtube-short")
        assert isinstance(template, Template)
        assert template.id == "youtube-short"

    def test_blank_returns_template_with_content(self, builtins: BuiltinTemplates) -> None:
        template = builtins.load("blank")
        assert isinstance(template, Template)
        assert isinstance(template.content, dict)
        assert len(template.content) > 0

    def test_raises_for_nonexistent_id(self, builtins: BuiltinTemplates) -> None:
        with pytest.raises(TemplateNotFoundError):
            builtins.load("no-such-template")

    def test_returns_template_with_nonempty_content_dict(self, builtins: BuiltinTemplates) -> None:
        for tid in BUILTIN_IDS_SORTED:
            template = builtins.load(tid)
            assert isinstance(template.content, dict)
            assert len(template.content) > 0, f"{tid} has empty content"

    def test_returns_template_with_valid_metadata(self, builtins: BuiltinTemplates) -> None:
        template = builtins.load("documentary")
        assert isinstance(template.metadata, TemplateMetadata)
        assert template.metadata.id == "documentary"
        assert template.metadata.version
        assert template.metadata.name


# ============================================================================
# 7. load_all tests
# ============================================================================


class TestLoadAll:
    """Tests for BuiltinTemplates.load_all."""

    def test_returns_13_templates(self, builtins: BuiltinTemplates) -> None:
        assert len(builtins.load_all()) == EXPECTED_COUNT

    def test_returns_sorted_by_id(self, builtins: BuiltinTemplates) -> None:
        templates = builtins.load_all()
        ids = [t.id for t in templates]
        assert ids == sorted(ids)

    def test_all_templates_have_nonempty_content(self, builtins: BuiltinTemplates) -> None:
        for template in builtins.load_all():
            assert isinstance(template.content, dict)
            assert len(template.content) > 0, f"{template.id} has empty content"


# ============================================================================
# 8. get_builtins_path tests
# ============================================================================


class TestGetBuiltinsPath:
    """Tests for BuiltinTemplates.get_builtins_path."""

    def test_returns_path(self, builtins: BuiltinTemplates) -> None:
        result = builtins.get_builtins_path()
        assert isinstance(result, Path)

    def test_directory_exists(self, builtins: BuiltinTemplates) -> None:
        result = builtins.get_builtins_path()
        assert result.is_dir()


# ============================================================================
# 9. Integration tests
# ============================================================================


class TestIntegration:
    """End-to-end integration tests for all 13 built-in templates."""

    def test_all_13_templates_load_without_error(self, builtins: BuiltinTemplates) -> None:
        for tid in BUILTIN_IDS_SORTED:
            template = builtins.load(tid)
            assert template.id == tid

    def test_all_templates_have_schema_version(self, builtins: BuiltinTemplates) -> None:
        for tid in BUILTIN_IDS_SORTED:
            template = builtins.load(tid)
            assert template.metadata.schema_version == ">=1.0.0", f"{tid} schema_version mismatch"

    def test_all_templates_have_source_builtin(self, builtins: BuiltinTemplates) -> None:
        for tid in BUILTIN_IDS_SORTED:
            template = builtins.load(tid)
            assert template.metadata.source == TemplateSource.BUILTIN, (
                f"{tid} source is not builtin"
            )

    def test_all_templates_have_valid_content_dicts(self, builtins: BuiltinTemplates) -> None:
        for tid in BUILTIN_IDS_SORTED:
            template = builtins.load(tid)
            assert isinstance(template.content, dict)
            assert len(template.content) > 0, f"{tid} content is empty"
            for key in template.content:
                assert isinstance(key, str), f"{tid} content key is not str"
