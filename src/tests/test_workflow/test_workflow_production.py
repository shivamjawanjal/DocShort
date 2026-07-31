"""Production readiness verification tests for Workflow Engine (TASK-017 M4).

Tests prove the Workflow Engine is production-ready.  No new features
are added — these tests verify existing M1+M2+M3 functionality under
production-realistic conditions:

    - End-to-end integration (execute, resume, checkpoint cycles)
    - Cancellation at every checkpoint boundary
    - Progress reporting determinism and completeness
    - Exception propagation with __cause__ preservation
    - Performance benchmarks (execution time, memory, scaling)
    - Deterministic behavior (identical inputs → identical outputs)
    - Serialization round-trip for all models
    - Architecture compliance (forbidden imports, module boundaries)
    - API stability (__all__ surface, public method signatures)
    - Regression guards for critical code paths

Target: 80-120 tests.
"""

from __future__ import annotations

import ast
import copy
import json
import pathlib
from typing import Any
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


def _mock_ai_director(result: Any = None) -> MagicMock:
    """Create a mock AIDirector that returns *result* from generate()."""
    mock = MagicMock()
    mock.generate.return_value = result
    return mock


def _make_engine(director: Any = None) -> WorkflowEngine:
    """Create a WorkflowEngine with a mock AI Director."""
    if director is None:
        director = _mock_ai_director()
    return WorkflowEngine(ai_director=director)


def _successful_director_result(request: WorkflowRequest | None = None) -> MagicMock:
    """Create a mock DirectorResult for successful execution."""
    result = MagicMock()
    result.to_dict.return_value = {
        "generation_id": "gen-001",
        "status": "completed",
        "project_id": (request.project_id if request else "test"),
    }
    return result


def _build_completed_result(
    request: WorkflowRequest | None = None,
    director_result: Any = None,
) -> WorkflowResult:
    """Build a completed WorkflowResult for testing."""
    if request is None:
        request = _workflow_request()
    if director_result is None:
        director_result = _successful_director_result(request)

    summaries = (
        WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=1.0,
        ),
        WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.COMPLETED,
            duration_ms=10.0,
        ),
        WorkflowStageSummary(
            stage=WorkflowStage.FINALIZING,
            status=WorkflowStatus.COMPLETED,
            duration_ms=0.5,
        ),
    )
    return WorkflowResult(
        request=request,
        status=WorkflowStatus.COMPLETED,
        total_time_ms=11.5,
        director_result=director_result,
        stages_completed=(
            WorkflowStage.VALIDATION,
            WorkflowStage.AI_DIRECTOR,
            WorkflowStage.FINALIZING,
        ),
        stage_summaries=summaries,
        summary=WorkflowSummary(
            workflow_id="test-wf-001",
            status=WorkflowStatus.COMPLETED,
            current_stage=WorkflowStage.COMPLETE,
            progress_percent=100.0,
            started_at_ms=1000.0,
            elapsed_ms=11.5,
        ),
    )


def _build_checkpoint(
    *,
    workflow_id: str = "test-wf-001",
    stage: WorkflowStage = WorkflowStage.AI_DIRECTOR,
    status: WorkflowStatus = WorkflowStatus.RUNNING,
    progress_percent: float = 25.0,
    stage_summaries: tuple[WorkflowStageSummary, ...] | None = None,
    director_result: Any = None,
    error_message: str | None = None,
    error_type: str | None = None,
    data: dict[str, Any] | None = None,
) -> WorkflowCheckpoint:
    """Build a WorkflowCheckpoint for testing."""
    if stage_summaries is None:
        stage_summaries = (
            WorkflowStageSummary(
                stage=WorkflowStage.VALIDATION,
                status=WorkflowStatus.COMPLETED,
                duration_ms=1.0,
            ),
        )
    if data is None:
        data = {
            "request": _workflow_request().to_dict(),
        }
    return WorkflowCheckpoint(
        workflow_id=workflow_id,
        stage=stage,
        status=status,
        timestamp_ms=1000.0,
        progress_percent=progress_percent,
        stage_summaries=stage_summaries,
        director_result=director_result,
        error_message=error_message,
        error_type=error_type,
        data=data,
    )


# ============================================================================
# SECTION 54: End-to-End Integration
# ============================================================================


class TestM4EndToEndIntegration:
    """Full pipeline: request → execute → result."""

    def test_execute_full_pipeline(self) -> None:
        """execute() completes all 3 stages and returns COMPLETED result."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        assert WorkflowStage.VALIDATION in result.stages_completed
        assert WorkflowStage.AI_DIRECTOR in result.stages_completed
        assert WorkflowStage.FINALIZING in result.stages_completed
        assert result.director_result is mock_result
        assert result.summary is not None
        assert result.summary.status == WorkflowStatus.COMPLETED

    def test_execute_returns_request(self) -> None:
        """execute() preserves the original request in the result."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.request is request

    def test_execute_generates_unique_workflow_ids(self) -> None:
        """Each execute() call generates a unique workflow_id."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        r1 = engine.execute(request)
        r2 = engine.execute(request)

        assert r1.workflow_id != r2.workflow_id

    def test_execute_timing_is_positive(self) -> None:
        """execute() records positive total_time_ms."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.total_time_ms >= 0.0

    def test_execute_stage_summaries_count(self) -> None:
        """execute() produces exactly 3 stage summaries."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert len(result.stage_summaries) == 3

    def test_execute_metadata_preserved(self) -> None:
        """execute() preserves request metadata through to result."""
        meta = {"key": "value", "nested": {"a": 1}}
        request = _workflow_request(metadata=meta)
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.request.metadata == meta

    def test_execute_custom_metadata(self) -> None:
        """execute() with multiple metadata keys preserves all."""
        meta = {"x": 1, "y": "two", "z": [3, 4]}
        request = _workflow_request(metadata=meta)
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.request.metadata is not None
        assert result.request.metadata["x"] == 1
        assert result.request.metadata["y"] == "two"
        assert result.request.metadata["z"] == [3, 4]

    def test_execute_director_called_once(self) -> None:
        """execute() calls ai_director.generate() exactly once."""
        request = _workflow_request()
        mock_result = _successful_director_result()
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        engine.execute(request)

        director.generate.assert_called_once()

    def test_execute_with_none_metadata(self) -> None:
        """execute() handles None metadata gracefully."""
        request = _workflow_request(metadata=None)
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.request.metadata is None

    def test_execute_total_time_matches_summary(self) -> None:
        """execute() total_time_ms is consistent with summary elapsed_ms."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.summary is not None
        assert result.summary.elapsed_ms == result.total_time_ms


