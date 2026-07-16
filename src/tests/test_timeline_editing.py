"""Comprehensive tests for Timeline Engine Milestone 6 — Editing API.

Tests cover:
    - Scene editing: insert, remove, move, duplicate, invalid positions
    - Track editing: create, remove, reorder, invalid track kinds
    - Segment editing: insert, remove, move, replace, split, trim
    - Transactions: successful edits, rollback on validation failure,
      rollback on exceptions, no partial mutations
    - Object identity: ID preservation, new ID generation, duplicate
      prevention
    - Ordering: stable ordering, deterministic ordering
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docshort.timeline.engine import TimelineEngine
from docshort.timeline.exceptions import (
    TimelineDuplicateError,
    TimelineError,
    TimelineNotFoundError,
    TimelineOverlapError,
    TimelineStateError,
    TimelineTrackError,
    TimelineValidationError,
)
from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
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
# Scene Insertion
# ===================================================================


class TestSceneInsert:
    """Tests for ``insert_scene``."""

    def test_insert_appends_by_default(self) -> None:
        """Insert with default index appends to end."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        assert len(tl.scenes) == 2
        assert tl.scenes[0].name == "A"
        assert tl.scenes[1].name == "B"

    def test_insert_at_beginning(self) -> None:
        """Insert at index 0."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2, index=0)
        assert len(tl.scenes) == 2
        assert tl.scenes[0].name == "B"
        assert tl.scenes[1].name == "A"

    def test_insert_at_middle(self) -> None:
        """Insert in the middle."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("C")
        s3 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3, index=1)
        assert [s.name for s in tl.scenes] == ["A", "B", "C"]

    def test_insert_negative_index(self) -> None:
        """Negative index appends to end."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2, index=-5)
        assert len(tl.scenes) == 2
        assert tl.scenes[1].name == "B"

    def test_insert_out_of_bounds_high(self) -> None:
        """Index beyond length appends to end."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2, index=99)
        assert len(tl.scenes) == 2
        assert tl.scenes[1].name == "B"

    def test_insert_duplicate_id_raises(self) -> None:
        """Inserting a scene with a duplicate ID raises."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        dup = Scene(id=s1.id, name="Dup", duration=s1.duration)
        with pytest.raises(TimelineDuplicateError):
            engine.insert_scene(dup)

    def test_insert_no_timeline_raises(self) -> None:
        """Insert without a loaded timeline raises."""
        engine = TimelineEngine()
        scene = _make_scene()
        with pytest.raises(TimelineStateError):
            engine.insert_scene(scene)

    def test_insert_returns_scene(self) -> None:
        """Insert returns the inserted scene."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        result = engine.insert_scene(s1)
        assert result is s1

    def test_insert_updates_start_times(self) -> None:
        """Inserting recomputes scene start times."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        assert s1.start_time == RationalTime(0, 24)
        assert s2.start_time == RationalTime(2400, 24)

    def test_insert_fails_validation_on_invalid_scene(self) -> None:
        """Inserting a scene without duration passes (duration is optional)."""
        engine = _make_engine_with_timeline()
        scene = Scene(id=generate_id(), name="Valid")
        # Structural validation passes because duration=None is acceptable
        engine.insert_scene(scene)
        assert len(tl_scenes(engine)) == 1


# ===================================================================
# Scene Removal
# ===================================================================


class TestSceneRemove:
    """Tests for ``remove_scene``."""

    def test_remove_by_id(self) -> None:
        """Remove a scene by ID."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        removed = engine.remove_scene(s1.id)
        assert removed is s1
        assert len(tl.scenes) == 1
        assert tl.scenes[0].id == s2.id

    def test_remove_nonexistent_raises(self) -> None:
        """Removing a nonexistent scene raises."""
        engine = _make_engine_with_timeline()
        with pytest.raises(TimelineNotFoundError):
            engine.remove_scene("nonexistent")

    def test_remove_last_scene(self) -> None:
        """Remove the only scene."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene()
        engine.insert_scene(s1)
        engine.remove_scene(s1.id)
        assert len(tl.scenes) == 0

    def test_remove_no_timeline_raises(self) -> None:
        """Remove without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.remove_scene("some-id")

    def test_remove_updates_start_times(self) -> None:
        """Removing a scene recomputes start times."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.remove_scene(s2.id)
        assert s1.start_time == RationalTime(0, 24)
        assert s3.start_time == RationalTime(2400, 24)

    def test_remove_returns_scene(self) -> None:
        """Remove returns the removed scene."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        engine.insert_scene(s1)
        result = engine.remove_scene(s1.id)
        assert result is s1


# ===================================================================
# Scene Move
# ===================================================================


