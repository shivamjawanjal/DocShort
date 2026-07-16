"""Comprehensive tests for the GenerationReporter (Milestone 9).

Tests cover:

    - Empty timeline (no scenes)
    - Single scene with tracks and segments
    - Multiple scenes with mixed segment types
    - Scene count accuracy
    - Track count accuracy
    - Segment count accuracy
    - Segment type distribution
    - Total duration computation
    - Validation passed
    - Validation passed with warnings
    - Validation failed
    - Validation skipped (None)
    - Warnings preservation
    - No warnings
    - Metadata preservation (frame_rate in statistics)
    - Deterministic output (same input -> same output)
    - Immutable inputs (no mutation of Timeline, ProjectPlan, ValidationReport)
    - Object identity (new report each call)
    - Invalid parameters (None project_plan, None timeline)
    - Wrong type parameters
    - Exception stage metadata
    - Exception path metadata
    - Public API contract
    - Static method verification
    - No constructor state
    - Edge cases (unicode names, empty tracks)
    - Statistics computation
    - Timing breakdown structure
    - Validation summary values
"""

from __future__ import annotations

import inspect
from unittest.mock import MagicMock

import pytest

from docshort.timeline.models import (
    RationalTime,
    Scene,
    Timeline,
    TimeRange,
    Track,
    VideoClip,
)
from docshort.timeline.validator import ValidationReport
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorError,
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.output_models import GenerationReport
from docshort.timeline_generator.planning_models import (
    ProjectPlan,
)

# ======================================================================
# Helpers
# ======================================================================

_STAGE = "generation_report"


def _make_project_plan(
    frame_rate: int = 24,
) -> ProjectPlan:
    """Create a minimal ProjectPlan for testing."""
    return ProjectPlan(
        frame_rate=frame_rate,
    )


def _make_empty_timeline() -> Timeline:
    """Create an empty Timeline with no scenes."""
    return Timeline(scenes=[])


def _make_rational_time(value: int = 240, rate: int = 24) -> RationalTime:
    """Create a RationalTime."""
    return RationalTime(value=value, rate=rate)


def _make_time_range(
    start_value: int = 0,
    duration_value: int = 120,
    rate: int = 24,
) -> TimeRange:
    """Create a TimeRange."""
    return TimeRange(
        start_time=RationalTime(value=start_value, rate=rate),
        duration=RationalTime(value=duration_value, rate=rate),
    )


def _make_video_clip(
    clip_id: str = "clip-001",
    rate: int = 24,
    start: int = 0,
    duration: int = 120,
) -> VideoClip:
    """Create a VideoClip segment."""
    return VideoClip(
        id=clip_id,
        name=f"clip-{clip_id}",
        asset_id=f"asset-{clip_id}",
        source_range=_make_time_range(0, duration, rate),
        timeline_range=_make_time_range(start, duration, rate),
    )


def _make_track(
    track_id: str = "track-001",
    kind: str = "video",
    segments: list[VideoClip] | None = None,
) -> Track:
    """Create a Track with optional segments."""
    return Track(
        id=track_id,
        kind=kind,
        name=f"track-{track_id}",
        segments=segments or [],
    )


def _make_scene(
    scene_id: str = "scene-001",
    name: str = "Test Scene",
    tracks: list[Track] | None = None,
    duration: RationalTime | None = None,
) -> Scene:
    """Create a Scene with optional tracks."""
    return Scene(
        id=scene_id,
        name=name,
        tracks=tracks or [],
        duration=duration,
    )


def _make_timeline_with_scenes(scenes: list[Scene]) -> Timeline:
    """Create a Timeline with the given scenes."""
    tl = Timeline(scenes=[])
    for scene in scenes:
        tl.add_scene(scene)
    return tl


def _make_validation_report(
    valid: bool = True,
    errors: list | None = None,
    warnings: list | None = None,
) -> ValidationReport:
    """Create a ValidationReport."""
    return ValidationReport(
        valid=valid,
        errors=errors or [],
        warnings=warnings or [],
    )


# ======================================================================
# 1. Empty Timeline Tests
# ======================================================================


