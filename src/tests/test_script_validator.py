"""Comprehensive tests for Script Generator Milestone 1 — Validator.

Tests cover:

    - Valid request passes validation
    - Invalid prompt (empty, whitespace-only, too long)
    - Invalid duration (zero, negative)
    - Invalid language (not ISO 639-1)
    - Invalid style (unsupported value)
    - Invalid audience (unsupported value)
    - Invalid tone (unsupported value)
    - Exception hierarchy and attributes
"""

from __future__ import annotations

import pytest

from docshort.script_generator.exceptions import (
    ScriptGeneratorError,
    ScriptGeneratorValidationError,
)
from docshort.script_generator.models import (
    SUPPORTED_AUDIENCES,
    SUPPORTED_STYLES,
    SUPPORTED_TONES,
    ScriptGenerationRequest,
)
from docshort.script_generator.validator import (
    MAX_PROMPT_LENGTH,
    MIN_PROMPT_LENGTH,
    validate_script_generation_request,
)

# ===================================================================
# Helpers
# ===================================================================


def _make_request(**overrides: object) -> ScriptGenerationRequest:
    """Create a valid ``ScriptGenerationRequest`` with optional overrides."""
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


def _make_request_bypass(
    **overrides: object,
) -> ScriptGenerationRequest:
    """Create a ``ScriptGenerationRequest`` bypassing ``__post_init__``.

    This allows constructing requests with invalid field values for
    testing the validator module (which validates at a different layer
    than the model constructor).
    """
    defaults: dict[str, object] = {
        "project_id": "proj-001",
        "prompt": "Create a documentary about the history of computing.",
        "language": "en",
        "target_duration_seconds": 120.0,
        "style": "documentary",
        "audience": "general",
        "tone": "neutral",
        "metadata": None,
    }
    defaults.update(overrides)
    obj = object.__new__(ScriptGenerationRequest)
    for key, value in defaults.items():
        object.__setattr__(obj, key, value)
    return obj


# ===================================================================
# Valid request
# ===================================================================


class TestValidRequest:
    """Requests that pass validation."""

    def test_valid_request_passes(self) -> None:
        """A well-formed request must not raise."""
        req = _make_request()
        validate_script_generation_request(req)  # No exception

    def test_valid_request_all_styles(self) -> None:
        """All supported styles must pass validation."""
        for style in SUPPORTED_STYLES:
            req = _make_request(style=style)
            validate_script_generation_request(req)

    def test_valid_request_all_audiences(self) -> None:
        """All supported audiences must pass validation."""
        for aud in SUPPORTED_AUDIENCES:
            req = _make_request(audience=aud)
            validate_script_generation_request(req)

    def test_valid_request_all_tones(self) -> None:
        """All supported tones must pass validation."""
        for tone in SUPPORTED_TONES:
            req = _make_request(tone=tone)
            validate_script_generation_request(req)

    def test_valid_request_various_languages(self) -> None:
        """Valid ISO 639-1 codes must pass validation."""
        for lang in ("en", "es", "fr", "de", "ja", "zh", "ko", "pt"):
            req = _make_request(language=lang)
            validate_script_generation_request(req)


# ===================================================================
# Invalid prompt
# ===================================================================


