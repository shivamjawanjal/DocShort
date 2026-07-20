"""NarrationGenerator orchestration layer.

This module implements the ``NarrationGenerator`` class — the public
orchestration API that coordinates all existing Narration module
components into a single pipeline.

Pipeline::

    NarrationRequest
      |
      v
    validate_narration_request()
      |
      v
    NarrationBuilder.build()
      |
      v
    NarrationProvider.generate()
      |
      v
    NarrationGenerationResult

Design:

    - ``NarrationGenerator`` accepts a ``NarrationProvider`` in its
      constructor and exposes a single ``generate()`` method.
    - It does NOT implement text construction, provider communication,
      or TTS synthesis itself — those are delegated to
      ``NarrationBuilder``, ``NarrationProvider``, and the concrete
      provider implementation respectively.
    - It does NOT know Kokoro, Piper, XTTS, Edge TTS, OpenAI TTS,
      or Gemini TTS internals.
    - Given identical requests and mocked provider responses,
      the output is 100% deterministic.

Exception Handling:

    - ``NarrationValidationError`` — propagated unchanged
      (from validator or builder).
    - ``NarrationProviderError`` — propagated unchanged
      (from TTS provider).
    - ``NarrationInternalError`` — propagated unchanged
      (defensive, should not occur in normal flow).
    - All other ``Exception`` types — wrapped in
      ``NarrationInternalError`` with ``__cause__`` preserved.

Public API:

    - ``NarrationGenerator`` — orchestration class implementing
      ``NarrationProvider`` protocol via structural subtyping.
"""

from __future__ import annotations

import copy
import time
from typing import Any

from docshort.narration.builder import (
    NarrationBuilder,
)
from docshort.narration.exceptions import (
    NarrationInternalError,
    NarrationProviderError,
    NarrationValidationError,
)
from docshort.narration.models import (
    NarrationGenerationResult,
    NarrationRequest,
)
from docshort.narration.provider import (
    NarrationProvider,
)
from docshort.narration.validator import (
    validate_narration_request,
)

# ---------------------------------------------------------------------------
# NarrationGenerator
# ---------------------------------------------------------------------------


class NarrationGenerator:
    """Orchestration layer for narration generation.

    Coordinates ``NarrationBuilder`` and ``NarrationProvider`` into
    a single deterministic pipeline.

    ``NarrationGenerator`` satisfies the ``NarrationProvider``
    protocol via structural subtyping.

    This class has:

        - One required constructor parameter (``provider``).
        - Two optional constructor parameters (``provider_name``,
          ``model``) for result metadata.
        - No instance state beyond its configuration.

    Usage::

        generator = NarrationGenerator(provider=my_provider)
        result = generator.generate(request)

    """

    def __init__(
        self,
        provider: NarrationProvider,
        provider_name: str = "unknown",
        model: str = "unknown",
    ) -> None:
        """Initialize the NarrationGenerator.

        Args:
            provider: A ``NarrationProvider`` instance that performs
                TTS synthesis.
            provider_name: Human-readable name of the provider
                (e.g. ``"kokoro"``, ``"piper"``).  Used in result
                metadata.  Defaults to ``"unknown"``.
            model: Model identifier (e.g. ``"kokoro-82m"``).
                Used in result metadata.  Defaults to ``"unknown"``.

        Raises:
            NarrationValidationError: If *provider* is
                ``None`` or not a ``NarrationProvider``.

        """
        _validate_provider(provider)
        self._provider: NarrationProvider = provider
        self._provider_name: str = provider_name
        self._model: str = model

    def generate(
        self,
        request: NarrationRequest,
    ) -> NarrationGenerationResult:
        """Generate narration from the given request.

        Executes the full pipeline:

        1. Validate the request.
        2. Build the narration text.
        3. Call the TTS provider.
        4. Assemble the result.

        This method never mutates *request* or its metadata.

        Args:
            request: The narration generation request.

        Returns:
            A ``NarrationGenerationResult`` containing the generated
            ``NarrationAsset``, provider metadata, and timing.

        Raises:
            NarrationValidationError: If the request is
                invalid or the text cannot be built.
            NarrationProviderError: If the provider fails.
            NarrationInternalError: If an unexpected error
                occurs during generation.

        """
        start_time: float = time.perf_counter()

        try:
            result = self._execute_pipeline(request, start_time)
        except (
            NarrationValidationError,
            NarrationProviderError,
            NarrationInternalError,
        ):
            raise
        except Exception as exc:
            error = NarrationInternalError(
                f"Unexpected error during narration generation: {exc}",
                stage="generation",
            )
            error.__cause__ = exc
            raise error from exc

        return result

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    def _execute_pipeline(
        self,
        request: NarrationRequest,
        start_time: float,
    ) -> NarrationGenerationResult:
        """Execute the generation pipeline.

        Args:
            request: The validated request.
            start_time: The ``time.perf_counter()`` value at pipeline
                start.

        Returns:
            A ``NarrationGenerationResult``.

        Raises:
            NarrationValidationError: On validation or text build
                errors.
            NarrationProviderError: On provider errors.
            NarrationInternalError: On unexpected errors.

        """
        # 1. Validate
        validate_narration_request(request)

        # 2. Build narration text (validates script/scenes structure)
        NarrationBuilder.build(request)

        # 3. Call provider
        provider_result: NarrationGenerationResult = self._provider.generate(
            request,
        )

        # 4. Assemble result
        elapsed: float = time.perf_counter() - start_time
        result_metadata: dict[str, Any] = _build_result_metadata(request)

        return NarrationGenerationResult(
            asset=provider_result.asset,
            provider=self._provider_name,
            model=self._model,
            generation_time=elapsed,
            metadata=result_metadata,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_provider(provider: Any) -> None:
    """Validate that *provider* is a non-None NarrationProvider.

    Raises:
        NarrationValidationError: If *provider* is ``None``
            or not a ``NarrationProvider``.

    """
    if provider is None:
        raise NarrationValidationError(
            "NarrationGenerator requires a non-None NarrationProvider.",
            stage="initialization",
            path="provider",
        )
    if not isinstance(provider, NarrationProvider):
        type_name = type(provider).__name__
        raise NarrationValidationError(
            f"NarrationGenerator requires a NarrationProvider, got {type_name}.",
            stage="initialization",
            path="provider",
        )


def _build_result_metadata(
    request: NarrationRequest,
) -> dict[str, Any]:
    """Build result metadata from the request.

    Includes request fields and any existing request metadata.
    Never mutates the request.

    Args:
        request: The original generation request.

    Returns:
        A metadata dictionary.

    """
    metadata: dict[str, Any] = {
        "language": request.language,
        "voice": request.voice,
        "speed": request.speed,
        "pitch": request.pitch,
        "volume": request.volume,
        "sample_rate": request.sample_rate,
    }
    if request.metadata is not None:
        existing = copy.deepcopy(request.metadata)
        metadata.update(existing)
    return metadata
