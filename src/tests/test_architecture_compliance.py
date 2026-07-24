"""Architecture compliance tests for M3.1 code.

Sections:
    1.  No forbidden imports
    2.  No mutable globals
    3.  All dataclasses frozen
    4.  No subprocess shell=True
    5.  No os.system()
    6.  No print() in production code
    7.  No TODO/FIXME/HACK
    8.  IPC protocol consistency
"""

from __future__ import annotations

import ast
import pathlib
import re

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_RENDERER_DIR = pathlib.Path("src/docshort/renderer")
_IPC_DIR = _RENDERER_DIR / "ipc"
_PROCESS_DIR = _RENDERER_DIR / "process"

FORBIDDEN_IMPORTS: list[str] = [
    "docshort.ai_director",
    "docshort.script_generator",
    "docshort.workflow",
    "docshort.planner",
    "docshort.cache",
    "docshort.project_manager",
    "docshort.cli",
    "docshort.narration",
    "docshort.tts",
    "docshort.timeline_generator",
    "asyncio",
    "trio",
    "anyio",
    "ctypes",
    "cffi",
    "pyo3",
]

TEST_DIRS: list[pathlib.Path] = [_IPC_DIR, _PROCESS_DIR]


def _collect_source_files(directories: list[pathlib.Path]) -> list[pathlib.Path]:
    """Collect all .py files under the given directories."""
    files: list[pathlib.Path] = []
    for d in directories:
        if d.exists():
            files.extend(d.glob("*.py"))
    return files


def _collect_test_files() -> list[pathlib.Path]:
    """Collect M3.1 test files."""
    test_dir = pathlib.Path("src/tests")
    patterns = [
        "test_ipc_*.py",
        "test_process_state.py",
        "test_renderer_process.py",
        "test_timeout.py",
        "test_exception_hierarchy.py",
        "test_rust_provider_config.py",
        "test_architecture_compliance.py",
    ]
    files: list[pathlib.Path] = []
    for pat in patterns:
        files.extend(test_dir.glob(pat))
    return files


# ===========================================================================
# 1. No forbidden imports
# ===========================================================================


class TestForbiddenImports:
    """Verify no forbidden imports in production code."""

    def test_no_forbidden_imports_ipc(self) -> None:
        """ipc/ package has no forbidden imports."""
        for path in _collect_source_files([_IPC_DIR]):
            source = path.read_text(encoding="utf-8")
            for forbidden in FORBIDDEN_IMPORTS:
                assert forbidden not in source, (
                    f"{path}: forbidden import '{forbidden}'"
                )

    def test_no_forbidden_imports_process(self) -> None:
        """process/ package has no forbidden imports."""
        for path in _collect_source_files([_PROCESS_DIR]):
            source = path.read_text(encoding="utf-8")
            for forbidden in FORBIDDEN_IMPORTS:
                assert forbidden not in source, (
                    f"{path}: forbidden import '{forbidden}'"
                )


# ===========================================================================
# 2. No mutable globals
# ===========================================================================


class TestNoMutableGlobals:
    """Verify no mutable module-level state in production code."""

    def test_no_mutable_globals_ipc(self) -> None:
        """ipc/ package has no mutable module-level state."""
        import types

        for path in _collect_source_files([_IPC_DIR]):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.iter_child_nodes(tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            name = target.id
                            if (
                                not name.isupper()
                                and not name.startswith("_")
                                and name not in {"logger", "RendererProgressCallback"}
                            ):
                                assert False, (
                                    f"{path}: mutable global '{name}'"
                                )


# ===========================================================================
# 3. All dataclasses frozen
# ===========================================================================


class TestFrozenDataclasses:
    """Verify all dataclasses in IPC/process are frozen."""

    def test_ipc_messages_frozen(self) -> None:
        """All dataclasses in ipc/messages.py are frozen."""
        path = _IPC_DIR / "messages.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                # Check for @dataclass(frozen=True) decorator.
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call):
                        if hasattr(decorator.func, "id"):
                            if decorator.func.id == "dataclass":
                                frozen = False
                                for kw in decorator.keywords:
                                    if kw.arg == "frozen":
                                        if isinstance(kw.value, ast.Constant):
                                            frozen = kw.value.value is True
                                assert frozen, (
                                    f"{path}: {node.name} is not frozen"
                                )

    def test_process_state_frozen(self) -> None:
        """process/state.py has no mutable module-level dicts."""
        path = _PROCESS_DIR / "state.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        name = target.id
                        if name.startswith("_") and name.isupper():
                            # Allow _TERMINAL_STATES (frozenset).
                            continue
                        # dicts are mutable.
                        if isinstance(node.value, ast.Dict):
                            assert False, (
                                f"{path}: mutable dict global '{name}'"
                            )