class TestEmptyTimeline:
    """Tests for an empty timeline (no scenes)."""

    def test_empty_timeline_returns_report(self) -> None:
        """Empty timeline must produce a valid GenerationReport."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert isinstance(report, GenerationReport)

    def test_empty_timeline_scene_count(self) -> None:
        """Empty timeline must have scene_count = 0."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.scene_count == 0

    def test_empty_timeline_track_count(self) -> None:
        """Empty timeline must have track_count = 0."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.track_count == 0

    def test_empty_timeline_segment_count(self) -> None:
        """Empty timeline must have segment_count = 0."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.segment_count == 0

    def test_empty_timeline_segment_type_counts(self) -> None:
        """Empty timeline must have empty segment_type_counts."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.segment_type_counts == {}

    def test_empty_timeline_duration_is_zero(self) -> None:
        """Empty timeline must have total_duration of zero."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.total_duration.to_seconds() == 0.0


# ======================================================================
# 2. Single Scene Tests
# ======================================================================


class TestSingleScene:
    """Tests for a timeline with one scene."""

    def test_single_scene_count(self) -> None:
        """Single scene must have scene_count = 1."""
        scene = _make_scene(scene_id="s1")
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.scene_count == 1

    def test_single_scene_with_one_track(self) -> None:
        """Single scene with one track must have track_count = 1."""
        clip = _make_video_clip("c1")
        track = _make_track("t1", segments=[clip])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.track_count == 1

    def test_single_scene_with_one_segment(self) -> None:
        """Single scene with one segment must have segment_count = 1."""
        clip = _make_video_clip("c1")
        track = _make_track("t1", segments=[clip])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.segment_count == 1

    def test_single_scene_segment_type_count(self) -> None:
        """Single scene segment type must be correctly counted."""
        clip = _make_video_clip("c1")
        track = _make_track("t1", segments=[clip])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.segment_type_counts == {"VideoClip": 1}


# ======================================================================
# 3. Multiple Scenes Tests
# ======================================================================


class TestMultipleScenes:
    """Tests for timelines with multiple scenes."""

    def test_three_scenes_count(self) -> None:
        """Three scenes must have scene_count = 3."""
        scenes = [_make_scene(f"s{i}") for i in range(3)]
        timeline = _make_timeline_with_scenes(scenes)
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.scene_count == 3

    def test_multiple_scenes_track_count(self) -> None:
        """Multiple scenes with tracks must sum correctly."""
        scene1 = _make_scene("s1", tracks=[_make_track("t1"), _make_track("t2")])
        scene2 = _make_scene("s2", tracks=[_make_track("t3")])
        timeline = _make_timeline_with_scenes([scene1, scene2])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.track_count == 3

    def test_multiple_scenes_segment_count(self) -> None:
        """Multiple scenes with segments must sum correctly."""
        clip1 = _make_video_clip("c1")
        clip2 = _make_video_clip("c2")
        clip3 = _make_video_clip("c3")
        track1 = _make_track("t1", segments=[clip1, clip2])
        track2 = _make_track("t2", segments=[clip3])
        scene1 = _make_scene("s1", tracks=[track1])
        scene2 = _make_scene("s2", tracks=[track2])
        timeline = _make_timeline_with_scenes([scene1, scene2])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.segment_count == 3

    def test_multiple_scenes_segment_type_distribution(self) -> None:
        """Multiple segment types must be aggregated correctly."""
        clip1 = _make_video_clip("c1")
        clip2 = _make_video_clip("c2")
        clip3 = _make_video_clip("c3")
        clip4 = _make_video_clip("c4")
        # Scene 1: 2 VideoClips
        track1 = _make_track("t1", segments=[clip1, clip2])
        scene1 = _make_scene("s1", tracks=[track1])
        # Scene 2: 2 VideoClips
        track2 = _make_track("t2", segments=[clip3, clip4])
        scene2 = _make_scene("s2", tracks=[track2])
        timeline = _make_timeline_with_scenes([scene1, scene2])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.segment_type_counts == {"VideoClip": 4}


# ======================================================================
# 4. Validation Tests
# ======================================================================


