# TASK-013: AI/TL Validator — Engineering Specification

**Status:** READY  
**Date:** 2026-07-20  
**Author:** Platform CTO  
**Version:** 2.0 (Revised after CTO Review)

---

## 1. Executive Summary

The AI/TL (AITL) Validator is the final quality gate before rendering and export. It receives a complete AITL project document — the output of the pipeline assembled by the Workflow Engine — and validates every aspect of it: project structure, root layout, metadata, timeline integrity, asset references, narration consistency, render configuration, cross-module references, timing, duration, and export readiness. The Validator never modifies data, never generates content, and never executes other modules. It accepts both typed project models (`AITLProject`) and plain dictionaries (`Mapping[str, Any]`), normalizing them internally into a read-only representation. Validation rules are managed via a `RuleRegistry` that supports future plugin-defined rules without modifying validator core code. The validation pipeline is composed of pluggable `ValidationStage` implementations ordered deterministically. The Validator produces a structured `ValidationReport` with categorized issues (INFO, WARNING, ERROR, CRITICAL) that the caller (Workflow Engine, CLI, CI pipeline) uses to decide whether to proceed, warn the user, or abort. Export readiness is classified into three levels: Ready, Renderable, Publishable. This specification defines the Validator's public API, models, exception hierarchy, rule registry, validation pipeline, stage breakdown, milestone plan, test strategy, and architecture boundaries.

---

## 2. Module Purpose

**Module name:** `docshort.validate`  
**Source path:** `src/docshort/validate/`  
**Language:** Python 3.10+  
**Layer:** Orchestration  

**Purpose:** Validate any complete AITL project document — covering every module's output — against structural, semantic, timing, asset, narration, render-readiness, cache-consistency, and cross-reference rules. Produce a deterministic, categorized, actionable report. Serve as the pre-export gate for the Workflow Engine and CLI.

---

## 3. Architecture Diagram

```
                    ┌──────────────────────────────────────┐
                    │          ValidationRequest            │
                    │  project: AITLProject | Mapping       │
                    │  mode: ValidationMode                 │
                    │  options: dict[str, Any] | None       │
                    └──────────┬───────────────────────────┘
                               │
                               ▼
                    ┌──────────────────────────────────────┐
                    │        AITLValidator.validate()       │
                    │  (Normalizes input → read-only form)  │
                    └──────────┬───────────────────────────┘
                               │
                               ▼
                    ┌──────────────────────────────────────┐
                    │         ValidationPipeline            │
                    │  runs ValidationStage[] in order      │
                    └──────────┬───────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
          │         ┌──────────┴──────────┐         │
          ▼         ▼          ▼          ▼         ▼
    ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐
    │Project │ │Structure│ │Workflow│ │ Script │ │ Scene  │
    │ Stage  │ │ Stage  │ │ Stage  │ │ Stage  │ │ Stage  │
    └────┬───┘ └────┬───┘ └────┬───┘ └────┬───┘ └────┬───┘
         │          │          │          │          │
         ▼          ▼          ▼          ▼          ▼
    ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐
    │Timeline│ │Narratio│ │ Asset  │ │Renderer│ │CrossRef│
    │ Stage  │ │ Stage  │ │ Stage  │ │ Stage  │ │ Stage  │
    └────┬───┘ └────┬───┘ └────┬───┘ └────┬───┘ └────┬───┘
         │          │          │          │          │
         ▼          ▼          ▼          ▼          ▼
    ┌────────────────────────────────────────────────────┐
    │                  SummaryStage                       │
    │  (aggregates issues, builds statistics, determines │
    │   export readiness level: Ready/Renderable/Publish) │
    └──────────────────────┬─────────────────────────────┘
                           │
                           ▼
                    ┌──────────────────────────────────────┐
                    │          ValidationReport             │
                    │  valid: bool                          │
                    │  status: ValidationStatus             │
                    │  issues: tuple[ValidationIssue, ...]  │
                    │  summary: ValidationSummary           │
                    │  export_ready: ExportReadiness        │
                    │  request: ValidationRequest           │
                    └──────────────────────────────────────┘
```

---

## 4. Public API

```python
# ---------------------------------------------------------------------------
# Core orchestration class
# ---------------------------------------------------------------------------

class AITLValidator:
    """Orchestrator for project-level AITL validation.

    Pipeline: ValidationRequest → normalize → run ValidationStage[ ] → ValidationReport

    Accepts both typed AITLProject models and plain dicts. Input is normalized
    into a read-only representation internally. The caller's original object is
    never mutated.

    Responsibilities: ONLY validation orchestration and issue aggregation.
    NEVER owns: AI, rendering, generation, caching, workflow execution.
    """

    def __init__(self, rule_registry: RuleRegistry | None = None) -> None:
        """Initialize the validator.

        If no RuleRegistry is provided, a default registry is created with
        all built-in rules registered. Callers may supply a custom registry
        with additional plugin-defined rules.

        The validator is stateless. All configuration comes from the
        ValidationRequest.
        """

    @property
    def rule_registry(self) -> RuleRegistry:
        """The RuleRegistry used by this validator instance."""

    def validate(
        self,
        request: ValidationRequest,
    ) -> ValidationReport:
        """Validate a complete AITL project document.

        Normalizes the input (project or dict) into a read-only representation.
        Runs all applicable validation stages based on the request mode.
        Accumulates issues across all stages. Never short-circuits on
        ERROR-level issues unless CRITICAL is encountered.

        Args:
            request: The validation request containing the AITL document,
                     validation mode, and optional configuration.

        Returns:
            A ValidationReport containing all issues found, a pass/fail
            verdict, summary statistics, and export readiness classification.

        Raises:
            ValidationRequestError: If the request itself is malformed.
        """

    def validate_project(
        self,
        project: AITLProject | Mapping[str, Any],
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Validate an in-memory AITL project (convenience method).

        Wraps the project in a ValidationRequest and delegates to validate().

        Args:
            project: The AITL project document (typed model or plain dict).
            mode:    Validation strictness level.
            **options: Additional options forwarded to ValidationRequest.options.

        Returns:
            A ValidationReport.
        """

    def validate_file(
        self,
        path: str | Path,
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Validate an AITL JSON file from a file path.

        Reads the file, parses JSON, wraps in a ValidationRequest, and
        delegates to validate().

        Args:
            path: Path to the .aitl.json file.
            mode: Validation strictness level.
            **options: Additional options.

        Returns:
            A ValidationReport.

        Raises:
            ValidationIOError: If the file cannot be read or parsed as JSON.
        """

    def validate_path(
        self,
        path: str | Path,
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Alias for validate_file(). Provided for API discoverability."""

    def validate_bytes(
        self,
        data: bytes,
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Validate AITL JSON from raw bytes.

        Parses the bytes as UTF-8 JSON, wraps in a ValidationRequest, and
        delegates to validate(). Useful for REST API endpoints and pipeline
        integration where the document arrives as bytes.

        Args:
            data: UTF-8 encoded JSON bytes of the AITL document.
            mode: Validation strictness level.
            **options: Additional options.

        Returns:
            A ValidationReport.

        Raises:
            ValidationIOError: If the bytes cannot be parsed as JSON.
        """


# ---------------------------------------------------------------------------
# Top-level convenience functions
# ---------------------------------------------------------------------------

def validate_project(
    project: AITLProject | Mapping[str, Any],
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Validate a complete AITL project document (convenience function).

    Creates an AITLValidator instance and calls validate_project().
    """

def validate_file(
    path: str | Path,
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Validate an AITL file from disk (convenience function)."""

def validate_path(
    path: str | Path,
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Alias for validate_file()."""

def validate_bytes(
    data: bytes,
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Validate AITL JSON from raw bytes (convenience function)."""


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------

def validate_validation_request(
    request: ValidationRequest,
) -> None:
    """Validate a ValidationRequest before processing.

    Checks:
    - project is non-None (AITLProject or Mapping)
    - mode is a known ValidationMode
    - options is None or a dict

    Raises ValidationRequestError on first failure.
    """
```

