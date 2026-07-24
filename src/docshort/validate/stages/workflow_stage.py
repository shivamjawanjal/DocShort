"""WorkflowStage - Stage 3: Workflow integrity validation.

Checks:

- Required workflow stage outputs exist (W-001)
- Stage dependency ordering satisfied (W-002)

The ``workflow`` section of an AITL project records which pipeline stages
have produced output.  Each key is a stage name and each value is either
an AITL document (dict) or ``null`` (stage was skipped).

Required stages: ``script``, ``scene_planner``, ``timeline``, ``renderer``.

Dependency order: ``script`` -> ``scene_planner`` -> ``timeline`` ->
``renderer``.  A later stage must not be present if an earlier stage is
missing.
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

#: Stages that must have output AITL for the project to be complete.
_REQUIRED_WORKFLOW_STAGES: list[str] = [
    "script",
    "scene_planner",
    "timeline",
    "renderer",
]

#: Ordered dependency chain: each stage depends on all previous stages.
_DEPENDENCY_CHAIN: list[list[str]] = [
    ["script"],
    ["script", "scene_planner"],
    ["script", "scene_planner", "timeline"],
    ["script", "scene_planner", "timeline", "renderer"],
]


# ---------------------------------------------------------------------------
# WorkflowStage
# ---------------------------------------------------------------------------


class WorkflowStage:
    """Stage 3: Workflow integrity validation.

    Checks:

    - Required workflow stage outputs exist (W-001)
    - Stage dependency ordering satisfied (W-002)
    """

    name: str = "workflow"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register workflow validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="W-001",
                    title="Missing workflow stage output",
                    severity=ValidationSeverity.ERROR,
                    category=ValidationCategory.WORKFLOW,
                    default_message=("Required workflow stage '{stage}' has no output AITL."),
                    stage_name="workflow",
                ),
                ValidationRule(
                    code="W-002",
                    title="Stage dependency not satisfied",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.WORKFLOW,
                    default_message=(
                        "Workflow stage '{stage}' ran before its "
                        "dependency '{dependency}' completed."
                    ),
                    stage_name="workflow",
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
        """Run workflow-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw
        workflow: Any = data.get("workflow")

        # If there is no workflow section at all, skip silently.
        # Missing workflow is a project-level concern (not a W-rule).
        if not isinstance(workflow, dict):
            return

        # -- W-001: Required stage outputs --
        _check_required_outputs(workflow, issues)

        # -- W-002: Dependency ordering --
        _check_dependency_order(workflow, issues)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_required_outputs(
    workflow: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that required workflow stage outputs exist (W-001).

    A stage is considered present if its value is a non-``None`` dict
    (an AITL document).  ``None`` or missing keys are flagged.

    Args:
        workflow: The workflow section dict.
        issues:   The accumulated issues list.

    """
    for stage_name in _REQUIRED_WORKFLOW_STAGES:
        output = workflow.get(stage_name)
        if output is None or not isinstance(output, dict):
            _add_issue(
                issues=issues,
                code="W-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.WORKFLOW,
                message=(f"Required workflow stage '{stage_name}' has no output AITL."),
                path=f"workflow/{stage_name}",
                recommendation=(
                    f"Ensure the '{stage_name}' pipeline stage produces output before export."
                ),
            )


def _check_dependency_order(
    workflow: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check that workflow stages respect dependency ordering (W-002).

    For each stage in the dependency chain, if the stage is present
    (has output) but any of its dependencies are missing, a warning
    is raised.

    Args:
        workflow: The workflow section dict.
        issues:   The accumulated issues list.

    """
    for required_deps in _DEPENDENCY_CHAIN:
        # The last element in the chain is the dependent stage.
        stage_name = required_deps[-1]
        output = workflow.get(stage_name)

        if not isinstance(output, dict):
            # Stage has no output — W-001 already covers this.
            continue

        # Check each dependency except the stage itself.
        for dep_name in required_deps[:-1]:
            dep_output = workflow.get(dep_name)
            if dep_output is None or not isinstance(dep_output, dict):
                _add_issue(
                    issues=issues,
                    code="W-002",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.WORKFLOW,
                    message=(
                        f"Workflow stage '{stage_name}' ran before its "
                        f"dependency '{dep_name}' completed."
                    ),
                    path=f"workflow/{stage_name}",
                    recommendation=(f"Ensure '{dep_name}' completes before '{stage_name}' runs."),
                )
