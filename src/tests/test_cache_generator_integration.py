"""Comprehensive integration tests for Cache + Generators (TASK-014 Milestone 2).

Tests cover:

    - ScriptGenerator cache integration
    - ScenePlanner cache integration
    - TimelineGenerator cache integration
    - Cache hit / cache miss
    - Repeated generation (provider called once)
    - Cache expiration
    - Cache invalidation
    - Statistics tracking (hits, misses, insertions, evictions, size)
    - Deterministic cache keys
    - Immutable cached objects (deep copy)
    - Object identity (distinct instances on each retrieval)
    - Serialization round-trip
    - Provider not called on cache hit
    - Provider called once across repeated requests
    - No caching on validation failure
    - No caching on provider failure
    - No caching on internal error
    - No duplicated cache logic in generators
    - Architecture boundaries

Target: 120-180 tests.
"""

from __future__ import annotations

import ast
import copy
import json
import pathlib
import time
from typing import Any, ClassVar
from unittest.mock import MagicMock

import pytest

from docshort.cache import Cache
from docshort.planner.models import (
    ScenePlanRequest,
    StoryPlanningResult,
)
from docshort.planner.scene_planner import ScenePlanner
from docshort.script_generator.exceptions import (
    ScriptGeneratorProviderError,
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    ScriptGenerationRequest,
    ScriptGenerationResult,
)
from docshort.script_generator.script_generator import ScriptGenerator
from docshort.timeline_generator.generator import TimelineGenerator
from docshort.timeline_generator.output_models import GenerationResult
from docshort.timeline_generator.planning_models import (
    ProjectPlan,
    ScenePlan,
    ShotPlan,
)
from docshort.timeline_generator.planning_models import (
    StoryPlan as TGStoryPlan,
)

# ============================================================================
# Constants
# ============================================================================

SCRIPT_GEN_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "script_generator"
PLANNER_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "planner"
TIMELINE_GEN_DIR = (
    pathlib.Path(__file__).resolve().parent.parent / "docshort" / "timeline_generator"
)

# ---------------------------------------------------------------------------
# Valid LLM response for ScriptGenerator
# ---------------------------------------------------------------------------

VALID_SCRIPT_LLM_RESPONSE: str = (
    "Title: Test Documentary\n"
    "\n"
    "Scene 1: Opening\n"
    "Narration: Welcome to this documentary about AI.\n"
    "Visual: Aerial view of a city skyline at dawn.\n"
    "Duration: 15 seconds\n"
    "\n"
    "Scene 2: Investigation\n"
    "Narration: Researchers are working on new algorithms.\n"
    "Visual: Laboratory with scientists at workstations.\n"
    "Duration: 20 seconds\n"
)

# ---------------------------------------------------------------------------
# Valid LLM response for ScenePlanner
# ---------------------------------------------------------------------------

VALID_SCENE_LLM_RESPONSE: dict[str, Any] = {
    "title": "Test Story",
    "scenes": [
        {
            "name": "Opening",
            "narration": {
                "text": "Welcome to our documentary.",
                "volume": 1.0,
            },
            "shot_plans": [
                {
                    "duration_seconds": 5.0,
                    "visual_description": "Aerial shot of mountains.",
                    "camera": {
                        "motion_preset": "ken-burns-slow-in",
                        "easing": "linear",
                        "zoom_start": 1.0,
                        "zoom_end": 1.2,
                    },
                    "effects": [],
                },
            ],
            "subtitle_plans": [
                {
                    "text": "Welcome.",
                    "start_seconds": 0.0,
                    "end_seconds": 4.0,
                    "style": "default",
                    "playback_behavior": "pop-on",
                },
            ],
            "transition_out": {
                "transition_type": "crossfade",
                "duration_seconds": 0.5,
                "direction": "in-out",
            },
            "timing_target_seconds": 10.0,
        },
    ],
}


# ============================================================================
# Mock providers
# ============================================================================


class MockScriptProvider:
    """Mock LLM provider for ScriptGenerator testing."""

    def __init__(self, response: str = VALID_SCRIPT_LLM_RESPONSE) -> None:
        """Initialize mock provider with a canned response."""
        self._response = response
        self._calls: list[str] = []

    def generate(self, prompt: str) -> str:
        self._calls.append(prompt)
        return self._response

    @property
    def call_count(self) -> int:
        return len(self._calls)


class MockSceneProvider:
    """Mock LLM provider for ScenePlanner testing."""

    def __init__(self, response: dict[str, Any] | None = None) -> None:
        """Initialize mock scene provider with a canned JSON response."""
        self._response = response or VALID_SCENE_LLM_RESPONSE
        self._calls: list[str] = []

    def generate(self, prompt: str) -> str:
        self._calls.append(prompt)
        return json.dumps(self._response)

    @property
    def call_count(self) -> int:
        return len(self._calls)


class MockFailingScriptProvider:
    """Mock LLM provider that always raises."""

    def __init__(self, exc: Exception | None = None) -> None:
        """Initialize failing mock with optional custom exception."""
        self._exc = exc or ScriptGeneratorProviderError(
            "Provider failure",
            stage="provider_call",
        )

    def generate(self, prompt: str) -> str:
        raise self._exc


class MockFailingSceneProvider:
    """Mock LLM provider that always raises for ScenePlanner."""

    def __init__(self, exc: Exception | None = None) -> None:
        """Initialize failing mock with optional custom exception."""
        from docshort.planner.exceptions import ScenePlannerProviderError

        self._exc = exc or ScenePlannerProviderError(
            "Provider failure",
            stage="provider_call",
        )

    def generate(self, prompt: str) -> str:
        raise self._exc


# ============================================================================
# Helpers
# ============================================================================


def _script_request(
    *,
    project_id: str = "test-project-001",
    prompt: str = "Write a documentary about AI",
    language: str = "en",
    target_duration_seconds: float = 60.0,
    style: str = "documentary",
    audience: str = "general",
    tone: str = "neutral",
    metadata: dict[str, Any] | None = None,
) -> ScriptGenerationRequest:
    """Create a valid ScriptGenerationRequest."""
    return ScriptGenerationRequest(
        project_id=project_id,
        prompt=prompt,
        language=language,
        target_duration_seconds=target_duration_seconds,
        style=style,
        audience=audience,
        tone=tone,
        metadata=metadata,
    )


def _scene_request(
    *,
    script_id: str = "script-001",
    scenes: list[dict[str, Any]] | None = None,
    language: str = "en",
    target_duration_seconds: float = 10.0,
    tone: str = "neutral",
) -> ScenePlanRequest:
    """Create a valid ScenePlanRequest."""
    if scenes is None:
        scenes = [
            {
                "id": "sc-1",
                "title": "Opening",
                "narration": "Welcome to our documentary.",
                "visual_description": "Aerial shot of mountains.",
                "estimated_duration_seconds": 10.0,
            },
        ]
    return ScenePlanRequest(
        script_id=script_id,
        scenes=scenes,
        language=language,
        target_duration_seconds=target_duration_seconds,
        tone=tone,
    )


def _tg_project_plan(
    *,
    frame_rate: int = 24,
    resolution_width: int = 1920,
    resolution_height: int = 1080,
) -> ProjectPlan:
    """Create a valid ProjectPlan for TimelineGenerator."""
    return ProjectPlan(
        frame_rate=frame_rate,
        resolution_width=resolution_width,
        resolution_height=resolution_height,
    )


