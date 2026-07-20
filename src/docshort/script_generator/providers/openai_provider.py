"""OpenAI LLM provider for the Script Generator.

This module implements the ``LLMProvider`` protocol for the OpenAI
Chat Completions API (GPT models).

Design:

    - Uses the official ``openai`` Python SDK.
    - Creates a single ``OpenAI`` client per instance (reused across
      calls, not a global singleton).
    - Returns ONLY the raw response text.
    - Translates all SDK exceptions into ``ScriptGeneratorProviderError``.
    - No retries, no caching, no prompt building, no response parsing.

OpenAI API Reference:

    - Endpoint: ``POST https://api.openai.com/v1/chat/completions``
    - Request body: ``{"model": "...", "messages": [{"role": "user",
      "content": "..."}], "temperature": ..., "max_tokens": ...}``
    - Response body: ``{"choices": [{"message": {"content": "..."}}]}``

Public API:

    - ``OpenAIProvider`` — concrete ``LLMProvider`` for OpenAI
"""

from __future__ import annotations

import openai

from docshort.script_generator.exceptions import (
    ScriptGeneratorProviderError,
)
from docshort.script_generator.providers.base import (
    OPENAI_PROVIDER_NAME,
    translate_provider_error,
    validate_prompt,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_MODEL: str = "gpt-4o"
"""Default OpenAI model name."""

_DEFAULT_TIMEOUT: float = 120.0
"""Default request timeout in seconds."""

_DEFAULT_TEMPERATURE: float = 0.7
"""Default sampling temperature."""

_DEFAULT_MAX_TOKENS: int | None = None
"""Default max tokens (None means let the API decide)."""


# ---------------------------------------------------------------------------
# OpenAIProvider
# ---------------------------------------------------------------------------


class OpenAIProvider:
    """LLM provider for the OpenAI Chat Completions API.

    Communicates with the OpenAI API to generate text from prompts.
    This provider requires a valid OpenAI API key and uses the official
    ``openai`` Python SDK.

    This class:

        - Accepts configuration via constructor parameters
        - Has no mutable instance state after construction
        - Sends prompts and returns raw response text
        - Translates all exceptions into ``ScriptGeneratorProviderError``

    It does NOT:

        - Build prompts
        - Parse responses
        - Create Script objects
        - Perform retries or caching

    Usage::

        provider = OpenAIProvider(api_key="sk-...")
        raw_text = provider.generate("Write a documentary script...")

    Args:
        api_key: The OpenAI API key.
        model: The model name to use.
            Defaults to ``gpt-4o``.
        timeout: Request timeout in seconds.
            Defaults to ``120.0``.
        temperature: Sampling temperature (0.0 to 2.0).
            Defaults to ``0.7``.
        max_tokens: Maximum tokens in the response.
            ``None`` means let the API decide.

    Raises:
        ScriptGeneratorProviderError: If *api_key* or other
            configuration is invalid.

    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str = _DEFAULT_MODEL,
        timeout: float = _DEFAULT_TIMEOUT,
        temperature: float = _DEFAULT_TEMPERATURE,
        max_tokens: int | None = _DEFAULT_MAX_TOKENS,
    ) -> None:
        """Initialize the OpenAI provider.

        Args:
            api_key: The OpenAI API key.
            model: The model name to use.
            timeout: Request timeout in seconds.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens in the response.

        Raises:
            ScriptGeneratorProviderError: If configuration is invalid.

        """
        if not api_key or not isinstance(api_key, str):
            raise ScriptGeneratorProviderError(
                "OpenAIProvider requires a non-empty api_key string.",
                stage="provider_init",
                path="api_key",
            )
        if not model or not isinstance(model, str):
            raise ScriptGeneratorProviderError(
                "OpenAIProvider requires a non-empty model string.",
                stage="provider_init",
                path="model",
            )
        if timeout <= 0:
            raise ScriptGeneratorProviderError(
                f"OpenAIProvider requires timeout > 0, got {timeout}.",
                stage="provider_init",
                path="timeout",
            )
        if not (0.0 <= temperature <= 2.0):
            raise ScriptGeneratorProviderError(
                f"OpenAIProvider requires temperature in [0.0, 2.0], got {temperature}.",
                stage="provider_init",
                path="temperature",
            )
        if max_tokens is not None and max_tokens <= 0:
            raise ScriptGeneratorProviderError(
                f"OpenAIProvider requires max_tokens > 0 or None, got {max_tokens}.",
                stage="provider_init",
                path="max_tokens",
            )

        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._client = openai.OpenAI(
            api_key=api_key,
            timeout=timeout,
        )

    def generate(
        self,
        prompt: str,
    ) -> str:
        """Generate a raw response from OpenAI.

        Sends the prompt to the OpenAI Chat Completions API and returns
        the raw response text.  Does NOT parse, retry, or cache.

        Args:
            prompt: The prompt string to send to the model.

        Returns:
            The raw text response from the model.

        Raises:
            ScriptGeneratorProviderError: If the request fails
                (authentication, rate limit, timeout, connection error,
                or malformed response).

        """
        validate_prompt(prompt)

        try:
            return self._call_openai(prompt)
        except ScriptGeneratorProviderError:
            raise
        except openai.APITimeoutError as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except openai.APIConnectionError as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except openai.RateLimitError as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except openai.AuthenticationError as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except openai.APIStatusError as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except openai.APIError as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except Exception as exc:
            raise translate_provider_error(
                exc,
                OPENAI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc

    def _call_openai(self, prompt: str) -> str:
        """Make the API request to OpenAI.

        Args:
            prompt: The prompt string.

        Returns:
            The raw response text.

        Raises:
            ScriptGeneratorProviderError: If the response cannot
                be parsed or is empty.

        """
        messages = [{"role": "user", "content": prompt}]

        if self._max_tokens is not None:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self._temperature,
                max_tokens=self._max_tokens,
            )
        else:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self._temperature,
            )

        choices = response.choices
        if not choices:
            raise ScriptGeneratorProviderError(
                f"OpenAI returned no choices for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        first_choice = choices[0]
        message = first_choice.message
        if message is None or message.content is None:
            raise ScriptGeneratorProviderError(
                f"OpenAI returned an empty message for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        raw_text = str(message.content)

        if not raw_text:
            raise ScriptGeneratorProviderError(
                f"OpenAI returned empty content for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        return raw_text
