"""Scene Planner exception hierarchy.

All exceptions inherit from ``ScenePlannerError``.  The hierarchy
follows the same design pattern established by the Script Generator
(``src/docshort/script_generator/exceptions.py``) and Timeline
Generator (``src/docshort/timeline_generator/exceptions.py``).

Exception Hierarchy::

    ScenePlannerError
    ├── ScenePlannerValidationError   # Invalid request or planning data
    ├── ScenePlannerProviderError     # Provider communication failure
    ├── ScenePlannerPlanningError     # Planning logic failure
    └── ScenePlannerInternalError     # Unexpected internal failure

Exception Rules:

1. All errors are ``ScenePlannerError`` subtypes -- catchable by
   ``except ScenePlannerError:``.
2. ``validate_scene_plan_request()`` never raises -- all issues are
   returned in ``ValidationResult``.
3. No silent failures -- every error produces an exception.
4. Every exception includes a human-readable ``message``.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class ScenePlannerError(Exception):
    """Base exception for all Scene Planner errors.

    Catchable by: ``except ScenePlannerError:`` or ``except Exception:``.

    Attributes:
        message: Human-readable error description.
        stage:   Optional planning stage where the error occurred
                 (e.g. ``"validation"``, ``"planning"``).

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            stage:   Optional planning stage identifier.

        """
        self.stage = stage
        super().__init__(message)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class ScenePlannerValidationError(ScenePlannerError):
    """Invalid input request or planning data.

    Raised when:

        - Required fields are missing or empty.
        - Field values are outside valid ranges.
        - Scene ordering is invalid.
        - Transition types are unsupported.
        - Camera motion values are invalid.
        - Language code is not a valid ISO code.

    Attributes:
        message: Human-readable error description.
        stage:   Planning stage where the error occurred.
        path:    Optional path to the offending field.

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
            stage:   Optional planning stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Provider errors
# ---------------------------------------------------------------------------


class ScenePlannerProviderError(ScenePlannerError):
    """Provider communication or response failure.

    Raised when:

        - The AI provider returns an error response.
        - The provider response cannot be parsed.
        - The provider times out or is unreachable.

    Attributes:
        message: Human-readable error description.
        stage:   Planning stage where the error occurred.
        path:    Optional path to the offending field.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the provider error.
            stage:   Optional planning stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Planning errors
# ---------------------------------------------------------------------------


class ScenePlannerPlanningError(ScenePlannerError):
    """Planning logic failure.

    Raised when:

        - Scene timing cannot be computed.
        - Shot allocation fails.
        - Narrative flow constraints are violated.

    Attributes:
        message: Human-readable error description.
        stage:   Planning stage where the error occurred.
        path:    Optional path to the offending field.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the planning error.
            stage:   Optional planning stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Internal errors
# ---------------------------------------------------------------------------


class ScenePlannerInternalError(ScenePlannerError):
    """Unexpected internal planning failure.

    Raised when:

        - An internal component raises an unexpected exception.
        - An invariant is violated during planning.
        - A component produces unexpected output.

    This exception indicates a bug.  It should be reported.

    Attributes:
        message: Human-readable error description.
        stage:   Planning stage where the error occurred.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the internal error.
            stage:   Optional planning stage identifier.

        """
        super().__init__(message, stage=stage)
