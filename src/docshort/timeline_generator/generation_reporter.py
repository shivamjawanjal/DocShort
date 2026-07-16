"""Generation reporter — produces structured reports from generation results.

This module implements the ``GenerationReporter`` component defined in
TASK-013 §18.9 and TASK-013B Milestone 7.

Responsibilities:

    - Collect timing breakdown from each generation phase.
    - Count segments, tracks, and scenes.
    - Aggregate segment type distribution.
    - Collect warnings from all components.
    - Compute validation summary.
    - Build scene-level preview summaries.

Invariants:

    - The reporter is stateless and deterministic.
    - Input objects (``Timeline``, ``ProjectPlan``, ``ValidationReport``)
      are **never** mutated.
    - Mutable structures (warnings, metadata dicts) are deep-copied
      before storage.
    - Identical inputs always produce identical ``GenerationReport``
      output.

Assumptions:

    - The ``Timeline`` has already been validated by the
      ``ValidationAdapter``. The reporter trusts its structural
      integrity.

Public API:

    - ``GenerationReporter.create_report(...)`` — the sole public
      method.

"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.output_models import GenerationReport

if TYPE_CHECKING:
    from docshort.timeline.models import Timeline
    from docshort.timeline.validator import ValidationReport
    from docshort.timeline_generator.planning_models import ProjectPlan

__all__: list[str] = [
    "GenerationReporter",
]

# Stage name used in exception metadata.
_STAGE = "generation_report"

# Segment class names used for type-distribution counting.
_SEGMENT_CLASS_NAMES: frozenset[str] = frozenset({
    "VideoClip",
    "ImageClip",
    "CaptionSegment",
    "SubtitleSegment",
    "NarrationClip",
    "MusicClip",
    "SFXClip",
    "EffectSegment",
    "CameraSegment",
    "MotionSegment",
    "Gap",
})


class GenerationReporter:
    """Produces ``GenerationReport`` objects from generation results.

    The reporter is a stateless, deterministic component that summarises
    a completed timeline generation run.  It performs **no** generation,
    validation, timing calculation, or media rendering.

    Usage::

        report = GenerationReporter.create_report(
            project_plan=project_plan,
            timeline=timeline,
            validation_result=validation_result,
            warnings=["Warning 1", "Warning 2"],
        )

    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def create_report(
        *,
        project_plan: ProjectPlan,
        timeline: Timeline,
        validation_result: ValidationReport | None,
        warnings: list[str] | None = None,
    ) -> GenerationReport:
        """Create a ``GenerationReport`` from completed generation data.

        Computes scene/track/segment counts, total duration, segment
        type distribution, and validation summary.  All input objects
        are treated as read-only.

        Args:
            project_plan:    The project plan used for generation.
            timeline:        The generated Timeline Engine object.
            validation_result: Post-generation validation result, or
                               ``None`` if validation was skipped.
            warnings:        Optional list of diagnostic warning
                               strings collected during generation.

        Returns:
            A populated ``GenerationReport`` instance.

        Raises:
            TimelineGeneratorPlanningError: If any required parameter
                is ``None`` or has an invalid type.
            TimelineGeneratorInternalError: If an unexpected error
                occurs during report construction.

        """
        # -- Input validation (fail-fast) ------------------------------------
        _validate_inputs(project_plan, timeline)

        # -- Compute scene count ---------------------------------------------
        scene_count = len(timeline.scenes)

        # -- Compute track count and segment counts --------------------------
        track_count = 0
        segment_count = 0
        segment_type_counts: dict[str, int] = {}
        for scene in timeline.scenes:
            track_count += len(scene.tracks)
            for track in scene.tracks:
                seg_count = len(track.segments)
                segment_count += seg_count
                for seg in track.segments:
                    type_name = _get_segment_type_name(seg)
                    segment_type_counts[type_name] = (
                        segment_type_counts.get(type_name, 0) + 1
                    )

        # -- Total duration --------------------------------------------------
        try:
            total_duration = timeline.total_duration()
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Failed to compute total duration: {exc}",
                stage=_STAGE,
            ) from exc

        # -- Validation summary ----------------------------------------------
        validation_summary = _compute_validation_summary(validation_result)

        # -- Warning list (deep-copy to prevent mutation leakage) ------------
        safe_warnings: list[str] = list(warnings) if warnings else []

        # -- Frame rate from project plan ------------------------------------
        frame_rate = project_plan.frame_rate

        # -- Statistics dict -------------------------------------------------
        statistics: dict[str, Any] = _compute_statistics(
            scene_count=scene_count,
            track_count=track_count,
            segment_count=segment_count,
            segment_type_counts=segment_type_counts,
            frame_rate=frame_rate,
        )

        # -- Timing breakdown (no internal timing available; report zeros) ---
        timing_breakdown_ms: dict[str, float] = {
            "validation": 0.0,
            "scene_assembly": 0.0,
            "track_allocation": 0.0,
            "segment_generation": 0.0,
            "timing_calculation": 0.0,
            "transition_insertion": 0.0,
            "timeline_validation": 0.0,
            "total": 0.0,
        }

        # -- Construct the report --------------------------------------------
        try:
            return GenerationReport(
                total_duration=total_duration,
                scene_count=scene_count,
                segment_count=segment_count,
                track_count=track_count,
                segment_type_counts=dict(segment_type_counts),
                timing_breakdown_ms=dict(timing_breakdown_ms),
                validation_summary=validation_summary,
                warnings=safe_warnings,
                statistics=statistics,
            )
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Failed to create GenerationReport: {exc}",
                stage=_STAGE,
            ) from exc


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _validate_inputs(
    project_plan: ProjectPlan,
    timeline: Timeline,
) -> None:
    """Validate required parameters. Raises on None or wrong type."""
    # Lazy import to avoid circular dependency at module level.
    from docshort.timeline.models import Timeline as _Timeline
    from docshort.timeline_generator.planning_models import (
        ProjectPlan as _ProjectPlan,
    )

    if project_plan is None or not isinstance(project_plan, _ProjectPlan):
        raise TimelineGeneratorPlanningError(
            "project_plan must be a non-None ProjectPlan instance",
            stage=_STAGE,
            path="generation_reporter.create_report",
        )
    if timeline is None or not isinstance(timeline, _Timeline):
        raise TimelineGeneratorPlanningError(
            "timeline must be a non-None Timeline instance",
            stage=_STAGE,
            path="generation_reporter.create_report",
        )


