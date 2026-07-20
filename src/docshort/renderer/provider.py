"""Provider abstraction for the Renderer module.

This module defines the ``RendererProvider`` protocol — an interface
only.  No rendering provider implementations are included.

Design:

    - The provider is a ``Protocol`` (structural subtyping).
    - Implementations must accept a ``RendererRequest`` and a
      progress callback, and return a ``RendererResult``.
    - This module has **exactly one responsibility**: defining the
      provider interface for rendering.
    - No Rust binary, subprocess, FFmpeg, or SDK imports are allowed
      in this module.

Public API:

    - ``RendererProvider`` — protocol defining the provider interface.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)

# Type alias for the progress callback.
RendererProgressCallback = Callable[[RendererProgress], None]
"""Callback type for reporting rendering progress.

Receives a ``RendererProgress`` instance at each progress update.
"""


@runtime_checkable
class RendererProvider(Protocol):
    """Protocol defining the Renderer provider interface.

    Any class implementing ``render()`` with the correct signature
    satisfies this protocol via structural subtyping.

    No implementations are provided.  This is an interface only.
    Concrete implementations (Rust binary subprocess, FFmpeg wrapper,
    etc.) will be added in future milestones.

    The provider is responsible for:

    1. Receiving a ``RendererRequest`` and an optional progress
       callback.
    2. Performing the rendering (parsing AITL, compositing frames,
       encoding, muxing).
    3. Reporting progress via the callback.
    4. Returning a ``RendererResult``.

    """

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        """Render a documentary from the given request.

        Args:
            request: The rendering request containing the AITL input
                     path, output path, and options.
            progress_callback: Optional callback for progress updates.

        Returns:
            A ``RendererResult`` indicating success or failure, the
            output path, duration, frame count, and metadata.

        Raises:
            RendererValidationError: If the request is invalid.
            RendererProviderError: If the rendering provider fails.

        """
        ...