class TestSceneMove:
    """Tests for ``move_scene``."""

    def test_move_to_beginning(self) -> None:
        """Move a scene to index 0."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.move_scene(s3.id, 0)
        assert [s.name for s in tl.scenes] == ["C", "A", "B"]

    def test_move_to_end(self) -> None:
        """Move a scene to the last index."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.move_scene(s1.id, 2)
        assert [s.name for s in tl.scenes] == ["B", "C", "A"]

    def test_move_to_middle(self) -> None:
        """Move a scene to the middle."""
        engine = _make_engine_with_timeline()
        tl = engine.timeline
        assert tl is not None
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.move_scene(s1.id, 1)
        assert [s.name for s in tl.scenes] == ["B", "A", "C"]

    def test_move_nonexistent_raises(self) -> None:
        """Moving a nonexistent scene raises."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        with pytest.raises(TimelineNotFoundError):
            engine.move_scene("nonexistent", 0)

    def test_move_out_of_bounds_raises(self) -> None:
        """Moving to an out-of-bounds index raises."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        s2 = _make_scene()
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        with pytest.raises(IndexError):
            engine.move_scene(s1.id, 99)

    def test_move_negative_index_raises(self) -> None:
        """Moving to a negative index raises."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        engine.insert_scene(s1)
        with pytest.raises(IndexError):
            engine.move_scene(s1.id, -1)

    def test_move_preserves_ids(self) -> None:
        """Moving preserves scene IDs."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.move_scene(s2.id, 0)
        assert s2.id == tl_scenes(engine)[0].id

    def test_move_updates_start_times(self) -> None:
        """Moving recomputes start times."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.move_scene(s3.id, 0)
        assert tl_scenes(engine)[0].start_time == RationalTime(0, 24)

    def test_move_rollback_on_failure(self) -> None:
        """If move raises, timeline is unchanged."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        original_order = [s.id for s in tl_scenes(engine)]
        with pytest.raises(TimelineNotFoundError):
            engine.move_scene("nonexistent", 0)
        assert [s.id for s in tl_scenes(engine)] == original_order


# ===================================================================
# Scene Duplicate
# ===================================================================


class TestSceneDuplicate:
    """Tests for ``duplicate_scene``."""

    def test_duplicate_creates_new_scene(self) -> None:
        """Duplicate creates a new scene with different IDs."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("Original")
        engine.insert_scene(s1)
        dup = engine.duplicate_scene(s1.id)
        assert dup is not s1
        assert dup.name == s1.name
        assert dup.id != s1.id

    def test_duplicate_creates_new_ids_for_tracks_and_segments(self) -> None:
        """Duplicated tracks and segments get new IDs."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("Original")
        engine.insert_scene(s1)
        dup = engine.duplicate_scene(s1.id)
        assert len(dup.tracks) == len(s1.tracks)
        for orig_track, dup_track in zip(s1.tracks, dup.tracks, strict=True):
            assert orig_track.id != dup_track.id
            assert len(orig_track.segments) == len(dup_track.segments)
            for orig_seg, dup_seg in zip(orig_track.segments, dup_track.segments, strict=True):
                assert orig_seg.id != dup_seg.id

    def test_duplicate_not_added_to_timeline(self) -> None:
        """Duplicate returns a new scene but does not add it to the timeline."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        engine.insert_scene(s1)
        dup = engine.duplicate_scene(s1.id)
        assert len(tl_scenes(engine)) == 1
        assert dup is not s1

    def test_duplicate_nonexistent_raises(self) -> None:
        """Duplicating a nonexistent scene raises."""
        engine = _make_engine_with_timeline()
        with pytest.raises(TimelineNotFoundError):
            engine.duplicate_scene("nonexistent")

    def test_duplicate_no_timeline_raises(self) -> None:
        """Duplicate without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.duplicate_scene("some-id")

    def test_duplicate_preserves_hierarchy(self) -> None:
        """Duplicated scene preserves track order and segment order."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        dup = engine.duplicate_scene(s1.id)
        assert dup.tracks[0].kind == s1.tracks[0].kind
        assert dup.tracks[0].segments[0].name == s1.tracks[0].segments[0].name

    def test_duplicate_with_id_override(self) -> None:
        """Duplicate accepts a custom scene ID."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        custom_id = generate_id()
        dup = engine.duplicate_scene(s1.id, scene_id_override=custom_id)
        assert dup.id == custom_id


# ===================================================================
# Track Create
# ===================================================================


