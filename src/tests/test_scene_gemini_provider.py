"""Comprehensive tests for Scene Planner GeminiProvider.

Tests cover:

    - Protocol compliance (LLMProvider)
    - Successful generation
    - Empty responses / no candidates / None text
    - Timeout handling
    - Authentication failure
    - Permission denied
    - Quota exceeded
    - Server errors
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

import pytest
from google.genai import errors as gemini_errors

from docshort.planner.exceptions import (
    ScenePlannerError,
    ScenePlannerProviderError,
)
from docshort.planner.llm_provider import LLMProvider
from docshort.planner.providers.gemini_provider import (
    GeminiProvider,
)

# ===================================================================
# Helpers
# ===================================================================

_API_KEY: str = "AIzaSyFakeKeyForTesting123456789"


def _make_provider(**overrides: object) -> GeminiProvider:
    """Create a GeminiProvider with optional overrides."""
    defaults: dict[str, object] = {
        "api_key": _API_KEY,
        "model": "gemini-2.5-pro",
        "timeout": 30.0,
        "temperature": 0.7,
        "max_output_tokens": None,
    }
    defaults.update(overrides)
    return GeminiProvider(**defaults)  # type: ignore[arg-type]


def _mock_gemini_response(text: str = "Hello world") -> MagicMock:
    """Create a mock Gemini GenerateContentResponse."""
    mock_candidate = MagicMock()
    mock_candidate.content = MagicMock()

    mock_response = MagicMock()
    mock_response.candidates = [mock_candidate]
    mock_response.text = text
    return mock_response


def _mock_empty_candidates_response() -> MagicMock:
    """Create a mock response with empty candidates list."""
    mock_response = MagicMock()
    mock_response.candidates = []
    mock_response.text = ""
    return mock_response


def _mock_none_text_response() -> MagicMock:
    """Create a mock response where text is None."""
    mock_candidate = MagicMock()
    mock_response = MagicMock()
    mock_response.candidates = [mock_candidate]
    mock_response.text = None
    return mock_response


def _mock_empty_text_response() -> MagicMock:
    """Create a mock response where text is empty string."""
    mock_candidate = MagicMock()
    mock_response = MagicMock()
    mock_response.candidates = [mock_candidate]
    mock_response.text = ""
    return mock_response


def _make_client_error(
    code: int,
    message: str,
    status: str = "ERROR",
) -> gemini_errors.ClientError:
    """Create a mock Gemini ClientError."""
    response_json = {
        "error": {
            "code": code,
            "message": message,
            "status": status,
        }
    }
    return gemini_errors.ClientError(
        code=code,
        response_json=response_json,
    )


def _make_server_error(
    code: int,
    message: str,
    status: str = "ERROR",
) -> gemini_errors.ServerError:
    """Create a mock Gemini ServerError."""
    response_json = {
        "error": {
            "code": code,
            "message": message,
            "status": status,
        }
    }
    return gemini_errors.ServerError(
        code=code,
        response_json=response_json,
    )


# ===================================================================
# Protocol compliance
# ===================================================================


class TestLLMProviderProtocol:
    """Verify LLMProvider protocol compliance."""

    def test_gemini_provider_satisfies_protocol(self) -> None:
        """GeminiProvider must satisfy the LLMProvider protocol."""
        provider = _make_provider()
        assert isinstance(provider, LLMProvider)

    def test_gemini_provider_has_generate_method(self) -> None:
        """GeminiProvider must have a generate method."""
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

    @patch("google.genai.Client")
    def test_generate_returns_string(self, mock_client_cls: MagicMock) -> None:
        """generate() must return a string."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "test"
        )
        provider = _make_provider()
        result = provider.generate("Write a scene plan.")
        assert isinstance(result, str)

    @patch("google.genai.Client")
    def test_generate_returns_response_text(self, mock_client_cls: MagicMock) -> None:
        """generate() must return the raw response text."""
        expected = "Scene 1: Opening\nNarration: Welcome."
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            expected
        )
        provider = _make_provider()
        result = provider.generate("Write a scene plan.")
        assert result == expected

    @patch("google.genai.Client")
    def test_generate_sends_correct_payload(self, mock_client_cls: MagicMock) -> None:
        """generate() must send the correct payload to Gemini."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )
        provider = _make_provider(model="gemini-2.0-flash", temperature=0.5, max_output_tokens=100)
        provider.generate("Test prompt")

        mock_client_cls.return_value.models.generate_content.assert_called_once()
        call_kwargs = mock_client_cls.return_value.models.generate_content.call_args.kwargs
        assert call_kwargs["model"] == "gemini-2.0-flash"
        assert call_kwargs["contents"] == "Test prompt"
        config = call_kwargs["config"]
        assert config.temperature == 0.5
        assert config.max_output_tokens == 100

    @patch("google.genai.Client")
    def test_generate_uses_correct_model(self, mock_client_cls: MagicMock) -> None:
        """generate() must use the configured model."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )
        provider = _make_provider(model="gemini-2.0-flash")
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.models.generate_content.call_args.kwargs
        assert call_kwargs["model"] == "gemini-2.0-flash"

    @patch("google.genai.Client")
    def test_generate_passes_temperature(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass the configured temperature."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )
        provider = _make_provider(temperature=1.2)
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.models.generate_content.call_args.kwargs
        config = call_kwargs["config"]
        assert config.temperature == 1.2

    @patch("google.genai.Client")
    def test_generate_passes_max_output_tokens(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass max_output_tokens when configured."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )
        provider = _make_provider(max_output_tokens=500)
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.models.generate_content.call_args.kwargs
        config = call_kwargs["config"]
        assert config.max_output_tokens == 500

    @patch("google.genai.Client")
    def test_generate_passes_none_max_output_tokens(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass None max_output_tokens when not configured."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )
        provider = _make_provider(max_output_tokens=None)
        provider.generate("Test")

        call_kwargs = mock_client_cls.return_value.models.generate_content.call_args.kwargs
        config = call_kwargs["config"]
        assert config.max_output_tokens is None

    @patch("google.genai.Client")
    def test_generate_passes_timeout_to_client(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass the configured timeout to the Gemini client."""
        _make_provider(timeout=45.0)

        mock_client_cls.assert_called_once()
        call_kwargs = mock_client_cls.call_args.kwargs
        http_options = call_kwargs["http_options"]
        assert http_options.timeout == 45000


# ===================================================================
# Constructor validation
# ===================================================================


class TestConstructorValidation:
    """Tests for constructor parameter validation."""

    def test_valid_constructor(self) -> None:
        """Valid constructor must not raise."""
        provider = GeminiProvider(api_key="AIza-valid-key")
        assert provider is not None

    def test_empty_api_key_raises(self) -> None:
        """Empty api_key must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="")

    def test_none_api_key_raises(self) -> None:
        """None api_key must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key=None)  # type: ignore[arg-type]

    def test_empty_model_raises(self) -> None:
        """Empty model must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", model="")

    def test_none_model_raises(self) -> None:
        """None model must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", model=None)  # type: ignore[arg-type]

    def test_zero_timeout_raises(self) -> None:
        """Zero timeout must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", timeout=0)

    def test_negative_timeout_raises(self) -> None:
        """Negative timeout must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", timeout=-1.0)

    def test_negative_temperature_raises(self) -> None:
        """Negative temperature must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", temperature=-0.1)

    def test_temperature_above_2_raises(self) -> None:
        """Temperature > 2.0 must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", temperature=2.1)

    def test_zero_temperature_valid(self) -> None:
        """Temperature of 0.0 must be accepted."""
        provider = GeminiProvider(api_key="AIza-test", temperature=0.0)
        assert provider is not None

    def test_temperature_2_valid(self) -> None:
        """Temperature of 2.0 must be accepted."""
        provider = GeminiProvider(api_key="AIza-test", temperature=2.0)
        assert provider is not None

    def test_zero_max_output_tokens_raises(self) -> None:
        """Zero max_output_tokens must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", max_output_tokens=0)

    def test_negative_max_output_tokens_raises(self) -> None:
        """Negative max_output_tokens must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            GeminiProvider(api_key="AIza-test", max_output_tokens=-100)

    def test_none_max_output_tokens_valid(self) -> None:
        """None max_output_tokens must be accepted."""
        provider = GeminiProvider(api_key="AIza-test", max_output_tokens=None)
        assert provider is not None

    def test_positive_max_output_tokens_valid(self) -> None:
        """Positive max_output_tokens must be accepted."""
        provider = GeminiProvider(api_key="AIza-test", max_output_tokens=1000)
        assert provider is not None

    def test_config_error_has_stage(self) -> None:
        """Constructor errors must have stage='provider_init'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            GeminiProvider(api_key="")
        assert exc_info.value.stage == "provider_init"

    def test_config_error_has_path_api_key(self) -> None:
        """api_key errors must have path='api_key'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            GeminiProvider(api_key="")
        assert exc_info.value.path == "api_key"

    def test_config_error_has_path_model(self) -> None:
        """Model errors must have path='model'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            GeminiProvider(api_key="AIza-test", model="")
        assert exc_info.value.path == "model"

    def test_config_error_has_path_timeout(self) -> None:
        """Timeout errors must have path='timeout'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            GeminiProvider(api_key="AIza-test", timeout=-1.0)
        assert exc_info.value.path == "timeout"

    def test_config_error_has_path_temperature(self) -> None:
        """Temperature errors must have path='temperature'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            GeminiProvider(api_key="AIza-test", temperature=3.0)
        assert exc_info.value.path == "temperature"

    def test_config_error_has_path_max_output_tokens(self) -> None:
        """max_output_tokens errors must have path='max_output_tokens'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            GeminiProvider(api_key="AIza-test", max_output_tokens=-1)
        assert exc_info.value.path == "max_output_tokens"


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

    @patch("google.genai.Client")
    def test_empty_candidates_raises(self, mock_client_cls: MagicMock) -> None:
        """Empty candidates list must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.return_value = (
            _mock_empty_candidates_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_empty_candidates_has_correct_stage(self, mock_client_cls: MagicMock) -> None:
        """Empty candidates error must have stage='provider_call'."""
        mock_client_cls.return_value.models.generate_content.return_value = (
            _mock_empty_candidates_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.stage == "provider_call"

    @patch("google.genai.Client")
    def test_empty_candidates_has_path(self, mock_client_cls: MagicMock) -> None:
        """Empty candidates error must have path='response'."""
        mock_client_cls.return_value.models.generate_content.return_value = (
            _mock_empty_candidates_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.path == "response"

    @patch("google.genai.Client")
    def test_none_text_raises(self, mock_client_cls: MagicMock) -> None:
        """None text must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.return_value = (
            _mock_none_text_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_empty_text_raises(self, mock_client_cls: MagicMock) -> None:
        """Empty text must raise ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.return_value = (
            _mock_empty_text_response()
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")


# ===================================================================
# Timeout handling
# ===================================================================


class TestTimeoutHandling:
    """Tests for timeout error handling."""

    @patch("google.genai.Client")
    def test_timeout_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Timeout must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.side_effect = (
            gemini_errors.ServerError(
                code=504,
                response_json={"error": {"message": "timeout", "status": "TIMEOUT"}},
            )
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_timeout_exception_chained(self, mock_client_cls: MagicMock) -> None:
        """Timeout error must preserve exception chain."""
        mock_client_cls.return_value.models.generate_content.side_effect = (
            gemini_errors.ServerError(
                code=504,
                response_json={"error": {"message": "timeout", "status": "TIMEOUT"}},
            )
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None

    @patch("google.genai.Client")
    def test_timeout_has_correct_stage(self, mock_client_cls: MagicMock) -> None:
        """Timeout error must have stage='provider_call'."""
        mock_client_cls.return_value.models.generate_content.side_effect = (
            gemini_errors.ServerError(
                code=504,
                response_json={"error": {"message": "timeout", "status": "TIMEOUT"}},
            )
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.stage == "provider_call"

    @patch("google.genai.Client")
    def test_timeout_message_contains_provider_name(self, mock_client_cls: MagicMock) -> None:
        """Timeout error message must mention Gemini."""
        mock_client_cls.return_value.models.generate_content.side_effect = (
            gemini_errors.ServerError(
                code=504,
                response_json={"error": {"message": "timeout", "status": "TIMEOUT"}},
            )
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert "Gemini" in str(exc_info.value)


# ===================================================================
# Authentication failure
# ===================================================================


class TestAuthenticationError:
    """Tests for authentication error handling."""

    @patch("google.genai.Client")
    def test_auth_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Authentication error must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            401, "Invalid API key", "UNAUTHENTICATED"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_auth_error_chained(self, mock_client_cls: MagicMock) -> None:
        """Authentication error must preserve exception chain."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            401, "Invalid API key", "UNAUTHENTICATED"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Permission denied
# ===================================================================


class TestPermissionDenied:
    """Tests for permission denied error handling."""

    @patch("google.genai.Client")
    def test_permission_denied_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Permission denied must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            403, "Permission denied", "PERMISSION_DENIED"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_permission_denied_chained(self, mock_client_cls: MagicMock) -> None:
        """Permission denied must preserve exception chain."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            403, "Permission denied", "PERMISSION_DENIED"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Quota exceeded (rate limiting)
# ===================================================================


class TestQuotaExceeded:
    """Tests for quota exceeded / rate limit error handling."""

    @patch("google.genai.Client")
    def test_quota_exceeded_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Quota exceeded must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            429, "Quota exceeded", "RESOURCE_EXHAUSTED"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_quota_exceeded_chained(self, mock_client_cls: MagicMock) -> None:
        """Quota exceeded must preserve exception chain."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            429, "Quota exceeded", "RESOURCE_EXHAUSTED"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Server errors
# ===================================================================


class TestServerError:
    """Tests for server error handling."""

    @patch("google.genai.Client")
    def test_server_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Server error must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_server_error(
            500, "Internal error", "INTERNAL"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("google.genai.Client")
    def test_server_error_chained(self, mock_client_cls: MagicMock) -> None:
        """Server error must preserve exception chain."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_server_error(
            500, "Internal error", "INTERNAL"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None

    @patch("google.genai.Client")
    def test_generic_api_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Generic APIError must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.models.generate_content.side_effect = gemini_errors.APIError(
            code=0,
            response_json={"error": {"message": "Something went wrong"}},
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

    @patch("google.genai.Client")
    def test_catch_provider_error_as_base(self, mock_client_cls: MagicMock) -> None:
        """Provider errors must be catchable as ScenePlannerError."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            500, "Internal error"
        )
        provider = _make_provider()
        with pytest.raises(ScenePlannerError):
            provider.generate("Test")

    @patch("google.genai.Client")
    def test_catch_provider_error_as_exception(self, mock_client_cls: MagicMock) -> None:
        """Provider errors must be catchable as Exception."""
        mock_client_cls.return_value.models.generate_content.side_effect = _make_client_error(
            500, "Internal error"
        )
        provider = _make_provider()
        with pytest.raises(Exception):  # noqa: B017
            provider.generate("Test")


# ===================================================================
# Deterministic behaviour
# ===================================================================


class TestDeterministicBehaviour:
    """Verify deterministic behaviour when mocked."""

    @patch("google.genai.Client")
    def test_same_input_same_output(self, mock_client_cls: MagicMock) -> None:
        """Same prompt must produce same output when mocked."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "deterministic output"
        )
        provider = _make_provider()
        result1 = provider.generate("Same prompt")
        result2 = provider.generate("Same prompt")
        assert result1 == result2

    @patch("google.genai.Client")
    def test_provider_has_no_global_state(self, mock_client_cls: MagicMock) -> None:
        """Providers must not share global state."""
        provider1 = _make_provider(model="model_a")
        _provider2 = _make_provider(model="model_b")

        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )

        provider1.generate("Test")
        call_kwargs = mock_client_cls.return_value.models.generate_content.call_args.kwargs
        assert call_kwargs["model"] == "model_a"


# ===================================================================
# Public API
# ===================================================================


class TestPublicAPI:
    """Public API tests."""

    def test_class_has_generate_method(self) -> None:
        """GeminiProvider must have a generate method."""
        assert hasattr(GeminiProvider, "generate")

    def test_class_docstring(self) -> None:
        """GeminiProvider must have a docstring."""
        assert GeminiProvider.__doc__ is not None

    def test_generate_docstring(self) -> None:
        """generate() must have a docstring."""
        assert GeminiProvider.generate.__doc__ is not None

    def test_init_docstring(self) -> None:
        """__init__() must have a docstring."""
        assert GeminiProvider.__init__.__doc__ is not None

    def test_provider_name_constant(self) -> None:
        """Provider name constant must be defined."""
        from docshort.planner.providers.base import GEMINI_PROVIDER_NAME

        assert GEMINI_PROVIDER_NAME == "gemini"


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
        """gemini_provider must not import PromptBuilder."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "prompt_builder")

    def test_no_response_parser_import(self) -> None:
        """gemini_provider must not import ResponseParser."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "response_parser")

    def test_no_timeline_import(self) -> None:
        """gemini_provider must not import timeline modules."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "timeline_generator")
        assert not self._has_import_statement(content, "timeline_engine")

    def test_no_models_import(self) -> None:
        """gemini_provider must not import ScenePlanRequest, StoryPlan, or planner models."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "models")
        assert not self._has_import_statement(content, "ScenePlanRequest")
        assert not self._has_import_statement(content, "StoryPlan")

    def test_no_renderer_import(self) -> None:
        """gemini_provider must not import renderer."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "renderer")

    def test_no_cache_import(self) -> None:
        """gemini_provider must not import cache."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "cache")

    def test_no_cli_import(self) -> None:
        """gemini_provider must not import CLI."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "cli")

    def test_no_workflow_import(self) -> None:
        """gemini_provider must not import workflow."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "workflow")

    def test_no_script_generator_import(self) -> None:
        """gemini_provider must not import from script_generator."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "script_generator")

    def test_no_openai_import(self) -> None:
        """gemini_provider must not import openai SDK."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "openai")

    def test_no_anthropic_import(self) -> None:
        """gemini_provider must not import anthropic SDK."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "anthropic")

    def test_no_ollama_httpx_import(self) -> None:
        """gemini_provider must not import httpx directly."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        assert not self._has_import_statement(content, "httpx")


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

    def test_llm_provider_and_scene_planning_provider_separate(self) -> None:
        """LLMProvider and ScenePlanningProvider must be distinct protocols."""
        assert (
            LLMProvider
            is not __import__(
                "docshort.planner.scene_planner", fromlist=["ScenePlanningProvider"]
            ).ScenePlanningProvider
        )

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

    @patch("google.genai.Client")
    def test_client_created_with_correct_api_key(self, mock_client_cls: MagicMock) -> None:
        """Client must be created with the provided API key."""
        GeminiProvider(api_key="AIza-specific-key")
        mock_client_cls.assert_called_once()
        call_kwargs = mock_client_cls.call_args.kwargs
        assert call_kwargs["api_key"] == "AIza-specific-key"

    @patch("google.genai.Client")
    def test_client_reused_across_calls(self, mock_client_cls: MagicMock) -> None:
        """The same client instance must be reused across calls."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "ok"
        )
        provider = _make_provider()
        provider.generate("First call")
        provider.generate("Second call")
        # Client created once
        mock_client_cls.assert_called_once()
        # generate_content called twice
        assert mock_client_cls.return_value.models.generate_content.call_count == 2


# ===================================================================
# Repeated calls
# ===================================================================


class TestRepeatedCalls:
    """Verify provider works correctly with repeated calls."""

    @patch("google.genai.Client")
    def test_repeated_calls_succeed(self, mock_client_cls: MagicMock) -> None:
        """Multiple sequential calls must all succeed."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
            "response"
        )
        provider = _make_provider()
        for _ in range(10):
            result = provider.generate("Test")
            assert result == "response"

    @patch("google.genai.Client")
    def test_repeated_calls_with_different_prompts(self, mock_client_cls: MagicMock) -> None:
        """Multiple calls with different prompts must all work."""
        mock_client_cls.return_value.models.generate_content.return_value = _mock_gemini_response(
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
    """Verify no TODO/FIXME/HACK marker comments in source."""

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
        """gemini_provider must not contain TODO comments."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                assert "TODO" not in stripped, f"Found TODO in: {stripped}"

    def test_no_fixme_comments(self) -> None:
        """gemini_provider must not contain FIXME comments."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                assert "FIXME" not in stripped, f"Found FIXME in: {stripped}"

    def test_no_hack_comments(self) -> None:
        """gemini_provider must not contain HACK comments."""
        content = self._read_source("docshort.planner.providers.gemini_provider")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                assert "HACK" not in stripped, f"Found HACK in: {stripped}"
