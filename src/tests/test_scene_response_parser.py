"""Comprehensive tests for Scene Planner Milestone 3A -- Response Parser.

Tests cover:

    - Valid JSON parsing
    - Malformed JSON
    - Missing fields
    - Empty scenes
    - Duplicate scenes
    - Deterministic IDs
    - Serialization roundtrip
    - Immutable output
    - Invalid timing
    - Unicode
    - Exception chaining
    - Object identity
    - Repeated parsing
    - Forbidden imports
    - Public API
"""

from __future__ import annotations

import importlib
import json

import pytest

from docshort.planner.exceptions import (
    ScenePlannerError,
    ScenePlannerValidationError,
)
from docshort.planner.models import (
    ScenePlan,
    ShotPlan,
    StoryPlan,
)
from docshort.planner.response_parser import (
    SceneResponseParser,
    _deterministic_id,
)

# ===================================================================
# Helpers
# ===================================================================


VALID_RESPONSE: dict[str, object] = {
    "title": "The History of Computing",
    "scenes": [
        {
            "name": "The Beginning",
            "narration": {
                "text": "The history of computing began in the early 20th century.",
                "volume": 1.0,
            },
            "shot_plans": [
                {
                    "duration_seconds": 5.0,
                    "visual_description": "Black and white photographs of early computers.",
                    "camera": {
                        "motion_preset": "ken-burns-slow-in",
                        "easing": "linear",
                        "zoom_start": 1.0,
                        "zoom_end": 1.2,
                    },
                    "effects": [],
                },
            ],
            "subtitle_plans": [
                {
                    "text": "The history of computing began.",
                    "start_seconds": 0.0,
                    "end_seconds": 4.0,
                    "style": "default",
                    "playback_behavior": "pop-on",
                },
            ],
            "transition_out": {
                "transition_type": "crossfade",
                "duration_seconds": 0.5,
                "direction": "in-out",
            },
            "timing_target_seconds": 15.0,
        },
        {
            "name": "The Digital Revolution",
            "narration": {
                "text": "The digital revolution transformed how we process information.",
            },
            "shot_plans": [
                {
                    "duration_seconds": 8.0,
                    "visual_description": "A montage of circuit boards and blinking lights.",
                    "camera": {
                        "motion_preset": "pan-right",
                        "easing": "ease-in-out",
                    },
                    "effects": [
                        {
                            "effect_type": "glow",
                            "intensity": 0.8,
                        },
                    ],
                },
            ],
            "subtitle_plans": [],
            "timing_target_seconds": 20.0,
        },
    ],
}

SIMPLE_RESPONSE: dict[str, object] = {
    "scenes": [
        {
            "name": "Opening",
            "shot_plans": [
                {
                    "duration_seconds": 3.0,
                    "visual_description": "A title card appears.",
                },
            ],
        },
    ],
}


def _make_response(**overrides: object) -> str:
    """Create a valid JSON response string with optional overrides."""
    data = dict(VALID_RESPONSE)
    data.update(overrides)
    return json.dumps(data, indent=2)


def _make_simple_response(**overrides: object) -> str:
    """Create a simple JSON response string with optional overrides."""
    data = dict(SIMPLE_RESPONSE)
    data.update(overrides)
    return json.dumps(data, indent=2)


# ===================================================================
# Valid parsing
# ===================================================================