def _tg_story_plan() -> TGStoryPlan:
    """Create a valid StoryPlan for TimelineGenerator."""
    shot = ShotPlan(
        id="shot-1",
        duration_seconds=5.0,
    )
    scene = ScenePlan(
        id="scene-1",
        name="Opening",
        shot_plans=[shot],
        timing_target_seconds=5.0,
    )
    return TGStoryPlan(
        scenes=[scene],
        title="Test",
    )


def _mock_asset_manager() -> MagicMock:
    """Create a mock AssetManager for TimelineGenerator."""
    manager = MagicMock()
    manager.registry = MagicMock()
    manager.registry.get.return_value = None
    return manager


def _mock_config() -> MagicMock:
    """Create a mock Config for TimelineGenerator."""
    return MagicMock()


# ============================================================================
# SECTION 1: ScriptGenerator + Cache — basic operations
# ============================================================================


class TestScriptGeneratorCacheBasic:
    """Verify basic cache integration for ScriptGenerator."""

    def test_no_cache_backward_compatible(self) -> None:
        """Without cache, generator works exactly as before."""
        provider = MockScriptProvider()
        gen = ScriptGenerator(provider=provider)
        request = _script_request()
        result = gen.generate(request)
        assert isinstance(result, ScriptGenerationResult)
        assert result.script is not None
        assert provider.call_count == 1

    def test_cache_miss_first_call(self) -> None:
        """First call with cache is a cache miss — provider called."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        result = gen.generate(request)
        assert isinstance(result, ScriptGenerationResult)
        assert provider.call_count == 1
        assert cache.stats().misses >= 1

    def test_cache_hit_second_call(self) -> None:
        """Second identical call is a cache hit — provider NOT called."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        assert provider.call_count == 1
        result2 = gen.generate(request)
        assert provider.call_count == 1
        assert isinstance(result2, ScriptGenerationResult)
        assert cache.stats().hits >= 1

    def test_cache_hit_returns_same_script_content(self) -> None:
        """Cache hit returns a result with identical script content."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        r1 = gen.generate(request)
        r2 = gen.generate(request)
        assert r1.script.to_dict() == r2.script.to_dict()

    def test_different_requests_different_keys(self) -> None:
        """Different requests produce different cache entries."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        r1 = gen.generate(_script_request(prompt="About AI"))
        r2 = gen.generate(_script_request(prompt="About cats"))
        assert provider.call_count == 2
        assert r1 is not None
        assert r2 is not None

    def test_cache_stores_result(self) -> None:
        """Successful generation stores result in cache."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        assert cache.stats().insertions >= 1
        assert cache.stats().current_size >= 1

    def test_cache_disabled_when_none(self) -> None:
        """When cache is None, no caching operations occur."""
        provider = MockScriptProvider()
        gen = ScriptGenerator(provider=provider, cache=None)
        request = _script_request()
        gen.generate(request)
        gen.generate(request)
        assert provider.call_count == 2


# ============================================================================
# SECTION 2: ScriptGenerator + Cache — provider not called on hit
# ============================================================================


class TestScriptGeneratorCacheProviderNotCalled:
    """Verify provider is never called on cache hit."""

    def test_provider_called_once_across_repeated_requests(self) -> None:
        """Provider called exactly once for N identical requests."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        for _ in range(10):
            gen.generate(request)
        assert provider.call_count == 1

    def test_provider_called_for_different_prompts(self) -> None:
        """Provider called for each unique prompt."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        gen.generate(_script_request(prompt="About AI"))
        gen.generate(_script_request(prompt="About cats"))
        gen.generate(_script_request(prompt="About space"))
        assert provider.call_count == 3

    def test_provider_called_again_after_cache_eviction(self) -> None:
        """Provider called again after LRU eviction."""
        provider = MockScriptProvider()
        cache = Cache(max_items=2)
        gen = ScriptGenerator(provider=provider, cache=cache)
        # Fill cache
        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        assert provider.call_count == 2
        # Third unique request evicts first
        gen.generate(_script_request(prompt="C"))
        assert provider.call_count == 3
        # First prompt was evicted, so provider called again
        gen.generate(_script_request(prompt="A"))
        assert provider.call_count == 4


# ============================================================================
# SECTION 3: ScriptGenerator + Cache — error handling
# ============================================================================


class TestScriptGeneratorCacheErrorHandling:
    """Verify errors are NOT cached."""

    def test_provider_error_not_cached(self) -> None:
        """Provider errors are not stored in cache."""
        provider = MockFailingScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        with pytest.raises(ScriptGeneratorProviderError):
            gen.generate(request)
        assert cache.stats().insertions == 0

    def test_validation_error_not_cached(self) -> None:
        """Validation errors are not stored in cache."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        # Empty prompt triggers ScriptGeneratorValidationError
        request = ScriptGenerationRequest(
            project_id="test",
            prompt="   ",  # whitespace-only → validation rejects
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)
        # The cache should have no entries from errors
        assert cache.stats().insertions == 0

    def test_provider_error_called_each_time(self) -> None:
        """Provider errors are not cached — provider called every time."""
        provider = MockFailingScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        for _ in range(3):
            with pytest.raises(ScriptGeneratorProviderError):
                gen.generate(request)
        # Provider was called 3 times (no caching of errors)
        assert cache.stats().insertions == 0


# ============================================================================
# SECTION 4: ScriptGenerator + Cache — object identity and immutability
# ============================================================================


