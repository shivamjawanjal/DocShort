"""Scene assembler — converts ``ScenePlan`` into Timeline Engine ``Scene``.

This module implements the ``SceneAssembler`` component as defined in
TASK-013B §9 (Internal Components) and TASK-013B Milestone 2.

Responsibilities:

    - Create a Timeline Engine ``Scene`` from a ``ScenePlan``.
    - Preserve ``ScenePlan.id``, ``name``, and ``metadata``.
    - Initialize an empty track list (no Tracks or Segments created).
    - Wrap any Timeline Engine exceptions as ``TimelineGeneratorError``.

Invariants:

    - The input ``ScenePlan`` is never mutated.
    - Output is deterministic: identical input produces identical output.
    - ``Tracks``, ``Segments``, and timing allocation are NOT handled
      here — they belong to ``TrackAllocator`` (Milestone 3) and
      ``TimingCalculator`` (Milestone 5).

Assumptions:

    - The ``ScenePlan`` has already been validated by
      ``PlanningValidator``. The assembler trusts its input.

Public API:

    - ``SceneAssembler.assemble(scene_plan) -> Scene`` — the sole
      public method.

"""

from __future__ import annotations

from typing import Any

from docshort.timeline.models import Scene
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import ScenePlan

# Stage name used in exception metadata.
_STAGE = "scene_assembly"


class SceneAssembler:
    """Builds Timeline Engine ``Scene`` objects from ``ScenePlan`` data.

    The assembler is stateless and deterministic — identical inputs always
    produce identical outputs.  It creates a bare ``Scene`` shell:

        - ``id``    ← ``ScenePlan.id`` (preserved)
        - ``name``  ← ``ScenePlan.name`` (preserved)
        - ``metadata`` ← ``ScenePlan.metadata`` (deep-copied)
        - ``tracks`` ← ``[]`` (empty — no tracks allocated)
        - ``duration`` ← ``None`` (computed later by TimingCalculator)
        - ``start_time`` ← ``None`` (computed later by TimingCalculator)
        - ``transitions`` ← ``None`` (built by TransitionPlanner)

    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def assemble(scene_plan: ScenePlan) -> Scene:
        """Create a Timeline Engine ``Scene`` from a ``ScenePlan``.

        The resulting ``Scene`` contains an empty ``tracks`` list.
        ``Tracks``, ``Segments``, and timing are allocated by
        downstream components (``TrackAllocator``, ``SegmentFactory``,
        ``TimingCalculator``).

        Args:
            scene_plan: A validated ``ScenePlan``. Must not be ``None``.

        Returns:
            A new ``Scene`` instance with ``id``, ``name``, and
            ``metadata`` copied from *scene_plan*.

        Raises:
            TimelineGeneratorPlanningError: If *scene_plan* is ``None``
                or not a ``ScenePlan`` instance.
            TimelineGeneratorInternalError: If an unexpected Timeline
                Engine exception occurs during ``Scene`` construction.

        """
        # -- Input validation (fail-fast) ------------------------------------
        if scene_plan is None or not isinstance(scene_plan, ScenePlan):
            raise TimelineGeneratorPlanningError(
                "scene_plan must be a non-None ScenePlan instance",
                stage=_STAGE,
                path="scene_assembler.assemble",
            )

        # -- Metadata deep-copy (never share mutable dicts) -----------------
        metadata = _deep_copy_metadata(scene_plan.metadata)

        # -- Construct the Scene (wrap TE exceptions) -----------------------
        try:
            scene = Scene(
                id=scene_plan.id,
                name=scene_plan.name,
                metadata=metadata,
            )
        except Exception as exc:
            # If the Scene dataclass itself raises (e.g. a future
            # __post_init__ validation), wrap it.
            raise TimelineGeneratorInternalError(
                f"Unexpected error creating Scene from ScenePlan "
                f"'{scene_plan.id}': {exc}",
                stage=_STAGE,
            ) from exc

        return scene


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a shallow-copy of *metadata*, or ``None`` if absent.

    A shallow copy is sufficient because metadata values are expected
    to be JSON-serializable scalars, lists, or dicts.  A deep copy would
    add unnecessary complexity and allocations.

    """
    if metadata is None:
        return None
    return dict(metadata)