---

## 5. Models

### 5.1 Enums

```python
class ValidationSeverity(str, Enum):  # noqa: UP042
    """Severity of a validation issue.

    Levels are ordered by severity (ascending):
    INFO < WARNING < ERROR < CRITICAL
    """
    INFO = "info"
    """Informational observation. No action required."""
    WARNING = "warning"
    """Non-blocking issue. The project may still be valid but degraded."""
    ERROR = "error"
    """Blocking issue. The project should not be exported without review."""
    CRITICAL = "critical"
    """Fatal issue. The project cannot be exported."""


class ValidationCategory(str, Enum):  # noqa: UP042
    """Functional domain of a validation issue."""
    PROJECT = "project"
    WORKFLOW = "workflow"
    SCRIPT = "script"
    SCENE = "scene"
    TIMELINE = "timeline"
    NARRATION = "narration"
    ASSET = "asset"
    RENDERER = "renderer"
    CACHE = "cache"
    METADATA = "metadata"
    CROSS_REFERENCE = "cross_reference"
    EXPORT = "export"
    STRUCTURE = "structure"  # root layout, schema version, duplicate IDs


class ValidationMode(str, Enum):  # noqa: UP042
    """Validation strictness level.

    Modes are cumulative — each includes all checks from the previous mode.
    """

    QUICK = "quick"
    """Quick structural checks only.

    Stages enabled:
    - Project      (aitl_schema version, top-level field presence)
    - Structure    (root layout, duplicate IDs, malformed collections)
    - Workflow     (stage output completeness)
    - Script       (scene narration text, minimum scene count)

    Stages SKIPPED:
    - Scene        (no timing, transition checks)
    - Timeline     (no segment type compatibility, bounds checks)
    - Narration    (no word count validation)
    - Asset        (no URI/checksum validation)
    - Renderer     (no codec/resolution validation)
    - Cross-refs   (no cross-module reference validation)
    - Export       (no export readiness checks)
    - Cache        (no cache consistency checks)
    """

    NORMAL = "normal"
    """All standard validation.

    Stages enabled:
    - Project, Structure, Workflow, Script
    - Scene         (duration, tracks, transitions)
    - Timeline      (segment type compatibility, bounds, duplicate IDs)
    - Narration     (word count, completeness, subtitle length)
    - Asset         (URI validity, dimension validation)
    - Renderer      (codec, resolution, frame rate)

    Stages SKIPPED:
    - Cross-refs    (no cross-module reference checks)
    - Export        (no export readiness checks)
    - Cache         (no cache consistency checks)
    """

    STRICT = "strict"
    """All validation including expensive checks.

    Stages enabled:
    - All NORMAL stages
    - Cross-refs    (cross-module reference integrity)
    - Export        (output directory, duration limits)
    - Cache         (key existence, TTL freshness)

    Additional checks in STRICT mode:
    - Asset checksum verification (A-004)
    - Full export readiness including writability test (E-001)
    - Cache TTL freshness (K-002)
    - Expensive cross-reference graph validation
    """


class ValidationStatus(str, Enum):  # noqa: UP042
    """Overall validation outcome."""
    PASS = "pass"
    """No issues above WARNING severity."""
    WARN = "warn"
    """No CRITICAL or ERROR issues; WARNING issues present."""
    FAIL = "fail"
    """One or more ERROR issues present."""
    BLOCKED = "blocked"
    """One or more CRITICAL issues present. Project cannot proceed."""


class ExportReadiness(str, Enum):  # noqa: UP042
    """Export readiness classification.

    These levels are ordered (ascending):
    NOT_READY < RENDERABLE < PUBLISHABLE

    NOT_READY:   Project has CRITICAL or ERROR issues. Must be fixed.
    RENDERABLE:  Project can be rendered for preview/review. May have
                 WARNING issues (missing assets, degraded quality).
    PUBLISHABLE: Project meets all quality bars. Ready for final export
                 and distribution. Zero ERROR or CRITICAL issues.
    """
    NOT_READY = "not_ready"
    RENDERABLE = "renderable"
    PUBLISHABLE = "publishable"
```

### 5.2 Data Models

```python
@dataclass(frozen=True)
class ValidationRule:
    """A single validation rule definition.

    Rules are registered in the RuleRegistry and referenced by ValidationIssue.

    Attributes:
        code:            Unique rule identifier (e.g. "P-001", "T-005").
        title:           Short human-readable title (e.g. "Missing required field").
        severity:        Default severity when this rule is violated.
        category:        Functional domain of the rule.
        default_message: Template for the default error message. May contain
                         {field} and {path} placeholders.
        description:     Longer description of what this rule checks.
        stage_name:      Name of the ValidationStage that owns this rule.
    """
    code: str
    title: str
    severity: ValidationSeverity
    category: ValidationCategory
    default_message: str
    description: str = ""
    stage_name: str = ""

    def __post_init__(self) -> None:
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
        code:           Rule code this issue belongs to (e.g. "P-001").
        severity:       Severity level.
        category:       Functional domain of the issue.
        message:        Human-readable description of the issue.
        module:         Source module name (e.g. "timeline", "assets").
        path:           JSON-path string identifying the offending location
                        (e.g. "scenes[0].tracks[1].segments[2]").
        location:       Optional dict with precise location info:
                        {"line": int, "column": int, "key": str}.
        recommendation: Optional suggested fix.
        fix_hint:       Optional hint for automatic repair tools. The validator
                        NEVER performs automatic repair. This is a hint only.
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
        if not self.message:
            raise ValueError("ValidationIssue.message must be non-empty.")
        if not self.code:
            raise ValueError("ValidationIssue.code must be set.")


@dataclass(frozen=True)
class ValidationSummary:
    """Summary statistics for a validation run.

    Attributes:
        total_issues:       Total number of issues found.
        by_severity:        Dict mapping severity to count.
        by_category:        Dict mapping category to count.
        by_module:          Dict mapping module name to count.
        object_counts:      Dict mapping object type to count
                            (e.g. {"scenes": 3, "tracks": 6}).
        validated_items:    Number of items validated across all stages.
        checked_rules:      Number of rules checked during this run.
        schema_version:     The AITL schema version detected in the document.
        validation_mode:    The ValidationMode used.
        execution_time_ms:  Wall-clock time in milliseconds.
    """
    total_issues: int = 0
    by_severity: dict[str, int] = field(default_factory=lambda: {
        "info": 0, "warning": 0, "error": 0, "critical": 0,
    })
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
        valid:         True if status is PASS or WARN.
        status:        Overall validation status.
        issues:        All issues found, in discovery order.
        summary:       Statistical summary of the validation run.
        export_ready:  Export readiness classification.
        request:       The original ValidationRequest (for traceability).
    """
    valid: bool = True
    status: ValidationStatus = ValidationStatus.PASS
    issues: tuple[ValidationIssue, ...] = ()
    summary: ValidationSummary = field(default_factory=ValidationSummary)
    export_ready: ExportReadiness = ExportReadiness.PUBLISHABLE
    request: ValidationRequest | None = None

    def __post_init__(self) -> None:
        """Ensure valid field is consistent with status."""
        object.__setattr__(self, "valid", (
            self.status in (ValidationStatus.PASS, ValidationStatus.WARN)
        ))


@dataclass(frozen=True)
class ValidationRequest:
    """Input to the AITL Validator.

    Accepts both typed project models (AITLProject) and plain dictionaries
    (Mapping[str, Any]). The validator normalizes either form into a
    read-only representation internally. The caller's original object is
    never mutated.

    Attributes:
        project:    The AITL project document (typed model or plain dict).
        mode:       Validation strictness level (default: NORMAL).
        options:    Optional dict for future extensibility.
        metadata:   Optional caller metadata (e.g. source, pipeline stage).
    """
    project: AITLProject | Mapping[str, Any]
    mode: ValidationMode = ValidationMode.NORMAL
    options: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.project is None:
            raise ValueError("ValidationRequest.project must not be None.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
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
        """Deserialize from a dictionary."""
        return cls(
            project=copy.deepcopy(data["project"]),
            mode=ValidationMode(data.get("mode", "normal")),
            options=copy.deepcopy(data.get("options")),
            metadata=copy.deepcopy(data.get("metadata")),
        )
```

