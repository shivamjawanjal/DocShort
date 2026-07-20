"""Validation layer for the Renderer module.

This module validates ``RendererRequest`` fields before they are
passed to a provider.  Validation rules cover:

    - input_path:  must be a non-empty string
    - output_path: must be a non-empty string
    - options:     must be a dict or None

All validation raises ``RendererValidationError`` on failure.
This module never raises any other exception type.

Public API:

    - ``validate_renderer_request()`` -- validate a request
"""

from __future__ import annotations

from docshort.renderer.exceptions import (
    RendererValidationError,
)
from docshort.renderer.models import (
    RendererRequest,
)

# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------


def _validate_input_path(
    request: RendererRequest,
) -> None:
    """Validate the ``input_path`` field.

    Rules:

    - Must be a non-empty string.

    Raises:
        RendererValidationError: If validation fails.

    """
    if not request.input_path or not request.input_path.strip():
        raise RendererValidationError(
            "RendererRequest.input_path must be a non-empty string.",
            stage="validation",
            path="input_path",
        )


def _validate_output_path(
    request: RendererRequest,
) -> None:
    """Validate the ``output_path`` field.

    Rules:

    - Must be a non-empty string.

    Raises:
        RendererValidationError: If validation fails.

    """
    if not request.output_path or not request.output_path.strip():
        raise RendererValidationError(
            "RendererRequest.output_path must be a non-empty string.",
            stage="validation",
            path="output_path",
        )


def _validate_options(
    request: RendererRequest,
) -> None:
    """Validate the ``options`` field.

    Rules:

    - If not None, must be a dict.

    Raises:
        RendererValidationError: If validation fails.

    """
    if request.options is not None and not isinstance(request.options, dict):
        raise RendererValidationError(
            f"RendererRequest.options must be a dict or None, "
            f"got {type(request.options).__name__}.",
            stage="validation",
            path="options",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_renderer_request(
    request: RendererRequest,
) -> None:
    """Validate a ``RendererRequest``.

    Checks all fields in the following order:

    1. ``input_path`` -- non-empty string
    2. ``output_path`` -- non-empty string
    3. ``options`` -- must be dict if not None

    This function raises ``RendererValidationError`` on the
    **first** validation failure.  It does not collect all errors.

    Args:
        request: The request to validate.

    Raises:
        RendererValidationError: If any field fails validation.

    """
    _validate_input_path(request)
    _validate_output_path(request)
    _validate_options(request)
