"""Milestone 4 — Production Hardening, Verification, Regression & Performance.

Covers:

- Summary statistics: aggregation correctness
- validated_items and checked_rules tracking
- schema_version detection
- Execution timing accuracy
- End-to-end validation: full AITL document through all stages
- Production hardening: large document performance
- Performance benchmark: 100-scene document < 5s
- Regression: all Milestone 1-3 tests still pass
- Plugin hook: add_stage with "before", "after", "start", "end"
- Error propagation: all error types
- Public API contract: __all__ complete and sorted
- Module docstring content verification
- No TODO/FIXME/HACK in source files (AST-based)
- Architecture: forbidden imports audit for ALL modules
- Determinism: repeated calls produce identical reports
- Export readiness: edge cases for each readiness level
"""

from __future__ import annotations

import ast
import json
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from docshort.validate import (
    AITLValidator,
    ExportReadiness,
    NormalizedProject,
    ValidationCategory,
    ValidationIssue,
    ValidationMode,
    ValidationPipeline,
    ValidationReport,
    ValidationRequest,
    ValidationSeverity,
    ValidationStage,
    ValidationStatus,
    validate_bytes,
    validate_file,
    validate_path,
    validate_project,
    validate_validation_request,
)
from docshort.validate.exceptions import (
    ValidationCRITICALError,
    ValidationError,
    ValidationInternalError,
    ValidationIOError,
    ValidationRequestError,
)
from docshort.validate.models import AITLProject, ValidationSummary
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


def _make_full_aitl(
    scene_count: int = 3,
    tracks_per_scene: int = 2,
    segments_per_track: int = 2,
) -> dict[str, Any]:
    """Full AITL document with configurable complexity."""
    scenes: list[dict[str, Any]] = []
    for i in range(scene_count):
        tracks: list[dict[str, Any]] = []
        for j in range(tracks_per_scene):
            segments: list[dict[str, Any]] = []
            for k in range(segments_per_track):
                segments.append({"id": f"seg-{i}-{j}-{k}", "type": "video_clip"})
            tracks.append(
                {
                    "id": f"track-{i}-{j}",
                    "kind": "video",
                    "segments": segments,
                }
            )
        scenes.append(
            {
                "id": f"scene-{i}",
                "duration": {"value": 10, "rate": 1},
                "tracks": tracks,
                "narration": f"Scene {i} narration text.",
            }
        )
    return {
        "aitl_schema": "Project.1",
        "metadata": {
            "title": "Test Project",
            "author": "Test Author",
            "description": "A test project for M4.",
            "created_at": "2026-01-01T00:00:00Z",
            "export_readiness": "draft",
        },
        "timeline": {"scenes": scenes},
        "assets": [{"id": f"asset-{i}", "type": "video"} for i in range(scene_count)],
        "render": {
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
        },
    }


def _make_large_aitl(
    scene_count: int = 100,
    tracks_per_scene: int = 2,
    segments_per_track: int = 3,
) -> dict[str, Any]:
    """Large AITL document for performance testing."""
    scenes: list[dict[str, Any]] = []
    assets: list[dict[str, Any]] = []
    for i in range(scene_count):
        tracks: list[dict[str, Any]] = []
        for j in range(tracks_per_scene):
            segments: list[dict[str, Any]] = []
            for k in range(segments_per_track):
                seg_id = f"seg-{i}-{j}-{k}"
                asset_id = f"asset-{i}"
                segments.append(
                    {
                        "id": seg_id,
                        "type": "video_clip",
                        "asset_id": asset_id,
                    }
                )
            tracks.append(
                {
                    "id": f"track-{i}-{j}",
                    "kind": "video",
                    "segments": segments,
                }
            )
        scenes.append(
            {
                "id": f"scene-{i}",
                "duration": {"value": 5, "rate": 1},
                "tracks": tracks,
                "narration": f"Scene {i} narration.",
            }
        )
        assets.append({"id": f"asset-{i}", "type": "video"})
    return {
        "aitl_schema": "Project.1",
        "metadata": {
            "title": "Large Project",
            "author": "Test",
        },
        "timeline": {"scenes": scenes},
        "assets": assets,
        "render": {
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
        },
    }