### 5.3 Input Normalization

The AITLValidator normalizes the input before validation:

```python
class NormalizedProject:
    """Read-only normalized view of an AITL project.

    Accepts AITLProject (typed model) or dict. Provides dict-style access
    to all fields. Never mutates the original input.

    All accessor methods return deep copies to prevent mutation leakage.
    """

    def __init__(self, source: AITLProject | Mapping[str, Any]) -> None:
        self._source = source
        self._normalized: dict[str, Any] = self._normalize(source)

    @staticmethod
    def _normalize(source: AITLProject | Mapping[str, Any]) -> dict[str, Any]:
        """Convert typed models to dict, validate dicts minimally.

        If source has to_dict(), call it (typed model path).
        Otherwise treat as Mapping and copy (dict path).
        """
        if hasattr(source, "to_dict"):
            return copy.deepcopy(source.to_dict())
        return copy.deepcopy(dict(source))

    def get(self, key: str, default: Any = None) -> Any:
        """Get a top-level field value (deep-copied)."""
        return copy.deepcopy(self._normalized.get(key, default))

    @property
    def raw(self) -> dict[str, Any]:
        """Read-only access to the normalized dict (deep-copied)."""
        return copy.deepcopy(self._normalized)
```

---

## 6. Rule Registry

The `ValidationCode` enum from v1.0 is replaced with a data-driven `RuleRegistry` system.

```python
@dataclass(frozen=True)
class ValidationRule:
    """A single validation rule definition.
    (Defined in §5.2 — duplicated here for reference.)
    """
    code: str
    title: str
    severity: ValidationSeverity
    category: ValidationCategory
    default_message: str
    description: str = ""
    stage_name: str = ""


class RuleRegistry:
    """Registry for validation rules.

    Stages register their rules during initialization. Plugins may register
    additional rules post-initialization. The registry supports lookup by
    code, enumeration of all rules, and scoping to specific stages.

    No validator core code changes are required to extend rule coverage.
    New rules are added by registering them — not by modifying enums or
    switch statements.
    """

    def __init__(self) -> None:
        """Initialize an empty registry."""

    def register(self, rule: ValidationRule) -> None:
        """Register a single rule.

        Raises:
            ValueError: If a rule with the same code is already registered.
        """

    def register_many(self, rules: list[ValidationRule]) -> None:
        """Register multiple rules at once."""

    def get(self, code: str) -> ValidationRule:
        """Look up a rule by its code.

        Raises:
            KeyError: If the code is not registered.
        """

    def get_by_stage(self, stage_name: str) -> list[ValidationRule]:
        """Get all rules belonging to a given stage."""

    def all_rules(self) -> list[ValidationRule]:
        """Get all registered rules."""

    def count(self) -> int:
        """Number of registered rules."""


# Built-in rule codes follow the format <CategoryPrefix>-<Number>.
# Examples:
#   P-001: Missing required top-level field (Project)
#   S-001: Scene missing narration text (Structure)
#   T-001: Timeline segment type incompatible with track kind (Timeline)
#   A-001: Referenced asset ID not found (Asset)
#   R-001: Unsupported video codec (Renderer)
#   E-001: Output directory does not exist (Export)
#   X-001: Cross-module reference broken (CrossReference)
#   K-001: Cache key missing (Cache)

# See the full rule catalog in §7 (each stage documents its rules).
```

### Rule Registration Pattern

Each `ValidationStage` constructor registers its rules:

```python
class ProjectStage:
    def __init__(self, registry: RuleRegistry) -> None:
        registry.register_many([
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
                default_message="Unknown aitl_schema version '{version}'. Expected 'Project.1'.",
                stage_name="project",
            ),
        ])
```

### Plugin Extension

```python
# Plugin authors extend validation by registering new rules and stages:

class MyPluginStage(ValidationStage):
    def __init__(self, registry: RuleRegistry) -> None:
        registry.register(
            ValidationRule(
                code="MY-001",
                title="Custom plugin check",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.METADATA,
                default_message="...",
                stage_name="my_plugin",
            )
        )

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> None:
        # ... custom validation logic ...

# Register with the pipeline:
pipeline.add_stage(MyPluginStage(), position="after:cross_reference")
```

---

## 7. Validation Pipeline

### 7.1 Pipeline Architecture

The validator replaces fixed private methods with a pluggable `ValidationStage` protocol:

