"""Generate CLI command — execute the full production pipeline.

Thin wrapper around ``WorkflowEngine``.
No business logic, no orchestration duplication, no architecture redesign.
"""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path
from typing import Any

from docshort.assets.manager import AssetManager
from docshort.config.manager import ConfigManager
from docshort.config.models import AIConfig
from docshort.project import ProjectManager
from docshort.project.exceptions import ProjectError
from docshort.workflow import WorkflowEngine, WorkflowRequest, WorkflowResult
from docshort.workflow.models import WorkflowProgress, WorkflowStage, WorkflowStatus

# ── Exit codes ────────────────────────────────────────────────────────────

SUCCESS = 0
ERROR_VALIDATION = 1
ERROR_WORKFLOW = 2
ERROR_RENDERER = 3
ERROR_CANCELLED = 130

# ── Human-friendly stage labels ──────────────────────────────────────────

_STAGE_LABELS: dict[WorkflowStage, str] = {
    WorkflowStage.VALIDATION: "Validation",
    WorkflowStage.AI_DIRECTOR: "AI Generation",
    WorkflowStage.FINALIZING: "Rendering",
}


# ── Public command ────────────────────────────────────────────────────────


def cmd_generate(
    path: str | None = None,
    prompt: str | None = None,
    duration: float | None = None,
    style: str | None = None,
    audience: str | None = None,
    tone: str | None = None,
    language: str = "en",
    json_output: bool = False,
) -> int:
    """Execute the full production pipeline from the CLI.

    Args:
        path: Project root directory (``None`` means cwd).
        prompt: User prompt for the AI pipeline.
        duration: Target duration in seconds (overrides config).
        style: Script style (overrides default).
        audience: Target audience (overrides default).
        tone: Script tone (overrides config default).
        language: ISO 639-1 language code.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        Exit code: ``0`` success, ``1`` validation/config error,
        ``2`` workflow failure, ``3`` renderer failure,
        ``130`` user cancelled.

    """
    start_time: float = time.perf_counter()

    # ── 1. Load project ────────────────────────────────────────────────
    pm = ProjectManager()
    target = Path(path).resolve() if path else Path.cwd()
    try:
        ctx = pm.open_project(target)
    except ProjectError as exc:
        _emit_error(str(exc), json_output)
        return ERROR_VALIDATION

    project_id: str = ctx.metadata.project_id

    # ── 2. Load config ─────────────────────────────────────────────────
    cm = ConfigManager()
    try:
        cfg = cm.load()
    except Exception as exc:
        _emit_error(f"Configuration load failed: {exc}", json_output)
        return ERROR_VALIDATION

    # ── 3. Create LLM provider ─────────────────────────────────────────
    try:
        provider = _create_provider(cfg.ai)
    except ValueError as exc:
        _emit_error(str(exc), json_output)
        return ERROR_VALIDATION

    # ── 4. Build pipeline dependencies ─────────────────────────────────
    from docshort.ai_director import AIDirector
    from docshort.planner import ScenePlanner
    from docshort.script_generator import ScriptGenerator
    from docshort.timeline_generator import TimelineGenerator

    script_gen = ScriptGenerator(provider=provider)
    scene_planner = ScenePlanner(provider=provider)
    asset_mgr = AssetManager(ctx, cfg.assets)
    timeline_gen = TimelineGenerator(
        asset_manager=asset_mgr,
        config=cfg,
        music_search_service=_create_music_search_service(cfg),
    )

    director = AIDirector(
        script_generator=script_gen,
        scene_planner=scene_planner,
        timeline_generator=timeline_gen,
        asset_manager=asset_mgr,
    )

    # 4b. Build renderer
    from docshort.renderer import Renderer
    from docshort.renderer.providers import RustRendererProvider

    renderer = Renderer(
        provider=RustRendererProvider(),
        provider_name="rust_renderer",
        model="v1.0",
    )

    engine = WorkflowEngine(
        ai_director=director,
        renderer=renderer,
        asset_manager=asset_mgr,
    )

    # ── 5. Build request ───────────────────────────────────────────────
    resolved_prompt = prompt or ""
    resolved_duration = duration or float(cfg.project.duration)
    resolved_tone = tone or cfg.project.default_tone
    resolved_style = style or "documentary"
    resolved_audience = audience or "general"

    request = WorkflowRequest(
        project_id=project_id,
        prompt=resolved_prompt,
        language=language,
        target_duration_seconds=resolved_duration,
        style=resolved_style,
        audience=resolved_audience,
        tone=resolved_tone,
    )

    # ── 6. Setup Ctrl+C handler ────────────────────────────────────────
    # We use a mutable container to share state between the signal
    # handler and the outer scope.  When SIGINT arrives we flip the
    # flag and build a fresh cancelled request.
    _cancelled: list[bool] = [False]

    def _on_signal(_signum: int, _frame: Any) -> None:
        if not _cancelled[0]:
            _cancelled[0] = True
            print("\nCancelling...", file=sys.stderr)

    original_sigint = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, _on_signal)

    # ── 7. Execute pipeline with progress ──────────────────────────────
    result: WorkflowResult | None = None
    try:
        if not json_output:
            print("  Initializing...")

        # On SIGINT, rebuild request with cancelled=True (frozen dataclass)
        active_request = request
        if _cancelled[0]:
            active_request = WorkflowRequest(
                project_id=request.project_id,
                prompt=request.prompt,
                language=request.language,
                target_duration_seconds=request.target_duration_seconds,
                style=request.style,
                audience=request.audience,
                tone=request.tone,
                cancelled=True,
            )

        result = engine.execute(
            active_request,
            progress_callback=_make_progress_callback(json_output),
        )

    except Exception as exc:
        signal.signal(signal.SIGINT, original_sigint)
        elapsed = time.perf_counter() - start_time
        # Distinguish renderer failures from pipeline failures
        from docshort.workflow import WorkflowExecutionError

        exit_code = ERROR_WORKFLOW
        if isinstance(exc, WorkflowExecutionError) and exc.stage == "finalizing":
            exit_code = ERROR_RENDERER
        if json_output:
            _emit_json({"error": str(exc), "elapsed_seconds": round(elapsed, 1)})
        else:
            prefix = "  ✗ Renderer failed" if exit_code == ERROR_RENDERER else "  ✗ Pipeline failed"
            print(f"{prefix}: {exc}")
            print(f"\n  Elapsed: {elapsed:.1f}s")
        return exit_code

    finally:
        signal.signal(signal.SIGINT, original_sigint)

    # ── 8. Handle result ───────────────────────────────────────────────
    assert result is not None
    elapsed = time.perf_counter() - start_time

    if result.status == WorkflowStatus.CANCELLED:
        if json_output:
            _emit_json({"status": "cancelled", "elapsed_seconds": round(elapsed, 1)})
        else:
            print("\n  Cancelled.")
            print(f"\n  Elapsed: {elapsed:.1f}s")
        return ERROR_CANCELLED

    if result.status == WorkflowStatus.FAILED:
        error_msg = "Workflow execution failed"
        if result.stage_summaries:
            last = result.stage_summaries[-1]
            if last.error_message:
                error_msg = last.error_message
        if json_output:
            _emit_json(
                {
                    "status": "failed",
                    "error": error_msg,
                    "elapsed_seconds": round(elapsed, 1),
                }
            )
        else:
            print(f"\n  ✗ {error_msg}")
            print(f"\n  Elapsed: {elapsed:.1f}s")
        return ERROR_WORKFLOW

    # ── 9. Success ─────────────────────────────────────────────────────
    # Determine output path from renderer result or fallback
    output_path = target / "exports" / f"{project_id}.mp4"

    if json_output:
        output_data: dict[str, Any] = {
            "status": "completed",
            "project_id": project_id,
            "total_time_ms": result.total_time_ms,
            "elapsed_seconds": round(elapsed, 1),
        }
        if result.renderer_result is not None:
            output_data["output_path"] = getattr(result.renderer_result, "output_path", "")
        _emit_json(output_data)
    else:
        print("\n  Done.")
        if result.renderer_result is not None:
            rpath = getattr(result.renderer_result, "output_path", "")
            if rpath:
                output_path = Path(rpath)
        print("  Output:")
        print(f"    {output_path}")
        print("\n  Elapsed:")
        print(f"    {elapsed:.1f}s")

    return SUCCESS


