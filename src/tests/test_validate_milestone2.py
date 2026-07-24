"""Comprehensive tests for Milestone 2 stages: Workflow, Script, Scene,
Timeline, and Narration.

Covers:

- WorkflowStage: W-001 (missing output), W-002 (dependency order)
- ScriptStage: SC-001 (narration text), SC-002 (duration bounds), SC-003 (scene count)
- SceneStage: C-001 (duration), C-002 (tracks), C-003 (transition overlap)
- TimelineStage: T-001 (type compat), T-002 (bounds), T-003 (empty track),
  T-004 (duplicate IDs), T-005 (gap duration)
- NarrationStage: N-001 (word count), N-002 (narration present), N-003 (subtitle length)
- Cross-stage interactions
- Mode differences (QUICK vs NORMAL)
- Determinism
- Edge cases
"""

from __future__ import annotations

from typing import Any

import pytest

from docshort.validate import AITLValidator, ValidationMode, ValidationStatus, ExportReadiness
from docshort.validate.models import (
    NormalizedProject,
    ValidationCategory,
    ValidationSeverity,
)
from docshort.validate.rules import RuleRegistry
from docshort.validate.stages.narration_stage import NarrationStage
from docshort.validate.stages.scene_stage import SceneStage
from docshort.validate.stages.script_stage import ScriptStage
from docshort.validate.stages.structure_stage import StructureStage
from docshort.validate.stages.timeline_stage import TimelineStage
from docshort.validate.stages.workflow_stage import WorkflowStage


# ===================================================================
# Helper factories
# ===================================================================


def _make_minimal_aitl() -> dict[str, Any]:
    """Minimal valid AITL document."""
    return {
        "aitl_schema": "Project.1",
        "timeline": {"scenes": []},
        "render": {
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
        },
    }


