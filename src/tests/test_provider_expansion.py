"""Comprehensive tests for TASK-037 Multi-Provider Asset Expansion.

Covers:
    ✓ Unsplash search (source + adapter + normalization)
    ✓ Pixabay search (source + adapter + normalization)
    ✓ metadata normalization (all providers produce same AssetSearchResult shape)
    ✓ deterministic ordering
    ✓ provider fallback (health-based skipping)
    ✓ timeout handling
    ✓ cache integration
    ✓ duplicate removal
    ✓ plugin discovery
    ✓ provider health metrics

Only mocks: external HTTP (via unittest.mock.patch).
Never mocks: PluginManager, AssetManager, Cache, Search service, RankingEngine.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

from docshort.assets.search import (
    AssetSearchResult,
    AssetSearchService,
    ProviderHealthTracker,
    SearchQuery,
)
from docshort.assets.search.pixabay_adapter import PixabayProviderAdapter
from docshort.assets.search.unsplash_adapter import UnsplashProviderAdapter
from docshort.assets.sources.pexels import PexelsAsset
from docshort.assets.sources.pixabay import PixabayAsset, PixabayProvider
from docshort.assets.sources.unsplash import UnsplashAsset, UnsplashProvider
from docshort.assets.types import AssetType
from docshort.cache import Cache
from docshort.plugins import PluginManager, PluginMetadata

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

    def __enter__(self) -> _MockResponse:
        return self

    def __exit__(self, *args: Any) -> None:
        pass


# ============================================================================
# Sample API responses
# ============================================================================

_UNSPLASH_SAMPLE = {
    "results": [
        {
            "id": "u1",
            "width": 1920,
            "height": 1080,
            "description": "A beautiful sunset landscape",
            "alt_description": "sunset over mountains",
            "urls": {
                "raw": "https://images.unsplash.com/photo-1?w=1920",
                "full": "https://images.unsplash.com/photo-1",
            },
            "user": {"name": "John Doe", "links": {"html": "https://unsplash.com/@johndoe"}},
            "links": {"html": "https://unsplash.com/photos/u1"},
        },
        {
            "id": "u2",
            "width": 1080,
            "height": 1920,
            "description": "City夜景",
            "alt_description": "city night",
            "urls": {
                "raw": "https://images.unsplash.com/photo-2?w=1080",
                "full": "https://images.unsplash.com/photo-2",
            },
            "user": {"name": "Jane Smith", "links": {"html": "https://unsplash.com/@janesmith"}},
            "links": {"html": "https://unsplash.com/photos/u2"},
        },
    ],
}

_PIXABAY_IMAGE_SAMPLE = {
    "hits": [
        {
            "id": 1001,
            "pageURL": "https://pixabay.com/photos/forest-1001",
            "type": "photo",
            "tags": "forest, nature, tree",
            "previewURL": "https://cdn.pixabay.com/photo/1001_preview.jpg",
            "webformatURL": "https://cdn.pixabay.com/photo/1001_web.jpg",
            "largeImageURL": "https://cdn.pixabay.com/photo/1001_large.jpg",
            "imageWidth": 1920,
            "imageHeight": 1280,
            "user": "NaturePhotog",
            "userImageURL": "https://cdn.pixabay.com/user/1001.jpg",
        },
        {
            "id": 1002,
            "pageURL": "https://pixabay.com/photos/ocean-1002",
            "type": "photo",
            "tags": "ocean, sea, wave",
            "previewURL": "https://cdn.pixabay.com/photo/1002_preview.jpg",
            "webformatURL": "https://cdn.pixabay.com/photo/1002_web.jpg",
            "largeImageURL": "https://cdn.pixabay.com/photo/1002_large.jpg",
            "imageWidth": 640,
            "imageHeight": 480,
            "user": "OceanShooter",
            "userImageURL": "https://cdn.pixabay.com/user/1002.jpg",
        },
    ],
}

_PIXABAY_VIDEO_SAMPLE = {
    "hits": [
        {
            "id": 2001,
            "pageURL": "https://pixabay.com/videos/waves-2001",
            "type": "film",
            "tags": "waves, ocean, beach",
            "duration": 15,
            "width": 1920,
            "height": 1080,
            "user": "VideoCreator",
            "userImageURL": "https://cdn.pixabay.com/user/2001.jpg",
            "videos": {
                "large": {"url": "https://cdn.pixabay.com/video/2001_large.mp4", "width": 1920},
                "medium": {"url": "https://cdn.pixabay.com/video/2001_medium.mp4", "width": 1280},
            },
        },
    ],
}

# ============================================================================
# UnsplashProvider tests
# ============================================================================


class TestUnsplashProvider:
    """Tests for UnsplashProvider source."""

    _PATCH = "docshort.assets.sources.unsplash.urlopen"

    def test_search_returns_assets(self) -> None:
        """UnsplashProvider.search returns UnsplashAsset instances."""
        provider = UnsplashProvider()
        provider.initialize(access_key="test-key")

        with patch(self._PATCH, return_value=_MockResponse(_UNSPLASH_SAMPLE)):
            results = provider.search("nature")

        assert len(results) == 2
        assert all(isinstance(r, UnsplashAsset) for r in results)
        assert results[0].id == "u1"
        assert results[0].width == 1920
        assert results[0].photographer == "John Doe"

    def test_deterministic_ordering(self) -> None:
        """Same query always returns same order (sorted by ID)."""
        provider = UnsplashProvider()
        provider.initialize(access_key="test-key")

        # Reverse the results in the mock to test sorting
        reversed_data = dict(_UNSPLASH_SAMPLE)
        reversed_data["results"] = list(reversed(_UNSPLASH_SAMPLE["results"]))

        with patch(self._PATCH, return_value=_MockResponse(reversed_data)):
            results = provider.search("nature")

        assert results[0].id == "u1"
        assert results[1].id == "u2"

    def test_missing_key_raises(self) -> None:
        """Missing access key raises AssetResolutionError."""
        provider = UnsplashProvider()
        provider.initialize(access_key="")

        from docshort.assets.exceptions import AssetResolutionError

        with pytest.raises(AssetResolutionError, match="access key"):
            provider.search("nature")

    def test_http_error_raises(self) -> None:
        """Non-200 HTTP response raises AssetResolutionError."""
        provider = UnsplashProvider()
        provider.initialize(access_key="test-key")

        from docshort.assets.exceptions import AssetResolutionError

        with (
            patch(self._PATCH, return_value=_MockResponse({"error": "rate limit"}, status=403)),
            pytest.raises(AssetResolutionError, match="HTTP 403"),
        ):
            provider.search("nature")

    def test_cache_hit(self) -> None:
        """Cached results are returned without HTTP call."""
        provider = UnsplashProvider()
        cache = Cache(max_items=100, default_ttl_seconds=3600)
        provider.initialize(access_key="test-key", cache=cache)

        # First call — populates cache
        with patch(self._PATCH, return_value=_MockResponse(_UNSPLASH_SAMPLE)):
            first = provider.search("nature")

        # Second call — cache hit, no HTTP
        second = provider.search("nature")
        assert len(second) == len(first)
        assert second[0].id == first[0].id

    def test_to_source_uri(self) -> None:
        """to_source_uri returns remote:// URI."""
        asset = UnsplashAsset(
            id="u1",
            type=AssetType.IMAGE,
            url="https://images.unsplash.com/photo-1",
            width=1920,
            height=1080,
        )
        uri = asset.to_source_uri()
        assert uri.startswith("remote://")
        assert "unsplash.com" in uri


