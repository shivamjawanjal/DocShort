"""Comprehensive tests for Timeline Generator output models.

Tests cover:

    - PlanningIssue construction, equality
    - PlanningValidationResult construction, defaults, equality
    - ScenePreview construction, defaults, equality
    - TimelinePreview construction, defaults, equality
    - GenerationReport construction, defaults, equality
    - GenerationResult construction, defaults, equality
    - Immutability of all models
    - Edge cases and error conditions
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from docshort.timeline.models import RationalTime
from docshort.timeline_generator.output_models import (
    GenerationReport,
    GenerationResult,
    PlanningIssue,
    PlanningValidationResult,
    ScenePreview,
    TimelinePreview,
)

# ===================================================================
# PlanningIssue tests
# ===================================================================


class TestPlanningIssueConstruction:
    """PlanningIssue construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with all required fields."""
        issue = PlanningIssue(
            severity="error",
            path="story_plan.scenes",
            message="empty scenes",
            rule="PG-001",
        )
        assert issue.severity == "error"
        assert issue.path == "story_plan.scenes"
        assert issue.message == "empty scenes"
        assert issue.rule == "PG-001"

    def test_frozen_immutability(self) -> None:
        """PlanningIssue must be frozen."""
        issue = PlanningIssue(
            severity="warning", path="p", message="m", rule="R"
        )
        with pytest.raises(AttributeError):
            issue.severity = "error"  # type: ignore[misc]


class TestPlanningIssueEquality:
    """PlanningIssue equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        i1 = PlanningIssue(
            severity="fatal", path="p", message="m", rule="R"
        )
        i2 = PlanningIssue(
            severity="fatal", path="p", message="m", rule="R"
        )
        assert i1 == i2

    def test_not_equal_different_severity(self) -> None:
        """Different severity produces unequal objects."""
        i1 = PlanningIssue(
            severity="fatal", path="p", message="m", rule="R"
        )
        i2 = PlanningIssue(
            severity="warning", path="p", message="m", rule="R"
        )
        assert i1 != i2

    def test_not_equal_different_path(self) -> None:
        """Different path produces unequal objects."""
        i1 = PlanningIssue(
            severity="fatal", path="a", message="m", rule="R"
        )
        i2 = PlanningIssue(
            severity="fatal", path="b", message="m", rule="R"
        )
        assert i1 != i2


# ===================================================================
# PlanningValidationResult tests
# ===================================================================


class TestPlanningValidationResultConstruction:
    """PlanningValidationResult construction and defaults."""

    def test_construct_defaults(self) -> None:
        """Default construction."""
        pvr = PlanningValidationResult()
        assert pvr.valid is True
        assert pvr.errors == []
        assert pvr.warnings == []
        assert pvr.checked_rules == []

    def test_construct_with_errors(self) -> None:
        """Construction with errors."""
        error = PlanningIssue(
            severity="fatal", path="p", message="m", rule="PG-001"
        )
        pvr = PlanningValidationResult(
            valid=False, errors=[error], checked_rules=["PG-001"]
        )
        assert pvr.valid is False
        assert len(pvr.errors) == 1
        assert pvr.checked_rules == ["PG-001"]

    def test_construct_with_warnings(self) -> None:
        """Construction with warnings."""
        warning = PlanningIssue(
            severity="warning", path="p", message="m", rule="PG-008"
        )
        pvr = PlanningValidationResult(
            valid=True, warnings=[warning], checked_rules=["PG-008"]
        )
        assert pvr.valid is True
        assert len(pvr.warnings) == 1

    def test_frozen_immutability(self) -> None:
        """PlanningValidationResult must be frozen."""
        pvr = PlanningValidationResult()
        with pytest.raises(AttributeError):
            pvr.valid = False  # type: ignore[misc]


class TestPlanningValidationResultEquality:
    """PlanningValidationResult equality comparisons."""

    def test_equal_same_defaults(self) -> None:
        """Default values produce equal objects."""
        pvr1 = PlanningValidationResult()
        pvr2 = PlanningValidationResult()
        assert pvr1 == pvr2

    def test_not_equal_different_valid(self) -> None:
        """Different valid flag produces unequal objects."""
        pvr1 = PlanningValidationResult(valid=True)
        pvr2 = PlanningValidationResult(valid=False)
        assert pvr1 != pvr2


# ===================================================================
# ScenePreview tests
# ===================================================================