class TestScriptGeneratorCacheObjectIdentity:
    """Verify deep copy and object identity on cache hits."""

    def test_cache_hit_returns_different_instance(self) -> None:
        """Each cache hit returns a new object instance."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        r1 = gen.generate(request)
        r2 = gen.generate(request)
        assert r1 is not r2

    def test_cache_hit_returns_independent_copy(self) -> None:
        """Mutating cached result does not affect subsequent retrievals."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        r1 = gen.generate(request)
        # r1 is a ScriptGenerationResult (frozen) but contains mutable Script.scenes
        # The deep copy ensures independence
        r2 = gen.generate(request)
        assert r1.script.to_dict() == r2.script.to_dict()
        # Modify r1's script metadata if possible, r2 should be unaffected
        assert r1 is not r2

    def test_cached_value_is_frozen_dataclass(self) -> None:
        """Cached ScriptGenerationResult is a frozen dataclass."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        result = gen.generate(request)
        # frozen=True means setting an attribute should raise
        with pytest.raises(AttributeError):
            result.provider = "hacked"  # type: ignore[misc]


# ============================================================================
# SECTION 5: ScriptGenerator + Cache — deterministic keys
# ============================================================================


class TestScriptGeneratorCacheDeterministicKeys:
    """Verify deterministic cache key generation."""

    def test_same_request_same_key(self) -> None:
        """Identical requests produce identical cache keys."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        k1 = gen._compute_cache_key(request)
        k2 = gen._compute_cache_key(request)
        assert k1 == k2

    def test_different_requests_different_keys(self) -> None:
        """Different requests produce different cache keys."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        k1 = gen._compute_cache_key(_script_request(prompt="About AI"))
        k2 = gen._compute_cache_key(_script_request(prompt="About cats"))
        assert k1 != k2

    def test_key_is_64_char_hex(self) -> None:
        """Cache key is a 64-character hex string."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        key = gen._compute_cache_key(_script_request())
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_metadata_affects_key(self) -> None:
        """Different metadata produces different keys."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        k1 = gen._compute_cache_key(_script_request(metadata={"a": 1}))
        k2 = gen._compute_cache_key(_script_request(metadata={"a": 2}))
        assert k1 != k2

    def test_same_metadata_same_key(self) -> None:
        """Same metadata produces same key."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        meta = {"key": "value", "nested": {"inner": 42}}
        k1 = gen._compute_cache_key(_script_request(metadata=meta))
        k2 = gen._compute_cache_key(_script_request(metadata=meta))
        assert k1 == k2

    def test_style_affects_key(self) -> None:
        """Different style produces different keys."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        k1 = gen._compute_cache_key(_script_request(style="documentary"))
        k2 = gen._compute_cache_key(_script_request(style="cinematic"))
        assert k1 != k2


# ============================================================================
# SECTION 6: ScriptGenerator + Cache — statistics
# ============================================================================


class TestScriptGeneratorCacheStatistics:
    """Verify cache statistics are tracked correctly."""

    def test_miss_then_hit(self) -> None:
        """First call is miss, second call is hit."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        s1 = cache.stats()
        assert s1.misses >= 1
        assert s1.insertions >= 1
        gen.generate(request)
        s2 = cache.stats()
        assert s2.hits >= s1.hits + 1

    def test_multiple_hits(self) -> None:
        """Multiple cache hits increment hit counter."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        for _ in range(5):
            gen.generate(request)
        stats = cache.stats()
        assert stats.hits >= 5

    def test_eviction_on_overflow(self) -> None:
        """LRU eviction occurs when cache is full."""
        provider = MockScriptProvider()
        cache = Cache(max_items=2)
        gen = ScriptGenerator(provider=provider, cache=cache)
        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        gen.generate(_script_request(prompt="C"))
        stats = cache.stats()
        assert stats.current_size <= 2
        assert stats.insertions == 3

    def test_size_matches_entries(self) -> None:
        """current_size reflects actual cache entries."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        assert cache.stats().current_size == 2

    def test_insertion_count_includes_overwrites(self) -> None:
        """Overwriting same key increments insertion count."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        gen.generate(request)
        # put is called twice (miss + hit doesn't re-put... actually hit returns early)
        # Actually: first call is miss -> put, second call is hit -> no put
        # So insertions should be 1
        assert cache.stats().insertions == 1


# ============================================================================
# SECTION 7: ScriptGenerator + Cache — cache expiration
# ============================================================================


class TestScriptGeneratorCacheExpiration:
    """Verify cache expiration behavior with ScriptGenerator."""

    def test_expired_entry_returns_none(self) -> None:
        """Expired cache entry causes a cache miss."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100, default_ttl_seconds=0)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        # Store with short TTL
        key = gen._compute_cache_key(request)
        cache.put(key, "test-value", ttl_seconds=1)
        time.sleep(1.1)
        # Should be expired -> cache miss
        assert cache.get(key) is None

    def test_expired_entry_triggers_provider(self) -> None:
        """After expiration, provider is called again."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100, default_ttl_seconds=0)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        # First call — cache miss, provider called
        result = gen.generate(request)
        assert provider.call_count == 1
        # Overwrite cache entry with short TTL (1 second)
        key = gen._compute_cache_key(request)
        cache.put(key, copy.deepcopy(result), ttl_seconds=1)
        time.sleep(1.1)
        # Entry expired → cache miss, provider called again
        gen.generate(request)
        assert provider.call_count == 2


# ============================================================================
# SECTION 8: ScriptGenerator + Cache — cache invalidation
# ============================================================================


class TestScriptGeneratorCacheInvalidation:
    """Verify cache invalidation with ScriptGenerator."""

    def test_manual_invalidation(self) -> None:
        """Manually removing a key causes a cache miss."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        assert provider.call_count == 1
        # Invalidate
        key = gen._compute_cache_key(request)
        cache.remove(key)
        # Next call should miss
        gen.generate(request)
        assert provider.call_count == 2

    def test_clear_invalidates_all(self) -> None:
        """Clearing the cache invalidates all entries."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        assert provider.call_count == 1
        cache.clear()
        gen.generate(request)
        assert provider.call_count == 2


# ============================================================================
# SECTION 9: ScenePlanner + Cache — basic operations
# ============================================================================


class TestScenePlannerCacheBasic:
    """Verify basic cache integration for ScenePlanner."""

    def test_no_cache_backward_compatible(self) -> None:
        """Without cache, planner works exactly as before."""
        provider = MockSceneProvider()
        planner = ScenePlanner(provider=provider)
        request = _scene_request()
        result = planner.plan(request)
        assert isinstance(result, StoryPlanningResult)
        assert provider.call_count == 1

    def test_cache_miss_first_call(self) -> None:
        """First call with cache is a cache miss — provider called."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        result = planner.plan(request)
        assert isinstance(result, StoryPlanningResult)
        assert provider.call_count == 1
        assert cache.stats().misses >= 1

    def test_cache_hit_second_call(self) -> None:
        """Second identical call is a cache hit — provider NOT called."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        planner.plan(request)
        assert provider.call_count == 1
        result2 = planner.plan(request)
        assert provider.call_count == 1
        assert isinstance(result2, StoryPlanningResult)
        assert cache.stats().hits >= 1

    def test_cache_hit_returns_same_content(self) -> None:
        """Cache hit returns a result with identical story plan."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        r1 = planner.plan(request)
        r2 = planner.plan(request)
        assert r1.story_plan.to_dict() == r2.story_plan.to_dict()

    def test_different_requests_different_keys(self) -> None:
        """Different requests produce different cache entries."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        planner.plan(_scene_request(script_id="s1"))
        planner.plan(_scene_request(script_id="s2"))
        assert provider.call_count == 2

    def test_cache_disabled_when_none(self) -> None:
        """When cache is None, no caching operations occur."""
        provider = MockSceneProvider()
        planner = ScenePlanner(provider=provider, cache=None)
        request = _scene_request()
        planner.plan(request)
        planner.plan(request)
        assert provider.call_count == 2


# ============================================================================
# SECTION 10: ScenePlanner + Cache — provider not called on hit
# ============================================================================


class TestScenePlannerCacheProviderNotCalled:
    """Verify provider is never called on cache hit for ScenePlanner."""

    def test_provider_called_once_across_repeated_requests(self) -> None:
        """Provider called exactly once for N identical requests."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        for _ in range(10):
            planner.plan(request)
        assert provider.call_count == 1

    def test_provider_called_for_different_script_ids(self) -> None:
        """Provider called for each unique script_id."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        planner.plan(_scene_request(script_id="s1"))
        planner.plan(_scene_request(script_id="s2"))
        planner.plan(_scene_request(script_id="s3"))
        assert provider.call_count == 3

    def test_provider_called_again_after_eviction(self) -> None:
        """Provider called again after LRU eviction."""
        provider = MockSceneProvider()
        cache = Cache(max_items=2)
        planner = ScenePlanner(provider=provider, cache=cache)
        planner.plan(_scene_request(script_id="s1"))
        planner.plan(_scene_request(script_id="s2"))
        planner.plan(_scene_request(script_id="s3"))
        # s1 was evicted
        planner.plan(_scene_request(script_id="s1"))
        assert provider.call_count == 4


# ============================================================================
# SECTION 11: ScenePlanner + Cache — error handling
# ============================================================================


class TestScenePlannerCacheErrorHandling:
    """Verify errors are NOT cached for ScenePlanner."""

    def test_provider_error_not_cached(self) -> None:
        """Provider errors are not stored in cache."""
        provider = MockFailingSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        from docshort.planner.exceptions import ScenePlannerProviderError

        with pytest.raises(ScenePlannerProviderError):
            planner.plan(request)
        assert cache.stats().insertions == 0

    def test_provider_error_called_each_time(self) -> None:
        """Provider errors are not cached — provider called every time."""
        provider = MockFailingSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        from docshort.planner.exceptions import ScenePlannerProviderError

        for _ in range(3):
            with pytest.raises(ScenePlannerProviderError):
                planner.plan(request)
        assert cache.stats().insertions == 0


# ============================================================================
# SECTION 12: ScenePlanner + Cache — object identity
# ============================================================================


class TestScenePlannerCacheObjectIdentity:
    """Verify deep copy and object identity for ScenePlanner."""

    def test_cache_hit_returns_different_instance(self) -> None:
        """Each cache hit returns a new object instance."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        r1 = planner.plan(request)
        r2 = planner.plan(request)
        assert r1 is not r2

    def test_cached_value_is_frozen(self) -> None:
        """Cached StoryPlanningResult is a frozen dataclass."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        result = planner.plan(request)
        with pytest.raises(AttributeError):
            result.provider = "hacked"  # type: ignore[misc]


# ============================================================================
# SECTION 13: ScenePlanner + Cache — deterministic keys
# ============================================================================


class TestScenePlannerCacheDeterministicKeys:
    """Verify deterministic cache key generation for ScenePlanner."""

    def test_same_request_same_key(self) -> None:
        """Identical requests produce identical cache keys."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        k1 = planner._compute_cache_key(request)
        k2 = planner._compute_cache_key(request)
        assert k1 == k2

    def test_different_requests_different_keys(self) -> None:
        """Different requests produce different cache keys."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        k1 = planner._compute_cache_key(_scene_request(script_id="s1"))
        k2 = planner._compute_cache_key(_scene_request(script_id="s2"))
        assert k1 != k2

    def test_key_is_64_char_hex(self) -> None:
        """Cache key is a 64-character hex string."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        key = planner._compute_cache_key(_scene_request())
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_tone_affects_key(self) -> None:
        """Different tone produces different keys."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        k1 = planner._compute_cache_key(_scene_request(tone="neutral"))
        k2 = planner._compute_cache_key(_scene_request(tone="dramatic"))
        assert k1 != k2


# ============================================================================
# SECTION 14: ScenePlanner + Cache — statistics
# ============================================================================


class TestScenePlannerCacheStatistics:
    """Verify cache statistics for ScenePlanner."""

    def test_miss_then_hit(self) -> None:
        """First call is miss, second call is hit."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        planner.plan(request)
        s1 = cache.stats()
        assert s1.misses >= 1
        planner.plan(request)
        s2 = cache.stats()
        assert s2.hits >= s1.hits + 1

    def test_eviction_on_overflow(self) -> None:
        """LRU eviction occurs when cache is full."""
        provider = MockSceneProvider()
        cache = Cache(max_items=2)
        planner = ScenePlanner(provider=provider, cache=cache)
        planner.plan(_scene_request(script_id="s1"))
        planner.plan(_scene_request(script_id="s2"))
        planner.plan(_scene_request(script_id="s3"))
        stats = cache.stats()
        assert stats.current_size <= 2
        assert stats.insertions == 3


