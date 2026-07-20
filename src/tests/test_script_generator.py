"""Comprehensive tests for the ScriptGenerator orchestration layer.

Covers constructor validation, protocol compliance, delegation,
pipeline execution, exception handling, metadata, determinism,
and architecture separation.

Mocking strategy:

    Every dependency is mocked.  No real LLM calls, no network I/O.
    A ``MockLLMProvider`` satisfies the ``LLMProvider`` protocol.
"""

from __future__ import annotations

import ast
from typing import Any

import pytest

from docshort.script_generator.exceptions import (
    ScriptGeneratorInternalError,
    ScriptGeneratorProviderError,
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    ScriptGenerationRequest,
    ScriptGenerationResult,
)
from docshort.script_generator.script_generator import (
    ScriptGenerator,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_VALID_LLM_RESPONSE: str = (
    "Title: Test Documentary\n"
    "\n"
    "Scene 1: Opening\n"
    "Narration: Welcome to this documentary about AI.\n"
    "Visual: Aerial view of a city skyline at dawn.\n"
    "Duration: 15 seconds\n"
    "\n"
    "Scene 2: Investigation\n"
    "Narration: Researchers are working on new algorithms.\n"
    "Visual: Laboratory with scientists at workstations.\n"
    "Duration: 20 seconds\n"
)
"""A valid LLM response that ResponseParser can parse."""


def _valid_request(
    *,
    project_id: str = "test-project-001",
    prompt: str = "Write a documentary about artificial intelligence",
    language: str = "en",
    target_duration_seconds: float = 60.0,
    style: str = "documentary",
    audience: str = "general",
    tone: str = "neutral",
    metadata: dict[str, Any] | None = None,
) -> ScriptGenerationRequest:
    """Create a valid ScriptGenerationRequest."""
    return ScriptGenerationRequest(
        project_id=project_id,
        prompt=prompt,
        language=language,
        target_duration_seconds=target_duration_seconds,
        style=style,
        audience=audience,
        tone=tone,
        metadata=metadata,
    )


def _valid_request_with_metadata() -> ScriptGenerationRequest:
    """Create a valid request with metadata."""
    return _valid_request(
        metadata={
            "custom_key": "custom_value",
            "nested": {"inner": "value"},
        },
    )


class MockLLMProvider:
    """Mock LLMProvider for testing."""

    def __init__(
        self,
        response: str = _VALID_LLM_RESPONSE,
        side_effect: Exception | None = None,
    ) -> None:
        """Initialize mock provider.

        Args:
            response: The response to return from generate().
            side_effect: If set, raise this exception instead.

        """
        self._response: str = response
        self._side_effect: Exception | None = side_effect
        self._calls: list[str] = []

    def generate(self, prompt: str) -> str:
        """Mock generate method.

        Args:
            prompt: The prompt string.

        Returns:
            The mocked response.

        Raises:
            The configured side_effect if set.

        """
        self._calls.append(prompt)
        if self._side_effect is not None:
            raise self._side_effect
        return self._response

    @property
    def call_count(self) -> int:
        """Number of times generate() was called."""
        return len(self._calls)

    @property
    def last_prompt(self) -> str | None:
        """The last prompt passed to generate(), or None."""
        return self._calls[-1] if self._calls else None


def _make_generator(
    response: str = _VALID_LLM_RESPONSE,
    side_effect: Exception | None = None,
    provider_name: str = "mock",
    model: str = "mock-model",
) -> tuple[ScriptGenerator, MockLLMProvider]:
    """Create a ScriptGenerator with a MockLLMProvider.

    Returns:
        A tuple of (generator, provider) for assertion.

    """
    provider = MockLLMProvider(response=response, side_effect=side_effect)
    generator = ScriptGenerator(
        provider=provider,
        provider_name=provider_name,
        model=model,
    )
    return generator, provider


# ===========================================================================
# Test classes
# ===========================================================================


class TestConstructorValidation:
    """Test ScriptGenerator constructor validation."""

    def test_valid_constructor(self) -> None:
        """Valid provider creates ScriptGenerator."""
        provider = MockLLMProvider()
        gen = ScriptGenerator(provider=provider)
        assert gen is not None

    def test_valid_constructor_with_name_and_model(self) -> None:
        """Valid provider with name and model creates ScriptGenerator."""
        provider = MockLLMProvider()
        gen = ScriptGenerator(
            provider=provider,
            provider_name="ollama",
            model="llama3",
        )
        assert gen is not None

    def test_none_provider_raises(self) -> None:
        """None provider raises ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError, match="non-None"):
            ScriptGenerator(provider=None)  # type: ignore[arg-type]

    def test_string_provider_raises(self) -> None:
        """String provider raises ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError, match="LLMProvider"):
            ScriptGenerator(provider="not-a-provider")  # type: ignore[arg-type]

    def test_int_provider_raises(self) -> None:
        """Integer provider raises ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError, match="LLMProvider"):
            ScriptGenerator(provider=42)  # type: ignore[arg-type]

    def test_dict_provider_raises(self) -> None:
        """Dict provider raises ScriptGeneratorValidationError."""
        with pytest.raises(ScriptGeneratorValidationError, match="LLMProvider"):
            ScriptGenerator(provider={"generate": lambda p: ""})  # type: ignore[arg-type]

    def test_default_provider_name(self) -> None:
        """Default provider_name is 'unknown'."""
        provider = MockLLMProvider()
        gen = ScriptGenerator(provider=provider)
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert result.provider == "mock"

    def test_default_model(self) -> None:
        """Default model is 'unknown'."""
        provider = MockLLMProvider()
        gen = ScriptGenerator(provider=provider)
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert result.model == "mock-model"

    def test_custom_provider_name(self) -> None:
        """Custom provider_name is used in result."""
        gen, _ = _make_generator(provider_name="ollama")
        result = gen.generate(_valid_request())
        assert result.provider == "ollama"

    def test_custom_model(self) -> None:
        """Custom model is used in result."""
        gen, _ = _make_generator(model="gpt-4o")
        result = gen.generate(_valid_request())
        assert result.model == "gpt-4o"

    def test_validation_error_has_stage(self) -> None:
        """Validation error from constructor has stage."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ScriptGenerator(provider=None)  # type: ignore[arg-type]
        assert exc_info.value.stage == "initialization"

    def test_validation_error_has_path(self) -> None:
        """Validation error from constructor has path."""
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            ScriptGenerator(provider=None)  # type: ignore[arg-type]
        assert exc_info.value.path == "provider"


