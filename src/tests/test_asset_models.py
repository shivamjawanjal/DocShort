"""Tests for Asset Loader data models.

This test file covers AssetKind, AssetStatus, AssetMetadata,
ImageAsset, VideoAsset, AudioAsset, FontAsset, and LoadedAsset.

Sections:
    1.  AssetKind enum
    2.  AssetStatus enum
    3.  AssetMetadata construction & validation
    4.  AssetMetadata immutability
    5.  AssetMetadata serialization
    6.  ImageAsset construction & validation
    7.  ImageAsset immutability
    8.  ImageAsset serialization
    9.  VideoAsset construction & validation
    10. VideoAsset immutability
    11. VideoAsset serialization
    12. AudioAsset construction & validation
    13. AudioAsset immutability
    14. AudioAsset serialization
    15. FontAsset construction & validation
    16. FontAsset immutability
    17. FontAsset serialization
    18. LoadedAsset construction & validation
    19. LoadedAsset immutability
    20. LoadedAsset serialization
    21. LoadedAsset.from_specific()
    22. Architecture boundaries
"""

from __future__ import annotations

import ast
import pathlib
from dataclasses import FrozenInstanceError
from typing import ClassVar

import pytest

from docshort.renderer.asset_models import (
    AssetKind,
    AssetMetadata,
    AssetStatus,
    AudioAsset,
    FontAsset,
    ImageAsset,
    LoadedAsset,
    VideoAsset,
)

# ===========================================================================
# 1. AssetKind Enum
# ===========================================================================


class TestAssetKind:
    """Tests for AssetKind enum."""

    def test_members(self) -> None:
        """AssetKind has the expected members."""
        assert AssetKind.IMAGE.value == "image"
        assert AssetKind.VIDEO.value == "video"
        assert AssetKind.AUDIO.value == "audio"
        assert AssetKind.FONT.value == "font"

    def test_is_str_enum(self) -> None:
        """AssetKind is a string enum."""
        assert issubclass(AssetKind, str)

    def test_all_members_covered(self) -> None:
        """All expected members exist."""
        expected = {"IMAGE", "VIDEO", "AUDIO", "FONT"}
        actual = set(m.name for m in AssetKind)
        assert actual == expected


# ===========================================================================
# 2. AssetStatus Enum
# ===========================================================================


class TestAssetStatus:
    """Tests for AssetStatus enum."""

    def test_members(self) -> None:
        """AssetStatus has the expected members."""
        assert AssetStatus.LOADED.value == "loaded"
        assert AssetStatus.ERROR.value == "error"

    def test_is_str_enum(self) -> None:
        """AssetStatus is a string enum."""
        assert issubclass(AssetStatus, str)

    def test_all_members_covered(self) -> None:
        """All expected members exist."""
        expected = {"LOADED", "ERROR"}
        actual = set(m.name for m in AssetStatus)
        assert actual == expected


# ===========================================================================
# 3. AssetMetadata Construction & Validation
# ===========================================================================


class TestAssetMetadataConstruction:
    """Tests for AssetMetadata construction."""

    def test_minimal_construction(self) -> None:
        """Can create with file_size."""
        meta = AssetMetadata(file_size=1024)
        assert meta.file_size == 1024

    def test_zero_file_size(self) -> None:
        """Zero file size is valid."""
        meta = AssetMetadata(file_size=0)
        assert meta.file_size == 0

    def test_is_dataclass(self) -> None:
        """AssetMetadata is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(AssetMetadata)

    def test_negative_file_size_raises(self) -> None:
        """Negative file_size should raise ValueError."""
        with pytest.raises(ValueError, match="file_size"):
            AssetMetadata(file_size=-1)


# ===========================================================================
# 4. AssetMetadata Immutability
# ===========================================================================


class TestAssetMetadataImmutability:
    """Tests for AssetMetadata immutability."""

    def test_cannot_modify_file_size(self) -> None:
        """Cannot modify file_size after creation."""
        meta = AssetMetadata(file_size=1024)
        with pytest.raises(FrozenInstanceError):
            meta.file_size = 2048  # type: ignore[misc]


# ===========================================================================
# 5. AssetMetadata Serialization
# ===========================================================================


class TestAssetMetadataSerialization:
    """Tests for AssetMetadata serialization."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        meta = AssetMetadata(file_size=2048)
        d = meta.to_dict()
        assert d == {"file_size": 2048}

    def test_from_dict_round_trip(self) -> None:
        """from_dict(to_dict()) returns an equal instance."""
        meta = AssetMetadata(file_size=4096)
        d = meta.to_dict()
        restored = AssetMetadata.from_dict(d)
        assert restored == meta
        assert restored.file_size == 4096

    def test_from_dict(self) -> None:
        """from_dict constructs correctly."""
        meta = AssetMetadata.from_dict({"file_size": 8192})
        assert meta.file_size == 8192


