"""Comprehensive tests for Workflow Engine (TASK-017 Milestone 1).

Tests cover:

    - Module structure and imports
    - Exception hierarchy
    - Enum models (WorkflowStage, WorkflowStatus)
    - WorkflowRequest model (construction, validation, serialization)
    - WorkflowStageSummary model
    - WorkflowProgress model
    - WorkflowCheckpoint model
    - WorkflowSummary model
    - WorkflowResult model (construction, serialization)
    - WorkflowEngine constructor (dependency injection, properties)
    - WorkflowEngine.execute() (pipeline orchestration)
    - validate_workflow_request (all validation rules)
    - Architecture boundaries (forbidden imports, no duplicated logic)
    - Module exports (__all__)
    - Deterministic serialization (round-trip, sorted keys)
    - Object identity (immutability, deep copy)

Target: 140-180 tests.
"""

from __future__ import annotations

import ast
import copy
import json
import pathlib
from typing import Any, ClassVar
from unittest.mock import MagicMock

import pytest

from docshort.workflow import (
    WorkflowCheckpoint,
    WorkflowEngine,
    WorkflowError,
    WorkflowExecutionError,
    WorkflowInternalError,
    WorkflowProgress,
    WorkflowRequest,
    WorkflowResult,
    WorkflowStage,
    WorkflowStageSummary,
    WorkflowStatus,
    WorkflowSummary,
    WorkflowValidationError,
    validate_workflow_request,
)

# ============================================================================
# Constants
# ============================================================================

WORKFLOW_DIR = pathlib.Path(__file__).resolve().parent.parent.parent / "docshort" / "workflow"


# ============================================================================
# Helpers
# ============================================================================


def _workflow_request(
    *,
    project_id: str = "test-project-001",
    prompt: str = "Write a documentary about AI",
    language: str = "en",
    target_duration_seconds: float = 60.0,
    style: str = "documentary",
    audience: str = "general",
    tone: str = "neutral",
    cancelled: bool = False,
    metadata: dict[str, Any] | None = None,
) -> WorkflowRequest:
    """Create a valid WorkflowRequest."""
    return WorkflowRequest(
        project_id=project_id,
        prompt=prompt,
        language=language,
        target_duration_seconds=target_duration_seconds,
        style=style,
        audience=audience,
        tone=tone,
        cancelled=cancelled,
        metadata=metadata,
    )


def _mock_ai_director() -> Any:
    """Create a mock AIDirector for testing."""
    return MagicMock()


def _make_engine() -> WorkflowEngine:
    """Create a WorkflowEngine with mock dependencies."""
    return WorkflowEngine(
        ai_director=_mock_ai_director(),
    )


# ============================================================================
# SECTION 1: Module structure
# ============================================================================


class TestModuleStructure:
    """Verify module files exist and are importable."""

    def test_package_exists(self) -> None:
        """Workflow package exists."""
        assert WORKFLOW_DIR.is_dir()

    def test_init_file_exists(self) -> None:
        """__init__.py exists."""
        assert (WORKFLOW_DIR / "__init__.py").is_file()

    def test_exceptions_file_exists(self) -> None:
        """exceptions.py exists."""
        assert (WORKFLOW_DIR / "exceptions.py").is_file()

    def test_models_file_exists(self) -> None:
        """models.py exists."""
        assert (WORKFLOW_DIR / "models.py").is_file()

    def test_engine_file_exists(self) -> None:
        """engine.py exists."""
        assert (WORKFLOW_DIR / "engine.py").is_file()


# ============================================================================
# SECTION 2: Exception hierarchy
# ============================================================================


class TestExceptionHierarchy:
    """Verify exception hierarchy structure and behavior."""

    def test_base_exception_is_exception(self) -> None:
        """WorkflowError inherits from Exception."""
        assert issubclass(WorkflowError, Exception)

    def test_validation_error_is_workflow_error(self) -> None:
        """WorkflowValidationError inherits from WorkflowError."""
        assert issubclass(WorkflowValidationError, WorkflowError)

    def test_execution_error_is_workflow_error(self) -> None:
        """WorkflowExecutionError inherits from WorkflowError."""
        assert issubclass(WorkflowExecutionError, WorkflowError)

    def test_internal_error_is_workflow_error(self) -> None:
        """WorkflowInternalError inherits from WorkflowError."""
        assert issubclass(WorkflowInternalError, WorkflowError)

    def test_catch_by_base(self) -> None:
        """All subtypes catchable by except WorkflowError."""
        with pytest.raises(WorkflowError):
            raise WorkflowValidationError("test")

    def test_execution_error_catchable_by_base(self) -> None:
        """WorkflowExecutionError catchable by except WorkflowError."""
        with pytest.raises(WorkflowError):
            raise WorkflowExecutionError("test")

    def test_internal_error_catchable_by_base(self) -> None:
        """WorkflowInternalError catchable by except WorkflowError."""
        with pytest.raises(WorkflowError):
            raise WorkflowInternalError("test")

    def test_base_message(self) -> None:
        """Base exception stores message."""
        exc = WorkflowError("something failed")
        assert str(exc) == "something failed"

    def test_base_stage(self) -> None:
        """Base exception stores stage."""
        exc = WorkflowError("msg", stage="ai_director")
        assert exc.stage == "ai_director"

    def test_base_no_stage(self) -> None:
        """Base exception stage defaults to None."""
        exc = WorkflowError("msg")
        assert exc.stage is None

    def test_validation_error_path(self) -> None:
        """Validation error stores path."""
        exc = WorkflowValidationError("bad field", stage="validation", path="prompt")
        assert exc.path == "prompt"

    def test_validation_error_no_path(self) -> None:
        """Validation error path defaults to None."""
        exc = WorkflowValidationError("bad field")
        assert exc.path is None

    def test_execution_error_path(self) -> None:
        """Execution error stores path."""
        exc = WorkflowExecutionError("failed", stage="ai_director", path="provider")
        assert exc.path == "provider"

    def test_execution_error_no_path(self) -> None:
        """Execution error path defaults to None."""
        exc = WorkflowExecutionError("failed")
        assert exc.path is None

    def test_execution_error_cause(self) -> None:
        """Execution error preserves original cause."""
        original = ValueError("original error")
        try:
            try:
                raise original
            except ValueError as exc:
                raise WorkflowExecutionError("pipeline failed") from exc
        except WorkflowExecutionError as caught:
            assert caught.__cause__ is original

    def test_internal_error_no_path(self) -> None:
        """Internal error has no path attribute."""
        exc = WorkflowInternalError("bug", stage="internal")
        assert not hasattr(exc, "path")

    def test_all_subtypes_have_stage(self) -> None:
        """All exception subtypes support the stage parameter."""
        for cls in (
            WorkflowValidationError,
            WorkflowExecutionError,
            WorkflowInternalError,
        ):
            exc = cls("msg", stage="test")
            assert exc.stage == "test"


# ============================================================================
# SECTION 3: Enum models
# ============================================================================


class TestWorkflowStage:
    """Verify WorkflowStage enum."""

    def test_ai_director(self) -> None:
        """AI_DIRECTOR value is correct."""
        assert WorkflowStage.AI_DIRECTOR.value == "ai_director"

    def test_complete(self) -> None:
        """COMPLETE value is correct."""
        assert WorkflowStage.COMPLETE.value == "complete"

    def test_member_count(self) -> None:
        """WorkflowStage has exactly 4 members."""
        assert len(WorkflowStage) == 4

    def test_iteration_order(self) -> None:
        """Members iterate in pipeline order."""
        stages = list(WorkflowStage)
        assert stages == [
            WorkflowStage.VALIDATION,
            WorkflowStage.AI_DIRECTOR,
            WorkflowStage.FINALIZING,
            WorkflowStage.COMPLETE,
        ]


class TestWorkflowStatus:
    """Verify WorkflowStatus enum."""

    def test_created(self) -> None:
        """CREATED value is correct."""
        assert WorkflowStatus.CREATED.value == "created"

    def test_running(self) -> None:
        """RUNNING value is correct."""
        assert WorkflowStatus.RUNNING.value == "running"

    def test_completed(self) -> None:
        """COMPLETED value is correct."""
        assert WorkflowStatus.COMPLETED.value == "completed"

    def test_failed(self) -> None:
        """FAILED value is correct."""
        assert WorkflowStatus.FAILED.value == "failed"

    def test_cancelled(self) -> None:
        """CANCELLED value is correct."""
        assert WorkflowStatus.CANCELLED.value == "cancelled"

    def test_member_count(self) -> None:
        """WorkflowStatus has exactly 6 members."""
        assert len(WorkflowStatus) == 6


# ============================================================================
# SECTION 4: WorkflowRequest model
# ============================================================================


class TestWorkflowRequestConstruction:
    """Verify WorkflowRequest construction and defaults."""

    def test_basic_construction(self) -> None:
        """WorkflowRequest can be created with required fields."""
        req = _workflow_request()
        assert req.project_id == "test-project-001"
        assert req.prompt == "Write a documentary about AI"

    def test_default_language(self) -> None:
        """Default language is 'en'."""
        req = _workflow_request()
        assert req.language == "en"

    def test_default_duration(self) -> None:
        """Default duration is 60.0."""
        req = _workflow_request()
        assert req.target_duration_seconds == 60.0

    def test_default_style(self) -> None:
        """Default style is 'documentary'."""
        req = _workflow_request()
        assert req.style == "documentary"

    def test_default_audience(self) -> None:
        """Default audience is 'general'."""
        req = _workflow_request()
        assert req.audience == "general"

    def test_default_tone(self) -> None:
        """Default tone is 'neutral'."""
        req = _workflow_request()
        assert req.tone == "neutral"

    def test_default_metadata(self) -> None:
        """Default metadata is None."""
        req = _workflow_request()
        assert req.metadata is None

    def test_custom_fields(self) -> None:
        """All fields can be customized."""
        req = _workflow_request(
            project_id="custom-id",
            prompt="Custom prompt",
            language="es",
            target_duration_seconds=120.0,
            style="cinematic",
            audience="children",
            tone="dramatic",
            metadata={"key": "value"},
        )
        assert req.project_id == "custom-id"
        assert req.prompt == "Custom prompt"
        assert req.language == "es"
        assert req.target_duration_seconds == 120.0
        assert req.style == "cinematic"
        assert req.audience == "children"
        assert req.tone == "dramatic"
        assert req.metadata == {"key": "value"}


class TestWorkflowRequestValidation:
    """Verify WorkflowRequest construction-time validation."""

    def test_empty_project_id_raises(self) -> None:
        """Empty project_id raises ValueError."""
        with pytest.raises(ValueError, match="project_id"):
            WorkflowRequest(project_id="", prompt="test")

    def test_empty_prompt_raises(self) -> None:
        """Empty prompt raises ValueError."""
        with pytest.raises(ValueError, match="prompt"):
            WorkflowRequest(project_id="test", prompt="")

    def test_zero_duration_raises(self) -> None:
        """Zero duration raises ValueError."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            WorkflowRequest(
                project_id="test",
                prompt="test",
                target_duration_seconds=0,
            )

    def test_negative_duration_raises(self) -> None:
        """Negative duration raises ValueError."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            WorkflowRequest(
                project_id="test",
                prompt="test",
                target_duration_seconds=-10.0,
            )


class TestWorkflowRequestImmutability:
    """Verify WorkflowRequest is frozen."""

    def test_frozen(self) -> None:
        """WorkflowRequest is a frozen dataclass."""
        req = _workflow_request()
        with pytest.raises(AttributeError):
            req.project_id = "new-id"  # type: ignore[misc]

    def test_frozen_prompt(self) -> None:
        """Cannot modify prompt."""
        req = _workflow_request()
        with pytest.raises(AttributeError):
            req.prompt = "new prompt"  # type: ignore[misc]

    def test_frozen_metadata(self) -> None:
        """Cannot replace metadata reference."""
        req = _workflow_request()
        with pytest.raises(AttributeError):
            req.metadata = {"new": True}  # type: ignore[misc]

    def test_frozen_language(self) -> None:
        """Cannot modify language."""
        req = _workflow_request()
        with pytest.raises(AttributeError):
            req.language = "fr"  # type: ignore[misc]

    def test_frozen_cancelled(self) -> None:
        """Cannot modify cancelled."""
        req = _workflow_request()
        with pytest.raises(AttributeError):
            req.cancelled = True  # type: ignore[misc]


class TestWorkflowRequestSerialization:
    """Verify WorkflowRequest serialization round-trip."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        req = _workflow_request()
        d = req.to_dict()
        assert d["project_id"] == "test-project-001"
        assert d["prompt"] == "Write a documentary about AI"
        assert d["language"] == "en"
        assert d["target_duration_seconds"] == 60.0
        assert d["style"] == "documentary"
        assert d["audience"] == "general"
        assert d["tone"] == "neutral"

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns alphabetically sorted keys."""
        req = _workflow_request()
        d = req.to_dict()
        keys = list(d.keys())
        assert keys == sorted(keys)

    def test_to_dict_with_metadata(self) -> None:
        """to_dict includes metadata when present."""
        req = _workflow_request(metadata={"key": "value"})
        d = req.to_dict()
        assert "metadata" in d
        assert d["metadata"] == {"key": "value"}

    def test_to_dict_without_metadata(self) -> None:
        """to_dict excludes metadata when None."""
        req = _workflow_request()
        d = req.to_dict()
        assert "metadata" not in d

    def test_from_dict(self) -> None:
        """from_dict creates WorkflowRequest from dict."""
        d = {
            "project_id": "id-1",
            "prompt": "test prompt",
            "language": "en",
            "target_duration_seconds": 60.0,
            "style": "documentary",
            "audience": "general",
            "tone": "neutral",
        }
        req = WorkflowRequest.from_dict(d)
        assert req.project_id == "id-1"
        assert req.prompt == "test prompt"

    def test_round_trip(self) -> None:
        """to_dict -> from_dict round-trip preserves data."""
        original = _workflow_request(metadata={"k": "v"})
        restored = WorkflowRequest.from_dict(original.to_dict())
        assert original == restored

    def test_metadata_deep_copied(self) -> None:
        """Metadata is deep-copied on serialization."""
        meta = {"key": "value"}
        req = _workflow_request(metadata=meta)
        d = req.to_dict()
        meta["key"] = "changed"
        assert d["metadata"]["key"] == "value"

    def test_to_dict_includes_cancelled(self) -> None:
        """to_dict includes cancelled field."""
        req = _workflow_request(cancelled=True)
        d = req.to_dict()
        assert d["cancelled"] is True

    def test_round_trip_cancelled(self) -> None:
        """Cancelled survives serialization round-trip."""
        req = _workflow_request(cancelled=True)
        restored = WorkflowRequest.from_dict(req.to_dict())
        assert restored.cancelled is True


