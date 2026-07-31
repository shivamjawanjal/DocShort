"""Renderer orchestration layer.

This module implements the ``Renderer`` class — the public
orchestration API that coordinates the Renderer module components
into a rendering pipeline.

Milestone 3 Pipeline::

    RendererRequest
      |
      v
    validate_renderer_request()
      |
      v
    load assets (AssetLoader)
      |
      v
    compose frames (FrameComposer)
      |
      v
    RendererResult

Design:

    - ``Renderer`` accepts an optional ``AssetLoader`` and an optional
      ``FrameComposer``.  When both are provided, the ``render()``
      method executes the full composition pipeline.
    - If ``FrameComposer`` is not provided, the pipeline delegates
      to the ``RendererProvider`` as before (backward compatible).
    - It does NOT implement AITL parsing, encoding, or FFmpeg
      calls itself.

Exception Handling:

    - ``RendererValidationError`` — propagated unchanged
      (from validator).
    - ``RendererProviderError`` — propagated unchanged
      (from rendering provider).
    - ``RendererInternalError`` — propagated unchanged
      (defensive, should not occur in normal flow).
    - All other ``Exception`` types — wrapped in
      ``RendererInternalError`` with ``__cause__`` preserved.

Public API:

    - ``Renderer`` — orchestration class implementing
      ``RendererProvider`` protocol via structural subtyping.
"""

from __future__ import annotations

import time
from typing import Any

from docshort.renderer.asset_loader import (
    AssetLoader,
)
from docshort.renderer.exceptions import (
    RendererInternalError,
    RendererProviderError,
    RendererValidationError,
)
from docshort.renderer.frame_composer import (
    FrameComposer,
)
from docshort.renderer.frame_models import (
    RenderedFrame,
)
from docshort.renderer.models import (
    RendererRequest,
    RendererResult,
)
from docshort.renderer.provider import (
    RendererProgressCallback,
    RendererProvider,
)
from docshort.renderer.validator import (
    validate_renderer_request,
)

# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------


