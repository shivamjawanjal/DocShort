"""Stdout parser for Rust renderer IPC responses.

This module parses the raw stdout text produced by the Rust renderer
subprocess.  stdout lines are expected to be one of:

1. **Progress lines** -- JSON objects with ``stage``, ``current``,
   and ``total`` keys.  These are forwarded to the caller's
   progress callback.
2. **Result line** -- a JSON object with ``success: true`` or
   ``success: false``.  This is the final line.

Architecture
------------

- ``IpcStdoutParser`` is a stateless parser -- no mutable state.
- Progress lines are detected by the absence of the ``success`` key.
- The result line is the **last non-empty line** containing a
  ``success`` key.
- Malformed lines are logged as warnings and skipped.
- If no valid result is found, ``RendererProviderError`` is raised.

Public API
----------

- ``IpcStdoutParser``     -- stdout line parser
- ``parse_progress_line()`` -- parse a single progress line
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from docshort.renderer.exceptions import RendererProviderError
from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcProgress,
    IpcSuccessResult,
)
from docshort.renderer.models import RendererProgress

logger = logging.getLogger("docshort.renderer.ipc.parser")

# Type alias matching the provider module.
RendererProgressCallback = Callable[[RendererProgress], None]


# ---------------------------------------------------------------------------
# Progress line parsing
# ---------------------------------------------------------------------------


def parse_progress_line(line: str) -> IpcProgress | None:
    """Parse a single stdout line as a progress update.

    Returns ``None`` if the line is not a valid progress message.

    A valid progress line is a JSON object with ``stage``, ``current``,
    and ``total`` keys and **without** a ``success`` key.

    Args:
        line: A single stdout line (stripped of whitespace).

    Returns:
        An ``IpcProgress`` if valid, or ``None`` otherwise.

    """
    if not line:
        return None

    try:
        data: dict[str, Any] = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return None

    if not isinstance(data, dict):
        return None

    # Result lines have a "success" key -- skip them.
    if "success" in data:
        return None

    stage = data.get("stage")
    current = data.get("current")
    total = data.get("total")

    if not isinstance(stage, str) or not isinstance(current, int) or not isinstance(total, int):
        return None

    if not stage or current < 0 or total < 0:
        return None

    return IpcProgress(stage=stage, current=current, total=total)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


class IpcStdoutParser:
    """Parse stdout lines from the Rust renderer.

    Used by ``IpcClient`` to parse the raw stdout text returned
    by ``RendererProcess.communicate()``.

    Progress lines are forwarded to the callback.
    The final line is parsed as the result.

    This parser is **stateless** -- all state is held in the method
    arguments and local variables.
    """

    def parse_lines(
        self,
        stdout: str,
        progress_callback: RendererProgressCallback | None = None,
    ) -> IpcSuccessResult | IpcErrorResult:
        """Parse all stdout lines from the renderer.

        Iterates through each non-empty line.  Progress lines are
        forwarded to the callback.  The last line with a ``success``
        key is treated as the result.

        Args:
            stdout: Full stdout text from ``RendererProcess``.
            progress_callback: Optional progress callback.

        Returns:
            The parsed result (success or error).

        Raises:
            RendererProviderError: If no valid result is found in
                the stdout output.

        """
        if not stdout or not stdout.strip():
            raise RendererProviderError(
                "Empty stdout from renderer subprocess.",
                stage="response_parse",
            )

        result_data: dict[str, Any] | None = None

        for raw_line in stdout.strip().splitlines():
            line = raw_line.strip()
            if not line:
                continue

            # Try progress first (cheap check -- no "success" key).
            progress = parse_progress_line(line)
            if progress is not None:
                if progress_callback is not None:
                    renderer_progress = RendererProgress(
                        stage=progress.stage,
                        current=progress.current,
                        total=progress.total,
                    )
                    progress_callback(renderer_progress)
                continue

            # Try result line.
            try:
                data: dict[str, Any] = json.loads(line)
            except (json.JSONDecodeError, TypeError):
                logger.warning(
                    "Skipping non-JSON stdout line: %s",
                    line[:120],
                )
                continue

            if isinstance(data, dict) and "success" in data:
                result_data = data

        if result_data is None:
            raise RendererProviderError(
                "No valid result found in renderer stdout.",
                stage="response_parse",
            )

        return _parse_result(result_data)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_result(data: dict[str, Any]) -> IpcSuccessResult | IpcErrorResult:
    """Parse a result dictionary into a typed IPC result.

    Args:
        data: A dictionary with a ``success`` key.

    Returns:
        ``IpcSuccessResult`` or ``IpcErrorResult``.

    Raises:
        RendererProviderError: If the result is malformed.

    """
    success = data.get("success")

    if not isinstance(success, bool):
        raise RendererProviderError(
            "Invalid result: 'success' must be a boolean.",
            stage="response_parse",
        )

    if success:
        return _parse_success(data)
    return _parse_error(data)


def _parse_success(data: dict[str, Any]) -> IpcSuccessResult:
    """Parse a success result dictionary.

    Args:
        data: A dictionary with ``success: true``.

    Returns:
        An ``IpcSuccessResult``.

    Raises:
        RendererProviderError: If required fields are missing.

    """
    output_path = data.get("output_path")
    duration_seconds = data.get("duration_seconds")
    total_frames = data.get("total_frames")

    if not isinstance(output_path, str):
        raise RendererProviderError(
            "Invalid success result: 'output_path' must be a string.",
            stage="response_parse",
        )
    if not isinstance(duration_seconds, (int, float)):
        raise RendererProviderError(
            "Invalid success result: 'duration_seconds' must be a number.",
            stage="response_parse",
        )
    if not isinstance(total_frames, int):
        raise RendererProviderError(
            "Invalid success result: 'total_frames' must be an integer.",
            stage="response_parse",
        )

    metadata = data.get("metadata")
    if metadata is not None and not isinstance(metadata, dict):
        raise RendererProviderError(
            "Invalid success result: 'metadata' must be a dict or null.",
            stage="response_parse",
        )

    return IpcSuccessResult(
        success=True,
        output_path=output_path,
        duration_seconds=float(duration_seconds),
        total_frames=total_frames,
        metadata=metadata if isinstance(metadata, dict) else None,
    )


def _parse_error(data: dict[str, Any]) -> IpcErrorResult:
    """Parse an error result dictionary.

    Args:
        data: A dictionary with ``success: false``.

    Returns:
        An ``IpcErrorResult``.

    Raises:
        RendererProviderError: If required fields are missing.

    """
    error_data = data.get("error")

    if not isinstance(error_data, dict):
        raise RendererProviderError(
            "Invalid error result: 'error' must be an object.",
            stage="response_parse",
        )

    message = error_data.get("message")
    stage = error_data.get("stage")

    if not isinstance(message, str) or not message:
        raise RendererProviderError(
            "Invalid error result: 'error.message' must be a non-empty string.",
            stage="response_parse",
        )
    if not isinstance(stage, str) or not stage:
        raise RendererProviderError(
            "Invalid error result: 'error.stage' must be a non-empty string.",
            stage="response_parse",
        )

    cause = error_data.get("cause")
    if cause is not None and not isinstance(cause, str):
        raise RendererProviderError(
            "Invalid error result: 'error.cause' must be a string or null.",
            stage="response_parse",
        )

    return IpcErrorResult(
        success=False,
        message=message,
        stage=stage,
        cause=cause if isinstance(cause, str) else None,
    )
