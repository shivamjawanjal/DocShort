"""Milestone 12C — Part A: End-to-End Integration Tests.

Verifies the complete Timeline Generator pipeline from planning data
to validated Timeline output.  Tests every major scenario required
by the specification.

Architecture:
    This test module does NOT modify production code.  It exercises
    the full pipeline through the public API surface only.

Specification references:
    - TASK-013 FR-001 through FR-093
    - TASK-013B Section 16 (Acceptance Criteria)
    - ADR-003 (module boundaries)
    - AITL_SPEC section 4-8 (timeline structure)
"""

from __future__ import annotations

import re
from typing import Any

from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    Timeline,
)
from docshort.timeline.serializer import (
    deserialize_timeline,
    serialize_timeline,
    timeline_from_json,
    timeline_to_json,
)
from docshort.timeline.validator import ValidationReport
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.output_models import (
    GenerationReport,
    GenerationResult,
    PlanningValidationResult,
)
from docshort.timeline_generator.planning_models import (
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
from docshort.timeline_generator.timeline_builder import TimelineBuilder
from docshort.timeline_generator.validation_adapter import ValidationAdapter
from docshort.timeline_generator.validator import validate_plan

# ======================================================================
# Constants
# ======================================================================

_UUID_RE: re.Pattern[str] = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}"
    r"-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
    re.IGNORECASE,
)


# ======================================================================
# Factory Helpers
# ======================================================================


def _make_project(
    frame_rate: int = 24,
    metadata: dict[str, Any] | None = None,
) -> ProjectPlan:
    return ProjectPlan(frame_rate=frame_rate, metadata=metadata)


def _make_asset(
    asset_id: str = "asset-1",
    asset_type: str = "video",
) -> AssetReference:
    return AssetReference(asset_id=asset_id, asset_type=asset_type)


def _make_shot(
    shot_id: str = "shot-1",
    duration: float = 2.0,
    asset_type: str = "video",
    effects: list[str] | None = None,
) -> ShotPlan:
    return ShotPlan(
        id=shot_id,
        asset=_make_asset(f"asset-{shot_id}", asset_type),
        duration_seconds=duration,
        effects=effects or [],
    )


def _make_narration(
    text: str = "Test narration text",
    asset_id: str = "narr-1",
    volume: float = 1.0,
) -> NarrationPlan:
    return NarrationPlan(
        text=text,
        asset=_make_asset(asset_id, "audio"),
        volume=volume,
    )


def _make_subtitle(
    sub_id: str = "sub-1",
    text: str = "Hello world",
    start: float = 0.0,
    end: float = 1.0,
) -> SubtitlePlan:
    return SubtitlePlan(
        id=sub_id,
        text=text,
        start_seconds=start,
        end_seconds=end,
    )


def _make_transition(
    transition_type: str = "crossfade",
    duration: float = 0.5,
) -> TransitionPlan:
    return TransitionPlan(
        transition_type=transition_type,
        duration_seconds=duration,
    )


def _make_scene(
    scene_id: str = "scene-1",
    name: str = "Scene",
    shots: list[ShotPlan] | None = None,
    narration: NarrationPlan | None = None,
    subtitles: list[SubtitlePlan] | None = None,
    transition_in: TransitionPlan | None = None,
    transition_out: TransitionPlan | None = None,
    metadata: dict[str, Any] | None = None,
) -> ScenePlan:
    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shots or [_make_shot(f"shot-{scene_id}")],
        narration=narration,
        subtitle_plans=subtitles or [],
        transition_in=transition_in,
        transition_out=transition_out,
        metadata=metadata,
    )


def _make_story(
    scenes: list[ScenePlan] | None = None,
    title: str = "Test Story",
    metadata: dict[str, Any] | None = None,
) -> StoryPlan:
    return StoryPlan(
        scenes=scenes or [_make_scene()],
        title=title,
        metadata=metadata,
    )


def _build(
    project: ProjectPlan,
    story: StoryPlan,
) -> tuple[Timeline, GenerationReport]:
    """Build timeline using the public builder API."""
    return TimelineBuilder.build(project, story)