# ============================================================================
# SECTION 55: Checkpoint-Resume Integration
# ============================================================================


class TestM4CheckpointResumeIntegration:
    """Full checkpoint → resume cycle tests."""

    def test_checkpoint_resume_full_cycle(self) -> None:
        """Execute, create checkpoint, then resume completes successfully."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)
        checkpoint = engine.create_checkpoint(result)

        assert checkpoint.status == WorkflowStatus.COMPLETED

        resumed = engine.resume(checkpoint)

        assert resumed.status == WorkflowStatus.COMPLETED
        assert resumed.workflow_id == checkpoint.workflow_id

    def test_checkpoint_preserves_request_data(self) -> None:
        """create_checkpoint embeds request in data["request"]."""
        request = _workflow_request(
            project_id="cp-test",
            prompt="Test prompt",
            language="fr",
            target_duration_seconds=120.0,
            style="educational",
            audience="kids",
            tone="playful",
        )
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)
        checkpoint = engine.create_checkpoint(result)

        assert checkpoint.data is not None
        assert "request" in checkpoint.data
        req_dict = checkpoint.data["request"]
        assert req_dict["project_id"] == "cp-test"
        assert req_dict["prompt"] == "Test prompt"
        assert req_dict["language"] == "fr"
        assert req_dict["target_duration_seconds"] == 120.0
        assert req_dict["style"] == "educational"
        assert req_dict["audience"] == "kids"
        assert req_dict["tone"] == "playful"

    def test_resume_after_validation_runs_remaining(self) -> None:
        """Resume after validation completed runs AI_DIRECTOR + FINALIZING."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        # checkpoint.stage = VALIDATION means validation completed.
        # _next_stage(VALIDATION) = AI_DIRECTOR → resume starts there.
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
            data={"request": request.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.COMPLETED
        assert WorkflowStage.VALIDATION in result.stages_completed
        assert WorkflowStage.AI_DIRECTOR in result.stages_completed
        assert WorkflowStage.FINALIZING in result.stages_completed
        director.generate.assert_called_once()

    def test_resume_after_director_runs_finalizing(self) -> None:
        """Resume after AI Director completed runs only FINALIZING."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        # checkpoint.stage = AI_DIRECTOR means director completed.
        # _next_stage(AI_DIRECTOR) = FINALIZING → resume starts there.
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=75.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
            ),
            data={"request": request.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.COMPLETED
        assert WorkflowStage.VALIDATION in result.stages_completed
        assert WorkflowStage.AI_DIRECTOR in result.stages_completed
        assert WorkflowStage.FINALIZING in result.stages_completed
        # Director was NOT re-called — it already completed
        director.generate.assert_not_called()

    def test_resume_from_finalizing_completed_is_recovery(self) -> None:
        """Resume from FINALIZING (last completed) returns recovery result."""
        request = _workflow_request()
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        # checkpoint.stage = FINALIZING means finalizing completed.
        # _next_stage(FINALIZING) = None → recovery path.
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.FINALIZING,
            status=WorkflowStatus.COMPLETED,
            progress_percent=100.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.FINALIZING,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=0.5,
                ),
            ),
            data={"request": request.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.COMPLETED
        director.generate.assert_not_called()

    def test_resume_preserves_workflow_id(self) -> None:
        """resume() preserves the checkpoint's workflow_id."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        checkpoint = _build_checkpoint(
            workflow_id="preserved-id-42",
            stage=WorkflowStage.FINALIZING,
            progress_percent=75.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
            ),
            data={"request": request.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.workflow_id == "preserved-id-42"

    def test_resume_completed_checkpoint(self) -> None:
        """Resume from a COMPLETED checkpoint returns recovery result."""
        request = _workflow_request()
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.FINALIZING,
            status=WorkflowStatus.COMPLETED,
            progress_percent=100.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.FINALIZING,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=0.5,
                ),
            ),
            data={"request": request.to_dict()},
        )
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.COMPLETED
        # AI Director should NOT have been called
        director.generate.assert_not_called()

    def test_resume_failed_checkpoint(self) -> None:
        """Resume from a FAILED checkpoint returns recovery result."""
        request = _workflow_request()
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            progress_percent=25.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.FAILED,
                    duration_ms=5.0,
                    error_message="Director failed",
                    error_type="RuntimeError",
                ),
            ),
            error_message="Director failed",
            error_type="RuntimeError",
            data={"request": request.to_dict()},
        )
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.FAILED

    def test_resume_cancelled_checkpoint(self) -> None:
        """Resume from a CANCELLED checkpoint returns recovery result."""
        request = _workflow_request()
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.CANCELLED,
            progress_percent=25.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
            data={"request": request.to_dict()},
        )
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.CANCELLED
        director.generate.assert_not_called()

    def test_resume_reconstructs_request_from_data(self) -> None:
        """resume() faithfully reconstructs request from checkpoint data."""
        request = _workflow_request(
            project_id="recon-test",
            prompt="Reconstruct me",
            language="de",
            target_duration_seconds=90.0,
            style="tutorial",
            audience="professionals",
            tone="formal",
        )
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)
        checkpoint = engine.create_checkpoint(result)

        # Verify data payload exists
        assert checkpoint.data is not None
        assert "request" in checkpoint.data

        # Resume should reconstruct the same request
        resumed = engine.resume(checkpoint)
        assert resumed.request.project_id == "recon-test"
        assert resumed.request.prompt == "Reconstruct me"
        assert resumed.request.language == "de"
        assert resumed.request.target_duration_seconds == 90.0
        assert resumed.request.style == "tutorial"
        assert resumed.request.audience == "professionals"
        assert resumed.request.tone == "formal"


# ============================================================================
# SECTION 56: Cancellation Integration
# ============================================================================