```python
class ValidationStage(Protocol):
    """Interface for a single validation stage.

    Each stage is responsible for one domain of validation. Stages are
    composed into a ValidationPipeline and executed in deterministic order.
    """

    name: str
    """Unique stage name (e.g. "project", "timeline")."""

    def validate(
        self,
        project: NormalizedProject,
        issues: list[ValidationIssue],
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> None:
        """Run validation for this stage.

        Args:
            project:  Read-only normalized project view.
            issues:   Accumulated issues list. Append new issues here.
            mode:     Current validation mode.
            registry: Rule registry for rule lookups.
        """


class ValidationPipeline:
    """Ordered collection of ValidationStage instances.

    Stages execute in a fixed, deterministic order determined at
    pipeline construction time. Callers may not reorder stages at
    runtime, but may construct custom pipelines with different subsets
    or orderings.
    """

    def __init__(self, stages: list[ValidationStage] | None = None) -> None:
        """Initialize the pipeline.

        If stages is None, the default pipeline is constructed with all
        built-in stages in the prescribed order.
        """

    def add_stage(
        self,
        stage: ValidationStage,
        position: str = "end",
    ) -> None:
        """Add a stage at a specific position.

        Args:
            stage:    The stage to add.
            position: "end", "start", or "before:<name>" / "after:<name>".
        """

    def run(
        self,
        project: NormalizedProject,
        mode: ValidationMode,
        registry: RuleRegistry,
    ) -> list[ValidationIssue]:
        """Run all stages in order, accumulating issues.

        Args:
            project:  Read-only normalized project view.
            mode:     Validation mode (determines which stages run).
            registry: Rule registry.

        Returns:
            All issues found, in discovery order.
        """

    @property
    def stages(self) -> tuple[ValidationStage, ...]:
        """Read-only view of stages in execution order."""


# Default pipeline construction:
def _build_default_pipeline(registry: RuleRegistry) -> ValidationPipeline:
    stages: list[ValidationStage] = [
        ProjectStage(registry),         # Stage 1:  Project-level validation
        StructureStage(registry),       # Stage 2:  Root structure & layout
        WorkflowStage(registry),        # Stage 3:  Workflow integrity
        ScriptStage(registry),          # Stage 4:  Script/narration structure
        SceneStage(registry),           # Stage 5:  Scene-level validation
        TimelineStage(registry),        # Stage 6:  Timeline integrity
        NarrationStage(registry),       # Stage 7:  Narration consistency
        AssetStage(registry),           # Stage 8:  Asset references
        RendererStage(registry),        # Stage 9:  Renderer configuration
        CrossReferenceStage(registry),  # Stage 10: Cross-module references
        ExportStage(registry),          # Stage 11: Export readiness
        SummaryStage(registry),         # Stage 12: Summary & statistics
    ]
    return ValidationPipeline(stages)
```

### 7.2 Stage Execution Order (Deterministic)

```
 1. ProjectStage        — aitl_schema version, top-level field presence
 2. StructureStage      — required keys, schema version, root layout,
                          duplicate IDs, malformed collections
 3. WorkflowStage       — stage output completeness, dependency ordering
 4. ScriptStage         — scene narration text, min scene count, duration bounds
 5. SceneStage          — scene duration validity, track presence, transitions
 6. TimelineStage       — segment type compatibility, bounds, duplicate IDs, gaps
 7. NarrationStage      — word count vs duration, completeness, subtitle length
 8. AssetStage          — asset existence, URI validity, checksums, dimensions
 9. RendererStage       — codec, resolution, frame rate, output path
10. CrossReferenceStage — scene/asset/segment cross-module references
11. ExportStage         — output directory, duration limits, scene count
12. SummaryStage        — aggregate statistics, export readiness classification
```

### 7.3 Stage-by-Stage Rule Catalog

#### Stage 1: ProjectStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| P-001 | CRITICAL | Missing required top-level field | `aitl_schema`, `timeline`, or `metadata` missing |
| P-002 | CRITICAL | Unknown aitl_schema version | `aitl_schema` ≠ `"Project.1"` |
| P-003 | WARNING | Metadata missing required fields | Recommended metadata fields absent |

#### Stage 2: StructureStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| S-001 | CRITICAL | Missing required keys in root | Required keys absent |
| S-002 | CRITICAL | Unknown schema version | Unsupported version string |
| S-003 | WARNING | Root layout malformed | Unexpected key types at root |
| S-004 | WARNING | Duplicate IDs found | Two scenes/tracks/segments share same `id` |
| S-005 | WARNING | Malformed collection | Array field is not a list or is None |
| S-006 | INFO | Deprecated field used | Field has been deprecated in current schema |

#### Stage 3: WorkflowStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| W-001 | ERROR | Missing workflow stage output | A required stage has no output AITL |
| W-002 | WARNING | Stage dependency not satisfied | Stage ran before its dependency completed |

#### Stage 4: ScriptStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| SC-001 | ERROR | Scene missing narration text | A scene has no narration or empty narration |
| SC-002 | WARNING | Total duration outside target | Total duration differs from target by >20% |
| SC-003 | WARNING | Minimum scene count not met | Fewer scenes than configured minimum |

#### Stage 5: SceneStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| C-001 | CRITICAL | Scene duration invalid | Zero or negative duration |
| C-002 | ERROR | Scene has no tracks | Scene has zero tracks |
| C-003 | WARNING | Scene transitions overlap | Adjacent transition time ranges overlap |

#### Stage 6: TimelineStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| T-001 | ERROR | Segment type incompatible with track kind | e.g. AudioClip in video track |
| T-002 | ERROR | Segment timeline_range exceeds scene | Segment extends beyond parent scene duration |
| T-003 | WARNING | Track has no segments | Track is empty |
| T-004 | WARNING | Duplicate segment ID within track | Two segments share same `id` in one track |
| T-005 | INFO | Gap segment with non-zero duration | Gap segment has non-zero timeline_range |

#### Stage 7: NarrationStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| N-001 | WARNING | Narration word count mismatches duration | Spoken words too many/few for scene duration |
| N-002 | ERROR | Narration missing for narration track | Scene has narration track but no narration text |
| N-003 | WARNING | Subtitle text exceeds maximum length | Subtitle line exceeds character limit |

#### Stage 8: AssetStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| A-001 | ERROR | Referenced asset ID not found | `asset_id` in clip does not match any asset |
| A-002 | ERROR | Asset URI scheme not recognized | URI scheme not in allowed list |
| A-003 | WARNING | Asset URI is not well-formed | URI parse failure |
| A-004 | WARNING | Asset checksum mismatch | Computed checksum ≠ stored checksum |
| A-005 | WARNING | Asset dimension validation failed | Width/height ≤ 0 |

#### Stage 9: RendererStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| R-001 | ERROR | Unsupported video codec | Codec not in supported list |
| R-002 | ERROR | Invalid resolution | Width or height not positive or not even |
| R-003 | ERROR | Invalid frame rate | Frame rate not positive or not standard |
| R-004 | ERROR | Output path not writable | Output directory does not exist (check in STRICT mode) |
| R-005 | ERROR | Missing required render section | `render` section absent in STRICT mode |

#### Stage 10: CrossReferenceStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| X-001 | ERROR | Broken scene ID reference | A cross-reference points to non-existent scene |
| X-002 | ERROR | Broken asset ID reference | Asset reference points to non-existent asset |
| X-003 | ERROR | Segment references non-existent asset | `asset_id` in segment not in asset library |

#### Stage 11: ExportStage

| Code | Severity | Title | Condition |
|---|---|---|---|
| E-001 | ERROR | Output directory does not exist | Output path parent directory missing |
| E-002 | ERROR | Total duration exceeds maximum | Sum of scene durations > configured max |
| E-003 | ERROR | No scenes to export | Scene list is empty |

### 7.4 Mode-to-Stage Mapping