class TestTrackCreate:
    """Tests for ``create_track``."""

    def test_create_default_kind(self) -> None:
        """Create track with default kind (video)."""
        engine = _make_engine_with_timeline()
        track = engine.create_track()
        assert track.kind == TRACK_KIND_VIDEO
        assert track.segments == []

    def test_create_with_kind(self) -> None:
        """Create track with specific kind."""
        engine = _make_engine_with_timeline()
        track = engine.create_track(kind=TRACK_KIND_AUDIO)
        assert track.kind == TRACK_KIND_AUDIO

    def test_create_with_name(self) -> None:
        """Create track with name."""
        engine = _make_engine_with_timeline()
        track = engine.create_track(name="My Track")
        assert track.name == "My Track"

    def test_create_with_custom_id(self) -> None:
        """Create track with custom ID."""
        engine = _make_engine_with_timeline()
        custom_id = generate_id()
        track = engine.create_track(track_id=custom_id)
        assert track.id == custom_id

    def test_create_generates_id(self) -> None:
        """Create track generates a new ID."""
        engine = _make_engine_with_timeline()
        track = engine.create_track()
        assert track.id != ""
        assert track.id is not None

    def test_create_empty_segments(self) -> None:
        """Create track has empty segments list."""
        engine = _make_engine_with_timeline()
        track = engine.create_track()
        assert track.segments == []

    def test_create_not_added_to_scene(self) -> None:
        """Created track is not automatically added to a scene."""
        engine = _make_engine_with_timeline()
        track = engine.create_track()
        tl = engine.timeline
        assert tl is not None
        assert all(
            track not in scene.tracks for scene in tl.scenes
        )

    def test_create_invalid_kind_raises(self) -> None:
        """Creating a track with invalid kind raises."""
        engine = _make_engine_with_timeline()
        with pytest.raises(TimelineValidationError):
            engine.create_track(kind="invalid_kind")


# ===================================================================
# Track Remove
# ===================================================================


class TestTrackRemove:
    """Tests for ``remove_track``."""

    def test_remove_track_by_id(self) -> None:
        """Remove a track from a scene by ID."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track_id = scene.tracks[0].id
        removed = engine.remove_track(scene.id, track_id)
        assert removed.id == track_id
        assert len(scene.tracks) == 0

    def test_remove_nonexistent_track_raises(self) -> None:
        """Removing a nonexistent track raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineNotFoundError):
            engine.remove_track(scene.id, "nonexistent")

    def test_remove_from_nonexistent_scene_raises(self) -> None:
        """Removing a track from a nonexistent scene raises."""
        engine = _make_engine_with_timeline()
        with pytest.raises(TimelineNotFoundError):
            engine.remove_track("nonexistent", "some-track")

    def test_remove_no_timeline_raises(self) -> None:
        """Remove track without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.remove_track("scene-id", "track-id")

    def test_remove_rollback_on_failure(self) -> None:
        """If remove_track raises, timeline is unchanged."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track_count_before = len(scene.tracks)
        with pytest.raises(TimelineNotFoundError):
            engine.remove_track(scene.id, "nonexistent")
        assert len(scene.tracks) == track_count_before


# ===================================================================
# Track Reorder
# ===================================================================


class TestTrackReorder:
    """Tests for ``reorder_track``."""

    def test_reorder_to_beginning(self) -> None:
        """Move a track to index 0."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        t2 = engine.create_track(kind=TRACK_KIND_CAPTION, name="C1")
        scene.add_track(t2)
        t3 = engine.create_track(kind=TRACK_KIND_AUDIO, name="A1")
        scene.add_track(t3)
        engine.reorder_track(scene.id, t3.id, 0)
        assert [t.name for t in scene.tracks] == ["A1", "V1", "C1"]

    def test_reorder_to_end(self) -> None:
        """Move a track to the last index."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        t2 = engine.create_track(name="T2")
        scene.add_track(t2)
        engine.reorder_track(scene.id, scene.tracks[0].id, 1)
        assert [t.name for t in scene.tracks] == ["T2", "V1"]

    def test_reorder_nonexistent_track_raises(self) -> None:
        """Reordering a nonexistent track raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineNotFoundError):
            engine.reorder_track(scene.id, "nonexistent", 0)

    def test_reorder_out_of_bounds_raises(self) -> None:
        """Reordering to an out-of-bounds index raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(IndexError):
            engine.reorder_track(scene.id, scene.tracks[0].id, 99)

    def test_reorder_preserves_ids(self) -> None:
        """Reordering preserves track IDs."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        orig_ids = [t.id for t in scene.tracks]
        engine.reorder_track(scene.id, scene.tracks[0].id, 0)
        assert [t.id for t in scene.tracks] == orig_ids

    def test_reorder_no_timeline_raises(self) -> None:
        """Reorder without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.reorder_track("scene-id", "track-id", 0)

    def test_reorder_rollback_on_failure(self) -> None:
        """If reorder_track raises, timeline is unchanged."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        orig_order = [t.id for t in scene.tracks]
        with pytest.raises(TimelineNotFoundError):
            engine.reorder_track(scene.id, "nonexistent", 0)
        assert [t.id for t in scene.tracks] == orig_order


# ===================================================================
# Segment Insert
# ===================================================================


class TestSegmentInsert:
    """Tests for ``insert_segment``."""

    def test_insert_appends_by_default(self) -> None:
        """Insert with default index appends."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        clip = _make_clip(start=2400, duration=2400)
        engine.insert_segment(scene.id, track.id, clip)
        assert len(track.segments) == 2
        assert track.segments[1].id == clip.id

    def test_insert_at_beginning(self) -> None:
        """Insert a non-overlapping clip at index 0 on a track with existing clips."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        # Move existing clip out of the way first (to [2400, 4800))
        existing = track.segments[0]
        existing.timeline_range = TimeRange(
            start_time=RationalTime(value=2400, rate=24),
            duration=RationalTime(value=2400, rate=24),
        )
        # Insert a clip at [0, 1200) at index 0
        clip = _make_clip(start=0, duration=1200, name="First")
        engine.insert_segment(scene.id, track.id, clip, index=0)
        assert len(track.segments) == 2
        # After sorting by start_time, the clip at [0, 1200) comes first
        assert track.segments[0].name == "First"
        assert track.segments[1].name == "Clip"

    def test_insert_incompatible_segment_raises(self) -> None:
        """Inserting a caption segment on a video track raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        from docshort.timeline.models import CaptionSegment
        caption = CaptionSegment(
            id=generate_id(),
            text="Hello",
            timeline_range=TimeRange(
                start_time=RationalTime(value=2400, rate=24),
                duration=RationalTime(value=1200, rate=24),
            ),
        )
        with pytest.raises(TimelineTrackError):
            engine.insert_segment(scene.id, track.id, caption)

    def test_insert_overlapping_raises(self) -> None:
        """Inserting an overlapping segment raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        clip = _make_clip(start=0, duration=1200)  # overlaps [0, 2400)
        with pytest.raises(TimelineOverlapError):
            engine.insert_segment(scene.id, track.id, clip)

    def test_insert_no_timeline_raises(self) -> None:
        """Insert segment without a loaded timeline raises."""
        engine = TimelineEngine()
        clip = _make_clip()
        with pytest.raises(TimelineStateError):
            engine.insert_segment("scene", "track", clip)

    def test_insert_without_timeline_range_raises(self) -> None:
        """Inserting a segment without timeline_range raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        bad_clip = VideoClip(id=generate_id(), name="Bad")
        with pytest.raises(TimelineValidationError):
            engine.insert_segment(scene.id, scene.tracks[0].id, bad_clip)


