"""TimelineStage - Stage 6: Timeline integrity validation.

Checks:

- Segment type compatible with track kind (T-001)
- Segment timeline range does not exceed scene duration (T-002)
- Track has no segments (T-003)
- Duplicate segment ID within track (T-004)
- Gap segment with non-zero duration (T-005)

The timeline is the core of the AITL document.  Each scene contains
tracks, and each track contains segments with typed content and time
ranges.  This stage ensures the timeline is internally consistent.
"""

from __future__ import annotations

from typing import Any

from docshort.validate.models import (
    NormalizedProject,
    ValidationCategory,
    ValidationIssue,
    ValidationMode,
    ValidationRule,
    ValidationSeverity,
)
from docshort.validate.rules import RuleRegistry
from docshort.validate.stages._common import _should_run_stage
from docshort.validate.validator import (
    _add_issue,
    _get_json_path,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Mapping from track kind to the segment types that may appear in it.
#: A segment whose ``type`` is not in the allowed set for its track kind
#: triggers T-001.
_TRACK_KIND_SEGMENT_TYPES: dict[str, frozenset[str]] = {
    "video": frozenset(
        {
            "video_clip",
            "video_transition",
            "video_effect",
            "video_title",
            "gap",
        }
    ),
    "audio": frozenset(
        {
            "audio_clip",
            "audio_transition",
            "audio_effect",
            "gap",
        }
    ),
    "narration": frozenset(
        {
            "narration_clip",
            "narration_transition",
            "gap",
        }
    ),
    "subtitle": frozenset(
        {
            "subtitle_clip",
            "subtitle_transition",
            "gap",
        }
    ),
}

#: Default set of recognized segment types (when track kind is unknown).
_RECOGNIZED_SEGMENT_TYPES: frozenset[str] = frozenset(
    {
        "video_clip",
        "video_transition",
        "video_effect",
        "video_title",
        "audio_clip",
        "audio_transition",
        "audio_effect",
        "narration_clip",
        "narration_transition",
        "subtitle_clip",
        "subtitle_transition",
        "gap",
    }
)


# ---------------------------------------------------------------------------
# TimelineStage
# ---------------------------------------------------------------------------


class TimelineStage:
    """Stage 6: Timeline integrity validation.

    Checks:

    - Segment type compatible with track kind (T-001)
    - Segment timeline range does not exceed scene duration (T-002)
    - Track has no segments (T-003)
    - Duplicate segment ID within track (T-004)
    - Gap segment with non-zero duration (T-005)
    """

    name: str = "timeline"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register timeline validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="T-001",
                    title="Segment type incompatible with track kind",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.TIMELINE,
                    default_message=(
                        "Segment '{segment_id}' type '{type}' is not "
                        "compatible with track kind '{kind}'."
                    ),
                    stage_name="timeline",
                ),
                ValidationRule(
                    code="T-002",
                    title="Segment timeline range exceeds scene",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.TIMELINE,
                    default_message=(
                        "Segment '{segment_id}' extends beyond parent "
                        "scene duration ({scene_duration}s)."
                    ),
                    stage_name="timeline",
                ),
                ValidationRule(
                    code="T-003",
                    title="Track has no segments",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.TIMELINE,
                    default_message=("Track '{track_id}' in scene '{scene_id}' is empty."),
                    stage_name="timeline",
                ),
                ValidationRule(
                    code="T-004",
                    title="Duplicate segment ID within track",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.TIMELINE,
                    default_message=("Duplicate segment ID '{segment_id}' in track '{track_id}'."),
                    stage_name="timeline",
                ),
                ValidationRule(
                    code="T-005",
                    title="Gap segment with non-zero duration",
                    severity=ValidationSeverity.INFO,
                    category=ValidationCategory.TIMELINE,
                    default_message=(
                        "Gap segment '{segment_id}' has non-zero duration ({duration}s)."
                    ),
                    stage_name="timeline",
                ),
            ]
        )

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,  # noqa: ARG002
    ) -> None:
        """Run timeline-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw
        timeline: Any = data.get("timeline")
        if not isinstance(timeline, dict):
            return

        scenes: Any = timeline.get("scenes")
        if not isinstance(scenes, list):
            return

        for scene_idx, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                continue

            scene_id: str = scene.get("id", f"scene-{scene_idx}")
            scene_path = _get_json_path("scenes", scene_idx, "timeline")
            scene_duration = _extract_scene_duration(scene)

            tracks: Any = scene.get("tracks")
            if not isinstance(tracks, list):
                continue

            for track_idx, track in enumerate(tracks):
                if not isinstance(track, dict):
                    continue

                track_id: str = track.get("id", f"track-{track_idx}")
                track_kind: str = str(track.get("kind", ""))
                track_path = _get_json_path("tracks", track_idx, scene_path)

                segments: Any = track.get("segments")

                # -- T-003: Track has no segments --
                if not isinstance(segments, list) or len(segments) == 0:
                    _add_issue(
                        issues=issues,
                        code="T-003",
                        severity=ValidationSeverity.WARNING,
                        category=ValidationCategory.TIMELINE,
                        message=(f"Track '{track_id}' in scene '{scene_id}' is empty."),
                        path=f"{track_path}/segments",
                        recommendation="Add at least one segment to the track.",
                    )
                    continue

                # -- T-004: Duplicate segment IDs --
                seen_seg_ids: set[str] = set()

                for seg_idx, segment in enumerate(segments):
                    if not isinstance(segment, dict):
                        continue

                    seg_id: str = segment.get("id", f"seg-{seg_idx}")
                    seg_path = _get_json_path("segments", seg_idx, track_path)

                    if seg_id in seen_seg_ids:
                        _add_issue(
                            issues=issues,
                            code="T-004",
                            severity=ValidationSeverity.WARNING,
                            category=ValidationCategory.TIMELINE,
                            message=(f"Duplicate segment ID '{seg_id}' in track '{track_id}'."),
                            path=seg_path,
                            recommendation=(f"Rename segment ID '{seg_id}' to a unique value."),
                        )
                    seen_seg_ids.add(seg_id)

                    seg_type: str = str(segment.get("type", ""))

                    # -- T-001: Segment type vs track kind --
                    _check_segment_type(
                        segment=segment,
                        seg_id=seg_id,
                        seg_type=seg_type,
                        track_kind=track_kind,
                        seg_path=seg_path,
                        issues=issues,
                    )

                    # -- T-002: Segment range vs scene duration --
                    _check_segment_bounds(
                        segment=segment,
                        seg_id=seg_id,
                        scene_duration=scene_duration,
                        seg_path=seg_path,
                        issues=issues,
                    )

                    # -- T-005: Gap segment with non-zero duration --
                    _check_gap_duration(
                        segment=segment,
                        seg_id=seg_id,
                        seg_type=seg_type,
                        seg_path=seg_path,
                        issues=issues,
                    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _extract_scene_duration(scene: dict[str, Any]) -> float | None:
    """Extract the numeric duration from a scene.

    Supports both ``scene.duration`` (number) and
    ``scene.duration.value`` (dict).

    Args:
        scene: The scene dict.

    Returns:
        The duration in seconds, or ``None`` if not set.

    """
    raw: Any = scene.get("duration")
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, dict):
        val: Any = raw.get("value")
        if isinstance(val, (int, float)):
            return float(val)
    return None


def _check_segment_type(
    segment: dict[str, Any],  # noqa: ARG001
    seg_id: str,
    seg_type: str,
    track_kind: str,
    seg_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that a segment type is compatible with its track kind (T-001).

    Args:
        segment:    The segment dict.
        seg_id:     The segment identifier.
        seg_type:   The segment type string.
        track_kind: The track kind string.
        track_id:   The track identifier.
        seg_path:   JSON-path to the segment.
        issues:     The accumulated issues list.

    """
    if not seg_type or not track_kind:
        return

    allowed = _TRACK_KIND_SEGMENT_TYPES.get(track_kind)
    if allowed is None:
        # Unknown track kind — cannot validate.
        return

    if seg_type not in allowed:
        _add_issue(
            issues=issues,
            code="T-001",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.TIMELINE,
            message=(
                f"Segment '{seg_id}' type '{seg_type}' is not "
                f"compatible with track kind '{track_kind}'."
            ),
            path=seg_path,
            recommendation=(f"Change segment type to one of: {', '.join(sorted(allowed))}."),
        )


