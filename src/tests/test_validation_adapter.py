"""Comprehensive tests for the ValidationAdapter (Milestone 8).

Tests cover:

    - Delegation to Timeline Engine validate_timeline()
    - Structural mode is always used
    - Valid timeline returns valid report
    - Invalid timeline returns invalid report with issues
    - TimelineValidationError translation
    - TimelineEngineError translation
    - Exception chaining (__cause__)
    - No validation logic duplication
    - Public API contract
    - Static method verification
    - No constructor state
    - Empty timeline handling
    - Multiple issues handling
    - Issue severity preservation
    - Issue rule ID preservation
    - Issue path preservation
"""

from __future__ import annotations

import inspect
from unittest.mock import MagicMock, patch

import pytest

from docshort.timeline import (
    ValidationMode,
    ValidationReport,
)
from docshort.timeline.exceptions import (
    TimelineError,
    TimelineValidationError,
)
from docshort.timeline.validator import TimelineIssue
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorError,
    TimelineGeneratorValidationError,
)
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)

# ======================================================================
# Helpers
# ======================================================================


def _make_valid_timeline() -> MagicMock:
    """Create a mock valid Timeline object."""
    timeline = MagicMock()
    timeline.scenes = []
    return timeline


def _make_valid_report() -> ValidationReport:
    """Create a valid ValidationReport."""
    return ValidationReport(
        valid=True,
        errors=[],
        warnings=[],
    )


def _make_invalid_report() -> ValidationReport:
    """Create an invalid ValidationReport with issues."""
    return ValidationReport(
        valid=False,
        errors=[
            TimelineIssue(
                severity="fatal",
                path="scenes[0].tracks[0].segments[0]",
                message="Segments overlap on track",
                rule="TV-009",
            ),
        ],
        warnings=[],
    )


# ======================================================================
# Basic Functionality Tests
# ======================================================================


