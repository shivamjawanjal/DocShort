"""Unsplash provider adapter — wraps ``UnsplashProvider`` into ``AssetProviderProtocol``.

This adapter translates the existing ``UnsplashProvider.search()`` output
into normalised ``AssetSearchResult`` instances so the search service
can treat all providers uniformly.
"""

from __future__ import annotations

from typing import Any

from docshort.assets.search.models import AssetSearchResult, SearchQuery
from docshort.assets.sources import UnsplashProvider
from docshort.cache import Cache


class UnsplashProviderAdapter:
    """Adapter that satisfies ``AssetProviderProtocol`` for Unsplash.

    Wraps ``UnsplashProvider`` and normalises its ``UnsplashAsset`` results
    into ``AssetSearchResult`` instances.
    """

    def __init__(
        self,
        access_key: str = "",
        cache: Cache | None = None,
    ) -> None:
        """Initialise the adapter.

        Args:
            access_key: Unsplash API access key.
            cache:      Optional cache for search responses.

        """
        self._provider = UnsplashProvider()
        self._provider.initialize(access_key=access_key, cache=cache)

    @property
    def provider_name(self) -> str:
        """Return ``"unsplash"``."""
        return "unsplash"

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        """Search Unsplash and normalise results.

        Args:
            query: Normalised search parameters.

        Returns:
            List of ``AssetSearchResult`` sorted deterministically by ID.

        """
        unsplash_assets = self._provider.search(
            query=query.query,
            orientation=query.orientation,
            per_page=query.max_results,
        )

        return [_normalise(a) for a in unsplash_assets]


# ---------------------------------------------------------------------------
# Normalisation helper
# ---------------------------------------------------------------------------


def _normalise(
    unsplash_asset: Any,
) -> AssetSearchResult:
    """Convert an ``UnsplashAsset`` to ``AssetSearchResult``.

    The import is deferred to avoid a hard dependency from this module
    on the assets.sources sub-package at import time.
    """
    from docshort.assets.sources.unsplash import UnsplashAsset

    assert isinstance(unsplash_asset, UnsplashAsset)

    return AssetSearchResult(
        id=unsplash_asset.id,
        provider="unsplash",
        type=unsplash_asset.type,
        url=unsplash_asset.url,
        width=unsplash_asset.width,
        height=unsplash_asset.height,
        alt=unsplash_asset.alt,
        author=unsplash_asset.photographer,
        quality="high",
        license="unsplash",
        tags=(),
        metadata={
            "photographer_url": unsplash_asset.photographer_url,
            "source_url": unsplash_asset.source_url,
        },
    )
