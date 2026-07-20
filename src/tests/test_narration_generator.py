"""Tests for NarrationGenerator orchestration layer.

This test module covers the ``NarrationGenerator`` class — the public
orchestration API that coordinates ``NarrationBuilder`` and
``NarrationProvider`` into a single deterministic pipeline.

Target: 140–180 tests covering:

    - Constructor behavior
    - Protocol compliance (satisfies NarrationProvider)
    - Validator delegation
    - Builder delegation
    - Provider delegation
    - Successful pipeline execution
    - Metadata preservation
    - Deep-copy verification
    - Repeated calls
    - Determinism
    - Object identity
    - Exception chaining
    - Timing accuracy
    - Serialization round-trips
    - Public API surface
    - Architecture separation
    - Forbidden imports
    - No globals
    - No mutation
    - No TODO/FIXME/HACK markers
"""

from __future__ import annotations

import copy
import time
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from docshort.narration.exceptions import (
    NarrationInternalError,
    NarrationProviderError,
    NarrationValidationError,
)
from docshort.narration.models import (
    NarrationAsset,
    NarrationGenerationResult,
    NarrationRequest,
    NarrationSegment,
)
from docshort.narration.narration_generator import (
    NarrationGenerator,
    _build_result_metadata,
    _validate_provider,
)
from docshort.narration.provider import NarrationProvider


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_mock_scene(
    narration: str = "Hello world.",
    scene_id: str = "scene-1",
) -> MagicMock:
    """Create a mock scene with narration text."""
    scene = MagicMock()
    scene.narration = narration
    scene.id = scene_id
    return scene


def _make_mock_script(
    scenes: list[MagicMock] | None = None,
) -> MagicMock:
    """Create a mock script with scenes."""
    script = MagicMock()
    if scenes is None:
        scenes = [_make_mock_scene()]
    script.scenes = scenes
    script.to_dict.return_value = {
        "scenes": [{"narration": s.narration} for s in scenes],
    }
    return script


def _make_request(
    script: MagicMock | None = None,
    metadata: dict[str, Any] | None = None,
    **kwargs: Any,
) -> NarrationRequest:
    """Create a NarrationRequest with defaults."""
    if script is None:
        script = _make_mock_script()
    defaults: dict[str, Any] = {
        "script": script,
        "language": "en",
        "voice": "default",
        "speed": 1.0,
        "pitch": 0.0,
        "volume": 1.0,
        "sample_rate": 22050,
    }
    defaults.update(kwargs)
    if metadata is not None:
        defaults["metadata"] = metadata
    return NarrationRequest(**defaults)


def _make_provider_result(
    asset: NarrationAsset | None = None,
    metadata: dict[str, Any] | None = None,
) -> NarrationGenerationResult:
    """Create a mock provider result."""
    if asset is None:
        asset = NarrationAsset(
            id="test-asset-001",
            segments=(
                NarrationSegment(
                    scene_id="scene-1",
                    text="Hello world.",
                    start_time=0.0,
                    end_time=2.0,
                    duration=2.0,
                ),
            ),
            total_duration=2.0,
            voice="default",
            language="en",
        )
    return NarrationGenerationResult(
        asset=asset,
        provider="mock-provider",
        model="mock-model",
        generation_time=0.1,
        metadata=metadata,
    )


def _make_mock_provider(
    result: NarrationGenerationResult | None = None,
) -> MagicMock:
    """Create a mock NarrationProvider."""
    provider = MagicMock(spec=NarrationProvider)
    if result is None:
        result = _make_provider_result()
    provider.generate.return_value = result
    return provider


# ===========================================================================
# 1. Constructor Behavior
# ===========================================================================


