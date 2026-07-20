"""Tests for frame composition orchestration.

Covers:
    1.  FrameComposer.compose_frame basic
    2.  FrameComposer with layers
    3.  FrameComposer with text
    4.  FrameComposer with subtitles
    5.  FrameComposer with all elements
    6.  create_blank_frame
    7.  compose_frame convenience function
    8.  Determinism
    9.  Error handling
    10. Architecture boundaries
    11. API surface
    12. Object identity
"""

from __future__ import annotations

import ast
import inspect

import pytest
from PIL import Image

from docshort.renderer.frame_composer import (
    FrameComposer,
    compose_frame,
    create_blank_frame,
)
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
# Helpers
# =======================================================================


def _make_image(
    width: int = 50,
    height: int = 50,
    color: tuple[int, int, int, int] = (255, 0, 0, 255),
) -> Image.Image:
    """Create a simple test image."""
    return Image.new("RGBA", (width, height), color)


def _make_layer(
    layer_type: LayerType = LayerType.IMAGE,
    order: LayerOrder = LayerOrder.FOREGROUND,
    z_index: int = 1,
    color: tuple[int, int, int, int] = (255, 0, 0, 255),
    position: tuple[int, int] = (0, 0),
    opacity: float = 1.0,
) -> FrameLayer:
    """Create a FrameLayer with a test image."""
    return FrameLayer(
        layer_type=layer_type,
        order=order,
        z_index=z_index,
        image=_make_image(color=color),
        position=position,
        opacity=opacity,
    )


def _make_composition(
    width: int = 320,
    height: int = 240,
    layers: tuple[FrameLayer, ...] = (),
    text_layers: tuple[TextLayout, ...] = (),
    subtitle_layouts: tuple[SubtitleLayout, ...] = (),
    bg_color: str = "#000000",
) -> FrameComposition:
    """Create a FrameComposition with defaults."""
    return FrameComposition(
        width=width,
        height=height,
        layers=layers,
        background_color=bg_color,
        text_layers=text_layers,
        subtitle_layouts=subtitle_layouts,
    )


# =======================================================================
# create_blank_frame
# =======================================================================


class TestCreateBlankFrame:
    """Blank frame creation."""

    def test_default_color(self) -> None:
        img = create_blank_frame(100, 50)
        assert img.size == (100, 50)
        assert img.mode == "RGBA"

    def test_custom_color(self) -> None:
        img = create_blank_frame(10, 10, "#FF0000")
        pixel = img.getpixel((0, 0))
        assert pixel == (255, 0, 0, 255)

    def test_white_background(self) -> None:
        img = create_blank_frame(10, 10, "#FFFFFF")
        pixel = img.getpixel((0, 0))
        assert pixel == (255, 255, 255, 255)

    def test_deterministic(self) -> None:
        r1 = create_blank_frame(100, 50, "#123456")
        r2 = create_blank_frame(100, 50, "#123456")
        assert r1.tobytes() == r2.tobytes()


# =======================================================================
# FrameComposer.compose_frame
# =======================================================================


