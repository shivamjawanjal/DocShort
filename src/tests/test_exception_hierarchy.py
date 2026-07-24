"""Tests for exception hierarchy extensions (M3.1).

Sections:
    1.  New exception classes exist
    2.  Inheritance hierarchy
    3.  Exception construction
    4.  Stage and path attributes
    5.  Exception chaining
    6.  Architecture compliance
"""

from __future__ import annotations

import pytest

from docshort.renderer.exceptions import (
    RendererError,
    RendererInternalError,
    RendererProcessError,
    RendererProviderError,
    RendererResponseError,
    RendererTimeoutError,
    RendererValidationError,
)


# ===========================================================================
# 1. New exception classes exist
# ===========================================================================


class TestNewExceptionsExist:
    """Verify new exception classes are importable."""

    def test_renderer_timeout_error_exists(self) -> None:
        """RendererTimeoutError is importable."""
        assert RendererTimeoutError is not None

    def test_renderer_process_error_exists(self) -> None:
        """RendererProcessError is importable."""
        assert RendererProcessError is not None

    def test_renderer_response_error_exists(self) -> None:
        """RendererResponseError is importable."""
        assert RendererResponseError is not None


# ===========================================================================
# 2. Inheritance hierarchy
# ===========================================================================


class TestExceptionHierarchy:
    """Tests for the extended exception hierarchy."""

    def test_timeout_is_provider(self) -> None:
        """RendererTimeoutError inherits from RendererProviderError."""
        assert issubclass(RendererTimeoutError, RendererProviderError)

    def test_timeout_is_renderer_error(self) -> None:
        """RendererTimeoutError inherits from RendererError."""
        assert issubclass(RendererTimeoutError, RendererError)

    def test_process_is_provider(self) -> None:
        """RendererProcessError inherits from RendererProviderError."""
        assert issubclass(RendererProcessError, RendererProviderError)

    def test_process_is_renderer_error(self) -> None:
        """RendererProcessError inherits from RendererError."""
        assert issubclass(RendererProcessError, RendererError)

    def test_response_is_provider(self) -> None:
        """RendererResponseError inherits from RendererProviderError."""
        assert issubclass(RendererResponseError, RendererProviderError)

    def test_response_is_renderer_error(self) -> None:
        """RendererResponseError inherits from RendererError."""
        assert issubclass(RendererResponseError, RendererError)

    def test_timeout_catchable_as_provider(self) -> None:
        """RendererTimeoutError is catchable as RendererProviderError."""
        with pytest.raises(RendererProviderError):
            raise RendererTimeoutError("timeout")

    def test_process_catchable_as_provider(self) -> None:
        """RendererProcessError is catchable as RendererProviderError."""
        with pytest.raises(RendererProviderError):
            raise RendererProcessError("process error")

    def test_response_catchable_as_provider(self) -> None:
        """RendererResponseError is catchable as RendererProviderError."""
        with pytest.raises(RendererProviderError):
            raise RendererResponseError("response error")

    def test_timeout_catchable_as_renderer_error(self) -> None:
        """RendererTimeoutError is catchable as RendererError."""
        with pytest.raises(RendererError):
            raise RendererTimeoutError("timeout")

    def test_full_hierarchy_complete(self) -> None:
        """All exception classes are in the hierarchy."""
        hierarchy = {
            RendererError: [],
            RendererValidationError: [RendererError],
            RendererProviderError: [RendererError],
            RendererTimeoutError: [RendererProviderError, RendererError],
            RendererProcessError: [RendererProviderError, RendererError],
            RendererResponseError: [RendererProviderError, RendererError],
            RendererInternalError: [RendererError],
        }
        for exc_class, parents in hierarchy.items():
            for parent in parents:
                assert issubclass(exc_class, parent), (
                    f"{exc_class.__name__} should inherit from {parent.__name__}"
                )


# ===========================================================================
# 3. Exception construction
# ===========================================================================