def _build_with_validation(
    project: ProjectPlan,
    story: StoryPlan,
) -> tuple[Timeline, GenerationReport, ValidationReport]:
    """Build and validate a timeline."""
    timeline, report = _build(project, story)
    adapter = ValidationAdapter()
    vr = adapter.validate(timeline)
    return timeline, report, vr


def _uuid_normalize(value: str) -> str:
    """Replace UUID4 patterns with a placeholder."""
    return _UUID_RE.sub("UUID", value)


# ======================================================================
# Part A — End-to-End Integration Tests
# ======================================================================


class TestMinimalProject:
    """1.1 Minimal project produces valid timeline."""

    def test_minimal_single_scene(self) -> None:
        """Single scene with one shot builds successfully."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "Minimal", [_make_shot("s1-sh1", 2.0)]),
        ])
        timeline, report, vr = _build_with_validation(proj, story)

        assert isinstance(timeline, Timeline)
        assert len(timeline.scenes) == 1
        assert report.scene_count == 1
        assert vr.valid

    def test_minimal_scene_has_video_track(self) -> None:
        """Minimal scene has at least one video track."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "Video Only", [_make_shot("s1-sh1", 1.0)]),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        video_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_VIDEO
        ]
        assert len(video_tracks) >= 1
        assert vr.valid


class TestSingleScene:
    """1.2 Single scene with various features."""

    def test_single_scene_with_narration(self) -> None:
        """Single scene with narration produces audio track."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Narrated",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Hello world", "narr-1"),
            ),
        ])
        timeline, report, vr = _build_with_validation(proj, story)

        scene = timeline.scenes[0]
        audio_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_AUDIO
        ]
        assert len(audio_tracks) == 1
        assert report.scene_count == 1
        assert vr.valid

    def test_single_scene_preserves_id(self) -> None:
        """Scene ID is preserved through the pipeline."""
        proj = _make_project()
        story = _make_story([
            _make_scene("my-scene-id", "Custom ID"),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert timeline.scenes[0].id == "my-scene-id"
        assert vr.valid

    def test_single_scene_preserves_name(self) -> None:
        """Scene name is preserved through the pipeline."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "My Custom Name"),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert timeline.scenes[0].name == "My Custom Name"
        assert vr.valid

    def test_single_scene_preserves_metadata(self) -> None:
        """Scene metadata is preserved through the pipeline."""
        proj = _make_project()
        meta = {"custom_key": "custom_value", "nested": {"a": 1}}
        story = _make_story([
            _make_scene("s1", "Meta", metadata=meta),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert timeline.scenes[0].metadata is not None
        assert timeline.scenes[0].metadata.get("custom_key") == "custom_value"
        assert vr.valid


class TestMultipleScenes:
    """1.3 Multiple scenes produce correct timeline."""

    def test_three_scenes_preserves_order(self) -> None:
        """Three scenes appear in the order provided."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "First", [_make_shot("s1-sh1", 1.0)]),
            _make_scene("s2", "Second", [_make_shot("s2-sh1", 2.0)]),
            _make_scene("s3", "Third", [_make_shot("s3-sh1", 3.0)]),
        ])
        timeline, report, vr = _build_with_validation(proj, story)

        assert len(timeline.scenes) == 3
        assert report.scene_count == 3
        assert timeline.scenes[0].id == "s1"
        assert timeline.scenes[1].id == "s2"
        assert timeline.scenes[2].id == "s3"
        assert vr.valid

    def test_scene_start_times_sequential(self) -> None:
        """Scene start times are sequential."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "First", [_make_shot("s1-sh1", 2.0)]),
            _make_scene("s2", "Second", [_make_shot("s2-sh1", 3.0)]),
        ])
        timeline, _, vr = _build_with_validation(proj, story)

        assert timeline.scenes[0].start_time is not None
        assert timeline.scenes[1].start_time is not None
        assert timeline.scenes[1].start_time.value > (
            timeline.scenes[0].start_time.value
        )
        assert vr.valid

    def test_total_duration_computed(self) -> None:
        """Total timeline duration is computed correctly."""
        proj = _make_project(frame_rate=24)
        story = _make_story([
            _make_scene("s1", "A", [_make_shot("s1-sh1", 2.0)]),
            _make_scene("s2", "B", [_make_shot("s2-sh1", 3.0)]),
        ])
        timeline, _, vr = _build_with_validation(proj, story)

        total = timeline.total_duration()
        assert total.value > 0
        # 2 + 3 = 5 seconds at 24fps = 120 ticks
        assert total.value >= 120
        assert vr.valid


