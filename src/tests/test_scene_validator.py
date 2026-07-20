"""Tests for Scene Planner validation layer.

Covers validate_scene_plan_request() and validate_story_plan()
with tests for:

    - Valid requests passing validation
    - Missing/empty required fields
    - Invalid language codes
    - Invalid duration values
    - Invalid transition types
    - Invalid camera motion values
    - Invalid effect types
    - ID uniqueness violations
    - Subtitle timing violations
    - Narration volume violations
    - Shot duration bounds
    - Scene plan edge cases

Models validate themselves in ``__post_init__`` (raising ``ValueError``).
The validator provides defense-in-depth by raising
``ScenePlannerValidationError`` for the same invariants.  Tests that
exercise the validator layer bypass ``__post_init__`` via
``object.__setattr__`` so the validator actually inspects the data.
"""

from __future__ import annotations

import pytest

from docshort.planner.exceptions import ScenePlannerValidationError
from docshort.planner.models import (
    CameraPlan,
    EffectPlan,
    NarrationPlan,
    ScenePlan,
    ScenePlanRequest,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
)
from docshort.planner.validator import (
    validate_scene_plan_request,
    validate_story_plan,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_request(**kwargs: object) -> ScenePlanRequest:
    """Create a minimal valid ScenePlanRequest."""
    defaults: dict[str, object] = {
        "script_id": "script-001",
        "scenes": [{"id": "sc-1", "narration": "Hello"}],
    }
    defaults.update(kwargs)
    return ScenePlanRequest(**defaults)  # type: ignore[arg-type]


def _make_story(**kwargs: object) -> StoryPlan:
    """Create a minimal valid StoryPlan."""
    shot = ShotPlan(id="shot-1", duration_seconds=5.0)
    scene = ScenePlan(id="scene-1", shot_plans=[shot])
    defaults: dict[str, object] = {
        "scenes": [scene],
    }
    defaults.update(kwargs)
    return StoryPlan(**defaults)  # type: ignore[arg-type]


def _raw(cls: type, **fields: object) -> object:
    """Create a model instance bypassing ``__post_init__`` validation.

    Uses ``object.__setattr__`` to populate frozen dataclass fields
    without triggering the ``__post_init__`` invariants.  This allows
    the validator tests to supply deliberately invalid field values so
    that the validator's own checks can be exercised.
    """
    instance = object.__new__(cls)
    for name, value in fields.items():
        object.__setattr__(instance, name, value)
    return instance


# ============================================================================
# validate_scene_plan_request
# ============================================================================


class TestValidateScenePlanRequest:
    """Test validate_scene_plan_request()."""

    def test_valid_request_passes(self) -> None:
        req = _make_request()
        validate_scene_plan_request(req)  # Should not raise

    def test_valid_request_multiple_scenes(self) -> None:
        scenes = [
            {"id": "sc-1", "narration": "Scene 1"},
            {"id": "sc-2", "narration": "Scene 2"},
        ]
        req = _make_request(scenes=scenes)
        validate_scene_plan_request(req)

    def test_empty_script_id_fails(self) -> None:
        # Bypass __post_init__ so the validator sees the empty script_id.
        req = _raw(
            ScenePlanRequest,
            script_id="",
            language="en",
            target_duration_seconds=None,
            scenes=[{"id": "sc-1", "narration": "Hello"}],
        )
        with pytest.raises(ScenePlannerValidationError, match="script_id"):
            validate_scene_plan_request(req)  # type: ignore[arg-type]

    def test_empty_scenes_fails(self) -> None:
        req = _make_request(scenes=[])
        with pytest.raises(ScenePlannerValidationError, match="scenes"):
            validate_scene_plan_request(req)

    def test_invalid_language_fails(self) -> None:
        req = _make_request(language="english")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            validate_scene_plan_request(req)

    def test_invalid_language_numeric(self) -> None:
        req = _make_request(language="12")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            validate_scene_plan_request(req)

    def test_invalid_language_too_long(self) -> None:
        req = _make_request(language="eng")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            validate_scene_plan_request(req)

    def test_invalid_language_single_char(self) -> None:
        req = _make_request(language="e")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            validate_scene_plan_request(req)

    def test_invalid_language_uppercase(self) -> None:
        req = _make_request(language="EN")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            validate_scene_plan_request(req)

    def test_valid_languages(self) -> None:
        for lang in ("en", "fr", "de", "ja", "es", "zh"):
            req = _make_request(language=lang)
            validate_scene_plan_request(req)

    def test_invalid_duration_zero(self) -> None:
        req = _raw(
            ScenePlanRequest,
            script_id="script-001",
            language="en",
            target_duration_seconds=0.0,
            scenes=[{"id": "sc-1", "narration": "Hello"}],
        )
        with pytest.raises(ScenePlannerValidationError, match="target_duration_seconds"):
            validate_scene_plan_request(req)  # type: ignore[arg-type]

    def test_invalid_duration_negative(self) -> None:
        req = _raw(
            ScenePlanRequest,
            script_id="script-001",
            language="en",
            target_duration_seconds=-30.0,
            scenes=[{"id": "sc-1", "narration": "Hello"}],
        )
        with pytest.raises(ScenePlannerValidationError, match="target_duration_seconds"):
            validate_scene_plan_request(req)  # type: ignore[arg-type]

    def test_valid_duration(self) -> None:
        req = _make_request(target_duration_seconds=60.0)
        validate_scene_plan_request(req)

    def test_none_duration_valid(self) -> None:
        req = _make_request(target_duration_seconds=None)
        validate_scene_plan_request(req)

    def test_scene_not_dict_fails(self) -> None:
        req = _make_request(scenes=["not-a-dict"])
        with pytest.raises(ScenePlannerValidationError, match="must be a dict"):
            validate_scene_plan_request(req)

    def test_scene_missing_id_fails(self) -> None:
        req = _make_request(scenes=[{"narration": "Hello"}])
        with pytest.raises(ScenePlannerValidationError, match="id"):
            validate_scene_plan_request(req)

    def test_scene_empty_id_fails(self) -> None:
        req = _make_request(scenes=[{"id": "", "narration": "Hello"}])
        with pytest.raises(ScenePlannerValidationError, match="id"):
            validate_scene_plan_request(req)

    def test_scene_invalid_duration_fails(self) -> None:
        req = _make_request(scenes=[{"id": "sc1", "estimated_duration_seconds": 0.0}])
        with pytest.raises(
            ScenePlannerValidationError,
            match="estimated_duration_seconds",
        ):
            validate_scene_plan_request(req)

    def test_scene_negative_duration_fails(self) -> None:
        req = _make_request(scenes=[{"id": "sc1", "estimated_duration_seconds": -5.0}])
        with pytest.raises(
            ScenePlannerValidationError,
            match="estimated_duration_seconds",
        ):
            validate_scene_plan_request(req)

    def test_valid_scene_with_duration(self) -> None:
        req = _make_request(scenes=[{"id": "sc1", "estimated_duration_seconds": 10.0}])
        validate_scene_plan_request(req)

    def test_valid_scene_without_duration(self) -> None:
        req = _make_request(scenes=[{"id": "sc1", "narration": "Hello"}])
        validate_scene_plan_request(req)

    def test_first_error_reported(self) -> None:
        """Verify that validation stops at the first error."""
        req = _raw(
            ScenePlanRequest,
            script_id="",
            language="en",
            target_duration_seconds=None,
            scenes=[],
        )
        with pytest.raises(ScenePlannerValidationError) as exc_info:
            validate_scene_plan_request(req)  # type: ignore[arg-type]
        assert "script_id" in str(exc_info.value)


# ============================================================================
# validate_story_plan
# ============================================================================


class TestValidateStoryPlan:
    """Test validate_story_plan()."""

    def test_valid_story_passes(self) -> None:
        story = _make_story()
        validate_story_plan(story)

    def test_empty_scenes_fails(self) -> None:
        story = StoryPlan(scenes=[])
        with pytest.raises(ScenePlannerValidationError, match="scenes"):
            validate_story_plan(story)

    def test_invalid_language_fails(self) -> None:
        story = _make_story(language="invalid")
        with pytest.raises(ScenePlannerValidationError, match="language"):
            validate_story_plan(story)

    def test_valid_language_variants(self) -> None:
        for lang in ("en", "fr", "de", "ja"):
            story = _make_story(language=lang)
            validate_story_plan(story)

    def test_duplicate_scene_ids_fails(self) -> None:
        shot = ShotPlan(id="s1", duration_seconds=5.0)
        scene1 = ScenePlan(id="same-id", shot_plans=[shot])
        scene2 = ScenePlan(id="same-id", shot_plans=[shot])
        story = StoryPlan(scenes=[scene1, scene2])
        with pytest.raises(ScenePlannerValidationError, match="Duplicate"):
            validate_story_plan(story)

    def test_unique_scene_ids_pass(self) -> None:
        shot = ShotPlan(id="s1", duration_seconds=5.0)
        scene1 = ScenePlan(id="sc-1", shot_plans=[shot])
        scene2 = ScenePlan(id="sc-2", shot_plans=[shot])
        story = StoryPlan(scenes=[scene1, scene2])
        validate_story_plan(story)

    def test_invalid_target_duration_fails(self) -> None:
        story = _make_story(target_duration_seconds=0.0)
        with pytest.raises(
            ScenePlannerValidationError,
            match="target_duration_seconds",
        ):
            validate_story_plan(story)

    def test_negative_target_duration_fails(self) -> None:
        story = _make_story(target_duration_seconds=-10.0)
        with pytest.raises(
            ScenePlannerValidationError,
            match="target_duration_seconds",
        ):
            validate_story_plan(story)

    def test_valid_target_duration(self) -> None:
        story = _make_story(target_duration_seconds=60.0)
        validate_story_plan(story)

    def test_scene_empty_id_fails(self) -> None:
        # Bypass __post_init__ so the validator sees the empty id.
        scene = _raw(ScenePlan, id="", shot_plans=[])
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="ScenePlan.id"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_duplicate_shot_ids_fails(self) -> None:
        shot1 = ShotPlan(id="same", duration_seconds=5.0)
        shot2 = ShotPlan(id="same", duration_seconds=3.0)
        scene = ScenePlan(id="sc1", shot_plans=[shot1, shot2])
        story = StoryPlan(scenes=[scene])
        with pytest.raises(ScenePlannerValidationError, match="Duplicate ShotPlan"):
            validate_story_plan(story)

    def test_duplicate_subtitle_ids_fails(self) -> None:
        sub1 = SubtitlePlan(id="same", text="a", start_seconds=0.0, end_seconds=1.0)
        sub2 = SubtitlePlan(id="same", text="b", start_seconds=1.0, end_seconds=2.0)
        scene = ScenePlan(id="sc1", subtitle_plans=[sub1, sub2])
        story = StoryPlan(scenes=[scene])
        with pytest.raises(ScenePlannerValidationError, match="Duplicate SubtitlePlan"):
            validate_story_plan(story)

    def test_invalid_transition_type_fails(self) -> None:
        tp = _raw(
            TransitionPlan,
            transition_type="invalid",
            duration_seconds=1.0,
            direction="in-out",
            parameters={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            transition_in=tp,
            shot_plans=[],
            subtitle_plans=[],
            narration=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="transition_type"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_invalid_transition_duration_fails(self) -> None:
        tp = _raw(
            TransitionPlan,
            transition_type="crossfade",
            duration_seconds=-1.0,
            direction="in-out",
            parameters={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            transition_out=tp,
            shot_plans=[],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="duration_seconds"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_transition_duration_over_max_fails(self) -> None:
        tp = TransitionPlan(duration_seconds=20.0)
        scene = ScenePlan(id="sc1", transition_in=tp)
        story = StoryPlan(scenes=[scene])
        with pytest.raises(ScenePlannerValidationError, match="duration_seconds"):
            validate_story_plan(story)

    def test_invalid_transition_direction_fails(self) -> None:
        tp = _raw(
            TransitionPlan,
            transition_type="crossfade",
            duration_seconds=1.0,
            direction="sideways",
            parameters={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            transition_in=tp,
            shot_plans=[],
            subtitle_plans=[],
            narration=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="direction"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_invalid_camera_motion_fails(self) -> None:
        cam = _raw(
            CameraPlan,
            motion_preset="invalid-motion",
            easing="linear",
            zoom_start=1.0,
            zoom_end=1.0,
            pan_x=0.0,
            pan_y=0.0,
            metadata={},
        )
        shot = _raw(
            ShotPlan,
            id="s1",
            duration_seconds=5.0,
            camera=cam,
            effects=[],
            visual_description=None,
            asset_type=None,
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            shot_plans=[shot],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="motion_preset"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_invalid_camera_easing_fails(self) -> None:
        cam = _raw(
            CameraPlan,
            motion_preset="static",
            easing="invalid-easing",
            zoom_start=1.0,
            zoom_end=1.0,
            pan_x=0.0,
            pan_y=0.0,
            metadata={},
        )
        shot = _raw(
            ShotPlan,
            id="s1",
            duration_seconds=5.0,
            camera=cam,
            effects=[],
            visual_description=None,
            asset_type=None,
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            shot_plans=[shot],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="easing"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_invalid_effect_type_fails(self) -> None:
        eff = _raw(EffectPlan, effect_type="invalid-effect", intensity=1.0, parameters={})
        shot = _raw(
            ShotPlan,
            id="s1",
            duration_seconds=5.0,
            effects=[eff],
            camera=None,
            visual_description=None,
            asset_type=None,
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            shot_plans=[shot],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="effect_type"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_shot_duration_zero_fails(self) -> None:
        shot = _raw(
            ShotPlan,
            id="s1",
            duration_seconds=0.0,
            camera=None,
            effects=[],
            visual_description=None,
            asset_type=None,
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            shot_plans=[shot],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="duration_seconds"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_shot_duration_below_min_fails(self) -> None:
        shot = ShotPlan(id="s1", duration_seconds=0.001)
        scene = ScenePlan(id="sc1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        with pytest.raises(ScenePlannerValidationError, match="duration_seconds"):
            validate_story_plan(story)

    def test_shot_duration_above_max_fails(self) -> None:
        shot = ShotPlan(id="s1", duration_seconds=500.0)
        scene = ScenePlan(id="sc1", shot_plans=[shot])
        story = StoryPlan(scenes=[scene])
        with pytest.raises(ScenePlannerValidationError, match="duration_seconds"):
            validate_story_plan(story)

    def test_shot_invalid_asset_type_fails(self) -> None:
        shot = _raw(
            ShotPlan,
            id="s1",
            duration_seconds=5.0,
            asset_type="invalid",
            camera=None,
            effects=[],
            visual_description=None,
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            shot_plans=[shot],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="asset_type"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_shot_empty_id_fails(self) -> None:
        shot = _raw(
            ShotPlan,
            id="",
            duration_seconds=5.0,
            camera=None,
            effects=[],
            visual_description=None,
            asset_type=None,
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            shot_plans=[shot],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="ShotPlan.id"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_subtitle_empty_id_fails(self) -> None:
        sub = _raw(
            SubtitlePlan,
            id="",
            text="t",
            start_seconds=0.0,
            end_seconds=1.0,
            playback_behavior="pop-on",
            word_timings=[],
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            subtitle_plans=[sub],
            shot_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="SubtitlePlan.id"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_subtitle_empty_text_fails(self) -> None:
        sub = _raw(
            SubtitlePlan,
            id="s1",
            text="",
            start_seconds=0.0,
            end_seconds=1.0,
            playback_behavior="pop-on",
            word_timings=[],
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            subtitle_plans=[sub],
            shot_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="SubtitlePlan.text"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_subtitle_invalid_playback_fails(self) -> None:
        sub = _raw(
            SubtitlePlan,
            id="s1",
            text="t",
            start_seconds=0.0,
            end_seconds=1.0,
            playback_behavior="invalid",
            word_timings=[],
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            subtitle_plans=[sub],
            shot_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="playback_behavior"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_subtitle_timing_invalid_fails(self) -> None:
        sub = _raw(
            SubtitlePlan,
            id="s1",
            text="t",
            start_seconds=2.0,
            end_seconds=1.0,
            playback_behavior="pop-on",
            word_timings=[],
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            subtitle_plans=[sub],
            shot_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="end_seconds"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_subtitle_start_negative_fails(self) -> None:
        sub = _raw(
            SubtitlePlan,
            id="s1",
            text="t",
            start_seconds=-1.0,
            end_seconds=1.0,
            playback_behavior="pop-on",
            word_timings=[],
            metadata={},
        )
        scene = _raw(
            ScenePlan,
            id="sc1",
            subtitle_plans=[sub],
            shot_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="start_seconds"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_narration_empty_text_fails(self) -> None:
        narr = _raw(NarrationPlan, text="", voice=None, volume=1.0, metadata={})
        scene = _raw(
            ScenePlan,
            id="sc1",
            narration=narr,
            shot_plans=[],
            subtitle_plans=[],
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="NarrationPlan.text"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_narration_volume_over_max_fails(self) -> None:
        narr = _raw(NarrationPlan, text="test", voice=None, volume=3.0, metadata={})
        scene = _raw(
            ScenePlan,
            id="sc1",
            narration=narr,
            shot_plans=[],
            subtitle_plans=[],
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="volume"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_narration_volume_negative_fails(self) -> None:
        narr = _raw(NarrationPlan, text="test", voice=None, volume=-0.5, metadata={})
        scene = _raw(
            ScenePlan,
            id="sc1",
            narration=narr,
            shot_plans=[],
            subtitle_plans=[],
            transition_in=None,
            transition_out=None,
            timing_target_seconds=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="volume"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_scene_timing_negative_fails(self) -> None:
        scene = _raw(
            ScenePlan,
            id="sc1",
            timing_target_seconds=-5.0,
            shot_plans=[],
            subtitle_plans=[],
            narration=None,
            transition_in=None,
            transition_out=None,
            name=None,
        )
        story = _raw(
            StoryPlan, scenes=[scene], language="en", target_duration_seconds=None, title=None
        )
        with pytest.raises(ScenePlannerValidationError, match="timing_target_seconds"):
            validate_story_plan(story)  # type: ignore[arg-type]

    def test_multiple_scenes_all_validated(self) -> None:
        shot1 = ShotPlan(id="s1", duration_seconds=5.0)
        shot2 = ShotPlan(id="s2", duration_seconds=3.0)
        scene1 = ScenePlan(id="sc1", shot_plans=[shot1])
        scene2 = ScenePlan(id="sc2", shot_plans=[shot2])
        story = StoryPlan(scenes=[scene1, scene2])
        validate_story_plan(story)

    def test_complex_valid_story(self) -> None:
        """Test a complex but valid story plan."""
        shot1 = ShotPlan(
            id="s1",
            duration_seconds=5.0,
            visual_description="Mountain vista",
            camera=CameraPlan(motion_preset="pan-left"),
            effects=[EffectPlan(effect_type="color-grade")],
        )
        shot2 = ShotPlan(
            id="s2",
            duration_seconds=3.0,
            visual_description="Close-up",
        )
        sub = SubtitlePlan(
            id="sub1",
            text="Welcome",
            start_seconds=0.0,
            end_seconds=2.0,
            playback_behavior="karaoke",
        )
        narr = NarrationPlan(text="Welcome to our documentary")
        scene = ScenePlan(
            id="sc1",
            name="Introduction",
            shot_plans=[shot1, shot2],
            narration=narr,
            subtitle_plans=[sub],
            transition_in=TransitionPlan(transition_type="fade-from-black"),
            transition_out=TransitionPlan(transition_type="fade-to-black"),
            timing_target_seconds=15.0,
        )
        story = StoryPlan(
            scenes=[scene],
            title="Nature Documentary",
            target_duration_seconds=60.0,
        )
        validate_story_plan(story)