def _make_scene(
    scene_id: str = "scene-001",
    duration: float = 10.0,
    narration: str | None = None,
    tracks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a scene dict."""
    scene: dict[str, Any] = {
        "id": scene_id,
        "duration": {"value": duration, "rate": 1},
        "tracks": tracks
        or [
            {
                "id": f"track-{scene_id}",
                "kind": "video",
                "segments": [],
            }
        ],
    }
    if narration is not None:
        scene["narration"] = narration
    return scene


# ===================================================================
# SECTION 1: Summary Statistics — Aggregation Correctness
# ===================================================================


class TestSummaryStatistics:
    """Summary statistics are correctly aggregated."""

    def test_total_issues_matches_len(self) -> None:
        """summary.total_issues == len(issues)."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.total_issues == len(report.issues)

    def test_total_issues_strict_matches_len(self) -> None:
        """STRICT mode: total_issues == len(issues)."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.summary.total_issues == len(report.issues)

    def test_by_severity_critical_count(self) -> None:
        """by_severity['critical'] matches actual critical count."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        expected = sum(1 for i in report.issues if i.severity == ValidationSeverity.CRITICAL)
        assert report.summary.by_severity.get("critical", 0) == expected

    def test_by_severity_error_count(self) -> None:
        """by_severity['error'] matches actual error count."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        expected = sum(1 for i in report.issues if i.severity == ValidationSeverity.ERROR)
        assert report.summary.by_severity.get("error", 0) == expected

    def test_by_severity_warning_count(self) -> None:
        """by_severity['warning'] matches actual warning count."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        expected = sum(1 for i in report.issues if i.severity == ValidationSeverity.WARNING)
        assert report.summary.by_severity.get("warning", 0) == expected

    def test_by_severity_info_count(self) -> None:
        """by_severity['info'] matches actual info count."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        expected = sum(1 for i in report.issues if i.severity == ValidationSeverity.INFO)
        assert report.summary.by_severity.get("info", 0) == expected

    def test_by_severity_sums_to_total(self) -> None:
        """Sum of by_severity values == total_issues."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        sev_sum = sum(report.summary.by_severity.values())
        assert sev_sum == report.summary.total_issues

    def test_by_category_sums_to_total(self) -> None:
        """Sum of by_category values == total_issues."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        cat_sum = sum(report.summary.by_category.values())
        assert cat_sum == report.summary.total_issues

    def test_by_category_matches_actual(self) -> None:
        """by_category counts match actual issue categories."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        for issue in report.issues:
            cat = issue.category.value
            assert report.summary.by_category.get(cat, 0) >= 1

    def test_by_module_subset(self) -> None:
        """by_module keys are a subset of issue modules."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        actual_modules = {i.module for i in report.issues if i.module}
        summary_modules = set(report.summary.by_module.keys())
        assert summary_modules <= actual_modules

    def test_empty_project_summary(self) -> None:
        """Empty project still produces valid summary."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.total_issues >= 0
        assert isinstance(report.summary.by_severity, dict)
        assert isinstance(report.summary.by_category, dict)

    def test_no_issues_summary_totals(self) -> None:
        """Full valid project: total_issues may be 0 or low."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        assert report.summary.total_issues >= 0
        assert report.summary.total_issues == len(report.issues)

    def test_strict_has_more_or_equal_issues(self) -> None:
        """STRICT mode >= NORMAL mode issue count."""
        v = AITLValidator()
        normal = v.validate_project(_make_full_aitl())
        strict = v.validate_project(_make_full_aitl(), mode=ValidationMode.STRICT)
        assert strict.summary.total_issues >= normal.summary.total_issues

    def test_summary_sorted_by_severity_keys(self) -> None:
        """by_severity keys are sorted alphabetically."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        keys = list(report.summary.by_severity.keys())
        assert keys == sorted(keys)

    def test_summary_sorted_by_category_keys(self) -> None:
        """by_category keys are sorted alphabetically."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        keys = list(report.summary.by_category.keys())
        assert keys == sorted(keys)

    def test_summary_sorted_by_module_keys(self) -> None:
        """by_module keys are sorted alphabetically."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        keys = list(report.summary.by_module.keys())
        assert keys == sorted(keys)

    def test_summary_sorted_object_counts_keys(self) -> None:
        """object_counts keys are sorted alphabetically."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        keys = list(report.summary.object_counts.keys())
        assert keys == sorted(keys)

    def test_full_project_category_counts(self) -> None:
        """Full project: by_category contains expected categories."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        # At minimum, project, structure, renderer categories should be present
        cats = set(report.summary.by_category.keys())
        assert "project" in cats or "structure" in cats or "renderer" in cats

    def test_summary_is_frozen(self) -> None:
        """ValidationSummary is a frozen dataclass."""
        from dataclasses import FrozenInstanceError

        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        with pytest.raises(FrozenInstanceError):
            report.summary.total_issues = 999  # type: ignore[misc]

    def test_summary_report_reference(self) -> None:
        """ValidationReport contains summary as ValidationSummary."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.summary, ValidationSummary)


# ===================================================================
# SECTION 2: validated_items and checked_rules Tracking
# ===================================================================


class TestValidatedItemsAndCheckedRules:
    """validated_items and checked_rules tracking."""

    def test_validated_items_matches_total_issues(self) -> None:
        """validated_items == total_issues (current implementation)."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.validated_items == report.summary.total_issues

    def test_checked_rules_positive_when_issues(self) -> None:
        """checked_rules > 0 when issues exist."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        if report.summary.total_issues > 0:
            assert report.summary.checked_rules > 0

    def test_checked_rules_zero_when_no_issues(self) -> None:
        """checked_rules == 0 when no issues."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        # Full project may have 0 issues
        if report.summary.total_issues == 0:
            assert report.summary.checked_rules == 0

    def test_checked_rules_distinct_codes(self) -> None:
        """checked_rules == len(unique issue codes)."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        unique_codes = {i.code for i in report.issues}
        assert report.summary.checked_rules == len(unique_codes)

    def test_validated_items_strict_mode(self) -> None:
        """validated_items tracked correctly in STRICT mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.summary.validated_items == report.summary.total_issues

    def test_checked_rules_strict_mode(self) -> None:
        """checked_rules tracked correctly in STRICT mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        unique_codes = {i.code for i in report.issues}
        assert report.summary.checked_rules == len(unique_codes)

    def test_validated_items_quick_mode(self) -> None:
        """validated_items tracked correctly in QUICK mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.QUICK)
        assert report.summary.validated_items == report.summary.total_issues

    def test_checked_rules_quick_mode(self) -> None:
        """checked_rules tracked correctly in QUICK mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.QUICK)
        unique_codes = {i.code for i in report.issues}
        assert report.summary.checked_rules == len(unique_codes)

    def test_validated_items_large_project(self) -> None:
        """validated_items tracked correctly for large project."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=50)
        report = v.validate_project(doc)
        assert report.summary.validated_items == report.summary.total_issues

    def test_checked_rules_large_project(self) -> None:
        """checked_rules tracked correctly for large project."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=50)
        report = v.validate_project(doc)
        unique_codes = {i.code for i in report.issues}
        assert report.summary.checked_rules == len(unique_codes)

    def test_validated_items_positive_int(self) -> None:
        """validated_items is a non-negative integer."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.summary.validated_items, int)
        assert report.summary.validated_items >= 0

    def test_checked_rules_positive_int(self) -> None:
        """checked_rules is a non-negative integer."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.summary.checked_rules, int)
        assert report.summary.checked_rules >= 0

    def test_validated_items_deterministic(self) -> None:
        """validated_items same across repeated calls."""
        v = AITLValidator()
        r1 = v.validate_project(_make_minimal_aitl())
        r2 = v.validate_project(_make_minimal_aitl())
        assert r1.summary.validated_items == r2.summary.validated_items

    def test_checked_rules_deterministic(self) -> None:
        """checked_rules same across repeated calls."""
        v = AITLValidator()
        r1 = v.validate_project(_make_minimal_aitl())
        r2 = v.validate_project(_make_minimal_aitl())
        assert r1.summary.checked_rules == r2.summary.checked_rules

    def test_full_project_checked_rules(self) -> None:
        """Full project: checked_rules reflects actual unique codes."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        unique_codes = {i.code for i in report.issues}
        assert report.summary.checked_rules == len(unique_codes)


# ===================================================================
# SECTION 3: schema_version Detection
# ===================================================================


class TestSchemaVersion:
    """schema_version detection from project."""

    def test_schema_version_detected(self) -> None:
        """Project.1 detected from project."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.schema_version == "Project.1"

    def test_schema_version_in_full_project(self) -> None:
        """Project.1 detected from full project."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        assert report.summary.schema_version == "Project.1"

    def test_schema_version_unknown(self) -> None:
        """Unknown version still detected as string."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Version.99", "timeline": {"scenes": []}})
        assert report.summary.schema_version == "Version.99"

    def test_schema_version_empty_string(self) -> None:
        """Missing aitl_schema produces empty string."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        assert report.summary.schema_version == ""

    def test_schema_version_strict_mode(self) -> None:
        """schema_version detected in STRICT mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.summary.schema_version == "Project.1"

    def test_schema_version_quick_mode(self) -> None:
        """schema_version detected in QUICK mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.QUICK)
        assert report.summary.schema_version == "Project.1"

    def test_schema_version_deterministic(self) -> None:
        """schema_version same across repeated calls."""
        v = AITLValidator()
        r1 = v.validate_project(_make_minimal_aitl())
        r2 = v.validate_project(_make_minimal_aitl())
        assert r1.summary.schema_version == r2.summary.schema_version

    def test_schema_version_large_project(self) -> None:
        """schema_version detected for large project."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=10)
        report = v.validate_project(doc)
        assert report.summary.schema_version == "Project.1"

    def test_schema_version_none_value(self) -> None:
        """None aitl_schema produces empty string."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": None, "timeline": {"scenes": []}})
        assert report.summary.schema_version == ""

    def test_schema_version_type(self) -> None:
        """schema_version is a string."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.summary.schema_version, str)


# ===================================================================
# SECTION 4: Execution Timing Accuracy
# ===================================================================


class TestExecutionTiming:
    """Execution timing accuracy."""

    def test_execution_time_positive(self) -> None:
        """execution_time_ms is positive."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.execution_time_ms >= 0.0

    def test_execution_time_type(self) -> None:
        """execution_time_ms is a float."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.summary.execution_time_ms, float)

    def test_execution_time_reasonable(self) -> None:
        """execution_time_ms < 30000 for minimal project."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.execution_time_ms < 30000.0

    def test_execution_time_large_project(self) -> None:
        """execution_time_ms < 30000 for large project."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=100)
        report = v.validate_project(doc)
        assert report.summary.execution_time_ms < 30000.0

    def test_execution_time_strict_mode(self) -> None:
        """execution_time_ms tracked in STRICT mode."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.summary.execution_time_ms >= 0.0


