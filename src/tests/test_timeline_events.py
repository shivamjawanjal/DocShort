"""Comprehensive tests for Timeline Engine Milestone 7 — Event System.

Tests cover:
    - TimelineEvent model: creation, frozen dataclass, event_id generation
    - TimelineEventBus: registration, dispatch, listener ordering, failure
    - Engine event emission: all 17 event types
    - Integration: listener receives correct events, payload verification
    - Edge cases: multiple listeners, no listeners, listener failure isolation
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

import pytest

from docshort.timeline.engine import TimelineEngine
from docshort.timeline.events import (
    ALL_EVENT_TYPES,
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
    TRACK_CREATED,
    TRACK_REMOVED,
    TRACK_REORDERED,
    TimelineEvent,
    TimelineEventBus,
)
from docshort.timeline.models import (
    TRACK_KIND_VIDEO,
    RationalTime,
    Scene,
    TimeRange,
    Track,
    VideoClip,
    generate_id,
)

# ===================================================================
# Helpers
# ===================================================================


def _make_engine_with_timeline() -> TimelineEngine:
    """Create an engine with a fresh timeline."""
    engine = TimelineEngine()
    engine.create_timeline()
    return engine


def _make_scene(name: str = "S1") -> Scene:
    """Create a scene with one video track containing one clip."""
    track = Track(
        id=generate_id(),
        kind=TRACK_KIND_VIDEO,
        name="V1",
    )
    clip = VideoClip(
        id=generate_id(),
        name="Clip",
        timeline_range=TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=2400, rate=24),
        ),
    )
    track.add_segment(clip)
    scene = Scene(
        id=generate_id(),
        name=name,
        duration=RationalTime(value=2400, rate=24),
        tracks=[track],
    )
    return scene


def _make_clip(
    start: int = 0,
    duration: int = 2400,
    rate: int = 24,
    name: str = "Clip",
    asset_id: str = "",
) -> VideoClip:
    return VideoClip(
        id=generate_id(),
        name=name,
        asset_id=asset_id,
        timeline_range=TimeRange(
            start_time=RationalTime(value=start, rate=rate),
            duration=RationalTime(value=duration, rate=rate),
        ),
    )


# ===================================================================
# TimelineEvent Model Tests
# ===================================================================


class TestTimelineEvent:
    """Tests for the TimelineEvent dataclass."""

    def test_event_creation(self) -> None:
        """Event can be created with event_type and timestamp."""
        event = TimelineEvent(event_type="test.event", timestamp=1.0)
        assert event.event_type == "test.event"
        assert event.timestamp == 1.0
        assert event.payload == {}

    def test_event_id_auto_generated(self) -> None:
        """Event gets a UUID4 event_id if not provided."""
        event = TimelineEvent(event_type="test.event", timestamp=1.0)
        assert isinstance(event.event_id, str)
        assert len(event.event_id) == 36  # UUID4 format

    def test_event_id_unique(self) -> None:
        """Each event gets a unique event_id."""
        events = [
            TimelineEvent(event_type="test.event", timestamp=1.0)
            for _ in range(100)
        ]
        ids = {e.event_id for e in events}
        assert len(ids) == 100

    def test_event_id_explicit(self) -> None:
        """Event can be created with an explicit event_id."""
        event = TimelineEvent(
            event_id="custom-id",
            event_type="test.event",
            timestamp=1.0,
        )
        assert event.event_id == "custom-id"

    def test_event_frozen(self) -> None:
        """Event is a frozen dataclass (immutable)."""
        event = TimelineEvent(event_type="test.event", timestamp=1.0)
        with pytest.raises(AttributeError):
            event.event_type = "other"  # type: ignore[misc]

    def test_event_payload(self) -> None:
        """Event carries a payload dictionary."""
        event = TimelineEvent(
            event_type="test.event",
            timestamp=1.0,
            payload={"key": "value", "count": 42},
        )
        assert event.payload == {"key": "value", "count": 42}

    def test_event_payload_default_empty(self) -> None:
        """Event payload defaults to empty dict."""
        event = TimelineEvent(event_type="test.event", timestamp=1.0)
        assert event.payload == {}

    def test_event_all_fields(self) -> None:
        """Event with all fields specified."""
        event = TimelineEvent(
            event_id="my-id",
            event_type="scene.added",
            timestamp=1234567890.0,
            payload={"scene_id": "s1"},
        )
        assert event.event_id == "my-id"
        assert event.event_type == "scene.added"
        assert event.timestamp == 1234567890.0
        assert event.payload == {"scene_id": "s1"}


# ===================================================================
# Event Type Constants Tests
# ===================================================================


class TestEventTypes:
    """Tests for event type constants."""

    def test_all_event_types_count(self) -> None:
        """All 17 event types are defined."""
        assert len(ALL_EVENT_TYPES) == 17

    def test_timeline_events(self) -> None:
        """Timeline lifecycle events exist."""
        assert TIMELINE_CREATED == "timeline.created"
        assert TIMELINE_LOADED == "timeline.loaded"
        assert TIMELINE_SAVED == "timeline.saved"
        assert TIMELINE_VALIDATED == "timeline.validated"

    def test_scene_events(self) -> None:
        """Scene events exist."""
        assert SCENE_ADDED == "scene.added"
        assert SCENE_REMOVED == "scene.removed"
        assert SCENE_MOVED == "scene.moved"
        assert SCENE_DUPLICATED == "scene.duplicated"

    def test_track_events(self) -> None:
        """Track events exist."""
        assert TRACK_CREATED == "track.created"
        assert TRACK_REMOVED == "track.removed"
        assert TRACK_REORDERED == "track.reordered"

    def test_segment_events(self) -> None:
        """Segment events exist."""
        assert SEGMENT_INSERTED == "segment.inserted"
        assert SEGMENT_REMOVED == "segment.removed"
        assert SEGMENT_MOVED == "segment.moved"
        assert SEGMENT_TRIMMED == "segment.trimmed"
        assert SEGMENT_SPLIT == "segment.split"
        assert SEGMENT_REPLACED == "segment.replaced"

    def test_all_types_frozenset(self) -> None:
        """ALL_EVENT_TYPES is a frozenset."""
        assert isinstance(ALL_EVENT_TYPES, frozenset)


# ===================================================================
# TimelineEventBus Tests
# ===================================================================


class TestTimelineEventBus:
    """Tests for the TimelineEventBus."""

    def test_bus_creation(self) -> None:
        """Event bus can be created."""
        bus = TimelineEventBus()
        assert bus.listener_count() == 0

    def test_register_listener(self) -> None:
        """Registering a listener returns a listener ID."""
        bus = TimelineEventBus()
        listener_id = bus.on_event(lambda e: None)
        assert isinstance(listener_id, str)
        assert bus.listener_count() == 1

    def test_register_multiple_listeners(self) -> None:
        """Multiple listeners can be registered."""
        bus = TimelineEventBus()
        id1 = bus.on_event(lambda e: None)
        id2 = bus.on_event(lambda e: None)
        assert id1 != id2
        assert bus.listener_count() == 2

    def test_unregister_listener(self) -> None:
        """Unregistering a listener removes it."""
        bus = TimelineEventBus()
        listener_id = bus.on_event(lambda e: None)
        bus.off_event(listener_id)
        assert bus.listener_count() == 0

    def test_unregister_nonexistent(self) -> None:
        """Unregistering a nonexistent listener is a no-op."""
        bus = TimelineEventBus()
        bus.on_event(lambda e: None)
        bus.off_event("nonexistent-id")
        assert bus.listener_count() == 1

    def test_clear_listeners(self) -> None:
        """clear_listeners removes all registered listeners."""
        bus = TimelineEventBus()
        bus.on_event(lambda e: None)
        bus.on_event(lambda e: None)
        bus.clear_listeners()
        assert bus.listener_count() == 0

    def test_dispatch_single_listener(self) -> None:
        """Dispatch sends event to a single listener."""
        bus = TimelineEventBus()
        received: list[TimelineEvent] = []
        bus.on_event(lambda e: received.append(e))
        event = TimelineEvent(event_type="test", timestamp=1.0)
        bus.dispatch(event)
        assert len(received) == 1
        assert received[0] is event

    def test_dispatch_multiple_listeners(self) -> None:
        """Dispatch sends event to all registered listeners."""
        bus = TimelineEventBus()
        received1: list[TimelineEvent] = []
        received2: list[TimelineEvent] = []
        bus.on_event(lambda e: received1.append(e))
        bus.on_event(lambda e: received2.append(e))
        event = TimelineEvent(event_type="test", timestamp=1.0)
        bus.dispatch(event)
        assert len(received1) == 1
        assert len(received2) == 1

    def test_dispatch_no_listeners(self) -> None:
        """Dispatch with no listeners is a no-op."""
        bus = TimelineEventBus()
        event = TimelineEvent(event_type="test", timestamp=1.0)
        bus.dispatch(event)  # Should not raise

    def test_dispatch_ordering(self) -> None:
        """Listeners are called in registration order."""
        bus = TimelineEventBus()
        order: list[int] = []
        bus.on_event(lambda e: order.append(1))
        bus.on_event(lambda e: order.append(2))
        bus.on_event(lambda e: order.append(3))
        bus.dispatch(TimelineEvent(event_type="test", timestamp=1.0))
        assert order == [1, 2, 3]

    def test_listener_failure_isolation(self) -> None:
        """A failing listener does not prevent other listeners from receiving events."""
        bus = TimelineEventBus()
        received: list[TimelineEvent] = []

        def failing_listener(e: TimelineEvent) -> None:
            raise RuntimeError("boom")

        bus.on_event(failing_listener)
        bus.on_event(lambda e: received.append(e))
        event = TimelineEvent(event_type="test", timestamp=1.0)
        bus.dispatch(event)
        assert len(received) == 1
        assert received[0] is event

    def test_listener_failure_logged(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A failing listener is logged at WARNING level."""
        bus = TimelineEventBus()

        def failing_listener(e: TimelineEvent) -> None:
            raise RuntimeError("boom")

        bus.on_event(failing_listener)
        with caplog.at_level(logging.WARNING, logger="docshort.timeline.events"):
            bus.dispatch(TimelineEvent(event_type="test", timestamp=1.0))
        assert "boom" in caplog.text

    def test_unregister_during_dispatch(self) -> None:
        """Unregistering a listener during dispatch uses a snapshot."""
        bus = TimelineEventBus()
        calls: list[str] = []
        id1 = bus.on_event(lambda e: calls.append("a"))
        bus.on_event(lambda e: calls.append("b"))

        def unregister_and_call(e: TimelineEvent) -> None:
            bus.off_event(id1)
            calls.append("c")

        bus.on_event(unregister_and_call)
        bus.dispatch(TimelineEvent(event_type="test", timestamp=1.0))
        # All three should fire (snapshot of listeners at dispatch time)
        assert calls == ["a", "b", "c"]
        # After dispatch, only id2 and unregister_and_call remain
        assert bus.listener_count() == 2


