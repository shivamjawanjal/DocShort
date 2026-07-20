"""Asset Loader subsystem — load, validate, and extract asset metadata.

The Asset Loader is responsible ONLY for locating, validating,
loading metadata, and normalizing assets.

It does NOT render, compose frames, call FFmpeg, process images,
or perform subtitle rendering.

Responsibilities:

    - Verify file existence and readability
    - Verify supported file extension
    - Extract metadata (dimensions, duration, format, codec, etc.)
    - Normalize the asset path
    - Return an immutable asset object

Supported Asset Types:

    - **Images:**  PNG, JPG, JPEG, WEBP
    - **Videos:**  MP4, MOV, AVI
    - **Audio:**   WAV, MP3, OGG
    - **Fonts:**   TTF, OTF

External Libraries (metadata only):

    - Pillow — image metadata (width, height, format, mode)
    - OpenCV — video metadata (width, height, fps, frame_count, duration)

Public API:

    - ``AssetLoader``       -- loader class
    - ``load_asset()``      -- convenience function
    - ``extract_metadata()``-- metadata extraction helpers
"""

from __future__ import annotations

import os
import struct
from typing import Any

from docshort.renderer.asset_exceptions import (
    AssetNotFoundError,
    CorruptAssetError,
    UnsupportedAssetError,
)
from docshort.renderer.asset_models import (
    AudioAsset,
    FontAsset,
    ImageAsset,
    VideoAsset,
)
from docshort.renderer.asset_validator import (
    _get_extension,
    validate_asset,
)

# ---------------------------------------------------------------------------
# Lazy external library imports
# ---------------------------------------------------------------------------

_PIL_AVAILABLE: bool = False
try:
    from PIL import Image as _PILImage  # type: ignore[import-untyped]

    _PIL_AVAILABLE = True
except ImportError:  # pragma: no cover
    pass

_OPENCV_AVAILABLE: bool = False
try:
    import cv2  # type: ignore[import-untyped]

    _OPENCV_AVAILABLE = True
except ImportError:  # pragma: no cover
    pass

# ---------------------------------------------------------------------------
# Extension-to-loader mapping
# ---------------------------------------------------------------------------

_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".avi"})
_AUDIO_EXTENSIONS: frozenset[str] = frozenset({".wav", ".mp3", ".ogg"})
_FONT_EXTENSIONS: frozenset[str] = frozenset({".ttf", ".otf"})

# ---------------------------------------------------------------------------
# Metadata extraction helpers
# ---------------------------------------------------------------------------


def _get_file_size(path: str) -> int:
    """Get the file size in bytes.

    Args:
        path: File path.

    Returns:
        File size in bytes.

    Raises:
        AssetNotFoundError: If the file does not exist.

    """
    try:
        return os.path.getsize(path)
    except OSError as exc:
        raise AssetNotFoundError(
            f"Cannot access asset file: {exc}.",
            stage="load",
            path=path,
        ) from exc


def _extract_image_metadata(path: str) -> ImageAsset:
    """Extract metadata from an image file.

    Uses Pillow to read image dimensions, format, and mode.

    Args:
        path: Path to the image file.

    Returns:
        An ``ImageAsset`` with extracted metadata.

    Raises:
        CorruptAssetError: If the image cannot be read.

    """
    file_size: int = _get_file_size(path)

    if not _PIL_AVAILABLE:
        raise UnsupportedAssetError(
            "Pillow is required for image metadata extraction.",
            stage="load",
            path=path,
        )

    try:
        with _PILImage.open(path) as img:
            width: int = img.width
            height: int = img.height
            fmt: str = img.format or "UNKNOWN"
            mode: str = img.mode or "UNKNOWN"
    except Exception as exc:
        raise CorruptAssetError(
            f"Failed to read image metadata: {exc}.",
            stage="load",
            path=path,
        ) from exc

    return ImageAsset(
        path=os.path.normpath(path),
        width=width,
        height=height,
        format=fmt,
        mode=mode,
        file_size=file_size,
    )