class TestValidation:
    """Tests for validation status handling."""

    def test_validation_passed(self) -> None:
        """Valid report with no warnings must produce 'passed'."""
        vr = _make_validation_report(valid=True, warnings=[])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=vr,
        )
        assert report.validation_summary == "passed"

    def test_validation_passed_with_warnings(self) -> None:
        """Valid report with warnings must produce 'passed_with_warnings'."""
        vr = _make_validation_report(
            valid=True,
            warnings=[MagicMock()],
        )
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=vr,
        )
        assert report.validation_summary == "passed_with_warnings"

    def test_validation_failed(self) -> None:
        """Invalid report must produce 'failed'."""
        vr = _make_validation_report(valid=False, errors=[MagicMock()])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=vr,
        )
        assert report.validation_summary == "failed"

    def test_validation_skipped_none(self) -> None:
        """None validation_result must produce 'skipped'."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.validation_summary == "skipped"


# ======================================================================
# 5. Warnings Tests
# ======================================================================


class TestWarnings:
    """Tests for warning preservation."""

    def test_no_warnings(self) -> None:
        """No warnings must produce empty list."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.warnings == []

    def test_single_warning(self) -> None:
        """Single warning must be preserved."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
            warnings=["Warning 1"],
        )
        assert report.warnings == ["Warning 1"]

    def test_multiple_warnings(self) -> None:
        """Multiple warnings must all be preserved in order."""
        warnings = ["Warning 1", "Warning 2", "Warning 3"]
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
            warnings=warnings,
        )
        assert report.warnings == warnings

    def test_warnings_are_copied(self) -> None:
        """Warning list must be a copy, not the original reference."""
        warnings = ["Warning 1"]
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
            warnings=warnings,
        )
        assert report.warnings is not warnings

    def test_warnings_mutation_does_not_leak(self) -> None:
        """Mutating the report warnings must not affect the original list."""
        warnings = ["Warning 1"]
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
            warnings=warnings,
        )
        report.warnings.append("Warning 2")
        assert "Warning 2" not in warnings


# ======================================================================
# 6. Duration Tests
# ======================================================================


class TestDuration:
    """Tests for total duration computation."""

    def test_empty_timeline_duration(self) -> None:
        """Empty timeline must have zero duration."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.total_duration == RationalTime(value=0, rate=24)

    def test_scene_with_duration(self) -> None:
        """Scene with explicit duration must be reflected."""
        dur = RationalTime(value=120, rate=24)
        scene = _make_scene("s1", duration=dur)
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.total_duration == dur


# ======================================================================
# 7. Frame Rate Tests
# ======================================================================


