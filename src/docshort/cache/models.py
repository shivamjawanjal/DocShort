"""Cache data models.

Internal data structures used by the cache store and manager.
These models are not part of the public API but are documented
for clarity.

Design:

    - ``CacheEntry`` wraps a cached value with metadata (timing,
      size tracking).
    - ``CacheStats`` tracks hit/miss/insertion/eviction counters.
    - Both are frozen dataclasses with ``to_dict()`` / ``from_dict()``
      for serialization roundtrips.
    - No external dependencies.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# CacheEntry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CacheEntry:
    """A single cached entry with metadata.

    Attributes:
        key:         The cache key (64-char hex string).
        value:       The cached value (any serializable object).
        created_at:  Monotonic timestamp of insertion.
        ttl_seconds: Time-to-live in seconds, or ``None`` for no
                     expiration.
        size_bytes:  Estimated memory footprint (approximate).

    """

    key: str
    value: Any
    created_at: float
    ttl_seconds: float | None
    size_bytes: int

    @property
    def is_expired(self) -> bool:
        """Check whether this entry has exceeded its TTL.

        Returns:
            ``True`` if the entry has expired, ``False`` otherwise.
            Entries without a TTL never expire.

        """
        if self.ttl_seconds is None:
            return False
        elapsed = time.monotonic() - self.created_at
        return elapsed > self.ttl_seconds

    @property
    def expires_at(self) -> float | None:
        """Return the absolute expiration time, or ``None``.

        Returns:
            The monotonic timestamp when this entry expires,
            or ``None`` if it has no TTL.

        """
        if self.ttl_seconds is None:
            return None
        return self.created_at + self.ttl_seconds

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dictionary.

        Returns:
            A dictionary suitable for JSON serialization.

        """
        return {
            "key": self.key,
            "value": self.value,
            "created_at": self.created_at,
            "ttl_seconds": self.ttl_seconds,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CacheEntry:
        """Deserialize from a dictionary.

        Args:
            data: A dictionary as produced by ``to_dict()``.

        Returns:
            A ``CacheEntry`` instance.

        """
        return cls(
            key=data["key"],
            value=data["value"],
            created_at=data["created_at"],
            ttl_seconds=data["ttl_seconds"],
            size_bytes=data["size_bytes"],
        )


# ---------------------------------------------------------------------------
# CacheStats
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CacheStats:
    """Cache performance statistics.

    Attributes:
        hits:         Number of successful lookups (key found,
                      not expired).
        misses:       Number of failed lookups (key not found
                      or expired).
        insertions:   Number of entries inserted (including
                      overwrites).
        evictions:    Number of entries evicted due to capacity.
        current_size: Current number of entries in the store.
        max_size:     Maximum number of entries allowed.

    """

    hits: int = 0
    misses: int = 0
    insertions: int = 0
    evictions: int = 0
    current_size: int = 0
    max_size: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dictionary.

        Returns:
            A dictionary suitable for JSON serialization.

        """
        return {
            "hits": self.hits,
            "misses": self.misses,
            "insertions": self.insertions,
            "evictions": self.evictions,
            "current_size": self.current_size,
            "max_size": self.max_size,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CacheStats:
        """Deserialize from a dictionary.

        Args:
            data: A dictionary as produced by ``to_dict()``.

        Returns:
            A ``CacheStats`` instance.

        """
        return cls(
            hits=data["hits"],
            misses=data["misses"],
            insertions=data["insertions"],
            evictions=data["evictions"],
            current_size=data["current_size"],
            max_size=data["max_size"],
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def estimate_size(value: Any) -> int:
    """Estimate the memory footprint of a value.

    Uses ``sys.getsizeof()`` for top-level estimation.  For nested
    containers, this is approximate (does not recurse into children).

    Args:
        value: The value to estimate.

    Returns:
        Estimated size in bytes.

    """
    return sys.getsizeof(value)
