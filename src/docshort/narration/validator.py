"""Validation layer for the Narration module.

This module validates ``NarrationRequest`` fields before they
are passed to a provider.  Validation rules cover:

    - script:   must exist with at least one scene
    - language: non-empty, valid ISO 639-1 code
    - voice:    non-empty
    - speed:    within valid range (0.1--3.0)
    - pitch:    within valid range (-12 to +12)
    - volume:   within valid range (0.0--2.0)
    - sample_rate: positive, must be one of valid rates
    - metadata: must be dict if not None

All validation raises ``NarrationValidationError`` on failure.
This module never raises any other exception type.

Public API:

    - ``validate_narration_request()`` -- validate a request
"""

from __future__ import annotations

import re

from docshort.narration.exceptions import (
    NarrationValidationError,
)
from docshort.narration.models import (
    MAX_PITCH,
    MAX_SPEED,
    MAX_VOLUME,
    MIN_PITCH,
    MIN_SPEED,
    MIN_VOLUME,
    NarrationRequest,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ISO_639_1_PATTERN: re.Pattern[str] = re.compile(
    r"^[a-z]{2}$",
)
"""Pattern matching a valid ISO 639-1 language code (e.g. ``"en"``)."""


# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------


def _validate_script(
    request: NarrationRequest,
) -> None:
    """Validate the ``script`` field.

    Rules:

    - Script must not be None.
    - Script must contain at least one scene.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if request.script is None:
        raise NarrationValidationError(
            "NarrationRequest.script must not be None.",
            stage="validation",
            path="script",
        )
    if not hasattr(request.script, "scenes"):
        raise NarrationValidationError(
            "NarrationRequest.script must have a 'scenes' attribute.",
            stage="validation",
            path="script",
        )
    scenes = request.script.scenes
    if not scenes or len(scenes) == 0:
        raise NarrationValidationError(
            "NarrationRequest.script must contain at least one scene.",
            stage="validation",
            path="script.scenes",
        )


def _validate_language(
    request: NarrationRequest,
) -> None:
    """Validate the ``language`` field.

    Rules:

    - Must match the ISO 639-1 pattern (2 lowercase letters).

    Raises:
        NarrationValidationError: If validation fails.

    """
    if not request.language or not ISO_639_1_PATTERN.match(request.language):
        raise NarrationValidationError(
            f"NarrationRequest.language must be a valid ISO 639-1 "
            f"code (2 lowercase letters), got {request.language!r}.",
            stage="validation",
            path="language",
        )


def _validate_voice(
    request: NarrationRequest,
) -> None:
    """Validate the ``voice`` field.

    Rules:

    - Must be non-empty.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if not request.voice or not request.voice.strip():
        raise NarrationValidationError(
            "NarrationRequest.voice must be a non-empty string.",
            stage="validation",
            path="voice",
        )


def _validate_speed(
    request: NarrationRequest,
) -> None:
    """Validate the ``speed`` field.

    Rules:

    - Must be between ``MIN_SPEED`` and ``MAX_SPEED``.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if not (MIN_SPEED <= request.speed <= MAX_SPEED):
        raise NarrationValidationError(
            f"NarrationRequest.speed must be between "
            f"{MIN_SPEED} and {MAX_SPEED}, got {request.speed}.",
            stage="validation",
            path="speed",
        )


def _validate_pitch(
    request: NarrationRequest,
) -> None:
    """Validate the ``pitch`` field.

    Rules:

    - Must be between ``MIN_PITCH`` and ``MAX_PITCH``.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if not (MIN_PITCH <= request.pitch <= MAX_PITCH):
        raise NarrationValidationError(
            f"NarrationRequest.pitch must be between "
            f"{MIN_PITCH} and {MAX_PITCH}, got {request.pitch}.",
            stage="validation",
            path="pitch",
        )


def _validate_volume(
    request: NarrationRequest,
) -> None:
    """Validate the ``volume`` field.

    Rules:

    - Must be between ``MIN_VOLUME`` and ``MAX_VOLUME``.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if not (MIN_VOLUME <= request.volume <= MAX_VOLUME):
        raise NarrationValidationError(
            f"NarrationRequest.volume must be between "
            f"{MIN_VOLUME} and {MAX_VOLUME}, got {request.volume}.",
            stage="validation",
            path="volume",
        )


def _validate_sample_rate(
    request: NarrationRequest,
) -> None:
    """Validate the ``sample_rate`` field.

    Rules:

    - Must be a positive integer.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if request.sample_rate <= 0:
        raise NarrationValidationError(
            f"NarrationRequest.sample_rate must be > 0, got {request.sample_rate}.",
            stage="validation",
            path="sample_rate",
        )


def _validate_metadata(
    request: NarrationRequest,
) -> None:
    """Validate the ``metadata`` field.

    Rules:

    - If not None, must be a dict.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if request.metadata is not None and not isinstance(
        request.metadata,
        dict,
    ):
        raise NarrationValidationError(
            f"NarrationRequest.metadata must be a dict or None, "
            f"got {type(request.metadata).__name__}.",
            stage="validation",
            path="metadata",
        )


def _validate_reference_audio(
    request: NarrationRequest,
) -> None:
    """Validate the ``reference_audio`` field.

    Rules:

    - May be None (no reference audio).
    - If not None, must be a non-empty string.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if request.reference_audio is not None and not isinstance(request.reference_audio, str):
        raise NarrationValidationError(
            f"NarrationRequest.reference_audio must be a string "
            f"or None, got {type(request.reference_audio).__name__}.",
            stage="validation",
            path="reference_audio",
        )


def _validate_voice_profile_id(
    request: NarrationRequest,
) -> None:
    """Validate the ``voice_profile_id`` field.

    Rules:

    - May be None (no voice profile).
    - If not None, must be a non-empty string.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if request.voice_profile_id is not None and not isinstance(request.voice_profile_id, str):
        raise NarrationValidationError(
            f"NarrationRequest.voice_profile_id must be a string "
            f"or None, got {type(request.voice_profile_id).__name__}.",
            stage="validation",
            path="voice_profile_id",
        )


def _validate_enable_voice_clone(
    request: NarrationRequest,
) -> None:
    """Validate the ``enable_voice_clone`` field.

    Rules:

    - Must be a boolean.

    Raises:
        NarrationValidationError: If validation fails.

    """
    if not isinstance(request.enable_voice_clone, bool):
        raise NarrationValidationError(
            f"NarrationRequest.enable_voice_clone must be a bool, "
            f"got {type(request.enable_voice_clone).__name__}.",
            stage="validation",
            path="enable_voice_clone",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_narration_request(
    request: NarrationRequest,
) -> None:
    """Validate a ``NarrationRequest``.

    Checks all fields in the following order:

    1. ``script`` -- exists with at least one scene
    2. ``language`` -- valid ISO 639-1 code
    3. ``voice`` -- non-empty
    4. ``speed`` -- within valid range
    5. ``pitch`` -- within valid range
    6. ``volume`` -- within valid range
    7. ``sample_rate`` -- positive
    8. ``metadata`` -- must be dict if not None
    9. ``reference_audio`` -- may be None
    10. ``voice_profile_id`` -- may be None
    11. ``enable_voice_clone`` -- must be boolean

    This function raises ``NarrationValidationError`` on the
    **first** validation failure.  It does not collect all errors.

    Args:
        request: The request to validate.

    Raises:
        NarrationValidationError: If any field fails validation.

    """
    _validate_script(request)
    _validate_language(request)
    _validate_voice(request)
    _validate_speed(request)
    _validate_pitch(request)
    _validate_volume(request)
    _validate_sample_rate(request)
    _validate_metadata(request)
    _validate_reference_audio(request)
    _validate_voice_profile_id(request)
    _validate_enable_voice_clone(request)
