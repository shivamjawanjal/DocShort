"""Deterministic prompt builder for the Script Generator.

This module converts a validated ``ScriptGenerationRequest`` into a
deterministic text prompt that can be sent to an AI provider.

Design:

    - ``PromptBuilder`` is a stateless class with a single static
      method ``build()``.
    - The output is 100% deterministic — identical input always
      produces identical output.
    - No randomness, no timestamps, no UUIDs, no variable ordering.
    - The builder never mutates the input request or its metadata.
    - No LLM calls, no HTTP requests, no AI SDK imports.

Prompt Structure:

    1. System role — establishes the AI's expertise
    2. Task — the generation objective
    3. Project information — language, audience, tone, style, duration
    4. Requirements — structural and content constraints
    5. User prompt — the original user-provided prompt

Public API:

    - ``PromptBuilder.build()`` — build a prompt from a request
"""

from __future__ import annotations

import copy
import textwrap
from typing import Any

from docshort.script_generator.exceptions import (
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    ScriptGenerationRequest,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SYSTEM_ROLE: str = (
    "You are an expert documentary script writer with deep experience "
    "in creating engaging, well-structured screenplays for film and "
    "television."
)
"""The system role preamble for every generated prompt."""

_TASK_DESCRIPTION: str = "Generate a complete screenplay based on the project requirements below."
"""The task description section."""

_PROJECT_HEADER: str = "Project Information"
"""Header for the project information section."""

_REQUIREMENTS_HEADER: str = "Requirements"
"""Header for the requirements section."""

_USER_PROMPT_HEADER: str = "User Prompt"
"""Header for the user prompt section."""

# Language code to human-readable name mapping (subset for common codes)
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
        - 3661.0  -> "1 hour 1 minute 1 second"

    Args:
        seconds: Duration in seconds.  Must be > 0.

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
# PromptBuilder
# ---------------------------------------------------------------------------


class PromptBuilder:
    """Stateless, deterministic prompt builder.

    Converts a ``ScriptGenerationRequest`` into a text prompt suitable
    for an AI script-writing provider.  The output is 100%
    deterministic — identical input always produces identical output.

    This class has:

        - No constructor parameters
        - No instance state
        - No configuration

    Usage::

        prompt = PromptBuilder.build(request)

    """

    @staticmethod
    def build(request: ScriptGenerationRequest) -> str:
        """Build a deterministic prompt from a request.

        The prompt is assembled from five sections in a fixed order:

        1. System role — establishes AI expertise
        2. Task — the generation objective
        3. Project information — language, audience, tone, style, duration
        4. Requirements — structural and content constraints
        5. User prompt — the original user prompt

        This method never mutates *request* or its metadata.

        Args:
            request: A validated ``ScriptGenerationRequest``.

        Returns:
            A deterministic prompt string.

        Raises:
            ScriptGeneratorValidationError: If *request* is ``None``
                or not a ``ScriptGenerationRequest``.

        """
        _validate_request_type(request)
        return _build_prompt(request)


# ---------------------------------------------------------------------------
# Internal builders
# ---------------------------------------------------------------------------


def _validate_request_type(request: Any) -> None:
    """Validate that *request* is a ``ScriptGenerationRequest``.

    Raises:
        ScriptGeneratorValidationError: If *request* is ``None`` or
            not a ``ScriptGenerationRequest``.

    """
    if request is None:
        raise ScriptGeneratorValidationError(
            "PromptBuilder.build() requires a ScriptGenerationRequest, got None.",
            stage="prompt_build",
            path="request",
        )
    if not isinstance(request, ScriptGenerationRequest):
        type_name = type(request).__name__
        raise ScriptGeneratorValidationError(
            f"PromptBuilder.build() requires a ScriptGenerationRequest, got {type_name}.",
            stage="prompt_build",
            path="request",
        )


def _build_prompt(request: ScriptGenerationRequest) -> str:
    """Assemble the full prompt from all sections.

    Sections are assembled in a deterministic order with consistent
    formatting.

    Args:
        request: A validated ``ScriptGenerationRequest``.

    Returns:
        The assembled prompt string.

    """
    sections: list[str] = []

    # 1. System role
    sections.append(_SYSTEM_ROLE)

    # 2. Task
    sections.append(_TASK_DESCRIPTION)

    # 3. Project information
    sections.append(_build_project_section(request))

    # 4. Requirements
    sections.append(_build_requirements_section(request))

    # 5. User prompt
    sections.append(_build_user_prompt_section(request))

    return "\n\n".join(sections)


def _build_project_section(request: ScriptGenerationRequest) -> str:
    """Build the project information section.

    Args:
        request: The validated request.

    Returns:
        A formatted project information string.

    """
    lang_display = _language_name(request.language)
    duration_display = _format_duration(request.target_duration_seconds)

    body = (
        f"Language: {lang_display} ({request.language}). "
        f"Audience: {request.audience}. "
        f"Tone: {request.tone}. "
        f"Style: {request.style}. "
        f"Target duration: {duration_display}."
    )

    return _format_section(_PROJECT_HEADER, body)


def _build_requirements_section(request: ScriptGenerationRequest) -> str:
    """Build the requirements section.

    The requirements are always listed in the same order for
    deterministic output.

    Args:
        request: The validated request (used for context if needed).

    Returns:
        A formatted requirements string.

    """
    requirements: list[str] = [
        "Divide the screenplay into clearly defined scenes.",
        "Every scene must include narration text.",
        "Every scene must include a visual description of what the viewer sees.",
        "Maintain a logical narrative flow across all scenes.",
        f"The total duration must be approximately "
        f"{_format_duration(request.target_duration_seconds)}.",
        "Do not use markdown formatting — output plain structured text only.",
        "Use a consistent scene numbering format throughout.",
    ]

    body = " ".join(f"({chr(97 + i)}) {req}" for i, req in enumerate(requirements))

    return _format_section(_REQUIREMENTS_HEADER, body)


def _build_user_prompt_section(request: ScriptGenerationRequest) -> str:
    """Build the user prompt section.

    This section contains the original user prompt without
    modification.

    Args:
        request: The validated request.

    Returns:
        A formatted user prompt string.

    """
    return _format_section(_USER_PROMPT_HEADER, request.prompt)
