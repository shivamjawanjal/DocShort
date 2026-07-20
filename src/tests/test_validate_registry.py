"""Tests for the RuleRegistry."""

from __future__ import annotations

import pytest

from docshort.validate.models import ValidationRule, ValidationSeverity, ValidationCategory
from docshort.validate.rules import RuleRegistry


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def empty_registry() -> RuleRegistry:
    """A fresh empty registry."""
    return RuleRegistry()


@pytest.fixture
def sample_rule() -> ValidationRule:
    """A single sample rule."""
    return ValidationRule(
        code="P-001",
        title="Missing required field",
        severity=ValidationSeverity.CRITICAL,
        category=ValidationCategory.PROJECT,
        default_message="Required field '{field}' is missing.",
        stage_name="project",
    )


@pytest.fixture
def populated_registry(
    empty_registry: RuleRegistry,
    sample_rule: ValidationRule,
) -> RuleRegistry:
    """A registry with a few rules pre-registered."""
    empty_registry.register(sample_rule)
    empty_registry.register_many([
        ValidationRule(
            code="P-002",
            title="Unknown version",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            default_message="Unknown version '{version}'.",
            stage_name="project",
        ),
        ValidationRule(
            code="S-001",
            title="Missing keys",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.STRUCTURE,
            default_message="Missing key.",
            stage_name="structure",
        ),
        ValidationRule(
            code="S-004",
            title="Duplicate IDs",
            severity=ValidationSeverity.WARNING,
            category=ValidationCategory.STRUCTURE,
            default_message="Duplicate ID.",
            stage_name="structure",
        ),
    ])
    return empty_registry


# ---------------------------------------------------------------------------
# Rule construction
# ---------------------------------------------------------------------------


class TestValidationRuleConstruction:
    """ValidationRule construction validation."""

    def test_construct_valid(self) -> None:
        """Construct with all required fields."""
        rule = ValidationRule(
            code="T-001",
            title="Segment type mismatch",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.TIMELINE,
            default_message="Segment type mismatch.",
        )
        assert rule.code == "T-001"
        assert rule.title == "Segment type mismatch"
        assert rule.severity == ValidationSeverity.ERROR
        assert rule.category == ValidationCategory.TIMELINE

    def test_empty_code_raises(self) -> None:
        """Empty code must raise ValueError."""
        with pytest.raises(ValueError, match="code must be non-empty"):
            ValidationRule(
                code="",
                title="Test",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                default_message="msg",
            )

    def test_empty_title_raises(self) -> None:
        """Empty title must raise ValueError."""
        with pytest.raises(ValueError, match="title must be non-empty"):
            ValidationRule(
                code="T-001",
                title="",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                default_message="msg",
            )

    def test_empty_message_raises(self) -> None:
        """Empty default_message must raise ValueError."""
        with pytest.raises(ValueError, match="default_message must be non-empty"):
            ValidationRule(
                code="T-001",
                title="Test",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                default_message="",
            )

    def test_default_description_stage(self) -> None:
        """Description and stage_name default to empty."""
        rule = ValidationRule(
            code="T-001",
            title="Test",
            severity=ValidationSeverity.WARNING,
            category=ValidationCategory.PROJECT,
            default_message="msg",
        )
        assert rule.description == ""
        assert rule.stage_name == ""


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