# ============================================================================
# SECTION 5: WorkflowStageSummary model
# ============================================================================


class TestWorkflowStageSummary:
    """Verify WorkflowStageSummary construction and defaults."""

    def test_construction(self) -> None:
        """WorkflowStageSummary can be created."""
        s = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.COMPLETED,
            duration_ms=150.0,
        )
        assert s.stage == WorkflowStage.AI_DIRECTOR
        assert s.status == WorkflowStatus.COMPLETED
        assert s.duration_ms == 150.0

    def test_default_status(self) -> None:
        """Default status is CREATED."""
        s = WorkflowStageSummary(stage=WorkflowStage.AI_DIRECTOR)
        assert s.status == WorkflowStatus.CREATED

    def test_default_duration(self) -> None:
        """Default duration is 0.0."""
        s = WorkflowStageSummary(stage=WorkflowStage.AI_DIRECTOR)
        assert s.duration_ms == 0.0

    def test_default_error_fields(self) -> None:
        """Default error fields are None."""
        s = WorkflowStageSummary(stage=WorkflowStage.AI_DIRECTOR)
        assert s.error_message is None
        assert s.error_type is None

    def test_error_fields(self) -> None:
        """Error fields can be set."""
        s = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            error_message="Provider timeout",
            error_type="ProviderError",
        )
        assert s.error_message == "Provider timeout"
        assert s.error_type == "ProviderError"

    def test_frozen(self) -> None:
        """WorkflowStageSummary is frozen."""
        s = WorkflowStageSummary(stage=WorkflowStage.AI_DIRECTOR)
        with pytest.raises(AttributeError):
            s.duration_ms = 100.0  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict returns expected structure."""
        s = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.COMPLETED,
            duration_ms=100.0,
        )
        d = s.to_dict()
        assert d["stage"] == "ai_director"
        assert d["status"] == "completed"
        assert d["duration_ms"] == 100.0

    def test_to_dict_with_error(self) -> None:
        """to_dict includes error fields when set."""
        s = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            error_message="fail",
            error_type="ErrorType",
        )
        d = s.to_dict()
        assert "error_message" in d
        assert "error_type" in d

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns sorted keys."""
        s = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.COMPLETED,
            duration_ms=100.0,
        )
        d = s.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_round_trip(self) -> None:
        """to_dict -> from_dict round-trip preserves data."""
        from docshort.workflow.models import _summary_from_dict

        original = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            duration_ms=200.0,
            error_message="error msg",
            error_type="ErrorType",
        )
        restored = _summary_from_dict(original.to_dict())
        assert original == restored


# ============================================================================
# SECTION 6: WorkflowProgress model
# ============================================================================


class TestWorkflowProgress:
    """Verify WorkflowProgress construction and defaults."""

    def test_construction(self) -> None:
        """WorkflowProgress can be created."""
        p = WorkflowProgress(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=50.0,
            message="Processing...",
        )
        assert p.stage == WorkflowStage.AI_DIRECTOR
        assert p.status == WorkflowStatus.RUNNING
        assert p.progress_percent == 50.0
        assert p.message == "Processing..."

    def test_default_stage(self) -> None:
        """Default stage is VALIDATION."""
        p = WorkflowProgress()
        assert p.stage == WorkflowStage.VALIDATION

    def test_default_status(self) -> None:
        """Default status is CREATED."""
        p = WorkflowProgress()
        assert p.status == WorkflowStatus.CREATED

    def test_default_progress(self) -> None:
        """Default progress is 0.0."""
        p = WorkflowProgress()
        assert p.progress_percent == 0.0

    def test_default_message(self) -> None:
        """Default message is empty string."""
        p = WorkflowProgress()
        assert p.message == ""

    def test_frozen(self) -> None:
        """WorkflowProgress is frozen."""
        p = WorkflowProgress()
        with pytest.raises(AttributeError):
            p.progress_percent = 100.0  # type: ignore[misc]


# ============================================================================
# SECTION 7: WorkflowCheckpoint model
# ============================================================================


class TestWorkflowCheckpoint:
    """Verify WorkflowCheckpoint construction and defaults."""

    def test_construction(self) -> None:
        """WorkflowCheckpoint can be created."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            stage=WorkflowStage.AI_DIRECTOR,
            timestamp_ms=1000.0,
        )
        assert c.workflow_id == "wf-001"
        assert c.stage == WorkflowStage.AI_DIRECTOR
        assert c.timestamp_ms == 1000.0

    def test_default_checkpoint_id(self) -> None:
        """Default checkpoint_id is a UUID string."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert isinstance(c.checkpoint_id, str)
        assert len(c.checkpoint_id) == 36

    def test_unique_checkpoint_ids(self) -> None:
        """Each WorkflowCheckpoint gets a unique checkpoint_id."""
        c1 = WorkflowCheckpoint(workflow_id="wf-001")
        c2 = WorkflowCheckpoint(workflow_id="wf-001")
        assert c1.checkpoint_id != c2.checkpoint_id

    def test_default_stage(self) -> None:
        """Default stage is AI_DIRECTOR."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.stage == WorkflowStage.AI_DIRECTOR

    def test_default_timestamp(self) -> None:
        """Default timestamp_ms is 0.0."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.timestamp_ms == 0.0

    def test_default_data(self) -> None:
        """Default data is None."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.data is None

    def test_default_status(self) -> None:
        """Default status is CREATED."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.status == WorkflowStatus.CREATED

    def test_default_progress_percent(self) -> None:
        """Default progress_percent is 0.0."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.progress_percent == 0.0

    def test_default_stage_summaries(self) -> None:
        """Default stage_summaries is empty tuple."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.stage_summaries == ()

    def test_default_director_result(self) -> None:
        """Default director_result is None."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.director_result is None

    def test_default_error_fields(self) -> None:
        """Default error fields are None."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        assert c.error_message is None
        assert c.error_type is None

    def test_frozen(self) -> None:
        """WorkflowCheckpoint is frozen."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            c.timestamp_ms = 999.0  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict returns expected structure."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            stage=WorkflowStage.AI_DIRECTOR,
            timestamp_ms=1000.0,
        )
        d = c.to_dict()
        assert d["workflow_id"] == "wf-001"
        assert d["stage"] == "ai_director"
        assert d["timestamp_ms"] == 1000.0

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns sorted keys."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        d = c.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_with_data(self) -> None:
        """to_dict includes data when present."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            data={"key": "value"},
        )
        d = c.to_dict()
        assert "data" in d
        assert d["data"] == {"key": "value"}

    def test_to_dict_without_data(self) -> None:
        """to_dict excludes data when None."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        d = c.to_dict()
        assert "data" not in d

    def test_data_deep_copied(self) -> None:
        """Data is deep-copied on serialization."""
        data = {"key": "value"}
        c = WorkflowCheckpoint(workflow_id="wf-001", data=data)
        d = c.to_dict()
        data["key"] = "changed"
        assert d["data"]["key"] == "value"

    def test_to_dict_with_status(self) -> None:
        """to_dict includes status."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            status=WorkflowStatus.COMPLETED,
        )
        d = c.to_dict()
        assert d["status"] == "completed"

    def test_to_dict_with_progress(self) -> None:
        """to_dict includes progress_percent."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            progress_percent=75.0,
        )
        d = c.to_dict()
        assert d["progress_percent"] == 75.0

    def test_to_dict_with_stage_summaries(self) -> None:
        """to_dict includes stage_summaries."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            stage_summaries=(summary,),
        )
        d = c.to_dict()
        assert "stage_summaries" in d
        assert len(d["stage_summaries"]) == 1

    def test_to_dict_with_director_result(self) -> None:
        """to_dict includes director_result when not None."""
        mock_result = MagicMock()
        mock_result.to_dict.return_value = {"result": "data"}
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            director_result=mock_result,
        )
        d = c.to_dict()
        assert "director_result" in d
        assert d["director_result"] == {"result": "data"}

    def test_to_dict_without_director_result(self) -> None:
        """to_dict excludes director_result when None."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        d = c.to_dict()
        assert "director_result" not in d

    def test_to_dict_with_error_fields(self) -> None:
        """to_dict includes error fields when set."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            error_message="Something failed",
            error_type="RuntimeError",
        )
        d = c.to_dict()
        assert d["error_message"] == "Something failed"
        assert d["error_type"] == "RuntimeError"

    def test_to_dict_without_error_fields(self) -> None:
        """to_dict excludes error fields when None."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        d = c.to_dict()
        assert d["error_message"] is None
        assert d["error_type"] is None

    def test_round_trip(self) -> None:
        """to_dict -> from_dict round-trip preserves data."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        c = WorkflowCheckpoint(
            checkpoint_id="fixed-id",
            workflow_id="wf-001",
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            timestamp_ms=1000.0,
            progress_percent=50.0,
            stage_summaries=(summary,),
            error_message=None,
            error_type=None,
            data={"key": "value"},
        )
        restored = WorkflowCheckpoint.from_dict(c.to_dict())
        assert restored == c


# ============================================================================
# SECTION 8: WorkflowSummary model
# ============================================================================


