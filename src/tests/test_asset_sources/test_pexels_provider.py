"""Tests for PexelsProvider (TASK-035 M2).

Tests mock external HTTP only; the provider itself is production code.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.assets.exceptions import AssetResolutionError
from docshort.assets.sources import PexelsAsset, PexelsProvider
from docshort.assets.types import AssetType
from docshort.cache import Cache

# ---------------------------------------------------------------------------
# Sample Pexels API responses (truncated, representative)
# ---------------------------------------------------------------------------

_SAMPLE_PHOTO_RESPONSE: dict[str, Any] = {
    "page": 1,
    "per_page": 15,
    "photos": [
        {
            "id": 2014422,
            "width": 3024,
            "height": 4032,
            "url": "https://www.pexels.com/photo/example-2014422/",
            "photographer": "John Doe",
            "photographer_url": "https://www.pexels.com/@johndoe",
            "alt": "A beautiful nature scene",
            "src": {
                "original": "https://images.pexels.com/photos/2014422/pexels-photo-2014422.jpeg",
            },
        },
        {
            "id": 2014423,
            "width": 1920,
            "height": 1080,
            "url": "https://www.pexels.com/photo/example-2014423/",
            "photographer": "Jane Smith",
            "photographer_url": "https://www.pexels.com/@janesmith",
            "alt": "Urban landscape",
            "src": {
                "original": "https://images.pexels.com/photos/2014423/pexels-photo-2014423.jpeg",
            },
        },
    ],
    "total_results": 2,
}

_SAMPLE_VIDEO_RESPONSE: dict[str, Any] = {
    "page": 1,
    "per_page": 15,
    "videos": [
        {
            "id": 8987412,
            "width": 1920,
            "height": 1080,
            "url": "https://www.pexels.com/video/example-8987412/",
            "duration": 15.0,
            "user": {
                "name": "Video Creator",
                "url": "https://www.pexels.com/@videocreator",
            },
            "video_files": [
                {
                    "id": 12345,
                    "quality": "hd",
                    "file_type": "video/mp4",
                    "width": 1920,
                    "height": 1080,
                    "link": "https://player.vimeo.com/external/8987412.hd.mp4",
                },
                {
                    "id": 12346,
                    "quality": "sd",
                    "file_type": "video/mp4",
                    "width": 854,
                    "height": 480,
                    "link": "https://player.vimeo.com/external/8987412.sd.mp4",
                },
            ],
        },
    ],
    "total_results": 1,
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_response(
    data: dict[str, Any],
    status: int = 200,
) -> MagicMock:
    """Build a fake ``http.client.HTTPResponse`` object."""
    body = json.dumps(data).encode("utf-8")
    resp = MagicMock()
    resp.status = status
    resp.read.return_value = body
    resp.__enter__.return_value = resp
    return resp


# ============================================================================
# Tests
# ============================================================================


class TestPexelsProviderInit:
    """Provider construction and initialisation."""

    def test_zero_arg_constructor(self) -> None:
        """PluginLoader requires a zero-arg constructor."""
        provider = PexelsProvider()
        assert provider._api_key is None
        assert provider._cache is None

    def test_initialize_sets_api_key_and_cache(self) -> None:
        """``initialize`` stores the API key and cache reference."""
        provider = PexelsProvider()
        cache = Cache(max_items=100)
        provider.initialize(api_key="test-key-123", cache=cache)
        assert provider._api_key == "test-key-123"
        assert provider._cache is cache


class TestPexelsProviderSearchErrors:
    """Error handling during search."""

    def test_search_without_api_key_raises_error(self) -> None:
        """Missing API key should raise ``AssetResolutionError``."""
        provider = PexelsProvider()
        with pytest.raises(AssetResolutionError, match="API key is not configured"):
            provider.search("nature")

    def test_http_error_raises_asset_resolution_error(self) -> None:
        """HTTP 4xx/5xx should be wrapped in ``AssetResolutionError``."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response({}, status=401)

            with pytest.raises(AssetResolutionError, match="HTTP 401"):
                provider.search("nature")

    def test_malformed_json_raises_asset_resolution_error(self) -> None:
        """Non-JSON response should raise ``AssetResolutionError``."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            resp = MagicMock()
            resp.status = 200
            resp.read.return_value = b"not-json{{{"
            resp.__enter__.return_value = resp
            mock_urlopen.return_value = resp

            with pytest.raises(AssetResolutionError, match="malformed JSON"):
                provider.search("nature")

    def test_network_error_raises_asset_resolution_error(self) -> None:
        """Connection error should be wrapped in ``AssetResolutionError``."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.side_effect = OSError("Connection refused")

            with pytest.raises(AssetResolutionError, match="Connection refused"):
                provider.search("nature")


