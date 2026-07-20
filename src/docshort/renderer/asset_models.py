"""Data models for the Asset Loader subsystem.

This module defines the enums, metadata, and asset data models
for the Asset Loader subsystem.  All models are frozen dataclasses
(immutable) and implement ``to_dict()`` / ``from_dict()`` for
serialisation.

Design::

    AssetKind      — enumeration of supported asset categories
    AssetStatus    — enumeration of asset load statuses
    AssetMetadata  — common metadata shared across all asset types
    ImageAsset     — image-specific metadata
    VideoAsset     — video-specific metadata
    AudioAsset     — audio-specific metadata
    FontAsset      — font-specific metadata
    LoadedAsset    — generic envelope returned by the loader

Public API:

    - ``AssetKind``         -- str enum (image, video, audio, font)
    - ``AssetStatus``       -- str enum (loaded, error)
    - ``AssetMetadata``     -- frozen dataclass
    - ``ImageAsset``        -- frozen dataclass
    - ``VideoAsset``        -- frozen dataclass
    - ``AudioAsset``        -- frozen dataclass
    - ``FontAsset``         -- frozen dataclass
    - ``LoadedAsset``       -- frozen dataclass
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AssetKind(str, Enum):  # noqa: UP042 — StrEnum requires Python 3.11+
    """Supported asset categories.

    Attributes:
        IMAGE: Image file (PNG, JPG, JPEG, WEBP).
        VIDEO: Video file (MP4, MOV, AVI).
        AUDIO: Audio file (WAV, MP3, OGG).
        FONT:  Font file (TTF, OTF).

    """

    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    FONT = "font"


class AssetStatus(str, Enum):  # noqa: UP042 — StrEnum requires Python 3.11+
    """Status of an asset after loading.

    Attributes:
        LOADED: Asset was successfully loaded.
        ERROR:  Asset failed to load.

    """

    LOADED = "loaded"
    ERROR = "error"


# ---------------------------------------------------------------------------
# AssetMetadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssetMetadata:
    """Common metadata shared across all asset types.

    Attributes:
        file_size: Size of the asset file in bytes.

    """

    file_size: int

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if self.file_size < 0:
            raise ValueError(
                f"AssetMetadata.file_size must be >= 0, got {self.file_size}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {"file_size": self.file_size}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AssetMetadata:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``AssetMetadata`` instance.

        """
        return cls(file_size=data["file_size"])


