"""IPC schema contract tests.

Verifies that every IPC message exchanged between Python and Rust
conforms to the canonical schema defined in ``docs/ipc-schema.json``.

Golden fixtures in ``tests/fixtures/ipc/`` are the single source of
truth for the wire format.  Both Python and Rust validate against the
same fixtures.

Sections:
    1.  Fixture parsing (every fixture loads without error)
    2.  Fixture → Python type round-trip
    3.  Python type → JSON → schema validation
    4.  Schema structural validation
    5.  Inconsistency documentation
"""

from __future__ import annotations

import json
import pathlib
from typing import Any, cast

import pytest

from docshort.renderer.ipc.messages import (
    IpcErrorResult,
    IpcProgress,
    IpcRequest,
    IpcResolution,
    IpcSuccessResult,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FIXTURE_DIR = pathlib.Path(__file__).resolve().parent / "fixtures" / "ipc"
SCHEMA_PATH = pathlib.Path(__file__).resolve().parent.parent.parent / "docs" / "ipc-schema.json"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_fixture(name: str) -> dict[str, Any]:
    """Load a golden fixture from the fixtures directory.

    Args:
        name: Fixture filename (e.g. ``"request_basic.json"``).

    Returns:
        Parsed JSON dictionary.

    """
    path = FIXTURE_DIR / name
    if not path.exists():
        pytest.fail(f"Fixture not found: {path}")
    with open(path, encoding="utf-8") as f:
        return cast(dict[str, Any], json.load(f))


def _load_schema() -> dict[str, Any]:
    """Load the IPC JSON Schema.

    Returns:
        Parsed JSON Schema dictionary.

    """
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return cast(dict[str, Any], json.load(f))


def _validate_against_schema(
    instance: dict[str, Any],
    schema: dict[str, Any],
    schema_ref: str,
) -> list[str]:
    """Validate a JSON instance against a schema ref using structural checks.

    This is a lightweight structural validator that checks field presence,
    types, and constraints without importing ``jsonschema``.

    Args:
        instance: The JSON object to validate.
        schema: The full JSON Schema document.
        schema_ref: The ``$defs`` key to validate against (e.g. ``"request"``).

    Returns:
        A list of validation error messages (empty if valid).

    """
    errors: list[str] = []
    defs = schema.get("$defs", {})
    type_schema = defs.get(schema_ref)
    if type_schema is None:
        errors.append(f"Schema definition '{schema_ref}' not found")
        return errors

    _validate_type(instance, type_schema, schema, errors, "$")
    return errors


def _validate_type(
    instance: Any,
    type_schema: dict[str, Any],
    root_schema: dict[str, Any],
    errors: list[str],
    path: str,
) -> None:
    """Validate a value against a type schema.

    Recursively validates ``type``, ``properties``, ``required``,
    ``additionalProperties``, ``minimum``, ``minLength``, ``enum``,
    and ``$ref``.

    """
    expected_type = type_schema.get("type")
    if expected_type == "object":
        if not isinstance(instance, dict):
            errors.append(f"{path}: expected object, got {type(instance).__name__}")
            return

        # Check required fields
        required = type_schema.get("required", [])
        for field in required:
            if field not in instance:
                errors.append(f"{path}: missing required field '{field}'")

        # Check properties
        properties = type_schema.get("properties", {})
        for field, value in instance.items():
            if field in properties:
                field_schema = properties[field]
                # Resolve $ref
                ref = field_schema.get("$ref", "")
                if ref:
                    resolved = _resolve_ref(ref, root_schema)
                    if resolved:
                        field_schema = resolved
                    else:
                        errors.append(f"{path}.{field}: unresolved $ref '{ref}'")
                        continue
                _validate_value(value, field_schema, root_schema, errors, f"{path}.{field}")
            elif type_schema.get("additionalProperties", True) is False:
                errors.append(f"{path}: unexpected field '{field}'")

    elif expected_type == "array":
        if not isinstance(instance, list):
            errors.append(f"{path}: expected array, got {type(instance).__name__}")
        else:
            items_schema = type_schema.get("items", {})
            for i, item in enumerate(instance):
                _validate_value(item, items_schema, root_schema, errors, f"{path}[{i}]")


def _validate_value(
    value: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    errors: list[str],
    path: str,
) -> None:
    """Validate a single value against its schema."""
    # Handle const
    const_val = schema.get("const")
    if const_val is not None:
        if value != const_val:
            errors.append(f"{path}: expected const {const_val!r}, got {value!r}")
        return

    # Handle $ref
    ref = schema.get("$ref", "")
    if ref:
        resolved = _resolve_ref(ref, root_schema)
        if resolved:
            schema = resolved
        else:
            errors.append(f"{path}: unresolved $ref '{ref}'")
            return

    # Handle oneOf
    one_of = schema.get("oneOf")
    if one_of is not None:
        valid = False
        for subschema in one_of:
            sub_errors: list[str] = []
            _validate_value(value, subschema, root_schema, sub_errors, path)
            if not sub_errors:
                valid = True
                break
        if not valid:
            errors.append(f"{path}: does not match any oneOf schema")
        return

    # Type check
    expected_type_val: object = schema.get("type")
    if expected_type_val == "object":
        _validate_type(value, schema, root_schema, errors, path)
        return

    if isinstance(expected_type_val, str):
        type_map: dict[str, type | tuple[type, type]] = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
        }
        expected_py = type_map.get(expected_type_val)
        if expected_py is not None and not isinstance(value, expected_py):
            errors.append(
                f"{path}: expected {expected_type_val}, got {type(value).__name__} ({value!r})"
            )

    # Numeric constraints
    minimum = schema.get("minimum")
    if minimum is not None and isinstance(value, (int, float)) and value < minimum:
        errors.append(f"{path}: {value} < minimum {minimum}")

    min_length = schema.get("minLength")
    if min_length is not None and isinstance(value, str) and len(value) < min_length:
        errors.append(f"{path}: length {len(value)} < minLength {min_length}")

    # Enum check
    enum_vals = schema.get("enum")
    if enum_vals is not None and isinstance(value, str) and value not in enum_vals:
        errors.append(f"{path}: '{value}' not in enum {enum_vals}")


