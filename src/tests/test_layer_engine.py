"""Tests for layer compositing engine.

Covers:
    1.  composite_layers basic
    2.  composite_layers with multiple layers
    3.  composite_layers ordering
    4.  composite_layers with opacity
    5.  composite_layers with various layer types
    6.  validate_layer_order
    7.  apply_opacity
    8.  sort_layers
    9.  Determinism
    10. Edge cases (empty layers, single layer)
"""

from __future__ import annotations

import pytest
from PIL import Image

from docshort.renderer.frame_models import (
    FrameLayer,
    LayerOrder,
    LayerType,
)
from docshort.renderer.layer_engine import (
    _create_background,
    apply_opacity,
    composite_layers,
    sort_layers,
    validate_layer_order,
)

# =======================================================================
# Helpers
# =======================================================================


def _make_image(
    width: int = 50,
    height: int = 50,
    color: tuple[int, int, int, int] = (255, 0, 0, 255),
) -> Image.Image:
    """Create a simple RGBA test image."""
    return Image.new("RGBA", (width, height), color)


def _make_layer(
    layer_type: LayerType | str = LayerType.IMAGE,
    order: LayerOrder | int | str = LayerOrder.FOREGROUND,
    z_index: int = 0,
    image: Image.Image | None = None,
    position: tuple[int, int] = (0, 0),
    size: tuple[int, int] | None = None,
    opacity: float = 1.0,
) -> FrameLayer:
    """Create a FrameLayer with defaults."""
    if image is None:
        image = _make_image()
    return FrameLayer(
        layer_type=layer_type,
        order=order,
        z_index=z_index,
        image=image,
        position=position,
        size=size,
        opacity=opacity,
    )


# =======================================================================
# _create_background
# =======================================================================


class TestCreateBackground:
    """Internal background frame creation."""

    def test_default_color(self) -> None:
        img = _create_background(100, 50)
        assert img.size == (100, 50)
        assert img.mode == "RGBA"

    def test_custom_color(self) -> None:
        img = _create_background(10, 10, "#FF0000")
        # Check that it's not black
        pixel = img.getpixel((0, 0))
        assert pixel[0] == 255  # Red

    def test_zero_size(self) -> None:
        # PIL Image.new accepts (0, 0) — still creates an image
        img = _create_background(0, 0)
        assert img.size == (0, 0)


# =======================================================================
# composite_layers
# =======================================================================


class TestCompositeLayersBasic:
    """Basic composition behaviour."""

    def test_empty_layers(self) -> None:
        result = composite_layers(100, 50, [])
        assert result.size == (100, 50)
        assert result.mode == "RGBA"

    def test_single_layer(self) -> None:
        layer = _make_layer()
        result = composite_layers(100, 100, [layer])
        assert result.size == (100, 100)

    def test_background_layer_applied(self) -> None:
        img = _make_image(100, 100, (0, 255, 0, 255))
        layer = _make_layer(
            layer_type=LayerType.BACKGROUND,
            order=LayerOrder.BACKGROUND,
            z_index=0,
            image=img,
        )
        result = composite_layers(100, 100, [layer])
        pixel = result.getpixel((0, 0))
        # Should be green (or composited green)
        assert pixel[1] > 0  # Green channel

    def test_image_layer_composited(self) -> None:
        red_img = _make_image(25, 25, (255, 0, 0, 255))
        layer = _make_layer(image=red_img)
        result = composite_layers(100, 100, [layer])
        pixel = result.getpixel((0, 0))
        assert pixel[0] == 255  # Red
        assert pixel[3] == 255  # Opaque


class TestCompositeLayersOrdering:
    """Layer compositing order."""

    def test_foreground_on_top_of_background(self) -> None:
        bg = _make_image(100, 100, (255, 0, 0, 255))
        fg = _make_image(50, 50, (0, 255, 0, 255))

        bg_layer = _make_layer(
            layer_type=LayerType.BACKGROUND,
            order=LayerOrder.BACKGROUND,
            z_index=0,
            image=bg,
        )
        fg_layer = _make_layer(
            layer_type=LayerType.IMAGE,
            order=LayerOrder.FOREGROUND,
            z_index=1,
            image=fg,
        )

        result = composite_layers(100, 100, [bg_layer, fg_layer])
        # Top-left should be foreground (green)
        pixel = result.getpixel((0, 0))
        assert pixel[1] > 0  # Green
        assert pixel[0] < 255  # Not full red at top-left

    def test_z_index_determines_order(self) -> None:
        blue = _make_image(100, 100, (0, 0, 255, 255))
        red = _make_image(100, 100, (255, 0, 0, 255))

        # z_index=10 should be on top of z_index=0
        bottom = _make_layer(
            layer_type=LayerType.IMAGE,
            order=LayerOrder.FOREGROUND,
            z_index=0,
            image=blue,
        )
        top = _make_layer(
            layer_type=LayerType.IMAGE,
            order=LayerOrder.FOREGROUND,
            z_index=10,
            image=red,
        )

        result = composite_layers(100, 100, [bottom, top])
        pixel = result.getpixel((0, 0))
        # Red (z=10) should be on top
        assert pixel[0] > pixel[2]


