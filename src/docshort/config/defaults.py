"""Default configuration provider.

Loads and caches the packaged default configuration from defaults.yaml.
"""

from __future__ import annotations

import importlib.resources as pkg_resources
import logging
from typing import Any

from docshort.config.exceptions import ConfigParseError

logger = logging.getLogger("docshort.config.defaults")


_DEFAULTS_CACHE: dict[str, Any] | None = None


def load_defaults() -> dict[str, Any]:
    """Load the packaged default configuration.

    Returns:
        Dictionary of default configuration values.

    Raises:
        ConfigParseError: If the bundled defaults.yaml cannot be read or parsed.

    """
    global _DEFAULTS_CACHE
    if _DEFAULTS_CACHE is not None:
        return _DEFAULTS_CACHE

    import yaml

    try:
        text = pkg_resources.read_text("docshort.config", "defaults.yaml")
        raw: dict[str, Any] = yaml.safe_load(text)
        if not isinstance(raw, dict):
            raise ConfigParseError("defaults.yaml", "Root value is not a mapping")
        _DEFAULTS_CACHE = raw
        logger.debug("Loaded defaults: %s", raw)
        return _DEFAULTS_CACHE
    except FileNotFoundError as exc:
        raise ConfigParseError("defaults.yaml", f"File not found: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigParseError("defaults.yaml", f"YAML parse failure: {exc}") from exc
