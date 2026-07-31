"""Workflow Engine orchestration layer.

This module implements the ``WorkflowEngine`` class -- the public
orchestration API that coordinates the AI Director into a single
end-to-end workflow.

Pipeline::

    WorkflowRequest
      |
      v
    Validate (VALIDATION stage)
      |
      v
    AI Director (AI_DIRECTOR stage)
      |
      v
    Finalize (FINALIZING stage)
      |
      v
    WorkflowResult

State Transitions::

    CREATED --> VALIDATING --> RUNNING --> COMPLETED
                                         --> FAILED
                                         --> CANCELLED

Progress Stages::

    VALIDATION    0%  --> 25%
    AI_DIRECTOR   25% --> 75%
    FINALIZING    75% --> 100%
    COMPLETE      100%

Checkpoint & Resume::

    execute() creates a checkpoint after each stage completes.
    resume(checkpoint) continues from the next incomplete stage.
    Completed stages are never re-run.
    Progress continues from the checkpoint, never restarts.

Design:

    - ``WorkflowEngine`` accepts one required dependency
      (``ai_director``) and two optional dependencies
      (``cache``, ``asset_manager``) via its constructor.
    - It exposes ``execute()`` and ``resume()`` methods with an
      optional ``progress_callback`` for deterministic progress
      reporting.
    - It does NOT perform AI generation, prompt building, response
      parsing, timeline generation, rendering, or caching -- those
      responsibilities belong to downstream modules.
    - Given identical requests and deterministic downstream modules,
      the output is 100% deterministic.

Responsibilities:

    - Workflow orchestration
    - Workflow state management
    - Workflow lifecycle control
    - Checkpoint creation and restoration
    - Resume orchestration
    - Cancellation propagation
    - Execution progress reporting
    - Workflow metadata management

Data Transformation:

    The Workflow Engine bridges the public model types between stages:

    1. ``WorkflowRequest`` -> ``DirectorRequest``

    Only public model types are imported.  No internal components
    (PromptBuilder, ResponseParser, providers, etc.) are used.

Exception Handling:

    - ``WorkflowValidationError`` -- propagated unchanged (from
      request validation).
    - ``WorkflowExecutionError`` -- wraps exceptions from
      downstream modules with ``__cause__`` preserved.
    - ``WorkflowInternalError`` -- propagated unchanged
      (defensive, should not occur in normal flow).

Public API:

    - ``WorkflowEngine`` -- orchestration class.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from docshort.workflow._protocols import AIDirectorProtocol
from docshort.workflow.exceptions import (
    WorkflowExecutionError,
    WorkflowValidationError,
)
from docshort.workflow.models import (
    WorkflowCheckpoint,
    WorkflowRequest,
    WorkflowResult,
    WorkflowStage,
    WorkflowStageSummary,
    WorkflowStatus,
    WorkflowSummary,
)

# ---------------------------------------------------------------------------
# Type alias for progress callback
# ---------------------------------------------------------------------------

ProgressCallback = Callable[..., None]
"""Signature for progress reporting callbacks."""


# ---------------------------------------------------------------------------
# Stage ordering for resume logic
# ---------------------------------------------------------------------------

_STAGE_ORDER: list[WorkflowStage] = [
    WorkflowStage.VALIDATION,
    WorkflowStage.AI_DIRECTOR,
    WorkflowStage.FINALIZING,
]
"""Ordered list of executable stages (excludes COMPLETE marker)."""


def _next_stage(current: WorkflowStage) -> WorkflowStage | None:
    """Return the next stage after *current*, or ``None``.

    Args:
        current: The current workflow stage.

    Returns:
        The next stage, or ``None`` if *current* is the last stage.

    """
    try:
        idx = _STAGE_ORDER.index(current)
    except ValueError:
        return None
    if idx + 1 < len(_STAGE_ORDER):
        return _STAGE_ORDER[idx + 1]
    return None


def _is_terminal(status: WorkflowStatus) -> bool:
    """Return ``True`` if *status* is a terminal workflow status.

    Terminal statuses: COMPLETED, FAILED, CANCELLED.

    Args:
        status: The workflow status to check.

    Returns:
        ``True`` if the status is terminal.

    """
    return status in (
        WorkflowStatus.COMPLETED,
        WorkflowStatus.FAILED,
        WorkflowStatus.CANCELLED,
    )


# ---------------------------------------------------------------------------
# WorkflowEngine
# ---------------------------------------------------------------------------


class WorkflowEngine:
    """Orchestration layer for the Workflow Engine pipeline.

    Coordinates the AI Director and Renderer into a single
    deterministic workflow.

    ``WorkflowEngine`` has:

        - One required constructor parameter (``ai_director``).
        - One optional constructor parameter (``renderer``) for
          rendering support.
        - Two optional constructor parameters (``cache``,
          ``asset_manager``) for future use.
        - No instance state beyond its configuration.

    This class has:

        - Two public methods: ``execute(request) -> WorkflowResult``
          and ``resume(checkpoint) -> WorkflowResult``.
        - No prompt building, no provider communication, no response
          parsing, no timeline generation, no rendering, no caching
          implementation.

    State Transitions::

        CREATED --> VALIDATING --> RUNNING --> COMPLETED
                                             --> FAILED
                                             --> CANCELLED

    Checkpoint & Resume::

        execute() creates checkpoints after each stage.
        resume(checkpoint) continues from the next incomplete stage.

    Usage::

        engine = WorkflowEngine(ai_director=director)
        result = engine.execute(request)

        # With progress reporting:
        def on_progress(*args: Any) -> None:
            print(f"Progress: {args}")

        result = engine.execute(request, progress_callback=on_progress)

        # Resume from checkpoint:
        checkpoint = _create_checkpoint(result)
        result = engine.resume(checkpoint)

    """

    def __init__(
        self,
        ai_director: AIDirectorProtocol,
        renderer: Any | None = None,
        asset_manager: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        """Initialize the WorkflowEngine.

        Args:
            ai_director:    An ``AIDirector`` instance.
            renderer:       Optional ``Renderer`` instance.
                            Defaults to ``None``.
            asset_manager:  Optional ``AssetManager`` instance.
                            Defaults to ``None``.
            cache:          Optional ``Cache`` instance.
                            Defaults to ``None``.

        Raises:
            WorkflowValidationError: If the required ``ai_director``
                dependency is ``None``.

        """
        _validate_dependencies(
            ai_director=ai_director,
        )
        self._ai_director: AIDirectorProtocol = ai_director
        self._renderer: Any | None = renderer
        self._asset_manager: Any | None = asset_manager
        self._cache: Any | None = cache

    @property
    def ai_director(self) -> AIDirectorProtocol:
        """Return the AI Director dependency.

        Returns:
            The AI Director instance.

        """
        return self._ai_director

    @property
    def renderer(self) -> Any | None:
        """Return the optional Renderer dependency.

        Returns:
            The Renderer instance, or ``None``.

        """
        return self._renderer

    @property
    def asset_manager(self) -> Any | None:
        """Return the optional AssetManager dependency.

        Returns:
            The AssetManager instance, or ``None``.

        """
        return self._asset_manager

    @property
    def cache(self) -> Any | None:
        """Return the optional Cache dependency.

        Returns:
            The Cache instance, or ``None``.

        """
        return self._cache

    def _emit_telemetry(self, total_ms: float) -> None:
        """Emit log-based telemetry for a completed workflow run.

        Internal metrics only — never leaves the process.  Stage-level
        durations are already carried by ``WorkflowStageSummary``.

        Args:
            total_ms: Total workflow wall-clock time in milliseconds.

        """
        from docshort.telemetry import emit_metric

        emit_metric("workflow.duration_ms", total_ms)
        cache = self._cache
        stats = getattr(cache, "stats", None)
        if stats is not None:
            snapshot = stats()
            emit_metric("cache.hits", float(getattr(snapshot, "hits", 0.0)))
            emit_metric("cache.misses", float(getattr(snapshot, "misses", 0.0)))

    # -------------------------------------------------------------------
    # Public API: execute
    # -------------------------------------------------------------------

    def execute(
        self,
        request: WorkflowRequest,
        progress_callback: ProgressCallback | None = None,
    ) -> WorkflowResult:
        """Execute the full workflow pipeline.

        Orchestrates the workflow: validate -> AI Director -> finalize
        -> aggregate results.

        This method never mutates *request* or its metadata.

        Progress reporting is deterministic -- the callback receives
        ``WorkflowProgress`` instances at fixed workflow points with
        no background threads.

        Cancellation is cooperative -- if ``request.cancelled`` is
        ``True`` before a stage begins, execution stops and the
        result has status ``CANCELLED``.

        State transitions::

            CREATED --> VALIDATING --> RUNNING --> COMPLETED
                                                 --> FAILED
                                                 --> CANCELLED

        Args:
            request: The workflow request to execute.
            progress_callback: Optional callback for progress
                updates.

        Returns:
            A ``WorkflowResult`` containing aggregated results from
            all downstream modules.

        Raises:
            WorkflowValidationError: If *request* is invalid.
            WorkflowExecutionError: If a downstream module fails.
            WorkflowInternalError: If an unexpected error occurs.

        """
        pipeline_start: float = time.perf_counter()
        started_at_ms: float = pipeline_start * 1000.0
        stages_completed: list[WorkflowStage] = []
        summaries: list[WorkflowStageSummary] = []

        # -- Stage 1: VALIDATION -----------------------------------------
        _, validation_summary = _run_stage(
            stage=WorkflowStage.VALIDATION,
            request=request,
            progress_callback=progress_callback,
            executor=_execute_validation,
            dependencies=(),
        )
        summaries.append(validation_summary)

        if validation_summary.status != WorkflowStatus.COMPLETED:
            return _build_failed_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                started_at_ms=started_at_ms,
            )

        stages_completed.append(WorkflowStage.VALIDATION)

        # -- Check cancellation after validation -------------------------
        if request.cancelled:
            return _build_cancelled_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                started_at_ms=started_at_ms,
            )

        # -- Stage 2: AI DIRECTOR ----------------------------------------
        director_result, director_summary = _run_stage(
            stage=WorkflowStage.AI_DIRECTOR,
            request=request,
            progress_callback=progress_callback,
            executor=_execute_ai_director,
            dependencies=(self._ai_director,),
        )
        summaries.append(director_summary)

        if director_summary.status != WorkflowStatus.COMPLETED:
            return _build_failed_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                director_result=None,
                started_at_ms=started_at_ms,
            )

        stages_completed.append(WorkflowStage.AI_DIRECTOR)

        # -- Check cancellation after AI Director ------------------------
        if request.cancelled:
            return _build_cancelled_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                director_result=director_result,
                started_at_ms=started_at_ms,
            )

        # -- Stage 3: FINALIZING -----------------------------------------
        renderer_result, finalizing_summary = _run_stage(
            stage=WorkflowStage.FINALIZING,
            request=request,
            progress_callback=progress_callback,
            executor=_execute_finalizing,
            dependencies=(director_result, self._renderer, self._asset_manager),
        )
        summaries.append(finalizing_summary)

        if finalizing_summary.status != WorkflowStatus.COMPLETED:
            return _build_failed_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                director_result=director_result,
                started_at_ms=started_at_ms,
            )

        stages_completed.append(WorkflowStage.FINALIZING)

        # -- Emit completion progress ------------------------------------
        _emit_progress(
            progress_callback,
            stage=WorkflowStage.COMPLETE,
            status=WorkflowStatus.COMPLETED,
            progress_percent=100.0,
            message="Workflow completed successfully",
        )

        # -- Build and return result -------------------------------------
        total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0
        elapsed_ms: float = total_ms

        summary = WorkflowSummary(
            workflow_id="",  # filled below
            status=WorkflowStatus.COMPLETED,
            current_stage=WorkflowStage.COMPLETE,
            progress_percent=100.0,
            started_at_ms=started_at_ms,
            elapsed_ms=elapsed_ms,
        )

        result = WorkflowResult(
            request=request,
            status=WorkflowStatus.COMPLETED,
            total_time_ms=total_ms,
            director_result=director_result,
            renderer_result=renderer_result,
            stages_completed=tuple(stages_completed),
            stage_summaries=tuple(summaries),
            summary=summary,
        )

        # -- Emit lightweight telemetry (internal log-based metrics) ----
        self._emit_telemetry(total_ms)

        # Rebuild summary with the actual workflow_id
        return WorkflowResult(
            request=result.request,
            status=result.status,
            workflow_id=result.workflow_id,
            total_time_ms=result.total_time_ms,
            director_result=result.director_result,
            renderer_result=result.renderer_result,
            stages_completed=result.stages_completed,
            stage_summaries=result.stage_summaries,
            summary=WorkflowSummary(
                workflow_id=result.workflow_id,
                status=result.status,
                current_stage=WorkflowStage.COMPLETE,
                progress_percent=100.0,
                started_at_ms=started_at_ms,
                elapsed_ms=elapsed_ms,
            ),
            metadata=result.metadata,
        )

    # -------------------------------------------------------------------
    # Public API: resume
    # -------------------------------------------------------------------

    def resume(
        self,
        checkpoint: WorkflowCheckpoint,
        progress_callback: ProgressCallback | None = None,
    ) -> WorkflowResult:
        """Resume a workflow from a checkpoint.

        Continues execution from the next incomplete stage.  Never
        re-runs completed stages.  If the checkpoint represents a
        completed workflow, returns immediately with the checkpoint
        state.

        Progress after resume continues from the previous checkpoint
        value and never decreases.

        Args:
            checkpoint: The checkpoint to resume from.
            progress_callback: Optional callback for progress
                updates.

        Returns:
            A ``WorkflowResult`` containing the aggregated results.

        Raises:
            WorkflowValidationError: If the checkpoint is invalid.
            WorkflowExecutionError: If a downstream module fails
                during resume.

        """
        # -- Validate checkpoint -----------------------------------------
        _validate_checkpoint(checkpoint)

        # -- If already terminal, build recovery result ------------------
        if _is_terminal(checkpoint.status):
            return _build_recovery_result(
                checkpoint=checkpoint,
            )

        # -- Determine resume point --------------------------------------
        resume_stage = _next_stage(checkpoint.stage)
        if resume_stage is None:
            # Checkpoint is at COMPLETE — already done
            return _build_recovery_result(
                checkpoint=checkpoint,
            )

        # -- Set up pipeline state from checkpoint -----------------------
        pipeline_start: float = time.perf_counter()
        started_at_ms: float = checkpoint.timestamp_ms
        # Rebuild stages_completed from summaries (completed stages)
        stages_completed: list[WorkflowStage] = [
            s.stage for s in checkpoint.stage_summaries if s.status == WorkflowStatus.COMPLETED
        ]
        summaries: list[WorkflowStageSummary] = list(checkpoint.stage_summaries)
        director_result: Any = checkpoint.director_result
        renderer_result: Any = None

        # Rebuild the request from the checkpoint data
        # The request is embedded in checkpoint.data or must be provided
        # For now, we reconstruct from checkpoint metadata
        request = _rebuild_request_from_checkpoint(checkpoint)

        # -- Emit resume progress ----------------------------------------
        _emit_progress(
            progress_callback,
            stage=resume_stage,
            status=WorkflowStatus.RUNNING,
            progress_percent=checkpoint.progress_percent,
            message=f"Resuming from {resume_stage.value.replace('_', ' ')}...",
        )

        # -- Execute remaining stages ------------------------------------
        current_stage: WorkflowStage | None = resume_stage

        while current_stage is not None and current_stage != WorkflowStage.COMPLETE:
            # Check cancellation before each stage
            if request.cancelled:
                return _build_cancelled_result(
                    request=request,
                    pipeline_start=pipeline_start,
                    stages_completed=stages_completed,
                    summaries=summaries,
                    director_result=director_result,
                    started_at_ms=started_at_ms,
                )

            if current_stage == WorkflowStage.VALIDATION:
                _, stage_summary = _run_stage(
                    stage=WorkflowStage.VALIDATION,
                    request=request,
                    progress_callback=progress_callback,
                    executor=_execute_validation,
                    dependencies=(),
                )
                summaries.append(stage_summary)

                if stage_summary.status != WorkflowStatus.COMPLETED:
                    return _build_failed_result(
                        request=request,
                        pipeline_start=pipeline_start,
                        stages_completed=stages_completed,
                        summaries=summaries,
                        director_result=director_result,
                        started_at_ms=started_at_ms,
                    )

                stages_completed.append(WorkflowStage.VALIDATION)

            elif current_stage == WorkflowStage.AI_DIRECTOR:
                director_result, stage_summary = _run_stage(
                    stage=WorkflowStage.AI_DIRECTOR,
                    request=request,
                    progress_callback=progress_callback,
                    executor=_execute_ai_director,
                    dependencies=(self._ai_director,),
                )
                summaries.append(stage_summary)

                if stage_summary.status != WorkflowStatus.COMPLETED:
                    return _build_failed_result(
                        request=request,
                        pipeline_start=pipeline_start,
                        stages_completed=stages_completed,
                        summaries=summaries,
                        director_result=None,
                        started_at_ms=started_at_ms,
                    )

                stages_completed.append(WorkflowStage.AI_DIRECTOR)

            elif current_stage == WorkflowStage.FINALIZING:
                renderer_result, stage_summary = _run_stage(
                    stage=WorkflowStage.FINALIZING,
                    request=request,
                    progress_callback=progress_callback,
                    executor=_execute_finalizing,
                    dependencies=(director_result, self._renderer, self._asset_manager),
                )
                summaries.append(stage_summary)

                if stage_summary.status != WorkflowStatus.COMPLETED:
                    return _build_failed_result(
                        request=request,
                        pipeline_start=pipeline_start,
                        stages_completed=stages_completed,
                        summaries=summaries,
                        director_result=director_result,
                        started_at_ms=started_at_ms,
                    )

                stages_completed.append(WorkflowStage.FINALIZING)

            current_stage = _next_stage(current_stage)

        # -- Emit completion progress ------------------------------------
        _emit_progress(
            progress_callback,
            stage=WorkflowStage.COMPLETE,
            status=WorkflowStatus.COMPLETED,
            progress_percent=100.0,
            message="Workflow completed successfully",
        )

        # -- Build and return result -------------------------------------
        total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0
        elapsed_ms: float = total_ms

        return WorkflowResult(
            request=request,
            status=WorkflowStatus.COMPLETED,
            workflow_id=checkpoint.workflow_id,
            total_time_ms=total_ms,
            director_result=director_result,
            renderer_result=renderer_result,
            stages_completed=tuple(stages_completed),
            stage_summaries=tuple(summaries),
            summary=WorkflowSummary(
                workflow_id=checkpoint.workflow_id,
                status=WorkflowStatus.COMPLETED,
                current_stage=WorkflowStage.COMPLETE,
                progress_percent=100.0,
                started_at_ms=started_at_ms,
                elapsed_ms=elapsed_ms,
            ),
            metadata=None,
        )

    # -------------------------------------------------------------------
    # Public API: create_checkpoint
    # -------------------------------------------------------------------

    def create_checkpoint(
        self,
        result: WorkflowResult,
    ) -> WorkflowCheckpoint:
        """Create a checkpoint from a workflow result.

        Captures the current workflow state for potential future
        resume.  The checkpoint includes stage summaries, progress,
        and any completed downstream results.

        Args:
            result: The workflow result to checkpoint.

        Returns:
            A ``WorkflowCheckpoint`` capturing the workflow state.

        """
        # Determine the last completed stage
        if result.stages_completed:
            last_stage = result.stages_completed[-1]
        else:
            last_stage = WorkflowStage.VALIDATION

        # Determine progress from summary
        progress = 0.0
        if result.summary is not None:
            progress = result.summary.progress_percent

        # Propagate error info from failed stage summaries
        error_message: str | None = None
        error_type: str | None = None
        for s in result.stage_summaries:
            if s.status == WorkflowStatus.FAILED:
                if s.error_message:
                    error_message = s.error_message
                if s.error_type:
                    error_type = s.error_type

        # Embed the original request so resume() can faithfully reconstruct it
        checkpoint_data: dict[str, Any] = {
            "request": result.request.to_dict(),
        }

        return WorkflowCheckpoint(
            workflow_id=result.workflow_id,
            stage=last_stage,
            status=result.status,
            timestamp_ms=result.summary.started_at_ms if result.summary else 0.0,
            progress_percent=progress,
            stage_summaries=result.stage_summaries,
            director_result=result.director_result,
            error_message=error_message,
            error_type=error_type,
            data=checkpoint_data,
        )


# ---------------------------------------------------------------------------
# Public validation entry point
# ---------------------------------------------------------------------------


def validate_workflow_request(
    request: WorkflowRequest,
) -> None:
    """Validate a ``WorkflowRequest``.

    Performs Workflow-level validation only.  Domain-specific
    validation is delegated to downstream modules during workflow
    execution.

    Validation rules:

        1. ``project_id`` -- must be a non-empty string.
        2. ``prompt`` -- must be a non-empty string.
        3. ``language`` -- must be a valid ISO 639-1 code (2 lowercase
           letters).
        4. ``target_duration_seconds`` -- must be > 0.
        5. ``style`` -- must be non-empty.
        6. ``audience`` -- must be non-empty.
        7. ``tone`` -- must be non-empty.

    Args:
        request: The request to validate.

    Raises:
        WorkflowValidationError: If validation fails.

    """
    import re

    # 1. project_id
    if not request.project_id or not request.project_id.strip():
        raise WorkflowValidationError(
            "WorkflowRequest.project_id must be a non-empty string.",
            stage="validation",
            path="project_id",
        )

    # 2. prompt
    if not request.prompt or not request.prompt.strip():
        raise WorkflowValidationError(
            "WorkflowRequest.prompt must be a non-empty string.",
            stage="validation",
            path="prompt",
        )

    # 3. language
    iso_639_1 = re.compile(r"^[a-z]{2}$")
    if not iso_639_1.match(request.language):
        raise WorkflowValidationError(
            f"WorkflowRequest.language must be a valid ISO 639-1 code "
            f"(2 lowercase letters), got {request.language!r}.",
            stage="validation",
            path="language",
        )

    # 4. target_duration_seconds
    if request.target_duration_seconds <= 0:
        raise WorkflowValidationError(
            f"WorkflowRequest.target_duration_seconds must be > 0, "
            f"got {request.target_duration_seconds}.",
            stage="validation",
            path="target_duration_seconds",
        )

    # 5. style
    if not request.style or not request.style.strip():
        raise WorkflowValidationError(
            "WorkflowRequest.style must be a non-empty string.",
            stage="validation",
            path="style",
        )

    # 6. audience
    if not request.audience or not request.audience.strip():
        raise WorkflowValidationError(
            "WorkflowRequest.audience must be a non-empty string.",
            stage="validation",
            path="audience",
        )

    # 7. tone
    if not request.tone or not request.tone.strip():
        raise WorkflowValidationError(
            "WorkflowRequest.tone must be a non-empty string.",
            stage="validation",
            path="tone",
        )


# ---------------------------------------------------------------------------
# Internal helpers -- dependency validation
# ---------------------------------------------------------------------------


def _validate_dependencies(
    ai_director: AIDirectorProtocol | None,
) -> None:
    """Validate that required dependencies are non-None.

    Args:
        ai_director: The AI Director dependency.

    Raises:
        WorkflowValidationError: If any required dependency is
            ``None``.

    """
    if ai_director is None:
        raise WorkflowValidationError(
            "WorkflowEngine requires a non-None ai_director.",
            stage="initialization",
            path="ai_director",
        )


# ---------------------------------------------------------------------------
# Internal helpers -- checkpoint validation
# ---------------------------------------------------------------------------


def _validate_checkpoint(checkpoint: WorkflowCheckpoint) -> None:
    """Validate a checkpoint for resume.

    Args:
        checkpoint: The checkpoint to validate.

    Raises:
        WorkflowValidationError: If the checkpoint is invalid.

    """
    if not checkpoint.workflow_id:
        raise WorkflowValidationError(
            "WorkflowCheckpoint.workflow_id must be a non-empty string.",
            stage="resume",
            path="workflow_id",
        )
    if not checkpoint.stage_summaries:
        raise WorkflowValidationError(
            "WorkflowCheckpoint.stage_summaries must not be empty.",
            stage="resume",
            path="stage_summaries",
        )


def _rebuild_request_from_checkpoint(
    checkpoint: WorkflowCheckpoint,
) -> WorkflowRequest:
    """Rebuild a WorkflowRequest from checkpoint data.

    Uses the checkpoint data payload to reconstruct the original
    request.  If the data payload is not available, creates a
    minimal request with the workflow_id as project_id.

    Args:
        checkpoint: The checkpoint containing request data.

    Returns:
        A ``WorkflowRequest`` suitable for resume execution.

    """
    if checkpoint.data is not None and "request" in checkpoint.data:
        return WorkflowRequest.from_dict(checkpoint.data["request"])

    # Fallback: build minimal request from checkpoint
    return WorkflowRequest(
        project_id=checkpoint.workflow_id,
        prompt="Resumed workflow",
        language="en",
        target_duration_seconds=60.0,
    )


# ---------------------------------------------------------------------------
# Internal helpers -- progress reporting
# ---------------------------------------------------------------------------


def _emit_progress(
    callback: ProgressCallback | None,
    *,
    stage: WorkflowStage,
    status: WorkflowStatus,
    progress_percent: float,
    message: str,
) -> None:
    """Emit a progress update if a callback is registered.

    Args:
        callback: Optional progress callback.
        stage: Current workflow stage.
        status: Current workflow status.
        progress_percent: Completion percentage (0-100).
        message: Human-readable progress description.

    """
    if callback is not None:
        from docshort.workflow.models import WorkflowProgress

        callback(
            WorkflowProgress(
                stage=stage,
                status=status,
                progress_percent=progress_percent,
                message=message,
            )
        )


# ---------------------------------------------------------------------------
# Internal helpers -- stage execution
# ---------------------------------------------------------------------------


def _run_stage(
    *,
    stage: WorkflowStage,
    request: WorkflowRequest,
    progress_callback: ProgressCallback | None,
    executor: Callable[..., Any],
    dependencies: tuple[Any, ...],
) -> tuple[Any, WorkflowStageSummary]:
    """Execute a single workflow stage with progress reporting.

    Emits a RUNNING progress update before execution and records
    timing.  Catches all exceptions and wraps them as
    ``WorkflowExecutionError`` with ``__cause__`` preserved.

    Args:
        stage: The workflow stage to execute.
        request: The original workflow request.
        progress_callback: Optional progress callback.
        executor: Callable that executes the stage logic.
        dependencies: Positional args for the executor (after
            ``request``).

    Returns:
        A tuple of ``(result, summary)`` where *result* is the
        stage output (or ``None`` on failure) and *summary* is the
        ``WorkflowStageSummary``.

    """
    stage_name: str = stage.value

    # -- Emit RUNNING progress ------------------------------------------
    _emit_progress(
        progress_callback,
        stage=stage,
        status=WorkflowStatus.RUNNING,
        progress_percent=_stage_progress_percent(stage, is_start=True),
        message=f"Starting {stage_name.replace('_', ' ')}...",
    )

    # -- Execute --------------------------------------------------------
    start: float = time.perf_counter()

    try:
        result: Any = executor(request, *dependencies)
    except WorkflowValidationError:
        # Workflow-level validation -- propagate unchanged.
        raise
    except Exception as exc:
        elapsed_ms: float = (time.perf_counter() - start) * 1000.0
        summary = WorkflowStageSummary(
            stage=stage,
            status=WorkflowStatus.FAILED,
            duration_ms=elapsed_ms,
            error_message=str(exc),
            error_type=type(exc).__qualname__,
        )
        # Emit FAILED progress
        _emit_progress(
            progress_callback,
            stage=stage,
            status=WorkflowStatus.FAILED,
            progress_percent=_stage_progress_percent(stage, is_start=False),
            message=f"{stage_name.replace('_', ' ')} failed: {exc}",
        )
        # Wrap as WorkflowExecutionError with __cause__ preserved
        workflow_exc = WorkflowExecutionError(
            f"{stage_name} failed: {exc}",
            stage=stage_name,
        )
        workflow_exc.__cause__ = exc
        raise workflow_exc from exc

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    summary = WorkflowStageSummary(
        stage=stage,
        status=WorkflowStatus.COMPLETED,
        duration_ms=elapsed_ms,
    )

    # -- Emit COMPLETED progress ----------------------------------------
    _emit_progress(
        progress_callback,
        stage=stage,
        status=WorkflowStatus.COMPLETED,
        progress_percent=_stage_progress_percent(stage, is_start=False),
        message=f"{stage_name.replace('_', ' ')} complete",
    )

    return result, summary


def _stage_progress_percent(stage: WorkflowStage, *, is_start: bool) -> float:
    """Return deterministic progress percent for a stage.

    Progress layout::

        VALIDATION    0%  --> 25%
        AI_DIRECTOR   25% --> 75%
        FINALIZING    75% --> 100%
        COMPLETE      100%

    Args:
        stage: The workflow stage.
        is_start: ``True`` for the start of the stage, ``False``
            for the end.

    Returns:
        A deterministic progress percentage.

    """
    _percents: dict[tuple[WorkflowStage, bool], float] = {
        (WorkflowStage.VALIDATION, True): 0.0,
        (WorkflowStage.VALIDATION, False): 25.0,
        (WorkflowStage.AI_DIRECTOR, True): 25.0,
        (WorkflowStage.AI_DIRECTOR, False): 75.0,
        (WorkflowStage.FINALIZING, True): 75.0,
        (WorkflowStage.FINALIZING, False): 100.0,
    }
    return _percents.get((stage, is_start), 0.0)


# ---------------------------------------------------------------------------
# Internal helpers -- stage executors
# ---------------------------------------------------------------------------


def _execute_validation(
    request: WorkflowRequest,
    *_args: Any,
) -> None:
    """Execute the validation stage.

    Validates the ``WorkflowRequest`` using ``validate_workflow_request``.

    Args:
        request: The original workflow request.
        *_args: Ignored (for signature compatibility).

    Raises:
        WorkflowValidationError: If validation fails.

    """
    validate_workflow_request(request)


def _execute_ai_director(
    request: WorkflowRequest,
    ai_director: Any,
) -> Any:
    """Execute the AI Director stage.

    Converts ``WorkflowRequest`` -> ``DirectorRequest`` and calls
    ``AIDirector.generate()``.

    Args:
        request: The original workflow request.
        ai_director: The AI Director instance.

    Returns:
        A ``DirectorResult``.

    Raises:
        Exception: Any exception from AI Director is propagated
            to the caller for wrapping.

    """
    from docshort.ai_director.models import DirectorRequest

    director_request = DirectorRequest(
        project_id=request.project_id,
        prompt=request.prompt,
        language=request.language,
        target_duration_seconds=request.target_duration_seconds,
        style=request.style,
        audience=request.audience,
        tone=request.tone,
        cancelled=request.cancelled,
        metadata=_copy_metadata(request.metadata),
    )

    return ai_director.generate(director_request)


def _execute_finalizing(
    request: WorkflowRequest,
    director_result: Any,
    renderer: Any,
    asset_manager: Any | None = None,
) -> Any:
    """Execute the finalizing stage.

    If a ``director_result`` with a timeline and a ``renderer`` are
    both available, serialises the timeline to AITL JSON, writes it
    to a temporary file, and invokes the renderer to produce the
    final MP4 output.

    When an ``asset_manager`` is provided the stage resolves every
    ``asset_id`` reference in the timeline via ``AssetManager`` and
    injects the resolved ``assets`` array into the AITL document so
    the renderer can locate media files.

    When rendering is not needed (no result, no renderer) this
    function returns ``None`` and records timing + progress only.

    Args:
        request:         The original workflow request.
        director_result: Result from AI Director, or ``None``.
        renderer:        A ``Renderer`` instance, or ``None``.
        asset_manager:   Optional ``AssetManager`` for resolving
                         asset references in the timeline.

    Returns:
        A ``RendererResult`` if rendering was performed, or ``None``
        if no rendering was needed.

    Raises:
        WorkflowExecutionError: If any asset_id in the timeline cannot
            be found in the AssetManager registry.
        Exception: Any exception from the renderer is propagated
            to the caller for wrapping.

    """
    # Safety: no director result or no renderer -> no-op
    if director_result is None or renderer is None:
        return None

    # Safety: no timeline result -> no-op
    timeline_result = getattr(director_result, "timeline_result", None)
    if timeline_result is None:
        return None

    # Safety: no timeline engine object -> no-op
    timeline = getattr(timeline_result, "timeline", None)
    if timeline is None:
        return None

    # Lazy imports to keep module-level imports clean
    import json
    import os
    import tempfile
    from contextlib import suppress

    from docshort.renderer.models import RendererRequest
    from docshort.timeline.serializer import aitl_project_to_dict

    # 1. Serialise Timeline to the Project.1 AITL document consumed by the
    #    Rust renderer (timeline wrapped under a ``timeline`` key).
    aitl_dict = aitl_project_to_dict(timeline)

    # 2. Resolve assets if AssetManager is available
    if asset_manager is not None:
        # Synthesize + register narration wavs first so the timeline's
        # NarrationClip asset references resolve (TASK-039).
        from docshort.workflow.narration import synthesize_narration_assets

        synthesize_narration_assets(director_result, asset_manager)
        assets = _resolve_timeline_assets(timeline, asset_manager)
        if assets:
            aitl_dict["assets"] = assets

    aitl_json = json.dumps(aitl_dict, indent=2)

    # 2. Write to a temporary .aitl.json file
    fd, temp_path = tempfile.mkstemp(suffix=".aitl.json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(aitl_json)

        # 3. Build output path: exports/<project_id>.mp4
        output_dir = os.path.join(os.getcwd(), "exports")
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(
            output_dir,
            f"{request.project_id}.mp4",
        )

        # 4. Construct RendererRequest and invoke renderer
        render_request = RendererRequest(
            input_path=temp_path,
            output_path=output_path,
        )

        # pass through the renderer (it already accepts RendererRequest)
        renderer_result = renderer.render(render_request)
        return renderer_result

    finally:
        # 5. Clean up the temporary AITL file
        with suppress(OSError):
            os.unlink(temp_path)


# ---------------------------------------------------------------------------
# Internal helpers -- data transformation
# ---------------------------------------------------------------------------


def _copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a shallow copy of metadata, or ``None``.

    Args:
        metadata: Optional metadata dictionary.

    Returns:
        A new dictionary or ``None``.

    """
    if metadata is None:
        return None
    return dict(metadata)


