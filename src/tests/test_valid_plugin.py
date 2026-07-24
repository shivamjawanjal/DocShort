"""Test plugin classes used by test_plugin_loader.py.

These are simple, minimal plugin classes used exclusively for testing
the PluginLoader's importlib-based loading mechanism.

Classes:

    - ValidPlugin: Minimal valid plugin with hello() method
    - RequiresArgPlugin: Plugin requiring constructor argument (invalid)
    - LifecyclePlugin: Plugin with initialize() and shutdown() hooks
    - HealthCheckPlugin: Plugin with health_check() hook
    - FailingShutdownPlugin: Plugin whose shutdown() raises
    - FailingInitializePlugin: Plugin whose initialize() raises
    - FailingHealthCheckPlugin: Plugin whose health_check() raises
    - AbstractPlugin: Abstract base class (not loadable)

Architecture:

    This module exists ONLY for testing.  It is NOT a real plugin.
    It must NOT be imported by any production code.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class ValidPlugin:
    """Minimal valid plugin for testing."""

    def __init__(self) -> None:
        """Initialize the plugin."""
        self._initialized = True

    def hello(self) -> str:
        """Return a greeting."""
        return "hello from ValidPlugin"


class RequiresArgPlugin:
    """Plugin requiring a constructor argument (invalid for loading)."""

    def __init__(self, name: str) -> None:
        """Initialize with required argument."""
        self.name = name


class LifecyclePlugin:
    """Plugin with lifecycle hooks for testing."""

    def __init__(self) -> None:
        """Initialize the plugin."""
        self._initialize_called = False
        self._shutdown_called = False

    def initialize(self) -> None:
        """Enable the plugin."""
        self._initialize_called = True

    def shutdown(self) -> None:
        """Unload the plugin."""
        self._shutdown_called = True


class HealthCheckPlugin:
    """Plugin with health_check hook for testing."""

    def __init__(self) -> None:
        """Initialize the plugin."""
        pass

    def health_check(self) -> dict[str, str]:
        """Return health data."""
        return {"status": "ok"}


class FailingShutdownPlugin:
    """Plugin whose shutdown() raises an exception."""

    def __init__(self) -> None:
        """Initialize the plugin."""
        pass

    def shutdown(self) -> None:
        """Fail with RuntimeError."""
        raise RuntimeError("shutdown failed intentionally")


class FailingInitializePlugin:
    """Plugin whose initialize() raises an exception."""

    def __init__(self) -> None:
        """Initialize the plugin."""
        pass

    def initialize(self) -> None:
        """Fail with RuntimeError."""
        raise RuntimeError("initialize failed intentionally")


class FailingHealthCheckPlugin:
    """Plugin whose health_check() raises an exception."""

    def __init__(self) -> None:
        """Initialize the plugin."""
        pass

    def health_check(self) -> dict[str, str]:
        """Fail with RuntimeError."""
        raise RuntimeError("health_check failed intentionally")


class AbstractPlugin(ABC):
    """Abstract base class plugin (not loadable)."""

    @abstractmethod
    def do_work(self) -> None:
        """Abstract method."""
        ...