# ===========================================================================
# 4. No subprocess shell=True
# ===========================================================================


class TestNoShellTrue:
    """Verify no subprocess.call(shell=True)."""

    def test_no_shell_true_process(self) -> None:
        """No shell=True in process/ package."""
        for path in _collect_source_files([_PROCESS_DIR]):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    for kw in getattr(node, "keywords", []):
                        if kw.arg == "shell":
                            if isinstance(kw.value, ast.Constant):
                                assert kw.value.value is False, (
                                    f"{path}: shell=True found"
                                )


# ===========================================================================
# 5. No os.system()
# ===========================================================================


class TestNoOsSystem:
    """Verify no os.system() calls."""

    def test_no_os_system(self) -> None:
        """No os.system() in production code."""
        for path in _collect_source_files([_IPC_DIR, _PROCESS_DIR]):
            source = path.read_text(encoding="utf-8")
            assert "os.system" not in source, (
                f"{path}: os.system() found"
            )


# ===========================================================================
# 6. No print() in production code
# ===========================================================================


class TestNoPrint:
    """Verify no print() in production code."""

    def test_no_print(self) -> None:
        """No print() calls in production code."""
        for path in _collect_source_files([_IPC_DIR, _PROCESS_DIR]):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name):
                        if node.func.id == "print":
                            assert False, (
                                f"{path}: print() found"
                            )


# ===========================================================================
# 7. No TODO/FIXME/HACK
# ===========================================================================


class TestNoTodo:
    """Verify no TODO/FIXME/HACK in production code."""

    def test_no_todo(self) -> None:
        """No TODO, FIXME, or HACK comments."""
        pattern = re.compile(r"#\s*(TODO|FIXME|HACK)\b", re.IGNORECASE)
        for path in _collect_source_files([_IPC_DIR, _PROCESS_DIR]):
            source = path.read_text(encoding="utf-8")
            match = pattern.search(source)
            assert not match, (
                f"{path}: TODO/FIXME/HACK found at line "
                f"{source[:match.start()].count(chr(10)) + 1}"
            )


# ===========================================================================
# 8. IPC protocol consistency
# ===========================================================================


class TestIpcProtocol:
    """Verify IPC protocol matches the spec."""

    def test_request_wire_format(self) -> None:
        """IpcRequest serialises to the expected wire format."""
        from docshort.renderer.ipc.messages import IpcRequest
        from docshort.renderer.ipc.serializer import serialize_request

        req = IpcRequest(input_path="/in.aitl", output_path="/out.mp4")
        wire = serialize_request(req)
        assert wire.startswith('{"input_path":"/in.aitl"')
        assert wire.endswith("\n")

    def test_error_wire_format(self) -> None:
        """IpcErrorResult serialises to the expected wire format."""
        from docshort.renderer.ipc.messages import IpcErrorResult

        err = IpcErrorResult(
            success=False, message="Failed", stage="render",
        )
        d = err.to_dict()
        assert d["success"] is False
        assert "error" in d
        assert "message" in d["error"]
        assert "stage" in d["error"]