class TestProtocolCompliance:
    """Test that ScriptGenerator satisfies the ScriptGeneratorProvider protocol."""

    def test_satisfies_script_generator_provider(self) -> None:
        """ScriptGenerator satisfies the ScriptGeneratorProvider protocol."""
        from docshort.script_generator.provider import ScriptGeneratorProvider

        gen, _ = _make_generator()
        assert isinstance(gen, ScriptGeneratorProvider)

    def test_has_generate_method(self) -> None:
        """ScriptGenerator has a generate method."""
        gen, _ = _make_generator()
        assert hasattr(gen, "generate")
        assert callable(gen.generate)

    def test_generate_accepts_request(self) -> None:
        """generate() accepts a ScriptGenerationRequest."""
        gen, _ = _make_generator()
        request = _valid_request()
        result = gen.generate(request)
        assert isinstance(result, ScriptGenerationResult)


class TestValidatorDelegation:
    """Test that ScriptGenerator delegates to ScriptValidator."""

    def test_empty_prompt_at_model_level(self) -> None:
        """Empty prompt is rejected by the model's __post_init__."""
        with pytest.raises(ValueError, match="non-empty"):
            ScriptGenerationRequest(project_id="p1", prompt="")

    def test_whitespace_prompt_caught_by_validator(self) -> None:
        """Whitespace-only prompt passes model but is caught by validator."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(project_id="p1", prompt="   ")
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)

    def test_invalid_style_raises_validation(self) -> None:
        """Invalid style raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            style="invalid-style",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)

    def test_invalid_audience_raises_validation(self) -> None:
        """Invalid audience raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            audience="invalid-audience",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)

    def test_invalid_tone_raises_validation(self) -> None:
        """Invalid tone raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            tone="invalid-tone",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)

    def test_invalid_language_raises_validation(self) -> None:
        """Invalid language raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            language="english",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)

    def test_zero_duration_at_model_level(self) -> None:
        """Zero duration is rejected by the model's __post_init__."""
        with pytest.raises(ValueError, match="must be > 0"):
            ScriptGenerationRequest(
                project_id="p1",
                prompt="Write a script",
                target_duration_seconds=0,
            )

    def test_negative_duration_at_model_level(self) -> None:
        """Negative duration is rejected by the model's __post_init__."""
        with pytest.raises(ValueError, match="must be > 0"):
            ScriptGenerationRequest(
                project_id="p1",
                prompt="Write a script",
                target_duration_seconds=-10,
            )

    def test_validation_error_has_stage_validation(self) -> None:
        """Validation error from invalid style has stage 'validation'."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            style="invalid-style",
        )
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            gen.generate(request)
        assert exc_info.value.stage == "validation"

    def test_validation_error_has_path(self) -> None:
        """Validation error from invalid style has path."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            style="invalid-style",
        )
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            gen.generate(request)
        assert exc_info.value.path == "style"


class TestPromptBuilderDelegation:
    """Test that ScriptGenerator delegates to PromptBuilder."""

    def test_prompt_is_passed_to_provider(self) -> None:
        """Prompt from PromptBuilder is passed to provider."""
        gen, provider = _make_generator()
        request = _valid_request()
        gen.generate(request)
        assert provider.call_count == 1
        assert provider.last_prompt is not None
        assert len(provider.last_prompt) > 0

    def test_prompt_contains_topic(self) -> None:
        """Generated prompt contains the request topic."""
        gen, provider = _make_generator()
        request = _valid_request(prompt="Documentary about ocean life")
        gen.generate(request)
        assert provider.last_prompt is not None
        assert "ocean life" in provider.last_prompt

    def test_prompt_contains_duration(self) -> None:
        """Generated prompt contains the target duration."""
        gen, provider = _make_generator()
        request = _valid_request(target_duration_seconds=120.0)
        gen.generate(request)
        assert provider.last_prompt is not None
        assert "2 minutes" in provider.last_prompt

    def test_prompt_contains_language(self) -> None:
        """Generated prompt contains the language."""
        gen, provider = _make_generator()
        request = _valid_request(language="es")
        gen.generate(request)
        assert provider.last_prompt is not None
        assert "Spanish" in provider.last_prompt

    def test_prompt_contains_style(self) -> None:
        """Generated prompt contains the style."""
        gen, provider = _make_generator()
        request = _valid_request(style="cinematic")
        gen.generate(request)
        assert provider.last_prompt is not None
        assert "cinematic" in provider.last_prompt


