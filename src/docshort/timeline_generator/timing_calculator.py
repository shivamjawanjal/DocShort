"""Timing calculator — assigns precise RationalTime ranges to segments.

This module implements the ``TimingCalculator`` component as defined in
TASK-013 §18.5 (TimingCalculator) and TASK-013B Milestone 6.

Responsibilities:

    - Assign ``RationalTime`` ``timeline_range`` to every segment on
      every track.
    - Calculate sequential start/end times for video tracks based on
      ``ShotPlan.duration_seconds``.
    - Calculate narration clip duration from ``NarrationPlan``.
    - Convert subtitle timing (``start_seconds`` / ``end_seconds``) to
      ``RationalTime``.
    - Map effect segment timing to their owning shot plan.
    - Compute scene duration as the maximum end time across all tracks.
    - Preserve deterministic ordering and all metadata.

Invariants:

    - The input ``Scene`` and all its ``Track`` and segment objects are
      never mutated — the returned ``Scene`` is a new instance.
    - Output is deterministic: identical input produces identical output.
    - No floating-point timeline objects are created — all arithmetic
      uses ``RationalTime`` integer ticks.
    - No tracks or segments are created or destroyed — only timing is
      assigned.

Timing Rules:

    - Video/Image segments are placed sequentially with no gaps and
      no overlaps.
    - Narration clips span the full scene duration (or their explicit
      duration).
    - Subtitle/Caption segments use their planning start/end times
      relative to the scene.
    - Effect segments follow the timing of their owning shot plan.
    - Music/SFX clips keep their existing timing if present.
    - Scene duration equals the maximum end time across all tracks.

Assumptions:

    - The ``Scene`` has been assembled by ``SceneAssembler``,
      allocated by ``TrackAllocator``, and populated by
      ``SegmentFactory``.
    - All segments on the scene have ``timeline_range=None`` before
      this calculator runs.

Public API:

    - ``TimingCalculator.calculate(scene, frame_rate) -> Scene``

"""

from __future__ import annotations

import copy
from typing import Any

from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    RationalTime,
    Scene,
    TimeRange,
    Track,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)

# Stage name used in exception metadata.
_STAGE = "timing_calculation"

# Default rate used when no segments exist (matches TE default).
_DEFAULT_RATE = 24


# ===================================================================
# Public API
# ===================================================================