class TestCompositeLayersOpacity:
    """Opacity handling during composition."""

    def test_full_opacity(self) -> None:
        img = _make_image(50, 50, (255, 0, 0, 255))
        layer = _make_layer(image=img, opacity=1.0)
        result = composite_layers(100, 100, [layer])
        pixel = result.getpixel((0, 0))
        assert pixel[3] == 255

    def test_half_opacity(self) -> None:
        img = _make_image(50, 50, (255, 0, 0, 255))
        layer = _make_layer(image=img, opacity=0.5)
        result = composite_layers(100, 100, [layer])
        pixel = result.getpixel((0, 0))
        # Should be semi-transparent
        assert 0 < pixel[3] < 255

    def test_zero_opacity(self) -> None:
        img = _make_image(50, 50, (255, 0, 0, 255))
        layer = _make_layer(image=img, opacity=0.0)
        result = composite_layers(100, 100, [layer])
        pixel = result.getpixel((0, 0))
        # Fully transparent layer composited on opaque background:
        # background alpha remains
        assert pixel[3] == 255
        assert pixel[0] == 0  # Background is black (default)


class TestCompositeLayersLayerTypes:
    """Handling of different layer types."""

    def test_text_layer_skipped(self) -> None:
        """Text layers are not composited (handled by text_renderer)."""
        img = _make_image(50, 50, (255, 0, 0, 255))
        layer = _make_layer(
            layer_type=LayerType.TEXT,
            image=img,
        )
        result = composite_layers(100, 100, [layer])
        # Text layer should be skipped; background is opaque black
        pixel = result.getpixel((0, 0))
        assert pixel == (0, 0, 0, 255)

    def test_subtitle_layer_skipped(self) -> None:
        img = _make_image(50, 50, (255, 0, 0, 255))
        layer = _make_layer(
            layer_type=LayerType.SUBTITLE,
            image=img,
        )
        result = composite_layers(100, 100, [layer])
        pixel = result.getpixel((0, 0))
        assert pixel == (0, 0, 0, 255)

    def test_mixed_layer_types(self) -> None:
        bg = _make_image(100, 100, (0, 0, 255, 255))
        overlay = _make_image(50, 50, (255, 255, 0, 255))

        layers = [
            _make_layer(
                layer_type=LayerType.BACKGROUND,
                order=LayerOrder.BACKGROUND,
                z_index=0,
                image=bg,
            ),
            _make_layer(
                layer_type=LayerType.IMAGE,
                order=LayerOrder.FOREGROUND,
                z_index=1,
                image=overlay,
            ),
            _make_layer(
                layer_type=LayerType.OVERLAY,
                order=LayerOrder.OVERLAY,
                z_index=2,
                image=overlay,
            ),
        ]
        result = composite_layers(100, 100, layers)
        assert result.size == (100, 100)
        assert result.mode == "RGBA"


class TestCompositeLayersEdgeCases:
    """Edge case handling."""

    def test_layer_without_image_skipped(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, image=None)
        result = composite_layers(100, 100, [layer])
        assert result.size == (100, 100)

    def test_layer_positioned_offscreen(self) -> None:
        """Layer positioned outside the frame should not cause errors."""
        img = _make_image(50, 50)
        layer = _make_layer(image=img, position=(200, 200))
        result = composite_layers(100, 100, [layer])
        assert result.size == (100, 100)

    def test_layer_resized(self) -> None:
        img = _make_image(100, 100, (255, 0, 0, 255))
        layer = _make_layer(image=img, size=(20, 20))
        result = composite_layers(100, 100, [layer])
        assert result.size == (100, 100)


# =======================================================================
# validate_layer_order
# =======================================================================


class TestValidateLayerOrder:
    """Layer order validation."""

    def test_valid_order(self) -> None:
        layers = [
            _make_layer(layer_type=LayerType.BACKGROUND, order=LayerOrder.BACKGROUND, z_index=0),
            _make_layer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, z_index=1),
        ]
        # Should not raise
        validate_layer_order(layers)

    def test_duplicate_z_index_and_type(self) -> None:
        layers = [
            _make_layer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, z_index=5),
            _make_layer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, z_index=5),
        ]
        with pytest.raises(ValueError, match="Duplicate"):
            validate_layer_order(layers)

    def test_background_z_index_too_high(self) -> None:
        layers = [
            _make_layer(
                layer_type=LayerType.BACKGROUND,
                order=LayerOrder.BACKGROUND,
                z_index=1000,
            ),
        ]
        with pytest.raises(ValueError, match=r"BACKGROUND.*z_index"):
            validate_layer_order(layers)

    def test_empty_layers_valid(self) -> None:
        validate_layer_order([])

    def test_same_z_index_different_type_valid(self) -> None:
        layers = [
            _make_layer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, z_index=5),
            _make_layer(layer_type=LayerType.OVERLAY, order=LayerOrder.FOREGROUND, z_index=5),
        ]
        # Same z_index but different layer_type — ok
        validate_layer_order(layers)


