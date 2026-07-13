"""SHA-256 checksum computation and verification for asset files.

Provides deterministic, cross-platform checksum operations used by the
Asset Manager for integrity verification and duplicate detection.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

logger = logging.getLogger("docshort.assets.checksum")

# Buffer size for streaming hash computation (64 KiB).
_BUFFER_SIZE: int = 65_536


def compute_sha256(path: Path) -> str:
    """Compute the SHA-256 hex digest of a file.

    Reads the file in streaming fashion to handle large media files
    without loading the entire content into memory.

    Args:
        path: Absolute path to the file.

    Returns:
        64-character lowercase hex string of the SHA-256 digest.

    Raises:
        FileNotFoundError: If the file does not exist.
        PermissionError: If the file is not readable.

    """
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(_BUFFER_SIZE)
            if not chunk:
                break
            h.update(chunk)
    digest = h.hexdigest()
    logger.debug("Computed SHA-256 for '%s': %s", path, digest[:16])
    return digest


def verify_checksum(path: Path, expected: str) -> bool:
    """Verify that a file's SHA-256 matches the expected digest.

    Args:
        path: Absolute path to the file.
        expected: Expected 64-character hex SHA-256 digest.

    Returns:
        ``True`` if the checksum matches, ``False`` otherwise.

    Raises:
        FileNotFoundError: If the file does not exist.
        PermissionError: If the file is not readable.

    """
    actual = compute_sha256(path)
    if actual == expected:
        logger.debug("Checksum verified for '%s'", path)
        return True
    logger.warning(
        "Checksum mismatch for '%s': expected %s, got %s",
        path,
        expected[:16],
        actual[:16],
    )
    return False


def compute_content_hash(data: bytes) -> str:
    """Compute the SHA-256 hex digest of raw bytes.

    Used for in-memory content hashing (e.g. during import).

    Args:
        data: Raw bytes to hash.

    Returns:
        64-character lowercase hex string.

    """
    return hashlib.sha256(data).hexdigest()
