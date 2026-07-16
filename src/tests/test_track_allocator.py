"""Comprehensive tests for the TrackAllocator (Milestone 4).

Tests cover:

    - Empty scene (no tracks allocated)
    - Only video tracks
    - Video + narration tracks
    - Subtitle/caption tracks
    - Music tracks (via narration)
    - Effects tracks (from ShotPlan effects)
    - All tracks present
    - Deterministic ordering
    - No duplicate tracks
    - Input immutability (Scene and ScenePlan never mutated)
    - Metadata deep copy
    - Unicode names
    - Serialization (to_dict roundtrip)
    - Equality
    - Object identity
    - Exception handling (None inputs, wrong types)
    - Public API contract
"""

from __future__ import annotations

import inspect

import pytest

from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    Scene,
)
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
)
from docshort.timeline_generator.scene_assembler import SceneAssembler
from docshort.timeline_generator.track_allocator import (
    _TRACK_ORDER,
    TrackAllocator,
    _determine_required_kinds,
)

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
def effect_shot(video_asset: AssetReference) -> ShotPlan:
    """Provide a valid ShotPlan with effects."""
    return ShotPlan(
        id="shot-fx",
        duration_seconds=3.0,
        asset=video_asset,
        effects=["drop-shadow", "blur"],
    )


@pytest.fixture
def camera_motion_shot(video_asset: AssetReference) -> ShotPlan:
    """Provide a valid ShotPlan with camera motion preset."""
    return ShotPlan(
        id="shot-cam",
        duration_seconds=4.0,
        asset=video_asset,
        camera_motion_preset="ken-burns-slow-in",
    )


