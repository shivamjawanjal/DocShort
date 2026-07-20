"""Workflow Engine -- highest orchestration layer for the DocShort platform.

The Workflow Engine coordinates complete production workflows.  It is
the top-level entry point for executing a full video generation
pipeline.

Architecture::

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

Checkpoint & Resume::

    execute() creates checkpoints after each stage.
    resume(checkpoint) continues from the next incomplete stage.
    Never re-runs completed stages.
    Progress continues from checkpoint, never restarts.

Module Layout::

    workflow/
    ├── __init__.py        # Module exports, __all__
    ├── exceptions.py      # Exception hierarchy
    ├── models.py          # Public data models
    └── engine.py          # WorkflowEngine orchestration class

Responsibilities:

    Workflow Engine owns ONLY:
    - Workflow orchestration
    - Workflow state management
    - Workflow lifecycle control
    - Checkpoint creation and restoration
    - Resume orchestration
    - Cancellation propagation
    - Execution progress reporting
    - Workflow metadata management

    Workflow Engine NEVER owns:
    - AI orchestration          (AI Director)
    - Prompt construction       (ScriptGenerator / ScenePlanner)
    - Response parsing          (ResponseParser / SceneResponseParser)
    - Timeline generation       (TimelineGenerator)
    - Rendering                 (Renderer)
    - Caching logic             (Cache)
    - Asset management          (AssetManager)

Public API:

    - ``WorkflowEngine``             -- orchestration class
    - ``WorkflowRequest``            -- input request model
    - ``WorkflowResult``             -- output result model
    - ``WorkflowStage``              -- pipeline stage enum
    - ``WorkflowStatus``             -- pipeline status enum
    - ``WorkflowStageSummary``       -- per-stage summary model
    - ``WorkflowProgress``           -- progress reporting model
    - ``WorkflowCheckpoint``         -- checkpoint data model
    - ``WorkflowSummary``            -- lightweight status view
    - ``validate_workflow_request()`` -- request validation entry point

    - ``WorkflowError``               -- base exception
    - ``WorkflowValidationError``     -- validation failure
    - ``WorkflowExecutionError``      -- pipeline execution failure
    - ``WorkflowInternalError``       -- unexpected internal failure
"""

from __future__ import annotations

from docshort.workflow.engine import (
    WorkflowEngine,
    validate_workflow_request,
)
from docshort.workflow.exceptions import (
    WorkflowError,
    WorkflowExecutionError,
    WorkflowInternalError,
    WorkflowValidationError,
)
from docshort.workflow.models import (
    WorkflowCheckpoint,
    WorkflowProgress,
    WorkflowRequest,
    WorkflowResult,
    WorkflowStage,
    WorkflowStageSummary,
    WorkflowStatus,
    WorkflowSummary,
)

__all__: list[str] = [
    "WorkflowCheckpoint",
    "WorkflowEngine",
    "WorkflowError",
    "WorkflowExecutionError",
    "WorkflowInternalError",
    "WorkflowProgress",
    "WorkflowRequest",
    "WorkflowResult",
    "WorkflowStage",
    "WorkflowStageSummary",
    "WorkflowStatus",
    "WorkflowSummary",
    "WorkflowValidationError",
    "validate_workflow_request",
]