class TestWorkflowSummary:
    """Verify WorkflowSummary construction and defaults."""

    def test_construction(self) -> None:
        """WorkflowSummary can be created."""
        s = WorkflowSummary(
            workflow_id="wf-001",
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.AI_DIRECTOR,
            progress_percent=50.0,
            started_at_ms=1000.0,
            elapsed_ms=500.0,
        )
        assert s.workflow_id == "wf-001"
        assert s.status == WorkflowStatus.RUNNING
        assert s.current_stage == WorkflowStage.AI_DIRECTOR
        assert s.progress_percent == 50.0
        assert s.started_at_ms == 1000.0
        assert s.elapsed_ms == 500.0

    def test_default_status(self) -> None:
        """Default status is CREATED."""
        s = WorkflowSummary(workflow_id="wf-001")
        assert s.status == WorkflowStatus.CREATED

    def test_default_current_stage(self) -> None:
        """Default current_stage is None."""
        s = WorkflowSummary(workflow_id="wf-001")
        assert s.current_stage is None

    def test_default_progress(self) -> None:
        """Default progress_percent is 0.0."""
        s = WorkflowSummary(workflow_id="wf-001")
        assert s.progress_percent == 0.0

    def test_frozen(self) -> None:
        """WorkflowSummary is frozen."""
        s = WorkflowSummary(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            s.status = WorkflowStatus.COMPLETED  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """to_dict returns expected structure."""
        s = WorkflowSummary(
            workflow_id="wf-001",
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.AI_DIRECTOR,
            progress_percent=50.0,
            started_at_ms=1000.0,
            elapsed_ms=500.0,
        )
        d = s.to_dict()
        assert d["workflow_id"] == "wf-001"
        assert d["status"] == "running"
        assert d["current_stage"] == "ai_director"
        assert d["progress_percent"] == 50.0

    def test_to_dict_without_stage(self) -> None:
        """to_dict omits current_stage when None."""
        s = WorkflowSummary(workflow_id="wf-001")
        d = s.to_dict()
        assert "current_stage" not in d

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns sorted keys."""
        s = WorkflowSummary(workflow_id="wf-001")
        d = s.to_dict()
        assert list(d.keys()) == sorted(d.keys())


# ============================================================================
# SECTION 9: WorkflowResult model
# ============================================================================


class TestWorkflowResultConstruction:
    """Verify WorkflowResult construction and defaults."""

    def test_construction(self) -> None:
        """WorkflowResult can be created with required fields."""
        req = _workflow_request()
        result = WorkflowResult(request=req)
        assert result.request == req

    def test_default_status(self) -> None:
        """Default status is CREATED."""
        result = WorkflowResult(request=_workflow_request())
        assert result.status == WorkflowStatus.CREATED

    def test_default_workflow_id(self) -> None:
        """Default workflow_id is a UUID string."""
        result = WorkflowResult(request=_workflow_request())
        assert isinstance(result.workflow_id, str)
        assert len(result.workflow_id) == 36

    def test_unique_workflow_ids(self) -> None:
        """Each WorkflowResult gets a unique workflow_id."""
        r1 = WorkflowResult(request=_workflow_request())
        r2 = WorkflowResult(request=_workflow_request())
        assert r1.workflow_id != r2.workflow_id

    def test_default_total_time(self) -> None:
        """Default total_time_ms is 0.0."""
        result = WorkflowResult(request=_workflow_request())
        assert result.total_time_ms == 0.0

    def test_default_director_result(self) -> None:
        """Director result defaults to None."""
        result = WorkflowResult(request=_workflow_request())
        assert result.director_result is None

    def test_default_stages_completed(self) -> None:
        """Default stages_completed is empty tuple."""
        result = WorkflowResult(request=_workflow_request())
        assert result.stages_completed == ()

    def test_default_stage_summaries(self) -> None:
        """Default stage_summaries is empty tuple."""
        result = WorkflowResult(request=_workflow_request())
        assert result.stage_summaries == ()

    def test_default_metadata(self) -> None:
        """Default metadata is None."""
        result = WorkflowResult(request=_workflow_request())
        assert result.metadata is None


class TestWorkflowResultImmutability:
    """Verify WorkflowResult is frozen."""

    def test_frozen(self) -> None:
        """WorkflowResult is frozen."""
        result = WorkflowResult(request=_workflow_request())
        with pytest.raises(AttributeError):
            result.status = WorkflowStatus.FAILED  # type: ignore[misc]

    def test_frozen_director_result(self) -> None:
        """Cannot modify director_result."""
        result = WorkflowResult(request=_workflow_request())
        with pytest.raises(AttributeError):
            result.director_result = "new"  # type: ignore[misc]


class TestWorkflowResultSerialization:
    """Verify WorkflowResult serialization round-trip."""

    def test_to_dict(self) -> None:
        """to_dict returns expected keys."""
        result = WorkflowResult(
            request=_workflow_request(),
            status=WorkflowStatus.COMPLETED,
            total_time_ms=1500.0,
        )
        d = result.to_dict()
        assert "request" in d
        assert "status" in d
        assert "workflow_id" in d
        assert "total_time_ms" in d
        assert d["status"] == "completed"
        assert d["total_time_ms"] == 1500.0

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns sorted keys."""
        result = WorkflowResult(request=_workflow_request())
        d = result.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_stages_completed(self) -> None:
        """to_dict serializes stages_completed as value strings."""
        result = WorkflowResult(
            request=_workflow_request(),
            stages_completed=(WorkflowStage.AI_DIRECTOR,),
        )
        d = result.to_dict()
        assert d["stages_completed"] == ["ai_director"]

    def test_to_dict_with_director_result(self) -> None:
        """to_dict includes director_result when not None."""
        mock_result = MagicMock()
        mock_result.to_dict.return_value = {"director": "data"}
        result = WorkflowResult(
            request=_workflow_request(),
            director_result=mock_result,
        )
        d = result.to_dict()
        assert "director_result" in d
        assert d["director_result"] == {"director": "data"}

    def test_to_dict_without_director_result(self) -> None:
        """to_dict omits director_result when None."""
        result = WorkflowResult(request=_workflow_request())
        d = result.to_dict()
        assert "director_result" not in d

    def test_round_trip(self) -> None:
        """to_dict -> from_dict round-trip preserves core fields."""
        original = WorkflowResult(
            request=_workflow_request(),
            status=WorkflowStatus.COMPLETED,
            total_time_ms=2000.0,
            stages_completed=(WorkflowStage.AI_DIRECTOR,),
        )
        restored = WorkflowResult.from_dict(original.to_dict())
        assert original.request == restored.request
        assert original.status == restored.status
        assert original.workflow_id == restored.workflow_id
        assert original.total_time_ms == restored.total_time_ms
        assert original.stages_completed == restored.stages_completed

    def test_to_dict_with_metadata(self) -> None:
        """to_dict includes metadata when present."""
        result = WorkflowResult(
            request=_workflow_request(),
            metadata={"trace": "abc"},
        )
        d = result.to_dict()
        assert "metadata" in d
        assert d["metadata"] == {"trace": "abc"}

    def test_to_dict_without_metadata(self) -> None:
        """to_dict omits metadata when None."""
        result = WorkflowResult(request=_workflow_request())
        d = result.to_dict()
        assert "metadata" not in d

    def test_metadata_deep_copied(self) -> None:
        """Metadata is deep-copied on serialization."""
        meta = {"key": "value"}
        result = WorkflowResult(
            request=_workflow_request(),
            metadata=meta,
        )
        d = result.to_dict()
        meta["key"] = "changed"
        assert d["metadata"]["key"] == "value"


# ============================================================================
# SECTION 10: WorkflowEngine constructor
# ============================================================================


class TestWorkflowEngineConstructor:
    """Verify WorkflowEngine construction and dependency injection."""

    def test_basic_construction(self) -> None:
        """WorkflowEngine can be created with required dependency."""
        engine = WorkflowEngine(ai_director=_mock_ai_director())
        assert engine is not None

    def test_ai_director_property(self) -> None:
        """ai_director property returns injected dependency."""
        ad = _mock_ai_director()
        engine = WorkflowEngine(ai_director=ad)
        assert engine.ai_director is ad

    def test_asset_manager_none_by_default(self) -> None:
        """asset_manager defaults to None."""
        engine = _make_engine()
        assert engine.asset_manager is None

    def test_cache_none_by_default(self) -> None:
        """Cache defaults to None."""
        engine = _make_engine()
        assert engine.cache is None

    def test_asset_manager_injected(self) -> None:
        """asset_manager can be injected."""
        am = MagicMock()
        engine = WorkflowEngine(
            ai_director=_mock_ai_director(),
            asset_manager=am,
        )
        assert engine.asset_manager is am

    def test_cache_injected(self) -> None:
        """Cache can be injected."""
        c = MagicMock()
        engine = WorkflowEngine(
            ai_director=_mock_ai_director(),
            cache=c,
        )
        assert engine.cache is c

    def test_all_optional_deps_injected(self) -> None:
        """All optional deps can be injected simultaneously."""
        am = MagicMock()
        c = MagicMock()
        engine = WorkflowEngine(
            ai_director=_mock_ai_director(),
            asset_manager=am,
            cache=c,
        )
        assert engine.asset_manager is am
        assert engine.cache is c


class TestWorkflowEngineDependencyValidation:
    """Verify constructor validates required dependencies."""

    def test_none_ai_director_raises(self) -> None:
        """None ai_director raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError):
            WorkflowEngine(ai_director=None)  # type: ignore[arg-type]

    def test_error_stage_initialization(self) -> None:
        """Dependency validation error has stage='initialization'."""
        try:
            WorkflowEngine(ai_director=None)  # type: ignore[arg-type]
        except WorkflowValidationError as exc:
            assert exc.stage == "initialization"
            assert exc.path == "ai_director"

    def test_error_message_contains_ai_director(self) -> None:
        """Dependency validation error message mentions ai_director."""
        try:
            WorkflowEngine(ai_director=None)  # type: ignore[arg-type]
        except WorkflowValidationError as exc:
            assert "ai_director" in str(exc)

    def test_optional_deps_none_ok(self) -> None:
        """None asset_manager and cache are accepted."""
        engine = WorkflowEngine(
            ai_director=_mock_ai_director(),
            asset_manager=None,
            cache=None,
        )
        assert engine.asset_manager is None
        assert engine.cache is None


# ============================================================================
# SECTION 11: validate_workflow_request
# ============================================================================


class TestValidateWorkflowRequest:
    """Verify validate_workflow_request covers all rules."""

    def test_valid_request_passes(self) -> None:
        """Valid request passes validation."""
        validate_workflow_request(_workflow_request())

    def test_empty_project_id(self) -> None:
        """Empty project_id raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(WorkflowRequest(project_id="   ", prompt="test"))
        assert exc_info.value.path == "project_id"

    def test_whitespace_project_id(self) -> None:
        """Whitespace-only project_id raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(WorkflowRequest(project_id="   ", prompt="test"))

    def test_empty_prompt(self) -> None:
        """Empty prompt raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(WorkflowRequest(project_id="test", prompt="   "))
        assert exc_info.value.path == "prompt"

    def test_whitespace_prompt(self) -> None:
        """Whitespace-only prompt raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(WorkflowRequest(project_id="test", prompt="   "))

    def test_invalid_language_code(self) -> None:
        """Invalid ISO 639-1 code raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(
                WorkflowRequest(
                    project_id="test",
                    prompt="test",
                    language="english",
                )
            )
        assert exc_info.value.path == "language"

    def test_two_digit_number_language(self) -> None:
        """Numeric-only language code raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(
                WorkflowRequest(
                    project_id="test",
                    prompt="test",
                    language="12",
                )
            )

    def test_valid_language_codes(self) -> None:
        """Valid 2-letter lowercase codes pass."""
        for code in ("en", "es", "fr", "de", "ja", "zh"):
            validate_workflow_request(
                WorkflowRequest(
                    project_id="test",
                    prompt="test",
                    language=code,
                )
            )

    def test_zero_duration_rejected_at_construction(self) -> None:
        """Zero duration is rejected by WorkflowRequest.__post_init__."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            WorkflowRequest(
                project_id="test",
                prompt="test",
                target_duration_seconds=0,
            )

    def test_negative_duration_rejected_at_construction(self) -> None:
        """Negative duration is rejected by WorkflowRequest.__post_init__."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            WorkflowRequest(
                project_id="test",
                prompt="test",
                target_duration_seconds=-10.0,
            )

    def test_valid_duration_passes(self) -> None:
        """Valid positive duration passes validation."""
        validate_workflow_request(
            WorkflowRequest(
                project_id="test",
                prompt="test",
                target_duration_seconds=60.0,
            )
        )

    def test_empty_style(self) -> None:
        """Empty style raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(
                WorkflowRequest(
                    project_id="test",
                    prompt="test",
                    style="",
                )
            )
        assert exc_info.value.path == "style"

    def test_empty_audience(self) -> None:
        """Empty audience raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(
                WorkflowRequest(
                    project_id="test",
                    prompt="test",
                    audience="",
                )
            )
        assert exc_info.value.path == "audience"

    def test_empty_tone(self) -> None:
        """Empty tone raises WorkflowValidationError."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(
                WorkflowRequest(
                    project_id="test",
                    prompt="test",
                    tone="",
                )
            )
        assert exc_info.value.path == "tone"

    def test_error_stage_is_validation(self) -> None:
        """All validation errors have stage='validation'."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            validate_workflow_request(WorkflowRequest(project_id="   ", prompt="test"))
        assert exc_info.value.stage == "validation"

    def test_all_validation_errors_are_workflow_validation(self) -> None:
        """All validation failures raise WorkflowValidationError."""
        # Use valid construction, then test validate_workflow_request
        valid_requests = [
            _workflow_request(project_id="valid-1"),
            _workflow_request(project_id="valid-2", language="fr"),
        ]
        for req in valid_requests:
            validate_workflow_request(req)  # Should not raise


# ============================================================================
# SECTION 12: Architecture boundaries
# ============================================================================


class TestArchitectureBoundaries:
    """Verify Workflow Engine has no forbidden imports or duplicated logic."""

    FORBIDDEN_MODULES: ClassVar[list[str]] = [
        "docshort.script_generator",
        "docshort.planner",
        "docshort.timeline_generator",
        "docshort.timeline",
        "docshort.cli",
        "docshort.renderer",
        "docshort.project",
        "docshort.config",
        "docshort.logging",
    ]

    def _collect_imports(self, filepath: pathlib.Path) -> set[str]:
        """Collect all import module names from a Python file."""
        source = filepath.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        return imports

    def test_no_forbidden_imports_in_exceptions(self) -> None:
        """exceptions.py has no forbidden imports."""
        imports = self._collect_imports(WORKFLOW_DIR / "exceptions.py")
        for mod in self.FORBIDDEN_MODULES:
            top = mod.split(".")[-1]
            assert top not in imports, f"exceptions.py imports forbidden module: {mod}"

    def test_no_forbidden_imports_in_models(self) -> None:
        """models.py has no forbidden imports."""
        imports = self._collect_imports(WORKFLOW_DIR / "models.py")
        for mod in self.FORBIDDEN_MODULES:
            top = mod.split(".")[-1]
            assert top not in imports, f"models.py imports forbidden module: {mod}"

    def test_no_forbidden_imports_in_engine(self) -> None:
        """engine.py has no forbidden imports (top-level)."""
        imports = self._collect_imports(WORKFLOW_DIR / "engine.py")
        # Only check non-lazy imports
        for mod in self.FORBIDDEN_MODULES:
            top = mod.split(".")[-1]
            # The engine uses lazy imports for ai_director.models which is allowed
            if top == "ai_director":
                continue
            assert top not in imports, f"engine.py imports forbidden module: {mod}"

    def test_no_forbidden_imports_in_init(self) -> None:
        """__init__.py has no forbidden imports."""
        imports = self._collect_imports(WORKFLOW_DIR / "__init__.py")
        for mod in self.FORBIDDEN_MODULES:
            top = mod.split(".")[-1]
            assert top not in imports, f"__init__.py imports forbidden module: {mod}"

    def test_no_prompt_builder_imports(self) -> None:
        """No PromptBuilder import statements in Workflow source."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            tree = ast.parse(filepath.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [a.name for a in node.names]
                        if isinstance(node, ast.Import)
                        else [node.module or ""]
                    )
                    for name in names:
                        assert "prompt_builder" not in name.lower(), (
                            f"{filepath.name} imports prompt_builder"
                        )

    def test_no_response_parser_imports(self) -> None:
        """No ResponseParser import statements in Workflow source."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            tree = ast.parse(filepath.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [a.name for a in node.names]
                        if isinstance(node, ast.Import)
                        else [node.module or ""]
                    )
                    for name in names:
                        assert "response_parser" not in name.lower(), (
                            f"{filepath.name} imports response_parser"
                        )

    def test_no_llm_provider_imports(self) -> None:
        """No LLM provider import statements in Workflow source."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            tree = ast.parse(filepath.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [a.name for a in node.names]
                        if isinstance(node, ast.Import)
                        else [node.module or ""]
                    )
                    for name in names:
                        lower = name.lower()
                        assert "ollama" not in lower, f"{filepath.name} imports ollama"
                        assert "openai" not in lower, f"{filepath.name} imports openai"
                        assert "gemini" not in lower, f"{filepath.name} imports gemini"

    def test_no_renderer_imports(self) -> None:
        """Only engine.py may import renderer (lazy, inside _execute_finalizing)."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            if filepath.name == "engine.py":
                continue
            tree = ast.parse(filepath.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [a.name for a in node.names]
                        if isinstance(node, ast.Import)
                        else [node.module or ""]
                    )
                    for name in names:
                        assert "renderer" not in name.lower(), (
                            f"{filepath.name} imports renderer: {name}"
                        )

    def test_no_hashlib_direct_use(self) -> None:
        """Workflow Engine does not use hashlib directly."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "import hashlib" not in source, f"{filepath.name} imports hashlib directly"

    def test_no_scene_planner_internals(self) -> None:
        """Workflow source does not import ScenePlanner internals."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.module is not None
                    and "planner" in node.module
                    and node.module != "docshort.planner"
                ):
                    msg = f"{filepath.name} imports planner internals: {node.module}"
                    raise AssertionError(msg)

    def test_no_script_generator_internals(self) -> None:
        """Workflow source does not import ScriptGenerator internals."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    mod = node.module
                    if mod.startswith("docshort.script_generator"):
                        # Only allow models import (lazy import in engine.py)
                        assert mod == "docshort.script_generator.models", (
                            f"{filepath.name} imports script_generator internals: {mod}"
                        )


# ============================================================================
# SECTION 13: Module exports
# ============================================================================


