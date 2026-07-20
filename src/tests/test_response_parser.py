"""Comprehensive tests for Script Generator Milestone 3 — Response Parser.

Tests cover:

    - Valid parsing (title, scenes, narration, visual, duration)
    - Malformed responses
    - Missing sections
    - Empty scenes
    - Unicode
    - Long scripts
    - Timing parsing
    - Narration parsing
    - Visual parsing
    - Metadata
    - Determinism
    - Immutability
    - Serialization
    - Object identity
    - Exception hierarchy
    - Public API
    - Forbidden imports
    - No randomness
"""

from __future__ import annotations

import ast
import importlib
import re

import pytest

from docshort.script_generator.exceptions import (
    ScriptGeneratorError,
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    Script,
)
from docshort.script_generator.response_parser import (
    _DEFAULT_DURATION_SECONDS,
    ResponseParser,
    _extract_duration,
)

# ===================================================================
# Helpers
# ===================================================================

VALID_RESPONSE = """Title: The History of Computing

Scene 1: The Beginning
Narration: The history of computing began in the early 20th century.
Visual: Black and white photographs of early computers fade in.
Duration: 15 seconds

Scene 2: The Digital Revolution
Narration: The digital revolution transformed how we process information.
Visual: A montage of circuit boards and blinking lights.
Duration: 20 seconds

Scene 3: The Internet Age
Narration: The internet connected the world in ways never imagined.
Visual: A globe with glowing network connections.
Duration: 25 seconds
"""

SIMPLE_RESPONSE = """Title: Simple Script

Scene 1: Opening
Narration: Welcome to our presentation.
Visual: A title card appears.
Duration: 10 seconds
"""


def _make_response(**overrides: object) -> str:
    """Create a valid response string with optional overrides."""
    title = str(overrides.get("title", "Test Documentary"))
    default_scene: dict[str, object] = {
        "number": 1,
        "title": "Opening",
        "narration": "Welcome.",
        "visual": "Title card.",
        "duration": "10 seconds",
    }
    raw_scenes = overrides.get("scenes", [default_scene])
    scenes: list[dict[str, object]] = (
        raw_scenes if isinstance(raw_scenes, list) else [default_scene]
    )

    lines = [f"Title: {title}", ""]
    for scene in scenes:
        if isinstance(scene, dict):
            lines.append(f"Scene {scene['number']}: {scene['title']}")
            lines.append(f"Narration: {scene['narration']}")
            lines.append(f"Visual: {scene['visual']}")
            lines.append(f"Duration: {scene['duration']}")
            lines.append("")

    return "\n".join(lines)


# ===================================================================
# Valid parsing
# ===================================================================


class TestValidParsing:
    """Valid parsing tests."""

    def test_parse_returns_script(self) -> None:
        """parse() must return a Script."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert isinstance(result, Script)

    def test_parse_title(self) -> None:
        """Title must be extracted correctly."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.title == "The History of Computing"

    def test_parse_scene_count(self) -> None:
        """Must extract correct number of scenes."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert len(result.scenes) == 3

    def test_parse_scene_titles(self) -> None:
        """Scene titles must be extracted correctly."""
        result = ResponseParser.parse(VALID_RESPONSE)
        titles = [s.title for s in result.scenes]
        assert titles == ["The Beginning", "The Digital Revolution", "The Internet Age"]

    def test_parse_narration(self) -> None:
        """Narration must be extracted correctly."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert "early 20th century" in result.scenes[0].narration

    def test_parse_visual(self) -> None:
        """Visual description must be extracted correctly."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert "Black and white photographs" in result.scenes[0].visual_description

    def test_parse_duration(self) -> None:
        """Duration must be parsed correctly."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.scenes[0].estimated_duration_seconds == 15.0

    def test_parse_total_duration(self) -> None:
        """Total duration must be sum of scene durations."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.total_duration_seconds == 60.0  # 15 + 20 + 25

    def test_parse_scene_ordering(self) -> None:
        """Scene ordering must be preserved."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.scenes[0].title == "The Beginning"
        assert result.scenes[1].title == "The Digital Revolution"
        assert result.scenes[2].title == "The Internet Age"

    def test_parse_simple_response(self) -> None:
        """Simple response must parse correctly."""
        result = ResponseParser.parse(SIMPLE_RESPONSE)
        assert result.title == "Simple Script"
        assert len(result.scenes) == 1


