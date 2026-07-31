"""AI Director orchestration layer.

This module implements the ``AIDirector`` class — the public
orchestration API that coordinates all downstream modules into a
single end-to-end pipeline.

Pipeline::

    DirectorRequest
      |
      v
    Validate DirectorRequest
      |
      v
    ScriptGenerator.generate()
      |
      v
    ScenePlanner.plan()
      |
      v
    TimelineGenerator.generate()
      |
      v
    DirectorResult

Design:

    - ``AIDirector`` accepts three required generator instances
      (``ScriptGenerator``, ``ScenePlanner``, ``TimelineGenerator``)
      and two optional dependencies (``AssetManager``, ``Cache``)
      via its constructor.
    - It exposes a single ``generate()`` method with an optional
      ``progress_callback`` for deterministic progress reporting.
    - It does NOT implement prompt construction, provider
      communication, response parsing, rendering, or caching — those
      responsibilities belong to the downstream modules.
    - Given identical requests and deterministic downstream modules,
      the output is 100% deterministic.

Responsibilities:

    - Request orchestration
    - Execution ordering
    - Dependency coordination
    - Pipeline composition
    - Result aggregation
    - Progress reporting
    - Cancellation propagation

Data Transformation:

    The Director bridges the public model types between stages:

    1. ``DirectorRequest`` → ``ScriptGenerationRequest``
    2. ``ScriptGenerationResult`` → ``ScenePlanRequest``
    3. ``StoryPlanningResult`` (planner) → ``StoryPlan`` (timeline)
    4. ``DirectorRequest`` → ``ProjectPlan`` (defaults)

    Only public model types are imported.  No internal components
    (PromptBuilder, ResponseParser, providers, etc.) are used.

Exception Handling:

    - ``AIDirectorValidationError`` — propagated unchanged (from
      request validation).
    - ``AIDirectorExecutionError`` — wraps exceptions from
      downstream modules with ``__cause__`` preserved.
    - ``AIDirectorInternalError`` — propagated unchanged
      (defensive, should not occur in normal flow).

Public API:

    - ``AIDirector`` — orchestration class.
"""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from typing import Any

from docshort.ai_director._protocols import (
    ScenePlannerProtocol,
    ScriptGeneratorProtocol,
    TimelineGeneratorProtocol,
)
from docshort.ai_director.exceptions import (
    AIDirectorExecutionError,
    AIDirectorValidationError,
)
from docshort.ai_director.models import (
    DirectorRequest,
    DirectorResult,
    DirectorStage,
    DirectorStatus,
    ExecutionSummary,
    ProgressUpdate,
)

# ---------------------------------------------------------------------------
# Type alias for progress callback
# ---------------------------------------------------------------------------

ProgressCallback = Callable[[ProgressUpdate], None]
"""Signature for progress reporting callbacks."""


# ---------------------------------------------------------------------------
# AIDirector
# ---------------------------------------------------------------------------