def _extract_video_metadata(path: str) -> VideoAsset:
    """Extract metadata from a video file.

    Uses OpenCV to read video properties such as dimensions,
    frame rate, frame count, and duration.

    Args:
        path: Path to the video file.

    Returns:
        A ``VideoAsset`` with extracted metadata.

    Raises:
        CorruptAssetError: If the video cannot be read.

    """
    _get_file_size(path)

    if not _OPENCV_AVAILABLE:
        # Fallback: return minimal metadata without OpenCV
        return VideoAsset(
            path=os.path.normpath(path),
            width=0,
            height=0,
            fps=0.0,
            frame_count=0,
            duration=0.0,
            codec=None,
        )

    cap: Any = None
    try:
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            raise CorruptAssetError(
                f"Failed to open video file: {path}.",
                stage="load",
                path=path,
            )

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        # Guard against invalid values
        if width < 0:
            width = 0
        if height < 0:
            height = 0
        if fps < 0.0 or fps != fps:  # NaN check
            fps = 0.0
        if frame_count < 0:
            frame_count = 0

        duration: float = frame_count / fps if fps > 0.0 else 0.0

        # FourCC codec
        fourcc_int: int = int(cap.get(cv2.CAP_PROP_FOURCC))
        codec: str | None = _fourcc_to_str(fourcc_int) if fourcc_int != -1 else None
    except CorruptAssetError:
        raise
    except Exception as exc:
        raise CorruptAssetError(
            f"Failed to read video metadata: {exc}.",
            stage="load",
            path=path,
        ) from exc
    finally:
        if cap is not None:
            cap.release()

    return VideoAsset(
        path=os.path.normpath(path),
        width=width,
        height=height,
        fps=fps,
        frame_count=frame_count,
        duration=duration,
        codec=codec,
    )


def _fourcc_to_str(fourcc_int: int) -> str:
    """Convert a FourCC integer to a human-readable codec string.

    Args:
        fourcc_int: FourCC code as an integer.

    Returns:
        Four-character codec identifier (e.g. ``"avc1"``).

    """
    chars: list[str] = []
    for shift in range(0, 32, 8):
        c: int = (fourcc_int >> shift) & 0xFF
        if 32 <= c <= 126:
            chars.append(chr(c))
        else:
            chars.append("?")
    return "".join(chars).strip()


def _extract_audio_metadata(path: str) -> AudioAsset:
    """Extract metadata from an audio file.

    Supports WAV via the ``wave`` stdlib module.
    For MP3 and OGG, parses basic header information.

    Args:
        path: Path to the audio file.

    Returns:
        An ``AudioAsset`` with extracted metadata.

    Raises:
        CorruptAssetError: If the audio file cannot be read.

    """
    file_size: int = _get_file_size(path)
    ext: str = _get_extension(path)

    if ext == ".wav":
        return _extract_wav_metadata(path, file_size)
    elif ext == ".mp3":
        return _extract_mp3_metadata(path, file_size)
    elif ext == ".ogg":
        return _extract_ogg_metadata(path, file_size)
    else:
        raise UnsupportedAssetError(
            f"Unsupported audio format: {ext}.",
            stage="load",
            path=path,
        )


def _extract_wav_metadata(path: str, file_size: int) -> AudioAsset:  # noqa: ARG001
    """Extract metadata from a WAV file using the ``wave`` stdlib module.

    Args:
        path:      Path to the WAV file.
        file_size: File size in bytes (kept for API consistency).

    Returns:
        An ``AudioAsset``.

    Raises:
        CorruptAssetError: If the WAV file is corrupt.

    """
    import wave

    try:
        with wave.open(path, "rb") as wf:
            sample_rate: int = wf.getframerate()
            channels: int = wf.getnchannels()
            sampwidth: int = wf.getsampwidth()
            bit_depth: int = sampwidth * 8
            nframes: int = wf.getnframes()
            duration: float = nframes / sample_rate if sample_rate > 0 else 0.0
    except wave.Error as exc:
        raise CorruptAssetError(
            f"Corrupt WAV file: {exc}.",
            stage="load",
            path=path,
        ) from exc
    except Exception as exc:
        raise CorruptAssetError(
            f"Failed to read WAV metadata: {exc}.",
            stage="load",
            path=path,
        ) from exc

    return AudioAsset(
        path=os.path.normpath(path),
        duration=duration,
        sample_rate=sample_rate,
        channels=channels,
        bit_depth=bit_depth,
    )