# ---------------------------------------------------------------------------
# Internal helpers -- asset resolution
# ---------------------------------------------------------------------------


def _resolve_timeline_assets(
    timeline: Any,
    asset_manager: Any,
) -> list[dict[str, Any]]:
    """Collect and resolve all asset references in a timeline.

    Walks every scene, track, and segment looking for ``asset_id``
    attributes.  Each unique asset ID is looked up in the
    ``AssetManager``, resolved to a local file path, and returned as
    a list of ``{id, url, asset_type}`` dicts suitable for the AITL
    ``assets`` array.

    Args:
        timeline:      A ``Timeline`` (or duck-typed equivalent).
        asset_manager: An ``AssetManager`` instance.

    Returns:
        A list of resolved asset dicts, one per unique ``asset_id``.

    Raises:
        WorkflowExecutionError: If an ``asset_id`` cannot be found in
            the asset registry.

    """
    # Collect unique asset IDs from all segments that carry one.
    asset_ids: set[str] = set()
    scenes = getattr(timeline, "scenes", [])
    for scene in scenes:
        tracks = getattr(scene, "tracks", [])
        for track in tracks:
            segments = getattr(track, "segments", [])
            for seg in segments:
                asset_id: str | None = getattr(seg, "asset_id", None)
                if asset_id:
                    asset_ids.add(asset_id)

    if not asset_ids:
        return []

    # Resolve each unique asset ID.
    resolved: list[dict[str, Any]] = []
    for asset_id in sorted(asset_ids):
        # 1. Locate asset via AssetManager.find_asset()
        asset = asset_manager.find_asset(asset_id, by="id")
        if asset is None:
            raise WorkflowExecutionError(
                f"Asset '{asset_id}' referenced in timeline not found in AssetManager registry.",
                stage="finalizing",
            )

        # 2. Resolve asset URI to a local file path.
        # ponytail: resolve_asset raises AssetResolutionError; _run_stage wraps it
        resolved_path = asset_manager.resolve_asset(asset.uri)

        # 3. Convert Path -> string for JSON serialisation.
        url = str(resolved_path)

        # 4. Build dict matching the Rust Asset struct.
        # Real Asset.type is an AssetType(str, Enum); str() of a str-Enum
        # yields "AssetType.AUDIO", so use .value (plain-string mock assets
        # keep working via getattr default).
        asset_type = getattr(asset.type, "value", asset.type)
        resolved.append(
            {
                "id": asset_id,
                "url": url,
                "asset_type": str(asset_type),
            }
        )

    return resolved


