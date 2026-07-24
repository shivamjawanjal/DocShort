"""Typed IPC client for Rust renderer communication.

This module provides ``IpcClient``, which orchestrates the full
IPC round-trip: serialize a request, send it to the renderer
process, and parse the stdout response.

Architecture
------------

- ``IpcClient`` is **stateless** -- no mutable attributes.
- It delegates subprocess I/O to ``RendererProcess``.
- It delegates serialization to ``ipc/serializer.py``.
- It delegates parsing to ``ipc/parser.py``.
- No external dependencies -- only the ``ipc`` and ``process``
  sub-packages and ``renderer.exceptions``.

Public API
----------

- ``IpcClient`` -- typed IPC communication client
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from docshort.renderer.exceptions import RendererProviderError
from docshort.renderer.ipc.messages import (
    IpcRequest,
)
from docshort.renderer.ipc.parser import IpcStdoutParser
from docshort.renderer.ipc.serializer import serialize_request
from docshort.renderer.models import RendererProgress

if TYPE_CHECKING:
    from docshort.renderer.ipc.messages import (
        IpcErrorResult,
        IpcSuccessResult,
    )
    from docshort.renderer.process.renderer_process import RendererProcess

logger = logging.getLogger("docshort.renderer.ipc.client")

# Type alias matching the provider module.
RendererProgressCallback = Callable[[RendererProgress], None]


class IpcClient:
    """Typed IPC client for Rust renderer communication.

    Orchestrates the full IPC round-trip:

    1. Serialize ``IpcRequest`` to deterministic JSON.
    2. Send via ``RendererProcess.communicate()``.
    3. Parse stdout via ``IpcStdoutParser``.
    4. Return typed result.

    This class is **stateless** -- it holds no mutable state.
    """

    def __init__(self) -> None:
        """Initialise the IPC client with a fresh parser."""
        self._parser = IpcStdoutParser()

    def send_request(
        self,
        process: RendererProcess,
        request: IpcRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> IpcSuccessResult | IpcErrorResult:
        """Send a request and return the typed result.

        1. Serialize ``request`` to deterministic JSON.
        2. Call ``process.communicate(json)`` to get raw stdout.
        3. Parse stdout via ``IpcStdoutParser``.
        4. Return typed result.

        Args:
            process: An active ``RendererProcess``.
            request: The IPC request.
            progress_callback: Optional progress callback.

        Returns:
            ``IpcSuccessResult`` or ``IpcErrorResult``.

        Raises:
            RendererProviderError: On IPC failure (empty stdout,
                no valid result, etc.).

        """
        request_json = serialize_request(request)
        logger.debug(
            "Sending IPC request (%d bytes)",
            len(request_json),
        )

        try:
            stdout_text = process.communicate(request_json)
        except Exception as exc:
            raise RendererProviderError(
                f"IPC communication failed: {exc}",
                stage="subprocess",
            ) from exc

        logger.debug(
            "Received IPC response (%d bytes)",
            len(stdout_text),
        )

        def _forward_progress(progress: RendererProgress) -> None:
            if progress_callback is not None:
                progress_callback(progress)

        return self._parser.parse_lines(stdout_text, _forward_progress)
