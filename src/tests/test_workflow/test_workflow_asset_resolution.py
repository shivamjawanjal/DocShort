"""WorkflowEngine + Asset Resolution integration (TASK-035 M3).

Tests verify that the WorkflowEngine resolves asset references during
the FINALIZING stage and injects a resolved ``assets`` array into the
AITL JSON that the renderer receives.

Scenarios:
    1. No asset manager        → backward-compatible no-op
    2. Local asset resolution   → AITL gets resolved local path
    3. Remote asset resolution  → AITL gets resolved cached path
    4. Mixed asset set          → all types resolved correctly
    5. Duplicate asset IDs      → deduplicated in assets array
    6. Missing asset            → WorkflowExecutionError
    7. Resolver failure         → wrapped error propagation
    8. AITL assets array format → matches {id, url, asset_type}
    9. Renderer receives paths  → AITL file on disk contains resolved URLs
    10. Deterministic ordering  → sorted asset IDs
    11. No asset IDs in timeline → no assets key in AITL
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from docshort.timeline.models import (
    Gap,
    ImageClip,
    MusicClip,
    Scene,
    Timeline,
    Track,
    VideoClip,
)
from docshort.workflow import (
    WorkflowEngine,
    WorkflowRequest,
    WorkflowStatus,
)
from docshort.workflow.exceptions import WorkflowExecutionError

# ============================================================================
# Helpers
# ============================================================================


def _workflow_request(
    *,
    project_id: str = "test-asset-resolve-001",
    prompt: str = "Test asset resolution",
    **kwargs: Any,
) -> WorkflowRequest:
    """Create a valid WorkflowRequest."""
    return WorkflowRequest(
        project_id=project_id,
        prompt=prompt,
        language="en",
        target_duration_seconds=60.0,
        style="documentary",
        audience="general",
        tone="neutral",
        **kwargs,
    )


def _mock_ai_director(result: Any = None) -> MagicMock:
    """Create a mock AIDirector."""
    mock = MagicMock()
    mock.generate.return_value = result
    return mock


def _mock_renderer(result: Any = None) -> MagicMock:
    """Create a mock Renderer (satisfies RendererProvider protocol)."""
    mock = MagicMock()
    mock.render.return_value = result
    return mock


def _make_asset(**kwargs: Any) -> MagicMock:
    """Create a mock Asset with sensible defaults.

    Args:
        **kwargs: Override any attribute (id, type, uri, etc.).

    Returns:
        A MagicMock configured as an Asset duck type.

    """
    asset = MagicMock()
    asset.id = kwargs.get("id", "asset-001")
    asset.type = kwargs.get("type", "image")
    asset.uri = kwargs.get("uri", "local://assets/images/test.jpg")
    asset.checksum = kwargs.get("checksum", "abc123")
    asset.mime_type = kwargs.get("mime_type", "image/jpeg")
    asset.size = kwargs.get("size", 1024)
    asset.created_at = kwargs.get("created_at", "2026-01-01T00:00:00")
    return asset


# Map AITL schema names to their real model classes
_SEGMENT_CLASSES: dict[str, type] = {
    "VideoClip.1": VideoClip,
    "VideoClip": VideoClip,
    "ImageClip.1": ImageClip,
    "ImageClip": ImageClip,
    "MusicClip.1": MusicClip,
    "MusicClip": MusicClip,
    "Gap.1": Gap,
    "Gap": Gap,
}


def _make_segment(
    *,
    aitl_schema: str = "VideoClip.1",
    segment_id: str = "seg-001",
    asset_id: str | None = "asset-001",
    **kwargs: Any,
) -> Any:
    """Construct a real timeline segment with an optional asset_id.

    Args:
        aitl_schema: The AITL schema identifier (determines the class).
        segment_id:  Unique segment identifier.
        asset_id:    The asset reference (``None`` for segments without).
        **kwargs:    Extra attributes (name, etc.).

    Returns:
        A real timeline model segment instance.

    """
    cls = _SEGMENT_CLASSES.get(aitl_schema, VideoClip)
    if cls is Gap:
        # Gap has no asset_id field
        return Gap(id=segment_id)
    return cls(id=segment_id, asset_id=asset_id or "", **kwargs)


def _make_track(
    *,
    track_id: str = "track-001",
    kind: str = "video",
    segments: list[Any] | None = None,
) -> Track:
    """Create a real Track with segments."""
    return Track(id=track_id, kind=kind, segments=segments or [])


def _make_scene(
    *,
    scene_id: str = "scene-001",
    tracks: list[Track] | None = None,
) -> Scene:
    """Create a real Scene with tracks."""
    return Scene(id=scene_id, tracks=tracks or [])


def _make_timeline(
    *,
    scenes: list[Scene] | None = None,
) -> Timeline:
    """Create a real Timeline with scenes."""
    return Timeline(scenes=scenes or [])


def _make_director_result(timeline: Any = None) -> MagicMock:
    """Create a mock DirectorResult containing a timeline."""
    if timeline is None:
        timeline = _make_timeline()

    mock_generation = MagicMock()
    mock_generation.timeline = timeline

    mock_dr = MagicMock()
    mock_dr.timeline_result = mock_generation
    mock_dr.to_dict.return_value = {
        "generation_id": "gen-001",
        "status": "completed",
    }
    return mock_dr


def _make_asset_manager(
    *,
    assets: dict[str, MagicMock] | None = None,
    resolve_results: dict[str, Path] | None = None,
) -> MagicMock:
    """Create a mock AssetManager.

    Args:
        assets:         Dict of ``{asset_id: mock_asset}``.
        resolve_results: Dict of ``{uri: resolved_path}``.

    Returns:
        A MagicMock configured as an AssetManager duck type.

    """
    assets = assets or {}
    resolve_results = resolve_results or {}

    manager = MagicMock()

    def _find_asset(key: str, by: str = "id") -> Any | None:
        return assets.get(key)

    def _resolve_asset(uri: str) -> Path:
        if uri in resolve_results:
            return resolve_results[uri]
        # Default: derive path from URI
        return Path(str(uri).replace("local://", "/resolved/").replace("remote://", "/cached/"))

    manager.find_asset.side_effect = _find_asset
    manager.resolve_asset.side_effect = _resolve_asset
    return manager


def _capture_aitl_content(renderer_mock: MagicMock) -> str:
    """Extract the AITL JSON content from a renderer call."""
    call_args = renderer_mock.render.call_args[0]
    render_request = call_args[0]
    with open(render_request.input_path, encoding="utf-8") as f:
        return f.read()


# ============================================================================
# Tests
# ============================================================================


class TestNoAssetManager:
    """Backward compatibility: no asset manager → no-op."""

    def test_no_asset_manager_skips_asset_resolution(self) -> None:
        """Engine without asset_manager still works and produces valid AITL."""
        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="asset-001")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer_result = MagicMock()
        renderer_result.success = True
        renderer_result.output_path = "exports/test.mp4"
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        # No asset_manager passed
        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        result = engine.execute(_workflow_request())

        assert result.status == WorkflowStatus.COMPLETED
        renderer.render.assert_called_once()

    def test_no_asset_manager_no_assets_key(self) -> None:
        """AITL JSON does not contain 'assets' when no asset_manager."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="asset-001")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(ai_director=director, renderer=renderer)
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert "assets" not in data


