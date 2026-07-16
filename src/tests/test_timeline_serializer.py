"""Comprehensive tests for Timeline Engine Milestone 4 — Serialization layer.

Tests cover:

    - Schema version helpers (``get_schema_version``, ``check_schema_version``)
    - AITL dict conversions for every model type:
      ``RationalTime``, ``TimeRange``, ``Transform``, ``CameraMotion``,
      ``Animation``, ``Effect``, ``Transition``, all segment types,
      ``Track``, ``Scene``, ``Timeline``
    - Full round-trip serialization (dict to dict, JSON to object)
    - Deterministic output (sorted keys, stable output)
    - Error cases (malformed JSON, missing schema, unsupported schema)
    - Edge cases (empty collections, optional fields, all segment types)
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from docshort.timeline.exceptions import (
    TimelineSchemaError,
    TimelineValidationError,
)
from docshort.timeline.models import (
    Animation,
    CameraMotion,
    CameraSegment,
    CaptionSegment,
    Effect,
    EffectSegment,
    Gap,
    ImageClip,
    MotionSegment,
    MusicClip,
    NarrationClip,
    RationalTime,
    Scene,
    SFXClip,
    SubtitleSegment,
    Timeline,
    TimeRange,
    Track,
    Transform,
    Transition,
    VideoClip,
    generate_id,
)
from docshort.timeline.serializer import (
    AITL_SCHEMA_ANIMATION,
    AITL_SCHEMA_CAMERA_MOTION,
    AITL_SCHEMA_EFFECT,
    AITL_SCHEMA_RATIONAL_TIME,
    AITL_SCHEMA_SCENE,
    AITL_SCHEMA_TIME_RANGE,
    AITL_SCHEMA_TIMELINE,
    AITL_SCHEMA_TRACK,
    AITL_SCHEMA_TRANSFORM,
    AITL_SCHEMA_TRANSITION,
    ALLOWED_TIMELINE_SCHEMAS,
    DEFAULT_EXPECTED_TIMELINE_SCHEMA,
    _animation_from_aitl,
    _animation_to_aitl,
    _camera_motion_from_aitl,
    _camera_motion_to_aitl,
    _effect_from_aitl,
    _effect_to_aitl,
    _rationaltime_from_aitl,
    _rationaltime_to_aitl,
    _scene_from_aitl,
    _scene_to_aitl,
    _segment_from_aitl,
    _segment_to_aitl,
    _timerange_from_aitl,
    _timerange_to_aitl,
    _track_from_aitl,
    _track_to_aitl,
    _transform_from_aitl,
    _transform_to_aitl,
    _transition_from_aitl,
    _transition_to_aitl,
    aitl_timeline_from_dict,
    aitl_timeline_to_dict,
    check_schema_version,
    deserialize_timeline,
    get_schema_version,
    serialize_timeline,
    timeline_from_dict,
    timeline_from_json,
    timeline_to_dict,
    timeline_to_json,
)

# ===================================================================
# Helpers
# ===================================================================


def _make_rt(value: int = 2400, rate: int = 24) -> RationalTime:
    """Create a standard RationalTime for test fixtures."""
    return RationalTime(value=value, rate=rate)


def _make_tr(start_value: int = 0, dur_value: int = 2400, rate: int = 24) -> TimeRange:
    """Create a standard TimeRange for test fixtures."""
    return TimeRange(
        start_time=RationalTime(value=start_value, rate=rate),
        duration=RationalTime(value=dur_value, rate=rate),
    )


def _make_video_segment(
    timeline_start: int = 0,
    timeline_dur: int = 2400,
) -> VideoClip:
    """Create a standard VideoClip for test fixtures."""
    return VideoClip(
        id=generate_id(),
        name="test_video",
        asset_id=generate_id(),
        source_range=_make_tr(0, 2400),
        timeline_range=_make_tr(timeline_start, timeline_dur),
        transform=Transform(position={"x": 0.0, "y": 0.0}),
        speed=1.0,
    )


def _make_track(
    kind: str = "video",
    segments: list[Any] | None = None,
) -> Track:
    """Create a standard Track for test fixtures."""
    return Track(
        id=generate_id(),
        kind=kind,
        name=f"test_{kind}_track",
        segments=segments or [],
    )


def _make_scene(tracks: list[Track] | None = None) -> Scene:
    """Create a standard Scene for test fixtures."""
    return Scene(
        id=generate_id(),
        name="test_scene",
        tracks=tracks or [],
    )


def _make_timeline(scenes: list[Scene] | None = None) -> Timeline:
    """Create a standard Timeline for test fixtures."""
    return Timeline(
        scenes=scenes or [],
        metadata={"key": "value"},
    )


# ===================================================================
# Test: schema version helpers
# ===================================================================


class TestGetSchemaVersion:
    """Tests for ``get_schema_version`` — extract the ``aitl_schema`` field."""

    def test_extracts_timeline_version(self) -> None:
        """Extract Timeline.1 schema version."""
        data = {"aitl_schema": "Timeline.1", "scenes": []}
        assert get_schema_version(data) == "Timeline.1"

    def test_extracts_scene_version(self) -> None:
        """Extract Scene.1 schema version."""
        data = {"aitl_schema": "Scene.1", "id": "s1"}
        assert get_schema_version(data) == "Scene.1"

    def test_extracts_track_version(self) -> None:
        """Extract Track.1 schema version."""
        data = {"aitl_schema": "Track.1", "id": "t1", "kind": "video", "segments": []}
        assert get_schema_version(data) == "Track.1"

    def test_missing_schema_raises(self) -> None:
        """Raises TimelineSchemaError when aitl_schema is missing."""
        data = {"scenes": []}
        with pytest.raises(TimelineSchemaError, match=r"Missing.*aitl_schema"):
            get_schema_version(data)

    def test_none_schema_raises(self) -> None:
        """Raises TimelineSchemaError when aitl_schema is None."""
        data = {"aitl_schema": None, "scenes": []}
        with pytest.raises(TimelineSchemaError, match=r"Missing.*aitl_schema"):
            get_schema_version(data)


class TestCheckSchemaVersion:
    """Tests for ``check_schema_version`` — validate allowed schema versions."""

    def test_accepts_timeline_1_default(self) -> None:
        """Accept Timeline.1 by default."""
        data = {"aitl_schema": "Timeline.1", "scenes": []}
        check_schema_version(data)  # Should not raise

    def test_accepts_exact_version(self) -> None:
        """Accept an explicitly provided version."""
        data = {"aitl_schema": "Track.1", "id": "t1", "kind": "video", "segments": []}
        check_schema_version(data, expected_version="Track.1")

    def test_rejects_unknown_version(self) -> None:
        """Reject an unknown schema version."""
        data = {"aitl_schema": "Timeline.2", "scenes": []}
        with pytest.raises(TimelineSchemaError, match=r"Unsupported.*Timeline.2"):
            check_schema_version(data)

    def test_rejects_mismatched_expected(self) -> None:
        """Reject when the version does not match the expected version."""
        data = {"aitl_schema": "Scene.1", "id": "s1"}
        with pytest.raises(TimelineSchemaError, match=r"Unsupported.*Scene.1"):
            check_schema_version(data, expected_version="Track.1")

    def test_rejects_missing_schema(self) -> None:
        """Reject when aitl_schema is missing."""
        data = {"scenes": []}
        with pytest.raises(TimelineSchemaError, match=r"Missing.*aitl_schema"):
            check_schema_version(data)


# ===================================================================
# Test: RationalTime serialization
# ===================================================================


class TestRationalTimeSerialization:
    """AITL round-trip tests for ``RationalTime``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        rt = _make_rt(2400, 24)
        result = _rationaltime_to_aitl(rt)
        assert result["aitl_schema"] == AITL_SCHEMA_RATIONAL_TIME
        assert result["value"] == 2400
        assert result["rate"] == 24

    def test_to_aitl_zero_value(self) -> None:
        """Serialize a zero-value RationalTime."""
        rt = RationalTime(value=0, rate=24)
        result = _rationaltime_to_aitl(rt)
        assert result["value"] == 0
        assert result["rate"] == 24

    def test_to_aitl_high_rate(self) -> None:
        """Serialize a RationalTime with a high tick rate."""
        rt = RationalTime(value=90000, rate=90000)
        result = _rationaltime_to_aitl(rt)
        assert result["value"] == 90000
        assert result["rate"] == 90000

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        rt = _make_rt(4800, 48)
        data = _rationaltime_to_aitl(rt)
        restored = _rationaltime_from_aitl(data)
        assert restored == rt
        assert restored.value == 4800
        assert restored.rate == 48

    def test_from_aitl_ignores_extra_keys(self) -> None:
        """Extra keys in the dict do not break deserialization."""
        data = {"aitl_schema": "RationalTime.1", "value": 100, "rate": 25, "extra": True}
        restored = _rationaltime_from_aitl(data)
        assert restored == RationalTime(value=100, rate=25)


