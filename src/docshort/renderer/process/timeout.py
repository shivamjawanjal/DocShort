"""Timeout configuration for subprocess operations.

This module defines ``TimeoutConfig``, a frozen dataclass holding
timeout values for different subprocess operations.

Architecture
------------

- Pure configuration — no logic, no side effects.
- Frozen dataclass (immutable).

Public API
----------

- ``TimeoutConfig`` — timeout configuration
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TimeoutConfig:
    """Timeout configuration for subprocess operations.

    Attributes:
        render_seconds:        Maximum seconds for a render operation.
        health_check_seconds:  Maximum seconds for a health check.
        version_seconds:       Maximum seconds for version detection.
        shutdown_grace_seconds: Seconds to wait for graceful shutdown
            before escalating to SIGKILL.

    Raises:
        ValueError: If any value is <= 0.

    """

    render_seconds: float = 1800.0
    health_check_seconds: float = 30.0
    version_seconds: float = 10.0
    shutdown_grace_seconds: float = 5.0

    def __post_init__(self) -> None:
        """Validate timeout values."""
        if self.render_seconds <= 0:
            raise ValueError(
                f"TimeoutConfig.render_seconds must be > 0, got {self.render_seconds}.",
            )
        if self.health_check_seconds <= 0:
            raise ValueError(
                f"TimeoutConfig.health_check_seconds must be > 0, got {self.health_check_seconds}.",
            )
        if self.version_seconds <= 0:
            raise ValueError(
                f"TimeoutConfig.version_seconds must be > 0, got {self.version_seconds}.",
            )
        if self.shutdown_grace_seconds <= 0:
            raise ValueError(
                f"TimeoutConfig.shutdown_grace_seconds must be > 0, "
                f"got {self.shutdown_grace_seconds}.",
            )
