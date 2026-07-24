"""Deterministic JSON serialisation for IPC messages.

This module provides functions to serialise ``IpcRequest`` objects
to deterministic JSON strings.  Determinism is achieved by:

- Sorting dictionary keys alphabetically.
- Using compact separators (no spaces after ``:`` or ``,``).
- Omitting ``None`` values.
- Ensuring no trailing whitespace.

This matches the Rust-side ``to_deterministic_json()`` function
in ``renderer-core/src/deterministic.rs``.

Architecture
------------

- No external dependencies — only ``json`` and ``typing``.
- No mutable state.
- Pure functions: same input always produces identical output.

Public API
----------

- ``serialize_request()``          — serialise an ``IpcRequest``
- ``serialize_to_deterministic_json()`` — serialise any dict
"""

from __future__ import annotations

import json
from typing import Any

from docshort.renderer.ipc.messages import IpcRequest

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DETERMINISTIC_SEPARATORS: tuple[str, str] = (",", ":")
"""Compact JSON separators — no extra whitespace."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def serialize_request(request: IpcRequest) -> str:
    """Serialise an ``IpcRequest`` to deterministic JSON.

    The output uses sorted keys, compact separators, and omits
    ``None`` values.  The result is suitable for writing directly
    to the Rust renderer's stdin.

    Args:
        request: The IPC request to serialise.

    Returns:
        A deterministic JSON string ending with newline.

    """
    data = request.to_dict()
    return serialize_to_deterministic_json(data) + "\n"


def serialize_to_deterministic_json(data: dict[str, Any]) -> str:
    """Serialise a dictionary to deterministic JSON.

    Keys are sorted alphabetically.  Compact separators.  No
    trailing whitespace.

    Args:
        data: The dictionary to serialise.

    Returns:
        A deterministic JSON string (no trailing newline).

    """
    return json.dumps(
        data,
        sort_keys=True,
        separators=_DETERMINISTIC_SEPARATORS,
        ensure_ascii=False,
    )
