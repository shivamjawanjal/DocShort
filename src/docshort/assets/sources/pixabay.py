"""Pixabay stock media provider.

Discovers image and video assets via the Pixabay REST API
(https://pixabay.com/api/docs/) without downloading media files.

Downloading is the responsibility of ``RemoteResolver`` in
``docshort.assets.resolver``.

Usage::

    from docshort.assets.sources import PixabayProvider
    from docshort.cache import Cache

    provider = PixabayProvider()
    provider.initialize(api_key="...", cache=Cache())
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

_PIXABAY_API_BASE = "https://pixabay.com/api"
# ponytail: global timeout, per-provider timeout if multiple providers coexist
_REQUEST_TIMEOUT = 15

# ── Content-type filter values used by Pixabay API ──────────────────────
_PIXABAY_IMAGE_TYPE = "photo"
_PIXABAY_VIDEO_TYPE = "film"

# ---------------------------------------------------------------------------
# Public data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PixabayAsset:
    """Lightweight metadata for a Pixabay media asset (before download).

    Attributes:
        id:              Pixabay media ID (string for uniform handling).
        type:            ``AssetType.IMAGE`` or ``AssetType.VIDEO``.
        url:             Direct download URL for the media file.
        width:           Width in pixels.
        height:          Height in pixels.
        photographer:    Creator name.
        photographer_url: Pixabay profile URL of the creator.
        alt:             Description or alt text (tags joined).
        source_url:      URL of the media on Pixabay.
        tags:            List of tag strings.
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
    source_url: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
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


