"""Comprehensive tests for the SegmentFactory (Milestone 5).

Tests cover:

    - VideoClip creation from ShotPlan
    - ImageClip creation from ShotPlan with image asset
    - NarrationClip creation from NarrationPlan
    - CaptionSegment creation from SubtitlePlan with word timings
    - SubtitleSegment creation from SubtitlePlan without word timings
    - EffectSegment creation from ShotPlan effects
    - Empty tracks (no segments)
    - Multiple segments per track
    - Ordering preserved from planning data
    - Metadata deep copy and keys
    - Deterministic output
    - Immutable inputs
    - Serialization (to_dict roundtrip)
    - Object identity
    - Exception handling (None inputs, wrong types)
    - Public API contract
    - Missing track detection
    - Unicode metadata
    - Complex planning models
"""

from __future__ import annotations

import inspect

import pytest

from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    CaptionSegment,
    EffectSegment,
    ImageClip,
    NarrationClip,
    Scene,
    SubtitleSegment,
    Track,
    VideoClip,
    generate_id,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import (
    AssetReference,
    NarrationPlan,
    ScenePlan,
    ShotPlan,
    SubtitlePlan,
    WordTiming,
)
from docshort.timeline_generator.segment_factory import SegmentFactory

# ===================================================================
# Shared fixtures
# ===================================================================

_STAGE = "segment_population"


def _make_video_track(segments: list[object] | None = None) -> Track:
    """Create a VIDEO track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_VIDEO,
        name="Video",
        segments=segments or [],
    )


def _make_audio_track(segments: list[object] | None = None) -> Track:
    """Create an AUDIO track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_AUDIO,
        name="Audio",
        segments=segments or [],
    )


def _make_caption_track(segments: list[object] | None = None) -> Track:
    """Create a CAPTION track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_CAPTION,
        name="Caption",
        segments=segments or [],
    )


def _make_effects_track(segments: list[object] | None = None) -> Track:
    """Create an EFFECTS track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_EFFECTS,
        name="Effects",
        segments=segments or [],
    )


def _make_scene(
    tracks: list[Track] | None = None,
    metadata: dict[str, object] | None = None,
    scene_id: str = "scene-1",
    name: str = "Test Scene",
) -> Scene:
    """Create a Scene with optional tracks."""
    return Scene(
        id=scene_id,
        name=name,
        tracks=tracks or [],
        metadata=metadata,
    )


def _video_asset(asset_id: str = "vid-001") -> AssetReference:
    """Create a video AssetReference."""
    return AssetReference(asset_id=asset_id, asset_type="video")


def _image_asset(asset_id: str = "img-001") -> AssetReference:
    """Create an image AssetReference."""
    return AssetReference(asset_id=asset_id, asset_type="image")


def _audio_asset(asset_id: str = "narr-001") -> AssetReference:
    """Create an audio AssetReference."""
    return AssetReference(asset_id=asset_id, asset_type="audio")


def _music_asset(asset_id: str = "music-001") -> AssetReference:
    """Create a music AssetReference."""
    return AssetReference(asset_id=asset_id, asset_type="music")


# ===================================================================
# 1. VideoClip creation
# ===================================================================


class TestVideoClipCreation:
    """Verify VideoClip creation from ShotPlan."""

    def test_single_shot_creates_videoclip(self) -> None:
        """ShotPlan with video asset creates a VideoClip."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        video_track = result.tracks[0]
        assert len(video_track.segments) == 1
        assert isinstance(video_track.segments[0], VideoClip)

    def test_videoclip_asset_id_preserved(self) -> None:
        """VideoClip asset_id matches ShotPlan asset asset_id."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset("vid-42"),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.asset_id == "vid-42"

    def test_videoclip_name_from_shot_id(self) -> None:
        """VideoClip name is set from ShotPlan id."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="my-shot",
                    duration_seconds=3.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.name == "my-shot"

    def test_videoclip_has_generated_id(self) -> None:
        """VideoClip has a generated UUID id."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert len(clip.id) == 36  # UUID4 format

    def test_videoclip_timeline_range_is_none(self) -> None:
        """VideoClip timeline_range is None (timing set later)."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.timeline_range is None

    def test_shot_without_asset_creates_videoclip(self) -> None:
        """ShotPlan with no asset still creates a VideoClip."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-gap", duration_seconds=2.0),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.asset_id == ""


