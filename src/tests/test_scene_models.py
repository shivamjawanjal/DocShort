"""Tests for Scene Planner planning models.

Covers all 10 models (CameraPlan, EffectPlan, WordTiming,
NarrationPlan, SubtitlePlan, TransitionPlan, ShotPlan, ScenePlan,
StoryPlan, ScenePlanRequest) with tests for:

    - Construction and defaults
    - Validation (__post_init__ ValueError)
    - Immutability (frozen dataclass)
    - Equality (deterministic)
    - Serialization (to_dict)
    - Deserialization (from_dict)
    - Round-trip (to_dict -> from_dict)
    - Metadata deep copy
    - Constants validation
"""

from __future__ import annotations

import copy
import pytest

from docshort.planner.models import (
    VALID_ASSET_TYPES,
    VALID_CAMERA_MOTIONS,
    VALID_EASING_FUNCTIONS,
    VALID_EFFECT_TYPES,
    VALID_SUBTITLE_PLAYBACK_BEHAVIORS,
    VALID_TRANSITION_TYPES,
    CameraPlan,
    EffectPlan,
    NarrationPlan,
    ScenePlan,
    ScenePlanRequest,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
    WordTiming,
    _generate_id,
)


# ============================================================================
# Constants
# ============================================================================


class TestConstants:
    """Test module-level constants."""

    def test_valid_camera_motions_is_tuple(self) -> None:
        assert isinstance(VALID_CAMERA_MOTIONS, tuple)

    def test_valid_camera_motions_contains_static(self) -> None:
        assert "static" in VALID_CAMERA_MOTIONS

    def test_valid_camera_motions_count(self) -> None:
        assert len(VALID_CAMERA_MOTIONS) == 13

    def test_valid_effect_types_is_tuple(self) -> None:
        assert isinstance(VALID_EFFECT_TYPES, tuple)

    def test_valid_effect_types_count(self) -> None:
        assert len(VALID_EFFECT_TYPES) == 7

    def test_valid_transition_types_is_tuple(self) -> None:
        assert isinstance(VALID_TRANSITION_TYPES, tuple)

    def test_valid_transition_types_count(self) -> None:
        assert len(VALID_TRANSITION_TYPES) == 16

    def test_valid_playback_behaviors_count(self) -> None:
        assert len(VALID_SUBTITLE_PLAYBACK_BEHAVIORS) == 4

    def test_valid_easing_functions_count(self) -> None:
        assert len(VALID_EASING_FUNCTIONS) == 10

    def test_valid_asset_types_count(self) -> None:
        assert len(VALID_ASSET_TYPES) == 4

    def test_valid_asset_types_contains_image(self) -> None:
        assert "image" in VALID_ASSET_TYPES


class TestGenerateId:
    """Test _generate_id helper."""

    def test_returns_string(self) -> None:
        result = _generate_id()
        assert isinstance(result, str)

    def test_returns_uuid_format(self) -> None:
        result = _generate_id()
        parts = result.split("-")
        assert len(parts) == 5

    def test_unique(self) -> None:
        ids = {_generate_id() for _ in range(100)}
        assert len(ids) == 100


# ============================================================================
# CameraPlan
# ============================================================================


