"""Tests for Narration module validator.

This test file covers validate_narration_request() and all
individual validation rules.

Sections:
    1.  Valid request passes
    2.  Script validation
    3.  Language validation
    4.  Voice validation
    5.  Speed validation
    6.  Pitch validation
    7.  Volume validation
    8.  Sample rate validation
    9.  Metadata validation
    10. Reference audio validation
    11. Voice profile ID validation
    12. Enable voice clone validation
    13. Exception attributes
    14. Architecture boundaries
"""

from __future__ import annotations

import ast
import pathlib
from typing import Any

import pytest

from docshort.narration.exceptions import (
    NarrationError,
    NarrationValidationError,
)
from docshort.narration.models import (
    MAX_PITCH,
    MAX_SPEED,
    MAX_VOLUME,
    MIN_PITCH,
    MIN_SPEED,
    MIN_VOLUME,
    NarrationRequest,
)
from docshort.narration.validator import (
    validate_narration_request,
)
from docshort.script_generator.models import (
    SceneScript,
    Script,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_script(
    num_scenes: int = 2,
    language: str = "en",
) -> Script:
    """Create a minimal Script with *num_scenes* scenes."""
    scenes = [
        SceneScript(
            id=f"scene-{i:03d}",
            title=f"Scene {i}",
            narration=f"Narration text for scene {i}.",
            visual_description=f"Visual for scene {i}.",
            estimated_duration_seconds=10.0,
        )
        for i in range(1, num_scenes + 1)
    ]
    return Script(
        id="script-001",
        title="Test Script",
        scenes=scenes,
        total_duration_seconds=10.0 * num_scenes,
        language=language,
    )


def _make_request(
    script: Script | None = None,
    **kwargs: Any,
) -> NarrationRequest:
    """Create a minimal valid NarrationRequest."""
    if script is None:
        script = _make_script()
    return NarrationRequest(script=script, **kwargs)


def _make_invalid_request(**kwargs: Any) -> NarrationRequest:
    """Create a NarrationRequest bypassing __post_init__ validation.

    This uses object.__setattr__ to set fields to invalid values
    that the validator should catch but __post_init__ would reject.
    """
    req = _make_request()
    for key, value in kwargs.items():
        object.__setattr__(req, key, value)
    return req


# ============================================================================
# Section 1: Valid request passes
# ============================================================================


class TestValidRequestPasses:
    """verify_narration_request succeeds for valid inputs."""

    def test_valid_request_passes(self) -> None:
        """A valid request passes validation."""
        req = _make_request()
        validate_narration_request(req)

    def test_valid_request_with_metadata(self) -> None:
        """A valid request with metadata passes."""
        req = _make_request(metadata={"key": "value"})
        validate_narration_request(req)

    def test_valid_request_with_future_fields(self) -> None:
        """A valid request with future fields passes."""
        req = _make_request(
            voice_profile_id="vp-001",
            reference_audio="https://example.com/ref.wav",
            enable_voice_clone=True,
        )
        validate_narration_request(req)


# ============================================================================
# Section 2: Script validation
# ============================================================================


class TestScriptValidation:
    """Script field validation."""

    def test_none_script_rejected(self) -> None:
        """None script fails validation."""
        req = _make_invalid_request(script=None)
        with pytest.raises(NarrationValidationError, match="script"):
            validate_narration_request(req)

    def test_script_without_scenes_rejected(self) -> None:
        """Script with no scenes fails validation."""
        empty_script = Script(
            id="script-empty",
            title="Empty",
            scenes=[],
            total_duration_seconds=0.0,
            language="en",
        )
        req = _make_request(script=empty_script)
        with pytest.raises(NarrationValidationError, match="scene"):
            validate_narration_request(req)

    def test_script_with_scenes_passes(self) -> None:
        """Script with at least one scene passes."""
        script = _make_script(num_scenes=1)
        req = _make_request(script=script)
        validate_narration_request(req)


# ============================================================================
# Section 3: Language validation
# ============================================================================


class TestLanguageValidation:
    """Language field validation."""

    def test_valid_language_passes(self) -> None:
        """Valid ISO 639-1 language code passes."""
        for lang in ("en", "fr", "de", "ja", "zh"):
            req = _make_request(language=lang)
            validate_narration_request(req)

    def test_empty_language_rejected(self) -> None:
        """Empty language fails validation."""
        req = _make_invalid_request(language="")
        with pytest.raises(NarrationValidationError, match="language"):
            validate_narration_request(req)

    def test_invalid_language_rejected(self) -> None:
        """Non-ISO 639-1 language fails validation."""
        req = _make_invalid_request(language="english")
        with pytest.raises(NarrationValidationError, match="language"):
            validate_narration_request(req)

    def test_numeric_language_rejected(self) -> None:
        """Numeric language code fails validation."""
        req = _make_invalid_request(language="12")
        with pytest.raises(NarrationValidationError, match="language"):
            validate_narration_request(req)

    def test_uppercase_language_rejected(self) -> None:
        """Uppercase language code fails validation."""
        req = _make_invalid_request(language="EN")
        with pytest.raises(NarrationValidationError, match="language"):
            validate_narration_request(req)

    def test_three_letter_language_rejected(self) -> None:
        """Three-letter language code fails validation."""
        req = _make_invalid_request(language="eng")
        with pytest.raises(NarrationValidationError, match="language"):
            validate_narration_request(req)


# ============================================================================
# Section 4: Voice validation
# ============================================================================


class TestVoiceValidation:
    """Voice field validation."""

    def test_valid_voice_passes(self) -> None:
        """Non-empty voice passes validation."""
        req = _make_request(voice="kore")
        validate_narration_request(req)

    def test_empty_voice_rejected(self) -> None:
        """Empty voice fails validation."""
        req = _make_invalid_request(voice="")
        with pytest.raises(NarrationValidationError, match="voice"):
            validate_narration_request(req)

    def test_whitespace_only_voice_rejected(self) -> None:
        """Whitespace-only voice fails validation."""
        req = _make_invalid_request(voice="   ")
        with pytest.raises(NarrationValidationError, match="voice"):
            validate_narration_request(req)


# ============================================================================
# Section 5: Speed validation
# ============================================================================


class TestSpeedValidation:
    """Speed field validation."""

    def test_valid_speed_passes(self) -> None:
        """Speed within range passes validation."""
        req = _make_request(speed=1.5)
        validate_narration_request(req)

    def test_min_speed_passes(self) -> None:
        """Minimum speed passes validation."""
        req = _make_request(speed=MIN_SPEED)
        validate_narration_request(req)

    def test_max_speed_passes(self) -> None:
        """Maximum speed passes validation."""
        req = _make_request(speed=MAX_SPEED)
        validate_narration_request(req)

    def test_speed_too_low_rejected(self) -> None:
        """Speed below minimum fails validation."""
        req = _make_invalid_request(speed=0.0)
        with pytest.raises(NarrationValidationError, match="speed"):
            validate_narration_request(req)

    def test_speed_too_high_rejected(self) -> None:
        """Speed above maximum fails validation."""
        req = _make_invalid_request(speed=4.0)
        with pytest.raises(NarrationValidationError, match="speed"):
            validate_narration_request(req)

    def test_negative_speed_rejected(self) -> None:
        """Negative speed fails validation."""
        req = _make_invalid_request(speed=-1.0)
        with pytest.raises(NarrationValidationError, match="speed"):
            validate_narration_request(req)


# ============================================================================
# Section 6: Pitch validation
# ============================================================================


class TestPitchValidation:
    """Pitch field validation."""

    def test_valid_pitch_passes(self) -> None:
        """Pitch within range passes validation."""
        req = _make_request(pitch=2.0)
        validate_narration_request(req)

    def test_min_pitch_passes(self) -> None:
        """Minimum pitch passes validation."""
        req = _make_request(pitch=MIN_PITCH)
        validate_narration_request(req)

    def test_max_pitch_passes(self) -> None:
        """Maximum pitch passes validation."""
        req = _make_request(pitch=MAX_PITCH)
        validate_narration_request(req)

    def test_pitch_too_low_rejected(self) -> None:
        """Pitch below minimum fails validation."""
        req = _make_invalid_request(pitch=-13.0)
        with pytest.raises(NarrationValidationError, match="pitch"):
            validate_narration_request(req)

    def test_pitch_too_high_rejected(self) -> None:
        """Pitch above maximum fails validation."""
        req = _make_invalid_request(pitch=13.0)
        with pytest.raises(NarrationValidationError, match="pitch"):
            validate_narration_request(req)


# ============================================================================
# Section 7: Volume validation
# ============================================================================


class TestVolumeValidation:
    """Volume field validation."""

    def test_valid_volume_passes(self) -> None:
        """Volume within range passes validation."""
        req = _make_request(volume=0.8)
        validate_narration_request(req)

    def test_min_volume_passes(self) -> None:
        """Minimum volume passes validation."""
        req = _make_request(volume=MIN_VOLUME)
        validate_narration_request(req)

    def test_max_volume_passes(self) -> None:
        """Maximum volume passes validation."""
        req = _make_request(volume=MAX_VOLUME)
        validate_narration_request(req)

    def test_volume_too_low_rejected(self) -> None:
        """Volume below minimum fails validation."""
        req = _make_invalid_request(volume=-0.1)
        with pytest.raises(NarrationValidationError, match="volume"):
            validate_narration_request(req)

    def test_volume_too_high_rejected(self) -> None:
        """Volume above maximum fails validation."""
        req = _make_invalid_request(volume=3.0)
        with pytest.raises(NarrationValidationError, match="volume"):
            validate_narration_request(req)


# ============================================================================
# Section 8: Sample rate validation
# ============================================================================


class TestSampleRateValidation:
    """Sample rate field validation."""

    def test_valid_sample_rate_passes(self) -> None:
        """Positive sample rate passes validation."""
        req = _make_request(sample_rate=44100)
        validate_narration_request(req)

    def test_zero_sample_rate_rejected(self) -> None:
        """Zero sample rate fails validation."""
        req = _make_invalid_request(sample_rate=0)
        with pytest.raises(
            NarrationValidationError,
            match="sample_rate",
        ):
            validate_narration_request(req)

    def test_negative_sample_rate_rejected(self) -> None:
        """Negative sample rate fails validation."""
        req = _make_invalid_request(sample_rate=-1)
        with pytest.raises(
            NarrationValidationError,
            match="sample_rate",
        ):
            validate_narration_request(req)


# ============================================================================
# Section 9: Metadata validation
# ============================================================================


class TestMetadataValidation:
    """Metadata field validation."""

    def test_none_metadata_passes(self) -> None:
        """None metadata passes validation."""
        req = _make_request(metadata=None)
        validate_narration_request(req)

    def test_dict_metadata_passes(self) -> None:
        """Dict metadata passes validation."""
        req = _make_request(metadata={"key": "value"})
        validate_narration_request(req)

    def test_non_dict_metadata_rejected(self) -> None:
        """Non-dict metadata fails validation."""
        req = _make_invalid_request(metadata="not a dict")
        with pytest.raises(
            NarrationValidationError,
            match="metadata",
        ):
            validate_narration_request(req)

    def test_list_metadata_rejected(self) -> None:
        """List metadata fails validation."""
        req = _make_invalid_request(metadata=[1, 2, 3])
        with pytest.raises(
            NarrationValidationError,
            match="metadata",
        ):
            validate_narration_request(req)


# ============================================================================
# Section 10: Reference audio validation
# ============================================================================


class TestReferenceAudioValidation:
    """Reference audio field validation."""

    def test_none_reference_audio_passes(self) -> None:
        """None reference_audio passes validation."""
        req = _make_request(reference_audio=None)
        validate_narration_request(req)

    def test_string_reference_audio_passes(self) -> None:
        """String reference_audio passes validation."""
        req = _make_request(
            reference_audio="https://example.com/audio.wav",
        )
        validate_narration_request(req)

    def test_non_string_reference_audio_rejected(self) -> None:
        """Non-string reference_audio fails validation."""
        req = _make_invalid_request(reference_audio=123)
        with pytest.raises(
            NarrationValidationError,
            match="reference_audio",
        ):
            validate_narration_request(req)


# ============================================================================
# Section 11: Voice profile ID validation
# ============================================================================


class TestVoiceProfileIDValidation:
    """Voice profile ID field validation."""

    def test_none_voice_profile_id_passes(self) -> None:
        """None voice_profile_id passes validation."""
        req = _make_request(voice_profile_id=None)
        validate_narration_request(req)

    def test_string_voice_profile_id_passes(self) -> None:
        """String voice_profile_id passes validation."""
        req = _make_request(voice_profile_id="vp-001")
        validate_narration_request(req)

    def test_non_string_voice_profile_id_rejected(self) -> None:
        """Non-string voice_profile_id fails validation."""
        req = _make_invalid_request(voice_profile_id=42)
        with pytest.raises(
            NarrationValidationError,
            match="voice_profile_id",
        ):
            validate_narration_request(req)


# ============================================================================
# Section 12: Enable voice clone validation
# ============================================================================


class TestEnableVoiceCloneValidation:
    """Enable voice clone field validation."""

    def test_false_enable_voice_clone_passes(self) -> None:
        """False enable_voice_clone passes validation."""
        req = _make_request(enable_voice_clone=False)
        validate_narration_request(req)

    def test_true_enable_voice_clone_passes(self) -> None:
        """True enable_voice_clone passes validation."""
        req = _make_request(enable_voice_clone=True)
        validate_narration_request(req)

    def test_non_bool_enable_voice_clone_rejected(self) -> None:
        """Non-bool enable_voice_clone fails validation."""
        req = _make_invalid_request(enable_voice_clone="yes")
        with pytest.raises(
            NarrationValidationError,
            match="enable_voice_clone",
        ):
            validate_narration_request(req)


# ============================================================================
# Section 13: Exception attributes
# ============================================================================


class TestExceptionAttributes:
    """Verify NarrationValidationError has correct attributes."""

    def test_stage_attribute(self) -> None:
        """Validation error has stage attribute."""
        req = _make_invalid_request(speed=0.0)
        with pytest.raises(NarrationValidationError) as exc_info:
            validate_narration_request(req)
        assert exc_info.value.stage == "validation"

    def test_path_attribute(self) -> None:
        """Validation error has path attribute."""
        req = _make_invalid_request(speed=0.0)
        with pytest.raises(NarrationValidationError) as exc_info:
            validate_narration_request(req)
        assert exc_info.value.path == "speed"

    def test_message_not_empty(self) -> None:
        """Validation error has a non-empty message."""
        req = _make_invalid_request(speed=0.0)
        with pytest.raises(NarrationValidationError) as exc_info:
            validate_narration_request(req)
        assert len(str(exc_info.value)) > 0

    def test_is_narration_error(self) -> None:
        """NarrationValidationError is a NarrationError."""
        req = _make_invalid_request(speed=0.0)
        with pytest.raises(NarrationError):
            validate_narration_request(req)

    def test_catch_by_exception(self) -> None:
        """NarrationValidationError is catchable by Exception."""
        req = _make_invalid_request(speed=0.0)
        caught = False
        try:
            validate_narration_request(req)
        except Exception:
            caught = True
        assert caught


# ============================================================================
# Section 14: Architecture boundaries
# ============================================================================


class TestValidatorArchitectureBoundaries:
    """Verify validator module has correct imports only."""

    def test_only_imports_narration_modules(self) -> None:
        """Validator only imports from docshort.narration."""
        source = pathlib.Path(
            "src/docshort/narration/validator.py",
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        local_imports = [i for i in imports if i.startswith("docshort.")]
        for imp in local_imports:
            assert imp.startswith("docshort.narration."), (
                f"Validator imports unexpected module '{imp}'"
            )
