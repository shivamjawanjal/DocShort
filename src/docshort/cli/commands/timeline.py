"""Timeline Engine CLI commands.

Thin wrappers around ``TimelineEngine``.  No business logic lives here.
Each command resolves the project, loads the timeline, and delegates
to the appropriate ``TimelineEngine`` method.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from docshort.project import ProjectManager
from docshort.project.exceptions import ProjectError
from docshort.timeline.engine import TimelineEngine
from docshort.timeline.exceptions import TimelineError

SUCCESS = 0
ERROR = 1


# ── Shared Helper ────────────────────────────────────────────────────────


def _get_timeline_engine(
    path: str | None,
) -> tuple[TimelineEngine, Path]:
    """Open a project and return a loaded ``TimelineEngine`` for it.

    Args:
        path: Project root directory (``None`` means cwd).

    Returns:
        Tuple of ``(TimelineEngine, project_root)``.

    Raises:
        ProjectError: If the project cannot be opened.
        TimelineError: If the timeline cannot be loaded.

    """
    pm = ProjectManager()
    target = Path(path).resolve() if path else Path.cwd()
    ctx = pm.open_project(target)
    engine = ctx.timeline_engine
    if engine is None:
        raise TimelineError("No timeline engine available for this project")
    return engine, ctx.project_root


# ── Commands ─────────────────────────────────────────────────────────────


def cmd_info(
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Display timeline metadata summary.

    Args:
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        engine, _root = _get_timeline_engine(path)
    except (ProjectError, TimelineError) as exc:
        _emit_error(str(exc), json_output)
        return ERROR

    tl = engine.timeline
    if tl is None:
        _emit({"status": "no_timeline_loaded"}, json_output)
        return SUCCESS

    info: dict[str, Any] = {
        "schema_version": tl.timeline_version,
        "scene_count": len(tl.scenes),
        "total_segments": tl.total_segments(),
        "metadata": tl.metadata or {},
    }
    duration = tl.total_duration()
    if duration is not None:
        info["total_duration_ticks"] = duration.value
        info["total_duration_seconds"] = round(
            duration.value / duration.rate,
            3,
        )
        info["fps"] = duration.rate

    _emit(info, json_output)
    return SUCCESS


def cmd_validate(
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Validate the timeline against structural rules.

    Args:
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` if valid, ``1`` otherwise.

    """
    try:
        engine, _root = _get_timeline_engine(path)
    except (ProjectError, TimelineError) as exc:
        _emit_error(str(exc), json_output)
        return ERROR

    report = engine.validate()
    result: dict[str, Any] = {
        "valid": report.valid,
        "error_count": len(report.errors),
        "warning_count": len(report.warnings),
        "execution_summary": report.execution_summary,
    }
    if report.errors:
        result["errors"] = [
            {"rule": e.rule, "message": e.message, "severity": e.severity} for e in report.errors
        ]
    if report.warnings:
        result["warnings"] = [
            {"rule": w.rule, "message": w.message, "severity": w.severity} for w in report.warnings
        ]

    _emit(result, json_output)
    return SUCCESS if report.valid else ERROR


def cmd_export(
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Export the timeline as AITL JSON to stdout.

    Args:
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        engine, _root = _get_timeline_engine(path)
    except (ProjectError, TimelineError) as exc:
        _emit_error(str(exc), json_output)
        return ERROR

    try:
        exported = engine.serialize()
    except TimelineError as exc:
        _emit_error(str(exc), json_output)
        return ERROR

    sys.stdout.write(exported)
    sys.stdout.write("\n")
    return SUCCESS


def cmd_stats(
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Show aggregate timeline statistics.

    Args:
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        engine, _root = _get_timeline_engine(path)
    except (ProjectError, TimelineError) as exc:
        _emit_error(str(exc), json_output)
        return ERROR

    tl = engine.timeline
    if tl is None:
        _emit({"status": "no_timeline_loaded"}, json_output)
        return SUCCESS

    stats: dict[str, Any] = {
        "scene_count": len(tl.scenes),
        "total_segments": tl.total_segments(),
    }

    # Per-track-kind counts
    kind_counts: dict[str, int] = {}
    total_track_count = 0
    for scene in tl.scenes:
        for track in scene.tracks:
            total_track_count += 1
            kind_counts[track.kind] = kind_counts.get(track.kind, 0) + 1
    stats["track_count"] = total_track_count
    stats["tracks_by_kind"] = kind_counts

    # Duration info
    duration = tl.total_duration()
    if duration is not None:
        stats["total_duration_ticks"] = duration.value
        stats["total_duration_seconds"] = round(
            duration.value / duration.rate,
            3,
        )
        stats["fps"] = duration.rate

    # Per-scene segment counts
    stats["segments_per_scene"] = []
    for sc in tl.scenes:
        sc_segs = sum(len(trk.segments) for trk in sc.tracks)
        stats["segments_per_scene"].append(
            {
                "scene_id": sc.id,
                "scene_name": sc.name,
                "segment_count": sc_segs,
            }
        )

    _emit(stats, json_output)
    return SUCCESS


# ── Output Helpers ───────────────────────────────────────────────────────


def _emit(data: dict[str, Any], json_output: bool) -> None:
    """Emit structured output to stdout."""
    if json_output:
        json.dump(data, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        _print_human(data)


def _emit_error(
    message: str,
    json_output: bool,
) -> None:
    """Emit an error message."""
    if json_output:
        json.dump({"error": message}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"Error: {message}", file=sys.stderr)


def _print_human(data: dict[str, Any]) -> None:
    """Pretty-print a dictionary for human consumption."""
    for key, value in data.items():
        if isinstance(value, list) and value:
            print(f"{key}:")
            for item in value:
                if isinstance(item, dict):
                    for k, v in item.items():
                        print(f"  {k}: {v}")
                else:
                    print(f"  - {item}")
        elif isinstance(value, dict):
            print(f"{key}:")
            for k, v in value.items():
                print(f"  {k}: {v}")
        elif isinstance(value, bool):
            print(f"{key}: {'yes' if value else 'no'}")
        elif value is not None:
            print(f"{key}: {value}")
