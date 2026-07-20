"""Tests for internal validator helper functions."""

from __future__ import annotations

import pytest

from docshort.validate.models import (
    ExportReadiness,
    ValidationCategory,
    ValidationIssue,
    ValidationSeverity,
    ValidationStatus,
)
from docshort.validate.validator import (
    _add_issue,
    _check_field_type,
    _check_required_field,
    _determine_export_readiness,
    _determine_status,
    _get_json_path,
    _is_valid_uri,
)


# ===================================================================
# _add_issue
# ===================================================================


class TestAddIssue:
    """_add_issue helper."""

    def test_appends_issue(self) -> None:
        """Issue is appended to the list."""
        issues: list[ValidationIssue] = []
        _add_issue(
            issues=issues,
            code="P-001",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.PROJECT,
            message="Test error",
        )
        assert len(issues) == 1
        assert issues[0].code == "P-001"
        assert issues[0].severity == ValidationSeverity.ERROR

    def test_minimal_issue(self) -> None:
        """Minimal required fields create a valid issue."""
        issues: list[ValidationIssue] = []
        _add_issue(
            issues=issues,
            code="I-001",
            severity=ValidationSeverity.INFO,
            category=ValidationCategory.METADATA,
            message="Info message",
        )
        assert issues[0].module == ""
        assert issues[0].path == ""

    def test_full_issue(self) -> None:
        """All optional fields are propagated."""
        issues: list[ValidationIssue] = []
        _add_issue(
            issues=issues,
            code="P-003",
            severity=ValidationSeverity.WARNING,
            category=ValidationCategory.PROJECT,
            message="Missing metadata",
            module="project",
            path="metadata/title",
            recommendation="Add title",
            fix_hint="Set metadata.title",
            blocking=False,
        )
        issue = issues[0]
        assert issue.module == "project"
        assert issue.path == "metadata/title"
        assert issue.recommendation == "Add title"
        assert issue.fix_hint == "Set metadata.title"
        assert issue.recoverable is True


# ===================================================================
# _check_required_field
# ===================================================================


class TestCheckRequiredField:
    """_check_required_field helper."""

    def test_field_present(self) -> None:
        """Present field returns True."""
        issues: list[ValidationIssue] = []
        result = _check_required_field(
            node={"name": "test"},
            field="name",
            issues=issues,
            path="",
            category=ValidationCategory.PROJECT,
        )
        assert result is True
        assert len(issues) == 0

    def test_field_missing(self) -> None:
        """Missing field returns False and adds issue."""
        issues: list[ValidationIssue] = []
        result = _check_required_field(
            node={},
            field="name",
            issues=issues,
            path="root",
            category=ValidationCategory.PROJECT,
        )
        assert result is False
        assert len(issues) == 1
        assert issues[0].code == "P-001"
        assert issues[0].blocking is True

    def test_field_none(self) -> None:
        """None field returns False and adds issue."""
        issues: list[ValidationIssue] = []
        result = _check_required_field(
            node={"name": None},
            field="name",
            issues=issues,
            path="root",
            category=ValidationCategory.PROJECT,
        )
        assert result is False
        assert len(issues) == 1


# ===================================================================
# _check_field_type
# ===================================================================


class TestCheckFieldType:
    """_check_field_type helper."""

    def test_correct_type(self) -> None:
        """Correct type returns True."""
        issues: list[ValidationIssue] = []
        result = _check_field_type(
            node={"data": {"key": "value"}},
            field="data",
            expected_type=dict,
            issues=issues,
            path="",
            category=ValidationCategory.PROJECT,
        )
        assert result is True
        assert len(issues) == 0

    def test_wrong_type(self) -> None:
        """Wrong type returns False and adds issue."""
        issues: list[ValidationIssue] = []
        result = _check_field_type(
            node={"data": "not_a_dict"},
            field="data",
            expected_type=dict,
            issues=issues,
            path="root",
            category=ValidationCategory.PROJECT,
        )
        assert result is False
        assert len(issues) == 1
        assert issues[0].blocking is True

    def test_missing_field_skipped(self) -> None:
        """Missing field is skipped (returns True)."""
        issues: list[ValidationIssue] = []
        result = _check_field_type(
            node={},
            field="data",
            expected_type=dict,
            issues=issues,
            path="",
            category=ValidationCategory.PROJECT,
        )
        assert result is True
        assert len(issues) == 0

    def test_none_field_skipped(self) -> None:
        """None field is skipped (returns True)."""
        issues: list[ValidationIssue] = []
        result = _check_field_type(
            node={"data": None},
            field="data",
            expected_type=dict,
            issues=issues,
            path="",
            category=ValidationCategory.PROJECT,
        )
        assert result is True
        assert len(issues) == 0


