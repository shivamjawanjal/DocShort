"""Tests for deterministic JSON serialisation.

Sections:
    1.  serialize_request() basic behaviour
    2.  serialize_to_deterministic_json() determinism
    3.  Key ordering
    4.  None omission
    5.  Compact separators
    6.  Unicode handling
    7.  Architecture compliance
"""

from __future__ import annotations

import json

import pytest

from docshort.renderer.ipc.messages import IpcRequest, IpcRequestOptions
from docshort.renderer.ipc.serializer import (
    serialize_request,
    serialize_to_deterministic_json,
)


# ===========================================================================
# 1. serialize_request()
# ===========================================================================


class TestSerializeRequest:
    """Tests for serialize_request()."""

    def test_basic_request(self) -> None:
        """serialize_request() produces valid JSON with trailing newline."""
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        result = serialize_request(req)
        assert result.endswith("\n")
        parsed = json.loads(result.strip())
        assert parsed["input_path"] == "/in.aitl"
        assert parsed["output_path"] == "/out.mp4"

    def test_request_with_options(self) -> None:
        """serialize_request() includes options when present."""
        opts = IpcRequestOptions(fps=30, video_codec="h264")
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4", options=opts)
        result = serialize_request(req)
        parsed = json.loads(result.strip())
        assert "options" in parsed
        assert parsed["options"]["fps"] == 30

    def test_request_without_options_omits_key(self) -> None:
        """serialize_request() omits 'options' when None."""
        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        result = serialize_request(req)
        parsed = json.loads(result.strip())
        assert "options" not in parsed


# ===========================================================================
# 2. Determinism
# ===========================================================================


class TestDeterminism:
    """Tests for deterministic output."""

    def test_same_input_same_output(self) -> None:
        """Same input always produces identical output."""
        data = {"input_path": "/in.aitl", "output_path": "/out.mp4"}
        a = serialize_to_deterministic_json(data)
        b = serialize_to_deterministic_json(data)
        assert a == b

    def test_different_order_same_output(self) -> None:
        """Different insertion orders produce identical output."""
        a = serialize_to_deterministic_json({"b": 2, "a": 1})
        b = serialize_to_deterministic_json({"a": 1, "b": 2})
        assert a == b


# ===========================================================================
# 3. Key ordering
# ===========================================================================


class TestKeyOrdering:
    """Tests for alphabetical key ordering."""

    def test_keys_are_sorted(self) -> None:
        """Keys are sorted alphabetically."""
        data = {"zebra": 1, "apple": 2, "mango": 3}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert list(parsed.keys()) == ["apple", "mango", "zebra"]

    def test_nested_keys_sorted(self) -> None:
        """Nested dictionary keys are also sorted."""
        data = {"options": {"fps": 30, "codec": "h264"}}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert list(parsed["options"].keys()) == ["codec", "fps"]


# ===========================================================================
# 4. None omission
# ===========================================================================


class TestNoneOmission:
    """Tests for None value omission."""

    def test_none_values_preserved_in_raw_dict(self) -> None:
        """Raw dict None values are preserved (serializer does not strip them).

        None omission happens in the IpcRequest/IpcRequestOptions
        to_dict() methods, not in the raw JSON serialiser.
        """
        data = {"a": 1, "b": None, "c": "hello"}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert parsed == {"a": 1, "b": None, "c": "hello"}

    def test_empty_dict(self) -> None:
        """Empty dict produces empty JSON object."""
        result = serialize_to_deterministic_json({})
        assert result == "{}"


# ===========================================================================
# 5. Compact separators
# ===========================================================================


class TestCompactSeparators:
    """Tests for compact JSON format."""

    def test_no_whitespace_after_colon(self) -> None:
        """No space after colon in output."""
        data = {"key": "value"}
        result = serialize_to_deterministic_json(data)
        assert ": " not in result
        assert ':"value"' in result or ':"value"}' in result

    def test_no_whitespace_after_comma(self) -> None:
        """No space after comma in output."""
        data = {"a": 1, "b": 2}
        result = serialize_to_deterministic_json(data)
        assert ", " not in result

    def test_no_trailing_whitespace(self) -> None:
        """No trailing whitespace."""
        data = {"key": "value"}
        result = serialize_to_deterministic_json(data)
        assert result == result.rstrip()


# ===========================================================================
# 6. Unicode
# ===========================================================================


class TestUnicode:
    """Tests for Unicode handling."""

    def test_unicode_preserved(self) -> None:
        """Unicode characters are preserved in output."""
        data = {"name": "日本語テスト"}
        result = serialize_to_deterministic_json(data)
        parsed = json.loads(result)
        assert parsed["name"] == "日本語テスト"

    def test_ascii_only_by_default(self) -> None:
        """Non-ASCII characters are not escaped."""
        data = {"name": "café"}
        result = serialize_to_deterministic_json(data)
        assert "café" in result


# ===========================================================================
# 7. Architecture compliance
# ===========================================================================


class TestArchitectureCompliance:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state (no lists, dicts, or sets)."""
        import types

        import docshort.renderer.ipc.serializer as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations"}:
                continue
            # Skip callables, types, modules, and other safe objects.
            if callable(obj) or isinstance(obj, type):
                continue
            if isinstance(obj, types.ModuleType):
                continue
            # Only flag truly mutable containers.
            assert not isinstance(obj, (list, dict, set)), (
                f"Module-level attribute '{name}' is mutable: {type(obj)}"
            )