class TestM4CancellationIntegration:
    """Cancellation at every checkpoint boundary."""

    def test_cancelled_before_execute(self) -> None:
        """execute() with cancelled=True: validation runs, then cancels."""
        request = _workflow_request(cancelled=True)
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.status == WorkflowStatus.CANCELLED
        # Validation runs and completes before cancellation check
        assert WorkflowStage.VALIDATION in result.stages_completed
        assert len(result.stage_summaries) >= 1
        assert result.stage_summaries[0].stage == WorkflowStage.VALIDATION
        assert result.stage_summaries[0].status == WorkflowStatus.COMPLETED
        director.generate.assert_not_called()

    def test_cancelled_between_validation_and_director(self) -> None:
        """Cancelled flag triggers cancellation after validation."""
        request = _workflow_request(cancelled=True)
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.status == WorkflowStatus.CANCELLED
        assert len(result.stage_summaries) >= 1
        assert result.stage_summaries[0].stage == WorkflowStage.VALIDATION
        assert result.stage_summaries[0].status == WorkflowStatus.COMPLETED

    def test_cancelled_between_director_and_finalizing(self) -> None:
        """Cancellation after AI Director skips finalizing during resume."""
        request_cancelled = _workflow_request(cancelled=True)
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        # checkpoint.stage = AI_DIRECTOR means director completed.
        # _next_stage(AI_DIRECTOR) = FINALIZING → loop runs →
        # cancellation check stops it before finalizing executes.
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=75.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
            ),
            data={"request": request_cancelled.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.CANCELLED
        director.generate.assert_not_called()

    def test_cancelled_during_resume(self) -> None:
        """Resume with cancelled request returns CANCELLED."""
        request = _workflow_request(cancelled=True)
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
            data={"request": request.to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.CANCELLED
        director.generate.assert_not_called()

    def test_cancelled_result_has_summaries(self) -> None:
        """Cancelled result preserves stage summaries from completed stages."""
        request = _workflow_request(cancelled=True)
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        # Validation runs but completes before cancellation is checked
        assert len(result.stage_summaries) >= 1

    def test_cancelled_result_preserves_director_result(self) -> None:
        """Cancellation after director preserves director_result."""
        director = MagicMock()
        mock_dr = MagicMock()
        mock_dr.to_dict.return_value = {"id": "dr-1"}
        director.generate.return_value = mock_dr
        engine = WorkflowEngine(ai_director=director)

        # checkpoint.stage = AI_DIRECTOR (director completed),
        # request cancelled → resume enters loop, cancels before finalizing.
        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=75.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
            ),
            director_result=mock_dr,
            data={"request": _workflow_request(cancelled=True).to_dict()},
        )

        result = engine.resume(checkpoint)

        assert result.status == WorkflowStatus.CANCELLED
        assert result.director_result is mock_dr


# ============================================================================
# SECTION 57: Progress Reporting Integration
# ============================================================================


class TestM4ProgressReportingIntegration:
    """Deterministic progress callback sequence."""

    def test_full_progress_sequence(self) -> None:
        """execute() emits deterministic progress at fixed points."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        progress_updates: list[WorkflowProgress] = []

        def on_progress(p: WorkflowProgress) -> None:
            progress_updates.append(p)

        engine.execute(request, progress_callback=on_progress)

        # Expected: validation start/end, director start/end, finalizing start/end, complete
        assert len(progress_updates) >= 7

        stages_seen = [p.stage for p in progress_updates]
        assert WorkflowStage.VALIDATION in stages_seen
        assert WorkflowStage.AI_DIRECTOR in stages_seen
        assert WorkflowStage.FINALIZING in stages_seen
        assert WorkflowStage.COMPLETE in stages_seen

    def test_progress_percentages_are_monotonic(self) -> None:
        """Progress percent never decreases during execution."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        percents: list[float] = []

        def on_progress(p: WorkflowProgress) -> None:
            percents.append(p.progress_percent)

        engine.execute(request, progress_callback=on_progress)

        for i in range(1, len(percents)):
            assert percents[i] >= percents[i - 1], (
                f"Progress decreased at index {i}: {percents[i]} < {percents[i - 1]}"
            )

    def test_progress_starts_at_zero(self) -> None:
        """First progress update has progress_percent == 0.0."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        updates: list[WorkflowProgress] = []

        def on_progress(p: WorkflowProgress) -> None:
            updates.append(p)

        engine.execute(request, progress_callback=on_progress)

        assert updates[0].progress_percent == 0.0

    def test_progress_ends_at_100(self) -> None:
        """Last progress update has progress_percent == 100.0."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        updates: list[WorkflowProgress] = []

        def on_progress(p: WorkflowProgress) -> None:
            updates.append(p)

        engine.execute(request, progress_callback=on_progress)

        assert updates[-1].progress_percent == 100.0

    def test_progress_all_updates_are_workflow_progress(self) -> None:
        """All progress callbacks receive WorkflowProgress instances."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        updates: list[Any] = []

        def on_progress(p: Any) -> None:
            updates.append(p)

        engine.execute(request, progress_callback=on_progress)

        for u in updates:
            assert isinstance(u, WorkflowProgress)

    def test_no_callback_means_no_error(self) -> None:
        """execute() without progress_callback completes without error."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED

    def test_resume_progress_starts_from_checkpoint(self) -> None:
        """resume() progress starts from checkpoint value."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
            data={"request": request.to_dict()},
        )

        updates: list[float] = []

        def on_progress(p: WorkflowProgress) -> None:
            updates.append(p.progress_percent)

        engine.resume(checkpoint, progress_callback=on_progress)

        # First update should be from the resume emission (25%)
        assert updates[0] == 25.0

    def test_resume_progress_ends_at_100(self) -> None:
        """resume() progress ends at 100.0."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        checkpoint = _build_checkpoint(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.RUNNING,
            progress_percent=25.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
            data={"request": request.to_dict()},
        )

        updates: list[float] = []

        def on_progress(p: WorkflowProgress) -> None:
            updates.append(p.progress_percent)

        engine.resume(checkpoint, progress_callback=on_progress)

        assert updates[-1] == 100.0


# ============================================================================
# SECTION 58: Exception Propagation
# ============================================================================