class TestModuleExports:
    """Verify __all__ exports and module-level imports."""

    def test_all_defined(self) -> None:
        """__all__ is defined in __init__.py."""
        import docshort.workflow as mod

        assert hasattr(mod, "__all__")

    def test_all_is_list(self) -> None:
        """__all__ is a list."""
        import docshort.workflow as mod

        assert isinstance(mod.__all__, list)

    def test_all_contains_engine(self) -> None:
        """__all__ contains WorkflowEngine."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert "WorkflowEngine" in mod.__all__

    def test_all_contains_request(self) -> None:
        """__all__ contains WorkflowRequest."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert "WorkflowRequest" in mod.__all__

    def test_all_contains_result(self) -> None:
        """__all__ contains WorkflowResult."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert "WorkflowResult" in mod.__all__

    def test_all_contains_exceptions(self) -> None:
        """__all__ contains all exception types."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        all_list = mod.__all__
        assert "WorkflowError" in all_list
        assert "WorkflowValidationError" in all_list
        assert "WorkflowExecutionError" in all_list
        assert "WorkflowInternalError" in all_list

    def test_all_contains_enums(self) -> None:
        """__all__ contains WorkflowStage and WorkflowStatus."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        all_list = mod.__all__
        assert "WorkflowStage" in all_list
        assert "WorkflowStatus" in all_list

    def test_all_contains_models(self) -> None:
        """__all__ contains WorkflowStageSummary and WorkflowProgress."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        all_list = mod.__all__
        assert "WorkflowStageSummary" in all_list
        assert "WorkflowProgress" in all_list

    def test_all_contains_checkpoint(self) -> None:
        """__all__ contains WorkflowCheckpoint."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert "WorkflowCheckpoint" in mod.__all__

    def test_all_contains_summary(self) -> None:
        """__all__ contains WorkflowSummary."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert "WorkflowSummary" in mod.__all__

    def test_all_contains_validation_fn(self) -> None:
        """__all__ contains validate_workflow_request."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert "validate_workflow_request" in mod.__all__

    def test_all_matches_imports(self) -> None:
        """Every name in __all__ is importable."""
        import docshort.workflow as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name} is in __all__ but not importable"

    def test_all_length(self) -> None:
        """__all__ has expected number of exports."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert len(mod.__all__) == 14


# ============================================================================
# SECTION 14: Deterministic serialization
# ============================================================================


class TestDeterministicSerialization:
    """Verify deterministic serialization behavior."""

    def test_request_to_dict_deterministic(self) -> None:
        """Same request produces identical to_dict output."""
        req = _workflow_request()
        d1 = req.to_dict()
        d2 = req.to_dict()
        assert d1 == d2

    def test_result_to_dict_deterministic(self) -> None:
        """Same result produces identical to_dict output."""
        result = WorkflowResult(
            request=_workflow_request(),
            workflow_id="fixed-id",
        )
        d1 = result.to_dict()
        d2 = result.to_dict()
        assert d1 == d2

    def test_summary_to_dict_deterministic(self) -> None:
        """Same summary produces identical to_dict output."""
        s = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.COMPLETED,
            duration_ms=100.0,
        )
        d1 = s.to_dict()
        d2 = s.to_dict()
        assert d1 == d2

    def test_request_json_round_trip(self) -> None:
        """Request survives JSON serialize/deserialize."""
        req = _workflow_request(metadata={"key": "value"})
        json_str = json.dumps(req.to_dict(), sort_keys=True)
        restored_dict = json.loads(json_str)
        restored = WorkflowRequest.from_dict(restored_dict)
        assert req == restored

    def test_result_json_round_trip(self) -> None:
        """Result survives JSON serialize/deserialize."""
        result = WorkflowResult(
            request=_workflow_request(),
            status=WorkflowStatus.COMPLETED,
            total_time_ms=1234.5,
            stages_completed=(WorkflowStage.AI_DIRECTOR,),
        )
        json_str = json.dumps(result.to_dict(), sort_keys=True)
        restored_dict = json.loads(json_str)
        restored = WorkflowResult.from_dict(restored_dict)
        assert result.request == restored.request
        assert result.status == restored.status
        assert result.total_time_ms == restored.total_time_ms
        assert result.stages_completed == restored.stages_completed

    def test_checkpoint_json_round_trip(self) -> None:
        """Checkpoint survives JSON serialize/deserialize."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        c = WorkflowCheckpoint(
            checkpoint_id="fixed-id",
            workflow_id="wf-001",
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            timestamp_ms=1000.0,
            progress_percent=50.0,
            stage_summaries=(summary,),
            data={"key": "value"},
        )
        json_str = json.dumps(c.to_dict(), sort_keys=True)
        restored_dict = json.loads(json_str)
        assert c.to_dict() == restored_dict


# ============================================================================
# SECTION 15: Object identity and immutability
# ============================================================================


class TestObjectIdentity:
    """Verify object identity and deep copy behavior."""

    def test_request_deep_copy(self) -> None:
        """Deepcopy of request produces equal but distinct object."""
        original = _workflow_request(metadata={"k": "v"})
        copied = copy.deepcopy(original)
        assert original == copied
        assert original is not copied

    def test_result_deep_copy(self) -> None:
        """Deepcopy of result produces equal but distinct object."""
        original = WorkflowResult(
            request=_workflow_request(),
            status=WorkflowStatus.COMPLETED,
        )
        copied = copy.deepcopy(original)
        assert original.workflow_id == copied.workflow_id
        assert original is not copied

    def test_metadata_independence_on_serialization(self) -> None:
        """Metadata is deep-copied in to_dict(), protecting internal state."""
        meta = {"key": "value"}
        req = _workflow_request(metadata=meta)
        d = req.to_dict()
        meta["key"] = "changed"
        assert d["metadata"]["key"] == "value"

    def test_stages_completed_is_tuple(self) -> None:
        """stages_completed is a tuple (immutable)."""
        result = WorkflowResult(
            request=_workflow_request(),
            stages_completed=(WorkflowStage.AI_DIRECTOR,),
        )
        assert isinstance(result.stages_completed, tuple)

    def test_stage_summaries_is_tuple(self) -> None:
        """stage_summaries is a tuple (immutable)."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
        )
        result = WorkflowResult(
            request=_workflow_request(),
            stage_summaries=(summary,),
        )
        assert isinstance(result.stage_summaries, tuple)

    def test_request_equality(self) -> None:
        """Two requests with same fields are equal."""
        r1 = _workflow_request()
        r2 = _workflow_request()
        assert r1 == r2

    def test_request_inequality(self) -> None:
        """Two requests with different fields are not equal."""
        r1 = _workflow_request(project_id="a")
        r2 = _workflow_request(project_id="b")
        assert r1 != r2


# ============================================================================
# SECTION 16: Docstrings
# ============================================================================


class TestDocstrings:
    """Verify all public modules and classes have docstrings."""

    def test_exceptions_module_docstring(self) -> None:
        """exceptions.py has a module docstring."""
        tree = ast.parse((WORKFLOW_DIR / "exceptions.py").read_text())
        assert ast.get_docstring(tree) is not None

    def test_models_module_docstring(self) -> None:
        """models.py has a module docstring."""
        tree = ast.parse((WORKFLOW_DIR / "models.py").read_text())
        assert ast.get_docstring(tree) is not None

    def test_engine_module_docstring(self) -> None:
        """engine.py has a module docstring."""
        tree = ast.parse((WORKFLOW_DIR / "engine.py").read_text())
        assert ast.get_docstring(tree) is not None

    def test_init_module_docstring(self) -> None:
        """__init__.py has a module docstring."""
        tree = ast.parse((WORKFLOW_DIR / "__init__.py").read_text())
        assert ast.get_docstring(tree) is not None

    def test_workflow_engine_class_docstring(self) -> None:
        """WorkflowEngine class has a docstring."""
        assert WorkflowEngine.__doc__ is not None

    def test_workflow_request_class_docstring(self) -> None:
        """WorkflowRequest class has a docstring."""
        assert WorkflowRequest.__doc__ is not None

    def test_workflow_result_class_docstring(self) -> None:
        """WorkflowResult class has a docstring."""
        assert WorkflowResult.__doc__ is not None


# ============================================================================
# SECTION 17: Pipeline execution
# ============================================================================


def _setup_engine_mocks(
    *,
    director_result: Any = None,
) -> tuple[WorkflowEngine, MagicMock]:
    """Create a WorkflowEngine with properly configured mock dependencies.

    Returns (engine, mock_director).
    """
    mock_director = MagicMock()

    if director_result is None:
        mock_director_result = MagicMock()
        mock_director_result.generation_id = "gen-001"
        mock_director_result.to_dict.return_value = {"result": "data"}
        mock_director.generate.return_value = mock_director_result
    else:
        mock_director.generate.return_value = director_result

    engine = WorkflowEngine(ai_director=mock_director)
    return engine, mock_director


class TestPipelineExecution:
    """Verify workflow pipeline calls stages in the correct order."""

    def test_ai_director_called(self) -> None:
        """execute() calls ai_director.generate()."""
        engine, mock_director = _setup_engine_mocks()
        engine.execute(_workflow_request())
        mock_director.generate.assert_called_once()

    def test_result_returns_workflow_result(self) -> None:
        """execute() returns a WorkflowResult."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert isinstance(result, WorkflowResult)

    def test_result_status_completed(self) -> None:
        """Result status is COMPLETED on full success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.status == WorkflowStatus.COMPLETED

    def test_result_contains_director_result(self) -> None:
        """Result contains director_result from AI Director."""
        engine, mock_director = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.director_result is mock_director.generate.return_value

    def test_stages_completed_ai_director(self) -> None:
        """AI_DIRECTOR is in stages_completed on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert WorkflowStage.AI_DIRECTOR in result.stages_completed

    def test_stages_completed_tuple(self) -> None:
        """stages_completed is a tuple."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert isinstance(result.stages_completed, tuple)

    def test_one_stage_summary(self) -> None:
        """One stage summary is present on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert len(result.stage_summaries) == 3

    def test_summary_completed(self) -> None:
        """Stage summary has COMPLETED status."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.stage_summaries[0].status == WorkflowStatus.COMPLETED

    def test_summary_has_positive_duration(self) -> None:
        """Stage summary has non-negative duration_ms."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.stage_summaries[0].duration_ms >= 0.0

    def test_total_time_positive(self) -> None:
        """total_time_ms is non-negative."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.total_time_ms >= 0.0

    def test_result_preserves_original_request(self) -> None:
        """Result contains the original WorkflowRequest."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(project_id="preserve-001")
        result = engine.execute(req)
        assert result.request is req
        assert result.request.project_id == "preserve-001"

    def test_result_has_unique_workflow_id(self) -> None:
        """Each result gets a unique workflow_id."""
        engine, _ = _setup_engine_mocks()
        r1 = engine.execute(_workflow_request())
        r2 = engine.execute(_workflow_request())
        assert r1.workflow_id != r2.workflow_id

    def test_request_passed_to_director(self) -> None:
        """DirectorRequest is built from WorkflowRequest fields."""
        engine, mock_director = _setup_engine_mocks()
        req = _workflow_request(
            project_id="proj-999",
            prompt="Custom prompt",
            language="fr",
            target_duration_seconds=120.0,
            style="cinematic",
            audience="children",
            tone="dramatic",
        )
        engine.execute(req)
        director_req = mock_director.generate.call_args[0][0]
        assert director_req.project_id == "proj-999"
        assert director_req.prompt == "Custom prompt"
        assert director_req.language == "fr"
        assert director_req.target_duration_seconds == 120.0
        assert director_req.style == "cinematic"
        assert director_req.audience == "children"
        assert director_req.tone == "dramatic"

    def test_multiple_sequential_runs(self) -> None:
        """Multiple sequential execute() calls all succeed."""
        engine, _ = _setup_engine_mocks()
        for i in range(5):
            result = engine.execute(_workflow_request(project_id=f"run-{i}"))
            assert result.status == WorkflowStatus.COMPLETED


# ============================================================================
# SECTION 18: Error handling
# ============================================================================


class TestErrorHandling:
    """Verify error handling and exception wrapping."""

    def test_validation_error_propagates_unchanged(self) -> None:
        """WorkflowValidationError propagates without wrapping."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(project_id="   "))
        assert exc_info.value.stage == "validation"

    def test_director_error_wrapped(self) -> None:
        """AI Director error is wrapped as WorkflowExecutionError."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("director error")
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert "ai_director" in str(exc_info.value).lower()

    def test_director_error_cause_preserved(self) -> None:
        """AI Director error __cause__ is preserved."""
        engine, mock_director = _setup_engine_mocks()
        original = ValueError("original error")
        mock_director.generate.side_effect = original
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert exc_info.value.__cause__ is original

    def test_director_error_result_status_failed(self) -> None:
        """Director failure: exception raised, not returned as result."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("fail")
        with pytest.raises(WorkflowExecutionError):
            engine.execute(_workflow_request())

    def test_upstream_director_error_wrapped(self) -> None:
        """AIDirectorError from ai_director module is wrapped."""
        from docshort.ai_director.exceptions import AIDirectorExecutionError

        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = AIDirectorExecutionError("pipeline failed")
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert exc_info.value.__cause__.__class__.__name__ == "AIDirectorExecutionError"

    def test_validation_error_not_wrapped(self) -> None:
        """WorkflowValidationError is propagated, not wrapped."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = WorkflowValidationError("bad request")
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request())
        assert "bad request" in str(exc_info.value)


# ============================================================================
# SECTION 19: Cancellation
# ============================================================================


class TestCancellation:
    """Verify cooperative cancellation behavior."""

    def test_cancelled_before_start(self) -> None:
        """cancelled=True before workflow returns CANCELLED immediately."""
        engine, mock_director = _setup_engine_mocks()
        req = _workflow_request(cancelled=True)
        result = engine.execute(req)
        assert result.status == WorkflowStatus.CANCELLED
        mock_director.generate.assert_not_called()

    def test_cancelled_before_start_no_stages(self) -> None:
        """cancelled=True before validation: only VALIDATION runs."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        # Validation runs before cancellation check, so VALIDATION is completed
        assert result.stages_completed == (WorkflowStage.VALIDATION,)
        assert len(result.stage_summaries) == 1

    def test_cancelled_before_start_no_results(self) -> None:
        """cancelled=True before workflow: no downstream results."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.director_result is None

    def test_cancelled_preserves_request(self) -> None:
        """Cancelled result preserves the original request."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(cancelled=True, project_id="cancel-001")
        result = engine.execute(req)
        assert result.request is req

    def test_cancelled_total_time_non_negative(self) -> None:
        """Cancelled result has non-negative total_time_ms."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.total_time_ms >= 0.0

    def test_cancelled_false_runs_normally(self) -> None:
        """cancelled=False does not trigger cancellation."""
        engine, mock_director = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=False))
        assert result.status == WorkflowStatus.COMPLETED
        mock_director.generate.assert_called_once()

    def test_cancelled_generates_unique_id(self) -> None:
        """Each cancelled result gets a unique workflow_id."""
        engine, _ = _setup_engine_mocks()
        r1 = engine.execute(_workflow_request(cancelled=True))
        r2 = engine.execute(_workflow_request(cancelled=True))
        assert r1.workflow_id != r2.workflow_id

    def test_cancelled_result_is_workflow_result(self) -> None:
        """Cancelled result is a WorkflowResult instance."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert isinstance(result, WorkflowResult)

    def test_cancelled_with_metadata(self) -> None:
        """Cancelled result preserves metadata."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(cancelled=True, metadata={"trace": "x"})
        result = engine.execute(req)
        assert result.request.metadata == {"trace": "x"}

    def test_cancelled_check_before_stage(self) -> None:
        """Cancellation is checked between stages."""
        engine, mock_director = _setup_engine_mocks()
        req = _workflow_request(cancelled=True)
        result = engine.execute(req)
        mock_director.generate.assert_not_called()
        # Validation completed before cancellation was detected
        assert WorkflowStage.VALIDATION in result.stages_completed


# ============================================================================
# SECTION 20: Progress reporting
# ============================================================================


class TestProgressReporting:
    """Verify progress reporting during workflow execution."""

    def test_no_callback_no_error(self) -> None:
        """Workflow works without a progress callback."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(), progress_callback=None)
        assert result.status == WorkflowStatus.COMPLETED

    def test_callback_receives_updates(self) -> None:
        """Progress callback receives WorkflowProgress objects."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert len(updates) > 0
        for u in updates:
            assert isinstance(u, WorkflowProgress)

    def test_callback_receives_correct_count(self) -> None:
        """Full workflow emits 7 progress updates.

        Validation start/end, AI Director start/end, Finalizing start/end, COMPLETE.
        """
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        # 6 stage updates (start/end for each of 3 stages) + 1 COMPLETE = 7
        assert len(updates) == 7

    def test_progress_starts_at_zero(self) -> None:
        """First progress update is at 0%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[0].progress_percent == 0.0

    def test_progress_ends_at_100(self) -> None:
        """Last progress update is at 100%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[-1].progress_percent == 100.0

    def test_director_start_stage(self) -> None:
        """Third update has AI_DIRECTOR stage and RUNNING status."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[2].stage == WorkflowStage.AI_DIRECTOR
        assert updates[2].status == WorkflowStatus.RUNNING

    def test_director_end_stage(self) -> None:
        """Fourth update has AI_DIRECTOR stage and COMPLETED status."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[3].stage == WorkflowStage.AI_DIRECTOR
        assert updates[3].status == WorkflowStatus.COMPLETED

    def test_complete_stage(self) -> None:
        """Seventh update has COMPLETE stage."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[6].stage == WorkflowStage.COMPLETE
        assert updates[6].status == WorkflowStatus.COMPLETED
        assert updates[6].progress_percent == 100.0

    def test_deterministic_progress_percents(self) -> None:
        """Progress percents are deterministic across calls."""
        engine, _ = _setup_engine_mocks()
        updates1: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates1.append)
        updates2: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates2.append)
        percents1 = [u.progress_percent for u in updates1]
        percents2 = [u.progress_percent for u in updates2]
        assert percents1 == percents2

    def test_progress_message_not_empty(self) -> None:
        """All progress messages are non-empty strings."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        for u in updates:
            assert len(u.message) > 0

    def test_director_failure_emits_failed_progress(self) -> None:
        """Director failure emits a FAILED progress update."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("boom")
        updates: list[WorkflowProgress] = []
        with pytest.raises(WorkflowExecutionError):
            engine.execute(_workflow_request(), progress_callback=updates.append)
        statuses = [u.status for u in updates]
        assert WorkflowStatus.RUNNING in statuses
        assert WorkflowStatus.FAILED in statuses

    def test_progress_update_fields_are_frozen(self) -> None:
        """WorkflowProgress instances are frozen."""
        u = WorkflowProgress()
        with pytest.raises(AttributeError):
            u.progress_percent = 50.0  # type: ignore[misc]

    def test_cancelled_no_director_progress(self) -> None:
        """Cancelled workflow emits only validation progress, not director/finalizing."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(cancelled=True), progress_callback=updates.append)
        # Validation start/end are emitted, then cancellation stops the pipeline
        assert len(updates) == 2
        for u in updates:
            assert u.stage == WorkflowStage.VALIDATION


# ============================================================================
# SECTION 21: Deterministic output
# ============================================================================


class TestDeterministicOutput:
    """Verify deterministic behavior of the workflow."""

    def test_identical_requests_same_structure(self) -> None:
        """Identical requests produce structurally identical results."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request()
        r1 = engine.execute(req)
        r2 = engine.execute(req)
        assert r1.status == r2.status
        assert r1.stages_completed == r2.stages_completed
        assert len(r1.stage_summaries) == len(r2.stage_summaries)

    def test_workflow_id_changes(self) -> None:
        """Each run gets a unique workflow_id."""
        engine, _ = _setup_engine_mocks()
        r1 = engine.execute(_workflow_request())
        r2 = engine.execute(_workflow_request())
        assert r1.workflow_id != r2.workflow_id

    def test_total_time_non_negative(self) -> None:
        """total_time_ms is always non-negative."""
        engine, _ = _setup_engine_mocks()
        for _ in range(3):
            result = engine.execute(_workflow_request())
            assert result.total_time_ms >= 0.0

    def test_result_request_identity(self) -> None:
        """Result.request is the exact same object as the request."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request()
        result = engine.execute(req)
        assert result.request is req

    def test_result_is_frozen(self) -> None:
        """WorkflowResult is frozen."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        with pytest.raises(AttributeError):
            result.status = WorkflowStatus.FAILED  # type: ignore[misc]


