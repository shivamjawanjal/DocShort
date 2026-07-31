"""ScriptGenerator orchestration layer.

This module implements the ``ScriptGenerator`` class — the public
orchestration API that coordinates all existing Script Generator
components into a single pipeline.

Pipeline::

    Request
      |
      v
    Cache check (optional)
      |
      v (miss)
    ScriptValidator.validate()
      |
      v
    PromptBuilder.build()
      |
      v
    provider.generate()
      |
      v
    ResponseParser.parse()
      |
      v
    Cache store (optional)
      |
      v
    ScriptGenerationResult

Design:

    - ``ScriptGenerator`` accepts an ``LLMProvider`` in its
      constructor and exposes a single ``generate()`` method.
    - It does NOT implement prompt construction, provider
      communication, or response parsing itself — those are
      delegated to ``PromptBuilder``, ``LLMProvider``, and
      ``ResponseParser`` respectively.
    - It does NOT know SDK details, HTTP, retries, or logging.
    - Given identical requests and mocked provider responses,
      the output is 100% deterministic.

Cache Integration:

    - An optional ``Cache`` instance can be provided via the
      constructor.  When present, ``generate()`` checks the cache
      before executing the pipeline and stores successful results.
    - Cache keys are computed deterministically from the serialised
      ``ScriptGenerationRequest``.
    - Only successful results are cached.  Validation errors,
      provider errors, and internal errors are never cached.
    - Cached results are deep-copied before returning to preserve
      object identity and prevent mutation of cached state.

Exception Handling:

    - ``ScriptGeneratorValidationError`` — propagated unchanged
      (from validator, prompt builder, or response parser).
    - ``ScriptGeneratorProviderError`` — propagated unchanged
      (from LLM provider).
    - ``ScriptGeneratorInternalError`` — propagated unchanged
      (defensive, should not occur in normal flow).
    - All other ``Exception`` types — wrapped in
      ``ScriptGeneratorInternalError`` with ``__cause__`` preserved.

Public API:

    - ``ScriptGenerator`` — orchestration class that coordinates
      ``PromptBuilder``, ``LLMProvider``, and ``ResponseParser``.
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any

from docshort.cache import Cache
from docshort.script_generator.exceptions import (
    ScriptGeneratorInternalError,
    ScriptGeneratorProviderError,
    ScriptGeneratorValidationError,
)
from docshort.script_generator.llm_provider import (
    LLMProvider,
)
from docshort.script_generator.models import (
    ScriptGenerationRequest,
    ScriptGenerationResult,
)
from docshort.script_generator.prompt_builder import (
    PromptBuilder,
)
from docshort.script_generator.response_parser import (
    ResponseParser,
)
from docshort.script_generator.validator import (
    validate_script_generation_request,
)

# ---------------------------------------------------------------------------
# ScriptGenerator
# ---------------------------------------------------------------------------


class ScriptGenerator:
    """Orchestration layer for script generation.

    Coordinates ``PromptBuilder``, ``LLMProvider``, and
    ``ResponseParser`` into a single deterministic pipeline.

    ``ScriptGenerator`` accepts an ``LLMProvider`` instance that
    satisfies the ``LLMProvider`` protocol via structural subtyping.

    This class has:

        - One required constructor parameter (``provider``).
        - Three optional constructor parameters (``provider_name``,
          ``model``, ``cache``) for result metadata and caching.
        - No instance state beyond its configuration.

    Cache Integration:

        When a ``Cache`` instance is provided:

        1. ``generate()`` computes a deterministic key from the
           serialised ``ScriptGenerationRequest``.
        2. If the key exists in the cache, the stored result is
           deep-copied and returned immediately — the LLM provider
           is never called.
        3. On successful generation, the result is stored in the
           cache under the same key.
        4. Failed generations (validation, provider, internal) are
           never cached.

        Cache key namespace: ``"script_generator"``.

    Usage::

        generator = ScriptGenerator(provider=my_provider)
        result = generator.generate(request)

        # With cache:
        from docshort.cache import Cache
        cache = Cache(max_items=100)
        generator = ScriptGenerator(provider=my_provider, cache=cache)
        result = generator.generate(request)  # cache miss
        result = generator.generate(request)  # cache hit

    """

    def __init__(
        self,
        provider: LLMProvider,
        provider_name: str = "unknown",
        model: str = "unknown",
        cache: Cache | None = None,
    ) -> None:
        """Initialize the ScriptGenerator.

        Args:
            provider: An ``LLMProvider`` instance that communicates
                with a language model.
            provider_name: Human-readable name of the provider
                (e.g. ``"ollama"``, ``"openai"``).  Used in result
                metadata.  Defaults to ``"unknown"``.
            model: Model identifier (e.g. ``"llama3"``,
                ``"gpt-4o"``).  Used in result metadata.  Defaults
                to ``"unknown"``.
            cache: Optional ``Cache`` instance for result caching.
                When ``None``, caching is disabled and every call
                executes the full pipeline.

        Raises:
            ScriptGeneratorValidationError: If *provider* is
                ``None`` or not an ``LLMProvider``.

        """
        _validate_provider(provider)
        self._provider: LLMProvider = provider
        self._provider_name: str = provider_name
        self._model: str = model
        self._cache: Cache | None = cache

    def generate(
        self,
        request: ScriptGenerationRequest,
    ) -> ScriptGenerationResult:
        """Generate a script from the given request.

        Executes the full pipeline:

        1. Check cache (if enabled) for a matching result.
        2. Validate the request.
        3. Build the prompt.
        4. Call the LLM provider.
        5. Parse the response.
        6. Assemble the result.
        7. Store result in cache (if enabled).

        On a cache hit, steps 2-6 are skipped entirely and the
        cached result is deep-copied and returned.

        This method never mutates *request* or its metadata.

        Cache key inputs (deterministic serialisation):

            - ``request.project_id``
            - ``request.prompt``
            - ``request.language``
            - ``request.target_duration_seconds``
            - ``request.style``
            - ``request.audience``
            - ``request.tone``
            - ``request.metadata`` (if present)

        Args:
            request: The script generation request.

        Returns:
            A ``ScriptGenerationResult`` containing the generated
            ``Script``, provider metadata, and timing.

        Raises:
            ScriptGeneratorValidationError: If the request is
                invalid or the response cannot be parsed.
            ScriptGeneratorProviderError: If the provider fails.
            ScriptGeneratorInternalError: If an unexpected error
                occurs during generation.

        """
        start_time: float = time.perf_counter()

        # -- Cache check ---------------------------------------------------
        cache_key: str | None = None
        if self._cache is not None:
            cache_key = self._compute_cache_key(request)
            cached_result = self._cache.get(cache_key)
            if cached_result is not None:
                result: ScriptGenerationResult = copy.deepcopy(cached_result)
                return result

        try:
            result = self._execute_pipeline(request, start_time)
        except (
            ScriptGeneratorValidationError,
            ScriptGeneratorProviderError,
            ScriptGeneratorInternalError,
        ):
            raise
        except Exception as exc:
            error = ScriptGeneratorInternalError(
                f"Unexpected error during script generation: {exc}",
                stage="generation",
            )
            error.__cause__ = exc
            raise error from exc

        # -- Cache store (success only) ------------------------------------
        if cache_key is not None:
            self._cache.put(cache_key, result)  # type: ignore[union-attr]

        return result

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    def _execute_pipeline(
        self,
        request: ScriptGenerationRequest,
        start_time: float,
    ) -> ScriptGenerationResult:
        """Execute the generation pipeline.

        Args:
            request: The validated request.
            start_time: The ``time.perf_counter()`` value at pipeline
                start.

        Returns:
            A ``ScriptGenerationResult``.

        Raises:
            ScriptGeneratorValidationError: On validation or parse
                errors.
            ScriptGeneratorProviderError: On provider errors.
            ScriptGeneratorInternalError: On unexpected errors.

        """
        # 1. Validate
        validate_script_generation_request(request)

        # 2. Build prompt
        prompt: str = PromptBuilder.build(request)

        # 3. Call provider
        raw_response: str = self._provider.generate(prompt)

        # 4. Parse response
        script = ResponseParser.parse(raw_response)

        # 5. Assemble result
        elapsed_ms: float = (time.perf_counter() - start_time) * 1000.0
        metadata: dict[str, Any] = _build_result_metadata(request)

        return ScriptGenerationResult(
            script=script,
            provider=self._provider_name,
            model=self._model,
            generation_time_ms=elapsed_ms,
            metadata=metadata,
        )

    # ------------------------------------------------------------------
    # Cache support
    # ------------------------------------------------------------------

    def _compute_cache_key(
        self,
        request: ScriptGenerationRequest,
    ) -> str:
        """Compute a deterministic cache key for a request.

        The key is derived from the deterministic serialisation of the
        ``ScriptGenerationRequest`` via ``to_dict()`` and
        ``json.dumps(sort_keys=True)``.

        Cache key namespace: ``"script_generator"``.

        Inputs that form the key:

            - ``request.project_id``
            - ``request.prompt``
            - ``request.language``
            - ``request.target_duration_seconds``
            - ``request.style``
            - ``request.audience``
            - ``request.tone``
            - ``request.metadata`` (if present)

        Args:
            request: The script generation request.

        Returns:
            A 64-character hex string (SHA-256 digest).

        """
        input_str: str = json.dumps(
            request.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
        )
        return self._cache.compute_key(  # type: ignore[union-attr]
            input_str,
            key_namespace="script_generator",
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_provider(provider: Any) -> None:
    """Validate that *provider* is a non-None LLMProvider.

    Raises:
        ScriptGeneratorValidationError: If *provider* is ``None``
            or not an ``LLMProvider``.

    """
    if provider is None:
        raise ScriptGeneratorValidationError(
            "ScriptGenerator requires a non-None LLMProvider.",
            stage="initialization",
            path="provider",
        )
    if not isinstance(provider, LLMProvider):
        type_name = type(provider).__name__
        raise ScriptGeneratorValidationError(
            f"ScriptGenerator requires an LLMProvider, got {type_name}.",
            stage="initialization",
            path="provider",
        )


def _build_result_metadata(
    request: ScriptGenerationRequest,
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
        "style": request.style,
        "duration": request.target_duration_seconds,
    }
    if request.metadata is not None:
        existing = copy.deepcopy(request.metadata)
        metadata.update(existing)
    return metadata
