"""AITL Validator — final quality gate before rendering and export.

The ``AITLValidator`` orchestrates validation of a complete AITL project
document against structural, semantic, timing, asset, narration, render,
cache, and cross-reference rules.

It accepts both typed project models (``AITLProject``) and plain dictionaries
(``Mapping[str, Any]``), normalizing them internally into a read-only
representation.  The caller's original object is never mutated.

Usage::

    from docshort.validate import AITLValidator

    validator = AITLValidator()

    # Validate a dict
    report = validator.validate_project({"aitl_schema": "Project.1", ...})

    # Validate a typed model
    report = validator.validate_project(project_model)

    # Validate a file
    report = validator.validate_file("path/to/project.aitl.json")

    # Convenience
    import docshort.validate as v
    report = v.validate_project({"aitl_schema": "Project.1", ...})
"""

from __future__ import annotations

import json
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
    NormalizedProject,
    ValidationIssue,
    ValidationMode,
    ValidationReport,
    ValidationRequest,
    ValidationStatus,
    ValidationSummary,
)
from docshort.validate.pipeline import ValidationPipeline, ValidationStage
from docshort.validate.rules import RuleRegistry
from docshort.validate.stages import ProjectStage, StructureStage
from docshort.validate.validator import (
    _determine_export_readiness,
    _determine_status,
)

# ---------------------------------------------------------------------------
# Default pipeline factory
# ---------------------------------------------------------------------------


def _build_default_pipeline(registry: RuleRegistry) -> ValidationPipeline:
    """Construct the default pipeline with all built-in stages.

    Args:
        registry: The rule registry to pass to each stage.

    Returns:
        A fully populated ``ValidationPipeline``.

    """
    stages: list[ValidationStage] = [
        ProjectStage(registry),  # Stage 1: Project-level validation
        StructureStage(registry),  # Stage 2: Root structure & layout
    ]
    # Stages 3-12 are added in subsequent milestones.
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

    Pipeline: ``ValidationRequest`` → normalize → run ``ValidationStage[]`` →
    ``ValidationReport``

    Accepts both typed ``AITLProject`` models and plain dicts.  Input is
    normalized into a read-only representation internally.  The caller's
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
        with all built-in rules registered.  Callers may supply a custom
        registry with additional plugin-defined rules.

        The validator is stateless.  All configuration comes from the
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

        Args:
            registry: The externally provided rule registry.

        Returns:
            A ``ValidationPipeline``.

        """
        stages: list[ValidationStage] = [
            ProjectStage(registry),
            StructureStage(registry),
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
        representation.  Runs all applicable validation stages based on
        the request mode.  Accumulates issues across all stages.  Never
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
        and delegates to ``validate()``.  Useful for REST API endpoints and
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
        issues:    All issues found.
        normalized: The normalized project (for object counts).
        mode:      The validation mode used.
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


# ---------------------------------------------------------------------------
# Module convenience (optional)
# ---------------------------------------------------------------------------

#: Default validator instance for module-level convenience calls.
_DEFAULT_VALIDATOR = AITLValidator()