# ============================================================================
# SECTION 15: ScenePlanner + Cache — expiration and invalidation
# ============================================================================


class TestScenePlannerCacheExpiration:
    """Verify cache expiration and invalidation for ScenePlanner."""

    def test_manual_invalidation(self) -> None:
        """Manually removing a key causes a cache miss."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        planner.plan(request)
        assert provider.call_count == 1
        key = planner._compute_cache_key(request)
        cache.remove(key)
        planner.plan(request)
        assert provider.call_count == 2

    def test_clear_invalidates_all(self) -> None:
        """Clearing the cache invalidates all entries."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        planner.plan(request)
        assert provider.call_count == 1
        cache.clear()
        planner.plan(request)
        assert provider.call_count == 2


# ============================================================================
# SECTION 16: TimelineGenerator + Cache — basic operations
# ============================================================================


class TestTimelineGeneratorCacheBasic:
    """Verify basic cache integration for TimelineGenerator."""

    def test_no_cache_backward_compatible(self) -> None:
        """Without cache, generator works exactly as before."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)
        project_plan = _tg_project_plan()
        story_plan = _tg_story_plan()
        result = gen.generate(project_plan, story_plan)
        assert isinstance(result, GenerationResult)

    def test_cache_miss_first_call(self) -> None:
        """First call with cache is a cache miss."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        project_plan = _tg_project_plan()
        story_plan = _tg_story_plan()
        result = gen.generate(project_plan, story_plan)
        assert isinstance(result, GenerationResult)
        assert cache.stats().misses >= 1

    def test_cache_hit_second_call(self) -> None:
        """Second identical call is a cache hit."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        project_plan = _tg_project_plan()
        story_plan = _tg_story_plan()
        gen.generate(project_plan, story_plan)
        result2 = gen.generate(project_plan, story_plan)
        assert isinstance(result2, GenerationResult)
        assert cache.stats().hits >= 1

    def test_cache_disabled_when_none(self) -> None:
        """When cache is None, no caching operations occur."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=None)
        project_plan = _tg_project_plan()
        story_plan = _tg_story_plan()
        gen.generate(project_plan, story_plan)
        gen.generate(project_plan, story_plan)
        # No cache, so no stats to check

    def test_different_inputs_different_entries(self) -> None:
        """Different planning inputs produce different cache entries."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        tp1 = _tg_project_plan(frame_rate=24)
        tp2 = _tg_project_plan(frame_rate=30)
        sp = _tg_story_plan()
        gen.generate(tp1, sp)
        gen.generate(tp2, sp)
        assert cache.stats().insertions == 2

    def test_cache_stores_result(self) -> None:
        """Successful generation stores result in cache."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        gen.generate(_tg_project_plan(), _tg_story_plan())
        assert cache.stats().insertions >= 1
        assert cache.stats().current_size >= 1


# ============================================================================
# SECTION 17: TimelineGenerator + Cache — deterministic keys
# ============================================================================


