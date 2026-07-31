"""Tests for IPC message dataclasses.

Sections:
    1.  IpcRequest construction and validation
    2.  IpcRequestOptions construction and serialisation
    3.  IpcProgress construction and validation
    4.  IpcSuccessResult construction and validation
    5.  IpcErrorResult construction and validation
    6.  Round-trip serialisation/deserialisation
    7.  Frozen dataclass verification
    8.  Architecture compliance
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcProgress,
    IpcRequest,
    IpcRequestOptions,
    IpcResolution,
    IpcSuccessResult,
)

# ===========================================================================
# 1. IpcRequest
# ===========================================================================


class TestIpcRequest:
    """Tests for IpcRequest construction and validation."""

    def test_basic_construction(self) -> None:
        """IpcRequest can be constructed with required fields."""
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        assert req.input_path == "/in.aitl"
        assert req.output_path == "/out.mp4"
        assert req.options is None

    def test_with_options(self) -> None:
        """IpcRequest can be constructed with options."""
        opts = IpcRequestOptions(fps=30)
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4", options=opts)
        assert req.options is not None
        assert req.options.fps == 30

    def test_empty_input_path_raises(self) -> None:
        """IpcRequest raises ValueError for empty input_path."""
        with pytest.raises(ValueError, match="input_path"):
            IpcRequest(input_path="", output_path="/out.mp4")

    def test_whitespace_input_path_raises(self) -> None:
        """IpcRequest raises ValueError for whitespace-only input_path."""
        with pytest.raises(ValueError, match="input_path"):
            IpcRequest(input_path="   ", output_path="/out.mp4")

    def test_empty_output_path_raises(self) -> None:
        """IpcRequest raises ValueError for empty output_path."""
        with pytest.raises(ValueError, match="output_path"):
            IpcRequest(input_path="/in.aitl", output_path="")

    def test_whitespace_output_path_raises(self) -> None:
        """IpcRequest raises ValueError for whitespace-only output_path."""
        with pytest.raises(ValueError, match="output_path"):
            IpcRequest(input_path="/in.aitl", output_path="   ")

    def test_to_dict_minimal(self) -> None:
        """IpcRequest.to_dict() omits options when None."""
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        d = req.to_dict()
        assert d == {"input_path": "/in.aitl", "output_path": "/out.mp4"}
        assert "options" not in d

    def test_to_dict_with_options(self) -> None:
        """IpcRequest.to_dict() includes options when set."""
        opts = IpcRequestOptions(fps=30, video_codec="h264")
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4", options=opts)
        d = req.to_dict()
        assert "options" in d
        assert d["options"]["fps"] == 30
        assert d["options"]["video_codec"] == "h264"

    def test_from_dict_round_trip(self) -> None:
        """IpcRequest round-trips through from_dict/to_dict."""
        opts = IpcRequestOptions(fps=30, resolution=IpcResolution(width=1920, height=1080))
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4", options=opts)
        req2 = IpcRequest.from_dict(req.to_dict())
        assert req2.input_path == req.input_path
        assert req2.output_path == req.output_path
        assert req2.options is not None
        assert req2.options.fps == 30
        assert req2.options.resolution == IpcResolution(width=1920, height=1080)

    def test_from_dict_no_options(self) -> None:
        """IpcRequest.from_dict() handles missing options."""
        d = {"input_path": "/in.aitl", "output_path": "/out.mp4"}
        req = IpcRequest.from_dict(d)
        assert req.options is None

    def test_frozen(self) -> None:
        """IpcRequest is a frozen dataclass."""
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        with pytest.raises(FrozenInstanceError):
            req.input_path = "/other.aitl"  # type: ignore[misc]


# ===========================================================================
# 2. IpcRequestOptions
# ===========================================================================


class TestIpcRequestOptions:
    """Tests for IpcRequestOptions construction and serialisation."""

    def test_all_none(self) -> None:
        """IpcRequestOptions defaults to all None."""
        opts = IpcRequestOptions()
        assert opts.fps is None
        assert opts.resolution is None
        assert opts.video_codec is None
        assert opts.audio_codec is None
        assert opts.quality is None
        assert opts.threads is None

    def test_to_dict_omits_none(self) -> None:
        """IpcRequestOptions.to_dict() omits None values."""
        opts = IpcRequestOptions(fps=30, video_codec="h264")
        d = opts.to_dict()
        assert d == {"fps": 30, "video_codec": "h264"}
        assert "resolution" not in d
        assert "threads" not in d

    def test_to_dict_all_set(self) -> None:
        """IpcRequestOptions.to_dict() includes all set values."""
        opts = IpcRequestOptions(
            fps=30,
            resolution=IpcResolution(width=1920, height=1080),
            video_codec="h264",
            audio_codec="aac",
            quality="high",
            threads=4,
        )
        d = opts.to_dict()
        assert len(d) == 6  # resolution is one nested key, not two flat keys
        assert d["resolution"] == {"width": 1920, "height": 1080}

    def test_from_dict_round_trip(self) -> None:
        """IpcRequestOptions round-trips through from_dict/to_dict."""
        opts = IpcRequestOptions(fps=30, quality="high")
        opts2 = IpcRequestOptions.from_dict(opts.to_dict())
        assert opts2 == opts

    def test_frozen(self) -> None:
        """IpcRequestOptions is a frozen dataclass."""
        opts = IpcRequestOptions(fps=30)
        with pytest.raises(FrozenInstanceError):
            opts.fps = 60  # type: ignore[misc]


# ===========================================================================
# 3. IpcProgress
# ===========================================================================


class TestIpcProgress:
    """Tests for IpcProgress construction and validation."""

    def test_basic_construction(self) -> None:
        """IpcProgress can be constructed with valid fields."""
        p = IpcProgress(stage="parse", current=0, total=100)
        assert p.stage == "parse"
        assert p.current == 0
        assert p.total == 100

    def test_empty_stage_raises(self) -> None:
        """IpcProgress raises ValueError for empty stage."""
        with pytest.raises(ValueError, match="stage"):
            IpcProgress(stage="", current=0, total=100)

    def test_whitespace_stage_raises(self) -> None:
        """IpcProgress raises ValueError for whitespace-only stage."""
        with pytest.raises(ValueError, match="stage"):
            IpcProgress(stage="  ", current=0, total=100)

    def test_negative_current_raises(self) -> None:
        """IpcProgress raises ValueError for negative current."""
        with pytest.raises(ValueError, match="current"):
            IpcProgress(stage="render", current=-1, total=100)

    def test_negative_total_raises(self) -> None:
        """IpcProgress raises ValueError for negative total."""
        with pytest.raises(ValueError, match="total"):
            IpcProgress(stage="render", current=0, total=-1)

    def test_to_dict(self) -> None:
        """IpcProgress.to_dict() returns correct dictionary."""
        p = IpcProgress(stage="encode", current=50, total=100)
        d = p.to_dict()
        assert d == {"stage": "encode", "current": 50, "total": 100}

    def test_from_dict_round_trip(self) -> None:
        """IpcProgress round-trips through from_dict/to_dict."""
        p = IpcProgress(stage="assets", current=10, total=20)
        p2 = IpcProgress.from_dict(p.to_dict())
        assert p2 == p

    def test_frozen(self) -> None:
        """IpcProgress is a frozen dataclass."""
        p = IpcProgress(stage="render", current=0, total=100)
        with pytest.raises(FrozenInstanceError):
            p.current = 50  # type: ignore[misc]


# ===========================================================================
# 4. IpcSuccessResult
# ===========================================================================


class TestIpcSuccessResult:
    """Tests for IpcSuccessResult construction and validation."""

    def test_basic_construction(self) -> None:
        """IpcSuccessResult can be constructed with required fields."""
        r = IpcSuccessResult(
            success=True,
            output_path="/out.mp4",
            duration_seconds=10.5,
            total_frames=300,
        )
        assert r.success is True
        assert r.output_path == "/out.mp4"
        assert r.duration_seconds == 10.5
        assert r.total_frames == 300
        assert r.metadata is None

    def test_with_metadata(self) -> None:
        """IpcSuccessResult can include metadata."""
        meta = {"codec": "h264", "bitrate": 5000}
        r = IpcSuccessResult(
            success=True,
            output_path="/out.mp4",
            duration_seconds=10.0,
            total_frames=300,
            metadata=meta,
        )
        assert r.metadata is not None
        assert r.metadata["codec"] == "h264"

    def test_negative_duration_raises(self) -> None:
        """IpcSuccessResult raises ValueError for negative duration."""
        with pytest.raises(ValueError, match="duration_seconds"):
            IpcSuccessResult(
                success=True, output_path="/out.mp4",
                duration_seconds=-1.0, total_frames=100,
            )

    def test_negative_frames_raises(self) -> None:
        """IpcSuccessResult raises ValueError for negative frames."""
        with pytest.raises(ValueError, match="total_frames"):
            IpcSuccessResult(
                success=True, output_path="/out.mp4",
                duration_seconds=10.0, total_frames=-1,
            )

    def test_to_dict(self) -> None:
        """IpcSuccessResult.to_dict() returns correct dictionary."""
        r = IpcSuccessResult(
            success=True, output_path="/out.mp4",
            duration_seconds=10.0, total_frames=300,
        )
        d = r.to_dict()
        assert d["success"] is True
        assert d["output_path"] == "/out.mp4"
        assert "metadata" not in d

    def test_to_dict_with_metadata(self) -> None:
        """IpcSuccessResult.to_dict() includes metadata when set."""
        r = IpcSuccessResult(
            success=True, output_path="/out.mp4",
            duration_seconds=10.0, total_frames=300,
            metadata={"key": "value"},
        )
        d = r.to_dict()
        assert "metadata" in d
        assert d["metadata"]["key"] == "value"

    def test_from_dict_round_trip(self) -> None:
        """IpcSuccessResult round-trips through from_dict/to_dict."""
        r = IpcSuccessResult(
            success=True, output_path="/out.mp4",
            duration_seconds=10.5, total_frames=300,
            metadata={"fps": 30},
        )
        r2 = IpcSuccessResult.from_dict(r.to_dict())
        assert r2.success is True
        assert r2.output_path == "/out.mp4"
        assert r2.duration_seconds == 10.5
        assert r2.total_frames == 300
        assert r2.metadata == {"fps": 30}

    def test_frozen(self) -> None:
        """IpcSuccessResult is a frozen dataclass."""
        r = IpcSuccessResult(
            success=True, output_path="/out.mp4",
            duration_seconds=10.0, total_frames=300,
        )
        with pytest.raises(FrozenInstanceError):
            r.success = False  # type: ignore[misc]


# ===========================================================================
# 5. IpcErrorResult
# ===========================================================================


class TestIpcErrorResult:
    """Tests for IpcErrorResult construction and validation."""

    def test_basic_construction(self) -> None:
        """IpcErrorResult can be constructed with required fields."""
        e = IpcErrorResult(
            success=False,
            message="Render failed",
            stage="render",
        )
        assert e.success is False
        assert e.message == "Render failed"
        assert e.stage == "render"
        assert e.cause is None

    def test_with_cause(self) -> None:
        """IpcErrorResult can include a cause."""
        e = IpcErrorResult(
            success=False,
            message="FFmpeg failed",
            stage="encode",
            cause="exit code 1",
        )
        assert e.cause == "exit code 1"

    def test_empty_message_raises(self) -> None:
        """IpcErrorResult raises ValueError for empty message."""
        with pytest.raises(ValueError, match="message"):
            IpcErrorResult(success=False, message="", stage="render")

    def test_empty_stage_raises(self) -> None:
        """IpcErrorResult raises ValueError for empty stage."""
        with pytest.raises(ValueError, match="stage"):
            IpcErrorResult(success=False, message="Error", stage="")

    def test_to_dict_wire_format(self) -> None:
        """IpcErrorResult.to_dict() matches the Rust wire format."""
        e = IpcErrorResult(
            success=False,
            message="Failed",
            stage="render",
            cause="timeout",
        )
        d = e.to_dict()
        assert d["success"] is False
        assert "error" in d
        assert d["error"]["message"] == "Failed"
        assert d["error"]["stage"] == "render"
        assert d["error"]["cause"] == "timeout"

    def test_to_dict_no_cause(self) -> None:
        """IpcErrorResult.to_dict() omits cause when None."""
        e = IpcErrorResult(success=False, message="Error", stage="render")
        d = e.to_dict()
        assert "cause" not in d["error"]

    def test_from_dict_round_trip(self) -> None:
        """IpcErrorResult round-trips through from_dict/to_dict."""
        e = IpcErrorResult(
            success=False, message="Error", stage="render",
            cause="details",
        )
        e2 = IpcErrorResult.from_dict(e.to_dict())
        assert e2.success is False
        assert e2.message == "Error"
        assert e2.stage == "render"
        assert e2.cause == "details"

    def test_frozen(self) -> None:
        """IpcErrorResult is a frozen dataclass."""
        e = IpcErrorResult(success=False, message="Error", stage="render")
        with pytest.raises(FrozenInstanceError):
            e.message = "Other"  # type: ignore[misc]