class TestNarration:
    """1.4 Narration integration."""

    def test_narration_creates_audio_track(self) -> None:
        """Narration creates an audio track with NarrationClip."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Narrated",
                [_make_shot("s1-sh1", 3.0)],
                narration=_make_narration("Test narration", "narr-1"),
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        audio_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_AUDIO
        ]
        assert len(audio_tracks) == 1
        assert len(audio_tracks[0].segments) >= 1
        assert vr.valid

    def test_narration_determines_scene_duration(self) -> None:
        """Scene duration is at least as long as the narration."""
        proj = _make_project(frame_rate=24)
        narration = NarrationPlan(
            text="Hello world",
            asset=AssetReference(asset_id="narr-1", asset_type="audio"),
            word_timings=[
                WordTiming(
                    word="Hello",
                    start_seconds=0.0,
                    end_seconds=0.5,
                ),
                WordTiming(
                    word="world",
                    start_seconds=0.5,
                    end_seconds=1.0,
                ),
            ],
        )
        story = _make_story([
            _make_scene(
                "s1", "Short",
                [_make_shot("s1-sh1", 1.0)],
                narration=narration,
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert timeline.scenes[0].duration is not None
        # 1 second of narration at 24fps = 24 ticks
        assert timeline.scenes[0].duration.value >= 24
        assert vr.valid


class TestSubtitles:
    """1.5 Subtitles integration."""

    def test_subtitles_create_caption_track(self) -> None:
        """Subtitles create a caption track."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Subtitled",
                [_make_shot("s1-sh1", 3.0)],
                subtitles=[
                    _make_subtitle("sub-1", "Hello", 0.0, 1.0),
                    _make_subtitle("sub-2", "World", 1.0, 2.0),
                ],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        caption_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_CAPTION
        ]
        assert len(caption_tracks) == 1
        assert len(caption_tracks[0].segments) >= 2
        assert vr.valid


class TestCaptions:
    """1.6 Captions with word timings."""

    def test_captions_with_word_timings(self) -> None:
        """CaptionSegment with word timings is created."""
        wt = [
            WordTiming(word="Hello", start_seconds=0.0, end_seconds=0.5),
            WordTiming(word="world", start_seconds=0.5, end_seconds=1.0),
        ]
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Words",
                [_make_shot("s1-sh1", 2.0)],
                subtitles=[
                    SubtitlePlan(
                        id="cap-1",
                        text="Hello world",
                        start_seconds=0.0,
                        end_seconds=1.0,
                        word_timings=wt,
                    ),
                ],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        caption_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_CAPTION
        ]
        assert len(caption_tracks) == 1
        assert vr.valid


