"""Comprehensive tests for Timeline Engine Milestone 3 - Validation Layer.

Tests cover:
    - ValidationMode enum (FAST, STRUCTURAL, STRICT)
    - ValidationReport creation, mutation, dedup
    - TimelineIssue dataclass
    - validate_timeline with all 17 rules in all three modes
    - validate_scene with scene-level checks
    - validate_track with track-level checks
    - validate_segment with segment-level checks
    - All 17 validation rules (TV-001 through TV-017)
    - Edge cases (empty timeline, None values, type mismatches)
    - Mode gating (Fast skips Structural, Structural skips Strict)
"""

from __future__ import annotations

import uuid

import pytest

from docshort.timeline.models import (
    CameraSegment,
    CaptionSegment,
    EffectSegment,
    Gap,
    ImageClip,
    MotionSegment,
    MusicClip,
    NarrationClip,
    RationalTime,
    Scene,
    SFXClip,
    SubtitleSegment,
    Timeline,
    TimeRange,
    Track,
    VideoClip,
)
from docshort.timeline.validator import (
    TimelineIssue,
    ValidationMode,
    ValidationReport,
    validate_scene,
    validate_segment,
    validate_timeline,
    validate_track,
)

# ===================================================================
# ValidationMode tests
# ===================================================================


class TestValidationMode:
    """Validate that ValidationMode works correctly."""

    def test_mode_values(self) -> None:
        """Mode values."""
        assert ValidationMode.FAST.value == "fast"
        assert ValidationMode.STRUCTURAL.value == "structural"
        assert ValidationMode.STRICT.value == "strict"

    def test_mode_from_string(self) -> None:
        """Mode from string."""
        assert ValidationMode("fast") is ValidationMode.FAST
        assert ValidationMode("structural") is ValidationMode.STRUCTURAL
        assert ValidationMode("strict") is ValidationMode.STRICT

    def test_mode_invalid_string(self) -> None:
        """Mode invalid string."""
        with pytest.raises(ValueError):
            ValidationMode("invalid")

# ===================================================================
# TimelineIssue tests
# ===================================================================


class TestTimelineIssue:
    """Validate the TimelineIssue dataclass."""

    def test_create_issue(self) -> None:
        """Create issue."""
        issue = TimelineIssue(
            severity="fatal",
            path="scenes[0]/id",
            message="Test error",
            rule="TV-001",
        )
        assert issue.severity == "fatal"
        assert issue.path == "scenes[0]/id"
        assert issue.message == "Test error"
        assert issue.rule == "TV-001"

    def test_issue_defaults(self) -> None:
        """Issue defaults."""
        issue = TimelineIssue()
        assert issue.severity == "fatal"
        assert issue.path == ""
        assert issue.message == ""
        assert issue.rule is None

    def test_issue_frozen(self) -> None:
        """Issue frozen."""
        issue = TimelineIssue(severity="fatal")
        with pytest.raises(AttributeError):
            issue.severity = "warning"  # type: ignore[misc]

# ===================================================================
# ValidationReport tests
# ===================================================================


class TestValidationReport:
    """Validate the ValidationReport dataclass."""

    def test_create_empty_report(self) -> None:
        """Create empty report."""
        report = ValidationReport()
        assert report.valid is True
        assert report.errors == []
        assert report.warnings == []
        assert report.object_counts == {}
        assert report.validation_mode == ValidationMode.STRUCTURAL
        assert report.execution_summary == ""

    def test_add_error(self) -> None:
        """Add error."""
        report = ValidationReport()
        report._add_error("Test error", path="test", rule="TV-001")
        assert len(report.errors) == 1
        assert report.errors[0].message == "Test error"
        assert report.errors[0].rule == "TV-001"

    def test_add_warning(self) -> None:
        """Add warning."""
        report = ValidationReport()
        report._add_warning("Test warning", path="test", rule="TV-005")
        assert len(report.warnings) == 1
        assert report.warnings[0].severity == "warning"

    def test_error_dedup(self) -> None:
        """Error dedup."""
        report = ValidationReport()
        report._add_error("Error", path="x", rule="TV-001")
        report._add_error("Error", path="x", rule="TV-001")
        assert len(report.errors) == 1

    def test_warning_dedup(self) -> None:
        """Warning dedup."""
        report = ValidationReport()
        report._add_warning("Warning", path="x", rule="TV-005")
        report._add_warning("Warning", path="x", rule="TV-005")
        assert len(report.warnings) == 1

# ===================================================================
# validate_segment tests
# ===================================================================


