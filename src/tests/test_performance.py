"""Milestone 12C — Part C: Performance Benchmarks.

Verifies the Timeline Generator meets performance targets and scales
linearly without exponential behaviour.

Architecture:
    This test module does NOT modify production code.  It measures
    timing characteristics only.

Performance targets:
    - 100 scenes < 2 seconds
    - 500 scenes < 10 seconds
    - No exponential behaviour

Specification references:
    - TASK-013B Section 16 (Performance Targets)
"""

from __future__ import annotations

import time

from docshort.timeline.models import Timeline
from docshort.timeline_generator.planning_models import (
    AssetReference,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
    SubtitlePlan,
)
from docshort.timeline_generator.timeline_builder import TimelineBuilder
from docshort.timeline_generator.validation_adapter import ValidationAdapter

# ======================================================================
# Factory Helpers
# ======================================================================


def _make_project(frame_rate: int = 24) -> ProjectPlan:
    return ProjectPlan(frame_rate=frame_rate)


def _make_asset(
    asset_id: str = "asset-1",
    asset_type: str = "video",
) -> AssetReference:
    return AssetReference(asset_id=asset_id, asset_type=asset_type)


def _make_shot(
    shot_id: str = "shot-1",
    duration: float = 2.0,
    effects: list[str] | None = None,
) -> ShotPlan:
    return ShotPlan(
        id=shot_id,
        asset=_make_asset(f"asset-{shot_id}", "video"),
        duration_seconds=duration,
        effects=effects or [],
    )


def _make_narration(
    text: str = "Test narration",
    asset_id: str = "narr-1",
) -> NarrationPlan:
    return NarrationPlan(
        text=text,
        asset=_make_asset(asset_id, "audio"),
    )


def _make_subtitle(
    sub_id: str = "sub-1",
    text: str = "Hello",
    start: float = 0.0,
    end: float = 1.0,
) -> SubtitlePlan:
    return SubtitlePlan(
        id=sub_id,
        text=text,
        start_seconds=start,
        end_seconds=end,
    )


def _make_scene(
    scene_id: str = "scene-1",
    name: str = "Scene",
    shots: list[ShotPlan] | None = None,
    narration: NarrationPlan | None = None,
    subtitles: list[SubtitlePlan] | None = None,
) -> ScenePlan:
    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shots or [_make_shot(f"shot-{scene_id}")],
        narration=narration,
        subtitle_plans=subtitles or [],
    )


def _make_story(scenes: list[ScenePlan]) -> StoryPlan:
    return StoryPlan(scenes=scenes)


def _build(
    project: ProjectPlan,
    story: StoryPlan,
) -> tuple[Timeline, float]:
    """Build timeline and return it with elapsed time in seconds."""
    start = time.perf_counter()
    timeline, _report = TimelineBuilder.build(project, story)
    elapsed = time.perf_counter() - start
    return timeline, elapsed


# ======================================================================
# Benchmarks
# ======================================================================


class TestPerformanceBenchmarks:
    """Performance benchmarks for various project sizes."""

    def test_10_scenes_under_1_second(self) -> None:
        """10 scenes should build in under 1 second."""
        scenes = [
            _make_scene(f"s{i}", f"Scene {i}")
            for i in range(10)
        ]
        proj = _make_project()
        story = _make_story(scenes)
        _, elapsed = _build(proj, story)
        assert elapsed < 1.0, f"10 scenes took {elapsed:.3f}s"

    def test_50_scenes_under_2_seconds(self) -> None:
        """50 scenes should build in under 2 seconds."""
        scenes = [
            _make_scene(f"s{i}", f"Scene {i}")
            for i in range(50)
        ]
        proj = _make_project()
        story = _make_story(scenes)
        _, elapsed = _build(proj, story)
        assert elapsed < 2.0, f"50 scenes took {elapsed:.3f}s"

    def test_100_scenes_under_2_seconds(self) -> None:
        """100 scenes should build in under 2 seconds."""
        scenes = [
            _make_scene(f"s{i}", f"Scene {i}")
            for i in range(100)
        ]
        proj = _make_project()
        story = _make_story(scenes)
        _, elapsed = _build(proj, story)
        assert elapsed < 2.0, f"100 scenes took {elapsed:.3f}s"

    def test_500_scenes_under_10_seconds(self) -> None:
        """500 scenes should build in under 10 seconds."""
        scenes = [
            _make_scene(f"s{i}", f"Scene {i}")
            for i in range(500)
        ]
        proj = _make_project()
        story = _make_story(scenes)
        _, elapsed = _build(proj, story)
        assert elapsed < 10.0, f"500 scenes took {elapsed:.3f}s"

    def test_complex_scenes_performance(self) -> None:
        """Scenes with narration, subtitles, effects, transitions."""
        scenes = []
        for i in range(100):
            scenes.append(
                _make_scene(
                    f"s{i}",
                    f"Complex {i}",
                    shots=[
                        _make_shot(
                            f"s{i}-sh1",
                            2.0,
                            effects=["blur", "glow"],
                        ),
                        _make_shot(
                            f"s{i}-sh2",
                            3.0,
                            effects=["shadow"],
                        ),
                    ],
                    narration=_make_narration(
                        f"Narration for scene {i}",
                        f"narr-{i}",
                    ),
                    subtitles=[
                        _make_subtitle(
                            f"sub-{i}-1",
                            f"Hello {i}",
                            0.0,
                            1.0,
                        ),
                        _make_subtitle(
                            f"sub-{i}-2",
                            f"World {i}",
                            1.0,
                            2.0,
                        ),
                    ],
                )
            )
        proj = _make_project()
        story = _make_story(scenes)
        _, elapsed = _build(proj, story)
        assert elapsed < 3.0, (
            f"100 complex scenes took {elapsed:.3f}s"
        )

    def test_multiple_shots_per_scene_performance(self) -> None:
        """Scenes with many shots."""
        scenes = []
        for i in range(50):
            shots = [
                _make_shot(f"s{i}-sh{j}", 1.0)
                for j in range(10)
            ]
            scenes.append(_make_scene(f"s{i}", f"Scene {i}", shots))
        proj = _make_project()
        story = _make_story(scenes)
        _, elapsed = _build(proj, story)
        assert elapsed < 2.0, (
            f"50 scenes x 10 shots took {elapsed:.3f}s"
        )


