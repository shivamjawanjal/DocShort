"""AI Director -- orchestration layer for the DocShort platform.

The AI Director coordinates existing modules into a single end-to-end
pipeline.  It NEVER performs AI generation, prompt building, response
parsing, rendering, or caching itself.

Architecture::

    DirectorRequest
      |
      v
    ScriptGenerator
      |
      v
    ScenePlanner
      |
      v
    TimelineGenerator
      |
      v
    DirectorResult

Module Layout::

    ai_director/
    ├── __init__.py        # Module exports, __all__
    ├── exceptions.py      # Exception hierarchy
    ├── models.py          # Public data models
    └── director.py        # AIDirector orchestration class

Responsibilities:

    AIDirector owns ONLY:
    - Request orchestration
    - Execution ordering
    - Dependency coordination
    - Pipeline composition
    - Result aggregation
    - Progress reporting (future milestone)
    - Cancellation propagation (future milestone)

    AIDirector NEVER owns:
    - Prompt construction  (ScriptGenerator / ScenePlanner)
    - Provider communication (LLMProvider implementations)
    - Response parsing     (ResponseParser / SceneResponseParser)
    - Timeline rendering   (Renderer)
    - Caching logic        (Cache)
    - Asset management     (AssetManager)

Public API:

    - ``AIDirector``              -- orchestration class
    - ``DirectorRequest``         -- input request model
    - ``DirectorResult``          -- output result model
    - ``DirectorStage``           -- pipeline stage enum
    - ``DirectorStatus``          -- pipeline status enum
    - ``ExecutionSummary``        -- per-stage summary model
    - ``ProgressUpdate``          -- progress reporting model
    - ``validate_director_request()`` -- request validation entry point

    - ``AIDirectorError``             -- base exception
    - ``AIDirectorValidationError``   -- validation failure
    - ``AIDirectorExecutionError``    -- pipeline execution failure
    - ``AIDirectorInternalError``     -- unexpected internal failure
"""

from __future__ import annotations

from docshort.ai_director.director import (
    AIDirector,
    validate_director_request,
)
from docshort.ai_director.exceptions import (
    AIDirectorError,
    AIDirectorExecutionError,
    AIDirectorInternalError,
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

__all__: list[str] = [
    "AIDirector",
    "AIDirectorError",
    "AIDirectorExecutionError",
    "AIDirectorInternalError",
    "AIDirectorValidationError",
    "DirectorRequest",
    "DirectorResult",
    "DirectorStage",
    "DirectorStatus",
    "ExecutionSummary",
    "ProgressUpdate",
    "validate_director_request",
]
