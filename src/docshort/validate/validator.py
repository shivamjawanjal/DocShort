"""AITL Validator — final quality gate before rendering and export.

This module contains:

- Internal helper functions used by validation stages
- The ``AITLValidator`` orchestrator class
- Top-level convenience functions

Architecture boundary: This module NEVER imports from
``script_generator``, ``scene_planner``, ``timeline_generator``,
``renderer``, ``workflow``, ``cache``, ``ai_director``, ``narration``,
or ``plugins``. It accepts only typed models or ``Mapping`` and operates
on normalized data.

Usage::

    from docshort.validate import AITLValidator

    validator = AITLValidator()

    # Validate a dict
    report = validator.validate_project({"aitl_schema": "Project.1", ...})

    # Convenience functions
    import docshort.validate as v
    report = v.validate_project({"aitl_schema": "Project.1", ...})
    report = v.validate_file("path/to/project.aitl.json")
    report = v.validate_bytes(b'{"aitl_schema": "Project.1", ...}')
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from docshort.validate.exceptions import (
    ValidationIOError,
    ValidationRequestError,
)
from docshort.validate.models import (
    AITLProject,
    ExportReadiness,
    NormalizedProject,
    ValidationCategory,
    ValidationIssue,
    ValidationMode,
    ValidationReport,
    ValidationRequest,
    ValidationSeverity,
    ValidationStatus,
    ValidationSummary,
)
from docshort.validate.pipeline import ValidationPipeline, ValidationStage
from docshort.validate.rules import RuleRegistry

# ---------------------------------------------------------------------------
# URI validation
# ---------------------------------------------------------------------------

_VALID_URI_SCHEMES: frozenset[str] = frozenset(
    {
        "file",
        "http",
        "https",
        "data",
        "generated",
        "plugin",
        "local",
        "remote",
        "package",
        "provider",
    }
)

_URI_HIERARCHICAL_PATTERN: re.Pattern[str] = re.compile(
    r"^[a-z][a-z0-9+\-.]*://.+$",
    re.IGNORECASE,
)

_OPAQUE_SCHEMES: frozenset[str] = frozenset(
    {
        "data",
    }
)


def _is_valid_uri(uri: str) -> bool:
    """Check that a URI is syntactically valid and has a recognized scheme.

    Supports both hierarchical URIs (``scheme://path``) and opaque URIs
    (``scheme:opaque``, e.g. ``data:image/png;base64,...``).

    Args:
        uri: The URI string to check.

    Returns:
        ``True`` if the URI has a recognized scheme and is well-formed.

    """
    if not uri or not isinstance(uri, str):
        return False

    # Check hierarchical URIs (scheme://...)
    match = _URI_HIERARCHICAL_PATTERN.match(uri)
    if match:
        scheme = uri.split("://", 1)[0].lower()
        return scheme in _VALID_URI_SCHEMES

    # Check opaque URIs (scheme:...  without //)
    if ":" in uri:
        scheme, _, rest = uri.partition(":")
        if scheme.lower() in _OPAQUE_SCHEMES and len(rest) > 0:
            return True

    return False


# ---------------------------------------------------------------------------
# Issue management
# ---------------------------------------------------------------------------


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
    """Append a ``ValidationIssue`` to the issues list.

    Args:
        issues:        The accumulated issues list.
        code:          Rule code (e.g. ``"P-001"``).
        severity:      Severity level.
        category:      Functional domain of the issue.
        message:       Human-readable description.
        module:        Source module name.
        path:          JSON-path string.
        location:      Optional precise location info.
        recommendation: Optional suggested fix.
        fix_hint:      Optional hint for repair tools.
        recoverable:   Whether the issue can be fixed programmatically.
        blocking:      Whether this issue prevents export.
        rule_ref:      Optional reference to documentation.

    """
    issues.append(
        ValidationIssue(
            code=code,
            severity=severity,
            category=category,
            message=message,
            module=module,
            path=path,
            location=location,
            recommendation=recommendation,
            fix_hint=fix_hint,
            recoverable=recoverable,
            blocking=blocking,
            rule_ref=rule_ref,
        )
    )


# ---------------------------------------------------------------------------
# Field checks
# ---------------------------------------------------------------------------


def _check_required_field(
    node: dict[str, Any],
    field: str,
    issues: list[ValidationIssue],
    path: str,
    category: ValidationCategory,
    module: str = "",
) -> bool:
    """Check that a required field exists and is not ``None``.

    Args:
        node:     The dictionary to inspect.
        field:    The field name to check.
        issues:   The accumulated issues list.
        path:     JSON-path prefix for the field.
        category: The validation category.
        module:   Optional source module name.

    Returns:
        ``True`` if the field is valid (present and not ``None``).

    """
    if field not in node or node[field] is None:
        _add_issue(
            issues=issues,
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category=category,
            message=f"Required top-level field '{field}' is missing.",
            module=module,
            path=f"{path}/{field}" if path else field,
            recommendation=f"Add the missing '{field}' field.",
            blocking=True,
        )
        return False
    return True


def _check_field_type(
    node: dict[str, Any],
    field: str,
    expected_type: type,
    issues: list[ValidationIssue],
    path: str,
    category: ValidationCategory,
    module: str = "",
) -> bool:
    """Check that a field has the expected type.

    Args:
        node:          The dictionary to inspect.
        field:         The field name to check.
        expected_type: The expected type (e.g. ``dict``, ``list``, ``str``).
        issues:        The accumulated issues list.
        path:          JSON-path prefix for the field.
        category:      The validation category.
        module:        Optional source module name.

    Returns:
        ``True`` if the field has the expected type.

    """
    if field in node and node[field] is not None and not isinstance(node[field], expected_type):
        _add_issue(
            issues=issues,
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category=category,
            message=(
                f"Field '{field}' has wrong type: "
                f"expected {expected_type.__name__}, "
                f"got {type(node[field]).__name__}."
            ),
            module=module,
            path=f"{path}/{field}",
            recommendation=f"Change '{field}' to {expected_type.__name__}.",
            blocking=True,
        )
        return False
    return True


# ---------------------------------------------------------------------------
# JSON path builder
# ---------------------------------------------------------------------------


def _get_json_path(
    node_key: str,
    index: int | None = None,
    parent_path: str = "",
) -> str:
    """Build a JSON-path string for an object or array element.

    Args:
        node_key:    The key or name of the node.
        index:       Optional array index.
        parent_path: The parent path prefix.

    Returns:
        A JSON-path string (e.g. ``"scenes[0].tracks[1]"``).

    """
    base = f"{parent_path}/{node_key}" if parent_path else node_key
    if index is not None:
        return f"{base}[{index}]"
    return base


# ---------------------------------------------------------------------------
# Status and readiness determination
# ---------------------------------------------------------------------------


def _determine_status(
    issues: list[ValidationIssue],
) -> ValidationStatus:
    """Determine overall status from the issue list.

    Args:
        issues: All issues found during validation.

    Returns:
        The overall ``ValidationStatus``.

    """
    has_critical = any(issue.severity == ValidationSeverity.CRITICAL for issue in issues)
    has_error = any(issue.severity == ValidationSeverity.ERROR for issue in issues)
    has_warning = any(issue.severity == ValidationSeverity.WARNING for issue in issues)

    if has_critical:
        return ValidationStatus.BLOCKED
    if has_error:
        return ValidationStatus.FAIL
    if has_warning:
        return ValidationStatus.WARN
    return ValidationStatus.PASS


def _determine_export_readiness(
    issues: list[ValidationIssue],
) -> ExportReadiness:
    """Determine export readiness from the issue list.

    Args:
        issues: All issues found during validation.

    Returns:
        The ``ExportReadiness`` classification.

    """
    has_critical_or_error = any(
        issue.severity in (ValidationSeverity.CRITICAL, ValidationSeverity.ERROR)
        for issue in issues
    )
    has_warning = any(issue.severity == ValidationSeverity.WARNING for issue in issues)

    if has_critical_or_error:
        return ExportReadiness.NOT_READY
    if has_warning:
        return ExportReadiness.RENDERABLE
    return ExportReadiness.PUBLISHABLE


# ---------------------------------------------------------------------------
# Default pipeline factory
# ---------------------------------------------------------------------------


def _build_default_pipeline(registry: RuleRegistry) -> ValidationPipeline:
    """Construct the default pipeline with all built-in stages.

    Uses lazy imports to avoid circular dependency between ``validator``
    and ``stages``.

    Stage order:
        1. ProjectStage
        2. StructureStage
        3. WorkflowStage
        4. ScriptStage
        5. SceneStage
        6. TimelineStage
        7. NarrationStage
        8. AssetStage
        9. RendererStage
       10. CrossReferenceStage
       11. ExportStage

    SummaryStage (stage 12) is handled by the pipeline orchestrator.

    Args:
        registry: The rule registry to pass to each stage.

    Returns:
        A fully populated ``ValidationPipeline``.

    """
    from docshort.validate.stages.asset_stage import AssetStage
    from docshort.validate.stages.cross_reference_stage import CrossReferenceStage
    from docshort.validate.stages.export_stage import ExportStage
    from docshort.validate.stages.narration_stage import NarrationStage
    from docshort.validate.stages.project_stage import ProjectStage
    from docshort.validate.stages.renderer_stage import RendererStage
    from docshort.validate.stages.scene_stage import SceneStage
    from docshort.validate.stages.script_stage import ScriptStage
    from docshort.validate.stages.structure_stage import StructureStage
    from docshort.validate.stages.timeline_stage import TimelineStage
    from docshort.validate.stages.workflow_stage import WorkflowStage

    stages: list[ValidationStage] = [
        ProjectStage(registry),  # Stage 1: Project-level validation
        StructureStage(registry),  # Stage 2: Root structure & layout
        WorkflowStage(registry),  # Stage 3: Workflow integrity
        ScriptStage(registry),  # Stage 4: Script/narration structure
        SceneStage(registry),  # Stage 5: Scene-level validation
        TimelineStage(registry),  # Stage 6: Timeline integrity
        NarrationStage(registry),  # Stage 7: Narration consistency
        AssetStage(registry),  # Stage 8: Asset references
        RendererStage(registry),  # Stage 9: Renderer configuration
        CrossReferenceStage(registry),  # Stage 10: Cross-module references
        ExportStage(registry),  # Stage 11: Export readiness
    ]
    return ValidationPipeline(stages)


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------


def validate_validation_request(request: ValidationRequest) -> None:
    """Validate a ``ValidationRequest`` before processing.

    Checks:

    - ``project`` is non-``None`` (``AITLProject`` or ``Mapping``)
    - ``mode`` is a known ``ValidationMode``
    - ``options`` is ``None`` or a ``dict``

    Args:
        request: The request to validate.

    Raises:
        ValidationRequestError: On the first failure.

    """
    if request.project is None:
        raise ValidationRequestError("ValidationRequest.project must not be None.")
    if not isinstance(request.project, (AITLProject, Mapping)):
        raise ValidationRequestError(
            "ValidationRequest.project must be an AITLProject or "
            f"Mapping, got {type(request.project).__name__}."
        )
    if not isinstance(request.mode, ValidationMode):
        raise ValidationRequestError(
            f"ValidationRequest.mode must be a ValidationMode, got {type(request.mode).__name__}."
        )
    if request.options is not None and not isinstance(request.options, dict):
        raise ValidationRequestError(
            "ValidationRequest.options must be a dict or None, "
            f"got {type(request.options).__name__}."
        )
    if request.metadata is not None and not isinstance(request.metadata, dict):
        raise ValidationRequestError(
            "ValidationRequest.metadata must be a dict or None, "
            f"got {type(request.metadata).__name__}."
        )


# ---------------------------------------------------------------------------
# AITLValidator
# ---------------------------------------------------------------------------


class AITLValidator:
    """Orchestrator for project-level AITL validation.

    Pipeline: ``ValidationRequest`` -> normalize -> run ``ValidationStage[]`` ->
    ``ValidationReport``

    Accepts both typed ``AITLProject`` models and plain dicts. Input is
    normalized into a read-only representation internally. The caller's
    original object is never mutated.

    **Responsibilities:** ONLY validation orchestration and issue aggregation.
    **Never owns:** AI, rendering, generation, caching, workflow execution.
    """

    def __init__(
        self,
        rule_registry: RuleRegistry | None = None,
    ) -> None:
        """Initialize the validator.

        If no ``RuleRegistry`` is provided, a default registry is created
        with all built-in rules registered. Callers may supply a custom
        registry with additional plugin-defined rules.

        The validator is stateless. All configuration comes from the
        ``ValidationRequest``.
        """
        if rule_registry is not None:
            self._rule_registry = rule_registry
            self._pipeline = self._build_pipeline(rule_registry)
        else:
            self._rule_registry = RuleRegistry()
            self._pipeline = _build_default_pipeline(self._rule_registry)

    @staticmethod
    def _build_pipeline(registry: RuleRegistry) -> ValidationPipeline:
        """Build a pipeline using an externally provided registry.

        Uses lazy imports to avoid circular dependency.

        Args:
            registry: The externally provided rule registry.

        Returns:
            A ``ValidationPipeline``.

        """
        from docshort.validate.stages.asset_stage import AssetStage
        from docshort.validate.stages.cross_reference_stage import CrossReferenceStage
        from docshort.validate.stages.export_stage import ExportStage
        from docshort.validate.stages.narration_stage import NarrationStage
        from docshort.validate.stages.project_stage import ProjectStage
        from docshort.validate.stages.renderer_stage import RendererStage
        from docshort.validate.stages.scene_stage import SceneStage
        from docshort.validate.stages.script_stage import ScriptStage
        from docshort.validate.stages.structure_stage import StructureStage
        from docshort.validate.stages.timeline_stage import TimelineStage
        from docshort.validate.stages.workflow_stage import WorkflowStage

        stages: list[ValidationStage] = [
            ProjectStage(registry),
            StructureStage(registry),
            WorkflowStage(registry),
            ScriptStage(registry),
            SceneStage(registry),
            TimelineStage(registry),
            NarrationStage(registry),
            AssetStage(registry),
            RendererStage(registry),
            CrossReferenceStage(registry),
            ExportStage(registry),
        ]
        return ValidationPipeline(stages)

    @property
    def rule_registry(self) -> RuleRegistry:
        """The ``RuleRegistry`` used by this validator instance.

        Returns:
            The rule registry instance.

        """
        return self._rule_registry

    def validate(
        self,
        request: ValidationRequest,
    ) -> ValidationReport:
        """Validate a complete AITL project document.

        Normalizes the input (project or dict) into a read-only
        representation. Runs all applicable validation stages based on
        the request mode. Accumulates issues across all stages. Never
        short-circuits on ERROR-level issues unless CRITICAL is encountered.

        Args:
            request: The validation request containing the AITL document,
                     validation mode, and optional configuration.

        Returns:
            A ``ValidationReport`` containing all issues found, a pass/fail
            verdict, summary statistics, and export readiness classification.

        Raises:
            ValidationRequestError: If the request itself is malformed.

        """
        validate_validation_request(request)

        start_time = time.perf_counter()

        # Normalize
        normalized = NormalizedProject(request.project)

        # Run pipeline
        issues = self._pipeline.run(
            project=normalized,
            mode=request.mode,
            registry=self._rule_registry,
        )

        elapsed = (time.perf_counter() - start_time) * 1000.0

        # Build summary
        summary = _build_summary(
            issues=issues,
            normalized=normalized,
            mode=request.mode,
            elapsed_ms=elapsed,
        )

        # Determine status + readiness
        status = _determine_status(issues)
        export_ready = _determine_export_readiness(issues)

        return ValidationReport(
            valid=status in (ValidationStatus.PASS, ValidationStatus.WARN),
            status=status,
            issues=tuple(issues),
            summary=summary,
            export_ready=export_ready,
            request=request,
        )

    def validate_project(
        self,
        project: AITLProject | Mapping[str, Any],
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Validate an in-memory AITL project (convenience method).

        Wraps the project in a ``ValidationRequest`` and delegates to
        ``validate()``.

        Args:
            project: The AITL project document (typed model or plain dict).
            mode:    Validation strictness level.
            **options: Additional options forwarded to
                       ``ValidationRequest.options``.

        Returns:
            A ``ValidationReport``.

        """
        request = ValidationRequest(
            project=project,
            mode=mode,
            options=options if options else None,
        )
        return self.validate(request)

    def validate_file(
        self,
        path: str | Path,
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Validate an AITL JSON file from a file path.

        Reads the file, parses JSON, wraps in a ``ValidationRequest``, and
        delegates to ``validate()``.

        Args:
            path: Path to the ``.aitl.json`` file.
            mode: Validation strictness level.
            **options: Additional options.

        Returns:
            A ``ValidationReport``.

        Raises:
            ValidationIOError: If the file cannot be read or parsed as JSON.

        """
        try:
            file_path = Path(path)
            raw = file_path.read_text(encoding="utf-8")
            data: dict[str, Any] = json.loads(raw)
        except FileNotFoundError:
            raise ValidationIOError(f"AITL file not found: {path}") from None
        except json.JSONDecodeError as exc:
            raise ValidationIOError(f"Failed to parse AITL file '{path}' as JSON: {exc}") from exc
        except OSError as exc:
            raise ValidationIOError(f"Failed to read AITL file '{path}': {exc}") from exc

        return self.validate_project(data, mode=mode, **options)

    def validate_path(
        self,
        path: str | Path,
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Alias for :meth:`validate_file`.

        Provided for API discoverability.

        Args:
            path: Path to the ``.aitl.json`` file.
            mode: Validation strictness level.
            **options: Additional options.

        Returns:
            A ``ValidationReport``.

        """
        return self.validate_file(path, mode=mode, **options)

    def validate_bytes(
        self,
        data: bytes,
        mode: ValidationMode = ValidationMode.NORMAL,
        **options: Any,
    ) -> ValidationReport:
        """Validate AITL JSON from raw bytes.

        Parses the bytes as UTF-8 JSON, wraps in a ``ValidationRequest``,
        and delegates to ``validate()``. Useful for REST API endpoints and
        pipeline integration where the document arrives as bytes.

        Args:
            data: UTF-8 encoded JSON bytes of the AITL document.
            mode: Validation strictness level.
            **options: Additional options.

        Returns:
            A ``ValidationReport``.

        Raises:
            ValidationIOError: If the bytes cannot be parsed as JSON.

        """
        try:
            decoded = data.decode("utf-8")
            parsed: dict[str, Any] = json.loads(decoded)
        except UnicodeDecodeError as exc:
            raise ValidationIOError(f"Failed to decode bytes as UTF-8: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ValidationIOError(f"Failed to parse bytes as JSON: {exc}") from exc

        return self.validate_project(parsed, mode=mode, **options)


# ---------------------------------------------------------------------------
# Summary builder
# ---------------------------------------------------------------------------


def _build_summary(
    issues: list[ValidationIssue],
    normalized: NormalizedProject,
    mode: ValidationMode,
    elapsed_ms: float,
) -> ValidationSummary:
    """Build a ``ValidationSummary`` from validation results.

    Args:
        issues:     All issues found.
        normalized: The normalized project (for object counts).
        mode:       The validation mode used.
        elapsed_ms: Execution time in milliseconds.

    Returns:
        A populated ``ValidationSummary``.

    """
    by_severity: dict[str, int] = {
        "info": 0,
        "warning": 0,
        "error": 0,
        "critical": 0,
    }
    by_category: dict[str, int] = {}
    by_module: dict[str, int] = {}

    for issue in issues:
        by_severity[issue.severity.value] = by_severity.get(issue.severity.value, 0) + 1
        cat = issue.category.value
        by_category[cat] = by_category.get(cat, 0) + 1
        mod = issue.module
        if mod:
            by_module[mod] = by_module.get(mod, 0) + 1

    # Object counts
    object_counts: dict[str, int] = {}
    raw = normalized.raw
    timeline = raw.get("timeline")
    if isinstance(timeline, dict):
        scenes = timeline.get("scenes")
        if isinstance(scenes, list):
            object_counts["scenes"] = len(scenes)
            track_count = 0
            segment_count = 0
            for scene in scenes:
                if isinstance(scene, dict):
                    tracks = scene.get("tracks")
                    if isinstance(tracks, list):
                        track_count += len(tracks)
                        for track in tracks:
                            if isinstance(track, dict):
                                segments = track.get("segments")
                                if isinstance(segments, list):
                                    segment_count += len(segments)
            if track_count:
                object_counts["tracks"] = track_count
            if segment_count:
                object_counts["segments"] = segment_count

    assets = raw.get("assets")
    if isinstance(assets, list):
        object_counts["assets"] = len(assets)

    schema_version: str = ""
    aitl_schema = raw.get("aitl_schema")
    if aitl_schema:
        schema_version = str(aitl_schema)

    return ValidationSummary(
        total_issues=len(issues),
        by_severity=_sort_dict(by_severity),
        by_category=_sort_dict(by_category),
        by_module=_sort_dict(by_module),
        object_counts=_sort_dict(object_counts),
        validated_items=len(issues),
        checked_rules=len({i.code for i in issues}),
        schema_version=schema_version,
        validation_mode=mode.value,
        execution_time_ms=round(elapsed_ms, 2),
    )


def _sort_dict(d: dict[str, int]) -> dict[str, int]:
    """Return a dict sorted by keys for deterministic output.

    Args:
        d: The dictionary to sort.

    Returns:
        A new dict with keys in sorted order.

    """
    return dict(sorted(d.items()))


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------


def validate_project(
    project: AITLProject | Mapping[str, Any],
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Validate a complete AITL project document (convenience function).

    Creates an ``AITLValidator`` instance and calls :meth:`validate_project`.

    Args:
        project: The AITL project document (typed model or plain dict).
        mode:    Validation strictness level.

    Returns:
        A ``ValidationReport``.

    """
    return AITLValidator().validate_project(project, mode=mode)


def validate_file(
    path: str | Path,
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Validate an AITL file from disk (convenience function).

    Args:
        path: Path to the AITL JSON file.
        mode: Validation strictness level.

    Returns:
        A ``ValidationReport``.

    """
    return AITLValidator().validate_file(path, mode=mode)


def validate_path(
    path: str | Path,
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Alias for :func:`validate_file` (convenience function).

    Args:
        path: Path to the AITL JSON file.
        mode: Validation strictness level.

    Returns:
        A ``ValidationReport``.

    """
    return AITLValidator().validate_path(path, mode=mode)


def validate_bytes(
    data: bytes,
    mode: ValidationMode = ValidationMode.NORMAL,
) -> ValidationReport:
    """Validate AITL JSON from raw bytes (convenience function).

    Args:
        data: UTF-8 encoded JSON bytes.
        mode: Validation strictness level.

    Returns:
        A ``ValidationReport``.

    """
    return AITLValidator().validate_bytes(data, mode=mode)
