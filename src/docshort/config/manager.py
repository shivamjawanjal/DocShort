"""Configuration manager — layered merging and runtime access.

Layered merge order (lowest to highest precedence):
    1. Defaults (packaged ``defaults.yaml``)
    2. User config file (optional, e.g. ``--config``)
    3. Project config file (optional, e.g. ``docshort.yaml`` in project dir)
    4. Environment variables (``DOCSHORT__*``)
    5. CLI overrides (dict from argument parser)
    6. Runtime overrides (set after initialization)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from docshort.config.defaults import load_defaults
from docshort.config.environment import load_env_overrides
from docshort.config.exceptions import ConfigValidationError
from docshort.config.loader import load_config_file_optional, merge_dicts
from docshort.config.models import Config
from docshort.config.schema import validate_and_build

logger = logging.getLogger("docshort.config.manager")


class ConfigManager:
    """Manages the layered configuration lifecycle.

    Thread-safe after initialization (the resulting ``Config`` is immutable).
    """

    def __init__(self) -> None:
        """Initialize the ConfigManager with empty cache state."""
        self._config: Config | None = None
        self._last_user_config_path: str | Path | None = None
        self._last_project_config_path: str | Path | None = None
        self._last_cli_overrides: dict[str, Any] | None = None
        self._last_runtime_overrides: dict[str, Any] | None = None
        self._loaded_once: bool = False

    @property
    def config(self) -> Config:
        """Access the current frozen configuration.

        Raises:
            RuntimeError: If ``load()`` has not been called yet.

        """
        if self._config is None:
            raise RuntimeError("Configuration not loaded. Call load() first.")
        return self._config

    def load(
        self,
        user_config_path: str | Path | None = None,
        project_config_path: str | Path | None = None,
        cli_overrides: dict[str, Any] | None = None,
        runtime_overrides: dict[str, Any] | None = None,
    ) -> Config:
        """Load and merge configuration from all layers.

        Args:
            user_config_path: Optional user config file path.
            project_config_path: Optional project-level config file path.
            cli_overrides: Overrides from CLI argument parser.
            runtime_overrides: Programmatic overrides (highest precedence).

        Returns:
            A frozen, validated ``Config`` instance.

        Raises:
            ConfigError: If any layer fails to load or validate.

        """
        self._last_user_config_path = user_config_path
        self._last_project_config_path = project_config_path
        self._last_cli_overrides = cli_overrides
        self._last_runtime_overrides = runtime_overrides
        self._loaded_once = True

        layers: list[tuple[str, dict[str, Any]]] = [
            ("defaults", load_defaults()),
        ]

        user_cfg = load_config_file_optional(user_config_path)
        if user_cfg:
            layers.append(("user", user_cfg))

        project_cfg = load_config_file_optional(project_config_path, require_safe=True)
        if project_cfg:
            layers.append(("project", project_cfg))

        env_overrides = load_env_overrides()
        layers.append(("environment", env_overrides))

        if cli_overrides:
            layers.append(("cli", cli_overrides))

        if runtime_overrides:
            layers.append(("runtime", runtime_overrides))

        merged: dict[str, Any] = {}
        for layer_name, layer_data in layers:
            try:
                merged = merge_dicts(merged, layer_data)
                logger.debug("Merged layer '%s': %s", layer_name, _sanitize_for_logs(layer_data))
            except Exception as exc:
                from docshort.config.exceptions import ConfigMergeError

                raise ConfigMergeError(str(exc), source_layer=layer_name) from exc

        logger.info("Configuration loaded from %d layer(s)", len(layers))

        try:
            self._config = validate_and_build(merged, source="merged")
        except ConfigValidationError as exc:
            logger.error("Configuration validation failed: %s", exc)
            raise
        except Exception as exc:
            raise ConfigValidationError("(root)", f"Unexpected validation error: {exc}") from exc

        return self._config

    def reload(self) -> Config:
        """Reload configuration from the same sources used in the last ``load()`` call.

        Returns:
            Freshly loaded ``Config`` instance.

        Raises:
            RuntimeError: If ``load()`` was never called.

        """
        if not self._loaded_once:
            raise RuntimeError("Configuration not loaded. Call load() first.")
        return self.load(
            user_config_path=self._last_user_config_path,
            project_config_path=self._last_project_config_path,
            cli_overrides=self._last_cli_overrides,
            runtime_overrides=self._last_runtime_overrides,
        )


def _sanitize_for_logs(data: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of *data* with sensitive fields masked."""
    sensitive_keys = {"api_key", "api_key_secret", "password", "token"}
    result: dict[str, Any] = {}
    for key, value in data.items():
        if key in sensitive_keys:
            result[key] = "***"
        elif isinstance(value, dict):
            result[key] = _sanitize_for_logs(value)
        else:
            result[key] = value
    return result
