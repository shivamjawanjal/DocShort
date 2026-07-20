"""Ollama LLM provider for the Script Generator.

This module implements the ``LLMProvider`` protocol for the Ollama
local inference server.  Ollama runs locally on port 11434 by
default and requires no cloud API key.

Design:

    - Uses ``httpx`` (already a project dependency) for HTTP.
    - Sends a non-streaming request to ``/api/generate``.
    - Returns ONLY the raw response text.
    - Translates all exceptions into ``ScriptGeneratorProviderError``.
    - No retries, no caching, no prompt building, no response parsing.

Ollama API Reference:

    - Endpoint: ``POST http://<host>:<port>/api/generate``
    - Request body: ``{"model": "...", "prompt": "...", "stream": false}``
    - Response body: ``{"model": "...", "response": "...", "done": true}``

Public API:

    - ``OllamaProvider`` — concrete ``LLMProvider`` for Ollama
"""

from __future__ import annotations

import httpx

from docshort.script_generator.exceptions import (
    ScriptGeneratorProviderError,
)
from docshort.script_generator.providers.base import (
    OLLAMA_PROVIDER_NAME,
    translate_provider_error,
    validate_prompt,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_BASE_URL: str = "http://localhost:11434"
"""Default Ollama server URL."""

_DEFAULT_MODEL: str = "llama3"
"""Default model name for Ollama."""

_DEFAULT_TIMEOUT: float = 120.0
"""Default request timeout in seconds."""

_GENERATE_ENDPOINT: str = "/api/generate"
"""Ollama generate API endpoint."""


# ---------------------------------------------------------------------------
# OllamaProvider
# ---------------------------------------------------------------------------


class OllamaProvider:
    """LLM provider for the Ollama local inference server.

    Communicates with a locally running Ollama instance to generate
    text from prompts.  This provider requires no cloud API key
    and is suitable for local development and offline testing.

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

        provider = OllamaProvider(model="llama3")
        raw_text = provider.generate("Write a documentary script...")

    Args:
        base_url: The Ollama server URL.
            Defaults to ``http://localhost:11434``.
        model: The model name to use.
            Defaults to ``llama3``.
        timeout: Request timeout in seconds.
            Defaults to ``120.0``.

    Raises:
        ScriptGeneratorProviderError: If *base_url* or *model* are
            invalid.

    """

    def __init__(
        self,
        base_url: str = _DEFAULT_BASE_URL,
        model: str = _DEFAULT_MODEL,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the Ollama provider.

        Args:
            base_url: The Ollama server URL.
            model: The model name to use.
            timeout: Request timeout in seconds.

        Raises:
            ScriptGeneratorProviderError: If configuration is invalid.

        """
        if not base_url or not isinstance(base_url, str):
            raise ScriptGeneratorProviderError(
                "OllamaProvider requires a non-empty base_url string.",
                stage="provider_init",
                path="base_url",
            )
        if not model or not isinstance(model, str):
            raise ScriptGeneratorProviderError(
                "OllamaProvider requires a non-empty model string.",
                stage="provider_init",
                path="model",
            )
        if timeout <= 0:
            raise ScriptGeneratorProviderError(
                f"OllamaProvider requires timeout > 0, got {timeout}.",
                stage="provider_init",
                path="timeout",
            )

        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    def generate(
        self,
        prompt: str,
    ) -> str:
        """Generate a raw response from Ollama.

        Sends the prompt to the Ollama server and returns the raw
        response text.  Does NOT parse, retry, or cache.

        Args:
            prompt: The prompt string to send to the model.

        Returns:
            The raw text response from the model.

        Raises:
            ScriptGeneratorProviderError: If the request fails
                (connection error, timeout, HTTP error, or
                malformed response).

        """
        validate_prompt(prompt)

        try:
            return self._call_ollama(prompt)
        except ScriptGeneratorProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise translate_provider_error(
                exc,
                OLLAMA_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise translate_provider_error(
                exc,
                OLLAMA_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except httpx.HTTPError as exc:
            raise translate_provider_error(
                exc,
                OLLAMA_PROVIDER_NAME,
                stage="provider_call",
            ) from exc
        except Exception as exc:
            raise translate_provider_error(
                exc,
                OLLAMA_PROVIDER_NAME,
                stage="provider_call",
            ) from exc

    def _call_ollama(self, prompt: str) -> str:
        """Make the HTTP request to Ollama.

        Args:
            prompt: The prompt string.

        Returns:
            The raw response text.

        Raises:
            ScriptGeneratorProviderError: If the response cannot
                be parsed or is empty.

        """
        url = f"{self._base_url}{_GENERATE_ENDPOINT}"
        payload = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
        }

        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()

        data: dict[str, object] = response.json()
        raw_text = str(data.get("response", ""))

        if not raw_text:
            raise ScriptGeneratorProviderError(
                f"Ollama returned an empty response for model '{self._model}'.",
                stage="provider_call",
                path="response",
            )

        return raw_text
