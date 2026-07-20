"""Provider abstraction for the Script Generator.

This module defines the ``ScriptGeneratorProvider`` protocol — an
interface only.  No AI provider implementations are included.

Design:

    - The provider is a ``Protocol`` (structural subtyping).
    - Implementations must accept a ``ScriptGenerationRequest`` and
      return a ``ScriptGenerationResult``.
    - No OpenAI, Gemini, Claude, Ollama, LM Studio, HTTP, or SDK
      imports are allowed in this module.
    - This module is an **upstream AI component** — its only
      responsibility is converting a user prompt into a structured
      screenplay via the provider.

Public API:

    - ``ScriptGeneratorProvider`` — protocol defining the provider
      interface.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from docshort.script_generator.models import (
    ScriptGenerationRequest,
    ScriptGenerationResult,
)


@runtime_checkable
class ScriptGeneratorProvider(Protocol):
    """Protocol defining the Script Generator provider interface.

    Any class implementing ``generate()`` with the correct signature
    satisfies this protocol via structural subtyping.

    No implementations are provided.  This is an interface only.
    Concrete implementations (OpenAI, Gemini, local LLM) will be
    added in future milestones.

    The provider is responsible for:

    1. Receiving a ``ScriptGenerationRequest``.
    2. Calling an AI model to produce a script.
    3. Parsing the response into a ``Script``.
    4. Returning a ``ScriptGenerationResult``.

    """

    def generate(
        self,
        request: ScriptGenerationRequest,
    ) -> ScriptGenerationResult:
        """Generate a script from the given request.

        Args:
            request: The script generation request containing prompt,
                     language, duration, style, audience, and tone.

        Returns:
            A ``ScriptGenerationResult`` containing the generated
            ``Script``, provider name, model identifier, and timing.

        Raises:
            ScriptGeneratorProviderError: If the provider fails.
            ScriptGeneratorValidationError: If the request is invalid.

        """
        ...
