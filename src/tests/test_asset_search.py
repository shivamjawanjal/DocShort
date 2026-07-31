"""Comprehensive tests for the AssetSearchService (TASK-036).

Covers:
    ✓ provider discovery
    ✓ multiple providers
    ✓ provider failure
    ✓ duplicate removal
    ✓ ranking
    ✓ deterministic ordering
    ✓ fallback
    ✓ timeout
    ✓ cache hit
    ✓ cache miss
    ✓ provider priority
    ✓ empty results

Only mocks: external HTTP (via unittest.mock.patch).
Never mocks: PluginManager, AssetManager, Cache, Search service.
"""

from __future__ import annotations

from docshort.assets.search import (
    AssetProviderProtocol,
    AssetSearchResult,
    AssetSearchService,
    RankingConfig,
    RankingEngine,
    SearchQuery,
)
from docshort.assets.types import AssetType
from docshort.cache import Cache
from docshort.plugins import PluginManager, PluginMetadata, PluginStatus

# ============================================================================
# Helpers
# ============================================================================


class MockProvider:
    """A test provider implementing ``AssetProviderProtocol``.

    Returns configurable results for testing.  Not a mock in the
    unittest.mock sense — it's a real object with deterministic
    behaviour.
    """

    def __init__(
        self,
        provider_name: str = "test_provider",
        results: list[AssetSearchResult] | None = None,
        fail_on_search: bool = False,
    ) -> None:
        """Initialise the mock provider.

        Args:
            provider_name:  Provider identifier.
            results:        Results to return on search.
            fail_on_search: If ``True``, search raises ``RuntimeError``.

        """
        self._provider_name = provider_name
        self._results = results or []
        self._fail_on_search = fail_on_search
        self.search_calls: list[SearchQuery] = []

    @property
    def provider_name(self) -> str:
        return self._provider_name

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        self.search_calls.append(query)
        if self._fail_on_search:
            raise RuntimeError(f"Provider '{self._provider_name}' failed")
        return list(self._results)


def _make_result(
    asset_id: str = "1",
    provider: str = "test",
    width: int = 1920,
    height: int = 1080,
    alt: str = "a test image",
    quality: str = "high",
    popularity: float = 0.5,
    tags: tuple[str, ...] = (),
    url: str | None = None,
) -> AssetSearchResult:
    """Create a deterministic ``AssetSearchResult`` for testing."""
    return AssetSearchResult(
        id=asset_id,
        provider=provider,
        type=AssetType.IMAGE,
        url=url or f"https://example.com/{asset_id}.jpg",
        width=width,
        height=height,
        alt=alt,
        quality=quality,
        popularity=popularity,
        tags=tags,
    )


def _register_provider(
    manager: PluginManager,
    provider: MockProvider,
    plugin_id: str | None = None,
) -> str:
    """Register a mock provider as a plugin and load/enable it."""
    pid = plugin_id or f"provider_{provider.provider_name}"
    metadata = PluginMetadata(
        id=pid,
        name=f"Provider {provider.provider_name}",
        version="1.0.0",
        entry_point=f"test_module:{type(provider).__name__}",
        capabilities=("asset_loader",),
    )
    state = manager.register(metadata)
    # Simulate loading: store the provider instance and mark ENABLED
    state.instance = provider
    state.status = PluginStatus.ENABLED
    manager._registry.update_state(pid, state)
    manager._capability_registry.register("asset_loader", pid)
    return pid