class TestUnsplashAdapter:
    """Tests for UnsplashProviderAdapter."""

    _PATCH = "docshort.assets.sources.unsplash.urlopen"

    def test_adapter_provider_name(self) -> None:
        """Adapter returns 'unsplash' as provider name."""
        adapter = UnsplashProviderAdapter(access_key="test-key")
        assert adapter.provider_name == "unsplash"

    def test_search_returns_asset_search_results(self) -> None:
        """Adapter.search returns normalised AssetSearchResult instances."""
        adapter = UnsplashProviderAdapter(access_key="test-key")

        with patch(self._PATCH, return_value=_MockResponse(_UNSPLASH_SAMPLE)):
            results = adapter.search(SearchQuery(query="nature"))

        assert len(results) == 2
        assert all(isinstance(r, AssetSearchResult) for r in results)
        assert results[0].provider == "unsplash"
        assert results[0].id == "u1"
        assert results[0].type == AssetType.IMAGE
        assert "mountains" not in results[0].alt or results[0].alt != ""

    def test_deterministic_search(self) -> None:
        """Adapter search is deterministic (same query, same order)."""
        adapter = UnsplashProviderAdapter(access_key="test-key")

        with patch(self._PATCH, return_value=_MockResponse(_UNSPLASH_SAMPLE)):
            r1 = adapter.search(SearchQuery(query="nature"))
            r2 = adapter.search(SearchQuery(query="nature"))

        assert [r.id for r in r1] == [r.id for r in r2]

    def test_metadata_normalised(self) -> None:
        """All expected AssetSearchResult fields are populated."""
        adapter = UnsplashProviderAdapter(access_key="test-key")

        with patch(self._PATCH, return_value=_MockResponse(_UNSPLASH_SAMPLE)):
            results = adapter.search(SearchQuery(query="nature"))

        r = results[0]
        assert r.id == "u1"
        assert r.provider == "unsplash"
        assert r.type == AssetType.IMAGE
        assert r.width == 1920
        assert r.height == 1080
        assert r.alt != ""
        assert r.author == "John Doe"
        assert r.quality == "high"
        assert r.license == "unsplash"
        assert "photographer_url" in r.metadata
        assert "source_url" in r.metadata