class TestFrameRate:
    """Tests for frame_rate in statistics."""

    def test_frame_rate_24(self) -> None:
        """Frame rate 24 must appear in statistics."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(frame_rate=24),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.statistics["frame_rate"] == 24

    def test_frame_rate_30(self) -> None:
        """Frame rate 30 must appear in statistics."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(frame_rate=30),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.statistics["frame_rate"] == 30

    def test_frame_rate_60(self) -> None:
        """Frame rate 60 must appear in statistics."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(frame_rate=60),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.statistics["frame_rate"] == 60


# ======================================================================
# 8. Statistics Tests
# ======================================================================


class TestStatistics:
    """Tests for computed statistics."""

    def test_statistics_has_required_keys(self) -> None:
        """Statistics must contain all required keys."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        expected_keys = {
            "frame_rate",
            "segments_per_scene_average",
            "tracks_per_scene_average",
            "segments_per_track_average",
            "non_gap_segment_count",
            "gap_count",
            "unique_segment_types",
        }
        assert expected_keys.issubset(report.statistics.keys())

    def test_segments_per_scene_average_zero(self) -> None:
        """Zero scenes must produce 0.0 average."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.statistics["segments_per_scene_average"] == 0.0

    def test_segments_per_scene_average_computed(self) -> None:
        """Average must be computed correctly."""
        clip = _make_video_clip("c1")
        track = _make_track("t1", segments=[clip])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.statistics["segments_per_scene_average"] == 1.0

    def test_tracks_per_scene_average_zero(self) -> None:
        """Zero scenes must produce 0.0 tracks average."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.statistics["tracks_per_scene_average"] == 0.0

    def test_tracks_per_scene_average_computed(self) -> None:
        """Tracks per scene average must be computed correctly."""
        scene = _make_scene("s1", tracks=[_make_track("t1"), _make_track("t2")])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.statistics["tracks_per_scene_average"] == 2.0

    def test_segments_per_track_average_zero(self) -> None:
        """Zero tracks must produce 0.0 segments per track average."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert report.statistics["segments_per_track_average"] == 0.0

    def test_gap_count_zero(self) -> None:
        """No Gap segments must produce gap_count = 0."""
        clip = _make_video_clip("c1")
        track = _make_track("t1", segments=[clip])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.statistics["gap_count"] == 0

    def test_non_gap_segment_count(self) -> None:
        """Non-gap segment count must equal total minus gaps."""
        clip = _make_video_clip("c1")
        track = _make_track("t1", segments=[clip])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.statistics["non_gap_segment_count"] == 1

    def test_unique_segment_types(self) -> None:
        """Unique segment type count must be correct."""
        clip = _make_video_clip("c1")
        clip2 = _make_video_clip("c2")
        track = _make_track("t1", segments=[clip, clip2])
        scene = _make_scene("s1", tracks=[track])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.statistics["unique_segment_types"] == 1


# ======================================================================
# 9. Timing Breakdown Tests
# ======================================================================


class TestTimingBreakdown:
    """Tests for timing_breakdown_ms structure."""

    def test_timing_breakdown_has_all_keys(self) -> None:
        """Timing breakdown must contain all required phase keys."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        expected_keys = {
            "validation",
            "scene_assembly",
            "track_allocation",
            "segment_generation",
            "timing_calculation",
            "transition_insertion",
            "timeline_validation",
            "total",
        }
        assert expected_keys.issubset(report.timing_breakdown_ms.keys())

    def test_timing_breakdown_values_are_zero(self) -> None:
        """All timing breakdown values must be 0.0."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        for value in report.timing_breakdown_ms.values():
            assert value == 0.0


# ======================================================================
# 10. Determinism Tests
# ======================================================================


class TestDeterminism:
    """Tests for deterministic output."""

    def test_same_input_same_output(self) -> None:
        """Two calls with same input must produce identical reports."""
        plan = _make_project_plan()
        timeline = _make_empty_timeline()
        vr = _make_validation_report()
        report1 = GenerationReporter.create_report(
            project_plan=plan,
            timeline=timeline,
            validation_result=vr,
            warnings=["w1"],
        )
        report2 = GenerationReporter.create_report(
            project_plan=plan,
            timeline=timeline,
            validation_result=vr,
            warnings=["w1"],
        )
        assert report1.scene_count == report2.scene_count
        assert report1.track_count == report2.track_count
        assert report1.segment_count == report2.segment_count
        assert report1.total_duration == report2.total_duration
        assert report1.segment_type_counts == report2.segment_type_counts
        assert report1.validation_summary == report2.validation_summary
        assert report1.warnings == report2.warnings
        assert report1.statistics == report2.statistics

    def test_deterministic_over_10_runs(self) -> None:
        """10 runs with same input must produce identical reports."""
        plan = _make_project_plan()
        scene = _make_scene("s1", tracks=[_make_track("t1", segments=[_make_video_clip("c1")])])
        timeline = _make_timeline_with_scenes([scene])
        vr = _make_validation_report(valid=True, warnings=[MagicMock()])
        reports = [
            GenerationReporter.create_report(
                project_plan=plan,
                timeline=timeline,
                validation_result=vr,
                warnings=["w1"],
            )
            for _ in range(10)
        ]
        first = reports[0]
        for r in reports[1:]:
            assert r.scene_count == first.scene_count
            assert r.segment_count == first.segment_count
            assert r.validation_summary == first.validation_summary


# ======================================================================
# 11. Immutability Tests
# ======================================================================


class TestImmutability:
    """Tests that input objects are never mutated."""

    def test_timeline_not_mutated(self) -> None:
        """Timeline must not be mutated by create_report."""
        scene = _make_scene("s1", tracks=[_make_track("t1", segments=[_make_video_clip("c1")])])
        timeline = _make_timeline_with_scenes([scene])
        original_scene_count = len(timeline.scenes)
        original_scene_id = timeline.scenes[0].id
        GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert len(timeline.scenes) == original_scene_count
        assert timeline.scenes[0].id == original_scene_id

    def test_project_plan_not_mutated(self) -> None:
        """ProjectPlan must not be mutated by create_report."""
        plan = _make_project_plan(frame_rate=30)
        GenerationReporter.create_report(
            project_plan=plan,
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert plan.frame_rate == 30

    def test_validation_report_not_mutated(self) -> None:
        """ValidationReport must not be mutated by create_report."""
        vr = _make_validation_report(valid=True)
        original_valid = vr.valid
        GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=vr,
        )
        assert vr.valid == original_valid


# ======================================================================
# 12. Object Identity Tests
# ======================================================================


class TestObjectIdentity:
    """Tests that each call produces a new report instance."""

    def test_separate_instances(self) -> None:
        """Each create_report call must return a new GenerationReport."""
        plan = _make_project_plan()
        timeline = _make_empty_timeline()
        report1 = GenerationReporter.create_report(
            project_plan=plan,
            timeline=timeline,
            validation_result=None,
        )
        report2 = GenerationReporter.create_report(
            project_plan=plan,
            timeline=timeline,
            validation_result=None,
        )
        assert report1 is not report2


# ======================================================================
# 13. Invalid Parameters Tests
# ======================================================================


class TestInvalidParameters:
    """Tests for invalid parameter handling."""

    def test_none_project_plan_raises(self) -> None:
        """None project_plan must raise PlanningError."""
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="project_plan must be a non-None ProjectPlan instance",
        ):
            GenerationReporter.create_report(
                project_plan=None,  # type: ignore[arg-type]
                timeline=_make_empty_timeline(),
                validation_result=None,
            )

    def test_none_timeline_raises(self) -> None:
        """None timeline must raise PlanningError."""
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="timeline must be a non-None Timeline instance",
        ):
            GenerationReporter.create_report(
                project_plan=_make_project_plan(),
                timeline=None,  # type: ignore[arg-type]
                validation_result=None,
            )

    def test_wrong_type_project_plan_raises(self) -> None:
        """Wrong type for project_plan must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            GenerationReporter.create_report(
                project_plan="not a plan",  # type: ignore[arg-type]
                timeline=_make_empty_timeline(),
                validation_result=None,
            )

    def test_wrong_type_timeline_raises(self) -> None:
        """Wrong type for timeline must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            GenerationReporter.create_report(
                project_plan=_make_project_plan(),
                timeline="not a timeline",  # type: ignore[arg-type]
                validation_result=None,
            )

    def test_dict_project_plan_raises(self) -> None:
        """Dict for project_plan must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            GenerationReporter.create_report(
                project_plan={"id": "x"},  # type: ignore[arg-type]
                timeline=_make_empty_timeline(),
                validation_result=None,
            )

    def test_dict_timeline_raises(self) -> None:
        """Dict for timeline must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            GenerationReporter.create_report(
                project_plan=_make_project_plan(),
                timeline={"scenes": []},  # type: ignore[arg-type]
                validation_result=None,
            )

    def test_exception_has_stage(self) -> None:
        """PlanningError must include stage='generation_report'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            GenerationReporter.create_report(
                project_plan=None,  # type: ignore[arg-type]
                timeline=_make_empty_timeline(),
                validation_result=None,
            )
        assert exc_info.value.stage == _STAGE

    def test_exception_has_path(self) -> None:
        """PlanningError must include path metadata."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            GenerationReporter.create_report(
                project_plan=None,  # type: ignore[arg-type]
                timeline=_make_empty_timeline(),
                validation_result=None,
            )
        assert exc_info.value.path == "generation_reporter.create_report"


# ======================================================================
# 14. Public API Contract Tests
# ======================================================================


class TestPublicAPI:
    """Tests for public API contract."""

    def test_create_report_method_exists(self) -> None:
        """GenerationReporter must have create_report method."""
        assert hasattr(GenerationReporter, "create_report")
        assert callable(GenerationReporter.create_report)

    def test_create_report_is_static_method(self) -> None:
        """create_report() must be a static method."""
        assert isinstance(
            inspect.getattr_static(GenerationReporter, "create_report"),
            staticmethod,
        )

    def test_create_report_signature(self) -> None:
        """create_report() must accept the specified keyword arguments."""
        sig = inspect.signature(GenerationReporter.create_report)
        params = list(sig.parameters.keys())
        assert "project_plan" in params
        assert "timeline" in params
        assert "validation_result" in params
        assert "warnings" in params

    def test_create_report_return_annotation(self) -> None:
        """create_report() must return GenerationReport."""
        sig = inspect.signature(GenerationReporter.create_report)
        assert sig.return_annotation == "GenerationReport"

    def test_create_report_docstring(self) -> None:
        """create_report() must have a docstring."""
        assert GenerationReporter.create_report.__doc__ is not None

    def test_class_docstring(self) -> None:
        """GenerationReporter must have a class docstring."""
        assert GenerationReporter.__doc__ is not None

    def test_class_is_importable(self) -> None:
        """GenerationReporter must be importable from the package."""
        from docshort.timeline_generator import GenerationReporter as ImportedReporter
        assert ImportedReporter is GenerationReporter


# ======================================================================
# 15. No Constructor State Tests
# ======================================================================


class TestNoConstructorState:
    """Tests for stateless design."""

    def test_no_constructor_params(self) -> None:
        """GenerationReporter must have no user-defined constructor parameters."""
        sig = inspect.signature(GenerationReporter.__init__)
        user_params = [
            p for p in sig.parameters
            if p not in ("self", "args", "kwargs")
        ]
        assert user_params == []

    def test_no_instance_attributes(self) -> None:
        """GenerationReporter must have no instance attributes."""
        reporter = GenerationReporter()
        assert not hasattr(reporter, "_config")
        assert not hasattr(reporter, "_cache")
        assert not hasattr(reporter, "_state")


# ======================================================================
# 16. Exception Hierarchy Tests
# ======================================================================


class TestExceptionHierarchy:
    """Tests for exception type correctness."""

    def test_planning_error_is_timeline_generator_error(self) -> None:
        """TimelineGeneratorPlanningError must be a TGE subtype."""
        assert issubclass(TimelineGeneratorPlanningError, TimelineGeneratorError)

    def test_internal_error_is_timeline_generator_error(self) -> None:
        """TimelineGeneratorInternalError must be a TGE subtype."""
        assert issubclass(TimelineGeneratorInternalError, TimelineGeneratorError)

    def test_planning_error_catchable_as_project_error(self) -> None:
        """TimelineGeneratorPlanningError must be catchable as ProjectError."""
        from docshort.project.exceptions import ProjectError
        assert issubclass(TimelineGeneratorPlanningError, ProjectError)


# ======================================================================
# 17. Report Structure Tests
# ======================================================================


class TestReportStructure:
    """Tests for GenerationReport field structure."""

    def test_report_has_total_duration(self) -> None:
        """GenerationReport must have total_duration field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "total_duration")

    def test_report_has_scene_count(self) -> None:
        """GenerationReport must have scene_count field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "scene_count")

    def test_report_has_segment_count(self) -> None:
        """GenerationReport must have segment_count field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "segment_count")

    def test_report_has_track_count(self) -> None:
        """GenerationReport must have track_count field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "track_count")

    def test_report_has_segment_type_counts(self) -> None:
        """GenerationReport must have segment_type_counts field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "segment_type_counts")

    def test_report_has_timing_breakdown_ms(self) -> None:
        """GenerationReport must have timing_breakdown_ms field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "timing_breakdown_ms")

    def test_report_has_validation_summary(self) -> None:
        """GenerationReport must have validation_summary field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "validation_summary")

    def test_report_has_warnings(self) -> None:
        """GenerationReport must have warnings field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "warnings")

    def test_report_has_statistics(self) -> None:
        """GenerationReport must have statistics field."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
        )
        assert hasattr(report, "statistics")


