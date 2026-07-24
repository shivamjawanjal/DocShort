"""Comprehensive tests for Template Manager validator (TASK-016 Milestone 1).

Tests cover:

    - TemplateValidator construction
    - Metadata validation (all 17 rule codes)
    - Content validation
    - Variables validation
    - Examples validation
    - Side-effect-free validation
    - Edge cases

Target: 50 tests.
"""

from __future__ import annotations

from typing import Any

from docshort.templates import (
    CompatibilityLevel,
    Template,
    TemplateMetadata,
    TemplateSource,
    TemplateStatus,
    TemplateType,
    TemplateValidator,
    TemplateVisibility,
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
    variables = overrides.pop("variables", None)
    examples = overrides.pop("examples", None)
    for key in ("id", "name", "version", "template_type"):
        if key in overrides:
            meta_overrides[key] = overrides.pop(key)
    meta = _make_metadata(**meta_overrides)
    return Template(
        metadata=meta,
        content=content,
        variables=variables,
        examples=examples,
    )


def _validator() -> TemplateValidator:
    """Create a TemplateValidator instance."""
    return TemplateValidator()


# ============================================================================
# SECTION 1: Construction
# ============================================================================


class TestValidatorConstruction:
    """TemplateValidator construction tests."""

    def test_construction(self) -> None:
        v = _validator()
        assert isinstance(v, TemplateValidator)


# ============================================================================
# SECTION 2: Valid templates
# ============================================================================


class TestValidTemplates:
    """Validate that valid templates pass validation."""

    def test_valid_minimal_template(self) -> None:
        t = _make_template()
        result = _validator().validate(t)
        assert result.valid is True
        assert result.issues == ()

    def test_valid_full_template(self) -> None:
        t = _make_template(
            variables={"topic": {"type": "string", "default": ""}},
            examples={"basic": {"topic": "Test"}},
        )
        result = _validator().validate(t)
        assert result.valid is True

    def test_result_has_template_id(self) -> None:
        t = _make_template(id="my-id")
        result = _validator().validate(t)
        assert result.template_id == "my-id"

    def test_result_has_checked_fields(self) -> None:
        t = _make_template()
        result = _validator().validate(t)
        assert result.checked_fields > 0

    def test_result_has_execution_ms(self) -> None:
        t = _make_template()
        result = _validator().validate(t)
        assert result.execution_ms >= 0


# ============================================================================
# SECTION 3: TV-001 Missing required fields
# ============================================================================


class TestTV001:
    """TV-001: Missing required metadata field."""

    def test_missing_id(self) -> None:
        # __post_init__ raises for empty id, so we bypass it for this test
        meta = object.__new__(TemplateMetadata)
        object.__setattr__(meta, "id", "")
        object.__setattr__(meta, "name", "Test")
        object.__setattr__(meta, "version", "1.0.0")
        object.__setattr__(meta, "template_type", TemplateType.PROJECT)
        object.__setattr__(meta, "author", "")
        object.__setattr__(meta, "description", "")
        object.__setattr__(meta, "schema_version", ">=1.0.0")
        object.__setattr__(meta, "tags", ())
        object.__setattr__(meta, "source", TemplateSource.USER)
        object.__setattr__(meta, "status", TemplateStatus.ACTIVE)
        object.__setattr__(meta, "visibility", TemplateVisibility.PUBLIC)
        object.__setattr__(meta, "compatibility", CompatibilityLevel.FULL)
        object.__setattr__(meta, "dependencies", ())
        object.__setattr__(meta, "target_version", "")
        object.__setattr__(meta, "license", "")
        object.__setattr__(meta, "homepage", "")
        object.__setattr__(meta, "created_at", "")
        object.__setattr__(meta, "updated_at", "")
        object.__setattr__(meta, "extra_metadata", None)
        # Test the validator directly with the invalid metadata
        issues, _checked = _validator()._validate_metadata(meta)  # type: ignore[attr-defined]
        # The validator catches this
        assert any(i.code == "TV-001" for i in issues)

    def test_valid_id(self) -> None:
        t = _make_template()
        result = _validator().validate(t)
        tv001 = [i for i in result.issues if i.code == "TV-001"]
        assert tv001 == []


# ============================================================================
# SECTION 4: TV-003 Invalid version
# ============================================================================


class TestTV003:
    """TV-003: Invalid version format."""

    def test_invalid_version(self) -> None:
        meta = _make_metadata(version="not-a-version")
        t = Template(metadata=meta, content={"x": 1})
        result = _validator().validate(t)
        assert any(i.code == "TV-003" for i in result.issues)

    def test_valid_version(self) -> None:
        t = _make_template(version="1.0.0")
        result = _validator().validate(t)
        assert not any(i.code == "TV-003" for i in result.issues)


# ============================================================================
# SECTION 5: TV-015 Invalid ID format
# ============================================================================


class TestTV015:
    """TV-015: ID format is invalid."""

    def test_id_with_spaces(self) -> None:
        meta = _make_metadata(id="has spaces")
        t = Template(metadata=meta, content={"x": 1})
        result = _validator().validate(t)
        assert any(i.code == "TV-015" for i in result.issues)

    def test_id_starting_with_digit(self) -> None:
        meta = _make_metadata(id="123test")
        t = Template(metadata=meta, content={"x": 1})
        result = _validator().validate(t)
        assert any(i.code == "TV-015" for i in result.issues)

    def test_valid_id(self) -> None:
        t = _make_template(id="valid-id_123")
        result = _validator().validate(t)
        assert not any(i.code == "TV-015" for i in result.issues)


# ============================================================================
# SECTION 6: TV-009/TV-010/TV-011 Content validation
# ============================================================================


class TestContentValidation:
    """TV-009, TV-010, TV-011: Content validation."""

    def test_content_not_dict(self) -> None:
        """TV-009: Content must be a dict."""
        # We can't construct a Template with non-dict content due to
        # type hints, but we test the validator directly.
        v = _validator()
        issues, _checked = v._validate_content("not a dict")  # type: ignore[arg-type]
        assert any(i.code == "TV-009" for i in issues)

    def test_content_empty(self) -> None:
        """TV-010: Content must be non-empty."""
        v = _validator()
        issues, _ = v._validate_content({})
        assert any(i.code == "TV-010" for i in issues)

    def test_content_none_root_value(self) -> None:
        """TV-011: Content has None root values."""
        t = _make_template(content={"key": None})
        result = _validator().validate(t)
        assert any(i.code == "TV-011" for i in result.issues)

    def test_content_valid(self) -> None:
        t = _make_template(content={"key": "value", "count": 42})
        result = _validator().validate(t)
        content_issues = [i for i in result.issues if i.code.startswith("TV-00")]
        assert content_issues == []


# ============================================================================
# SECTION 7: TV-012/TV-013 Variables validation
# ============================================================================


class TestVariablesValidation:
    """TV-012, TV-013: Variables validation."""

    def test_variables_not_dict(self) -> None:
        """TV-012: Variables must be a dict."""
        v = _validator()
        issues, _ = v._validate_variables("not a dict")  # type: ignore[arg-type]
        assert any(i.code == "TV-012" for i in issues)

    def test_variable_missing_type_key(self) -> None:
        """TV-013: Variable must declare a 'type' key."""
        t = _make_template(variables={"topic": {"default": ""}})
        result = _validator().validate(t)
        assert any(i.code == "TV-013" for i in result.issues)

    def test_variable_with_type_key(self) -> None:
        t = _make_template(variables={"topic": {"type": "string"}})
        result = _validator().validate(t)
        var_issues = [i for i in result.issues if i.code.startswith("TV-01")]
        assert not any(i.code == "TV-013" for i in var_issues)


# ============================================================================
# SECTION 8: TV-014 Examples validation
# ============================================================================


class TestExamplesValidation:
    """TV-014: Examples validation."""

    def test_examples_not_dict(self) -> None:
        """TV-014: Examples must be a dict."""
        v = _validator()
        issues, _ = v._validate_examples("not a dict")  # type: ignore[arg-type]
        assert any(i.code == "TV-014" for i in issues)

    def test_examples_valid(self) -> None:
        t = _make_template(examples={"basic": {"key": "value"}})
        result = _validator().validate(t)
        assert not any(i.code == "TV-014" for i in result.issues)


# ============================================================================
# SECTION 9: Side-effect-free validation
# ============================================================================


class TestSideEffectFree:
    """Verify validation is side-effect-free."""

    def test_validate_does_not_modify_template(self) -> None:
        t = _make_template()
        original_content = t.content.copy()
        _validator().validate(t)
        assert t.content == original_content

    def test_validate_returns_new_result(self) -> None:
        t = _make_template()
        r1 = _validator().validate(t)
        r2 = _validator().validate(t)
        assert r1 is not r2
        assert r1.valid == r2.valid
        assert r1.issues == r2.issues


# ============================================================================
# SECTION 10: Edge cases
# ============================================================================


class TestEdgeCases:
    """Edge case tests."""

    def test_severity_values(self) -> None:
        """All severity values in issues are valid."""
        t = _make_template(content={"key": None})
        result = _validator().validate(t)
        for issue in result.issues:
            assert issue.severity in ("error", "warning", "info")

    def test_issue_code_prefix(self) -> None:
        """All issue codes start with TV-."""
        t = _make_template(content={"key": None})
        result = _validator().validate(t)
        for issue in result.issues:
            assert issue.code.startswith("TV-")

    def test_multiple_issues(self) -> None:
        """Multiple issues can be found in one validation."""
        t = _make_template(
            content={"key": None},
            variables={"v": {"default": ""}},
        )
        result = _validator().validate(t)
        assert len(result.issues) >= 2
