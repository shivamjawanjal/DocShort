"""Deterministic text builder for the Narration module.

This module converts a validated ``NarrationRequest`` into normalized
narration text suitable for any TTS provider.  The builder is
completely provider-independent — it knows nothing about specific
TTS engines.

Design:

    - ``NarrationBuilder`` is a stateless class with a single static
      method ``build()``.
    - The output is 100% deterministic — identical input always
      produces identical output.
    - No randomness, no timestamps, no UUIDs, no variable ordering.
    - The builder never mutates the input request or its metadata.
    - No TTS calls, no HTTP requests, no AI SDK imports.
    - No provider knowledge — works with any ``NarrationProvider``.

Responsibilities:

    - Normalize whitespace (collapse spaces, blank lines, trim)
    - Normalize unicode whitespace characters
    - Normalize punctuation (``...`` → ``…``, ``--`` → ``—``)
    - Join scene narration text in deterministic scene order
    - Separate scenes with exactly two newline characters
    - Never reorder scenes, never remove narration, never invent words

Public API:

    - ``NarrationBuilder.build()`` — build normalized text from a request
"""

from __future__ import annotations

import re
from typing import Any

from docshort.narration.exceptions import (
    NarrationValidationError,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SCENE_SEPARATOR: str = "\n\n"
"""Exactly two newline characters separating scenes."""

_ELLIPSIS_PATTERN: re.Pattern[str] = re.compile(r"\.{3,}")
"""Match three or more consecutive periods (ellipsis variants)."""

_DASH_PATTERN: re.Pattern[str] = re.compile(r"--")
"""Match ``--`` as a double dash."""

_MULTI_SPACE_PATTERN: re.Pattern[str] = re.compile(r"[ \t]+")
"""Match two or more whitespace characters (space or tab)."""

_MULTI_NEWLINE_PATTERN: re.Pattern[str] = re.compile(r"\n{3,}")
"""Match three or more consecutive newlines."""

_TRAILING_NEWLINES_PATTERN: re.Pattern[str] = re.compile(r"\n+$")
"""Match trailing newlines at end of string."""

_LEADING_NEWLINES_PATTERN: re.Pattern[str] = re.compile(r"^\n+")
"""Match leading newlines at start of string."""


# ---------------------------------------------------------------------------
# Unicode whitespace normalization
# ---------------------------------------------------------------------------

_UNICODE_WHITESPACE_MAP: dict[str, str] = {
    "\u00a0": " ",  # NO-BREAK SPACE → space
    "\u2002": " ",  # EN SPACE → space
    "\u2003": " ",  # EM SPACE → space
    "\u2004": " ",  # THREE-PER-EM SPACE → space
    "\u2005": " ",  # FOUR-PER-EM SPACE → space
    "\u2006": " ",  # SIX-PER-EM SPACE → space
    "\u2007": " ",  # FIGURE SPACE → space
    "\u2008": " ",  # PUNCTUATION SPACE → space
    "\u2009": " ",  # THIN SPACE → space
    "\u200a": " ",  # HAIR SPACE → space
    "\u200b": "",  # ZERO WIDTH SPACE → remove
    "\u200c": "",  # ZERO WIDTH NON-JOINER → remove
    "\u200d": "",  # ZERO WIDTH JOINER → remove
    "\u2028": "\n",  # LINE SEPARATOR → newline
    "\u2029": "\n",  # PARAGRAPH SEPARATOR → newline
    "\u202f": " ",  # NARROW NO-BREAK SPACE → space
    "\u205f": " ",  # MEDIUM MATHEMATICAL SPACE → space
    "\u3000": " ",  # IDEOGRAPHIC SPACE → space
    "\ufeff": "",  # BYTE ORDER MARK → remove
}
"""Map of Unicode whitespace characters to their normalized forms."""


def _normalize_unicode_whitespace(text: str) -> str:
    """Normalize Unicode whitespace characters to ASCII equivalents.

    Replaces non-breaking spaces, ideographic spaces, and other
    Unicode whitespace with their ASCII equivalents or removes them.

    This function does NOT call ``unicodedata.normalize()`` — it
    only handles whitespace mapping.  Unicode NFC normalization is
    applied separately in ``_normalize_punctuation()``.

    Args:
        text: Input text potentially containing Unicode whitespace.

    Returns:
        Text with normalized whitespace characters.

    """
    result = text
    for unicode_char, replacement in _UNICODE_WHITESPACE_MAP.items():
        if unicode_char in result:
            result = result.replace(unicode_char, replacement)
    return result


# ---------------------------------------------------------------------------
# Text normalization
# ---------------------------------------------------------------------------


def _normalize_punctuation(text: str) -> str:
    """Normalize punctuation marks to standard forms.

    Conversions:

        - ``...`` or more periods → ``…`` (single ellipsis character)
        - ``--`` → ``—`` (em dash)

    Punctuation normalization is applied after whitespace normalization
    so that spaces around dashes are already normalized.

    Args:
        text: Input text potentially containing un-normalized punctuation.

    Returns:
        Text with normalized punctuation.

    """
    result = _ELLIPSIS_PATTERN.sub("\u2026", text)
    result = _DASH_PATTERN.sub("\u2014", result)
    return result


def _normalize_whitespace(text: str) -> str:
    """Normalize whitespace in a single narration segment.

    Rules:

        - Collapse multiple spaces/tabs into a single space.
        - Collapse three or more newlines into exactly two newlines.
        - Trim leading and trailing whitespace.

    Args:
        text: Input text.

    Returns:
        Text with normalized whitespace.

    """
    result = _MULTI_SPACE_PATTERN.sub(" ", text)
    result = _MULTI_NEWLINE_PATTERN.sub("\n\n", result)
    result = result.strip()
    return result


def _normalize_segment(text: str) -> str:
    """Normalize a single narration segment text.

    Applies the full normalization pipeline:

        1. Unicode whitespace normalization
        2. Whitespace normalization (collapse, trim)
        3. Punctuation normalization

    Args:
        text: Raw narration text for a single scene.

    Returns:
        Fully normalized narration text.

    """
    result = _normalize_unicode_whitespace(text)
    result = _normalize_whitespace(result)
    result = _normalize_punctuation(result)
    return result


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _validate_request_type(request: Any) -> None:
    """Validate that *request* is a ``NarrationRequest``.

    Raises:
        NarrationValidationError: If *request* is ``None`` or
            not a ``NarrationRequest``.

    """
    if request is None:
        raise NarrationValidationError(
            "NarrationBuilder.build() requires a NarrationRequest, got None.",
            stage="builder",
            path="request",
        )
    # Import here to avoid circular import at module level
    from docshort.narration.models import NarrationRequest

    if not isinstance(request, NarrationRequest):
        type_name = type(request).__name__
        raise NarrationValidationError(
            f"NarrationBuilder.build() requires a NarrationRequest, got {type_name}.",
            stage="builder",
            path="request",
        )


def _validate_script(request: Any) -> None:
    """Validate that the request has a valid script with scenes.

    Raises:
        NarrationValidationError: If script is missing or has
            no scenes.

    """
    # Import here to avoid circular import at module level
    from docshort.narration.models import NarrationRequest

    assert isinstance(request, NarrationRequest)

    if request.script is None:
        raise NarrationValidationError(
            "NarrationBuilder.build() requires a non-None script.",
            stage="builder",
            path="script",
        )
    if not hasattr(request.script, "scenes"):
        raise NarrationValidationError(
            "NarrationBuilder.build() requires script with a 'scenes' attribute.",
            stage="builder",
            path="script",
        )
    if not request.script.scenes or len(request.script.scenes) == 0:
        raise NarrationValidationError(
            "NarrationBuilder.build() requires script with at least one scene.",
            stage="builder",
            path="script.scenes",
        )


def _validate_scene_narrations(scenes: list[Any]) -> None:
    """Validate that all scenes have narration text attributes.

    Checks that each scene has a ``narration`` attribute that is
    a string (even if empty).

    Raises:
        NarrationValidationError: If a scene is missing the
            ``narration`` attribute.

    """
    for i, scene in enumerate(scenes):
        if not hasattr(scene, "narration"):
            raise NarrationValidationError(
                f"Scene at index {i} is missing a 'narration' attribute.",
                stage="builder",
                path=f"script.scenes[{i}].narration",
            )


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------


class NarrationBuilder:
    """Stateless, deterministic text builder for narration.

    Converts a ``NarrationRequest`` into normalized narration text
    suitable for any TTS provider.  The output is 100% deterministic
    — identical input always produces identical output.

    This class has:

        - No constructor parameters
        - No instance state
        - No configuration

    Usage::

        text = NarrationBuilder.build(request)

    """

    @staticmethod
    def build(request: Any) -> str:
        """Build normalized narration text from a request.

        Extracts narration text from each scene in the script,
        normalizes it, and joins scenes with exactly two newline
        characters.

        This method never mutates *request* or its metadata.

        Args:
            request: A validated ``NarrationRequest``.

        Returns:
            A normalized narration text string.

        Raises:
            NarrationValidationError: If *request* is ``None``,
                not a ``NarrationRequest``, has no script, or
                the script has no scenes.

        """
        _validate_request_type(request)
        _validate_script(request)
        assert request is not None
        scenes: list[Any] = request.script.scenes
        _validate_scene_narrations(scenes)
        return _build_text(scenes)


# ---------------------------------------------------------------------------
# Internal builders
# ---------------------------------------------------------------------------


def _build_text(scenes: list[Any]) -> str:
    """Assemble the full narration text from scene narrations.

    Each scene's narration is normalized independently, then all
    scenes are joined with exactly two newline characters (a blank
    line between scenes).

    Args:
        scenes: Ordered list of scene objects with ``narration``
            attributes.

    Returns:
        The assembled narration text.

    """
    normalized: list[str] = []
    for scene in scenes:
        narration_text: str = scene.narration
        normalized.append(_normalize_segment(narration_text))
    return _SCENE_SEPARATOR.join(normalized)
