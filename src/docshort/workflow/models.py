"""Workflow Engine data models.

This module implements the public data models for the Workflow Engine
orchestration layer.  All models are frozen dataclasses to ensure
immutability during workflow execution.

Models:

    - ``WorkflowStage``          -- workflow stage enumeration
    - ``WorkflowStatus``         -- workflow status enumeration
    - ``WorkflowRequest``        -- input request for the full workflow
    - ``WorkflowStageSummary``   -- per-stage execution summary
    - ``WorkflowProgress``       -- progress reporting snapshot
    - ``WorkflowCheckpoint``     -- checkpoint data for resume support
    - ``WorkflowSummary``        -- lightweight workflow status view
    - ``WorkflowResult``         -- complete workflow result

All models support deterministic round-trip serialization via
``to_dict()`` / ``from_dict()``.

Architecture:

    Workflow Engine owns orchestration only.  The downstream result
    type (``DirectorResult``) is imported from the AI Director module
    and stored in ``WorkflowResult``.  Workflow Engine never modifies,
    parses, or creates those objects.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Enumeration types
# ---------------------------------------------------------------------------


class WorkflowStage(Enum):
    """Workflow stage enumeration.

    Represents the ordered stages of the Workflow Engine pipeline.

    Members:

        VALIDATION:    Request validation.
        AI_DIRECTOR:   AI Director orchestration.
        FINALIZING:    Result aggregation and finalization.
        COMPLETE:      Workflow completed successfully.

    """

    VALIDATION = "validation"
    AI_DIRECTOR = "ai_director"
    FINALIZING = "finalizing"
    COMPLETE = "complete"


class WorkflowStatus(Enum):
    """Workflow status enumeration.

    Represents the current status of a workflow execution.

    Members:

        CREATED:    Workflow has been created but not started.
        VALIDATING: Workflow is validating the request.
        RUNNING:    Workflow is actively executing.
        COMPLETED:  Workflow completed successfully.
        FAILED:     Workflow failed with an error.
        CANCELLED:  Workflow was cancelled by the caller.

    """

    CREATED = "created"
    VALIDATING = "validating"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _generate_id() -> str:
    """Generate a UUID4 string for a new model object.

    Returns:
        A new UUID4 string in standard format.

    """
    return str(uuid.uuid4())


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a deep copy of *metadata*, or ``None``.

    Ensures callers cannot mutate internal state through shared
    references.

    """
    if metadata is None:
        return None
    return copy.deepcopy(metadata)


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowRequest:
    """Input request for the Workflow Engine pipeline.

    Contains all parameters needed to drive the full workflow from
    AI Director orchestration through to completion.

    The Workflow Engine validates this request at the top level and
    delegates domain-specific validation to downstream modules.

    Attributes:
        project_id:             Unique project identifier.
        prompt:                 User prompt describing the desired
                                content.  Must be non-empty.
        language:               ISO 639-1 language code (e.g. ``"en"``).
                                Must be a valid 2-letter code.
        target_duration_seconds: Target total duration in seconds.
                                Must be > 0.
        style:                  Script style (e.g. ``"documentary"``).
        audience:               Target audience (e.g. ``"general"``).
        tone:                   Script tone (e.g. ``"neutral"``).
        cancelled:              Cooperative cancellation flag.  When
                                ``True``, the workflow stops before the
                                next stage begins and returns with status
                                ``CANCELLED``.  Defaults to ``False``.
        metadata:               Optional metadata preserved in the
                                result.

    Raises:
        ValueError: If required fields are missing or invalid.

    """

    project_id: str = field()
    prompt: str = field()
    language: str = "en"
    target_duration_seconds: float = 60.0
    style: str = "documentary"
    audience: str = "general"
    tone: str = "neutral"
    cancelled: bool = False
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.project_id:
            raise ValueError("WorkflowRequest.project_id must be a non-empty string.")
        if not self.prompt:
            raise ValueError("WorkflowRequest.prompt must be a non-empty string.")
        if self.target_duration_seconds <= 0:
            msg = (
                f"WorkflowRequest.target_duration_seconds must be > 0, "
                f"got {self.target_duration_seconds}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Keys are alphabetically sorted.  Mutable metadata is
        deep-copied to prevent aliasing.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "audience": self.audience,
            "cancelled": self.cancelled,
            "language": self.language,
            "project_id": self.project_id,
            "prompt": self.prompt,
            "style": self.style,
            "target_duration_seconds": self.target_duration_seconds,
            "tone": self.tone,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowRequest:
        """Deserialize from a dictionary.

        Args:
            data: Dict with request fields.

        Returns:
            A new ``WorkflowRequest`` instance.

        """
        return cls(
            project_id=str(data.get("project_id", "")),
            prompt=str(data.get("prompt", "")),
            language=str(data.get("language", "en")),
            target_duration_seconds=float(data.get("target_duration_seconds", 60.0)),
            style=str(data.get("style", "documentary")),
            audience=str(data.get("audience", "general")),
            tone=str(data.get("tone", "neutral")),
            cancelled=bool(data.get("cancelled", False)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


# ---------------------------------------------------------------------------
# Stage summary model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowStageSummary:
    """Summary of a single workflow stage execution.

    Records the stage, its status, timing, and any error that
    occurred.

    Attributes:
        stage:          The workflow stage that was executed.
        status:         Status of the stage execution.
        duration_ms:    Wall-clock time for the stage in milliseconds.
        error_message:  Human-readable error message if the stage
                        failed.  ``None`` on success.
        error_type:     Fully qualified exception type name if the
                        stage failed.  ``None`` on success.

    """

    stage: WorkflowStage = field()
    status: WorkflowStatus = WorkflowStatus.CREATED
    duration_ms: float = 0.0
    error_message: str | None = None
    error_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "duration_ms": self.duration_ms,
            "stage": self.stage.value,
            "status": self.status.value,
        }
        if self.error_message is not None:
            d["error_message"] = self.error_message
        if self.error_type is not None:
            d["error_type"] = self.error_type
        return dict(sorted(d.items()))


# ---------------------------------------------------------------------------
# Progress update model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowProgress:
    """Progress reporting snapshot.

    Provides a lightweight view of workflow progress for callers
    that need real-time status updates.

    Attributes:
        stage:            Current workflow stage.
        status:           Current workflow status.
        progress_percent: Completion percentage (0-100).
        message:          Human-readable progress description.

    """

    stage: WorkflowStage = WorkflowStage.VALIDATION
    status: WorkflowStatus = WorkflowStatus.CREATED
    progress_percent: float = 0.0
    message: str = ""


# ---------------------------------------------------------------------------
# Checkpoint model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowCheckpoint:
    """Checkpoint data for resume support.

    Records a snapshot of workflow state at a specific point in
    execution for future resume capability.  Checkpoints capture
    enough state to resume a workflow from the next incomplete stage
    without re-running completed stages.

    Attributes:
        checkpoint_id:      Unique checkpoint identifier (UUID4).
        workflow_id:        The workflow this checkpoint belongs to.
        stage:              The workflow stage at checkpoint time.
        status:             Current workflow status at checkpoint time.
        timestamp_ms:       Wall-clock timestamp in milliseconds.
        progress_percent:   Completion percentage (0-100) at
                            checkpoint time.
        stage_summaries:    Completed stage summaries at checkpoint
                            time.
        director_result:    Director result if the AI Director stage
                            completed, or ``None``.
        error_message:      Human-readable error message if the
                            workflow failed.  ``None`` on success.
        error_type:         Fully qualified exception type name if
                            the workflow failed.  ``None`` on success.
        data:               Optional checkpoint payload.

    """

    workflow_id: str = field()
    checkpoint_id: str = field(default_factory=_generate_id)
    stage: WorkflowStage = WorkflowStage.AI_DIRECTOR
    status: WorkflowStatus = WorkflowStatus.CREATED
    timestamp_ms: float = 0.0
    progress_percent: float = 0.0
    stage_summaries: tuple[WorkflowStageSummary, ...] = field(
        default_factory=tuple,
    )
    director_result: Any = None
    error_message: str | None = None
    error_type: str | None = None
    data: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate checkpoint invariants."""
        if not (0.0 <= self.progress_percent <= 100.0):
            msg = f"progress_percent must be in [0.0, 100.0], got {self.progress_percent}"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "checkpoint_id": self.checkpoint_id,
            "error_message": self.error_message,
            "error_type": self.error_type,
            "progress_percent": self.progress_percent,
            "stage": self.stage.value,
            "stage_summaries": [_summary_to_dict(s) for s in self.stage_summaries],
            "status": self.status.value,
            "timestamp_ms": self.timestamp_ms,
            "workflow_id": self.workflow_id,
        }
        if self.director_result is not None:
            d["director_result"] = _serialize_result(self.director_result)
        meta = _deep_copy_metadata(self.data)
        if meta is not None:
            d["data"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowCheckpoint:
        """Deserialize from a dictionary.

        Args:
            data: Dict with checkpoint fields.

        Returns:
            A new ``WorkflowCheckpoint`` instance.

        """
        stage_summaries = tuple(_summary_from_dict(s) for s in data.get("stage_summaries", []))
        return cls(
            workflow_id=str(data.get("workflow_id", "")),
            checkpoint_id=str(data.get("checkpoint_id", _generate_id())),
            stage=WorkflowStage(data.get("stage", "ai_director")),
            status=WorkflowStatus(data.get("status", "created")),
            timestamp_ms=float(data.get("timestamp_ms", 0.0)),
            progress_percent=float(data.get("progress_percent", 0.0)),
            stage_summaries=stage_summaries,
            director_result=data.get("director_result"),
            error_message=data.get("error_message"),
            error_type=data.get("error_type"),
            data=_deep_copy_metadata(data.get("data")),
        )


# ---------------------------------------------------------------------------
# Workflow summary model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowSummary:
    """Lightweight workflow status view.

    Provides a read-only snapshot of workflow progress without
    carrying the full result payload.

    Attributes:
        workflow_id:      Unique workflow identifier.
        status:           Current workflow status.
        current_stage:    The stage currently being executed, or
                          ``None`` if the workflow has not started.
        progress_percent: Completion percentage (0-100).
        started_at_ms:    Wall-clock timestamp when the workflow
                          started, or 0.0 if not yet started.
        elapsed_ms:       Elapsed time since workflow start.

    """

    workflow_id: str = field()
    status: WorkflowStatus = WorkflowStatus.CREATED
    current_stage: WorkflowStage | None = None
    progress_percent: float = 0.0
    started_at_ms: float = 0.0
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "elapsed_ms": self.elapsed_ms,
            "progress_percent": self.progress_percent,
            "started_at_ms": self.started_at_ms,
            "status": self.status.value,
            "workflow_id": self.workflow_id,
        }
        if self.current_stage is not None:
            d["current_stage"] = self.current_stage.value
        return dict(sorted(d.items()))


# ---------------------------------------------------------------------------
# Workflow result model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowResult:
    """Complete result of a Workflow Engine execution.

    Contains the aggregated results from all downstream modules
    that were invoked during the workflow.

    Attributes:
        request:              The original ``WorkflowRequest``.
        status:               Overall workflow status.
        workflow_id:          Unique identifier for this workflow
                              run (UUID4).
        total_time_ms:        Wall-clock time for the full workflow
                              in milliseconds.
        director_result:      Result from AI Director (or ``None``
                              if the stage was skipped or failed).
        renderer_result:      Result from Renderer (or ``None``
                              if the stage was skipped or failed).
        stages_completed:     Ordered list of stages that were
                              successfully completed.
        stage_summaries:      Per-stage execution summaries.
        summary:              Lightweight workflow summary.
        metadata:             Optional result metadata.

    """

    request: WorkflowRequest = field()
    status: WorkflowStatus = WorkflowStatus.CREATED
    workflow_id: str = field(default_factory=_generate_id)
    total_time_ms: float = 0.0
    director_result: Any = None
    renderer_result: Any = None
    stages_completed: tuple[WorkflowStage, ...] = field(
        default_factory=tuple,
    )
    stage_summaries: tuple[WorkflowStageSummary, ...] = field(
        default_factory=tuple,
    )
    summary: WorkflowSummary | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Downstream result objects are serialized via their own
        ``to_dict()`` methods when available.  ``None`` results
        are omitted.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "request": self.request.to_dict(),
            "stages_completed": [s.value for s in self.stages_completed],
            "stage_summaries": [_summary_to_dict(s) for s in self.stage_summaries],
            "status": self.status.value,
            "total_time_ms": self.total_time_ms,
            "workflow_id": self.workflow_id,
        }
        # Serialize downstream results when available
        if self.director_result is not None:
            d["director_result"] = _serialize_result(
                self.director_result,
            )
        if self.renderer_result is not None:
            d["renderer_result"] = _serialize_result(
                self.renderer_result,
            )
        if self.summary is not None:
            d["summary"] = self.summary.to_dict()
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowResult:
        """Deserialize from a dictionary.

        Args:
            data: Dict with result fields, including ``request`` dict.

        Returns:
            A new ``WorkflowResult`` instance.

        """
        stages_completed = tuple(WorkflowStage(s) for s in data.get("stages_completed", []))
        stage_summaries = tuple(_summary_from_dict(s) for s in data.get("stage_summaries", []))
        summary_data = data.get("summary")
        if summary_data is not None:
            current_stage_raw = summary_data.get("current_stage")
            summary = WorkflowSummary(
                workflow_id=str(summary_data.get("workflow_id", "")),
                status=WorkflowStatus(summary_data.get("status", "created")),
                current_stage=(
                    WorkflowStage(current_stage_raw) if current_stage_raw is not None else None
                ),
                progress_percent=float(summary_data.get("progress_percent", 0.0)),
                started_at_ms=float(summary_data.get("started_at_ms", 0.0)),
                elapsed_ms=float(summary_data.get("elapsed_ms", 0.0)),
            )
        else:
            summary = None
        return cls(
            request=WorkflowRequest.from_dict(data.get("request", {})),
            status=WorkflowStatus(data.get("status", "created")),
            workflow_id=str(data.get("workflow_id", _generate_id())),
            total_time_ms=float(data.get("total_time_ms", 0.0)),
            stages_completed=stages_completed,
            stage_summaries=stage_summaries,
            summary=summary,
            renderer_result=data.get("renderer_result"),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------


def _summary_to_dict(summary: WorkflowStageSummary) -> dict[str, Any]:
    """Serialize a WorkflowStageSummary to a dict.

    Args:
        summary: The summary to serialize.

    Returns:
        A dict with deterministic key ordering.

    """
    d: dict[str, Any] = {
        "duration_ms": summary.duration_ms,
        "stage": summary.stage.value,
        "status": summary.status.value,
    }
    if summary.error_message is not None:
        d["error_message"] = summary.error_message
    if summary.error_type is not None:
        d["error_type"] = summary.error_type
    return dict(sorted(d.items()))


def _summary_from_dict(data: dict[str, Any]) -> WorkflowStageSummary:
    """Deserialize a WorkflowStageSummary from a dict.

    Args:
        data: Dict with summary fields.

    Returns:
        A new ``WorkflowStageSummary`` instance.

    """
    return WorkflowStageSummary(
        stage=WorkflowStage(data.get("stage", "ai_director")),
        status=WorkflowStatus(data.get("status", "created")),
        duration_ms=float(data.get("duration_ms", 0.0)),
        error_message=data.get("error_message"),
        error_type=data.get("error_type"),
    )


def _serialize_result(result: Any) -> Any:
    """Serialize a downstream result if it has ``to_dict()``.

    Args:
        result: A downstream result object.

    Returns:
        A dict if the result has ``to_dict()``, otherwise the result
        as-is.

    """
    if hasattr(result, "to_dict") and callable(result.to_dict):
        return result.to_dict()
    return result