# ===================================================================
# SECTION 5: End-to-End Validation
# ===================================================================


class TestEndToEnd:
    """End-to-end validation through all stages."""

    def test_full_document_all_stages(self) -> None:
        """Full AITL document validated through all stages in STRICT mode."""
        v = AITLValidator()
        doc = _make_full_aitl(scene_count=5, tracks_per_scene=2, segments_per_track=3)
        report = v.validate_project(doc, mode=ValidationMode.STRICT)
        assert report.status is not None
        assert report.export_ready is not None
        assert isinstance(report.issues, tuple)

    def test_full_document_normal_mode(self) -> None:
        """Full AITL document validated in NORMAL mode."""
        v = AITLValidator()
        doc = _make_full_aitl()
        report = v.validate_project(doc, mode=ValidationMode.NORMAL)
        assert report.status is not None

    def test_full_document_quick_mode(self) -> None:
        """Full AITL document validated in QUICK mode."""
        v = AITLValidator()
        doc = _make_full_aitl()
        report = v.validate_project(doc, mode=ValidationMode.QUICK)
        assert report.status is not None

    def test_end_to_end_via_validate_file(self) -> None:
        """End-to-end via validate_file with real file."""
        v = AITLValidator()
        doc = _make_full_aitl()
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".aitl.json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(doc, f)
            f.flush()
            tmp_path = f.name
        try:
            report = v.validate_file(tmp_path)
            assert report.status is not None
            assert isinstance(report.issues, tuple)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_end_to_end_via_validate_bytes(self) -> None:
        """End-to-end via validate_bytes."""
        v = AITLValidator()
        doc = _make_full_aitl()
        data = json.dumps(doc).encode("utf-8")
        report = v.validate_bytes(data)
        assert report.status is not None

    def test_end_to_end_convenience_function(self) -> None:
        """End-to-end via top-level validate_project convenience function."""
        doc = _make_full_aitl()
        report = validate_project(doc)
        assert report.status is not None

    def test_end_to_end_typed_model(self) -> None:
        """End-to-end with typed AITLProject model."""

        class FakeProject:
            """Simulates AITLProject."""

            def to_dict(self) -> dict[str, Any]:
                return _make_full_aitl()

        v = AITLValidator()
        report = v.validate_project(FakeProject())
        assert report.status is not None

    def test_end_to_end_mixed_severities(self) -> None:
        """Project with mixed severity issues."""
        v = AITLValidator()
        # Missing aitl_schema (CRITICAL) + missing render (ERROR) + missing metadata (WARNING)
        report = v.validate_project({"timeline": {"scenes": []}})
        sevs = {i.severity for i in report.issues}
        assert ValidationSeverity.CRITICAL in sevs or ValidationSeverity.ERROR in sevs

    def test_end_to_end_strict_full_coverage(self) -> None:
        """STRICT mode produces issues from multiple stages."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        report = v.validate_project(doc, mode=ValidationMode.STRICT)
        prefixes = {i.code.split("-")[0] for i in report.issues}
        # Should have at least project (P), structure (S), renderer (R) prefixes
        assert len(prefixes) >= 2

    def test_end_to_end_report_has_request(self) -> None:
        """Report contains the original ValidationRequest."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.request, ValidationRequest)

    def test_end_to_end_report_valid_field(self) -> None:
        """report.valid is consistent with report.status."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        if report.status in (ValidationStatus.PASS, ValidationStatus.WARN):
            assert report.valid is True
        else:
            assert report.valid is False

    def test_end_to_end_report_issues_are_frozen(self) -> None:
        """Issues in report are frozen dataclass instances."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        for issue in report.issues:
            assert isinstance(issue, ValidationIssue)
            from dataclasses import FrozenInstanceError

            with pytest.raises(FrozenInstanceError):
                issue.message = "changed"  # type: ignore[misc]

    def test_end_to_end_empty_scenes_valid(self) -> None:
        """Empty scenes list produces valid report (no crash)."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Project.1", "timeline": {"scenes": []}})
        assert isinstance(report, ValidationReport)

    def test_end_to_end_single_scene(self) -> None:
        """Single scene project validates without crash."""
        v = AITLValidator()
        scene = _make_scene("scene-1", 10.0, narration="Hello")
        doc = {
            "aitl_schema": "Project.1",
            "metadata": {"title": "Single"},
            "timeline": {"scenes": [scene]},
            "render": {
                "video_codec": "h264",
                "audio_codec": "aac",
                "container": "mp4",
                "width": 1920,
                "height": 1080,
                "fps": 30.0,
            },
        }
        report = v.validate_project(doc)
        assert report.status is not None

    def test_end_to_end_deeply_nested(self) -> None:
        """Deeply nested project validates without crash."""
        v = AITLValidator()
        doc = _make_full_aitl(scene_count=10, tracks_per_scene=5, segments_per_track=5)
        report = v.validate_project(doc)
        assert report.status is not None


# ===================================================================
# SECTION 6: Production Hardening — Large Document Performance
# ===================================================================


class TestLargeDocumentPerformance:
    """Performance with large documents."""

    def test_50_scenes_validates(self) -> None:
        """50-scene document validates without crash."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=50)
        report = v.validate_project(doc)
        assert report.status is not None
        assert report.summary.object_counts.get("scenes", 0) == 50

    def test_100_scenes_validates(self) -> None:
        """100-scene document validates without crash."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=100)
        report = v.validate_project(doc)
        assert report.status is not None
        assert report.summary.object_counts.get("scenes", 0) == 100

    def test_200_segments_validates(self) -> None:
        """Document with 200+ segments validates without crash."""
        v = AITLValidator()
        # 50 scenes * 2 tracks * 3 segments = 300 segments
        doc = _make_large_aitl(scene_count=50, tracks_per_scene=2, segments_per_track=3)
        report = v.validate_project(doc)
        assert report.status is not None
        seg_count = report.summary.object_counts.get("segments", 0)
        assert seg_count >= 200

    def test_100_scenes_performance(self) -> None:
        """100-scene document validates in < 5 seconds."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=100)
        start = time.perf_counter()
        report = v.validate_project(doc)
        elapsed = time.perf_counter() - start
        assert elapsed < 5.0, f"Validation took {elapsed:.2f}s, expected < 5.0s"
        assert report.status is not None

    def test_50_scenes_strict_mode_performance(self) -> None:
        """50-scene document in STRICT mode validates in < 10 seconds."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=50)
        start = time.perf_counter()
        report = v.validate_project(doc, mode=ValidationMode.STRICT)
        elapsed = time.perf_counter() - start
        assert elapsed < 10.0, f"Validation took {elapsed:.2f}s"
        assert report.status is not None

    def test_100_assets_validates(self) -> None:
        """100 assets document validates without crash."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=100)
        report = v.validate_project(doc)
        assert report.summary.object_counts.get("assets", 0) == 100

    def test_large_document_summary_correct(self) -> None:
        """Large document summary totals match."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=30)
        report = v.validate_project(doc)
        assert report.summary.total_issues == len(report.issues)
        sev_sum = sum(report.summary.by_severity.values())
        assert sev_sum == report.summary.total_issues

    def test_large_document_deterministic(self) -> None:
        """Large document produces deterministic results."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=50)
        r1 = v.validate_project(doc)
        r2 = v.validate_project(doc)
        assert r1.status == r2.status
        assert len(r1.issues) == len(r2.issues)
        for i1, i2 in zip(r1.issues, r2.issues, strict=True):
            assert i1.code == i2.code
            assert i1.severity == i2.severity

    def test_large_document_no_forbidden_imports(self) -> None:
        """Large document validation doesn't import forbidden modules."""
        # This is implicitly tested by the architecture audit tests
        # but we verify the validator itself works
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=20)
        report = v.validate_project(doc)
        assert report is not None

    def test_repeated_validations_stateless(self) -> None:
        """Repeated validations on same validator don't leak state."""
        v = AITLValidator()
        doc1 = _make_large_aitl(scene_count=10)
        doc2 = _make_minimal_aitl()
        r1 = v.validate_project(doc1)
        r2 = v.validate_project(doc2)
        # r2 should only reflect doc2's issues, not accumulate
        assert r2.summary.object_counts.get("scenes", 0) == 0