# ===================================================================
# Malformed responses
# ===================================================================


class TestMalformedResponses:
    """Malformed response tests."""

    def test_none_response(self) -> None:
        """None must raise ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse(None)  # type: ignore[arg-type]
        assert "None" in str(exc_info.value)

    def test_empty_string(self) -> None:
        """Empty string must raise ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError):
            ResponseParser.parse("")

    def test_whitespace_only(self) -> None:
        """Whitespace-only string must raise ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError):
            ResponseParser.parse("   \n\t  ")

    def test_int_response(self) -> None:
        """Int must raise ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse(42)  # type: ignore[arg-type]
        assert "int" in str(exc_info.value)

    def test_list_response(self) -> None:
        """List must raise ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse([])  # type: ignore[arg-type]
        assert "list" in str(exc_info.value)

    def test_dict_response(self) -> None:
        """Dict must raise ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse({})  # type: ignore[arg-type]
        assert "dict" in str(exc_info.value)

    def test_exception_has_stage(self) -> None:
        """Exception must have stage='response_parse'."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse(None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "response_parse"

    def test_exception_has_path(self) -> None:
        """Exception must have path='response'."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse(None)  # type: ignore[arg-type]
        assert exc_info.value.path == "response"

    def test_exception_is_script_generator_error(self) -> None:
        """Exception must be catchable as ScriptGeneratorError."""
        with pytest.raises(ScriptGeneratorError):
            ResponseParser.parse(None)  # type: ignore[arg-type]


# ===================================================================
# Missing sections
# ===================================================================


class TestMissingSections:
    """Tests for responses with missing sections."""

    def test_no_title(self) -> None:
        """Response without title must still parse."""
        response = """Scene 1: Opening
Narration: Welcome.
Visual: Title card.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert result.title == ""
        assert len(result.scenes) == 1

    def test_no_scenes(self) -> None:
        """Response without scenes must return empty script."""
        response = "Title: Empty Script"
        result = ResponseParser.parse(response)
        assert result.title == "Empty Script"
        assert len(result.scenes) == 0

    def test_scene_without_narration(self) -> None:
        """Scene without narration must still parse."""
        response = """Title: Test

Scene 1: Opening
Visual: Title card.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].narration == ""

    def test_scene_without_visual(self) -> None:
        """Scene without visual must still parse."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].visual_description == ""

    def test_scene_without_duration(self) -> None:
        """Scene without duration must use default."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
Visual: Title card.
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].estimated_duration_seconds == _DEFAULT_DURATION_SECONDS

    def test_scene_with_empty_title(self) -> None:
        """Scene with empty title must use 'Scene N' format."""
        response = """Title: Test

Scene 1:
Narration: Welcome.
Visual: Title card.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].title == "Scene 1"


# ===================================================================
# Empty scenes
# ===================================================================


class TestEmptyScenes:
    """Tests for empty or minimal scene content."""

    def test_scene_with_only_narration(self) -> None:
        """Scene with only narration must parse."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].narration == "Welcome."

    def test_scene_with_only_visual(self) -> None:
        """Scene with only visual must parse."""
        response = """Title: Test

Scene 1: Opening
Visual: A beautiful landscape.
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].visual_description == "A beautiful landscape."


# ===================================================================
# Unicode
# ===================================================================


class TestUnicode:
    """Unicode handling tests."""

    def test_unicode_title(self) -> None:
        """Unicode title must be extracted correctly."""
        response = """Title: Histoire de la France

Scene 1: Introduction
Narration: Bienvenue.
Visual: Une belle vue.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert result.title == "Histoire de la France"

    def test_unicode_narration(self) -> None:
        """Unicode narration must be extracted correctly."""
        response = """Title: Test

Scene 1: Opening
Narration: コンピュータの歴史について。
Visual: Title card.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert "コンピュータの歴史について" in result.scenes[0].narration

    def test_unicode_visual(self) -> None:
        """Unicode visual must be extracted correctly."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
Visual: فيلم وثائقي.
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert "فيلم وثائقي" in result.scenes[0].visual_description

    def test_emoji_in_response(self) -> None:
        """Emoji in response must be preserved."""
        response = """Title: Space Documentary 🚀

Scene 1: Launch
Narration: We are going to space! ⭐
Visual: Rocket launches 🎆
Duration: 10 seconds
"""
        result = ResponseParser.parse(response)
        assert "🚀" in result.title
        assert "⭐" in result.scenes[0].narration
        assert "🎆" in result.scenes[0].visual_description


