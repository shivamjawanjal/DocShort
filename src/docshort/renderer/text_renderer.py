"""Text rendering engine for the Frame Composition Engine.

This module handles drawing text onto frames with font loading,
alignment, word-wrapping, stroke, and opacity support.

Design:

    - Uses Pillow's ``ImageDraw`` for text rendering.
    - Supports custom TrueType fonts (TTF/OTF) via ``ImageFont``.
    - Falls back to the default Pillow font if no font path is given.
    - All functions are stateless.

Public API:

    - ``draw_text()``       — draw text onto a PIL Image
    - ``load_font()``       — load a TrueType font
    - ``wrap_text()``       — word-wrap text to a maximum width
    - ``measure_text()``    — measure text dimensions
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

from docshort.renderer.frame_models import TextLayout

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def draw_text(
    image: Image.Image,
    layout: TextLayout,
) -> None:
    """Draw text onto an image according to the given layout.

    The text is drawn with:
        - Font loading (custom or default)
        - Word-wrapping (if *max_width* is set)
        - Horizontal alignment
        - Stroke (outline)
        - Opacity via alpha channel

    Args:
        image:  The target PIL Image (RGBA or RGB).  Modified in place.
        layout: The ``TextLayout`` configuration.

    Raises:
        FileNotFoundError: If *font_path* is set but the file does not
                           exist.
        ValueError:        If *image* mode is not RGB or RGBA.

    """
    if image.mode not in ("RGB", "RGBA"):
        raise ValueError(
            f"draw_text() requires RGB or RGBA image, got '{image.mode}'.",
        )

    draw = ImageDraw.Draw(image)
    font = load_font(layout.font_path, layout.font_size)

    # Prepare text lines with word-wrapping
    if layout.max_width is not None:
        lines = wrap_text(layout.text, font, layout.max_width)
    else:
        lines = layout.text.split("\n")

    # Calculate total text block dimensions
    line_heights: list[int] = []
    line_widths: list[int] = []
    for line in lines:
        bbox = _get_text_bbox(draw, font, line)
        line_widths.append(bbox[2] - bbox[0])
        line_heights.append(bbox[3] - bbox[1])

    total_height = sum(line_heights) + _get_leading(font) * (len(lines) - 1)
    max_width = max(line_widths) if line_widths else 0

    # Calculate starting Y position (centered on layout.position if multi-line)
    start_x, anchor_y = layout.position

    # If text extends beyond image width, clamp
    start_y = anchor_y
    if start_y + total_height > image.height:
        start_y = max(0, image.height - total_height)

    # Draw each line
    current_y = start_y
    for _i, line in enumerate(lines):
        bbox = _get_text_bbox(draw, font, line)
        line_w = bbox[2] - bbox[0]
        line_h = bbox[3] - bbox[1]

        # Calculate X position based on alignment
        x = _align_position(start_x, line_w, max_width, layout.alignment)

        # Clamp to image bounds
        x = max(0, min(x, image.width - line_w))

        # Calculate Y with baseline adjustment
        y = current_y + line_h

        # Draw stroke if width > 0
        if layout.stroke_width > 0:
            _draw_stroke_text(
                draw,
                font,
                line,
                x,
                y,
                layout.stroke_color,
                layout.stroke_width,
            )

        # Draw main text
        raw_color: str = layout.color
        fill_color: str | tuple[int, int, int, int] = raw_color
        if layout.opacity < 1.0:
            fill_color = _apply_opacity_to_color(raw_color, layout.opacity)

        draw.text((x, y), line, font=font, fill=fill_color)

        current_y += line_h + _get_leading(font)


def load_font(
    font_path: str | None,
    font_size: int,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a TrueType font from the given path.

    If *font_path* is None or the path does not exist, falls back to
    the default Pillow font.

    Args:
        font_path: Path to a TTF or OTF font file, or None.
        font_size: Font size in pixels.

    Returns:
        A PIL ``ImageFont`` instance.

    Raises:
        FileNotFoundError: If *font_path* is specified but the file
                           does not exist.

    """
    if font_path is not None:
        if not os.path.isfile(font_path):
            raise FileNotFoundError(
                f"Font file not found: {font_path}",
            )
        return ImageFont.truetype(font_path, font_size)
    return ImageFont.load_default()


