"""Tests for Script Generator Milestone 1 — Exports, errors, and module boundaries.

Tests cover:

    - Public API exports
    - Import path consistency
    - Exception hierarchy completeness
    - Module-level exports (__all__)
    - No forbidden imports
"""

from __future__ import annotations

from typing import Any

import pytest

from docshort.script_generator import (
    SUPPORTED_AUDIENCES,
    SUPPORTED_STYLES,
    SUPPORTED_TONES,
    SceneScript,
    Script,
    ScriptGenerationRequest,
    ScriptGenerationResult,
    ScriptGeneratorError,
    ScriptGeneratorInternalError,
    ScriptGeneratorProviderError,
    ScriptGeneratorValidationError,
    validate_script_generation_request,
)
from docshort.script_generator.exceptions import (
    ScriptGeneratorError as DirectScriptGeneratorError,
)
from docshort.script_generator.exceptions import (
    ScriptGeneratorInternalError as DirectScriptGeneratorInternalError,
)
from docshort.script_generator.exceptions import (
    ScriptGeneratorProviderError as DirectScriptGeneratorProviderError,
)
from docshort.script_generator.exceptions import (
    ScriptGeneratorValidationError as DirectScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    SceneScript as DirectSceneScript,
)
from docshort.script_generator.models import (
    Script as DirectScript,
)
from docshort.script_generator.models import (
    ScriptGenerationRequest as DirectScriptGenerationRequest,
)
from docshort.script_generator.models import (
    ScriptGenerationResult as DirectScriptGenerationResult,
)
from docshort.script_generator.validator import (
    validate_script_generation_request as direct_validate,
)

# ===================================================================
# Helpers
# ===================================================================


def _make_request(**overrides: object) -> ScriptGenerationRequest:
    """Create a valid request with optional overrides."""
    defaults: dict[str, object] = {
        "project_id": "proj-001",
        "prompt": "Create a documentary about the history of computing.",
        "language": "en",
        "target_duration_seconds": 120.0,
        "style": "documentary",
        "audience": "general",
        "tone": "neutral",
    }
    defaults.update(overrides)
    return ScriptGenerationRequest(**defaults)  # type: ignore[arg-type]


def _make_script() -> Script:
    """Create a valid script."""
    scenes = [
        SceneScript(title="Scene 1", narration="Hello"),
        SceneScript(title="Scene 2", narration="World"),
    ]
    return Script(
        title="Test Script",
        scenes=scenes,
        total_duration_seconds=30.0,
    )


def _make_result(**overrides: object) -> ScriptGenerationResult:
    """Create a valid result with optional overrides."""
    script = _make_script()
    defaults: dict[str, object] = {
        "script": script,
        "provider": "test-provider",
        "model": "test-model",
        "generation_time_ms": 1234.5,
    }
    defaults.update(overrides)
    return ScriptGenerationResult(**defaults)  # type: ignore[arg-type]


# ===================================================================
# Public API exports
# ===================================================================


class TestPublicAPIExports:
    """Verify all public APIs are exported from the package."""

    def test_script_generator_error_exported(self) -> None:
        """ScriptGeneratorError must be importable from package."""
        assert ScriptGeneratorError is not None

    def test_script_generator_validation_error_exported(self) -> None:
        """ScriptGeneratorValidationError must be importable."""
        assert ScriptGeneratorValidationError is not None

    def test_script_generator_provider_error_exported(self) -> None:
        """ScriptGeneratorProviderError must be importable."""
        assert ScriptGeneratorProviderError is not None

    def test_script_generator_internal_error_exported(self) -> None:
        """ScriptGeneratorInternalError must be importable."""
        assert ScriptGeneratorInternalError is not None

    def test_script_generation_request_exported(self) -> None:
        """ScriptGenerationRequest must be importable."""
        assert ScriptGenerationRequest is not None

    def test_scene_script_exported(self) -> None:
        """SceneScript must be importable."""
        assert SceneScript is not None

    def test_script_exported(self) -> None:
        """Script must be importable."""
        assert Script is not None

    def test_script_generation_result_exported(self) -> None:
        """ScriptGenerationResult must be importable."""
        assert ScriptGenerationResult is not None

    def test_validate_function_exported(self) -> None:
        """validate_script_generation_request must be importable."""
        assert validate_script_generation_request is not None

    def test_supported_styles_exported(self) -> None:
        """SUPPORTED_STYLES must be importable."""
        assert SUPPORTED_STYLES is not None

    def test_supported_audiences_exported(self) -> None:
        """SUPPORTED_AUDIENCES must be importable."""
        assert SUPPORTED_AUDIENCES is not None

    def test_supported_tones_exported(self) -> None:
        """SUPPORTED_TONES must be importable."""
        assert SUPPORTED_TONES is not None


# ===================================================================
# Import path consistency
# ===================================================================


class TestImportPaths:
    """Verify imports from both package and direct module paths."""

    def test_exceptions_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert DirectScriptGeneratorError is ScriptGeneratorError

    def test_validation_error_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert DirectScriptGeneratorValidationError is ScriptGeneratorValidationError

    def test_provider_error_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert DirectScriptGeneratorProviderError is ScriptGeneratorProviderError

    def test_internal_error_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert DirectScriptGeneratorInternalError is ScriptGeneratorInternalError

    def test_models_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert DirectScriptGenerationRequest is ScriptGenerationRequest
        assert DirectSceneScript is SceneScript
        assert DirectScript is Script
        assert DirectScriptGenerationResult is ScriptGenerationResult

    def test_validator_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert direct_validate is validate_script_generation_request


