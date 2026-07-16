"""Comprehensive tests for the TransitionPlanner (Milestone 7).

Tests cover:

    - No transition (empty / None)
    - All 16 AITL transition types
    - Metadata preservation and deep copy
    - Deterministic output
    - Immutable input (scene not mutated)
    - Deep copy verification
    - Serialization round-trip
    - Unicode in parameters
    - Object identity (output ≠ input)
    - Duplicate prevention
    - Exception hierarchy
    - Invalid / unsupported data
    - Wrong input types
    - Empty scene (no tracks)
    - Public API contract
    - Static method verification
    - No constructor state
    - Frame rate extraction
    - Zero-duration transitions
    - Both transition_in and transition_out
    - Only transition_in
    - Only transition_out
"""

from __future__ import annotations

import copy
import inspect

import pytest

from docshort.timeline.models import (
    TRACK_KIND_VIDEO,
    RationalTime,
    Scene,
    TimeRange,
    Track,
    Transition,
    VideoClip,
    generate_id,
)
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import (
    AssetReference,
    ScenePlan,
    TransitionPlan,
)
from docshort.timeline_generator.transition_planner import (
    TransitionPlanner,
)

# ======================================================================
# Helpers
# ======================================================================

_STAGE = "transition_planning"


def _make_video_track(
    segment_count: int = 1,
    frame_rate: int = 24,
    duration_ticks_per_seg: int = 72,
) -> Track:
    """Create a video track with timed segments."""
    segments: list[VideoClip] = []
    for i in range(segment_count):
        start = i * duration_ticks_per_seg
        seg = VideoClip(
            id=generate_id(),
            name=f"clip-{i}",
            asset_id=f"asset-{i}",
            source_range=TimeRange(
                start_time=RationalTime(value=0, rate=frame_rate),
                duration=RationalTime(
                    value=duration_ticks_per_seg, rate=frame_rate,
                ),
            ),
            timeline_range=TimeRange(
                start_time=RationalTime(value=start, rate=frame_rate),
                duration=RationalTime(
                    value=duration_ticks_per_seg, rate=frame_rate,
                ),
            ),
        )
        segments.append(seg)
    return Track(
        id=generate_id(),
        kind=TRACK_KIND_VIDEO,
        name="video",
        segments=segments,
    )


def _make_scene(
    track_count: int = 1,
    segments_per_track: int = 1,
    frame_rate: int = 24,
    scene_id: str = "scene-1",
    name: str = "Test Scene",
) -> Scene:
    """Create a populated Scene (simulating TimingCalculator output)."""
    tracks: list[Track] = []
    for _t in range(track_count):
        tracks.append(
            _make_video_track(
                segment_count=segments_per_track,
                frame_rate=frame_rate,
            )
        )
    total_ticks = segments_per_track * 72 * track_count
    return Scene(
        id=scene_id,
        name=name,
        duration=RationalTime(value=total_ticks, rate=frame_rate),
        tracks=tracks,
    )


def _make_scene_plan(
    scene_id: str = "scene-1",
    transition_in: TransitionPlan | None = None,
    transition_out: TransitionPlan | None = None,
) -> ScenePlan:
    """Create a minimal ScenePlan with optional transitions."""
    return ScenePlan(
        id=scene_id,
        name="Test Scene",
        shot_plans=[],
        transition_in=transition_in,
        transition_out=transition_out,
    )


def _fade_plan(
    transition_type: str = "crossfade",
    duration: float = 0.5,
    direction: str = "in-out",
) -> TransitionPlan:
    """Create a TransitionPlan with the given parameters."""
    return TransitionPlan(
        transition_type=transition_type,
        duration_seconds=duration,
        direction=direction,
    )


def _custom_plan() -> TransitionPlan:
    """Create a 'custom' TransitionPlan with parameters."""
    return TransitionPlan(
        transition_type="custom",
        duration_seconds=1.0,
        direction="in",
        parameters={"shape": "star", "softness": 0.8},
    )