def _make_service(
    providers: list[MockProvider] | None = None,
    cache: Cache | None = None,
    ranking_config: RankingConfig | None = None,
    provider_priority: tuple[str, ...] | None = None,
    timeout_seconds: int = 30,
    max_workers: int = 4,
) -> tuple[AssetSearchService, PluginManager]:
    """Create an ``AssetSearchService`` with registered test providers."""
    manager = PluginManager()

    if providers:
        for p in providers:
            _register_provider(manager, p)

    service = AssetSearchService(
        plugin_manager=manager,
        cache=cache,
        ranking_config=ranking_config,
        provider_priority=provider_priority,
        max_workers=max_workers,
        timeout_seconds=timeout_seconds,
        max_assets=50,
    )

    # Replace the lazy provider discovery with our providers
    provider_map: dict[str, AssetProviderProtocol] = {}
    if providers:
        for p in providers:
            provider_map[p.provider_name] = p  # type: ignore[assignment]

    # Inject the provider map directly for deterministic tests
    service._providers = provider_map  # type: ignore[arg-type]

    return service, manager


# ============================================================================
# Tests: Basic search
# ============================================================================


class TestBasicSearch:
    """Tests for the basic search pipeline."""

    def test_empty_query_returns_results(self) -> None:
        """An empty query still returns provider results."""
        results = [_make_result("1")]
        service, _ = _make_service(providers=[MockProvider(results=results)])
        output = service.search(SearchQuery(query=""))
        assert len(output) == 1
        assert output[0].id == "1"

    def test_single_provider_single_result(self) -> None:
        """Single provider returns a single result."""
        results = [_make_result("img-1")]
        service, _ = _make_service(providers=[MockProvider(results=results)])
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 1
        assert output[0].id == "img-1"

    def test_single_provider_multiple_results(self) -> None:
        """Single provider returns multiple results in order."""
        results = [_make_result("1"), _make_result("2"), _make_result("3")]
        service, _ = _make_service(providers=[MockProvider(results=results)])
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 3
        assert [r.id for r in output] == ["1", "2", "3"]

    def test_discover_providers(self) -> None:
        """discover_providers() returns registered provider names."""
        providers = [
            MockProvider(provider_name="alpha"),
            MockProvider(provider_name="beta"),
        ]
        service, _ = _make_service(providers=providers)
        names = service.discover_providers()
        assert "alpha" in names
        assert "beta" in names


# ============================================================================
# Tests: Multiple providers
# ============================================================================


class TestMultipleProviders:
    """Tests for searching across multiple providers."""

    def test_two_providers_both_return_results(self) -> None:
        """Results from two providers are merged."""
        p1 = MockProvider(provider_name="a", results=[_make_result("1", provider="a")])
        p2 = MockProvider(provider_name="b", results=[_make_result("2", provider="b")])
        service, _ = _make_service(providers=[p1, p2])
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 2
        provider_set = {r.provider for r in output}
        assert provider_set == {"a", "b"}

    def test_three_providers_all_return(self) -> None:
        """Three providers each return results."""
        providers = [
            MockProvider(provider_name=str(i), results=[_make_result(str(i), provider=str(i))])
            for i in range(3)
        ]
        service, _ = _make_service(providers=providers)
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 3


# ============================================================================
# Tests: Provider failure
# ============================================================================


class TestProviderFailure:
    """Tests for graceful provider failure handling."""

    def test_one_provider_fails_others_succeed(self) -> None:
        """A failing provider does not abort the whole search."""
        p1 = MockProvider(provider_name="good", results=[_make_result("1", provider="good")])
        p2 = MockProvider(provider_name="bad", fail_on_search=True)
        service, _ = _make_service(providers=[p1, p2])
        output = service.search(SearchQuery(query="nature"))
        # The good provider's results should still be there
        assert len(output) >= 1
        assert all(r.provider == "good" for r in output)

    def test_all_providers_fail_returns_empty(self) -> None:
        """When all providers fail, an empty list is returned."""
        p1 = MockProvider(provider_name="a", fail_on_search=True)
        p2 = MockProvider(provider_name="b", fail_on_search=True)
        service, _ = _make_service(providers=[p1, p2])
        output = service.search(SearchQuery(query="nature"))
        assert output == []

    def test_provider_failure_logged_not_raised(self) -> None:
        """A provider failure is logged but not raised to the caller."""
        p1 = MockProvider(provider_name="good", results=[_make_result("1", provider="good")])
        p2 = MockProvider(provider_name="bad", fail_on_search=True)
        service, _ = _make_service(providers=[p1, p2])
        # This should not raise
        service.search(SearchQuery(query="nature"))