class Renderer:
    """Orchestration layer for rendering.

    Coordinates validation, asset loading, and frame composition
    into a single pipeline.

    ``Renderer`` satisfies the ``RendererProvider`` protocol via
    structural subtyping.

    This class has:

        - One required constructor parameter (``provider``).
        - Two optional constructor parameters (``provider_name``,
          ``model``) for result metadata.
        - Two optional composition parameters (``asset_loader``,
          ``frame_composer``) for the M3 composition pipeline.
        - No instance state beyond its configuration.

    When ``frame_composer`` is provided, ``render()`` executes the
    composition pipeline::

        validate -> load_assets -> compose_frames -> return

    Otherwise, the pipeline delegates to the provider::

        validate -> provider.render() -> return

    Usage::

        renderer = Renderer(provider=my_provider)
        result = renderer.render(request)

    Or with frame composition::

        composer = FrameComposer()
        loader = AssetLoader()
        renderer = Renderer(
            provider=my_provider,
            frame_composer=composer,
            asset_loader=loader,
        )
        result = renderer.render(request)

    """

    def __init__(
        self,
        provider: RendererProvider,
        provider_name: str = "unknown",
        model: str = "unknown",
        asset_loader: AssetLoader | None = None,
        frame_composer: FrameComposer | None = None,
    ) -> None:
        """Initialize the Renderer.

        Args:
            provider: A ``RendererProvider`` instance that performs
                rendering.
            provider_name: Human-readable name of the provider
                (e.g. ``"rust_renderer"``, ``"ffmpeg"``).  Used in
                result metadata.  Defaults to ``"unknown"``.
            model: Model or version identifier (e.g. ``"v1.0"``).
                Used in result metadata.  Defaults to ``"unknown"``.
            asset_loader: Optional ``AssetLoader`` for loading assets
                in the composition pipeline.
            frame_composer: Optional ``FrameComposer`` for composing
                frames in the composition pipeline.

        Raises:
            RendererValidationError: If *provider* is
                ``None`` or not a ``RendererProvider``.

        """
        _validate_provider(provider)
        self._provider: RendererProvider = provider
        self._provider_name: str = provider_name
        self._model: str = model
        self._asset_loader: AssetLoader | None = asset_loader
        self._frame_composer: FrameComposer | None = frame_composer

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
    ) -> RendererResult:
        """Render a documentary from the given request.

        Executes the pipeline:

        1. Validate the request.
        2. (Optional) Load assets and compose frames.
        3. Assemble the result.

        Args:
            request: The rendering request.
            progress_callback: Optional progress callback forwarded to
                the provider.

        Returns:
            A ``RendererResult`` containing success status, output path,
            timing, and metadata.

        Raises:
            RendererValidationError: If the request is invalid.
            RendererProviderError: If the provider fails.
            RendererInternalError: If an unexpected error occurs.

        """
        start_time: float = time.perf_counter()

        try:
            result = self._execute_pipeline(
                request,
                progress_callback,
                start_time,
            )
        except (
            RendererValidationError,
            RendererProviderError,
            RendererInternalError,
        ):
            raise
        except Exception as exc:
            error = RendererInternalError(
                f"Unexpected error during rendering: {exc}",
                stage="rendering",
            )
            error.__cause__ = exc
            raise error from exc

        return result

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    def _execute_pipeline(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None,
        start_time: float,
    ) -> RendererResult:
        """Execute the rendering pipeline.

        Args:
            request: The validated request.
            progress_callback: Optional progress callback.
            start_time: The ``time.perf_counter()`` value at pipeline
                start.

        Returns:
            A ``RendererResult``.

        Raises:
            RendererValidationError: On validation errors.
            RendererProviderError: On provider errors.
            RendererInternalError: On unexpected errors.

        """
        # 1. Validate
        validate_renderer_request(request)

        # 2. Execute pipeline based on available components
        if self._frame_composer is not None:
            return self._execute_composition_pipeline(
                request,
                start_time,
            )

        # Fall back to provider pipeline
        return self._execute_provider_pipeline(
            request,
            progress_callback,
            start_time,
        )

    def _execute_composition_pipeline(
        self,
        request: RendererRequest,
        start_time: float,
    ) -> RendererResult:
        """Execute the frame composition pipeline.

        Loads assets and composes frames (placeholder: always
        produces a single test frame for now).

        Args:
            request: The validated request.
            start_time: The ``time.perf_counter()`` value at pipeline
                start.

        Returns:
            A ``RendererResult`` with composition metadata.

        """
        frames: list[RenderedFrame] = []

        # Create a placeholder composition plan
        from docshort.renderer.frame_models import (
            FrameComposition,
        )

        composition = FrameComposition(
            width=1920,
            height=1080,
            background_color="#000000",
        )

        assert self._frame_composer is not None  # guarded by caller (line 249)
        rendered = self._frame_composer.compose_frame(composition)
        frames.append(rendered)

        elapsed: float = time.perf_counter() - start_time
        result_metadata: dict[str, Any] = _build_result_metadata(request)
        result_metadata["total_composed_frames"] = len(frames)

        return RendererResult(
            success=True,
            output_path=request.output_path,
            duration_seconds=elapsed,
            total_frames=len(frames),
            metadata=result_metadata,
        )

    def _execute_provider_pipeline(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None,
        start_time: float,
    ) -> RendererResult:
        """Execute the provider-based rendering pipeline.

        Args:
            request: The validated request.
            progress_callback: Optional progress callback.
            start_time: The ``time.perf_counter()`` value at pipeline
                start.

        Returns:
            A ``RendererResult``.

        """
        # Call provider
        provider_result: RendererResult = self._provider.render(
            request,
            progress_callback,
        )

        # Assemble result
        elapsed: float = time.perf_counter() - start_time
        result_metadata: dict[str, Any] | None = _build_result_metadata(
            request,
        )

        # Emit internal render telemetry (log-based, never leaves process)
        from docshort.telemetry import emit_metric

        emit_metric("rendering.duration_ms", elapsed * 1000.0)
        total_frames: int = provider_result.total_frames or 0
        if elapsed > 0.0 and total_frames > 0:
            emit_metric("renderer.fps", total_frames / elapsed, unit="fps")

        return RendererResult(
            success=provider_result.success,
            output_path=provider_result.output_path,
            duration_seconds=elapsed,
            total_frames=provider_result.total_frames,
            metadata=result_metadata,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_provider(provider: Any) -> None:
    """Validate that *provider* is a non-None RendererProvider.

    Raises:
        RendererValidationError: If *provider* is ``None``
            or not a ``RendererProvider``.

    """
    if provider is None:
        raise RendererValidationError(
            "Renderer requires a non-None RendererProvider.",
            stage="initialization",
            path="provider",
        )
    if not isinstance(provider, RendererProvider):
        type_name = type(provider).__name__
        raise RendererValidationError(
            f"Renderer requires a RendererProvider, got {type_name}.",
            stage="initialization",
            path="provider",
        )


def _build_result_metadata(
    request: RendererRequest,
) -> dict[str, Any]:
    """Build result metadata from the request.

    Includes request paths and any existing request options.
    Never mutates the request.

    Args:
        request: The original rendering request.

    Returns:
        A metadata dictionary (always non-empty: request paths).

    """
    metadata: dict[str, Any] = {
        "input_path": request.input_path,
        "output_path": request.output_path,
    }
    if request.options is not None:
        import copy

        metadata.update(copy.deepcopy(request.options))
    return metadata
