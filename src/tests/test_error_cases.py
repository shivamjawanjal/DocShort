"""Milestone 12C — Part B: Error Propagation Tests.

Verifies that every public component properly propagates errors
with the correct exception class, stage, and path.

Architecture:
    This test module does NOT modify production code.  It exercises
    error paths through the public API surface only.

Specification references:
    - TASK-013 FR-003 (atomic failure)
    - TASK-013 FR-023 (validation failures raise)
    - TASK-013B Section 16 (Acceptance Criteria)
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from docshort.timeline_generator.exceptions import (
    TimelineGeneratorAssetError,
    TimelineGeneratorConfigurationError,
    TimelineGeneratorError,
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
    TimelineGeneratorValidationError,
)
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.output_models import GenerationReport
from docshort.timeline_generator.planning_models import (
    AssetReference,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
)
from docshort.timeline_generator.timeline_builder import TimelineBuilder
from docshort.timeline_generator.validation_adapter import ValidationAdapter
from docshort.timeline_generator.validator import validate_plan

# ======================================================================
# Factory Helpers
# ======================================================================


def _make_project(frame_rate: int = 24) -> ProjectPlan:
    return ProjectPlan(frame_rate=frame_rate)


def _make_asset(
    asset_id: str = "asset-1",
    asset_type: str = "video",
) -> AssetReference:
    return AssetReference(asset_id=asset_id, asset_type=asset_type)


def _make_shot(
    shot_id: str = "shot-1",
    duration: float = 2.0,
    asset_type: str = "video",
) -> ShotPlan:
    return ShotPlan(
        id=shot_id,
        asset=_make_asset(f"asset-{shot_id}", asset_type),
        duration_seconds=duration,
    )


def _make_scene(
    scene_id: str = "scene-1",
    name: str = "Scene",
    shots: list[ShotPlan] | None = None,
) -> ScenePlan:
    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shots or [_make_shot(f"shot-{scene_id}")],
    )


def _make_story(
    scenes: list[ScenePlan] | None = None,
) -> StoryPlan:
    return StoryPlan(scenes=scenes or [_make_scene()])


def _make_mock_am(asset_ids: set[str] | None = None) -> MagicMock:
    """Create a mock AssetManager with READY assets."""
    manager = MagicMock()
    registry = MagicMock()
    manager.registry = registry
    ids = asset_ids or set()

    def _get(aid: str) -> MagicMock | None:
        if aid in ids:
            a = MagicMock()
            a.status = "READY"
            return a
        return None

    registry.get = _get
    return manager


def _make_mock_config() -> MagicMock:
    return MagicMock()


# ======================================================================
# Exception Hierarchy Tests
# ======================================================================


class TestExceptionHierarchy:
    """Verify exception class hierarchy is correct."""

    def test_planning_error_is_tg_error(self) -> None:
        """PlanningError is a subclass of TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorPlanningError, TimelineGeneratorError
        )

    def test_validation_error_is_tg_error(self) -> None:
        """ValidationError is a subclass of TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorValidationError, TimelineGeneratorError
        )

    def test_asset_error_is_tg_error(self) -> None:
        """AssetError is a subclass of TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorAssetError, TimelineGeneratorError
        )

    def test_config_error_is_tg_error(self) -> None:
        """ConfigurationError is a subclass of TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorConfigurationError, TimelineGeneratorError
        )

    def test_internal_error_is_tg_error(self) -> None:
        """InternalError is a subclass of TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorInternalError, TimelineGeneratorError
        )

    def test_all_tg_errors_have_stage(self) -> None:
        """All TG errors accept a stage parameter."""
        for cls in [
            TimelineGeneratorPlanningError,
            TimelineGeneratorValidationError,
            TimelineGeneratorAssetError,
            TimelineGeneratorConfigurationError,
            TimelineGeneratorInternalError,
        ]:
            exc = cls("test", stage="test_stage")
            assert exc.stage == "test_stage"

    def test_planning_error_has_path(self) -> None:
        """PlanningError has a path attribute."""
        exc = TimelineGeneratorPlanningError(
            "msg", stage="s", path="p"
        )
        assert exc.path == "p"

    def test_validation_error_has_validation_errors(self) -> None:
        """ValidationError has a validation_errors attribute."""
        exc = TimelineGeneratorValidationError(
            "msg", stage="s", validation_errors=["e1", "e2"]
        )
        assert exc.validation_errors == ["e1", "e2"]

    def test_asset_error_has_asset_id(self) -> None:
        """AssetError has an asset_id attribute."""
        exc = TimelineGeneratorAssetError(
            "msg", stage="s", asset_id="a-1"
        )
        assert exc.asset_id == "a-1"

    def test_config_error_has_config_key(self) -> None:
        """ConfigurationError has a config_key attribute."""
        exc = TimelineGeneratorConfigurationError(
            "msg", stage="s", config_key="k"
        )
        assert exc.config_key == "k"