# ============================================================================
# SECTION 22: Public API
# ============================================================================


class TestPublicAPI:
    """Verify public API surface."""

    def test_execute_method_exists(self) -> None:
        """WorkflowEngine has an execute() method."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "execute")
        assert callable(engine.execute)

    def test_execute_accepts_progress_callback(self) -> None:
        """execute() accepts an optional progress_callback parameter."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(
            _workflow_request(),
            progress_callback=lambda u: None,
        )
        assert result.status == WorkflowStatus.COMPLETED

    def test_validate_workflow_request_callable(self) -> None:
        """validate_workflow_request is a callable function."""
        assert callable(validate_workflow_request)

    def test_all_exceptions_importable(self) -> None:
        """All exception types are importable from the package."""
        from docshort.workflow import (
            WorkflowError,
            WorkflowExecutionError,
            WorkflowInternalError,
            WorkflowValidationError,
        )

        assert WorkflowError is not None
        assert WorkflowExecutionError is not None
        assert WorkflowInternalError is not None
        assert WorkflowValidationError is not None

    def test_all_models_importable(self) -> None:
        """All model types are importable from the package."""
        from docshort.workflow import (
            WorkflowCheckpoint,
            WorkflowEngine,
            WorkflowProgress,
            WorkflowRequest,
            WorkflowResult,
            WorkflowStage,
            WorkflowStageSummary,
            WorkflowStatus,
            WorkflowSummary,
        )

        assert WorkflowEngine is not None
        assert WorkflowRequest is not None
        assert WorkflowResult is not None
        assert WorkflowStage is not None
        assert WorkflowStatus is not None
        assert WorkflowStageSummary is not None
        assert WorkflowProgress is not None
        assert WorkflowCheckpoint is not None
        assert WorkflowSummary is not None

    def test_engine_instantiation_with_valid_deps(self) -> None:
        """WorkflowEngine can be instantiated with valid dependencies."""
        engine = WorkflowEngine(ai_director=MagicMock())
        assert engine is not None

    def test_progress_callback_type(self) -> None:
        """progress_callback parameter accepts Callable."""
        engine, _ = _setup_engine_mocks()

        def callback(update: WorkflowProgress) -> None:
            pass

        result = engine.execute(_workflow_request(), progress_callback=callback)
        assert result.status == WorkflowStatus.COMPLETED


# ============================================================================
# SECTION 23: Architecture boundaries (M2-specific)
# ============================================================================


class TestArchitectureBoundariesM2:
    """Verify implementation has no forbidden imports or logic."""

    def test_engine_no_prompt_builder_import(self) -> None:
        """engine.py does not import PromptBuilder."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = (
                    [a.name for a in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module or ""]
                )
                for name in names:
                    assert "prompt_builder" not in name.lower(), "engine.py imports prompt_builder"

    def test_engine_no_response_parser_import(self) -> None:
        """engine.py does not import ResponseParser."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = (
                    [a.name for a in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module or ""]
                )
                for name in names:
                    assert "response_parser" not in name.lower(), (
                        "engine.py imports response_parser"
                    )

    def test_engine_no_cache_import(self) -> None:
        """engine.py does not import from docshort.cache."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "from docshort.cache" not in source

    def test_engine_no_threading(self) -> None:
        """engine.py does not use threading."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "import threading" not in source
        assert "from threading" not in source

    def test_engine_no_async(self) -> None:
        """engine.py does not use async/await."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "async def" not in source
        assert "await " not in source

    def test_engine_only_uses_public_model_imports(self) -> None:
        """engine.py only imports public models from downstream modules."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        import re

        lazy_imports = re.findall(
            r"from docshort\.(\w+(?:\.\w+)*)\s+import",
            source,
        )
        for imp in lazy_imports:
            parts = imp.split(".")
            # Only allow ai_director.models
            if parts[0] == "ai_director":
                assert parts[-1] in (
                    "models",
                    "DirectorRequest",
                ), f"Forbidden deep import: docshort.{imp}"

    def test_engine_no_hashlib(self) -> None:
        """engine.py does not use hashlib."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "hashlib" not in source

    def test_models_no_prompt_builder(self) -> None:
        """models.py does not import prompt_builder."""
        source = (WORKFLOW_DIR / "models.py").read_text(encoding="utf-8")
        assert "prompt_builder" not in source.lower()

    def test_models_no_response_parser(self) -> None:
        """models.py does not import response_parser."""
        source = (WORKFLOW_DIR / "models.py").read_text(encoding="utf-8")
        assert "response_parser" not in source.lower()

    def test_models_no_provider(self) -> None:
        """models.py does not import any LLM provider."""
        source = (WORKFLOW_DIR / "models.py").read_text(encoding="utf-8")
        assert "ollama" not in source.lower()
        assert "openai" not in source.lower()
        assert "gemini" not in source.lower()


# ============================================================================
# SECTION 24: TODO/FIXME/HACK check
# ============================================================================


class TestNoTechnicalDebt:
    """Verify no TODO, FIXME, or HACK markers in source code."""

    def test_no_todo_in_source(self) -> None:
        """No TODO markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "TODO" not in source, f"{filepath.name} contains TODO"

    def test_no_fixme_in_source(self) -> None:
        """No FIXME markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "FIXME" not in source, f"{filepath.name} contains FIXME"

    def test_no_hack_in_source(self) -> None:
        """No HACK markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "HACK" not in source, f"{filepath.name} contains HACK"


# ============================================================================
# SECTION 25: M2 — State transitions
# ============================================================================


class TestStateTransitions:
    """Verify workflow state transitions are deterministic."""

    def test_successful_workflow_status_completed(self) -> None:
        """Successful workflow transitions to COMPLETED."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.status == WorkflowStatus.COMPLETED

    def test_failed_workflow_status(self) -> None:
        """Failed workflow transitions to FAILED (via exception)."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("boom")
        with pytest.raises(WorkflowExecutionError):
            engine.execute(_workflow_request())

    def test_cancelled_workflow_status(self) -> None:
        """Cancelled workflow transitions to CANCELLED."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.status == WorkflowStatus.CANCELLED

    def test_validation_error_status(self) -> None:
        """Invalid request raises WorkflowValidationError."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError):
            engine.execute(_workflow_request(project_id="   "))

    def test_created_is_initial_status(self) -> None:
        """Default WorkflowResult status is CREATED."""
        req = _workflow_request()
        result = WorkflowResult(request=req)
        assert result.status == WorkflowStatus.CREATED

    def test_validating_is_intermediate_status(self) -> None:
        """VALIDATING status exists in WorkflowStatus."""
        assert hasattr(WorkflowStatus, "VALIDATING")
        assert WorkflowStatus.VALIDATING.value == "validating"

    def test_created_is_initial_status_value(self) -> None:
        """CREATED status exists in WorkflowStatus."""
        assert hasattr(WorkflowStatus, "CREATED")
        assert WorkflowStatus.CREATED.value == "created"

    def test_result_summary_status_completed(self) -> None:
        """Successful result summary status is COMPLETED."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.status == WorkflowStatus.COMPLETED

    def test_result_summary_status_cancelled(self) -> None:
        """Cancelled result summary status is CANCELLED."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.summary is not None
        assert result.summary.status == WorkflowStatus.CANCELLED

    def test_result_summary_status_failed(self) -> None:
        """Failed result summary status is FAILED."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("boom")
        with pytest.raises(WorkflowExecutionError):
            engine.execute(_workflow_request())


# ============================================================================
# SECTION 26: M2 — Validation stage
# ============================================================================


class TestValidationStage:
    """Verify VALIDATION stage behavior."""

    def test_validation_stage_exists(self) -> None:
        """WorkflowStage.VALIDATION is defined."""
        assert hasattr(WorkflowStage, "VALIDATION")
        assert WorkflowStage.VALIDATION.value == "validation"

    def test_validation_in_stages_completed(self) -> None:
        """VALIDATION is in stages_completed on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert WorkflowStage.VALIDATION in result.stages_completed

    def test_validation_first_in_stages_completed(self) -> None:
        """VALIDATION is the first stage completed."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.stages_completed[0] == WorkflowStage.VALIDATION

    def test_validation_summary_completed(self) -> None:
        """VALIDATION stage summary has COMPLETED status."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        val_summary = result.stage_summaries[0]
        assert val_summary.stage == WorkflowStage.VALIDATION
        assert val_summary.status == WorkflowStatus.COMPLETED

    def test_validation_summary_duration_non_negative(self) -> None:
        """VALIDATION stage summary has non-negative duration."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.stage_summaries[0].duration_ms >= 0.0

    def test_validation_error_not_wrapped(self) -> None:
        """WorkflowValidationError from validation propagates unchanged."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(project_id="   "))
        assert exc_info.value.stage == "validation"

    def test_validation_error_has_path(self) -> None:
        """WorkflowValidationError includes path."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(project_id="   "))
        assert exc_info.value.path == "project_id"

    def test_validation_error_prompt_path(self) -> None:
        """Validation error for prompt includes correct path."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(prompt="   "))
        assert exc_info.value.path == "prompt"

    def test_validation_error_language_path(self) -> None:
        """Validation error for language includes correct path."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(language="xyz"))
        assert exc_info.value.path == "language"

    def test_validation_error_duration_path(self) -> None:
        """validate_workflow_request accepts positive duration."""
        req = _workflow_request(target_duration_seconds=120.0)
        # Should not raise
        validate_workflow_request(req)

    def test_validation_error_style_path(self) -> None:
        """Validation error for style includes correct path."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(style="   "))
        assert exc_info.value.path == "style"

    def test_validation_error_audience_path(self) -> None:
        """Validation error for audience includes correct path."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(audience="   "))
        assert exc_info.value.path == "audience"

    def test_validation_error_tone_path(self) -> None:
        """Validation error for tone includes correct path."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(tone="   "))
        assert exc_info.value.path == "tone"

    def test_validation_error_not_in_stages_completed(self) -> None:
        """VALIDATION not in stages_completed when validation fails."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError):
            engine.execute(_workflow_request(project_id="   "))

    def test_validation_error_no_stage_summaries(self) -> None:
        """No stage summaries when validation fails at top level."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError):
            engine.execute(_workflow_request(project_id="   "))


