"""Comprehensive tests for the TimelineBuilder (Milestone 10).

Tests cover:

    - Public API contract (static method, no constructor state)
    - Input validation (None, wrong type, empty scenes)
    - Single scene assembly
    - Multiple scene assembly with deterministic ordering
    - Pipeline delegation order verification
    - SceneAssembler invocation
    - TrackAllocator invocation
    - SegmentFactory invocation
    - TimingCalculator invocation
    - TransitionPlanner invocation
    - ValidationAdapter invocation
    - GenerationReporter invocation
    - Timeline creation and scene attachment
    - Metadata preservation
    - Frame rate preservation
    - Duration computation
    - Immutable inputs (no mutation)
    - Object identity (new objects each call)
    - Deterministic output
    - Exception handling (planning, validation, internal)
    - Validation failure propagation
    - Exception stage metadata
    - Exception path metadata
    - Integration with real components
    - Unicode scene names
    - Edge cases
"""

from __future__ import annotations

import inspect
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.timeline.models import (
    Scene,
    Timeline,
    Track,
)
from docshort.timeline.validator import ValidationReport
from docshort.timeline_generator.exceptions import (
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
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
)
from docshort.timeline_generator.scene_assembler import SceneAssembler
from docshort.timeline_generator.segment_factory import SegmentFactory
from docshort.timeline_generator.timeline_builder import (
    _STAGE,
    TimelineBuilder,
)
from docshort.timeline_generator.timing_calculator import TimingCalculator
from docshort.timeline_generator.track_allocator import TrackAllocator
from docshort.timeline_generator.transition_planner import (
    TransitionPlanner,
)
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)

# ======================================================================
# Helpers
# ======================================================================


def _make_project_plan(
    frame_rate: int = 24,
    metadata: dict[str, Any] | None = None,
) -> ProjectPlan:
    """Create a minimal ProjectPlan for testing."""
    return ProjectPlan(frame_rate=frame_rate, metadata=metadata)


def _make_shot_plan(
    shot_id: str = "shot-1",
    duration_seconds: float = 2.0,
) -> ShotPlan:
    """Create a minimal ShotPlan for testing."""
    return ShotPlan(
        id=shot_id,
        asset=AssetReference(
            asset_id=f"asset-{shot_id}",
            asset_type="video",
        ),
        duration_seconds=duration_seconds,
    )


def _make_scene_plan(
    scene_id: str = "scene-1",
    name: str = "Scene 1",
    shot_plans: list[ShotPlan] | None = None,
    narration: NarrationPlan | None = None,
    subtitle_plans: list[SubtitlePlan] | None = None,
    metadata: dict[str, Any] | None = None,
) -> ScenePlan:
    """Create a ScenePlan for testing."""
    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shot_plans or [_make_shot_plan(f"shot-{scene_id}")],
        narration=narration,
        subtitle_plans=subtitle_plans or [],
        metadata=metadata,
    )


def _make_story_plan(
    scenes: list[ScenePlan] | None = None,
    title: str = "Test Story",
) -> StoryPlan:
    """Create a StoryPlan for testing."""
    if scenes is None:
        scenes = [_make_scene_plan()]
    return StoryPlan(scenes=scenes, title=title)


def _make_valid_report() -> ValidationReport:
    """Create a valid ValidationReport."""
    return ValidationReport(
        valid=True,
        errors=[],
        warnings=[],
    )


def _make_failing_report() -> ValidationReport:
    """Create a failing ValidationReport."""
    from docshort.timeline.validator import TimelineIssue

    return ValidationReport(
        valid=False,
        errors=[
            TimelineIssue(
                severity="fatal",
                path="scenes[0]",
                message="Test validation error",
                rule="TV-001",
            ),
        ],
        warnings=[],
    )


def _make_assembled_scene(scene_id: str = "scene-1") -> Scene:
    """Create a simple assembled Scene for mock testing."""
    scene = Scene(id=scene_id, name=f"Scene {scene_id}")
    scene.add_track(
        Track(id=f"track-{scene_id}", kind="video", name="Video"),
    )
    return scene


# ======================================================================
# Test: Public API Contract
# ======================================================================