class TestCameraPlan:
    """Test CameraPlan model."""

    def test_defaults(self) -> None:
        cam = CameraPlan()
        assert cam.motion_preset == "static"
        assert cam.easing == "linear"
        assert cam.zoom_start == 1.0
        assert cam.zoom_end == 1.0
        assert cam.pan_start_x == 0.5
        assert cam.pan_start_y == 0.5
        assert cam.pan_end_x == 0.5
        assert cam.pan_end_y == 0.5
        assert cam.metadata is None

    def test_custom_values(self) -> None:
        cam = CameraPlan(
            motion_preset="ken-burns-slow-in",
            easing="ease-in-out",
            zoom_start=1.0,
            zoom_end=1.5,
            pan_start_x=0.2,
            pan_start_y=0.3,
            pan_end_x=0.8,
            pan_end_y=0.7,
        )
        assert cam.motion_preset == "ken-burns-slow-in"
        assert cam.zoom_end == 1.5

    def test_frozen(self) -> None:
        cam = CameraPlan()
        with pytest.raises(AttributeError):
            cam.motion_preset = "pan-left"  # type: ignore[misc]

    def test_equality(self) -> None:
        cam1 = CameraPlan(motion_preset="pan-left")
        cam2 = CameraPlan(motion_preset="pan-left")
        assert cam1 == cam2

    def test_inequality(self) -> None:
        cam1 = CameraPlan(motion_preset="pan-left")
        cam2 = CameraPlan(motion_preset="pan-right")
        assert cam1 != cam2

    def test_invalid_motion_preset(self) -> None:
        with pytest.raises(ValueError, match="motion_preset"):
            CameraPlan(motion_preset="invalid")

    def test_invalid_easing(self) -> None:
        with pytest.raises(ValueError, match="easing"):
            CameraPlan(easing="invalid-easing")

    def test_invalid_zoom_start_zero(self) -> None:
        with pytest.raises(ValueError, match="zoom_start"):
            CameraPlan(zoom_start=0.0)

    def test_invalid_zoom_start_negative(self) -> None:
        with pytest.raises(ValueError, match="zoom_start"):
            CameraPlan(zoom_start=-1.0)

    def test_invalid_zoom_end_zero(self) -> None:
        with pytest.raises(ValueError, match="zoom_end"):
            CameraPlan(zoom_end=0.0)

    def test_invalid_pan_x_out_of_range(self) -> None:
        with pytest.raises(ValueError, match="pan_start_x"):
            CameraPlan(pan_start_x=1.5)

    def test_invalid_pan_y_negative(self) -> None:
        with pytest.raises(ValueError, match="pan_end_y"):
            CameraPlan(pan_end_y=-0.1)

    def test_boundary_pan_values(self) -> None:
        cam = CameraPlan(
            pan_start_x=0.0,
            pan_start_y=1.0,
            pan_end_x=0.0,
            pan_end_y=1.0,
        )
        assert cam.pan_start_x == 0.0
        assert cam.pan_end_y == 1.0

    def test_to_dict_sorted_keys(self) -> None:
        cam = CameraPlan(motion_preset="zoom-in")
        d = cam.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_with_metadata(self) -> None:
        cam = CameraPlan(metadata={"source": "test"})
        d = cam.to_dict()
        assert d["metadata"] == {"source": "test"}

    def test_to_dict_metadata_deep_copied(self) -> None:
        meta = {"source": "test"}
        cam = CameraPlan(metadata=meta)
        d = cam.to_dict()
        meta["source"] = "mutated"
        assert d["metadata"]["source"] == "test"

    def test_from_dict_defaults(self) -> None:
        cam = CameraPlan.from_dict({})
        assert cam.motion_preset == "static"
        assert cam.easing == "linear"

    def test_from_dict_custom(self) -> None:
        cam = CameraPlan.from_dict(
            {
                "motion_preset": "pan-left",
                "easing": "ease-out",
                "zoom_start": 1.2,
            }
        )
        assert cam.motion_preset == "pan-left"
        assert cam.zoom_start == 1.2

    def test_roundtrip(self) -> None:
        cam = CameraPlan(
            motion_preset="ken-burns-slow-out",
            easing="cubic-in-out",
            zoom_start=1.0,
            zoom_end=2.0,
            pan_start_x=0.1,
            pan_start_y=0.2,
            pan_end_x=0.9,
            pan_end_y=0.8,
            metadata={"key": "value"},
        )
        restored = CameraPlan.from_dict(cam.to_dict())
        assert restored == cam

    def test_all_motion_presets_valid(self) -> None:
        for preset in VALID_CAMERA_MOTIONS:
            cam = CameraPlan(motion_preset=preset)
            assert cam.motion_preset == preset

    def test_all_easing_valid(self) -> None:
        for easing in VALID_EASING_FUNCTIONS:
            cam = CameraPlan(easing=easing)
            assert cam.easing == easing


# ============================================================================
# EffectPlan
# ============================================================================