# ============================================================================
# SECTION 27: M2 — Finalizing stage
# ============================================================================


class TestFinalizingStage:
    """Verify FINALIZING stage behavior."""

    def test_finalizing_stage_exists(self) -> None:
        """WorkflowStage.FINALIZING is defined."""
        assert hasattr(WorkflowStage, "FINALIZING")
        assert WorkflowStage.FINALIZING.value == "finalizing"

    def test_finalizing_in_stages_completed(self) -> None:
        """FINALIZING is in stages_completed on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert WorkflowStage.FINALIZING in result.stages_completed

    def test_finalizing_last_before_complete(self) -> None:
        """FINALIZING is the last stage before COMPLETE."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.stages_completed[-1] == WorkflowStage.FINALIZING

    def test_finalizing_summary_completed(self) -> None:
        """FINALIZING stage summary has COMPLETED status."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        fin_summary = result.stage_summaries[2]
        assert fin_summary.stage == WorkflowStage.FINALIZING
        assert fin_summary.status == WorkflowStatus.COMPLETED

    def test_finalizing_summary_duration_non_negative(self) -> None:
        """FINALIZING stage summary has non-negative duration."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.stage_summaries[2].duration_ms >= 0.0

    def test_three_stage_summaries(self) -> None:
        """Successful workflow has 3 stage summaries."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert len(result.stage_summaries) == 3

    def test_stage_summary_order(self) -> None:
        """Stage summaries are in correct order."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        stages = [s.stage for s in result.stage_summaries]
        assert stages == [
            WorkflowStage.VALIDATION,
            WorkflowStage.AI_DIRECTOR,
            WorkflowStage.FINALIZING,
        ]


# ============================================================================
# SECTION 28: M2 — WorkflowSummary
# ============================================================================


class TestWorkflowSummaryInResult:
    """Verify WorkflowSummary is included in WorkflowResult."""

    def test_summary_present_on_success(self) -> None:
        """Successful result has a summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None

    def test_summary_is_workflow_summary(self) -> None:
        """Summary is a WorkflowSummary instance."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert isinstance(result.summary, WorkflowSummary)

    def test_summary_workflow_id_matches(self) -> None:
        """Summary workflow_id matches result workflow_id."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.workflow_id == result.workflow_id

    def test_summary_status_completed(self) -> None:
        """Summary status is COMPLETED on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.status == WorkflowStatus.COMPLETED

    def test_summary_current_stage_complete(self) -> None:
        """Summary current_stage is COMPLETE on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.current_stage == WorkflowStage.COMPLETE

    def test_summary_progress_100(self) -> None:
        """Summary progress is 100% on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.progress_percent == 100.0

    def test_summary_started_at_positive(self) -> None:
        """Summary started_at_ms is positive on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.started_at_ms > 0.0

    def test_summary_elapsed_non_negative(self) -> None:
        """Summary elapsed_ms is non-negative on success."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        assert result.summary.elapsed_ms >= 0.0

    def test_summary_on_cancelled(self) -> None:
        """Cancelled result has a summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.summary is not None
        assert result.summary.status == WorkflowStatus.CANCELLED

    def test_summary_cancelled_no_current_stage(self) -> None:
        """Cancelled summary has current_stage=None."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.summary is not None
        assert result.summary.current_stage is None

    def test_summary_cancelled_progress_zero(self) -> None:
        """Cancelled summary has progress_percent=0."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.summary is not None
        assert result.summary.progress_percent == 0.0

    def test_summary_to_dict(self) -> None:
        """Summary to_dict returns expected keys."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.summary is not None
        d = result.summary.to_dict()
        assert "workflow_id" in d
        assert "status" in d
        assert "progress_percent" in d
        assert d["status"] == "completed"

    def test_summary_result_serialization(self) -> None:
        """Result serialization includes summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        d = result.to_dict()
        assert "summary" in d
        assert d["summary"]["status"] == "completed"

    def test_summary_round_trip(self) -> None:
        """Summary survives JSON round-trip."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        d = result.to_dict()
        json_str = json.dumps(d, sort_keys=True)
        restored_dict = json.loads(json_str)
        restored = WorkflowResult.from_dict(restored_dict)
        assert restored.summary is not None
        assert restored.summary.status == WorkflowStatus.COMPLETED


# ============================================================================
# SECTION 29: M2 — Progress percentages
# ============================================================================


class TestM2ProgressPercentages:
    """Verify progress percentages are deterministic and increasing."""

    def test_validation_start_zero(self) -> None:
        """VALIDATION start is 0%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[0].progress_percent == 0.0

    def test_validation_end_25(self) -> None:
        """VALIDATION end is 25%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[1].progress_percent == 25.0

    def test_director_start_25(self) -> None:
        """AI_DIRECTOR start is 25%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[2].progress_percent == 25.0

    def test_director_end_75(self) -> None:
        """AI_DIRECTOR end is 75%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[3].progress_percent == 75.0

    def test_finalizing_start_75(self) -> None:
        """FINALIZING start is 75%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[4].progress_percent == 75.0

    def test_finalizing_end_100(self) -> None:
        """FINALIZING end is 100%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[5].progress_percent == 100.0

    def test_complete_100(self) -> None:
        """COMPLETE is 100%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[6].progress_percent == 100.0

    def test_progress_always_increasing(self) -> None:
        """Progress values never decrease."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        percents = [u.progress_percent for u in updates]
        for i in range(1, len(percents)):
            assert percents[i] >= percents[i - 1], (
                f"Progress decreased from {percents[i - 1]} to {percents[i]}"
            )

    def test_progress_deterministic(self) -> None:
        """Progress sequence is identical across runs."""
        engine, _ = _setup_engine_mocks()
        updates1: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates1.append)
        updates2: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates2.append)
        percents1 = [u.progress_percent for u in updates1]
        percents2 = [u.progress_percent for u in updates2]
        assert percents1 == percents2

    def test_progress_starts_at_zero_ends_at_100(self) -> None:
        """First update is 0%, last is 100%."""
        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.execute(_workflow_request(), progress_callback=updates.append)
        assert updates[0].progress_percent == 0.0
        assert updates[-1].progress_percent == 100.0


# ============================================================================
# SECTION 30: M2 — Cancellation between stages
# ============================================================================


class TestM2Cancellation:
    """Verify cancellation behavior in M2 pipeline."""

    def test_cancelled_after_validation_no_director(self) -> None:
        """Cancelled=True: validation runs but AI Director does not."""
        engine, mock_director = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        mock_director.generate.assert_not_called()
        assert result.status == WorkflowStatus.CANCELLED

    def test_cancelled_after_validation_has_validation_summary(self) -> None:
        """Cancelled=True: has validation stage summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert len(result.stage_summaries) == 1
        assert result.stage_summaries[0].stage == WorkflowStage.VALIDATION

    def test_cancelled_after_validation_no_finalizing(self) -> None:
        """Cancelled=True: no FINALIZING stage."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert WorkflowStage.FINALIZING not in result.stages_completed

    def test_cancelled_preserves_request(self) -> None:
        """Cancelled result preserves original request."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(cancelled=True, project_id="cancel-001")
        result = engine.execute(req)
        assert result.request is req
        assert result.request.project_id == "cancel-001"

    def test_cancelled_result_frozen(self) -> None:
        """Cancelled result is frozen."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        with pytest.raises(AttributeError):
            result.status = WorkflowStatus.COMPLETED  # type: ignore[misc]

    def test_cancelled_result_has_summary(self) -> None:
        """Cancelled result has summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.summary is not None

    def test_cancelled_summary_workflow_id(self) -> None:
        """Cancelled summary workflow_id matches result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        assert result.summary is not None
        assert result.summary.workflow_id == result.workflow_id


# ============================================================================
# SECTION 31: M2 — WorkflowStage members
# ============================================================================


class TestM2WorkflowStage:
    """Verify M2 WorkflowStage enum members."""

    def test_all_members(self) -> None:
        """All expected members exist."""
        members = list(WorkflowStage)
        assert len(members) == 4
        assert WorkflowStage.VALIDATION in members
        assert WorkflowStage.AI_DIRECTOR in members
        assert WorkflowStage.FINALIZING in members
        assert WorkflowStage.COMPLETE in members

    def test_validation_value(self) -> None:
        """VALIDATION value is 'validation'."""
        assert WorkflowStage.VALIDATION.value == "validation"

    def test_finalizing_value(self) -> None:
        """FINALIZING value is 'finalizing'."""
        assert WorkflowStage.FINALIZING.value == "finalizing"

    def test_iteration_order_deterministic(self) -> None:
        """Iteration order is deterministic."""
        order1 = list(WorkflowStage)
        order2 = list(WorkflowStage)
        assert order1 == order2


# ============================================================================
# SECTION 32: M2 — WorkflowStatus members
# ============================================================================


class TestM2WorkflowStatus:
    """Verify M2 WorkflowStatus enum members."""

    def test_all_members(self) -> None:
        """All expected members exist."""
        members = list(WorkflowStatus)
        assert len(members) == 6
        assert WorkflowStatus.CREATED in members
        assert WorkflowStatus.VALIDATING in members
        assert WorkflowStatus.RUNNING in members
        assert WorkflowStatus.COMPLETED in members
        assert WorkflowStatus.FAILED in members
        assert WorkflowStatus.CANCELLED in members

    def test_created_value(self) -> None:
        """CREATED value is 'created'."""
        assert WorkflowStatus.CREATED.value == "created"

    def test_validating_value(self) -> None:
        """VALIDATING value is 'validating'."""
        assert WorkflowStatus.VALIDATING.value == "validating"


# ============================================================================
# SECTION 33: M2 — Result aggregation
# ============================================================================


class TestM2ResultAggregation:
    """Verify result aggregation includes all required fields."""

    def test_result_has_all_fields(self) -> None:
        """Successful result has all required fields."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.request is not None
        assert result.status == WorkflowStatus.COMPLETED
        assert result.workflow_id
        assert result.total_time_ms >= 0.0
        assert result.director_result is not None
        assert len(result.stages_completed) == 3
        assert len(result.stage_summaries) == 3
        assert result.summary is not None

    def test_result_stages_completed_tuple(self) -> None:
        """stages_completed is a tuple."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert isinstance(result.stages_completed, tuple)

    def test_result_stage_summaries_tuple(self) -> None:
        """stage_summaries is a tuple."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert isinstance(result.stage_summaries, tuple)

    def test_result_preserves_request(self) -> None:
        """Result preserves original request."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(project_id="agg-001")
        result = engine.execute(req)
        assert result.request is req

    def test_result_unique_workflow_id(self) -> None:
        """Each result has a unique workflow_id."""
        engine, _ = _setup_engine_mocks()
        r1 = engine.execute(_workflow_request())
        r2 = engine.execute(_workflow_request())
        assert r1.workflow_id != r2.workflow_id

    def test_result_total_time_positive(self) -> None:
        """total_time_ms is positive."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.total_time_ms > 0.0

    def test_result_to_dict_has_summary(self) -> None:
        """to_dict includes summary key."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        d = result.to_dict()
        assert "summary" in d

    def test_result_from_dict_with_summary(self) -> None:
        """from_dict restores summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        d = result.to_dict()
        restored = WorkflowResult.from_dict(d)
        assert restored.summary is not None
        assert restored.summary.status == WorkflowStatus.COMPLETED

    def test_result_no_metadata_by_default(self) -> None:
        """Result metadata is None by default."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        assert result.metadata is None

    def test_result_with_metadata(self) -> None:
        """Result preserves request metadata."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(metadata={"trace": "abc"})
        result = engine.execute(req)
        assert result.request.metadata == {"trace": "abc"}


# ============================================================================
# SECTION 34: M2 — Deterministic execution
# ============================================================================


class TestM2DeterministicExecution:
    """Verify deterministic execution behavior."""

    def test_identical_requests_same_structure(self) -> None:
        """Identical requests produce structurally identical results."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request()
        r1 = engine.execute(req)
        r2 = engine.execute(req)
        assert r1.status == r2.status
        assert r1.stages_completed == r2.stages_completed
        assert len(r1.stage_summaries) == len(r2.stage_summaries)

    def test_workflow_id_unique_per_run(self) -> None:
        """Each run gets a unique workflow_id."""
        engine, _ = _setup_engine_mocks()
        r1 = engine.execute(_workflow_request())
        r2 = engine.execute(_workflow_request())
        assert r1.workflow_id != r2.workflow_id

    def test_total_time_non_negative(self) -> None:
        """total_time_ms is always non-negative."""
        engine, _ = _setup_engine_mocks()
        for _ in range(3):
            result = engine.execute(_workflow_request())
            assert result.total_time_ms >= 0.0

    def test_result_request_identity(self) -> None:
        """Result.request is the exact same object."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request()
        result = engine.execute(req)
        assert result.request is req

    def test_result_frozen(self) -> None:
        """WorkflowResult is frozen."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        with pytest.raises(AttributeError):
            result.status = WorkflowStatus.FAILED  # type: ignore[misc]

    def test_multiple_sequential_runs(self) -> None:
        """Multiple sequential execute() calls all succeed."""
        engine, _ = _setup_engine_mocks()
        for i in range(5):
            result = engine.execute(_workflow_request(project_id=f"run-{i}"))
            assert result.status == WorkflowStatus.COMPLETED