class TimingCalculator:
    """Assigns precise ``RationalTime`` ranges to every segment.

    The calculator is stateless and deterministic — identical inputs
    always produce identical outputs.  It creates a **new** ``Scene``
    with ``timeline_range`` assigned to every segment and ``duration``
    set on the scene.

    No tracks or segments are created or destroyed.  No floating-point
    timeline objects are produced.

    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def calculate(
        scene: Scene,
        frame_rate: int,
    ) -> Scene:
        """Assign timing to all segments and return a new ``Scene``.

        Processes each track sequentially, assigning ``RationalTime``
        ``timeline_range`` values to every segment.  Computes scene
        duration as the maximum end time across all tracks.

        Args:
            scene:      A populated ``Scene`` produced by
                        ``SegmentFactory``.  Must not be ``None``.
            frame_rate: Ticks per second for ``RationalTime`` (e.g.
                        ``24``, ``25``, ``30``).  Must be a positive
                        integer.

        Returns:
            A **new** ``Scene`` instance with timing assigned to all
            segments and ``duration`` computed.

        Raises:
            TimelineGeneratorPlanningError: If *scene* or *frame_rate*
                is invalid.
            TimelineGeneratorInternalError: If an unexpected Timeline
                Engine exception occurs.

        """
        # -- Input validation (fail-fast) ------------------------------------
        if scene is None or not isinstance(scene, Scene):
            raise TimelineGeneratorPlanningError(
                "scene must be a non-None Scene instance",
                stage=_STAGE,
                path="timing_calculator.calculate",
            )
        if not isinstance(frame_rate, int) or frame_rate <= 0:
            raise TimelineGeneratorPlanningError(
                f"frame_rate must be a positive integer, got {frame_rate!r}",
                stage=_STAGE,
                path="timing_calculator.calculate",
            )

        # -- Copy scene and tracks (never mutate originals) ------------------
        track_copies = _copy_tracks(scene)

        # -- Build shot timing lookup for effect synchronization -------------
        shot_plans = _find_scene_plan_shots(scene)
        shot_timing = _build_shot_timing_map(shot_plans, frame_rate)

        # -- Assign timing per track kind ------------------------------------
        # First pass: video tracks (determines scene duration)
        for track in track_copies:
            if track.kind == TRACK_KIND_VIDEO:
                _assign_sequential_video_timing(
                    track,
                    shot_plans,
                    frame_rate,
                )

        # Compute scene duration from video tracks (used by narration)
        scene_duration_ticks = (
            _compute_scene_duration(
                track_copies,
                frame_rate,
            )
            .convert_rate(frame_rate)
            .value
        )

        for track in track_copies:
            if track.kind == TRACK_KIND_CAPTION:
                _assign_caption_timing(track, frame_rate)
            elif track.kind == TRACK_KIND_AUDIO:
                _assign_audio_timing(track, scene_duration_ticks, frame_rate)
            elif track.kind == TRACK_KIND_EFFECTS:
                _assign_effects_timing(track, shot_timing)

        # -- Compute scene duration ------------------------------------------
        duration = _compute_scene_duration(track_copies, frame_rate)

        # -- Construct new Scene ---------------------------------------------
        try:
            new_scene = Scene(
                id=scene.id,
                name=scene.name,
                duration=duration,
                start_time=RationalTime(value=0, rate=frame_rate),
                tracks=track_copies,
                metadata=_deep_copy_metadata(scene.metadata),
            )
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Unexpected error creating Scene during timing calculation: {exc}",
                stage=_STAGE,
            ) from exc

        return new_scene


# ===================================================================
# Internal helpers — track copying
# ===================================================================


def _copy_tracks(scene: Scene) -> list[Track]:
    """Return independent copies of all tracks and their segments.

    Each copy has its own ``segments`` list with independent segment
    objects so that assigning timing to segments on the copy does not
    affect the original.

    """
    copies: list[Track] = []
    for track in scene.tracks:
        track_copy = copy.copy(track)
        track_copy.segments = [copy.copy(seg) for seg in track.segments]
        copies.append(track_copy)
    return copies


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a shallow copy of *metadata*, or ``None`` if absent."""
    if metadata is None:
        return None
    return dict(metadata)


# ===================================================================
# Internal helpers — shot timing lookup
# ===================================================================


def _find_scene_plan_shots(scene: Scene) -> list[Any]:
    """Extract shot-like information from scene segments.

    The ``TimingCalculator`` works on an already-populated ``Scene``.
    Shot durations are embedded in the segment metadata set by
    ``SegmentFactory`` (``planning_source`` key in metadata) and in
    the ``name`` field (which equals ``ShotPlan.id``).

    We reconstruct shot durations from ``VideoClip`` segment metadata
    that contains the original ``duration_seconds`` in source metadata.

    Returns an ordered list of ``(shot_id, duration_seconds)`` tuples
    extracted from the segments.

    """
    from docshort.timeline.models import ImageClip, VideoClip

    shots: list[tuple[str, float]] = []
    for track in scene.tracks:
        if track.kind != TRACK_KIND_VIDEO:
            continue
        for seg in track.segments:
            if not isinstance(seg, (VideoClip, ImageClip)):
                continue
            # The segment name is set to ShotPlan.id by SegmentFactory.
            shot_id = seg.name
            # Duration is stored in source_metadata by SegmentFactory.
            duration_seconds = _extract_duration_from_segment(seg)
            if duration_seconds is not None and duration_seconds > 0:
                shots.append((shot_id, duration_seconds))
    return shots


def _extract_duration_from_segment(
    seg: Any,
) -> float | None:
    """Extract duration_seconds from a segment's metadata.

    ``SegmentFactory`` stores shot metadata in the segment's
    ``metadata["source_metadata"]`` dict when the source is a
    ``ShotPlan``.  We look for a ``duration_seconds`` key there.

    """
    meta = getattr(seg, "metadata", None)
    if meta is None:
        return None
    source_meta = meta.get("source_metadata")
    if source_meta is None or not isinstance(source_meta, dict):
        return None
    val = source_meta.get("duration_seconds")
    if val is None:
        return None
    return float(val)


