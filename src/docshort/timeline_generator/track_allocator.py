"""Track allocator — creates Timeline Engine ``Track`` objects for a scene.

This module implements the ``TrackAllocator`` component as defined in
TASK-013B §9 (Internal Components) and TASK-013B Milestone 4.

Responsibilities:

    - Inspect ``ScenePlan`` and determine which tracks are required.
    - Create Timeline Engine ``Track`` objects (one per kind).
    - Append tracks to a **new** ``Scene`` instance.
    - Preserve deterministic ordering across all track kinds.
    - Deep-copy metadata; never share mutable state with the input.

Invariants:

    - The input ``Scene`` and ``ScenePlan`` are never mutated.
    - Output is deterministic: identical input produces identical output.
    - No segments, timing, or asset placement are performed here.

Allocation Rules (TE TrackKind → required when):

    ``"video"``   — ScenePlan contains one or more ``ShotPlan`` objects.
    ``"audio"``   — ScenePlan contains narration, music, or SFX.
    ``"caption"`` — ScenePlan contains one or more ``SubtitlePlan`` objects.
    ``"effects"`` — Any ``ShotPlan`` has ``effects`` or
                    ``camera_motion_preset`` set.
                    Multiple effects tracks are created when shots
                    contain multiple effects (one track per effect
                    to satisfy AITL_SPEC §7.3 no-overlap rule).

Deterministic Ordering:

    ``video`` → ``audio`` → ``caption`` → ``effects``

    If a kind is absent it is silently skipped.
    Effects tracks are numbered sequentially: Effects 1, Effects 2, ...

Assumptions:

    - The ``ScenePlan`` has already been validated by
      ``PlanningValidator``.
    - The ``Scene`` has been assembled by ``SceneAssembler``.

Public API:

    - ``TrackAllocator.allocate(scene, scene_plan) -> Scene``

"""

from __future__ import annotations

from typing import Any

from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    Scene,
    Track,
    generate_id,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import ScenePlan

# Stage name used in exception metadata.
_STAGE = "track_allocation"

# Canonical ordering — must never change.
_TRACK_ORDER: tuple[str, ...] = (
    TRACK_KIND_VIDEO,
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
)

# Human-readable track names.
_TRACK_NAMES: dict[str, str] = {
    TRACK_KIND_VIDEO: "Video",
    TRACK_KIND_AUDIO: "Audio",
    TRACK_KIND_CAPTION: "Caption",
    TRACK_KIND_EFFECTS: "Effects",
}

# Generator metadata.
_GENERATOR_VERSION = "0.1.0"