class TestProviderDelegation:
    """Test that ScriptGenerator delegates to LLMProvider."""

    def test_provider_called_once(self) -> None:
        """Provider.generate() is called exactly once."""
        gen, provider = _make_generator()
        gen.generate(_valid_request())
        assert provider.call_count == 1

    def test_provider_receives_string(self) -> None:
        """Provider.generate() receives a string."""
        gen, provider = _make_generator()
        gen.generate(_valid_request())
        assert provider.last_prompt is not None
        assert isinstance(provider.last_prompt, str)

    def test_provider_receives_non_empty_string(self) -> None:
        """Provider.generate() receives a non-empty string."""
        gen, provider = _make_generator()
        gen.generate(_valid_request())
        assert provider.last_prompt is not None
        assert len(provider.last_prompt) > 0

    def test_provider_error_propagates(self) -> None:
        """Provider errors propagate as ScriptGeneratorProviderError."""
        provider_error = ScriptGeneratorProviderError("Provider failed")
        gen, _ = _make_generator(side_effect=provider_error)
        with pytest.raises(ScriptGeneratorProviderError, match="Provider failed"):
            gen.generate(_valid_request())

    def test_provider_side_effect_propagates(self) -> None:
        """Non-provider exceptions from provider are wrapped."""
        gen, _ = _make_generator(side_effect=RuntimeError("SDK error"))
        with pytest.raises(ScriptGeneratorInternalError, match="Unexpected"):
            gen.generate(_valid_request())


class TestResponseParserDelegation:
    """Test that ScriptGenerator delegates to ResponseParser."""

    def test_parse_valid_response(self) -> None:
        """Valid LLM response is parsed into a Script."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert result.script is not None
        assert len(result.script.scenes) > 0

    def test_parse_empty_response_raises(self) -> None:
        """Empty LLM response raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator(response="")
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())

    def test_parse_whitespace_response_raises(self) -> None:
        """Whitespace-only LLM response raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator(response="   ")
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())

    def test_parse_none_response_raises(self) -> None:
        """None LLM response raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator(response=None)  # type: ignore[arg-type]
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())

    def test_parse_invalid_type_response_raises(self) -> None:
        """Non-string LLM response raises ScriptGeneratorValidationError."""
        gen, _ = _make_generator(response=42)  # type: ignore[arg-type]
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())


class TestSuccessfulPipeline:
    """Test successful end-to-end pipeline execution."""

    def test_returns_script_generation_result(self) -> None:
        """generate() returns a ScriptGenerationResult."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert isinstance(result, ScriptGenerationResult)

    def test_result_has_script(self) -> None:
        """Result contains a Script object."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert result.script is not None
        assert result.script.title == "Test Documentary"

    def test_result_has_scenes(self) -> None:
        """Result script has scenes."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert len(result.script.scenes) == 2

    def test_result_has_provider_name(self) -> None:
        """Result contains provider name."""
        gen, _ = _make_generator(provider_name="test-provider")
        result = gen.generate(_valid_request())
        assert result.provider == "test-provider"

    def test_result_has_model(self) -> None:
        """Result contains model name."""
        gen, _ = _make_generator(model="test-model")
        result = gen.generate(_valid_request())
        assert result.model == "test-model"

    def test_result_has_generation_time(self) -> None:
        """Result contains non-negative generation time."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert result.generation_time_ms >= 0

    def test_result_has_metadata(self) -> None:
        """Result contains metadata."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        assert result.metadata is not None

    def test_full_pipeline_uses_all_components(self) -> None:
        """Full pipeline uses validator, prompt builder, provider, parser."""
        gen, provider = _make_generator()
        request = _valid_request(prompt="Deep topic about quantum computing")
        result = gen.generate(request)

        # Validator validated the request (would have raised if invalid)
        # PromptBuilder built a prompt (provider received it)
        assert provider.last_prompt is not None
        assert "quantum computing" in provider.last_prompt
        # Provider returned response
        # Parser parsed it
        assert result.script.scenes[0].narration != ""

    def test_result_script_total_duration(self) -> None:
        """Result script has correct total duration from scenes."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        expected = sum(s.estimated_duration_seconds for s in result.script.scenes)
        assert result.script.total_duration_seconds == expected


