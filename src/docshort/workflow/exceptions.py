"""Workflow Engine exception hierarchy.

All exceptions inherit from ``WorkflowError``.  The hierarchy follows
the same design pattern established by the AI Director, Script
Generator, and Timeline Generator exception modules.

Exception Hierarchy::

    WorkflowError
    ├── WorkflowValidationError    # Invalid WorkflowRequest
    ├── WorkflowExecutionError     # Pipeline execution failure
    └── WorkflowInternalError      # Unexpected internal failure

Exception Rules:

1. All errors are ``WorkflowError`` subtypes -- catchable by
   ``except WorkflowError:``.
2. Every exception includes a human-readable ``message`` and an
   optional ``stage`` identifier.
3. ``WorkflowValidationError`` includes an optional ``path`` to the
   offending request field.
4. ``WorkflowExecutionError`` wraps the original exception from the
   failing pipeline stage via ``__cause__``.
5. No silent failures -- every error produces an exception.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class WorkflowError(Exception):
    """Base exception for all Workflow Engine errors.

    Catchable by: ``except WorkflowError:`` or ``except Exception:``.

    Attributes:
        message: Human-readable error description.
        stage:   Optional workflow stage where the error occurred
                 (e.g. ``"ai_director"``, ``"validation"``).

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            stage:   Optional workflow stage identifier.

        """
        self.stage = stage
        super().__init__(message)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class WorkflowValidationError(WorkflowError):
    """Invalid WorkflowRequest or request parameters.

    Raised when:

        - Required fields are missing or empty.
        - Field values are outside valid ranges.
        - The request fails Workflow-level validation.

    Attributes:
        message: Human-readable error description.
        stage:   Workflow stage where the error occurred.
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
            stage:   Optional workflow stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Execution errors
# ---------------------------------------------------------------------------


class WorkflowExecutionError(WorkflowError):
    """Pipeline execution failure.

    Raised when:

        - A downstream module (AI Director) raises an exception during
          workflow execution.
        - A pipeline stage returns unexpected output.
        - A required downstream dependency is unavailable.

    The original exception is preserved via ``__cause__`` for
    debugging.

    Attributes:
        message: Human-readable error description.
        stage:   Workflow stage where the error occurred.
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
            stage:   Optional workflow stage identifier.
            path:    Optional path to the offending context.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Internal errors
# ---------------------------------------------------------------------------


class WorkflowInternalError(WorkflowError):
    """Unexpected internal failure.

    Raised when:

        - An internal component raises an unexpected exception.
        - An invariant is violated during orchestration.
        - A component produces unexpected output.

    This exception indicates a bug.  It should be reported.

    Attributes:
        message: Human-readable error description.
        stage:   Workflow stage where the error occurred.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the internal error.
            stage:   Optional workflow stage identifier.

        """
        super().__init__(message, stage=stage)