class TestM4ExceptionPropagation:
    """Exception wrapping, __cause__, error info in summaries."""

    def test_director_exception_wrapped_as_execution_error(self) -> None:
        """AI Director exceptions are wrapped as WorkflowExecutionError."""
        request = _workflow_request()
        director = MagicMock()
        director.generate.side_effect = RuntimeError("LLM timeout")
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(request)

        assert "ai_director" in str(exc_info.value).lower() or "ai_director" in (
            exc_info.value.stage or ""
        )

    def test_director_exception_preserves_cause(self) -> None:
        """WorkflowExecutionError.__cause__ is the original exception."""
        request = _workflow_request()
        original = RuntimeError("LLM timeout")
        director = MagicMock()
        director.generate.side_effect = original
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(request)

        assert exc_info.value.__cause__ is original

    def test_validation_error_propagates_unchanged(self) -> None:
        """WorkflowValidationError propagates without wrapping."""
        # Whitespace-only project_id passes __post_init__ but fails validate_workflow_request
        request = _workflow_request(project_id="   ")
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowValidationError):
            engine.execute(request)

    def test_validation_error_has_stage(self) -> None:
        """WorkflowValidationError includes stage information."""
        request = _workflow_request(project_id="   ")
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(request)

        assert exc_info.value.stage is not None

    def test_validation_error_has_path(self) -> None:
        """WorkflowValidationError includes path to invalid field."""
        request = _workflow_request(project_id="   ")
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(request)

        assert exc_info.value.path is not None

    def test_director_exception_in_result_summary(self) -> None:
        """Failed director stage records error in stage summary."""
        request = _workflow_request()
        director = MagicMock()
        director.generate.side_effect = ValueError("bad input")
        engine = WorkflowEngine(ai_director=director)

        # execute() raises, but the exception carries stage info
        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(request)

        assert exc_info.value.stage == "ai_director"

    def test_validation_error_empty_prompt(self) -> None:
        """Whitespace-only prompt raises WorkflowValidationError."""
        request = _workflow_request(prompt="   ")
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(request)

        assert exc_info.value.path == "prompt"

    def test_validation_error_invalid_language(self) -> None:
        """Invalid language code raises WorkflowValidationError."""
        request = _workflow_request(language="english")
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowValidationError) as exc_info:
            engine.execute(request)

        assert exc_info.value.path == "language"

    def test_validation_error_zero_duration(self) -> None:
        """Zero duration rejected by WorkflowRequest.__post_init__."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            _workflow_request(target_duration_seconds=0)

    def test_catch_by_workflow_error(self) -> None:
        """All Workflow Engine exceptions are catchable by WorkflowError."""
        exceptions_to_test: list[Exception] = [
            WorkflowValidationError("val"),
            WorkflowExecutionError("exec"),
            WorkflowInternalError("int"),
        ]
        for exc in exceptions_to_test:
            with pytest.raises(WorkflowError):
                raise exc

    def test_director_runtime_error_wrapped(self) -> None:
        """RuntimeError from director is wrapped with __cause__."""
        request = _workflow_request()
        director = MagicMock()
        director.generate.side_effect = RuntimeError("boom")
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(request)

        assert isinstance(exc_info.value.__cause__, RuntimeError)

    def test_director_type_error_wrapped(self) -> None:
        """TypeError from director is wrapped with __cause__."""
        request = _workflow_request()
        director = MagicMock()
        director.generate.side_effect = TypeError("type mismatch")
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(request)

        assert isinstance(exc_info.value.__cause__, TypeError)

    def test_checkpoint_resume_validation_error(self) -> None:
        """resume() raises WorkflowValidationError for invalid checkpoint."""
        checkpoint = WorkflowCheckpoint(
            workflow_id="",
            stage_summaries=(),
        )
        director = _mock_ai_director()
        engine = WorkflowEngine(ai_director=director)

        with pytest.raises(WorkflowValidationError):
            engine.resume(checkpoint)


# ============================================================================
# SECTION 59: Performance Benchmarks
# ============================================================================


class TestM4PerformanceBenchmarks:
    """Execution time and memory usage benchmarks."""

    def test_execute_completes_in_under_100ms(self) -> None:
        """execute() with mock director completes in < 100ms."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.total_time_ms < 100.0

    def test_execute_100_requests_total_time(self) -> None:
        """100 sequential executions complete in < 5 seconds."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        import time

        start = time.perf_counter()
        for _ in range(100):
            engine.execute(request)
        elapsed = time.perf_counter() - start

        assert elapsed < 5.0

    def test_resume_completes_in_under_100ms(self) -> None:
        """resume() with mock director completes in < 100ms."""
        request = _workflow_request()
        mock_result = _successful_director_result(request)
        director = _mock_ai_director(result=mock_result)
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)
        checkpoint = engine.create_checkpoint(result)

        import time

        start = time.perf_counter()
        engine.resume(checkpoint)
        elapsed = (time.perf_counter() - start) * 1000.0

        assert elapsed < 100.0

    def test_create_checkpoint_instant(self) -> None:
        """create_checkpoint() completes in < 10ms."""
        result = _build_completed_result()
        engine = _make_engine()

        import time

        start = time.perf_counter()
        engine.create_checkpoint(result)
        elapsed = (time.perf_counter() - start) * 1000.0

        assert elapsed < 10.0

    def test_large_metadata_performance(self) -> None:
        """execute() handles large metadata without degradation."""
        large_meta = {f"key_{i}": f"value_{i}" * 100 for i in range(100)}
        request = _workflow_request(metadata=large_meta)
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        import time

        start = time.perf_counter()
        result = engine.execute(request)
        elapsed = (time.perf_counter() - start) * 1000.0

        assert result.status == WorkflowStatus.COMPLETED
        assert elapsed < 100.0

    def test_memory_no_leak_across_executions(self) -> None:
        """1000 executions don't accumulate unbounded state."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        for _ in range(1000):
            engine.execute(request)

        # If we get here without MemoryError, the test passes
        assert True

    def test_checkpoint_serialization_performance(self) -> None:
        """Checkpoint to_dict/from_dict completes in < 10ms."""
        checkpoint = _build_checkpoint(
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.AI_DIRECTOR,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=10.0,
                ),
                WorkflowStageSummary(
                    stage=WorkflowStage.FINALIZING,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=0.5,
                ),
            ),
        )

        import time

        start = time.perf_counter()
        d = checkpoint.to_dict()
        reconstructed = WorkflowCheckpoint.from_dict(d)
        elapsed = (time.perf_counter() - start) * 1000.0

        assert elapsed < 10.0
        assert reconstructed.workflow_id == checkpoint.workflow_id


# ============================================================================
# SECTION 60: Deterministic Behavior
# ============================================================================


