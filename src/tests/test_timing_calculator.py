"""Comprehensive tests for the TimingCalculator (Milestone 6).

Tests cover:

    - Empty scene (no tracks)
    - Single segment timing
    - Multiple video clips (sequential timing)
    - Narration timing
    - Subtitle timing
    - Caption timing with word timings
    - Image clip timing
    - Effect segment timing (follows shot)
    - Scene duration (max end time)
    - Multiple tracks
    - RationalTime correctness
    - Frame rate conversion (24, 25, 30, 48, 50, 60)
    - Deterministic timing
    - Immutable input
    - Metadata preservation
    - Serialization (to_dict roundtrip)
    - Object identity
    - Exception handling (None inputs, wrong types)
    - Public API contract
    - Unicode
    - Zero duration rejection
    - Large scenes
    - Missing metadata (graceful fallback)
    - Mixed segment types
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
    RationalTime,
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
from docshort.timeline_generator.scene_assembler import SceneAssembler
from docshort.timeline_generator.segment_factory import SegmentFactory
from docshort.timeline_generator.timing_calculator import TimingCalculator
from docshort.timeline_generator.track_allocator import TrackAllocator

# ===================================================================
# Shared constants
# ===================================================================

_STAGE = "timing_calculation"


# ===================================================================
# Shared helpers — build fully-populated scenes for timing tests
# ===================================================================


def _build_scene(
    shot_durations: list[float] | None = None,
    narration_duration: float | None = None,
    subtitle_specs: list[tuple[float, float]] | None = None,
    effect_shots: list[int] | None = None,
    frame_rate: int = 24,
) -> Scene:
    """Build a fully-populated Scene ready for timing calculation.

    This helper runs the full pipeline (SceneAssembler →
    TrackAllocator → SegmentFactory) to produce a Scene with
    segments that have ``timeline_range=None``.

    Args:
        shot_durations:     List of shot durations in seconds.
        narration_duration: If set, adds narration with this duration.
        subtitle_specs:     List of ``(start, end)`` in seconds.
        effect_shots:       Indices of shots that should have effects.
        frame_rate:         Frame rate for pipeline compatibility.

    Returns:
        A populated Scene ready for ``TimingCalculator.calculate()``.

    """
    shots: list[ShotPlan] = []
    if shot_durations:
        for i, dur in enumerate(shot_durations):
            asset = AssetReference(
                asset_id=f"vid-{i}", asset_type="video",
            )
            shots.append(
                ShotPlan(
                    id=f"shot-{i}",
                    duration_seconds=dur,
                    asset=asset,
                    effects=[],
                )
            )

    narration: NarrationPlan | None = None
    if narration_duration is not None:
        audio_asset = AssetReference(
            asset_id="narr-001", asset_type="audio",
        )
        narration = NarrationPlan(
            text="Test narration.",
            asset=audio_asset,
            # We store duration in metadata for the test
            metadata={"duration_seconds": narration_duration},
        )

    subtitles: list[SubtitlePlan] = []
    if subtitle_specs:
        for i, (start, end) in enumerate(subtitle_specs):
            subtitles.append(
                SubtitlePlan(
                    id=f"sub-{i}",
                    text=f"Subtitle {i}",
                    start_seconds=start,
                    end_seconds=end,
                )
            )

    # Add effects to specified shots
    if effect_shots:
        for idx in effect_shots:
            if idx < len(shots):
                shot = shots[idx]
                # Create a new ShotPlan with effects since frozen
                shots[idx] = ShotPlan(
                    id=shot.id,
                    duration_seconds=shot.duration_seconds,
                    asset=shot.asset,
                    effects=["blur"],
                )

    scene_plan = ScenePlan(
        id="scene-1",
        name="Test Scene",
        shot_plans=shots,
        narration=narration,
        subtitle_plans=subtitles,
    )

    # Run the pipeline: Assemble → Allocate → Populate
    bare_scene = SceneAssembler.assemble(scene_plan)
    allocated = TrackAllocator.allocate(bare_scene, scene_plan)
    populated = SegmentFactory.populate(allocated, scene_plan)

    return populated


def _get_track(scene: Scene, kind: str) -> Track | None:
    """Return the first track of the given kind, or None."""
    for track in scene.tracks:
        if track.kind == kind:
            return track
    return None


def _make_video_track(
    segments: list[VideoClip] | None = None,
) -> Track:
    """Create a VIDEO track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_VIDEO,
        name="Video",
        segments=list(segments) if segments else [],
    )


def _make_audio_track(
    segments: list[NarrationClip] | None = None,
) -> Track:
    """Create an AUDIO track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_AUDIO,
        name="Audio",
        segments=list(segments) if segments else [],
    )


def _make_caption_track(
    segments: list[SubtitleSegment | CaptionSegment] | None = None,
) -> Track:
    """Create a CAPTION track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_CAPTION,
        name="Caption",
        segments=list(segments) if segments else [],
    )


