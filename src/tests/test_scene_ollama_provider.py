"""Comprehensive tests for Scene Planner OllamaProvider.

Tests cover:

    - Successful generation
    - Invalid configuration
    - Timeout handling
    - Connection errors
    - HTTP status errors
    - Malformed responses
    - Empty responses
    - Protocol compliance (LLMProvider)
    - Deterministic behaviour (mocked)
    - Exception chaining
    - Constructor validation
    - No forbidden imports
    - No prompt building
    - No response parsing
    - No ScenePlanRequest creation
    - No StoryPlan import
    - Architecture separation of concerns
"""

from __future__ import annotations

import ast
import importlib
from unittest.mock import MagicMock, patch

import httpx
import pytest

from docshort.planner.exceptions import (
    ScenePlannerError,
    ScenePlannerProviderError,
)
from docshort.planner.llm_provider import LLMProvider
from docshort.planner.providers.ollama_provider import (
    OllamaProvider,
)

# ===================================================================
# Helpers
# ===================================================================


def _make_provider(**overrides: object) -> OllamaProvider:
    """Create an OllamaProvider with optional overrides."""
    defaults: dict[str, object] = {
        "base_url": "http://localhost:11434",
        "model": "llama3",
        "timeout": 30.0,
    }
    defaults.update(overrides)
    return OllamaProvider(**defaults)  # type: ignore[arg-type]


def _mock_ollama_response(response_text: str = "Hello world") -> MagicMock:
    """Create a mock httpx response for Ollama."""
    mock_response = MagicMock()
    mock_response.json.return_value = {"response": response_text, "done": True}
    mock_response.raise_for_status = MagicMock()
    return mock_response


def _mock_http_error(status_code: int, reason: str = "Error") -> httpx.HTTPStatusError:
    """Create a mock HTTP status error."""
    request = httpx.Request("POST", "http://localhost:11434/api/generate")
    response = httpx.Response(status_code, request=request, text=reason)
    return httpx.HTTPStatusError(
        message=f"{status_code} {reason}",
        request=request,
        response=response,
    )


# ===================================================================
# Protocol compliance
# ===================================================================


class TestLLMProviderProtocol:
    """Verify LLMProvider protocol compliance."""

    def test_ollama_provider_satisfies_protocol(self) -> None:
        """OllamaProvider must satisfy the LLMProvider protocol."""
        provider = _make_provider()
        assert isinstance(provider, LLMProvider)

    def test_ollama_provider_has_generate_method(self) -> None:
        """OllamaProvider must have a generate method."""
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

    @patch("httpx.Client")
    def test_generate_returns_string(self, mock_client_cls: MagicMock) -> None:
        """generate() must return a string."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=_mock_ollama_response("test")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        result = provider.generate("Write a scene plan.")
        assert isinstance(result, str)

    @patch("httpx.Client")
    def test_generate_returns_response_text(self, mock_client_cls: MagicMock) -> None:
        """generate() must return the raw response text."""
        expected = "Scene 1: Opening\nDescription: A wide shot of the landscape."
        mock_response = _mock_ollama_response(expected)
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        result = provider.generate("Plan scenes from this script.")
        assert result == expected

    @patch("httpx.Client")
    def test_generate_sends_correct_payload(self, mock_client_cls: MagicMock) -> None:
        """generate() must send the correct payload to Ollama."""
        mock_post = MagicMock(return_value=_mock_ollama_response("ok"))
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=MagicMock(post=mock_post))
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider(model="mistral")
        provider.generate("Test prompt")

        mock_post.assert_called_once()
        call_args = mock_post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["model"] == "mistral"
        assert payload["prompt"] == "Test prompt"
        assert payload["stream"] is False

    @patch("httpx.Client")
    def test_generate_uses_correct_url(self, mock_client_cls: MagicMock) -> None:
        """generate() must use the correct Ollama URL."""
        mock_post = MagicMock(return_value=_mock_ollama_response("ok"))
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=MagicMock(post=mock_post))
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider(base_url="http://myserver:11434")
        provider.generate("Test")

        call_args = mock_post.call_args
        url = call_args.args[0] if call_args.args else call_args.kwargs.get("url", "")
        assert "myserver" in url
        assert "/api/generate" in url

    @patch("httpx.Client")
    def test_generate_strips_trailing_slash_from_url(self, mock_client_cls: MagicMock) -> None:
        """base_url trailing slash must be stripped."""
        mock_post = MagicMock(return_value=_mock_ollama_response("ok"))
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=MagicMock(post=mock_post))
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider(base_url="http://localhost:11434/")
        provider.generate("Test")

        call_args = mock_post.call_args
        url = call_args.args[0] if call_args.args else call_args.kwargs.get("url", "")
        assert "//api" not in url

    @patch("httpx.Client")
    def test_generate_passes_timeout(self, mock_client_cls: MagicMock) -> None:
        """generate() must pass the configured timeout to httpx."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=_mock_ollama_response("ok")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider(timeout=45.0)
        provider.generate("Test")

        mock_client_cls.assert_called_once_with(timeout=45.0)


