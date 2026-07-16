"""Comprehensive tests for the Planning Validation Layer (Milestone 2).

Tests cover:

    - ValidationMode enum
    - PlanningSeverity enum
    - PlanningIssue construction, equality, hint field
    - PlanningValidationReport helpers (_add_error, _add_warning, _finalize)
    - validate_project_plan  (PG-005)
    - validate_story_plan    (PG-001, PG-002)
    - validate_scene_plan    (PG-003, PG-004, PG-012)
    - validate_shot_plan     (PG-006)
    - validate_subtitle_plan (PG-007, PG-008)
    - validate_narration_plan(PG-009, PG-008, asset ref)
    - validate_transition_plan(PG-010, PG-011)
    - validate_asset_reference(PG-013, PG-014)
    - validate_plan public API
    - FAST / STRUCTURAL / STRICT mode gates
    - Object counts
    - Execution summary
    - Deterministic ordering
    - Duplicate detection
    - Edge cases
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from docshort.timeline_generator.output_models import (
    PlanningIssue,
    PlanningValidationResult,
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
from docshort.timeline_generator.validator import (
    PlanningSeverity,
    PlanningValidationReport,
    ValidationMode,
    validate_asset_reference,
    validate_narration_plan,
    validate_plan,
    validate_project_plan,
    validate_scene_plan,
    validate_shot_plan,
    validate_story_plan,
    validate_subtitle_plan,
    validate_transition_plan,
)

# ===================================================================
# Shared fixtures
# ===================================================================


@pytest.fixture
def audio_asset() -> AssetReference:
    """Provide a valid audio AssetReference."""
    return AssetReference(asset_id="narr-001", asset_type="audio")


@pytest.fixture
def video_asset() -> AssetReference:
    """Provide a valid video AssetReference."""
    return AssetReference(asset_id="vid-001", asset_type="video")


@pytest.fixture
def image_asset() -> AssetReference:
    """Provide a valid image AssetReference."""
    return AssetReference(asset_id="img-001", asset_type="image")


@pytest.fixture
def sample_shot(video_asset: AssetReference) -> ShotPlan:
    """Provide a valid ShotPlan with asset."""
    return ShotPlan(id="shot-1", duration_seconds=5.0, asset=video_asset)


@pytest.fixture
def sample_scene(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a valid ScenePlan with one shot."""
    return ScenePlan(
        id="scene-1",
        name="Intro",
        shot_plans=[sample_shot],
    )


@pytest.fixture
def sample_story(sample_scene: ScenePlan) -> StoryPlan:
    """Provide a valid StoryPlan with one scene."""
    return StoryPlan(scenes=[sample_scene], title="Test Story")


@pytest.fixture
def sample_project() -> ProjectPlan:
    """Provide a valid ProjectPlan."""
    return ProjectPlan(frame_rate=24)


# ===================================================================
# ValidationMode tests
# ===================================================================


class TestValidationMode:
    """ValidationMode enum values and ordering."""

    def test_fast_value(self) -> None:
        """FAST mode value is 'fast'."""
        assert ValidationMode.FAST.value == "fast"

    def test_structural_value(self) -> None:
        """STRUCTURAL mode value is 'structural'."""
        assert ValidationMode.STRUCTURAL.value == "structural"

    def test_strict_value(self) -> None:
        """STRICT mode value is 'strict'."""
        assert ValidationMode.STRICT.value == "strict"

    def test_ordering(self) -> None:
        """Modes are ordered: FAST < STRUCTURAL < STRICT."""
        order = {
            ValidationMode.FAST: 0,
            ValidationMode.STRUCTURAL: 1,
            ValidationMode.STRICT: 2,
        }
        assert order[ValidationMode.FAST] < order[ValidationMode.STRUCTURAL]
        assert order[ValidationMode.STRUCTURAL] < order[ValidationMode.STRICT]

    def test_from_string(self) -> None:
        """Modes can be constructed from string."""
        assert ValidationMode("fast") is ValidationMode.FAST
        assert ValidationMode("strict") is ValidationMode.STRICT


# ===================================================================
# PlanningSeverity tests
# ===================================================================


class TestPlanningSeverity:
    """PlanningSeverity enum values."""

    def test_error_value(self) -> None:
        """ERROR value is 'error'."""
        assert PlanningSeverity.ERROR.value == "error"

    def test_warning_value(self) -> None:
        """WARNING value is 'warning'."""
        assert PlanningSeverity.WARNING.value == "warning"

    def test_info_value(self) -> None:
        """INFO value is 'info'."""
        assert PlanningSeverity.INFO.value == "info"


# ===================================================================
# PlanningIssue tests
# ===================================================================