def _check_segment_bounds(
    segment: dict[str, Any],
    seg_id: str,
    scene_duration: float | None,
    seg_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that a segment's timeline range is within scene bounds (T-002).

    The segment's ``timeline_range`` is a dict with ``start`` and ``end``
    keys (both numeric).  If ``end > scene_duration``, a warning is raised.

    Args:
        segment:       The segment dict.
        seg_id:        The segment identifier.
        scene_duration: The parent scene duration in seconds.
        seg_path:      JSON-path to the segment.
        issues:        The accumulated issues list.

    """
    if scene_duration is None or scene_duration <= 0:
        return

    time_range: Any = segment.get("timeline_range")
    if not isinstance(time_range, dict):
        return

    end_val: Any = time_range.get("end")
    if not isinstance(end_val, (int, float)):
        return

    if float(end_val) > scene_duration:
        _add_issue(
            issues=issues,
            code="T-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.TIMELINE,
            message=(
                f"Segment '{seg_id}' extends beyond parent scene duration ({scene_duration}s)."
            ),
            path=f"{seg_path}/timeline_range",
            recommendation=(f"Adjust segment end to be <= {scene_duration}s."),
        )


def _check_gap_duration(
    segment: dict[str, Any],
    seg_id: str,
    seg_type: str,
    seg_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that a gap segment has zero duration (T-005).

    A ``gap`` segment should have zero duration.  If the
    ``timeline_range`` indicates a non-zero duration, a warning is
    raised.

    Args:
        segment: The segment dict.
        seg_id:  The segment identifier.
        seg_type: The segment type string.
        seg_path: JSON-path to the segment.
        issues:  The accumulated issues list.

    """
    if seg_type != "gap":
        return

    time_range: Any = segment.get("timeline_range")
    if not isinstance(time_range, dict):
        return

    start_val: Any = time_range.get("start")
    end_val: Any = time_range.get("end")

    if not isinstance(start_val, (int, float)) or not isinstance(end_val, (int, float)):
        return

    duration = float(end_val) - float(start_val)
    if abs(duration) > 1e-9:
        _add_issue(
            issues=issues,
            code="T-005",
            severity=ValidationSeverity.INFO,
            category=ValidationCategory.TIMELINE,
            message=(f"Gap segment '{seg_id}' has non-zero duration ({duration}s)."),
            path=f"{seg_path}/timeline_range",
            recommendation="Set gap segment duration to zero.",
        )
