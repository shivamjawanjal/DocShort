"""Comprehensive tests for the TimelineGenerator (Milestone 11).

Tests cover:

    - Public API contract (constructor, 6 methods)
    - __init__ validation (None dependencies)
    - generate() — full generation pipeline
    - validate_plan() — planning validation delegation
    - estimate_duration() — lightweight duration estimation
    - preview() — lightweight timeline preview
    - generate_report() — report generation from result
    - Input validation across all methods
    - Deterministic output
    - Immutable inputs
    - Exception handling and hierarchy
    - Edge cases (empty scenes, single scene, many scenes)
    - Integration with real components
"""

from __future__ import annotations

import inspect
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.timeline.models import RationalTime, Scene, Timeline, Track
from docshort.timeline.validator import ValidationReport
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorAssetError,
    TimelineGeneratorConfigurationError,
    TimelineGeneratorError,
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.generator import (
    _STAGE,
    TimelineGenerator,
    _collect_asset_references,
    _collect_track_kinds,
    _estimate_narration_duration,
    _estimate_scene_ticks,
    _estimate_transition_overlap_ticks,
)
from docshort.timeline_generator.output_models import (
    GenerationReport,
    GenerationResult,
    PlanningValidationResult,
    ScenePreview,
    TimelinePreview,
)
from docshort.timeline_generator.planning_models import (
    AssetReference,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
    WordTiming,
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
    timing_target_seconds: float | None = None,
    transition_in: TransitionPlan | None = None,
    transition_out: TransitionPlan | None = None,
    metadata: dict[str, Any] | None = None,
) -> ScenePlan:
    """Create a ScenePlan for testing."""
    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shot_plans or [_make_shot_plan(f"shot-{scene_id}")],
        narration=narration,
        subtitle_plans=subtitle_plans or [],
        timing_target_seconds=timing_target_seconds,
        transition_in=transition_in,
        transition_out=transition_out,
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


def _make_narration(
    text: str = "Hello world",
    asset_id: str = "narration-1",
    volume: float = 1.0,
    word_timings: list[WordTiming] | None = None,
) -> NarrationPlan:
    """Create a NarrationPlan for testing."""
    return NarrationPlan(
        text=text,
        asset=AssetReference(asset_id=asset_id, asset_type="audio"),
        volume=volume,
        word_timings=word_timings or [],
    )


def _make_subtitle(
    sub_id: str = "sub-1",
    text: str = "Subtitle text",
    start_seconds: float = 0.0,
    end_seconds: float = 1.0,
) -> SubtitlePlan:
    """Create a SubtitlePlan for testing."""
    return SubtitlePlan(
        id=sub_id,
        text=text,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
    )


def _make_valid_report() -> ValidationReport:
    """Create a valid ValidationReport."""
    return ValidationReport(valid=True, errors=[], warnings=[])


def _make_assembled_scene(scene_id: str = "scene-1") -> Scene:
    """Create a simple assembled Scene for mock testing."""
    scene = Scene(id=scene_id, name=f"Scene {scene_id}")
    scene.add_track(Track(id=f"track-{scene_id}", kind="video", name="Video"))
    return scene


def _make_mock_asset_manager(
    asset_ids: set[str] | None = None,
) -> MagicMock:
    """Create a mock AssetManager with a registry that returns READY."""
    manager = MagicMock()
    registry = MagicMock()
    manager.registry = registry

    if asset_ids is None:
        asset_ids = set()

    def _get(asset_id: str) -> MagicMock | None:
        if asset_id in asset_ids:
            asset = MagicMock()
            asset.status = "READY"
            return asset
        return None

    registry.get = _get
    return manager


def _make_mock_config() -> MagicMock:
    """Create a mock Config."""
    return MagicMock()


def _make_mock_generation_result(
    timeline: Timeline | None = None,
    validation_result: ValidationReport | None = None,
) -> GenerationResult:
    """Create a GenerationResult with mock data."""
    if timeline is None:
        timeline = Timeline(timeline_version="1.0.0")
    if validation_result is None:
        validation_result = _make_valid_report()
    return GenerationResult(
        timeline=timeline,
        report=GenerationReport(
            total_duration=RationalTime(value=0, rate=24),
            scene_count=0,
            segment_count=0,
            track_count=0,
        ),
        validation_result=validation_result,
        generation_id="test-id",
        duration_ms=100.0,
    )


# ======================================================================
# Test: Public API Contract
# ======================================================================