class AIDirector:
    """Orchestration layer for the AI Director pipeline.

    Coordinates ``ScriptGenerator``, ``ScenePlanner``, and
    ``TimelineGenerator`` into a single deterministic pipeline.

    ``AIDirector`` has:

        - Three required constructor parameters (``script_generator``,
          ``scene_planner``, ``timeline_generator``).
        - Two optional constructor parameters (``asset_manager``,
          ``cache``) for future use.
        - No instance state beyond its configuration.

    This class has:

        - One public method: ``generate(request) -> DirectorResult``.
        - No prompt building, no provider communication, no response
          parsing, no rendering, no caching implementation.

    Usage::

        director = AIDirector(
            script_generator=script_gen,
            scene_planner=scene_plan,
            timeline_generator=timeline_gen,
        )
        result = director.generate(request)

        # With progress reporting:
        def on_progress(update: ProgressUpdate) -> None:
            print(f"{update.stage.value}: {update.progress_percent}%")

        result = director.generate(request, progress_callback=on_progress)

    """

    def __init__(
        self,
        script_generator: ScriptGeneratorProtocol,
        scene_planner: ScenePlannerProtocol,
        timeline_generator: TimelineGeneratorProtocol,
        asset_manager: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        """Initialize the AIDirector.

        Args:
            script_generator:  A ``ScriptGenerator`` instance.
            scene_planner:     A ``ScenePlanner`` instance.
            timeline_generator: A ``TimelineGenerator`` instance.
            asset_manager:     Optional ``AssetManager`` instance.
                               Defaults to ``None``.
            cache:             Optional ``Cache`` instance.
                               Defaults to ``None``.

        Raises:
            AIDirectorValidationError: If any required dependency is
                ``None``.

        """
        _validate_dependencies(
            script_generator=script_generator,
            scene_planner=scene_planner,
            timeline_generator=timeline_generator,
        )
        self._script_generator: ScriptGeneratorProtocol = script_generator
        self._scene_planner: ScenePlannerProtocol = scene_planner
        self._timeline_generator: TimelineGeneratorProtocol = timeline_generator
        self._asset_manager: Any | None = asset_manager
        self._cache: Any | None = cache

    @property
    def script_generator(self) -> ScriptGeneratorProtocol:
        """Return the ScriptGenerator dependency.

        Returns:
            The ScriptGenerator instance.

        """
        return self._script_generator

    @property
    def scene_planner(self) -> ScenePlannerProtocol:
        """Return the ScenePlanner dependency.

        Returns:
            The ScenePlanner instance.

        """
        return self._scene_planner

    @property
    def timeline_generator(self) -> TimelineGeneratorProtocol:
        """Return the TimelineGenerator dependency.

        Returns:
            The TimelineGenerator instance.

        """
        return self._timeline_generator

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

    def generate(
        self,
        request: DirectorRequest,
        progress_callback: ProgressCallback | None = None,
    ) -> DirectorResult:
        """Execute the full AI Director pipeline.

        Orchestrates the pipeline: validate → ScriptGenerator →
        ScenePlanner → TimelineGenerator → aggregate results.

        This method never mutates *request* or its metadata.

        Progress reporting is deterministic — the callback receives
        ``ProgressUpdate`` snapshots at fixed pipeline points with
        no background threads.

        Cancellation is cooperative — if ``request.cancelled`` is
        ``True`` before a stage begins, execution stops and the
        result has status ``CANCELLED``.

        Args:
            request: The director request to execute.
            progress_callback: Optional callback for progress
                updates.  Receives a ``ProgressUpdate`` at each
                pipeline stage transition.

        Returns:
            A ``DirectorResult`` containing aggregated results from
            all downstream modules.

        Raises:
            AIDirectorValidationError: If *request* is invalid.
            AIDirectorExecutionError: If a downstream module fails.
            AIDirectorInternalError: If an unexpected error occurs.

        """
        pipeline_start: float = time.perf_counter()
        stages_completed: list[DirectorStage] = []
        summaries: list[ExecutionSummary] = []

        # -- Validate request -------------------------------------------
        validate_director_request(request)

        # -- Check initial cancellation ---------------------------------
        if request.cancelled:
            return _build_cancelled_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
            )

        # -- Stage 1: Script Generation ---------------------------------
        script_result, script_summary = _run_stage(
            stage=DirectorStage.SCRIPT_GENERATION,
            request=request,
            progress_callback=progress_callback,
            executor=_execute_script_generation,
            dependencies=(self._script_generator,),
        )
        summaries.append(script_summary)

        if script_summary.status != DirectorStatus.COMPLETED:
            return _build_failed_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                script_result=None,
            )
        stages_completed.append(DirectorStage.SCRIPT_GENERATION)

        # -- Check cancellation ------------------------------------------
        if request.cancelled:
            return _build_cancelled_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                script_result=script_result,
            )

        # -- Stage 2: Scene Planning -------------------------------------
        scene_result, scene_summary = _run_stage(
            stage=DirectorStage.SCENE_PLANNING,
            request=request,
            progress_callback=progress_callback,
            executor=_execute_scene_planning,
            dependencies=(self._scene_planner, script_result),
        )
        summaries.append(scene_summary)

        if scene_summary.status != DirectorStatus.COMPLETED:
            return _build_failed_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                script_result=script_result,
            )
        stages_completed.append(DirectorStage.SCENE_PLANNING)

        # -- Check cancellation ------------------------------------------
        if request.cancelled:
            return _build_cancelled_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                script_result=script_result,
                scene_result=scene_result,
            )

        # -- Stage 3: Timeline Generation --------------------------------
        timeline_result, timeline_summary = _run_stage(
            stage=DirectorStage.TIMELINE_GENERATION,
            request=request,
            progress_callback=progress_callback,
            executor=_execute_timeline_generation,
            dependencies=(
                self._timeline_generator,
                scene_result,
            ),
        )
        summaries.append(timeline_summary)

        if timeline_summary.status != DirectorStatus.COMPLETED:
            return _build_failed_result(
                request=request,
                pipeline_start=pipeline_start,
                stages_completed=stages_completed,
                summaries=summaries,
                script_result=script_result,
                scene_result=scene_result,
            )
        stages_completed.append(DirectorStage.TIMELINE_GENERATION)

        # -- Emit completion progress ------------------------------------
        _emit_progress(
            progress_callback,
            stage=DirectorStage.COMPLETE,
            status=DirectorStatus.COMPLETED,
            progress_percent=100.0,
            message="Pipeline completed successfully",
        )

        # -- Build and return result -------------------------------------
        total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0

        return DirectorResult(
            request=request,
            status=DirectorStatus.COMPLETED,
            total_time_ms=total_ms,
            script_result=script_result,
            scene_result=scene_result,
            timeline_result=timeline_result,
            stages_completed=tuple(stages_completed),
            stage_summaries=tuple(summaries),
        )