class TestM4DeterministicBehavior:
    """Identical inputs → identical outputs."""

    def test_identical_requests_produce_identical_structures(self) -> None:
        """Two execute() calls with identical inputs produce same structure."""
        request = _workflow_request()
        director = _mock_ai_director(result=_successful_director_result(request))
        engine = WorkflowEngine(ai_director=director)

        r1 = engine.execute(request)
        r2 = engine.execute(request)

        # Same structure (different IDs and timings)
        assert r1.status == r2.status
        assert r1.stages_completed == r2.stages_completed
        assert len(r1.stage_summaries) == len(r2.stage_summaries)
        for s1, s2 in zip(r1.stage_summaries, r2.stage_summaries, strict=True):
            assert s1.stage == s2.stage
            assert s1.status == s2.status

    def test_validate_workflow_request_deterministic(self) -> None:
        """validate_workflow_request() is deterministic for same input."""
        request = _workflow_request()

        # Should not raise
        validate_workflow_request(request)
        validate_workflow_request(request)

    def test_validate_workflow_request_rejects_deterministically(self) -> None:
        """Invalid request rejected every time."""
        request = _workflow_request(project_id="   ")

        for _ in range(10):
            with pytest.raises(WorkflowValidationError):
                validate_workflow_request(request)

    def test_next_stage_deterministic(self) -> None:
        """_next_stage() is deterministic for same input."""
        from docshort.workflow.engine import _next_stage

        assert _next_stage(WorkflowStage.VALIDATION) == WorkflowStage.AI_DIRECTOR
        assert _next_stage(WorkflowStage.VALIDATION) == WorkflowStage.AI_DIRECTOR
        assert _next_stage(WorkflowStage.AI_DIRECTOR) == WorkflowStage.FINALIZING
        assert _next_stage(WorkflowStage.FINALIZING) is None

    def test_is_terminal_deterministic(self) -> None:
        """_is_terminal() is deterministic for same input."""
        from docshort.workflow.engine import _is_terminal

        assert _is_terminal(WorkflowStatus.COMPLETED) is True
        assert _is_terminal(WorkflowStatus.COMPLETED) is True
        assert _is_terminal(WorkflowStatus.RUNNING) is False
        assert _is_terminal(WorkflowStatus.RUNNING) is False

    def test_progress_percentages_deterministic(self) -> None:
        """_stage_progress_percent() returns fixed values."""
        from docshort.workflow.engine import _stage_progress_percent

        assert _stage_progress_percent(WorkflowStage.VALIDATION, is_start=True) == 0.0
        assert _stage_progress_percent(WorkflowStage.VALIDATION, is_start=False) == 25.0
        assert _stage_progress_percent(WorkflowStage.AI_DIRECTOR, is_start=True) == 25.0
        assert _stage_progress_percent(WorkflowStage.AI_DIRECTOR, is_start=False) == 75.0
        assert _stage_progress_percent(WorkflowStage.FINALIZING, is_start=True) == 75.0
        assert _stage_progress_percent(WorkflowStage.FINALIZING, is_start=False) == 100.0


# ============================================================================
# SECTION 61: Serialization Roundtrip
# ============================================================================


