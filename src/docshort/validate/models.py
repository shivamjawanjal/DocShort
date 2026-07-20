"""Data models for the AITL Validator.

This module defines the enums, frozen dataclasses, and the
``NormalizedProject`` class used throughout the validation pipeline.

Design:

    - All models are frozen dataclasses (immutable).
    - All models implement ``to_dict()`` / ``from_dict()`` where appropriate.
    - ``__post_init__`` performs basic field validation.
    - ``NormalizedProject`` wraps typed models or dicts into a read-only view.

Models::

    Enums:
        ValidationSeverity  — INFO, WARNING, ERROR, CRITICAL
        ValidationCategory  — project, workflow, script, scene, ...
        ValidationMode      — QUICK, NORMAL, STRICT
        ValidationStatus    — PASS, WARN, FAIL, BLOCKED
        ExportReadiness     — NOT_READY, RENDERABLE, PUBLISHABLE

    Frozen dataclasses:
        ValidationRule      — single rule definition
        ValidationIssue     — single validation finding
        ValidationSummary   — summary statistics
        ValidationReport    — complete validation result
        ValidationRequest   — input request

    Internal:
        NormalizedProject   — read-only normalized project view
"""

from __future__ import annotations

import copy
import enum
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

# ---------------------------------------------------------------------------
# Typing protocol for typed project models
# ---------------------------------------------------------------------------


