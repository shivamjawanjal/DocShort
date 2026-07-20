"""Deterministic prompt builder for the Scene Planner.

This module converts a validated ``ScenePlanRequest`` into a
deterministic text prompt that can be sent to an AI provider.

Design:

    - ``ScenePromptBuilder`` is a stateless class with a single static
      method ``build()``.
    - The output is 100% deterministic -- identical input always
      produces identical output.
    - No randomness, no timestamps, no UUIDs, no variable ordering.
    - The builder never mutates the input request or its metadata.
    - No LLM calls, no HTTP requests, no AI SDK imports.

Prompt Structure:

    1. System role -- establishes the AI's expertise
    2. Planning objective -- the generation goal
    3. Scene planning instructions -- detailed planning steps
    4. Story constraints -- structural constraints
    5. Timing requirements -- duration and pacing rules
    6. Camera guidance -- camera motion specifications
    7. Subtitle guidance -- subtitle and caption rules
    8. Transition guidance -- transition specifications
    9. Output JSON schema -- expected output format
    10. Original script -- the scenes from the request

Public API:

    - ``ScenePromptBuilder.build()`` -- build a prompt from a request
"""

from __future__ import annotations

import copy
import json
import textwrap
from typing import Any

from docshort.planner.exceptions import (
    ScenePlannerValidationError,
)
from docshort.planner.models import (
    VALID_CAMERA_MOTIONS as _VALID_CAMERA_MOTIONS,
)
from docshort.planner.models import (
    VALID_EASING_FUNCTIONS as _VALID_EASING_FUNCTIONS,
)
from docshort.planner.models import (
    VALID_TRANSITION_TYPES as _VALID_TRANSITION_TYPES,
)
from docshort.planner.models import (
    ScenePlanRequest,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SYSTEM_ROLE: str = (
    "You are an expert documentary scene planner with deep experience "
    "in creating detailed visual plans for film and television "
    "production. You understand camera movements, visual effects, "
    "transitions, timing, and narrative pacing."
)
"""The system role preamble for every generated prompt."""

_PLANNING_OBJECTIVE: str = (
    "Divide the provided documentary script scenes into detailed "
    "visual shots with precise timing, camera motions, effects, "
    "transitions, and narration configuration."
)
"""The planning objective section."""

_PLANNING_INSTRUCTIONS_HEADER: str = "Scene Planning Instructions"
"""Header for the planning instructions section."""

_STORY_CONSTRAINTS_HEADER: str = "Story Constraints"
"""Header for the story constraints section."""

_TIMING_REQUIREMENTS_HEADER: str = "Timing Requirements"
"""Header for the timing requirements section."""

_CAMERA_GUIDANCE_HEADER: str = "Camera Guidance"
"""Header for the camera guidance section."""

_SUBTITLE_GUIDANCE_HEADER: str = "Subtitle Guidance"
"""Header for the subtitle guidance section."""

_TRANSITION_GUIDANCE_HEADER: str = "Transition Guidance"
"""Header for the transition guidance section."""

_OUTPUT_SCHEMA_HEADER: str = "Output JSON Schema"
"""Header for the output schema section."""

_ORIGINAL_SCRIPT_HEADER: str = "Original Script"
"""Header for the original script section."""

_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "ru": "Russian",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "ar": "Arabic",
    "hi": "Hindi",
    "nl": "Dutch",
    "sv": "Swedish",
    "no": "Norwegian",
    "da": "Danish",
    "fi": "Finnish",
    "pl": "Polish",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "cs": "Czech",
    "ro": "Romanian",
    "hu": "Hungarian",
    "el": "Greek",
    "he": "Hebrew",
    "th": "Thai",
    "vi": "Vietnamese",
    "id": "Indonesian",
    "ms": "Malay",
    "tl": "Filipino",
}
"""Mapping of ISO 639-1 codes to human-readable language names."""

