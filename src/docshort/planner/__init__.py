"""Scene Planner -- divide scripts into scenes with visual planning.

The Scene Planner transforms a Script (from the Script Generator)
into a StoryPlan (for the Timeline Generator) by dividing the
script into scenes with precise timing, visual assignments, camera
motion, effects, and narrative flow.

Architecture:

    Scene Planner is Module #7 in Layer 3 (Intelligence).
    It sits between the Script Generator (upstream) and the
    Timeline Generator (downstream), providing the single supported
    mechanism for planning scenes from script content.

    Scene Planner owns: Script -> StoryPlan.
    Timeline Generator owns: StoryPlan -> Timeline.
    No overlap.

Module Layout::

    planner/
    ├── __init__.py          # Module exports, __all__
    ├── models.py            # All planning data models
    ├── exceptions.py        # Exception hierarchy
    ├── validator.py         # Request and output validation
    ├── scene_planner.py     # ScenePlanner orchestration (Milestone 4)
    ├── prompt_builder.py    # Deterministic prompt construction (Milestone 3A)
    ├── response_parser.py   # LLM response parsing (Milestone 3A)
    ├── llm_provider.py      # LLMProvider protocol (Milestone 3B)
    └── providers/           # Concrete LLM provider implementations (Milestone 3B)
        ├── __init__.py
        ├── base.py          # Shared provider utilities
        ├── ollama_provider.py
        ├── openai_provider.py
        └── gemini_provider.py

Milestone 4 Public API:

    - ScenePlanner (orchestration: validate → prompt → LLM → parse → validate)
    - StoryPlanningResult (result model wrapping StoryPlan with metadata)

Pipeline::

    ScenePlanRequest
      |
      v
    validate_scene_plan_request()
      |
      v
    ScenePromptBuilder.build()
      |
      v
    LLMProvider.generate()
      |
      v
    SceneResponseParser.parse()
      |
      v
    validate_story_plan()
      |
      v
    StoryPlanningResult
"""

from __future__ import annotations

from docshort.planner.exceptions import (
    ScenePlannerError,
    ScenePlannerInternalError,
    ScenePlannerPlanningError,
    ScenePlannerProviderError,
    ScenePlannerValidationError,
)
from docshort.planner.llm_provider import LLMProvider
from docshort.planner.models import (
    VALID_ASSET_TYPES,
    VALID_CAMERA_MOTIONS,
    VALID_EASING_FUNCTIONS,
    VALID_EFFECT_TYPES,
    VALID_SUBTITLE_PLAYBACK_BEHAVIORS,
    VALID_TRANSITION_TYPES,
    CameraPlan,
    EffectPlan,
    NarrationPlan,
    ScenePlan,
    ScenePlanRequest,
    ShotPlan,
    StoryPlan,
    StoryPlanningResult,
    SubtitlePlan,
    TransitionPlan,
    WordTiming,
)
from docshort.planner.prompt_builder import ScenePromptBuilder
from docshort.planner.response_parser import SceneResponseParser
from docshort.planner.scene_planner import (
    ScenePlanner,
    ScenePlanningProvider,
)
from docshort.planner.validator import (
    validate_scene_plan_request,
    validate_story_plan,
)

__all__: list[str] = [
    "VALID_ASSET_TYPES",
    "VALID_CAMERA_MOTIONS",
    "VALID_EASING_FUNCTIONS",
    "VALID_EFFECT_TYPES",
    "VALID_SUBTITLE_PLAYBACK_BEHAVIORS",
    "VALID_TRANSITION_TYPES",
    "CameraPlan",
    "EffectPlan",
    "LLMProvider",
    "NarrationPlan",
    "ScenePlan",
    "ScenePlanRequest",
    "ScenePlanner",
    "ScenePlannerError",
    "ScenePlannerInternalError",
    "ScenePlannerPlanningError",
    "ScenePlannerProviderError",
    "ScenePlannerValidationError",
    "ScenePlanningProvider",
    "ScenePromptBuilder",
    "SceneResponseParser",
    "ShotPlan",
    "StoryPlan",
    "StoryPlanningResult",
    "SubtitlePlan",
    "TransitionPlan",
    "WordTiming",
    "validate_scene_plan_request",
    "validate_story_plan",
]
