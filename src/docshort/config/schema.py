"""Configuration schema validation.

Provides both structural validation (field types, ranges) via Pydantic
and the ability to coerce raw dictionaries into typed config models.
"""

from __future__ import annotations

from typing import Any, NoReturn

from docshort.config.exceptions import ConfigTypeError, ConfigValidationError
from docshort.config.models import Config


def validate_and_build(raw: dict[str, Any], source: str = "<unknown>") -> Config:
    """Validate a raw dictionary and build a typed ``Config`` instance.

    Args:
        raw: Raw configuration dictionary.
        source: Human-readable source label for error messages.

    Returns:
        A validated, frozen ``Config`` instance.

    Raises:
        ConfigValidationError: If any field fails validation.

    """
    try:
        return Config.model_validate(raw, strict=False)
    except Exception as exc:
        _re_raise_as_config_error(exc, source)


def _re_raise_as_config_error(exc: Exception, source: str) -> NoReturn:
    """Convert Pydantic validation errors into ConfigValidationError."""
    from pydantic import ValidationError

    if not isinstance(exc, ValidationError):
        raise ConfigValidationError("(root)", f"{source}: {exc}") from exc

    errors = exc.errors()
    if not errors:
        raise ConfigValidationError("(root)", f"{source}: {exc}") from exc

    first = errors[0]
    field_path = ".".join(str(loc) for loc in first.get("loc", [])) or "(root)"
    msg = first.get("msg", str(first.get("input", "")))
    raise ConfigValidationError(field_path, f"{source}: {msg}") from exc


def validate_partial(
    raw: dict[str, Any], source: str = "<unknown>"
) -> ConfigValidationError | None:
    """Validate a raw dictionary without raising.

    Args:
        raw: Raw configuration dictionary.
        source: Human-readable source label.

    Returns:
        The first validation error, or ``None`` if valid.

    """
    try:
        validate_and_build(raw, source=source)
        return None
    except ConfigValidationError as exc:
        return exc


def coerce_value(field_path: str, value: Any, expected_type: str) -> Any:
    """Attempt to coerce a value to the expected type.

    Supports common coercions needed from environment variables
    (strings to int, bool, list).

    Args:
        field_path: Dot-separated field path for error messages.
        value: The raw value to coerce.
        expected_type: The expected type name as a string.

    Returns:
        The coerced value.

    Raises:
        ConfigTypeError: If coercion is not possible.

    """
    if expected_type == "int":
        try:
            return int(value)
        except (ValueError, TypeError) as exc:
            raise ConfigTypeError(field_path, expected="int", actual=type(value).__name__) from exc

    if expected_type == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            if value.lower() in ("true", "1", "yes"):
                return True
            if value.lower() in ("false", "0", "no"):
                return False
        try:
            return bool(int(value))
        except (ValueError, TypeError) as exc:
            raise ConfigTypeError(field_path, expected="bool", actual=type(value).__name__) from exc

    if expected_type == "list" and isinstance(value, str):
        import json

        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass
        return [item.strip() for item in value.split(",") if item.strip()]

    return value
