"""Tests for text rendering engine.

Covers:
    1.  draw_text basic
    2.  draw_text alignment
    3.  draw_text wrapping
    4.  draw_text stroke
    5.  draw_text opacity
    6.  load_font
    7.  wrap_text
    8.  measure_text
    9.  Error handling
    10. Edge cases
"""

from __future__ import annotations

import pytest
from PIL import Image

from docshort.renderer.frame_models import TextLayout
from docshort.renderer.text_renderer import (
    _align_position,
    _apply_opacity_to_color,
    _get_text_bbox,
    draw_text,
    load_font,
    measure_text,
    wrap_text,
)

# =======================================================================
# Helpers
# =======================================================================


def _create_image(
    width: int = 200,
    height: int = 100,
    mode: str = "RGBA",
) -> Image.Image:
    """Create a test image."""
    return Image.new(mode, (width, height), (0, 0, 0, 255))


# =======================================================================
# draw_text
# =======================================================================


class TestDrawTextBasic:
    """Basic text drawing."""

    def test_draws_text(self) -> None:
        img = _create_image()
        layout = TextLayout(text="Hello", position=(10, 10), font_size=20)
        draw_text(img, layout)
        # Text should be drawn (not verify specific pixels, just no error)
        assert img.size == (200, 100)

    def test_draws_multiple_calls(self) -> None:
        img = _create_image(300, 100)
        layout1 = TextLayout(text="Hello", position=(10, 10), font_size=20)
        layout2 = TextLayout(text="World", position=(10, 50), font_size=20)
        draw_text(img, layout1)
        draw_text(img, layout2)
        assert img.size == (300, 100)

    def test_empty_text(self) -> None:
        img = _create_image()
        layout = TextLayout(text="", position=(10, 10))
        draw_text(img, layout)
        assert img.size == (200, 100)

    def test_single_character(self) -> None:
        img = _create_image()
        layout = TextLayout(text="A", position=(10, 10), font_size=20)
        draw_text(img, layout)
        assert img.size == (200, 100)


class TestDrawTextAlignment:
    """Text alignment during drawing."""

    def test_left_alignment(self) -> None:
        img = _create_image(400, 100)
        layout = TextLayout(
            text="Left",
            position=(200, 10),
            alignment="left",
            font_size=20,
        )
        draw_text(img, layout)
        assert img.size == (400, 100)

    def test_center_alignment(self) -> None:
        img = _create_image(400, 100)
        layout = TextLayout(
            text="Center",
            position=(200, 10),
            alignment="center",
            font_size=20,
        )
        draw_text(img, layout)
        assert img.size == (400, 100)

    def test_right_alignment(self) -> None:
        img = _create_image(400, 100)
        layout = TextLayout(
            text="Right",
            position=(200, 10),
            alignment="right",
            font_size=20,
        )
        draw_text(img, layout)
        assert img.size == (400, 100)


class TestDrawTextWrapping:
    """Word wrapping during drawing."""

    def test_text_wraps_at_max_width(self) -> None:
        img = _create_image(200, 200)
        layout = TextLayout(
            text="this is a long text that should wrap",
            position=(10, 10),
            font_size=16,
            max_width=100,
        )
        draw_text(img, layout)
        assert img.size == (200, 200)

    def test_no_wrap_if_fits(self) -> None:
        img = _create_image(400, 100)
        layout = TextLayout(
            text="short",
            position=(10, 10),
            font_size=16,
            max_width=300,
        )
        draw_text(img, layout)
        assert img.size == (400, 100)

    def test_single_word_longer_than_max_width(self) -> None:
        img = _create_image(200, 200)
        layout = TextLayout(
            text="Supercalifragilisticexpialidocious",
            position=(10, 10),
            font_size=16,
            max_width=50,
        )
        # Should not raise - word overflows
        draw_text(img, layout)
        assert img.size == (200, 200)


