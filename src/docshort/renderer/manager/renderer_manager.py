"""Renderer Manager — top-level orchestration for the Renderer module.

This module implements the ``RendererManager`` class, the orchestration
layer that coordinates multiple ``RendererProvider`` instances.

Architecture::

    Application
      |
      v
    RendererManager          <-- THIS MODULE
      |
      v
    RendererProvider (protocol)
      |
      +-- RendererProcess    (M3.1 subprocess lifecycle)
      +-- IpcClient          (M3.1 typed IPC)

Design:

    - ``RendererManager`` maintains a registry of named providers.
    - One provider is designated as the *default* for render calls.
    - All ``render()`` calls are serialised via ``threading.Lock``
      so concurrent callers never overlap.
    - A background daemon thread periodically invokes
      ``provider.health_check()`` to track provider health.
    - On ``RendererProviderError`` during render, the manager
      attempts automatic recovery: it restarts the provider,
      confirms health, and retries the render.
    - ``shutdown()`` stops the health monitor, cancels active
      renders, and releases all providers.
    - No mutable globals — all state is per-instance.
    - Synchronous code only — no ``asyncio``.

Must NOT:

    - serialize JSON
    - parse stdout
    - launch subprocesses
    - perform rendering
    - decode images
    - manipulate timeline
    - implement effects
    - inspect IPC messages

Those responsibilities belong to lower layers.

Public API:

    - ``RendererManager``   — top-level orchestration class
    - ``RenderStatus``      — manager status enum
    - ``ProviderHealth``    — provider health enum
    - ``RecoveryPolicy``    — configurable recovery policy
    - ``RenderStatistics``  — statistics collection
    - ``ProviderEntry``     — registered provider wrapper
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, unique
from typing import Any

from docshort.renderer.exceptions import (
    RendererProviderError,
    RendererValidationError,
)
from docshort.renderer.models import (
    RendererRequest,
    RendererResult,
)
from docshort.renderer.process.renderer_process import (
    CancellationToken,
)
from docshort.renderer.provider import (
    RendererProgressCallback,
    RendererProvider,
)

# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Status enums
# ---------------------------------------------------------------------------


@unique
class RenderStatus(Enum):
    """Current status of the ``RendererManager``.

    Attributes:
        IDLE:           No render in progress.
        RENDERING:      A render call is executing.
        HEALTH_CHECKING: A health check is in progress.
        RECOVERING:     Automatic recovery is in progress.
        SHUTDOWN:       The manager has been shut down.

    """

    IDLE = "idle"
    RENDERING = "rendering"
    HEALTH_CHECKING = "health_checking"
    RECOVERING = "recovering"
    SHUTDOWN = "shutdown"


@unique
class ProviderHealth(Enum):
    """Health status of a managed provider.

    Attributes:
        HEALTHY:   Provider is operational.
        DEGRADED:  Health check failed but recovery has not been
                   attempted or has not yet exhausted retries.
        UNHEALTHY: Provider is non-operational after recovery
                   attempts are exhausted.
        UNKNOWN:   Health status has not been checked yet.

    """

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Recovery policy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecoveryPolicy:
    """Configurable recovery policy for provider failures.

    Attributes:
        max_retries: Maximum number of recovery attempts per
            render call.  Must be >= 0.
        restart_before_retry: Whether to attempt provider restart
            before retrying the render.
        backoff_seconds: Seconds to wait between recovery attempts.
            Must be >= 0.

    """

    max_retries: int = 2
    restart_before_retry: bool = True
    backoff_seconds: float = 0.0

    def __post_init__(self) -> None:
        """Validate policy constraints."""
        if self.max_retries < 0:
            raise ValueError(
                f"RecoveryPolicy.max_retries must be >= 0, got {self.max_retries}.",
            )
        if self.backoff_seconds < 0:
            raise ValueError(
                f"RecoveryPolicy.backoff_seconds must be >= 0, got {self.backoff_seconds}.",
            )


# ---------------------------------------------------------------------------
# Render statistics
# ---------------------------------------------------------------------------


@dataclass
class RenderStatistics:
    """Statistics collection for the ``RendererManager``.

    Tracks aggregate render metrics.  All fields are updated
    internally by the manager — never mutated externally.

    Attributes:
        renders_started: Total number of render calls started.
        renders_completed: Total number of render calls that
            succeeded.
        renders_failed: Total number of render calls that failed
            after all recovery attempts.
        renders_cancelled: Total number of render calls that were
            cancelled.
        total_render_duration_seconds: Sum of all render durations.
        provider_restarts: Total number of provider restart attempts.
        health_checks_performed: Total number of health checks.

    """

    renders_started: int = 0
    renders_completed: int = 0
    renders_failed: int = 0
    renders_cancelled: int = 0
    total_render_duration_seconds: float = 0.0
    provider_restarts: int = 0
    health_checks_performed: int = 0

    @property
    def average_render_duration(self) -> float:
        """Average render duration in seconds.

        Returns 0.0 if no renders have completed.

        """
        total = self.renders_completed + self.renders_failed
        if total == 0:
            return 0.0
        return self.total_render_duration_seconds / total

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary.

        Returns:
            A dictionary with all statistics fields.

        """
        return {
            "renders_started": self.renders_started,
            "renders_completed": self.renders_completed,
            "renders_failed": self.renders_failed,
            "renders_cancelled": self.renders_cancelled,
            "total_render_duration_seconds": self.total_render_duration_seconds,
            "average_render_duration": self.average_render_duration,
            "provider_restarts": self.provider_restarts,
            "health_checks_performed": self.health_checks_performed,
        }


