"""TimelineGenerator music integration tests (TASK-041, M4).

Covers:
    ✓ generate() attaches a MusicClip when a music search service is
      configured
    ✓ generate() stays narration-only without a music search service
    ✓ unresolved music references fail generation
    ✓ preview() counts music segments, tracks, and track kinds
    ✓ cache keys differ when music search is enabled
"""

from __future__ import annotations

from typing import Any

from docshort.assets.search.models import AssetSearchResult
from docshort.assets.types import AssetType
from docshort.cache import Cache
from docshort.timeline.models import MusicClip
from docshort.timeline_generator.exceptions import TimelineGeneratorAssetError
from docshort.timeline_generator.generator import TimelineGenerator
from docshort.timeline_generator.planning_models import (
    AssetReference,
    MusicPlan,
    NarrationPlan,
    ProjectPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
)

# ======================================================================
# Fakes (same shape as test_music_step.py)
# ======================================================================

_MUSIC_URL = "https://cdn.freesound.org/previews/1/123_456-hq.mp3"


class _FakeAsset:
    def __init__(self, asset_id: str, status: str = "READY") -> None:
        self.id = asset_id
        self.status = status


class _FakeRegistry:
    def __init__(self, assets: dict[str, _FakeAsset]) -> None:
        self._assets = assets

    def get(self, asset_id: str) -> _FakeAsset | None:
        return self._assets.get(asset_id)


class _FakeAssetManager:
    def __init__(self, assets: dict[str, _FakeAsset] | None = None) -> None:
        self.assets: dict[str, _FakeAsset] = assets if assets is not None else {}
        self.registered_uris: list[str] = []

    @property
    def registry(self) -> _FakeRegistry:
        return _FakeRegistry(self.assets)

    def find_asset(self, asset_id: str, by: str = "id") -> _FakeAsset | None:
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
    ) -> _FakeAsset:
        assert asset_id is not None
        self.registered_uris.append(uri)
        asset = _FakeAsset(asset_id)
        self.assets[asset_id] = asset
        return asset


class _FakeMusicSearch:
    def __init__(self, results: list[AssetSearchResult] | None = None) -> None:
        self.results = results if results is not None else []

    def search(self, query: Any) -> list[AssetSearchResult]:
        return self.results


# ======================================================================
# Helpers
# ======================================================================


def _result() -> AssetSearchResult:
    return AssetSearchResult(
        id="123",
        provider="freesound",
        type=AssetType.MUSIC,
        url=_MUSIC_URL,
        duration=30.0,
        license="CC0",
    )


def _project() -> ProjectPlan:
    return ProjectPlan(frame_rate=24)


def _scene(music: MusicPlan | None = None) -> ScenePlan:
    return ScenePlan(
        id="scene-1",
        name="Forest Dawn",
        shot_plans=[
            ShotPlan(
                id="shot-1",
                asset=AssetReference(asset_id="asset-shot-1", asset_type="video"),
                duration_seconds=5.0,
            )
        ],
        narration=NarrationPlan(
            text="The forest wakes.",
            asset=AssetReference(asset_id="narration-1", asset_type="audio"),
        ),
        music=music,
    )


def _story() -> StoryPlan:
    return StoryPlan(scenes=[_scene()], title="Test")


def _manager() -> _FakeAssetManager:
    return _FakeAssetManager(
        {
            "asset-shot-1": _FakeAsset("asset-shot-1"),
            "narration-1": _FakeAsset("narration-1"),
        }
    )


def _clips(timeline: Any) -> list[Any]:
    """Collect all segments across all scenes and tracks of a Timeline."""
    clips: list[Any] = []
    for scene in timeline.scenes:
        for track in scene.tracks:
            clips.extend(track.segments)
    return clips


# ======================================================================
# Tests
# ======================================================================


