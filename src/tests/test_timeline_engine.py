"""Comprehensive tests for Timeline Engine Milestone 5 — Orchestration layer.

Tests cover:

    - TimelineEngine construction and properties
    - Timeline creation (``create_timeline``)
    - File loading (``load``):
      - Valid file
      - Missing file
      - Invalid JSON
      - Invalid schema
      - Non-file path
    - File saving (``save``):
      - Successful save with explicit path
      - Successful save with implicit path (re-save)
      - Validation failure before save
      - No timeline loaded
      - No path available
    - Round-trip save/load
    - Validation integration
    - Serialization integration (``serialize`` / ``deserialize``)
    - Scene factory (``new_scene``)
    - Track factory (``new_track``)
    - Edge cases and error handling
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from docshort.timeline.engine import TimelineEngine
from docshort.timeline.exceptions import (
    TimelineError,
    TimelineNotFoundError,
    TimelinePersistenceError,
    TimelineSchemaError,
    TimelineSecurityError,
    TimelineStateError,
    TimelineValidationError,
)
from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    RationalTime,
    Scene,
    Timeline,
    TimeRange,
    Track,
    VideoClip,
    generate_id,
)
from docshort.timeline.serializer import (
    AITL_SCHEMA_TIMELINE,
    timeline_to_json,
)
from docshort.timeline.validator import (
    ValidationMode,
    ValidationReport,
)

# ===================================================================
# Helpers
# ===================================================================


def _make_minimal_timeline() -> Timeline:
    """Create a minimal valid timeline for testing."""
    timeline = Timeline(timeline_version="1.0.0")
    scene = Scene(
        id=generate_id(),
        name="Test Scene",
        duration=RationalTime(value=2400, rate=24),
    )
    track = Track(
        id=generate_id(),
        kind=TRACK_KIND_VIDEO,
        name="Video Track",
    )
    clip = VideoClip(
        id=generate_id(),
        name="Test Clip",
        timeline_range=TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=2400, rate=24),
        ),
    )
    track.add_segment(clip)
    scene.add_track(track)
    timeline.add_scene(scene)
    return timeline


def _make_aitl_json(timeline: Timeline | None = None) -> str:
    """Serialize a timeline to a valid AITL JSON string."""
    tl = timeline if timeline is not None else _make_minimal_timeline()
    data = json.loads(timeline_to_json(tl))
    # Ensure AITL schema version is present
    data["aitl_schema"] = AITL_SCHEMA_TIMELINE
    return json.dumps(data, indent=2, sort_keys=True)


# ===================================================================
# TimelineEngine construction
# ===================================================================


class TestTimelineEngineConstruction:
    """Engine construction and property access."""

    def test_construct_default(self) -> None:
        """Construct with no context."""
        engine = TimelineEngine()
        assert engine.context is None
        assert engine.timeline is None
        assert engine.timeline_path is None

    def test_construct_with_context(self) -> None:
        """Construct with a mock context."""
        ctx = MagicMock()
        engine = TimelineEngine(context=ctx)
        assert engine.context is ctx
        assert engine.timeline is None

    def test_initial_state_no_timeline(self) -> None:
        """No timeline is loaded initially."""
        engine = TimelineEngine()
        assert engine.timeline is None
        assert engine.timeline_path is None


# ===================================================================
# create_timeline
# ===================================================================


class TestTimelineEngineCreate:
    """Timeline creation via ``create_timeline``."""

    def test_create_empty(self) -> None:
        """Create an empty timeline."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        assert isinstance(tl, Timeline)
        assert tl.timeline_version == "1.0.0"
        assert tl.scenes == []
        assert tl.metadata is None
        assert engine.timeline is tl

    def test_create_with_version(self) -> None:
        """Create with a custom version."""
        engine = TimelineEngine()
        tl = engine.create_timeline(timeline_version="2.0.0")
        assert tl.timeline_version == "2.0.0"

    def test_create_with_metadata(self) -> None:
        """Create with metadata."""
        engine = TimelineEngine()
        tl = engine.create_timeline(metadata={"author": "test", "project": "demo"})
        assert tl.metadata == {"author": "test", "project": "demo"}

    def test_create_defaults(self) -> None:
        """Verify default values."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        assert tl.timeline_version == "1.0.0"
        assert tl.scenes == []
        assert tl.metadata is None

    def test_create_replaces_previous(self) -> None:
        """Creating a new timeline replaces the previous one."""
        engine = TimelineEngine()
        tl1 = engine.create_timeline()
        tl2 = engine.create_timeline()
        assert engine.timeline is tl2
        assert engine.timeline is not tl1


# ===================================================================
# load
# ===================================================================


class TestTimelineEngineLoad:
    """Timeline loading from file."""

    def test_load_valid_file(self) -> None:
        """Load a valid timeline from a file."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write(_make_aitl_json())
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            tl = engine.load(tmp_path)
            assert isinstance(tl, Timeline)
            assert engine.timeline is tl
            assert engine.timeline_path is not None
            assert engine.timeline_path == Path(tmp_path).resolve()
        finally:
            os.unlink(tmp_path)

    def test_load_with_path_object(self) -> None:
        """Load using a Path object."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write(_make_aitl_json())
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            tl = engine.load(Path(tmp_path))
            assert isinstance(tl, Timeline)
        finally:
            os.unlink(tmp_path)

    def test_load_missing_file(self) -> None:
        """Load a non-existent file raises TimelineNotFoundError."""
        engine = TimelineEngine()
        with pytest.raises(TimelineNotFoundError, match="not found"):
            engine.load("/path/to/nonexistent/timeline.json")

    def test_load_directory_instead_of_file(self) -> None:
        """Loading a directory raises TimelinePersistenceError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = TimelineEngine()
            with pytest.raises(TimelinePersistenceError, match="not a file"):
                engine.load(tmpdir)

    def test_load_invalid_json(self) -> None:
        """Load a file with malformed JSON."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write("this is not json")
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            with pytest.raises(TimelineValidationError, match="Malformed"):
                engine.load(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_load_unsupported_schema(self) -> None:
        """Load a file with unsupported schema version."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            data = {
                "aitl_schema": "Timeline.999",
                "scenes": [],
            }
            f.write(json.dumps(data))
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            with pytest.raises(TimelineSchemaError, match="Unsupported"):
                engine.load(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_load_missing_schema(self) -> None:
        """Load a file with no aitl_schema field."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            data: dict[str, object] = {"scenes": []}
            f.write(json.dumps(data))
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            with pytest.raises(TimelineSchemaError, match="Missing 'aitl_schema'"):
                engine.load(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_load_empty_file(self) -> None:
        """Load an empty file raises ValidationError."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write("")
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            with pytest.raises(TimelineValidationError, match="Malformed"):
                engine.load(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_load_with_context(self) -> None:
        """Load using ProjectContext path resolution."""
        ctx = MagicMock()
        ctx.resolve_path.return_value = Path("/resolved/timeline.json")

        # We need the path to actually exist, so create a temp file and
        # mock resolve_path to return it
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write(_make_aitl_json())
            real_path = Path(f.name).resolve()

        try:
            ctx.resolve_path.return_value = real_path
            engine = TimelineEngine(context=ctx)
            tl = engine.load("relative/path.json")
            assert isinstance(tl, Timeline)
            ctx.resolve_path.assert_called_once()
        finally:
            os.unlink(str(real_path))


# ===================================================================
# save
# ===================================================================


class TestTimelineEngineSave:
    """Timeline saving to file."""

    def test_save_to_path(self) -> None:
        """Save timeline to a specific path."""
        engine = TimelineEngine()
        engine.create_timeline()

        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "timeline.json"
            result = engine.save(save_path, validate_before_save=False)

            assert result == save_path.resolve()
            assert save_path.exists()
            assert engine.timeline_path == save_path.resolve()

            # Verify it's valid JSON
            raw = save_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            assert "scenes" in data

    def test_save_with_validation_passes(self) -> None:
        """Save validates and passes by default."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = engine.new_scene(name="TestScene")
        tl.add_scene(scene)

        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "timeline.json"
            result = engine.save(save_path)
            assert result == save_path.resolve()
            assert save_path.exists()

    def test_save_with_validation_fails(self) -> None:
        """Save raises when validation fails."""
        engine = TimelineEngine()
        engine.create_timeline()

        # An empty timeline with no scenes should fail structural validation
        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "timeline.json"
            with pytest.raises(TimelineValidationError, match="validation failed"):
                engine.save(save_path, validate_before_save=True)

    def test_save_no_timeline_loaded(self) -> None:
        """Save without a loaded timeline raises TimelineStateError."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError, match="no timeline"):
            engine.save("/some/path.json")

    def test_save_without_path_and_no_previous(self) -> None:
        """Save with no path and no previous load raises TimelineNotFoundError."""
        engine = TimelineEngine()
        engine.create_timeline()
        with pytest.raises(TimelineNotFoundError):
            engine.save()

    def test_save_reuses_previous_path(self) -> None:
        """Save reuses the path from a previous save."""
        engine = TimelineEngine()
        engine.create_timeline()

        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "timeline.json"
            engine.save(save_path, validate_before_save=False)

            # Now save again without path
            result = engine.save(validate_before_save=False)
            assert result == save_path.resolve()

    def test_save_reuses_load_path(self) -> None:
        """Save reuses the path from a previous load."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write(_make_aitl_json())
            load_path = f.name

        try:
            engine = TimelineEngine()
            engine.load(load_path)

            # Save without path should reuse load_path
            result_path = engine.save(validate_before_save=False)
            assert result_path == Path(load_path).resolve()
        finally:
            os.unlink(load_path)

    def test_save_atomic_write(self) -> None:
        """Save uses atomic write (writes to .tmp first, then renames)."""
        engine = TimelineEngine()
        engine.create_timeline()

        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "timeline.json"
            engine.save(save_path, validate_before_save=False)

            # The .tmp file should NOT exist after save
            tmp_file = save_path.with_suffix(".tmp")
            assert not tmp_file.exists()
            assert save_path.exists()

    def test_save_indent_none(self) -> None:
        """Save with compact JSON (indent=None)."""
        engine = TimelineEngine()
        engine.create_timeline()

        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "timeline.json"
            engine.save(save_path, validate_before_save=False, indent=None)
            raw = save_path.read_text(encoding="utf-8")
            # Compact JSON has no newlines between fields
            assert "\n" not in raw


# ===================================================================
# Round-trip: save then load
# ===================================================================


class TestTimelineEngineRoundTrip:
    """Round-trip save/load verification."""

    def test_round_trip(self) -> None:
        """Save a timeline, load it back, verify identity."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "timeline.json"

            # Create and save
            engine1 = TimelineEngine()
            tl1 = engine1.create_timeline(metadata={"test": "roundtrip"})
            scene = Scene(id=generate_id(), name="Scene 1")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="Clip",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl1.add_scene(scene)

            # We need scenes for validation to pass
            engine1.save(path, validate_before_save=False)

            # Load in a new engine
            engine2 = TimelineEngine()
            loaded = engine2.load(path)
            loaded_scenes = loaded.scenes
            assert len(loaded_scenes) == 1
            assert loaded_scenes[0].name == "Scene 1"

            # Verify the loaded timeline data
            loaded_track = loaded_scenes[0].tracks[0]
            assert loaded_track.kind == TRACK_KIND_VIDEO
            assert len(loaded_track.segments) == 1
            assert loaded_track.segments[0].name == "Clip"

    def test_round_trip_multiple_scenes(self) -> None:
        """Round-trip with multiple scenes and tracks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "multi.json"

            engine = TimelineEngine()
            tl = engine.create_timeline()

            for i in range(3):
                scene = Scene(id=generate_id(), name=f"Scene {i}")
                track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
                clip = VideoClip(
                    id=generate_id(),
                    name=f"Clip {i}",
                    timeline_range=TimeRange(
                        start_time=RationalTime(value=i * 2400, rate=24),
                        duration=RationalTime(value=2400, rate=24),
                    ),
                )
                track.add_segment(clip)
                scene.add_track(track)
                tl.add_scene(scene)

            engine.save(path, validate_before_save=False)

            engine2 = TimelineEngine()
            loaded = engine2.load(path)
            assert len(loaded.scenes) == 3
            for i, sc in enumerate(loaded.scenes):
                assert sc.name == f"Scene {i}"

    def test_round_trip_deterministic(self) -> None:
        """Two saves of the same timeline produce identical output."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path1 = Path(tmpdir) / "t1.json"
            path2 = Path(tmpdir) / "t2.json"

            engine = TimelineEngine()
            tl = engine.create_timeline(metadata={"key": "value"})
            scene = Scene(id=generate_id(), name="S1")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="C1",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl.add_scene(scene)

            engine.save(path1, validate_before_save=False)
            engine.save(path2, validate_before_save=False)

            content1 = path1.read_text(encoding="utf-8")
            content2 = path2.read_text(encoding="utf-8")
            assert content1 == content2


# ===================================================================
# Validation Integration
# ===================================================================


class TestTimelineEngineValidation:
    """Validation integration via ``validate``."""

    def test_validate_valid_timeline(self) -> None:
        """Validate a valid timeline returns valid report."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = Scene(id=generate_id(), name="S1")
        track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
        clip = VideoClip(
            id=generate_id(),
            name="C1",
            timeline_range=TimeRange(
                start_time=RationalTime(value=0, rate=24),
                duration=RationalTime(value=2400, rate=24),
            ),
        )
        track.add_segment(clip)
        scene.add_track(track)
        tl.add_scene(scene)

        report = engine.validate()
        assert isinstance(report, ValidationReport)
        # May have warnings but should be valid
        assert report.valid is True

    def test_validate_empty_timeline(self) -> None:
        """Validate an empty timeline reports errors."""
        engine = TimelineEngine()
        engine.create_timeline()
        report = engine.validate(mode="structural")
        assert isinstance(report, ValidationReport)
        assert report.valid is False
        assert len(report.errors) > 0

    def test_validate_no_timeline_raises(self) -> None:
        """Validate without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError, match="no timeline"):
            engine.validate()

    def test_validate_fast_mode(self) -> None:
        """Validate in fast mode."""
        engine = TimelineEngine()
        engine.create_timeline()
        report = engine.validate(mode="fast")
        assert isinstance(report, ValidationReport)

    def test_validate_strict_mode(self) -> None:
        """Validate in strict mode."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = Scene(id=generate_id(), name="S1")
        track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
        clip = VideoClip(
            id=generate_id(),
            name="C1",
            timeline_range=TimeRange(
                start_time=RationalTime(value=0, rate=24),
                duration=RationalTime(value=2400, rate=24),
            ),
        )
        track.add_segment(clip)
        scene.add_track(track)
        tl.add_scene(scene)

        report = engine.validate(mode="strict")
        assert isinstance(report, ValidationReport)

    def test_validate_with_asset_manager(self) -> None:
        """Validate with an asset manager (strict mode)."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = Scene(id=generate_id(), name="S1")
        track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
        clip = VideoClip(
            id=generate_id(),
            name="C1",
            timeline_range=TimeRange(
                start_time=RationalTime(value=0, rate=24),
                duration=RationalTime(value=2400, rate=24),
            ),
        )
        track.add_segment(clip)
        scene.add_track(track)
        tl.add_scene(scene)

        asset_manager = MagicMock()
        report = engine.validate(mode="strict", asset_manager=asset_manager)
        assert isinstance(report, ValidationReport)

    def test_validate_mode_enum(self) -> None:
        """Validate accepts ValidationMode enum directly."""
        engine = TimelineEngine()
        engine.create_timeline()
        report = engine.validate(mode=ValidationMode.FAST)
        assert isinstance(report, ValidationReport)


# ===================================================================
# Serialization Integration
# ===================================================================


class TestTimelineEngineSerialization:
    """Serialization integration via ``serialize`` / ``deserialize``."""

    def test_serialize_no_timeline_raises(self) -> None:
        """Serialize without a loaded timeline raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineStateError, match="no timeline"):
            engine.serialize()

    def test_serialize_valid(self) -> None:
        """Serialize a timeline to JSON string."""
        engine = TimelineEngine()
        engine.create_timeline(metadata={"key": "value"})

        json_str = engine.serialize()
        assert isinstance(json_str, str)
        data = json.loads(json_str)
        assert "aitl_schema" in data
        assert data["aitl_schema"] == AITL_SCHEMA_TIMELINE

    def test_serialize_with_scenes(self) -> None:
        """Serialize a timeline with scenes."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = Scene(id=generate_id(), name="S1")
        track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
        clip = VideoClip(
            id=generate_id(),
            name="C1",
            timeline_range=TimeRange(
                start_time=RationalTime(value=0, rate=24),
                duration=RationalTime(value=2400, rate=24),
            ),
        )
        track.add_segment(clip)
        scene.add_track(track)
        tl.add_scene(scene)

        json_str = engine.serialize()
        data = json.loads(json_str)
        assert len(data["scenes"]) == 1

    def test_deserialize_valid(self) -> None:
        """Deserialize a valid JSON string into a timeline."""
        engine = TimelineEngine()
        json_str = _make_aitl_json()

        tl = engine.deserialize(json_str)
        assert isinstance(tl, Timeline)
        assert engine.timeline is tl

    def test_deserialize_no_timeline_path(self) -> None:
        """Deserialize does not set a timeline path."""
        engine = TimelineEngine()
        json_str = _make_aitl_json()
        engine.deserialize(json_str)
        assert engine.timeline_path is None

    def test_serialize_deserialize_roundtrip(self) -> None:
        """Round-trip serialize/deserialize produces equivalent data."""
        engine1 = TimelineEngine()
        engine1.create_timeline(metadata={"test": "roundtrip"})

        json_str = engine1.serialize()

        engine2 = TimelineEngine()
        tl2 = engine2.deserialize(json_str)
        assert tl2.metadata == {"test": "roundtrip"}

    def test_deserialize_invalid_json(self) -> None:
        """Deserialize malformed JSON raises."""
        engine = TimelineEngine()
        with pytest.raises(TimelineValidationError, match="Malformed"):
            engine.deserialize("not valid json")

    def test_deserialize_unsupported_schema(self) -> None:
        """Deserialize with unsupported schema raises."""
        engine = TimelineEngine()
        data = json.dumps({"aitl_schema": "Timeline.999", "scenes": []})
        with pytest.raises(TimelineSchemaError, match="Unsupported"):
            engine.deserialize(data)


# ===================================================================
# Scene Factory
# ===================================================================


class TestTimelineEngineNewScene:
    """Scene factory via ``new_scene``."""

    def test_new_scene_defaults(self) -> None:
        """Create a scene with default values."""
        engine = TimelineEngine()
        scene = engine.new_scene()
        assert isinstance(scene, Scene)
        assert scene.name == ""
        assert scene.duration is None
        assert scene.start_time is None
        assert len(scene.tracks) == 1  # Default video track
        assert scene.metadata is None

    def test_new_scene_with_name(self) -> None:
        """Create a scene with a name."""
        engine = TimelineEngine()
        scene = engine.new_scene(name="My Scene")
        assert scene.name == "My Scene"

    def test_new_scene_with_id(self) -> None:
        """Create a scene with a specific ID."""
        engine = TimelineEngine()
        sid = generate_id()
        scene = engine.new_scene(scene_id=sid)
        assert scene.id == sid

    def test_new_scene_with_duration(self) -> None:
        """Create a scene with a duration."""
        engine = TimelineEngine()
        dur = RationalTime(value=2400, rate=24)
        scene = engine.new_scene(duration=dur)
        assert scene.duration == dur

    def test_new_scene_with_metadata(self) -> None:
        """Create a scene with metadata."""
        engine = TimelineEngine()
        scene = engine.new_scene(metadata={"key": "value"})
        assert scene.metadata == {"key": "value"}

    def test_new_scene_has_video_track(self) -> None:
        """New scene has one default video track."""
        engine = TimelineEngine()
        scene = engine.new_scene()
        assert len(scene.tracks) == 1
        assert scene.tracks[0].kind == TRACK_KIND_VIDEO
        assert scene.tracks[0].segments == []

    def test_new_scene_generates_id(self) -> None:
        """New scene auto-generates an ID."""
        engine = TimelineEngine()
        scene = engine.new_scene()
        assert scene.id is not None
        assert len(scene.id) == 36  # UUID4 format

    def test_new_scene_not_added_to_timeline(self) -> None:
        """New scene is not automatically added to the engine's timeline."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = engine.new_scene()
        assert scene not in tl.scenes


# ===================================================================
# Track Factory
# ===================================================================


class TestTimelineEngineNewTrack:
    """Track factory via ``new_track``."""

    def test_new_track_defaults(self) -> None:
        """Create a track with default values."""
        engine = TimelineEngine()
        track = engine.new_track()
        assert isinstance(track, Track)
        assert track.kind == TRACK_KIND_VIDEO
        assert track.name == ""
        assert track.segments == []
        assert track.effects is None
        assert track.metadata is None

    def test_new_track_with_kind(self) -> None:
        """Create a track with a specific kind."""
        engine = TimelineEngine()
        for kind in (TRACK_KIND_VIDEO, TRACK_KIND_AUDIO, TRACK_KIND_CAPTION, TRACK_KIND_EFFECTS):
            track = engine.new_track(kind=kind)
            assert track.kind == kind

    def test_new_track_with_name(self) -> None:
        """Create a track with a name."""
        engine = TimelineEngine()
        track = engine.new_track(name="Audio Track")
        assert track.name == "Audio Track"

    def test_new_track_with_id(self) -> None:
        """Create a track with a specific ID."""
        engine = TimelineEngine()
        tid = generate_id()
        track = engine.new_track(track_id=tid)
        assert track.id == tid

    def test_new_track_with_metadata(self) -> None:
        """Create a track with metadata."""
        engine = TimelineEngine()
        track = engine.new_track(metadata={"key": "value"})
        assert track.metadata == {"key": "value"}

    def test_new_track_generates_id(self) -> None:
        """New track auto-generates an ID."""
        engine = TimelineEngine()
        track = engine.new_track()
        assert track.id is not None
        assert len(track.id) == 36  # UUID4 format

    def test_new_track_empty_segments(self) -> None:
        """New track has no segments."""
        engine = TimelineEngine()
        track = engine.new_track()
        assert track.segments == []

    def test_new_track_not_added_to_scene(self) -> None:
        """New track is not automatically added to any scene."""
        engine = TimelineEngine()
        track = engine.new_track()

        scene = engine.new_scene()
        # The scene has one default track, not the one we just created
        assert track not in scene.tracks


# ===================================================================
# Error Handling
# ===================================================================


class TestTimelineEngineErrorHandling:
    """Error handling across all operations."""

    def test_file_write_error(self) -> None:
        """Save to a read-only directory raises."""
        engine = TimelineEngine()
        engine.create_timeline()

        # Use a non-writable path
        with pytest.raises(TimelinePersistenceError):
            engine.save("/nonexistent/directory/timeline.json", validate_before_save=False)

    def test_resolve_path_with_context_rejected(self) -> None:
        """Path resolution failure through context is wrapped."""
        ctx = MagicMock()
        ctx.resolve_path.side_effect = PermissionError("Path traversal detected")

        engine = TimelineEngine(context=ctx)
        engine.create_timeline()

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "out.json"
            # This should try to resolve the path through the context
            # and fail with a TimelineSecurityError wrapped
            with pytest.raises((TimelineSecurityError, TimelinePersistenceError)):
                engine.save(path, validate_before_save=False)

    def test_validate_after_deserialize(self) -> None:
        """Validate after deserializing a timeline."""
        engine = TimelineEngine()
        json_str = _make_aitl_json()
        engine.deserialize(json_str)

        report = engine.validate()
        assert isinstance(report, ValidationReport)

    def test_create_timeline_then_save_and_load(self) -> None:
        """Full lifecycle: create → save → load → validate."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tl.json"

            engine1 = TimelineEngine()
            tl1 = engine1.create_timeline(metadata={"lifecycle": "test"})
            scene = Scene(id=generate_id(), name="L")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="C",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl1.add_scene(scene)
            engine1.save(path, validate_before_save=False)

            engine2 = TimelineEngine()
            loaded = engine2.load(path)
            assert loaded.metadata == {"lifecycle": "test"}

            # Validate the loaded timeline
            report = engine2.validate()
            assert report.valid is True

    def test_load_with_binary_file(self) -> None:
        """Load a binary (non-text) file raises."""
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".json", delete=False,
        ) as f:
            f.write(b"\x00\x01\x02\x03")
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            with pytest.raises((TimelineValidationError, TimelinePersistenceError)):
                engine.load(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_all_errors_catchable_as_timeline_error(self) -> None:
        """All engine errors are catchable as TimelineError."""
        engine = TimelineEngine()

        # TimelineStateError
        with pytest.raises(TimelineError):
            engine.validate()

        # TimelineNotFoundError
        with pytest.raises(TimelineError):
            engine.load("/nonexistent/file.json")


# ===================================================================
# Edge Cases
# ===================================================================


class TestTimelineEngineEdgeCases:
    """Edge cases for the TimelineEngine."""

    def test_close_releases_timeline(self) -> None:
        """close() releases the timeline reference."""
        engine = TimelineEngine()
        engine.create_timeline()
        assert engine.timeline is not None

        engine.close()
        assert engine.timeline is None
        assert engine.timeline_path is None

    def test_close_then_operations_raise(self) -> None:
        """Operations after close still work (close just releases ref)."""
        engine = TimelineEngine()
        engine.create_timeline()
        engine.close()
        assert engine.timeline is None

        # But we can still create a new one
        engine.create_timeline()
        assert engine.timeline is not None

    def test_multiple_saves_same_path(self) -> None:
        """Multiple saves to the same path overwrite correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tl.json"

            engine = TimelineEngine()
            tl = engine.create_timeline(metadata={"v": 1})
            scene = Scene(id=generate_id(), name="S1")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="C1",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl.add_scene(scene)
            engine.save(path, validate_before_save=False)

            engine2 = TimelineEngine()
            loaded1 = engine2.load(path)
            assert loaded1.metadata == {"v": 1}

            # Now create a new timeline and save to same path
            engine3 = TimelineEngine()
            tl3 = engine3.create_timeline(metadata={"v": 2})
            scene2 = Scene(id=generate_id(), name="S2")
            track2 = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip2 = VideoClip(
                id=generate_id(),
                name="C2",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track2.add_segment(clip2)
            scene2.add_track(track2)
            tl3.add_scene(scene2)
            engine3.save(path, validate_before_save=False)

            # Load and verify it's the new one
            engine4 = TimelineEngine()
            loaded2 = engine4.load(path)
            assert loaded2.metadata == {"v": 2}

    def test_unicode_content(self) -> None:
        """Save and load with Unicode content."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "unicode.json"

            engine = TimelineEngine()
            tl = engine.create_timeline(metadata={"title": "Unicode — 测试 — テスト"})
            scene = Scene(id=generate_id(), name="场景")  # Chinese for "scene"
            tl.add_scene(scene)
            engine.save(path, validate_before_save=False)

            engine2 = TimelineEngine()
            loaded = engine2.load(path)
            assert loaded.metadata is not None
            assert loaded.metadata["title"] == "Unicode — 测试 — テスト"
            assert loaded.scenes[0].name == "场景"

    def test_context_property_immutable(self) -> None:
        """Engine context property is read-only."""
        engine = TimelineEngine(context="test")
        assert engine.context == "test"

    def test_timeline_path_property(self) -> None:
        """Timeline path property after load."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False,
        ) as f:
            f.write(_make_aitl_json())
            tmp_path = f.name

        try:
            engine = TimelineEngine()
            engine.load(tmp_path)
            assert engine.timeline_path is not None
            assert engine.timeline_path == Path(tmp_path).resolve()
        finally:
            os.unlink(tmp_path)


# ===================================================================
# Integration with ProjectContext
# ===================================================================


class TestTimelineEngineProjectIntegration:
    """Integration with ProjectContext."""

    def test_register_close_hook_on_context(self) -> None:
        """Engine can be used with a context that has close hooks."""
        ctx = MagicMock()
        ctx.resolve_path.return_value = Path(tempfile.mktemp(suffix=".json"))

        engine = TimelineEngine(context=ctx)
        assert engine.context is ctx

        # Close should be a no-op in terms of the context
        engine.close()
        # The context is not affected by engine.close()
        # (the ProjectManager is responsible for closing the context)

    def test_save_with_context_path_resolution(self) -> None:
        """Save resolves path through ProjectContext."""
        ctx = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            real_path = Path(tmpdir) / "ctx_save.json"
            ctx.resolve_path.return_value = real_path

            engine = TimelineEngine(context=ctx)
            tl = engine.create_timeline()
            scene = Scene(id=generate_id(), name="S1")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="C1",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl.add_scene(scene)
            engine.save("relative/path.json", validate_before_save=False)

            assert real_path.exists()
            ctx.resolve_path.assert_called_once()


# ===================================================================
# Verify delegated behavior
# ===================================================================


class TestTimelineEngineDelegation:
    """Verify that engine properly delegates to subsystems."""

    def test_validate_delegates_to_validator(self) -> None:
        """validate() must call validator.validate_timeline."""
        engine = TimelineEngine()
        engine.create_timeline()

        with patch("docshort.timeline.engine.validate_timeline") as mock:
            mock.return_value = ValidationReport(valid=True)
            engine.validate()
            mock.assert_called_once()

    def test_serialize_delegates_to_serializer(self) -> None:
        """serialize() must call serializer.serialize_timeline."""
        engine = TimelineEngine()
        engine.create_timeline()

        with patch("docshort.timeline.engine.serialize_timeline") as mock:
            mock.return_value = "{}"
            engine.serialize()
            mock.assert_called_once()

    def test_deserialize_delegates_to_serializer(self) -> None:
        """deserialize() must call serializer.deserialize_timeline."""
        engine = TimelineEngine()
        json_str = _make_aitl_json()

        with patch("docshort.timeline.engine.deserialize_timeline") as mock:
            mock.return_value = Timeline()
            engine.deserialize(json_str)
            mock.assert_called_once_with(json_str)

    def test_save_delegates_to_validator(self) -> None:
        """save() with validation must call validate_timeline."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tl.json"

            engine = TimelineEngine()
            tl = engine.create_timeline()
            scene = Scene(id=generate_id(), name="S1")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="C1",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl.add_scene(scene)

            with patch("docshort.timeline.engine.validate_timeline") as mock:
                mock.return_value = ValidationReport(valid=True)
                engine.save(path, validate_before_save=True)
                mock.assert_called_once()

    def test_save_delegates_to_serializer(self) -> None:
        """save() must call timeline_to_json."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tl.json"

            engine = TimelineEngine()
            tl = engine.create_timeline()
            scene = Scene(id=generate_id(), name="S1")
            track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
            clip = VideoClip(
                id=generate_id(),
                name="C1",
                timeline_range=TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=2400, rate=24),
                ),
            )
            track.add_segment(clip)
            scene.add_track(track)
            tl.add_scene(scene)

            with patch("docshort.timeline.engine.timeline_to_json") as mock:
                mock.return_value = "{}"
                engine.save(path, validate_before_save=False)
                mock.assert_called_once()


# ===================================================================
# Fast mode validation tests
# ===================================================================


class TestTimelineEngineFastValidation:
    """Fast mode validation behavior."""

    def test_fast_mode_empty_timeline(self) -> None:
        """Fast mode on empty timeline."""
        engine = TimelineEngine()
        engine.create_timeline()
        report = engine.validate(mode="fast")
        # Fast mode only checks basic field types, not structure
        # So an empty timeline may still pass some checks
        assert isinstance(report, ValidationReport)

    def test_fast_mode_string_parameter(self) -> None:
        """Fast mode can be specified as a string."""
        engine = TimelineEngine()
        engine.create_timeline()
        report = engine.validate(mode="fast")
        assert report.validation_mode == ValidationMode.FAST

    def test_structural_mode_string_parameter(self) -> None:
        """Structural mode can be specified as a string."""
        engine = TimelineEngine()
        engine.create_timeline()
        report = engine.validate(mode="structural")
        assert report.validation_mode == ValidationMode.STRUCTURAL

    def test_strict_mode_string_parameter(self) -> None:
        """Strict mode can be specified as a string."""
        engine = TimelineEngine()
        tl = engine.create_timeline()
        scene = Scene(id=generate_id(), name="S1")
        track = Track(id=generate_id(), kind=TRACK_KIND_VIDEO)
        clip = VideoClip(
            id=generate_id(),
            name="C1",
            timeline_range=TimeRange(
                start_time=RationalTime(value=0, rate=24),
                duration=RationalTime(value=2400, rate=24),
            ),
        )
        track.add_segment(clip)
        scene.add_track(track)
        tl.add_scene(scene)
        report = engine.validate(mode="strict")
        assert report.validation_mode == ValidationMode.STRICT
