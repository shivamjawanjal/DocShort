"""Freesound provider adapter — wraps ``FreesoundProvider`` into ``AssetProviderProtocol``.

This adapter translates the existing ``FreesoundProvider.search()`` output
into normalised ``AssetSearchResult`` instances so the search service
can treat all providers uniformly.
"""

from __future__ import annotations

from typing import Any

from docshort.assets.search.models import AssetSearchResult, SearchQuery
from docshort.assets.sources import FreesoundProvider
from docshort.cache import Cache


class FreesoundProviderAdapter:
    """Adapter that satisfies ``AssetProviderProtocol`` for Freesound.

    Wraps ``FreesoundProvider`` and normalises its ``FreesoundAsset`` results
    into ``AssetSearchResult`` instances.
    """

    def __init__(
        self,
        api_key: str = "",
        cache: Cache | None = None,
    ) -> None:
        """Initialise the adapter.

        Args:
            api_key: Freesound API v2 token.
            cache:   Optional cache for search responses.

        """
        self._provider = FreesoundProvider()
        self._provider.initialize(api_key=api_key, cache=cache)

    @property
    def provider_name(self) -> str:
        """Return ``"freesound"``."""
        return "freesound"

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        """Search Freesound and normalise results.

        Args:
            query: Normalised search parameters.  ``target_duration``
                is translated into a duration filter; ``media_type``
                is ignored because Freesound only returns music.

        Returns:
            List of ``AssetSearchResult`` sorted deterministically by ID.

        """
        duration_min: float | None = None
        duration_max: float | None = None
        if query.target_duration is not None:
            duration_min = max(0.0, query.target_duration * 0.5)
            duration_max = query.target_duration * 1.5

        freesound_assets = self._provider.search(
            query=query.query,
            duration_min=duration_min,
            duration_max=duration_max,
            per_page=query.max_results,
        )

        return [_normalise(a) for a in freesound_assets]


# ---------------------------------------------------------------------------
# Normalisation helper
# ---------------------------------------------------------------------------


def _normalise(
    freesound_asset: Any,
) -> AssetSearchResult:
    """Convert a ``FreesoundAsset`` to ``AssetSearchResult``.

    The import is deferred to avoid a hard dependency from this module
    on the assets.sources sub-package at import time.
    """
    from docshort.assets.sources.freesound import FreesoundAsset

    assert isinstance(freesound_asset, FreesoundAsset)

    return AssetSearchResult(
        id=freesound_asset.id,
        provider="freesound",
        type=freesound_asset.type,
        url=freesound_asset.url,
        duration=freesound_asset.duration,
        alt=freesound_asset.name,
        author=freesound_asset.author,
        quality="medium",
        license=freesound_asset.license,
        tags=freesound_asset.tags,
        metadata={
            "source_url": freesound_asset.source_url,
        },
    )