# ── LLM Provider resolution ──────────────────────────────────────────────


def _create_music_search_service(cfg: Any) -> Any:
    """Build the music search service for background-music production.

    Uses the Freesound provider when a token is configured (either in
    ``assets.stock_source_config.freesound.api_key`` or the
    ``FREESOUND_API_KEY`` environment variable).  Returns ``None``
    when no token is configured so generation stays narration-only.

    The import is deferred so a missing API key does not pull the
    search-service dependency chain into every ``docshort generate``
    run that does not use music.
    """
    try:
        freesound_cfg = cfg.assets.stock_source_config.freesound
    except AttributeError:
        freesound_cfg = None
    if freesound_cfg is not None and not freesound_cfg.enabled:
        return None

    # Env var takes precedence, then config (mirrors _create_provider).
    api_key = os.environ.get("FREESOUND_API_KEY") or ""
    if not api_key and freesound_cfg is not None and freesound_cfg.api_key:
        api_key = freesound_cfg.api_key
    if not api_key:
        return None

    from docshort.assets.search import AssetSearchService, FreesoundProviderAdapter
    from docshort.cache import Cache
    from docshort.plugins import PluginManager

    service = AssetSearchService(
        plugin_manager=PluginManager(),
        cache=Cache(),
    )
    service.register_provider(FreesoundProviderAdapter(api_key=api_key, cache=Cache()))
    return service