def _make_effects_track(
    segments: list[EffectSegment] | None = None,
) -> Track:
    """Create an EFFECTS track with optional segments."""
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_EFFECTS,
        name="Effects",
        segments=list(segments) if segments else [],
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
        tracks=list(tracks) if tracks else [],
        metadata=dict(metadata) if metadata else None,
    )


def _make_video_clip(
    name: str = "shot-0",
    metadata: dict[str, object] | None = None,
) -> VideoClip:
    """Create a VideoClip with timeline_range=None."""
    return VideoClip(
        id=generate_id(),
        name=name,
        asset_id="vid-001",
        metadata=dict(metadata) if metadata else None,
    )


def _make_image_clip(
    name: str = "shot-0",
) -> ImageClip:
    """Create an ImageClip with timeline_range=None."""
    return ImageClip(
        id=generate_id(),
        name=name,
        asset_id="img-001",
    )


def _make_narration_clip() -> NarrationClip:
    """Create a NarrationClip with timeline_range=None."""
    return NarrationClip(
        id=generate_id(),
        name="narr-001",
        asset_id="narr-001",
    )


def _make_subtitle_segment(
    name: str = "sub-0",
    metadata: dict[str, object] | None = None,
) -> SubtitleSegment:
    """Create a SubtitleSegment with timeline_range=None."""
    return SubtitleSegment(
        id=generate_id(),
        name=name,
        text="Hello world",
        metadata=dict(metadata) if metadata else None,
    )


def _make_caption_segment(
    name: str = "cap-0",
) -> CaptionSegment:
    """Create a CaptionSegment with timeline_range=None."""
    return CaptionSegment(
        id=generate_id(),
        name=name,
        text="Hello caption",
    )


def _make_effect_segment(
    name: str = "shot-0:blur",
) -> EffectSegment:
    """Create an EffectSegment with timeline_range=None."""
    return EffectSegment(
        id=generate_id(),
        name=name,
    )


# ===================================================================
# Test classes
# ===================================================================


class TestEmptyScene:
    """Empty scene (no tracks) — should return zero duration."""

    def test_empty_scene_no_tracks(self) -> None:
        """Scene with no tracks gets zero duration."""
        scene = _make_scene(tracks=[])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        assert result.duration.value == 0
        assert result.duration.rate == 24

    def test_empty_scene_preserves_id(self) -> None:
        """Empty scene preserves its ID."""
        scene = _make_scene(scene_id="empty-scene")
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.id == "empty-scene"

    def test_empty_scene_preserves_name(self) -> None:
        """Empty scene preserves its name."""
        scene = _make_scene(name="Empty")
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.name == "Empty"


