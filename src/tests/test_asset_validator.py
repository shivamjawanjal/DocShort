"""Tests for Asset Loader validation.

This test file covers validate_asset(), is_supported_extension(),
and SUPPORTED_EXTENSIONS.

Sections:
    1.  SUPPORTED_EXTENSIONS mapping
    2.  is_supported_extension()
    3.  File existence checks
    4.  Extension checks
    5.  Non-empty file checks
    6.  Full validate_asset() integration
    7.  Edge cases
    8.  Architecture boundaries
"""

from __future__ import annotations

import ast
import os
import pathlib
import tempfile
from typing import ClassVar

import pytest

from docshort.renderer.asset_validator import (
    SUPPORTED_EXTENSIONS,
    is_supported_extension,
    validate_asset,
)

# ===========================================================================
# 1. SUPPORTED_EXTENSIONS Mapping
# ===========================================================================


class TestSupportedExtensions:
    """Tests for the SUPPORTED_EXTENSIONS mapping."""

    def test_contains_image_extensions(self) -> None:
        """Image extensions are present."""
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            assert ext in SUPPORTED_EXTENSIONS

    def test_contains_video_extensions(self) -> None:
        """Video extensions are present."""
        for ext in (".mp4", ".mov", ".avi"):
            assert ext in SUPPORTED_EXTENSIONS

    def test_contains_audio_extensions(self) -> None:
        """Audio extensions are present."""
        for ext in (".wav", ".mp3", ".ogg"):
            assert ext in SUPPORTED_EXTENSIONS

    def test_contains_font_extensions(self) -> None:
        """Font extensions are present."""
        for ext in (".ttf", ".otf"):
            assert ext in SUPPORTED_EXTENSIONS

    def test_total_count(self) -> None:
        """Total supported extensions count."""
        assert len(SUPPORTED_EXTENSIONS) == 12

    def test_does_not_contain_unsupported(self) -> None:
        """Unsupported extensions are not present."""
        for ext in (".bmp", ".gif", ".mkv", ".flac", ".pdf"):
            assert ext not in SUPPORTED_EXTENSIONS

    def test_all_values_are_asset_kinds(self) -> None:
        """All values are AssetKind members."""
        from docshort.renderer.asset_models import AssetKind

        for v in SUPPORTED_EXTENSIONS.values():
            assert isinstance(v, AssetKind)


# ===========================================================================
# 2. is_supported_extension()
# ===========================================================================


class TestIsSupportedExtension:
    """Tests for is_supported_extension()."""

    def test_png_is_supported(self) -> None:
        """PNG is a supported extension."""
        assert is_supported_extension("image.png") is True

    def test_jpg_is_supported(self) -> None:
        """JPG is a supported extension."""
        assert is_supported_extension("image.jpg") is True

    def test_jpeg_is_supported(self) -> None:
        """JPEG is a supported extension."""
        assert is_supported_extension("image.jpeg") is True

    def test_webp_is_supported(self) -> None:
        """WEBP is a supported extension."""
        assert is_supported_extension("image.webp") is True

    def test_mp4_is_supported(self) -> None:
        """MP4 is a supported extension."""
        assert is_supported_extension("video.mp4") is True

    def test_mov_is_supported(self) -> None:
        """MOV is a supported extension."""
        assert is_supported_extension("video.mov") is True

    def test_avi_is_supported(self) -> None:
        """AVI is a supported extension."""
        assert is_supported_extension("video.avi") is True

    def test_wav_is_supported(self) -> None:
        """WAV is a supported extension."""
        assert is_supported_extension("audio.wav") is True

    def test_mp3_is_supported(self) -> None:
        """MP3 is a supported extension."""
        assert is_supported_extension("audio.mp3") is True

    def test_ogg_is_supported(self) -> None:
        """OGG is a supported extension."""
        assert is_supported_extension("audio.ogg") is True

    def test_ttf_is_supported(self) -> None:
        """TTF is a supported extension."""
        assert is_supported_extension("font.ttf") is True

    def test_otf_is_supported(self) -> None:
        """OTF is a supported extension."""
        assert is_supported_extension("font.otf") is True

    def test_bmp_is_not_supported(self) -> None:
        """BMP is not supported."""
        assert is_supported_extension("image.bmp") is False

    def test_no_extension_is_not_supported(self) -> None:
        """No extension is not supported."""
        assert is_supported_extension("file") is False

    def test_case_insensitive(self) -> None:
        """Extension check is case-insensitive."""
        assert is_supported_extension("image.PNG") is True
        assert is_supported_extension("image.JPG") is True
        assert is_supported_extension("image.MP4") is True


# ===========================================================================
# 3. File Existence Checks
# ===========================================================================


