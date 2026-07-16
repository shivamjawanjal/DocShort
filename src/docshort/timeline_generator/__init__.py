"""Timeline Generator — deterministic assembly from planning data.

The Timeline Generator transforms structured planning models into
validated Timeline Engine objects. It contains no AI reasoning,
no rendering logic, and no persistence operations.

Architecture:
    Timeline Generator is Module #9 in Layer 3 (Intelligence).
    It sits between planning modules (upstream) and the Timeline
    Engine (downstream), providing the single supported mechanism
    for constructing Timeline objects from planning data.

Module Layout::

    timeline_generator/
    ├── __init__.py              # Module exports, __all__
    ├── planning_models.py       # All planning data models
    ├── output_models.py         # Output models
    ├── validator.py             # Planning validation layer
    ├── scene_assembler.py       # ScenePlan → Scene conversion
    ├── track_allocator.py       # Track allocation for scenes
    ├── segment_factory.py       # Segment population for tracks
    ├── timing_calculator.py     # Timing calculation for segments
    ├── transition_planner.py    # Transition construction
    ├── timeline_builder.py      # Assembly orchestration
    ├── validation_adapter.py    # Validation delegation to TE
    ├── generation_reporter.py   # Report generation
    └── exceptions.py            # Exception hierarchy

Public API (implemented in Milestone 8/11):
    - TimelineGenerator.generate()
    - TimelineGenerator.validate_plan()
    - TimelineGenerator.estimate_duration()
    - TimelineGenerator.preview()
    - TimelineGenerator.generate_report()

Milestone 2 Public API:
    - validate_plan() — planning validation entry point
    - ValidationMode  — validation strictness enum

Milestone 3 Public API:
    - SceneAssembler.assemble() — ScenePlan → Scene conversion

Milestone 4 Public API:
    - TrackAllocator.allocate() — Track allocation for scenes

Milestone 5 Public API:
    - SegmentFactory.populate() — Segment population for tracks

Milestone 6 Public API:
    - TimingCalculator.calculate() — Timing calculation for segments

Milestone 7 Public API:
    - TransitionPlanner.apply() — Transition construction from planning data

Milestone 8 Public API:
    - ValidationAdapter.validate() — Timeline validation delegation to TE

Milestone 9 Public API:
    - GenerationReporter.create_report() — Generation report creation

Milestone 10 Public API:
    - TimelineBuilder.build() — Assembly pipeline orchestration
"""

from __future__ import annotations

from docshort.timeline_generator.exceptions import (
    TimelineGeneratorAssetError,
    TimelineGeneratorConfigurationError,
    TimelineGeneratorError,
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
    TimelineGeneratorValidationError,
)
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.generator import TimelineGenerator
from docshort.timeline_generator.output_models import (
    GenerationReport,
    GenerationResult,
    PlanningIssue,
    PlanningValidationResult,
    ScenePreview,
    TimelinePreview,
)
from docshort.timeline_generator.planning_models import (
    VALID_ASSET_TYPES,
    VALID_FRAME_RATES,
    VALID_SUBTITLE_PLAYBACK_BEHAVIORS,
    VALID_TRANSITION_TYPES,
    AssetReference,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
    WordTiming,
)
from docshort.timeline_generator.scene_assembler import (
    SceneAssembler,
)
from docshort.timeline_generator.segment_factory import (
    SegmentFactory,
)
from docshort.timeline_generator.timeline_builder import TimelineBuilder
from docshort.timeline_generator.timing_calculator import (
    TimingCalculator,
)
from docshort.timeline_generator.track_allocator import (
    TrackAllocator,
)
from docshort.timeline_generator.transition_planner import (
    TransitionPlanner,
)
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)
from docshort.timeline_generator.validator import (
    PlanningSeverity,
    PlanningValidationReport,
    ValidationMode,
    validate_asset_reference,
    validate_narration_plan,
    validate_plan,
    validate_project_plan,
    validate_scene_plan,
    validate_shot_plan,
    validate_story_plan,
    validate_subtitle_plan,
    validate_transition_plan,
)

__all__: list[str] = [
    "VALID_ASSET_TYPES",
    "VALID_FRAME_RATES",
    "VALID_SUBTITLE_PLAYBACK_BEHAVIORS",
    "VALID_TRANSITION_TYPES",
    "AssetReference",
    "GenerationReport",
    "GenerationReporter",
    "GenerationResult",
    "NarrationPlan",
    "PlanningIssue",
    "PlanningSeverity",
    "PlanningValidationReport",
    "PlanningValidationResult",
    "ProjectPlan",
    "SceneAssembler",
    "ScenePlan",
    "ScenePreview",
    "SegmentFactory",
    "ShotPlan",
    "StoryPlan",
    "SubtitlePlan",
    "TimelineBuilder",
    "TimelineGenerator",
    "TimelineGeneratorAssetError",
    "TimelineGeneratorConfigurationError",
    "TimelineGeneratorError",
    "TimelineGeneratorInternalError",
    "TimelineGeneratorPlanningError",
    "TimelineGeneratorValidationError",
    "TimelinePreview",
    "TimingCalculator",
    "TrackAllocator",
    "TransitionPlan",
    "TransitionPlanner",
    "ValidationAdapter",
    "ValidationMode",
    "WordTiming",
    "validate_asset_reference",
    "validate_narration_plan",
    "validate_plan",
    "validate_project_plan",
    "validate_scene_plan",
    "validate_shot_plan",
    "validate_story_plan",
    "validate_subtitle_plan",
    "validate_transition_plan",
]