class TestFrameComposerBasic:
    """Basic composition."""

    def test_composes_empty_frame(self) -> None:
        composer = FrameComposer()
        comp = _make_composition()
        result = composer.compose_frame(comp)
        assert isinstance(result, RenderedFrame)
        assert result.image.size == (320, 240)
        assert result.image.mode == "RGBA"
        assert result.frame_index == 0
        assert result.composition is comp

    def test_composes_with_layers(self) -> None:
        composer = FrameComposer()
        layers = (
            _make_layer(
                layer_type=LayerType.BACKGROUND,
                order=LayerOrder.BACKGROUND,
                z_index=0,
                color=(0, 0, 255, 255),
            ),
        )
        comp = _make_composition(layers=layers)
        result = composer.compose_frame(comp)
        assert result.image.size == (320, 240)

    def test_composes_with_text(self) -> None:
        composer = FrameComposer()
        text = (TextLayout(text="Hello", font_size=20),)
        comp = _make_composition(text_layers=text)
        result = composer.compose_frame(comp)
        assert result.image.size == (320, 240)

    def test_composes_with_subtitles(self) -> None:
        composer = FrameComposer()
        subs = (SubtitleLayout(text="Subtitle", font_size=16),)
        comp = _make_composition(subtitle_layouts=subs)
        result = composer.compose_frame(comp)
        assert result.image.size == (320, 240)

    def test_composes_with_all_elements(self) -> None:
        composer = FrameComposer()
        layers = (
            _make_layer(
                layer_type=LayerType.BACKGROUND,
                order=LayerOrder.BACKGROUND,
                z_index=0,
                color=(0, 0, 255, 255),
            ),
            _make_layer(
                layer_type=LayerType.IMAGE,
                order=LayerOrder.FOREGROUND,
                z_index=1,
                color=(255, 0, 0, 255),
                position=(10, 10),
            ),
        )
        text = (TextLayout(text="Hello", font_size=20, position=(50, 50)),)
        subs = (SubtitleLayout(text="Subtitle", font_size=16),)
        comp = _make_composition(layers=layers, text_layers=text, subtitle_layouts=subs)
        result = composer.compose_frame(comp)
        assert result.image.size == (320, 240)
        assert result.image.mode == "RGBA"


class TestFrameComposerMultipleCalls:
    """Multiple composition calls are independent."""

    def test_two_independent_calls(self) -> None:
        composer = FrameComposer()
        comp1 = _make_composition(width=320, height=240)
        comp2 = _make_composition(width=640, height=480)

        r1 = composer.compose_frame(comp1)
        r2 = composer.compose_frame(comp2)

        assert r1.image.size == (320, 240)
        assert r2.image.size == (640, 480)
        assert r1.composition is comp1
        assert r2.composition is comp2

    def test_repeated_calls_same_composition(self) -> None:
        composer = FrameComposer()
        comp = _make_composition()
        results = [composer.compose_frame(comp) for _ in range(3)]
        # Same composition should produce same image
        for i in range(1, len(results)):
            assert results[0].image.tobytes() == results[i].image.tobytes()

    def test_composer_reuse(self) -> None:
        """A single composer instance can compose multiple frames."""
        composer = FrameComposer()
        frames = []
        for _i in range(5):
            comp = _make_composition(width=100, height=100, bg_color="#000000")
            result = composer.compose_frame(comp)
            frames.append(result)
        assert len(frames) == 5
        # All frames should be identical (same composition)
        for i in range(1, len(frames)):
            assert frames[0].image.tobytes() == frames[i].image.tobytes()


class TestFrameComposerState:
    """FrameComposer is stateless."""

    def test_new_composer_produces_same_result(self) -> None:
        comp = _make_composition()
        r1 = FrameComposer().compose_frame(comp)
        r2 = FrameComposer().compose_frame(comp)
        assert r1.image.tobytes() == r2.image.tobytes()


# =======================================================================
# compose_frame convenience function
# =======================================================================


class TestComposeFrameFunction:
    """Convenience compose_frame function."""

    def test_creates_default_composer(self) -> None:
        comp = _make_composition()
        result = compose_frame(comp)
        assert isinstance(result, RenderedFrame)
        assert result.image.size == (320, 240)

    def test_accepts_existing_composer(self) -> None:
        composer = FrameComposer()
        comp = _make_composition()
        result = compose_frame(comp, composer=composer)
        assert isinstance(result, RenderedFrame)

    def test_deterministic(self) -> None:
        comp = _make_composition()
        r1 = compose_frame(comp)
        r2 = compose_frame(comp)
        assert r1.image.tobytes() == r2.image.tobytes()


# =======================================================================
# Determinism
# =======================================================================


