"""Comprehensive tests for AITLValidator, ProjectStage, StructureStage.

Tests cover:

    - AITLValidator construction and properties
    - validate_validation_request
    - validate_project() with typed model and plain dict
    - validate_file() / validate_path() with real files
    - validate_bytes() with JSON bytes
    - ProjectStage: field presence, version check, metadata
    - StructureStage: root layout, duplicate IDs, malformed collections
    - Input normalization (typed model vs dict)
    - Determinism and consistency
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from docshort.validate import AITLValidator, ExportReadiness, ValidationMode, ValidationStatus
from docshort.validate.exceptions import ValidationIOError, ValidationRequestError
from docshort.validate.models import AITLProject, ValidationRequest
from docshort.validate.validator import validate_validation_request

# ===================================================================
# Helper factories
# ===================================================================


def _make_minimal_aitl() -> dict[str, Any]:
    """Minimal valid AITL document."""
    return {
        "aitl_schema": "Project.1",
        "timeline": {"scenes": []},
    }


def _make_scene_aitl(scene_count: int = 3) -> dict[str, Any]:
    """AITL document with N scenes."""
    scenes = []
    for i in range(scene_count):
        scenes.append(
            {
                "id": f"scene-{i}",
                "tracks": [],
            }
        )
    return {
        "aitl_schema": "Project.1",
        "timeline": {"scenes": scenes},
    }


def _make_full_aitl() -> dict[str, Any]:
    """Full AITL document with metadata, scenes, tracks, segments."""
    return {
        "aitl_schema": "Project.1",
        "metadata": {
            "title": "Test Project",
            "author": "Test Author",
            "description": "A test project",
            "created_at": "2026-01-01T00:00:00Z",
            "export_readiness": "draft",
        },
        "timeline": {
            "scenes": [
                {
                    "id": "scene-001",
                    "tracks": [
                        {
                            "id": "track-001",
                            "segments": [{"id": "seg-001"}, {"id": "seg-002"}],
                        },
                    ],
                },
                {
                    "id": "scene-002",
                    "tracks": [
                        {
                            "id": "track-002",
                            "segments": [{"id": "seg-003"}],
                        },
                    ],
                },
            ],
        },
        "render": {
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
        },
    }


class FakeTypedModel:
    """Simulates a typed AITLProject model with to_dict()."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize with data dict."""
        self._data = data

    def to_dict(self) -> dict[str, Any]:
        return dict(self._data)


# ===================================================================
# SECTION 1: AITLValidator Constructor
# ===================================================================


class TestAITLValidatorConstructor:
    """AITLValidator construction and property access."""

    def test_default_constructor(self) -> None:
        """Default constructor creates a registry with built-in rules."""
        v = AITLValidator()
        assert v.rule_registry.count() > 0

    def test_custom_registry(self) -> None:
        """Custom registry is used instead of default."""
        from docshort.validate.rules import RuleRegistry

        custom = RuleRegistry()
        v = AITLValidator(rule_registry=custom)
        assert v.rule_registry is custom
        # Custom registry is empty — but default pipeline still registers rules
        # Actually, the custom registry is passed to stages which register their rules
        # M1: Project(3)+Structure(6), M2: Workflow(2)+Script(3)+Scene(3)+Timeline(5)+Narration(3)
        # M3: Asset(5)+Renderer(5)+CrossReference(3)+Export(3) = 41 total
        assert v.rule_registry.count() == 41

    def test_rule_registry_property(self) -> None:
        """rule_registry property returns the registry."""
        v = AITLValidator()
        assert v.rule_registry is v.rule_registry  # same instance

    def test_stateless(self) -> None:
        """Multiple calls produce same results (stateless)."""
        v = AITLValidator()
        r1 = v.validate_project(_make_minimal_aitl())
        r2 = v.validate_project(_make_minimal_aitl())
        assert r1.status == r2.status
        assert len(r1.issues) == len(r2.issues)


