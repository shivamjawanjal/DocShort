"""Tests for AssetSearchService music flow (TASK-041 M2/M3).

Covers:
    ✓ register_provider (runtime provider injection)
    ✓ discover_providers includes registered freesound provider
    ✓ media_type="music" search returns ranked music results
    ✓ provider priority ordering includes "freesound"
    ✓ failing provider is skipped without raising
    ✓ cache key includes registered provider names

Only mocks: external HTTP (via unittest.mock.patch).
Never mocks: PluginManager, Cache, Search service, RankingEngine.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

from docshort.assets.search import (
    AssetProviderProtocol,
    AssetSearchResult,
    AssetSearchService,
    FreesoundProviderAdapter,
    SearchQuery,
)
from docshort.assets.types import AssetType
from docshort.cache import Cache
from docshort.plugins import PluginManager

_URLOPEN_TARGET = "docshort.assets.sources.freesound.urlopen"

# ============================================================================
# Mock HTTP response helper
# ============================================================================


class _MockResponse:
    """Simulates an ``http.client.HTTPResponse`` for testing."""

    def __init__(self, data: dict[str, Any], status: int = 200) -> None:
        self._data = json.dumps(data).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._data


_FREESOUND_SAMPLE = {
    "count": 2,
    "results": [
        {
            "id": 301,
            "name": "calm piano loop",
            "author": {"username": "piano_studio"},
            "license": "cc0",
            "duration": 18.5,
            "tags": ["piano", "calm"],
            "previews": {
                "preview-hq-mp3": "https://cdn.freesound.org/previews/301/preview-hq.mp3",
            },
        },
        {
            "id": 302,
            "name": "upbeat synth groove",
            "author": {"username": "synth_lab"},
            "license": "ccby",
            "duration": 24.0,
            "tags": ["synth", "upbeat"],
            "previews": {
                "preview-hq-mp3": "https://cdn.freesound.org/previews/302/preview-hq.mp3",
            },
        },
    ],
}


# ============================================================================
# Mock provider (for priority/failure tests)
# ============================================================================


class _NamedProvider:
    """A minimal protocol-compliant provider for ordering/failure tests."""

    def __init__(self, provider_name: str, fail: bool = False) -> None:
        self._provider_name = provider_name
        self._fail = fail

    @property
    def provider_name(self) -> str:
        return self._provider_name

    def search(self, query: SearchQuery) -> list[AssetSearchResult]:
        if self._fail:
            raise RuntimeError(f"Provider '{self._provider_name}' failed")
        return []


def _make_service() -> tuple[AssetSearchService, PluginManager]:
    """Create a service with an empty plugin manager."""
    manager = PluginManager()
    service = AssetSearchService(plugin_manager=manager, cache=Cache())
    return service, manager


# ============================================================================
# register_provider
# ============================================================================


class TestRegisterProvider:
    """Runtime provider injection."""

    def test_register_provider_appears_in_discovery(self) -> None:
        """A registered adapter is reported by ``discover_providers()``."""
        service, _ = _make_service()
        adapter = FreesoundProviderAdapter(api_key="test-key")
        service.register_provider(adapter)
        assert "freesound" in service.discover_providers()

    def test_register_provider_used_for_search(self) -> None:
        """A registered adapter actually serves searches."""
        service, _ = _make_service()
        service.register_provider(FreesoundProviderAdapter(api_key="test-key"))

        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = service.search(
                SearchQuery(query="piano", media_type="music", target_duration=20.0)
            )

        assert len(results) == 2
        assert all(r.type == AssetType.MUSIC for r in results)
        assert all(r.provider == "freesound" for r in results)

    def test_register_provider_duplicate_name_overwrites(self) -> None:
        """Registering the same provider name replaces the earlier entry."""
        service, _ = _make_service()
        service.register_provider(_NamedProvider("dup"))
        service.register_provider(_NamedProvider("dup"))
        assert service.discover_providers() == ["dup"]

    def test_register_provider_participates_in_cache_key(self) -> None:
        """Registered provider names are part of the cache input."""
        service, _ = _make_service()
        service.register_provider(FreesoundProviderAdapter(api_key="test-key"))
        names = service._discover_provider_names()
        assert "freesound" in names
        assert "pexels" in names  # default fallback marker always present


# ============================================================================
# Music search through the service
# ============================================================================


class TestMusicSearch:
    """The service searches music providers end-to-end."""

    def test_search_returns_music_results_ranked(self) -> None:
        """Music results are returned ranked best-first."""
        service, _ = _make_service()
        service.register_provider(FreesoundProviderAdapter(api_key="test-key"))

        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = service.search(
                SearchQuery(query="piano", media_type="music", target_duration=20.0)
            )

        assert len(results) == 2
        assert results[0].id == "301"  # closest to target duration (18.5 vs 24.0)
        assert results[0].duration == 18.5

    def test_search_empty_provider_returns_empty(self) -> None:
        """A provider with no matches yields an empty result list."""
        service, _ = _make_service()
        service.register_provider(FreesoundProviderAdapter(api_key="test-key"))

        with patch(_URLOPEN_TARGET, return_value=_MockResponse({"results": []})):
            results = service.search(SearchQuery(query="nothing", media_type="music"))
        assert results == []

    def test_failing_provider_skipped(self) -> None:
        """A failing provider is skipped; healthy providers still serve."""
        service, _ = _make_service()
        service.register_provider(_NamedProvider("broken", fail=True))
        service.register_provider(FreesoundProviderAdapter(api_key="test-key"))

        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = service.search(
                SearchQuery(query="piano", media_type="music", target_duration=20.0)
            )

        assert len(results) == 2
        assert all(r.provider == "freesound" for r in results)

    def test_search_cache_hit_skips_http(self) -> None:
        """A cached music search does not call the provider again."""
        service, _ = _make_service()
        service.register_provider(FreesoundProviderAdapter(api_key="test-key"))
        calls: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            calls.append(req)
            return _MockResponse(_FREESOUND_SAMPLE)

        query = SearchQuery(query="piano", media_type="music", target_duration=20.0)
        with patch(_URLOPEN_TARGET, side_effect=_capture):
            first = service.search(query)
            second = service.search(query)

        assert len(calls) == 1
        assert first == second


# ============================================================================
# Provider priority
# ============================================================================


class TestProviderPriority:
    """The default priority order includes Freesound."""

    def test_freesound_before_ai_image(self) -> None:
        """Default priority places freesound before the ai_image placeholder."""
        service, _ = _make_service()
        priority = service._provider_priority
        assert "freesound" in priority
        assert priority.index("freesound") < priority.index("ai_image")

    def test_order_providers_respects_priority(self) -> None:
        """Registered providers are ordered by priority, then name."""
        service, _ = _make_service()
        service.register_provider(_NamedProvider("zzz"))
        service.register_provider(_NamedProvider("freesound"))
        service.register_provider(_NamedProvider("pexels"))

        ordered = service._order_providers(service._get_providers())
        names = [name for name, _ in ordered]
        assert names == ["pexels", "freesound", "zzz"]
