"""Asset Manager CLI commands.

Thin wrappers around ``AssetManager``.  No business logic lives here.
Each command resolves the project, loads configuration, and delegates
to the appropriate ``AssetManager`` method.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from docshort.assets.manager import AssetManager
from docshort.assets.types import AssetStatus, AssetType
from docshort.config.manager import ConfigManager
from docshort.project import ProjectManager
from docshort.project.exceptions import ProjectError

SUCCESS = 0
ERROR = 1


# ── Shared Helper ────────────────────────────────────────────────────────


def _get_asset_manager(
    path: str | None,
) -> tuple[AssetManager, Path]:
    """Open a project and return an ``AssetManager`` for it.

    Args:
        path: Project root directory (``None`` means cwd).

    Returns:
        Tuple of ``(AssetManager, project_root)``.

    Raises:
        ProjectError: If the project cannot be opened.
        FileNotFoundError: If no ``project.yaml`` is found.

    """
    pm = ProjectManager()
    target = Path(path).resolve() if path else Path.cwd()

    cm = ConfigManager()
    cfg = cm.load()
    ctx = pm.open_project(target)
    return AssetManager(ctx, cfg.assets), ctx.project_root


# ── Commands ─────────────────────────────────────────────────────────────


def cmd_import(
    uri: str,
    *,
    path: str | None = None,
    target_dir: str | None = None,
    json_output: bool = False,
) -> int:
    """Import an external file into the project asset directory.

    Resolves the URI, copies the file into ``assets/``, computes
    SHA-256, registers it in the asset index, and returns the new
    asset record.

    Args:
        uri: Source URI (e.g. ``/path/to/image.jpg``).
        path: Project root directory.
        target_dir: Optional subdirectory within ``assets/``.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        am, _project_root = _get_asset_manager(path)
        asset = am.import_asset(uri, target_dir=target_dir)
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    _emit(asset.to_dict(), json_output)
    return SUCCESS


def cmd_list(
    *,
    path: str | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    json_output: bool = False,
) -> int:
    """List registered assets, optionally filtered by type or status.

    Args:
        path: Project root directory.
        asset_type: Filter by asset type (e.g. ``image``, ``video``).
        status: Filter by status (e.g. ``ready``, ``in_use``).
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        am, _project_root = _get_asset_manager(path)

        type_filter = AssetType(asset_type) if asset_type else None
        status_filter = AssetStatus(status) if status else None

        assets = am.list_assets(asset_type=type_filter, status=status_filter)
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    result = {
        "count": len(assets),
        "assets": [a.to_dict() for a in assets],
    }
    _emit(result, json_output)
    return SUCCESS


def cmd_info(
    asset_id: str,
    *,
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Display detailed information about a single asset.

    Args:
        asset_id: Asset UUID.
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        am, _project_root = _get_asset_manager(path)
        asset = am.find_asset(asset_id, by="id")
        if asset is None:
            _emit_error(
                f"Asset '{asset_id}' not found",
                json_output,
            )
            return ERROR
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    _emit(asset.to_dict(), json_output)
    return SUCCESS


def cmd_validate(
    asset_id: str | None = None,
    *,
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Validate asset file integrity and checksum.

    If *asset_id* is provided, validates that single asset.
    Otherwise validates all registered assets.

    Args:
        asset_id: Optional asset UUID.  If ``None``, validates all.
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` if all validations pass, ``1`` otherwise.

    """
    try:
        am, _project_root = _get_asset_manager(path)

        if asset_id is not None:
            report = am.validate_asset(asset_id)
            result = {
                "total": 1,
                "valid": 1 if report.valid else 0,
                "invalid": 0 if report.valid else 1,
                "reports": [_report_to_dict(report)],
            }
        else:
            assets = am.list_assets()
            reports = []
            valid_count = 0
            for asset in assets:
                r = am.validate_asset(asset.id)
                reports.append(_report_to_dict(r))
                if r.valid:
                    valid_count += 1

            result = {
                "total": len(assets),
                "valid": valid_count,
                "invalid": len(assets) - valid_count,
                "reports": reports,
            }
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    _emit(result, json_output)

    invalid_count: int = result["invalid"]  # type: ignore[assignment]
    if invalid_count > 0:
        return ERROR
    return SUCCESS


def cmd_export(
    asset_id: str,
    destination: str,
    *,
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Copy a project asset to an external destination.

    Args:
        asset_id: Asset UUID.
        destination: Absolute output path.
        path: Project root directory.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        am, _project_root = _get_asset_manager(path)
        dest_path = am.export_asset(asset_id, destination)
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    result = {
        "asset_id": asset_id,
        "destination": str(dest_path),
        "exists": dest_path.exists(),
    }
    _emit(result, json_output)
    return SUCCESS


def cmd_remove(
    asset_id: str,
    *,
    path: str | None = None,
    delete_file: bool = False,
    json_output: bool = False,
) -> int:
    """Remove an asset from the project index.

    Args:
        asset_id: Asset UUID.
        path: Project root directory.
        delete_file: If ``True``, also delete the file from disk.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        am, _project_root = _get_asset_manager(path)
        am.remove_asset(asset_id, delete_file=delete_file)
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    result = {
        "status": "removed",
        "asset_id": asset_id,
        "file_deleted": delete_file,
    }
    _emit(result, json_output)
    return SUCCESS


def cmd_discover(
    *,
    path: str | None = None,
    auto_register: bool = False,
    json_output: bool = False,
) -> int:
    """Scan the assets directory for unregistered files.

    Args:
        path: Project root directory.
        auto_register: If ``True``, automatically register discovered files.
        json_output: Emit JSON instead of human-readable output.

    Returns:
        ``0`` on success, ``1`` on error.

    """
    try:
        am, _project_root = _get_asset_manager(path)
        discovered = am.discover_assets(auto_register=auto_register)
    except (ProjectError, Exception) as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    result = {
        "count": len(discovered),
        "auto_register": auto_register,
        "assets": [a.to_dict() for a in discovered],
    }
    _emit(result, json_output)
    return SUCCESS


# ── Output Helpers ───────────────────────────────────────────────────────


def _report_to_dict(report: Any) -> dict[str, Any]:
    """Convert an ``AssetValidationReport`` to a dictionary."""
    return {
        "asset_id": report.asset_id,
        "valid": report.valid,
        "file_exists": report.file_exists,
        "checksum_valid": report.checksum_valid,
        "mime_valid": report.mime_valid,
        "errors": list(report.errors),
        "warnings": list(report.warnings),
    }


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
    exc: Exception | None = None,  # noqa: ARG001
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
        elif isinstance(value, bool):
            print(f"{key}: {'yes' if value else 'no'}")
        elif value is not None:
            print(f"{key}: {value}")