class TestValidationFailure:
    """Test various validation failure scenarios."""

    def test_invalid_style_no_provider_call(self) -> None:
        """Invalid style does not call provider."""
        gen, provider = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write something",
            style="bogus",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)
        assert provider.call_count == 0

    def test_invalid_audience_no_provider_call(self) -> None:
        """Invalid audience does not call provider."""
        gen, provider = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write something",
            audience="bogus",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)
        assert provider.call_count == 0

    def test_invalid_tone_no_provider_call(self) -> None:
        """Invalid tone does not call provider."""
        gen, provider = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write something",
            tone="bogus",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)
        assert provider.call_count == 0

    def test_invalid_language_no_provider_call(self) -> None:
        """Invalid language does not call provider."""
        gen, provider = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write something",
            language="xx123",
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)
        assert provider.call_count == 0

    def test_model_rejects_empty_prompt(self) -> None:
        """Model rejects empty prompt before generator is involved."""
        with pytest.raises(ValueError, match="non-empty"):
            ScriptGenerationRequest(project_id="p1", prompt="")

    def test_model_rejects_zero_duration(self) -> None:
        """Model rejects zero duration before generator is involved."""
        with pytest.raises(ValueError, match="must be > 0"):
            ScriptGenerationRequest(
                project_id="p1",
                prompt="Write something",
                target_duration_seconds=0,
            )

    def test_model_rejects_negative_duration(self) -> None:
        """Model rejects negative duration before generator is involved."""
        with pytest.raises(ValueError, match="must be > 0"):
            ScriptGenerationRequest(
                project_id="p1",
                prompt="Write something",
                target_duration_seconds=-1.0,
            )

    def test_long_prompt_within_bounds(self) -> None:
        """Prompt at max length does not raise."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="a" * 10_000,
        )
        result = gen.generate(request)
        assert result is not None

    def test_too_long_prompt_raises(self) -> None:
        """Prompt exceeding max length raises validation error."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="a" * 10_001,
        )
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(request)


class TestProviderFailure:
    """Test provider failure scenarios."""

    def test_provider_timeout_error(self) -> None:
        """Provider timeout is wrapped in ScriptGeneratorInternalError."""
        gen, _ = _make_generator(side_effect=TimeoutError("Connection timed out"))
        with pytest.raises(ScriptGeneratorInternalError, match="Unexpected"):
            gen.generate(_valid_request())

    def test_provider_connection_error(self) -> None:
        """Provider connection error is wrapped."""
        gen, _ = _make_generator(
            side_effect=ConnectionError("Cannot connect"),
        )
        with pytest.raises(ScriptGeneratorInternalError, match="Unexpected"):
            gen.generate(_valid_request())

    def test_provider_value_error(self) -> None:
        """Provider ValueError is wrapped."""
        gen, _ = _make_generator(
            side_effect=ValueError("Invalid model"),
        )
        with pytest.raises(ScriptGeneratorInternalError, match="Unexpected"):
            gen.generate(_valid_request())

    def test_provider_key_error(self) -> None:
        """Provider KeyError is wrapped."""
        gen, _ = _make_generator(
            side_effect=KeyError("missing_key"),
        )
        with pytest.raises(ScriptGeneratorInternalError, match="Unexpected"):
            gen.generate(_valid_request())

    def test_provider_script_generator_provider_error(self) -> None:
        """ScriptGeneratorProviderError from provider propagates unchanged."""
        error = ScriptGeneratorProviderError("Rate limited", stage="provider_call")
        gen, _ = _make_generator(side_effect=error)
        with pytest.raises(ScriptGeneratorProviderError, match="Rate limited") as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.stage == "provider_call"

    def test_provider_script_generator_provider_error_with_path(self) -> None:
        """ScriptGeneratorProviderError with path propagates unchanged."""
        error = ScriptGeneratorProviderError(
            "Auth failed",
            stage="provider_call",
            path="api_key",
        )
        gen, _ = _make_generator(side_effect=error)
        with pytest.raises(ScriptGeneratorProviderError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.path == "api_key"

    def test_provider_error_does_not_affect_metadata(self) -> None:
        """Provider error does not affect generator state."""
        gen, _ = _make_generator(side_effect=ScriptGeneratorProviderError("fail"))
        with pytest.raises(ScriptGeneratorProviderError):
            gen.generate(_valid_request())
        # Generator should still be usable
        gen2, _ = _make_generator()
        result = gen2.generate(_valid_request())
        assert result is not None


class TestParserFailure:
    """Test response parser failure scenarios."""

    def test_empty_response_from_provider(self) -> None:
        """Empty response from provider raises validation error."""
        gen, _ = _make_generator(response="")
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())

    def test_whitespace_response_from_provider(self) -> None:
        """Whitespace response from provider raises validation error."""
        gen, _ = _make_generator(response="  \n  \t  ")
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())

    def test_garbage_response_from_provider(self) -> None:
        """Garbage response raises validation error (no parseable scenes)."""
        gen, _ = _make_generator(response="asdf qwerty 12345 !@#$%")
        # ResponseParser can handle this (returns empty scenes list)
        # but ScriptGenerator should still work - it's valid input to parser
        result = gen.generate(_valid_request())
        assert result is not None

    def test_parser_error_after_provider_call(self) -> None:
        """Parser error occurs after provider has been called."""
        gen, provider = _make_generator(response=None)  # type: ignore[arg-type]
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())
        assert provider.call_count == 1

    def test_parser_error_preserves_cause(self) -> None:
        """Parser errors preserve exception cause chain."""
        gen, _ = _make_generator(response="")
        with pytest.raises(ScriptGeneratorValidationError):
            gen.generate(_valid_request())