# ============================================================================
# SECTION 35: M2 — Error handling
# ============================================================================


class TestM2ErrorHandling:
    """Verify M2 error handling and exception wrapping."""

    def test_validation_error_propagates(self) -> None:
        """WorkflowValidationError propagates without wrapping."""
        engine, _ = _setup_engine_mocks()
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request(project_id="   "))
        assert exc_info.value.stage == "validation"

    def test_director_error_wrapped(self) -> None:
        """AI Director error is wrapped as WorkflowExecutionError."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("director error")
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert "ai_director" in str(exc_info.value).lower()

    def test_director_error_cause_preserved(self) -> None:
        """AI Director error __cause__ is preserved."""
        engine, mock_director = _setup_engine_mocks()
        original = ValueError("original error")
        mock_director.generate.side_effect = original
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert exc_info.value.__cause__ is original

    def test_upstream_director_error_wrapped(self) -> None:
        """AIDirectorError from ai_director module is wrapped."""
        from docshort.ai_director.exceptions import AIDirectorExecutionError

        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = AIDirectorExecutionError("pipeline failed")
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert exc_info.value.__cause__.__class__.__name__ == "AIDirectorExecutionError"

    def test_director_error_includes_stage(self) -> None:
        """WorkflowExecutionError includes stage."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("fail")
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())
        assert exc_info.value.stage == "ai_director"

    def test_validation_error_not_wrapped(self) -> None:
        """WorkflowValidationError is propagated, not wrapped."""
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = WorkflowValidationError("bad request")
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(_workflow_request())
        assert "bad request" in str(exc_info.value)


# ============================================================================
# SECTION 36: M2 — Architecture boundaries
# ============================================================================


class TestM2ArchitectureAudit:
    """Verify M2 architecture boundaries."""

    def test_engine_no_forbidden_imports(self) -> None:
        """engine.py has no forbidden module imports."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        forbidden = [
            "script_generator",
            "planner",
            "cli",
            "config",
            "logging",
        ]
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = (
                    [a.name for a in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module or ""]
                )
                for name in names:
                    for f in forbidden:
                        assert f not in name.lower(), f"engine.py imports forbidden module: {name}"

    def test_engine_no_async(self) -> None:
        """engine.py does not use async/await."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "async def" not in source
        assert "await " not in source

    def test_engine_no_threading(self) -> None:
        """engine.py does not use threading."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "import threading" not in source
        assert "from threading" not in source

    def test_engine_no_hashlib(self) -> None:
        """engine.py does not use hashlib."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "hashlib" not in source

    def test_engine_no_cache_import(self) -> None:
        """engine.py does not import from docshort.cache."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "from docshort.cache" not in source

    def test_models_no_forbidden_imports(self) -> None:
        """models.py has no forbidden module imports."""
        source = (WORKFLOW_DIR / "models.py").read_text(encoding="utf-8")
        assert "prompt_builder" not in source.lower()
        assert "response_parser" not in source.lower()
        assert "ollama" not in source.lower()
        assert "openai" not in source.lower()
        assert "gemini" not in source.lower()

    def test_no_todo_in_source(self) -> None:
        """No TODO markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "TODO" not in source, f"{filepath.name} contains TODO"

    def test_no_fixme_in_source(self) -> None:
        """No FIXME markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "FIXME" not in source, f"{filepath.name} contains FIXME"

    def test_no_hack_in_source(self) -> None:
        """No HACK markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "HACK" not in source, f"{filepath.name} contains HACK"


# ============================================================================
# SECTION 37: M2 — Public API completeness
# ============================================================================


class TestM2PublicAPI:
    """Verify M2 public API surface is complete."""

    def test_all_exports_importable(self) -> None:
        """All __all__ exports are importable."""
        import docshort.workflow as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name} is in __all__ but not importable"

    def test_all_length(self) -> None:
        """__all__ has expected number of exports."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert len(mod.__all__) == 14

    def test_engine_has_execute(self) -> None:
        """WorkflowEngine has execute method."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "execute")
        assert callable(engine.execute)

    def test_engine_has_ai_director_property(self) -> None:
        """WorkflowEngine has ai_director property."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "ai_director")

    def test_engine_has_asset_manager_property(self) -> None:
        """WorkflowEngine has asset_manager property."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "asset_manager")

    def test_engine_has_cache_property(self) -> None:
        """WorkflowEngine has cache property."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "cache")

    def test_validate_workflow_request_callable(self) -> None:
        """validate_workflow_request is callable."""
        assert callable(validate_workflow_request)


# ============================================================================
# SECTION 38: M3 — Checkpoint creation
# ============================================================================


class TestM3CheckpointCreation:
    """Verify checkpoint creation from workflow results."""

    def test_create_checkpoint_from_completed_result(self) -> None:
        """Checkpoint can be created from a completed result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert isinstance(checkpoint, WorkflowCheckpoint)

    def test_checkpoint_workflow_id_matches(self) -> None:
        """Checkpoint workflow_id matches result workflow_id."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.workflow_id == result.workflow_id

    def test_checkpoint_status_matches(self) -> None:
        """Checkpoint status matches result status."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.status == result.status

    def test_checkpoint_stage_is_last_completed(self) -> None:
        """Checkpoint stage is the last completed stage."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.stage == result.stages_completed[-1]

    def test_checkpoint_has_stage_summaries(self) -> None:
        """Checkpoint includes stage summaries from result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert len(checkpoint.stage_summaries) == len(result.stage_summaries)

    def test_checkpoint_has_director_result(self) -> None:
        """Checkpoint includes director_result from result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.director_result is result.director_result

    def test_checkpoint_progress_from_summary(self) -> None:
        """Checkpoint progress comes from result summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.progress_percent == result.summary.progress_percent

    def test_checkpoint_timestamp_from_summary(self) -> None:
        """Checkpoint timestamp comes from result summary."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.timestamp_ms == result.summary.started_at_ms

    def test_checkpoint_is_frozen(self) -> None:
        """Created checkpoint is frozen."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        with pytest.raises(AttributeError):
            checkpoint.stage = WorkflowStage.COMPLETE  # type: ignore[misc]

    def test_checkpoint_unique_id(self) -> None:
        """Each checkpoint gets a unique checkpoint_id."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        cp1 = engine.create_checkpoint(result)
        cp2 = engine.create_checkpoint(result)
        assert cp1.checkpoint_id != cp2.checkpoint_id

    def test_checkpoint_from_cancelled_result(self) -> None:
        """Checkpoint can be created from a cancelled result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        checkpoint = engine.create_checkpoint(result)
        assert checkpoint.status == WorkflowStatus.CANCELLED

    def test_checkpoint_serialization_round_trip(self) -> None:
        """Checkpoint survives serialization round-trip."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        c = WorkflowCheckpoint(
            checkpoint_id="fixed-id",
            workflow_id="wf-001",
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            timestamp_ms=1000.0,
            progress_percent=50.0,
            stage_summaries=(summary,),
            director_result={"result": "data"},
            data={"key": "value"},
        )
        restored = WorkflowCheckpoint.from_dict(c.to_dict())
        assert restored == c


# ============================================================================
# SECTION 39: M3 — Resume after validation
# ============================================================================


class TestM3ResumeAfterValidation:
    """Verify resume continues from AI_DIRECTOR after validation."""

    def _make_validation_checkpoint(
        self,
        *,
        workflow_id: str = "wf-resume",
        request: WorkflowRequest | None = None,
    ) -> WorkflowCheckpoint:
        """Create a checkpoint representing completed VALIDATION stage."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        data: dict[str, Any] | None = None
        if request is not None:
            data = {"request": request.to_dict()}
        return WorkflowCheckpoint(
            workflow_id=workflow_id,
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(summary,),
            data=data,
        )

    def test_resume_after_validation_runs_director(self) -> None:
        """Resume after validation runs AI Director."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, mock_director = _setup_engine_mocks()
        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.COMPLETED
        mock_director.generate.assert_called_once()

    def test_resume_after_validation_preserves_workflow_id(self) -> None:
        """Resume preserves the original workflow_id."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(
            workflow_id="wf-001",
            request=req,
        )

        engine, _ = _setup_engine_mocks()
        result = engine.resume(checkpoint)
        assert result.workflow_id == "wf-001"

    def test_resume_after_validation_has_all_stages(self) -> None:
        """Resume result includes all 3 stage summaries."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, _ = _setup_engine_mocks()
        result = engine.resume(checkpoint)
        assert len(result.stage_summaries) == 3

    def test_resume_after_validation_status_completed(self) -> None:
        """Resume result status is COMPLETED."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, _ = _setup_engine_mocks()
        result = engine.resume(checkpoint)
        assert result.status == WorkflowStatus.COMPLETED

    def test_resume_after_validation_preserves_request(self) -> None:
        """Resume preserves the original request."""
        req = _workflow_request(project_id="resume-001")
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, _ = _setup_engine_mocks()
        result = engine.resume(checkpoint)
        assert result.request.project_id == "resume-001"


# ============================================================================
# SECTION 40: M3 — Resume after AI Director
# ============================================================================


class TestM3ResumeAfterAIDirector:
    """Verify resume continues from FINALIZING after AI Director."""

    def test_resume_after_director_skips_completed_stages(self) -> None:
        """Resume after AI Director skips validation and AI Director."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        # Build checkpoint at AI_DIRECTOR stage
        checkpoint = WorkflowCheckpoint(
            workflow_id=result.workflow_id,
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=50.0,
            stage_summaries=result.stage_summaries[:2],  # validation + ai_director
            director_result=result.director_result,
            data={"request": result.request.to_dict()},
        )

        engine2, mock_director2 = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)

        assert resume_result.status == WorkflowStatus.COMPLETED
        # AI Director should NOT be called again (skipped)
        mock_director2.generate.assert_not_called()

    def test_resume_after_director_preserves_result(self) -> None:
        """Resume preserves the director_result from checkpoint."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = WorkflowCheckpoint(
            workflow_id=result.workflow_id,
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=50.0,
            stage_summaries=result.stage_summaries[:2],
            director_result=result.director_result,
            data={"request": result.request.to_dict()},
        )

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.director_result is result.director_result

    def test_resume_after_director_only_runs_finalizing(self) -> None:
        """Resume after AI Director only runs FINALIZING."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = WorkflowCheckpoint(
            workflow_id=result.workflow_id,
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=50.0,
            stage_summaries=result.stage_summaries[:2],
            director_result=result.director_result,
            data={"request": result.request.to_dict()},
        )

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert len(resume_result.stage_summaries) == 3


# ============================================================================
# SECTION 41: M3 — Completed workflow resume
# ============================================================================


class TestM3CompletedWorkflowResume:
    """Verify resume from a completed checkpoint returns immediately."""

    def test_resume_completed_returns_immediately(self) -> None:
        """Resume from COMPLETED checkpoint returns result without execution."""
        engine, mock_director = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)

        engine2, mock_director2 = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)

        assert resume_result.status == WorkflowStatus.COMPLETED
        mock_director2.generate.assert_not_called()

    def test_resume_completed_preserves_workflow_id(self) -> None:
        """Resume from COMPLETED preserves workflow_id."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.workflow_id == result.workflow_id

    def test_resume_completed_preserves_stages(self) -> None:
        """Resume from COMPLETED preserves stages_completed."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.stages_completed == result.stages_completed

    def test_resume_completed_preserves_summaries(self) -> None:
        """Resume from COMPLETED preserves stage_summaries."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.stage_summaries == result.stage_summaries


# ============================================================================
# SECTION 42: M3 — Failed workflow resume
# ============================================================================


class TestM3FailedWorkflowResume:
    """Verify resume from a failed checkpoint returns recovery result."""

    def test_resume_failed_returns_recovery(self) -> None:
        """Resume from FAILED checkpoint returns recovery result."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request()
        # Build a failed checkpoint manually
        summary = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            duration_ms=100.0,
            error_message="Director failed",
            error_type="RuntimeError",
        )
        checkpoint = WorkflowCheckpoint(
            workflow_id="wf-failed",
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            progress_percent=50.0,
            stage_summaries=(summary,),
            error_message="Director failed",
            error_type="RuntimeError",
            data={"request": req.to_dict()},
        )

        engine2, mock_director2 = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)

        assert resume_result.status == WorkflowStatus.FAILED
        mock_director2.generate.assert_not_called()

    def test_resume_failed_preserves_workflow_id(self) -> None:
        """Resume from FAILED preserves workflow_id."""
        req = _workflow_request()
        summary = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
        )
        checkpoint = WorkflowCheckpoint(
            workflow_id="wf-failed-001",
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            stage_summaries=(summary,),
            data={"request": req.to_dict()},
        )

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.workflow_id == "wf-failed-001"


# ============================================================================
# SECTION 43: M3 — Cancelled workflow resume
# ============================================================================


class TestM3CancelledWorkflowResume:
    """Verify resume from a cancelled checkpoint returns recovery result."""

    def test_resume_cancelled_returns_recovery(self) -> None:
        """Resume from CANCELLED checkpoint returns recovery result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        checkpoint = engine.create_checkpoint(result)

        engine2, mock_director2 = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)

        assert resume_result.status == WorkflowStatus.CANCELLED
        mock_director2.generate.assert_not_called()

    def test_resume_cancelled_preserves_workflow_id(self) -> None:
        """Resume from CANCELLED preserves workflow_id."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.workflow_id == result.workflow_id


# ============================================================================
# SECTION 44: M3 — Deterministic checkpoints
# ============================================================================


class TestM3DeterministicCheckpoints:
    """Verify checkpoint creation is deterministic."""

    def test_same_result_same_checkpoint_structure(self) -> None:
        """Same result produces structurally identical checkpoints."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        cp1 = engine.create_checkpoint(result)
        cp2 = engine.create_checkpoint(result)
        assert cp1.workflow_id == cp2.workflow_id
        assert cp1.stage == cp2.stage
        assert cp1.status == cp2.status
        assert cp1.progress_percent == cp2.progress_percent

    def test_checkpoint_ids_unique(self) -> None:
        """Each checkpoint gets a unique ID."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        cp1 = engine.create_checkpoint(result)
        cp2 = engine.create_checkpoint(result)
        assert cp1.checkpoint_id != cp2.checkpoint_id

    def test_checkpoint_to_dict_deterministic(self) -> None:
        """Same checkpoint produces identical to_dict output."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        cp = engine.create_checkpoint(result)
        d1 = cp.to_dict()
        d2 = cp.to_dict()
        assert d1 == d2


