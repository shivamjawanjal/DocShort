"""Asset provider protocol and built-in adapters.

Defines ``AssetProviderProtocol`` that every asset source provider must
satisfy, and provides adapters for built-in providers like Pexels.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from docshort.assets.search.models import AssetSearchResult, SearchQuery


@runtime_checkable
class AssetProviderProtocol(Protocol):
    """Interface that every asset source provider must implement.

    Providers are discovered via the plugin system with the
    ``ASSET_LOADER`` capability.  Each provider returns normalised
    ``AssetSearchResult`` instances so the search service never needs
    to understand provider-specific formats.

    Implementations must be deterministic: the same query always
    returns results in the same order.
    """

    @property
    def provider_name(self) -> str:
        """Return the canonical name of this provider (e.g. ``"pexels"``)."""
        ...

    def search(
        self,
        query: SearchQuery,
    ) -> list[AssetSearchResult]:
        """Execute a search against this provider.

        Args:
            query: Normalised search parameters.

        Returns:
            List of ``AssetSearchResult`` sorted deterministically.

        Raises:
            AssetResolutionError: If the provider API call fails.

        """
        ...