def _create_provider(ai_cfg: AIConfig) -> Any:
    """Create an LLM provider from configuration and environment.

    Resolution order:

    1. ``OPENAI_API_KEY`` env var → ``OpenAIProvider``
    2. ``OLLAMA_HOST`` env var → ``OllamaProvider``
    3. Config ``ai.api_key`` → ``OpenAIProvider`` (using config model/endpoint)
    4. ``GEMINI_API_KEY`` env var → ``GeminiProvider``

    Raises:
        ValueError: If no provider can be configured.

    """
    from docshort.script_generator.providers import GeminiProvider, OllamaProvider, OpenAIProvider

    # 1. OpenAI API key from env
    openai_key = os.environ.get("OPENAI_API_KEY")
    if openai_key:
        return OpenAIProvider(api_key=openai_key)

    # 2. Ollama (local, no API key needed)
    ollama_host = os.environ.get("OLLAMA_HOST")
    if ollama_host:
        return OllamaProvider(base_url=ollama_host)

    # 3. Config-based OpenAI
    if ai_cfg.api_key:
        return OpenAIProvider(api_key=ai_cfg.api_key, model=ai_cfg.model)

    # 4. Gemini
    gemini_key = os.environ.get("GEMINI_API_KEY")
    if gemini_key:
        return GeminiProvider(api_key=gemini_key)

    raise ValueError(
        "No LLM provider configured.\n\n"
        "  Set OPENAI_API_KEY, OLLAMA_HOST, or GEMINI_API_KEY\n"
        "  in your environment, or configure ai.api_key in docshort.yaml.\n"
    )


# ── Progress callback factory ─────────────────────────────────────────────


def _make_progress_callback(json_output: bool) -> Any:
    """Return a progress callback for WorkflowEngine execution.

    In human-readable mode, prints checkmarks as stages complete.
    In JSON mode, accumulates progress for final output.
    """

    def _on_progress(progress: WorkflowProgress) -> None:
        if json_output:
            return  # JSON mode — no real-time progress

        if progress.status == WorkflowStatus.COMPLETED:
            label = _STAGE_LABELS.get(
                progress.stage,
                progress.stage.value.replace("_", " ").title(),
            )
            print(f"  ✓ {label}")
            sys.stdout.flush()
        elif progress.status == WorkflowStatus.FAILED:
            print(f"  ✗ {progress.message}")

    return _on_progress


# ── Output helpers ────────────────────────────────────────────────────────


def _emit_error(message: str, json_output: bool) -> None:
    """Emit an error message to stderr."""
    if json_output:
        import json

        json.dump({"error": message}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"Error: {message}", file=sys.stderr)


def _emit_json(data: dict[str, Any]) -> None:
    """Emit a JSON object to stdout."""
    import json

    json.dump(data, sys.stdout, indent=2)
    sys.stdout.write("\n")
