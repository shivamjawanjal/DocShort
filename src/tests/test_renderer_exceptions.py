"""Tests for Renderer module exception hierarchy.

This test file covers RendererError, RendererValidationError,
RendererProviderError, and RendererInternalError.

Sections:
    1.  Exception hierarchy
    2.  RendererError base
    3.  RendererValidationError
    4.  RendererProviderError
    5.  RendererInternalError
    6.  Stage and path attributes
    7.  Architecture boundaries
"""

from __future__ import annotations

import ast
import pathlib
from typing import ClassVar

import pytest

from docshort.renderer.exceptions import (
    RendererError,
    RendererInternalError,
    RendererProviderError,
    RendererValidationError,
)

# ===========================================================================
# 1. Exception Hierarchy
# ===========================================================================


class TestExceptionHierarchy:
    """Verify the exception inheritance hierarchy."""

    def test_renderer_error_is_base(self) -> None:
        """RendererError is the base exception."""
        assert issubclass(RendererError, Exception)

    def test_renderer_validation_error_subclass(self) -> None:
        """RendererValidationError inherits from RendererError."""
        assert issubclass(RendererValidationError, RendererError)

    def test_renderer_provider_error_subclass(self) -> None:
        """RendererProviderError inherits from RendererError."""
        assert issubclass(RendererProviderError, RendererError)

    def test_renderer_internal_error_subclass(self) -> None:
        """RendererInternalError inherits from RendererError."""
        assert issubclass(RendererInternalError, RendererError)


# ===========================================================================
# 2. RendererError Base
# ===========================================================================


class TestRendererErrorBase:
    """Tests for the base RendererError."""

    def test_can_raise_without_args(self) -> None:
        """Can raise RendererError with no arguments."""
        with pytest.raises(RendererError):
            raise RendererError()

    def test_can_raise_with_message(self) -> None:
        """Can raise RendererError with a message."""
        with pytest.raises(RendererError, match="test error"):
            raise RendererError("test error")

    def test_default_stage_is_none(self) -> None:
        """Default stage is None."""
        err = RendererError("msg")
        assert err.stage is None

    def test_default_path_is_none(self) -> None:
        """Default path is None."""
        err = RendererError("msg")
        assert err.path is None

    def test_stage_attribute(self) -> None:
        """Stage attribute is set correctly."""
        err = RendererError("msg", stage="validation")
        assert err.stage == "validation"

    def test_path_attribute(self) -> None:
        """Path attribute is set correctly."""
        err = RendererError("msg", path="input_path")
        assert err.path == "input_path"

    def test_both_stage_and_path(self) -> None:
        """Both stage and path can be set."""
        err = RendererError("msg", stage="validation", path="output_path")
        assert err.stage == "validation"
        assert err.path == "output_path"


# ===========================================================================
# 3. RendererValidationError
# ===========================================================================


class TestRendererValidationError:
    """Tests for RendererValidationError."""

    def test_is_catchable_as_renderer_error(self) -> None:
        """RendererValidationError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise RendererValidationError("validation failed")

    def test_default_stage_is_none(self) -> None:
        """Default stage is None."""
        err = RendererValidationError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = RendererValidationError("msg", stage="validation")
        assert err.stage == "validation"

    def test_custom_path(self) -> None:
        """Custom path is preserved."""
        err = RendererValidationError("msg", path="input_path")
        assert err.path == "input_path"


# ===========================================================================
# 4. RendererProviderError
# ===========================================================================


class TestRendererProviderError:
    """Tests for RendererProviderError."""

    def test_is_catchable_as_renderer_error(self) -> None:
        """RendererProviderError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise RendererProviderError("provider failed")

    def test_default_stage_is_none(self) -> None:
        """Default stage is None."""
        err = RendererProviderError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = RendererProviderError("msg", stage="provider_call")
        assert err.stage == "provider_call"


# ===========================================================================
# 5. RendererInternalError
# ===========================================================================


class TestRendererInternalError:
    """Tests for RendererInternalError."""

    def test_is_catchable_as_renderer_error(self) -> None:
        """RendererInternalError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise RendererInternalError("internal error")

    def test_default_stage_is_none(self) -> None:
        """Default stage is None."""
        err = RendererInternalError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = RendererInternalError("msg", stage="rendering")
        assert err.stage == "rendering"


# ===========================================================================
# 6. Stage and Path Attributes
# ===========================================================================


class TestStagePathAttributes:
    """Tests for stage and path attributes across all exception types."""

    @pytest.mark.parametrize(
        "exception_class",
        [
            RendererError,
            RendererValidationError,
            RendererProviderError,
            RendererInternalError,
        ],
    )
    def test_all_exceptions_have_stage_attribute(
        self,
        exception_class: type[RendererError],
    ) -> None:
        """All exceptions have a stage attribute."""
        err = exception_class("msg")
        assert hasattr(err, "stage")

    @pytest.mark.parametrize(
        "exception_class",
        [
            RendererError,
            RendererValidationError,
            RendererProviderError,
            RendererInternalError,
        ],
    )
    def test_all_exceptions_have_path_attribute(
        self,
        exception_class: type[RendererError],
    ) -> None:
        """All exceptions have a path attribute."""
        err = exception_class("msg")
        assert hasattr(err, "path")


# ===========================================================================
# 7. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the exceptions module."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent / "docshort" / "renderer" / "exceptions.py"
    ).as_posix()

    def test_no_external_imports(self) -> None:
        """Exceptions module should have no external imports."""
        with open(self.MODULE_PATH) as f:
            tree = ast.parse(f.read())

        allowed_modules = {
            "__future__",
            "typing",
        }

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name not in allowed_modules:
                        assert alias.name.startswith("docshort.renderer"), (
                            f"Unexpected import: {alias.name}"
                        )
            if (
                isinstance(node, ast.ImportFrom)
                and node.module is not None
                and not node.module.startswith("docshort.renderer")
                and node.module not in allowed_modules
            ):
                pytest.fail(
                    f"Unexpected import from: {node.module}",
                )

    def test_docstring_exists(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.exceptions as mod

        assert mod.__doc__ is not None