class TestEffectPlan:
    """Test EffectPlan model."""

    def test_construction(self) -> None:
        eff = EffectPlan(effect_type="blur")
        assert eff.effect_type == "blur"
        assert eff.parameters == {}
        assert eff.intensity == 1.0
        assert eff.metadata is None

    def test_custom_values(self) -> None:
        eff = EffectPlan(
            effect_type="drop-shadow",
            parameters={"offset_x": 5, "offset_y": 5},
            intensity=0.8,
        )
        assert eff.effect_type == "drop-shadow"
        assert eff.parameters == {"offset_x": 5, "offset_y": 5}
        assert eff.intensity == 0.8

    def test_frozen(self) -> None:
        eff = EffectPlan(effect_type="glow")
        with pytest.raises(AttributeError):
            eff.effect_type = "blur"  # type: ignore[misc]

    def test_equality(self) -> None:
        e1 = EffectPlan(effect_type="blur", intensity=0.5)
        e2 = EffectPlan(effect_type="blur", intensity=0.5)
        assert e1 == e2

    def test_invalid_effect_type(self) -> None:
        with pytest.raises(ValueError, match="effect_type"):
            EffectPlan(effect_type="nonexistent")

    def test_invalid_intensity_negative(self) -> None:
        with pytest.raises(ValueError, match="intensity"):
            EffectPlan(effect_type="blur", intensity=-0.1)

    def test_invalid_intensity_over_max(self) -> None:
        with pytest.raises(ValueError, match="intensity"):
            EffectPlan(effect_type="blur", intensity=2.1)

    def test_intensity_boundary_values(self) -> None:
        e1 = EffectPlan(effect_type="blur", intensity=0.0)
        e2 = EffectPlan(effect_type="blur", intensity=2.0)
        assert e1.intensity == 0.0
        assert e2.intensity == 2.0

    def test_to_dict(self) -> None:
        eff = EffectPlan(effect_type="blur", intensity=0.5)
        d = eff.to_dict()
        assert d["effect_type"] == "blur"
        assert d["intensity"] == 0.5
        assert d["parameters"] == {}
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_with_parameters(self) -> None:
        eff = EffectPlan(
            effect_type="color-grade",
            parameters={"saturation": 1.2},
        )
        d = eff.to_dict()
        assert d["parameters"] == {"saturation": 1.2}

    def test_from_dict(self) -> None:
        eff = EffectPlan.from_dict(
            {
                "effect_type": "vignette",
                "intensity": 0.7,
            }
        )
        assert eff.effect_type == "vignette"
        assert eff.intensity == 0.7

    def test_roundtrip(self) -> None:
        eff = EffectPlan(
            effect_type="drop-shadow",
            parameters={"offset_x": 3, "blur": 5},
            intensity=0.9,
            metadata={"layer": "foreground"},
        )
        restored = EffectPlan.from_dict(eff.to_dict())
        assert restored == eff

    def test_all_effect_types_valid(self) -> None:
        for et in VALID_EFFECT_TYPES:
            eff = EffectPlan(effect_type=et)
            assert eff.effect_type == et

    def test_parameters_deep_copied_to_dict(self) -> None:
        params = {"key": "value"}
        eff = EffectPlan(effect_type="blur", parameters=params)
        d = eff.to_dict()
        params["key"] = "mutated"
        assert d["parameters"]["key"] == "value"


# ============================================================================
# WordTiming
# ============================================================================


class TestWordTiming:
    """Test WordTiming model."""

    def test_construction(self) -> None:
        wt = WordTiming(word="hello", start_seconds=0.0, end_seconds=0.5)
        assert wt.word == "hello"
        assert wt.start_seconds == 0.0
        assert wt.end_seconds == 0.5

    def test_frozen(self) -> None:
        wt = WordTiming(word="test", start_seconds=0.0, end_seconds=1.0)
        with pytest.raises(AttributeError):
            wt.word = "changed"  # type: ignore[misc]

    def test_equality(self) -> None:
        wt1 = WordTiming(word="test", start_seconds=0.0, end_seconds=1.0)
        wt2 = WordTiming(word="test", start_seconds=0.0, end_seconds=1.0)
        assert wt1 == wt2

    def test_invalid_start_negative(self) -> None:
        with pytest.raises(ValueError, match="start_seconds"):
            WordTiming(word="test", start_seconds=-0.1, end_seconds=1.0)

    def test_invalid_end_le_start(self) -> None:
        with pytest.raises(ValueError, match="end_seconds"):
            WordTiming(word="test", start_seconds=1.0, end_seconds=1.0)

    def test_invalid_end_less_than_start(self) -> None:
        with pytest.raises(ValueError, match="end_seconds"):
            WordTiming(word="test", start_seconds=2.0, end_seconds=1.0)

    def test_to_dict(self) -> None:
        wt = WordTiming(word="hello", start_seconds=0.5, end_seconds=1.0)
        d = wt.to_dict()
        assert d == {"end_seconds": 1.0, "start_seconds": 0.5, "word": "hello"}

    def test_from_dict(self) -> None:
        wt = WordTiming.from_dict(
            {
                "word": "world",
                "start_seconds": 0.0,
                "end_seconds": 0.8,
            }
        )
        assert wt.word == "world"
        assert wt.end_seconds == 0.8

    def test_roundtrip(self) -> None:
        wt = WordTiming(word="test", start_seconds=0.3, end_seconds=0.9)
        restored = WordTiming.from_dict(wt.to_dict())
        assert restored == wt


# ============================================================================
# NarrationPlan
# ============================================================================


