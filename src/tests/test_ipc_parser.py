"""Tests for stdout line parser.

Sections:
    1.  parse_progress_line()
    2.  IpcStdoutParser.parse_lines() — happy path
    3.  IpcStdoutParser.parse_lines() — progress callbacks
    4.  IpcStdoutParser.parse_lines() — error handling
    5.  IpcStdoutParser.parse_lines() — edge cases
    6.  Malformed input handling
    7.  Architecture compliance
"""

from __future__ import annotations

import pytest

from docshort.renderer.exceptions import RendererProviderError
from docshort.renderer.ipc.messages import IpcErrorResult, IpcSuccessResult
from docshort.renderer.ipc.parser import IpcStdoutParser, parse_progress_line
from docshort.renderer.models import RendererProgress


# ===========================================================================
# 1. parse_progress_line()
# ===========================================================================


class TestParseProgressLine:
    """Tests for parse_progress_line()."""

    def test_valid_progress(self) -> None:
        """Valid progress line is parsed correctly."""
        line = '{"stage":"parse","current":5,"total":100}'
        result = parse_progress_line(line)
        assert result is not None
        assert result.stage == "parse"
        assert result.current == 5
        assert result.total == 100

    def test_empty_line(self) -> None:
        """Empty line returns None."""
        assert parse_progress_line("") is None

    def test_whitespace_line(self) -> None:
        """Whitespace-only line returns None."""
        assert parse_progress_line("  ") is None

    def test_non_json(self) -> None:
        """Non-JSON line returns None."""
        assert parse_progress_line("not json") is None

    def test_json_array(self) -> None:
        """JSON array returns None."""
        assert parse_progress_line("[1,2,3]") is None

    def test_missing_stage(self) -> None:
        """Missing 'stage' key returns None."""
        line = '{"current":5,"total":100}'
        assert parse_progress_line(line) is None

    def test_missing_current(self) -> None:
        """Missing 'current' key returns None."""
        line = '{"stage":"parse","total":100}'
        assert parse_progress_line(line) is None

    def test_missing_total(self) -> None:
        """Missing 'total' key returns None."""
        line = '{"stage":"parse","current":5}'
        assert parse_progress_line(line) is None

    def test_success_key_skipped(self) -> None:
        """Line with 'success' key is not treated as progress."""
        line = '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":100}'
        assert parse_progress_line(line) is None

    def test_negative_current(self) -> None:
        """Negative current returns None."""
        line = '{"stage":"parse","current":-1,"total":100}'
        assert parse_progress_line(line) is None

    def test_negative_total(self) -> None:
        """Negative total returns None."""
        line = '{"stage":"parse","current":0,"total":-1}'
        assert parse_progress_line(line) is None

    def test_empty_stage(self) -> None:
        """Empty stage string returns None."""
        line = '{"stage":"","current":0,"total":100}'
        assert parse_progress_line(line) is None

    def test_wrong_type_current(self) -> None:
        """Non-integer current returns None."""
        line = '{"stage":"parse","current":"5","total":100}'
        assert parse_progress_line(line) is None


# ===========================================================================
# 2. IpcStdoutParser.parse_lines() — happy path
# ===========================================================================