@runtime_checkable
class AITLProject(Protocol):
    """Protocol for typed AITL project models.

    Any object that implements ``to_dict() -> dict[str, Any]`` satisfies
    this protocol.  This allows the validator to accept both typed project
    models and plain dictionaries without coupling to a specific model class.
    """

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project model to a dictionary."""
        ...


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ValidationSeverity(str, enum.Enum):  # noqa: UP042
    """Severity of a validation issue.

    Levels are ordered by severity (ascending):
    ``INFO < WARNING < ERROR < CRITICAL``
    """

    INFO = "info"
    """Informational observation. No action required."""
    WARNING = "warning"
    """Non-blocking issue. The project may still be valid but degraded."""
    ERROR = "error"
    """Blocking issue. The project should not be exported without review."""
    CRITICAL = "critical"
    """Fatal issue. The project cannot be exported."""


class ValidationCategory(str, enum.Enum):  # noqa: UP042
    """Functional domain of a validation issue."""

    PROJECT = "project"
    """Project-level structure and metadata."""
    WORKFLOW = "workflow"
    """Workflow integrity and stage completeness."""
    SCRIPT = "script"
    """Script/scene narration structure."""
    SCENE = "scene"
    """Scene-level timing, transitions, and composition."""
    TIMELINE = "timeline"
    """Timeline integrity, segment ordering, track compatibility."""
    NARRATION = "narration"
    """Narration consistency with scenes and timing."""
    ASSET = "asset"
    """Asset references, URI validity, checksums."""
    RENDERER = "renderer"
    """Render configuration and export readiness."""
    CACHE = "cache"
    """Cache consistency and staleness."""
    METADATA = "metadata"
    """Metadata completeness and format."""
    CROSS_REFERENCE = "cross_reference"
    """Cross-module reference integrity."""
    EXPORT = "export"
    """Export readiness checks."""
    STRUCTURE = "structure"
    """Root layout, schema version, duplicate IDs."""


class ValidationMode(str, enum.Enum):  # noqa: UP042
    """Validation strictness level.

    Modes are cumulative — each includes all checks from the previous mode.
    """

    QUICK = "quick"
    """Quick structural checks only.

    Stages enabled:
    - Project, Structure, Workflow, Script

    Stages SKIPPED:
    - Scene, Timeline, Narration, Asset, Renderer, CrossRef, Export, Cache
    """
    NORMAL = "normal"
    """All standard validation.

    Stages enabled:
    - Project, Structure, Workflow, Script
    - Scene, Timeline, Narration, Asset, Renderer

    Stages SKIPPED:
    - CrossRef, Export, Cache
    """
    STRICT = "strict"
    """All validation including expensive checks.

    Stages enabled:
    - All NORMAL stages
    - CrossRef, Export, Cache
    """


class ValidationStatus(str, enum.Enum):  # noqa: UP042
    """Overall validation outcome."""

    PASS = "pass"
    """No issues above WARNING severity."""
    WARN = "warn"
    """No CRITICAL or ERROR issues; WARNING issues present."""
    FAIL = "fail"
    """One or more ERROR issues present."""
    BLOCKED = "blocked"
    """One or more CRITICAL issues present. Project cannot proceed."""


class ExportReadiness(str, enum.Enum):  # noqa: UP042
    """Export readiness classification.

    Levels are ordered (ascending):
    ``NOT_READY < RENDERABLE < PUBLISHABLE``
    """

    NOT_READY = "not_ready"
    """Project has CRITICAL or ERROR issues. Must be fixed before export."""
    RENDERABLE = "renderable"
    """Can be rendered for preview. May have WARNING issues."""
    PUBLISHABLE = "publishable"
    """Meets all quality bars. Ready for final export and distribution."""


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ValidationRule:
    """A single validation rule definition.

    Rules are registered in the ``RuleRegistry`` and referenced by
    ``ValidationIssue``.

    Attributes:
        code:            Unique rule identifier (e.g. ``"P-001"``).
        title:           Short human-readable title.
        severity:        Default severity when this rule is violated.
        category:        Functional domain of the rule.
        default_message: Template for the default error message.
        description:     Longer description of what this rule checks.
        stage_name:      Name of the ``ValidationStage`` that owns this rule.

    """

    code: str
    title: str
    severity: ValidationSeverity
    category: ValidationCategory
    default_message: str
    description: str = ""
    stage_name: str = ""

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.code:
            raise ValueError("ValidationRule.code must be non-empty.")
        if not self.title:
            raise ValueError("ValidationRule.title must be non-empty.")
        if not self.default_message:
            raise ValueError("ValidationRule.default_message must be non-empty.")


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation finding.

    Attributes:
        code:           Rule code this issue belongs to (e.g. ``"P-001"``).
        severity:       Severity level.
        category:       Functional domain of the issue.
        message:        Human-readable description of the issue.
        module:         Source module name (e.g. ``"timeline"``).
        path:           JSON-path string identifying the offending location.
        location:       Optional dict with precise location info.
        recommendation: Optional suggested fix.
        fix_hint:       Optional hint for automatic repair tools. The validator
                        NEVER performs automatic repair.
        recoverable:    Whether the issue can be fixed programmatically.
        blocking:       Whether this issue prevents export.
        rule_ref:       Optional reference to documentation (URL or rule code).

    """

    code: str
    severity: ValidationSeverity
    category: ValidationCategory
    message: str
    module: str = ""
    path: str = ""
    location: dict[str, Any] | None = None
    recommendation: str | None = None
    fix_hint: str | None = None
    recoverable: bool = True
    blocking: bool = False
    rule_ref: str | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.message:
            raise ValueError("ValidationIssue.message must be non-empty.")
        if not self.code:
            raise ValueError("ValidationIssue.code must be set.")


@dataclass(frozen=True)
class ValidationSummary:
    """Summary statistics for a validation run.

    Attributes:
        total_issues:      Total number of issues found.
        by_severity:       Dict mapping severity to count.
        by_category:       Dict mapping category to count.
        by_module:         Dict mapping module name to count.
        object_counts:     Dict mapping object type to count.
        validated_items:   Number of items validated across all stages.
        checked_rules:     Number of rules checked during this run.
        schema_version:    The AITL schema version detected in the document.
        validation_mode:   The ``ValidationMode`` used.
        execution_time_ms: Wall-clock time in milliseconds.

    """

    total_issues: int = 0
    by_severity: dict[str, int] = field(
        default_factory=lambda: {
            "info": 0,
            "warning": 0,
            "error": 0,
            "critical": 0,
        }
    )
    by_category: dict[str, int] = field(default_factory=dict)
    by_module: dict[str, int] = field(default_factory=dict)
    object_counts: dict[str, int] = field(default_factory=dict)
    validated_items: int = 0
    checked_rules: int = 0
    schema_version: str = ""
    validation_mode: str = "normal"
    execution_time_ms: float = 0.0


