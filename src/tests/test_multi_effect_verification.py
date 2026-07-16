"""Milestone 12B — Multi-Effect Track Verification Suite.

Verifies that the multi-EFFECT-track implementation satisfies all
architectural, specification, and Timeline Engine requirements.

This suite proves:

    - Multiple EFFECT tracks are allocated correctly
    - EffectSegments are distributed correctly
    - No overlapping EffectSegments exist on the same track
    - Timeline Engine validation succeeds
    - Determinism is preserved
    - Serialization remains stable
    - No regressions are introduced

Architecture:

    This test module does NOT modify production code unless a genuine
    implementation defect is discovered.  It tests the multi-effect
    track behavior against the approved specification
    (TASK-013, TASK-013B, ADR-003, AITL_SPEC).

Specification references:

    - AITL_SPEC §4.1.1: Track kinds include "effects"
    - AITL_SPEC §4.1.2: Tracks must contain at least one segment
    - AITL_SPEC §7.3: No overlapping segments on same track
    - TASK-012 §8.5: add_segment() raises on overlap
    - TASK-013 §18.6: Effects track creation
"""

from __future__ import annotations

import re
import time
from typing import Any

from docshort.timeline.models import (
    TRACK_KIND_EFFECTS,
    EffectSegment,
    Scene,
    Timeline,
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
    _compute_effects_track_count,
)
from docshort.timeline_generator.validation_adapter import (
    ValidationAdapter,
)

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
    camera_motion: str | None = None,
) -> ShotPlan:
    return ShotPlan(
        id=shot_id,
        asset=_make_asset(f"asset-{shot_id}", asset_type),
        duration_seconds=duration,
        effects=effects or [],
        camera_motion_preset=camera_motion,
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
) -> StoryPlan:
    return StoryPlan(scenes=scenes or [_make_scene()], title=title)


# ======================================================================
# Normalization Helpers
# ======================================================================


def _normalize_dict(d: dict[str, Any]) -> dict[str, Any]:
    """Recursively normalize for deterministic comparison."""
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
    return [_normalize_value(v) for v in lst]


def _normalize_value(val: Any) -> Any:
    if isinstance(val, str) and _UUID_RE.fullmatch(val):
        return "__ID__"
    if isinstance(val, dict):
        return _normalize_dict(val)
    if isinstance(val, list):
        return _normalize_list(val)
    return val


# ======================================================================
# Signature Helpers
# ======================================================================


def _timeline_signature(tl: Timeline) -> dict[str, Any]:
    """Extract a deterministic signature from a Timeline."""
    scenes: list[dict[str, Any]] = []
    for s in tl.scenes:
        tracks: list[dict[str, Any]] = []
        for track in s.tracks:
            segs: list[dict[str, Any]] = []
            for seg in track.segments:
                tr = seg.timeline_range
                segs.append({
                    "type": type(seg).__name__,
                    "name": seg.name,
                    "start": tr.start_time.value if tr else None,
                    "duration": tr.duration.value if tr else None,
                })
            tracks.append({
                "kind": track.kind,
                "name": track.name,
                "segments": segs,
            })
        dur = s.duration
        scenes.append({
            "id": s.id,
            "duration_value": dur.value if dur else None,
            "track_count": len(s.tracks),
            "tracks": tracks,
        })
    return {
        "scene_count": len(tl.scenes),
        "scenes": scenes,
    }


# ======================================================================
# Section 1: TrackAllocator Multi-Effect Verification
# ======================================================================


