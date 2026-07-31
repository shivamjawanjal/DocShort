"""AssetSearchService — multi-provider search orchestration.

Discovers available asset providers through the plugin framework,
queries them concurrently, normalises results, removes duplicates,
and returns the best assets via the deterministic ranking engine.

Architecture::

    WorkflowEngine
         |
         v
    AssetSearchService
         |
         v
    PluginManager.get_by_capability("asset_loader")
         |
         v
    [ProviderA, ProviderB, ProviderC]  ← concurrent search
         |
         v
    merge + dedup + rank
         |
         v
    list[AssetSearchResult]
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from docshort.assets.search.health import ProviderHealthTracker
from docshort.assets.search.models import AssetSearchResult, RankingConfig, SearchQuery
from docshort.assets.search.provider_protocol import AssetProviderProtocol
from docshort.assets.search.ranking_engine import RankingEngine
from docshort.cache import Cache, compute_cache_key
from docshort.plugins import PluginManager

logger = logging.getLogger(__name__)

# Default provider priority (used when config doesn't specify)
_DEFAULT_PROVIDER_PRIORITY: tuple[str, ...] = (
    "pexels",
    "unsplash",
    "pixabay",
    "freesound",
    "ai_image",
)


class AssetSearchError(Exception):
    """Base exception for asset search errors."""


class AssetSearchService:
    """Search for assets across all available providers.

    Discovers providers via ``PluginManager.get_by_capability("asset_loader")``,
    searches them concurrently, removes duplicates, ranks results, and
    returns the best assets.

    The service is stateless beyond its configuration.  Thread-safe for
    concurrent searches (each search creates its own executor).

    When a ``health_tracker`` is configured, unhealthy providers are
    automatically skipped (fallback) and health metrics are recorded
    for every search call.

    Usage::

        service = AssetSearchService(plugin_manager, cache=Cache())
        results = service.search(SearchQuery(query="nature"))
    """

    def __init__(  # noqa: D107
        self,
        plugin_manager: PluginManager,
        cache: Cache | None = None,
        ranking_config: RankingConfig | None = None,
        provider_priority: tuple[str, ...] | None = None,
        max_workers: int = 4,
        timeout_seconds: int = 30,
        max_assets: int = 50,
        health_tracker: ProviderHealthTracker | None = None,
    ) -> None:
        self._plugin_manager: PluginManager = plugin_manager
        self._cache: Cache | None = cache
        self._ranking_engine: RankingEngine = RankingEngine(config=ranking_config)
        self._provider_priority: tuple[str, ...] = provider_priority or _DEFAULT_PROVIDER_PRIORITY
        self._max_workers: int = max_workers
        self._timeout_seconds: int = timeout_seconds
        self._max_assets: int = max_assets
        self._health_tracker: ProviderHealthTracker | None = health_tracker

        # Lazy-loaded provider cache
        self._providers_lock: threading.Lock = threading.Lock()
        self._providers: dict[str, AssetProviderProtocol] | None = None

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    def reload_config(
        self,
        *,
        ranking_config: RankingConfig | None = None,
        provider_priority: tuple[str, ...] | None = None,
        max_workers: int | None = None,
        timeout_seconds: int | None = None,
        max_assets: int | None = None,
    ) -> None:
        """Update service configuration at runtime.

        Args:
            ranking_config:    New ranking weights.
            provider_priority: New provider priority order.
            max_workers:       New parallelism limit.
            timeout_seconds:   New per-provider timeout.
            max_assets:        New maximum assets to return.

        """
        if ranking_config is not None:
            self._ranking_engine.reload_config(ranking_config)
        if provider_priority is not None:
            self._provider_priority = provider_priority
        if max_workers is not None:
            self._max_workers = max_workers
        if timeout_seconds is not None:
            self._timeout_seconds = timeout_seconds
        if max_assets is not None:
            self._max_assets = max_assets

        # Invalidate provider cache so next search re-discovers
        with self._providers_lock:
            self._providers = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        """Search all available providers and return ranked results.

        Pipeline:
            1. Check cache (if enabled).
            2. Discover providers via plugin manager.
            3. Search each provider concurrently.
            4. Merge and normalise results.
            5. Remove duplicates.
            6. Rank results deterministically.
            7. Cache the results (if enabled).
            8. Return top-N results.

        Args:
            query: Normalised search parameters.

        Returns:
            List of ``AssetSearchResult`` sorted by rank (best first).

        """
        # 1. Check cache
        cached = self._check_cache(query)
        if cached is not None:
            return cached

        # 2. Discover providers
        providers = self._get_providers()

        # 3. Search concurrently
        raw_results = self._search_all(providers, query)

        # 4. Merge all results into a single list
        merged: list[AssetSearchResult] = []
        for provider_results in raw_results:
            merged.extend(provider_results)

        # 5. Remove duplicates
        merged = self._deduplicate(merged)

        # 6. Rank
        ranked = self._ranking_engine.rank(merged, query, self._provider_priority)

        # 7. Cache
        self._store_cache(query, ranked)

        # 8. Return top-N
        return ranked[: self._max_assets]

    def discover_providers(self) -> list[str]:
        """Return the names of all discovered asset providers.

        Returns:
            Sorted list of provider names.

        """
        providers = self._get_providers()
        return sorted(providers.keys())

    def register_provider(self, provider: AssetProviderProtocol) -> None:
        """Register a provider instance directly.

        Providers are normally discovered via the plugin framework,
        but configured adapters (e.g. a Freesound adapter carrying an
        API key) can be injected at runtime.  Registered providers
        participate in searches, ranking priority, and cache keys
        exactly like plugin-discovered ones.

        Args:
            provider: A provider satisfying ``AssetProviderProtocol``.

        """
        with self._providers_lock:
            if self._providers is None:
                self._providers = {}
            self._providers[provider.provider_name] = provider

    def get_health_data(self) -> dict[str, Any]:
        """Return health metrics for all tracked providers.

        Returns:
            Dict of ``{provider_name: {health_field: value}}`` from
            the health tracker, or an empty dict if no tracker is configured.

        """
        if self._health_tracker is not None:
            return self._health_tracker.to_dict()
        return {}

    # ------------------------------------------------------------------
    # Provider discovery
    # ------------------------------------------------------------------

    def _get_providers(self) -> dict[str, AssetProviderProtocol]:
        """Discover providers via plugin manager, cached after first call.

        Returns:
            Dict mapping provider name to provider instance, ordered
            by ``_provider_priority``.

        """
        with self._providers_lock:
            if self._providers is not None:
                return self._providers

            providers: dict[str, AssetProviderProtocol] = {}

            # Query plugin manager for ASSET_LOADER capability
            plugin_states = self._plugin_manager.get_by_capability("asset_loader")

            for state in plugin_states:
                instance = state.instance
                if instance is None or not isinstance(instance, AssetProviderProtocol):
                    continue
                try:
                    name = instance.provider_name
                    providers[name] = instance
                except Exception:
                    logger.exception("Failed to read provider_name from %s", state.metadata.id)

            # If no plugin-based providers found, create default Pexels one
            if not providers:
                pexels = self._create_default_pexels()
                if pexels is not None:
                    providers["pexels"] = pexels

            # Filter out unhealthy providers (automatic fallback)
            if self._health_tracker is not None:
                healthy_names = self._health_tracker.healthy_providers(list(providers.keys()))
                if len(healthy_names) < len(providers):
                    logger.debug(
                        "Skipping unhealthy providers: %s",
                        set(providers.keys()) - set(healthy_names),
                    )
                providers = {n: providers[n] for n in healthy_names}

            self._providers = providers
            return providers

    def _create_default_pexels(self) -> AssetProviderProtocol | None:
        """Create a default PexelsProviderAdapter if Pexels config is available.

        Returns:
            A ``PexelsProviderAdapter`` or ``None`` if no API key.

        """
        # Try to get Pexels API key from config
        api_key = self._get_pexels_api_key()
        if not api_key:
            logger.debug("No Pexels API key available — skipping default provider")
            return None

        from docshort.assets.search.pexels_adapter import PexelsProviderAdapter

        return PexelsProviderAdapter(api_key=api_key, cache=self._cache)

    @staticmethod
    def _get_pexels_api_key() -> str:
        """Attempt to read the Pexels API key from the environment."""
        import os

        return os.environ.get("PEXELS_API_KEY", "")

    # ------------------------------------------------------------------
    # Concurrent search
    # ------------------------------------------------------------------

    def _search_all(
        self,
        providers: dict[str, AssetProviderProtocol],
        query: SearchQuery,
    ) -> list[list[AssetSearchResult]]:
        """Search all providers concurrently.

        Args:
            providers: Dict of provider_name → provider instance.
            query:     The search query.

        Returns:
            List of result lists, one per provider in priority order.

        """
        # Order providers by priority, then name
        ordered = self._order_providers(providers)

        if not ordered:
            return []

        results: list[list[AssetSearchResult]] = []
        results_lock = threading.Lock()

        def _search_one(
            name: str,
            provider: AssetProviderProtocol,
        ) -> None:
            """Search a single provider and append results."""
            start = time.monotonic()
            try:
                provider_results = provider.search(query)
                elapsed = (time.monotonic() - start) * 1000
                with results_lock:
                    results.append(provider_results)
                logger.debug(
                    "Provider '%s' returned %d result(s) for query '%s' in %.0fms",
                    name,
                    len(provider_results),
                    query.query,
                    elapsed,
                )
                if self._health_tracker is not None:
                    self._health_tracker.record_success(name, elapsed)
            except Exception:
                elapsed = (time.monotonic() - start) * 1000
                # ponytail: provider failure — continue with remaining providers
                logger.warning(
                    "Provider '%s' failed for query '%s' after %.0fms — skipping",
                    name,
                    query.query,
                    elapsed,
                    exc_info=True,
                )
                if self._health_tracker is not None:
                    # ponytail: no timeout detection, treat all failures the same
                    self._health_tracker.record_failure(name, elapsed)

        with ThreadPoolExecutor(max_workers=min(self._max_workers, len(ordered))) as executor:
            futures = {
                executor.submit(_search_one, name, provider): name for name, provider in ordered
            }
            # Wait for all futures with a per-provider timeout
            # ponytail: global timeout, per-provider timeout config if needed
            for future in as_completed(
                futures,
                timeout=self._timeout_seconds * len(ordered) if self._timeout_seconds else None,
            ):
                with contextlib.suppress(Exception):
                    future.result()

        return results

    def _order_providers(
        self,
        providers: dict[str, AssetProviderProtocol],
    ) -> list[tuple[str, AssetProviderProtocol]]:
        """Return providers sorted by priority, then name.

        Providers listed in ``_provider_priority`` come first (in that
        order).  Unknown providers are appended alphabetically.

        Args:
            providers: Dict of provider_name → provider instance.

        Returns:
            Ordered list of ``(name, provider)`` tuples.

        """
        ordered: list[tuple[str, AssetProviderProtocol]] = []
        seen: set[str] = set()

        for name in self._provider_priority:
            if name in providers:
                ordered.append((name, providers[name]))
                seen.add(name)

        # Append any remaining providers alphabetically
        for name in sorted(providers.keys()):
            if name not in seen:
                ordered.append((name, providers[name]))

        return ordered

    # ------------------------------------------------------------------
    # Deduplication
    # ------------------------------------------------------------------

    @staticmethod
    def _deduplicate(
        results: list[AssetSearchResult],
    ) -> list[AssetSearchResult]:
        """Remove duplicate assets based on dedup_key.

        When multiple results share the same dedup key, the first
        occurrence (by original list order, which reflects provider
        priority) is kept.

        Args:
            results: List of search results from all providers.

        Returns:
            A new list with duplicates removed.

        """
        seen: set[tuple[str, str, str]] = set()
        deduped: list[AssetSearchResult] = []
        for result in results:
            key = result.dedup_key()
            if key not in seen:
                seen.add(key)
                deduped.append(result)
        return deduped

    # ------------------------------------------------------------------
    # Cache
    # ------------------------------------------------------------------

    def _check_cache(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult] | None:
        """Return cached results for *query*, or ``None`` on miss.

        The cache key incorporates the query parameters and the set of
        available provider names so that adding/removing a provider
        invalidates the cache.
        """
        if self._cache is None:
            return None

        provider_names = sorted(self._discover_provider_names())
        cache_input = self._build_cache_input(query, provider_names)
        cache_key = compute_cache_key(cache_input, namespace="asset_search")

        cached: Any = self._cache.get(cache_key)
        if cached is not None and isinstance(cached, list):
            # Deserialise from dicts
            try:
                return [_dict_to_result(item) for item in cached]
            except (KeyError, ValueError, TypeError):
                logger.debug("Cache entry corrupted — treating as miss")
                self._cache.remove(cache_key)
                return None
        return None

    def _store_cache(
        self,
        query: SearchQuery,
        results: list[AssetSearchResult],
    ) -> None:
        """Store *results* in the cache for *query*."""
        if self._cache is None:
            return

        provider_names = sorted(self._discover_provider_names())
        cache_input = self._build_cache_input(query, provider_names)
        cache_key = compute_cache_key(cache_input, namespace="asset_search")

        # Serialise to dicts for cache storage
        serialised = [_result_to_dict(r) for r in results]
        # ponytail: fixed 300s TTL, configurable if cache-pressure arises
        self._cache.put(cache_key, serialised, ttl_seconds=300)

    @staticmethod
    def _build_cache_input(
        query: SearchQuery,
        provider_names: list[str],
    ) -> str:
        """Build a deterministic cache input string."""
        parts = [
            f"q={query.query}",
            f"mt={query.media_type}",
            f"or={query.orientation}",
            f"mr={query.max_results}",
            f"td={query.target_duration or ''}",
            f"prov={','.join(provider_names)}",
        ]
        return "|".join(parts)

    def _discover_provider_names(self) -> set[str]:
        """Return the set of provider names (from plugins + registered + default)."""
        names: set[str] = set()

        # From plugin manager
        plugin_states = self._plugin_manager.get_by_capability("asset_loader")
        for state in plugin_states:
            instance = state.instance
            if instance is not None and isinstance(instance, AssetProviderProtocol):
                with contextlib.suppress(Exception):
                    names.add(instance.provider_name)

        # From directly registered providers
        if self._providers is not None:
            names.update(self._providers.keys())

        # Always include "pexels" as it may be injected as default
        names.add("pexels")
        return names


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------


def _result_to_dict(result: AssetSearchResult) -> dict[str, Any]:
    """Serialize an ``AssetSearchResult`` to a JSON-safe dict."""
    return {
        "id": result.id,
        "provider": result.provider,
        "type": result.type.value,
        "url": result.url,
        "width": result.width,
        "height": result.height,
        "duration": result.duration,
        "alt": result.alt,
        "author": result.author,
        "checksum": result.checksum,
        "popularity": result.popularity,
        "quality": result.quality,
        "license": result.license,
        "created_at": result.created_at,
        "tags": list(result.tags),
        "metadata": dict(result.metadata),
    }


def _dict_to_result(data: dict[str, Any]) -> AssetSearchResult:
    """Deserialize a dict back to an ``AssetSearchResult``."""
    from docshort.assets.types import AssetType

    return AssetSearchResult(
        id=str(data["id"]),
        provider=str(data["provider"]),
        type=AssetType(data["type"]),
        url=str(data["url"]),
        width=int(data.get("width", 0)),
        height=int(data.get("height", 0)),
        duration=float(data["duration"]) if data.get("duration") is not None else None,
        alt=str(data.get("alt", "")),
        author=str(data.get("author", "")),
        checksum=str(data.get("checksum", "")),
        popularity=float(data.get("popularity", 0.0)),
        quality=str(data.get("quality", "medium")),
        license=str(data.get("license", "")),
        created_at=str(data.get("created_at", "")),
        tags=tuple(str(t) for t in data.get("tags", ())),
        metadata=dict(data.get("metadata", {})),
    )
