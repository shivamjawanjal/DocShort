"""Validation layer for the Script Generator.

This module validates ``ScriptGenerationRequest`` fields before they
are passed to a provider.  Validation rules cover:

    - prompt:  non-empty, within length bounds
    - duration: > 0
    - language: valid ISO 639-1 code
    - style:    one of ``SUPPORTED_STYLES``
    - audience: one of ``SUPPORTED_AUDIENCES``
    - tone:     one of ``SUPPORTED_TONES``

All validation raises ``ScriptGeneratorValidationError`` on failure.
This module never raises any other exception type.

Public API:

    - ``validate_script_generation_request()`` — validate a request
"""

from __future__ import annotations

import re

from docshort.script_generator.exceptions import (
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    SUPPORTED_AUDIENCES,
    SUPPORTED_STYLES,
    SUPPORTED_TONES,
    ScriptGenerationRequest,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MIN_PROMPT_LENGTH: int = 1
"""Minimum prompt length in characters."""

MAX_PROMPT_LENGTH: int = 10_000
"""Maximum prompt length in characters."""

ISO_639_1_PATTERN: re.Pattern[str] = re.compile(
    r"^[a-z]{2}$",
)
"""Pattern matching a valid ISO 639-1 language code (e.g. ``"en"``)."""


# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------


def _validate_prompt(
    request: ScriptGenerationRequest,
) -> None:
    """Validate the ``prompt`` field.

    Rules:

    - Must not be empty (after stripping whitespace).
    - Must be within ``[MIN_PROMPT_LENGTH, MAX_PROMPT_LENGTH]``.

    Raises:
        ScriptGeneratorValidationError: If validation fails.

    """
    prompt = request.prompt.strip()
    if not prompt:
        raise ScriptGeneratorValidationError(
            "ScriptGenerationRequest.prompt must not be empty.",
            stage="validation",
            path="prompt",
        )
    if len(prompt) < MIN_PROMPT_LENGTH:
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.prompt length must be >= "
            f"{MIN_PROMPT_LENGTH}, got {len(prompt)}.",
            stage="validation",
            path="prompt",
        )
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.prompt length must be <= "
            f"{MAX_PROMPT_LENGTH}, got {len(prompt)}.",
            stage="validation",
            path="prompt",
        )


def _validate_duration(
    request: ScriptGenerationRequest,
) -> None:
    """Validate the ``target_duration_seconds`` field.

    Rules:

    - Must be > 0.

    Raises:
        ScriptGeneratorValidationError: If validation fails.

    """
    if request.target_duration_seconds <= 0:
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.target_duration_seconds must be > 0, "
            f"got {request.target_duration_seconds}.",
            stage="validation",
            path="target_duration_seconds",
        )


def _validate_language(
    request: ScriptGenerationRequest,
) -> None:
    """Validate the ``language`` field.

    Rules:

    - Must match the ISO 639-1 pattern (2 lowercase letters).

    Raises:
        ScriptGeneratorValidationError: If validation fails.

    """
    if not ISO_639_1_PATTERN.match(request.language):
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.language must be a valid ISO 639-1 "
            f"code (2 lowercase letters), got {request.language!r}.",
            stage="validation",
            path="language",
        )


def _validate_style(
    request: ScriptGenerationRequest,
) -> None:
    """Validate the ``style`` field.

    Rules:

    - Must be one of ``SUPPORTED_STYLES``.

    Raises:
        ScriptGeneratorValidationError: If validation fails.

    """
    if request.style not in SUPPORTED_STYLES:
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.style must be one of "
            f"{SUPPORTED_STYLES!r}, got {request.style!r}.",
            stage="validation",
            path="style",
        )


def _validate_audience(
    request: ScriptGenerationRequest,
) -> None:
    """Validate the ``audience`` field.

    Rules:

    - Must be one of ``SUPPORTED_AUDIENCES``.

    Raises:
        ScriptGeneratorValidationError: If validation fails.

    """
    if request.audience not in SUPPORTED_AUDIENCES:
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.audience must be one of "
            f"{SUPPORTED_AUDIENCES!r}, got {request.audience!r}.",
            stage="validation",
            path="audience",
        )


def _validate_tone(
    request: ScriptGenerationRequest,
) -> None:
    """Validate the ``tone`` field.

    Rules:

    - Must be one of ``SUPPORTED_TONES``.

    Raises:
        ScriptGeneratorValidationError: If validation fails.

    """
    if request.tone not in SUPPORTED_TONES:
        raise ScriptGeneratorValidationError(
            f"ScriptGenerationRequest.tone must be one of "
            f"{SUPPORTED_TONES!r}, got {request.tone!r}.",
            stage="validation",
            path="tone",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_script_generation_request(
    request: ScriptGenerationRequest,
) -> None:
    """Validate a ``ScriptGenerationRequest``.

    Checks all fields in the following order:

    1. ``prompt`` — non-empty, within length bounds
    2. ``target_duration_seconds`` — > 0
    3. ``language`` — valid ISO 639-1 code
    4. ``style`` — supported value
    5. ``audience`` — supported value
    6. ``tone`` — supported value

    This function raises ``ScriptGeneratorValidationError`` on the
    **first** validation failure.  It does not collect all errors.

    Args:
        request: The request to validate.

    Raises:
        ScriptGeneratorValidationError: If any field fails validation.

    """
    _validate_prompt(request)
    _validate_duration(request)
    _validate_language(request)
    _validate_style(request)
    _validate_audience(request)
    _validate_tone(request)