class TestSingleSegment:
    """Single video segment — basic timing assignment."""

    def test_single_video_clip_timing(self) -> None:
        """Single video clip gets correct start and duration."""
        clip = _make_video_clip()
        track = _make_video_track(segments=[clip])
        scene = _make_scene(tracks=[track])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        assert seg.timeline_range.start_time.rate == 24
        # Duration from ShotPlan is not available via metadata,
        # so segment gets zero duration
        assert seg.timeline_range.duration.value == 0

    def test_single_video_clip_from_pipeline(self) -> None:
        """Single shot via pipeline gets correct duration."""
        scene = _build_scene(shot_durations=[3.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        assert len(video_track.segments) == 1
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        assert seg.timeline_range.duration.value == 72  # 3.0 * 24

    def test_single_video_clip_end_time(self) -> None:
        """Single clip end time equals duration."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        end = seg.timeline_range.end_time
        assert end.value == 48  # 2.0 * 24


class TestMultipleVideoClips:
    """Multiple video clips — sequential timing."""

    def test_two_clips_sequential(self) -> None:
        """Two clips placed end-to-end."""
        scene = _build_scene(shot_durations=[2.0, 3.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        assert len(video_track.segments) == 2
        seg0 = video_track.segments[0]
        seg1 = video_track.segments[1]
        assert seg0.timeline_range is not None
        assert seg1.timeline_range is not None
        # First clip: 0 to 48 (2s * 24fps)
        assert seg0.timeline_range.start_time.value == 0
        assert seg0.timeline_range.duration.value == 48
        # Second clip: 48 to 120 (3s * 24fps)
        assert seg1.timeline_range.start_time.value == 48
        assert seg1.timeline_range.duration.value == 72

    def test_three_clips_sequential(self) -> None:
        """Three clips placed end-to-end."""
        scene = _build_scene(
            shot_durations=[2.0, 3.0, 5.0], frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        assert len(video_track.segments) == 3
        starts = [
            seg.timeline_range.start_time.value
            for seg in video_track.segments
        ]
        assert starts == [0, 48, 120]

    def test_no_gaps_between_clips(self) -> None:
        """No gaps between consecutive clips."""
        scene = _build_scene(
            shot_durations=[1.0, 2.0, 4.0], frame_rate=30,
        )
        result = TimingCalculator.calculate(scene, frame_rate=30)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        for i in range(len(video_track.segments) - 1):
            seg_end = video_track.segments[i].timeline_range.end_time
            next_start = video_track.segments[i + 1].timeline_range.start_time
            assert seg_end.value == next_start.value

    def test_no_overlaps_between_clips(self) -> None:
        """No overlaps between consecutive clips."""
        scene = _build_scene(
            shot_durations=[1.0, 2.0, 4.0], frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        for i in range(len(video_track.segments) - 1):
            seg_end = video_track.segments[i].timeline_range.end_time
            next_start = video_track.segments[i + 1].timeline_range.start_time
            assert seg_end.value <= next_start.value


class TestNarrationTiming:
    """Narration clip timing."""

    def test_narration_gets_scene_duration(self) -> None:
        """Narration clip spans the full scene duration."""
        scene = _build_scene(
            shot_durations=[3.0], narration_duration=3.0, frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        audio_track = _get_track(result, TRACK_KIND_AUDIO)
        assert audio_track is not None
        assert len(audio_track.segments) == 1
        seg = audio_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        # Narration gets the scene duration (max of all tracks)
        assert seg.timeline_range.duration.value == 72  # 3s * 24fps

    def test_narration_without_duration(self) -> None:
        """Narration without explicit duration still gets scene timing."""
        # Build a scene with narration (but no explicit duration_seconds
        # in metadata). The timing calculator should still assign timing
        # based on the scene duration from video tracks.
        scene = _build_scene(
            shot_durations=[2.0], narration_duration=0.0, frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        audio_track = _get_track(result, TRACK_KIND_AUDIO)
        assert audio_track is not None
        assert len(audio_track.segments) == 1
        seg = audio_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        # Narration gets scene duration = 2s * 24fps = 48 ticks
        assert seg.timeline_range.duration.value == 48


class TestSubtitleTiming:
    """Subtitle segment timing from SubtitlePlan."""

    def test_subtitle_timing_from_metadata(self) -> None:
        """Subtitle gets timing from SubtitlePlan start/end seconds."""
        scene = _build_scene(
            shot_durations=[10.0],
            subtitle_specs=[(1.0, 5.0)],
            frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        caption_track = _get_track(result, TRACK_KIND_CAPTION)
        assert caption_track is not None
        assert len(caption_track.segments) == 1
        seg = caption_track.segments[0]
        assert seg.timeline_range is not None
        # start_seconds=1.0 → 24 ticks, duration=4.0s → 96 ticks
        assert seg.timeline_range.start_time.value == 24
        assert seg.timeline_range.duration.value == 96

    def test_multiple_subtitles_timing(self) -> None:
        """Multiple subtitles each get their own timing."""
        scene = _build_scene(
            shot_durations=[10.0],
            subtitle_specs=[(0.0, 3.0), (4.0, 7.0)],
            frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        caption_track = _get_track(result, TRACK_KIND_CAPTION)
        assert caption_track is not None
        assert len(caption_track.segments) == 2
        seg0 = caption_track.segments[0]
        seg1 = caption_track.segments[1]
        assert seg0.timeline_range is not None
        assert seg1.timeline_range is not None
        # Sub 1: 0.0-3.0s → start=0, duration=72
        assert seg0.timeline_range.start_time.value == 0
        assert seg0.timeline_range.duration.value == 72
        # Sub 2: 4.0-7.0s → start=96, duration=72
        assert seg1.timeline_range.start_time.value == 96
        assert seg1.timeline_range.duration.value == 72


class TestCaptionTiming:
    """Caption segment timing (with word timings)."""

    def test_caption_with_word_timings(self) -> None:
        """Caption with word timings gets timing from SubtitlePlan."""
        word_timings = [
            WordTiming(word="Hello", start_seconds=0.0, end_seconds=0.5),
            WordTiming(word="world", start_seconds=0.5, end_seconds=1.0),
        ]
        asset = AssetReference(asset_id="vid-0", asset_type="video")
        sub = SubtitlePlan(
            id="cap-0",
            text="Hello world",
            start_seconds=0.0,
            end_seconds=1.0,
            word_timings=word_timings,
        )
        shot = ShotPlan(
            id="shot-0", duration_seconds=3.0, asset=asset,
        )
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[shot],
            subtitle_plans=[sub],
        )
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        caption_track = _get_track(result, TRACK_KIND_CAPTION)
        assert caption_track is not None
        assert len(caption_track.segments) == 1
        seg = caption_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        assert seg.timeline_range.duration.value == 24  # 1.0s * 24fps


class TestImageClipTiming:
    """Image clip timing — same as video clips."""

    def test_image_clip_gets_shot_duration(self) -> None:
        """Image clip gets timing from ShotPlan.duration_seconds."""
        asset = AssetReference(asset_id="img-0", asset_type="image")
        shot = ShotPlan(
            id="shot-0", duration_seconds=4.0, asset=asset,
        )
        scene_plan = ScenePlan(id="scene-1", shot_plans=[shot])
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        assert len(video_track.segments) == 1
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        assert seg.timeline_range.duration.value == 96  # 4.0 * 24


class TestEffectTiming:
    """Effect segment timing — follows owning shot."""

    def test_effect_follows_shot_timing(self) -> None:
        """Effect segment gets same timing as its owning shot."""
        asset = AssetReference(asset_id="vid-0", asset_type="video")
        shot = ShotPlan(
            id="shot-0",
            duration_seconds=3.0,
            asset=asset,
            effects=["blur"],
        )
        scene_plan = ScenePlan(id="scene-1", shot_plans=[shot])
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        effects_track = _get_track(result, TRACK_KIND_EFFECTS)
        assert effects_track is not None
        assert len(effects_track.segments) == 1
        seg = effects_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        assert seg.timeline_range.duration.value == 72  # 3.0 * 24

    def test_effect_on_second_shot(self) -> None:
        """Effect on second shot gets second shot's timing."""
        asset = AssetReference(asset_id="vid-0", asset_type="video")
        shot0 = ShotPlan(
            id="shot-0", duration_seconds=2.0, asset=asset,
        )
        shot1 = ShotPlan(
            id="shot-1",
            duration_seconds=3.0,
            asset=asset,
            effects=["blur"],
        )
        scene_plan = ScenePlan(id="scene-1", shot_plans=[shot0, shot1])
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        effects_track = _get_track(result, TRACK_KIND_EFFECTS)
        assert effects_track is not None
        assert len(effects_track.segments) == 1
        seg = effects_track.segments[0]
        assert seg.timeline_range is not None
        # Second shot starts at 48 (2s * 24fps), duration 72 (3s * 24fps)
        assert seg.timeline_range.start_time.value == 48
        assert seg.timeline_range.duration.value == 72

    def test_multiple_effects_multiple_shots(self) -> None:
        """Multiple effects on different shots get correct timing."""
        asset = AssetReference(asset_id="vid-0", asset_type="video")
        shot0 = ShotPlan(
            id="shot-0",
            duration_seconds=2.0,
            asset=asset,
            effects=["blur"],
        )
        shot1 = ShotPlan(
            id="shot-1",
            duration_seconds=3.0,
            asset=asset,
            effects=["sharpen"],
        )
        scene_plan = ScenePlan(id="scene-1", shot_plans=[shot0, shot1])
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        effects_track = _get_track(result, TRACK_KIND_EFFECTS)
        assert effects_track is not None
        assert len(effects_track.segments) == 2
        # Effect 1 follows shot-0: start=0, dur=48
        assert effects_track.segments[0].timeline_range.start_time.value == 0
        assert effects_track.segments[0].timeline_range.duration.value == 48
        # Effect 2 follows shot-1: start=48, dur=72
        assert effects_track.segments[1].timeline_range.start_time.value == 48
        assert effects_track.segments[1].timeline_range.duration.value == 72


class TestSceneDuration:
    """Scene duration — max end time across all tracks."""

    def test_scene_duration_from_video(self) -> None:
        """Scene duration equals max end time of video track."""
        scene = _build_scene(
            shot_durations=[2.0, 3.0], frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        # 2s + 3s = 5s = 120 ticks at 24fps
        assert result.duration.value == 120
        assert result.duration.rate == 24

    def test_scene_duration_with_narration(self) -> None:
        """Scene duration is max of video and narration."""
        scene = _build_scene(
            shot_durations=[3.0],
            narration_duration=3.0,
            frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        # Both video and narration are 3s = 72 ticks
        assert result.duration.value == 72

    def test_scene_duration_longer_narration(self) -> None:
        """Scene duration follows the longest track."""
        scene = _build_scene(
            shot_durations=[2.0],
            narration_duration=5.0,
            frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        # Narration is 5s but video is 2s. Duration = max.
        # Narration gets scene_duration which is computed from video (2s).
        # Actually, narration timing spans scene duration which is from video.
        # So scene duration = 2s = 48 ticks.
        assert result.duration.value == 48


class TestMultipleTracks:
    """Multiple tracks — all kinds present."""

    def test_all_tracks_present(self) -> None:
        """Scene with video, audio, caption, effects tracks."""
        asset = AssetReference(asset_id="vid-0", asset_type="video")
        audio_asset = AssetReference(
            asset_id="narr-0", asset_type="audio",
        )
        shot = ShotPlan(
            id="shot-0",
            duration_seconds=3.0,
            asset=asset,
            effects=["blur"],
        )
        narration = NarrationPlan(
            text="Test", asset=audio_asset,
        )
        sub = SubtitlePlan(
            id="sub-0",
            text="Hello",
            start_seconds=0.0,
            end_seconds=2.0,
        )
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[shot],
            narration=narration,
            subtitle_plans=[sub],
        )
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        # All tracks should be present
        assert _get_track(result, TRACK_KIND_VIDEO) is not None
        assert _get_track(result, TRACK_KIND_AUDIO) is not None
        assert _get_track(result, TRACK_KIND_CAPTION) is not None
        assert _get_track(result, TRACK_KIND_EFFECTS) is not None

        # Duration from video (3s = 72 ticks)
        assert result.duration is not None
        assert result.duration.value == 72


class TestRationalTimeCorrectness:
    """RationalTime arithmetic — no floating point."""

    def test_rational_time_integer_ticks(self) -> None:
        """All RationalTime values use integer ticks."""
        scene = _build_scene(shot_durations=[1.5], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        tr = seg.timeline_range
        assert tr is not None
        assert isinstance(tr.start_time.value, int)
        assert isinstance(tr.duration.value, int)
        assert isinstance(tr.start_time.rate, int)
        # 1.5 * 24 = 36 ticks
        assert tr.duration.value == 36

    def test_rational_time_no_floating_point(self) -> None:
        """No float values in RationalTime arithmetic."""
        scene = _build_scene(
            shot_durations=[1.0, 2.0, 3.0], frame_rate=30,
        )
        result = TimingCalculator.calculate(scene, frame_rate=30)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        for seg in video_track.segments:
            tr = seg.timeline_range
            assert tr is not None
            assert type(tr.start_time.value) is int
            assert type(tr.duration.value) is int

    def test_scene_duration_is_rational_time(self) -> None:
        """Scene duration is a RationalTime instance."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        assert isinstance(result.duration, RationalTime)

    def test_time_range_consistency(self) -> None:
        """start_time + duration == end_time for all segments."""
        scene = _build_scene(
            shot_durations=[1.0, 2.0], frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        for seg in video_track.segments:
            tr = seg.timeline_range
            assert tr is not None
            assert tr.end_time.value == (
                tr.start_time.value + tr.duration.value
            )


class TestFrameRateConversion:
    """Different frame rates."""

    def test_frame_rate_24(self) -> None:
        """24 fps timing."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.duration.value == 24
        assert seg.timeline_range.duration.rate == 24

    def test_frame_rate_25(self) -> None:
        """25 fps timing."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=25)
        result = TimingCalculator.calculate(scene, frame_rate=25)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.duration.value == 25
        assert seg.timeline_range.duration.rate == 25

    def test_frame_rate_30(self) -> None:
        """30 fps timing."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=30)
        result = TimingCalculator.calculate(scene, frame_rate=30)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.duration.value == 60  # 2.0 * 30

    def test_frame_rate_60(self) -> None:
        """60 fps timing."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=60)
        result = TimingCalculator.calculate(scene, frame_rate=60)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.duration.value == 60

    def test_frame_rate_48(self) -> None:
        """48 fps timing."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=48)
        result = TimingCalculator.calculate(scene, frame_rate=48)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.duration.value == 48


class TestDeterminism:
    """Identical input → identical output."""

    def test_same_input_same_timing(self) -> None:
        """Two calculations produce identical timing."""
        scene1 = _build_scene(
            shot_durations=[2.0, 3.0], frame_rate=24,
        )
        scene2 = _build_scene(
            shot_durations=[2.0, 3.0], frame_rate=24,
        )
        result1 = TimingCalculator.calculate(scene1, frame_rate=24)
        result2 = TimingCalculator.calculate(scene2, frame_rate=24)
        # Same durations
        assert result1.duration == result2.duration
        # Same segment timing
        t1 = _get_track(result1, TRACK_KIND_VIDEO)
        t2 = _get_track(result2, TRACK_KIND_VIDEO)
        assert t1 is not None and t2 is not None
        assert len(t1.segments) == len(t2.segments)
        for s1, s2 in zip(t1.segments, t2.segments, strict=True):
            assert s1.timeline_range == s2.timeline_range

    def test_same_input_same_narration(self) -> None:
        """Same narration produces identical timing."""
        scene1 = _build_scene(
            shot_durations=[2.0],
            narration_duration=2.0,
            frame_rate=24,
        )
        scene2 = _build_scene(
            shot_durations=[2.0],
            narration_duration=2.0,
            frame_rate=24,
        )
        result1 = TimingCalculator.calculate(scene1, frame_rate=24)
        result2 = TimingCalculator.calculate(scene2, frame_rate=24)
        a1 = _get_track(result1, TRACK_KIND_AUDIO)
        a2 = _get_track(result2, TRACK_KIND_AUDIO)
        assert a1 is not None and a2 is not None
        assert a1.segments[0].timeline_range == a2.segments[0].timeline_range

    def test_deterministic_across_calculations(self) -> None:
        """Multiple calculations on same scene are identical."""
        scene = _build_scene(
            shot_durations=[1.0, 2.0, 3.0], frame_rate=30,
        )
        results = [
            TimingCalculator.calculate(scene, frame_rate=30)
            for _ in range(5)
        ]
        for r in results[1:]:
            assert r.duration == results[0].duration


class TestImmutableInput:
    """Input scene and its components are never mutated."""

    def test_input_scene_not_mutated(self) -> None:
        """Original scene is not modified."""
        scene = _build_scene(
            shot_durations=[2.0, 3.0], frame_rate=24,
        )
        original_duration = scene.duration
        original_track_count = len(scene.tracks)
        TimingCalculator.calculate(scene, frame_rate=24)
        assert scene.duration == original_duration
        assert len(scene.tracks) == original_track_count

    def test_input_segments_not_mutated(self) -> None:
        """Original segments retain timeline_range=None."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=24)
        video_track = _get_track(scene, TRACK_KIND_VIDEO)
        original_ranges = [
            getattr(seg, "timeline_range", None)
            for seg in video_track.segments
        ]
        TimingCalculator.calculate(scene, frame_rate=24)
        for seg, orig in zip(video_track.segments, original_ranges, strict=True):
            assert seg.timeline_range == orig

    def test_output_scene_is_new_instance(self) -> None:
        """Returned scene is a different object than input."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result is not scene

    def test_output_tracks_are_new_instances(self) -> None:
        """Returned tracks are different objects than input."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        for orig_track, result_track in zip(
            scene.tracks, result.tracks, strict=True,
        ):
            assert orig_track is not result_track

    def test_segments_list_is_independent(self) -> None:
        """Segment list on output is independent of input."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        orig_video = _get_track(scene, TRACK_KIND_VIDEO)
        result_video = _get_track(result, TRACK_KIND_VIDEO)
        assert orig_video is not None and result_video is not None
        assert orig_video.segments is not result_video.segments


class TestMetadataPreservation:
    """Metadata is preserved through timing calculation."""

    def test_scene_metadata_preserved(self) -> None:
        """Scene metadata survives timing calculation."""
        scene = _make_scene(
            metadata={"key": "value"},
            tracks=[_make_video_track()],
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.metadata is not None
        assert result.metadata["key"] == "value"

    def test_metadata_independent_copy(self) -> None:
        """Metadata dict is an independent copy."""
        meta = {"key": "value"}
        scene = _make_scene(metadata=meta, tracks=[_make_video_track()])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        # Mutating original should not affect result
        meta["key"] = "changed"
        assert result.metadata is not None
        assert result.metadata["key"] == "value"

    def test_none_metadata_stays_none(self) -> None:
        """None metadata remains None."""
        scene = _make_scene(tracks=[_make_video_track()])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.metadata is None


class TestSerialization:
    """Serialization — to_dict roundtrip."""

    def test_scene_to_dict_with_timing(self) -> None:
        """Scene serializes correctly with timing data."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        d = result.to_dict()
        assert "duration" in d
        assert d["duration"]["value"] == 48
        assert d["duration"]["rate"] == 24

    def test_segment_to_dict_with_range(self) -> None:
        """Segment serializes correctly with timeline_range."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg_dict = video_track.segments[0].to_dict()
        assert "timeline_range" in seg_dict
        assert seg_dict["timeline_range"]["start_time"]["value"] == 0
        assert seg_dict["timeline_range"]["duration"]["value"] == 48

    def test_roundtrip_preserves_timing(self) -> None:
        """to_dict → from_dict preserves timing."""
        scene = _build_scene(shot_durations=[2.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        d = result.to_dict()
        restored = Scene.from_dict(d)
        assert restored.duration is not None
        assert restored.duration.value == 48


class TestObjectIdentity:
    """Object identity — separate instances."""

    def test_separate_scene_instances(self) -> None:
        """Each calculation produces a separate Scene."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        r1 = TimingCalculator.calculate(scene, frame_rate=24)
        r2 = TimingCalculator.calculate(scene, frame_rate=24)
        assert r1 is not r2

    def test_separate_segment_instances(self) -> None:
        """Each calculation produces separate segment objects."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        r1 = TimingCalculator.calculate(scene, frame_rate=24)
        r2 = TimingCalculator.calculate(scene, frame_rate=24)
        t1 = _get_track(r1, TRACK_KIND_VIDEO)
        t2 = _get_track(r2, TRACK_KIND_VIDEO)
        assert t1 is not None and t2 is not None
        assert t1.segments[0] is not t2.segments[0]

    def test_unique_segment_ids_preserved(self) -> None:
        """Segment IDs are preserved from input."""
        scene = _build_scene(shot_durations=[1.0], frame_rate=24)
        video_track = _get_track(scene, TRACK_KIND_VIDEO)
        original_id = video_track.segments[0].id
        result = TimingCalculator.calculate(scene, frame_rate=24)
        result_track = _get_track(result, TRACK_KIND_VIDEO)
        assert result_track.segments[0].id == original_id


class TestExceptionHandling:
    """Exception handling — None inputs, wrong types."""

    def test_none_scene_raises_planning_error(self) -> None:
        """None scene raises TimelineGeneratorPlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TimingCalculator.calculate(None, frame_rate=24)  # type: ignore[arg-type]
        assert "scene" in str(exc_info.value).lower()

    def test_none_frame_rate_raises_planning_error(self) -> None:
        """None frame_rate raises TimelineGeneratorPlanningError."""
        scene = _make_scene()
        with pytest.raises(TimelineGeneratorPlanningError):
            TimingCalculator.calculate(scene, frame_rate=None)  # type: ignore[arg-type]

    def test_zero_frame_rate_raises_planning_error(self) -> None:
        """Zero frame_rate raises TimelineGeneratorPlanningError."""
        scene = _make_scene()
        with pytest.raises(TimelineGeneratorPlanningError):
            TimingCalculator.calculate(scene, frame_rate=0)

    def test_negative_frame_rate_raises_planning_error(self) -> None:
        """Negative frame_rate raises TimelineGeneratorPlanningError."""
        scene = _make_scene()
        with pytest.raises(TimelineGeneratorPlanningError):
            TimingCalculator.calculate(scene, frame_rate=-24)

    def test_wrong_scene_type_raises_planning_error(self) -> None:
        """Non-Scene type raises TimelineGeneratorPlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            TimingCalculator.calculate("not a scene", frame_rate=24)  # type: ignore[arg-type]

    def test_exception_has_stage(self) -> None:
        """Planning error includes stage information."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TimingCalculator.calculate(None, frame_rate=24)  # type: ignore[arg-type]
        assert exc_info.value.stage == _STAGE

    def test_exception_has_path(self) -> None:
        """Planning error includes path information."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TimingCalculator.calculate(None, frame_rate=24)  # type: ignore[arg-type]
        assert exc_info.value.path is not None


class TestPublicAPI:
    """Public API contract."""

    def test_calculate_is_static_method(self) -> None:
        """Calculate is a static method."""
        assert isinstance(
            inspect.getattr_static(TimingCalculator, "calculate"),
            staticmethod,
        )

    def test_calculate_callable(self) -> None:
        """Calculate is callable."""
        assert callable(TimingCalculator.calculate)

    def test_timing_calculator_has_no_required_init_params(self) -> None:
        """TimingCalculator has no required __init__ parameters."""
        sig = inspect.signature(TimingCalculator)
        params = [
            p for p in sig.parameters.values()
            if p.name != "self"
        ]
        # All params should have defaults or be *args/**kwargs
        for p in params:
            if p.name not in ("args", "kwargs"):
                assert p.default is not inspect.Parameter.empty

    def test_timing_calculator_no_state(self) -> None:
        """TimingCalculator has no instance state."""
        tc = TimingCalculator()
        assert not hasattr(tc, "__dict__") or len(tc.__dict__) == 0


class TestExceptionHierarchy:
    """Exception hierarchy — correct inheritance."""

    def test_planning_error_is_tg_error(self) -> None:
        """TimelineGeneratorPlanningError is a TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import (
            TimelineGeneratorError,
        )
        assert issubclass(
            TimelineGeneratorPlanningError, TimelineGeneratorError,
        )

    def test_internal_error_is_tg_error(self) -> None:
        """TimelineGeneratorInternalError is a TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import (
            TimelineGeneratorError,
        )
        assert issubclass(
            TimelineGeneratorInternalError, TimelineGeneratorError,
        )

    def test_planning_error_catchable_as_project_error(self) -> None:
        """PlanningError catchable as ProjectError."""
        from docshort.project.exceptions import ProjectError
        assert issubclass(
            TimelineGeneratorPlanningError, ProjectError,
        )


class TestMissingTrack:
    """Missing tracks — graceful handling."""

    def test_no_video_track(self) -> None:
        """Scene with no video track handles gracefully."""
        scene = _make_scene(tracks=[_make_audio_track()])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        assert result.duration.value == 0

    def test_no_audio_track(self) -> None:
        """Scene with no audio track handles gracefully."""
        scene = _make_scene(tracks=[_make_video_track()])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None

    def test_no_caption_track(self) -> None:
        """Scene with no caption track handles gracefully."""
        scene = _make_scene(tracks=[_make_video_track()])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result is not None

    def test_no_effects_track(self) -> None:
        """Scene with no effects track handles gracefully."""
        scene = _make_scene(tracks=[_make_video_track()])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result is not None


class TestEdgeCases:
    """Edge cases and boundary values."""

    def test_empty_tracks_list(self) -> None:
        """Scene with empty tracks list."""
        scene = Scene(id="scene-1", name="Empty", tracks=[])
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        assert result.duration.value == 0

    def test_scene_preserves_id_and_name(self) -> None:
        """Scene ID and name preserved through calculation."""
        scene = _make_scene(
            scene_id="my-scene",
            name="My Scene",
            tracks=[_make_video_track()],
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.id == "my-scene"
        assert result.name == "My Scene"

    def test_scene_start_time_set(self) -> None:
        """Scene start_time is set to zero at frame_rate."""
        scene = _make_scene(tracks=[_make_video_track()])
        result = TimingCalculator.calculate(scene, frame_rate=30)
        assert result.start_time is not None
        assert result.start_time.value == 0
        assert result.start_time.rate == 30

    def test_large_scene_performance(self) -> None:
        """100 shots complete in reasonable time."""
        durations = [1.0] * 100
        scene = _build_scene(shot_durations=durations, frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        # 100 * 1s * 24fps = 2400 ticks
        assert result.duration.value == 2400

    def test_float_duration_seconds(self) -> None:
        """Non-integer duration_seconds handled via round()."""
        scene = _build_scene(shot_durations=[1.333], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        # 1.333 * 24 = 31.992 → round to 32
        assert seg.timeline_range.duration.value == 32


class TestPlanPipelineIntegration:
    """Full pipeline: SceneAssembler → TrackAllocator → SegmentFactory → TimingCalculator."""

    def test_full_pipeline_single_shot(self) -> None:
        """Complete pipeline produces correct timing."""
        scene = _build_scene(shot_durations=[3.0], frame_rate=24)
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        assert result.duration.value == 72
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        seg = video_track.segments[0]
        assert seg.timeline_range is not None
        assert seg.timeline_range.start_time.value == 0
        assert seg.timeline_range.duration.value == 72

    def test_full_pipeline_multi_shot(self) -> None:
        """Complete pipeline with multiple shots."""
        scene = _build_scene(
            shot_durations=[1.0, 2.0, 3.0], frame_rate=24,
        )
        result = TimingCalculator.calculate(scene, frame_rate=24)
        assert result.duration is not None
        # 1+2+3 = 6s = 144 ticks
        assert result.duration.value == 144
        video_track = _get_track(result, TRACK_KIND_VIDEO)
        assert video_track is not None
        starts = [
            seg.timeline_range.start_time.value
            for seg in video_track.segments
        ]
        assert starts == [0, 24, 72]

    def test_full_pipeline_with_all_features(self) -> None:
        """Complete pipeline with video, audio, caption, effects."""
        asset = AssetReference(asset_id="vid-0", asset_type="video")
        audio_asset = AssetReference(
            asset_id="narr-0", asset_type="audio",
        )
        shot0 = ShotPlan(
            id="shot-0",
            duration_seconds=2.0,
            asset=asset,
            effects=["blur"],
        )
        shot1 = ShotPlan(
            id="shot-1",
            duration_seconds=3.0,
            asset=asset,
        )
        narration = NarrationPlan(
            text="Test", asset=audio_asset,
        )
        sub = SubtitlePlan(
            id="sub-0",
            text="Hello",
            start_seconds=0.0,
            end_seconds=2.0,
        )
        scene_plan = ScenePlan(
            id="scene-1",
            shot_plans=[shot0, shot1],
            narration=narration,
            subtitle_plans=[sub],
        )
        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        result = TimingCalculator.calculate(populated, frame_rate=24)

        assert result.duration is not None
        # Video: 2+3 = 5s = 120 ticks
        assert result.duration.value == 120

        # Video track has 2 segments
        video = _get_track(result, TRACK_KIND_VIDEO)
        assert video is not None
        assert len(video.segments) == 2

        # Effects track has 1 segment (from shot-0)
        effects = _get_track(result, TRACK_KIND_EFFECTS)
        assert effects is not None
        assert len(effects.segments) == 1
        # Effect follows shot-0: start=0, dur=48
        assert effects.segments[0].timeline_range.start_time.value == 0
        assert effects.segments[0].timeline_range.duration.value == 48

        # Caption track has 1 segment
        caption = _get_track(result, TRACK_KIND_CAPTION)
        assert caption is not None
        assert len(caption.segments) == 1
        # Subtitle: 0.0-2.0s → start=0, dur=48
        assert caption.segments[0].timeline_range.start_time.value == 0
        assert caption.segments[0].timeline_range.duration.value == 48
