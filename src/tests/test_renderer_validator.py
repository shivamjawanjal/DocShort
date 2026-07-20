"""Tests for Renderer module validator.

This test file covers validate_renderer_request() and all
individual validation rules.

Sections:
    1.  Valid request passes
    2.  Input path validation
    3.  Output path validation
    4.  Options validation
    5.  First-failure semantics
    6.  Exception attributes
    7.  Architecture boundaries
"""

from __future__ import annotations

import ast
import pathlib
from typing import Any, ClassVar

import pytest

from docshort.renderer.exceptions import (
    RendererError,
    RendererValidationError,
)
from docshort.renderer.models import (
    RendererRequest,
)
from docshort.renderer.validator import (
    validate_renderer_request,
)

# ===========================================================================
# Helpers
# ===========================================================================


def _make_request(**kwargs: Any) -> RendererRequest:
    """Create a minimal valid RendererRequest."""
    defaults: dict[str, Any] = {
        "input_path": "/path/to/input.aitl",
        "output_path": "/path/to/output.mp4",
    }
    defaults.update(kwargs)
    return RendererRequest(**defaults)


def _make_invalid_request(**kwargs: Any) -> RendererRequest:
    """Create a RendererRequest bypassing __post_init__ validation.

    This uses object.__setattr__ to set fields to invalid values
    that the validator should catch but __post_init__ would reject.
    """
    req = _make_request()
    for key, value in kwargs.items():
        object.__setattr__(req, key, value)
    return req


# ===========================================================================
# 1. Valid Request Passes
# ===========================================================================


class TestValidRequest:
    """Tests that valid requests pass validation."""

    def test_valid_minimal_request(self) -> None:
        """Minimal valid request passes."""
        req = _make_request()
        validate_renderer_request(req)  # Should not raise

    def test_valid_request_with_options(self) -> None:
        """Valid request with options passes."""
        req = _make_request(options={"fps": 30})
        validate_renderer_request(req)  # Should not raise

    def test_valid_request_empty_options(self) -> None:
        """Valid request with empty options passes."""
        req = _make_request(options={})
        validate_renderer_request(req)  # Should not raise


# ===========================================================================
# 2. Input Path Validation
# ===========================================================================


class TestInputPathValidation:
    """Tests for input_path validation."""

    def test_empty_input_path_raises(self) -> None:
        """Empty input_path raises RendererValidationError."""
        req = _make_invalid_request(input_path="")
        with pytest.raises(RendererValidationError, match="input_path"):
            validate_renderer_request(req)

    def test_whitespace_input_path_raises(self) -> None:
        """Whitespace-only input_path raises RendererValidationError."""
        req = _make_invalid_request(input_path="   ")
        with pytest.raises(RendererValidationError, match="input_path"):
            validate_renderer_request(req)

    def test_input_path_error_has_correct_path(self) -> None:
        """Error path should be 'input_path'."""
        req = _make_invalid_request(input_path="")
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.path == "input_path"

    def test_input_path_error_has_correct_stage(self) -> None:
        """Error stage should be 'validation'."""
        req = _make_invalid_request(input_path="")
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.stage == "validation"


# ===========================================================================
# 3. Output Path Validation
# ===========================================================================


class TestOutputPathValidation:
    """Tests for output_path validation."""

    def test_empty_output_path_raises(self) -> None:
        """Empty output_path raises RendererValidationError."""
        req = _make_invalid_request(output_path="")
        with pytest.raises(RendererValidationError, match="output_path"):
            validate_renderer_request(req)

    def test_whitespace_output_path_raises(self) -> None:
        """Whitespace-only output_path raises RendererValidationError."""
        req = _make_invalid_request(output_path="   ")
        with pytest.raises(RendererValidationError, match="output_path"):
            validate_renderer_request(req)

    def test_output_path_error_has_correct_path(self) -> None:
        """Error path should be 'output_path'."""
        req = _make_invalid_request(output_path="")
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.path == "output_path"

    def test_output_path_error_has_correct_stage(self) -> None:
        """Error stage should be 'validation'."""
        req = _make_invalid_request(output_path="")
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.stage == "validation"


