"""Renderer module -- control interface for the Rust rendering engine.

The Renderer module provides the Python-side control interface for
the DocShort rendering pipeline.  It communicates with the Rust
rendering engine (``renderer/``) which handles AITL parsing,
frame compositing, audio mixing, and MP4 encoding.

Architecture::

    Renderer is a Layer 4 (Output) component.  It consumes the
    AITL file produced by the Timeline Generator and produces the
    final MP4 output file.

    Communication with the Rust binary is abstracted through the
    ``RendererProvider`` protocol, enabling test doubles and future
    alternative renderers.

Module Layout::

    renderer/
    ├── __init__.py          # Module exports, __all__
    ├── exceptions.py        # Exception hierarchy
    ├── models.py            # Data models
    ├── validator.py         # Request validation
    ├── provider.py          # Provider protocol (interface only)
    ├── renderer.py          # Orchestration layer (M1, updated M3)
    ├── asset_exceptions.py  # Asset Loader exceptions (M2)
    ├── asset_models.py      # Asset models (M2)
    ├── asset_validator.py   # Asset validation (M2)
    ├── asset_loader.py      # Asset Loader (M2)
    ├── frame_models.py      # Frame composition models (M3)
    ├── layer_engine.py      # Layer compositing engine (M3)
    ├── text_renderer.py     # Text rendering engine (M3)
    ├── subtitle_renderer.py # Subtitle rendering engine (M3)
    └── frame_composer.py    # Frame composition orchestration (M3)

Milestone 1 Public API:

    - ``RendererRequest``       -- input request model
    - ``RendererProgress``      -- progress update model (matches Rust struct)
    - ``RendererResult``        -- output result model
    - ``RendererProvider``      -- provider protocol (interface only)
    - ``validate_renderer_request()`` -- validation entry point
    - ``Renderer``              -- orchestration class

    - ``RendererError``             -- base exception
    - ``RendererValidationError``   -- validation failure
    - ``RendererProviderError``     -- provider failure
    - ``RendererInternalError``     -- unexpected internal failure

Milestone 2 Public API:

    - ``AssetLoader``               -- asset loading class
    - ``load_asset()``              -- convenience load function
    - ``validate_asset()``          -- asset validation entry point
    - ``is_supported_extension()``  -- extension check helper
    - ``AssetKind``                 -- asset category enum
    - ``AssetStatus``               -- asset status enum
    - ``AssetMetadata``             -- common asset metadata
    - ``ImageAsset``                -- image metadata model
    - ``VideoAsset``                -- video metadata model
    - ``AudioAsset``                -- audio metadata model
    - ``FontAsset``                 -- font metadata model
    - ``LoadedAsset``               -- generic asset envelope
    - ``AssetLoadError``            -- asset loading base exception
    - ``AssetNotFoundError``        -- file not found exception
    - ``AssetValidationError``      -- asset validation exception
    - ``UnsupportedAssetError``     -- unsupported format exception
    - ``CorruptAssetError``         -- corrupt file exception
    - ``SUPPORTED_EXTENSIONS``      -- extension-to-kind mapping

Milestone 3 Public API (Frame Composition Engine):

    - ``FrameComposer``             -- frame composition orchestration class
    - ``compose_frame()``           -- convenience composition function
    - ``create_blank_frame()``      -- create a blank background frame
    - ``composite_layers()``        -- composite layers into a frame
    - ``validate_layer_order()``    -- validate layer ordering
    - ``apply_opacity()``           -- apply alpha multiplier
    - ``sort_layers()``             -- sort layers by z_index
    - ``draw_text()``               -- draw text onto a frame
    - ``load_font()``               -- load a TrueType font
    - ``wrap_text()``               -- word-wrap text
    - ``measure_text()``            -- measure text dimensions
    - ``draw_subtitles()``          -- draw subtitles onto a frame
    - ``calculate_subtitle_position()`` -- calculate subtitle position
    - ``LayerType``                 -- enum of layer types
    - ``LayerOrder``                -- enum of layer order constants
    - ``FrameLayer``                -- single layer model
    - ``TextLayout``                -- text layout model
    - ``SubtitleLayout``            -- subtitle layout model
    - ``FrameComposition``          -- composition plan model
    - ``RenderedFrame``             -- rendered output model

Future Milestones:

    - Rust Binary Provider (subprocess invocation)
    - FFmpeg Direct Provider (software fallback)
    - Distributed Rendering Provider
"""

from __future__ import annotations