def _build_shot_timing_map(
    shot_plans: list[tuple[str, float]],
    frame_rate: int,
) -> dict[str, TimeRange]:
    """Build a mapping from shot ID to its sequential ``TimeRange``.

    Processes shots in order, accumulating start time.  Returns a dict
    mapping each shot ID to its computed ``TimeRange``.

    """
    timing: dict[str, TimeRange] = {}
    current_tick = 0
    for shot_id, duration_sec in shot_plans:
        duration_ticks = _seconds_to_ticks(duration_sec, frame_rate)
        start = RationalTime(value=current_tick, rate=frame_rate)
        duration = RationalTime(value=duration_ticks, rate=frame_rate)
        timing[shot_id] = TimeRange(start_time=start, duration=duration)
        current_tick += duration_ticks
    return timing


# ===================================================================
# Internal helpers — time conversion
# ===================================================================


def _seconds_to_ticks(seconds: float, frame_rate: int) -> int:
    """Convert *seconds* to integer ticks at *frame_rate*.

    Uses ``round()`` to avoid floating-point truncation issues.
    The result is always >= 0.

    """
    return max(0, round(seconds * frame_rate))


def _make_range(
    start_tick: int,
    duration_tick: int,
    frame_rate: int,
) -> TimeRange:
    """Create a ``TimeRange`` from integer tick values."""
    return TimeRange(
        start_time=RationalTime(value=start_tick, rate=frame_rate),
        duration=RationalTime(value=duration_tick, rate=frame_rate),
    )


# ===================================================================
# Internal helpers — video track timing
# ===================================================================


def _assign_sequential_video_timing(
    track: Track,
    shot_plans: list[tuple[str, float]],
    frame_rate: int,
) -> None:
    """Assign sequential ``timeline_range`` to video track segments.

    Each video/image segment receives timing based on the
    corresponding ``ShotPlan.duration_seconds``.  Segments are
    placed end-to-end with no gaps or overlaps.

    Segments that do not correspond to a shot plan (e.g. ``Gap``)
    receive zero duration at the current position.

    """
    from docshort.timeline.models import ImageClip, VideoClip

    current_tick = 0
    shot_index = 0

    for seg in track.segments:
        # Determine segment duration from shot plan
        if isinstance(seg, (VideoClip, ImageClip)):
            if shot_index < len(shot_plans):
                _, duration_sec = shot_plans[shot_index]
                duration_ticks = _seconds_to_ticks(duration_sec, frame_rate)
                shot_index += 1
            else:
                # No matching shot plan — use zero duration
                duration_ticks = 0
        else:
            # Unknown segment type — zero duration
            duration_ticks = 0

        seg.timeline_range = _make_range(
            current_tick,
            duration_ticks,
            frame_rate,
        )
        current_tick += duration_ticks


# ===================================================================
# Internal helpers — audio timing
# ===================================================================


def _assign_audio_timing(
    track: Track,
    scene_duration_ticks: int,
    frame_rate: int,
) -> None:
    """Assign ``timeline_range`` to narration and music clips.

    For ``NarrationClip`` and ``MusicClip`` segments, timing spans the
    full scene duration.  All narration clips share the same start/end
    time, which equals the scene duration.  This matches the
    documentary narration pattern where narration underlies the entire
    scene, and the music bed that accompanies it.

    Segments that already carry a ``timeline_range`` keep their
    existing timing (music/SFX clips may be pre-timed).

    The *scene_duration_ticks* parameter is computed externally from
    video tracks to avoid circular dependency (audio depends on scene
    duration, scene duration depends on tracks).

    """
    from docshort.timeline.models import MusicClip, NarrationClip

    for seg in track.segments:
        if isinstance(seg, (NarrationClip, MusicClip)) and seg.timeline_range is None:
            seg.timeline_range = _make_range(
                0,
                scene_duration_ticks,
                frame_rate,
            )


