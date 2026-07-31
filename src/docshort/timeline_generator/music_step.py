"""Music selection step for the Timeline Generator (TASK-041, M4).

This module implements background-music production for documentary
timelines.  It is invoked by ``TimelineGenerator.generate()`` when a
music search service is configured, and mirrors the asset-registration
pattern established by ``docshort.workflow.narration``:

    - Deterministic asset ids derived from the download URL, so a
      re-run registers the same asset instead of duplicating it.
    - Assets are registered through the AssetManager exactly like
      narration and visual assets, so the existing asset lifecycle
      (registration -> resolution -> READY) applies unchanged.

    The step is deliberately optional: when no music search service is
    available (no API key configured), ``generate()`` produces
    narration-only timelines exactly as before.  Per-scene failures
    (slow network, empty results) degrade to "no music for that scene"
    rather than failing generation.

Note:
    The music query is derived from the scene name as a lightweight
    heuristic.  The ScenePlanner (M4 of TASK-041B) will be able to
    emit explicit ``MusicPlan.query`` values; the music step only
    fills in a query when one is missing.

"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Protocol

from docshort.telemetry import track
from docshort.timeline_generator.planning_models import (
    AssetReference,
    MusicPlan,
    ScenePlan,
    StoryPlan,
)

if TYPE_CHECKING:
    from docshort.assets.manager import AssetManager
    from docshort.assets.search.models import AssetSearchResult, SearchQuery

logger = logging.getLogger(__name__)


class MusicSearchService(Protocol):
    """Structural contract for the music search service.

    Satisfied by ``AssetSearchService``; allows the generator to
    depend on the smallest interface instead of the concrete service.
    """

    def search(self, query: SearchQuery) -> list[AssetSearchResult]:
        """Return ranked ``AssetSearchResult`` instances for *query*."""
        ...


def music_asset_id(url: str) -> str:
    """Return a deterministic asset id derived from the download URL.

    The id is stable across runs so re-searching the same track does
    not duplicate the registered asset.
    """
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return f"music-{digest[:16]}"


@track("music.duration_ms")
def attach_music_plans(
    story_plan: StoryPlan,
    asset_manager: AssetManager,
    music_search: MusicSearchService,
) -> StoryPlan:
    """Attach a ``MusicPlan`` to every narrated scene that lacks one.

    Scenes without narration are left untouched (background music is
    tied to the narrative beat).  Scenes that already carry a
    ``MusicPlan`` with a resolved asset are never re-searched.

    The original ``StoryPlan`` is never mutated: a new ``StoryPlan``
    is returned with only the affected scenes replaced.

    Args:
        story_plan: Input story plan.
        asset_manager: Asset Manager used to register selected tracks.
        music_search: Search service used to discover tracks.

    Returns:
        A new ``StoryPlan`` with music attached where possible.

    """
    scenes: list[ScenePlan] = []
    for scene in story_plan.scenes:
        if scene.narration is None:
            scenes.append(scene)
            continue
        if scene.music is not None and scene.music.asset is not None:
            scenes.append(scene)
            continue
        try:
            music = _select_music(scene, asset_manager, music_search)
        except Exception:
            logger.warning(
                "Music selection failed for scene '%s' — continuing without music",
                scene.id,
                exc_info=True,
            )
            music = None
        if music is None:
            scenes.append(scene)
            continue
        scenes.append(replace(scene, music=music))
    return replace(story_plan, scenes=scenes)


def _select_music(
    scene: ScenePlan,
    asset_manager: AssetManager,
    music_search: MusicSearchService,
) -> MusicPlan | None:
    """Select and register a single music track for *scene*.

    Returns ``None`` when no suitable track is found, which is a
    normal outcome (scene simply plays without background music).

    Raises:
        Exception: Re-raised from ``search()`` only when the search
            itself fails; the caller degrades to no music.

    """
    from docshort.assets.search.models import SearchQuery

    base = scene.music if scene.music is not None else MusicPlan(query=_music_query(scene))
    if base.asset is not None:
        return base

    query = SearchQuery(
        query=base.query,
        media_type="music",
        max_results=15,
        target_duration=_scene_duration_seconds(scene),
    )
    results = music_search.search(query)
    if not results:
        logger.info("No music found for scene '%s' (query=%r)", scene.id, base.query)
        return None

    best = results[0]
    asset = _register_music_asset(best, asset_manager)
    return replace(
        base,
        asset=AssetReference(asset_id=asset.id, asset_type="music"),
    )


def _register_music_asset(
    result: AssetSearchResult,
    asset_manager: AssetManager,
) -> Any:
    """Register *result* as a managed asset, reusing a prior entry."""
    asset_id = music_asset_id(result.url)
    existing = asset_manager.find_asset(asset_id, by="id")
    if existing is not None:
        return existing
    return asset_manager.register_asset(
        f"remote://{result.url}",
        source_uri=f"remote://{result.url}",
        provider=result.provider,
        asset_id=asset_id,
    )


def _music_query(scene: ScenePlan) -> str:
    """Derive a music search query from the scene.

    ponytail: naive heuristic — the ScenePlanner can emit explicit
    MusicPlan.query values when it grows music planning support.
    """
    name = scene.name.strip()
    return name if name else "ambient"


def _scene_duration_seconds(scene: ScenePlan) -> float | None:
    """Best-effort scene duration in seconds, if determinable."""
    if scene.timing_target_seconds is not None:
        return scene.timing_target_seconds
    if scene.shot_plans:
        return sum(shot.duration_seconds for shot in scene.shot_plans)
    return None