def _extract_mp3_metadata(path: str, file_size: int) -> AudioAsset:
    """Extract basic metadata from an MP3 file by parsing the ID3/header.

    Args:
        path:      Path to the MP3 file.
        file_size: File size in bytes.

    Returns:
        An ``AudioAsset`` with available metadata fields populated.

    """
    try:
        with open(path, "rb") as f:
            header: bytes = f.read(4)

        # MP3 frame sync: first 11 bits are 1 (0xFFE0 mask)
        if len(header) < 4 or header[0] != 0xFF or (header[1] & 0xE0) != 0xE0:
            # Not a valid MP3 sync header, return partial metadata
            return AudioAsset(
                path=os.path.normpath(path),
                duration=0.0,
                sample_rate=0,
                channels=0,
                bit_depth=None,
            )

        # Parse MPEG audio header (simplified)
        # Bitrate index from bits 16-19 of the 4-byte header
        bitrate_index: int = (header[2] >> 4) & 0x0F
        sampling_freq_index: int = (header[2] >> 2) & 0x03
        channel_mode: int = (header[3] >> 6) & 0x03

        # MPEG1 sample rates (Hz)
        _sample_rates: list[int] = [44100, 48000, 32000, 0]
        sample_rate: int = _sample_rates[sampling_freq_index] if sampling_freq_index < 3 else 0

        # Bitrates (kbps) for MPEG1, Layer III
        _bitrates: list[int] = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
        bitrate_kbps: int = _bitrates[bitrate_index] if bitrate_index < 16 else 0

        channels: int = 1 if channel_mode == 3 else 2  # 3 = single channel

        # Estimate duration from file size
        # For CBR MP3: duration = file_size * 8 / (bitrate * 1000)
        if bitrate_kbps > 0:
            duration_est: float = (file_size * 8) / (bitrate_kbps * 1000.0)
        else:
            duration_est = 0.0

        return AudioAsset(
            path=os.path.normpath(path),
            duration=duration_est,
            sample_rate=sample_rate,
            channels=channels,
            bit_depth=None,  # MP3 doesn't use bit_depth
        )

    except OSError as exc:
        raise CorruptAssetError(
            f"Failed to read MP3 file: {exc}.",
            stage="load",
            path=path,
        ) from exc


def _extract_ogg_metadata(path: str, file_size: int) -> AudioAsset:
    """Extract basic metadata from an OGG file by parsing the header.

    Args:
        path:      Path to the OGG file.
        file_size: File size in bytes.

    Returns:
        An ``AudioAsset`` with available metadata fields populated.

    """
    try:
        with open(path, "rb") as f:
            # OGG page header starts with "OggS"
            magic: bytes = f.read(4)

        if magic != b"OggS":
            return AudioAsset(
                path=os.path.normpath(path),
                duration=0.0,
                sample_rate=0,
                channels=0,
                bit_depth=None,
            )

        # Vorbis identification header parsing (simplified)
        # Parse first 2 pages to get sample rate from vorbis header
        # For now, return partial metadata
        # A full implementation would parse the vorbis comment header
        # for detailed metadata, but that's beyond Milestone 2 scope.

        # Estimate duration from file size using typical Vorbis q1 bitrate (~128kbps)
        bitrate_est: float = 128.0  # kbps assumption
        duration_est: float = (file_size * 8) / (bitrate_est * 1000.0)

        return AudioAsset(
            path=os.path.normpath(path),
            duration=duration_est,
            sample_rate=0,
            channels=0,
            bit_depth=None,
        )

    except OSError as exc:
        raise CorruptAssetError(
            f"Failed to read OGG file: {exc}.",
            stage="load",
            path=path,
        ) from exc