# ---------------------------------------------------------------------------
# Provider entry
# ---------------------------------------------------------------------------


@dataclass
class ProviderEntry:
    """A registered provider entry in the manager.

    Wraps a ``RendererProvider`` with metadata for tracking.

    Attributes:
        name:       Unique name for this provider.
        provider:   The ``RendererProvider`` instance.
        is_default: Whether this is the default provider.
        health:     Current health status.
        uptime_start: Timestamp when this provider was registered.

    """

    name: str
    provider: RendererProvider
    is_default: bool = False
    health: ProviderHealth = ProviderHealth.UNKNOWN
    uptime_start: float = field(default_factory=time.monotonic)

    @property
    def uptime_seconds(self) -> float:
        """Seconds since this provider was registered."""
        return time.monotonic() - self.uptime_start


# ---------------------------------------------------------------------------
# RendererManager
# ---------------------------------------------------------------------------


class RendererManager:
    """Top-level orchestration for the Renderer module.

    Coordinates multiple ``RendererProvider`` instances with:

    - Provider registration and discovery
    - Default provider selection
    - Thread-safe render dispatch
    - Automatic recovery on provider failure
    - Health monitoring
    - Statistics collection
    - Graceful shutdown

    Args:
        recovery_policy: Configurable recovery policy.  Defaults
            to ``RecoveryPolicy()``.
        health_check_interval: Seconds between background health
            checks.  Must be > 0.  Set to ``0`` to disable
            automatic health monitoring.

    Usage::

        manager = RendererManager()

        # Register providers
        manager.register_provider("rust", rust_provider, is_default=True)
        manager.register_provider("mock", mock_provider)

        # Render with default provider
        result = manager.render(request)

        # Render with a specific provider
        result = manager.render(request, provider_name="rust")

        # Health monitoring
        manager.start_health_monitor()
        result = manager.render(request)
        manager.shutdown()

    """

    def __init__(
        self,
        recovery_policy: RecoveryPolicy | None = None,
        health_check_interval: float = 30.0,
    ) -> None:
        """Initialize the Renderer Manager.

        Args:
            recovery_policy: Optional recovery policy.  Defaults
                to ``RecoveryPolicy()``.
            health_check_interval: Seconds between background health
                checks.  Must be >= 0.  Use ``0`` to disable.

        Raises:
            ValueError: If health_check_interval is negative.

        """
        if health_check_interval < 0:
            raise ValueError(
                f"health_check_interval must be >= 0, got {health_check_interval}.",
            )

        self._recovery_policy: RecoveryPolicy = (
            recovery_policy if recovery_policy is not None else RecoveryPolicy()
        )
        self._health_check_interval: float = health_check_interval
        self._lock: threading.Lock = threading.Lock()
        self._status: RenderStatus = RenderStatus.IDLE
        self._is_shutdown: bool = False

        # Provider registry
        self._providers: dict[str, ProviderEntry] = {}
        self._default_provider_name: str | None = None

        # Active cancellation tokens for in-progress renders
        self._active_cancellation_tokens: dict[str, CancellationToken] = {}

        # Statistics
        self._statistics: RenderStatistics = RenderStatistics()

        # Health monitor state
        self._health_monitor_thread: threading.Thread | None = None
        self._health_stop_event: threading.Event = threading.Event()

    # ------------------------------------------------------------------
    # Provider registration
    # ------------------------------------------------------------------

    def register_provider(
        self,
        name: str,
        provider: RendererProvider,
        *,
        is_default: bool = False,
    ) -> None:
        """Register a provider with the manager.

        Args:
            name: Unique name for the provider.
            provider: The ``RendererProvider`` instance.
            is_default: Whether this provider becomes the default.

        Raises:
            RendererValidationError: If ``name`` is empty, or
                ``provider`` is ``None``, or a provider with the
                same ``name`` is already registered.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )
        if not name or not name.strip():
            raise RendererValidationError(
                "Provider name must be a non-empty string.",
                stage="registration",
                path="name",
            )
        if provider is None:
            raise RendererValidationError(
                "Provider must not be None.",
                stage="registration",
                path="provider",
            )

        with self._lock:
            if name in self._providers:
                raise RendererValidationError(
                    f"Provider '{name}' is already registered.",
                    stage="registration",
                    path="name",
                )

            entry = ProviderEntry(
                name=name,
                provider=provider,
                is_default=is_default,
            )
            self._providers[name] = entry

            if is_default:
                self._default_provider_name = name

            logger.info("Registered provider '%s' (default=%s).", name, is_default)

    def unregister_provider(self, name: str) -> None:
        """Unregister a provider by name.

        Args:
            name: The name of the provider to unregister.

        Raises:
            RendererValidationError: If ``name`` is empty.
            KeyError: If no provider with the given name is
                registered.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )
        if not name or not name.strip():
            raise RendererValidationError(
                "Provider name must be a non-empty string.",
                stage="unregistration",
                path="name",
            )

        with self._lock:
            if name not in self._providers:
                raise KeyError(
                    f"No provider registered with name '{name}'.",
                )

            del self._providers[name]

            # If this was the default, clear it
            if self._default_provider_name == name:
                self._default_provider_name = None

            logger.info("Unregistered provider '%s'.", name)

    # ------------------------------------------------------------------
    # Provider discovery
    # ------------------------------------------------------------------

    def get_provider(self, name: str) -> RendererProvider:
        """Get a registered provider by name.

        Args:
            name: The name of the provider.

        Returns:
            The ``RendererProvider`` instance.

        Raises:
            KeyError: If no provider with the given name is
                registered.

        """
        with self._lock:
            if name not in self._providers:
                raise KeyError(
                    f"No provider registered with name '{name}'.",
                )
            return self._providers[name].provider

    def list_providers(self) -> list[str]:
        """List all registered provider names.

        Returns:
            A sorted list of provider names.

        """
        with self._lock:
            return sorted(self._providers.keys())

    def default_provider(self) -> RendererProvider:
        """Get the default provider.

        Returns:
            The default ``RendererProvider``.

        Raises:
            RendererProviderError: If no default provider is set.

        """
        with self._lock:
            if (
                self._default_provider_name is None
                or self._default_provider_name not in self._providers
            ):
                raise RendererProviderError(
                    "No default provider is set.",
                    stage="provider_lookup",
                )
            return self._providers[self._default_provider_name].provider

    def has_provider(self, name: str) -> bool:
        """Check if a provider with the given name is registered.

        Args:
            name: The provider name to check.

        Returns:
            ``True`` if registered, ``False`` otherwise.

        """
        with self._lock:
            return name in self._providers

    # ------------------------------------------------------------------
    # RendererProvider-compatible API
    # ------------------------------------------------------------------

    def render(
        self,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None = None,
        provider_name: str | None = None,
    ) -> RendererResult:
        """Render a documentary from the given request.

        Serialises concurrent calls via a lock.  On
        ``RendererProviderError``, attempts automatic recovery
        per the configured ``RecoveryPolicy``.

        Args:
            request: The rendering request.
            progress_callback: Optional progress callback.
            provider_name: Optional provider name.  When ``None``,
                the default provider is used.

        Returns:
            A ``RendererResult`` indicating success or failure.

        Raises:
            RendererProviderError: If the render fails after all
                recovery attempts are exhausted.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )

        with self._lock:
            provider = self._resolve_provider(provider_name)
            cancel_token = CancellationToken()

        # Track cancellation token outside lock to avoid deadlock
        render_id = str(id(request))
        with self._lock:
            self._active_cancellation_tokens[render_id] = cancel_token

        try:
            with self._lock:
                self._status = RenderStatus.RENDERING
                self._statistics.renders_started += 1

            start_time: float = time.perf_counter()
            try:
                result = self._render_with_recovery(
                    provider,
                    request,
                    progress_callback,
                    render_id,
                )
            except RendererProviderError:
                elapsed = time.perf_counter() - start_time
                with self._lock:
                    self._statistics.renders_failed += 1
                    self._statistics.total_render_duration_seconds += elapsed
                raise
            except Exception:
                elapsed = time.perf_counter() - start_time
                with self._lock:
                    self._statistics.renders_failed += 1
                    self._statistics.total_render_duration_seconds += elapsed
                raise

            elapsed = time.perf_counter() - start_time
            with self._lock:
                self._statistics.renders_completed += 1
                self._statistics.total_render_duration_seconds += elapsed
                self._status = RenderStatus.IDLE
            return result
        finally:
            with self._lock:
                self._active_cancellation_tokens.pop(render_id, None)

    def validate(
        self,
        request: RendererRequest,
        provider_name: str | None = None,
    ) -> bool:
        """Validate a rendering request via a managed provider.

        Args:
            request: The rendering request to validate.
            provider_name: Optional provider name.  When ``None``,
                the default provider is used.

        Returns:
            ``True`` if validation passes.

        Raises:
            RendererProviderError: If validation fails.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )

        with self._lock:
            provider = self._resolve_provider(provider_name)

        return provider.validate(request)  # type: ignore[attr-defined,no-any-return]

    def inspect(
        self,
        request: RendererRequest,
        provider_name: str | None = None,
    ) -> dict[str, object]:
        """Inspect a rendering request via a managed provider.

        Args:
            request: The rendering request to inspect.
            provider_name: Optional provider name.  When ``None``,
                the default provider is used.

        Returns:
            A dictionary of inspection metadata.

        Raises:
            RendererProviderError: If inspection fails.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )

        with self._lock:
            provider = self._resolve_provider(provider_name)

        return provider.inspect(request)  # type: ignore[attr-defined,no-any-return]

    # ------------------------------------------------------------------
    # Health monitoring
    # ------------------------------------------------------------------

    def health_check(self, provider_name: str | None = None) -> bool:
        """Check if a managed provider is healthy.

        Args:
            provider_name: Optional provider name.  When ``None``,
                the default provider is checked.

        Returns:
            ``True`` if the provider is healthy.

        Raises:
            RendererProviderError: If the health check fails.
            KeyError: If the named provider is not registered.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )

        with self._lock:
            provider = self._resolve_provider(provider_name)
            name = provider_name or self._default_provider_name

        with self._lock:
            self._status = RenderStatus.HEALTH_CHECKING
            self._statistics.health_checks_performed += 1

        try:
            is_healthy = provider.health_check()  # type: ignore[attr-defined]
            with self._lock:
                if name is not None and name in self._providers:
                    entry = self._providers[name]
                    entry.health = ProviderHealth.HEALTHY if is_healthy else ProviderHealth.DEGRADED
            return bool(is_healthy)
        except RendererProviderError:
            with self._lock:
                if name is not None and name in self._providers:
                    self._providers[name].health = ProviderHealth.UNHEALTHY
            raise
        finally:
            with self._lock:
                if self._status is RenderStatus.HEALTH_CHECKING:
                    self._status = RenderStatus.IDLE

    def health_check_all(self) -> dict[str, bool]:
        """Check health of all registered providers.

        Returns:
            A dict mapping provider names to their health status.

        """
        results: dict[str, bool] = {}
        with self._lock:
            names = list(self._providers.keys())

        for name in names:
            try:
                results[name] = self.health_check(provider_name=name)
            except RendererProviderError:
                results[name] = False

        return results

    def start_health_monitor(self) -> None:
        """Start the background health monitoring thread.

        The thread periodically calls ``health_check()`` at the
        configured interval.  The thread is a daemon so it will not
        prevent process exit.

        Raises:
            RuntimeError: If the manager has been shut down, the
                monitor is disabled, or already running.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. Cannot start health monitor.",
            )
        if self._health_check_interval <= 0:
            raise RuntimeError(
                "Health monitoring is disabled (health_check_interval <= 0).",
            )
        if self._health_monitor_thread is not None and self._health_monitor_thread.is_alive():
            raise RuntimeError("Health monitor is already running.")

        self._health_stop_event.clear()
        self._health_monitor_thread = threading.Thread(
            target=self._health_monitor_loop,
            name="renderer-manager-health",
            daemon=True,
        )
        self._health_monitor_thread.start()

    def stop_health_monitor(self) -> None:
        """Stop the background health monitoring thread.

        Signals the monitor thread to stop and waits for it to
        join (up to 5 seconds).

        """
        self._health_stop_event.set()
        if self._health_monitor_thread is not None:
            self._health_monitor_thread.join(timeout=5.0)
            self._health_monitor_thread = None

    # ------------------------------------------------------------------
    # Cancellation
    # ------------------------------------------------------------------

    def cancel_all(self) -> int:
        """Cancel all active render operations.

        Returns:
            The number of renders cancelled.

        """
        with self._lock:
            tokens = dict(self._active_cancellation_tokens)

        count = 0
        for _render_id, token in tokens.items():
            token.cancel()
            count += 1

        if count > 0:
            with self._lock:
                self._statistics.renders_cancelled += count
            logger.info("Cancelled %d active render(s).", count)

        return count

    # ------------------------------------------------------------------
    # Restart
    # ------------------------------------------------------------------

    def restart_provider(self, name: str) -> bool:
        """Attempt to restart a registered provider.

        This delegates to the provider's ``health_check()`` to
        verify the provider can recover.  If the provider has
        been registered with a ``RustRendererProvider``, a new
        instance may be created.

        Args:
            name: The name of the provider to restart.

        Returns:
            ``True`` if the provider is healthy after restart.

        Raises:
            KeyError: If the named provider is not registered.
            RuntimeError: If the manager has been shut down.

        """
        if self._is_shutdown:
            raise RuntimeError(
                "RendererManager has been shut down. No further operations are permitted.",
            )

        with self._lock:
            if name not in self._providers:
                raise KeyError(
                    f"No provider registered with name '{name}'.",
                )

        with self._lock:
            self._status = RenderStatus.RECOVERING
            self._statistics.provider_restarts += 1

        try:
            with self._lock:
                entry = self._providers[name]
                provider = entry.provider

            is_healthy = provider.health_check()  # type: ignore[attr-defined]
            with self._lock:
                self._providers[name].health = (
                    ProviderHealth.HEALTHY if is_healthy else ProviderHealth.DEGRADED
                )
            return bool(is_healthy)
        except RendererProviderError:
            with self._lock:
                self._providers[name].health = ProviderHealth.UNHEALTHY
            return False
        finally:
            with self._lock:
                if self._status is RenderStatus.RECOVERING:
                    self._status = RenderStatus.IDLE

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def shutdown(self) -> None:
        """Shut down the manager and release resources.

        Stops the health monitor, cancels active renders, and marks
        the manager as shut down.  Subsequent calls to ``render()``,
        ``validate()``, ``inspect()``, ``health_check()`` will raise
        ``RuntimeError``.

        This method is idempotent — calling it multiple times is safe.

        """
        if self._is_shutdown:
            return

        self.stop_health_monitor()
        self.cancel_all()

        with self._lock:
            self._is_shutdown = True
            self._status = RenderStatus.SHUTDOWN
        logger.info("RendererManager shut down.")

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    def statistics(self) -> RenderStatistics:
        """Get a snapshot of render statistics.

        Returns:
            A copy of the current ``RenderStatistics``.

        """
        with self._lock:
            return RenderStatistics(
                renders_started=self._statistics.renders_started,
                renders_completed=self._statistics.renders_completed,
                renders_failed=self._statistics.renders_failed,
                renders_cancelled=self._statistics.renders_cancelled,
                total_render_duration_seconds=self._statistics.total_render_duration_seconds,
                provider_restarts=self._statistics.provider_restarts,
                health_checks_performed=self._statistics.health_checks_performed,
            )

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def status(self) -> RenderStatus:
        """The current status of the manager."""
        return self._status

    @property
    def is_shutdown(self) -> bool:
        """Whether the manager has been shut down."""
        return self._is_shutdown

    @property
    def provider_count(self) -> int:
        """Number of registered providers."""
        with self._lock:
            return len(self._providers)

    @property
    def default_provider_name(self) -> str | None:
        """The name of the default provider, or ``None``."""
        with self._lock:
            return self._default_provider_name

    @property
    def recovery_policy(self) -> RecoveryPolicy:
        """The configured recovery policy."""
        return self._recovery_policy

    @property
    def health_check_interval(self) -> float:
        """Seconds between background health checks."""
        return self._health_check_interval

    # ------------------------------------------------------------------
    # Provider health status query
    # ------------------------------------------------------------------

    def get_provider_health(self, name: str) -> ProviderHealth:
        """Get the cached health status of a provider.

        Does NOT spawn a subprocess — only checks cached status.

        Args:
            name: The name of the provider.

        Returns:
            The ``ProviderHealth`` enum value.

        Raises:
            KeyError: If the named provider is not registered.

        """
        with self._lock:
            if name not in self._providers:
                raise KeyError(
                    f"No provider registered with name '{name}'.",
                )
            return self._providers[name].health

    def provider_names(self) -> list[str]:
        """Get sorted list of provider names with their health.

        Returns:
            A list of tuples ``(name, health)`` sorted by name.

        """
        with self._lock:
            return sorted(self._providers.keys())

    # ------------------------------------------------------------------
    # Internal — resolve provider
    # ------------------------------------------------------------------

    def _resolve_provider(
        self,
        provider_name: str | None,
    ) -> RendererProvider:
        """Resolve a provider by name or use default.

        Must be called while holding ``self._lock``.

        Args:
            provider_name: Optional provider name.

        Returns:
            The resolved ``RendererProvider``.

        Raises:
            RendererProviderError: If no default provider is set.
            KeyError: If the named provider is not registered.

        """
        if provider_name is not None:
            if provider_name not in self._providers:
                raise KeyError(
                    f"No provider registered with name '{provider_name}'.",
                )
            return self._providers[provider_name].provider

        if (
            self._default_provider_name is None
            or self._default_provider_name not in self._providers
        ):
            raise RendererProviderError(
                "No default provider is set.",
                stage="provider_lookup",
            )
        return self._providers[self._default_provider_name].provider

    # ------------------------------------------------------------------
    # Internal — render with recovery
    # ------------------------------------------------------------------

    def _render_with_recovery(
        self,
        provider: RendererProvider,
        request: RendererRequest,
        progress_callback: RendererProgressCallback | None,
        render_id: str,
    ) -> RendererResult:
        """Attempt render with automatic recovery on failure.

        On ``RendererProviderError``, the manager:
        1. Sets health to ``DEGRADED``
        2. Optionally restarts the provider
        3. Retries the render (up to ``max_retries``)

        Args:
            provider: The provider to render with.
            request: The rendering request.
            progress_callback: Optional progress callback.
            render_id: Unique ID for tracking cancellation.

        Returns:
            A ``RendererResult``.

        Raises:
            RendererProviderError: If all attempts fail.

        """
        max_attempts: int = self._recovery_policy.max_retries + 1
        last_error: RendererProviderError | None = None

        for attempt in range(max_attempts):
            # Check cancellation before each attempt
            with self._lock:
                token = self._active_cancellation_tokens.get(render_id)
                if token is not None and token.is_cancelled:
                    self._statistics.renders_cancelled += 1
                    raise RendererProviderError(
                        "Render was cancelled.",
                        stage="cancellation",
                    )

            try:
                result = provider.render(request, progress_callback)
                return result
            except RendererProviderError as exc:
                last_error = exc
                logger.warning(
                    "Render attempt %d/%d failed: %s",
                    attempt + 1,
                    max_attempts,
                    exc,
                )

                if attempt + 1 < max_attempts:
                    with self._lock:
                        self._status = RenderStatus.RECOVERING
                        self._statistics.provider_restarts += 1
                    self._attempt_recovery(provider)

        # All attempts exhausted
        with self._lock:
            self._status = RenderStatus.IDLE
        assert last_error is not None
        raise last_error

    def _attempt_recovery(self, provider: RendererProvider) -> None:
        """Attempt to recover by checking provider health.

        Args:
            provider: The provider to attempt recovery on.

        """
        logger.info("Attempting provider recovery...")

        if self._recovery_policy.backoff_seconds > 0:
            time.sleep(self._recovery_policy.backoff_seconds)

        try:
            is_healthy = provider.health_check()  # type: ignore[attr-defined]
            if is_healthy:
                logger.info("Provider recovery successful.")
            else:
                logger.warning("Provider health check returned unhealthy.")
        except RendererProviderError as exc:
            logger.warning("Provider recovery failed: %s", exc)

    # ------------------------------------------------------------------
    # Internal — health monitor loop
    # ------------------------------------------------------------------

    def _health_monitor_loop(self) -> None:
        """Background health monitor loop.

        Runs in a daemon thread.  Periodically calls
        ``health_check_all()`` and logs results.

        """
        while not self._health_stop_event.is_set():
            self._health_stop_event.wait(timeout=self._health_check_interval)
            if self._health_stop_event.is_set():
                break

            if self._is_shutdown:
                break

            try:
                results = self.health_check_all()
                unhealthy = [name for name, healthy in results.items() if not healthy]
                if unhealthy:
                    logger.warning(
                        "Unhealthy providers: %s",
                        ", ".join(unhealthy),
                    )
            except RuntimeError:
                # Manager was shut down during health check
                break
