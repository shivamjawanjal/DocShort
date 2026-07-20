"""Deterministic response parser for the Scene Planner.

This module converts a raw LLM response string (JSON) into strongly
typed ``StoryPlan`` models.  The parser is responsible for extracting:

    - Scenes with ordering preserved
    - Shots with timing, camera, effects
    - Narration configuration
    - Subtitle plans
    - Transitions
    - Deterministic IDs

Design:

    - ``SceneResponseParser`` is a stateless class with a single static
      method ``parse()``.
    - The output is 100% deterministic -- identical input always
      produces identical output.
    - No randomness, no timestamps, no UUIDs, no variable ordering.
    - The parser never mutates the input string.
    - No LLM calls, no HTTP requests, no AI SDK imports.

Expected Input Format:

    The parser expects a JSON string with the following structure::

        {
          "title": "...",
          "scenes": [
            {
              "name": "...",
              "narration": { "text": "..." },
              "shot_plans": [
                {
                  "duration_seconds": 5.0,
                  "visual_description": "...",
                  "camera": { "motion_preset": "static" },
                  "effects": []
                }
              ],
              "subtitle_plans": [...],
              "transition_in": {...},
              "transition_out": {...}
            }
          ]
        }

Public API:

    - ``SceneResponseParser.parse()`` -- parse a response into StoryPlan
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from docshort.planner.exceptions import (
    ScenePlannerInternalError,
    ScenePlannerValidationError,
)
from docshort.planner.models import (
    CameraPlan,
    EffectPlan,
    NarrationPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MIN_SCENES: int = 1
"""Minimum number of scenes required."""

_MAX_SCENES: int = 50
"""Maximum number of scenes allowed."""

_DEFAULT_SHOT_DURATION: float = 5.0
"""Default shot duration when not specified."""

_DEFAULT_CAMERA_MOTION: str = "static"
"""Default camera motion preset."""

_DEFAULT_TRANSITION_TYPE: str = "crossfade"
"""Default transition type."""

_DEFAULT_EASING: str = "linear"
"""Default easing function."""

_DEFAULT_SUBTITLE_STYLE: str = "default"
"""Default subtitle style."""

_DEFAULT_SUBTITLE_PLAYBACK: str = "pop-on"
"""Default subtitle playback behavior."""

_DEFAULT_NARRATION_VOLUME: float = 1.0
"""Default narration volume."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deterministic_id(content: str) -> str:
    """Generate a deterministic UUID v5 from content.

    Uses SHA-256 hashing with UUID v5 (namespace-based) to produce
    a deterministic ID that is always the same for the same input.

    Args:
        content: The string content to hash.

    Returns:
        A 36-character UUID string.

    """
    h = hashlib.sha256(content.encode("utf-8")).digest()
    return str(uuid.UUID(bytes=h[:16], version=5))


# ---------------------------------------------------------------------------
# SceneResponseParser
# ---------------------------------------------------------------------------


class SceneResponseParser:
    """Stateless, deterministic response parser for scene planning.

    Converts a raw LLM response string (JSON) into a ``StoryPlan``
    object.  The output is 100% deterministic -- identical input always
    produces identical output.

    This class has:

        - No constructor parameters
        - No instance state
        - No configuration

    Usage::

        story = SceneResponseParser.parse(response_text)

    """

    @staticmethod
    def parse(response: str) -> StoryPlan:
        """Parse an LLM response into a StoryPlan.

        The parser extracts scenes, shots, camera motions, effects,
        transitions, narration, and subtitles from the JSON response.
        Scene ordering is preserved.

        This method never mutates *response*.

        Args:
            response: Raw JSON string returned from an AI provider.

        Returns:
            A ``StoryPlan`` object containing the parsed content.

        Raises:
            ScenePlannerValidationError: If *response* is ``None``,
                empty, whitespace-only, invalid JSON, or missing
                required fields.
            ScenePlannerInternalError: If an unexpected error occurs
                during parsing.

        """
        _validate_response_type(response)
        _validate_response_content(response)
        try:
            return _parse_response(response)
        except ScenePlannerValidationError:
            raise
        except ScenePlannerInternalError:
            raise
        except Exception as exc:
            error = ScenePlannerInternalError(
                f"Unexpected error during response parsing: {exc}",
                stage="response_parse",
            )
            error.__cause__ = exc
            raise error from exc


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _validate_response_type(response: Any) -> None:
    """Validate that *response* is a string.

    Raises:
        ScenePlannerValidationError: If *response* is ``None`` or
            not a string.

    """
    if response is None:
        raise ScenePlannerValidationError(
            "SceneResponseParser.parse() requires a string, got None.",
            stage="response_parse",
            path="response",
        )
    if not isinstance(response, str):
        type_name = type(response).__name__
        raise ScenePlannerValidationError(
            f"SceneResponseParser.parse() requires a string, got {type_name}.",
            stage="response_parse",
            path="response",
        )


