"""Comprehensive tests for Timeline Generator planning models.

Tests cover:

    - AssetReference construction, defaults, validation, immutability
    - WordTiming construction, defaults, validation
    - TransitionPlan construction, defaults, validation
    - NarrationPlan construction, defaults, validation
    - SubtitlePlan construction, defaults, validation
    - ShotPlan construction, defaults, validation
    - ScenePlan construction, defaults, validation
    - StoryPlan construction, defaults, validation
    - ProjectPlan construction, defaults, validation
    - Equality comparisons
    - Edge cases and error conditions
"""

from __future__ import annotations

import pytest

from docshort.timeline_generator.planning_models import (
    VALID_ASSET_TYPES,
    VALID_FRAME_RATES,
    VALID_SUBTITLE_PLAYBACK_BEHAVIORS,
    VALID_TRANSITION_TYPES,
    AssetReference,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
    TransitionPlan,
    WordTiming,
)

# ===================================================================
# Shared fixtures
# ===================================================================


@pytest.fixture
def sample_asset() -> AssetReference:
    """Provide a valid video AssetReference."""
    return AssetReference(asset_id="asset-001", asset_type="video")


@pytest.fixture
def sample_image_asset() -> AssetReference:
    """Provide a valid image AssetReference."""
    return AssetReference(asset_id="asset-002", asset_type="image")


@pytest.fixture
def sample_audio_asset() -> AssetReference:
    """Provide a valid audio AssetReference."""
    return AssetReference(asset_id="asset-003", asset_type="audio")


# ===================================================================
# AssetReference tests
# ===================================================================


class TestAssetReferenceConstruction:
    """AssetReference construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with required fields."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        assert ref.asset_id == "a1"
        assert ref.asset_type == "video"
        assert ref.source_path is None
        assert ref.metadata is None

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields provided."""
        ref = AssetReference(
            asset_id="a1",
            asset_type="image",
            source_path="/path/to/file.jpg",
            metadata={"key": "value"},
        )
        assert ref.source_path == "/path/to/file.jpg"
        assert ref.metadata == {"key": "value"}

    def test_empty_asset_id_raises(self) -> None:
        """Empty asset_id must raise ValueError."""
        with pytest.raises(ValueError, match=r"asset_id.*non-empty"):
            AssetReference(asset_id="", asset_type="video")

    def test_invalid_asset_type_raises(self) -> None:
        """Invalid asset_type must raise ValueError."""
        with pytest.raises(ValueError, match=r"asset_type"):
            AssetReference(asset_id="a1", asset_type="document")

    def test_valid_asset_types(self) -> None:
        """All valid asset types should be accepted."""
        for atype in VALID_ASSET_TYPES:
            ref = AssetReference(asset_id="a1", asset_type=atype)
            assert ref.asset_type == atype

    def test_frozen_immutability(self) -> None:
        """AssetReference must be frozen."""
        ref = AssetReference(asset_id="a1", asset_type="video")
        with pytest.raises(AttributeError):
            ref.asset_id = "a2"  # type: ignore[misc]


