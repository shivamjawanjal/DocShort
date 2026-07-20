"""Tests for frame composition data models.

Covers:
    1.  LayerType enum
    2.  LayerOrder enum
    3.  FrameLayer construction
    4.  FrameLayer field validation
    5.  FrameLayer to_dict / from_dict
    6.  TextLayout construction
    7.  TextLayout field validation
    8.  TextLayout to_dict / from_dict
    9.  SubtitleLayout construction
    10. SubtitleLayout field validation
    11. SubtitleLayout to_dict / from_dict
    12. FrameComposition construction
    13. FrameComposition field validation
    14. FrameComposition to_dict / from_dict
    15. RenderedFrame construction
    16. RenderedFrame field validation
    17. RenderedFrame to_dict / from_dict
    18. Immutability (all frozen dataclasses)
    19. Architecture boundaries (no forbidden imports)
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
from PIL import Image

from docshort.renderer.frame_models import (
    FrameComposition,
    FrameLayer,
    LayerOrder,
    LayerType,
    RenderedFrame,
    SubtitleLayout,
    TextLayout,
)

# =======================================================================
# LayerType enum
# =======================================================================


class TestLayerType:
    """LayerType enum values and properties."""

    def test_values(self) -> None:
        assert LayerType.BACKGROUND.value == "background"
        assert LayerType.IMAGE.value == "image"
        assert LayerType.TEXT.value == "text"
        assert LayerType.SUBTITLE.value == "subtitle"
        assert LayerType.OVERLAY.value == "overlay"

    def test_unique_values(self) -> None:
        values = [e.value for e in LayerType]
        assert len(values) == len(set(values))

    def test_from_string(self) -> None:
        assert LayerType("background") == LayerType.BACKGROUND
        assert LayerType("image") == LayerType.IMAGE
        assert LayerType("text") == LayerType.TEXT
        assert LayerType("subtitle") == LayerType.SUBTITLE
        assert LayerType("overlay") == LayerType.OVERLAY

    def test_invalid_string_raises(self) -> None:
        with pytest.raises(ValueError):
            LayerType("invalid_type")


# =======================================================================
# LayerOrder enum
# =======================================================================


class TestLayerOrder:
    """LayerOrder enum values and properties."""

    def test_values(self) -> None:
        assert LayerOrder.BACKGROUND.value == 0
        assert LayerOrder.FOREGROUND.value == 1000
        assert LayerOrder.OVERLAY.value == 2000

    def test_unique_values(self) -> None:
        values = [e.value for e in LayerOrder]
        assert len(values) == len(set(values))

    def test_int_comparison(self) -> None:
        assert LayerOrder.BACKGROUND < LayerOrder.FOREGROUND
        assert LayerOrder.FOREGROUND < LayerOrder.OVERLAY

    def test_from_int(self) -> None:
        assert LayerOrder(0) == LayerOrder.BACKGROUND
        assert LayerOrder(1000) == LayerOrder.FOREGROUND
        assert LayerOrder(2000) == LayerOrder.OVERLAY


# =======================================================================
# FrameLayer
# =======================================================================


class TestFrameLayerConstruction:
    """FrameLayer basic construction and defaults."""

    def test_minimal_construction(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND)
        assert layer.layer_type == LayerType.IMAGE
        assert layer.order == LayerOrder.FOREGROUND
        assert layer.z_index == 0
        assert layer.image is None
        assert layer.position == (0, 0)
        assert layer.size is None
        assert layer.opacity == 1.0
        assert layer.metadata is None

    def test_full_construction(self) -> None:
        img = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
        layer = FrameLayer(
            layer_type=LayerType.OVERLAY,
            order=LayerOrder.OVERLAY,
            z_index=5,
            image=img,
            position=(10, 20),
            size=(50, 50),
            opacity=0.5,
            metadata={"key": "value"},
        )
        assert layer.layer_type == LayerType.OVERLAY
        assert layer.order == LayerOrder.OVERLAY
        assert layer.z_index == 5
        assert layer.image is img
        assert layer.position == (10, 20)
        assert layer.size == (50, 50)
        assert layer.opacity == 0.5
        assert layer.metadata == {"key": "value"}

    def test_string_layer_type(self) -> None:
        layer = FrameLayer(layer_type="image", order=LayerOrder.FOREGROUND)
        assert layer.layer_type == LayerType.IMAGE

    def test_string_order(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order="FOREGROUND")
        assert layer.order == LayerOrder.FOREGROUND

    def test_int_order(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=1000)
        assert layer.order == LayerOrder.FOREGROUND

    def test_default_z_index(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.BACKGROUND)
        assert layer.z_index == 0


class TestFrameLayerValidation:
    """FrameLayer field validation."""

    def test_invalid_opacity_negative(self) -> None:
        with pytest.raises(ValueError, match=r"opacity.*in.*0.0.*1.0"):
            FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, opacity=-0.1)

    def test_invalid_opacity_over_one(self) -> None:
        with pytest.raises(ValueError, match=r"opacity.*in.*0.0.*1.0"):
            FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, opacity=1.5)

    def test_opacity_boundaries(self) -> None:
        layer0 = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, opacity=0.0)
        assert layer0.opacity == 0.0
        layer1 = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, opacity=1.0)
        assert layer1.opacity == 1.0

    def test_invalid_z_index_negative(self) -> None:
        with pytest.raises(ValueError, match="z_index"):
            FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, z_index=-1)

    def test_invalid_size_negative_width(self) -> None:
        with pytest.raises(ValueError, match="size"):
            FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, size=(-1, 100))

    def test_invalid_size_negative_height(self) -> None:
        with pytest.raises(ValueError, match="size"):
            FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, size=(100, -1))


class TestFrameLayerImmutability:
    """FrameLayer frozen dataclass immutability."""

    def test_cannot_modify_layer_type(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND)
        with pytest.raises(FrozenInstanceError):
            layer.layer_type = LayerType.TEXT  # type: ignore[misc]

    def test_cannot_modify_position(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND)
        with pytest.raises(FrozenInstanceError):
            layer.position = (100, 100)  # type: ignore[misc]

    def test_cannot_modify_opacity(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND)
        with pytest.raises(FrozenInstanceError):
            layer.opacity = 0.5  # type: ignore[misc]


class TestFrameLayerSerialization:
    """FrameLayer to_dict / from_dict."""

    def test_to_dict_minimal(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND)
        d = layer.to_dict()
        assert d["layer_type"] == "image"
        assert d["order"] == 1000
        assert d["z_index"] == 0
        assert d["position"] == [0, 0]
        assert d["opacity"] == 1.0

    def test_to_dict_with_image(self) -> None:
        img = Image.new("RGBA", (10, 10))
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND, image=img)
        d = layer.to_dict()
        assert d["image"] == "<PIL.Image>"

    def test_to_dict_with_size(self) -> None:
        layer = FrameLayer(
            layer_type=LayerType.IMAGE,
            order=LayerOrder.FOREGROUND,
            size=(50, 50),
        )
        d = layer.to_dict()
        assert d["size"] == [50, 50]

    def test_to_dict_with_metadata(self) -> None:
        layer = FrameLayer(
            layer_type=LayerType.IMAGE,
            order=LayerOrder.FOREGROUND,
            metadata={"key": "value"},
        )
        d = layer.to_dict()
        assert d["metadata"] == {"key": "value"}

    def test_from_dict_minimal(self) -> None:
        d = {"layer_type": "image", "order": 1000}
        layer = FrameLayer.from_dict(d)
        assert layer.layer_type == LayerType.IMAGE
        assert layer.order == LayerOrder(1000)
        assert layer.z_index == 0
        assert layer.position == (0, 0)
        assert layer.opacity == 1.0

    def test_from_dict_full(self) -> None:
        d = {
            "layer_type": "overlay",
            "order": 2000,
            "z_index": 5,
            "position": [10, 20],
            "opacity": 0.5,
            "size": [50, 50],
            "metadata": {"key": "val"},
        }
        layer = FrameLayer.from_dict(d)
        assert layer.layer_type == LayerType.OVERLAY
        assert layer.order == LayerOrder.OVERLAY
        assert layer.z_index == 5
        assert layer.position == (10, 20)
        assert layer.opacity == 0.5
        assert layer.size == (50, 50)

    def test_round_trip(self) -> None:
        original = FrameLayer(
            layer_type=LayerType.IMAGE,
            order=LayerOrder.FOREGROUND,
            z_index=3,
            position=(15, 25),
            opacity=0.8,
            size=(100, 80),
            metadata={"a": 1},
        )
        d = original.to_dict()
        restored = FrameLayer.from_dict(d)
        assert restored.layer_type == original.layer_type
        assert restored.order == original.order
        assert restored.z_index == original.z_index
        assert restored.position == original.position
        assert restored.opacity == original.opacity
        assert restored.size == original.size


# =======================================================================
# TextLayout
# =======================================================================


class TestTextLayoutConstruction:
    """TextLayout basic construction and defaults."""

    def test_minimal(self) -> None:
        layout = TextLayout(text="Hello")
        assert layout.text == "Hello"
        assert layout.font_path is None
        assert layout.font_size == 48
        assert layout.color == "#FFFFFF"
        assert layout.stroke_color == "#000000"
        assert layout.stroke_width == 1
        assert layout.alignment == "center"
        assert layout.opacity == 1.0
        assert layout.position == (0, 0)
        assert layout.max_width is None
        assert layout.rotation == 0.0

    def test_full(self) -> None:
        layout = TextLayout(
            text="Hello World",
            font_path="/path/to/font.ttf",
            font_size=24,
            color="#FF0000",
            stroke_color="#00FF00",
            stroke_width=3,
            alignment="left",
            opacity=0.7,
            position=(100, 200),
            max_width=500,
            rotation=45.0,
        )
        assert layout.text == "Hello World"
        assert layout.font_path == "/path/to/font.ttf"
        assert layout.font_size == 24
        assert layout.color == "#FF0000"
        assert layout.stroke_color == "#00FF00"
        assert layout.stroke_width == 3
        assert layout.alignment == "left"
        assert layout.opacity == 0.7
        assert layout.position == (100, 200)
        assert layout.max_width == 500
        assert layout.rotation == 45.0


class TestTextLayoutValidation:
    """TextLayout field validation."""

    def test_invalid_opacity(self) -> None:
        with pytest.raises(ValueError, match="opacity"):
            TextLayout(text="x", opacity=1.5)

    def test_invalid_opacity_negative(self) -> None:
        with pytest.raises(ValueError, match="opacity"):
            TextLayout(text="x", opacity=-0.1)

    def test_invalid_font_size(self) -> None:
        with pytest.raises(ValueError, match="font_size"):
            TextLayout(text="x", font_size=0)

    def test_negative_stroke_width(self) -> None:
        with pytest.raises(ValueError, match="stroke_width"):
            TextLayout(text="x", stroke_width=-1)

    def test_invalid_alignment(self) -> None:
        with pytest.raises(ValueError, match="alignment"):
            TextLayout(text="x", alignment="top")

    def test_invalid_max_width(self) -> None:
        with pytest.raises(ValueError, match="max_width"):
            TextLayout(text="x", max_width=0)

    def test_valid_alignments(self) -> None:
        for align in ("left", "center", "right"):
            layout = TextLayout(text="x", alignment=align)
            assert layout.alignment == align


class TestTextLayoutSerialization:
    """TextLayout to_dict / from_dict."""

    def test_to_dict(self) -> None:
        layout = TextLayout(
            text="Hello",
            font_size=24,
            alignment="left",
            max_width=500,
        )
        d = layout.to_dict()
        assert d["text"] == "Hello"
        assert d["font_size"] == 24
        assert d["alignment"] == "left"
        assert d["max_width"] == 500

    def test_from_dict(self) -> None:
        d = {
            "text": "World",
            "font_size": 32,
            "alignment": "right",
            "color": "#FF0000",
        }
        layout = TextLayout.from_dict(d)
        assert layout.text == "World"
        assert layout.font_size == 32
        assert layout.alignment == "right"
        assert layout.color == "#FF0000"

    def test_round_trip(self) -> None:
        original = TextLayout(
            text="Test",
            font_size=18,
            alignment="left",
            opacity=0.5,
            position=(10, 20),
            max_width=300,
        )
        d = original.to_dict()
        restored = TextLayout.from_dict(d)
        assert restored == original


# =======================================================================
# SubtitleLayout
# =======================================================================


class TestSubtitleLayoutConstruction:
    """SubtitleLayout basic construction and defaults."""

    def test_minimal(self) -> None:
        layout = SubtitleLayout(text="Hello")
        assert layout.text == "Hello"
        assert layout.font_path is None
        assert layout.font_size == 32
        assert layout.color == "#FFFFFF"
        assert layout.stroke_color == "#000000"
        assert layout.stroke_width == 2
        assert layout.alignment == "center"
        assert layout.position == "bottom"
        assert layout.margin_bottom == 40
        assert layout.margin_sides == 40
        assert layout.line_spacing == 1.2
        assert layout.opacity == 1.0

    def test_full(self) -> None:
        layout = SubtitleLayout(
            text="Line1\nLine2",
            font_path="/path/to/font.ttf",
            font_size=28,
            color="#FFFF00",
            stroke_color="#0000FF",
            stroke_width=4,
            alignment="left",
            position="top",
            margin_bottom=60,
            margin_sides=50,
            line_spacing=1.5,
            opacity=0.8,
        )
        assert layout.text == "Line1\nLine2"
        assert layout.font_path == "/path/to/font.ttf"
        assert layout.font_size == 28
        assert layout.color == "#FFFF00"
        assert layout.stroke_color == "#0000FF"
        assert layout.stroke_width == 4
        assert layout.alignment == "left"
        assert layout.position == "top"
        assert layout.margin_bottom == 60
        assert layout.margin_sides == 50
        assert layout.line_spacing == 1.5
        assert layout.opacity == 0.8


class TestSubtitleLayoutValidation:
    """SubtitleLayout field validation."""

    def test_invalid_opacity(self) -> None:
        with pytest.raises(ValueError, match="opacity"):
            SubtitleLayout(text="x", opacity=1.5)

    def test_invalid_font_size(self) -> None:
        with pytest.raises(ValueError, match="font_size"):
            SubtitleLayout(text="x", font_size=0)

    def test_negative_stroke_width(self) -> None:
        with pytest.raises(ValueError, match="stroke_width"):
            SubtitleLayout(text="x", stroke_width=-1)

    def test_invalid_alignment(self) -> None:
        with pytest.raises(ValueError, match="alignment"):
            SubtitleLayout(text="x", alignment="top")

    def test_invalid_position(self) -> None:
        with pytest.raises(ValueError, match="position"):
            SubtitleLayout(text="x", position="middle")

    def test_invalid_line_spacing(self) -> None:
        with pytest.raises(ValueError, match="line_spacing"):
            SubtitleLayout(text="x", line_spacing=0.0)

    def test_negative_margin_bottom(self) -> None:
        with pytest.raises(ValueError, match="margin_bottom"):
            SubtitleLayout(text="x", margin_bottom=-1)

    def test_negative_margin_sides(self) -> None:
        with pytest.raises(ValueError, match="margin_sides"):
            SubtitleLayout(text="x", margin_sides=-1)


class TestSubtitleLayoutSerialization:
    """SubtitleLayout to_dict / from_dict."""

    def test_to_dict(self) -> None:
        layout = SubtitleLayout(text="Hello", font_size=24)
        d = layout.to_dict()
        assert d["text"] == "Hello"
        assert d["font_size"] == 24
        assert d["position"] == "bottom"

    def test_from_dict(self) -> None:
        d = {
            "text": "World",
            "font_size": 28,
            "alignment": "left",
            "position": "top",
        }
        layout = SubtitleLayout.from_dict(d)
        assert layout.text == "World"
        assert layout.font_size == 28
        assert layout.alignment == "left"
        assert layout.position == "top"

    def test_round_trip(self) -> None:
        original = SubtitleLayout(
            text="Test\nLine 2",
            font_size=20,
            alignment="right",
            opacity=0.7,
            margin_bottom=50,
        )
        d = original.to_dict()
        restored = SubtitleLayout.from_dict(d)
        assert restored == original


# =======================================================================
# FrameComposition
# =======================================================================


class TestFrameCompositionConstruction:
    """FrameComposition basic construction and defaults."""

    def test_minimal(self) -> None:
        comp = FrameComposition(width=1920, height=1080)
        assert comp.width == 1920
        assert comp.height == 1080
        assert comp.layers == ()
        assert comp.background_color == "#000000"
        assert comp.text_layers == ()
        assert comp.subtitle_layouts == ()
        assert comp.metadata is None

    def test_full(self) -> None:
        layers = (FrameLayer(layer_type=LayerType.BACKGROUND, order=LayerOrder.BACKGROUND),)
        text = (TextLayout(text="Hi"),)
        subs = (SubtitleLayout(text="Sub"),)
        comp = FrameComposition(
            width=1280,
            height=720,
            layers=layers,
            background_color="#FFFFFF",
            text_layers=text,
            subtitle_layouts=subs,
            metadata={"frame": 1},
        )
        assert comp.width == 1280
        assert comp.height == 720
        assert len(comp.layers) == 1
        assert len(comp.text_layers) == 1
        assert len(comp.subtitle_layouts) == 1
        assert comp.background_color == "#FFFFFF"
        assert comp.metadata == {"frame": 1}


class TestFrameCompositionValidation:
    """FrameComposition field validation."""

    def test_invalid_width_zero(self) -> None:
        with pytest.raises(ValueError, match="width"):
            FrameComposition(width=0, height=1080)

    def test_invalid_width_negative(self) -> None:
        with pytest.raises(ValueError, match="width"):
            FrameComposition(width=-1, height=1080)

    def test_invalid_height_zero(self) -> None:
        with pytest.raises(ValueError, match="height"):
            FrameComposition(width=1920, height=0)

    def test_invalid_height_negative(self) -> None:
        with pytest.raises(ValueError, match="height"):
            FrameComposition(width=1920, height=-1)

    def test_invalid_width_string(self) -> None:
        with pytest.raises(ValueError, match="width"):
            FrameComposition(width="1920", height=1080)  # type: ignore[arg-type]


class TestFrameCompositionSerialization:
    """FrameComposition to_dict / from_dict."""

    def test_to_dict_minimal(self) -> None:
        comp = FrameComposition(width=100, height=50)
        d = comp.to_dict()
        assert d["width"] == 100
        assert d["height"] == 50
        assert d["layers"] == []
        assert d["text_layers"] == []
        assert d["subtitle_layouts"] == []

    def test_to_dict_with_metadata(self) -> None:
        comp = FrameComposition(width=100, height=50, metadata={"frame": 0})
        d = comp.to_dict()
        assert d["metadata"] == {"frame": 0}

    def test_from_dict(self) -> None:
        d = {
            "width": 200,
            "height": 100,
            "layers": [
                {"layer_type": "background", "order": 0},
            ],
            "background_color": "#FF0000",
            "text_layers": [
                {"text": "Hello", "alignment": "center"},
            ],
            "subtitle_layouts": [],
        }
        comp = FrameComposition.from_dict(d)
        assert comp.width == 200
        assert comp.height == 100
        assert len(comp.layers) == 1
        assert len(comp.text_layers) == 1
        assert comp.background_color == "#FF0000"

    def test_round_trip(self) -> None:
        original = FrameComposition(
            width=640,
            height=480,
            layers=(FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND),),
            text_layers=(TextLayout(text="Hello", font_size=24),),
            subtitle_layouts=(SubtitleLayout(text="Sub"),),
            metadata={"key": "val"},
        )
        d = original.to_dict()
        restored = FrameComposition.from_dict(d)
        assert restored.width == original.width
        assert restored.height == original.height
        assert len(restored.layers) == len(original.layers)
        assert restored.layers[0].layer_type == original.layers[0].layer_type
        assert restored.text_layers[0].text == original.text_layers[0].text
        assert restored.subtitle_layouts[0].text == original.subtitle_layouts[0].text


# =======================================================================
# RenderedFrame
# =======================================================================


class TestRenderedFrameConstruction:
    """RenderedFrame basic construction."""

    def _make_composition(self, width: int = 100, height: int = 100) -> FrameComposition:
        return FrameComposition(width=width, height=height)

    def test_minimal(self) -> None:
        comp = self._make_composition()
        img = Image.new("RGBA", (100, 100), (0, 0, 0, 255))
        frame = RenderedFrame(image=img, frame_index=0, composition=comp)
        assert frame.frame_index == 0
        assert frame.image is img
        assert frame.composition is comp
        assert frame.metadata is None

    def test_with_metadata(self) -> None:
        comp = self._make_composition()
        img = Image.new("RGBA", (100, 100), (0, 0, 0, 255))
        frame = RenderedFrame(image=img, frame_index=5, composition=comp, metadata={"a": 1})
        assert frame.frame_index == 5
        assert frame.metadata == {"a": 1}


class TestRenderedFrameValidation:
    """RenderedFrame field validation."""

    def test_negative_frame_index(self) -> None:
        comp = FrameComposition(width=100, height=100)
        img = Image.new("RGBA", (100, 100), (0, 0, 0, 255))
        with pytest.raises(ValueError, match="frame_index"):
            RenderedFrame(image=img, frame_index=-1, composition=comp)

    def test_invalid_image_mode(self) -> None:
        comp = FrameComposition(width=100, height=100)
        img = Image.new("L", (100, 100), 0)  # Grayscale, not RGB/RGBA
        with pytest.raises(ValueError, match=r"image\.mode"):
            RenderedFrame(image=img, frame_index=0, composition=comp)

    def test_image_size_mismatch(self) -> None:
        comp = FrameComposition(width=200, height=100)
        img = Image.new("RGBA", (100, 100), (0, 0, 0, 255))
        with pytest.raises(ValueError, match="size"):
            RenderedFrame(image=img, frame_index=0, composition=comp)


class TestRenderedFrameSerialization:
    """RenderedFrame to_dict / from_dict."""

    def _make_composition(self) -> FrameComposition:
        return FrameComposition(width=100, height=50)

    def test_to_dict(self) -> None:
        comp = self._make_composition()
        img = Image.new("RGBA", (100, 50), (0, 0, 0, 255))
        frame = RenderedFrame(image=img, frame_index=0, composition=comp)
        d = frame.to_dict()
        assert d["frame_index"] == 0
        assert d["width"] == 100
        assert d["height"] == 50
        assert d["image"] == "<PIL.Image>"
        assert "composition" in d

    def test_from_dict(self) -> None:
        d = {
            "frame_index": 3,
            "composition": {
                "width": 100,
                "height": 50,
                "layers": [],
                "background_color": "#000000",
                "text_layers": [],
                "subtitle_layouts": [],
            },
        }
        frame = RenderedFrame.from_dict(d)
        assert frame.frame_index == 3
        assert frame.image.size == (100, 50)
        assert frame.image.mode == "RGBA"

    def test_round_trip(self) -> None:
        comp = FrameComposition(
            width=320,
            height=240,
            background_color="#0000FF",
        )
        img = Image.new("RGBA", (320, 240), (0, 0, 255, 255))
        original = RenderedFrame(
            image=img,
            frame_index=7,
            composition=comp,
            metadata={"test": True},
        )
        d = original.to_dict()
        restored = RenderedFrame.from_dict(d)
        assert restored.frame_index == 7
        assert restored.image.size == (320, 240)
        assert restored.composition.width == 320
        assert restored.composition.background_color == "#0000FF"


# =======================================================================
# Immutability (all models)
# =======================================================================


class TestImmutability:
    """All frame models are frozen dataclasses."""

    def test_frame_layer_frozen(self) -> None:
        layer = FrameLayer(layer_type=LayerType.IMAGE, order=LayerOrder.FOREGROUND)
        with pytest.raises(FrozenInstanceError):
            layer.z_index = 5  # type: ignore[misc]

    def test_text_layout_frozen(self) -> None:
        layout = TextLayout(text="x")
        with pytest.raises(FrozenInstanceError):
            layout.text = "y"  # type: ignore[misc]

    def test_subtitle_layout_frozen(self) -> None:
        layout = SubtitleLayout(text="x")
        with pytest.raises(FrozenInstanceError):
            layout.text = "y"  # type: ignore[misc]

    def test_frame_composition_frozen(self) -> None:
        comp = FrameComposition(width=100, height=100)
        with pytest.raises(FrozenInstanceError):
            comp.width = 200  # type: ignore[misc]

    def test_rendered_frame_frozen(self) -> None:
        comp = FrameComposition(width=10, height=10)
        img = Image.new("RGBA", (10, 10))
        frame = RenderedFrame(image=img, frame_index=0, composition=comp)
        with pytest.raises(FrozenInstanceError):
            frame.frame_index = 1  # type: ignore[misc]


# =======================================================================
# Architecture boundaries
# =======================================================================


class TestArchitectureBoundaries:
    """No forbidden imports in frame_models."""

    def test_no_forbidden_strings_in_module(self) -> None:
        """Verify the module has no references to forbidden packages."""
        import docshort.renderer.frame_models as fm

        source = dir(fm)
        names = [n for n in source if not n.startswith("_")]
        forbidden = ["FFmpeg", "MoviePy", "PyAV", "subprocess", "encode", "transcode"]
        for name in names:
            for fb in forbidden:
                assert fb.lower() not in name.lower(), f"Found forbidden name '{fb}' in {name}"

    def test_module_only_imports_pil(self) -> None:
        """Verify that frame_models only imports from PIL externally."""
        import ast
        import inspect

        import docshort.renderer.frame_models as fm

        source = inspect.getsource(fm)
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert (
                        "PIL" in alias.name
                        or "copy" in alias.name
                        or "enum" in alias.name
                        or "typing" in alias.name
                        or "dataclasses" in alias.name
                    ), f"Unexpected import: {alias.name}"