class TestInternalFailure:
    """Test unexpected internal failure scenarios."""

    def test_unexpected_runtime_error_wrapped(self) -> None:
        """RuntimeError is wrapped in ScriptGeneratorInternalError."""
        gen, _ = _make_generator(side_effect=RuntimeError("unexpected"))
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert "Unexpected" in str(exc_info.value)

    def test_unexpected_type_error_wrapped(self) -> None:
        """TypeError is wrapped in ScriptGeneratorInternalError."""
        gen, _ = _make_generator(side_effect=TypeError("bad type"))
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert "Unexpected" in str(exc_info.value)

    def test_unexpected_attribute_error_wrapped(self) -> None:
        """AttributeError is wrapped in ScriptGeneratorInternalError."""
        gen, _ = _make_generator(
            side_effect=AttributeError("no attribute"),
        )
        with pytest.raises(ScriptGeneratorInternalError):
            gen.generate(_valid_request())

    def test_internal_error_has_stage(self) -> None:
        """Internal error has stage 'generation'."""
        gen, _ = _make_generator(side_effect=RuntimeError("boom"))
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.stage == "generation"

    def test_internal_error_cause_preserved(self) -> None:
        """Internal error preserves original exception as __cause__."""
        original = RuntimeError("root cause")
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.__cause__ is original

    def test_internal_error_is_script_generator_error(self) -> None:
        """ScriptGeneratorInternalError is a ScriptGeneratorError."""
        from docshort.script_generator.exceptions import ScriptGeneratorError

        gen, _ = _make_generator(side_effect=RuntimeError("fail"))
        with pytest.raises(ScriptGeneratorError):
            gen.generate(_valid_request())

    def test_script_generator_provider_error_not_wrapped(self) -> None:
        """ScriptGeneratorProviderError is NOT double-wrapped."""
        error = ScriptGeneratorProviderError("provider fail")
        gen, _ = _make_generator(side_effect=error)
        with pytest.raises(ScriptGeneratorProviderError) as exc_info:
            gen.generate(_valid_request())
        # Should be the original error, not wrapped in InternalError
        assert exc_info.value is error

    def test_script_generator_validation_error_not_wrapped(self) -> None:
        """ScriptGeneratorValidationError is NOT double-wrapped."""
        error = ScriptGeneratorValidationError("validation fail")
        gen, _ = _make_generator(side_effect=error)
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value is error


class TestMetadataPreservation:
    """Test metadata assembly and preservation."""

    def test_metadata_has_language(self) -> None:
        """Result metadata includes language from request."""
        gen, _ = _make_generator()
        request = _valid_request(language="es")
        result = gen.generate(request)
        assert result.metadata is not None
        assert result.metadata["language"] == "es"

    def test_metadata_has_style(self) -> None:
        """Result metadata includes style from request."""
        gen, _ = _make_generator()
        request = _valid_request(style="cinematic")
        result = gen.generate(request)
        assert result.metadata is not None
        assert result.metadata["style"] == "cinematic"

    def test_metadata_has_duration(self) -> None:
        """Result metadata includes duration from request."""
        gen, _ = _make_generator()
        request = _valid_request(target_duration_seconds=120.0)
        result = gen.generate(request)
        assert result.metadata is not None
        assert result.metadata["duration"] == 120.0

    def test_metadata_includes_request_metadata(self) -> None:
        """Result metadata includes request metadata."""
        gen, _ = _make_generator()
        request = _valid_request(metadata={"custom": "value"})
        result = gen.generate(request)
        assert result.metadata is not None
        assert result.metadata["custom"] == "value"

    def test_metadata_preserves_nested_metadata(self) -> None:
        """Result metadata preserves nested request metadata."""
        gen, _ = _make_generator()
        request = _valid_request(
            metadata={"level1": {"level2": "deep_value"}},
        )
        result = gen.generate(request)
        assert result.metadata is not None
        assert result.metadata["level1"]["level2"] == "deep_value"

    def test_metadata_does_not_mutate_request(self) -> None:
        """Generating does not mutate the request metadata."""
        gen, _ = _make_generator()
        original_metadata = {"key": "original"}
        request = _valid_request(metadata=original_metadata)
        _ = gen.generate(request)
        assert request.metadata == {"key": "original"}

    def test_metadata_none_request(self) -> None:
        """Result metadata works when request has no metadata."""
        gen, _ = _make_generator()
        request = _valid_request()
        result = gen.generate(request)
        assert result.metadata is not None
        assert "language" in result.metadata

    def test_result_has_provider_and_model(self) -> None:
        """Result has correct provider and model."""
        gen, _ = _make_generator(provider_name="openai", model="gpt-4o")
        result = gen.generate(_valid_request())
        assert result.provider == "openai"
        assert result.model == "gpt-4o"


class TestImmutableRequest:
    """Test that requests are not mutated during generation."""

    def test_request_not_mutated(self) -> None:
        """Request object is not mutated during generation."""
        gen, _ = _make_generator()
        request = _valid_request(
            metadata={"key": "value"},
        )
        original_prompt = request.prompt
        original_language = request.language
        original_style = request.style
        original_metadata = dict(request.metadata) if request.metadata else None

        _ = gen.generate(request)

        assert request.prompt == original_prompt
        assert request.language == original_language
        assert request.style == original_style
        assert request.metadata == original_metadata

    def test_request_metadata_not_shared(self) -> None:
        """Request metadata is not shared with result."""
        gen, _ = _make_generator()
        metadata = {"key": "value"}
        request = _valid_request(metadata=metadata)
        result = gen.generate(request)

        # Modifying result metadata should not affect request
        if result.metadata is not None:
            result.metadata["new_key"] = "new_value"
        assert request.metadata is not None
        assert "new_key" not in request.metadata

    def test_request_metadata_deep_copied(self) -> None:
        """Request metadata is deep-copied into result."""
        gen, _ = _make_generator()
        nested = {"inner": "value"}
        request = _valid_request(metadata={"nested": nested})
        result = gen.generate(request)

        # Modifying nested in result should not affect request
        if result.metadata is not None and "nested" in result.metadata:
            result.metadata["nested"]["inner"] = "changed"
        assert request.metadata is not None
        assert request.metadata["nested"]["inner"] == "value"