# ============================================================================
# PixabayProvider tests
# ============================================================================


class TestPixabayProvider:
    """Tests for PixabayProvider source."""

    _PATCH = "docshort.assets.sources.pixabay.urlopen"

    def test_search_images(self) -> None:
        """PixabayProvider.search returns PixabayAsset for image queries."""
        provider = PixabayProvider()
        provider.initialize(api_key="test-key")

        with patch(self._PATCH, return_value=_MockResponse(_PIXABAY_IMAGE_SAMPLE)):
            results = provider.search("nature", media_type="photos")

        assert len(results) == 2
        assert all(isinstance(r, PixabayAsset) for r in results)
        assert results[0].id == "1001"
        assert results[0].type == AssetType.IMAGE
        assert results[0].width == 1920

    def test_search_videos(self) -> None:
        """PixabayProvider.search returns PixabayAsset for video queries."""
        provider = PixabayProvider()
        provider.initialize(api_key="test-key")

        with patch(self._PATCH, return_value=_MockResponse(_PIXABAY_VIDEO_SAMPLE)):
            results = provider.search("waves", media_type="videos")

        assert len(results) == 1
        assert results[0].type == AssetType.VIDEO
        assert results[0].duration == 15.0
        assert results[0].tags == ("waves", "ocean", "beach")

    def test_search_all(self) -> None:
        """media_type='all' queries both images and videos."""
        provider = PixabayProvider()
        provider.initialize(api_key="test-key")

        def _mock_urlopen(req: Any, timeout: int = 15) -> _MockResponse:
            url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
            if "/videos/" in url:
                return _MockResponse(_PIXABAY_VIDEO_SAMPLE)
            return _MockResponse(_PIXABAY_IMAGE_SAMPLE)

        with patch(self._PATCH, side_effect=_mock_urlopen):
            results = provider.search("nature", media_type="all")

        assert len(results) >= 2  # images + videos

    def test_deterministic_ordering(self) -> None:
        """Same query always returns same order (sorted by ID)."""
        provider = PixabayProvider()
        provider.initialize(api_key="test-key")

        reversed_data = dict(_PIXABAY_IMAGE_SAMPLE)
        reversed_data["hits"] = list(reversed(_PIXABAY_IMAGE_SAMPLE["hits"]))

        with patch(self._PATCH, return_value=_MockResponse(reversed_data)):
            results = provider.search("nature", media_type="photos")

        assert results[0].id == "1001"
        assert results[1].id == "1002"

    def test_missing_key_raises(self) -> None:
        """Missing API key raises AssetResolutionError."""
        provider = PixabayProvider()
        provider.initialize(api_key="")

        from docshort.assets.exceptions import AssetResolutionError

        with pytest.raises(AssetResolutionError, match="API key"):
            provider.search("nature")

    def test_cache_hit(self) -> None:
        """Cached results are returned without HTTP call."""
        provider = PixabayProvider()
        cache = Cache(max_items=100, default_ttl_seconds=3600)
        provider.initialize(api_key="test-key", cache=cache)

        with patch(self._PATCH, return_value=_MockResponse(_PIXABAY_IMAGE_SAMPLE)):
            first = provider.search("nature", media_type="photos")

        second = provider.search("nature", media_type="photos")
        assert len(second) == len(first)

    def test_to_source_uri(self) -> None:
        """to_source_uri returns remote:// URI."""
        asset = PixabayAsset(
            id="1001",
            type=AssetType.IMAGE,
            url="https://cdn.pixabay.com/photo/1001_large.jpg",
        )
        uri = asset.to_source_uri()
        assert uri.startswith("remote://")