# ===================================================================
# Exception hierarchy completeness
# ===================================================================


class TestExceptionHierarchyCompleteness:
    """Verify the full exception hierarchy."""

    def test_all_errors_inherit_from_base(self) -> None:
        """All exception types must inherit from ScriptGeneratorError."""
        assert issubclass(ScriptGeneratorValidationError, ScriptGeneratorError)
        assert issubclass(ScriptGeneratorProviderError, ScriptGeneratorError)
        assert issubclass(ScriptGeneratorInternalError, ScriptGeneratorError)

    def test_all_errors_inherit_from_exception(self) -> None:
        """All exception types must inherit from Exception."""
        assert issubclass(ScriptGeneratorError, Exception)
        assert issubclass(ScriptGeneratorValidationError, Exception)
        assert issubclass(ScriptGeneratorProviderError, Exception)
        assert issubclass(ScriptGeneratorInternalError, Exception)

    def test_base_catches_all(self) -> None:
        """Except ScriptGeneratorError must catch all subtypes."""
        for exc_class in (
            ScriptGeneratorError,
            ScriptGeneratorValidationError,
            ScriptGeneratorProviderError,
            ScriptGeneratorInternalError,
        ):
            with pytest.raises(ScriptGeneratorError):
                raise exc_class("test")

    def test_validation_error_has_stage_and_path(self) -> None:
        """ScriptGeneratorValidationError must have stage and path."""
        exc = ScriptGeneratorValidationError(
            "msg",
            stage="s",
            path="p",
        )
        assert exc.stage == "s"
        assert exc.path == "p"
        assert str(exc) == "msg"

    def test_provider_error_has_stage_and_path(self) -> None:
        """ScriptGeneratorProviderError must have stage and path."""
        exc = ScriptGeneratorProviderError(
            "msg",
            stage="s",
            path="p",
        )
        assert exc.stage == "s"
        assert exc.path == "p"
        assert str(exc) == "msg"

    def test_internal_error_has_stage(self) -> None:
        """ScriptGeneratorInternalError must have stage."""
        exc = ScriptGeneratorInternalError("msg", stage="s")
        assert exc.stage == "s"
        assert str(exc) == "msg"


# ===================================================================
# __all__ exports
# ===================================================================


class TestAllExports:
    """Verify __all__ contains all public names."""

    def test_all_list_exists(self) -> None:
        """Module must define __all__."""
        import docshort.script_generator as mod

        assert hasattr(mod, "__all__")

    def test_all_entries_are_importable(self) -> None:
        """Every name in __all__ must be importable."""
        import docshort.script_generator as mod

        for name in mod.__all__:
            assert hasattr(mod, name), f"{name} in __all__ but not importable"

    def test_all_entries_match_direct_imports(self) -> None:
        """Every name in __all__ must be the same object as direct import."""
        import docshort.script_generator as mod

        mapping: dict[str, Any] = {
            "ScriptGeneratorError": DirectScriptGeneratorError,
            "ScriptGeneratorValidationError": DirectScriptGeneratorValidationError,
            "ScriptGeneratorProviderError": DirectScriptGeneratorProviderError,
            "ScriptGeneratorInternalError": DirectScriptGeneratorInternalError,
            "ScriptGenerationRequest": DirectScriptGenerationRequest,
            "SceneScript": DirectSceneScript,
            "Script": DirectScript,
            "ScriptGenerationResult": DirectScriptGenerationResult,
            "validate_script_generation_request": direct_validate,
        }
        for name, direct_ref in mapping.items():
            if name in mod.__all__:
                assert getattr(mod, name) is direct_ref, (
                    f"{name} differs between package and direct import"
                )


# ===================================================================
# No forbidden imports
# ===================================================================


class TestNoForbiddenImports:
    """Verify no forbidden dependencies are imported.

    These tests parse source files for actual ``import`` and
    ``from ... import`` statements rather than simple substring
    matching, to avoid false positives from docstrings or comments.
    """

    @staticmethod
    def _read_source(module_name: str) -> str:
        """Read the source file for the given module."""
        import importlib

        mod = importlib.import_module(module_name)
        spec = mod.__spec__
        assert spec is not None, f"No spec for {module_name}"
        source = spec.origin
        assert source is not None, f"Cannot find source for {module_name}"
        with open(source, encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def _has_import_statement(content: str, target: str) -> bool:
        """Check if content has an actual import of target (not in comments/docstrings)."""
        import ast

        try:
            tree = ast.parse(content)
        except SyntaxError:
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if target in alias.name:
                        return True
            elif isinstance(node, ast.ImportFrom):
                if node.module and target in node.module:
                    return True
                for alias in node.names:
                    if target in alias.name:
                        return True
        return False

    def test_no_timeline_generator_import(self) -> None:
        """script_generator must not import timeline_generator."""
        modules = [
            "docshort.script_generator.exceptions",
            "docshort.script_generator.models",
            "docshort.script_generator.validator",
        ]
        for mod_name in modules:
            content = self._read_source(mod_name)
            assert not self._has_import_statement(content, "timeline_generator"), (
                f"{mod_name} imports timeline_generator"
            )

    def test_no_timeline_engine_import(self) -> None:
        """script_generator must not import timeline engine."""
        modules = [
            "docshort.script_generator.exceptions",
            "docshort.script_generator.models",
            "docshort.script_generator.validator",
        ]
        for mod_name in modules:
            content = self._read_source(mod_name)
            assert not self._has_import_statement(content, "timeline_engine"), (
                f"{mod_name} imports timeline_engine"
            )