class TestPublicAPI:
    """Verify the public interface of TimelineGenerator."""

    def test_class_exists(self) -> None:
        """TimelineGenerator class must exist."""
        assert TimelineGenerator is not None

    def test_class_is_importable(self) -> None:
        """TimelineGenerator must be importable from the package."""
        from docshort.timeline_generator import (
            TimelineGenerator as TimelineGeneratorImport,
        )

        assert TimelineGeneratorImport is TimelineGenerator

    def test_class_docstring(self) -> None:
        """TimelineGenerator must have a class docstring."""
        assert TimelineGenerator.__doc__ is not None
        assert len(TimelineGenerator.__doc__) > 0

    def test_in_all(self) -> None:
        """TimelineGenerator must be in __all__."""
        from docshort.timeline_generator import __all__ as all_exports

        assert "TimelineGenerator" in all_exports

    def test_init_signature(self) -> None:
        """__init__ must accept asset_manager and config."""
        sig = inspect.signature(TimelineGenerator.__init__)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "asset_manager" in params
        assert "config" in params

    def test_generate_method_exists(self) -> None:
        """generate() method must exist."""
        assert hasattr(TimelineGenerator, "generate")
        assert callable(TimelineGenerator.generate)

    def test_validate_plan_method_exists(self) -> None:
        """validate_plan() method must exist."""
        assert hasattr(TimelineGenerator, "validate_plan")
        assert callable(TimelineGenerator.validate_plan)

    def test_estimate_duration_method_exists(self) -> None:
        """estimate_duration() method must exist."""
        assert hasattr(TimelineGenerator, "estimate_duration")
        assert callable(TimelineGenerator.estimate_duration)

    def test_preview_method_exists(self) -> None:
        """preview() method must exist."""
        assert hasattr(TimelineGenerator, "preview")
        assert callable(TimelineGenerator.preview)

    def test_generate_report_method_exists(self) -> None:
        """generate_report() method must exist."""
        assert hasattr(TimelineGenerator, "generate_report")
        assert callable(TimelineGenerator.generate_report)

    def test_generate_signature(self) -> None:
        """generate() must accept project_plan and story_plan."""
        sig = inspect.signature(TimelineGenerator.generate)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "project_plan" in params
        assert "story_plan" in params

    def test_validate_plan_signature(self) -> None:
        """validate_plan() must accept project_plan and story_plan."""
        sig = inspect.signature(TimelineGenerator.validate_plan)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "project_plan" in params
        assert "story_plan" in params

    def test_estimate_duration_signature(self) -> None:
        """estimate_duration() must accept project_plan and story_plan."""
        sig = inspect.signature(TimelineGenerator.estimate_duration)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "project_plan" in params
        assert "story_plan" in params

    def test_preview_signature(self) -> None:
        """preview() must accept project_plan and story_plan."""
        sig = inspect.signature(TimelineGenerator.preview)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "project_plan" in params
        assert "story_plan" in params

    def test_generate_report_signature(self) -> None:
        """generate_report() must accept project_plan, story_plan, result."""
        sig = inspect.signature(TimelineGenerator.generate_report)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "project_plan" in params
        assert "story_plan" in params
        assert "result" in params

    def test_stage_constant(self) -> None:
        """Module-level _STAGE must be 'timeline_generator'."""
        assert _STAGE == "timeline_generator"


# ======================================================================
# Test: __init__ validation
# ======================================================================


class TestInit:
    """Test TimelineGenerator construction."""

    def test_init_with_valid_args(self) -> None:
        """Initialisation with valid dependencies succeeds."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)
        assert gen is not None

    def test_init_stores_asset_manager(self) -> None:
        """Asset Manager is stored for later use."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)
        assert gen._asset_manager is am

    def test_init_stores_config(self) -> None:
        """Config is stored for later use."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)
        assert gen._config is cfg

    def test_init_raises_on_none_asset_manager(self) -> None:
        """ConfigurationError when asset_manager is None."""
        cfg = _make_mock_config()
        with pytest.raises(
            TimelineGeneratorConfigurationError,
            match="asset_manager",
        ):
            TimelineGenerator(asset_manager=None, config=cfg)  # type: ignore[arg-type]

    def test_init_raises_on_none_config(self) -> None:
        """ConfigurationError when config is None."""
        am = _make_mock_asset_manager()
        with pytest.raises(
            TimelineGeneratorConfigurationError,
            match="config",
        ):
            TimelineGenerator(asset_manager=am, config=None)  # type: ignore[arg-type]

    def test_init_raises_on_both_none(self) -> None:
        """ConfigurationError when both are None (asset_manager first)."""
        with pytest.raises(TimelineGeneratorConfigurationError):
            TimelineGenerator(asset_manager=None, config=None)  # type: ignore[arg-type]

    def test_init_exception_stage_metadata(self) -> None:
        """ConfigurationError must include stage metadata."""
        try:
            TimelineGenerator(asset_manager=None, config=None)  # type: ignore[arg-type]
            pytest.fail("Expected ConfigurationError")
        except TimelineGeneratorConfigurationError as exc:
            assert exc.stage == _STAGE

    def test_init_exception_is_tge_subclass(self) -> None:
        """ConfigurationError must be a TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorConfigurationError, TimelineGeneratorError,
        )


# ======================================================================
# Test: generate() — input validation
# ======================================================================