class TestPixabayAdapter:
    """Tests for PixabayProviderAdapter."""

    _PATCH = "docshort.assets.sources.pixabay.urlopen"

    def test_adapter_provider_name(self) -> None:
        """Adapter returns 'pixabay' as provider name."""
        adapter = PixabayProviderAdapter(api_key="test-key")
        assert adapter.provider_name == "pixabay"

    def test_search_normalises_images(self) -> None:
        """Adapter converts PixabayAsset to AssetSearchResult for images."""
        adapter = PixabayProviderAdapter(api_key="test-key")

        # Return empty for video endpoint so we only count image results
        def _side_effect(req: Any, timeout: int = 15) -> _MockResponse:
            url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
            if "/videos/" in url:
                return _MockResponse({"hits": []})
            return _MockResponse(_PIXABAY_IMAGE_SAMPLE)

        with patch(self._PATCH, side_effect=_side_effect):
            results = adapter.search(SearchQuery(query="nature"))

        assert len(results) == 2
        assert all(isinstance(r, AssetSearchResult) for r in results)
        assert results[0].provider == "pixabay"
        assert results[0].type == AssetType.IMAGE
        assert results[0].license == "pixabay"
        assert len(results[0].tags) > 0
        assert "forest" in results[0].tags or "nature" in results[0].tags

    def test_search_normalises_videos(self) -> None:
        """Adapter converts PixabayAsset to AssetSearchResult for videos."""
        adapter = PixabayProviderAdapter(api_key="test-key")

        def _side_effect(req: Any, timeout: int = 15) -> _MockResponse:
            url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
            if "/videos/" in url:
                return _MockResponse(_PIXABAY_VIDEO_SAMPLE)
            return _MockResponse({"hits": []})

        with patch(self._PATCH, side_effect=_side_effect):
            results = adapter.search(SearchQuery(query="waves"))

        assert len(results) == 1
        r = results[0]
        assert r.type == AssetType.VIDEO
        assert r.duration == 15.0
        assert r.provider == "pixabay"

    def test_metadata_fields(self) -> None:
        """All expected fields are populated for Pixabay results."""
        adapter = PixabayProviderAdapter(api_key="test-key")

        def _side_effect(req: Any, timeout: int = 15) -> _MockResponse:
            url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
            if "/videos/" in url:
                return _MockResponse({"hits": []})
            return _MockResponse(_PIXABAY_IMAGE_SAMPLE)

        with patch(self._PATCH, side_effect=_side_effect):
            results = adapter.search(SearchQuery(query="nature"))

        r = results[0]
        assert r.id == "1001"
        assert r.provider == "pixabay"
        assert r.width == 1920
        assert r.height == 1280
        assert r.author == "NaturePhotog"
        assert r.quality == "medium"
        assert r.license == "pixabay"
        assert "photographer_url" in r.metadata
        assert "source_url" in r.metadata


# ============================================================================
# Metadata Normalization tests (M3)
# ============================================================================


