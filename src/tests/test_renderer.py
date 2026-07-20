"""Tests for Renderer orchestration layer.

This test file covers the ``Renderer`` class — the public
orchestration API that coordinates ``validate_renderer_request()``
and ``RendererProvider`` into a deterministic pipeline.

Sections:
    1.  Constructor behavior
    2.  Protocol compliance
    3.  Validator delegation
    4.  Provider delegation
    5.  Successful pipeline
    6.  Metadata preservation
    7.  Repeated calls
    8.  Determinism
    9.  Object identity
    10. Exception chaining
    11. Timing accuracy
    12. Serialization round-trips
    13. Public API surface
    14. Architecture separation
    15. Forbidden imports
    16. No globals
    17. No mutation
    18. No TODO/FIXME/HACK markers
    19. Module docstring
    20. Constructor edge cases
    21. Provider mock behavior
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.renderer.exceptions import (
    RendererInternalError,
    RendererProviderError,
    RendererValidationError,
)
from docshort.renderer.models import (
    RendererProgress,
    RendererRequest,
    RendererResult,
)
from docshort.renderer.provider import (
    RendererProgressCallback,
    RendererProvider,
)
from docshort.renderer.renderer import (
    Renderer,
    _build_result_metadata,
    _validate_provider,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_request(
    input_path: str = "/path/to/input.aitl",
    output_path: str = "/path/to/output.mp4",
    **kwargs: Any,
) -> RendererRequest:
    """Create a RendererRequest with defaults."""
    return RendererRequest(
        input_path=input_path,
        output_path=output_path,
        **kwargs,
    )


def _make_provider_result(
    success: bool = True,
    output_path: str = "/path/to/output.mp4",
    duration_seconds: float = 0.0,
    total_frames: int | None = 1250,
    metadata: dict[str, Any] | None = None,
) -> RendererResult:
    """Create a minimal RendererResult."""
    return RendererResult(
        success=success,
        output_path=output_path,
        duration_seconds=duration_seconds,
        total_frames=total_frames,
        metadata=metadata,
    )


def _make_mock_provider(
    result: RendererResult | None = None,
) -> MagicMock:
    """Create a mock RendererProvider."""
    provider = MagicMock(spec=RendererProvider)
    if result is None:
        result = _make_provider_result()
    provider.render.return_value = result
    return provider


# ===========================================================================
# 1. Constructor Behavior
# ===========================================================================


class TestConstructor:
    """Tests for Renderer.__init__."""

    def test_constructor_with_valid_provider(self) -> None:
        """Should accept a valid RendererProvider."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert renderer._provider is provider

    def test_constructor_default_provider_name(self) -> None:
        """Should default provider_name to 'unknown'."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert renderer._provider_name == "unknown"

    def test_constructor_default_model(self) -> None:
        """Should default model to 'unknown'."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert renderer._model == "unknown"

    def test_constructor_custom_provider_name(self) -> None:
        """Should accept custom provider_name."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider, provider_name="rust_renderer")
        assert renderer._provider_name == "rust_renderer"

    def test_constructor_custom_model(self) -> None:
        """Should accept custom model."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider, model="v1.0")
        assert renderer._model == "v1.0"

    def test_constructor_custom_both(self) -> None:
        """Should accept both provider_name and model."""
        provider = _make_mock_provider()
        renderer = Renderer(
            provider=provider,
            provider_name="ffmpeg",
            model="v2.5",
        )
        assert renderer._provider_name == "ffmpeg"
        assert renderer._model == "v2.5"

    def test_constructor_rejects_none_provider(self) -> None:
        """Should raise RendererValidationError for None provider."""
        with pytest.raises(RendererValidationError, match="non-None"):
            Renderer(provider=None)  # type: ignore[arg-type]

    def test_constructor_rejects_invalid_provider_type(self) -> None:
        """Should raise RendererValidationError for non-RendererProvider."""
        with pytest.raises(RendererValidationError, match="RendererProvider"):
            Renderer(provider="not-a-provider")  # type: ignore[arg-type]

    def test_constructor_rejects_int_provider(self) -> None:
        """Should raise RendererValidationError for int provider."""
        with pytest.raises(RendererValidationError):
            Renderer(provider=42)  # type: ignore[arg-type]

    def test_constructor_rejects_dict_provider(self) -> None:
        """Should raise RendererValidationError for dict provider."""
        with pytest.raises(RendererValidationError):
            Renderer(provider={})  # type: ignore[arg-type]

    def test_constructor_rejects_list_provider(self) -> None:
        """Should raise RendererValidationError for list provider."""
        with pytest.raises(RendererValidationError):
            Renderer(provider=[])  # type: ignore[arg-type]

    def test_constructor_stores_provider_reference(self) -> None:
        """Should store the exact provider reference."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert renderer._provider is provider

    def test_constructor_no_extra_state(self) -> None:
        """Should have no instance state beyond configuration."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        own_attrs = list(vars(renderer))
        assert sorted(own_attrs) == [
            "_asset_loader",
            "_frame_composer",
            "_model",
            "_provider",
            "_provider_name",
        ]

    def test_constructor_validation_error_has_stage(self) -> None:
        """Should include stage='initialization' in validation error."""
        with pytest.raises(RendererValidationError) as exc_info:
            Renderer(provider=None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "initialization"

    def test_constructor_validation_error_has_path(self) -> None:
        """Should include path='provider' in validation error."""
        with pytest.raises(RendererValidationError) as exc_info:
            Renderer(provider=None)  # type: ignore[arg-type]
        assert exc_info.value.path == "provider"


# ===========================================================================
# 2. Protocol Compliance
# ===========================================================================


class TestProtocolCompliance:
    """Tests that Renderer satisfies RendererProvider protocol."""

    def test_satisfies_renderer_provider_protocol(self) -> None:
        """Should be recognized as a RendererProvider."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert isinstance(renderer, RendererProvider)

    def test_has_render_method(self) -> None:
        """Should have a render() method."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert hasattr(renderer, "render")
        assert callable(renderer.render)

    def test_protocol_structural_subtyping(self) -> None:
        """Should satisfy protocol via structural subtyping."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        import inspect

        sig = inspect.signature(renderer.render)
        params = list(sig.parameters.keys())
        assert "request" in params
        assert "progress_callback" in params


# ===========================================================================
# 3. Validator Delegation
# ===========================================================================


class TestValidatorDelegation:
    """Tests that render() delegates to validate_renderer_request()."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_calls_validate_renderer_request(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should call validate_renderer_request with the request."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        # Make validate raise to stop pipeline
        mock_validate.side_effect = RendererValidationError(
            "test error",
            stage="validation",
        )

        with pytest.raises(RendererValidationError):
            renderer.render(request)

        mock_validate.assert_called_once_with(request)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_validation_error_propagates(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should propagate RendererValidationError unchanged."""
        mock_validate.side_effect = RendererValidationError(
            "invalid request",
            stage="validation",
            path="input_path",
        )
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererValidationError) as exc_info:
            renderer.render(request)

        assert exc_info.value.stage == "validation"
        assert exc_info.value.path == "input_path"
        assert "invalid request" in str(exc_info.value)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_validation_stops_pipeline(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should stop pipeline when validation fails."""
        mock_validate.side_effect = RendererValidationError("fail")
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererValidationError):
            renderer.render(request)

        # Provider should NOT be called
        provider.render.assert_not_called()


# ===========================================================================
# 4. Provider Delegation
# ===========================================================================


class TestProviderDelegation:
    """Tests that render() delegates to the provider."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_calls_provider_render(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should call provider.render with the request."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        renderer.render(request)

        provider.render.assert_called_once_with(request, None)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_provider_error_propagates(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should propagate RendererProviderError unchanged."""
        provider = _make_mock_provider()
        provider.render.side_effect = RendererProviderError(
            "provider failed",
            stage="provider_call",
        )
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererProviderError) as exc_info:
            renderer.render(request)

        assert exc_info.value.stage == "provider_call"
        assert "provider failed" in str(exc_info.value)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_provider_receives_exact_request(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should pass the exact request object to the provider."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        renderer.render(request)

        call_args = provider.render.call_args
        assert call_args[0][0] is request


# ===========================================================================
# 5. Successful Pipeline
# ===========================================================================


class TestSuccessfulPipeline:
    """Tests for successful pipeline execution."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_returns_renderer_result(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should return a RendererResult."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert isinstance(result, RendererResult)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_success(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result should contain provider's success flag."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert result.success is True

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_output_path(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result should contain provider's output_path."""
        expected_path = "/custom/output.mp4"
        provider_result = _make_provider_result(output_path=expected_path)
        provider = _make_mock_provider(result=provider_result)
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert result.output_path == expected_path

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_total_frames(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result should contain provider's total_frames."""
        provider_result = _make_provider_result(total_frames=500)
        provider = _make_mock_provider(result=provider_result)
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert result.total_frames == 500

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_generation_time_positive(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result duration_seconds should be >= 0."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert result.duration_seconds >= 0.0

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_pipeline_order(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Pipeline should execute in order: validate -> provider."""
        call_order = []
        mock_validate.side_effect = lambda r: call_order.append("validate")

        provider_result = _make_provider_result()
        provider = _make_mock_provider(result=provider_result)

        def track_render(
            request: Any,
            progress_callback: Any = None,
        ) -> RendererResult:
            call_order.append("provider")
            return provider_result

        provider.render.side_effect = track_render

        renderer = Renderer(provider=provider)
        request = _make_request()

        renderer.render(request)

        assert call_order == ["validate", "provider"]


# ===========================================================================
# 6. Metadata Preservation
# ===========================================================================


class TestMetadataPreservation:
    """Tests for metadata preservation."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_metadata_contains_request_paths(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result metadata should contain request paths."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request(
            input_path="/in.aitl",
            output_path="/out.mp4",
        )

        result = renderer.render(request)

        assert result.metadata is not None
        assert result.metadata["input_path"] == "/in.aitl"
        assert result.metadata["output_path"] == "/out.mp4"

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_metadata_includes_options(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result metadata should include request options."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request(options={"fps": 30, "width": 1920})

        result = renderer.render(request)

        assert result.metadata is not None
        assert result.metadata["fps"] == 30
        assert result.metadata["width"] == 1920


# ===========================================================================
# 7. Repeated Calls
# ===========================================================================


class TestRepeatedCalls:
    """Tests for repeated render() calls."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_repeated_calls_succeed(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should succeed on repeated calls."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        for _ in range(5):
            result = renderer.render(request)
            assert isinstance(result, RendererResult)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_repeated_calls_all_invoke_provider(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should invoke provider on every call."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        for _ in range(3):
            renderer.render(request)

        assert provider.render.call_count == 3

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_repeated_calls_all_invoke_validate(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Should validate on every call."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        for _ in range(3):
            renderer.render(request)

        assert mock_validate.call_count == 3


# ===========================================================================
# 8. Determinism
# ===========================================================================


class TestDeterminism:
    """Tests for deterministic pipeline execution."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_identical_requests_produce_identical_results(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Same request should produce same result structure."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result1 = renderer.render(request)
        result2 = renderer.render(request)

        assert result1.success == result2.success
        assert result1.output_path == result2.output_path


# ===========================================================================
# 9. Object Identity
# ===========================================================================


class TestObjectIdentity:
    """Tests for object identity guarantees."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_is_new_object_each_call(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Each render() call should return a new result object."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result1 = renderer.render(request)
        result2 = renderer.render(request)

        assert result1 is not result2


# ===========================================================================
# 10. Exception Chaining
# ===========================================================================


class TestExceptionChaining:
    """Tests for exception chaining with __cause__."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_unexpected_exception_wrapped_in_internal_error(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Unexpected exceptions should be wrapped in RendererInternalError."""
        provider = _make_mock_provider()
        provider.render.side_effect = RuntimeError("unexpected")
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererInternalError) as exc_info:
            renderer.render(request)

        assert exc_info.value.__cause__ is not None
        assert isinstance(exc_info.value.__cause__, RuntimeError)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_internal_error_preserves_cause_message(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Wrapped exception should preserve original message in __cause__."""
        provider = _make_mock_provider()
        provider.render.side_effect = RuntimeError("original message")
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererInternalError) as exc_info:
            renderer.render(request)

        assert "original message" in str(exc_info.value.__cause__)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_internal_error_stage_is_rendering(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Wrapped RendererInternalError should have stage='rendering'."""
        provider = _make_mock_provider()
        provider.render.side_effect = RuntimeError("fail")
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererInternalError) as exc_info:
            renderer.render(request)

        assert exc_info.value.stage == "rendering"

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_validation_error_not_wrapped(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """RendererValidationError should propagate without wrapping."""
        mock_validate.side_effect = RendererValidationError("bad request")
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererValidationError) as exc_info:
            renderer.render(request)

        assert exc_info.value.__cause__ is None

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_provider_error_not_wrapped(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """RendererProviderError should propagate without wrapping."""
        provider = _make_mock_provider()
        provider.render.side_effect = RendererProviderError("provider fail")
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererProviderError) as exc_info:
            renderer.render(request)

        assert exc_info.value.__cause__ is None

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_internal_error_not_double_wrapped(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """RendererInternalError should propagate without double wrapping."""
        provider = _make_mock_provider()
        provider.render.side_effect = RendererInternalError("already wrapped")
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererInternalError) as exc_info:
            renderer.render(request)

        assert "already wrapped" in str(exc_info.value)

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_value_error_wrapped(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """ValueError should be wrapped in RendererInternalError."""
        provider = _make_mock_provider()
        provider.render.side_effect = ValueError("bad value")
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererInternalError) as exc_info:
            renderer.render(request)

        assert isinstance(exc_info.value.__cause__, ValueError)


# ===========================================================================
# 11. Timing Accuracy
# ===========================================================================


class TestTimingAccuracy:
    """Tests for duration_seconds measurement."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_duration_seconds_is_non_negative(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """duration_seconds should be >= 0."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert result.duration_seconds >= 0.0

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_duration_seconds_uses_perf_counter(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """duration_seconds should be measured using time.perf_counter()."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        with patch(
            "docshort.renderer.renderer.time.perf_counter",
            side_effect=[0.0, 0.5],
        ):
            result = renderer.render(request)

        assert abs(result.duration_seconds - 0.5) < 0.001

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_duration_seconds_is_float(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """duration_seconds should be a float."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)

        assert isinstance(result.duration_seconds, float)


# ===========================================================================
# 12. Serialization Round-Trips
# ===========================================================================


class TestSerialization:
    """Tests for serialization round-trips."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_to_dict_round_trip(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result should survive to_dict() -> from_dict() round-trip."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)
        d = result.to_dict()
        reconstructed = RendererResult.from_dict(d)

        assert reconstructed.success == result.success
        assert reconstructed.output_path == result.output_path

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_result_to_dict_has_expected_keys(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Result to_dict() should contain expected keys."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        result = renderer.render(request)
        d = result.to_dict()

        assert "success" in d
        assert "output_path" in d
        assert "duration_seconds" in d


# ===========================================================================
# 13. Public API Surface
# ===========================================================================


class TestPublicAPI:
    """Tests for the public API surface."""

    def test_render_method_exists(self) -> None:
        """Renderer should have a render() method."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        assert hasattr(renderer, "render")
        assert callable(renderer.render)

    def test_constructor_is_public(self) -> None:
        """Renderer.__init__ should be public."""
        assert Renderer.__init__.__qualname__ == "Renderer.__init__"

    def test_render_is_public(self) -> None:
        """Renderer.render should be public."""
        assert Renderer.render.__qualname__ == "Renderer.render"


# ===========================================================================
# 14. Architecture Separation
# ===========================================================================


class TestArchitectureSeparation:
    """Tests for architecture separation guarantees."""

    def test_no_external_imports(self) -> None:
        """Renderer should not import external libraries."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        import_lines = [
            line
            for line in source.split("\n")
            if line.strip().startswith("import ") or line.strip().startswith("from ")
        ]
        import_text = "\n".join(import_lines).lower()

        forbidden = ["torch", "transformers", "edge_tts", "httpx", "aiohttp", "urllib3"]
        for lib in forbidden:
            assert lib not in import_text, f"Renderer should not import {lib}"

    def test_no_file_io(self) -> None:
        """Renderer should not perform file I/O."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "open(" not in source

    def test_no_json_parsing(self) -> None:
        """Renderer should not parse JSON."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "json.loads" not in source
        assert "json.dump" not in source

    def test_no_cache_imports(self) -> None:
        """Renderer should not import cache module."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "from docshort.cache" not in source
        assert "import Cache" not in source

    def test_no_workflow_imports(self) -> None:
        """Renderer should not import Workflow."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "Workflow" not in source

    def test_no_ai_director_imports(self) -> None:
        """Renderer should not import AIDirector."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "AIDirector" not in source

    def test_no_timeline_imports(self) -> None:
        """Renderer should not import Timeline."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "Timeline" not in source


# ===========================================================================
# 15. Forbidden Imports
# ===========================================================================


class TestForbiddenImports:
    """Tests for forbidden imports in the module."""

    def test_no_specific_provider_imports(self) -> None:
        """Should not import specific rendering provider implementations."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        forbidden = [
            "RustBinaryProvider",
            "FFmpegProvider",
            "SubprocessProvider",
        ]
        for name in forbidden:
            assert name not in source, f"Renderer should not import {name}"


# ===========================================================================
# 16. No Globals
# ===========================================================================


class TestNoGlobals:
    """Tests for no mutable global state."""

    def test_no_mutable_globals(self) -> None:
        """Should have no mutable module-level globals."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        lines = source.split("\n")
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("import"):
                continue
            if stripped.startswith("class ") or stripped.startswith("def "):
                continue
            if stripped.startswith("[") and "=" in stripped:
                pytest.fail(f"Found mutable global: {stripped}")
            if stripped.startswith("{") and "=" in stripped:
                pytest.fail(f"Found mutable global: {stripped}")


# ===========================================================================
# 17. No Mutation
# ===========================================================================


class TestNoMutation:
    """Tests for no mutation of inputs."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_request_not_mutated(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """render() should never mutate the request."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request(options={"key": "value"})

        renderer.render(request)

        assert request.options == {"key": "value"}


# ===========================================================================
# 18. No TODO/FIXME/HACK
# ===========================================================================


class TestNoTodoFixmeHack:
    """Tests for absence of TODO/FIXME/HACK markers."""

    def test_no_todo_markers(self) -> None:
        """Module should contain no TODO markers."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "TODO" not in source

    def test_no_fixme_markers(self) -> None:
        """Module should contain no FIXME markers."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "FIXME" not in source

    def test_no_hack_markers(self) -> None:
        """Module should contain no HACK markers."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "HACK" not in source

    def test_no_xxx_markers(self) -> None:
        """Module should contain no XXX markers."""
        import docshort.renderer.renderer as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        assert "XXX" not in source


# ===========================================================================
# 19. Module Docstring
# ===========================================================================


class TestModuleDocstring:
    """Tests for module-level documentation."""

    def test_module_has_docstring(self) -> None:
        """Module should have a docstring."""
        import docshort.renderer.renderer as mod

        assert mod.__doc__ is not None

    def test_module_docstring_mentions_pipeline(self) -> None:
        """Module docstring should describe the pipeline."""
        import docshort.renderer.renderer as mod

        assert "Pipeline" in mod.__doc__  # type: ignore[operator]

    def test_module_docstring_mentions_public_api(self) -> None:
        """Module docstring should mention Public API."""
        import docshort.renderer.renderer as mod

        assert "Public API" in mod.__doc__  # type: ignore[operator]


# ===========================================================================
# 20. Constructor Edge Cases
# ===========================================================================


class TestConstructorEdgeCases:
    """Additional constructor edge cases."""

    def test_constructor_empty_provider_name(self) -> None:
        """Should accept empty string provider_name."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider, provider_name="")
        assert renderer._provider_name == ""

    def test_constructor_empty_model(self) -> None:
        """Should accept empty string model."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider, model="")
        assert renderer._model == ""

    def test_constructor_long_provider_name(self) -> None:
        """Should accept long provider_name."""
        provider = _make_mock_provider()
        long_name = "a" * 1000
        renderer = Renderer(provider=provider, provider_name=long_name)
        assert renderer._provider_name == long_name

    def test_constructor_long_model_name(self) -> None:
        """Should accept long model name."""
        provider = _make_mock_provider()
        long_model = "m" * 1000
        renderer = Renderer(provider=provider, model=long_model)
        assert renderer._model == long_model

    def test_constructor_special_chars_provider_name(self) -> None:
        """Should accept special characters in provider_name."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider, provider_name="renderer-1.0_test")
        assert renderer._provider_name == "renderer-1.0_test"

    def test_constructor_multiple_instances_independent(self) -> None:
        """Multiple instances should be independent."""
        p1 = _make_mock_provider()
        p2 = _make_mock_provider()
        r1 = Renderer(provider=p1, provider_name="r1", model="m1")
        r2 = Renderer(provider=p2, provider_name="r2", model="m2")
        assert r1._provider is p1
        assert r2._provider is p2
        assert r1._provider_name == "r1"
        assert r2._provider_name == "r2"


# ===========================================================================
# 21. Provider Mock Behavior
# ===========================================================================


class TestProviderMockBehavior:
    """Tests for provider mock behavior and interaction patterns."""

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_provider_called_once_per_render(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Provider.render() should be called exactly once per render()."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        renderer.render(request)

        assert provider.render.call_count == 1

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_provider_not_called_on_validation_error(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Provider should not be called if validation fails."""
        mock_validate.side_effect = RendererValidationError("fail")
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        with pytest.raises(RendererValidationError):
            renderer.render(request)

        provider.render.assert_not_called()

    @patch(
        "docshort.renderer.renderer.validate_renderer_request",
    )
    def test_progress_callback_forwarded(
        self,
        mock_validate: MagicMock,
    ) -> None:
        """Progress callback should be forwarded to provider."""
        provider = _make_mock_provider()
        renderer = Renderer(provider=provider)
        request = _make_request()

        def progress_cb(progress: RendererProgress) -> None:
            pass

        renderer.render(request, progress_callback=progress_cb)

        provider.render.assert_called_once_with(request, progress_cb)


# ===========================================================================
# 22. _validate_provider Helper
# ===========================================================================


class TestValidateProviderHelper:
    """Tests for the _validate_provider helper function."""

    def test_none_raises_validation_error(self) -> None:
        """Should raise RendererValidationError for None."""
        with pytest.raises(RendererValidationError):
            _validate_provider(None)

    def test_string_raises_validation_error(self) -> None:
        """Should raise RendererValidationError for string."""
        with pytest.raises(RendererValidationError):
            _validate_provider("not-a-provider")

    def test_int_raises_validation_error(self) -> None:
        """Should raise RendererValidationError for int."""
        with pytest.raises(RendererValidationError):
            _validate_provider(42)

    def test_dict_raises_validation_error(self) -> None:
        """Should raise RendererValidationError for dict."""
        with pytest.raises(RendererValidationError):
            _validate_provider({})

    def test_list_raises_validation_error(self) -> None:
        """Should raise RendererValidationError for list."""
        with pytest.raises(RendererValidationError):
            _validate_provider([])

    def test_valid_provider_passes(self) -> None:
        """Should not raise for valid RendererProvider."""

        class MockRenderer:
            def render(
                self,
                request: RendererRequest,
                progress_callback: RendererProgressCallback | None = None,
            ) -> RendererResult:
                return RendererResult(success=True)

        _validate_provider(MockRenderer())  # Should not raise

    def test_error_stage_is_initialization(self) -> None:
        """Error should have stage='initialization'."""
        with pytest.raises(RendererValidationError) as exc_info:
            _validate_provider(None)
        assert exc_info.value.stage == "initialization"

    def test_error_path_is_provider(self) -> None:
        """Error should have path='provider'."""
        with pytest.raises(RendererValidationError) as exc_info:
            _validate_provider(None)
        assert exc_info.value.path == "provider"


# ===========================================================================
# 23. _build_result_metadata Helper
# ===========================================================================


class TestBuildResultMetadata:
    """Tests for the _build_result_metadata helper function."""

    def test_includes_input_path(self) -> None:
        """Should include input_path from request."""
        request = _make_request(input_path="/in.aitl")
        metadata = _build_result_metadata(request)
        assert metadata["input_path"] == "/in.aitl"

    def test_includes_output_path(self) -> None:
        """Should include output_path from request."""
        request = _make_request(output_path="/out.mp4")
        metadata = _build_result_metadata(request)
        assert metadata["output_path"] == "/out.mp4"

    def test_includes_options(self) -> None:
        """Should include options when present."""
        request = _make_request(options={"fps": 30})
        metadata = _build_result_metadata(request)
        assert metadata["fps"] == 30

    def test_no_options(self) -> None:
        """Should handle None options."""
        request = _make_request(options=None)
        object.__setattr__(request, "options", None)
        metadata = _build_result_metadata(request)
        assert "fps" not in metadata

    def test_returns_dict(self) -> None:
        """Should return a dict."""
        request = _make_request()
        metadata = _build_result_metadata(request)
        assert isinstance(metadata, dict)

    def test_base_keys_always_present(self) -> None:
        """Base keys should always be present."""
        request = _make_request()
        metadata = _build_result_metadata(request)

        expected_keys = {"input_path", "output_path"}
        assert expected_keys <= set(metadata.keys())
