"""Tests for Narration module provider protocol.

This test file covers the NarrationProvider protocol definition,
method signature, and architecture compliance.

Sections:
    1.  Protocol definition
    2.  Method signature
    3.  Runtime checkable
    4.  Architecture boundaries
    5.  Import structure
    6.  Public API
"""

from __future__ import annotations

import ast
import pathlib
from typing import ClassVar

from docshort.narration.models import (
    NarrationGenerationResult,
    NarrationRequest,
)
from docshort.narration.provider import (
    NarrationProvider,
)

# ============================================================================
# Section 1: Protocol definition
# ============================================================================


class TestProtocolDefinition:
    """Verify NarrationProvider is correctly defined."""

    def test_is_class(self) -> None:
        """NarrationProvider is a class."""
        assert isinstance(NarrationProvider, type)

    def test_has_generate_method(self) -> None:
        """NarrationProvider defines a generate method."""
        assert hasattr(NarrationProvider, "generate")

    def test_is_protocol(self) -> None:
        """NarrationProvider is a Protocol."""
        from typing import Protocol

        assert issubclass(NarrationProvider, Protocol)


# ============================================================================
# Section 2: Method signature
# ============================================================================


class TestMethodSignature:
    """Verify generate() method signature."""

    def test_generate_accepts_request(self) -> None:
        """generate() accepts a NarrationRequest parameter."""
        import inspect

        sig = inspect.signature(NarrationProvider.generate)
        params = list(sig.parameters.keys())
        assert "request" in params

    def test_generate_returns_result(self) -> None:
        """generate() returns a NarrationGenerationResult."""
        import inspect
        import typing

        sig = inspect.signature(NarrationProvider.generate)
        if sig.return_annotation is not inspect.Parameter.empty:
            hints = typing.get_type_hints(
                NarrationProvider.generate,
            )
            assert hints.get("return") is NarrationGenerationResult

    def test_generate_has_self(self) -> None:
        """generate() has self parameter."""
        import inspect

        sig = inspect.signature(NarrationProvider.generate)
        params = list(sig.parameters.keys())
        assert params[0] == "self"


# ============================================================================
# Section 3: Runtime checkable
# ============================================================================


class TestRuntimeCheckable:
    """Verify protocol is runtime_checkable."""

    def test_runtime_checkable_decorator(self) -> None:
        """NarrationProvider is runtime_checkable."""
        assert getattr(NarrationProvider, "_is_runtime_protocol", False)

    def test_satisfies_protocol(self) -> None:
        """A class with matching generate() satisfies the protocol."""

        class MockProvider:
            def generate(
                self,
                request: NarrationRequest,
            ) -> NarrationGenerationResult:
                return NarrationGenerationResult()

        provider = MockProvider()
        assert isinstance(provider, NarrationProvider)

    def test_does_not_satisfy_without_generate(self) -> None:
        """A class without generate() does not satisfy the protocol."""

        class NotAProvider:
            pass

        assert not isinstance(NotAProvider(), NarrationProvider)


# ============================================================================
# Section 4: Architecture boundaries
# ============================================================================


class TestProviderArchitectureBoundaries:
    """Verify provider module has correct imports only."""

    _FORBIDDEN_IMPORTS: ClassVar[list[str]] = [
        "openai",
        "google",
        "anthropic",
        "ollama",
        "edge_tts",
        "kokoro",
        "xtts",
        "piper",
        "httpx",
        "aiohttp",
        "requests",
        "asyncio",
        "threading",
    ]

    @staticmethod
    def _get_imports_from_file(filepath: str) -> list[str]:
        """Extract all import module names from a Python file using AST."""
        source = pathlib.Path(filepath).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        return imports

    def test_no_forbidden_imports(self) -> None:
        """provider.py does not import forbidden packages."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        for forbidden in self._FORBIDDEN_IMPORTS:
            assert forbidden not in imports, f"provider.py imports forbidden package '{forbidden}'"

    def test_only_imports_narration(self) -> None:
        """provider.py only imports from narration and stdlib."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        local_imports = [i for i in imports if i.startswith("docshort.")]
        for imp in local_imports:
            assert imp.startswith("docshort.narration."), (
                f"provider.py imports unexpected module '{imp}'"
            )

    def test_no_hashlib(self) -> None:
        """provider.py does not import hashlib."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        assert "hashlib" not in imports

    def test_no_asyncio(self) -> None:
        """provider.py does not import asyncio."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        assert "asyncio" not in imports

    def test_no_threading(self) -> None:
        """provider.py does not import threading."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        assert "threading" not in imports

    def test_no_file_io(self) -> None:
        """provider.py does not import pathlib, os, or io for file ops."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        for forbidden in ("pathlib", "os", "io"):
            assert forbidden not in imports, f"provider.py imports forbidden '{forbidden}'"

    def test_no_network_calls(self) -> None:
        """provider.py does not import socket, urllib, or httpx."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        for forbidden in ("socket", "urllib", "httpx", "aiohttp"):
            assert forbidden not in imports, f"provider.py imports forbidden '{forbidden}'"


# ============================================================================
# Section 5: Import structure
# ============================================================================


class TestImportStructure:
    """Verify correct imports in provider module."""

    def test_imports_typing_protocol(self) -> None:
        """provider.py imports Protocol from typing."""
        source = pathlib.Path(
            "src/docshort/narration/provider.py",
        ).read_text(encoding="utf-8")
        assert "Protocol" in source

    def test_imports_runtime_checkable(self) -> None:
        """provider.py imports runtime_checkable."""
        source = pathlib.Path(
            "src/docshort/narration/provider.py",
        ).read_text(encoding="utf-8")
        assert "runtime_checkable" in source

    def test_imports_narration_models(self) -> None:
        """provider.py imports from narration.models."""
        source = pathlib.Path(
            "src/docshort/narration/provider.py",
        ).read_text(encoding="utf-8")
        assert "narration.models" in source


# ============================================================================
# Section 6: Public API
# ============================================================================


class TestProviderPublicAPI:
    """Verify NarrationProvider is exported in public API."""

    def test_provider_in_all(self) -> None:
        """NarrationProvider is in __all__."""
        from docshort.narration import __all__ as exports

        assert "NarrationProvider" in exports

    def test_generate_method_docstring(self) -> None:
        """generate() has a docstring."""
        assert NarrationProvider.generate.__doc__ is not None

    def test_provider_class_docstring(self) -> None:
        """NarrationProvider has a class docstring."""
        assert NarrationProvider.__doc__ is not None
        assert len(NarrationProvider.__doc__) > 10

    def test_all_narration_imports(self) -> None:
        """All narration module components are importable."""
        from docshort.narration import (
            NarrationAsset,
            NarrationError,
            NarrationGenerationResult,
            NarrationInternalError,
            NarrationProvider,
            NarrationProviderError,
            NarrationRequest,
            NarrationSegment,
            NarrationValidationError,
            validate_narration_request,
        )

        assert NarrationAsset is not None
        assert NarrationError is not None
        assert NarrationGenerationResult is not None
        assert NarrationInternalError is not None
        assert NarrationProvider is not None
        assert NarrationProviderError is not None
        assert NarrationRequest is not None
        assert NarrationSegment is not None
        assert NarrationValidationError is not None
        assert validate_narration_request is not None