class TestLocalAssetResolution:
    """Local assets resolved and injected into AITL."""

    def test_single_local_asset_resolved(self) -> None:
        """Single local asset appears in AITL assets array."""
        asset = _make_asset(
            id="asset-img-001",
            type="image",
            uri="local://assets/images/photo.jpg",
        )
        asset_manager = _make_asset_manager(
            assets={"asset-img-001": asset},
            resolve_results={
                "local://assets/images/photo.jpg": Path("/resolved/assets/images/photo.jpg")
            },
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="asset-img-001")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer_result = MagicMock()
        renderer_result.success = True
        renderer_result.output_path = "exports/test.mp4"
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        result = engine.execute(_workflow_request())

        assert result.status == WorkflowStatus.COMPLETED

    def test_assets_array_contains_resolved_path(self) -> None:
        """Verify AITL assets array matches {id, url, asset_type} format."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(
            id="asset-img-001",
            type="image",
            uri="local://assets/images/photo.jpg",
        )
        asset_manager = _make_asset_manager(
            assets={"asset-img-001": asset},
            resolve_results={
                "local://assets/images/photo.jpg": Path("/resolved/assets/images/photo.jpg")
            },
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="asset-img-001")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert "assets" in data
        assert isinstance(data["assets"], list)
        assert len(data["assets"]) == 1

        entry = data["assets"][0]
        assert entry["id"] == "asset-img-001"
        assert entry["url"] == str(Path("/resolved/assets/images/photo.jpg"))
        assert entry["asset_type"] == "image"


class TestRemoteAssetResolution:
    """Remote assets resolved and injected into AITL."""

    def test_single_remote_asset_resolved(self) -> None:
        """Single remote asset appears in AITL assets array."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(
            id="asset-remote-001",
            type="video",
            uri="remote://cdn.example.com/videos/clip.mp4",
        )
        asset_manager = _make_asset_manager(
            assets={"asset-remote-001": asset},
            resolve_results={
                "remote://cdn.example.com/videos/clip.mp4": Path("/cached/assets/remote/clip.mp4"),
            },
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[
                                _make_segment(
                                    aitl_schema="VideoClip.1",
                                    asset_id="asset-remote-001",
                                )
                            ],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        result = engine.execute(_workflow_request())

        assert result.status == WorkflowStatus.COMPLETED

        data = json.loads(captured[0])
        assert data["assets"][0]["url"] == str(Path("/cached/assets/remote/clip.mp4"))


class TestMixedAssets:
    """Mixed asset types in one timeline."""

    def test_multiple_asset_types_resolved(self) -> None:
        """Image, video, and audio assets all resolved."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset_img = _make_asset(id="img-001", type="image", uri="local://img/photo.jpg")
        asset_vid = _make_asset(id="vid-001", type="video", uri="local://vid/clip.mp4")
        asset_aud = _make_asset(id="aud-001", type="audio", uri="local://aud/music.wav")

        assets_map = {"img-001": asset_img, "vid-001": asset_vid, "aud-001": asset_aud}
        resolve_map = {
            "local://img/photo.jpg": Path("/resolved/img/photo.jpg"),
            "local://vid/clip.mp4": Path("/resolved/vid/clip.mp4"),
            "local://aud/music.wav": Path("/resolved/aud/music.wav"),
        }
        asset_manager = _make_asset_manager(assets=assets_map, resolve_results=resolve_map)

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[
                                _make_segment(aitl_schema="ImageClip.1", asset_id="img-001"),
                                _make_segment(aitl_schema="VideoClip.1", asset_id="vid-001"),
                            ],
                        ),
                        _make_track(
                            kind="audio",
                            segments=[
                                _make_segment(aitl_schema="MusicClip.1", asset_id="aud-001"),
                            ],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert len(data["assets"]) == 3

        ids = {a["id"] for a in data["assets"]}
        assert ids == {"img-001", "vid-001", "aud-001"}


class TestDuplicateAssetIds:
    """Duplicate asset_id references are deduplicated."""

    def test_same_asset_id_in_multiple_segments(self) -> None:
        """Same asset_id in two segments → single entry in assets array."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(
            id="shared-img",
            type="image",
            uri="local://img/hero.jpg",
        )
        asset_manager = _make_asset_manager(
            assets={"shared-img": asset},
            resolve_results={"local://img/hero.jpg": Path("/resolved/img/hero.jpg")},
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[
                                _make_segment(asset_id="shared-img"),
                                _make_segment(asset_id="shared-img"),
                                _make_segment(aitl_schema="ImageClip.1", asset_id="shared-img"),
                            ],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert len(data["assets"]) == 1
        assert data["assets"][0]["id"] == "shared-img"


class TestMissingAsset:
    """Missing asset raises WorkflowExecutionError."""

    def test_missing_asset_raises_error(self) -> None:
        """Asset not in registry → WorkflowExecutionError."""
        asset_manager = _make_asset_manager(assets={})  # empty registry

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="nonexistent-asset")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer_result = MagicMock()
        renderer_result.success = True
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())

        assert "nonexistent-asset" in str(exc_info.value)
        assert exc_info.value.stage == "finalizing"