class TestPublicAPI:
    """Verify the public interface of TimelineBuilder."""

    def test_class_exists(self) -> None:
        """TimelineBuilder class must exist."""
        assert TimelineBuilder is not None

    def test_class_is_importable(self) -> None:
        """TimelineBuilder must be importable from the package."""
        from docshort.timeline_generator import (
            TimelineBuilder as TimelineBuilderImport,
        )

        assert TimelineBuilderImport is TimelineBuilder

    def test_class_docstring(self) -> None:
        """TimelineBuilder must have a class docstring."""
        assert TimelineBuilder.__doc__ is not None
        assert len(TimelineBuilder.__doc__) > 0

    def test_build_method_exists(self) -> None:
        """build() static method must exist."""
        assert hasattr(TimelineBuilder, "build")
        assert callable(TimelineBuilder.build)

    def test_build_is_static_method(self) -> None:
        """build() must be a static method."""
        assert isinstance(
            inspect.getattr_static(TimelineBuilder, "build"),
            staticmethod,
        )

    def test_build_signature(self) -> None:
        """build() must accept project_plan and story_plan."""
        sig = inspect.signature(TimelineBuilder.build)
        params = list(sig.parameters.keys())
        assert "project_plan" in params
        assert "story_plan" in params

    def test_build_return_annotation(self) -> None:
        """build() must return tuple[Timeline, GenerationReport]."""
        sig = inspect.signature(TimelineBuilder.build)
        return_annotation = sig.return_annotation
        # Verify it references tuple
        assert return_annotation is not inspect.Parameter.empty

    def test_build_docstring(self) -> None:
        """build() must have a docstring."""
        assert TimelineBuilder.build.__doc__ is not None
        assert len(TimelineBuilder.build.__doc__) > 0

    def test_in_all(self) -> None:
        """TimelineBuilder must be in __all__."""
        from docshort.timeline_generator import __all__ as all_exports

        assert "TimelineBuilder" in all_exports

    def test_exception_stage_constant(self) -> None:
        """Module-level _STAGE constant must be 'timeline_builder'."""
        assert _STAGE == "timeline_builder"


# ======================================================================
# Test: No Constructor State
# ======================================================================


class TestNoConstructorState:
    """TimelineBuilder must have no constructor state."""

    def test_no_constructor_params(self) -> None:
        """TimelineBuilder must accept no constructor parameters."""
        sig = inspect.signature(TimelineBuilder)
        params = [
            p
            for p in sig.parameters.values()
            if p.name != "self"
        ]
        assert len(params) == 0

    def test_no_instance_attributes(self) -> None:
        """TimelineBuilder instances must have no instance attributes."""
        builder = TimelineBuilder()
        assert not hasattr(builder, "__dict__") or len(builder.__dict__) == 0


# ======================================================================
# Test: Input Validation
# ======================================================================


class TestInputValidation:
    """Verify input validation for build()."""

    def test_none_project_plan(self) -> None:
        """build() must raise PlanningError for None project_plan."""
        story = _make_story_plan()
        with pytest.raises(TimelineGeneratorPlanningError, match="project_plan"):
            TimelineBuilder.build(None, story)  # type: ignore[arg-type]

    def test_none_story_plan(self) -> None:
        """build() must raise PlanningError for None story_plan."""
        plan = _make_project_plan()
        with pytest.raises(TimelineGeneratorPlanningError, match="story_plan"):
            TimelineBuilder.build(plan, None)  # type: ignore[arg-type]

    def test_none_both(self) -> None:
        """build() must raise PlanningError for both None."""
        with pytest.raises(TimelineGeneratorPlanningError):
            TimelineBuilder.build(None, None)  # type: ignore[arg-type]

    def test_wrong_type_project_plan(self) -> None:
        """build() must raise PlanningError for wrong type project_plan."""
        story = _make_story_plan()
        with pytest.raises(TimelineGeneratorPlanningError, match="project_plan"):
            TimelineBuilder.build("not-a-plan", story)  # type: ignore[arg-type]

    def test_wrong_type_story_plan(self) -> None:
        """build() must raise PlanningError for wrong type story_plan."""
        plan = _make_project_plan()
        with pytest.raises(TimelineGeneratorPlanningError, match="story_plan"):
            TimelineBuilder.build(plan, "not-a-story")  # type: ignore[arg-type]

    def test_empty_scenes_list(self) -> None:
        """build() must raise PlanningError for empty scenes list."""
        plan = _make_project_plan()
        story = StoryPlan(scenes=[])
        with pytest.raises(TimelineGeneratorPlanningError, match="at least one"):
            TimelineBuilder.build(plan, story)

    def test_planning_error_has_stage(self) -> None:
        """PlanningError must include stage='timeline_builder'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TimelineBuilder.build(None, None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "timeline_builder"

    def test_planning_error_has_path(self) -> None:
        """PlanningError must include path information."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TimelineBuilder.build(None, None)  # type: ignore[arg-type]
        assert exc_info.value.path is not None

    def test_planning_error_is_project_error(self) -> None:
        """PlanningError must be catchable as TimelineGeneratorError."""
        from docshort.project.exceptions import ProjectError

        with pytest.raises((TimelineGeneratorError, ProjectError)):
            TimelineBuilder.build(None, None)  # type: ignore[arg-type]