# ---------------------------------------------------------------------------
# Public validation entry point
# ---------------------------------------------------------------------------


def validate_director_request(
    request: DirectorRequest,
) -> None:
    """Validate a ``DirectorRequest``.

    Performs Director-level validation only.  Domain-specific
    validation is delegated to downstream modules during pipeline
    execution.

    Validation rules:

        1. ``project_id`` — must be a non-empty string.
        2. ``prompt`` — must be a non-empty string.
        3. ``language`` — must be a valid ISO 639-1 code (2 lowercase
           letters).
        4. ``target_duration_seconds`` — must be > 0.
        5. ``style`` — must be non-empty.
        6. ``audience`` — must be non-empty.
        7. ``tone`` — must be non-empty.

    Args:
        request: The request to validate.

    Raises:
        AIDirectorValidationError: If validation fails.

    """
    import re

    # 1. project_id
    if not request.project_id or not request.project_id.strip():
        raise AIDirectorValidationError(
            "DirectorRequest.project_id must be a non-empty string.",
            stage="validation",
            path="project_id",
        )

    # 2. prompt
    if not request.prompt or not request.prompt.strip():
        raise AIDirectorValidationError(
            "DirectorRequest.prompt must be a non-empty string.",
            stage="validation",
            path="prompt",
        )

    # 3. language
    iso_639_1 = re.compile(r"^[a-z]{2}$")
    if not iso_639_1.match(request.language):
        raise AIDirectorValidationError(
            f"DirectorRequest.language must be a valid ISO 639-1 code "
            f"(2 lowercase letters), got {request.language!r}.",
            stage="validation",
            path="language",
        )

    # 4. target_duration_seconds
    if request.target_duration_seconds <= 0:
        raise AIDirectorValidationError(
            f"DirectorRequest.target_duration_seconds must be > 0, "
            f"got {request.target_duration_seconds}.",
            stage="validation",
            path="target_duration_seconds",
        )

    # 5. style
    if not request.style or not request.style.strip():
        raise AIDirectorValidationError(
            "DirectorRequest.style must be a non-empty string.",
            stage="validation",
            path="style",
        )

    # 6. audience
    if not request.audience or not request.audience.strip():
        raise AIDirectorValidationError(
            "DirectorRequest.audience must be a non-empty string.",
            stage="validation",
            path="audience",
        )

    # 7. tone
    if not request.tone or not request.tone.strip():
        raise AIDirectorValidationError(
            "DirectorRequest.tone must be a non-empty string.",
            stage="validation",
            path="tone",
        )