def _validate_response_content(response: str) -> None:
    """Validate that *response* is not empty or whitespace-only.

    Raises:
        ScenePlannerValidationError: If *response* is empty or
            whitespace-only.

    """
    if not response.strip():
        raise ScenePlannerValidationError(
            "SceneResponseParser.parse() requires a non-empty string.",
            stage="response_parse",
            path="response",
        )


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _parse_response(response: str) -> StoryPlan:
    """Parse the response string into a StoryPlan.

    Args:
        response: A non-empty response string containing JSON.

    Returns:
        A ``StoryPlan`` object with parsed content.

    Raises:
        ScenePlannerValidationError: On invalid JSON or missing fields.

    """
    data = _parse_json(response)
    _validate_top_level(data)

    scenes_data: list[dict[str, Any]] = data.get("scenes", [])
    title: str = str(data.get("title", ""))

    scenes = _parse_scenes(scenes_data)

    return StoryPlan(
        scenes=scenes,
        title=title,
        metadata=_build_metadata(response, len(scenes)),
    )


def _parse_json(response: str) -> dict[str, Any]:
    """Parse JSON from the response string.

    Strips leading/trailing whitespace and attempts JSON parsing.

    Args:
        response: The response string.

    Returns:
        Parsed JSON as a dict.

    Raises:
        ScenePlannerValidationError: On invalid JSON.

    """
    stripped = response.strip()
    try:
        result = json.loads(stripped)
    except json.JSONDecodeError as exc:
        error = ScenePlannerValidationError(
            f"Response is not valid JSON: {exc.msg}",
            stage="response_parse",
            path="response",
        )
        error.__cause__ = exc
        raise error from exc

    if not isinstance(result, dict):
        raise ScenePlannerValidationError(
            f"Response JSON must be an object, got {type(result).__name__}.",
            stage="response_parse",
            path="response",
        )

    return result


def _validate_top_level(data: dict[str, Any]) -> None:
    """Validate top-level JSON structure.

    Args:
        data: The parsed JSON data.

    Raises:
        ScenePlannerValidationError: On missing required fields.

    """
    if "scenes" not in data:
        raise ScenePlannerValidationError(
            "Response JSON must contain a 'scenes' key.",
            stage="response_parse",
            path="scenes",
        )

    scenes = data["scenes"]
    if not isinstance(scenes, list):
        raise ScenePlannerValidationError(
            f"'scenes' must be an array, got {type(scenes).__name__}.",
            stage="response_parse",
            path="scenes",
        )

    if len(scenes) == 0:
        raise ScenePlannerValidationError(
            "Response JSON 'scenes' array must contain at least one scene.",
            stage="response_parse",
            path="scenes",
        )

    if len(scenes) > _MAX_SCENES:
        raise ScenePlannerValidationError(
            f"Response JSON 'scenes' array has {len(scenes)} scenes, maximum is {_MAX_SCENES}.",
            stage="response_parse",
            path="scenes",
        )


