"""Base utilities for LLM provider implementations.

This module contains shared helper functions used by all concrete
provider implementations.  It centralizes:

    - Exception translation patterns
    - Input validation helpers
    - Common constants

Design:

    - Stateless module with pure functions.
    - No provider-specific imports.
    - No LLM SDK imports.
"""

from __future__ import annotations

from docshort.script_generator.exceptions import (
    ScriptGeneratorProviderError,
)

# ---------------------------------------------------------------------------
# Provider names (used in error messages)
# ---------------------------------------------------------------------------

OLLAMA_PROVIDER_NAME: str = "ollama"
"""Provider name identifier for Ollama."""

OPENAI_PROVIDER_NAME: str = "openai"
"""Provider name identifier for OpenAI."""

GEMINI_PROVIDER_NAME: str = "gemini"
"""Provider name identifier for Google Gemini."""

CLAUDE_PROVIDER_NAME: str = "claude"
"""Provider name identifier for Anthropic Claude."""


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def validate_prompt(prompt: str) -> None:
    """Validate that *prompt* is a non-empty string.

    Args:
        prompt: The prompt to validate.

    Raises:
        ScriptGeneratorProviderError: If *prompt* is empty or
            not a string.

    """
    if not isinstance(prompt, str):
        type_name = type(prompt).__name__
        raise ScriptGeneratorProviderError(
            f"LLMProvider.generate() requires a string prompt, got {type_name}.",
            stage="provider_call",
            path="prompt",
        )
    if not prompt.strip():
        raise ScriptGeneratorProviderError(
            "LLMProvider.generate() requires a non-empty prompt.",
            stage="provider_call",
            path="prompt",
        )


def translate_provider_error(
    exc: Exception,
    provider_name: str,
    *,
    stage: str = "provider_call",
) -> ScriptGeneratorProviderError:
    """Translate a provider-specific exception into a ``ScriptGeneratorProviderError``.

    Preserves the original exception as the ``__cause__`` for
    debugging.

    Args:
        exc: The original exception from the provider SDK.
        provider_name: Human-readable name of the provider
            (e.g. ``"ollama"``, ``"openai"``).
        stage: The generation stage where the error occurred.

    Returns:
        A ``ScriptGeneratorProviderError`` wrapping the original
        exception.

    """
    error = ScriptGeneratorProviderError(
        f"{provider_name.title()} provider error: {exc}",
        stage=stage,
    )
    error.__cause__ = exc
    return error