def _extract_font_metadata(path: str) -> FontAsset:
    """Extract metadata from a font file (TTF/OTF).

    Parses the OpenType name table to extract the font family
    and style (subfamily).  Falls back to the file stem as the
    family name if parsing fails.

    Args:
        path: Path to the font file.

    Returns:
        A ``FontAsset`` with extracted metadata.

    """
    _get_file_size(path)

    # Try to parse the name table from the font binary
    family: str = _stem_from_path(path)
    style: str = "Regular"

    try:
        with open(path, "rb") as f:
            data: bytes = f.read(4096)  # Read enough for header + name table

        # Parse the OpenType offset table
        parsed = _parse_font_name_table(data)
        if parsed is not None:
            family, style = parsed
    except (OSError, struct.error):
        # Fall back to defaults
        pass

    return FontAsset(
        path=os.path.normpath(path),
        family=family,
        style=style,
    )


def _stem_from_path(path: str) -> str:
    """Extract the file stem (name without extension) from *path*.

    Args:
        path: File path.

    Returns:
        The file stem.

    """
    return os.path.splitext(os.path.basename(path))[0]


def _parse_font_name_table(data: bytes) -> tuple[str, str] | None:
    """Parse the OpenType ``name`` table from font binary data.

    Reads the font directory (offset table), locates the ``name``
    table, and extracts the font family (name ID 1) and font
    subfamily / style (name ID 2).

    Args:
        data: Raw font binary data (at least 4096 bytes recommended).

    Returns:
        A tuple ``(family, style)``, or None if parsing fails.

    """
    if len(data) < 12:
        return None

    sfversion: int = struct.unpack_from(">I", data, 0)[0]
    num_tables: int = struct.unpack_from(">H", data, 4)[0]

    # Validate sfVersion (TrueType: 0x00010000, OpenType: 0x4F54544F)
    if sfversion not in (0x00010000, 0x4F54544F):
        return None

    table_dir_offset: int = 12
    name_table_offset: int | None = None
    name_table_length: int | None = None

    for i in range(num_tables):
        entry_offset: int = table_dir_offset + i * 16
        if entry_offset + 16 > len(data):
            break
        tag: bytes = data[entry_offset : entry_offset + 4]
        # offset and length are at bytes 8 and 12 within the 16-byte entry
        tbl_offset: int = struct.unpack_from(">I", data, entry_offset + 8)[0]
        tbl_length: int = struct.unpack_from(">I", data, entry_offset + 12)[0]

        if tag == b"name":
            name_table_offset = tbl_offset
            name_table_length = tbl_length
            break

    if name_table_offset is None or name_table_length is None:
        return None

    # Read name table - we may need to go beyond the initial buffer
    # For this simple parser, we assume name table fits in initial read
    nt_start: int = name_table_offset
    nt_end: int = nt_start + name_table_length

    if nt_end > len(data):
        return None

    struct.unpack_from(">H", data, nt_start)[0]
    count: int = struct.unpack_from(">H", data, nt_start + 2)[0]
    string_offset: int = struct.unpack_from(">H", data, nt_start + 4)[0]
    storage_base: int = nt_start + string_offset

    family: str | None = None
    style: str | None = None

    for i in range(count):
        record_off: int = nt_start + 6 + i * 12
        if record_off + 12 > len(data):
            break

        platform_id: int = struct.unpack_from(">H", data, record_off)[0]
        name_id: int = struct.unpack_from(">H", data, record_off + 6)[0]

        # Prefer platform 3 (Windows) or 1 (Mac)
        if platform_id not in (1, 3):
            continue

        length: int = struct.unpack_from(">H", data, record_off + 8)[0]
        offset: int = struct.unpack_from(">H", data, record_off + 10)[0]
        str_start: int = storage_base + offset
        str_end: int = str_start + length

        if str_end > len(data):
            continue

        raw_name: bytes = data[str_start:str_end]

        # Decode (platform 1 = MacRoman, platform 3 = UTF-16BE)
        try:
            if platform_id == 3:
                name_str: str = raw_name.decode("utf-16-be", errors="replace")
            else:
                name_str = raw_name.decode("mac_roman", errors="replace")
        except (ValueError, LookupError):
            name_str = raw_name.decode("utf-16-be", errors="replace")

        name_str = name_str.strip().strip("\x00")

        if not name_str:
            continue

        if name_id == 1 and family is None:
            family = name_str
        elif name_id == 2 and style is None:
            style = name_str

    if family is not None:
        return (family, style or "Regular")

    return None


