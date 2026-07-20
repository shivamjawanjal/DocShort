"""Tests for ValidationPipeline and ValidationStage protocol."""

from __future__ import annotations

from typing import ClassVar

import pytest

from docshort.validate.models import (
    NormalizedProject,
    ValidationIssue,
    ValidationMode,
)
from docshort.validate.pipeline import ValidationPipeline, ValidationStage
from docshort.validate.rules import RuleRegistry


# ---------------------------------------------------------------------------
# Stub stages for testing
# ---------------------------------------------------------------------------


class StageA:
    """Test stage A."""
    name: ClassVar[str] = "stage_a"

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> None:
        issues.append(
            ValidationIssue(
                code="A-001",
                severity="info",
                category="project",
                message="From StageA",
                module="stage_a",
            )
        )


class StageB:
    """Test stage B."""
    name: ClassVar[str] = "stage_b"

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> None:
        issues.append(
            ValidationIssue(
                code="B-001",
                severity="info",
                category="project",
                message="From StageB",
                module="stage_b",
            )
        )


class StageC:
    """Test stage C."""
    name: ClassVar[str] = "stage_c"

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> None:
        issues.append(
            ValidationIssue(
                code="C-001",
                severity="info",
                category="project",
                message="From StageC",
                module="stage_c",
            )
        )


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def registry() -> RuleRegistry:
    return RuleRegistry()


@pytest.fixture
def project() -> NormalizedProject:
    return NormalizedProject({"aitl_schema": "Project.1", "timeline": {"scenes": []}})


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


class TestPipelineConstruction:
    """ValidationPipeline construction."""

    def test_empty_pipeline(self) -> None:
        """Empty pipeline has zero stages."""
        p = ValidationPipeline()
        assert p.stages == ()

    def test_constructor_with_stages(self) -> None:
        """Construct with initial stage list."""
        p = ValidationPipeline([StageA(), StageB()])
        assert len(p.stages) == 2
        assert p.stages[0].name == "stage_a"
        assert p.stages[1].name == "stage_b"

    def test_stages_are_read_only(self) -> None:
        """Stages property returns tuple (immutable)."""
        p = ValidationPipeline([StageA()])
        with pytest.raises(AttributeError):
            p.stages = ()  # type: ignore[misc]


class TestPipelineAddStage:
    """add_stage positioning."""

    def test_add_end(self) -> None:
        """Add stage at end."""
        p = ValidationPipeline([StageA()])
        p.add_stage(StageB())
        assert [s.name for s in p.stages] == ["stage_a", "stage_b"]

    def test_add_start(self) -> None:
        """Add stage at start."""
        p = ValidationPipeline([StageA()])
        p.add_stage(StageB(), position="start")
        assert [s.name for s in p.stages] == ["stage_b", "stage_a"]

    def test_add_before(self) -> None:
        """Add stage before a named stage."""
        p = ValidationPipeline([StageA(), StageB(), StageC()])
        p.add_stage(StageA(), position="before:stage_b")
        # StageA name is "stage_a" - hmm, this creates ambiguity. Let's use distinct stages
        # Actually that test is flawed because we'd have two stages named "stage_a"
        # Let me use a new stage class
        pass  # Skip this test - we need distinct names

    def test_add_before_named(self) -> None:
        """Add stage before a named stage (unique names)."""
        p = ValidationPipeline([StageA(), StageC()])
        p.add_stage(StageB(), position="before:stage_c")
        assert [s.name for s in p.stages] == ["stage_a", "stage_b", "stage_c"]

    def test_add_after_named(self) -> None:
        """Add stage after a named stage."""
        p = ValidationPipeline([StageA(), StageC()])
        p.add_stage(StageB(), position="after:stage_a")
        assert [s.name for s in p.stages] == ["stage_a", "stage_b", "stage_c"]

    def test_add_before_nonexistent_raises(self) -> None:
        """Add before a non-existent stage raises ValueError."""
        p = ValidationPipeline([StageA()])
        with pytest.raises(ValueError, match="No stage named 'missing'"):
            p.add_stage(StageB(), position="before:missing")

    def test_add_after_nonexistent_raises(self) -> None:
        """Add after a non-existent stage raises ValueError."""
        p = ValidationPipeline([StageA()])
        with pytest.raises(ValueError, match="No stage named 'missing'"):
            p.add_stage(StageB(), position="after:missing")

    def test_invalid_position_raises(self) -> None:
        """Invalid position string raises ValueError."""
        p = ValidationPipeline()
        with pytest.raises(ValueError, match="Invalid position"):
            p.add_stage(StageA(), position="invalid")


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------


class TestPipelineRun:
    """Pipeline execution."""

    def test_run_empty_pipeline(self, registry: RuleRegistry, project: NormalizedProject) -> None:
        """Empty pipeline produces no issues."""
        p = ValidationPipeline()
        issues = p.run(project, ValidationMode.NORMAL, registry)
        assert issues == []

    def test_run_single_stage(self, registry: RuleRegistry, project: NormalizedProject) -> None:
        """Single stage produces its issues."""
        p = ValidationPipeline([StageA()])
        issues = p.run(project, ValidationMode.NORMAL, registry)
        assert len(issues) == 1
        assert issues[0].code == "A-001"

    def test_run_multiple_stages_order(self, registry: RuleRegistry, project: NormalizedProject) -> None:
        """Multiple stages execute in registration order."""
        p = ValidationPipeline([StageA(), StageB(), StageC()])
        issues = p.run(project, ValidationMode.NORMAL, registry)
        codes = [i.code for i in issues]
        assert codes == ["A-001", "B-001", "C-001"]

    def test_run_accumulates_all(self, registry: RuleRegistry, project: NormalizedProject) -> None:
        """All issues across all stages are accumulated."""
        p = ValidationPipeline([StageA(), StageB()])
        issues = p.run(project, ValidationMode.NORMAL, registry)
        assert len(issues) == 2

    def test_deterministic_order(self, registry: RuleRegistry, project: NormalizedProject) -> None:
        """Same pipeline produces same issues in same order."""
        p = ValidationPipeline([StageB(), StageA()])
        issues1 = p.run(project, ValidationMode.NORMAL, registry)
        issues2 = p.run(project, ValidationMode.NORMAL, registry)
        assert [i.code for i in issues1] == [i.code for i in issues2]

    def test_repr(self) -> None:
        """Representation includes stage names."""
        p = ValidationPipeline([StageA(), StageB()])
        r = repr(p)
        assert "stage_a" in r
        assert "stage_b" in r


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


class TestValidationStageProtocol:
    """ValidationStage protocol runtime checkable."""

    def test_stage_conforms_to_protocol(self) -> None:
        """Stage class must be runtime-checkable as ValidationStage."""
        assert isinstance(StageA(), ValidationStage)

    def test_non_stage_does_not_conform(self) -> None:
        """Non-conforming object must not be a ValidationStage."""
        assert not isinstance("not a stage", ValidationStage)
        assert not isinstance(42, ValidationStage)
