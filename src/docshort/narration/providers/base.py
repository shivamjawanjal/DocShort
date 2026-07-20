"""Base utilities for narration TTS provider implementations.

This module contains shared helper functions and constants used by
all concrete provider implementations.  It centralizes:

    - Provider name constants
    - Exception translation patterns
    - Input validation helpers

Design:

    - Stateless module with pure functions.
    - No TTS SDK imports (kokoro, piper, edge-tts, etc.).
    - No LLM SDK imports.
"""

from __future__ import annotations

from docshort.narration.exceptions import (
    NarrationProviderError,
)

# ---------------------------------------------------------------------------
# Provider names (used in error messages and result metadata)
# ---------------------------------------------------------------------------

KOKORO_PROVIDER_NAME: str = "kokoro"
"""Provider name identifier for Kokoro-82M."""


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def validate_text(text: str, *, label: str = "text") -> None:
    """Validate that *text* is a non-empty string.

    Args:
        text: The text to validate.
        label: Label for the field (used in error messages).

    Raises:
        NarrationProviderError: If *text* is empty or not a string.

    """
    if not isinstance(text, str):
        type_name = type(text).__name__
        raise NarrationProviderError(
            f"Provider requires a string {label}, got {type_name}.",
            stage="provider_call",
            path=label,
        )
    if not text.strip():
        raise NarrationProviderError(
            f"Provider requires a non-empty {label}.",
            stage="provider_call",
            path=label,
        )


def translate_provider_error(
    exc: Exception,
    provider_name: str,
    *,
    stage: str = "provider_call",
) -> NarrationProviderError:
    """Translate a provider-specific exception into a ``NarrationProviderError``.

    Preserves the original exception as the ``__cause__`` for
    debugging.

    Args:
        exc: The original exception from the provider SDK.
        provider_name: Human-readable name of the provider
            (e.g. ``"kokoro"``).
        stage: The generation stage where the error occurred.

    Returns:
        A ``NarrationProviderError`` wrapping the original exception.

    """
    error = NarrationProviderError(
        f"{provider_name.title()} provider error: {exc}",
        stage=stage,
    )
    error.__cause__ = exc
    return error
