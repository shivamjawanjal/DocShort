"""Timeline validation engine.

This module implements the three validation modes specified in
TASK-012 TIMELINE_ENGINE.md Section 27 and the 17 validation rules (Section 29).

The validator is side-effect free: it inspects the timeline but never
mutates it. All validation results are reported via ValidationReport.

Public API:

    - ValidationMode — enum with FAST, STRUCTURAL, STRICT
    - ValidationReport — dataclass holding validation results
    - TimelineIssue — dataclass for a single validation finding
    - validate_timeline(timeline, mode, asset_manager) — full timeline validation
    - validate_scene(scene, mode) — single scene validation
    - validate_track(track, mode) — single track validation
    - validate_segment(segment, mode) — single segment validation
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field
from typing import Any

from docshort.timeline.models import (
    _TRACK_KIND_SEGMENT_TYPES,
    TRACK_KINDS,
    TRANSITION_TYPES,
    Gap,
    RationalTime,
    Scene,
    Timeline,
    TimeRange,
    Track,
    _get_segment_type_name,
)

__all__: list[str] = [
    "TimelineIssue",
    "ValidationMode",
    "ValidationReport",
    "validate_scene",
    "validate_segment",
    "validate_timeline",
    "validate_track",
]

# SemVer regex (matching X.Y.Z where X, Y, Z are non-negative integers)
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")

# Segment types that carry an asset_id field
_SEGMENT_TYPES_WITH_ASSET_ID: set[str] = {
    "VideoClip",
    "ImageClip",
    "NarrationClip",
    "MusicClip",
    "SFXClip",
}

# Validation mode

class ValidationMode(str, enum.Enum):  # noqa: UP042 (StrEnum requires Python 3.11)
    """Validation strictness level.

    Modes are cumulative:

    - **FAST**: Basic field presence and type checks (rules TV-003, TV-012,
      TV-013, TV-015).
    - **STRUCTURAL**: Full data model validation without external
      dependencies (all Fast rules + TV-001, TV-002, TV-004 through
      TV-011, TV-014).
    - **STRICT**: Full AITL compliance including asset reference
      validation (all Structural rules + TV-016, TV-017).
    """

    FAST = "fast"
    STRUCTURAL = "structural"
    STRICT = "strict"


# Issue and report dataclasses


@dataclass(frozen=True)
class TimelineIssue:
    """A single validation finding.

    Attributes:
        severity: One of `"fatal"`, `"warning"`, or `"info"`.
        path:     JSON-path string identifying the offending object
                  (e.g. `"scenes[0].tracks[1].segments[2]"`).
        message:  Human-readable description of the issue.
        rule:     Optional rule identifier (e.g. `"TV-001"`).

    """

    severity: str = "fatal"
    path: str = ""
    message: str = ""
    rule: str | None = None


@dataclass
class ValidationReport:
    """Complete validation result for a timeline.

    Attributes:
        valid:            `True` if there are zero fatal errors.
        errors:           List of fatal `TimelineIssue` objects.
        warnings:         List of non-fatal `TimelineIssue` objects.
        object_counts:    Summary of objects inspected, keyed by type
                          (e.g. `{"scenes": 3, "tracks": 6, "segments": 24}`).
        validation_mode:  The `ValidationMode` used.
        execution_summary: Human-readable summary of the validation run.

    """

    valid: bool = True
    errors: list[TimelineIssue] = field(default_factory=list)
    warnings: list[TimelineIssue] = field(default_factory=list)
    object_counts: dict[str, int] = field(default_factory=dict)
    validation_mode: ValidationMode = ValidationMode.STRUCTURAL
    execution_summary: str = ""

    def _add_error(
        self,
        message: str,
        path: str = "",
        rule: str | None = None,
    ) -> None:
        """Record a fatal error and mark the report as invalid."""
        err = TimelineIssue(
            severity="fatal",
            path=path,
            message=message,
            rule=rule,
        )
        for existing in self.errors:
            if (
                existing.path == path
                and existing.message == message
                and existing.rule == rule
            ):
                return
        self.errors.append(err)
        self.valid = False

    def _add_warning(
        self,
        message: str,
        path: str = "",
        rule: str | None = None,
    ) -> None:
        """Record a non-fatal warning."""
        warn = TimelineIssue(
            severity="warning",
            path=path,
            message=message,
            rule=rule,
        )
        for existing in self.warnings:
            if (
                existing.path == path
                and existing.message == message
                and existing.rule == rule
            ):
                return
        self.warnings.append(warn)

# Mode-gate helper

def _check(mode: ValidationMode, required_mode: ValidationMode) -> bool:
    """Return `True` if *mode* is >= *required_mode* in strictness.

    Order: FAST < STRUCTURAL < STRICT.
    """
    order = {
        ValidationMode.FAST: 0,
        ValidationMode.STRUCTURAL: 1,
        ValidationMode.STRICT: 2,
    }
    return order[mode] >= order[required_mode]


# Field-level validation helpers


def _validate_rational_time(
    rt: object,
    path: str,
    report: ValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a RationalTime value (TV-013)."""
    if not isinstance(rt, RationalTime):
        if _check(mode, ValidationMode.FAST):
            report._add_error(
                f"Expected RationalTime, got {type(rt).__name__}",
                path=path,
                rule="TV-013",
            )
        return
    if rt.value < 0:
        report._add_error(
            f"RationalTime.value is negative ({rt.value})",
            path=path,
            rule="TV-013",
        )
    if rt.rate <= 0:
        report._add_error(
            f"RationalTime.rate must be > 0 (got {rt.rate})",
            path=path,
            rule="TV-013",
        )