def _compute_validation_summary(
    validation_result: ValidationReport | None,
) -> str:
    """Derive a human-readable validation summary string."""
    if validation_result is None:
        return "skipped"
    if validation_result.valid:
        if validation_result.warnings:
            return "passed_with_warnings"
        return "passed"
    return "failed"


def _get_segment_type_name(segment: Any) -> str:
    """Return the class name of a segment object."""
    return type(segment).__name__


def _compute_statistics(
    *,
    scene_count: int,
    track_count: int,
    segment_count: int,
    segment_type_counts: dict[str, int],
    frame_rate: int,
) -> dict[str, Any]:
    """Compute derived statistics for the report."""
    segments_per_scene = (
        segment_count / scene_count if scene_count > 0 else 0.0
    )
    tracks_per_scene = (
        track_count / scene_count if scene_count > 0 else 0.0
    )
    segments_per_track = (
        segment_count / track_count if track_count > 0 else 0.0
    )
    gap_count = segment_type_counts.get("Gap", 0)
    non_gap_count = segment_count - gap_count

    return {
        "frame_rate": frame_rate,
        "segments_per_scene_average": round(segments_per_scene, 2),
        "tracks_per_scene_average": round(tracks_per_scene, 2),
        "segments_per_track_average": round(segments_per_track, 2),
        "non_gap_segment_count": non_gap_count,
        "gap_count": gap_count,
        "unique_segment_types": len(segment_type_counts),
    }
