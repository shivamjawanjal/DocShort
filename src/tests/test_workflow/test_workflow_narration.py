"""Narration synthesis stage tests (TASK-039).

Tests verify that the FINALIZING stage synthesizes narration wavs from
the AI Director's narration plans, registers them with the AssetManager,
and resolves the timeline's NarrationClip references into the AITL
``assets`` array that the renderer receives.

Scenarios:
    1. narration_asset_id  → deterministic, prefixed, 8-hex
    2. Plan collection      → extracts + dedupes plans from director result
    3. Synthesis            → writes wav + registers with AssetManager
    4. Cache reuse          → already-registered assets are skipped
    5. No plans             → no-op without building a generator
    6. Provider failure     → WorkflowExecutionError
    7. Missing audio        → WorkflowExecutionError
    8. Full pipeline        → _execute_finalizing produces AITL with
                             resolved narration asset for the renderer
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from docshort.assets.manager import AssetManager
from docshort.assets.types import AssetType, OwnerType
from docshort.config.models import AssetConfig
from docshort.narration.exceptions import NarrationProviderError
from docshort.narration.models import (
    NarrationAsset,
    NarrationGenerationResult,
)
from docshort.project import ProjectManager
from docshort.project.context import ProjectContext
from docshort.renderer.models import RendererRequest
from docshort.script_generator.models import narration_asset_id
from docshort.timeline.models import (
    NarrationClip,
    RationalTime,
    Scene,
    Timeline,
    TimeRange,
    Track,
)
from docshort.workflow import WorkflowRequest
from docshort.workflow.engine import _execute_finalizing
from docshort.workflow.exceptions import WorkflowExecutionError
from docshort.workflow.narration import (
    collect_narration_plans,
    synthesize_narration_assets,
)

# ============================================================================
# Helpers
# ============================================================================


class StubGenerator:
    """NarrationGenerator duck type: returns wav bytes in metadata."""

    def __init__(
        self,
        *,
        fail: bool = False,
        audio_bytes: bytes | None = b"RIFF\x00\x00\x00\x00WAVE",
    ) -> None:
        """Create a stub generator with optional failure behavior."""
        self.calls = 0
        self.fail = fail
        self.audio_bytes = audio_bytes

    def generate(self, request: Any) -> NarrationGenerationResult:
        self.calls += 1
        if self.fail:
            raise NarrationProviderError("stub tts failure")
        return NarrationGenerationResult(
            asset=NarrationAsset(id="stub-asset"),
            provider="stub",
            model="stub-1",
            generation_time=0.0,
            metadata={"audio_bytes": self.audio_bytes, "audio_format": "wav"},
        )


class CapturingRenderer:
    """RendererProvider duck type: captures the AITL JSON it receives."""

    def __init__(self) -> None:
        """Create a renderer stub that captures the AITL JSON."""
        self.request: RendererRequest | None = None
        self.aitl: dict[str, Any] = {}

    def render(self, request: RendererRequest) -> dict[str, Any]:
        self.request = request
        with open(request.input_path, encoding="utf-8") as f:
            self.aitl = json.load(f)
        return {"status": "success", "output_path": request.output_path}


def _scene_with_narration(text: str) -> SimpleNamespace:
    """Build a duck-typed story-plan scene carrying a narration plan."""
    return SimpleNamespace(
        narration=SimpleNamespace(
            text=text,
            voice_id=None,
            volume=1.0,
        )
    )


def _director_result(
    scenes: list[SimpleNamespace],
    timeline: Timeline | None = None,
) -> SimpleNamespace:
    """Build a duck-typed director result with story plans + timeline."""
    return SimpleNamespace(
        scene_result=SimpleNamespace(
            story_plan=SimpleNamespace(scenes=scenes),
        ),
        timeline_result=SimpleNamespace(timeline=timeline),
    )


def _make_timeline(narration_id: str) -> Timeline:
    """Build a real Timeline with one audio track + NarrationClip."""
    rate = 1000
    tr = TimeRange(
        RationalTime(0, rate),
        RationalTime(2000, rate),
    )
    clip = NarrationClip(
        id="nc-1",
        asset_id=narration_id,
        timeline_range=tr,
    )
    track = Track(id="audio-1", kind="audio", segments=[clip])
    scene = Scene(id="scene-1", tracks=[track])
    return Timeline(scenes=[scene])


def _capture_aitl_assets(aitl: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the injected ``assets`` array from an AITL dict."""
    return aitl.get("assets", [])


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Return a fresh project root path."""
    return tmp_path / "narration_project"


@pytest.fixture
def created_project(project_root: Path) -> ProjectContext:
    """Create and return a project context."""
    return ProjectManager(
        engine_version="0.1.0",
        project_schema_version="1.0.0",
    ).create_project("Narration Test Project", project_root)


@pytest.fixture
def am(created_project: ProjectContext) -> AssetManager:
    """Return an AssetManager for the created project."""
    return AssetManager(created_project, AssetConfig())


# ============================================================================
# narration_asset_id
# ============================================================================


class TestNarrationAssetId:
    """Deterministic asset ids for narration plans."""

    def test_deterministic_and_prefixed(self) -> None:
        text = "The glacier calves into the fjord."
        first = narration_asset_id(text)
        second = narration_asset_id(text)
        assert first == second
        assert first.startswith("narration-")
        assert len(first) == len("narration-") + 8

    def test_differs_per_text(self) -> None:
        assert narration_asset_id("One") != narration_asset_id("Two")


# ============================================================================
# Plan collection
# ============================================================================


class TestCollectNarrationPlans:
    """Extraction of narration plans from the director result."""

    def test_extracts_plans(self) -> None:
        text = "Welcome to the documentary."
        result = _director_result([_scene_with_narration(text)])
        plans = collect_narration_plans(result)
        assert len(plans) == 1
        assert plans[0].asset_id == narration_asset_id(text)
        assert plans[0].text == text
        assert plans[0].voice_id is None
        assert plans[0].volume == 1.0

    def test_deduplicates_by_asset_id(self) -> None:
        result = _director_result(
            [
                _scene_with_narration("Same line."),
                _scene_with_narration("Same line."),
            ]
        )
        plans = collect_narration_plans(result)
        assert len(plans) == 1

    def test_skips_scenes_without_narration(self) -> None:
        result = _director_result(
            [
                SimpleNamespace(narration=None),
                SimpleNamespace(narration=SimpleNamespace(text="  ", voice_id=None)),
                _scene_with_narration("Real line."),
            ]
        )
        plans = collect_narration_plans(result)
        assert len(plans) == 1
        assert plans[0].text == "Real line."

    def test_empty_without_scene_result(self) -> None:
        assert collect_narration_plans(SimpleNamespace()) == []


# ============================================================================
# Synthesis
# ============================================================================


class TestSynthesizeNarrationAssets:
    """WAV writing + AssetManager registration."""

    def test_writes_and_registers(self, am: AssetManager) -> None:
        text = "Narration to synthesize."
        result = _director_result([_scene_with_narration(text)])
        generator = StubGenerator()

        synthesized = synthesize_narration_assets(result, am, generator)

        aid = narration_asset_id(text)
        assert synthesized == [aid]
        assert generator.calls == 1

        wav_path = Path(am.ensure_directories(AssetType.AUDIO)) / f"{aid}.wav"
        assert wav_path.exists()
        assert wav_path.read_bytes() == b"RIFF\x00\x00\x00\x00WAVE"

        asset = am.find_asset(aid, by="id")
        assert asset is not None
        assert asset.uri == f"local://assets/audio/{aid}.wav"
        assert asset.owner == OwnerType.GENERATOR.value
        assert asset.generator == "stub"

    def test_skips_already_registered(self, am: AssetManager) -> None:
        text = "Cached line."
        result = _director_result([_scene_with_narration(text)])
        generator = StubGenerator()

        synthesize_narration_assets(result, am, generator)
        second = synthesize_narration_assets(result, am, generator)

        assert second == []
        assert generator.calls == 1

    def test_no_plans_skips_generator(
        self, am: AssetManager, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _explode() -> Any:
            raise AssertionError("_build_generator must not run without plans")

        monkeypatch.setattr("docshort.workflow.narration._build_generator", _explode)
        assert synthesize_narration_assets(SimpleNamespace(), am) == []

    def test_provider_failure_raises(self, am: AssetManager) -> None:
        result = _director_result([_scene_with_narration("Failing line.")])
        generator = StubGenerator(fail=True)

        with pytest.raises(WorkflowExecutionError) as excinfo:
            synthesize_narration_assets(result, am, generator)
        assert "narration synthesis failed" in str(excinfo.value)

    def test_missing_audio_bytes_raises(self, am: AssetManager) -> None:
        result = _director_result([_scene_with_narration("Silent line.")])
        generator = StubGenerator(audio_bytes=None)

        with pytest.raises(WorkflowExecutionError) as excinfo:
            synthesize_narration_assets(result, am, generator)
        assert "returned no audio" in str(excinfo.value)


# ============================================================================
# Full pipeline
# ============================================================================


class TestExecuteFinalizingPipeline:
    """FINALIZING synthesizes narration and hands the renderer a resolved AITL."""

    def test_narration_resolved_into_aitl(
        self,
        am: AssetManager,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        text = "Pipeline narration."
        aid = narration_asset_id(text)
        timeline = _make_timeline(aid)
        director_result = _director_result([_scene_with_narration(text)], timeline)
        renderer = CapturingRenderer()
        generator = StubGenerator()
        monkeypatch.setattr(
            "docshort.workflow.narration._build_generator",
            lambda: generator,
        )
        request = WorkflowRequest(project_id="narration-pipe", prompt="test")

        _execute_finalizing(request, director_result, renderer, am)

        # Renderer received a request; the wav was written and registered.
        assert renderer.request is not None
        wav_path = Path(am.ensure_directories(AssetType.AUDIO)) / f"{aid}.wav"
        assert wav_path.exists()
        assert am.find_asset(aid, by="id") is not None

        # AITL assets array contains the narration wav (resolved local path).
        assets = _capture_aitl_assets(renderer.aitl)
        narration = next(a for a in assets if a["id"] == aid)
        assert narration["asset_type"] == "audio"
        assert str(wav_path) in narration["url"]

        # The timeline's NarrationClip references the same asset id
        # (Project.1 wire format: scenes under `timeline`, clip as asset_ref).
        clip = renderer.aitl["timeline"]["scenes"][0]["tracks"][0]["segments"][0]
        assert clip["clip"]["asset_ref"] == aid

    def test_output_path_uses_project_id(
        self,
        am: AssetManager,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        text = "Output path narration."
        timeline = _make_timeline(narration_asset_id(text))
        director_result = _director_result([_scene_with_narration(text)], timeline)
        renderer = CapturingRenderer()
        monkeypatch.setattr(
            "docshort.workflow.narration._build_generator",
            lambda: StubGenerator(),
        )
        request = WorkflowRequest(project_id="pipe-out-001", prompt="test")

        try:
            _execute_finalizing(request, director_result, renderer, am)
            assert renderer.request is not None
            assert renderer.request.output_path.endswith(
                os.path.join("exports", "pipe-out-001.mp4")
            )
        finally:
            # Clean up the exports dir the engine created in the CWD.
            exports = Path.cwd() / "exports"
            for leftover in exports.glob("*.mp4"):
                leftover.unlink()
            if exports.exists() and not any(exports.iterdir()):
                exports.rmdir()