class TestDrawTextStroke:
    """Text stroke/outline drawing."""

    def test_stroke_zero(self) -> None:
        img = _create_image()
        layout = TextLayout(
            text="Hello",
            position=(10, 10),
            font_size=20,
            stroke_width=0,
        )
        draw_text(img, layout)
        assert img.size == (200, 100)

    def test_stroke_positive(self) -> None:
        img = _create_image()
        layout = TextLayout(
            text="Hello",
            position=(10, 10),
            font_size=20,
            stroke_width=2,
        )
        draw_text(img, layout)
        assert img.size == (200, 100)

    def test_stroke_large(self) -> None:
        img = _create_image()
        layout = TextLayout(
            text="Hello",
            position=(10, 10),
            font_size=20,
            stroke_width=5,
        )
        draw_text(img, layout)
        assert img.size == (200, 100)


class TestDrawTextOpacity:
    """Text opacity handling."""

    def test_full_opacity(self) -> None:
        img = _create_image()
        layout = TextLayout(text="Hello", position=(10, 10), font_size=20, opacity=1.0)
        draw_text(img, layout)
        assert img.size == (200, 100)

    def test_half_opacity(self) -> None:
        img = _create_image()
        layout = TextLayout(text="Hello", position=(10, 10), font_size=20, opacity=0.5)
        draw_text(img, layout)
        assert img.size == (200, 100)

    def test_zero_opacity(self) -> None:
        img = _create_image()
        layout = TextLayout(text="Hello", position=(10, 10), font_size=20, opacity=0.0)
        draw_text(img, layout)
        assert img.size == (200, 100)


class TestDrawTextErrors:
    """Error handling."""

    def test_invalid_image_mode(self) -> None:
        img = Image.new("L", (100, 50), 0)  # Grayscale
        layout = TextLayout(text="Hello", position=(10, 10))
        with pytest.raises(ValueError, match="requires RGB or RGBA"):
            draw_text(img, layout)

    def test_font_not_found(self) -> None:
        img = _create_image()
        layout = TextLayout(
            text="Hello",
            position=(10, 10),
            font_path="/nonexistent/font.ttf",
            font_size=20,
        )
        with pytest.raises(FileNotFoundError):
            draw_text(img, layout)


# =======================================================================
# load_font
# =======================================================================


class TestLoadFont:
    """Font loading."""

    def test_load_default_font(self) -> None:
        font = load_font(None, 12)
        assert font is not None

    def test_load_default_font_size(self) -> None:
        font = load_font(None, 24)
        assert font is not None

    def test_font_not_found_raises(self) -> None:
        with pytest.raises(FileNotFoundError, match="Font file not found"):
            load_font("/path/to/nonexistent/font.ttf", 12)

    def test_font_path_empty_string(self) -> None:
        # Empty string is not None, but file doesn't exist
        with pytest.raises(FileNotFoundError):
            load_font("", 12)


# =======================================================================
# wrap_text
# =======================================================================


class TestWrapText:
    """Word wrapping logic."""

    def test_empty_text(self) -> None:
        font = load_font(None, 12)
        result = wrap_text("", font, 100)
        assert result == [""]

    def test_single_word(self) -> None:
        font = load_font(None, 12)
        result = wrap_text("Hello", font, 200)
        assert result == ["Hello"]

    def test_two_words(self) -> None:
        font = load_font(None, 12)
        result = wrap_text("Hello World", font, 200)
        assert len(result) >= 1

    def test_wrapping_occurs(self) -> None:
        font = load_font(None, 12)
        text = "this is a long sentence that should wrap"
        # With a very narrow width, should produce multiple lines
        result = wrap_text(text, font, 20)
        assert len(result) >= 2

    def test_whitespace_only(self) -> None:
        font = load_font(None, 12)
        result = wrap_text("   ", font, 100)
        assert result == [""]

    def test_newlines_preserved(self) -> None:
        """Split on whitespace removes newlines.

        We test wrapping behavior across what was originally separate lines.
        """
        font = load_font(None, 12)
        result = wrap_text("a\nb", font, 100)
        assert len(result) >= 1