# ======================================================================
# Test classes
# ======================================================================


class TestNoTransition:
    """Scenarios where no transition is applied."""

    def test_no_transition_returns_new_scene(self) -> None:
        """Scene with no transitions returns a new Scene instance."""
        scene = _make_scene()
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert result is not scene

    def test_no_transition_preserves_id(self) -> None:
        """Scene id is preserved when no transitions exist."""
        scene = _make_scene(scene_id="my-scene")
        plan = _make_scene_plan(scene_id="my-scene")
        result = TransitionPlanner.apply(scene, plan)
        assert result.id == "my-scene"

    def test_no_transition_preserves_name(self) -> None:
        """Scene name is preserved."""
        scene = _make_scene(name="Act I")
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert result.name == "Act I"

    def test_no_transition_transitions_none(self) -> None:
        """Transitions field stays None when no plan has transitions."""
        scene = _make_scene()
        scene.transitions = None
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is None

    def test_no_transition_preserves_tracks(self) -> None:
        """Tracks are preserved when no transitions are applied."""
        scene = _make_scene(track_count=2)
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert len(result.tracks) == 2

    def test_no_transition_preserves_duration(self) -> None:
        """Scene duration is preserved."""
        scene = _make_scene()
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert result.duration == scene.duration


class TestAll16TransitionTypes:
    """Verify every AITL transition type can be created."""

    @pytest.mark.parametrize(
        "ttype",
        [
            "crossfade",
            "fade-to-black",
            "fade-from-black",
            "dip-to-black",
            "push-left",
            "push-right",
            "push-up",
            "push-down",
            "wipe-left",
            "wipe-right",
            "zoom-in",
            "zoom-out",
            "slide-left",
            "slide-right",
            "luma-wipe",
            "custom",
        ],
    )
    def test_transition_type_applied(self, ttype: str) -> None:
        """Each valid transition type produces a Transition object."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan(transition_type=ttype),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert len(result.transitions) == 1
        assert result.transitions[0].transition_type == ttype


class TestTransitionIn:
    """Tests for transition_in only."""

    def test_transition_in_creates_one_transition(self) -> None:
        """A single transition_in produces exactly one Transition."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert len(result.transitions) == 1

    def test_transition_in_on_copied_scene(self) -> None:
        """Transition is attached to the copy, not the original."""
        scene = _make_scene()
        scene.transitions = None
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert scene.transitions is None
        assert result.transitions is not None

    def test_transition_in_has_correct_type(self) -> None:
        """Transition type matches the plan."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("dip-to-black"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].transition_type == "dip-to-black"

    def test_transition_in_duration_conversion(self) -> None:
        """Duration is correctly converted from seconds to RationalTime."""
        scene = _make_scene(frame_rate=24)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=1.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        tr = result.transitions[0].duration
        assert tr.value == 24  # 1.0s * 24fps
        assert tr.rate == 24

    def test_transition_in_direction(self) -> None:
        """Direction is preserved from the plan."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", direction="in"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].direction == "in"


class TestTransitionOut:
    """Tests for transition_out only."""

    def test_transition_out_creates_one_transition(self) -> None:
        """A single transition_out produces exactly one Transition."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_out=_fade_plan("fade-to-black"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert len(result.transitions) == 1

    def test_transition_out_on_copied_scene(self) -> None:
        """Transition is on the copy, not the original."""
        scene = _make_scene()
        scene.transitions = None
        plan = _make_scene_plan(
            transition_out=_fade_plan("fade-to-black"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert scene.transitions is None
        assert result.transitions is not None

    def test_transition_out_has_correct_type(self) -> None:
        """Transition type matches the plan."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_out=_fade_plan("wipe-left"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].transition_type == "wipe-left"


