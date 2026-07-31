"""Pixabay provider adapter — wraps ``PixabayProvider`` into ``AssetProviderProtocol``.

This adapter translates the existing ``PixabayProvider.search()`` output
into normalised ``AssetSearchResult`` instances so the search service
can treat all providers uniformly.
"""

from __future__ import annotations

from typing import Any

from docshort.assets.search.models import AssetSearchResult, SearchQuery
from docshort.assets.sources import PixabayProvider
from docshort.cache import Cache


class PixabayProviderAdapter:
    """Adapter that satisfies ``AssetProviderProtocol`` for Pixabay.

    Wraps ``PixabayProvider`` and normalises its ``PixabayAsset`` results
    into ``AssetSearchResult`` instances.
    """

    def __init__(
        self,
        api_key: str = "",
        cache: Cache | None = None,
    ) -> None:
        """Initialise the adapter.

        Args:
            api_key: Pixabay API key.
            cache:   Optional cache for search responses.

        """
        self._provider = PixabayProvider()
        self._provider.initialize(api_key=api_key, cache=cache)

    @property
    def provider_name(self) -> str:
        """Return ``"pixabay"``."""
        return "pixabay"

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        """Search Pixabay and normalise results.

        Args:
            query: Normalised search parameters.

        Returns:
            List of ``AssetSearchResult`` sorted deterministically by ID.

        """
        pixabay_assets = self._provider.search(
            query=query.query,
            orientation=query.orientation,
            per_page=query.max_results,
            media_type=query.media_type,
        )

        return [_normalise(a) for a in pixabay_assets]


# ---------------------------------------------------------------------------
# Normalisation helper
# ---------------------------------------------------------------------------


def _normalise(
    pixabay_asset: Any,
) -> AssetSearchResult:
    """Convert a ``PixabayAsset`` to ``AssetSearchResult``.

    The import is deferred to avoid a hard dependency from this module
    on the assets.sources sub-package at import time.
    """
    from docshort.assets.sources.pixabay import PixabayAsset

    assert isinstance(pixabay_asset, PixabayAsset)

    return AssetSearchResult(
        id=pixabay_asset.id,
        provider="pixabay",
        type=pixabay_asset.type,
        url=pixabay_asset.url,
        width=pixabay_asset.width,
        height=pixabay_asset.height,
        duration=pixabay_asset.duration,
        alt=pixabay_asset.alt,
        author=pixabay_asset.photographer,
        quality="medium",
        license="pixabay",
        tags=pixabay_asset.tags,
        metadata={
            "photographer_url": pixabay_asset.photographer_url,
            "source_url": pixabay_asset.source_url,
        },
    )
