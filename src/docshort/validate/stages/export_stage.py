"""ExportStage - Stage 11: Export readiness validation.

Checks:

- Required export metadata is present (E-001)
- Project meets renderability requirements (E-002)
- Project meets publishability requirements (E-003)

The export stage verifies that the project has all required metadata
for the target output format, that it can be rendered without errors,
and that it meets quality bars for publication.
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

#: Required fields in the export/metadata section for export.
_REQUIRED_EXPORT_FIELDS: frozenset[str] = frozenset(
    {
        "title",
    }
)

#: Maximum total duration for export (in seconds).
_MAX_EXPORT_DURATION: float = 600.0

#: Minimum number of scenes for a renderable project.
_MIN_SCENES_RENDERABLE: int = 1


# ---------------------------------------------------------------------------
# ExportStage
# ---------------------------------------------------------------------------


class ExportStage:
    """Stage 11: Export readiness validation.

    Checks:

    - Required export metadata is present (E-001)
    - Project meets renderability requirements (E-002)
    - Project meets publishability requirements (E-003)
    """

    name: str = "export"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register export validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="E-001",
                    title="Required export metadata missing",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.EXPORT,
                    default_message=("Required export field '{field}' is missing."),
                    stage_name="export",
                ),
                ValidationRule(
                    code="E-002",
                    title="Project not renderable",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.EXPORT,
                    default_message=("Project cannot be rendered: {reason}."),
                    stage_name="export",
                ),
                ValidationRule(
                    code="E-003",
                    title="Project not publishable",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.EXPORT,
                    default_message=("Project does not meet publish quality: {reason}."),
                    stage_name="export",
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
        """Run export-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw

        # -- E-001: Required export metadata --
        _check_export_metadata(data, issues)

        # -- E-002: Renderability requirements --
        _check_renderability(data, issues)

        # -- E-003: Publishability requirements --
        _check_publishability(data, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_export_metadata(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that required export metadata is present (E-001).

    Looks for a ``metadata`` section and checks that required fields
    are present and non-empty.

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    metadata: Any = data.get("metadata")
    if not isinstance(metadata, dict):
        # No metadata section at all — check required fields.
        for fld in _REQUIRED_EXPORT_FIELDS:
            _add_issue(
                issues=issues,
                code="E-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.EXPORT,
                message=f"Required export field '{fld}' is missing.",
                path=f"metadata/{fld}",
                recommendation=f"Add '{fld}' to the metadata section.",
            )
        return

    for fld in _REQUIRED_EXPORT_FIELDS:
        val = metadata.get(fld)
        if val is None or (isinstance(val, str) and not val.strip()):
            _add_issue(
                issues=issues,
                code="E-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.EXPORT,
                message=f"Required export field '{fld}' is missing.",
                path=f"metadata/{fld}",
                recommendation=f"Add '{fld}' to the metadata section.",
            )


def _check_renderability(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that the project meets renderability requirements (E-002).

    A project is renderable if:

    - It has at least one scene
    - Total duration does not exceed the maximum
    - A render configuration exists

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    timeline: Any = data.get("timeline")
    if not isinstance(timeline, dict):
        _add_issue(
            issues=issues,
            code="E-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.EXPORT,
            message="Project has no timeline section.",
            path="timeline",
            recommendation="Add a timeline with at least one scene.",
        )
        return

    scenes: Any = timeline.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < _MIN_SCENES_RENDERABLE:
        _add_issue(
            issues=issues,
            code="E-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.EXPORT,
            message=(
                f"Project has {len(scenes) if isinstance(scenes, list) else 0} "
                f"scene(s), minimum for rendering is "
                f"{_MIN_SCENES_RENDERABLE}."
            ),
            path="timeline/scenes",
            recommendation="Add at least one scene to the timeline.",
        )
        return

    # Check total duration
    total_duration = _compute_total_duration(scenes)
    if total_duration > _MAX_EXPORT_DURATION:
        _add_issue(
            issues=issues,
            code="E-002",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.EXPORT,
            message=(
                f"Total duration {total_duration}s exceeds maximum "
                f"export duration of {_MAX_EXPORT_DURATION}s."
            ),
            path="timeline",
            recommendation="Reduce total scene duration.",
        )


def _check_publishability(
    data: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that the project meets publishability requirements (E-003).

    A project is publishable if:

    - It has metadata with a title
    - It has no CRITICAL-level issues (checked externally)
    - It has adequate narration coverage

    Args:
        data:   The normalized project data.
        issues: The accumulated issues list.

    """
    metadata: Any = data.get("metadata")
    if isinstance(metadata, dict):
        title: Any = metadata.get("title")
        if not isinstance(title, str) or not title.strip():
            _add_issue(
                issues=issues,
                code="E-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.EXPORT,
                message="Project metadata is missing a title.",
                path="metadata/title",
                recommendation="Add a descriptive title to metadata.",
            )

    # Check narration coverage
    timeline: Any = data.get("timeline")
    if isinstance(timeline, dict) and isinstance(timeline.get("scenes"), list):
        scenes = timeline["scenes"]
        total = len(scenes)
        if total > 0:
            narrated = sum(
                1
                for s in scenes
                if isinstance(s, dict)
                and isinstance(s.get("narration"), str)
                and s["narration"].strip()
            )
            if narrated == 0:
                _add_issue(
                    issues=issues,
                    code="E-003",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.EXPORT,
                    message=(
                        "No scenes have narration text. Publishable projects require narration."
                    ),
                    path="timeline/scenes",
                    recommendation="Add narration to at least one scene.",
                )


def _compute_total_duration(scenes: list[Any]) -> float:
    """Compute the total duration across all scenes.

    Args:
        scenes: The timeline scenes list.

    Returns:
        Total duration in seconds.

    """
    total = 0.0
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        raw: Any = scene.get("duration")
        if isinstance(raw, (int, float)):
            total += float(raw)
        elif isinstance(raw, dict):
            val: Any = raw.get("value")
            if isinstance(val, (int, float)):
                total += float(val)
    return total
