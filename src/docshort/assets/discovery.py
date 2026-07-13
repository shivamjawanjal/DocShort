"""Asset discovery — scanning the assets/ directory for unregistered files.

Provides functions for discovering files in the asset directory hierarchy
that are not yet registered in the asset index.
"""

from __future__ import annotations

import logging
from pathlib import Path

from docshort.assets.checksum import compute_sha256
from docshort.assets.types import AssetType
from docshort.assets.validator import infer_asset_type_from_extension, infer_mime_type

logger = logging.getLogger("docshort.assets.discovery")


def discover_unregistered_files(
    project_root: Path,
    registered_paths: set[str],
    *,
    max_depth: int = 10,
) -> list[Path]:
    """Scan the ``assets/`` directory for files not yet in the index.

    Args:
        project_root: Absolute path to the project root.
        registered_paths: Set of relative path strings already registered.
        max_depth: Maximum directory traversal depth (safety limit).

    Returns:
        List of ``Path`` objects for unregistered files.

    """
    assets_dir = project_root / "assets"
    if not assets_dir.is_dir():
        logger.debug("Assets directory does not exist at '%s'", assets_dir)
        return []

    unregistered: list[Path] = []

    for file_path in _safe_rglob(assets_dir, max_depth=max_depth):
        if not file_path.is_file():
            continue

        # Compute relative path from project root
        try:
            relative = str(file_path.relative_to(project_root))
        except ValueError:
            continue

        # Normalize to forward slashes for cross-platform consistency
        relative = relative.replace("\\", "/")

        if relative not in registered_paths:
            unregistered.append(file_path)

    logger.debug(
        "Discovered %d unregistered file(s) in '%s'",
        len(unregistered),
        assets_dir,
    )
    return unregistered


def _safe_rglob(
    directory: Path,
    *,
    max_depth: int = 10,
    _current_depth: int = 0,
) -> list[Path]:
    """Recursively glob files with a depth limit.

    Args:
        directory: Starting directory.
        max_depth: Maximum recursion depth.
        _current_depth: Current recursion depth (internal).

    Returns:
        List of file paths found.

    """
    if _current_depth > max_depth:
        return []

    results: list[Path] = []
    try:
        for entry in directory.iterdir():
            if entry.is_file():
                results.append(entry)
            elif entry.is_dir() and not entry.name.startswith("."):
                results.extend(
                    _safe_rglob(entry, max_depth=max_depth, _current_depth=_current_depth + 1)
                )
    except PermissionError:
        logger.warning("Permission denied accessing '%s'", directory)
    except OSError as exc:
        logger.warning("Error scanning directory '%s': %s", directory, exc)

    return results


def classify_file(file_path: Path) -> tuple[AssetType, str]:
    """Infer the asset type and MIME type for a file.

    Args:
        file_path: Path to the file.

    Returns:
        Tuple of ``(AssetType, mime_type_string)``.

    """
    extension = file_path.suffix.lstrip(".")
    asset_type = infer_asset_type_from_extension(extension)
    mime_type = infer_mime_type(file_path)
    return asset_type, mime_type


def prepare_asset_info(file_path: Path, project_root: Path) -> dict[str, object]:
    """Gather basic information about a file for registration.

    Computes checksum, file size, MIME type, and asset type without
    modifying any state.

    Args:
        file_path: Absolute path to the file.
        project_root: Absolute path to the project root.

    Returns:
        Dictionary with keys: ``checksum``, ``size``, ``mime_type``,
        ``asset_type``, ``relative_path``.

    """
    relative = str(file_path.relative_to(project_root)).replace("\\", "/")
    asset_type, mime_type = classify_file(file_path)
    checksum = compute_sha256(file_path)
    size = file_path.stat().st_size

    return {
        "checksum": checksum,
        "size": size,
        "mime_type": mime_type,
        "asset_type": asset_type,
        "relative_path": relative,
    }