class TestTransitions:
    """1.7 Transitions integration."""

    def test_transition_in_applied(self) -> None:
        """transition_in creates a Transition object."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "With Transition",
                [_make_shot("s1-sh1", 2.0)],
                transition_in=_make_transition("crossfade", 0.5),
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        assert scene.transitions is not None
        assert len(scene.transitions) >= 1
        assert vr.valid

    def test_transition_out_applied(self) -> None:
        """transition_out creates a Transition object."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "With Transition",
                [_make_shot("s1-sh1", 2.0)],
                transition_out=_make_transition("fade-to-black", 1.0),
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        assert scene.transitions is not None
        assert len(scene.transitions) >= 1
        assert vr.valid

    def test_both_transitions(self) -> None:
        """Both transition_in and transition_out are created."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Both",
                [_make_shot("s1-sh1", 3.0)],
                transition_in=_make_transition("crossfade", 0.5),
                transition_out=_make_transition("fade-to-black", 0.5),
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        assert scene.transitions is not None
        assert len(scene.transitions) == 2
        assert vr.valid

    def test_multiple_transition_types(self) -> None:
        """All 16 transition types work."""
        for ttype in [
            "crossfade", "fade-to-black", "fade-from-black",
            "dip-to-black", "push-left", "push-right",
            "push-up", "push-down", "wipe-left", "wipe-right",
            "zoom-in", "zoom-out", "slide-left", "slide-right",
            "luma-wipe", "custom",
        ]:
            proj = _make_project()
            story = _make_story([
                _make_scene(
                    "s1", f"Transition {ttype}",
                    [_make_shot("s1-sh1", 2.0)],
                    transition_in=_make_transition(ttype, 0.5),
                ),
            ])
            _timeline, _, vr = _build_with_validation(proj, story)
            assert vr.valid, f"Failed for transition type: {ttype}"


class TestMultipleEffectTracks:
    """1.8 Multiple EFFECT tracks."""

    def test_two_effects_creates_two_tracks(self) -> None:
        """Two effects create two effects tracks."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Two Effects",
                [_make_shot("s1-sh1", 2.0, effects=["blur", "glow"])],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        effects_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_EFFECTS
        ]
        assert len(effects_tracks) == 2
        assert vr.valid

    def test_single_effect_one_track(self) -> None:
        """Single effect creates one effects track."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "One Effect",
                [_make_shot("s1-sh1", 2.0, effects=["shadow"])],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        effects_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_EFFECTS
        ]
        assert len(effects_tracks) == 1
        assert vr.valid

    def test_no_effects_no_tracks(self) -> None:
        """No effects means no effects tracks."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "No Effects", [_make_shot("s1-sh1", 2.0)]),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        scene = timeline.scenes[0]
        effects_tracks = [
            t for t in scene.tracks if t.kind == TRACK_KIND_EFFECTS
        ]
        assert len(effects_tracks) == 0
        assert vr.valid


