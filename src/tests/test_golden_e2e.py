"""Golden end-to-end release test (TASK-043 M1).

Verifies the full production chain with real components:

    Prompt → Workflow → AITL → Renderer → MP4

- Real ``WorkflowEngine`` / ``AIDirector`` / ``ScriptGenerator`` /
  ``ScenePlanner`` / ``TimelineGenerator`` with a stub LLM provider
  (the one unavoidable external dependency, mirroring
  ``test_pipeline_seam.py``).
- Real ``AssetManager`` with a pre-registered narration WAV (TTS is an
  optional dependency; the FINALIZING stage skips already-registered
  assets, so the deterministic narration asset id resolves to a real
  file).
- Real ``RustRendererProvider`` spawning the compiled
  ``docshort-renderer`` binary — no renderer mocks.
- Real FFmpeg via ``ffprobe`` for stream-level assertions.

Skips (with a reason) when the renderer binary or ``ffprobe`` is not
available — mirrors the optional-dependency guard used by
``test_narration_kokoro_provider.py``.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

import pytest

from docshort.ai_director import AIDirector
from docshort.assets.manager import AssetManager
from docshort.config.models import Config
from docshort.planner import ScenePlanner
from docshort.project import ProjectManager
from docshort.renderer import Renderer
from docshort.renderer.providers import RustProviderConfig, RustRendererProvider
from docshort.script_generator import ScriptGenerator
from docshort.script_generator.models import narration_asset_id
from docshort.timeline_generator import TimelineGenerator
from docshort.workflow import WorkflowEngine, WorkflowRequest
from docshort.workflow.models import WorkflowStatus

_REPO_ROOT = Path(__file__).resolve().parents[2]

_NARRATION_TEXT = "Welcome to the golden end to end test."

# ── Canned LLM responses (formats match the ResponseParsers) ──────────────

_VALID_SCRIPT_RESPONSE: str = (
    "Title: Golden Test Documentary\n"
    "\n"
    "Scene 1: Opening\n"
    f"Narration: {_NARRATION_TEXT}\n"
    "Visual: Aerial view of mountains at dawn.\n"
    "Duration: 5 seconds\n"
)

_VALID_SCENE_RESPONSE: dict[str, Any] = {
    "title": "Golden Test Story",
    "scenes": [
        {
            "name": "Opening",
            "narration": {"text": _NARRATION_TEXT, "volume": 1.0},
            "shot_plans": [
                {
                    "duration_seconds": 3.0,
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
                    "text": "Golden test.",
                    "start_seconds": 0.0,
                    "end_seconds": 3.0,
                    "style": "default",
                    "playback_behavior": "pop-on",
                },
            ],
            "transition_out": {
                "transition_type": "crossfade",
                "duration_seconds": 0.5,
                "direction": "in-out",
            },
            "timing_target_seconds": 3.0,
        },
    ],
}


class _StubLLMProvider:
    """Stub LLM returning canned responses (script, then scenes)."""

    def __init__(self) -> None:
        self._call_count = 0

    def generate(self, prompt: str) -> str:
        self._call_count += 1
        if self._call_count % 2 == 1:
            return _VALID_SCRIPT_RESPONSE
        return json.dumps(_VALID_SCENE_RESPONSE)


# ── Fixture assets (stdlib only — no PIL/numpy/network) ───────────────────


def _write_silent_wav(path: Path, duration_seconds: float = 1.0) -> None:
    """Write a silent 22.05 kHz mono 16-bit WAV (stdlib ``wave``)."""
    sample_rate = 22050
    frames = int(sample_rate * duration_seconds)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(b"\x00\x00" * frames)
    path.write_bytes(buf.getvalue())


# ── Environment guards ─────────────────────────────────────────────────────


def _find_renderer_binary() -> Path | None:
    """Locate the compiled ``docshort-renderer`` release binary."""
    candidates = [
        _REPO_ROOT / "renderer" / "target" / "release" / "docshort-renderer.exe",
        _REPO_ROOT / "renderer" / "target" / "release" / "docshort-renderer",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    found = shutil.which("docshort-renderer")
    return Path(found) if found else None


def _require_tool(name: str) -> str:
    """Return the path of an external tool or skip the test."""
    found = shutil.which(name)
    if not found:
        pytest.skip(f"'{name}' not available on PATH")
    return found


def _ffprobe(path: Path) -> dict[str, Any]:
    """Return ``ffprobe`` JSON for *path* (format + streams)."""
    ffprobe = _require_tool("ffprobe")
    result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(result.stdout)


def _streams(probe: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    return tuple(probe.get("streams", []))


# ── Fixtures ───────────────────────────────────────────────────────────────


@pytest.fixture
def renderer_binary() -> Path:
    """Yield the renderer binary path; skip if not built."""
    binary = _find_renderer_binary()
    if binary is None:
        pytest.skip(
            "docshort-renderer release binary not found — build with "
            "'cargo build --release --manifest-path renderer/Cargo.toml'"
        )
    return binary


@pytest.fixture
def ffprobe_tool() -> str:
    """Yield the ffprobe path; skip if unavailable."""
    return _require_tool("ffprobe")


@pytest.fixture
def pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    renderer_binary: Path,
) -> tuple[WorkflowEngine, Path, str]:
    """Build the real pipeline in a fresh project; yield (engine, project, narration_id)."""
    project_dir = tmp_path / "golden-project"
    pm = ProjectManager()
    ctx = pm.create_project("golden-e2e", project_dir)

    cfg = Config()
    asset_mgr = AssetManager(ctx, cfg.assets)

    narration_id = narration_asset_id(_NARRATION_TEXT)
    audio_dir = project_dir / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    wav_path = audio_dir / f"{narration_id}.wav"
    _write_silent_wav(wav_path)
    asset_mgr.register_asset(
        f"local://assets/audio/{narration_id}.wav",
        asset_id=narration_id,
    )

    provider = _StubLLMProvider()
    timeline_gen = TimelineGenerator(asset_manager=asset_mgr, config=cfg)
    director = AIDirector(
        script_generator=ScriptGenerator(provider=provider),
        scene_planner=ScenePlanner(provider=provider),
        timeline_generator=timeline_gen,
        asset_manager=asset_mgr,
    )
    renderer = Renderer(
        provider=RustRendererProvider(
            config=RustProviderConfig(
                executable_path=str(renderer_binary),
                timeout_seconds=120.0,
                render_timeout_seconds=120.0,
            )
        ),
        provider_name="rust_renderer",
        model="v1.0",
    )
    engine = WorkflowEngine(
        ai_director=director,
        renderer=renderer,
        asset_manager=asset_mgr,
    )

    # The FINALIZING stage writes exports/ relative to the cwd.
    monkeypatch.chdir(project_dir)
    return engine, project_dir, narration_id


# ── Tests ──────────────────────────────────────────────────────────────────


def test_golden_e2e_renders_valid_mp4(
    pipeline: tuple[WorkflowEngine, Path, str],
    ffprobe_tool: str,
) -> None:
    """Prompt → Workflow → AITL → Renderer → MP4 produces a valid file."""
    engine, _, _ = pipeline
    request = WorkflowRequest(
        project_id="golden-e2e",
        prompt="Create a golden test documentary.",
        target_duration_seconds=3.0,
    )

    result = engine.execute(request)

    # Exit code 0 / no crash: workflow completed, renderer reported success
    assert result.status == WorkflowStatus.COMPLETED
    assert result.renderer_result is not None
    assert result.renderer_result.success is True

    output = Path(result.renderer_result.output_path)
    assert output.exists(), f"MP4 not produced: {output}"
    assert output.stat().st_size > 0

    # Video stream valid (h264)
    video_streams = [s for s in _streams(_ffprobe(output)) if s.get("codec_type") == "video"]
    assert video_streams, "no video stream in output"
    assert video_streams[0]["codec_name"] == "h264"

    # Audio stream valid (aac, narration mixed in)
    audio_streams = [s for s in _streams(_ffprobe(output)) if s.get("codec_type") == "audio"]
    assert audio_streams, "no audio stream in output"
    assert audio_streams[0]["codec_name"] == "aac"

    # Duration valid
    duration = float(_ffprobe(output)["format"]["duration"])
    assert duration > 0.0
    assert 1.0 <= duration <= 10.0, f"unexpected duration: {duration}"


def test_golden_e2e_metadata_is_deterministic(
    pipeline: tuple[WorkflowEngine, Path, str],
    ffprobe_tool: str,
) -> None:
    """Two identical renders produce identical stream metadata."""
    engine, _, _ = pipeline
    request = WorkflowRequest(
        project_id="golden-e2e",
        prompt="Create a golden test documentary.",
        target_duration_seconds=3.0,
    )

    first = engine.execute(request)
    second = engine.execute(request)

    assert first.renderer_result is not None
    assert second.renderer_result is not None
    first_output = Path(first.renderer_result.output_path)
    second_output = Path(second.renderer_result.output_path)

    first_probe = _ffprobe(first_output)
    second_probe = _ffprobe(second_output)

    first_streams = _streams(first_probe)
    second_streams = _streams(second_probe)
    assert len(first_streams) == len(second_streams)

    for a, b in zip(first_streams, second_streams, strict=True):
        for key in ("codec_type", "codec_name", "width", "height", "sample_rate"):
            assert a.get(key) == b.get(key), f"stream metadata differs: {key}"

    first_duration = float(first_probe["format"]["duration"])
    second_duration = float(second_probe["format"]["duration"])
    assert abs(first_duration - second_duration) < 0.05