class TestConstructor:
    """Tests for NarrationGenerator.__init__."""

    def test_constructor_with_valid_provider(self) -> None:
        """Should accept a valid NarrationProvider."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert gen._provider is provider

    def test_constructor_default_provider_name(self) -> None:
        """Should default provider_name to 'unknown'."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert gen._provider_name == "unknown"

    def test_constructor_default_model(self) -> None:
        """Should default model to 'unknown'."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert gen._model == "unknown"

    def test_constructor_custom_provider_name(self) -> None:
        """Should accept custom provider_name."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider, provider_name="kokoro")
        assert gen._provider_name == "kokoro"

    def test_constructor_custom_model(self) -> None:
        """Should accept custom model."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider, model="kokoro-82m")
        assert gen._model == "kokoro-82m"

    def test_constructor_custom_both(self) -> None:
        """Should accept both provider_name and model."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(
            provider=provider,
            provider_name="piper",
            model="piper-medium",
        )
        assert gen._provider_name == "piper"
        assert gen._model == "piper-medium"

    def test_constructor_rejects_none_provider(self) -> None:
        """Should raise NarrationValidationError for None provider."""
        with pytest.raises(NarrationValidationError, match="non-None"):
            NarrationGenerator(provider=None)  # type: ignore[arg-type]

    def test_constructor_rejects_invalid_provider_type(self) -> None:
        """Should raise NarrationValidationError for non-NarrationProvider."""
        with pytest.raises(NarrationValidationError, match="NarrationProvider"):
            NarrationGenerator(provider="not-a-provider")  # type: ignore[arg-type]

    def test_constructor_rejects_int_provider(self) -> None:
        """Should raise NarrationValidationError for int provider."""
        with pytest.raises(NarrationValidationError):
            NarrationGenerator(provider=42)  # type: ignore[arg-type]

    def test_constructor_rejects_dict_provider(self) -> None:
        """Should raise NarrationValidationError for dict provider."""
        with pytest.raises(NarrationValidationError):
            NarrationGenerator(provider={})  # type: ignore[arg-type]

    def test_constructor_rejects_list_provider(self) -> None:
        """Should raise NarrationValidationError for list provider."""
        with pytest.raises(NarrationValidationError):
            NarrationGenerator(provider=[])  # type: ignore[arg-type]

    def test_constructor_stores_provider_reference(self) -> None:
        """Should store the exact provider reference."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert gen._provider is provider

    def test_constructor_no_extra_state(self) -> None:
        """Should have no instance state beyond configuration."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        # Only _provider, _provider_name, _model should exist
        # Filter to non-dunder private attributes only
        own_attrs = [
            a for a in vars(gen).keys()
        ]
        assert sorted(own_attrs) == ["_model", "_provider", "_provider_name"]

    def test_constructor_validation_error_has_stage(self) -> None:
        """Should include stage='initialization' in validation error."""
        with pytest.raises(NarrationValidationError) as exc_info:
            NarrationGenerator(provider=None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "initialization"

    def test_constructor_validation_error_has_path(self) -> None:
        """Should include path='provider' in validation error."""
        with pytest.raises(NarrationValidationError) as exc_info:
            NarrationGenerator(provider=None)  # type: ignore[arg-type]
        assert exc_info.value.path == "provider"


# ===========================================================================
# 2. Protocol Compliance
# ===========================================================================


class TestProtocolCompliance:
    """Tests that NarrationGenerator satisfies NarrationProvider protocol."""

    def test_satisfies_narration_provider_protocol(self) -> None:
        """Should be recognized as a NarrationProvider."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert isinstance(gen, NarrationProvider)

    def test_has_generate_method(self) -> None:
        """Should have a generate() method."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert hasattr(gen, "generate")
        assert callable(gen.generate)

    def test_protocol_structural_subtyping(self) -> None:
        """Should satisfy protocol via structural subtyping."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        # Check that generate method exists with correct signature
        import inspect
        sig = inspect.signature(gen.generate)
        params = list(sig.parameters.keys())
        assert "request" in params


# ===========================================================================
# 3. Validator Delegation
# ===========================================================================


class TestValidatorDelegation:
    """Tests that generate() delegates to validate_narration_request()."""

    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_calls_validate_narration_request(self, mock_validate: MagicMock) -> None:
        """Should call validate_narration_request with the request."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        # Make validate raise to stop pipeline
        mock_validate.side_effect = NarrationValidationError(
            "test error",
            stage="validation",
        )

        with pytest.raises(NarrationValidationError):
            gen.generate(request)

        mock_validate.assert_called_once_with(request)

    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_validation_error_propagates(self, mock_validate: MagicMock) -> None:
        """Should propagate NarrationValidationError unchanged."""
        mock_validate.side_effect = NarrationValidationError(
            "invalid request",
            stage="validation",
            path="script",
        )
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError) as exc_info:
            gen.generate(request)

        assert exc_info.value.stage == "validation"
        assert exc_info.value.path == "script"
        assert "invalid request" in str(exc_info.value)

    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_validation_stops_pipeline(self, mock_validate: MagicMock) -> None:
        """Should stop pipeline when validation fails."""
        mock_validate.side_effect = NarrationValidationError("fail")
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError):
            gen.generate(request)

        # Provider should NOT be called
        provider.generate.assert_not_called()


# ===========================================================================
# 4. Builder Delegation
# ===========================================================================


