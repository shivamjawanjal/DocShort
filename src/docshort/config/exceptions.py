"""Configuration-specific exception hierarchy."""

from typing import Any


class ConfigError(Exception):
    """Base exception for all configuration errors."""

    def __init__(self, message: str, field: str | None = None) -> None:
        """Initialize base configuration error."""
        self.field = field
        super().__init__(message)


class ConfigFileNotFoundError(ConfigError):
    """Raised when a configuration file does not exist at the given path."""

    def __init__(self, path: str) -> None:
        """Initialize configuration file not found error."""
        self.path = path
        super().__init__(f"Configuration file not found: {path}", field="file_path")


class ConfigParseError(ConfigError):
    """Raised when a configuration file cannot be parsed (invalid YAML/JSON)."""

    def __init__(self, path: str, detail: str) -> None:
        """Initialize configuration parse error."""
        self.path = path
        self.detail = detail
        super().__init__(f"Failed to parse configuration file {path}: {detail}")


class ConfigValidationError(ConfigError):
    """Raised when configuration values fail validation."""

    def __init__(self, field: str, message: str, value: Any = None) -> None:
        """Initialize configuration validation error."""
        self.value = value
        super().__init__(f"Validation error for '{field}': {message}", field=field)


class ConfigMergeError(ConfigError):
    """Raised when configuration layers cannot be merged."""

    def __init__(self, message: str, source_layer: str = "") -> None:
        """Initialize configuration merge error."""
        self.source_layer = source_layer
        super().__init__(f"Merge error ({source_layer}): {message}")


class ConfigTypeError(ConfigError):
    """Raised when a configuration value has an unexpected type."""

    def __init__(self, field: str, expected: str, actual: str) -> None:
        """Initialize configuration type error."""
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"Type error for '{field}': expected {expected}, got {actual}",
            field=field,
        )