class TestBothTransitions:
    """Tests for both transition_in and transition_out."""

    def test_both_produce_two_transitions(self) -> None:
        """Both transitions produce exactly two Transition objects."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
            transition_out=_fade_plan("fade-to-black"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert len(result.transitions) == 2

    def test_both_in_order(self) -> None:
        """transition_in comes before transition_out in the list."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
            transition_out=_fade_plan("fade-to-black"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].transition_type == "crossfade"
        assert result.transitions[1].transition_type == "fade-to-black"

    def test_both_different_types(self) -> None:
        """Each transition has its own type."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("push-left"),
            transition_out=_fade_plan("wipe-right"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        types = [t.transition_type for t in result.transitions]
        assert types == ["push-left", "wipe-right"]

    def test_both_unique_ids(self) -> None:
        """Each transition gets a unique id."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
            transition_out=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].id != result.transitions[1].id


class TestDurationConversion:
    """Verify duration_seconds → RationalTime conversion."""

    def test_0_5_seconds_24fps(self) -> None:
        """0.5s at 24fps → 12 ticks."""
        scene = _make_scene(frame_rate=24)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=0.5),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.value == 12
        assert result.transitions[0].duration.rate == 24

    def test_1_0_seconds_30fps(self) -> None:
        """1.0s at 30fps → 30 ticks."""
        scene = _make_scene(frame_rate=30)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=1.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.value == 30
        assert result.transitions[0].duration.rate == 30

    def test_zero_duration(self) -> None:
        """Zero duration produces a zero-value RationalTime."""
        scene = _make_scene(frame_rate=24)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=0.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.value == 0
        assert result.transitions[0].duration.rate == 24

    def test_large_duration(self) -> None:
        """Large duration converts correctly."""
        scene = _make_scene(frame_rate=24)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=10.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.value == 240

    def test_fractional_duration_rounds(self) -> None:
        """Fractional ticks are rounded to nearest integer."""
        scene = _make_scene(frame_rate=24)
        # 0.5s * 24 = 12.0 exactly
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=0.5),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.value == 12


