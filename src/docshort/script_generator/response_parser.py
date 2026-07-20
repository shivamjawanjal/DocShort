"""Deterministic response parser for the Script Generator.

This module converts a raw LLM response string into strongly typed
``Script`` models.  The parser is responsible for extracting:

    - Title
    - Scenes (with ordering preserved)
    - Narration text
    - Visual descriptions
    - Timing estimates
    - Metadata

Design:

    - ``ResponseParser`` is a stateless class with a single static
      method ``parse()``.
    - The output is 100% deterministic — identical input always
      produces identical output.
    - No randomness, no timestamps, no UUIDs, no variable ordering.
    - The parser never mutates the input string.
    - No LLM calls, no HTTP requests, no AI SDK imports.

Expected Input Format:

    The parser expects a structured text response with the following
    sections:

    - Title: <title>
    - Scene N: <scene title>
    - Narration: <narration text>
    - Visual: <visual description>
    - Duration: <N seconds/minutes>

Public API:

    - ``ResponseParser.parse()`` — parse a response string into a Script
"""

from __future__ import annotations

import hashlib
import re
import uuid
from typing import Any

from docshort.script_generator.exceptions import (
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    SceneScript,
    Script,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_TITLE_PATTERN: re.Pattern[str] = re.compile(
    r"^Title:\s*(.+)$",
    re.MULTILINE,
)
"""Pattern matching the title line."""

_SCENE_HEADER_PATTERN: re.Pattern[str] = re.compile(
    r"^Scene\s+(\d+):[ \t]*(.*)$",
    re.MULTILINE,
)
"""Pattern matching scene headers like ``Scene 1: Introduction``."""

_NARRATION_PATTERN: re.Pattern[str] = re.compile(
    r"^Narration:\s*(.+)$",
    re.MULTILINE,
)
"""Pattern matching narration lines."""

_VISUAL_PATTERN: re.Pattern[str] = re.compile(
    r"^Visual:\s*(.+)$",
    re.MULTILINE,
)
"""Pattern matching visual description lines."""

_DURATION_PATTERN: re.Pattern[str] = re.compile(
    r"(?i)^Duration:\s*(\d+(?:\.\d+)?)\s*(second|seconds|minute|minutes|hour|hours)?",
    re.MULTILINE,
)
"""Pattern matching duration lines."""

_MIN_SCENES: int = 1
"""Minimum number of scenes required."""

_MAX_SCENES: int = 50
"""Maximum number of scenes allowed."""

_DEFAULT_DURATION_SECONDS: float = 10.0
"""Default scene duration when not specified."""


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
# ResponseParser
# ---------------------------------------------------------------------------


class ResponseParser:
    """Stateless, deterministic response parser.

    Converts a raw LLM response string into a ``Script`` object.  The
    output is 100% deterministic — identical input always produces
    identical output.

    This class has:

        - No constructor parameters
        - No instance state
        - No configuration

    Usage::

        script = ResponseParser.parse(response_text)

    """

    @staticmethod
    def parse(response: str) -> Script:
        """Parse an LLM response into a Script.

        The parser extracts title, scenes, narration, visual
        descriptions, and timing from the response string.  Scene
        ordering is preserved.

        This method never mutates *response*.

        Args:
            response: Raw string returned from an AI provider.

        Returns:
            A ``Script`` object containing the parsed content.

        Raises:
            ScriptGeneratorValidationError: If *response* is ``None``,
                empty, whitespace-only, or malformed.

        """
        _validate_response_type(response)
        _validate_response_content(response)
        return _parse_response(response)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _validate_response_type(response: Any) -> None:
    """Validate that *response* is a string.

    Raises:
        ScriptGeneratorValidationError: If *response* is ``None`` or
            not a string.

    """
    if response is None:
        raise ScriptGeneratorValidationError(
            "ResponseParser.parse() requires a string, got None.",
            stage="response_parse",
            path="response",
        )
    if not isinstance(response, str):
        type_name = type(response).__name__
        raise ScriptGeneratorValidationError(
            f"ResponseParser.parse() requires a string, got {type_name}.",
            stage="response_parse",
            path="response",
        )


def _validate_response_content(response: str) -> None:
    """Validate that *response* is not empty or whitespace-only.

    Raises:
        ScriptGeneratorValidationError: If *response* is empty or
            whitespace-only.

    """
    if not response.strip():
        raise ScriptGeneratorValidationError(
            "ResponseParser.parse() requires a non-empty string.",
            stage="response_parse",
            path="response",
        )


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _parse_response(response: str) -> Script:
    """Parse the response string into a Script.

    Args:
        response: A non-empty response string.

    Returns:
        A ``Script`` object with parsed content.

    """
    title = _extract_title(response)
    scenes = _extract_scenes(response)

    if not scenes:
        scenes = _extract_scenes_fallback(response)

    total_duration = sum(scene.estimated_duration_seconds for scene in scenes)

    return Script(
        id=_deterministic_id(response),
        title=title,
        scenes=scenes,
        total_duration_seconds=total_duration,
        metadata=_build_metadata(response),
    )


def _extract_title(response: str) -> str:
    """Extract the title from the response.

    Args:
        response: The response string.

    Returns:
        The extracted title, or empty string if not found.

    """
    match = _TITLE_PATTERN.search(response)
    if match:
        return match.group(1).strip()
    return ""


def _extract_scenes(response: str) -> list[SceneScript]:
    """Extract scenes from the response.

    Scenes are identified by ``Scene N:`` headers.  Each scene
    contains narration, visual description, and duration.

    Args:
        response: The response string.

    Returns:
        An ordered list of ``SceneScript`` objects.

    """
    scenes: list[SceneScript] = []
    scene_headers = list(_SCENE_HEADER_PATTERN.finditer(response))

    for i, header_match in enumerate(scene_headers):
        start = header_match.start()
        end = scene_headers[i + 1].start() if i + 1 < len(scene_headers) else len(response)
        scene_text = response[start:end]

        scene = _parse_scene(scene_text, header_match)
        if scene is not None:
            scenes.append(scene)

    return scenes


def _extract_scenes_fallback(response: str) -> list[SceneScript]:
    """Fallback scene extraction using narration blocks.

    If no ``Scene N:`` headers are found, try to extract scenes
    from narration blocks.

    Args:
        response: The response string.

    Returns:
        An ordered list of ``SceneScript`` objects.

    """
    narration_matches = list(_NARRATION_PATTERN.finditer(response))
    if not narration_matches:
        return []

    scenes: list[SceneScript] = []
    for i, match in enumerate(narration_matches):
        narration = match.group(1).strip()

        # Try to find corresponding visual
        visual = _find_visual_for_narration(response, match.start(), i)

        # Try to find corresponding duration
        duration = _find_duration_for_narration(response, match.start())

        scenes.append(
            SceneScript(
                id=_deterministic_id(f"scene-{i + 1}-{narration}"),
                title=f"Scene {i + 1}",
                narration=narration,
                visual_description=visual,
                estimated_duration_seconds=duration,
            ),
        )

    return scenes


def _parse_scene(
    scene_text: str,
    header_match: re.Match[str],
) -> SceneScript | None:
    """Parse a single scene from its text block.

    Args:
        scene_text: The text block for this scene.
        header_match: The regex match for the scene header.

    Returns:
        A ``SceneScript`` object, or ``None`` if parsing fails.

    """
    scene_number = int(header_match.group(1))
    scene_title = header_match.group(2).strip()

    narration = _extract_field(scene_text, _NARRATION_PATTERN, "")
    visual = _extract_field(scene_text, _VISUAL_PATTERN, "")
    duration = _extract_duration(scene_text)

    return SceneScript(
        id=_deterministic_id(scene_text),
        title=scene_title if scene_title else f"Scene {scene_number}",
        narration=narration,
        visual_description=visual,
        estimated_duration_seconds=duration,
    )


def _extract_field(
    text: str,
    pattern: re.Pattern[str],
    default: str,
) -> str:
    """Extract a field value using a regex pattern.

    Args:
        text: The text to search.
        pattern: The regex pattern with one capture group.
        default: Default value if pattern not found.

    Returns:
        The extracted value, or *default* if not found.

    """
    match = pattern.search(text)
    if match:
        return match.group(1).strip()
    return default


def _extract_duration(text: str) -> float:
    """Extract duration in seconds from text.

    Supports formats like:

        - "15 seconds"
        - "1.5 seconds"
        - "2 minutes"
        - "0.5 hours"
        - "15" (assumes seconds)

    Args:
        text: The text containing the duration.

    Returns:
        Duration in seconds.

    """
    match = _DURATION_PATTERN.search(text)
    if not match:
        return _DEFAULT_DURATION_SECONDS

    value = float(match.group(1))
    unit = (match.group(2) or "seconds").lower()

    multipliers: dict[str, float] = {
        "second": 1.0,
        "seconds": 1.0,
        "minute": 60.0,
        "minutes": 60.0,
        "hour": 3600.0,
        "hours": 3600.0,
    }

    return value * multipliers.get(unit, 1.0)


def _find_visual_for_narration(
    response: str,
    narration_pos: int,
    narration_index: int,
) -> str:
    """Find the visual description corresponding to a narration.

    Searches for the Nth visual description after the narration
    position.

    Args:
        response: The full response string.
        narration_pos: Character position of the narration.
        narration_index: Index of the narration (0-based).

    Returns:
        The visual description, or empty string if not found.

    """
    visual_matches = list(_VISUAL_PATTERN.finditer(response))
    if narration_index < len(visual_matches):
        return visual_matches[narration_index].group(1).strip()

    # Fallback: find first visual after narration
    for match in visual_matches:
        if match.start() >= narration_pos:
            return match.group(1).strip()

    return ""


def _find_duration_for_narration(
    response: str,
    narration_pos: int,
) -> float:
    """Find the duration corresponding to a narration.

    Args:
        response: The full response string.
        narration_pos: Character position of the narration.

    Returns:
        Duration in seconds.

    """
    duration_match = _DURATION_PATTERN.search(response, narration_pos)
    if duration_match:
        return _extract_duration(duration_match.group(0))
    return _DEFAULT_DURATION_SECONDS


def _build_metadata(response: str) -> dict[str, Any]:
    """Build metadata dict from the response.

    Args:
        response: The original response string.

    Returns:
        A metadata dictionary.

    """
    return {
        "response_length": len(response),
        "scene_count": len(_SCENE_HEADER_PATTERN.findall(response)),
    }
