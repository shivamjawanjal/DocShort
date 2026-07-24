"""Renderer providers package.

This package contains concrete ``RendererProvider`` implementations
that communicate with external rendering engines.

Architecture::

    Renderer (orchestration)
      |
      v
    RendererProvider (protocol, in parent module)
      |
      v
    RustRendererProvider (subprocess JSON bridge)

Module Layout::

    providers/
    ├── __init__.py         # Package exports
    ├── base.py             # Shared configuration types
    └── rust_provider.py    # Rust subprocess provider

Public API:

    - ``RustProviderConfig``  -- configuration for the Rust provider
    - ``RustRendererProvider`` -- subprocess-based provider
"""

from __future__ import annotations

from docshort.renderer.providers.base import (
    DEFAULT_EXECUTABLE_NAME,
    DEFAULT_HEALTH_FLAG,
    DEFAULT_RENDER_FLAG,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_VERSION_FLAG,
    RustProviderConfig,
)
from docshort.renderer.providers.rust_provider import (
    RustRendererProvider,
    _deterministic_json,
)

__all__: list[str] = [
    "DEFAULT_EXECUTABLE_NAME",
    "DEFAULT_HEALTH_FLAG",
    "DEFAULT_RENDER_FLAG",
    "DEFAULT_TIMEOUT_SECONDS",
    "DEFAULT_VERSION_FLAG",
    "RustProviderConfig",
    "RustRendererProvider",
    "_deterministic_json",
]