# ---------------------------------------------------------------------------
# Internal helpers — dependency validation
# ---------------------------------------------------------------------------


def _validate_dependencies(
    script_generator: ScriptGeneratorProtocol | None,
    scene_planner: ScenePlannerProtocol | None,
    timeline_generator: TimelineGeneratorProtocol | None,
) -> None:
    """Validate that required dependencies are non-None.

    Args:
        script_generator:  The script generator dependency.
        scene_planner:     The scene planner dependency.
        timeline_generator: The timeline generator dependency.

    Raises:
        AIDirectorValidationError: If any required dependency is
            ``None``.

    """
    if script_generator is None:
        raise AIDirectorValidationError(
            "AIDirector requires a non-None script_generator.",
            stage="initialization",
            path="script_generator",
        )
    if scene_planner is None:
        raise AIDirectorValidationError(
            "AIDirector requires a non-None scene_planner.",
            stage="initialization",
            path="scene_planner",
        )
    if timeline_generator is None:
        raise AIDirectorValidationError(
            "AIDirector requires a non-None timeline_generator.",
            stage="initialization",
            path="timeline_generator",
        )


# ---------------------------------------------------------------------------
# Internal helpers — progress reporting
# ---------------------------------------------------------------------------


def _emit_progress(
    callback: ProgressCallback | None,
    *,
    stage: DirectorStage,
    status: DirectorStatus,
    progress_percent: float,
    message: str,
) -> None:
    """Emit a progress update if a callback is registered.

    Args:
        callback: Optional progress callback.
        stage: Current pipeline stage.
        status: Current pipeline status.
        progress_percent: Completion percentage (0-100).
        message: Human-readable progress description.

    """
    if callback is not None:
        callback(
            ProgressUpdate(
                stage=stage,
                status=status,
                progress_percent=progress_percent,
                message=message,
            )
        )


# ---------------------------------------------------------------------------
# Internal helpers — stage execution
# ---------------------------------------------------------------------------


def _run_stage(
    *,
    stage: DirectorStage,
    request: DirectorRequest,
    progress_callback: ProgressCallback | None,
    executor: Callable[..., Any],
    dependencies: tuple[Any, ...],
) -> tuple[Any, ExecutionSummary]:
    """Execute a single pipeline stage with progress reporting.

    Emits a RUNNING progress update before execution and records
    timing.  Catches all exceptions and wraps them as
    ``AIDirectorExecutionError`` with ``__cause__`` preserved.

    Args:
        stage: The pipeline stage to execute.
        request: The original director request.
        progress_callback: Optional progress callback.
        executor: Callable that executes the stage logic.
        dependencies: Positional args for the executor (after
            ``request``).

    Returns:
        A tuple of ``(result, summary)`` where *result* is the
        stage output (or ``None`` on failure) and *summary* is the
        ``ExecutionSummary``.

    """
    stage_name: str = stage.value

    # -- Emit RUNNING progress ------------------------------------------
    _emit_progress(
        progress_callback,
        stage=stage,
        status=DirectorStatus.RUNNING,
        progress_percent=_stage_progress_percent(stage, is_start=True),
        message=f"Starting {stage_name.replace('_', ' ')}...",
    )

    # -- Execute --------------------------------------------------------
    start: float = time.perf_counter()

    try:
        result: Any = executor(request, *dependencies)
    except AIDirectorValidationError:
        # Director-level validation — propagate unchanged.
        raise
    except Exception as exc:
        elapsed_ms: float = (time.perf_counter() - start) * 1000.0
        summary = ExecutionSummary(
            stage=stage,
            status=DirectorStatus.FAILED,
            duration_ms=elapsed_ms,
            error_message=str(exc),
            error_type=type(exc).__qualname__,
        )
        # Emit FAILED progress
        _emit_progress(
            progress_callback,
            stage=stage,
            status=DirectorStatus.FAILED,
            progress_percent=_stage_progress_percent(stage, is_start=False),
            message=f"{stage_name.replace('_', ' ')} failed: {exc}",
        )
        # Wrap as AIDirectorExecutionError with __cause__ preserved
        director_exc = AIDirectorExecutionError(
            f"{stage_name} failed: {exc}",
            stage=stage_name,
        )
        director_exc.__cause__ = exc
        raise director_exc from exc

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    summary = ExecutionSummary(
        stage=stage,
        status=DirectorStatus.COMPLETED,
        duration_ms=elapsed_ms,
    )

    # -- Emit COMPLETED progress ----------------------------------------
    _emit_progress(
        progress_callback,
        stage=stage,
        status=DirectorStatus.COMPLETED,
        progress_percent=_stage_progress_percent(stage, is_start=False),
        message=f"{stage_name.replace('_', ' ')} complete",
    )

    return result, summary


