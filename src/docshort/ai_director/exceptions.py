"""AI Director exception hierarchy.

All exceptions inherit from ``AIDirectorError``.  The hierarchy
follows the same design pattern established by the Script Generator,
Scene Planner, and Timeline Generator exception modules.

Exception Hierarchy::

    AIDirectorError
    ├── AIDirectorValidationError    # Invalid DirectorRequest
    ├── AIDirectorExecutionError     # Pipeline execution failure
    └── AIDirectorInternalError      # Unexpected internal failure

Exception Rules:

1. All errors are ``AIDirectorError`` subtypes -- catchable by
   ``except AIDirectorError:``.
2. Every exception includes a human-readable ``message`` and an
   optional ``stage`` identifier.
3. ``AIDirectorValidationError`` includes an optional ``path`` to the
   offending request field.
4. ``AIDirectorExecutionError`` wraps the original exception from the
   failing pipeline stage via ``__cause__``.
5. No silent failures -- every error produces an exception.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class AIDirectorError(Exception):
    """Base exception for all AI Director errors.

    Catchable by: ``except AIDirectorError:`` or ``except Exception:``.

    Attributes:
        message: Human-readable error description.
        stage:   Optional pipeline stage where the error occurred
                 (e.g. ``"script_generation"``,
                 ``"scene_planning"``, ``"timeline_generation"``).

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            stage:   Optional pipeline stage identifier.

        """
        self.stage = stage
        super().__init__(message)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class AIDirectorValidationError(AIDirectorError):
    """Invalid DirectorRequest or request parameters.

    Raised when:

        - Required fields are missing or empty.
        - Field values are outside valid ranges.
        - The request fails Director-level validation.

    Attributes:
        message: Human-readable error description.
        stage:   Pipeline stage where the error occurred.
        path:    Optional path to the offending request field.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the validation error.
            stage:   Optional pipeline stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Execution errors
# ---------------------------------------------------------------------------


class AIDirectorExecutionError(AIDirectorError):
    """Pipeline execution failure.

    Raised when:

        - A downstream module (ScriptGenerator, ScenePlanner, or
          TimelineGenerator) raises an exception during pipeline
          execution.
        - A pipeline stage returns unexpected output.
        - A required downstream dependency is unavailable.

    The original exception is preserved via ``__cause__`` for
    debugging.

    Attributes:
        message: Human-readable error description.
        stage:   Pipeline stage where the error occurred.
        path:    Optional path to the offending context.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the execution error.
            stage:   Optional pipeline stage identifier.
            path:    Optional path to the offending context.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Internal errors
# ---------------------------------------------------------------------------


class AIDirectorInternalError(AIDirectorError):
    """Unexpected internal failure.

    Raised when:

        - An internal component raises an unexpected exception.
        - An invariant is violated during orchestration.
        - A component produces unexpected output.

    This exception indicates a bug.  It should be reported.

    Attributes:
        message: Human-readable error description.
        stage:   Pipeline stage where the error occurred.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the internal error.
            stage:   Optional pipeline stage identifier.

        """
        super().__init__(message, stage=stage)
