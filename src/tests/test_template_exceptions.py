"""Comprehensive tests for Template Manager exceptions (TASK-016 Milestone 1).

Tests cover:

    - TemplateError (base)
    - TemplateNotFoundError
    - TemplateValidationError
    - TemplateDuplicateError
    - TemplateImportError
    - TemplateExportError
    - TemplateIOError
    - TemplateCompatibilityError
    - Hierarchy correctness
    - Attributes
    - Catchability
    - Edge cases

Target: 35 tests.
"""

from __future__ import annotations

import pytest

from docshort.templates import (
    TemplateCompatibilityError,
    TemplateDuplicateError,
    TemplateError,
    TemplateExportError,
    TemplateImportError,
    TemplateIOError,
    TemplateNotFoundError,
    TemplateValidationError,
)


class TestTemplateError:
    """Base exception tests."""

    def test_construction(self) -> None:
        exc = TemplateError("test message")
        assert str(exc) == "test message"
        assert exc.template_id is None

    def test_with_template_id(self) -> None:
        exc = TemplateError("msg", template_id="t1")
        assert exc.template_id == "t1"

    def test_is_exception(self) -> None:
        assert issubclass(TemplateError, Exception)

    def test_catchable(self) -> None:
        with pytest.raises(TemplateError):
            raise TemplateError("error")


class TestTemplateNotFoundError:
    """TemplateNotFoundError tests."""

    def test_construction(self) -> None:
        exc = TemplateNotFoundError("not found", template_id="t1")
        assert str(exc) == "not found"
        assert exc.template_id == "t1"

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateNotFoundError, TemplateError)

    def test_catchable_as_template_error(self) -> None:
        with pytest.raises(TemplateError):
            raise TemplateNotFoundError("missing")


class TestTemplateValidationError:
    """TemplateValidationError tests."""

    def test_construction(self) -> None:
        exc = TemplateValidationError("invalid")
        assert str(exc) == "invalid"
        assert exc.field is None
        assert exc.issues == ()

    def test_with_field(self) -> None:
        exc = TemplateValidationError("bad", field="id")
        assert exc.field == "id"

    def test_with_issues(self) -> None:
        issues = ("issue1", "issue2")
        exc = TemplateValidationError("bad", issues=issues)
        assert exc.issues == issues

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateValidationError, TemplateError)


class TestTemplateDuplicateError:
    """TemplateDuplicateError tests."""

    def test_construction(self) -> None:
        exc = TemplateDuplicateError("dup", template_id="t1")
        assert exc.template_id == "t1"
        assert exc.existing_source is None

    def test_with_existing_source(self) -> None:
        exc = TemplateDuplicateError("dup", template_id="t1", existing_source="builtin")
        assert exc.existing_source == "builtin"

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateDuplicateError, TemplateError)


class TestTemplateImportError:
    """TemplateImportError tests."""

    def test_construction(self) -> None:
        exc = TemplateImportError("parse failed")
        assert exc.format is None

    def test_with_format(self) -> None:
        exc = TemplateImportError("parse failed", format="yaml")
        assert exc.format == "yaml"

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateImportError, TemplateError)


class TestTemplateExportError:
    """TemplateExportError tests."""

    def test_construction(self) -> None:
        exc = TemplateExportError("export failed")
        assert str(exc) == "export failed"

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateExportError, TemplateError)


class TestTemplateIOError:
    """TemplateIOError tests."""

    def test_construction(self) -> None:
        exc = TemplateIOError("io error")
        assert exc.path is None

    def test_with_path(self) -> None:
        exc = TemplateIOError("io error", path="/tmp/file.yaml")
        assert exc.path == "/tmp/file.yaml"

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateIOError, TemplateError)


class TestTemplateCompatibilityError:
    """TemplateCompatibilityError tests."""

    def test_construction(self) -> None:
        exc = TemplateCompatibilityError("incompatible")
        assert exc.required == ""
        assert exc.actual == ""

    def test_with_versions(self) -> None:
        exc = TemplateCompatibilityError("incompatible", required=">=2.0.0", actual="1.0.0")
        assert exc.required == ">=2.0.0"
        assert exc.actual == "1.0.0"

    def test_is_template_error(self) -> None:
        assert issubclass(TemplateCompatibilityError, TemplateError)


class TestHierarchy:
    """Verify the full exception hierarchy."""

    def test_all_subclasses_catchable(self) -> None:
        exceptions = [
            TemplateNotFoundError(""),
            TemplateValidationError(""),
            TemplateDuplicateError(""),
            TemplateImportError(""),
            TemplateExportError(""),
            TemplateIOError(""),
            TemplateCompatibilityError(""),
        ]
        for exc in exceptions:
            with pytest.raises(TemplateError):
                raise exc

    def test_single_catch_covers_all(self) -> None:
        all_errors = [
            TemplateNotFoundError(""),
            TemplateValidationError(""),
            TemplateDuplicateError(""),
            TemplateImportError(""),
            TemplateExportError(""),
            TemplateIOError(""),
            TemplateCompatibilityError(""),
        ]
        for error in all_errors:
            try:
                raise error
            except TemplateError:
                pass  # All caught by base class
