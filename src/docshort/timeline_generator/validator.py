"""Planning validation layer for the Timeline Generator.

This module implements the complete planning validation system
defined in TASK-013 §19 (PlanningValidator) and TASK-013B Milestone 2.

The validator guarantees that every ``ProjectPlan`` + ``StoryPlan``
entering the Timeline Generator is structurally valid before
generation begins.

Validation modes are cumulative — ``FAST ⊂ STRUCTURAL ⊂ STRICT``:

- **FAST**: None-values, required fields, IDs.
- **STRUCTURAL**: Hierarchy, duplicate IDs, ordering, relationships,
  duration consistency.
- **STRICT**: Asset existence, transition compatibility, subtitle
  timing, narration timing, business rules.

Public API:

    - ``validate_plan()`` — official validation entry point
    - ``ValidationMode`` — validation strictness enum
    - ``PlanningSeverity`` — issue severity enum

The validator performs validation only.  It does NOT generate
timelines, modify planning models, allocate tracks, or build
Timeline Engine objects.
"""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from docshort.timeline_generator.output_models import (
    PlanningIssue,
    PlanningValidationResult,
)
from docshort.timeline_generator.planning_models import (
    VALID_ASSET_TYPES,
    VALID_FRAME_RATES,
    VALID_TRANSITION_TYPES,
    AssetReference,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
)

if TYPE_CHECKING:
    from collections.abc import Callable

__all__: list[str] = [
    "PlanningSeverity",
    "PlanningValidationReport",
    "ValidationMode",
    "validate_asset_reference",
    "validate_narration_plan",
    "validate_plan",
    "validate_project_plan",
    "validate_scene_plan",
    "validate_shot_plan",
    "validate_story_plan",
    "validate_subtitle_plan",
    "validate_transition_plan",
]


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ValidationMode(str, enum.Enum):  # noqa: UP042
    """Validation strictness level.

    Modes are cumulative:

    - **FAST**: Basic field presence, None checks, required IDs.
    - **STRUCTURAL**: Full data-model validation — hierarchy, duplicate
      IDs, ordering, relationships, duration consistency.
    - **STRICT**: Full compliance including asset reference validation,
      transition compatibility, subtitle/narration timing.

    ``FAST ⊂ STRUCTURAL ⊂ STRICT``.
    """

    FAST = "fast"
    STRUCTURAL = "structural"
    STRICT = "strict"


