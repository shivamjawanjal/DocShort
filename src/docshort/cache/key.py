"""Deterministic cache key generation.

Provides a single authoritative function for computing cache keys
from input strings.  Keys are SHA-256 hex digests, ensuring:

    - Determinism: same input always produces the same key.
    - Stability: no randomness, timestamps, or UUIDs.
    - Uniformity:均匀 distribution across key space.
    - Fixed length: always 64 characters.

Design:

    - ``compute_cache_key()`` is the only public function.
    - No side effects, no I/O, no external dependencies.
    - Uses ``hashlib.sha256`` (consistent with
      ``docshort.assets.checksum``).
"""

from __future__ import annotations

import hashlib

# Maximum allowed input length (1 MB).
_MAX_INPUT_LENGTH: int = 1_048_576


def compute_cache_key(
    input_str: str,
    namespace: str = "",
) -> str:
    """Compute a deterministic SHA-256 cache key.

    The key is a 64-character lowercase hex string derived from
    the SHA-256 hash of the input.  An optional namespace prefix
    is prepended before hashing to separate key spaces.

    Args:
        input_str: The string to hash.  Must not be empty.
        namespace: Optional namespace prefix.  When provided, the
            effective input is ``"{namespace}:{input_str}"``.

    Returns:
        A 64-character lowercase hex string.

    Raises:
        CacheKeyError: If *input_str* is empty or exceeds the
            maximum length.

    """
    from docshort.cache.exceptions import CacheKeyError

    if not input_str:
        raise CacheKeyError(
            "Cache key input must not be empty.",
            key="",
        )

    if len(input_str) > _MAX_INPUT_LENGTH:
        raise CacheKeyError(
            f"Cache key input exceeds maximum length "
            f"({_MAX_INPUT_LENGTH} bytes).",
            key=input_str[:64],
        )

    content = f"{namespace}:{input_str}" if namespace else input_str
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