# ===================================================================
# Internal helpers — caption timing
# ===================================================================


def _assign_caption_timing(
    track: Track,
    frame_rate: int,
) -> None:
    """Assign ``timeline_range`` to caption/subtitle segments.

    ``SubtitleSegment`` and ``CaptionSegment`` use their planning
    ``start_seconds`` / ``end_seconds`` (stored in segment metadata
    by ``SegmentFactory``) converted to ``RationalTime``.

    If timing metadata is not available, segments are placed
    sequentially.

    """
    from docshort.timeline.models import CaptionSegment, SubtitleSegment

    for seg in track.segments:
        if isinstance(seg, (SubtitleSegment, CaptionSegment)):
            start_sec, end_sec = _extract_caption_timing(seg)
            start_ticks = _seconds_to_ticks(start_sec, frame_rate)
            duration_ticks = _seconds_to_ticks(
                end_sec - start_sec,
                frame_rate,
            )
            seg.timeline_range = _make_range(
                start_ticks,
                duration_ticks,
                frame_rate,
            )


def _extract_caption_timing(seg: Any) -> tuple[float, float]:
    """Extract start/end seconds from a caption segment metadata.

    ``SegmentFactory`` stores subtitle metadata including the original
    ``start_seconds`` and ``end_seconds`` from ``SubtitlePlan``.

    Returns ``(start_seconds, end_seconds)`` or ``(0.0, 0.0)`` if
    unavailable.

    """
    meta = getattr(seg, "metadata", None)
    if meta is None:
        return (0.0, 0.0)
    source_meta = meta.get("source_metadata")
    if source_meta is None or not isinstance(source_meta, dict):
        return (0.0, 0.0)
    start = float(source_meta.get("start_seconds", 0.0))
    end = float(source_meta.get("end_seconds", 0.0))
    if end <= start:
        return (start, start)
    return (start, end)


# ===================================================================
# Internal helpers — effects timing
# ===================================================================


def _assign_effects_timing(
    track: Track,
    shot_timing: dict[str, TimeRange],
) -> None:
    """Assign ``timeline_range`` to effect segments.

    Each effect segment follows the timing of its owning shot plan.
    The shot ID is extracted from the segment ``name`` field, which
    ``SegmentFactory`` sets to ``"{shot_id}:{effect_type}"``.

    If the owning shot is not found in ``shot_timing``, the effect
    receives zero duration.

    """
    from docshort.timeline.models import EffectSegment

    for seg in track.segments:
        if isinstance(seg, EffectSegment):
            shot_id = _extract_shot_id_from_effect(seg)
            if shot_id in shot_timing:
                shot_range = shot_timing[shot_id]
                seg.timeline_range = TimeRange(
                    start_time=shot_range.start_time,
                    duration=shot_range.duration,
                )
            else:
                # Unknown shot — assign zero duration
                seg.timeline_range = TimeRange(
                    start_time=RationalTime(value=0, rate=_DEFAULT_RATE),
                    duration=RationalTime(value=0, rate=_DEFAULT_RATE),
                )


def _extract_shot_id_from_effect(seg: Any) -> str:
    """Extract the shot ID from an effect segment name.

    ``SegmentFactory`` names effect segments as
    ``"{shot_id}:{effect_type}"``.

    """
    name = getattr(seg, "name", "")
    if ":" in name:
        return name.split(":", 1)[0]
    return ""


# ===================================================================
# Internal helpers — scene duration
# ===================================================================


def _compute_scene_duration(
    tracks: list[Track],
    frame_rate: int,
) -> RationalTime:
    """Compute scene duration as the maximum end time across all tracks.

    Iterates over all tracks and finds the maximum ``end_time`` among
    all segments.  If no segments have timing, returns zero duration
    at *frame_rate*.

    """
    max_end_tick = 0

    for track in tracks:
        for seg in track.segments:
            tr = getattr(seg, "timeline_range", None)
            if tr is not None:
                end = tr.end_time
                end_tick = end.convert_rate(frame_rate).value
                if end_tick > max_end_tick:
                    max_end_tick = end_tick

    return RationalTime(value=max_end_tick, rate=frame_rate)