def _stage_progress_percent(stage: DirectorStage, *, is_start: bool) -> float:
    """Return deterministic progress percent for a stage.

    Progress milestones (never decrease, always finish at 100%):

    - SCRIPT_GENERATION:    0% → 20%
    - SCENE_PLANNING:      20% → 50%
    - TIMELINE_GENERATION:  50% → 80%
    - COMPLETE:            100%

    Args:
        stage: The pipeline stage.
        is_start: ``True`` for the start of the stage, ``False``
            for the end.

    Returns:
        A deterministic progress percentage.

    """
    _percents: dict[tuple[DirectorStage, bool], float] = {
        (DirectorStage.SCRIPT_GENERATION, True): 0.0,
        (DirectorStage.SCRIPT_GENERATION, False): 20.0,
        (DirectorStage.SCENE_PLANNING, True): 20.0,
        (DirectorStage.SCENE_PLANNING, False): 50.0,
        (DirectorStage.TIMELINE_GENERATION, True): 50.0,
        (DirectorStage.TIMELINE_GENERATION, False): 80.0,
    }
    return _percents.get((stage, is_start), 0.0)


# ---------------------------------------------------------------------------
# Internal helpers — individual stage executors
# ---------------------------------------------------------------------------


def _execute_script_generation(
    request: DirectorRequest,
    script_generator: Any,
) -> Any:
    """Execute the ScriptGenerator stage.

    Converts ``DirectorRequest`` → ``ScriptGenerationRequest`` and
    calls ``ScriptGenerator.generate()``.

    Args:
        request: The original director request.
        script_generator: The ScriptGenerator instance.

    Returns:
        A ``ScriptGenerationResult``.

    Raises:
        Exception: Any exception from ScriptGenerator is propagated
            to the caller for wrapping.

    """
    from docshort.script_generator.models import ScriptGenerationRequest

    script_request = ScriptGenerationRequest(
        project_id=request.project_id,
        prompt=request.prompt,
        language=request.language,
        target_duration_seconds=request.target_duration_seconds,
        style=request.style,
        audience=request.audience,
        tone=request.tone,
        metadata=_copy_metadata(request.metadata),
    )

    return script_generator.generate(script_request)


def _execute_scene_planning(
    request: DirectorRequest,
    scene_planner: Any,
    script_result: Any,
) -> Any:
    """Execute the ScenePlanner stage.

    Converts ``ScriptGenerationResult`` → ``ScenePlanRequest`` and
    calls ``ScenePlanner.plan()``.

    Args:
        request: The original director request.
        scene_planner: The ScenePlanner instance.
        script_result: The ``ScriptGenerationResult`` from Stage 1.

    Returns:
        A ``StoryPlanningResult``.

    Raises:
        Exception: Any exception from ScenePlanner is propagated
            to the caller for wrapping.

    """
    from docshort.planner.models import ScenePlanRequest

    script = script_result.script

    scenes_data: list[dict[str, Any]] = [scene.to_dict() for scene in script.scenes]

    scene_request = ScenePlanRequest(
        script_id=script.id,
        scenes=scenes_data,
        language=script.language,
        target_duration_seconds=(
            script.total_duration_seconds if script.total_duration_seconds > 0 else None
        ),
        tone=request.tone,
        metadata=_copy_metadata(request.metadata),
    )

    return scene_planner.plan(scene_request)


