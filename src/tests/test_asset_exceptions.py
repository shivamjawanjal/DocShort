"""Tests for Asset Loader exception hierarchy.

This test file covers AssetLoadError, AssetNotFoundError,
AssetValidationError, UnsupportedAssetError, and CorruptAssetError.

Sections:
    1. Exception hierarchy (inheritance)
    2. AssetLoadError base
    3. AssetNotFoundError
    4. AssetValidationError
    5. UnsupportedAssetError
    6. CorruptAssetError
    7. Catchability (catch as RendererError)
    8. Stage and path attributes
    9. Architecture boundaries
"""

from __future__ import annotations

import ast
import pathlib
from typing import ClassVar

import pytest

from docshort.renderer.asset_exceptions import (
    AssetLoadError,
    AssetNotFoundError,
    AssetValidationError,
    CorruptAssetError,
    UnsupportedAssetError,
)
from docshort.renderer.exceptions import (
    RendererError,
)

# ===========================================================================
# 1. Exception Hierarchy
# ===========================================================================


class TestExceptionHierarchy:
    """Verify the exception inheritance hierarchy."""

    def test_renderer_error_is_base(self) -> None:
        """RendererError is the ultimate base."""
        assert issubclass(AssetLoadError, RendererError)

    def test_asset_load_error_subclass(self) -> None:
        """AssetLoadError inherits from RendererError."""
        assert issubclass(AssetLoadError, RendererError)

    def test_asset_not_found_subclass(self) -> None:
        """AssetNotFoundError inherits from AssetLoadError."""
        assert issubclass(AssetNotFoundError, AssetLoadError)

    def test_asset_validation_subclass(self) -> None:
        """AssetValidationError inherits from AssetLoadError."""
        assert issubclass(AssetValidationError, AssetLoadError)

    def test_unsupported_asset_subclass(self) -> None:
        """UnsupportedAssetError inherits from AssetLoadError."""
        assert issubclass(UnsupportedAssetError, AssetLoadError)

    def test_corrupt_asset_subclass(self) -> None:
        """CorruptAssetError inherits from AssetLoadError."""
        assert issubclass(CorruptAssetError, AssetLoadError)


# ===========================================================================
# 2. AssetLoadError Base
# ===========================================================================


class TestAssetLoadError:
    """Tests for the base AssetLoadError."""

    def test_can_raise_without_args(self) -> None:
        """Can raise AssetLoadError with no arguments."""
        with pytest.raises(AssetLoadError):
            raise AssetLoadError()

    def test_can_raise_with_message(self) -> None:
        """Can raise AssetLoadError with a message."""
        with pytest.raises(AssetLoadError, match="test error"):
            raise AssetLoadError("test error")

    def test_default_stage_is_none(self) -> None:
        """Default stage is None."""
        err = AssetLoadError("msg")
        assert err.stage is None

    def test_default_path_is_none(self) -> None:
        """Default path is None."""
        err = AssetLoadError("msg")
        assert err.path is None

    def test_stage_attribute(self) -> None:
        """Stage attribute is set correctly."""
        err = AssetLoadError("msg", stage="load")
        assert err.stage == "load"

    def test_path_attribute(self) -> None:
        """Path attribute is set correctly."""
        err = AssetLoadError("msg", path="/path/to/file.png")
        assert err.path == "/path/to/file.png"


# ===========================================================================
# 3. AssetNotFoundError
# ===========================================================================


class TestAssetNotFoundError:
    """Tests for AssetNotFoundError."""

    def test_is_catchable_as_asset_load_error(self) -> None:
        """AssetNotFoundError is catchable as AssetLoadError."""
        with pytest.raises(AssetLoadError):
            raise AssetNotFoundError("not found")

    def test_is_catchable_as_renderer_error(self) -> None:
        """AssetNotFoundError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise AssetNotFoundError("not found")

    def test_default_stage(self) -> None:
        """Default stage is None."""
        err = AssetNotFoundError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = AssetNotFoundError("msg", stage="load")
        assert err.stage == "load"

    def test_custom_path(self) -> None:
        """Custom path is preserved."""
        err = AssetNotFoundError("msg", path="missing.png")
        assert err.path == "missing.png"


# ===========================================================================
# 4. AssetValidationError
# ===========================================================================


class TestAssetValidationError:
    """Tests for AssetValidationError."""

    def test_is_catchable_as_asset_load_error(self) -> None:
        """AssetValidationError is catchable as AssetLoadError."""
        with pytest.raises(AssetLoadError):
            raise AssetValidationError("validation failed")

    def test_is_catchable_as_renderer_error(self) -> None:
        """AssetValidationError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise AssetValidationError("validation failed")

    def test_default_stage(self) -> None:
        """Default stage is None."""
        err = AssetValidationError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = AssetValidationError("msg", stage="validation")
        assert err.stage == "validation"

    def test_custom_path(self) -> None:
        """Custom path is preserved."""
        err = AssetValidationError("msg", path="file.png")
        assert err.path == "file.png"