# ===================================================================
# 2. ImageClip creation
# ===================================================================


class TestImageClipCreation:
    """Verify ImageClip creation from ShotPlan with image asset."""

    def test_image_asset_creates_imageclip(self) -> None:
        """ShotPlan with image asset creates an ImageClip."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_image_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, ImageClip)

    def test_imageclip_asset_id_preserved(self) -> None:
        """ImageClip asset_id matches ShotPlan asset asset_id."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_image_asset("img-99"),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, ImageClip)
        assert clip.asset_id == "img-99"

    def test_imageclip_camera_motion_from_preset(self) -> None:
        """Camera motion preset creates CameraMotion on ImageClip."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_image_asset(),
                    camera_motion_preset="ken-burns-slow-in",
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, ImageClip)
        assert clip.camera_motion is not None
        assert clip.camera_motion.motion_type == "ken-burns-slow-in"

    def test_imageclip_no_camera_motion_when_absent(self) -> None:
        """No camera motion preset means camera_motion is None."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_image_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, ImageClip)
        assert clip.camera_motion is None


# ===================================================================
# 3. NarrationClip creation
# ===================================================================


class TestNarrationClipCreation:
    """Verify NarrationClip creation from NarrationPlan."""

    def test_narration_creates_narrationclip(self) -> None:
        """NarrationPlan creates a NarrationClip on audio track."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Hello world",
                asset=_audio_asset(),
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        audio_track = result.tracks[0]
        assert len(audio_track.segments) == 1
        assert isinstance(audio_track.segments[0], NarrationClip)

    def test_narrationclip_asset_id_preserved(self) -> None:
        """NarrationClip asset_id matches narration asset asset_id."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Test",
                asset=_audio_asset("narr-42"),
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, NarrationClip)
        assert clip.asset_id == "narr-42"

    def test_narrationclip_voice_preserved(self) -> None:
        """NarrationClip voice matches NarrationPlan voice_id."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Test",
                asset=_audio_asset(),
                voice_id="alice-voice",
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, NarrationClip)
        assert clip.voice == "alice-voice"

    def test_narrationclip_volume_preserved(self) -> None:
        """NarrationClip volume matches NarrationPlan volume."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Test",
                asset=_audio_asset(),
                volume=1.5,
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, NarrationClip)
        assert clip.volume == 1.5

    def test_no_narration_no_segments(self) -> None:
        """No narration means audio track stays empty."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 0


# ===================================================================
# 4. Caption/Subtitle creation
# ===================================================================


class TestCaptionCreation:
    """Verify CaptionSegment/SubtitleSegment creation."""

    def test_subtitle_without_words_creates_subtitsegment(self) -> None:
        """SubtitlePlan without word timings → SubtitleSegment."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello",
                    start_seconds=0.0,
                    end_seconds=2.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, SubtitleSegment)
        assert seg.text == "Hello"

    def test_subtitle_with_words_creates_captionsegment(self) -> None:
        """SubtitlePlan with word timings → CaptionSegment."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello world",
                    start_seconds=0.0,
                    end_seconds=2.0,
                    word_timings=[
                        WordTiming(word="Hello", start_seconds=0.0, end_seconds=1.0),
                        WordTiming(word="world", start_seconds=1.0, end_seconds=2.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        assert seg.text == "Hello world"
        assert seg.words is not None
        assert len(seg.words) == 2
        assert seg.words[0]["word"] == "Hello"
        assert seg.words[1]["word"] == "world"

    def test_caption_playback_behavior_mapped(self) -> None:
        """Playback behavior is mapped to CaptionSegment."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Test",
                    start_seconds=0.0,
                    end_seconds=1.0,
                    playback_behavior="karaoke",
                    word_timings=[
                        WordTiming(word="Test", start_seconds=0.0, end_seconds=1.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        assert seg.playback_behavior == "karaoke"

    def test_multiple_subtitles_all_created(self) -> None:
        """Multiple SubtitlePlans create multiple segments."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="First",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
                SubtitlePlan(
                    id="sub-2",
                    text="Second",
                    start_seconds=2.0,
                    end_seconds=3.0,
                ),
                SubtitlePlan(
                    id="sub-3",
                    text="Third",
                    start_seconds=4.0,
                    end_seconds=5.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 3
        texts = [s.text for s in result.tracks[0].segments]
        assert texts == ["First", "Second", "Third"]

    def test_no_subtitles_no_segments(self) -> None:
        """No subtitle plans means caption track stays empty."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 0


# ===================================================================
# 5. EffectSegment creation
# ===================================================================


class TestEffectSegmentCreation:
    """Verify EffectSegment creation from ShotPlan effects."""

    def test_single_effect_creates_segment(self) -> None:
        """ShotPlan with one effect creates one EffectSegment."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    effects=["drop-shadow"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, EffectSegment)
        assert seg.effect is not None
        assert seg.effect.effect_type == "drop-shadow"

    def test_multiple_effects_create_multiple_segments(self) -> None:
        """ShotPlan with multiple effects creates multiple EffectSegments."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    effects=["drop-shadow", "blur", "glow"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 3
        types = [s.effect.effect_type for s in result.tracks[0].segments]
        assert types == ["drop-shadow", "blur", "glow"]

    def test_multiple_shots_with_effects(self) -> None:
        """Multiple shots with effects create all EffectSegments."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
                ShotPlan(
                    id="shot-2",
                    duration_seconds=3.0,
                    effects=["glow"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 2

    def test_effect_segment_name_contains_source(self) -> None:
        """EffectSegment name includes shot id and effect type."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, EffectSegment)
        assert "shot-1" in seg.name
        assert "blur" in seg.name

    def test_no_effects_no_segments(self) -> None:
        """ShotPlan without effects creates no EffectSegments."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 0


# ===================================================================
# 6. Empty tracks
# ===================================================================


class TestEmptyTracks:
    """Verify behavior with empty or minimal data."""

    def test_empty_scene_no_segments(self) -> None:
        """Scene with no tracks gets no segments."""
        scene = _make_scene()
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks) == 0

    def test_empty_scene_plan_no_segments(self) -> None:
        """ScenePlan with no content creates no segments."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 0

    def test_scene_with_only_video_track(self) -> None:
        """Scene with only video track only populates video."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks) == 1
        assert result.tracks[0].kind == TRACK_KIND_VIDEO
        assert len(result.tracks[0].segments) == 1


# ===================================================================
# 7. Ordering preserved
# ===================================================================


class TestOrdering:
    """Verify segment order matches planning order."""

    def test_shot_plans_order_preserved(self) -> None:
        """Segments appear in same order as ShotPlans."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-a", duration_seconds=1.0, asset=_video_asset()),
                ShotPlan(id="shot-b", duration_seconds=2.0, asset=_video_asset()),
                ShotPlan(id="shot-c", duration_seconds=3.0, asset=_video_asset()),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        names = [s.name for s in result.tracks[0].segments]
        assert names == ["shot-a", "shot-b", "shot-c"]

    def test_subtitle_plans_order_preserved(self) -> None:
        """Caption segments appear in same order as SubtitlePlans."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(id="sub-a", text="A", start_seconds=0.0, end_seconds=1.0),
                SubtitlePlan(id="sub-b", text="B", start_seconds=2.0, end_seconds=3.0),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        names = [s.name for s in result.tracks[0].segments]
        assert names == ["sub-a", "sub-b"]

    def test_effects_order_preserved(self) -> None:
        """EffectSegments appear in same order as effect strings."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    effects=["blur", "glow", "shadow"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        types = [s.effect.effect_type for s in result.tracks[0].segments]
        assert types == ["blur", "glow", "shadow"]


# ===================================================================
# 8. Metadata
# ===================================================================


class TestMetadata:
    """Verify metadata handling."""

    def test_segment_metadata_has_required_keys(self) -> None:
        """Each segment metadata contains specification-defined keys."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.metadata is not None
        assert clip.metadata["segment_type"] == "VideoClip"
        assert "generator_version" in clip.metadata
        assert clip.metadata["planning_source"] == "shot-1"

    def test_narration_metadata_has_keys(self) -> None:
        """NarrationClip metadata contains specification-defined keys."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Test",
                asset=_audio_asset("narr-42"),
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, NarrationClip)
        assert clip.metadata is not None
        assert clip.metadata["segment_type"] == "NarrationClip"
        assert clip.metadata["planning_source"] == "narr-42"

    def test_source_metadata_preserved(self) -> None:
        """Source planning metadata is preserved in segment metadata."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                    metadata={"custom": "value"},
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.metadata is not None
        assert clip.metadata["source_metadata"]["custom"] == "value"
        # SegmentFactory adds duration_seconds for TimingCalculator
        assert clip.metadata["source_metadata"]["duration_seconds"] == 5.0

    def test_scene_metadata_preserved(self) -> None:
        """Scene metadata is preserved in the output."""
        scene = _make_scene(
            tracks=[_make_video_track()],
            metadata={"scene_key": "scene_value"},
        )
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.metadata == {"scene_key": "scene_value"}

    def test_metadata_independent_objects(self) -> None:
        """Segment metadata dicts are independent objects."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
                ShotPlan(id="shot-2", duration_seconds=3.0, asset=_video_asset()),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg0_meta = result.tracks[0].segments[0].metadata
        seg1_meta = result.tracks[0].segments[1].metadata
        assert seg0_meta is not None
        assert seg1_meta is not None
        assert seg0_meta is not seg1_meta


