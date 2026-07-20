"""Exception hierarchy for the Asset Loader subsystem.

This module defines all exceptions raised by the Asset Loader
subsystem.  The hierarchy mirrors the existing Renderer module
exception pattern.

Hierarchy::

    RendererError  (from renderer.exceptions)
    └── AssetLoadError              (base for asset loading)
        ├── AssetNotFoundError      (file not found)
        ├── AssetValidationError    (validation failure)
        ├── UnsupportedAssetError   (unsupported format)
        └── CorruptAssetError       (corrupt or unreadable file)

All custom exceptions carry optional ``stage`` and ``path``
attributes (inherited from ``RendererError``).

Public API:

    - ``AssetLoadError``         -- base exception for asset loading
    - ``AssetNotFoundError``     -- file not found
    - ``AssetValidationError``   -- validation failure
    - ``UnsupportedAssetError``  -- unsupported format
    - ``CorruptAssetError``      -- corrupt or unreadable file
"""

from __future__ import annotations

from docshort.renderer.exceptions import RendererError

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class AssetLoadError(RendererError):
    """Base exception for all Asset Loader errors.

    All asset-loader-specific exceptions inherit from this class.
    It is not intended to be raised directly.

    Args:
        message: Human-readable error description.
        stage:   Optional stage identifier.
        path:    Optional field path indicating the source of the error.

    """


# ---------------------------------------------------------------------------
# Specialised exceptions
# ---------------------------------------------------------------------------


class AssetNotFoundError(AssetLoadError):
    """Raised when an asset file cannot be found on disk.

    Example::

        raise AssetNotFoundError(
            "Asset file not found: /path/to/missing.png",
            stage="load",
            path="/path/to/missing.png",
        )

    """


class AssetValidationError(AssetLoadError):
    """Raised when an asset fails validation checks.

    Example::

        raise AssetValidationError(
            "Unsupported asset format: .xyz",
            stage="validation",
            path="input.mp4",
        )

    """


class UnsupportedAssetError(AssetLoadError):
    """Raised when an asset file format is not supported.

    Example::

        raise UnsupportedAssetError(
            "Unsupported image format: .bmp",
            stage="load",
            path="image.bmp",
        )

    """


class CorruptAssetError(AssetLoadError):
    """Raised when an asset file is corrupt or unreadable.

    Example::

        raise CorruptAssetError(
            "Failed to read image metadata: truncated header",
            stage="load",
            path="corrupt.png",
        )

    """
