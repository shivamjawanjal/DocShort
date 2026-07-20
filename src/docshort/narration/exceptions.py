"""Narration module exception hierarchy.

All exceptions inherit from ``NarrationError``.  The hierarchy
follows the same design pattern established by the Script Generator
(``src/docshort/script_generator/exceptions.py``), Scene Planner,
AI Director, and other modules.

Exception Hierarchy::

    NarrationError
    ├── NarrationValidationError   # Invalid NarrationRequest
    ├── NarrationProviderError     # Provider communication failure
    └── NarrationInternalError     # Unexpected internal failure

Exception Rules:

1. All errors are ``NarrationError`` subtypes -- catchable by
   ``except NarrationError:``.
2. Every exception includes a human-readable ``message`` and an
   optional ``stage`` identifier.
3. ``NarrationValidationError`` and ``NarrationProviderError``
   include an optional ``path`` to the offending field.
4. No silent failures -- every error produces an exception.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class NarrationError(Exception):
    """Base exception for all Narration module errors.

    Catchable by: ``except NarrationError:`` or ``except Exception:``.

    Attributes:
        message: Human-readable error description.
        stage:   Optional generation stage where the error occurred
                 (e.g. ``"validation"``, ``"provider_call"``).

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
# Validation errors
# ---------------------------------------------------------------------------


class NarrationValidationError(NarrationError):
    """Invalid NarrationRequest or request parameters.

    Raised when:

        - Required fields are missing or empty.
        - Field values are outside valid ranges.
        - The script contains no scenes.
        - Speed, pitch, volume, or sample rate are invalid.

    Attributes:
        message: Human-readable error description.
        stage:   Generation stage where the error occurred.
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
            stage:   Optional generation stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Provider errors
# ---------------------------------------------------------------------------


class NarrationProviderError(NarrationError):
    """Provider communication or response failure.

    Raised when:

        - The TTS provider returns an error response.
        - The provider response cannot be parsed.
        - The provider times out or is unreachable.

    Attributes:
        message: Human-readable error description.
        stage:   Generation stage where the error occurred.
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
            stage:   Optional generation stage identifier.
            path:    Optional path to the offending field.

        """
        self.path = path
        super().__init__(message, stage=stage)


# ---------------------------------------------------------------------------
# Internal errors
# ---------------------------------------------------------------------------


class NarrationInternalError(NarrationError):
    """Unexpected internal generation failure.

    Raised when:

        - An internal component raises an unexpected exception.
        - An invariant is violated during generation.
        - A component produces unexpected output.

    This exception indicates a bug.  It should be reported.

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
