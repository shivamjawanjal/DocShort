"""Workflow narration synthesis stage.

Synthesizes per-scene narration audio (WAV) for every narration plan
produced by the AI Director and registers the files with the
``AssetManager`` so the FINALIZING stage can resolve them into the
AITL ``assets`` array and the Rust renderer can mix them into the MP4.

Design:

    - Reuses the existing Narration module (``NarrationGenerator`` +
      ``KokoroProvider``).  No new TTS engine, no duplicated logic.
    - Runs inside the FINALIZING stage, immediately before asset
      resolution, because the narration asset ids are already fixed
      by the AI Director (``narration_asset_id()``) when the timeline
      was built; the timeline's ``NarrationClip`` segments reference
      exactly these ids.
    - Deterministic: identical narration text produces the identical
      asset id, and already-registered assets are skipped (cache
      reuse across runs).
    - No placeholders: if narration was planned but TTS is
      unavailable, raises ``WorkflowExecutionError`` instead of
      emitting fake or silent audio.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from docshort.assets.types import AssetType, OwnerType
from docshort.narration.models import NarrationRequest
from docshort.narration.narration_generator import NarrationGenerator
from docshort.narration.providers.kokoro_provider import KokoroProvider
from docshort.script_generator.models import (
    SceneScript,
    Script,
    narration_asset_id,
)
from docshort.telemetry import track
from docshort.workflow.exceptions import WorkflowExecutionError

# Matches KokoroProvider's default voice; used when the narration plan
# does not specify a voice_id.
_DEFAULT_VOICE: str = "af_heart"

_DEFAULT_LANGUAGE: str = "en"


@dataclass(frozen=True)
class NarrationPlanRef:
    """A narration plan extracted from the director result.

    Attributes:
        asset_id: Deterministic narration asset id (see
            ``narration_asset_id``).
        text: Narration text to synthesize.
        voice_id: Optional voice identifier from the plan.
        volume: Narration volume multiplier [0.0, 2.0].
        language: ISO 639-1 language code.

    """

    asset_id: str
    text: str
    voice_id: str | None = None
    volume: float = 1.0
    language: str = _DEFAULT_LANGUAGE


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------


def collect_narration_plans(director_result: Any) -> list[NarrationPlanRef]:
    """Extract narration plans from a director result.

    Walks ``director_result.scene_result.story_plan.scenes`` and
    collects every scene with a non-empty ``narration`` plan.  The
    asset id is derived from the narration text via
    ``narration_asset_id`` — the same derivation the AI Director uses
    when building the timeline.

    Args:
        director_result: The AI Director result.

    Returns:
        Ordered list of narration plans (deduplicated by asset id).

    """
    scene_result = getattr(director_result, "scene_result", None)
    if scene_result is None:
        return []
    story_plan = getattr(scene_result, "story_plan", None)
    if story_plan is None:
        return []

    plans: list[NarrationPlanRef] = []
    seen: set[str] = set()
    for scene in getattr(story_plan, "scenes", []):
        narration = getattr(scene, "narration", None)
        if narration is None:
            continue
        text = str(getattr(narration, "text", "")).strip()
        if not text:
            continue
        asset_id = narration_asset_id(text)
        if asset_id in seen:
            continue
        seen.add(asset_id)
        plans.append(
            NarrationPlanRef(
                asset_id=asset_id,
                text=text,
                voice_id=getattr(narration, "voice_id", None),
                volume=float(getattr(narration, "volume", 1.0)),
                language=str(getattr(narration, "language", _DEFAULT_LANGUAGE)),
            )
        )
    return plans


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------


@track("narration.duration_ms")
def synthesize_narration_assets(
    director_result: Any,
    asset_manager: Any,
    generator: Any | None = None,
) -> list[str]:
    """Synthesize and register narration wavs referenced by the timeline.

    For each narration plan not yet registered, runs the
    ``NarrationGenerator`` with the ``KokoroProvider``, writes the wav
    into the project's ``assets/audio/`` directory, and registers it
    with the ``AssetManager`` under the plan's deterministic asset id.

    Args:
        director_result: The AI Director result (scene plans).
        asset_manager: An ``AssetManager`` instance.
        generator: Optional ``NarrationGenerator`` override (tests).

    Returns:
        List of newly synthesized asset ids (empty when the timeline
        has no narration).

    Raises:
        WorkflowExecutionError: If narration was planned but TTS is
            unavailable or generation fails.

    """
    plans = collect_narration_plans(director_result)
    if not plans:
        return []

    if generator is None:
        generator = _build_generator()
    audio_dir = asset_manager.ensure_directories(AssetType.AUDIO)
    synthesized: list[str] = []

    for plan in plans:
        # Cache reuse: already-registered assets are not re-synthesized.
        if asset_manager.find_asset(plan.asset_id, by="id") is not None:
            continue

        try:
            result = generator.generate(_narration_request(plan))
        except Exception as exc:
            raise WorkflowExecutionError(
                f"narration synthesis failed for '{plan.asset_id}': {exc}",
                stage="finalizing",
            ) from exc

        metadata = getattr(result, "metadata", None) or {}
        wav_bytes = metadata.get("audio_bytes")
        if not wav_bytes:
            raise WorkflowExecutionError(
                f"narration provider returned no audio for '{plan.asset_id}'.",
                stage="finalizing",
            )
        audio_bytes = cast(bytes, wav_bytes)

        wav_path = audio_dir / f"{plan.asset_id}.wav"
        wav_path.write_bytes(audio_bytes)

        relative = f"assets/audio/{plan.asset_id}.wav"
        asset_manager.register_asset(
            f"local://{relative}",
            source_uri=f"generated://{plan.asset_id}",
            owner=OwnerType.GENERATOR.value,
            generator=getattr(result, "provider", "narration"),
            asset_id=plan.asset_id,
        )
        synthesized.append(plan.asset_id)

    return synthesized


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_generator() -> NarrationGenerator:
    """Build the narration generator with the Kokoro TTS provider.

    The Kokoro provider lazily imports ``kokoro`` on first generate,
    raising a clear ``NarrationProviderError`` when the optional TTS
    dependencies are not installed.

    Returns:
        A configured ``NarrationGenerator``.

    """
    provider = KokoroProvider()
    return NarrationGenerator(
        provider=provider,
        provider_name="kokoro",
        model="kokoro-82m",
    )


def _single_scene_script(text: str, language: str) -> Script:
    """Build a single-scene ``Script`` for per-scene narration.

    ``NarrationBuilder`` only reads ``script.scenes[].narration``, so
    one scene per plan yields exactly the plan's text for synthesis.

    Args:
        text: Narration text for the scene.
        language: ISO 639-1 language code.

    Returns:
        A minimal ``Script`` with a single scene.

    """
    return Script(
        title="narration",
        scenes=[
            SceneScript(
                id=f"narration-{language}",
                narration=text,
                visual_description="",
                estimated_duration_seconds=10.0,
            )
        ],
        total_duration_seconds=0.0,
        language=language,
    )


def _narration_request(plan: NarrationPlanRef) -> NarrationRequest:
    """Build a ``NarrationRequest`` for a single narration plan.

    Args:
        plan: The narration plan.

    Returns:
        A validated ``NarrationRequest``.

    """
    return NarrationRequest(
        script=_single_scene_script(plan.text, plan.language),
        language=plan.language,
        voice=plan.voice_id or _DEFAULT_VOICE,
        volume=plan.volume,
    )