# ---------------------------------------------------------------------------
# Internal helpers -- result builders
# ---------------------------------------------------------------------------


def _build_cancelled_result(
    *,
    request: WorkflowRequest,
    pipeline_start: float,
    stages_completed: list[WorkflowStage],
    summaries: list[WorkflowStageSummary],
    director_result: Any = None,
    started_at_ms: float = 0.0,
) -> WorkflowResult:
    """Build a ``WorkflowResult`` with ``CANCELLED`` status.

    Args:
        request: The original workflow request.
        pipeline_start: ``time.perf_counter()`` at workflow start.
        stages_completed: Stages completed before cancellation.
        summaries: Stage summaries collected before cancellation.
        director_result: Director result if completed, else ``None``.
        started_at_ms: Wall-clock timestamp when the workflow started.

    Returns:
        A ``WorkflowResult`` with status ``CANCELLED``.

    """
    total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0

    result = WorkflowResult(
        request=request,
        status=WorkflowStatus.CANCELLED,
        total_time_ms=total_ms,
        director_result=director_result,
        stages_completed=tuple(stages_completed),
        stage_summaries=tuple(summaries),
    )

    return WorkflowResult(
        request=result.request,
        status=result.status,
        workflow_id=result.workflow_id,
        total_time_ms=result.total_time_ms,
        director_result=result.director_result,
        stages_completed=result.stages_completed,
        stage_summaries=result.stage_summaries,
        summary=WorkflowSummary(
            workflow_id=result.workflow_id,
            status=WorkflowStatus.CANCELLED,
            current_stage=None,
            progress_percent=0.0,
            started_at_ms=started_at_ms,
            elapsed_ms=total_ms,
        ),
        metadata=result.metadata,
    )