# ======================================================================
# 18. Edge Case Tests
# ======================================================================


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_scene_with_empty_tracks(self) -> None:
        """Scene with empty tracks list must be handled."""
        scene = _make_scene("s1", tracks=[])
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.scene_count == 1
        assert report.track_count == 0
        assert report.segment_count == 0

    def test_scene_with_multiple_tracks_multiple_segments(self) -> None:
        """Scene with many tracks and segments must count correctly."""
        clips = [_make_video_clip(f"c{i}") for i in range(5)]
        tracks = [_make_track(f"t{i}", segments=[clips[i]]) for i in range(5)]
        scene = _make_scene("s1", tracks=tracks)
        timeline = _make_timeline_with_scenes([scene])
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.scene_count == 1
        assert report.track_count == 5
        assert report.segment_count == 5
        assert report.segment_type_counts == {"VideoClip": 5}

    def test_many_scenes_performance(self) -> None:
        """100 scenes must be handled correctly."""
        scenes = []
        for i in range(100):
            clip = _make_video_clip(f"c{i}")
            track = _make_track(f"t{i}", segments=[clip])
            scenes.append(_make_scene(f"s{i}", tracks=[track]))
        timeline = _make_timeline_with_scenes(scenes)
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=timeline,
            validation_result=None,
        )
        assert report.scene_count == 100
        assert report.track_count == 100
        assert report.segment_count == 100

    def test_unicode_in_warnings(self) -> None:
        """Unicode warnings must be preserved."""
        warnings = ["Überblick Warnung", "日本語の警告"]
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
            warnings=warnings,
        )
        assert report.warnings == warnings

    def test_empty_warnings_list(self) -> None:
        """Explicitly empty warnings list must produce empty list."""
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=None,
            warnings=[],
        )
        assert report.warnings == []


