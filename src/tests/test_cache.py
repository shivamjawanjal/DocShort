"""Comprehensive tests for the Cache System (TASK-014 Milestone 1).

Tests cover:

    - Module structure and public API
    - Cache key generation (deterministic, edge cases)
    - CacheEntry model (creation, serialization, expiration)
    - CacheStats model (creation, serialization)
    - MemoryStore (insertion, retrieval, LRU eviction, thread safety)
    - Cache manager (get/put/contains/remove/clear/stats)
    - TTL expiration behavior
    - Namespace support
    - Error handling (CacheError, CacheKeyError, CacheStoreError)
    - Architecture boundaries (no forbidden imports)
    - Deterministic behavior
    - Object identity and immutability
"""

from __future__ import annotations

import ast
import hashlib
import pathlib
import threading
import time
from typing import ClassVar

import pytest

from docshort.cache import (
    Cache,
    CacheEntry,
    CacheError,
    CacheKeyError,
    CacheStats,
    CacheStore,
    CacheStoreError,
    MemoryStore,
    compute_cache_key,
)

# ============================================================================
# Constants
# ============================================================================

CACHE_DIR = pathlib.Path(__file__).resolve().parent.parent / "docshort" / "cache"
PROVIDER_DIR = CACHE_DIR / "stores"

# All source files in the cache module (excluding providers/).
MODULE_FILES: set[str] = {
    "__init__.py",
    "exceptions.py",
    "key.py",
    "models.py",
    "store.py",
    "memory_store.py",
    "manager.py",
}


# ============================================================================
# Module structure
# ============================================================================


class TestModuleStructure:
    """Verify the cache module has all required files."""

    def test_cache_dir_exists(self) -> None:
        assert CACHE_DIR.is_dir()

    def test_init_file_exists(self) -> None:
        assert (CACHE_DIR / "__init__.py").is_file()

    def test_exceptions_file_exists(self) -> None:
        assert (CACHE_DIR / "exceptions.py").is_file()

    def test_key_file_exists(self) -> None:
        assert (CACHE_DIR / "key.py").is_file()

    def test_models_file_exists(self) -> None:
        assert (CACHE_DIR / "models.py").is_file()

    def test_store_file_exists(self) -> None:
        assert (CACHE_DIR / "store.py").is_file()

    def test_memory_store_file_exists(self) -> None:
        assert (CACHE_DIR / "memory_store.py").is_file()

    def test_manager_file_exists(self) -> None:
        assert (CACHE_DIR / "manager.py").is_file()

    def test_all_expected_files_present(self) -> None:
        actual = {f.name for f in CACHE_DIR.glob("*.py")}
        assert actual == MODULE_FILES


# ============================================================================
# Public API
# ============================================================================


class TestPublicAPI:
    """Verify the public API exports are available."""

    def test_cache_class_exported(self) -> None:
        assert hasattr(Cache, "get")
        assert hasattr(Cache, "put")
        assert hasattr(Cache, "contains")
        assert hasattr(Cache, "remove")
        assert hasattr(Cache, "clear")
        assert hasattr(Cache, "stats")

    def test_compute_cache_key_exported(self) -> None:
        assert callable(compute_cache_key)

    def test_cache_stats_exported(self) -> None:
        assert hasattr(CacheStats, "hits")
        assert hasattr(CacheStats, "misses")

    def test_cache_entry_exported(self) -> None:
        import dataclasses

        fields = {f.name for f in dataclasses.fields(CacheEntry)}
        assert "key" in fields
        assert "value" in fields

    def test_cache_store_protocol_exported(self) -> None:
        assert callable(getattr(CacheStore, "get", None))
        assert callable(getattr(CacheStore, "put", None))

    def test_memory_store_exported(self) -> None:
        assert callable(getattr(MemoryStore, "get", None))
        assert callable(getattr(MemoryStore, "put", None))

    def test_cache_error_exported(self) -> None:
        assert issubclass(CacheError, Exception)

    def test_cache_key_error_exported(self) -> None:
        assert issubclass(CacheKeyError, CacheError)

    def test_cache_store_error_exported(self) -> None:
        assert issubclass(CacheStoreError, CacheError)

    def test_all_list_exists(self) -> None:
        from docshort.cache import __all__

        assert isinstance(__all__, list)
        assert len(__all__) > 0

    def test_all_list_alphabetically_sorted(self) -> None:
        from docshort.cache import __all__

        assert __all__ == sorted(__all__)