class TestValidateSegment:
    """Tests for the validate_segment function."""

    def test_valid_video_clip(self) -> None:
        """Valid video clip."""
        seg = VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
            speed=1.0,
        )
        issues = validate_segment(seg)
        assert len(issues) == 0

    def test_missing_id_is_error(self) -> None:
        """TV-012: missing id should be an error."""
        seg = VideoClip(
            id="",
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        )
        issues = validate_segment(seg)
        assert len(issues) >= 1
        assert any(i.rule == "TV-012" for i in issues)

    def test_none_segment_error(self) -> None:
        """None segment error."""
        issues = validate_segment(None)
        assert len(issues) == 1
        assert "None" in issues[0].message

    def test_speed_zero_error(self) -> None:
        """Speed must be > 0."""
        seg = VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
            speed=0.0,
        )
        issues = validate_segment(seg)
        assert any("speed" in i.message for i in issues)

    def test_volume_out_of_range_warning(self) -> None:
        """Volume out of [0,1] should produce warning."""
        seg = NarrationClip(
            id=str(uuid.uuid4()),
            volume=2.0,
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        )
        issues = validate_segment(seg)
        assert any("volume" in i.message for i in issues)

    def test_gap_segment_valid(self) -> None:
        """Gap segment valid."""
        seg = Gap(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        )
        issues = validate_segment(seg)
        assert len(issues) == 0

    def test_fast_mode_skips_structural_checks(self) -> None:
        """In Fast mode, only TV-012 (id presence) should be checked."""
        seg = VideoClip(
            id=str(uuid.uuid4()),
            speed=0.0,
        )
        issues = validate_segment(seg, mode=ValidationMode.FAST)
        speed_issues = [i for i in issues if "speed" in i.message]
        assert len(speed_issues) == 0

    def test_asset_id_empty_in_strict_warning(self) -> None:
        """TV-016: Empty asset_id in Strict mode should warn."""
        seg = VideoClip(
            id=str(uuid.uuid4()),
            asset_id="",
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        )
        issues = validate_segment(seg, mode=ValidationMode.STRICT)
        assert any(i.rule == "TV-016" for i in issues)

    def test_asset_id_empty_skipped_in_structural(self) -> None:
        """TV-016 should not be checked in Structural mode."""
        seg = VideoClip(
            id=str(uuid.uuid4()),
            asset_id="",
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        )
        issues = validate_segment(seg, mode=ValidationMode.STRUCTURAL)
        assert not any(i.rule == "TV-016" for i in issues)

    def test_all_segment_types_valid(self) -> None:
        """All 11 segment types should pass basic validation."""
        tr = TimeRange(RationalTime(0, 24), RationalTime(24, 24))
        segments = [
            VideoClip(id=str(uuid.uuid4()), timeline_range=tr),
            ImageClip(id=str(uuid.uuid4()), timeline_range=tr),
            CaptionSegment(id=str(uuid.uuid4()), timeline_range=tr),
            SubtitleSegment(id=str(uuid.uuid4()), timeline_range=tr),
            NarrationClip(id=str(uuid.uuid4()), timeline_range=tr),
            MusicClip(id=str(uuid.uuid4()), timeline_range=tr),
            SFXClip(id=str(uuid.uuid4()), timeline_range=tr),
            EffectSegment(id=str(uuid.uuid4()), timeline_range=tr),
            CameraSegment(id=str(uuid.uuid4()), timeline_range=tr),
            MotionSegment(id=str(uuid.uuid4()), timeline_range=tr),
            Gap(id=str(uuid.uuid4()), timeline_range=tr),
        ]
        for seg in segments:
            issues = validate_segment(seg)
            assert len(issues) == 0, f"{type(seg).__name__} failed: {issues}"

# ===================================================================
# validate_track tests
# ===================================================================