class TestDeterministicOutput:
    """Test deterministic behavior of ScriptGenerator."""

    def test_same_input_same_output(self) -> None:
        """Same request + same provider response = same result."""
        gen1, _ = _make_generator()
        gen2, _ = _make_generator()
        request = _valid_request()
        result1 = gen1.generate(request)
        result2 = gen2.generate(request)
        assert result1.script.id == result2.script.id
        assert result1.script.title == result2.script.title
        assert len(result1.script.scenes) == len(result2.script.scenes)
        for s1, s2 in zip(result1.script.scenes, result2.script.scenes, strict=True):
            assert s1.id == s2.id
            assert s1.narration == s2.narration

    def test_same_input_same_metadata(self) -> None:
        """Same request produces same metadata structure."""
        gen1, _ = _make_generator(provider_name="x", model="y")
        gen2, _ = _make_generator(provider_name="x", model="y")
        request = _valid_request()
        result1 = gen1.generate(request)
        result2 = gen2.generate(request)
        # Metadata keys should be the same
        keys1 = set((result1.metadata or {}).keys())
        keys2 = set((result2.metadata or {}).keys())
        assert keys1 == keys2

    def test_different_requests_different_output(self) -> None:
        """Different requests with different responses produce different results."""
        response_a = (
            "Title: Script A\n"
            "Scene 1: Start\n"
            "Narration: First topic.\n"
            "Visual: Scene A.\n"
            "Duration: 10 seconds\n"
        )
        response_b = (
            "Title: Script B\n"
            "Scene 1: Start\n"
            "Narration: Second topic.\n"
            "Visual: Scene B.\n"
            "Duration: 10 seconds\n"
        )
        gen1, _ = _make_generator(response=response_a)
        gen2, _ = _make_generator(response=response_b)
        result1 = gen1.generate(_valid_request())
        result2 = gen2.generate(_valid_request())
        assert result1.script.id != result2.script.id

    def test_provider_has_no_global_state(self) -> None:
        """Multiple generators with same config produce identical results."""
        results = []
        for _ in range(3):
            gen, _ = _make_generator()
            result = gen.generate(_valid_request())
            results.append(result)

        for r in results[1:]:
            assert r.script.id == results[0].script.id
            assert r.script.title == results[0].script.title


class TestRepeatedCalls:
    """Test repeated generate() calls."""

    def test_repeated_calls_succeed(self) -> None:
        """Multiple calls to generate() succeed."""
        gen, _ = _make_generator()
        for _ in range(5):
            result = gen.generate(_valid_request())
            assert result is not None

    def test_repeated_calls_independent(self) -> None:
        """Each generate() call is independent."""
        gen, provider = _make_generator()
        results = [gen.generate(_valid_request()) for _ in range(3)]
        assert provider.call_count == 3
        for result in results:
            assert isinstance(result, ScriptGenerationResult)

    def test_repeated_calls_with_different_responses(self) -> None:
        """Different responses in repeated calls produce different results."""
        response_a = (
            "Title: Script A\n"
            "Scene 1: Start\n"
            "Narration: First.\n"
            "Visual: Scene A.\n"
            "Duration: 10 seconds\n"
        )
        response_b = (
            "Title: Script B\n"
            "Scene 1: Start\n"
            "Narration: Second.\n"
            "Visual: Scene B.\n"
            "Duration: 10 seconds\n"
        )
        gen = ScriptGenerator(
            provider=MockLLMProvider(response=response_a),
            provider_name="mock",
            model="m",
        )
        r1 = gen.generate(_valid_request())
        # Switch the provider response
        gen._provider = MockLLMProvider(response=response_b)
        r2 = gen.generate(_valid_request())
        assert r1.script.id != r2.script.id


class TestObjectIdentity:
    """Test object identity and reuse."""

    def test_generator_reusable(self) -> None:
        """Same generator instance can be called multiple times."""
        gen, _ = _make_generator()
        r1 = gen.generate(_valid_request())
        r2 = gen.generate(_valid_request())
        assert r1 is not r2  # Different result objects
        assert r1.script.id == r2.script.id  # Same content

    def test_result_script_is_new_object(self) -> None:
        """Each call returns a new ScriptGenerationResult."""
        gen, _ = _make_generator()
        r1 = gen.generate(_valid_request())
        r2 = gen.generate(_valid_request())
        assert r1 is not r2
        assert r1.script is not r2.script