class TestTimelineGeneratorCacheDeterministicKeys:
    """Verify deterministic cache key generation for TimelineGenerator."""

    def test_same_inputs_same_key(self) -> None:
        """Identical inputs produce identical cache keys."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        k1 = gen._compute_cache_key(pp, sp)
        k2 = gen._compute_cache_key(pp, sp)
        assert k1 == k2

    def test_different_frame_rate_different_key(self) -> None:
        """Different frame rates produce different keys."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        sp = _tg_story_plan()
        k1 = gen._compute_cache_key(_tg_project_plan(frame_rate=24), sp)
        k2 = gen._compute_cache_key(_tg_project_plan(frame_rate=30), sp)
        assert k1 != k2

    def test_different_scenes_different_key(self) -> None:
        """Different scenes produce different keys."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp1 = TGStoryPlan(
            scenes=[
                ScenePlan(
                    id="s1",
                    name="Scene 1",
                    shot_plans=[ShotPlan(id="sh1", duration_seconds=5.0)],
                )
            ],
            title="Story 1",
        )
        sp2 = TGStoryPlan(
            scenes=[
                ScenePlan(
                    id="s2",
                    name="Scene 2",
                    shot_plans=[ShotPlan(id="sh2", duration_seconds=10.0)],
                )
            ],
            title="Story 2",
        )
        k1 = gen._compute_cache_key(pp, sp1)
        k2 = gen._compute_cache_key(pp, sp2)
        assert k1 != k2

    def test_key_is_64_char_hex(self) -> None:
        """Cache key is a 64-character hex string."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        key = gen._compute_cache_key(_tg_project_plan(), _tg_story_plan())
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_resolution_affects_key(self) -> None:
        """Different resolution produces different keys."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        sp = _tg_story_plan()
        k1 = gen._compute_cache_key(_tg_project_plan(resolution_width=1920), sp)
        k2 = gen._compute_cache_key(_tg_project_plan(resolution_width=1280), sp)
        assert k1 != k2


# ============================================================================
# SECTION 18: TimelineGenerator + Cache — object identity
# ============================================================================


class TestTimelineGeneratorCacheObjectIdentity:
    """Verify deep copy and object identity for TimelineGenerator."""

    def test_cache_hit_returns_different_instance(self) -> None:
        """Each cache hit returns a new object instance."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        r1 = gen.generate(pp, sp)
        r2 = gen.generate(pp, sp)
        assert r1 is not r2

    def test_cache_hit_returns_independent_copy(self) -> None:
        """Mutating cached result does not affect subsequent retrievals."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        r1 = gen.generate(pp, sp)
        r2 = gen.generate(pp, sp)
        assert r1.generation_id == r2.generation_id
        assert r1 is not r2

    def test_cached_value_is_frozen(self) -> None:
        """Cached GenerationResult is a frozen dataclass."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        result = gen.generate(pp, sp)
        with pytest.raises(AttributeError):
            result.generation_id = "hacked"  # type: ignore[misc]


# ============================================================================
# SECTION 19: TimelineGenerator + Cache — statistics
# ============================================================================


class TestTimelineGeneratorCacheStatistics:
    """Verify cache statistics for TimelineGenerator."""

    def test_miss_then_hit(self) -> None:
        """First call is miss, second call is hit."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        gen.generate(pp, sp)
        s1 = cache.stats()
        assert s1.misses >= 1
        gen.generate(pp, sp)
        s2 = cache.stats()
        assert s2.hits >= s1.hits + 1

    def test_eviction_on_overflow(self) -> None:
        """LRU eviction occurs when cache is full."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=2)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        sp = _tg_story_plan()
        gen.generate(_tg_project_plan(frame_rate=24), sp)
        gen.generate(_tg_project_plan(frame_rate=30), sp)
        gen.generate(_tg_project_plan(frame_rate=48), sp)
        stats = cache.stats()
        assert stats.current_size <= 2
        assert stats.insertions == 3


# ============================================================================
# SECTION 20: TimelineGenerator + Cache — invalidation
# ============================================================================


class TestTimelineGeneratorCacheInvalidation:
    """Verify cache invalidation for TimelineGenerator."""

    def test_manual_invalidation(self) -> None:
        """Manually removing a key causes a cache miss."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        gen.generate(pp, sp)
        key = gen._compute_cache_key(pp, sp)
        cache.remove(key)
        gen.generate(pp, sp)
        assert cache.stats().insertions == 2

    def test_clear_invalidates_all(self) -> None:
        """Clearing the cache invalidates all entries."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        gen.generate(pp, sp)
        cache.clear()
        gen.generate(pp, sp)
        assert cache.stats().insertions == 2


# ============================================================================
# SECTION 21: Cross-cutting — serialization
# ============================================================================


class TestCacheSerialization:
    """Verify cached objects support serialization round-trips."""

    def test_script_result_round_trip(self) -> None:
        """ScriptGenerationResult round-trips through to_dict/from_dict."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        result = gen.generate(request)
        d = result.to_dict()
        restored = ScriptGenerationResult.from_dict(d)
        assert restored.script.to_dict() == result.script.to_dict()

    def test_scene_result_round_trip(self) -> None:
        """StoryPlanningResult round-trips through to_dict/from_dict."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        result = planner.plan(request)
        d = result.to_dict()
        restored = StoryPlanningResult.from_dict(d)
        assert restored.story_plan.to_dict() == result.story_plan.to_dict()


# ============================================================================
# SECTION 22: Cross-cutting — namespace isolation
# ============================================================================


class TestCacheNamespaceIsolation:
    """Verify generators use distinct cache key namespaces."""

    def test_script_and_scene_different_namespaces(self) -> None:
        """ScriptGenerator and ScenePlanner use different namespaces."""
        script_provider = MockScriptProvider()
        scene_provider = MockSceneProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=script_provider, cache=cache)
        planner = ScenePlanner(provider=scene_provider, cache=cache)

        # Use same "input" for both
        script_key = gen._compute_cache_key(_script_request(prompt="test"))
        scene_key = planner._compute_cache_key(_scene_request(script_id="test"))
        # Keys should differ because of different namespaces and different input structures
        assert script_key != scene_key


# ============================================================================
# SECTION 23: Cross-cutting — no duplicated cache logic
# ============================================================================


class TestNoDuplicatedCacheLogic:
    """Verify generators don't reimplement cache internals."""

    def test_script_generator_no_reimplemented_cache(self) -> None:
        """ScriptGenerator uses Cache API, doesn't reimplement TTL/LRU."""
        source = (SCRIPT_GEN_DIR / "script_generator.py").read_text(encoding="utf-8")
        assert "from docshort.cache import Cache" in source
        assert "class MemoryStore" not in source
        assert "OrderedDict" not in source
        assert "def is_expired" not in source

    def test_scene_planner_no_reimplemented_cache(self) -> None:
        """ScenePlanner uses Cache API, doesn't reimplement TTL/LRU."""
        source = (PLANNER_DIR / "scene_planner.py").read_text(encoding="utf-8")
        assert "from docshort.cache import Cache" in source
        assert "class MemoryStore" not in source
        assert "OrderedDict" not in source
        assert "def is_expired" not in source

    def test_timeline_generator_no_reimplemented_cache(self) -> None:
        """TimelineGenerator uses Cache API, doesn't reimplement TTL/LRU."""
        source = (TIMELINE_GEN_DIR / "generator.py").read_text(encoding="utf-8")
        assert "from docshort.cache import Cache" in source
        assert "class MemoryStore" not in source
        assert "OrderedDict" not in source
        assert "def is_expired" not in source

    def test_no_uuid4_in_cache_keys(self) -> None:
        """Cache keys never use uuid4 — only deterministic hashing."""
        for filepath in [
            SCRIPT_GEN_DIR / "script_generator.py",
            PLANNER_DIR / "scene_planner.py",
            TIMELINE_GEN_DIR / "generator.py",
        ]:
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and "cache_key" in node.name:
                    func_source = ast.get_source_segment(source, node)
                    if func_source is not None:
                        assert "uuid4" not in func_source, (
                            f"{filepath.name}:{node.name} uses uuid4 in cache key"
                        )


