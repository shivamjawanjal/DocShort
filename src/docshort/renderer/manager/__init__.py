"""Renderer Manager sub-package.

This package provides the ``RendererManager`` — the top-level
orchestration class for the Renderer module.  It coordinates
multiple ``RendererProvider`` instances with:

- Provider registration, discovery, and default selection
- Thread-safe render dispatch via ``threading.Lock``
- Background health monitoring
- Automatic recovery on provider failure
- Cancellation coordination
- Statistics collection
- Graceful shutdown and resource cleanup

Architecture::

    Workflow / CLI
      |
      v
    RendererManager          <-- THIS PACKAGE
      |
      v
    RendererProvider (protocol)
      |
      +-- RendererProcess    (M3.1 subprocess lifecycle)
      +-- IpcClient          (M3.1 typed IPC)

Module Layout::

    manager/
    ├── __init__.py            # Package exports
    └── renderer_manager.py    # RendererManager class

Public API:

    - ``RendererManager``      -- top-level orchestration
    - ``RenderStatus``         -- manager status enum
    - ``ProviderHealth``       -- provider health enum
    - ``RecoveryPolicy``       -- configurable recovery policy
    - ``RenderStatistics``     -- statistics collection
    - ``ProviderEntry``        -- registered provider wrapper
"""

from __future__ import annotations

from docshort.renderer.manager.renderer_manager import (
    ProviderEntry,
    ProviderHealth,
    RecoveryPolicy,
    RendererManager,
    RenderStatistics,
    RenderStatus,
)

__all__: list[str] = [
    "ProviderEntry",
    "ProviderHealth",
    "RecoveryPolicy",
    "RenderStatistics",
    "RenderStatus",
    "RendererManager",
]