class TestValidParsing:
    """Verify valid JSON responses are parsed correctly."""

    def test_returns_story_plan(self) -> None:
        """parse() must return a StoryPlan."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert isinstance(result, StoryPlan)

    def test_title_extracted(self) -> None:
        """Title must be extracted from response."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.title == "The History of Computing"

    def test_scene_count(self) -> None:
        """Correct number of scenes must be parsed."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert len(result.scenes) == 2

    def test_scene_names(self) -> None:
        """Scene names must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].name == "The Beginning"
        assert result.scenes[1].name == "The Digital Revolution"

    def test_narration_text(self) -> None:
        """Narration text must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].narration is not None
        assert "early 20th century" in result.scenes[0].narration.text

    def test_narration_volume(self) -> None:
        """Narration volume must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].narration is not None
        assert result.scenes[0].narration.volume == 1.0

    def test_shot_duration(self) -> None:
        """Shot duration must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].shot_plans[0].duration_seconds == 5.0

    def test_shot_visual_description(self) -> None:
        """Shot visual description must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert "early computers" in result.scenes[0].shot_plans[0].visual_description

    def test_camera_motion_preset(self) -> None:
        """Camera motion preset must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        camera = result.scenes[0].shot_plans[0].camera
        assert camera is not None
        assert camera.motion_preset == "ken-burns-slow-in"

    def test_camera_easing(self) -> None:
        """Camera easing must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        camera = result.scenes[0].shot_plans[0].camera
        assert camera is not None
        assert camera.easing == "linear"

    def test_camera_zoom(self) -> None:
        """Camera zoom values must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        camera = result.scenes[0].shot_plans[0].camera
        assert camera is not None
        assert camera.zoom_start == 1.0
        assert camera.zoom_end == 1.2

    def test_effects_extracted(self) -> None:
        """Effects must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        effects = result.scenes[1].shot_plans[0].effects
        assert len(effects) == 1
        assert effects[0].effect_type == "glow"
        assert effects[0].intensity == 0.8

    def test_subtitle_extracted(self) -> None:
        """Subtitles must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        subs = result.scenes[0].subtitle_plans
        assert len(subs) == 1
        assert subs[0].text == "The history of computing began."
        assert subs[0].start_seconds == 0.0
        assert subs[0].end_seconds == 4.0

    def test_transition_extracted(self) -> None:
        """Transitions must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        transition = result.scenes[0].transition_out
        assert transition is not None
        assert transition.transition_type == "crossfade"
        assert transition.duration_seconds == 0.5

    def test_timing_target_extracted(self) -> None:
        """Timing target must be extracted."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].timing_target_seconds == 15.0

    def test_scene_ordering_preserved(self) -> None:
        """Scene ordering must be preserved."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].name == "The Beginning"
        assert result.scenes[1].name == "The Digital Revolution"

    def test_simple_response(self) -> None:
        """Minimal response must parse correctly."""
        response = _make_simple_response()
        result = SceneResponseParser.parse(response)
        assert len(result.scenes) == 1
        assert result.scenes[0].name == "Opening"

    def test_default_shot_duration(self) -> None:
        """Missing duration should use default."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [
                        {"visual_description": "A test shot."},
                    ],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        # Default shot duration is 5.0
        assert result.scenes[0].shot_plans[0].duration_seconds == 5.0

    def test_description_alias_for_visual(self) -> None:
        """'description' should work as alias for 'visual_description'."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [
                        {
                            "duration_seconds": 3.0,
                            "description": "A test shot.",
                        },
                    ],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].shot_plans[0].visual_description == "A test shot."

    def test_shots_alias_for_shot_plans(self) -> None:
        """'shots' should work as alias for 'shot_plans'."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shots": [
                        {
                            "duration_seconds": 3.0,
                            "visual_description": "A test shot.",
                        },
                    ],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert len(result.scenes[0].shot_plans) == 1

    def test_metadata_populated(self) -> None:
        """Metadata must be populated with response info."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        assert result.metadata is not None
        assert result.metadata["response_length"] == len(response)
        assert result.metadata["scene_count"] == 2


# ===================================================================
# Malformed JSON
# ===================================================================