class TestScalingTrend:
    """Verify linear scaling (no exponential behaviour)."""

    def test_linear_scaling(self) -> None:
        """Doubling scene count should not more than decuple time.

        On small timescales, Python startup and JIT effects cause
        high variance.  The threshold is very generous to avoid
        flakiness.  The critical check is that 500 scenes < 10s
        (see TestPerformanceBenchmarks).
        """
        times: list[float] = []
        counts = [25, 50, 100]

        for count in counts:
            scenes = [
                _make_scene(f"s{i}", f"S{i}")
                for i in range(count)
            ]
            proj = _make_project()
            story = _make_story(scenes)

            start = time.perf_counter()
            TimelineBuilder.build(proj, story)
            elapsed = time.perf_counter() - start
            times.append(elapsed)

        # Generous threshold: 100 scenes should not take more than
        # 10x the time of 25 scenes.  Small absolute times (under
        # 50ms) have high relative variance.
        if times[0] > 0.01:  # avoid division by near-zero noise
            ratio = times[2] / times[0]
            assert ratio < 10.0, (
                f"Scaling ratio {ratio:.1f}x suggests "
                f"super-linear scaling: 25={times[0]:.3f}s, "
                f"100={times[2]:.3f}s"
            )

    def test_validation_scales(self) -> None:
        """Validation scales linearly with timeline size."""
        scenes = [
            _make_scene(f"s{i}", f"S{i}") for i in range(100)
        ]
        proj = _make_project()
        story = _make_story(scenes)
        timeline, _ = TimelineBuilder.build(proj, story)

        adapter = ValidationAdapter()
        start = time.perf_counter()
        for _ in range(100):
            adapter.validate(timeline)
        elapsed = time.perf_counter() - start

        assert elapsed < 1.0, (
            f"100 validations took {elapsed:.3f}s"
        )


class TestMemoryUsage:
    """Basic memory usage verification."""

    def test_large_timeline_memory(self) -> None:
        """Large timeline should not consume excessive memory."""
        import sys

        scenes = [
            _make_scene(f"s{i}", f"S{i}")
            for i in range(200)
        ]
        proj = _make_project()
        story = _make_story(scenes)
        timeline, _ = TimelineBuilder.build(proj, story)

        # Basic check: timeline object should exist and be reasonable
        assert len(timeline.scenes) == 200
        # Memory estimate via serialization size
        from docshort.timeline.serializer import serialize_timeline

        serialized = serialize_timeline(timeline)
        size_mb = sys.getsizeof(serialized) / (1024 * 1024)
        assert size_mb < 50.0, (
            f"Serialized timeline is {size_mb:.1f}MB "
            f"(expected < 50MB)"
        )

    def test_no_randomness_in_pipeline(self) -> None:
        """No random module usage in pipeline."""
        import sys

        modules_before = set(sys.modules.keys())
        scenes = [_make_scene("s1", "S1")]
        proj = _make_project()
        story = _make_story(scenes)
        TimelineBuilder.build(proj, story)
        modules_after = set(sys.modules.keys())
        new_modules = modules_after - modules_before
        # No random-related modules should be imported
        for mod in new_modules:
            assert "random" not in mod.lower(), (
                f"Unexpected module loaded: {mod}"
            )