# ===========================================================================
# 6. ImageAsset Construction & Validation
# ===========================================================================


class TestImageAssetConstruction:
    """Tests for ImageAsset construction."""

    def test_minimal_construction(self) -> None:
        """Can create with all required fields."""
        img = ImageAsset(
            path="/path/to/img.png",
            width=1920,
            height=1080,
            format="PNG",
            mode="RGB",
            file_size=65536,
        )
        assert img.path == "/path/to/img.png"
        assert img.width == 1920
        assert img.height == 1080
        assert img.format == "PNG"
        assert img.mode == "RGB"
        assert img.file_size == 65536

    def test_is_dataclass(self) -> None:
        """ImageAsset is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(ImageAsset)

    def test_empty_path_raises(self) -> None:
        """Empty path should raise ValueError."""
        with pytest.raises(ValueError, match="path"):
            ImageAsset(path="", width=100, height=100, format="PNG", mode="RGB", file_size=100)

    def test_whitespace_path_raises(self) -> None:
        """Whitespace path should raise ValueError."""
        with pytest.raises(ValueError, match="path"):
            ImageAsset(path="   ", width=100, height=100, format="PNG", mode="RGB", file_size=100)

    def test_negative_width_raises(self) -> None:
        """Negative width should raise ValueError."""
        with pytest.raises(ValueError, match="width"):
            ImageAsset(
                path="img.png", width=-1, height=100, format="PNG", mode="RGB", file_size=100
            )

    def test_negative_height_raises(self) -> None:
        """Negative height should raise ValueError."""
        with pytest.raises(ValueError, match="height"):
            ImageAsset(
                path="img.png", width=100, height=-1, format="PNG", mode="RGB", file_size=100
            )

    def test_empty_format_raises(self) -> None:
        """Empty format should raise ValueError."""
        with pytest.raises(ValueError, match="format"):
            ImageAsset(path="img.png", width=100, height=100, format="", mode="RGB", file_size=100)

    def test_empty_mode_raises(self) -> None:
        """Empty mode should raise ValueError."""
        with pytest.raises(ValueError, match="mode"):
            ImageAsset(path="img.png", width=100, height=100, format="PNG", mode="", file_size=100)

    def test_negative_file_size_raises(self) -> None:
        """Negative file_size should raise ValueError."""
        with pytest.raises(ValueError, match="file_size"):
            ImageAsset(
                path="img.png", width=100, height=100, format="PNG", mode="RGB", file_size=-1
            )

    def test_zero_dimensions_valid(self) -> None:
        """Zero width/height are valid (unknown)."""
        img = ImageAsset(path="img.png", width=0, height=0, format="PNG", mode="RGB", file_size=100)
        assert img.width == 0
        assert img.height == 0


# ===========================================================================
# 7. ImageAsset Immutability
# ===========================================================================


class TestImageAssetImmutability:
    """Tests for ImageAsset immutability."""

    def make_image(self) -> ImageAsset:
        return ImageAsset(
            path="img.png",
            width=100,
            height=200,
            format="PNG",
            mode="RGB",
            file_size=500,
        )

    def test_cannot_modify_path(self) -> None:
        """Cannot modify path."""
        img = self.make_image()
        with pytest.raises(FrozenInstanceError):
            img.path = "/new/path"  # type: ignore[misc]

    def test_cannot_modify_width(self) -> None:
        """Cannot modify width."""
        img = self.make_image()
        with pytest.raises(FrozenInstanceError):
            img.width = 999  # type: ignore[misc]


# ===========================================================================
# 8. ImageAsset Serialization
# ===========================================================================


class TestImageAssetSerialization:
    """Tests for ImageAsset serialization."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        img = ImageAsset(
            path="img.png", width=100, height=200, format="PNG", mode="RGB", file_size=500
        )
        d = img.to_dict()
        assert d["path"] == "img.png"
        assert d["width"] == 100
        assert d["height"] == 200
        assert d["format"] == "PNG"
        assert d["mode"] == "RGB"
        assert d["file_size"] == 500

    def test_from_dict_round_trip(self) -> None:
        """from_dict(to_dict()) returns an equal instance."""
        img = ImageAsset(
            path="img.png", width=100, height=200, format="PNG", mode="RGB", file_size=500
        )
        d = img.to_dict()
        restored = ImageAsset.from_dict(d)
        assert restored == img

    def test_from_dict(self) -> None:
        """from_dict constructs correctly."""
        img = ImageAsset.from_dict(
            {
                "path": "test.png",
                "width": 640,
                "height": 480,
                "format": "JPEG",
                "mode": "RGB",
                "file_size": 12345,
            }
        )
        assert img.path == "test.png"
        assert img.width == 640