# =======================================================================
# apply_opacity
# =======================================================================


class TestApplyOpacity:
    """Alpha multiplier application."""

    def test_full_opacity_unchanged(self) -> None:
        img = Image.new("RGBA", (10, 10), (255, 0, 0, 200))
        result = apply_opacity(img, 1.0)
        pixel = result.getpixel((0, 0))
        assert pixel[3] == 200  # Alpha unchanged

    def test_full_opacity_rgb_to_rgba(self) -> None:
        img = Image.new("RGB", (10, 10), (255, 0, 0))
        result = apply_opacity(img, 1.0)
        assert result.mode == "RGBA"

    def test_zero_opacity(self) -> None:
        img = Image.new("RGBA", (10, 10), (255, 0, 0, 200))
        result = apply_opacity(img, 0.0)
        pixel = result.getpixel((0, 0))
        assert pixel[3] == 0

    def test_half_opacity(self) -> None:
        img = Image.new("RGBA", (10, 10), (255, 0, 0, 200))
        result = apply_opacity(img, 0.5)
        pixel = result.getpixel((0, 0))
        # 200 * 0.5 = 100
        assert pixel[3] == 100

    def test_quarter_opacity(self) -> None:
        img = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
        result = apply_opacity(img, 0.25)
        pixel = result.getpixel((0, 0))
        # 255 * 0.25 = 63.75 -> 63 (integer truncation from point)
        assert pixel[3] > 0
        assert pixel[3] <= 64

    def test_rgb_input_converted(self) -> None:
        img = Image.new("RGB", (10, 10), (255, 0, 0))
        result = apply_opacity(img, 0.5)
        assert result.mode == "RGBA"

    def test_deterministic(self) -> None:
        img = Image.new("RGBA", (10, 10), (100, 150, 200, 180))
        r1 = apply_opacity(img, 0.7)
        r2 = apply_opacity(img, 0.7)
        assert r1.tobytes() == r2.tobytes()

    def test_does_not_mutate_original(self) -> None:
        img = Image.new("RGBA", (10, 10), (255, 0, 0, 200))
        original_bytes = img.tobytes()
        apply_opacity(img, 0.5)
        assert img.tobytes() == original_bytes


# =======================================================================
# sort_layers
# =======================================================================


class TestSortLayers:
    """Layer sorting."""

    def test_sorts_by_z_index(self) -> None:
        layers = [
            _make_layer(z_index=10),
            _make_layer(z_index=5),
            _make_layer(z_index=0),
        ]
        sorted_layers = sort_layers(layers)
        z_indices = [layer.z_index for layer in sorted_layers]
        assert z_indices == [0, 5, 10]

    def test_sorts_by_type_when_z_index_equal(self) -> None:
        layers = [
            _make_layer(layer_type=LayerType.OVERLAY, z_index=5),
            _make_layer(layer_type=LayerType.IMAGE, z_index=5),
            _make_layer(layer_type=LayerType.BACKGROUND, z_index=5),
        ]
        sorted_layers = sort_layers(layers)
        types = [layer.layer_type for layer in sorted_layers]
        assert types == [
            LayerType.BACKGROUND,
            LayerType.IMAGE,
            LayerType.OVERLAY,
        ]

    def test_deterministic(self) -> None:
        layers = [
            _make_layer(z_index=3, image=_make_image(10, 10, (255, 0, 0, 255))),
            _make_layer(z_index=1, image=_make_image(10, 10, (0, 255, 0, 255))),
            _make_layer(z_index=2, image=_make_image(10, 10, (0, 0, 255, 255))),
        ]
        r1 = sort_layers(layers)
        r2 = sort_layers(layers)
        assert r1 == r2

    def test_empty_list(self) -> None:
        assert sort_layers([]) == []

    def test_single_layer(self) -> None:
        layer = _make_layer(z_index=5)
        assert sort_layers([layer]) == [layer]

    def test_does_not_mutate_input(self) -> None:
        layers = [
            _make_layer(z_index=10),
            _make_layer(z_index=0),
        ]
        original = list(layers)
        sort_layers(layers)
        assert layers == original


# =======================================================================
# Determinism
# =======================================================================


class TestDeterminism:
    """All operations are deterministic."""

    def test_composite_layers_deterministic(self) -> None:
        img = _make_image(50, 50, (255, 0, 0, 255))
        layers = [
            _make_layer(z_index=1, image=img),
            _make_layer(z_index=0, image=Image.new("RGBA", (50, 50), (0, 255, 0, 255))),
        ]
        r1 = composite_layers(100, 100, layers)
        r2 = composite_layers(100, 100, layers)
        assert r1.tobytes() == r2.tobytes()

    def test_multiple_calls_same_result(self) -> None:
        img = _make_image(30, 30, (128, 128, 128, 255))
        layer = _make_layer(image=img, opacity=0.8)
        results = [composite_layers(100, 100, [layer]) for _ in range(5)]
        for i in range(1, len(results)):
            assert results[0].tobytes() == results[i].tobytes()