class PixabayProvider:
    """Pixabay stock media provider.

    Discovers assets via the Pixabay REST API.  Does **not** download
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
            api_key: Pixabay API key.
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
        orientation: str = "horizontal",
        per_page: int = 15,
        media_type: str = "all",
    ) -> list[PixabayAsset]:
        """Search Pixabay for matching media.

        Results are sorted deterministically by Pixabay media ID
        so the same query always returns the same order.

        Args:
            query:       Search query string (e.g. ``"nature"``).
            orientation: ``"horizontal"`` (landscape), ``"vertical"``
                         (portrait), or ``"all"``.
            per_page:    Results per page (1-200).
            media_type:  ``"all"``, ``"photos"``, or ``"videos"``.

        Returns:
            List of ``PixabayAsset`` instances sorted by ID.

        Raises:
            AssetResolutionError:
                - API key is missing.
                - HTTP error from Pixabay (4xx/5xx).
                - Response parsing failure.
            URLError:
                - Network / timeout errors (caller may wrap as needed).

        """
        if not self._api_key:
            raise AssetResolutionError(
                "Pixabay API key is not configured",
                reason="missing api_key in config.assets.stock_source_config.pixabay.api_key",
            )

        # Build a deterministic cache key from the search parameters
        cache_input = f"{query}:{orientation}:{per_page}:{media_type}"
        cache_key = compute_cache_key(cache_input, namespace="pixabay_search")

        # Cache hit — return deserialised results
        if self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return [PixabayAsset(**item) for item in cached]

        assets: list[PixabayAsset] = []

        if media_type in ("all", "photos"):
            assets.extend(self._search_images(query, orientation, per_page))
        if media_type in ("all", "videos"):
            assets.extend(self._search_videos(query, orientation, per_page))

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
    # Internal: image search
    # ------------------------------------------------------------------

    def _search_images(
        self,
        query: str,
        orientation: str,
        per_page: int,
    ) -> list[PixabayAsset]:
        """Call the Pixabay image search endpoint."""
        params = (
            f"key={self._api_key or ''}"
            f"&q={_url_encode(query)}"
            f"&image_type={_PIXABAY_IMAGE_TYPE}"
            f"&per_page={min(per_page, 200)}"
        )
        if orientation in ("horizontal", "vertical"):
            params += f"&orientation={orientation}"

        url = f"{_PIXABAY_API_BASE}/?{params}"
        data = self._fetch(url)
        hits = data.get("hits", [])
        return [_parse_image(h) for h in hits]

    def _search_videos(
        self,
        query: str,
        orientation: str,
        per_page: int,
    ) -> list[PixabayAsset]:
        """Call the Pixabay video search endpoint."""
        params = (
            f"key={self._api_key or ''}"
            f"&q={_url_encode(query)}"
            f"&video_type={_PIXABAY_VIDEO_TYPE}"
            f"&per_page={min(per_page, 200)}"
        )
        if orientation in ("horizontal", "vertical"):
            params += f"&orientation={orientation}"

        url = f"{_PIXABAY_API_BASE}/videos/?{params}"
        data = self._fetch(url)
        hits = data.get("hits", [])
        return [_parse_video(h) for h in hits]

    # ------------------------------------------------------------------
    # Internal: HTTP fetch
    # ------------------------------------------------------------------

    def _fetch(self, url: str) -> dict[str, Any]:
        """GET *url* and return parsed JSON.

        Raises:
            AssetResolutionError: On HTTP error or malformed JSON.
            URLError: On network / timeout error.

        """
        req = Request(
            url,
            headers={
                "User-Agent": "DocShort/1.0",
            },
        )
        try:
            resp = urlopen(req, timeout=_REQUEST_TIMEOUT)
        except OSError as exc:
            raise AssetResolutionError(
                f"Pixabay request failed: {exc}",
                reason=str(exc),
            ) from exc

        if resp.status != 200:
            raise AssetResolutionError(
                f"Pixabay API returned HTTP {resp.status}",
                reason=f"HTTP {resp.status}",
            )

        raw = resp.read()
        try:
            return dict(json.loads(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            raise AssetResolutionError(
                "Pixabay API returned malformed JSON",
                reason=str(exc),
            ) from exc


# ---------------------------------------------------------------------------
# Response parsers
# ---------------------------------------------------------------------------


def _parse_image(raw: dict[str, Any]) -> PixabayAsset:
    """Parse a Pixabay image hit into a ``PixabayAsset``."""
    tags_raw = raw.get("tags", "")
    tag_list = tuple(t.strip() for t in tags_raw.split(",") if t.strip())

    return PixabayAsset(
        id=str(raw["id"]),
        type=AssetType.IMAGE,
        url=str(raw.get("largeImageURL", "")),
        width=int(raw.get("imageWidth", 0)),
        height=int(raw.get("imageHeight", 0)),
        photographer=str(raw.get("user", "")),
        photographer_url=str(raw.get("userImageURL", "")),
        alt=tags_raw,
        source_url=str(raw.get("pageURL", "")),
        tags=tag_list,
    )


def _parse_video(raw: dict[str, Any]) -> PixabayAsset:
    """Parse a Pixabay video hit into a ``PixabayAsset``.

    Selects the video file with the largest width (best quality).
    """
    videos = raw.get("videos", {})
    # Videos dict has keys: large, medium, small, tiny
    # Pick the largest available
    best_url = ""
    best_width = 0
    for key in ("large", "medium", "small", "tiny"):
        v = videos.get(key, {})
        v_width = v.get("width", 0) or 0
        if v_width > best_width:
            best_width = v_width
            best_url = v.get("url", "")

    duration = raw.get("duration")
    tags_raw = raw.get("tags", "")
    tag_list = tuple(t.strip() for t in tags_raw.split(",") if t.strip())

    return PixabayAsset(
        id=str(raw["id"]),
        type=AssetType.VIDEO,
        url=best_url,
        width=int(raw.get("width", 0)),
        height=int(raw.get("height", 0)),
        photographer=str(raw.get("user", "")),
        photographer_url=str(raw.get("userImageURL", "")),
        alt=tags_raw,
        source_url=str(raw.get("pageURL", "")),
        tags=tag_list,
        duration=float(duration) if duration is not None else None,
    )


def _url_encode(value: str) -> str:
    """Minimal URL-encode a query string value.

    Uses stdlib ``urllib.parse.quote`` for correct encoding.
    """
    from urllib.parse import quote

    return quote(value, safe="")
