"""Pexels stock media provider.

Discovers image and video assets via the Pexels REST API
(https://www.pexels.com/api/) without downloading media files.

Downloading is the responsibility of ``RemoteResolver`` in
``docshort.assets.resolver``.

Usage::

    from docshort.assets.sources import PexelsProvider
    from docshort.cache import Cache

    provider = PexelsProvider()
    provider.initialize(api_key="...", cache=Cache())
    results = provider.search("nature", media_type="photos")
"""

from __future__ import annotations

import dataclasses
import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.request import Request, urlopen

from docshort.assets.exceptions import AssetResolutionError
from docshort.assets.types import AssetType
from docshort.cache import Cache, compute_cache_key

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PEXELS_API_BASE = "https://api.pexels.com"
_PEXELS_SEARCH_PHOTOS = f"{_PEXELS_API_BASE}/v1/search"
_PEXELS_SEARCH_VIDEOS = f"{_PEXELS_API_BASE}/videos/search"

# ponytail: global timeout, per-provider timeout if multiple providers coexist
_REQUEST_TIMEOUT = 15

# ---------------------------------------------------------------------------
# Public data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PexelsAsset:
    """Lightweight metadata for a Pexels media asset (before download).

    Attributes:
        id:              Pexels media ID (string for uniform handling).
        type:            ``AssetType.IMAGE`` or ``AssetType.VIDEO``.
        url:             Direct download URL for the media file.
        width:           Width in pixels.
        height:          Height in pixels.
        photographer:    Photographer/videographer name.
        photographer_url: Pexels profile URL of the creator.
        alt:             Description or alt text.
        duration:        Duration in seconds (``None`` for images).

    """

    id: str = field()
    type: AssetType = field()
    url: str = field()
    width: int = 0
    height: int = 0
    photographer: str = ""
    photographer_url: str = ""
    alt: str = ""
    duration: float | None = None

    def to_source_uri(self) -> str:
        """Return a ``remote://`` URI wrapping the download URL.

        This URI can be passed to ``AssetManager.resolve_asset()``,
        which dispatches to ``RemoteResolver`` for the actual download.
        """
        return f"remote://{self.url}"


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class PexelsProvider:
    """Pexels stock media provider.

    Discovers assets via the Pexels REST API.  Does **not** download
    media — that is the responsibility of ``RemoteResolver``.

    Registered as a plugin with ``ASSET_LOADER`` capability.
    Zero-arg constructor (required by ``PluginLoader``).
    """

    def __init__(self) -> None:
        """Zero-arg constructor (required by PluginLoader)."""
        self._api_key: str | None = None
        self._cache: Cache | None = None

    def initialize(
        self,
        api_key: str = "",
        cache: Cache | None = None,
    ) -> None:
        """Configure the provider with an API key and optional cache.

        Compatible with the plugin lifecycle (zero-arg call from
        ``PluginLoader.enable``).  If called without an API key the
        search method will raise ``AssetResolutionError``.

        Args:
            api_key: Pexels API key.
            cache:   Optional cache for search responses.

        """
        self._api_key = api_key
        self._cache = cache

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        orientation: str = "landscape",
        size: str = "medium",
        per_page: int = 15,
        media_type: str = "all",
    ) -> list[PexelsAsset]:
        """Search Pexels for matching media.

        Results are sorted deterministically by Pexels media ID
        so the same query always returns the same order.

        Args:
            query:      Search query string (e.g. ``"nature"``).
            orientation: ``"landscape"``, ``"portrait"``, or ``"square"``.
            size:       ``"large"``, ``"medium"``, or ``"small"``.
            per_page:   Results per page (1-80).
            media_type: ``"all"``, ``"photos"``, or ``"videos"``.

        Returns:
            List of ``PexelsAsset`` instances sorted by ID.

        Raises:
            AssetResolutionError:
                - API key is missing.
                - HTTP error from Pexels (4xx/5xx).
                - Response parsing failure.
            URLError:
                - Network / timeout errors (caller may wrap as needed).

        """
        if not self._api_key:
            raise AssetResolutionError(
                "Pexels API key is not configured",
                reason="missing api_key in config.assets.stock_source_config.pexels.api_key",
            )

        # Build a deterministic cache key from the search parameters
        cache_input = f"{query}:{orientation}:{size}:{per_page}:{media_type}"
        cache_key = compute_cache_key(cache_input, namespace="pexels_search")

        # Cache hit — return deserialised results
        if self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return [PexelsAsset(**item) for item in cached]

        assets: list[PexelsAsset] = []

        if media_type in ("all", "photos"):
            assets.extend(self._search_photos(query, orientation, size, per_page))
        if media_type in ("all", "videos"):
            assets.extend(self._search_videos(query, orientation, size, per_page))

        # Deterministic ordering — same query → same order
        assets.sort(key=lambda a: a.id)

        # Store in cache for subsequent calls
        if self._cache is not None:
            self._cache.put(
                cache_key,
                [dataclasses.asdict(a) for a in assets],
                ttl_seconds=3600,
            )

        return assets

    # ------------------------------------------------------------------
    # Internal: photo search
    # ------------------------------------------------------------------

    def _search_photos(
        self,
        query: str,
        orientation: str,
        size: str,
        per_page: int,
    ) -> list[PexelsAsset]:
        """Call the Pexels photo search endpoint."""
        params = (
            f"query={_url_encode(query)}"
            f"&orientation={orientation}"
            f"&size={size}"
            f"&per_page={min(per_page, 80)}"
        )
        url = f"{_PEXELS_SEARCH_PHOTOS}?{params}"
        data = self._fetch(url)
        photos = data.get("photos", [])
        return [_parse_photo(p) for p in photos]

    def _search_videos(
        self,
        query: str,
        orientation: str,
        size: str,
        per_page: int,
    ) -> list[PexelsAsset]:
        """Call the Pexels video search endpoint."""
        params = (
            f"query={_url_encode(query)}"
            f"&orientation={orientation}"
            f"&size={size}"
            f"&per_page={min(per_page, 80)}"
        )
        url = f"{_PEXELS_SEARCH_VIDEOS}?{params}"
        data = self._fetch(url)
        videos = data.get("videos", [])
        return [_parse_video(v) for v in videos]

    # ------------------------------------------------------------------
    # Internal: HTTP fetch
    # ------------------------------------------------------------------

    def _fetch(self, url: str) -> dict[str, Any]:
        """GET *url* with the Pexels API key and return parsed JSON.

        Raises:
            AssetResolutionError: On HTTP error or malformed JSON.
            URLError: On network / timeout error.

        """
        req = Request(
            url,
            headers={
                "Authorization": self._api_key or "",
                "User-Agent": "DocShort/1.0",
            },
        )
        try:
            resp = urlopen(req, timeout=_REQUEST_TIMEOUT)
        except OSError as exc:
            raise AssetResolutionError(
                f"Pexels request failed: {exc}",
                reason=str(exc),
            ) from exc

        if resp.status != 200:
            raise AssetResolutionError(
                f"Pexels API returned HTTP {resp.status}",
                reason=f"HTTP {resp.status}",
            )

        raw = resp.read()
        try:
            return dict(json.loads(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            raise AssetResolutionError(
                "Pexels API returned malformed JSON",
                reason=str(exc),
            ) from exc

    # ------------------------------------------------------------------
    # Internal: response parser
    # ------------------------------------------------------------------


def _parse_photo(raw: dict[str, Any]) -> PexelsAsset:
    """Parse a Pexels photo object into a ``PexelsAsset``."""
    src = raw.get("src", {})
    return PexelsAsset(
        id=str(raw["id"]),
        type=AssetType.IMAGE,
        url=src.get("original", ""),
        width=int(raw.get("width", 0)),
        height=int(raw.get("height", 0)),
        photographer=str(raw.get("photographer", "")),
        photographer_url=str(raw.get("photographer_url", "")),
        alt=str(raw.get("alt", "")),
    )


def _parse_video(raw: dict[str, Any]) -> PexelsAsset:
    """Parse a Pexels video object into a ``PexelsAsset``.

    Selects the video file with the highest quality available.
    """
    video_files = raw.get("video_files", [])
    if video_files:
        # Pick the file with the largest width (best quality)
        best = max(video_files, key=lambda f: f.get("width", 0) or 0)
        url = best.get("link", "")
    else:
        url = ""

    duration = raw.get("duration")
    return PexelsAsset(
        id=str(raw["id"]),
        type=AssetType.VIDEO,
        url=url,
        width=int(raw.get("width", 0)),
        height=int(raw.get("height", 0)),
        photographer=str(raw.get("user", {}).get("name", "")),
        photographer_url=str(raw.get("user", {}).get("url", "")),
        alt=str(raw.get("url", "")),
        duration=float(duration) if duration is not None else None,
    )


def _url_encode(value: str) -> str:
    """Minimal URL-encode a query string value.

    Uses stdlib ``urllib.parse.quote`` for correct encoding.
    """
    from urllib.parse import quote

    return quote(value, safe="")
