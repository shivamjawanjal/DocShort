"""Base types for Renderer provider implementations.

This module defines shared configuration and base types used by
concrete provider implementations.  It has **exactly one
responsibility**: providing configuration types for providers.

Design:

    - ``RustProviderConfig`` is a frozen dataclass holding
      subprocess execution parameters.
    - No rendering logic, no subprocess calls, no AITL parsing.

Public API:

    - ``RustProviderConfig`` -- configuration for Rust subprocess
    - ``DEFAULT_EXECUTABLE_NAME`` -- default executable name
    - ``DEFAULT_TIMEOUT_SECONDS`` -- default timeout
    - ``DEFAULT_VERSION_FLAG`` -- default version CLI flag
    - ``DEFAULT_HEALTH_FLAG`` -- default health CLI flag
    - ``DEFAULT_RENDER_FLAG`` -- default render CLI flag
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# ---------------------------------------------------------------------------
# Default constants
# ---------------------------------------------------------------------------

DEFAULT_EXECUTABLE_NAME: str = "docshort-renderer"
"""Default name of the Rust renderer executable."""

DEFAULT_TIMEOUT_SECONDS: float = 600.0
"""Default subprocess timeout (10 minutes)."""

DEFAULT_VERSION_FLAG: str = "--version"
"""CLI flag for version detection."""

DEFAULT_HEALTH_FLAG: str = "--health"
"""CLI flag for health check."""

DEFAULT_RENDER_FLAG: str = "--render"
"""CLI flag for rendering mode."""


# ---------------------------------------------------------------------------
# RustProviderConfig
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RustProviderConfig:
    """Configuration for the Rust Renderer subprocess provider.

    Attributes:
        executable_path: Explicit path to the Rust renderer
            executable.  When ``None``, the provider will attempt
            to discover the executable on ``PATH`` or in known
            locations.
        timeout_seconds: Maximum seconds to wait for subprocess
            completion.  Must be > 0.
        render_timeout_seconds: Timeout for render operations
            specifically.  Must be > 0.
        search_paths: Additional directories to search for the
            executable when ``executable_path`` is ``None``.
        version_flag: CLI flag for version detection.
        health_flag: CLI flag for health check.
        render_flag: CLI flag for rendering mode.
        validate_flag: CLI flag for validation mode.
        inspect_flag: CLI flag for inspection mode.
        verbose: Enable verbose logging in subprocess.
        trace: Enable trace logging in subprocess.
        max_recovery_attempts: Maximum automatic recovery attempts.
            Must be >= 0.

    Raises:
        ValueError: If constraints are violated.

    """

    executable_path: str | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    render_timeout_seconds: float = 1800.0
    search_paths: tuple[Path, ...] = ()
    version_flag: str = DEFAULT_VERSION_FLAG
    health_flag: str = DEFAULT_HEALTH_FLAG
    render_flag: str = DEFAULT_RENDER_FLAG
    validate_flag: str = "--validate"
    inspect_flag: str = "--inspect"
    verbose: bool = False
    trace: bool = False
    max_recovery_attempts: int = 2

    def __post_init__(self) -> None:
        """Validate configuration constraints."""
        if self.timeout_seconds <= 0:
            raise ValueError(
                f"RustProviderConfig.timeout_seconds must be > 0, got {self.timeout_seconds}.",
            )
        if self.render_timeout_seconds <= 0:
            raise ValueError(
                f"RustProviderConfig.render_timeout_seconds must be > 0, "
                f"got {self.render_timeout_seconds}.",
            )
        if self.max_recovery_attempts < 0:
            raise ValueError(
                f"RustProviderConfig.max_recovery_attempts must be >= 0, "
                f"got {self.max_recovery_attempts}.",
            )

    def to_dict(self) -> dict[str, object]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all configuration fields.

        """
        result: dict[str, object] = {
            "timeout_seconds": self.timeout_seconds,
            "render_timeout_seconds": self.render_timeout_seconds,
            "version_flag": self.version_flag,
            "health_flag": self.health_flag,
            "render_flag": self.render_flag,
            "validate_flag": self.validate_flag,
            "inspect_flag": self.inspect_flag,
            "verbose": self.verbose,
            "trace": self.trace,
            "max_recovery_attempts": self.max_recovery_attempts,
        }
        if self.executable_path is not None:
            result["executable_path"] = self.executable_path
        if self.search_paths:
            result["search_paths"] = [str(p) for p in self.search_paths]
        return result