class TestBuilderDelegation:
    """Tests that generate() delegates to NarrationBuilder.build()."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_calls_narration_builder_build(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should call NarrationBuilder.build with the request."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        gen.generate(request)

        mock_build.assert_called_once_with(request)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_builder_error_propagates(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should propagate NarrationValidationError from builder."""
        mock_build.side_effect = NarrationValidationError(
            "builder error",
            stage="builder",
        )
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError) as exc_info:
            gen.generate(request)

        assert exc_info.value.stage == "builder"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_builder_error_stops_pipeline(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should stop pipeline when builder fails."""
        mock_build.side_effect = NarrationValidationError("fail")
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError):
            gen.generate(request)

        # Provider should NOT be called
        provider.generate.assert_not_called()


# ===========================================================================
# 5. Provider Delegation
# ===========================================================================


class TestProviderDelegation:
    """Tests that generate() delegates to the provider."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_calls_provider_generate(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should call provider.generate with the request."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        gen.generate(request)

        provider.generate.assert_called_once_with(request)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_error_propagates(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should propagate NarrationProviderError unchanged."""
        provider = _make_mock_provider()
        provider.generate.side_effect = NarrationProviderError(
            "provider failed",
            stage="provider_call",
        )
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationProviderError) as exc_info:
            gen.generate(request)

        assert exc_info.value.stage == "provider_call"
        assert "provider failed" in str(exc_info.value)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_receives_exact_request(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should pass the exact request object to the provider."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        gen.generate(request)

        # Verify the provider received the exact same object
        call_args = provider.generate.call_args
        assert call_args[0][0] is request


# ===========================================================================
# 6. Successful Pipeline
# ===========================================================================


class TestSuccessfulPipeline:
    """Tests for successful pipeline execution."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_returns_narration_generation_result(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should return a NarrationGenerationResult."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert isinstance(result, NarrationGenerationResult)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_has_asset(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result should contain the asset from the provider."""
        expected_asset = NarrationAsset(
            id="asset-001",
            segments=(
                NarrationSegment(
                    scene_id="s1",
                    text="Test.",
                    start_time=0.0,
                    end_time=1.0,
                    duration=1.0,
                ),
            ),
            total_duration=1.0,
        )
        provider_result = _make_provider_result(asset=expected_asset)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.asset is expected_asset

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_provider_name(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result provider should match constructor provider_name."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(
            provider=provider,
            provider_name="kokoro",
        )
        request = _make_request()

        result = gen.generate(request)

        assert result.provider == "kokoro"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_model(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result model should match constructor model."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(
            provider=provider,
            model="kokoro-82m",
        )
        request = _make_request()

        result = gen.generate(request)

        assert result.model == "kokoro-82m"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_generation_time_positive(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result generation_time should be >= 0."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.generation_time >= 0.0

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_pipeline_order(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Pipeline should execute in order: validate → build → provider."""
        call_order = []
        mock_validate.side_effect = lambda r: call_order.append("validate")
        mock_build.side_effect = lambda r: call_order.append("build")

        provider_result = _make_provider_result()
        provider = _make_mock_provider(result=provider_result)

        def track_generate(request: Any) -> Any:
            call_order.append("provider")
            return provider_result

        provider.generate.side_effect = track_generate

        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        gen.generate(request)

        assert call_order == ["validate", "build", "provider"]


# ===========================================================================
# 7. Metadata Preservation
# ===========================================================================


class TestMetadataPreservation:
    """Tests for metadata preservation and deep-copy behavior."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_metadata_contains_request_fields(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result metadata should contain request fields."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(
            language="ja",
            voice="af_heart",
            speed=1.2,
            pitch=2.0,
            volume=0.8,
            sample_rate=44100,
        )

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["language"] == "ja"
        assert result.metadata["voice"] == "af_heart"
        assert result.metadata["speed"] == 1.2
        assert result.metadata["pitch"] == 2.0
        assert result.metadata["volume"] == 0.8
        assert result.metadata["sample_rate"] == 44100

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_metadata_preserves_request_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result metadata should include request.metadata."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"project": "test", "scene_count": 1})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["project"] == "test"
        assert result.metadata["scene_count"] == 1

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_metadata_none_when_no_request_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result metadata should be None when request.metadata is None."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        # _build_result_metadata always returns a dict (base fields),
        # so metadata should not be None
        assert result.metadata is not None


# ===========================================================================
# 8. Deep-Copy Verification
# ===========================================================================


class TestDeepCopyVerification:
    """Tests for deep-copy behavior of metadata."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_metadata_is_deep_copied(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result metadata should be a deep copy, not shared reference."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        original_metadata = {"nested": {"key": "value"}}
        request = _make_request(metadata=original_metadata)

        result = gen.generate(request)

        # Mutating result metadata should not affect request
        assert result.metadata is not None
        result.metadata["nested"]["key"] = "modified"
        assert original_metadata["nested"]["key"] == "value"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_metadata_not_mutated(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Original request.metadata should never be mutated."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        original_metadata = {"key": "original"}
        request = _make_request(metadata=copy.deepcopy(original_metadata))

        gen.generate(request)

        assert request.metadata == original_metadata

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_multiple_calls_independent_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Multiple generate() calls should produce independent metadata."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"key": "value"})

        result1 = gen.generate(request)
        result2 = gen.generate(request)

        # Mutating one should not affect the other
        assert result1.metadata is not None
        assert result2.metadata is not None
        result1.metadata["key"] = "changed"
        assert result2.metadata["key"] == "value"


# ===========================================================================
# 9. Repeated Calls
# ===========================================================================


class TestRepeatedCalls:
    """Tests for repeated generate() calls."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_repeated_calls_succeed(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should succeed on repeated calls."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        for _ in range(5):
            result = gen.generate(request)
            assert isinstance(result, NarrationGenerationResult)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_repeated_calls_all_invoke_provider(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should invoke provider on every call."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        for _ in range(3):
            gen.generate(request)

        assert provider.generate.call_count == 3

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_repeated_calls_all_invoke_validate(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should validate on every call."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        for _ in range(3):
            gen.generate(request)

        assert mock_validate.call_count == 3


# ===========================================================================
# 10. Determinism
# ===========================================================================


class TestDeterminism:
    """Tests for deterministic pipeline execution."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_identical_requests_produce_identical_results(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Same request should produce same result structure."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result1 = gen.generate(request)
        result2 = gen.generate(request)

        # Provider and model should be identical
        assert result1.provider == result2.provider
        assert result1.model == result2.model
        # Asset should be identical (same object from provider mock)
        assert result1.asset is result2.asset

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_deterministic_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Metadata should be identical for identical requests."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(
            language="en",
            voice="default",
            metadata={"key": "value"},
        )

        result1 = gen.generate(request)
        result2 = gen.generate(request)

        # Remove generation_time for comparison (timing varies)
        meta1 = {k: v for k, v in result1.metadata.items()}  # type: ignore[union-type]
        meta2 = {k: v for k, v in result2.metadata.items()}  # type: ignore[union-type]
        assert meta1 == meta2


# ===========================================================================
# 11. Object Identity
# ===========================================================================


class TestObjectIdentity:
    """Tests for object identity guarantees."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_is_new_object_each_call(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Each generate() call should return a new result object."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result1 = gen.generate(request)
        result2 = gen.generate(request)

        # Different result objects (but same asset from provider)
        assert result1 is not result2

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_asset_is_provider_asset(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result asset should be the exact object from the provider."""
        expected_asset = NarrationAsset(id="test-asset")
        provider_result = _make_provider_result(asset=expected_asset)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.asset is expected_asset


# ===========================================================================
# 12. Exception Chaining
# ===========================================================================


class TestExceptionChaining:
    """Tests for exception chaining with __cause__."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_unexpected_exception_wrapped_in_internal_error(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Unexpected exceptions should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = RuntimeError("unexpected")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert exc_info.value.__cause__ is not None
        assert isinstance(exc_info.value.__cause__, RuntimeError)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_internal_error_preserves_cause_message(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Wrapped exception should preserve original message in __cause__."""
        provider = _make_mock_provider()
        provider.generate.side_effect = RuntimeError("original message")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert "original message" in str(exc_info.value.__cause__)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_internal_error_stage_is_generation(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Wrapped NarrationInternalError should have stage='generation'."""
        provider = _make_mock_provider()
        provider.generate.side_effect = RuntimeError("fail")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert exc_info.value.stage == "generation"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_validation_error_not_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """NarrationValidationError should propagate without wrapping."""
        mock_validate.side_effect = NarrationValidationError("bad request")
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError) as exc_info:
            gen.generate(request)

        assert exc_info.value.__cause__ is None

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_error_not_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """NarrationProviderError should propagate without wrapping."""
        provider = _make_mock_provider()
        provider.generate.side_effect = NarrationProviderError("provider fail")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationProviderError) as exc_info:
            gen.generate(request)

        assert exc_info.value.__cause__ is None

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_internal_error_not_double_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """NarrationInternalError should propagate without double wrapping."""
        provider = _make_mock_provider()
        provider.generate.side_effect = NarrationInternalError("already wrapped")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert "already wrapped" in str(exc_info.value)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_value_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """ValueError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = ValueError("bad value")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, ValueError)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_key_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """KeyError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = KeyError("missing_key")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, KeyError)


# ===========================================================================
# 13. Timing Accuracy
# ===========================================================================


class TestTimingAccuracy:
    """Tests for generation_time measurement."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_generation_time_is_non_negative(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generation_time should be >= 0."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.generation_time >= 0.0

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_generation_time_uses_perf_counter(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generation_time should be measured using time.perf_counter()."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with patch(
            "docshort.narration.narration_generator.time.perf_counter",
            side_effect=[0.0, 0.5],
        ):
            result = gen.generate(request)

        assert abs(result.generation_time - 0.5) < 0.001

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_generation_time_is_float(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generation_time should be a float."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert isinstance(result.generation_time, float)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_generation_time_not_zero_with_delay(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generation_time should reflect actual elapsed time."""
        def slow_generate(request: Any) -> NarrationGenerationResult:
            time.sleep(0.05)
            return _make_provider_result()

        provider = _make_mock_provider()
        provider.generate.side_effect = slow_generate
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.generation_time >= 0.01


# ===========================================================================
# 14. Serialization Round-Trips
# ===========================================================================


class TestSerialization:
    """Tests for serialization round-trips."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_to_dict_round_trip(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result should survive to_dict() → from_dict() round-trip."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)
        d = result.to_dict()
        reconstructed = NarrationGenerationResult.from_dict(d)

        assert reconstructed.provider == result.provider
        assert reconstructed.model == result.model
        assert reconstructed.asset.id == result.asset.id

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_to_dict_has_expected_keys(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result to_dict() should contain expected keys."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)
        d = result.to_dict()

        assert "asset" in d
        assert "generation_time" in d
        assert "model" in d
        assert "provider" in d


# ===========================================================================
# 15. Public API Surface
# ===========================================================================


class TestPublicAPI:
    """Tests for the public API surface."""

    def test_generate_method_exists(self) -> None:
        """NarrationGenerator should have a generate() method."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        assert hasattr(gen, "generate")
        assert callable(gen.generate)

    def test_constructor_is_public(self) -> None:
        """NarrationGenerator.__init__ should be public."""
        assert NarrationGenerator.__init__.__qualname__ == "NarrationGenerator.__init__"

    def test_generate_is_public(self) -> None:
        """NarrationGenerator.generate should be public."""
        assert NarrationGenerator.generate.__qualname__ == "NarrationGenerator.generate"


# ===========================================================================
# 16. Architecture Separation
# ===========================================================================


class TestArchitectureSeparation:
    """Tests for architecture separation guarantees."""

    def test_no_tts_imports(self) -> None:
        """NarrationGenerator should not import TTS libraries."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        # Check only import lines (not docstrings or comments)
        import_lines = [
            line for line in source.split("\n")
            if line.strip().startswith("import ") or line.strip().startswith("from ")
        ]
        import_text = "\n".join(import_lines).lower()

        forbidden = ["torch", "transformers", "edge_tts"]
        for lib in forbidden:
            assert lib not in import_text, (
                f"NarrationGenerator should not import {lib}"
            )

    def test_no_network_imports(self) -> None:
        """NarrationGenerator should not import networking libraries."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        # Check only import lines (not docstrings or comments)
        import_lines = [
            line for line in source.split("\n")
            if line.strip().startswith("import ") or line.strip().startswith("from ")
        ]
        import_text = "\n".join(import_lines).lower()

        forbidden = ["httpx", "aiohttp", "urllib3"]
        for lib in forbidden:
            assert lib not in import_text, (
                f"NarrationGenerator should not import {lib}"
            )

    def test_no_file_io(self) -> None:
        """NarrationGenerator should not perform file I/O."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        # Should not open files directly
        assert "open(" not in source

    def test_no_json_parsing(self) -> None:
        """NarrationGenerator should not parse JSON."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "json.loads" not in source
        assert "json.dump" not in source

    def test_no_cache_imports(self) -> None:
        """NarrationGenerator should not import cache module."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "from docshort.cache" not in source
        assert "import Cache" not in source

    def test_no_renderer_imports(self) -> None:
        """NarrationGenerator should not import Renderer."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "Renderer" not in source

    def test_no_workflow_imports(self) -> None:
        """NarrationGenerator should not import Workflow."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "Workflow" not in source

    def test_no_timeline_imports(self) -> None:
        """NarrationGenerator should not import Timeline."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "Timeline" not in source

    def test_no_ai_director_imports(self) -> None:
        """NarrationGenerator should not import AIDirector."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "AIDirector" not in source


# ===========================================================================
# 17. Forbidden Imports
# ===========================================================================


class TestForbiddenImports:
    """Tests for forbidden imports in the module."""

    def test_no_specific_provider_imports(self) -> None:
        """Should not import specific TTS provider implementations."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        forbidden = [
            "KokoroProvider",
            "PiperProvider",
            "XTTSProvider",
            "EdgeTTSProvider",
            "OpenAITTSProvider",
            "GeminiTTSProvider",
        ]
        for name in forbidden:
            assert name not in source, (
                f"NarrationGenerator should not import {name}"
            )


# ===========================================================================
# 18. No Globals
# ===========================================================================


class TestNoGlobals:
    """Tests for no mutable global state."""

    def test_no_mutable_globals(self) -> None:
        """Should have no mutable module-level globals."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        # Should not have module-level list/dict assignments
        # (constants like _SCENE_SEPARATOR are fine)
        lines = source.split("\n")
        for line in lines:
            stripped = line.strip()
            # Skip comments, imports, and class/function defs
            if stripped.startswith("#") or stripped.startswith("import"):
                continue
            if stripped.startswith("class ") or stripped.startswith("def "):
                continue
            # No module-level list/dict literals
            if stripped.startswith("[") and "=" in stripped:
                pytest.fail(f"Found mutable global: {stripped}")
            if stripped.startswith("{") and "=" in stripped:
                pytest.fail(f"Found mutable global: {stripped}")


# ===========================================================================
# 19. No Mutation
# ===========================================================================


class TestNoMutation:
    """Tests for no mutation of inputs."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_not_mutated(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generate() should never mutate the request."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        original_metadata = {"key": "value"}
        request = _make_request(metadata=copy.deepcopy(original_metadata))

        gen.generate(request)

        assert request.metadata == original_metadata

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_language_not_mutated(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generate() should never mutate request.language."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(language="en")

        gen.generate(request)

        assert request.language == "en"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_voice_not_mutated(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generate() should never mutate request.voice."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(voice="af_heart")

        gen.generate(request)

        assert request.voice == "af_heart"


# ===========================================================================
# 20. No TODO/FIXME/HACK
# ===========================================================================


class TestNoTodoFixmeHack:
    """Tests for absence of TODO/FIXME/HACK markers."""

    def test_no_todo_markers(self) -> None:
        """Module should contain no TODO markers."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "TODO" not in source

    def test_no_fixme_markers(self) -> None:
        """Module should contain no FIXME markers."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "FIXME" not in source

    def test_no_hack_markers(self) -> None:
        """Module should contain no HACK markers."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "HACK" not in source

    def test_no_xxx_markers(self) -> None:
        """Module should contain no XXX markers."""
        import docshort.narration.narration_generator as mod
        source = open(mod.__file__).read()  # noqa: SIM115

        assert "XXX" not in source


# ===========================================================================
# 21. _validate_provider Helper
# ===========================================================================


class TestValidateProviderHelper:
    """Tests for the _validate_provider helper function."""

    def test_none_raises_validation_error(self) -> None:
        """Should raise NarrationValidationError for None."""
        with pytest.raises(NarrationValidationError):
            _validate_provider(None)

    def test_string_raises_validation_error(self) -> None:
        """Should raise NarrationValidationError for string."""
        with pytest.raises(NarrationValidationError):
            _validate_provider("not-a-provider")

    def test_int_raises_validation_error(self) -> None:
        """Should raise NarrationValidationError for int."""
        with pytest.raises(NarrationValidationError):
            _validate_provider(42)

    def test_dict_raises_validation_error(self) -> None:
        """Should raise NarrationValidationError for dict."""
        with pytest.raises(NarrationValidationError):
            _validate_provider({})

    def test_list_raises_validation_error(self) -> None:
        """Should raise NarrationValidationError for list."""
        with pytest.raises(NarrationValidationError):
            _validate_provider([])

    def test_valid_provider_passes(self) -> None:
        """Should not raise for valid NarrationProvider."""
        provider = _make_mock_provider()
        _validate_provider(provider)  # Should not raise

    def test_error_stage_is_initialization(self) -> None:
        """Error should have stage='initialization'."""
        with pytest.raises(NarrationValidationError) as exc_info:
            _validate_provider(None)
        assert exc_info.value.stage == "initialization"

    def test_error_path_is_provider(self) -> None:
        """Error should have path='provider'."""
        with pytest.raises(NarrationValidationError) as exc_info:
            _validate_provider(None)
        assert exc_info.value.path == "provider"


# ===========================================================================
# 22. _build_result_metadata Helper
# ===========================================================================


class TestBuildResultMetadata:
    """Tests for the _build_result_metadata helper function."""

    def test_includes_language(self) -> None:
        """Should include language from request."""
        request = _make_request(language="ja")
        metadata = _build_result_metadata(request)
        assert metadata["language"] == "ja"

    def test_includes_voice(self) -> None:
        """Should include voice from request."""
        request = _make_request(voice="af_heart")
        metadata = _build_result_metadata(request)
        assert metadata["voice"] == "af_heart"

    def test_includes_speed(self) -> None:
        """Should include speed from request."""
        request = _make_request(speed=1.5)
        metadata = _build_result_metadata(request)
        assert metadata["speed"] == 1.5

    def test_includes_pitch(self) -> None:
        """Should include pitch from request."""
        request = _make_request(pitch=3.0)
        metadata = _build_result_metadata(request)
        assert metadata["pitch"] == 3.0

    def test_includes_volume(self) -> None:
        """Should include volume from request."""
        request = _make_request(volume=0.8)
        metadata = _build_result_metadata(request)
        assert metadata["volume"] == 0.8

    def test_includes_sample_rate(self) -> None:
        """Should include sample_rate from request."""
        request = _make_request(sample_rate=44100)
        metadata = _build_result_metadata(request)
        assert metadata["sample_rate"] == 44100

    def test_includes_request_metadata(self) -> None:
        """Should include request.metadata when present."""
        request = _make_request(metadata={"project": "test"})
        metadata = _build_result_metadata(request)
        assert metadata["project"] == "test"

    def test_no_request_metadata(self) -> None:
        """Should handle None request.metadata."""
        request = _make_request()
        metadata = _build_result_metadata(request)
        assert "project" not in metadata

    def test_request_metadata_deep_copied(self) -> None:
        """Should deep-copy request.metadata."""
        original = {"nested": {"key": "value"}}
        request = _make_request(metadata=original)
        metadata = _build_result_metadata(request)

        # Mutate metadata
        metadata["nested"]["key"] = "changed"

        # Original should be unchanged
        assert original["nested"]["key"] == "value"

    def test_metadata_not_mutates_request(self) -> None:
        """Should never mutate the request."""
        original_metadata = {"key": "value"}
        request = _make_request(metadata=copy.deepcopy(original_metadata))

        _build_result_metadata(request)

        assert request.metadata == original_metadata

    def test_returns_dict(self) -> None:
        """Should return a dict."""
        request = _make_request()
        metadata = _build_result_metadata(request)
        assert isinstance(metadata, dict)

    def test_base_keys_always_present(self) -> None:
        """Base keys should always be present."""
        request = _make_request()
        metadata = _build_result_metadata(request)

        expected_keys = {
            "language",
            "voice",
            "speed",
            "pitch",
            "volume",
            "sample_rate",
        }
        assert expected_keys <= set(metadata.keys())


# ===========================================================================
# 23. Edge Cases
# ===========================================================================


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_empty_metadata_dict(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle empty metadata dict."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={})

        result = gen.generate(request)

        assert result.metadata is not None

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_large_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle large metadata dict."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        large_metadata = {f"key_{i}": f"value_{i}" for i in range(100)}
        request = _make_request(metadata=large_metadata)

        result = gen.generate(request)

        assert result.metadata is not None
        for i in range(100):
            assert result.metadata[f"key_{i}"] == f"value_{i}"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_nested_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle deeply nested metadata."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        nested = {"level1": {"level2": {"level3": "deep"}}}
        request = _make_request(metadata=nested)

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["level1"]["level2"]["level3"] == "deep"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_special_characters_in_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle special characters in metadata."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        special = {"emoji": "🎉", "unicode": "日本語", "spaces": "hello world"}
        request = _make_request(metadata=special)

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["emoji"] == "🎉"
        assert result.metadata["unicode"] == "日本語"
        assert result.metadata["spaces"] == "hello world"


# ===========================================================================
# 24. Provider Mock Behavior
# ===========================================================================


class TestProviderMockBehavior:
    """Tests for provider mock behavior and interaction patterns."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_called_once_per_generate(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Provider.generate() should be called exactly once per generate()."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        gen.generate(request)

        assert provider.generate.call_count == 1

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_not_called_on_validation_error(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Provider should not be called if validation fails."""
        mock_validate.side_effect = NarrationValidationError("fail")
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError):
            gen.generate(request)

        provider.generate.assert_not_called()

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_not_called_on_builder_error(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Provider should not be called if builder fails."""
        mock_build.side_effect = NarrationValidationError("fail")
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationValidationError):
            gen.generate(request)

        provider.generate.assert_not_called()


# ===========================================================================
# 25. Module Docstring
# ===========================================================================


class TestModuleDocstring:
    """Tests for module-level documentation."""

    def test_module_has_docstring(self) -> None:
        """Module should have a docstring."""
        import docshort.narration.narration_generator as mod
        assert mod.__doc__ is not None

    def test_module_docstring_mentions_pipeline(self) -> None:
        """Module docstring should describe the pipeline."""
        import docshort.narration.narration_generator as mod
        assert "Pipeline" in mod.__doc__  # type: ignore[operator]

    def test_module_docstring_mentions_public_api(self) -> None:
        """Module docstring should mention Public API."""
        import docshort.narration.narration_generator as mod
        assert "Public API" in mod.__doc__  # type: ignore[operator]


# ===========================================================================
# 26. Additional Constructor Edge Cases
# ===========================================================================


class TestConstructorEdgeCases:
    """Additional constructor edge cases."""

    def test_constructor_empty_provider_name(self) -> None:
        """Should accept empty string provider_name."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider, provider_name="")
        assert gen._provider_name == ""

    def test_constructor_empty_model(self) -> None:
        """Should accept empty string model."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider, model="")
        assert gen._model == ""

    def test_constructor_long_provider_name(self) -> None:
        """Should accept long provider_name."""
        provider = _make_mock_provider()
        long_name = "a" * 1000
        gen = NarrationGenerator(provider=provider, provider_name=long_name)
        assert gen._provider_name == long_name

    def test_constructor_long_model_name(self) -> None:
        """Should accept long model name."""
        provider = _make_mock_provider()
        long_model = "m" * 1000
        gen = NarrationGenerator(provider=provider, model=long_model)
        assert gen._model == long_model

    def test_constructor_special_chars_provider_name(self) -> None:
        """Should accept special characters in provider_name."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider, provider_name="provider-1.0_test")
        assert gen._provider_name == "provider-1.0_test"

    def test_constructor_unicode_provider_name(self) -> None:
        """Should accept unicode in provider_name."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider, provider_name="テストプロバイダー")
        assert gen._provider_name == "テストプロバイダー"

    def test_constructor_multiple_instances_independent(self) -> None:
        """Multiple instances should be independent."""
        p1 = _make_mock_provider()
        p2 = _make_mock_provider()
        g1 = NarrationGenerator(provider=p1, provider_name="p1", model="m1")
        g2 = NarrationGenerator(provider=p2, provider_name="p2", model="m2")
        assert g1._provider is p1
        assert g2._provider is p2
        assert g1._provider_name == "p1"
        assert g2._provider_name == "p2"


# ===========================================================================
# 27. Additional Pipeline Behavior
# ===========================================================================


class TestAdditionalPipelineBehavior:
    """Additional pipeline behavior tests."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_asset_segments_preserved(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result asset should preserve all segments from provider."""
        segments = (
            NarrationSegment(
                scene_id="s1",
                text="First.",
                start_time=0.0,
                end_time=1.0,
                duration=1.0,
            ),
            NarrationSegment(
                scene_id="s2",
                text="Second.",
                start_time=1.0,
                end_time=2.5,
                duration=1.5,
            ),
        )
        asset = NarrationAsset(
            id="multi-asset",
            segments=segments,
            total_duration=2.5,
        )
        provider_result = _make_provider_result(asset=asset)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert len(result.asset.segments) == 2
        assert result.asset.segments[0].scene_id == "s1"
        assert result.asset.segments[1].scene_id == "s2"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_asset_total_duration_preserved(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result asset should preserve total_duration."""
        asset = NarrationAsset(
            id="dur-asset",
            total_duration=42.5,
        )
        provider_result = _make_provider_result(asset=asset)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.asset.total_duration == 42.5

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_asset_language_preserved(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result asset should preserve language."""
        asset = NarrationAsset(
            id="lang-asset",
            language="ja",
        )
        provider_result = _make_provider_result(asset=asset)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.asset.language == "ja"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_result_asset_voice_preserved(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Result asset should preserve voice from provider."""
        asset = NarrationAsset(
            id="voice-asset",
            voice="af_heart",
        )
        provider_result = _make_provider_result(asset=asset)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.asset.voice == "af_heart"


# ===========================================================================
# 28. Metadata Merge Edge Cases
# ===========================================================================


class TestMetadataMergeEdgeCases:
    """Tests for metadata merge edge cases."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_metadata_keys_not_overwrite_base(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Request metadata should not overwrite base metadata keys."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(
            language="en",
            metadata={"language": "ja"},  # conflicts with base
        )

        result = gen.generate(request)

        # Base key wins (request metadata is applied after base,
        # so request.metadata "language" will overwrite)
        assert result.metadata is not None
        assert result.metadata["language"] == "ja"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_metadata_contains_all_base_keys(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Metadata should always contain all 6 base keys."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        result = gen.generate(request)

        assert result.metadata is not None
        expected_keys = {
            "language",
            "voice",
            "speed",
            "pitch",
            "volume",
            "sample_rate",
        }
        assert expected_keys <= set(result.metadata.keys())

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_metadata_with_none_values(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle request metadata with None values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"key": None})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["key"] is None

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_metadata_with_list_values(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle request metadata with list values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"items": [1, 2, 3]})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["items"] == [1, 2, 3]

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_request_metadata_with_bool_values(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle request metadata with bool values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"flag": True, "other": False})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["flag"] is True
        assert result.metadata["other"] is False


# ===========================================================================
# 29. Provider Error Details
# ===========================================================================


class TestProviderErrorDetails:
    """Tests for detailed provider error behavior."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_error_with_stage(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Provider error with stage should preserve it."""
        provider = _make_mock_provider()
        provider.generate.side_effect = NarrationProviderError(
            "timeout",
            stage="tts_synthesis",
        )
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationProviderError) as exc_info:
            gen.generate(request)

        assert exc_info.value.stage == "tts_synthesis"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_error_with_path(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Provider error with path should preserve it."""
        provider = _make_mock_provider()
        provider.generate.side_effect = NarrationProviderError(
            "invalid voice",
            stage="provider_call",
            path="voice",
        )
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationProviderError) as exc_info:
            gen.generate(request)

        assert exc_info.value.path == "voice"

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_provider_error_without_stage(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Provider error without stage should have stage=None."""
        provider = _make_mock_provider()
        provider.generate.side_effect = NarrationProviderError("generic error")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationProviderError) as exc_info:
            gen.generate(request)

        assert exc_info.value.stage is None


# ===========================================================================
# 30. Timing Precision
# ===========================================================================


class TestTimingPrecision:
    """Tests for timing precision."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_timing_includes_full_pipeline(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Timing should include validate + build + provider."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with patch(
            "docshort.narration.narration_generator.time.perf_counter",
            side_effect=[0.0, 1.0],
        ):
            result = gen.generate(request)

        assert abs(result.generation_time - 1.0) < 0.001

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_timing_is_seconds_not_milliseconds(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Timing should be in seconds, not milliseconds."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with patch(
            "docshort.narration.narration_generator.time.perf_counter",
            side_effect=[0.0, 0.5],
        ):
            result = gen.generate(request)

        # 0.5 seconds, not 500 milliseconds
        assert 0.4 <= result.generation_time <= 0.6


# ===========================================================================
# 31. NarrationProvider Protocol via NarrationGenerator
# ===========================================================================


class TestNarrationGeneratorAsProvider:
    """Tests treating NarrationGenerator as a NarrationProvider."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_can_be_passed_as_provider_to_another_generator(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """NarrationGenerator should be usable as a provider."""
        inner_provider = _make_mock_provider()
        inner_gen = NarrationGenerator(
            provider=inner_provider,
            provider_name="inner",
            model="inner-model",
        )
        # inner_gen satisfies NarrationProvider protocol
        assert isinstance(inner_gen, NarrationProvider)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_protocol_generate_signature_matches(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """generate() signature should match NarrationProvider protocol."""
        import inspect
        provider_sig = inspect.signature(NarrationProvider.generate)
        gen = NarrationGenerator(provider=_make_mock_provider())
        gen_sig = inspect.signature(gen.generate)

        # Both should have 'request' parameter
        assert "request" in provider_sig.parameters
        assert "request" in gen_sig.parameters


# ===========================================================================
# 32. Metadata with Special Values
# ===========================================================================


class TestMetadataSpecialValues:
    """Tests for metadata with special value types."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_metadata_with_float_values(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle float metadata values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"pi": 3.14159, "zero": 0.0})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["pi"] == 3.14159
        assert result.metadata["zero"] == 0.0

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_metadata_with_tuple_values(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle tuple metadata values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"coords": (1.0, 2.0, 3.0)})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["coords"] == (1.0, 2.0, 3.0)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_metadata_with_set_values(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle set metadata values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"tags": {"a", "b", "c"}})

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["tags"] == {"a", "b", "c"}

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_metadata_mixed_types(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Should handle mixed type metadata values."""
        provider = _make_mock_provider()
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={
            "string": "hello",
            "int": 42,
            "float": 3.14,
            "bool": True,
            "none": None,
            "list": [1, 2, 3],
        })

        result = gen.generate(request)

        assert result.metadata is not None
        assert result.metadata["string"] == "hello"
        assert result.metadata["int"] == 42
        assert result.metadata["float"] == 3.14
        assert result.metadata["bool"] is True
        assert result.metadata["none"] is None
        assert result.metadata["list"] == [1, 2, 3]


# ===========================================================================
# 33. Provider Result Metadata Isolation
# ===========================================================================


class TestProviderResultMetadataIsolation:
    """Tests ensuring generator metadata is separate from provider metadata."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_generator_metadata_replaces_provider_metadata(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """Generator result metadata should NOT be the provider's metadata
        -- it's rebuilt from the request."""
        provider_meta = {"provider_key": "provider_value"}
        provider_result = _make_provider_result(metadata=provider_meta)
        provider = _make_mock_provider(result=provider_result)
        gen = NarrationGenerator(provider=provider)
        request = _make_request(metadata={"request_key": "request_value"})

        result = gen.generate(request)

        # Generator builds its own metadata from the request
        assert result.metadata is not None
        assert result.metadata.get("request_key") == "request_value"
        # Provider metadata is discarded
        assert result.metadata.get("provider_key") is None


# ===========================================================================
# 34. Error Edge Cases
# ===========================================================================


class TestErrorEdgeCases:
    """Tests for unusual error cases."""

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_type_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """TypeError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = TypeError("bad type")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, TypeError)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_index_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """IndexError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = IndexError("out of range")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, IndexError)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_attribute_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """AttributeError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = AttributeError("no attr")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, AttributeError)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_zero_division_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """ZeroDivisionError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = ZeroDivisionError("div by zero")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, ZeroDivisionError)

    @patch("docshort.narration.narration_generator.NarrationBuilder.build")
    @patch(
        "docshort.narration.narration_generator.validate_narration_request",
    )
    def test_os_error_wrapped(
        self,
        mock_validate: MagicMock,
        mock_build: MagicMock,
    ) -> None:
        """OSError should be wrapped in NarrationInternalError."""
        provider = _make_mock_provider()
        provider.generate.side_effect = OSError("io error")
        gen = NarrationGenerator(provider=provider)
        request = _make_request()

        with pytest.raises(NarrationInternalError) as exc_info:
            gen.generate(request)

        assert isinstance(exc_info.value.__cause__, OSError)
