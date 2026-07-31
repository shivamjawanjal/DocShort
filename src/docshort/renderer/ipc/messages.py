"""Typed IPC message models for Rust renderer communication.

This module defines frozen dataclasses representing every message
type exchanged over the stdin/stdout JSON IPC protocol between the
Python ``RendererProcess`` and the Rust renderer binary.

Wire format
-----------

**Request** (Python → Rust via stdin)::

    {"input_path":"…","output_path":"…","options":{…}}

**Progress** (Rust → Python via stdout, one per line)::

    {"stage":"parse","current":0,"total":1}

**Success** (Rust → Python via stdout, final line)::

    {"success":true,"output_path":"…","duration_seconds":…,
     "total_frames":…,"metadata":{…}}

**Error** (Rust → Python via stdout, final line)::

    {"success":false,"error":{"message":"…","stage":"…",
     "cause":"…"}}

Architecture
------------

- All dataclasses are **frozen** (immutable).
- ``IpcRequestOptions`` fields use ``None`` to represent "omit from
  JSON" (the serializer strips ``None`` values).
- No external dependencies — only ``dataclasses`` and ``typing``.

Public API
----------

- ``IpcRequest``            — request sent to the Rust renderer
- ``IpcRequestOptions``     — optional rendering options
- ``IpcProgress``           — progress update from the renderer
- ``IpcSuccessResult``      — successful render result
- ``IpcErrorResult``        — error result from the renderer
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IpcResolution:
    """Output resolution in pixels — matches the IPC schema ``resolution`` definition.

    Attributes:
        width:  Width in pixels (must be > 0).
        height: Height in pixels (must be > 0).

    Raises:
        ValueError: If width or height are <= 0.

    """

    width: int
    height: int

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if self.width <= 0:
            raise ValueError(
                f"IpcResolution.width must be > 0, got {self.width}.",
            )
        if self.height <= 0:
            raise ValueError(
                f"IpcResolution.height must be > 0, got {self.height}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a JSON-compatible dictionary.

        Returns:
            ``{"width": …, "height": …}``.

        """
        return {"width": self.width, "height": self.height}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IpcResolution:
        """Deserialise from a dictionary.

        Args:
            data: Dictionary with ``width`` and ``height`` keys.

        Returns:
            A new ``IpcResolution`` instance.

        """
        return cls(width=data["width"], height=data["height"])


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IpcRequestOptions:
    """Optional rendering options sent with an IPC request.

    Every field defaults to ``None`` (meaning "use the Rust binary's
    default").  The serializer omits ``None`` fields from the JSON
    output.

    Attributes:
        fps:         Target frames per second.
        resolution:  Output resolution override (``IpcResolution``).
        video_codec: Video codec name (e.g. ``"h264"``).
        audio_codec: Audio codec name (e.g. ``"aac"``).
        quality:     Quality preset (e.g. ``"high"``).
        threads:     Number of worker threads.

    """

    fps: int | None = None
    resolution: IpcResolution | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    quality: str | None = None
    threads: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a dictionary, omitting ``None`` values.

        Returns:
            A dictionary with only the non-``None`` fields.
            Resolution is serialised as the canonical nested
            ``{"width": …, "height": …}`` object.

        """
        result: dict[str, Any] = {}
        if self.fps is not None:
            result["fps"] = self.fps
        if self.resolution is not None:
            result["resolution"] = self.resolution.to_dict()
        if self.video_codec is not None:
            result["video_codec"] = self.video_codec
        if self.audio_codec is not None:
            result["audio_codec"] = self.audio_codec
        if self.quality is not None:
            result["quality"] = self.quality
        if self.threads is not None:
            result["threads"] = self.threads
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IpcRequestOptions:
        """Deserialise from a dictionary.

        Accepts the canonical nested ``resolution`` object
        (``{"width": …, "height": …}``) as well as legacy flat
        ``resolution_width`` / ``resolution_height`` fields for
        backward compatibility.  Serialisation always emits the
        canonical nested format.

        Args:
            data: Dictionary (e.g. from ``to_dict()``).

        Returns:
            A new ``IpcRequestOptions`` instance.

        """
        resolution: IpcResolution | None = None
        res_raw: object = data.get("resolution")
        if isinstance(res_raw, dict):
            resolution = IpcResolution.from_dict(res_raw)
        # ponytail: legacy flat fields — accept both formats
        elif res_raw is None:
            w: object = data.get("resolution_width")
            h: object = data.get("resolution_height")
            if isinstance(w, int) and isinstance(h, int):
                resolution = IpcResolution(width=w, height=h)

        return cls(
            fps=data.get("fps"),
            resolution=resolution,
            video_codec=data.get("video_codec"),
            audio_codec=data.get("audio_codec"),
            quality=data.get("quality"),
            threads=data.get("threads"),
        )


@dataclass(frozen=True)
class IpcRequest:
    """IPC request message sent to the Rust renderer via stdin.

    Attributes:
        input_path:  Absolute path to the AITL file.
        output_path: Absolute path for the output MP4 file.
        options:     Optional rendering options.

    Raises:
        ValueError: If ``input_path`` or ``output_path`` are empty.

    """

    input_path: str
    output_path: str
    options: IpcRequestOptions | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.input_path or not self.input_path.strip():
            raise ValueError(
                "IpcRequest.input_path must be a non-empty string.",
            )
        if not self.output_path or not self.output_path.strip():
            raise ValueError(
                "IpcRequest.output_path must be a non-empty string.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a JSON-compatible dictionary.

        Omits ``options`` when it is ``None``.

        Returns:
            A dictionary suitable for deterministic JSON serialisation.

        """
        result: dict[str, Any] = {
            "input_path": self.input_path,
            "output_path": self.output_path,
        }
        if self.options is not None:
            result["options"] = self.options.to_dict()
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IpcRequest:
        """Deserialise from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``IpcRequest`` instance.

        """
        options_raw = data.get("options")
        options: IpcRequestOptions | None = None
        if options_raw is not None:
            options = IpcRequestOptions.from_dict(options_raw)
        return cls(
            input_path=data["input_path"],
            output_path=data["output_path"],
            options=options,
        )


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IpcProgress:
    """IPC progress message from the Rust renderer.

    One progress line is emitted per stdout line during rendering.

    Attributes:
        stage:   Current rendering stage (e.g. ``"parse"``).
        current: Current frame / progress counter.
        total:   Total frames / progress target.

    Raises:
        ValueError: If ``stage`` is empty or counters are negative.

    """

    stage: str
    current: int
    total: int

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.stage or not self.stage.strip():
            raise ValueError(
                "IpcProgress.stage must be a non-empty string.",
            )
        if self.current < 0:
            raise ValueError(
                f"IpcProgress.current must be >= 0, got {self.current}.",
            )
        if self.total < 0:
            raise ValueError(
                f"IpcProgress.total must be >= 0, got {self.total}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {
            "stage": self.stage,
            "current": self.current,
            "total": self.total,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IpcProgress:
        """Deserialise from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``IpcProgress`` instance.

        """
        return cls(
            stage=data["stage"],
            current=data["current"],
            total=data["total"],
        )


# ---------------------------------------------------------------------------
# Success result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IpcSuccessResult:
    """IPC success result from the Rust renderer.

    This is the final line on stdout after a successful render.

    Attributes:
        success:          Always ``True`` for this type.
        output_path:      Path to the rendered output file.
        duration_seconds: Wall-clock duration of the render.
        total_frames:     Total number of frames rendered.
        metadata:         Optional dict of additional result metadata.

    Raises:
        ValueError: If ``duration_seconds`` is negative or
            ``total_frames`` is negative.

    """

    success: bool
    output_path: str
    duration_seconds: float
    total_frames: int
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if self.duration_seconds < 0.0:
            raise ValueError(
                f"IpcSuccessResult.duration_seconds must be >= 0.0, got {self.duration_seconds}.",
            )
        if self.total_frames < 0:
            raise ValueError(
                f"IpcSuccessResult.total_frames must be >= 0, got {self.total_frames}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a JSON-compatible dictionary.

        Omits ``metadata`` when it is ``None``.

        Returns:
            A dictionary with all fields.

        """
        result: dict[str, Any] = {
            "success": self.success,
            "output_path": self.output_path,
            "duration_seconds": self.duration_seconds,
            "total_frames": self.total_frames,
        }
        if self.metadata is not None:
            result["metadata"] = dict(self.metadata)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IpcSuccessResult:
        """Deserialise from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``IpcSuccessResult`` instance.

        """
        return cls(
            success=data["success"],
            output_path=data["output_path"],
            duration_seconds=data["duration_seconds"],
            total_frames=data["total_frames"],
            metadata=data.get("metadata"),
        )


# ---------------------------------------------------------------------------
# Error result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IpcErrorResult:
    """IPC error result from the Rust renderer.

    This is the final line on stdout after a failed render.

    Attributes:
        success: Always ``False`` for this type.
        message: Human-readable error description.
        stage:   Rendering stage where the error occurred.
        cause:   Optional low-level cause description.

    Raises:
        ValueError: If ``message`` or ``stage`` are empty.

    """

    success: bool
    message: str
    stage: str
    cause: str | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.message or not self.message.strip():
            raise ValueError(
                "IpcErrorResult.message must be a non-empty string.",
            )
        if not self.stage or not self.stage.strip():
            raise ValueError(
                "IpcErrorResult.stage must be a non-empty string.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a JSON-compatible dictionary.

        The error fields are nested under an ``"error"`` key to match
        the Rust wire format::

            {"success":false,"error":{"message":"…","stage":"…",
             "cause":"…"}}

        Omits ``cause`` when it is ``None``.

        Returns:
            A dictionary matching the wire format.

        """
        error_dict: dict[str, Any] = {
            "message": self.message,
            "stage": self.stage,
        }
        if self.cause is not None:
            error_dict["cause"] = self.cause
        return {
            "success": self.success,
            "error": error_dict,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IpcErrorResult:
        """Deserialise from a dictionary.

        Expects the nested wire format::

            {"success":false,"error":{"message":"…","stage":"…",
             "cause":"…"}}

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``IpcErrorResult`` instance.

        """
        error_data: dict[str, Any] = data.get("error", {})
        return cls(
            success=data["success"],
            message=error_data["message"],
            stage=error_data["stage"],
            cause=error_data.get("cause"),
        )