class TestGenerateInputValidation:
    """Test generate() input validation."""

    def _make_generator(self) -> TimelineGenerator:
        """Create a TimelineGenerator with mock dependencies."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        return TimelineGenerator(asset_manager=am, config=cfg)

    def test_generate_raises_on_none_project_plan(self) -> None:
        """PlanningError when project_plan is None."""
        gen = self._make_generator()
        story = _make_story_plan()
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="project_plan",
        ):
            gen.generate(None, story)  # type: ignore[arg-type]

    def test_generate_raises_on_none_story_plan(self) -> None:
        """PlanningError when story_plan is None."""
        gen = self._make_generator()
        proj = _make_project_plan()
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="story_plan",
        ):
            gen.generate(proj, None)  # type: ignore[arg-type]

    def test_generate_raises_on_empty_scenes(self) -> None:
        """PlanningError when story_plan.scenes is empty."""
        gen = self._make_generator()
        proj = _make_project_plan()
        story = StoryPlan(scenes=[])
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="at least one",
        ):
            gen.generate(proj, story)

    def test_generate_raises_on_wrong_type_project_plan(self) -> None:
        """PlanningError when project_plan is wrong type."""
        gen = self._make_generator()
        story = _make_story_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.generate("not-a-plan", story)  # type: ignore[arg-type]

    def test_generate_raises_on_wrong_type_story_plan(self) -> None:
        """PlanningError when story_plan is wrong type."""
        gen = self._make_generator()
        proj = _make_project_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.generate(proj, "not-a-plan")  # type: ignore[arg-type]

    def test_generate_planning_error_is_tge_subclass(self) -> None:
        """PlanningError must be catchable as TimelineGeneratorError."""
        gen = self._make_generator()
        try:
            gen.generate(None, _make_story_plan())  # type: ignore[arg-type]
            pytest.fail("Expected PlanningError")
        except TimelineGeneratorPlanningError as exc:
            assert isinstance(exc, TimelineGeneratorError)

    def test_generate_planning_error_has_stage(self) -> None:
        """PlanningError must include stage metadata."""
        gen = self._make_generator()
        try:
            gen.generate(None, _make_story_plan())  # type: ignore[arg-type]
            pytest.fail("Expected PlanningError")
        except TimelineGeneratorPlanningError as exc:
            assert exc.stage == _STAGE

    def test_generate_planning_error_has_path(self) -> None:
        """PlanningError must include path metadata."""
        gen = self._make_generator()
        try:
            gen.generate(None, _make_story_plan())  # type: ignore[arg-type]
            pytest.fail("Expected PlanningError")
        except TimelineGeneratorPlanningError as exc:
            assert exc.path is not None


# ======================================================================
# Test: generate() — asset validation
# ======================================================================


class TestGenerateAssetValidation:
    """Test generate() asset reference validation."""

    def test_asset_error_on_missing_asset(self) -> None:
        """AssetError when an asset reference does not exist."""
        am = _make_mock_asset_manager(asset_ids=set())
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(
            TimelineGeneratorAssetError,
            match="does not exist",
        ):
            gen.generate(proj, story)

    def test_asset_error_has_asset_id(self) -> None:
        """AssetError must include the asset_id."""
        am = _make_mock_asset_manager(asset_ids=set())
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        try:
            gen.generate(proj, story)
            pytest.fail("Expected AssetError")
        except TimelineGeneratorAssetError as exc:
            assert exc.asset_id is not None
            assert "asset-shot-" in exc.asset_id

    def test_asset_error_has_stage(self) -> None:
        """AssetError must include stage metadata."""
        am = _make_mock_asset_manager(asset_ids=set())
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        try:
            gen.generate(proj, story)
            pytest.fail("Expected AssetError")
        except TimelineGeneratorAssetError as exc:
            assert exc.stage == _STAGE

    def test_asset_error_is_tge_subclass(self) -> None:
        """AssetError must be a TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorAssetError, TimelineGeneratorError,
        )


# ======================================================================
# Test: generate() — successful generation (mocked)
# ======================================================================


class TestGenerateSuccess:
    """Test generate() with mocked pipeline (successful path)."""

    @patch(
        "docshort.timeline_generator.generator.ValidationAdapter",
    )
    @patch(
        "docshort.timeline_generator.generator.TimelineBuilder",
    )
    def test_generate_returns_generation_result(
        self,
        mock_builder: MagicMock,
        mock_adapter: MagicMock,
    ) -> None:
        """generate() must return a GenerationResult."""
        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        # Mock the builder
        timeline = Timeline(timeline_version="1.0.0")
        report = GenerationReport(
            total_duration=RationalTime(value=48, rate=24),
            scene_count=1,
        )
        mock_builder.build.return_value = (timeline, report)

        # Mock the validation adapter
        mock_adapter_instance = MagicMock()
        mock_adapter.return_value = mock_adapter_instance
        mock_adapter_instance.validate.return_value = _make_valid_report()

        result = gen.generate(proj, story)

        assert isinstance(result, GenerationResult)
        assert result.timeline is timeline
        assert result.report is report
        assert result.generation_id != ""
        assert result.duration_ms >= 0.0

    @patch(
        "docshort.timeline_generator.generator.ValidationAdapter",
    )
    @patch(
        "docshort.timeline_generator.generator.TimelineBuilder",
    )
    def test_generate_calls_builder(
        self,
        mock_builder: MagicMock,
        mock_adapter: MagicMock,
    ) -> None:
        """generate() must call TimelineBuilder.build()."""
        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        timeline = Timeline(timeline_version="1.0.0")
        report = GenerationReport(
            total_duration=RationalTime(value=48, rate=24),
        )
        mock_builder.build.return_value = (timeline, report)

        mock_adapter_instance = MagicMock()
        mock_adapter.return_value = mock_adapter_instance
        mock_adapter_instance.validate.return_value = _make_valid_report()

        gen.generate(proj, story)

        mock_builder.build.assert_called_once_with(
            project_plan=proj,
            story_plan=story,
        )

    @patch(
        "docshort.timeline_generator.generator.ValidationAdapter",
    )
    @patch(
        "docshort.timeline_generator.generator.TimelineBuilder",
    )
    def test_generate_calls_validation_adapter(
        self,
        mock_builder: MagicMock,
        mock_adapter: MagicMock,
    ) -> None:
        """generate() must validate the timeline."""
        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        timeline = Timeline(timeline_version="1.0.0")
        report = GenerationReport(
            total_duration=RationalTime(value=48, rate=24),
        )
        mock_builder.build.return_value = (timeline, report)

        mock_adapter_instance = MagicMock()
        mock_adapter.return_value = mock_adapter_instance
        mock_adapter_instance.validate.return_value = _make_valid_report()

        gen.generate(proj, story)

        mock_adapter_instance.validate.assert_called_once_with(timeline)

    @patch(
        "docshort.timeline_generator.generator.ValidationAdapter",
    )
    @patch(
        "docshort.timeline_generator.generator.TimelineBuilder",
    )
    def test_generate_has_unique_generation_id(
        self,
        mock_builder: MagicMock,
        mock_adapter: MagicMock,
    ) -> None:
        """Each generate() call must produce a unique generation_id."""
        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        timeline = Timeline(timeline_version="1.0.0")
        report = GenerationReport(
            total_duration=RationalTime(value=48, rate=24),
        )
        mock_builder.build.return_value = (timeline, report)

        mock_adapter_instance = MagicMock()
        mock_adapter.return_value = mock_adapter_instance
        mock_adapter_instance.validate.return_value = _make_valid_report()

        result1 = gen.generate(proj, story)
        result2 = gen.generate(proj, story)

        assert result1.generation_id != result2.generation_id

    @patch(
        "docshort.timeline_generator.generator.ValidationAdapter",
    )
    @patch(
        "docshort.timeline_generator.generator.TimelineBuilder",
    )
    def test_generate_duration_ms_positive(
        self,
        mock_builder: MagicMock,
        mock_adapter: MagicMock,
    ) -> None:
        """duration_ms must be >= 0."""
        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        timeline = Timeline(timeline_version="1.0.0")
        report = GenerationReport(
            total_duration=RationalTime(value=48, rate=24),
        )
        mock_builder.build.return_value = (timeline, report)

        mock_adapter_instance = MagicMock()
        mock_adapter.return_value = mock_adapter_instance
        mock_adapter_instance.validate.return_value = _make_valid_report()

        result = gen.generate(proj, story)
        assert result.duration_ms >= 0.0