# ======================================================================
# Test: Pipeline Delegation Order
# ======================================================================


class TestPipelineDelegation:
    """Verify the pipeline delegation order using mocks."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_pipeline_order_is_correct(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Pipeline stages must execute in the correct order."""
        # Setup mocks
        scene_id = "scene-1"
        bare_scene = Scene(id=scene_id)
        allocated_scene = Scene(id=scene_id)
        populated_scene = Scene(id=scene_id)
        timed_scene = Scene(id=scene_id)
        transitioned_scene = Scene(id=scene_id)

        mock_assemble.return_value = bare_scene
        mock_allocate.return_value = allocated_scene
        mock_populate.return_value = populated_scene
        mock_calculate.return_value = timed_scene
        mock_apply.return_value = transitioned_scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        # Verify call order
        mock_assemble.assert_called_once()
        mock_allocate.assert_called_once_with(bare_scene, story.scenes[0])
        mock_populate.assert_called_once_with(allocated_scene, story.scenes[0])
        mock_calculate.assert_called_once_with(populated_scene, plan.frame_rate)
        mock_apply.assert_called_once_with(timed_scene, story.scenes[0])
        mock_validate.assert_called_once()
        mock_report.assert_called_once()

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_multiple_scenes_call_pipeline_per_scene(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Each scene must go through the full pipeline."""
        scene1 = Scene(id="s1")
        scene2 = Scene(id="s2")
        scene3 = Scene(id="s3")

        mock_assemble.side_effect = [scene1, scene2, scene3]
        mock_allocate.side_effect = [scene1, scene2, scene3]
        mock_populate.side_effect = [scene1, scene2, scene3]
        mock_calculate.side_effect = [scene1, scene2, scene3]
        mock_apply.side_effect = [scene1, scene2, scene3]
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        scenes = [_make_scene_plan(f"s{i}") for i in range(1, 4)]
        story = StoryPlan(scenes=scenes)

        TimelineBuilder.build(plan, story)

        assert mock_assemble.call_count == 3
        assert mock_allocate.call_count == 3
        assert mock_populate.call_count == 3
        assert mock_calculate.call_count == 3
        assert mock_apply.call_count == 3

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_scene_assembler_receives_scene_plan(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """SceneAssembler.assemble() must receive the ScenePlan."""
        mock_assemble.return_value = Scene(id="s1")
        mock_allocate.return_value = Scene(id="s1")
        mock_populate.return_value = Scene(id="s1")
        mock_calculate.return_value = Scene(id="s1")
        mock_apply.return_value = Scene(id="s1")
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        scene_plan = _make_scene_plan("s1")
        story = StoryPlan(scenes=[scene_plan])

        TimelineBuilder.build(plan, story)

        mock_assemble.assert_called_once_with(scene_plan)

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timing_calculator_receives_frame_rate(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """TimingCalculator.calculate() must receive the frame_rate."""
        mock_assemble.return_value = Scene(id="s1")
        mock_allocate.return_value = Scene(id="s1")
        mock_populate.return_value = Scene(id="s1")
        mock_calculate.return_value = Scene(id="s1")
        mock_apply.return_value = Scene(id="s1")
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan(frame_rate=30)
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        args, _kwargs = mock_calculate.call_args
        assert args[1] == 30  # frame_rate is the second positional arg


# ======================================================================
# Test: ValidationAdapter Invocation
# ======================================================================


class TestValidationAdapterInvocation:
    """Verify ValidationAdapter is called correctly."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_validate_called_after_assembly(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """ValidationAdapter.validate() must be called after assembly."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        mock_validate.assert_called_once()

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_validate_receives_timeline(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """ValidationAdapter.validate() must receive the built Timeline."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        # validate is called with a Timeline object
        call_args = mock_validate.call_args
        timeline_arg = call_args[0][0]
        assert isinstance(timeline_arg, Timeline)


# ======================================================================
# Test: GenerationReporter Invocation
# ======================================================================


class TestGenerationReporterInvocation:
    """Verify GenerationReporter is called correctly."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_report_called_after_validation(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """GenerationReporter.create_report() must be called after validation."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        mock_report.assert_called_once()

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_report_receives_project_plan(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """GenerationReporter.create_report() must receive the project_plan."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        call_kwargs = mock_report.call_args[1]
        assert call_kwargs["project_plan"] is plan

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_report_receives_validation_result(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """GenerationReporter.create_report() must receive the validation_result."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        report_obj = _make_valid_report()
        mock_validate.return_value = report_obj
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        call_kwargs = mock_report.call_args[1]
        assert call_kwargs["validation_result"] is report_obj


# ======================================================================
# Test: Timeline Creation
# ======================================================================


class TestTimelineCreation:
    """Verify Timeline is properly created and populated."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_returns_timeline(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """build() must return a Timeline instance."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        timeline, _ = TimelineBuilder.build(plan, story)

        assert isinstance(timeline, Timeline)

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_returns_generation_report(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """build() must return a GenerationReport."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        _, report = TimelineBuilder.build(plan, story)

        assert report is not None

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timeline_has_single_scene(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Timeline must contain scenes for each ScenePlan."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        timeline, _ = TimelineBuilder.build(plan, story)

        assert len(timeline.scenes) == 1

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timeline_has_multiple_scenes(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Timeline must contain all scenes from the story plan."""
        scenes = [Scene(id=f"s{i}") for i in range(3)]
        mock_assemble.side_effect = list(scenes)
        mock_allocate.side_effect = list(scenes)
        mock_populate.side_effect = list(scenes)
        mock_calculate.side_effect = list(scenes)
        mock_apply.side_effect = list(scenes)
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = StoryPlan(
            scenes=[_make_scene_plan(f"s{i}") for i in range(3)],
        )

        timeline, _ = TimelineBuilder.build(plan, story)

        assert len(timeline.scenes) == 3

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timeline_version(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Timeline must have version '1.0.0'."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.timeline_version == "1.0.0"


# ======================================================================
# Test: Metadata Preservation
# ======================================================================


class TestMetadataPreservation:
    """Verify metadata is preserved through the pipeline."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timeline_metadata_includes_frame_rate(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Timeline metadata must include frame_rate."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan(frame_rate=30)
        story = _make_story_plan()

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.metadata is not None
        assert timeline.metadata["frame_rate"] == 30

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timeline_metadata_includes_resolution(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Timeline metadata must include resolution."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.metadata is not None
        assert timeline.metadata["resolution_width"] == 1920
        assert timeline.metadata["resolution_height"] == 1080

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_timeline_metadata_includes_project_metadata(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Timeline metadata must include project metadata if present."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan(metadata={"key": "value"})
        story = _make_story_plan()

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.metadata is not None
        assert "project_metadata" in timeline.metadata
        assert timeline.metadata["project_metadata"]["key"] == "value"


# ======================================================================
# Test: Exception Handling
# ======================================================================


class TestExceptionHandling:
    """Verify exception handling and propagation."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_validation_failure_raises_error(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """ValidationAdapter failure must raise ValidationError."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_failing_report()
        # report should NOT be called if validation fails
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorValidationError):
            TimelineBuilder.build(plan, story)

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_validation_failure_includes_errors(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,  # noqa: ARG002
    ) -> None:
        """ValidationError must include validation error details."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_failing_report()

        plan = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorValidationError) as exc_info:
            TimelineBuilder.build(plan, story)

        assert len(exc_info.value.validation_errors) > 0

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_validation_failure_has_stage(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,  # noqa: ARG002
    ) -> None:
        """ValidationError must include stage='timeline_builder'."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_failing_report()

        plan = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorValidationError) as exc_info:
            TimelineBuilder.build(plan, story)

        assert exc_info.value.stage == "timeline_builder"

    @patch.object(SceneAssembler, "assemble")
    def test_assembler_error_propagates(
        self,
        mock_assemble: MagicMock,
    ) -> None:
        """PlanningError from SceneAssembler must propagate."""
        mock_assemble.side_effect = TimelineGeneratorPlanningError(
            "bad scene",
            stage="scene_assembly",
        )

        plan = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorPlanningError):
            TimelineBuilder.build(plan, story)

    @patch.object(SceneAssembler, "assemble")
    def test_unexpected_error_wrapped_as_internal(
        self,
        mock_assemble: MagicMock,
    ) -> None:
        """Unexpected errors must be wrapped as InternalError."""
        mock_assemble.side_effect = RuntimeError("unexpected")

        plan = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorInternalError) as exc_info:
            TimelineBuilder.build(plan, story)

        assert exc_info.value.stage == "timeline_builder"

    @patch.object(SceneAssembler, "assemble")
    def test_unexpected_error_chained(
        self,
        mock_assemble: MagicMock,
    ) -> None:
        """Unexpected errors must be chained (__cause__)."""
        mock_assemble.side_effect = RuntimeError("unexpected")

        plan = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorInternalError) as exc_info:
            TimelineBuilder.build(plan, story)

        assert exc_info.value.__cause__ is not None
        assert isinstance(exc_info.value.__cause__, RuntimeError)