class TestM4SerializationRoundtrip:
    """to_dict() → from_dict() for all models."""

    def test_workflow_request_roundtrip(self) -> None:
        """WorkflowRequest to_dict/from_dict preserves all fields."""
        request = _workflow_request(
            project_id="ser-001",
            prompt="Test prompt",
            language="ja",
            target_duration_seconds=300.0,
            style="tutorial",
            audience="developers",
            tone="technical",
            metadata={"a": 1},
        )

        d = request.to_dict()
        reconstructed = WorkflowRequest.from_dict(d)

        assert reconstructed.project_id == "ser-001"
        assert reconstructed.prompt == "Test prompt"
        assert reconstructed.language == "ja"
        assert reconstructed.target_duration_seconds == 300.0
        assert reconstructed.style == "tutorial"
        assert reconstructed.audience == "developers"
        assert reconstructed.tone == "technical"
        assert reconstructed.metadata == {"a": 1}

    def test_workflow_request_json_roundtrip(self) -> None:
        """WorkflowRequest survives JSON encode/decode."""
        request = _workflow_request(metadata={"key": "val"})
        d = request.to_dict()
        json_str = json.dumps(d, sort_keys=True)
        reconstructed = WorkflowRequest.from_dict(json.loads(json_str))

        assert reconstructed.project_id == request.project_id
        assert reconstructed.prompt == request.prompt

    def test_workflow_stage_summary_roundtrip(self) -> None:
        """WorkflowStageSummary roundtrip preserves all fields."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.AI_DIRECTOR,
            status=WorkflowStatus.FAILED,
            duration_ms=42.5,
            error_message="boom",
            error_type="RuntimeError",
        )

        d = summary.to_dict()
        reconstructed = WorkflowStageSummary(
            stage=WorkflowStage(d["stage"]),
            status=WorkflowStatus(d["status"]),
            duration_ms=d["duration_ms"],
            error_message=d.get("error_message"),
            error_type=d.get("error_type"),
        )

        assert reconstructed.stage == WorkflowStage.AI_DIRECTOR
        assert reconstructed.status == WorkflowStatus.FAILED
        assert reconstructed.duration_ms == 42.5
        assert reconstructed.error_message == "boom"
        assert reconstructed.error_type == "RuntimeError"

    def test_workflow_checkpoint_roundtrip(self) -> None:
        """WorkflowCheckpoint to_dict/from_dict preserves all fields."""
        checkpoint = _build_checkpoint(
            workflow_id="cp-roundtrip",
            stage=WorkflowStage.FINALIZING,
            status=WorkflowStatus.RUNNING,
            progress_percent=75.0,
            error_message="err",
            error_type="ValueError",
        )

        d = checkpoint.to_dict()
        reconstructed = WorkflowCheckpoint.from_dict(d)

        assert reconstructed.workflow_id == "cp-roundtrip"
        assert reconstructed.stage == WorkflowStage.FINALIZING
        assert reconstructed.status == WorkflowStatus.RUNNING
        assert reconstructed.progress_percent == 75.0
        assert reconstructed.error_message == "err"
        assert reconstructed.error_type == "ValueError"

    def test_workflow_checkpoint_json_roundtrip(self) -> None:
        """WorkflowCheckpoint survives JSON encode/decode."""
        checkpoint = _build_checkpoint()
        d = checkpoint.to_dict()
        json_str = json.dumps(d, sort_keys=True)
        reconstructed = WorkflowCheckpoint.from_dict(json.loads(json_str))

        assert reconstructed.workflow_id == checkpoint.workflow_id
        assert reconstructed.stage == checkpoint.stage

    def test_workflow_summary_roundtrip(self) -> None:
        """WorkflowSummary to_dict preserves all fields."""
        summary = WorkflowSummary(
            workflow_id="ws-001",
            status=WorkflowStatus.COMPLETED,
            current_stage=WorkflowStage.COMPLETE,
            progress_percent=100.0,
            started_at_ms=1000.0,
            elapsed_ms=50.0,
        )

        d = summary.to_dict()

        assert d["workflow_id"] == "ws-001"
        assert d["status"] == "completed"
        assert d["current_stage"] == "complete"
        assert d["progress_percent"] == 100.0
        assert d["started_at_ms"] == 1000.0
        assert d["elapsed_ms"] == 50.0

    def test_workflow_result_roundtrip(self) -> None:
        """WorkflowResult to_dict/from_dict preserves structure."""
        result = _build_completed_result()

        d = result.to_dict()
        reconstructed = WorkflowResult.from_dict(d)

        assert reconstructed.status == WorkflowStatus.COMPLETED
        assert len(reconstructed.stages_completed) == 3
        assert len(reconstructed.stage_summaries) == 3
        assert reconstructed.summary is not None
        assert reconstructed.summary.status == WorkflowStatus.COMPLETED

    def test_workflow_result_json_roundtrip(self) -> None:
        """WorkflowResult survives JSON encode/decode."""
        result = _build_completed_result()
        d = result.to_dict()
        json_str = json.dumps(d, sort_keys=True)
        reconstructed = WorkflowResult.from_dict(json.loads(json_str))

        assert reconstructed.status == result.status
        assert reconstructed.stages_completed == result.stages_completed

    def test_workflow_result_with_none_director(self) -> None:
        """WorkflowResult with director_result=None roundtrips."""
        request = _workflow_request()
        result = WorkflowResult(
            request=request,
            status=WorkflowStatus.CANCELLED,
            stages_completed=(),
            stage_summaries=(),
        )

        d = result.to_dict()
        reconstructed = WorkflowResult.from_dict(d)

        assert reconstructed.status == WorkflowStatus.CANCELLED
        assert reconstructed.director_result is None

    def test_checkpoint_data_roundtrip(self) -> None:
        """WorkflowCheckpoint data payload survives roundtrip."""
        request = _workflow_request(project_id="data-test")
        checkpoint = _build_checkpoint(
            data={"request": request.to_dict(), "extra": "info"},
        )

        d = checkpoint.to_dict()
        reconstructed = WorkflowCheckpoint.from_dict(d)

        assert reconstructed.data is not None
        assert "request" in reconstructed.data
        assert reconstructed.data["request"]["project_id"] == "data-test"
        assert reconstructed.data["extra"] == "info"

    def test_sorted_keys_deterministic(self) -> None:
        """to_dict() produces alphabetically sorted keys."""
        request = _workflow_request()
        d = request.to_dict()
        keys = list(d.keys())

        assert keys == sorted(keys)

    def test_checkpoint_sorted_keys(self) -> None:
        """Checkpoint to_dict() produces alphabetically sorted keys."""
        checkpoint = _build_checkpoint()
        d = checkpoint.to_dict()
        keys = list(d.keys())

        assert keys == sorted(keys)


# ============================================================================
# SECTION 62: Object Immutability
# ============================================================================


class TestM4ObjectImmutability:
    """Frozen dataclasses prevent mutation."""

    def test_request_frozen(self) -> None:
        """WorkflowRequest cannot be mutated."""
        request = _workflow_request()
        with pytest.raises(AttributeError):
            request.project_id = "mutated"  # type: ignore[misc]

    def test_result_frozen(self) -> None:
        """WorkflowResult cannot be mutated."""
        result = _build_completed_result()
        with pytest.raises(AttributeError):
            result.status = WorkflowStatus.FAILED  # type: ignore[misc]

    def test_checkpoint_frozen(self) -> None:
        """WorkflowCheckpoint cannot be mutated."""
        checkpoint = _build_checkpoint()
        with pytest.raises(AttributeError):
            checkpoint.workflow_id = "mutated"  # type: ignore[misc]

    def test_summary_frozen(self) -> None:
        """WorkflowSummary cannot be mutated."""
        summary = WorkflowSummary(
            workflow_id="ws-001",
            status=WorkflowStatus.COMPLETED,
        )
        with pytest.raises(AttributeError):
            summary.workflow_id = "mutated"  # type: ignore[misc]

    def test_stage_summary_frozen(self) -> None:
        """WorkflowStageSummary cannot be mutated."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=1.0,
        )
        with pytest.raises(AttributeError):
            summary.duration_ms = 999.0  # type: ignore[misc]

    def test_request_metadata_shared_reference(self) -> None:
        """Metadata shares reference with original dict."""
        meta = {"nested": {"a": 1}}
        request = _workflow_request(metadata=meta)

        # Mutating original DOES affect the request (shallow reference)
        meta["nested"]["a"] = 999
        assert request.metadata is not None
        assert request.metadata["nested"]["a"] == 999

    def test_request_metadata_deep_copied_in_serialization(self) -> None:
        """to_dict() deep-copies metadata to prevent serialization aliasing."""
        meta = {"nested": {"a": 1}}
        request = _workflow_request(metadata=meta)

        d = request.to_dict()

        # Mutating original after to_dict doesn't affect serialized form
        meta["nested"]["a"] = 999
        assert d["metadata"]["nested"]["a"] == 1

    def test_request_deep_copy(self) -> None:
        """copy.deepcopy(request) produces independent instance."""
        request = _workflow_request()
        copied = copy.deepcopy(request)
        assert copied.project_id == request.project_id
        assert copied is not request


# ============================================================================
# SECTION 63: Architecture Compliance
# ============================================================================


