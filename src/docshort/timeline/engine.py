"""TimelineEngine orchestration layer.

The TimelineEngine is the primary entry point for all timeline operations.
It coordinates timeline creation, loading, saving, validation, and
serialization by delegating to the appropriate subsystems (validator.py,
serializer.py, models.py).

This module implements the orchestration responsibilities defined in
TASK-012 Milestone 5. Editing operations, transactions, and events are
implemented in later milestones.

Architecture:
    TimelineEngine is a thin orchestration layer. It does NOT duplicate
    validation or serialization logic. It coordinates:
        - Timeline model creation (models.Timeline)
        - Validation (validator.validate_timeline)
        - Serialization (serializer.serialize_timeline / deserialize_timeline)
        - File persistence (load / save)
        - Schema verification (serializer.check_schema_version)
"""

from __future__ import annotations

import copy
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from docshort.timeline.events import (
    SCENE_ADDED,
    SCENE_DUPLICATED,
    SCENE_MOVED,
    SCENE_REMOVED,
    SEGMENT_INSERTED,
    SEGMENT_MOVED,
    SEGMENT_REMOVED,
    SEGMENT_REPLACED,
    SEGMENT_SPLIT,
    SEGMENT_TRIMMED,
    TIMELINE_CREATED,
    TIMELINE_LOADED,
    TIMELINE_SAVED,
    TIMELINE_VALIDATED,
    TRACK_REMOVED,
    TRACK_REORDERED,
    TimelineEvent,
    TimelineEventBus,
)
from docshort.timeline.exceptions import (
    TimelineDuplicateError,
    TimelineNotFoundError,
    TimelineOverlapError,
    TimelinePersistenceError,
    TimelineSchemaError,
    TimelineSecurityError,
    TimelineStateError,
    TimelineValidationError,
)
from docshort.timeline.models import (
    TRACK_KIND_VIDEO,
    Gap,
    RationalTime,
    Scene,
    Timeline,
    TimeRange,
    Track,
    _validate_segment_kind,
    generate_id,
)
from docshort.timeline.serializer import (
    deserialize_timeline,
    serialize_timeline,
    timeline_from_json,
    timeline_to_json,
)
from docshort.timeline.validator import (
    ValidationMode,
    ValidationReport,
    validate_timeline,
)

logger = logging.getLogger("docshort.timeline.engine")

# ---------------------------------------------------------------------------
# Sentinel for "no timeline loaded"
# ---------------------------------------------------------------------------

_NO_TIMELINE: Timeline | None = None

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_TIMELINE_VERSION = "1.0.0"
_DEFAULT_TRACK_KIND = TRACK_KIND_VIDEO

# The default timeline filename inside a project's timeline directory.
_TIMELINE_FILENAME = "timeline.json"