_OUTPUT_JSON_SCHEMA: dict[str, Any] = {
    "title": "<string: optional story title>",
    "scenes": [
        {
            "name": "<string: scene name>",
            "narration": {
                "text": "<string: narration text>",
                "voice_id": "<string or null: optional voice identifier>",
                "volume": "<float: 0.0-2.0>",
            },
            "shot_plans": [
                {
                    "duration_seconds": "<float: > 0>",
                    "visual_description": "<string: what the viewer sees>",
                    "asset_hint": "<string or null: search keywords>",
                    "camera": {
                        "motion_preset": "<string: one of VALID_CAMERA_MOTIONS>",
                        "easing": "<string: one of VALID_EASING_FUNCTIONS>",
                        "zoom_start": "<float: > 0>",
                        "zoom_end": "<float: > 0>",
                    },
                    "effects": [
                        {
                            "effect_type": "<string: one of VALID_EFFECT_TYPES>",
                            "intensity": "<float: 0.0-2.0>",
                        }
                    ],
                }
            ],
            "subtitle_plans": [
                {
                    "text": "<string: subtitle text>",
                    "start_seconds": "<float: >= 0>",
                    "end_seconds": "<float: > start_seconds>",
                    "style": "<string: subtitle style>",
                    "playback_behavior": "<string: pop-on|karaoke|typewriter|fade-in-out>",
                }
            ],
            "transition_in": {
                "transition_type": "<string: one of VALID_TRANSITION_TYPES>",
                "duration_seconds": "<float: >= 0>",
                "direction": "<string: in-out|in|out>",
            },
            "transition_out": {
                "transition_type": "<string: one of VALID_TRANSITION_TYPES>",
                "duration_seconds": "<float: >= 0>",
                "direction": "<string: in-out|in|out>",
            },
            "timing_target_seconds": "<float or null: target duration>",
        }
    ],
}
"""The expected output JSON schema."""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _format_duration(seconds: float) -> str:
    """Format a duration in seconds into a human-readable string.

    Examples:
        - 30.0    -> "30 seconds"
        - 60.0    -> "1 minute"
        - 90.0    -> "1 minute 30 seconds"
        - 120.0   -> "2 minutes"

    Args:
        seconds: Duration in seconds.  Must be >= 0.

    Returns:
        A human-readable duration string.

    """
    total = int(seconds)
    hours = total // 3600
    remainder = total % 3600
    minutes = remainder // 60
    secs = remainder % 60

    parts: list[str] = []
    if hours > 0:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes > 0:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    if secs > 0:
        parts.append(f"{secs} second{'s' if secs != 1 else ''}")

    return " ".join(parts) if parts else "0 seconds"


def _language_name(code: str) -> str:
    """Convert an ISO 639-1 code to a human-readable name.

    Args:
        code: A 2-letter ISO 639-1 language code.

    Returns:
        The human-readable language name, or the code itself if unknown.

    """
    return _LANGUAGE_NAMES.get(code, code)


def _format_section(header: str, body: str) -> str:
    """Format a section with header and body text.

    The header is on its own line.  The body is wrapped to 80
    characters and indented by 2 spaces.

    Args:
        header: Section header text.
        body:   Section body text.

    Returns:
        A formatted section string.

    """
    wrapped = textwrap.fill(
        body,
        width=80,
        initial_indent="  ",
        subsequent_indent="  ",
    )
    return f"{header}:\n{wrapped}"


def _format_list(items: tuple[str, ...]) -> str:
    """Format a tuple of strings as a comma-separated list.

    Args:
        items: Tuple of string values.

    Returns:
        A comma-separated string.

    """
    return ", ".join(items)