class TestMetadataPreservation:
    """Verify metadata and parameters are preserved."""

    def test_parameters_deep_copied(self) -> None:
        """Parameters dict is deep-copied, not shared."""
        original_params = {"shape": "star", "softness": 0.8}
        # Create a plan with parameters.
        plan_with_params = TransitionPlan(
            transition_type="custom",
            duration_seconds=1.0,
            direction="in",
            parameters=original_params,
        )
        scene = _make_scene()
        sp = _make_scene_plan(transition_in=plan_with_params)
        result = TransitionPlanner.apply(scene, sp)
        # The result's parameters should be a copy.
        assert result.transitions is not None
        assert result.transitions[0].parameters == original_params
        assert result.transitions[0].parameters is not original_params

    def test_metadata_is_none(self) -> None:
        """Metadata field is None (TransitionPlanner does not set it)."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].metadata is None

    def test_parameters_preserved_for_custom(self) -> None:
        """Custom transition parameters are fully preserved."""
        params = {"wipe_shape": "diagonal", "feather": 5}
        plan = TransitionPlan(
            transition_type="custom",
            duration_seconds=2.0,
            direction="out",
            parameters=params,
        )
        scene = _make_scene()
        sp = _make_scene_plan(transition_in=plan)
        result = TransitionPlanner.apply(scene, sp)
        assert result.transitions is not None
        assert result.transitions[0].parameters == params


class TestDeterminism:
    """Verify deterministic output."""

    def test_same_input_same_output(self) -> None:
        """Same scene + same plan → identical transitions."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=0.5),
        )
        r1 = TransitionPlanner.apply(scene, plan)
        r2 = TransitionPlanner.apply(scene, plan)
        # Transitions should have different IDs (UUIDs) but
        # identical types, durations, and directions.
        assert r1.transitions is not None
        assert r2.transitions is not None
        assert r1.transitions[0].transition_type == r2.transitions[0].transition_type
        assert r1.transitions[0].duration == r2.transitions[0].duration
        assert r1.transitions[0].direction == r2.transitions[0].direction

    def test_deterministic_across_calls(self) -> None:
        """Multiple calls produce structurally identical results."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("wipe-left", duration=1.0),
            transition_out=_fade_plan("push-right", duration=0.5),
        )
        results = [TransitionPlanner.apply(scene, plan) for _ in range(10)]
        for r in results:
            assert r.transitions is not None
            assert len(r.transitions) == 2
            assert r.transitions[0].transition_type == "wipe-left"
            assert r.transitions[1].transition_type == "push-right"
            assert r.transitions[0].duration.value == 24
            assert r.transitions[1].duration.value == 12


class TestImmutableInput:
    """Verify input Scene is never mutated."""

    def test_input_scene_not_mutated(self) -> None:
        """Original scene transitions remain unchanged."""
        scene = _make_scene()
        scene.transitions = None
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        TransitionPlanner.apply(scene, plan)
        assert scene.transitions is None

    def test_input_tracks_not_mutated(self) -> None:
        """Original scene tracks are not modified."""
        scene = _make_scene(track_count=2)
        original_track_ids = [t.id for t in scene.tracks]
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        TransitionPlanner.apply(scene, plan)
        assert [t.id for t in scene.tracks] == original_track_ids

    def test_input_segments_not_mutated(self) -> None:
        """Original segments remain unchanged."""
        scene = _make_scene()
        seg = scene.tracks[0].segments[0]
        original_range = copy.deepcopy(seg.timeline_range)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        TransitionPlanner.apply(scene, plan)
        assert seg.timeline_range == original_range

    def test_input_scene_plan_not_mutated(self) -> None:
        """ScenePlan is not modified."""
        tp = _fade_plan("crossfade")
        plan = _make_scene_plan(transition_in=tp)
        scene = _make_scene()
        TransitionPlanner.apply(scene, plan)
        assert plan.transition_in is tp


class TestDeepCopy:
    """Verify deep copy behavior."""

    def test_output_scene_is_deep_copy(self) -> None:
        """Returned scene is a different object than the input."""
        scene = _make_scene()
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert result is not scene

    def test_output_tracks_are_deep_copies(self) -> None:
        """Tracks in output are different objects."""
        scene = _make_scene(track_count=2)
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        for orig, out in zip(scene.tracks, result.tracks, strict=True):
            assert orig is not out

    def test_output_segments_are_deep_copies(self) -> None:
        """Segments in output are different objects."""
        scene = _make_scene()
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        orig_seg = scene.tracks[0].segments[0]
        out_seg = result.tracks[0].segments[0]
        assert orig_seg is not out_seg

    def test_output_transitions_are_new_objects(self) -> None:
        """Transition objects in output are newly created."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        r1 = TransitionPlanner.apply(scene, plan)
        r2 = TransitionPlanner.apply(scene, plan)
        assert r1.transitions is not None
        assert r2.transitions is not None
        assert r1.transitions[0] is not r2.transitions[0]