def _resolve_ref(ref: str, root_schema: dict[str, Any]) -> dict[str, Any] | None:
    """Resolve a JSON Schema ``$ref`` like ``#/$defs/request_options``.

    Args:
        ref: The reference string.
        root_schema: The root schema document.

    Returns:
        The resolved schema dict, or ``None`` if unresolvable.

    """
    if not ref.startswith("#/$defs/"):
        return None
    key = ref[len("#/$defs/") :]
    defs = root_schema.get("$defs")
    if not isinstance(defs, dict):
        return None
    result = defs.get(key)
    return result if isinstance(result, dict) else None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

ALL_FIXTURES: list[tuple[str, str]] = [
    # (filename, schema_def)
    ("request_basic.json", "request"),
    ("request_resolution_override.json", "request"),
    ("request_audio.json", "request"),
    ("request_full_options.json", "request"),
    ("response_success.json", "success_response"),
    ("response_success_minimal.json", "success_response"),
    ("response_error.json", "error_response"),
    ("response_error_minimal.json", "error_response"),
    ("progress.json", "progress"),
]


@pytest.fixture(scope="session")
def schema() -> dict[str, Any]:
    """Load the IPC JSON Schema once per session."""
    return _load_schema()


# ===================================================================
# 1. Fixture Parsing
# ===================================================================


class TestFixtureParsing:
    """Every golden fixture loads as valid JSON."""

    @pytest.mark.parametrize("filename,expected_type", ALL_FIXTURES)
    def test_fixture_loads(self, filename: str, expected_type: str) -> None:
        """Each fixture file loads without error and is a dict."""
        data = _load_fixture(filename)
        assert isinstance(data, dict), f"{filename}: expected dict, got {type(data).__name__}"


# ===================================================================
# 2. Fixture → Python type round-trip
# ===================================================================