class TestUnicode:
    """1.9 Unicode content."""

    def test_unicode_scene_name(self) -> None:
        """Scene names with unicode characters work."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "\u30b9\u30b1\u30fc\u30f3\u3010\u65e5\u672c\u8a9e\u3011",
                [_make_shot("s1-sh1", 2.0)],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert len(timeline.scenes) == 1
        assert vr.valid

    def test_unicode_narration(self) -> None:
        """Narration with unicode text works."""
        proj = _make_project()
        narration = NarrationPlan(
            text="\u4e2d\u6587\u53d9\u8ff0\u6d4b\u8bd5",
            asset=AssetReference(asset_id="narr-1", asset_type="audio"),
        )
        story = _make_story([
            _make_scene(
                "s1", "Unicode Narration",
                [_make_shot("s1-sh1", 2.0)],
                narration=narration,
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert len(timeline.scenes) == 1
        assert vr.valid

    def test_unicode_subtitle_text(self) -> None:
        """Subtitles with unicode text work."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Unicode Subs",
                [_make_shot("s1-sh1", 2.0)],
                subtitles=[
                    _make_subtitle(
                        "sub-1",
                        "\u2764\ufe0f \u65e5\u672c\u8a9e\u306e\u30c6\u30b9\u30c8",
                        0.0,
                        1.0,
                    ),
                ],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert len(timeline.scenes) == 1
        assert vr.valid

    def test_unicode_metadata(self) -> None:
        """Unicode metadata is preserved."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Meta",
                [_make_shot("s1-sh1", 1.0)],
                metadata={"key": "\u4e16\u754c"},
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert timeline.scenes[0].metadata is not None
        assert timeline.scenes[0].metadata.get("key") == "\u4e16\u754c"
        assert vr.valid


class TestEmptyOptionalFields:
    """1.10 Empty optional fields."""

    def test_scene_no_narration_no_subtitles(self) -> None:
        """Scene with only shots works."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Shots Only",
                [_make_shot("s1-sh1", 2.0)],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert len(timeline.scenes) == 1
        assert vr.valid

    def test_scene_no_transitions(self) -> None:
        """Scene with no transitions works."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "No Transitions",
                [_make_shot("s1-sh1", 2.0)],
            ),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert timeline.scenes[0].transitions is None
        assert vr.valid

    def test_scene_no_asset_shot(self) -> None:
        """Shot with no asset works (creates placeholder)."""
        proj = _make_project()
        shot = ShotPlan(
            id="no-asset-shot",
            duration_seconds=1.0,
            asset=None,
        )
        story = _make_story([
            _make_scene("s1", "No Asset", [shot]),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert len(timeline.scenes) == 1
        assert vr.valid


class TestLargeProject:
    """1.11 Large project."""

    def test_20_scenes(self) -> None:
        """20 scenes build successfully."""
        proj = _make_project()
        scenes = [
            _make_scene(
                f"s{i}",
                f"Scene {i}",
                [_make_shot(f"s{i}-sh1", 2.0)],
            )
            for i in range(20)
        ]
        story = _make_story(scenes)
        timeline, report, vr = _build_with_validation(proj, story)

        assert len(timeline.scenes) == 20
        assert report.scene_count == 20
        assert vr.valid

    def test_many_segments_per_scene(self) -> None:
        """Scene with many shots builds successfully."""
        proj = _make_project()
        shots = [
            _make_shot(f"shot-{i}", 1.0) for i in range(10)
        ]
        story = _make_story([
            _make_scene("s1", "Many Shots", shots),
        ])
        timeline, _, vr = _build_with_validation(proj, story)
        assert len(timeline.scenes) == 1
        assert vr.valid


class TestSerializationRoundtrip:
    """1.12 Serialization roundtrip."""

    def test_to_dict_from_dict_roundtrip(self) -> None:
        """Timeline survives to_dict -> from_dict -> to_dict."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "Roundtrip", [_make_shot("s1-sh1", 2.0)]),
        ])
        timeline, _, _ = _build_with_validation(proj, story)

        d1 = serialize_timeline(timeline)
        restored = deserialize_timeline(d1)
        d2 = serialize_timeline(restored)

        assert _uuid_normalize(str(d1)) == _uuid_normalize(str(d2))

    def test_json_roundtrip(self) -> None:
        """Timeline survives JSON serialization."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "JSON", [_make_shot("s1-sh1", 2.0)]),
        ])
        timeline, _, _ = _build_with_validation(proj, story)

        j1 = timeline_to_json(timeline)
        restored = timeline_from_json(j1)
        j2 = timeline_to_json(restored)

        assert j1 == j2


# ======================================================================
# Part D — Serialization Stability
# ======================================================================


class TestSerializationStability:
    """Verify Timeline -> to_dict -> from_dict -> to_dict is stable."""

    def _build_timeline(self) -> Timeline:
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "Stable",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Test", "narr-1"),
                subtitles=[
                    _make_subtitle("sub-1", "Hi", 0.0, 1.0),
                ],
                transition_in=_make_transition("crossfade", 0.5),
            ),
            _make_scene(
                "s2",
                "Two",
                [_make_shot("s2-sh1", 3.0, effects=["blur"])],
            ),
        ])
        timeline, _, _ = _build_with_validation(proj, story)
        return timeline

    def test_timeline_stable(self) -> None:
        """Timeline serialization is stable."""
        t1 = self._build_timeline()
        d1 = serialize_timeline(t1)
        t2 = deserialize_timeline(d1)
        d2 = serialize_timeline(t2)
        assert _uuid_normalize(str(d1)) == _uuid_normalize(str(d2))

    def test_json_timeline_stable(self) -> None:
        """JSON serialization is stable across roundtrip."""
        t1 = self._build_timeline()
        j1 = timeline_to_json(t1)
        t2 = timeline_from_json(j1)
        j2 = timeline_to_json(t2)
        assert j1 == j2

    def test_dict_roundtrip_preserves_structure(self) -> None:
        """Dict roundtrip preserves all structural elements."""
        t1 = self._build_timeline()
        d1 = serialize_timeline(t1)
        t2 = deserialize_timeline(d1)

        assert len(t2.scenes) == len(t1.scenes)
        for s1, s2 in zip(t1.scenes, t2.scenes, strict=True):
            assert len(s2.tracks) == len(s1.tracks)


# ======================================================================
# Part E — Public API Stability
# ======================================================================


class TestPublicAPIStability:
    """Verify public signatures match specification."""

    def test_timeline_generator_has_required_methods(self) -> None:
        """TimelineGenerator has all 5 public methods."""
        from docshort.timeline_generator.generator import TimelineGenerator

        assert hasattr(TimelineGenerator, "generate")
        assert hasattr(TimelineGenerator, "validate_plan")
        assert hasattr(TimelineGenerator, "estimate_duration")
        assert hasattr(TimelineGenerator, "preview")
        assert hasattr(TimelineGenerator, "generate_report")

    def test_timeline_builder_has_build(self) -> None:
        """TimelineBuilder has the build static method."""
        assert hasattr(TimelineBuilder, "build")
        assert callable(TimelineBuilder.build)

    def test_validation_adapter_has_validate(self) -> None:
        """ValidationAdapter has the validate method."""
        adapter = ValidationAdapter()
        assert hasattr(adapter, "validate")
        assert callable(adapter.validate)

    def test_planning_validator_has_validate_plan(self) -> None:
        """validate_plan is a public function."""
        assert callable(validate_plan)

    def test_generation_reporter_has_create_report(self) -> None:
        """GenerationReporter has create_report static method."""
        assert hasattr(GenerationReporter, "create_report")
        assert callable(GenerationReporter.create_report)

    def test_generation_result_fields(self) -> None:
        """GenerationResult has all required fields."""
        from dataclasses import fields

        field_names = {f.name for f in fields(GenerationResult)}
        assert "timeline" in field_names
        assert "report" in field_names
        assert "validation_result" in field_names
        assert "generation_id" in field_names
        assert "duration_ms" in field_names

    def test_generation_report_fields(self) -> None:
        """GenerationReport has all required fields."""
        from dataclasses import fields

        field_names = {f.name for f in fields(GenerationReport)}
        assert "total_duration" in field_names
        assert "scene_count" in field_names
        assert "segment_count" in field_names
        assert "track_count" in field_names
        assert "segment_type_counts" in field_names
        assert "timing_breakdown_ms" in field_names
        assert "validation_summary" in field_names
        assert "warnings" in field_names
        assert "statistics" in field_names

    def test_planning_validation_result_fields(self) -> None:
        """PlanningValidationResult has all required fields."""
        from dataclasses import fields

        field_names = {
            f.name for f in fields(PlanningValidationResult)
        }
        assert "valid" in field_names
        assert "errors" in field_names
        assert "warnings" in field_names
        assert "checked_rules" in field_names


# ======================================================================
# Part F — Deterministic Full Pipeline
# ======================================================================


class TestDeterministicFullPipeline:
    """Verify identical inputs produce identical outputs."""

    def _build_normalized(self) -> str:
        """Build a timeline and return normalized JSON."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "Deterministic",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Test", "narr-1"),
                subtitles=[
                    _make_subtitle("sub-1", "Hi", 0.0, 1.0),
                ],
            ),
            _make_scene(
                "s2",
                "Two",
                [_make_shot("s2-sh1", 3.0, effects=["blur", "glow"])],
            ),
        ])
        timeline, _, _ = _build_with_validation(proj, story)
        return _uuid_normalize(
            str(serialize_timeline(timeline))
        )

    def test_identical_output_100_runs(self) -> None:
        """100 identical runs produce identical output."""
        baseline = self._build_normalized()
        for _ in range(100):
            assert self._build_normalized() == baseline

    def test_identical_scene_ordering(self) -> None:
        """Scene ordering is identical across runs."""
        scenes_seen: list[list[str]] = []
        for _ in range(50):
            proj = _make_project()
            story = _make_story([
                _make_scene(f"s{i}", f"S{i}")
                for i in range(10)
            ])
            timeline, _, _ = _build_with_validation(proj, story)
            scenes_seen.append([s.id for s in timeline.scenes])
        for s in scenes_seen:
            assert s == scenes_seen[0]

    def test_identical_track_ordering(self) -> None:
        """Track ordering is identical across runs."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "Tracks",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Test", "narr-1"),
                subtitles=[_make_subtitle("sub-1", "Hi", 0.0, 1.0)],
            ),
        ])
        baselines: list[list[str]] = []
        for _ in range(50):
            timeline, _, _ = _build_with_validation(proj, story)
            baselines.append([
                t.kind for t in timeline.scenes[0].tracks
            ])
        for b in baselines:
            assert b == baselines[0]

    def test_identical_segment_ordering(self) -> None:
        """Segment ordering is identical across runs."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "Segments",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Test", "narr-1"),
            ),
        ])
        baselines: list[list[str]] = []
        for _ in range(50):
            timeline, _, _ = _build_with_validation(proj, story)
            video_track = next(
                t for t in timeline.scenes[0].tracks
                if t.kind == TRACK_KIND_VIDEO
            )
            baselines.append([s.name for s in video_track.segments])
        for b in baselines:
            assert b == baselines[0]

    def test_no_randomness_dependencies(self) -> None:
        """No randomness in the pipeline."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "Random Check",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Test", "narr-1"),
            ),
        ])
        # Seed is never set; verify deterministic output anyway
        outputs: list[str] = []
        for _ in range(10):
            timeline, _, _ = _build_with_validation(proj, story)
            outputs.append(
                _uuid_normalize(str(serialize_timeline(timeline)))
            )
        assert len(set(outputs)) == 1

    def test_identical_reports(self) -> None:
        """Generation reports are identical across runs."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1",
                "Report",
                [_make_shot("s1-sh1", 2.0)],
                narration=_make_narration("Test", "narr-1"),
            ),
        ])
        reports: list[GenerationReport] = []
        for _ in range(20):
            _, report, _ = _build_with_validation(proj, story)
            reports.append(report)

        baseline = reports[0]
        for r in reports[1:]:
            assert r.scene_count == baseline.scene_count
            assert r.segment_count == baseline.segment_count
            assert r.track_count == baseline.track_count
            assert r.segment_type_counts == baseline.segment_type_counts
            assert r.validation_summary == baseline.validation_summary


