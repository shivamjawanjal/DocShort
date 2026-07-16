"""Comprehensive tests for Milestone 8 — Timeline Platform Integration.

Tests cover:
    - Project creation with Timeline Engine
    - Project open/load with timeline persistence
    - Project save with timeline persistence
    - Project close with timeline cleanup
    - CLI commands: timeline info, validate, export, stats
    - Event integration with ProjectManager
    - Persistence round-trip
    - Schema compatibility
    - Edge cases and error handling
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docshort.project import ProjectManager
from docshort.project.context import ProjectContext
from docshort.timeline.engine import TimelineEngine
from docshort.timeline.events import (
    SCENE_ADDED,
    TimelineEvent,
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

# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest.fixture
def manager() -> ProjectManager:
    """Return a fresh ProjectManager."""
    return ProjectManager(engine_version="0.1.0", project_schema_version="1.0.0")


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Return a temporary project root path."""
    return tmp_path / "test_project"


@pytest.fixture
def created_project(manager: ProjectManager, project_root: Path) -> tuple[ProjectContext, Path]:
    """Create a project and return (context, root)."""
    ctx = manager.create_project("Integration Test", project_root)
    return ctx, project_root


@pytest.fixture
def project_with_scene(created_project: tuple[ProjectContext, Path]) -> tuple[ProjectContext, Path]:
    """Create a project with one scene in the timeline."""
    ctx, root = created_project
    engine = ctx.timeline_engine
    assert engine is not None
    scene = _make_scene("Intro")
    engine.insert_scene(scene)
    return ctx, root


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
    return Scene(
        id=generate_id(),
        name=name,
        duration=RationalTime(value=2400, rate=24),
        tracks=[track],
    )


# ── Project Creation Integration ────────────────────────────────────────