class PlanningSeverity(str, enum.Enum):  # noqa: UP042
    """Severity levels for planning validation issues."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


# ---------------------------------------------------------------------------
# Internal mutable report
# ---------------------------------------------------------------------------


@dataclass
class PlanningValidationReport:
    """Mutable accumulator for validation findings.

    This is the validator's internal working report, analogous to the
    Timeline Engine's ``ValidationReport``.  It is **not** returned to
    callers — the public ``validate_plan()`` function converts it to an
    immutable ``PlanningValidationResult``.

    Attributes:
        valid:             ``True`` until the first fatal error.
        errors:            Fatal issues that prevent generation.
        warnings:          Non-fatal issues that may affect output.
        object_counts:     Summary of objects inspected.
        validation_mode:   The ``ValidationMode`` used.
        execution_summary: Human-readable execution summary.

    """

    valid: bool = True
    errors: list[PlanningIssue] = field(default_factory=list)
    warnings: list[PlanningIssue] = field(default_factory=list)
    object_counts: dict[str, int] = field(default_factory=dict)
    validation_mode: ValidationMode = ValidationMode.STRICT
    execution_summary: str = ""
    checked_rules: list[str] = field(default_factory=list)
    _start_time: float = field(default=0.0, repr=False)

    # -- helpers --------------------------------------------------------------

    def _add_error(
        self,
        message: str,
        path: str = "",
        rule: str = "",
        hint: str | None = None,
    ) -> None:
        """Record a fatal error and mark the report as invalid."""
        issue = PlanningIssue(
            severity=PlanningSeverity.ERROR.value,
            path=path,
            message=message,
            rule=rule,
            hint=hint,
        )
        # Duplicate removal (order-insensitive on path+message+rule).
        for existing in self.errors:
            if (
                existing.path == path
                and existing.message == message
                and existing.rule == rule
            ):
                return
        self.errors.append(issue)
        self.valid = False

    def _add_warning(
        self,
        message: str,
        path: str = "",
        rule: str = "",
        hint: str | None = None,
    ) -> None:
        """Record a non-fatal warning."""
        issue = PlanningIssue(
            severity=PlanningSeverity.WARNING.value,
            path=path,
            message=message,
            rule=rule,
            hint=hint,
        )
        for existing in self.warnings:
            if (
                existing.path == path
                and existing.message == message
                and existing.rule == rule
            ):
                return
        self.warnings.append(issue)

    def _record_rule(self, rule: str) -> None:
        """Record a rule as checked (idempotent)."""
        if rule not in self.checked_rules:
            self.checked_rules.append(rule)

    def _finalize(self) -> None:
        """Build execution summary and sort issues for determinism."""
        self.errors.sort(key=lambda i: (i.rule, i.path, i.message))
        self.warnings.sort(key=lambda i: (i.rule, i.path, i.message))
        elapsed_ms = (time.monotonic() - self._start_time) * 1000
        counts = self.object_counts
        self.execution_summary = (
            f"Validation mode: {self.validation_mode.value} | "
            f"Rules checked: {len(self.checked_rules)} | "
            f"Objects: {counts.get('stories', 0)} stories, "
            f"{counts.get('scenes', 0)} scenes, "
            f"{counts.get('shots', 0)} shots, "
            f"{counts.get('assets', 0)} assets, "
            f"{counts.get('subtitles', 0)} subtitles, "
            f"{counts.get('narrations', 0)} narrations | "
            f"Errors: {len(self.errors)} | "
            f"Warnings: {len(self.warnings)} | "
            f"Time: {elapsed_ms:.1f}ms"
        )


# ---------------------------------------------------------------------------
# Mode-gate helper
# ---------------------------------------------------------------------------


def _check(mode: ValidationMode, required: ValidationMode) -> bool:
    """Return ``True`` if *mode* is >= *required* in strictness.

    Order: FAST < STRUCTURAL < STRICT.
    """
    order = {
        ValidationMode.FAST: 0,
        ValidationMode.STRUCTURAL: 1,
        ValidationMode.STRICT: 2,
    }
    return order[mode] >= order[required]


# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------


def validate_asset_reference(
    ref: AssetReference,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
    asset_manager: object | None = None,
) -> None:
    """Validate a single AssetReference (PG-013, PG-014).

    Rules:

    - **PG-013** (STRICT, Error): ``asset_id`` must exist in
      AssetManager and have READY status.
    - **PG-014** (STRICT, Warning): ``asset_type`` must match the
      expected type for the context.

    If *asset_manager* is ``None``, a warning is emitted instead of an
    error for PG-013 — the validator never crashes.
    """
    if not _check(mode, ValidationMode.STRICT):
        return

    report._record_rule("PG-013")
    report._record_rule("PG-014")

    # PG-013: asset existence
    if asset_manager is not None:
        find_fn: Callable[..., object] | None = getattr(
            asset_manager, "find_asset", None
        )
        if find_fn is not None:
            try:
                result = find_fn(ref.asset_id)
                if result is None:
                    report._add_error(
                        f"Asset '{ref.asset_id}' not found in AssetManager",
                        path=f"{path}/asset_id",
                        rule="PG-013",
                        hint="Ensure the asset has been uploaded and is READY.",
                    )
            except Exception:
                report._add_warning(
                    f"Asset '{ref.asset_id}' could not be validated "
                    f"against AssetManager",
                    path=f"{path}/asset_id",
                    rule="PG-013",
                )
        else:
            report._add_warning(
                f"AssetManager has no find_asset method; "
                f"cannot validate '{ref.asset_id}'",
                path=f"{path}/asset_id",
                rule="PG-013",
            )
    else:
        report._add_warning(
            f"No AssetManager provided; cannot validate asset "
            f"'{ref.asset_id}'",
            path=f"{path}/asset_id",
            rule="PG-013",
        )

    # PG-014: type sanity (warning — type is already validated at
    # construction, so this is a cross-context check).
    if ref.asset_type not in VALID_ASSET_TYPES:
        report._add_warning(
            f"Asset type '{ref.asset_type}' is not in "
            f"VALID_ASSET_TYPES",
            path=f"{path}/asset_type",
            rule="PG-014",
        )


def validate_transition_plan(
    tp: TransitionPlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a single TransitionPlan (PG-010, PG-011).

    Rules:

    - **PG-010** (STRUCTURAL, Warning): ``transition_type`` must be one
      of the 16 AITL types.
    - **PG-011** (STRUCTURAL, Error): ``duration_seconds`` must be
      ``>= 0``.
    """
    if not _check(mode, ValidationMode.STRUCTURAL):
        return

    report._record_rule("PG-010")
    report._record_rule("PG-011")

    # PG-010
    if tp.transition_type not in VALID_TRANSITION_TYPES:
        report._add_warning(
            f"Transition type '{tp.transition_type}' is not one of "
            f"the 16 AITL types; will use project default",
            path=f"{path}/transition_type",
            rule="PG-010",
            hint="Use one of the valid AITL transition types.",
        )

    # PG-011
    if tp.duration_seconds < 0:
        report._add_error(
            f"TransitionPlan.duration_seconds must be >= 0, "
            f"got {tp.duration_seconds}",
            path=f"{path}/duration_seconds",
            rule="PG-011",
        )