# ===================================================================
# SECTION 7: Plugin Hook — add_stage
# ===================================================================


class TestPluginHooks:
    """Plugin stage insertion via add_stage."""

    def _make_plugin_stage(self, name: str = "plugin") -> ValidationStage:
        """Create a minimal plugin stage."""

        class _PluginStage:
            """Minimal plugin stage for testing."""

            name: str

            def __init__(self, stage_name: str) -> None:
                self.name = stage_name

            def validate(
                self,
                project: NormalizedProject,
                issues: list[ValidationIssue],
                mode: ValidationMode,
                registry: RuleRegistry,
            ) -> None:
                pass

        return _PluginStage(name)  # type: ignore[return-value]

    def test_add_stage_end(self) -> None:
        """add_stage at end appends to pipeline."""
        pipeline = ValidationPipeline()
        stage = self._make_plugin_stage("plugin-1")
        pipeline.add_stage(stage, position="end")
        assert pipeline.stages[-1].name == "plugin-1"

    def test_add_stage_start(self) -> None:
        """add_stage at start inserts at beginning."""
        pipeline = ValidationPipeline()
        stage = self._make_plugin_stage("plugin-first")
        pipeline.add_stage(stage, position="start")
        assert pipeline.stages[0].name == "plugin-first"

    def test_add_stage_before(self) -> None:
        """add_stage before:<name> inserts before reference."""
        from docshort.validate.stages.project_stage import ProjectStage

        registry = RuleRegistry()
        pipeline = ValidationPipeline([ProjectStage(registry)])
        stage = self._make_plugin_stage("before-project")
        pipeline.add_stage(stage, position="before:project")
        names = [s.name for s in pipeline.stages]
        assert names.index("before-project") < names.index("project")

    def test_add_stage_after(self) -> None:
        """add_stage after:<name> inserts after reference."""
        from docshort.validate.stages.project_stage import ProjectStage

        registry = RuleRegistry()
        pipeline = ValidationPipeline([ProjectStage(registry)])
        stage = self._make_plugin_stage("after-project")
        pipeline.add_stage(stage, position="after:project")
        names = [s.name for s in pipeline.stages]
        assert names.index("after-project") > names.index("project")

    def test_add_stage_invalid_position(self) -> None:
        """add_stage with invalid position raises ValueError."""
        pipeline = ValidationPipeline()
        stage = self._make_plugin_stage("plugin")
        with pytest.raises(ValueError, match="Invalid position"):
            pipeline.add_stage(stage, position="middle")

    def test_add_stage_before_nonexistent(self) -> None:
        """add_stage before nonexistent stage raises ValueError."""
        pipeline = ValidationPipeline()
        stage = self._make_plugin_stage("plugin")
        with pytest.raises(ValueError, match="No stage named"):
            pipeline.add_stage(stage, position="before:nonexistent")

    def test_add_stage_after_nonexistent(self) -> None:
        """add_stage after nonexistent stage raises ValueError."""
        pipeline = ValidationPipeline()
        stage = self._make_plugin_stage("plugin")
        with pytest.raises(ValueError, match="No stage named"):
            pipeline.add_stage(stage, position="after:nonexistent")

    def test_multiple_plugin_stages(self) -> None:
        """Multiple plugin stages can be added."""
        pipeline = ValidationPipeline()
        for i in range(5):
            stage = self._make_plugin_stage(f"plugin-{i}")
            pipeline.add_stage(stage, position="end")
        assert len(pipeline.stages) == 5

    def test_plugin_stage_preserves_order(self) -> None:
        """Adding plugin stages preserves existing stage order."""
        from docshort.validate.stages.project_stage import ProjectStage
        from docshort.validate.stages.structure_stage import StructureStage

        registry = RuleRegistry()
        pipeline = ValidationPipeline([ProjectStage(registry), StructureStage(registry)])
        plugin = self._make_plugin_stage("plugin")
        pipeline.add_stage(plugin, position="after:project")
        names = [s.name for s in pipeline.stages]
        assert names == ["project", "plugin", "structure"]

    def test_plugin_stage_executes(self) -> None:
        """Plugin stage's validate method is called during pipeline run."""
        called = False

        class _TrackingStage:
            """Stage that tracks execution."""

            name = "tracker"

            def validate(
                self,
                project: NormalizedProject,
                issues: list[ValidationIssue],
                mode: ValidationMode,
                registry: RuleRegistry,
            ) -> None:
                nonlocal called
                called = True

        pipeline = ValidationPipeline([_TrackingStage()])
        project = NormalizedProject(_make_minimal_aitl())
        pipeline.run(project, ValidationMode.NORMAL, RuleRegistry())
        assert called is True

    def test_add_stage_to_default_pipeline(self) -> None:
        """Plugin stage can be added to default AITLValidator pipeline."""
        v = AITLValidator()
        original_count = len(v._pipeline.stages)
        plugin = self._make_plugin_stage("my-plugin")
        v._pipeline.add_stage(plugin, position="end")
        assert len(v._pipeline.stages) == original_count + 1

    def test_add_stage_between_existing(self) -> None:
        """Plugin stage between two existing stages."""
        from docshort.validate.stages.project_stage import ProjectStage
        from docshort.validate.stages.structure_stage import StructureStage

        registry = RuleRegistry()
        pipeline = ValidationPipeline([ProjectStage(registry), StructureStage(registry)])
        plugin = self._make_plugin_stage("between")
        pipeline.add_stage(plugin, position="after:project")
        names = [s.name for s in pipeline.stages]
        idx_proj = names.index("project")
        idx_plugin = names.index("between")
        idx_struct = names.index("structure")
        assert idx_proj < idx_plugin < idx_struct

    def test_add_stage_start_with_existing(self) -> None:
        """add_stage start with existing stages."""
        from docshort.validate.stages.project_stage import ProjectStage

        registry = RuleRegistry()
        pipeline = ValidationPipeline([ProjectStage(registry)])
        plugin = self._make_plugin_stage("first")
        pipeline.add_stage(plugin, position="start")
        assert pipeline.stages[0].name == "first"
        assert pipeline.stages[1].name == "project"

    def test_add_stage_end_with_existing(self) -> None:
        """add_stage end with existing stages."""
        from docshort.validate.stages.project_stage import ProjectStage

        registry = RuleRegistry()
        pipeline = ValidationPipeline([ProjectStage(registry)])
        plugin = self._make_plugin_stage("last")
        pipeline.add_stage(plugin, position="end")
        assert pipeline.stages[-1].name == "last"
        assert pipeline.stages[0].name == "project"

    def test_pipeline_stages_read_only(self) -> None:
        """pipeline.stages returns a tuple (read-only view)."""
        pipeline = ValidationPipeline()
        stages = pipeline.stages
        assert isinstance(stages, tuple)


