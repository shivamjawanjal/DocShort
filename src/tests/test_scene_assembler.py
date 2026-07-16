"""Comprehensive tests for the SceneAssembler (Milestone 2).

Tests cover:

    - Basic scene creation (id, name, metadata preservation)
    - Empty track list initialization
    - Duration/start_time default to None
    - Transitions default to None
    - Input immutability (ScenePlan is never mutated)
    - Determinism (identical input → identical output)
    - Error handling (None input, wrong type)
    - Metadata deep-copy (original dict mutation does not leak)
    - Edge cases (empty name, empty metadata, None metadata)
    - Multiple scenes assembled independently
    - ScenePlan with complex metadata
    - ScenePlan with all optional fields set
    - ScenePlan with no optional fields
"""

from __future__ import annotations

import pytest

from docshort.timeline.models import Scene
from docshort.timeline_generator.exceptions import (
    TimelineGeneratorInternalError,
    TimelineGeneratorPlanningError,
)
from docshort.timeline_generator.planning_models import (
    AssetReference,
    NarrationPlan,
    ScenePlan,
    ShotPlan,
    SubtitlePlan,
    TransitionPlan,
)
from docshort.timeline_generator.scene_assembler import SceneAssembler

# ===================================================================
# Shared fixtures
# ===================================================================


@pytest.fixture
def audio_asset() -> AssetReference:
    """Provide a valid audio AssetReference."""
    return AssetReference(asset_id="narr-001", asset_type="audio")


@pytest.fixture
def video_asset() -> AssetReference:
    """Provide a valid video AssetReference."""
    return AssetReference(asset_id="vid-001", asset_type="video")


@pytest.fixture
def image_asset() -> AssetReference:
    """Provide a valid image AssetReference."""
    return AssetReference(asset_id="img-001", asset_type="image")


@pytest.fixture
def sample_shot(video_asset: AssetReference) -> ShotPlan:
    """Provide a valid ShotPlan with asset."""
    return ShotPlan(id="shot-1", duration_seconds=5.0, asset=video_asset)


