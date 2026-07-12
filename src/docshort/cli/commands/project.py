"""Project lifecycle CLI commands.

Thin wrappers around ``ProjectManager``. No business logic lives here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from docshort.project import ProjectManager
from docshort.project.exceptions import ProjectError, ProjectNotFoundError

SUCCESS = 0
ERROR = 1


def cmd_init(
    name: str,
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Initialize a new DocShort project."""
    pm = ProjectManager()
    target = Path(path).resolve() if path else Path.cwd() / name

    try:
        ctx = pm.create_project(name, target)
    except ProjectError as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    info = {
        "status": "created",
        "project_id": ctx.metadata.project_id,
        "name": ctx.metadata.name,
        "root": str(ctx.project_root),
    }
    _emit(info, json_output)
    return SUCCESS


def cmd_info(
    path: str | None = None,
    json_output: bool = False,
) -> int:
    """Display project metadata summary."""
    pm = ProjectManager()
    target = Path(path).resolve() if path else Path.cwd()

    try:
        info = pm.project_info(target)
    except ProjectError as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    _emit(info, json_output)
    return SUCCESS


def cmd_doctor(
    path: str | None = None,
    strict: bool = False,
    json_output: bool = False,
) -> int:
    """Validate project structural integrity."""
    pm = ProjectManager()
    target = Path(path).resolve() if path else Path.cwd()

    try:
        report = pm.validate_project(target, strict=strict)
    except ProjectError as exc:
        _emit_error(str(exc), json_output, exc)
        return ERROR

    result = {
        "valid": report.valid,
        "missing_dirs": report.missing_dirs,
        "missing_files": report.missing_files,
        "checksum_mismatches": [
            {"path": p, "expected": e, "actual": a}
            for p, e, a in report.checksum_mismatches
        ],
        "errors": report.errors,
    }
    _emit(result, json_output)

    if not report.valid:
        return ERROR
    return SUCCESS


def _emit(data: dict[str, Any], json_output: bool) -> None:
    if json_output:
        json.dump(data, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        _print_human(data)


def _emit_error(message: str, json_output: bool, exc: ProjectError | None = None) -> None:
    if json_output:
        json.dump({"error": message}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        if isinstance(exc, ProjectNotFoundError):
            _print_project_not_found_help(exc.path)
        else:
            print(f"Error: {message}", file=sys.stderr)


def _print_project_not_found_help(path: str) -> None:
    print("No DocShort project was found in:", file=sys.stderr)
    print(file=sys.stderr)
    print(f"    {path}", file=sys.stderr)
    print(file=sys.stderr)
    print("Create a new project:", file=sys.stderr)
    print(file=sys.stderr)
    print("    docshort init my-project", file=sys.stderr)
    print(file=sys.stderr)
    print("Or change into an existing project directory.", file=sys.stderr)
    print(file=sys.stderr)
    print("Run:", file=sys.stderr)
    print(file=sys.stderr)
    print("    docshort init --help", file=sys.stderr)
    print(file=sys.stderr)
    print("for more information.", file=sys.stderr)


def _print_human(data: dict[str, Any]) -> None:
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
