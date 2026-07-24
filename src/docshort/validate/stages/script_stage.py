"""ScriptStage - Stage 4: Script/narration structure validation.

Checks:

- Scene narration text is present and non-empty (SC-001)
- Total duration is within target bounds (SC-002)
- Minimum scene count is met (SC-003)

The ``script`` section of an AITL project defines the scenes and their
narration.  Each scene must have narration text so that the timeline and
narration stages can produce valid output.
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
from docshort.validate.validator import _add_issue

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Default minimum number of scenes (configurable via options).
_DEFAULT_MIN_SCENES: int = 1

#: Tolerance for duration deviation from target (20%).
_DURATION_TOLERANCE: float = 0.20


# ---------------------------------------------------------------------------
# ScriptStage
# ---------------------------------------------------------------------------


class ScriptStage:
    """Stage 4: Script/narration structure validation.

    Checks:

    - Scene narration text is present and non-empty (SC-001)
    - Total duration is within target bounds (SC-002)
    - Minimum scene count is met (SC-003)
    """

    name: str = "script"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register script validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="SC-001",
                    title="Scene missing narration text",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.SCRIPT,
                    default_message=("Scene '{scene_id}' has no narration or empty narration."),
                    stage_name="script",
                ),
                ValidationRule(
                    code="SC-002",
                    title="Total duration outside target",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.SCRIPT,
                    default_message=(
                        "Total duration {actual}s differs from target "
                        "{target}s by more than {tolerance}%."
                    ),
                    stage_name="script",
                ),
                ValidationRule(
                    code="SC-003",
                    title="Minimum scene count not met",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.SCRIPT,
                    default_message=("Script has {count} scene(s), minimum required is {minimum}."),
                    stage_name="script",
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
        """Run script-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw
        script: Any = data.get("script")

        if not isinstance(script, dict):
            return

        # -- SC-002: Duration bounds (checked independently of scenes) --
        _check_duration_bounds(script, issues)

        scenes: Any = script.get("scenes")
        if not isinstance(scenes, list):
            return

        # -- SC-001: Narration text present --
        _check_narration_text(scenes, issues)

        # -- SC-003: Minimum scene count --
        _check_scene_count(scenes, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_narration_text(
    scenes: list[Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that each scene has narration text (SC-001).

    A scene is considered to have narration if it has a ``narration``
    key whose value is a non-empty string.

    Args:
        scenes: The script scenes list.
        issues: The accumulated issues list.

    """
    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue

        scene_id: str = scene.get("id", f"scene-{idx}")
        narration: Any = scene.get("narration")

        if not isinstance(narration, str) or not narration.strip():
            _add_issue(
                issues=issues,
                code="SC-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.SCRIPT,
                message=(f"Scene '{scene_id}' has no narration or empty narration."),
                path=f"script/scenes[{idx}]/narration",
                recommendation="Add narration text to the scene.",
            )


def _check_duration_bounds(
    script: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that total duration is within target bounds (SC-002).

    The target duration is read from ``script.target_duration`` (in
    seconds).  The actual duration is read from ``script.total_duration``.
    If the deviation exceeds 20%, a warning is raised.

    Args:
        script: The script section dict.
        issues: The accumulated issues list.

    """
    target: Any = script.get("target_duration")
    actual: Any = script.get("total_duration")

    if target is None or actual is None:
        return

    try:
        target_val = float(target)
        actual_val = float(actual)
    except (TypeError, ValueError):
        return

    if target_val <= 0:
        return

    deviation = abs(actual_val - target_val) / target_val
    if deviation > _DURATION_TOLERANCE:
        _add_issue(
            issues=issues,
            code="SC-002",
            severity=ValidationSeverity.WARNING,
            category=ValidationCategory.SCRIPT,
            message=(
                f"Total duration {actual_val}s differs from target "
                f"{target_val}s by more than "
                f"{int(_DURATION_TOLERANCE * 100)}%."
            ),
            path="script/total_duration",
            recommendation=(f"Adjust scene durations to bring total closer to {target_val}s."),
        )


def _check_scene_count(
    scenes: list[Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that minimum scene count is met (SC-003).

    Args:
        scenes: The script scenes list.
        issues: The accumulated issues list.

    """
    count = len(scenes)
    if count < _DEFAULT_MIN_SCENES:
        _add_issue(
            issues=issues,
            code="SC-003",
            severity=ValidationSeverity.WARNING,
            category=ValidationCategory.SCRIPT,
            message=(f"Script has {count} scene(s), minimum required is {_DEFAULT_MIN_SCENES}."),
            path="script/scenes",
            recommendation=(f"Add at least {_DEFAULT_MIN_SCENES - count} more scene(s)."),
        )