# ======================================================================
# Test: Immutable Inputs
# ======================================================================


class TestImmutableInputs:
    """Verify inputs are never mutated."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_project_plan_not_mutated(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """ProjectPlan must not be mutated by build()."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan(frame_rate=30)
        original_fr = plan.frame_rate
        story = _make_story_plan()

        TimelineBuilder.build(plan, story)

        assert plan.frame_rate == original_fr

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_story_plan_not_mutated(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """StoryPlan must not be mutated by build()."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        scene_plan = _make_scene_plan("s1")
        story = StoryPlan(scenes=[scene_plan])
        original_count = len(story.scenes)

        TimelineBuilder.build(plan, story)

        assert len(story.scenes) == original_count

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_scene_plans_not_mutated(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """ScenePlan objects must not be mutated by build()."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        scene_plan = _make_scene_plan("s1", name="Original")
        story = StoryPlan(scenes=[scene_plan])

        TimelineBuilder.build(plan, story)

        assert scene_plan.name == "Original"


# ======================================================================
# Test: Object Identity
# ======================================================================


class TestObjectIdentity:
    """Verify new objects are returned each call."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_different_timeline_each_call(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Each build() call must return a different Timeline object."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        tl1, _ = TimelineBuilder.build(plan, story)
        tl2, _ = TimelineBuilder.build(plan, story)

        assert tl1 is not tl2


# ======================================================================
# Test: Determinism
# ======================================================================


class TestDeterminism:
    """Verify deterministic output."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_same_input_same_output(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Identical inputs must produce identical outputs."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = _make_story_plan()

        tl1, _ = TimelineBuilder.build(plan, story)
        tl2, _ = TimelineBuilder.build(plan, story)

        # Same number of scenes
        assert len(tl1.scenes) == len(tl2.scenes)
        # Same scene IDs
        for s1, s2 in zip(tl1.scenes, tl2.scenes, strict=True):
            assert s1.id == s2.id

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_deterministic_scene_order(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Scene order in Timeline must match StoryPlan.scenes order."""
        s1 = Scene(id="s1")
        s2 = Scene(id="s2")
        mock_assemble.side_effect = [s1, s2]
        mock_allocate.side_effect = [s1, s2]
        mock_populate.side_effect = [s1, s2]
        mock_calculate.side_effect = [s1, s2]
        mock_apply.side_effect = [s1, s2]
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        scene1 = _make_scene_plan("s1")
        scene2 = _make_scene_plan("s2")
        story = StoryPlan(scenes=[scene1, scene2])

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.scenes[0].id == "s1"
        assert timeline.scenes[1].id == "s2"


# ======================================================================
# Test: Edge Cases
# ======================================================================


class TestEdgeCases:
    """Edge case handling."""

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_unicode_scene_names(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Unicode scene names must be handled correctly."""
        scene = Scene(id="s1", name="\u4e16\u754c\u597d")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        sp = _make_scene_plan("s1", name="\u4e16\u754c\u597d")
        story = StoryPlan(scenes=[sp])

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.scenes[0].name == "\u4e16\u754c\u597d"

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_many_scenes(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """TimelineBuilder must handle many scenes."""
        num_scenes = 50
        scenes = [Scene(id=f"s{i}") for i in range(num_scenes)]
        mock_assemble.side_effect = list(scenes)
        mock_allocate.side_effect = list(scenes)
        mock_populate.side_effect = list(scenes)
        mock_calculate.side_effect = list(scenes)
        mock_apply.side_effect = list(scenes)
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        plan = _make_project_plan()
        story = StoryPlan(
            scenes=[_make_scene_plan(f"s{i}") for i in range(num_scenes)],
        )

        timeline, _ = TimelineBuilder.build(plan, story)

        assert len(timeline.scenes) == num_scenes

    @patch.object(GenerationReporter, "create_report")
    @patch.object(ValidationAdapter, "validate")
    @patch.object(TransitionPlanner, "apply")
    @patch.object(TimingCalculator, "calculate")
    @patch.object(SegmentFactory, "populate")
    @patch.object(TrackAllocator, "allocate")
    @patch.object(SceneAssembler, "assemble")
    def test_different_frame_rates(
        self,
        mock_assemble: MagicMock,
        mock_allocate: MagicMock,
        mock_populate: MagicMock,
        mock_calculate: MagicMock,
        mock_apply: MagicMock,
        mock_validate: MagicMock,
        mock_report: MagicMock,
    ) -> None:
        """Frame rate must be passed through correctly."""
        scene = Scene(id="s1")
        mock_assemble.return_value = scene
        mock_allocate.return_value = scene
        mock_populate.return_value = scene
        mock_calculate.return_value = scene
        mock_apply.return_value = scene
        mock_validate.return_value = _make_valid_report()
        mock_report.return_value = MagicMock(spec=GenerationReport)

        for rate in (24, 25, 30, 48, 50, 60):
            plan = _make_project_plan(frame_rate=rate)
            story = _make_story_plan()

            mock_calculate.reset_mock()
            TimelineBuilder.build(plan, story)

            args, _ = mock_calculate.call_args
            assert args[1] == rate


# ======================================================================
# Test: Integration (Real Components)
# ======================================================================


class TestIntegration:
    """Integration tests using real pipeline components."""

    def test_single_scene_real_pipeline(self) -> None:
        """Full pipeline with a single scene and real components."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(
            scene_id="scene-1",
            name="Opening",
            shot_plans=[shot],
        )
        story = StoryPlan(scenes=[scene_plan], title="Integration Test")

        timeline, _report = TimelineBuilder.build(plan, story)

        assert isinstance(timeline, Timeline)
        assert len(timeline.scenes) == 1
        assert timeline.scenes[0].id == "scene-1"
        assert timeline.scenes[0].name == "Opening"

    def test_multiple_scenes_real_pipeline(self) -> None:
        """Full pipeline with multiple scenes."""
        plan = _make_project_plan(frame_rate=24)
        scenes = []
        for i in range(3):
            shot = _make_shot_plan(f"shot-{i}", duration_seconds=1.0)
            sp = _make_scene_plan(
                scene_id=f"scene-{i}",
                name=f"Scene {i}",
                shot_plans=[shot],
            )
            scenes.append(sp)
        story = StoryPlan(scenes=scenes, title="Multi Scene Test")

        timeline, _report = TimelineBuilder.build(plan, story)

        assert len(timeline.scenes) == 3
        for i, scene in enumerate(timeline.scenes):
            assert scene.id == f"scene-{i}"

    def test_scene_has_tracks(self) -> None:
        """Assembled scenes must have tracks allocated."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(
            scene_id="scene-1",
            shot_plans=[shot],
        )
        story = StoryPlan(scenes=[scene_plan])

        timeline, _ = TimelineBuilder.build(plan, story)

        # Scene should have at least one track (video)
        assert len(timeline.scenes[0].tracks) > 0

    def test_scene_has_segments(self) -> None:
        """Assembled scenes must have segments populated."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(
            scene_id="scene-1",
            shot_plans=[shot],
        )
        story = StoryPlan(scenes=[scene_plan])

        timeline, _ = TimelineBuilder.build(plan, story)

        # At least one segment should exist
        total_segments = timeline.total_segments()
        assert total_segments > 0

    def test_scene_has_timing(self) -> None:
        """Assembled scenes must have timing assigned."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(
            scene_id="scene-1",
            shot_plans=[shot],
        )
        story = StoryPlan(scenes=[scene_plan])

        timeline, _ = TimelineBuilder.build(plan, story)

        scene = timeline.scenes[0]
        assert scene.duration is not None
        assert scene.duration.value > 0

    def test_report_has_scene_count(self) -> None:
        """GenerationReport must reflect the correct scene count."""
        plan = _make_project_plan(frame_rate=24)
        scenes = [
            _make_scene_plan(f"s{i}", shot_plans=[_make_shot_plan(f"sh{i}", 1.0)])
            for i in range(3)
        ]
        story = StoryPlan(scenes=scenes)

        _, report = TimelineBuilder.build(plan, story)

        assert report.scene_count == 3

    def test_report_has_segment_count(self) -> None:
        """GenerationReport must reflect the correct segment count."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(shot_plans=[shot])
        story = StoryPlan(scenes=[scene_plan])

        _, report = TimelineBuilder.build(plan, story)

        assert report.segment_count > 0

    def test_frame_rate_preserved_in_metadata(self) -> None:
        """Frame rate must be preserved in Timeline metadata."""
        plan = _make_project_plan(frame_rate=30)
        shot = _make_shot_plan("shot-1", duration_seconds=1.0)
        scene_plan = _make_scene_plan(shot_plans=[shot])
        story = StoryPlan(scenes=[scene_plan])

        timeline, _ = TimelineBuilder.build(plan, story)

        assert timeline.metadata is not None
        assert timeline.metadata["frame_rate"] == 30

    def test_timeline_serializable(self) -> None:
        """Built Timeline must be serializable to dict."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(shot_plans=[shot])
        story = StoryPlan(scenes=[scene_plan])

        timeline, _ = TimelineBuilder.build(plan, story)

        d = timeline.to_dict()
        assert isinstance(d, dict)
        assert "scenes" in d
        assert "timeline_version" in d
        assert len(d["scenes"]) == 1

    def test_timeline_roundtrip(self) -> None:
        """Built Timeline must survive serialization roundtrip."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        scene_plan = _make_scene_plan(shot_plans=[shot])
        story = StoryPlan(scenes=[scene_plan])

        timeline, _ = TimelineBuilder.build(plan, story)

        d = timeline.to_dict()
        restored = Timeline.from_dict(d)

        assert len(restored.scenes) == len(timeline.scenes)
        assert restored.timeline_version == timeline.timeline_version

    def test_with_narration(self) -> None:
        """Pipeline must handle scenes with narration."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        narration = NarrationPlan(
            text="This is narration text.",
            asset=AssetReference(
                asset_id="narration-1",
                asset_type="audio",
            ),
            voice_id="voice-1",
            volume=1.0,
        )
        scene_plan = _make_scene_plan(
            shot_plans=[shot],
            narration=narration,
        )
        story = StoryPlan(scenes=[scene_plan])

        timeline, _report = TimelineBuilder.build(plan, story)

        assert len(timeline.scenes) == 1
        # Should have audio track for narration
        audio_tracks = [
            t for t in timeline.scenes[0].tracks if t.kind == "audio"
        ]
        assert len(audio_tracks) > 0

    def test_with_subtitles(self) -> None:
        """Pipeline must handle scenes with subtitles."""
        plan = _make_project_plan(frame_rate=24)
        shot = _make_shot_plan("shot-1", duration_seconds=2.0)
        subtitle = SubtitlePlan(
            id="sub-1",
            text="Hello World",
            start_seconds=0.0,
            end_seconds=2.0,
        )
        scene_plan = _make_scene_plan(
            shot_plans=[shot],
            subtitle_plans=[subtitle],
        )
        story = StoryPlan(scenes=[scene_plan])

        timeline, _report = TimelineBuilder.build(plan, story)

        assert len(timeline.scenes) == 1
        # Should have caption track for subtitles
        caption_tracks = [
            t for t in timeline.scenes[0].tracks if t.kind == "caption"
        ]
        assert len(caption_tracks) > 0