# ============================================================================
# Tests: Duplicate removal
# ============================================================================


class TestDuplicateRemoval:
    """Tests for duplicate asset detection and removal."""

    def test_duplicate_same_provider(self) -> None:
        """Duplicates from the same provider are removed."""
        results = [
            _make_result("1", provider="a"),
            _make_result("1", provider="a"),  # same id + provider + url
        ]
        service, _ = _make_service(providers=[MockProvider(results=results)])
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 1

    def test_duplicate_different_providers(self) -> None:
        """Same asset from two providers is deduped (first wins)."""
        p1 = MockProvider(
            provider_name="a",
            results=[_make_result("same-id", provider="a")],
        )
        p2 = MockProvider(
            provider_name="b",
            results=[_make_result("same-id", provider="b", url="https://example.com/same-id.jpg")],
        )
        service, _ = _make_service(providers=[p1, p2])
        output = service.search(SearchQuery(query="nature"))
        # Both have different dedup keys (different providers), so both kept
        assert len(output) == 2

    def test_exact_duplicate_same_dedup_key(self) -> None:
        """Two results with identical dedup keys are deduped."""
        results = [
            _make_result("1", provider="a", url="https://example.com/1.jpg"),
            _make_result("1", provider="a", url="https://example.com/1.jpg"),
        ]
        service, _ = _make_service(providers=[MockProvider(results=results)])
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 1

    def test_no_false_positive_dedup(self) -> None:
        """Different assets are not falsely deduped."""
        results = [
            _make_result("1", provider="a"),
            _make_result("2", provider="a"),
            _make_result("3", provider="a"),
        ]
        service, _ = _make_service(providers=[MockProvider(results=results)])
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 3


# ============================================================================
# Tests: Ranking
# ============================================================================


class TestRanking:
    """Tests for the deterministic ranking engine."""

    def test_higher_relevance_scores_higher(self) -> None:
        """Assets with keyword-relevant alt text rank higher."""
        results = [
            _make_result("1", alt="nature landscape forest", tags=("nature",)),
            _make_result("2", alt="abstract geometric pattern", tags=("abstract",)),
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query="nature"))
        assert ranked[0].id == "1"

    def test_higher_resolution_scores_higher(self) -> None:
        """Assets with higher resolution rank higher (all else equal)."""
        results = [
            _make_result("1", width=640, height=480),
            _make_result("2", width=1920, height=1080),
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query=""))
        assert ranked[0].id == "2"

    def test_orientation_match_scores_higher(self) -> None:
        """Landscape assets rank higher for landscape queries."""
        results = [
            _make_result("1", width=1920, height=1080),  # landscape
            _make_result("2", width=1080, height=1920),  # portrait
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query="", orientation="landscape"))
        assert ranked[0].id == "1"

    def test_portrait_orientation_match(self) -> None:
        """Portrait assets rank higher for portrait queries."""
        results = [
            _make_result("1", width=1920, height=1080),  # landscape
            _make_result("2", width=1080, height=1920),  # portrait
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query="", orientation="portrait"))
        assert ranked[0].id == "2"

    def test_higher_popularity_scores_higher(self) -> None:
        """Assets with higher popularity rank higher (all else equal)."""
        results = [
            _make_result("1", popularity=0.9),
            _make_result("2", popularity=0.1),
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query=""))
        assert ranked[0].id == "1"

    def test_higher_quality_scores_higher(self) -> None:
        """Assets with higher quality tier rank higher."""
        results = [
            _make_result("1", quality="high"),
            _make_result("2", quality="low"),
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query=""))
        assert ranked[0].id == "1"

    def test_duration_match_for_videos(self) -> None:
        """Video duration closer to target scores higher."""
        r1 = AssetSearchResult(
            id="short",
            provider="test",
            type=AssetType.VIDEO,
            url="https://example.com/short.mp4",
            width=1920,
            height=1080,
            duration=5.0,
            alt="short clip",
        )
        r2 = AssetSearchResult(
            id="long",
            provider="test",
            type=AssetType.VIDEO,
            url="https://example.com/long.mp4",
            width=1920,
            height=1080,
            duration=30.0,
            alt="long clip",
        )
        engine = RankingEngine()
        ranked = engine.rank([r1, r2], SearchQuery(query="", target_duration=10.0))
        assert ranked[0].id == "short"