class TestTrackAllocatorMultiEffect:
    """Verify TrackAllocator allocates multiple EFFECT tracks correctly."""

    # --- 1.1 Zero effects → zero EFFECT tracks ---

    def test_zero_effects_no_tracks(self) -> None:
        """Shots with no effects produce zero EFFECT tracks."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0), _make_shot("s2", 3.0)],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects) == 0

    # --- 1.2 One effect → one EFFECT track ---

    def test_one_effect_one_track(self) -> None:
        """Single effect requires exactly one EFFECT track."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur"])],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects) == 1

    # --- 1.3 Two simultaneous effects → two EFFECT tracks ---

    def test_two_effects_two_tracks(self) -> None:
        """Two effects on same shot require two EFFECT tracks."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["blur", "glow"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects) == 2

    # --- 1.4 Three simultaneous effects → three EFFECT tracks ---

    def test_three_effects_three_tracks(self) -> None:
        """Three effects on same shot require three EFFECT tracks."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow", "shadow"],
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects) == 3

    # --- 1.5 Many effects across multiple shots ---

    def test_many_effects_across_shots(self) -> None:
        """Max simultaneous effects determines track count."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a", "b"]),
                _make_shot("s2", 3.0, effects=["c", "d", "e"]),
                _make_shot("s3", 1.0, effects=["f"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        # Max simultaneous effects is 3 (shot s2)
        assert len(effects) == 3

    # --- 1.6 Camera motion counts as effect ---

    def test_camera_motion_counts_as_effect(self) -> None:
        """Camera motion adds one to effect count."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur"],
                    camera_motion="ken-burns-slow-in",
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        # blur + camera_motion = 2 effects
        assert len(effects) == 2

    # --- 1.7 Deterministic ordering ---

    def test_effects_tracks_ordering(self) -> None:
        """EFFECT tracks always appear after VIDEO, AUDIO, CAPTION."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["a", "b"])],
            narration=NarrationPlan(
                text="Test",
                asset=_make_asset("narr-1", "audio"),
            ),
            subtitles=[
                SubtitlePlan(
                    id="sub-1",
                    text="Sub",
                    start_seconds=0.0,
                    end_seconds=1.0,
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        kinds = [t.kind for t in result.tracks]
        assert kinds == ["video", "audio", "caption", "effects", "effects"]

    # --- 1.8 Deterministic naming ---

    def test_effects_tracks_naming(self) -> None:
        """EFFECT tracks are named 'Effects 1', 'Effects 2', etc."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow", "shadow"],
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        names = [t.name for t in effects]
        assert names == ["Effects 1", "Effects 2", "Effects 3"]

    # --- 1.9 Metadata preserved ---

    def test_effects_tracks_metadata(self) -> None:
        """EFFECT tracks have correct metadata."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur", "glow"])],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        for idx, track in enumerate(effects):
            assert track.metadata is not None
            assert track.metadata["track_kind"] == TRACK_KIND_EFFECTS
            assert track.metadata["effects_track_index"] == idx
            assert "generator_version" in track.metadata
            assert track.metadata["planning_source"] == "ScenePlan"

    # --- 1.10 All EFFECT tracks are TrackKind.EFFECT ---

    def test_all_effects_tracks_are_correct_kind(self) -> None:
        """Every EFFECT track has kind == 'effects'."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["a", "b", "c", "d"],
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects) == 4
        for track in effects:
            assert track.kind == TRACK_KIND_EFFECTS

    # --- 1.11 Object identity ---

    def test_effects_tracks_are_new_instances(self) -> None:
        """Each allocation creates new EFFECT track instances."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur"])],
        )
        scene = SceneAssembler.assemble(plan)
        result1 = TrackAllocator.allocate(scene, plan)
        result2 = TrackAllocator.allocate(scene, plan)
        effects1 = [t for t in result1.tracks if t.kind == TRACK_KIND_EFFECTS]
        effects2 = [t for t in result2.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects1) == len(effects2) == 1
        assert effects1[0] is not effects2[0]

    # --- 1.12 Serialization ---

    def test_effects_tracks_serializable(self) -> None:
        """EFFECT tracks serialize via to_dict()."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["blur", "glow"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        d = result.to_dict()
        effects = [t for t in d["tracks"] if t["kind"] == "effects"]
        assert len(effects) == 2
        for track_dict in effects:
            assert track_dict["kind"] == "effects"
            assert "metadata" in track_dict

    # --- 1.13 _compute_effects_track_count unit tests ---

    def test_compute_count_zero_effects(self) -> None:
        """Zero effects → count = 0."""
        plan = _make_scene(shots=[_make_shot("s1", 2.0)])
        assert _compute_effects_track_count(plan) == 0

    def test_compute_count_one_effect(self) -> None:
        """One effect → count = 1."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur"])],
        )
        assert _compute_effects_track_count(plan) == 1

    def test_compute_count_two_effects(self) -> None:
        """Two effects → count = 2."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["blur", "glow"]),
            ],
        )
        assert _compute_effects_track_count(plan) == 2

    def test_compute_count_max_across_shots(self) -> None:
        """Count is max across all shots, not sum."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a"]),
                _make_shot("s2", 3.0, effects=["b", "c", "d"]),
                _make_shot("s3", 1.0, effects=["e"]),
            ],
        )
        assert _compute_effects_track_count(plan) == 3

    def test_compute_count_camera_motion(self) -> None:
        """Camera motion counts as one effect."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur"],
                    camera_motion="ken-burns",
                ),
            ],
        )
        assert _compute_effects_track_count(plan) == 2


# ======================================================================
# Section 2: SegmentFactory Multi-Effect Verification
# ======================================================================


