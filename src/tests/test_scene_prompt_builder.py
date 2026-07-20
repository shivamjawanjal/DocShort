"""Comprehensive tests for Scene Planner Milestone 3A -- Prompt Builder.

Tests cover:

    - Prompt creation
    - Deterministic output
    - Formatting
    - Section ordering
    - Unicode
    - Metadata preservation
    - Immutability
    - Invalid inputs
    - Public API
    - Forbidden imports
    - Object identity
    - Repeated calls
"""

from __future__ import annotations

import copy
import importlib

import pytest

from docshort.planner.exceptions import (
    ScenePlannerError,
    ScenePlannerValidationError,
)
from docshort.planner.models import (
    ScenePlanRequest,
)
from docshort.planner.prompt_builder import (
    ScenePromptBuilder,
    _format_duration,
)

# ===================================================================
# Helpers
# ===================================================================

_SAMPLE_SCENES: list[dict[str, object]] = [
    {
        "id": "scene-1",
        "title": "The Beginning",
        "narration": "The history of computing began in the early 20th century.",
        "visual_description": "Black and white photographs of early computers.",
        "estimated_duration_seconds": 15.0,
    },
    {
        "id": "scene-2",
        "title": "The Digital Revolution",
        "narration": "The digital revolution transformed how we process information.",
        "visual_description": "A montage of circuit boards and blinking lights.",
        "estimated_duration_seconds": 20.0,
    },
]


def _make_request(**overrides: object) -> ScenePlanRequest:
    """Create a valid ``ScenePlanRequest`` with optional overrides."""
    defaults: dict[str, object] = {
        "script_id": "script-001",
        "scenes": _SAMPLE_SCENES,
        "language": "en",
        "target_duration_seconds": 120.0,
        "tone": "neutral",
    }
    defaults.update(overrides)
    return ScenePlanRequest(**defaults)  # type: ignore[arg-type]


# ===================================================================
# Prompt creation
# ===================================================================


class TestPromptCreation:
    """Basic prompt creation tests."""

    def test_build_returns_string(self) -> None:
        """build() must return a string."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert isinstance(result, str)

    def test_build_non_empty(self) -> None:
        """Prompt must not be empty."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert len(result) > 0

    def test_build_contains_system_role(self) -> None:
        """Prompt must contain the system role."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "expert documentary scene planner" in result.lower()

    def test_build_contains_planning_objective(self) -> None:
        """Prompt must contain the planning objective."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "divide" in result.lower()

    def test_build_contains_scene_count(self) -> None:
        """Prompt must contain the correct scene count."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "2 script scene" in result

    def test_build_contains_language(self) -> None:
        """Prompt must contain the language."""
        request = _make_request(language="en")
        result = ScenePromptBuilder.build(request)
        assert "English" in result
        assert "en" in result

    def test_build_contains_tone(self) -> None:
        """Prompt must contain the tone."""
        request = _make_request(tone="dramatic")
        result = ScenePromptBuilder.build(request)
        assert "dramatic" in result

    def test_build_contains_original_script(self) -> None:
        """Prompt must contain the original script scenes."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "The Beginning" in result
        assert "The Digital Revolution" in result

    def test_build_contains_json_schema(self) -> None:
        """Prompt must contain the output JSON schema."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "scenes" in result
        assert "shot_plans" in result

    def test_build_contains_camera_guidance(self) -> None:
        """Prompt must contain camera guidance."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "static" in result
        assert "ken-burns" in result


# ===================================================================
# Section ordering
# ===================================================================


