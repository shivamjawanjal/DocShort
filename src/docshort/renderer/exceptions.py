"""Exception hierarchy for the Renderer module.

This module defines all exceptions raised by the Renderer module.
The hierarchy mirrors the Narration module exception pattern.

Hierarchy::

    RendererError  (base)
    ├── RendererValidationError  (validation failures)
    ├── RendererProviderError    (provider failures)
    │   ├── RendererTimeoutError     (subprocess timeout)
    │   ├── RendererProcessError     (process lifecycle error)
    │   └── RendererResponseError    (invalid IPC response)
    └── RendererInternalError    (unexpected internal errors)

All custom exceptions carry optional ``stage`` and ``path``
attributes for structured error reporting.

Public API:

    - ``RendererError``             -- base exception
    - ``RendererValidationError``   -- validation failure
    - ``RendererProviderError``     -- provider failure
    - ``RendererTimeoutError``      -- subprocess timeout
    - ``RendererProcessError``      -- process lifecycle error
    - ``RendererResponseError``     -- invalid IPC response
    - ``RendererInternalError``     -- unexpected internal failure
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base exception
# ---------------------------------------------------------------------------


class RendererError(Exception):
    """Base exception for all Renderer module errors.

    All renderer-specific exceptions inherit from this class.
    It is not intended to be raised directly.

    Args:
        message: Human-readable error description.
        stage:  Optional stage identifier (e.g. ``"validation"``,
                ``"provider_call"``).
        path:   Optional field path indicating the source of the error.

    """

    def __init__(
        self,
        message: str = "",
        stage: str | None = None,
        path: str | None = None,
    ) -> None:
        """Initialize the error with optional stage and path metadata.

        Args:
            message: Human-readable error description.
            stage: Optional stage identifier.
            path: Optional field path.

        """
        super().__init__(message)
        self.stage: str | None = stage
        self.path: str | None = path


# ---------------------------------------------------------------------------
# Specialised exceptions
# ---------------------------------------------------------------------------


class RendererValidationError(RendererError):
    """Raised when a renderer request fails validation.

    Example::

        raise RendererValidationError(
            "RendererRequest.input_path must be a non-empty string.",
            stage="validation",
            path="input_path",
        )

    """


class RendererProviderError(RendererError):
    """Raised when a rendering provider fails.

    Example::

        raise RendererProviderError(
            "Rendering provider timed out.",
            stage="provider_call",
        )

    """


class RendererTimeoutError(RendererProviderError):
    """Raised when a subprocess times out.

    This is a specialised ``RendererProviderError`` with
    ``stage`` defaulting to ``"timeout"``.

    Example::

        raise RendererTimeoutError(
            "Rust renderer timed out after 1800s.",
            stage="timeout",
        )

    """


class RendererProcessError(RendererProviderError):
    """Raised on process lifecycle errors (crash, restart failure).

    This is a specialised ``RendererProviderError`` with
    ``stage`` defaulting to ``"subprocess"``.

    Example::

        raise RendererProcessError(
            "Subprocess exited unexpectedly with code 137.",
            stage="subprocess",
        )

    """


class RendererResponseError(RendererProviderError):
    """Raised when the IPC response cannot be parsed.

    This is a specialised ``RendererProviderError`` with
    ``stage`` defaulting to ``"response_parse"``.

    Example::

        raise RendererResponseError(
            "No valid JSON result found on stdout.",
            stage="response_parse",
        )

    """


class RendererInternalError(RendererError):
    """Raised when an unexpected internal error occurs.

    This exception should always wrap the original cause via
    ``__cause__``::

        try:
            ...
        except Exception as exc:
            error = RendererInternalError(
                "Unexpected error during rendering.",
                stage="rendering",
            )
            error.__cause__ = exc
            raise error from exc

    """
