"""Cache manager -- the public API for the Cache System.

Coordinates key generation, storage, lookup, expiration,
invalidation, and statistics into a single deterministic
pipeline.

Design:

    - ``Cache`` accepts a ``CacheStore`` (or creates a default
      ``MemoryStore``) and configuration parameters.
    - It does NOT import from Script Generator, Scene Planner,
      Timeline Generator, AI Director, or Workflow Engine.
    - It does NOT call LLMs, build prompts, or parse responses.
    - It owns ONLY: key generation, storage, lookup, expiration,
      invalidation, and statistics.
    - Thread-safe: all public methods are safe for concurrent use.

Exception Handling:

    - ``CacheKeyError`` -- invalid key input.
    - ``CacheStoreError`` -- storage backend failure.
    - Expired entries are silently removed on access (transparent
      to the caller -- ``get()`` returns ``None``).

Public API:

    - ``Cache`` -- main cache class.
"""

from __future__ import annotations

import contextlib
import threading
import time
from typing import Any

from docshort.cache.exceptions import CacheError, CacheKeyError, CacheStoreError
from docshort.cache.key import compute_cache_key
from docshort.cache.memory_store import MemoryStore
from docshort.cache.models import CacheEntry, CacheStats, estimate_size
from docshort.cache.store import CacheStore


