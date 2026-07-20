"""Cache System -- shared caching infrastructure for DocShort.

The Cache System provides a deterministic, thread-safe, in-memory
cache that is decoupled from all domain modules.  Other modules
(Script Generator, Scene Planner, Timeline Generator, AI Director,
Workflow Engine) depend on the cache -- the cache never depends on
them.

Architecture:

    The Cache System is infrastructure.  It sits at the same level
    as the Configuration System and Logging Framework -- used by
    everything, dependent on nothing.

    Cache owns: key generation, storage, lookup, expiration,
    invalidation, and statistics.

Module Layout::

    cache/
    ├── __init__.py          # Module exports, __all__
    ├── exceptions.py        # CacheError hierarchy
    ├── key.py               # Deterministic SHA-256 key generation
    ├── models.py            # CacheEntry, CacheStats data models
    ├── store.py             # CacheStore protocol (for backends)
    ├── memory_store.py      # In-memory LRU cache implementation
    └── manager.py           # Cache class (public API)

Public API:

    - ``Cache`` -- main cache class with get/put/contains/remove/clear/stats.
    - ``compute_cache_key()`` -- deterministic key generation.
    - ``CacheStats`` -- statistics snapshot.
    - ``CacheStore`` -- protocol for custom backends.
    - ``MemoryStore`` -- default in-memory LRU backend.
"""

from __future__ import annotations

from docshort.cache.exceptions import CacheError, CacheKeyError, CacheStoreError
from docshort.cache.key import compute_cache_key
from docshort.cache.manager import Cache
from docshort.cache.memory_store import MemoryStore
from docshort.cache.models import CacheEntry, CacheStats
from docshort.cache.store import CacheStore

__all__: list[str] = [
    "Cache",
    "CacheEntry",
    "CacheError",
    "CacheKeyError",
    "CacheStats",
    "CacheStore",
    "CacheStoreError",
    "MemoryStore",
    "compute_cache_key",
]