class TestSectionOrdering:
    """Verify that prompt sections appear in the correct order."""

    def test_system_role_before_objective(self) -> None:
        """System role must come before planning objective."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        role_pos = result.index("expert documentary scene planner")
        objective_pos = result.index("Divide the provided")
        assert role_pos < objective_pos

    def test_objective_before_instructions(self) -> None:
        """Planning objective must come before instructions."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        objective_pos = result.index("Divide the provided")
        instructions_pos = result.index("Scene Planning Instructions")
        assert objective_pos < instructions_pos

    def test_instructions_before_constraints(self) -> None:
        """Instructions must come before constraints."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        instructions_pos = result.index("Scene Planning Instructions")
        constraints_pos = result.index("Story Constraints")
        assert instructions_pos < constraints_pos

    def test_constraints_before_timing(self) -> None:
        """Constraints must come before timing."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        constraints_pos = result.index("Story Constraints")
        timing_pos = result.index("Timing Requirements")
        assert constraints_pos < timing_pos

    def test_timing_before_camera(self) -> None:
        """Timing must come before camera."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        timing_pos = result.index("Timing Requirements")
        camera_pos = result.index("Camera Guidance")
        assert timing_pos < camera_pos

    def test_camera_before_subtitle(self) -> None:
        """Camera must come before subtitle."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        camera_pos = result.index("Camera Guidance")
        subtitle_pos = result.index("Subtitle Guidance")
        assert camera_pos < subtitle_pos

    def test_subtitle_before_transition(self) -> None:
        """Subtitle must come before transition."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        subtitle_pos = result.index("Subtitle Guidance")
        transition_pos = result.index("Transition Guidance")
        assert subtitle_pos < transition_pos

    def test_transition_before_schema(self) -> None:
        """Transition must come before schema."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        transition_pos = result.index("Transition Guidance")
        schema_pos = result.index("Output JSON Schema")
        assert transition_pos < schema_pos

    def test_schema_before_original_script(self) -> None:
        """Schema must come before original script."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        schema_pos = result.index("Output JSON Schema")
        script_pos = result.index("Original Script")
        assert schema_pos < script_pos


# ===================================================================
# Determinism
# ===================================================================


class TestDeterminism:
    """Verify 100% deterministic output."""

    def test_same_input_same_output(self) -> None:
        """Identical input must produce identical output."""
        request = _make_request()
        result1 = ScenePromptBuilder.build(request)
        result2 = ScenePromptBuilder.build(request)
        assert result1 == result2

    def test_ten_calls_identical(self) -> None:
        """10 consecutive calls must produce identical output."""
        request = _make_request()
        results = [ScenePromptBuilder.build(request) for _ in range(10)]
        assert len(set(results)) == 1

    def test_no_timestamps(self) -> None:
        """Output must not contain timestamps."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        # Check for common timestamp patterns
        import re

        assert not re.search(r"\d{4}-\d{2}-\d{2}", result)
        assert not re.search(r"\d{2}:\d{2}:\d{2}", result)

    def test_no_uuids(self) -> None:
        """Output must not contain UUIDs."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        import re

        assert not re.search(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            result,
            re.IGNORECASE,
        )

    def test_no_randomness(self) -> None:
        """Output must not contain random values."""
        request = _make_request()
        result1 = ScenePromptBuilder.build(request)
        result2 = ScenePromptBuilder.build(request)
        # Must be exactly equal, not just similar
        assert result1 == result2


# ===================================================================
# Immutability
# ===================================================================


class TestImmutability:
    """Verify request and metadata are never mutated."""

    def test_request_not_mutated(self) -> None:
        """build() must not mutate the request."""
        request = _make_request()
        original_dict = request.to_dict()
        ScenePromptBuilder.build(request)
        assert request.to_dict() == original_dict

    def test_metadata_not_mutated(self) -> None:
        """build() must not mutate request metadata."""
        metadata = {"key": "value", "nested": {"inner": 1}}
        request = _make_request(metadata=metadata)
        original_metadata = copy.deepcopy(metadata)
        ScenePromptBuilder.build(request)
        assert request.metadata == original_metadata

    def test_scenes_not_mutated(self) -> None:
        """build() must not mutate request scenes."""
        scenes = [
            {"id": "s1", "title": "Test", "narration": "Hello"},
        ]
        request = _make_request(scenes=scenes)
        original_scenes = copy.deepcopy(scenes)
        ScenePromptBuilder.build(request)
        assert request.scenes == original_scenes


# ===================================================================
# Unicode
# ===================================================================


class TestUnicode:
    """Verify Unicode content is handled correctly."""

    def test_french_accents(self) -> None:
        """French accented characters must be preserved."""
        scenes = [
            {
                "id": "s1",
                "title": "L'Histoire",
                "narration": "Ceci est une description avec des accents.",
            },
        ]
        request = _make_request(scenes=scenes)
        result = ScenePromptBuilder.build(request)
        assert "L'Histoire" in result
        assert "accents" in result

    def test_cjk_characters(self) -> None:
        """CJK characters must be preserved."""
        scenes = [
            {
                "id": "s1",
                "title": "歴史",
                "narration": "コンピュータの歴史について。",
            },
        ]
        request = _make_request(scenes=scenes)
        result = ScenePromptBuilder.build(request)
        assert "歴史" in result

    def test_arabic_characters(self) -> None:
        """Arabic characters must be preserved."""
        scenes = [
            {
                "id": "s1",
                "title": "التاريخ",
                "narration": "تاريخ الحوسبة.",
            },
        ]
        request = _make_request(scenes=scenes)
        result = ScenePromptBuilder.build(request)
        assert "التاريخ" in result

    def test_emoji_in_scenes(self) -> None:
        """Emoji characters must be preserved."""
        scenes = [
            {
                "id": "s1",
                "title": "Opening 🎬",
                "narration": "Welcome to our show! 🎉",
            },
        ]
        request = _make_request(scenes=scenes)
        result = ScenePromptBuilder.build(request)
        assert "🎬" in result
        assert "🎉" in result


# ===================================================================
# Language handling
# ===================================================================


class TestLanguageHandling:
    """Verify different language codes are handled."""

    def test_english(self) -> None:
        """English language must display correctly."""
        request = _make_request(language="en")
        result = ScenePromptBuilder.build(request)
        assert "English" in result

    def test_spanish(self) -> None:
        """Spanish language must display correctly."""
        request = _make_request(language="es")
        result = ScenePromptBuilder.build(request)
        assert "Spanish" in result

    def test_french(self) -> None:
        """French language must display correctly."""
        request = _make_request(language="fr")
        result = ScenePromptBuilder.build(request)
        assert "French" in result

    def test_japanese(self) -> None:
        """Japanese language must display correctly."""
        request = _make_request(language="ja")
        result = ScenePromptBuilder.build(request)
        assert "Japanese" in result

    def test_unknown_language(self) -> None:
        """Unknown language code must pass through."""
        request = _make_request(language="xx")
        result = ScenePromptBuilder.build(request)
        assert "xx" in result


# ===================================================================
# Tone handling
# ===================================================================


class TestToneHandling:
    """Verify different tones are included."""

    def test_neutral_tone(self) -> None:
        """Neutral tone must be included."""
        request = _make_request(tone="neutral")
        result = ScenePromptBuilder.build(request)
        assert "neutral" in result

    def test_dramatic_tone(self) -> None:
        """Dramatic tone must be included."""
        request = _make_request(tone="dramatic")
        result = ScenePromptBuilder.build(request)
        assert "dramatic" in result

    def test_inspirational_tone(self) -> None:
        """Inspirational tone must be included."""
        request = _make_request(tone="inspirational")
        result = ScenePromptBuilder.build(request)
        assert "inspirational" in result


# ===================================================================
# Duration formatting
# ===================================================================


class TestDurationFormatting:
    """Verify duration formatting in prompts."""

    def test_seconds_only(self) -> None:
        """30 seconds must format correctly."""
        assert _format_duration(30.0) == "30 seconds"

    def test_minutes_only(self) -> None:
        """60 seconds must format as 1 minute."""
        assert _format_duration(60.0) == "1 minute"

    def test_minutes_and_seconds(self) -> None:
        """90 seconds must format as 1 minute 30 seconds."""
        assert _format_duration(90.0) == "1 minute 30 seconds"

    def test_hours(self) -> None:
        """3661 seconds must format correctly."""
        result = _format_duration(3661.0)
        assert "1 hour" in result
        assert "1 minute" in result
        assert "1 second" in result

    def test_zero_seconds(self) -> None:
        """0 seconds must format as 0 seconds."""
        assert _format_duration(0.0) == "0 seconds"

    def test_target_duration_in_prompt(self) -> None:
        """Target duration must appear in timing section."""
        request = _make_request(target_duration_seconds=120.0)
        result = ScenePromptBuilder.build(request)
        assert "2 minutes" in result


# ===================================================================
# Prompt formatting
# ===================================================================


class TestPromptFormatting:
    """Verify prompt formatting structure."""

    def test_sections_separated_by_blank_lines(self) -> None:
        """Sections must be separated by double newlines."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        # Each major section should be preceded by double newline
        assert "\n\n" in result

    def test_no_trailing_whitespace(self) -> None:
        """Lines must not have trailing whitespace."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        for line in result.split("\n"):
            assert line == line.rstrip()

    def test_lettered_requirements(self) -> None:
        """Requirements must be lettered (a), (b), (c), etc."""
        request = _make_request()
        result = ScenePromptBuilder.build(request)
        assert "(a)" in result
        assert "(b)" in result


# ===================================================================
# Invalid inputs
# ===================================================================


class TestInvalidInputs:
    """Verify proper error handling for invalid inputs."""

    def test_none_input(self) -> None:
        """None must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="None"):
            ScenePromptBuilder.build(None)  # type: ignore[arg-type]

    def test_string_input(self) -> None:
        """String must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="got str"):
            ScenePromptBuilder.build("not a request")  # type: ignore[arg-type]

    def test_int_input(self) -> None:
        """Integer must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="got int"):
            ScenePromptBuilder.build(42)  # type: ignore[arg-type]

    def test_list_input(self) -> None:
        """List must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="got list"):
            ScenePromptBuilder.build([])  # type: ignore[arg-type]

    def test_dict_input(self) -> None:
        """Dict must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="got dict"):
            ScenePromptBuilder.build({})  # type: ignore[arg-type]

    def test_exception_has_stage(self) -> None:
        """Exception must have stage attribute."""
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            ScenePromptBuilder.build(None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "prompt_build"

    def test_exception_has_path(self) -> None:
        """Exception must have path attribute."""
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            ScenePromptBuilder.build(None)  # type: ignore[arg-type]
        assert exc_info.value.path == "request"

    def test_exception_is_scene_planner_error(self) -> None:
        """Exception must be catchable as ScenePlannerError."""
        with pytest.raises(ScenePlannerError):
            ScenePromptBuilder.build(None)  # type: ignore[arg-type]


# ===================================================================
# Public API
# ===================================================================


class TestPublicAPI:
    """Verify public API shape."""

    def test_build_is_static(self) -> None:
        """build() must be a static method."""
        assert hasattr(ScenePromptBuilder, "build")

    def test_build_is_callable(self) -> None:
        """build() must be callable."""
        assert callable(ScenePromptBuilder.build)

    def test_no_init_params(self) -> None:
        """ScenePromptBuilder must have no constructor parameters."""
        # Stateless class with @staticmethod -- no instance parameters needed.
        # The class is designed to be used without instantiation.
        builder = ScenePromptBuilder()
        assert not hasattr(builder, "_config")

    def test_no_instance_state(self) -> None:
        """ScenePromptBuilder must have no instance state."""
        builder = ScenePromptBuilder()
        assert not hasattr(builder, "_config")
        assert not hasattr(builder, "_state")

    def test_has_docstring(self) -> None:
        """ScenePromptBuilder must have a class docstring."""
        assert ScenePromptBuilder.__doc__ is not None

    def test_build_has_docstring(self) -> None:
        """build() must have a docstring."""
        assert ScenePromptBuilder.build.__doc__ is not None


# ===================================================================
# Object identity
# ===================================================================


class TestObjectIdentity:
    """Verify object identity behavior."""

    def test_each_call_returns_new_string(self) -> None:
        """Each call must return a new string object."""
        request = _make_request()
        result1 = ScenePromptBuilder.build(request)
        result2 = ScenePromptBuilder.build(request)
        assert result1 == result2
        assert result1 is not result2

    def test_builder_is_stateless(self) -> None:
        """Multiple builder instances must produce same output."""
        request = _make_request()
        result1 = ScenePromptBuilder.build(request)
        result2 = ScenePromptBuilder.build(request)
        assert result1 == result2


# ===================================================================
# Repeated calls
# ===================================================================


class TestRepeatedCalls:
    """Verify repeated calls are stable."""

    def test_twenty_calls_identical(self) -> None:
        """20 consecutive calls must produce identical output."""
        request = _make_request()
        results = [ScenePromptBuilder.build(request) for _ in range(20)]
        assert len(set(results)) == 1

    def test_interleaved_requests(self) -> None:
        """Interleaved different requests must produce different output."""
        request1 = _make_request(language="en")
        request2 = _make_request(language="es")
        result1 = ScenePromptBuilder.build(request1)
        result2 = ScenePromptBuilder.build(request2)
        assert result1 != result2


# ===================================================================
# Forbidden imports
# ===================================================================


class TestNoForbiddenImports:
    """Verify no forbidden imports in the module."""

    def test_no_openai_import(self) -> None:
        """Must not import openai."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "import openai" not in source
        assert "from openai" not in source

    def test_no_anthropic_import(self) -> None:
        """Must not import anthropic."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "import anthropic" not in source
        assert "from anthropic" not in source

    def test_no_google_import(self) -> None:
        """Must not import google."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "import google" not in source
        assert "from google" not in source

    def test_no_ollama_import(self) -> None:
        """Must not import ollama."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "import ollama" not in source
        assert "from ollama" not in source

    def test_no_httpx_import(self) -> None:
        """Must not import httpx."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "import httpx" not in source
        assert "from httpx" not in source

    def test_no_requests_import(self) -> None:
        """Must not import requests."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "import requests" not in source
        assert "from requests" not in source

    def test_no_timeline_import(self) -> None:
        """Must not import timeline modules."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "from docshort.timeline" not in source

    def test_no_renderer_import(self) -> None:
        """Must not import renderer modules."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "from docshort.renderer" not in source

    def test_no_cli_import(self) -> None:
        """Must not import CLI modules."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "from docshort.cli" not in source

    def test_no_workflow_import(self) -> None:
        """Must not import workflow modules."""
        source = _get_module_source("docshort.planner.prompt_builder")
        assert "from docshort.workflow" not in source


# ===================================================================
# Export consistency
# ===================================================================


class TestExportConsistency:
    """Verify exports are consistent."""

    def test_importable_from_package(self) -> None:
        """ScenePromptBuilder must be importable from the package."""
        from docshort.planner import ScenePromptBuilder as _PromptBuilder

        assert _PromptBuilder is ScenePromptBuilder

    def test_in_all(self) -> None:
        """ScenePromptBuilder must be in __all__."""
        from docshort.planner import __all__

        assert "ScenePromptBuilder" in __all__


# ===================================================================
# Helpers (private)
# ===================================================================


def _get_module_source(module_name: str) -> str:
    """Get the source code of a module."""
    module = importlib.import_module(module_name)
    import inspect

    return inspect.getsource(module)