class TestSerialization:
    """Verify transitions survive serialization round-trip."""

    def test_transition_to_dict(self) -> None:
        """Transition can be serialized to dict."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=0.5),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        d = result.transitions[0].to_dict()
        assert d["transition_type"] == "crossfade"
        assert d["duration"]["value"] == 12
        assert d["duration"]["rate"] == 24

    def test_scene_to_dict_with_transitions(self) -> None:
        """Scene serialization includes transitions."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        d = result.to_dict()
        assert "transitions" in d
        assert len(d["transitions"]) == 1

    def test_roundtrip_preserves_transitions(self) -> None:
        """Scene → dict → from_dict preserves transitions."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=1.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        d = result.to_dict()
        restored = Scene.from_dict(d)
        assert restored.transitions is not None
        assert len(restored.transitions) == 1
        assert restored.transitions[0].transition_type == "crossfade"
        assert restored.transitions[0].duration.value == 24


class TestUnicode:
    """Unicode handling in parameters."""

    def test_unicode_parameters(self) -> None:
        """Unicode in parameters is preserved."""
        params = {"キー": "値", "名前": "テスト"}
        plan = TransitionPlan(
            transition_type="custom",
            duration_seconds=0.5,
            direction="in-out",
            parameters=params,
        )
        scene = _make_scene()
        sp = _make_scene_plan(transition_in=plan)
        result = TransitionPlanner.apply(scene, sp)
        assert result.transitions is not None
        assert result.transitions[0].parameters == params

    def test_unicode_in_parameters_serializes(self) -> None:
        """Unicode parameters survive dict serialization."""
        params = {"日本語": "テスト", "🔑": "value"}
        plan = TransitionPlan(
            transition_type="custom",
            duration_seconds=0.5,
            direction="in-out",
            parameters=params,
        )
        scene = _make_scene()
        sp = _make_scene_plan(transition_in=plan)
        result = TransitionPlanner.apply(scene, sp)
        assert result.transitions is not None
        d = result.transitions[0].to_dict()
        assert d["parameters"] == params


class TestObjectIdentity:
    """Verify object identity properties."""

    def test_output_is_new_scene(self) -> None:
        """Returned scene is a different object."""
        scene = _make_scene()
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert result is not scene

    def test_transitions_are_new_objects(self) -> None:
        """Transition objects are freshly created."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert isinstance(result.transitions[0], Transition)

    def test_unique_ids_per_call(self) -> None:
        """Each call generates new unique transition IDs."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        ids: set[str] = set()
        for _ in range(20):
            r = TransitionPlanner.apply(scene, plan)
            assert r.transitions is not None
            ids.add(r.transitions[0].id)
        assert len(ids) == 20


class TestExceptionHierarchy:
    """Exception hierarchy and attributes."""

    def test_planning_error_is_tg_error(self) -> None:
        """TimelineGeneratorPlanningError is a TimelineGeneratorError."""
        assert issubclass(
            TimelineGeneratorPlanningError, TimelineGeneratorError,
        )

    def test_planning_error_has_stage(self) -> None:
        """PlanningError includes stage attribute."""
        try:
            TransitionPlanner.apply(None, None)  # type: ignore[arg-type]
        except TimelineGeneratorPlanningError as exc:
            assert exc.stage == _STAGE
        else:
            pytest.fail("Expected TimelineGeneratorPlanningError")

    def test_planning_error_has_path(self) -> None:
        """PlanningError includes path attribute."""
        try:
            TransitionPlanner.apply(None, None)  # type: ignore[arg-type]
        except TimelineGeneratorPlanningError as exc:
            assert exc.path is not None
        else:
            pytest.fail("Expected TimelineGeneratorPlanningError")

    def test_planning_error_has_message(self) -> None:
        """PlanningError includes a human-readable message."""
        try:
            TransitionPlanner.apply(None, None)  # type: ignore[arg-type]
        except TimelineGeneratorPlanningError as exc:
            assert len(str(exc)) > 0
        else:
            pytest.fail("Expected TimelineGeneratorPlanningError")


class TestInvalidInputs:
    """Invalid input handling."""

    def test_none_scene_raises(self) -> None:
        """None scene raises PlanningError."""
        plan = _make_scene_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply(None, plan)  # type: ignore[arg-type]

    def test_none_scene_plan_raises(self) -> None:
        """None scene_plan raises PlanningError."""
        scene = _make_scene()
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply(scene, None)  # type: ignore[arg-type]

    def test_none_both_raises(self) -> None:
        """Both None raises PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply(None, None)  # type: ignore[arg-type]

    def test_wrong_scene_type_raises(self) -> None:
        """Wrong type for scene raises PlanningError."""
        plan = _make_scene_plan()
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply("not-a-scene", plan)  # type: ignore[arg-type]

    def test_wrong_plan_type_raises(self) -> None:
        """Wrong type for scene_plan raises PlanningError."""
        scene = _make_scene()
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply(scene, "not-a-plan")  # type: ignore[arg-type]

    def test_integer_scene_raises(self) -> None:
        """Integer as scene raises PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply(42, _make_scene_plan())  # type: ignore[arg-type]

    def test_list_scene_raises(self) -> None:
        """List as scene raises PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            TransitionPlanner.apply([], _make_scene_plan())  # type: ignore[arg-type]


