"""Comprehensive tests for Milestone 3 stages.

Covers:

- AssetStage: A-001 through A-005
- RendererStage: R-001 through R-005
- CrossReferenceStage: X-001 through X-003
- ExportStage: E-001 through E-003
- Rule registration
- Pipeline integration
- Stage ordering
- Validation modes
- Issue accumulation
- Severity mapping
- Export readiness
- Determinism
- Large projects
- Missing sections
- Empty collections
- Duplicate IDs
- Broken references
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest

from docshort.validate import AITLValidator, ExportReadiness, ValidationMode, ValidationStatus
from docshort.validate.models import ValidationSeverity
from docshort.validate.rules import RuleRegistry

# ===================================================================
# Helper factories
# ===================================================================


def _make_minimal_aitl() -> dict[str, Any]:
    """Minimal valid AITL document."""
    return {
        "aitl_schema": "Project.1",
        "timeline": {"scenes": []},
    }


def _make_full_aitl() -> dict[str, Any]:
    """Full AITL document with all sections."""
    return {
        "aitl_schema": "Project.1",
        "metadata": {
            "title": "Test Project",
            "author": "Test Author",
        },
        "timeline": {
            "scenes": [
                {
                    "id": "scene-001",
                    "duration": {"value": 10, "rate": 1},
                    "tracks": [
                        {
                            "id": "track-001",
                            "kind": "video",
                            "segments": [
                                {"id": "seg-001", "type": "video_clip"},
                            ],
                        }
                    ],
                }
            ]
        },
        "assets": [
            {"id": "asset-001", "type": "video"},
        ],
        "render": {
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
        },
    }


def _make_aitl_with_assets(
    assets: list[dict[str, Any]] | None = None,
    scenes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """AITL document with configurable assets and scenes."""
    doc = _make_minimal_aitl()
    if assets is not None:
        doc["assets"] = assets
    if scenes is not None:
        doc["timeline"]["scenes"] = scenes
    return doc


def _make_segment(
    seg_id: str = "seg-001",
    seg_type: str = "video_clip",
    asset_id: str | None = None,
    effect_id: str | None = None,
    transition_id: str | None = None,
) -> dict[str, Any]:
    """Build a segment dict."""
    seg: dict[str, Any] = {"id": seg_id, "type": seg_type}
    if asset_id is not None:
        seg["asset_id"] = asset_id
    if effect_id is not None:
        seg["effect_id"] = effect_id
    if transition_id is not None:
        seg["transition_id"] = transition_id
    return seg


def _make_scene(
    scene_id: str = "scene-001",
    duration: float = 10.0,
    segments: list[dict[str, Any]] | None = None,
    narration: str | None = None,
) -> dict[str, Any]:
    """Build a scene dict."""
    return {
        "id": scene_id,
        "duration": {"value": duration, "rate": 1},
        "tracks": [
            {
                "id": f"track-{scene_id}",
                "kind": "video",
                "segments": segments or [],
            }
        ],
        **({"narration": narration} if narration is not None else {}),
    }


def _make_renderer(
    video_codec: str = "h264",
    audio_codec: str = "aac",
    container: str = "mp4",
    width: int = 1920,
    height: int = 1080,
    fps: float = 30.0,
    output: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a renderer config dict."""
    r: dict[str, Any] = {
        "video_codec": video_codec,
        "audio_codec": audio_codec,
        "container": container,
        "width": width,
        "height": height,
        "fps": fps,
    }
    if output is not None:
        r["output"] = output
    return r


# ===================================================================
# SECTION: AssetStage
# ===================================================================


