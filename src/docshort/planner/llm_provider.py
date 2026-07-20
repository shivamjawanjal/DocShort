"""LLM Provider abstraction for the Scene Planner.

This module defines the ``LLMProvider`` protocol — a thin interface
for communicating with a language model.  Providers accept a prompt
string and return the raw response text.

Design:

    - ``LLMProvider`` is a ``Protocol`` (structural subtyping).
    - Implementations must accept a prompt string and return raw text.
    - Providers MUST NOT build prompts, parse responses, create
      ``StoryPlan`` objects, perform retries, caching, or orchestration.
    - No OpenAI, Gemini, Claude, Ollama, HTTP, or SDK imports are
      allowed in this module.

Separation of Concerns::

    PromptBuilder     → builds the prompt string
    LLMProvider       → sends prompt to LLM, returns raw text
    ResponseParser    → parses raw text into StoryPlan
    ScenePlanner      → orchestrates all three

Public API:

    - ``LLMProvider`` — protocol defining the LLM communication
      interface.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol defining the LLM communication interface.

    Any class implementing ``generate()`` with the correct signature
    satisfies this protocol via structural subtyping.

    The provider is responsible for:

    1. Receiving a prompt string.
    2. Sending it to a language model.
    3. Returning the raw response text.

    The provider is NOT responsible for:

    - Building prompts (that is PromptBuilder's job)
    - Parsing responses (that is ResponseParser's job)
    - Creating StoryPlan objects
    - Retries, caching, or orchestration

    Usage::

        provider = OllamaProvider(model="llama3")
        raw_text = provider.generate("Plan scenes from this script...")

    """

    def generate(
        self,
        prompt: str,
    ) -> str:
        """Generate a raw response from the LLM.

        Args:
            prompt: The prompt string to send to the model.

        Returns:
            The raw text response from the model.

        Raises:
            ScenePlannerProviderError: If the provider fails
                (timeout, connection error, authentication failure,
                rate limiting, or malformed response).

        """
        ...