def _parse_scenes(scenes_data: list[dict[str, Any]]) -> list[ScenePlan]:
    """Parse a list of scene dicts into ScenePlan objects.

    Args:
        scenes_data: List of scene dictionaries from the JSON.

    Returns:
        An ordered list of ``ScenePlan`` objects.

    Raises:
        ScenePlannerValidationError: On missing or invalid scene data.

    """
    scenes: list[ScenePlan] = []

    for idx, scene_data in enumerate(scenes_data):
        path = f"scenes[{idx}]"

        if not isinstance(scene_data, dict):
            raise ScenePlannerValidationError(
                f"Scene at index {idx} must be an object, got {type(scene_data).__name__}.",
                stage="response_parse",
                path=path,
            )

        scene = _parse_single_scene(scene_data, idx, path)
        scenes.append(scene)

    _validate_no_duplicate_scene_ids(scenes)

    return scenes


def _parse_single_scene(
    scene_data: dict[str, Any],
    index: int,
    path: str,
) -> ScenePlan:
    """Parse a single scene dict into a ScenePlan.

    Args:
        scene_data: The scene dictionary from JSON.
        index: The scene index (0-based).
        path: The validation path for error reporting.

    Returns:
        A ``ScenePlan`` object.

    Raises:
        ScenePlannerValidationError: On missing or invalid fields.

    """
    name = str(scene_data.get("name", f"Scene {index + 1}"))
    timing = scene_data.get("timing_target_seconds")
    narration_data = scene_data.get("narration")
    shot_plans_data = scene_data.get("shot_plans", scene_data.get("shots", []))
    subtitle_plans_data = scene_data.get("subtitle_plans", [])
    transition_in_data = scene_data.get("transition_in")
    transition_out_data = scene_data.get("transition_out")

    # Validate timing if present
    if timing is not None:
        timing_float = _safe_float(timing, f"{path}/timing_target_seconds")
        if timing_float <= 0:
            raise ScenePlannerValidationError(
                f"Scene timing_target_seconds must be > 0, got {timing_float}.",
                stage="response_parse",
                path=f"{path}/timing_target_seconds",
            )
    else:
        timing_float = None

    # Parse narration
    narration = _parse_narration(narration_data, f"{path}/narration") if narration_data else None

    # Parse shots
    shot_plans = _parse_shots(shot_plans_data, f"{path}/shot_plans")

    # Parse subtitles
    subtitle_plans = _parse_subtitles(subtitle_plans_data, f"{path}/subtitle_plans")

    # Parse transitions
    transition_in = (
        _parse_transition(transition_in_data, f"{path}/transition_in")
        if transition_in_data
        else None
    )
    transition_out = (
        _parse_transition(transition_out_data, f"{path}/transition_out")
        if transition_out_data
        else None
    )

    # Generate deterministic scene ID from name + index
    scene_id = _deterministic_id(f"scene-{index}-{name}")

    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shot_plans,
        narration=narration,
        subtitle_plans=subtitle_plans,
        transition_in=transition_in,
        transition_out=transition_out,
        timing_target_seconds=timing_float,
    )


def _parse_shots(
    shots_data: list[dict[str, Any]],
    path: str,
) -> list[ShotPlan]:
    """Parse a list of shot dicts into ShotPlan objects.

    Args:
        shots_data: List of shot dictionaries from JSON.
        path: The validation path for error reporting.

    Returns:
        An ordered list of ``ShotPlan`` objects.

    Raises:
        ScenePlannerValidationError: On missing or invalid fields.

    """
    if not isinstance(shots_data, list):
        raise ScenePlannerValidationError(
            f"'{path}' must be an array, got {type(shots_data).__name__}.",
            stage="response_parse",
            path=path,
        )

    shots: list[ShotPlan] = []

    for idx, shot_data in enumerate(shots_data):
        shot_path = f"{path}[{idx}]"

        if not isinstance(shot_data, dict):
            raise ScenePlannerValidationError(
                f"Shot at index {idx} must be an object, got {type(shot_data).__name__}.",
                stage="response_parse",
                path=shot_path,
            )

        shot = _parse_single_shot(shot_data, idx, shot_path)
        shots.append(shot)

    return shots


