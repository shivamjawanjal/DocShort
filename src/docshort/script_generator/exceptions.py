"""Script Generator exception hierarchy.

All exceptions inherit from ``ScriptGeneratorError``.  The hierarchy
follows the same design pattern established by the Timeline Generator
(``src/docshort/timeline_generator/exceptions.py``).

Exception Hierarchy::

    ScriptGeneratorError
    ├── ScriptGeneratorValidationError   # Invalid input / request
    ├── ScriptGeneratorProviderError      # Provider communication failure
    └── ScriptGeneratorInternalError      # Unexpected internal failure

Exception Rules:

1. All errors are ``ScriptGeneratorError`` subtypes — catchable by
   ``except ScriptGeneratorError:``.
2. Every exception includes a human-readable ``message`` and an
   optional ``stage`` identifier.
3. ``ScriptGeneratorValidationError`` and ``ScriptGeneratorProviderError``
   include an optional ``path`` to the offending field.
4. No silent failures — every error produces an exception.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class ScriptGeneratorError(Exception):
    """Base exception for all Script Generator errors.

    Catchable by: ``except ScriptGeneratorError:`` or ``except Exception:``.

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


class ScriptGeneratorValidationError(ScriptGeneratorError):
    """Invalid input or request parameters.

    Raised when:

        - Required fields are missing or empty.
        - Field values are outside valid ranges.
        - Language code is not a valid ISO code.
        - Style, audience, or tone is unsupported.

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


class ScriptGeneratorProviderError(ScriptGeneratorError):
    """Provider communication or response failure.

    Raised when:

        - The AI provider returns an error response.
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


class ScriptGeneratorInternalError(ScriptGeneratorError):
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