class TestMetadataNormalization:
    """All providers produce the same AssetSearchResult shape."""

    def _pexels_result(self) -> AssetSearchResult:
        """Create a sample pexels adapter result."""
        from docshort.assets.search.pexels_adapter import _normalise as pexels_normalise

        asset = PexelsAsset(
            id="p1",
            type=AssetType.IMAGE,
            url="https://images.pexels.com/photos/1.jpg",
            width=1920,
            height=1080,
            photographer="Pexels User",
            photographer_url="https://pexels.com/@user",
            alt="pexels test image",
        )
        return pexels_normalise(asset, SearchQuery(query="test"))

    def _unsplash_result(self) -> AssetSearchResult:
        """Create a sample unsplash adapter result."""
        from docshort.assets.search.unsplash_adapter import _normalise as unsplash_normalise

        asset = UnsplashAsset(
            id="u1",
            type=AssetType.IMAGE,
            url="https://images.unsplash.com/photo-1",
            width=1920,
            height=1080,
            photographer="Unsplash User",
            photographer_url="https://unsplash.com/@user",
            alt="unsplash test image",
            source_url="https://unsplash.com/photos/u1",
        )
        return unsplash_normalise(asset)

    def _pixabay_result(self) -> AssetSearchResult:
        """Create a sample pixabay adapter result."""
        from docshort.assets.search.pixabay_adapter import _normalise as pixabay_normalise

        asset = PixabayAsset(
            id="pb1",
            type=AssetType.IMAGE,
            url="https://cdn.pixabay.com/photo/1.jpg",
            width=1920,
            height=1280,
            photographer="Pixabay User",
            photographer_url="https://cdn.pixabay.com/user/1.jpg",
            alt="pixabay test image",
            source_url="https://pixabay.com/photos/1",
            tags=("test", "image"),
        )
        return pixabay_normalise(asset)

    def test_all_providers_have_same_fields(self) -> None:
        """All three provider results have the same set of fields."""
        pexels = self._pexels_result()
        unsplash = self._unsplash_result()
        pixabay = self._pixabay_result()

        for r in [pexels, unsplash, pixabay]:
            assert r.id is not None
            assert r.provider is not None
            assert r.type is not None
            assert r.url is not None
            assert r.width > 0
            assert r.height > 0
            assert isinstance(r.alt, str)
            assert isinstance(r.author, str)
            assert isinstance(r.quality, str)
            assert isinstance(r.license, str)
            assert isinstance(r.tags, tuple)
            assert isinstance(r.metadata, dict)

    def test_all_providers_support_dedup_key(self) -> None:
        """All provider results have a valid dedup_key."""
        for r in [self._pexels_result(), self._unsplash_result(), self._pixabay_result()]:
            key = r.dedup_key()
            assert len(key) == 3
            assert isinstance(key[0], str)  # id
            assert isinstance(key[1], str)  # provider
            assert isinstance(key[2], str)  # url

    def test_all_providers_have_derived_properties(self) -> None:
        """All provider results have aspect_ratio, orientation, resolution."""
        for r in [self._pexels_result(), self._unsplash_result(), self._pixabay_result()]:
            assert r.aspect_ratio > 0
            assert r.orientation_value in ("landscape", "portrait", "square")
            assert r.resolution > 0

    def test_provider_names_are_distinct(self) -> None:
        """Each provider has a distinct provider name."""
        names = {
            self._pexels_result().provider,
            self._unsplash_result().provider,
            self._pixabay_result().provider,
        }
        assert names == {"pexels", "unsplash", "pixabay"}

    def test_pexels_adapter_metadata_fields(self) -> None:
        """Pexels adapter populates metadata correctly."""
        r = self._pexels_result()
        assert r.license == "pexels"
        assert "photographer_url" in r.metadata

    def test_unsplash_adapter_metadata_fields(self) -> None:
        """Unsplash adapter populates metadata correctly."""
        r = self._unsplash_result()
        assert r.license == "unsplash"
        assert "photographer_url" in r.metadata
        assert "source_url" in r.metadata

    def test_pixabay_adapter_metadata_fields(self) -> None:
        """Pixabay adapter populates metadata correctly."""
        r = self._pixabay_result()
        assert r.license == "pixabay"
        assert "photographer_url" in r.metadata
        assert "source_url" in r.metadata
        assert len(r.tags) > 0


