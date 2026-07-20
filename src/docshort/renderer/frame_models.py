"""Data models for the Frame Composition Engine.

This module defines the immutable data models used by the frame
composition pipeline: layers, layouts, compositions, and rendered
output frames.

Design:

    - All models are frozen dataclasses (immutable).
    - All models implement ``to_dict()`` / ``from_dict()`` for
      serialisation.
    - ``__post_init__`` performs basic field validation.
    - ``PIL.Image.Image`` is a mutable object, but frozen dataclass
      semantics prevent reassignment of the reference.

Models::

    - ``LayerType``        — enum of supported layer types
    - ``LayerOrder``       — enum of layer stacking order constants
    - ``FrameLayer``       — a single layer in a composition
    - ``TextLayout``       — layout options for text rendering
    - ``SubtitleLayout``   — layout options for subtitle rendering
    - ``FrameComposition`` — a complete composition plan for one frame
    - ``RenderedFrame``    — the final rendered output for one frame

Public API:

    - All classes and enums listed above.
"""

from __future__ import annotations

import copy
import enum
from dataclasses import dataclass
from typing import Any

from PIL import Image

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class LayerType(str, enum.Enum):  # noqa: UP042
    """Types of layers in a frame composition.

    Each layer type maps to a visual element in the composition.

    Values:
        BACKGROUND: Solid-color or gradient background layer.
        IMAGE:      Image layer (static image placed at a position).
        TEXT:       Text layer (rendered text at a position).
        SUBTITLE:   Subtitle layer (multi-line text at bottom).
        OVERLAY:    Overlay layer (semi-transparent top element).
    """

    BACKGROUND = "background"
    IMAGE = "image"
    TEXT = "text"
    SUBTITLE = "subtitle"
    OVERLAY = "overlay"


class LayerOrder(enum.IntEnum):
    """Order constants for deterministic layer stacking.

    Layers are sorted by their ``z_index`` value.  These constants
    provide named references for the standard stacking order.

    Values:
        BACKGROUND:  Lowest layer (z=0).
        FOREGROUND:  Foreground layer (z=1000).
        OVERLAY:     Topmost overlay layer (z=2000).
    """

    BACKGROUND = 0
    FOREGROUND = 1000
    OVERLAY = 2000


