"""Configuration file loading from YAML and JSON sources."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from docshort.config.exceptions import ConfigFileNotFoundError, ConfigParseError

logger = logging.getLogger("docshort.config.loader")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def load_config_file(path: str | Path) -> dict[str, Any]:
    """Load and parse a configuration file.

    Supports YAML (``.yaml``, ``.yml``) and JSON (``.json``) formats.
    The format is inferred from the file extension.

    Args:
        path: File path to load.

    Returns:
        Parsed configuration dictionary.

    Raises:
        ConfigFileNotFoundError: If the file does not exist.
        ConfigParseError: If the file cannot be parsed.
    """
    path = Path(path).resolve()
    if not path.exists():
        raise ConfigFileNotFoundError(str(path))
    if not path.is_file():
        raise ConfigParseError(str(path), "Path is not a file")

    suffix = path.suffix.lower()
    raw_bytes = path.read_bytes()

    try:
        if suffix in {".yaml", ".yml"}:
            return _load_yaml(raw_bytes, str(path))
        if suffix == ".json":
            return _load_json(raw_bytes, str(path))
        raise ConfigParseError(str(path), f"Unsupported file extension '{suffix}' (expected .yaml, .yml, or .json)")
    except (ConfigFileNotFoundError, ConfigParseError):
        raise
    except Exception as exc:
        raise ConfigParseError(str(path), str(exc)) from exc


def _load_yaml(raw: bytes, path: str) -> dict[str, Any]:
    import yaml
    try:
        result: Any = yaml.safe_load(raw)
        if not isinstance(result, dict):
            raise ConfigParseError(path, "Root value must be a mapping")
        logger.debug("Loaded YAML config from %s", path)
        return result
    except yaml.YAMLError as exc:
        raise ConfigParseError(path, str(exc)) from exc


def _load_json(raw: bytes, path: str) -> dict[str, Any]:
    try:
        result: Any = json.loads(raw)
        if not isinstance(result, dict):
            raise ConfigParseError(path, "Root value must be a mapping")
        logger.debug("Loaded JSON config from %s", path)
        return result
    except json.JSONDecodeError as exc:
        raise ConfigParseError(path, str(exc)) from exc


def merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Deep-merge two dictionaries.

    Nested dictionaries are merged recursively. Scalar values from the
    override replace base values. Lists from the override replace base
    lists entirely.

    Args:
        base: Base dictionary.
        override: Override dictionary (takes precedence).

    Returns:
        A new merged dictionary.
    """
    merged = base.copy()
    for key, value in override.items():
        if (
            key in merged
            and isinstance(merged[key], dict)
            and isinstance(value, dict)
        ):
            merged[key] = merge_dicts(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config_file_optional(path: Optional[str | Path], require_safe: bool = False) -> dict[str, Any]:
    """Load a config file if the path is provided, returning an empty dict otherwise.

    Args:
        path: Optional file path.
        require_safe: If True, raise ConfigParseError if the resolved path
            is outside the project directory.

    Returns:
        Parsed configuration or empty dict.
    """
    if path is None:
        return {}
    resolved = Path(path).resolve()
    if require_safe and not _is_path_inside_project(resolved):
        raise ConfigParseError(str(resolved), "Config path is outside the project directory")
    return load_config_file(path)


def _is_path_inside_project(path: Path) -> bool:
    """Check whether a resolved path is within the project root directory."""
    try:
        path.relative_to(_PROJECT_ROOT)
        return True
    except ValueError:
        return False