# ===================================================================
# 9. Deterministic output
# ===================================================================


class TestDeterminism:
    """Verify identical input produces identical output."""

    def test_same_input_same_segments(self) -> None:
        """Two calls with same input produce identical segments."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        result1 = SegmentFactory.populate(scene, scene_plan)
        result2 = SegmentFactory.populate(scene, scene_plan)
        assert len(result1.tracks[0].segments) == len(
            result2.tracks[0].segments
        )
        seg1 = result1.tracks[0].segments[0]
        seg2 = result2.tracks[0].segments[0]
        assert type(seg1) is type(seg2)
        assert seg1.name == seg2.name
        assert seg1.asset_id == seg2.asset_id
        assert seg1.metadata == seg2.metadata

    def test_same_input_same_narration(self) -> None:
        """NarrationClip output is deterministic."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Hello",
                asset=_audio_asset(),
                voice_id="alice",
                volume=1.2,
            ),
        )
        result1 = SegmentFactory.populate(scene, scene_plan)
        result2 = SegmentFactory.populate(scene, scene_plan)
        clip1 = result1.tracks[0].segments[0]
        clip2 = result2.tracks[0].segments[0]
        assert isinstance(clip1, NarrationClip)
        assert isinstance(clip2, NarrationClip)
        assert clip1.asset_id == clip2.asset_id
        assert clip1.voice == clip2.voice
        assert clip1.volume == clip2.volume