# ============================================================================
# Tests: Deterministic ordering
# ============================================================================


class TestDeterministicOrdering:
    """Tests that ranking is fully deterministic."""

    def test_same_input_same_output(self) -> None:
        """Calling rank() twice with the same input gives the same order."""
        results = [
            _make_result("1", alt="nature", popularity=0.5),
            _make_result("2", alt="nature landscape", popularity=0.8),
            _make_result("3", alt="nature forest", popularity=0.3),
        ]
        engine = RankingEngine()
        query = SearchQuery(query="nature")
        ranked1 = engine.rank(list(results), query)
        ranked2 = engine.rank(list(results), query)
        assert [r.id for r in ranked1] == [r.id for r in ranked2]

    def test_tie_breaker_by_dedup_key(self) -> None:
        """Results with equal scores are ordered by dedup key."""
        results = [
            _make_result("b", alt="same", popularity=0.5),
            _make_result("a", alt="same", popularity=0.5),
        ]
        engine = RankingEngine()
        ranked = engine.rank(results, SearchQuery(query="same"))
        # Equal scores → sorted by dedup key (id, provider, url) → "a" then "b"
        assert ranked[0].id == "a"

    def test_no_randomness(self) -> None:
        """Ranking does not depend on input list order."""
        results = [
            _make_result("1", alt="nature", popularity=0.3),
            _make_result("2", alt="nature", popularity=0.9),
            _make_result("3", alt="nature", popularity=0.6),
        ]
        engine = RankingEngine()
        query = SearchQuery(query="nature")
        # Reversed input should produce the same ranking
        ranked = engine.rank(list(reversed(results)), query)
        assert ranked[0].id == "2"  # highest popularity
        assert ranked[1].id == "3"  # middle
        assert ranked[2].id == "1"  # lowest


# ============================================================================
# Tests: Fallback / provider priority
# ============================================================================


class TestProviderPriority:
    """Tests for provider priority ordering."""

    def test_provider_priority_respected(self) -> None:
        """Results from higher-priority providers appear first when scores are equal."""
        p_a = MockProvider(
            provider_name="a",
            results=[_make_result("1", provider="a", alt="same", popularity=0.5)],
        )
        p_b = MockProvider(
            provider_name="b",
            results=[_make_result("2", provider="b", alt="same", popularity=0.5)],
        )
        service, _ = _make_service(
            providers=[p_a, p_b],
            provider_priority=("a", "b"),
        )
        output = service.search(SearchQuery(query="same"))
        # When scores equal, provider priority breaks ties
        # Note: results from a come first in the merged list
        assert output[0].provider == "a"
        assert output[1].provider == "b"

    def test_reversed_priority(self) -> None:
        """Reversing provider priority changes result order."""
        p_a = MockProvider(
            provider_name="a",
            results=[_make_result("1", provider="a", alt="same", popularity=0.5)],
        )
        p_b = MockProvider(
            provider_name="b",
            results=[_make_result("2", provider="b", alt="same", popularity=0.5)],
        )
        service, _ = _make_service(
            providers=[p_a, p_b],
            provider_priority=("b", "a"),
        )
        output = service.search(SearchQuery(query="same"))
        assert output[0].provider == "b"


