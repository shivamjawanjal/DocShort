"""Comprehensive tests for Template Manager registry (TASK-016 Milestone 1).

Tests cover:

    - TemplateRegistry construction
    - add() — registration
    - remove() — unregistration
    - get() — lookup
    - has() — existence check
    - count() — size
    - clear() — reset
    - all_ids() — deterministic ordering
    - all_states() — deterministic ordering
    - by_type() — type filtering
    - by_source() — source filtering
    - by_tag() — tag filtering
    - Duplicate detection
    - Error cases
    - Edge cases

Target: 30 tests.
"""

from __future__ import annotations

from typing import Any

import pytest

from docshort.templates import (
    Template,
    TemplateDuplicateError,
    TemplateMetadata,
    TemplateNotFoundError,
    TemplateRegistry,
    TemplateSource,
    TemplateState,
    TemplateType,
)

# ============================================================================
# Helpers
# ============================================================================


def _make_metadata(template_id: str = "test-template", **overrides: Any) -> TemplateMetadata:
    """Create a valid TemplateMetadata with optional overrides."""
    defaults: dict[str, Any] = {
        "id": template_id,
        "name": "Test Template",
        "version": "1.0.0",
        "template_type": TemplateType.PROJECT,
    }
    defaults.update(overrides)
    return TemplateMetadata(**defaults)


def _make_state(template_id: str = "test-template", **overrides: Any) -> TemplateState:
    """Create a valid TemplateState with optional overrides."""
    meta_overrides = dict(overrides)
    template_id_val = meta_overrides.pop("id", template_id)
    content = meta_overrides.pop("content", {"key": "value"})
    source = meta_overrides.pop("source", TemplateSource.USER)
    meta_overrides["source"] = source
    meta = _make_metadata(template_id=template_id_val, **meta_overrides)
    template = Template(metadata=meta, content=content)
    return TemplateState(template=template, source=source)


def _registry() -> TemplateRegistry:
    """Create an empty TemplateRegistry."""
    return TemplateRegistry()


# ============================================================================
# SECTION 1: Construction
# ============================================================================


class TestRegistryConstruction:
    """TemplateRegistry construction tests."""

    def test_construction(self) -> None:
        r = _registry()
        assert r.count() == 0
        assert r.all_ids() == ()
        assert r.all_states() == ()

    def test_has_after_construction(self) -> None:
        r = _registry()
        assert r.has("anything") is False


# ============================================================================
# SECTION 2: add() and get()
# ============================================================================


class TestRegistryAddGet:
    """add() and get() tests."""

    def test_add_and_get(self) -> None:
        r = _registry()
        state = _make_state("t1")
        r.add(state)
        result = r.get("t1")
        assert result is state

    def test_get_nonexistent_raises(self) -> None:
        r = _registry()
        with pytest.raises(TemplateNotFoundError):
            r.get("missing")

    def test_add_duplicate_raises(self) -> None:
        r = _registry()
        r.add(_make_state("t1"))
        with pytest.raises(TemplateDuplicateError):
            r.add(_make_state("t1"))

    def test_duplicate_error_has_template_id(self) -> None:
        r = _registry()
        r.add(_make_state("t1"))
        with pytest.raises(TemplateDuplicateError) as exc_info:
            r.add(_make_state("t1"))
        assert exc_info.value.template_id == "t1"


# ============================================================================
# SECTION 3: remove()
# ============================================================================


class TestRegistryRemove:
    """remove() tests."""

    def test_remove_existing(self) -> None:
        r = _registry()
        state = _make_state("t1")
        r.add(state)
        removed = r.remove("t1")
        assert removed is state
        assert r.has("t1") is False

    def test_remove_nonexistent_raises(self) -> None:
        r = _registry()
        with pytest.raises(TemplateNotFoundError):
            r.remove("missing")

    def test_remove_decreases_count(self) -> None:
        r = _registry()
        r.add(_make_state("t1"))
        r.add(_make_state("t2"))
        r.remove("t1")
        assert r.count() == 1


# ============================================================================
# SECTION 4: has() and count()
# ============================================================================


class TestRegistryHasCount:
    """has() and count() tests."""

    def test_has_existing(self) -> None:
        r = _registry()
        r.add(_make_state("t1"))
        assert r.has("t1") is True

    def test_has_nonexistent(self) -> None:
        r = _registry()
        assert r.has("missing") is False

    def test_count(self) -> None:
        r = _registry()
        assert r.count() == 0
        r.add(_make_state("t1"))
        assert r.count() == 1
        r.add(_make_state("t2"))
        assert r.count() == 2
        r.remove("t1")
        assert r.count() == 1