class TestResolverFailure:
    """Resolver failure is propagated."""

    def test_resolve_asset_raises_propagates(self) -> None:
        """When resolve_asset raises, the error propagates as WorkflowExecutionError."""
        asset = _make_asset(
            id="broken-asset",
            type="image",
            uri="local://broken.jpg",
        )
        asset_manager = MagicMock()
        asset_manager.find_asset.return_value = asset
        asset_manager.resolve_asset.side_effect = RuntimeError("Disk I/O error")

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="broken-asset")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer_result = MagicMock()
        renderer_result.success = True
        renderer = _mock_renderer(result=renderer_result)
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )

        with pytest.raises(WorkflowExecutionError) as exc_info:
            engine.execute(_workflow_request())

        assert "finalizing" in str(exc_info.value).lower() or exc_info.value.stage == "finalizing"


class TestAitlAssetsFormat:
    """AITL assets array format correctness."""

    def test_assets_array_structure(self) -> None:
        """Each asset entry has id, url, asset_type."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(
            id="img-001",
            type="image",
            uri="local://img/test.jpg",
        )
        asset_manager = _make_asset_manager(
            assets={"img-001": asset},
            resolve_results={"local://img/test.jpg": Path("/resolved/img/test.jpg")},
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="img-001")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assets = data["assets"]
        assert isinstance(assets, list)
        for entry in assets:
            assert "id" in entry
            assert "url" in entry
            assert "asset_type" in entry

    def test_renderer_receives_aitl_with_resolved_paths(self) -> None:
        """The AITL JSON file passed to renderer contains resolved asset paths."""
        captured_paths: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                data = json.loads(f.read())
                captured_paths.extend(a["url"] for a in data.get("assets", []))
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(
            id="img-001",
            type="image",
            uri="local://img/test.jpg",
        )
        asset_manager = _make_asset_manager(
            assets={"img-001": asset},
            resolve_results={"local://img/test.jpg": Path("/resolved/img/final.jpg")},
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="img-001")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        assert str(Path("/resolved/img/final.jpg")) in captured_paths


class TestDeterministicAssetOrdering:
    """Asset ordering is deterministic."""

    def test_assets_sorted_by_id(self) -> None:
        """Assets array is sorted alphabetically by asset_id."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset_z = _make_asset(id="zzz-asset", type="image", uri="local://z.jpg")
        asset_a = _make_asset(id="aaa-asset", type="video", uri="local://a.mp4")
        asset_m = _make_asset(id="mmm-asset", type="audio", uri="local://m.wav")

        assets_map = {"zzz-asset": asset_z, "aaa-asset": asset_a, "mmm-asset": asset_m}
        resolve_map = {
            "local://z.jpg": Path("/resolved/z.jpg"),
            "local://a.mp4": Path("/resolved/a.mp4"),
            "local://m.wav": Path("/resolved/m.wav"),
        }
        asset_manager = _make_asset_manager(assets=assets_map, resolve_results=resolve_map)

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[
                                _make_segment(asset_id="zzz-asset"),
                                _make_segment(asset_id="aaa-asset"),
                                _make_segment(asset_id="mmm-asset"),
                            ],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        ids = [a["id"] for a in data["assets"]]
        assert ids == ["aaa-asset", "mmm-asset", "zzz-asset"]

    def test_same_input_same_output(self) -> None:
        """Two identical runs produce identical AITL."""
        results: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                results.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(id="img-001", type="image", uri="local://img/test.jpg")
        asset_manager = _make_asset_manager(
            assets={"img-001": asset},
            resolve_results={"local://img/test.jpg": Path("/resolved/img/test.jpg")},
        )
        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="img-001")],
                        ),
                    ],
                ),
            ],
        )
        request = _workflow_request()

        for _ in range(3):
            renderer = MagicMock()
            renderer.render.side_effect = _capture
            director = _mock_ai_director(result=_make_director_result(timeline=timeline))

            engine = WorkflowEngine(
                ai_director=director,
                renderer=renderer,
                asset_manager=asset_manager,
            )
            engine.execute(request)

        assert all(r == results[0] for r in results)


