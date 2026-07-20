"""Tests for subtitle rendering engine.

Covers:
    1.  draw_subtitles basic
    2.  draw_subtitles multiline
    3.  draw_subtitles positioning
    4.  draw_subtitles alignment
    5.  draw_subtitles margins
    6.  calculate_subtitle_position
    7.  Error handling
    8.  Edge cases
    9.  Determinism
"""

from __future__ import annotations

from typing import Any

import pytest
from PIL import Image

from docshort.renderer.frame_models import SubtitleLayout
from docshort.renderer.subtitle_renderer import (
    _subtitle_fill_color,
    calculate_subtitle_position,
    draw_subtitles,
)

# =======================================================================
# Helpers
# =======================================================================


def _create_image(
    width: int = 640,
    height: int = 480,
    mode: str = "RGBA",
) -> Image.Image:
    """Create a test image."""
    return Image.new(mode, (width, height), (0, 0, 0, 255))


def _make_layout(
    text: str = "Hello World",
    font_size: int = 24,
    alignment: str = "center",
    position: str = "bottom",
    margin_bottom: int = 40,
    margin_sides: int = 40,
    opacity: float = 1.0,
    **kwargs: Any,
) -> SubtitleLayout:
    """Create a SubtitleLayout with defaults."""
    return SubtitleLayout(
        text=text,
        font_size=font_size,
        alignment=alignment,
        position=position,
        margin_bottom=margin_bottom,
        margin_sides=margin_sides,
        opacity=opacity,
        **kwargs,
    )


# =======================================================================
# draw_subtitles
# =======================================================================


class TestDrawSubtitlesBasic:
    """Basic subtitle drawing."""

    def test_draws_single_line(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Hello World")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_draws_multi_line(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Line 1\nLine 2\nLine 3")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_empty_text(self) -> None:
        img = _create_image()
        layout = _make_layout(text="")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_single_character(self) -> None:
        img = _create_image()
        layout = _make_layout(text="A")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_long_text(self) -> None:
        img = _create_image(1920, 1080)
        layout = _make_layout(text="Long subtitle text that might wrap across lines")
        draw_subtitles(img, layout)
        assert img.size == (1920, 1080)


class TestDrawSubtitlesPositioning:
    """Subtitle positioning."""

    def test_bottom_position_default(self) -> None:
        img = _create_image(400, 300)
        layout = _make_layout(text="Bottom", position="bottom")
        draw_subtitles(img, layout)
        assert img.size == (400, 300)

    def test_top_position(self) -> None:
        img = _create_image(400, 300)
        layout = _make_layout(text="Top", position="top")
        draw_subtitles(img, layout)
        assert img.size == (400, 300)

    def test_different_margins(self) -> None:
        img = _create_image(400, 300)
        layout = _make_layout(text="Margins", margin_bottom=80, margin_sides=60)
        draw_subtitles(img, layout)
        assert img.size == (400, 300)

    def test_zero_margins(self) -> None:
        img = _create_image(400, 300)
        layout = _make_layout(text="NoMargin", margin_bottom=0, margin_sides=0)
        draw_subtitles(img, layout)
        assert img.size == (400, 300)


