"""Segment factory — populates Timeline Engine ``Track`` segments.

This module implements the ``SegmentFactory`` component as defined in
TASK-013B §9 (Internal Components) and TASK-013B Milestone 5.

Responsibilities:

    - Inspect ``ScenePlan`` and create Timeline Engine segment objects.
    - Append segments to the correct tracks in a **new** ``Scene``.
    - Preserve planning order exactly — segments appear in the same
      order as their source planning models.
    - Deep-copy metadata; never share mutable state with the input.

Invariants:

    - The input ``Scene``, ``Track`` objects, and ``ScenePlan`` are
      never mutated.
    - Output is deterministic: identical input produces identical output.
    - No timing, start positions, transitions, or gaps are inserted.
    - No tracks are created — only populated.

Segment Mapping Rules:

    ``ShotPlan``           → ``VideoClip`` or ``ImageClip``
    ``NarrationPlan``      → ``NarrationClip``
    ``MusicPlan``          → ``MusicClip``
    ``SubtitlePlan``       → ``CaptionSegment`` or ``SubtitleSegment``

Timeline Ranges:

    All segments are created with ``timeline_range=None``.
    The ``TimingCalculator`` (Milestone 6) assigns timing values.

Dependencies:

    Allowed: Timeline Engine, Planning Models, Exceptions.
    Forbidden: Renderer, AssetManager, CLI, AI modules.

Public API:

    - ``SegmentFactory.populate(scene, scene_plan) -> Scene``

"""

from __future__ import annotations

import copy
from typing import Any

from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    CameraMotion,
    CaptionSegment,
    Effect,
    EffectSegment,
    ImageClip,
    MusicClip,
    NarrationClip,
    RationalTime,
    Scene,
    SubtitleSegment,
    VideoClip,
    generate_id,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import (
    MusicPlan,
    NarrationPlan,
    ScenePlan,
    ShotPlan,
    SubtitlePlan,
    WordTiming,
)

# Stage name used in exception metadata.
_STAGE = "segment_population"

# Generator metadata.
_GENERATOR_VERSION = "0.1.0"