class TestValidationAdapterBasic:
    """Basic ValidationAdapter functionality tests."""

    def test_validate_returns_validation_report(self) -> None:
        """validate() must return a ValidationReport."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ) as mock_validate:
            result = adapter.validate(timeline)

        assert isinstance(result, ValidationReport)
        mock_validate.assert_called_once()

    def test_validate_calls_validate_timeline(self) -> None:
        """validate() must call validate_timeline() from Timeline Engine."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ) as mock_validate:
            adapter.validate(timeline)

        mock_validate.assert_called_once_with(
            timeline,
            mode=ValidationMode.STRUCTURAL,
        )

    def test_validate_always_uses_structural_mode(self) -> None:
        """validate() must always use mode='structural'."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ) as mock_validate:
            adapter.validate(timeline)

        call_kwargs = mock_validate.call_args
        assert call_kwargs[1]["mode"] == ValidationMode.STRUCTURAL


# ======================================================================
# Valid Timeline Tests
# ======================================================================


class TestValidationAdapterValid:
    """Tests for valid timeline validation."""

    def test_valid_timeline_returns_valid_report(self) -> None:
        """Valid timeline must return a valid report."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ):
            result = adapter.validate(timeline)

        assert result.valid is True
        assert len(result.errors) == 0
        assert len(result.warnings) == 0

    def test_valid_timeline_no_exception(self) -> None:
        """Valid timeline must not raise any exception."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ):
            adapter.validate(timeline)


# ======================================================================
# Invalid Timeline Tests
# ======================================================================


class TestValidationAdapterInvalid:
    """Tests for invalid timeline validation."""

    def test_invalid_timeline_returns_invalid_report(self) -> None:
        """Invalid timeline must return an invalid report."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_invalid_report(),
        ):
            result = adapter.validate(timeline)

        assert result.valid is False
        assert len(result.errors) == 1

    def test_invalid_timeline_preserves_issues(self) -> None:
        """Invalid timeline must preserve all issues from TE."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_invalid_report(),
        ):
            result = adapter.validate(timeline)

        issue = result.errors[0]
        assert issue.rule == "TV-009"
        assert issue.severity == "fatal"
        assert issue.message == "Segments overlap on track"
        assert issue.path == "scenes[0].tracks[0].segments[0]"


# ======================================================================
# Exception Translation Tests
# ======================================================================


class TestValidationAdapterExceptions:
    """Tests for exception translation."""

    def test_timeline_validation_error_translation(self) -> None:
        """TimelineValidationError must be translated to TGV error."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with (
            patch(
                "docshort.timeline_generator.validation_adapter.validate_timeline",
                side_effect=TimelineValidationError(
                    message="Invalid timeline",
                    path="scenes[0]",
                    rule_id="TV-001",
                ),
            ),
            pytest.raises(TimelineGeneratorValidationError) as exc_info,
        ):
            adapter.validate(timeline)

        assert "Invalid timeline" in str(exc_info.value)
        assert exc_info.value.stage == "timeline_validation"

    def test_timeline_engine_error_translation(self) -> None:
        """TimelineError must be translated to TGV error."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with (
            patch(
                "docshort.timeline_generator.validation_adapter.validate_timeline",
                side_effect=TimelineError(
                    message="Engine failure",
                    path="timeline",
                ),
            ),
            pytest.raises(TimelineGeneratorValidationError) as exc_info,
        ):
            adapter.validate(timeline)

        assert "Engine failure" in str(exc_info.value)
        assert exc_info.value.stage == "timeline_validation"

    def test_exception_chaining_cause(self) -> None:
        """Translated exceptions must preserve __cause__."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()
        original = TimelineValidationError(
            message="Original error",
            path="test",
            rule_id="TV-001",
        )

        with (
            patch(
                "docshort.timeline_generator.validation_adapter.validate_timeline",
                side_effect=original,
            ),
            pytest.raises(TimelineGeneratorValidationError) as exc_info,
        ):
            adapter.validate(timeline)

        assert exc_info.value.__cause__ is original

    def test_exception_chaining_engine_error(self) -> None:
        """Engine error exceptions must preserve __cause__."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()
        original = TimelineError(
            message="Engine error",
            path="test",
        )

        with (
            patch(
                "docshort.timeline_generator.validation_adapter.validate_timeline",
                side_effect=original,
            ),
            pytest.raises(TimelineGeneratorValidationError) as exc_info,
        ):
            adapter.validate(timeline)

        assert exc_info.value.__cause__ is original

    def test_tgv_error_is_timeline_generator_error(self) -> None:
        """TimelineGeneratorValidationError must be a TGE subtype."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with (
            patch(
                "docshort.timeline_generator.validation_adapter.validate_timeline",
                side_effect=TimelineValidationError(
                    message="Error",
                    path="test",
                ),
            ),
            pytest.raises(TimelineGeneratorError),
        ):
            adapter.validate(timeline)


# ======================================================================
# Public API Contract Tests
# ======================================================================


class TestValidationAdapterPublicAPI:
    """Tests for public API contract."""

    def test_validate_method_exists(self) -> None:
        """ValidationAdapter must have a validate method."""
        adapter = ValidationAdapter()
        assert hasattr(adapter, "validate")
        assert callable(adapter.validate)

    def test_validate_method_signature(self) -> None:
        """validate() must accept timeline parameter."""
        adapter = ValidationAdapter()
        sig = inspect.signature(adapter.validate)
        params = list(sig.parameters.keys())
        assert params == ["timeline"]

    def test_validate_method_return_annotation(self) -> None:
        """validate() must return ValidationReport."""
        adapter = ValidationAdapter()
        sig = inspect.signature(adapter.validate)
        assert sig.return_annotation == "ValidationReport"

    def test_validate_method_docstring(self) -> None:
        """validate() must have a docstring."""
        adapter = ValidationAdapter()
        assert adapter.validate.__doc__ is not None

    def test_class_docstring(self) -> None:
        """ValidationAdapter must have a class docstring."""
        assert ValidationAdapter.__doc__ is not None


# ======================================================================
# No Constructor State Tests
# ======================================================================


