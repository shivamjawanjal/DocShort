"""SceneStage - Stage 5: Scene-level validation.

Checks:

- Scene duration is valid (non-zero, non-negative) (C-001)
- Scene has at least one track (C-002)
- Scene transitions do not overlap (C-003)

Each scene in the timeline must have a valid duration and at least one
track.  Transition metadata is checked for overlapping time ranges.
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
# SceneStage
# ---------------------------------------------------------------------------


class SceneStage:
    """Stage 5: Scene-level validation.

    Checks:

    - Scene duration is valid (non-zero, non-negative) (C-001)
    - Scene has at least one track (C-002)
    - Scene transitions do not overlap (C-003)
    """

    name: str = "scene"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register scene validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="C-001",
                    title="Scene duration invalid",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.SCENE,
                    default_message=("Scene '{scene_id}' has zero or negative duration."),
                    stage_name="scene",
                ),
                ValidationRule(
                    code="C-002",
                    title="Scene has no tracks",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.SCENE,
                    default_message=("Scene '{scene_id}' has zero tracks."),
                    stage_name="scene",
                ),
                ValidationRule(
                    code="C-003",
                    title="Scene transitions overlap",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.SCENE,
                    default_message=("Transitions in scene '{scene_id}' overlap at time {time}."),
                    stage_name="scene",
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
        """Run scene-level validation.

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

        for idx, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                continue

            scene_id: str = scene.get("id", f"scene-{idx}")
            scene_path = _get_json_path("scenes", idx, "timeline")

            # -- C-001: Duration validity --
            _check_scene_duration(scene, scene_id, scene_path, issues)

            # -- C-002: Track presence --
            _check_scene_tracks(scene, scene_id, scene_path, issues)

            # -- C-003: Transition overlap --
            _check_transition_overlap(scene, scene_id, scene_path, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_scene_duration(
    scene: dict[str, Any],
    scene_id: str,
    scene_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that a scene has a valid (positive) duration (C-001).

    The duration can be either:

    - A number directly (``scene.duration``)
    - A dict with a ``value`` key (``scene.duration.value``)

    Args:
        scene:     The scene dict.
        scene_id:  The scene identifier.
        scene_path: JSON-path to the scene.
        issues:    The accumulated issues list.

    """
    duration: Any = scene.get("duration")

    duration_val: float | None = None
    if isinstance(duration, (int, float)):
        duration_val = float(duration)
    elif isinstance(duration, dict):
        raw_val: Any = duration.get("value")
        if isinstance(raw_val, (int, float)):
            duration_val = float(raw_val)

    if duration_val is None:
        # No duration set — this may be intentional (auto-computed).
        # Only flag if explicitly zero or negative.
        return

    if duration_val <= 0:
        _add_issue(
            issues=issues,
            code="C-001",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.SCENE,
            message=f"Scene '{scene_id}' has zero or negative duration.",
            path=f"{scene_path}/duration",
            recommendation="Set a positive duration value.",
            blocking=True,
        )


def _check_scene_tracks(
    scene: dict[str, Any],
    scene_id: str,
    scene_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that a scene has at least one track (C-002).

    Args:
        scene:     The scene dict.
        scene_id:  The scene identifier.
        scene_path: JSON-path to the scene.
        issues:    The accumulated issues list.

    """
    tracks: Any = scene.get("tracks")

    if not isinstance(tracks, list) or len(tracks) == 0:
        _add_issue(
            issues=issues,
            code="C-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.SCENE,
            message=f"Scene '{scene_id}' has zero tracks.",
            path=f"{scene_path}/tracks",
            recommendation="Add at least one track to the scene.",
        )


def _check_transition_overlap(
    scene: dict[str, Any],
    scene_id: str,
    scene_path: str,
    issues: list[ValidationIssue],
) -> None:
    """Check that scene transitions do not overlap (C-003).

    Transitions are read from ``scene.transitions`` (a list of dicts
    with ``start`` and ``end`` keys, both numeric).

    Adjacent transitions overlap if ``transition[i].end > transition[i+1].start``.

    Args:
        scene:     The scene dict.
        scene_id:  The scene identifier.
        scene_path: JSON-path to the scene.
        issues:    The accumulated issues list.

    """
    transitions: Any = scene.get("transitions")
    if not isinstance(transitions, list) or len(transitions) < 2:
        return

    # Parse transition time ranges.
    ranges: list[tuple[float, float]] = []
    for tr in transitions:
        if not isinstance(tr, dict):
            continue
        start_val: Any = tr.get("start")
        end_val: Any = tr.get("end")
        if isinstance(start_val, (int, float)) and isinstance(end_val, (int, float)):
            ranges.append((float(start_val), float(end_val)))

    # Check adjacent pairs for overlap.
    for i in range(len(ranges) - 1):
        _end_current = ranges[i][1]
        _start_next = ranges[i + 1][0]
        if _end_current > _start_next:
            _add_issue(
                issues=issues,
                code="C-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.SCENE,
                message=(f"Transitions in scene '{scene_id}' overlap at time {_start_next}."),
                path=f"{scene_path}/transitions",
                recommendation=("Adjust transition time ranges to avoid overlap."),
            )
            # Report only the first overlap per scene.
            break