# ======================================================================
# TimelineGenerator.__init__ Error Propagation
# ======================================================================


class TestGeneratorInitErrors:
    """Verify __init__ raises correct exceptions."""

    def test_none_asset_manager_raises_config_error(self) -> None:
        """None asset_manager raises ConfigurationError."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        with pytest.raises(
            TimelineGeneratorConfigurationError
        ) as exc_info:
            TimelineGenerator(
                asset_manager=None,  # type: ignore[arg-type]
                config=_make_mock_config(),
            )
        assert exc_info.value.stage == "timeline_generator"

    def test_none_config_raises_config_error(self) -> None:
        """None config raises ConfigurationError."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        with pytest.raises(
            TimelineGeneratorConfigurationError
        ) as exc_info:
            TimelineGenerator(
                asset_manager=_make_mock_am(),
                config=None,  # type: ignore[arg-type]
            )
        assert exc_info.value.stage == "timeline_generator"

    def test_both_none_raises_config_error(self) -> None:
        """Both None raises ConfigurationError."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        with pytest.raises(TimelineGeneratorConfigurationError):
            TimelineGenerator(
                asset_manager=None,  # type: ignore[arg-type]
                config=None,  # type: ignore[arg-type]
            )


# ======================================================================
# generate() Error Propagation
# ======================================================================


class TestGenerateErrorPropagation:
    """Verify generate() propagates errors correctly."""

    def _make_gen(self) -> Any:
        """Create a TimelineGenerator with mock dependencies."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        return TimelineGenerator(
            asset_manager=_make_mock_am(),
            config=_make_mock_config(),
        )

    def test_none_project_plan_raises_planning_error(self) -> None:
        """None project_plan raises PlanningError."""
        gen = self._make_gen()
        story = _make_story()
        with pytest.raises(
            TimelineGeneratorPlanningError
        ) as exc_info:
            gen.generate(None, story)
        assert exc_info.value.stage == "timeline_generator"

    def test_none_story_plan_raises_planning_error(self) -> None:
        """None story_plan raises PlanningError."""
        gen = self._make_gen()
        proj = _make_project()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.generate(proj, None)

    def test_empty_scenes_raises_planning_error(self) -> None:
        """Empty scenes raises PlanningError."""
        gen = self._make_gen()
        proj = _make_project()
        story = StoryPlan(scenes=[])
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.generate(proj, story)

    def test_wrong_type_project_plan_raises(self) -> None:
        """Wrong type for project_plan raises PlanningError."""
        gen = self._make_gen()
        story = _make_story()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.generate("not_a_plan", story)

    def test_missing_asset_raises_asset_error(self) -> None:
        """Missing asset reference raises AssetError."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=_make_mock_am(set()),  # empty registry
            config=_make_mock_config(),
        )
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "S", [_make_shot("sh1", 2.0)]),
        ])
        with pytest.raises(TimelineGeneratorAssetError) as exc_info:
            gen.generate(proj, story)
        assert exc_info.value.asset_id is not None

    def test_asset_not_ready_raises_asset_error(self) -> None:
        """Asset not in READY state raises AssetError."""
        manager = MagicMock()
        registry = MagicMock()
        manager.registry = registry

        entry = MagicMock()
        entry.status = "PROCESSING"
        registry.get = MagicMock(return_value=entry)

        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=manager, config=_make_mock_config()
        )
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "S", [_make_shot("sh1", 2.0)]),
        ])
        with pytest.raises(TimelineGeneratorAssetError):
            gen.generate(proj, story)


# ======================================================================
# validate_plan() — Never Raises (via TimelineGenerator)
# ======================================================================


class TestValidatePlanNeverRaises:
    """validate_plan() from TimelineGenerator must never raise."""

    def test_none_project_plan_returns_invalid(self) -> None:
        """None project_plan returns invalid result."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=_make_mock_am(),
            config=_make_mock_config(),
        )
        result = gen.validate_plan(
            None, _make_story()  # type: ignore[arg-type]
        )
        assert not result.valid

    def test_none_story_plan_returns_invalid(self) -> None:
        """None story_plan returns invalid result."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=_make_mock_am(),
            config=_make_mock_config(),
        )
        result = gen.validate_plan(
            _make_project(), None  # type: ignore[arg-type]
        )
        assert not result.valid

    def test_both_none_returns_invalid(self) -> None:
        """Both None returns invalid result."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=_make_mock_am(),
            config=_make_mock_config(),
        )
        result = gen.validate_plan(
            None, None  # type: ignore[arg-type]
        )
        assert not result.valid

    def test_valid_planning_data_returns_valid(self) -> None:
        """Valid planning data returns valid result."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=_make_mock_am(),
            config=_make_mock_config(),
        )
        result = gen.validate_plan(_make_project(), _make_story())
        assert result.valid

    def test_empty_scenes_returns_invalid(self) -> None:
        """Empty scenes returns invalid result."""
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(
            asset_manager=_make_mock_am(),
            config=_make_mock_config(),
        )
        story = StoryPlan(scenes=[])
        result = gen.validate_plan(_make_project(), story)
        assert not result.valid


# ======================================================================
# TimelineBuilder Error Propagation
# ======================================================================


class TestTimelineBuilderErrorPropagation:
    """Verify TimelineBuilder propagates errors correctly."""

    def test_none_project_plan_raises(self) -> None:
        """None project_plan raises PlanningError."""
        story = _make_story()
        with pytest.raises(TimelineGeneratorPlanningError):
            TimelineBuilder.build(
                None, story  # type: ignore[arg-type]
            )

    def test_none_story_plan_raises(self) -> None:
        """None story_plan raises PlanningError."""
        proj = _make_project()
        with pytest.raises(TimelineGeneratorPlanningError):
            TimelineBuilder.build(
                proj, None  # type: ignore[arg-type]
            )


# ======================================================================
# ValidationAdapter Error Propagation
# ======================================================================


class TestValidationErrorPropagation:
    """Verify ValidationAdapter translates TE errors."""

    def test_none_timeline_returns_invalid_report(self) -> None:
        """None timeline returns an invalid ValidationReport."""
        adapter = ValidationAdapter()
        report = adapter.validate(None)  # type: ignore[arg-type]
        assert not report.valid

    def test_invalid_object_returns_invalid_report(self) -> None:
        """Invalid object returns an invalid ValidationReport."""
        adapter = ValidationAdapter()
        report = adapter.validate("not_a_timeline")  # type: ignore[arg-type]
        assert not report.valid

    def test_valid_timeline_succeeds(self) -> None:
        """Valid timeline returns ValidationReport."""
        proj = _make_project()
        story = _make_story()
        timeline, _ = TimelineBuilder.build(proj, story)
        adapter = ValidationAdapter()
        report = adapter.validate(timeline)
        assert report.valid


# ======================================================================
# Exception Chaining
# ======================================================================


class TestExceptionChaining:
    """Verify exception chaining is preserved."""

    def test_asset_error_has_asset_id(self) -> None:
        """AssetError carries asset_id for debugging."""
        exc = TimelineGeneratorAssetError(
            "test error",
            stage="test",
            asset_id="a-1",
        )
        assert exc.asset_id == "a-1"

    def test_validation_error_has_validation_errors_list(self) -> None:
        """ValidationError carries validation errors."""
        errors = [
            "TV-001: Missing ID",
            "TV-009: Overlap detected",
        ]
        exc = TimelineGeneratorValidationError(
            "Validation failed",
            stage="test",
            validation_errors=errors,
        )
        assert len(exc.validation_errors) == 2
        assert exc.validation_errors[0] == "TV-001: Missing ID"

    def test_planning_error_preserves_path(self) -> None:
        """PlanningError preserves the path to the error."""
        exc = TimelineGeneratorPlanningError(
            "Missing field",
            stage="planning",
            path="story_plan.scenes[0].shot_plans[1].duration_seconds",
        )
        assert (
            exc.path
            == "story_plan.scenes[0].shot_plans[1].duration_seconds"
        )

    def test_configuration_error_preserves_config_key(self) -> None:
        """ConfigurationError preserves the config key."""
        exc = TimelineGeneratorConfigurationError(
            "Missing config",
            stage="config",
            config_key="render.default_fps",
        )
        assert exc.config_key == "render.default_fps"

    def test_internal_error_indicates_bug(self) -> None:
        """InternalError indicates an unexpected failure."""
        exc = TimelineGeneratorInternalError(
            "Unexpected failure",
            stage="internal",
        )
        assert "Unexpected failure" in str(exc)


# ======================================================================
# PlanningValidator — Rule-Level Error Propagation
# ======================================================================


class TestPlanningValidatorRules:
    """Verify individual validator rules are checked."""

    def test_validate_plan_empty_scenes(self) -> None:
        """PG-001: empty scenes returns error."""
        result = validate_plan(
            _make_project(), StoryPlan(scenes=[])
        )
        assert not result.valid
        assert any(
            e.rule == "PG-001" for e in result.errors
        )

    def test_validate_plan_duplicate_scene_ids(self) -> None:
        """PG-002: duplicate scene IDs returns error."""
        story = StoryPlan(scenes=[
            _make_scene("same-id", "A"),
            _make_scene("same-id", "B"),
        ])
        result = validate_plan(_make_project(), story)
        assert not result.valid
        assert any(
            e.rule == "PG-002" for e in result.errors
        )

    def test_validate_plan_duplicate_shot_ids(self) -> None:
        """PG-003: duplicate shot IDs returns error."""
        shot = ShotPlan(id="dup", duration_seconds=1.0, asset=None)
        scene = ScenePlan(
            id="s1", shot_plans=[shot, shot]
        )
        story = StoryPlan(scenes=[scene])
        result = validate_plan(_make_project(), story)
        assert not result.valid
        assert any(
            e.rule == "PG-003" for e in result.errors
        )

    def test_validate_plan_valid_data(self) -> None:
        """Valid data returns valid result."""
        result = validate_plan(_make_project(), _make_story())
        assert result.valid
        assert len(result.errors) == 0

    def test_validate_plan_validates_all_rules(self) -> None:
        """validate_plan records checked rules."""
        result = validate_plan(_make_project(), _make_story())
        assert len(result.checked_rules) > 0


# ======================================================================
# GenerationReporter Error Propagation
# ======================================================================


class TestGenerationReporterErrors:
    """Verify GenerationReporter error handling."""

    def test_none_project_plan_raises(self) -> None:
        """None project_plan raises PlanningError."""
        proj = _make_project()
        story = _make_story()
        timeline, _ = TimelineBuilder.build(proj, story)
        with pytest.raises(TimelineGeneratorPlanningError):
            GenerationReporter.create_report(
                project_plan=None,  # type: ignore[arg-type]
                timeline=timeline,
                validation_result=None,
            )

    def test_none_timeline_raises(self) -> None:
        """None timeline raises PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            GenerationReporter.create_report(
                project_plan=_make_project(),
                timeline=None,  # type: ignore[arg-type]
                validation_result=None,
            )

    def test_valid_inputs_succeed(self) -> None:
        """Valid inputs produce a report."""
        proj = _make_project()
        story = _make_story()
        timeline, _ = TimelineBuilder.build(proj, story)
        report = GenerationReporter.create_report(
            project_plan=proj,
            timeline=timeline,
            validation_result=None,
        )
        assert isinstance(report, GenerationReport)