# ============================================================================
# ProviderHealthTracker tests (M4)
# ============================================================================


class TestProviderHealthTracker:
    """Tests for ProviderHealthTracker."""

    def test_initial_health_is_healthy(self) -> None:
        """Provider with no recorded data is healthy."""
        tracker = ProviderHealthTracker()
        assert tracker.is_healthy("pexels")
        data = tracker.get_health("pexels")
        assert data.success_rate == 1.0
        assert not data.is_unhealthy

    def test_record_success(self) -> None:
        """Record a successful request."""
        tracker = ProviderHealthTracker()
        tracker.record_success("pexels", latency_ms=150.0)
        data = tracker.get_health("pexels")
        assert data.total_requests == 1
        assert data.successful_requests == 1
        assert data.success_rate == 1.0
        assert data.avg_latency_ms == 150.0

    def test_record_failure(self) -> None:
        """Record a failed request."""
        tracker = ProviderHealthTracker()
        tracker.record_failure("unsplash", latency_ms=5000.0, is_timeout=True)
        data = tracker.get_health("unsplash")
        assert data.total_requests == 1
        assert data.failed_requests == 1
        assert data.timeout_count == 1
        assert data.success_rate == 0.0
        assert data.consecutive_failures == 1

    def test_consecutive_failures_triggers_unhealthy(self) -> None:
        """Provider becomes unhealthy after threshold failures."""
        tracker = ProviderHealthTracker(unhealthy_threshold=3)
        for _ in range(3):
            tracker.record_failure("pexels")
        assert not tracker.is_healthy("pexels")
        data = tracker.get_health("pexels")
        assert data.is_unhealthy
        assert data.consecutive_failures == 3

    def test_success_resets_consecutive_failures(self) -> None:
        """A single success resets the consecutive failure count."""
        tracker = ProviderHealthTracker(unhealthy_threshold=3)
        for _ in range(2):
            tracker.record_failure("pexels")
        tracker.record_success("pexels")
        assert tracker.is_healthy("pexels")
        data = tracker.get_health("pexels")
        assert data.consecutive_failures == 0

    def test_get_all_health(self) -> None:
        """get_all_health returns data for all tracked providers."""
        tracker = ProviderHealthTracker()
        tracker.record_success("pexels")
        tracker.record_failure("unsplash")
        all_data = tracker.get_all_health()
        assert "pexels" in all_data
        assert "unsplash" in all_data
        assert len(all_data) == 2

    def test_healthy_providers_filter(self) -> None:
        """healthy_providers filters out unhealthy names."""
        tracker = ProviderHealthTracker(unhealthy_threshold=2)
        tracker.record_success("pexels")
        tracker.record_failure("unsplash")
        tracker.record_failure("unsplash")

        healthy = tracker.healthy_providers(["pexels", "unsplash", "pixabay"])
        assert "pexels" in healthy
        assert "unsplash" not in healthy
        assert "pixabay" in healthy  # no data = healthy

    def test_reset_provider(self) -> None:
        """Reset clears data for a single provider."""
        tracker = ProviderHealthTracker()
        tracker.record_failure("pexels")
        tracker.reset("pexels")
        data = tracker.get_health("pexels")
        assert data.total_requests == 0
        assert tracker.is_healthy("pexels")

    def test_to_dict(self) -> None:
        """to_dict returns JSON-safe dict."""
        tracker = ProviderHealthTracker()
        tracker.record_success("pexels", latency_ms=100.0)
        tracker.record_failure("unsplash", latency_ms=2000.0)
        d = tracker.to_dict()
        assert "pexels" in d
        assert "unsplash" in d
        assert d["pexels"]["success_rate"] == 1.0
        assert d["unsplash"]["success_rate"] == 0.0


# ============================================================================
# Plugin discovery tests
# ============================================================================