class TestNarrationPlan:
    """Test NarrationPlan model."""

    def test_construction(self) -> None:
        np = NarrationPlan(text="Hello world")
        assert np.text == "Hello world"
        assert np.voice_id is None
        assert np.volume == 1.0
        assert np.metadata is None

    def test_custom_values(self) -> None:
        np = NarrationPlan(
            text="Test narration",
            voice_id="voice-01",
            volume=0.8,
        )
        assert np.voice_id == "voice-01"
        assert np.volume == 0.8

    def test_frozen(self) -> None:
        np = NarrationPlan(text="test")
        with pytest.raises(AttributeError):
            np.text = "changed"  # type: ignore[misc]

    def test_equality(self) -> None:
        np1 = NarrationPlan(text="same", volume=1.0)
        np2 = NarrationPlan(text="same", volume=1.0)
        assert np1 == np2

    def test_invalid_empty_text(self) -> None:
        with pytest.raises(ValueError, match="text"):
            NarrationPlan(text="")

    def test_invalid_volume_negative(self) -> None:
        with pytest.raises(ValueError, match="volume"):
            NarrationPlan(text="test", volume=-0.1)

    def test_invalid_volume_over_max(self) -> None:
        with pytest.raises(ValueError, match="volume"):
            NarrationPlan(text="test", volume=2.1)

    def test_volume_boundary(self) -> None:
        np1 = NarrationPlan(text="test", volume=0.0)
        np2 = NarrationPlan(text="test", volume=2.0)
        assert np1.volume == 0.0
        assert np2.volume == 2.0

    def test_to_dict(self) -> None:
        np = NarrationPlan(text="Hello", voice_id="v1")
        d = np.to_dict()
        assert d["text"] == "Hello"
        assert d["voice_id"] == "v1"
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_without_voice(self) -> None:
        np = NarrationPlan(text="Hello")
        d = np.to_dict()
        assert "voice_id" not in d

    def test_from_dict(self) -> None:
        np = NarrationPlan.from_dict(
            {
                "text": "Test",
                "voice_id": "v2",
                "volume": 0.5,
            }
        )
        assert np.text == "Test"
        assert np.voice_id == "v2"
        assert np.volume == 0.5

    def test_roundtrip(self) -> None:
        np = NarrationPlan(
            text="Full roundtrip test",
            voice_id="voice-99",
            volume=1.5,
            metadata={"style": "dramatic"},
        )
        restored = NarrationPlan.from_dict(np.to_dict())
        assert restored == np


# ============================================================================
# SubtitlePlan
# ============================================================================


class TestSubtitlePlan:
    """Test SubtitlePlan model."""

    def test_construction(self) -> None:
        sp = SubtitlePlan(id="sub-1", text="Hello", start_seconds=0.0, end_seconds=2.0)
        assert sp.id == "sub-1"
        assert sp.text == "Hello"
        assert sp.style == "default"
        assert sp.playback_behavior == "pop-on"
        assert sp.word_timings == []

    def test_frozen(self) -> None:
        sp = SubtitlePlan(id="s1", text="t", start_seconds=0.0, end_seconds=1.0)
        with pytest.raises(AttributeError):
            sp.text = "changed"  # type: ignore[misc]

    def test_equality(self) -> None:
        sp1 = SubtitlePlan(id="s1", text="a", start_seconds=0.0, end_seconds=1.0)
        sp2 = SubtitlePlan(id="s1", text="a", start_seconds=0.0, end_seconds=1.0)
        assert sp1 == sp2

    def test_invalid_empty_id(self) -> None:
        with pytest.raises(ValueError, match="id"):
            SubtitlePlan(id="", text="t", start_seconds=0.0, end_seconds=1.0)

    def test_invalid_empty_text(self) -> None:
        with pytest.raises(ValueError, match="text"):
            SubtitlePlan(id="s1", text="", start_seconds=0.0, end_seconds=1.0)

    def test_invalid_start_negative(self) -> None:
        with pytest.raises(ValueError, match="start_seconds"):
            SubtitlePlan(id="s1", text="t", start_seconds=-1.0, end_seconds=1.0)

    def test_invalid_end_le_start(self) -> None:
        with pytest.raises(ValueError, match="end_seconds"):
            SubtitlePlan(id="s1", text="t", start_seconds=1.0, end_seconds=1.0)

    def test_invalid_playback_behavior(self) -> None:
        with pytest.raises(ValueError, match="playback_behavior"):
            SubtitlePlan(
                id="s1",
                text="t",
                start_seconds=0.0,
                end_seconds=1.0,
                playback_behavior="invalid",
            )

    def test_all_playback_behaviors_valid(self) -> None:
        for behavior in VALID_SUBTITLE_PLAYBACK_BEHAVIORS:
            sp = SubtitlePlan(
                id="s1",
                text="t",
                start_seconds=0.0,
                end_seconds=1.0,
                playback_behavior=behavior,
            )
            assert sp.playback_behavior == behavior

    def test_to_dict(self) -> None:
        sp = SubtitlePlan(
            id="s1",
            text="Hello",
            start_seconds=0.0,
            end_seconds=2.0,
            style="emphasis",
        )
        d = sp.to_dict()
        assert d["id"] == "s1"
        assert d["style"] == "emphasis"
        assert d["word_timings"] == []

    def test_to_dict_with_word_timings(self) -> None:
        wt = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        sp = SubtitlePlan(
            id="s1",
            text="hi",
            start_seconds=0.0,
            end_seconds=0.5,
            word_timings=[wt],
        )
        d = sp.to_dict()
        assert len(d["word_timings"]) == 1
        assert d["word_timings"][0]["word"] == "hi"

    def test_from_dict(self) -> None:
        sp = SubtitlePlan.from_dict(
            {
                "id": "s2",
                "text": "World",
                "start_seconds": 1.0,
                "end_seconds": 3.0,
            }
        )
        assert sp.id == "s2"
        assert sp.text == "World"

    def test_roundtrip(self) -> None:
        wt = WordTiming(word="test", start_seconds=0.0, end_seconds=0.5)
        sp = SubtitlePlan(
            id="s1",
            text="test word",
            start_seconds=0.0,
            end_seconds=1.0,
            style="title",
            playback_behavior="karaoke",
            word_timings=[wt],
            metadata={"font_size": 24},
        )
        restored = SubtitlePlan.from_dict(sp.to_dict())
        assert restored == sp