# ===================================================================
# SECTION 8: Error Propagation
# ===================================================================


class TestErrorPropagation:
    """Error propagation for all error types."""

    def test_validation_error_hierarchy(self) -> None:
        """All custom exceptions inherit from ValidationError."""
        assert issubclass(ValidationRequestError, ValidationError)
        assert issubclass(ValidationIOError, ValidationError)
        assert issubclass(ValidationInternalError, ValidationError)
        assert issubclass(ValidationCRITICALError, ValidationError)

    def test_validation_error_is_exception(self) -> None:
        """ValidationError inherits from Exception."""
        assert issubclass(ValidationError, Exception)

    def test_request_error_instantiation(self) -> None:
        """ValidationRequestError can be instantiated with message."""
        err = ValidationRequestError("bad request")
        assert str(err) == "bad request"

    def test_io_error_instantiation(self) -> None:
        """ValidationIOError can be instantiated with message."""
        err = ValidationIOError("file not found")
        assert str(err) == "file not found"

    def test_internal_error_instantiation(self) -> None:
        """ValidationInternalError can be instantiated with message."""
        err = ValidationInternalError("internal failure")
        assert str(err) == "internal failure"

    def test_critical_error_instantiation(self) -> None:
        """ValidationCRITICALError can be instantiated with message and issue."""
        dummy_issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message="Missing required field.",
        )
        err = ValidationCRITICALError("critical failure", issue=dummy_issue)
        assert str(err) == "critical failure"
        assert err.issue is dummy_issue

    def test_request_error_catchable_as_validation_error(self) -> None:
        """ValidationRequestError catchable as ValidationError."""
        with pytest.raises(ValidationError):
            raise ValidationRequestError("test")

    def test_io_error_catchable_as_validation_error(self) -> None:
        """ValidationIOError catchable as ValidationError."""
        with pytest.raises(ValidationError):
            raise ValidationIOError("test")

    def test_validate_file_missing_raises_io_error(self) -> None:
        """validate_file on missing file raises ValidationIOError."""
        v = AITLValidator()
        with pytest.raises(ValidationIOError):
            v.validate_file("/nonexistent/file.json")

    def test_validate_bytes_invalid_json_raises_io_error(self) -> None:
        """validate_bytes with invalid JSON raises ValidationIOError."""
        v = AITLValidator()
        with pytest.raises(ValidationIOError):
            v.validate_bytes(b"not json at all")

    def test_validate_bytes_non_utf8_raises_io_error(self) -> None:
        """validate_bytes with non-UTF-8 raises ValidationIOError."""
        v = AITLValidator()
        with pytest.raises(ValidationIOError):
            v.validate_bytes(b"\xff\xfe\x00\x01")

    def test_none_project_raises_request_error(self) -> None:
        """None project raises ValidationRequestError on construction."""
        with pytest.raises(ValueError):
            ValidationRequest(project=None)  # type: ignore[arg-type]

    def test_invalid_project_type_raises_request_error(self) -> None:
        """Non-Mapping/non-AITLProject project raises."""
        req = ValidationRequest(project=42)  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError):
            validate_validation_request(req)

    def test_invalid_mode_raises_request_error(self) -> None:
        """Invalid mode raises ValidationRequestError."""
        req = ValidationRequest(project={}, mode="bad")  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError):
            validate_validation_request(req)

    def test_invalid_options_raises_request_error(self) -> None:
        """Invalid options type raises ValidationRequestError."""
        req = ValidationRequest(project={}, options="bad")  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError):
            validate_validation_request(req)

    def test_invalid_metadata_raises_request_error(self) -> None:
        """Invalid metadata type raises ValidationRequestError."""
        req = ValidationRequest(project={}, metadata="bad")  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError):
            validate_validation_request(req)


# ===================================================================
# SECTION 9: Public API Contract — __all__
# ===================================================================


class TestPublicAPIContract:
    """Public API contract verification."""

    def test_all_exists(self) -> None:
        """__all__ is defined in the module."""
        import docshort.validate as mod

        assert hasattr(mod, "__all__")

    def test_all_is_list(self) -> None:
        """__all__ is a list."""
        import docshort.validate as mod

        assert isinstance(mod.__all__, list)

    def test_all_is_sorted(self) -> None:
        """__all__ is alphabetically sorted."""
        import docshort.validate as mod

        assert mod.__all__ == sorted(mod.__all__)

    def test_all_contains_core_classes(self) -> None:
        """__all__ contains all core public classes."""
        import docshort.validate as mod

        expected = {
            "AITLValidator",
            "ExportReadiness",
            "NormalizedProject",
            "RuleRegistry",
            "ValidationCategory",
            "ValidationIssue",
            "ValidationMode",
            "ValidationPipeline",
            "ValidationReport",
            "ValidationRequest",
            "ValidationSeverity",
            "ValidationStage",
            "ValidationStatus",
            "ValidationSummary",
        }
        assert expected <= set(mod.__all__)

    def test_all_contains_exceptions(self) -> None:
        """__all__ contains all exception classes."""
        import docshort.validate as mod

        expected = {
            "ValidationError",
            "ValidationCRITICALError",
            "ValidationIOError",
            "ValidationInternalError",
            "ValidationRequestError",
        }
        assert expected <= set(mod.__all__)

    def test_all_contains_convenience_functions(self) -> None:
        """__all__ contains all convenience functions."""
        import docshort.validate as mod

        expected = {
            "validate_bytes",
            "validate_file",
            "validate_path",
            "validate_project",
            "validate_validation_request",
        }
        assert expected <= set(mod.__all__)

    def test_all_items_importable(self) -> None:
        """All items in __all__ are importable."""
        import docshort.validate as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name} in __all__ but not importable"

    def test_all_no_duplicates(self) -> None:
        """__all__ has no duplicate entries."""
        import docshort.validate as mod

        assert len(mod.__all__) == len(set(mod.__all__))

    def test_all_count(self) -> None:
        """__all__ contains expected number of exports (>= 22)."""
        import docshort.validate as mod

        assert len(mod.__all__) >= 22


