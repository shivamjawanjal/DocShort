"""Tests for Renderer module data models.

This test file covers RendererRequest, RendererProgress, and
RendererResult.

Sections:
    1.  RendererRequest construction
    2.  RendererRequest validation
    3.  RendererRequest immutability
    4.  RendererRequest serialization
    5.  RendererProgress construction
    6.  RendererProgress validation
    7.  RendererProgress immutability
    8.  RendererProgress serialization
    9.  RendererResult construction
    10. RendererResult validation
    11. RendererResult immutability
    12. RendererResult serialization
    13. Architecture boundaries
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)

# ===========================================================================
# 1. RendererRequest Construction
# ===========================================================================


class TestRendererRequestConstruction:
    """Tests for RendererRequest construction."""

    def test_minimal_construction(self) -> None:
        """Can create with required fields only."""
        req = RendererRequest(
            input_path="/path/to/input.aitl",
            output_path="/path/to/output.mp4",
        )
        assert req.input_path == "/path/to/input.aitl"
        assert req.output_path == "/path/to/output.mp4"
        assert req.options is None

    def test_with_options(self) -> None:
        """Can create with options dict."""
        req = RendererRequest(
            input_path="input.aitl",
            output_path="output.mp4",
            options={"fps": 30, "width": 1920},
        )
        assert req.options == {"fps": 30, "width": 1920}

    def test_empty_options(self) -> None:
        """Can create with empty options dict."""
        req = RendererRequest(
            input_path="input.aitl",
            output_path="output.mp4",
            options={},
        )
        assert req.options == {}

    def test_default_options_is_none(self) -> None:
        """Default options is None."""
        req = RendererRequest(
            input_path="input.aitl",
            output_path="output.mp4",
        )
        assert req.options is None

    def test_is_dataclass(self) -> None:
        """RendererRequest is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(RendererRequest)


# ===========================================================================
# 2. RendererRequest Validation
# ===========================================================================


class TestRendererRequestValidation:
    """Tests for RendererRequest validation in __post_init__."""

    def test_empty_input_path_raises(self) -> None:
        """Empty input_path should raise ValueError."""
        with pytest.raises(ValueError, match="input_path"):
            RendererRequest(input_path="", output_path="out.mp4")

    def test_whitespace_input_path_raises(self) -> None:
        """Whitespace-only input_path should raise ValueError."""
        with pytest.raises(ValueError, match="input_path"):
            RendererRequest(input_path="   ", output_path="out.mp4")

    def test_empty_output_path_raises(self) -> None:
        """Empty output_path should raise ValueError."""
        with pytest.raises(ValueError, match="output_path"):
            RendererRequest(input_path="in.aitl", output_path="")

    def test_whitespace_output_path_raises(self) -> None:
        """Whitespace-only output_path should raise ValueError."""
        with pytest.raises(ValueError, match="output_path"):
            RendererRequest(input_path="in.aitl", output_path="   ")


# ===========================================================================
# 3. RendererRequest Immutability
# ===========================================================================


class TestRendererRequestImmutability:
    """Tests for RendererRequest immutability."""

    def test_cannot_modify_input_path(self) -> None:
        """Cannot modify input_path after construction."""
        req = RendererRequest(input_path="in.aitl", output_path="out.mp4")
        with pytest.raises(FrozenInstanceError):
            req.input_path = "other.aitl"  # type: ignore[misc]

    def test_cannot_modify_output_path(self) -> None:
        """Cannot modify output_path after construction."""
        req = RendererRequest(input_path="in.aitl", output_path="out.mp4")
        with pytest.raises(FrozenInstanceError):
            req.output_path = "other.mp4"  # type: ignore[misc]

    def test_cannot_modify_options(self) -> None:
        """Cannot modify options after construction."""
        req = RendererRequest(
            input_path="in.aitl",
            output_path="out.mp4",
            options={"key": "value"},
        )
        with pytest.raises(FrozenInstanceError):
            req.options = {"new_key": "new_value"}  # type: ignore[misc]


# ===========================================================================
# 4. RendererRequest Serialization
# ===========================================================================


class TestRendererRequestSerialization:
    """Tests for RendererRequest serialization."""

    def test_to_dict_basic(self) -> None:
        """to_dict() returns expected keys."""
        req = RendererRequest(input_path="in.aitl", output_path="out.mp4")
        d = req.to_dict()
        assert d["input_path"] == "in.aitl"
        assert d["output_path"] == "out.mp4"
        assert "options" not in d

    def test_to_dict_with_options(self) -> None:
        """to_dict() includes options when present."""
        req = RendererRequest(
            input_path="in.aitl",
            output_path="out.mp4",
            options={"fps": 30},
        )
        d = req.to_dict()
        assert d["options"] == {"fps": 30}

    def test_from_dict_round_trip(self) -> None:
        """to_dict() followed by from_dict() produces equal object."""
        original = RendererRequest(
            input_path="in.aitl",
            output_path="out.mp4",
            options={"fps": 30},
        )
        d = original.to_dict()
        reconstructed = RendererRequest.from_dict(d)
        assert reconstructed.input_path == original.input_path
        assert reconstructed.output_path == original.output_path
        assert reconstructed.options == original.options

    def test_from_dict_basic(self) -> None:
        """from_dict() creates correct object."""
        d = {"input_path": "in.aitl", "output_path": "out.mp4"}
        req = RendererRequest.from_dict(d)
        assert req.input_path == "in.aitl"
        assert req.output_path == "out.mp4"
        assert req.options is None

    def test_from_dict_with_options(self) -> None:
        """from_dict() with options."""
        d = {
            "input_path": "in.aitl",
            "output_path": "out.mp4",
            "options": {"fps": 30},
        }
        req = RendererRequest.from_dict(d)
        assert req.options == {"fps": 30}