# ============================================================================
# TransitionPlan
# ============================================================================


class TestTransitionPlan:
    """Test TransitionPlan model."""

    def test_defaults(self) -> None:
        tp = TransitionPlan()
        assert tp.transition_type == "crossfade"
        assert tp.duration_seconds == 0.5
        assert tp.direction == "in-out"
        assert tp.parameters is None

    def test_frozen(self) -> None:
        tp = TransitionPlan()
        with pytest.raises(AttributeError):
            tp.transition_type = "fade-to-black"  # type: ignore[misc]

    def test_equality(self) -> None:
        tp1 = TransitionPlan(transition_type="fade-to-black")
        tp2 = TransitionPlan(transition_type="fade-to-black")
        assert tp1 == tp2

    def test_invalid_transition_type(self) -> None:
        with pytest.raises(ValueError, match="transition_type"):
            TransitionPlan(transition_type="invalid")

    def test_invalid_duration_negative(self) -> None:
        with pytest.raises(ValueError, match="duration_seconds"):
            TransitionPlan(duration_seconds=-0.5)

    def test_invalid_direction(self) -> None:
        with pytest.raises(ValueError, match="direction"):
            TransitionPlan(direction="sideways")

    def test_all_transition_types_valid(self) -> None:
        for tt in VALID_TRANSITION_TYPES:
            tp = TransitionPlan(transition_type=tt)
            assert tp.transition_type == tt

    def test_valid_directions(self) -> None:
        for d in ("in-out", "in", "out"):
            tp = TransitionPlan(direction=d)
            assert tp.direction == d

    def test_to_dict(self) -> None:
        tp = TransitionPlan(transition_type="fade-to-black", duration_seconds=1.0)
        d = tp.to_dict()
        assert d["transition_type"] == "fade-to-black"
        assert d["duration_seconds"] == 1.0

    def test_to_dict_with_parameters(self) -> None:
        tp = TransitionPlan(
            transition_type="custom",
            parameters={"shape": "circle"},
        )
        d = tp.to_dict()
        assert d["parameters"] == {"shape": "circle"}

    def test_to_dict_without_parameters(self) -> None:
        tp = TransitionPlan()
        d = tp.to_dict()
        assert "parameters" not in d

    def test_from_dict(self) -> None:
        tp = TransitionPlan.from_dict(
            {
                "transition_type": "wipe-left",
                "duration_seconds": 0.8,
                "direction": "out",
            }
        )
        assert tp.transition_type == "wipe-left"
        assert tp.direction == "out"

    def test_roundtrip(self) -> None:
        tp = TransitionPlan(
            transition_type="luma-wipe",
            duration_seconds=1.5,
            direction="in",
            parameters={"custom_param": 42},
        )
        restored = TransitionPlan.from_dict(tp.to_dict())
        assert restored == tp


# ============================================================================
# ShotPlan
# ============================================================================