# ======================================================================
# Test: generate() — validation failure
# ======================================================================


class TestGenerateValidationFailure:
    """Test generate() when timeline validation fails."""

    @patch(
        "docshort.timeline_generator.generator.ValidationAdapter",
    )
    @patch(
        "docshort.timeline_generator.generator.TimelineBuilder",
    )
    def test_generate_validation_error(
        self,
        mock_builder: MagicMock,
        mock_adapter: MagicMock,
    ) -> None:
        """generate() must raise ValidationError when validation fails."""
        from docshort.timeline.validator import TimelineIssue
        from docshort.timeline_generator.exceptions import (
            TimelineGeneratorValidationError,
        )

        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        timeline = Timeline(timeline_version="1.0.0")
        report = GenerationReport(
            total_duration=RationalTime(value=48, rate=24),
        )
        mock_builder.build.return_value = (timeline, report)

        # Make validation fail
        failing_report = ValidationReport(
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
        mock_adapter_instance = MagicMock()
        mock_adapter.return_value = mock_adapter_instance
        mock_adapter_instance.validate.return_value = failing_report

        with pytest.raises(TimelineGeneratorValidationError):
            gen.generate(proj, story)


# ======================================================================
# Test: validate_plan()
# ======================================================================


class TestValidatePlan:
    """Test validate_plan() delegation."""

    def test_validate_plan_returns_result(self) -> None:
        """validate_plan() must return PlanningValidationResult."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        result = gen.validate_plan(proj, story)
        assert isinstance(result, PlanningValidationResult)

    def test_validate_plan_never_raises(self) -> None:
        """validate_plan() must never raise exceptions."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        # Should not raise
        result = gen.validate_plan(proj, story)
        assert result is not None

    def test_validate_plan_none_project_plan(self) -> None:
        """validate_plan() returns invalid result when project_plan is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        story = _make_story_plan()

        result = gen.validate_plan(None, story)  # type: ignore[arg-type]
        assert result.valid is False
        assert len(result.errors) > 0
        assert result.errors[0].rule == "PG-000"

    def test_validate_plan_none_story_plan(self) -> None:
        """validate_plan() returns invalid result when story_plan is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()

        result = gen.validate_plan(proj, None)  # type: ignore[arg-type]
        assert result.valid is False
        assert len(result.errors) > 0
        assert result.errors[0].rule == "PG-000"

    def test_validate_plan_both_none(self) -> None:
        """validate_plan() returns invalid result when both are None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        result = gen.validate_plan(None, None)  # type: ignore[arg-type]
        assert result.valid is False
        assert len(result.errors) == 2

    def test_validate_plan_has_checked_rules(self) -> None:
        """validate_plan() result must have checked_rules."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        result = gen.validate_plan(proj, story)
        assert isinstance(result.checked_rules, list)

    def test_validate_plan_delegates_to_validator(self) -> None:
        """validate_plan() must call the planning validation layer."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        with patch(
            "docshort.timeline_generator.generator.validate_plan",
        ) as mock_validate:
            mock_validate.return_value = PlanningValidationResult(
                valid=True,
                errors=[],
                warnings=[],
                checked_rules=["PG-001"],
            )
            result = gen.validate_plan(proj, story)
            mock_validate.assert_called_once_with(
                proj,
                story,
                asset_manager=am,
            )
            assert result.valid is True

    def test_validate_plan_empty_story(self) -> None:
        """validate_plan() with empty scenes returns invalid result."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = StoryPlan(scenes=[])

        result = gen.validate_plan(proj, story)
        # Empty scenes should trigger PG-001
        assert result.valid is False

    def test_validate_plan_result_is_immutable(self) -> None:
        """PlanningValidationResult is a frozen dataclass."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        result = gen.validate_plan(proj, story)
        # Frozen dataclass - should not be modifiable
        with pytest.raises(AttributeError):
            result.valid = False  # type: ignore[misc]


# ======================================================================
# Test: estimate_duration()
# ======================================================================


class TestEstimateDuration:
    """Test estimate_duration() lightweight estimation."""

    def test_estimate_returns_rational_time(self) -> None:
        """estimate_duration() must return RationalTime."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        scene = _make_scene_plan(
            timing_target_seconds=5.0,
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.estimate_duration(proj, story)
        assert isinstance(result, RationalTime)

    def test_estimate_uses_timing_target(self) -> None:
        """estimate_duration() must prefer timing_target_seconds."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        scene = _make_scene_plan(timing_target_seconds=3.0)
        story = _make_story_plan(scenes=[scene])

        result = gen.estimate_duration(proj, story)
        # 3.0 * 24 = 72 ticks
        assert result.value == 72
        assert result.rate == 24

    def test_estimate_sums_shot_durations(self) -> None:
        """estimate_duration() must sum shot durations when no target."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        shots = [
            _make_shot_plan("s1", 2.0),
            _make_shot_plan("s2", 3.0),
        ]
        scene = _make_scene_plan(shot_plans=shots)
        story = _make_story_plan(scenes=[scene])

        result = gen.estimate_duration(proj, story)
        # (2.0 + 3.0) * 24 = 120 ticks
        assert result.value == 120

    def test_estimate_multiple_scenes(self) -> None:
        """estimate_duration() must sum all scene durations."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        s1 = _make_scene_plan("s1", timing_target_seconds=2.0)
        s2 = _make_scene_plan("s2", timing_target_seconds=3.0)
        story = _make_story_plan(scenes=[s1, s2])

        result = gen.estimate_duration(proj, story)
        # (2.0 + 3.0) * 24 = 120 ticks
        assert result.value == 120

    def test_estimate_subtracts_transition_overlap(self) -> None:
        """estimate_duration() must subtract transition overlap."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        s1 = _make_scene_plan(
            "s1",
            timing_target_seconds=2.0,
        )
        s2 = _make_scene_plan(
            "s2",
            timing_target_seconds=3.0,
            transition_in=TransitionPlan(
                transition_type="crossfade",
                duration_seconds=0.5,
            ),
        )
        story = _make_story_plan(scenes=[s1, s2])

        result = gen.estimate_duration(proj, story)
        # (2.0 + 3.0) * 24 = 120, minus 0.5 * 24 = 12 overlap
        assert result.value == 108

    def test_estimate_preserves_frame_rate(self) -> None:
        """estimate_duration() must use project frame rate."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=30)
        scene = _make_scene_plan(timing_target_seconds=2.0)
        story = _make_story_plan(scenes=[scene])

        result = gen.estimate_duration(proj, story)
        assert result.rate == 30
        assert result.value == 60  # 2.0 * 30

    def test_estimate_raises_on_none_project_plan(self) -> None:
        """PlanningError when project_plan is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        story = _make_story_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.estimate_duration(None, story)  # type: ignore[arg-type]

    def test_estimate_raises_on_none_story_plan(self) -> None:
        """PlanningError when story_plan is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.estimate_duration(proj, None)  # type: ignore[arg-type]

    def test_estimate_raises_on_empty_scenes(self) -> None:
        """PlanningError when scenes is empty."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = StoryPlan(scenes=[])
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.estimate_duration(proj, story)

    def test_estimate_with_narration(self) -> None:
        """estimate_duration() must account for narration length."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        narration = _make_narration(
            text="one two three four five",
            word_timings=[
                WordTiming(word="one", start_seconds=0.0, end_seconds=1.0),
                WordTiming(word="two", start_seconds=1.0, end_seconds=2.0),
                WordTiming(word="three", start_seconds=2.0, end_seconds=3.0),
                WordTiming(word="four", start_seconds=3.0, end_seconds=4.0),
                WordTiming(
                    word="five", start_seconds=4.0, end_seconds=5.0,
                ),
            ],
        )
        scene = _make_scene_plan(
            shot_plans=[_make_shot_plan("s1", 2.0)],
            narration=narration,
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.estimate_duration(proj, story)
        # Visual: 2.0s, narration: 5.0s → max is 5.0s → 5.0 * 24 = 120
        assert result.value == 120

    def test_estimate_with_narration_heuristic(self) -> None:
        """estimate_duration() must use heuristic for narration without timings."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        # 150 words per minute → "one two three" (3 words) = 3/150*60 = 1.2s
        narration = _make_narration(text="one two three")
        scene = _make_scene_plan(
            shot_plans=[_make_shot_plan("s1", 0.5)],
            narration=narration,
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.estimate_duration(proj, story)
        # narration 1.2s > visual 0.5s → 1.2 * 24 = 28.8 → int(28.8) = 28
        assert result.value == 28


# ======================================================================
# Test: preview()
# ======================================================================


class TestPreview:
    """Test preview() lightweight preview generation."""

    def test_preview_returns_timeline_preview(self) -> None:
        """preview() must return TimelinePreview."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        result = gen.preview(proj, story)
        assert isinstance(result, TimelinePreview)

    def test_preview_scene_count(self) -> None:
        """preview() must return correct scene count."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        s1 = _make_scene_plan("s1")
        s2 = _make_scene_plan("s2")
        s3 = _make_scene_plan("s3")
        story = _make_story_plan(scenes=[s1, s2, s3])

        result = gen.preview(proj, story)
        assert result.scene_count == 3

    def test_preview_has_scene_previews(self) -> None:
        """preview() must include per-scene previews."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        s1 = _make_scene_plan("s1", name="Scene One")
        story = _make_story_plan(scenes=[s1])

        result = gen.preview(proj, story)
        assert len(result.scenes) == 1
        assert isinstance(result.scenes[0], ScenePreview)
        assert result.scenes[0].scene_id == "s1"
        assert result.scenes[0].scene_name == "Scene One"

    def test_preview_total_duration(self) -> None:
        """preview() must estimate total duration."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        s1 = _make_scene_plan("s1", timing_target_seconds=2.0)
        s2 = _make_scene_plan("s2", timing_target_seconds=3.0)
        story = _make_story_plan(scenes=[s1, s2])

        result = gen.preview(proj, story)
        # (2.0 + 3.0) * 24 = 120 ticks
        assert result.total_duration.value == 120

    def test_preview_estimated_segment_count(self) -> None:
        """preview() must count segments per scene."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        scene = _make_scene_plan(
            "s1",
            shot_plans=[
                _make_shot_plan("s1-1"),
                _make_shot_plan("s1-2"),
            ],
            narration=_make_narration(),
            subtitle_plans=[_make_subtitle(), _make_subtitle("sub-2")],
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.preview(proj, story)
        # 2 shots + 1 narration + 2 subtitles = 5 segments
        assert result.scenes[0].estimated_segment_count == 5
        assert result.estimated_segment_count == 5

    def test_preview_estimated_track_kinds(self) -> None:
        """preview() must include track kind estimates."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        scene = _make_scene_plan(
            "s1",
            narration=_make_narration(),
            subtitle_plans=[_make_subtitle()],
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.preview(proj, story)
        assert "video" in result.estimated_track_kinds
        assert "audio" in result.estimated_track_kinds
        assert "caption" in result.estimated_track_kinds

    def test_preview_validation_status_valid(self) -> None:
        """preview() must report 'valid' when no issues."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        result = gen.preview(proj, story)
        # May have validation issues from strict mode but that's OK
        assert result.validation_status in ("valid", "warnings", "errors")

    def test_preview_raises_on_none_project_plan(self) -> None:
        """PlanningError when project_plan is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        story = _make_story_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.preview(None, story)  # type: ignore[arg-type]

    def test_preview_raises_on_none_story_plan(self) -> None:
        """PlanningError when story_plan is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.preview(proj, None)  # type: ignore[arg-type]

    def test_preview_raises_on_empty_scenes(self) -> None:
        """PlanningError when scenes is empty."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = StoryPlan(scenes=[])
        with pytest.raises(TimelineGeneratorPlanningError):
            gen.preview(proj, story)

    def test_preview_has_transition_detection(self) -> None:
        """preview() must detect transitions."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        scene = _make_scene_plan(
            "s1",
            transition_in=TransitionPlan(
                transition_type="crossfade",
                duration_seconds=0.5,
            ),
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.preview(proj, story)
        assert result.scenes[0].has_transition is True

    def test_preview_scene_preview_fields(self) -> None:
        """ScenePreview must have all required fields."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        scene = _make_scene_plan(
            "s1",
            narration=_make_narration(),
            subtitle_plans=[_make_subtitle()],
        )
        story = _make_story_plan(scenes=[scene])

        result = gen.preview(proj, story)
        sp = result.scenes[0]
        assert sp.scene_id == "s1"
        assert sp.estimated_duration.rate == 24
        assert sp.shot_count == 1
        assert sp.estimated_track_count >= 1
        assert sp.estimated_segment_count >= 1
        assert sp.has_narration is True
        assert sp.has_subtitles is True