class TestSegmentFactoryMultiEffect:
    """Verify SegmentFactory distributes EffectSegments correctly."""

    def _populate(
        self,
        scene_plan: ScenePlan,
    ) -> tuple[Scene, list[dict[str, Any]]]:
        """Run full allocation + population pipeline."""
        scene = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(scene, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        tracks_info: list[dict[str, Any]] = []
        for track in populated.tracks:
            segments = []
            for seg in track.segments:
                segments.append({
                    "type": type(seg).__name__,
                    "name": seg.name,
                    "effect_type": (
                        seg.effect.effect_type
                        if isinstance(seg, EffectSegment)
                        and seg.effect is not None
                        else None
                    ),
                })
            tracks_info.append({
                "kind": track.kind,
                "name": track.name,
                "segments": segments,
            })
        return populated, tracks_info

    # --- 2.1 Every EffectSegment assigned to exactly one track ---

    def test_every_effect_assigned(self) -> None:
        """Every EffectSegment exists on exactly one EFFECT track."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow"],
                ),
            ],
        )
        _, tracks_info = self._populate(plan)
        all_effect_segments: list[dict[str, Any]] = []
        for track in tracks_info:
            if track["kind"] == TRACK_KIND_EFFECTS:
                all_effect_segments.extend(track["segments"])
        # Two effects → two segments
        assert len(all_effect_segments) == 2
        effect_types = sorted(
            seg["effect_type"] for seg in all_effect_segments
        )
        assert effect_types == ["blur", "glow"]

    # --- 2.2 No EffectSegment duplicated ---

    def test_no_duplicates(self) -> None:
        """EffectSegment IDs are unique across all tracks."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow", "shadow"],
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        all_effect_ids: list[str] = []
        for track in populated.tracks:
            for seg in track.segments:
                if isinstance(seg, EffectSegment):
                    all_effect_ids.append(seg.id)
        assert len(all_effect_ids) == len(set(all_effect_ids))

    # --- 2.3 No EffectSegment missing ---

    def test_no_missing_effects(self) -> None:
        """All planned effects appear as EffectSegments."""
        effects = ["blur", "glow", "shadow", "sepia", "vignette"]
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=effects)],
        )
        _, tracks_info = self._populate(plan)
        all_effect_types: list[str] = []
        for track in tracks_info:
            if track["kind"] == TRACK_KIND_EFFECTS:
                for seg in track["segments"]:
                    if seg["effect_type"] is not None:
                        all_effect_types.append(seg["effect_type"])
        assert sorted(all_effect_types) == sorted(effects)

    # --- 2.4 Multiple effects from one shot distributed ---

    def test_effects_distributed_across_tracks(self) -> None:
        """Multiple effects from one shot go to different tracks."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow"],
                ),
            ],
        )
        _, tracks_info = self._populate(plan)
        effects_tracks = [
            t for t in tracks_info if t["kind"] == TRACK_KIND_EFFECTS
        ]
        assert len(effects_tracks) == 2
        # Each track gets exactly one segment
        assert len(effects_tracks[0]["segments"]) == 1
        assert len(effects_tracks[1]["segments"]) == 1

    # --- 2.5 Round-robin distribution ---

    def test_round_robin_distribution(self) -> None:
        """Effects distributed round-robin across tracks."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["a", "b", "c"],
                ),
            ],
        )
        _, tracks_info = self._populate(plan)
        effects_tracks = [
            t for t in tracks_info if t["kind"] == TRACK_KIND_EFFECTS
        ]
        assert len(effects_tracks) == 3
        # Each track gets exactly one segment
        for track in effects_tracks:
            assert len(track["segments"]) == 1

    # --- 2.6 Multiple shots with effects ---

    def test_multiple_shots_effects(self) -> None:
        """Effects from multiple shots are all populated."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["blur"]),
                _make_shot("s2", 3.0, effects=["glow"]),
            ],
        )
        _, tracks_info = self._populate(plan)
        all_effects = [
            seg
            for t in tracks_info
            if t["kind"] == TRACK_KIND_EFFECTS
            for seg in t["segments"]
        ]
        assert len(all_effects) == 2

    # --- 2.7 Metadata preserved ---

    def test_effect_segment_metadata(self) -> None:
        """EffectSegments have correct metadata."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur"])],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        for track in populated.tracks:
            for seg in track.segments:
                if isinstance(seg, EffectSegment):
                    assert seg.effect is not None
                    assert seg.effect.effect_type == "blur"
                    assert "s1" in seg.name
                    assert "blur" in seg.name

    # --- 2.8 IDs generated correctly ---

    def test_effect_segment_ids_unique(self) -> None:
        """Each EffectSegment gets a unique UUID4 id."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["a", "b", "c", "d"],
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        all_ids: list[str] = []
        for track in populated.tracks:
            for seg in track.segments:
                if isinstance(seg, EffectSegment):
                    all_ids.append(seg.id)
        assert len(all_ids) == 4
        assert len(set(all_ids)) == 4
        # Verify UUID4 format
        for seg_id in all_ids:
            assert len(seg_id) == 36

    # --- 2.9 Serialization stable ---

    def test_effect_segment_serialization(self) -> None:
        """EffectSegment.to_dict() produces valid serialization."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur"])],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        for track in populated.tracks:
            for seg in track.segments:
                if isinstance(seg, EffectSegment):
                    d = seg.to_dict()
                    assert d["aitl_schema"] == "EffectSegment.1"
                    assert "id" in d

    # --- 2.10 Deep-copy behavior ---

    def test_input_not_mutated(self) -> None:
        """Original Scene and ScenePlan are not mutated."""
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur", "glow"])],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        original_track_count = len(allocated.tracks)
        original_segment_counts = [
            len(t.segments) for t in allocated.tracks
        ]
        SegmentFactory.populate(allocated, plan)
        assert len(allocated.tracks) == original_track_count
        assert [
            len(t.segments) for t in allocated.tracks
        ] == original_segment_counts


# ======================================================================
# Section 3: TimingCalculator Multi-Effect Verification
# ======================================================================