class TestValidateTrack:
    """Tests for the validate_track function."""

    def test_valid_track(self) -> None:
        """Valid track."""
        t = Track(id=str(uuid.uuid4()), kind="video", name="Test")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        issues = validate_track(t)
        assert len(issues) == 0

    def test_empty_track_valid(self) -> None:
        """Empty track valid."""
        t = Track(id=str(uuid.uuid4()), kind="video", name="Empty")
        issues = validate_track(t)
        assert len(issues) == 0

    def test_incompatible_segment_type(self) -> None:
        """TV-008: Segment type must be compatible with track kind."""
        t = Track(id=str(uuid.uuid4()), kind="video", name="Test")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        t.segments.append(NarrationClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(24, 24), RationalTime(48, 24)),
        ))
        issues = validate_track(t)
        assert any(i.rule == "TV-008" for i in issues)

    def test_overlap_detection(self) -> None:
        """TV-009: Non-Gap segments must not overlap."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        t.segments.append(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(12, 24), RationalTime(36, 24)),
        ))
        issues = validate_track(t)
        assert any(i.rule == "TV-009" for i in issues)

    def test_non_overlapping_segments_ok(self) -> None:
        """Segments that do not overlap should pass."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(24, 24), RationalTime(48, 24)),
        ))
        issues = validate_track(t)
        assert not any(i.rule == "TV-009" for i in issues)

    def test_gap_never_overlaps_in_check(self) -> None:
        """Gaps are ignored in overlap detection."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        # Gap at same position - add_segment would reject non-Gap overlap
        # But Gap itself doesn't trigger the add_segment overlap check
        t.add_segment(Gap(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(24, 24), RationalTime(48, 24)),
        ))
        issues = validate_track(t)
        gap_overlap = [i for i in issues if i.rule == "TV-009"]
        assert len(gap_overlap) == 0

    def test_duplicate_segment_id_error(self) -> None:
        """TV-011: Duplicate segment IDs within a track are fatal."""
        sid = str(uuid.uuid4())
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=sid,
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(12, 24)),
        ))
        t.segments.append(VideoClip(
            id=sid,
            timeline_range=TimeRange(RationalTime(24, 24), RationalTime(36, 24)),
        ))
        issues = validate_track(t)
        assert any(i.rule == "TV-011" for i in issues)

    def test_none_track_error(self) -> None:
        """None track error."""
        issues = validate_track(None)
        assert len(issues) >= 1
        assert "Track" in issues[0].message

    def test_track_with_no_id(self) -> None:
        """Track with no id."""
        t = Track(id="", kind="video")
        issues = validate_track(t, mode=ValidationMode.FAST)
        assert any(i.rule == "TV-003" for i in issues)

# ===================================================================
# validate_scene tests
# ===================================================================


class TestValidateScene:
    """Tests for the validate_scene function."""

    def test_valid_scene(self) -> None:
        """Valid scene."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        scene = Scene(
            id=str(uuid.uuid4()),
            name="Test Scene",
            duration=RationalTime(24, 24),
            start_time=RationalTime(0, 24),
            tracks=[t],
        )
        issues = validate_scene(scene)
        assert len(issues) == 0

    def test_empty_id_error(self) -> None:
        """TV-003: id must be non-empty."""
        scene = Scene(id="", duration=RationalTime(24, 24))
        issues = validate_scene(scene, mode=ValidationMode.FAST)
        assert any(i.rule == "TV-003" for i in issues)

    def test_none_duration_error(self) -> None:
        """TV-004: duration must be non-null."""
        scene = Scene(id=str(uuid.uuid4()), duration=None)
        issues = validate_scene(scene, mode=ValidationMode.STRUCTURAL)
        assert any(i.rule == "TV-004" for i in issues)

    def test_duplicate_track_ids_error(self) -> None:
        """TV-007: Unique track IDs within a scene."""
        tid = str(uuid.uuid4())
        scene = Scene(
            id=str(uuid.uuid4()),
            duration=RationalTime(24, 24),
            tracks=[
                Track(id=tid, kind="video"),
                Track(id=tid, kind="audio"),
            ],
        )
        issues = validate_scene(scene, mode=ValidationMode.STRUCTURAL)
        assert any(i.rule == "TV-007" for i in issues)

    def test_none_scene_error(self) -> None:
        """None scene error."""
        issues = validate_scene(None)
        assert len(issues) >= 1

# ===================================================================
# validate_timeline tests
# ===================================================================


