"""AI Director data models.

This module implements the public data models for the AI Director
orchestration layer.  All models are frozen dataclasses to ensure
immutability during pipeline execution.

Models:

    - ``DirectorStage``       -- pipeline stage enumeration
    - ``DirectorStatus``      -- pipeline status enumeration
    - ``DirectorRequest``     -- input request for the full pipeline
    - ``ExecutionSummary``    -- per-stage execution summary
    - ``ProgressUpdate``      -- progress reporting snapshot
    - ``DirectorResult``      -- complete pipeline result

All models support deterministic round-trip serialization via
``to_dict()`` / ``from_dict()``.

Architecture:

    AIDirector owns orchestration only.  The downstream result types
    (``ScriptGenerationResult``, ``StoryPlanningResult``,
    ``GenerationResult``) are imported from their respective modules
    and stored in ``DirectorResult``.  AIDirector never modifies,
    parses, or creates those objects.

    For Milestone 1, ``DirectorResult`` stores ``None`` for
    downstream results since the pipeline is not yet implemented.
    Future milestones will populate these fields.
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


class DirectorStage(Enum):
    """Pipeline stage enumeration.

    Represents the ordered stages of the AI Director pipeline.

    Members:

        SCRIPT_GENERATION:  Script generation via ScriptGenerator.
        SCENE_PLANNING:     Scene planning via ScenePlanner.
        TIMELINE_GENERATION: Timeline generation via TimelineGenerator.
        COMPLETE:           Pipeline completed successfully.

    """

    SCRIPT_GENERATION = "script_generation"
    SCENE_PLANNING = "scene_planning"
    TIMELINE_GENERATION = "timeline_generation"
    COMPLETE = "complete"


class DirectorStatus(Enum):
    """Pipeline status enumeration.

    Represents the current status of a pipeline execution.

    Members:

        PENDING:   Pipeline has not started.
        RUNNING:   Pipeline is actively executing.
        COMPLETED: Pipeline completed successfully.
        FAILED:    Pipeline failed with an error.
        CANCELLED: Pipeline was cancelled by the caller.

    """

    PENDING = "pending"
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
class DirectorRequest:
    """Input request for the AI Director pipeline.

    Contains all parameters needed to drive the full pipeline from
    script generation through scene planning to timeline generation.

    The AI Director validates this request at the top level and
    delegates domain-specific validation to each downstream module.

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
                                ``True``, the pipeline stops before the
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
            raise ValueError("DirectorRequest.project_id must be a non-empty string.")
        if not self.prompt:
            raise ValueError("DirectorRequest.prompt must be a non-empty string.")
        if self.target_duration_seconds <= 0:
            msg = (
                f"DirectorRequest.target_duration_seconds must be > 0, "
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
    def from_dict(cls, data: dict[str, Any]) -> DirectorRequest:
        """Deserialize from a dictionary.

        Args:
            data: Dict with request fields.

        Returns:
            A new ``DirectorRequest`` instance.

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
# Execution summary model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExecutionSummary:
    """Summary of a single pipeline stage execution.

    Records the stage, its status, timing, and any error that
    occurred.

    Attributes:
        stage:          The pipeline stage that was executed.
        status:         Status of the stage execution.
        duration_ms:    Wall-clock time for the stage in milliseconds.
        error_message:  Human-readable error message if the stage
                        failed.  ``None`` on success.
        error_type:     Fully qualified exception type name if the
                        stage failed.  ``None`` on success.

    """

    stage: DirectorStage = field()
    status: DirectorStatus = DirectorStatus.PENDING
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
class ProgressUpdate:
    """Progress reporting snapshot.

    Provides a lightweight view of pipeline progress for callers
    that need real-time status updates.

    Attributes:
        stage:            Current pipeline stage.
        status:           Current pipeline status.
        progress_percent: Completion percentage (0-100).
        message:          Human-readable progress description.

    """

    stage: DirectorStage = DirectorStage.SCRIPT_GENERATION
    status: DirectorStatus = DirectorStatus.PENDING
    progress_percent: float = 0.0
    message: str = ""


# ---------------------------------------------------------------------------
# Director result model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DirectorResult:
    """Complete result of an AI Director pipeline execution.

    Contains the aggregated results from all downstream modules
    that were invoked during the pipeline.

    Attributes:
        request:              The original ``DirectorRequest``.
        status:               Overall pipeline status.
        generation_id:        Unique identifier for this generation
                              run (UUID4).
        total_time_ms:        Wall-clock time for the full pipeline
                              in milliseconds.
        script_result:        Result from ScriptGenerator (or ``None``
                              if the stage was skipped or failed).
        scene_result:         Result from ScenePlanner (or ``None``
                              if the stage was skipped or failed).
        timeline_result:      Result from TimelineGenerator (or
                              ``None`` if the stage was skipped or
                              failed).
        stages_completed:     Ordered list of stages that were
                              successfully completed.
        stage_summaries:      Per-stage execution summaries.
        metadata:             Optional result metadata.

    """

    request: DirectorRequest = field()
    status: DirectorStatus = DirectorStatus.PENDING
    generation_id: str = field(default_factory=_generate_id)
    total_time_ms: float = 0.0
    script_result: Any = None
    scene_result: Any = None
    timeline_result: Any = None
    stages_completed: tuple[DirectorStage, ...] = field(
        default_factory=tuple,
    )
    stage_summaries: tuple[ExecutionSummary, ...] = field(
        default_factory=tuple,
    )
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
            "generation_id": self.generation_id,
            "request": self.request.to_dict(),
            "stages_completed": [s.value for s in self.stages_completed],
            "stage_summaries": [_summary_to_dict(s) for s in self.stage_summaries],
            "status": self.status.value,
            "total_time_ms": self.total_time_ms,
        }
        # Serialize downstream results when available
        if self.script_result is not None:
            d["script_result"] = _serialize_result(
                self.script_result,
            )
        if self.scene_result is not None:
            d["scene_result"] = _serialize_result(
                self.scene_result,
            )
        if self.timeline_result is not None:
            d["timeline_result"] = _serialize_result(
                self.timeline_result,
            )
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DirectorResult:
        """Deserialize from a dictionary.

        Args:
            data: Dict with result fields, including ``request`` dict.

        Returns:
            A new ``DirectorResult`` instance.

        """
        stages_completed = tuple(DirectorStage(s) for s in data.get("stages_completed", []))
        stage_summaries = tuple(_summary_from_dict(s) for s in data.get("stage_summaries", []))
        return cls(
            request=DirectorRequest.from_dict(data.get("request", {})),
            status=DirectorStatus(data.get("status", "pending")),
            generation_id=str(data.get("generation_id", _generate_id())),
            total_time_ms=float(data.get("total_time_ms", 0.0)),
            stages_completed=stages_completed,
            stage_summaries=stage_summaries,
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------


def _summary_to_dict(summary: ExecutionSummary) -> dict[str, Any]:
    """Serialize an ExecutionSummary to a dict.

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


def _summary_from_dict(data: dict[str, Any]) -> ExecutionSummary:
    """Deserialize an ExecutionSummary from a dict.

    Args:
        data: Dict with summary fields.

    Returns:
        A new ``ExecutionSummary`` instance.

    """
    return ExecutionSummary(
        stage=DirectorStage(data.get("stage", "script_generation")),
        status=DirectorStatus(data.get("status", "pending")),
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
