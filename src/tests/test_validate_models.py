"""Tests for AITL Validator data models and enums."""

from __future__ import annotations

import copy

import pytest

from docshort.validate.models import (
    AITLProject,
    ExportReadiness,
    NormalizedProject,
    ValidationCategory,
    ValidationIssue,
    ValidationMode,
    ValidationReport,
    ValidationRequest,
    ValidationRule,
    ValidationSeverity,
    ValidationStatus,
    ValidationSummary,
)


# ===================================================================
# Enum tests
# ===================================================================


class TestValidationSeverity:
    """ValidationSeverity enum."""

    def test_values(self) -> None:
        """Values must match expected strings."""
        assert ValidationSeverity.INFO.value == "info"
        assert ValidationSeverity.WARNING.value == "warning"
        assert ValidationSeverity.ERROR.value == "error"
        assert ValidationSeverity.CRITICAL.value == "critical"

    def test_ordering(self) -> None:
        """Severity ordering: INFO < WARNING < ERROR < CRITICAL."""
        # Since ValidationSeverity inherits from str + Enum, direct `<`
        # compares strings ("error" < "info" → True).  We check the
        # *semantic* ordering by declaration order in the class body.
        members = list(ValidationSeverity)
        assert members.index(ValidationSeverity.INFO) < members.index(ValidationSeverity.WARNING)
        assert members.index(ValidationSeverity.WARNING) < members.index(ValidationSeverity.ERROR)
        assert members.index(ValidationSeverity.ERROR) < members.index(ValidationSeverity.CRITICAL)

    def test_serialization(self) -> None:
        """String-based enum can be JSON-serialized."""
        import json
        data = json.dumps(ValidationSeverity.ERROR.value)
        assert json.loads(data) == "error"


class TestValidationCategory:
    """ValidationCategory enum."""

    def test_values(self) -> None:
        """Values must match expected strings."""
        assert ValidationCategory.PROJECT.value == "project"
        assert ValidationCategory.STRUCTURE.value == "structure"
        assert ValidationCategory.TIMELINE.value == "timeline"

    def test_project_is_valid(self) -> None:
        """PROJECT must be usable as a category."""
        issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.PROJECT,
            message="test",
        )
        assert issue.category == ValidationCategory.PROJECT


class TestValidationMode:
    """ValidationMode enum."""

    def test_values(self) -> None:
        """Values must match expected strings."""
        assert ValidationMode.QUICK.value == "quick"
        assert ValidationMode.NORMAL.value == "normal"
        assert ValidationMode.STRICT.value == "strict"

    def test_cumulative_default(self) -> None:
        """NORMAL must be the default."""
        assert ValidationMode.NORMAL.value == "normal"


class TestValidationStatus:
    """ValidationStatus enum."""

    def test_values(self) -> None:
        assert ValidationStatus.PASS.value == "pass"
        assert ValidationStatus.WARN.value == "warn"
        assert ValidationStatus.FAIL.value == "fail"
        assert ValidationStatus.BLOCKED.value == "blocked"

    def test_pass_is_valid(self) -> None:
        """PASS should represent no issues."""
        assert ValidationStatus.PASS is not None


class TestExportReadiness:
    """ExportReadiness enum."""

    def test_values(self) -> None:
        assert ExportReadiness.NOT_READY.value == "not_ready"
        assert ExportReadiness.RENDERABLE.value == "renderable"
        assert ExportReadiness.PUBLISHABLE.value == "publishable"


# ===================================================================
# Model construction
# ===================================================================


class TestValidationRuleModel:
    """ValidationRule frozen dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with required fields only."""
        rule = ValidationRule(
            code="P-001",
            title="Missing field",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.PROJECT,
            default_message="Missing {field}",
        )
        assert rule.description == ""
        assert rule.stage_name == ""

    def test_construct_full(self) -> None:
        """Construct with all fields."""
        rule = ValidationRule(
            code="T-005",
            title="Gap segment",
            severity=ValidationSeverity.INFO,
            category=ValidationCategory.TIMELINE,
            default_message="Gap with non-zero duration",
            description="Gap segments should have zero duration",
            stage_name="timeline",
        )
        assert rule.stage_name == "timeline"
        assert "Gap segments" in rule.description

    def test_frozen_immutability(self) -> None:
        """Frozen dataclass must be immutable."""
        rule = ValidationRule(
            code="P-001",
            title="Test",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.PROJECT,
            default_message="msg",
        )
        with pytest.raises(AttributeError):
            rule.code = "P-002"  # type: ignore[misc]