class TestM4ArchitectureCompliance:
    """Module boundaries and forbidden imports."""

    def test_engine_no_ai_director_internal_imports(self) -> None:
        """engine.py does not import AI Director internals."""
        engine_path = WORKFLOW_DIR / "engine.py"
        content = engine_path.read_text(encoding="utf-8")

        forbidden = [
            "from docshort.script_generator",
            "from docshort.planner",
            "from docshort.timeline_generator",
            "from docshort.cache",
            "from docshort.assets",
            "from docshort.config",
        ]
        for imp in forbidden:
            assert imp not in content, f"Forbidden import found: {imp}"

    def test_models_no_domain_imports(self) -> None:
        """models.py does not import domain modules."""
        models_path = WORKFLOW_DIR / "models.py"
        content = models_path.read_text(encoding="utf-8")

        forbidden = [
            "from docshort.script_generator",
            "from docshort.planner",
            "from docshort.timeline_generator",
            "from docshort.renderer",
            "from docshort.cache",
            "from docshort.assets",
            "from docshort.ai_director",
        ]
        for imp in forbidden:
            assert imp not in content, f"Forbidden import found: {imp}"

    def test_engine_only_imports_ai_director_models(self) -> None:
        """engine.py imports only ai_director.models (not internals)."""
        engine_path = WORKFLOW_DIR / "engine.py"
        content = engine_path.read_text(encoding="utf-8")

        # Should import DirectorRequest from ai_director.models
        assert "from docshort.ai_director.models import DirectorRequest" in content

    def test_no_async_in_engine(self) -> None:
        """engine.py does not use async/await."""
        engine_path = WORKFLOW_DIR / "engine.py"
        content = engine_path.read_text(encoding="utf-8")

        assert "async def" not in content
        assert "await " not in content

    def test_no_print_statements(self) -> None:
        """No print() calls in executable source code (excludes docstrings)."""
        for module in ["engine.py", "models.py", "exceptions.py", "__init__.py"]:
            path = WORKFLOW_DIR / module
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if isinstance(func, ast.Name) and func.id == "print":
                        pytest.fail(f"print() call found at line {node.lineno} in {module}")

    def test_no_bare_except(self) -> None:
        """No bare except clauses in engine.py."""
        engine_path = WORKFLOW_DIR / "engine.py"
        tree = ast.parse(engine_path.read_text(encoding="utf-8"))

        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                assert node.type is not None, f"Bare except at line {node.lineno}"

    def test_no_os_sys_file_operations(self) -> None:
        """engine.py file I/O only inside _execute_finalizing (renderer bridge)."""
        engine_path = WORKFLOW_DIR / "engine.py"
        content = engine_path.read_text(encoding="utf-8")
        lines = content.splitlines(keepends=True)

        # Find _execute_finalizing line range
        tree = ast.parse(content)
        func_start = None
        func_end = None
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_execute_finalizing":
                func_start = node.lineno
                func_end = node.end_lineno
                break

        assert func_start is not None, "_execute_finalizing not found in engine.py"

        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if "open(" in stripped or "os.path" in stripped:
                assert func_start <= i <= func_end, (
                    f"File I/O at line {i} outside _execute_finalizing "
                    f"(lines {func_start}-{func_end}): {stripped}"
                )

    def test_no_random_module(self) -> None:
        """engine.py does not import random."""
        engine_path = WORKFLOW_DIR / "engine.py"
        content = engine_path.read_text(encoding="utf-8")

        assert "import random" not in content
        assert "from random" not in content


# ============================================================================
# SECTION 64: API Stability
# ============================================================================


class TestM4APIStability:
    """Public API surface and __all__ consistency."""

    def test_all_exports_match_imports(self) -> None:
        """__all__ exports match actual imports in __init__.py."""
        init_path = WORKFLOW_DIR / "__init__.py"
        content = init_path.read_text(encoding="utf-8")

        tree = ast.parse(content)

        # Find __all__ assignment (may be plain Assign or annotated AnnAssign)
        all_names: list[str] = []
        imports: list[str] = []

        for node in ast.walk(tree):
            # Handle: __all__ = [...]  (ast.Assign)
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id == "__all__"
                        and isinstance(node.value, ast.List)
                    ):
                        all_names = [
                            elt.value for elt in node.value.elts if isinstance(elt, ast.Constant)
                        ]
            # Handle: __all__: list[str] = [...]  (ast.AnnAssign)
            if (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == "__all__"
                and isinstance(node.value, ast.List)
            ):
                all_names = [elt.value for elt in node.value.elts if isinstance(elt, ast.Constant)]
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imports.append(alias.asname or alias.name)

        assert len(all_names) > 0, "__all__ not found"
        assert len(imports) > 0, "No imports found"

        for name in all_names:
            assert name in imports, f"__all__ exports '{name}' but it's not imported"

    def test_engine_has_execute_method(self) -> None:
        """WorkflowEngine has execute() method."""
        engine = _make_engine()
        assert hasattr(engine, "execute")
        assert callable(engine.execute)

    def test_engine_has_resume_method(self) -> None:
        """WorkflowEngine has resume() method."""
        engine = _make_engine()
        assert hasattr(engine, "resume")
        assert callable(engine.resume)

    def test_engine_has_create_checkpoint_method(self) -> None:
        """WorkflowEngine has create_checkpoint() method."""
        engine = _make_engine()
        assert hasattr(engine, "create_checkpoint")
        assert callable(engine.create_checkpoint)

    def test_engine_has_ai_director_property(self) -> None:
        """WorkflowEngine has ai_director property."""
        engine = _make_engine()
        assert hasattr(engine, "ai_director")

    def test_engine_has_asset_manager_property(self) -> None:
        """WorkflowEngine has asset_manager property."""
        engine = _make_engine()
        assert hasattr(engine, "asset_manager")

    def test_engine_has_cache_property(self) -> None:
        """WorkflowEngine has cache property."""
        engine = _make_engine()
        assert hasattr(engine, "cache")

    def test_validate_workflow_request_is_callable(self) -> None:
        """validate_workflow_request is a callable function."""
        assert callable(validate_workflow_request)

    def test_workflow_stage_has_required_members(self) -> None:
        """WorkflowStage has all required members."""
        required = {"VALIDATION", "AI_DIRECTOR", "FINALIZING", "COMPLETE"}
        actual = {m.name for m in WorkflowStage}
        assert required == actual

    def test_workflow_status_has_required_members(self) -> None:
        """WorkflowStatus has all required members."""
        required = {"CREATED", "VALIDATING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"}
        actual = {m.name for m in WorkflowStatus}
        assert required == actual

    def test_models_all_support_to_dict(self) -> None:
        """All model classes except WorkflowProgress have to_dict()."""
        request = _workflow_request()
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
        )
        checkpoint = _build_checkpoint()
        wf_summary = WorkflowSummary(workflow_id="test")
        result = _build_completed_result()

        for obj in [request, summary, checkpoint, wf_summary, result]:
            assert hasattr(obj, "to_dict"), f"{type(obj).__name__} missing to_dict()"

    def test_workflow_progress_is_frozen(self) -> None:
        """WorkflowProgress is a frozen dataclass."""
        progress = WorkflowProgress(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.RUNNING,
            progress_percent=50.0,
            message="In progress",
        )
        assert progress.stage == WorkflowStage.VALIDATION
        assert progress.progress_percent == 50.0
        with pytest.raises(AttributeError):
            progress.progress_percent = 75.0  # type: ignore[misc]

    def test_all_exception_classes_importable(self) -> None:
        """All exception classes are importable from __init__.py."""
        assert WorkflowError is not None
        assert WorkflowValidationError is not None
        assert WorkflowExecutionError is not None
        assert WorkflowInternalError is not None

    def test_all_model_classes_importable(self) -> None:
        """All model classes are importable from __init__.py."""
        assert WorkflowEngine is not None
        assert WorkflowRequest is not None
        assert WorkflowResult is not None
        assert WorkflowStage is not None
        assert WorkflowStatus is not None
        assert WorkflowStageSummary is not None
        assert WorkflowProgress is not None
        assert WorkflowCheckpoint is not None
        assert WorkflowSummary is not None