def _parse_single_shot(
    shot_data: dict[str, Any],
    index: int,
    path: str,
) -> ShotPlan:
    """Parse a single shot dict into a ShotPlan.

    Args:
        shot_data: The shot dictionary from JSON.
        index: The shot index (0-based).
        path: The validation path for error reporting.

    Returns:
        A ``ShotPlan`` object.

    Raises:
        ScenePlannerValidationError: On missing or invalid fields.

    """
    # Duration (required)
    duration = _safe_float(
        shot_data.get("duration", shot_data.get("duration_seconds", _DEFAULT_SHOT_DURATION)),
        f"{path}/duration_seconds",
    )
    if duration <= 0:
        raise ScenePlannerValidationError(
            f"Shot duration_seconds must be > 0, got {duration}.",
            stage="response_parse",
            path=f"{path}/duration_seconds",
        )

    # Visual description (required-ish, defaults to empty)
    visual = str(
        shot_data.get(
            "visual_description",
            shot_data.get("description", ""),
        )
    )

    # Asset hint (optional)
    asset_hint_raw = shot_data.get("asset_hint")
    asset_hint: str | None = str(asset_hint_raw) if asset_hint_raw else None

    # Camera
    camera = _parse_camera(shot_data.get("camera"), f"{path}/camera")

    # Effects
    effects = _parse_effects(shot_data.get("effects", []), f"{path}/effects")

    # Generate deterministic shot ID
    shot_id = _deterministic_id(f"shot-{index}-{visual[:50]}")

    return ShotPlan(
        id=shot_id,
        duration_seconds=duration,
        visual_description=visual,
        asset_hint=asset_hint,
        camera=camera,
        effects=effects,
    )


def _parse_camera(
    camera_data: dict[str, Any] | None,
    path: str,
) -> CameraPlan | None:
    """Parse camera data into a CameraPlan.

    Args:
        camera_data: The camera dictionary from JSON, or None.
        path: The validation path for error reporting.

    Returns:
        A ``CameraPlan`` object, or ``None`` if no camera data.

    """
    if camera_data is None:
        return None

    if not isinstance(camera_data, dict):
        raise ScenePlannerValidationError(
            f"Camera must be an object, got {type(camera_data).__name__}.",
            stage="response_parse",
            path=path,
        )

    motion_preset = str(camera_data.get("motion_preset", _DEFAULT_CAMERA_MOTION))
    easing = str(camera_data.get("easing", _DEFAULT_EASING))
    zoom_start = _safe_float(camera_data.get("zoom_start", 1.0), f"{path}/zoom_start")
    zoom_end = _safe_float(camera_data.get("zoom_end", 1.0), f"{path}/zoom_end")
    pan_start_x = _safe_float(camera_data.get("pan_start_x", 0.5), f"{path}/pan_start_x")
    pan_start_y = _safe_float(camera_data.get("pan_start_y", 0.5), f"{path}/pan_start_y")
    pan_end_x = _safe_float(camera_data.get("pan_end_x", 0.5), f"{path}/pan_end_x")
    pan_end_y = _safe_float(camera_data.get("pan_end_y", 0.5), f"{path}/pan_end_y")

    try:
        return CameraPlan(
            motion_preset=motion_preset,
            easing=easing,
            zoom_start=zoom_start,
            zoom_end=zoom_end,
            pan_start_x=pan_start_x,
            pan_start_y=pan_start_y,
            pan_end_x=pan_end_x,
            pan_end_y=pan_end_y,
        )
    except ValueError as exc:
        raise ScenePlannerValidationError(
            f"Invalid camera parameters: {exc}",
            stage="response_parse",
            path=path,
        ) from exc