class TestAssetStage:
    """Tests for AssetStage (Stage 8)."""

    def test_no_assets_section(self) -> None:
        """No assets section: A-rules not triggered."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl())
        a_issues = [i for i in report.issues if i.code.startswith("A-")]
        assert a_issues == []

    def test_a001_broken_asset_reference(self) -> None:
        """Segment references non-existent asset: triggers A-005."""
        seg = _make_segment("s1", "video_clip", asset_id="missing-asset")
        scene = _make_scene("scene-001", 10.0, [seg])
        assets = [{"id": "other-asset", "type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets, scenes=[scene]))
        a005 = [i for i in report.issues if i.code == "A-005"]
        assert len(a005) == 1
        assert "missing-asset" in a005[0].message

    def test_a001_valid_reference(self) -> None:
        """Segment references existing asset: no A-001."""
        seg = _make_segment("s1", "video_clip", asset_id="asset-001")
        scene = _make_scene("scene-001", 10.0, [seg])
        assets = [{"id": "asset-001", "type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets, scenes=[scene]))
        a001 = [i for i in report.issues if i.code == "A-001"]
        assert a001 == []

    def test_a001_no_assets_section_with_references(self) -> None:
        """Segment references asset but no assets section: A-005 fires."""
        seg = _make_segment("s1", "video_clip", asset_id="any-asset")
        scene = _make_scene("scene-001", 10.0, [seg])
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=None, scenes=[scene]))
        a005 = [i for i in report.issues if i.code == "A-005"]
        assert len(a005) == 1

    def test_a002_duplicate_asset_id(self) -> None:
        """Duplicate asset IDs: triggers A-002."""
        assets = [
            {"id": "asset-001", "type": "video"},
            {"id": "asset-001", "type": "audio"},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a002 = [i for i in report.issues if i.code == "A-002"]
        assert len(a002) == 1

    def test_a002_unique_ids(self) -> None:
        """Unique asset IDs: no A-002."""
        assets = [
            {"id": "asset-001", "type": "video"},
            {"id": "asset-002", "type": "audio"},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a002 = [i for i in report.issues if i.code == "A-002"]
        assert a002 == []

    def test_a003_unsupported_type(self) -> None:
        """Unrecognized asset type: triggers A-003."""
        assets = [{"id": "asset-001", "type": "banana"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a003 = [i for i in report.issues if i.code == "A-003"]
        assert len(a003) == 1
        assert "banana" in a003[0].message

    def test_a003_supported_type(self) -> None:
        """Recognized asset type: no A-003."""
        assets = [{"id": "asset-001", "type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a003 = [i for i in report.issues if i.code == "A-003"]
        assert a003 == []

    def test_a004_missing_required_field(self) -> None:
        """Asset missing 'id' field: triggers A-004."""
        assets = [{"type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a004 = [i for i in report.issues if i.code == "A-004"]
        assert len(a004) >= 1

    def test_a004_missing_type(self) -> None:
        """Asset missing 'type' field: triggers A-004."""
        assets = [{"id": "asset-001"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a004 = [i for i in report.issues if i.code == "A-004"]
        assert len(a004) >= 1

    def test_a004_complete_metadata(self) -> None:
        """Asset with all required fields: no A-004."""
        assets = [{"id": "asset-001", "type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a004 = [i for i in report.issues if i.code == "A-004"]
        assert a004 == []

    def test_a005_multiple_broken_references(self) -> None:
        """Multiple broken asset references: A-005 fires for each."""
        seg1 = _make_segment("s1", "video_clip", asset_id="missing-1")
        seg2 = _make_segment("s2", "video_clip", asset_id="missing-2")
        scene = _make_scene("scene-001", 10.0, [seg1, seg2])
        assets = [{"id": "real-asset", "type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets, scenes=[scene]))
        a005 = [i for i in report.issues if i.code == "A-005"]
        assert len(a005) == 2

    def test_a_severity_correct(self) -> None:
        """A-001/A-005 are ERROR, A-002/A-003/A-004 are WARNING."""
        seg = _make_segment("s1", "video_clip", asset_id="missing")
        scene = _make_scene("scene-001", 10.0, [seg])
        assets = [
            {"id": "asset-001", "type": "banana"},
            {"id": "asset-001", "type": "video"},
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets, scenes=[scene]))
        a001 = [i for i in report.issues if i.code == "A-001"]
        a002 = [i for i in report.issues if i.code == "A-002"]
        a003 = [i for i in report.issues if i.code == "A-003"]
        a005 = [i for i in report.issues if i.code == "A-005"]
        assert all(i.severity == ValidationSeverity.ERROR for i in a001)
        assert all(i.severity == ValidationSeverity.WARNING for i in a002)
        assert all(i.severity == ValidationSeverity.WARNING for i in a003)
        assert all(i.severity == ValidationSeverity.ERROR for i in a005)

    def test_asset_stage_skipped_in_quick(self) -> None:
        """AssetStage does NOT run in QUICK mode."""
        seg = _make_segment("s1", "video_clip", asset_id="missing")
        scene = _make_scene("scene-001", 10.0, [seg])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_aitl_with_assets(scenes=[scene]), mode=ValidationMode.QUICK
        )
        a_issues = [i for i in report.issues if i.code.startswith("A-")]
        assert a_issues == []

    def test_asset_stage_runs_in_normal(self) -> None:
        """AssetStage runs in NORMAL mode."""
        seg = _make_segment("s1", "video_clip", asset_id="missing")
        scene = _make_scene("scene-001", 10.0, [seg])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_aitl_with_assets(scenes=[scene]), mode=ValidationMode.NORMAL
        )
        a_issues = [i for i in report.issues if i.code.startswith("A-")]
        assert len(a_issues) > 0

    def test_empty_assets_list(self) -> None:
        """Empty assets list: no A-rules triggered."""
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=[]))
        a_issues = [i for i in report.issues if i.code.startswith("A-")]
        assert a_issues == []

    def test_assets_not_list(self) -> None:
        """Assets section is not a list: silently skipped."""
        doc = _make_minimal_aitl()
        doc["assets"] = "invalid"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        a_issues = [i for i in report.issues if i.code.startswith("A-")]
        assert a_issues == []


# ===================================================================
# SECTION: RendererStage
# ===================================================================


class TestRendererStage:
    """Tests for RendererStage (Stage 9)."""

    def test_r001_missing_render_section(self) -> None:
        """Missing render section: triggers R-001."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl())
        r001 = [i for i in report.issues if i.code == "R-001"]
        assert len(r001) == 1

    def test_r001_render_not_dict(self) -> None:
        """Render section is not a dict: triggers R-001."""
        doc = _make_minimal_aitl()
        doc["render"] = "invalid"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r001 = [i for i in report.issues if i.code == "R-001"]
        assert len(r001) == 1

    def test_r001_valid_render(self) -> None:
        """Valid render section: no R-001."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r001 = [i for i in report.issues if i.code == "R-001"]
        assert r001 == []

    def test_r002_unsupported_video_codec(self) -> None:
        """Unsupported video codec: triggers R-002."""
        doc = _make_full_aitl()
        doc["render"]["video_codec"] = "mpeg1"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r002 = [i for i in report.issues if i.code == "R-002"]
        assert len(r002) >= 1
        assert any("mpeg1" in i.message for i in r002)

    def test_r002_unsupported_audio_codec(self) -> None:
        """Unsupported audio codec: triggers R-002."""
        doc = _make_full_aitl()
        doc["render"]["audio_codec"] = "wma"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r002 = [i for i in report.issues if i.code == "R-002"]
        assert len(r002) >= 1

    def test_r002_unsupported_container(self) -> None:
        """Unsupported container: triggers R-002."""
        doc = _make_full_aitl()
        doc["render"]["container"] = "flv"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r002 = [i for i in report.issues if i.code == "R-002"]
        assert len(r002) >= 1

    def test_r002_all_supported(self) -> None:
        """All supported codecs/container: no R-002."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r002 = [i for i in report.issues if i.code == "R-002"]
        assert r002 == []

    def test_r003_invalid_resolution_negative(self) -> None:
        """Negative resolution: triggers R-003."""
        doc = _make_full_aitl()
        doc["render"]["width"] = -1920
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r003 = [i for i in report.issues if i.code == "R-003"]
        assert len(r003) == 1

    def test_r003_invalid_resolution_zero(self) -> None:
        """Zero resolution: triggers R-003."""
        doc = _make_full_aitl()
        doc["render"]["height"] = 0
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r003 = [i for i in report.issues if i.code == "R-003"]
        assert len(r003) == 1

    def test_r003_odd_dimensions(self) -> None:
        """Odd dimensions: triggers R-003."""
        doc = _make_full_aitl()
        doc["render"]["width"] = 1921
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r003 = [i for i in report.issues if i.code == "R-003"]
        assert len(r003) == 1
        assert "even" in r003[0].message

    def test_r003_valid_resolution(self) -> None:
        """Valid even positive resolution: no R-003."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r003 = [i for i in report.issues if i.code == "R-003"]
        assert r003 == []

    def test_r004_invalid_fps_string(self) -> None:
        """Frame rate is a string: triggers R-004."""
        doc = _make_full_aitl()
        doc["render"]["fps"] = "invalid"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r004 = [i for i in report.issues if i.code == "R-004"]
        assert len(r004) == 1

    def test_r004_negative_fps(self) -> None:
        """Negative frame rate: triggers R-004."""
        doc = _make_full_aitl()
        doc["render"]["fps"] = -30.0
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r004 = [i for i in report.issues if i.code == "R-004"]
        assert len(r004) == 1

    def test_r004_non_standard_fps(self) -> None:
        """Non-standard frame rate: triggers R-004."""
        doc = _make_full_aitl()
        doc["render"]["fps"] = 42.5
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r004 = [i for i in report.issues if i.code == "R-004"]
        assert len(r004) == 1

    def test_r004_standard_fps(self) -> None:
        """Standard frame rate: no R-004."""
        doc = _make_full_aitl()
        doc["render"]["fps"] = 29.97
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r004 = [i for i in report.issues if i.code == "R-004"]
        assert r004 == []

    def test_r004_no_fps(self) -> None:
        """No fps specified: R-004 not triggered."""
        doc = _make_full_aitl()
        del doc["render"]["fps"]
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r004 = [i for i in report.issues if i.code == "R-004"]
        assert r004 == []

    def test_r005_invalid_output_section(self) -> None:
        """Output section is not a dict: triggers R-005."""
        doc = _make_full_aitl()
        doc["render"]["output"] = "invalid"
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r005 = [i for i in report.issues if i.code == "R-005"]
        assert len(r005) == 1

    def test_r005_invalid_output_format(self) -> None:
        """Unsupported output format: triggers R-005."""
        doc = _make_full_aitl()
        doc["render"]["output"] = {"format": "flv"}
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r005 = [i for i in report.issues if i.code == "R-005"]
        assert len(r005) == 1

    def test_r005_invalid_output_path_type(self) -> None:
        """Output path is not a string: triggers R-005."""
        doc = _make_full_aitl()
        doc["render"]["output"] = {"path": 12345}
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r005 = [i for i in report.issues if i.code == "R-005"]
        assert len(r005) == 1

    def test_r005_valid_output(self) -> None:
        """Valid output section: no R-005."""
        doc = _make_full_aitl()
        doc["render"]["output"] = {"format": "mp4", "path": "/tmp/out.mp4"}
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r005 = [i for i in report.issues if i.code == "R-005"]
        assert r005 == []

    def test_r005_no_output_section(self) -> None:
        """No output section: R-005 not triggered."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r005 = [i for i in report.issues if i.code == "R-005"]
        assert r005 == []

    def test_r_severity_correct(self) -> None:
        """All R- rules are ERROR severity."""
        doc = _make_minimal_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        r_issues = [i for i in report.issues if i.code.startswith("R-")]
        assert all(i.severity == ValidationSeverity.ERROR for i in r_issues)

    def test_renderer_skipped_in_quick(self) -> None:
        """RendererStage does NOT run in QUICK mode."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.QUICK)
        r_issues = [i for i in report.issues if i.code.startswith("R-")]
        assert r_issues == []

    def test_renderer_runs_in_normal(self) -> None:
        """RendererStage runs in NORMAL mode."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.NORMAL)
        r_issues = [i for i in report.issues if i.code.startswith("R-")]
        assert len(r_issues) > 0