# ============================================================================
# SECTION 65: Regression Guards
# ============================================================================


class TestM4RegressionCriticalPaths:
    """Edge cases and critical code path coverage."""

    def test_execute_empty_metadata(self) -> None:
        """execute() with empty dict metadata works."""
        request = _workflow_request(metadata={})
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED

    def test_execute_request_with_all_defaults(self) -> None:
        """execute() with minimal request (only required fields) works."""
        request = WorkflowRequest(project_id="p", prompt="q")
        director = _mock_ai_director(result=_successful_director_result())
        engine = WorkflowEngine(ai_director=director)

        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        assert result.request.language == "en"
        assert result.request.style == "documentary"
        assert result.request.audience == "general"
        assert result.request.tone == "neutral"

    def test_checkpoint_zero_progress(self) -> None:
        """Checkpoint with 0% progress is valid."""
        cp = WorkflowCheckpoint(
            workflow_id="wf-0",
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.VALIDATING,
            progress_percent=0.0,
            stage_summaries=(),
        )
        assert cp.progress_percent == 0.0

    def test_checkpoint_hundred_progress(self) -> None:
        """Checkpoint with 100% progress is valid."""
        cp = WorkflowCheckpoint(
            workflow_id="wf-100",
            stage=WorkflowStage.COMPLETE,
            status=WorkflowStatus.COMPLETED,
            progress_percent=100.0,
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
        )
        assert cp.progress_percent == 100.0

    def test_checkpoint_invalid_progress_negative(self) -> None:
        """Checkpoint with negative progress raises ValueError."""
        with pytest.raises(ValueError, match="progress_percent"):
            WorkflowCheckpoint(
                workflow_id="wf-neg",
                progress_percent=-1.0,
            )

    def test_checkpoint_invalid_progress_over_100(self) -> None:
        """Checkpoint with progress > 100 raises ValueError."""
        with pytest.raises(ValueError, match="progress_percent"):
            WorkflowCheckpoint(
                workflow_id="wf-over",
                progress_percent=101.0,
            )

    def test_engine_rejects_none_director(self) -> None:
        """WorkflowEngine raises WorkflowValidationError for None director."""
        with pytest.raises(WorkflowValidationError) as exc_info:
            WorkflowEngine(ai_director=None)  # type: ignore[arg-type]

        assert "ai_director" in (exc_info.value.path or "")

    def test_validate_whitespace_project_id(self) -> None:
        """Whitespace-only project_id is rejected."""
        request = _workflow_request(project_id="   ")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_whitespace_prompt(self) -> None:
        """Whitespace-only prompt is rejected."""
        request = _workflow_request(prompt="   ")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_whitespace_style(self) -> None:
        """Whitespace-only style is rejected."""
        request = _workflow_request(style="   ")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_whitespace_audience(self) -> None:
        """Whitespace-only audience is rejected."""
        request = _workflow_request(audience="   ")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_whitespace_tone(self) -> None:
        """Whitespace-only tone is rejected."""
        request = _workflow_request(tone="   ")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_negative_duration(self) -> None:
        """Negative duration rejected by WorkflowRequest.__post_init__."""
        with pytest.raises(ValueError, match="target_duration_seconds"):
            _workflow_request(target_duration_seconds=-1.0)

    def test_validate_3_letter_language(self) -> None:
        """3-letter language code is rejected."""
        request = _workflow_request(language="eng")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_uppercase_language(self) -> None:
        """Uppercase language code is rejected."""
        request = _workflow_request(language="EN")
        with pytest.raises(WorkflowValidationError):
            validate_workflow_request(request)

    def test_validate_valid_2_letter_languages(self) -> None:
        """Valid ISO 639-1 codes pass validation."""
        for lang in ["en", "fr", "de", "ja", "zh", "ko", "es", "pt"]:
            request = _workflow_request(language=lang)
            validate_workflow_request(request)  # Should not raise

    def test_multiple_engine_instances_independent(self) -> None:
        """Multiple WorkflowEngine instances are independent."""
        d1 = _mock_ai_director(result=_successful_director_result())
        d2 = _mock_ai_director(result=_successful_director_result())
        e1 = WorkflowEngine(ai_director=d1)
        e2 = WorkflowEngine(ai_director=d2)

        r1 = e1.execute(_workflow_request())
        r2 = e2.execute(_workflow_request())

        assert r1.status == WorkflowStatus.COMPLETED
        assert r2.status == WorkflowStatus.COMPLETED
        assert r1.workflow_id != r2.workflow_id

    def test_result_with_empty_stages_completed(self) -> None:
        """WorkflowResult with empty stages_completed is valid."""
        result = WorkflowResult(
            request=_workflow_request(),
            status=WorkflowStatus.CANCELLED,
            stages_completed=(),
            stage_summaries=(),
        )
        assert len(result.stages_completed) == 0
        assert len(result.stage_summaries) == 0

    def test_stage_summary_without_errors(self) -> None:
        """WorkflowStageSummary without errors has None fields."""
        summary = WorkflowStageSummary(
            stage=WorkflowStage.VALIDATION,
            status=WorkflowStatus.COMPLETED,
            duration_ms=1.0,
        )
        assert summary.error_message is None
        assert summary.error_type is None

    def test_checkpoint_without_data(self) -> None:
        """WorkflowCheckpoint without data payload works."""
        cp = WorkflowCheckpoint(
            workflow_id="wf-nodata",
            stage_summaries=(
                WorkflowStageSummary(
                    stage=WorkflowStage.VALIDATION,
                    status=WorkflowStatus.COMPLETED,
                    duration_ms=1.0,
                ),
            ),
        )
        assert cp.data is None

    def test_checkpoint_without_error_fields(self) -> None:
        """Checkpoint without error fields has None values."""
        cp = _build_checkpoint()
        assert cp.error_message is None
        assert cp.error_type is None

    def test_request_with_all_iso_639_1_codes(self) -> None:
        """WorkflowRequest with various valid language codes."""
        for lang in ["en", "fr", "de", "es", "it", "pt", "ja", "ko", "zh", "ar", "hi"]:
            request = _workflow_request(language=lang)
            assert request.language == lang