def _parse_effects(
    effects_data: list[dict[str, Any]],
    path: str,
) -> list[EffectPlan]:
    """Parse a list of effect dicts into EffectPlan objects.

    Args:
        effects_data: List of effect dictionaries from JSON.
        path: The validation path for error reporting.

    Returns:
        An ordered list of ``EffectPlan`` objects.

    Raises:
        ScenePlannerValidationError: On invalid effect data.

    """
    if not isinstance(effects_data, list):
        raise ScenePlannerValidationError(
            f"'{path}' must be an array, got {type(effects_data).__name__}.",
            stage="response_parse",
            path=path,
        )

    effects: list[EffectPlan] = []

    for idx, effect_data in enumerate(effects_data):
        effect_path = f"{path}[{idx}]"

        if not isinstance(effect_data, dict):
            raise ScenePlannerValidationError(
                f"Effect at index {idx} must be an object, got {type(effect_data).__name__}.",
                stage="response_parse",
                path=effect_path,
            )

        effect_type = str(effect_data.get("effect_type", ""))
        if not effect_type:
            raise ScenePlannerValidationError(
                f"Effect at index {idx} must have an 'effect_type'.",
                stage="response_parse",
                path=f"{effect_path}/effect_type",
            )

        intensity = _safe_float(
            effect_data.get("intensity", 1.0),
            f"{effect_path}/intensity",
        )
        parameters = effect_data.get("parameters", {})

        try:
            effect = EffectPlan(
                effect_type=effect_type,
                intensity=intensity,
                parameters=parameters if isinstance(parameters, dict) else {},
            )
        except ValueError as exc:
            raise ScenePlannerValidationError(
                f"Invalid effect parameters: {exc}",
                stage="response_parse",
                path=effect_path,
            ) from exc

        effects.append(effect)

    return effects


def _parse_narration(
    narration_data: dict[str, Any],
    path: str,
) -> NarrationPlan:
    """Parse narration data into a NarrationPlan.

    Args:
        narration_data: The narration dictionary from JSON.
        path: The validation path for error reporting.

    Returns:
        A ``NarrationPlan`` object.

    Raises:
        ScenePlannerValidationError: On missing or invalid fields.

    """
    if not isinstance(narration_data, dict):
        raise ScenePlannerValidationError(
            f"Narration must be an object, got {type(narration_data).__name__}.",
            stage="response_parse",
            path=path,
        )

    text = str(narration_data.get("text", ""))
    if not text:
        raise ScenePlannerValidationError(
            "Narration text must be a non-empty string.",
            stage="response_parse",
            path=f"{path}/text",
        )

    voice_id_raw = narration_data.get("voice_id")
    voice_id: str | None = str(voice_id_raw) if voice_id_raw else None

    volume = _safe_float(
        narration_data.get("volume", _DEFAULT_NARRATION_VOLUME),
        f"{path}/volume",
    )

    try:
        return NarrationPlan(
            text=text,
            voice_id=voice_id,
            volume=volume,
        )
    except ValueError as exc:
        raise ScenePlannerValidationError(
            f"Invalid narration parameters: {exc}",
            stage="response_parse",
            path=path,
        ) from exc