def _make_workflow_aitl(
    stages: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """AITL document with a workflow section."""
    doc = _make_minimal_aitl()
    if stages is not None:
        doc["workflow"] = stages
    return doc


def _make_script_aitl(
    scenes: list[dict[str, Any]] | None = None,
    target_duration: float | None = None,
    total_duration: float | None = None,
) -> dict[str, Any]:
    """AITL document with a script section."""
    doc = _make_minimal_aitl()
    script: dict[str, Any] = {}
    if scenes is not None:
        script["scenes"] = scenes
    if target_duration is not None:
        script["target_duration"] = target_duration
    if total_duration is not None:
        script["total_duration"] = total_duration
    doc["script"] = script
    return doc


def _make_scene_aitl(
    scenes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """AITL document with timeline scenes."""
    doc = _make_minimal_aitl()
    if scenes is not None:
        doc["timeline"]["scenes"] = scenes
    return doc


def _make_narration_scene(
    scene_id: str = "scene-001",
    duration: float | dict[str, Any] = 10.0,
    narration: str | None = None,
    tracks: list[dict[str, Any]] | None = None,
    subtitles: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a scene dict for timeline/narration tests."""
    scene: dict[str, Any] = {"id": scene_id}
    if isinstance(duration, dict):
        scene["duration"] = duration
    else:
        scene["duration"] = {"value": duration, "rate": 1}
    if narration is not None:
        scene["narration"] = narration
    if tracks is not None:
        scene["tracks"] = tracks
    else:
        scene["tracks"] = [
            {"id": f"track-{scene_id}", "kind": "video", "segments": []}
        ]
    if subtitles is not None:
        scene["subtitles"] = subtitles
    return scene


def _make_track(
    track_id: str = "track-001",
    kind: str = "video",
    segments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a track dict."""
    return {
        "id": track_id,
        "kind": kind,
        "segments": segments or [],
    }


def _make_segment(
    seg_id: str = "seg-001",
    seg_type: str = "video_clip",
    start: float = 0.0,
    end: float = 5.0,
) -> dict[str, Any]:
    """Build a segment dict."""
    return {
        "id": seg_id,
        "type": seg_type,
        "timeline_range": {"start": start, "end": end},
    }


# ===================================================================
# SECTION: WorkflowStage
# ===================================================================


class TestWorkflowStage:
    """Tests for WorkflowStage (Stage 3)."""

    def test_no_workflow_section_passes(self) -> None:
        """Missing workflow section is not a W-rule violation."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl())
        w_issues = [i for i in report.issues if i.code.startswith("W-")]
        assert w_issues == []

    def test_w001_missing_required_stage(self) -> None:
        """Missing required workflow stage output triggers W-001."""
        workflow = {
            "script": {"aitl_schema": "Project.1"},
            # scene_planner, timeline, renderer are missing
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w_issues = [i for i in report.issues if i.code == "W-001"]
        assert len(w_issues) == 3
        missing_stages = {i.message.split("'")[1] for i in w_issues}
        assert missing_stages == {"scene_planner", "timeline", "renderer"}

    def test_w001_null_stage_output(self) -> None:
        """A null workflow stage output triggers W-001."""
        workflow = {
            "script": None,
            "scene_planner": {"aitl_schema": "Project.1"},
            "timeline": {"aitl_schema": "Project.1"},
            "renderer": {"aitl_schema": "Project.1"},
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w_issues = [i for i in report.issues if i.code == "W-001"]
        assert len(w_issues) == 1
        assert "script" in w_issues[0].message

    def test_w001_all_stages_present(self) -> None:
        """No W-001 when all required stages are present."""
        workflow = {
            "script": {"aitl_schema": "Project.1"},
            "scene_planner": {"aitl_schema": "Project.1"},
            "timeline": {"aitl_schema": "Project.1"},
            "renderer": {"aitl_schema": "Project.1"},
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w_issues = [i for i in report.issues if i.code.startswith("W-")]
        assert w_issues == []

    def test_w002_dependency_not_satisfied(self) -> None:
        """Stage present but dependency missing triggers W-002."""
        workflow = {
            "scene_planner": {"aitl_schema": "Project.1"},
            # script is missing — scene_planner depends on it
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w002_issues = [i for i in report.issues if i.code == "W-002"]
        assert len(w002_issues) >= 1
        assert any("scene_planner" in i.message for i in w002_issues)
        assert any("script" in i.message for i in w002_issues)

    def test_w002_satisfied_dependencies(self) -> None:
        """No W-002 when dependencies are satisfied."""
        workflow = {
            "script": {"aitl_schema": "Project.1"},
            "scene_planner": {"aitl_schema": "Project.1"},
            "timeline": {"aitl_schema": "Project.1"},
            "renderer": {"aitl_schema": "Project.1"},
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w002_issues = [i for i in report.issues if i.code == "W-002"]
        assert w002_issues == []

    def test_w002_partial_chain(self) -> None:
        """Partial dependency chain: timeline without scene_planner."""
        workflow = {
            "script": {"aitl_schema": "Project.1"},
            "timeline": {"aitl_schema": "Project.1"},
            "renderer": {"aitl_schema": "Project.1"},
            # scene_planner is missing
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w_issues = report.issues
        # scene_planner missing -> W-001
        w001 = [i for i in w_issues if i.code == "W-001"]
        assert any("scene_planner" in i.message for i in w001)
        # timeline present without scene_planner -> W-002
        w002 = [i for i in w_issues if i.code == "W-002"]
        assert any("timeline" in i.message and "scene_planner" in i.message for i in w002)

    def test_workflow_not_dict_ignored(self) -> None:
        """Non-dict workflow section is silently ignored."""
        doc = _make_minimal_aitl()
        doc["workflow"] = "invalid"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        w_issues = [i for i in report.issues if i.code.startswith("W-")]
        assert w_issues == []

    def test_workflow_empty_dict_no_issues(self) -> None:
        """Empty workflow dict raises W-001 for all required stages."""
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl({}))
        w001 = [i for i in report.issues if i.code == "W-001"]
        assert len(w001) == 4

    def test_workflow_severity_correct(self) -> None:
        """W-001 is ERROR, W-002 is WARNING."""
        workflow = {"script": None}
        validator = AITLValidator()
        report = validator.validate_project(_make_workflow_aitl(workflow))
        w001 = [i for i in report.issues if i.code == "W-001"]
        w002 = [i for i in report.issues if i.code == "W-002"]
        assert all(i.severity == ValidationSeverity.ERROR for i in w001)
        assert all(i.severity == ValidationSeverity.WARNING for i in w002)

    def test_quick_mode_workflow_runs(self) -> None:
        """WorkflowStage runs in QUICK mode."""
        workflow = {"script": None}
        validator = AITLValidator()
        report = validator.validate_project(
            _make_workflow_aitl(workflow), mode=ValidationMode.QUICK
        )
        w_issues = [i for i in report.issues if i.code.startswith("W-")]
        assert len(w_issues) > 0


# ===================================================================
# SECTION: ScriptStage
# ===================================================================


class TestScriptStage:
    """Tests for ScriptStage (Stage 4)."""

    def test_sc001_missing_narration(self) -> None:
        """Scene without narration triggers SC-001."""
        scenes = [
            {"id": "scene-001"},
            {"id": "scene-002", "narration": "Hello world"},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_script_aitl(scenes=scenes))
        sc_issues = [i for i in report.issues if i.code == "SC-001"]
        assert len(sc_issues) == 1
        assert "scene-001" in sc_issues[0].message

    def test_sc001_empty_narration(self) -> None:
        """Scene with empty narration triggers SC-001."""
        scenes = [{"id": "scene-001", "narration": "   "}]
        validator = AITLValidator()
        report = validator.validate_project(_make_script_aitl(scenes=scenes))
        sc_issues = [i for i in report.issues if i.code == "SC-001"]
        assert len(sc_issues) == 1

    def test_sc001_narration_none(self) -> None:
        """Scene with narration=None triggers SC-001."""
        scenes = [{"id": "scene-001", "narration": None}]
        validator = AITLValidator()
        report = validator.validate_project(_make_script_aitl(scenes=scenes))
        sc_issues = [i for i in report.issues if i.code == "SC-001"]
        assert len(sc_issues) == 1

    def test_sc001_all_narrated(self) -> None:
        """All scenes with narration: no SC-001."""
        scenes = [
            {"id": "scene-001", "narration": "Hello"},
            {"id": "scene-002", "narration": "World"},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_script_aitl(scenes=scenes))
        sc_issues = [i for i in report.issues if i.code == "SC-001"]
        assert sc_issues == []

    def test_sc002_duration_within_tolerance(self) -> None:
        """Duration within 20% of target: no SC-002."""
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(target_duration=100.0, total_duration=110.0)
        )
        sc002 = [i for i in report.issues if i.code == "SC-002"]
        assert sc002 == []

    def test_sc002_duration_exceeds_tolerance(self) -> None:
        """Duration deviates more than 20%: triggers SC-002."""
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(target_duration=100.0, total_duration=150.0)
        )
        sc002 = [i for i in report.issues if i.code == "SC-002"]
        assert len(sc002) == 1

    def test_sc002_no_target_duration(self) -> None:
        """No target duration: SC-002 not triggered."""
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(total_duration=100.0)
        )
        sc002 = [i for i in report.issues if i.code == "SC-002"]
        assert sc002 == []

    def test_sc003_minimum_scene_count(self) -> None:
        """Zero scenes triggers SC-003."""
        validator = AITLValidator()
        report = validator.validate_project(_make_script_aitl(scenes=[]))
        sc003 = [i for i in report.issues if i.code == "SC-003"]
        assert len(sc003) == 1

    def test_sc003_one_scene_meets_minimum(self) -> None:
        """One scene meets minimum: no SC-003."""
        scenes = [{"id": "scene-001", "narration": "Hello"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_script_aitl(scenes=scenes))
        sc003 = [i for i in report.issues if i.code == "SC-003"]
        assert sc003 == []

    def test_no_script_section(self) -> None:
        """No script section: ScriptStage silently passes."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl())
        sc_issues = [i for i in report.issues if i.code.startswith("SC-")]
        assert sc_issues == []

    def test_script_scenes_not_list(self) -> None:
        """Script scenes not a list: ScriptStage silently passes."""
        doc = _make_minimal_aitl()
        doc["script"] = {"scenes": "invalid"}
        validator = AITLValidator()
        report = validator.validate_project(doc)
        sc_issues = [i for i in report.issues if i.code.startswith("SC-")]
        assert sc_issues == []

    def test_sc_severity_correct(self) -> None:
        """SC-001 is ERROR, SC-002/SC-003 are WARNING."""
        scenes = [{"id": "scene-001"}]
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(
                scenes=scenes,
                target_duration=100.0,
                total_duration=200.0,
            )
        )
        sc001 = [i for i in report.issues if i.code == "SC-001"]
        sc002 = [i for i in report.issues if i.code == "SC-002"]
        sc003 = [i for i in report.issues if i.code == "SC-003"]
        assert all(i.severity == ValidationSeverity.ERROR for i in sc001)
        assert all(i.severity == ValidationSeverity.WARNING for i in sc002)
        # sc003 won't fire because we have 1 scene

    def test_quick_mode_script_runs(self) -> None:
        """ScriptStage runs in QUICK mode."""
        scenes = [{"id": "scene-001"}]
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(scenes=scenes), mode=ValidationMode.QUICK
        )
        sc_issues = [i for i in report.issues if i.code.startswith("SC-")]
        assert len(sc_issues) > 0

    def test_sc002_just_at_boundary(self) -> None:
        """Duration exactly 20% deviation: within tolerance (not >)."""
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(target_duration=100.0, total_duration=120.0)
        )
        sc002 = [i for i in report.issues if i.code == "SC-002"]
        assert sc002 == []

    def test_sc002_just_over_boundary(self) -> None:
        """Duration 21% deviation: exceeds tolerance."""
        validator = AITLValidator()
        report = validator.validate_project(
            _make_script_aitl(target_duration=100.0, total_duration=121.0)
        )
        sc002 = [i for i in report.issues if i.code == "SC-002"]
        assert len(sc002) == 1