class TestGenerateMusic:
    """generate() attaches background music when a service is present."""

    def test_generate_attaches_music_clip(self) -> None:
        manager = _manager()
        search = _FakeMusicSearch(results=[_result()])
        gen = TimelineGenerator(
            asset_manager=manager,
            config=_project(),  # type: ignore[arg-type]
            music_search_service=search,
        )

        result = gen.generate(_project(), _story())

        music_clips = [c for c in _clips(result.timeline) if isinstance(c, MusicClip)]
        assert len(music_clips) == 1
        assert music_clips[0].asset_id.startswith("music-")
        # The music asset was registered through the Asset Manager.
        assert any(uri.startswith("remote://") for uri in manager.registered_uris)
        assert result.report is not None

    def test_generate_without_service_stays_narration_only(self) -> None:
        manager = _manager()
        gen = TimelineGenerator(asset_manager=manager, config=_project())  # type: ignore[arg-type]

        result = gen.generate(_project(), _story())

        assert not [c for c in _clips(result.timeline) if isinstance(c, MusicClip)]

    def test_generate_missing_music_asset_fails(self) -> None:
        manager = _manager()
        gen = TimelineGenerator(asset_manager=manager, config=_project())  # type: ignore[arg-type]
        story = StoryPlan(
            scenes=[
                _scene(
                    music=MusicPlan(
                        query="x",
                        asset=AssetReference(asset_id="music-missing", asset_type="music"),
                    )
                )
            ]
        )

        try:
            gen.generate(_project(), story)
        except TimelineGeneratorAssetError as exc:
            assert exc.asset_id == "music-missing"
        else:
            raise AssertionError("Expected TimelineGeneratorAssetError")

    def test_generate_with_service_and_explicit_music_keeps_it(self) -> None:
        """A pre-resolved MusicPlan is kept even when a service exists."""
        manager = _manager()
        explicit = _FakeAsset("music-explicit")
        manager.assets["music-explicit"] = explicit
        search = _FakeMusicSearch(results=[_result()])
        gen = TimelineGenerator(
            asset_manager=manager,
            config=_project(),  # type: ignore[arg-type]
            music_search_service=search,
        )
        story = StoryPlan(
            scenes=[
                _scene(
                    music=MusicPlan(
                        query="existing",
                        asset=AssetReference(asset_id="music-explicit", asset_type="music"),
                    )
                )
            ]
        )

        result = gen.generate(_project(), story)

        music_clips = [c for c in _clips(result.timeline) if isinstance(c, MusicClip)]
        assert len(music_clips) == 1
        assert music_clips[0].asset_id == "music-explicit"


class TestPreviewMusic:
    """preview() reflects music tracks and segments."""

    def test_preview_counts_music(self) -> None:
        manager = _manager()
        gen = TimelineGenerator(asset_manager=manager, config=_project())  # type: ignore[arg-type]
        story = StoryPlan(
            scenes=[
                _scene(
                    music=MusicPlan(
                        query="x",
                        asset=AssetReference(asset_id="music-1", asset_type="music"),
                    )
                )
            ]
        )

        preview = gen.preview(_project(), story)

        assert preview.scenes[0].estimated_segment_count == 3  # shot + narration + music
        assert preview.scenes[0].estimated_track_count == 3  # video + narration + music
        assert "audio" in preview.estimated_track_kinds


class TestCacheKeyMusic:
    """Music state participates in the generation cache key."""

    def test_cache_key_differs_with_music_service(self) -> None:
        manager = _manager()
        cache = Cache()
        no_music = TimelineGenerator(
            asset_manager=manager,
            config=_project(),  # type: ignore[arg-type]
            cache=cache,
        )
        with_music = TimelineGenerator(
            asset_manager=manager,
            config=_project(),  # type: ignore[arg-type]
            cache=cache,
            music_search_service=_FakeMusicSearch(),
        )

        key_no_music = no_music._compute_cache_key(_project(), _story())
        key_with_music = with_music._compute_cache_key(_project(), _story())

        assert key_no_music != key_with_music