def _build_failed_result(
    *,
    request: WorkflowRequest,
    pipeline_start: float,
    stages_completed: list[WorkflowStage],
    summaries: list[WorkflowStageSummary],
    director_result: Any = None,
    started_at_ms: float = 0.0,
) -> WorkflowResult:
    """Build a ``WorkflowResult`` with ``FAILED`` status.

    Args:
        request: The original workflow request.
        pipeline_start: ``time.perf_counter()`` at workflow start.
        stages_completed: Stages completed before failure.
        summaries: Stage summaries collected before failure.
        director_result: Director result if completed, else ``None``.
        started_at_ms: Wall-clock timestamp when the workflow started.

    Returns:
        A ``WorkflowResult`` with status ``FAILED``.

    """
    total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0

    result = WorkflowResult(
        request=request,
        status=WorkflowStatus.FAILED,
        total_time_ms=total_ms,
        director_result=director_result,
        stages_completed=tuple(stages_completed),
        stage_summaries=tuple(summaries),
    )

    return WorkflowResult(
        request=result.request,
        status=result.status,
        workflow_id=result.workflow_id,
        total_time_ms=result.total_time_ms,
        director_result=result.director_result,
        stages_completed=result.stages_completed,
        stage_summaries=result.stage_summaries,
        summary=WorkflowSummary(
            workflow_id=result.workflow_id,
            status=WorkflowStatus.FAILED,
            current_stage=None,
            progress_percent=0.0,
            started_at_ms=started_at_ms,
            elapsed_ms=total_ms,
        ),
        metadata=result.metadata,
    )


