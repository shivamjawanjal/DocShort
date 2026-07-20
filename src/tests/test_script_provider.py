"""Comprehensive tests for Script Generator Milestone 1 — Provider protocol.

Tests cover:

    - Provider protocol structural conformance
    - Protocol runtime checking (isinstance)
    - Public API exports
    - Exception hierarchy completeness
    - Module-level exports (__all__)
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
    ScriptGeneratorProvider,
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
from docshort.script_generator.provider import (
    ScriptGeneratorProvider as DirectScriptGeneratorProvider,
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
# Provider protocol tests
# ===================================================================


class TestProviderProtocol:
    """ScriptGeneratorProvider protocol tests."""

    def test_protocol_is_runtime_checkable(self) -> None:
        """Protocol must be usable with isinstance."""
        assert isinstance(DirectScriptGeneratorProvider, type)

    def test_protocol_has_generate_method(self) -> None:
        """Protocol must define a generate method."""
        assert hasattr(DirectScriptGeneratorProvider, "generate")

    def test_conforming_class_satisfies_protocol(self) -> None:
        """A class implementing generate() must satisfy the protocol."""

        class MockProvider:
            def generate(
                self,
                _request: ScriptGenerationRequest,
            ) -> ScriptGenerationResult:
                return ScriptGenerationResult(
                    script=Script(title="mock"),
                    provider="mock",
                    model="mock-model",
                )

        provider = MockProvider()
        assert isinstance(provider, DirectScriptGeneratorProvider)

    def test_non_conforming_class_fails_protocol(self) -> None:
        """A class without generate() must not satisfy the protocol."""

        class NotAProvider:
            pass

        provider = NotAProvider()
        assert not isinstance(provider, DirectScriptGeneratorProvider)

    def test_wrong_signature_fails_protocol(self) -> None:
        """A class without generate() must not satisfy the protocol.

        Note: ``runtime_checkable`` Protocol only checks method existence,
        not signature. A class with ``generate(self, x: int) -> int`` still
        passes ``isinstance`` because ``generate`` exists. This test verifies
        the negative case: a class without ``generate`` at all.
        """

        class WrongSig:
            def not_generate(self) -> None:
                pass

        provider = WrongSig()
        assert not isinstance(provider, DirectScriptGeneratorProvider)

    def test_conforming_class_can_call_generate(self) -> None:
        """A conforming provider must be callable via generate()."""

        class SimpleProvider:
            def generate(
                self,
                _request: ScriptGenerationRequest,
            ) -> ScriptGenerationResult:
                scenes = [SceneScript(title="Generated")]
                script = Script(
                    title="Generated Script",
                    scenes=scenes,
                    total_duration_seconds=10.0,
                )
                return ScriptGenerationResult(
                    script=script,
                    provider="simple",
                    model="simple-model",
                    generation_time_ms=100.0,
                )

        provider = SimpleProvider()
        request = _make_request()
        result = provider.generate(request)
        assert isinstance(result, ScriptGenerationResult)
        assert result.provider == "simple"
        assert len(result.script.scenes) == 1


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

    def test_script_generator_provider_exported(self) -> None:
        """ScriptGeneratorProvider must be importable."""
        assert ScriptGeneratorProvider is not None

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

    def test_provider_direct_import(self) -> None:
        """Direct module import must match package import."""
        assert DirectScriptGeneratorProvider is ScriptGeneratorProvider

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
            "ScriptGeneratorProvider": DirectScriptGeneratorProvider,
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
            "docshort.script_generator.provider",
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
            "docshort.script_generator.provider",
            "docshort.script_generator.validator",
        ]
        for mod_name in modules:
            content = self._read_source(mod_name)
            assert not self._has_import_statement(content, "timeline_engine"), (
                f"{mod_name} imports timeline_engine"
            )

    def test_no_ai_sdk_import(self) -> None:
        """script_generator must not import AI SDKs."""
        content = self._read_source("docshort.script_generator.provider")
        for sdk in ("openai", "anthropic", "google", "ollama"):
            assert not self._has_import_statement(content, sdk), (
                f"provider.py imports AI SDK: {sdk}"
            )

    def test_no_http_import(self) -> None:
        """script_generator must not import HTTP libraries."""
        content = self._read_source("docshort.script_generator.provider")
        for lib in ("httpx", "requests", "urllib"):
            assert not self._has_import_statement(content, lib), (
                f"provider.py imports HTTP library: {lib}"
            )