# ===========================================================================
# 9. VideoAsset Construction & Validation
# ===========================================================================


class TestVideoAssetConstruction:
    """Tests for VideoAsset construction."""

    def test_minimal_construction(self) -> None:
        """Can create with all required fields."""
        vid = VideoAsset(
            path="/path/to/video.mp4",
            width=1920,
            height=1080,
            fps=30.0,
            frame_count=1500,
            duration=50.0,
        )
        assert vid.path == "/path/to/video.mp4"
        assert vid.width == 1920
        assert vid.height == 1080
        assert vid.fps == 30.0
        assert vid.frame_count == 1500
        assert vid.duration == 50.0
        assert vid.codec is None

    def test_with_codec(self) -> None:
        """Can create with codec."""
        vid = VideoAsset(
            path="v.mp4",
            width=1920,
            height=1080,
            fps=30.0,
            frame_count=1500,
            duration=50.0,
            codec="avc1",
        )
        assert vid.codec == "avc1"

    def test_is_dataclass(self) -> None:
        """VideoAsset is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(VideoAsset)

    def test_negative_width_raises(self) -> None:
        """Negative width should raise ValueError."""
        with pytest.raises(ValueError, match="width"):
            VideoAsset(path="v.mp4", width=-1, height=100, fps=30.0, frame_count=100, duration=3.0)

    def test_negative_height_raises(self) -> None:
        """Negative height should raise ValueError."""
        with pytest.raises(ValueError, match="height"):
            VideoAsset(path="v.mp4", width=100, height=-1, fps=30.0, frame_count=100, duration=3.0)

    def test_negative_fps_raises(self) -> None:
        """Negative fps should raise ValueError."""
        with pytest.raises(ValueError, match="fps"):
            VideoAsset(path="v.mp4", width=100, height=100, fps=-1.0, frame_count=100, duration=3.0)

    def test_negative_frame_count_raises(self) -> None:
        """Negative frame_count should raise ValueError."""
        with pytest.raises(ValueError, match="frame_count"):
            VideoAsset(path="v.mp4", width=100, height=100, fps=30.0, frame_count=-1, duration=3.0)

    def test_negative_duration_raises(self) -> None:
        """Negative duration should raise ValueError."""
        with pytest.raises(ValueError, match="duration"):
            VideoAsset(
                path="v.mp4", width=100, height=100, fps=30.0, frame_count=100, duration=-1.0
            )

    def test_zero_fps_valid(self) -> None:
        """Zero fps is valid (unknown)."""
        vid = VideoAsset(path="v.mp4", width=100, height=100, fps=0.0, frame_count=0, duration=0.0)
        assert vid.fps == 0.0


# ===========================================================================
# 10. VideoAsset Immutability
# ===========================================================================


class TestVideoAssetImmutability:
    """Tests for VideoAsset immutability."""

    def make_video(self) -> VideoAsset:
        return VideoAsset(
            path="v.mp4",
            width=100,
            height=200,
            fps=30.0,
            frame_count=300,
            duration=10.0,
            codec="avc1",
        )

    def test_cannot_modify_path(self) -> None:
        """Cannot modify path."""
        vid = self.make_video()
        with pytest.raises(FrozenInstanceError):
            vid.path = "/new/path"  # type: ignore[misc]

    def test_cannot_modify_width(self) -> None:
        """Cannot modify width."""
        vid = self.make_video()
        with pytest.raises(FrozenInstanceError):
            vid.width = 999  # type: ignore[misc]


# ===========================================================================
# 11. VideoAsset Serialization
# ===========================================================================


class TestVideoAssetSerialization:
    """Tests for VideoAsset serialization."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        vid = VideoAsset(
            path="v.mp4",
            width=100,
            height=200,
            fps=30.0,
            frame_count=300,
            duration=10.0,
        )
        d = vid.to_dict()
        assert d["path"] == "v.mp4"
        assert d["width"] == 100
        assert d["height"] == 200
        assert d["fps"] == 30.0
        assert d["frame_count"] == 300
        assert d["duration"] == 10.0
        assert "codec" not in d

    def test_to_dict_with_codec(self) -> None:
        """to_dict includes codec when set."""
        vid = VideoAsset(
            path="v.mp4",
            width=100,
            height=200,
            fps=30.0,
            frame_count=300,
            duration=10.0,
            codec="avc1",
        )
        d = vid.to_dict()
        assert d["codec"] == "avc1"

    def test_from_dict_round_trip(self) -> None:
        """from_dict(to_dict()) returns an equal instance."""
        vid = VideoAsset(
            path="v.mp4",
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

    def test_from_dict_without_codec(self) -> None:
        """from_dict works without codec."""
        vid = VideoAsset.from_dict(
            {
                "path": "v.mp4",
                "width": 100,
                "height": 200,
                "fps": 30.0,
                "frame_count": 300,
                "duration": 10.0,
            }
        )
        assert vid.codec is None


# ===========================================================================
# 12. AudioAsset Construction & Validation
# ===========================================================================


class TestAudioAssetConstruction:
    """Tests for AudioAsset construction."""

    def test_minimal_construction(self) -> None:
        """Can create with all required fields."""
        aud = AudioAsset(
            path="/path/to/audio.wav",
            duration=30.0,
            sample_rate=44100,
            channels=2,
        )
        assert aud.path == "/path/to/audio.wav"
        assert aud.duration == 30.0
        assert aud.sample_rate == 44100
        assert aud.channels == 2
        assert aud.bit_depth is None

    def test_with_bit_depth(self) -> None:
        """Can create with bit_depth."""
        aud = AudioAsset(
            path="a.wav",
            duration=30.0,
            sample_rate=44100,
            channels=2,
            bit_depth=16,
        )
        assert aud.bit_depth == 16

    def test_is_dataclass(self) -> None:
        """AudioAsset is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(AudioAsset)

    def test_negative_duration_raises(self) -> None:
        """Negative duration should raise ValueError."""
        with pytest.raises(ValueError, match="duration"):
            AudioAsset(path="a.wav", duration=-1.0, sample_rate=44100, channels=2)

    def test_negative_sample_rate_raises(self) -> None:
        """Negative sample_rate should raise ValueError."""
        with pytest.raises(ValueError, match="sample_rate"):
            AudioAsset(path="a.wav", duration=1.0, sample_rate=-1, channels=2)

    def test_negative_channels_raises(self) -> None:
        """Negative channels should raise ValueError."""
        with pytest.raises(ValueError, match="channels"):
            AudioAsset(path="a.wav", duration=1.0, sample_rate=44100, channels=-1)

    def test_negative_bit_depth_raises(self) -> None:
        """Negative bit_depth should raise ValueError."""
        with pytest.raises(ValueError, match="bit_depth"):
            AudioAsset(path="a.wav", duration=1.0, sample_rate=44100, channels=2, bit_depth=-1)


# ===========================================================================
# 13. AudioAsset Immutability
# ===========================================================================


class TestAudioAssetImmutability:
    """Tests for AudioAsset immutability."""

    def make_audio(self) -> AudioAsset:
        return AudioAsset(path="a.wav", duration=10.0, sample_rate=44100, channels=2, bit_depth=16)

    def test_cannot_modify_duration(self) -> None:
        """Cannot modify duration."""
        aud = self.make_audio()
        with pytest.raises(FrozenInstanceError):
            aud.duration = 99.9  # type: ignore[misc]


# ===========================================================================
# 14. AudioAsset Serialization
# ===========================================================================


class TestAudioAssetSerialization:
    """Tests for AudioAsset serialization."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        aud = AudioAsset(path="a.wav", duration=10.0, sample_rate=44100, channels=2, bit_depth=16)
        d = aud.to_dict()
        assert d["path"] == "a.wav"
        assert d["duration"] == 10.0
        assert d["sample_rate"] == 44100
        assert d["channels"] == 2
        assert d["bit_depth"] == 16

    def test_to_dict_without_bit_depth(self) -> None:
        """to_dict omits bit_depth when None."""
        aud = AudioAsset(path="a.wav", duration=10.0, sample_rate=44100, channels=2)
        d = aud.to_dict()
        assert "bit_depth" not in d

    def test_from_dict_round_trip(self) -> None:
        """from_dict(to_dict()) returns an equal instance."""
        aud = AudioAsset(path="a.wav", duration=10.0, sample_rate=44100, channels=2, bit_depth=16)
        d = aud.to_dict()
        restored = AudioAsset.from_dict(d)
        assert restored == aud


# ===========================================================================
# 15. FontAsset Construction & Validation
# ===========================================================================


class TestFontAssetConstruction:
    """Tests for FontAsset construction."""

    def test_minimal_construction(self) -> None:
        """Can create with all required fields."""
        font = FontAsset(
            path="/path/to/font.ttf",
            family="Arial",
            style="Regular",
        )
        assert font.path == "/path/to/font.ttf"
        assert font.family == "Arial"
        assert font.style == "Regular"

    def test_is_dataclass(self) -> None:
        """FontAsset is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(FontAsset)

    def test_empty_path_raises(self) -> None:
        """Empty path should raise ValueError."""
        with pytest.raises(ValueError, match="path"):
            FontAsset(path="", family="Arial", style="Regular")

    def test_empty_family_raises(self) -> None:
        """Empty family should raise ValueError."""
        with pytest.raises(ValueError, match="family"):
            FontAsset(path="f.ttf", family="", style="Regular")

    def test_empty_style_raises(self) -> None:
        """Empty style should raise ValueError."""
        with pytest.raises(ValueError, match="style"):
            FontAsset(path="f.ttf", family="Arial", style="")


# ===========================================================================
# 16. FontAsset Immutability
# ===========================================================================


class TestFontAssetImmutability:
    """Tests for FontAsset immutability."""

    def make_font(self) -> FontAsset:
        return FontAsset(path="f.ttf", family="Open Sans", style="Bold")

    def test_cannot_modify_family(self) -> None:
        """Cannot modify family."""
        font = self.make_font()
        with pytest.raises(FrozenInstanceError):
            font.family = "Comic Sans"  # type: ignore[misc]


# ===========================================================================
# 17. FontAsset Serialization
# ===========================================================================


class TestFontAssetSerialization:
    """Tests for FontAsset serialization."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        font = FontAsset(path="f.ttf", family="Arial", style="Regular")
        d = font.to_dict()
        assert d["path"] == "f.ttf"
        assert d["family"] == "Arial"
        assert d["style"] == "Regular"

    def test_from_dict_round_trip(self) -> None:
        """from_dict(to_dict()) returns an equal instance."""
        font = FontAsset(path="f.ttf", family="Arial", style="Regular")
        d = font.to_dict()
        restored = FontAsset.from_dict(d)
        assert restored == font


# ===========================================================================
# 18. LoadedAsset Construction & Validation
# ===========================================================================


class TestLoadedAssetConstruction:
    """Tests for LoadedAsset construction."""

    def test_minimal_construction(self) -> None:
        """Can create with all required fields."""
        meta = AssetMetadata(file_size=1024)
        loaded = LoadedAsset(
            path="/path/to/asset.png",
            kind=AssetKind.IMAGE,
            status=AssetStatus.LOADED,
            metadata=meta,
        )
        assert loaded.path == "/path/to/asset.png"
        assert loaded.kind == AssetKind.IMAGE
        assert loaded.status == AssetStatus.LOADED
        assert loaded.metadata.file_size == 1024

    def test_is_dataclass(self) -> None:
        """LoadedAsset is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(LoadedAsset)

    def test_empty_path_raises(self) -> None:
        """Empty path should raise ValueError."""
        with pytest.raises(ValueError, match="path"):
            LoadedAsset(
                path="",
                kind=AssetKind.IMAGE,
                status=AssetStatus.LOADED,
                metadata=AssetMetadata(file_size=100),
            )


# ===========================================================================
# 19. LoadedAsset Immutability
# ===========================================================================


class TestLoadedAssetImmutability:
    """Tests for LoadedAsset immutability."""

    def make_loaded(self) -> LoadedAsset:
        return LoadedAsset(
            path="asset.png",
            kind=AssetKind.IMAGE,
            status=AssetStatus.LOADED,
            metadata=AssetMetadata(file_size=100),
        )

    def test_cannot_modify_kind(self) -> None:
        """Cannot modify kind."""
        loaded = self.make_loaded()
        with pytest.raises(FrozenInstanceError):
            loaded.kind = AssetKind.VIDEO  # type: ignore[misc]


# ===========================================================================
# 20. LoadedAsset Serialization
# ===========================================================================


class TestLoadedAssetSerialization:
    """Tests for LoadedAsset serialization."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        meta = AssetMetadata(file_size=2048)
        loaded = LoadedAsset(
            path="a.png", kind=AssetKind.IMAGE, status=AssetStatus.LOADED, metadata=meta
        )
        d = loaded.to_dict()
        assert d["path"] == "a.png"
        assert d["kind"] == "image"
        assert d["status"] == "loaded"
        assert d["metadata"] == {"file_size": 2048}

    def test_from_dict_round_trip(self) -> None:
        """from_dict(to_dict()) returns an equal instance."""
        meta = AssetMetadata(file_size=4096)
        loaded = LoadedAsset(
            path="v.mp4", kind=AssetKind.VIDEO, status=AssetStatus.LOADED, metadata=meta
        )
        d = loaded.to_dict()
        restored = LoadedAsset.from_dict(d)
        assert restored == loaded

    def test_from_dict(self) -> None:
        """from_dict constructs correctly."""
        loaded = LoadedAsset.from_dict(
            {
                "path": "f.ttf",
                "kind": "font",
                "status": "loaded",
                "metadata": {"file_size": 12345},
            }
        )
        assert loaded.path == "f.ttf"
        assert loaded.kind == AssetKind.FONT
        assert loaded.status == AssetStatus.LOADED
        assert loaded.metadata.file_size == 12345


# ===========================================================================
# 21. LoadedAsset.from_specific()
# ===========================================================================


class TestLoadedAssetFromSpecific:
    """Tests for LoadedAsset.from_specific()."""

    def test_from_image_asset(self) -> None:
        """Can create from ImageAsset."""
        img = ImageAsset(
            path="img.png", width=100, height=200, format="PNG", mode="RGB", file_size=500
        )
        meta = AssetMetadata(file_size=500)
        loaded = LoadedAsset.from_specific(img, meta)
        assert loaded.path == "img.png"
        assert loaded.kind == AssetKind.IMAGE
        assert loaded.status == AssetStatus.LOADED
        assert loaded.metadata.file_size == 500

    def test_from_video_asset(self) -> None:
        """Can create from VideoAsset."""
        vid = VideoAsset(
            path="v.mp4", width=100, height=200, fps=30.0, frame_count=300, duration=10.0
        )
        meta = AssetMetadata(file_size=100000)
        loaded = LoadedAsset.from_specific(vid, meta)
        assert loaded.path == "v.mp4"
        assert loaded.kind == AssetKind.VIDEO

    def test_from_audio_asset(self) -> None:
        """Can create from AudioAsset."""
        aud = AudioAsset(path="a.wav", duration=10.0, sample_rate=44100, channels=2)
        meta = AssetMetadata(file_size=50000)
        loaded = LoadedAsset.from_specific(aud, meta)
        assert loaded.path == "a.wav"
        assert loaded.kind == AssetKind.AUDIO

    def test_from_font_asset(self) -> None:
        """Can create from FontAsset."""
        font = FontAsset(path="f.ttf", family="Arial", style="Regular")
        meta = AssetMetadata(file_size=5000)
        loaded = LoadedAsset.from_specific(font, meta)
        assert loaded.path == "f.ttf"
        assert loaded.kind == AssetKind.FONT


# ===========================================================================
# 22. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the asset_models module."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent / "docshort" / "renderer" / "asset_models.py"
    ).as_posix()

    def test_no_external_imports(self) -> None:
        """Models module should have no external imports."""
        with open(self.MODULE_PATH) as f:
            tree = ast.parse(f.read())

        allowed_modules = {
            "__future__",
            "copy",
            "dataclasses",
            "enum",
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
        import docshort.renderer.asset_models as mod

        assert mod.__doc__ is not None