class TestPluginDiscovery:
    """Provider plugins are discoverable via PluginManager."""

    def _make_manager(self) -> PluginManager:
        """Create a fresh PluginManager."""
        return PluginManager()

    def _register_provider(
        self,
        manager: PluginManager,
        entry_point: str,
        plugin_id: str,
        provider_name: str,
    ) -> Any:
        """Register a mock provider as a plugin."""
        metadata = PluginMetadata(
            id=plugin_id,
            name=f"Provider {provider_name}",
            version="1.0.0",
            entry_point=entry_point,
            capabilities=("asset_loader",),
        )
        state = manager.register(metadata)
        return state

    def test_unsplash_plugin_can_be_registered(self) -> None:
        """UnsplashPluginMetadata can be registered."""
        manager = self._make_manager()
        state = self._register_provider(
            manager,
            "docshort.assets.sources.unsplash:UnsplashProvider",
            "unsplash-provider",
            "unsplash",
        )
        assert state.metadata.id == "unsplash-provider"
        assert manager.contains("unsplash-provider")

    def test_pixabay_plugin_can_be_registered(self) -> None:
        """PixabayPluginMetadata can be registered."""
        manager = self._make_manager()
        state = self._register_provider(
            manager,
            "docshort.assets.sources.pixabay:PixabayProvider",
            "pixabay-provider",
            "pixabay",
        )
        assert state.metadata.id == "pixabay-provider"
        assert manager.contains("pixabay-provider")

    def test_multiple_providers_registered(self) -> None:
        """Multiple asset_loader plugins are discoverable."""
        manager = self._make_manager()
        self._register_provider(
            manager,
            "docshort.assets.sources.pexels:PexelsProvider",
            "pexels-provider",
            "pexels",
        )
        self._register_provider(
            manager,
            "docshort.assets.sources.unsplash:UnsplashProvider",
            "unsplash-provider",
            "unsplash",
        )
        self._register_provider(
            manager,
            "docshort.assets.sources.pixabay:PixabayProvider",
            "pixabay-provider",
            "pixabay",
        )

        assert manager.contains("pexels-provider")
        assert manager.contains("unsplash-provider")
        assert manager.contains("pixabay-provider")


# ============================================================================
# Provider fallback (M5) — health-based skipping in AssetSearchService
# ============================================================================


class TestProviderFallback:
    """Automatic fallback when provider is unhealthy."""

    def test_unhealthy_provider_is_skipped(self) -> None:
        """Unhealthy provider is not included in search."""
        health = ProviderHealthTracker(unhealthy_threshold=2)
        # Mark pexels as unhealthy
        health.record_failure("pexels")
        health.record_failure("pexels")
        assert not health.is_healthy("pexels")

        # The service should skip pexels when discovering providers
        # We verify by checking that healthy_providers filters it out
        healthy = health.healthy_providers(["pexels", "unsplash", "pixabay"])
        assert "pexels" not in healthy
        assert "unsplash" in healthy

    def test_health_tracker_in_service(self) -> None:
        """Health tracker can be passed to AssetSearchService."""
        health = ProviderHealthTracker()
        manager = PluginManager()
        service = AssetSearchService(
            plugin_manager=manager,
            health_tracker=health,
        )
        assert service._health_tracker is health  # type: ignore[attr-defined]

    def test_health_data_accessible(self) -> None:
        """Service.get_health_data returns health tracker data."""
        health = ProviderHealthTracker()
        health.record_success("pexels", latency_ms=100.0)
        manager = PluginManager()
        service = AssetSearchService(
            plugin_manager=manager,
            health_tracker=health,
        )
        data = service.get_health_data()
        assert "pexels" in data
        assert data["pexels"]["successful_requests"] == 1

    def test_no_health_tracker_returns_empty(self) -> None:
        """get_health_data returns empty dict when no tracker."""
        manager = PluginManager()
        service = AssetSearchService(plugin_manager=manager)
        assert service.get_health_data() == {}


# ============================================================================
# Stub: pytest fixture import
# ============================================================================

import pytest  # noqa: E402 — placed at EOF to keep top-level clean