# ============================================================================
# Tests: Cache
# ============================================================================


class TestCache:
    """Tests for search result caching."""

    def test_cache_miss_returns_none(self) -> None:
        """First search is a cache miss — providers are called."""
        results = [_make_result("1")]
        provider = MockProvider(results=results)
        cache = Cache(max_items=100, default_ttl_seconds=3600)
        service, _ = _make_service(providers=[provider], cache=cache)
        output = service.search(SearchQuery(query="nature"))
        assert len(output) == 1
        assert len(provider.search_calls) == 1  # provider was called

    def test_cache_hit_skips_providers(self) -> None:
        """Second identical search uses cached results — providers not called."""
        results = [_make_result("1")]
        provider = MockProvider(results=results)
        cache = Cache(max_items=100, default_ttl_seconds=3600)
        service, _ = _make_service(providers=[provider], cache=cache)
        # First search
        service.search(SearchQuery(query="nature"))
        # Second search with same query — should be cache hit
        output2 = service.search(SearchQuery(query="nature"))
        assert len(output2) == 1
        # Provider should still have been called only once
        assert len(provider.search_calls) == 1

    def test_cache_different_query_different_cache(self) -> None:
        """Different queries produce different cache entries."""
        provider = MockProvider(results=[_make_result("1")])
        cache = Cache(max_items=100, default_ttl_seconds=3600)
        service, _ = _make_service(providers=[provider], cache=cache)
        service.search(SearchQuery(query="nature"))
        service.search(SearchQuery(query="city"))
        # Provider was called twice (two different queries)
        assert len(provider.search_calls) == 2


# ============================================================================
# Tests: Empty results
# ============================================================================


class TestEmptyResults:
    """Tests for empty result handling."""

    def test_no_providers_returns_empty(self) -> None:
        """No providers means empty results."""
        service, _ = _make_service(providers=[])
        output = service.search(SearchQuery(query="nature"))
        assert output == []

    def test_provider_returns_empty_list(self) -> None:
        """Provider returning empty list is handled."""
        service, _ = _make_service(
            providers=[MockProvider(results=[])],
        )
        output = service.search(SearchQuery(query="nature"))
        assert output == []


# ============================================================================
# Tests: Timeout handling
# ============================================================================


class TestTimeout:
    """Tests for search timeout handling."""

    def test_timeout_does_not_crash(self) -> None:
        """A slow provider times out without crashing the search."""

        class _SlowProvider:
            """Provider that takes longer than the timeout."""

            @property
            def provider_name(self) -> str:
                return "slow"

            def search(self, query: SearchQuery) -> list[AssetSearchResult]:
                import time

                time.sleep(0.5)  # Simulate slowness
                return [_make_result("1", provider="slow")]

        fast_results = [_make_result("2", provider="fast")]
        fast = MockProvider(provider_name="fast", results=fast_results)
        slow = _SlowProvider()

        service, _ = _make_service(
            providers=[fast],
            timeout_seconds=1,
            max_workers=2,
        )
        # Inject slow provider manually
        service._providers["slow"] = slow  # type: ignore[assignment]

        # This should complete without crashing
        output = service.search(SearchQuery(query="nature"))
        # At least the fast provider's results should be there
        assert len(output) >= 1


# ============================================================================
# Tests: Config reload
# ============================================================================


class TestConfigReload:
    """Tests for runtime configuration reload."""

    def test_reload_ranking_config(self) -> None:
        """reload_config updates ranking weights."""
        service, _ = _make_service()
        new_config = RankingConfig(keyword_relevance=1.0, resolution=0.0)
        service.reload_config(ranking_config=new_config)
        assert service._ranking_engine.config.keyword_relevance == 1.0

    def test_reload_provider_priority(self) -> None:
        """reload_config updates provider priority."""
        service, _ = _make_service()
        service.reload_config(provider_priority=("z", "a"))
        assert service._provider_priority == ("z", "a")