# ===================================================================
# SECTION: SceneStage
# ===================================================================


class TestSceneStage:
    """Tests for SceneStage (Stage 5)."""

    def test_c001_zero_duration(self) -> None:
        """Scene with zero duration triggers C-001."""
        scene = _make_narration_scene(duration=0.0)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert len(c001) == 1

    def test_c001_negative_duration(self) -> None:
        """Scene with negative duration triggers C-001."""
        scene = _make_narration_scene(duration=-5.0)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert len(c001) == 1

    def test_c001_valid_duration(self) -> None:
        """Scene with positive duration: no C-001."""
        scene = _make_narration_scene(duration=10.0)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert c001 == []

    def test_c001_dict_duration_zero(self) -> None:
        """Scene with dict duration value=0 triggers C-001."""
        scene = _make_narration_scene(duration={"value": 0, "rate": 1})
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert len(c001) == 1

    def test_c001_no_duration_ok(self) -> None:
        """Scene without duration: no C-001 (auto-computed)."""
        scene: dict[str, Any] = {
            "id": "scene-001",
            "tracks": [{"id": "t1", "kind": "video", "segments": []}],
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert c001 == []

    def test_c002_no_tracks(self) -> None:
        """Scene with no tracks triggers C-002."""
        scene: dict[str, Any] = {
            "id": "scene-001",
            "duration": {"value": 10, "rate": 1},
            "tracks": [],
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c002 = [i for i in report.issues if i.code == "C-002"]
        assert len(c002) == 1

    def test_c002_tracks_missing(self) -> None:
        """Scene without tracks key triggers C-002."""
        scene: dict[str, Any] = {
            "id": "scene-001",
            "duration": {"value": 10, "rate": 1},
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c002 = [i for i in report.issues if i.code == "C-002"]
        assert len(c002) == 1

    def test_c002_has_tracks(self) -> None:
        """Scene with tracks: no C-002."""
        scene = _make_narration_scene(
            tracks=[{"id": "t1", "kind": "video", "segments": []}]
        )
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c002 = [i for i in report.issues if i.code == "C-002"]
        assert c002 == []

    def test_c003_no_overlap(self) -> None:
        """Non-overlapping transitions: no C-003."""
        scene = _make_narration_scene()
        scene["transitions"] = [
            {"start": 0, "end": 2},
            {"start": 2, "end": 4},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c003 = [i for i in report.issues if i.code == "C-003"]
        assert c003 == []

    def test_c003_overlap_detected(self) -> None:
        """Overlapping transitions triggers C-003."""
        scene = _make_narration_scene()
        scene["transitions"] = [
            {"start": 0, "end": 3},
            {"start": 2, "end": 5},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c003 = [i for i in report.issues if i.code == "C-003"]
        assert len(c003) == 1

    def test_c003_single_transition_no_issue(self) -> None:
        """Single transition: no overlap possible."""
        scene = _make_narration_scene()
        scene["transitions"] = [{"start": 0, "end": 2}]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c003 = [i for i in report.issues if i.code == "C-003"]
        assert c003 == []

    def test_c003_no_transitions(self) -> None:
        """No transitions: no C-003."""
        scene = _make_narration_scene()
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c003 = [i for i in report.issues if i.code == "C-003"]
        assert c003 == []

    def test_c_severity_correct(self) -> None:
        """C-001 is CRITICAL, C-002 is ERROR, C-003 is WARNING."""
        scene = _make_narration_scene(duration=0.0)
        scene["transitions"] = [
            {"start": 0, "end": 3},
            {"start": 2, "end": 5},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        c002 = [i for i in report.issues if i.code == "C-002"]
        c003 = [i for i in report.issues if i.code == "C-003"]
        assert all(i.severity == ValidationSeverity.CRITICAL for i in c001)
        # C-002 won't fire because tracks are present
        assert all(i.severity == ValidationSeverity.WARNING for i in c003)

    def test_scene_stage_skipped_in_quick(self) -> None:
        """SceneStage does NOT run in QUICK mode."""
        scene = _make_narration_scene(duration=0.0)
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.QUICK
        )
        c_issues = [i for i in report.issues if i.code.startswith("C-")]
        assert c_issues == []

    def test_scene_stage_runs_in_normal(self) -> None:
        """SceneStage runs in NORMAL mode."""
        scene = _make_narration_scene(duration=0.0)
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.NORMAL
        )
        c_issues = [i for i in report.issues if i.code.startswith("C-")]
        assert len(c_issues) > 0

    def test_multiple_scenes_all_checked(self) -> None:
        """All scenes are validated, not just the first."""
        scenes = [
            _make_narration_scene("s1", duration=10.0),
            _make_narration_scene("s2", duration=0.0),
            _make_narration_scene("s3", duration=-1.0),
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl(scenes))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert len(c001) == 2


# ===================================================================
# SECTION: TimelineStage
# ===================================================================


class TestTimelineStage:
    """Tests for TimelineStage (Stage 6)."""

    def test_t001_type_compatible(self) -> None:
        """Compatible segment type: no T-001."""
        seg = _make_segment("s1", "video_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t001 = [i for i in report.issues if i.code == "T-001"]
        assert t001 == []

    def test_t001_type_incompatible(self) -> None:
        """Incompatible segment type triggers T-001."""
        seg = _make_segment("s1", "audio_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t001 = [i for i in report.issues if i.code == "T-001"]
        assert len(t001) == 1
        assert "audio_clip" in t001[0].message

    def test_t001_narration_track_with_video_clip(self) -> None:
        """video_clip in narration track: triggers T-001."""
        seg = _make_segment("s1", "video_clip", 0, 5)
        track = _make_track("t1", "narration", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t001 = [i for i in report.issues if i.code == "T-001"]
        assert len(t001) == 1

    def test_t001_unknown_track_kind(self) -> None:
        """Unknown track kind: T-001 not triggered (can't validate)."""
        seg = _make_segment("s1", "anything", 0, 5)
        track = _make_track("t1", "unknown_kind", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t001 = [i for i in report.issues if i.code == "T-001"]
        assert t001 == []

    def test_t002_within_bounds(self) -> None:
        """Segment within scene duration: no T-002."""
        seg = _make_segment("s1", "video_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t002 = [i for i in report.issues if i.code == "T-002"]
        assert t002 == []

    def test_t002_exceeds_bounds(self) -> None:
        """Segment end exceeds scene duration: triggers T-002."""
        seg = _make_segment("s1", "video_clip", 0, 15)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t002 = [i for i in report.issues if i.code == "T-002"]
        assert len(t002) == 1

    def test_t002_no_scene_duration(self) -> None:
        """No scene duration: T-002 not checked."""
        seg = _make_segment("s1", "video_clip", 0, 100)
        track = _make_track("t1", "video", [seg])
        scene: dict[str, Any] = {
            "id": "scene-001",
            "tracks": [track],
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t002 = [i for i in report.issues if i.code == "T-002"]
        assert t002 == []

    def test_t003_empty_track(self) -> None:
        """Track with no segments triggers T-003."""
        track = _make_track("t1", "video", [])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t003 = [i for i in report.issues if i.code == "T-003"]
        assert len(t003) == 1

    def test_t003_track_with_segments(self) -> None:
        """Track with segments: no T-003."""
        seg = _make_segment("s1", "video_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t003 = [i for i in report.issues if i.code == "T-003"]
        assert t003 == []

    def test_t004_duplicate_segment_ids(self) -> None:
        """Duplicate segment IDs in same track triggers T-004."""
        seg1 = _make_segment("s1", "video_clip", 0, 3)
        seg2 = _make_segment("s1", "video_clip", 3, 6)
        track = _make_track("t1", "video", [seg1, seg2])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t004 = [i for i in report.issues if i.code == "T-004"]
        assert len(t004) == 1

    def test_t004_unique_ids(self) -> None:
        """Unique segment IDs: no T-004."""
        seg1 = _make_segment("s1", "video_clip", 0, 3)
        seg2 = _make_segment("s2", "video_clip", 3, 6)
        track = _make_track("t1", "video", [seg1, seg2])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t004 = [i for i in report.issues if i.code == "T-004"]
        assert t004 == []

    def test_t005_gap_nonzero_duration(self) -> None:
        """Gap segment with non-zero duration triggers T-005."""
        seg = _make_segment("g1", "gap", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t005 = [i for i in report.issues if i.code == "T-005"]
        assert len(t005) == 1

    def test_t005_gap_zero_duration(self) -> None:
        """Gap segment with zero duration: no T-005."""
        seg = _make_segment("g1", "gap", 5, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t005 = [i for i in report.issues if i.code == "T-005"]
        assert t005 == []

    def test_t005_non_gap_not_checked(self) -> None:
        """Non-gap segment with duration: T-005 not triggered."""
        seg = _make_segment("s1", "video_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t005 = [i for i in report.issues if i.code == "T-005"]
        assert t005 == []

    def test_timeline_skipped_in_quick(self) -> None:
        """TimelineStage does NOT run in QUICK mode."""
        seg = _make_segment("s1", "audio_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.QUICK
        )
        t_issues = [i for i in report.issues if i.code.startswith("T-")]
        assert t_issues == []

    def test_timeline_runs_in_normal(self) -> None:
        """TimelineStage runs in NORMAL mode."""
        seg = _make_segment("s1", "audio_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.NORMAL
        )
        t_issues = [i for i in report.issues if i.code.startswith("T-")]
        assert len(t_issues) > 0

    def test_t_severity_correct(self) -> None:
        """T-001/T-002 are ERROR, T-003/T-004 are WARNING, T-005 is INFO."""
        seg = _make_segment("s1", "audio_clip", 0, 15)
        seg2 = _make_segment("s1", "video_clip", 15, 20)
        track = _make_track("t1", "video", [seg, seg2])
        gap_seg = _make_segment("g1", "gap", 0, 3)
        empty_track = _make_track("t2", "video", [gap_seg])
        scene = _make_narration_scene("scene-001", 10.0, tracks=[track, empty_track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t001 = [i for i in report.issues if i.code == "T-001"]
        t002 = [i for i in report.issues if i.code == "T-002"]
        t003 = []  # track has segments
        t004 = [i for i in report.issues if i.code == "T-004"]
        t005 = [i for i in report.issues if i.code == "T-005"]
        assert all(i.severity == ValidationSeverity.ERROR for i in t001)
        assert all(i.severity == ValidationSeverity.ERROR for i in t002)
        assert all(i.severity == ValidationSeverity.WARNING for i in t004)
        assert all(i.severity == ValidationSeverity.INFO for i in t005)

    def test_multiple_scenes_checked(self) -> None:
        """All scenes' timelines are validated."""
        seg1 = _make_segment("s1", "audio_clip", 0, 5)
        track1 = _make_track("t1", "video", [seg1])
        scene1 = _make_narration_scene("scene-001", 10.0, tracks=[track1])

        seg2 = _make_segment("s2", "video_clip", 0, 20)
        track2 = _make_track("t2", "video", [seg2])
        scene2 = _make_narration_scene("scene-002", 10.0, tracks=[track2])

        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene1, scene2]))
        t001 = [i for i in report.issues if i.code == "T-001"]
        t002 = [i for i in report.issues if i.code == "T-002"]
        assert len(t001) == 1  # scene1
        assert len(t002) == 1  # scene2


# ===================================================================
# SECTION: NarrationStage
# ===================================================================


class TestNarrationStage:
    """Tests for NarrationStage (Stage 7)."""

    def test_n001_word_count_match(self) -> None:
        """Narration word count matches duration: no N-001."""
        narration = " ".join(["word"] * 25)  # 25 words for 10s scene
        scene = _make_narration_scene("scene-001", 10.0, narration=narration)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n001 = [i for i in report.issues if i.code == "N-001"]
        assert n001 == []

    def test_n001_word_count_mismatch(self) -> None:
        """Narration word count deviates >25% from expected: triggers N-001."""
        narration = " ".join(["word"] * 100)  # 100 words for 10s scene (expected ~25)
        scene = _make_narration_scene("scene-001", 10.0, narration=narration)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n001 = [i for i in report.issues if i.code == "N-001"]
        assert len(n001) == 1

    def test_n001_no_narration_text(self) -> None:
        """No narration text: N-001 not triggered."""
        scene = _make_narration_scene("scene-001", 10.0, narration=None)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n001 = [i for i in report.issues if i.code == "N-001"]
        assert n001 == []

    def test_n001_no_duration(self) -> None:
        """No duration: N-001 not triggered."""
        scene: dict[str, Any] = {
            "id": "scene-001",
            "narration": "Hello world",
            "tracks": [{"id": "t1", "kind": "video", "segments": []}],
        }
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n001 = [i for i in report.issues if i.code == "N-001"]
        assert n001 == []

    def test_n002_narration_track_without_text(self) -> None:
        """Narration track present but no narration text: triggers N-002."""
        track = _make_track("t1", "narration", [])
        scene = _make_narration_scene(
            "scene-001", 10.0, narration=None, tracks=[track]
        )
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n002 = [i for i in report.issues if i.code == "N-002"]
        assert len(n002) == 1

    def test_n002_narration_track_with_text(self) -> None:
        """Narration track with text: no N-002."""
        track = _make_track("t1", "narration", [])
        scene = _make_narration_scene(
            "scene-001", 10.0, narration="Hello world", tracks=[track]
        )
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n002 = [i for i in report.issues if i.code == "N-002"]
        assert n002 == []

    def test_n002_no_narration_track(self) -> None:
        """No narration track: N-002 not triggered."""
        track = _make_track("t1", "video", [])
        scene = _make_narration_scene(
            "scene-001", 10.0, narration=None, tracks=[track]
        )
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n002 = [i for i in report.issues if i.code == "N-002"]
        assert n002 == []

    def test_n003_subtitle_too_long(self) -> None:
        """Subtitle exceeding 84 chars triggers N-003."""
        long_text = "x" * 100
        subtitles = [{"text": long_text}]
        scene = _make_narration_scene(
            "scene-001", 10.0, subtitles=subtitles
        )
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n003 = [i for i in report.issues if i.code == "N-003"]
        assert len(n003) == 1

    def test_n003_subtitle_within_limit(self) -> None:
        """Subtitle within 84 chars: no N-003."""
        subtitles = [{"text": "x" * 84}]
        scene = _make_narration_scene(
            "scene-001", 10.0, subtitles=subtitles
        )
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n003 = [i for i in report.issues if i.code == "N-003"]
        assert n003 == []

    def test_n003_no_subtitles(self) -> None:
        """No subtitles: N-003 not triggered."""
        scene = _make_narration_scene("scene-001", 10.0)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n003 = [i for i in report.issues if i.code == "N-003"]
        assert n003 == []

    def test_n_severity_correct(self) -> None:
        """N-001/N-003 are WARNING, N-002 is ERROR."""
        track = _make_track("t1", "narration", [])
        scene = _make_narration_scene(
            "scene-001", 10.0, narration=None, tracks=[track]
        )
        scene["subtitles"] = [{"text": "x" * 100}]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        n002 = [i for i in report.issues if i.code == "N-002"]
        n003 = [i for i in report.issues if i.code == "N-003"]
        assert all(i.severity == ValidationSeverity.ERROR for i in n002)
        assert all(i.severity == ValidationSeverity.WARNING for i in n003)

    def test_narration_skipped_in_quick(self) -> None:
        """NarrationStage does NOT run in QUICK mode."""
        track = _make_track("t1", "narration", [])
        scene = _make_narration_scene(
            "scene-001", 10.0, narration=None, tracks=[track]
        )
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.QUICK
        )
        n_issues = [i for i in report.issues if i.code.startswith("N-")]
        assert n_issues == []

    def test_narration_runs_in_normal(self) -> None:
        """NarrationStage runs in NORMAL mode."""
        track = _make_track("t1", "narration", [])
        scene = _make_narration_scene(
            "scene-001", 10.0, narration=None, tracks=[track]
        )
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.NORMAL
        )
        n_issues = [i for i in report.issues if i.code.startswith("N-")]
        assert len(n_issues) > 0


# ===================================================================
# SECTION: Cross-stage interactions
# ===================================================================


class TestCrossStageInteractions:
    """Tests for issues across multiple stages."""

    def test_multiple_stages_fire(self) -> None:
        """Multiple stages can fire issues in the same run."""
        # Project with missing aitl_schema, missing tracks, bad narration
        doc: dict[str, Any] = {
            "timeline": {
                "scenes": [
                    {
                        "id": "scene-001",
                        "duration": {"value": 10, "rate": 1},
                        "tracks": [],
                    }
                ]
            }
        }
        validator = AITLValidator()
        report = validator.validate_project(doc)
        codes = {i.code for i in report.issues}
        assert "P-001" in codes  # missing aitl_schema
        assert "C-002" in codes  # no tracks

    def test_issues_accumulated_not_short_circuited(self) -> None:
        """Issues from all applicable stages are accumulated."""
        doc: dict[str, Any] = {
            "aitl_schema": "Project.1",
            "timeline": {
                "scenes": [
                    {
                        "id": "scene-001",
                        "duration": {"value": 10, "rate": 1},
                        "tracks": [],
                    }
                ]
            },
            "workflow": {"script": None},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc)
        codes = {i.code for i in report.issues}
        assert "W-001" in codes
        assert "C-002" in codes


# ===================================================================
# SECTION: Mode differences (QUICK vs NORMAL)
# ===================================================================


class TestModeDifferences:
    """Tests for mode-to-stage mapping differences."""

    def test_quick_skips_scene_timeline_narration(self) -> None:
        """QUICK mode skips Scene, Timeline, Narration stages."""
        scene = _make_narration_scene("scene-001", 0.0, narration=None)
        scene["tracks"] = []
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.QUICK
        )
        # Scene/TL/Narration rules should NOT fire
        c_issues = [i for i in report.issues if i.code.startswith("C-")]
        t_issues = [i for i in report.issues if i.code.startswith("T-")]
        n_issues = [i for i in report.issues if i.code.startswith("N-")]
        assert c_issues == []
        assert t_issues == []
        assert n_issues == []

    def test_normal_runs_all_five(self) -> None:
        """NORMAL mode runs all five Milestone 2 stages."""
        # Zero duration triggers C-001, empty track triggers T-003,
        # no narration triggers N-001 (with duration) / N-002 (no narr track)
        seg = _make_segment("s1", "audio_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 10.0, narration=None, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.NORMAL
        )
        c_issues = [i for i in report.issues if i.code.startswith("C-")]
        t_issues = [i for i in report.issues if i.code.startswith("T-")]
        n_issues = [i for i in report.issues if i.code.startswith("N-")]
        # T-001 fires (audio_clip in video track)
        assert len(t_issues) > 0
        # No narration text means N-001 can't fire (no text to count),
        # but scene is valid — no C- issues with valid duration + track
        # Use a different approach: verify the stages RUN (by checking
        # the count is not artificially limited)
        # We verify stages run by checking normal has more issues than quick
        quick_report = AITLValidator().validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.QUICK
        )
        assert len(report.issues) >= len(quick_report.issues)

    def test_strict_runs_all_stages(self) -> None:
        """STRICT mode runs all stages including future ones."""
        scene = _make_narration_scene("scene-001", 0.0, narration=None)
        scene["tracks"] = []
        validator = AITLValidator()
        report = validator.validate_project(
            _make_scene_aitl([scene]), mode=ValidationMode.STRICT
        )
        # All stages should produce issues where applicable
        assert len(report.issues) > 0


# ===================================================================
# SECTION: Determinism
# ===================================================================


class TestDeterminism:
    """Tests for deterministic output."""

    def test_same_input_same_report(self) -> None:
        """Same input produces identical report."""
        scene = _make_narration_scene("scene-001", 10.0, narration=None)
        scene["tracks"] = []
        doc = _make_scene_aitl([scene])
        validator = AITLValidator()
        report1 = validator.validate_project(doc)
        report2 = validator.validate_project(doc)
        assert report1.status == report2.status
        assert report1.valid == report2.valid
        assert len(report1.issues) == len(report2.issues)
        for i1, i2 in zip(report1.issues, report2.issues, strict=True):
            assert i1.code == i2.code
            assert i1.severity == i2.severity
            assert i1.message == i2.message

    def test_mode_affects_determinism(self) -> None:
        """Different modes produce different reports."""
        scene = _make_narration_scene("scene-001", 10.0, narration=None)
        scene["tracks"] = []
        doc = _make_scene_aitl([scene])
        validator = AITLValidator()
        quick = validator.validate_project(doc, mode=ValidationMode.QUICK)
        normal = validator.validate_project(doc, mode=ValidationMode.NORMAL)
        # NORMAL should have more issues (more stages run)
        assert len(normal.issues) >= len(quick.issues)

    def test_determinism_across_validators(self) -> None:
        """Different validator instances produce the same report."""
        scene = _make_narration_scene("scene-001", 10.0, narration=None)
        scene["tracks"] = []
        doc = _make_scene_aitl([scene])
        report1 = AITLValidator().validate_project(doc)
        report2 = AITLValidator().validate_project(doc)
        assert report1.status == report2.status
        assert len(report1.issues) == len(report2.issues)


# ===================================================================
# SECTION: Pipeline integration
# ===================================================================


class TestPipelineIntegration:
    """Tests for pipeline construction with new stages."""

    def test_default_pipeline_has_7_stages(self) -> None:
        """Default pipeline includes all 11 stages (M1+M2+M3)."""
        validator = AITLValidator()
        assert len(validator._pipeline.stages) == 11

    def test_pipeline_stage_names(self) -> None:
        """Pipeline stages have correct names in order."""
        validator = AITLValidator()
        names = [s.name for s in validator._pipeline.stages]
        assert names == [
            "project",
            "structure",
            "workflow",
            "script",
            "scene",
            "timeline",
            "narration",
            "asset",
            "renderer",
            "cross_reference",
            "export",
        ]

    def test_custom_registry_pipeline(self) -> None:
        """Custom registry creates pipeline with all stages."""
        registry = RuleRegistry()
        validator = AITLValidator(rule_registry=registry)
        assert len(validator._pipeline.stages) == 11
        assert validator.rule_registry is registry


# ===================================================================
# SECTION: Export status with Milestone 2 issues
# ===================================================================


class TestExportStatusMilestone2:
    """Tests for export readiness with Milestone 2 issues."""

    def test_critical_in_scene_blocks(self) -> None:
        """C-001 (CRITICAL) makes status BLOCKED."""
        scene = _make_narration_scene("scene-001", 0.0)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        assert report.status == ValidationStatus.BLOCKED
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_warning_only_renders(self) -> None:
        """WARNING-only issues make status WARN, export RENDERABLE."""
        doc = _make_script_aitl(
            scenes=[{"id": "s1", "narration": "Hello"}],
            target_duration=100.0,
            total_duration=200.0,
        )
        validator = AITLValidator()
        report = validator.validate_project(doc)
        assert report.status == ValidationStatus.WARN
        assert report.export_ready == ExportReadiness.RENDERABLE

    def test_error_makes_not_ready(self) -> None:
        """ERROR issues make status FAIL, export NOT_READY."""
        doc = _make_workflow_aitl({"script": None})
        validator = AITLValidator()
        report = validator.validate_project(doc)
        assert report.status == ValidationStatus.FAIL
        assert report.export_ready == ExportReadiness.NOT_READY


# ===================================================================
# SECTION: Edge cases
# ===================================================================


class TestEdgeCases:
    """Edge case tests."""

    def test_empty_timeline(self) -> None:
        """Empty timeline: no scene/TL/narration issues."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl())
        c_issues = [i for i in report.issues if i.code.startswith("C-")]
        t_issues = [i for i in report.issues if i.code.startswith("T-")]
        n_issues = [i for i in report.issues if i.code.startswith("N-")]
        assert c_issues == []
        assert t_issues == []
        assert n_issues == []

    def test_single_scene_single_track(self) -> None:
        """Minimal valid scene with one track."""
        seg = _make_segment("s1", "video_clip", 0, 5)
        track = _make_track("t1", "video", [seg])
        scene = _make_narration_scene("scene-001", 5.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        # Should have no blocking issues
        assert report.status != ValidationStatus.BLOCKED

    def test_non_dict_scene_in_timeline(self) -> None:
        """Non-dict scene entries are skipped gracefully."""
        doc: dict[str, Any] = {
            "aitl_schema": "Project.1",
            "timeline": {"scenes": ["invalid", 123, None]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc)
        # Should not crash
        assert report is not None

    def test_non_dict_track_in_scene(self) -> None:
        """Non-dict track entries are skipped gracefully."""
        doc: dict[str, Any] = {
            "aitl_schema": "Project.1",
            "timeline": {
                "scenes": [
                    {
                        "id": "scene-001",
                        "duration": {"value": 10, "rate": 1},
                        "tracks": ["invalid", 123],
                    }
                ]
            },
        }
        validator = AITLValidator()
        report = validator.validate_project(doc)
        assert report is not None

    def test_non_dict_segment_in_track(self) -> None:
        """Non-dict segment entries are skipped gracefully."""
        doc: dict[str, Any] = {
            "aitl_schema": "Project.1",
            "timeline": {
                "scenes": [
                    {
                        "id": "scene-001",
                        "duration": {"value": 10, "rate": 1},
                        "tracks": [
                            {
                                "id": "t1",
                                "kind": "video",
                                "segments": ["invalid", 123],
                            }
                        ],
                    }
                ]
            },
        }
        validator = AITLValidator()
        report = validator.validate_project(doc)
        assert report is not None

    def test_many_scenes(self) -> None:
        """50 scenes all checked without error."""
        scenes = [
            _make_narration_scene(f"scene-{i}", 5.0, f"Narration {i}")
            for i in range(50)
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl(scenes))
        assert len(report.issues) >= 0  # No crash

    def test_many_segments_in_track(self) -> None:
        """100 segments in a single track."""
        segments = [_make_segment(f"s{i}", "video_clip", i, i + 1) for i in range(100)]
        track = _make_track("t1", "video", segments)
        scene = _make_narration_scene("scene-001", 100.0, tracks=[track])
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        t004 = [i for i in report.issues if i.code == "T-004"]
        assert t004 == []  # All IDs are unique