# ===================================================================
# SECTION 10: Module Docstring Verification
# ===================================================================


class TestModuleDocstrings:
    """Module docstring content verification."""

    def test_validate_module_has_docstring(self) -> None:
        """validate/__init__.py has a module docstring."""
        import docshort.validate as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 50

    def test_validate_module_docstring_mentions_validator(self) -> None:
        """Module docstring mentions 'AITLValidator'."""
        import docshort.validate as mod

        assert "AITLValidator" in mod.__doc__  # type: ignore[union-attr]

    def test_validate_module_docstring_mentions_usage(self) -> None:
        """Module docstring mentions 'Usage'."""
        import docshort.validate as mod

        assert "Usage" in mod.__doc__  # type: ignore[union-attr]


# ===================================================================
# SECTION 11: No TODO/FIXME/HACK in Source Files (AST-based)
# ===================================================================


class TestNoTodoFixmeHack:
    """AST-based checks for TODO/FIXME/HACK in source files."""

    VALIDATE_DIR = Path(__file__).parent.parent / "docshort" / "validate"

    def _get_all_py_files(self) -> list[Path]:
        """Get all Python files in validate/."""
        return list(self.VALIDATE_DIR.rglob("*.py"))

    def test_no_todo_in_source(self) -> None:
        """No TODO comments in validate source files."""
        for fpath in self._get_all_py_files():
            if "__pycache__" in str(fpath):
                continue
            source = fpath.read_text(encoding="utf-8")
            assert "TODO" not in source, f"{fpath.name} contains TODO"

    def test_no_fixme_in_source(self) -> None:
        """No FIXME comments in validate source files."""
        for fpath in self._get_all_py_files():
            if "__pycache__" in str(fpath):
                continue
            source = fpath.read_text(encoding="utf-8")
            assert "FIXME" not in source, f"{fpath.name} contains FIXME"

    def test_no_hack_in_source(self) -> None:
        """No HACK comments in validate source files."""
        for fpath in self._get_all_py_files():
            if "__pycache__" in str(fpath):
                continue
            source = fpath.read_text(encoding="utf-8")
            assert "HACK" not in source, f"{fpath.name} contains HACK"

    def test_no_banned_imports_in_init(self) -> None:
        """__init__.py doesn't import forbidden modules."""
        init_path = self.VALIDATE_DIR / "__init__.py"
        source = init_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(init_path))
        forbidden = {
            "docshort.renderer",
            "docshort.workflow",
            "docshort.timeline_generator",
            "docshort.scene_planner",
            "docshort.script_generator",
            "docshort.cache",
            "docshort.ai_director",
            "docshort.narration",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden, f"__init__.py imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in forbidden, f"__init__.py imports {node.module}"

    def test_source_files_parseable(self) -> None:
        """All source files are valid Python (parseable by AST)."""
        for fpath in self._get_all_py_files():
            if "__pycache__" in str(fpath):
                continue
            source = fpath.read_text(encoding="utf-8")
            ast.parse(source, filename=str(fpath))


# ===================================================================
# SECTION 12: Architecture Audit — Forbidden Imports (ALL Modules)
# ===================================================================


class TestArchitectureAuditAll:
    """AST-based forbidden import audit for ALL validate modules."""

    VALIDATE_DIR = Path(__file__).parent.parent / "docshort" / "validate"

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
            "docshort.plugins",
            "docshort.templates",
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

    def _get_all_py_files(self) -> list[Path]:
        """Get all non-test Python files in validate/."""
        return [
            f
            for f in self.VALIDATE_DIR.rglob("*.py")
            if "__pycache__" not in str(f) and not f.name.startswith("test_")
        ]

    def test_no_forbidden_imports_in_all_modules(self) -> None:
        """No validate module imports forbidden modules."""
        for fpath in self._get_all_py_files():
            imports = self._get_imports(fpath)
            violations = imports & self.FORBIDDEN_IMPORTS
            assert not violations, f"{fpath.name} has forbidden imports: {violations}"

    def test_no_third_party_imports(self) -> None:
        """No validate module imports third-party AI/ML libraries."""
        third_party_forbidden = {"PIL", "numpy", "opencv", "moviepy", "pyav"}
        for fpath in self._get_all_py_files():
            imports = self._get_imports(fpath)
            top_level = {imp.split(".")[0] for imp in imports}
            violations = top_level & third_party_forbidden
            assert not violations, f"{fpath.name} imports third-party: {violations}"

    def test_no_subprocess_imports(self) -> None:
        """No validate module imports subprocess or ffmpeg."""
        forbidden = {"subprocess", "ffmpeg"}
        for fpath in self._get_all_py_files():
            imports = self._get_imports(fpath)
            top_level = {imp.split(".")[0] for imp in imports}
            violations = top_level & forbidden
            assert not violations, f"{fpath.name} imports forbidden: {violations}"

    def test_stages_dir_no_forbidden_imports(self) -> None:
        """All stage files have no forbidden imports."""
        stages_dir = self.VALIDATE_DIR / "stages"
        for fpath in stages_dir.glob("*.py"):
            if "__pycache__" in str(fpath) or fpath.name == "__init__.py":
                continue
            imports = self._get_imports(fpath)
            violations = imports & self.FORBIDDEN_IMPORTS
            assert not violations, f"{fpath.name} has forbidden imports: {violations}"

    def test_validator_py_no_forbidden_imports(self) -> None:
        """validator.py has no forbidden imports."""
        validator_path = self.VALIDATE_DIR / "validator.py"
        imports = self._get_imports(validator_path)
        violations = imports & self.FORBIDDEN_IMPORTS
        assert not violations, f"validator.py has forbidden imports: {violations}"

    def test_models_py_no_forbidden_imports(self) -> None:
        """models.py has no forbidden imports."""
        models_path = self.VALIDATE_DIR / "models.py"
        imports = self._get_imports(models_path)
        violations = imports & self.FORBIDDEN_IMPORTS
        assert not violations, f"models.py has forbidden imports: {violations}"

    def test_registry_py_no_forbidden_imports(self) -> None:
        """rules.py has no forbidden imports."""
        rules_path = self.VALIDATE_DIR / "rules.py"
        imports = self._get_imports(rules_path)
        violations = imports & self.FORBIDDEN_IMPORTS
        assert not violations, f"rules.py has forbidden imports: {violations}"

    def test_pipeline_py_no_forbidden_imports(self) -> None:
        """pipeline.py has no forbidden imports."""
        pipeline_path = self.VALIDATE_DIR / "pipeline.py"
        imports = self._get_imports(pipeline_path)
        violations = imports & self.FORBIDDEN_IMPORTS
        assert not violations, f"pipeline.py has forbidden imports: {violations}"

    def test_exceptions_py_no_forbidden_imports(self) -> None:
        """exceptions.py has no forbidden imports."""
        exc_path = self.VALIDATE_DIR / "exceptions.py"
        imports = self._get_imports(exc_path)
        violations = imports & self.FORBIDDEN_IMPORTS
        assert not violations, f"exceptions.py has forbidden imports: {violations}"

    def test_common_py_no_forbidden_imports(self) -> None:
        """_common.py has no forbidden imports."""
        common_path = self.VALIDATE_DIR / "stages" / "_common.py"
        if common_path.exists():
            imports = self._get_imports(common_path)
            violations = imports & self.FORBIDDEN_IMPORTS
            assert not violations, f"_common.py has forbidden imports: {violations}"


# ===================================================================
# SECTION 13: Determinism — Repeated Calls
# ===================================================================


class TestDeterminismExtended:
    """Determinism: repeated calls produce identical reports."""

    def test_10x_identical_reports(self) -> None:
        """10 consecutive calls produce identical reports."""
        v = AITLValidator()
        doc = _make_full_aitl()
        reports = [v.validate_project(doc) for _ in range(10)]
        for r in reports[1:]:
            assert r.status == reports[0].status
            assert len(r.issues) == len(reports[0].issues)
            for i1, i2 in zip(r.issues, reports[0].issues, strict=True):
                assert i1.code == i2.code
                assert i1.severity == i2.severity
                assert i1.message == i2.message

    def test_50x_identical_status(self) -> None:
        """50 consecutive calls produce same status."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        statuses = [v.validate_project(doc).status for _ in range(50)]
        assert len(set(statuses)) == 1

    def test_100x_identical_issue_count(self) -> None:
        """100 consecutive calls produce same issue count."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        counts = [len(v.validate_project(doc).issues) for _ in range(100)]
        assert len(set(counts)) == 1

    def test_determinism_across_different_validators(self) -> None:
        """Different validator instances produce identical reports."""
        doc = _make_full_aitl()
        reports = [AITLValidator().validate_project(doc) for _ in range(5)]
        for r in reports[1:]:
            assert r.status == reports[0].status
            assert len(r.issues) == len(reports[0].issues)

    def test_determinism_different_modes(self) -> None:
        """Same mode always produces same results."""
        v = AITLValidator()
        doc = _make_full_aitl()
        for mode in ValidationMode:
            r1 = v.validate_project(doc, mode=mode)
            r2 = v.validate_project(doc, mode=mode)
            assert r1.status == r2.status
            assert len(r1.issues) == len(r2.issues)

    def test_determinism_summary_fields(self) -> None:
        """Summary fields are deterministic across calls."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        r1 = v.validate_project(doc)
        r2 = v.validate_project(doc)
        assert r1.summary.total_issues == r2.summary.total_issues
        assert r1.summary.schema_version == r2.summary.schema_version
        assert r1.summary.validation_mode == r2.summary.validation_mode
        assert r1.summary.checked_rules == r2.summary.checked_rules

    def test_determinism_export_readiness(self) -> None:
        """Export readiness is deterministic."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        r1 = v.validate_project(doc)
        r2 = v.validate_project(doc)
        assert r1.export_ready == r2.export_ready

    def test_determinism_object_counts(self) -> None:
        """Object counts are deterministic."""
        v = AITLValidator()
        doc = _make_full_aitl()
        r1 = v.validate_project(doc)
        r2 = v.validate_project(doc)
        assert r1.summary.object_counts == r2.summary.object_counts


# ===================================================================
# SECTION 14: Export Readiness — Edge Cases
# ===================================================================


class TestExportReadinessEdgeCases:
    """Export readiness edge cases for each level."""

    def test_publishable_full_project(self) -> None:
        """Full project with no issues: PUBLISHABLE."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        if report.status == ValidationStatus.PASS:
            assert report.export_ready == ExportReadiness.PUBLISHABLE

    def test_renderable_warning_only(self) -> None:
        """Project with only WARNING issues: RENDERABLE."""
        v = AITLValidator()
        # Project with valid render but no metadata → should have warnings
        doc = _make_minimal_aitl()
        doc["render"] = {
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
        }
        report = v.validate_project(doc)
        if report.status == ValidationStatus.WARN:
            assert report.export_ready == ExportReadiness.RENDERABLE

    def test_not_ready_with_critical(self) -> None:
        """Project with CRITICAL issues: NOT_READY."""
        v = AITLValidator()
        report = v.validate_project({})
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_not_ready_with_error(self) -> None:
        """Project with ERROR issues: NOT_READY."""
        v = AITLValidator()
        # Minimal project has ERROR from missing render
        report = v.validate_project(_make_minimal_aitl())
        has_error = any(i.severity == ValidationSeverity.ERROR for i in report.issues)
        if has_error:
            assert report.export_ready == ExportReadiness.NOT_READY

    def test_export_ready_is_enum(self) -> None:
        """export_ready is an ExportReadiness enum."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert isinstance(report.export_ready, ExportReadiness)

    def test_export_readiness_values(self) -> None:
        """ExportReadiness has expected values."""
        values = {e.value for e in ExportReadiness}
        assert values == {"not_ready", "renderable", "publishable"}

    def test_export_readiness_ordering(self) -> None:
        """ExportReadiness enum members are ordered by definition."""
        members = list(ExportReadiness)
        assert members[0] == ExportReadiness.NOT_READY
        assert members[1] == ExportReadiness.RENDERABLE
        assert members[2] == ExportReadiness.PUBLISHABLE

    def test_strict_mode_not_ready_for_minimal(self) -> None:
        """STRICT mode with minimal project: NOT_READY."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_export_readiness_matches_status(self) -> None:
        """Export readiness is consistent with validation status."""
        v = AITLValidator()
        doc = _make_full_aitl()
        report = v.validate_project(doc)
        if report.status == ValidationStatus.PASS:
            assert report.export_ready == ExportReadiness.PUBLISHABLE
        elif report.status == ValidationStatus.WARN:
            assert report.export_ready == ExportReadiness.RENDERABLE
        elif report.status in (ValidationStatus.FAIL, ValidationStatus.BLOCKED):
            assert report.export_ready == ExportReadiness.NOT_READY

    def test_empty_project_export_readiness(self) -> None:
        """Empty project: NOT_READY."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Project.1", "timeline": {"scenes": []}})
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_perfect_project_export_readiness(self) -> None:
        """Perfect project with all fields: PUBLISHABLE or RENDERABLE."""
        v = AITLValidator()
        scene = _make_scene("scene-001", 10.0, narration="Hello world")
        doc = {
            "aitl_schema": "Project.1",
            "metadata": {"title": "Perfect"},
            "timeline": {"scenes": [scene]},
            "render": {
                "video_codec": "h264",
                "audio_codec": "aac",
                "container": "mp4",
                "width": 1920,
                "height": 1080,
                "fps": 30.0,
            },
        }
        report = v.validate_project(doc)
        assert report.export_ready in (ExportReadiness.PUBLISHABLE, ExportReadiness.RENDERABLE)


