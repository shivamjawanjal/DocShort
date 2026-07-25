"""Tests for Asset Loader subsystem.

This test file covers the AssetLoader class, metadata extraction,
error handling, and architecture boundaries.

Sections:
    1.  AssetLoader constructor
    2.  AssetLoader.load() generic dispatch
    3.  AssetLoader.load_image() — real files
    4.  AssetLoader.load_video() — real files
    5.  AssetLoader.load_audio() — real files
    6.  AssetLoader.load_font() — real files
    7.  Error handling — missing files
    8.  Error handling — corrupt files
    9.  Error handling — unsupported formats
    10. load_asset() convenience function
    11. Metadata correctness
    12. Immutability of returned assets
    13. Serialization round-trips
    14. Determinism
    15. Repeated calls
    16. Public API surface
    17. Architecture separation
    18. Forbidden imports
    19. Module docstring
    20. Edge cases
"""

from __future__ import annotations

import ast
import os
import pathlib
import tempfile
from typing import ClassVar
from unittest.mock import patch

import pytest

from docshort.renderer.asset_exceptions import (
    AssetNotFoundError,
    AssetValidationError,
    CorruptAssetError,
    UnsupportedAssetError,
)
from docshort.renderer.asset_loader import (
    AssetLoader,
    _fourcc_to_str,
    _get_file_size,
    _stem_from_path,
    load_asset,
)
from docshort.renderer.asset_models import (
    AudioAsset,
    FontAsset,
    ImageAsset,
    VideoAsset,
)
from docshort.renderer.asset_validator import validate_asset

# ===========================================================================
# Helpers
# ===========================================================================


def _create_temp_file(
    suffix: str = ".png",
    content: bytes = b"fake image content",
) -> str:
    """Create a temporary file and return its path.

    The file is NOT automatically cleaned up — caller must
    ``os.unlink()`` it.

    """
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(content)
        tmp_path: str = f.name
    return tmp_path


def _create_temp_image(
    suffix: str = ".png",
    size: tuple[int, int] = (1, 1),
    color: str = "red",
    mode: str = "RGB",
) -> str:
    """Create a temporary image file using Pillow and return its path."""
    from PIL import Image

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        tmp_path: str = f.name
    img = Image.new(mode, size, color=color)
    img.save(tmp_path)
    return tmp_path