from docshort.renderer.asset_exceptions import (
    AssetLoadError,
    AssetNotFoundError,
    AssetValidationError,
    CorruptAssetError,
    UnsupportedAssetError,
)
from docshort.renderer.asset_loader import (
    AssetLoader,
    load_asset,
)
from docshort.renderer.asset_models import (
    AssetKind,
    AssetMetadata,
    AssetStatus,
    AudioAsset,
    FontAsset,
    ImageAsset,
    LoadedAsset,
    VideoAsset,
)
from docshort.renderer.asset_validator import (
    SUPPORTED_EXTENSIONS,
    is_supported_extension,
    validate_asset,
)
from docshort.renderer.exceptions import (
    RendererError,
    RendererInternalError,
    RendererProcessError,
    RendererProviderError,
    RendererResponseError,
    RendererTimeoutError,
    RendererValidationError,
)
from docshort.renderer.frame_composer import (
    FrameComposer,
    compose_frame,
    create_blank_frame,
)
from docshort.renderer.frame_models import (
    FrameComposition,
    FrameLayer,
    LayerOrder,
    LayerType,
    RenderedFrame,
    SubtitleLayout,
    TextLayout,
)

# Milestone 3.1 — IPC Layer
from docshort.renderer.ipc import (
    IpcClient,
    IpcErrorResult,
    IpcProgress,
    IpcRequest,
    IpcRequestOptions,
    IpcStdoutParser,
    IpcSuccessResult,
    parse_progress_line,
    serialize_request,
    serialize_to_deterministic_json,
)
from docshort.renderer.layer_engine import (
    apply_opacity,
    composite_layers,
    sort_layers,
    validate_layer_order,
)
from docshort.renderer.manager import (
    ProviderEntry,
    ProviderHealth,
    RecoveryPolicy,
    RendererManager,
    RenderStatistics,
    RenderStatus,
)
from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)
from docshort.renderer.process import (
    ProcessState,
    RendererProcess,
    TimeoutConfig,
    is_terminal,
    validate_transition,
)
from docshort.renderer.provider import (
    RendererProgressCallback,
    RendererProvider,
)
from docshort.renderer.renderer import (
    Renderer,
)
from docshort.renderer.subtitle_renderer import (
    calculate_subtitle_position,
    draw_subtitles,
)
from docshort.renderer.text_renderer import (
    draw_text,
    load_font,
    measure_text,
    wrap_text,
)
from docshort.renderer.validator import (
    validate_renderer_request,
)

__all__: list[str] = [
    "SUPPORTED_EXTENSIONS",
    "AssetKind",
    "AssetLoadError",
    "AssetLoader",
    "AssetMetadata",
    "AssetNotFoundError",
    "AssetStatus",
    "AssetValidationError",
    "AudioAsset",
    "CorruptAssetError",
    "FontAsset",
    "FrameComposer",
    "FrameComposition",
    "FrameLayer",
    "ImageAsset",
    "IpcClient",
    "IpcErrorResult",
    "IpcProgress",
    "IpcRequest",
    "IpcRequestOptions",
    "IpcStdoutParser",
    "IpcSuccessResult",
    "LayerOrder",
    "LayerType",
    "LoadedAsset",
    "ProcessState",
    "ProviderEntry",
    "ProviderHealth",
    "RecoveryPolicy",
    "RenderStatistics",
    "RenderStatus",
    "RenderedFrame",
    "Renderer",
    "RendererError",
    "RendererInternalError",
    "RendererManager",
    "RendererProcess",
    "RendererProcessError",
    "RendererProgress",
    "RendererProgressCallback",
    "RendererProvider",
    "RendererProviderError",
    "RendererRequest",
    "RendererResponseError",
    "RendererResult",
    "RendererTimeoutError",
    "RendererValidationError",
    "SubtitleLayout",
    "TextLayout",
    "TimeoutConfig",
    "UnsupportedAssetError",
    "VideoAsset",
    "apply_opacity",
    "calculate_subtitle_position",
    "compose_frame",
    "composite_layers",
    "create_blank_frame",
    "draw_subtitles",
    "draw_text",
    "is_supported_extension",
    "is_terminal",
    "load_asset",
    "load_font",
    "measure_text",
    "parse_progress_line",
    "serialize_request",
    "serialize_to_deterministic_json",
    "sort_layers",
    "validate_asset",
    "validate_layer_order",
    "validate_renderer_request",
    "validate_transition",
    "wrap_text",
]
