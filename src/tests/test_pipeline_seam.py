"""Integration test verifying the full pipeline seam.

Tests that real WorkflowEngine, AIDirector, ScriptGenerator,
ScenePlanner, and TimelineGenerator modules wire together correctly
through a stub LLM provider.

This test does NOT contact any LLM, render video, call FFmpeg, or
duplicate existing unit tests.  It exercises one end-to-end path:
production objects with a stub provider.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

from docshort.ai_director import AIDirector
from docshort.assets.search.models import AssetSearchResult
from docshort.assets.types import AssetType
from docshort.config.models import Config
from docshort.planner import ScenePlanner
from docshort.script_generator import ScriptGenerator
from docshort.timeline.models import MusicClip
from docshort.timeline_generator import TimelineGenerator
from docshort.workflow import WorkflowEngine, WorkflowRequest
from docshort.workflow.models import WorkflowStatus

# ============================================================================
# Canned LLM responses — match formats expected by ResponseParsers
# ============================================================================

_VALID_SCRIPT_RESPONSE: str = (
    "Title: Test Documentary\n"
    "\n"
    "Scene 1: Opening\n"
    "Narration: Welcome to this documentary about AI.\n"
    "Visual: Aerial view of a city skyline at dawn.\n"
    "Duration: 15 seconds\n"
    "\n"
    "Scene 2: Investigation\n"
    "Narration: Researchers are working on new algorithms.\n"
    "Visual: Laboratory with scientists at workstations.\n"
    "Duration: 20 seconds\n"
)

_VALID_SCENE_RESPONSE: dict = {
    "title": "Test Story",
    "scenes": [
        {
            "name": "Opening",
            "narration": {"text": "Welcome to our documentary.", "volume": 1.0},
            "shot_plans": [
                {
                    "duration_seconds": 5.0,
                    "visual_description": "Aerial shot of mountains.",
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
                    "text": "Welcome.",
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
            "timing_target_seconds": 10.0,
        },
    ],
}


# ============================================================================
# Stub provider — replaces LLM (the one unavoidable external dep)
# ============================================================================


class _StubLLMProvider:
    """Stub LLM provider returning canned responses.

    First call returns the script response, subsequent calls return
    the scene response (JSON).  This matches the order in which the
    pipeline consumes them: ScriptGenerator → ScenePlanner.
    """

    def __init__(self) -> None:
        self._call_count = 0

    def generate(self, prompt: str) -> str:
        self._call_count += 1
        if self._call_count == 1:
            return _VALID_SCRIPT_RESPONSE
        return json.dumps(_VALID_SCENE_RESPONSE)


# ============================================================================
# Helpers
# ============================================================================


def _make_mock_asset_manager() -> MagicMock:
    """Return a mock AssetManager that passes asset validation.

    The AIDirector creates placeholder asset references for narration
    during the model conversion step.  The mock registry returns a
    valid-looking entry for any asset ID so that
    ``_validate_asset_references`` passes.
    """
    manager = MagicMock()
    registry = MagicMock()
    manager.registry = registry

    def _lookup(_asset_id: str) -> MagicMock:
        entry = MagicMock()
        entry.status = "READY"
        return entry

    registry.get = _lookup
    return manager


def _make_engine() -> WorkflowEngine:
    """Build a fully-wired real pipeline with a stub provider."""
    provider = _StubLLMProvider()
    script_gen = ScriptGenerator(provider=provider)
    scene_planner = ScenePlanner(provider=provider)
    timeline_gen = TimelineGenerator(
        asset_manager=_make_mock_asset_manager(),
        config=Config(),
    )
    director = AIDirector(
        script_generator=script_gen,
        scene_planner=scene_planner,
        timeline_generator=timeline_gen,
    )
    return WorkflowEngine(ai_director=director)


# ------------------------------------------------------------------
# Music-enabled pipeline (TASK-041 M6)
# ------------------------------------------------------------------


class _FakeMusicSearch:
    """Search service fake returning one deterministic music track."""

    def __init__(self) -> None:
        self.results = [
            AssetSearchResult(
                id="e2e-music-1",
                provider="freesound",
                type=AssetType.MUSIC,
                url="https://cdn.freesound.org/previews/e2e/1-hq.mp3",
                duration=30.0,
                license="CC0",
            )
        ]

    def search(self, query: Any) -> list[AssetSearchResult]:
        return self.results


class _SeamAsset:
    def __init__(self, asset_id: str, status: str = "READY") -> None:
        self.id = asset_id
        self.status = status


class _SeamRegistry:
    def __init__(self, assets: dict[str, _SeamAsset]) -> None:
        self._assets = assets

    def get(self, asset_id: str) -> _SeamAsset:
        # Any pre-existing placeholder reference passes validation,
        # matching _make_mock_asset_manager() above.
        return _SeamAsset(asset_id)


class _MusicAssetManager:
    """Fake manager that registers music assets and passes validation."""

    def __init__(self) -> None:
        self.assets: dict[str, _SeamAsset] = {}

    @property
    def registry(self) -> _SeamRegistry:
        return _SeamRegistry(self.assets)

    def find_asset(self, asset_id: str, by: str = "id") -> _SeamAsset | None:
        return self.assets.get(asset_id)

    def register_asset(
        self,
        uri: str,
        *,
        source_uri: str | None = None,
        owner: Any = None,
        provider: str | None = None,
        generator: str | None = None,
        asset_id: str | None = None,
    ) -> _SeamAsset:
        assert asset_id is not None
        asset = _SeamAsset(asset_id)
        self.assets[asset_id] = asset
        return asset


# ============================================================================
# Tests
# ============================================================================


class TestPipelineSeam:
    """End-to-end pipeline seam verification."""

    def test_full_pipeline_completes(self) -> None:
        """The full pipeline completes successfully with real modules."""
        engine = _make_engine()
        request = WorkflowRequest(
            project_id="test-seam-001",
            prompt="Create a documentary about AI.",
        )

        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        assert result.director_result is not None
        assert result.director_result.status.value == "completed"
        assert result.director_result.script_result is not None
        assert result.director_result.scene_result is not None
        assert result.director_result.timeline_result is not None
        assert len(result.stages_completed) >= 3

    def test_all_stages_recorded(self) -> None:
        """The result records all expected pipeline stages."""
        engine = _make_engine()
        request = WorkflowRequest(
            project_id="test-seam-002",
            prompt="Create a documentary about space.",
        )

        result = engine.execute(request)

        stage_names = [s.value for s in result.stages_completed]
        assert "validation" in stage_names
        assert "ai_director" in stage_names
        assert "finalizing" in stage_names

    def test_data_transforms_through_pipeline(self) -> None:
        """Data is correctly transformed at each seam."""
        engine = _make_engine()
        request = WorkflowRequest(
            project_id="test-seam-003",
            prompt="Create a documentary about AI.",
            metadata={"origin": "seam-test"},
        )

        result = engine.execute(request)
        dr = result.director_result
        assert dr is not None

        # Script generation produced content
        script = dr.script_result.script
        assert script
        assert "Test Documentary" in script.title
        assert len(script.scenes) == 2

        # Scene planning produced a story
        scene = dr.scene_result.story_plan
        assert scene
        assert len(scene.scenes) >= 1

        # Timeline generation produced timeline data
        timeline = dr.timeline_result.timeline
        assert timeline

    def test_pipeline_with_music_produces_music_clip(self) -> None:
        """A music search service yields a MusicClip in the timeline.

        Exercises the full TASK-041 seam: WorkflowEngine → AIDirector
        → TimelineGenerator (music step) → MusicClip on an audio track.
        """
        provider = _StubLLMProvider()
        script_gen = ScriptGenerator(provider=provider)
        scene_planner = ScenePlanner(provider=provider)
        timeline_gen = TimelineGenerator(
            asset_manager=_MusicAssetManager(),
            config=Config(),
            music_search_service=_FakeMusicSearch(),
        )
        director = AIDirector(
            script_generator=script_gen,
            scene_planner=scene_planner,
            timeline_generator=timeline_gen,
        )
        engine = WorkflowEngine(ai_director=director)

        request = WorkflowRequest(
            project_id="test-seam-music-001",
            prompt="Create a documentary about AI.",
        )

        result = engine.execute(request)

        assert result.status == WorkflowStatus.COMPLETED
        dr = result.director_result
        assert dr is not None and dr.timeline_result is not None

        timeline = dr.timeline_result.timeline
        music_clips = [
            clip
            for scene in timeline.scenes
            for track in scene.tracks
            for clip in track.segments
            if isinstance(clip, MusicClip)
        ]
        assert len(music_clips) >= 1
        assert music_clips[0].asset_id.startswith("music-")

    def test_pipeline_without_music_has_no_music_clip(self) -> None:
        """Without a music search service the timeline is narration-only."""
        engine = _make_engine()
        request = WorkflowRequest(
            project_id="test-seam-nomusic-001",
            prompt="Create a documentary about AI.",
        )

        result = engine.execute(request)

        dr = result.director_result
        assert dr is not None and dr.timeline_result is not None
        timeline = dr.timeline_result.timeline
        music_clips = [
            clip
            for scene in timeline.scenes
            for track in scene.tracks
            for clip in track.segments
            if isinstance(clip, MusicClip)
        ]
        assert music_clips == []

    def test_deterministic_on_identical_inputs(self) -> None:
        """Same inputs produce the same script and scene IDs."""
        request = WorkflowRequest(
            project_id="test-seam-004",
            prompt="Create a documentary about AI.",
        )

        # Fresh engine per run so the stub provider starts at 0 each time
        r1 = _make_engine().execute(request)
        r2 = _make_engine().execute(request)

        d1 = r1.director_result
        d2 = r2.director_result
        assert d1 is not None and d2 is not None
        assert d1.script_result is not None and d2.script_result is not None
        assert d1.scene_result is not None and d2.scene_result is not None

        # Script IDs match (deterministic from prompt)
        assert d1.script_result.script.id == d2.script_result.script.id

        # Scene plan IDs match
        scenes1 = d1.scene_result.story_plan.scenes
        scenes2 = d2.scene_result.story_plan.scenes
        for s1, s2 in zip(scenes1, scenes2, strict=True):
            assert s1.id == s2.id

    def test_metadata_preserved(self) -> None:
        """Request metadata is preserved through the pipeline.

        The WorkflowEngine's success result does not carry top-level
        metadata (design gap in Milestone 2).  Instead, metadata flows
        into the script result's metadata dict.
        """
        engine = _make_engine()
        meta = {"env": "test", "run": "seam-005"}
        request = WorkflowRequest(
            project_id="test-seam-005",
            prompt="Create a documentary.",
            metadata=meta,
        )

        result = engine.execute(request)
        dr = result.director_result
        assert dr is not None
        assert dr.script_result is not None

        # Script-generation metadata is a merge of pipeline defaults + user metadata
        script_meta = dr.script_result.metadata or {}
        assert script_meta.get("env") == "test"
        assert script_meta.get("run") == "seam-005"