class TestShotPlan:
    """Test ShotPlan model."""

    def test_construction(self) -> None:
        sp = ShotPlan(id="shot-1", duration_seconds=5.0)
        assert sp.id == "shot-1"
        assert sp.duration_seconds == 5.0
        assert sp.visual_description == ""
        assert sp.asset_hint is None
        assert sp.asset_type is None
        assert sp.camera is None
        assert sp.effects == []
        assert sp.metadata is None

    def test_frozen(self) -> None:
        sp = ShotPlan(id="s1", duration_seconds=5.0)
        with pytest.raises(AttributeError):
            sp.duration_seconds = 10.0  # type: ignore[misc]

    def test_equality(self) -> None:
        sp1 = ShotPlan(id="s1", duration_seconds=5.0)
        sp2 = ShotPlan(id="s1", duration_seconds=5.0)
        assert sp1 == sp2

    def test_invalid_empty_id(self) -> None:
        with pytest.raises(ValueError, match="id"):
            ShotPlan(id="", duration_seconds=5.0)

    def test_invalid_duration_zero(self) -> None:
        with pytest.raises(ValueError, match="duration_seconds"):
            ShotPlan(id="s1", duration_seconds=0.0)

    def test_invalid_duration_negative(self) -> None:
        with pytest.raises(ValueError, match="duration_seconds"):
            ShotPlan(id="s1", duration_seconds=-1.0)

    def test_invalid_asset_type(self) -> None:
        with pytest.raises(ValueError, match="asset_type"):
            ShotPlan(id="s1", duration_seconds=5.0, asset_type="invalid")

    def test_valid_asset_types(self) -> None:
        for at in VALID_ASSET_TYPES:
            sp = ShotPlan(id="s1", duration_seconds=5.0, asset_type=at)
            assert sp.asset_type == at

    def test_with_camera(self) -> None:
        cam = CameraPlan(motion_preset="pan-left")
        sp = ShotPlan(id="s1", duration_seconds=5.0, camera=cam)
        assert sp.camera is not None
        assert sp.camera.motion_preset == "pan-left"

    def test_with_effects(self) -> None:
        effects = [
            EffectPlan(effect_type="blur"),
            EffectPlan(effect_type="vignette"),
        ]
        sp = ShotPlan(id="s1", duration_seconds=5.0, effects=effects)
        assert len(sp.effects) == 2

    def test_to_dict(self) -> None:
        sp = ShotPlan(
            id="s1",
            duration_seconds=3.0,
            visual_description="A mountain scene",
            asset_hint="mountain landscape",
            asset_type="image",
        )
        d = sp.to_dict()
        assert d["id"] == "s1"
        assert d["visual_description"] == "A mountain scene"
        assert d["asset_hint"] == "mountain landscape"
        assert d["asset_type"] == "image"
        assert d["effects"] == []

    def test_to_dict_with_camera_and_effects(self) -> None:
        cam = CameraPlan(motion_preset="zoom-in")
        eff = EffectPlan(effect_type="glow")
        sp = ShotPlan(id="s1", duration_seconds=5.0, camera=cam, effects=[eff])
        d = sp.to_dict()
        assert d["camera"]["motion_preset"] == "zoom-in"
        assert len(d["effects"]) == 1

    def test_from_dict(self) -> None:
        sp = ShotPlan.from_dict(
            {
                "id": "s2",
                "duration_seconds": 4.0,
                "visual_description": "Ocean waves",
            }
        )
        assert sp.id == "s2"
        assert sp.visual_description == "Ocean waves"

    def test_roundtrip(self) -> None:
        cam = CameraPlan(motion_preset="dolly-in", zoom_start=1.0, zoom_end=1.5)
        eff = EffectPlan(effect_type="color-grade", intensity=0.8)
        sp = ShotPlan(
            id="s1",
            duration_seconds=7.5,
            visual_description="Sunset over hills",
            asset_hint="sunset hills",
            asset_type="video",
            camera=cam,
            effects=[eff],
            metadata={"priority": "high"},
        )
        restored = ShotPlan.from_dict(sp.to_dict())
        assert restored == sp


# ============================================================================
# ScenePlan
# ============================================================================


