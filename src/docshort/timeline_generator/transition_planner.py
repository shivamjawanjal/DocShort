"""Transition Planner — converts TransitionPlan to Timeline Engine Transitions.

The Transition Planner operates **after** :class:`TimingCalculator`.  All
segments already have valid ``RationalTime`` ranges.  The planner
creates ``Transition`` objects and attaches them to the appropriate
``Scene`` according to the Timeline Engine public API.

The planner NEVER:

* changes timing
* recalculates durations
* creates segments
* performs rendering logic

Architecture:
    The Transition Planner is an internal component of the Timeline
    Generator (Module #9).  It is called by the Timeline Builder
    during assembly orchestration.

Public API:
    ``TransitionPlanner.apply(scene, scene_plan) -> Scene``
"""

from __future__ import annotations

import copy
from typing import Any

from docshort.timeline.models import (
    RationalTime,
    Scene,
    Transition,
    generate_id,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import (
    ScenePlan,
    TransitionPlan,
)

# Internal stage identifier for exceptions.
_STAGE: str = "transition_planning"


# ======================================================================
# Public API
# ======================================================================


class TransitionPlanner:
    """Constructs Timeline Engine ``Transition`` objects from TransitionPlan data.

    The planner is **stateless** — all state is passed via method
    parameters.  Every call returns a new :class:`Scene`; the input
    is never mutated.

    Example::

        result = TransitionPlanner.apply(scene, scene_plan)
        # result has transitions attached; scene is unchanged.

    """

    @staticmethod
    def apply(
        scene: Scene,
        scene_plan: ScenePlan,
    ) -> Scene:
        """Apply transitions from a *scene_plan* to a *scene*.

        Inspects ``scene_plan.transition_in`` and
        ``scene_plan.transition_out``.  For each non-``None``
        :class:`TransitionPlan`, creates a Timeline Engine
        :class:`Transition` object and attaches it to a **copy** of
        the input scene.

        If neither transition field is set the returned scene is an
        unmodified deep copy of the input.

        Args:
            scene:      A populated Scene (output of TimingCalculator).
            scene_plan: The corresponding ScenePlan with transition data.

        Returns:
            A **new** Scene with transitions attached.

        Raises:
            TimelineGeneratorPlanningError: If *scene* or *scene_plan*
                is ``None``, has the wrong type, or contains data that
                cannot be converted to a valid Transition.

        """
        _validate_inputs(scene, scene_plan)

        # Deep-copy the scene to guarantee immutability of the input.
        result: Scene = copy.deepcopy(scene)

        # Determine frame_rate from existing segment timing.
        frame_rate: int = _extract_frame_rate(result)

        transitions: list[Transition] = []

        # --- transition_in ------------------------------------------------
        if scene_plan.transition_in is not None:
            t_in: Transition = _create_transition(
                scene_plan.transition_in,
                frame_rate,
                path=f"{scene_plan.id}/transition_in",
            )
            transitions.append(t_in)

        # --- transition_out -----------------------------------------------
        if scene_plan.transition_out is not None:
            t_out: Transition = _create_transition(
                scene_plan.transition_out,
                frame_rate,
                path=f"{scene_plan.id}/transition_out",
            )
            transitions.append(t_out)

        # Attach to the copied scene.
        if transitions:
            result.transitions = transitions
        else:
            result.transitions = None

        return result


# ======================================================================
# Internal helpers — input validation
# ======================================================================


def _validate_inputs(scene: Any, scene_plan: Any) -> None:
    """Validate that inputs are non-None and of the expected types.

    Raises:
        TimelineGeneratorPlanningError: On invalid inputs.

    """
    if scene is None:
        msg = "Scene must not be None."
        raise TimelineGeneratorPlanningError(
            message=msg,
            stage=_STAGE,
            path="scene",
        )
    if scene_plan is None:
        msg = "ScenePlan must not be None."
        raise TimelineGeneratorPlanningError(
            message=msg,
            stage=_STAGE,
            path="scene_plan",
        )
    if not isinstance(scene, Scene):
        msg = (
            f"Expected Scene, got {type(scene).__name__}."
        )
        raise TimelineGeneratorPlanningError(
            message=msg,
            stage=_STAGE,
            path="scene",
        )
    if not isinstance(scene_plan, ScenePlan):
        msg = (
            f"Expected ScenePlan, got {type(scene_plan).__name__}."
        )
        raise TimelineGeneratorPlanningError(
            message=msg,
            stage=_STAGE,
            path="scene_plan",
        )


# ======================================================================
# Internal helpers — frame rate extraction
# ======================================================================


def _extract_frame_rate(scene: Scene) -> int:
    """Extract the frame rate from the first segment's ``RationalTime``.

    The TransitionPlanner operates after TimingCalculator, so all
    segments should have valid ``timeline_range`` values with the
    correct rate.

    Falls back to 24 fps if no segments exist (defensive default).

    Args:
        scene: The scene to inspect.

    Returns:
        The frame rate (ticks per second).

    """
    for track in scene.tracks:
        for seg in track.segments:
            tr: Any = getattr(seg, "timeline_range", None)
            if tr is not None and hasattr(tr, "start_time"):
                rate: int = tr.start_time.rate
                if rate > 0:
                    return rate
    # Defensive fallback — should not occur in a populated scene.
    return 24


# ======================================================================
# Internal helpers — transition creation
# ======================================================================


def _create_transition(
    plan: TransitionPlan,
    frame_rate: int,
    path: str,
) -> Transition:
    """Create a Timeline Engine ``Transition`` from a ``TransitionPlan``.

    Converts ``duration_seconds`` to ``RationalTime`` using
    *frame_rate*, deep-copies parameters, and generates a unique id.

    Args:
        plan:       The planning transition data.
        frame_rate: Ticks per second for RationalTime conversion.
        path:       Context path for exception reporting.

    Returns:
        A fully-constructed ``Transition``.

    Raises:
        TimelineGeneratorPlanningError: If the TransitionPlan contains
            data that cannot be converted (e.g. the Timeline Engine
            rejects the transition type).

    """
    try:
        # Convert seconds → RationalTime.
        duration_ticks: int = round(plan.duration_seconds * frame_rate)
        duration: RationalTime = RationalTime(
            value=duration_ticks,
            rate=frame_rate,
        )

        # Deep-copy parameters to avoid shared mutable state.
        params: dict[str, Any] | None = (
            copy.deepcopy(plan.parameters) if plan.parameters else None
        )

        return Transition(
            id=generate_id(),
            transition_type=plan.transition_type,
            duration=duration,
            direction=plan.direction,
            parameters=params,
            metadata=None,
        )
    except TimelineGeneratorPlanningError:
        raise
    except Exception as exc:
        msg = (
            f"Failed to create transition from TransitionPlan: {exc}"
        )
        raise TimelineGeneratorPlanningError(
            message=msg,
            stage=_STAGE,
            path=path,
        ) from exc
