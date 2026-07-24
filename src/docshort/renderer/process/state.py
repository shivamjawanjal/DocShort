"""Process lifecycle state machine for the Rust renderer.

This module defines the ``ProcessState`` enum and the transition
table governing the ``RendererProcess`` lifecycle.

State machine::

    UNINITIALIZED → STARTING → HEALTHY → RENDERING → COMPLETED → HEALTHY
    HEALTHY → SHUTTING_DOWN → TERMINATED
    HEALTHY → FAILED → RESTARTING → HEALTHY

Invalid transitions raise ``RuntimeError``.

Architecture
------------

- The ``ProcessState`` enum is a plain ``enum.Enum``.
- The ``_TRANSITIONS`` table is a module-level constant (frozen).
- ``validate_transition()`` is a pure function — no side effects.

Public API
----------

- ``ProcessState``           — lifecycle state enum
- ``validate_transition()``  — validate a state transition
- ``is_terminal()``          — check if a state is terminal
"""

from __future__ import annotations

from enum import Enum, unique

# ---------------------------------------------------------------------------
# State enum
# ---------------------------------------------------------------------------


@unique
class ProcessState(Enum):
    """Lifecycle states for ``RendererProcess``.

    Attributes:
        UNINITIALIZED: Process object created but not started.
        STARTING:      Subprocess spawned, waiting for readiness.
        HEALTHY:       Subprocess running and ready for commands.
        RENDERING:     Subprocess actively rendering.
        COMPLETED:     Render finished successfully (→ HEALTHY).
        FAILED:        Subprocess failed or crashed.
        RESTARTING:    Attempting to restart a failed process.
        SHUTTING_DOWN: Graceful shutdown in progress.
        TERMINATED:    Process fully terminated.

    """

    UNINITIALIZED = "uninitialized"
    STARTING = "starting"
    HEALTHY = "healthy"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"
    RESTARTING = "restarting"
    SHUTTING_DOWN = "shutting_down"
    TERMINATED = "terminated"


# ---------------------------------------------------------------------------
# Transition table
# ---------------------------------------------------------------------------

_TRANSITIONS: dict[ProcessState, set[ProcessState]] = {
    ProcessState.UNINITIALIZED: {ProcessState.STARTING},
    ProcessState.STARTING: {ProcessState.HEALTHY, ProcessState.FAILED},
    ProcessState.HEALTHY: {
        ProcessState.RENDERING,
        ProcessState.SHUTTING_DOWN,
        ProcessState.FAILED,
    },
    ProcessState.RENDERING: {ProcessState.COMPLETED, ProcessState.FAILED},
    ProcessState.COMPLETED: {ProcessState.HEALTHY},
    ProcessState.FAILED: {ProcessState.RESTARTING},
    ProcessState.RESTARTING: {ProcessState.HEALTHY, ProcessState.FAILED},
    ProcessState.SHUTTING_DOWN: {ProcessState.TERMINATED},
    ProcessState.TERMINATED: set(),
}
"""Map of source state → set of allowed destination states."""


# ---------------------------------------------------------------------------
# Terminal states
# ---------------------------------------------------------------------------

_TERMINAL_STATES: frozenset[ProcessState] = frozenset(
    {ProcessState.TERMINATED},
)
"""States that have no outgoing transitions."""


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def validate_transition(current: ProcessState, target: ProcessState) -> None:
    """Validate that a state transition is allowed.

    Args:
        current: The current state.
        target:  The desired target state.

    Raises:
        RuntimeError: If the transition is not in the transition table.

    """
    allowed: set[ProcessState] | frozenset[ProcessState] = _TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise RuntimeError(
            f"Invalid state transition: {current.value} → {target.value}. "
            f"Allowed targets: {sorted(s.value for s in allowed)}.",
        )


def is_terminal(state: ProcessState) -> bool:
    """Check whether a state is terminal (no outgoing transitions).

    Args:
        state: The state to check.

    Returns:
        ``True`` if the state is terminal.

    """
    return state in _TERMINAL_STATES