@dataclass(frozen=True)
class ValidationReport:
    """Complete result of an AITL validation run.

    Attributes:
        valid:         ``True`` if status is ``PASS`` or ``WARN``.
        status:        Overall validation status.
        issues:        All issues found, in discovery order.
        summary:       Statistical summary of the validation run.
        export_ready:  Export readiness classification.
        request:       The original ``ValidationRequest`` (for traceability).

    """

    valid: bool = True
    status: ValidationStatus = ValidationStatus.PASS
    issues: tuple[ValidationIssue, ...] = ()
    summary: ValidationSummary = field(default_factory=ValidationSummary)
    export_ready: ExportReadiness = ExportReadiness.PUBLISHABLE
    request: ValidationRequest | None = None

    def __post_init__(self) -> None:
        """Ensure ``valid`` field is consistent with ``status``."""
        object.__setattr__(
            self,
            "valid",
            self.status in (ValidationStatus.PASS, ValidationStatus.WARN),
        )


@dataclass(frozen=True)
class ValidationRequest:
    """Input to the AITL Validator.

    Accepts both typed project models (``AITLProject``) and plain
    dictionaries (``Mapping[str, Any]``).  The validator normalizes
    either form into a read-only representation internally.  The
    caller's original object is never mutated.

    Attributes:
        project:  The AITL project document (typed model or plain dict).
        mode:     Validation strictness level (default: ``NORMAL``).
        options:  Optional dict for future extensibility.
        metadata: Optional caller metadata (e.g. source, pipeline stage).

    """

    project: Any  # AITLProject | Mapping[str, Any]
    mode: ValidationMode = ValidationMode.NORMAL
    options: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if self.project is None:
            raise ValueError("ValidationRequest.project must not be None.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            An alphabetically-sorted dictionary with all fields.

        """
        d: dict[str, Any] = {
            "mode": self.mode.value,
        }
        if hasattr(self.project, "to_dict"):
            d["project"] = self.project.to_dict()
        else:
            d["project"] = copy.deepcopy(dict(self.project))
        if self.options is not None:
            d["options"] = copy.deepcopy(self.options)
        if self.metadata is not None:
            d["metadata"] = copy.deepcopy(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ValidationRequest:
        """Deserialize from a dictionary.

        Args:
            data: A dictionary with at least a ``project`` key.

        Returns:
            A new ``ValidationRequest`` instance.

        """
        return cls(
            project=copy.deepcopy(data["project"]),
            mode=ValidationMode(data.get("mode", "normal")),
            options=copy.deepcopy(data.get("options")),
            metadata=copy.deepcopy(data.get("metadata")),
        )


# ---------------------------------------------------------------------------
# Input normalization
# ---------------------------------------------------------------------------


class NormalizedProject:
    """Read-only normalized view of an AITL project.

    Accepts typed models (with ``to_dict()``) or plain dicts.  Provides
    dict-style access to all fields.  Never mutates the original input.

    All accessor methods return deep copies to prevent mutation leakage.
    """

    def __init__(self, source: Any) -> None:
        """Initialize from a typed model or plain dict.

        Args:
            source: An ``AITLProject``, ``Mapping[str, Any]``, or any
                    object with a ``to_dict()`` method.

        """
        self._normalized: dict[str, Any] = self._normalize(source)

    @staticmethod
    def _normalize(source: Any) -> dict[str, Any]:
        """Convert typed models to dict, validate dicts minimally.

        If ``source`` has ``to_dict()``, call it (typed model path).
        Otherwise treat as ``Mapping`` and copy (dict path).

        Args:
            source: The input project document.

        Returns:
            A deep-copied dictionary representation.

        """
        if hasattr(source, "to_dict"):
            return copy.deepcopy(source.to_dict())
        return copy.deepcopy(dict(source))

    def get(self, key: str, default: Any = None) -> Any:
        """Get a top-level field value (deep-copied).

        Args:
            key:     The field name.
            default: Default value if the key is not present.

        Returns:
            The field value (deep-copied).

        """
        return copy.deepcopy(self._normalized.get(key, default))

    @property
    def raw(self) -> dict[str, Any]:
        """Read-only access to the normalized dict (deep-copied).

        Returns:
            A deep copy of the normalized dictionary.

        """
        return copy.deepcopy(self._normalized)