class TestDrawSubtitlesAlignment:
    """Subtitle alignment."""

    def test_center_alignment(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Center", alignment="center")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_left_alignment(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Left", alignment="left")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_right_alignment(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Right", alignment="right")
        draw_subtitles(img, layout)
        assert img.size == (640, 480)


class TestDrawSubtitlesOpacity:
    """Subtitle opacity."""

    def test_full_opacity(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Opaque", opacity=1.0)
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_half_opacity(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Semi", opacity=0.5)
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_zero_opacity(self) -> None:
        img = _create_image()
        layout = _make_layout(text="Invisible", opacity=0.0)
        draw_subtitles(img, layout)
        assert img.size == (640, 480)


class TestDrawSubtitlesStroke:
    """Subtitle stroke."""

    def test_no_stroke(self) -> None:
        img = _create_image()
        layout = _make_layout(text="NoStroke", stroke_width=0)
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_with_stroke(self) -> None:
        img = _create_image()
        layout = _make_layout(text="WithStroke", stroke_width=3)
        draw_subtitles(img, layout)
        assert img.size == (640, 480)

    def test_custom_stroke_color(self) -> None:
        img = _create_image()
        layout = _make_layout(
            text="CustomStroke",
            stroke_color="#FF0000",
            stroke_width=2,
        )
        draw_subtitles(img, layout)
        assert img.size == (640, 480)


class TestDrawSubtitlesErrors:
    """Error handling."""

    def test_invalid_image_mode(self) -> None:
        img = Image.new("L", (100, 50), 0)  # Grayscale
        layout = _make_layout(text="Hello")
        with pytest.raises(ValueError, match="requires RGB or RGBA"):
            draw_subtitles(img, layout)


# =======================================================================
# calculate_subtitle_position
# =======================================================================


class TestCalculateSubtitlePosition:
    """Position calculation."""

    def _make_layout(self, **kwargs: Any) -> SubtitleLayout:
        return SubtitleLayout(text="test", **kwargs)

    def test_bottom_center_defaults(self) -> None:
        layout = self._make_layout()
        x, y = calculate_subtitle_position(
            block_width=200,
            total_height=50,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        # Centered: (640 - 200) / 2 = 220
        assert x == 220
        # Bottom: 480 - 50 - 40 = 390
        assert y == 390

    def test_top_position(self) -> None:
        layout = self._make_layout(position="top")
        x, y = calculate_subtitle_position(
            block_width=200,
            total_height=50,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        assert x == 220
        assert y == 40  # margin_bottom used as top margin

    def test_custom_margin_bottom(self) -> None:
        layout = self._make_layout(margin_bottom=100)
        _, y = calculate_subtitle_position(
            block_width=200,
            total_height=50,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        assert y == 480 - 50 - 100  # = 330

    def test_custom_margin_sides(self) -> None:
        # margin_sides doesn't affect position in this function
        # (it's applied as clamp in draw_subtitles)
        layout = self._make_layout(margin_sides=100)
        x, _ = calculate_subtitle_position(
            block_width=200,
            total_height=50,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        assert x == 220

    def test_large_block(self) -> None:
        layout = self._make_layout()
        x, y = calculate_subtitle_position(
            block_width=600,
            total_height=400,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        assert x == (640 - 600) // 2  # = 20
        assert y == 480 - 400 - 40  # = 40

    def test_tiny_block(self) -> None:
        layout = self._make_layout()
        x, y = calculate_subtitle_position(
            block_width=10,
            total_height=5,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        assert x == (640 - 10) // 2
        assert y == 480 - 5 - 40

    def test_left_alignment_x_position(self) -> None:
        """Left alignment is handled in draw_subtitles.

        Position calculation still returns center X.
        """
        layout = self._make_layout(alignment="left")
        x, _ = calculate_subtitle_position(
            block_width=200,
            total_height=50,
            frame_width=640,
            frame_height=480,
            layout=layout,
        )
        # X is still centered (alignment is applied per-line in draw)
        assert x == 220

    def test_deterministic(self) -> None:
        layout = self._make_layout()
        r1 = calculate_subtitle_position(200, 50, 640, 480, layout)
        r2 = calculate_subtitle_position(200, 50, 640, 480, layout)
        assert r1 == r2


# =======================================================================
# Internal helpers
# =======================================================================


class TestSubtitleFillColor:
    """_subtitle_fill_color helper."""

    def test_full_opacity_returns_string(self) -> None:
        result = _subtitle_fill_color("#FFFFFF", 1.0)
        assert result == "#FFFFFF"

    def test_half_opacity_returns_tuple(self) -> None:
        result = _subtitle_fill_color("#FFFFFF", 0.5)
        assert isinstance(result, tuple)
        assert result[3] == 127

    def test_zero_opacity(self) -> None:
        result = _subtitle_fill_color("#FFFFFF", 0.0)
        assert isinstance(result, tuple)
        assert result[3] == 0

    def test_short_hex(self) -> None:
        result = _subtitle_fill_color("#FFF", 0.5)
        assert isinstance(result, tuple)
        assert result[0] == 255

    def test_no_hash_prefix(self) -> None:
        result = _subtitle_fill_color("FF0000", 0.5)
        assert isinstance(result, tuple)
        assert result[0] == 255
        assert result[1] == 0
        assert result[2] == 0


# =======================================================================
# Determinism
# =======================================================================


class TestDeterminism:
    """Subtitle rendering is deterministic."""

    def test_same_input_same_output(self) -> None:
        layout = _make_layout(text="Test Subtitle")

        img1 = _create_image()
        draw_subtitles(img1, layout)

        img2 = _create_image()
        draw_subtitles(img2, layout)

        assert img1.tobytes() == img2.tobytes()

    def test_multiple_calls_independent(self) -> None:
        layout = _make_layout(text="Multi Test")

        images = []
        for _ in range(3):
            img = _create_image()
            draw_subtitles(img, layout)
            images.append(img)

        for i in range(1, len(images)):
            assert images[0].tobytes() == images[i].tobytes()
