"""ProjectStage - Stage 1: Project-level validation.

Checks:

- Required top-level fields exist (``aitl_schema``, ``timeline``)
- ``aitl_schema`` version is ``"Project.1"``
- Metadata structure (recommended fields)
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
    _check_required_field,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PROJECT_REQUIRED_FIELDS: list[str] = ["aitl_schema", "timeline"]

_RECOMMENDED_METADATA: list[str] = [
    "title",
    "author",
    "description",
    "created_at",
    "export_readiness",
]


# ---------------------------------------------------------------------------
# ProjectStage
# ---------------------------------------------------------------------------


class ProjectStage:
    """Stage 1: Project-level validation.

    Checks:

    - Required top-level fields exist (``aitl_schema``, ``timeline``)
    - ``aitl_schema`` version is ``"Project.1"``
    - Metadata structure (recommended fields)
    """

    name: str = "project"

    def __init__(self, registry: RuleRegistry) -> None:
        """Register project validation rules.

        Args:
            registry: The rule registry to register rules into.

        """
        registry.register_many(
            [
                ValidationRule(
                    code="P-001",
                    title="Missing required top-level field",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.PROJECT,
                    default_message="Required top-level field '{field}' is missing.",
                    stage_name="project",
                ),
                ValidationRule(
                    code="P-002",
                    title="Unknown aitl_schema version",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.PROJECT,
                    default_message=(
                        "Unknown aitl_schema version '{version}'. Expected 'Project.1'."
                    ),
                    stage_name="project",
                ),
                ValidationRule(
                    code="P-003",
                    title="Metadata missing recommended fields",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.PROJECT,
                    default_message="Recommended field '{field}' missing from metadata.",
                    stage_name="project",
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
        """Run project-level validation.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list.
            mode:     Current validation mode.
            registry: Rule registry (unused in this stage).

        """
        if not _should_run_stage(self.name, mode):
            return

        data = project.raw

        # -- P-001: Required top-level fields --
        for fld in _PROJECT_REQUIRED_FIELDS:
            _check_required_field(
                node=data,
                field=fld,
                issues=issues,
                path="",
                category=ValidationCategory.PROJECT,
                module="project",
            )

        # -- P-002: Schema version --
        _check_schema_version(project, issues)

        # -- P-003: Metadata recommended fields --
        metadata: Any = project.get("metadata")
        if isinstance(metadata, dict) and metadata:
            _check_metadata_fields(metadata, issues)
        elif metadata is None or not isinstance(metadata, dict):
            _add_issue(
                issues=issues,
                code="P-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                message="Metadata section is missing or not a dictionary.",
                path="metadata",
                recommendation="Add a 'metadata' section with recommended fields.",
            )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_UNKNOWN_VERSION_TEMPLATE = "Unknown aitl_schema version '{version}'. Expected 'Project.1'."


def _check_schema_version(
    project: NormalizedProject,
    issues: list[ValidationIssue],
) -> str:
    """Check the ``aitl_schema`` version field.

    If the field is missing or not ``"Project.1"``, a P-002 issue is added.

    Args:
        project: The normalized project.
        issues:  The accumulated issues list.

    Returns:
        The schema version string (or ``"unknown"`` if missing).

    """
    version: Any = project.get("aitl_schema")
    if not version:
        _add_issue(
            issues=issues,
            code="P-002",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message="Missing aitl_schema version field.",
            path="aitl_schema",
        )
        return "unknown"
    version_str = str(version)
    if version_str != "Project.1":
        _add_issue(
            issues=issues,
            code="P-002",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message=_UNKNOWN_VERSION_TEMPLATE.format(version=version_str),
            path="aitl_schema",
            recommendation="Set aitl_schema to 'Project.1'.",
        )
    return version_str


def _check_metadata_fields(
    metadata: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    """Check metadata for recommended fields.

    Args:
        metadata: The metadata dictionary.
        issues:   The accumulated issues list.

    """
    for fld in _RECOMMENDED_METADATA:
        if fld not in metadata or metadata[fld] is None:
            _add_issue(
                issues=issues,
                code="P-003",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROJECT,
                message=f"Recommended field '{fld}' missing from metadata.",
                path=f"metadata/{fld}",
                recommendation=f"Add '{fld}' to metadata section.",
            )
