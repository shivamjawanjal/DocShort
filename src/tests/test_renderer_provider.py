"""Tests for Renderer module provider protocol.

This test file covers the RendererProvider protocol definition,
method signature, and architecture compliance.

Sections:
    1.  Protocol definition
    2.  Method signature
    3.  Runtime checkable
    4.  Architecture boundaries
"""

from __future__ import annotations

import ast
import pathlib
from typing import ClassVar

import pytest

from docshort.renderer.models import (
    RendererRequest,
    RendererResult,
)
from docshort.renderer.provider import (
    RendererProgressCallback,
    RendererProvider,
)

# ===========================================================================
# 1. Protocol Definition
# ===========================================================================


class TestProtocolDefinition:
    """Verify RendererProvider is correctly defined."""

    def test_is_class(self) -> None:
        """RendererProvider is a class."""
        assert isinstance(RendererProvider, type)

    def test_has_render_method(self) -> None:
        """RendererProvider defines a render method."""
        assert hasattr(RendererProvider, "render")

    def test_is_protocol(self) -> None:
        """RendererProvider is a Protocol."""
        from typing import Protocol

        assert issubclass(RendererProvider, Protocol)


# ===========================================================================
# 2. Method Signature
# ===========================================================================


class TestMethodSignature:
    """Verify render() method signature."""

    def test_render_accepts_request(self) -> None:
        """render() accepts a RendererRequest parameter."""
        import inspect

        sig = inspect.signature(RendererProvider.render)
        params = list(sig.parameters.keys())
        assert "request" in params

    def test_render_accepts_progress_callback(self) -> None:
        """render() accepts a progress_callback parameter."""
        import inspect

        sig = inspect.signature(RendererProvider.render)
        params = list(sig.parameters.keys())
        assert "progress_callback" in params

    def test_render_has_default_none_for_callback(self) -> None:
        """progress_callback defaults to None."""
        import inspect

        sig = inspect.signature(RendererProvider.render)
        param = sig.parameters.get("progress_callback")
        assert param is not None
        assert param.default is None

    def test_render_returns_result(self) -> None:
        """render() returns a RendererResult."""
        import inspect
        import typing

        sig = inspect.signature(RendererProvider.render)
        if sig.return_annotation is not inspect.Parameter.empty:
            hints = typing.get_type_hints(
                RendererProvider.render,
            )
            assert hints.get("return") is RendererResult

    def test_render_has_self(self) -> None:
        """render() has self parameter."""
        import inspect

        sig = inspect.signature(RendererProvider.render)
        params = list(sig.parameters.keys())
        assert params[0] == "self"


# ===========================================================================
# 3. Runtime Checkable
# ===========================================================================


class TestRuntimeCheckable:
    """Verify protocol is runtime_checkable."""

    def test_runtime_checkable_decorator(self) -> None:
        """RendererProvider is runtime_checkable."""
        assert getattr(RendererProvider, "_is_runtime_protocol", False)

    def test_can_check_with_isinstance(self) -> None:
        """Can use isinstance() with RendererProvider."""

        class MockRenderer:
            def render(
                self,
                request: RendererRequest,
                progress_callback: RendererProgressCallback | None = None,
            ) -> RendererResult:
                return RendererResult(success=True)

        assert isinstance(MockRenderer(), RendererProvider)

    def test_non_conforming_class_fails_isinstance(self) -> None:
        """Non-conforming class does not pass isinstance check."""

        class NotRenderer:
            pass

        assert not isinstance(NotRenderer(), RendererProvider)


# ===========================================================================
# 4. Architecture Boundaries
# ===========================================================================


class TestArchitectureBoundaries:
    """Tests for architecture boundaries of the provider module."""

    MODULE_PATH: ClassVar[str] = (
        pathlib.Path(__file__).resolve().parent.parent / "docshort" / "renderer" / "provider.py"
    ).as_posix()

    def test_no_renderer_implementation_imports(self) -> None:
        """Provider module should not import rendering implementations."""
        with open(self.MODULE_PATH) as f:
            tree = ast.parse(f.read())

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "renderer" in alias.name.lower() and not alias.name.startswith(
                        "docshort.renderer.models"
                    ):
                        pytest.fail(
                            f"Unexpected import: {alias.name}",
                        )
            if (
                isinstance(node, ast.ImportFrom)
                and node.module is not None
                and "renderer" in node.module.lower()
                and not node.module.startswith("docshort.renderer.models")
            ):
                pytest.fail(
                    f"Unexpected import from: {node.module}",
                )

    def test_docstring_exists(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.provider as mod

        assert mod.__doc__ is not None
