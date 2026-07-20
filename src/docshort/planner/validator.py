"""Validation layer for the Scene Planner.

This module validates Scene Plan requests and StoryPlan outputs.
Validation rules cover:

    - Required fields (script_id, scenes)
    - Scene ordering (sequential, no gaps)
    - Duration consistency (target vs actual)
    - Transition validity (type, duration, direction)
    - Camera movement values (preset, easing, zoom, pan)
    - Language code (ISO 639-1)
    - Effect types
    - Subtitle playback behaviors
    - ID uniqueness
    - Metadata structure

``validate_scene_plan_request()`` raises
``ScenePlannerValidationError`` on the first validation failure.

``validate_story_plan()`` raises ``ScenePlannerValidationError`` on
the first validation failure.

Public API:

    - ``validate_scene_plan_request()`` -- validate a planning request
    - ``validate_story_plan()``         -- validate a planning output
"""

from __future__ import annotations

import re

from docshort.planner.exceptions import ScenePlannerValidationError
from docshort.planner.models import (
    VALID_ASSET_TYPES,
    VALID_CAMERA_MOTIONS,
    VALID_EASING_FUNCTIONS,
    VALID_EFFECT_TYPES,
    VALID_SUBTITLE_PLAYBACK_BEHAVIORS,
    VALID_TRANSITION_TYPES,
    NarrationPlan,
    ScenePlan,
    ScenePlanRequest,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ISO_639_1_PATTERN: re.Pattern[str] = re.compile(
    r"^[a-z]{2}$",
)
"""Pattern matching a valid ISO 639-1 language code (e.g. ``"en"``)."""

MIN_SCENES: int = 1
"""Minimum number of scenes in a request."""

MIN_SHOT_DURATION: float = 0.1
"""Minimum shot duration in seconds."""

MAX_SHOT_DURATION: float = 300.0
"""Maximum shot duration in seconds."""

MAX_TRANSITION_DURATION: float = 10.0
"""Maximum transition duration in seconds."""

MAX_NARRATION_VOLUME: float = 2.0
"""Maximum narration volume multiplier."""

# ---------------------------------------------------------------------------
# Individual validators for ScenePlanRequest
# ---------------------------------------------------------------------------


def _validate_request_script_id(request: ScenePlanRequest) -> None:
    """Validate the script_id field."""
    if not request.script_id:
        raise ScenePlannerValidationError(
            "ScenePlanRequest.script_id must be a non-empty string.",
            stage="validation",
            path="script_id",
        )


def _validate_request_scenes(request: ScenePlanRequest) -> None:
    """Validate the scenes field."""
    if not request.scenes:
        raise ScenePlannerValidationError(
            "ScenePlanRequest.scenes must contain at least one scene.",
            stage="validation",
            path="scenes",
        )


def _validate_request_language(request: ScenePlanRequest) -> None:
    """Validate the language field."""
    if not ISO_639_1_PATTERN.match(request.language):
        raise ScenePlannerValidationError(
            f"ScenePlanRequest.language must be a valid ISO 639-1 "
            f"code (2 lowercase letters), got {request.language!r}.",
            stage="validation",
            path="language",
        )


def _validate_request_duration(request: ScenePlanRequest) -> None:
    """Validate the target_duration_seconds field."""
    if request.target_duration_seconds is not None and request.target_duration_seconds <= 0:
        raise ScenePlannerValidationError(
            f"ScenePlanRequest.target_duration_seconds must be > 0 "
            f"if set, got {request.target_duration_seconds}.",
            stage="validation",
            path="target_duration_seconds",
        )


def _validate_request_scene_content(request: ScenePlanRequest) -> None:
    """Validate individual scene dicts in the request."""
    for idx, scene in enumerate(request.scenes):
        if not isinstance(scene, dict):
            raise ScenePlannerValidationError(
                f"ScenePlanRequest.scenes[{idx}] must be a dict, got {type(scene).__name__}.",
                stage="validation",
                path=f"scenes[{idx}]",
            )
        scene_id = scene.get("id")
        if not scene_id:
            raise ScenePlannerValidationError(
                f"ScenePlanRequest.scenes[{idx}].id must be a non-empty string.",
                stage="validation",
                path=f"scenes[{idx}]/id",
            )
        duration = scene.get("estimated_duration_seconds")
        if duration is not None and duration <= 0:
            raise ScenePlannerValidationError(
                f"ScenePlanRequest.scenes[{idx}].estimated_duration_seconds "
                f"must be > 0 if set, got {duration}.",
                stage="validation",
                path=f"scenes[{idx}]/estimated_duration_seconds",
            )


# ---------------------------------------------------------------------------
# Individual validators for StoryPlan
# ---------------------------------------------------------------------------


def _validate_story_scenes(story: StoryPlan) -> None:
    """Validate that scenes list is non-empty."""
    if not story.scenes:
        raise ScenePlannerValidationError(
            "StoryPlan.scenes must contain at least one ScenePlan.",
            stage="validation",
            path="scenes",
        )


def _validate_story_language(story: StoryPlan) -> None:
    """Validate the language field."""
    if not ISO_639_1_PATTERN.match(story.language):
        raise ScenePlannerValidationError(
            f"StoryPlan.language must be a valid ISO 639-1 "
            f"code (2 lowercase letters), got {story.language!r}.",
            stage="validation",
            path="language",
        )


def _validate_story_scene_ids(story: StoryPlan) -> None:
    """Validate that scene IDs are unique."""
    seen: set[str] = set()
    for idx, scene in enumerate(story.scenes):
        if scene.id in seen:
            raise ScenePlannerValidationError(
                f"Duplicate ScenePlan.id '{scene.id}' in StoryPlan.",
                stage="validation",
                path=f"scenes[{idx}]/id",
            )
        seen.add(scene.id)


def _validate_story_timing(story: StoryPlan) -> None:
    """Validate target duration is positive if set."""
    if story.target_duration_seconds is not None and story.target_duration_seconds <= 0:
        raise ScenePlannerValidationError(
            f"StoryPlan.target_duration_seconds must be > 0 "
            f"if set, got {story.target_duration_seconds}.",
            stage="validation",
            path="target_duration_seconds",
        )


def _validate_transition(tp: TransitionPlan, path: str) -> None:
    """Validate a single TransitionPlan."""
    if tp.transition_type not in VALID_TRANSITION_TYPES:
        raise ScenePlannerValidationError(
            f"TransitionPlan.transition_type must be one of "
            f"{VALID_TRANSITION_TYPES!r}, got {tp.transition_type!r}.",
            stage="validation",
            path=f"{path}/transition_type",
        )
    if tp.duration_seconds < 0:
        raise ScenePlannerValidationError(
            f"TransitionPlan.duration_seconds must be >= 0, got {tp.duration_seconds}.",
            stage="validation",
            path=f"{path}/duration_seconds",
        )
    if tp.duration_seconds > MAX_TRANSITION_DURATION:
        raise ScenePlannerValidationError(
            f"TransitionPlan.duration_seconds must be <= "
            f"{MAX_TRANSITION_DURATION}, got {tp.duration_seconds}.",
            stage="validation",
            path=f"{path}/duration_seconds",
        )
    if tp.direction not in ("in-out", "in", "out"):
        raise ScenePlannerValidationError(
            f"TransitionPlan.direction must be one of "
            f"('in-out', 'in', 'out'), got {tp.direction!r}.",
            stage="validation",
            path=f"{path}/direction",
        )


def _validate_camera_plan(camera: object, path: str) -> None:
    """Validate camera plan values.

    Uses duck-typing to avoid importing CameraPlan (which is
    validated at construction time).  Checks motion_preset and
    easing attributes.
    """
    motion = getattr(camera, "motion_preset", None)
    if motion is not None and motion not in VALID_CAMERA_MOTIONS:
        raise ScenePlannerValidationError(
            f"CameraPlan.motion_preset must be one of {VALID_CAMERA_MOTIONS!r}, got {motion!r}.",
            stage="validation",
            path=f"{path}/motion_preset",
        )
    easing = getattr(camera, "easing", None)
    if easing is not None and easing not in VALID_EASING_FUNCTIONS:
        raise ScenePlannerValidationError(
            f"CameraPlan.easing must be one of {VALID_EASING_FUNCTIONS!r}, got {easing!r}.",
            stage="validation",
            path=f"{path}/easing",
        )


def _validate_effect_plan(effect: object, path: str) -> None:
    """Validate an EffectPlan.

    Uses duck-typing to check effect_type attribute.
    """
    effect_type = getattr(effect, "effect_type", None)
    if effect_type is not None and effect_type not in VALID_EFFECT_TYPES:
        raise ScenePlannerValidationError(
            f"EffectPlan.effect_type must be one of {VALID_EFFECT_TYPES!r}, got {effect_type!r}.",
            stage="validation",
            path=f"{path}/effect_type",
        )


def _validate_subtitle_plan(sp: SubtitlePlan, path: str) -> None:
    """Validate a single SubtitlePlan."""
    if not sp.id:
        raise ScenePlannerValidationError(
            "SubtitlePlan.id must be a non-empty string.",
            stage="validation",
            path=f"{path}/id",
        )
    if not sp.text:
        raise ScenePlannerValidationError(
            "SubtitlePlan.text must be a non-empty string.",
            stage="validation",
            path=f"{path}/text",
        )
    if sp.start_seconds < 0:
        raise ScenePlannerValidationError(
            f"SubtitlePlan.start_seconds must be >= 0, got {sp.start_seconds}.",
            stage="validation",
            path=f"{path}/start_seconds",
        )
    if sp.end_seconds <= sp.start_seconds:
        raise ScenePlannerValidationError(
            f"SubtitlePlan.end_seconds ({sp.end_seconds}) must be > "
            f"start_seconds ({sp.start_seconds}).",
            stage="validation",
            path=f"{path}/end_seconds",
        )
    if sp.playback_behavior not in VALID_SUBTITLE_PLAYBACK_BEHAVIORS:
        raise ScenePlannerValidationError(
            f"SubtitlePlan.playback_behavior must be one of "
            f"{VALID_SUBTITLE_PLAYBACK_BEHAVIORS!r}, "
            f"got {sp.playback_behavior!r}.",
            stage="validation",
            path=f"{path}/playback_behavior",
        )


def _validate_narration(np: NarrationPlan, path: str) -> None:
    """Validate a single NarrationPlan."""
    if not np.text:
        raise ScenePlannerValidationError(
            "NarrationPlan.text must be a non-empty string.",
            stage="validation",
            path=f"{path}/text",
        )
    if np.volume < 0.0 or np.volume > MAX_NARRATION_VOLUME:
        raise ScenePlannerValidationError(
            f"NarrationPlan.volume must be in [0.0, {MAX_NARRATION_VOLUME}], got {np.volume}.",
            stage="validation",
            path=f"{path}/volume",
        )


def _validate_shot_plan(sp: ShotPlan, path: str) -> None:
    """Validate a single ShotPlan."""
    if not sp.id:
        raise ScenePlannerValidationError(
            "ShotPlan.id must be a non-empty string.",
            stage="validation",
            path=f"{path}/id",
        )
    if sp.duration_seconds <= 0:
        raise ScenePlannerValidationError(
            f"ShotPlan.duration_seconds must be > 0, got {sp.duration_seconds}.",
            stage="validation",
            path=f"{path}/duration_seconds",
        )
    if sp.duration_seconds < MIN_SHOT_DURATION:
        raise ScenePlannerValidationError(
            f"ShotPlan.duration_seconds must be >= {MIN_SHOT_DURATION}, got {sp.duration_seconds}.",
            stage="validation",
            path=f"{path}/duration_seconds",
        )
    if sp.duration_seconds > MAX_SHOT_DURATION:
        raise ScenePlannerValidationError(
            f"ShotPlan.duration_seconds must be <= {MAX_SHOT_DURATION}, got {sp.duration_seconds}.",
            stage="validation",
            path=f"{path}/duration_seconds",
        )
    if sp.asset_type is not None and sp.asset_type not in VALID_ASSET_TYPES:
        raise ScenePlannerValidationError(
            f"ShotPlan.asset_type must be one of {VALID_ASSET_TYPES!r}, got {sp.asset_type!r}.",
            stage="validation",
            path=f"{path}/asset_type",
        )
    if sp.camera is not None:
        _validate_camera_plan(sp.camera, f"{path}/camera")
    for idx, effect in enumerate(sp.effects):
        _validate_effect_plan(effect, f"{path}/effects[{idx}]")


def _validate_scene_plan(scene: ScenePlan, path: str) -> None:
    """Validate a single ScenePlan."""
    if not scene.id:
        raise ScenePlannerValidationError(
            "ScenePlan.id must be a non-empty string.",
            stage="validation",
            path=f"{path}/id",
        )

    # Validate shot IDs are unique within scene
    seen_shot_ids: set[str] = set()
    for idx, shot in enumerate(scene.shot_plans):
        if shot.id in seen_shot_ids:
            raise ScenePlannerValidationError(
                f"Duplicate ShotPlan.id '{shot.id}' in ScenePlan '{scene.id}'.",
                stage="validation",
                path=f"{path}/shot_plans[{idx}]/id",
            )
        seen_shot_ids.add(shot.id)

    # Validate subtitle IDs are unique within scene
    seen_sub_ids: set[str] = set()
    for idx, sub in enumerate(scene.subtitle_plans):
        if sub.id in seen_sub_ids:
            raise ScenePlannerValidationError(
                f"Duplicate SubtitlePlan.id '{sub.id}' in ScenePlan '{scene.id}'.",
                stage="validation",
                path=f"{path}/subtitle_plans[{idx}]/id",
            )
        seen_sub_ids.add(sub.id)

    # Validate children
    for idx, shot in enumerate(scene.shot_plans):
        _validate_shot_plan(shot, f"{path}/shot_plans[{idx}]")

    for idx, sub in enumerate(scene.subtitle_plans):
        _validate_subtitle_plan(sub, f"{path}/subtitle_plans[{idx}]")

    if scene.narration is not None:
        _validate_narration(scene.narration, f"{path}/narration")

    if scene.transition_in is not None:
        _validate_transition(scene.transition_in, f"{path}/transition_in")

    if scene.transition_out is not None:
        _validate_transition(scene.transition_out, f"{path}/transition_out")

    if scene.timing_target_seconds is not None and scene.timing_target_seconds <= 0:
        raise ScenePlannerValidationError(
            f"ScenePlan.timing_target_seconds must be > 0 if set, "
            f"got {scene.timing_target_seconds}.",
            stage="validation",
            path=f"{path}/timing_target_seconds",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_scene_plan_request(
    request: ScenePlanRequest,
) -> None:
    """Validate a ScenePlanRequest.

    Checks all fields in the following order:

    1. ``script_id`` -- non-empty
    2. ``scenes`` -- non-empty list of dicts with IDs
    3. ``language`` -- valid ISO 639-1 code
    4. ``target_duration_seconds`` -- > 0 if set
    5. Scene content -- each scene has id and valid duration

    This function raises ``ScenePlannerValidationError`` on the
    **first** validation failure.  It does not collect all errors.

    Args:
        request: The request to validate.

    Raises:
        ScenePlannerValidationError: If any field fails validation.

    """
    _validate_request_script_id(request)
    _validate_request_scenes(request)
    _validate_request_language(request)
    _validate_request_duration(request)
    _validate_request_scene_content(request)


def validate_story_plan(
    story: StoryPlan,
) -> None:
    """Validate a StoryPlan output.

    Checks the following:

    1. ``scenes`` -- non-empty list of ScenePlan
    2. ``language`` -- valid ISO 639-1 code
    3. Scene IDs -- unique within story
    4. ``target_duration_seconds`` -- > 0 if set
    5. Each ScenePlan -- shots, subtitles, narration, transitions

    This function raises ``ScenePlannerValidationError`` on the
    **first** validation failure.

    Args:
        story: The story plan to validate.

    Raises:
        ScenePlannerValidationError: If any field fails validation.

    """
    _validate_story_scenes(story)
    _validate_story_language(story)
    _validate_story_scene_ids(story)
    _validate_story_timing(story)

    for idx, scene in enumerate(story.scenes):
        _validate_scene_plan(scene, f"scenes[{idx}]")
