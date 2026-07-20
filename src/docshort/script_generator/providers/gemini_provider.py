"""Google Gemini LLM provider for the Script Generator.

This module implements the ``LLMProvider`` protocol for the Google
Gemini API (via the ``google-genai`` SDK).

Design:

    - Uses the official ``google-genai`` Python SDK.
    - Creates a single ``Client`` per instance (reused across calls,
      not a global singleton).
    - Returns ONLY the raw response text.
    - Translates all SDK exceptions into ``ScriptGeneratorProviderError``.
    - No retries, no caching, no prompt building, no response parsing.

Gemini API Reference:

    - Client: ``google.genai.Client(api_key=...)``
    - Endpoint: ``client.models.generate_content(model=..., contents=...)``
    - Response: ``response.text`` returns the generated text.

Public API:

    - ``GeminiProvider`` — concrete ``LLMProvider`` for Google Gemini
"""

from __future__ import annotations

from google import genai
from google.genai import errors as gemini_errors
from google.genai import types

from docshort.script_generator.exceptions import (
    ScriptGeneratorProviderError,
)
from docshort.script_generator.providers.base import (
    GEMINI_PROVIDER_NAME,
    translate_provider_error,
    validate_prompt,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_MODEL: str = "gemini-2.5-pro"
"""Default Gemini model name."""

_DEFAULT_TIMEOUT: float = 120.0
"""Default request timeout in seconds."""

_DEFAULT_TEMPERATURE: float = 0.7
"""Default sampling temperature."""

_DEFAULT_MAX_OUTPUT_TOKENS: int | None = None
"""Default max output tokens (None means let the API decide)."""


# ---------------------------------------------------------------------------
# GeminiProvider
# ---------------------------------------------------------------------------


class GeminiProvider:
    """LLM provider for the Google Gemini API.

    Communicates with the Google Gemini API to generate text from
    prompts.  This provider requires a valid Google API key and uses
    the official ``google-genai`` Python SDK.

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

        provider = GeminiProvider(api_key="AIza...")
        raw_text = provider.generate("Write a documentary script...")

    Args:
        api_key: The Google API key.
        model: The model name to use.
            Defaults to ``gemini-2.5-pro``.
        timeout: Request timeout in seconds.
            Defaults to ``120.0``.
        temperature: Sampling temperature (0.0 to 2.0).
            Defaults to ``0.7``.
        max_output_tokens: Maximum tokens in the response.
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
        max_output_tokens: int | None = _DEFAULT_MAX_OUTPUT_TOKENS,
    ) -> None:
        """Initialize the Gemini provider.

        Args:
            api_key: The Google API key.
            model: The model name to use.
            timeout: Request timeout in seconds.
            temperature: Sampling temperature.
            max_output_tokens: Maximum tokens in the response.

        Raises:
            ScriptGeneratorProviderError: If configuration is invalid.

        """
        if not api_key or not isinstance(api_key, str):
            raise ScriptGeneratorProviderError(
                "GeminiProvider requires a non-empty api_key string.",
                stage="provider_init",
                path="api_key",
            )
        if not model or not isinstance(model, str):
            raise ScriptGeneratorProviderError(
                "GeminiProvider requires a non-empty model string.",
                stage="provider_init",
                path="model",
            )
        if timeout <= 0:
            raise ScriptGeneratorProviderError(
                f"GeminiProvider requires timeout > 0, got {timeout}.",
                stage="provider_init",
                path="timeout",
            )
        if not (0.0 <= temperature <= 2.0):
            raise ScriptGeneratorProviderError(
                f"GeminiProvider requires temperature in [0.0, 2.0], got {temperature}.",
                stage="provider_init",
                path="temperature",
            )
        if max_output_tokens is not None and max_output_tokens <= 0:
            raise ScriptGeneratorProviderError(
                f"GeminiProvider requires max_output_tokens > 0 or None, got {max_output_tokens}.",
                stage="provider_init",
                path="max_output_tokens",
            )

        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_output_tokens = max_output_tokens
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout * 1000)),
        )

    def generate(
        self,
        prompt: str,
    ) -> str:
        """Generate a raw response from Gemini.

        Sends the prompt to the Gemini API and returns the raw response
        text.  Does NOT parse, retry, or cache.

        Args:
            prompt: The prompt string to send to the model.

        Returns:
            The raw text response from the model.

        Raises:
            ScriptGeneratorProviderError: If the request fails
                (authentication, permission, quota, timeout, connection
                error, or malformed response).

        """
        validate_prompt(prompt)

        try:
            return self._call_gemini(prompt)
        except ScriptGeneratorProviderError:
            raise
        except gemini_errors.ClientError as exc:
            raise translate_provider_error(
                exc,
                GEMINI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except gemini_errors.ServerError as exc:
            raise translate_provider_error(
                exc,
                GEMINI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except gemini_errors.APIError as exc:
            raise translate_provider_error(
                exc,
                GEMINI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except Exception as exc:
            raise translate_provider_error(
                exc,
                GEMINI_PROVIDER_NAME,
                stage="provider_call",
            ) from exc

    def _call_gemini(self, prompt: str) -> str:
        """Make the API request to Gemini.

        Args:
            prompt: The prompt string.

        Returns:
            The raw response text.

        Raises:
            ScriptGeneratorProviderError: If the response cannot
                be parsed or is empty.

        """
        config = types.GenerateContentConfig(
            temperature=self._temperature,
            max_output_tokens=self._max_output_tokens,
        )

        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=config,
        )

        candidates = response.candidates
        if not candidates:
            raise ScriptGeneratorProviderError(
                f"Gemini returned no candidates for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        raw_text = response.text

        if raw_text is None:
            raise ScriptGeneratorProviderError(
                f"Gemini returned None text for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        text_value = str(raw_text)

        if not text_value:
            raise ScriptGeneratorProviderError(
                f"Gemini returned empty text for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        return text_value
