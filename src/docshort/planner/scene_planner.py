"""Scene Planner orchestration layer.

This module implements the ``ScenePlanner`` class — the public
orchestration API that coordinates all Scene Planner components
into a single deterministic pipeline.

Pipeline::

    ScenePlanRequest
      |
      v
    Cache check (optional)
      |
      v (miss)
    validate_scene_plan_request()
      |
      v
    ScenePromptBuilder.build()
      |
      v
    LLMProvider.generate()
      |
      v
    SceneResponseParser.parse()
      |
      v
    validate_story_plan()
      |
      v
    Cache store (optional)
      |
      v
    StoryPlanningResult

Design:

    - ``ScenePlanner`` accepts an ``LLMProvider`` in its constructor
      and exposes a single ``plan()`` method.
    - It does NOT build prompts, parse responses, communicate with
      LLMs, perform retries, or logging.
    - It delegates each step to a specialized component:
      PromptBuilder, LLMProvider, ResponseParser, Validator.
    - Given identical requests and mocked provider responses,
      the output is 100% deterministic.

Cache Integration:

    - An optional ``Cache`` instance can be provided via the
      constructor.  When present, ``plan()`` checks the cache
      before executing the pipeline and stores successful results.
    - Cache keys are computed deterministically from the serialised
      ``ScenePlanRequest``.
    - Only successful results are cached.  Validation errors,
      provider errors, and internal errors are never cached.
    - Cached results are deep-copied before returning to preserve
      object identity and prevent mutation of cached state.

Exception Handling:

    - ``ScenePlannerValidationError`` — propagated unchanged
      (from validator).
    - ``ScenePlannerProviderError`` — propagated unchanged
      (from provider).
    - All other ``Exception`` types — wrapped in
      ``ScenePlannerInternalError`` with ``__cause__`` preserved.

Public API:

    - ``ScenePlanner`` — orchestration class implementing the
      planning pipeline.
    - ``ScenePlanningProvider`` — legacy protocol (kept for
      backward compatibility).
    - ``_script_to_request()`` — helper converting Script to
      ScenePlanRequest.
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any, Protocol, runtime_checkable

from docshort.cache import Cache
from docshort.planner.exceptions import (
    ScenePlannerInternalError,
    ScenePlannerProviderError,
    ScenePlannerValidationError,
)
from docshort.planner.llm_provider import LLMProvider
from docshort.planner.models import (
    ScenePlanRequest,
    StoryPlan,
    StoryPlanningResult,
)
from docshort.planner.prompt_builder import ScenePromptBuilder
from docshort.planner.response_parser import SceneResponseParser
from docshort.planner.validator import (
    validate_scene_plan_request,
    validate_story_plan,
)
from docshort.script_generator.models import Script

# ---------------------------------------------------------------------------
# ScenePlanningProvider protocol (legacy, kept for compatibility)
# ---------------------------------------------------------------------------


@runtime_checkable
class ScenePlanningProvider(Protocol):
    """Protocol defining the Scene Planner AI provider interface.

    Any class implementing ``plan()`` with the correct signature
    satisfies this protocol via structural subtyping.

    This protocol is a legacy abstraction.  New code should use
    ``LLMProvider`` directly with the ``ScenePlanner`` orchestration
    class.

    The provider is responsible for:

    1. Receiving a ``ScenePlanRequest``.
    2. Analyzing the script scenes and their content.
    3. Dividing scenes into shots with precise timing.
    4. Assigning camera motions and visual effects.
    5. Planning transitions between scenes.
    6. Producing a ``StoryPlan``.

    """

    def plan(
        self,
        request: ScenePlanRequest,
    ) -> StoryPlan:
        """Plan scenes from a script request.

        Args:
            request: The scene plan request containing script data,
                     language, target duration, and tone.

        Returns:
            A ``StoryPlan`` containing the planned scenes with
            shots, camera motions, effects, transitions, and
            timing.

        Raises:
            ScenePlannerValidationError: If the request is invalid.
            ScenePlannerPlanningError: If planning fails.

        """
        ...


# ---------------------------------------------------------------------------
# ScenePlanner orchestration class
# ---------------------------------------------------------------------------


class ScenePlanner:
    """Orchestration layer for scene planning.

    Coordinates ``ScenePromptBuilder``, ``LLMProvider``, and
    ``SceneResponseParser`` into a single deterministic pipeline
    that transforms a ``ScenePlanRequest`` into a
    ``StoryPlanningResult``.

    This class has:

        - One required constructor parameter (``provider``).
        - One optional constructor parameter (``cache``).
        - No mutable instance state after construction.

    Cache Integration:

        When a ``Cache`` instance is provided:

        1. ``plan()`` computes a deterministic key from the
           serialised ``ScenePlanRequest``.
        2. If the key exists in the cache, the stored result is
           deep-copied and returned immediately — the LLM provider
           is never called.
        3. On successful planning, the result is stored in the
           cache under the same key.
        4. Failed planning (validation, provider, internal) is
           never cached.

        Cache key namespace: ``"scene_planner"``.

    Usage::

        planner = ScenePlanner(provider=my_llm_provider)
        result = planner.plan(request)

        # With cache:
        from docshort.cache import Cache
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=my_llm_provider, cache=cache)
        result = planner.plan(request)  # cache miss
        result = planner.plan(request)  # cache hit

    Args:
        provider: An ``LLMProvider`` instance that communicates
            with a language model.
        cache: Optional ``Cache`` instance for result caching.
            When ``None``, caching is disabled.

    Raises:
        ScenePlannerValidationError: If *provider* is ``None``
            or not an ``LLMProvider``.

    """

    def __init__(
        self,
        provider: LLMProvider,
        cache: Cache | None = None,
    ) -> None:
        """Initialize the ScenePlanner.

        Args:
            provider: An ``LLMProvider`` instance that communicates
                with a language model.
            cache: Optional ``Cache`` instance for result caching.
                When ``None``, caching is disabled.

        Raises:
            ScenePlannerValidationError: If *provider* is ``None``
                or not an ``LLMProvider``.

        """
        _validate_provider(provider)
        self._provider: LLMProvider = provider
        self._cache: Cache | None = cache

    def plan(
        self,
        request: ScenePlanRequest,
    ) -> StoryPlanningResult:
        """Plan scenes from a request.

        Executes the full pipeline:

        1. Check cache (if enabled) for a matching result.
        2. Validate the request.
        3. Build a deterministic prompt.
        4. Call the LLM provider.
        5. Parse the response into a StoryPlan.
        6. Validate the StoryPlan.
        7. Store result in cache (if enabled).
        8. Return a StoryPlanningResult.

        On a cache hit, steps 2-6 are skipped entirely and the
        cached result is deep-copied and returned.

        This method never mutates *request* or its metadata.

        Cache key inputs (deterministic serialisation):

            - ``request.script_id``
            - ``request.scenes``
            - ``request.language``
            - ``request.target_duration_seconds``
            - ``request.tone``
            - ``request.metadata`` (if present)

        Args:
            request: The scene plan request containing script data,
                     language, target duration, and tone.

        Returns:
            A ``StoryPlanningResult`` containing the planned story,
            the original request, raw response, and timing metadata.

        Raises:
            ScenePlannerValidationError: If the request or output
                is invalid.
            ScenePlannerProviderError: If the LLM provider fails.
            ScenePlannerInternalError: If an unexpected error
                occurs during planning.

        """
        # -- Cache check ---------------------------------------------------
        cache_key: str | None = None
        if self._cache is not None:
            cache_key = self._compute_cache_key(request)
            cached_result = self._cache.get(cache_key)
            if cached_result is not None:
                result: StoryPlanningResult = copy.deepcopy(cached_result)
                return result

        try:
            result = self._execute_pipeline(request)
        except (
            ScenePlannerValidationError,
            ScenePlannerProviderError,
            ScenePlannerInternalError,
        ):
            raise
        except Exception as exc:
            error = ScenePlannerInternalError(
                f"Unexpected error during scene planning: {exc}",
                stage="planning",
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
        request: ScenePlanRequest,
    ) -> StoryPlanningResult:
        """Execute the planning pipeline.

        Args:
            request: The scene plan request.

        Returns:
            A ``StoryPlanningResult``.

        Raises:
            ScenePlannerValidationError: On validation errors.
            ScenePlannerProviderError: On provider errors.
            ScenePlannerInternalError: On unexpected errors.

        """
        # 1. Validate the request
        validate_scene_plan_request(request)

        # 2. Build the prompt (deterministic)
        prompt: str = ScenePromptBuilder.build(request)

        # 3. Call the LLM provider and measure time
        start_time: float = time.monotonic()
        raw_response: str = self._provider.generate(prompt)
        elapsed_ms: float = (time.monotonic() - start_time) * 1000.0

        # 4. Parse the response into a StoryPlan
        story: StoryPlan = SceneResponseParser.parse(raw_response)

        # 5. Validate the output
        validate_story_plan(story)

        # 6. Create and return the result
        return StoryPlanningResult(
            story_plan=story,
            request=request,
            raw_response=raw_response,
            provider="llm",
            model="unknown",
            generation_time_ms=elapsed_ms,
        )

    # ------------------------------------------------------------------
    # Cache support
    # ------------------------------------------------------------------

    def _compute_cache_key(
        self,
        request: ScenePlanRequest,
    ) -> str:
        """Compute a deterministic cache key for a request.

        The key is derived from the deterministic serialisation of the
        ``ScenePlanRequest`` via ``to_dict()`` and
        ``json.dumps(sort_keys=True)``.

        Cache key namespace: ``"scene_planner"``.

        Inputs that form the key:

            - ``request.script_id``
            - ``request.scenes``
            - ``request.language``
            - ``request.target_duration_seconds``
            - ``request.tone``
            - ``request.metadata`` (if present)

        Args:
            request: The scene plan request.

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
            key_namespace="scene_planner",
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_provider(provider: Any) -> None:
    """Validate that *provider* is a non-None LLMProvider.

    Raises:
        ScenePlannerValidationError: If *provider* is ``None``
            or not an ``LLMProvider``.

    """
    if provider is None:
        raise ScenePlannerValidationError(
            "ScenePlanner requires a non-None LLMProvider.",
            stage="initialization",
            path="provider",
        )
    if not isinstance(provider, LLMProvider):
        type_name = type(provider).__name__
        raise ScenePlannerValidationError(
            f"ScenePlanner requires an LLMProvider, got {type_name}.",
            stage="initialization",
            path="provider",
        )


def _script_to_request(script: Script) -> ScenePlanRequest:
    """Convert a ``Script`` to a ``ScenePlanRequest``.

    This function performs a pure data transformation with no side
    effects.  It preserves all metadata from the script.

    Args:
        script: The script to convert.

    Returns:
        A ``ScenePlanRequest`` suitable for the scene planner.

    """
    scenes_data: list[dict[str, Any]] = [scene.to_dict() for scene in script.scenes]
    metadata: dict[str, Any] | None = None
    if script.metadata is not None:
        metadata = dict(script.metadata)

    return ScenePlanRequest(
        script_id=script.id,
        scenes=scenes_data,
        language=script.language,
        target_duration_seconds=(
            script.total_duration_seconds if script.total_duration_seconds > 0 else None
        ),
        tone="neutral",
        metadata=metadata,
    )