class TestParserHappyPath:
    """Tests for IpcStdoutParser.parse_lines() happy path."""

    def test_parse_success_result(self) -> None:
        """Parser correctly parses a success result."""
        stdout = '{"success":true,"output_path":"/out.mp4","duration_seconds":10.5,"total_frames":300}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)
        assert result.success is True
        assert result.output_path == "/out.mp4"

    def test_parse_error_result(self) -> None:
        """Parser correctly parses an error result."""
        stdout = '{"success":false,"error":{"message":"Failed","stage":"render"}}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcErrorResult)
        assert result.success is False
        assert result.message == "Failed"

    def test_parse_with_progress_lines(self) -> None:
        """Parser handles progress lines before the result."""
        stdout = (
            '{"stage":"parse","current":0,"total":100}\n'
            '{"stage":"render","current":50,"total":100}\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_parse_success_with_metadata(self) -> None:
        """Parser handles success result with metadata."""
        stdout = '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300,"metadata":{"codec":"h264"}}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)
        assert result.metadata is not None
        assert result.metadata["codec"] == "h264"

    def test_parse_error_with_cause(self) -> None:
        """Parser handles error result with cause."""
        stdout = '{"success":false,"error":{"message":"FFmpeg failed","stage":"encode","cause":"exit code 1"}}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcErrorResult)
        assert result.cause == "exit code 1"

    def test_last_line_wins(self) -> None:
        """Parser uses the last result line."""
        stdout = (
            '{"success":false,"error":{"message":"Bad","stage":"render"}}\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_skips_blank_lines(self) -> None:
        """Parser skips blank lines."""
        stdout = (
            '\n'
            '{"stage":"parse","current":0,"total":1}\n'
            '\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'
            '\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)


# ===========================================================================
# 3. Progress callbacks
# ===========================================================================


class TestParserCallbacks:
    """Tests for progress callback invocation."""

    def test_callback_invoked(self) -> None:
        """Progress callback is invoked for each progress line."""
        calls: list[RendererProgress] = []
        stdout = (
            '{"stage":"parse","current":0,"total":100}\n'
            '{"stage":"render","current":50,"total":100}\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        )
        parser = IpcStdoutParser()
        parser.parse_lines(stdout, progress_callback=calls.append)
        assert len(calls) == 2
        assert calls[0].stage == "parse"
        assert calls[0].current == 0
        assert calls[1].stage == "render"
        assert calls[1].current == 50

    def test_no_callback(self) -> None:
        """Parser works without a callback."""
        stdout = '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout, progress_callback=None)
        assert isinstance(result, IpcSuccessResult)

    def test_callback_not_called_for_result(self) -> None:
        """Callback is not called for result lines."""
        calls: list[RendererProgress] = []
        stdout = '{"success":true,"output_path":"/out.mp4","duration_seconds":10.0,"total_frames":300}\n'
        parser = IpcStdoutParser()
        parser.parse_lines(stdout, progress_callback=calls.append)
        assert len(calls) == 0


# ===========================================================================
# 4. Error handling
# ===========================================================================


class TestParserErrorHandling:
    """Tests for parser error handling."""

    def test_empty_stdout_raises(self) -> None:
        """Empty stdout raises RendererProviderError."""
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Empty stdout"):
            parser.parse_lines("")

    def test_whitespace_only_stdout_raises(self) -> None:
        """Whitespace-only stdout raises RendererProviderError."""
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Empty stdout"):
            parser.parse_lines("   \n  \n  ")

    def test_no_result_line_raises(self) -> None:
        """stdout with only progress lines raises RendererProviderError."""
        stdout = '{"stage":"parse","current":0,"total":100}\n'
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="No valid result"):
            parser.parse_lines(stdout)

    def test_only_garbage_raises(self) -> None:
        """stdout with only non-JSON lines raises RendererProviderError."""
        stdout = "not json\nalso not json\n"
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="No valid result"):
            parser.parse_lines(stdout)


# ===========================================================================
# 5. Edge cases
# ===========================================================================


class TestParserEdgeCases:
    """Tests for parser edge cases."""

    def test_mixed_valid_invalid_lines(self) -> None:
        """Parser skips invalid lines and finds the result."""
        stdout = (
            'some garbage\n'
            '{"stage":"parse","current":0,"total":1}\n'
            'more garbage\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_json_array_line_skipped(self) -> None:
        """JSON array lines are skipped."""
        stdout = (
            '[1,2,3]\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)

    def test_non_dict_json_skipped(self) -> None:
        """Non-dict JSON lines are skipped."""
        stdout = (
            '"just a string"\n'
            '42\n'
            '{"success":true,"output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'
        )
        parser = IpcStdoutParser()
        result = parser.parse_lines(stdout)
        assert isinstance(result, IpcSuccessResult)


# ===========================================================================
# 6. Malformed input
# ===========================================================================


class TestParserMalformedInput:
    """Tests for malformed input handling."""

    def test_invalid_success_result(self) -> None:
        """Invalid success result (missing fields) raises error."""
        stdout = '{"success":true}\n'
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Invalid success result"):
            parser.parse_lines(stdout)

    def test_invalid_error_result_no_error_obj(self) -> None:
        """Invalid error result (no error object) raises error."""
        stdout = '{"success":false}\n'
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="Invalid error result"):
            parser.parse_lines(stdout)

    def test_invalid_success_bool_type(self) -> None:
        """Invalid 'success' type raises error."""
        stdout = '{"success":"yes","output_path":"/out.mp4","duration_seconds":1.0,"total_frames":10}\n'
        parser = IpcStdoutParser()
        with pytest.raises(RendererProviderError, match="must be a boolean"):
            parser.parse_lines(stdout)


# ===========================================================================
# 7. Architecture compliance
# ===========================================================================


class TestParserArchitecture:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state (no lists, dicts, or sets)."""
        import types

        import docshort.renderer.ipc.parser as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations"}:
                continue
            if callable(obj) or isinstance(obj, type):
                continue
            if isinstance(obj, types.ModuleType):
                continue
            assert not isinstance(obj, (list, dict, set)), (
                f"Module-level attribute '{name}' is mutable: {type(obj)}"
            )