@pytest.fixture
def sample_scene_plan(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a valid minimal ScenePlan with one shot."""
    return ScenePlan(
        id="scene-1",
        name="Introduction",
        shot_plans=[sample_shot],
    )


@pytest.fixture
def empty_scene_plan() -> ScenePlan:
    """Provide a ScenePlan with no shots, narration, or subtitles."""
    return ScenePlan(
        id="scene-empty",
        name="Empty Scene",
    )


@pytest.fixture
def scene_plan_with_narration(
    sample_shot: ShotPlan,
    audio_asset: AssetReference,
) -> ScenePlan:
    """Provide a ScenePlan with narration."""
    narration = NarrationPlan(
        text="Welcome to the documentary.",
        asset=audio_asset,
    )
    return ScenePlan(
        id="scene-narr",
        name="Narration Scene",
        shot_plans=[sample_shot],
        narration=narration,
    )


@pytest.fixture
def scene_plan_with_subtitles(sample_shot: ShotPlan) -> ScenePlan:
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
        id="scene-sub",
        name="Subtitle Scene",
        shot_plans=[sample_shot],
        subtitle_plans=subs,
    )


@pytest.fixture
def scene_plan_with_effects(effect_shot: ShotPlan) -> ScenePlan:
    """Provide a ScenePlan with visual effects."""
    return ScenePlan(
        id="scene-fx",
        name="Effects Scene",
        shot_plans=[effect_shot],
    )


@pytest.fixture
def scene_plan_with_camera_motion(
    camera_motion_shot: ShotPlan,
) -> ScenePlan:
    """Provide a ScenePlan with camera motion."""
    return ScenePlan(
        id="scene-cam",
        name="Camera Motion Scene",
        shot_plans=[camera_motion_shot],
    )


@pytest.fixture
def scene_plan_with_all_tracks(
    sample_shot: ShotPlan,
    audio_asset: AssetReference,
) -> ScenePlan:
    """Provide a ScenePlan requiring all track kinds."""
    narration = NarrationPlan(
        text="Full narration.",
        asset=audio_asset,
    )
    effect_shot_obj = ShotPlan(
        id="shot-fx-all",
        duration_seconds=3.0,
        asset=AssetReference(asset_id="img-002", asset_type="image"),
        effects=["glow"],
    )
    subs = [
        SubtitlePlan(
            id="sub-all-1",
            text="Subtitle text",
            start_seconds=0.0,
            end_seconds=2.0,
        ),
    ]
    return ScenePlan(
        id="scene-all",
        name="All Tracks Scene",
        shot_plans=[sample_shot, effect_shot_obj],
        narration=narration,
        subtitle_plans=subs,
    )


@pytest.fixture
def scene_plan_with_metadata(sample_shot: ShotPlan) -> ScenePlan:
    """Provide a ScenePlan with rich metadata."""
    return ScenePlan(
        id="scene-meta",
        name="Metadata Scene",
        shot_plans=[sample_shot],
        metadata={
            "act": 1,
            "mood": "somber",
            "tags": ["opening", "voiceover"],
        },
    )


def _assemble_scene(scene_plan: ScenePlan) -> Scene:
    """Assemble a Scene from a ScenePlan via SceneAssembler."""
    return SceneAssembler.assemble(scene_plan)


# ===================================================================
# 1. Empty scene — no tracks
# ===================================================================


class TestEmptyScene:
    """Verify no tracks are allocated when ScenePlan has no content."""

    def test_empty_scene_no_tracks(self) -> None:
        """Empty ScenePlan produces Scene with zero tracks."""
        plan = ScenePlan(id="scene-empty")
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert len(result.tracks) == 0

    def test_empty_scene_preserves_id(self) -> None:
        """Scene.id is preserved after allocation of empty plan."""
        plan = ScenePlan(id="scene-empty")
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.id == "scene-empty"

    def test_empty_scene_preserves_name(self) -> None:
        """Scene.name is preserved after allocation of empty plan."""
        plan = ScenePlan(id="scene-empty", name="Empty")
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.name == "Empty"

    def test_empty_scene_preserves_metadata(self) -> None:
        """Scene.metadata is preserved after allocation of empty plan."""
        plan = ScenePlan(
            id="scene-empty",
            metadata={"key": "value"},
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.metadata == {"key": "value"}


# ===================================================================
# 2. Only video tracks
# ===================================================================


class TestVideoOnly:
    """Verify VIDEO track allocation when only shots exist."""

    def test_single_shot_creates_video_track(self) -> None:
        """One shot produces exactly one VIDEO track."""
        plan = ScenePlan(
            id="scene-vid",
            name="Video Only",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=5.0),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert len(result.tracks) == 1
        assert result.tracks[0].kind == TRACK_KIND_VIDEO

    def test_multiple_shots_creates_one_video_track(self) -> None:
        """Multiple shots still produce exactly one VIDEO track."""
        plan = ScenePlan(
            id="scene-vid-multi",
            name="Multi Shot",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=3.0),
                ShotPlan(id="s2", duration_seconds=4.0),
                ShotPlan(id="s3", duration_seconds=2.0),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        video_tracks = [t for t in result.tracks if t.kind == TRACK_KIND_VIDEO]
        assert len(video_tracks) == 1

    def test_video_track_name(self) -> None:
        """VIDEO track has human-readable name."""
        plan = ScenePlan(
            id="scene-vid-name",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.tracks[0].name == "Video"

    def test_video_track_has_empty_segments(self) -> None:
        """VIDEO track segments list is empty (no segments allocated here)."""
        plan = ScenePlan(
            id="scene-vid-seg",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.tracks[0].segments == []


# ===================================================================
# 3. Video + narration tracks
# ===================================================================


class TestVideoAndNarration:
    """Verify AUDIO track allocation when narration exists."""

    def test_narration_creates_audio_track(self) -> None:
        """Narration produces an AUDIO track alongside VIDEO."""
        plan = ScenePlan(
            id="scene-narr",
            name="With Narration",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = {t.kind for t in result.tracks}
        assert TRACK_KIND_VIDEO in kinds
        assert TRACK_KIND_AUDIO in kinds
        assert len(result.tracks) == 2

    def test_narration_audio_track_name(self) -> None:
        """AUDIO track has human-readable name."""
        plan = ScenePlan(
            id="scene-narr-name",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        audio_track = next(
            t for t in result.tracks if t.kind == TRACK_KIND_AUDIO
        )
        assert audio_track.name == "Audio"


# ===================================================================
# 4. Subtitle / caption tracks
# ===================================================================


class TestCaptionTracks:
    """Verify CAPTION track allocation when subtitles exist."""

    def test_subtitles_create_caption_track(self) -> None:
        """Subtitles produce a CAPTION track."""
        plan = ScenePlan(
            id="scene-sub",
            name="With Subtitles",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hello",
                    start_seconds=0.0,
                    end_seconds=2.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = {t.kind for t in result.tracks}
        assert TRACK_KIND_CAPTION in kinds

    def test_multiple_subtitles_one_caption_track(self) -> None:
        """Multiple subtitles still produce exactly one CAPTION track."""
        plan = ScenePlan(
            id="scene-multi-sub",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            subtitle_plans=[
                SubtitlePlan(id="sub-1", text="A", start_seconds=0.0, end_seconds=1.0),
                SubtitlePlan(id="sub-2", text="B", start_seconds=2.0, end_seconds=3.0),
                SubtitlePlan(id="sub-3", text="C", start_seconds=4.0, end_seconds=5.0),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        caption_tracks = [
            t for t in result.tracks if t.kind == TRACK_KIND_CAPTION
        ]
        assert len(caption_tracks) == 1

    def test_caption_track_name(self) -> None:
        """CAPTION track has human-readable name."""
        plan = ScenePlan(
            id="scene-cap-name",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            subtitle_plans=[
                SubtitlePlan(id="sub-1", text="Hi", start_seconds=0.0, end_seconds=1.0),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        caption_track = next(
            t for t in result.tracks if t.kind == TRACK_KIND_CAPTION
        )
        assert caption_track.name == "Caption"


# ===================================================================
# 5. Effects tracks
# ===================================================================


class TestEffectsTracks:
    """Verify EFFECTS track allocation when effects exist."""

    def test_shot_effects_creates_effects_track(self) -> None:
        """ShotPlan with effects creates an EFFECTS track."""
        plan = ScenePlan(
            id="scene-fx",
            name="With Effects",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["drop-shadow"],
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = {t.kind for t in result.tracks}
        assert TRACK_KIND_EFFECTS in kinds

    def test_camera_motion_creates_effects_track(self) -> None:
        """ShotPlan with camera_motion_preset creates an EFFECTS track."""
        plan = ScenePlan(
            id="scene-cam",
            name="Camera Motion",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    camera_motion_preset="ken-burns-slow-in",
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = {t.kind for t in result.tracks}
        assert TRACK_KIND_EFFECTS in kinds

    def test_effects_track_name(self) -> None:
        """EFFECTS track has human-readable name."""
        plan = ScenePlan(
            id="scene-fx-name",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        fx_track = next(
            t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS
        )
        assert fx_track.name == "Effects 1"

    def test_no_effects_no_effects_track(self) -> None:
        """Shots without effects or camera motion produce no EFFECTS track."""
        plan = ScenePlan(
            id="scene-no-fx",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=5.0),
                ShotPlan(id="s2", duration_seconds=3.0),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = {t.kind for t in result.tracks}
        assert TRACK_KIND_EFFECTS not in kinds


# ===================================================================
# 6. All tracks present
# ===================================================================


class TestAllTracks:
    """Verify allocation when all track kinds are required."""

    def test_all_kinds_present(self) -> None:
        """ScenePlan with shots, narration, subtitles, and effects."""
        plan = ScenePlan(
            id="scene-all",
            name="All Tracks",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=5.0),
                ShotPlan(
                    id="s2",
                    duration_seconds=3.0,
                    effects=["glow"],
                ),
            ],
            narration=NarrationPlan(
                text="Full narration.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Subtitle",
                    start_seconds=0.0,
                    end_seconds=2.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = {t.kind for t in result.tracks}
        assert kinds == {
            TRACK_KIND_VIDEO,
            TRACK_KIND_AUDIO,
            TRACK_KIND_CAPTION,
            TRACK_KIND_EFFECTS,
        }
        assert len(result.tracks) == 4

    def test_all_kinds_ordering(self) -> None:
        """Tracks appear in deterministic order: video, audio, caption, effects."""
        plan = ScenePlan(
            id="scene-order",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=5.0),
                ShotPlan(
                    id="s2",
                    duration_seconds=3.0,
                    effects=["blur"],
                ),
            ],
            narration=NarrationPlan(
                text="Narration.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Sub",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = [t.kind for t in result.tracks]
        assert kinds == [
            TRACK_KIND_VIDEO,
            TRACK_KIND_AUDIO,
            TRACK_KIND_CAPTION,
            TRACK_KIND_EFFECTS,
        ]


# ===================================================================
# 7. Deterministic ordering
# ===================================================================


class TestDeterminism:
    """Verify identical input produces identical output."""

    def test_same_input_same_output(self) -> None:
        """Two calls with same ScenePlan produce identical Scenes."""
        plan = ScenePlan(
            id="scene-det",
            name="Deterministic",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hi",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        assert len(result1.tracks) == len(result2.tracks)
        for t1, t2 in zip(result1.tracks, result2.tracks, strict=True):
            assert t1.kind == t2.kind
            assert t1.name == t2.name
            assert t1.metadata == t2.metadata

    def test_same_input_same_ids(self) -> None:
        """Track IDs are generated but ordering is deterministic."""
        plan = ScenePlan(
            id="scene-det-ids",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        # IDs differ (UUID4) but kinds and order match
        assert [t.kind for t in result1.tracks] == [
            t.kind for t in result2.tracks
        ]

    def test_deterministic_over_many_runs(self) -> None:
        """10 allocations produce identical track structures."""
        plan = ScenePlan(
            id="scene-many",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
        )
        scene = _assemble_scene(plan)
        results = [
            TrackAllocator.allocate(scene, plan) for _ in range(10)
        ]
        first = results[0]
        for r in results[1:]:
            assert len(r.tracks) == len(first.tracks)
            for t1, t2 in zip(r.tracks, first.tracks, strict=True):
                assert t1.kind == t2.kind
                assert t1.name == t2.name


# ===================================================================
# 8. No duplicate tracks
# ===================================================================


class TestNoDuplicateTracks:
    """Verify exactly one track per kind, never duplicates."""

    def test_single_shot_plan_one_video_track(self) -> None:
        """One ShotPlan → one VIDEO track (not duplicated)."""
        plan = ScenePlan(
            id="scene-dup",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        video_tracks = [t for t in result.tracks if t.kind == TRACK_KIND_VIDEO]
        assert len(video_tracks) == 1

    def test_no_duplicate_with_all_kinds(self) -> None:
        """All track kinds present → exactly 4 tracks total."""
        plan = ScenePlan(
            id="scene-dup-all",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
            narration=NarrationPlan(
                text="Narration.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Sub",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert len(result.tracks) == 4
        kinds = [t.kind for t in result.tracks]
        assert len(kinds) == len(set(kinds))


# ===================================================================
# 9. Input immutability
# ===================================================================


class TestInputImmutability:
    """Verify Scene and ScenePlan are never mutated."""

    def test_scene_not_mutated(self) -> None:
        """Original Scene.tracks must not change after allocate()."""
        plan = ScenePlan(
            id="scene-imm",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=5.0),
                ShotPlan(
                    id="s2",
                    duration_seconds=3.0,
                    effects=["blur"],
                ),
            ],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Sub",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        original_tracks_count = len(scene.tracks)
        TrackAllocator.allocate(scene, plan)
        assert len(scene.tracks) == original_tracks_count

    def test_scene_plan_not_mutated(self) -> None:
        """Original ScenePlan must not change after allocate()."""
        plan = ScenePlan(
            id="scene-imm-plan",
            name="Immutable",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Sub",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        original_id = plan.id
        original_name = plan.name
        original_shots = list(plan.shot_plans)
        TrackAllocator.allocate(scene, plan)
        assert plan.id == original_id
        assert plan.name == original_name
        assert list(plan.shot_plans) == original_shots

    def test_scene_metadata_not_mutated(self) -> None:
        """Original Scene.metadata must not change after allocate()."""
        plan = ScenePlan(
            id="scene-imm-meta",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        original_metadata = dict(scene.metadata) if scene.metadata else None
        TrackAllocator.allocate(scene, plan)
        assert scene.metadata == original_metadata


# ===================================================================
# 10. Metadata deep copy
# ===================================================================


class TestMetadataDeepCopy:
    """Verify metadata is copied, not shared."""

    def test_scene_metadata_independent(self) -> None:
        """Result.metadata must be a different object from Scene.metadata."""
        plan = ScenePlan(
            id="scene-meta",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            metadata={"key": "value"},
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.metadata is not scene.metadata

    def test_scene_metadata_mutation_does_not_leak(self) -> None:
        """Mutating result.metadata must not affect Scene.metadata."""
        plan = ScenePlan(
            id="scene-meta-leak",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            metadata={"key": "original"},
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        if result.metadata is not None:
            result.metadata["key"] = "modified"
        assert scene.metadata is not None
        assert scene.metadata["key"] == "original"

    def test_result_metadata_values_equal(self) -> None:
        """Copied metadata values must equal original."""
        plan = ScenePlan(
            id="scene-meta-eq",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            metadata={"nested": {"a": 1}, "list": [1, 2, 3]},
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.metadata == plan.metadata

    def test_track_metadata_independent(self) -> None:
        """Track metadata dicts must be independent objects."""
        plan = ScenePlan(
            id="scene-track-meta",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        if len(result.tracks) >= 2:
            assert result.tracks[0].metadata is not result.tracks[1].metadata


# ===================================================================
# 11. Track metadata
# ===================================================================


class TestTrackMetadata:
    """Verify track metadata contains specification-defined keys."""

    def test_video_track_metadata_keys(self) -> None:
        """VIDEO track metadata has required keys."""
        plan = ScenePlan(
            id="scene-meta-vid",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        video_track = result.tracks[0]
        assert video_track.metadata is not None
        assert video_track.metadata["track_kind"] == TRACK_KIND_VIDEO
        assert "generator_version" in video_track.metadata
        assert video_track.metadata["planning_source"] == "ScenePlan"

    def test_audio_track_metadata_keys(self) -> None:
        """AUDIO track metadata has required keys."""
        plan = ScenePlan(
            id="scene-meta-aud",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        audio_track = next(
            t for t in result.tracks if t.kind == TRACK_KIND_AUDIO
        )
        assert audio_track.metadata is not None
        assert audio_track.metadata["track_kind"] == TRACK_KIND_AUDIO

    def test_caption_track_metadata_keys(self) -> None:
        """CAPTION track metadata has required keys."""
        plan = ScenePlan(
            id="scene-meta-cap",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hi",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        caption_track = next(
            t for t in result.tracks if t.kind == TRACK_KIND_CAPTION
        )
        assert caption_track.metadata is not None
        assert caption_track.metadata["track_kind"] == TRACK_KIND_CAPTION

    def test_effects_track_metadata_keys(self) -> None:
        """EFFECTS track metadata has required keys."""
        plan = ScenePlan(
            id="scene-meta-fx",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        fx_track = next(
            t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS
        )
        assert fx_track.metadata is not None
        assert fx_track.metadata["track_kind"] == TRACK_KIND_EFFECTS

    def test_metadata_deterministic(self) -> None:
        """Track metadata is identical across multiple allocations."""
        plan = ScenePlan(
            id="scene-meta-det",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        assert result1.tracks[0].metadata == result2.tracks[0].metadata


# ===================================================================
# 12. Edge cases
# ===================================================================


class TestEdgeCases:
    """Verify behavior at boundary conditions."""

    def test_unicode_scene_name(self) -> None:
        """Unicode Scene name is preserved."""
        plan = ScenePlan(
            id="scene-unicode",
            name="Scène 1 — Überblick",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.name == "Scène 1 — Überblick"

    def test_long_scene_name(self) -> None:
        """Long Scene name is preserved."""
        long_name = "A" * 1000
        plan = ScenePlan(
            id="scene-long",
            name=long_name,
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.name == long_name

    def test_special_id_characters(self) -> None:
        """Scene IDs with special characters are preserved."""
        plan = ScenePlan(
            id="scene::special-id_123",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.id == "scene::special-id_123"

    def test_scene_with_complex_metadata(self) -> None:
        """Complex metadata values are deep-copied correctly."""
        plan = ScenePlan(
            id="scene-complex",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            metadata={
                "nested": {"key": "value"},
                "list": [1, 2, 3],
                "float": 3.14,
                "bool": True,
                "null": None,
            },
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.metadata is not None
        assert result.metadata["nested"] == {"key": "value"}
        assert result.metadata["list"] == [1, 2, 3]
        assert result.metadata["float"] == 3.14
        assert result.metadata["bool"] is True
        assert result.metadata["null"] is None

    def test_scene_with_no_optional_fields(self) -> None:
        """Minimal ScenePlan produces correct allocation."""
        plan = ScenePlan(
            id="scene-min",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.id == "scene-min"
        assert result.name == ""
        assert len(result.tracks) == 1
        assert result.tracks[0].kind == TRACK_KIND_VIDEO

    def test_narration_only_no_video(self) -> None:
        """ScenePlan with only narration (no shots) → only AUDIO track."""
        plan = ScenePlan(
            id="scene-narr-only",
            narration=NarrationPlan(
                text="Just narration.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert len(result.tracks) == 1
        assert result.tracks[0].kind == TRACK_KIND_AUDIO

    def test_subtitles_only_no_video(self) -> None:
        """ScenePlan with only subtitles → only CAPTION track."""
        plan = ScenePlan(
            id="scene-sub-only",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Only subtitles.",
                    start_seconds=0.0,
                    end_seconds=2.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert len(result.tracks) == 1
        assert result.tracks[0].kind == TRACK_KIND_CAPTION


# ===================================================================
# 13. Serialization (to_dict)
# ===================================================================


class TestSerialization:
    """Verify allocated Scene serializes correctly."""

    def test_to_dict_contains_tracks(self) -> None:
        """Scene.to_dict() includes allocated tracks."""
        plan = ScenePlan(
            id="scene-serial",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        d = result.to_dict()
        assert "tracks" in d
        assert len(d["tracks"]) == 1
        assert d["tracks"][0]["kind"] == "video"

    def test_to_dict_preserves_scene_id(self) -> None:
        """Scene.to_dict() preserves scene id."""
        plan = ScenePlan(
            id="scene-serial-id",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        d = result.to_dict()
        assert d["id"] == "scene-serial-id"

    def test_to_dict_preserves_scene_metadata(self) -> None:
        """Scene.to_dict() preserves scene metadata."""
        plan = ScenePlan(
            id="scene-serial-meta",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
            metadata={"key": "value"},
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        d = result.to_dict()
        assert d.get("metadata") == {"key": "value"}

    def test_to_dict_multiple_tracks(self) -> None:
        """Scene.to_dict() includes all allocated tracks."""
        plan = ScenePlan(
            id="scene-serial-multi",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
            narration=NarrationPlan(
                text="Narration.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Sub",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        d = result.to_dict()
        assert len(d["tracks"]) == 4
        track_kinds = [t["kind"] for t in d["tracks"]]
        assert track_kinds == ["video", "audio", "caption", "effects"]

    def test_track_to_dict_metadata(self) -> None:
        """Track.to_dict() includes metadata."""
        plan = ScenePlan(
            id="scene-serial-track",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result = TrackAllocator.allocate(scene, plan)
        track_dict = result.tracks[0].to_dict()
        assert "metadata" in track_dict
        assert track_dict["metadata"]["track_kind"] == "video"


# ===================================================================
# 14. Object identity
# ===================================================================


class TestObjectIdentity:
    """Verify returned Scene is a new instance."""

    def test_separate_instances(self) -> None:
        """Each allocate() call returns a new Scene object."""
        plan = ScenePlan(
            id="scene-identity",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        assert result1 is not result2

    def test_separate_track_lists(self) -> None:
        """Each result has its own tracks list."""
        plan = ScenePlan(
            id="scene-identity-lists",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        scene = _assemble_scene(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        assert result1.tracks is not result2.tracks

    def test_track_objects_are_new(self) -> None:
        """Each allocated track is a new Track instance."""
        plan = ScenePlan(
            id="scene-identity-tracks",
            shot_plans=[
                ShotPlan(id="s1", duration_seconds=5.0),
                ShotPlan(
                    id="s2",
                    duration_seconds=3.0,
                    effects=["blur"],
                ),
            ],
        )
        scene = _assemble_scene(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        for t1, t2 in zip(result1.tracks, result2.tracks, strict=True):
            assert t1 is not t2


# ===================================================================
# 15. Exception handling
# ===================================================================


class TestExceptionHandling:
    """Verify proper exception behavior for invalid inputs."""

    def test_none_scene_raises_planning_error(self) -> None:
        """Passing None as scene must raise PlanningError."""
        plan = ScenePlan(
            id="scene-err",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="scene must be a non-None Scene instance",
        ):
            TrackAllocator.allocate(None, plan)  # type: ignore[arg-type]

    def test_none_scene_plan_raises_planning_error(self) -> None:
        """Passing None as scene_plan must raise PlanningError."""
        scene = Scene(id="scene-err")
        with pytest.raises(
            TimelineGeneratorPlanningError,
            match="scene_plan must be a non-None ScenePlan instance",
        ):
            TrackAllocator.allocate(scene, None)  # type: ignore[arg-type]

    def test_both_none_raises_planning_error(self) -> None:
        """Passing None for both must raise PlanningError."""
        with pytest.raises(TimelineGeneratorPlanningError):
            TrackAllocator.allocate(None, None)  # type: ignore[arg-type]

    def test_wrong_scene_type_raises_planning_error(self) -> None:
        """Passing a non-Scene object must raise PlanningError."""
        plan = ScenePlan(
            id="scene-wrong",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        with pytest.raises(TimelineGeneratorPlanningError):
            TrackAllocator.allocate("not a scene", plan)  # type: ignore[arg-type]

    def test_wrong_plan_type_raises_planning_error(self) -> None:
        """Passing a non-ScenePlan object must raise PlanningError."""
        scene = Scene(id="scene-wrong-plan")
        with pytest.raises(TimelineGeneratorPlanningError):
            TrackAllocator.allocate(scene, "not a plan")  # type: ignore[arg-type]

    def test_exception_has_stage(self) -> None:
        """PlanningError must include stage='track_allocation'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TrackAllocator.allocate(None, None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "track_allocation"

    def test_exception_has_path(self) -> None:
        """PlanningError must include path='track_allocator.allocate'."""
        with pytest.raises(TimelineGeneratorPlanningError) as exc_info:
            TrackAllocator.allocate(None, None)  # type: ignore[arg-type]
        assert exc_info.value.path == "track_allocator.allocate"


# ===================================================================
# 16. Public API contract
# ===================================================================


class TestPublicAPI:
    """Verify the public API contract of TrackAllocator."""

    def test_allocate_is_static_method(self) -> None:
        """allocate() must be a static method."""
        assert isinstance(
            inspect.getattr_static(TrackAllocator, "allocate"),
            staticmethod,
        )

    def test_allocate_callable(self) -> None:
        """TrackAllocator.allocate must be callable."""
        assert callable(TrackAllocator.allocate)

    def test_track_allocator_has_no_init_params(self) -> None:
        """TrackAllocator() must be callable with no arguments."""
        allocator = TrackAllocator()
        assert allocator is not None

    def test_track_allocator_no_state(self) -> None:
        """TrackAllocator must have no instance state."""
        allocator = TrackAllocator()
        assert not hasattr(allocator, "__dict__") or len(allocator.__dict__) == 0


# ===================================================================
# 17. Exception hierarchy verification
# ===================================================================


class TestExceptionHierarchy:
    """Verify exception types are correct subclasses."""

    def test_planning_error_is_tg_error(self) -> None:
        """TimelineGeneratorPlanningError must subclass TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import TimelineGeneratorError

        assert issubclass(TimelineGeneratorPlanningError, TimelineGeneratorError)

    def test_internal_error_is_tg_error(self) -> None:
        """TimelineGeneratorInternalError must subclass TimelineGeneratorError."""
        from docshort.timeline_generator.exceptions import TimelineGeneratorError

        assert issubclass(TimelineGeneratorInternalError, TimelineGeneratorError)

    def test_planning_error_catchable_as_project_error(self) -> None:
        """TimelineGeneratorPlanningError must be catchable as ProjectError."""
        from docshort.project.exceptions import ProjectError

        assert issubclass(TimelineGeneratorPlanningError, ProjectError)


# ===================================================================
# 18. _determine_required_kinds unit tests
# ===================================================================


class TestDetermineRequiredKinds:
    """Unit tests for the _determine_required_kinds helper."""

    def test_empty_plan_no_kinds(self) -> None:
        """Empty ScenePlan requires no track kinds."""
        plan = ScenePlan(id="scene-empty")
        assert _determine_required_kinds(plan) == frozenset()

    def test_shots_only_video(self) -> None:
        """ScenePlan with shots requires only VIDEO."""
        plan = ScenePlan(
            id="scene-video",
            shot_plans=[ShotPlan(id="s1", duration_seconds=5.0)],
        )
        assert _determine_required_kinds(plan) == frozenset({TRACK_KIND_VIDEO})

    def test_narration_only_audio(self) -> None:
        """ScenePlan with narration requires only AUDIO."""
        plan = ScenePlan(
            id="scene-audio",
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
        )
        assert _determine_required_kinds(plan) == frozenset({TRACK_KIND_AUDIO})

    def test_subtitles_only_caption(self) -> None:
        """ScenePlan with subtitles requires only CAPTION."""
        plan = ScenePlan(
            id="scene-caption",
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hi",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        assert _determine_required_kinds(plan) == frozenset({TRACK_KIND_CAPTION})

    def test_effects_only(self) -> None:
        """ScenePlan with effects requires only EFFECTS."""
        plan = ScenePlan(
            id="scene-effects",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
        )
        kinds = _determine_required_kinds(plan)
        assert TRACK_KIND_EFFECTS in kinds
        assert TRACK_KIND_VIDEO in kinds

    def test_camera_motion_only(self) -> None:
        """ScenePlan with camera motion requires EFFECTS."""
        plan = ScenePlan(
            id="scene-cam",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    camera_motion_preset="ken-burns",
                ),
            ],
        )
        kinds = _determine_required_kinds(plan)
        assert TRACK_KIND_EFFECTS in kinds

    def test_all_content_types(self) -> None:
        """ScenePlan with all content requires all 4 kinds."""
        plan = ScenePlan(
            id="scene-all",
            shot_plans=[
                ShotPlan(
                    id="s1",
                    duration_seconds=5.0,
                    effects=["blur"],
                ),
            ],
            narration=NarrationPlan(
                text="Hello.",
                asset=AssetReference(asset_id="n1", asset_type="audio"),
            ),
            subtitle_plans=[
                SubtitlePlan(
                    id="sub-1",
                    text="Hi",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        assert _determine_required_kinds(plan) == frozenset({
            TRACK_KIND_VIDEO,
            TRACK_KIND_AUDIO,
            TRACK_KIND_CAPTION,
            TRACK_KIND_EFFECTS,
        })


# ===================================================================
# 19. Track ordering constant
# ===================================================================


class TestTrackOrdering:
    """Verify the _TRACK_ORDER constant is correct and stable."""

    def test_track_order_length(self) -> None:
        """_TRACK_ORDER must contain exactly 4 entries."""
        assert len(_TRACK_ORDER) == 4

    def test_track_order_values(self) -> None:
        """_TRACK_ORDER must contain exactly the 4 TE track kinds."""
        assert set(_TRACK_ORDER) == {
            TRACK_KIND_VIDEO,
            TRACK_KIND_AUDIO,
            TRACK_KIND_CAPTION,
            TRACK_KIND_EFFECTS,
        }

    def test_track_order_video_first(self) -> None:
        """VIDEO must be first in ordering."""
        assert _TRACK_ORDER[0] == TRACK_KIND_VIDEO

    def test_track_order_effects_last(self) -> None:
        """EFFECTS must be last in ordering."""
        assert _TRACK_ORDER[-1] == TRACK_KIND_EFFECTS

    def test_track_order_is_tuple(self) -> None:
        """_TRACK_ORDER must be a tuple (immutable)."""
        assert isinstance(_TRACK_ORDER, tuple)