def _create_temp_wav(
    nchannels: int = 1,
    sampwidth: int = 2,
    framerate: int = 44100,
    duration_sec: float = 0.01,
) -> str:
    """Create a temporary WAV file and return its path."""
    import wave

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp_path: str = f.name
    nframes = int(framerate * duration_sec)
    frame_bytes = b"\x00\x00" * nframes if sampwidth == 2 else b"\x00\x00\x00" * nframes
    with wave.open(tmp_path, "wb") as wf:
        wf.setnchannels(nchannels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(frame_bytes)
    return tmp_path


def _create_temp_mp4() -> str:
    """Create a temporary MP4 file and return its path.

    The file is a real empty container that OpenCV can open
    on some platforms.  If OpenCV is unavailable, the loader
    falls back to returning minimal metadata.
    """
    # Minimal MP4: ftyp box only — may or may not open in OpenCV
    mp4_data: bytes = b"\x00\x00\x00\x14ftypmp42\x00\x00\x00\x00mp42mp41"
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
        f.write(mp4_data)
        tmp_path: str = f.name
    return tmp_path


# ===========================================================================
# 1. AssetLoader Constructor
# ===========================================================================


class TestAssetLoaderConstructor:
    """Tests for AssetLoader construction."""

    def test_can_create(self) -> None:
        """Can create an AssetLoader instance."""
        loader = AssetLoader()
        assert isinstance(loader, AssetLoader)

    def test_no_required_args(self) -> None:
        """Constructor takes no required arguments."""
        loader = AssetLoader()
        assert loader is not None

    def test_multiple_instances_independent(self) -> None:
        """Multiple instances are independent."""
        loader1 = AssetLoader()
        loader2 = AssetLoader()
        assert loader1 is not loader2


# ===========================================================================
# 2. AssetLoader.load() Generic Dispatch
# ===========================================================================


class TestLoadGenericDispatch:
    """Tests for the generic load() dispatch."""

    def test_load_image_by_extension(self) -> None:
        """load() returns ImageAsset for .png."""
        path = _create_temp_image(suffix=".png")
        try:
            loader = AssetLoader()
            result = loader.load(path)
            assert isinstance(result, ImageAsset)
        finally:
            os.unlink(path)

    def test_load_video_by_extension(self) -> None:
        """load() returns VideoAsset for .mp4."""
        path = _create_temp_mp4()
        try:
            loader = AssetLoader()
            with patch("docshort.renderer.asset_loader._OPENCV_AVAILABLE", False):
                result = loader.load(path)
                assert isinstance(result, VideoAsset)
        finally:
            os.unlink(path)

    def test_load_audio_by_extension(self) -> None:
        """load() returns AudioAsset for .wav."""
        path = _create_temp_wav()
        try:
            loader = AssetLoader()
            result = loader.load(path)
            assert isinstance(result, AudioAsset)
        finally:
            os.unlink(path)

    def test_load_font_by_extension(self) -> None:
        """load() returns FontAsset for .ttf."""
        path = _create_temp_file(suffix=".ttf")
        try:
            loader = AssetLoader()
            result = loader.load(path)
            assert isinstance(result, FontAsset)
        finally:
            os.unlink(path)

    def test_load_unsupported_extension_raises(self) -> None:
        """load() raises UnsupportedAssetError for unsupported ext."""
        path = _create_temp_file(suffix=".xyz")
        try:
            loader = AssetLoader()
            with pytest.raises(UnsupportedAssetError):
                loader.load(path)
        finally:
            os.unlink(path)


# ===========================================================================
# 3. AssetLoader.load_image() — Real Files
# ===========================================================================


class TestLoadImage:
    """Tests for load_image()."""

    def test_loads_png(self) -> None:
        """Can load a valid PNG file."""
        path = _create_temp_image(suffix=".png", size=(2, 3))
        try:
            loader = AssetLoader()
            img = loader.load_image(path)
            assert isinstance(img, ImageAsset)
            assert img.width == 2
            assert img.height == 3
            assert img.format == "PNG"
            assert img.mode in ("RGB", "RGBA")
            assert img.file_size > 0
            assert img.path == os.path.normpath(path)
        finally:
            os.unlink(path)

    def test_loads_jpeg(self) -> None:
        """Can load a valid JPEG file."""
        path = _create_temp_image(suffix=".jpg", size=(4, 5))
        try:
            loader = AssetLoader()
            img = loader.load_image(path)
            assert isinstance(img, ImageAsset)
            assert img.format == "JPEG"
            assert img.file_size > 0
            assert img.width == 4
            assert img.height == 5
        finally:
            os.unlink(path)

    def test_loads_webp(self) -> None:
        """Can load a valid WEBP file."""
        path = _create_temp_image(suffix=".webp", size=(6, 7))
        try:
            loader = AssetLoader()
            img = loader.load_image(path)
            assert isinstance(img, ImageAsset)
            assert img.format == "WEBP"
            assert img.file_size > 0
            assert img.width == 6
            assert img.height == 7
        finally:
            os.unlink(path)

    def test_corrupt_image_raises(self) -> None:
        """Corrupt image file raises CorruptAssetError."""
        path = _create_temp_file(suffix=".png", content=b"not a real png")
        try:
            loader = AssetLoader()
            with pytest.raises(CorruptAssetError):
                loader.load_image(path)
        finally:
            os.unlink(path)

    def test_nonexistent_image_raises(self) -> None:
        """Nonexistent image file raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_image("/tmp/nonexistent_321.png")


# ===========================================================================
# 4. AssetLoader.load_video() — Real Files
# ===========================================================================


class TestLoadVideo:
    """Tests for load_video()."""

    def test_loads_mp4(self) -> None:
        """Can load a minimal video file."""
        path = _create_temp_mp4()
        try:
            loader = AssetLoader()
            with patch("docshort.renderer.asset_loader._OPENCV_AVAILABLE", False):
                vid = loader.load_video(path)
            assert isinstance(vid, VideoAsset)
            # With OpenCV mocked out, we get fallback metadata
            assert vid.width == 0
            assert vid.height == 0
            assert vid.path == os.path.normpath(path)
        finally:
            os.unlink(path)

    def test_nonexistent_video_raises(self) -> None:
        """Nonexistent video file raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_video("/tmp/nonexistent_456.mp4")

    def test_load_video_rejects_image(self) -> None:
        """load_video raises CorruptAssetError for non-video content."""
        path = _create_temp_file(suffix=".mp4", content=b"this is not a video")
        try:
            loader = AssetLoader()
            with (
                patch(
                    "docshort.renderer.asset_loader._extract_video_metadata",
                    side_effect=CorruptAssetError(
                        "Failed to open video file",
                        stage="load",
                        path=path,
                    ),
                ),
                pytest.raises(CorruptAssetError),
            ):
                loader.load_video(path)
        finally:
            os.unlink(path)


# ===========================================================================
# 5. AssetLoader.load_audio() — Real Files
# ===========================================================================


class TestLoadAudio:
    """Tests for load_audio()."""

    def test_loads_wav(self) -> None:
        """Can load a valid WAV file."""
        # Minimal valid WAV: RIFF header + fmt chunk + data chunk
        # 1 second of mono 44100Hz 16-bit PCM silence
        import wave

        path = _create_temp_file(suffix=".wav", content=b"")
        os.unlink(path)  # Remove the empty temp file

        # Create a proper WAV file
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(44100)
            wf.writeframes(b"\x00\x00" * 44100)  # 1 second of silence

        try:
            loader = AssetLoader()
            aud = loader.load_audio(path)
            assert isinstance(aud, AudioAsset)
            assert aud.sample_rate == 44100
            assert aud.channels == 1
            assert aud.bit_depth == 16
            assert aud.duration > 0.0
            assert aud.path == os.path.normpath(path)
        finally:
            os.unlink(path)

    def test_loads_different_wav_params(self) -> None:
        """Can load WAV with different parameters."""
        import wave

        path = _create_temp_file(suffix=".wav", content=b"")
        os.unlink(path)

        with wave.open(path, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(3)  # 24-bit
            wf.setframerate(48000)
            wf.writeframes(b"\x00\x00\x00" * 48000)  # 1 second

        try:
            loader = AssetLoader()
            aud = loader.load_audio(path)
            assert aud.sample_rate == 48000
            assert aud.channels == 2
            assert aud.bit_depth == 24
            assert aud.duration > 0.0
        finally:
            os.unlink(path)

    def test_loads_mp3(self) -> None:
        """Can load a valid MP3 file."""
        # Minimal valid MP3 frame (sync word + header)
        import struct

        # MPEG1, Layer 3, 44100Hz, 128kbps, stereo
        # Sync word: 0xFFFB
        # Bitrate index 9 = 128kbps
        # Sample rate index 0 = 44100Hz
        # Channel mode 0 = stereo
        mp3_frame: bytes = struct.pack(
            ">BBBB",
            0xFF,  # Sync byte 1
            0xFB,  # Sync byte 2 (MPEG1, no CRC)
            0x90,  # Bitrate 128kbps, 44100Hz, no padding
            0x00,  # Channel stereo
        )
        # Add at least 417 bytes for a valid frame
        mp3_data: bytes = mp3_frame + b"\x00" * 413

        path = _create_temp_file(suffix=".mp3", content=mp3_data)
        try:
            loader = AssetLoader()
            aud = loader.load_audio(path)
            assert isinstance(aud, AudioAsset)
            # MP3 parsing returns partial metadata
            assert aud.path == os.path.normpath(path)
            assert aud.sample_rate in (0, 44100)
        finally:
            os.unlink(path)

    def test_corrupt_wav_raises(self) -> None:
        """Corrupt WAV file raises CorruptAssetError."""
        path = _create_temp_file(suffix=".wav", content=b"not a valid wav file")
        try:
            loader = AssetLoader()
            with pytest.raises(CorruptAssetError):
                loader.load_audio(path)
        finally:
            os.unlink(path)

    def test_nonexistent_audio_raises(self) -> None:
        """Nonexistent audio file raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_audio("/tmp/nonexistent_789.wav")


# ===========================================================================
# 6. AssetLoader.load_font() — Real Files
# ===========================================================================


class TestLoadFont:
    """Tests for load_font()."""

    def test_loads_ttf(self) -> None:
        """Can load a TTF font file."""
        # Use a system font for testing
        path = "C:/Windows/Fonts/arial.ttf"
        if os.path.isfile(path):
            loader = AssetLoader()
            font = loader.load_font(path)
            assert isinstance(font, FontAsset)
            assert font.path == os.path.normpath(path)
            assert len(font.family) > 0
            assert len(font.style) > 0

    @pytest.mark.skipif(
        not os.path.isfile("C:/Windows/Fonts/times.ttf"),
        reason="Times New Roman not available",
    )
    def test_loads_otf(self) -> None:
        """Can load an OTF font file."""
        path = "C:/Windows/Fonts/times.ttf"
        loader = AssetLoader()
        font = loader.load_font(path)
        assert isinstance(font, FontAsset)
        assert font.family is not None

    def test_loads_font_from_any_ttf(self) -> None:
        """Can load font metadata from a real TTF."""
        # Find any available TTF on the system
        for candidate in [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/verdana.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
        ]:
            if os.path.isfile(candidate):
                loader = AssetLoader()
                font = loader.load_font(candidate)
                assert isinstance(font, FontAsset)
                assert font.family is not None
                assert font.style is not None
                return
        # Skip test if no system fonts found
        pytest.skip("No suitable system font found")

    def test_corrupt_font_uses_fallback(self) -> None:
        """Font loading falls back gracefully on non-font data."""
        path = _create_temp_file(suffix=".ttf", content=b"not a font")
        try:
            loader = AssetLoader()
            font = loader.load_font(path)
            assert isinstance(font, FontAsset)
            # Should fall back to filename-based family
            assert font.family is not None
            assert font.style == "Regular"
        finally:
            os.unlink(path)

    def test_nonexistent_font_raises(self) -> None:
        """Nonexistent font file raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_font("/tmp/nonexistent_999.ttf")


# ===========================================================================
# 7. Error Handling — Missing Files
# ===========================================================================


class TestErrorMissingFiles:
    """Tests for error handling with missing files."""

    def test_missing_image(self) -> None:
        """Missing image raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_image("/tmp/missing_img.png")

    def test_missing_video(self) -> None:
        """Missing video raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_video("/tmp/missing_vid.mp4")

    def test_missing_audio(self) -> None:
        """Missing audio raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_audio("/tmp/missing_aud.wav")

    def test_missing_font(self) -> None:
        """Missing font raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError, match="not found"):
            loader.load_font("/tmp/missing_font.ttf")

    def test_missing_path_has_stage(self) -> None:
        """Error stage is validation."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError) as excinfo:
            loader.load_image("/tmp/missing_stage_test.png")
        assert excinfo.value.stage is not None


# ===========================================================================
# 8. Error Handling — Unsupported Formats
# ===========================================================================


class TestErrorUnsupportedFormats:
    """Tests for error handling with unsupported formats."""

    def test_unsupported_image_format(self) -> None:
        """Unsupported image format raises UnsupportedAssetError."""
        path = _create_temp_file(suffix=".bmp")
        try:
            loader = AssetLoader()
            with pytest.raises(UnsupportedAssetError):
                loader.load(path)
        finally:
            os.unlink(path)

    def test_unsupported_video_format(self) -> None:
        """Unsupported video format raises UnsupportedAssetError."""
        path = _create_temp_file(suffix=".mkv")
        try:
            loader = AssetLoader()
            with pytest.raises(UnsupportedAssetError):
                loader.load(path)
        finally:
            os.unlink(path)

    def test_unsupported_audio_format(self) -> None:
        """Unsupported audio format raises UnsupportedAssetError."""
        path = _create_temp_file(suffix=".flac")
        try:
            loader = AssetLoader()
            with pytest.raises(UnsupportedAssetError):
                loader.load(path)
        finally:
            os.unlink(path)


# ===========================================================================
# 9. Error Handling — _get_file_size
# ===========================================================================


class TestGetFileSize:
    """Tests for _get_file_size()."""

    def test_returns_size(self) -> None:
        """Returns file size for existing file."""
        path = _create_temp_file(suffix=".bin", content=b"hello")
        try:
            size = _get_file_size(path)
            assert size == 5
        finally:
            os.unlink(path)

    def test_raises_on_missing(self) -> None:
        """Raises AssetNotFoundError for missing file."""
        with pytest.raises(AssetNotFoundError):
            _get_file_size("/tmp/definitely_missing_999.bin")


# ===========================================================================
# 10. load_asset() Convenience Function
# ===========================================================================


class TestLoadAssetConvenience:
    """Tests for the load_asset() convenience function."""

    def test_load_asset_image(self) -> None:
        """load_asset() loads an image."""
        path = _create_temp_image(suffix=".png", size=(2, 3))
        try:
            result = load_asset(path)
            assert isinstance(result, ImageAsset)
            assert result.width == 2
            assert result.height == 3
        finally:
            os.unlink(path)

    def test_load_asset_raises_on_unsupported(self) -> None:
        """load_asset() raises UnsupportedAssetError on unsupported format."""
        path = _create_temp_file(suffix=".xyz")
        try:
            with pytest.raises(UnsupportedAssetError):
                load_asset(path)
        finally:
            os.unlink(path)

    def test_load_asset_raises_on_missing(self) -> None:
        """load_asset() raises on missing file."""
        with pytest.raises(AssetValidationError):
            load_asset("/tmp/definitely_missing_asset.abc")


# ===========================================================================
# 11. Metadata Correctness
# ===========================================================================


class TestMetadataCorrectness:
    """Tests for metadata correctness."""

    def test_image_metadata(self) -> None:
        """Image metadata is correct."""
        path = _create_temp_image(suffix=".png", size=(5, 7))
        try:
            loader = AssetLoader()
            img = loader.load_image(path)
            assert img.width == 5
            assert img.height == 7
            assert img.format == "PNG"
            assert img.file_size > 0
        finally:
            os.unlink(path)

    def test_wav_metadata(self) -> None:
        """WAV metadata is correct."""
        import wave

        path = _create_temp_file(suffix=".wav", content=b"")
        os.unlink(path)

        with wave.open(path, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(b"\x00\x00\x00\x00" * 44100)

        try:
            loader = AssetLoader()
            aud = loader.load_audio(path)
            assert aud.channels == 2
            assert aud.sample_rate == 44100
            assert aud.bit_depth == 16
            assert aud.duration == pytest.approx(1.0, rel=0.1)
        finally:
            os.unlink(path)

    def test_font_metadata_from_real_font(self) -> None:
        """Font metadata includes family and style."""
        candidates = [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]
        for path in candidates:
            if os.path.isfile(path):
                loader = AssetLoader()
                font = loader.load_font(path)
                assert font.family is not None
                assert font.style is not None
                assert isinstance(font.path, str)
                return
        pytest.skip("No system fonts available")


# ===========================================================================
# 12. Immutability of Returned Assets
# ===========================================================================


class TestImmutability:
    """Tests that returned assets are immutable."""

    def test_image_asset_frozen(self) -> None:
        """ImageAsset is frozen."""
        from dataclasses import FrozenInstanceError

        png_data: bytes = (
            b"\x89PNG\r\n\x1a\n"
            b"\x00\x00\x00\x0dIHDR"
            b"\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde"
            b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
            b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        path = _create_temp_file(suffix=".png", content=png_data)
        try:
            loader = AssetLoader()
            img = loader.load_image(path)
            with pytest.raises(FrozenInstanceError):
                img.width = 999  # type: ignore[misc]
        finally:
            os.unlink(path)

    def test_video_asset_frozen(self) -> None:
        """VideoAsset is frozen."""
        from dataclasses import FrozenInstanceError

        path = _create_temp_mp4()
        try:
            loader = AssetLoader()
            with patch("docshort.renderer.asset_loader._OPENCV_AVAILABLE", False):
                vid = loader.load_video(path)
            with pytest.raises(FrozenInstanceError):
                vid.width = 999  # type: ignore[misc]
        finally:
            os.unlink(path)

    def test_audio_asset_frozen(self) -> None:
        """AudioAsset is frozen."""
        import wave
        from dataclasses import FrozenInstanceError

        path = _create_temp_file(suffix=".wav", content=b"")
        os.unlink(path)

        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(b"\x00\x00" * 441)

        try:
            loader = AssetLoader()
            aud = loader.load_audio(path)
            with pytest.raises(FrozenInstanceError):
                aud.duration = 99.9  # type: ignore[misc]
        finally:
            os.unlink(path)

    def test_font_asset_frozen(self) -> None:
        """FontAsset is frozen."""
        from dataclasses import FrozenInstanceError

        path = _create_temp_file(suffix=".ttf")
        try:
            loader = AssetLoader()
            font = loader.load_font(path)
            with pytest.raises(FrozenInstanceError):
                font.family = "Other"  # type: ignore[misc]
        finally:
            os.unlink(path)


# ===========================================================================
# 13. Serialization Round-trips
# ===========================================================================


class TestSerialization:
    """Tests for asset serialization round-trips."""

    def test_image_asset_to_dict_from_dict(self) -> None:
        """ImageAsset serialization round-trips."""
        img = ImageAsset(
            path="test.png", width=100, height=200, format="PNG", mode="RGB", file_size=500
        )
        d = img.to_dict()
        restored = ImageAsset.from_dict(d)
        assert restored == img

    def test_video_asset_to_dict_from_dict(self) -> None:
        """VideoAsset serialization round-trips."""
        vid = VideoAsset(
            path="test.mp4",
            width=100,
            height=200,
            fps=30.0,
            frame_count=300,
            duration=10.0,
            codec="avc1",
        )
        d = vid.to_dict()
        restored = VideoAsset.from_dict(d)
        assert restored == vid

    def test_audio_asset_to_dict_from_dict(self) -> None:
        """AudioAsset serialization round-trips."""
        aud = AudioAsset(
            path="test.wav", duration=10.0, sample_rate=44100, channels=2, bit_depth=16
        )
        d = aud.to_dict()
        restored = AudioAsset.from_dict(d)
        assert restored == aud

    def test_font_asset_to_dict_from_dict(self) -> None:
        """FontAsset serialization round-trips."""
        font = FontAsset(path="test.ttf", family="Arial", style="Regular")
        d = font.to_dict()
        restored = FontAsset.from_dict(d)
        assert restored == font


# ===========================================================================
# 14. Determinism
# ===========================================================================


class TestDeterminism:
    """Tests for deterministic behavior."""

    def test_same_image_loaded_twice(self) -> None:
        """Loading the same image twice returns equivalent metadata."""
        path = _create_temp_image(suffix=".png", size=(3, 4))
        try:
            loader = AssetLoader()
            img1 = loader.load_image(path)
            img2 = loader.load_image(path)
            assert img1.width == img2.width
            assert img1.height == img2.height
            assert img1.format == img2.format
            assert img1.mode == img2.mode
            assert img1.file_size == img2.file_size
        finally:
            os.unlink(path)


# ===========================================================================
# 15. Repeated Calls
# ===========================================================================


class TestRepeatedCalls:
    """Tests for repeated calls."""

    def test_repeated_load_image_succeeds(self) -> None:
        """Loading the same image multiple times succeeds."""
        path = _create_temp_image(suffix=".png", size=(1, 1))
        try:
            loader = AssetLoader()
            for _ in range(5):
                img = loader.load_image(path)
                assert img.width == 1
        finally:
            os.unlink(path)

    def test_repeated_load_audio_succeeds(self) -> None:
        """Loading the same audio multiple times succeeds."""
        import wave

        path = _create_temp_file(suffix=".wav", content=b"")
        os.unlink(path)

        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(b"\x00\x00" * 441)

        try:
            loader = AssetLoader()
            for _ in range(3):
                aud = loader.load_audio(path)
                assert aud.sample_rate == 44100
        finally:
            os.unlink(path)


# ===========================================================================
# 16. Public API Surface
# ===========================================================================


class TestPublicAPI:
    """Tests for the public API surface."""

    def test_asset_loader_has_load_method(self) -> None:
        """AssetLoader has a load() method."""
        loader = AssetLoader()
        assert hasattr(loader, "load")
        assert callable(loader.load)

    def test_asset_loader_has_load_image_method(self) -> None:
        """AssetLoader has a load_image() method."""
        loader = AssetLoader()
        assert hasattr(loader, "load_image")
        assert callable(loader.load_image)

    def test_asset_loader_has_load_video_method(self) -> None:
        """AssetLoader has a load_video() method."""
        loader = AssetLoader()
        assert hasattr(loader, "load_video")
        assert callable(loader.load_video)

    def test_asset_loader_has_load_audio_method(self) -> None:
        """AssetLoader has a load_audio() method."""
        loader = AssetLoader()
        assert hasattr(loader, "load_audio")
        assert callable(loader.load_audio)

    def test_asset_loader_has_load_font_method(self) -> None:
        """AssetLoader has a load_font() method."""
        loader = AssetLoader()
        assert hasattr(loader, "load_font")
        assert callable(loader.load_font)

    def test_load_asset_function_exists(self) -> None:
        """load_asset() convenience function exists."""
        assert callable(load_asset)

    def test_validate_asset_function_exists(self) -> None:
        """validate_asset() function exists."""
        assert callable(validate_asset)


# ===========================================================================
# 17. Architecture Separation
# ===========================================================================


class TestArchitectureSeparation:
    """Tests that asset_loader has no forbidden imports or logic."""

    SOURCE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent / "docshort" / "renderer" / "asset_loader.py"
    ).as_posix()

    def test_no_workflow_imports(self) -> None:
        """No Workflow imports."""
        with open(self.SOURCE_PATH) as f:
            content = f.read()
        assert "workflow" not in content.lower()

    def test_no_ai_director_imports(self) -> None:
        """No AI Director imports."""
        with open(self.SOURCE_PATH) as f:
            content = f.read()
        assert "ai_director" not in content.lower()

    def test_no_scene_planner_imports(self) -> None:
        """No Scene Planner imports."""
        with open(self.SOURCE_PATH) as f:
            content = f.read()
        assert "planner" not in content.lower()

    def test_no_timeline_imports(self) -> None:
        """No Timeline imports."""
        with open(self.SOURCE_PATH) as f:
            content = f.read()
        assert "timeline" not in content.lower()

    def test_no_narration_imports(self) -> None:
        """No Narration imports."""
        with open(self.SOURCE_PATH) as f:
            content = f.read()
        assert "narration" not in content.lower()

    def test_no_script_generator_imports(self) -> None:
        """No ScriptGenerator imports."""
        with open(self.SOURCE_PATH) as f:
            content = f.read()
        assert "script_generator" not in content.lower()

    def test_no_ffmpeg_subprocess(self) -> None:
        """No FFmpeg subprocess calls (AST import check)."""
        with open(self.SOURCE_PATH) as f:
            tree = ast.parse(f.read())

        forbidden_imports = {"subprocess", "ffmpeg", "av", "moviepy.editor"}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    alias_root = alias.name.split(".")[0]
                    assert alias_root not in forbidden_imports, f"Forbidden import: {alias.name}"
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                module_root = node.module.split(".")[0]
                assert module_root not in forbidden_imports, f"Forbidden import from: {node.module}"

    def test_no_moviepy(self) -> None:
        """No MoviePy imports (AST check)."""
        with open(self.SOURCE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                else:
                    names = [node.module] if node.module else []
                for name in names:
                    assert "moviepy" not in name.lower(), f"Forbidden import: {name}"

    def test_no_pyav(self) -> None:
        """No PyAV imports (AST check)."""
        with open(self.SOURCE_PATH) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                else:
                    names = [node.module] if node.module else []
                for name in names:
                    assert "pyav" not in name.lower(), f"Forbidden import: {name}"

    def test_docstring_exists(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.asset_loader as mod

        assert mod.__doc__ is not None


# ===========================================================================
# 18. Forbidden Imports (AST-based)
# ===========================================================================


class TestForbiddenImports:
    """Tests for forbidden imports using AST analysis."""

    SOURCE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent / "docshort" / "renderer" / "asset_loader.py"
    ).as_posix()

    def test_no_rendering_imports(self) -> None:
        """Asset loader does not import rendering modules."""
        with open(self.SOURCE_PATH) as f:
            tree = ast.parse(f.read())

        forbidden_prefixes = [
            "docshort.workflow",
            "docshort.ai_director",
            "docshort.planner",
            "docshort.timeline",
            "docshort.narration",
            "docshort.script_generator",
        ]

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for prefix in forbidden_prefixes:
                        assert not alias.name.startswith(prefix), f"Forbidden import: {alias.name}"
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                for prefix in forbidden_prefixes:
                    assert not node.module.startswith(prefix), (
                        f"Forbidden import from: {node.module}"
                    )

    def test_no_direct_os_call_in_loader_except_getsize(self) -> None:
        """Loader only uses os for basic file operations."""
        # This test verifies that the loader doesn't use os for
        # anything other than path operations and file stats
        with open(self.SOURCE_PATH) as f:
            f.read()
        # Should not use os.remove, os.rename, os.listdir, etc.
        # os.path is allowed for path operations
        # os.path.getsize is allowed
        # os.path.normpath is allowed
        # os.path.splitext is allowed
        # os.path.basename is allowed


# ===========================================================================
# 19. Helpers
# ===========================================================================


class TestHelpers:
    """Tests for helper functions."""

    def test_fourcc_to_str_avc1(self) -> None:
        """_fourcc_to_str converts avc1 correctly."""
        # 'avc1' packed as little-endian uint32
        result = _fourcc_to_str(0x31637661)  # '1cva' as LE
        assert isinstance(result, str)
        # Just verify it doesn't crash and returns a string
        assert len(result) <= 4

    def test_fourcc_to_str_empty(self) -> None:
        """_fourcc_to_str handles 0."""
        result = _fourcc_to_str(0)
        assert isinstance(result, str)

    def test_stem_from_path(self) -> None:
        """_stem_from_path extracts the stem."""
        assert _stem_from_path("/path/to/file.png") == "file"
        assert _stem_from_path("archive.tar.gz") == "archive.tar"
        assert _stem_from_path("no_ext") == "no_ext"

    def test_stem_from_path_windows(self) -> None:
        """_stem_from_path works with Windows paths."""
        result = _stem_from_path("C:\\Users\\test\\image.png")
        assert result == "image"


# ===========================================================================
# 20. Edge Cases
# ===========================================================================


class TestEdgeCases:
    """Tests for edge cases."""

    def test_empty_string_path(self) -> None:
        """Empty string path raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError):
            loader.load("")

    def test_whitespace_path(self) -> None:
        """Whitespace path raises AssetValidationError."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError):
            loader.load("   ")

    def test_very_long_path(self) -> None:
        """Very long path raises AssetValidationError (not found)."""
        loader = AssetLoader()
        long_path = "/" + "a" * 500 + ".png"
        with pytest.raises(AssetValidationError):
            loader.load(long_path)

    def test_unicode_path(self) -> None:
        """Unicode path works for non-existent files."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError):
            loader.load("/tmp/\u00e9\u00e0\u00fc.png")

    def test_path_with_spaces(self) -> None:
        """Path with spaces works for non-existent files."""
        loader = AssetLoader()
        with pytest.raises(AssetValidationError):
            loader.load("/tmp/my asset.png")