class TestScenePlan:
    """Test ScenePlan model."""

    def test_construction(self) -> None:
        sp = ScenePlan(id="scene-1")
        assert sp.id == "scene-1"
        assert sp.name == ""
        assert sp.shot_plans == []
        assert sp.narration is None
        assert sp.subtitle_plans == []
        assert sp.transition_in is None
        assert sp.transition_out is None
        assert sp.timing_target_seconds is None

    def test_frozen(self) -> None:
        sp = ScenePlan(id="s1")
        with pytest.raises(AttributeError):
            sp.name = "changed"  # type: ignore[misc]

    def test_equality(self) -> None:
        sp1 = ScenePlan(id="s1", name="Scene One")
        sp2 = ScenePlan(id="s1", name="Scene One")
        assert sp1 == sp2

    def test_invalid_empty_id(self) -> None:
        with pytest.raises(ValueError, match="id"):
            ScenePlan(id="")

    def test_invalid_timing_zero(self) -> None:
        with pytest.raises(ValueError, match="timing_target_seconds"):
            ScenePlan(id="s1", timing_target_seconds=0.0)

    def test_invalid_timing_negative(self) -> None:
        with pytest.raises(ValueError, match="timing_target_seconds"):
            ScenePlan(id="s1", timing_target_seconds=-5.0)

    def test_with_shots(self) -> None:
        shots = [
            ShotPlan(id="s1", duration_seconds=3.0),
            ShotPlan(id="s2", duration_seconds=4.0),
        ]
        sp = ScenePlan(id="scene-1", shot_plans=shots)
        assert len(sp.shot_plans) == 2

    def test_with_narration(self) -> None:
        narr = NarrationPlan(text="Welcome")
        sp = ScenePlan(id="scene-1", narration=narr)
        assert sp.narration is not None
        assert sp.narration.text == "Welcome"

    def test_with_transitions(self) -> None:
        tin = TransitionPlan(transition_type="fade-from-black")
        tout = TransitionPlan(transition_type="fade-to-black")
        sp = ScenePlan(
            id="scene-1",
            transition_in=tin,
            transition_out=tout,
        )
        assert sp.transition_in is not None
        assert sp.transition_out is not None

    def test_to_dict(self) -> None:
        sp = ScenePlan(id="scene-1", name="Introduction")
        d = sp.to_dict()
        assert d["id"] == "scene-1"
        assert d["name"] == "Introduction"
        assert d["shot_plans"] == []
        assert d["subtitle_plans"] == []

    def test_to_dict_with_timing(self) -> None:
        sp = ScenePlan(id="s1", timing_target_seconds=30.0)
        d = sp.to_dict()
        assert d["timing_target_seconds"] == 30.0

    def test_to_dict_without_timing(self) -> None:
        sp = ScenePlan(id="s1")
        d = sp.to_dict()
        assert "timing_target_seconds" not in d

    def test_from_dict(self) -> None:
        sp = ScenePlan.from_dict(
            {
                "id": "scene-2",
                "name": "Conclusion",
            }
        )
        assert sp.id == "scene-2"
        assert sp.name == "Conclusion"

    def test_roundtrip(self) -> None:
        shot = ShotPlan(id="s1", duration_seconds=5.0, visual_description="test")
        narr = NarrationPlan(text="Hello world")
        sub = SubtitlePlan(id="sub1", text="Hello", start_seconds=0.0, end_seconds=1.0)
        tin = TransitionPlan(transition_type="crossfade")
        sp = ScenePlan(
            id="scene-1",
            name="Test Scene",
            shot_plans=[shot],
            narration=narr,
            subtitle_plans=[sub],
            transition_in=tin,
            timing_target_seconds=15.0,
            metadata={"act": 1},
        )
        restored = ScenePlan.from_dict(sp.to_dict())
        assert restored == sp


# ============================================================================
# StoryPlan
# ============================================================================


class TestStoryPlan:
    """Test StoryPlan model."""

    def test_defaults(self) -> None:
        sp = StoryPlan()
        assert sp.scenes == []
        assert sp.title == ""
        assert sp.target_duration_seconds is None
        assert sp.language == "en"
        assert sp.metadata is None

    def test_frozen(self) -> None:
        sp = StoryPlan()
        with pytest.raises(AttributeError):
            sp.title = "changed"  # type: ignore[misc]

    def test_equality(self) -> None:
        s1 = ScenePlan(id="s1")
        sp1 = StoryPlan(scenes=[s1], title="T1")
        sp2 = StoryPlan(scenes=[s1], title="T1")
        assert sp1 == sp2

    def test_to_dict(self) -> None:
        sp = StoryPlan(title="My Story", language="en")
        d = sp.to_dict()
        assert d["title"] == "My Story"
        assert d["language"] == "en"
        assert d["scenes"] == []

    def test_to_dict_with_target(self) -> None:
        sp = StoryPlan(target_duration_seconds=60.0)
        d = sp.to_dict()
        assert d["target_duration_seconds"] == 60.0

    def test_to_dict_without_target(self) -> None:
        sp = StoryPlan()
        d = sp.to_dict()
        assert "target_duration_seconds" not in d

    def test_from_dict(self) -> None:
        sp = StoryPlan.from_dict(
            {
                "title": "Test",
                "language": "fr",
            }
        )
        assert sp.title == "Test"
        assert sp.language == "fr"

    def test_roundtrip(self) -> None:
        shot = ShotPlan(id="s1", duration_seconds=5.0)
        scene = ScenePlan(id="sc1", name="Scene 1", shot_plans=[shot])
        sp = StoryPlan(
            scenes=[scene],
            title="Full Story",
            target_duration_seconds=120.0,
            language="de",
            metadata={"version": 2},
        )
        restored = StoryPlan.from_dict(sp.to_dict())
        assert restored == sp

    def test_scenes_preserved_in_serialization(self) -> None:
        scenes = [
            ScenePlan(id="sc1", name="First"),
            ScenePlan(id="sc2", name="Second"),
        ]
        sp = StoryPlan(scenes=scenes)
        d = sp.to_dict()
        assert len(d["scenes"]) == 2
        assert d["scenes"][0]["id"] == "sc1"
        assert d["scenes"][1]["id"] == "sc2"


# ============================================================================
# ScenePlanRequest
# ============================================================================