def wrap_text(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Word-wrap text to fit within a maximum pixel width.

    Splits on whitespace boundaries.  If a single word is wider than
    *max_width*, it is not split (overflows).

    Args:
        text:     The text to wrap.
        font:     The PIL ImageFont to use for measurement.
        max_width: Maximum width in pixels.

    Returns:
        A list of text lines, each fitting within *max_width*.

    """
    if not text:
        return [""]

    words = text.split()
    if not words:
        return [""]

    lines: list[str] = []
    current_line: list[str] = []

    for word in words:
        test_line = [*current_line, word]
        test_text = " ".join(test_line)
        bbox = font.getbbox(test_text)
        text_width = bbox[2] - bbox[0]

        if text_width <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(" ".join(current_line))
            # Start new line with this word (even if it overflows)
            current_line = [word]

    if current_line:
        lines.append(" ".join(current_line))

    return lines if lines else [""]


def measure_text(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> tuple[int, int]:
    """Measure the bounding box of text rendered with the given font.

    Args:
        text: The text string to measure.
        font: The PIL ImageFont to use for measurement.

    Returns:
        A ``(width, height)`` tuple in pixels.

    """
    if not text:
        return (0, 0)
    bbox = font.getbbox(text)
    return (int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1]))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _get_text_bbox(
    draw: ImageDraw.ImageDraw,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    text: str,
) -> tuple[int, int, int, int]:
    """Get the bounding box of text considering the font metrics.

    Args:
        draw: The ImageDraw instance.
        font: The font to measure.
        text: The text string.

    Returns:
        A ``(left, top, right, bottom)`` bounding box tuple.

    """
    bbox = draw.textbbox((0, 0), text, font=font)
    return (int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3]))


def _get_leading(
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> int:
    """Get the leading (line gap) for the given font.

    Args:
        font: The font to measure.

    Returns:
        The leading in pixels (default 4).

    """
    if hasattr(font, "font") and hasattr(font.font, "getmetrics"):
        try:
            _, descent = font.font.getmetrics()
            return int(descent * 0.5) + 2
        except Exception:
            pass
    return 4


def _align_position(
    start_x: int,
    line_width: int,
    block_width: int,
    alignment: str,
) -> int:
    """Calculate the X position for a line based on alignment.

    Args:
        start_x:    The base X position.
        line_width:  Width of the current line.
        block_width: Width of the text block.
        alignment:   ``"left"``, ``"center"``, or ``"right"``.

    Returns:
        The X position for the line.

    """
    if alignment == "left":
        return start_x
    elif alignment == "right":
        return start_x + (block_width - line_width)
    else:  # center
        return start_x + (block_width - line_width) // 2


def _draw_stroke_text(
    draw: ImageDraw.ImageDraw,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    text: str,
    x: int,
    y: int,
    stroke_color: str,
    stroke_width: int,
) -> None:
    """Draw text stroke (outline) by rendering the text offset in each direction.

    Renders the text at every offset position around the original
    position to create a stroke/outline effect.

    Args:
        draw:         The ImageDraw instance.
        font:         The font.
        text:         The text string.
        x:            X position.
        y:            Y position.
        stroke_color: Stroke colour as hex string.
        stroke_width: Stroke width in pixels.

    """
    for dx in range(-stroke_width, stroke_width + 1):
        for dy in range(-stroke_width, stroke_width + 1):
            if dx == 0 and dy == 0:
                continue
            draw.text((x + dx, y + dy), text, font=font, fill=stroke_color)


def _apply_opacity_to_color(
    color: str,
    opacity: float,
) -> str | tuple[int, int, int, int]:
    """Apply an opacity multiplier to a hex colour string.

    Args:
        color:   Hex colour string (e.g. ``"#FFFFFF"``).
        opacity: Alpha multiplier (0.0 to 1.0).

    Returns:
        An RGBA tuple if opacity < 1.0, or the original hex string
        if opacity >= 1.0.

    """
    if opacity >= 1.0:
        return color

    # Parse hex colour
    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
    a = int(255 * opacity)
    return (r, g, b, a)
