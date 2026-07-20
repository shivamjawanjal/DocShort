"""Comprehensive tests for Scene Planner — OpenAIProvider.

Tests cover:

    - Protocol compliance (LLMProvider)
    - Successful generation
    - Empty completion / no choices / empty message
    - Malformed response
    - Timeout handling
    - Authentication error
    - Rate limiting
    - Network / connection errors
    - Invalid configuration (constructor validation)
    - Deterministic behaviour (mocked)
    - Exception translation and chaining
    - No forbidden imports
    - Architecture separation of concerns
    - Public API
    - Object identity
    - Repeated calls
"""

from __future__ import annotations

import ast
import importlib
from unittest.mock import MagicMock, patch

import openai
import pytest

from docshort.planner.exceptions import (
    ScenePlannerError,
    ScenePlannerProviderError,
)
from docshort.planner.llm_provider import LLMProvider
from docshort.planner.providers.openai_provider import (
    _DEFAULT_TIMEOUT,
    OpenAIProvider,
)

# ===================================================================
# Helpers
# ===================================================================

_API_KEY: str = "sk-test-fake-key-for-testing"


def _make_provider(**overrides: object) -> OpenAIProvider:
    """Create an OpenAIProvider with optional overrides."""
    defaults: dict[str, object] = {
        "api_key": _API_KEY,
        "model": "gpt-4o",
        "timeout": 30.0,
        "temperature": 0.7,
        "max_tokens": None,
    }
    defaults.update(overrides)
    return OpenAIProvider(**defaults)  # type: ignore[arg-type]


def _mock_openai_response(text: str = "Hello world") -> MagicMock:
    """Create a mock OpenAI ChatCompletion response."""
    mock_message = MagicMock()
    mock_message.content = text

    mock_choice = MagicMock()
    mock_choice.message = mock_message

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    return mock_response


def _mock_empty_choices_response() -> MagicMock:
    """Create a mock response with empty choices list."""
    mock_response = MagicMock()
    mock_response.choices = []
    return mock_response


def _mock_none_message_response() -> MagicMock:
    """Create a mock response where message is None."""
    mock_choice = MagicMock()
    mock_choice.message = None

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    return mock_response


def _mock_none_content_response() -> MagicMock:
    """Create a mock response where message.content is None."""
    mock_message = MagicMock()
    mock_message.content = None

    mock_choice = MagicMock()
    mock_choice.message = mock_message

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    return mock_response


# ===================================================================
# Protocol compliance
# ===================================================================


class TestLLMProviderProtocol:
    """Verify LLMProvider protocol compliance."""

    def test_openai_provider_satisfies_protocol(self) -> None:
        """OpenAIProvider must satisfy the LLMProvider protocol."""
        provider = _make_provider()
        assert isinstance(provider, LLMProvider)

    def test_openai_provider_has_generate_method(self) -> None:
        """OpenAIProvider must have a generate method."""
        provider = _make_provider()
        assert hasattr(provider, "generate")
        assert callable(provider.generate)

    def test_generate_accepts_string(self) -> None:
        """generate() must accept a string argument."""
        provider = _make_provider()
        sig = __import__("inspect").signature(provider.generate)
        params = list(sig.parameters.keys())
        assert "prompt" in params


# ===================================================================
# Successful generation
# ===================================================================