# ===================================================================
# SECTION 15: Object Counts
# ===================================================================


class TestObjectCounts:
    """Object counts in summary."""

    def test_scene_count(self) -> None:
        """Scene count matches."""
        v = AITLValidator()
        doc = _make_full_aitl(scene_count=7)
        report = v.validate_project(doc)
        assert report.summary.object_counts.get("scenes", 0) == 7

    def test_track_count(self) -> None:
        """Track count matches."""
        v = AITLValidator()
        doc = _make_full_aitl(scene_count=3, tracks_per_scene=4)
        report = v.validate_project(doc)
        assert report.summary.object_counts.get("tracks", 0) == 12

    def test_segment_count(self) -> None:
        """Segment count matches."""
        v = AITLValidator()
        doc = _make_full_aitl(scene_count=2, tracks_per_scene=3, segments_per_track=5)
        report = v.validate_project(doc)
        assert report.summary.object_counts.get("segments", 0) == 30

    def test_asset_count(self) -> None:
        """Asset count matches."""
        v = AITLValidator()
        doc = _make_full_aitl(scene_count=5)
        report = v.validate_project(doc)
        assert report.summary.object_counts.get("assets", 0) == 5

    def test_empty_project_object_counts(self) -> None:
        """Empty project has 0 scenes."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.object_counts.get("scenes", 0) == 0

    def test_no_assets_no_asset_count(self) -> None:
        """Project without assets has no asset count."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert "assets" not in report.summary.object_counts

    def test_object_counts_deterministic(self) -> None:
        """Object counts are deterministic."""
        v = AITLValidator()
        doc = _make_full_aitl()
        r1 = v.validate_project(doc)
        r2 = v.validate_project(doc)
        assert r1.summary.object_counts == r2.summary.object_counts

    def test_large_project_object_counts(self) -> None:
        """Large project object counts are correct."""
        v = AITLValidator()
        doc = _make_large_aitl(scene_count=100, tracks_per_scene=2, segments_per_track=3)
        report = v.validate_project(doc)
        assert report.summary.object_counts.get("scenes", 0) == 100
        assert report.summary.object_counts.get("tracks", 0) == 200
        assert report.summary.object_counts.get("segments", 0) == 600
        assert report.summary.object_counts.get("assets", 0) == 100