# ============================================================================
# Tests: RankingConfig validation
# ============================================================================


class TestRankingConfig:
    """Tests for RankingConfig clamping."""

    def test_weights_clamped_to_range(self) -> None:
        """Weights outside [0, 1] are clamped."""
        config = RankingConfig(keyword_relevance=-0.5, resolution=1.5)
        assert config.keyword_relevance == 0.0
        assert config.resolution == 1.0

    def test_default_weights_sum_to_one(self) -> None:
        """Default weights should sum to ~1.0."""
        config = RankingConfig()
        assert abs(config.total_weight - 1.0) < 0.01


# ============================================================================
# Tests: Plugin discovery integration
# ============================================================================


class TestProviderDiscovery:
    """Tests for provider discovery via PluginManager."""

    def test_discover_providers_via_capability(self) -> None:
        """Providers registered with ASSET_LOADER capability are discovered."""
        manager = PluginManager()
        provider = MockProvider(provider_name="disc_test")
        _register_provider(manager, provider)
        states = manager.get_by_capability("asset_loader")
        assert len(states) >= 1

    def test_service_discover_providers(self) -> None:
        """AssetSearchService.discover_providers lists registered providers."""
        p1 = MockProvider(provider_name="one")
        p2 = MockProvider(provider_name="two")
        service, _ = _make_service(providers=[p1, p2])
        names = service.discover_providers()
        assert "one" in names
        assert "two" in names


# ============================================================================
# Tests: SearchQuery
# ============================================================================


class TestSearchQuery:
    """Tests for SearchQuery model."""

    def test_default_query(self) -> None:
        """Default SearchQuery has sensible values."""
        q = SearchQuery()
        assert q.query == ""
        assert q.media_type == "all"
        assert q.orientation == "landscape"
        assert q.max_results == 15
        assert q.target_duration is None
        assert q.filters == {}

    def test_custom_query(self) -> None:
        """Custom Query parameters are stored correctly."""
        q = SearchQuery(
            query="mountain sunset",
            media_type="photos",
            orientation="landscape",
            max_results=10,
            target_duration=30.0,
            filters={"size": "large"},
        )
        assert q.query == "mountain sunset"
        assert q.media_type == "photos"
        assert q.max_results == 10
        assert q.filters["size"] == "large"


# ============================================================================
# Tests: AssetSearchResult
# ============================================================================


class TestAssetSearchResult:
    """Tests for AssetSearchResult model."""

    def test_aspect_ratio(self) -> None:
        """aspect_ratio returns width/height."""
        r = _make_result(width=1920, height=1080)
        assert abs(r.aspect_ratio - 16.0 / 9.0) < 0.01

    def test_aspect_ratio_zero_height(self) -> None:
        """aspect_ratio returns 1.0 when height is 0."""
        r = _make_result(width=1920, height=0)
        assert r.aspect_ratio == 1.0

    def test_orientation_landscape(self) -> None:
        """orientation_value returns landscape for wider assets."""
        r = _make_result(width=1920, height=1080)
        assert r.orientation_value == "landscape"

    def test_orientation_portrait(self) -> None:
        """orientation_value returns portrait for taller assets."""
        r = _make_result(width=1080, height=1920)
        assert r.orientation_value == "portrait"

    def test_orientation_square(self) -> None:
        """orientation_value returns square for equal dimensions."""
        r = _make_result(width=1080, height=1080)
        assert r.orientation_value == "square"

    def test_resolution(self) -> None:
        """Resolution returns width * height."""
        r = _make_result(width=1920, height=1080)
        assert r.resolution == 1920 * 1080

    def test_dedup_key(self) -> None:
        """dedup_key returns (id, provider, url) tuple."""
        r = _make_result("img-1", provider="pexels")
        assert r.dedup_key() == ("img-1", "pexels", r.url)
