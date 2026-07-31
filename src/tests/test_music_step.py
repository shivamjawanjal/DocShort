"""Unit tests for the music selection step (TASK-041, M4).

Covers:
    ✓ deterministic music asset ids
    ✓ music attached to narrated scenes
    ✓ scenes without narration left untouched
    ✓ scenes with a resolved MusicPlan not re-searched
    ✓ empty search results degrade to no music
    ✓ search failures degrade to no music
    ✓ existing registered assets are reused
    ✓ music search query carries media_type and target duration
    ✓ input StoryPlan is never mutated
"""

from __future__ import annotations

from typing import Any

from docshort.assets.search.models import AssetSearchResult
from docshort.assets.types import AssetType
from docshort.timeline_generator.music_step import attach_music_plans, music_asset_id
from docshort.timeline_generator.planning_models import (
    AssetReference,
    MusicPlan,
    NarrationPlan,
    ScenePlan,
    ShotPlan,
    StoryPlan,
)

# ======================================================================
# Fakes
# ======================================================================


class _FakeAsset:
    """Minimal registered asset."""

    def __init__(self, asset_id: str, status: str = "READY") -> None:
        self.id = asset_id
        self.status = status


class _FakeRegistry:
    """Registry with a ``get()`` lookup, as used by the generator."""

    def __init__(self, assets: dict[str, _FakeAsset]) -> None:
        self._assets = assets

    def get(self, asset_id: str) -> _FakeAsset | None:
        return self._assets.get(asset_id)


class _FakeAssetManager:
    """Asset manager fake: find_asset / register_asset / registry."""

    def __init__(self) -> None:
        self.assets: dict[str, _FakeAsset] = {}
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
    """Music search service fake recording queries."""

    def __init__(
        self,
        results: list[AssetSearchResult] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.results = results if results is not None else []
        self.error = error
        self.queries: list[Any] = []

    def search(self, query: Any) -> list[AssetSearchResult]:
        self.queries.append(query)
        if self.error is not None:
            raise self.error
        return self.results


# ======================================================================
# Helpers
# ======================================================================

_MUSIC_URL = "https://cdn.freesound.org/previews/1/123_456-hq.mp3"


def _result(url: str = _MUSIC_URL) -> AssetSearchResult:
    return AssetSearchResult(
        id="123",
        provider="freesound",
        type=AssetType.MUSIC,
        url=url,
        duration=30.0,
        license="CC0",
        tags=("ambient",),
    )


def _narration() -> NarrationPlan:
    return NarrationPlan(
        text="The forest wakes.",
        asset=AssetReference(asset_id="narration-1", asset_type="audio"),
    )


def _scene(
    scene_id: str = "s1",
    name: str = "Forest Dawn",
    with_shots: bool = True,
    timing_target_seconds: float | None = None,
    music: MusicPlan | None = None,
) -> ScenePlan:
    shots = [ShotPlan(id="shot-1", duration_seconds=5.0)] if with_shots else []
    return ScenePlan(
        id=scene_id,
        name=name,
        shot_plans=shots,
        narration=_narration(),
        timing_target_seconds=timing_target_seconds,
        music=music,
    )


def _story(scenes: list[ScenePlan]) -> StoryPlan:
    return StoryPlan(scenes=scenes, title="Test")


# ======================================================================
# music_asset_id
# ======================================================================


class TestMusicAssetId:
    """Deterministic asset ids derived from the download URL."""

    def test_deterministic(self) -> None:
        assert music_asset_id(_MUSIC_URL) == music_asset_id(_MUSIC_URL)

    def test_stable_prefix(self) -> None:
        assert music_asset_id(_MUSIC_URL).startswith("music-")

    def test_different_urls_differ(self) -> None:
        assert music_asset_id(_MUSIC_URL) != music_asset_id(
            "https://cdn.freesound.org/previews/2/789-hq.mp3"
        )


# ======================================================================
# attach_music_plans
# ======================================================================


class TestAttachMusicPlans:
    """Music is attached to narrated scenes that lack a resolved asset."""

    def test_attaches_music_to_narrated_scene(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[_result()])

        result = attach_music_plans(_story([_scene()]), manager, search)

        music = result.scenes[0].music
        assert music is not None
        assert music.query == "Forest Dawn"
        assert music.asset is not None
        assert music.asset.asset_type == "music"
        assert music.asset.asset_id == music_asset_id(_MUSIC_URL)
        assert music.asset.asset_id in manager.assets
        assert manager.registered_uris == [f"remote://{_MUSIC_URL}"]

    def test_scene_without_narration_untouched(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[_result()])
        scene = ScenePlan(
            id="s1",
            name="Forest Dawn",
            shot_plans=[ShotPlan(id="shot-1", duration_seconds=5.0)],
        )

        result = attach_music_plans(_story([scene]), manager, search)

        assert result.scenes[0].music is None
        assert search.queries == []

    def test_scene_with_resolved_music_not_researched(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[_result()])
        resolved = MusicPlan(
            query="existing",
            asset=AssetReference(asset_id="music-existing", asset_type="music"),
        )

        result = attach_music_plans(_story([_scene(music=resolved)]), manager, search)

        assert result.scenes[0].music is resolved
        assert search.queries == []

    def test_empty_results_degrade_to_no_music(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[])

        result = attach_music_plans(_story([_scene()]), manager, search)

        assert result.scenes[0].music is None
        assert manager.assets == {}

    def test_search_failure_degrades_to_no_music(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(error=RuntimeError("network down"))

        result = attach_music_plans(_story([_scene()]), manager, search)

        assert result.scenes[0].music is None
        assert manager.assets == {}

    def test_existing_asset_reused(self) -> None:
        manager = _FakeAssetManager()
        existing = _FakeAsset(music_asset_id(_MUSIC_URL))
        manager.assets[existing.id] = existing
        search = _FakeMusicSearch(results=[_result()])

        attach_music_plans(_story([_scene()]), manager, search)

        assert manager.registered_uris == []
        assert manager.assets[music_asset_id(_MUSIC_URL)] is existing

    def test_query_carries_media_type_and_duration(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[_result()])

        attach_music_plans(
            _story([_scene(timing_target_seconds=42.0)]),
            manager,
            search,
        )

        assert len(search.queries) == 1
        query = search.queries[0]
        assert query.query == "Forest Dawn"
        assert query.media_type == "music"
        assert query.target_duration == 42.0

    def test_story_plan_not_mutated(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[_result()])
        story = _story([_scene()])

        result = attach_music_plans(story, manager, search)

        assert story.scenes[0].music is None
        assert result.scenes[0].music is not None

    def test_scene_name_fallback_query(self) -> None:
        manager = _FakeAssetManager()
        search = _FakeMusicSearch(results=[_result()])

        attach_music_plans(_story([_scene(name="  ")]), manager, search)

        assert search.queries[0].query == "ambient"