def _validate_time_range(
    tr: object,
    path: str,
    report: ValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a TimeRange value (TV-014)."""
    if not isinstance(tr, TimeRange):
        if _check(mode, ValidationMode.FAST):
            report._add_error(
                f"Expected TimeRange, got {type(tr).__name__}",
                path=path,
                rule="TV-014",
            )
        return
    _validate_rational_time(tr.start_time, f"{path}/start_time", report, mode)
    _validate_rational_time(tr.duration, f"{path}/duration", report, mode)
    if _check(mode, ValidationMode.STRUCTURAL) and tr.start_time.rate != tr.duration.rate:
        report._add_error(
            f"TimeRange start_time rate ({tr.start_time.rate}) "
            f"does not match duration rate ({tr.duration.rate})",
            path=path,
            rule="TV-014",
        )

# Segment validation

# Mapping of segment type name -> set of required field names (Fast mode)
# Per spec Section 15.8 table, each segment requires at minimum its id.
_SEGMENT_REQUIRED_FIELDS: dict[str, set[str]] = {
    "VideoClip": {"id"},
    "ImageClip": {"id"},
    "CaptionSegment": {"id"},
    "SubtitleSegment": {"id"},
    "NarrationClip": {"id"},
    "MusicClip": {"id"},
    "SFXClip": {"id"},
    "EffectSegment": {"id"},
    "CameraSegment": {"id"},
    "MotionSegment": {"id"},
    "Gap": {"id"},
}


def validate_segment(
    segment: object,
    mode: ValidationMode = ValidationMode.STRUCTURAL,
) -> list[TimelineIssue]:
    """Validate a single segment object.

    In Fast mode, checks required fields (TV-012).
    In Structural mode, additionally checks RationalTime / TimeRange validity
    within the segment.

    Args:
        segment: A segment dataclass instance.
        mode:    Validation strictness level.

    Returns:
        A list of `TimelineIssue` objects. An empty list means valid.

    """
    report = ValidationReport(validation_mode=mode)
    _validate_segment_internal(segment, "", report, mode)
    return list(report.errors) + list(report.warnings)


def _validate_segment_internal(
    segment: object,
    path: str,
    report: ValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a single segment (internal helper)."""
    if segment is None:
        report._add_error("Segment is None", path=path, rule="TV-012")
        return

    seg_type_name = _get_segment_type_name(segment)

    # TV-012: Required fields present (Fast)
    if _check(mode, ValidationMode.FAST):
        required = _SEGMENT_REQUIRED_FIELDS.get(seg_type_name, {"id"})
        for field_name in required:
            val = getattr(segment, field_name, None)
            if val is None or (isinstance(val, str) and val == ""):
                report._add_error(
                    f"Missing required field '{field_name}' on {seg_type_name}",
                    path=f"{path}/{field_name}",
                    rule="TV-012",
                )

    # Structural checks
    if _check(mode, ValidationMode.STRUCTURAL):
        timeline_range = getattr(segment, "timeline_range", None)
        if timeline_range is not None:
            _validate_time_range(timeline_range, f"{path}/timeline_range", report, mode)

        source_range = getattr(segment, "source_range", None)
        if source_range is not None:
            _validate_time_range(source_range, f"{path}/source_range", report, mode)

        # Validate speed > 0 for VideoClip
        speed = getattr(segment, "speed", None)
        if speed is not None:
            try:
                if float(speed) <= 0:
                    report._add_error(
                        f"speed must be > 0 (got {speed})",
                        path=f"{path}/speed",
                    )
            except (ValueError, TypeError):
                report._add_error(
                    f"speed must be a number (got {type(speed).__name__})",
                    path=f"{path}/speed",
                )

        # Validate volume in [0.0, 1.0] for audio clips
        volume = getattr(segment, "volume", None)
        if volume is not None:
            try:
                vol = float(volume)
                if vol < 0.0 or vol > 1.0:
                    report._add_warning(
                        f"volume should be in [0.0, 1.0] (got {vol})",
                        path=f"{path}/volume",
                    )
            except (ValueError, TypeError):
                pass

        # Validate fade_in / fade_out for MusicClip
        for fade_attr in ("fade_in", "fade_out"):
            fade = getattr(segment, fade_attr, None)
            if fade is not None:
                _validate_rational_time(fade, f"{path}/{fade_attr}", report, mode)

    # TV-016: Asset references (Strict mode, Warning)
    if _check(mode, ValidationMode.STRICT):
        asset_id = getattr(segment, "asset_id", None)
        if seg_type_name in _SEGMENT_TYPES_WITH_ASSET_ID and (not asset_id or asset_id == ""):
            report._add_warning(
                f"{seg_type_name} has empty asset_id",
                path=f"{path}/asset_id",
                rule="TV-016",
            )

# Track validation


def validate_track(
    track: object,
    mode: ValidationMode = ValidationMode.STRUCTURAL,
) -> list[TimelineIssue]:
    """Validate a single track object.

    Args:
        track: A `Track` dataclass instance.
        mode:  Validation strictness level.

    Returns:
        A list of `TimelineIssue` objects. An empty list means valid.

    """
    report = ValidationReport(validation_mode=mode)
    _validate_track_internal(track, "", report, mode)
    return list(report.errors) + list(report.warnings)


def _validate_track_internal(
    track: object,
    path: str,
    report: ValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a single track (internal helper)."""
    if not isinstance(track, Track):
        report._add_error(
            f"Expected Track, got {type(track).__name__}",
            path=path,
        )
        return

    # TV-006: Track kind must be valid (Structural)
    if _check(mode, ValidationMode.STRUCTURAL) and track.kind not in TRACK_KINDS:
        report._add_error(
            f"Invalid track kind '{track.kind}'. "
            f"Must be one of: {', '.join(TRACK_KINDS)}",
            path=f"{path}/kind",
            rule="TV-006",
        )

    # TV-003: id is non-empty (Fast)
    if _check(mode, ValidationMode.FAST) and (not track.id or not isinstance(track.id, str)):
        report._add_error(
            "Track id is empty or not a string",
            path=f"{path}/id",
            rule="TV-003",
        )

    # Validate each segment
    allowed_types = _TRACK_KIND_SEGMENT_TYPES.get(track.kind, ())
    seen_segment_ids: set[str] = set()
    non_gap_segments: list[tuple[int, Any]] = []

    for seg_idx, segment in enumerate(track.segments):
        seg_path = f"{path}/segments[{seg_idx}]"

        # TV-011: Unique segment IDs within a track (Structural)
        if _check(mode, ValidationMode.STRUCTURAL):
            seg_id = getattr(segment, "id", None)
            if seg_id is not None:
                if seg_id in seen_segment_ids:
                    report._add_error(
                        f"Duplicate segment ID '{seg_id}' in track",
                        path=f"{seg_path}/id",
                        rule="TV-011",
                    )
                seen_segment_ids.add(seg_id)

        # TV-008: Segment-track compatibility (Structural)
        if _check(mode, ValidationMode.STRUCTURAL) and not isinstance(segment, Gap):
            is_compatible = False
            for allowed_type in allowed_types:
                if isinstance(segment, allowed_type):
                    is_compatible = True
                    break
            if not is_compatible:
                report._add_error(
                    f"Segment type '{_get_segment_type_name(segment)}' "
                    f"is not allowed on '{track.kind}' track",
                    path=seg_path,
                    rule="TV-008",
                )

        # Collect non-Gap segments for overlap detection
        if not isinstance(segment, Gap):
            non_gap_segments.append((seg_idx, segment))

        # Validate segment internals
        _validate_segment_internal(segment, seg_path, report, mode)

    # TV-009: Overlap detection (Structural)
    if _check(mode, ValidationMode.STRUCTURAL) and len(non_gap_segments) > 1:
        sorted_segs = sorted(
            non_gap_segments,
            key=lambda x: (
                x[1].timeline_range.start_time.value
                if x[1].timeline_range is not None
                else 0
            ),
        )
        for i in range(len(sorted_segs) - 1):
            _a_idx, a_seg = sorted_segs[i]
            _b_idx, b_seg = sorted_segs[i + 1]
            if (
                a_seg.timeline_range is not None
                and b_seg.timeline_range is not None
                and a_seg.timeline_range.overlaps(b_seg.timeline_range)
            ):
                a_id = getattr(a_seg, "id", "?")
                b_id = getattr(b_seg, "id", "?")
                report._add_error(
                    f"Overlap detected between segment '{a_id}' "
                    f"and segment '{b_id}' on track",
                    path=path,
                    rule="TV-009",
                )
                break  # Report first overlap only

# Scene validation


def validate_scene(
    scene: object,
    mode: ValidationMode = ValidationMode.STRUCTURAL,
) -> list[TimelineIssue]:
    """Validate a single scene object.

    Args:
        scene: A `Scene` dataclass instance.
        mode:  Validation strictness level.

    Returns:
        A list of `TimelineIssue` objects. An empty list means valid.

    """
    report = ValidationReport(validation_mode=mode)
    _validate_scene_internal(scene, "", report, mode)
    return list(report.errors) + list(report.warnings)


def _validate_scene_internal(
    scene: object,
    path: str,
    report: ValidationReport,
    mode: ValidationMode,
    computed_start_time: RationalTime | None = None,
) -> None:
    """Validate a single scene (internal helper)."""
    if not isinstance(scene, Scene):
        report._add_error(
            f"Expected Scene, got {type(scene).__name__}",
            path=path,
        )
        return

    # TV-003: id is non-empty (Fast)
    if _check(mode, ValidationMode.FAST) and (not scene.id or not isinstance(scene.id, str)):
        report._add_error(
            "Scene id is empty or not a string",
            path=f"{path}/id",
            rule="TV-003",
        )

    # TV-004: duration is non-null RationalTime (Structural)
    if _check(mode, ValidationMode.STRUCTURAL):
        if scene.duration is None:
            report._add_error(
                "Scene duration is None",
                path=f"{path}/duration",
                rule="TV-004",
            )
        elif not isinstance(scene.duration, RationalTime):
            report._add_error(
                f"Scene duration has invalid type: {type(scene.duration).__name__}",
                path=f"{path}/duration",
                rule="TV-004",
            )
        else:
            _validate_rational_time(scene.duration, f"{path}/duration", report, mode)

    # TV-013: Validate start_time if present (Fast)
    if scene.start_time is not None:
        if isinstance(scene.start_time, RationalTime):
            _validate_rational_time(
                scene.start_time, f"{path}/start_time", report, mode
            )
        elif _check(mode, ValidationMode.FAST):
            report._add_error(
                f"Scene start_time has invalid type: "
                f"{type(scene.start_time).__name__}",
                path=f"{path}/start_time",
                rule="TV-013",
            )

    # TV-005: start_time matches computed sequential order (Structural, Warning)
    if (
        _check(mode, ValidationMode.STRUCTURAL)
        and scene.start_time is not None
        and computed_start_time is not None
    ) and isinstance(scene.start_time, RationalTime) and isinstance(
        computed_start_time, RationalTime
    ) and scene.start_time != computed_start_time:
        report._add_warning(
            f"Scene start_time {scene.start_time} does not match "
            f"computed sequential order {computed_start_time}",
            path=f"{path}/start_time",
            rule="TV-005",
        )

    # TV-007: Unique track IDs within scene (Structural)
    if _check(mode, ValidationMode.STRUCTURAL):
        seen_track_ids: set[str] = set()
        for track_idx, track in enumerate(scene.tracks):
            track_id = getattr(track, "id", None)
            if track_id is not None and track_id in seen_track_ids:
                report._add_error(
                    f"Duplicate track ID '{track_id}' in scene",
                    path=f"{path}/tracks[{track_idx}]/id",
                    rule="TV-007",
                )
            if track_id is not None:
                seen_track_ids.add(track_id)

    # Validate each track
    for track_idx, track in enumerate(scene.tracks):
        track_path_str = f"{path}/tracks[{track_idx}]"
        _validate_track_internal(track, track_path_str, report, mode)

        # TV-010: Segments within scene duration (Structural, Warning)
        if _check(mode, ValidationMode.STRUCTURAL) and scene.duration is not None:
            _validate_segments_within_duration(
                track.segments,
                scene.duration,
                track_path_str,
                report,
            )

    # TV-017: Transition types (Strict)
    if _check(mode, ValidationMode.STRICT) and scene.transitions:
        for trans_idx, transition in enumerate(scene.transitions):
            trans_type = getattr(transition, "transition_type", None)
            if trans_type is not None and trans_type not in TRANSITION_TYPES:
                report._add_error(
                    f"Invalid transition type '{trans_type}'. "
                    f"Must be one of: {', '.join(TRANSITION_TYPES)}",
                    path=f"{path}/transitions[{trans_idx}]/transition_type",
                    rule="TV-017",
                )


def _validate_segments_within_duration(
    segments: list[Any],
    duration: RationalTime,
    path: str,
    report: ValidationReport,
) -> None:
    """Check that all segment timeline_ranges are within the scene duration (TV-010)."""
    for seg_idx, segment in enumerate(segments):
        tr = getattr(segment, "timeline_range", None)
        if tr is not None and isinstance(tr, TimeRange) and isinstance(duration, RationalTime):
            end_time = tr.end_time
            if end_time.value > duration.value and end_time.rate == duration.rate:
                seg_name = _get_segment_type_name(segment)
                report._add_warning(
                    f"{seg_name} timeline_range end ({end_time}) "
                    f"exceeds scene duration ({duration})",
                    path=f"{path}/segments[{seg_idx}]/timeline_range",
                    rule="TV-010",
                )

# Timeline validation


def validate_timeline(
    timeline: object,
    mode: str | ValidationMode = ValidationMode.STRUCTURAL,
    asset_manager: Any = None,
) -> ValidationReport:
    """Validate an entire timeline.

    This is the primary validation entry point. It checks all 17 validation
    rules (TV-001 through TV-017) at the specified mode level.

    Args:
        timeline:     A `Timeline` dataclass instance.
        mode:         Validation strictness level — `"fast"`, `"structural"`
                      (default), or `"strict"`.
        asset_manager: Optional `AssetManager` instance required for Strict
                      mode asset reference validation (TV-016).

    Returns:
        A `ValidationReport` containing all errors and warnings found.

    The function never raises exceptions for ordinary validation failures.
    All findings are collected in the returned report.

    """
    resolved_mode = ValidationMode(mode) if isinstance(mode, str) else mode

    report = ValidationReport(validation_mode=resolved_mode)

    if not isinstance(timeline, Timeline):
        report._add_error(
            f"Expected Timeline, got {type(timeline).__name__}",
            rule="TV-001",
        )
        report.execution_summary = "Validation failed: input is not a Timeline"
        return report

    # TV-015: timeline_version is valid SemVer (Fast)
    if _check(resolved_mode, ValidationMode.FAST):
        ver = getattr(timeline, "timeline_version", None)
        if not ver or not isinstance(ver, str) or not _SEMVER_RE.match(ver):
            report._add_error(
                f"Invalid timeline_version: '{ver}'. "
                f"Must be a valid SemVer string (X.Y.Z)",
                path="timeline_version",
                rule="TV-015",
            )

    # TV-001: Timeline has at least one scene (Structural)
    if _check(resolved_mode, ValidationMode.STRUCTURAL) and (
        not timeline.scenes or len(timeline.scenes) == 0
    ):
        report._add_error(
            "Timeline has no scenes",
            path="scenes",
            rule="TV-001",
        )

    # Build object counts
    scene_count = len(timeline.scenes)
    track_count = 0
    segment_count = 0
    for scene in timeline.scenes:
        if isinstance(scene, Scene):
            track_count += len(scene.tracks)
            for track in scene.tracks:
                if isinstance(track, Track):
                    segment_count += len(track.segments)

    report.object_counts = {
        "scenes": scene_count,
        "tracks": track_count,
        "segments": segment_count,
    }

    # TV-002: All scene IDs are unique (Structural)
    if _check(resolved_mode, ValidationMode.STRUCTURAL):
        seen_scene_ids: set[str] = set()
        for scene in timeline.scenes:
            sid = getattr(scene, "id", None)
            if sid is not None:
                if sid in seen_scene_ids:
                    report._add_error(
                        f"Duplicate scene ID '{sid}'",
                        rule="TV-002",
                    )
                seen_scene_ids.add(sid)

    # Validate each scene with computed start_time for TV-005
    cumulative_duration: RationalTime | None = None
    for scene_idx, scene in enumerate(timeline.scenes):
        scene_path = f"scenes[{scene_idx}]"
        _validate_scene_internal(
            scene,
            scene_path,
            report,
            resolved_mode,
            computed_start_time=cumulative_duration,
        )

        # Accumulate duration for next scene's expected start_time
        if isinstance(scene, Scene) and scene.duration is not None:
            if cumulative_duration is None:
                cumulative_duration = RationalTime(0, scene.duration.rate)
                cumulative_duration = RationalTime(
                    cumulative_duration.value + scene.duration.value,
                    cumulative_duration.rate,
                )
            else:
                # Convert to common rate if needed
                if scene.duration.rate == cumulative_duration.rate:
                    cumulative_duration = RationalTime(
                        cumulative_duration.value + scene.duration.value,
                        cumulative_duration.rate,
                    )
                else:
                    # Convert scene duration to cumulative rate
                    converted = scene.duration.convert_rate(cumulative_duration.rate)
                    cumulative_duration = RationalTime(
                        cumulative_duration.value + converted.value,
                        cumulative_duration.rate,
                    )

    # TV-016: Asset reference validation (Strict, requires asset_manager)
    if _check(resolved_mode, ValidationMode.STRICT) and asset_manager is not None:
        _validate_asset_refs(timeline, asset_manager, report)

    # Build execution summary
    report.execution_summary = _build_summary(report)

    return report


def _validate_asset_refs(
    timeline: Timeline,
    asset_manager: Any,
    report: ValidationReport,
) -> None:
    """Validate asset_id references against an AssetManager (TV-016)."""
    for scene_idx, scene in enumerate(timeline.scenes):
        if not isinstance(scene, Scene):
            continue
        for track_idx, track in enumerate(scene.tracks):
            if not isinstance(track, Track):
                continue
            for seg_idx, segment in enumerate(track.segments):
                asset_id = getattr(segment, "asset_id", None)
                if asset_id and asset_id != "":
                    try:
                        # Try calling find_asset on the asset_manager
                        # asset_manager may raise or return None if not found
                        result = asset_manager.find_asset(id=asset_id)
                        if result is None:
                            report._add_warning(
                                f"Asset reference '{asset_id}' not found in AssetManager",
                                path=f"scenes[{scene_idx}]/tracks[{track_idx}]"
                                f"/segments[{seg_idx}]/asset_id",
                                rule="TV-016",
                            )
                    except Exception:
                        report._add_warning(
                            f"Asset reference '{asset_id}' could not be validated",
                            path=f"scenes[{scene_idx}]/tracks[{track_idx}]"
                            f"/segments[{seg_idx}]/asset_id",
                            rule="TV-016",
                        )


def _build_summary(report: ValidationReport) -> str:
    """Build a human-readable execution summary."""
    parts: list[str] = []
    parts.append(f"Validation mode: {report.validation_mode.value}")
    counts = report.object_counts
    parts.append(
        f"Objects: {counts.get('scenes', 0)} scenes, "
        f"{counts.get('tracks', 0)} tracks, "
        f"{counts.get('segments', 0)} segments"
    )
    if report.valid:
        parts.append("Result: VALID")
    else:
        parts.append(f"Result: INVALID ({len(report.errors)} fatal errors)")
    if report.warnings:
        parts.append(f"Warnings: {len(report.warnings)}")
    return " | ".join(parts)
