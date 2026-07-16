"""Timeline Generator exception hierarchy.

All exceptions inherit from ``TimelineGeneratorError``, which in turn
inherits from ``ProjectError``, ensuring consistency with the platform
exception pattern (``src/docshort/project/exceptions.py``).

The hierarchy follows the same design pattern established by the
Timeline Engine (``src/docshort/timeline/exceptions.py``).

Exception Rules:

1. All errors are ``TimelineGeneratorError`` subtypes — catchable by
   ``except TimelineGeneratorError:`` or ``except ProjectError:``.
2. ``validate_plan()`` never raises — all issues are returned in
   ``PlanningValidationResult``.
3. No silent failures — every error produces an exception or a
   validation issue.
4. Every exception includes a human-readable message.
5. Partial timelines are never returned — generation is atomic.
"""

from __future__ import annotations

from docshort.project.exceptions import ProjectError

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class TimelineGeneratorError(ProjectError):
    """Base exception for all Timeline Generator errors.

    Catchable by: ``except TimelineGeneratorError:``,
    ``except ProjectError:``, or ``except Exception:``.

    Attributes:
        message: Human-readable error description.
        stage:   Optional generation stage where the error occurred
                 (e.g. ``"planning_validation"``, ``"scene_assembly"``).

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            stage:   Optional generation stage identifier.

        """
        self.stage = stage
        super().__init__(message)


# ---------------------------------------------------------------------------
# Planning errors
# ---------------------------------------------------------------------------


class TimelineGeneratorPlanningError(TimelineGeneratorError):
    """Invalid, incomplete, or structurally inconsistent planning data.

    Raised when:

        - Required fields are missing from planning models.
        - Scene list is empty.
        - Shot durations are zero or negative.
        - Timing information is inconsistent.
        - Transition types are unsupported.

    Attributes:
        message: Human-readable error description.
        stage:   Generation stage where the error occurred.
        path:    Optional path to the offending planning data field.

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
            stage:   Optional generation stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class TimelineGeneratorValidationError(TimelineGeneratorError):
    """Generated Timeline fails Timeline Engine validation.

    Raised when:

        - Post-generation Timeline Engine Structural validation fails.
        - Segment-track compatibility violations exist.
        - Temporal overlap violations exist.
        - Required Timeline fields are missing.

    Attributes:
        message:      Human-readable error description.
        stage:        Generation stage where the error occurred.
        validation_errors: List of validation error descriptions from
                           the Timeline Engine.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        validation_errors: list[str] | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:           Description of the validation failure.
            stage:             Optional generation stage identifier.
            validation_errors: Optional list of detailed validation errors.

        """
        self.validation_errors = validation_errors or []
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Asset errors
# ---------------------------------------------------------------------------


class TimelineGeneratorAssetError(TimelineGeneratorError):
    """Asset reference validation failure.

    Raised when:

        - An ``asset_id`` in planning data does not exist in Asset Manager.
        - An asset referenced as READY is not actually available.
        - Asset type does not match the expected segment type.

    Attributes:
        message:  Human-readable error description.
        stage:    Generation stage where the error occurred.
        asset_id: The asset ID that caused the failure.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        asset_id: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:  Description of the asset error.
            stage:    Optional generation stage identifier.
            asset_id: The asset ID that caused the error.

        """
        self.asset_id = asset_id
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Configuration errors
# ---------------------------------------------------------------------------


class TimelineGeneratorConfigurationError(TimelineGeneratorError):
    """Configuration value is invalid or missing.

    Raised when:

        - Required configuration values are not present.
        - Configuration values are outside valid ranges.
        - Asset Manager or Config dependencies are ``None``.

    Attributes:
        message:    Human-readable error description.
        stage:      Generation stage where the error occurred.
        config_key: The configuration key that caused the error.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        config_key: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message:    Description of the configuration error.
            stage:      Optional generation stage identifier.
            config_key: Optional config key that caused the error.

        """
        self.config_key = config_key
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Internal errors
# ---------------------------------------------------------------------------


class TimelineGeneratorInternalError(TimelineGeneratorError):
    """Unexpected internal generation failure.

    Raised when:

        - An internal component raises an unexpected exception.
        - An invariant is violated during generation.
        - A component produces unexpected output.

    This exception indicates a bug. It should be reported.

    Attributes:
        message: Human-readable error description.
        stage:   Generation stage where the error occurred.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the internal error.
            stage:   Optional generation stage identifier.

        """
        super().__init__(message, stage=stage)