# ---------------------------------------------------------------------------
# AssetLoader class
# ---------------------------------------------------------------------------


class AssetLoader:
    """Loads asset files and extracts metadata.

    The ``AssetLoader`` is a stateless service that validates and
    loads asset files, returning an immutable asset model with
    extracted metadata.

    Usage::

        loader = AssetLoader()
        image = loader.load_image("photo.png")
        video = loader.load_video("clip.mp4")
        audio = loader.load_audio("sound.wav")
        font  = loader.load_font("font.ttf")

        # Generic load dispatches by extension
        asset = loader.load("photo.png")

    """

    def load(self, path: str) -> ImageAsset | VideoAsset | AudioAsset | FontAsset:
        """Load an asset by its file path.

        Dispatches to the appropriate loader based on the file
        extension.

        Args:
            path: Path to the asset file.

        Returns:
            An immutable asset instance (``ImageAsset``, ``VideoAsset``,
            ``AudioAsset``, or ``FontAsset``).

        Raises:
            AssetNotFoundError: If the file does not exist.
            UnsupportedAssetError: If the file extension is not supported.
            CorruptAssetError: If the file metadata cannot be read.

        """
        validate_asset(path)
        ext: str = _get_extension(path)

        if ext in _IMAGE_EXTENSIONS:
            return self.load_image(path)
        elif ext in _VIDEO_EXTENSIONS:
            return self.load_video(path)
        elif ext in _AUDIO_EXTENSIONS:
            return self.load_audio(path)
        elif ext in _FONT_EXTENSIONS:
            return self.load_font(path)
        else:
            raise UnsupportedAssetError(
                f"Unsupported asset extension: {ext}.",
                stage="load",
                path=path,
            )

    def load_image(self, path: str) -> ImageAsset:
        """Load an image asset and extract its metadata.

        Args:
            path: Path to the image file.

        Returns:
            An ``ImageAsset``.

        Raises:
            AssetValidationError: If validation fails.
            CorruptAssetError: If metadata cannot be read.

        """
        validate_asset(path)
        return _extract_image_metadata(path)

    def load_video(self, path: str) -> VideoAsset:
        """Load a video asset and extract its metadata.

        Args:
            path: Path to the video file.

        Returns:
            A ``VideoAsset``.

        Raises:
            AssetValidationError: If validation fails.
            CorruptAssetError: If metadata cannot be read.

        """
        validate_asset(path)
        return _extract_video_metadata(path)

    def load_audio(self, path: str) -> AudioAsset:
        """Load an audio asset and extract its metadata.

        Args:
            path: Path to the audio file.

        Returns:
            An ``AudioAsset``.

        Raises:
            AssetValidationError: If validation fails.
            CorruptAssetError: If metadata cannot be read.

        """
        validate_asset(path)
        return _extract_audio_metadata(path)

    def load_font(self, path: str) -> FontAsset:
        """Load a font asset and extract its metadata.

        Args:
            path: Path to the font file.

        Returns:
            A ``FontAsset``.

        Raises:
            AssetValidationError: If validation fails.
            CorruptAssetError: If metadata cannot be read.

        """
        validate_asset(path)
        return _extract_font_metadata(path)


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

_loader_instance: AssetLoader = AssetLoader()


def load_asset(path: str) -> ImageAsset | VideoAsset | AudioAsset | FontAsset:
    """Load an asset by its file path using a global loader instance.

    This function uses a global ``AssetLoader`` instance and is
    equivalent to ``AssetLoader().load(path)``.

    Args:
        path: Path to the asset file.

    Returns:
        An immutable asset instance.

    """
    return _loader_instance.load(path)