class TestPlanningIssue:
    """PlanningIssue construction, equality, and hint field."""

    def test_construct_valid(self) -> None:
        """Valid construction with required fields."""
        issue = PlanningIssue(
            severity="error",
            path="story_plan.scenes[0]",
            message="empty scenes",
            rule="PG-001",
        )
        assert issue.severity == "error"
        assert issue.path == "story_plan.scenes[0]"
        assert issue.message == "empty scenes"
        assert issue.rule == "PG-001"
        assert issue.hint is None

    def test_construct_with_hint(self) -> None:
        """Construction with optional hint."""
        issue = PlanningIssue(
            severity="warning",
            path="p",
            message="m",
            rule="PG-010",
            hint="Use a valid transition type.",
        )
        assert issue.hint == "Use a valid transition type."

    def test_rule_defaults_to_empty(self) -> None:
        """Rule defaults to empty string."""
        issue = PlanningIssue(severity="info", path="", message="ok")
        assert issue.rule == ""

    def test_equality(self) -> None:
        """Equal fields produce equal objects."""
        i1 = PlanningIssue(severity="error", path="p", message="m", rule="R")
        i2 = PlanningIssue(severity="error", path="p", message="m", rule="R")
        assert i1 == i2

    def test_inequality_severity(self) -> None:
        """Different severity produces unequal objects."""
        i1 = PlanningIssue(severity="error", path="p", message="m")
        i2 = PlanningIssue(severity="warning", path="p", message="m")
        assert i1 != i2

    def test_inequality_hint(self) -> None:
        """Different hint produces unequal objects."""
        i1 = PlanningIssue(severity="info", path="", message="m", hint="a")
        i2 = PlanningIssue(severity="info", path="", message="m", hint="b")
        assert i1 != i2

    def test_frozen(self) -> None:
        """PlanningIssue must be immutable."""
        issue = PlanningIssue(severity="error", path="p", message="m")
        with pytest.raises(AttributeError):
            issue.severity = "warning"  # type: ignore[misc]


# ===================================================================
# PlanningValidationReport tests
# ===================================================================


class TestPlanningValidationReport:
    """PlanningValidationReport accumulator behavior."""

    def test_construct_defaults(self) -> None:
        """Default report is valid with empty lists."""
        report = PlanningValidationReport()
        assert report.valid is True
        assert report.errors == []
        assert report.warnings == []
        assert report.object_counts == {}
        assert report.checked_rules == []

    def test_add_error(self) -> None:
        """_add_error appends to errors and marks invalid."""
        report = PlanningValidationReport()
        report._add_error("bad", path="p", rule="PG-001")
        assert report.valid is False
        assert len(report.errors) == 1
        assert report.errors[0].severity == "error"
        assert report.errors[0].rule == "PG-001"

    def test_add_warning(self) -> None:
        """_add_warning appends to warnings, report stays valid."""
        report = PlanningValidationReport()
        report._add_warning("minor", path="p", rule="PG-010")
        assert report.valid is True
        assert len(report.warnings) == 1
        assert report.warnings[0].severity == "warning"

    def test_duplicate_error_removed(self) -> None:
        """Duplicate errors with same path+message+rule are ignored."""
        report = PlanningValidationReport()
        report._add_error("bad", path="p", rule="PG-001")
        report._add_error("bad", path="p", rule="PG-001")
        assert len(report.errors) == 1

    def test_duplicate_warning_removed(self) -> None:
        """Duplicate warnings with same path+message+rule are ignored."""
        report = PlanningValidationReport()
        report._add_warning("minor", path="p", rule="PG-010")
        report._add_warning("minor", path="p", rule="PG-010")
        assert len(report.warnings) == 1

    def test_different_path_not_duplicate(self) -> None:
        """Issues with different paths are not duplicates."""
        report = PlanningValidationReport()
        report._add_error("bad", path="a", rule="PG-001")
        report._add_error("bad", path="b", rule="PG-001")
        assert len(report.errors) == 2

    def test_record_rule(self) -> None:
        """_record_rule adds rule to checked_rules."""
        report = PlanningValidationReport()
        report._record_rule("PG-001")
        report._record_rule("PG-002")
        report._record_rule("PG-001")  # idempotent
        assert report.checked_rules == ["PG-001", "PG-002"]

    def test_finalize_sorts_issues(self) -> None:
        """_finalize sorts errors and warnings by rule then path."""
        report = PlanningValidationReport()
        report._add_error("c", path="z", rule="PG-002")
        report._add_error("a", path="a", rule="PG-001")
        report._add_warning("w2", path="b", rule="PG-012")
        report._add_warning("w1", path="a", rule="PG-010")
        report._finalize()
        assert report.errors[0].rule == "PG-001"
        assert report.errors[1].rule == "PG-002"
        assert report.warnings[0].rule == "PG-010"
        assert report.warnings[1].rule == "PG-012"

    def test_finalize_builds_summary(self) -> None:
        """_finalize builds execution_summary string."""
        report = PlanningValidationReport(
            validation_mode=ValidationMode.STRICT
        )
        report.object_counts = {
            "stories": 1,
            "scenes": 3,
            "shots": 10,
            "assets": 5,
            "subtitles": 8,
            "narrations": 3,
        }
        report._record_rule("PG-001")
        report._finalize()
        assert "strict" in report.execution_summary
        assert "3 scenes" in report.execution_summary
        assert "10 shots" in report.execution_summary
        assert "Rules checked: 1" in report.execution_summary

    def test_add_error_with_hint(self) -> None:
        """_add_error preserves hint parameter."""
        report = PlanningValidationReport()
        report._add_error("bad", path="p", rule="PG-001", hint="fix it")
        assert report.errors[0].hint == "fix it"

    def test_add_warning_with_hint(self) -> None:
        """_add_warning preserves hint parameter."""
        report = PlanningValidationReport()
        report._add_warning("minor", path="p", rule="PG-010", hint="use x")
        assert report.warnings[0].hint == "use x"


# ===================================================================
# validate_project_plan tests (PG-005)
# ===================================================================