class TestRuleRegistryRegister:
    """Rule registration."""

    def test_register_single(self, empty_registry: RuleRegistry, sample_rule: ValidationRule) -> None:
        """Register a single rule."""
        empty_registry.register(sample_rule)
        assert empty_registry.count() == 1

    def test_register_many(self, empty_registry: RuleRegistry) -> None:
        """Register multiple rules at once."""
        rules = [
            ValidationRule(
                code="A-001",
                title="Rule A",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.ASSET,
                default_message="msg a",
            ),
            ValidationRule(
                code="B-001",
                title="Rule B",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.SCENE,
                default_message="msg b",
            ),
        ]
        empty_registry.register_many(rules)
        assert empty_registry.count() == 2

    def test_duplicate_raises(self, empty_registry: RuleRegistry, sample_rule: ValidationRule) -> None:
        """Duplicate registration must raise ValueError."""
        empty_registry.register(sample_rule)
        with pytest.raises(ValueError, match="already registered"):
            empty_registry.register(sample_rule)

    def test_duplicate_in_register_many_raises(self, empty_registry: RuleRegistry) -> None:
        """Duplicate in register_many must raise ValueError."""
        empty_registry.register(
            ValidationRule(code="X-001", title="X", severity=ValidationSeverity.INFO,
                          category=ValidationCategory.METADATA, default_message="x")
        )
        with pytest.raises(ValueError, match="already registered"):
            empty_registry.register_many([
                ValidationRule(code="Y-001", title="Y", severity=ValidationSeverity.INFO,
                              category=ValidationCategory.METADATA, default_message="y"),
                ValidationRule(code="X-001", title="X again", severity=ValidationSeverity.INFO,
                              category=ValidationCategory.METADATA, default_message="x"),
            ])

    def test_count_increment(self, empty_registry: RuleRegistry) -> None:
        """Count must increment after registration."""
        assert empty_registry.count() == 0
        empty_registry.register(
            ValidationRule(code="R-001", title="R1", severity=ValidationSeverity.INFO,
                          category=ValidationCategory.METADATA, default_message="r1")
        )
        assert empty_registry.count() == 1
        empty_registry.register(
            ValidationRule(code="R-002", title="R2", severity=ValidationSeverity.INFO,
                          category=ValidationCategory.METADATA, default_message="r2")
        )
        assert empty_registry.count() == 2


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------


class TestRuleRegistryLookup:
    """Rule lookup."""

    def test_get_existing(self, populated_registry: RuleRegistry) -> None:
        """Get an existing rule by code."""
        rule = populated_registry.get("P-002")
        assert rule.code == "P-002"
        assert rule.title == "Unknown version"

    def test_get_nonexistent_raises(self, populated_registry: RuleRegistry) -> None:
        """Get a non-existent code must raise KeyError."""
        with pytest.raises(KeyError, match="not registered"):
            populated_registry.get("Z-999")

    def test_get_by_stage(self, populated_registry: RuleRegistry) -> None:
        """Get rules scoped to a specific stage."""
        project_rules = populated_registry.get_by_stage("project")
        assert len(project_rules) == 2
        assert all(r.stage_name == "project" for r in project_rules)

        structure_rules = populated_registry.get_by_stage("structure")
        assert len(structure_rules) == 2
        assert all(r.stage_name == "structure" for r in structure_rules)

    def test_get_by_stage_empty(self, empty_registry: RuleRegistry) -> None:
        """Getting rules for a stage with no rules returns empty list."""
        assert empty_registry.get_by_stage("project") == []

    def test_all_rules(self, populated_registry: RuleRegistry) -> None:
        """All registered rules returned in registration order."""
        rules = populated_registry.all_rules()
        assert len(rules) == 4
        assert rules[0].code == "P-001"
        assert rules[1].code == "P-002"
        assert rules[2].code == "S-001"
        assert rules[3].code == "S-004"


# ---------------------------------------------------------------------------
# Representation
# ---------------------------------------------------------------------------


class TestRuleRegistryRepr:
    """RuleRegistry string representation."""

    def test_empty_repr(self, empty_registry: RuleRegistry) -> None:
        """Empty registry representation."""
        assert "0 rules" in repr(empty_registry)

    def test_populated_repr(self, populated_registry: RuleRegistry) -> None:
        """Populated registry representation."""
        assert "4 rules" in repr(populated_registry)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


class TestRuleRegistryEdgeCases:
    """Edge cases for RuleRegistry."""

    def test_empty_string_code_raises(self, empty_registry: RuleRegistry) -> None:
        """Registering a rule with empty code must raise in __post_init__."""
        with pytest.raises(ValueError, match="code must be non-empty"):
            empty_registry.register(
                ValidationRule(
                    code="",
                    title="Empty",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.PROJECT,
                    default_message="msg",
                )
            )

    def test_reegister_after_lookup(self, populated_registry: RuleRegistry) -> None:
        """Getting a rule does not remove it."""
        populated_registry.get("P-001")
        rule = populated_registry.get("P-001")
        assert rule.code == "P-001"