# ===========================================================================
# 4. Options Validation
# ===========================================================================


class TestOptionsValidation:
    """Tests for options validation."""

    def test_none_options_passes(self) -> None:
        """None options passes validation."""
        req = _make_request(options=None)
        # Replace options with None via __setattr__
        object.__setattr__(req, "options", None)
        validate_renderer_request(req)  # Should not raise

    def test_dict_options_passes(self) -> None:
        """Dict options passes validation."""
        req = _make_request(options={"key": "value"})
        validate_renderer_request(req)  # Should not raise

    def test_string_options_raises(self) -> None:
        """String options raises RendererValidationError."""
        req = _make_request(options="not-a-dict")  # type: ignore[arg-type]
        with pytest.raises(RendererValidationError, match="options"):
            validate_renderer_request(req)

    def test_int_options_raises(self) -> None:
        """Int options raises RendererValidationError."""
        req = _make_request(options=42)  # type: ignore[arg-type]
        with pytest.raises(RendererValidationError, match="options"):
            validate_renderer_request(req)

    def test_list_options_raises(self) -> None:
        """List options raises RendererValidationError."""
        req = _make_request(options=[1, 2, 3])  # type: ignore[arg-type]
        with pytest.raises(RendererValidationError, match="options"):
            validate_renderer_request(req)

    def test_options_error_has_correct_path(self) -> None:
        """Error path should be 'options'."""
        req = _make_request(options="bad")  # type: ignore[arg-type]
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.path == "options"

    def test_options_error_has_correct_stage(self) -> None:
        """Error stage should be 'validation'."""
        req = _make_request(options="bad")  # type: ignore[arg-type]
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.stage == "validation"


# ===========================================================================
# 5. First-Failure Semantics
# ===========================================================================


class TestFirstFailureSemantics:
    """Tests for first-failure semantics."""

    def test_stops_at_first_error(self) -> None:
        """Validator stops at the first error (input_path before output_path)."""
        req = _make_invalid_request(input_path="", output_path="")
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert exc_info.value.path == "input_path"


# ===========================================================================
# 6. Exception Attributes
# ===========================================================================


class TestExceptionAttributes:
    """Tests for exception attributes on validation errors."""

    def test_is_catchable_as_renderer_error(self) -> None:
        """RendererValidationError is catchable as RendererError."""
        req = _make_invalid_request(input_path="")
        with pytest.raises(RendererError):
            validate_renderer_request(req)

    def test_all_errors_have_stage_validation(self) -> None:
        """All validation errors have stage='validation'."""
        for field in ["input_path", "output_path"]:
            req = _make_invalid_request(**{field: ""})
            with pytest.raises(RendererValidationError) as exc_info:
                validate_renderer_request(req)
            assert exc_info.value.stage == "validation"

    def test_message_contains_field_name(self) -> None:
        """Error message contains the field name."""
        req = _make_invalid_request(input_path="")
        with pytest.raises(RendererValidationError) as exc_info:
            validate_renderer_request(req)
        assert "input_path" in str(exc_info.value)


# ===========================================================================
# 7. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the validator module."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent / "docshort" / "renderer" / "validator.py"
    ).as_posix()

    def test_no_renderer_implementation_imports(self) -> None:
        """Validator should not import renderer or provider."""
        with open(self.MODULE_PATH) as f:
            tree = ast.parse(f.read())

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "renderer" in alias.name.lower() and not any(
                        alias.name.startswith(pfx)
                        for pfx in [
                            "docshort.renderer.exceptions",
                            "docshort.renderer.models",
                        ]
                    ):
                        pytest.fail(
                            f"Unexpected import: {alias.name}",
                        )
            if (
                isinstance(node, ast.ImportFrom)
                and node.module is not None
                and "renderer" in node.module.lower()
                and not any(
                    node.module.startswith(pfx)
                    for pfx in [
                        "docshort.renderer.exceptions",
                        "docshort.renderer.models",
                    ]
                )
            ):
                pytest.fail(
                    f"Unexpected import from: {node.module}",
                )

    def test_docstring_exists(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.validator as mod

        assert mod.__doc__ is not None
