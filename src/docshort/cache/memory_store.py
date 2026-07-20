"""In-memory LRU cache store.

Implements ``CacheStore`` using an ``OrderedDict`` for O(1) LRU
eviction.  Thread-safe via ``threading.Lock``.

Design:

    - Least Recently Used (LRU) eviction when capacity is reached.
    - Accessing an entry (``get``) moves it to the most-recently-used
      end.
    - New insertions go to the most-recently-used end.
    - Eviction removes from the least-recently-used end.
    - No I/O, no disk, no external dependencies.
    - Deterministic given the same sequence of operations.
"""

from __future__ import annotations

import threading
from collections import OrderedDict

from docshort.cache.models import CacheEntry


class MemoryStore:
    """In-memory LRU cache store.

    Uses ``collections.OrderedDict`` for O(1) access and eviction.
    All operations are protected by a ``threading.Lock``.

    Args:
        max_items: Maximum number of entries.  Must be >= 1.

    Raises:
        ValueError: If *max_items* < 1.

    """

    def __init__(self, max_items: int = 100) -> None:
        """Initialize the in-memory store.

        Args:
            max_items: Maximum number of entries.  Must be >= 1.

        Raises:
            ValueError: If *max_items* < 1.

        """
        if max_items < 1:
            raise ValueError(
                f"max_items must be >= 1, got {max_items}",
            )
        self._max_items = max_items
        self._data: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> CacheEntry | None:
        """Retrieve an entry by key, moving it to MRU position.

        Args:
            key: The cache key to look up.

        Returns:
            The ``CacheEntry`` if found, ``None`` otherwise.

        """
        with self._lock:
            entry = self._data.get(key)
            if entry is not None:
                self._data.move_to_end(key)
            return entry

    def put(self, key: str, entry: CacheEntry) -> None:
        """Store an entry, evicting LRU if at capacity.

        If the key already exists, the old entry is replaced
        and the key is moved to the MRU position.

        Args:
            key:   The cache key.
            entry: The entry to store.

        """
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                self._data[key] = entry
            else:
                if len(self._data) >= self._max_items:
                    self._data.popitem(last=False)
                self._data[key] = entry

    def remove(self, key: str) -> bool:
        """Remove an entry by key.

        Args:
            key: The cache key to remove.

        Returns:
            ``True`` if the entry was found and removed,
            ``False`` otherwise.

        """
        with self._lock:
            if key in self._data:
                del self._data[key]
                return True
            return False

    def clear(self) -> None:
        """Remove all entries from the store."""
        with self._lock:
            self._data.clear()

    def size(self) -> int:
        """Return the number of entries in the store.

        Returns:
            The current entry count.

        """
        with self._lock:
            return len(self._data)

    def contains(self, key: str) -> bool:
        """Check whether a key exists in the store.

        Args:
            key: The cache key to check.

        Returns:
            ``True`` if the key exists, ``False`` otherwise.

        """
        with self._lock:
            return key in self._data

    def keys(self) -> list[str]:
        """Return all keys in the store.

        Returns:
            A list of all cache keys in insertion order.

        """
        with self._lock:
            return list(self._data.keys())