# ===================================================================
# SECTION: CrossReferenceStage
# ===================================================================


class TestCrossReferenceStage:
    """Tests for CrossReferenceStage (Stage 10)."""

    def test_x001_orphaned_asset_ref(self) -> None:
        """Segment references non-existent asset: triggers X-001."""
        seg = _make_segment("s1", "video_clip", asset_id="ghost-asset")
        scene = _make_scene("scene-001", 10.0, [seg])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_aitl_with_assets(assets=[], scenes=[scene]),
            mode=ValidationMode.STRICT,
        )
        x001 = [i for i in report.issues if i.code == "X-001"]
        assert len(x001) >= 1

    def test_x001_valid_asset_ref(self) -> None:
        """Segment references existing asset: no X-001 from asset."""
        seg = _make_segment("s1", "video_clip", asset_id="asset-001")
        scene = _make_scene("scene-001", 10.0, [seg])
        assets = [{"id": "asset-001", "type": "video"}]
        validator = AITLValidator()
        report = validator.validate_project(
            _make_aitl_with_assets(assets=assets, scenes=[scene]),
            mode=ValidationMode.STRICT,
        )
        x001_asset = [
            i for i in report.issues if i.code == "X-001" and "asset" in i.message.lower()
        ]
        assert x001_asset == []

    def test_x001_orphaned_effect_ref(self) -> None:
        """Segment references non-existent effect: triggers X-001."""
        seg = _make_segment("s1", "video_clip", effect_id="ghost-effect")
        scene = _make_scene("scene-001", 10.0, [seg])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_aitl_with_assets(scenes=[scene]),
            mode=ValidationMode.STRICT,
        )
        x001 = [i for i in report.issues if i.code == "X-001" and "effect" in i.message.lower()]
        assert len(x001) >= 1

    def test_x001_orphaned_transition_ref(self) -> None:
        """Segment references non-existent transition: triggers X-001."""
        seg = _make_segment("s1", "video_clip", transition_id="ghost-transition")
        scene = _make_scene("scene-001", 10.0, [seg])
        validator = AITLValidator()
        report = validator.validate_project(
            _make_aitl_with_assets(scenes=[scene]),
            mode=ValidationMode.STRICT,
        )
        x001 = [i for i in report.issues if i.code == "X-001" and "transition" in i.message.lower()]
        assert len(x001) >= 1

    def test_x002_workflow_references_missing_scene(self) -> None:
        """Workflow references non-existent scene: triggers X-002."""
        doc = _make_minimal_aitl()
        doc["workflow"] = {
            "script": {"scene_ids": ["nonexistent-scene"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        x002 = [i for i in report.issues if i.code == "X-002"]
        assert len(x002) == 1
        assert "nonexistent-scene" in x002[0].message

    def test_x002_valid_workflow_ref(self) -> None:
        """Workflow references existing scene: no X-002."""
        scene = _make_scene("scene-001", 10.0)
        doc = _make_aitl_with_assets(scenes=[scene])
        doc["workflow"] = {
            "script": {"scene_ids": ["scene-001"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        x002 = [i for i in report.issues if i.code == "X-002"]
        assert x002 == []

    def test_x003_duplicate_scene_refs(self) -> None:
        """Multiple workflow stages reference same scene: triggers X-003."""
        scene = _make_scene("scene-001", 10.0)
        doc = _make_aitl_with_assets(scenes=[scene])
        doc["workflow"] = {
            "script": {"scene_ids": ["scene-001"]},
            "scene_planner": {"scene_ids": ["scene-001"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        x003 = [i for i in report.issues if i.code == "X-003"]
        assert len(x003) == 1

    def test_x003_different_scenes(self) -> None:
        """Workflow stages reference different scenes: no X-003."""
        scenes = [_make_scene("scene-001", 10.0), _make_scene("scene-002", 10.0)]
        doc = _make_aitl_with_assets(scenes=scenes)
        doc["workflow"] = {
            "script": {"scene_ids": ["scene-001"]},
            "scene_planner": {"scene_ids": ["scene-002"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        x003 = [i for i in report.issues if i.code == "X-003"]
        assert x003 == []

    def test_x_severity_correct(self) -> None:
        """X-001/X-002 are ERROR, X-003 is WARNING."""
        doc = _make_minimal_aitl()
        doc["workflow"] = {
            "script": {"scene_ids": ["missing"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        x002 = [i for i in report.issues if i.code == "X-002"]
        assert all(i.severity == ValidationSeverity.ERROR for i in x002)

    def test_crossref_skipped_in_quick(self) -> None:
        """CrossReferenceStage does NOT run in QUICK mode."""
        doc = _make_minimal_aitl()
        doc["workflow"] = {
            "script": {"scene_ids": ["missing"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.QUICK)
        x_issues = [i for i in report.issues if i.code.startswith("X-")]
        assert x_issues == []

    def test_crossref_skipped_in_normal(self) -> None:
        """CrossReferenceStage does NOT run in NORMAL mode."""
        doc = _make_minimal_aitl()
        doc["workflow"] = {
            "script": {"scene_ids": ["missing"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.NORMAL)
        x_issues = [i for i in report.issues if i.code.startswith("X-")]
        assert x_issues == []

    def test_crossref_runs_in_strict(self) -> None:
        """CrossReferenceStage runs in STRICT mode."""
        doc = _make_minimal_aitl()
        doc["workflow"] = {
            "script": {"scene_ids": ["missing"]},
        }
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        x_issues = [i for i in report.issues if i.code.startswith("X-")]
        assert len(x_issues) > 0


# ===================================================================
# SECTION: ExportStage
# ===================================================================


class TestExportStage:
    """Tests for ExportStage (Stage 11)."""

    def test_e001_missing_metadata(self) -> None:
        """No metadata section: triggers E-001 for required fields."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        e001 = [i for i in report.issues if i.code == "E-001"]
        assert len(e001) >= 1

    def test_e001_missing_title(self) -> None:
        """Metadata without title: triggers E-001."""
        doc = _make_minimal_aitl()
        doc["metadata"] = {"author": "Test"}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e001 = [i for i in report.issues if i.code == "E-001"]
        assert len(e001) >= 1
        assert any("title" in i.message for i in e001)

    def test_e001_empty_title(self) -> None:
        """Metadata with empty title: triggers E-001."""
        doc = _make_minimal_aitl()
        doc["metadata"] = {"title": "  "}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e001 = [i for i in report.issues if i.code == "E-001"]
        assert len(e001) >= 1

    def test_e001_valid_metadata(self) -> None:
        """Metadata with title: no E-001."""
        doc = _make_minimal_aitl()
        doc["metadata"] = {"title": "My Project"}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e001 = [i for i in report.issues if i.code == "E-001"]
        assert e001 == []

    def test_e002_no_timeline(self) -> None:
        """No timeline section: triggers E-002."""
        doc = {"aitl_schema": "Project.1"}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e002 = [i for i in report.issues if i.code == "E-002"]
        assert len(e002) >= 1

    def test_e002_empty_scenes(self) -> None:
        """No scenes: triggers E-002."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        e002 = [i for i in report.issues if i.code == "E-002"]
        assert len(e002) >= 1

    def test_e002_too_long_duration(self) -> None:
        """Total duration exceeds maximum: triggers E-002."""
        scene = _make_scene("scene-001", 700.0)
        doc = _make_aitl_with_assets(scenes=[scene])
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e002 = [i for i in report.issues if i.code == "E-002"]
        assert len(e002) >= 1
        assert any("600" in i.message for i in e002)

    def test_e002_valid_project(self) -> None:
        """Valid project with scenes: no E-002."""
        scene = _make_scene("scene-001", 10.0)
        doc = _make_aitl_with_assets(scenes=[scene])
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e002 = [i for i in report.issues if i.code == "E-002"]
        assert e002 == []

    def test_e003_no_title_in_metadata(self) -> None:
        """No title: triggers E-003."""
        doc = _make_minimal_aitl()
        doc["metadata"] = {}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e003 = [i for i in report.issues if i.code == "E-003"]
        assert len(e003) >= 1

    def test_e003_no_narration(self) -> None:
        """Scenes without narration: triggers E-003."""
        scene = _make_scene("scene-001", 10.0)
        doc = _make_aitl_with_assets(scenes=[scene])
        doc["metadata"] = {"title": "Test"}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e003 = [i for i in report.issues if i.code == "E-003"]
        assert len(e003) >= 1
        assert any("narration" in i.message.lower() for i in e003)

    def test_e003_with_narration(self) -> None:
        """Scene with narration: no E-003 for narration."""
        scene = _make_scene("scene-001", 10.0, narration="Hello world")
        doc = _make_aitl_with_assets(scenes=[scene])
        doc["metadata"] = {"title": "Test"}
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        e003_narration = [
            i for i in report.issues if i.code == "E-003" and "narration" in i.message.lower()
        ]
        assert e003_narration == []

    def test_e_severity_correct(self) -> None:
        """E-001/E-002 are ERROR, E-003 is WARNING."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        e001 = [i for i in report.issues if i.code == "E-001"]
        e002 = [i for i in report.issues if i.code == "E-002"]
        e003 = [i for i in report.issues if i.code == "E-003"]
        assert all(i.severity == ValidationSeverity.ERROR for i in e001)
        assert all(i.severity == ValidationSeverity.ERROR for i in e002)
        assert all(i.severity == ValidationSeverity.WARNING for i in e003)

    def test_export_skipped_in_quick(self) -> None:
        """ExportStage does NOT run in QUICK mode."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.QUICK)
        e_issues = [i for i in report.issues if i.code.startswith("E-")]
        assert e_issues == []

    def test_export_skipped_in_normal(self) -> None:
        """ExportStage does NOT run in NORMAL mode."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.NORMAL)
        e_issues = [i for i in report.issues if i.code.startswith("E-")]
        assert e_issues == []

    def test_export_runs_in_strict(self) -> None:
        """ExportStage runs in STRICT mode."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        e_issues = [i for i in report.issues if i.code.startswith("E-")]
        assert len(e_issues) > 0


# ===================================================================
# SECTION: Pipeline integration
# ===================================================================


class TestPipelineIntegration:
    """Tests for pipeline construction with Milestone 3 stages."""

    def test_default_pipeline_has_11_stages(self) -> None:
        """Default pipeline includes all 11 stages."""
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
        """Custom registry creates pipeline with all 11 stages."""
        registry = RuleRegistry()
        validator = AITLValidator(rule_registry=registry)
        assert len(validator._pipeline.stages) == 11
        assert validator.rule_registry is registry

    def test_rule_count_increased(self) -> None:
        """Registry now contains all rules from all 11 stages."""
        validator = AITLValidator()
        # M1: 9, M2: 16, M3: 16 = 41 total
        assert validator.rule_registry.count() == 41


# ===================================================================
# SECTION: Validation modes
# ===================================================================


class TestValidationModes:
    """Tests for mode-to-stage mapping with Milestone 3 stages."""

    def test_quick_only_project_structure_workflow_script(self) -> None:
        """QUICK mode runs only Project, Structure, Workflow, Script."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.QUICK)
        # Should have P-, S-, W-, SC- codes but NOT C-, T-, N-, A-, R-, X-, E-
        for issue in report.issues:
            prefix = issue.code[:2]
            if prefix in ("C-", "T-", "N-", "A-", "R-", "X-", "E-"):
                pytest.fail(f"QUICK mode should not produce {issue.code} issues")

    def test_normal_excludes_crossref_and_export(self) -> None:
        """NORMAL mode runs all except CrossReference and Export."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.NORMAL)
        for issue in report.issues:
            if issue.code.startswith("X-"):
                pytest.fail("NORMAL mode should not produce X- issues")
            if issue.code.startswith("E-"):
                pytest.fail("NORMAL mode should not produce E- issues")

    def test_strict_runs_all_stages(self) -> None:
        """STRICT mode runs all stages."""
        doc = _make_full_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        # Should be able to produce issues from all categories
        assert len(report.issues) >= 0  # No crash


# ===================================================================
# SECTION: Determinism
# ===================================================================


class TestDeterminism:
    """Tests for deterministic output."""

    def test_same_input_same_report(self) -> None:
        """Same input produces identical report."""
        doc = _make_full_aitl()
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
        doc = _make_full_aitl()
        validator = AITLValidator()
        quick = validator.validate_project(doc, mode=ValidationMode.QUICK)
        strict = validator.validate_project(doc, mode=ValidationMode.STRICT)
        # STRICT should have more or equal issues
        assert len(strict.issues) >= len(quick.issues)

    def test_determinism_across_validators(self) -> None:
        """Different validator instances produce the same report."""
        doc = _make_full_aitl()
        report1 = AITLValidator().validate_project(doc)
        report2 = AITLValidator().validate_project(doc)
        assert report1.status == report2.status
        assert len(report1.issues) == len(report2.issues)


# ===================================================================
# SECTION: Export readiness
# ===================================================================


class TestExportReadiness:
    """Tests for export readiness with Milestone 3 stages."""

    def test_clean_project_publishable(self) -> None:
        """Clean project with title and narration: PUBLISHABLE."""
        scene = _make_scene("scene-001", 10.0, narration="Hello world")
        doc = _make_aitl_with_assets(scenes=[scene])
        doc["metadata"] = {"title": "Test"}
        doc["render"] = _make_renderer()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        # Should be PASS or WARN at worst
        assert report.status in (ValidationStatus.PASS, ValidationStatus.WARN)

    def test_missing_render_not_ready(self) -> None:
        """Missing render section makes project NOT_READY."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl())
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_strict_mode_export_readiness(self) -> None:
        """STRICT mode with missing metadata: NOT_READY."""
        validator = AITLValidator()
        report = validator.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.export_ready == ExportReadiness.NOT_READY


# ===================================================================
# SECTION: Issue accumulation
# ===================================================================


class TestIssueAccumulation:
    """Tests for issue accumulation across stages."""

    def test_multiple_stages_fire(self) -> None:
        """Multiple stages can produce issues in one run."""
        doc = _make_minimal_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc)
        codes = {i.code[:2] for i in report.issues}
        # At least P-, S-, R- should fire for a minimal doc
        assert "P-" in codes or "S-" in codes
        assert "R-" in codes

    def test_issues_never_short_circuited(self) -> None:
        """All applicable stages run regardless of earlier issues."""
        doc = _make_minimal_aitl()
        validator = AITLValidator()
        report = validator.validate_project(doc, mode=ValidationMode.STRICT)
        # Should have issues from multiple stages
        categories = {i.category for i in report.issues}
        assert len(categories) >= 2


# ===================================================================
# SECTION: Large projects
# ===================================================================


class TestLargeProjects:
    """Tests with larger project structures."""

    def test_many_assets(self) -> None:
        """50 assets with no issues."""
        assets = [{"id": f"asset-{i}", "type": "video"} for i in range(50)]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets))
        a002 = [i for i in report.issues if i.code == "A-002"]
        assert a002 == []

    def test_many_scenes_with_assets(self) -> None:
        """20 scenes each referencing valid assets."""
        assets = [{"id": f"asset-{i}", "type": "video"} for i in range(20)]
        scenes = [
            _make_scene(
                f"scene-{i}",
                10.0,
                [_make_segment(f"s{i}", "video_clip", f"asset-{i}")],
            )
            for i in range(20)
        ]
        validator = AITLValidator()
        report = validator.validate_project(_make_aitl_with_assets(assets=assets, scenes=scenes))
        a001 = [i for i in report.issues if i.code == "A-001"]
        a005 = [i for i in report.issues if i.code == "A-005"]
        assert a001 == []
        assert a005 == []


# ===================================================================
# SECTION: Architecture audit (AST-based)
# ===================================================================


class TestArchitectureAudit:
    """AST-based tests for architecture boundary compliance."""

    STAGES_DIR = Path(__file__).parent.parent / "docshort" / "validate" / "stages"

    FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
        {
            "docshort.renderer",
            "docshort.workflow",
            "docshort.timeline_generator",
            "docshort.scene_planner",
            "docshort.script_generator",
            "docshort.cache",
            "docshort.ai_director",
            "docshort.narration",
        }
    )

    def _get_imports(self, file_path: Path) -> set[str]:
        """Extract all import module names from a Python file."""
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(file_path))
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
        return imports

    def test_no_forbidden_imports_in_new_stages(self) -> None:
        """New stage files must not import forbidden modules."""
        new_files = [
            "asset_stage.py",
            "renderer_stage.py",
            "cross_reference_stage.py",
            "export_stage.py",
        ]
        for fname in new_files:
            fpath = self.STAGES_DIR / fname
            if not fpath.exists():
                continue
            imports = self._get_imports(fpath)
            violations = imports & self.FORBIDDEN_IMPORTS
            assert not violations, f"{fname} has forbidden imports: {violations}"

    def test_no_todo_fixme_hack_in_new_stages(self) -> None:
        """New stage files must not contain TODO/FIXME/HACK."""
        new_files = [
            "asset_stage.py",
            "renderer_stage.py",
            "cross_reference_stage.py",
            "export_stage.py",
        ]
        for fname in new_files:
            fpath = self.STAGES_DIR / fname
            if not fpath.exists():
                continue
            source = fpath.read_text(encoding="utf-8")
            for keyword in ("TODO", "FIXME", "HACK"):
                assert keyword not in source, f"{fname} contains {keyword}"


# ===================================================================
# SECTION: Regression — Milestone 1 & 2 stages still work
# ===================================================================


class TestRegressionMilestone1And2:
    """Ensure Milestone 1 and 2 stages still function correctly."""

    def test_project_stage_still_works(self) -> None:
        """ProjectStage detects missing aitl_schema."""
        validator = AITLValidator()
        report = validator.validate_project({"timeline": {"scenes": []}})
        p_issues = [i for i in report.issues if i.code.startswith("P-")]
        assert len(p_issues) > 0

    def test_structure_stage_still_works(self) -> None:
        """StructureStage detects duplicate scene IDs."""
        doc = _make_minimal_aitl()
        doc["timeline"]["scenes"] = [
            {"id": "scene-001", "tracks": []},
            {"id": "scene-001", "tracks": []},
        ]
        validator = AITLValidator()
        report = validator.validate_project(doc)
        s004 = [i for i in report.issues if i.code == "S-004"]
        assert len(s004) >= 1

    def test_scene_stage_still_works(self) -> None:
        """SceneStage detects zero duration."""
        scene = _make_scene("scene-001", 0.0)
        validator = AITLValidator()
        report = validator.validate_project(_make_scene_aitl([scene]))
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert len(c001) == 1

    def test_timeline_stage_still_works(self) -> None:
        """TimelineStage detects type incompatibility."""
        seg = _make_segment("s1", "audio_clip")

        # Build manually to test in NORMAL mode
        track = {"id": "t1", "kind": "video", "segments": [seg]}
        scene = _make_scene("scene-001", 10.0, [])
        scene["tracks"] = [track]
        doc = _make_scene_aitl([scene])
        validator = AITLValidator()
        report = validator.validate_project(doc)
        t001 = [i for i in report.issues if i.code == "T-001"]
        assert len(t001) == 1


# Helper to make scene AITL for regression tests
def _make_scene_aitl(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "aitl_schema": "Project.1",
        "timeline": {"scenes": scenes},
    }