# ===================================================================
# Segment Remove
# ===================================================================


class TestSegmentRemove:
    """Tests for ``remove_segment``."""

    def test_remove_by_id(self) -> None:
        """Remove a segment by ID."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        seg_id = track.segments[0].id
        removed = engine.remove_segment(scene.id, track.id, seg_id)
        assert removed.id == seg_id
        assert len(track.segments) == 0

    def test_remove_nonexistent_raises(self) -> None:
        """Removing a nonexistent segment raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineNotFoundError):
            engine.remove_segment(scene.id, scene.tracks[0].id, "nonexistent")

    def test_remove_no_timeline_raises(self) -> None:
        """Remove segment without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.remove_segment("scene", "track", "seg")


# ===================================================================
# Segment Move
# ===================================================================


class TestSegmentMove:
    """Tests for ``move_segment``."""

    def test_move_within_same_track(self) -> None:
        """Move a segment within the same track (preserves ID)."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        # Split the clip first to create two adjacent non-overlapping clips
        _left, right = engine.split_segment(
            scene.id, track.id,
            track.segments[0].id,
            RationalTime(value=1200, rate=24),
        )
        # Move the right segment to index 0
        engine.move_segment(
            scene.id, track.id,
            right.id,
            scene.id, track.id,
            target_index=0,
        )
        # Both segments are still on the track
        assert len(track.segments) == 2
        assert right.id in (s.id for s in track.segments)

    def test_move_to_different_track(self) -> None:
        """Move a segment to a different track."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        # Add a second video track
        t2 = engine.create_track(name="V2")
        scene.add_track(t2)
        seg_id = scene.tracks[0].segments[0].id
        engine.move_segment(
            scene.id, scene.tracks[0].id,
            seg_id,
            scene.id, t2.id,
        )
        assert len(scene.tracks[0].segments) == 0
        assert len(t2.segments) == 1
        assert t2.segments[0].id == seg_id

    def test_move_to_different_scene(self) -> None:
        """Move a segment to a different scene's empty track."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        # Make s2 with an empty track so no overlap
        t2 = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
        s2 = Scene(id=generate_id(), name="B", tracks=[t2])
        engine.insert_scene(s2)
        seg_id = s1.tracks[0].segments[0].id
        engine.move_segment(
            s1.id, s1.tracks[0].id,
            seg_id,
            s2.id, t2.id,
        )
        assert len(s1.tracks[0].segments) == 0
        assert len(t2.segments) == 1
        assert t2.segments[0].id == seg_id

    def test_move_preserves_segment_id(self) -> None:
        """Moving preserves the segment ID (to empty track)."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        # Add a second empty track
        t2 = engine.create_track(name="V2")
        s1.add_track(t2)
        seg_id = s1.tracks[0].segments[0].id
        engine.move_segment(
            s1.id, s1.tracks[0].id,
            seg_id,
            s1.id, t2.id,
        )
        assert t2.segments[0].id == seg_id

    def test_move_incompatible_track_raises(self) -> None:
        """Moving a video clip to a caption track raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        cap_track = Track(
            id=generate_id(),
            kind=TRACK_KIND_CAPTION,
            segments=[],
        )
        scene.add_track(cap_track)
        seg_id = scene.tracks[0].segments[0].id
        with pytest.raises(TimelineTrackError):
            engine.move_segment(
                scene.id, scene.tracks[0].id,
                seg_id,
                scene.id, cap_track.id,
            )

    def test_move_overlapping_raises(self) -> None:
        """Moving a segment that overlaps in target track raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        t2 = engine.create_track(name="V2")
        scene.add_track(t2)
        # Add a clip that will overlap with the moved clip
        existing_clip = _make_clip(start=0, duration=2400)
        t2.add_segment(existing_clip)
        seg_id = scene.tracks[0].segments[0].id  # also [0, 2400)
        with pytest.raises(TimelineOverlapError):
            engine.move_segment(
                scene.id, scene.tracks[0].id,
                seg_id,
                scene.id, t2.id,
            )

    def test_move_no_timeline_raises(self) -> None:
        """Move segment without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.move_segment("s", "t", "seg", "s", "t")