# ===================================================================
# Test: TimeRange serialization
# ===================================================================


class TestTimeRangeSerialization:
    """AITL round-trip tests for ``TimeRange``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        tr = _make_tr(0, 2400)
        result = _timerange_to_aitl(tr)
        assert result["aitl_schema"] == AITL_SCHEMA_TIME_RANGE
        assert result["start_time"]["value"] == 0
        assert result["duration"]["value"] == 2400

    def test_to_aitl_nested_rationaltime(self) -> None:
        """Nested RationalTime fields include their own aitl_schema."""
        tr = _make_tr(100, 500)
        result = _timerange_to_aitl(tr)
        assert result["start_time"]["aitl_schema"] == AITL_SCHEMA_RATIONAL_TIME
        assert result["duration"]["aitl_schema"] == AITL_SCHEMA_RATIONAL_TIME

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        tr = _make_tr(200, 4800)
        data = _timerange_to_aitl(tr)
        restored = _timerange_from_aitl(data)
        assert restored == tr
        assert restored.start_time.value == 200
        assert restored.duration.value == 4800


# ===================================================================
# Test: Transform serialization
# ===================================================================


class TestTransformSerialization:
    """AITL round-trip tests for ``Transform``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        tf = Transform(position={"x": 0.0, "y": 0.0})
        result = _transform_to_aitl(tf)
        assert result["aitl_schema"] == AITL_SCHEMA_TRANSFORM
        assert result["position"] == {"x": 0.0, "y": 0.0}

    def test_to_aitl_all_fields(self) -> None:
        """All non-default fields are included in the serialized output."""
        tf = Transform(
            position={"x": 100.0, "y": 200.0},
            scale={"x": 1.5, "y": 1.5},
            rotation=45.0,
            opacity=0.75,
            anchor={"x": 0.5, "y": 0.5},
            size={"width": 1920, "height": 1080},
        )
        result = _transform_to_aitl(tf)
        assert result["position"] == {"x": 100.0, "y": 200.0}
        assert result["scale"] == {"x": 1.5, "y": 1.5}
        assert result["rotation"] == 45.0
        assert result["opacity"] == 0.75
        assert result["anchor"] == {"x": 0.5, "y": 0.5}
        assert result["size"] == {"width": 1920, "height": 1080}

    def test_to_aitl_omits_defaults(self) -> None:
        """Default values (scale=None, rotation=0, opacity=1.0) are omitted."""
        tf = Transform(position={"x": 0.0, "y": 0.0})
        result = _transform_to_aitl(tf)
        assert "scale" not in result
        assert "rotation" not in result
        assert "opacity" not in result

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        tf = Transform(
            position={"x": 100.0, "y": 200.0},
            scale={"x": 2.0, "y": 2.0},
            rotation=90.0,
            opacity=0.5,
        )
        data = _transform_to_aitl(tf)
        restored = _transform_from_aitl(data)
        assert restored == tf

    def test_from_aitl_minimal(self) -> None:
        """Deserialization from minimal input sets defaults correctly."""
        data = {
            "aitl_schema": "Transform.1",
            "position": {"x": 0.0, "y": 0.0},
        }
        restored = _transform_from_aitl(data)
        assert restored.position == {"x": 0.0, "y": 0.0}
        assert restored.scale is None
        assert restored.rotation == 0.0
        assert restored.opacity == 1.0


# ===================================================================
# Test: CameraMotion serialization
# ===================================================================