class TestFixtureRoundTrip:
    """Golden fixtures can be deserialized into Python IPC types."""

    def test_request_basic(self) -> None:
        """Minimal request (no options) -> IpcRequest."""
        data = _load_fixture("request_basic.json")
        req = IpcRequest.from_dict(data)
        assert req.input_path == "/project/test.aitl"
        assert req.output_path == "/output/test.mp4"
        assert req.options is None

    def test_request_with_options(self) -> None:
        """Request with options -> IpcRequest."""
        data = _load_fixture("request_full_options.json")
        req = IpcRequest.from_dict(data)
        assert req.input_path == "/project/test.aitl"
        assert req.output_path == "/output/test.mp4"
        assert req.options is not None
        assert req.options.fps == 30
        assert req.options.video_codec == "h264"
        assert req.options.audio_codec == "aac"
        assert req.options.quality == "high"
        assert req.options.threads == 4

    def test_request_resolution(self) -> None:
        """Request with resolution override — nested format parsed correctly."""
        data = _load_fixture("request_resolution_override.json")
        req = IpcRequest.from_dict(data)
        assert req.options is not None
        assert req.options.resolution == IpcResolution(width=1280, height=720)

    def test_success_response(self) -> None:
        """Success response -> IpcSuccessResult."""
        data = _load_fixture("response_success.json")
        result = IpcSuccessResult.from_dict(data)
        assert result.success is True
        assert result.output_path == "/output/test.mp4"
        assert result.duration_seconds == 12.5
        assert result.total_frames == 300
        assert result.metadata is not None
        assert result.metadata["schema"] == "1.0"

    def test_success_response_minimal(self) -> None:
        """Minimal success (no metadata) -> IpcSuccessResult."""
        data = _load_fixture("response_success_minimal.json")
        result = IpcSuccessResult.from_dict(data)
        assert result.success is True
        assert result.output_path == "/output/test.mp4"
        assert result.duration_seconds == 0.0
        assert result.total_frames == 0
        assert result.metadata is None

    def test_error_response(self) -> None:
        """Error response -> IpcErrorResult."""
        data = _load_fixture("response_error.json")
        result = IpcErrorResult.from_dict(data)
        assert result.success is False
        assert "Failed to read AITL file" in result.message
        assert result.stage == "parse"
        assert result.cause is not None
        assert "No such file" in result.cause

    def test_error_response_minimal(self) -> None:
        """Minimal error (no cause) -> IpcErrorResult."""
        data = _load_fixture("response_error_minimal.json")
        result = IpcErrorResult.from_dict(data)
        assert result.success is False
        assert "not found" in result.message
        assert result.stage == "assets"
        assert result.cause is None

    def test_progress(self) -> None:
        """Progress -> IpcProgress."""
        data = _load_fixture("progress.json")
        progress = IpcProgress.from_dict(data)
        assert progress.stage == "encode"
        assert progress.current == 150
        assert progress.total == 300


# ===================================================================
# 3. Python type -> JSON -> schema validation
# ===================================================================


class TestPythonSerializationContract:
    """Python-produced IPC messages conform to the schema where possible.

    Known inconsistencies are documented as expected failures.
    """

    @pytest.mark.parametrize(
        "fixture_name,schema_ref,expected_inconsistencies",
        [
            ("request_basic.json", "request", []),
            ("request_resolution_override.json", "request", []),
            ("request_audio.json", "request", []),
            ("request_full_options.json", "request", []),
            ("response_success.json", "success_response", []),
            ("response_success_minimal.json", "success_response", []),
            ("response_error.json", "error_response", []),
            ("response_error_minimal.json", "error_response", []),
            ("progress.json", "progress", []),
        ],
    )
    def test_serialization_round_trip(
        self,
        schema: dict[str, Any],
        fixture_name: str,
        schema_ref: str,
        expected_inconsistencies: list[str],
    ) -> None:
        """Round-trip: load fixture -> parse -> serialize -> validate schema.

        Known inconsistencies (e.g. resolution field format) are documented
        and surfaced as warnings rather than failures.
        """
        data = _load_fixture(fixture_name)

        # Parse into Python type
        py_obj = _parse_fixture(data, schema_ref)
        assert py_obj is not None, f"Could not parse {fixture_name} as {schema_ref}"

        # Serialize back to dict
        serialized = py_obj.to_dict()

        # Validate against schema
        errors = _validate_against_schema(serialized, schema, schema_ref)

        if expected_inconsistencies:
            # Known issues — log as warnings
            for err in errors:
                import warnings as _warnings

                _warnings.warn(
                    f"Known inconsistency in {fixture_name}: {err}. "
                    f"Expected: {expected_inconsistencies}. "
                    "Fix in M1 (IPC contract alignment).",
                    stacklevel=2,
                )
        else:
            # No known issues — errors are real failures
            assert not errors, f"{fixture_name} serialization produced schema violations: {errors}"

            # Round-trip: serialize → parse again → object equality
            reparsed = _parse_fixture(serialized, schema_ref)
            assert reparsed is not None, f"{fixture_name}: could not reparse serialized output"
            assert reparsed == py_obj, f"{fixture_name}: round-trip object mismatch"


def _parse_fixture(data: dict[str, Any], schema_ref: str) -> Any | None:
    """Parse a fixture dict into the corresponding Python IPC type.

    Args:
        data: The fixture data.
        schema_ref: The schema definition name.

    Returns:
        The parsed IPC object, or None if the type is unknown.

    """
    type_map = {
        "request": IpcRequest,
        "success_response": IpcSuccessResult,
        "error_response": IpcErrorResult,
        "progress": IpcProgress,
    }
    cls = type_map.get(schema_ref)
    if cls is None:
        return None
    if hasattr(cls, "from_dict"):
        return cls.from_dict(data)
    return None