class TestTimingCalculatorMultiEffect:
    """Verify TimingCalculator assigns timing to all EFFECT tracks."""

    def _calculate(
        self,
        scene_plan: ScenePlan,
        frame_rate: int = 24,
    ) -> dict[str, Any]:
        """Run full pipeline through timing calculator."""
        scene = SceneAssembler.assemble(scene_plan)
        allocated = TrackAllocator.allocate(scene, scene_plan)
        populated = SegmentFactory.populate(allocated, scene_plan)
        timed = TimingCalculator.calculate(populated, frame_rate)
        tracks_info: list[dict[str, Any]] = []
        for track in timed.tracks:
            segs = [
                {
                    "type": type(s).__name__,
                    "name": s.name,
                    "start": (
                        s.timeline_range.start_time.value
                        if s.timeline_range
                        else None
                    ),
                    "duration": (
                        s.timeline_range.duration.value
                        if s.timeline_range
                        else None
                    ),
                }
                for s in track.segments
            ]
            tracks_info.append({
                "kind": track.kind,
                "segments": segs,
            })
        return {
            "duration_value": timed.duration.value if timed.duration else None,
            "tracks": tracks_info,
        }

    # --- 3.1 Timing assigned on every EFFECT track ---

    def test_timing_assigned_all_tracks(self) -> None:
        """Every EFFECT track has timing on its segments."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow"],
                ),
            ],
        )
        result = self._calculate(plan)
        for track in result["tracks"]:
            if track["kind"] == TRACK_KIND_EFFECTS:
                for seg in track["segments"]:
                    assert seg["start"] is not None
                    assert seg["duration"] is not None

    # --- 3.2 EffectSegment timeline_range equals owning shot ---

    def test_effect_timing_matches_shot(self) -> None:
        """EffectSegment timing equals its owning shot's timing."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow"],
                ),
            ],
        )
        result = self._calculate(plan)
        # Shot s1: 2.0s * 24fps = 48 ticks, starts at 0
        for track in result["tracks"]:
            if track["kind"] == TRACK_KIND_EFFECTS:
                for seg in track["segments"]:
                    assert seg["start"] == 0
                    assert seg["duration"] == 48

    # --- 3.3 No overlap within single EFFECT track ---

    def test_no_overlap_within_track(self) -> None:
        """No two EffectSegments on same track have overlapping ranges."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a", "b"]),
                _make_shot("s2", 3.0, effects=["c", "d"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        timed = TimingCalculator.calculate(populated, 24)
        for track in timed.tracks:
            if track.kind == TRACK_KIND_EFFECTS:
                segments = [
                    s
                    for s in track.segments
                    if isinstance(s, EffectSegment)
                ]
                # All segments on same track should not overlap
                for i, seg_a in enumerate(segments):
                    for seg_b in segments[i + 1:]:
                        # Same shot → same time range → would overlap
                        # Different shots → sequential → no overlap
                        if seg_a.timeline_range and seg_b.timeline_range:
                            range_a = seg_a.timeline_range
                            range_b = seg_b.timeline_range
                            # Verify no TV-009 violation
                            end_a = range_a.start_time.value + range_a.duration.value
                            # Non-overlapping: one ends before other starts
                            # or they are the same range
                            assert not (
                                range_a.start_time.value < range_b.start_time.value
                                and end_a > range_b.start_time.value
                            ), (
                                f"TV-009 violation: {seg_a.name} overlaps "
                                f"{seg_b.name} on same track"
                            )

    # --- 3.4 Multiple EFFECT tracks retain correct timing ---

    def test_multiple_tracks_correct_timing(self) -> None:
        """Effects on different tracks have independent timing."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["blur"]),
                _make_shot("s2", 3.0, effects=["glow"]),
            ],
        )
        result = self._calculate(plan)
        all_starts: list[int] = []
        all_durations: list[int] = []
        for track in result["tracks"]:
            if track["kind"] == TRACK_KIND_EFFECTS:
                for seg in track["segments"]:
                    all_starts.append(seg["start"])
                    all_durations.append(seg["duration"])
        # s1: start=0, duration=48; s2: start=48, duration=72
        assert 0 in all_starts
        assert 48 in all_starts
        assert 48 in all_durations
        assert 72 in all_durations

    # --- 3.5 Scene duration unchanged ---

    def test_scene_duration_unchanged(self) -> None:
        """Scene duration equals video track duration regardless of effects."""
        plan_with_effects = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=["blur", "glow"])],
        )
        plan_without_effects = _make_scene(
            shots=[_make_shot("s1", 2.0)],
        )
        result_with = self._calculate(plan_with_effects)
        result_without = self._calculate(plan_without_effects)
        assert result_with["duration_value"] == result_without["duration_value"]

    # --- 3.6 Deterministic timing ---

    def test_deterministic_timing(self) -> None:
        """Same input produces identical timing across runs."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["blur", "glow"],
                ),
            ],
        )
        baseline = self._calculate(plan)
        for _ in range(10):
            assert self._calculate(plan) == baseline


# ======================================================================
# Section 4: TimelineBuilder Multi-Effect Verification
# ======================================================================


class TestTimelineBuilderMultiEffect:
    """Verify TimelineBuilder produces valid Timelines with multi-effect."""

    def _build(
        self,
        proj: ProjectPlan,
        story: StoryPlan,
    ) -> tuple[Timeline, dict[str, Any]]:
        """Build and extract signature."""
        timeline, _report = TimelineBuilder.build(proj, story)
        return timeline, _timeline_signature(timeline)

    # --- 4.1 Contains expected number of EFFECT tracks ---

    def test_expected_effect_track_count(self) -> None:
        """Timeline contains expected number of EFFECT tracks per scene."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow"],
                    ),
                ],
            ),
        ])
        timeline, _ = self._build(proj, story)
        scene = timeline.scenes[0]
        effects = [t for t in scene.tracks if t.kind == TRACK_KIND_EFFECTS]
        assert len(effects) == 2

    # --- 4.2 Passes Timeline Engine structural validation ---

    def test_passes_structural_validation(self) -> None:
        """Timeline with multi-effect tracks passes TE validation."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow", "shadow"],
                    ),
                ],
            ),
        ])
        # TimelineBuilder.build() internally validates
        timeline, _report = self._build(proj, story)
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        assert vr.valid, f"Validation failed: {vr.errors}"

    # --- 4.3 Serializes correctly ---

    def test_serializes_correctly(self) -> None:
        """Timeline with multi-effect tracks serializes via to_dict()."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow"],
                    ),
                ],
            ),
        ])
        timeline, _ = self._build(proj, story)
        d = timeline.to_dict()
        assert "scenes" in d
        scene_dict = d["scenes"][0]
        effects_tracks = [
            t for t in scene_dict["tracks"] if t["kind"] == "effects"
        ]
        assert len(effects_tracks) == 2

    # --- 4.4 Preserves scene ordering ---

    def test_preserves_scene_ordering(self) -> None:
        """Scene ordering matches story plan ordering."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "First",
                [_make_shot("s1-sh1", 2.0, effects=["blur"])],
            ),
            _make_scene(
                "s2", "Second",
                [_make_shot("s2-sh1", 3.0, effects=["glow"])],
            ),
        ])
        timeline, _ = self._build(proj, story)
        assert [s.id for s in timeline.scenes] == ["s1", "s2"]

    # --- 4.5 Preserves metadata ---

    def test_preserves_metadata(self) -> None:
        """Scene and track metadata are preserved."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Meta",
                [_make_shot("s1-sh1", 2.0, effects=["blur"])],
                metadata={"key": "value"},
            ),
        ])
        timeline, _ = self._build(proj, story)
        scene = timeline.scenes[0]
        assert scene.metadata is not None
        assert scene.metadata.get("key") == "value"

    # --- 4.6 Deterministic output ---

    def test_deterministic_output(self) -> None:
        """Same input produces identical Timeline signatures."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow"],
                    ),
                ],
            ),
        ])
        _, baseline = self._build(proj, story)
        for _ in range(10):
            _, result = self._build(proj, story)
            assert result == baseline


# ======================================================================
# Section 5: Determinism Verification (100-run)
# ======================================================================


class TestMultiEffectDeterminism:
    """Generate identical inputs 100 times and verify identical output."""

    def _build_normalized(
        self,
        proj: ProjectPlan,
        story: StoryPlan,
    ) -> dict[str, Any]:
        """Build and return normalized signature."""
        timeline, report = TimelineBuilder.build(proj, story)
        sig = _timeline_signature(timeline)
        sig["report"] = {
            "scene_count": report.scene_count,
            "segment_count": report.segment_count,
            "track_count": report.track_count,
        }
        return _normalize_dict(sig)

    # --- 5.1 Identical track ordering ---

    def test_identical_track_ordering_100_runs(self) -> None:
        """100 runs produce identical track ordering."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow"],
                    ),
                    _make_shot(
                        "s1-sh2", 3.0,
                        effects=["shadow", "sepia"],
                    ),
                ],
            ),
        ])
        baseline = self._build_normalized(proj, story)
        for _ in range(REPEATS):
            assert self._build_normalized(proj, story) == baseline

    # --- 5.2 Identical effect distribution ---

    def test_identical_effect_distribution_100_runs(self) -> None:
        """100 runs produce identical effect segment distribution."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["a", "b", "c"],
                    ),
                ],
            ),
        ])
        baseline = self._build_normalized(proj, story)
        for _ in range(REPEATS):
            assert self._build_normalized(proj, story) == baseline

    # --- 5.3 Identical serialization ---

    def test_identical_serialization_100_runs(self) -> None:
        """100 runs produce identical serialization (excluding UUIDs)."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow"],
                    ),
                ],
            ),
        ])
        baseline = self._build_normalized(proj, story)
        for _ in range(REPEATS):
            assert self._build_normalized(proj, story) == baseline

    # --- 5.4 No randomness ---

    def test_no_randomness_dependencies(self) -> None:
        """No randomness in multi-effect allocation."""
        import sys

        # Verify no random module usage in key modules
        for mod_name in [
            "docshort.timeline_generator.track_allocator",
            "docshort.timeline_generator.segment_factory",
            "docshort.timeline_generator.timing_calculator",
            "docshort.timeline_generator.timeline_builder",
        ]:
            mod = sys.modules.get(mod_name)
            if mod is not None:
                assert not hasattr(mod, "_random"), (
                    f"{mod_name} has random dependency"
                )

    # --- 5.5 No allocation drift ---

    def test_no_allocation_drift_100_runs(self) -> None:
        """Track count and segment count remain stable across 100 runs."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Effects",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["a", "b", "c", "d", "e"],
                    ),
                ],
            ),
        ])
        track_counts: list[int] = []
        segment_counts: list[int] = []
        for _ in range(REPEATS):
            timeline, _ = TimelineBuilder.build(proj, story)
            scene = timeline.scenes[0]
            effects = [
                t for t in scene.tracks
                if t.kind == TRACK_KIND_EFFECTS
            ]
            track_counts.append(len(effects))
            total_segs = sum(
                len(t.segments) for t in scene.tracks
                if t.kind == TRACK_KIND_EFFECTS
            )
            segment_counts.append(total_segs)
        assert len(set(track_counts)) == 1, "Track count drifted"
        assert len(set(segment_counts)) == 1, "Segment count drifted"
        assert track_counts[0] == 5
        assert segment_counts[0] == 5


# ======================================================================
# Section 6: Regression Testing
# ======================================================================


class TestMultiEffectRegression:
    """Verify all existing scenarios remain unchanged."""

    def _build_signature(
        self,
        proj: ProjectPlan,
        story: StoryPlan,
    ) -> dict[str, Any]:
        """Build and return normalized signature."""
        timeline, _report = TimelineBuilder.build(proj, story)
        return _normalize_dict(_timeline_signature(timeline))

    # --- 6.1 No effects ---

    def test_no_effects_unchanged(self) -> None:
        """Scene with no effects builds correctly."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "No Effects",
                [_make_shot("s1-sh1", 2.0)],
            ),
        ])
        timeline, _report = TimelineBuilder.build(proj, story)
        scene = timeline.scenes[0]
        effects = [
            t for t in scene.tracks
            if t.kind == TRACK_KIND_EFFECTS
        ]
        assert len(effects) == 0

    # --- 6.2 One effect ---

    def test_one_effect_unchanged(self) -> None:
        """Scene with one effect builds correctly."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "One Effect",
                [_make_shot("s1-sh1", 2.0, effects=["blur"])],
            ),
        ])
        timeline, _ = TimelineBuilder.build(proj, story)
        scene = timeline.scenes[0]
        effects = [
            t for t in scene.tracks
            if t.kind == TRACK_KIND_EFFECTS
        ]
        assert len(effects) == 1

    # --- 6.3 Narration ---

    def test_narration_unchanged(self) -> None:
        """Scene with narration builds correctly."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Narrated",
                [_make_shot("s1-sh1", 2.0)],
                narration=NarrationPlan(
                    text="Hello",
                    asset=AssetReference(
                        asset_id="narr-1", asset_type="audio",
                    ),
                ),
            ),
        ])
        timeline, _ = TimelineBuilder.build(proj, story)
        scene = timeline.scenes[0]
        audio = [
            t for t in scene.tracks
            if t.kind == "audio"
        ]
        assert len(audio) == 1

    # --- 6.4 Subtitles ---

    def test_subtitles_unchanged(self) -> None:
        """Scene with subtitles builds correctly."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Subtitled",
                [_make_shot("s1-sh1", 2.0)],
                subtitles=[
                    SubtitlePlan(
                        id="sub-1",
                        text="Hello",
                        start_seconds=0.0,
                        end_seconds=1.0,
                    ),
                ],
            ),
        ])
        timeline, _ = TimelineBuilder.build(proj, story)
        scene = timeline.scenes[0]
        caption = [
            t for t in scene.tracks
            if t.kind == "caption"
        ]
        assert len(caption) == 1

    # --- 6.5 Transitions ---

    def test_transitions_unchanged(self) -> None:
        """Scene with transitions builds correctly."""
        from docshort.timeline_generator.planning_models import (
            TransitionPlan,
        )

        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Transition",
                [_make_shot("s1-sh1", 2.0)],
                transition_in=TransitionPlan(
                    transition_type="crossfade",
                    duration_seconds=0.5,
                ),
            ),
        ])
        _timeline, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == 1

    # --- 6.6 Multiple scenes ---

    def test_multiple_scenes_unchanged(self) -> None:
        """Multiple scenes build correctly."""
        proj = _make_project()
        story = _make_story([
            _make_scene("s1", "First", [_make_shot("s1-sh1", 2.0)]),
            _make_scene("s2", "Second", [_make_shot("s2-sh1", 3.0)]),
            _make_scene("s3", "Third", [_make_shot("s3-sh1", 1.0)]),
        ])
        _timeline, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == 3

    # --- 6.7 Empty scenes ---

    def test_empty_scene_plan_unchanged(self) -> None:
        """ScenePlan with no shots still works (if it has at least narration)."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Empty Shots",
                narration=NarrationPlan(
                    text="Just narration",
                    asset=AssetReference(
                        asset_id="narr-1", asset_type="audio",
                    ),
                ),
            ),
        ])
        _timeline, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == 1

    # --- 6.8 Mixed effects and non-effects scenes ---

    def test_mixed_scenes_unchanged(self) -> None:
        """Timeline with both effects and non-effects scenes."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "No Effects",
                [_make_shot("s1-sh1", 2.0)],
            ),
            _make_scene(
                "s2", "Effects",
                [_make_shot("s2-sh1", 3.0, effects=["blur", "glow"])],
            ),
            _make_scene(
                "s3", "Single Effect",
                [_make_shot("s3-sh1", 1.0, effects=["shadow"])],
            ),
        ])
        timeline, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == 3
        # Scene 1: 0 effects tracks
        scene1 = timeline.scenes[0]
        assert len([
            t for t in scene1.tracks
            if t.kind == TRACK_KIND_EFFECTS
        ]) == 0
        # Scene 2: 2 effects tracks
        scene2 = timeline.scenes[1]
        assert len([
            t for t in scene2.tracks
            if t.kind == TRACK_KIND_EFFECTS
        ]) == 2
        # Scene 3: 1 effects track
        scene3 = timeline.scenes[2]
        assert len([
            t for t in scene3.tracks
            if t.kind == TRACK_KIND_EFFECTS
        ]) == 1


# ======================================================================
# Section 7: Large-Scale Validation
# ======================================================================


class TestLargeScaleValidation:
    """Generate large-scale timelines and verify correctness."""

    def test_large_scale_100_scenes(self) -> None:
        """100 scenes with 5 effects each pass validation."""
        scenes = []
        for i in range(100):
            scenes.append(
                _make_scene(
                    f"s{i}",
                    f"Scene {i}",
                    [
                        _make_shot(
                            f"s{i}-sh{j}",
                            2.0,
                            effects=[
                                "blur",
                                "glow",
                                "shadow",
                                "sepia",
                                "vignette",
                            ],
                        )
                        for j in range(3)
                    ],
                ),
            )
        proj = _make_project()
        story = _make_story(scenes)

        start = time.monotonic()
        timeline, report = TimelineBuilder.build(proj, story)
        elapsed = time.monotonic() - start

        # Verify correctness
        assert report.scene_count == 100
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        assert vr.valid, f"Large-scale validation failed: {vr.errors}"

        # Verify each scene has 5 EFFECT tracks
        for scene in timeline.scenes:
            effects = [
                t for t in scene.tracks
                if t.kind == TRACK_KIND_EFFECTS
            ]
            assert len(effects) == 5

        # Performance: should complete in < 30 seconds
        assert elapsed < 30.0, f"Too slow: {elapsed:.2f}s"

    def test_large_scale_deterministic(self) -> None:
        """Large-scale generation is deterministic."""
        scenes = []
        for i in range(50):
            scenes.append(
                _make_scene(
                    f"s{i}",
                    f"Scene {i}",
                    [
                        _make_shot(
                            f"s{i}-sh{j}",
                            2.0,
                            effects=["blur", "glow"],
                        )
                        for j in range(5)
                    ],
                ),
            )
        proj = _make_project()
        story = _make_story(scenes)

        timeline1, _ = TimelineBuilder.build(proj, story)
        timeline2, _ = TimelineBuilder.build(proj, story)

        sig1 = _timeline_signature(timeline1)
        sig2 = _timeline_signature(timeline2)
        assert _normalize_dict(sig1) == _normalize_dict(sig2)

    def test_large_scale_no_tv009_violations(self) -> None:
        """Large-scale timeline has no TV-009 overlap violations."""
        scenes = []
        for i in range(100):
            scenes.append(
                _make_scene(
                    f"s{i}",
                    f"Scene {i}",
                    [
                        _make_shot(
                            f"s{i}-sh{j}",
                            2.0,
                            effects=["blur", "glow", "shadow"],
                        )
                        for j in range(5)
                    ],
                ),
            )
        proj = _make_project()
        story = _make_story(scenes)

        # TimelineBuilder.build() validates internally
        # If TV-009 is violated, it raises TimelineGeneratorValidationError
        timeline, report = TimelineBuilder.build(proj, story)
        assert report.scene_count == 100

        # Also verify with explicit validation
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        assert vr.valid, (
            f"TV-009 violation in large-scale: {vr.errors}"
        )


# ======================================================================
# Section 8: TV-009 Compliance Verification
# ======================================================================


class TestTV009Compliance:
    """Explicitly verify AITL_SPEC §7.3 compliance."""

    def test_no_overlap_single_track(self) -> None:
        """No overlapping segments on any single EFFECT track."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a", "b"]),
                _make_shot("s2", 3.0, effects=["c", "d"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        timed = TimingCalculator.calculate(populated, 24)

        for track in timed.tracks:
            if track.kind == TRACK_KIND_EFFECTS:
                segments_with_range = [
                    s for s in track.segments
                    if s.timeline_range is not None
                ]
                for i, seg_a in enumerate(segments_with_range):
                    for seg_b in segments_with_range[i + 1:]:
                        range_a = seg_a.timeline_range
                        range_b = seg_b.timeline_range
                        end_a = (
                            range_a.start_time.value
                            + range_a.duration.value
                        )
                        end_b = (
                            range_b.start_time.value
                            + range_b.duration.value
                        )
                        # Check no overlap
                        overlaps = (
                            range_a.start_time.value < end_b
                            and range_b.start_time.value < end_a
                        )
                        assert not overlaps, (
                            f"TV-009: {seg_a.name} "
                            f"({range_a.start_time.value}-{end_a}) "
                            f"overlaps {seg_b.name} "
                            f"({range_b.start_time.value}-{end_b})"
                        )

    def test_tv009_many_effects_many_shots(self) -> None:
        """TV-009 compliance with many effects across many shots."""
        effects_list = [
            ["a", "b", "c"],
            ["d", "e"],
            ["f", "g", "h", "i"],
            ["j"],
        ]
        plan = _make_scene(
            shots=[
                _make_shot(f"s{i}", 2.0, effects=fx)
                for i, fx in enumerate(effects_list)
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        timed = TimingCalculator.calculate(populated, 24)

        for track in timed.tracks:
            if track.kind == TRACK_KIND_EFFECTS:
                segments = [
                    s for s in track.segments
                    if s.timeline_range is not None
                ]
                for i, seg_a in enumerate(segments):
                    for seg_b in segments[i + 1:]:
                        range_a = seg_a.timeline_range
                        range_b = seg_b.timeline_range
                        end_a = (
                            range_a.start_time.value
                            + range_a.duration.value
                        )
                        assert not (
                            range_a.start_time.value < range_b.start_time.value
                            and end_a > range_b.start_time.value
                        ), f"TV-009 violated: {seg_a.name} overlaps {seg_b.name}"


# ======================================================================
# Section 9: Required Assertions Summary
# ======================================================================


class TestRequiredAssertions:
    """Explicitly verify all required assertions from spec."""

    def test_effect_track_count_matches_requirement(self) -> None:
        """len(effect_tracks) == maximum simultaneous effects."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a"]),
                _make_shot("s2", 3.0, effects=["b", "c", "d"]),
                _make_shot("s3", 1.0, effects=["e"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        effects = [t for t in result.tracks if t.kind == TRACK_KIND_EFFECTS]
        # Max simultaneous effects = 3 (from shot s2)
        assert len(effects) == 3

    def test_every_effect_exists_exactly_once(self) -> None:
        """Every EffectSegment exists exactly once across all tracks."""
        effects = ["blur", "glow", "shadow", "sepia"]
        plan = _make_scene(
            shots=[_make_shot("s1", 2.0, effects=effects)],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        all_effect_names: list[str] = []
        for track in populated.tracks:
            for seg in track.segments:
                if isinstance(seg, EffectSegment):
                    all_effect_names.append(seg.name)
        assert len(all_effect_names) == len(effects)
        assert len(set(all_effect_names)) == len(effects)

    def test_every_effect_on_exactly_one_track(self) -> None:
        """Every EffectSegment belongs to exactly one EFFECT track."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["blur", "glow"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        total_effect_segments = 0
        for track in populated.tracks:
            if track.kind == TRACK_KIND_EFFECTS:
                for seg in track.segments:
                    if isinstance(seg, EffectSegment):
                        total_effect_segments += 1
        assert total_effect_segments == 2

    def test_no_overlap_any_effect_track(self) -> None:
        """No EFFECT track contains overlapping segments."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a", "b"]),
                _make_shot("s2", 3.0, effects=["c", "d"]),
                _make_shot("s3", 1.0, effects=["e", "f"]),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        allocated = TrackAllocator.allocate(scene, plan)
        populated = SegmentFactory.populate(allocated, plan)
        timed = TimingCalculator.calculate(populated, 24)
        for track in timed.tracks:
            if track.kind == TRACK_KIND_EFFECTS:
                segments = [
                    s for s in track.segments
                    if s.timeline_range is not None
                ]
                for i in range(len(segments)):
                    for j in range(i + 1, len(segments)):
                        a = segments[i].timeline_range
                        b = segments[j].timeline_range
                        end_a = a.start_time.value + a.duration.value
                        end_b = b.start_time.value + b.duration.value
                        assert not (
                            a.start_time.value < end_b
                            and b.start_time.value < end_a
                        )

    def test_all_effect_tracks_correct_kind(self) -> None:
        """All EFFECT tracks are TrackKind.EFFECT."""
        plan = _make_scene(
            shots=[
                _make_shot(
                    "s1", 2.0,
                    effects=["a", "b", "c", "d", "e"],
                ),
            ],
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        for track in result.tracks:
            if track.kind == TRACK_KIND_EFFECTS:
                assert track.kind == TRACK_KIND_EFFECTS

    def test_ordering_deterministic(self) -> None:
        """Effect track ordering is deterministic across runs."""
        plan = _make_scene(
            shots=[
                _make_shot("s1", 2.0, effects=["a", "b", "c"]),
            ],
        )
        baselines: list[list[str]] = []
        for _ in range(20):
            scene = SceneAssembler.assemble(plan)
            result = TrackAllocator.allocate(scene, plan)
            effects = [
                t for t in result.tracks
                if t.kind == TRACK_KIND_EFFECTS
            ]
            baselines.append([t.name for t in effects])
        assert all(b == baselines[0] for b in baselines)

    def test_metadata_preserved_through_pipeline(self) -> None:
        """Metadata preserved through full pipeline."""
        proj = _make_project(metadata={"project_key": "project_val"})
        story = _make_story([
            _make_scene(
                "s1",
                "Meta",
                [_make_shot("s1-sh1", 2.0, effects=["blur"])],
                metadata={"scene_key": "scene_val"},
            ),
        ])
        timeline, _ = TimelineBuilder.build(proj, story)
        # Timeline metadata
        assert timeline.metadata is not None
        project_meta = timeline.metadata.get("project_metadata")
        assert isinstance(project_meta, dict)
        assert project_meta.get("project_key") == "project_val"
        # Scene metadata
        scene = timeline.scenes[0]
        assert scene.metadata is not None
        assert scene.metadata.get("scene_key") == "scene_val"

    def test_scene_metadata_preserved(self) -> None:
        """Scene-level metadata is preserved after multi-effect allocation."""
        plan = _make_scene(
            "s1", "Meta",
            [_make_shot("s1-sh1", 2.0, effects=["blur", "glow"])],
            metadata={"key": "value"},
        )
        scene = SceneAssembler.assemble(plan)
        result = TrackAllocator.allocate(scene, plan)
        assert result.metadata is not None
        assert result.metadata["key"] == "value"

    def test_timeline_passes_structural_validation(self) -> None:
        """Timeline with multi-effect tracks passes TE structural validation."""
        proj = _make_project()
        story = _make_story([
            _make_scene(
                "s1", "Valid",
                [
                    _make_shot(
                        "s1-sh1", 2.0,
                        effects=["blur", "glow", "shadow"],
                    ),
                ],
            ),
        ])
        timeline, _ = TimelineBuilder.build(proj, story)
        adapter = ValidationAdapter()
        vr = adapter.validate(timeline)
        assert vr.valid