class TestCameraMotionSerialization:
    """AITL round-trip tests for ``CameraMotion``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        cm = CameraMotion(
            start_frame={"x": 0.0, "y": 0.0, "scale": 1.0},
            end_frame={"x": 100.0, "y": 50.0, "scale": 1.5},
        )
        result = _camera_motion_to_aitl(cm)
        assert result["aitl_schema"] == AITL_SCHEMA_CAMERA_MOTION
        assert result["easing"] == "linear"
        assert result["start_frame"] == {"x": 0.0, "y": 0.0, "scale": 1.0}
        assert result["end_frame"] == {"x": 100.0, "y": 50.0, "scale": 1.5}

    def test_to_aitl_with_motion_type(self) -> None:
        """Motion type and custom easing are serialized when present."""
        cm = CameraMotion(
            start_frame={"x": 0.0, "y": 0.0},
            end_frame={"x": 100.0, "y": 50.0},
            easing="ease-in-out",
            motion_type="zoom-in",
        )
        result = _camera_motion_to_aitl(cm)
        assert result["motion_type"] == "zoom-in"
        assert result["easing"] == "ease-in-out"

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        cm = CameraMotion(
            start_frame={"x": 0.0, "y": 0.0, "scale": 1.0},
            end_frame={"x": 100.0, "y": 50.0, "scale": 1.5},
            easing="ease-out",
            motion_type="pan-right",
        )
        data = _camera_motion_to_aitl(cm)
        restored = _camera_motion_from_aitl(data)
        assert restored.start_frame == cm.start_frame
        assert restored.end_frame == cm.end_frame
        assert restored.easing == cm.easing
        assert restored.motion_type == cm.motion_type

    def test_from_aitl_minimal(self) -> None:
        """Deserialization from minimal input sets defaults correctly."""
        data = {
            "aitl_schema": "CameraMotion.1",
            "easing": "linear",
            "end_frame": {"x": 100.0, "y": 50.0},
            "start_frame": {"x": 0.0, "y": 0.0},
        }
        restored = _camera_motion_from_aitl(data)
        assert restored.easing == "linear"
        assert restored.motion_type is None


# ===================================================================
# Test: Animation serialization
# ===================================================================


class TestAnimationSerialization:
    """AITL round-trip tests for ``Animation``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        anim = Animation(keyframes=[], loop=False)
        result = _animation_to_aitl(anim)
        assert result["aitl_schema"] == AITL_SCHEMA_ANIMATION
        assert result["keyframes"] == []

    def test_to_aitl_with_keyframes(self) -> None:
        """Keyframes and loop flag are serialized correctly."""
        anim = Animation(
            keyframes=[
                {"time": _make_rt(0), "values": {"x": 0.0}},
                {"time": _make_rt(2400), "values": {"x": 100.0}, "easing": "ease-in"},
            ],
            loop=True,
        )
        result = _animation_to_aitl(anim)
        assert result["loop"] is True
        assert len(result["keyframes"]) == 2
        assert result["keyframes"][0]["time"]["aitl_schema"] == AITL_SCHEMA_RATIONAL_TIME
        assert result["keyframes"][0]["values"] == {"x": 0.0}
        assert result["keyframes"][1]["easing"] == "ease-in"

    def test_to_aitl_no_loop_default(self) -> None:
        """Loop key is omitted when loop is False (default)."""
        anim = Animation(keyframes=[{"values": {"x": 0.0}}])
        result = _animation_to_aitl(anim)
        assert "loop" not in result

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        anim = Animation(
            keyframes=[
                {"time": _make_rt(0), "values": {"x": 0.0}},
                {"time": _make_rt(2400), "values": {"x": 100.0}, "easing": "ease-out"},
            ],
            loop=True,
        )
        data = _animation_to_aitl(anim)
        restored = _animation_from_aitl(data)
        assert restored.loop == anim.loop
        assert len(restored.keyframes) == len(anim.keyframes)

    def test_from_aitl_minimal(self) -> None:
        """Deserialization from minimal input sets defaults correctly."""
        data = {
            "aitl_schema": "Animation.1",
            "keyframes": [],
        }
        restored = _animation_from_aitl(data)
        assert restored.keyframes == []
        assert restored.loop is False


# ===================================================================
# Test: Effect serialization
# ===================================================================


class TestEffectSerialization:
    """AITL round-trip tests for ``Effect``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        effect = Effect(id=generate_id(), effect_type="drop-shadow")
        result = _effect_to_aitl(effect)
        assert result["aitl_schema"] == AITL_SCHEMA_EFFECT
        assert result["effect_type"] == "drop-shadow"
        assert result["enabled"] is True

    def test_to_aitl_with_all_fields(self) -> None:
        """All optional fields are included when set."""
        effect = Effect(
            id=generate_id(),
            effect_type="blur",
            enabled=True,
            parameters={"radius": 5.0},
            timeline_range=_make_tr(0, 2400),
            metadata={"note": "test"},
        )
        result = _effect_to_aitl(effect)
        assert result["parameters"] == {"radius": 5.0}
        assert result["timeline_range"]["aitl_schema"] == AITL_SCHEMA_TIME_RANGE
        assert result["metadata"] == {"note": "test"}

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        effect = Effect(
            id=generate_id(),
            effect_type="drop-shadow",
            enabled=False,
            parameters={"offset_x": 2.0, "offset_y": 2.0},
        )
        data = _effect_to_aitl(effect)
        restored = _effect_from_aitl(data)
        assert restored.effect_type == effect.effect_type
        assert restored.enabled == effect.enabled
        assert restored.parameters == effect.parameters

    def test_from_aitl_minimal(self) -> None:
        """Deserialization from minimal input sets defaults correctly."""
        data = {
            "aitl_schema": "Effect.1",
            "effect_type": "glow",
            "enabled": True,
            "id": generate_id(),
        }
        restored = _effect_from_aitl(data)
        assert restored.effect_type == "glow"
        assert restored.enabled is True
        assert restored.parameters is None
        assert restored.timeline_range is None


# ===================================================================
# Test: Transition serialization
# ===================================================================


class TestTransitionSerialization:
    """AITL round-trip tests for ``Transition``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        t = Transition(
            id=generate_id(),
            transition_type="crossfade",
            duration=_make_rt(48),
        )
        result = _transition_to_aitl(t)
        assert result["aitl_schema"] == AITL_SCHEMA_TRANSITION
        assert result["transition_type"] == "crossfade"
        assert result["direction"] == "in-out"

    def test_to_aitl_with_parameters(self) -> None:
        """Optional parameters and metadata are included when set."""
        t = Transition(
            id=generate_id(),
            transition_type="push-left",
            duration=_make_rt(48),
            direction="in",
            parameters={"easing": "ease-in-out"},
            metadata={"note": "custom"},
        )
        result = _transition_to_aitl(t)
        assert result["direction"] == "in"
        assert result["parameters"] == {"easing": "ease-in-out"}
        assert result["metadata"] == {"note": "custom"}

    def test_from_aitl_round_trip(self) -> None:
        """Round-trip serialization preserves all fields."""
        t = Transition(
            id=generate_id(),
            transition_type="crossfade",
            duration=_make_rt(48),
            direction="out",
        )
        data = _transition_to_aitl(t)
        restored = _transition_from_aitl(data)
        assert restored.transition_type == t.transition_type
        assert restored.duration == t.duration
        assert restored.direction == t.direction

    def test_from_aitl_minimal(self) -> None:
        """Deserialization from minimal input sets defaults correctly."""
        data = {
            "aitl_schema": "Transition.1",
            "direction": "in-out",
            "duration": {"value": 48, "rate": 24},
            "id": generate_id(),
            "transition_type": "fade-to-black",
        }
        restored = _transition_from_aitl(data)
        assert restored.transition_type == "fade-to-black"
        assert restored.duration == _make_rt(48)
        assert restored.direction == "in-out"