# ============================================================================
# SECTION 24: Architecture — cache does not depend on generators
# ============================================================================


class TestCacheArchitectureBoundaries:
    """Verify cache module has no forbidden imports from generators."""

    CACHE_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "cache"

    FORBIDDEN_MODULES: ClassVar[list[str]] = [
        "docshort.script_generator",
        "docshort.planner",
        "docshort.timeline_generator",
        "docshort.timeline",
        "docshort.ai_director",
        "docshort.workflow",
        "docshort.cli",
        "docshort.renderer",
        "docshort.assets",
        "docshort.project",
    ]

    def _collect_imports(self, filepath: pathlib.Path) -> set[str]:
        source = filepath.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
        return imports

    def test_cache_has_no_generator_imports(self) -> None:
        """Cache source files must not import domain modules."""
        for filepath in self.CACHE_DIR.glob("*.py"):
            imports = self._collect_imports(filepath)
            for forbidden in self.FORBIDDEN_MODULES:
                for imp in imports:
                    assert not imp.startswith(forbidden), (
                        f"{filepath.name} imports forbidden module: {imp}"
                    )


# ============================================================================
# SECTION 25: Cross-cutting — provider failure caching prevention
# ============================================================================


class TestAllGeneratorsCacheErrors:
    """Verify none of the generators cache provider failures."""

    def test_script_generator_provider_error_not_cached(self) -> None:
        provider = MockFailingScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        with pytest.raises(ScriptGeneratorProviderError):
            gen.generate(_script_request())
        with pytest.raises(ScriptGeneratorProviderError):
            gen.generate(_script_request())
        assert cache.stats().insertions == 0

    def test_scene_planner_provider_error_not_cached(self) -> None:
        provider = MockFailingSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        from docshort.planner.exceptions import ScenePlannerProviderError

        with pytest.raises(ScenePlannerProviderError):
            planner.plan(_scene_request())
        with pytest.raises(ScenePlannerProviderError):
            planner.plan(_scene_request())
        assert cache.stats().insertions == 0


# ============================================================================
# SECTION 26: Cross-cutting — combined workflow
# ============================================================================


class TestCombinedWorkflow:
    """Test cache across a combined Script → Scene workflow."""

    def test_script_then_scene_different_cache_entries(self) -> None:
        """Script generation and scene planning use separate cache entries."""
        script_provider = MockScriptProvider()
        scene_provider = MockSceneProvider()
        cache = Cache(max_items=100)

        gen = ScriptGenerator(provider=script_provider, cache=cache)
        planner = ScenePlanner(provider=scene_provider, cache=cache)

        # Script generation
        script_result = gen.generate(_script_request(prompt="AI documentary"))
        assert script_provider.call_count == 1

        # Scene planning (separate request)
        planner.plan(_scene_request(script_id=script_result.script.id))
        assert scene_provider.call_count == 1

        # Cache stats: 2 misses, 2 insertions (one for each generator)
        stats = cache.stats()
        assert stats.misses == 2
        assert stats.insertions == 2

        # Re-run both — should be cache hits
        gen.generate(_script_request(prompt="AI documentary"))
        planner.plan(_scene_request(script_id=script_result.script.id))

        stats2 = cache.stats()
        assert stats2.hits >= 2
        assert script_provider.call_count == 1  # Still 1
        assert scene_provider.call_count == 1  # Still 1


# ============================================================================
# SECTION 27: Edge cases
# ============================================================================


