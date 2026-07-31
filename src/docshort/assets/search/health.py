"""Provider health metrics tracking.

Tracks operational health for each asset provider — latency, success rate,
failure count, timeout count — exposed as simple dataclasses through the
existing diagnostics system.  No new monitoring framework.

Usage::

    from docshort.assets.search.health import ProviderHealthTracker

    tracker = ProviderHealthTracker()
    tracker.record_success("pexels", 120.5)
    tracker.record_failure("unsplash", 15000.0)
    report = tracker.to_dict()
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ProviderHealthData:
    """Snapshot of a provider's operational health.

    Attributes:
        provider_name:     Provider identifier (e.g. ``"pexels"``).
        total_requests:    Total search requests issued.
        successful_requests: Requests that completed without error.
        failed_requests:   Requests that raised an exception.
        timeout_count:     Requests that exceeded the timeout.
        total_latency_ms:  Sum of all request latencies in milliseconds.
        min_latency_ms:    Fastest request in milliseconds.
        max_latency_ms:    Slowest request in milliseconds.
        last_request_time: Unix timestamp of the most recent request.
        consecutive_failures: Number of consecutive failed requests.
        is_unhealthy:      ``True`` when consecutive failures >= threshold.

    """

    provider_name: str = field()
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_count: int = 0
    total_latency_ms: float = 0.0
    min_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    last_request_time: float | None = None
    consecutive_failures: int = 0
    is_unhealthy: bool = False

    @property
    def success_rate(self) -> float:
        """Return the ratio of successful to total requests (0.0 - 1.0).

        Returns 1.0 when no requests have been made.
        """
        if self.total_requests == 0:
            return 1.0
        return self.successful_requests / self.total_requests

    @property
    def avg_latency_ms(self) -> float:
        """Return the average latency in milliseconds.

        Returns 0.0 when no requests have been made.
        """
        if self.total_requests == 0:
            return 0.0
        return self.total_latency_ms / self.total_requests

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-safe dictionary."""
        return {
            "provider_name": self.provider_name,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "timeout_count": self.timeout_count,
            "success_rate": round(self.success_rate, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "min_latency_ms": round(self.min_latency_ms, 2),
            "max_latency_ms": round(self.max_latency_ms, 2),
            "last_request_time": self.last_request_time,
            "consecutive_failures": self.consecutive_failures,
            "is_unhealthy": self.is_unhealthy,
        }


@dataclass
class _ProviderHealthState:
    """Mutable internal state for provider health tracking."""

    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_count: int = 0
    total_latency_ms: float = 0.0
    min_latency_ms: float = float("inf")
    max_latency_ms: float = 0.0
    last_request_time: float | None = None
    consecutive_failures: int = 0

    def snapshot(self, name: str, unhealthy_threshold: int) -> ProviderHealthData:
        """Create a frozen snapshot of the current state."""
        return ProviderHealthData(
            provider_name=name,
            total_requests=self.total_requests,
            successful_requests=self.successful_requests,
            failed_requests=self.failed_requests,
            timeout_count=self.timeout_count,
            total_latency_ms=self.total_latency_ms,
            min_latency_ms=self.min_latency_ms if self.min_latency_ms != float("inf") else 0.0,
            max_latency_ms=self.max_latency_ms,
            last_request_time=self.last_request_time,
            consecutive_failures=self.consecutive_failures,
            is_unhealthy=self.consecutive_failures >= unhealthy_threshold,
        )


class ProviderHealthTracker:
    """Tracks health metrics for asset providers.

    Thread-safe: all public methods are safe for concurrent access.

    Args:
        unhealthy_threshold: Number of consecutive failures before a
            provider is marked unhealthy.  Default 3.

    """

    def __init__(self, unhealthy_threshold: int = 3) -> None:
        """Initialize the health tracker.

        Args:
            unhealthy_threshold: Consecutive failures before unhealthy.

        """
        self._threshold: int = max(1, unhealthy_threshold)
        self._state: dict[str, _ProviderHealthState] = {}
        self._lock: threading.Lock = threading.Lock()

    # ------------------------------------------------------------------
    # Record methods
    # ------------------------------------------------------------------

    def record_success(
        self,
        provider_name: str,
        latency_ms: float = 0.0,
    ) -> None:
        """Record a successful search for *provider_name*.

        Args:
            provider_name: Provider identifier.
            latency_ms:    Request duration in milliseconds.

        """
        with self._lock:
            state = self._get_state(provider_name)
            state.total_requests += 1
            state.successful_requests += 1
            state.total_latency_ms += latency_ms
            state.min_latency_ms = min(state.min_latency_ms, latency_ms)
            state.max_latency_ms = max(state.max_latency_ms, latency_ms)
            state.last_request_time = time.time()
            state.consecutive_failures = 0

    def record_failure(
        self,
        provider_name: str,
        latency_ms: float = 0.0,
        is_timeout: bool = False,
    ) -> None:
        """Record a failed search for *provider_name*.

        Args:
            provider_name: Provider identifier.
            latency_ms:    Request duration in milliseconds.
            is_timeout:    Whether the failure was due to timeout.

        """
        with self._lock:
            state = self._get_state(provider_name)
            state.total_requests += 1
            state.failed_requests += 1
            state.total_latency_ms += latency_ms
            state.min_latency_ms = min(state.min_latency_ms, latency_ms)
            state.max_latency_ms = max(state.max_latency_ms, latency_ms)
            state.last_request_time = time.time()
            state.consecutive_failures += 1
            if is_timeout:
                state.timeout_count += 1

    # ------------------------------------------------------------------
    # Query methods
    # ------------------------------------------------------------------

    def get_health(self, provider_name: str) -> ProviderHealthData:
        """Return the current health snapshot for *provider_name*.

        If the provider has no recorded data, returns a zero-initialised
        snapshot (``is_unhealthy=False``).
        """
        with self._lock:
            state = self._state.get(provider_name)
            if state is None:
                return ProviderHealthData(provider_name=provider_name)
            return state.snapshot(provider_name, self._threshold)

    def get_all_health(self) -> dict[str, ProviderHealthData]:
        """Return a dict of all tracked provider health snapshots.

        Returns:
            Dict mapping provider name to its health snapshot.

        """
        with self._lock:
            return {
                name: state.snapshot(name, self._threshold) for name, state in self._state.items()
            }

    def is_healthy(self, provider_name: str) -> bool:
        """Return ``True`` if *provider_name* is healthy.

        Providers with no recorded data are considered healthy.
        """
        with self._lock:
            state = self._state.get(provider_name)
            if state is None:
                return True
            return state.consecutive_failures < self._threshold

    def healthy_providers(self, names: list[str]) -> list[str]:
        """Filter *names* to only those that are currently healthy.

        Args:
            names: List of provider names to filter.

        Returns:
            Subset of *names* in original order, excluding unhealthy ones.

        """
        return [n for n in names if self.is_healthy(n)]

    def reset(self, provider_name: str) -> None:
        """Reset health data for *provider_name*."""
        with self._lock:
            self._state.pop(provider_name, None)

    def reset_all(self) -> None:
        """Reset all health data."""
        with self._lock:
            self._state.clear()

    # ------------------------------------------------------------------
    # Diagnostics export
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return all health data as a JSON-safe dict for diagnostics.

        Returns:
            Dict of ``{provider_name: {health_field: value}}``.

        """
        return {name: data.to_dict() for name, data in self.get_all_health().items()}

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _get_state(self, name: str) -> _ProviderHealthState:
        """Get or create the mutable state for *name*."""
        if name not in self._state:
            self._state[name] = _ProviderHealthState()
        return self._state[name]