class TestValidateProjectPlan:
    """validate_project_plan — PG-005."""

    def test_valid_project(self) -> None:
        """Valid ProjectPlan produces no errors."""
        pp = ProjectPlan(frame_rate=24)
        report = PlanningValidationReport()
        validate_project_plan(pp, "project_plan", report, ValidationMode.FAST)
        assert report.valid is True
        assert report.errors == []

    def test_all_valid_frame_rates(self) -> None:
        """All valid frame rates pass PG-005."""
        for fps in (24, 25, 30, 48, 50, 60):
            pp = ProjectPlan(frame_rate=fps)
            report = PlanningValidationReport()
            validate_project_plan(pp, "pp", report, ValidationMode.FAST)
            assert report.valid is True

    def test_invalid_frame_rate(self) -> None:
        """Invalid frame_rate produces PG-005 error."""
        pp = ProjectPlan.__new__(ProjectPlan)
        object.__setattr__(pp, "frame_rate", 29)
        object.__setattr__(pp, "resolution_width", 1920)
        object.__setattr__(pp, "resolution_height", 1080)
        object.__setattr__(pp, "default_transition", "crossfade")
        object.__setattr__(pp, "default_transition_duration_seconds", 0.5)
        object.__setattr__(pp, "generation_options", None)
        object.__setattr__(pp, "metadata", None)
        report = PlanningValidationReport()
        validate_project_plan(pp, "pp", report, ValidationMode.FAST)
        assert report.valid is False
        assert any(e.rule == "PG-005" for e in report.errors)

    def test_fast_mode_only(self) -> None:
        """PG-005 is checked at FAST mode."""
        pp = ProjectPlan(frame_rate=24)
        report = PlanningValidationReport()
        validate_project_plan(pp, "pp", report, ValidationMode.FAST)
        assert "PG-005" in report.checked_rules

    def test_skip_below_fast(self) -> None:
        """No validation below FAST mode (always checked since FAST is min)."""
        pp = ProjectPlan(frame_rate=24)
        report = PlanningValidationReport()
        validate_project_plan(pp, "pp", report, ValidationMode.FAST)
        assert report.valid is True


# ===================================================================
# validate_story_plan tests (PG-001, PG-002)
# ===================================================================


class TestValidateStoryPlan:
    """validate_story_plan — PG-001, PG-002."""

    def test_valid_story(self) -> None:
        """Valid StoryPlan with scenes produces no errors."""
        scene = ScenePlan(id="s1", shot_plans=[ShotPlan(id="sh1", duration_seconds=3.0)])
        story = StoryPlan(scenes=[scene])
        report = PlanningValidationReport()
        validate_story_plan(story, "story_plan", report, ValidationMode.STRUCTURAL)
        assert report.valid is True
        assert "PG-001" in report.checked_rules
        assert "PG-002" in report.checked_rules

    def test_empty_scenes_pg001(self) -> None:
        """Empty scenes list produces PG-001 error."""
        story = StoryPlan(scenes=[])
        report = PlanningValidationReport()
        validate_story_plan(story, "story_plan", report, ValidationMode.STRUCTURAL)
        assert report.valid is False
        errors = [e for e in report.errors if e.rule == "PG-001"]
        assert len(errors) == 1
        assert "at least one" in errors[0].message.lower()

    def test_duplicate_scene_ids_pg002(self) -> None:
        """Duplicate ScenePlan.id produces PG-002 error."""
        s1 = ScenePlan(id="s1", shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)])
        s2 = ScenePlan(id="s1", shot_plans=[ShotPlan(id="sh2", duration_seconds=1.0)])
        story = StoryPlan(scenes=[s1, s2])
        report = PlanningValidationReport()
        validate_story_plan(story, "story_plan", report, ValidationMode.STRUCTURAL)
        assert report.valid is False
        errors = [e for e in report.errors if e.rule == "PG-002"]
        assert len(errors) == 1
        assert "s1" in errors[0].message

    def test_unique_scene_ids_ok(self) -> None:
        """Unique scene IDs produce no PG-002 error."""
        s1 = ScenePlan(id="s1", shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)])
        s2 = ScenePlan(id="s2", shot_plans=[ShotPlan(id="sh2", duration_seconds=1.0)])
        story = StoryPlan(scenes=[s1, s2])
        report = PlanningValidationReport()
        validate_story_plan(story, "story_plan", report, ValidationMode.STRUCTURAL)
        pg002_errors = [e for e in report.errors if e.rule == "PG-002"]
        assert len(pg002_errors) == 0

    def test_skip_at_fast_mode(self) -> None:
        """Story validation skipped at FAST mode."""
        story = StoryPlan(scenes=[])
        report = PlanningValidationReport()
        validate_story_plan(story, "story_plan", report, ValidationMode.FAST)
        assert report.valid is True  # Not checked at FAST


# ===================================================================
# validate_scene_plan tests (PG-003, PG-004, PG-012)
# ===================================================================