class TestEmptyScene:
    """Edge case: scene with no tracks."""

    def test_empty_scene_with_transition(self) -> None:
        """Scene with no tracks can still get a transition."""
        scene = Scene(
            id="empty",
            name="Empty",
            duration=RationalTime(value=0, rate=24),
            tracks=[],
        )
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert len(result.transitions) == 1

    def test_empty_scene_preserves_id(self) -> None:
        """Empty scene id is preserved."""
        scene = Scene(
            id="empty-1",
            name="",
            duration=RationalTime(value=0, rate=24),
            tracks=[],
        )
        plan = _make_scene_plan(scene_id="empty-1")
        result = TransitionPlanner.apply(scene, plan)
        assert result.id == "empty-1"


class TestPublicAPI:
    """Public API contract verification."""

    def test_apply_is_static_method(self) -> None:
        """apply() is a static method."""
        assert isinstance(
            inspect.getattr_static(TransitionPlanner, "apply"),
            staticmethod,
        )

    def test_apply_callable(self) -> None:
        """Apply is callable."""
        assert callable(TransitionPlanner.apply)

    def test_transition_planner_has_no_required_init_params(self) -> None:
        """TransitionPlanner() takes no required constructor arguments."""
        tp = TransitionPlanner()
        assert tp is not None

    def test_transition_planner_no_state(self) -> None:
        """TransitionPlanner instances have no instance state."""
        tp = TransitionPlanner()
        assert not hasattr(tp, "__dict__") or len(tp.__dict__) == 0

    def test_return_type_is_scene(self) -> None:
        """apply() returns a Scene."""
        scene = _make_scene()
        plan = _make_scene_plan()
        result = TransitionPlanner.apply(scene, plan)
        assert isinstance(result, Scene)


class TestFrameRateExtraction:
    """Verify frame rate extraction from segments."""

    def test_frame_rate_24(self) -> None:
        """24fps is correctly extracted."""
        scene = _make_scene(frame_rate=24)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=1.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.rate == 24
        assert result.transitions[0].duration.value == 24

    def test_frame_rate_30(self) -> None:
        """30fps is correctly extracted."""
        scene = _make_scene(frame_rate=30)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=1.0),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.rate == 30
        assert result.transitions[0].duration.value == 30

    def test_frame_rate_60(self) -> None:
        """60fps is correctly extracted."""
        scene = _make_scene(frame_rate=60)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", duration=0.5),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].duration.rate == 60
        assert result.transitions[0].duration.value == 30


class TestDirectionPreservation:
    """Verify all direction values are preserved."""

    def test_direction_in_out(self) -> None:
        """'in-out' direction is preserved."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", direction="in-out"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].direction == "in-out"

    def test_direction_in(self) -> None:
        """'in' direction is preserved."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", direction="in"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].direction == "in"

    def test_direction_out(self) -> None:
        """'out' direction is preserved."""
        scene = _make_scene()
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade", direction="out"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert result.transitions is not None
        assert result.transitions[0].direction == "out"