def _build_recovery_result(
    checkpoint: WorkflowCheckpoint,
) -> WorkflowResult:
    """Build a ``WorkflowResult`` from a terminal checkpoint.

    When resuming from a terminal checkpoint (COMPLETED, FAILED,
    CANCELLED), returns the result reflecting the checkpoint state.

    Args:
        checkpoint: The terminal checkpoint.

    Returns:
        A ``WorkflowResult`` matching the checkpoint state.

    """
    # Rebuild request from checkpoint
    request = _rebuild_request_from_checkpoint(checkpoint)

    return WorkflowResult(
        request=request,
        status=checkpoint.status,
        workflow_id=checkpoint.workflow_id,
        total_time_ms=0.0,
        director_result=checkpoint.director_result,
        stages_completed=tuple(
            s.stage for s in checkpoint.stage_summaries if s.status == WorkflowStatus.COMPLETED
        ),
        stage_summaries=checkpoint.stage_summaries,
        summary=WorkflowSummary(
            workflow_id=checkpoint.workflow_id,
            status=checkpoint.status,
            current_stage=checkpoint.stage,
            progress_percent=checkpoint.progress_percent,
            started_at_ms=checkpoint.timestamp_ms,
            elapsed_ms=0.0,
        ),
        metadata=None,
    )