# ===================================================================
# _is_valid_uri
# ===================================================================


class TestIsValidURI:
    """_is_valid_uri helper."""

    def test_valid_file_uri(self) -> None:
        """file:// URIs must be valid."""
        assert _is_valid_uri("file:///path/to/asset.mp4") is True

    def test_valid_https_uri(self) -> None:
        """https:// URIs must be valid."""
        assert _is_valid_uri("https://example.com/asset.mp4") is True

    def test_valid_data_uri(self) -> None:
        """data: URIs must be valid."""
        assert _is_valid_uri("data:image/png;base64,iVBORw0KGgo=") is True

    def test_valid_generated_uri(self) -> None:
        """generated:// URIs must be valid."""
        assert _is_valid_uri("generated://scene-001/asset") is True

    def test_valid_plugin_uri(self) -> None:
        """plugin:// URIs must be valid."""
        assert _is_valid_uri("plugin://myplugin/resource") is True

    def test_invalid_scheme(self) -> None:
        """Unrecognized scheme must return False."""
        assert _is_valid_uri("blah://test") is False

    def test_missing_scheme(self) -> None:
        """Missing scheme must return False."""
        assert _is_valid_uri("/path/to/file") is False

    def test_empty_string(self) -> None:
        """Empty string must return False."""
        assert _is_valid_uri("") is False

    def test_none_value(self) -> None:
        """None must return False."""
        assert _is_valid_uri(None) is False  # type: ignore[arg-type]

    def test_random_string(self) -> None:
        """Random string without URI format must return False."""
        assert _is_valid_uri("just a string") is False


# ===================================================================
# _get_json_path
# ===================================================================


class TestGetJsonPath:
    """_get_json_path helper."""

    def test_no_parent(self) -> None:
        """Path without parent."""
        assert _get_json_path("scenes") == "scenes"

    def test_with_index(self) -> None:
        """Path with array index."""
        assert _get_json_path("scenes", index=0) == "scenes[0]"

    def test_with_parent(self) -> None:
        """Path with parent prefix."""
        assert _get_json_path("tracks", index=1, parent_path="scenes[0]") == "scenes[0]/tracks[1]"

    def test_nested_path(self) -> None:
        """Nested path construction."""
        path = _get_json_path(
            "segments", index=2,
            parent_path=_get_json_path(
                "tracks", index=0,
                parent_path=_get_json_path("scenes", index=1),
            ),
        )
        assert path == "scenes[1]/tracks[0]/segments[2]"


# ===================================================================
# _determine_status
# ===================================================================