# ===================================================================
# 4. Schema structural validation
# ===================================================================


class TestSchemaStructure:
    """The JSON Schema file itself is structurally valid."""

    def test_schema_loads(self) -> None:
        """Schema file is valid JSON with all required keys."""
        schema = _load_schema()
        assert "$schema" in schema
        assert "$id" in schema
        assert "title" in schema
        assert "$defs" in schema
        assert "oneOf" in schema

    def test_schema_has_all_types(self, schema: dict[str, Any]) -> None:
        """Schema defines all 4 IPC message types."""
        defs = schema["$defs"]
        for key in ("request", "progress", "success_response", "error_response"):
            assert key in defs, f"Schema missing definition: {key}"

    def test_schema_has_request_options(self, schema: dict[str, Any]) -> None:
        """Schema defines request_options with all known fields."""
        opts = schema["$defs"]["request_options"]
        props = opts["properties"]
        for field in ("fps", "resolution", "video_codec", "audio_codec", "quality", "threads"):
            assert field in props, f"request_options missing field: {field}"

    def test_fixtures_directory_exists(self) -> None:
        """Fixture directory exists."""
        assert FIXTURE_DIR.exists(), f"Fixture directory not found: {FIXTURE_DIR}"

    def test_all_fixtures_against_schema(self, schema: dict[str, Any]) -> None:
        """Every fixture validates against its schema definition."""
        for filename, schema_ref in ALL_FIXTURES:
            data = _load_fixture(filename)
            errors = _validate_against_schema(data, schema, schema_ref)
            assert not errors, f"{filename} failed schema validation: {errors}"


# ===================================================================
# 5. Negative schema validation (schema correctly rejects bad data)
# ===================================================================


class TestSchemaRejection:
    """Schema validation correctly rejects malformed payloads."""

    def test_missing_required_field(self, schema: dict[str, Any]) -> None:
        """Request without required 'input_path' should produce errors."""
        payload = {"output_path": "/out.mp4"}
        errors = _validate_against_schema(payload, schema, "request")
        assert errors, "Expected validation errors for missing required field"
        assert any("input_path" in e for e in errors), f"Expected 'input_path' error, got: {errors}"

    def test_wrong_type(self, schema: dict[str, Any]) -> None:
        """Request with wrong type for 'input_path' should produce errors."""
        payload = {"input_path": 123, "output_path": "/out.mp4"}
        errors = _validate_against_schema(payload, schema, "request")
        assert errors, "Expected validation errors for wrong type"

    def test_unexpected_field(self, schema: dict[str, Any]) -> None:
        """Request with unknown field should be rejected (additionalProperties: false)."""
        payload = {
            "input_path": "/in.aitl",
            "output_path": "/out.mp4",
            "unknown_field": "x",
        }
        errors = _validate_against_schema(payload, schema, "request")
        assert any("unexpected field" in e for e in errors), (
            f"Expected 'unexpected field' error, got: {errors}"
        )

    def test_unexpected_field_in_options(self, schema: dict[str, Any]) -> None:
        """Options with unknown field should be rejected."""
        payload = {
            "input_path": "/in.aitl",
            "output_path": "/out.mp4",
            "options": {"unknown_option": 1},
        }
        errors = _validate_against_schema(payload, schema, "request")
        assert any("unexpected field" in e for e in errors), (
            f"Expected 'unexpected field' error, got: {errors}"
        )

    def test_invalid_enum_value(self, schema: dict[str, Any]) -> None:
        """Progress with invalid stage value should produce errors."""
        payload = {"stage": "unknown_stage", "current": 0, "total": 1}
        errors = _validate_against_schema(payload, schema, "progress")
        assert any("not in enum" in e for e in errors), f"Expected enum error, got: {errors}"

    def test_invalid_resolution_negative(self, schema: dict[str, Any]) -> None:
        """Resolution with negative width should fail minimum constraint."""
        payload = {
            "input_path": "/in.aitl",
            "output_path": "/out.mp4",
            "options": {"resolution": {"width": -1, "height": 1080}},
        }
        errors = _validate_against_schema(payload, schema, "request")
        assert errors, "Expected validation errors for negative resolution width"

    def test_invalid_resolution_missing_field(self, schema: dict[str, Any]) -> None:
        """Resolution missing required 'height' field should produce errors."""
        payload = {
            "input_path": "/in.aitl",
            "output_path": "/out.mp4",
            "options": {"resolution": {"width": 1920}},
        }
        errors = _validate_against_schema(payload, schema, "request")
        assert errors, "Expected validation errors for missing resolution field"
        assert any("height" in e for e in errors), f"Expected 'height' error, got: {errors}"