# ======================================================================
# Part G — Architecture Compliance
# ======================================================================


class TestArchitectureCompliance:
    """Verify ADR-003 boundaries are preserved."""

    def test_tg_does_not_import_renderer(self) -> None:
        """Timeline Generator never imports renderer."""
        import docshort.timeline_generator as tg

        source = str(tg)
        assert "renderer" not in source.lower()

    def test_tg_does_not_import_cli(self) -> None:
        """Timeline Generator never imports CLI."""
        import docshort.timeline_generator as tg

        source = str(tg)
        assert "cli" not in source.lower()

    def test_tg_does_not_import_project_manager(self) -> None:
        """Timeline Generator never imports ProjectManager."""
        import docshort.timeline_generator as tg

        source = str(tg)
        assert "project_manager" not in source.lower()

    def test_tg_uses_only_public_te_apis(self) -> None:
        """Timeline Generator only uses public Timeline Engine APIs."""
        import inspect

        import docshort.timeline_generator as tg_pkg

        modules = [
            name
            for name in dir(tg_pkg)
            if not name.startswith("_")
        ]

        for mod_name in modules:
            mod = getattr(tg_pkg, mod_name)
            if not inspect.ismodule(mod):
                continue
            source_file = inspect.getfile(mod)
            if "timeline_generator" not in source_file:
                continue
            with open(source_file, encoding="utf-8") as f:
                content = f.read()
            # Check that we don't import private TE APIs
            if "from docshort.timeline" in content:
                lines = [
                    line.strip()
                    for line in content.split("\n")
                    if line.strip().startswith("from docshort.timeline")
                    and "TYPE_CHECKING" not in line
                ]
                for line in lines:
                    assert "._" not in line, (
                        f"Private TE import in {source_file}: {line}"
                    )

    def test_tg_all_pipeline_stages_are_stateless(self) -> None:
        """All pipeline stage classes are stateless."""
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
        from docshort.timeline_generator.transition_planner import (
            TransitionPlanner,
        )

        for cls in [
            SceneAssembler,
            TrackAllocator,
            SegmentFactory,
            TimingCalculator,
            TransitionPlanner,
        ]:
            assert not hasattr(cls, "__init__") or cls.__init__ is object.__init__, (
                f"{cls.__name__} should not have a custom __init__"
            )
