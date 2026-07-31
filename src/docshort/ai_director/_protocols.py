"""Protocol definitions for AIDirector dependencies.

Defines the structural interfaces that the ``AIDirector`` requires from
its downstream modules (ScriptGenerator, ScenePlanner, TimelineGenerator).

Concrete implementations satisfy these protocols implicitly -- no
explicit inheritance is required.

See Also:
    - ``ScriptGenerator`` in ``docshort.script_generator.script_generator``
    - ``ScenePlanner`` in ``docshort.planner.scene_planner``
    - ``TimelineGenerator`` in ``docshort.timeline_generator.generator``

"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from docshort.planner.models import (
        ScenePlanRequest,
        StoryPlanningResult,
    )
    from docshort.script_generator.models import (
        ScriptGenerationRequest,
        ScriptGenerationResult,
    )
    from docshort.timeline_generator.output_models import (
        GenerationResult,
    )
    from docshort.timeline_generator.planning_models import (
        ProjectPlan,
        StoryPlan,
    )


class ScriptGeneratorProtocol(Protocol):
    """Structural interface for the ScriptGenerator dependency.

    Required method:
        ``generate(request: ScriptGenerationRequest) -> ScriptGenerationResult``
    """

    def generate(
        self,
        request: ScriptGenerationRequest,
    ) -> ScriptGenerationResult:
        """Generate a script from the given request.

        Args:
            request: The script generation request.

        Returns:
            A ``ScriptGenerationResult`` containing the generated script.

        """
        ...


class ScenePlannerProtocol(Protocol):
    """Structural interface for the ScenePlanner dependency.

    Required method:
        ``plan(request: ScenePlanRequest) -> StoryPlanningResult``
    """

    def plan(
        self,
        request: ScenePlanRequest,
    ) -> StoryPlanningResult:
        """Plan scenes from a request.

        Args:
            request: The scene plan request containing script data.

        Returns:
            A ``StoryPlanningResult`` containing the planned story.

        """
        ...


class TimelineGeneratorProtocol(Protocol):
    """Structural interface for the TimelineGenerator dependency.

    Required method:
        ``generate(project_plan, story_plan) -> GenerationResult``
    """

    def generate(
        self,
        project_plan: ProjectPlan,
        story_plan: StoryPlan,
    ) -> GenerationResult:
        """Generate a complete Timeline from structured planning data.

        Args:
            project_plan: Project-wide planning information.
            story_plan: Complete story structure.

        Returns:
            A ``GenerationResult`` containing the generated timeline.

        """
        ...