# ======================================================================
# 19. Module-Level Tests
# ======================================================================


class TestModuleLevel:
    """Tests for module-level properties."""

    def test_module_has_docstring(self) -> None:
        """generation_reporter module must have a docstring."""
        import docshort.timeline_generator.generation_reporter as mod
        assert mod.__doc__ is not None

    def test_module_has_all(self) -> None:
        """generation_reporter module must define __all__."""
        import docshort.timeline_generator.generation_reporter as mod
        assert hasattr(mod, "__all__")
        assert "GenerationReporter" in mod.__all__


# ======================================================================
# 20. Complex Scenario Tests
# ======================================================================


class TestComplexScenarios:
    """Tests for realistic multi-component scenarios."""

    def test_full_scenario_with_validation_and_warnings(self) -> None:
        """Full scenario with scenes, tracks, segments, validation, and warnings."""
        clip1 = _make_video_clip("c1")
        clip2 = _make_video_clip("c2")
        clip3 = _make_video_clip("c3")
        track1 = _make_track("t1", segments=[clip1, clip2])
        track2 = _make_track("t2", segments=[clip3])
        scene1 = _make_scene("s1", name="Scene One", tracks=[track1])
        scene2 = _make_scene("s2", name="Scene Two", tracks=[track2])
        timeline = _make_timeline_with_scenes([scene1, scene2])

        vr = _make_validation_report(valid=True, warnings=[MagicMock()])
        warnings = ["Segment timing adjusted", "Default transition applied"]

        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(frame_rate=30),
            timeline=timeline,
            validation_result=vr,
            warnings=warnings,
        )

        assert report.scene_count == 2
        assert report.track_count == 2
        assert report.segment_count == 3
        assert report.segment_type_counts == {"VideoClip": 3}
        assert report.validation_summary == "passed_with_warnings"
        assert report.warnings == warnings
        assert report.statistics["frame_rate"] == 30
        assert report.statistics["segments_per_scene_average"] == 1.5
        assert report.statistics["unique_segment_types"] == 1

    def test_failed_validation_scenario(self) -> None:
        """Scenario with failed validation must reflect in report."""
        vr = _make_validation_report(
            valid=False,
            errors=[MagicMock()],
            warnings=[MagicMock()],
        )
        report = GenerationReporter.create_report(
            project_plan=_make_project_plan(),
            timeline=_make_empty_timeline(),
            validation_result=vr,
            warnings=["Pre-existing warning"],
        )
        assert report.validation_summary == "failed"
        assert report.warnings == ["Pre-existing warning"]