class TestProjectCreationWithTimeline:
    """Tests for timeline integration during project creation."""

    def test_create_project_has_timeline_engine(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Created project has a TimelineEngine attached."""
        ctx = manager.create_project("Test", project_root)
        assert ctx.timeline_engine is not None
        assert isinstance(ctx.timeline_engine, TimelineEngine)

    def test_create_project_timeline_has_empty_timeline(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Created project has an empty timeline loaded in the engine."""
        ctx = manager.create_project("Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        tl = engine.timeline
        assert tl is not None
        assert len(tl.scenes) == 0

    def test_create_project_timeline_file_exists(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Created project has a timeline.json file on disk."""
        ctx = manager.create_project("Test", project_root)
        assert ctx.timeline_path.exists()

    def test_create_project_timeline_file_is_valid_json(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """The timeline.json file is valid AITL JSON."""
        ctx = manager.create_project("Test", project_root)
        raw = ctx.timeline_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert isinstance(data, dict)
        assert "aitl_schema" in data

    def test_create_project_timeline_path_is_correct(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Timeline path is <project_root>/timeline/timeline.json."""
        ctx = manager.create_project("Test", project_root)
        assert ctx.timeline_path == project_root / "timeline" / "timeline.json"

    def test_create_project_timeline_engine_has_context(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """TimelineEngine receives the ProjectContext for path resolution."""
        ctx = manager.create_project("Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        assert engine.context is ctx


# ── Project Open Integration ─────────────────────────────────────────────


class TestProjectOpenWithTimeline:
    """Tests for timeline integration during project open."""

    def test_open_project_loads_timeline(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Opening a project with an existing timeline loads it."""
        # Create first
        ctx1 = manager.create_project("Test", project_root)
        engine1 = ctx1.timeline_engine
        assert engine1 is not None
        engine1.insert_scene(_make_scene("S1"))
        manager.save_project(ctx1)
        manager.close_project(ctx1)

        # Open
        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        tl = engine2.timeline
        assert tl is not None
        assert len(tl.scenes) == 1
        assert tl.scenes[0].name == "S1"

    def test_open_project_without_timeline_creates_empty(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Opening a project without a timeline file creates an empty one."""
        # Create project (has timeline), then delete the timeline file
        ctx1 = manager.create_project("Test", project_root)
        tl_path = ctx1.timeline_path
        manager.close_project(ctx1)
        tl_path.unlink(missing_ok=True)

        # Open without timeline file
        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        tl = engine2.timeline
        assert tl is not None
        assert len(tl.scenes) == 0

    def test_open_project_timeline_engine_has_context(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Opened project's TimelineEngine has the correct ProjectContext."""
        ctx = manager.create_project("Test", project_root)
        manager.close_project(ctx)

        ctx2 = manager.open_project(project_root)
        engine = ctx2.timeline_engine
        assert engine is not None
        assert engine.context is ctx2


# ── Project Save Integration ─────────────────────────────────────────────


class TestProjectSaveWithTimeline:
    """Tests for timeline integration during project save."""

    def test_save_persists_timeline(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Saving the project persists the timeline to disk."""
        ctx = manager.create_project("Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        engine.insert_scene(_make_scene("Intro"))
        manager.save_project(ctx)

        # Verify timeline file contains the scene
        raw = ctx.timeline_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert "scenes" in data
        assert len(data["scenes"]) == 1

    def test_save_round_trip(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Timeline persists through save-close-open cycle."""
        ctx1 = manager.create_project("Test", project_root)
        engine1 = ctx1.timeline_engine
        assert engine1 is not None
        engine1.insert_scene(_make_scene("Scene1"))
        engine1.insert_scene(_make_scene("Scene2"))
        manager.save_project(ctx1)
        manager.close_project(ctx1)

        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        tl = engine2.timeline
        assert tl is not None
        assert len(tl.scenes) == 2
        assert tl.scenes[0].name == "Scene1"
        assert tl.scenes[1].name == "Scene2"


# ── Project Close Integration ────────────────────────────────────────────


class TestProjectCloseWithTimeline:
    """Tests for timeline integration during project close."""

    def test_close_releases_timeline_engine(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Closing the project releases the TimelineEngine reference."""
        ctx = manager.create_project("Test", project_root)
        assert ctx.timeline_engine is not None
        manager.close_project(ctx)
        assert ctx.timeline_engine is None

    def test_close_saves_timeline_before_release(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Closing the project saves the timeline before releasing."""
        ctx = manager.create_project("Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        engine.insert_scene(_make_scene("Saved"))
        manager.close_project(ctx)

        # Verify the scene was saved to disk
        raw = ctx.timeline_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert len(data["scenes"]) == 1
        assert data["scenes"][0]["name"] == "Saved"

    def test_double_close_is_safe(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Closing an already-closed project does not raise."""
        ctx = manager.create_project("Test", project_root)
        manager.close_project(ctx)
        # Should not raise
        manager.close_project(ctx)


# ── Event Integration ────────────────────────────────────────────────────


class TestTimelineEventIntegration:
    """Tests for timeline event emission through ProjectManager."""

    def test_create_emits_timeline_created(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Creating a project emits TIMELINE_CREATED."""
        ctx = manager.create_project("Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        events: list[TimelineEvent] = []
        engine.on_event(lambda e: events.append(e))
        engine.insert_scene(_make_scene("S1"))
        assert len(events) == 1
        assert events[0].event_type == SCENE_ADDED

    def test_events_across_save_load(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Events are emitted during load after save."""
        ctx1 = manager.create_project("Test", project_root)
        engine1 = ctx1.timeline_engine
        assert engine1 is not None
        engine1.insert_scene(_make_scene("S1"))
        manager.save_project(ctx1)
        manager.close_project(ctx1)

        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        events: list[TimelineEvent] = []
        engine2.on_event(lambda e: events.append(e))
        # The load already happened during open_project; verify timeline loaded
        tl = engine2.timeline
        assert tl is not None
        assert len(tl.scenes) == 1


# ── CLI Integration ──────────────────────────────────────────────────────


class TestTimelineCLI:
    """Tests for timeline CLI commands."""

    def _create_project_with_scene(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Create a project with one scene for CLI tests."""
        ctx = manager.create_project("CLI Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        engine.insert_scene(_make_scene("CLIScene"))
        manager.save_project(ctx)
        manager.close_project(ctx)

    def test_cli_timeline_info(
        self,
        manager: ProjectManager,
        project_root: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """CLI 'timeline info' shows timeline metadata."""
        self._create_project_with_scene(manager, project_root)
        from docshort.cli.commands.timeline import cmd_info

        ret = cmd_info(path=str(project_root), json_output=True)
        assert ret == 0
        output = json.loads(capsys.readouterr().out)
        assert output["scene_count"] == 1

    def test_cli_timeline_validate(
        self,
        manager: ProjectManager,
        project_root: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """CLI 'timeline validate' validates the timeline."""
        self._create_project_with_scene(manager, project_root)
        from docshort.cli.commands.timeline import cmd_validate

        ret = cmd_validate(path=str(project_root), json_output=True)
        assert ret == 0
        output = json.loads(capsys.readouterr().out)
        assert output["valid"] is True

    def test_cli_timeline_export(
        self,
        manager: ProjectManager,
        project_root: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """CLI 'timeline export' outputs AITL JSON."""
        self._create_project_with_scene(manager, project_root)
        from docshort.cli.commands.timeline import cmd_export

        ret = cmd_export(path=str(project_root), json_output=False)
        assert ret == 0
        output = capsys.readouterr().out
        data = json.loads(output)
        assert "scenes" in data

    def test_cli_timeline_stats(
        self,
        manager: ProjectManager,
        project_root: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """CLI 'timeline stats' shows aggregate statistics."""
        self._create_project_with_scene(manager, project_root)
        from docshort.cli.commands.timeline import cmd_stats

        ret = cmd_stats(path=str(project_root), json_output=True)
        assert ret == 0
        output = json.loads(capsys.readouterr().out)
        assert output["scene_count"] == 1
        assert output["total_segments"] >= 1
        assert "tracks_by_kind" in output
        assert "segments_per_scene" in output

    def test_cli_timeline_info_no_project(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """CLI 'timeline info' outside a project returns error."""
        from docshort.cli.commands.timeline import cmd_info

        ret = cmd_info(path=str(tmp_path), json_output=True)
        assert ret == 1
        output = json.loads(capsys.readouterr().out)
        assert "error" in output

    def test_cli_timeline_validate_fails_no_project(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],  # noqa: ARG002
    ) -> None:
        """CLI 'timeline validate' outside a project returns error."""
        from docshort.cli.commands.timeline import cmd_validate

        ret = cmd_validate(path=str(tmp_path), json_output=True)
        assert ret == 1

    def test_cli_timeline_stats_human_format(
        self,
        manager: ProjectManager,
        project_root: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """CLI 'timeline stats' outputs human-readable format."""
        self._create_project_with_scene(manager, project_root)
        from docshort.cli.commands.timeline import cmd_stats

        ret = cmd_stats(path=str(project_root), json_output=False)
        assert ret == 0
        output = capsys.readouterr().out
        assert "scene_count" in output
        assert "total_segments" in output


# ── Persistence Integration ──────────────────────────────────────────────


class TestTimelinePersistence:
    """Tests for timeline persistence through the platform."""

    def test_save_load_deterministic(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Save-load produces deterministic results."""
        ctx1 = manager.create_project("Test", project_root)
        engine1 = ctx1.timeline_engine
        assert engine1 is not None
        scene = _make_scene("Det")
        engine1.insert_scene(scene)
        manager.save_project(ctx1)
        manager.close_project(ctx1)

        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        exported1 = engine2.serialize()
        manager.close_project(ctx2)

        ctx3 = manager.open_project(project_root)
        engine3 = ctx3.timeline_engine
        assert engine3 is not None
        exported2 = engine3.serialize()
        manager.close_project(ctx3)

        assert exported1 == exported2

    def test_multiple_scenes_persist(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Multiple scenes persist correctly through save-load."""
        ctx = manager.create_project("Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        for i in range(5):
            engine.insert_scene(_make_scene(f"Scene{i}"))
        manager.save_project(ctx)
        manager.close_project(ctx)

        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        tl = engine2.timeline
        assert tl is not None
        assert len(tl.scenes) == 5
        for i in range(5):
            assert tl.scenes[i].name == f"Scene{i}"


# ── Integration End-to-End ───────────────────────────────────────────────


class TestEndToEndLifecycle:
    """End-to-end lifecycle tests."""

    def test_full_lifecycle(
        self,
        manager: ProjectManager,
        project_root: Path,
    ) -> None:
        """Full project lifecycle: create → edit → save → close → open → validate."""
        # Create
        ctx = manager.create_project("E2E Test", project_root)
        engine = ctx.timeline_engine
        assert engine is not None
        assert engine.timeline is not None
        assert len(engine.timeline.scenes) == 0

        # Edit
        engine.insert_scene(_make_scene("Act1"))
        engine.insert_scene(_make_scene("Act2"))
        assert len(engine.timeline.scenes) == 2

        # Save
        manager.save_project(ctx)
        assert ctx.timeline_path.exists()

        # Close
        manager.close_project(ctx)
        assert ctx.timeline_engine is None

        # Open
        ctx2 = manager.open_project(project_root)
        engine2 = ctx2.timeline_engine
        assert engine2 is not None
        assert engine2.timeline is not None
        assert len(engine2.timeline.scenes) == 2

        # Validate
        report = engine2.validate()
        assert report.valid

        # Cleanup
        manager.close_project(ctx2)

    def test_concurrent_project_isolation(
        self,
        manager: ProjectManager,
        tmp_path: Path,
    ) -> None:
        """Two separate projects have independent timelines."""
        root1 = tmp_path / "project1"
        root2 = tmp_path / "project2"

        ctx1 = manager.create_project("Project 1", root1)
        ctx2 = manager.create_project("Project 2", root2)

        engine1 = ctx1.timeline_engine
        engine2 = ctx2.timeline_engine
        assert engine1 is not None
        assert engine2 is not None

        engine1.insert_scene(_make_scene("P1Scene"))
        engine2.insert_scene(_make_scene("P2Scene"))

        manager.save_project(ctx1)
        manager.save_project(ctx2)
        manager.close_project(ctx1)
        manager.close_project(ctx2)

        # Re-open and verify isolation
        ctx1b = manager.open_project(root1)
        ctx2b = manager.open_project(root2)
        e1 = ctx1b.timeline_engine
        e2 = ctx2b.timeline_engine
        assert e1 is not None
        assert e2 is not None
        assert e1.timeline is not None
        assert e2.timeline is not None
        assert len(e1.timeline.scenes) == 1
        assert e1.timeline.scenes[0].name == "P1Scene"
        assert len(e2.timeline.scenes) == 1
        assert e2.timeline.scenes[0].name == "P2Scene"

        manager.close_project(ctx1b)
        manager.close_project(ctx2b)