@pytest.fixture
def sample_scene(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a valid minimal ScenePlan."""
    return ScenePlan(
        id="scene-1",
        name="Introduction",
        shot_plans=[sample_shot],
    )


@pytest.fixture
def scene_with_narration(
    sample_shot: ShotPlan,
    audio_asset: AssetReference,
) -> ScenePlan:
    """Provide a ScenePlan with narration."""
    narration = NarrationPlan(
        text="Welcome to the documentary.",
        asset=audio_asset,
    )
    return ScenePlan(
        id="scene-2",
        name="Narration Scene",
        shot_plans=[sample_shot],
        narration=narration,
    )


@pytest.fixture
def scene_with_subtitles(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a ScenePlan with subtitles."""
    subs = [
        SubtitlePlan(
            id="sub-1",
            text="Hello world",
            start_seconds=0.0,
            end_seconds=2.0,
        ),
        SubtitlePlan(
            id="sub-2",
            text="Goodbye world",
            start_seconds=3.0,
            end_seconds=5.0,
        ),
    ]
    return ScenePlan(
        id="scene-3",
        name="Subtitle Scene",
        shot_plans=[sample_shot],
        subtitle_plans=subs,
    )


@pytest.fixture
def scene_with_transitions(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a ScenePlan with both transitions."""
    trans_in = TransitionPlan(
        transition_type="crossfade",
        duration_seconds=0.5,
    )
    trans_out = TransitionPlan(
        transition_type="fade-to-black",
        duration_seconds=1.0,
    )
    return ScenePlan(
        id="scene-4",
        name="Transition Scene",
        shot_plans=[sample_shot],
        transition_in=trans_in,
        transition_out=trans_out,
    )


@pytest.fixture
def scene_with_metadata(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a ScenePlan with rich metadata."""
    return ScenePlan(
        id="scene-5",
        name="Metadata Scene",
        shot_plans=[sample_shot],
        metadata={
            "act": 1,
            "mood": "somber",
            "tags": ["opening", "voiceover"],
        },
    )


@pytest.fixture
def scene_with_timing_target(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a ScenePlan with timing_target_seconds set."""
    return ScenePlan(
        id="scene-6",
        name="Timing Scene",
        shot_plans=[sample_shot],
        timing_target_seconds=10.0,
    )


# ===================================================================
# 1. Basic scene creation
# ===================================================================


class TestBasicSceneCreation:
    """Test that SceneAssembler produces correct Scene objects."""

    def test_assemble_returns_scene_instance(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """assemble() must return a Scene instance."""
        scene = SceneAssembler.assemble(sample_scene)
        assert isinstance(scene, Scene)

    def test_assemble_preserves_id(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.id must match ScenePlan.id exactly."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.id == sample_scene.id

    def test_assemble_preserves_name(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.name must match ScenePlan.name exactly."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.name == sample_scene.name

    def test_assemble_preserves_metadata(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Scene.metadata must match ScenePlan.metadata."""
        scene = SceneAssembler.assemble(scene_with_metadata)
        assert scene.metadata == scene_with_metadata.metadata

    def test_assemble_empty_tracks(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.tracks must be initialized as an empty list."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.tracks == []

    def test_assemble_duration_is_none(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.duration must be None (not computed by assembler)."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.duration is None

    def test_assemble_start_time_is_none(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.start_time must be None (not computed by assembler)."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.start_time is None

    def test_assemble_transitions_is_none(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.transitions must be None (not built by assembler)."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.transitions is None


# ===================================================================
# 2. Empty track list
# ===================================================================


class TestEmptyTrackList:
    """Verify that tracks are always an empty list, never None."""

    def test_tracks_is_list_not_none(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Tracks must be a list, not None."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.tracks is not None
        assert isinstance(scene.tracks, list)

    def test_tracks_length_zero(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Tracks must have length 0."""
        scene = SceneAssembler.assemble(sample_scene)
        assert len(scene.tracks) == 0

    def test_tracks_after_add_track_mutation(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Mutating the returned tracks list is the caller's responsibility.

        The assembler itself returns an empty list.
        """
        scene = SceneAssembler.assemble(sample_scene)
        # The list is mutable by design (Scene.add_track expects it)
        assert len(scene.tracks) == 0


# ===================================================================
# 3. Input immutability
# ===================================================================


class TestInputImmutability:
    """Verify the ScenePlan is never mutated by the assembler."""

    def test_scene_plan_id_unchanged(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """ScenePlan.id must not change after assemble()."""
        original_id = sample_scene.id
        SceneAssembler.assemble(sample_scene)
        assert sample_scene.id == original_id

    def test_scene_plan_name_unchanged(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """ScenePlan.name must not change after assemble()."""
        original_name = sample_scene.name
        SceneAssembler.assemble(sample_scene)
        assert sample_scene.name == original_name

    def test_scene_plan_shot_plans_unchanged(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """ScenePlan.shot_plans must not change after assemble()."""
        original_shots = list(sample_scene.shot_plans)
        SceneAssembler.assemble(sample_scene)
        assert list(sample_scene.shot_plans) == original_shots

    def test_scene_plan_narration_unchanged(
        self,
        scene_with_narration: ScenePlan,
    ) -> None:
        """ScenePlan.narration must not change after assemble()."""
        original = scene_with_narration.narration
        SceneAssembler.assemble(scene_with_narration)
        assert scene_with_narration.narration is original

    def test_scene_plan_metadata_not_mutated(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Original metadata dict must not be mutated by assembler."""
        assert scene_with_metadata.metadata is not None
        original_keys = set(scene_with_metadata.metadata.keys())
        SceneAssembler.assemble(scene_with_metadata)
        assert set(scene_with_metadata.metadata.keys()) == original_keys


# ===================================================================
# 4. Metadata deep-copy
# ===================================================================


class TestMetadataDeepCopy:
    """Verify that metadata is a copy, not a reference to the original."""

    def test_metadata_is_independent_object(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Scene.metadata must be a different object from ScenePlan.metadata."""
        scene = SceneAssembler.assemble(scene_with_metadata)
        assert scene.metadata is not scene_with_metadata.metadata

    def test_metadata_mutation_does_not_leak(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Mutating Scene.metadata must not affect ScenePlan.metadata."""
        scene = SceneAssembler.assemble(scene_with_metadata)
        assert scene.metadata is not None
        scene.metadata["new_key"] = "new_value"
        assert scene_with_metadata.metadata is not None
        assert "new_key" not in scene_with_metadata.metadata

    def test_metadata_values_equal(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Copied metadata must have the same values as the original."""
        scene = SceneAssembler.assemble(scene_with_metadata)
        assert scene.metadata == scene_with_metadata.metadata

    def test_metadata_none_stays_none(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """If ScenePlan.metadata is None, Scene.metadata must also be None."""
        scene = SceneAssembler.assemble(sample_scene)
        assert scene.metadata is None

    def test_metadata_empty_dict_stays_empty(
        self,
        sample_shot: ShotPlan,
    ) -> None:
        """Empty metadata dict is preserved as empty, not converted to None."""
        plan = ScenePlan(
            id="scene-empty-meta",
            name="Empty Meta",
            shot_plans=[sample_shot],
            metadata={},
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.metadata == {}


# ===================================================================
# 5. Determinism
# ===================================================================


class TestDeterminism:
    """Verify that identical input produces identical output."""

    def test_same_input_same_output(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Two calls with the same ScenePlan must produce identical Scenes."""
        scene1 = SceneAssembler.assemble(sample_scene)
        scene2 = SceneAssembler.assemble(sample_scene)
        assert scene1.id == scene2.id
        assert scene1.name == scene2.name
        assert scene1.metadata == scene2.metadata
        assert scene1.tracks == scene2.tracks
        assert scene1.duration == scene2.duration
        assert scene1.start_time == scene2.start_time
        assert scene1.transitions == scene2.transitions

    def test_same_input_same_id_value(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """The Scene.id must always equal the ScenePlan.id (no UUID generation)."""
        scene1 = SceneAssembler.assemble(scene_with_metadata)
        scene2 = SceneAssembler.assemble(scene_with_metadata)
        assert scene1.id == scene2.id == scene_with_metadata.id

    def test_deterministic_over_multiple_calls(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Assembling the same ScenePlan 10 times must produce identical results."""
        scenes = [SceneAssembler.assemble(scene_with_metadata) for _ in range(10)]
        first = scenes[0]
        for scene in scenes[1:]:
            assert scene.id == first.id
            assert scene.name == first.name
            assert scene.metadata == first.metadata


# ===================================================================
# 6. Error handling
# ===================================================================


class TestErrorHandling:
    """Verify proper exception behavior for invalid inputs."""

    def test_none_input_raises_planning_error(self) -> None:
        """Passing None as scene_plan must raise PlanningError."""
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="scene_plan must be a non-None ScenePlan instance",
        ):
            SceneAssembler.assemble(None)  # type: ignore[arg-type]

    def test_wrong_type_raises_planning_error(self) -> None:
        """Passing a non-ScenePlan object must raise PlanningError."""
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="scene_plan must be a non-None ScenePlan instance",
        ):
            SceneAssembler.assemble("not a scene plan")  # type: ignore[arg-type]

    def test_dict_input_raises_planning_error(self) -> None:
        """Passing a dict (common misuse) must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            SceneAssembler.assemble({"id": "scene-1"})  # type: ignore[arg-type]

    def test_integer_input_raises_planning_error(self) -> None:
        """Passing an integer must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            SceneAssembler.assemble(42)  # type: ignore[arg-type]

    def test_exception_has_stage(self) -> None:
        """PlanningError must include stage='scene_assembly'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            SceneAssembler.assemble(None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "scene_assembly"

    def test_exception_has_path(self) -> None:
        """PlanningError must include path='scene_assembler.assemble'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            SceneAssembler.assemble(None)  # type: ignore[arg-type]
        assert exc_info.value.path == "scene_assembler.assemble"


# ===================================================================
# 7. Multiple scenes independently
# ===================================================================


class TestMultipleScenes:
    """Verify that assembling different ScenePlans works independently."""

    def test_two_different_scenes(
        self,
        sample_shot: ShotPlan,
    ) -> None:
        """Two different ScenePlans must produce two distinct Scenes."""
        plan_a = ScenePlan(
            id="scene-a",
            name="Scene A",
            shot_plans=[sample_shot],
            metadata={"order": 1},
        )
        plan_b = ScenePlan(
            id="scene-b",
            name="Scene B",
            shot_plans=[sample_shot],
            metadata={"order": 2},
        )
        scene_a = SceneAssembler.assemble(plan_a)
        scene_b = SceneAssembler.assemble(plan_b)
        assert scene_a.id == "scene-a"
        assert scene_b.id == "scene-b"
        assert scene_a.name == "Scene A"
        assert scene_b.name == "Scene B"
        assert scene_a.metadata == {"order": 1}
        assert scene_b.metadata == {"order": 2}

    def test_independent_metadata(
        self,
        sample_shot: ShotPlan,
    ) -> None:
        """Metadata copies must not interfere across assemblies."""
        plan_a = ScenePlan(
            id="scene-a",
            name="A",
            shot_plans=[sample_shot],
            metadata={"shared": "original"},
        )
        plan_b = ScenePlan(
            id="scene-b",
            name="B",
            shot_plans=[sample_shot],
            metadata={"shared": "modified"},
        )
        scene_a = SceneAssembler.assemble(plan_a)
        scene_b = SceneAssembler.assemble(plan_b)
        assert scene_a.metadata == {"shared": "original"}
        assert scene_b.metadata == {"shared": "modified"}


# ===================================================================
# 8. Edge cases
# ===================================================================


class TestEdgeCases:
    """Verify behavior at boundary conditions."""

    def test_empty_name(self, sample_shot: ShotPlan) -> None:
        """ScenePlan with empty name → Scene with empty name."""
        plan = ScenePlan(
            id="scene-empty-name",
            name="",
            shot_plans=[sample_shot],
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.name == ""

    def test_long_name(self, sample_shot: ShotPlan) -> None:
        """ScenePlan with very long name is preserved."""
        long_name = "A" * 1000
        plan = ScenePlan(
            id="scene-long-name",
            name=long_name,
            shot_plans=[sample_shot],
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.name == long_name

    def test_unicode_name(self, sample_shot: ShotPlan) -> None:
        """ScenePlan with unicode name is preserved."""
        plan = ScenePlan(
            id="scene-unicode",
            name="Scène 1 — Überblick",
            shot_plans=[sample_shot],
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.name == "Scène 1 — Überblick"

    def test_scene_with_no_shots(self) -> None:
        """ScenePlan with empty shot_plans is valid for assembly."""
        plan = ScenePlan(
            id="scene-no-shots",
            name="Empty Shots",
            shot_plans=[],
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.id == "scene-no-shots"
        assert scene.tracks == []

    def test_scene_with_complex_metadata(self, sample_shot: ShotPlan) -> None:
        """Nested metadata values are copied correctly."""
        metadata = {
            "nested": {"key": "value"},
            "list": [1, 2, 3],
            "float": 3.14,
            "bool": True,
            "null": None,
        }
        plan = ScenePlan(
            id="scene-complex-meta",
            name="Complex",
            shot_plans=[sample_shot],
            metadata=metadata,
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.metadata is not None
        assert scene.metadata["nested"] == {"key": "value"}
        assert scene.metadata["list"] == [1, 2, 3]
        assert scene.metadata["float"] == 3.14
        assert scene.metadata["bool"] is True
        assert scene.metadata["null"] is None

    def test_scene_with_special_id_characters(self, sample_shot: ShotPlan) -> None:
        """ScenePlan IDs with special characters are preserved."""
        plan = ScenePlan(
            id="scene::special-id_123",
            name="Special",
            shot_plans=[sample_shot],
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.id == "scene::special-id_123"


# ===================================================================
# 9. Full scene plans with all optional fields
# ===================================================================


class TestFullScenePlan:
    """Test assembly of ScenePlans with all optional fields populated."""

    def test_full_scene_plan_preserves_id_and_name(
        self,
        scene_with_narration: ScenePlan,
        scene_with_subtitles: ScenePlan,
        scene_with_transitions: ScenePlan,
    ) -> None:
        """Each fully-populated ScenePlan preserves its id and name."""
        for plan in [scene_with_narration, scene_with_subtitles, scene_with_transitions]:
            scene = SceneAssembler.assemble(plan)
            assert scene.id == plan.id
            assert scene.name == plan.name

    def test_narration_scene_tracks_empty(
        self,
        scene_with_narration: ScenePlan,
    ) -> None:
        """ScenePlan with narration still produces empty tracks list."""
        scene = SceneAssembler.assemble(scene_with_narration)
        assert scene.tracks == []

    def test_subtitle_scene_tracks_empty(
        self,
        scene_with_subtitles: ScenePlan,
    ) -> None:
        """ScenePlan with subtitles still produces empty tracks list."""
        scene = SceneAssembler.assemble(scene_with_subtitles)
        assert scene.tracks == []

    def test_transition_scene_tracks_empty(
        self,
        scene_with_transitions: ScenePlan,
    ) -> None:
        """ScenePlan with transitions still produces empty tracks list."""
        scene = SceneAssembler.assemble(scene_with_transitions)
        assert scene.tracks == []

    def test_transition_scene_transitions_none(
        self,
        scene_with_transitions: ScenePlan,
    ) -> None:
        """Scene.transitions is always None from assembler (TransitionPlanner handles)."""
        scene = SceneAssembler.assemble(scene_with_transitions)
        assert scene.transitions is None

    def test_timing_target_scene_tracks_empty(
        self,
        scene_with_timing_target: ScenePlan,
    ) -> None:
        """ScenePlan with timing_target still produces empty tracks."""
        scene = SceneAssembler.assemble(scene_with_timing_target)
        assert scene.tracks == []


# ===================================================================
# 10. Scene dataclass structure verification
# ===================================================================


class TestSceneStructure:
    """Verify the constructed Scene has the expected structure."""

    def test_scene_has_to_dict(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene must have to_dict method."""
        scene = SceneAssembler.assemble(sample_scene)
        assert hasattr(scene, "to_dict")
        assert callable(scene.to_dict)

    def test_scene_to_dict_contains_id(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.to_dict() must include the 'id' key."""
        scene = SceneAssembler.assemble(sample_scene)
        d = scene.to_dict()
        assert "id" in d
        assert d["id"] == sample_scene.id

    def test_scene_to_dict_contains_name(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.to_dict() must include 'name' when non-empty."""
        scene = SceneAssembler.assemble(sample_scene)
        d = scene.to_dict()
        assert "name" in d
        assert d["name"] == sample_scene.name

    def test_scene_to_dict_empty_tracks(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.to_dict() must include empty 'tracks' list."""
        scene = SceneAssembler.assemble(sample_scene)
        d = scene.to_dict()
        assert "tracks" in d
        assert d["tracks"] == []

    def test_scene_to_dict_metadata_when_set(
        self,
        scene_with_metadata: ScenePlan,
    ) -> None:
        """Scene.to_dict() must include 'metadata' when set."""
        scene = SceneAssembler.assemble(scene_with_metadata)
        d = scene.to_dict()
        assert "metadata" in d
        assert d["metadata"] == scene_with_metadata.metadata

    def test_scene_to_dict_no_metadata_when_none(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Scene.to_dict() must omit 'metadata' when None."""
        scene = SceneAssembler.assemble(sample_scene)
        d = scene.to_dict()
        assert "metadata" not in d


# ===================================================================
# 11. Scene plan with narration, subtitles, transitions (all optional)
# ===================================================================


class TestScenePlanWithAllOptionalFields:
    """Test with a ScenePlan that has every optional field populated."""

    def test_all_optional_fields(
        self,
        sample_shot: ShotPlan,
        audio_asset: AssetReference,
    ) -> None:
        """A ScenePlan with all optional fields set assembles correctly."""
        narration = NarrationPlan(
            text="Full narration",
            asset=audio_asset,
        )
        subtitles = [
            SubtitlePlan(
                id="sub-full-1",
                text="Full subtitle",
                start_seconds=0.0,
                end_seconds=2.0,
            ),
        ]
        trans_in = TransitionPlan(transition_type="crossfade")
        trans_out = TransitionPlan(transition_type="fade-to-black")
        plan = ScenePlan(
            id="scene-full",
            name="Full Scene",
            shot_plans=[sample_shot],
            narration=narration,
            subtitle_plans=subtitles,
            transition_in=trans_in,
            transition_out=trans_out,
            timing_target_seconds=10.0,
            metadata={"complexity": "high"},
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.id == "scene-full"
        assert scene.name == "Full Scene"
        assert scene.tracks == []
        assert scene.duration is None
        assert scene.start_time is None
        assert scene.transitions is None
        assert scene.metadata == {"complexity": "high"}


# ===================================================================
# 12. Scene plan with no optional fields
# ===================================================================


class TestScenePlanWithNoOptionalFields:
    """Test with a minimal ScenePlan (only required fields)."""

    def test_minimal_scene_plan(
        self,
        sample_shot: ShotPlan,
    ) -> None:
        """A ScenePlan with only id and shot_plans assembles correctly."""
        plan = ScenePlan(
            id="scene-min",
            shot_plans=[sample_shot],
        )
        scene = SceneAssembler.assemble(plan)
        assert scene.id == "scene-min"
        assert scene.name == ""  # default
        assert scene.tracks == []
        assert scene.duration is None
        assert scene.start_time is None
        assert scene.transitions is None
        assert scene.metadata is None


# ===================================================================
# 13. Object identity
# ===================================================================


class TestObjectIdentity:
    """Verify Scene objects are new instances on each call."""

    def test_separate_instances(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Each assemble() call must return a new Scene object."""
        scene1 = SceneAssembler.assemble(sample_scene)
        scene2 = SceneAssembler.assemble(sample_scene)
        assert scene1 is not scene2

    def test_separate_track_lists(
        self,
        sample_scene: ScenePlan,
    ) -> None:
        """Each Scene must have its own tracks list (no shared reference)."""
        scene1 = SceneAssembler.assemble(sample_scene)
        scene2 = SceneAssembler.assemble(sample_scene)
        assert scene1.tracks is not scene2.tracks


# ===================================================================
# 14. Public API contract
# ===================================================================


class TestPublicAPI:
    """Verify the public API contract of SceneAssembler."""

    def test_assemble_is_static_method(self) -> None:
        """assemble() must be a static method."""
        import inspect

        assert isinstance(
            inspect.getattr_static(SceneAssembler, "assemble"),
            staticmethod,
        )

    def test_assemble_callable(self) -> None:
        """SceneAssembler.assemble must be callable."""
        assert callable(SceneAssembler.assemble)

    def test_scene_assembler_has_no_init_params(self) -> None:
        """SceneAssembler() must be callable with no arguments."""
        assembler = SceneAssembler()
        assert assembler is not None

    def test_scene_assembler_no_state(self) -> None:
        """SceneAssembler must have no instance state."""
        assembler = SceneAssembler()
        assert not hasattr(assembler, "__dict__") or len(assembler.__dict__) == 0


# ===================================================================
# 15. Exception hierarchy verification
# ===================================================================


class TestExceptionHierarchy:
    """Verify exception types are correct subclasses."""

    def test_planning_error_is_timeline_generator_error(self) -> None:
        """TimelineGeneratorPlanningError must be a subclass of TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import TimelineGeneratorError

        assert issubclass(TimelineGeneratorPlanningError, TimelineGeneratorError)

    def test_internal_error_is_timeline_generator_error(self) -> None:
        """TimelineGeneratorInternalError must be a subclass of TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import TimelineGeneratorError

        assert issubclass(TimelineGeneratorInternalError, TimelineGeneratorError)

    def test_planning_error_catchable_as_project_error(self) -> None:
        """TimelineGeneratorPlanningError must be catchable as ProjectError."""
        from docshort.project.exceptions import ProjectError

        assert issubclass(TimelineGeneratorPlanningError, ProjectError)