class Cache:
    """In-memory cache with TTL, LRU eviction, and statistics.

    The cache is a thin orchestration layer over a ``CacheStore``.
    It handles:

        - Optional namespace prefixing of keys.
        - Automatic expiration on access.
        - Statistics tracking (hits, misses, insertions, evictions).
        - Thread-safe operations.

    The cache does NOT:

        - Know about Script, StoryPlan, ScenePlan, or Timeline.
        - Call LLMs or build prompts.
        - Perform retries or caching of its own state.

    Usage::

        cache = Cache(max_items=100, default_ttl_seconds=3600)
        cache.put("my-key", {"data": "value"})
        result = cache.get("my-key")

    Args:
        store:               A ``CacheStore`` backend.  If ``None``,
                             a default ``MemoryStore`` is created.
        max_items:           Maximum cache entries (used only when
                             *store* is ``None``).
        default_ttl_seconds: Default TTL for entries without an
                             explicit TTL.  ``0`` means no expiration.
        namespace:           Optional prefix for all keys.

    """

    def __init__(
        self,
        store: CacheStore | None = None,
        max_items: int = 100,
        default_ttl_seconds: int = 86400,
        namespace: str = "",
    ) -> None:
        """Initialize the Cache.

        Args:
            store:               A ``CacheStore`` backend.  If ``None``,
                                 a default ``MemoryStore`` is created.
            max_items:           Maximum cache entries (used only when
                                 *store* is ``None``).
            default_ttl_seconds: Default TTL for entries without an
                                 explicit TTL.  ``0`` means no expiration.
            namespace:           Optional prefix for all keys.

        Raises:
            CacheError: If *default_ttl_seconds* is negative.

        """
        if default_ttl_seconds < 0:
            raise CacheError(
                f"default_ttl_seconds must be >= 0, got {default_ttl_seconds}",
            )
        if store is not None:
            self._store: CacheStore = store
        else:
            self._store = MemoryStore(max_items=max_items)
        self._default_ttl = default_ttl_seconds if default_ttl_seconds > 0 else None
        self._namespace = namespace
        self._hits = 0
        self._misses = 0
        self._insertions = 0
        self._evictions_before = 0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, key: str) -> Any | None:
        """Retrieve a value by key.

        If the entry exists but has expired, it is silently removed
        and ``None`` is returned.

        Args:
            key: The cache key to look up.

        Returns:
            The cached value, or ``None`` if not found or expired.

        Raises:
            CacheKeyError: If *key* is empty.

        """
        self._validate_key(key)
        full_key = self._full_key(key)

        try:
            entry = self._store.get(full_key)
        except Exception as exc:
            raise CacheStoreError(
                f"Store get failed for key '{key}': {exc}",
                key=key,
            ) from exc

        if entry is None:
            with self._lock:
                self._misses += 1
            return None

        if entry.is_expired:
            self._remove_entry(full_key)
            with self._lock:
                self._misses += 1
            return None

        with self._lock:
            self._hits += 1
        return entry.value

    def put(
        self,
        key: str,
        value: Any,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store a value with an optional TTL.

        If the key already exists, the old value is overwritten.
        If the store is at capacity, the least recently used
        entry is evicted.

        Args:
            key:        The cache key.
            value:      The value to cache.
            ttl_seconds: Time-to-live in seconds.  ``None`` uses
                         the default TTL.  ``0`` means no expiration.

        Raises:
            CacheKeyError: If *key* is empty.

        """
        self._validate_key(key)
        full_key = self._full_key(key)

        effective_ttl: float | None
        if ttl_seconds is not None:
            effective_ttl = float(ttl_seconds) if ttl_seconds > 0 else None
        else:
            effective_ttl = self._default_ttl

        entry = CacheEntry(
            key=full_key,
            value=value,
            created_at=time.monotonic(),
            ttl_seconds=effective_ttl,
            size_bytes=estimate_size(value),
        )

        # Store the entry.
        try:
            self._store.put(full_key, entry)
        except Exception as exc:
            raise CacheStoreError(
                f"Store put failed for key '{key}': {exc}",
                key=key,
            ) from exc

        with self._lock:
            self._insertions += 1

    def contains(self, key: str) -> bool:
        """Check whether a key exists and is not expired.

        Args:
            key: The cache key to check.

        Returns:
            ``True`` if the key exists and is valid.

        Raises:
            CacheKeyError: If *key* is empty.

        """
        self._validate_key(key)
        full_key = self._full_key(key)

        try:
            entry = self._store.get(full_key)
        except Exception as exc:
            raise CacheStoreError(
                f"Store contains failed for key '{key}': {exc}",
                key=key,
            ) from exc

        if entry is None:
            return False

        if entry.is_expired:
            self._remove_entry(full_key)
            return False

        return True

    def remove(self, key: str) -> bool:
        """Remove an entry by key.

        Args:
            key: The cache key to remove.

        Returns:
            ``True`` if the entry was found and removed,
            ``False`` otherwise.

        Raises:
            CacheKeyError: If *key* is empty.

        """
        self._validate_key(key)
        full_key = self._full_key(key)

        try:
            return self._store.remove(full_key)
        except Exception as exc:
            raise CacheStoreError(
                f"Store remove failed for key '{key}': {exc}",
                key=key,
            ) from exc

    def clear(self) -> None:
        """Remove all entries from the cache."""
        try:
            self._store.clear()
        except Exception as exc:
            raise CacheStoreError(
                f"Store clear failed: {exc}",
            ) from exc

    def stats(self) -> CacheStats:
        """Return current cache statistics.

        Returns:
            A ``CacheStats`` with current counters.

        """
        try:
            current_size = self._store.size()
        except Exception as exc:
            raise CacheStoreError(
                f"Store size failed: {exc}",
            ) from exc

        with self._lock:
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                insertions=self._insertions,
                evictions=self._evictions_before,
                current_size=current_size,
                max_size=self._max_size(),
            )

    # ------------------------------------------------------------------
    # Key generation
    # ------------------------------------------------------------------

    def compute_key(
        self,
        input_str: str,
        key_namespace: str = "",
    ) -> str:
        """Compute a deterministic cache key.

        This is a convenience method that delegates to
        ``compute_cache_key()`` with the cache's namespace.

        Args:
            input_str:    The string to hash.
            key_namespace: Optional sub-namespace within the
                           cache's namespace.

        Returns:
            A 64-character hex string.

        """
        effective_ns = (
            f"{self._namespace}:{key_namespace}"
            if self._namespace and key_namespace
            else self._namespace or key_namespace
        )
        return compute_cache_key(input_str, namespace=effective_ns)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _validate_key(self, key: str) -> None:
        """Validate that a key is non-empty.

        Raises:
            CacheKeyError: If *key* is empty or None.

        """
        if not key:
            raise CacheKeyError(
                "Cache key must not be empty.",
                key=key if key else None,
            )

    def _full_key(self, key: str) -> str:
        """Prefix a key with the namespace.

        Args:
            key: The raw cache key.

        Returns:
            The namespaced key.

        """
        if self._namespace:
            return f"{self._namespace}:{key}"
        return key

    def _remove_entry(self, full_key: str) -> None:
        """Remove an expired entry from the store.

        Args:
            full_key: The fully qualified (namespaced) key.

        """
        with contextlib.suppress(Exception):
            self._store.remove(full_key)

    def _max_size(self) -> int:
        """Return the maximum cache size.

        Returns:
            The max_items if using the default MemoryStore,
            or 0 if using a custom store.

        """
        if isinstance(self._store, MemoryStore):
            return self._store._max_items
        return 0