# ===================================================================
# Test: Segment serialization (all 11 types)
# ===================================================================


class TestSegmentSerialization:
    """AITL round-trip tests for all 11 segment types."""

    def test_video_clip_round_trip(self) -> None:
        """VideoClip round-trips with all fields preserved."""
        seg = _make_video_segment()
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "VideoClip.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, VideoClip)
        assert restored.id == seg.id
        assert restored.name == seg.name
        assert restored.asset_id == seg.asset_id
        assert restored.source_range == seg.source_range
        assert restored.timeline_range == seg.timeline_range

    def test_image_clip_round_trip(self) -> None:
        """ImageClip round-trips with all fields preserved."""
        seg = ImageClip(
            id=generate_id(),
            name="test_image",
            asset_id=generate_id(),
            timeline_range=_make_tr(0, 2400),
            transform=Transform(position={"x": 0.0, "y": 0.0}),
            camera_motion=CameraMotion(
                start_frame={"x": 0.0, "y": 0.0},
                end_frame={"x": 100.0, "y": 50.0},
            ),
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "ImageClip.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, ImageClip)
        assert restored.id == seg.id
        assert restored.transform == seg.transform
        assert restored.camera_motion is not None
        assert restored.camera_motion.start_frame == seg.camera_motion.start_frame

    def test_caption_segment_round_trip(self) -> None:
        """CaptionSegment round-trips with all fields preserved."""
        seg = CaptionSegment(
            id=generate_id(),
            name="test_caption",
            text="Hello world",
            timeline_range=_make_tr(0, 2400),
            words=[{"start": 0, "end": 100, "text": "Hello"}],
            style={"font_size": 24},
            playback_behavior="word-by-word",
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "Caption.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, CaptionSegment)
        assert restored.text == seg.text
        assert restored.words == seg.words
        assert restored.style == seg.style
        assert restored.playback_behavior == seg.playback_behavior

    def test_subtitle_segment_round_trip(self) -> None:
        """SubtitleSegment round-trips with all fields preserved."""
        seg = SubtitleSegment(
            id=generate_id(),
            name="test_subtitle",
            text="Subtitle text",
            timeline_range=_make_tr(0, 2400),
            style={"font_size": 18, "color": "#ffffff"},
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "Subtitle.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, SubtitleSegment)
        assert restored.text == seg.text
        assert restored.style == seg.style

    def test_narration_clip_round_trip(self) -> None:
        """NarrationClip round-trips with all fields preserved."""
        seg = NarrationClip(
            id=generate_id(),
            name="test_narration",
            asset_id=generate_id(),
            source_range=_make_tr(0, 2400),
            timeline_range=_make_tr(0, 2400),
            voice="voice-1",
            volume=0.8,
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "NarrationClip.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, NarrationClip)
        assert restored.voice == seg.voice
        assert restored.volume == seg.volume

    def test_music_clip_round_trip(self) -> None:
        """MusicClip round-trips with all fields preserved."""
        seg = MusicClip(
            id=generate_id(),
            name="test_music",
            asset_id=generate_id(),
            source_range=_make_tr(0, 4800),
            timeline_range=_make_tr(0, 4800),
            volume=0.5,
            duck_groups=["voiceover"],
            fade_in=_make_rt(48),
            fade_out=_make_rt(48),
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "MusicClip.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, MusicClip)
        assert restored.duck_groups == seg.duck_groups
        assert restored.fade_in == seg.fade_in
        assert restored.fade_out == seg.fade_out

    def test_sfx_clip_round_trip(self) -> None:
        """SFXClip round-trips with all fields preserved."""
        seg = SFXClip(
            id=generate_id(),
            name="test_sfx",
            asset_id=generate_id(),
            source_range=_make_tr(0, 1200),
            timeline_range=_make_tr(0, 1200),
            volume=0.3,
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "SFXClip.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, SFXClip)
        assert restored.volume == seg.volume

    def test_effect_segment_round_trip(self) -> None:
        """EffectSegment round-trips with all fields preserved."""
        seg = EffectSegment(
            id=generate_id(),
            name="test_effect_seg",
            effect=Effect(
                id=generate_id(),
                effect_type="blur",
                parameters={"radius": 3.0},
            ),
            timeline_range=_make_tr(0, 2400),
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "EffectSegment.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, EffectSegment)
        assert restored.effect is not None
        assert restored.effect.effect_type == "blur"

    def test_camera_segment_round_trip(self) -> None:
        """CameraSegment round-trips with all fields preserved."""
        seg = CameraSegment(
            id=generate_id(),
            name="test_cam_seg",
            camera_motion=CameraMotion(
                start_frame={"x": 0.0, "y": 0.0},
                end_frame={"x": 100.0, "y": 50.0},
                easing="ease-in-out",
            ),
            timeline_range=_make_tr(0, 2400),
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "CameraSegment.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, CameraSegment)
        assert restored.camera_motion is not None
        assert restored.camera_motion.easing == "ease-in-out"

    def test_motion_segment_round_trip(self) -> None:
        """MotionSegment round-trips with all fields preserved."""
        seg = MotionSegment(
            id=generate_id(),
            name="test_motion_seg",
            animation=Animation(
                keyframes=[
                    {"time": _make_rt(0), "values": {"x": 0.0}},
                    {"time": _make_rt(2400), "values": {"x": 100.0}},
                ],
                loop=True,
            ),
            timeline_range=_make_tr(0, 2400),
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "MotionSegment.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, MotionSegment)
        assert restored.animation is not None
        assert restored.animation.loop is True

    def test_gap_round_trip(self) -> None:
        """Gap round-trips with all fields preserved."""
        seg = Gap(
            id=generate_id(),
            name="test_gap",
            timeline_range=_make_tr(0, 2400),
        )
        data = _segment_to_aitl(seg)
        assert data["aitl_schema"] == "Gap.1"
        restored = _segment_from_aitl(data)
        assert isinstance(restored, Gap)
        assert restored.timeline_range == seg.timeline_range

    def test_unknown_schema_raises(self) -> None:
        """Unknown segment schema raises TimelineValidationError."""
        data = {"aitl_schema": "Unknown.1", "id": "x"}
        with pytest.raises(TimelineValidationError, match=r"Unknown.*Unknown.1"):
            _segment_from_aitl(data)

    def test_segment_no_schema_raises(self) -> None:
        """Segment data without aitl_schema raises TimelineValidationError."""
        data = {"id": "x"}
        with pytest.raises(TimelineValidationError, match=r"Unknown.*"):
            _segment_from_aitl(data)


# ===================================================================
# Test: Track serialization
# ===================================================================


class TestTrackSerialization:
    """AITL round-trip tests for ``Track``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        track = _make_track()
        result = _track_to_aitl(track)
        assert result["aitl_schema"] == AITL_SCHEMA_TRACK
        assert result["kind"] == "video"
        assert result["segments"] == []

    def test_to_aitl_with_segments(self) -> None:
        """Segments are recursively serialized with their own aitl_schema."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        result = _track_to_aitl(track)
        assert len(result["segments"]) == 1
        assert result["segments"][0]["aitl_schema"] == "VideoClip.1"

    def test_to_aitl_with_effects(self) -> None:
        """Track-level effects are recursively serialized."""
        effect = Effect(id=generate_id(), effect_type="glow")
        track = Track(
            id=generate_id(),
            kind="video",
            name="fx_track",
            effects=[effect],
        )
        result = _track_to_aitl(track)
        assert len(result["effects"]) == 1
        assert result["effects"][0]["aitl_schema"] == AITL_SCHEMA_EFFECT

    def test_to_aitl_with_name(self) -> None:
        """Name and metadata are included when present."""
        track = Track(
            id=generate_id(),
            kind="audio",
            name="Audio Track",
            metadata={"tracking": "yes"},
        )
        result = _track_to_aitl(track)
        assert result["name"] == "Audio Track"
        assert result["metadata"] == {"tracking": "yes"}

    def test_from_aitl_with_schema(self) -> None:
        """Deserialize from a valid AITL dict."""
        data = {
            "aitl_schema": "Track.1",
            "id": generate_id(),
            "kind": "video",
            "segments": [],
        }
        restored = _track_from_aitl(data)
        assert isinstance(restored, Track)
        assert restored.kind == "video"

    def test_from_aitl_missing_schema_raises(self) -> None:
        """Missing aitl_schema raises TimelineSchemaError."""
        data = {"id": generate_id(), "kind": "video", "segments": []}
        with pytest.raises(TimelineSchemaError, match=r"Missing.*aitl_schema"):
            _track_from_aitl(data)

    def test_from_aitl_wrong_schema_raises(self) -> None:
        """Wrong aitl_schema value raises TimelineSchemaError."""
        data = {"aitl_schema": "Scene.1", "id": generate_id(), "kind": "video", "segments": []}
        with pytest.raises(TimelineSchemaError, match=r"Unsupported.*Scene.1"):
            _track_from_aitl(data)


# ===================================================================
# Test: Scene serialization
# ===================================================================


class TestSceneSerialization:
    """AITL round-trip tests for ``Scene``."""

    def test_to_aitl_includes_schema(self) -> None:
        """Serialized dict includes the aitl_schema field."""
        scene = _make_scene()
        result = _scene_to_aitl(scene)
        assert result["aitl_schema"] == AITL_SCHEMA_SCENE
        assert result["tracks"] == []

    def test_to_aitl_with_tracks(self) -> None:
        """Tracks are recursively serialized with their own aitl_schema."""
        track = _make_track(segments=[_make_video_segment()])
        scene = _make_scene(tracks=[track])
        result = _scene_to_aitl(scene)
        assert len(result["tracks"]) == 1
        assert result["tracks"][0]["aitl_schema"] == AITL_SCHEMA_TRACK

    def test_to_aitl_with_transitions(self) -> None:
        """Scene transitions are recursively serialized."""
        t = Transition(
            id=generate_id(),
            transition_type="crossfade",
            duration=_make_rt(48),
        )
        scene = Scene(
            id=generate_id(),
            name="with_transition",
            transitions=[t],
        )
        result = _scene_to_aitl(scene)
        assert len(result["transitions"]) == 1
        assert result["transitions"][0]["aitl_schema"] == AITL_SCHEMA_TRANSITION

    def test_to_aitl_with_duration_and_start(self) -> None:
        """Duration and start_time are serialized with their own aitl_schema."""
        scene = Scene(
            id=generate_id(),
            duration=_make_rt(2400),
            start_time=_make_rt(0),
        )
        result = _scene_to_aitl(scene)
        assert result["duration"]["aitl_schema"] == AITL_SCHEMA_RATIONAL_TIME
        assert result["start_time"]["aitl_schema"] == AITL_SCHEMA_RATIONAL_TIME

    def test_from_aitl_with_schema(self) -> None:
        """Deserialize from a valid AITL dict."""
        data = {
            "aitl_schema": "Scene.1",
            "id": generate_id(),
            "tracks": [],
        }
        restored = _scene_from_aitl(data)
        assert isinstance(restored, Scene)
        assert restored.tracks == []

    def test_from_aitl_wrong_schema_raises(self) -> None:
        """Wrong aitl_schema value raises TimelineSchemaError."""
        data = {"aitl_schema": "Track.1", "id": generate_id(), "tracks": []}
        with pytest.raises(TimelineSchemaError, match=r"Unsupported.*Track.1"):
            _scene_from_aitl(data)

    def test_from_aitl_full_round_trip(self) -> None:
        """Full round-trip preserves all scene fields."""
        track = _make_track(segments=[_make_video_segment()])
        scene = _make_scene(tracks=[track])
        data = _scene_to_aitl(scene)
        restored = _scene_from_aitl(data)
        assert restored.id == scene.id
        assert restored.name == scene.name
        assert len(restored.tracks) == len(scene.tracks)
        assert restored.tracks[0].id == track.id


# ===================================================================
# Test: Timeline serialization (full AITL round-trip)
# ===================================================================


class TestTimelineAITLSerialization:
    """Full AITL round-trip for Timeline via aitl_timeline_to_dict/aitl_timeline_from_dict."""

    def test_empty_timeline_to_aitl(self) -> None:
        """Empty timeline serializes with aitl_schema and metadata."""
        tl = _make_timeline(scenes=[])
        result = aitl_timeline_to_dict(tl)
        assert result["aitl_schema"] == AITL_SCHEMA_TIMELINE
        assert result["scenes"] == []
        assert result["metadata"] == {"key": "value"}

    def test_empty_timeline_no_metadata(self) -> None:
        """Empty timeline without metadata omits the metadata key."""
        tl = Timeline()
        result = aitl_timeline_to_dict(tl)
        assert "metadata" not in result
        assert result["scenes"] == []

    def test_timeline_with_one_scene(self) -> None:
        """Timeline with one scene serializes all nested objects."""
        tl = _make_timeline(scenes=[_make_scene(tracks=[_make_track()])])
        result = aitl_timeline_to_dict(tl)
        assert len(result["scenes"]) == 1
        assert result["scenes"][0]["aitl_schema"] == AITL_SCHEMA_SCENE
        assert result["scenes"][0]["tracks"][0]["aitl_schema"] == AITL_SCHEMA_TRACK

    def test_from_dict_empty(self) -> None:
        """Deserialize empty timeline dict."""
        data = {
            "aitl_schema": "Timeline.1",
            "scenes": [],
        }
        restored = aitl_timeline_from_dict(data)
        assert isinstance(restored, Timeline)
        assert restored.scenes == []
        assert restored.metadata is None

    def test_from_dict_with_metadata(self) -> None:
        """Deserialize timeline dict with metadata."""
        data = {
            "aitl_schema": "Timeline.1",
            "scenes": [],
            "metadata": {"key": "value"},
        }
        restored = aitl_timeline_from_dict(data)
        assert restored.metadata == {"key": "value"}

    def test_from_dict_wrong_schema_raises(self) -> None:
        """Wrong schema version raises TimelineSchemaError."""
        data = {"aitl_schema": "Timeline.2", "scenes": []}
        with pytest.raises(TimelineSchemaError, match=r"Unsupported.*Timeline.2"):
            aitl_timeline_from_dict(data)

    def test_from_dict_missing_schema_raises(self) -> None:
        """Missing aitl_schema raises TimelineSchemaError."""
        data = {"scenes": []}
        with pytest.raises(TimelineSchemaError, match=r"Missing.*aitl_schema"):
            aitl_timeline_from_dict(data)

    def test_full_round_trip_single_scene(self) -> None:
        """Full round-trip preserves all fields across all nesting levels."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        scene = _make_scene(tracks=[track])
        tl = _make_timeline(scenes=[scene])

        data = aitl_timeline_to_dict(tl)
        restored = aitl_timeline_from_dict(data)

        assert isinstance(restored, Timeline)
        assert len(restored.scenes) == 1
        assert restored.scenes[0].id == scene.id
        assert len(restored.scenes[0].tracks) == 1
        assert restored.scenes[0].tracks[0].id == track.id
        assert len(restored.scenes[0].tracks[0].segments) == 1
        restored_seg = restored.scenes[0].tracks[0].segments[0]
        assert isinstance(restored_seg, VideoClip)
        assert restored_seg.id == seg.id
        assert restored_seg.name == seg.name
        assert restored_seg.asset_id == seg.asset_id

    def test_full_round_trip_multiple_scenes(self) -> None:
        """Round-trip with three scenes of different track kinds preserves all data."""
        scenes: list[Scene] = []
        for kind in ("video", "audio", "caption"):
            if kind == "video":
                seg: Any = _make_video_segment()
            elif kind == "audio":
                seg = MusicClip(
                    id=generate_id(),
                    asset_id=generate_id(),
                    timeline_range=_make_tr(0, 2400),
                )
            else:
                seg = CaptionSegment(
                    id=generate_id(),
                    text="Caption text",
                    timeline_range=_make_tr(0, 2400),
                )
            track = _make_track(kind=kind, segments=[seg])
            scenes.append(_make_scene(tracks=[track]))

        tl = _make_timeline(scenes=scenes)
        data = aitl_timeline_to_dict(tl)
        restored = aitl_timeline_from_dict(data)

        assert len(restored.scenes) == 3
        for i, kind in enumerate(("video", "audio", "caption")):
            assert restored.scenes[i].tracks[0].kind == kind
            assert restored.scenes[i].tracks[0].segments[0].timeline_range is not None


# ===================================================================
# Test: JSON serialization
# ===================================================================


class TestTimelineJSONSerialization:
    """JSON-level serialization via timeline_to_json / timeline_from_json."""

    def test_to_json_round_trip(self) -> None:
        """JSON serialization round-trips correctly."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        scene = _make_scene(tracks=[track])
        tl = _make_timeline(scenes=[scene])

        json_str = timeline_to_json(tl)
        assert isinstance(json_str, str)
        assert '"aitl_schema"' in json_str
        assert '"Timeline.1"' in json_str

        restored = timeline_from_json(json_str)
        assert isinstance(restored, Timeline)
        assert len(restored.scenes) == 1

    def test_to_json_deterministic(self) -> None:
        """Same timeline produces identical JSON strings."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        scene = _make_scene(tracks=[track])
        tl = _make_timeline(scenes=[scene])

        json1 = timeline_to_json(tl)
        json2 = timeline_to_json(tl)
        assert json1 == json2

    def test_to_json_deterministic_across_instances(self) -> None:
        """Two timelines with equal content produce identical JSON."""
        seg1 = VideoClip(
            id="fixed-id-0000-0000-000000000001",
            name="clip",
            timeline_range=_make_tr(0, 2400),
        )
        track1 = Track(
            id="fixed-track-0000-0000-000000000001",
            kind="video",
            segments=[seg1],
        )
        scene1 = Scene(
            id="fixed-scene-0000-0000-000000000001",
            tracks=[track1],
        )
        tl1 = Timeline(scenes=[scene1])

        seg2 = VideoClip(
            id="fixed-id-0000-0000-000000000001",
            name="clip",
            timeline_range=_make_tr(0, 2400),
        )
        track2 = Track(
            id="fixed-track-0000-0000-000000000001",
            kind="video",
            segments=[seg2],
        )
        scene2 = Scene(
            id="fixed-scene-0000-0000-000000000001",
            tracks=[track2],
        )
        tl2 = Timeline(scenes=[scene2])

        json1 = timeline_to_json(tl1)
        json2 = timeline_to_json(tl2)
        assert json1 == json2

    def test_to_json_sorted_keys(self) -> None:
        """JSON output must have sorted keys."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        scene = _make_scene(tracks=[track])
        tl = _make_timeline(scenes=[scene])

        json_str = timeline_to_json(tl)
        data = json.loads(json_str)
        keys = list(data.keys())
        assert keys == sorted(keys)

    def test_from_json_malformed_raises(self) -> None:
        """Malformed JSON raises TimelineValidationError."""
        with pytest.raises(TimelineValidationError, match="Malformed JSON"):
            timeline_from_json("{bad json}")

    def test_from_json_non_object_raises(self) -> None:
        """Non-object JSON raises TimelineValidationError."""
        with pytest.raises(TimelineValidationError, match="Expected a JSON object"):
            timeline_from_json('"just a string"')

    def test_from_json_wrong_schema_raises(self) -> None:
        """JSON with wrong schema version raises TimelineSchemaError."""
        json_str = '{"aitl_schema": "Timeline.2", "scenes": []}'
        with pytest.raises(TimelineSchemaError, match=r"Unsupported.*Timeline.2"):
            timeline_from_json(json_str)


# ===================================================================
# Test: Top-level convenience wrappers
# ===================================================================


class TestTopLevelWrappers:
    """Tests for serialize_timeline and deserialize_timeline."""

    def test_serialize_round_trip(self) -> None:
        """Serialize/deserialize round-trip preserves all data."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        scene = _make_scene(tracks=[track])
        tl = _make_timeline(scenes=[scene])

        json_str = serialize_timeline(tl)
        restored = deserialize_timeline(json_str)
        assert isinstance(restored, Timeline)
        assert len(restored.scenes) == 1
        assert len(restored.scenes[0].tracks) == 1
        assert len(restored.scenes[0].tracks[0].segments) == 1

    def test_deserialize_handles_realistic_json(self) -> None:
        """Deserialize a realistic multi-track JSON string."""
        json_str = """{
    "aitl_schema": "Timeline.1",
    "scenes": [
        {
            "aitl_schema": "Scene.1",
            "id": "scene-01",
            "tracks": [
                {
                    "aitl_schema": "Track.1",
                    "id": "track-video",
                    "kind": "video",
                    "segments": [
                        {
                            "aitl_schema": "VideoClip.1",
                            "asset_id": "asset-001",
                            "id": "clip-001",
                            "name": "Intro",
                            "source_range": {
                                "duration": {"rate": 24, "value": 2400},
                                "start_time": {"rate": 24, "value": 0}
                            },
                            "timeline_range": {
                                "duration": {"rate": 24, "value": 2400},
                                "start_time": {"rate": 24, "value": 0}
                            }
                        }
                    ]
                },
                {
                    "aitl_schema": "Track.1",
                    "id": "track-audio",
                    "kind": "audio",
                    "segments": [
                        {
                            "aitl_schema": "MusicClip.1",
                            "asset_id": "asset-002",
                            "id": "music-001",
                            "source_range": {
                                "duration": {"rate": 24, "value": 2400},
                                "start_time": {"rate": 24, "value": 0}
                            },
                            "timeline_range": {
                                "duration": {"rate": 24, "value": 2400},
                                "start_time": {"rate": 24, "value": 0}
                            }
                        }
                    ]
                }
            ]
        }
    ]
}"""
        tl = deserialize_timeline(json_str)
        assert len(tl.scenes) == 1
        assert len(tl.scenes[0].tracks) == 2
        assert tl.scenes[0].tracks[0].kind == "video"
        assert tl.scenes[0].tracks[1].kind == "audio"
        assert isinstance(tl.scenes[0].tracks[0].segments[0], VideoClip)
        assert isinstance(tl.scenes[0].tracks[1].segments[0], MusicClip)

    def test_serialize_empty_timeline(self) -> None:
        """Serialize an empty timeline correctly."""
        tl = Timeline()
        json_str = serialize_timeline(tl)
        data = json.loads(json_str)
        assert data["scenes"] == []
        assert data["aitl_schema"] == "Timeline.1"

    def test_deserialize_empty_timeline(self) -> None:
        """Deserialize an empty timeline correctly."""
        tl = deserialize_timeline('{"aitl_schema": "Timeline.1", "scenes": []}')
        assert tl.scenes == []


# ===================================================================
# Test: timeline_to_dict / timeline_from_dict (convenience aliases)
# ===================================================================


class TestTimelineDictAliases:
    """Tests for timeline_to_dict and timeline_from_dict as aliases."""

    def test_to_dict_alias(self) -> None:
        """timeline_to_dict produces the same output as aitl_timeline_to_dict."""
        tl = _make_timeline()
        result = timeline_to_dict(tl)
        assert result["aitl_schema"] == AITL_SCHEMA_TIMELINE

    def test_from_dict_alias(self) -> None:
        """timeline_from_dict produces the same output as aitl_timeline_from_dict."""
        data = {"aitl_schema": "Timeline.1", "scenes": []}
        restored = timeline_from_dict(data)
        assert isinstance(restored, Timeline)

    def test_alias_round_trip(self) -> None:
        """timeline_to_dict/timeline_from_dict round-trip preserves data."""
        seg = _make_video_segment()
        track = _make_track(segments=[seg])
        scene = _make_scene(tracks=[track])
        tl = _make_timeline(scenes=[scene])

        data = timeline_to_dict(tl)
        restored = timeline_from_dict(data)
        assert len(restored.scenes) == 1
        assert len(restored.scenes[0].tracks[0].segments) == 1


# ===================================================================
# Test: Edge cases and additional coverage
# ===================================================================


class TestSerializationEdgeCases:
    """Edge cases for serialization."""

    def test_timeline_with_all_track_kinds(self) -> None:
        """Timeline with all four track kinds serializes correctly."""
        seg_video = _make_video_segment()
        seg_caption = CaptionSegment(
            id=generate_id(),
            text="caption",
            timeline_range=_make_tr(0, 2400),
        )
        seg_audio = MusicClip(
            id=generate_id(),
            asset_id=generate_id(),
            timeline_range=_make_tr(0, 2400),
        )
        seg_effects = EffectSegment(
            id=generate_id(),
            effect=Effect(id=generate_id(), effect_type="blur"),
            timeline_range=_make_tr(0, 2400),
        )

        track_video = _make_track(kind="video", segments=[seg_video])
        track_caption = _make_track(kind="caption", segments=[seg_caption])
        track_audio = _make_track(kind="audio", segments=[seg_audio])
        track_effects = _make_track(kind="effects", segments=[seg_effects])

        scene = Scene(
            id=generate_id(),
            tracks=[track_video, track_caption, track_audio, track_effects],
        )
        tl = _make_timeline(scenes=[scene])

        data = aitl_timeline_to_dict(tl)
        restored = aitl_timeline_from_dict(data)

        assert len(restored.scenes[0].tracks) == 4
        kinds = {t.kind for t in restored.scenes[0].tracks}
        assert kinds == {"video", "caption", "audio", "effects"}

    def test_segment_with_all_optional_fields(self) -> None:
        """Segment with all optional fields set round-trips correctly."""
        seg = VideoClip(
            id=generate_id(),
            name="full_clip",
            asset_id=generate_id(),
            source_range=_make_tr(0, 4800),
            timeline_range=_make_tr(0, 4800),
            transform=Transform(
                position={"x": 100.0, "y": 200.0},
                scale={"x": 2.0, "y": 2.0},
                rotation=45.0,
                opacity=0.8,
                anchor={"x": 0.5, "y": 0.5},
            ),
            speed=2.0,
            effects=[
                Effect(id=generate_id(), effect_type="shadow", enabled=True),
            ],
            metadata={"note": "test"},
        )
        data = _segment_to_aitl(seg)
        restored = _segment_from_aitl(data)
        assert isinstance(restored, VideoClip)
        assert restored.name == seg.name
        assert restored.speed == seg.speed
        assert restored.transform == seg.transform
        assert restored.effects is not None
        assert len(restored.effects) == 1
        assert restored.metadata == {"note": "test"}

    def test_scene_with_transitions_round_trip(self) -> None:
        """Scene with transitions serializes and deserializes correctly."""
        t1 = Transition(
            id=generate_id(),
            transition_type="crossfade",
            duration=_make_rt(48),
            direction="in-out",
        )
        t2 = Transition(
            id=generate_id(),
            transition_type="push-left",
            duration=_make_rt(24),
            direction="out",
            parameters={"easing": "linear"},
        )
        scene = Scene(
            id=generate_id(),
            name="transition_scene",
            transitions=[t1, t2],
        )
        data = _scene_to_aitl(scene)
        restored = _scene_from_aitl(data)
        assert len(restored.transitions) == 2
        assert restored.transitions[0].transition_type == "crossfade"
        assert restored.transitions[1].transition_type == "push-left"

    def test_track_with_effects_round_trip(self) -> None:
        """Track with effects serializes and deserializes correctly."""
        effect = Effect(
            id=generate_id(),
            effect_type="color-grade",
            parameters={"saturation": 1.2},
            enabled=True,
        )
        track = Track(
            id=generate_id(),
            kind="video",
            name="graded_track",
            segments=[_make_video_segment()],
            effects=[effect],
        )
        data = _track_to_aitl(track)
        restored = _track_from_aitl(data)
        assert restored.effects is not None
        assert len(restored.effects) == 1
        assert restored.effects[0].effect_type == "color-grade"
        assert restored.effects[0].parameters == {"saturation": 1.2}

    def test_timeline_metadata_round_trip(self) -> None:
        """Timeline metadata round-trips correctly."""
        tl = Timeline(
            metadata={
                "title": "My Doc",
                "version": 2,
                "tags": ["doc", "short"],
                "nested": {"enabled": True},
            },
        )
        data = aitl_timeline_to_dict(tl)
        restored = aitl_timeline_from_dict(data)
        assert restored.metadata == tl.metadata

    def test_default_indent_is_two(self) -> None:
        """Default serialization uses indent=2."""
        tl = Timeline()
        json_str = serialize_timeline(tl)
        lines = json_str.split("\n")
        assert len(lines) > 1  # Multi-line with indent
        # The closing brace should be on its own line at indent 0
        assert lines[-1] == "}"

    def test_compact_json(self) -> None:
        """Passing indent=None produces compact JSON."""
        tl = Timeline()
        json_str = serialize_timeline(tl, indent=None)
        assert "\n" not in json_str

    def test_ensure_ascii_true(self) -> None:
        """With ensure_ascii=True, non-ASCII characters are escaped."""
        tl = Timeline(metadata={"note": "caf\u00e9"})
        json_str = serialize_timeline(tl, ensure_ascii=True)
        assert "\\u00e9" in json_str

    def test_ensure_ascii_false(self) -> None:
        """With ensure_ascii=False (default), UTF-8 is preserved."""
        tl = Timeline(metadata={"note": "caf\u00e9"})
        json_str = serialize_timeline(tl, ensure_ascii=False)
        assert "caf\u00e9" in json_str


# ===================================================================
# Test: verify ALLOWED_TIMELINE_SCHEMAS constant
# ===================================================================


class TestConstants:
    """Validation of serializer constants."""

    def test_allowed_timeline_schemas_contains_timeline_1(self) -> None:
        """ALLOWED_TIMELINE_SCHEMAS includes Timeline.1."""
        assert "Timeline.1" in ALLOWED_TIMELINE_SCHEMAS

    def test_default_expected_timeline_schema(self) -> None:
        """DEFAULT_EXPECTED_TIMELINE_SCHEMA is Timeline.1."""
        assert DEFAULT_EXPECTED_TIMELINE_SCHEMA == "Timeline.1"