class TestValidationAdapterState:
    """Tests for no constructor state."""

    def test_no_constructor_params(self) -> None:
        """ValidationAdapter must have no user-defined constructor parameters."""
        sig = inspect.signature(ValidationAdapter.__init__)
        # Only 'self' should be user-defined; *args/**kwargs are from object.__init__
        user_params = [
            p for p in sig.parameters
            if p not in ("self", "args", "kwargs")
        ]
        assert user_params == []

    def test_no_instance_attributes(self) -> None:
        """ValidationAdapter must have no instance attributes."""
        adapter = ValidationAdapter()
        assert not hasattr(adapter, "_config")
        assert not hasattr(adapter, "_cache")
        assert not hasattr(adapter, "_mode")


# ======================================================================
# Edge Case Tests
# ======================================================================


class TestValidationAdapterEdgeCases:
    """Tests for edge cases."""

    def test_multiple_issues_preserved(self) -> None:
        """Multiple issues must all be preserved."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        multi_issue_report = ValidationReport(
            valid=False,
            errors=[
                TimelineIssue(
                    severity="fatal",
                    path="path1",
                    message="Issue 1",
                    rule="TV-001",
                ),
                TimelineIssue(
                    severity="fatal",
                    path="path2",
                    message="Issue 2",
                    rule="TV-002",
                ),
            ],
            warnings=[
                TimelineIssue(
                    severity="warning",
                    path="path3",
                    message="Issue 3",
                    rule="TV-003",
                ),
            ],
        )

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=multi_issue_report,
        ):
            result = adapter.validate(timeline)

        assert len(result.errors) == 2
        assert len(result.warnings) == 1
        assert result.errors[0].rule == "TV-001"
        assert result.errors[1].rule == "TV-002"
        assert result.warnings[0].rule == "TV-003"

    def test_report_summary_preserved(self) -> None:
        """Report summary must be preserved."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ):
            result = adapter.validate(timeline)

        assert result.execution_summary == ""

    def test_validate_called_with_exact_args(self) -> None:
        """validate_timeline must be called with exact arguments."""
        adapter = ValidationAdapter()
        timeline = _make_valid_timeline()

        with patch(
            "docshort.timeline_generator.validation_adapter.validate_timeline",
            return_value=_make_valid_report(),
        ) as mock_validate:
            adapter.validate(timeline)

        mock_validate.assert_called_once_with(
            timeline,
            mode=ValidationMode.STRUCTURAL,
        )


# ======================================================================
# Architecture Compliance Tests
# ======================================================================


class TestValidationAdapterArchitecture:
    """Tests for architecture compliance."""

    def test_no_private_te_imports(self) -> None:
        """ValidationAdapter must not import private TE modules."""
        import docshort.timeline_generator.validation_adapter as mod

        source = inspect.getsource(mod)
        # Check for actual import lines, not docstrings
        import_lines = [
            line.strip()
            for line in source.split("\n")
            if line.strip().startswith("from docshort.timeline")
            or line.strip().startswith("import docshort.timeline")
        ]
        for line in import_lines:
            assert "docshort.timeline.engine" not in line
            assert "docshort.timeline.validator._" not in line
            assert "docshort.timeline.models._" not in line

    def test_only_public_te_imports(self) -> None:
        """ValidationAdapter must only import from public TE API."""
        import docshort.timeline_generator.validation_adapter as mod

        source = inspect.getsource(mod)
        # Should import from docshort.timeline (public API)
        assert "from docshort.timeline import" in source

    def test_no_validation_logic(self) -> None:
        """ValidationAdapter must not implement validation logic."""
        adapter = ValidationAdapter()
        source = inspect.getsource(adapter.validate)

        # Should not contain validation logic keywords
        assert "if" not in source or "validate_timeline" in source
        assert "assert" not in source
        assert "raise TimelineValidationError" not in source

    def test_delegates_to_te(self) -> None:
        """ValidationAdapter must delegate to TE validate_timeline."""
        adapter = ValidationAdapter()
        source = inspect.getsource(adapter.validate)
        assert "validate_timeline" in source

    def test_module_docstring(self) -> None:
        """Module must have a docstring."""
        import docshort.timeline_generator.validation_adapter as mod

        assert mod.__doc__ is not None

    def test_module_all_defined(self) -> None:
        """Module must define __all__."""
        import docshort.timeline_generator.validation_adapter as mod

        assert hasattr(mod, "__all__")
        assert "ValidationAdapter" in mod.__all__
