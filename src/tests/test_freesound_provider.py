"""Tests for the Freesound music provider and adapter (TASK-041).

Covers:
    ✓ search parsing (Freesound API v2 response shape)
    ✓ Token auth header
    ✓ duration filter construction
    ✓ deterministic ordering
    ✓ missing API key error
    ✓ HTTP error handling
    ✓ malformed JSON handling
    ✓ network error handling
    ✓ cache hit (no second HTTP call)
    ✓ remote:// source URI
    ✓ adapter normalization to AssetSearchResult

Only mocks: external HTTP (via unittest.mock.patch on urllib.urlopen).
Never mocks: Cache, provider internals.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import pytest

from docshort.assets.exceptions import AssetResolutionError
from docshort.assets.search import (
    AssetSearchResult,
    FreesoundProviderAdapter,
    SearchQuery,
)
from docshort.assets.sources import FreesoundAsset, FreesoundProvider
from docshort.assets.types import AssetType
from docshort.cache import Cache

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


# ============================================================================
# Sample API response (real Freesound v2 search shape)
# ============================================================================

_FREESOUND_SAMPLE = {
    "count": 2,
    "results": [
        {
            "id": 202,
            "name": "cinematic whoosh",
            "author": {"username": "sound_designer"},
            "license": "attribution",
            "duration": 8.2,
            "tags": ["cinematic", "whoosh"],
            "previews": {
                "preview-hq-mp3": "https://cdn.freesound.org/previews/202/preview-hq.mp3",
            },
        },
        {
            "id": 201,
            "name": "ambient forest pad",
            "author": {"username": "nature_audio"},
            "license": "cc0",
            "duration": 24.5,
            "tags": ["ambient", "forest", "pad"],
            "previews": {
                "preview-hq-mp3": "https://cdn.freesound.org/previews/201/preview-hq.mp3",
            },
        },
    ],
}


def _make_provider() -> FreesoundProvider:
    """Create a provider configured with a test API key."""
    provider = FreesoundProvider()
    provider.initialize(api_key="test-key")
    return provider


# ============================================================================
# Provider: basic search
# ============================================================================


class TestProviderSearch:
    """Search parses Freesound API responses correctly."""

    def test_search_returns_assets_sorted_by_id(self) -> None:
        """Results are parsed and sorted deterministically by ID."""
        provider = _make_provider()
        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = provider.search("ambient")

        assert len(results) == 2
        assert [a.id for a in results] == ["201", "202"]

        first = results[0]
        assert isinstance(first, FreesoundAsset)
        assert first.type == AssetType.MUSIC
        assert first.url == "https://cdn.freesound.org/previews/201/preview-hq.mp3"
        assert first.duration == 24.5
        assert first.name == "ambient forest pad"
        assert first.author == "nature_audio"
        assert first.license == "cc0"
        assert first.tags == ("ambient", "forest", "pad")
        assert first.source_url == "https://freesound.org/s/201/"

    def test_search_empty_results(self) -> None:
        """An empty results list returns no assets."""
        provider = _make_provider()
        with patch(_URLOPEN_TARGET, return_value=_MockResponse({"results": []})):
            results = provider.search("nothing")
        assert results == []

    def test_to_source_uri_uses_remote_scheme(self) -> None:
        """``to_source_uri`` wraps the preview URL in a remote:// URI."""
        provider = _make_provider()
        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = provider.search("ambient")
        assert results[0].to_source_uri() == (
            "remote://https://cdn.freesound.org/previews/201/preview-hq.mp3"
        )


# ============================================================================
# Provider: auth and query construction
# ============================================================================


class TestProviderAuthAndQuery:
    """Requests carry the Freesound Token auth header and filters."""

    def test_sends_token_auth_header(self) -> None:
        """The request carries ``Authorization: Token {api_key}``."""
        provider = _make_provider()
        captured: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            captured.append(req)
            return _MockResponse({"results": []})

        with patch(_URLOPEN_TARGET, side_effect=_capture):
            provider.search("pad")
        assert len(captured) == 1
        assert captured[0].headers.get("Authorization") == "Token test-key"

    def test_search_encodes_query(self) -> None:
        """The query string is URL-encoded."""
        provider = _make_provider()
        captured: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            captured.append(req)
            return _MockResponse({"results": []})

        with patch(_URLOPEN_TARGET, side_effect=_capture):
            provider.search("ambient pad")
        assert "query=ambient%20pad" in captured[0].full_url

    def test_duration_filter_included_when_given(self) -> None:
        """duration_min/max produce a ``duration:[lo TO hi]`` filter."""
        provider = _make_provider()
        captured: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            captured.append(req)
            return _MockResponse({"results": []})

        with patch(_URLOPEN_TARGET, side_effect=_capture):
            provider.search("pad", duration_min=5.0, duration_max=15.0)
        assert "duration:[5.0 TO 15.0]" in captured[0].full_url

    def test_duration_filter_omitted_without_bounds(self) -> None:
        """No filter parameter when neither bound is given."""
        provider = _make_provider()
        captured: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            captured.append(req)
            return _MockResponse({"results": []})

        with patch(_URLOPEN_TARGET, side_effect=_capture):
            provider.search("pad")
        assert "filter=" not in captured[0].full_url


