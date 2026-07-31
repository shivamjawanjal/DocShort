"""Unsplash stock media provider.

Discovers image assets via the Unsplash REST API
(https://unsplash.com/documentation) without downloading media files.

Downloading is the responsibility of ``RemoteResolver`` in
``docshort.assets.resolver``.

Usage::

    from docshort.assets.sources import UnsplashProvider
    from docshort.cache import Cache

    provider = UnsplashProvider()
    provider.initialize(access_key="...", cache=Cache())
    results = provider.search("nature")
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

_UNSPLASH_API_BASE = "https://api.unsplash.com"
_UNSPLASH_SEARCH_PHOTOS = f"{_UNSPLASH_API_BASE}/search/photos"

# ponytail: global timeout, per-provider timeout if multiple providers coexist
_REQUEST_TIMEOUT = 15

# ---------------------------------------------------------------------------
# Public data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnsplashAsset:
    """Lightweight metadata for an Unsplash media asset (before download).

    Attributes:
        id:              Unsplash photo ID (string for uniform handling).
        type:            ``AssetType.IMAGE`` (Unsplash only provides photos).
        url:             Direct download URL for the media file.
        width:           Width in pixels.
        height:          Height in pixels.
        photographer:    Photographer name.
        photographer_url: Unsplash profile URL of the creator.
        alt:             Description or alt text.
        source_url:      URL of the photo on Unsplash.

    """

    id: str = field()
    type: AssetType = field()
    url: str = field()
    width: int = 0
    height: int = 0
    photographer: str = ""
    photographer_url: str = ""
    alt: str = ""
    source_url: str = ""

    def to_source_uri(self) -> str:
        """Return a ``remote://`` URI wrapping the download URL.

        This URI can be passed to ``AssetManager.resolve_asset()``,
        which dispatches to ``RemoteResolver`` for the actual download.
        """
        return f"remote://{self.url}"


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class UnsplashProvider:
    """Unsplash stock media provider.

    Discovers assets via the Unsplash REST API.  Does **not** download
    media — that is the responsibility of ``RemoteResolver``.

    Registered as a plugin with ``ASSET_LOADER`` capability.
    Zero-arg constructor (required by ``PluginLoader``).
    """

    def __init__(self) -> None:
        """Zero-arg constructor (required by PluginLoader)."""
        self._access_key: str | None = None
        self._cache: Cache | None = None

    def initialize(
        self,
        access_key: str = "",
        cache: Cache | None = None,
    ) -> None:
        """Configure the provider with an access key and optional cache.

        Compatible with the plugin lifecycle (zero-arg call from
        ``PluginLoader.enable``).  If called without an access key the
        search method will raise ``AssetResolutionError``.

        Args:
            access_key: Unsplash API access key.
            cache:      Optional cache for search responses.

        """
        self._access_key = access_key
        self._cache = cache

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        orientation: str = "landscape",
        per_page: int = 15,
    ) -> list[UnsplashAsset]:
        """Search Unsplash for matching photos.

        Results are sorted deterministically by Unsplash photo ID
        so the same query always returns the same order.

        Args:
            query:       Search query string (e.g. ``"nature"``).
            orientation: ``"landscape"``, ``"portrait"``, or ``"square"``.
            per_page:    Results per page (1-30).

        Returns:
            List of ``UnsplashAsset`` instances sorted by ID.

        Raises:
            AssetResolutionError:
                - Access key is missing.
                - HTTP error from Unsplash (4xx/5xx).
                - Response parsing failure.
            URLError:
                - Network / timeout errors (caller may wrap as needed).

        """
        if not self._access_key:
            raise AssetResolutionError(
                "Unsplash access key is not configured",
                reason="missing access_key in config.assets.stock_source_config.unsplash.api_key",
            )

        # Build a deterministic cache key from the search parameters
        cache_input = f"{query}:{orientation}:{per_page}"
        cache_key = compute_cache_key(cache_input, namespace="unsplash_search")

        # Cache hit — return deserialised results
        if self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return [UnsplashAsset(**item) for item in cached]

        params = f"query={_url_encode(query)}&per_page={min(per_page, 30)}"
        if orientation in ("landscape", "portrait", "square"):
            params += f"&orientation={orientation}"

        url = f"{_UNSPLASH_SEARCH_PHOTOS}?{params}"
        data = self._fetch(url)
        photos = data.get("results", [])

        assets = [_parse_photo(p) for p in photos]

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
    # Internal: HTTP fetch
    # ------------------------------------------------------------------

    def _fetch(self, url: str) -> dict[str, Any]:
        """GET *url* with the Unsplash access key and return parsed JSON.

        Raises:
            AssetResolutionError: On HTTP error or malformed JSON.
            URLError: On network / timeout error.

        """
        req = Request(
            url,
            headers={
                "Authorization": f"Client-ID {self._access_key or ''}",
                "User-Agent": "DocShort/1.0",
                "Accept-Version": "v1",
            },
        )
        try:
            resp = urlopen(req, timeout=_REQUEST_TIMEOUT)
        except OSError as exc:
            raise AssetResolutionError(
                f"Unsplash request failed: {exc}",
                reason=str(exc),
            ) from exc

        if resp.status != 200:
            raise AssetResolutionError(
                f"Unsplash API returned HTTP {resp.status}",
                reason=f"HTTP {resp.status}",
            )

        raw = resp.read()
        try:
            return dict(json.loads(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            raise AssetResolutionError(
                "Unsplash API returned malformed JSON",
                reason=str(exc),
            ) from exc


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------


def _parse_photo(raw: dict[str, Any]) -> UnsplashAsset:
    """Parse an Unsplash photo object into an ``UnsplashAsset``.

    Selects the 'raw' URL for highest quality; falls back to 'full'.
    """
    urls = raw.get("urls", {})
    download_url = urls.get("raw") or urls.get("full", "")

    return UnsplashAsset(
        id=str(raw["id"]),
        type=AssetType.IMAGE,
        url=download_url,
        width=int(raw.get("width", 0)),
        height=int(raw.get("height", 0)),
        photographer=str(raw.get("user", {}).get("name", "")),
        photographer_url=str(raw.get("user", {}).get("links", {}).get("html", "")),
        alt=str(raw.get("alt_description") or raw.get("description", "")),
        source_url=str(raw.get("links", {}).get("html", "")),
    )


def _url_encode(value: str) -> str:
    """Minimal URL-encode a query string value.

    Uses stdlib ``urllib.parse.quote`` for correct encoding.
    """
    from urllib.parse import quote

    return quote(value, safe="")