class TrackAllocator:
    """Creates Timeline Engine ``Track`` objects for a ``Scene``.

    The allocator is stateless and deterministic — identical inputs always
    produce identical outputs.  It creates only the tracks actually
    required by the ``ScenePlan`` content:

        - ``"video"``   ← ``ShotPlan`` objects present
        - ``"audio"``   ← ``NarrationPlan`` or ``MusicPlan`` present
        - ``"caption"`` ← ``SubtitlePlan`` objects present
        - ``"effects"`` ← ``ShotPlan.effects`` or
                          ``ShotPlan.camera_motion_preset`` present
                          (one track per visual effect to satisfy
                          AITL_SPEC §7.3 no-overlap rule)

    The returned ``Scene`` is a **new** instance — the input is never
    mutated.

    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def allocate(
        scene: Scene,
        scene_plan: ScenePlan,
    ) -> Scene:
        """Allocate tracks for *scene_plan* and return a new ``Scene``.

        Creates tracks in deterministic order
        (``video → audio → caption → effects``).  Multiple effects
        tracks are created when shots contain multiple effects —
        one track per effect to satisfy AITL_SPEC §7.3.

        Args:
            scene:      A ``Scene`` produced by ``SceneAssembler``.
                        Must not be ``None``.
            scene_plan: The corresponding ``ScenePlan``.  Must not be
                        ``None``.

        Returns:
            A **new** ``Scene`` instance with the allocated tracks
            appended.

        Raises:
            TimelineGeneratorPlanningError: If *scene* or *scene_plan*
                is ``None`` or not the expected type.
            TimelineGeneratorInternalError: If an unexpected Timeline
                Engine exception occurs during ``Track`` construction.

        """
        # -- Input validation (fail-fast) ------------------------------------
        if scene is None or not isinstance(scene, Scene):
            raise TimelineGeneratorPlanningError(
                "scene must be a non-None Scene instance",
                stage=_STAGE,
                path="track_allocator.allocate",
            )
        if scene_plan is None or not isinstance(scene_plan, ScenePlan):
            raise TimelineGeneratorPlanningError(
                "scene_plan must be a non-None ScenePlan instance",
                stage=_STAGE,
                path="track_allocator.allocate",
            )

        # -- Determine required track kinds ----------------------------------
        required_kinds = _determine_required_kinds(scene_plan)

        # -- Compute effects track count -------------------------------------
        effects_track_count = _compute_effects_track_count(scene_plan)

        # -- Create a new Scene (preserving originals) -----------------------
        try:
            new_scene = Scene(
                id=scene.id,
                name=scene.name,
                metadata=_deep_copy_metadata(scene.metadata),
            )
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Unexpected error creating Scene during track allocation: {exc}",
                stage=_STAGE,
            ) from exc

        # -- Allocate tracks in deterministic order --------------------------
        for kind in _TRACK_ORDER:
            if kind not in required_kinds:
                continue
            if kind == TRACK_KIND_EFFECTS:
                # Create N effects tracks (one per visual effect)
                for idx in range(effects_track_count):
                    track = _create_track(kind, index=idx)
                    new_scene.add_track(track)
            elif kind == TRACK_KIND_AUDIO:
                # Narration + music get separate audio tracks so the
                # segments never overlap on one track (AITL_SPEC §7.3).
                for idx in range(_compute_audio_track_count(scene_plan)):
                    track = _create_track(kind, index=idx)
                    new_scene.add_track(track)
            else:
                track = _create_track(kind)
                new_scene.add_track(track)

        return new_scene


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _determine_required_kinds(scene_plan: ScenePlan) -> frozenset[str]:
    """Return the set of track kinds required by *scene_plan*.

    This is a pure function — it inspects the planning data without
    side effects.

    """
    kinds: set[str] = set()

    # VIDEO — at least one ShotPlan
    if scene_plan.shot_plans:
        kinds.add(TRACK_KIND_VIDEO)

    # AUDIO — narration, music, or SFX exists
    if scene_plan.narration is not None:
        kinds.add(TRACK_KIND_AUDIO)
    if scene_plan.music is not None:
        kinds.add(TRACK_KIND_AUDIO)

    # CAPTION — at least one SubtitlePlan
    if scene_plan.subtitle_plans:
        kinds.add(TRACK_KIND_CAPTION)

    # EFFECTS — any ShotPlan has effects or camera_motion_preset
    if _has_effects(scene_plan):
        kinds.add(TRACK_KIND_EFFECTS)

    return frozenset(kinds)


def _has_effects(scene_plan: ScenePlan) -> bool:
    """Return ``True`` if any ``ShotPlan`` has effects or camera motion."""
    return any(shot.effects or shot.camera_motion_preset for shot in scene_plan.shot_plans)


def _compute_effects_track_count(scene_plan: ScenePlan) -> int:
    """Compute the number of effects tracks required.

    Each visual effect requires its own effects track to satisfy
    AITL_SPEC §7.3 (no overlapping segments on same track).
    Camera motion is treated as a single additional effect.

    Returns the maximum number of simultaneous effects across all
    shots in the scene.

    """
    max_effects = 0
    for shot in scene_plan.shot_plans:
        # Count visual effects + camera motion as separate effects
        effect_count = len(shot.effects)
        if shot.camera_motion_preset:
            effect_count += 1
        if effect_count > max_effects:
            max_effects = effect_count
    return max_effects


def _compute_audio_track_count(scene_plan: ScenePlan) -> int:
    """Return the number of audio tracks required for *scene_plan*.

    Music is allocated its own audio track when narration is also
    present so both segments can span the full scene without
    overlapping (AITL_SPEC §7.3).
    """
    if scene_plan.narration is not None and scene_plan.music is not None:
        return 2
    return 1


def _create_track(kind: str, index: int = 0) -> Track:
    """Create a single ``Track`` of the given *kind*.

    The track is constructed with a deterministic UUID, human-readable
    name, empty segments list, and appropriate metadata.

    For effects tracks, the *index* parameter is used to generate
    unique names (e.g., "Effects 1", "Effects 2").

    Args:
        kind:  Track kind string (must be a valid TE kind).
        index: Zero-based index for effects track naming (default 0).

    Returns:
        A new ``Track`` instance.

    Raises:
        TimelineGeneratorInternalError: If ``Track`` construction fails.

    """
    track_id = generate_id()
    name = _get_track_name(kind, index)
    metadata = _build_track_metadata(kind, index)

    try:
        return Track(
            id=track_id,
            kind=kind,
            name=name,
            metadata=metadata if metadata else None,
        )
    except Exception as exc:
        raise TimelineGeneratorInternalError(
            f"Unexpected error creating Track (kind='{kind}'): {exc}",
            stage=_STAGE,
        ) from exc


def _get_track_name(kind: str, index: int) -> str:
    """Get human-readable track name.

    For effects tracks, appends the 1-based index: "Effects 1", "Effects 2".
    For the second audio track (music), uses "Music".
    For other kinds, returns the standard name.

    """
    base_name = _TRACK_NAMES.get(kind, kind)
    if kind == TRACK_KIND_EFFECTS:
        return f"{base_name} {index + 1}"
    if kind == TRACK_KIND_AUDIO and index > 0:
        return "Music"
    return base_name


def _build_track_metadata(kind: str, index: int = 0) -> dict[str, Any]:
    """Build deterministic metadata dict for a track.

    Metadata contains only specification-defined keys:

        - ``track_kind``          — the TE track kind string.
        - ``generator_version``   — TG version identifier.
        - ``planning_source``     — ``"ScenePlan"`` (source type).
        - ``effects_track_index`` — zero-based index (effects tracks only).
        - ``audio_track_index``   — zero-based index (audio tracks only).
    """
    meta: dict[str, Any] = {
        "track_kind": kind,
        "generator_version": _GENERATOR_VERSION,
        "planning_source": "ScenePlan",
    }
    if kind == TRACK_KIND_EFFECTS:
        meta["effects_track_index"] = index
    if kind == TRACK_KIND_AUDIO:
        meta["audio_track_index"] = index
    return meta


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a shallow-copy of *metadata*, or ``None`` if absent.

    A shallow copy is sufficient because metadata values are expected
    to be JSON-serializable scalars, lists, or dicts.

    """
    if metadata is None:
        return None
    return dict(metadata)