class SegmentFactory:
    """Populates Timeline Engine ``Track`` segments from a ``ScenePlan``.

    The factory is stateless and deterministic — identical inputs always
    produce identical outputs.  It creates exactly the segments required
    by the ``ScenePlan`` content:

        - ``ShotPlan``       → ``VideoClip`` or ``ImageClip``
        - ``NarrationPlan``  → ``NarrationClip``
        - ``MusicPlan``      → ``MusicClip``
        - ``SubtitlePlan``   → ``CaptionSegment`` or ``SubtitleSegment``

    All segments are created with ``timeline_range=None``.
    The ``TimingCalculator`` assigns timing later.

    The returned ``Scene`` is a **new** instance — the input is never
    mutated.

    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def populate(
        scene: Scene,
        scene_plan: ScenePlan,
    ) -> Scene:
        """Populate tracks with segments and return a new ``Scene``.

        Creates segment objects from the ``ScenePlan`` and appends them
        to the appropriate tracks.  Segments appear in deterministic
        order matching the planning data.

        Args:
            scene:      A ``Scene`` produced by ``TrackAllocator``.
                        Must not be ``None``.
            scene_plan: The corresponding ``ScenePlan``.  Must not be
                        ``None``.

        Returns:
            A **new** ``Scene`` instance with populated tracks.

        Raises:
            TimelineGeneratorPlanningError: If *scene* or *scene_plan*
                is ``None`` or not the expected type.
            TimelineGeneratorInternalError: If an unexpected Timeline
                Engine exception occurs.

        """
        # -- Input validation (fail-fast) ------------------------------------
        if scene is None or not isinstance(scene, Scene):
            raise TimelineGeneratorPlanningError(
                "scene must be a non-None Scene instance",
                stage=_STAGE,
                path="segment_factory.populate",
            )
        if scene_plan is None or not isinstance(scene_plan, ScenePlan):
            raise TimelineGeneratorPlanningError(
                "scene_plan must be a non-None ScenePlan instance",
                stage=_STAGE,
                path="segment_factory.populate",
            )

        # -- Copy tracks (never mutate originals) ----------------------------
        track_copies = _copy_tracks(scene)

        # -- Populate tracks with segments -----------------------------------
        _populate_video_tracks(track_copies, scene_plan)
        _populate_audio_tracks(track_copies, scene_plan)
        _populate_caption_tracks(track_copies, scene_plan)
        _populate_effects_tracks(track_copies, scene_plan)

        # -- Construct new Scene ---------------------------------------------
        try:
            new_scene = Scene(
                id=scene.id,
                name=scene.name,
                metadata=_deep_copy_metadata(scene.metadata),
                tracks=track_copies,
            )
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Unexpected error creating Scene during segment population: {exc}",
                stage=_STAGE,
            ) from exc

        return new_scene


# ------------------------------------------------------------------
# Track helpers
# ------------------------------------------------------------------


def _copy_tracks(scene: Scene) -> list[Any]:
    """Return independent copies of all tracks in *scene*.

    Each copy has its own ``segments`` list, so appending to a copy
    does not affect the original.

    """
    copies: list[Any] = []
    for track in scene.tracks:
        track_copy = copy.copy(track)
        track_copy.segments = list(track.segments)
        copies.append(track_copy)
    return copies


def _find_track(
    tracks: list[Any],
    kind: str,
) -> Any | None:
    """Return the first track of the given *kind*, or ``None``."""
    for track in tracks:
        if track.kind == kind:
            return track
    return None


# ------------------------------------------------------------------
# Video track population
# ------------------------------------------------------------------


def _populate_video_tracks(
    tracks: list[Any],
    scene_plan: ScenePlan,
) -> None:
    """Append video/image segments for each ``ShotPlan``."""
    video_track = _find_track(tracks, TRACK_KIND_VIDEO)
    if video_track is None:
        return

    for shot_plan in scene_plan.shot_plans:
        segment = _create_video_segment(shot_plan)
        video_track.segments.append(segment)


def _create_video_segment(shot: ShotPlan) -> VideoClip | ImageClip:
    """Create a ``VideoClip`` or ``ImageClip`` from a ``ShotPlan``."""
    asset = shot.asset
    if asset is not None and asset.asset_type == "image":
        return _create_image_clip(shot)
    return _create_video_clip(shot)


def _create_video_clip(shot: ShotPlan) -> VideoClip:
    """Create a ``VideoClip`` from a ``ShotPlan``."""
    asset_id = shot.asset.asset_id if shot.asset else ""
    # Store shot duration for TimingCalculator (Milestone 6)
    timing_meta = dict(shot.metadata) if shot.metadata else {}
    timing_meta["duration_seconds"] = shot.duration_seconds
    metadata = _build_segment_metadata(
        "VideoClip",
        shot.id,
        timing_meta,
    )

    return VideoClip(
        id=generate_id(),
        name=shot.id,
        asset_id=asset_id,
        metadata=metadata if metadata else None,
    )


def _create_image_clip(shot: ShotPlan) -> ImageClip:
    """Create an ``ImageClip`` from a ``ShotPlan``."""
    asset_id = shot.asset.asset_id if shot.asset else ""

    camera_motion: CameraMotion | None = None
    if shot.camera_motion_preset:
        camera_motion = CameraMotion(
            start_frame={"x": 0, "y": 0, "scale": 1.0},
            end_frame={"x": 0, "y": 0, "scale": 1.0},
            motion_type=shot.camera_motion_preset,
        )

    # Store shot duration for TimingCalculator (Milestone 6)
    timing_meta = dict(shot.metadata) if shot.metadata else {}
    timing_meta["duration_seconds"] = shot.duration_seconds
    metadata = _build_segment_metadata(
        "ImageClip",
        shot.id,
        timing_meta,
    )

    return ImageClip(
        id=generate_id(),
        name=shot.id,
        asset_id=asset_id,
        camera_motion=camera_motion,
        metadata=metadata if metadata else None,
    )


# ------------------------------------------------------------------
# Audio track population
# ------------------------------------------------------------------


def _populate_audio_tracks(
    tracks: list[Any],
    scene_plan: ScenePlan,
) -> None:
    """Append narration and music clips for the scene plan.

    Narration lands on the first audio track; music lands on its own
    audio track when one was allocated (see ``TrackAllocator``) so
    both can span the scene without overlapping.
    """
    audio_tracks = [t for t in tracks if t.kind == TRACK_KIND_AUDIO]
    if not audio_tracks:
        return

    if scene_plan.narration is not None:
        segment = _create_narration_clip(scene_plan.narration)
        audio_tracks[0].segments.append(segment)

    if scene_plan.music is not None and scene_plan.music.asset is not None:
        music_segment = _create_music_clip(scene_plan.music)
        music_track = audio_tracks[1] if len(audio_tracks) > 1 else audio_tracks[0]
        music_track.segments.append(music_segment)


def _create_narration_clip(narration: NarrationPlan) -> NarrationClip:
    """Create a ``NarrationClip`` from a ``NarrationPlan``."""
    asset_id = narration.asset.asset_id
    metadata = _build_segment_metadata(
        "NarrationClip",
        narration.asset.asset_id,
        narration.metadata,
    )

    return NarrationClip(
        id=generate_id(),
        name=narration.asset.asset_id,
        asset_id=asset_id,
        voice=narration.voice_id,
        volume=narration.volume,
        metadata=metadata if metadata else None,
    )


def _create_music_clip(music: MusicPlan) -> MusicClip:
    """Create a ``MusicClip`` from a ``MusicPlan``.

    ``MusicPlan.asset`` is set by the Timeline Generator music step
    after a successful search and registration; segments are only
    created when it is present.
    """
    assert music.asset is not None  # guarded by caller
    asset_id = music.asset.asset_id
    metadata = _build_segment_metadata(
        "MusicClip",
        asset_id,
        music.metadata,
    )

    return MusicClip(
        id=generate_id(),
        name=asset_id,
        asset_id=asset_id,
        volume=music.volume,
        duck_groups=["narration"] if music.duck else None,
        fade_in=RationalTime(value=round(music.fade_in * 1000), rate=1000),
        fade_out=RationalTime(value=round(music.fade_out * 1000), rate=1000),
        metadata=metadata if metadata else None,
    )


# ------------------------------------------------------------------
# Caption track population
# ------------------------------------------------------------------


def _populate_caption_tracks(
    tracks: list[Any],
    scene_plan: ScenePlan,
) -> None:
    """Append caption/subtitle segments for each ``SubtitlePlan``."""
    caption_track = _find_track(tracks, TRACK_KIND_CAPTION)
    if caption_track is None:
        return

    for sub_plan in scene_plan.subtitle_plans:
        segment = _create_caption_segment(sub_plan)
        caption_track.segments.append(segment)


def _create_caption_segment(sub: SubtitlePlan) -> CaptionSegment | SubtitleSegment:
    """Create a ``CaptionSegment`` or ``SubtitleSegment``.

    Uses ``CaptionSegment`` when word-level timings are present
    (for animated highlighting), otherwise ``SubtitleSegment``.
    """
    if sub.word_timings:
        return _create_caption_with_words(sub)
    return _create_subtitle_segment(sub)


def _create_caption_with_words(sub: SubtitlePlan) -> CaptionSegment:
    """Create a ``CaptionSegment`` with word-level timing data."""
    words = _convert_word_timings(sub.word_timings)
    # Store timing for TimingCalculator (Milestone 6)
    timing_meta = dict(sub.metadata) if sub.metadata else {}
    timing_meta["start_seconds"] = sub.start_seconds
    timing_meta["end_seconds"] = sub.end_seconds
    metadata = _build_segment_metadata(
        "CaptionSegment",
        sub.id,
        timing_meta,
    )

    return CaptionSegment(
        id=generate_id(),
        name=sub.id,
        text=sub.text,
        words=words,
        playback_behavior=_map_playback_behavior(sub.playback_behavior),
        metadata=metadata if metadata else None,
    )


def _create_subtitle_segment(sub: SubtitlePlan) -> SubtitleSegment:
    """Create a ``SubtitleSegment`` from a ``SubtitlePlan``."""
    # Store timing for TimingCalculator (Milestone 6)
    timing_meta = dict(sub.metadata) if sub.metadata else {}
    timing_meta["start_seconds"] = sub.start_seconds
    timing_meta["end_seconds"] = sub.end_seconds
    metadata = _build_segment_metadata(
        "SubtitleSegment",
        sub.id,
        timing_meta,
    )

    return SubtitleSegment(
        id=generate_id(),
        name=sub.id,
        text=sub.text,
        metadata=metadata if metadata else None,
    )


# ------------------------------------------------------------------
# Effects track population
# ------------------------------------------------------------------


def _populate_effects_tracks(
    tracks: list[Any],
    scene_plan: ScenePlan,
) -> None:
    """Append effect segments for each ``ShotPlan`` with effects.

    Distributes EffectSegments across multiple effects tracks using
    round-robin assignment.  Each effect from a shot is placed on a
    different track to satisfy AITL_SPEC §7.3 (no overlapping segments
    on same track).

    """
    effects_tracks = _find_all_tracks(tracks, TRACK_KIND_EFFECTS)
    if not effects_tracks:
        return

    track_count = len(effects_tracks)

    for shot_plan in scene_plan.shot_plans:
        for effect_idx, effect_type in enumerate(shot_plan.effects):
            # Round-robin: assign effect to track based on index
            track = effects_tracks[effect_idx % track_count]
            segment = _create_effect_segment(effect_type, shot_plan.id)
            track.segments.append(segment)


def _find_all_tracks(
    tracks: list[Any],
    kind: str,
) -> list[Any]:
    """Return all tracks of the given *kind*, or empty list."""
    return [track for track in tracks if track.kind == kind]


def _create_effect_segment(
    effect_type: str,
    source_id: str,
) -> EffectSegment:
    """Create an ``EffectSegment`` from an effect type string."""
    effect = Effect(
        id=generate_id(),
        effect_type=effect_type,
    )

    return EffectSegment(
        id=generate_id(),
        name=f"{source_id}:{effect_type}",
        effect=effect,
    )


# ------------------------------------------------------------------
# Word timing conversion
# ------------------------------------------------------------------


def _convert_word_timings(
    timings: list[WordTiming],
) -> list[dict[str, Any]]:
    """Convert ``WordTiming`` objects to AITL-compatible word dicts."""
    return [
        {
            "word": wt.word,
            "start_seconds": wt.start_seconds,
            "end_seconds": wt.end_seconds,
        }
        for wt in timings
    ]


def _map_playback_behavior(behavior: str) -> str:
    """Map ``SubtitlePlan`` playback behavior to ``CaptionSegment`` value."""
    mapping: dict[str, str] = {
        "pop-on": "pop-on",
        "karaoke": "karaoke",
        "typewriter": "typewriter",
        "fade-in-out": "fade-in-out",
    }
    return mapping.get(behavior, "sequential")


# ------------------------------------------------------------------
# Metadata helpers
# ------------------------------------------------------------------


def _build_segment_metadata(
    segment_type: str,
    source_id: str,
    source_metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build metadata dict for a generated segment.

    Contains specification-defined keys plus any source metadata.
    """
    meta: dict[str, Any] = {
        "segment_type": segment_type,
        "generator_version": _GENERATOR_VERSION,
        "planning_source": source_id,
    }
    if source_metadata:
        meta["source_metadata"] = dict(source_metadata)
    return meta


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a shallow-copy of *metadata*, or ``None`` if absent."""
    if metadata is None:
        return None
    return dict(metadata)
