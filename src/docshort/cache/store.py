"""Cache store protocol.

Defines the ``CacheStore`` protocol that all storage backends must
satisfy.  This enables swapping between memory, disk, Redis, or
other backends without changing the cache manager.

Design:

    - ``CacheStore`` is a ``Protocol`` (structural subtyping).
    - Implementations must be thread-safe.
    - The protocol is intentionally minimal: get, put, remove,
      clear, size, contains, keys.
    - No domain knowledge -- the store only knows about keys and
      entries.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from docshort.cache.models import CacheEntry


@runtime_checkable
class CacheStore(Protocol):
    """Protocol defining the cache storage interface.

    Any class implementing these methods satisfies this protocol
    via structural subtyping.

    Thread Safety:

        All implementations must be thread-safe.  Concurrent calls
        to get/put/remove must not corrupt internal state.

    """

    def get(self, key: str) -> CacheEntry | None:
        """Retrieve an entry by key.

        Args:
            key: The cache key to look up.

        Returns:
            The ``CacheEntry`` if found, ``None`` otherwise.

        """
        ...  # pragma: no cover

    def put(self, key: str, entry: CacheEntry) -> None:
        """Store an entry.

        If the key already exists, the old entry is replaced.
        If the store is at capacity, the least recently used
        entry is evicted.

        Args:
            key:   The cache key.
            entry: The entry to store.

        """
        ...  # pragma: no cover

    def remove(self, key: str) -> bool:
        """Remove an entry by key.

        Args:
            key: The cache key to remove.

        Returns:
            ``True`` if the entry was found and removed,
            ``False`` otherwise.

        """
        ...  # pragma: no cover

    def clear(self) -> None:
        """Remove all entries from the store."""
        ...  # pragma: no cover

    def size(self) -> int:
        """Return the number of entries in the store.

        Returns:
            The current entry count.

        """
        ...  # pragma: no cover

    def contains(self, key: str) -> bool:
        """Check whether a key exists in the store.

        Args:
            key: The cache key to check.

        Returns:
            ``True`` if the key exists, ``False`` otherwise.

        """
        ...  # pragma: no cover

    def keys(self) -> list[str]:
        """Return all keys in the store.

        Returns:
            A list of all cache keys.  Order is not guaranteed.

        """
        ...  # pragma: no cover