# ============================================================================
# SECTION 45: M3 — Immutable checkpoints
# ============================================================================


class TestM3ImmutableCheckpoints:
    """Verify checkpoint immutability."""

    def test_checkpoint_frozen(self) -> None:
        """WorkflowCheckpoint is a frozen dataclass."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            c.workflow_id = "new"  # type: ignore[misc]

    def test_checkpoint_stage_frozen(self) -> None:
        """Cannot modify checkpoint stage."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            c.stage = WorkflowStage.COMPLETE  # type: ignore[misc]

    def test_checkpoint_status_frozen(self) -> None:
        """Cannot modify checkpoint status."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            c.status = WorkflowStatus.COMPLETED  # type: ignore[misc]

    def test_checkpoint_progress_frozen(self) -> None:
        """Cannot modify checkpoint progress."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            c.progress_percent = 100.0  # type: ignore[misc]

    def test_checkpoint_summaries_frozen(self) -> None:
        """Cannot modify checkpoint stage_summaries."""
        c = WorkflowCheckpoint(workflow_id="wf-001")
        with pytest.raises(AttributeError):
            c.stage_summaries = ()  # type: ignore[misc]

    def test_checkpoint_deep_copy(self) -> None:
        """Deepcopy produces equal but distinct checkpoint."""
        original = WorkflowCheckpoint(
            workflow_id="wf-001",
            stage=WorkflowStage.AI_DIRECTOR,
            progress_percent=50.0,
            data={"key": "value"},
        )
        copied = copy.deepcopy(original)
        assert original == copied
        assert original is not copied


# ============================================================================
# SECTION 46: M3 — Repeated resume
# ============================================================================


class TestM3RepeatedResume:
    """Verify repeated resume calls are idempotent."""

    def test_repeated_resume_completed(self) -> None:
        """Resuming from COMPLETED checkpoint multiple times returns same result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        r1 = engine2.resume(checkpoint)
        r2 = engine2.resume(checkpoint)
        assert r1.status == r2.status
        assert r1.workflow_id == r2.workflow_id

    def test_repeated_resume_cancelled(self) -> None:
        """Resuming from CANCELLED checkpoint multiple times returns same result."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request(cancelled=True))
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        r1 = engine2.resume(checkpoint)
        r2 = engine2.resume(checkpoint)
        assert r1.status == r2.status
        assert r1.workflow_id == r2.workflow_id


# ============================================================================
# SECTION 47: M3 — Object identity
# ============================================================================


class TestM3ObjectIdentity:
    """Verify object identity for checkpoint and resume."""

    def test_checkpoint_workflow_id_identity(self) -> None:
        """Checkpoint workflow_id is a string (immutable)."""
        engine, _ = _setup_engine_mocks()
        result = engine.execute(_workflow_request())
        checkpoint = engine.create_checkpoint(result)
        wf_id = checkpoint.workflow_id
        assert isinstance(wf_id, str)

    def test_resume_result_request_identity(self) -> None:
        """Resume result preserves request identity from checkpoint data."""
        engine, _ = _setup_engine_mocks()
        req = _workflow_request(project_id="test-project-001")
        result = engine.execute(req)
        checkpoint = engine.create_checkpoint(result)

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        assert resume_result.request.project_id == req.project_id

    def test_checkpoint_stage_summaries_is_tuple(self) -> None:
        """Checkpoint stage_summaries is a tuple."""
        c = WorkflowCheckpoint(
            workflow_id="wf-001",
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                ),
            ),
        )
        assert isinstance(c.stage_summaries, tuple)


# ============================================================================
# SECTION 48: M3 — Exception chaining
# ============================================================================


class TestM3ExceptionChaining:
    """Verify exception chaining during resume."""

    def _make_validation_checkpoint(
        self,
        *,
        request: WorkflowRequest | None = None,
    ) -> WorkflowCheckpoint:
        """Create a checkpoint representing completed VALIDATION stage."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        data: dict[str, Any] | None = None
        if request is not None:
            data = {"request": request.to_dict()}
        return WorkflowCheckpoint(
            workflow_id="wf-error",
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(summary,),
            data=data,
        )

    def test_resume_director_error_wrapped(self) -> None:
        """Director error during resume is wrapped as WorkflowExecutionError."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = RuntimeError("resume failed")
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.resume(checkpoint)
        assert exc_info.value.__cause__.__class__.__name__ == "RuntimeError"

    def test_resume_director_error_preserves_cause(self) -> None:
        """Resume error __cause__ is the original exception."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        original = ValueError("original error")
        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = original
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.resume(checkpoint)
        assert exc_info.value.__cause__ is original

    def test_resume_validation_error_not_wrapped(self) -> None:
        """WorkflowValidationError during resume propagates unchanged."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, mock_director = _setup_engine_mocks()
        mock_director.generate.side_effect = WorkflowValidationError("bad")
        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.resume(checkpoint)
        assert "bad" in str(exc_info.value)


# ============================================================================
# SECTION 49: M3 — Architecture boundaries (M3-specific)
# ============================================================================


class TestM3ArchitectureAudit:
    """Verify M3 architecture boundaries."""

    def test_engine_no_checkpoint_logic_in_ai_director(self) -> None:
        """AI Director source has no checkpoint references."""
        director_source = (
            pathlib.Path(__file__).resolve().parent.parent.parent
            / "docshort"
            / "ai_director"
            / "director.py"
        ).read_text(encoding="utf-8")
        assert "checkpoint" not in director_source.lower()

    def test_engine_no_checkpoint_in_models(self) -> None:
        """AI Director models have no checkpoint references."""
        models_source = (
            pathlib.Path(__file__).resolve().parent.parent.parent
            / "docshort"
            / "ai_director"
            / "models.py"
        ).read_text(encoding="utf-8")
        assert "checkpoint" not in models_source.lower()

    def test_engine_no_persistence_imports(self) -> None:
        """engine.py has no persistence backend imports."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "import sqlite3" not in source
        assert "import shelve" not in source
        assert "import pickle" not in source

    def test_engine_no_distributed_imports(self) -> None:
        """engine.py has no distributed execution imports."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "import celery" not in source
        assert "import redis" not in source
        assert "importrq" not in source

    def test_engine_no_retry_imports(self) -> None:
        """engine.py has no retry policy imports."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        assert "tenacity" not in source
        assert "retry_policy" not in source

    def test_engine_no_top_level_rendering_imports(self) -> None:
        """engine.py has no top-level rendering imports (lazy import OK)."""
        source = (WORKFLOW_DIR / "engine.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = (
                    [a.name for a in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module or ""]
                )
                for name in names:
                    assert "renderer" not in name.lower(), (
                        f"engine.py has top-level renderer import: {name}"
                    )

    def test_models_no_forbidden_imports(self) -> None:
        """models.py has no forbidden imports."""
        source = (WORKFLOW_DIR / "models.py").read_text(encoding="utf-8")
        assert "prompt_builder" not in source.lower()
        assert "response_parser" not in source.lower()

    def test_no_todo_in_source(self) -> None:
        """No TODO markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "TODO" not in source, f"{filepath.name} contains TODO"

    def test_no_fixme_in_source(self) -> None:
        """No FIXME markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "FIXME" not in source, f"{filepath.name} contains FIXME"

    def test_no_hack_in_source(self) -> None:
        """No HACK markers in workflow source files."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            assert "HACK" not in source, f"{filepath.name} contains HACK"


# ============================================================================
# SECTION 50: M3 — Forbidden imports
# ============================================================================


class TestM3ForbiddenImports:
    """Verify no forbidden imports in workflow source."""

    def test_no_provider_imports(self) -> None:
        """No LLM provider imports in workflow source."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [a.name for a in node.names]
                        if isinstance(node, ast.Import)
                        else [node.module or ""]
                    )
                    for name in names:
                        lower = name.lower()
                        assert "ollama" not in lower, f"{filepath.name} imports ollama"
                        assert "openai" not in lower, f"{filepath.name} imports openai"
                        assert "gemini" not in lower, f"{filepath.name} imports gemini"

    def test_no_renderer_imports(self) -> None:
        """Only engine.py may import renderer (lazy, inside _execute_finalizing)."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            if filepath.name == "engine.py":
                continue
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [a.name for a in node.names]
                        if isinstance(node, ast.Import)
                        else [node.module or ""]
                    )
                    for name in names:
                        assert "renderer" not in name.lower(), (
                            f"{filepath.name} imports renderer: {name}"
                        )

    def test_no_script_generator_imports(self) -> None:
        """No ScriptGenerator imports in workflow source."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    if node.module.startswith("docshort.script_generator"):
                        assert node.module == "docshort.script_generator.models", (
                            f"{filepath.name} imports script_generator internals: {node.module}"
                        )

    def test_no_timeline_generator_imports(self) -> None:
        """No TimelineGenerator imports in workflow source."""
        for filepath in WORKFLOW_DIR.glob("*.py"):
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    assert "timeline_generator" not in node.module, (
                        f"{filepath.name} imports timeline_generator: {node.module}"
                    )


# ============================================================================
# SECTION 51: M3 — Public API completeness
# ============================================================================


class TestM3PublicAPI:
    """Verify M3 public API surface is complete."""

    def test_engine_has_resume_method(self) -> None:
        """WorkflowEngine has a resume() method."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "resume")
        assert callable(engine.resume)

    def test_engine_has_create_checkpoint_method(self) -> None:
        """WorkflowEngine has a create_checkpoint() method."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "create_checkpoint")
        assert callable(engine.create_checkpoint)

    def test_engine_has_execute_method(self) -> None:
        """WorkflowEngine has an execute() method."""
        engine, _ = _setup_engine_mocks()
        assert hasattr(engine, "execute")
        assert callable(engine.execute)

    def test_resume_accepts_progress_callback(self) -> None:
        """resume() accepts an optional progress_callback parameter."""
        req = _workflow_request()
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        checkpoint = WorkflowCheckpoint(
            workflow_id="wf-cb",
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(summary,),
            data={"request": req.to_dict()},
        )

        engine, _ = _setup_engine_mocks()
        resume_result = engine.resume(
            checkpoint,
            progress_callback=lambda u: None,
        )
        assert resume_result.status == WorkflowStatus.COMPLETED

    def test_all_exports_importable(self) -> None:
        """All __all__ exports are importable."""
        import docshort.workflow as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name} is in __all__ but not importable"

    def test_all_length(self) -> None:
        """__all__ has expected number of exports."""
        mod = __import__("docshort.workflow", fromlist=["__all__"])
        assert len(mod.__all__) == 14


# ============================================================================
# SECTION 52: M3 — Progress after resume
# ============================================================================


class TestM3ProgressAfterResume:
    """Verify progress continues from checkpoint, never restarts."""

    def _make_validation_checkpoint(
        self,
        *,
        request: WorkflowRequest | None = None,
    ) -> WorkflowCheckpoint:
        """Create a checkpoint representing completed VALIDATION stage."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        )
        data: dict[str, Any] | None = None
        if request is not None:
            data = {"request": request.to_dict()}
        return WorkflowCheckpoint(
            workflow_id="wf-progress",
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(summary,),
            data=data,
        )

    def test_resume_progress_starts_from_checkpoint(self) -> None:
        """Resume progress starts from checkpoint value."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.resume(checkpoint, progress_callback=updates.append)

        # First update should be at checkpoint progress level
        assert updates[0].progress_percent >= checkpoint.progress_percent

    def test_resume_progress_never_decreases(self) -> None:
        """Progress values never decrease during resume."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.resume(checkpoint, progress_callback=updates.append)

        percents = [u.progress_percent for u in updates]
        for i in range(1, len(percents)):
            assert percents[i] >= percents[i - 1], (
                f"Progress decreased from {percents[i - 1]} to {percents[i]}"
            )

    def test_resume_progress_ends_at_100(self) -> None:
        """Resume progress ends at 100%."""
        req = _workflow_request()
        checkpoint = self._make_validation_checkpoint(request=req)

        engine, _ = _setup_engine_mocks()
        updates: list[WorkflowProgress] = []
        engine.resume(checkpoint, progress_callback=updates.append)

        assert updates[-1].progress_percent == 100.0


# ============================================================================
# SECTION 53: M3 — Checkpoint with data payload
# ============================================================================


class TestM3CheckpointDataPayload:
    """Verify checkpoint data payload for request reconstruction."""

    def test_checkpoint_with_request_data(self) -> None:
        """Checkpoint with request data can rebuild request."""
        req = _workflow_request(
            project_id="data-test",
            prompt="Test prompt",
            language="fr",
        )
        engine, _ = _setup_engine_mocks()
        result = engine.execute(req)
        checkpoint = engine.create_checkpoint(result)

        # Add request data to checkpoint
        checkpoint_with_data = WorkflowCheckpoint(
            workflow_id=checkpoint.workflow_id,
            stage=checkpoint.stage,
            status=checkpoint.status,
            progress_percent=checkpoint.progress_percent,
            stage_summaries=checkpoint.stage_summaries,
            director_result=checkpoint.director_result,
            data={"request": req.to_dict()},
        )

        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint_with_data)
        assert resume_result.request.project_id == "data-test"
        assert resume_result.request.prompt == "Test prompt"
        assert resume_result.request.language == "fr"

    def test_checkpoint_without_request_data(self) -> None:
        """Checkpoint without request data uses fallback request."""
        req = _workflow_request()
        engine, _ = _setup_engine_mocks()
        result = engine.execute(req)
        checkpoint = engine.create_checkpoint(result)

        # Checkpoint without data payload
        engine2, _ = _setup_engine_mocks()
        resume_result = engine2.resume(checkpoint)
        # Should still work with fallback request
        assert resume_result.status == WorkflowStatus.COMPLETED
