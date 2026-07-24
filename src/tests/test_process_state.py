"""Tests for process state machine.

Sections:
    1.  ProcessState enum values
    2.  Valid transitions
    3.  Invalid transitions
    4.  Terminal states
    5.  Architecture compliance
"""

from __future__ import annotations

import pytest

from docshort.renderer.process.state import (
    ProcessState,
    is_terminal,
    validate_transition,
)


# ===========================================================================
# 1. ProcessState enum values
# ===========================================================================


class TestProcessStateValues:
    """Tests for ProcessState enum values."""

    def test_all_states_exist(self) -> None:
        """All expected states are defined."""
        expected = {
            "uninitialized", "starting", "healthy", "rendering",
            "completed", "failed", "restarting", "shutting_down",
            "terminated",
        }
        actual = {s.value for s in ProcessState}
        assert actual == expected

    def test_unique_values(self) -> None:
        """All state values are unique."""
        values = [s.value for s in ProcessState]
        assert len(values) == len(set(values))


# ===========================================================================
# 2. Valid transitions
# ===========================================================================


class TestValidTransitions:
    """Tests for valid state transitions."""

    def test_uninitialized_to_starting(self) -> None:
        """UNINITIALIZED → STARTING is valid."""
        validate_transition(ProcessState.UNINITIALIZED, ProcessState.STARTING)

    def test_starting_to_healthy(self) -> None:
        """STARTING → HEALTHY is valid."""
        validate_transition(ProcessState.STARTING, ProcessState.HEALTHY)

    def test_starting_to_failed(self) -> None:
        """STARTING → FAILED is valid."""
        validate_transition(ProcessState.STARTING, ProcessState.FAILED)

    def test_healthy_to_rendering(self) -> None:
        """HEALTHY → RENDERING is valid."""
        validate_transition(ProcessState.HEALTHY, ProcessState.RENDERING)

    def test_healthy_to_shutting_down(self) -> None:
        """HEALTHY → SHUTTING_DOWN is valid."""
        validate_transition(ProcessState.HEALTHY, ProcessState.SHUTTING_DOWN)

    def test_healthy_to_failed(self) -> None:
        """HEALTHY → FAILED is valid."""
        validate_transition(ProcessState.HEALTHY, ProcessState.FAILED)

    def test_rendering_to_completed(self) -> None:
        """RENDERING → COMPLETED is valid."""
        validate_transition(ProcessState.RENDERING, ProcessState.COMPLETED)

    def test_rendering_to_failed(self) -> None:
        """RENDERING → FAILED is valid."""
        validate_transition(ProcessState.RENDERING, ProcessState.FAILED)

    def test_completed_to_healthy(self) -> None:
        """COMPLETED → HEALTHY is valid."""
        validate_transition(ProcessState.COMPLETED, ProcessState.HEALTHY)

    def test_failed_to_restarting(self) -> None:
        """FAILED → RESTARTING is valid."""
        validate_transition(ProcessState.FAILED, ProcessState.RESTARTING)

    def test_restarting_to_healthy(self) -> None:
        """RESTARTING → HEALTHY is valid."""
        validate_transition(ProcessState.RESTARTING, ProcessState.HEALTHY)

    def test_restarting_to_failed(self) -> None:
        """RESTARTING → FAILED is valid."""
        validate_transition(ProcessState.RESTARTING, ProcessState.FAILED)

    def test_shutting_down_to_terminated(self) -> None:
        """SHUTTING_DOWN → TERMINATED is valid."""
        validate_transition(ProcessState.SHUTTING_DOWN, ProcessState.TERMINATED)

    def test_full_lifecycle(self) -> None:
        """Full happy-path lifecycle is valid."""
        transitions = [
            (ProcessState.UNINITIALIZED, ProcessState.STARTING),
            (ProcessState.STARTING, ProcessState.HEALTHY),
            (ProcessState.HEALTHY, ProcessState.RENDERING),
            (ProcessState.RENDERING, ProcessState.COMPLETED),
            (ProcessState.COMPLETED, ProcessState.HEALTHY),
            (ProcessState.HEALTHY, ProcessState.SHUTTING_DOWN),
            (ProcessState.SHUTTING_DOWN, ProcessState.TERMINATED),
        ]
        for current, target in transitions:
            validate_transition(current, target)


# ===========================================================================
# 3. Invalid transitions
# ===========================================================================


class TestInvalidTransitions:
    """Tests for invalid state transitions."""

    def test_uninitialized_to_healthy(self) -> None:
        """UNINITIALIZED → HEALTHY is invalid."""
        with pytest.raises(RuntimeError, match="Invalid state transition"):
            validate_transition(ProcessState.UNINITIALIZED, ProcessState.HEALTHY)

    def test_terminated_to_anything(self) -> None:
        """TERMINATED → anything is invalid."""
        for target in ProcessState:
            if target == ProcessState.TERMINATED:
                continue
            with pytest.raises(RuntimeError, match="Invalid state transition"):
                validate_transition(ProcessState.TERMINATED, target)

    def test_uninitialized_to_rendering(self) -> None:
        """UNINITIALIZED → RENDERING is invalid."""
        with pytest.raises(RuntimeError, match="Invalid state transition"):
            validate_transition(ProcessState.UNINITIALIZED, ProcessState.RENDERING)

    def test_healthy_to_starting(self) -> None:
        """HEALTHY → STARTING is invalid."""
        with pytest.raises(RuntimeError, match="Invalid state transition"):
            validate_transition(ProcessState.HEALTHY, ProcessState.STARTING)

    def test_completed_to_rendering(self) -> None:
        """COMPLETED → RENDERING is invalid."""
        with pytest.raises(RuntimeError, match="Invalid state transition"):
            validate_transition(ProcessState.COMPLETED, ProcessState.RENDERING)

    def test_invalid_transition_lists_allowed(self) -> None:
        """Error message lists allowed target states."""
        with pytest.raises(RuntimeError, match="Allowed targets"):
            validate_transition(ProcessState.UNINITIALIZED, ProcessState.HEALTHY)


# ===========================================================================
# 4. Terminal states
# ===========================================================================


class TestTerminalStates:
    """Tests for terminal state detection."""

    def test_terminated_is_terminal(self) -> None:
        """TERMINATED is a terminal state."""
        assert is_terminal(ProcessState.TERMINATED) is True

    def test_healthy_not_terminal(self) -> None:
        """HEALTHY is not a terminal state."""
        assert is_terminal(ProcessState.HEALTHY) is False

    def test_rendering_not_terminal(self) -> None:
        """RENDERING is not a terminal state."""
        assert is_terminal(ProcessState.RENDERING) is False

    def test_failed_not_terminal(self) -> None:
        """FAILED is not a terminal state."""
        assert is_terminal(ProcessState.FAILED) is False

    def test_all_non_terminated_not_terminal(self) -> None:
        """All states except TERMINATED are not terminal."""
        for state in ProcessState:
            if state == ProcessState.TERMINATED:
                continue
            assert is_terminal(state) is False


# ===========================================================================
# 5. Architecture compliance
# ===========================================================================


class TestStateArchitecture:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state."""
        import docshort.renderer.process.state as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations"}:
                continue
            if callable(obj) or isinstance(obj, type):
                continue
            # frozenset is immutable.
            assert isinstance(obj, (frozenset,)), (
                f"Module-level attribute '{name}' is mutable: {type(obj)}"
            )