def _format_scenes_as_json(scenes: list[dict[str, Any]]) -> str:
    """Format request scenes as indented JSON for the prompt.

    Args:
        scenes: The scene dicts from the request.

    Returns:
        A JSON string with 2-space indentation.

    """
    return json.dumps(scenes, indent=2, ensure_ascii=False)


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a deep copy of *metadata*, or ``None``.

    Ensures the builder never shares mutable references with the
    caller.

    """
    if metadata is None:
        return None
    return copy.deepcopy(metadata)


# ---------------------------------------------------------------------------
# ScenePromptBuilder
# ---------------------------------------------------------------------------


class ScenePromptBuilder:
    """Stateless, deterministic prompt builder for scene planning.

    Converts a ``ScenePlanRequest`` into a text prompt suitable for
    an AI scene-planning provider.  The output is 100% deterministic
    -- identical input always produces identical output.

    This class has:

        - No constructor parameters
        - No instance state
        - No configuration

    Usage::

        prompt = ScenePromptBuilder.build(request)

    """

    @staticmethod
    def build(request: ScenePlanRequest) -> str:
        """Build a deterministic prompt from a request.

        The prompt is assembled from ten sections in a fixed order:

        1. System role -- establishes AI expertise
        2. Planning objective -- the generation goal
        3. Scene planning instructions -- detailed planning steps
        4. Story constraints -- structural constraints
        5. Timing requirements -- duration and pacing rules
        6. Camera guidance -- camera motion specifications
        7. Subtitle guidance -- subtitle and caption rules
        8. Transition guidance -- transition specifications
        9. Output JSON schema -- expected output format
        10. Original script -- the scenes from the request

        This method never mutates *request* or its metadata.

        Args:
            request: A validated ``ScenePlanRequest``.

        Returns:
            A deterministic prompt string.

        Raises:
            ScenePlannerValidationError: If *request* is ``None``
                or not a ``ScenePlanRequest``.

        """
        _validate_request_type(request)
        return _build_prompt(request)


# ---------------------------------------------------------------------------
# Internal builders
# ---------------------------------------------------------------------------


def _validate_request_type(request: Any) -> None:
    """Validate that *request* is a ``ScenePlanRequest``.

    Raises:
        ScenePlannerValidationError: If *request* is ``None`` or
            not a ``ScenePlanRequest``.

    """
    if request is None:
        raise ScenePlannerValidationError(
            "ScenePromptBuilder.build() requires a ScenePlanRequest, got None.",
            stage="prompt_build",
            path="request",
        )
    if not isinstance(request, ScenePlanRequest):
        type_name = type(request).__name__
        raise ScenePlannerValidationError(
            f"ScenePromptBuilder.build() requires a ScenePlanRequest, got {type_name}.",
            stage="prompt_build",
            path="request",
        )


def _build_prompt(request: ScenePlanRequest) -> str:
    """Assemble the full prompt from all sections.

    Sections are assembled in a deterministic order with consistent
    formatting.

    Args:
        request: A validated ``ScenePlanRequest``.

    Returns:
        The assembled prompt string.

    """
    sections: list[str] = []

    # 1. System role
    sections.append(_SYSTEM_ROLE)

    # 2. Planning objective
    sections.append(_PLANNING_OBJECTIVE)

    # 3. Scene planning instructions
    sections.append(_build_planning_instructions_section(request))

    # 4. Story constraints
    sections.append(_build_story_constraints_section(request))

    # 5. Timing requirements
    sections.append(_build_timing_requirements_section(request))

    # 6. Camera guidance
    sections.append(_build_camera_guidance_section())

    # 7. Subtitle guidance
    sections.append(_build_subtitle_guidance_section())

    # 8. Transition guidance
    sections.append(_build_transition_guidance_section())

    # 9. Output JSON schema
    sections.append(_build_output_schema_section())

    # 10. Original script
    sections.append(_build_original_script_section(request))

    return "\n\n".join(sections)


def _build_planning_instructions_section(
    request: ScenePlanRequest,
) -> str:
    """Build the scene planning instructions section.

    Args:
        request: The validated request.

    Returns:
        A formatted planning instructions string.

    """
    lang_display = _language_name(request.language)
    scene_count = len(request.scenes)

    instructions: list[str] = [
        f"Analyze {scene_count} script scene(s) and divide each into detailed visual shots.",
        "Each scene must contain one or more shots with precise timing.",
        "Every shot must include a visual description of what the viewer sees.",
        "Assign camera motions to each shot based on the visual content.",
        "Include narration configuration for each scene.",
        "Plan transitions between consecutive scenes.",
        f"Use {lang_display} ({request.language}) for all text content.",
        f"Apply a {request.tone} tone throughout the planning.",
        "Output valid JSON matching the provided schema exactly.",
    ]

    body = " ".join(f"({chr(97 + i)}) {inst}" for i, inst in enumerate(instructions))
    return _format_section(_PLANNING_INSTRUCTIONS_HEADER, body)


def _build_story_constraints_section(_request: ScenePlanRequest) -> str:
    """Build the story constraints section.

    Args:
        _request: The validated request (unused, reserved for future use).

    Returns:
        A formatted story constraints string.

    """
    constraints: list[str] = [
        "Preserve the narrative order of all scenes from the original script.",
        "Each scene must have a unique, descriptive name.",
        "Each shot must have a positive duration in seconds.",
        "Do not merge or split the original scenes -- plan shots within each scene.",
        "Maintain narrative coherence across all scenes and shots.",
        "All timing values must be positive numbers.",
    ]

    body = " ".join(f"({chr(97 + i)}) {c}" for i, c in enumerate(constraints))
    return _format_section(_STORY_CONSTRAINTS_HEADER, body)


def _build_timing_requirements_section(request: ScenePlanRequest) -> str:
    """Build the timing requirements section.

    Args:
        request: The validated request.

    Returns:
        A formatted timing requirements string.

    """
    if request.target_duration_seconds is not None:
        duration_display = _format_duration(request.target_duration_seconds)
        timing_text = (
            f"The total duration across all scenes should be approximately "
            f"{duration_display} ({request.target_duration_seconds} seconds)."
        )
    else:
        timing_text = (
            "No specific total duration is required.  Plan shots with "
            "appropriate durations for the content."
        )

    requirements: list[str] = [
        timing_text,
        "Each shot duration must be greater than 0 seconds.",
        "Scene timing targets, if set, must be greater than 0.",
        "Balance shot durations to maintain viewer engagement.",
        "Longer shots suit contemplative moments; shorter shots suit dynamic sequences.",
    ]

    body = " ".join(f"({chr(97 + i)}) {r}" for i, r in enumerate(requirements))
    return _format_section(_TIMING_REQUIREMENTS_HEADER, body)


def _build_camera_guidance_section() -> str:
    """Build the camera guidance section.

    Returns:
        A formatted camera guidance string.

    """
    guidance: list[str] = [
        "Assign a camera motion preset to each shot from the following options:",
        f"  Valid presets: {_format_list(_VALID_CAMERA_MOTIONS)}.",
        "Use 'static' for shots that require no camera movement.",
        "Use 'ken-burns-*' presets for slow, documentary-style movement on still images.",
        "Use 'pan-*' for horizontal or vertical scanning across a wide scene.",
        "Use 'zoom-in' or 'zoom-out' for emphasis or reveal.",
        "Specify easing for smooth acceleration/deceleration.",
        f"  Valid easing functions: {_format_list(_VALID_EASING_FUNCTIONS)}.",
        "Include zoom_start and zoom_end values > 0 for zoom-based motions.",
    ]

    body = " ".join(f"({chr(97 + i)}) {g}" for i, g in enumerate(guidance))
    return _format_section(_CAMERA_GUIDANCE_HEADER, body)


def _build_subtitle_guidance_section() -> str:
    """Build the subtitle guidance section.

    Returns:
        A formatted subtitle guidance string.

    """
    guidance: list[str] = [
        "Include subtitle plans for narration text in each scene.",
        "Each subtitle segment must have start and end times in seconds.",
        "end_seconds must be greater than start_seconds.",
        "Use 'pop-on' for standard subtitle appearance.",
        "Use 'karaoke' for word-by-word highlighting.",
        "Use 'typewriter' for text that types out progressively.",
        "Use 'fade-in-out' for smooth subtitle transitions.",
        "Subtitle text should match or closely paraphrase the narration.",
    ]

    body = " ".join(f"({chr(97 + i)}) {g}" for i, g in enumerate(guidance))
    return _format_section(_SUBTITLE_GUIDANCE_HEADER, body)


def _build_transition_guidance_section() -> str:
    """Build the transition guidance section.

    Returns:
        A formatted transition guidance string.

    """
    guidance: list[str] = [
        "Plan transitions between scenes using transition_in and transition_out.",
        f"Valid transition types: {_format_list(_VALID_TRANSITION_TYPES)}.",
        "Use 'crossfade' as the default transition type.",
        "Transition duration must be >= 0 seconds.",
        "Direction must be 'in-out', 'in', or 'out'.",
        "First scene typically needs only transition_out.",
        "Last scene typically needs only transition_in.",
        "Match transition style to the narrative mood and pacing.",
    ]

    body = " ".join(f"({chr(97 + i)}) {g}" for i, g in enumerate(guidance))
    return _format_section(_TRANSITION_GUIDANCE_HEADER, body)


def _build_output_schema_section() -> str:
    """Build the output JSON schema section.

    Returns:
        A formatted output schema string.

    """
    schema_json = json.dumps(_OUTPUT_JSON_SCHEMA, indent=2, ensure_ascii=False)
    header = f"{_OUTPUT_SCHEMA_HEADER}:\n  Return ONLY valid JSON matching this schema:\n"
    return header + schema_json


def _build_original_script_section(request: ScenePlanRequest) -> str:
    """Build the original script section.

    This section contains the scene data from the request without
    modification.

    Args:
        request: The validated request.

    Returns:
        A formatted original script string.

    """
    scenes_json = _format_scenes_as_json(request.scenes)
    return f"{_ORIGINAL_SCRIPT_HEADER}:\n  {scenes_json}"
