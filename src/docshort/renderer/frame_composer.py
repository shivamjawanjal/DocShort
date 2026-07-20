"""Frame composition orchestration for the Renderer module.

This module provides the ``FrameComposer`` class that orchestrates
frame creation, layer composition, text rendering, and subtitle
rendering into a deterministic frame composition pipeline.

Pipeline::

    FrameComposition
      |
      v
    create_blank_frame() + composite_layers()
      |
      v
    draw_text() for each TextLayout
      |
      v
    draw_subtitles() for each SubtitleLayout
      |
      v
    RenderedFrame

Design:

    - ``FrameComposer`` is a stateless orchestration class.
    - It delegates to ``layer_engine``, ``text_renderer``, and
      ``subtitle_renderer`` for all rendering operations.
    - It does NOT know about assets, loading, validation, encoding,
      or AI components.
    - Given identical inputs, output frames are 100% deterministic.

Public API:

    - ``FrameComposer`` — orchestration class for frame composition
    - ``create_blank_frame()`` — create a blank background frame
    - ``compose_frame()`` — compose a single frame from a plan
"""

from __future__ import annotations

from PIL import Image

from docshort.renderer.frame_models import (
    FrameComposition,
    RenderedFrame,
)
from docshort.renderer.layer_engine import (
    composite_layers,
    validate_layer_order,
)
from docshort.renderer.subtitle_renderer import (
    draw_subtitles,
)
from docshort.renderer.text_renderer import (
    draw_text,
)

# ---------------------------------------------------------------------------
# FrameComposer
# ---------------------------------------------------------------------------


class FrameComposer:
    """Orchestration layer for frame composition.

    Coordinates layer compositing, text rendering, and subtitle
    rendering into a single deterministic pipeline.

    This class has:

        - No required constructor parameters.
        - No instance state.
        - Thread-safe (stateless).

    Usage::

        composer = FrameComposer()
        frame = composer.compose_frame(composition)
        frame.image.save("frame_0000.png")

    """

    def compose_frame(
        self,
        composition: FrameComposition,
    ) -> RenderedFrame:
        """Compose a single frame from a composition plan.

        The composition pipeline:

        1. Validate layer ordering.
        2. Create background and composite image/overlay layers.
        3. Draw text layers.
        4. Draw subtitle layers.
        5. Return the ``RenderedFrame``.

        Args:
            composition: The ``FrameComposition`` plan.

        Returns:
            A ``RenderedFrame`` with the fully composed image.

        Raises:
            ValueError: If layer ordering is invalid.

        """
        # 1. Validate layer ordering
        if composition.layers:
            validate_layer_order(composition.layers)

        # 2. Composite image layers onto background
        image = composite_layers(
            width=composition.width,
            height=composition.height,
            layers=composition.layers,
            background_color=composition.background_color,
        )

        # 3. Draw text layers
        for text_layout in composition.text_layers:
            draw_text(image, text_layout)

        # 4. Draw subtitle layers
        for subtitle_layout in composition.subtitle_layouts:
            draw_subtitles(image, subtitle_layout)

        # 5. Build result
        return RenderedFrame(
            image=image,
            frame_index=0,
            composition=composition,
        )


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------


def create_blank_frame(
    width: int,
    height: int,
    color: str = "#000000",
) -> Image.Image:
    """Create a blank RGBA frame filled with a solid colour.

    Args:
        width:  Frame width in pixels.
        height: Frame height in pixels.
        color:  Background colour as hex string (default ``"#000000"``).

    Returns:
        An RGBA ``PIL.Image.Image`` filled with the given colour.

    """
    return Image.new("RGBA", (width, height), color)


def compose_frame(
    composition: FrameComposition,
    composer: FrameComposer | None = None,
) -> RenderedFrame:
    """Compose a single frame from a composition plan.

    Creates a ``FrameComposer`` if none is provided and delegates
    to ``FrameComposer.compose_frame()``.

    Args:
        composition: The ``FrameComposition`` plan.
        composer:    Optional ``FrameComposer`` instance.

    Returns:
        A ``RenderedFrame`` with the fully composed image.

    """
    if composer is None:
        composer = FrameComposer()
    return composer.compose_frame(composition)
