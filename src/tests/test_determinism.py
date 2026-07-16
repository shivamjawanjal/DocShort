"""Determinism Verification Suite — TASK-013B Milestone 12A.

Proves that the entire Timeline Generator is deterministic:
given identical inputs, every component always produces identical
logical output.

Determinism is a core architectural requirement.  The tests verify
the behaviour — not merely the absence of crashes.

Architecture:

    This test module does NOT modify production code.  It tests
    deterministic execution of every Timeline Generator component
    against the approved specification (TASK-013, TASK-013B, ADR-003).

Components tested:

    - PlanningValidator
    - SceneAssembler
    - TrackAllocator
    - SegmentFactory
    - TimingCalculator
    - TransitionPlanner
    - TimelineBuilder
    - TimelineGenerator
    - GenerationReporter
    - ValidationAdapter (delegation only)

Invariants verified:

    - Scene ordering is deterministic.
    - Track ordering is deterministic.
    - Segment ordering is deterministic.
    - Transition ordering is deterministic.
    - Frame timing is deterministic.
    - Scene duration is deterministic.
    - Timeline duration is deterministic.
    - Metadata is deterministic.
    - Serialization is deterministic.
    - Report values are deterministic.
    - Preview values are deterministic.
    - Validation results are deterministic.
    - Planning results are deterministic.
"""

from __future__ import annotations

import re
import uuid
from typing import Any
from unittest.mock import MagicMock