# ===========================================================================
# 5. UnsupportedAssetError
# ===========================================================================


class TestUnsupportedAssetError:
    """Tests for UnsupportedAssetError."""

    def test_is_catchable_as_asset_load_error(self) -> None:
        """UnsupportedAssetError is catchable as AssetLoadError."""
        with pytest.raises(AssetLoadError):
            raise UnsupportedAssetError("unsupported format")

    def test_is_catchable_as_renderer_error(self) -> None:
        """UnsupportedAssetError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise UnsupportedAssetError("unsupported format")

    def test_default_stage(self) -> None:
        """Default stage is None."""
        err = UnsupportedAssetError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = UnsupportedAssetError("msg", stage="load")
        assert err.stage == "load"

    def test_custom_path(self) -> None:
        """Custom path is preserved."""
        err = UnsupportedAssetError("msg", path="test.xyz")
        assert err.path == "test.xyz"


# ===========================================================================
# 6. CorruptAssetError
# ===========================================================================


class TestCorruptAssetError:
    """Tests for CorruptAssetError."""

    def test_is_catchable_as_asset_load_error(self) -> None:
        """CorruptAssetError is catchable as AssetLoadError."""
        with pytest.raises(AssetLoadError):
            raise CorruptAssetError("corrupt file")

    def test_is_catchable_as_renderer_error(self) -> None:
        """CorruptAssetError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise CorruptAssetError("corrupt file")

    def test_default_stage(self) -> None:
        """Default stage is None."""
        err = CorruptAssetError("msg")
        assert err.stage is None

    def test_custom_stage(self) -> None:
        """Custom stage is preserved."""
        err = CorruptAssetError("msg", stage="load")
        assert err.stage == "load"

    def test_custom_path(self) -> None:
        """Custom path is preserved."""
        err = CorruptAssetError("msg", path="corrupt.mp4")
        assert err.path == "corrupt.mp4"


# ===========================================================================
# 7. Stage and Path Attributes
# ===========================================================================


class TestStagePathAttributes:
    """Tests for stage and path attributes across all exception types."""

    @pytest.mark.parametrize(
        "exception_class",
        [
            AssetLoadError,
            AssetNotFoundError,
            AssetValidationError,
            UnsupportedAssetError,
            CorruptAssetError,
        ],
    )
    def test_all_exceptions_have_stage_attribute(
        self,
        exception_class: type[AssetLoadError],
    ) -> None:
        """All exceptions have a stage attribute."""
        err = exception_class("msg")
        assert hasattr(err, "stage")

    @pytest.mark.parametrize(
        "exception_class",
        [
            AssetLoadError,
            AssetNotFoundError,
            AssetValidationError,
            UnsupportedAssetError,
            CorruptAssetError,
        ],
    )
    def test_all_exceptions_have_path_attribute(
        self,
        exception_class: type[AssetLoadError],
    ) -> None:
        """All exceptions have a path attribute."""
        err = exception_class("msg")
        assert hasattr(err, "path")


# ===========================================================================
# 8. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the asset_exceptions module."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent
        / "docshort"
        / "renderer"
        / "asset_exceptions.py"
    ).as_posix()

    def test_no_external_imports(self) -> None:
        """Exceptions module should only import from renderer and stdlib."""
        with open(self.MODULE_PATH) as f:
            tree = ast.parse(f.read())

        allowed_modules = {
            "__future__",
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
        import docshort.renderer.asset_exceptions as mod

        assert mod.__doc__ is not None
