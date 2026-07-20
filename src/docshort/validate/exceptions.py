"""AITL Validator exception hierarchy.

All exceptions inherit from ``ValidationError``, which inherits from
``Exception``, ensuring all validator errors are catchable by
``except ValidationError:``.

The hierarchy mirrors the pattern established in other DocShort modules
(Project Manager, Asset Manager, Renderer, etc.).

Exception tree::

    ValidationError
    ├── ValidationRequestError    # Malformed ValidationRequest
    ├── ValidationIOError         # File I/O failures
    ├── ValidationInternalError   # Unexpected internal errors (bugs)
    └── ValidationCRITICALError   # CRITICAL validation issue found
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docshort.validate.models import ValidationIssue

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class ValidationError(Exception):
    """Base exception for all AITL Validator errors.

    Raised when the Validator itself encounters a problem (e.g. malformed
    request, I/O error reading a file). **NOT** raised for validation issues
    found in the AITL document — those are reported via ``ValidationIssue``.

    Attributes:
        message: Human-readable error description.
        stage:   Optional stage name where the error occurred.
        path:    Optional JSON-path to the offending object.

    """

    def __init__(
        self,
        message: str,
        stage: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            stage:   Optional stage name where the error occurred.
            path:    Optional JSON-path to the offending object.

        """
        self.stage = stage
        self.path = path
        super().__init__(message)


# ---------------------------------------------------------------------------
# Concrete exception types
# ---------------------------------------------------------------------------


class ValidationRequestError(ValidationError):
    """Raised when the ``ValidationRequest`` itself is malformed.

    Examples: ``project`` is None, ``mode`` is an invalid string, ``options``
    is not a dict.
    """


class ValidationIOError(ValidationError):
    """Raised when file I/O fails during ``validate_file()`` / ``validate_path()``.

    Examples: file not found, permission denied, JSON parse error.
    """


class ValidationInternalError(ValidationError):
    """Raised for unexpected internal errors within the Validator.

    These represent bugs in the Validator itself, not validation failures.
    """


class ValidationCRITICALError(ValidationError):
    """Raised when a CRITICAL issue is discovered during validation.

    Allows short-circuit behaviour: the caller may catch this to abort
    immediately rather than continuing to collect further issues.

    Attributes:
        issue: The ``ValidationIssue`` that triggered this exception.

    """

    def __init__(
        self,
        message: str,
        issue: ValidationIssue,
        stage: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Description of the error.
            issue:   The ``ValidationIssue`` that triggered this exception.
            stage:   Optional stage name.

        """
        self.issue = issue
        super().__init__(message, stage=stage)