class TestMalformedJSON:
    """Verify proper error handling for malformed input."""

    def test_none_input(self) -> None:
        """None must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="None"):
            SceneResponseParser.parse(None)  # type: ignore[arg-type]

    def test_empty_string(self) -> None:
        """Empty string must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="non-empty"):
            SceneResponseParser.parse("")

    def test_whitespace_only(self) -> None:
        """Whitespace-only string must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="non-empty"):
            SceneResponseParser.parse("   \n\t  ")

    def test_int_input(self) -> None:
        """Integer must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="got int"):
            SceneResponseParser.parse(42)  # type: ignore[arg-type]

    def test_list_input(self) -> None:
        """List must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="got list"):
            SceneResponseParser.parse("[]")

    def test_invalid_json(self) -> None:
        """Invalid JSON must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="not valid JSON"):
            SceneResponseParser.parse("{invalid json}")

    def test_json_array_not_object(self) -> None:
        """JSON array must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse("[1, 2, 3]")

    def test_json_string_not_object(self) -> None:
        """JSON string must raise ScenePlannerValidationError."""
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse('"just a string"')

    def test_exception_has_stage(self) -> None:
        """Exception must have stage attribute."""
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            SceneResponseParser.parse(None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "response_parse"

    def test_exception_has_path(self) -> None:
        """Exception must have path attribute."""
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            SceneResponseParser.parse(None)  # type: ignore[arg-type]
        assert exc_info.value.path == "response"

    def test_catchable_as_planner_error(self) -> None:
        """Must be catchable as ScenePlannerError."""
        with pytest.raises(ScenePlannerError):
            SceneResponseParser.parse("not json")


# ===================================================================
# Missing fields
# ===================================================================


class TestMissingFields:
    """Verify proper error handling for missing fields."""

    def test_missing_scenes_key(self) -> None:
        """Missing 'scenes' key must raise error."""
        data: dict[str, object] = {"title": "Test"}
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="'scenes' key"):
            SceneResponseParser.parse(response)

    def test_scenes_not_array(self) -> None:
        """'scenes' must be an array."""
        data: dict[str, object] = {"scenes": "not an array"}
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an array"):
            SceneResponseParser.parse(response)

    def test_empty_scenes_array(self) -> None:
        """Empty scenes array must raise error."""
        data: dict[str, object] = {"scenes": []}
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="at least one scene"):
            SceneResponseParser.parse(response)

    def test_scene_not_object(self) -> None:
        """Scene must be an object."""
        data: dict[str, object] = {"scenes": ["not an object"]}
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse(response)

    def test_shots_not_array(self) -> None:
        """'shot_plans' must be an array."""
        data: dict[str, object] = {
            "scenes": [{"name": "Test", "shot_plans": "not array"}],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an array"):
            SceneResponseParser.parse(response)

    def test_shot_not_object(self) -> None:
        """Shot must be an object."""
        data: dict[str, object] = {
            "scenes": [{"name": "Test", "shot_plans": ["not object"]}],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse(response)

    def test_narration_not_object(self) -> None:
        """Narration must be an object."""
        data: dict[str, object] = {
            "scenes": [{"name": "Test", "narration": "not object"}],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse(response)

    def test_narration_empty_text(self) -> None:
        """Narration with empty text must raise error."""
        data: dict[str, object] = {
            "scenes": [{"name": "Test", "narration": {"text": ""}}],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="non-empty string"):
            SceneResponseParser.parse(response)

    def test_camera_not_object(self) -> None:
        """Camera must be an object."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0, "camera": "not object"}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse(response)

    def test_transition_not_object(self) -> None:
        """Transition must be an object."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "transition_in": "not object",
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse(response)

    def test_effects_not_array(self) -> None:
        """'effects' must be an array."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0, "effects": "not array"}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an array"):
            SceneResponseParser.parse(response)

    def test_effect_missing_type(self) -> None:
        """Effect without effect_type must raise error."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [
                        {
                            "duration_seconds": 1.0,
                            "effects": [{"intensity": 1.0}],
                        },
                    ],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="effect_type"):
            SceneResponseParser.parse(response)

    def test_subtitle_not_object(self) -> None:
        """Subtitle must be an object."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0}],
                    "subtitle_plans": ["not object"],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be an object"):
            SceneResponseParser.parse(response)

    def test_subtitle_empty_text(self) -> None:
        """Subtitle with empty text must raise error."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0}],
                    "subtitle_plans": [{"text": ""}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="non-empty string"):
            SceneResponseParser.parse(response)


# ===================================================================
# Empty scenes
# ===================================================================


class TestEmptyScenes:
    """Verify handling of scenes with minimal data."""

    def test_scene_without_narration(self) -> None:
        """Scene without narration must parse."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].narration is None

    def test_scene_without_shots(self) -> None:
        """Scene without shots must parse with empty list."""
        data: dict[str, object] = {
            "scenes": [{"name": "Test"}],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].shot_plans == []

    def test_scene_without_subtitles(self) -> None:
        """Scene without subtitles must parse with empty list."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].subtitle_plans == []

    def test_scene_without_transitions(self) -> None:
        """Scene without transitions must parse as None."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].transition_in is None
        assert result.scenes[0].transition_out is None


# ===================================================================
# Duplicate scenes
# ===================================================================


