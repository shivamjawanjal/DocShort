"""Pexels provider adapter — wraps ``PexelsProvider`` into ``AssetProviderProtocol``.

This adapter translates the existing ``PexelsProvider.search()`` output
into normalised ``AssetSearchResult`` instances so the search service
can treat all providers uniformly.
"""

from __future__ import annotations

from typing import Any

from docshort.assets.search.models import AssetSearchResult, SearchQuery
from docshort.assets.sources import PexelsProvider
from docshort.cache import Cache


class PexelsProviderAdapter:
    """Adapter that satisfies ``AssetProviderProtocol`` for Pexels.

    Wraps ``PexelsProvider`` and normalises its ``PexelsAsset`` results
    into ``AssetSearchResult`` instances.
    """

    def __init__(
        self,
        api_key: str = "",
        cache: Cache | None = None,
    ) -> None:
        """Initialise the adapter.

        Args:
            api_key: Pexels API key.
            cache:   Optional cache for search responses.

        """
        self._provider = PexelsProvider()
        self._provider.initialize(api_key=api_key, cache=cache)

    @property
    def provider_name(self) -> str:
        """Return ``"pexels"``."""
        return "pexels"

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        """Search Pexels and normalise results.

        Args:
            query: Normalised search parameters.

        Returns:
            List of ``AssetSearchResult`` sorted deterministically by ID.

        """
        pexels_assets = self._provider.search(
            query=query.query,
            orientation=query.orientation,
            per_page=query.max_results,
            media_type=query.media_type,
        )

        return [_normalise(a, query) for a in pexels_assets]


# ---------------------------------------------------------------------------
# Normalisation helper
# ---------------------------------------------------------------------------


def _normalise(
    pexels_asset: Any,
    query: SearchQuery,
) -> AssetSearchResult:
    """Convert a ``PexelsAsset`` to ``AssetSearchResult``.

    The import is deferred to avoid a hard dependency from this module
    on the assets.sources sub-package at import time.
    """
    from docshort.assets.sources.pexels import PexelsAsset

    assert isinstance(pexels_asset, PexelsAsset)

    # Normalise quality based on size parameter
    quality = "medium"
    if query.filters:
        size = str(query.filters.get("size", "medium"))
        quality_map = {"large": "high", "medium": "medium", "small": "low"}
        quality = quality_map.get(size, "medium")

    return AssetSearchResult(
        id=pexels_asset.id,
        provider="pexels",
        type=pexels_asset.type,
        url=pexels_asset.url,
        width=pexels_asset.width,
        height=pexels_asset.height,
        duration=pexels_asset.duration,
        alt=pexels_asset.alt,
        author=pexels_asset.photographer,
        quality=quality,
        license="pexels",
        tags=(),
        metadata={
            "photographer_url": pexels_asset.photographer_url,
        },
    )