# ===================================================================
# Long scripts
# ===================================================================


class TestLongScripts:
    """Long script handling tests."""

    def test_many_scenes(self) -> None:
        """Response with many scenes must parse correctly."""
        lines = ["Title: Long Script", ""]
        for i in range(1, 21):
            lines.extend(
                [
                    f"Scene {i}: Scene {i} Title",
                    f"Narration: Narration for scene {i}.",
                    f"Visual: Visual for scene {i}.",
                    f"Duration: {10 + i} seconds",
                    "",
                ]
            )
        response = "\n".join(lines)

        result = ResponseParser.parse(response)
        assert len(result.scenes) == 20
        assert result.scenes[0].title == "Scene 1 Title"
        assert result.scenes[19].title == "Scene 20 Title"

    def test_long_narration(self) -> None:
        """Long narration must be extracted correctly."""
        long_narration = "This is a very long narration. " * 100
        response = f"""Title: Test

Scene 1: Opening
Narration: {long_narration}
Visual: Title card.
Duration: 30 seconds
"""
        result = ResponseParser.parse(response)
        assert long_narration.strip() in result.scenes[0].narration

    def test_long_visual(self) -> None:
        """Long visual description must be extracted correctly."""
        long_visual = "A detailed visual description of the scene. " * 50
        response = f"""Title: Test

Scene 1: Opening
Narration: Welcome.
Visual: {long_visual}
Duration: 15 seconds
"""
        result = ResponseParser.parse(response)
        assert long_visual.strip() in result.scenes[0].visual_description


# ===================================================================
# Timing parsing
# ===================================================================


class TestTimingParsing:
    """Duration/timing parsing tests."""

    def test_seconds(self) -> None:
        """Duration in seconds must parse correctly."""
        assert _extract_duration("Duration: 15 seconds") == 15.0

    def test_seconds_singular(self) -> None:
        """Duration in 'second' must parse correctly."""
        assert _extract_duration("Duration: 1 second") == 1.0

    def test_minutes(self) -> None:
        """Duration in minutes must parse correctly."""
        assert _extract_duration("Duration: 2 minutes") == 120.0

    def test_minutes_singular(self) -> None:
        """Duration in 'minute' must parse correctly."""
        assert _extract_duration("Duration: 1 minute") == 60.0

    def test_hours(self) -> None:
        """Duration in hours must parse correctly."""
        assert _extract_duration("Duration: 1 hour") == 3600.0

    def test_hours_plural(self) -> None:
        """Duration in 'hours' must parse correctly."""
        assert _extract_duration("Duration: 2 hours") == 7200.0

    def test_fractional_seconds(self) -> None:
        """Fractional seconds must parse correctly."""
        assert _extract_duration("Duration: 1.5 seconds") == 1.5

    def test_no_unit_defaults_to_seconds(self) -> None:
        """Duration without unit must default to seconds."""
        assert _extract_duration("Duration: 30") == 30.0

    def test_default_duration(self) -> None:
        """Response without duration must use default."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
Visual: Title card.
"""
        result = ResponseParser.parse(response)
        assert result.scenes[0].estimated_duration_seconds == _DEFAULT_DURATION_SECONDS


# ===================================================================
# Narration parsing
# ===================================================================


class TestNarrationParsing:
    """Narration extraction tests."""

    def test_single_line_narration(self) -> None:
        """Single line narration must be extracted."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome to our documentary.
"""
        result = ResponseParser.parse(response)
        assert result.scenes[0].narration == "Welcome to our documentary."

    def test_narration_with_colons(self) -> None:
        """Narration containing colons must be extracted."""
        response = """Title: Test

Scene 1: Opening
Narration: The year was 1990: computers were becoming common.
"""
        result = ResponseParser.parse(response)
        assert "1990: computers" in result.scenes[0].narration

    def test_narration_fallback(self) -> None:
        """Narration must be extracted even without scene headers."""
        response = """Title: Test

Narration: First narration block.
Visual: First visual.

Narration: Second narration block.
Visual: Second visual.
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 2
        assert "First narration block" in result.scenes[0].narration
        assert "Second narration block" in result.scenes[1].narration


# ===================================================================
# Visual parsing
# ===================================================================


class TestVisualParsing:
    """Visual description extraction tests."""

    def test_single_line_visual(self) -> None:
        """Single line visual must be extracted."""
        response = """Title: Test