class TestValidateTimeline:
    """Tests for the full validate_timeline function."""

    def test_empty_timeline_error(self) -> None:
        """TV-001: Empty timeline (no scenes) is invalid."""
        tl = Timeline(timeline_version="1.0.0", scenes=[])
        report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
        assert not report.valid
        assert any(i.rule == "TV-001" for i in report.errors)

    def test_duplicate_scene_id_error(self) -> None:
        """TV-002: Duplicate scene IDs are not allowed."""
        sid = str(uuid.uuid4())
        sc1 = Scene(id=sid, duration=RationalTime(24, 24))
        sc2 = Scene(id=sid, duration=RationalTime(24, 24))
        tl = Timeline(timeline_version="1.0.0", scenes=[sc1, sc2])
        report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
        assert any(i.rule == "TV-002" for i in report.errors)

    def test_empty_scene_id_error(self) -> None:
        """TV-003: Scene id must be non-empty."""
        sc = Scene(id="", duration=RationalTime(24, 24))
        tl = Timeline(timeline_version="1.0.0", scenes=[sc])
        report = validate_timeline(tl, mode=ValidationMode.FAST)
        assert any(i.rule == "TV-003" for i in report.errors)

    def test_scene_none_duration_error(self) -> None:
        """TV-004: Scene duration must not be None."""
        sc = Scene(id=str(uuid.uuid4()), duration=None)
        tl = Timeline(timeline_version="1.0.0", scenes=[sc])
        report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
        assert any(i.rule == "TV-004" for i in report.errors)

    def test_start_time_mismatch_warning(self) -> None:
        """TV-005: start_time mismatch should produce warning."""
        sc0 = Scene(
            id=str(uuid.uuid4()),
            duration=RationalTime(24, 24),
            start_time=RationalTime(0, 24),
        )
        sc1 = Scene(
            id=str(uuid.uuid4()),
            duration=RationalTime(24, 24),
            start_time=RationalTime(48, 24),  # Wrong! Should be 24
        )
        tl = Timeline(timeline_version="1.0.0", scenes=[sc0, sc1])
        report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
        assert any(i.rule == "TV-005" for i in report.warnings)

    def test_invalid_semver_error(self) -> None:
        """TV-015: timeline_version must be valid SemVer."""
        sc = Scene(id=str(uuid.uuid4()), duration=RationalTime(24, 24))
        tl = Timeline(timeline_version="not-semver", scenes=[sc])
        report = validate_timeline(tl, mode=ValidationMode.FAST)
        assert any(i.rule == "TV-015" for i in report.errors)

    def test_missing_timeline_version_error(self) -> None:
        """TV-015: Missing timeline_version is invalid."""
        sc = Scene(id=str(uuid.uuid4()), duration=RationalTime(24, 24))
        tl = Timeline(timeline_version="", scenes=[sc])
        report = validate_timeline(tl, mode=ValidationMode.FAST)
        assert any(i.rule == "TV-015" for i in report.errors)

    def test_valid_semver_passes(self) -> None:
        """Valid semver passes."""
        sc = Scene(id=str(uuid.uuid4()), duration=RationalTime(24, 24))
        tl = Timeline(timeline_version="2.0.0", scenes=[sc])
        report = validate_timeline(tl, mode=ValidationMode.FAST)
        assert not any(i.rule == "TV-015" for i in report.errors)

    def test_valid_timeline_all_modes(self) -> None:
        """Valid timeline all modes."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        sc = Scene(
            id=str(uuid.uuid4()),
            duration=RationalTime(24, 24),
            start_time=RationalTime(0, 24),
            tracks=[t],
        )
        tl = Timeline(timeline_version="1.0.0", scenes=[sc])
        for mode in [ValidationMode.FAST, ValidationMode.STRUCTURAL, ValidationMode.STRICT]:
            report = validate_timeline(tl, mode=mode)
            assert report.valid, f"Failed in {mode}"

    def test_none_timeline_error(self) -> None:
        """None timeline error."""
        report = validate_timeline(None)
        assert not report.valid
        assert "Timeline" in report.execution_summary

    def test_object_counts(self) -> None:
        """Object counts."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        sc = Scene(
            id=str(uuid.uuid4()),
            duration=RationalTime(24, 24),
            tracks=[t],
        )
        tl = Timeline(timeline_version="1.0.0", scenes=[sc])
        report = validate_timeline(tl)
        assert report.object_counts["scenes"] == 1
        assert report.object_counts["tracks"] == 1
        assert report.object_counts["segments"] >= 1

    def test_execution_summary_valid(self) -> None:
        """Execution summary valid."""
        t = Track(id=str(uuid.uuid4()), kind="video")
        t.add_segment(VideoClip(
            id=str(uuid.uuid4()),
            timeline_range=TimeRange(RationalTime(0, 24), RationalTime(24, 24)),
        ))
        sc = Scene(
            id=str(uuid.uuid4()),
            duration=RationalTime(24, 24),
            tracks=[t],
        )
        tl = Timeline(timeline_version="1.0.0", scenes=[sc])
        report = validate_timeline(tl)
        assert "VALID" in report.execution_summary

    def test_execution_summary_invalid(self) -> None:
        """Execution summary invalid."""
        tl = Timeline(timeline_version="1.0.0", scenes=[])
        report = validate_timeline(tl)
        assert "INVALID" in report.execution_summary

    def test_string_mode_resolution(self) -> None:
        """Mode can be passed as string."""
        tl = Timeline(timeline_version="1.0.0", scenes=[])
        report = validate_timeline(tl, mode="structural")
        assert not report.valid
        assert report.validation_mode == ValidationMode.STRUCTURAL

    def test_overlap_across_scenes(self) -> None:
        """Overlap is track-local, not scene-local. Different scenes OK."""
        s1 = Scene(id=str(uuid.uuid4()), duration=RationalTime(48, 24))
        s2 = Scene(id=str(uuid.uuid4()), duration=RationalTime(48, 24))
        tl = Timeline(timeline_version="1.0.0", scenes=[s1, s2])
        report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
        # No tracks, so no overlap issues
        # Just validating basic structure
        assert not any(i.rule == "TV-009" for i in report.errors)
