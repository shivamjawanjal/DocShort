"""Renderer process lifecycle management.

This package provides subprocess lifecycle management for the
Rust renderer binary.

Module Layout::

    process/
    ├── __init__.py          # Package exports
    ├── state.py             # ProcessState enum + transition table
    ├── timeout.py           # TimeoutConfig
    └── renderer_process.py  # RendererProcess lifecycle manager

Public API
----------

- ``ProcessState``        — lifecycle state enum
- ``validate_transition()`` — validate a state transition
- ``is_terminal()``        — check if a state is terminal
- ``TimeoutConfig``       — timeout configuration
- ``RendererProcess``     — subprocess lifecycle manager
"""

from __future__ import annotations

from docshort.renderer.process.renderer_process import RendererProcess
from docshort.renderer.process.state import (
    ProcessState,
    is_terminal,
    validate_transition,
)
from docshort.renderer.process.timeout import TimeoutConfig

__all__: list[str] = [
    "ProcessState",
    "RendererProcess",
    "TimeoutConfig",
    "is_terminal",
    "validate_transition",
]