# ===================================================================
# Constructor validation
# ===================================================================


class TestConstructorValidation:
    """Tests for constructor parameter validation."""

    def test_valid_constructor(self) -> None:
        """Valid constructor must not raise."""
        provider = OllamaProvider(base_url="http://localhost:11434", model="llama3")
        assert provider is not None

    def test_default_constructor(self) -> None:
        """Default constructor must not raise."""
        provider = OllamaProvider()
        assert provider is not None

    def test_empty_base_url_raises(self) -> None:
        """Empty base_url must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OllamaProvider(base_url="")

    def test_none_base_url_raises(self) -> None:
        """None base_url must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OllamaProvider(base_url=None)  # type: ignore[arg-type]

    def test_empty_model_raises(self) -> None:
        """Empty model must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OllamaProvider(model="")

    def test_none_model_raises(self) -> None:
        """None model must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OllamaProvider(model=None)  # type: ignore[arg-type]

    def test_zero_timeout_raises(self) -> None:
        """Zero timeout must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OllamaProvider(timeout=0)

    def test_negative_timeout_raises(self) -> None:
        """Negative timeout must raise ScenePlannerProviderError."""
        with pytest.raises(ScenePlannerProviderError):
            OllamaProvider(timeout=-1.0)

    def test_config_error_has_stage(self) -> None:
        """Constructor errors must have stage='provider_init'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OllamaProvider(base_url="")
        assert exc_info.value.stage == "provider_init"

    def test_config_error_has_path(self) -> None:
        """Constructor errors must include path."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OllamaProvider(base_url="")
        assert exc_info.value.path == "base_url"

    def test_model_config_error_has_path(self) -> None:
        """Model errors must have path='model'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OllamaProvider(model="")
        assert exc_info.value.path == "model"

    def test_timeout_config_error_has_path(self) -> None:
        """Timeout errors must have path='timeout'."""
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            OllamaProvider(timeout=-1.0)
        assert exc_info.value.path == "timeout"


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
# Timeout handling
# ===================================================================


class TestTimeoutHandling:
    """Tests for timeout error handling."""

    @patch("httpx.Client")
    def test_timeout_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Timeout must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=httpx.TimeoutException("timed out")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("httpx.Client")
    def test_timeout_exception_chained(self, mock_client_cls: MagicMock) -> None:
        """Timeout error must preserve exception chain."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=httpx.TimeoutException("timed out")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None

    @patch("httpx.Client")
    def test_timeout_has_correct_stage(self, mock_client_cls: MagicMock) -> None:
        """Timeout error must have stage='provider_call'."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=httpx.TimeoutException("timed out")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.stage == "provider_call"

    @patch("httpx.Client")
    def test_timeout_message_contains_provider_name(self, mock_client_cls: MagicMock) -> None:
        """Timeout error message must mention Ollama."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=httpx.TimeoutException("timed out")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert "Ollama" in str(exc_info.value)


# ===================================================================
# Connection errors
# ===================================================================


class TestConnectionErrors:
    """Tests for connection error handling."""

    @patch("httpx.Client")
    def test_connection_error_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Connection error must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(
                post=MagicMock(side_effect=httpx.ConnectError("Connection refused"))
            )
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("httpx.Client")
    def test_connection_error_chained(self, mock_client_cls: MagicMock) -> None:
        """Connection error must preserve exception chain."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(
                post=MagicMock(side_effect=httpx.ConnectError("Connection refused"))
            )
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# HTTP status errors
# ===================================================================


