"""Timeline event model and event bus for the Timeline Engine.

This module defines the event infrastructure specified by TASK-012 (C5):
* TimelineEvent -- frozen dataclass for all timeline events
* TimelineEventBus -- synchronous in-memory event bus with listener management
* 17 event type constants matching the approved event set

Architecture:
    The event bus is owned by ``TimelineEngine``. Editing operations emit
    events only after successful validation and commit. Rolled-back
    operations never emit events.

    Listener exceptions are caught, logged at WARNING level, and swallowed.
    A single failing listener does not prevent remaining listeners from
    receiving the event.

"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("docshort.timeline.events")

# ---------------------------------------------------------------------------
# Event type constants
# ---------------------------------------------------------------------------

# Timeline lifecycle
TIMELINE_CREATED = "timeline.created"
TIMELINE_LOADED = "timeline.loaded"
TIMELINE_SAVED = "timeline.saved"
TIMELINE_VALIDATED = "timeline.validated"

# Scene events
SCENE_ADDED = "scene.added"
SCENE_REMOVED = "scene.removed"
SCENE_MOVED = "scene.moved"
SCENE_DUPLICATED = "scene.duplicated"

# Track events
TRACK_CREATED = "track.created"
TRACK_REMOVED = "track.removed"
TRACK_REORDERED = "track.reordered"

# Segment events
SEGMENT_INSERTED = "segment.inserted"
SEGMENT_REMOVED = "segment.removed"
SEGMENT_MOVED = "segment.moved"
SEGMENT_TRIMMED = "segment.trimmed"
SEGMENT_SPLIT = "segment.split"
SEGMENT_REPLACED = "segment.replaced"

# ---------------------------------------------------------------------------
# All event types (frozenset for validation / iteration)
# ---------------------------------------------------------------------------

ALL_EVENT_TYPES: frozenset[str] = frozenset(
    {
        TIMELINE_CREATED,
        TIMELINE_LOADED,
        TIMELINE_SAVED,
        TIMELINE_VALIDATED,
        SCENE_ADDED,
        SCENE_REMOVED,
        SCENE_MOVED,
        SCENE_DUPLICATED,
        TRACK_CREATED,
        TRACK_REMOVED,
        TRACK_REORDERED,
        SEGMENT_INSERTED,
        SEGMENT_REMOVED,
        SEGMENT_MOVED,
        SEGMENT_TRIMMED,
        SEGMENT_SPLIT,
        SEGMENT_REPLACED,
    }
)


# ---------------------------------------------------------------------------
# Event base class
# ---------------------------------------------------------------------------


def _generate_event_id() -> str:
    """Generate a UUID4 string for a new event.

    Returns:
        A new UUID4 string.

    """
    return str(uuid.uuid4())


@dataclass(frozen=True)
class TimelineEvent:
    """Base class for all timeline events.

    Every event carries a unique ``event_id`` for identification, an
    ``event_type`` string (dot-separated lowercase), a ``timestamp``
    from ``time.time()`` at emission, and an event-specific ``payload``
    dictionary containing all relevant data (see TASK-012 section 19.2).

    Attributes:
        event_id:   UUID4 string uniquely identifying this event.
        event_type: Dot-separated lowercase event type
                    (e.g. ``"scene.added"``).
        timestamp:  ``time.time()`` when the event was created.
        payload:    Dictionary of event-specific data.

    """

    event_id: str = field(default_factory=_generate_event_id)
    event_type: str = ""
    timestamp: float = 0.0
    payload: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Event bus
# ---------------------------------------------------------------------------


class TimelineEventBus:
    """Synchronous in-memory event bus for timeline events.

    Listeners are stored in registration order. Events are dispatched
    synchronously to all listeners. A single failing listener does not
    prevent other listeners from receiving the event.

    Listeners are stored as ``(listener_id, callback)`` tuples.
    The ``listener_id`` is a UUID4 string returned by :meth:`on_event`
    and used to unregister via :meth:`off_event`.
    """

    def __init__(self) -> None:
        """Initialize the event bus with an empty listener list."""
        self._listeners: list[tuple[str, Callable[[TimelineEvent], None]]] = []

    # ------------------------------------------------------------------
    # Listener management
    # ------------------------------------------------------------------

    def on_event(
        self,
        callback: Callable[[TimelineEvent], None],
    ) -> str:
        """Register an event listener.

        Args:
            callback: A callable that accepts a ``TimelineEvent``.

        Returns:
            A UUID4 listener ID that can be used to unregister via
            :meth:`off_event`.

        """
        listener_id = str(uuid.uuid4())
        self._listeners.append((listener_id, callback))
        return listener_id

    def off_event(self, listener_id: str) -> None:
        """Remove a previously registered event listener.

        Args:
            listener_id: The UUID4 string returned by :meth:`on_event`.

        If the listener is not found, this operation is a no-op.

        """
        self._listeners = [(lid, cb) for lid, cb in self._listeners if lid != listener_id]

    def clear_listeners(self) -> None:
        """Remove all registered listeners."""
        self._listeners.clear()

    def listener_count(self) -> int:
        """Return the number of registered listeners."""
        return len(self._listeners)

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    def dispatch(self, event: TimelineEvent) -> None:
        """Dispatch an event to all registered listeners.

        Listeners are called synchronously in registration order.
        If a listener raises an exception, it is logged at WARNING
        level and the remaining listeners are still called. The
        exception is not propagated to the caller.

        Args:
            event: The ``TimelineEvent`` to dispatch.

        """
        # Snapshot listeners for safe iteration (prevents modification
        # during dispatch from affecting this dispatch cycle).
        listeners = list(self._listeners)
        for listener_id, callback in listeners:
            try:
                callback(event)
            except Exception:
                logger.warning(
                    "Event listener '%s' failed for event type '%s':",
                    listener_id,
                    event.event_type,
                    exc_info=True,
                )