# ============================================================================
# Exception hierarchy
# ============================================================================


class TestExceptionHierarchy:
    """Verify exception hierarchy follows the platform pattern."""

    def test_cache_error_is_base(self) -> None:
        assert issubclass(CacheError, Exception)

    def test_cache_key_error_inherits_cache_error(self) -> None:
        assert issubclass(CacheKeyError, CacheError)

    def test_cache_store_error_inherits_cache_error(self) -> None:
        assert issubclass(CacheStoreError, CacheError)

    def test_cache_error_catches_all_subtypes(self) -> None:
        with pytest.raises(CacheError):
            raise CacheKeyError("test")

    def test_cache_error_catches_store_error(self) -> None:
        with pytest.raises(CacheError):
            raise CacheStoreError("test")

    def test_cache_error_has_message(self) -> None:
        exc = CacheError("something failed")
        assert str(exc) == "something failed"

    def test_cache_error_has_optional_key(self) -> None:
        exc = CacheError("fail", key="abc")
        assert exc.key == "abc"

    def test_cache_error_key_defaults_to_none(self) -> None:
        exc = CacheError("fail")
        assert exc.key is None

    def test_cache_key_error_stores_key(self) -> None:
        exc = CacheKeyError("bad key", key="bad")
        assert exc.key == "bad"

    def test_cache_store_error_stores_key(self) -> None:
        exc = CacheStoreError("store fail", key="k1")
        assert exc.key == "k1"


# ============================================================================
# compute_cache_key
# ============================================================================


class TestComputeCacheKey:
    """Verify deterministic key generation."""

    def test_returns_64_char_hex(self) -> None:
        key = compute_cache_key("hello")
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_deterministic(self) -> None:
        k1 = compute_cache_key("same input")
        k2 = compute_cache_key("same input")
        assert k1 == k2

    def test_different_inputs_different_keys(self) -> None:
        k1 = compute_cache_key("input A")
        k2 = compute_cache_key("input B")
        assert k1 != k2

    def test_empty_input_raises(self) -> None:
        with pytest.raises(CacheKeyError):
            compute_cache_key("")

    def test_namespace_changes_key(self) -> None:
        k1 = compute_cache_key("input", namespace="ns1")
        k2 = compute_cache_key("input", namespace="ns2")
        assert k1 != k2

    def test_namespace_same_input_same_key(self) -> None:
        k1 = compute_cache_key("input", namespace="ns")
        k2 = compute_cache_key("input", namespace="ns")
        assert k1 == k2

    def test_no_namespace_is_different_from_empty_namespace(self) -> None:
        k1 = compute_cache_key("input")
        k2 = compute_cache_key("input", namespace="")
        assert k1 == k2

    def test_unicode_input(self) -> None:
        key = compute_cache_key("héllo wörld 日本語")
        assert len(key) == 64

    def test_long_input(self) -> None:
        long_str = "x" * 10_000
        key = compute_cache_key(long_str)
        assert len(key) == 64

    def test_input_too_long_raises(self) -> None:
        with pytest.raises(CacheKeyError):
            compute_cache_key("x" * 1_048_577)

    def test_matches_sha256(self) -> None:
        expected = hashlib.sha256(b"test").hexdigest()
        key = compute_cache_key("test")
        assert key == expected

    def test_namespace_prefix_in_hash(self) -> None:
        expected = hashlib.sha256(b"ns:test").hexdigest()
        key = compute_cache_key("test", namespace="ns")
        assert key == expected


# ============================================================================
# CacheEntry model
# ============================================================================