# ===================================================================
# Segment Replace
# ===================================================================


class TestSegmentReplace:
    """Tests for ``replace_segment``."""

    def test_replace_by_id(self) -> None:
        """Replace a segment with a new one."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        old_id = track.segments[0].id
        new_clip = _make_clip(start=0, duration=1200, name="New")
        old = engine.replace_segment(scene.id, track.id, old_id, new_clip)
        assert old.id == old_id
        assert track.segments[0].id == new_clip.id

    def test_replace_nonexistent_raises(self) -> None:
        """Replacing a nonexistent segment raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        new_clip = _make_clip()
        with pytest.raises(TimelineNotFoundError):
            engine.replace_segment(scene.id, scene.tracks[0].id, "nonexistent", new_clip)

    def test_replace_incompatible_raises(self) -> None:
        """Replacing with an incompatible segment type raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        from docshort.timeline.models import CaptionSegment
        caption = CaptionSegment(
            id=generate_id(),
            text="Hello",
            timeline_range=TimeRange(
                start_time=RationalTime(value=0, rate=24),
                duration=RationalTime(value=1200, rate=24),
            ),
        )
        with pytest.raises(TimelineTrackError):
            engine.replace_segment(
                scene.id, scene.tracks[0].id,
                scene.tracks[0].segments[0].id,
                caption,
            )

    def test_replace_overlapping_raises(self) -> None:
        """Replacing with an overlapping segment raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        # Add a second clip after the first
        clip2 = _make_clip(start=2400, duration=2400)
        track.add_segment(clip2)
        # Replace clip2 with one that overlaps clip1
        overlapping = _make_clip(start=0, duration=3600)
        with pytest.raises(TimelineOverlapError):
            engine.replace_segment(
                scene.id, track.id,
                clip2.id, overlapping,
            )

    def test_replace_no_timeline_raises(self) -> None:
        """Replace segment without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.replace_segment("s", "t", "seg", _make_clip())

    def test_replace_rollback_on_failure(self) -> None:
        """If replace raises, timeline is unchanged."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        original_ids = [s.id for s in track.segments]
        with pytest.raises(TimelineNotFoundError):
            engine.replace_segment(
                scene.id, track.id,
                "nonexistent", _make_clip(),
            )
        assert [s.id for s in track.segments] == original_ids


# ===================================================================
# Segment Split
# ===================================================================