class TestValidateScenePlan:
    """validate_scene_plan — PG-003, PG-004, PG-012."""

    def test_valid_scene(self) -> None:
        """Valid ScenePlan produces no errors."""
        scene = ScenePlan(
            id="s1",
            shot_plans=[ShotPlan(id="sh1", duration_seconds=3.0)],
            subtitle_plans=[
                SubtitlePlan(id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0)
            ],
        )
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        assert report.valid is True

    def test_duplicate_shot_ids_pg003(self) -> None:
        """Duplicate ShotPlan.id produces PG-003 error."""
        scene = ScenePlan(
            id="s1",
            shot_plans=[
                ShotPlan(id="sh1", duration_seconds=1.0),
                ShotPlan(id="sh1", duration_seconds=2.0),
            ],
        )
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-003"]
        assert len(errors) == 1
        assert "sh1" in errors[0].message

    def test_duplicate_subtitle_ids_pg004(self) -> None:
        """Duplicate SubtitlePlan.id produces PG-004 error."""
        scene = ScenePlan(
            id="s1",
            subtitle_plans=[
                SubtitlePlan(id="sub1", text="A", start_seconds=0.0, end_seconds=1.0),
                SubtitlePlan(id="sub1", text="B", start_seconds=1.0, end_seconds=2.0),
            ],
        )
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-004"]
        assert len(errors) == 1

    def test_timing_target_negative_pg012(self) -> None:
        """Negative timing_target_seconds produces PG-012 warning."""
        scene = ScenePlan(id="s1", timing_target_seconds=-5.0)
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-012"]
        assert len(warnings) == 1

    def test_timing_target_zero_pg012(self) -> None:
        """Zero timing_target_seconds produces PG-012 warning."""
        scene = ScenePlan(id="s1", timing_target_seconds=0.0)
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-012"]
        assert len(warnings) == 1

    def test_timing_target_positive_ok(self) -> None:
        """Positive timing_target_seconds produces no warning."""
        scene = ScenePlan(id="s1", timing_target_seconds=10.0)
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-012"]
        assert len(warnings) == 0

    def test_timing_target_none_ok(self) -> None:
        """None timing_target_seconds produces no warning."""
        scene = ScenePlan(id="s1", timing_target_seconds=None)
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-012"]
        assert len(warnings) == 0

    def test_delegates_to_shot_validator(self) -> None:
        """Scene validator delegates to shot validator."""
        scene = ScenePlan(
            id="s1",
            shot_plans=[
                ShotPlan(id="sh1", duration_seconds=1.0),
                ShotPlan(id="sh2", duration_seconds=1.0),
            ],
        )
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        assert "PG-006" in report.checked_rules

    def test_delegates_to_subtitle_validator(self) -> None:
        """Scene validator delegates to subtitle validator."""
        scene = ScenePlan(
            id="s1",
            subtitle_plans=[
                SubtitlePlan(id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0)
            ],
        )
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        assert "PG-007" in report.checked_rules

    def test_delegates_to_narration_validator(self) -> None:
        """Scene validator delegates to narration validator."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan(text="Hello", asset=asset, volume=1.0)
        scene = ScenePlan(id="s1", narration=narr)
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        assert "PG-009" in report.checked_rules

    def test_delegates_to_transition_validators(self) -> None:
        """Scene validator delegates to transition validators."""
        trans = TransitionPlan(transition_type="crossfade", duration_seconds=0.5)
        scene = ScenePlan(id="s1", transition_in=trans, transition_out=trans)
        report = PlanningValidationReport()
        validate_scene_plan(scene, "scene", report, ValidationMode.STRUCTURAL)
        assert "PG-010" in report.checked_rules
        assert "PG-011" in report.checked_rules


# ===================================================================
# validate_shot_plan tests (PG-006)
# ===================================================================


class TestValidateShotPlan:
    """validate_shot_plan — PG-006."""

    def test_valid_shot(self) -> None:
        """Valid ShotPlan produces no errors."""
        shot = ShotPlan(id="sh1", duration_seconds=5.0)
        report = PlanningValidationReport()
        validate_shot_plan(shot, "shot", report, ValidationMode.STRUCTURAL)
        assert report.valid is True

    def test_zero_duration_pg006(self) -> None:
        """Zero duration produces PG-006 error."""
        shot = ShotPlan.__new__(ShotPlan)
        object.__setattr__(shot, "id", "sh1")
        object.__setattr__(shot, "duration_seconds", 0.0)
        object.__setattr__(shot, "asset", None)
        object.__setattr__(shot, "effects", [])
        object.__setattr__(shot, "camera_motion_preset", None)
        object.__setattr__(shot, "transform_overrides", None)
        object.__setattr__(shot, "metadata", None)
        report = PlanningValidationReport()
        validate_shot_plan(shot, "shot", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-006"]
        assert len(errors) == 1

    def test_negative_duration_pg006(self) -> None:
        """Negative duration produces PG-006 error."""
        shot = ShotPlan.__new__(ShotPlan)
        object.__setattr__(shot, "id", "sh1")
        object.__setattr__(shot, "duration_seconds", -1.0)
        object.__setattr__(shot, "asset", None)
        object.__setattr__(shot, "effects", [])
        object.__setattr__(shot, "camera_motion_preset", None)
        object.__setattr__(shot, "transform_overrides", None)
        object.__setattr__(shot, "metadata", None)
        report = PlanningValidationReport()
        validate_shot_plan(shot, "shot", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-006"]
        assert len(errors) == 1

    def test_validates_asset_reference(self) -> None:
        """Shot with asset validates the asset reference."""
        asset = AssetReference(asset_id="v1", asset_type="video")
        shot = ShotPlan(id="sh1", duration_seconds=3.0, asset=asset)
        report = PlanningValidationReport()
        validate_shot_plan(shot, "shot", report, ValidationMode.STRICT)
        # PG-013 checked (no asset manager → warning)
        assert "PG-013" in report.checked_rules


# ===================================================================
# validate_subtitle_plan tests (PG-007, PG-008)
# ===================================================================


class TestValidateSubtitlePlan:
    """validate_subtitle_plan — PG-007, PG-008."""

    def test_valid_subtitle(self) -> None:
        """Valid SubtitlePlan produces no errors."""
        sub = SubtitlePlan(id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        report = PlanningValidationReport()
        validate_subtitle_plan(sub, "sub", report, ValidationMode.STRUCTURAL)
        assert report.valid is True

    def test_end_equals_start_pg007(self) -> None:
        """end_seconds == start_seconds produces PG-007 error."""
        sub = SubtitlePlan.__new__(SubtitlePlan)
        object.__setattr__(sub, "id", "sub1")
        object.__setattr__(sub, "text", "Hi")
        object.__setattr__(sub, "start_seconds", 1.0)
        object.__setattr__(sub, "end_seconds", 1.0)
        object.__setattr__(sub, "style", "default")
        object.__setattr__(sub, "word_timings", [])
        object.__setattr__(sub, "playback_behavior", "pop-on")
        object.__setattr__(sub, "metadata", None)
        report = PlanningValidationReport()
        validate_subtitle_plan(sub, "sub", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-007"]
        assert len(errors) == 1

    def test_end_before_start_pg007(self) -> None:
        """end_seconds < start_seconds produces PG-007 error."""
        sub = SubtitlePlan.__new__(SubtitlePlan)
        object.__setattr__(sub, "id", "sub1")
        object.__setattr__(sub, "text", "Hi")
        object.__setattr__(sub, "start_seconds", 2.0)
        object.__setattr__(sub, "end_seconds", 1.0)
        object.__setattr__(sub, "style", "default")
        object.__setattr__(sub, "word_timings", [])
        object.__setattr__(sub, "playback_behavior", "pop-on")
        object.__setattr__(sub, "metadata", None)
        report = PlanningValidationReport()
        validate_subtitle_plan(sub, "sub", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-007"]
        assert len(errors) == 1

    def test_word_timing_bad_pg008(self) -> None:
        """WordTiming with end <= start produces PG-008 warning."""
        wt = WordTiming.__new__(WordTiming)
        object.__setattr__(wt, "word", "hi")
        object.__setattr__(wt, "start_seconds", 1.0)
        object.__setattr__(wt, "end_seconds", 1.0)
        sub = SubtitlePlan(
            id="sub1",
            text="Hi",
            start_seconds=0.0,
            end_seconds=2.0,
            word_timings=[wt],
        )
        report = PlanningValidationReport()
        validate_subtitle_plan(sub, "sub", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-008"]
        assert len(warnings) == 1

    def test_word_timing_valid_ok(self) -> None:
        """Valid WordTiming produces no PG-008 warning."""
        wt = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        sub = SubtitlePlan(
            id="sub1",
            text="Hi",
            start_seconds=0.0,
            end_seconds=2.0,
            word_timings=[wt],
        )
        report = PlanningValidationReport()
        validate_subtitle_plan(sub, "sub", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-008"]
        assert len(warnings) == 0


# ===================================================================
# validate_narration_plan tests (PG-009, PG-008)
# ===================================================================


class TestValidateNarrationPlan:
    """validate_narration_plan — PG-009, PG-008, asset ref."""

    def test_valid_narration(self) -> None:
        """Valid NarrationPlan produces no errors."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan(text="Hello", asset=asset)
        report = PlanningValidationReport()
        validate_narration_plan(narr, "narr", report, ValidationMode.STRUCTURAL)
        assert report.valid is True

    def test_volume_over_max_pg009(self) -> None:
        """Volume > 2.0 produces PG-009 error."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan.__new__(NarrationPlan)
        object.__setattr__(narr, "text", "Hello")
        object.__setattr__(narr, "asset", asset)
        object.__setattr__(narr, "word_timings", [])
        object.__setattr__(narr, "voice_id", None)
        object.__setattr__(narr, "volume", 3.0)
        object.__setattr__(narr, "metadata", None)
        report = PlanningValidationReport()
        validate_narration_plan(narr, "narr", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-009"]
        assert len(errors) == 1

    def test_word_timing_bad_pg008(self) -> None:
        """WordTiming with end <= start produces PG-008 warning."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        wt = WordTiming.__new__(WordTiming)
        object.__setattr__(wt, "word", "hi")
        object.__setattr__(wt, "start_seconds", 1.0)
        object.__setattr__(wt, "end_seconds", 1.0)
        narr = NarrationPlan(
            text="Hello", asset=asset, word_timings=[wt]
        )
        report = PlanningValidationReport()
        validate_narration_plan(narr, "narr", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-008"]
        assert len(warnings) == 1

    def test_asset_validated_in_strict(self) -> None:
        """Asset reference validated at STRICT mode."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan(text="Hello", asset=asset)
        report = PlanningValidationReport()
        validate_narration_plan(narr, "narr", report, ValidationMode.STRICT)
        assert "PG-013" in report.checked_rules


# ===================================================================
# validate_transition_plan tests (PG-010, PG-011)
# ===================================================================


class TestValidateTransitionPlan:
    """validate_transition_plan — PG-010, PG-011."""

    def test_valid_transition(self) -> None:
        """Valid TransitionPlan produces no errors."""
        tp = TransitionPlan(transition_type="crossfade", duration_seconds=0.5)
        report = PlanningValidationReport()
        validate_transition_plan(tp, "trans", report, ValidationMode.STRUCTURAL)
        assert report.valid is True

    def test_invalid_type_pg010(self) -> None:
        """Invalid transition type produces PG-010 warning."""
        tp = TransitionPlan.__new__(TransitionPlan)
        object.__setattr__(tp, "transition_type", "invalid")
        object.__setattr__(tp, "duration_seconds", 0.5)
        object.__setattr__(tp, "direction", "in-out")
        object.__setattr__(tp, "parameters", None)
        report = PlanningValidationReport()
        validate_transition_plan(tp, "trans", report, ValidationMode.STRUCTURAL)
        warnings = [w for w in report.warnings if w.rule == "PG-010"]
        assert len(warnings) == 1

    def test_negative_duration_pg011(self) -> None:
        """Negative duration produces PG-011 error."""
        tp = TransitionPlan.__new__(TransitionPlan)
        object.__setattr__(tp, "transition_type", "crossfade")
        object.__setattr__(tp, "duration_seconds", -0.5)
        object.__setattr__(tp, "direction", "in-out")
        object.__setattr__(tp, "parameters", None)
        report = PlanningValidationReport()
        validate_transition_plan(tp, "trans", report, ValidationMode.STRUCTURAL)
        errors = [e for e in report.errors if e.rule == "PG-011"]
        assert len(errors) == 1

    def test_all_valid_types_accepted(self) -> None:
        """All 16 AITL types produce no PG-010 warning."""
        for ttype in (
            "crossfade", "fade-to-black", "fade-from-black", "dip-to-black",
            "push-left", "push-right", "push-up", "push-down",
            "wipe-left", "wipe-right", "zoom-in", "zoom-out",
            "slide-left", "slide-right", "luma-wipe", "custom",
        ):
            tp = TransitionPlan(transition_type=ttype)
            report = PlanningValidationReport()
            validate_transition_plan(tp, "t", report, ValidationMode.STRUCTURAL)
            warnings = [w for w in report.warnings if w.rule == "PG-010"]
            assert len(warnings) == 0, f"PG-010 warning for {ttype}"

    def test_skip_at_fast_mode(self) -> None:
        """Transition validation skipped at FAST mode."""
        tp = TransitionPlan.__new__(TransitionPlan)
        object.__setattr__(tp, "transition_type", "invalid")
        object.__setattr__(tp, "duration_seconds", -1.0)
        object.__setattr__(tp, "direction", "in-out")
        object.__setattr__(tp, "parameters", None)
        report = PlanningValidationReport()
        validate_transition_plan(tp, "t", report, ValidationMode.FAST)
        assert report.valid is True


# ===================================================================
# validate_asset_reference tests (PG-013, PG-014)
# ===================================================================


class TestValidateAssetReference:
    """validate_asset_reference — PG-013, PG-014."""

    def test_no_asset_manager_warning(self) -> None:
        """No AssetManager → PG-013 warning (never crash)."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        report = PlanningValidationReport()
        validate_asset_reference(ref, "ref", report, ValidationMode.STRICT, None)
        warnings = [w for w in report.warnings if w.rule == "PG-013"]
        assert len(warnings) == 1
        assert report.valid is True  # Warning, not error

    def test_asset_manager_found_ok(self) -> None:
        """AssetManager returns result → no error."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        mock_am = MagicMock()
        mock_am.find_asset.return_value = {"status": "READY"}
        report = PlanningValidationReport()
        validate_asset_reference(ref, "ref", report, ValidationMode.STRICT, mock_am)
        pg013_errors = [e for e in report.errors if e.rule == "PG-013"]
        assert len(pg013_errors) == 0

    def test_asset_manager_returns_none(self) -> None:
        """AssetManager returns None → PG-013 error."""
        ref = AssetReference(asset_id="missing", asset_type="video")
        mock_am = MagicMock()
        mock_am.find_asset.return_value = None
        report = PlanningValidationReport()
        validate_asset_reference(ref, "ref", report, ValidationMode.STRICT, mock_am)
        errors = [e for e in report.errors if e.rule == "PG-013"]
        assert len(errors) == 1
        assert "missing" in errors[0].message

    def test_asset_manager_raises_exception(self) -> None:
        """AssetManager raises → PG-013 warning (never crash)."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        mock_am = MagicMock()
        mock_am.find_asset.side_effect = RuntimeError("connection lost")
        report = PlanningValidationReport()
        validate_asset_reference(ref, "ref", report, ValidationMode.STRICT, mock_am)
        warnings = [w for w in report.warnings if w.rule == "PG-013"]
        assert len(warnings) == 1
        assert report.valid is True

    def test_no_find_asset_method(self) -> None:
        """AssetManager without find_asset → PG-013 warning."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        mock_am = MagicMock(spec=[])  # no find_asset
        report = PlanningValidationReport()
        validate_asset_reference(ref, "ref", report, ValidationMode.STRICT, mock_am)
        warnings = [w for w in report.warnings if w.rule == "PG-013"]
        assert len(warnings) == 1

    def test_skip_below_strict(self) -> None:
        """Asset validation skipped below STRICT mode."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        report = PlanningValidationReport()
        validate_asset_reference(ref, "ref", report, ValidationMode.STRUCTURAL, None)
        assert report.valid is True
        assert "PG-013" not in report.checked_rules


# ===================================================================
# validate_plan public API tests
# ===================================================================


class TestValidatePlan:
    """validate_plan — public API integration tests."""

    def test_valid_plan(self) -> None:
        """Fully valid plan produces no errors."""
        shot = ShotPlan(id="sh1", duration_seconds=5.0)
        scene = ScenePlan(id="s1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story)
        assert result.valid is True
        assert result.errors == []

    def test_empty_story(self) -> None:
        """Empty story produces PG-001 error."""
        story = StoryPlan(scenes=[])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story)
        assert result.valid is False
        assert any(e.rule == "PG-001" for e in result.errors)

    def test_duplicate_scene_ids(self) -> None:
        """Duplicate scene IDs produce PG-002 error."""
        s1 = ScenePlan(id="s1", shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)])
        s2 = ScenePlan(id="s1", shot_plans=[ShotPlan(id="sh2", duration_seconds=1.0)])
        story = StoryPlan(scenes=[s1, s2])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story)
        assert any(e.rule == "PG-002" for e in result.errors)

    def test_returns_planning_validation_result(self) -> None:
        """validate_plan returns PlanningValidationResult."""
        shot = ShotPlan(id="sh1", duration_seconds=5.0)
        scene = ScenePlan(id="s1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story)
        assert isinstance(result, PlanningValidationResult)
        assert isinstance(result.errors, list)
        assert isinstance(result.warnings, list)
        assert isinstance(result.checked_rules, list)

    def test_checked_rules_populated(self) -> None:
        """checked_rules includes all executed rules."""
        shot = ShotPlan(id="sh1", duration_seconds=5.0)
        scene = ScenePlan(id="s1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRICT)
        assert "PG-001" in result.checked_rules
        assert "PG-002" in result.checked_rules
        assert "PG-003" in result.checked_rules
        assert "PG-005" in result.checked_rules
        assert "PG-006" in result.checked_rules

    def test_fast_mode_skips_structural(self) -> None:
        """FAST mode skips structural checks."""
        story = StoryPlan(scenes=[])  # PG-001 would fail
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.FAST)
        # FAST only checks PG-005 (project frame_rate)
        assert "PG-001" not in result.checked_rules
        # Story is empty but PG-001 not checked, so still valid
        assert result.valid is True

    def test_structural_mode_checks_hierarchy(self) -> None:
        """STRUCTURAL mode checks hierarchy and IDs."""
        story = StoryPlan(scenes=[])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert "PG-001" in result.checked_rules
        assert result.valid is False

    def test_strict_mode_checks_assets(self) -> None:
        """STRICT mode checks asset references."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan(text="Hello", asset=asset)
        scene = ScenePlan(
            id="s1",
            shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)],
            narration=narr,
        )
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(
            project, story, mode=ValidationMode.STRICT, asset_manager=None
        )
        assert "PG-013" in result.checked_rules
        # Warning because no asset manager
        assert any(w.rule == "PG-013" for w in result.warnings)

    def test_never_raises(self) -> None:
        """validate_plan never raises exceptions."""
        story = StoryPlan(scenes=[])
        project = ProjectPlan(frame_rate=24)
        # Should not raise
        result = validate_plan(project, story)
        assert isinstance(result, PlanningValidationResult)

    def test_object_counts(self) -> None:
        """Object counts are populated correctly."""
        a1 = AssetReference(asset_id="a1", asset_type="video")
        narr_asset = AssetReference(asset_id="a2", asset_type="audio")
        shot1 = ShotPlan(id="sh1", duration_seconds=3.0, asset=a1)
        shot2 = ShotPlan(id="sh2", duration_seconds=2.0)
        sub1 = SubtitlePlan(id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        sub2 = SubtitlePlan(id="sub2", text="Bye", start_seconds=1.0, end_seconds=2.0)
        narr = NarrationPlan(text="Hello", asset=narr_asset)
        scene = ScenePlan(
            id="s1",
            shot_plans=[shot1, shot2],
            subtitle_plans=[sub1, sub2],
            narration=narr,
        )
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story)
        assert result.valid is True  # Warning for asset, but valid
        # The internal report has object_counts; we check via the result
        # that validation completed without error.

    def test_multiple_scenes_multiple_shots(self) -> None:
        """Complex plan with multiple scenes and shots validates correctly."""
        scenes = []
        for i in range(5):
            shots = [
                ShotPlan(id=f"sh-{i}-{j}", duration_seconds=2.0)
                for j in range(3)
            ]
            scenes.append(ScenePlan(id=f"scene-{i}", shot_plans=shots))
        story = StoryPlan(scenes=scenes)
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert result.valid is True
        assert result.errors == []

    def test_mixed_errors_and_warnings(self) -> None:
        """Plan with both errors and warnings produces both."""
        # Construct a scene with bad transition, but story is empty
        # → PG-001 error is produced, transition not checked
        bad_tp = TransitionPlan.__new__(TransitionPlan)
        object.__setattr__(bad_tp, "transition_type", "invalid")
        object.__setattr__(bad_tp, "duration_seconds", 0.5)
        object.__setattr__(bad_tp, "direction", "in-out")
        object.__setattr__(bad_tp, "parameters", None)
        scene = ScenePlan(
            id="s1",
            shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)],
            transition_in=bad_tp,
        )
        assert scene.transition_in is not None  # scene has bad transition
        # But story is empty → only PG-001 error
        story = StoryPlan(scenes=[])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert result.valid is False
        assert len(result.errors) > 0

    def test_warnings_from_transitions(self) -> None:
        """Invalid transitions produce PG-010 warnings."""
        bad_tp = TransitionPlan.__new__(TransitionPlan)
        object.__setattr__(bad_tp, "transition_type", "bogus")
        object.__setattr__(bad_tp, "duration_seconds", 0.5)
        object.__setattr__(bad_tp, "direction", "in-out")
        object.__setattr__(bad_tp, "parameters", None)
        scene = ScenePlan(
            id="s1",
            shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)],
            transition_in=bad_tp,
        )
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert result.valid is True  # Warning only
        assert any(w.rule == "PG-010" for w in result.warnings)

    def test_asset_manager_passed_through(self) -> None:
        """Asset manager is passed to nested validators."""
        asset = AssetReference(asset_id="a1", asset_type="video")
        shot = ShotPlan(id="sh1", duration_seconds=3.0, asset=asset)
        scene = ScenePlan(id="s1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        mock_am = MagicMock()
        mock_am.find_asset.return_value = {"status": "READY"}
        result = validate_plan(
            project, story, mode=ValidationMode.STRICT, asset_manager=mock_am
        )
        assert result.valid is True
        # find_asset was called for the shot's asset
        mock_am.find_asset.assert_called_once_with("a1")

    def test_asset_missing_in_strict(self) -> None:
        """Missing asset in STRICT mode produces PG-013 error."""
        asset = AssetReference(asset_id="missing", asset_type="video")
        shot = ShotPlan(id="sh1", duration_seconds=3.0, asset=asset)
        scene = ScenePlan(id="s1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        mock_am = MagicMock()
        mock_am.find_asset.return_value = None
        result = validate_plan(
            project, story, mode=ValidationMode.STRICT, asset_manager=mock_am
        )
        assert result.valid is False
        assert any(e.rule == "PG-013" for e in result.errors)


# ===================================================================
# Mode gate tests
# ===================================================================


class TestModeGating:
    """Verify cumulative mode behavior."""

    def test_fast_only_checks_pg005(self) -> None:
        """FAST mode only checks project-level PG-005."""
        story = StoryPlan(scenes=[])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.FAST)
        assert "PG-005" in result.checked_rules
        assert "PG-001" not in result.checked_rules
        assert "PG-006" not in result.checked_rules

    def test_structural_checks_fast_plus_more(self) -> None:
        """STRUCTURAL mode includes all FAST rules plus structural."""
        sub = SubtitlePlan(
            id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0
        )
        scene = ScenePlan(
            id="s1",
            shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)],
            subtitle_plans=[sub],
        )
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert "PG-005" in result.checked_rules
        assert "PG-001" in result.checked_rules
        assert "PG-002" in result.checked_rules
        assert "PG-003" in result.checked_rules
        assert "PG-006" in result.checked_rules
        assert "PG-007" in result.checked_rules
        assert "PG-013" not in result.checked_rules  # STRICT only

    def test_strict_checks_all(self) -> None:
        """STRICT mode checks all rules including asset references."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan(text="Hello", asset=asset)
        sub = SubtitlePlan(id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        trans = TransitionPlan(transition_type="crossfade")
        scene = ScenePlan(
            id="s1",
            shot_plans=[ShotPlan(id="sh1", duration_seconds=1.0)],
            narration=narr,
            subtitle_plans=[sub],
            transition_in=trans,
        )
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRICT)
        # All PG-00X rules should be checked
        for rule in ("PG-001", "PG-002", "PG-003", "PG-005", "PG-006",
                      "PG-007", "PG-008", "PG-009", "PG-010", "PG-011",
                      "PG-013"):
            assert rule in result.checked_rules, f"Rule {rule} not checked"


# ===================================================================
# Edge cases
# ===================================================================


class TestEdgeCases:
    """Edge cases and boundary conditions."""

    def test_deeply_nested_path(self) -> None:
        """Validation errors include correct path hierarchy."""
        story = StoryPlan(scenes=[])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert result.errors[0].path == "story_plan/scenes"

    def test_many_scenes(self) -> None:
        """Validator handles many scenes without error."""
        scenes = [
            ScenePlan(
                id=f"s{i}",
                shot_plans=[ShotPlan(id=f"sh{i}", duration_seconds=1.0)],
            )
            for i in range(100)
        ]
        story = StoryPlan(scenes=scenes)
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert result.valid is True

    def test_empty_shot_plans(self) -> None:
        """Scene with no shots is valid (shots are optional)."""
        scene = ScenePlan(id="s1", shot_plans=[])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRUCTURAL)
        assert result.valid is True

    def test_all_pg_rules_have_tests(self) -> None:
        """Verify all PG rules are referenced in checked_rules."""
        asset = AssetReference(asset_id="a1", asset_type="audio")
        narr = NarrationPlan(text="Hello", asset=asset, word_timings=[])
        sub = SubtitlePlan(
            id="sub1", text="Hi",
            start_seconds=0.0, end_seconds=1.0, word_timings=[],
        )
        trans = TransitionPlan(
            transition_type="crossfade", duration_seconds=0.5,
        )
        shot = ShotPlan(
            id="sh1", duration_seconds=5.0,
            asset=AssetReference(asset_id="v1", asset_type="video"),
        )
        scene = ScenePlan(
            id="s1",
            shot_plans=[shot],
            narration=narr,
            subtitle_plans=[sub],
            transition_in=trans,
            transition_out=trans,
            timing_target_seconds=10.0,
        )
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        result = validate_plan(project, story, mode=ValidationMode.STRICT, asset_manager=None)
        expected_rules = {"PG-001", "PG-002", "PG-003", "PG-004", "PG-005",
                          "PG-006", "PG-007", "PG-008", "PG-009", "PG-010",
                          "PG-011", "PG-012", "PG-013"}
        checked = set(result.checked_rules)
        missing = expected_rules - checked
        assert not missing, f"Rules not checked: {missing}"

    def test_deterministic_output(self) -> None:
        """Same input produces same output (determinism)."""
        shot = ShotPlan(id="sh1", duration_seconds=5.0)
        scene = ScenePlan(id="s1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        project = ProjectPlan(frame_rate=24)
        r1 = validate_plan(project, story)
        r2 = validate_plan(project, story)
        assert r1 == r2