class TestAssetReferenceEquality:
    """AssetReference equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        ref1 = AssetReference(asset_id="a1", asset_type="video")
        ref2 = AssetReference(asset_id="a1", asset_type="video")
        assert ref1 == ref2

    def test_not_equal_different_id(self) -> None:
        """Different asset_id produces unequal objects."""
        ref1 = AssetReference(asset_id="a1", asset_type="video")
        ref2 = AssetReference(asset_id="a2", asset_type="video")
        assert ref1 != ref2

    def test_not_equal_different_type(self) -> None:
        """Different asset_type produces unequal objects."""
        ref1 = AssetReference(asset_id="a1", asset_type="video")
        ref2 = AssetReference(asset_id="a1", asset_type="image")
        assert ref1 != ref2


# ===================================================================
# WordTiming tests
# ===================================================================


class TestWordTimingConstruction:
    """WordTiming construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction."""
        wt = WordTiming(word="hello", start_seconds=0.0, end_seconds=0.5)
        assert wt.word == "hello"
        assert wt.start_seconds == 0.0
        assert wt.end_seconds == 0.5

    def test_construct_zero_start(self) -> None:
        """Zero start_seconds is allowed."""
        wt = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.3)
        assert wt.start_seconds == 0.0

    def test_negative_start_raises(self) -> None:
        """Negative start_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"start_seconds.*>= 0"):
            WordTiming(word="hi", start_seconds=-1.0, end_seconds=0.5)

    def test_end_equals_start_raises(self) -> None:
        """end_seconds equal to start_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"end_seconds.*> start"):
            WordTiming(word="hi", start_seconds=1.0, end_seconds=1.0)

    def test_end_before_start_raises(self) -> None:
        """end_seconds before start_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"end_seconds.*> start"):
            WordTiming(word="hi", start_seconds=2.0, end_seconds=1.0)

    def test_frozen_immutability(self) -> None:
        """WordTiming must be frozen."""
        wt = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        with pytest.raises(AttributeError):
            wt.word = "bye"  # type: ignore[misc]


class TestWordTimingEquality:
    """WordTiming equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        wt1 = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        wt2 = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        assert wt1 == wt2

    def test_not_equal_different_word(self) -> None:
        """Different word produces unequal objects."""
        wt1 = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        wt2 = WordTiming(word="bye", start_seconds=0.0, end_seconds=0.5)
        assert wt1 != wt2


# ===================================================================
# TransitionPlan tests
# ===================================================================


class TestTransitionPlanConstruction:
    """TransitionPlan construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with transition_type only."""
        tp = TransitionPlan(transition_type="crossfade")
        assert tp.transition_type == "crossfade"
        assert tp.duration_seconds == 0.5
        assert tp.direction == "in-out"
        assert tp.parameters is None

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        tp = TransitionPlan(
            transition_type="push-left",
            duration_seconds=1.0,
            direction="in",
            parameters={"shape": "circle"},
        )
        assert tp.duration_seconds == 1.0
        assert tp.direction == "in"
        assert tp.parameters == {"shape": "circle"}

    def test_all_valid_transition_types(self) -> None:
        """All 16 AITL transition types must be accepted."""
        for ttype in VALID_TRANSITION_TYPES:
            tp = TransitionPlan(transition_type=ttype)
            assert tp.transition_type == ttype

    def test_invalid_transition_type_raises(self) -> None:
        """Invalid transition_type must raise ValueError."""
        with pytest.raises(ValueError, match=r"transition_type"):
            TransitionPlan(transition_type="invalid")

    def test_negative_duration_raises(self) -> None:
        """Negative duration_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"duration_seconds.*>= 0"):
            TransitionPlan(transition_type="crossfade", duration_seconds=-1.0)

    def test_zero_duration_allowed(self) -> None:
        """Zero duration_seconds is allowed."""
        tp = TransitionPlan(transition_type="crossfade", duration_seconds=0.0)
        assert tp.duration_seconds == 0.0

    def test_invalid_direction_raises(self) -> None:
        """Invalid direction must raise ValueError."""
        with pytest.raises(ValueError, match=r"direction"):
            TransitionPlan(transition_type="crossfade", direction="invalid")

    def test_valid_directions(self) -> None:
        """All valid directions must be accepted."""
        for direction in ("in-out", "in", "out"):
            tp = TransitionPlan(transition_type="crossfade", direction=direction)
            assert tp.direction == direction

    def test_frozen_immutability(self) -> None:
        """TransitionPlan must be frozen."""
        tp = TransitionPlan(transition_type="crossfade")
        with pytest.raises(AttributeError):
            tp.transition_type = "fade"  # type: ignore[misc]