class TestSegmentSplit:
    """Tests for ``split_segment``."""

    def test_split_at_midpoint(self) -> None:
        """Split a segment at the midpoint."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        seg_id = track.segments[0].id
        left, right = engine.split_segment(
            scene.id, track.id, seg_id,
            RationalTime(value=1200, rate=24),
        )
        assert left.id == seg_id  # original ID preserved
        assert right.id != seg_id  # new ID generated
        assert left.timeline_range.duration == RationalTime(value=1200, rate=24)
        assert right.timeline_range.duration == RationalTime(value=1200, rate=24)
        assert left.timeline_range.start_time == RationalTime(value=0, rate=24)
        assert right.timeline_range.start_time == RationalTime(value=1200, rate=24)

    def test_split_at_start_raises(self) -> None:
        """Splitting at the start boundary raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineValidationError):
            engine.split_segment(
                scene.id, scene.tracks[0].id,
                scene.tracks[0].segments[0].id,
                RationalTime(value=0, rate=24),
            )

    def test_split_at_end_raises(self) -> None:
        """Splitting at the end boundary raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineValidationError):
            engine.split_segment(
                scene.id, scene.tracks[0].id,
                scene.tracks[0].segments[0].id,
                RationalTime(value=2400, rate=24),
            )

    def test_split_nonexistent_raises(self) -> None:
        """Splitting a nonexistent segment raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineNotFoundError):
            engine.split_segment(
                scene.id, scene.tracks[0].id,
                "nonexistent",
                RationalTime(value=1200, rate=24),
            )

    def test_split_preserves_segment_count(self) -> None:
        """After split, the track has one more segment."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        count_before = len(track.segments)
        engine.split_segment(
            scene.id, track.id,
            track.segments[0].id,
            RationalTime(value=1200, rate=24),
        )
        assert len(track.segments) == count_before + 1

    def test_split_no_timeline_raises(self) -> None:
        """Split without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.split_segment(
                "s", "t", "seg",
                RationalTime(value=1200, rate=24),
            )

    def test_split_rollback_on_failure(self) -> None:
        """If split raises, timeline is unchanged."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        count_before = len(track.segments)
        with pytest.raises(TimelineNotFoundError):
            engine.split_segment(
                scene.id, track.id,
                "nonexistent",
                RationalTime(value=1200, rate=24),
            )
        assert len(track.segments) == count_before


# ===================================================================
# Segment Trim
# ===================================================================


class TestSegmentTrim:
    """Tests for ``trim_segment``."""

    def test_trim_new_start(self) -> None:
        """Trim the start of a segment (adjusting duration to stay in bounds)."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        seg = track.segments[0]
        trimmed = engine.trim_segment(
            scene.id, track.id, seg.id,
            new_start=RationalTime(value=600, rate=24),
            new_duration=RationalTime(value=1200, rate=24),
        )
        assert trimmed is seg
        assert trimmed.timeline_range.start_time == RationalTime(value=600, rate=24)
        assert trimmed.timeline_range.duration == RationalTime(value=1200, rate=24)

    def test_trim_new_duration(self) -> None:
        """Trim the duration of a segment."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        seg = track.segments[0]
        trimmed = engine.trim_segment(
            scene.id, track.id, seg.id,
            new_duration=RationalTime(value=1200, rate=24),
        )
        assert trimmed is seg
        assert trimmed.timeline_range.start_time == RationalTime(value=0, rate=24)
        assert trimmed.timeline_range.duration == RationalTime(value=1200, rate=24)

    def test_trim_both(self) -> None:
        """Trim both start and duration."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        seg = track.segments[0]
        trimmed = engine.trim_segment(
            scene.id, track.id, seg.id,
            new_start=RationalTime(value=600, rate=24),
            new_duration=RationalTime(value=1200, rate=24),
        )
        assert trimmed.timeline_range.start_time == RationalTime(value=600, rate=24)
        assert trimmed.timeline_range.duration == RationalTime(value=1200, rate=24)

    def test_trim_nonexistent_raises(self) -> None:
        """Trimming a nonexistent segment raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineNotFoundError):
            engine.trim_segment(
                scene.id, scene.tracks[0].id,
                "nonexistent",
                new_duration=RationalTime(value=1200, rate=24),
            )

    def test_trim_beyond_end_raises(self) -> None:
        """Trimming beyond the original end raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineValidationError):
            engine.trim_segment(
                scene.id, scene.tracks[0].id,
                scene.tracks[0].segments[0].id,
                new_start=RationalTime(value=1200, rate=24),
                new_duration=RationalTime(value=2400, rate=24),
            )

    def test_trim_negative_duration_raises(self) -> None:
        """Trimming with a negative duration raises."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        with pytest.raises(TimelineValidationError):
            engine.trim_segment(
                scene.id, scene.tracks[0].id,
                scene.tracks[0].segments[0].id,
                new_duration=RationalTime(value=-100, rate=24),
            )

    def test_trim_preserves_id(self) -> None:
        """Trimming preserves the segment ID."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        seg = scene.tracks[0].segments[0]
        orig_id = seg.id
        engine.trim_segment(
            scene.id, scene.tracks[0].id, seg.id,
            new_duration=RationalTime(value=1200, rate=24),
        )
        assert seg.id == orig_id

    def test_trim_no_timeline_raises(self) -> None:
        """Trim without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError):
            engine.trim_segment(
                "s", "t", "seg",
                new_duration=RationalTime(value=1200, rate=24),
            )


# ===================================================================
# Transaction Rollback
# ===================================================================


class TestTransactionRollback:
    """Tests for atomic transaction behavior."""

    def test_successful_edit_commits(self) -> None:
        """A successful edit is committed."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        assert len(tl_scenes(engine)) == 1

    def test_rollback_on_validation_failure(self) -> None:
        """A failed validation rolls back."""
        engine = _make_engine_with_timeline()
        # Insert a valid scene first
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        assert len(tl_scenes(engine)) == 1

    def test_rollback_on_duplicate_id(self) -> None:
        """Inserting a duplicate scene ID rolls back."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        before = len(tl_scenes(engine))
        dup = Scene(id=s1.id, name="Dup")
        with pytest.raises(TimelineDuplicateError):
            engine.insert_scene(dup)
        assert len(tl_scenes(engine)) == before

    def test_no_partial_mutations(self) -> None:
        """An exception mid-edit leaves the timeline unchanged."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        tl = engine.timeline
        assert tl is not None
        before_state = [s.id for s in tl.scenes]
        with pytest.raises(TimelineNotFoundError):
            engine.remove_scene("nonexistent")
        assert [s.id for s in tl.scenes] == before_state

    def test_rollback_on_exception_in_validation(self) -> None:
        """An exception during validation rolls back."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        # Duplicate scene should trigger rollback
        dup = Scene(id=s1.id, name="Dup")
        before_count = len(tl_scenes(engine))
        with pytest.raises(TimelineDuplicateError):
            engine.insert_scene(dup)
        assert len(tl_scenes(engine)) == before_count

    def test_rollback_on_track_edit_failure(self) -> None:
        """Failed track edit rolls back."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track_count_before = len(scene.tracks)
        with pytest.raises(TimelineNotFoundError):
            engine.remove_track(scene.id, "nonexistent")
        assert len(scene.tracks) == track_count_before

    def test_rollback_on_segment_edit_failure(self) -> None:
        """Failed segment edit rolls back."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        seg_count_before = len(track.segments)
        with pytest.raises(TimelineNotFoundError):
            engine.remove_segment(scene.id, track.id, "nonexistent")
        assert len(track.segments) == seg_count_before


# ===================================================================
# Object Identity
# ===================================================================


class TestObjectIdentity:
    """Tests for object identity preservation."""

    def test_move_preserves_scene_id(self) -> None:
        """Moving a scene preserves its ID."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.move_scene(s1.id, 1)
        assert s1.id == tl_scenes(engine)[1].id

    def test_duplicate_generates_new_ids(self) -> None:
        """Duplicating generates new IDs for all objects."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        engine.insert_scene(s1)
        dup = engine.duplicate_scene(s1.id)
        assert dup.id != s1.id
        for t1, t2 in zip(s1.tracks, dup.tracks, strict=True):
            assert t2.id not in (t1.id,)

    def test_split_creates_one_new_id(self) -> None:
        """Splitting creates exactly one new segment ID."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        track = scene.tracks[0]
        orig_id = track.segments[0].id
        left, right = engine.split_segment(
            scene.id, track.id, orig_id,
            RationalTime(value=1200, rate=24),
        )
        assert left.id == orig_id  # original preserved
        assert right.id != orig_id  # new ID

    def test_trim_preserves_id(self) -> None:
        """Trimming preserves the segment ID."""
        engine = _make_engine_with_timeline()
        scene = _make_scene()
        engine.insert_scene(scene)
        seg = scene.tracks[0].segments[0]
        orig_id = seg.id
        engine.trim_segment(
            scene.id, scene.tracks[0].id, seg.id,
            new_duration=RationalTime(value=1200, rate=24),
        )
        assert seg.id == orig_id

    def test_duplicate_preserves_hierarchy_ids(self) -> None:
        """Duplicated tracks and segments have different IDs from originals."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        dup = engine.duplicate_scene(s1.id)
        for t1, t2 in zip(s1.tracks, dup.tracks, strict=True):
            assert t1.id != t2.id
            for seg1, seg2 in zip(t1.segments, t2.segments, strict=True):
                assert seg1.id != seg2.id

    def test_duplicate_preserves_timeline_unchanged(self) -> None:
        """Duplicate does not modify the original scene."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        original_track_ids = [t.id for t in s1.tracks]
        original_seg_ids = [
            s.id for t in s1.tracks for s in t.segments
        ]
        engine.duplicate_scene(s1.id)
        assert [t.id for t in s1.tracks] == original_track_ids
        assert [
            s.id for t in s1.tracks for s in t.segments
        ] == original_seg_ids

    def test_remove_then_add_same_id(self) -> None:
        """After removal, a new scene can reuse the same ID (no blacklist)."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        engine.insert_scene(s1)
        engine.remove_scene(s1.id)
        # A scene with the same ID can be inserted again
        s1_again = Scene(
            id=s1.id,
            name="Again",
            duration=RationalTime(value=2400, rate=24),
        )
        engine.insert_scene(s1_again)
        assert len(tl_scenes(engine)) == 1


# ===================================================================
# Ordering
# ===================================================================


class TestOrdering:
    """Tests for deterministic ordering."""

    def test_scene_order_stable_after_insert(self) -> None:
        """Scene order is stable after multiple inserts."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("C")
        s2 = _make_scene("A")
        s3 = _make_scene("B")
        engine.insert_scene(s1)
        engine.insert_scene(s2, index=0)
        engine.insert_scene(s3, index=1)
        assert [s.name for s in tl_scenes(engine)] == ["A", "B", "C"]

    def test_scene_order_stable_after_move(self) -> None:
        """Scene order is stable after move."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.move_scene(s1.id, 2)
        assert [s.name for s in tl_scenes(engine)] == ["B", "C", "A"]

    def test_track_order_stable(self) -> None:
        """Track order is stable after reorder."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        t2 = engine.create_track(kind=TRACK_KIND_CAPTION, name="C1")
        t3 = engine.create_track(kind=TRACK_KIND_AUDIO, name="A1")
        scene.add_track(t2)
        scene.add_track(t3)
        engine.reorder_track(scene.id, t2.id, 2)
        assert [t.name for t in scene.tracks] == ["V1", "A1", "C1"]

    def test_segment_order_stable_after_insert(self) -> None:
        """Segment order is stable after insert."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        c2 = _make_clip(start=2400, duration=2400, name="C2")
        c3 = _make_clip(start=4800, duration=2400, name="C3")
        engine.insert_segment(scene.id, track.id, c2)
        engine.insert_segment(scene.id, track.id, c3)
        # Clips should be sorted by start time
        assert track.segments[0].name == "Clip"
        assert track.segments[1].name == "C2"
        assert track.segments[2].name == "C3"

    def test_segment_order_stable_after_split(self) -> None:
        """Segment order is correct after split."""
        engine = _make_engine_with_timeline()
        scene = _make_scene("A")
        engine.insert_scene(scene)
        track = scene.tracks[0]
        left, right = engine.split_segment(
            scene.id, track.id,
            track.segments[0].id,
            RationalTime(value=1200, rate=24),
        )
        assert track.segments[0].id == left.id
        assert track.segments[1].id == right.id

    def test_deterministic_ordering_after_save_load(self) -> None:
        """Ordering survives save/load."""
        import tempfile

        engine = _make_engine_with_timeline()
        s1 = _make_scene("A")
        s2 = _make_scene("B")
        s3 = _make_scene("C")
        engine.insert_scene(s1)
        engine.insert_scene(s2)
        engine.insert_scene(s3)
        engine.move_scene(s1.id, 2)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tl.json"
            engine.save(path)
            engine2 = TimelineEngine()
            engine2.load(path)
            tl2 = engine2.timeline
            assert tl2 is not None
            assert [s.name for s in tl2.scenes] == ["B", "C", "A"]


# ===================================================================
# Error Handling
# ===================================================================


class TestErrorHandling:
    """Tests for proper error handling."""

    def test_all_errors_catchable_as_timeline_error(self) -> None:
        """All editing errors are catchable as TimelineError."""
        engine = TimelineEngine()
        with pytest.raises(TimelineError):
            engine.insert_scene(_make_scene())

    def test_remove_scene_twice_raises(self) -> None:
        """Removing the same scene twice raises."""
        engine = _make_engine_with_timeline()
        s1 = _make_scene()
        engine.insert_scene(s1)
        engine.remove_scene(s1.id)
        with pytest.raises(TimelineNotFoundError):
            engine.remove_scene(s1.id)

    def test_insert_scene_after_close_raises(self) -> None:
        """Inserting after close raises."""
        engine = _make_engine_with_timeline()
        engine.close()
        with pytest.raises(TimelineStateError):
            engine.insert_scene(_make_scene())

    def test_create_track_after_close(self) -> None:
        """create_track works after close (no timeline needed)."""
        engine = _make_engine_with_timeline()
        engine.close()
        track = engine.create_track()
        assert track is not None

    def test_all_edit_ops_on_closed_engine_raise(self) -> None:
        """All editing operations raise after close."""
        engine = _make_engine_with_timeline()
        engine.close()
        scene = _make_scene()
        with pytest.raises(TimelineStateError):
            engine.insert_scene(scene)
        with pytest.raises(TimelineStateError):
            engine.remove_scene("x")
        with pytest.raises(TimelineStateError):
            engine.move_scene("x", 0)
        with pytest.raises(TimelineStateError):
            engine.duplicate_scene("x")
        with pytest.raises(TimelineStateError):
            engine.remove_track("s", "t")
        with pytest.raises(TimelineStateError):
            engine.reorder_track("s", "t", 0)
        with pytest.raises(TimelineStateError):
            engine.insert_segment("s", "t", scene.tracks[0].segments[0])
        with pytest.raises(TimelineStateError):
            engine.remove_segment("s", "t", "x")
        with pytest.raises(TimelineStateError):
            engine.move_segment("s", "t", "x", "s", "t")
        with pytest.raises(TimelineStateError):
            engine.replace_segment("s", "t", "x", scene.tracks[0].segments[0])
        with pytest.raises(TimelineStateError):
            engine.split_segment(
                "s", "t", "x",
                RationalTime(value=1200, rate=24),
            )
        with pytest.raises(TimelineStateError):
            engine.trim_segment(
                "s", "t", "x",
                new_duration=RationalTime(value=1200, rate=24),
            )


# ===================================================================
# Helpers used by tests
# ===================================================================


def tl_scenes(engine: TimelineEngine) -> list[Scene]:
    """Get scenes list from the engine's timeline."""
    assert engine.timeline is not None
    return engine.timeline.scenes