class TestHTTPStatusErrors:
    """Tests for HTTP status error handling."""

    @patch("httpx.Client")
    def test_404_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """404 error must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=_mock_http_error(404, "Not Found")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("httpx.Client")
    def test_500_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """500 error must be translated to ScenePlannerProviderError."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(
                post=MagicMock(side_effect=_mock_http_error(500, "Internal Server Error"))
            )
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("httpx.Client")
    def test_http_error_chained(self, mock_client_cls: MagicMock) -> None:
        """HTTP error must preserve exception chain."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(
                post=MagicMock(side_effect=_mock_http_error(500, "Server Error"))
            )
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.__cause__ is not None


# ===================================================================
# Malformed / empty responses
# ===================================================================


class TestMalformedResponses:
    """Tests for malformed or empty response handling."""

    @patch("httpx.Client")
    def test_empty_response_raises_provider_error(self, mock_client_cls: MagicMock) -> None:
        """Empty response must raise ScenePlannerProviderError."""
        mock_response = _mock_ollama_response("")
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError):
            provider.generate("Test prompt")

    @patch("httpx.Client")
    def test_empty_response_has_correct_stage(self, mock_client_cls: MagicMock) -> None:
        """Empty response error must have stage='provider_call'."""
        mock_response = _mock_ollama_response("")
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.stage == "provider_call"

    @patch("httpx.Client")
    def test_empty_response_has_path(self, mock_client_cls: MagicMock) -> None:
        """Empty response error must have path='response'."""
        mock_response = _mock_ollama_response("")
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerProviderError) as exc_info:
            provider.generate("Test prompt")
        assert exc_info.value.path == "response"

    @patch("httpx.Client")
    def test_whitespace_response_accepted(self, mock_client_cls: MagicMock) -> None:
        """Whitespace-only response must be returned (parser handles validation)."""
        mock_response = _mock_ollama_response("  \n  ")
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        result = provider.generate("Test prompt")
        assert result == "  \n  "

    @patch("httpx.Client")
    def test_missing_response_key_raises(self, mock_client_cls: MagicMock) -> None:
        """Missing 'response' key must be treated as empty."""
        mock_response = MagicMock()
        mock_response.json.return_value = {"done": True}
        mock_response.raise_for_status = MagicMock()
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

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

    @patch("httpx.Client")
    def test_catch_provider_error_as_base(self, mock_client_cls: MagicMock) -> None:
        """Provider errors must be catchable as ScenePlannerError."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=httpx.ConnectError("refused")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(ScenePlannerError):
            provider.generate("Test")

    @patch("httpx.Client")
    def test_catch_provider_error_as_exception(self, mock_client_cls: MagicMock) -> None:
        """Provider errors must be catchable as Exception."""
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(side_effect=httpx.ConnectError("refused")))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        with pytest.raises(Exception):  # noqa: B017
            provider.generate("Test")


# ===================================================================
# Deterministic behaviour
# ===================================================================


class TestDeterministicBehaviour:
    """Verify deterministic behaviour when mocked."""

    @patch("httpx.Client")
    def test_same_input_same_output(self, mock_client_cls: MagicMock) -> None:
        """Same prompt must produce same output when mocked."""
        mock_response = _mock_ollama_response("deterministic output")
        mock_client_cls.return_value.__enter__ = MagicMock(
            return_value=MagicMock(post=MagicMock(return_value=mock_response))
        )
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider = _make_provider()
        result1 = provider.generate("Same prompt")
        result2 = provider.generate("Same prompt")
        assert result1 == result2

    @patch("httpx.Client")
    def test_provider_has_no_global_state(self, mock_client_cls: MagicMock) -> None:
        """Providers must not share global state."""
        provider1 = _make_provider(model="model_a")
        _provider2 = _make_provider(model="model_b")

        mock_post = MagicMock(return_value=_mock_ollama_response("ok"))
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=MagicMock(post=mock_post))
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        provider1.generate("Test")
        call_args = mock_post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["model"] == "model_a"


# ===================================================================
# Public API
# ===================================================================


