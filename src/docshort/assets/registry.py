"""Canonical asset registry — persistence layer for ``asset_index.json``.

The registry is the authoritative record of all assets in a project.
It is NOT rebuildable — it stores user-authored metadata, tags, scene
references, and provenance that cannot be derived from ``project.yaml``
or from scanning the filesystem.

The registry is loaded once on ``AssetManager.__init__()``.  All mutations
are written through to the JSON file immediately (write-through) to
minimize data loss on crash.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from docshort.assets.models import Asset

logger = logging.getLogger("docshort.assets.registry")

# Registry schema version (for future migrations)
_REGISTRY_VERSION = "1.0.0"


class AssetRegistry:
    """In-memory and on-disk registry for ``asset_index.json``.

    Attributes:
        project_root: Absolute path to the project root.
        index_path: Absolute path to ``asset_index.json``.

    """

    def __init__(self, project_root: Path) -> None:  # noqa: D107
        self._project_root = project_root.resolve(strict=False)
        self._index_path = self._project_root / "asset_index.json"
        self._assets: dict[str, Asset] = {}  # asset_id -> Asset
        self._path_index: dict[str, str] = {}  # relative_path -> asset_id
        self._hash_index: dict[str, str] = {}  # content_hash -> asset_id

    @property
    def index_path(self) -> Path:
        """Absolute path to the registry file."""
        return self._index_path

    @property
    def count(self) -> int:
        """Number of registered assets."""
        return len(self._assets)

    # ── Loading ────────────────────────────────────────────────────────

    def load(self) -> None:
        """Load the asset index from ``asset_index.json``.

        If the file does not exist, the registry starts empty.
        If the file is corrupted, logs a warning and starts empty
        (degraded mode — see §14.3).
        """
        if not self._index_path.exists():
            logger.debug("No asset_index.json found — starting with empty registry")
            return

        try:
            raw = self._index_path.read_text(encoding="utf-8")
            data: dict[str, Any] = json.loads(raw)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning(
                "Failed to load asset_index.json: %s — starting empty (degraded mode)",
                exc,
            )
            return

        assets_data = data.get("assets", {})
        loaded_count = 0

        for asset_id, asset_dict in assets_data.items():
            try:
                asset = Asset.from_dict(asset_dict)
                self._add_to_indices(asset)
                loaded_count += 1
            except (KeyError, ValueError) as exc:
                logger.warning(
                    "Skipping corrupt asset '%s' in index: %s",
                    asset_id,
                    exc,
                )

        logger.info(
            "Loaded %d asset(s) from asset_index.json",
            loaded_count,
        )

    def _add_to_indices(self, asset: Asset) -> None:
        """Add an asset to all in-memory indices."""
        self._assets[asset.id] = asset
        self._path_index[asset.uri] = asset.id
        self._hash_index[asset.content_hash] = asset.id

    # ── Persistence ───────────────────────────────────────────────────

    def save(self) -> None:
        """Persist the current registry to ``asset_index.json``.

        Uses atomic write (temp file + rename) for crash safety.
        """
        data: dict[str, Any] = {
            "version": _REGISTRY_VERSION,
            "assets": {
                asset_id: asset.to_dict()
                for asset_id, asset in self._assets.items()
            },
        }

        tmp_path = self._index_path.with_suffix(".json.tmp")

        try:
            tmp_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            os.replace(str(tmp_path), str(self._index_path))
            logger.debug(
                "Saved %d asset(s) to asset_index.json",
                len(self._assets),
            )
        except OSError as exc:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            logger.error("Failed to save asset_index.json: %s", exc)
            raise

    # ── CRUD Operations ────────────────────────────────────────────────

    def add(self, asset: Asset) -> None:
        """Register a new asset in the index.

        Args:
            asset: The ``Asset`` to add.

        Raises:
            ValueError: If an asset with the same ID already exists.

        """
        if asset.id in self._assets:
            raise ValueError(f"Asset '{asset.id}' already exists in registry")

        self._add_to_indices(asset)
        self.save()
        logger.debug("Added asset '%s' to registry", asset.id)

    def remove(self, asset_id: str) -> Asset:
        """Remove an asset from the index.

        Args:
            asset_id: UUID of the asset to remove.

        Returns:
            The removed ``Asset``.

        Raises:
            KeyError: If the asset ID is not in the registry.

        """
        asset = self._assets.pop(asset_id, None)
        if asset is None:
            raise KeyError(f"Asset '{asset_id}' not found in registry")

        self._path_index.pop(asset.uri, None)
        self._hash_index.pop(asset.content_hash, None)
        self.save()
        logger.debug("Removed asset '%s' from registry", asset_id)
        return asset

    def get(self, asset_id: str) -> Asset | None:
        """Retrieve an asset by ID.

        Args:
            asset_id: UUID of the asset.

        Returns:
            The ``Asset`` or ``None`` if not found.

        """
        return self._assets.get(asset_id)

    def get_by_path(self, relative_path: str) -> Asset | None:
        """Retrieve an asset by its project-relative URI/path.

        Args:
            relative_path: URI or relative path (e.g. ``"assets/images/foo.jpg"``).

        Returns:
            The ``Asset`` or ``None`` if not found.

        """
        asset_id = self._path_index.get(relative_path)
        if asset_id is not None:
            return self._assets.get(asset_id)
        return None

    def get_by_hash(self, content_hash: str) -> Asset | None:
        """Retrieve an asset by its content hash.

        Args:
            content_hash: SHA-256 hex digest of the file contents.

        Returns:
            The ``Asset`` or ``None`` if no asset matches.

        """
        asset_id = self._hash_index.get(content_hash)
        if asset_id is not None:
            return self._assets.get(asset_id)
        return None

    def has_hash(self, content_hash: str) -> bool:
        """Check if a content hash already exists in the registry."""
        return content_hash in self._hash_index

    def has_id(self, asset_id: str) -> bool:
        """Check if an asset ID already exists in the registry."""
        return asset_id in self._assets

    # ── Query ──────────────────────────────────────────────────────────

    def list_all(self) -> list[Asset]:
        """Return all registered assets."""
        return list(self._assets.values())

    def list_by_type(self, asset_type: Any) -> list[Asset]:
        """Return all assets matching the given type.

        Args:
            asset_type: An ``AssetType`` enum value.

        """
        return [a for a in self._assets.values() if a.type == asset_type]

    def list_by_status(self, status: Any) -> list[Asset]:
        """Return all assets matching the given status.

        Args:
            status: An ``AssetStatus`` enum value.

        """
        return [a for a in self._assets.values() if a.status == status]

    def find(
        self,
        key: str,
        by: str = "id",
    ) -> Asset | None:
        """Look up an asset by ID, path, or content hash.

        Args:
            key: Search key.
            by: Search dimension — ``"id"``, ``"path"``, or ``"hash"``.

        Returns:
            The matching ``Asset`` or ``None``.

        """
        if by == "id":
            return self.get(key)
        if by == "path":
            return self.get_by_path(key)
        if by == "hash":
            return self.get_by_hash(key)
        return None

    # ── Update ─────────────────────────────────────────────────────────

    def update(self, asset: Asset) -> None:
        """Update an existing asset in the index (write-through).

        Args:
            asset: The updated ``Asset`` (must have an existing ID).

        """
        if asset.id not in self._assets:
            raise KeyError(f"Asset '{asset.id}' not found in registry")

        # Update path and hash indices if they changed
        old_asset = self._assets[asset.id]
        if old_asset.uri != asset.uri:
            self._path_index.pop(old_asset.uri, None)
            self._path_index[asset.uri] = asset.id
        if old_asset.content_hash != asset.content_hash:
            self._hash_index.pop(old_asset.content_hash, None)
            self._hash_index[asset.content_hash] = asset.id

        self._assets[asset.id] = asset
        self.save()