class TestExceptionConstruction:
    """Tests for exception construction."""

    def test_timeout_construction(self) -> None:
        """RendererTimeoutError can be constructed with message."""
        err = RendererTimeoutError("timed out")
        assert str(err) == "timed out"

    def test_process_construction(self) -> None:
        """RendererProcessError can be constructed with message."""
        err = RendererProcessError("process crashed")
        assert str(err) == "process crashed"

    def test_response_construction(self) -> None:
        """RendererResponseError can be constructed with message."""
        err = RendererResponseError("bad response")
        assert str(err) == "bad response"

    def test_timeout_with_stage(self) -> None:
        """RendererTimeoutError carries stage attribute."""
        err = RendererTimeoutError("timeout", stage="timeout")
        assert err.stage == "timeout"

    def test_process_with_stage(self) -> None:
        """RendererProcessError carries stage attribute."""
        err = RendererProcessError("crash", stage="subprocess")
        assert err.stage == "subprocess"

    def test_response_with_stage(self) -> None:
        """RendererResponseError carries stage attribute."""
        err = RendererResponseError("parse error", stage="response_parse")
        assert err.stage == "response_parse"

    def test_timeout_with_path(self) -> None:
        """RendererTimeoutError carries path attribute."""
        err = RendererTimeoutError("timeout", path="output_path")
        assert err.path == "output_path"

    def test_process_with_path(self) -> None:
        """RendererProcessError carries path attribute."""
        err = RendererProcessError("crash", path="input_path")
        assert err.path == "input_path"

    def test_response_with_path(self) -> None:
        """RendererResponseError carries path attribute."""
        err = RendererResponseError("parse", path="response")
        assert err.path == "response"

    def test_timeout_default_stage_none(self) -> None:
        """RendererTimeoutError default stage is None."""
        err = RendererTimeoutError("timeout")
        assert err.stage is None

    def test_process_default_stage_none(self) -> None:
        """RendererProcessError default stage is None."""
        err = RendererProcessError("crash")
        assert err.stage is None

    def test_response_default_stage_none(self) -> None:
        """RendererResponseError default stage is None."""
        err = RendererResponseError("parse")
        assert err.stage is None


# ===========================================================================
# 4. Stage and path attributes
# ===========================================================================


class TestExceptionAttributes:
    """Tests for stage and path attributes on all exceptions."""

    def test_all_carry_stage(self) -> None:
        """All exceptions carry the stage attribute."""
        exceptions = [
            RendererTimeoutError("msg", stage="timeout"),
            RendererProcessError("msg", stage="subprocess"),
            RendererResponseError("msg", stage="response_parse"),
            RendererValidationError("msg", stage="validation"),
            RendererProviderError("msg", stage="provider"),
            RendererInternalError("msg", stage="internal"),
            RendererError("msg", stage="general"),
        ]
        for exc in exceptions:
            assert hasattr(exc, "stage")
            assert exc.stage is not None

    def test_all_carry_path(self) -> None:
        """All exceptions carry the path attribute."""
        exceptions = [
            RendererTimeoutError("msg", path="p"),
            RendererProcessError("msg", path="p"),
            RendererResponseError("msg", path="p"),
        ]
        for exc in exceptions:
            assert hasattr(exc, "path")
            assert exc.path == "p"


# ===========================================================================
# 5. Exception chaining
# ===========================================================================


class TestExceptionChaining:
    """Tests for exception chaining with __cause__."""

    def test_timeout_chaining(self) -> None:
        """RendererTimeoutError preserves the original cause."""
        try:
            try:
                raise TimeoutError("original")
            except TimeoutError as orig:
                err = RendererTimeoutError("timeout")
                err.__cause__ = orig
                raise err from orig
        except RendererTimeoutError as caught:
            assert caught.__cause__ is not None
            assert isinstance(caught.__cause__, TimeoutError)

    def test_process_chaining(self) -> None:
        """RendererProcessError preserves the original cause."""
        try:
            try:
                raise OSError("broken pipe")
            except OSError as orig:
                err = RendererProcessError("process error")
                err.__cause__ = orig
                raise err from orig
        except RendererProcessError as caught:
            assert caught.__cause__ is not None
            assert isinstance(caught.__cause__, OSError)

    def test_response_chaining(self) -> None:
        """RendererResponseError preserves the original cause."""
        try:
            try:
                raise ValueError("bad json")
            except ValueError as orig:
                err = RendererResponseError("parse error")
                err.__cause__ = orig
                raise err from orig
        except RendererResponseError as caught:
            assert caught.__cause__ is not None
            assert isinstance(caught.__cause__, ValueError)


# ===========================================================================
# 6. Architecture compliance
# ===========================================================================


class TestExceptionArchitecture:
    """Tests for architecture compliance."""

    def test_no_mutable_global_state(self) -> None:
        """Module has no mutable global state."""
        import docshort.renderer.exceptions as mod

        for name in dir(mod):
            obj = getattr(mod, name)
            if name.startswith("_"):
                continue
            if name in {"annotations"}:
                continue
            if callable(obj) or isinstance(obj, type):
                continue
            # Module should have no mutable globals.
            assert False, (
                f"Unexpected module-level attribute '{name}': {type(obj)}"
            )
