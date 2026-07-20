"""Subtitle rendering engine for the Frame Composition Engine.

This module handles drawing subtitles onto frames with multiline
support, centre alignment, bottom positioning, safe margins, and
deterministic spacing.

Design:

    - Subtitles are rendered as multi-line text blocks.
    - Default position is centred at the bottom of the frame.
    - Safe margins are applied to avoid edge clipping.
    - No karaoke effects, no animation, no fade-in/out.
    - All functions are stateless.

Public API:

    - ``draw_subtitles()``         — draw subtitle text onto a frame
    - ``calculate_subtitle_position()`` — calculate subtitle position
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from docshort.renderer.frame_models import SubtitleLayout
from docshort.renderer.text_renderer import load_font

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def draw_subtitles(
    image: Image.Image,
    layout: SubtitleLayout,
) -> None:
    """Draw subtitle text onto an image.

    Subtitles are rendered as multi-line text, centred horizontally
    and positioned at the bottom (or top) of the frame within safe
    margins.

    Args:
        image:  The target PIL Image (RGBA or RGB).  Modified in place.
        layout: The ``SubtitleLayout`` configuration.

    Raises:
        ValueError: If *image* mode is not RGB or RGBA.

    """
    if image.mode not in ("RGB", "RGBA"):
        raise ValueError(
            f"draw_subtitles() requires RGB or RGBA image, got '{image.mode}'.",
        )

    draw = ImageDraw.Draw(image)
    font = load_font(layout.font_path, layout.font_size)

    # Split into lines
    lines = layout.text.split("\n")

    # Calculate line dimensions
    line_bboxes: list[tuple[int, int, int, int]] = []
    line_heights: list[int] = []
    line_widths: list[int] = []

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_bboxes.append((int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])))
        line_heights.append(int(bbox[3] - bbox[1]))
        line_widths.append(int(bbox[2] - bbox[0]))

    if not line_heights:
        return

    # Calculate total block height
    line_gap = int(layout.font_size * (layout.line_spacing - 1.0))
    total_height = sum(line_heights) + line_gap * (len(lines) - 1)
    block_width = max(line_widths) if line_widths else 0

    # Calculate position
    x, y = calculate_subtitle_position(
        block_width=block_width,
        total_height=total_height,
        frame_width=image.width,
        frame_height=image.height,
        layout=layout,
    )

    # Clamp to safe area
    x = max(layout.margin_sides, min(x, image.width - block_width - layout.margin_sides))
    y = max(0, min(y, image.height - total_height))

    # Draw each line
    current_y = y
    for i, line in enumerate(lines):
        bbox = line_bboxes[i]
        line_w = line_widths[i]
        line_h = line_heights[i]

        # Calculate X position based on alignment
        if layout.alignment == "center":
            line_x = x + (block_width - line_w) // 2
        elif layout.alignment == "right":
            line_x = x + block_width - line_w
        else:
            line_x = x

        # Baseline Y
        baseline_y = current_y + line_h

        # Draw stroke
        if layout.stroke_width > 0:
            for dx in range(-layout.stroke_width, layout.stroke_width + 1):
                for dy in range(-layout.stroke_width, layout.stroke_width + 1):
                    if dx == 0 and dy == 0:
                        continue
                    draw.text(
                        (line_x + dx, baseline_y + dy),
                        line,
                        font=font,
                        fill=layout.stroke_color,
                    )

        # Draw main text
        fill_color = _subtitle_fill_color(layout.color, layout.opacity)
        draw.text((line_x, baseline_y), line, font=font, fill=fill_color)

        current_y += line_h + line_gap


def calculate_subtitle_position(
    block_width: int,
    total_height: int,
    frame_width: int,
    frame_height: int,
    layout: SubtitleLayout,
) -> tuple[int, int]:
    """Calculate the X, Y position for a subtitle text block.

    Default positioning is centred horizontally and placed at the
    bottom of the frame (above *margin_bottom*).

    Args:
        block_width:  Width of the text block in pixels.
        total_height: Total height of the text block in pixels.
        frame_width:  Frame width in pixels.
        frame_height: Frame height in pixels.
        layout:       The ``SubtitleLayout`` configuration.

    Returns:
        A ``(x, y)`` tuple for the top-left corner of the text block.

    """
    # Centre horizontally
    x = (frame_width - block_width) // 2

    # Vertical position
    if layout.position == "top":
        y = layout.margin_bottom
    else:
        # Bottom: place above margin_bottom
        y = frame_height - total_height - layout.margin_bottom

    return (x, y)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _subtitle_fill_color(
    color: str,
    opacity: float,
) -> str | tuple[int, int, int, int]:
    """Convert a hex colour to an RGBA tuple if opacity < 1.0.

    Args:
        color:   Hex colour string (e.g. ``"#FFFFFF"``).
        opacity: Alpha multiplier (0.0 to 1.0).

    Returns:
        RGBA tuple if opacity < 1.0, otherwise the original hex string.

    """
    if opacity >= 1.0:
        return color

    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    r = int(color[0:2], 16)
    g = int(color[2:4], 16)
    b = int(color[4:6], 16)
    a = int(255 * opacity)
    return (r, g, b, a)