class TestScenePreviewConstruction:
    """ScenePreview construction and defaults."""

    def test_construct_defaults(self) -> None:
        """Default construction with required fields."""
        rt = RationalTime(value=240, rate=24)
        sp = ScenePreview(scene_id="s1", estimated_duration=rt)
        assert sp.scene_id == "s1"
        assert sp.scene_name == ""
        assert sp.estimated_duration == rt
        assert sp.shot_count == 0
        assert sp.estimated_track_count == 0
        assert sp.estimated_segment_count == 0
        assert sp.has_narration is False
        assert sp.has_subtitles is False
        assert sp.has_transition is False

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        rt = RationalTime(value=480, rate=24)
        sp = ScenePreview(
            scene_id="s1",
            estimated_duration=rt,
            scene_name="Intro",
            shot_count=3,
            estimated_track_count=2,
            estimated_segment_count=6,
            has_narration=True,
            has_subtitles=True,
            has_transition=True,
        )
        assert sp.scene_name == "Intro"
        assert sp.shot_count == 3
        assert sp.has_narration is True

    def test_frozen_immutability(self) -> None:
        """ScenePreview must be frozen."""
        rt = RationalTime(value=240, rate=24)
        sp = ScenePreview(scene_id="s1", estimated_duration=rt)
        with pytest.raises(AttributeError):
            sp.scene_id = "s2"  # type: ignore[misc]