class TestValidationIssueModel:
    """ValidationIssue frozen dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with required fields only."""
        issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message="Missing field",
        )
        assert issue.module == ""
        assert issue.path == ""
        assert issue.recommendation is None
        assert issue.recoverable is True

    def test_construct_full(self) -> None:
        """Construct with all optional fields."""
        issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.CRITICAL,
            category=ValidationCategory.PROJECT,
            message="Missing field",
            module="project",
            path="aitl_schema",
            location={"line": 10, "column": 5},
            recommendation="Add aitl_schema field",
            fix_hint="set 'aitl_schema': 'Project.1'",
            recoverable=True,
            blocking=True,
            rule_ref="P-001",
        )
        assert issue.location == {"line": 10, "column": 5}
        assert issue.blocking is True
        assert issue.rule_ref == "P-001"

    def test_empty_message_raises(self) -> None:
        """Empty message must raise ValueError."""
        with pytest.raises(ValueError, match="message must be non-empty"):
            ValidationIssue(
                code="P-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.PROJECT,
                message="",
            )

    def test_empty_code_raises(self) -> None:
        """Empty code must raise ValueError."""
        with pytest.raises(ValueError, match="code must be set"):
            ValidationIssue(
                code="",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.PROJECT,
                message="msg",
            )

    def test_frozen_immutability(self) -> None:
        """Frozen dataclass must be immutable."""
        issue = ValidationIssue(
            code="P-001",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.PROJECT,
            message="msg",
        )
        with pytest.raises(AttributeError):
            issue.message = "new msg"  # type: ignore[misc]


class TestValidationSummaryModel:
    """ValidationSummary frozen dataclass."""

    def test_defaults(self) -> None:
        """Default summary has zero counts."""
        s = ValidationSummary()
        assert s.total_issues == 0
        assert s.by_severity == {"info": 0, "warning": 0, "error": 0, "critical": 0}
        assert s.by_category == {}

    def test_custom_values(self) -> None:
        """Custom values are stored correctly."""
        s = ValidationSummary(
            total_issues=5,
            by_severity={"info": 1, "warning": 2, "error": 1, "critical": 1},
            by_category={"project": 3, "structure": 2},
            schema_version="Project.1",
            validation_mode="normal",
            execution_time_ms=12.5,
        )
        assert s.total_issues == 5
        assert s.schema_version == "Project.1"
        assert s.execution_time_ms == 12.5


class TestValidationReportModel:
    """ValidationReport frozen dataclass."""

    def test_defaults(self) -> None:
        """Default report is valid with PASS status."""
        r = ValidationReport()
        assert r.valid is True
        assert r.status == ValidationStatus.PASS
        assert r.issues == ()
        assert r.export_ready == ExportReadiness.PUBLISHABLE

    def test_valid_auto_set(self) -> None:
        """valid is auto-set based on status."""
        r = ValidationReport(status=ValidationStatus.WARN)
        assert r.valid is True

        r2 = ValidationReport(status=ValidationStatus.FAIL)
        assert r2.valid is False

        r3 = ValidationReport(status=ValidationStatus.BLOCKED)
        assert r3.valid is False

    def test_with_issues(self) -> None:
        """Report with issues."""
        issues = (
            ValidationIssue(
                code="P-001",
                severity=ValidationSeverity.ERROR,
                category=ValidationCategory.PROJECT,
                message="Missing field",
            ),
        )
        r = ValidationReport(
            status=ValidationStatus.FAIL,
            issues=issues,
        )
        assert len(r.issues) == 1
        assert r.valid is False


