"""Validation layer for the Asset Loader subsystem.

This module validates asset file paths before they are loaded.
Validation rules cover:

    - File existence
    - Supported file extension
    - Non-empty file content

All validation raises ``AssetValidationError`` (or a subclass) on
failure.  This module never raises any other exception type.

Public API:

    - ``validate_asset()``              -- validate an asset path
    - ``is_supported_extension()``      -- check extension support
    - ``SUPPORTED_EXTENSIONS``          -- mapping of extensions to kinds
"""

from __future__ import annotations

import os

from docshort.renderer.asset_exceptions import (
    AssetValidationError,
    UnsupportedAssetError,
)
from docshort.renderer.asset_models import (
    AssetKind,
)

# ---------------------------------------------------------------------------
# Supported extensions
# ---------------------------------------------------------------------------

SUPPORTED_EXTENSIONS: dict[str, AssetKind] = {
    ".png": AssetKind.IMAGE,
    ".jpg": AssetKind.IMAGE,
    ".jpeg": AssetKind.IMAGE,
    ".webp": AssetKind.IMAGE,
    ".mp4": AssetKind.VIDEO,
    ".mov": AssetKind.VIDEO,
    ".avi": AssetKind.VIDEO,
    ".wav": AssetKind.AUDIO,
    ".mp3": AssetKind.AUDIO,
    ".ogg": AssetKind.AUDIO,
    ".ttf": AssetKind.FONT,
    ".otf": AssetKind.FONT,
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_extension(path: str) -> str:
    """Extract the lowercase file extension from *path*.

    Args:
        path: File path.

    Returns:
        The lowercase extension including the leading dot.

    """
    _, ext = os.path.splitext(path)
    return ext.lower()


# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------


def _validate_exists(path: str) -> None:
    """Validate that the file at *path* exists.

    Raises:
        AssetValidationError: If the file does not exist.

    """
    if not os.path.isfile(path):
        raise AssetValidationError(
            f"Asset file not found: {path}.",
            stage="validation",
            path=path,
        )


def _validate_extension(path: str) -> None:
    """Validate that the file extension is supported.

    Raises:
        UnsupportedAssetError: If the extension is not supported.

    """
    ext = _get_extension(path)
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedAssetError(
            f"Unsupported asset extension: {ext}. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}.",
            stage="validation",
            path=path,
        )


def _validate_non_empty(path: str) -> None:
    """Validate that the file is not empty (size > 0).

    Raises:
        AssetValidationError: If the file is empty.

    """
    file_size: int = os.path.getsize(path)
    if file_size == 0:
        raise AssetValidationError(
            f"Asset file is empty: {path}.",
            stage="validation",
            path=path,
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def is_supported_extension(path: str) -> bool:
    """Check whether the file extension of *path* is supported.

    Args:
        path: File path.

    Returns:
        True if the extension is in the supported list.

    """
    return _get_extension(path) in SUPPORTED_EXTENSIONS


def validate_asset(path: str) -> None:
    """Validate an asset file path.

    Checks in the following order:

    1. File exists.
    2. Extension is supported.
    3. File is non-empty.

    This function raises ``AssetValidationError`` on the
    **first** validation failure.  It does not collect all errors.

    Args:
        path: Path to the asset file.

    Raises:
        AssetValidationError: If any check fails.

    """
    _validate_exists(path)
    _validate_extension(path)
    _validate_non_empty(path)