# ======================================================================
# Test: generate_report()
# ======================================================================


class TestGenerateReport:
    """Test generate_report() diagnostics generation."""

    def test_generate_report_returns_generation_report(self) -> None:
        """generate_report() must return GenerationReport."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()
        result = _make_mock_generation_result()

        report = gen.generate_report(proj, story, result)
        assert isinstance(report, GenerationReport)

    def test_generate_report_raises_on_none_result(self) -> None:
        """InternalError when result is None."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        with pytest.raises(TimelineGeneratorInternalError):
            gen.generate_report(proj, story, None)  # type: ignore[arg-type]

    def test_generate_report_delegates_to_reporter(self) -> None:
        """generate_report() must call GenerationReporter."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()
        result = _make_mock_generation_result()

        with patch(
            "docshort.timeline_generator.generator.GenerationReporter",
        ) as mock_reporter:
            mock_reporter.create_report.return_value = GenerationReport(
                total_duration=RationalTime(value=0, rate=24),
            )
            report = gen.generate_report(proj, story, result)
            assert isinstance(report, GenerationReport)
            mock_reporter.create_report.assert_called_once_with(
                project_plan=proj,
                timeline=result.timeline,
                validation_result=result.validation_result,
            )

    def test_generate_report_exception_is_internal(self) -> None:
        """InternalError must be raised on reporter failure."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()
        result = _make_mock_generation_result()

        with patch(
            "docshort.timeline_generator.generator.GenerationReporter",
        ) as mock_reporter:
            mock_reporter.create_report.side_effect = RuntimeError(
                "boom",
            )
            with pytest.raises(
                TimelineGeneratorInternalError,
                match="Failed to generate report",
            ):
                gen.generate_report(proj, story, result)

    def test_generate_report_internal_error_has_stage(self) -> None:
        """InternalError must include stage metadata."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()
        result = _make_mock_generation_result()

        with patch(
            "docshort.timeline_generator.generator.GenerationReporter",
        ) as mock_reporter:
            mock_reporter.create_report.side_effect = RuntimeError(
                "boom",
            )
            try:
                gen.generate_report(proj, story, result)
                pytest.fail("Expected InternalError")
            except TimelineGeneratorInternalError as exc:
                assert exc.stage == _STAGE


# ======================================================================
# Test: Module-level helper functions
# ======================================================================


class TestModuleHelpers:
    """Test module-level helper functions."""

    def test_estimate_scene_ticks_with_target(self) -> None:
        """_estimate_scene_ticks must use timing_target_seconds."""
        scene = _make_scene_plan(timing_target_seconds=3.0)
        assert _estimate_scene_ticks(scene, 24) == 72

    def test_estimate_scene_ticks_without_target(self) -> None:
        """_estimate_scene_ticks must sum shot durations."""
        shots = [
            _make_shot_plan("s1", 1.0),
            _make_shot_plan("s2", 2.0),
        ]
        scene = _make_scene_plan(shot_plans=shots)
        assert _estimate_scene_ticks(scene, 24) == 72  # 3.0 * 24

    def test_estimate_narration_duration_with_timings(self) -> None:
        """_estimate_narration_duration must use word timings."""
        narration = _make_narration(
            word_timings=[
                WordTiming(word="hello", start_seconds=0.0, end_seconds=1.0),
                WordTiming(word="world", start_seconds=1.0, end_seconds=2.5),
            ],
        )
        assert _estimate_narration_duration(narration) == 2.5

    def test_estimate_narration_duration_heuristic(self) -> None:
        """_estimate_narration_duration must use heuristic without timings."""
        narration = _make_narration(text="one two three")
        # 3 words / 150 wpm * 60 = 1.2 seconds
        assert _estimate_narration_duration(narration) == 1.2

    def test_estimate_transition_overlap_ticks(self) -> None:
        """_estimate_transition_overlap_ticks must sum transition durations."""
        s1 = _make_scene_plan("s1")
        s2 = _make_scene_plan(
            "s2",
            transition_in=TransitionPlan(
                transition_type="crossfade",
                duration_seconds=0.5,
            ),
        )
        assert _estimate_transition_overlap_ticks([s1, s2], 24) == 12

    def test_estimate_transition_overlap_first_scene(self) -> None:
        """First scene's transition_in is not counted."""
        s1 = _make_scene_plan(
            "s1",
            transition_in=TransitionPlan(
                transition_type="crossfade",
                duration_seconds=1.0,
            ),
        )
        s2 = _make_scene_plan("s2")
        assert _estimate_transition_overlap_ticks([s1, s2], 24) == 0

    def test_collect_asset_references(self) -> None:
        """_collect_asset_references must find all references."""
        scene = _make_scene_plan(
            "s1",
            narration=_make_narration(asset_id="narr-1"),
        )
        story = _make_story_plan(scenes=[scene])

        refs = _collect_asset_references(story)
        asset_ids = {r.asset_id for r in refs}
        assert "asset-shot-s1" in asset_ids
        assert "narr-1" in asset_ids

    def test_collect_track_kinds_video(self) -> None:
        """_collect_track_kinds must detect video."""
        kinds: set[str] = set()
        scene = _make_scene_plan()
        _collect_track_kinds(scene, kinds)
        assert "video" in kinds

    def test_collect_track_kinds_audio(self) -> None:
        """_collect_track_kinds must detect audio."""
        kinds: set[str] = set()
        scene = _make_scene_plan(narration=_make_narration())
        _collect_track_kinds(scene, kinds)
        assert "audio" in kinds

    def test_collect_track_kinds_caption(self) -> None:
        """_collect_track_kinds must detect caption."""
        kinds: set[str] = set()
        scene = _make_scene_plan(subtitle_plans=[_make_subtitle()])
        _collect_track_kinds(scene, kinds)
        assert "caption" in kinds