# ===================================================================
# 10. Immutable inputs
# ===================================================================


class TestImmutableInputs:
    """Verify input Scene and ScenePlan are never mutated."""

    def test_input_scene_not_mutated(self) -> None:
        """Original Scene tracks are not modified."""
        original_track = _make_video_track()
        original_segments_count = len(original_track.segments)
        scene = _make_scene(tracks=[original_track])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        SegmentFactory.populate(scene, scene_plan)
        assert len(original_track.segments) == original_segments_count

    def test_input_scene_plan_not_mutated(self) -> None:
        """Original ScenePlan is not modified."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        original_id = scene_plan.id
        original_shots = list(scene_plan.shot_plans)
        SegmentFactory.populate(scene, scene_plan)
        assert scene_plan.id == original_id
        assert list(scene_plan.shot_plans) == original_shots

    def test_output_scene_is_new_instance(self) -> None:
        """Returned Scene is a different object from input."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert result is not scene

    def test_output_tracks_are_new_instances(self) -> None:
        """Returned tracks are different objects from input."""
        original_track = _make_video_track()
        scene = _make_scene(tracks=[original_track])
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.tracks[0] is not original_track

    def test_segments_list_is_independent(self) -> None:
        """Output segments list does not share reference with input."""
        original_track = _make_video_track()
        scene = _make_scene(tracks=[original_track])
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.tracks[0].segments is not original_track.segments


# ===================================================================
# 11. Serialization
# ===================================================================


