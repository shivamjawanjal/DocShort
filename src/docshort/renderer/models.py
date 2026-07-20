"""Data models for the Renderer module.

This module defines the input and output models for the rendering
pipeline, mirroring the Rust-side types defined in ``renderer/src/lib.rs``
and ``renderer/src/ali.rs``.

Design:

    - All models are frozen dataclasses (immutable).
    - All models implement ``to_dict()`` / ``from_dict()`` for
      serialisation.
    - ``__post_init__`` performs basic field validation.
    - The models mirror the Rust ``RenderProgress`` struct and the
      ``render()`` function signature.

Models::

    - ``RendererRequest``   — input request (input_path, output_path, options)
    - ``RendererProgress``  — progress update (stage, current, total)
    - ``RendererResult``    — output result (success, output_path, duration, ...)

Public API:

    - ``RendererRequest``   -- frozen dataclass
    - ``RendererProgress``  -- frozen dataclass
    - ``RendererResult``    -- frozen dataclass
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# RendererRequest
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RendererRequest:
    """Input request for the rendering pipeline.

    This model mirrors the Rust render function signature:
    ``render(aitl_path: &Path, output_path: &Path)``, extended with
    an optional ``options`` dict for future expansion.

    Attributes:
        input_path:  Path to the AITL file to render.
        output_path: Path for the output MP4 file.
        options:     Optional dict of rendering options (may be None).

    Raises:
        RendererValidationError: If ``input_path`` or ``output_path``
            are empty in ``__post_init__``.

    """

    input_path: str
    output_path: str
    options: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.input_path or not self.input_path.strip():
            raise ValueError(
                "RendererRequest.input_path must be a non-empty string.",
            )
        if not self.output_path or not self.output_path.strip():
            raise ValueError(
                "RendererRequest.output_path must be a non-empty string.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        result: dict[str, Any] = {
            "input_path": self.input_path,
            "output_path": self.output_path,
        }
        if self.options is not None:
            result["options"] = copy.deepcopy(self.options)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RendererRequest:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``RendererRequest`` instance.

        """
        return cls(
            input_path=data["input_path"],
            output_path=data["output_path"],
            options=data.get("options"),
        )


# ---------------------------------------------------------------------------
# RendererProgress
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RendererProgress:
    """Progress update from the rendering pipeline.

    This model mirrors the Rust ``RenderProgress`` struct:

    .. code-block:: rust

        pub struct RenderProgress {
            pub stage: String,
            pub current: u64,
            pub total: u64,
        }

    Attributes:
        stage:   Current stage name (e.g. ``"parsing"``, ``"rendering"``).
        current: Current frame / progress counter.
        total:   Total frames / progress target.

    """

    stage: str
    current: int
    total: int

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if not self.stage or not self.stage.strip():
            raise ValueError(
                "RendererProgress.stage must be a non-empty string.",
            )
        if self.current < 0:
            raise ValueError(
                f"RendererProgress.current must be >= 0, got {self.current}.",
            )
        if self.total < 0:
            raise ValueError(
                f"RendererProgress.total must be >= 0, got {self.total}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {
            "stage": self.stage,
            "current": self.current,
            "total": self.total,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RendererProgress:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``RendererProgress`` instance.

        """
        return cls(
            stage=data["stage"],
            current=data["current"],
            total=data["total"],
        )


# ---------------------------------------------------------------------------
# RendererResult
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RendererResult:
    """Result of a rendering pipeline execution.

    Attributes:
        success:         Whether the rendering completed successfully.
        output_path:     Path to the rendered output file (may be empty
                         on failure).
        duration_seconds: Wall-clock duration of the rendering process
                         (may be 0.0 on failure).
        total_frames:    Total number of frames rendered (may be None
                         if unknown or on failure).
        metadata:        Optional dict of additional result metadata.

    """

    success: bool
    output_path: str = ""
    duration_seconds: float = 0.0
    total_frames: int | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate basic field constraints."""
        if self.duration_seconds < 0.0:
            raise ValueError(
                f"RendererResult.duration_seconds must be >= 0.0, got {self.duration_seconds}.",
            )
        if self.total_frames is not None and self.total_frames < 0:
            raise ValueError(
                f"RendererResult.total_frames must be >= 0, got {self.total_frames}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        result: dict[str, Any] = {
            "success": self.success,
            "output_path": self.output_path,
            "duration_seconds": self.duration_seconds,
        }
        if self.total_frames is not None:
            result["total_frames"] = self.total_frames
        if self.metadata is not None:
            result["metadata"] = copy.deepcopy(self.metadata)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RendererResult:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``RendererResult`` instance.

        """
        return cls(
            success=data["success"],
            output_path=data.get("output_path", ""),
            duration_seconds=data.get("duration_seconds", 0.0),
            total_frames=data.get("total_frames"),
            metadata=data.get("metadata"),
        )