# ===========================================================================
# 5. RendererProgress Construction
# ===========================================================================


class TestRendererProgressConstruction:
    """Tests for RendererProgress construction."""

    def test_minimal_construction(self) -> None:
        """Can create with all fields."""
        prog = RendererProgress(stage="rendering", current=0, total=100)
        assert prog.stage == "rendering"
        assert prog.current == 0
        assert prog.total == 100

    def test_is_dataclass(self) -> None:
        """RendererProgress is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(RendererProgress)


# ===========================================================================
# 6. RendererProgress Validation
# ===========================================================================


class TestRendererProgressValidation:
    """Tests for RendererProgress validation in __post_init__."""

    def test_empty_stage_raises(self) -> None:
        """Empty stage should raise ValueError."""
        with pytest.raises(ValueError, match="stage"):
            RendererProgress(stage="", current=0, total=100)

    def test_whitespace_stage_raises(self) -> None:
        """Whitespace-only stage should raise ValueError."""
        with pytest.raises(ValueError, match="stage"):
            RendererProgress(stage="   ", current=0, total=100)

    def test_negative_current_raises(self) -> None:
        """Negative current should raise ValueError."""
        with pytest.raises(ValueError, match="current"):
            RendererProgress(stage="render", current=-1, total=100)

    def test_zero_current_is_valid(self) -> None:
        """current=0 is valid."""
        prog = RendererProgress(stage="render", current=0, total=100)
        assert prog.current == 0

    def test_negative_total_raises(self) -> None:
        """Negative total should raise ValueError."""
        with pytest.raises(ValueError, match="total"):
            RendererProgress(stage="render", current=0, total=-1)

    def test_zero_total_is_valid(self) -> None:
        """total=0 is valid."""
        prog = RendererProgress(stage="render", current=0, total=0)
        assert prog.total == 0


# ===========================================================================
# 7. RendererProgress Immutability
# ===========================================================================


class TestRendererProgressImmutability:
    """Tests for RendererProgress immutability."""

    def test_cannot_modify_stage(self) -> None:
        """Cannot modify stage after construction."""
        prog = RendererProgress(stage="render", current=0, total=100)
        with pytest.raises(FrozenInstanceError):
            prog.stage = "new_stage"  # type: ignore[misc]

    def test_cannot_modify_current(self) -> None:
        """Cannot modify current after construction."""
        prog = RendererProgress(stage="render", current=0, total=100)
        with pytest.raises(FrozenInstanceError):
            prog.current = 50  # type: ignore[misc]

    def test_cannot_modify_total(self) -> None:
        """Cannot modify total after construction."""
        prog = RendererProgress(stage="render", current=0, total=100)
        with pytest.raises(FrozenInstanceError):
            prog.total = 200  # type: ignore[misc]


# ===========================================================================
# 8. RendererProgress Serialization
# ===========================================================================


class TestRendererProgressSerialization:
    """Tests for RendererProgress serialization."""

    def test_to_dict(self) -> None:
        """to_dict() returns expected keys."""
        prog = RendererProgress(stage="render", current=50, total=100)
        d = prog.to_dict()
        assert d["stage"] == "render"
        assert d["current"] == 50
        assert d["total"] == 100

    def test_from_dict_round_trip(self) -> None:
        """to_dict() followed by from_dict() produces equal object."""
        original = RendererProgress(stage="render", current=50, total=100)
        d = original.to_dict()
        reconstructed = RendererProgress.from_dict(d)
        assert reconstructed.stage == original.stage
        assert reconstructed.current == original.current
        assert reconstructed.total == original.total

    def test_from_dict(self) -> None:
        """from_dict() creates correct object."""
        d = {"stage": "parsing", "current": 0, "total": 1}
        prog = RendererProgress.from_dict(d)
        assert prog.stage == "parsing"
        assert prog.current == 0
        assert prog.total == 1


# ===========================================================================
# 9. RendererResult Construction
# ===========================================================================


class TestRendererResultConstruction:
    """Tests for RendererResult construction."""

    def test_minimal_success(self) -> None:
        """Can create with success only."""
        result = RendererResult(success=True)
        assert result.success is True
        assert result.output_path == ""
        assert result.duration_seconds == 0.0
        assert result.total_frames is None
        assert result.metadata is None

    def test_full_construction(self) -> None:
        """Can create with all fields."""
        result = RendererResult(
            success=True,
            output_path="/out.mp4",
            duration_seconds=42.5,
            total_frames=1250,
            metadata={"source": "test"},
        )
        assert result.success is True
        assert result.output_path == "/out.mp4"
        assert result.duration_seconds == 42.5
        assert result.total_frames == 1250
        assert result.metadata == {"source": "test"}

    def test_is_dataclass(self) -> None:
        """RendererResult is a dataclass."""
        from dataclasses import is_dataclass

        assert is_dataclass(RendererResult)


# ===========================================================================
# 10. RendererResult Validation
# ===========================================================================


class TestRendererResultValidation:
    """Tests for RendererResult validation in __post_init__."""

    def test_negative_duration_raises(self) -> None:
        """Negative duration_seconds should raise ValueError."""
        with pytest.raises(ValueError, match="duration_seconds"):
            RendererResult(success=True, duration_seconds=-1.0)

    def test_negative_total_frames_raises(self) -> None:
        """Negative total_frames should raise ValueError."""
        with pytest.raises(ValueError, match="total_frames"):
            RendererResult(success=True, total_frames=-1)

    def test_zero_duration_is_valid(self) -> None:
        """duration_seconds=0 is valid."""
        result = RendererResult(success=True, duration_seconds=0.0)
        assert result.duration_seconds == 0.0

    def test_none_total_frames_is_valid(self) -> None:
        """total_frames=None is valid."""
        result = RendererResult(success=True)
        assert result.total_frames is None


# ===========================================================================
# 11. RendererResult Immutability
# ===========================================================================


class TestRendererResultImmutability:
    """Tests for RendererResult immutability."""

    def test_cannot_modify_success(self) -> None:
        """Cannot modify success after construction."""
        result = RendererResult(success=True)
        with pytest.raises(FrozenInstanceError):
            result.success = False  # type: ignore[misc]

    def test_cannot_modify_output_path(self) -> None:
        """Cannot modify output_path after construction."""
        result = RendererResult(success=True, output_path="/out.mp4")
        with pytest.raises(FrozenInstanceError):
            result.output_path = "/other.mp4"  # type: ignore[misc]

    def test_cannot_modify_duration(self) -> None:
        """Cannot modify duration_seconds after construction."""
        result = RendererResult(success=True, duration_seconds=10.0)
        with pytest.raises(FrozenInstanceError):
            result.duration_seconds = 20.0  # type: ignore[misc]


# ===========================================================================
# 12. RendererResult Serialization
# ===========================================================================


class TestRendererResultSerialization:
    """Tests for RendererResult serialization."""

    def test_to_dict(self) -> None:
        """to_dict() returns expected keys."""
        result = RendererResult(
            success=True,
            output_path="/out.mp4",
            duration_seconds=42.5,
            total_frames=1250,
            metadata={"key": "value"},
        )
        d = result.to_dict()
        assert d["success"] is True
        assert d["output_path"] == "/out.mp4"
        assert d["duration_seconds"] == 42.5
        assert d["total_frames"] == 1250
        assert d["metadata"] == {"key": "value"}

    def test_to_dict_minimal(self) -> None:
        """to_dict() with minimal fields."""
        result = RendererResult(success=False)
        d = result.to_dict()
        assert d["success"] is False
        assert "total_frames" not in d
        assert "metadata" not in d

    def test_from_dict_round_trip(self) -> None:
        """to_dict() followed by from_dict() produces equal object."""
        original = RendererResult(
            success=True,
            output_path="/out.mp4",
            duration_seconds=42.5,
            total_frames=1250,
            metadata={"key": "value"},
        )
        d = original.to_dict()
        reconstructed = RendererResult.from_dict(d)
        assert reconstructed.success == original.success
        assert reconstructed.output_path == original.output_path
        assert reconstructed.duration_seconds == original.duration_seconds
        assert reconstructed.total_frames == original.total_frames
        assert reconstructed.metadata == original.metadata

    def test_from_dict_basic(self) -> None:
        """from_dict() creates correct object."""
        d = {"success": True, "output_path": "/out.mp4"}
        result = RendererResult.from_dict(d)
        assert result.success is True
        assert result.output_path == "/out.mp4"
        assert result.duration_seconds == 0.0
        assert result.total_frames is None
        assert result.metadata is None


# ===========================================================================
# 13. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the models module."""

    def test_no_external_imports(self) -> None:
        """Models module should not import Renderer exceptions or provider."""
        import docshort.renderer.models as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        forbidden = [
            "from docshort.renderer.exceptions",
            "from docshort.renderer.provider",
            "from docshort.renderer.renderer",
        ]
        for imp in forbidden:
            assert imp not in source, f"Models should not import: {imp}"

    def test_docstring_exists(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.models as mod

        assert mod.__doc__ is not None
