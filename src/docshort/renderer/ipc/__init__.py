"""Deterministic JSON serialisation for IPC messages.

This package provides typed IPC messages, deterministic serialisation,
stdout parsing, and a typed client for Rust renderer communication.

Module Layout::

    ipc/
    ├── __init__.py      # Package exports
    ├── messages.py      # Typed IPC message dataclasses
    ├── serializer.py    # Deterministic JSON serialisation
    ├── parser.py        # Stdout line parser
    └── client.py        # Typed IPC client

Public API
----------

- ``IpcRequest``            — request sent to the Rust renderer
- ``IpcRequestOptions``     — optional rendering options
- ``IpcProgress``           — progress update from the renderer
- ``IpcSuccessResult``      — successful render result
- ``IpcErrorResult``        — error result from the renderer
- ``serialize_request()``   — serialise an ``IpcRequest``
- ``serialize_to_deterministic_json()`` — serialise any dict
- ``IpcStdoutParser``       — stdout line parser
- ``parse_progress_line()`` — parse a single progress line
- ``IpcClient``             — typed IPC client
"""

from __future__ import annotations

from docshort.renderer.ipc.client import IpcClient
from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcProgress,
    IpcRequest,
    IpcRequestOptions,
    IpcSuccessResult,
)
from docshort.renderer.ipc.parser import (
    IpcStdoutParser,
    parse_progress_line,
)
from docshort.renderer.ipc.serializer import (
    serialize_request,
    serialize_to_deterministic_json,
)

__all__: list[str] = [
    "IpcClient",
    "IpcErrorResult",
    "IpcProgress",
    "IpcRequest",
    "IpcRequestOptions",
    "IpcStdoutParser",
    "IpcSuccessResult",
    "parse_progress_line",
    "serialize_request",
    "serialize_to_deterministic_json",
]