# ---------------------------------------------------------------------------
# ImageAsset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ImageAsset:
    """An image asset with its extracted metadata.

    Attributes:
        path:      Normalized path to the image file.
        width:     Image width in pixels.
        height:    Image height in pixels.
        format:    Image format string (e.g. ``"PNG"``, ``"JPEG"``).
        mode:      Image mode string (e.g. ``"RGB"``, ``"RGBA"``).
        file_size: Size of the image file in bytes.

    """

    path: str
    width: int
    height: int
    format: str
    mode: str
    file_size: int

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.path or not self.path.strip():
            raise ValueError(
                "ImageAsset.path must be a non-empty string.",
            )
        if self.width < 0:
            raise ValueError(
                f"ImageAsset.width must be >= 0, got {self.width}.",
            )
        if self.height < 0:
            raise ValueError(
                f"ImageAsset.height must be >= 0, got {self.height}.",
            )
        if not self.format or not self.format.strip():
            raise ValueError(
                "ImageAsset.format must be a non-empty string.",
            )
        if not self.mode or not self.mode.strip():
            raise ValueError(
                "ImageAsset.mode must be a non-empty string.",
            )
        if self.file_size < 0:
            raise ValueError(
                f"ImageAsset.file_size must be >= 0, got {self.file_size}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {
            "path": self.path,
            "width": self.width,
            "height": self.height,
            "format": self.format,
            "mode": self.mode,
            "file_size": self.file_size,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImageAsset:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``ImageAsset`` instance.

        """
        return cls(
            path=data["path"],
            width=data["width"],
            height=data["height"],
            format=data["format"],
            mode=data["mode"],
            file_size=data["file_size"],
        )


# ---------------------------------------------------------------------------
# VideoAsset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VideoAsset:
    """A video asset with its extracted metadata.

    Attributes:
        path:        Normalized path to the video file.
        width:       Video width in pixels.
        height:      Video height in pixels.
        fps:         Frames per second.
        frame_count: Total number of frames.
        duration:    Duration in seconds.
        codec:       Codec string (e.g. ``"avc1"``), or None if unavailable.

    """

    path: str
    width: int
    height: int
    fps: float
    frame_count: int
    duration: float
    codec: str | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.path or not self.path.strip():
            raise ValueError(
                "VideoAsset.path must be a non-empty string.",
            )
        if self.width < 0:
            raise ValueError(
                f"VideoAsset.width must be >= 0, got {self.width}.",
            )
        if self.height < 0:
            raise ValueError(
                f"VideoAsset.height must be >= 0, got {self.height}.",
            )
        if self.fps < 0.0:
            raise ValueError(
                f"VideoAsset.fps must be >= 0.0, got {self.fps}.",
            )
        if self.frame_count < 0:
            raise ValueError(
                f"VideoAsset.frame_count must be >= 0, got {self.frame_count}.",
            )
        if self.duration < 0.0:
            raise ValueError(
                f"VideoAsset.duration must be >= 0.0, got {self.duration}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        result: dict[str, Any] = {
            "path": self.path,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "frame_count": self.frame_count,
            "duration": self.duration,
        }
        if self.codec is not None:
            result["codec"] = self.codec
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VideoAsset:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``VideoAsset`` instance.

        """
        return cls(
            path=data["path"],
            width=data["width"],
            height=data["height"],
            fps=data["fps"],
            frame_count=data["frame_count"],
            duration=data["duration"],
            codec=data.get("codec"),
        )


# ---------------------------------------------------------------------------
# AudioAsset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AudioAsset:
    """An audio asset with its extracted metadata.

    Attributes:
        path:       Normalized path to the audio file.
        duration:   Duration in seconds.
        sample_rate: Sample rate in Hz (e.g. 44100).
        channels:   Number of audio channels (e.g. 1 for mono, 2 for stereo).
        bit_depth:  Bit depth (e.g. 16, 24), or None if unavailable.

    """

    path: str
    duration: float
    sample_rate: int
    channels: int
    bit_depth: int | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.path or not self.path.strip():
            raise ValueError(
                "AudioAsset.path must be a non-empty string.",
            )
        if self.duration < 0.0:
            raise ValueError(
                f"AudioAsset.duration must be >= 0.0, got {self.duration}.",
            )
        if self.sample_rate < 0:
            raise ValueError(
                f"AudioAsset.sample_rate must be >= 0, got {self.sample_rate}.",
            )
        if self.channels < 0:
            raise ValueError(
                f"AudioAsset.channels must be >= 0, got {self.channels}.",
            )
        if self.bit_depth is not None and self.bit_depth < 0:
            raise ValueError(
                f"AudioAsset.bit_depth must be >= 0, got {self.bit_depth}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        result: dict[str, Any] = {
            "path": self.path,
            "duration": self.duration,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
        }
        if self.bit_depth is not None:
            result["bit_depth"] = self.bit_depth
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioAsset:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``AudioAsset`` instance.

        """
        return cls(
            path=data["path"],
            duration=data["duration"],
            sample_rate=data["sample_rate"],
            channels=data["channels"],
            bit_depth=data.get("bit_depth"),
        )


# ---------------------------------------------------------------------------
# FontAsset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FontAsset:
    """A font asset with its extracted metadata.

    Attributes:
        path:   Normalized path to the font file.
        family: Font family name (e.g. ``"Arial"``, ``"Open Sans"``).
        style:  Font style (e.g. ``"Regular"``, ``"Bold Italic"``).

    """

    path: str
    family: str
    style: str

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.path or not self.path.strip():
            raise ValueError(
                "FontAsset.path must be a non-empty string.",
            )
        if not self.family or not self.family.strip():
            raise ValueError(
                "FontAsset.family must be a non-empty string.",
            )
        if not self.style or not self.style.strip():
            raise ValueError(
                "FontAsset.style must be a non-empty string.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {
            "path": self.path,
            "family": self.family,
            "style": self.style,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FontAsset:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``FontAsset`` instance.

        """
        return cls(
            path=data["path"],
            family=data["family"],
            style=data["style"],
        )


# ---------------------------------------------------------------------------
# LoadedAsset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LoadedAsset:
    """Generic envelope for a loaded asset.

    ``LoadedAsset`` bundles the common properties of any loaded
    asset (path, kind, status, metadata) into a single immutable
    object.  It is the return type of the generic ``AssetLoader.load()``
    method.

    Attributes:
        path:     Normalized path to the asset file.
        kind:     Asset category.
        status:   Load status.
        metadata: Common metadata (e.g. file size).

    """

    path: str
    kind: AssetKind
    status: AssetStatus
    metadata: AssetMetadata

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.path or not self.path.strip():
            raise ValueError(
                "LoadedAsset.path must be a non-empty string.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {
            "path": self.path,
            "kind": self.kind.value,
            "status": self.status.value,
            "metadata": self.metadata.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LoadedAsset:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``LoadedAsset`` instance.

        """
        return cls(
            path=data["path"],
            kind=AssetKind(data["kind"]),
            status=AssetStatus(data["status"]),
            metadata=AssetMetadata.from_dict(data["metadata"]),
        )

    @classmethod
    def from_specific(
        cls,
        asset: ImageAsset | VideoAsset | AudioAsset | FontAsset,
        metadata: AssetMetadata,
    ) -> LoadedAsset:
        """Create a ``LoadedAsset`` from a specific asset type.

        Args:
            asset:    The specific loaded asset.
            metadata: Common metadata for the asset.

        Returns:
            A ``LoadedAsset`` instance.

        """
        kind_map: dict[type, AssetKind] = {
            ImageAsset: AssetKind.IMAGE,
            VideoAsset: AssetKind.VIDEO,
            AudioAsset: AssetKind.AUDIO,
            FontAsset: AssetKind.FONT,
        }
        return cls(
            path=str(asset.path),
            kind=kind_map[type(asset)],
            status=AssetStatus.LOADED,
            metadata=metadata,
        )