# ============================================================================
# Provider: error handling
# ============================================================================


class TestProviderErrors:
    """Failures raise ``AssetResolutionError`` with useful messages."""

    def test_missing_api_key_raises(self) -> None:
        """Search without an API key raises immediately (no HTTP)."""
        provider = FreesoundProvider()
        with pytest.raises(AssetResolutionError, match="API key is not configured"):
            provider.search("pad")

    def test_http_error_raises(self) -> None:
        """Non-200 responses raise with the status code."""
        provider = _make_provider()
        with patch(_URLOPEN_TARGET, return_value=_MockResponse({}, status=500)):
            with pytest.raises(AssetResolutionError, match="HTTP 500"):
                provider.search("pad")

    def test_malformed_json_raises(self) -> None:
        """Invalid JSON raises ``AssetResolutionError``."""
        provider = _make_provider()

        class _BadResponse:
            status = 200

            def read(self) -> bytes:
                return b"not json"

        with patch(_URLOPEN_TARGET, return_value=_BadResponse()):
            with pytest.raises(AssetResolutionError, match="malformed JSON"):
                provider.search("pad")

    def test_network_error_raises(self) -> None:
        """URLError/OSError is wrapped as ``AssetResolutionError``."""
        provider = _make_provider()

        def _raise(_req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            raise OSError("connection refused")

        with patch(_URLOPEN_TARGET, side_effect=_raise):
            with pytest.raises(AssetResolutionError, match="request failed"):
                provider.search("pad")


# ============================================================================
# Provider: cache
# ============================================================================


class TestProviderCache:
    """Cached search results avoid a second HTTP call."""

    def test_cache_hit_skips_http(self) -> None:
        """A second identical search is served from the cache."""
        provider = _make_provider()
        provider._cache = Cache()
        calls: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            calls.append(req)
            return _MockResponse(_FREESOUND_SAMPLE)

        with patch(_URLOPEN_TARGET, side_effect=_capture):
            first = provider.search("pad")
            second = provider.search("pad")

        assert len(calls) == 1
        assert first == second

    def test_cache_key_includes_filters(self) -> None:
        """Different duration filters produce different cache entries."""
        provider = _make_provider()
        provider._cache = Cache()
        calls: list[Any] = []

        def _capture(req: Any, timeout: float) -> _MockResponse:  # noqa: ARG001
            calls.append(req)
            return _MockResponse(_FREESOUND_SAMPLE)

        with patch(_URLOPEN_TARGET, side_effect=_capture):
            provider.search("pad", duration_min=1.0, duration_max=5.0)
            provider.search("pad", duration_min=1.0, duration_max=5.0)
            provider.search("pad", duration_min=2.0, duration_max=6.0)

        assert len(calls) == 2


# ============================================================================
# Adapter
# ============================================================================


class TestAdapter:
    """The adapter normalises Freesound results into AssetSearchResult."""

    def test_provider_name(self) -> None:
        """``provider_name`` is ``"freesound"``."""
        adapter = FreesoundProviderAdapter(api_key="test-key")
        assert adapter.provider_name == "freesound"

    def test_search_normalises_results(self) -> None:
        """Raw Freesound assets become uniform ``AssetSearchResult``."""
        adapter = FreesoundProviderAdapter(api_key="test-key")
        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = adapter.search(SearchQuery(query="ambient", media_type="music"))

        assert len(results) == 2
        first = results[0]
        assert isinstance(first, AssetSearchResult)
        assert first.id == "201"
        assert first.provider == "freesound"
        assert first.type == AssetType.MUSIC
        assert first.duration == 24.5
        assert first.alt == "ambient forest pad"
        assert first.author == "nature_audio"
        assert first.license == "cc0"
        assert first.tags == ("ambient", "forest", "pad")
        assert first.metadata["source_url"] == "https://freesound.org/s/201/"

    def test_search_sorted_deterministically(self) -> None:
        """Adapter results keep the provider's deterministic ID order."""
        adapter = FreesoundProviderAdapter(api_key="test-key")
        with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
            results = adapter.search(SearchQuery(query="ambient"))
        assert [r.id for r in results] == ["201", "202"]

    def test_target_duration_becomes_filter(self) -> None:
        """``target_duration`` maps to a duration window around it."""
        adapter = FreesoundProviderAdapter(api_key="test-key")
        captured: list[float | None] = [None, None]

        original_search = FreesoundProvider.search

        def _spy(
            provider: Any,
            query: str,
            *,
            duration_min: float | None,
            duration_max: float | None,
            per_page: int,
        ) -> list[Any]:
            captured[0] = duration_min
            captured[1] = duration_max
            return original_search(provider, query, duration_min=duration_min, duration_max=duration_max, per_page=per_page)

        with patch.object(FreesoundProvider, "search", _spy):
            with patch(_URLOPEN_TARGET, return_value=_MockResponse(_FREESOUND_SAMPLE)):
                adapter.search(SearchQuery(query="pad", target_duration=10.0))

        assert captured == [5.0, 15.0]