from docshort.timeline.models import (
    Scene,
    Timeline,
    generate_id,
)
from docshort.timeline.validator import ValidationReport
from docshort.timeline_generator.generation_reporter import (
    GenerationReporter,
)
from docshort.timeline_generator.output_models import (
    GenerationReport,
    ScenePreview,
    TimelinePreview,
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
from docshort.timeline_generator.scene_assembler import (
    SceneAssembler,
)
from docshort.timeline_generator.segment_factory import (
    SegmentFactory,
)
from docshort.timeline_generator.timeline_builder import (
    TimelineBuilder,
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
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)
from docshort.timeline_generator.validator import validate_plan

# ======================================================================
# Constants
# ======================================================================

REPEATS = 100
_UUID_RE: re.Pattern[str] = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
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


def _make_asset(asset_id: str = "asset-1", asset_type: str = "video") -> AssetReference:
    return AssetReference(asset_id=asset_id, asset_type=asset_type)


def _make_shot(
    shot_id: str = "shot-1",
    duration: float = 2.0,
    asset_type: str = "video",
    effects: list[str] | None = None,
    camera_motion: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> ShotPlan:
    return ShotPlan(
        id=shot_id,
        asset=_make_asset(f"asset-{shot_id}", asset_type),
        duration_seconds=duration,
        effects=effects or [],
        camera_motion_preset=camera_motion,
        metadata=metadata,
    )


def _make_narration(
    text: str = "Test narration",
    asset_id: str = "narr-1",
    word_timings: list[WordTiming] | None = None,
    volume: float = 1.0,
) -> NarrationPlan:
    return NarrationPlan(
        text=text,
        asset=_make_asset(asset_id, "audio"),
        word_timings=word_timings or [],
        volume=volume,
    )


def _make_word_timings(words: list[tuple[str, float, float]]) -> list[WordTiming]:
    return [WordTiming(word=w, start_seconds=s, end_seconds=e) for w, s, e in words]


def _make_subtitle(
    sub_id: str = "sub-1",
    text: str = "Subtitle text",
    start: float = 0.0,
    end: float = 1.0,
    word_timings: list[WordTiming] | None = None,
) -> SubtitlePlan:
    return SubtitlePlan(
        id=sub_id,
        text=text,
        start_seconds=start,
        end_seconds=end,
        word_timings=word_timings or [],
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
    timing_target: float | None = None,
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
        timing_target_seconds=timing_target,
        metadata=metadata,
    )


def _make_story(
    scenes: list[ScenePlan] | None = None,
    title: str = "Test Story",
) -> StoryPlan:
    return StoryPlan(scenes=scenes or [_make_scene()], title=title)


def _make_mock_am(asset_ids: set[str] | None = None) -> MagicMock:
    """Create a mock AssetManager with READY assets."""
    manager = MagicMock()
    registry = MagicMock()
    manager.registry = registry
    ids = asset_ids or set()

    def _get(aid: str) -> MagicMock | None:
        if aid in ids:
            a = MagicMock()
            a.status = "READY"
            return a
        return None

    registry.get = _get
    return manager


def _make_mock_config() -> MagicMock:
    return MagicMock()


def _collect_asset_ids(story: StoryPlan) -> set[str]:
    """Collect all asset IDs from a StoryPlan."""
    ids: set[str] = set()
    for scene in story.scenes:
        for shot in scene.shot_plans:
            if shot.asset is not None:
                ids.add(shot.asset.asset_id)
        if scene.narration is not None:
            ids.add(scene.narration.asset.asset_id)
    return ids


# ======================================================================
# Normalization Helpers
# ======================================================================


def _normalize_dict(d: dict[str, Any]) -> dict[str, Any]:
    """Recursively normalize a dictionary for deterministic comparison.

    - Replaces UUID4 strings with ``"__ID__"``.
    - Recursively normalizes nested dicts and lists.
    """
    out: dict[str, Any] = {}
    for k in sorted(d.keys()):
        val = d[k]
        if isinstance(val, str) and _UUID_RE.fullmatch(val):
            out[k] = "__ID__"
        elif isinstance(val, dict):
            out[k] = _normalize_dict(val)
        elif isinstance(val, list):
            out[k] = _normalize_list(val)
        else:
            out[k] = val
    return out


def _normalize_list(lst: list[Any]) -> list[Any]:
    """Recursively normalize a list for deterministic comparison."""
    return [_normalize_value(v) for v in lst]


def _normalize_value(val: Any) -> Any:
    """Normalize a single value for deterministic comparison."""
    if isinstance(val, str) and _UUID_RE.fullmatch(val):
        return "__ID__"
    if isinstance(val, dict):
        return _normalize_dict(val)
    if isinstance(val, list):
        return _normalize_list(val)
    return val


# ======================================================================
# Deterministic Signature Extraction
# ======================================================================


def _scene_signature(scene: Scene) -> dict[str, Any]:
    """Extract a deterministic signature from a Timeline Scene."""
    tracks: list[dict[str, Any]] = []
    for track in scene.tracks:
        segs: list[dict[str, Any]] = []
        for seg in track.segments:
            tr = seg.timeline_range
            seg_sig: dict[str, Any] = {
                "type": type(seg).__name__,
                "name": seg.name,
                "start": tr.start_time.value if tr else None,
                "duration": tr.duration.value if tr else None,
                "rate": tr.start_time.rate if tr else None,
            }
            segs.append(seg_sig)
        tracks.append({"kind": track.kind, "segments": segs})

    dur = scene.duration
    return {
        "id": scene.id,
        "name": scene.name,
        "duration_value": dur.value if dur else None,
        "duration_rate": dur.rate if dur else None,
        "track_count": len(scene.tracks),
        "tracks": tracks,
    }


def _timeline_signature(tl: Timeline) -> dict[str, Any]:
    """Extract a deterministic signature from a Timeline."""
    return {
        "scene_count": len(tl.scenes),
        "scenes": [_scene_signature(s) for s in tl.scenes],
    }


def _validation_signature(report: ValidationReport) -> dict[str, Any]:
    """Extract a deterministic signature from a ValidationReport."""
    return {
        "valid": report.valid,
        "error_count": len(report.errors),
        "warning_count": len(report.warnings),
    }


def _report_signature(report: GenerationReport) -> dict[str, Any]:
    """Extract a deterministic signature from a GenerationReport."""
    dur = report.total_duration
    return {
        "duration_value": dur.value,
        "duration_rate": dur.rate,
        "scene_count": report.scene_count,
        "segment_count": report.segment_count,
        "track_count": report.track_count,
        "validation_summary": report.validation_summary,
        "segment_type_counts": dict(
            sorted(report.segment_type_counts.items()),
        ),
        "statistics": dict(sorted(report.statistics.items())),
    }


def _preview_signature(preview: TimelinePreview) -> dict[str, Any]:
    """Extract a deterministic signature from a TimelinePreview."""
    dur = preview.total_duration
    scenes: list[dict[str, Any]] = []
    for sp in preview.scenes:
        sd = sp.estimated_duration
        scenes.append({
            "scene_id": sp.scene_id,
            "duration_value": sd.value,
            "duration_rate": sd.rate,
            "shot_count": sp.shot_count,
            "segment_count": sp.estimated_segment_count,
            "has_narration": sp.has_narration,
            "has_subtitles": sp.has_subtitles,
            "has_transition": sp.has_transition,
        })
    return {
        "duration_value": dur.value,
        "duration_rate": dur.rate,
        "scene_count": preview.scene_count,
        "segment_count": preview.estimated_segment_count,
        "validation_status": preview.validation_status,
        "scenes": scenes,
    }


# ======================================================================
# Scenario Builders
# ======================================================================


def _scenario_single_scene() -> tuple[ProjectPlan, StoryPlan]:
    """1. Single scene, single shot."""
    proj = _make_project()
    story = _make_story([
        _make_scene("s1", "Opening", [_make_shot("s1-sh1", 3.0)]),
    ])
    return proj, story


def _scenario_multiple_scenes() -> tuple[ProjectPlan, StoryPlan]:
    """2. Multiple scenes."""
    proj = _make_project()
    story = _make_story([
        _make_scene("s1", "Intro", [_make_shot("s1-sh1", 2.0)]),
        _make_scene("s2", "Body", [_make_shot("s2-sh1", 3.0)]),
        _make_scene("s3", "Outro", [_make_shot("s3-sh1", 1.5)]),
    ])
    return proj, story


def _scenario_large_project() -> tuple[ProjectPlan, StoryPlan]:
    """3. Large project — 20 scenes, 3 shots each."""
    scenes = []
    for i in range(20):
        shots = [_make_shot(f"s{i}-sh{j}", 1.0) for j in range(3)]
        scenes.append(_make_scene(f"s{i}", f"Scene {i}", shots))
    return _make_project(), _make_story(scenes)


def _scenario_mixed_media() -> tuple[ProjectPlan, StoryPlan]:
    """4. Mixed media — video, image, narration."""
    proj = _make_project()
    story = _make_story([
        _make_scene("s1", "Mixed", [
            _make_shot("s1-sh1", 2.0, "video"),
            _make_shot("s1-sh2", 3.0, "image"),
            _make_shot("s1-sh3", 1.5, "video"),
        ], narration=_make_narration("Mixed media narration")),
    ])
    return proj, story


def _scenario_transitions() -> tuple[ProjectPlan, StoryPlan]:
    """5. Transitions between scenes."""
    proj = _make_project()
    story = _make_story([
        _make_scene(
            "s1", "Scene 1",
            [_make_shot("s1-sh1", 2.0)],
            transition_out=_make_transition("crossfade", 0.5),
        ),
        _make_scene(
            "s2", "Scene 2",
            [_make_shot("s2-sh1", 3.0)],
            transition_in=_make_transition("fade-to-black", 0.3),
            transition_out=_make_transition("push-left", 0.5),
        ),
        _make_scene(
            "s3", "Scene 3",
            [_make_shot("s3-sh1", 2.0)],
            transition_in=_make_transition("wipe-left", 0.4),
        ),
    ])
    return proj, story


def _scenario_narration() -> tuple[ProjectPlan, StoryPlan]:
    """6. Narration with word timings."""
    proj = _make_project()
    word_timings = _make_word_timings([
        ("Hello", 0.0, 0.5),
        ("world", 0.5, 1.0),
        ("this", 1.0, 1.3),
        ("is", 1.3, 1.5),
        ("narration", 1.5, 2.2),
    ])
    story = _make_story([
        _make_scene(
            "s1", "Narrated",
            [_make_shot("s1-sh1", 3.0)],
            narration=_make_narration(
                "Hello world this is narration",
                "narr-1",
                word_timings,
            ),
        ),
    ])
    return proj, story


def _scenario_subtitles() -> tuple[ProjectPlan, StoryPlan]:
    """7. Subtitles with word timings."""
    proj = _make_project()
    word_timings = _make_word_timings([
        ("First", 0.0, 0.5),
        ("line", 0.5, 1.0),
    ])
    story = _make_story([
        _make_scene(
            "s1", "Subtitled",
            [_make_shot("s1-sh1", 3.0)],
            subtitles=[
                _make_subtitle("sub-1", "First line", 0.0, 1.0, word_timings),
                _make_subtitle("sub-2", "Second line", 1.5, 2.5),
            ],
        ),
    ])
    return proj, story


def _scenario_effects() -> tuple[ProjectPlan, StoryPlan]:
    """8. Effects on shots — multiple effects per shot."""
    proj = _make_project()
    story = _make_story([
        _make_scene(
            "s1", "Effects",
            [
                _make_shot("s1-sh1", 2.0, effects=["drop-shadow", "blur"]),
                _make_shot("s1-sh2", 3.0, camera_motion="ken-burns-slow-in"),
            ],
        ),
    ])
    return proj, story


def _scenario_music() -> tuple[ProjectPlan, StoryPlan]:
    """9. Music asset (audio track via narration with different asset)."""
    proj = _make_project()
    story = _make_story([
        _make_scene(
            "s1", "Music",
            [_make_shot("s1-sh1", 3.0)],
            narration=_make_narration("Background music scene", "music-1"),
        ),
    ])
    return proj, story


def _scenario_sfx() -> tuple[ProjectPlan, StoryPlan]:
    """10. SFX (effects track via shot effects) — multiple effects."""
    proj = _make_project()
    story = _make_story([
        _make_scene(
            "s1", "SFX",
            [_make_shot(
                "s1-sh1", 2.0,
                effects=["explosion", "whoosh"],
            )],
        ),
    ])
    return proj, story


def _scenario_unicode() -> tuple[ProjectPlan, StoryPlan]:
    """11. Unicode in titles and metadata."""
    proj = _make_project(metadata={"label": "\u00e9l\u00e8ve"})
    story = _make_story([
        _make_scene(
            "s\u00e9ance-1",
            "Sc\u00e8ne \u00e9pique",
            [_make_shot("shot-1", 2.0)],
        ),
    ], title="\u6587\u5b57\u5217")
    return proj, story


def _scenario_frame_rates() -> list[tuple[ProjectPlan, StoryPlan]]:
    """12. Different frame rates."""
    scenes = [
        _make_scene("s1", "FR Test", [_make_shot("s1-sh1", 2.0)]),
    ]
    return [
        (_make_project(frame_rate=fps), _make_story(scenes))
        for fps in [24, 25, 30, 48, 50, 60]
    ]


def _scenario_empty_optionals() -> tuple[ProjectPlan, StoryPlan]:
    """13. Empty optional sections (no narration, no subs, no transitions)."""
    proj = _make_project()
    story = _make_story([
        _make_scene(
            "s1", "Bare",
            [_make_shot("s1-sh1", 2.0)],
            narration=None,
            subtitles=[],
            transition_in=None,
            transition_out=None,
        ),
    ])
    return proj, story


def _scenario_metadata() -> tuple[ProjectPlan, StoryPlan]:
    """15. Complex nested metadata."""
    proj = _make_project(metadata={
        "project": {"tier": "premium", "tags": ["doc", "film"]},
    })
    story = _make_story([
        _make_scene(
            "s1", "Metadata",
            [_make_shot(
                "s1-sh1", 2.0,
                metadata={"depth": 1, "nested": {"key": "value"}},
            )],
            metadata={"scene_meta": [1, 2, 3]},
        ),
    ])
    return proj, story


# ======================================================================
# Test Class: PlanningValidator Determinism
# ======================================================================


class TestPlanningValidatorDeterminism:
    """Prove validate_plan() is deterministic."""

    def _validate(self, proj: ProjectPlan, story: StoryPlan) -> dict[str, Any]:
        result = validate_plan(proj, story)
        return {
            "valid": result.valid,
            "error_count": len(result.errors),
            "warning_count": len(result.warnings),
            "error_rules": sorted([e.rule for e in result.errors]),
            "warning_rules": sorted([w.rule for w in result.warnings]),
            "checked_rules": sorted(result.checked_rules),
        }

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical validation."""
        proj, story = _scenario_single_scene()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical validation."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_large_project_repeated(self) -> None:
        """3. Large project — 100 runs, identical validation."""
        proj, story = _scenario_large_project()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_mixed_media_repeated(self) -> None:
        """4. Mixed media — 100 runs, identical validation."""
        proj, story = _scenario_mixed_media()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical validation."""
        proj, story = _scenario_unicode()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_empty_optionals_repeated(self) -> None:
        """13. Empty optionals — 100 runs, identical validation."""
        proj, story = _scenario_empty_optionals()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_metadata_repeated(self) -> None:
        """15. Complex metadata — 100 runs, identical validation."""
        proj, story = _scenario_metadata()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_frame_rate_sensitivity(self) -> None:
        """12. Different frame rates — each produces stable results."""
        for proj, story in _scenario_frame_rates():
            baseline = self._validate(proj, story)
            for _ in range(10):
                assert self._validate(proj, story) == baseline


# ======================================================================
# Test Class: SceneAssembler Determinism
# ======================================================================


class TestSceneAssemblerDeterminism:
    """Prove SceneAssembler.assemble() is deterministic."""

    def _assemble(self, scene_plan: ScenePlan) -> dict[str, Any]:
        scene = SceneAssembler.assemble(scene_plan)
        return {
            "id": scene.id,
            "name": scene.name,
            "track_count": len(scene.tracks),
        }

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical assembly."""
        plan = _make_scene("s1", "Test")
        baseline = self._assemble(plan)
        for _ in range(REPEATS - 1):
            assert self._assemble(plan) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical assembly per scene."""
        plans = [
            _make_scene(f"s{i}", f"Scene {i}")
            for i in range(5)
        ]
        baselines = [self._assemble(p) for p in plans]
        for _ in range(REPEATS - 1):
            for plan, baseline in zip(plans, baselines, strict=True):
                assert self._assemble(plan) == baseline

    def test_preserves_scene_id(self) -> None:
        """SceneAssembler preserves ScenePlan.id."""
        plan = _make_scene("custom-id", "Custom")
        result = self._assemble(plan)
        assert result["id"] == "custom-id"

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical assembly."""
        plan = _make_scene("s\u00e9-1", "Sc\u00e8ne \u00e9pique")
        baseline = self._assemble(plan)
        for _ in range(REPEATS - 1):
            assert self._assemble(plan) == baseline


# ======================================================================
# Test Class: TrackAllocator Determinism
# ======================================================================


class TestTrackAllocatorDeterminism:
    """Prove TrackAllocator.allocate() is deterministic."""

    def _allocate(self, scene_plan: ScenePlan) -> dict[str, Any]:
        scene = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(scene, scene_plan)
        return {
            "track_count": len(allocated.tracks),
            "track_kinds": [t.kind for t in allocated.tracks],
            "track_names": [t.name for t in allocated.tracks],
        }

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical allocation."""
        plan = _make_scene("s1", "Test")
        baseline = self._allocate(plan)
        for _ in range(REPEATS - 1):
            assert self._allocate(plan) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical allocation."""
        plans = [_make_scene(f"s{i}") for i in range(5)]
        baselines = [self._allocate(p) for p in plans]
        for _ in range(REPEATS - 1):
            for plan, baseline in zip(plans, baselines, strict=True):
                assert self._allocate(plan) == baseline

    def test_track_ordering_deterministic(self) -> None:
        """Track kinds appear in canonical order: video, audio, caption, effects."""
        plan = _make_scene(
            "s1", "All tracks",
            [_make_shot("s1-sh1", 2.0, effects=["blur"])],
            narration=_make_narration("Narration"),
            subtitles=[_make_subtitle()],
        )
        baseline = self._allocate(plan)
        assert baseline["track_kinds"] == ["video", "audio", "caption", "effects"]

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical allocation with effects track."""
        plan = _make_scene(
            "s1", "Effects",
            [_make_shot("s1-sh1", 2.0, effects=["drop-shadow"])],
        )
        baseline = self._allocate(plan)
        for _ in range(REPEATS - 1):
            assert self._allocate(plan) == baseline


# ======================================================================
# Test Class: SegmentFactory Determinism
# ======================================================================


class TestSegmentFactoryDeterminism:
    """Prove SegmentFactory.populate() is deterministic."""

    def _populate(self, scene_plan: ScenePlan) -> dict[str, Any]:
        scene = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(scene, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        tracks: list[dict[str, Any]] = []
        for track in populated.tracks:
            segs = [
                {"type": type(s).__name__, "name": s.name}
                for s in track.segments
            ]
            tracks.append({"kind": track.kind, "segments": segs})
        return {"track_count": len(populated.tracks), "tracks": tracks}

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical population."""
        plan = _make_scene("s1", "Test")
        baseline = self._populate(plan)
        for _ in range(REPEATS - 1):
            assert self._populate(plan) == baseline

    def test_mixed_media_repeated(self) -> None:
        """4. Mixed media — 100 runs, identical population."""
        plan = _make_scene(
            "s1", "Mixed",
            [
                _make_shot("s1-sh1", 2.0, "video"),
                _make_shot("s1-sh2", 3.0, "image"),
            ],
            narration=_make_narration("Narration"),
            subtitles=[_make_subtitle()],
        )
        baseline = self._populate(plan)
        for _ in range(REPEATS - 1):
            assert self._populate(plan) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical segment creation."""
        wt = _make_word_timings([("Hi", 0.0, 0.5), ("there", 0.5, 1.0)])
        plan = _make_scene(
            "s1", "Narrated",
            [_make_shot("s1-sh1", 2.0)],
            narration=_make_narration("Hi there", "narr-1", wt),
        )
        baseline = self._populate(plan)
        for _ in range(REPEATS - 1):
            assert self._populate(plan) == baseline

    def test_subtitles_repeated(self) -> None:
        """7. Subtitles — 100 runs, identical segment creation."""
        wt = _make_word_timings([("Word", 0.0, 0.5)])
        plan = _make_scene(
            "s1", "Subtitled",
            [_make_shot("s1-sh1", 2.0)],
            subtitles=[
                _make_subtitle("sub-1", "Text", 0.0, 1.0, wt),
                _make_subtitle("sub-2", "More", 1.5, 2.5),
            ],
        )
        baseline = self._populate(plan)
        for _ in range(REPEATS - 1):
            assert self._populate(plan) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical effect segments."""
        plan = _make_scene(
            "s1", "Effects",
            [_make_shot(
                "s1-sh1", 2.0,
                effects=["drop-shadow"],
            )],
        )
        baseline = self._populate(plan)
        for _ in range(REPEATS - 1):
            assert self._populate(plan) == baseline

    def test_segment_ordering_deterministic(self) -> None:
        """Segments appear in planning order."""
        plan = _make_scene(
            "s1", "Ordered",
            [
                _make_shot("s1-sh1", 1.0),
                _make_shot("s1-sh2", 2.0),
                _make_shot("s1-sh3", 3.0),
            ],
        )
        result = self._populate(plan)
        video_track = result["tracks"][0]
        seg_names = [s["name"] for s in video_track["segments"]]
        assert seg_names == ["s1-sh1", "s1-sh2", "s1-sh3"]


# ======================================================================
# Test Class: TimingCalculator Determinism
# ======================================================================


class TestTimingCalculatorDeterminism:
    """Prove TimingCalculator.calculate() is deterministic."""

    def _calculate(
        self, scene_plan: ScenePlan, frame_rate: int = 24,
    ) -> dict[str, Any]:
        scene = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(scene, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        timed = TimingCalculator.calculate(populated, frame_rate)
        dur = timed.duration
        tracks: list[dict[str, Any]] = []
        for track in timed.tracks:
            segs = [
                {
                    "type": type(s).__name__,
                    "start": s.timeline_range.start_time.value if s.timeline_range else None,
                    "duration": s.timeline_range.duration.value if s.timeline_range else None,
                }
                for s in track.segments
            ]
            tracks.append({"kind": track.kind, "segments": segs})
        return {
            "duration_value": dur.value if dur else None,
            "duration_rate": dur.rate if dur else None,
            "tracks": tracks,
        }

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical timing."""
        plan = _make_scene("s1", "Test", [_make_shot("s1-sh1", 2.0)])
        baseline = self._calculate(plan)
        for _ in range(REPEATS - 1):
            assert self._calculate(plan) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical timing."""
        plan = _make_scene("s1", "Multi", [
            _make_shot("s1-sh1", 2.0),
            _make_shot("s1-sh2", 3.0),
            _make_shot("s1-sh3", 1.5),
        ])
        baseline = self._calculate(plan)
        for _ in range(REPEATS - 1):
            assert self._calculate(plan) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical narration timing."""
        wt = _make_word_timings([
            ("Hello", 0.0, 0.5),
            ("world", 0.5, 1.0),
        ])
        plan = _make_scene(
            "s1", "Narrated",
            [_make_shot("s1-sh1", 3.0)],
            narration=_make_narration("Hello world", "narr-1", wt),
        )
        baseline = self._calculate(plan)
        for _ in range(REPEATS - 1):
            assert self._calculate(plan) == baseline

    def test_subtitles_repeated(self) -> None:
        """7. Subtitles — 100 runs, identical subtitle timing."""
        plan = _make_scene(
            "s1", "Subtitled",
            [_make_shot("s1-sh1", 3.0)],
            subtitles=[
                _make_subtitle("sub-1", "Text", 0.5, 1.5),
                _make_subtitle("sub-2", "More", 2.0, 2.8),
            ],
        )
        baseline = self._calculate(plan)
        for _ in range(REPEATS - 1):
            assert self._calculate(plan) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical effects timing."""
        plan = _make_scene(
            "s1", "Effects",
            [_make_shot("s1-sh1", 2.0, effects=["blur"])],
        )
        baseline = self._calculate(plan)
        for _ in range(REPEATS - 1):
            assert self._calculate(plan) == baseline

    def test_scene_duration_matches_video(self) -> None:
        """Scene duration equals sum of shot durations."""
        plan = _make_scene("s1", "Dur", [
            _make_shot("s1-sh1", 2.0),
            _make_shot("s1-sh2", 3.0),
        ])
        result = self._calculate(plan)
        # (2.0 + 3.0) * 24 = 120 ticks
        assert result["duration_value"] == 120

    def test_frame_rate_sensitivity(self) -> None:
        """12. Different frame rates — timing scales with rate."""
        plan = _make_scene("s1", "FR", [_make_shot("s1-sh1", 1.0)])
        for fps in [24, 25, 30, 48, 50, 60]:
            baseline = self._calculate(plan, fps)
            assert baseline["duration_value"] == fps
            for _ in range(10):
                assert self._calculate(plan, fps) == baseline

    def test_segment_ordering_deterministic(self) -> None:
        """Video segments appear in shot order with correct sequential timing."""
        plan = _make_scene("s1", "Seq", [
            _make_shot("s1-sh1", 1.0),
            _make_shot("s1-sh2", 2.0),
        ])
        result = self._calculate(plan)
        video_track = result["tracks"][0]
        starts = [s["start"] for s in video_track["segments"]]
        # Sequential: 0, then 1.0 * 24 = 24
        assert starts == [0, 24]


# ======================================================================
# Test Class: TransitionPlanner Determinism
# ======================================================================


class TestTransitionPlannerDeterminism:
    """Prove TransitionPlanner.apply() is deterministic."""

    def _apply(
        self, scene_plan: ScenePlan, frame_rate: int = 24,
    ) -> dict[str, Any]:
        scene = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(scene, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        timed = TimingCalculator.calculate(populated, frame_rate)
        planned = TransitionPlanner.apply(timed, scene_plan)
        transitions = planned.transitions
        if transitions is None:
            return {"has_transitions": False}
        return {
            "has_transitions": True,
            "count": len(transitions),
            "types": [t.transition_type for t in transitions],
            "durations": [
                (t.duration.value, t.duration.rate) for t in transitions
            ],
            "directions": [t.direction for t in transitions],
        }

    def test_no_transitions_repeated(self) -> None:
        """13. No transitions — 100 runs, identical (None)."""
        plan = _make_scene("s1", "No Trans")
        baseline = self._apply(plan)
        for _ in range(REPEATS - 1):
            assert self._apply(plan) == baseline
        assert baseline["has_transitions"] is False

    def test_single_transition_repeated(self) -> None:
        """5. Single transition — 100 runs, identical."""
        plan = _make_scene(
            "s1", "Trans In",
            [_make_shot("s1-sh1", 2.0)],
            transition_in=_make_transition("crossfade", 0.5),
        )
        baseline = self._apply(plan)
        for _ in range(REPEATS - 1):
            assert self._apply(plan) == baseline

    def test_dual_transitions_repeated(self) -> None:
        """5. Both transitions — 100 runs, identical."""
        plan = _make_scene(
            "s1", "Both",
            [_make_shot("s1-sh1", 3.0)],
            transition_in=_make_transition("crossfade", 0.5),
            transition_out=_make_transition("fade-to-black", 0.3),
        )
        baseline = self._apply(plan)
        for _ in range(REPEATS - 1):
            assert self._apply(plan) == baseline

    def test_transition_ordering_deterministic(self) -> None:
        """Transitions appear in order: transition_in, then transition_out."""
        plan = _make_scene(
            "s1", "Order",
            [_make_shot("s1-sh1", 2.0)],
            transition_in=_make_transition("crossfade", 0.5),
            transition_out=_make_transition("push-left", 0.4),
        )
        result = self._apply(plan)
        assert result["types"] == ["crossfade", "push-left"]
        assert result["directions"] == ["in-out", "in-out"]

    def test_frame_rate_sensitivity(self) -> None:
        """12. Transition duration scales with frame rate."""
        plan = _make_scene(
            "s1", "FR Trans",
            [_make_shot("s1-sh1", 2.0)],
            transition_in=_make_transition("crossfade", 0.5),
        )
        for fps in [24, 30, 60]:
            baseline = self._apply(plan, fps)
            expected_ticks = round(0.5 * fps)
            assert baseline["durations"] == [(expected_ticks, fps)]


# ======================================================================
# Test Class: TimelineBuilder Determinism
# ======================================================================


class TestTimelineBuilderDeterminism:
    """Prove TimelineBuilder.build() is deterministic."""

    def _build(
        self, proj: ProjectPlan, story: StoryPlan,
    ) -> dict[str, Any]:
        """Build and extract a deterministic signature."""
        timeline, report = TimelineBuilder.build(proj, story)
        sig = _timeline_signature(timeline)
        sig["report"] = _report_signature(report)
        return sig

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical build."""
        proj, story = _scenario_single_scene()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical build."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_large_project_repeated(self) -> None:
        """3. Large project — 100 runs, identical build."""
        proj, story = _scenario_large_project()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_mixed_media_repeated(self) -> None:
        """4. Mixed media — 100 runs, identical build."""
        proj, story = _scenario_mixed_media()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_transitions_repeated(self) -> None:
        """5. Transitions — 100 runs, identical build."""
        proj, story = _scenario_transitions()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical build."""
        proj, story = _scenario_narration()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_subtitles_repeated(self) -> None:
        """7. Subtitles — 100 runs, identical build."""
        proj, story = _scenario_subtitles()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical build."""
        proj, story = _scenario_effects()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_music_repeated(self) -> None:
        """9. Music — 100 runs, identical build."""
        proj, story = _scenario_music()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_sfx_repeated(self) -> None:
        """10. SFX — 100 runs, identical build."""
        proj, story = _scenario_sfx()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical build."""
        proj, story = _scenario_unicode()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_frame_rate_sensitivity(self) -> None:
        """12. Each frame rate — 10 runs, stable per rate."""
        for proj, story in _scenario_frame_rates():
            baseline = self._build(proj, story)
            for _ in range(10):
                assert self._build(proj, story) == baseline

    def test_empty_optionals_repeated(self) -> None:
        """13. Empty optionals — 100 runs, identical build."""
        proj, story = _scenario_empty_optionals()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_metadata_repeated(self) -> None:
        """15. Complex metadata — 100 runs, identical build."""
        proj, story = _scenario_metadata()
        baseline = self._build(proj, story)
        for _ in range(REPEATS - 1):
            assert self._build(proj, story) == baseline

    def test_scene_ordering_deterministic(self) -> None:
        """Scene ordering matches story plan ordering."""
        proj, story = _scenario_multiple_scenes()
        timeline, _ = TimelineBuilder.build(proj, story)
        scene_ids = [s.id for s in timeline.scenes]
        expected_ids = [s.id for s in story.scenes]
        assert scene_ids == expected_ids

    def test_report_values_deterministic(self) -> None:
        """Report values match timeline structure."""
        proj, story = _scenario_multiple_scenes()
        _, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == 3
        assert report.segment_count > 0
        assert report.track_count > 0


# ======================================================================
# Test Class: ValidationAdapter Determinism
# ======================================================================


class TestValidationAdapterDeterminism:
    """Prove ValidationAdapter.validate() is deterministic (delegation)."""

    def _validate(self, proj: ProjectPlan, story: StoryPlan) -> dict[str, Any]:
        timeline, _ = TimelineBuilder.build(proj, story)
        adapter = ValidationAdapter()
        report = adapter.validate(timeline)
        return _validation_signature(report)

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical validation."""
        proj, story = _scenario_single_scene()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical validation."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical validation."""
        proj, story = _scenario_effects()
        baseline = self._validate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._validate(proj, story) == baseline


# ======================================================================
# Test Class: GenerationReporter Determinism
# ======================================================================


class TestGenerationReporterDeterminism:
    """Prove GenerationReporter.create_report() is deterministic."""

    def _report(
        self, proj: ProjectPlan, story: StoryPlan,
    ) -> dict[str, Any]:
        timeline, _ = TimelineBuilder.build(proj, story)
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        report = GenerationReporter.create_report(
            project_plan=proj,
            timeline=timeline,
            validation_result=vr,
        )
        return _report_signature(report)

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical report."""
        proj, story = _scenario_single_scene()
        baseline = self._report(proj, story)
        for _ in range(REPEATS - 1):
            assert self._report(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical report."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._report(proj, story)
        for _ in range(REPEATS - 1):
            assert self._report(proj, story) == baseline

    def test_mixed_media_repeated(self) -> None:
        """4. Mixed media — 100 runs, identical report."""
        proj, story = _scenario_mixed_media()
        baseline = self._report(proj, story)
        for _ in range(REPEATS - 1):
            assert self._report(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical report."""
        proj, story = _scenario_unicode()
        baseline = self._report(proj, story)
        for _ in range(REPEATS - 1):
            assert self._report(proj, story) == baseline

    def test_report_counts_match_timeline(self) -> None:
        """Report counts accurately reflect timeline structure."""
        proj, story = _scenario_multiple_scenes()
        timeline, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == len(timeline.scenes)
        assert report.track_count == sum(
            len(s.tracks) for s in timeline.scenes
        )
        assert report.segment_count == sum(
            s.total_segments() for s in timeline.scenes
        )


# ======================================================================
# Test Class: TimelineGenerator Determinism
# ======================================================================


class TestTimelineGeneratorDeterminism:
    """Prove TimelineGenerator is deterministic end-to-end."""

    def _generate(
        self, proj: ProjectPlan, story: StoryPlan,
    ) -> dict[str, Any]:
        """Run full generation and extract a deterministic signature."""
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        result = gen.generate(proj, story)
        sig = {
            "timeline": _timeline_signature(result.timeline),
            "report": _report_signature(result.report),
            "validation_valid": result.validation_result.valid,
            "validation_errors": len(result.validation_result.errors),
            "validation_warnings": len(
                result.validation_result.warnings,
            ),
        }
        return sig

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical generation."""
        proj, story = _scenario_single_scene()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical generation."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_large_project_repeated(self) -> None:
        """3. Large project — 100 runs, identical generation."""
        proj, story = _scenario_large_project()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_mixed_media_repeated(self) -> None:
        """4. Mixed media — 100 runs, identical generation."""
        proj, story = _scenario_mixed_media()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_transitions_repeated(self) -> None:
        """5. Transitions — 100 runs, identical generation."""
        proj, story = _scenario_transitions()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical generation."""
        proj, story = _scenario_narration()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_subtitles_repeated(self) -> None:
        """7. Subtitles — 100 runs, identical generation."""
        proj, story = _scenario_subtitles()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical generation."""
        proj, story = _scenario_effects()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_music_repeated(self) -> None:
        """9. Music — 100 runs, identical generation."""
        proj, story = _scenario_music()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_sfx_repeated(self) -> None:
        """10. SFX — 100 runs, identical generation."""
        proj, story = _scenario_sfx()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical generation."""
        proj, story = _scenario_unicode()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_frame_rate_sensitivity(self) -> None:
        """12. Each frame rate — 10 runs, stable per rate."""
        for proj, story in _scenario_frame_rates():
            baseline = self._generate(proj, story)
            for _ in range(10):
                assert self._generate(proj, story) == baseline

    def test_empty_optionals_repeated(self) -> None:
        """13. Empty optionals — 100 runs, identical generation."""
        proj, story = _scenario_empty_optionals()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_metadata_repeated(self) -> None:
        """15. Complex metadata — 100 runs, identical generation."""
        proj, story = _scenario_metadata()
        baseline = self._generate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._generate(proj, story) == baseline

    def test_generation_id_unique_per_call(self) -> None:
        """Each generate() call produces a unique generation_id."""
        proj, story = _scenario_single_scene()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        gen = TimelineGenerator(asset_manager=am, config=cfg)

        ids = set()
        for _ in range(20):
            result = gen.generate(proj, story)
            ids.add(result.generation_id)
        assert len(ids) == 20


# ======================================================================
# Test Class: Preview Determinism
# ======================================================================


class TestPreviewDeterminism:
    """Prove preview() is deterministic."""

    def _preview(
        self, proj: ProjectPlan, story: StoryPlan,
    ) -> dict[str, Any]:
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        p = gen.preview(proj, story)
        return _preview_signature(p)

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical preview."""
        proj, story = _scenario_single_scene()
        baseline = self._preview(proj, story)
        for _ in range(REPEATS - 1):
            assert self._preview(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical preview."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._preview(proj, story)
        for _ in range(REPEATS - 1):
            assert self._preview(proj, story) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical preview."""
        proj, story = _scenario_narration()
        baseline = self._preview(proj, story)
        for _ in range(REPEATS - 1):
            assert self._preview(proj, story) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical preview."""
        proj, story = _scenario_effects()
        baseline = self._preview(proj, story)
        for _ in range(REPEATS - 1):
            assert self._preview(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical preview."""
        proj, story = _scenario_unicode()
        baseline = self._preview(proj, story)
        for _ in range(REPEATS - 1):
            assert self._preview(proj, story) == baseline

    def test_frame_rate_sensitivity(self) -> None:
        """12. Each frame rate — 10 runs, stable per rate."""
        for proj, story in _scenario_frame_rates():
            baseline = self._preview(proj, story)
            for _ in range(10):
                assert self._preview(proj, story) == baseline

    def test_metadata_repeated(self) -> None:
        """15. Complex metadata — 100 runs, identical preview."""
        proj, story = _scenario_metadata()
        baseline = self._preview(proj, story)
        for _ in range(REPEATS - 1):
            assert self._preview(proj, story) == baseline

    def test_preview_values_match_story(self) -> None:
        """Preview values correctly reflect story structure."""
        proj, story = _scenario_multiple_scenes()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        preview = gen.preview(proj, story)
        assert preview.scene_count == 3
        assert len(preview.scenes) == 3
        assert all(isinstance(s, ScenePreview) for s in preview.scenes)


# ======================================================================
# Test Class: Duration Estimation Determinism
# ======================================================================


class TestDurationEstimationDeterminism:
    """Prove estimate_duration() is deterministic."""

    def _estimate(
        self, proj: ProjectPlan, story: StoryPlan,
    ) -> tuple[int, int]:
        """Return (value, rate) from estimate_duration."""
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        rt = gen.estimate_duration(proj, story)
        return (rt.value, rt.rate)

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical estimation."""
        proj, story = _scenario_single_scene()
        baseline = self._estimate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._estimate(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical estimation."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._estimate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._estimate(proj, story) == baseline

    def test_transitions_repeated(self) -> None:
        """5. Transitions — 100 runs, identical estimation."""
        proj, story = _scenario_transitions()
        baseline = self._estimate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._estimate(proj, story) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical estimation."""
        proj, story = _scenario_narration()
        baseline = self._estimate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._estimate(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical estimation."""
        proj, story = _scenario_unicode()
        baseline = self._estimate(proj, story)
        for _ in range(REPEATS - 1):
            assert self._estimate(proj, story) == baseline

    def test_frame_rate_sensitivity(self) -> None:
        """12. Different frame rates — estimation scales with rate."""
        for proj, story in _scenario_frame_rates():
            baseline = self._estimate(proj, story)
            for _ in range(10):
                assert self._estimate(proj, story) == baseline

    def test_estimation_value_correct(self) -> None:
        """Estimation matches expected tick calculation."""
        proj = _make_project(frame_rate=24)
        story = _make_story([
            _make_scene("s1", timing_target=5.0),
        ])
        val, rate = self._estimate(proj, story)
        # 5.0s * 24fps = 120 ticks
        assert val == 120
        assert rate == 24


# ======================================================================
# Test Class: Serialization Determinism
# ======================================================================


class TestSerializationDeterminism:
    """Prove to_dict() serialization is deterministic."""

    def _serialize_timeline(
        self, proj: ProjectPlan, story: StoryPlan,
    ) -> dict[str, Any]:
        """Build a timeline and return its normalized to_dict()."""
        timeline, _ = TimelineBuilder.build(proj, story)
        d = timeline.to_dict()
        return _normalize_dict(d)

    def test_single_scene_repeated(self) -> None:
        """1. Single scene — 100 runs, identical serialization."""
        proj, story = _scenario_single_scene()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_multiple_scenes_repeated(self) -> None:
        """2. Multiple scenes — 100 runs, identical serialization."""
        proj, story = _scenario_multiple_scenes()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_mixed_media_repeated(self) -> None:
        """4. Mixed media — 100 runs, identical serialization."""
        proj, story = _scenario_mixed_media()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_transitions_repeated(self) -> None:
        """5. Transitions — 100 runs, identical serialization."""
        proj, story = _scenario_transitions()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_narration_repeated(self) -> None:
        """6. Narration — 100 runs, identical serialization."""
        proj, story = _scenario_narration()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_effects_repeated(self) -> None:
        """8. Effects — 100 runs, identical serialization."""
        proj, story = _scenario_effects()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_unicode_repeated(self) -> None:
        """11. Unicode — 100 runs, identical serialization."""
        proj, story = _scenario_unicode()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_metadata_repeated(self) -> None:
        """15. Complex metadata — 100 runs, identical serialization."""
        proj, story = _scenario_metadata()
        baseline = self._serialize_timeline(proj, story)
        for _ in range(REPEATS - 1):
            assert self._serialize_timeline(proj, story) == baseline

    def test_serialization_keys_sorted(self) -> None:
        """Serialization keys are alphabetically sorted."""
        proj, story = _scenario_multiple_scenes()
        timeline, _ = TimelineBuilder.build(proj, story)
        d = timeline.to_dict()
        assert list(d.keys()) == sorted(d.keys())


# ======================================================================
# Test Class: No Randomness Dependencies
# ======================================================================


class TestNoRandomnessDependencies:
    """Verify no component depends on random sources."""

    def test_generate_id_returns_uuid4(self) -> None:
        """generate_id() returns a UUID4 string (not random data)."""
        ids = {generate_id() for _ in range(100)}
        # All unique
        assert len(ids) == 100
        # All valid UUID format
        for id_val in ids:
            parsed = uuid.UUID(id_val)
            assert parsed.version == 4

    def test_no_random_import_in_generator(self) -> None:
        """generator.py does not import 'random'."""
        from docshort.timeline_generator import generator as gen_mod

        source = open(gen_mod.__file__).read()  # noqa: SIM115
        assert "import random" not in source
        assert "from random" not in source

    def test_no_random_import_in_builder(self) -> None:
        """timeline_builder.py does not import 'random'."""
        from docshort.timeline_generator import timeline_builder as tb_mod

        source = open(tb_mod.__file__).read()  # noqa: SIM115
        assert "import random" not in source
        assert "from random" not in source

    def test_no_random_import_in_validator(self) -> None:
        """validator.py does not import 'random'."""
        from docshort.timeline_generator import validator as val_mod

        source = open(val_mod.__file__).read()  # noqa: SIM115
        assert "import random" not in source
        assert "from random" not in source

    def test_no_time_time_in_generator(self) -> None:
        """generator.py uses time.perf_counter only, not time.time."""
        from docshort.timeline_generator import generator as gen_mod

        source = open(gen_mod.__file__).read()  # noqa: SIM115
        assert "time.time()" not in source

    def test_no_datetime_now_in_generator(self) -> None:
        """generator.py does not use datetime.now()."""
        from docshort.timeline_generator import generator as gen_mod

        source = open(gen_mod.__file__).read()  # noqa: SIM115
        assert "datetime.now()" not in source
        assert "datetime.now ()" not in source

    def test_no_random_import_in_components(self) -> None:
        """No pipeline component imports 'random'."""
        modules = [
            "scene_assembler",
            "track_allocator",
            "segment_factory",
            "timing_calculator",
            "transition_planner",
            "generation_reporter",
            "validation_adapter",
        ]
        for mod_name in modules:
            mod = __import__(
                f"docshort.timeline_generator.{mod_name}",
                fromlist=[mod_name],
            )
            mod_file = mod.__file__
            assert mod_file is not None, f"{mod_name}.__file__ is None"
            source = open(mod_file, encoding="utf-8").read()  # noqa: SIM115
            assert "import random" not in source, (
                f"{mod_name} imports random"
            )
            assert "from random" not in source, (
                f"{mod_name} imports from random"
            )


# ======================================================================
# Test Class: Large-Scale Determinism (16)
# ======================================================================


class TestLargeScaleDeterminism:
    """16. Repeated generation at scale."""

    def test_100_generations_single_scene(self) -> None:
        """100 consecutive full generations — identical output."""
        proj, story = _scenario_single_scene()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        baseline_result = gen.generate(proj, story)
        baseline = {
            "timeline": _timeline_signature(baseline_result.timeline),
            "report": _report_signature(baseline_result.report),
        }
        for _ in range(REPEATS - 1):
            result = gen.generate(proj, story)
            current = {
                "timeline": _timeline_signature(result.timeline),
                "report": _report_signature(result.report),
            }
            assert current == baseline

    def test_100_generations_multiple_scenes(self) -> None:
        """100 consecutive full generations — identical output."""
        proj, story = _scenario_multiple_scenes()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        baseline_result = gen.generate(proj, story)
        baseline = {
            "timeline": _timeline_signature(baseline_result.timeline),
            "report": _report_signature(baseline_result.report),
        }
        for _ in range(REPEATS - 1):
            result = gen.generate(proj, story)
            current = {
                "timeline": _timeline_signature(result.timeline),
                "report": _report_signature(result.report),
            }
            assert current == baseline


# ======================================================================
# Test Class: TimelineBuilder Repeated Execution (17)
# ======================================================================


class TestTimelineBuilderRepeated:
    """17. Repeated TimelineBuilder execution."""

    def test_100_builds_single_scene(self) -> None:
        """100 consecutive builder calls — identical output."""
        proj, story = _scenario_single_scene()
        baseline = TimelineBuilder.build(proj, story)
        baseline_tl = _timeline_signature(baseline[0])
        baseline_rpt = _report_signature(baseline[1])
        for _ in range(REPEATS - 1):
            tl, rpt = TimelineBuilder.build(proj, story)
            assert _timeline_signature(tl) == baseline_tl
            assert _report_signature(rpt) == baseline_rpt

    def test_100_builds_large_project(self) -> None:
        """100 consecutive builder calls on large project — identical."""
        proj, story = _scenario_large_project()
        baseline = TimelineBuilder.build(proj, story)
        baseline_tl = _timeline_signature(baseline[0])
        baseline_rpt = _report_signature(baseline[1])
        for _ in range(REPEATS - 1):
            tl, rpt = TimelineBuilder.build(proj, story)
            assert _timeline_signature(tl) == baseline_tl
            assert _report_signature(rpt) == baseline_rpt


# ======================================================================
# Test Class: GenerationReport Repeated Creation (18)
# ======================================================================


class TestGenerationReportRepeated:
    """18. Repeated GenerationReport creation."""

    def test_100_reports_single_scene(self) -> None:
        """100 report creations from same timeline — identical."""
        proj, story = _scenario_single_scene()
        timeline, _ = TimelineBuilder.build(proj, story)
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        baseline = GenerationReporter.create_report(
            project_plan=proj,
            timeline=timeline,
            validation_result=vr,
        )
        baseline_sig = _report_signature(baseline)
        for _ in range(REPEATS - 1):
            report = GenerationReporter.create_report(
                project_plan=proj,
                timeline=timeline,
                validation_result=vr,
            )
            assert _report_signature(report) == baseline_sig

    def test_100_reports_multiple_scenes(self) -> None:
        """100 report creations from same timeline — identical."""
        proj, story = _scenario_multiple_scenes()
        timeline, _ = TimelineBuilder.build(proj, story)
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        baseline = GenerationReporter.create_report(
            project_plan=proj,
            timeline=timeline,
            validation_result=vr,
        )
        baseline_sig = _report_signature(baseline)
        for _ in range(REPEATS - 1):
            report = GenerationReporter.create_report(
                project_plan=proj,
                timeline=timeline,
                validation_result=vr,
            )
            assert _report_signature(report) == baseline_sig


# ======================================================================
# Test Class: Duration Estimation Repeated (19)
# ======================================================================


class TestDurationEstimationRepeated:
    """19. Repeated duration estimation."""

    def test_100_estimations_single_scene(self) -> None:
        """100 consecutive estimations — identical."""
        proj, story = _scenario_single_scene()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        baseline = gen.estimate_duration(proj, story)
        for _ in range(REPEATS - 1):
            result = gen.estimate_duration(proj, story)
            assert result.value == baseline.value
            assert result.rate == baseline.rate

    def test_100_estimations_complex(self) -> None:
        """100 consecutive estimations on complex plan — identical."""
        proj, story = _scenario_narration()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        baseline = gen.estimate_duration(proj, story)
        for _ in range(REPEATS - 1):
            result = gen.estimate_duration(proj, story)
            assert result.value == baseline.value
            assert result.rate == baseline.rate


# ======================================================================
# Test Class: Preview Repeated (20)
# ======================================================================


class TestPreviewRepeated:
    """20. Repeated preview generation."""

    def test_100_previews_single_scene(self) -> None:
        """100 consecutive previews — identical."""
        proj, story = _scenario_single_scene()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        baseline = _preview_signature(gen.preview(proj, story))
        for _ in range(REPEATS - 1):
            assert _preview_signature(gen.preview(proj, story)) == baseline

    def test_100_previews_multiple_scenes(self) -> None:
        """100 consecutive previews — identical."""
        proj, story = _scenario_multiple_scenes()
        am = _make_mock_am(_collect_asset_ids(story))
        cfg = _make_mock_config()
        from docshort.timeline_generator.generator import (
            TimelineGenerator,
        )

        gen = TimelineGenerator(asset_manager=am, config=cfg)
        baseline = _preview_signature(gen.preview(proj, story))
        for _ in range(REPEATS - 1):
            assert _preview_signature(gen.preview(proj, story)) == baseline


# ======================================================================
# Test Class: Cross-Component Integration Determinism
# ======================================================================


class TestCrossComponentIntegration:
    """Verify end-to-end determinism across all components."""

    def test_all_scenarios_end_to_end(self) -> None:
        """All 15 scenarios produce deterministic end-to-end output."""
        scenarios = [
            ("single_scene", _scenario_single_scene),
            ("multiple_scenes", _scenario_multiple_scenes),
            ("large_project", _scenario_large_project),
            ("mixed_media", _scenario_mixed_media),
            ("transitions", _scenario_transitions),
            ("narration", _scenario_narration),
            ("subtitles", _scenario_subtitles),
            ("effects", _scenario_effects),
            ("music", _scenario_music),
            ("sfx", _scenario_sfx),
            ("unicode", _scenario_unicode),
            ("empty_optionals", _scenario_empty_optionals),
            ("metadata", _scenario_metadata),
        ]

        for name, scenario_fn in scenarios:
            proj, story = scenario_fn()
            am = _make_mock_am(_collect_asset_ids(story))
            cfg = _make_mock_config()
            from docshort.timeline_generator.generator import (
                TimelineGenerator,
            )

            gen = TimelineGenerator(asset_manager=am, config=cfg)
            baseline_result = gen.generate(proj, story)
            baseline = {
                "timeline": _timeline_signature(
                    baseline_result.timeline,
                ),
                "report": _report_signature(baseline_result.report),
                "validation_valid": baseline_result.validation_result.valid,
            }

            for _ in range(10):
                result = gen.generate(proj, story)
                current = {
                    "timeline": _timeline_signature(result.timeline),
                    "report": _report_signature(result.report),
                    "validation_valid": result.validation_result.valid,
                }
                assert current == baseline, (
                    f"Scenario '{name}' failed determinism after "
                    f"repeated generation"
                )

    def test_all_frame_rates_end_to_end(self) -> None:
        """All frame rates produce deterministic end-to-end output."""
        for proj, story in _scenario_frame_rates():
            am = _make_mock_am(_collect_asset_ids(story))
            cfg = _make_mock_config()
            from docshort.timeline_generator.generator import (
                TimelineGenerator,
            )

            gen = TimelineGenerator(asset_manager=am, config=cfg)
            baseline_result = gen.generate(proj, story)
            baseline = {
                "timeline": _timeline_signature(
                    baseline_result.timeline,
                ),
                "report": _report_signature(baseline_result.report),
            }
            for _ in range(10):
                result = gen.generate(proj, story)
                current = {
                    "timeline": _timeline_signature(result.timeline),
                    "report": _report_signature(result.report),
                }
                assert current == baseline