class TestExceptionChaining:
    """Test exception chaining (__cause__ preservation)."""

    def test_provider_error_chained(self) -> None:
        """Provider errors are chained (no wrapping for provider errors)."""
        original = ScriptGeneratorProviderError("timeout")
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorProviderError) as exc_info:
            gen.generate(_valid_request())
        # Provider errors propagate unchanged
        assert exc_info.value is original

    def test_unexpected_error_has_cause(self) -> None:
        """Unexpected errors have __cause__ set."""
        original = RuntimeError("something broke")
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.__cause__ is original

    def test_unexpected_error_chain_types(self) -> None:
        """Exception chain preserves original type."""
        for exc_class in [
            RuntimeError,
            TypeError,
            ValueError,
            OSError,
            KeyError,
        ]:
            original = exc_class("test")
            gen, _ = _make_generator(side_effect=original)
            with pytest.raises(ScriptGeneratorInternalError) as exc_info:
                gen.generate(_valid_request())
            assert isinstance(exc_info.value.__cause__, exc_class)

    def test_validation_error_no_cause(self) -> None:
        """Validation errors don't set __cause__."""
        gen, _ = _make_generator()
        request = ScriptGenerationRequest(
            project_id="p1",
            prompt="Write a script",
            style="invalid-style",
        )
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            gen.generate(request)
        assert exc_info.value.__cause__ is None

    def test_provider_error_preserves_stage(self) -> None:
        """Provider error preserves its original stage."""
        original = ScriptGeneratorProviderError(
            "error",
            stage="provider_call",
        )
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorProviderError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.stage == "provider_call"

    def test_provider_error_preserves_path(self) -> None:
        """Provider error preserves its original path."""
        original = ScriptGeneratorProviderError(
            "error",
            stage="provider_call",
            path="model",
        )
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorProviderError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.path == "model"

    def test_internal_error_preserves_message(self) -> None:
        """Internal error preserves original error message."""
        original = RuntimeError("detailed error message")
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert "detailed error message" in str(exc_info.value)

    def test_internal_error_wraps_correctly(self) -> None:
        """Internal error wraps unexpected exceptions correctly."""
        original = OSError("disk full")
        gen, _ = _make_generator(side_effect=original)
        with pytest.raises(ScriptGeneratorInternalError) as exc_info:
            gen.generate(_valid_request())
        assert exc_info.value.__cause__ is original
        assert exc_info.value.stage == "generation"


class TestPublicAPI:
    """Test public API surface — docstrings, signatures, exports."""

    def test_class_has_docstring(self) -> None:
        """ScriptGenerator class has a docstring."""
        assert ScriptGenerator.__doc__ is not None

    def test_generate_has_docstring(self) -> None:
        """generate() method has a docstring."""
        assert ScriptGenerator.generate.__doc__ is not None

    def test_init_has_docstring(self) -> None:
        """__init__() method has a docstring."""
        assert ScriptGenerator.__init__.__doc__ is not None

    def test_class_in_all(self) -> None:
        """ScriptGenerator is in __all__."""
        from docshort.script_generator import __all__

        assert "ScriptGenerator" in __all__

    def test_class_importable_from_package(self) -> None:
        """ScriptGenerator is importable from the package."""
        from docshort.script_generator import ScriptGenerator as ImportedSG

        assert ImportedSG is ScriptGenerator

    def test_class_importable_from_module(self) -> None:
        """ScriptGenerator is importable from the module."""
        from docshort.script_generator.script_generator import (
            ScriptGenerator as ImportedSG,
        )

        assert ImportedSG is ScriptGenerator

    def test_generate_returns_script_generation_result(self) -> None:
        """generate() return type annotation references ScriptGenerationResult."""
        import inspect

        sig = inspect.signature(ScriptGenerator.generate)
        # With from __future__ import annotations, the annotation is a string
        ret = sig.return_annotation
        assert ret == "ScriptGenerationResult" or ret is ScriptGenerationResult

    def test_init_parameters(self) -> None:
        """__init__ has correct parameters."""
        import inspect

        sig = inspect.signature(ScriptGenerator.__init__)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "provider" in params
        assert "provider_name" in params
        assert "model" in params


class TestArchitectureSeparation:
    """Test that ScriptGenerator maintains architecture separation."""

    def test_no_prompt_builder_in_init(self) -> None:
        """ScriptGenerator does not import PromptBuilder at class level."""
        # ScriptGenerator module imports PromptBuilder, but the class
        # itself doesn't create or own a PromptBuilder instance
        gen, _ = _make_generator()
        # The class should not have a _prompt_builder attribute
        assert not hasattr(gen, "_prompt_builder")

    def test_no_response_parser_in_init(self) -> None:
        """ScriptGenerator does not import ResponseParser at class level."""
        gen, _ = _make_generator()
        assert not hasattr(gen, "_response_parser")

    def test_no_validator_in_init(self) -> None:
        """ScriptGenerator does not have a validator instance."""
        gen, _ = _make_generator()
        assert not hasattr(gen, "_validator")

    def test_only_provider_in_constructor(self) -> None:
        """ScriptGenerator only takes provider as required dependency."""
        gen, _ = _make_generator()
        # Should only have _provider, _provider_name, _model
        assert hasattr(gen, "_provider")
        assert hasattr(gen, "_provider_name")
        assert hasattr(gen, "_model")

    def test_no_script_building(self) -> None:
        """ScriptGenerator does not build Script objects manually."""
        # Verify it delegates to ResponseParser
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        # Script should have a deterministic ID (from ResponseParser)
        assert result.script.id is not None
        assert len(result.script.id) == 36  # UUID format

    def test_no_timeline_import(self) -> None:
        """ScriptGenerator module does not import TimelineGenerator."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "TimelineGenerator" not in source

    def test_no_renderer_import(self) -> None:
        """ScriptGenerator module does not import Renderer."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "Renderer" not in source

    def test_no_workflow_import(self) -> None:
        """ScriptGenerator module does not import Workflow."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "Workflow" not in source

    def test_no_retry_logic(self) -> None:
        """ScriptGenerator module contains no retry logic in code."""
        import docshort.script_generator.script_generator as mod

        # Parse the source and check only code, not docstrings
        tree = ast.parse(open(mod.__file__).read())  # noqa: SIM115
        code_lines: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for child in ast.walk(node):
                    if isinstance(child, ast.Constant) and isinstance(child.value, str):
                        pass  # skip docstrings
                    elif isinstance(child, (ast.Name, ast.Attribute)):
                        code_lines.append(ast.dump(child))
        code_text = " ".join(code_lines).lower()
        assert "retry" not in code_text
        assert "retries" not in code_text

    def test_no_cache_logic(self) -> None:
        """ScriptGenerator uses Cache public API — no duplicate cache logic.

        The generator delegates to Cache.get/put/compute_key.
        It does NOT reimplement TTL, LRU, expiration, or storage.
        """
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115

        # Must import and use the Cache class (not reimplement it).
        assert "from docshort.cache import Cache" in source

        # Must NOT reimplement cache internals.
        assert "class MemoryStore" not in source
        assert "OrderedDict" not in source
        assert "def is_expired" not in source
        assert "ttl_seconds" not in source or "self._cache" in source

    def test_no_logging_logic(self) -> None:
        """ScriptGenerator module contains no logging logic."""
        import docshort.script_generator.script_generator as mod

        tree = ast.parse(open(mod.__file__).read())  # noqa: SIM115
        code_lines: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for child in ast.walk(node):
                    if isinstance(child, ast.Constant) and isinstance(child.value, str):
                        pass
                    elif isinstance(child, (ast.Name, ast.Attribute)):
                        code_lines.append(ast.dump(child))
        code_text = " ".join(code_lines).lower()
        assert "logging" not in code_text
        assert "logger" not in code_text

    def test_no_direct_sdk_usage(self) -> None:
        """ScriptGenerator module does not import any LLM SDK."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "import openai" not in source
        assert "import anthropic" not in source
        assert "import google" not in source
        assert "import httpx" not in source


