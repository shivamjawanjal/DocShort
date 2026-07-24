"""Tests for IpcClient.

Sections:
    1.  IpcClient construction
    2.  send_request() happy path
    3.  send_request() error handling
    4.  Progress callback forwarding
    5.  Architecture compliance
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from docshort.renderer.exceptions import RendererProviderError
from docshort.renderer.ipc.client import IpcClient
from docshort.renderer.ipc.messages import IpcRequest, IpcSuccessResult
from docshort.renderer.models import RendererProgress


# ===========================================================================
# 1. Construction
# ===========================================================================


class TestIpcClientConstruction:
    """Tests for IpcClient construction."""

    def test_basic_construction(self) -> None:
        """IpcClient can be constructed."""
        client = IpcClient()
        assert client is not None


# ===========================================================================
# 2. send_request() happy path
# ===========================================================================


class TestIpcClientSendRequest:
    """Tests for IpcClient.send_request() happy path."""

    def test_successful_round_trip(self) -> None:
        """send_request() returns IpcSuccessResult on valid output."""
        stdout = '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        mock_process = MagicMock()
        mock_process.communicate.return_value = stdout

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        result = client.send_request(mock_process, request)

        assert isinstance(result, IpcSuccessResult)
        assert result.success is True
        mock_process.communicate.assert_called_once()

    def test_error_round_trip(self) -> None:
        """send_request() returns IpcErrorResult on error output."""
        stdout = '{"success":false,"error":{"message":"Failed","stage":"render"}}\n'
        mock_process = MagicMock()
        mock_process.communicate.return_value = stdout

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        result = client.send_request(mock_process, request)

        assert result.success is False

    def test_request_json_written(self) -> None:
        """send_request() writes deterministic JSON to communicate()."""
        mock_process = MagicMock()
        mock_process.communicate.return_value = '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        client.send_request(mock_process, request)

        call_args = mock_process.communicate.call_args
        stdin_data = call_args[0][0]
        assert '"input_path":"/in.aitl"' in stdin_data
        assert '"output_path":"/out.mp4"' in stdin_data

    def test_with_options(self) -> None:
        """send_request() serialises options in the request."""
        from docshort.renderer.ipc.messages import IpcRequestOptions

        mock_process = MagicMock()
        mock_process.communicate.return_value = '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'

        client = IpcClient()
        opts = IpcRequestOptions(fps=30, video_codec="h264")
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4", options=opts)
        client.send_request(mock_process, request)

        call_args = mock_process.communicate.call_args
        stdin_data = call_args[0][0]
        assert '"fps":30' in stdin_data
        assert '"video_codec":"h264"' in stdin_data


# ===========================================================================
# 3. Error handling
# ===========================================================================


class TestIpcClientErrors:
    """Tests for IpcClient.send_request() error handling."""

    def test_communicate_exception(self) -> None:
        """send_request() wraps communicate() exceptions."""
        mock_process = MagicMock()
        mock_process.communicate.side_effect = OSError("process not found")

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")

        with pytest.raises(RendererProviderError, match="IPC communication failed"):
            client.send_request(mock_process, request)

    def test_empty_stdout(self) -> None:
        """send_request() raises RendererProviderError on empty stdout."""
        mock_process = MagicMock()
        mock_process.communicate.return_value = ""

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")

        with pytest.raises(RendererProviderError, match="Empty stdout"):
            client.send_request(mock_process, request)


# ===========================================================================
# 4. Progress callbacks
# ===========================================================================


class TestIpcClientCallbacks:
    """Tests for progress callback forwarding."""

    def test_progress_forwarded(self) -> None:
        """Progress lines are forwarded to the callback."""
        calls: list[RendererProgress] = []
        stdout = (
            '{"stage":"parse","current":0,"total":100}\n'
            '{"stage":"render","current":50,"total":100}\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        )
        mock_process = MagicMock()
        mock_process.communicate.return_value = stdout

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        client.send_request(mock_process, request, progress_callback=calls.append)

        assert len(calls) == 2
        assert calls[0].stage == "parse"
        assert calls[1].stage == "render"

    def test_no_callback(self) -> None:
        """send_request() works without a callback."""
        stdout = '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'
        mock_process = MagicMock()
        mock_process.communicate.return_value = stdout

        client = IpcClient()
        request = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        result = client.send_request(mock_process, request, progress_callback=None)
        assert isinstance(result, IpcSuccessResult)


# ===========================================================================
# 5. Architecture compliance
# ===========================================================================


class TestIpcClientArchitecture:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state (no lists, dicts, or sets)."""
        import types

        import docshort.renderer.ipc.client as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations", "TYPE_CHECKING"}:
                continue
            if callable(obj) or isinstance(obj, type):
                continue
            if isinstance(obj, types.ModuleType):
                continue
            assert not isinstance(obj, (list, dict, set)), (
                f"Module-level attribute '{name}' is mutable: {type(obj)}"
            )