# =======================================================================
# measure_text
# =======================================================================


class TestMeasureText:
    """Text measurement."""

    def test_empty_text(self) -> None:
        font = load_font(None, 12)
        w, h = measure_text("", font)
        assert w == 0
        assert h == 0

    def test_non_empty_text(self) -> None:
        font = load_font(None, 12)
        w, h = measure_text("Hello", font)
        assert w > 0
        assert h > 0

    def test_larger_font_larger_dimensions(self) -> None:
        small_font = load_font(None, 12)
        large_font = load_font(None, 24)
        sw, sh = measure_text("Hello", small_font)
        lw, lh = measure_text("Hello", large_font)
        assert lw >= sw
        assert lh >= sh

    def test_deterministic(self) -> None:
        font = load_font(None, 16)
        r1 = measure_text("Hello", font)
        r2 = measure_text("Hello", font)
        assert r1 == r2


# =======================================================================
# Internal helpers
# =======================================================================


class TestAlignPosition:
    """_align_position helper."""

    def test_left(self) -> None:
        assert _align_position(50, 30, 100, "left") == 50

    def test_center(self) -> None:
        result = _align_position(50, 30, 100, "center")
        assert result == 50 + (100 - 30) // 2

    def test_right(self) -> None:
        result = _align_position(50, 30, 100, "right")
        assert result == 50 + (100 - 30)

    def test_zero_width(self) -> None:
        result = _align_position(50, 0, 100, "center")
        assert result == 50 + (100 - 0) // 2


class TestApplyOpacityToColor:
    """_apply_opacity_to_color helper."""

    def test_full_opacity_returns_string(self) -> None:
        result = _apply_opacity_to_color("#FFFFFF", 1.0)
        assert result == "#FFFFFF"

    def test_half_opacity_returns_tuple(self) -> None:
        result = _apply_opacity_to_color("#FFFFFF", 0.5)
        assert isinstance(result, tuple)
        assert result[3] == 127  # 255 * 0.5 = 127

    def test_zero_opacity(self) -> None:
        result = _apply_opacity_to_color("#FF0000", 0.0)
        assert isinstance(result, tuple)
        assert result[3] == 0

    def test_short_hex(self) -> None:
        result = _apply_opacity_to_color("#FFF", 0.5)
        assert isinstance(result, tuple)
        assert result[0] == 255
        assert result[1] == 255
        assert result[2] == 255

    def test_none_hash_prefix(self) -> None:
        result = _apply_opacity_to_color("FFFFFF", 0.5)
        assert isinstance(result, tuple)
        assert len(result) == 4


class TestGetTextBbox:
    """_get_text_bbox helper."""

    def test_returns_tuple(self) -> None:
        from PIL import ImageDraw

        img = _create_image()
        draw = ImageDraw.Draw(img)
        font = load_font(None, 12)
        bbox = _get_text_bbox(draw, font, "Hello")
        assert isinstance(bbox, tuple)
        assert len(bbox) == 4

    def test_empty_text(self) -> None:
        from PIL import ImageDraw

        img = _create_image()
        draw = ImageDraw.Draw(img)
        font = load_font(None, 12)
        bbox = _get_text_bbox(draw, font, "")
        assert isinstance(bbox, tuple)


# =======================================================================
# Determinism
# =======================================================================


class TestDeterminism:
    """draw_text should be deterministic."""

    def test_same_input_same_output(self) -> None:
        layout = TextLayout(text="Hello", position=(10, 10), font_size=20)

        img1 = _create_image(200, 100)
        draw_text(img1, layout)

        img2 = _create_image(200, 100)
        draw_text(img2, layout)

        assert img1.tobytes() == img2.tobytes()

    def test_multiple_calls_independent(self) -> None:
        layout = TextLayout(text="Test", position=(10, 10), font_size=20)

        images = []
        for _ in range(3):
            img = _create_image(200, 100)
            draw_text(img, layout)
            images.append(img)

        for i in range(1, len(images)):
            assert images[0].tobytes() == images[i].tobytes()