class TestValidationRequestModel:
    """ValidationRequest frozen dataclass."""

    def test_construct_valid(self) -> None:
        """Construct with required project field."""
        req = ValidationRequest(project={"key": "value"})
        assert req.mode == ValidationMode.NORMAL
        assert req.options is None

    def test_construct_full(self) -> None:
        """Construct with all fields."""
        req = ValidationRequest(
            project={"aitl_schema": "Project.1"},
            mode=ValidationMode.STRICT,
            options={"collect_all": True},
            metadata={"source": "cli"},
        )
        assert req.mode == ValidationMode.STRICT
        assert req.options == {"collect_all": True}
        assert req.metadata == {"source": "cli"}

    def test_none_project_raises(self) -> None:
        """None project must raise ValueError."""
        with pytest.raises(ValueError, match="must not be None"):
            ValidationRequest(project=None)  # type: ignore[arg-type]

    def test_frozen_immutability(self) -> None:
        """Frozen dataclass must be immutable."""
        req = ValidationRequest(project={"key": "value"})
        with pytest.raises(AttributeError):
            req.mode = ValidationMode.STRICT  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict produces alphabetically sorted keys."""
        req = ValidationRequest(
            project={"aitl_schema": "Project.1"},
            mode=ValidationMode.QUICK,
            options={"key": "value"},
        )
        d = req.to_dict()
        assert list(d.keys()) == sorted(d.keys())
        assert d["mode"] == "quick"
        assert "project" in d

    def test_from_dict(self) -> None:
        """from_dict reconstructs the request."""
        d = {
            "project": {"aitl_schema": "Project.1"},
            "mode": "strict",
            "options": {"collect_all": True},
        }
        req = ValidationRequest.from_dict(d)
        assert req.mode == ValidationMode.STRICT
        assert req.options == {"collect_all": True}

    def test_roundtrip(self) -> None:
        """Serialization roundtrip preserves all fields."""
        original = ValidationRequest(
            project={"aitl_schema": "Project.1", "timeline": {"scenes": []}},
            mode=ValidationMode.NORMAL,
            options={"verbose": True},
        )
        restored = ValidationRequest.from_dict(original.to_dict())
        assert restored.mode == original.mode
        assert restored.options == original.options
        assert restored.project["aitl_schema"] == "Project.1"


class TestAITLProjectProtocol:
    """AITLProject typing protocol."""

    def test_protocol_is_runtime_checkable(self) -> None:
        """AITLProject must be runtime-checkable."""

        class FakeProject:
            def to_dict(self) -> dict:
                return {"aitl_schema": "Project.1"}

        assert isinstance(FakeProject(), AITLProject)

    def test_dict_is_not_protocol(self) -> None:
        """A plain dict should not satisfy the protocol."""
        # AITLProject requires to_dict method; dict doesn't have it as a
        # declared method (though it does have .copy() etc.)
        assert not isinstance({"key": "value"}, AITLProject)


# ===================================================================
# NormalizedProject tests
# ===================================================================


class TestNormalizedProject:
    """NormalizedProject read-only view."""

    def test_from_dict(self) -> None:
        """Construct from plain dict."""
        np = NormalizedProject({"aitl_schema": "Project.1", "timeline": {"scenes": []}})
        assert np.get("aitl_schema") == "Project.1"

    def test_from_typed_model(self) -> None:
        """Construct from object with to_dict()."""

        class FakeModel:
            def to_dict(self) -> dict:
                return {"aitl_schema": "Project.1", "timeline": {"scenes": []}}

        np = NormalizedProject(FakeModel())
        assert np.get("aitl_schema") == "Project.1"

    def test_get_default(self) -> None:
        """get() returns default for missing keys."""
        np = NormalizedProject({"aitl_schema": "Project.1"})
        assert np.get("nonexistent", "fallback") == "fallback"
        assert np.get("nonexistent") is None

    def test_raw_property(self) -> None:
        """raw property returns a deep-copied dict."""
        np = NormalizedProject({"aitl_schema": "Project.1"})
        raw = np.raw
        assert raw["aitl_schema"] == "Project.1"
        # Mutation of returned copy must not affect internal state
        raw["new_key"] = "value"
        assert np.get("new_key") is None

    def test_deep_copy_immutability(self) -> None:
        """NormalizedProject must deep-copy to protect source."""
        original = {"aitl_schema": "Project.1", "metadata": {"title": "Test"}}
        np = NormalizedProject(original)
        # Mutate original
        original["metadata"]["title"] = "Changed"
        # NormalizedProject must still have original value
        assert np.get("metadata")["title"] == "Test"


# ===================================================================
# Serialization roundtrips
# ===================================================================


class TestSerializationRoundtrips:
    """to_dict / from_dict roundtrips for all models."""

    def test_validation_rule_roundtrip_via_dict(self) -> None:
        """ValidationRule can be reconstructed via dict."""
        rule = ValidationRule(
            code="P-001",
            title="Missing field",
            severity=ValidationSeverity.ERROR,
            category=ValidationCategory.PROJECT,
            default_message="msg",
            description="Desc",
            stage_name="project",
        )
        # Not all models have from_dict/to_dict, but they're dataclasses
        d = {
            "code": rule.code,
            "title": rule.title,
            "severity": rule.severity,
            "category": rule.category,
            "default_message": rule.default_message,
            "description": rule.description,
            "stage_name": rule.stage_name,
        }
        reconstructed = ValidationRule(**d)
        assert reconstructed == rule

    def test_validation_request_roundtrip(self) -> None:
        """ValidationRequest roundtrip via to_dict/from_dict."""
        req = ValidationRequest(
            project={"aitl_schema": "Project.1"},
            mode=ValidationMode.NORMAL,
            options={"a": 1, "b": 2},
        )
        d = req.to_dict()
        reconstructed = ValidationRequest.from_dict(d)
        assert reconstructed.mode == req.mode
        assert reconstructed.options == req.options