class TestDetermineStatus:
    """_determine_status helper."""

    def test_no_issues(self) -> None:
        """No issues returns PASS."""
        assert _determine_status([]) == ValidationStatus.PASS

    def test_info_only(self) -> None:
        """Only INFO issues returns PASS."""
        issues = [
            ValidationIssue(code="I-001", severity=ValidationSeverity.INFO,
                           category=ValidationCategory.METADATA, message="info"),
        ]
        assert _determine_status(issues) == ValidationStatus.PASS

    def test_warning(self) -> None:
        """WARNING issues (no ERROR/CRITICAL) returns WARN."""
        issues = [
            ValidationIssue(code="W-001", severity=ValidationSeverity.WARNING,
                           category=ValidationCategory.PROJECT, message="warn"),
        ]
        assert _determine_status(issues) == ValidationStatus.WARN

    def test_error(self) -> None:
        """ERROR issues returns FAIL."""
        issues = [
            ValidationIssue(code="E-001", severity=ValidationSeverity.ERROR,
                           category=ValidationCategory.PROJECT, message="error"),
        ]
        assert _determine_status(issues) == ValidationStatus.FAIL

    def test_critical(self) -> None:
        """CRITICAL issues returns BLOCKED."""
        issues = [
            ValidationIssue(code="C-001", severity=ValidationSeverity.CRITICAL,
                           category=ValidationCategory.PROJECT, message="critical"),
        ]
        assert _determine_status(issues) == ValidationStatus.BLOCKED

    def test_critical_overrides_error(self) -> None:
        """CRITICAL overrides ERROR."""
        issues = [
            ValidationIssue(code="E-001", severity=ValidationSeverity.ERROR,
                           category=ValidationCategory.PROJECT, message="error"),
            ValidationIssue(code="C-001", severity=ValidationSeverity.CRITICAL,
                           category=ValidationCategory.PROJECT, message="critical"),
        ]
        assert _determine_status(issues) == ValidationStatus.BLOCKED

    def test_warning_with_info(self) -> None:
        """WARNING with INFO returns WARN."""
        issues = [
            ValidationIssue(code="I-001", severity=ValidationSeverity.INFO,
                           category=ValidationCategory.METADATA, message="info"),
            ValidationIssue(code="W-001", severity=ValidationSeverity.WARNING,
                           category=ValidationCategory.PROJECT, message="warn"),
        ]
        assert _determine_status(issues) == ValidationStatus.WARN


# ===================================================================
# _determine_export_readiness
# ===================================================================


class TestDetermineExportReadiness:
    """_determine_export_readiness helper."""

    def test_no_issues(self) -> None:
        """No issues returns PUBLISHABLE."""
        assert _determine_export_readiness([]) == ExportReadiness.PUBLISHABLE

    def test_info_only(self) -> None:
        """Only INFO returns PUBLISHABLE."""
        issues = [
            ValidationIssue(code="I-001", severity=ValidationSeverity.INFO,
                           category=ValidationCategory.METADATA, message="info"),
        ]
        assert _determine_export_readiness(issues) == ExportReadiness.PUBLISHABLE

    def test_warning_only(self) -> None:
        """WARNING only returns RENDERABLE."""
        issues = [
            ValidationIssue(code="W-001", severity=ValidationSeverity.WARNING,
                           category=ValidationCategory.PROJECT, message="warn"),
        ]
        assert _determine_export_readiness(issues) == ExportReadiness.RENDERABLE

    def test_error(self) -> None:
        """ERROR returns NOT_READY."""
        issues = [
            ValidationIssue(code="E-001", severity=ValidationSeverity.ERROR,
                           category=ValidationCategory.PROJECT, message="error"),
        ]
        assert _determine_export_readiness(issues) == ExportReadiness.NOT_READY

    def test_critical(self) -> None:
        """CRITICAL returns NOT_READY."""
        issues = [
            ValidationIssue(code="C-001", severity=ValidationSeverity.CRITICAL,
                           category=ValidationCategory.PROJECT, message="critical"),
        ]
        assert _determine_export_readiness(issues) == ExportReadiness.NOT_READY

    def test_warning_with_info(self) -> None:
        """WARNING with INFO returns RENDERABLE."""
        issues = [
            ValidationIssue(code="I-001", severity=ValidationSeverity.INFO,
                           category=ValidationCategory.METADATA, message="info"),
            ValidationIssue(code="W-001", severity=ValidationSeverity.WARNING,
                           category=ValidationCategory.PROJECT, message="warn"),
        ]
        assert _determine_export_readiness(issues) == ExportReadiness.RENDERABLE

    def test_mixed_severity(self) -> None:
        """Mixed ERROR/WARNING returns NOT_READY."""
        issues = [
            ValidationIssue(code="E-001", severity=ValidationSeverity.ERROR,
                           category=ValidationCategory.PROJECT, message="error"),
            ValidationIssue(code="W-001", severity=ValidationSeverity.WARNING,
                           category=ValidationCategory.PROJECT, message="warn"),
        ]
        assert _determine_export_readiness(issues) == ExportReadiness.NOT_READY
