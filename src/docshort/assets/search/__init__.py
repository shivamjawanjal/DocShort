"""Multi-provider asset search orchestration.

Provides the ``AssetSearchService`` that discovers providers through
the plugin framework, searches them concurrently, and returns ranked,
deduplicated results.

Architecture::

    AssetSearchService
    ├── PluginManager (discover providers)
    ├── RankingEngine (deterministic scoring)
    ├── Cache         (search result caching)
    ├── Providers     (adapters wrapping existing providers)
    └── HealthTracker (provider health metrics)

Module Layout::

    search/
    ├── __init__.py            # Module exports
    ├── models.py              # SearchQuery, AssetSearchResult, RankingConfig
    ├── provider_protocol.py   # AssetProviderProtocol
    ├── pexels_adapter.py      # Pexels -> AssetProviderProtocol adapter
    ├── unsplash_adapter.py    # Unsplash -> AssetProviderProtocol adapter
    ├── pixabay_adapter.py     # Pixabay -> AssetProviderProtocol adapter
    ├── freesound_adapter.py   # Freesound -> AssetProviderProtocol adapter
    ├── ranking_engine.py      # Deterministic ranking engine
    ├── health.py              # Provider health metrics
    └── service.py             # AssetSearchService orchestration
"""

from docshort.assets.search.freesound_adapter import FreesoundProviderAdapter
from docshort.assets.search.health import ProviderHealthData, ProviderHealthTracker
from docshort.assets.search.models import AssetSearchResult, RankingConfig, SearchQuery
from docshort.assets.search.provider_protocol import AssetProviderProtocol
from docshort.assets.search.ranking_engine import RankingEngine
from docshort.assets.search.service import AssetSearchError, AssetSearchService

__all__ = [
    "AssetProviderProtocol",
    "AssetSearchError",
    "AssetSearchResult",
    "AssetSearchService",
    "FreesoundProviderAdapter",
    "ProviderHealthData",
    "ProviderHealthTracker",
    "RankingConfig",
    "RankingEngine",
    "SearchQuery",
]