# ============================================================================
# SECTION 5: clear()
# ============================================================================


class TestRegistryClear:
    """clear() tests."""

    def test_clear(self) -> None:
        r = _registry()
        r.add(_make_state("t1"))
        r.add(_make_state("t2"))
        r.clear()
        assert r.count() == 0
        assert r.all_ids() == ()

    def test_clear_empty_registry(self) -> None:
        r = _registry()
        r.clear()
        assert r.count() == 0


# ============================================================================
# SECTION 6: all_ids() and all_states()
# ============================================================================


class TestRegistryAll:
    """all_ids() and all_states() ordering tests."""

    def test_all_ids_sorted(self) -> None:
        r = _registry()
        r.add(_make_state("z-template"))
        r.add(_make_state("a-template"))
        r.add(_make_state("m-template"))
        ids = r.all_ids()
        assert ids == ("a-template", "m-template", "z-template")

    def test_all_states_sorted(self) -> None:
        r = _registry()
        r.add(_make_state("z", version="1.0.0"))
        r.add(_make_state("a", version="2.0.0"))
        r.add(_make_state("m", version="1.0.0"))
        states = r.all_states()
        assert len(states) == 3
        # Sorted by (id, version)
        assert states[0].template.metadata.id == "a"
        assert states[1].template.metadata.id == "m"
        assert states[2].template.metadata.id == "z"


# ============================================================================
# SECTION 7: by_type(), by_source(), by_tag()
# ============================================================================


class TestRegistryFilters:
    """Filtering tests."""

    def test_by_type(self) -> None:
        r = _registry()
        r.add(_make_state("p1", template_type=TemplateType.PROJECT))
        r.add(_make_state("s1", template_type=TemplateType.SCENE))
        r.add(_make_state("p2", template_type=TemplateType.PROJECT))
        result = r.by_type(TemplateType.PROJECT)
        assert len(result) == 2
        assert all(s.template.metadata.template_type == TemplateType.PROJECT for s in result)

    def test_by_type_sorted(self) -> None:
        r = _registry()
        r.add(_make_state("z-proj", template_type=TemplateType.PROJECT))
        r.add(_make_state("a-proj", template_type=TemplateType.PROJECT))
        result = r.by_type(TemplateType.PROJECT)
        assert result[0].template.metadata.id == "a-proj"
        assert result[1].template.metadata.id == "z-proj"

    def test_by_type_empty(self) -> None:
        r = _registry()
        r.add(_make_state("p1", template_type=TemplateType.PROJECT))
        result = r.by_type(TemplateType.SCENE)
        assert result == ()

    def test_by_source(self) -> None:
        r = _registry()
        r.add(_make_state("b1", source=TemplateSource.BUILTIN))
        r.add(_make_state("u1", source=TemplateSource.USER))
        result = r.by_source(TemplateSource.BUILTIN)
        assert len(result) == 1
        assert result[0].template.metadata.source == TemplateSource.BUILTIN

    def test_by_tag(self) -> None:
        r = _registry()
        r.add(_make_state("t1", tags=("documentary", "standard")))
        r.add(_make_state("t2", tags=("educational",)))
        r.add(_make_state("t3", tags=("documentary", "cinematic")))
        result = r.by_tag("documentary")
        assert len(result) == 2

    def test_by_tag_empty(self) -> None:
        r = _registry()
        r.add(_make_state("t1", tags=("a",)))
        result = r.by_tag("nonexistent")
        assert result == ()


# ============================================================================
# SECTION 8: Instance-scoped registry
# ============================================================================


class TestInstanceScoped:
    """Verify registries are instance-scoped."""

    def test_separate_registries(self) -> None:
        r1 = _registry()
        r2 = _registry()
        r1.add(_make_state("t1"))
        assert r1.has("t1") is True
        assert r2.has("t1") is False

    def test_clear_one_does_not_affect_other(self) -> None:
        r1 = _registry()
        r2 = _registry()
        r1.add(_make_state("t1"))
        r2.add(_make_state("t2"))
        r1.clear()
        assert r1.count() == 0
        assert r2.count() == 1