class TestPexelsProviderPhotoSearch:
    """Photo search functionality."""

    def test_search_photos_returns_pexels_assets(self) -> None:
        """``search`` with ``media_type="photos"`` returns parsed assets."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(_SAMPLE_PHOTO_RESPONSE)

            results = provider.search("nature", media_type="photos")

        assert len(results) == 2
        assert all(isinstance(r, PexelsAsset) for r in results)
        assert results[0].id == "2014422"
        assert results[0].type == AssetType.IMAGE
        assert results[0].photographer == "John Doe"
        assert results[0].width == 3024
        assert results[0].height == 4032
        assert results[0].url == (
            "https://images.pexels.com/photos/2014422/pexels-photo-2014422.jpeg"
        )

    def test_search_photo_produces_source_uri(self) -> None:
        """``PexelsAsset.to_source_uri()`` returns a ``remote://`` URI."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(_SAMPLE_PHOTO_RESPONSE)
            results = provider.search("nature", media_type="photos")

        uri = results[0].to_source_uri()
        assert uri.startswith("remote://")
        assert "pexels-photo-2014422" in uri


class TestPexelsProviderVideoSearch:
    """Video search functionality."""

    def test_search_videos_returns_pexels_assets(self) -> None:
        """``search`` with ``media_type="videos"`` returns parsed assets."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(_SAMPLE_VIDEO_RESPONSE)

            results = provider.search("nature", media_type="videos")

        assert len(results) == 1
        asset = results[0]
        assert asset.id == "8987412"
        assert asset.type == AssetType.VIDEO
        assert asset.duration == 15.0
        # Should pick the HD (largest width) video file
        assert "hd.mp4" in asset.url
        assert asset.photographer == "Video Creator"

    def test_search_video_no_files_returns_empty_url(self) -> None:
        """Video without ``video_files`` should have an empty URL."""
        response: dict[str, Any] = {
            "page": 1,
            "per_page": 15,
            "videos": [
                {
                    "id": 999,
                    "width": 640,
                    "height": 480,
                    "url": "https://pexels.com/video/999/",
                    "duration": 5.0,
                    "user": {"name": "Test", "url": ""},
                    "video_files": [],
                },
            ],
            "total_results": 1,
        }
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(response)
            results = provider.search("nature", media_type="videos")

        assert results[0].url == ""


class TestPexelsProviderMixedSearch:
    """Combined photo+video search."""

    def test_search_all_returns_both_types(self) -> None:
        """``media_type="all"`` returns photos and videos combined."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        # Need two URL calls: photos first, then videos
        photo_resp = _make_response(_SAMPLE_PHOTO_RESPONSE)
        video_resp = _make_response(_SAMPLE_VIDEO_RESPONSE)

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.side_effect = [photo_resp, video_resp]
            results = provider.search("nature", media_type="all")

        # 2 photos + 1 video = 3 results, sorted by ID
        assert len(results) == 3

        # Ordered by ID: "2014422", "2014423", "8987412"
        assert results[0].id == "2014422"
        assert results[0].type == AssetType.IMAGE
        assert results[1].id == "2014423"
        assert results[1].type == AssetType.IMAGE
        assert results[2].id == "8987412"
        assert results[2].type == AssetType.VIDEO

    def test_search_all_empty_results(self) -> None:
        """Empty search results return an empty list."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        empty_photo: dict[str, Any] = {"page": 1, "per_page": 15, "photos": [], "total_results": 0}
        empty_video: dict[str, Any] = {"page": 1, "per_page": 15, "videos": [], "total_results": 0}

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.side_effect = [
                _make_response(empty_photo),
                _make_response(empty_video),
            ]
            results = provider.search("nonexistent", media_type="all")

        assert len(results) == 0


class TestPexelsProviderDeterminism:
    """Deterministic ordering of results."""

    def test_results_sorted_by_id(self) -> None:
        """Results must be sorted deterministically by ID."""
        # Response with out-of-order IDs
        response: dict[str, Any] = {
            "page": 1,
            "per_page": 15,
            "photos": [
                {
                    "id": 999,
                    "width": 100,
                    "height": 100,
                    "url": "https://pexels.com/photo/999/",
                    "photographer": "A",
                    "photographer_url": "",
                    "alt": "",
                    "src": {"original": "https://images.pexels.com/999.jpg"},
                },
                {
                    "id": 111,
                    "width": 100,
                    "height": 100,
                    "url": "https://pexels.com/photo/111/",
                    "photographer": "B",
                    "photographer_url": "",
                    "alt": "",
                    "src": {"original": "https://images.pexels.com/111.jpg"},
                },
                {
                    "id": 555,
                    "width": 100,
                    "height": 100,
                    "url": "https://pexels.com/photo/555/",
                    "photographer": "C",
                    "photographer_url": "",
                    "alt": "",
                    "src": {"original": "https://images.pexels.com/555.jpg"},
                },
            ],
            "total_results": 3,
        }
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(response)
            results = provider.search("test", media_type="photos")

        assert [r.id for r in results] == ["111", "555", "999"]

    def test_deterministic_across_calls(self) -> None:
        """Two identical calls return the same ordered results."""
        provider = PexelsProvider()
        provider.initialize(api_key="test-key")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(_SAMPLE_PHOTO_RESPONSE)
            first = provider.search("nature", media_type="photos")
            mock_urlopen.reset_mock()
            mock_urlopen.return_value = _make_response(_SAMPLE_PHOTO_RESPONSE)
            second = provider.search("nature", media_type="photos")

        assert [a.id for a in first] == [a.id for a in second]


class TestPexelsProviderCache:
    """Caching of search results."""

    def test_cache_hit_skips_http_request(self) -> None:
        """Cached results should not trigger a new HTTP request."""
        provider = PexelsProvider()
        cache = Cache(max_items=100)
        provider.initialize(api_key="test-key", cache=cache)

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(_SAMPLE_PHOTO_RESPONSE)

            # First call — HTTP hit
            first = provider.search("nature", media_type="photos")
            assert len(first) == 2

            # Second call — should hit cache
            mock_urlopen.reset_mock()
            second = provider.search("nature", media_type="photos")

            assert len(second) == 2
            mock_urlopen.assert_not_called()  # No HTTP request

    def test_cache_miss_triggers_http(self) -> None:
        """Different query parameters cause cache miss and HTTP call."""
        provider = PexelsProvider()
        cache = Cache(max_items=100)
        provider.initialize(api_key="test-key", cache=cache)

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(_SAMPLE_PHOTO_RESPONSE)
            provider.search("nature", media_type="photos")

        with patch("docshort.assets.sources.pexels.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _make_response(
                {"page": 1, "per_page": 15, "photos": [], "total_results": 0}
            )
            # Different query → different cache key → HTTP call
            provider.search("city", media_type="photos")

        mock_urlopen.assert_called_once()