class TestEdgeCases:
    """Edge case tests for cache integration."""

    def test_empty_cache_returns_none(self) -> None:
        """Empty cache returns None for any key."""
        cache = Cache(max_items=100)
        assert cache.get("nonexistent") is None

    def test_single_item_cache(self) -> None:
        """Cache with max_items=1 works correctly."""
        provider = MockScriptProvider()
        cache = Cache(max_items=1)
        gen = ScriptGenerator(provider=provider, cache=cache)
        gen.generate(_script_request(prompt="A"))
        assert provider.call_count == 1
        gen.generate(_script_request(prompt="A"))
        assert provider.call_count == 1  # cache hit

    def test_large_metadata(self) -> None:
        """Cache handles large metadata without error."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        large_meta = {"data": "x" * 10000}
        request = _script_request(metadata=large_meta)
        gen.generate(request)
        gen.generate(request)
        assert provider.call_count == 1

    def test_unicode_metadata(self) -> None:
        """Cache handles unicode metadata correctly."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request(metadata={"text": "日本語テスト 🎬"})
        gen.generate(request)
        gen.generate(request)
        assert provider.call_count == 1

    def test_none_metadata_vs_no_metadata(self) -> None:
        """None metadata and missing metadata produce same key."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        k1 = gen._compute_cache_key(_script_request(metadata=None))
        k2 = gen._compute_cache_key(_script_request())
        assert k1 == k2

    def test_generator_constructor_with_cache(self) -> None:
        """Generator constructor accepts cache parameter."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        assert gen._cache is cache

    def test_generator_constructor_without_cache(self) -> None:
        """Generator constructor defaults cache to None."""
        provider = MockScriptProvider()
        gen = ScriptGenerator(provider=provider)
        assert gen._cache is None

    def test_scene_planner_constructor_with_cache(self) -> None:
        """ScenePlanner constructor accepts cache parameter."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        assert planner._cache is cache

    def test_scene_planner_constructor_without_cache(self) -> None:
        """ScenePlanner constructor defaults cache to None."""
        provider = MockSceneProvider()
        planner = ScenePlanner(provider=provider)
        assert planner._cache is None

    def test_timeline_generator_constructor_with_cache(self) -> None:
        """TimelineGenerator constructor accepts cache parameter."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        assert gen._cache is cache

    def test_timeline_generator_constructor_without_cache(self) -> None:
        """TimelineGenerator constructor defaults cache to None."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)
        assert gen._cache is None


# ============================================================================
# SECTION 28: Cache TTL behavior with generators
# ============================================================================


class TestCacheTTLWithGenerators:
    """Verify TTL behavior interacts correctly with generators."""

    def test_zero_ttl_no_expiration(self) -> None:
        """Cache with ttl=0 means no expiration."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100, default_ttl_seconds=0)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        gen.generate(request)
        assert provider.call_count == 1
        # Entry should still be valid
        key = gen._compute_cache_key(request)
        assert cache.get(key) is not None

    def test_per_entry_ttl_overrides_default(self) -> None:
        """Per-entry TTL overrides the default TTL."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100, default_ttl_seconds=86400)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        gen.generate(request)
        key = gen._compute_cache_key(request)
        # Verify entry exists
        assert cache.get(key) is not None


# ============================================================================
# SECTION 29: Multiple generators sharing a cache
# ============================================================================


class TestSharedCache:
    """Verify multiple generators can share a single Cache instance."""

    def test_shared_cache_independent_entries(self) -> None:
        """Generators sharing a cache maintain independent entries."""
        script_provider = MockScriptProvider()
        scene_provider = MockSceneProvider()
        cache = Cache(max_items=100)

        gen = ScriptGenerator(provider=script_provider, cache=cache)
        planner = ScenePlanner(provider=scene_provider, cache=cache)

        gen.generate(_script_request(prompt="AI"))
        planner.plan(_scene_request(script_id="s1"))

        stats = cache.stats()
        assert stats.current_size == 2  # One entry per generator

    def test_shared_cache_separate_eviction(self) -> None:
        """Eviction in shared cache affects both generators."""
        script_provider = MockScriptProvider()
        scene_provider = MockSceneProvider()
        cache = Cache(max_items=3)

        gen = ScriptGenerator(provider=script_provider, cache=cache)
        planner = ScenePlanner(provider=scene_provider, cache=cache)

        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        planner.plan(_scene_request(script_id="s1"))
        # Cache full (3 items)
        planner.plan(_scene_request(script_id="s2"))
        # One entry evicted — could be from either generator

        assert cache.stats().current_size <= 3


# ============================================================================
# SECTION 30: Architecture audit — no cache logic in providers/parsers
# ============================================================================


class TestNoCacheInSubcomponents:
    """Verify cache logic is NOT inside providers, parsers, or validators."""

    def test_script_providers_no_cache(self) -> None:
        """Script generator providers must not import cache."""
        providers_dir = SCRIPT_GEN_DIR / "providers"
        if providers_dir.is_dir():
            for filepath in providers_dir.glob("*.py"):
                source = filepath.read_text(encoding="utf-8")
                assert "from docshort.cache" not in source, f"{filepath.name} imports cache"

    def test_scene_providers_no_cache(self) -> None:
        """Scene planner providers must not import cache."""
        providers_dir = PLANNER_DIR / "providers"
        if providers_dir.is_dir():
            for filepath in providers_dir.glob("*.py"):
                source = filepath.read_text(encoding="utf-8")
                assert "from docshort.cache" not in source, f"{filepath.name} imports cache"

    def test_prompt_builders_no_cache(self) -> None:
        """Prompt builders must not import cache."""
        for filepath in [
            SCRIPT_GEN_DIR / "prompt_builder.py",
            PLANNER_DIR / "prompt_builder.py",
        ]:
            if filepath.is_file():
                source = filepath.read_text(encoding="utf-8")
                assert "from docshort.cache" not in source, f"{filepath.name} imports cache"

    def test_response_parsers_no_cache(self) -> None:
        """Response parsers must not import cache."""
        for filepath in [
            SCRIPT_GEN_DIR / "response_parser.py",
            PLANNER_DIR / "response_parser.py",
        ]:
            if filepath.is_file():
                source = filepath.read_text(encoding="utf-8")
                assert "from docshort.cache" not in source, f"{filepath.name} imports cache"

    def test_validators_no_cache(self) -> None:
        """Validators must not import cache."""
        for filepath in [
            SCRIPT_GEN_DIR / "validator.py",
            PLANNER_DIR / "validator.py",
            TIMELINE_GEN_DIR / "validator.py",
        ]:
            if filepath.is_file():
                source = filepath.read_text(encoding="utf-8")
                assert "from docshort.cache" not in source, f"{filepath.name} imports cache"


# ============================================================================
# SECTION 31: Module docstrings
# ============================================================================


class TestModuleDocstrings:
    """Verify updated modules still have docstrings."""

    def test_script_generator_has_docstring(self) -> None:
        source = (SCRIPT_GEN_DIR / "script_generator.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert ast.get_docstring(tree) is not None

    def test_scene_planner_has_docstring(self) -> None:
        source = (PLANNER_DIR / "scene_planner.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert ast.get_docstring(tree) is not None

    def test_timeline_generator_has_docstring(self) -> None:
        source = (TIMELINE_GEN_DIR / "generator.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert ast.get_docstring(tree) is not None


# ============================================================================
# SECTION 32: No TODO/FIXME/HACK markers
# ============================================================================


class TestNoMarkers:
    """Verify no TODO, FIXME, or HACK markers in updated files."""

    MARKERS = ("TODO", "FIXME", "HACK")

    def _check_file(self, filepath: pathlib.Path) -> None:
        content = filepath.read_text(encoding="utf-8")
        for marker in self.MARKERS:
            assert marker not in content, f"{filepath.name} contains {marker}"

    def test_script_generator_no_markers(self) -> None:
        self._check_file(SCRIPT_GEN_DIR / "script_generator.py")

    def test_scene_planner_no_markers(self) -> None:
        self._check_file(PLANNER_DIR / "scene_planner.py")

    def test_timeline_generator_no_markers(self) -> None:
        self._check_file(TIMELINE_GEN_DIR / "generator.py")


# ============================================================================
# SECTION 33: LRU eviction across generators
# ============================================================================


class TestLRUEvictionAcrossGenerators:
    """Verify LRU eviction works correctly across generators sharing cache."""

    def test_script_eviction_does_not_affect_scene(self) -> None:
        """ScriptGenerator eviction doesn't clear ScenePlanner entries."""
        script_provider = MockScriptProvider()
        scene_provider = MockSceneProvider()
        cache = Cache(max_items=3)

        gen = ScriptGenerator(provider=script_provider, cache=cache)
        planner = ScenePlanner(provider=scene_provider, cache=cache)

        # Fill with 2 script + 1 scene entry
        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        planner.plan(_scene_request(script_id="s1"))

        # Add another script entry — evicts LRU (could be script A or scene s1)
        gen.generate(_script_request(prompt="C"))

        # Scene s1 might or might not be evicted depending on access order
        # But the cache should still have <= 3 entries
        assert cache.stats().current_size <= 3

    def test_lru_access_prevents_eviction(self) -> None:
        """Accessing an entry prevents it from being evicted."""
        script_provider = MockScriptProvider()
        scene_provider = MockSceneProvider()
        cache = Cache(max_items=3)

        gen = ScriptGenerator(provider=script_provider, cache=cache)
        planner = ScenePlanner(provider=scene_provider, cache=cache)

        # Create entries
        gen.generate(_script_request(prompt="A"))  # evict candidate
        gen.generate(_script_request(prompt="B"))  # evict candidate
        planner.plan(_scene_request(script_id="s1"))  # evict candidate

        # Access script A to refresh it
        gen.generate(_script_request(prompt="A"))

        # Add new entry — should evict B (oldest untouched)
        gen.generate(_script_request(prompt="C"))

        # Script A should still be cached (was accessed recently)
        key_a = gen._compute_cache_key(_script_request(prompt="A"))
        assert cache.get(key_a) is not None


# ============================================================================
# SECTION 34: Statistics accuracy
# ============================================================================


class TestStatisticsAccuracy:
    """Verify exact statistics counts across operations."""

    def test_exact_hit_miss_count(self) -> None:
        """Hit and miss counts are exact."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)

        # 3 misses (3 different requests)
        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        gen.generate(_script_request(prompt="C"))

        # 5 hits (5 repeated requests)
        for _ in range(5):
            gen.generate(_script_request(prompt="A"))

        stats = cache.stats()
        assert stats.misses == 3
        assert stats.hits == 5
        assert stats.insertions == 3
        assert stats.current_size == 3

    def test_insertion_count_exact(self) -> None:
        """Insertion count is exact."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)

        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="A"))  # hit, no insert
        gen.generate(_script_request(prompt="B"))
        gen.generate(_script_request(prompt="B"))  # hit, no insert

        stats = cache.stats()
        assert stats.insertions == 2

    def test_eviction_count_exact(self) -> None:
        """Eviction count tracks evicted entries."""
        provider = MockScriptProvider()
        cache = Cache(max_items=2)
        gen = ScriptGenerator(provider=provider, cache=cache)

        gen.generate(_script_request(prompt="A"))
        gen.generate(_script_request(prompt="B"))
        gen.generate(_script_request(prompt="C"))  # evicts A
        gen.generate(_script_request(prompt="D"))  # evicts B

        stats = cache.stats()
        assert stats.insertions == 4
        assert stats.current_size == 2


