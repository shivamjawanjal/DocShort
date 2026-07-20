"""Internal helper functions for the AITL Validator.

These helpers are used by validation stages to build issues and perform
common checks.  They are not part of the public API.
"""

from __future__ import annotations

import re
from typing import Any

from docshort.validate.models import (
    ExportReadiness,
    ValidationCategory,
    ValidationIssue,
    ValidationSeverity,
    ValidationStatus,
)

# ---------------------------------------------------------------------------
# URI validation
# ---------------------------------------------------------------------------

# Recognized URI schemes in DocShort AITL.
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

# Recognized schemes that use the opaque form (no //).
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
            path=f"{path}/{field}",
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