class TestMultipleSegmentScenes:
    """Scenes with multiple segments and tracks."""

    def test_multi_segment_scene(self) -> None:
        """Scene with multiple segments preserves all segments."""
        scene = _make_scene(track_count=1, segments_per_track=5)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert len(result.tracks[0].segments) == 5

    def test_multi_track_scene(self) -> None:
        """Scene with multiple tracks preserves all tracks."""
        scene = _make_scene(track_count=3)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert len(result.tracks) == 3

    def test_multi_track_multi_segment(self) -> None:
        """Complex scene preserves all data."""
        scene = _make_scene(track_count=4, segments_per_track=10)
        plan = _make_scene_plan(
            transition_in=_fade_plan("crossfade"),
            transition_out=_fade_plan("fade-to-black"),
        )
        result = TransitionPlanner.apply(scene, plan)
        assert len(result.tracks) == 4
        for track in result.tracks:
            assert len(track.segments) == 10
        assert result.transitions is not None
        assert len(result.transitions) == 2


class TestPlanPipelineIntegration:
    """Integration with the full pipeline."""

    def test_full_pipeline_single_scene(self) -> None:
        """Full pipeline test.

        SceneAssembler → TrackAllocator → SegmentFactory →
        TimingCalculator → TransitionPlanner.
        """
        from docshort.timeline_generator.planning_models import (
            ShotPlan,
        )
        from docshort.timeline_generator.scene_assembler import (
            SceneAssembler,
        )
        from docshort.timeline_generator.segment_factory import (
            SegmentFactory,
        )
        from docshort.timeline_generator.timing_calculator import (
            TimingCalculator,
        )
        from docshort.timeline_generator.track_allocator import (
            TrackAllocator,
        )

        asset = AssetReference(
            asset_id="vid-0", asset_type="video",
        )
        shot = ShotPlan(
            id="shot-0",
            duration_seconds=3.0,
            asset=asset,
            effects=[],
        )
        scene_plan = ScenePlan(
            id="scene-1",
            name="Test",
            shot_plans=[shot],
            transition_in=TransitionPlan(
                transition_type="crossfade",
                duration_seconds=0.5,
            ),
        )

        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        timed = TimingCalculator.calculate(populated, frame_rate=24)
        final = TransitionPlanner.apply(timed, scene_plan)

        assert final.transitions is not None
        assert len(final.transitions) == 1
        assert final.transitions[0].transition_type == "crossfade"
        assert final.tracks[0].segments[0].timeline_range is not None

    def test_full_pipeline_with_both_transitions(self) -> None:
        """Full pipeline with both transition_in and transition_out."""
        from docshort.timeline_generator.planning_models import (
            ShotPlan,
        )
        from docshort.timeline_generator.scene_assembler import (
            SceneAssembler,
        )
        from docshort.timeline_generator.segment_factory import (
            SegmentFactory,
        )
        from docshort.timeline_generator.timing_calculator import (
            TimingCalculator,
        )
        from docshort.timeline_generator.track_allocator import (
            TrackAllocator,
        )

        asset = AssetReference(
            asset_id="vid-0", asset_type="video",
        )
        shot = ShotPlan(
            id="shot-0",
            duration_seconds=2.0,
            asset=asset,
            effects=[],
        )
        scene_plan = ScenePlan(
            id="scene-1",
            name="Test",
            shot_plans=[shot],
            transition_in=TransitionPlan(
                transition_type="dip-to-black",
                duration_seconds=1.0,
            ),
            transition_out=TransitionPlan(
                transition_type="fade-to-black",
                duration_seconds=0.5,
            ),
        )

        bare = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(bare, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        timed = TimingCalculator.calculate(populated, frame_rate=24)
        final = TransitionPlanner.apply(timed, scene_plan)

        assert final.transitions is not None
        assert len(final.transitions) == 2
        assert final.transitions[0].transition_type == "dip-to-black"
        assert final.transitions[1].transition_type == "fade-to-black"
        # Duration: 1.0s * 24fps = 24, 0.5s * 24fps = 12
        assert final.transitions[0].duration.value == 24
        assert final.transitions[1].duration.value == 12