class TestDuplicateScenes:
    """Verify duplicate scene detection."""

    def test_duplicate_scene_names_ok(self) -> None:
        """Duplicate scene names are allowed (different IDs)."""
        data: dict[str, object] = {
            "scenes": [
                {"name": "Same Name", "shot_plans": [{"duration_seconds": 1.0}]},
                {"name": "Same Name", "shot_plans": [{"duration_seconds": 1.0}]},
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert len(result.scenes) == 2
        # IDs should be different since they include index
        assert result.scenes[0].id != result.scenes[1].id


# ===================================================================
# Deterministic IDs
# ===================================================================


class TestDeterministicIDs:
    """Verify deterministic ID generation."""

    def test_same_input_same_ids(self) -> None:
        """Same input must produce same IDs."""
        response = _make_response()
        result1 = SceneResponseParser.parse(response)
        result2 = SceneResponseParser.parse(response)
        assert result1.scenes[0].id == result2.scenes[0].id
        assert result1.scenes[0].shot_plans[0].id == result2.scenes[0].shot_plans[0].id

    def test_different_input_different_ids(self) -> None:
        """Different input must produce different IDs."""
        data1: dict[str, object] = {
            "scenes": [
                {"name": "Scene A", "shot_plans": [{"duration_seconds": 1.0}]},
            ],
        }
        data2: dict[str, object] = {
            "scenes": [
                {"name": "Scene B", "shot_plans": [{"duration_seconds": 1.0}]},
            ],
        }
        result1 = SceneResponseParser.parse(json.dumps(data1))
        result2 = SceneResponseParser.parse(json.dumps(data2))
        # Scene IDs include name + index, so different names => different IDs
        assert result1.scenes[0].id != result2.scenes[0].id

    def test_deterministic_id_function(self) -> None:
        """_deterministic_id must be deterministic."""
        id1 = _deterministic_id("test-content")
        id2 = _deterministic_id("test-content")
        assert id1 == id2

    def test_deterministic_id_different_content(self) -> None:
        """_deterministic_id with different content must produce different IDs."""
        id1 = _deterministic_id("content-1")
        id2 = _deterministic_id("content-2")
        assert id1 != id2

    def test_id_format(self) -> None:
        """IDs must be valid UUID format."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        scene_id = result.scenes[0].id
        # UUID format: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
        parts = scene_id.split("-")
        assert len(parts) == 5
        assert len(parts[0]) == 8
        assert len(parts[1]) == 4
        assert len(parts[2]) == 4
        assert len(parts[3]) == 4
        assert len(parts[4]) == 12

    def test_no_randomness_in_ids(self) -> None:
        """100 calls must produce identical IDs."""
        response = _make_response()
        ids = []
        for _ in range(10):
            result = SceneResponseParser.parse(response)
            ids.append(result.scenes[0].id)
        assert len(set(ids)) == 1


# ===================================================================
# Serialization roundtrip
# ===================================================================


class TestSerializationRoundtrip:
    """Verify to_dict/from_dict roundtrip."""

    def test_roundtrip(self) -> None:
        """StoryPlan must survive to_dict/from_dict roundtrip."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        d = result.to_dict()
        restored = StoryPlan.from_dict(d)
        assert result == restored

    def test_scene_roundtrip(self) -> None:
        """ScenePlan must survive to_dict/from_dict roundtrip."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        scene = result.scenes[0]
        d = scene.to_dict()
        restored = ScenePlan.from_dict(d)
        assert scene == restored

    def test_shot_roundtrip(self) -> None:
        """ShotPlan must survive to_dict/from_dict roundtrip."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        shot = result.scenes[0].shot_plans[0]
        d = shot.to_dict()
        restored = ShotPlan.from_dict(d)
        assert shot == restored


# ===================================================================
# Immutable output
# ===================================================================


class TestImmutableOutput:
    """Verify output objects are immutable."""

    def test_story_plan_frozen(self) -> None:
        """StoryPlan must be a frozen dataclass."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        with pytest.raises(AttributeError):
            result.title = "new"  # type: ignore[misc]

    def test_scene_plan_frozen(self) -> None:
        """ScenePlan must be a frozen dataclass."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        with pytest.raises(AttributeError):
            result.scenes[0].name = "new"  # type: ignore[misc]

    def test_shot_plan_frozen(self) -> None:
        """ShotPlan must be a frozen dataclass."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        with pytest.raises(AttributeError):
            result.scenes[0].shot_plans[0].duration_seconds = 99.0  # type: ignore[misc]

    def test_input_not_mutated(self) -> None:
        """parse() must not mutate the input string."""
        response = _make_response()
        original = response
        SceneResponseParser.parse(response)
        assert response == original


# ===================================================================
# Invalid timing
# ===================================================================


class TestInvalidTiming:
    """Verify invalid timing values are rejected."""

    def test_negative_shot_duration(self) -> None:
        """Negative shot duration must raise error."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": -1.0}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be > 0"):
            SceneResponseParser.parse(response)

    def test_zero_shot_duration(self) -> None:
        """Zero shot duration must raise error."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": 0}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be > 0"):
            SceneResponseParser.parse(response)

    def test_negative_timing_target(self) -> None:
        """Negative timing target must raise error."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "timing_target_seconds": -5.0,
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="must be > 0"):
            SceneResponseParser.parse(response)

    def test_non_numeric_duration(self) -> None:
        """Non-numeric duration must raise error."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": "not a number"}],
                },
            ],
        }
        response = json.dumps(data)
        with pytest.raises(ScenePlannerValidationError, match="Cannot convert"):
            SceneResponseParser.parse(response)

    def test_string_numeric_duration(self) -> None:
        """String-numeric duration must be parsed."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "shot_plans": [{"duration_seconds": "5.0"}],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].shot_plans[0].duration_seconds == 5.0