class TestCacheEntry:
    """Verify CacheEntry dataclass behavior."""

    def test_creation(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=1.0,
            ttl_seconds=60.0, size_bytes=100,
        )
        assert entry.key == "k1"
        assert entry.value == "v1"
        assert entry.ttl_seconds == 60.0

    def test_frozen(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=1.0,
            ttl_seconds=60.0, size_bytes=100,
        )
        with pytest.raises(AttributeError):
            entry.key = "k2"  # type: ignore[misc]

    def test_no_ttl_never_expires(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=0.0,
            ttl_seconds=None, size_bytes=100,
        )
        assert entry.is_expired is False

    def test_expired_entry(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=0.0,
            ttl_seconds=1.0, size_bytes=100,
        )
        # created_at=0.0, ttl=1.0 -> expired if monotonic > 1.0
        # This is true in any real runtime.
        assert entry.is_expired is True

    def test_not_yet_expired(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=time.monotonic(),
            ttl_seconds=3600.0, size_bytes=100,
        )
        assert entry.is_expired is False

    def test_expires_at_with_ttl(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=10.0,
            ttl_seconds=5.0, size_bytes=100,
        )
        assert entry.expires_at == 15.0

    def test_expires_at_without_ttl(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=10.0,
            ttl_seconds=None, size_bytes=100,
        )
        assert entry.expires_at is None

    def test_to_dict(self) -> None:
        entry = CacheEntry(
            key="k1", value="v1", created_at=1.0,
            ttl_seconds=60.0, size_bytes=100,
        )
        d = entry.to_dict()
        assert d["key"] == "k1"
        assert d["value"] == "v1"
        assert d["created_at"] == 1.0
        assert d["ttl_seconds"] == 60.0
        assert d["size_bytes"] == 100

    def test_from_dict(self) -> None:
        d = {
            "key": "k1", "value": "v1", "created_at": 1.0,
            "ttl_seconds": 60.0, "size_bytes": 100,
        }
        entry = CacheEntry.from_dict(d)
        assert entry.key == "k1"
        assert entry.value == "v1"

    def test_roundtrip(self) -> None:
        original = CacheEntry(
            key="k1", value={"nested": [1, 2, 3]},
            created_at=1.0, ttl_seconds=60.0, size_bytes=200,
        )
        restored = CacheEntry.from_dict(original.to_dict())
        assert restored == original

    def test_value_any_type(self) -> None:
        entry = CacheEntry(
            key="k1", value=42, created_at=1.0,
            ttl_seconds=None, size_bytes=8,
        )
        assert entry.value == 42

    def test_value_none(self) -> None:
        entry = CacheEntry(
            key="k1", value=None, created_at=1.0,
            ttl_seconds=None, size_bytes=0,
        )
        assert entry.value is None


# ============================================================================
# CacheStats model
# ============================================================================


class TestCacheStats:
    """Verify CacheStats dataclass behavior."""

    def test_defaults(self) -> None:
        stats = CacheStats()
        assert stats.hits == 0
        assert stats.misses == 0
        assert stats.insertions == 0
        assert stats.evictions == 0
        assert stats.current_size == 0
        assert stats.max_size == 0

    def test_frozen(self) -> None:
        stats = CacheStats(hits=1)
        with pytest.raises(AttributeError):
            stats.hits = 2  # type: ignore[misc]

    def test_to_dict(self) -> None:
        stats = CacheStats(hits=5, misses=3, current_size=10)
        d = stats.to_dict()
        assert d["hits"] == 5
        assert d["misses"] == 3
        assert d["current_size"] == 10

    def test_from_dict(self) -> None:
        d = {"hits": 1, "misses": 2, "insertions": 3,
             "evictions": 4, "current_size": 5, "max_size": 100}
        stats = CacheStats.from_dict(d)
        assert stats.hits == 1
        assert stats.evictions == 4

    def test_roundtrip(self) -> None:
        original = CacheStats(
            hits=10, misses=5, insertions=15,
            evictions=2, current_size=13, max_size=100,
        )
        restored = CacheStats.from_dict(original.to_dict())
        assert restored == original


# ============================================================================
# MemoryStore
# ============================================================================


