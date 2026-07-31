#!/usr/bin/env python3
"""Release benchmark gate (TASK-043 M4).

Runs the performance gates that block a DocShort v0.1.0 release:

1. Python timing benchmarks (``src/tests/test_performance.py``) — the
   timeline generator targets (100 scenes < 2s, 500 scenes < 10s).
2. Optional Rust Criterion smoke (``--rust``): a quick pass over the
   renderer benches with shortened measurement times.

Exit code 0 = gates pass; non-zero = a gate failed.

Usage:
    python scripts/benchmark_gate.py [--rust]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]

_PYTHON_PERF_TARGETS = "test_performance.py"


def _run_python_gate() -> int:
    """Run the Python performance benchmarks; return 0 on pass."""
    print("[1/2] Python performance benchmarks (test_performance.py)")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(_REPO_ROOT / "src" / "tests" / _PYTHON_PERF_TARGETS),
            "-q",
            "--no-header",
        ],
        cwd=_REPO_ROOT,
    )
    if result.returncode == 0:
        print("    Python performance gates PASSED")
    else:
        print(f"    Python performance gates FAILED (exit {result.returncode})")
    return result.returncode


def _run_rust_gate() -> int:
    """Run a shortened Criterion smoke pass; return 0 on pass."""
    print("[2/2] Rust Criterion smoke benchmarks")
    result = subprocess.run(
        [
            "cargo",
            "bench",
            "--manifest-path",
            str(_REPO_ROOT / "renderer" / "Cargo.toml"),
            "--",
            "--warm-up-time",
            "0.5",
            "--measurement-time",
            "1",
        ],
        cwd=_REPO_ROOT,
    )
    if result.returncode == 0:
        print("    Rust Criterion smoke PASSED")
    else:
        print(f"    Rust Criterion smoke FAILED (exit {result.returncode})")
    return result.returncode


def main() -> int:
    """Run the configured benchmark gates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rust",
        action="store_true",
        help="also run a shortened Rust Criterion smoke pass",
    )
    args = parser.parse_args()

    gates = [_run_python_gate]
    if args.rust:
        gates.append(_run_rust_gate)

    failures = [rc for rc in (gate() for gate in gates) if rc != 0]
    if failures:
        print("\nBenchmark gate FAILED")
        return 1
    print("\nBenchmark gate PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