| Stage | QUICK | NORMAL | STRICT |
|---|---|---|---|
| Project | ✅ | ✅ | ✅ |
| Structure | ✅ | ✅ | ✅ |
| Workflow | ✅ | ✅ | ✅ |
| Script | ✅ | ✅ | ✅ |
| Scene | ❌ | ✅ | ✅ |
| Timeline | ❌ | ✅ | ✅ |
| Narration | ❌ | ✅ | ✅ |
| Asset | ❌ | ✅ | ✅ |
| Renderer | ❌ | ✅ | ✅ |
| CrossReference | ❌ | ❌ | ✅ |
| Export | ❌ | ❌ | ✅ |
| Summary | ✅ | ✅ | ✅ |

### 7.5 Internal Helper Functions

```python
def _add_issue(
    issues: list[ValidationIssue],
    code: str,
    severity: ValidationSeverity,
    category: ValidationCategory,
    message: str,
    module: str = "",
    path: str = "",
    location: dict[str, Any] | None = None,
    recommendation: str | None = None,
    fix_hint: str | None = None,
    recoverable: bool = True,
    blocking: bool = False,
    rule_ref: str | None = None,
) -> None:
    """Append a ValidationIssue to the issues list."""

def _check_required_field(
    node: dict[str, Any],
    field: str,
    issues: list[ValidationIssue],
    path: str,
    category: ValidationCategory,
    module: str = "",
    registry: RuleRegistry | None = None,
) -> bool:
    """Check that a required field exists and is not None. Returns True if valid.

    Looks up the appropriate rule from the registry for consistent messaging.
    """

def _check_field_type(
    node: dict[str, Any],
    field: str,
    expected_type: type,
    issues: list[ValidationIssue],
    path: str,
    category: ValidationCategory,
    registry: RuleRegistry | None = None,
) -> bool:
    """Check that a field has the expected type. Returns True if valid."""

def _is_valid_uri(uri: str) -> bool:
    """Check that a URI is syntactically valid and has a recognized scheme."""

def _get_json_path(node_key: str, index: int | None = None, parent_path: str = "") -> str:
    """Build a JSON-path string for an object or array element."""

def _determine_status(issues: list[ValidationIssue]) -> ValidationStatus:
    """Determine overall status from issue list.

    CRITICAL present → BLOCKED
    ERROR present → FAIL
    WARNING present (no ERROR/CRITICAL) → WARN
    Otherwise → PASS
    """

def _determine_export_readiness(issues: list[ValidationIssue]) -> ExportReadiness:
    """Determine export readiness from issue list.

    CRITICAL present → NOT_READY
    ERROR present → NOT_READY
    WARNING present (no ERROR/CRITICAL) → RENDERABLE
    Otherwise → PUBLISHABLE
    """
```

---

## 8. Responsibilities

The AITL Validator:

- Validates a complete AITL project document (typed model or plain dict) against structural, semantic, timing, asset, narration, render, cache, and cross-reference rules
- Accepts both `AITLProject` and `Mapping[str, Any]` inputs, normalizing internally
- Returns a structured `ValidationReport` with all issues found, categorized by severity and domain
- Provides deterministic output (same input → same report)
- Supports three validation modes with precisely defined stage inclusion (see §7.4)
- Allows callers to choose whether to short-circuit on CRITICAL issues or collect all issues
- Manages validation rules via a `RuleRegistry` that supports plugin-defined rules
- Validates project metadata structure and required fields (ProjectStage)
- Validates root layout, schema version, duplicate IDs, collection integrity (StructureStage)
- Validates workflow stage output completeness (WorkflowStage)
- Validates script scene structure (ScriptStage)
- Validates scene timing, track presence, transitions (SceneStage)
- Validates timeline integrity (TimelineStage)
- Validates narration consistency with scenes (NarrationStage)
- Validates asset references (AssetStage)
- Validates render configuration (RendererStage)
- Validates cross-module references (CrossReferenceStage)
- Validates export readiness and classifies as Ready/Renderable/Publishable (ExportStage + SummaryStage)
- Accumulates issues across all stages (never short-circuits on ERROR unless configured)
- Provides statistical summaries (counts by severity, category, module, validated items, checked rules)

---

## 9. Non-Responsibilities

The AITL Validator NEVER:

- Modifies or repairs the AITL document
- Generates or produces AITL content
- Calls AI, LLM, or provider APIs
- Renders, encodes, or exports video
- Generates timelines, scenes, scripts, or narration
- Executes workflow stages
- Caches, stores, or retrieves data from cache
- Communicates with external services
- Performs I/O beyond reading the AITL file (for `validate_file`/`validate_path`)
- Provides prompt building, response parsing, or LLM interaction
- Acts as a plugin system or hook dispatcher (the RuleRegistry is not a plugin system)
- Implements motion, camera, effects, or subtitle logic
- Manages project lifecycle or artifact state
- Validates individual module internals (that is each module's own `validate_*_request()` responsibility)
- Repairs broken references or resolves asset URIs
- Downloads, fetches, or resolves remote assets
- Performs automatic repair based on `fix_hint`
- Makes network requests or invokes subprocesses

---

## 10. Export Readiness Classification

The Validator classifies every validated project into one of three export readiness levels:

### NOT_READY

**Meaning:** The project cannot be exported. Critical or Error issues must be resolved before any output can be produced.

**Examples:**
- Missing `aitl_schema` or `timeline` field (P-001)
- Unknown schema version (P-002)
- Scene with negative duration (C-001)
- Invalid video codec (R-001)

**Caller action:** Abort export. Show issues to user. Do not proceed to renderer.

### RENDERABLE

**Meaning:** The project can be rendered for preview, review, or internal use. Some quality issues exist (WARNING level) but they do not prevent rendering. Output may be degraded.

**Examples:**
- Missing asset references (A-001) → placeholder shown
- Checksum mismatch (A-004) → asset may be corrupted
- Subtitle text exceeds max length (N-003) → text truncated
- Unknown effect type → ignored

**Caller action:** Render with degraded behavior. Log warnings. Allow user to review before publishing.

### PUBLISHABLE

**Meaning:** The project meets all quality bars. No CRITICAL or ERROR issues. Only INFO-level observations present. Ready for final export and distribution.

**Examples:**
- All INFO observations only
- Deprecated field usage noted

**Caller action:** Proceed to final export. Publishable output is suitable for distribution.

| Status | → | Export Readiness |
|---|---|---|
| BLOCKED | → | NOT_READY |
| FAIL | → | NOT_READY |
| WARN | → | RENDERABLE |
| PASS | → | PUBLISHABLE |

---

## 11. Milestone Breakdown

### Milestone 1 — Core Infrastructure, Pipeline & Project Validation

**Objective:** Establish the module skeleton, exception hierarchy, models, rule registry, pipeline architecture, and the first two validation stages (Project, Structure).

**Deliverables:**
- `src/docshort/validate/__init__.py` — Module docstring, imports, sorted `__all__`
- `src/docshort/validate/exceptions.py` — Exception hierarchy (6 classes)
- `src/docshort/validate/models.py` — All enums (6), frozen dataclasses (7), NormalizedProject, ValidationRule
- `src/docshort/validate/registry.py` — RuleRegistry class (register, lookup, enumerate)
- `src/docshort/validate/pipeline.py` — ValidationPipeline class + ValidationStage protocol
- `src/docshort/validate/stages.py` — ProjectStage, StructureStage implementations
- `src/docshort/validate/validator.py` — Internal helper functions (6 functions)
- `src/docshort/validate/aitl_validator.py` — AITLValidator class with all public API methods
- Convenience functions: `validate_project()`, `validate_file()`, `validate_path()`, `validate_bytes()`
- `validate_validation_request()` function
- Default pipeline construction (`_build_default_pipeline`)

**Files to create:**
| File | Purpose |
|---|---|
| `src/docshort/validate/__init__.py` | Module exports |
| `src/docshort/validate/exceptions.py` | Exception hierarchy |
| `src/docshort/validate/models.py` | All data models and enums |
| `src/docshort/validate/registry.py` | RuleRegistry |
| `src/docshort/validate/pipeline.py` | ValidationPipeline + ValidationStage protocol |
| `src/docshort/validate/stages.py` | Stage implementations |
| `src/docshort/validate/validator.py` | Internal helper functions |
| `src/docshort/validate/aitl_validator.py` | Orchestration class |

**Tests (target: ~200):**
- Exception hierarchy structure and instantiation (20 tests)
- Model construction, validation, immutability (40 tests)
- Enum values, ordering, serialization (15 tests)
- Serialization round-trips: `to_dict()` / `from_dict()` (20 tests)
- RuleRegistry: register, lookup, get_by_stage, all_rules, duplicate detection (20 tests)
- Pipeline construction, stage ordering, add_stage positioning (15 tests)
- `validate_validation_request()` valid/invalid cases (15 tests)
- `AITLValidator` constructor, property access, rule_registry property (10 tests)
- `validate_project()` with typed model and plain dict (15 tests)
- `validate_file()` / `validate_path()` with real files (10 tests)
- `validate_bytes()` with JSON bytes (10 tests)
- ProjectStage: field presence, version check, metadata (15 tests)
- StructureStage: root layout, duplicate IDs, malformed collections (15 tests)
- Architecture boundaries: AST-based forbidden import check (10 tests)
- Determinism and object identity (10 tests)

**Acceptance criteria:**
1. All 6 exception classes exist with correct inheritance
2. All 6 enums have correct values, ordering, and docstrings
3. All 7 frozen dataclasses can be constructed, serialized, deserialized
4. RuleRegistry accepts multi-registration, rejects duplicates, supports stage-scoped lookup
5. ValidationPipeline executes stages in deterministic order
6. `AITLValidator` accepts both `AITLProject` and `dict` inputs
7. `validate_file()` raises `ValidationIOError` on missing file
8. `validate_bytes()` parses and validates JSON bytes
9. ProjectStage detects missing `aitl_schema`, missing `timeline`, unknown version
10. StructureStage detects duplicate scene IDs, malformed collections
11. Architecture audit: no forbidden imports
12. Deterministic: same input produces byte-identical report
13. All quality gates pass

**Quality gates:**
- `ruff check src/docshort/validate/` — All checks passed
- `ruff format --check src/docshort/validate/` — Already formatted
- `mypy --strict src/docshort/validate/` — Success: no issues found
- `pytest src/tests/test_aitl_validator.py` — 100% pass
- `pytest src/tests/test_validate_models.py` — 100% pass
- `pytest src/tests/test_validate_registry.py` — 100% pass
- `pytest src/tests/test_validate_pipeline.py` — 100% pass

**Dependencies:** None (core module, self-contained).

---

### Milestone 2 — Workflow, Script, Scene, Narration & Timeline Stages

**Objective:** Implement the core content validation stages: workflow, script, scene, narration, and timeline.

**Deliverables (additions to existing files):**
- `WorkflowStage` — W-001, W-002
- `ScriptStage` — SC-001, SC-002, SC-003
- `SceneStage` — C-001, C-002, C-003
- `TimelineStage` — T-001, T-002, T-003, T-004, T-005
- `NarrationStage` — N-001, N-002, N-003

**Files to modify:**
| File | Change |
|---|---|
| `src/docshort/validate/stages.py` | Add 5 new stage classes; register their rules |
| `src/docshort/validate/pipeline.py` | Update default pipeline construction |

**Tests (target: ~250, cumulative: ~450):**
- Workflow validation: missing outputs, dependency ordering (20 tests)
- Script validation: missing narration, insufficient scenes, duration bounds (30 tests)
- Scene validation: zero duration, empty tracks, transition overlap (30 tests)
- Timeline validation: segment type incompatibility, bounds overflow, empty tracks, duplicate IDs (40 tests)
- Narration validation: word count mismatch, missing narration track, subtitle length (30 tests)
- Cross-stage interaction: issues across multiple stages (20 tests)
- Edge cases: empty timeline, single scene, deeply nested segments (20 tests)
- QUICK vs NORMAL mode differences (15 tests)
- Determinism verification (15 tests)
- Mode-to-stage mapping verification (20 tests)
- Stage ordering integrity (10 tests)

**Acceptance criteria:**
1. WorkflowStage detects missing stage output (W-001)
2. ScriptStage detects missing narration (SC-001) and duration bounds (SC-002)
3. SceneStage detects zero duration (C-001) and empty tracks (C-002)
4. TimelineStage detects type incompatibility (T-001) and bounds overflow (T-002)
5. NarrationStage detects word count mismatch (N-001)
6. QUICK mode skips Scene, Timeline, Narration stages
7. NORMAL mode runs all five stages
8. Rules are registered in RuleRegistry and retrievable by code
9. Stages execute in correct order regardless of registration order
10. All issues accumulated, never short-circuited (unless CRITICAL)

**Quality gates:** Same as Milestone 1, plus regression: Milestone 1 tests still pass.

**Dependencies:** Milestone 1.

---

### Milestone 3 — Asset, Renderer, Cross-Reference & Export Stages

**Objective:** Implement asset validation, renderer configuration, cross-module references, and export readiness.

**Deliverables (additions to existing files):**
- `AssetStage` — A-001, A-002, A-003, A-004, A-005
- `RendererStage` — R-001, R-002, R-003, R-004, R-005
- `CrossReferenceStage` — X-001, X-002, X-003
- `ExportStage` — E-001, E-002, E-003
- Export readiness classification in SummaryStage

**Files to modify:**
| File | Change |
|---|---|
| `src/docshort/validate/stages.py` | Add 4 new stage classes; update SummaryStage |
| `src/docshort/validate/pipeline.py` | Update default pipeline construction |

**Tests (target: ~200, cumulative: ~650):**
- Asset validation: missing asset, invalid URI, checksum mismatch, dimensions (40 tests)
- Renderer validation: codec, resolution, frame rate, output path (35 tests)
- Cross-reference validation: broken scene refs, broken asset refs (30 tests)
- Export validation: output directory, duration, empty scenes (25 tests)
- Export readiness classification: NOT_READY, RENDERABLE, PUBLISHABLE (15 tests)
- STRICT vs NORMAL mode differences: cache and export checks only in STRICT (10 tests)
- Stage ordering verification (10 tests)
- Error accumulation across all stages (15 tests)
- Determinism verification (10 tests)
- Edge cases: no assets, no render section, all references broken (10 tests)

**Acceptance criteria:**
1. AssetStage detects missing asset (A-001) and invalid URI (A-002)
2. RendererStage detects unsupported codec (R-001) and invalid resolution (R-002)
3. CrossReferenceStage detects broken scene refs (X-001) and asset refs (X-002)
4. ExportStage detects missing output directory (E-001) and duration overflow (E-002)
5. Export readiness classification is correct for each status level
6. STRICT mode runs all stages including CrossReference and Export
7. NORMAL mode skips CrossReference and Export stages
8. Rules for all 4 new stages are registered in RuleRegistry
9. All issues accumulated, never short-circuited (unless CRITICAL)
10. Deterministic: same input → same report

**Quality gates:** Same as Milestone 1, plus regression: Milestones 1-2 tests still pass.

**Dependencies:** Milestone 2.

---

### Milestone 4 — Production Hardening, Performance, Statistics & Plugin Hooks

**Objective:** Production hardening, performance benchmarks, summary statistics, plugin hook points, and full documentation.

**Deliverables (additions to existing files):**
- `SummaryStage` finalization: `validated_items`, `checked_rules`, `schema_version` tracking
- Performance benchmarks for large documents (50+ scenes, 200+ segments)
- Plugin hook points documented in the `ValidationPipeline.add_stage()` API
- Full end-to-end integration tests
- All documentation updates

**Files to modify:**
| File | Change |
|---|---|
| `src/docshort/validate/stages.py` | Finalize SummaryStage |
| `src/docshort/validate/aitl_validator.py` | Production hardening |
| All files | Documentation pass |

**Tests (target: ~150, cumulative: ~800):**
- Summary statistics: aggregation correctness (20 tests)
- validated_items and checked_rules tracking (15 tests)
- schema_version detection (10 tests)
- Execution timing accuracy (5 tests)
- End-to-end validation: full AITL document through all 12 stages (15 tests)
- Production hardening: large document (50+ scenes, 200+ segments) performance (10 tests)
- Performance benchmark: validate 100-scene document in < 5s (5 tests)
- Regression: all Milestone 1-3 tests still pass (1 test)
- Plugin hook: add_stage with "before", "after", "start", "end" (15 tests)
- Error propagation: all error types (10 tests)
- Public API contract: `__all__` complete and sorted (5 tests)
- Module docstring content verification (3 tests)
- No TODO/FIXME/HACK in source files (AST-based) (5 tests)
- Architecture: forbidden imports audit for ALL modules (10 tests)
- Determinism: repeated calls produce identical reports (6 tests)
- Export readiness: edge cases for each readiness level (10 tests)

**Acceptance criteria:**
1. Summary statistics are correct (counts match issues)
2. validated_items tracks total items processed across stages
3. checked_rules tracks number of distinct rules checked
4. schema_version is correctly extracted from the project
5. Large document (100 scenes) validates within 5 seconds
6. Plugin stages can be inserted at any pipeline position
7. Stage ordering integrity maintained after plugin insertion
8. No regressions from Milestones 1-3
9. All module quality gates pass
10. `__all__` is alphabetically sorted and complete
11. Architecture audit passes (no forbidden imports)
12. Export readiness correctly classifies all three levels
13. API integration tested against Workflow Engine pattern

**Quality gates:**
- `ruff check src/docshort/validate/` — All checks passed
- `ruff format --check src/docshort/validate/` — Already formatted
- `mypy --strict src/docshort/validate/` — Success: no issues found
- `pytest src/tests/` — 100% pass across all test files
- Performance: `pytest --benchmark -k "large_document"` < 5s per iteration
- `python -c "from docshort.validate import AITLValidator; v = AITLValidator(); r = v.validate_project({'aitl_schema': 'Project.1', 'timeline': {'scenes': []}}); print(r.status)"` — Executes without error

**Dependencies:** Milestone 3.

---

## 12. Test Plan

### Test Files

| File | Target Size | Content |
|---|---|---|
| `src/tests/test_validate_models.py` | ~80 tests | Enums, frozen dataclasses, serialization, immutability, `__post_init__` validation |
| `src/tests/test_validate_exceptions.py` | ~40 tests | Exception hierarchy, construction, attributes, catchability |
| `src/tests/test_validate_registry.py` | ~80 tests | RuleRegistry: register, lookup, scoping, deduplication, plugin extension |
| `src/tests/test_validate_pipeline.py` | ~100 tests | ValidationPipeline: construction, stage ordering, add_stage positioning, mode routing |
| `src/tests/test_validate_validator.py` | ~80 tests | Helper functions (`_add_issue`, `_check_required_field`, `_check_field_type`, `_is_valid_uri`, `_get_json_path`, `_determine_status`, `_determine_export_readiness`) |
| `src/tests/test_aitl_validator.py` | ~420 tests | Main file: constructor, all API methods, all stages, mode differences, error handling, determinism, architecture, integration |

### Test Section Organization (within test_aitl_validator.py)

```
===== SECTION 1: Module Structure =====
===== SECTION 2: Exception Hierarchy =====
===== SECTION 3: Public API (__all__) =====
===== SECTION 4: Enum Construction =====
===== SECTION 5: Model Construction & Serialization =====
===== SECTION 6: RuleRegistry Integration =====
===== SECTION 7: Pipeline Construction =====
===== SECTION 8: AITLValidator Constructor =====
===== SECTION 9: validate_validation_request =====
===== SECTION 10: Input Normalization (typed model vs dict) =====
===== SECTION 11: validate_project() =====
===== SECTION 12: validate_file() / validate_path() =====
===== SECTION 13: validate_bytes() =====
===== SECTION 14: ProjectStage =====
===== SECTION 15: StructureStage =====
===== SECTION 16: WorkflowStage =====
===== SECTION 17: ScriptStage =====
===== SECTION 18: SceneStage =====
===== SECTION 19: TimelineStage =====
===== SECTION 20: NarrationStage =====
===== SECTION 21: AssetStage =====
===== SECTION 22: RendererStage =====
===== SECTION 23: CrossReferenceStage =====
===== SECTION 24: ExportStage =====
===== SECTION 25: SummaryStage =====
===== SECTION 26: ValidationMode Differences =====
===== SECTION 27: Report Aggregation =====
===== SECTION 28: Export Readiness Classification =====
===== SECTION 29: Error Handling =====
===== SECTION 30: Determinism =====
===== SECTION 31: Architecture Boundaries =====
===== SECTION 32: Integration =====
```

### Test Approach

- **No mocks needed.** The Validator is pure logic: it reads a dict, validates rules, returns a report. No I/O except `validate_file()`.
- **Determinism enforced.** Every test that runs validation twice must get byte-identical reports.
- **Edge cases required.** Every test section must include: empty input, single-element, max elements, None values, empty strings, negative values.
- **Architecture audit required.** Every source file must be AST-parsed to verify no forbidden imports.
- **Helper factory pattern.** Factory functions for building test AITL documents:
  ```python
  def _make_minimal_aitl() -> dict[str, Any]:
      return {
          "aitl_schema": "Project.1",
          "timeline": {"scenes": []},
      }

  def _make_scene_aitl(scene_count: int = 3) -> dict[str, Any]:
      scenes = []
      for i in range(scene_count):
          scenes.append({
              "id": f"scene-{i}",
              "duration": {"value": 10, "rate": 1},
              "tracks": [],
          })
      return {
          "aitl_schema": "Project.1",
          "timeline": {"scenes": scenes},
      }
  ```
- **Two-input testing.** Every public API method must be tested with both `AITLProject` and `dict` inputs.

---

## 13. Architecture Rules

### 13.1 Import Boundaries

The `validate/` module MAY import from:
- `__future__` (annotations)
- Standard library: `dataclasses`, `enum`, `json`, `copy`, `re`, `pathlib`, `typing`, `time`, `collections.abc`
- Project utilities only: `docshort.validate.exceptions`, `docshort.validate.models`, `docshort.validate.registry`, `docshort.validate.pipeline`, `docshort.validate.validator`, `docshort.validate.stages`

The `validate/` module MUST NOT import from:
- Any other `docshort.*` module (including docshort.config, docshort.workflow, docshort.renderer, docshort.timeline, etc.)
- Any third-party AI/LLM SDK
- `PIL`, `numpy`, `opencv`, `moviepy`, `pyav`
- `ffmpeg` or any subprocess module

**Rationale:** The Validator operates on dicts (AITL documents). It validates by inspecting dict keys and values via the NormalizedProject view. Any import of another module would create unnecessary coupling and violate the "inspect, don't execute" principle.

### 13.2 Design Rules

- **Stateless.** `AITLValidator` has no instance state. All configuration comes from `ValidationRequest`.
- **Deterministic.** Given the same input, the same report must be produced. No randomness, no time-based output (except `execution_time_ms` in summary).
- **Accumulate, don't short-circuit.** By default, collect all issues across all stages. Only short-circuit on CRITICAL if `options.collect_all` is `False`.
- **Never mutate input.** The AITL document must never be modified. The NormalizedProject makes deep copies.
- **Order matters.** Stages execute in fixed order (see pipeline). Issues are reported in discovery order.
- **First-failure validation for request.** `validate_validation_request()` raises on first failure (standard DocShort pattern).
- **Accumulation validation for AITL.** The `validate()` method accumulates all issues (different pattern, because the caller needs the full picture).
- **Severity drives status.** One CRITICAL → BLOCKED. One ERROR → FAIL. One WARNING → WARN. None → PASS.
- **Severity drives export readiness.** CRITICAL/ERROR → NOT_READY. WARNING only → RENDERABLE. None → PUBLISHABLE.
- **Rules are data, not code.** Rule definitions live in the RuleRegistry, not in enums. Adding a rule requires only registration, not type definitions.

### 13.3 Module Structure

```
src/docshort/validate/
├── __init__.py                  # Module docstring, imports, __all__ (sorted)
├── exceptions.py                # ValidationError hierarchy (6 classes)
├── models.py                    # Enums (6) + frozen dataclasses (7) + NormalizedProject
├── registry.py                  # RuleRegistry (register, lookup, enumerate)
├── pipeline.py                  # ValidationPipeline + ValidationStage protocol
├── stages.py                    # All stage implementations (12 stages)
├── validator.py                 # Internal helper functions (7 functions)
└── aitl_validator.py            # AITLValidator class + 4 convenience functions
```

### 13.4 Code Style

- All models: frozen dataclasses with `__post_init__`, `to_dict()`, `from_dict()`
- All enums: `(str, Enum)` for Python 3.10 compat with `# noqa: UP042`; `IntEnum` where numeric ordering needed
- All methods: type-annotated, docstring with Args/Returns/Raises
- Private methods: `_` prefix, docstring with rules checked
- `__all__`: `list[str]`, alphabetically sorted, in every module
- Stage classes: PascalCase, end with `Stage` suffix
- Rule codes: `{CategoryPrefix}-{Number}` format, zero-padded to 3 digits

---

## 14. Risks

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| **AITL schema changes during development** | High — rules reference specific fields | Medium | RuleRegistry uses string codes, not enums; add `aitl_schema` version check as first validation step; document AITL version 1.0 target |
| **Cross-module validation creates coupling** | Medium | Low | Strict import rule: validate/ imports nothing from docshort; uses NormalizedProject for dict access |
| **Performance with large AITL documents** | Medium — 50+ scenes, 200+ segments | Low | Target: validate 100-scene document in < 5s; use dict lookups (O(1)); deep copies only in NormalizedProject accessors |
| **Duplicate issue detection across stages** | Medium — same issue reported by multiple stages | Low | Track `(code, path)` tuples in a dedup set during SummaryStage; stages should have orthogonal concerns |
| **RuleRegistry code collisions with plugins** | Low — plugin may register same code | Low | RuleRegistry.register() raises ValueError on duplicate; plugin authors must use unique prefixes |
| **Validator produces different results on different platforms** | Low — file path separators, locale | Low | Use `pathlib.Path` for all path operations; avoid locale-dependent comparisons |
| **Scope creep: validator grows into a repair tool** | Medium | Low | Strict non-responsibilities section; `fix_hint` is explicitly a hint, not a repair instruction; architecture audit prevents mutation code |

---

## 15. Future Extensions

- **Plugin-defined validation rules.** The RuleRegistry already supports it. Future work: formalize a plugin API for registering stages without modifying `stages.py`.
- **Schema generation from AITL_SPEC.md.** Auto-generate JSON Schema from spec, use for structural validation instead of manual `_check_required_field`.
- **Performance validation.** Estimate render time based on scene complexity and warn if likely to exceed limits.
- **Incremental validation.** Re-validate only changed sections when the AITL document is modified after initial validation.
- **Integration with CLI `docshort validate --input <path>`.** The CLI validate command already exists (TASK-009); wire TASK-013 validator as the backend.
- **Integration with Workflow Engine.** Call validator at each stage boundary to validate intermediate AITL between pipeline stages.
- **CI pipeline integration.** Standalone `aitl-validate` script for CI to validate AITL documents in test fixtures.
- **Golden-file validation.** Compare AITL against known-good golden files, report structural drift.
- **Remote validation service.** Expose via HTTP endpoint using `validate_bytes()` as the entry point.
- **Multi-language AITL validation.** Support AITL documents with non-English metadata fields.
- **Rule severity override.** Allow callers to promote/demote rule severity per-project (e.g. treat A-001 as CRITICAL instead of ERROR).

---

## 16. Recommended Next Step

1. This specification (v2.0) is now **READY** — all CTO revisions have been incorporated.
2. **Platform Engineer** implements **Milestone 1** (Core Infrastructure, Pipeline & Project Validation):
   - Create the 8 source files in `src/docshort/validate/`
   - Implement all models, enums, exceptions, registry, pipeline, stages, helpers
   - Implement `AITLValidator` with all 4 public API methods
   - Implement ProjectStage and StructureStage
   - Write ~200 tests
   - Pass all quality gates
3. **QA Reviewer** validates against Milestone 1 acceptance criteria.
4. **Performance Reviewer** validates no regressions and acceptable performance.
5. Repeat for Milestones 2, 3, and 4.
6. Update `MODULES.md` section 10 with the final public API.
7. Update `CHANGELOG.md` with TASK-013 completion entry.
8. Update `ROADMAP_STATUS.md` — set AITL Validator to ✅ Complete.
9. Update `TASK_QUEUE.md` — set TASK-013 to DONE.

---

*End of specification. Status: READY. All CTO review revisions incorporated.*