def _parse_subtitles(
    subtitles_data: list[dict[str, Any]],
    path: str,
) -> list[SubtitlePlan]:
    """Parse a list of subtitle dicts into SubtitlePlan objects.

    Args:
        subtitles_data: List of subtitle dictionaries from JSON.
        path: The validation path for error reporting.

    Returns:
        An ordered list of ``SubtitlePlan`` objects.

    Raises:
        ScenePlannerValidationError: On missing or invalid fields.

    """
    if not isinstance(subtitles_data, list):
        raise ScenePlannerValidationError(
            f"'{path}' must be an array, got {type(subtitles_data).__name__}.",
            stage="response_parse",
            path=path,
        )

    subtitles: list[SubtitlePlan] = []

    for idx, sub_data in enumerate(subtitles_data):
        sub_path = f"{path}[{idx}]"

        if not isinstance(sub_data, dict):
            raise ScenePlannerValidationError(
                f"Subtitle at index {idx} must be an object, got {type(sub_data).__name__}.",
                stage="response_parse",
                path=sub_path,
            )

        text = str(sub_data.get("text", ""))
        if not text:
            raise ScenePlannerValidationError(
                f"Subtitle text at index {idx} must be a non-empty string.",
                stage="response_parse",
                path=f"{sub_path}/text",
            )

        start = _safe_float(sub_data.get("start_seconds", 0.0), f"{sub_path}/start_seconds")
        end = _safe_float(sub_data.get("end_seconds", 1.0), f"{sub_path}/end_seconds")
        style = str(sub_data.get("style", _DEFAULT_SUBTITLE_STYLE))
        playback = str(sub_data.get("playback_behavior", _DEFAULT_SUBTITLE_PLAYBACK))

        # Generate deterministic subtitle ID
        sub_id = _deterministic_id(f"subtitle-{idx}-{text[:30]}")

        try:
            subtitle = SubtitlePlan(
                id=sub_id,
                text=text,
                start_seconds=start,
                end_seconds=end,
                style=style,
                playback_behavior=playback,
            )
        except ValueError as exc:
            raise ScenePlannerValidationError(
                f"Invalid subtitle parameters: {exc}",
                stage="response_parse",
                path=sub_path,
            ) from exc

        subtitles.append(subtitle)

    return subtitles


def _parse_transition(
    transition_data: dict[str, Any],
    path: str,
) -> TransitionPlan:
    """Parse transition data into a TransitionPlan.

    Args:
        transition_data: The transition dictionary from JSON.
        path: The validation path for error reporting.

    Returns:
        A ``TransitionPlan`` object.

    Raises:
        ScenePlannerValidationError: On missing or invalid fields.

    """
    if not isinstance(transition_data, dict):
        raise ScenePlannerValidationError(
            f"Transition must be an object, got {type(transition_data).__name__}.",
            stage="response_parse",
            path=path,
        )

    transition_type = str(transition_data.get("transition_type", _DEFAULT_TRANSITION_TYPE))
    duration = _safe_float(
        transition_data.get("duration_seconds", 0.5),
        f"{path}/duration_seconds",
    )
    direction = str(transition_data.get("direction", "in-out"))
    parameters = transition_data.get("parameters")

    try:
        return TransitionPlan(
            transition_type=transition_type,
            duration_seconds=duration,
            direction=direction,
            parameters=parameters if isinstance(parameters, dict) else None,
        )
    except ValueError as exc:
        raise ScenePlannerValidationError(
            f"Invalid transition parameters: {exc}",
            stage="response_parse",
            path=path,
        ) from exc


def _validate_no_duplicate_scene_ids(scenes: list[ScenePlan]) -> None:
    """Validate that scene IDs are unique.

    Args:
        scenes: The list of parsed scenes.

    Raises:
        ScenePlannerValidationError: On duplicate scene IDs.

    """
    seen: set[str] = set()
    for idx, scene in enumerate(scenes):
        if scene.id in seen:
            raise ScenePlannerValidationError(
                f"Duplicate scene ID '{scene.id}' at index {idx}.",
                stage="response_parse",
                path=f"scenes[{idx}]/id",
            )
        seen.add(scene.id)


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _safe_float(value: Any, path: str) -> float:
    """Safely convert a value to float.

    Args:
        value: The value to convert.
        path: The validation path for error reporting.

    Returns:
        The float value.

    Raises:
        ScenePlannerValidationError: If the value cannot be
            converted to a float.

    """
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError as exc:
            raise ScenePlannerValidationError(
                f"Cannot convert {value!r} to a number at '{path}'.",
                stage="response_parse",
                path=path,
            ) from exc
    raise ScenePlannerValidationError(
        f"Expected a number at '{path}', got {type(value).__name__}.",
        stage="response_parse",
        path=path,
    )


def _build_metadata(response: str, scene_count: int) -> dict[str, Any]:
    """Build metadata dict from the response.

    Args:
        response: The original response string.
        scene_count: The number of parsed scenes.

    Returns:
        A metadata dictionary.

    """
    return {
        "response_length": len(response),
        "scene_count": scene_count,
    }
