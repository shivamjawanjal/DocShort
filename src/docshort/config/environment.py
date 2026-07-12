"""Environment variable overrides for configuration.

Supports hierarchical mapping of environment variables to config fields
using a ``DOCSHORT_`` prefix and double-underscore path separators.

Example:
    ``DOC_SHORT__AI__API_KEY=sk-xxx`` maps to ``config.ai.api_key``.
"""

from __future__ import annotations

import os
from typing import Any, Optional

from pydantic import BaseModel

from docshort.config.exceptions import ConfigValidationError
from docshort.config.schema import coerce_value


_PREFIX = "DOCSHORT__"


def _find_field_type(field_path: str) -> Optional[str]:
    """Determine the expected Python type name for a config field path.

    Uses the Pydantic model's field type annotations.
    Handles nested models, Optional, list, bool, and int types.

    Args:
        field_path: Dot-separated field path (e.g., ``render.fps``).

    Returns:
        The type name as a string, or ``None`` if unknown.
    """
    from docshort.config.models import Config

    parts = field_path.split(".")
    model: Any = Config
    for part in parts:
        field_info = model.model_fields.get(part)
        if field_info is None:
            return None
        inner = field_info.annotation
        origin = getattr(inner, "__origin__", None)
        if origin is not None:
            args = getattr(origin, "__args__", ())
            if origin.__name__ == "Optional" and args:
                inner = args[0]
            elif origin.__name__ == "list" and args:
                return "list"
            elif origin.__name__ in ("Union", "ConsistentUnion"):
                for arg in args:
                    if arg.__name__ not in ("NoneType", type(None).__name__):
                        return _resolve_primitive(arg) or "str"
                return "str"
            else:
                inner = origin
        if _resolve_primitive(inner) is not None:
            return _resolve_primitive(inner)
        if isinstance(inner, type) and issubclass(inner, BaseModel):
            model = inner
            continue
        return "str"
    return "str"


def _resolve_primitive(tp: Any) -> Optional[str]:
    """Return a type name for a primitive Python type, or None."""
    name = getattr(tp, "__name__", str(tp))
    if name == "int":
        return "int"
    if name == "bool":
        return "bool"
    if name == "str":
        return "str"
    if name == "list":
        return "list"
    return None


def _expand_env_path(raw_key: str) -> Optional[str]:
    """Convert a DOCSHORT__X__Y key to a config path ``x.y``.

    Args:
        raw_key: Full environment variable name.

    Returns:
        Dot-separated config path, or ``None`` if the prefix does not match.
    """
    if not raw_key.startswith(_PREFIX):
        return None
    stripped = raw_key[len(_PREFIX):]
    parts = stripped.split("__")
    path = ".".join(part.lower() for part in parts)
    return path


def load_env_overrides() -> dict[str, Any]:
    """Read all ``DOCSHORT__`` prefixed environment variables.

    Returns:
        A nested dictionary ready for merging into the configuration.
        ``DOCSHORT__AI__API_KEY=sk-xxx`` becomes
        ``{"ai": {"api_key": "sk-xxx"}}``.
    """
    overrides: dict[str, Any] = {}
    for raw_key, raw_value in os.environ.items():
        dot_path = _expand_env_path(raw_key)
        if dot_path is None or raw_value == "":
            continue

        expected_type = _find_field_type(dot_path)
        if expected_type is not None and expected_type != "str":
            try:
                coerced_value = coerce_value(dot_path, raw_value, expected_type)
            except ConfigValidationError:
                coerced_value = raw_value
        else:
            coerced_value = raw_value

        parts = dot_path.split(".")
        target = overrides
        for part in parts[:-1]:
            if part not in target:
                target[part] = {}
            target = target[part]
        target[parts[-1]] = coerced_value

    return overrides