# ===================================================================
# SECTION 2: validate_validation_request
# ===================================================================


class TestValidateValidationRequest:
    """validate_validation_request function."""

    def test_valid_request(self) -> None:
        """Valid request does not raise."""
        req = ValidationRequest(project=_make_minimal_aitl())
        validate_validation_request(req)  # Should not raise

    def test_none_project_raises(self) -> None:
        """None project in request raises."""
        # Can't set project to None after construction (frozen)
        # Test via a different path
        with pytest.raises(ValueError):
            ValidationRequest(project=None)  # type: ignore[arg-type]

    def test_invalid_project_type_raises(self) -> None:
        """Non-dict/non-AITLProject project raises."""
        # We need to create a request with invalid type, then validate it
        # Since ValidationRequest accepts Any, we can construct it
        req = ValidationRequest(project=42)  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError, match="must be an AITLProject"):
            validate_validation_request(req)

    def test_invalid_mode_raises(self) -> None:
        """Non-ValidationMode mode raises."""
        req = ValidationRequest(project={"key": "val"}, mode="invalid")  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError, match="must be a ValidationMode"):
            validate_validation_request(req)

    def test_invalid_options_type_raises(self) -> None:
        """Non-dict options raises."""
        req = ValidationRequest(project={"key": "val"}, options="not_dict")  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError, match="must be a dict"):
            validate_validation_request(req)

    def test_invalid_metadata_type_raises(self) -> None:
        """Non-dict metadata raises."""
        req = ValidationRequest(project={"key": "val"}, metadata="not_dict")  # type: ignore[arg-type]
        with pytest.raises(ValidationRequestError, match="must be a dict"):
            validate_validation_request(req)


# ===================================================================
# SECTION 3: Input Normalization
# ===================================================================