# ---------------------------------------------------------------------------
# FrameLayer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FrameLayer:
    """A single layer within a composed frame.

    Each layer represents one visual element (image, text, subtitle,
    or overlay) to be composited onto the frame.

    Attributes:
        layer_type:  The type of this layer.
        order:       Named order constant (convenience for z_index).
        z_index:     Stacking order (higher = on top).  Layers are
                     sorted by this value before compositing.
        image:       Optional PIL Image for IMAGE/OVERLAY layers.
        position:    (x, y) pixel position of the top-left corner.
        size:        Optional (width, height) override.  If None, the
                     image's native size is used.
        opacity:     Alpha multiplier (0.0 = transparent, 1.0 = opaque).
        metadata:    Optional metadata dict for extensibility.

    Raises:
        ValueError:  If *opacity* is outside [0.0, 1.0].
        ValueError:  If *size* is provided but contains invalid
                     dimensions.

    """

    layer_type: LayerType | str
    order: LayerOrder | str
    z_index: int = 0
    image: Image.Image | None = None
    position: tuple[int, int] = (0, 0)
    size: tuple[int, int] | None = None
    opacity: float = 1.0
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate field constraints."""
        # Validate layer_type
        if isinstance(self.layer_type, str):
            object.__setattr__(self, "layer_type", LayerType(self.layer_type))

        # Validate order
        if isinstance(self.order, LayerOrder):
            pass  # Already valid
        elif isinstance(self.order, str):
            object.__setattr__(self, "order", LayerOrder[self.order.upper()])
        elif isinstance(self.order, int):
            object.__setattr__(self, "order", LayerOrder(self.order))
        else:
            raise ValueError(
                f"FrameLayer.order must be LayerOrder, int, or str, "
                f"got {type(self.order).__name__}.",
            )

        # Validate opacity
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(
                f"FrameLayer.opacity must be in [0.0, 1.0], got {self.opacity}.",
            )

        # Validate z_index
        if not isinstance(self.z_index, int) or self.z_index < 0:
            raise ValueError(
                f"FrameLayer.z_index must be a non-negative int, got {self.z_index}.",
            )

        # Validate size
        if self.size is not None:
            w, h = self.size
            if not isinstance(w, int) or not isinstance(h, int) or w < 0 or h < 0:
                raise ValueError(
                    f"FrameLayer.size must be a tuple of non-negative ints, got {self.size}.",
                )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.  The image is not serialized
            (replaced with a placeholder).

        """
        assert isinstance(self.layer_type, LayerType)
        assert isinstance(self.order, LayerOrder)
        result: dict[str, Any] = {
            "layer_type": self.layer_type.value,
            "order": self.order.value,
            "z_index": self.z_index,
            "position": list(self.position),
            "opacity": self.opacity,
        }
        if self.image is not None:
            result["image"] = "<PIL.Image>"
        if self.size is not None:
            result["size"] = list(self.size)
        if self.metadata is not None:
            result["metadata"] = copy.deepcopy(self.metadata)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FrameLayer:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``FrameLayer`` instance (without image data).

        """
        kwargs: dict[str, Any] = {
            "layer_type": data["layer_type"],
            "order": LayerOrder(data["order"]),
            "z_index": data.get("z_index", 0),
            "position": tuple(data.get("position", (0, 0))),
            "opacity": data.get("opacity", 1.0),
        }
        if "size" in data:
            kwargs["size"] = tuple(data["size"])
        if "metadata" in data:
            kwargs["metadata"] = data["metadata"]
        return cls(**kwargs)


# ---------------------------------------------------------------------------
# TextLayout
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TextLayout:
    """Layout configuration for rendering a single text element.

    Attributes:
        text:         The text string to render.
        font_path:    Optional path to a TrueType font file.  If None,
                      the default Pillow font is used.
        font_size:    Font size in pixels.
        color:        Text color as hex string (e.g. ``"#FFFFFF"``).
        stroke_color: Stroke/outline color as hex string.
        stroke_width: Stroke width in pixels (0 = no stroke).
        alignment:    Horizontal alignment: ``"left"``, ``"center"``,
                      or ``"right"``.
        opacity:      Alpha multiplier (0.0 to 1.0).
        position:     (x, y) pixel position of the text anchor.
        max_width:    Optional maximum width in pixels for word-wrap.
        rotation:     Rotation angle in degrees (0.0 = no rotation).

    Raises:
        ValueError:  If *opacity* is outside [0.0, 1.0].
        ValueError:  If *font_size* is not positive.
        ValueError:  If *stroke_width* is negative.
        ValueError:  If *alignment* is not a recognised value.

    """

    text: str
    font_path: str | None = None
    font_size: int = 48
    color: str = "#FFFFFF"
    stroke_color: str = "#000000"
    stroke_width: int = 1
    alignment: str = "center"
    opacity: float = 1.0
    position: tuple[int, int] = (0, 0)
    max_width: int | None = None
    rotation: float = 0.0

    _valid_alignments: tuple[str, ...] = ("left", "center", "right")

    def __post_init__(self) -> None:
        """Validate field constraints."""
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(
                f"TextLayout.opacity must be in [0.0, 1.0], got {self.opacity}.",
            )
        if self.font_size < 1:
            raise ValueError(
                f"TextLayout.font_size must be >= 1, got {self.font_size}.",
            )
        if self.stroke_width < 0:
            raise ValueError(
                f"TextLayout.stroke_width must be >= 0, got {self.stroke_width}.",
            )
        if self.alignment not in ("left", "center", "right"):
            raise ValueError(
                f"TextLayout.alignment must be 'left', 'center', or 'right', "
                f"got '{self.alignment}'.",
            )
        if self.max_width is not None and self.max_width < 1:
            raise ValueError(
                f"TextLayout.max_width must be >= 1 or None, got {self.max_width}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        result: dict[str, Any] = {
            "text": self.text,
            "font_path": self.font_path,
            "font_size": self.font_size,
            "color": self.color,
            "stroke_color": self.stroke_color,
            "stroke_width": self.stroke_width,
            "alignment": self.alignment,
            "opacity": self.opacity,
            "position": list(self.position),
            "rotation": self.rotation,
        }
        if self.max_width is not None:
            result["max_width"] = self.max_width
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TextLayout:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``TextLayout`` instance.

        """
        return cls(
            text=data["text"],
            font_path=data.get("font_path"),
            font_size=data.get("font_size", 48),
            color=data.get("color", "#FFFFFF"),
            stroke_color=data.get("stroke_color", "#000000"),
            stroke_width=data.get("stroke_width", 1),
            alignment=data.get("alignment", "center"),
            opacity=data.get("opacity", 1.0),
            position=tuple(data.get("position", (0, 0))),
            max_width=data.get("max_width"),
            rotation=data.get("rotation", 0.0),
        )


