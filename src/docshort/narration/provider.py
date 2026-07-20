"""Provider abstraction for the Narration module.

This module defines the ``NarrationProvider`` protocol -- an
interface only.  No TTS provider implementations are included.

Design:

    - The provider is a ``Protocol`` (structural subtyping).
    - Implementations must accept a ``NarrationRequest`` and
      return a ``NarrationGenerationResult``.
    - No OpenAI, Google, Anthropic, Ollama, edge-tts, kokoro,
      xtts, piper, or SDK imports are allowed in this module.
    - This module has **exactly one responsibility**: defining the
      provider interface for TTS narration generation.

Public API:

    - ``NarrationProvider`` -- protocol defining the provider
      interface.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from docshort.narration.models import (
    NarrationGenerationResult,
    NarrationRequest,
)


@runtime_checkable
class NarrationProvider(Protocol):
    """Protocol defining the Narration provider interface.

    Any class implementing ``generate()`` with the correct signature
    satisfies this protocol via structural subtyping.

    No implementations are provided.  This is an interface only.
    Concrete implementations (Kokoro, Piper, XTTS, Edge TTS,
    OpenAI TTS, Gemini TTS) will be added in future milestones.

    The provider is responsible for:

    1. Receiving a ``NarrationRequest``.
    2. Synthesizing speech from the script text.
    3. Returning a ``NarrationGenerationResult`` with the asset.

    """

    def generate(
        self,
        request: NarrationRequest,
    ) -> NarrationGenerationResult:
        """Generate narration audio from the given request.

        Args:
            request: The narration request containing the script,
                     language, voice, speed, pitch, volume, and
                     sample rate.

        Returns:
            A ``NarrationGenerationResult`` containing the generated
            ``NarrationAsset``, provider name, model identifier,
            and timing.

        Raises:
            NarrationProviderError: If the provider fails.
            NarrationValidationError: If the request is invalid.

        """
        ...