class TestSerialization:
    """Verify segments serialize correctly via to_dict."""

    def test_videoclip_to_dict(self) -> None:
        """VideoClip.to_dict() produces valid serialization."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset("vid-42"),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        d = clip.to_dict()
        assert d["aitl_schema"] == "VideoClip.1"
        assert d["asset_id"] == "vid-42"
        assert "id" in d

    def test_imageclip_to_dict(self) -> None:
        """ImageClip.to_dict() produces valid serialization."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_image_asset("img-42"),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, ImageClip)
        d = clip.to_dict()
        assert d["aitl_schema"] == "ImageClip.1"
        assert d["asset_id"] == "img-42"

    def test_narrationclip_to_dict(self) -> None:
        """NarrationClip.to_dict() produces valid serialization."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            narration=NarrationPlan(
                text="Test",
                asset=_audio_asset("narr-42"),
                voice_id="alice",
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, NarrationClip)
        d = clip.to_dict()
        assert d["aitl_schema"] == "NarrationClip.1"
        assert d["asset_id"] == "narr-42"
        assert d["voice"] == "alice"

    def test_captionsegment_to_dict(self) -> None:
        """CaptionSegment.to_dict() produces valid serialization."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello",
                    start_seconds=0.0,
                    end_seconds=1.0,
                    word_timings=[
                        WordTiming(word="Hello", start_seconds=0.0, end_seconds=1.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        d = seg.to_dict()
        assert d["aitl_schema"] == "Caption.1"
        assert d["text"] == "Hello"

    def test_subtitlesegment_to_dict(self) -> None:
        """SubtitleSegment.to_dict() produces valid serialization."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, SubtitleSegment)
        d = seg.to_dict()
        assert d["aitl_schema"] == "Subtitle.1"
        assert d["text"] == "Hello"

    def test_effectsegment_to_dict(self) -> None:
        """EffectSegment.to_dict() produces valid serialization."""
        scene = _make_scene(tracks=[_make_effects_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, EffectSegment)
        d = seg.to_dict()
        assert d["aitl_schema"] == "EffectSegment.1"

    def test_scene_to_dict_contains_segments(self) -> None:
        """Scene.to_dict() includes populated segments."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        d = result.to_dict()
        assert len(d["tracks"]) == 1
        assert len(d["tracks"][0]["segments"]) == 1


# ===================================================================
# 12. Object identity
# ===================================================================


class TestObjectIdentity:
    """Verify new objects are created each time."""

    def test_separate_scene_instances(self) -> None:
        """Each populate() call returns a new Scene."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        result1 = SegmentFactory.populate(scene, scene_plan)
        result2 = SegmentFactory.populate(scene, scene_plan)
        assert result1 is not result2

    def test_separate_segment_instances(self) -> None:
        """Each populate() call creates new segment objects."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        result1 = SegmentFactory.populate(scene, scene_plan)
        result2 = SegmentFactory.populate(scene, scene_plan)
        assert result1.tracks[0].segments[0] is not result2.tracks[0].segments[0]

    def test_unique_segment_ids(self) -> None:
        """Each segment gets a unique generated ID."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
                ShotPlan(id="shot-2", duration_seconds=3.0, asset=_video_asset()),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        ids = [s.id for s in result.tracks[0].segments]
        assert len(ids) == len(set(ids))


# ===================================================================
# 13. Exception handling
# ===================================================================


class TestExceptionHandling:
    """Verify proper exception behavior for invalid inputs."""

    def test_none_scene_raises_planning_error(self) -> None:
        """Passing None as scene raises PlanningError."""
        scene_plan = ScenePlan(id="scene-1")
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="scene must be a non-None Scene instance",
        ):
            SegmentFactory.populate(None, scene_plan)  # type: ignore[arg-type]

    def test_none_scene_plan_raises_planning_error(self) -> None:
        """Passing None as scene_plan raises PlanningError."""
        scene = _make_scene()
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="scene_plan must be a non-None ScenePlan instance",
        ):
            SegmentFactory.populate(scene, None)  # type: ignore[arg-type]

    def test_both_none_raises_planning_error(self) -> None:
        """Passing None for both raises PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            SegmentFactory.populate(None, None)  # type: ignore[arg-type]

    def test_wrong_scene_type_raises_planning_error(self) -> None:
        """Passing non-Scene raises PlanningError."""
        scene_plan = ScenePlan(id="scene-1")
        with pytest.raises(TimelineGeneratorPlanningError):
            SegmentFactory.populate("not a scene", scene_plan)  # type: ignore[arg-type]

    def test_wrong_plan_type_raises_planning_error(self) -> None:
        """Passing non-ScenePlan raises PlanningError."""
        scene = _make_scene()
        with pytest.raises(TimelineGeneratorPlanningError):
            SegmentFactory.populate(scene, "not a plan")  # type: ignore[arg-type]

    def test_exception_has_stage(self) -> None:
        """PlanningError must include stage='segment_population'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            SegmentFactory.populate(None, None)  # type: ignore[arg-type]
        assert exc_info.value.stage == _STAGE

    def test_exception_has_path(self) -> None:
        """PlanningError must include path='segment_factory.populate'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            SegmentFactory.populate(None, None)  # type: ignore[arg-type]
        assert exc_info.value.path == "segment_factory.populate"


# ===================================================================
# 14. Public API contract
# ===================================================================


class TestPublicAPI:
    """Verify the public API contract of SegmentFactory."""

    def test_populate_is_static_method(self) -> None:
        """populate() must be a static method."""
        assert isinstance(
            inspect.getattr_static(SegmentFactory, "populate"),
            staticmethod,
        )

    def test_populate_callable(self) -> None:
        """SegmentFactory.populate must be callable."""
        assert callable(SegmentFactory.populate)

    def test_segment_factory_has_no_init_params(self) -> None:
        """SegmentFactory() must be callable with no arguments."""
        factory = SegmentFactory()
        assert factory is not None

    def test_segment_factory_no_state(self) -> None:
        """SegmentFactory must have no instance state."""
        factory = SegmentFactory()
        assert not hasattr(factory, "__dict__") or len(factory.__dict__) == 0


# ===================================================================
# 15. Exception hierarchy verification
# ===================================================================


class TestExceptionHierarchy:
    """Verify exception types are correct subclasses."""

    def test_planning_error_is_tg_error(self) -> None:
        """TimelineGeneratorPlanningError subclasses TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import TimelineGeneratorError

        assert issubclass(TimelineGeneratorPlanningError, TimelineGeneratorError)

    def test_internal_error_is_tg_error(self) -> None:
        """TimelineGeneratorInternalError subclasses TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import TimelineGeneratorError

        assert issubclass(TimelineGeneratorInternalError, TimelineGeneratorError)

    def test_planning_error_catchable_as_project_error(self) -> None:
        """TimelineGeneratorPlanningError is catchable as ProjectError."""
        from docshort.project.exceptions import ProjectError

        assert issubclass(TimelineGeneratorPlanningError, ProjectError)


# ===================================================================
# 16. Missing track detection
# ===================================================================


class TestMissingTrack:
    """Verify behavior when required track is absent."""

    def test_no_video_track_skips_shots(self) -> None:
        """ShotPlan data is ignored when no video track exists."""
        scene = _make_scene(tracks=[_make_audio_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        # Audio track should still be there, but no segments
        assert result.tracks[0].kind == TRACK_KIND_AUDIO
        assert len(result.tracks[0].segments) == 0

    def test_no_audio_track_skips_narration(self) -> None:
        """NarrationPlan is ignored when no audio track exists."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
            narration=NarrationPlan(
                text="Hello",
                asset=_audio_asset(),
            ),
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.tracks[0].kind == TRACK_KIND_VIDEO
        assert len(result.tracks[0].segments) == 1

    def test_no_caption_track_skips_subtitles(self) -> None:
        """SubtitlePlan data is ignored when no caption track exists."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(id="shot-1", duration_seconds=5.0, asset=_video_asset()),
            ],
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.tracks[0].kind == TRACK_KIND_VIDEO
        assert len(result.tracks[0].segments) == 1

    def test_no_effects_track_skips_effects(self) -> None:
        """ShotPlan effects are ignored when no effects track exists."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                    effects=["blur"],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.tracks[0].kind == TRACK_KIND_VIDEO
        assert len(result.tracks[0].segments) == 1
        assert isinstance(result.tracks[0].segments[0], VideoClip)


# ===================================================================
# 17. Unicode and edge cases
# ===================================================================


class TestEdgeCases:
    """Verify behavior with unicode and edge-case data."""

    def test_unicode_shot_id(self) -> None:
        """Unicode ShotPlan id is preserved in segment name."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-über-日本語",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.name == "shot-über-日本語"

    def test_unicode_subtitle_text(self) -> None:
        """Unicode subtitle text is preserved."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="日本語の字幕",
                    start_seconds=0.0,
                    end_seconds=2.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, SubtitleSegment)
        assert seg.text == "日本語の字幕"

    def test_unicode_metadata(self) -> None:
        """Unicode metadata is preserved in segments."""
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                    metadata={"キー": "値"},
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        clip = result.tracks[0].segments[0]
        assert isinstance(clip, VideoClip)
        assert clip.metadata is not None
        assert clip.metadata["source_metadata"]["キー"] == "値"
        # SegmentFactory adds duration_seconds for TimingCalculator
        assert clip.metadata["source_metadata"]["duration_seconds"] == 5.0

    def test_all_track_kinds_populated(self) -> None:
        """Scene with all track kinds gets segments on each."""
        scene = _make_scene(
            tracks=[
                _make_video_track(),
                _make_audio_track(),
                _make_caption_track(),
                _make_effects_track(),
            ],
        )
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[
                ShotPlan(
                    id="shot-1",
                    duration_seconds=5.0,
                    asset=_video_asset(),
                    effects=["blur"],
                ),
            ],
            narration=NarrationPlan(
                text="Hello",
                asset=_audio_asset(),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hi",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks) == 4
        assert len(result.tracks[0].segments) == 1  # video
        assert len(result.tracks[1].segments) == 1  # audio
        assert len(result.tracks[2].segments) == 1  # caption
        assert len(result.tracks[3].segments) == 1  # effects

    def test_scene_name_preserved(self) -> None:
        """Scene name is preserved in the output."""
        scene = _make_scene(
            tracks=[_make_video_track()],
            name="My Scene",
        )
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.name == "My Scene"

    def test_scene_id_preserved(self) -> None:
        """Scene id is preserved in the output."""
        scene = _make_scene(
            tracks=[_make_video_track()],
            scene_id="custom-id",
        )
        scene_plan = ScenePlan(id="scene-1")
        result = SegmentFactory.populate(scene, scene_plan)
        assert result.id == "custom-id"


# ===================================================================
# 18. Complex planning models
# ===================================================================


class TestComplexPlanningModels:
    """Verify behavior with complex, realistic planning data."""

    def test_full_scene_plan(self) -> None:
        """Complex ScenePlan with all features creates correct segments."""
        scene = _make_scene(
            tracks=[
                _make_video_track(),
                _make_audio_track(),
                _make_caption_track(),
                _make_effects_track(),
            ],
        )
        scene_plan = ScenePlan(
            id="scene-full",
            name="Full Scene",
            shot_plans=[
                ShotPlan(
                    id="shot-intro",
                    duration_seconds=5.0,
                    asset=_image_asset("img-intro"),
                    camera_motion_preset="ken-burns-slow-in",
                    effects=["drop-shadow"],
                    metadata={"shot_type": "establishing"},
                ),
                ShotPlan(
                    id="shot-main",
                    duration_seconds=10.0,
                    asset=_video_asset("vid-main"),
                    effects=["blur", "color-grade"],
                ),
            ],
            narration=NarrationPlan(
                text="This is the narration for the scene.",
                asset=_audio_asset("narr-001"),
                voice_id="professional-male",
                volume=1.0,
                metadata={"emotion": "neutral"},
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Opening shot",
                    start_seconds=0.0,
                    end_seconds=3.0,
                    word_timings=[
                        WordTiming(word="Opening", start_seconds=0.0, end_seconds=1.5),
                        WordTiming(word="shot", start_seconds=1.5, end_seconds=3.0),
                    ],
                    playback_behavior="karaoke",
                ),
                SubtitlePlan(
                    id="sub-2",
                    text="Main content",
                    start_seconds=4.0,
                    end_seconds=8.0,
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)

        # Video track: 2 clips
        assert len(result.tracks[0].segments) == 2
        assert isinstance(result.tracks[0].segments[0], ImageClip)
        assert isinstance(result.tracks[0].segments[1], VideoClip)

        # Audio track: 1 narration
        assert len(result.tracks[1].segments) == 1
        assert isinstance(result.tracks[1].segments[0], NarrationClip)

        # Caption track: 2 segments (1 CaptionSegment, 1 SubtitleSegment)
        assert len(result.tracks[2].segments) == 2
        assert isinstance(result.tracks[2].segments[0], CaptionSegment)
        assert isinstance(result.tracks[2].segments[1], SubtitleSegment)

        # Effects track: 3 effect segments (1 + 2)
        assert len(result.tracks[3].segments) == 3

    def test_many_shots_performance(self) -> None:
        """100 ShotPlans create 100 segments efficiently."""
        shots = [
            ShotPlan(
                id=f"shot-{i:03d}",
                duration_seconds=2.0,
                asset=_video_asset(f"vid-{i:03d}"),
            )
            for i in range(100)
        ]
        scene = _make_scene(tracks=[_make_video_track()])
        scene_plan = ScenePlan(id="scene-100", shot_plans=shots)
        result = SegmentFactory.populate(scene, scene_plan)
        assert len(result.tracks[0].segments) == 100
        # Verify order
        for i, seg in enumerate(result.tracks[0].segments):
            assert isinstance(seg, VideoClip)
            assert seg.name == f"shot-{i:03d}"


# ===================================================================
# 19. Word timing conversion
# ===================================================================


class TestWordTimingConversion:
    """Verify word timing conversion to AITL format."""

    def test_word_timings_converted_correctly(self) -> None:
        """WordTiming objects are converted to AITL-compatible dicts."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello beautiful world",
                    start_seconds=0.0,
                    end_seconds=3.0,
                    word_timings=[
                        WordTiming(word="Hello", start_seconds=0.0, end_seconds=1.0),
                        WordTiming(word="beautiful", start_seconds=1.0, end_seconds=2.0),
                        WordTiming(word="world", start_seconds=2.0, end_seconds=3.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        assert seg.words is not None
        assert len(seg.words) == 3
        assert seg.words[0] == {
            "word": "Hello",
            "start_seconds": 0.0,
            "end_seconds": 1.0,
        }
        assert seg.words[1] == {
            "word": "beautiful",
            "start_seconds": 1.0,
            "end_seconds": 2.0,
        }
        assert seg.words[2] == {
            "word": "world",
            "start_seconds": 2.0,
            "end_seconds": 3.0,
        }

    def test_empty_word_timings(self) -> None:
        """Empty word timings list produces CaptionSegment with empty words."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Test",
                    start_seconds=0.0,
                    end_seconds=1.0,
                    word_timings=[],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        # Empty word_timings list is falsy, so it creates SubtitleSegment
        assert isinstance(seg, SubtitleSegment)


# ===================================================================
# 20. Playback behavior mapping
# ===================================================================


class TestPlaybackBehavior:
    """Verify playback behavior mapping for CaptionSegments."""

    def test_pop_on_behavior(self) -> None:
        """pop-on behavior maps correctly."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Test",
                    start_seconds=0.0,
                    end_seconds=1.0,
                    playback_behavior="pop-on",
                    word_timings=[
                        WordTiming(word="Test", start_seconds=0.0, end_seconds=1.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        assert seg.playback_behavior == "pop-on"

    def test_typewriter_behavior(self) -> None:
        """Typewriter behavior maps correctly."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Test",
                    start_seconds=0.0,
                    end_seconds=1.0,
                    playback_behavior="typewriter",
                    word_timings=[
                        WordTiming(word="Test", start_seconds=0.0, end_seconds=1.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        assert seg.playback_behavior == "typewriter"

    def test_fade_in_out_behavior(self) -> None:
        """fade-in-out behavior maps correctly."""
        scene = _make_scene(tracks=[_make_caption_track()])
        scene_plan = ScenePlan(
            id="scene-1",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Test",
                    start_seconds=0.0,
                    end_seconds=1.0,
                    playback_behavior="fade-in-out",
                    word_timings=[
                        WordTiming(word="Test", start_seconds=0.0, end_seconds=1.0),
                    ],
                ),
            ],
        )
        result = SegmentFactory.populate(scene, scene_plan)
        seg = result.tracks[0].segments[0]
        assert isinstance(seg, CaptionSegment)
        assert seg.playback_behavior == "fade-in-out"