class TestSuccessfulGeneration:
    """Tests for successful generation flows."""

    @patch("openai.OpenAI")
    def test_generate_returns_string(self, mock_client_cls: MagicMock) -> None:
        """generate() must return a string."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "test"
        )
        provider = _make_provider()
        result = provider.generate("Write a scene plan.")
        assert isinstance(result, str)

    @patch("openai.OpenAI")
    def test_generate_returns_response_text(self, mock_client_cls: MagicMock) -> None:
        """generate() must return the raw response text."""
        expected = "Scene 1: Opening\nDescription: A wide shot of the city."
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            expected
        )
        provider = _make_provider()
        result = provider.generate("Write a scene plan.")
        assert result == expected

    @patch("openai.OpenAI")
    def test_generate_sends_correct_payload(self, mock_client_cls: MagicMock) -> None:
        """generate() must send the correct payload to OpenAI."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )
        provider = _make_provider(model="gpt-3.5-turbo", temperature=0.5, max_tokens=100)
        provider.generate("Test prompt")

        mock_client_cls.return_value.chat.completions.create.assert_called_once()
        call_kwargs = mock_client_cls.return_value.chat.completions.create.call_args.kwargs
        assert call_kwargs["model"] == "gpt-3.5-turbo"
        assert call_kwargs["temperature"] == 0.5
        assert call_kwargs["max_tokens"] == 100
        messages = call_kwargs["messages"]
        assert len(messages) == 1
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Test prompt"

    @patch("openai.OpenAI")
    def test_generate_uses_correct_model(self, mock_client_cls: MagicMock) -> None:
        """generate() must use the configured model."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )
        provider = _make_provider(model="gpt-4-turbo")
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.chat.completions.create.call_args.kwargs
        assert call_kwargs["model"] == "gpt-4-turbo"

    @patch("openai.OpenAI")
    def test_generate_passes_temperature(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass the configured temperature."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )
        provider = _make_provider(temperature=1.2)
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.chat.completions.create.call_args.kwargs
        assert call_kwargs["temperature"] == 1.2

    @patch("openai.OpenAI")
    def test_generate_passes_max_tokens(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass max_tokens when configured."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )
        provider = _make_provider(max_tokens=500)
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.chat.completions.create.call_args.kwargs
        assert call_kwargs["max_tokens"] == 500

    @patch("openai.OpenAI")
    def test_generate_omits_max_tokens_when_none(self, mock_client_cls: MagicMock) -> None:
        """generate() must omit max_tokens when None."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )
        provider = _make_provider(max_tokens=None)
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.chat.completions.create.call_args.kwargs
        assert "max_tokens" not in call_kwargs

    @patch("openai.OpenAI")
    def test_generate_passes_timeout_to_client(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass the configured timeout to the OpenAI client."""
        _make_provider(timeout=45.0)

        mock_client_cls.assert_called_once_with(
            api_key=_API_KEY,
            timeout=45.0,
        )


# ===================================================================
# Constructor validation
# ===================================================================


class TestConstructorValidation:
    """Tests for constructor parameter validation."""

    def test_valid_constructor(self) -> None:
        """Valid constructor must not raise."""
        provider = OpenAIProvider(api_key="sk-valid-key")
        assert provider is not None

    def test_empty_api_key_raises(self) -> None:
        """Empty api_key must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="")

    def test_none_api_key_raises(self) -> None:
        """None api_key must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key=None)  # type: ignore[arg-type]

    def test_empty_model_raises(self) -> None:
        """Empty model must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", model="")

    def test_none_model_raises(self) -> None:
        """None model must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", model=None)  # type: ignore[arg-type]

    def test_zero_timeout_raises(self) -> None:
        """Zero timeout must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", timeout=0)

    def test_negative_timeout_raises(self) -> None:
        """Negative timeout must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", timeout=-1.0)

    def test_negative_temperature_raises(self) -> None:
        """Negative temperature must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", temperature=-0.1)

    def test_temperature_above_2_raises(self) -> None:
        """Temperature > 2.0 must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", temperature=2.1)

    def test_zero_temperature_valid(self) -> None:
        """Temperature of 0.0 must be accepted."""
        provider = OpenAIProvider(api_key="sk-test", temperature=0.0)
        assert provider is not None

    def test_temperature_2_valid(self) -> None:
        """Temperature of 2.0 must be accepted."""
        provider = OpenAIProvider(api_key="sk-test", temperature=2.0)
        assert provider is not None

    def test_zero_max_tokens_raises(self) -> None:
        """Zero max_tokens must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", max_tokens=0)

    def test_negative_max_tokens_raises(self) -> None:
        """Negative max_tokens must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OpenAIProvider(api_key="sk-test", max_tokens=-100)

    def test_none_max_tokens_valid(self) -> None:
        """None max_tokens must be accepted."""
        provider = OpenAIProvider(api_key="sk-test", max_tokens=None)
        assert provider is not None

    def test_positive_max_tokens_valid(self) -> None:
        """Positive max_tokens must be accepted."""
        provider = OpenAIProvider(api_key="sk-test", max_tokens=1000)
        assert provider is not None

    def test_config_error_has_stage(self) -> None:
        """Constructor errors must have stage='provider_init'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OpenAIProvider(api_key="")
        assert exc_info.value.stage == "provider_init"

    def test_config_error_has_path_api_key(self) -> None:
        """api_key errors must have path='api_key'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OpenAIProvider(api_key="")
        assert exc_info.value.path == "api_key"

    def test_config_error_has_path_model(self) -> None:
        """Model errors must have path='model'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OpenAIProvider(api_key="sk-test", model="")
        assert exc_info.value.path == "model"

    def test_config_error_has_path_timeout(self) -> None:
        """Timeout errors must have path='timeout'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OpenAIProvider(api_key="sk-test", timeout=-1.0)
        assert exc_info.value.path == "timeout"

    def test_config_error_has_path_temperature(self) -> None:
        """Temperature errors must have path='temperature'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OpenAIProvider(api_key="sk-test", temperature=3.0)
        assert exc_info.value.path == "temperature"

    def test_config_error_has_path_max_tokens(self) -> None:
        """max_tokens errors must have path='max_tokens'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OpenAIProvider(api_key="sk-test", max_tokens=-1)
        assert exc_info.value.path == "max_tokens"


# ===================================================================
# Invalid input to generate()
# ===================================================================


class TestInvalidInput:
    """Tests for invalid inputs to generate()."""

    def test_empty_prompt_raises(self) -> None:
        """Empty prompt must raise ScenePlannerProviderError."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("")

    def test_whitespace_only_prompt_raises(self) -> None:
        """Whitespace-only prompt must raise ScenePlannerProviderError."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("   \n\t  ")

    def test_none_prompt_raises(self) -> None:
        """None prompt must raise ScenePlannerProviderError."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate(None)  # type: ignore[arg-type]

    def test_int_prompt_raises(self) -> None:
        """Integer prompt must raise ScenePlannerProviderError."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate(42)  # type: ignore[arg-type]

    def test_list_prompt_raises(self) -> None:
        """List prompt must raise ScenePlannerProviderError."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate(["prompt"])  # type: ignore[arg-type]

    def test_invalid_input_error_has_stage(self) -> None:
        """Input validation errors must have stage='provider_call'."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("")
        assert exc_info.value.stage == "provider_call"

    def test_invalid_input_error_has_path(self) -> None:
        """Input validation errors must have path='prompt'."""
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("")
        assert exc_info.value.path == "prompt"


# ===================================================================
# Empty / malformed responses
# ===================================================================


class TestEmptyResponses:
    """Tests for empty or malformed response handling."""

    @patch("openai.OpenAI")
    def test_empty_choices_raises(self, mock_client_cls: MagicMock) -> None:
        """Empty choices list must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.return_value = (
            _mock_empty_choices_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_empty_choices_has_correct_stage(self, mock_client_cls: MagicMock) -> None:
        """Empty choices error must have stage='provider_call'."""
        mock_client_cls.return_value.chat.completions.create.return_value = (
            _mock_empty_choices_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.stage == "provider_call"

    @patch("openai.OpenAI")
    def test_empty_choices_has_path(self, mock_client_cls: MagicMock) -> None:
        """Empty choices error must have path='response'."""
        mock_client_cls.return_value.chat.completions.create.return_value = (
            _mock_empty_choices_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.path == "response"

    @patch("openai.OpenAI")
    def test_none_message_raises(self, mock_client_cls: MagicMock) -> None:
        """None message must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.return_value = (
            _mock_none_message_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_none_content_raises(self, mock_client_cls: MagicMock) -> None:
        """None content must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.return_value = (
            _mock_none_content_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_empty_string_content_raises(self, mock_client_cls: MagicMock) -> None:
        """Empty string content must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            ""
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")


# ===================================================================
# Timeout handling
# ===================================================================


class TestTimeoutHandling:
    """Tests for timeout error handling."""

    @patch("openai.OpenAI")
    def test_timeout_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Timeout must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.APITimeoutError(
            request=MagicMock()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_timeout_exception_chained(self, mock_client_cls: MagicMock) -> None:
        """Timeout error must preserve exception chain."""
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.APITimeoutError(
            request=MagicMock()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None

    @patch("openai.OpenAI")
    def test_timeout_has_correct_stage(self, mock_client_cls: MagicMock) -> None:
        """Timeout error must have stage='provider_call'."""
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.APITimeoutError(
            request=MagicMock()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.stage == "provider_call"

    @patch("openai.OpenAI")
    def test_timeout_message_contains_provider_name(self, mock_client_cls: MagicMock) -> None:
        """Timeout error message must mention OpenAI."""
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.APITimeoutError(
            request=MagicMock()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert "Openai" in str(exc_info.value)


# ===================================================================
# Authentication error
# ===================================================================


class TestAuthenticationError:
    """Tests for authentication error handling."""

    @patch("openai.OpenAI")
    def test_auth_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Authentication error must be translated to ScenePlannerProviderError."""
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.headers = {}
        mock_client_cls.return_value.chat.completions.create.side_effect = (
            openai.AuthenticationError(
                message="Invalid API key",
                response=mock_response,
                body={"error": {"message": "Invalid API key"}},
            )
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_auth_error_chained(self, mock_client_cls: MagicMock) -> None:
        """Authentication error must preserve exception chain."""
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.headers = {}
        mock_client_cls.return_value.chat.completions.create.side_effect = (
            openai.AuthenticationError(
                message="Invalid API key",
                response=mock_response,
                body={"error": {"message": "Invalid API key"}},
            )
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Rate limiting
# ===================================================================


class TestRateLimiting:
    """Tests for rate limit error handling."""

    @patch("openai.OpenAI")
    def test_rate_limit_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Rate limit error must be translated to ScenePlannerProviderError."""
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.RateLimitError(
            message="Rate limit exceeded",
            response=mock_response,
            body={"error": {"message": "Rate limit exceeded"}},
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_rate_limit_chained(self, mock_client_cls: MagicMock) -> None:
        """Rate limit error must preserve exception chain."""
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.RateLimitError(
            message="Rate limit exceeded",
            response=mock_response,
            body={"error": {"message": "Rate limit exceeded"}},
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Connection / network errors
# ===================================================================


class TestConnectionErrors:
    """Tests for connection and network error handling."""

    @patch("openai.OpenAI")
    def test_connection_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Connection error must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.side_effect = (
            openai.APIConnectionError(request=MagicMock())
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_connection_error_chained(self, mock_client_cls: MagicMock) -> None:
        """Connection error must preserve exception chain."""
        mock_client_cls.return_value.chat.completions.create.side_effect = (
            openai.APIConnectionError(request=MagicMock())
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Generic API errors
# ===================================================================


class TestAPIErrors:
    """Tests for generic API error handling."""

    @patch("openai.OpenAI")
    def test_api_status_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """APIStatusError must be translated to ScenePlannerProviderError."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.headers = {}
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.APIStatusError(
            message="Internal error",
            response=mock_response,
            body={"error": {"message": "Internal error"}},
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("openai.OpenAI")
    def test_generic_api_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Generic APIError must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.chat.completions.create.side_effect = openai.APIError(
            message="Something went wrong", request=MagicMock(), body=None
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")


# ===================================================================
# Exception hierarchy
# ===================================================================


class TestExceptionHierarchy:
    """Verify exception hierarchy compliance."""

    def test_provider_error_inherits_from_base(self) -> None:
        """ScenePlannerProviderError must inherit from ScenePlannerError."""
        assert issubclass(ScenePlannerProviderError, ScenePlannerError)

    def test_provider_error_inherits_from_exception(self) -> None:
        """ScenePlannerProviderError must inherit from Exception."""
        assert issubclass(ScenePlannerProviderError, Exception)

    @patch("openai.OpenAI")
    def test_catch_provider_error_as_base(self, mock_client_cls: MagicMock) -> None:
        """Provider errors must be catchable as ScenePlannerError."""
        mock_client_cls.return_value.chat.completions.create.side_effect = (
            openai.APIConnectionError(request=MagicMock())
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerError):
            provider.generate("Test")

    @patch("openai.OpenAI")
    def test_catch_provider_error_as_exception(self, mock_client_cls: MagicMock) -> None:
        """Provider errors must be catchable as Exception."""
        mock_client_cls.return_value.chat.completions.create.side_effect = (
            openai.APIConnectionError(request=MagicMock())
        )
        provider = _make_provider()
        with pytest.raises(Exception):  # noqa: B017
            provider.generate("Test")


# ===================================================================
# Deterministic behaviour
# ===================================================================


class TestDeterministicBehaviour:
    """Verify deterministic behaviour when mocked."""

    @patch("openai.OpenAI")
    def test_same_input_same_output(self, mock_client_cls: MagicMock) -> None:
        """Same prompt must produce same output when mocked."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "deterministic output"
        )
        provider = _make_provider()
        result1 = provider.generate("Same prompt")
        result2 = provider.generate("Same prompt")
        assert result1 == result2

    @patch("openai.OpenAI")
    def test_provider_has_no_global_state(self, mock_client_cls: MagicMock) -> None:
        """Providers must not share global state."""
        provider1 = _make_provider(model="model_a")
        _provider2 = _make_provider(model="model_b")

        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )

        provider1.generate("Test")
        call_kwargs = mock_client_cls.return_value.chat.completions.create.call_args.kwargs
        assert call_kwargs["model"] == "model_a"


# ===================================================================
# Public API
# ===================================================================


class TestPublicAPI:
    """Public API tests."""

    def test_class_has_generate_method(self) -> None:
        """OpenAIProvider must have a generate method."""
        assert hasattr(OpenAIProvider, "generate")

    def test_class_docstring(self) -> None:
        """OpenAIProvider must have a docstring."""
        assert OpenAIProvider.__doc__ is not None

    def test_generate_docstring(self) -> None:
        """generate() must have a docstring."""
        assert OpenAIProvider.generate.__doc__ is not None

    def test_init_docstring(self) -> None:
        """__init__() must have a docstring."""
        assert OpenAIProvider.__init__.__doc__ is not None

    def test_provider_name_constant(self) -> None:
        """Provider name constant must be defined."""
        from docshort.planner.providers.base import OPENAI_PROVIDER_NAME

        assert OPENAI_PROVIDER_NAME == "openai"


# ===================================================================
# No forbidden imports
# ===================================================================


class TestNoForbiddenImports:
    """Verify no forbidden dependencies are imported."""

    @staticmethod
    def _read_source(module_name: str) -> str:
        """Read the source file for the given module."""
        mod = importlib.import_module(module_name)
        spec = mod.__spec__
        assert spec is not None, f"No spec for {module_name}"
        source = spec.origin
        assert source is not None, f"Cannot find source for {module_name}"
        with open(source, encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def _has_import_statement(content: str, target: str) -> bool:
        """Check if content has an actual import of target."""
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

    def test_no_prompt_builder_import(self) -> None:
        """openai_provider must not import PromptBuilder."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "prompt_builder")

    def test_no_response_parser_import(self) -> None:
        """openai_provider must not import ResponseParser."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "response_parser")

    def test_no_timeline_import(self) -> None:
        """openai_provider must not import timeline modules."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "timeline_generator")
        assert not self._has_import_statement(content, "timeline_engine")

    def test_no_renderer_import(self) -> None:
        """openai_provider must not import renderer."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "renderer")

    def test_no_cache_import(self) -> None:
        """openai_provider must not import cache."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "cache")

    def test_no_cli_import(self) -> None:
        """openai_provider must not import CLI."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "cli")

    def test_no_workflow_import(self) -> None:
        """openai_provider must not import workflow."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "workflow")

    def test_no_script_generator_import(self) -> None:
        """openai_provider must not import script_generator."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "script_generator")

    def test_no_models_import(self) -> None:
        """openai_provider must not import planner models."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "models")

    def test_no_scene_plan_request_import(self) -> None:
        """openai_provider must not import ScenePlanRequest."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "ScenePlanRequest")

    def test_no_story_plan_import(self) -> None:
        """openai_provider must not import StoryPlan."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "StoryPlan")

    def test_no_httpx_import(self) -> None:
        """openai_provider must not import httpx directly."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "httpx")

    def test_no_anthropic_import(self) -> None:
        """openai_provider must not import anthropic SDK."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "anthropic")

    def test_no_google_genai_import(self) -> None:
        """openai_provider must not import google.generativeai."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        assert not self._has_import_statement(content, "google.generativeai")


# ===================================================================
# Architecture separation
# ===================================================================


class TestArchitectureSeparation:
    """Verify architectural separation of concerns."""

    def test_llm_provider_protocol_no_model_imports(self) -> None:
        """LLMProvider protocol must not import model types."""
        content = TestNoForbiddenImports._read_source("docshort.planner.llm_provider")
        assert not TestNoForbiddenImports._has_import_statement(content, "models")
        assert not TestNoForbiddenImports._has_import_statement(content, "ScenePlanRequest")
        assert not TestNoForbiddenImports._has_import_statement(content, "StoryPlan")

    def test_llm_provider_protocol_no_prompt_builder(self) -> None:
        """LLMProvider protocol must not import PromptBuilder."""
        content = TestNoForbiddenImports._read_source("docshort.planner.llm_provider")
        assert not TestNoForbiddenImports._has_import_statement(content, "prompt_builder")

    def test_llm_provider_protocol_no_response_parser(self) -> None:
        """LLMProvider protocol must not import ResponseParser."""
        content = TestNoForbiddenImports._read_source("docshort.planner.llm_provider")
        assert not TestNoForbiddenImports._has_import_statement(content, "response_parser")

    def test_provider_does_not_return_story_plan(self) -> None:
        """LLMProvider.generate() must return str, not StoryPlan."""
        sig = __import__("inspect").signature(LLMProvider.generate)
        return_annotation = sig.return_annotation
        assert return_annotation in (str, "str")

    def test_provider_does_not_accept_scene_plan_request(self) -> None:
        """LLMProvider.generate() must accept str, not ScenePlanRequest."""
        sig = __import__("inspect").signature(LLMProvider.generate)
        prompt_param = sig.parameters["prompt"]
        assert prompt_param.annotation in (str, "str")


# ===================================================================
# Object identity
# ===================================================================


class TestObjectIdentity:
    """Verify object identity and state isolation."""

    @patch("openai.OpenAI")
    def test_client_created_with_correct_api_key(self, mock_client_cls: MagicMock) -> None:
        """Client must be created with the provided API key."""
        OpenAIProvider(api_key="sk-specific-key")
        mock_client_cls.assert_called_once_with(
            api_key="sk-specific-key",
            timeout=_DEFAULT_TIMEOUT,
        )

    @patch("openai.OpenAI")
    def test_client_reused_across_calls(self, mock_client_cls: MagicMock) -> None:
        """The same client instance must be reused across calls."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "ok"
        )
        provider = _make_provider()
        provider.generate("First call")
        provider.generate("Second call")
        # Client created once
        mock_client_cls.assert_called_once()
        # create called twice
        assert mock_client_cls.return_value.chat.completions.create.call_count == 2


# ===================================================================
# Repeated calls
# ===================================================================


class TestRepeatedCalls:
    """Verify provider works correctly with repeated calls."""

    @patch("openai.OpenAI")
    def test_repeated_calls_succeed(self, mock_client_cls: MagicMock) -> None:
        """Multiple sequential calls must all succeed."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "response"
        )
        provider = _make_provider()
        for _ in range(10):
            result = provider.generate("Test")
            assert result == "response"

    @patch("openai.OpenAI")
    def test_repeated_calls_with_different_prompts(self, mock_client_cls: MagicMock) -> None:
        """Multiple calls with different prompts must all work."""
        mock_client_cls.return_value.chat.completions.create.return_value = _mock_openai_response(
            "response"
        )
        provider = _make_provider()
        prompts = ["Prompt A", "Prompt B", "Prompt C"]
        for prompt in prompts:
            result = provider.generate(prompt)
            assert isinstance(result, str)


# ===================================================================
# No marker comments
# ===================================================================


class TestNoMarkerComments:
    """Verify no TODO / FIXME / HACK marker comments in provider source."""

    @staticmethod
    def _read_source(module_name: str) -> str:
        """Read the source file for the given module."""
        mod = importlib.import_module(module_name)
        spec = mod.__spec__
        assert spec is not None, f"No spec for {module_name}"
        source = spec.origin
        assert source is not None, f"Cannot find source for {module_name}"
        with open(source, encoding="utf-8") as f:
            return f.read()

    def test_no_todo_comments(self) -> None:
        """openai_provider must contain no TODO comments."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                assert "TODO" not in stripped, f"Found TODO comment: {stripped}"

    def test_no_fixme_comments(self) -> None:
        """openai_provider must contain no FIXME comments."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                assert "FIXME" not in stripped, f"Found FIXME comment: {stripped}"

    def test_no_hack_comments(self) -> None:
        """openai_provider must contain no HACK comments."""
        content = self._read_source("docshort.planner.providers.openai_provider")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                assert "HACK" not in stripped, f"Found HACK comment: {stripped}"