class TimelineEngine:
    """Canonical timeline data model and manipulation API.

    The TimelineEngine orchestrates timeline lifecycle operations by
    delegating to the validation and serialization subsystems.

    It maintains an in-memory reference to the currently loaded ``Timeline``
    instance and provides factory methods for creating scenes and tracks.

    Attributes:
        context:        Optional ``ProjectContext`` for path resolution.
        _timeline:      The currently loaded ``Timeline`` or ``None``.
        _timeline_path: The filesystem path of the loaded/saved timeline file.

    """

    def __init__(
        self,
        context: Any | None = None,
    ) -> None:
        """Initialize the TimelineEngine.

        Args:
            context: Optional ``ProjectContext`` for path resolution.
                     If ``None``, file operations require absolute paths.

        Raises:
            TimelineError: If the engine cannot be initialized.

        """
        self._context = context
        self._timeline: Timeline | None = None
        self._timeline_path: Path | None = None
        self._event_bus = TimelineEventBus()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def context(self) -> Any | None:
        """The ``ProjectContext`` associated with this engine (if any)."""
        return self._context

    @property
    def timeline(self) -> Timeline | None:
        """The currently loaded ``Timeline`` or ``None``."""
        return self._timeline

    @property
    def timeline_path(self) -> Path | None:
        """The filesystem path of the loaded/saved timeline file."""
        return self._timeline_path

    # ------------------------------------------------------------------
    # Lifecycle — create
    # ------------------------------------------------------------------

    def create_timeline(
        self,
        timeline_version: str = _DEFAULT_TIMELINE_VERSION,
        metadata: dict[str, Any] | None = None,
    ) -> Timeline:
        """Create a new empty timeline.

        The new timeline becomes the engine's active in-memory timeline.

        Args:
            timeline_version: SemVer string for the data model version.
            metadata:         Optional metadata dict.

        Returns:
            The newly created ``Timeline`` instance.

        """
        self._timeline = Timeline(
            timeline_version=timeline_version,
            scenes=[],
            metadata=metadata,
        )
        self._timeline_path = None
        logger.info(
            "Created new timeline (version=%s, metadata=%s)",
            timeline_version,
            bool(metadata),
        )
        self._emit(
            TIMELINE_CREATED,
            {
                "timeline_version": timeline_version,
                "scene_count": 0,
            },
        )
        return self._timeline

    # ------------------------------------------------------------------
    # Lifecycle — load
    # ------------------------------------------------------------------

    def load(
        self,
        path: str | Path,
    ) -> Timeline:
        """Load a timeline from a file.

        The loaded timeline becomes the engine's active in-memory timeline.

        Args:
            path: Filesystem path to the timeline JSON file.
                  If a ``ProjectContext`` is available, may be relative.

        Returns:
            The loaded ``Timeline`` instance.

        Raises:
            TimelineNotFoundError: If the file does not exist.
            TimelinePersistenceError: If the file cannot be read.
            TimelineSchemaError: If the schema version is unsupported.
            TimelineValidationError: If the JSON is malformed.

        """
        resolved = self._resolve_path(path)

        if not resolved.exists():
            raise TimelineNotFoundError(
                f"Timeline file not found: {resolved}",
                path=str(resolved),
                object_id=str(resolved),
                object_type="file",
            )

        if not resolved.is_file():
            raise TimelinePersistenceError(
                f"Timeline path is not a file: {resolved}",
                path=str(resolved),
            )

        try:
            raw = resolved.read_text(encoding="utf-8")
        except OSError as exc:
            raise TimelinePersistenceError(
                f"Failed to read timeline file: {exc}",
                path=str(resolved),
            ) from exc

        try:
            loaded = timeline_from_json(raw)
        except TimelineValidationError as exc:
            # Re-raise with path context
            raise TimelineValidationError(
                f"Malformed timeline JSON in {resolved}: {exc}",
            ) from exc
        except TimelineSchemaError as exc:
            raise TimelineSchemaError(
                f"Unsupported schema in {resolved}: {exc}",
                path=str(resolved),
                found_version=exc.found_version,
                expected_version=exc.expected_version,
            ) from exc

        self._timeline = loaded
        self._timeline_path = resolved
        logger.info("Loaded timeline from %s", resolved)
        dur = loaded.total_duration()
        self._emit(
            TIMELINE_LOADED,
            {
                "timeline_version": loaded.timeline_version,
                "scene_count": len(loaded.scenes),
                "total_duration_ticks": dur.value if dur is not None else 0,
            },
        )
        return loaded

    # ------------------------------------------------------------------
    # Lifecycle — save
    # ------------------------------------------------------------------

    def save(
        self,
        path: str | Path | None = None,
        *,
        validate_before_save: bool = True,
        validation_mode: str = "structural",
        indent: int | None = 2,
    ) -> Path:
        """Save the current timeline to a file.

        Args:
            path: Filesystem path for the output JSON file.
                  If ``None``, uses the path from which the timeline was
                  loaded (requires a prior ``load()`` or ``save()`` call).
            validate_before_save: If ``True`` (default), validate the
                                  timeline before saving.
            validation_mode:      Validation mode string — ``"fast"``,
                                  ``"structural"`` (default), or ``"strict"``.
            indent:               JSON indent level (``None`` for compact).

        Returns:
            The resolved ``Path`` to which the timeline was saved.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If no path is provided and no previous
                                   path exists.
            TimelineValidationError: If validation fails and
                                     ``validate_before_save`` is ``True``.
            TimelinePersistenceError: If the file cannot be written.

        """
        if self._timeline is None:
            raise TimelineStateError(
                "Cannot save: no timeline is loaded. Call create_timeline() or load() first.",
            )

        # Resolve output path
        if path is not None:
            resolved = self._resolve_path(path)
        elif self._timeline_path is not None:
            resolved = self._timeline_path
        else:
            raise TimelineNotFoundError(
                "Cannot save: no path specified and no previous save/load path.",
                object_id="timeline_path",
                object_type="path",
            )

        # Validate before save (if requested)
        if validate_before_save:
            resolved_mode = ValidationMode(validation_mode)
            report = validate_timeline(self._timeline, mode=resolved_mode)
            if not report.valid:
                error_msgs = "; ".join(e.message for e in report.errors[:5])
                raise TimelineValidationError(
                    f"Cannot save: timeline validation failed "
                    f"({len(report.errors)} errors): {error_msgs}",
                )

        # Serialize and write atomically (write to temp, then rename)
        try:
            json_str = timeline_to_json(
                self._timeline,
                indent=indent,
                ensure_ascii=False,
            )
        except Exception as exc:
            raise TimelinePersistenceError(
                f"Failed to serialize timeline: {exc}",
                path=str(resolved),
            ) from exc

        try:
            # Atomic write: write to a temporary file, then rename
            temp_path = resolved.with_suffix(".tmp")
            temp_path.write_text(json_str, encoding="utf-8")
            temp_path.replace(resolved)
        except OSError as exc:
            raise TimelinePersistenceError(
                f"Failed to write timeline file: {exc}",
                path=str(resolved),
            ) from exc

        self._timeline_path = resolved
        logger.info("Saved timeline to %s", resolved)
        tl = self._timeline
        if tl is not None:
            self._emit(
                TIMELINE_SAVED,
                {
                    "path": str(resolved),
                    "scene_count": len(tl.scenes),
                    "segment_count": tl.total_segments(),
                },
            )
        return resolved

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate(
        self,
        mode: str | ValidationMode = ValidationMode.STRUCTURAL,
        asset_manager: Any = None,
    ) -> ValidationReport:
        """Validate the currently loaded timeline.

        Delegates to ``validator.validate_timeline()``.

        Args:
            mode:           Validation mode — ``"fast"``, ``"structural"``
                            (default), or ``"strict"``.
            asset_manager:  Optional ``AssetManager`` for strict-mode asset
                            reference validation.

        Returns:
            A ``ValidationReport`` containing all errors and warnings.

        Raises:
            TimelineStateError: If no timeline is loaded.

        """
        if self._timeline is None:
            raise TimelineStateError(
                "Cannot validate: no timeline is loaded. Call create_timeline() or load() first.",
            )

        resolved_mode = ValidationMode(mode) if isinstance(mode, str) else mode
        report = validate_timeline(
            self._timeline,
            mode=resolved_mode,
            asset_manager=asset_manager,
        )

        if report.valid:
            logger.info(
                "Validation passed: %s",
                report.execution_summary,
            )
        else:
            logger.warning(
                "Validation failed: %s",
                report.execution_summary,
            )

        self._emit(
            TIMELINE_VALIDATED,
            {
                "valid": report.valid,
                "fatal_count": len(report.errors),
                "warning_count": len(report.warnings),
                "mode": str(resolved_mode),
            },
        )
        return report

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def serialize(
        self,
        indent: int | None = 2,
        ensure_ascii: bool = False,
    ) -> str:
        """Serialize the currently loaded timeline to an AITL JSON string.

        Delegates to ``serializer.serialize_timeline()``.

        Args:
            indent:       JSON indent level (``None`` for compact).
            ensure_ascii: If ``True``, escape non-ASCII characters.

        Returns:
            An AITL JSON string.

        Raises:
            TimelineStateError: If no timeline is loaded.

        """
        if self._timeline is None:
            raise TimelineStateError(
                "Cannot serialize: no timeline is loaded. Call create_timeline() or load() first.",
            )
        return serialize_timeline(
            self._timeline,
            indent=indent,
            ensure_ascii=ensure_ascii,
        )

    def deserialize(
        self,
        json_str: str,
    ) -> Timeline:
        """Deserialize an AITL JSON string into a ``Timeline``.

        The deserialized timeline becomes the engine's active in-memory
        timeline.

        Delegates to ``serializer.deserialize_timeline()``.

        Args:
            json_str: An AITL JSON string.

        Returns:
            A reconstructed ``Timeline`` instance.

        Raises:
            TimelineValidationError: If the JSON is malformed.
            TimelineSchemaError: If the schema version is unsupported.

        """
        loaded = deserialize_timeline(json_str)
        self._timeline = loaded
        self._timeline_path = None
        logger.info("Deserialized timeline from JSON string")
        return loaded

    # ------------------------------------------------------------------
    # Scene factory
    # ------------------------------------------------------------------

    def new_scene(
        self,
        name: str = "",
        scene_id: str | None = None,
        duration: Any | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Scene:
        """Create a new scene with default structure.

        The scene is created with a single empty video track. It is NOT
        automatically added to the timeline — use ``timeline.add_scene()``
        to add it.

        Args:
            name:     Optional human-readable name.
            scene_id: Optional UUID4 string. If ``None``, a new ID is
                      generated.
            duration: Optional duration as a ``RationalTime``.
            metadata: Optional metadata dict.

        Returns:
            A new ``Scene`` instance with one default video track.

        """
        sid = scene_id if scene_id is not None else generate_id()
        track = self.new_track(
            kind=TRACK_KIND_VIDEO,
        )
        scene = Scene(
            id=sid,
            name=name,
            duration=duration,
            start_time=None,
            tracks=[track],
            transitions=None,
            metadata=metadata,
        )
        return scene

    # ------------------------------------------------------------------
    # Track factory
    # ------------------------------------------------------------------

    def new_track(
        self,
        kind: str = _DEFAULT_TRACK_KIND,
        name: str = "",
        track_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Track:
        """Create a new empty track.

        The track is NOT automatically added to a scene — use
        ``scene.add_track()`` to add it.

        Args:
            kind:     Track kind — ``"video"`` (default), ``"caption"``,
                      ``"audio"``, or ``"effects"``.
            name:     Optional human-readable name.
            track_id: Optional UUID4 string. If ``None``, a new ID is
                      generated.
            metadata: Optional metadata dict.

        Returns:
            A new ``Track`` instance with no segments.

        """
        tid = track_id if track_id is not None else generate_id()
        return Track(
            id=tid,
            kind=kind,
            name=name,
            segments=[],
            effects=None,
            metadata=metadata,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _resolve_path(self, path: str | Path) -> Path:
        """Resolve a path using the ProjectContext if available.

        Args:
            path: A filesystem path (absolute or relative).

        Returns:
            A resolved absolute ``Path``.

        Raises:
            TimelineSecurityError: If the resolved path escapes the project
                                   root (when context is available).

        """
        p = Path(path)

        if self._context is not None:
            try:
                result = self._context.resolve_path(p)
                return Path(result)
            except Exception as exc:
                raise TimelineSecurityError(
                    f"Path resolution failed: {exc}",
                    path=str(p),
                ) from exc

        # Without a context, resolve relative to CWD
        return p.resolve()

    def close(self) -> None:
        """Close the engine and release the active timeline.

        After calling ``close()``, the engine no longer holds a reference
        to the timeline. Call ``create_timeline()`` or ``load()`` to load
        a new one.

        """
        self._timeline = None
        self._timeline_path = None
        logger.info("TimelineEngine closed")

    # ------------------------------------------------------------------
    # Events — public API
    # ------------------------------------------------------------------

    def on_event(
        self,
        callback: Callable[[TimelineEvent], None],
    ) -> str:
        """Register an event listener.

        Args:
            callback: A callable that accepts a ``TimelineEvent``.

        Returns:
            A UUID4 listener ID for use with :meth:`off_event`.

        """
        return self._event_bus.on_event(callback)

    def off_event(self, listener_id: str) -> None:
        """Remove a previously registered event listener.

        Args:
            listener_id: The UUID4 string returned by :meth:`on_event`.

        """
        self._event_bus.off_event(listener_id)

    def clear_event_listeners(self) -> None:
        """Remove all registered event listeners."""
        self._event_bus.clear_listeners()

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        """Create and dispatch a timeline event."""
        event = TimelineEvent(
            event_type=event_type,
            timestamp=time.time(),
            payload=payload,
        )
        self._event_bus.dispatch(event)

    # ------------------------------------------------------------------
    # Editing API — Scene operations
    # ------------------------------------------------------------------

    def insert_scene(
        self,
        scene: Scene,
        index: int = -1,
    ) -> Scene:
        """Insert a scene into the timeline at the given position.

        Args:
            scene: The ``Scene`` to insert.
            index: Insertion index. ``-1`` (default) appends to the end.

        Returns:
            The inserted ``Scene``.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineDuplicateError: If a scene with the same ID exists.
            TimelineValidationError: If the resulting timeline is invalid.

        """
        tl = self._require_timeline("insert_scene")
        snapshot = self._snapshot()

        try:
            if index < 0 or index >= len(tl.scenes):
                tl.scenes.append(scene)
            else:
                tl.scenes.insert(index, scene)

            # Check for duplicate IDs immediately
            seen: set[str] = set()
            for sc in tl.scenes:
                if sc.id in seen:
                    raise TimelineDuplicateError(
                        f"Scene '{sc.id}' already exists in timeline",
                        object_id=sc.id,
                        object_type="scene",
                    )
                seen.add(sc.id)

            tl.recompute_start_times()

            # Validate structural integrity
            report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
            if not report.valid:
                raise TimelineValidationError(
                    f"insert_scene failed validation: "
                    f"{'; '.join(e.message for e in report.errors[:3])}",
                )
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("insert_scene: %s at index %d", scene.id, index)
        self._emit(
            SCENE_ADDED,
            {
                "scene_id": scene.id,
                "scene_index": tl.scenes.index(scene),
                "scene_count": len(tl.scenes),
            },
        )
        return scene

    def remove_scene(self, scene_id: str) -> Scene:
        """Remove a scene from the timeline by ID.

        Args:
            scene_id: The ID of the scene to remove.

        Returns:
            The removed ``Scene``.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene is not found.

        """
        tl = self._require_timeline("remove_scene")
        snapshot = self._snapshot()

        try:
            removed: Scene | None = None
            for i, sc in enumerate(tl.scenes):
                if sc.id == scene_id:
                    removed = tl.scenes.pop(i)
                    break

            if removed is None:
                raise TimelineNotFoundError(
                    f"Scene '{scene_id}' not found",
                    object_id=scene_id,
                    object_type="scene",
                )

            tl.recompute_start_times()
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("remove_scene: %s", scene_id)
        self._emit(
            SCENE_REMOVED,
            {
                "scene_id": scene_id,
                "scene_name": removed.name,
                "scene_count": len(tl.scenes),
            },
        )
        return removed

    def move_scene(
        self,
        scene_id: str,
        new_index: int,
    ) -> Scene:
        """Move a scene to a different position in the timeline.

        Args:
            scene_id:  The ID of the scene to move.
            new_index: The target index (``0``-based).

        Returns:
            The moved ``Scene``.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene is not found.
            IndexError: If ``new_index`` is out of bounds.

        """
        tl = self._require_timeline("move_scene")
        snapshot = self._snapshot()

        try:
            if new_index < 0 or new_index >= len(tl.scenes):
                raise IndexError(
                    f"move_scene: new_index {new_index} out of range [0, {len(tl.scenes)})",
                )

            # Find and remove the scene
            scene: Scene | None = None
            old_index: int | None = None
            for i, sc in enumerate(tl.scenes):
                if sc.id == scene_id:
                    old_index = i
                    scene = tl.scenes.pop(i)
                    break

            if scene is None:
                raise TimelineNotFoundError(
                    f"Scene '{scene_id}' not found",
                    object_id=scene_id,
                    object_type="scene",
                )

            # Insert at new position
            if new_index >= len(tl.scenes):
                tl.scenes.append(scene)
            else:
                tl.scenes.insert(new_index, scene)

            tl.recompute_start_times()
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("move_scene: %s to index %d", scene_id, new_index)
        self._emit(
            SCENE_MOVED,
            {
                "scene_id": scene_id,
                "old_index": old_index if old_index is not None else -1,
                "new_index": tl.scenes.index(scene),
            },
        )
        return scene

    def duplicate_scene(
        self,
        scene_id: str,
        scene_id_override: str | None = None,
    ) -> Scene:
        """Duplicate a scene, creating new IDs for all contained objects.

        Args:
            scene_id:          The ID of the scene to duplicate.
            scene_id_override: Optional new scene ID. If not provided,
                               a new UUID4 is generated.

        Returns:
            The newly created ``Scene`` (not yet added to timeline).

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the source scene is not found.

        """
        tl = self._require_timeline("duplicate_scene")

        source = tl.get_scene(scene_id)
        if source is None:
            raise TimelineNotFoundError(
                f"Scene '{scene_id}' not found",
                object_id=scene_id,
                object_type="scene",
            )

        new_scene = self._deep_duplicate_scene(
            source,
            scene_id_override=scene_id_override,
        )

        self._emit(
            SCENE_DUPLICATED,
            {
                "source_scene_id": scene_id,
                "new_scene_id": new_scene.id,
            },
        )
        return new_scene

    # ------------------------------------------------------------------
    # Editing API — Track operations
    # ------------------------------------------------------------------

    def create_track(
        self,
        kind: str = TRACK_KIND_VIDEO,
        name: str = "",
        track_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Track:
        """Create a new empty track (factory method).

        The track is NOT automatically added to a scene — use
        ``scene.add_track()`` or insert it via track editing.

        Args:
            kind:     Track kind — ``"video"``, ``"caption"``, ``"audio"``,
                      or ``"effects"``.
            name:     Optional human-readable name.
            track_id: Optional UUID4 string. If ``None``, a new ID is generated.
            metadata: Optional metadata dict.

        Returns:
            A new ``Track`` instance with no segments.

        """
        tid = track_id if track_id is not None else generate_id()
        return Track(
            id=tid,
            kind=kind,
            name=name,
            segments=[],
            effects=None,
            metadata=metadata,
        )

    def remove_track(
        self,
        scene_id: str,
        track_id: str,
    ) -> Track:
        """Remove a track from a scene by ID.

        Args:
            scene_id: The ID of the scene containing the track.
            track_id: The ID of the track to remove.

        Returns:
            The removed ``Track``.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene or track is not found.

        """
        tl = self._require_timeline("remove_track")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)
            removed = scene.remove_track(track_id)
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("remove_track: %s from scene %s", track_id, scene_id)
        self._emit(
            TRACK_REMOVED,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "track_kind": removed.kind,
            },
        )
        return removed

    def reorder_track(
        self,
        scene_id: str,
        track_id: str,
        new_index: int,
    ) -> Track:
        """Move a track to a different position within its scene.

        Args:
            scene_id:  The ID of the scene containing the track.
            track_id:  The ID of the track to move.
            new_index: The target index (``0``-based).

        Returns:
            The reordered ``Track``.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene or track is not found.
            IndexError: If ``new_index`` is out of bounds.

        """
        tl = self._require_timeline("reorder_track")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)

            if new_index < 0 or new_index >= len(scene.tracks):
                raise IndexError(
                    f"reorder_track: new_index {new_index} out of range [0, {len(scene.tracks)})",
                )

            track: Track | None = None
            old_index: int | None = None
            for i, trk in enumerate(scene.tracks):
                if trk.id == track_id:
                    old_index = i
                    track = scene.tracks.pop(i)
                    break

            if track is None:
                raise TimelineNotFoundError(
                    f"Track '{track_id}' not found in scene '{scene_id}'",
                    object_id=track_id,
                    object_type="track",
                )

            if new_index >= len(scene.tracks):
                scene.tracks.append(track)
            else:
                scene.tracks.insert(new_index, track)
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("reorder_track: %s to index %d", track_id, new_index)
        self._emit(
            TRACK_REORDERED,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "old_index": old_index if old_index is not None else -1,
                "new_index": scene.tracks.index(track),
            },
        )
        return track

    # ------------------------------------------------------------------
    # Editing API — Segment operations
    # ------------------------------------------------------------------

    def insert_segment(
        self,
        scene_id: str,
        track_id: str,
        segment: Any,
        index: int = -1,
    ) -> Any:
        """Insert a segment into a track at the given position.

        Args:
            scene_id: The ID of the scene containing the track.
            track_id: The ID of the track.
            segment:  The segment instance to insert.
            index:    Insertion index. ``-1`` (default) appends.

        Returns:
            The inserted segment.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene or track is not found.
            TimelineTrackError: If the segment type is incompatible.
            TimelineOverlapError: If the segment overlaps an existing segment.
            TimelineValidationError: If the resulting timeline is invalid.

        """
        tl = self._require_timeline("insert_segment")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)
            track = self._find_track(scene, track_id)

            _validate_segment_kind(segment, track.kind)

            if segment.timeline_range is None:
                raise TimelineValidationError(
                    "Segment must have a timeline_range to be inserted into a track",
                )

            # Check overlap with existing non-Gap segments
            for existing in track.segments:
                if isinstance(existing, Gap):
                    continue
                if existing.timeline_range and segment.timeline_range.overlaps(
                    existing.timeline_range
                ):
                    raise TimelineOverlapError(
                        f"Segment overlaps with existing segment "
                        f"'{getattr(existing, 'id', '?')}' on track '{track.id}'",
                        segment_a_id=getattr(segment, "id", None),
                        segment_b_id=getattr(existing, "id", None),
                    )

            if index < 0 or index >= len(track.segments):
                track.segments.append(segment)
            else:
                track.segments.insert(index, segment)

            track._sort_segments()
            scene.compute_duration() if scene.duration is None else None
            tl.recompute_start_times()

            # Validate
            report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
            if not report.valid:
                raise TimelineValidationError(
                    f"insert_segment failed validation: "
                    f"{'; '.join(e.message for e in report.errors[:3])}",
                )
        except Exception:
            self._restore(snapshot)
            raise

        logger.info(
            "insert_segment: %s into track %s",
            getattr(segment, "id", "?"),
            track_id,
        )
        seg_id = getattr(segment, "id", "?")
        self._emit(
            SEGMENT_INSERTED,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "segment_id": seg_id,
                "segment_type": type(segment).__name__,
                "timeline_range": (
                    segment.timeline_range.to_dict() if segment.timeline_range is not None else None
                ),
            },
        )
        return segment

    def remove_segment(
        self,
        scene_id: str,
        track_id: str,
        segment_id: str,
    ) -> Any:
        """Remove a segment from a track by ID.

        Args:
            scene_id:   The ID of the scene containing the track.
            track_id:   The ID of the track.
            segment_id: The ID of the segment to remove.

        Returns:
            The removed segment.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene, track, or segment is not found.

        """
        tl = self._require_timeline("remove_segment")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)
            track = self._find_track(scene, track_id)
            removed = track.remove_segment(segment_id)
            tl.recompute_start_times()
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("remove_segment: %s from track %s", segment_id, track_id)
        self._emit(
            SEGMENT_REMOVED,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "segment_id": segment_id,
                "segment_type": type(removed).__name__,
            },
        )
        return removed

    def move_segment(
        self,
        source_scene_id: str,
        source_track_id: str,
        segment_id: str,
        target_scene_id: str,
        target_track_id: str,
        target_index: int = -1,
    ) -> Any:
        """Move a segment from one track to another (possibly same scene).

        Args:
            source_scene_id: The scene containing the source track.
            source_track_id: The track containing the segment.
            segment_id:      The ID of the segment to move.
            target_scene_id: The target scene.
            target_track_id: The target track.
            target_index:    Insertion index in the target track.

        Returns:
            The moved segment.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If any object is not found.
            TimelineTrackError: If segment type is incompatible with target track.
            TimelineOverlapError: If segment overlaps in target track.
            TimelineValidationError: If the resulting timeline is invalid.

        """
        tl = self._require_timeline("move_segment")
        snapshot = self._snapshot()

        try:
            source_scene = self._find_scene(tl, source_scene_id)
            source_track = self._find_track(source_scene, source_track_id)

            # Capture the segment's range before removal for event payload
            pre_move_seg = source_track.get_segment(segment_id)
            old_range = (
                pre_move_seg.timeline_range.to_dict()
                if pre_move_seg is not None and pre_move_seg.timeline_range is not None
                else None
            )

            segment = source_track.remove_segment(segment_id)

            target_scene = self._find_scene(tl, target_scene_id)
            target_track = self._find_track(target_scene, target_track_id)

            _validate_segment_kind(segment, target_track.kind)

            # Check overlap in target track
            if segment.timeline_range is not None:
                for existing in target_track.segments:
                    if isinstance(existing, Gap):
                        continue
                    if existing.timeline_range and segment.timeline_range.overlaps(
                        existing.timeline_range
                    ):
                        raise TimelineOverlapError(
                            f"Segment overlaps with existing segment "
                            f"'{getattr(existing, 'id', '?')}' on target track",
                            segment_a_id=getattr(segment, "id", None),
                            segment_b_id=getattr(existing, "id", None),
                        )

            if target_index < 0 or target_index >= len(target_track.segments):
                target_track.segments.append(segment)
            else:
                target_track.segments.insert(target_index, segment)

            target_track._sort_segments()
            tl.recompute_start_times()

            report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
            if not report.valid:
                raise TimelineValidationError(
                    f"move_segment failed validation: "
                    f"{'; '.join(e.message for e in report.errors[:3])}",
                )
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("move_segment: %s to track %s", segment_id, target_track_id)
        new_range = segment.timeline_range.to_dict() if segment.timeline_range is not None else None
        self._emit(
            SEGMENT_MOVED,
            {
                "scene_id": target_scene_id,
                "track_id": target_track_id,
                "segment_id": segment_id,
                "old_range": old_range,
                "new_range": new_range,
            },
        )
        return segment

    def replace_segment(
        self,
        scene_id: str,
        track_id: str,
        segment_id: str,
        new_segment: Any,
    ) -> Any:
        """Replace a segment with a new segment at the same position.

        The new segment keeps the old segment's position in the track's
        segment list.

        Args:
            scene_id:    The ID of the scene containing the track.
            track_id:    The ID of the track.
            segment_id:  The ID of the segment to replace.
            new_segment: The replacement segment.

        Returns:
            The old (removed) segment.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene, track, or segment is not found.
            TimelineTrackError: If the new segment type is incompatible.
            TimelineOverlapError: If the new segment overlaps neighbors.
            TimelineValidationError: If the resulting timeline is invalid.

        """
        tl = self._require_timeline("replace_segment")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)
            track = self._find_track(scene, track_id)

            _validate_segment_kind(new_segment, track.kind)
            if new_segment.timeline_range is None:
                raise TimelineValidationError(
                    "Replacement segment must have a timeline_range",
                )

            old_index: int | None = None
            old_segment: Any | None = None
            for i, seg in enumerate(track.segments):
                if getattr(seg, "id", None) == segment_id:
                    old_index = i
                    old_segment = seg
                    break

            if old_segment is None:
                raise TimelineNotFoundError(
                    f"Segment '{segment_id}' not found in track '{track_id}'",
                    object_id=segment_id,
                    object_type="segment",
                )
            assert old_index is not None  # both set together in the loop above

            # Temporarily remove the old segment to check overlap
            track.segments.pop(old_index)

            # Check overlap with neighbors
            if new_segment.timeline_range is not None:
                for existing in track.segments:
                    if isinstance(existing, Gap):
                        continue
                    if existing.timeline_range and new_segment.timeline_range.overlaps(
                        existing.timeline_range
                    ):
                        # Restore old segment before raising
                        track.segments.insert(old_index, old_segment)
                        raise TimelineOverlapError(
                            f"Replacement segment overlaps with existing segment "
                            f"'{getattr(existing, 'id', '?')}'",
                            segment_a_id=getattr(new_segment, "id", None),
                            segment_b_id=getattr(existing, "id", None),
                        )

            # Insert the new segment at the same position
            assert old_index is not None
            track.segments.insert(old_index, new_segment)

            track._sort_segments()
            tl.recompute_start_times()

            report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
            if not report.valid:
                raise TimelineValidationError(
                    f"replace_segment failed validation: "
                    f"{'; '.join(e.message for e in report.errors[:3])}",
                )
        except Exception:
            self._restore(snapshot)
            raise

        logger.info(
            "replace_segment: %s -> %s in track %s",
            segment_id,
            getattr(new_segment, "id", "?"),
            track_id,
        )
        self._emit(
            SEGMENT_REPLACED,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "old_id": segment_id,
                "new_id": getattr(new_segment, "id", "?"),
                "old_type": type(old_segment).__name__,
                "new_type": type(new_segment).__name__,
            },
        )
        return old_segment

    def split_segment(
        self,
        scene_id: str,
        track_id: str,
        segment_id: str,
        split_time: RationalTime,
    ) -> tuple[Any, Any]:
        """Split a segment into two at the given time.

        The original segment is trimmed to end at ``split_time``. A new
        segment is created for the remainder.

        Args:
            scene_id:    The ID of the scene containing the track.
            track_id:    The ID of the track.
            segment_id:  The ID of the segment to split.
            split_time:  The time at which to split (absolute timeline time,
                         converted to segment-relative).

        Returns:
            A ``(left_segment, right_segment)`` tuple. The left segment
            retains the original ID; the right segment gets a new ID.

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene, track, or segment is not found.
            TimelineValidationError: If the split is invalid.

        """
        tl = self._require_timeline("split_segment")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)
            track = self._find_track(scene, track_id)

            segment: Any | None = None
            seg_index: int | None = None
            for i, seg in enumerate(track.segments):
                if getattr(seg, "id", None) == segment_id:
                    segment = seg
                    seg_index = i
                    break

            if segment is None:
                raise TimelineNotFoundError(
                    f"Segment '{segment_id}' not found in track '{track_id}'",
                    object_id=segment_id,
                    object_type="segment",
                )

            tr = segment.timeline_range
            if tr is None:
                raise TimelineValidationError(
                    "Cannot split a segment without a timeline_range",
                )

            if split_time.rate != tr.start_time.rate:
                split_time = split_time.convert_rate(tr.start_time.rate)

            # Split time must be strictly inside the segment range
            if split_time <= tr.start_time or split_time >= tr.end_time:
                raise TimelineValidationError(
                    f"Split time {split_time} must be strictly inside "
                    f"segment range [{tr.start_time}, {tr.end_time})",
                )

            # Create the right segment by deep-copying and trimming
            right_segment = copy.deepcopy(segment)
            right_segment.id = generate_id()

            # Left segment: start_time unchanged,
            # duration = split_time - start_time
            left_duration = RationalTime(
                value=split_time.value - tr.start_time.value,
                rate=tr.start_time.rate,
            )
            segment.timeline_range = TimeRange(
                start_time=tr.start_time,
                duration=left_duration,
            )

            # Right segment: start_time = split_time,
            # duration = end_time - split_time
            right_duration = RationalTime(
                value=tr.end_time.value - split_time.value,
                rate=tr.end_time.rate,
            )
            right_segment.timeline_range = TimeRange(
                start_time=split_time,
                duration=right_duration,
            )

            # Insert the right segment after the left
            assert seg_index is not None
            track.segments.insert(seg_index + 1, right_segment)
            track._sort_segments()
            tl.recompute_start_times()

            report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
            if not report.valid:
                raise TimelineValidationError(
                    f"split_segment failed validation: "
                    f"{'; '.join(e.message for e in report.errors[:3])}",
                )
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("split_segment: %s at %s", segment_id, split_time)
        self._emit(
            SEGMENT_SPLIT,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "original_id": segment_id,
                "left_id": segment.id,
                "right_id": right_segment.id,
                "split_point": split_time.to_dict(),
            },
        )
        return segment, right_segment

    def trim_segment(
        self,
        scene_id: str,
        track_id: str,
        segment_id: str,
        new_start: RationalTime | None = None,
        new_duration: RationalTime | None = None,
    ) -> Any:
        """Trim a segment to a new start time and/or duration.

        Args:
            scene_id:     The ID of the scene containing the track.
            track_id:     The ID of the track.
            segment_id:   The ID of the segment to trim.
            new_start:    New start time (absolute timeline time). If
                          ``None``, the current start is kept.
            new_duration: New duration. If ``None``, the current duration
                          is kept.

        Returns:
            The trimmed segment (same object, same ID).

        Raises:
            TimelineStateError: If no timeline is loaded.
            TimelineNotFoundError: If the scene, track, or segment is not found.
            TimelineValidationError: If the resulting trim is invalid.

        """
        tl = self._require_timeline("trim_segment")
        snapshot = self._snapshot()

        try:
            scene = self._find_scene(tl, scene_id)
            track = self._find_track(scene, track_id)

            segment: Any | None = None
            for seg in track.segments:
                if getattr(seg, "id", None) == segment_id:
                    segment = seg
                    break

            if segment is None:
                raise TimelineNotFoundError(
                    f"Segment '{segment_id}' not found in track '{track_id}'",
                    object_id=segment_id,
                    object_type="segment",
                )

            tr = segment.timeline_range
            if tr is None:
                raise TimelineValidationError(
                    "Cannot trim a segment without a timeline_range",
                )

            actual_start = new_start if new_start is not None else tr.start_time
            actual_duration = new_duration if new_duration is not None else tr.duration

            # Normalize rates
            if actual_start.rate != tr.start_time.rate:
                actual_start = actual_start.convert_rate(tr.start_time.rate)
            if actual_duration.rate != tr.duration.rate:
                actual_duration = actual_duration.convert_rate(tr.duration.rate)

            # Validate new range is non-negative and within original bounds
            if actual_duration.value < 0:
                raise TimelineValidationError(
                    f"Trim duration cannot be negative (got {actual_duration.value})",
                )

            new_end_time = RationalTime(
                value=actual_start.value + actual_duration.value,
                rate=actual_start.rate,
            )

            if new_end_time.value > tr.end_time.value:
                raise TimelineValidationError(
                    f"Trim end time {new_end_time} exceeds original end time {tr.end_time}",
                )

            segment.timeline_range = TimeRange(
                start_time=actual_start,
                duration=actual_duration,
            )

            # Validate no overlaps with neighbors
            for existing in track.segments:
                if existing is segment:
                    continue
                if isinstance(existing, Gap):
                    continue
                if existing.timeline_range and segment.timeline_range.overlaps(
                    existing.timeline_range
                ):
                    raise TimelineOverlapError(
                        f"Trimmed segment overlaps with '{getattr(existing, 'id', '?')}'",
                        segment_a_id=segment_id,
                        segment_b_id=getattr(existing, "id", None),
                    )

            tl.recompute_start_times()

            report = validate_timeline(tl, mode=ValidationMode.STRUCTURAL)
            if not report.valid:
                raise TimelineValidationError(
                    f"trim_segment failed validation: "
                    f"{'; '.join(e.message for e in report.errors[:3])}",
                )
        except Exception:
            self._restore(snapshot)
            raise

        logger.info("trim_segment: %s", segment_id)
        self._emit(
            SEGMENT_TRIMMED,
            {
                "scene_id": scene_id,
                "track_id": track_id,
                "segment_id": segment_id,
                "new_start": actual_start.to_dict(),
                "new_duration": actual_duration.to_dict(),
            },
        )
        return segment

    # ------------------------------------------------------------------
    # Transaction helpers
    # ------------------------------------------------------------------

    def _snapshot(self) -> tuple[str, dict[str, Any], Path | None]:
        """Create a deep copy of the current engine state for rollback.

        Returns:
            A snapshot tuple ``(json_str, metadata, path)``.

        """
        tl = self._timeline
        if tl is None:
            return ("{}", {}, self._timeline_path)
        json_str = timeline_to_json(tl, indent=None, ensure_ascii=False)
        meta = copy.deepcopy(tl.metadata) if tl.metadata is not None else {}
        return (json_str, meta, self._timeline_path)

    def _restore(
        self,
        snapshot: tuple[str, dict[str, Any], Path | None],
    ) -> None:
        """Restore engine state from a snapshot.

        Args:
            snapshot: A tuple returned by ``_snapshot()``.

        """
        json_str, meta, path = snapshot
        if json_str == "{}":
            self._timeline = None
            self._timeline_path = path
            return
        tl = timeline_from_json(json_str)
        if meta:
            tl.metadata = meta
        self._timeline = tl
        self._timeline_path = path

    def _require_timeline(self, operation: str) -> Timeline:
        """Ensure a timeline is loaded, raising ``TimelineStateError`` otherwise.

        Args:
            operation: The operation name for the error message.

        Returns:
            The active ``Timeline``.

        Raises:
            TimelineStateError: If no timeline is loaded.

        """
        if self._timeline is None:
            raise TimelineStateError(
                f"Cannot {operation}: no timeline is loaded. "
                "Call create_timeline() or load() first.",
            )
        return self._timeline

    def _find_scene(
        self,
        tl: Timeline,
        scene_id: str,
    ) -> Scene:
        """Find a scene by ID or raise ``TimelineNotFoundError``.

        Args:
            tl:       The timeline.
            scene_id: The scene ID to find.

        Returns:
            The ``Scene``.

        Raises:
            TimelineNotFoundError: If not found.

        """
        scene = tl.get_scene(scene_id)
        if scene is None:
            raise TimelineNotFoundError(
                f"Scene '{scene_id}' not found",
                object_id=scene_id,
                object_type="scene",
            )
        return scene

    def _find_track(
        self,
        scene: Scene,
        track_id: str,
    ) -> Track:
        """Find a track by ID in a scene or raise ``TimelineNotFoundError``.

        Args:
            scene:    The scene.
            track_id: The track ID to find.

        Returns:
            The ``Track``.

        Raises:
            TimelineNotFoundError: If not found.

        """
        track = scene.get_track(track_id)
        if track is None:
            raise TimelineNotFoundError(
                f"Track '{track_id}' not found in scene '{scene.id}'",
                object_id=track_id,
                object_type="track",
            )
        return track

    def _deep_duplicate_scene(
        self,
        source: Scene,
        scene_id_override: str | None = None,
    ) -> Scene:
        """Deep-duplicate a scene, assigning new IDs to all objects.

        Args:
            source:            The source ``Scene`` to duplicate.
            scene_id_override: Optional new scene ID.

        Returns:
            A new ``Scene`` with fresh IDs throughout.

        """
        new_scene_id = scene_id_override if scene_id_override is not None else generate_id()

        new_tracks: list[Track] = []
        for track in source.tracks:
            new_segments: list[Any] = []
            for seg in track.segments:
                new_seg = copy.deepcopy(seg)
                new_seg.id = generate_id()
                new_segments.append(new_seg)

            new_track = Track(
                id=generate_id(),
                kind=track.kind,
                name=track.name,
                segments=new_segments,
                effects=(copy.deepcopy(track.effects) if track.effects else None),
                metadata=(copy.deepcopy(track.metadata) if track.metadata else None),
            )
            new_tracks.append(new_track)

        transitions = None
        if source.transitions:
            transitions = [copy.deepcopy(t) for t in source.transitions]

        new_scene = Scene(
            id=new_scene_id,
            name=source.name,
            duration=copy.deepcopy(source.duration),
            start_time=None,
            tracks=new_tracks,
            transitions=transitions,
            metadata=(copy.deepcopy(source.metadata) if source.metadata else None),
        )
        return new_scene
