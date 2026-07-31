#!/usr/bin/env python3
"""Release check gate (TASK-043 M2).

Validates a DocShort v0.1.0 release candidate from a clean environment:

1. Install the package into a fresh virtual environment.
2. ``docshort version`` reports 0.1.0.
3. The CLI exposes the expected subcommands.
4. The ``docshort-renderer`` binary is discoverable (repo release
   build or on PATH).

Exit code 0 = all checks pass; non-zero = a check failed.

Usage:
    python scripts/release_check.py [--renderer-path PATH]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_EXPECTED_VERSION = "0.1.0"
_EXPECTED_SUBCOMMANDS = {
    "init",
    "project",
    "asset",
    "timeline",
    "doctor",
    "generate",
    "version",
}
_RENDERER_NAME = "docshort-renderer"
_RENDERER_WINDOWS = f"{_RENDERER_NAME}.exe"


def _find_renderer_binary() -> Path | None:
    """Locate the release renderer binary in repo build dir or PATH."""
    candidates = [
        _REPO_ROOT / "renderer" / "target" / "release" / _RENDERER_WINDOWS,
        _REPO_ROOT / "renderer" / "target" / "release" / _RENDERER_NAME,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    found = shutil.which(_RENDERER_NAME)
    return Path(found) if found else None


def _step(name: str) -> None:
    print(f"\n[{name}]")


def main() -> int:
    """Run the release checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--renderer-path",
        type=Path,
        default=None,
        help="explicit path to the docshort-renderer binary",
    )
    args = parser.parse_args()

    failures: list[str] = []

    _step("1/4 clean-environment install")
    with tempfile.TemporaryDirectory(prefix="docshort-release-") as tmp:
        venv_dir = Path(tmp) / "venv"
        result = subprocess.run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            failures.append(f"venv creation failed: {result.stderr}")
            print(f"    FAILED: {result.stderr}")
            _print_failures(failures)
            return 1

        python = (
            venv_dir / "Scripts" / "python.exe"
            if sys.platform == "win32"
            else venv_dir / "bin" / "python"
        )

        result = subprocess.run(
            [str(python), "-m", "pip", "install", "--quiet", str(_REPO_ROOT)],
            capture_output=True,
            text=True,
            timeout=900,
        )
        if result.returncode != 0:
            failures.append(f"pip install failed: {result.stderr[-2000:]}")
            print(f"    FAILED: {result.stderr[-2000:]}")
            _print_failures(failures)
            return 1
        print("    installed into fresh venv")

        _step("2/4 version")
        result = subprocess.run(
            [str(python), "-m", "docshort", "version"],
            capture_output=True,
            text=True,
        )
        version_output = (result.stdout + result.stderr).strip()
        if result.returncode != 0 or _EXPECTED_VERSION not in version_output:
            failures.append(f"version check failed (want {_EXPECTED_VERSION}): {version_output}")
            print(f"    FAILED: {version_output}")
        else:
            print(f"    {version_output}")

        _step("3/4 CLI subcommands")
        result = subprocess.run(
            [str(python), "-m", "docshort", "--help"],
            capture_output=True,
            text=True,
        )
        help_text = result.stdout + result.stderr
        missing = sorted(sub for sub in _EXPECTED_SUBCOMMANDS if sub not in help_text)
        if result.returncode != 0 or missing:
            failures.append(f"CLI missing subcommands: {missing}; rc={result.returncode}")
            print(f"    FAILED: missing {missing}")
        else:
            print("    all expected subcommands present")

    _step("4/4 renderer binary discovery")
    renderer = args.renderer_path or _find_renderer_binary()
    if renderer is None or not Path(renderer).is_file():
        failures.append(
            "docshort-renderer binary not found (build with "
            "`cargo build --release --manifest-path renderer/Cargo.toml`)"
        )
        print("    FAILED: binary not found")
    else:
        print(f"    {Path(renderer)}")

    _print_failures(failures)
    return 1 if failures else 0


def _print_failures(failures: list[str]) -> None:
    """Print the failure summary and overall result."""
    if failures:
        print("\nRelease check FAILED:")
        for failure in failures:
            print(f"  - {failure}")
    else:
        print("\nRelease check PASSED")


if __name__ == "__main__":
    sys.exit(main())