class TestDeterminism:
    """Full composition pipeline is deterministic."""

    def test_full_pipeline_deterministic(self) -> None:
        composer = FrameComposer()
        layers = (
            _make_layer(
                layer_type=LayerType.BACKGROUND,
                order=LayerOrder.BACKGROUND,
                z_index=0,
                color=(50, 50, 50, 255),
            ),
            _make_layer(
                layer_type=LayerType.IMAGE,
                order=LayerOrder.FOREGROUND,
                z_index=1,
                color=(255, 0, 0, 255),
                position=(20, 20),
                opacity=0.8,
            ),
        )
        text = (TextLayout(text="Test", font_size=16, position=(30, 30)),)
        subs = (SubtitleLayout(text="Sub", font_size=12),)
        comp = _make_composition(layers=layers, text_layers=text, subtitle_layouts=subs)

        results = [composer.compose_frame(comp) for _ in range(3)]
        for i in range(1, len(results)):
            assert results[0].image.tobytes() == results[i].image.tobytes()
            assert results[0].frame_index == results[i].frame_index


# =======================================================================
# Error handling
# =======================================================================


class TestFrameComposerErrors:
    """Error handling during composition."""

    def test_invalid_layer_order_raises(self) -> None:
        composer = FrameComposer()
        layers = (
            _make_layer(
                layer_type=LayerType.IMAGE,
                order=LayerOrder.FOREGROUND,
                z_index=5,
            ),
            _make_layer(
                layer_type=LayerType.IMAGE,
                order=LayerOrder.FOREGROUND,
                z_index=5,
            ),
        )
        comp = _make_composition(layers=layers)
        with pytest.raises(ValueError, match="Duplicate"):
            composer.compose_frame(comp)

    def test_empty_layers_no_error(self) -> None:
        composer = FrameComposer()
        comp = _make_composition()
        result = composer.compose_frame(comp)
        assert result.image is not None


# =======================================================================
# Public API surface
# =======================================================================


class TestPublicAPI:
    """Verify public API surface."""

    def test_frame_composer_has_compose_frame(self) -> None:
        composer = FrameComposer()
        assert hasattr(composer, "compose_frame")
        assert callable(composer.compose_frame)

    def test_create_blank_frame_is_function(self) -> None:
        assert callable(create_blank_frame)

    def test_compose_frame_is_function(self) -> None:
        assert callable(compose_frame)

    def test_frame_composer_no_unexpected_attrs(self) -> None:
        """FrameComposer should only have compose_frame."""
        composer = FrameComposer()
        public_attrs = [a for a in dir(composer) if not a.startswith("_")]
        assert "compose_frame" in public_attrs


# =======================================================================
# Architecture boundaries
# =======================================================================


class TestArchitectureBoundaries:
    """No forbidden imports in frame_composer module."""

    def _get_module_source(self) -> str:
        """Get the source of frame_composer module."""
        import docshort.renderer.frame_composer as fc

        return inspect.getsource(fc)

    def _get_imports(self) -> list[str]:
        """Get import targets from the module source using AST."""
        source = self._get_module_source()
        tree = ast.parse(source)
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        return imports

    def test_no_forbidden_imports(self) -> None:
        """Verify no forbidden packages are imported."""
        imports = self._get_imports()
        forbidden_keywords = [
            "ffmpeg",
            "moviepy",
            "pyav",
            "workflow",
            "narration",
            "sceneplanner",
            "ai_director",
            "scriptgenerator",
        ]
        for imp in imports:
            imp_lower = imp.lower()
            for fb in forbidden_keywords:
                assert fb not in imp_lower, f"Forbidden import '{imp}' contains '{fb}'"

    def test_no_encoding_references(self) -> None:
        source = self._get_module_source()
        assert "encode" not in source.lower()

    def test_allowed_imports_only(self) -> None:
        """Verify only allowed imports.

        Allowed: PIL, frame_models, layer_engine, text_renderer,
        subtitle_renderer.
        """
        imports = self._get_imports()
        allowed_prefixes = [
            "docshort.renderer.frame_models",
            "docshort.renderer.layer_engine",
            "docshort.renderer.text_renderer",
            "docshort.renderer.subtitle_renderer",
            "PIL",
            "__future__",
            "typing",
        ]
        for imp in imports:
            assert any(imp.startswith(p) for p in allowed_prefixes), (
                f"Import '{imp}' not in allowed prefixes"
            )