Scene 1: Opening
Visual: A sweeping aerial shot of the city.
"""
        result = ResponseParser.parse(response)
        assert result.scenes[0].visual_description == "A sweeping aerial shot of the city."

    def test_visual_with_colons(self) -> None:
        """Visual containing colons must be extracted."""
        response = """Title: Test

Scene 1: Opening
Visual: The camera pans left: revealing the landscape.
"""
        result = ResponseParser.parse(response)
        assert "pans left: revealing" in result.scenes[0].visual_description


# ===================================================================
# Metadata
# ===================================================================


class TestMetadata:
    """Metadata tests."""

    def test_metadata_present(self) -> None:
        """Response must include metadata."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.metadata is not None

    def test_metadata_response_length(self) -> None:
        """Metadata must include response_length."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.metadata is not None
        assert result.metadata["response_length"] == len(VALID_RESPONSE)

    def test_metadata_scene_count(self) -> None:
        """Metadata must include scene_count."""
        result = ResponseParser.parse(VALID_RESPONSE)
        assert result.metadata is not None
        assert result.metadata["scene_count"] == 3

    def test_metadata_with_title_only(self) -> None:
        """Title-only response must have correct metadata."""
        response = "Title: Empty Script"
        result = ResponseParser.parse(response)
        assert result.metadata is not None
        assert result.metadata["scene_count"] == 0


# ===================================================================
# Determinism
# ===================================================================


class TestDeterminism:
    """Determinism tests — 100% identical output for identical input."""

    def test_same_input_same_output(self) -> None:
        """Same response must produce identical Script."""
        s1 = ResponseParser.parse(VALID_RESPONSE)
        s2 = ResponseParser.parse(VALID_RESPONSE)
        assert s1 == s2

    def test_deterministic_across_calls(self) -> None:
        """Multiple calls must produce identical Script."""
        scripts = [ResponseParser.parse(VALID_RESPONSE) for _ in range(10)]
        assert len(set(s.id for s in scripts)) == 1
        assert all(s.title == scripts[0].title for s in scripts)
        assert all(s.scenes == scripts[0].scenes for s in scripts)

    def test_same_input_different_instances(self) -> None:
        """Two identical responses must produce identical Script."""
        s1 = ResponseParser.parse(SIMPLE_RESPONSE)
        s2 = ResponseParser.parse(SIMPLE_RESPONSE)
        assert s1.title == s2.title
        assert s1.scenes == s2.scenes

    def test_no_timestamps_in_script(self) -> None:
        """Script must not contain timestamps."""
        result = ResponseParser.parse(VALID_RESPONSE)
        for scene in result.scenes:
            assert not re.search(r"\d{4}-\d{2}-\d{2}", scene.narration)
            assert not re.search(r"\d{2}:\d{2}:\d{2}", scene.narration)

    def test_no_randomness_markers(self) -> None:
        """Script must not contain randomness markers."""
        result = ResponseParser.parse(VALID_RESPONSE)
        for scene in result.scenes:
            assert "random" not in scene.narration.lower()
            assert "seed" not in scene.narration.lower()


# ===================================================================
# Immutability
# ===================================================================


class TestImmutability:
    """Immutability tests — input must never be mutated."""

    def test_input_not_mutated(self) -> None:
        """parse() must not mutate the input string."""
        original = str(VALID_RESPONSE)
        ResponseParser.parse(VALID_RESPONSE)
        assert original == VALID_RESPONSE

    def test_result_independent(self) -> None:
        """Result must be independent of input."""
        response = VALID_RESPONSE
        s1 = ResponseParser.parse(response)
        s2 = ResponseParser.parse(response)
        assert s1 is not s2
        assert s1 == s2

    def test_scene_objects_independent(self) -> None:
        """Scene objects must be independent."""
        s1 = ResponseParser.parse(VALID_RESPONSE)
        s2 = ResponseParser.parse(VALID_RESPONSE)
        assert s1.scenes[0] is not s2.scenes[0]
        assert s1.scenes[0] == s2.scenes[0]


# ===================================================================
# Serialization
# ===================================================================


class TestSerialization:
    """Serialization tests."""

    def test_to_dict(self) -> None:
        """Script must be serializable to dict."""
        result = ResponseParser.parse(VALID_RESPONSE)
        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["title"] == "The History of Computing"
        assert len(d["scenes"]) == 3

    def test_round_trip(self) -> None:
        """Script must survive serialization round-trip."""
        original = ResponseParser.parse(VALID_RESPONSE)
        d = original.to_dict()
        restored = Script.from_dict(d)
        assert restored.title == original.title
        assert len(restored.scenes) == len(original.scenes)
        assert restored.scenes[0].title == original.scenes[0].title

    def test_scene_serialization(self) -> None:
        """Scene must be serializable to dict."""
        result = ResponseParser.parse(VALID_RESPONSE)
        scene_dict = result.scenes[0].to_dict()
        assert isinstance(scene_dict, dict)
        assert scene_dict["title"] == "The Beginning"


# ===================================================================
# Object identity
# ===================================================================


class TestObjectIdentity:
    """Object identity tests."""

    def test_parse_returns_new_script(self) -> None:
        """Each parse() call must return a new Script object."""
        s1 = ResponseParser.parse(VALID_RESPONSE)
        s2 = ResponseParser.parse(VALID_RESPONSE)
        assert s1 is not s2

    def test_scenes_are_new_objects(self) -> None:
        """Each parse() call must return new SceneScript objects."""
        s1 = ResponseParser.parse(VALID_RESPONSE)
        s2 = ResponseParser.parse(VALID_RESPONSE)
        assert s1.scenes[0] is not s2.scenes[0]


# ===================================================================
# Exception hierarchy
# ===================================================================


class TestExceptionHierarchy:
    """Exception hierarchy tests."""

    def test_validation_error_inherits_from_base(self) -> None:
        """ScriptGeneratorValidationError must inherit from ScriptGeneratorError."""
        assert issubclass(ScriptGeneratorValidationError, ScriptGeneratorError)

    def test_validation_error_inherits_from_exception(self) -> None:
        """ScriptGeneratorValidationError must inherit from Exception."""
        assert issubclass(ScriptGeneratorValidationError, Exception)

    def test_catch_with_base_exception(self) -> None:
        """ScriptGeneratorValidationError must be catchable with base."""
        with pytest.raises(ScriptGeneratorError):
            ResponseParser.parse(None)  # type: ignore[arg-type]

    def test_catch_with_exception(self) -> None:
        """ScriptGeneratorValidationError must be catchable with Exception."""
        with pytest.raises(Exception):  # noqa: B017
            ResponseParser.parse(None)  # type: ignore[arg-type]

    def test_exception_message(self) -> None:
        """Exception must have a message."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ResponseParser.parse(None)  # type: ignore[arg-type]
        assert str(exc_info.value)