class TestInvalidPrompt:
    """Prompt validation rules."""

    def test_empty_prompt(self) -> None:
        """Empty prompt must raise ScriptGeneratorValidationError."""
        req = _make_request_bypass(prompt="")
        with pytest.raises(ScriptGeneratorValidationError, match="prompt"):
            validate_script_generation_request(req)

    def test_whitespace_only_prompt(self) -> None:
        """Whitespace-only prompt must raise."""
        req = _make_request_bypass(prompt="   \t\n  ")
        with pytest.raises(ScriptGeneratorValidationError, match="prompt"):
            validate_script_generation_request(req)

    def test_too_long_prompt(self) -> None:
        """Prompt exceeding MAX_PROMPT_LENGTH must raise."""
        long_prompt = "a" * (MAX_PROMPT_LENGTH + 1)
        req = _make_request_bypass(prompt=long_prompt)
        with pytest.raises(ScriptGeneratorValidationError, match="prompt"):
            validate_script_generation_request(req)

    def test_exact_max_length_prompt(self) -> None:
        """Prompt at exactly MAX_PROMPT_LENGTH must pass."""
        exact_prompt = "a" * MAX_PROMPT_LENGTH
        req = _make_request(prompt=exact_prompt)
        validate_script_generation_request(req)  # No exception

    def test_exact_min_length_prompt(self) -> None:
        """Prompt at exactly MIN_PROMPT_LENGTH must pass."""
        exact_prompt = "a" * MIN_PROMPT_LENGTH
        req = _make_request(prompt=exact_prompt)
        validate_script_generation_request(req)  # No exception

    def test_exception_has_stage(self) -> None:
        """Exception must include stage='validation'."""
        req = _make_request_bypass(prompt="")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.stage == "validation"

    def test_exception_has_path(self) -> None:
        """Exception must include path='prompt'."""
        req = _make_request_bypass(prompt="")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "prompt"


# ===================================================================
# Invalid duration
# ===================================================================


class TestInvalidDuration:
    """Duration validation rules."""

    def test_zero_duration(self) -> None:
        """Zero duration must raise."""
        req = _make_request_bypass(target_duration_seconds=0.0)
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="target_duration_seconds",
        ):
            validate_script_generation_request(req)

    def test_negative_duration(self) -> None:
        """Negative duration must raise."""
        req = _make_request_bypass(target_duration_seconds=-5.0)
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="target_duration_seconds",
        ):
            validate_script_generation_request(req)

    def test_exception_has_path(self) -> None:
        """Exception must include path='target_duration_seconds'."""
        req = _make_request_bypass(target_duration_seconds=0.0)
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "target_duration_seconds"

    def test_very_small_positive_duration(self) -> None:
        """Very small positive duration must pass."""
        req = _make_request(target_duration_seconds=0.001)
        validate_script_generation_request(req)  # No exception


# ===================================================================
# Invalid language
# ===================================================================


class TestInvalidLanguage:
    """Language validation rules."""

    def test_single_character_language(self) -> None:
        """Single character language must raise."""
        req = _make_request_bypass(language="e")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="language",
        ):
            validate_script_generation_request(req)

    def test_three_character_language(self) -> None:
        """Three character language must raise."""
        req = _make_request_bypass(language="eng")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="language",
        ):
            validate_script_generation_request(req)

    def test_uppercase_language(self) -> None:
        """Uppercase language must raise."""
        req = _make_request_bypass(language="EN")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="language",
        ):
            validate_script_generation_request(req)

    def test_numeric_language(self) -> None:
        """Numeric language must raise."""
        req = _make_request_bypass(language="42")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="language",
        ):
            validate_script_generation_request(req)

    def test_empty_language(self) -> None:
        """Empty language must raise."""
        req = _make_request_bypass(language="")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="language",
        ):
            validate_script_generation_request(req)

    def test_exception_has_path(self) -> None:
        """Exception must include path='language'."""
        req = _make_request_bypass(language="eng")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "language"


# ===================================================================
# Invalid style
# ===================================================================


class TestInvalidStyle:
    """Style validation rules."""

    def test_unsupported_style(self) -> None:
        """Unsupported style must raise."""
        req = _make_request_bypass(style="comedy")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="style",
        ):
            validate_script_generation_request(req)

    def test_empty_style(self) -> None:
        """Empty style must raise."""
        req = _make_request_bypass(style="")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="style",
        ):
            validate_script_generation_request(req)

    def test_exception_has_path(self) -> None:
        """Exception must include path='style'."""
        req = _make_request_bypass(style="comedy")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "style"

    def test_exception_includes_valid_values(self) -> None:
        """Error message must list valid styles."""
        req = _make_request_bypass(style="invalid")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        for style in SUPPORTED_STYLES:
            assert style in str(exc_info.value)