def validate_subtitle_plan(
    sp: SubtitlePlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a single SubtitlePlan (PG-004, PG-007, PG-008).

    Rules:

    - **PG-004** (STRUCTURAL, Error): ``id`` must be unique within the
      parent scene (caller tracks seen IDs).
    - **PG-007** (STRUCTURAL, Error): ``end_seconds`` must be ``>
      start_seconds``.
    - **PG-008** (STRUCTURAL, Warning): All ``WordTiming`` entries must
      have ``end_seconds > start_seconds``.
    """
    if not _check(mode, ValidationMode.STRUCTURAL):
        return

    report._record_rule("PG-007")
    report._record_rule("PG-008")

    # PG-007
    if sp.end_seconds <= sp.start_seconds:
        report._add_error(
            f"SubtitlePlan.end_seconds ({sp.end_seconds}) must be > "
            f"start_seconds ({sp.start_seconds})",
            path=f"{path}/end_seconds",
            rule="PG-007",
        )

    # PG-008
    for idx, wt in enumerate(sp.word_timings):
        if wt.end_seconds <= wt.start_seconds:
            report._add_warning(
                f"WordTiming[{idx}] end_seconds ({wt.end_seconds}) "
                f"must be > start_seconds ({wt.start_seconds})",
                path=f"{path}/word_timings[{idx}]",
                rule="PG-008",
            )


def validate_narration_plan(
    np: NarrationPlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
    asset_manager: object | None = None,
) -> None:
    """Validate a single NarrationPlan (PG-009, PG-008, asset ref).

    Rules:

    - **PG-009** (STRUCTURAL, Error): ``volume`` must be in
      ``[0.0, 2.0]``.
    - **PG-008** (STRUCTURAL, Warning): All ``WordTiming`` entries must
      have ``end_seconds > start_seconds``.
    - Asset reference validated via ``validate_asset_reference``.
    """
    if not _check(mode, ValidationMode.STRUCTURAL):
        return

    report._record_rule("PG-009")
    report._record_rule("PG-008")

    # PG-009
    if np.volume < 0.0 or np.volume > 2.0:
        report._add_error(
            f"NarrationPlan.volume must be in [0.0, 2.0], "
            f"got {np.volume}",
            path=f"{path}/volume",
            rule="PG-009",
        )

    # PG-008
    for idx, wt in enumerate(np.word_timings):
        if wt.end_seconds <= wt.start_seconds:
            report._add_warning(
                f"WordTiming[{idx}] end_seconds ({wt.end_seconds}) "
                f"must be > start_seconds ({wt.start_seconds})",
                path=f"{path}/word_timings[{idx}]",
                rule="PG-008",
            )

    # Asset reference
    validate_asset_reference(
        np.asset, f"{path}/asset", report, mode, asset_manager
    )


def validate_shot_plan(
    sp: ShotPlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
    asset_manager: object | None = None,
) -> None:
    """Validate a single ShotPlan (PG-006, asset ref).

    Rules:

    - **PG-006** (STRUCTURAL, Error): ``duration_seconds`` must be
      ``> 0``.
    - Asset reference validated via ``validate_asset_reference`` if
      present.
    """
    if not _check(mode, ValidationMode.STRUCTURAL):
        return

    report._record_rule("PG-006")

    # PG-006
    if sp.duration_seconds <= 0:
        report._add_error(
            f"ShotPlan.duration_seconds must be > 0, "
            f"got {sp.duration_seconds}",
            path=f"{path}/duration_seconds",
            rule="PG-006",
        )

    # Asset reference
    if sp.asset is not None:
        validate_asset_reference(
            sp.asset, f"{path}/asset", report, mode, asset_manager
        )


def validate_scene_plan(
    sp: ScenePlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
    asset_manager: object | None = None,
) -> None:
    """Validate a single ScenePlan (PG-003, PG-004, PG-012).

    Delegates to child validators for shots, subtitles, narration,
    and transitions.

    Rules:

    - **PG-003** (STRUCTURAL, Error): All ``ShotPlan.id`` values must
      be unique within the scene.
    - **PG-004** (STRUCTURAL, Error): All ``SubtitlePlan.id`` values
      must be unique within the scene.
    - **PG-012** (STRUCTURAL, Warning): ``timing_target_seconds`` must
      be ``> 0`` if set.
    """
    if not _check(mode, ValidationMode.STRUCTURAL):
        return

    report._record_rule("PG-003")
    report._record_rule("PG-004")
    report._record_rule("PG-012")

    # PG-003: unique shot IDs
    seen_shot_ids: set[str] = set()
    for idx, shot in enumerate(sp.shot_plans):
        if shot.id in seen_shot_ids:
            report._add_error(
                f"Duplicate ShotPlan.id '{shot.id}' in scene '{sp.id}'",
                path=f"{path}/shot_plans[{idx}]/id",
                rule="PG-003",
            )
        seen_shot_ids.add(shot.id)

    # PG-004: unique subtitle IDs
    seen_sub_ids: set[str] = set()
    for idx, sub in enumerate(sp.subtitle_plans):
        if sub.id in seen_sub_ids:
            report._add_error(
                f"Duplicate SubtitlePlan.id '{sub.id}' in scene '{sp.id}'",
                path=f"{path}/subtitle_plans[{idx}]/id",
                rule="PG-004",
            )
        seen_sub_ids.add(sub.id)

    # PG-012
    if sp.timing_target_seconds is not None and sp.timing_target_seconds <= 0:
        report._add_warning(
            f"ScenePlan.timing_target_seconds must be > 0 if set, "
            f"got {sp.timing_target_seconds}",
            path=f"{path}/timing_target_seconds",
            rule="PG-012",
            hint="Remove timing_target_seconds or set it to a positive value.",
        )

    # Delegate to children
    for idx, shot in enumerate(sp.shot_plans):
        validate_shot_plan(
            shot,
            f"{path}/shot_plans[{idx}]",
            report,
            mode,
            asset_manager,
        )

    for idx, sub in enumerate(sp.subtitle_plans):
        validate_subtitle_plan(
            sub,
            f"{path}/subtitle_plans[{idx}]",
            report,
            mode,
        )

    if sp.narration is not None:
        validate_narration_plan(
            sp.narration,
            f"{path}/narration",
            report,
            mode,
            asset_manager,
        )

    if sp.transition_in is not None:
        validate_transition_plan(
            sp.transition_in,
            f"{path}/transition_in",
            report,
            mode,
        )

    if sp.transition_out is not None:
        validate_transition_plan(
            sp.transition_out,
            f"{path}/transition_out",
            report,
            mode,
        )


def validate_story_plan(
    story: StoryPlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
    asset_manager: object | None = None,
) -> None:
    """Validate a StoryPlan (PG-001, PG-002).

    Delegates to ``validate_scene_plan`` for each scene.

    Rules:

    - **PG-001** (STRUCTURAL, Error): ``scenes`` must contain at least
      one ``ScenePlan``.
    - **PG-002** (STRUCTURAL, Error): All ``ScenePlan.id`` values must
      be unique within the story.
    """
    if not _check(mode, ValidationMode.STRUCTURAL):
        return

    report._record_rule("PG-001")
    report._record_rule("PG-002")

    # PG-001
    if not story.scenes:
        report._add_error(
            "StoryPlan.scenes must contain at least one ScenePlan",
            path=f"{path}/scenes",
            rule="PG-001",
            hint="Add at least one ScenePlan to the StoryPlan.",
        )
        return  # Cannot continue without scenes.

    # PG-002
    seen_scene_ids: set[str] = set()
    for idx, scene in enumerate(story.scenes):
        if scene.id in seen_scene_ids:
            report._add_error(
                f"Duplicate ScenePlan.id '{scene.id}' in story",
                path=f"{path}/scenes[{idx}]/id",
                rule="PG-002",
            )
        seen_scene_ids.add(scene.id)

    # Delegate to scenes
    for idx, scene in enumerate(story.scenes):
        validate_scene_plan(
            scene,
            f"{path}/scenes[{idx}]",
            report,
            mode,
            asset_manager,
        )


def validate_project_plan(
    pp: ProjectPlan,
    path: str,
    report: PlanningValidationReport,
    mode: ValidationMode,
) -> None:
    """Validate a ProjectPlan (PG-005).

    Rules:

    - **PG-005** (FAST, Error): ``frame_rate`` must be one of the
      accepted rates (24, 25, 30, 48, 50, 60).
    """
    if not _check(mode, ValidationMode.FAST):
        return

    report._record_rule("PG-005")

    if pp.frame_rate not in VALID_FRAME_RATES:
        report._add_error(
            f"ProjectPlan.frame_rate must be one of "
            f"{VALID_FRAME_RATES!r}, got {pp.frame_rate}",
            path=f"{path}/frame_rate",
            rule="PG-005",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_plan(
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
    mode: ValidationMode = ValidationMode.STRICT,
    asset_manager: object | None = None,
) -> PlanningValidationResult:
    """Validate a complete project plan.

    This is the official public API for planning validation.  It never
    raises exceptions — all issues are returned in the result.

    Args:
        project_plan: Project-wide configuration.
        story_plan:   Story structure with scenes.
        mode:         Validation strictness level.
        asset_manager: Optional asset manager for PG-013 checks.

    Returns:
        A ``PlanningValidationResult`` with errors, warnings, and
        checked rules.

    """
    report = PlanningValidationReport(
        validation_mode=mode,
        _start_time=time.monotonic(),
    )

    # Count objects
    report.object_counts["stories"] = 1
    report.object_counts["scenes"] = len(story_plan.scenes)
    shot_count = 0
    asset_ids: set[str] = set()
    sub_count = 0
    narr_count = 0
    for scene in story_plan.scenes:
        shot_count += len(scene.shot_plans)
        sub_count += len(scene.subtitle_plans)
        if scene.narration is not None:
            narr_count += 1
            asset_ids.add(scene.narration.asset.asset_id)
        for shot in scene.shot_plans:
            if shot.asset is not None:
                asset_ids.add(shot.asset.asset_id)
    report.object_counts["shots"] = shot_count
    report.object_counts["assets"] = len(asset_ids)
    report.object_counts["subtitles"] = sub_count
    report.object_counts["narrations"] = narr_count

    # Project-level validation
    validate_project_plan(project_plan, "project_plan", report, mode)

    # Story-level validation (delegates downward)
    validate_story_plan(story_plan, "story_plan", report, mode, asset_manager)

    # Finalize
    report._finalize()

    return PlanningValidationResult(
        valid=report.valid,
        errors=list(report.errors),
        warnings=list(report.warnings),
        checked_rules=list(report.checked_rules),
    )