# ===================================================================
# Engine Event Emission — Lifecycle Events
# ===================================================================


class TestEngineLifecycleEvents:
    """Tests for engine lifecycle event emission."""

    def test_create_timeline_emits_event(self) -> None:
        """create_timeline emits TIMELINE_CREATED."""
        engine = TimelineEngine()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.create_timeline()
        assert len(events) == 1
        assert events[0].event_type == TIMELINE_CREATED

    def test_create_timeline_payload(self) -> None:
        """TIMELINE_CREATED event has correct payload."""
        engine = TimelineEngine()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.create_timeline(timeline_version="2.0.0")
        payload = events[0].payload
        assert payload["timeline_version"] == "2.0.0"
        assert payload["scene_count"] == 0

    def test_load_emits_event(self, tmp_path: Path) -> None:
        """Load emits TIMELINE_LOADED."""
        engine = _make_engine_with_timeline()
        engine.insert_scene(_make_scene("S1"))
        tmp_file = tmp_path / "test_load_events.json"
        engine.save(tmp_file)

        engine2 = TimelineEngine()
        events: list[TimelineEvent] = []
        engine2.on_event(lambda e: events.append(e))
        engine2.load(tmp_file)
        assert len(events) == 1
        assert events[0].event_type == TIMELINE_LOADED
        payload = events[0].payload
        assert "scene_count" in payload
        assert "total_duration_ticks" in payload

    def test_save_emits_event(self, tmp_path: Path) -> None:
        """Save emits TIMELINE_SAVED."""
        engine = _make_engine_with_timeline()
        engine.insert_scene(_make_scene("S1"))
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.save(tmp_path / "test_save_events.json")
        assert len(events) == 1
        assert events[0].event_type == TIMELINE_SAVED
        payload = events[0].payload
        assert "path" in payload
        assert "scene_count" in payload
        assert "segment_count" in payload

    def test_validate_emits_event(self) -> None:
        """Validate emits TIMELINE_VALIDATED."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.validate()
        assert len(events) == 1
        assert events[0].event_type == TIMELINE_VALIDATED
        payload = events[0].payload
        assert "valid" in payload
        assert "fatal_count" in payload
        assert "warning_count" in payload
        assert "mode" in payload


# ===================================================================
# Engine Event Emission — Scene Events
# ===================================================================


class TestEngineSceneEvents:
    """Tests for scene event emission."""

    def test_insert_scene_emits_event(self) -> None:
        """insert_scene emits SCENE_ADDED."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        scene = _make_scene()
        engine.insert_scene(scene)
        assert len(events) == 1
        assert events[0].event_type == SCENE_ADDED

    def test_insert_scene_payload(self) -> None:
        """SCENE_ADDED event has correct payload."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        scene = _make_scene()
        engine.insert_scene(scene)
        payload = events[0].payload
        assert payload["scene_id"] == scene.id
        assert payload["scene_index"] == 0
        assert payload["scene_count"] == 1

    def test_remove_scene_emits_event(self) -> None:
        """remove_scene emits SCENE_REMOVED."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.remove_scene(scene.id)
        assert len(events) == 1
        assert events[0].event_type == SCENE_REMOVED

    def test_remove_scene_payload(self) -> None:
        """SCENE_REMOVED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("MyScene")
        engine.insert_scene(scene)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.remove_scene(scene.id)
        payload = events[0].payload
        assert payload["scene_id"] == scene.id
        assert payload["scene_name"] == "MyScene"
        assert payload["scene_count"] == 0

    def test_move_scene_emits_event(self) -> None:
        """move_scene emits SCENE_MOVED."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("S1")
        s2 = _make_scene("S2")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.move_scene(s1.id, 1)
        assert len(events) == 1
        assert events[0].event_type == SCENE_MOVED

    def test_move_scene_payload(self) -> None:
        """SCENE_MOVED event has correct payload."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("S1")
        s2 = _make_scene("S2")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.move_scene(s1.id, 1)
        payload = events[0].payload
        assert payload["scene_id"] == s1.id
        assert payload["old_index"] == 0
        assert payload["new_index"] == 1

    def test_duplicate_scene_emits_event(self) -> None:
        """duplicate_scene emits SCENE_DUPLICATED."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.duplicate_scene(scene.id)
        assert len(events) == 1
        assert events[0].event_type == SCENE_DUPLICATED

    def test_duplicate_scene_payload(self) -> None:
        """SCENE_DUPLICATED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        new_scene = engine.duplicate_scene(scene.id)
        payload = events[0].payload
        assert payload["source_scene_id"] == scene.id
        assert payload["new_scene_id"] == new_scene.id


# ===================================================================
# Engine Event Emission — Track Events
# ===================================================================


class TestEngineTrackEvents:
    """Tests for track event emission."""

    def test_remove_track_emits_event(self) -> None:
        """remove_track emits TRACK_REMOVED."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = engine.create_track(kind=TRACK_KIND_VIDEO, name="V2")
        scene.add_track(track)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.remove_track(scene.id, track.id)
        assert len(events) == 1
        assert events[0].event_type == TRACK_REMOVED

    def test_remove_track_payload(self) -> None:
        """TRACK_REMOVED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = engine.create_track(kind=TRACK_KIND_VIDEO, name="V2")
        scene.add_track(track)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.remove_track(scene.id, track.id)
        payload = events[0].payload
        assert payload["scene_id"] == scene.id
        assert payload["track_id"] == track.id
        assert payload["track_kind"] == TRACK_KIND_VIDEO

    def test_reorder_track_emits_event(self) -> None:
        """reorder_track emits TRACK_REORDERED."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track2 = engine.create_track(kind=TRACK_KIND_VIDEO, name="V2")
        scene.add_track(track2)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.reorder_track(scene.id, track2.id, 0)
        assert len(events) == 1
        assert events[0].event_type == TRACK_REORDERED

    def test_reorder_track_payload(self) -> None:
        """TRACK_REORDERED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track2 = engine.create_track(kind=TRACK_KIND_VIDEO, name="V2")
        scene.add_track(track2)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.reorder_track(scene.id, track2.id, 0)
        payload = events[0].payload
        assert payload["scene_id"] == scene.id
        assert payload["track_id"] == track2.id
        assert payload["old_index"] == 1
        assert payload["new_index"] == 0


# ===================================================================
# Engine Event Emission — Segment Events
# ===================================================================


class TestEngineSegmentEvents:
    """Tests for segment event emission."""

    def _setup_scene_with_track(self, engine: TimelineEngine) -> tuple[str, str]:
        """Insert a scene with one track and return (scene_id, track_id)."""
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        return scene.id, track.id

    def test_insert_segment_emits_event(self) -> None:
        """insert_segment emits SEGMENT_INSERTED."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=2400)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.insert_segment(scene_id, track_id, clip)
        assert len(events) == 1
        assert events[0].event_type == SEGMENT_INSERTED

    def test_insert_segment_payload(self) -> None:
        """SEGMENT_INSERTED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=2400)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.insert_segment(scene_id, track_id, clip)
        payload = events[0].payload
        assert payload["scene_id"] == scene_id
        assert payload["track_id"] == track_id
        assert payload["segment_id"] == clip.id
        assert payload["segment_type"] == "VideoClip"

    def test_remove_segment_emits_event(self) -> None:
        """remove_segment emits SEGMENT_REMOVED."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=2400)
        engine.insert_segment(scene_id, track_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.remove_segment(scene_id, track_id, clip.id)
        assert len(events) == 1
        assert events[0].event_type == SEGMENT_REMOVED

    def test_remove_segment_payload(self) -> None:
        """SEGMENT_REMOVED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=2400)
        engine.insert_segment(scene_id, track_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.remove_segment(scene_id, track_id, clip.id)
        payload = events[0].payload
        assert payload["scene_id"] == scene_id
        assert payload["track_id"] == track_id
        assert payload["segment_id"] == clip.id

    def test_move_segment_emits_event(self) -> None:
        """move_segment emits SEGMENT_MOVED."""
        engine = _make_engine_with_timeline()
        s1_id, t1_id = self._setup_scene_with_track(engine)
        s2 = _make_scene("S2")
        engine.insert_scene(s2)
        t2_id = s2.tracks[0].id
        clip = _make_clip(start=2400, duration=2400)
        engine.insert_segment(s1_id, t1_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.move_segment(s1_id, t1_id, clip.id, s2.id, t2_id)
        assert len(events) == 1
        assert events[0].event_type == SEGMENT_MOVED

    def test_move_segment_payload(self) -> None:
        """SEGMENT_MOVED event has correct payload."""
        engine = _make_engine_with_timeline()
        s1_id, t1_id = self._setup_scene_with_track(engine)
        s2 = _make_scene("S2")
        engine.insert_scene(s2)
        t2_id = s2.tracks[0].id
        clip = _make_clip(start=2400, duration=2400)
        engine.insert_segment(s1_id, t1_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.move_segment(s1_id, t1_id, clip.id, s2.id, t2_id)
        payload = events[0].payload
        assert payload["scene_id"] == s2.id
        assert payload["track_id"] == t2_id
        assert payload["segment_id"] == clip.id
        assert "old_range" in payload
        assert "new_range" in payload

    def test_replace_segment_emits_event(self) -> None:
        """replace_segment emits SEGMENT_REPLACED."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        old_clip = _make_clip(start=2400, duration=2400, name="Old")
        engine.insert_segment(scene_id, track_id, old_clip)
        new_clip = _make_clip(start=2400, duration=1200, name="New")
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.replace_segment(scene_id, track_id, old_clip.id, new_clip)
        assert len(events) == 1
        assert events[0].event_type == SEGMENT_REPLACED

    def test_replace_segment_payload(self) -> None:
        """SEGMENT_REPLACED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        old_clip = _make_clip(start=2400, duration=2400, name="Old")
        engine.insert_segment(scene_id, track_id, old_clip)
        new_clip = _make_clip(start=2400, duration=1200, name="New")
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.replace_segment(scene_id, track_id, old_clip.id, new_clip)
        payload = events[0].payload
        assert payload["scene_id"] == scene_id
        assert payload["track_id"] == track_id
        assert payload["old_id"] == old_clip.id
        assert payload["new_id"] == new_clip.id

    def test_split_segment_emits_event(self) -> None:
        """split_segment emits SEGMENT_SPLIT."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=4800)
        engine.insert_segment(scene_id, track_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        split_time = RationalTime(value=2400 + 2400, rate=24)
        engine.split_segment(scene_id, track_id, clip.id, split_time)
        assert len(events) == 1
        assert events[0].event_type == SEGMENT_SPLIT

    def test_split_segment_payload(self) -> None:
        """SEGMENT_SPLIT event has correct payload."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=4800)
        engine.insert_segment(scene_id, track_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        split_time = RationalTime(value=2400 + 2400, rate=24)
        left, right = engine.split_segment(
            scene_id, track_id, clip.id, split_time,
        )
        payload = events[0].payload
        assert payload["scene_id"] == scene_id
        assert payload["track_id"] == track_id
        assert payload["original_id"] == clip.id
        assert payload["left_id"] == left.id
        assert payload["right_id"] == right.id

    def test_trim_segment_emits_event(self) -> None:
        """trim_segment emits SEGMENT_TRIMMED."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=4800)
        engine.insert_segment(scene_id, track_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        new_dur = RationalTime(value=2400, rate=24)
        engine.trim_segment(scene_id, track_id, clip.id, new_duration=new_dur)
        assert len(events) == 1
        assert events[0].event_type == SEGMENT_TRIMMED

    def test_trim_segment_payload(self) -> None:
        """SEGMENT_TRIMMED event has correct payload."""
        engine = _make_engine_with_timeline()
        scene_id, track_id = self._setup_scene_with_track(engine)
        clip = _make_clip(start=2400, duration=4800)
        engine.insert_segment(scene_id, track_id, clip)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        new_dur = RationalTime(value=2400, rate=24)
        engine.trim_segment(scene_id, track_id, clip.id, new_duration=new_dur)
        payload = events[0].payload
        assert payload["scene_id"] == scene_id
        assert payload["track_id"] == track_id
        assert payload["segment_id"] == clip.id
        assert "new_start" in payload
        assert "new_duration" in payload


# ===================================================================
# Event Emission Order — Transaction Safety
# ===================================================================


class TestEventTransactionSafety:
    """Tests that events are only emitted after successful commit."""

    def test_rollback_does_not_emit_scene_event(self) -> None:
        """Failed insert_scene does not emit SCENE_ADDED."""
        engine = _make_engine_with_timeline()
        scene1 = _make_scene("S1")
        engine.insert_scene(scene1)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        _make_scene("S1")  # duplicate name, but same ID
        # scene2.id is unique, but we try to insert a scene with same name
        # Actually, we need a duplicate ID to trigger rollback
        scene3 = Scene(
            id=scene1.id,  # Duplicate ID
            name="S3",
            tracks=[],
        )
        with contextlib.suppress(Exception):
            engine.insert_scene(scene3)
        # No events should be emitted for the failed operation
        assert len(events) == 0

    def test_rollback_does_not_emit_segment_event(self) -> None:
        """Failed insert_segment does not emit SEGMENT_INSERTED."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        # The scene already has a clip at [0, 2400), so insert a non-overlapping
        # clip first (at 2400), then try to insert an overlapping one.
        clip1 = _make_clip(start=2400, duration=2400)
        engine.insert_segment(scene.id, track.id, clip1)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        # Insert overlapping segment — should fail
        clip2 = _make_clip(start=100, duration=1200)
        with contextlib.suppress(Exception):
            engine.insert_segment(scene.id, track.id, clip2)
        assert len(events) == 0

    def test_success_only_emits_after_commit(self) -> None:
        """Event is emitted only after the operation commits successfully."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        scene = _make_scene()
        engine.insert_scene(scene)
        # Verify event was emitted with correct count
        assert len(events) == 1
        assert events[0].event_type == SCENE_ADDED
        assert events[0].payload["scene_count"] == 1


# ===================================================================
# Integration — Multi-Operation Event Sequence
# ===================================================================


class TestEventSequence:
    """Tests for event sequences across multiple operations."""

    def test_full_scene_lifecycle(self) -> None:
        """Complete scene lifecycle emits correct event sequence."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        scene = _make_scene()
        engine.insert_scene(scene)
        engine.move_scene(scene.id, 0)
        engine.duplicate_scene(scene.id)
        engine.remove_scene(scene.id)
        types = [e.event_type for e in events]
        assert types == [
            SCENE_ADDED,
            SCENE_MOVED,
            SCENE_DUPLICATED,
            SCENE_REMOVED,
        ]

    def test_full_segment_lifecycle(self) -> None:
        """Complete segment lifecycle emits correct event sequence."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        clip = _make_clip(start=2400, duration=4800)
        engine.insert_segment(scene.id, track.id, clip)
        engine.move_segment(
            scene.id, track.id, clip.id,
            scene.id, track.id, 0,
        )
        new_dur = RationalTime(value=2400, rate=24)
        engine.trim_segment(scene.id, track.id, clip.id, new_duration=new_dur)
        types = [e.event_type for e in events]
        assert types == [
            SEGMENT_INSERTED,
            SEGMENT_MOVED,
            SEGMENT_TRIMMED,
        ]

    def test_events_not_emitted_for_read_operations(self) -> None:
        """Read-only operations (validate, serialize) do not emit events."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.validate()
        engine.serialize()
        # validate emits TIMELINE_VALIDATED, serialize emits nothing
        types = [e.event_type for e in events]
        assert TIMELINE_VALIDATED in types
        # serialize should not emit
        assert len(types) == 1  # Only validate

    def test_event_ids_are_unique_across_operations(self) -> None:
        """Events from different operations have unique event_ids."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        s1 = _make_scene("S1")
        s2 = _make_scene("S2")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.remove_scene(s1.id)
        ids = [e.event_id for e in events]
        assert len(ids) == len(set(ids))

    def test_event_timestamps_monotonic(self) -> None:
        """Events have monotonically non-decreasing timestamps."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        for i in range(5):
            scene = _make_scene(f"S{i}")
            engine.insert_scene(scene)
        # Timestamps should be non-decreasing
        for i in range(1, len(events)):
            assert events[i].timestamp >= events[i - 1].timestamp


# ===================================================================
# Listener Management Integration
# ===================================================================


class TestListenerManagement:
    """Tests for listener management through the engine."""

    def test_off_event_removes_listener(self) -> None:
        """off_event removes a specific listener."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        listener_id = engine.on_event(lambda e: events.append(e))
        engine.off_event(listener_id)
        engine.insert_scene(_make_scene())
        assert len(events) == 0

    def test_clear_event_listeners(self) -> None:
        """clear_event_listeners removes all listeners."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.on_event(lambda e: events.append(e))
        engine.clear_event_listeners()
        engine.insert_scene(_make_scene())
        assert len(events) == 0

    def test_multiple_listeners_receive_same_event(self) -> None:
        """Multiple listeners all receive the same event."""
        engine = _make_engine_with_timeline()
        events1: list[TimelineEvent] = []
        events2: list[TimelineEvent] = []
        engine.on_event(lambda e: events1.append(e))
        engine.on_event(lambda e: events2.append(e))
        engine.insert_scene(_make_scene())
        assert len(events1) == 1
        assert len(events2) == 1
        assert events1[0].event_id == events2[0].event_id


# ===================================================================
# Edge Cases
# ===================================================================


class TestEventEdgeCases:
    """Edge cases for the event system."""

    def test_event_with_empty_payload(self) -> None:
        """Event with empty payload works correctly."""
        engine = _make_engine_with_timeline()
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.insert_scene(_make_scene())
        assert events[0].payload is not None

    def test_event_with_complex_payload(self) -> None:
        """Event with nested payload structures works correctly."""
        bus = TimelineEventBus()
        received: list[TimelineEvent] = []
        bus.on_event(lambda e: received.append(e))
        event = TimelineEvent(
            event_type="test.complex",
            timestamp=1.0,
            payload={
                "nested": {"a": 1, "b": [2, 3]},
                "list": [1, 2, 3],
                "string": "hello",
            },
        )
        bus.dispatch(event)
        assert received[0].payload["nested"]["b"] == [2, 3]

    def test_timeline_event_frozen_prevents_mutation(self) -> None:
        """TimelineEvent frozen dataclass prevents attribute assignment."""
        event = TimelineEvent(
            event_type="test.event",
            timestamp=1.0,
            payload={"key": "value"},
        )
        with pytest.raises(AttributeError):
            event.event_type = "other"  # type: ignore[misc]

    def test_event_bus_dispatch_empty(self) -> None:
        """Dispatching to an empty bus does not raise."""
        bus = TimelineEventBus()
        bus.dispatch(TimelineEvent(event_type="empty", timestamp=0.0))

    def test_all_events_have_unique_types(self) -> None:
        """All event type constants are unique strings."""
        types = [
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
        ]
        assert len(types) == len(set(types))
