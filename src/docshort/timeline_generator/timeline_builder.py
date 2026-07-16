"""Timeline Builder — orchestrates the assembly pipeline into a Timeline.

This module implements the ``TimelineBuilder`` component defined in
TASK-013 §18.7 and TASK-013B Milestone 8.

The builder is the **sole orchestrator** of the Timeline Generator
assembly pipeline.  It delegates every major operation to the
appropriate component and assembles the resulting ``Scene`` objects
into a complete Timeline Engine ``Timeline``.

Pipeline order::

    SceneAssembler    → Scene (bare shell)
    TrackAllocator    → Scene (tracks allocated)
    SegmentFactory    → Scene (segments populated)
    TimingCalculator  → Scene (timing assigned)
    TransitionPlanner → Scene (transitions applied)

After all scenes are assembled the builder:

    1. Creates a ``Timeline`` and adds each scene in order.
    2. Validates the ``Timeline`` via ``ValidationAdapter``.
    3. Produces a ``GenerationReport`` via ``GenerationReporter``.
    4. Returns the ``(Timeline, GenerationReport)`` tuple.

Responsibilities:

    - Iterate ``StoryPlan.scenes`` in deterministic order.
    - Delegate each pipeline stage to its component.
    - Create the ``Timeline`` using Timeline Engine public APIs.
    - Validate the ``Timeline`` via ``ValidationAdapter``.
    - Generate a ``GenerationReport`` via ``GenerationReporter``.

Invariants:

    - ``TimelineBuilder`` is stateless — all state is passed via
      method parameters.
    - Every ``Scene`` returned by a pipeline stage is a **new**
      instance; inputs are never mutated.
    - The ``Timeline`` is fully assembled and validated before
      the report is produced.
    - Identical inputs always produce identical outputs.

Architecture rule: ``TimelineBuilder`` imports **only** from other
Timeline Generator components and the Timeline Engine public API.
It must NEVER import from private/internal modules of either.

Public API:

    - ``TimelineBuilder.build(project_plan, story_plan)``
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from docshort.timeline.models import Timeline
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
    TimelineGeneratorValidationError,
)
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.scene_assembler import SceneAssembler
from docshort.timeline_generator.segment_factory import SegmentFactory
from docshort.timeline_generator.timing_calculator import TimingCalculator
from docshort.timeline_generator.track_allocator import TrackAllocator
from docshort.timeline_generator.transition_planner import (
    TransitionPlanner,
)
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)

if TYPE_CHECKING:
    from docshort.timeline_generator.output_models import (
        GenerationReport,
    )
    from docshort.timeline_generator.planning_models import (
        ProjectPlan,
        StoryPlan,
    )

__all__: list[str] = [
    "TimelineBuilder",
]

# Stage name used in exception metadata.
_STAGE = "timeline_builder"


class TimelineBuilder:
    """Orchestrates the Timeline Generator assembly pipeline.

    The builder is a stateless, deterministic component that delegates
    every major operation to the appropriate pipeline stage and
    assembles the resulting ``Scene`` objects into a complete
    Timeline Engine ``Timeline``.

    Usage::

        timeline, report = TimelineBuilder.build(
            project_plan=project_plan,
            story_plan=story_plan,
        )

    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def build(
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> tuple[Timeline, GenerationReport]:
        """Build a complete Timeline from planning data.

        Iterates ``story_plan.scenes`` in deterministic order and
        delegates each pipeline stage to its component.  After all
        scenes are assembled the ``Timeline`` is validated and a
        ``GenerationReport`` is produced.

        Args:
            project_plan: Project-wide configuration.  Must not be
                          ``None``.
            story_plan:   Complete story structure.  Must not be
                          ``None`` and must contain at least one scene.

        Returns:
            A ``(Timeline, GenerationReport)`` tuple.  The ``Timeline``
            is fully assembled and validated.  The ``GenerationReport``
            summarises the generation run.

        Raises:
            TimelineGeneratorPlanningError: If *project_plan* or
                *story_plan* is ``None``, has an invalid type, or
                contains no scenes.
            TimelineGeneratorValidationError: If the generated
                ``Timeline`` fails Timeline Engine structural
                validation.
            TimelineGeneratorInternalError: If an unexpected error
                occurs during assembly.

        """
        # -- Input validation (fail-fast) ------------------------------------
        _validate_inputs(project_plan, story_plan)

        frame_rate = project_plan.frame_rate
        validation_adapter = ValidationAdapter()

        # -- Assemble each scene through the pipeline -----------------------
        assembled_scenes = _assemble_all_scenes(
            story_plan=story_plan,
            frame_rate=frame_rate,
        )

        # -- Build the Timeline ---------------------------------------------
        timeline = _build_timeline(
            scenes=assembled_scenes,
            project_plan=project_plan,
        )

        # -- Validate the Timeline via ValidationAdapter --------------------
        validation_result = validation_adapter.validate(timeline)

        # -- Check validation result ----------------------------------------
        if not validation_result.valid:
            error_messages = [
                f"{issue.rule}: {issue.message}"
                for issue in validation_result.errors
            ]
            raise TimelineGeneratorValidationError(
                message=(
                    "Timeline Engine structural validation failed "
                    f"with {len(error_messages)} error(s)"
                ),
                stage=_STAGE,
                validation_errors=error_messages,
            )

        # -- Generate the report --------------------------------------------
        report = GenerationReporter.create_report(
            project_plan=project_plan,
            timeline=timeline,
            validation_result=validation_result,
        )

        return timeline, report


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _validate_inputs(
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
) -> None:
    """Validate required parameters.  Raises on ``None`` or wrong type."""
    # Lazy imports to avoid circular dependency at module level.
    from docshort.timeline_generator.planning_models import (
        ProjectPlan as _ProjectPlan,
    )
    from docshort.timeline_generator.planning_models import (
        StoryPlan as _StoryPlan,
    )

    if project_plan is None or not isinstance(project_plan, _ProjectPlan):
        raise TimelineGeneratorPlanningError(
            "project_plan must be a non-None ProjectPlan instance",
            stage=_STAGE,
            path="timeline_builder.build",
        )

    if story_plan is None or not isinstance(story_plan, _StoryPlan):
        raise TimelineGeneratorPlanningError(
            "story_plan must be a non-None StoryPlan instance",
            stage=_STAGE,
            path="timeline_builder.build",
        )

    if not story_plan.scenes:
        raise TimelineGeneratorPlanningError(
            "story_plan.scenes must contain at least one ScenePlan",
            stage=_STAGE,
            path="timeline_builder.build",
        )


def _assemble_all_scenes(
    *,
    story_plan: StoryPlan,
    frame_rate: int,
) -> list[object]:
    """Assemble all scenes through the pipeline.

    Iterates ``story_plan.scenes`` in deterministic order and runs
    each ``ScenePlan`` through the full pipeline:

        SceneAssembler → TrackAllocator → SegmentFactory →
        TimingCalculator → TransitionPlanner

    Args:
        story_plan: The story plan containing scene plans.
        frame_rate: Ticks per second for RationalTime.

    Returns:
        An ordered list of assembled ``Scene`` objects.

    Raises:
        TimelineGeneratorPlanningError: If a pipeline stage receives
            invalid input.
        TimelineGeneratorInternalError: If an unexpected error occurs
            during assembly.

    """
    assembled: list[object] = []

    for scene_plan in story_plan.scenes:
        scene = _assemble_single_scene(
            scene_plan=scene_plan,
            frame_rate=frame_rate,
        )
        assembled.append(scene)

    return assembled


def _assemble_single_scene(
    *,
    scene_plan: object,
    frame_rate: int,
) -> object:
    """Assemble a single scene through the full pipeline.

    Runs the five pipeline stages sequentially:

        1. ``SceneAssembler.assemble()``
        2. ``TrackAllocator.allocate()``
        3. ``SegmentFactory.populate()``
        4. ``TimingCalculator.calculate()``
        5. ``TransitionPlanner.apply()``

    Each stage receives the output of the previous stage.

    Args:
        scene_plan: The ``ScenePlan`` to assemble.
        frame_rate: Ticks per second for RationalTime.

    Returns:
        A fully assembled ``Scene`` object.

    Raises:
        TimelineGeneratorPlanningError: If a pipeline stage receives
            invalid input.
        TimelineGeneratorInternalError: If an unexpected error occurs
            during assembly.

    """
    try:
        # Stage 1: SceneAssembler — create bare Scene shell
        scene = SceneAssembler.assemble(scene_plan)  # type: ignore[arg-type]

        # Stage 2: TrackAllocator — allocate tracks
        scene = TrackAllocator.allocate(scene, scene_plan)  # type: ignore[arg-type]

        # Stage 3: SegmentFactory — populate segments
        scene = SegmentFactory.populate(scene, scene_plan)  # type: ignore[arg-type]

        # Stage 4: TimingCalculator — assign timing
        scene = TimingCalculator.calculate(scene, frame_rate)

        # Stage 5: TransitionPlanner — apply transitions
        scene = TransitionPlanner.apply(scene, scene_plan)  # type: ignore[arg-type]

    except (
        TimelineGeneratorPlanningError,
        TimelineGeneratorValidationError,
        TimelineGeneratorInternalError,
    ):
        # Re-raise Timeline Generator exceptions as-is.
        raise
    except Exception as exc:
        raise TimelineGeneratorInternalError(
            f"Unexpected error assembling scene "
            f"'{getattr(scene_plan, 'id', '?')}': {exc}",
            stage=_STAGE,
        ) from exc

    return scene


def _build_timeline(
    *,
    scenes: list[object],
    project_plan: ProjectPlan,
) -> Timeline:
    """Create a Timeline and add all assembled scenes.

    Creates a new ``Timeline`` using Timeline Engine public APIs and
    adds each assembled ``Scene`` in deterministic order.

    Args:
        scenes:        Ordered list of assembled ``Scene`` objects.
        project_plan:  The project plan (for metadata).

    Returns:
        A fully populated ``Timeline``.

    Raises:
        TimelineGeneratorInternalError: If Timeline construction or
            scene addition fails.

    """
    try:
        timeline = Timeline(
            timeline_version="1.0.0",
            metadata=_build_timeline_metadata(project_plan),
        )
    except Exception as exc:
        raise TimelineGeneratorInternalError(
            f"Failed to create Timeline: {exc}",
            stage=_STAGE,
        ) from exc

    for scene in scenes:
        try:
            timeline.add_scene(scene)  # type: ignore[arg-type]
        except Exception as exc:
            raise TimelineGeneratorInternalError(
                f"Failed to add scene '{getattr(scene, 'id', '?')}' "
                f"to Timeline: {exc}",
                stage=_STAGE,
            ) from exc

    return timeline


def _build_timeline_metadata(
    project_plan: ProjectPlan,
) -> dict[str, object]:
    """Build deterministic metadata dict for the Timeline.

    Contains only specification-defined keys.

    Args:
        project_plan: The project plan to extract metadata from.

    Returns:
        A metadata dict suitable for ``Timeline.metadata``.

    """
    metadata: dict[str, object] = {
        "frame_rate": project_plan.frame_rate,
        "resolution_width": project_plan.resolution_width,
        "resolution_height": project_plan.resolution_height,
        "generator": "timeline_builder",
    }
    if project_plan.metadata:
        metadata["project_metadata"] = dict(project_plan.metadata)
    return metadata
