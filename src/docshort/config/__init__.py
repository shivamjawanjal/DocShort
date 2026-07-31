"""Configuration system for DocShort AI.

Supports layered loading from defaults, user/project config files,
environment variables, CLI flags, and runtime overrides with full
validation via Pydantic models.
"""

from docshort.config.environment import load_env_overrides
from docshort.config.exceptions import (
    ConfigError,
    ConfigFileNotFoundError,
    ConfigMergeError,
    ConfigParseError,
    ConfigTypeError,
    ConfigValidationError,
)
from docshort.config.loader import load_config_file, merge_dicts
from docshort.config.manager import ConfigManager
from docshort.config.models import (
    AIConfig,
    AssetConfig,
    AssetSearchConfig,
    CacheConfig,
    Config,
    LoggingConfig,
    ProjectConfig,
    RenderConfig,
)
from docshort.config.schema import validate_and_build, validate_partial

__all__ = [
    "AIConfig",
    "AssetConfig",
    "AssetSearchConfig",
    "CacheConfig",
    "Config",
    "ConfigError",
    "ConfigFileNotFoundError",
    "ConfigManager",
    "ConfigMergeError",
    "ConfigParseError",
    "ConfigTypeError",
    "ConfigValidationError",
    "LoggingConfig",
    "ProjectConfig",
    "RenderConfig",
    "load_config_file",
    "load_env_overrides",
    "merge_dicts",
    "validate_and_build",
    "validate_partial",
]