class TestPublicAPI:
    """Public API tests."""

    def test_class_has_generate_method(self) -> None:
        """OllamaProvider must have a generate method."""
        assert hasattr(OllamaProvider, "generate")

    def test_class_docstring(self) -> None:
        """OllamaProvider must have a docstring."""
        assert OllamaProvider.__doc__ is not None

    def test_generate_docstring(self) -> None:
        """generate() must have a docstring."""
        assert OllamaProvider.generate.__doc__ is not None

    def test_init_docstring(self) -> None:
        """__init__() must have a docstring."""
        assert OllamaProvider.__init__.__doc__ is not None

    def test_provider_name_constant(self) -> None:
        """Provider name constant must be defined."""
        from docshort.planner.providers.base import OLLAMA_PROVIDER_NAME

        assert OLLAMA_PROVIDER_NAME == "ollama"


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
        """ollama_provider must not import PromptBuilder."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "prompt_builder")

    def test_no_response_parser_import(self) -> None:
        """ollama_provider must not import ResponseParser."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "response_parser")

    def test_no_timeline_import(self) -> None:
        """ollama_provider must not import timeline modules."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "timeline_generator")
        assert not self._has_import_statement(content, "timeline_engine")

    def test_no_script_generator_import(self) -> None:
        """ollama_provider must not import script_generator modules."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "script_generator")

    def test_no_models_import(self) -> None:
        """ollama_provider must not import planner models (ScenePlanRequest, StoryPlan)."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "models")

    def test_no_scene_plan_request_import(self) -> None:
        """ollama_provider must not import ScenePlanRequest."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "ScenePlanRequest")

    def test_no_story_plan_import(self) -> None:
        """ollama_provider must not import StoryPlan."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "StoryPlan")

    def test_no_renderer_import(self) -> None:
        """ollama_provider must not import renderer."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "renderer")

    def test_no_cache_import(self) -> None:
        """ollama_provider must not import cache."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "cache")

    def test_no_cli_import(self) -> None:
        """ollama_provider must not import CLI."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "cli")

    def test_no_workflow_import(self) -> None:
        """ollama_provider must not import workflow."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "workflow")

    def test_no_openai_import(self) -> None:
        """ollama_provider must not import openai SDK."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "openai")

    def test_no_anthropic_import(self) -> None:
        """ollama_provider must not import anthropic SDK."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
        assert not self._has_import_statement(content, "anthropic")

    def test_no_google_genai_import(self) -> None:
        """ollama_provider must not import google.generativeai."""
        content = self._read_source("docshort.planner.providers.ollama_provider")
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
        # With `from __future__ import annotations`, annotations become strings
        assert return_annotation in (str, "str")

    def test_provider_does_not_accept_scene_plan_request(self) -> None:
        """LLMProvider.generate() must accept str, not ScenePlanRequest."""
        sig = __import__("inspect").signature(LLMProvider.generate)
        prompt_param = sig.parameters["prompt"]
        # With `from __future__ import annotations`, annotations become strings
        assert prompt_param.annotation in (str, "str")


# ===================================================================
# No marker comments
# ===================================================================


class TestNoMarkerComments:
    """Verify no TODO/FIXME/HACK marker comments in the provider."""

    @staticmethod
    def _read_source() -> str:
        """Read the provider source file."""
        mod = importlib.import_module("docshort.planner.providers.ollama_provider")
        spec = mod.__spec__
        assert spec is not None
        source = spec.origin
        assert source is not None
        with open(source, encoding="utf-8") as f:
            return f.read()

    def test_no_todo_comments(self) -> None:
        """No TODO comments in the provider."""
        content = self._read_source()
        for line_no, line in enumerate(content.splitlines(), start=1):
            assert "TODO" not in line, f"TODO found at line {line_no}: {line.strip()}"

    def test_no_fixme_comments(self) -> None:
        """No FIXME comments in the provider."""
        content = self._read_source()
        for line_no, line in enumerate(content.splitlines(), start=1):
            assert "FIXME" not in line, f"FIXME found at line {line_no}: {line.strip()}"

    def test_no_hack_comments(self) -> None:
        """No HACK comments in the provider."""
        content = self._read_source()
        for line_no, line in enumerate(content.splitlines(), start=1):
            assert "HACK" not in line, f"HACK found at line {line_no}: {line.strip()}"