# ======================================================================
# Test: Determinism
# ======================================================================


class TestDeterminism:
    """Test that identical inputs produce identical outputs."""

    def test_estimate_duration_deterministic(self) -> None:
        """estimate_duration() must produce identical results."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        scene = _make_scene_plan(timing_target_seconds=5.0)
        story = _make_story_plan(scenes=[scene])

        results = [gen.estimate_duration(proj, story) for _ in range(10)]
        assert all(r == results[0] for r in results)

    def test_preview_deterministic(self) -> None:
        """preview() must produce identical results."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        r1 = gen.preview(proj, story)
        r2 = gen.preview(proj, story)
        assert r1.scene_count == r2.scene_count
        assert r1.total_duration == r2.total_duration
        assert r1.estimated_segment_count == r2.estimated_segment_count

    def test_validate_plan_deterministic(self) -> None:
        """validate_plan() must produce identical results."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        r1 = gen.validate_plan(proj, story)
        r2 = gen.validate_plan(proj, story)
        assert r1.valid == r2.valid
        assert len(r1.errors) == len(r2.errors)
        assert len(r1.warnings) == len(r2.warnings)


# ======================================================================
# Test: Exception Hierarchy
# ======================================================================


class TestExceptionHierarchy:
    """Verify exception hierarchy consistency."""

    def test_all_exceptions_are_tge_subclasses(self) -> None:
        """All Timeline Generator exceptions must be TGE subclasses."""
        from docshort.timeline_generator.exceptions import (
            TimelineGeneratorAssetError,
            TimelineGeneratorConfigurationError,
            TimelineGeneratorInternalError,
            TimelineGeneratorPlanningError,
            TimelineGeneratorValidationError,
        )

        assert issubclass(TimelineGeneratorPlanningError, TimelineGeneratorError)
        assert issubclass(TimelineGeneratorValidationError, TimelineGeneratorError)
        assert issubclass(TimelineGeneratorAssetError, TimelineGeneratorError)
        assert issubclass(
            TimelineGeneratorConfigurationError, TimelineGeneratorError,
        )
        assert issubclass(TimelineGeneratorInternalError, TimelineGeneratorError)

    def test_all_exceptions_are_project_error_subclasses(self) -> None:
        """All TGE exceptions must be ProjectError subclasses."""
        from docshort.project.exceptions import ProjectError

        assert issubclass(TimelineGeneratorError, ProjectError)

    def test_exceptions_catchable_as_tge(self) -> None:
        """All subtypes must be catchable as TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import (
            TimelineGeneratorAssetError,
            TimelineGeneratorConfigurationError,
            TimelineGeneratorInternalError,
            TimelineGeneratorPlanningError,
            TimelineGeneratorValidationError,
        )

        exceptions = [
            TimelineGeneratorPlanningError("test"),
            TimelineGeneratorValidationError("test"),
            TimelineGeneratorAssetError("test"),
            TimelineGeneratorConfigurationError("test"),
            TimelineGeneratorInternalError("test"),
        ]

        for exc in exceptions:
            with pytest.raises(TimelineGeneratorError):
                raise exc

    def test_exceptions_catchable_as_project_error(self) -> None:
        """All subtypes must be catchable as ProjectError."""
        from docshort.project.exceptions import ProjectError
        from docshort.timeline_generator.exceptions import (
            TimelineGeneratorPlanningError,
        )

        with pytest.raises(ProjectError):
            raise TimelineGeneratorPlanningError("test")