class TestScenePlanRequest:
    """Test ScenePlanRequest model."""

    def test_construction(self) -> None:
        req = ScenePlanRequest(script_id="script-1")
        assert req.script_id == "script-1"
        assert req.scenes == []
        assert req.language == "en"
        assert req.target_duration_seconds is None
        assert req.tone == "neutral"

    def test_frozen(self) -> None:
        req = ScenePlanRequest(script_id="s1")
        with pytest.raises(AttributeError):
            req.script_id = "changed"  # type: ignore[misc]

    def test_equality(self) -> None:
        r1 = ScenePlanRequest(script_id="s1", language="en")
        r2 = ScenePlanRequest(script_id="s1", language="en")
        assert r1 == r2

    def test_invalid_empty_script_id(self) -> None:
        with pytest.raises(ValueError, match="script_id"):
            ScenePlanRequest(script_id="")

    def test_invalid_target_duration(self) -> None:
        with pytest.raises(ValueError, match="target_duration_seconds"):
            ScenePlanRequest(script_id="s1", target_duration_seconds=0.0)

    def test_invalid_target_duration_negative(self) -> None:
        with pytest.raises(ValueError, match="target_duration_seconds"):
            ScenePlanRequest(script_id="s1", target_duration_seconds=-10.0)

    def test_to_dict(self) -> None:
        req = ScenePlanRequest(
            script_id="s1",
            language="en",
            tone="cinematic",
        )
        d = req.to_dict()
        assert d["script_id"] == "s1"
        assert d["language"] == "en"
        assert d["tone"] == "cinematic"

    def test_to_dict_with_scenes(self) -> None:
        scenes = [{"id": "sc1", "narration": "Hello"}]
        req = ScenePlanRequest(script_id="s1", scenes=scenes)
        d = req.to_dict()
        assert len(d["scenes"]) == 1

    def test_to_dict_scenes_deep_copied(self) -> None:
        scenes = [{"id": "sc1"}]
        req = ScenePlanRequest(script_id="s1", scenes=scenes)
        d = req.to_dict()
        scenes[0]["id"] = "mutated"
        assert d["scenes"][0]["id"] == "sc1"

    def test_from_dict(self) -> None:
        req = ScenePlanRequest.from_dict(
            {
                "script_id": "s2",
                "language": "es",
                "tone": "dramatic",
            }
        )
        assert req.script_id == "s2"
        assert req.language == "es"

    def test_roundtrip(self) -> None:
        req = ScenePlanRequest(
            script_id="s1",
            scenes=[{"id": "sc1", "narration": "test"}],
            language="ja",
            target_duration_seconds=90.0,
            tone="minimalist",
            metadata={"source": "manual"},
        )
        restored = ScenePlanRequest.from_dict(req.to_dict())
        assert restored == req


# ============================================================================
# Immutability deep tests
# ============================================================================


class TestImmutability:
    """Verify frozen dataclass behavior across models."""

    def test_camera_plan_cannot_mutate_metadata_ref(self) -> None:
        cam = CameraPlan(metadata={"key": "value"})
        # Metadata dict itself is mutable but the attribute is frozen
        with pytest.raises(AttributeError):
            cam.metadata = None  # type: ignore[misc]

    def test_effect_plan_frozen(self) -> None:
        eff = EffectPlan(effect_type="blur")
        with pytest.raises(AttributeError):
            eff.intensity = 0.5  # type: ignore[misc]

    def test_story_plan_frozen(self) -> None:
        sp = StoryPlan(title="test")
        with pytest.raises(AttributeError):
            sp.title = "changed"  # type: ignore[misc]

    def test_shot_plan_frozen(self) -> None:
        sp = ShotPlan(id="s1", duration_seconds=5.0)
        with pytest.raises(AttributeError):
            sp.effects = []  # type: ignore[misc]

    def test_scene_plan_frozen(self) -> None:
        sp = ScenePlan(id="s1")
        with pytest.raises(AttributeError):
            sp.shot_plans = []  # type: ignore[misc]

    def test_request_frozen(self) -> None:
        req = ScenePlanRequest(script_id="s1")
        with pytest.raises(AttributeError):
            req.scenes = []  # type: ignore[misc]


# ============================================================================
# Deterministic equality
# ============================================================================


class TestDeterministicEquality:
    """Verify equality is deterministic across instances."""

    def test_camera_plan_deterministic(self) -> None:
        for _ in range(10):
            a = CameraPlan(motion_preset="pan-left", zoom_end=2.0)
            b = CameraPlan(motion_preset="pan-left", zoom_end=2.0)
            assert a == b

    def test_effect_plan_deterministic(self) -> None:
        for _ in range(10):
            a = EffectPlan(effect_type="blur", intensity=0.5)
            b = EffectPlan(effect_type="blur", intensity=0.5)
            assert a == b

    def test_scene_plan_deterministic(self) -> None:
        for _ in range(10):
            a = ScenePlan(id="s1", name="Test")
            b = ScenePlan(id="s1", name="Test")
            assert a == b

    def test_story_plan_deterministic(self) -> None:
        for _ in range(10):
            a = StoryPlan(title="T", language="en")
            b = StoryPlan(title="T", language="en")
            assert a == b