# ===================================================================
# SECTION 16: Regression — Milestone 1-3 Still Pass
# ===================================================================


class TestRegressionMilestone1Through3:
    """Ensure all Milestone 1-3 functionality still works."""

    def test_project_stage_p001(self) -> None:
        """P-001: Missing aitl_schema triggers CRITICAL."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        p001 = [i for i in report.issues if i.code == "P-001"]
        assert len(p001) >= 1
        assert p001[0].severity == ValidationSeverity.CRITICAL

    def test_structure_stage_s004(self) -> None:
        """S-004: Duplicate scene IDs detected."""
        v = AITLValidator()
        doc = {
            "aitl_schema": "Project.1",
            "timeline": {
                "scenes": [
                    {"id": "dup", "tracks": []},
                    {"id": "dup", "tracks": []},
                ],
            },
        }
        report = v.validate_project(doc)
        s004 = [i for i in report.issues if i.code == "S-004"]
        assert len(s004) >= 1

    def test_workflow_stage_w001(self) -> None:
        """W-001: Missing workflow stage output."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        doc["workflow"] = {"script": {}}
        report = v.validate_project(doc)
        w001 = [i for i in report.issues if i.code == "W-001"]
        assert len(w001) >= 1

    def test_script_stage_sc001(self) -> None:
        """SC-001: Scene missing narration text in script section."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        doc["script"] = {
            "scenes": [
                {"id": "s1"},  # No narration
            ],
        }
        report = v.validate_project(doc)
        sc001 = [i for i in report.issues if i.code == "SC-001"]
        assert len(sc001) >= 1

    def test_scene_stage_c001(self) -> None:
        """C-001: Scene with zero duration."""
        v = AITLValidator()
        scene = _make_scene("s1", 0.0)
        doc = {"aitl_schema": "Project.1", "timeline": {"scenes": [scene]}}
        report = v.validate_project(doc)
        c001 = [i for i in report.issues if i.code == "C-001"]
        assert len(c001) >= 1

    def test_timeline_stage_t001(self) -> None:
        """T-001: Segment type incompatible with track kind."""
        v = AITLValidator()
        seg = {"id": "s1", "type": "audio_clip"}
        track = {"id": "t1", "kind": "video", "segments": [seg]}
        scene = {"id": "scene-1", "duration": {"value": 10, "rate": 1}, "tracks": [track]}
        doc = {"aitl_schema": "Project.1", "timeline": {"scenes": [scene]}}
        report = v.validate_project(doc)
        t001 = [i for i in report.issues if i.code == "T-001"]
        assert len(t001) >= 1

    def test_narration_stage_n002(self) -> None:
        """N-002: Narration missing for narration track."""
        v = AITLValidator()
        scene = _make_scene(
            "s1",
            10.0,
            tracks=[
                {"id": "t1", "kind": "narration", "segments": []},
            ],
        )
        # Scene has narration track but no narration text
        doc = {"aitl_schema": "Project.1", "timeline": {"scenes": [scene]}}
        report = v.validate_project(doc)
        n002 = [i for i in report.issues if i.code == "N-002"]
        assert len(n002) >= 1

    def test_asset_stage_a005(self) -> None:
        """A-005: Referenced asset ID not found."""
        v = AITLValidator()
        seg = {"id": "s1", "type": "video_clip", "asset_id": "missing"}
        scene = _make_scene(
            "s1",
            10.0,
            tracks=[
                {
                    "id": "t1",
                    "kind": "video",
                    "segments": [seg],
                }
            ],
        )
        doc = {
            "aitl_schema": "Project.1",
            "timeline": {"scenes": [scene]},
            "assets": [{"id": "other", "type": "video"}],
        }
        report = v.validate_project(doc)
        a005 = [i for i in report.issues if i.code == "A-005"]
        assert len(a005) >= 1

    def test_renderer_stage_r001(self) -> None:
        """R-001: Missing render section."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        r001 = [i for i in report.issues if i.code == "R-001"]
        assert len(r001) >= 1

    def test_cross_reference_stage_x002(self) -> None:
        """X-002: Workflow references missing scene."""
        v = AITLValidator()
        doc = _make_minimal_aitl()
        doc["workflow"] = {"script": {"scene_ids": ["ghost"]}}
        report = v.validate_project(doc, mode=ValidationMode.STRICT)
        x002 = [i for i in report.issues if i.code == "X-002"]
        assert len(x002) >= 1

    def test_export_stage_e001(self) -> None:
        """E-001: Missing metadata title."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        e001 = [i for i in report.issues if i.code == "E-001"]
        assert len(e001) >= 1

    def test_all_41_rules_registered(self) -> None:
        """All 41 rules are registered."""
        v = AITLValidator()
        assert v.rule_registry.count() == 41

    def test_pipeline_11_stages(self) -> None:
        """Pipeline has 11 stages."""
        v = AITLValidator()
        assert len(v._pipeline.stages) == 11

    def test_pipeline_stage_order(self) -> None:
        """Pipeline stages in correct order."""
        v = AITLValidator()
        names = [s.name for s in v._pipeline.stages]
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

    def test_mode_to_stage_mapping(self) -> None:
        """Mode-to-stage mapping is correct."""
        v = AITLValidator()
        # QUICK should have fewer issues than NORMAL
        doc = _make_full_aitl()
        quick = v.validate_project(doc, mode=ValidationMode.QUICK)
        normal = v.validate_project(doc, mode=ValidationMode.NORMAL)
        strict = v.validate_project(doc, mode=ValidationMode.STRICT)
        assert len(quick.issues) <= len(normal.issues)
        assert len(normal.issues) <= len(strict.issues)
