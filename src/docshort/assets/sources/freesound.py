"""Freesound music provider.

Discovers music assets via the Freesound API v2
(https://freesound.org/docs/api/resources_apiv2.html) without
downloading media files.

Downloading is the responsibility of ``RemoteResolver`` in
``docshort.assets.resolver`` — this provider returns the high-quality
MP3 preview URL wrapped in a ``remote://`` URI.

Freesound search is open under a token auth scheme: the request
carries an ``Authorization: Token {api_key}`` header.  No OAuth2 flow
is required for text search.

Usage::

    from docshort.assets.sources import FreesoundProvider
    from docshort.cache import Cache

    provider = FreesoundProvider()
    provider.initialize(api_key="...", cache=Cache())
    results = provider.search("ambient pad")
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

_FREESOUND_API_SEARCH = "https://freesound.org/apiv2/search/text/"
# ponytail: global timeout, per-provider timeout if multiple providers coexist
_REQUEST_TIMEOUT = 15

# Fields requested from the search endpoint.  `author` is an object
# containing `username`; `previews` contains the mp3 preview URLs.
_FREESOUND_FIELDS = "id,name,author,license,duration,tags,previews"


# ---------------------------------------------------------------------------
# Public data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FreesoundAsset:
    """Lightweight metadata for a Freesound music asset (before download).

    Attributes:
        id:          Freesound sound ID (string for uniform handling).
        type:        ``AssetType.MUSIC``.
        url:         Direct MP3 preview URL (``preview-hq-mp3``).
        duration:    Duration in seconds.
        name:        Sound name (used as alt text).
        author:      Creator username.
        source_url:  URL of the sound page on Freesound.
        license:     License identifier (e.g. ``"cc0"``).
        tags:        List of tag strings.

    """

    id: str = field()
    type: AssetType = field()
    url: str = field()
    duration: float | None = None
    name: str = ""
    author: str = ""
    source_url: str = ""
    license: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)

    def to_source_uri(self) -> str:
        """Return a ``remote://`` URI wrapping the preview URL.

        This URI can be passed to ``AssetManager.resolve_asset()``,
        which dispatches to ``RemoteResolver`` for the actual download.
        """
        return f"remote://{self.url}"


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class FreesoundProvider:
    """Freesound music provider.

    Discovers music via the Freesound API v2 text search.  Does
    **not** download media — that is the responsibility of
    ``RemoteResolver``.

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
            api_key: Freesound API v2 token.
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
        duration_min: float | None = None,
        duration_max: float | None = None,
        per_page: int = 15,
    ) -> list[FreesoundAsset]:
        """Search Freesound for matching music.

        Results are sorted deterministically by Freesound sound ID so
        the same query always returns the same order.

        Args:
            query:         Search query string (e.g. ``"ambient pad"``).
            duration_min:  Minimum duration in seconds (optional).
            duration_max:  Maximum duration in seconds (optional).
            per_page:      Results per page (1-150).

        Returns:
            List of ``FreesoundAsset`` instances sorted by ID.

        Raises:
            AssetResolutionError:
                - API key is missing.
                - HTTP error from Freesound (4xx/5xx).
                - Response parsing failure.
            URLError:
                - Network / timeout errors (caller may wrap as needed).

        """
        if not self._api_key:
            raise AssetResolutionError(
                "Freesound API key is not configured",
                reason="missing api_key in config.assets.stock_source_config.freesound.api_key",
            )

        # Build a deterministic cache key from the search parameters
        cache_input = f"{query}:{duration_min}:{duration_max}:{per_page}"
        cache_key = compute_cache_key(cache_input, namespace="freesound_search")

        # Cache hit — return deserialised results
        if self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return [FreesoundAsset(**item) for item in cached]

        params = f"query={_url_encode(query)}&fields={_FREESOUND_FIELDS}&page_size={per_page}"
        if duration_min is not None or duration_max is not None:
            lo = duration_min if duration_min is not None else ""
            hi = duration_max if duration_max is not None else ""
            params += f"&filter=duration:[{lo} TO {hi}]"

        url = f"{_FREESOUND_API_SEARCH}?{params}"
        data = self._fetch(url)

        assets = [_parse_result(h) for h in data.get("results", [])]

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
        """GET *url* and return parsed JSON.

        Raises:
            AssetResolutionError: On HTTP error or malformed JSON.
            URLError: On network / timeout error.

        """
        req = Request(
            url,
            headers={
                "User-Agent": "DocShort/1.0",
                "Authorization": f"Token {self._api_key or ''}",
            },
        )
        try:
            resp = urlopen(req, timeout=_REQUEST_TIMEOUT)
        except OSError as exc:
            raise AssetResolutionError(
                f"Freesound request failed: {exc}",
                reason=str(exc),
            ) from exc

        if resp.status != 200:
            raise AssetResolutionError(
                f"Freesound API returned HTTP {resp.status}",
                reason=f"HTTP {resp.status}",
            )

        raw = resp.read()
        try:
            return dict(json.loads(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            raise AssetResolutionError(
                "Freesound API returned malformed JSON",
                reason=str(exc),
            ) from exc


# ---------------------------------------------------------------------------
# Response parsers
# ---------------------------------------------------------------------------


def _parse_result(raw: dict[str, Any]) -> FreesoundAsset:
    """Parse a Freesound search result into a ``FreesoundAsset``.

    Uses the high-quality MP3 preview URL as the download URL — the
    ``download`` field requires OAuth2, previews do not.
    """
    previews = raw.get("previews", {})
    preview_url = str(previews.get("preview-hq-mp3", "")) if isinstance(previews, dict) else ""

    author_raw = raw.get("author")
    author = str(author_raw.get("username", "")) if isinstance(author_raw, dict) else ""

    tags_raw = raw.get("tags", [])
    tag_list = tuple(str(t) for t in tags_raw) if isinstance(tags_raw, list) else ()

    sound_id = str(raw["id"])
    duration = raw.get("duration")
    name = str(raw.get("name", ""))

    return FreesoundAsset(
        id=sound_id,
        type=AssetType.MUSIC,
        url=preview_url,
        duration=float(duration) if duration is not None else None,
        name=name,
        author=author,
        source_url=f"https://freesound.org/s/{sound_id}/",
        license=str(raw.get("license", "")),
        tags=tag_list,
    )


def _url_encode(value: str) -> str:
    """Minimal URL-encode a query string value.

    Uses stdlib ``urllib.parse.quote`` for correct encoding.
    """
    from urllib.parse import quote

    return quote(value, safe="")