def _execute_timeline_generation(
    request: DirectorRequest,
    timeline_generator: Any,
    scene_result: Any,
) -> Any:
    """Execute the TimelineGenerator stage.

    Converts ``StoryPlanningResult`` to ``(ProjectPlan, StoryPlan)``
    for the Timeline Generator and calls
    ``TimelineGenerator.generate()``.

    Args:
        request: The original director request.
        timeline_generator: The TimelineGenerator instance.
        scene_result: The ``StoryPlanningResult`` from Stage 2.

    Returns:
        A ``GenerationResult``.

    Raises:
        Exception: Any exception from TimelineGenerator is propagated
            to the caller for wrapping.

    """
    story_plan = _convert_story_plan(scene_result.story_plan)
    project_plan = _build_project_plan(request)

    return timeline_generator.generate(project_plan, story_plan)


# ---------------------------------------------------------------------------
# Internal helpers — data transformation between stages
# ---------------------------------------------------------------------------


def _copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a deep copy of metadata, or ``None``.

    Ensures callers cannot mutate internal state through shared
    references to nested dictionaries.

    Args:
        metadata: Optional metadata dictionary.

    Returns:
        A new dictionary (deep-copied) or ``None``.

    """
    if metadata is None:
        return None
    return copy.deepcopy(metadata)


def _build_project_plan(
    request: DirectorRequest,
) -> Any:
    """Build a default ``ProjectPlan`` from the director request.

    Uses sensible defaults for frame rate, resolution, and
    transitions.  The Director does not own project configuration —
    these defaults are appropriate for Milestone 2.

    Args:
        request: The original director request.

    Returns:
        A ``ProjectPlan`` instance.

    """
    from docshort.timeline_generator.planning_models import ProjectPlan

    return ProjectPlan(
        frame_rate=24,
        resolution_width=1920,
        resolution_height=1080,
        default_transition="crossfade",
        default_transition_duration_seconds=0.5,
        metadata=_copy_metadata(request.metadata),
    )


def _convert_story_plan(
    planner_story_plan: Any,
) -> Any:
    """Convert a planner ``StoryPlan`` to a timeline generator ``StoryPlan``.

    Bridges the type gap between ``docshort.planner.models.StoryPlan``
    and ``docshort.timeline_generator.planning_models.StoryPlan``.

    This is a pure data transformation with no side effects.

    Args:
        planner_story_plan: A ``StoryPlan`` from the ScenePlanner.

    Returns:
        A ``StoryPlan`` compatible with the TimelineGenerator.

    """
    from docshort.timeline_generator.planning_models import (
        StoryPlan as TGStoryPlan,
    )

    scenes = [_convert_scene_plan(s) for s in planner_story_plan.scenes]

    return TGStoryPlan(
        scenes=scenes,
        title=planner_story_plan.title or "",
        target_duration_seconds=planner_story_plan.target_duration_seconds,
        metadata=_copy_metadata(planner_story_plan.metadata),
    )


def _convert_scene_plan(
    planner_scene: Any,
) -> Any:
    """Convert a planner ``ScenePlan`` to a timeline generator ``ScenePlan``.

    Args:
        planner_scene: A ``ScenePlan`` from the ScenePlanner.

    Returns:
        A ``ScenePlan`` compatible with the TimelineGenerator.

    """
    from docshort.timeline_generator.planning_models import (
        ScenePlan as TGScenePlan,
    )

    return TGScenePlan(
        id=planner_scene.id,
        name=planner_scene.name or "",
        shot_plans=[_convert_shot_plan(s) for s in planner_scene.shot_plans],
        narration=_convert_narration_plan(planner_scene.narration)
        if planner_scene.narration is not None
        else None,
        subtitle_plans=[_convert_subtitle_plan(s) for s in planner_scene.subtitle_plans],
        transition_in=_convert_transition_plan(planner_scene.transition_in)
        if planner_scene.transition_in is not None
        else None,
        transition_out=_convert_transition_plan(planner_scene.transition_out)
        if planner_scene.transition_out is not None
        else None,
        timing_target_seconds=planner_scene.timing_target_seconds,
        metadata=_copy_metadata(planner_scene.metadata),
    )


def _convert_shot_plan(planner_shot: Any) -> Any:
    """Convert a planner ``ShotPlan`` to a timeline generator ``ShotPlan``.

    Maps:
        - ``camera.motion_preset`` → ``camera_motion_preset``
        - ``effects`` (EffectPlan list) → ``effects`` (str list)
        - ``asset_hint`` / ``asset_type`` → ``asset`` (AssetReference
          or ``None``)

    Args:
        planner_shot: A ``ShotPlan`` from the ScenePlanner.

    Returns:
        A ``ShotPlan`` compatible with the TimelineGenerator.

    """
    from docshort.timeline_generator.planning_models import (
        ShotPlan as TGShotPlan,
    )

    # Extract camera motion preset string
    camera_motion: str | None = None
    if planner_shot.camera is not None:
        camera_motion = planner_shot.camera.motion_preset

    # Extract effect type strings
    effect_types: list[str] = [e.effect_type for e in planner_shot.effects]

    # Build asset reference from hints (placeholder)
    asset_ref = None
    if planner_shot.asset_hint is not None and planner_shot.asset_type is not None:
        from docshort.timeline_generator.planning_models import (
            AssetReference,
        )

        asset_ref = AssetReference(
            asset_id=planner_shot.asset_hint,
            asset_type=planner_shot.asset_type,
        )

    return TGShotPlan(
        id=planner_shot.id,
        duration_seconds=planner_shot.duration_seconds,
        asset=asset_ref,
        effects=effect_types,
        camera_motion_preset=camera_motion,
        transform_overrides=None,
        metadata=_copy_metadata(planner_shot.metadata),
    )


def _convert_narration_plan(planner_narration: Any) -> Any:
    """Convert a planner ``NarrationPlan`` to a timeline generator ``NarrationPlan``.

    Creates a placeholder ``AssetReference`` for the narration audio
    since the asset is not yet resolved at this pipeline stage.

    Args:
        planner_narration: A ``NarrationPlan`` from the ScenePlanner.

    Returns:
        A ``NarrationPlan`` compatible with the TimelineGenerator.

    """
    # Build placeholder asset reference — deterministic id derived
    # from the narration text (shared with the workflow narration stage).
    from docshort.script_generator.models import narration_asset_id
    from docshort.timeline_generator.planning_models import (
        AssetReference,
    )
    from docshort.timeline_generator.planning_models import (
        NarrationPlan as TGNarrationPlan,
    )
    from docshort.timeline_generator.planning_models import (
        WordTiming as TGWordTiming,
    )

    asset = AssetReference(
        asset_id=narration_asset_id(planner_narration.text),
        asset_type="audio",
    )

    # Convert word timings if present
    word_timings: list[Any] = []
    if hasattr(planner_narration, "word_timings") and planner_narration.word_timings:
        for wt in planner_narration.word_timings:
            word_timings.append(
                TGWordTiming(
                    word=wt.word,
                    start_seconds=wt.start_seconds,
                    end_seconds=wt.end_seconds,
                )
            )

    return TGNarrationPlan(
        text=planner_narration.text,
        asset=asset,
        word_timings=word_timings,
        voice_id=getattr(planner_narration, "voice_id", None),
        volume=getattr(planner_narration, "volume", 1.0),
        metadata=_copy_metadata(getattr(planner_narration, "metadata", None)),
    )


def _convert_subtitle_plan(planner_subtitle: Any) -> Any:
    """Convert a planner ``SubtitlePlan`` to a timeline generator ``SubtitlePlan``.

    Args:
        planner_subtitle: A ``SubtitlePlan`` from the ScenePlanner.

    Returns:
        A ``SubtitlePlan`` compatible with the TimelineGenerator.

    """
    from docshort.timeline_generator.planning_models import (
        SubtitlePlan as TGSubtitlePlan,
    )
    from docshort.timeline_generator.planning_models import (
        WordTiming as TGWordTiming,
    )

    word_timings: list[Any] = []
    if hasattr(planner_subtitle, "word_timings") and planner_subtitle.word_timings:
        for wt in planner_subtitle.word_timings:
            word_timings.append(
                TGWordTiming(
                    word=wt.word,
                    start_seconds=wt.start_seconds,
                    end_seconds=wt.end_seconds,
                )
            )

    return TGSubtitlePlan(
        id=planner_subtitle.id,
        text=planner_subtitle.text,
        start_seconds=planner_subtitle.start_seconds,
        end_seconds=planner_subtitle.end_seconds,
        style=getattr(planner_subtitle, "style", "default"),
        word_timings=word_timings,
        playback_behavior=getattr(planner_subtitle, "playback_behavior", "pop-on"),
        metadata=_copy_metadata(getattr(planner_subtitle, "metadata", None)),
    )


def _convert_transition_plan(planner_transition: Any) -> Any:
    """Convert a planner ``TransitionPlan`` to a timeline generator ``TransitionPlan``.

    Args:
        planner_transition: A ``TransitionPlan`` from the ScenePlanner.

    Returns:
        A ``TransitionPlan`` compatible with the TimelineGenerator.

    """
    from docshort.timeline_generator.planning_models import (
        TransitionPlan as TGTransitionPlan,
    )

    return TGTransitionPlan(
        transition_type=planner_transition.transition_type,
        duration_seconds=planner_transition.duration_seconds,
        direction=getattr(planner_transition, "direction", "in-out"),
        parameters=_copy_metadata(getattr(planner_transition, "parameters", None)),
    )


# ---------------------------------------------------------------------------
# Internal helpers — result builders
# ---------------------------------------------------------------------------


def _build_cancelled_result(
    *,
    request: DirectorRequest,
    pipeline_start: float,
    stages_completed: list[DirectorStage],
    summaries: list[ExecutionSummary],
    script_result: Any = None,
    scene_result: Any = None,
) -> DirectorResult:
    """Build a ``DirectorResult`` with ``CANCELLED`` status.

    Args:
        request: The original director request.
        pipeline_start: ``time.perf_counter()`` at pipeline start.
        stages_completed: Stages completed before cancellation.
        summaries: Stage summaries collected before cancellation.
        script_result: Script result if completed, else ``None``.
        scene_result: Scene result if completed, else ``None``.

    Returns:
        A ``DirectorResult`` with status ``CANCELLED``.

    """
    total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0

    return DirectorResult(
        request=request,
        status=DirectorStatus.CANCELLED,
        total_time_ms=total_ms,
        script_result=script_result,
        scene_result=scene_result,
        stages_completed=tuple(stages_completed),
        stage_summaries=tuple(summaries),
    )


def _build_failed_result(
    *,
    request: DirectorRequest,
    pipeline_start: float,
    stages_completed: list[DirectorStage],
    summaries: list[ExecutionSummary],
    script_result: Any = None,
    scene_result: Any = None,
) -> DirectorResult:
    """Build a ``DirectorResult`` with ``FAILED`` status.

    Args:
        request: The original director request.
        pipeline_start: ``time.perf_counter()`` at pipeline start.
        stages_completed: Stages completed before failure.
        summaries: Stage summaries collected before failure.
        script_result: Script result if completed, else ``None``.
        scene_result: Scene result if completed, else ``None``.

    Returns:
        A ``DirectorResult`` with status ``FAILED``.

    """
    total_ms: float = (time.perf_counter() - pipeline_start) * 1000.0

    return DirectorResult(
        request=request,
        status=DirectorStatus.FAILED,
        total_time_ms=total_ms,
        script_result=script_result,
        scene_result=scene_result,
        stages_completed=tuple(stages_completed),
        stage_summaries=tuple(summaries),
    )
