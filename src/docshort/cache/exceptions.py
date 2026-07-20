"""Cache exception hierarchy.

All exceptions inherit from ``CacheError``.  The hierarchy follows
the standalone pattern established by the Script Generator and
Scene Planner exception modules.

Exception Hierarchy::

    CacheError
    ├── CacheKeyError       # Invalid or malformed cache key
    └── CacheStoreError     # Storage backend failure

Exception Rules:

1. All errors are ``CacheError`` subtypes -- catchable by
   ``except CacheError:``.
2. No silent failures -- every error produces an exception.
3. Every exception includes a human-readable ``message``.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class CacheError(Exception):
    """Base exception for all Cache errors.

    Catchable by: ``except CacheError:`` or ``except Exception:``.

    Attributes:
        message: Human-readable error description.
        key:     Optional cache key related to the error.

    """

    def __init__(
        self,
        message: str,
        key: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            key:     Optional cache key related to the error.

        """
        self.key = key
        super().__init__(message)


# ---------------------------------------------------------------------------
# Key errors
# ---------------------------------------------------------------------------


class CacheKeyError(CacheError):
    """Invalid or malformed cache key.

    Raised when:

        - The key is empty or None.
        - The key contains forbidden characters.
        - The key exceeds maximum length.

    Attributes:
        message: Human-readable error description.
        key:     The offending cache key.

    """


# ---------------------------------------------------------------------------
# Store errors
# ---------------------------------------------------------------------------


class CacheStoreError(CacheError):
    """Storage backend failure.

    Raised when:

        - The storage backend raises an unexpected error.
        - A write operation fails.
        - A read operation fails due to backend issues.

    Attributes:
        message: Human-readable error description.
        key:     Optional cache key related to the error.

    """
