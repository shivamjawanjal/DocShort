"""AITL Validator - final quality gate before rendering and export.

The ``docshort.validate`` module validates a complete AITL project document
against structural, semantic, timing, asset, narration, render, cache, and
cross-reference rules. It accepts both typed project models (``AITLProject``)
and plain dictionaries, normalizing them internally into a read-only
representation.

Usage::

    from docshort.validate import AITLValidator

    validator = AITLValidator()
    report = validator.validate_project({"aitl_schema": "Project.1", ...})

    # Convenience functions
    import docshort.validate as v
    report = v.validate_project({"aitl_schema": "Project.1", ...})
    report = v.validate_file("path/to/project.aitl.json")
    report = v.validate_bytes(b'{"aitl_schema": "Project.1", ...}')
"""

from docshort.validate.exceptions import (
    ValidationCRITICALError,
    ValidationError,
    ValidationInternalError,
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
    ValidationRule,
    ValidationSeverity,
    ValidationStatus,
    ValidationSummary,
)
from docshort.validate.pipeline import ValidationPipeline, ValidationStage
from docshort.validate.rules import RuleRegistry
from docshort.validate.validator import (
    AITLValidator,
    validate_bytes,
    validate_file,
    validate_path,
    validate_project,
    validate_validation_request,
)

__all__ = [
    "AITLProject",
    "AITLValidator",
    "ExportReadiness",
    "NormalizedProject",
    "RuleRegistry",
    "ValidationCRITICALError",
    "ValidationCategory",
    "ValidationError",
    "ValidationIOError",
    "ValidationInternalError",
    "ValidationIssue",
    "ValidationMode",
    "ValidationPipeline",
    "ValidationReport",
    "ValidationRequest",
    "ValidationRequestError",
    "ValidationRule",
    "ValidationSeverity",
    "ValidationStage",
    "ValidationStatus",
    "ValidationSummary",
    "validate_bytes",
    "validate_file",
    "validate_path",
    "validate_project",
    "validate_validation_request",
]