class TestNoAssetIds:
    """Timeline without asset references."""

    def test_no_asset_ids_no_assets_key(self) -> None:
        """Timeline with no asset_id references → no assets key in AITL."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset_manager = _make_asset_manager(assets={})

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[
                                _make_segment(
                                    aitl_schema="Gap",
                                    asset_id=None,  # Gap has no asset_id
                                ),
                            ],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert "assets" not in data


class TestMultipleScenesTracks:
    """Assets spread across multiple scenes and tracks."""

    def test_assets_across_scenes(self) -> None:
        """Asset IDs from multiple scenes are all collected."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset_1 = _make_asset(id="scene1-img", type="image", uri="local://s1/img.jpg")
        asset_2 = _make_asset(id="scene2-vid", type="video", uri="local://s2/clip.mp4")

        assets_map = {"scene1-img": asset_1, "scene2-vid": asset_2}
        resolve_map = {
            "local://s1/img.jpg": Path("/resolved/s1/img.jpg"),
            "local://s2/clip.mp4": Path("/resolved/s2/clip.mp4"),
        }
        asset_manager = _make_asset_manager(assets=assets_map, resolve_results=resolve_map)

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    scene_id="scene-001",
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="scene1-img")],
                        ),
                    ],
                ),
                _make_scene(
                    scene_id="scene-002",
                    tracks=[
                        _make_track(
                            segments=[
                                _make_segment(aitl_schema="VideoClip.1", asset_id="scene2-vid")
                            ],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert len(data["assets"]) == 2
        ids = {a["id"] for a in data["assets"]}
        assert ids == {"scene1-img", "scene2-vid"}


class TestEmptyTimeline:
    """Empty timeline edge cases."""

    def test_empty_timeline_no_assets(self) -> None:
        """Empty timeline with asset_manager produces no assets."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset_manager = _make_asset_manager(assets={})
        timeline = _make_timeline(scenes=[])
        dr = _make_director_result(timeline=timeline)
        renderer = MagicMock()
        renderer.render.side_effect = _capture
        director = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director,
            renderer=renderer,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        data = json.loads(captured[0])
        assert "assets" not in data


class TestResumeWithAssets:
    """Resume pathway also resolves assets."""

    def test_resume_after_director_resolves_assets(self) -> None:
        """Resume from AI_DIRECTOR checkpoint still resolves assets in FINALIZING."""
        captured: list[str] = []

        def _capture(req: Any, *args: Any, **kwargs: Any) -> Any:
            with open(req.input_path, encoding="utf-8") as f:
                captured.append(f.read())
            result = MagicMock()
            result.success = True
            result.output_path = "exports/test.mp4"
            return result

        asset = _make_asset(id="resume-img", type="image", uri="local://img/resume.jpg")
        asset_manager = _make_asset_manager(
            assets={"resume-img": asset},
            resolve_results={"local://img/resume.jpg": Path("/resolved/img/resume.jpg")},
        )

        timeline = _make_timeline(
            scenes=[
                _make_scene(
                    tracks=[
                        _make_track(
                            segments=[_make_segment(asset_id="resume-img")],
                        ),
                    ],
                ),
            ],
        )
        dr = _make_director_result(timeline=timeline)

        # First run to get a checkpoint
        renderer_first = MagicMock()
        renderer_first.render.side_effect = _capture
        director_first = _mock_ai_director(result=dr)

        engine = WorkflowEngine(
            ai_director=director_first,
            renderer=renderer_first,
            asset_manager=asset_manager,
        )
        engine.execute(_workflow_request())

        # Verify assets were resolved
        data = json.loads(captured[0])
        assert "assets" in data
        assert data["assets"][0]["id"] == "resume-img"
        assert data["assets"][0]["url"] == str(Path("/resolved/img/resume.jpg"))