class TestTransitionPlanEquality:
    """TransitionPlan equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        tp1 = TransitionPlan(transition_type="crossfade")
        tp2 = TransitionPlan(transition_type="crossfade")
        assert tp1 == tp2

    def test_not_equal_different_type(self) -> None:
        """Different transition_type produces unequal objects."""
        tp1 = TransitionPlan(transition_type="crossfade")
        tp2 = TransitionPlan(transition_type="fade-to-black")
        assert tp1 != tp2


# ===================================================================
# NarrationPlan tests
# ===================================================================


class TestNarrationPlanConstruction:
    """NarrationPlan construction and validation."""

    def test_construct_valid(self, sample_audio_asset: AssetReference) -> None:
        """Valid construction with text and asset."""
        np = NarrationPlan(text="Hello world", asset=sample_audio_asset)
        assert np.text == "Hello world"
        assert np.asset == sample_audio_asset
        assert np.volume == 1.0
        assert np.word_timings == []
        assert np.voice_id is None
        assert np.metadata is None

    def test_construct_with_all_fields(
        self, sample_audio_asset: AssetReference
    ) -> None:
        """Construction with all fields."""
        wt = WordTiming(word="hello", start_seconds=0.0, end_seconds=0.5)
        np = NarrationPlan(
            text="Hello",
            asset=sample_audio_asset,
            word_timings=[wt],
            voice_id="voice-1",
            volume=0.8,
            metadata={"key": "value"},
        )
        assert np.word_timings == [wt]
        assert np.voice_id == "voice-1"
        assert np.volume == 0.8

    def test_empty_text_raises(self, sample_audio_asset: AssetReference) -> None:
        """Empty text must raise ValueError."""
        with pytest.raises(ValueError, match=r"text.*non-empty"):
            NarrationPlan(text="", asset=sample_audio_asset)

    def test_volume_zero_allowed(self, sample_audio_asset: AssetReference) -> None:
        """Volume of 0.0 is allowed."""
        np = NarrationPlan(text="test", asset=sample_audio_asset, volume=0.0)
        assert np.volume == 0.0

    def test_volume_max_allowed(self, sample_audio_asset: AssetReference) -> None:
        """Volume of 2.0 is allowed."""
        np = NarrationPlan(text="test", asset=sample_audio_asset, volume=2.0)
        assert np.volume == 2.0

    def test_volume_negative_raises(
        self, sample_audio_asset: AssetReference
    ) -> None:
        """Negative volume must raise ValueError."""
        with pytest.raises(ValueError, match=r"volume.*>= 0"):
            NarrationPlan(text="test", asset=sample_audio_asset, volume=-0.1)

    def test_volume_over_max_raises(
        self, sample_audio_asset: AssetReference
    ) -> None:
        """Volume > 2.0 must raise ValueError."""
        with pytest.raises(ValueError, match=r"volume.*<= 2.0"):
            NarrationPlan(text="test", asset=sample_audio_asset, volume=2.1)

    def test_frozen_immutability(self, sample_audio_asset: AssetReference) -> None:
        """NarrationPlan must be frozen."""
        np = NarrationPlan(text="test", asset=sample_audio_asset)
        with pytest.raises(AttributeError):
            np.text = "changed"  # type: ignore[misc]


class TestNarrationPlanEquality:
    """NarrationPlan equality comparisons."""

    def test_equal_same_values(self, sample_audio_asset: AssetReference) -> None:
        """Equal values produce equal objects."""
        np1 = NarrationPlan(text="hi", asset=sample_audio_asset)
        np2 = NarrationPlan(text="hi", asset=sample_audio_asset)
        assert np1 == np2

    def test_not_equal_different_text(
        self, sample_audio_asset: AssetReference
    ) -> None:
        """Different text produces unequal objects."""
        np1 = NarrationPlan(text="hi", asset=sample_audio_asset)
        np2 = NarrationPlan(text="bye", asset=sample_audio_asset)
        assert np1 != np2


# ===================================================================
# SubtitlePlan tests
# ===================================================================


class TestSubtitlePlanConstruction:
    """SubtitlePlan construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with required fields."""
        sp = SubtitlePlan(
            id="sub-1", text="Hello", start_seconds=0.0, end_seconds=2.0
        )
        assert sp.id == "sub-1"
        assert sp.text == "Hello"
        assert sp.start_seconds == 0.0
        assert sp.end_seconds == 2.0
        assert sp.style == "default"
        assert sp.playback_behavior == "pop-on"
        assert sp.word_timings == []
        assert sp.metadata is None

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        wt = WordTiming(word="hi", start_seconds=0.0, end_seconds=0.5)
        sp = SubtitlePlan(
            id="sub-1",
            text="Hi there",
            start_seconds=1.0,
            end_seconds=3.0,
            style="emphasis",
            word_timings=[wt],
            playback_behavior="karaoke",
            metadata={"key": "val"},
        )
        assert sp.style == "emphasis"
        assert sp.playback_behavior == "karaoke"
        assert sp.word_timings == [wt]

    def test_empty_id_raises(self) -> None:
        """Empty id must raise ValueError."""
        with pytest.raises(ValueError, match=r"id.*non-empty"):
            SubtitlePlan(id="", text="Hi", start_seconds=0.0, end_seconds=1.0)

    def test_empty_text_raises(self) -> None:
        """Empty text must raise ValueError."""
        with pytest.raises(ValueError, match=r"text.*non-empty"):
            SubtitlePlan(id="s1", text="", start_seconds=0.0, end_seconds=1.0)

    def test_negative_start_raises(self) -> None:
        """Negative start_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"start_seconds.*>= 0"):
            SubtitlePlan(id="s1", text="Hi", start_seconds=-1.0, end_seconds=1.0)

    def test_end_equals_start_raises(self) -> None:
        """end_seconds equal to start_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"end_seconds.*> start"):
            SubtitlePlan(id="s1", text="Hi", start_seconds=1.0, end_seconds=1.0)

    def test_invalid_playback_behavior_raises(self) -> None:
        """Invalid playback_behavior must raise ValueError."""
        with pytest.raises(ValueError, match=r"playback_behavior"):
            SubtitlePlan(
                id="s1",
                text="Hi",
                start_seconds=0.0,
                end_seconds=1.0,
                playback_behavior="invalid",
            )

    def test_all_valid_playback_behaviors(self) -> None:
        """All valid playback behaviors must be accepted."""
        for behavior in VALID_SUBTITLE_PLAYBACK_BEHAVIORS:
            sp = SubtitlePlan(
                id="s1",
                text="Hi",
                start_seconds=0.0,
                end_seconds=1.0,
                playback_behavior=behavior,
            )
            assert sp.playback_behavior == behavior

    def test_frozen_immutability(self) -> None:
        """SubtitlePlan must be frozen."""
        sp = SubtitlePlan(id="s1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        with pytest.raises(AttributeError):
            sp.id = "s2"  # type: ignore[misc]


class TestSubtitlePlanEquality:
    """SubtitlePlan equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        sp1 = SubtitlePlan(id="s1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        sp2 = SubtitlePlan(id="s1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        assert sp1 == sp2

    def test_not_equal_different_id(self) -> None:
        """Different id produces unequal objects."""
        sp1 = SubtitlePlan(id="s1", text="Hi", start_seconds=0.0, end_seconds=1.0)
        sp2 = SubtitlePlan(id="s2", text="Hi", start_seconds=0.0, end_seconds=1.0)
        assert sp1 != sp2


# ===================================================================
# ShotPlan tests
# ===================================================================


class TestShotPlanConstruction:
    """ShotPlan construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with id and duration."""
        sp = ShotPlan(id="shot-1", duration_seconds=5.0)
        assert sp.id == "shot-1"
        assert sp.duration_seconds == 5.0
        assert sp.asset is None
        assert sp.effects == []
        assert sp.camera_motion_preset is None
        assert sp.transform_overrides is None
        assert sp.metadata is None

    def test_construct_with_asset(self, sample_asset: AssetReference) -> None:
        """Construction with asset reference."""
        sp = ShotPlan(id="shot-1", duration_seconds=3.0, asset=sample_asset)
        assert sp.asset == sample_asset

    def test_construct_with_effects(self) -> None:
        """Construction with effects list."""
        sp = ShotPlan(
            id="shot-1",
            duration_seconds=5.0,
            effects=["drop-shadow", "blur"],
        )
        assert sp.effects == ["drop-shadow", "blur"]

    def test_empty_id_raises(self) -> None:
        """Empty id must raise ValueError."""
        with pytest.raises(ValueError, match=r"id.*non-empty"):
            ShotPlan(id="", duration_seconds=5.0)

    def test_zero_duration_raises(self) -> None:
        """Zero duration_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"duration_seconds.*> 0"):
            ShotPlan(id="shot-1", duration_seconds=0.0)

    def test_negative_duration_raises(self) -> None:
        """Negative duration_seconds must raise ValueError."""
        with pytest.raises(ValueError, match=r"duration_seconds.*> 0"):
            ShotPlan(id="shot-1", duration_seconds=-1.0)

    def test_frozen_immutability(self) -> None:
        """ShotPlan must be frozen."""
        sp = ShotPlan(id="shot-1", duration_seconds=5.0)
        with pytest.raises(AttributeError):
            sp.id = "shot-2"  # type: ignore[misc]


class TestShotPlanEquality:
    """ShotPlan equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        sp1 = ShotPlan(id="shot-1", duration_seconds=5.0)
        sp2 = ShotPlan(id="shot-1", duration_seconds=5.0)
        assert sp1 == sp2

    def test_not_equal_different_id(self) -> None:
        """Different id produces unequal objects."""
        sp1 = ShotPlan(id="shot-1", duration_seconds=5.0)
        sp2 = ShotPlan(id="shot-2", duration_seconds=5.0)
        assert sp1 != sp2


# ===================================================================
# ScenePlan tests
# ===================================================================


class TestScenePlanConstruction:
    """ScenePlan construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with id only."""
        sp = ScenePlan(id="scene-1")
        assert sp.id == "scene-1"
        assert sp.name == ""
        assert sp.shot_plans == []
        assert sp.narration is None
        assert sp.subtitle_plans == []
        assert sp.transition_in is None
        assert sp.transition_out is None
        assert sp.timing_target_seconds is None
        assert sp.metadata is None

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        shot = ShotPlan(id="s1", duration_seconds=3.0)
        sub = SubtitlePlan(
            id="sub1", text="Hi", start_seconds=0.0, end_seconds=1.0
        )
        trans = TransitionPlan(transition_type="crossfade")
        sp = ScenePlan(
            id="scene-1",
            name="Intro",
            shot_plans=[shot],
            subtitle_plans=[sub],
            transition_in=trans,
            transition_out=trans,
            timing_target_seconds=10.0,
            metadata={"key": "val"},
        )
        assert sp.name == "Intro"
        assert len(sp.shot_plans) == 1
        assert len(sp.subtitle_plans) == 1
        assert sp.timing_target_seconds == 10.0

    def test_empty_id_raises(self) -> None:
        """Empty id must raise ValueError."""
        with pytest.raises(ValueError, match=r"id.*non-empty"):
            ScenePlan(id="")

    def test_frozen_immutability(self) -> None:
        """ScenePlan must be frozen."""
        sp = ScenePlan(id="scene-1")
        with pytest.raises(AttributeError):
            sp.id = "scene-2"  # type: ignore[misc]


class TestScenePlanEquality:
    """ScenePlan equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        sp1 = ScenePlan(id="scene-1")
        sp2 = ScenePlan(id="scene-1")
        assert sp1 == sp2

    def test_not_equal_different_id(self) -> None:
        """Different id produces unequal objects."""
        sp1 = ScenePlan(id="scene-1")
        sp2 = ScenePlan(id="scene-2")
        assert sp1 != sp2


# ===================================================================
# StoryPlan tests
# ===================================================================


class TestStoryPlanConstruction:
    """StoryPlan construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with scenes list."""
        scene = ScenePlan(id="scene-1")
        sp = StoryPlan(scenes=[scene])
        assert len(sp.scenes) == 1
        assert sp.title == ""
        assert sp.target_duration_seconds is None
        assert sp.metadata is None

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields."""
        scene = ScenePlan(id="scene-1")
        sp = StoryPlan(
            scenes=[scene],
            title="My Story",
            target_duration_seconds=30.0,
            metadata={"topic": "test"},
        )
        assert sp.title == "My Story"
        assert sp.target_duration_seconds == 30.0

    def test_empty_scenes_allowed_at_dataclass_level(self) -> None:
        """Empty scenes list is allowed at dataclass level.

        Note: PG-001 (at least one scene) is enforced by
        PlanningValidator, not by the dataclass.
        """
        sp = StoryPlan(scenes=[])
        assert sp.scenes == []

    def test_multiple_scenes(self) -> None:
        """Multiple scenes are supported."""
        scenes = [ScenePlan(id=f"scene-{i}") for i in range(5)]
        sp = StoryPlan(scenes=scenes)
        assert len(sp.scenes) == 5

    def test_frozen_immutability(self) -> None:
        """StoryPlan must be frozen."""
        sp = StoryPlan(scenes=[ScenePlan(id="s1")])
        with pytest.raises(AttributeError):
            sp.title = "changed"  # type: ignore[misc]


class TestStoryPlanEquality:
    """StoryPlan equality comparisons."""

    def test_equal_same_values(self) -> None:
        """Equal values produce equal objects."""
        sp1 = StoryPlan(scenes=[ScenePlan(id="s1")], title="A")
        sp2 = StoryPlan(scenes=[ScenePlan(id="s1")], title="A")
        assert sp1 == sp2

    def test_not_equal_different_title(self) -> None:
        """Different title produces unequal objects."""
        sp1 = StoryPlan(scenes=[ScenePlan(id="s1")], title="A")
        sp2 = StoryPlan(scenes=[ScenePlan(id="s1")], title="B")
        assert sp1 != sp2


# ===================================================================
# ProjectPlan tests
# ===================================================================


class TestProjectPlanConstruction:
    """ProjectPlan construction and validation."""

    def test_construct_defaults(self) -> None:
        """Default construction with all defaults."""
        pp = ProjectPlan()
        assert pp.frame_rate == 24
        assert pp.resolution_width == 1920
        assert pp.resolution_height == 1080
        assert pp.default_transition == "crossfade"
        assert pp.default_transition_duration_seconds == 0.5
        assert pp.generation_options is None
        assert pp.metadata is None

    def test_construct_with_all_fields(self) -> None:
        """Construction with all fields provided."""
        pp = ProjectPlan(
            frame_rate=30,
            resolution_width=1280,
            resolution_height=720,
            default_transition="fade-to-black",
            default_transition_duration_seconds=1.0,
            generation_options={"insert_gaps": True},
            metadata={"tone": "educational"},
        )
        assert pp.frame_rate == 30
        assert pp.resolution_width == 1280
        assert pp.default_transition == "fade-to-black"

    def test_all_valid_frame_rates(self) -> None:
        """All valid frame rates must be accepted."""
        for fps in VALID_FRAME_RATES:
            pp = ProjectPlan(frame_rate=fps)
            assert pp.frame_rate == fps

    def test_invalid_frame_rate_raises(self) -> None:
        """Invalid frame_rate must raise ValueError."""
        with pytest.raises(ValueError, match=r"frame_rate"):
            ProjectPlan(frame_rate=29)

    def test_zero_frame_rate_raises(self) -> None:
        """Zero frame_rate must raise ValueError."""
        with pytest.raises(ValueError, match=r"frame_rate"):
            ProjectPlan(frame_rate=0)

    def test_zero_width_raises(self) -> None:
        """Zero resolution_width must raise ValueError."""
        with pytest.raises(ValueError, match=r"resolution_width"):
            ProjectPlan(resolution_width=0)

    def test_negative_width_raises(self) -> None:
        """Negative resolution_width must raise ValueError."""
        with pytest.raises(ValueError, match=r"resolution_width"):
            ProjectPlan(resolution_width=-1)

    def test_zero_height_raises(self) -> None:
        """Zero resolution_height must raise ValueError."""
        with pytest.raises(ValueError, match=r"resolution_height"):
            ProjectPlan(resolution_height=0)

    def test_negative_height_raises(self) -> None:
        """Negative resolution_height must raise ValueError."""
        with pytest.raises(ValueError, match=r"resolution_height"):
            ProjectPlan(resolution_height=-1)

    def test_invalid_default_transition_raises(self) -> None:
        """Invalid default_transition must raise ValueError."""
        with pytest.raises(ValueError, match=r"default_transition"):
            ProjectPlan(default_transition="invalid")

    def test_all_valid_transition_types_accepted(self) -> None:
        """All 16 AITL transition types must be accepted."""
        for ttype in VALID_TRANSITION_TYPES:
            pp = ProjectPlan(default_transition=ttype)
            assert pp.default_transition == ttype

    def test_negative_transition_duration_raises(self) -> None:
        """Negative transition duration must raise ValueError."""
        with pytest.raises(ValueError, match=r"duration_seconds.*>= 0"):
            ProjectPlan(default_transition_duration_seconds=-0.5)

    def test_zero_transition_duration_allowed(self) -> None:
        """Zero transition duration is allowed."""
        pp = ProjectPlan(default_transition_duration_seconds=0.0)
        assert pp.default_transition_duration_seconds == 0.0

    def test_frozen_immutability(self) -> None:
        """ProjectPlan must be frozen."""
        pp = ProjectPlan()
        with pytest.raises(AttributeError):
            pp.frame_rate = 30  # type: ignore[misc]


class TestProjectPlanEquality:
    """ProjectPlan equality comparisons."""

    def test_equal_same_defaults(self) -> None:
        """Default values produce equal objects."""
        pp1 = ProjectPlan()
        pp2 = ProjectPlan()
        assert pp1 == pp2

    def test_not_equal_different_fps(self) -> None:
        """Different frame rates produce unequal objects."""
        pp1 = ProjectPlan(frame_rate=24)
        pp2 = ProjectPlan(frame_rate=30)
        assert pp1 != pp2


# ===================================================================
# Constants tests
# ===================================================================


class TestConstants:
    """Verify constant values."""

    def test_valid_frame_rates(self) -> None:
        """VALID_FRAME_RATES contains expected values."""
        assert VALID_FRAME_RATES == (24, 25, 30, 48, 50, 60)

    def test_valid_transition_types_count(self) -> None:
        """VALID_TRANSITION_TYPES must contain exactly 16 types."""
        assert len(VALID_TRANSITION_TYPES) == 16

    def test_valid_asset_types(self) -> None:
        """VALID_ASSET_TYPES contains expected values."""
        assert VALID_ASSET_TYPES == ("image", "video", "audio", "music")

    def test_valid_playback_behaviors(self) -> None:
        """VALID_SUBTITLE_PLAYBACK_BEHAVIORS contains expected values."""
        assert VALID_SUBTITLE_PLAYBACK_BEHAVIORS == (
            "pop-on",
            "karaoke",
            "typewriter",
            "fade-in-out",
        )