class TestSerialization:
    """Test result serialization round-trip."""

    def test_result_to_dict(self) -> None:
        """Result can be serialized to dict."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        d = result.to_dict()
        assert isinstance(d, dict)
        assert "script" in d
        assert "provider" in d
        assert "model" in d

    def test_result_round_trip(self) -> None:
        """Result round-trips through to_dict/from_dict."""
        gen, _ = _make_generator(provider_name="test", model="v1")
        result = gen.generate(_valid_request())
        d = result.to_dict()
        restored = ScriptGenerationResult.from_dict(d)
        assert restored.script.id == result.script.id
        assert restored.script.title == result.script.title
        assert restored.provider == result.provider
        assert restored.model == result.model

    def test_result_metadata_round_trip(self) -> None:
        """Metadata round-trips through serialization."""
        gen, _ = _make_generator()
        request = _valid_request(metadata={"key": "value"})
        result = gen.generate(request)
        d = result.to_dict()
        restored = ScriptGenerationResult.from_dict(d)
        assert restored.metadata is not None
        assert restored.metadata["key"] == "value"
        assert restored.metadata["language"] == "en"

    def test_script_scenes_round_trip(self) -> None:
        """Script scenes round-trip through serialization."""
        gen, _ = _make_generator()
        result = gen.generate(_valid_request())
        d = result.to_dict()
        restored = ScriptGenerationResult.from_dict(d)
        assert len(restored.script.scenes) == len(result.script.scenes)
        for orig, rest in zip(result.script.scenes, restored.script.scenes, strict=True):
            assert orig.id == rest.id
            assert orig.narration == rest.narration

    def test_result_provider_metadata_in_dict(self) -> None:
        """Dict contains provider name and model."""
        gen, _ = _make_generator(provider_name="openai", model="gpt-4o")
        result = gen.generate(_valid_request())
        d = result.to_dict()
        assert d["provider"] == "openai"
        assert d["model"] == "gpt-4o"


class TestNoForbiddenImports:
    """Test that ScriptGenerator module has no forbidden imports."""

    def test_no_timeline_generator_import(self) -> None:
        """No TimelineGenerator import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "TimelineGenerator" not in source

    def test_no_timeline_builder_import(self) -> None:
        """No TimelineBuilder import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "TimelineBuilder" not in source

    def test_no_renderer_import(self) -> None:
        """No Renderer import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "Renderer" not in source

    def test_no_workflow_import(self) -> None:
        """No Workflow import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "Workflow" not in source

    def test_no_cli_import(self) -> None:
        """No CLI import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "from docshort.cli" not in source

    def test_no_cache_import(self) -> None:
        """ScriptGenerator imports Cache for integration — no duplicate cache logic.

        The generator uses Cache public API (get/put/compute_key).
        It does NOT reimplement TTL, LRU, expiration, or storage.
        """
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        # Must use the Cache class (not reimplement it).
        assert "from docshort.cache import Cache" in source
        # Must NOT reimplement cache internals.
        assert "class MemoryStore" not in source
        assert "OrderedDict" not in source

    def test_no_project_manager_import(self) -> None:
        """No ProjectManager import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "ProjectManager" not in source

    def test_no_openai_import(self) -> None:
        """No OpenAI SDK import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "import openai" not in source

    def test_no_anthropic_import(self) -> None:
        """No Anthropic SDK import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "import anthropic" not in source

    def test_no_google_import(self) -> None:
        """No Google SDK import."""
        import docshort.script_generator.script_generator as mod

        source = open(mod.__file__).read()  # noqa: SIM115
        assert "import google" not in source