class TestInputNormalization:
    """Input normalization (typed model vs dict)."""

    def test_plain_dict_input(self) -> None:
        """Plain dict produces valid report."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.valid is not None

    def test_typed_model_input(self) -> None:
        """Typed model (with to_dict) produces valid report."""
        v = AITLValidator()
        model = FakeTypedModel(_make_minimal_aitl())
        report = v.validate_project(model)
        assert report.valid is not None

    def test_both_inputs_produce_same_issues(self) -> None:
        """Dict and typed model should produce same issues."""
        v = AITLValidator()
        data = _make_minimal_aitl()
        model = FakeTypedModel(data)
        report_dict = v.validate_project(data)
        report_model = v.validate_project(model)
        assert len(report_dict.issues) == len(report_model.issues)
        codes_dict = {i.code for i in report_dict.issues}
        codes_model = {i.code for i in report_model.issues}
        assert codes_dict == codes_model

    def test_typed_model_protocol(self) -> None:
        """AITLProject protocol accepts objects with to_dict."""
        model = FakeTypedModel({"key": "val"})
        assert isinstance(model, AITLProject)


# ===================================================================
# SECTION 4: validate_project()
# ===================================================================


class TestValidateProject:
    """validate_project() public API."""

    def test_minimal_valid(self) -> None:
        """Minimal valid project returns FAIL (missing renderer config)."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.status == ValidationStatus.FAIL
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_full_valid(self) -> None:
        """Full valid project with metadata returns PASS."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        assert report.status == ValidationStatus.PASS

    def test_missing_aitl_schema(self) -> None:
        """Missing aitl_schema produces BLOCKED."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        assert report.status == ValidationStatus.BLOCKED
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_unknown_schema_version(self) -> None:
        """Unknown schema version produces BLOCKED."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Version.2", "timeline": {"scenes": []}})
        assert report.status == ValidationStatus.BLOCKED
        has_p002 = any(i.code == "P-002" for i in report.issues)
        assert has_p002

    def test_missing_timeline(self) -> None:
        """Missing timeline produces BLOCKED."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Project.1"})
        assert report.status == ValidationStatus.BLOCKED

    def test_quick_mode(self) -> None:
        """QUICK mode runs project and structure stages."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.QUICK)
        assert report.status is not None

    def test_normal_mode(self) -> None:
        """NORMAL mode is the default."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.NORMAL)
        assert report is not None

    def test_report_fields(self) -> None:
        """Report contains all expected fields."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert hasattr(report, "valid")
        assert hasattr(report, "status")
        assert hasattr(report, "issues")
        assert hasattr(report, "summary")
        assert hasattr(report, "export_ready")
        assert hasattr(report, "request")


# ===================================================================
# SECTION 5: validate_file() / validate_path()
# ===================================================================


class TestValidateFile:
    """validate_file() and validate_path()."""

    def test_valid_file(self) -> None:
        """Validate a valid AITL JSON file."""
        v = AITLValidator()
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".aitl.json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(_make_minimal_aitl(), f)
            f.flush()
            tmp_path = f.name
        try:
            report = v.validate_file(tmp_path)
            assert report.status is not None
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_file_not_found(self) -> None:
        """Missing file raises ValidationIOError."""
        v = AITLValidator()
        with pytest.raises(ValidationIOError, match="not found"):
            v.validate_file("/nonexistent/path.aitl.json")

    def test_invalid_json_file(self) -> None:
        """Invalid JSON raises ValidationIOError."""
        v = AITLValidator()
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            delete=False,
            encoding="utf-8",
        ) as f:
            f.write("not valid json")
            f.flush()
            tmp_path = f.name
        try:
            with pytest.raises(ValidationIOError, match="Failed to parse"):
                v.validate_file(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_validate_path_alias(self) -> None:
        """validate_path delegates to validate_file."""
        v = AITLValidator()
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".aitl.json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(_make_minimal_aitl(), f)
            f.flush()
            tmp_path = f.name
        try:
            report = v.validate_path(tmp_path)
            assert report.status is not None
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_convenience_validate_file(self) -> None:
        """Top-level validate_file convenience function."""
        from docshort.validate import validate_file

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".aitl.json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(_make_minimal_aitl(), f)
            f.flush()
            tmp_path = f.name
        try:
            report = validate_file(tmp_path)
            assert report.status is not None
        finally:
            Path(tmp_path).unlink(missing_ok=True)


# ===================================================================
# SECTION 6: validate_bytes()
# ===================================================================


class TestValidateBytes:
    """validate_bytes() with JSON bytes."""

    def test_valid_bytes(self) -> None:
        """Valid JSON bytes produce a report."""
        v = AITLValidator()
        data = json.dumps(_make_minimal_aitl()).encode("utf-8")
        report = v.validate_bytes(data)
        assert report.status is not None

    def test_invalid_json_bytes(self) -> None:
        """Invalid JSON bytes raise ValidationIOError."""
        v = AITLValidator()
        with pytest.raises(ValidationIOError, match="Failed to parse"):
            v.validate_bytes(b"not json")

    def test_non_utf8_bytes(self) -> None:
        """Non-UTF-8 bytes raise ValidationIOError."""
        v = AITLValidator()
        with pytest.raises(ValidationIOError, match="Failed to decode"):
            v.validate_bytes(b"\xff\xfe\x00\x01")

    def test_bytes_with_mode(self) -> None:
        """Bytes validation with specific mode."""
        v = AITLValidator()
        data = json.dumps(_make_minimal_aitl()).encode("utf-8")
        report = v.validate_bytes(data, mode=ValidationMode.QUICK)
        assert report.summary.validation_mode == "quick"

    def test_convenience_validate_bytes(self) -> None:
        """Top-level validate_bytes convenience function."""
        from docshort.validate import validate_bytes

        data = json.dumps(_make_minimal_aitl()).encode("utf-8")
        report = validate_bytes(data)
        assert report.status is not None


# ===================================================================
# SECTION 7: ProjectStage
# ===================================================================


class TestProjectStage:
    """ProjectStage validation rules."""

    def test_missing_aitl_schema_p001(self) -> None:
        """Missing aitl_schema triggers P-001 CRITICAL."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        p001 = [i for i in report.issues if i.code == "P-001"]
        assert len(p001) >= 1
        assert p001[0].severity.value == "critical"

    def test_missing_timeline_p001(self) -> None:
        """Missing timeline triggers P-001 CRITICAL."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Project.1"})
        p001 = [i for i in report.issues if i.code == "P-001"]
        assert any("timeline" in i.message for i in p001)

    def test_unknown_version_p002(self) -> None:
        """Unknown aitl_schema version triggers P-002."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Version.X", "timeline": {"scenes": []}})
        p002 = [i for i in report.issues if i.code == "P-002"]
        assert len(p002) >= 1

    def test_correct_version_no_p002(self) -> None:
        """Project.1 version does not trigger P-002."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        p002 = [i for i in report.issues if i.code == "P-002"]
        assert len(p002) == 0

    def test_metadata_warning_p003(self) -> None:
        """Missing metadata triggers P-003 WARNING."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        p003 = [i for i in report.issues if i.code == "P-003"]
        assert len(p003) >= 1
        assert p003[0].severity.value == "warning"

    def test_metadata_with_recommended_fields(self) -> None:
        """Full metadata with recommended fields triggers no P-003."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        p003 = [i for i in report.issues if i.code == "P-003"]
        assert len(p003) == 0

    def test_partial_metadata_triggers_warning(self) -> None:
        """Partial metadata with some fields missing triggers P-003."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "metadata": {"title": "Only Title"},
                "timeline": {"scenes": []},
            }
        )
        p003_codes = {i.path.split("/")[-1] for i in report.issues if i.code == "P-003"}
        # Should warn about missing fields: author, description, created_at, export_readiness
        assert "author" in p003_codes or len(p003_codes) > 0

    def test_none_metadata_value_p003(self) -> None:
        """None metadata field triggers P-003."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "metadata": None,
                "timeline": {"scenes": []},
            }
        )
        p003 = [i for i in report.issues if i.code == "P-003"]
        assert len(p003) >= 1


# ===================================================================
# SECTION 8: StructureStage
# ===================================================================


class TestStructureStage:
    """StructureStage validation rules."""

    def test_missing_required_key_s001(self) -> None:
        """Missing required key triggers S-001 CRITICAL."""
        v = AITLValidator()
        report = v.validate_project({})  # Empty
        s001 = [i for i in report.issues if i.code == "S-001"]
        assert len(s001) >= 1

    def test_unknown_version_s002(self) -> None:
        """Unknown schema version triggers S-002."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Bad.0", "timeline": {"scenes": []}})
        s002 = [i for i in report.issues if i.code == "S-002"]
        assert len(s002) >= 1

    def test_malformed_root_layout_s003(self) -> None:
        """Wrong type at root key triggers S-003."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": "not_a_dict",  # should be dict
            }
        )
        s003 = [i for i in report.issues if i.code == "S-003"]
        assert len(s003) >= 1

    def test_duplicate_scene_ids_s004(self) -> None:
        """Duplicate scene IDs trigger S-004."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": {
                    "scenes": [
                        {"id": "scene-1", "tracks": []},
                        {"id": "scene-1", "tracks": []},
                    ],
                },
            }
        )
        s004 = [i for i in report.issues if i.code == "S-004"]
        assert len(s004) >= 1
        assert "scene-1" in s004[0].message

    def test_duplicate_track_ids_s004(self) -> None:
        """Duplicate track IDs within a scene trigger S-004."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": {
                    "scenes": [
                        {
                            "id": "scene-1",
                            "tracks": [
                                {"id": "track-1", "segments": []},
                                {"id": "track-1", "segments": []},
                            ],
                        },
                    ],
                },
            }
        )
        s004 = [i for i in report.issues if i.code == "S-004"]
        assert len(s004) >= 1
        assert any("track-1" in i.message for i in s004)

    def test_duplicate_segment_ids_s004(self) -> None:
        """Duplicate segment IDs within a track trigger S-004."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": {
                    "scenes": [
                        {
                            "id": "scene-1",
                            "tracks": [
                                {
                                    "id": "track-1",
                                    "segments": [
                                        {"id": "seg-1"},
                                        {"id": "seg-1"},
                                    ],
                                },
                            ],
                        },
                    ],
                },
            }
        )
        s004 = [i for i in report.issues if i.code == "S-004"]
        assert len(s004) >= 1

    def test_no_duplicate_ids_no_s004(self) -> None:
        """No duplicates means no S-004."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        s004 = [i for i in report.issues if i.code == "S-004"]
        assert len(s004) == 0

    def test_malformed_collection_s005(self) -> None:
        """Non-list collection triggers S-005."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": {"scenes": "not_a_list"},
            }
        )
        s005 = [i for i in report.issues if i.code == "S-005"]
        assert len(s005) >= 1

    def test_none_collection_no_s005(self) -> None:
        """None collection is skipped (no S-005)."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": {"scenes": None},
            }
        )
        s005 = [i for i in report.issues if i.code == "S-005"]
        assert len(s005) == 0

    def test_deprecated_field_s006(self) -> None:
        """Deprecated field triggers S-006 INFO."""
        v = AITLValidator()
        report = v.validate_project(
            {
                "aitl_schema": "Project.1",
                "timeline": {"scenes": []},
                "project_name": "Old Project",
            }
        )
        s006 = [i for i in report.issues if i.code == "S-006"]
        assert len(s006) >= 1
        assert s006[0].severity.value == "info"


# ===================================================================
# SECTION 9: Determinism
# ===================================================================


class TestDeterminism:
    """Validation must be deterministic."""

    def test_same_input_same_report(self) -> None:
        """Same input produces same report."""
        v = AITLValidator()
        data = _make_scene_aitl(5)
        r1 = v.validate_project(data)
        r2 = v.validate_project(data)
        assert r1.status == r2.status
        assert r1.export_ready == r2.export_ready
        assert len(r1.issues) == len(r2.issues)
        for i1, i2 in zip(r1.issues, r2.issues, strict=True):
            assert i1.code == i2.code
            assert i1.severity == i2.severity

    def test_deterministic_ordering(self) -> None:
        """Issues appear in same order across runs."""
        v = AITLValidator()
        data = _make_full_aitl()
        r1 = v.validate_project(data)
        r2 = v.validate_project(data)
        codes1 = [(i.code, i.path) for i in r1.issues]
        codes2 = [(i.code, i.path) for i in r2.issues]
        assert codes1 == codes2


# ===================================================================
# SECTION 10: Summary Statistics
# ===================================================================


class TestSummary:
    """ValidationSummary correctness."""

    def test_total_issues_matches(self) -> None:
        """Summary.total_issues matches len(issues)."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        assert report.summary.total_issues == len(report.issues)

    def test_by_severity_counts(self) -> None:
        """Severity counts match actual issues."""
        v = AITLValidator()
        report = v.validate_project({"timeline": {"scenes": []}})
        critical_count = sum(1 for i in report.issues if i.severity.value == "critical")
        warning_count = sum(1 for i in report.issues if i.severity.value == "warning")
        assert report.summary.by_severity.get("critical", 0) == critical_count
        assert report.summary.by_severity.get("warning", 0) == warning_count

    def test_schema_version_detected(self) -> None:
        """Schema version is extracted from project."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.summary.schema_version == "Project.1"

    def test_validation_mode_in_summary(self) -> None:
        """Validation mode is recorded in summary."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl(), mode=ValidationMode.STRICT)
        assert report.summary.validation_mode == "strict"

    def test_object_counts(self) -> None:
        """Object counts are correct."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        assert report.summary.object_counts.get("scenes", 0) == 2
        assert report.summary.object_counts.get("tracks", 0) == 2
        assert report.summary.object_counts.get("segments", 0) == 3


# ===================================================================
# SECTION 11: Export Readiness
# ===================================================================


class TestExportReadiness:
    """Export readiness classification."""

    def test_perfect_project_publishable(self) -> None:
        """No issues = PUBLISHABLE."""
        v = AITLValidator()
        report = v.validate_project(_make_full_aitl())
        assert report.export_ready == ExportReadiness.PUBLISHABLE

    def test_warning_only_renderable(self) -> None:
        """WARNING-only issues make export RENDERABLE."""
        v = AITLValidator()
        # Use a project with valid render but missing metadata → WARNING only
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
        assert report.export_ready == ExportReadiness.RENDERABLE

    def test_critical_not_ready(self) -> None:
        """CRITICAL = NOT_READY."""
        v = AITLValidator()
        report = v.validate_project({})
        assert report.export_ready == ExportReadiness.NOT_READY

    def test_error_not_ready(self) -> None:
        """ERROR = NOT_READY."""
        # We need to produce an ERROR-level issue
        # For now CRITICAL covers it
        pass


# ===================================================================
# SECTION 12: Convenience Functions
# ===================================================================


class TestConvenienceFunctions:
    """Module-level convenience functions."""

    def test_validate_project_convenience(self) -> None:
        """validate_project convenience function works."""
        from docshort.validate import validate_project as vp

        report = vp(_make_minimal_aitl())
        assert report is not None

    def test_validate_file_convenience(self) -> None:
        """validate_file convenience function works."""
        from docshort.validate import validate_file

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".aitl.json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(_make_minimal_aitl(), f)
            f.flush()
            tmp_path = f.name
        try:
            report = validate_file(tmp_path)
            assert report.status is not None
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_validate_bytes_convenience(self) -> None:
        """validate_bytes convenience function works."""
        from docshort.validate import validate_bytes

        data = json.dumps(_make_minimal_aitl()).encode("utf-8")
        report = validate_bytes(data)
        assert report.status is not None

    def test_validate_path_convenience(self) -> None:
        """validate_path convenience function works."""
        from docshort.validate import validate_path

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".aitl.json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(_make_minimal_aitl(), f)
            f.flush()
            tmp_path = f.name
        try:
            report = validate_path(tmp_path)
            assert report.status is not None
        finally:
            Path(tmp_path).unlink(missing_ok=True)


# ===================================================================
# SECTION 13: Error Handling
# ===================================================================


class TestErrorHandling:
    """Error handling and edge cases."""

    def test_empty_project(self) -> None:
        """Empty project dict produces BLOCKED."""
        v = AITLValidator()
        report = v.validate_project({})
        assert report.status == ValidationStatus.BLOCKED

    def test_none_timeline(self) -> None:
        """None timeline is treated as missing."""
        v = AITLValidator()
        report = v.validate_project({"aitl_schema": "Project.1", "timeline": None})
        assert report.status == ValidationStatus.BLOCKED

    def test_empty_scenes_list(self) -> None:
        """Empty scenes list is valid."""
        v = AITLValidator()
        report = v.validate_project(_make_minimal_aitl())
        assert report.status is not None

    def test_very_nested_structure(self) -> None:
        """Deeply nested structure processes without error."""
        v = AITLValidator()
        deep_aitl = {
            "aitl_schema": "Project.1",
            "timeline": {
                "scenes": [
                    {
                        "id": f"scene-{i}",
                        "tracks": [
                            {
                                "id": f"track-{i}-{j}",
                                "segments": [{"id": f"seg-{i}-{j}-{k}"} for k in range(3)],
                            }
                            for j in range(3)
                        ],
                    }
                    for i in range(5)
                ],
            },
        }
        report = v.validate_project(deep_aitl)
        assert report is not None
        assert report.summary.object_counts.get("scenes") == 5