# ===================================================================
# Invalid audience
# ===================================================================


class TestInvalidAudience:
    """Audience validation rules."""

    def test_unsupported_audience(self) -> None:
        """Unsupported audience must raise."""
        req = _make_request_bypass(audience="seniors")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="audience",
        ):
            validate_script_generation_request(req)

    def test_empty_audience(self) -> None:
        """Empty audience must raise."""
        req = _make_request_bypass(audience="")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="audience",
        ):
            validate_script_generation_request(req)

    def test_exception_has_path(self) -> None:
        """Exception must include path='audience'."""
        req = _make_request_bypass(audience="seniors")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "audience"


# ===================================================================
# Invalid tone
# ===================================================================


class TestInvalidTone:
    """Tone validation rules."""

    def test_unsupported_tone(self) -> None:
        """Unsupported tone must raise."""
        req = _make_request_bypass(tone="sarcastic")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="tone",
        ):
            validate_script_generation_request(req)

    def test_empty_tone(self) -> None:
        """Empty tone must raise."""
        req = _make_request_bypass(tone="")
        with pytest.raises(
            ScriptGeneratorValidationError,
            match="tone",
        ):
            validate_script_generation_request(req)

    def test_exception_has_path(self) -> None:
        """Exception must include path='tone'."""
        req = _make_request_bypass(tone="sarcastic")
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "tone"


# ===================================================================
# Exception hierarchy
# ===================================================================


class TestExceptionHierarchy:
    """Exception hierarchy correctness."""

    def test_validation_error_is_script_generator_error(self) -> None:
        """ScriptGeneratorValidationError must be a ScriptGeneratorError."""
        exc = ScriptGeneratorValidationError("test")
        assert isinstance(exc, ScriptGeneratorError)
        assert isinstance(exc, Exception)

    def test_exception_message(self) -> None:
        """Exception must store the message."""
        exc = ScriptGeneratorValidationError("bad input")
        assert str(exc) == "bad input"

    def test_exception_stage(self) -> None:
        """Exception must store the stage."""
        exc = ScriptGeneratorValidationError("bad", stage="validation")
        assert exc.stage == "validation"

    def test_exception_path(self) -> None:
        """Exception must store the path."""
        exc = ScriptGeneratorValidationError("bad", path="prompt")
        assert exc.path == "prompt"

    def test_exception_defaults(self) -> None:
        """Exception defaults must be None for stage and path."""
        exc = ScriptGeneratorValidationError("bad")
        assert exc.stage is None
        assert exc.path is None

    def test_catch_with_base(self) -> None:
        """ScriptGeneratorValidationError must be catchable as base."""
        with pytest.raises(ScriptGeneratorError):
            raise ScriptGeneratorValidationError("test")

    def test_catch_with_exception(self) -> None:
        """ScriptGeneratorValidationError must be catchable as Exception."""
        with pytest.raises(Exception):  # noqa: B017
            raise ScriptGeneratorValidationError("test")


# ===================================================================
# Validation order
# ===================================================================


class TestValidationOrder:
    """Validate that prompt is checked before duration."""

    def test_prompt_checked_first(self) -> None:
        """Invalid prompt should raise before duration is checked."""
        req = _make_request_bypass(prompt="", target_duration_seconds=-1.0)
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "prompt"

    def test_duration_checked_before_language(self) -> None:
        """Invalid duration should raise before language is checked."""
        req = _make_request_bypass(
            target_duration_seconds=0.0,
            language="eng",
        )
        with pytest.raises(ScriptGeneratorValidationError) as exc_info:
            validate_script_generation_request(req)
        assert exc_info.value.path == "target_duration_seconds"