class TestScenePreviewEquality:
    """ScenePreview equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        rt = RationalTime(value=240, rate=24)
        sp1 = ScenePreview(scene_id="s1", estimated_duration=rt)
        sp2 = ScenePreview(scene_id="s1", estimated_duration=rt)
        assert sp1 == sp2

    def test_not_equal_different_id(self) -> None:
        """Different scene_id produces unequal objects."""
        rt = RationalTime(value=240, rate=24)
        sp1 = ScenePreview(scene_id="s1", estimated_duration=rt)
        sp2 = ScenePreview(scene_id="s2", estimated_duration=rt)
        assert sp1 != sp2


# ===================================================================
# TimelinePreview tests
# ===================================================================


class TestTimelinePreviewConstruction:
    """TimelinePreview construction and defaults."""

    def test_construct_defaults(self) -> None:
        """Default construction."""
        rt = RationalTime(value=0, rate=24)
        tp = TimelinePreview(total_duration=rt)
        assert tp.scene_count == 0
        assert tp.total_duration == rt
        assert tp.scenes == []
        assert tp.estimated_track_kinds == frozenset()
        assert tp.estimated_segment_count == 0
        assert tp.validation_status == "valid"
        assert tp.issues == []

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        rt = RationalTime(value=2400, rate=24)
        scene_rt = RationalTime(value=1200, rate=24)
        scene = ScenePreview(scene_id="s1", estimated_duration=scene_rt)
        issue = PlanningIssue(
            severity="warning", path="p", message="m", rule="PG-010"
        )
        tp = TimelinePreview(
            scene_count=2,
            total_duration=rt,
            scenes=[scene],
            estimated_track_kinds=frozenset({"video", "audio"}),
            estimated_segment_count=10,
            validation_status="warnings",
            issues=[issue],
        )
        assert tp.scene_count == 2
        assert len(tp.scenes) == 1
        assert "video" in tp.estimated_track_kinds
        assert tp.validation_status == "warnings"

    def test_frozen_immutability(self) -> None:
        """TimelinePreview must be frozen."""
        rt = RationalTime(value=0, rate=24)
        tp = TimelinePreview(total_duration=rt)
        with pytest.raises(AttributeError):
            tp.scene_count = 5  # type: ignore[misc]


class TestTimelinePreviewEquality:
    """TimelinePreview equality comparisons."""

    def test_equal_same_defaults(self) -> None:
        """Default values produce equal objects."""
        rt = RationalTime(value=0, rate=24)
        tp1 = TimelinePreview(total_duration=rt)
        tp2 = TimelinePreview(total_duration=rt)
        assert tp1 == tp2


# ===================================================================
# GenerationReport tests
# ===================================================================


class TestGenerationReportConstruction:
    """GenerationReport construction and defaults."""

    def test_construct_defaults(self) -> None:
        """Default construction."""
        rt = RationalTime(value=0, rate=24)
        gr = GenerationReport(total_duration=rt)
        assert gr.total_duration == rt
        assert gr.scene_count == 0
        assert gr.segment_count == 0
        assert gr.track_count == 0
        assert gr.segment_type_counts == {}
        assert gr.timing_breakdown_ms == {}
        assert gr.validation_summary == "passed"
        assert gr.warnings == []
        assert gr.statistics == {}

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        rt = RationalTime(value=2400, rate=24)
        gr = GenerationReport(
            total_duration=rt,
            scene_count=3,
            segment_count=15,
            track_count=6,
            segment_type_counts={"VideoClip": 9, "NarrationClip": 3},
            timing_breakdown_ms={"total": 150.0, "validation": 10.0},
            validation_summary="passed_with_warnings",
            warnings=["transition type defaulted"],
            statistics={"segments_per_scene_average": 5.0},
        )
        assert gr.scene_count == 3
        assert gr.segment_count == 15
        assert gr.segment_type_counts["VideoClip"] == 9
        assert gr.validation_summary == "passed_with_warnings"
        assert len(gr.warnings) == 1

    def test_frozen_immutability(self) -> None:
        """GenerationReport must be frozen."""
        rt = RationalTime(value=0, rate=24)
        gr = GenerationReport(total_duration=rt)
        with pytest.raises(AttributeError):
            gr.scene_count = 5  # type: ignore[misc]


class TestGenerationReportEquality:
    """GenerationReport equality comparisons."""

    def test_equal_same_defaults(self) -> None:
        """Default values produce equal objects."""
        rt = RationalTime(value=0, rate=24)
        gr1 = GenerationReport(total_duration=rt)
        gr2 = GenerationReport(total_duration=rt)
        assert gr1 == gr2

    def test_not_equal_different_counts(self) -> None:
        """Different counts produce unequal objects."""
        rt = RationalTime(value=0, rate=24)
        gr1 = GenerationReport(total_duration=rt, scene_count=1)
        gr2 = GenerationReport(total_duration=rt, scene_count=2)
        assert gr1 != gr2


# ===================================================================
# GenerationResult tests
# ===================================================================


class TestGenerationResultConstruction:
    """GenerationResult construction and defaults.

    Note: GenerationResult requires Timeline, GenerationReport, and
    ValidationReport objects which are Timeline Engine types. For
    Milestone 1, we test with mock objects.
    """

    def test_construct_with_mocks(self) -> None:
        """Construction with mock Timeline Engine objects."""
        mock_timeline = MagicMock()
        mock_report = GenerationReport(
            total_duration=RationalTime(value=240, rate=24)
        )
        mock_validation = MagicMock()

        gr = GenerationResult(
            timeline=mock_timeline,
            report=mock_report,
            validation_result=mock_validation,
            generation_id="gen-001",
            duration_ms=150.0,
        )
        assert gr.generation_id == "gen-001"
        assert gr.duration_ms == 150.0
        assert gr.report == mock_report
        assert gr.timeline is mock_timeline
        assert gr.validation_result is mock_validation

    def test_defaults(self) -> None:
        """Default generation_id and duration_ms."""
        mock_timeline = MagicMock()
        mock_report = MagicMock()
        mock_validation = MagicMock()

        gr = GenerationResult(
            timeline=mock_timeline,
            report=mock_report,
            validation_result=mock_validation,
        )
        assert gr.generation_id == ""
        assert gr.duration_ms == 0.0


# ===================================================================
# Cross-model interaction tests
# ===================================================================


class TestModelInteractions:
    """Tests for models used together."""

    def test_planning_issue_in_validation_result(self) -> None:
        """PlanningIssue works inside PlanningValidationResult."""
        error = PlanningIssue(
            severity="fatal", path="p", message="m", rule="PG-001"
        )
        warning = PlanningIssue(
            severity="warning", path="p", message="w", rule="PG-008"
        )
        pvr = PlanningValidationResult(
            valid=False, errors=[error], warnings=[warning]
        )
        assert len(pvr.errors) == 1
        assert len(pvr.warnings) == 1
        assert pvr.errors[0].rule == "PG-001"
        assert pvr.warnings[0].rule == "PG-008"

    def test_planning_issue_in_timeline_preview(self) -> None:
        """PlanningIssue works inside TimelinePreview."""
        issue = PlanningIssue(
            severity="warning", path="p", message="m", rule="PG-010"
        )
        rt = RationalTime(value=0, rate=24)
        tp = TimelinePreview(total_duration=rt, issues=[issue])
        assert len(tp.issues) == 1

    def test_scene_preview_in_timeline_preview(self) -> None:
        """ScenePreview works inside TimelinePreview."""
        scene_rt = RationalTime(value=240, rate=24)
        scene = ScenePreview(scene_id="s1", estimated_duration=scene_rt)
        total_rt = RationalTime(value=240, rate=24)
        tp = TimelinePreview(
            total_duration=total_rt, scenes=[scene], scene_count=1
        )
        assert len(tp.scenes) == 1
        assert tp.scenes[0].scene_id == "s1"

    def test_generation_result_with_report(self) -> None:
        """GenerationResult works with GenerationReport."""
        rt = RationalTime(value=2400, rate=24)
        report = GenerationReport(
            total_duration=rt,
            scene_count=3,
            segment_count=15,
        )
        gr = GenerationResult(
            timeline=MagicMock(),
            report=report,
            validation_result=MagicMock(),
        )
        assert gr.report.scene_count == 3
        assert gr.report.segment_count == 15