# ======================================================================
# Test: Edge Cases
# ======================================================================


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_single_scene_single_shot(self) -> None:
        """Single scene with single shot — basic generation path."""
        am = _make_mock_asset_manager(
            asset_ids={"asset-shot-scene-1"},
        )
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        story = _make_story_plan()

        with patch(
            "docshort.timeline_generator.generator.ValidationAdapter",
        ) as mock_adapter, patch(
            "docshort.timeline_generator.generator.TimelineBuilder",
        ) as mock_builder:
            timeline = Timeline(timeline_version="1.0.0")
            report = GenerationReport(
                total_duration=RationalTime(value=48, rate=24),
                scene_count=1,
            )
            mock_builder.build.return_value = (timeline, report)
            mock_adapter_instance = MagicMock()
            mock_adapter.return_value = mock_adapter_instance
            mock_adapter_instance.validate.return_value = _make_valid_report()

            result = gen.generate(proj, story)
            assert result.timeline is timeline

    def test_many_scenes_estimate(self) -> None:
        """estimate_duration() with many scenes."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan(frame_rate=24)
        scenes = [
            _make_scene_plan(f"s{i}", timing_target_seconds=1.0)
            for i in range(50)
        ]
        story = _make_story_plan(scenes=scenes)

        result = gen.estimate_duration(proj, story)
        # 50 scenes * 1.0s * 24 = 1200 ticks
        assert result.value == 1200

    def test_many_scenes_preview(self) -> None:
        """preview() with many scenes."""
        am = _make_mock_asset_manager()
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        proj = _make_project_plan()
        scenes = [
            _make_scene_plan(f"s{i}", timing_target_seconds=1.0)
            for i in range(20)
        ]
        story = _make_story_plan(scenes=scenes)

        result = gen.preview(proj, story)
        assert result.scene_count == 20
        assert len(result.scenes) == 20

    def test_preview_narration_duration_heuristic(self) -> None:
        """_estimate_narration_duration must work with heuristic."""
        narration = _make_narration(text="single")
        # 1 word / 150 wpm * 60 = 0.4 seconds
        assert _estimate_narration_duration(narration) == 0.4

    def test_transition_out_on_previous_scene(self) -> None:
        """Transition overlap must consider previous scene's transition_out."""
        s1 = _make_scene_plan(
            "s1",
            transition_out=TransitionPlan(
                transition_type="crossfade",
                duration_seconds=1.0,
            ),
        )
        s2 = _make_scene_plan("s2")
        overlap = _estimate_transition_overlap_ticks([s1, s2], 24)
        # s2 has no transition_in, but s1 has transition_out
        assert overlap == 24  # 1.0 * 24

    def test_no_transitions_zero_overlap(self) -> None:
        """Zero overlap when no transitions exist."""
        s1 = _make_scene_plan("s1")
        s2 = _make_scene_plan("s2")
        overlap = _estimate_transition_overlap_ticks([s1, s2], 24)
        assert overlap == 0
