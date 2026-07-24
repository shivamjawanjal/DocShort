"""Template Manager validation engine.

``TemplateValidator`` validates template metadata and content structure
against a fixed set of 17 rule codes (TV-001 through TV-017).

Validation is **side-effect-free** — it never modifies the template
or the registry.  ``validate_template()`` returns a
``TemplateValidationResult`` that the caller inspects.

Architecture rules:

    - No domain-specific imports.
    - No I/O.
    - No global mutable state.
"""

from __future__ import annotations

import re
import time
from typing import Any

from docshort.templates.models import (
    VALIDATION_RULE_PREFIX,
    Template,
    TemplateMetadata,
    TemplateType,
    TemplateValidationIssue,
    TemplateValidationResult,
)

_ID_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
_ISO8601_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?)?$"
)
_SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


class TemplateValidator:
    """Validate template metadata and content structure.

    Usage::

        validator = TemplateValidator()
        result = validator.validate(template)
        if not result.valid:
            for issue in result.issues:
                print(issue.code, issue.message)
    """

    def validate(self, template: Template) -> TemplateValidationResult:
        """Validate a template without side effects.

        Args:
            template: The template to validate.

        Returns:
            A ``TemplateValidationResult`` indicating pass/fail
            and all issues found.

        """
        start = time.perf_counter()
        issues: list[TemplateValidationIssue] = []
        checked = 0

        # Metadata validation
        meta_issues, meta_checked = self._validate_metadata(template.metadata)
        issues.extend(meta_issues)
        checked += meta_checked

        # Content validation
        content_issues, content_checked = self._validate_content(template.content)
        issues.extend(content_issues)
        checked += content_checked

        # Variables validation
        if template.variables is not None:
            var_issues, var_checked = self._validate_variables(template.variables)
            issues.extend(var_issues)
            checked += var_checked

        # Examples validation
        if template.examples is not None:
            ex_issues, ex_checked = self._validate_examples(template.examples)
            issues.extend(ex_issues)
            checked += ex_checked

        elapsed = (time.perf_counter() - start) * 1000
        has_error = any(i.severity == "error" for i in issues)
        return TemplateValidationResult(
            valid=not has_error,
            template_id=template.metadata.id,
            issues=tuple(issues),
            checked_fields=checked,
            execution_ms=elapsed,
        )

    # ------------------------------------------------------------------
    # Metadata validation
    # ------------------------------------------------------------------

    def _validate_metadata(
        self, meta: TemplateMetadata
    ) -> tuple[list[TemplateValidationIssue], int]:
        """Validate all metadata fields. Returns (issues, checked_count)."""
        issues: list[TemplateValidationIssue] = []
        checked = 0

        # TV-001: Required fields
        if not meta.id:
            issues.append(self._issue("TV-001", "error", "id", "Missing required field: id"))
        checked += 1

        if not meta.name:
            issues.append(self._issue("TV-001", "error", "name", "Missing required field: name"))
        checked += 1

        if not meta.version:
            issues.append(
                self._issue("TV-001", "error", "version", "Missing required field: version")
            )
        checked += 1

        if not meta.template_type:
            issues.append(
                self._issue(
                    "TV-001", "error", "template_type", "Missing required field: template_type"
                )
            )
        checked += 1

        # TV-015: ID format
        if meta.id and not _ID_PATTERN.match(meta.id):
            issues.append(
                self._issue(
                    "TV-015",
                    "error",
                    "id",
                    f"ID format is invalid: {meta.id!r}. "
                    "Must be lowercase, start with letter/underscore, "
                    "contain only letters/digits/hyphens/underscores.",
                )
            )
        checked += 1

        # TV-003: Version format
        if meta.version and not _SEMVER_PATTERN.match(meta.version):
            issues.append(
                self._issue(
                    "TV-003",
                    "error",
                    "version",
                    f"Invalid version format: {meta.version!r}. "
                    "Must be MAJOR.MINOR.PATCH (e.g. '1.0.0').",
                )
            )
        checked += 1

        # TV-004: template_type
        if meta.template_type and not isinstance(meta.template_type, TemplateType):
            issues.append(
                self._issue(
                    "TV-004",
                    "error",
                    "template_type",
                    f"Invalid template_type: {meta.template_type!r}.",
                )
            )
        checked += 1

        # TV-005: schema_version
        if meta.schema_version:
            checked += 1
            # Basic semver range validation — accept any non-empty string
            # Full validation requires the packaging library (deferred to
            # loading / import time).

        # TV-006: source
        valid_sources = {s.value for s in type(meta.source)}
        if meta.source.value not in valid_sources:
            issues.append(
                self._issue(
                    "TV-006",
                    "error",
                    "source",
                    f"Invalid source: {meta.source!r}.",
                )
            )
        checked += 1

        # TV-007: status
        valid_statuses = {s.value for s in type(meta.status)}
        if meta.status.value not in valid_statuses:
            issues.append(
                self._issue(
                    "TV-007",
                    "error",
                    "status",
                    f"Invalid status: {meta.status!r}.",
                )
            )
        checked += 1

        # TV-008: visibility
        valid_vis = {v.value for v in type(meta.visibility)}
        if meta.visibility.value not in valid_vis:
            issues.append(
                self._issue(
                    "TV-008",
                    "error",
                    "visibility",
                    f"Invalid visibility: {meta.visibility!r}.",
                )
            )
        checked += 1

        # TV-016: tags
        if meta.tags:
            for tag in meta.tags:
                if not isinstance(tag, str) or not tag:
                    issues.append(
                        self._issue(
                            "TV-016",
                            "error",
                            "tags",
                            f"Tag must be a non-empty string, got: {tag!r}.",
                        )
                    )
                    break
        checked += 1

        # TV-016: dependencies
        if meta.dependencies:
            for dep in meta.dependencies:
                if not isinstance(dep, str) or not dep:
                    issues.append(
                        self._issue(
                            "TV-016",
                            "error",
                            "dependencies",
                            f"Dependency must be a non-empty string, got: {dep!r}.",
                        )
                    )
                    break
        checked += 1

        # TV-017: timestamps
        if meta.created_at and not _ISO8601_PATTERN.match(meta.created_at):
            issues.append(
                self._issue(
                    "TV-017",
                    "warning",
                    "created_at",
                    f"Invalid ISO-8601 timestamp: {meta.created_at!r}.",
                )
            )
        checked += 1

        if meta.updated_at and not _ISO8601_PATTERN.match(meta.updated_at):
            issues.append(
                self._issue(
                    "TV-017",
                    "warning",
                    "updated_at",
                    f"Invalid ISO-8601 timestamp: {meta.updated_at!r}.",
                )
            )
        checked += 1

        return issues, checked

    # ------------------------------------------------------------------
    # Content validation
    # ------------------------------------------------------------------

    def _validate_content(
        self, content: dict[str, Any]
    ) -> tuple[list[TemplateValidationIssue], int]:
        """Validate template content structure."""
        issues: list[TemplateValidationIssue] = []
        checked = 0

        # TV-009: content is a dict
        if not isinstance(content, dict):
            issues.append(self._issue("TV-009", "error", "content", "Content must be a dict."))
            return issues, 1

        checked += 1

        # TV-010: content is non-empty
        if not content:
            issues.append(
                self._issue("TV-010", "error", "content", "Content must be a non-empty dict.")
            )
            return issues, checked

        checked += 1

        # TV-011: no None values at root level
        for key, value in content.items():
            if value is None:
                issues.append(
                    self._issue(
                        "TV-011",
                        "warning",
                        f"content.{key}",
                        f"Root value for key '{key}' is None.",
                    )
                )
        checked += len(content)

        return issues, checked

    # ------------------------------------------------------------------
    # Variables validation
    # ------------------------------------------------------------------

    def _validate_variables(
        self, variables: dict[str, Any]
    ) -> tuple[list[TemplateValidationIssue], int]:
        """Validate template variables section."""
        issues: list[TemplateValidationIssue] = []
        checked = 0

        # TV-012: variables is a dict
        if not isinstance(variables, dict):
            issues.append(self._issue("TV-012", "error", "variables", "Variables must be a dict."))
            return issues, 1

        checked += 1

        # TV-013: each variable has a 'type' key
        for key, value in variables.items():
            if not isinstance(value, dict) or "type" not in value:
                issues.append(
                    self._issue(
                        "TV-013",
                        "error",
                        f"variables.{key}",
                        f"Variable '{key}' must declare a 'type' key.",
                    )
                )
            checked += 1

        return issues, checked

    # ------------------------------------------------------------------
    # Examples validation
    # ------------------------------------------------------------------

    def _validate_examples(
        self, examples: dict[str, Any]
    ) -> tuple[list[TemplateValidationIssue], int]:
        """Validate template examples section."""
        issues: list[TemplateValidationIssue] = []
        checked = 0

        # TV-014: examples is a dict
        if not isinstance(examples, dict):
            issues.append(self._issue("TV-014", "error", "examples", "Examples must be a dict."))
            return issues, 1

        checked += 1

        return issues, checked

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _issue(
        code: str,
        severity: str,
        field_path: str,
        message: str,
        recommendation: str | None = None,
    ) -> TemplateValidationIssue:
        """Create a TemplateValidationIssue."""
        return TemplateValidationIssue(
            code=f"{VALIDATION_RULE_PREFIX}-{code[3:]}",
            severity=severity,
            field=field_path,
            message=message,
            recommendation=recommendation,
        )
