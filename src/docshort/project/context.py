"""Runtime handle for an active DocShort project.

``ProjectContext`` is the single object returned to callers after
``create_project()`` or ``open_project()``. It provides safe path
resolution, asset registration, checkpoint management, and lifecycle
tracking.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from docshort.project.models import AssetEntry, CheckpointEntry, ProjectMetadata, _now_utc_iso
from docshort.project.validator import is_path_safe

logger = logging.getLogger("docshort.project.context")


class ProjectContext:
    """Runtime handle for an active DocShort project.

    Attributes:
        project_root: Absolute path to the project root directory.
        metadata: The loaded ``ProjectMetadata`` instance.
        dirty: ``True`` if metadata has been modified since last save.

    """

    def __init__(self, project_root: Path, metadata: ProjectMetadata) -> None:  # noqa: D107
        self._project_root = project_root.resolve(strict=False)
        self._metadata = metadata
        self._closed: bool = False
        self._dirty: bool = False
        self._hooks_close: list[tuple[str, Any]] = []
        self._timeline_engine: Any | None = None

    # ── Public read-only properties ──────────────────────────────────────

    @property
    def project_root(self) -> Path:
        """Absolute path to the project root directory."""
        return self._project_root

    @property
    def metadata(self) -> ProjectMetadata:
        """The loaded project metadata (mutable)."""
        return self._metadata

    @property
    def dirty(self) -> bool:
        """``True`` if metadata has been modified since last save."""
        return self._dirty

    @property
    def closed(self) -> bool:
        """``True`` if this context has been closed."""
        return self._closed

    @property
    def timeline_engine(self) -> Any | None:
        """The ``TimelineEngine`` associated with this project, or ``None``."""
        return self._timeline_engine

    @timeline_engine.setter
    def timeline_engine(self, engine: Any | None) -> None:
        """Set the ``TimelineEngine`` associated with this project."""
        self._timeline_engine = engine

    @property
    def timeline_path(self) -> Path:
        """Return the absolute path to the timeline JSON file."""
        return self._project_root / "timeline" / "timeline.json"

    # ── Lifecycle methods ────────────────────────────────────────────────

    def mark_dirty(self) -> None:
        """Mark the context as dirty (metadata modified)."""
        self._assert_not_closed()
        self._dirty = True

    def mark_clean(self) -> None:
        """Mark the context as clean (after a successful save)."""
        self._dirty = False

    def _assert_not_closed(self) -> None:
        """Raise ``RuntimeError`` if this context has been closed."""
        if self._closed:
            raise RuntimeError("Project context is closed")

    def _close(self) -> None:
        """Mark the context as closed (called by ``close_project()``)."""
        self._closed = True

    def register_close_hook(self, name: str, hook: Any) -> None:
        """Register a callback to be invoked during ``close_project()``.

        Args:
            name: Human-readable hook name (for logging).
            hook: A callable with signature ``(context) -> None``.

        """
        self._assert_not_closed()
        self._hooks_close.append((name, hook))

    @property
    def close_hooks(self) -> list[tuple[str, Any]]:
        """Registered close hooks."""
        return list(self._hooks_close)

    # ── Path resolution ──────────────────────────────────────────────────

    def resolve_path(self, relative_path: str | Path) -> Path:
        """Safely resolve a relative path within the project root.

        Args:
            relative_path: Path relative to the project root.

        Returns:
            Resolved absolute ``Path`` guaranteed to be inside the project root.

        Raises:
            RuntimeError: If the context is closed.
            ProjectPermissionError: If the resolved path escapes the project root.

        """
        self._assert_not_closed()
        resolved = is_path_safe(self._project_root, relative_path)
        logger.debug("Resolved path '%s' -> '%s'", relative_path, resolved)
        return resolved

    def get_asset_path(self, asset_key: str) -> Path:
        """Return the absolute path for a registered asset.

        Args:
            asset_key: Relative path (key) from the asset index.

        Returns:
            Absolute path to the asset file.

        Raises:
            RuntimeError: If the context is closed.
            ProjectPermissionError: If the resolved path escapes the project root.
            KeyError: If the asset key is not in the index.

        """
        self._assert_not_closed()
        if asset_key not in self._metadata.assets:
            raise KeyError(f"Asset '{asset_key}' not found in project index")
        return self.resolve_path(asset_key)

    # ── Asset management ─────────────────────────────────────────────────

    def register_asset(
        self, relative_path: str, source_uri: str | None = None
    ) -> None:
        """Register an asset in the project index.

        The file at *relative_path* must exist and its SHA-256 hash is
        computed automatically.

        Args:
            relative_path: Relative path within the project root.
            source_uri: Optional source URI (e.g. ``pexels://video/123``).

        Raises:
            RuntimeError: If the context is closed.
            FileNotFoundError: If the resolved file does not exist.
            ProjectPermissionError: If the path escapes the project root.

        """
        self._assert_not_closed()
        abs_path = self.resolve_path(relative_path)
        if not abs_path.exists():
            raise FileNotFoundError(f"Asset file not found: {abs_path}")

        file_size = abs_path.stat().st_size
        sha256_hash = self._compute_sha256(abs_path)

        entry = AssetEntry(
            size_bytes=file_size,
            sha256=sha256_hash,
            source_uri=source_uri,
            imported_at=_now_utc_iso(),
        )
        self._metadata.assets[relative_path] = entry
        self._dirty = True
        logger.debug("Registered asset '%s' (%d bytes)", relative_path, file_size)

    def asset_count(self) -> int:
        """Return the number of registered assets."""
        return len(self._metadata.assets)

    # ── Checkpoint management ────────────────────────────────────────────

    def set_checkpoint(
        self,
        stage: str,
        config_hash: str,
        output_hash: str,
        duration_ms: int,
    ) -> None:
        """Record a pipeline stage completion checkpoint.

        Args:
            stage: Stage name (e.g. ``script_gen``).
            config_hash: SHA-256 hex digest of the config snapshot.
            output_hash: SHA-256 hex digest of the stage output.
            duration_ms: Stage execution time in milliseconds.

        Raises:
            RuntimeError: If the context is closed.

        """
        self._assert_not_closed()
        entry = CheckpointEntry(
            completed_at=_now_utc_iso(),
            config_hash=config_hash,
            output_hash=output_hash,
            duration_ms=duration_ms,
        )
        self._metadata.checkpoints[stage] = entry
        self._dirty = True
        logger.debug("Checkpoint set for stage '%s' (%d ms)", stage, duration_ms)

    # ── Serialization ────────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        """Serialize metadata to a plain dictionary (suitable for YAML dump)."""
        return self._metadata.model_dump(mode="json", exclude_none=True)

    # ── Internal helpers ─────────────────────────────────────────────────

    @staticmethod
    def _compute_sha256(path: Path) -> str:
        """Compute the SHA-256 hex digest of a file."""
        h = hashlib.sha256()
        with path.open("rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
