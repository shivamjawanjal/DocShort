"""Output models for the Timeline Generator.

This module implements the 6 output data models defined in
TASK-013 §13. These models represent the results of timeline
generation operations and are returned by the public API methods.

Models:

    - ``PlanningIssue``            — single validation issue
    - ``PlanningValidationResult`` — result of planning data validation
    - ``ScenePreview``             — per-scene preview summary
    - ``TimelinePreview``          — lightweight timeline preview
    - ``GenerationReport``         — detailed generation statistics
    - ``GenerationResult``         — complete result of generate()

All models are frozen dataclasses to ensure immutability.

Timeline Engine types (``RationalTime``, ``Timeline``,
``ValidationReport``) are imported from the Timeline Engine public
API and are not owned by this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from docshort.timeline.models import RationalTime, Timeline
    from docshort.timeline.validator import ValidationReport


# ---------------------------------------------------------------------------
# Validation issue model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanningIssue:
    """A single validation issue found in planning data.

    Attributes:
        severity:  ``"error"``, ``"warning"``, or ``"info"``.
        path:      Path to the issue location (e.g.,
                   ``"story_plan.scenes[0].shot_plans[1]"``).
        message:   Human-readable description of the issue.
        rule:      Validation rule ID that was violated (e.g.,
                   ``"PG-001"``).  Optional.
        hint:      Optional human-readable hint for resolving the issue.

    """

    severity: str = field()
    path: str = field()
    message: str = field()
    rule: str = ""
    hint: str | None = None


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanningValidationResult:
    """Result of planning data validation.

    Returned by ``validate_plan()``. Never raises exceptions.

    Attributes:
        valid:          ``True`` if planning data passes all fatal
                        validation checks.
        errors:         Fatal validation issues that prevent generation.
        warnings:       Non-fatal validation issues that may affect
                        output quality.
        checked_rules:  List of validation rule IDs that were checked
                        (e.g., ``["PG-001", "PG-002"]``).

    """

    valid: bool = True
    errors: list[PlanningIssue] = field(default_factory=list)
    warnings: list[PlanningIssue] = field(default_factory=list)
    checked_rules: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ScenePreview:
    """Lightweight preview of a single scene.

    Returned as part of ``TimelinePreview.scenes``. Does not contain
    full Timeline Engine objects.

    Attributes:
        scene_id:                 Scene identifier.
        estimated_duration:       Estimated scene duration.
        scene_name:               Scene name.
        shot_count:               Number of shots in this scene.
        estimated_track_count:    Estimated tracks that would be created.
        estimated_segment_count:  Estimated segments in this scene.
        has_narration:            Whether this scene includes narration.
        has_subtitles:            Whether this scene includes subtitles.
        has_transition:           Whether this scene includes a transition.

    """

    scene_id: str = field()
    estimated_duration: RationalTime = field()
    scene_name: str = ""
    shot_count: int = 0
    estimated_track_count: int = 0
    estimated_segment_count: int = 0
    has_narration: bool = False
    has_subtitles: bool = False
    has_transition: bool = False


@dataclass(frozen=True)
class TimelinePreview:
    """Lightweight preview of a planned timeline.

    Returned by ``preview()``. Does not contain full Timeline Engine
    objects.

    Attributes:
        total_duration:            Estimated total duration.
        scene_count:               Number of scenes that would be
                                    generated.
        scenes:                    Per-scene preview summaries.
        estimated_track_kinds:     Set of track kinds that would be
                                    created (e.g.,
                                    ``frozenset({"video", "audio", "caption"})``).
        estimated_segment_count:   Total estimated segments across all
                                    scenes.
        validation_status:         ``"valid"``, ``"warnings"``, or
                                    ``"errors"``.
        issues:                    Validation issues found during preview,
                                    if any.

    """

    total_duration: RationalTime = field()
    scene_count: int = field(default=0)
    scenes: list[ScenePreview] = field(default_factory=list)
    estimated_track_kinds: frozenset[str] = field(default_factory=frozenset)
    estimated_segment_count: int = 0
    validation_status: str = "valid"
    issues: list[PlanningIssue] = field(default_factory=list)


@dataclass(frozen=True)
class GenerationReport:
    """Detailed report from a timeline generation operation.

    Contains statistics, diagnostics, timing breakdown, and warnings.

    Attributes:
        total_duration:        Total duration of the generated timeline.
        scene_count:           Number of scenes generated.
        segment_count:         Total segments across all scenes and tracks.
        track_count:           Total tracks across all scenes.
        segment_type_counts:   Count of each segment type (e.g.,
                               ``{"VideoClip": 5, "NarrationClip": 3}``).
        timing_breakdown_ms:   Wall-clock time for each generation phase
                               in milliseconds. Keys include:
                               ``"validation"``, ``"scene_assembly"``,
                               ``"track_allocation"``,
                               ``"segment_generation"``,
                               ``"timing_calculation"``,
                               ``"transition_insertion"``,
                               ``"timeline_validation"``, ``"total"``.
        validation_summary:    Summary of validation result:
                               ``"passed"``, ``"passed_with_warnings"``,
                               or ``"failed"``.
        warnings:              Diagnostic warnings generated during the
                               process.
        statistics:            Additional generation statistics (e.g.,
                               ``segments_per_scene_average``,
                               ``track_distribution``, ``gap_count``).

    """

    total_duration: RationalTime = field()
    scene_count: int = 0
    segment_count: int = 0
    track_count: int = 0
    segment_type_counts: dict[str, int] = field(default_factory=dict)
    timing_breakdown_ms: dict[str, float] = field(default_factory=dict)
    validation_summary: str = "passed"
    warnings: list[str] = field(default_factory=list)
    statistics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationResult:
    """Complete result of a timeline generation operation.

    Returned by ``generate()``. Contains the generated Timeline, the
    generation report, and the validation result.

    Attributes:
        timeline:           The generated Timeline Engine object.
                            Satisfies Structural validation.
        report:             Generation statistics, diagnostics, and
                            timing breakdown.
        validation_result:  Result of post-generation Timeline Engine
                            validation (``ValidationReport``).
        generation_id:      Unique identifier for this generation run
                            (UUID4).
        duration_ms:        Wall-clock time for the generation operation
                            in milliseconds.

    """

    timeline: Timeline = field()
    report: GenerationReport = field()
    validation_result: ValidationReport = field()
    generation_id: str = ""
    duration_ms: float = 0.0