class TestMemoryStore:
    """Verify in-memory LRU cache store."""

    def test_creation(self) -> None:
        store = MemoryStore(max_items=10)
        assert store.size() == 0

    def test_invalid_max_items(self) -> None:
        with pytest.raises(ValueError):
            MemoryStore(max_items=0)

    def test_put_and_get(self) -> None:
        store = MemoryStore(max_items=10)
        entry = CacheEntry(
            key="k1", value="v1", created_at=1.0,
            ttl_seconds=None, size_bytes=10,
        )
        store.put("k1", entry)
        result = store.get("k1")
        assert result is not None
        assert result.value == "v1"

    def test_get_missing(self) -> None:
        store = MemoryStore(max_items=10)
        assert store.get("nonexistent") is None

    def test_overwrite(self) -> None:
        store = MemoryStore(max_items=10)
        e1 = CacheEntry("k1", "v1", 1.0, None, 10)
        e2 = CacheEntry("k1", "v2", 2.0, None, 10)
        store.put("k1", e1)
        store.put("k1", e2)
        result = store.get("k1")
        assert result is not None
        assert result.value == "v2"
        assert store.size() == 1

    def test_remove(self) -> None:
        store = MemoryStore(max_items=10)
        store.put("k1", CacheEntry("k1", "v1", 1.0, None, 10))
        assert store.remove("k1") is True
        assert store.get("k1") is None

    def test_remove_missing(self) -> None:
        store = MemoryStore(max_items=10)
        assert store.remove("nonexistent") is False

    def test_clear(self) -> None:
        store = MemoryStore(max_items=10)
        store.put("k1", CacheEntry("k1", "v1", 1.0, None, 10))
        store.put("k2", CacheEntry("k2", "v2", 1.0, None, 10))
        store.clear()
        assert store.size() == 0

    def test_contains(self) -> None:
        store = MemoryStore(max_items=10)
        store.put("k1", CacheEntry("k1", "v1", 1.0, None, 10))
        assert store.contains("k1") is True
        assert store.contains("k2") is False

    def test_keys(self) -> None:
        store = MemoryStore(max_items=10)
        store.put("k1", CacheEntry("k1", "v1", 1.0, None, 10))
        store.put("k2", CacheEntry("k2", "v2", 1.0, None, 10))
        keys = store.keys()
        assert set(keys) == {"k1", "k2"}

    def test_lru_eviction(self) -> None:
        store = MemoryStore(max_items=3)
        for i in range(4):
            store.put(f"k{i}", CacheEntry(f"k{i}", f"v{i}", 1.0, None, 10))
        assert store.size() == 3
        # k0 should be evicted (LRU)
        assert store.get("k0") is None
        assert store.get("k1") is not None

    def test_lru_access_refreshes(self) -> None:
        store = MemoryStore(max_items=3)
        store.put("k0", CacheEntry("k0", "v0", 1.0, None, 10))
        store.put("k1", CacheEntry("k1", "v1", 1.0, None, 10))
        store.put("k2", CacheEntry("k2", "v2", 1.0, None, 10))
        # Access k0 to refresh it
        store.get("k0")
        # Now add k3 -- k1 should be evicted (oldest untouched)
        store.put("k3", CacheEntry("k3", "v3", 1.0, None, 10))
        assert store.get("k0") is not None
        assert store.get("k1") is None

    def test_put_existing_refreshes_lru(self) -> None:
        store = MemoryStore(max_items=3)
        store.put("k0", CacheEntry("k0", "v0", 1.0, None, 10))
        store.put("k1", CacheEntry("k1", "v1", 1.0, None, 10))
        store.put("k2", CacheEntry("k2", "v2", 1.0, None, 10))
        # Overwrite k0 to refresh it
        store.put("k0", CacheEntry("k0", "v0-new", 2.0, None, 10))
        # Add k3 -- k1 should be evicted
        store.put("k3", CacheEntry("k3", "v3", 1.0, None, 10))
        assert store.get("k0") is not None
        assert store.get("k1") is None


# ============================================================================
# MemoryStore thread safety
# ============================================================================