# ===================================================================
# Public API
# ===================================================================


class TestPublicAPI:
    """Public API tests."""

    def test_parse_is_static_method(self) -> None:
        """parse() must be a static method."""
        assert isinstance(
            ResponseParser.__dict__["parse"],
            staticmethod,
        )

    def test_parse_callable(self) -> None:
        """ResponseParser.parse must be callable."""
        assert callable(ResponseParser.parse)

    def test_class_has_no_init_params(self) -> None:
        """ResponseParser must not require constructor parameters."""
        rp = ResponseParser()
        assert rp is not None

    def test_class_no_state(self) -> None:
        """ResponseParser instance must have no instance attributes."""
        rp = ResponseParser()
        assert not hasattr(rp, "_state")
        assert not hasattr(rp, "_config")

    def test_class_docstring(self) -> None:
        """ResponseParser must have a docstring."""
        assert ResponseParser.__doc__ is not None

    def test_method_docstring(self) -> None:
        """parse() must have a docstring."""
        assert ResponseParser.parse.__doc__ is not None


# ===================================================================
# No forbidden imports
# ===================================================================


class TestNoForbiddenImports:
    """Verify no forbidden dependencies are imported."""

    @staticmethod
    def _read_source(module_name: str) -> str:
        """Read the source file for the given module."""
        mod = importlib.import_module(module_name)
        spec = mod.__spec__
        assert spec is not None, f"No spec for {module_name}"
        source = spec.origin
        assert source is not None, f"Cannot find source for {module_name}"
        with open(source, encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def _has_import_statement(content: str, target: str) -> bool:
        """Check if content has an actual import of target."""
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if target in alias.name:
                        return True
            elif isinstance(node, ast.ImportFrom):
                if node.module and target in node.module:
                    return True
                for alias in node.names:
                    if target in alias.name:
                        return True
        return False

    def test_no_openai_import(self) -> None:
        """response_parser must not import openai."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "openai")

    def test_no_anthropic_import(self) -> None:
        """response_parser must not import anthropic."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "anthropic")

    def test_no_google_import(self) -> None:
        """response_parser must not import google."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "google")

    def test_no_ollama_import(self) -> None:
        """response_parser must not import ollama."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "ollama")

    def test_no_httpx_import(self) -> None:
        """response_parser must not import httpx."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "httpx")

    def test_no_requests_import(self) -> None:
        """response_parser must not import requests."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "requests")

    def test_no_timeline_generator_import(self) -> None:
        """response_parser must not import timeline_generator."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "timeline_generator")

    def test_no_timeline_engine_import(self) -> None:
        """response_parser must not import timeline_engine."""
        content = self._read_source("docshort.script_generator.response_parser")
        assert not self._has_import_statement(content, "timeline_engine")


# ===================================================================
# No randomness
# ===================================================================


class TestNoRandomness:
    """Verify no randomness in output."""

    def test_no_random_ids(self) -> None:
        """Script IDs must not be random."""
        s1 = ResponseParser.parse(VALID_RESPONSE)
        s2 = ResponseParser.parse(VALID_RESPONSE)
        # IDs should be deterministic (same content = same ID)
        assert s1.id == s2.id

    def test_no_random_scene_ids(self) -> None:
        """Scene IDs must not be random."""
        s1 = ResponseParser.parse(VALID_RESPONSE)
        s2 = ResponseParser.parse(VALID_RESPONSE)
        for sc1, sc2 in zip(s1.scenes, s2.scenes, strict=True):
            assert sc1.id == sc2.id


# ===================================================================
# Export consistency
# ===================================================================


class TestExportConsistency:
    """Verify export consistency."""

    def test_response_parser_exported(self) -> None:
        """ResponseParser must be importable from package."""
        from docshort.script_generator import ResponseParser as ResponseParserRef

        assert ResponseParserRef is ResponseParser

    def test_response_parser_in_all(self) -> None:
        """ResponseParser must be in __all__."""
        import docshort.script_generator as mod

        assert "ResponseParser" in mod.__all__

    def test_all_entries_importable(self) -> None:
        """Every name in __all__ must be importable."""
        import docshort.script_generator as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name} in __all__ but not importable"


# ===================================================================
# Edge cases
# ===================================================================


class TestEdgeCases:
    """Edge case tests."""

    def test_extra_whitespace_in_response(self) -> None:
        """Extra whitespace must be handled gracefully."""
        response = (
            "Title:   Spaced Title   \n"
            "\n"
            "Scene  1:  Spaced Scene  \n"
            "Narration:  Spaced narration.  \n"
            "Visual:  Spaced visual.  \n"
            "Duration:  10 seconds  \n"
        )
        result = ResponseParser.parse(response)
        assert result.title == "Spaced Title"
        assert result.scenes[0].title == "Spaced Scene"
        assert result.scenes[0].narration == "Spaced narration."
        assert result.scenes[0].visual_description == "Spaced visual."

    def test_case_insensitive_duration(self) -> None:
        """Duration must be case-insensitive."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
Visual: Title card.
Duration: 10 SECONDS
"""
        result = ResponseParser.parse(response)
        assert result.scenes[0].estimated_duration_seconds == 10.0

    def test_mixed_duration_formats(self) -> None:
        """Mixed duration formats must be handled."""
        response = """Title: Test

Scene 1: Opening
Narration: Welcome.
Visual: Title card.
Duration: 1.5 minutes

Scene 2: Middle
Narration: Continue.
Visual: Scene visual.
Duration: 30 seconds
"""
        result = ResponseParser.parse(response)
        assert result.scenes[0].estimated_duration_seconds == 90.0
        assert result.scenes[1].estimated_duration_seconds == 30.0

    def test_fallback_parsing(self) -> None:
        """Fallback parsing must work for narration-only responses."""
        response = """Title: Fallback Test

Narration: First block of narration.
Visual: First visual.

Narration: Second block of narration.
Visual: Second visual.

Narration: Third block of narration.
Visual: Third visual.
"""
        result = ResponseParser.parse(response)
        assert len(result.scenes) == 3
        assert "First block" in result.scenes[0].narration
        assert "Second block" in result.scenes[1].narration
        assert "Third block" in result.scenes[2].narration