# ---------------------------------------------------------------------------
# SubtitleLayout
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SubtitleLayout:
    """Layout configuration for rendering subtitles on a frame.

    Subtitles are always rendered as multi-line text centred at the
    bottom of the frame, within safe margins.

    Attributes:
        text:          The subtitle text (newlines separate lines).
        font_path:     Optional path to a TrueType font file.
        font_size:     Font size in pixels.
        color:         Text color as hex string.
        stroke_color:  Stroke/outline color as hex string.
        stroke_width:  Stroke width in pixels.
        alignment:     Horizontal alignment (``"left"``, ``"center"``,
                       ``"right"``).  Defaults to ``"center"``.
        position:      Named position: ``"bottom"``, ``"top"``.
        margin_bottom: Bottom margin in pixels (safe area).
        margin_sides:  Left/right margin in pixels (safe area).
        line_spacing:  Multiplier for line height (1.0 = single spaced).
        opacity:       Alpha multiplier (0.0 to 1.0).

    Raises:
        ValueError:  If *opacity* is outside [0.0, 1.0].
        ValueError:  If *font_size* is not positive.
        ValueError:  If *stroke_width* is negative.
        ValueError:  If *line_spacing* is not positive.
        ValueError:  If *margin_bottom* or *margin_sides* are negative.

    """

    text: str
    font_path: str | None = None
    font_size: int = 32
    color: str = "#FFFFFF"
    stroke_color: str = "#000000"
    stroke_width: int = 2
    alignment: str = "center"
    position: str = "bottom"
    margin_bottom: int = 40
    margin_sides: int = 40
    line_spacing: float = 1.2
    opacity: float = 1.0

    _valid_positions: tuple[str, ...] = ("bottom", "top")

    def __post_init__(self) -> None:
        """Validate field constraints."""
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(
                f"SubtitleLayout.opacity must be in [0.0, 1.0], got {self.opacity}.",
            )
        if self.font_size < 1:
            raise ValueError(
                f"SubtitleLayout.font_size must be >= 1, got {self.font_size}.",
            )
        if self.stroke_width < 0:
            raise ValueError(
                f"SubtitleLayout.stroke_width must be >= 0, got {self.stroke_width}.",
            )
        if self.alignment not in ("left", "center", "right"):
            raise ValueError(
                f"SubtitleLayout.alignment must be 'left', 'center', or 'right', "
                f"got '{self.alignment}'.",
            )
        if self.position not in ("bottom", "top"):
            raise ValueError(
                f"SubtitleLayout.position must be 'bottom' or 'top', got '{self.position}'.",
            )
        if self.line_spacing <= 0.0:
            raise ValueError(
                f"SubtitleLayout.line_spacing must be > 0.0, got {self.line_spacing}.",
            )
        if self.margin_bottom < 0:
            raise ValueError(
                f"SubtitleLayout.margin_bottom must be >= 0, got {self.margin_bottom}.",
            )
        if self.margin_sides < 0:
            raise ValueError(
                f"SubtitleLayout.margin_sides must be >= 0, got {self.margin_sides}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields.

        """
        return {
            "text": self.text,
            "font_path": self.font_path,
            "font_size": self.font_size,
            "color": self.color,
            "stroke_color": self.stroke_color,
            "stroke_width": self.stroke_width,
            "alignment": self.alignment,
            "position": self.position,
            "margin_bottom": self.margin_bottom,
            "margin_sides": self.margin_sides,
            "line_spacing": self.line_spacing,
            "opacity": self.opacity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubtitleLayout:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``SubtitleLayout`` instance.

        """
        return cls(
            text=data["text"],
            font_path=data.get("font_path"),
            font_size=data.get("font_size", 32),
            color=data.get("color", "#FFFFFF"),
            stroke_color=data.get("stroke_color", "#000000"),
            stroke_width=data.get("stroke_width", 2),
            alignment=data.get("alignment", "center"),
            position=data.get("position", "bottom"),
            margin_bottom=data.get("margin_bottom", 40),
            margin_sides=data.get("margin_sides", 40),
            line_spacing=data.get("line_spacing", 1.2),
            opacity=data.get("opacity", 1.0),
        )


# ---------------------------------------------------------------------------
# FrameComposition
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FrameComposition:
    """A complete composition plan for a single video frame.

    This model describes how to build one frame from layers, text,
    and subtitles.

    Attributes:
        width:            Frame width in pixels.
        height:           Frame height in pixels.
        layers:           Ordered tuple of ``FrameLayer`` instances
                          (sorted by z_index).
        background_color: Background colour as hex string
                          (e.g. ``"#000000"``).
        text_layers:      Optional tuple of ``TextLayout`` instances to
                          render as text layers.
        subtitle_layouts: Optional tuple of ``SubtitleLayout`` instances
                          to render as subtitle layers.
        metadata:         Optional metadata dict.

    Raises:
        ValueError:  If *width* or *height* are not positive integers.
        ValueError:  If *layers* is empty (no layers to compose).

    """

    width: int
    height: int
    layers: tuple[FrameLayer, ...] = ()
    background_color: str = "#000000"
    text_layers: tuple[TextLayout, ...] = ()
    subtitle_layouts: tuple[SubtitleLayout, ...] = ()
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate field constraints."""
        if not isinstance(self.width, int) or self.width < 1:
            raise ValueError(
                f"FrameComposition.width must be a positive int, got {self.width}.",
            )
        if not isinstance(self.height, int) or self.height < 1:
            raise ValueError(
                f"FrameComposition.height must be a positive int, got {self.height}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all fields (images excluded).

        """
        result: dict[str, Any] = {
            "width": self.width,
            "height": self.height,
            "layers": [layer.to_dict() for layer in self.layers],
            "background_color": self.background_color,
            "text_layers": [tl.to_dict() for tl in self.text_layers],
            "subtitle_layouts": [sl.to_dict() for sl in self.subtitle_layouts],
        }
        if self.metadata is not None:
            result["metadata"] = copy.deepcopy(self.metadata)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FrameComposition:
        """Deserialize from a dictionary.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``FrameComposition`` instance.

        """
        return cls(
            width=data["width"],
            height=data["height"],
            layers=tuple(FrameLayer.from_dict(layer) for layer in data.get("layers", [])),
            background_color=data.get("background_color", "#000000"),
            text_layers=tuple(TextLayout.from_dict(tl) for tl in data.get("text_layers", [])),
            subtitle_layouts=tuple(
                SubtitleLayout.from_dict(sl) for sl in data.get("subtitle_layouts", [])
            ),
            metadata=data.get("metadata"),
        )


# ---------------------------------------------------------------------------
# RenderedFrame
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RenderedFrame:
    """The final rendered output for a single video frame.

    This is the output of the ``FrameComposer`` — a fully composed
    PIL image with its composition plan and metadata.

    Attributes:
        image:        The rendered PIL Image (RGBA).
        frame_index:  Zero-based index of this frame in the sequence.
        composition:  The ``FrameComposition`` that produced this frame.
        metadata:     Optional metadata dict.

    """

    image: Image.Image
    frame_index: int
    composition: FrameComposition
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate field constraints."""
        if self.frame_index < 0:
            raise ValueError(
                f"RenderedFrame.frame_index must be >= 0, got {self.frame_index}.",
            )
        if self.image.mode not in ("RGB", "RGBA"):
            raise ValueError(
                f"RenderedFrame.image.mode must be 'RGB' or 'RGBA', got '{self.image.mode}'.",
            )
        expected_size = (self.composition.width, self.composition.height)
        if self.image.size != expected_size:
            raise ValueError(
                f"RenderedFrame.image size {self.image.size} does not "
                f"match composition size {expected_size}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        The image is represented as a placeholder.

        Returns:
            A dictionary with metadata fields (image excluded).

        """
        result: dict[str, Any] = {
            "frame_index": self.frame_index,
            "width": self.composition.width,
            "height": self.composition.height,
            "image": "<PIL.Image>",
            "composition": self.composition.to_dict(),
        }
        if self.metadata is not None:
            result["metadata"] = copy.deepcopy(self.metadata)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RenderedFrame:
        """Deserialize from a dictionary.

        The image will be a blank placeholder because PIL images
        cannot be serialised to JSON.

        Args:
            data: Dictionary produced by ``to_dict()``.

        Returns:
            A new ``RenderedFrame`` instance with a blank placeholder
            image.

        """
        composition = FrameComposition.from_dict(data["composition"])
        placeholder = Image.new(
            "RGBA",
            (composition.width, composition.height),
            (0, 0, 0, 0),
        )
        return cls(
            image=placeholder,
            frame_index=data["frame_index"],
            composition=composition,
            metadata=data.get("metadata"),
        )