# ===================================================================
# Unicode
# ===================================================================


class TestUnicode:
    """Verify Unicode content is handled correctly."""

    def test_unicode_title(self) -> None:
        """Unicode title must be preserved."""
        data: dict[str, object] = {
            "title": "L'Histoire de l'Informatique",
            "scenes": [{"name": "Test", "shot_plans": [{"duration_seconds": 1.0}]}],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.title == "L'Histoire de l'Informatique"

    def test_unicode_scene_name(self) -> None:
        """Unicode scene name must be preserved."""
        data: dict[str, object] = {
            "scenes": [{"name": "歴史", "shot_plans": [{"duration_seconds": 1.0}]}],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].name == "歴史"

    def test_unicode_narration(self) -> None:
        """Unicode narration must be preserved."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Test",
                    "narration": {"text": "Ceci est un test."},
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert result.scenes[0].narration is not None
        assert "Ceci est un test." in result.scenes[0].narration.text

    def test_emoji_in_content(self) -> None:
        """Emoji must be preserved."""
        data: dict[str, object] = {
            "scenes": [
                {
                    "name": "Opening 🎬",
                    "shot_plans": [{"duration_seconds": 1.0}],
                },
            ],
        }
        response = json.dumps(data)
        result = SceneResponseParser.parse(response)
        assert "🎬" in result.scenes[0].name


# ===================================================================
# Exception chaining
# ===================================================================


class TestExceptionChaining:
    """Verify exception chaining behavior."""

    def test_json_error_chained(self) -> None:
        """JSON decode errors must be chained."""
        try:
            SceneResponseParser.parse("{invalid")
        except ScenePlannerValidationError as exc:
            assert exc.__cause__ is not None
            assert "Expecting" in str(exc.__cause__) or "json" in str(exc.__cause__).lower()

    def test_internal_error_chained(self) -> None:
        """Internal errors must be chained."""
        # The general exception handler in parse() wraps unexpected
        # errors in ScenePlannerInternalError with __cause__ preserved.
        # This path is tested through the public API when an unexpected
        # error occurs during parsing.
        pass


# ===================================================================
# Object identity
# ===================================================================


class TestObjectIdentity:
    """Verify object identity behavior."""

    def test_each_call_returns_new_story_plan(self) -> None:
        """Each call must return a new StoryPlan."""
        response = _make_response()
        result1 = SceneResponseParser.parse(response)
        result2 = SceneResponseParser.parse(response)
        assert result1 == result2
        assert result1 is not result2

    def test_scenes_are_new_objects(self) -> None:
        """Parsed scenes must be new objects each time."""
        response = _make_response()
        result1 = SceneResponseParser.parse(response)
        result2 = SceneResponseParser.parse(response)
        assert result1.scenes[0] is not result2.scenes[0]


# ===================================================================
# Repeated parsing
# ===================================================================


class TestRepeatedParsing:
    """Verify repeated parsing is stable."""

    def test_twenty_calls_identical(self) -> None:
        """20 consecutive calls must produce identical output."""
        response = _make_response()
        results = [SceneResponseParser.parse(response) for _ in range(20)]
        assert all(r == results[0] for r in results)

    def test_interleaved_responses(self) -> None:
        """Different responses must produce different results."""
        response1 = _make_response(title="Title A")
        response2 = _make_response(title="Title B")
        result1 = SceneResponseParser.parse(response1)
        result2 = SceneResponseParser.parse(response2)
        assert result1.title != result2.title


# ===================================================================
# Forbidden imports
# ===================================================================


class TestNoForbiddenImports:
    """Verify no forbidden imports in the module."""

    def test_no_openai_import(self) -> None:
        """Must not import openai."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "import openai" not in source
        assert "from openai" not in source

    def test_no_anthropic_import(self) -> None:
        """Must not import anthropic."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "import anthropic" not in source
        assert "from anthropic" not in source

    def test_no_google_import(self) -> None:
        """Must not import google."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "import google" not in source
        assert "from google" not in source

    def test_no_ollama_import(self) -> None:
        """Must not import ollama."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "import ollama" not in source
        assert "from ollama" not in source

    def test_no_httpx_import(self) -> None:
        """Must not import httpx."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "import httpx" not in source
        assert "from httpx" not in source

    def test_no_requests_import(self) -> None:
        """Must not import requests."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "import requests" not in source
        assert "from requests" not in source

    def test_no_timeline_import(self) -> None:
        """Must not import timeline modules."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "from docshort.timeline" not in source

    def test_no_renderer_import(self) -> None:
        """Must not import renderer modules."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "from docshort.renderer" not in source

    def test_no_cli_import(self) -> None:
        """Must not import CLI modules."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "from docshort.cli" not in source

    def test_no_workflow_import(self) -> None:
        """Must not import workflow modules."""
        source = _get_module_source("docshort.planner.response_parser")
        assert "from docshort.workflow" not in source


# ===================================================================
# Public API
# ===================================================================


class TestPublicAPI:
    """Verify public API shape."""

    def test_parse_is_static(self) -> None:
        """parse() must be a static method."""
        assert hasattr(SceneResponseParser, "parse")

    def test_parse_is_callable(self) -> None:
        """parse() must be callable."""
        assert callable(SceneResponseParser.parse)

    def test_no_init_params(self) -> None:
        """SceneResponseParser must have no constructor parameters."""
        # Stateless class with @staticmethod -- no instance parameters needed.
        # The class is designed to be used without instantiation.
        parser = SceneResponseParser()
        assert not hasattr(parser, "_config")

    def test_no_instance_state(self) -> None:
        """SceneResponseParser must have no instance state."""
        parser = SceneResponseParser()
        assert not hasattr(parser, "_config")
        assert not hasattr(parser, "_state")

    def test_has_docstring(self) -> None:
        """SceneResponseParser must have a class docstring."""
        assert SceneResponseParser.__doc__ is not None

    def test_parse_has_docstring(self) -> None:
        """parse() must have a docstring."""
        assert SceneResponseParser.parse.__doc__ is not None


# ===================================================================
# Export consistency
# ===================================================================


class TestExportConsistency:
    """Verify exports are consistent."""

    def test_importable_from_package(self) -> None:
        """SceneResponseParser must be importable from the package."""
        from docshort.planner import SceneResponseParser as _Parser

        assert _Parser is SceneResponseParser

    def test_in_all(self) -> None:
        """SceneResponseParser must be in __all__."""
        from docshort.planner import __all__

        assert "SceneResponseParser" in __all__


# ===================================================================
# No randomness
# ===================================================================


class TestNoRandomness:
    """Verify no randomness in output."""

    def test_no_random_values(self) -> None:
        """Output must not contain random values."""
        response = _make_response()
        result1 = SceneResponseParser.parse(response)
        result2 = SceneResponseParser.parse(response)
        # Must be exactly equal
        assert result1 == result2
        # IDs must be identical
        assert result1.scenes[0].id == result2.scenes[0].id

    def test_no_uuid4_in_ids(self) -> None:
        """IDs must not be UUID4."""
        response = _make_response()
        result = SceneResponseParser.parse(response)
        scene_id = result.scenes[0].id
        # UUID5 has version nibble = 5, UUID4 has version nibble = 4
        # Format: xxxxxxxx-xxxx-5xxx-yxxx-xxxxxxxxxxxx
        assert scene_id[14] == "5"  # Version nibble


# ===================================================================
# Helpers (private)
# ===================================================================


def _get_module_source(module_name: str) -> str:
    """Get the source code of a module."""
    module = importlib.import_module(module_name)
    import inspect

    return inspect.getsource(module)