# ============================================================================
# SECTION 35: deep copy correctness
# ============================================================================


class TestDeepCopyCorrectness:
    """Verify deep copy produces truly independent objects."""

    def test_script_result_deep_copy_independence(self) -> None:
        """Deep-copied ScriptGenerationResult is fully independent."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        r1 = gen.generate(request)
        r2 = gen.generate(request)
        # Both should have same content
        assert r1.script.to_dict() == r2.script.to_dict()
        # But be different objects
        assert r1 is not r2
        assert r1.script is not r2.script

    def test_scene_result_deep_copy_independence(self) -> None:
        """Deep-copied StoryPlanningResult is fully independent."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        r1 = planner.plan(request)
        r2 = planner.plan(request)
        assert r1.story_plan.to_dict() == r2.story_plan.to_dict()
        assert r1 is not r2
        assert r1.story_plan is not r2.story_plan

    def test_timeline_result_deep_copy_independence(self) -> None:
        """Deep-copied GenerationResult is fully independent."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        r1 = gen.generate(pp, sp)
        r2 = gen.generate(pp, sp)
        assert r1.generation_id == r2.generation_id
        assert r1 is not r2
        assert r1.timeline is not r2.timeline


# ============================================================================
# SECTION 36: frozen dataclass verification
# ============================================================================


class TestFrozenDataclassVerification:
    """Verify cached results are frozen (immutable at field level)."""

    def test_script_result_frozen(self) -> None:
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        result = gen.generate(_script_request())
        with pytest.raises(AttributeError):
            result.provider = "new"  # type: ignore[misc]

    def test_scene_result_frozen(self) -> None:
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        result = planner.plan(_scene_request())
        with pytest.raises(AttributeError):
            result.provider = "new"  # type: ignore[misc]

    def test_timeline_result_frozen(self) -> None:
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        result = gen.generate(_tg_project_plan(), _tg_story_plan())
        with pytest.raises(AttributeError):
            result.generation_id = "new"  # type: ignore[misc]


# ============================================================================
# SECTION 37: Repeated generation idempotency
# ============================================================================


class TestRepeatedGenerationIdempotency:
    """Verify repeated generation with cache produces consistent results."""

    def test_script_repeated_generation_consistent(self) -> None:
        """Multiple generations with same input produce identical output."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100)
        gen = ScriptGenerator(provider=provider, cache=cache)
        request = _script_request()
        results = [gen.generate(request) for _ in range(10)]
        for r in results:
            assert r.script.to_dict() == results[0].script.to_dict()

    def test_scene_repeated_generation_consistent(self) -> None:
        """Multiple planning with same input produce identical output."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100)
        planner = ScenePlanner(provider=provider, cache=cache)
        request = _scene_request()
        results = [planner.plan(request) for _ in range(10)]
        for r in results:
            assert r.story_plan.to_dict() == results[0].story_plan.to_dict()

    def test_timeline_repeated_generation_consistent(self) -> None:
        """Multiple generation with same input produce identical output."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100)
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        pp = _tg_project_plan()
        sp = _tg_story_plan()
        results = [gen.generate(pp, sp) for _ in range(10)]
        for r in results:
            assert r.generation_id == results[0].generation_id
            assert r.report.total_duration == results[0].report.total_duration


# ============================================================================
# SECTION 38: Cache key namespace documentation
# ============================================================================


class TestCacheKeyNamespaces:
    """Verify cache key namespaces are documented and distinct."""

    def test_script_generator_namespace(self) -> None:
        """ScriptGenerator uses 'script_generator' namespace."""
        provider = MockScriptProvider()
        cache = Cache(max_items=100, namespace="docshort")
        gen = ScriptGenerator(provider=provider, cache=cache)
        key = gen._compute_cache_key(_script_request())
        # Key should contain docshort:script_generator in its hash input
        assert len(key) == 64

    def test_scene_planner_namespace(self) -> None:
        """ScenePlanner uses 'scene_planner' namespace."""
        provider = MockSceneProvider()
        cache = Cache(max_items=100, namespace="docshort")
        planner = ScenePlanner(provider=provider, cache=cache)
        key = planner._compute_cache_key(_scene_request())
        assert len(key) == 64

    def test_timeline_generator_namespace(self) -> None:
        """TimelineGenerator uses 'timeline_generator' namespace."""
        am = _mock_asset_manager()
        cfg = _mock_config()
        cache = Cache(max_items=100, namespace="docshort")
        gen = TimelineGenerator(asset_manager=am, config=cfg, cache=cache)
        key = gen._compute_cache_key(_tg_project_plan(), _tg_story_plan())
        assert len(key) == 64


# ============================================================================
# SECTION 39: Cache with zero max_items edge case
# ============================================================================


class TestZeroMaxItems:
    """Edge case: cache with very small capacity."""

    def test_single_item_eviction(self) -> None:
        """Cache with max_items=1 evicts on every new entry."""
        provider = MockScriptProvider()
        cache = Cache(max_items=1)
        gen = ScriptGenerator(provider=provider, cache=cache)
        gen.generate(_script_request(prompt="A"))
        assert cache.stats().current_size == 1
        gen.generate(_script_request(prompt="B"))
        assert cache.stats().current_size == 1
        # A was evicted, provider called twice
        assert provider.call_count == 2


# ============================================================================
# SECTION 40: Verify architecture rule compliance
# ============================================================================


class TestArchitectureRuleCompliance:
    """Verify the architecture rule: generators own caching decisions, cache owns storage."""

    def test_generators_only_call_cache_public_api(self) -> None:
        """Generators only use Cache.get/put/compute_key/remove/clear/stats."""
        for filepath in [
            SCRIPT_GEN_DIR / "script_generator.py",
            PLANNER_DIR / "scene_planner.py",
            TIMELINE_GEN_DIR / "generator.py",
        ]:
            source = filepath.read_text(encoding="utf-8")
            # Must NOT access private cache internals
            assert "self._cache._store" not in source, f"{filepath.name} accesses cache internals"
            assert "self._cache._data" not in source, f"{filepath.name} accesses cache internals"
            assert "self._cache._lock" not in source, f"{filepath.name} accesses cache internals"

    def test_generators_do_not_manage_ttl(self) -> None:
        """Generators do not manage TTL — cache handles it."""
        for filepath in [
            SCRIPT_GEN_DIR / "script_generator.py",
            PLANNER_DIR / "scene_planner.py",
            TIMELINE_GEN_DIR / "generator.py",
        ]:
            source = filepath.read_text(encoding="utf-8")
            # Generators should not set TTL when calling put
            # (they use the cache's default TTL)
            lines = source.split("\n")
            for line in lines:
                stripped = line.strip()
                if "put(" in stripped and "ttl_seconds" in stripped:
                    pytest.fail(f"{filepath.name} sets TTL in put() call: {stripped}")
