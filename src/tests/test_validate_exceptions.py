"""Tests for the AITL Validator exception hierarchy."""

from __future__ import annotations

import pytest

from docshort.validate.exceptions import (
    ValidationCRITICALError,
    ValidationError,
    ValidationIOError,
    ValidationInternalError,
    ValidationRequestError,
)
from docshort.validate.models import ValidationIssue, ValidationSeverity


class TestExceptionHierarchyStructure:
    """Verify all exception classes exist and have correct inheritance."""

    def test_validation_error_is_exception(self) -> None:
        """ValidationError must inherit from Exception."""
        assert issubclass(ValidationError, Exception)

    def test_request_error_is_validation_error(self) -> None:
        """ValidationRequestError must inherit from ValidationError."""
        assert issubclass(ValidationRequestError, ValidationError)

    def test_io_error_is_validation_error(self) -> None:
        """ValidationIOError must inherit from ValidationError."""
        assert issubclass(ValidationIOError, ValidationError)

    def test_internal_error_is_validation_error(self) -> None:
        """ValidationInternalError must inherit from ValidationError."""
        assert issubclass(ValidationInternalError, ValidationError)

    def test_critical_error_is_validation_error(self) -> None:
        """ValidationCRITICALError must inherit from ValidationError."""
        assert issubclass(ValidationCRITICALError, ValidationError)

    def test_catch_all_as_validation_error(self) -> None:
        """All exceptions must be catchable by except ValidationError."""
        for exc in [
            ValidationRequestError("test"),
            ValidationIOError("test"),
            ValidationInternalError("test"),
        ]:
            caught = False
            try:
                raise exc
            except ValidationError:
                caught = True
            assert caught, f"{type(exc).__name__} not catchable"

    def test_critical_issue_attribute(self) -> None:
        """ValidationCRITICALError must store the triggering issue."""
        issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category="project",
            message="Test critical",
        )
        err = ValidationCRITICALError("Critical error", issue=issue)
        assert err.issue is issue
        assert err.issue.code == "P-001"


class TestValidationRequestError:
    """ValidationRequestError construction and attributes."""

    def test_default_construction(self) -> None:
        """Construct with just a message."""
        err = ValidationRequestError("Bad request")
        assert str(err) == "Bad request"
        assert err.stage is None
        assert err.path is None

    def test_with_stage_and_path(self) -> None:
        """Construct with optional stage and path."""
        err = ValidationRequestError("Bad", stage="validate", path="request")
        assert err.stage == "validate"
        assert err.path == "request"
        assert str(err) == "Bad"

    def test_message_preserved(self) -> None:
        """Exception message must be preserved in args."""
        msg = "Custom error message"
        err = ValidationRequestError(msg)
        assert err.args[0] == msg


class TestValidationIOError:
    """ValidationIOError for file I/O failures."""

    def test_file_not_found_scenario(self) -> None:
        """Simulate file-not-found error."""
        err = ValidationIOError("File not found: missing.aitl.json")
        assert "missing.aitl.json" in str(err)

    def test_json_parse_error_scenario(self) -> None:
        """Simulate JSON parse error."""
        err = ValidationIOError("Failed to parse JSON: Expecting value")
        assert "Expecting value" in str(err)


class TestValidationInternalError:
    """ValidationInternalError for unexpected internal bugs."""

    def test_construction(self) -> None:
        """Construct with message."""
        err = ValidationInternalError("Unexpected bug")
        assert "Unexpected" in str(err)


class TestValidationCRITICALError:
    """ValidationCRITICALError for short-circuit CRITICAL issues."""

    def test_with_issue(self) -> None:
        """Construct with message and issue."""
        issue = ValidationIssue(
            code="P-002",
            severity=ValidationSeverity.CRITICAL,
            category="project",
            message="Unknown version",
        )
        err = ValidationCRITICALError("version error", issue=issue, stage="project")
        assert err.issue.code == "P-002"
        assert err.stage == "project"

    def test_str_representation(self) -> None:
        """String representation includes message."""
        issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category="project",
            message="Missing field",
        )
        err = ValidationCRITICALError("Critical: missing field", issue=issue)
        assert "Critical" in str(err)