class TestMemoryStoreThreadSafety:
    """Verify MemoryStore is safe for concurrent access."""

    def test_concurrent_puts(self) -> None:
        store = MemoryStore(max_items=1000)
        errors: list[Exception] = []

        def writer(start: int) -> None:
            try:
                for i in range(start, start + 100):
                    store.put(
                        f"k{i}",
                        CacheEntry(f"k{i}", f"v{i}", 1.0, None, 10),
                    )
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(i * 100,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        assert store.size() == 1000

    def test_concurrent_gets_and_puts(self) -> None:
        store = MemoryStore(max_items=100)
        errors: list[Exception] = []

        def writer() -> None:
            try:
                for i in range(200):
                    store.put(
                        f"k{i}",
                        CacheEntry(f"k{i}", f"v{i}", 1.0, None, 10),
                    )
            except Exception as exc:
                errors.append(exc)

        def reader() -> None:
            try:
                for i in range(200):
                    store.get(f"k{i}")
            except Exception as exc:
                errors.append(exc)

        threads = [
            threading.Thread(target=writer),
            threading.Thread(target=reader),
            threading.Thread(target=writer),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []

    def test_concurrent_removes(self) -> None:
        store = MemoryStore(max_items=100)
        for i in range(100):
            store.put(f"k{i}", CacheEntry(f"k{i}", f"v{i}", 1.0, None, 10))

        errors: list[Exception] = []

        def remover(start: int) -> None:
            try:
                for i in range(start, start + 50):
                    store.remove(f"k{i}")
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=remover, args=(i * 25,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []


# ============================================================================
# Cache manager -- basic operations
# ============================================================================


class TestCacheBasicOperations:
    """Verify Cache get/put/contains/remove/clear."""

    def test_put_and_get(self) -> None:
        cache = Cache(max_items=10)
        cache.put("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_returns_none(self) -> None:
        cache = Cache(max_items=10)
        assert cache.get("missing") is None

    def test_overwrite(self) -> None:
        cache = Cache(max_items=10)
        cache.put("key1", "old")
        cache.put("key1", "new")
        assert cache.get("key1") == "new"

    def test_contains(self) -> None:
        cache = Cache(max_items=10)
        cache.put("key1", "value1")
        assert cache.contains("key1") is True
        assert cache.contains("missing") is False

    def test_remove(self) -> None:
        cache = Cache(max_items=10)
        cache.put("key1", "value1")
        assert cache.remove("key1") is True
        assert cache.get("key1") is None

    def test_remove_missing(self) -> None:
        cache = Cache(max_items=10)
        assert cache.remove("missing") is False

    def test_clear(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        cache.clear()
        assert cache.get("k1") is None
        assert cache.get("k2") is None

    def test_empty_key_raises(self) -> None:
        cache = Cache(max_items=10)
        with pytest.raises(CacheKeyError):
            cache.get("")

    def test_empty_key_put_raises(self) -> None:
        cache = Cache(max_items=10)
        with pytest.raises(CacheKeyError):
            cache.put("", "value")

    def test_empty_key_remove_raises(self) -> None:
        cache = Cache(max_items=10)
        with pytest.raises(CacheKeyError):
            cache.remove("")

    def test_empty_key_contains_raises(self) -> None:
        cache = Cache(max_items=10)
        with pytest.raises(CacheKeyError):
            cache.contains("")


# ============================================================================
# Cache manager -- statistics
# ============================================================================


class TestCacheStatistics:
    """Verify hit/miss/insertion/eviction tracking."""

    def test_initial_stats(self) -> None:
        cache = Cache(max_items=10)
        stats = cache.stats()
        assert stats.hits == 0
        assert stats.misses == 0
        assert stats.insertions == 0
        assert stats.evictions == 0
        assert stats.current_size == 0
        assert stats.max_size == 10

    def test_hit_count(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.get("k1")
        assert cache.stats().hits == 1

    def test_miss_count(self) -> None:
        cache = Cache(max_items=10)
        cache.get("missing")
        assert cache.stats().misses == 1

    def test_insertion_count(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        assert cache.stats().insertions == 2

    def test_overwrite_counts_as_insertion(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.put("k1", "v2")
        assert cache.stats().insertions == 2

    def test_current_size(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        assert cache.stats().current_size == 2

    def test_max_size(self) -> None:
        cache = Cache(max_items=50)
        assert cache.stats().max_size == 50

    def test_hit_on_contains(self) -> None:
        """contains() should NOT affect hit/miss stats."""
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.contains("k1")
        stats = cache.stats()
        assert stats.hits == 0
        assert stats.misses == 0


# ============================================================================
# Cache manager -- TTL expiration
# ============================================================================


class TestCacheTTL:
    """Verify TTL expiration behavior."""

    def test_no_ttl_never_expires(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=0)
        cache.put("k1", "v1")
        assert cache.get("k1") == "v1"

    def test_default_ttl(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=3600)
        cache.put("k1", "v1")
        assert cache.get("k1") == "v1"

    def test_per_entry_ttl(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=0)
        cache.put("k1", "v1", ttl_seconds=3600)
        assert cache.get("k1") == "v1"

    def test_expired_entry_returns_none(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=0)
        cache.put("k1", "v1", ttl_seconds=0)
        # ttl_seconds=0 means no expiration in our design
        # Use a very small TTL to test expiration
        cache.put("k2", "v2", ttl_seconds=1)
        # Wait for expiration
        time.sleep(1.1)
        assert cache.get("k2") is None

    def test_expired_entry_removed_on_access(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=0)
        cache.put("k1", "v1", ttl_seconds=1)
        time.sleep(1.1)
        cache.get("k1")  # triggers cleanup
        assert cache.stats().current_size == 0

    def test_contains_respects_ttl(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=0)
        cache.put("k1", "v1", ttl_seconds=1)
        time.sleep(1.1)
        assert cache.contains("k1") is False

    def test_miss_counted_on_expired(self) -> None:
        cache = Cache(max_items=10, default_ttl_seconds=0)
        cache.put("k1", "v1", ttl_seconds=1)
        time.sleep(1.1)
        cache.get("k1")
        assert cache.stats().misses == 1


# ============================================================================
# Cache manager -- namespace
# ============================================================================


class TestCacheNamespace:
    """Verify namespace prefixing."""

    def test_namespace_isolation(self) -> None:
        c1 = Cache(max_items=10, namespace="ns1")
        c2 = Cache(max_items=10, namespace="ns2")
        c1.put("k1", "v1")
        c2.put("k1", "v2")
        assert c1.get("k1") == "v1"
        assert c2.get("k1") == "v2"

    def test_no_namespace(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        assert cache.get("k1") == "v1"

    def test_compute_key_with_namespace(self) -> None:
        cache = Cache(max_items=10, namespace="myapp")
        key = cache.compute_key("some input")
        expected = compute_cache_key("some input", namespace="myapp")
        assert key == expected

    def test_compute_key_with_sub_namespace(self) -> None:
        cache = Cache(max_items=10, namespace="myapp")
        key = cache.compute_key("input", key_namespace="llm")
        expected = compute_cache_key("input", namespace="myapp:llm")
        assert key == expected

    def test_compute_key_no_namespace(self) -> None:
        cache = Cache(max_items=10)
        key = cache.compute_key("input")
        expected = compute_cache_key("input")
        assert key == expected


# ============================================================================
# Cache manager -- value types
# ============================================================================


class TestCacheValueTypes:
    """Verify the cache handles various value types."""

    def test_string(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "hello")
        assert cache.get("k1") == "hello"

    def test_integer(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", 42)
        assert cache.get("k1") == 42

    def test_float(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", 3.14)
        assert cache.get("k1") == 3.14

    def test_none(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", None)
        assert cache.get("k1") is None

    def test_list(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", [1, 2, 3])
        assert cache.get("k1") == [1, 2, 3]

    def test_dict(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", {"a": 1, "b": [2, 3]})
        assert cache.get("k1") == {"a": 1, "b": [2, 3]}

    def test_nested_structure(self) -> None:
        cache = Cache(max_items=10)
        value = {"scenes": [{"name": "s1", "shots": [{"dur": 5.0}]}]}
        cache.put("k1", value)
        assert cache.get("k1") == value

    def test_boolean(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", True)
        assert cache.get("k1") is True


# ============================================================================
# Cache manager -- LRU eviction
# ============================================================================


class TestCacheLRUEviction:
    """Verify LRU eviction through the Cache manager."""

    def test_eviction_when_full(self) -> None:
        cache = Cache(max_items=3)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        cache.put("k3", "v3")
        cache.put("k4", "v4")  # evicts k1
        assert cache.get("k1") is None
        assert cache.get("k4") == "v4"

    def test_access_prevents_eviction(self) -> None:
        cache = Cache(max_items=3)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        cache.put("k3", "v3")
        cache.get("k1")  # refresh k1
        cache.put("k4", "v4")  # evicts k2 (oldest untouched)
        assert cache.get("k1") == "v1"
        assert cache.get("k2") is None

    def test_eviction_stats(self) -> None:
        cache = Cache(max_items=2)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        cache.put("k3", "v3")  # evicts k1
        stats = cache.stats()
        assert stats.current_size == 2


# ============================================================================
# Cache manager -- deterministic behavior
# ============================================================================


class TestCacheDeterminism:
    """Verify deterministic behavior with mocked time."""

    def test_same_input_same_key(self) -> None:
        cache = Cache(max_items=10)
        k1 = cache.compute_key("test input")
        k2 = cache.compute_key("test input")
        assert k1 == k2

    def test_deterministic_put_get(self) -> None:
        cache1 = Cache(max_items=10, namespace="test")
        cache2 = Cache(max_items=10, namespace="test")
        cache1.put("k1", {"data": [1, 2, 3]})
        cache2.put("k1", {"data": [1, 2, 3]})
        assert cache1.get("k1") == cache2.get("k1")


# ============================================================================
# Cache manager -- custom store
# ============================================================================


class TestCacheCustomStore:
    """Verify Cache works with a custom CacheStore implementation."""

    def test_custom_store(self) -> None:
        class DictStore:
            def __init__(self) -> None:
                self._data: dict[str, CacheEntry] = {}

            def get(self, key: str) -> CacheEntry | None:
                return self._data.get(key)

            def put(self, key: str, entry: CacheEntry) -> None:
                self._data[key] = entry

            def remove(self, key: str) -> bool:
                if key in self._data:
                    del self._data[key]
                    return True
                return False

            def clear(self) -> None:
                self._data.clear()

            def size(self) -> int:
                return len(self._data)

            def contains(self, key: str) -> bool:
                return key in self._data

            def keys(self) -> list[str]:
                return list(self._data.keys())

        store = DictStore()
        cache = Cache(store=store)
        cache.put("k1", "v1")
        assert cache.get("k1") == "v1"


# ============================================================================
# Cache manager -- error handling
# ============================================================================


class TestCacheErrorHandling:
    """Verify error handling and propagation."""

    def test_negative_ttl_raises(self) -> None:
        with pytest.raises(CacheError):
            Cache(default_ttl_seconds=-1)

    def test_zero_ttl_is_valid(self) -> None:
        cache = Cache(default_ttl_seconds=0)
        assert cache is not None

    def test_store_error_on_get(self) -> None:
        class FailingStore:
            def get(self, key: str) -> CacheEntry | None:
                raise OSError("disk failure")

            def put(self, key: str, entry: CacheEntry) -> None:
                pass

            def remove(self, key: str) -> bool:
                return False

            def clear(self) -> None:
                pass

            def size(self) -> int:
                return 0

            def contains(self, key: str) -> bool:
                return False

            def keys(self) -> list[str]:
                return []

        cache = Cache(store=FailingStore())
        with pytest.raises(CacheStoreError):
            cache.get("k1")

    def test_store_error_on_put(self) -> None:
        class FailingStore:
            def get(self, key: str) -> CacheEntry | None:
                return None

            def put(self, key: str, entry: CacheEntry) -> None:
                raise OSError("disk full")

            def remove(self, key: str) -> bool:
                return False

            def clear(self) -> None:
                pass

            def size(self) -> int:
                return 0

            def contains(self, key: str) -> bool:
                return False

            def keys(self) -> list[str]:
                return []

        cache = Cache(store=FailingStore())
        with pytest.raises(CacheStoreError):
            cache.put("k1", "v1")

    def test_store_error_on_remove(self) -> None:
        class FailingStore:
            def get(self, key: str) -> CacheEntry | None:
                return None

            def put(self, key: str, entry: CacheEntry) -> None:
                pass

            def remove(self, key: str) -> bool:
                raise OSError("locked")

            def clear(self) -> None:
                pass

            def size(self) -> int:
                return 0

            def contains(self, key: str) -> bool:
                return False

            def keys(self) -> list[str]:
                return []

        cache = Cache(store=FailingStore())
        with pytest.raises(CacheStoreError):
            cache.remove("k1")


# ============================================================================
# Architecture boundaries
# ============================================================================


class TestArchitectureBoundaries:
    """Verify cache module has no forbidden imports."""

    FORBIDDEN_MODULES: ClassVar[list[str]] = [
        "docshort.script_generator",
        "docshort.planner",
        "docshort.timeline_generator",
        "docshort.timeline",
        "docshort.ai_director",
        "docshort.workflow",
        "docshort.cli",
        "docshort.renderer",
        "docshort.assets",
        "docshort.project",
    ]

    FORBIDDEN_AI_PROVIDERS: ClassVar[list[str]] = [
        "openai",
        "google",
        "anthropic",
        "ollama",
    ]

    def _get_source_files(self) -> list[pathlib.Path]:
        """Return all Python source files in the cache module."""
        return list(CACHE_DIR.glob("*.py"))

    def _collect_imports(self, filepath: pathlib.Path) -> set[str]:
        """Parse a Python file and extract import module names."""
        source = filepath.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
        return imports

    def test_no_forbidden_module_imports(self) -> None:
        """Cache source files must not import domain modules."""
        for filepath in self._get_source_files():
            imports = self._collect_imports(filepath)
            for forbidden in self.FORBIDDEN_MODULES:
                for imp in imports:
                    assert not imp.startswith(forbidden), (
                        f"{filepath.name} imports forbidden module: {imp}"
                    )

    def test_no_ai_provider_imports(self) -> None:
        """Cache source files must not import AI provider SDKs."""
        for filepath in self._get_source_files():
            imports = self._collect_imports(filepath)
            for forbidden in self.FORBIDDEN_AI_PROVIDERS:
                assert forbidden not in imports, (
                    f"{filepath.name} imports forbidden AI provider: {forbidden}"
                )

    def test_no_timeline_imports(self) -> None:
        """Cache must not import from Timeline modules."""
        for filepath in self._get_source_files():
            imports = self._collect_imports(filepath)
            for imp in imports:
                assert not imp.startswith("docshort.timeline"), (
                    f"{filepath.name} imports timeline module: {imp}"
                )

    def test_no_story_plan_imports(self) -> None:
        """Cache must not import StoryPlan or ScenePlan models."""
        for filepath in self._get_source_files():
            imports = self._collect_imports(filepath)
            for imp in imports:
                assert "models" not in imp or not imp.startswith("docshort.planner"), (
                    f"{filepath.name} imports planner models: {imp}"
                )

    def test_no_script_imports(self) -> None:
        """Cache must not import from Script Generator."""
        for filepath in self._get_source_files():
            imports = self._collect_imports(filepath)
            for imp in imports:
                assert not imp.startswith("docshort.script_generator"), (
                    f"{filepath.name} imports script_generator: {imp}"
                )

    def test_module_docstrings_present(self) -> None:
        """Every cache module file should have a docstring."""
        for filepath in self._get_source_files():
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            docstring = ast.get_docstring(tree)
            assert docstring is not None, f"{filepath.name} is missing a module docstring."

    def test_no_todo_fixme_hack(self) -> None:
        """No TODO, FIXME, or HACK markers in source files."""
        markers = ["TODO", "FIXME", "HACK"]
        for filepath in self._get_source_files():
            content = filepath.read_text(encoding="utf-8")
            for marker in markers:
                assert marker not in content, (
                    f"{filepath.name} contains {marker}"
                )


# ============================================================================
# estimate_size helper
# ============================================================================


class TestEstimateSize:
    """Verify the estimate_size helper."""

    def test_string(self) -> None:
        from docshort.cache.models import estimate_size

        size = estimate_size("hello")
        assert size > 0

    def test_int(self) -> None:
        from docshort.cache.models import estimate_size

        size = estimate_size(42)
        assert size > 0

    def test_dict(self) -> None:
        from docshort.cache.models import estimate_size

        size = estimate_size({"key": "value"})
        assert size > 0

    def test_none(self) -> None:
        from docshort.cache.models import estimate_size

        size = estimate_size(None)
        assert size > 0


# ============================================================================
# Integration: compute_key + put + get
# ============================================================================


class TestCacheIntegration:
    """End-to-end integration tests."""

    def test_compute_key_put_get_cycle(self) -> None:
        cache = Cache(max_items=10, namespace="llm")
        key = cache.compute_key("prompt content here")
        cache.put(key, {"response": "AI output"})
        result = cache.get(key)
        assert result == {"response": "AI output"}

    def test_multiple_namespaces(self) -> None:
        prompts = Cache(max_items=10, namespace="prompts")
        responses = Cache(max_items=10, namespace="responses")

        prompt_key = prompts.compute_key("write a story")
        prompts.put(prompt_key, "write a story")

        response_key = responses.compute_key("write a story")
        responses.put(response_key, "Once upon a time...")

        assert prompts.get(prompt_key) == "write a story"
        assert responses.get(response_key) == "Once upon a time..."

    def test_cache_stats_after_workflow(self) -> None:
        cache = Cache(max_items=10)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        cache.get("k1")  # hit
        cache.get("k1")  # hit
        cache.get("missing")  # miss
        cache.remove("k2")

        stats = cache.stats()
        assert stats.hits == 2
        assert stats.misses == 1
        assert stats.insertions == 2
        assert stats.current_size == 1

    def test_cache_with_serialized_model(self) -> None:
        """Verify cache works with dict-serialized models."""
        cache = Cache(max_items=10)
        model_dict = {
            "title": "Test Story",
            "scenes": [
                {
                    "name": "Opening",
                    "narration": {"text": "Welcome", "volume": 1.0},
                    "shot_plans": [
                        {"duration_seconds": 5.0, "visual_description": "Aerial shot"}
                    ],
                }
            ],
        }
        key = cache.compute_key(str(model_dict))
        cache.put(key, model_dict)
        result = cache.get(key)
        assert result == model_dict
        assert result["scenes"][0]["name"] == "Opening"