class TestFileExistence:
    """Tests for file existence validation."""

    def test_nonexistent_file_raises(self) -> None:
        """Nonexistent file raises AssetValidationError."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        with pytest.raises(AssetValidationError, match="not found"):
            validate_asset("/tmp/nonexistent_file_12345.png")

    def test_nonexistent_file_has_stage(self) -> None:
        """Error stage is validation."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        with pytest.raises(AssetValidationError) as excinfo:
            validate_asset("/tmp/definitely_missing.png")
        assert excinfo.value.stage == "validation"

    def test_nonexistent_file_has_path(self) -> None:
        """Error path is the original path."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        with pytest.raises(AssetValidationError) as excinfo:
            validate_asset("/tmp/missing_file.png")
        assert (
            "/tmp/missing_file.png" in str(excinfo.value.path)
            or excinfo.value.path == "/tmp/missing_file.png"
        )


# ===========================================================================
# 4. Extension Checks
# ===========================================================================


class TestExtensionValidation:
    """Tests for extension validation."""

    def test_unsupported_extension_raises(self) -> None:
        """Unsupported extension raises UnsupportedAssetError."""
        from docshort.renderer.asset_exceptions import UnsupportedAssetError

        with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
            f.write(b"test data")
            tmp_path = f.name

        try:
            with pytest.raises(UnsupportedAssetError, match="extension"):
                validate_asset(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_unsupported_extension_has_stage(self) -> None:
        """Error stage is validation."""
        from docshort.renderer.asset_exceptions import UnsupportedAssetError

        with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
            f.write(b"test data")
            tmp_path = f.name

        try:
            with pytest.raises(UnsupportedAssetError) as excinfo:
                validate_asset(tmp_path)
            assert excinfo.value.stage == "validation"
        finally:
            os.unlink(tmp_path)

    def test_valid_extension_passes(self) -> None:
        """Valid extension passes extension check."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"test data")
            tmp_path = f.name

        try:
            # Should pass extension check but fail on non-empty (it has data)
            # Actually it will pass all checks since it exists, has valid ext, and is non-empty
            validate_asset(tmp_path)
        finally:
            os.unlink(tmp_path)


# ===========================================================================
# 5. Non-empty File Checks
# ===========================================================================


class TestNonEmptyFile:
    """Tests for non-empty file validation."""

    def test_empty_file_raises(self) -> None:
        """Empty file raises AssetValidationError."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp_path = f.name

        try:
            with pytest.raises(AssetValidationError, match="empty"):
                validate_asset(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_empty_file_has_stage(self) -> None:
        """Error stage is validation."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp_path = f.name

        try:
            with pytest.raises(AssetValidationError) as excinfo:
                validate_asset(tmp_path)
            assert excinfo.value.stage == "validation"
        finally:
            os.unlink(tmp_path)


# ===========================================================================
# 6. Full validate_asset() Integration
# ===========================================================================


class TestFullValidation:
    """Tests for full validation pipeline."""

    def test_valid_file_passes(self) -> None:
        """Valid file passes all checks."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"not a real PNG but passes validation")
            tmp_path = f.name

        try:
            # Should pass existence, extension, and non-empty checks
            validate_asset(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_first_failure_stops(self) -> None:
        """First failure stops — nonexistent file doesn't check extension."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        # A nonexistent file with an unsupported extension should report
        # "not found" not "unsupported extension" due to first-failure
        with pytest.raises(AssetValidationError, match="not found"):
            validate_asset("/tmp/nonexistent_12345.xyz")


# ===========================================================================
# 7. Edge Cases
# ===========================================================================


class TestEdgeCases:
    """Tests for edge cases."""

    def test_empty_string_path_raises(self) -> None:
        """Empty string path raises AssetValidationError."""
        from docshort.renderer.asset_exceptions import AssetValidationError

        with pytest.raises(AssetValidationError, match="not found"):
            validate_asset("")

    def test_dot_is_not_supported(self) -> None:
        """A dot is not a supported extension."""
        assert is_supported_extension(".") is False

    def test_double_extension(self) -> None:
        """Double extension is checked by the final component."""
        assert is_supported_extension("file.tar.gz") is False

    def test_path_with_dots(self) -> None:
        """Path with dots is handled correctly."""
        assert is_supported_extension("/path/to/some.file.png") is True
        assert is_supported_extension("/path/to/some.file.txt") is False


# ===========================================================================
# 8. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the asset_validator module."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent
        / "docshort"
        / "renderer"
        / "asset_validator.py"
    ).as_posix()

    def test_no_external_imports(self) -> None:
        """Validator module should only import from renderer and stdlib."""
        with open(self.MODULE_PATH) as f:
            tree = ast.parse(f.read())

        allowed_modules = {
            "__future__",
            "os",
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
        import docshort.renderer.asset_validator as mod

        assert mod.__doc__ is not None
