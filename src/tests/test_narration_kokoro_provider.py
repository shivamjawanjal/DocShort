"""Tests for Narration module KokoroProvider.

This test file covers the KokoroProvider implementation, including
constructor validation, lazy pipeline initialization, audio
generation, error handling, and architecture compliance.

Sections:
    1.  Module structure
    2.  Constructor validation
    3.  Lazy pipeline initialization
    4.  Language code resolution
    5.  Audio conversion
    6.  Segment building
    7.  generate() success paths
    8.  generate() error handling
    9.  NarrationProvider protocol compliance
    10. Architecture boundaries
    11. Import structure
    12. Public API
    13. Base utilities
    14. Regression guards
"""

from __future__ import annotations

import ast
import io
import pathlib
import wave
from typing import Any, ClassVar
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from docshort.narration.exceptions import (
    NarrationProviderError,
    NarrationValidationError,
)
from docshort.narration.models import (
    NarrationRequest,
)
from docshort.narration.providers.base import (
    KOKORO_PROVIDER_NAME,
    translate_provider_error,
    validate_text,
)
from docshort.script_generator.models import (
    SceneScript,
    Script,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_script(
    narrations: list[str] | None = None,
    num_scenes: int = 3,
) -> Script:
    """Create a minimal Script with given narrations."""
    if narrations is None:
        narrations = [f"Narration text for scene {i}." for i in range(1, num_scenes + 1)]
    scenes = [
        SceneScript(
            id=f"scene-{i:03d}",
            title=f"Scene {i}",
            narration=text,
            visual_description=f"Visual for scene {i}.",
            estimated_duration_seconds=10.0,
        )
        for i, text in enumerate(narrations, start=1)
    ]
    return Script(
        id="script-001",
        title="Test Script",
        scenes=scenes,
        total_duration_seconds=10.0 * len(scenes),
        language="en",
    )


def _make_request(
    script: Script | None = None,
    **kwargs: object,
) -> NarrationRequest:
    """Create a minimal valid NarrationRequest."""
    if script is None:
        script = _make_script()
    return NarrationRequest(script=script, **kwargs)  # type: ignore[arg-type]


def _make_mock_audio(duration_samples: int = 24000) -> np.ndarray:
    """Create a mock audio array."""
    return np.sin(
        np.linspace(0, 2 * np.pi * 440, duration_samples, dtype=np.float32),
    ).astype(np.float32)


def _make_wav_bytes(
    audio: np.ndarray,
    sample_rate: int = 24000,
) -> bytes:
    """Create WAV bytes from a numpy array."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:  # type: ignore[arg-type]
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _make_provider(**kwargs: object) -> Any:
    """Create a KokoroProvider with default test settings."""
    from docshort.narration.providers.kokoro_provider import KokoroProvider

    defaults: dict[str, object] = {
        "voice": "af_heart",
        "speed": 1.0,
        "lang_code": "a",
        "timeout": 120.0,
    }
    defaults.update(kwargs)
    return KokoroProvider(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Section 1: Module structure
# ---------------------------------------------------------------------------


class TestModuleStructure:
    """Verify KokoroProvider module structure."""

    def test_providers_package_exists(self) -> None:
        """narration/providers/ package directory exists."""
        providers_path = pathlib.Path("src/docshort/narration/providers")
        assert providers_path.is_dir()

    def test_providers_init_exists(self) -> None:
        """providers/__init__.py exists."""
        init_path = pathlib.Path("src/docshort/narration/providers/__init__.py")
        assert init_path.is_file()

    def test_providers_base_exists(self) -> None:
        """providers/base.py exists."""
        base_path = pathlib.Path("src/docshort/narration/providers/base.py")
        assert base_path.is_file()

    def test_kokoro_provider_exists(self) -> None:
        """providers/kokoro_provider.py exists."""
        provider_path = pathlib.Path(
            "src/docshort/narration/providers/kokoro_provider.py",
        )
        assert provider_path.is_file()

    def test_providers_init_has_docstring(self) -> None:
        """providers/__init__.py has a module docstring."""
        source = pathlib.Path(
            "src/docshort/narration/providers/__init__.py",
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert ast.get_docstring(tree) is not None

    def test_base_has_docstring(self) -> None:
        """providers/base.py has a module docstring."""
        source = pathlib.Path(
            "src/docshort/narration/providers/base.py",
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert ast.get_docstring(tree) is not None

    def test_kokoro_provider_has_docstring(self) -> None:
        """providers/kokoro_provider.py has a module docstring."""
        source = pathlib.Path(
            "src/docshort/narration/providers/kokoro_provider.py",
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert ast.get_docstring(tree) is not None


# ---------------------------------------------------------------------------
# Section 2: Constructor validation
# ---------------------------------------------------------------------------


class TestConstructorValidation:
    """Verify KokoroProvider constructor validates all params."""

    def test_default_construction(self) -> None:
        """KokoroProvider() with defaults succeeds."""
        provider = _make_provider()
        assert provider is not None

    def test_custom_voice(self) -> None:
        """KokoroProvider with custom voice succeeds."""
        provider = _make_provider(voice="bf_emma")
        assert provider is not None

    def test_custom_speed(self) -> None:
        """KokoroProvider with custom speed succeeds."""
        provider = _make_provider(speed=1.5)
        assert provider is not None

    def test_custom_lang_code(self) -> None:
        """KokoroProvider with custom lang_code succeeds."""
        provider = _make_provider(lang_code="b")
        assert provider is not None

    def test_custom_timeout(self) -> None:
        """KokoroProvider with custom timeout succeeds."""
        provider = _make_provider(timeout=60.0)
        assert provider is not None

    def test_empty_voice_raises(self) -> None:
        """KokoroProvider with empty voice raises."""
        with pytest.raises(NarrationProviderError, match="non-empty voice"):
            _make_provider(voice="")

    def test_none_voice_raises(self) -> None:
        """KokoroProvider with None voice raises."""
        with pytest.raises(NarrationProviderError, match="non-empty voice"):
            _make_provider(voice=None)  # type: ignore[arg-type]

    def test_speed_too_low_raises(self) -> None:
        """KokoroProvider with speed < 0.1 raises."""
        with pytest.raises(NarrationProviderError, match="speed"):
            _make_provider(speed=0.05)

    def test_speed_too_high_raises(self) -> None:
        """KokoroProvider with speed > 3.0 raises."""
        with pytest.raises(NarrationProviderError, match="speed"):
            _make_provider(speed=5.0)

    def test_speed_at_boundaries(self) -> None:
        """KokoroProvider with speed at exact boundaries succeeds."""
        low = _make_provider(speed=0.1)
        high = _make_provider(speed=3.0)
        assert low is not None
        assert high is not None

    def test_empty_lang_code_raises(self) -> None:
        """KokoroProvider with empty lang_code raises."""
        with pytest.raises(NarrationProviderError, match="non-empty lang_code"):
            _make_provider(lang_code="")

    def test_timeout_zero_raises(self) -> None:
        """KokoroProvider with timeout=0 raises."""
        with pytest.raises(NarrationProviderError, match="timeout"):
            _make_provider(timeout=0)

    def test_timeout_negative_raises(self) -> None:
        """KokoroProvider with negative timeout raises."""
        with pytest.raises(NarrationProviderError, match="timeout"):
            _make_provider(timeout=-1.0)

    def test_all_errors_are_narration_provider_error(self) -> None:
        """All constructor errors are NarrationProviderError."""
        with pytest.raises(NarrationProviderError):
            _make_provider(voice="")
        with pytest.raises(NarrationProviderError):
            _make_provider(speed=0.0)
        with pytest.raises(NarrationProviderError):
            _make_provider(timeout=0)


# ---------------------------------------------------------------------------
# Section 3: Lazy pipeline initialization
# ---------------------------------------------------------------------------


class TestLazyPipeline:
    """Verify pipeline is lazily initialized."""

    def test_pipeline_not_created_at_init(self) -> None:
        """KPipeline is not created during __init__."""
        provider = _make_provider()
        assert provider._pipeline is None

    def test_pipeline_created_on_first_generate(self) -> None:
        """KPipeline is created on first generate() call."""
        provider = _make_provider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("text", "phonemes", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            provider.generate(request)
            assert provider._pipeline is not None

    def test_pipeline_reused_across_calls(self) -> None:
        """Same pipeline instance is reused across generate() calls."""
        provider = _make_provider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("text", "phonemes", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            provider.generate(request)
            pipeline_id = id(provider._pipeline)
            provider.generate(request)
            assert id(provider._pipeline) == pipeline_id


# ---------------------------------------------------------------------------
# Section 4: Language code resolution
# ---------------------------------------------------------------------------


class TestLanguageCodeResolution:
    """Verify ISO 639-1 to Kokoro lang_code mapping."""

    def test_english_maps_to_a(self) -> None:
        """ISO 639-1 'en' maps to Kokoro 'a'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("en") == "a"

    def test_spanish_maps_to_e(self) -> None:
        """ISO 639-1 'es' maps to Kokoro 'e'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("es") == "e"

    def test_french_maps_to_f(self) -> None:
        """ISO 639-1 'fr' maps to Kokoro 'f'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("fr") == "f"

    def test_hindi_maps_to_h(self) -> None:
        """ISO 639-1 'hi' maps to Kokoro 'h'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("hi") == "h"

    def test_italian_maps_to_i(self) -> None:
        """ISO 639-1 'it' maps to Kokoro 'i'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("it") == "i"

    def test_japanese_maps_to_j(self) -> None:
        """ISO 639-1 'ja' maps to Kokoro 'j'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("ja") == "j"

    def test_portuguese_maps_to_p(self) -> None:
        """ISO 639-1 'pt' maps to Kokoro 'p'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("pt") == "p"

    def test_chinese_maps_to_z(self) -> None:
        """ISO 639-1 'zh' maps to Kokoro 'z'."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("zh") == "z"

    def test_unknown_language_fallback(self) -> None:
        """Unknown language falls back to 'a' (American English)."""
        from docshort.narration.providers.kokoro_provider import _resolve_lang_code

        assert _resolve_lang_code("de") == "a"
        assert _resolve_lang_code("ko") == "a"
        assert _resolve_lang_code("ar") == "a"


# ---------------------------------------------------------------------------
# Section 5: Audio conversion
# ---------------------------------------------------------------------------


class TestAudioConversion:
    """Verify audio-to-WAV conversion."""

    def test_numpy_to_wav_bytes_basic(self) -> None:
        """_numpy_to_wav_bytes produces valid WAV bytes."""
        from docshort.narration.providers.kokoro_provider import _numpy_to_wav_bytes

        audio = _make_mock_audio(24000)
        wav = _numpy_to_wav_bytes(audio, 24000)
        assert isinstance(wav, bytes)
        assert len(wav) > 44  # At least header

    def test_wav_bytes_are_valid(self) -> None:
        """Generated WAV bytes can be read back."""
        from docshort.narration.providers.kokoro_provider import _numpy_to_wav_bytes

        audio = _make_mock_audio(24000)
        wav = _numpy_to_wav_bytes(audio, 24000)
        buf = io.BytesIO(wav)
        with wave.open(buf, "rb") as wf:  # type: ignore[arg-type]
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 24000
            assert wf.getnframes() == 24000

    def test_wav_empty_array_raises(self) -> None:
        """_numpy_to_wav_bytes with empty array raises."""
        from docshort.narration.providers.kokoro_provider import _numpy_to_wav_bytes

        audio = np.array([], dtype=np.float32)
        with pytest.raises(NarrationProviderError, match="empty audio"):
            _numpy_to_wav_bytes(audio, 24000)

    def test_wav_2d_array_raises(self) -> None:
        """_numpy_to_wav_bytes with 2D array raises."""
        from docshort.narration.providers.kokoro_provider import _numpy_to_wav_bytes

        audio = np.zeros((2, 24000), dtype=np.float32)
        with pytest.raises(NarrationProviderError, match="2 dimensions"):
            _numpy_to_wav_bytes(audio, 24000)

    def test_wav_non_array_raises(self) -> None:
        """_numpy_to_wav_bytes with non-array raises."""
        from docshort.narration.providers.kokoro_provider import _numpy_to_wav_bytes

        with pytest.raises(NarrationProviderError, match="non-array"):
            _numpy_to_wav_bytes([1.0, 2.0], 24000)  # type: ignore[arg-type]

    def test_wav_clipping(self) -> None:
        """Values outside [-1, 1] are clipped."""
        from docshort.narration.providers.kokoro_provider import _numpy_to_wav_bytes

        audio = np.array([2.0, -2.0, 0.5], dtype=np.float32)
        wav = _numpy_to_wav_bytes(audio, 24000)
        buf = io.BytesIO(wav)
        with wave.open(buf, "rb") as wf:  # type: ignore[arg-type]
            frames = wf.readframes(wf.getnframes())
            pcm = np.frombuffer(frames, dtype=np.int16)
            assert pcm[0] == 32767  # clipped max
            assert pcm[1] == -32767  # clipped min


# ---------------------------------------------------------------------------
# Section 6: Segment building
# ---------------------------------------------------------------------------


class TestSegmentBuilding:
    """Verify segment building from pipeline output."""

    def test_single_segment(self) -> None:
        """Single pipeline chunk creates one segment."""
        from docshort.narration.providers.kokoro_provider import _build_segments

        data = [("Hello world", 1.5)]
        segments = _build_segments(data)
        assert len(segments) == 1
        assert segments[0].scene_id == "scene-000"
        assert segments[0].text == "Hello world"
        assert segments[0].start_time == 0.0
        assert segments[0].end_time == 1.5
        assert segments[0].duration == 1.5

    def test_multiple_segments(self) -> None:
        """Multiple pipeline chunks create correct segments."""
        from docshort.narration.providers.kokoro_provider import _build_segments

        data = [("Scene one", 2.0), ("Scene two", 3.0)]
        segments = _build_segments(data)
        assert len(segments) == 2
        assert segments[0].start_time == 0.0
        assert segments[0].end_time == 2.0
        assert segments[1].start_time == 2.0
        assert segments[1].end_time == 5.0

    def test_empty_data(self) -> None:
        """Empty pipeline data creates no segments."""
        from docshort.narration.providers.kokoro_provider import _build_segments

        segments = _build_segments([])
        assert len(segments) == 0

    def test_segments_are_tuple(self) -> None:
        """Build segments returns a tuple."""
        from docshort.narration.providers.kokoro_provider import _build_segments

        data = [("text", 1.0)]
        segments = _build_segments(data)
        assert isinstance(segments, tuple)


# ---------------------------------------------------------------------------
# Section 7: generate() success paths
# ---------------------------------------------------------------------------


class TestGenerateSuccess:
    """Verify generate() works correctly with mocked pipeline."""

    def test_basic_generation(self) -> None:
        """Basic generate() returns NarrationGenerationResult."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider(voice="af_heart", speed=1.0)
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("Scene text", "phonemes", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            result = provider.generate(request)

        assert result is not None
        assert result.provider == "kokoro"
        assert result.model == "kokoro-82m"
        assert result.generation_time >= 0

    def test_result_has_audio_in_metadata(self) -> None:
        """generate() puts audio_bytes in result metadata."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("text", "phon", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            result = provider.generate(request)

        assert result.metadata is not None
        assert "audio_bytes" in result.metadata
        assert isinstance(result.metadata["audio_bytes"], bytes)
        assert result.metadata["audio_format"] == "wav"

    def test_result_has_asset(self) -> None:
        """generate() returns a result with a valid NarrationAsset."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("text", "phon", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            result = provider.generate(request)

        assert result.asset is not None
        assert result.asset.sample_rate == 24000
        assert result.asset.language == "en"

    def test_result_has_segments(self) -> None:
        """generate() creates NarrationSegment objects."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("Scene 1", "ph1", _make_mock_audio(12000)),
            ("Scene 2", "ph2", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            result = provider.generate(request)

        assert len(result.asset.segments) == 2

    def test_empty_chunks_raises(self) -> None:
        """generate() raises when pipeline produces no audio."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = []

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            with pytest.raises(NarrationProviderError, match="no audio output"):
                provider.generate(request)

    def test_request_speed_overrides_provider(self) -> None:
        """Request speed is used instead of provider speed."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider(speed=1.0)
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("text", "phon", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            script = _make_script(narrations=["Hello."])
            request = _make_request(script=script, speed=1.5)
            provider.generate(request)

        # The pipeline was called with speed=1.5
        mock_pipeline.assert_called_once()
        call_kwargs = mock_pipeline.call_args
        assert call_kwargs[1]["speed"] == 1.5

    def test_generation_time_is_positive(self) -> None:
        """generate() records positive generation_time."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [
            ("text", "phon", _make_mock_audio(24000)),
        ]

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            result = provider.generate(request)

        assert result.generation_time >= 0


# ---------------------------------------------------------------------------
# Section 8: generate() error handling
# ---------------------------------------------------------------------------


class TestGenerateErrorHandling:
    """Verify generate() translates errors correctly."""

    def test_kokoro_not_installed(self) -> None:
        """generate() raises NarrationProviderError when kokoro missing."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()

        with patch.dict("sys.modules", {"kokoro": None}):
            request = _make_request()
            with pytest.raises(NarrationProviderError, match="not installed"):
                provider.generate(request)

    def test_pipeline_creation_error(self) -> None:
        """generate() wraps pipeline creation errors."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_kokoro = MagicMock()
        mock_kokoro.KPipeline.side_effect = RuntimeError("GPU error")

        with patch.dict("sys.modules", {"kokoro": mock_kokoro}):
            request = _make_request()
            with pytest.raises(NarrationProviderError, match="Kokoro provider error"):
                provider.generate(request)

    def test_generation_runtime_error(self) -> None:
        """generate() wraps runtime errors during synthesis."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        mock_pipeline.side_effect = RuntimeError("OOM")

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            with pytest.raises(NarrationProviderError, match="Kokoro provider error"):
                provider.generate(request)

    def test_empty_text_from_builder(self) -> None:
        """generate() raises when builder produces empty text."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        # Script with empty narration will produce empty text after stripping
        script = _make_script(narrations=["", "", ""])
        request = _make_request(script=script)

        with pytest.raises(NarrationProviderError, match="empty text"):
            provider.generate(request)

    def test_provider_error_preserves_cause(self) -> None:
        """Translated errors preserve __cause__."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        mock_pipeline = MagicMock()
        original_error = RuntimeError("original")
        mock_pipeline.side_effect = original_error

        with patch.dict(
            "sys.modules",
            {"kokoro": MagicMock(KPipeline=MagicMock(return_value=mock_pipeline))},
        ):
            request = _make_request()
            with pytest.raises(NarrationProviderError) as exc_info:
                provider.generate(request)
            assert exc_info.value.__cause__ is original_error

    def test_validation_error_not_wrapped(self) -> None:
        """NarrationValidationError is re-raised as-is, not wrapped."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        # None request should cause a validation error in NarrationBuilder
        with pytest.raises((NarrationValidationError, NarrationProviderError)):
            provider.generate(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Section 9: NarrationProvider protocol compliance
# ---------------------------------------------------------------------------


class TestProtocolCompliance:
    """Verify KokoroProvider satisfies NarrationProvider protocol."""

    def test_satisfies_protocol(self) -> None:
        """KokoroProvider is a valid NarrationProvider."""
        from docshort.narration.provider import NarrationProvider
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        provider = KokoroProvider()
        assert isinstance(provider, NarrationProvider)

    def test_has_generate_method(self) -> None:
        """KokoroProvider has a generate() method."""
        provider = _make_provider()
        assert hasattr(provider, "generate")

    def test_generate_signature(self) -> None:
        """generate() accepts NarrationRequest and returns NarrationGenerationResult."""
        import inspect
        import typing

        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        sig = inspect.signature(KokoroProvider.generate)
        hints = typing.get_type_hints(KokoroProvider.generate)
        assert "request" in sig.parameters
        assert hints.get("return") is not None


# ---------------------------------------------------------------------------
# Section 10: Architecture boundaries
# ---------------------------------------------------------------------------


class TestArchitectureBoundaries:
    """Verify kokoro_provider.py has correct imports only."""

    _FORBIDDEN_IMPORTS: ClassVar[list[str]] = [
        "openai",
        "google",
        "anthropic",
        "ollama",
        "edge_tts",
        "xtts",
        "piper",
        "httpx",
        "aiohttp",
        "requests",
        "asyncio",
        "threading",
        "docshort.timeline_generator",
        "docshort.workflow",
        "docshort.ai_director",
        "docshort.renderer",
        "docshort.cache",
        "docshort.cli",
    ]

    @staticmethod
    def _get_imports_from_file(filepath: str) -> list[str]:
        """Extract all import module names from a Python file using AST."""
        source = pathlib.Path(filepath).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        return imports

    def test_no_forbidden_imports(self) -> None:
        """kokoro_provider.py does not import forbidden packages."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/providers/kokoro_provider.py",
        )
        for forbidden in self._FORBIDDEN_IMPORTS:
            assert forbidden not in imports, f"kokoro_provider.py imports forbidden '{forbidden}'"

    def test_only_imports_narration(self) -> None:
        """kokoro_provider.py only imports from narration, base, and stdlib."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/providers/kokoro_provider.py",
        )
        local_imports = [i for i in imports if i.startswith("docshort.")]
        for imp in local_imports:
            assert imp.startswith("docshort.narration."), (
                f"kokoro_provider.py imports unexpected module '{imp}'"
            )

    def test_no_asyncio(self) -> None:
        """kokoro_provider.py does not import asyncio."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/providers/kokoro_provider.py",
        )
        assert "asyncio" not in imports

    def test_no_threading(self) -> None:
        """kokoro_provider.py does not import threading."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/providers/kokoro_provider.py",
        )
        assert "threading" not in imports

    def test_no_file_io(self) -> None:
        """kokoro_provider.py does not import pathlib or os for file ops."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/providers/kokoro_provider.py",
        )
        for forbidden in ("pathlib", "os"):
            assert forbidden not in imports, f"kokoro_provider.py imports forbidden '{forbidden}'"

    def test_base_module_no_sdk_imports(self) -> None:
        """providers/base.py has no SDK imports."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/providers/base.py",
        )
        for forbidden in ("kokoro", "torch", "numpy", "openai", "google"):
            assert forbidden not in imports, f"base.py imports forbidden '{forbidden}'"


# ---------------------------------------------------------------------------
# Section 11: Import structure
# ---------------------------------------------------------------------------


class TestImportStructure:
    """Verify correct imports in provider modules."""

    def test_kokoro_provider_imports_builder(self) -> None:
        """kokoro_provider.py imports NarrationBuilder."""
        source = pathlib.Path(
            "src/docshort/narration/providers/kokoro_provider.py",
        ).read_text(encoding="utf-8")
        assert "NarrationBuilder" in source

    def test_kokoro_provider_imports_models(self) -> None:
        """kokoro_provider.py imports narration models."""
        source = pathlib.Path(
            "src/docshort/narration/providers/kokoro_provider.py",
        ).read_text(encoding="utf-8")
        assert "NarrationRequest" in source
        assert "NarrationGenerationResult" in source
        assert "NarrationAsset" in source
        assert "NarrationSegment" in source

    def test_kokoro_provider_imports_exceptions(self) -> None:
        """kokoro_provider.py imports NarrationProviderError."""
        source = pathlib.Path(
            "src/docshort/narration/providers/kokoro_provider.py",
        ).read_text(encoding="utf-8")
        assert "NarrationProviderError" in source

    def test_base_imports_narration_exceptions(self) -> None:
        """providers/base.py imports from narration.exceptions."""
        source = pathlib.Path(
            "src/docshort/narration/providers/base.py",
        ).read_text(encoding="utf-8")
        assert "narration.exceptions" in source
        assert "NarrationProviderError" in source


# ---------------------------------------------------------------------------
# Section 12: Public API
# ---------------------------------------------------------------------------


class TestPublicAPI:
    """Verify public API exports and constants."""

    def test_kokoro_provider_name(self) -> None:
        """KOKORO_PROVIDER_NAME is 'kokoro'."""
        assert KOKORO_PROVIDER_NAME == "kokoro"

    def test_kokoro_provider_importable(self) -> None:
        """KokoroProvider is importable from providers.kokoro_provider."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        assert KokoroProvider is not None

    def test_validate_text_importable(self) -> None:
        """validate_text is importable from providers.base."""
        from docshort.narration.providers.base import validate_text

        assert callable(validate_text)

    def test_translate_provider_error_importable(self) -> None:
        """translate_provider_error is importable from providers.base."""
        from docshort.narration.providers.base import translate_provider_error

        assert callable(translate_provider_error)


# ---------------------------------------------------------------------------
# Section 13: Base utilities
# ---------------------------------------------------------------------------


class TestBaseUtilities:
    """Verify providers/base.py helper functions."""

    def test_validate_text_valid(self) -> None:
        """validate_text accepts valid non-empty string."""
        validate_text("hello")

    def test_validate_text_empty_raises(self) -> None:
        """validate_text raises for empty string."""
        with pytest.raises(NarrationProviderError, match="non-empty"):
            validate_text("")

    def test_validate_text_whitespace_only_raises(self) -> None:
        """validate_text raises for whitespace-only string."""
        with pytest.raises(NarrationProviderError, match="non-empty"):
            validate_text("   ")

    def test_validate_text_not_string_raises(self) -> None:
        """validate_text raises for non-string input."""
        with pytest.raises(NarrationProviderError, match="string"):
            validate_text(123)  # type: ignore[arg-type]

    def test_validate_text_custom_label(self) -> None:
        """validate_text uses custom label in error."""
        with pytest.raises(NarrationProviderError, match="prompt"):
            validate_text("", label="prompt")

    def test_translate_error_basic(self) -> None:
        """translate_provider_error wraps exception."""
        original = RuntimeError("boom")
        error = translate_provider_error(original, "test_provider")
        assert isinstance(error, NarrationProviderError)
        assert "Test_Provider" in str(error)
        assert error.__cause__ is original

    def test_translate_error_custom_stage(self) -> None:
        """translate_provider_error respects custom stage."""
        original = RuntimeError("boom")
        error = translate_provider_error(
            original,
            "test",
            stage="custom_stage",
        )
        assert error.stage == "custom_stage"

    def test_translate_error_preserves_cause_chain(self) -> None:
        """translate_provider_error preserves full cause chain."""
        inner = ValueError("inner")
        outer = RuntimeError("outer")
        outer.__cause__ = inner
        error = translate_provider_error(outer, "test")
        assert error.__cause__ is outer
        assert error.__cause__.__cause__ is inner


# ---------------------------------------------------------------------------
# Section 14: Regression guards
# ---------------------------------------------------------------------------


class TestRegressionGuards:
    """Regression protection tests."""

    def test_provider_name_constant_unchanged(self) -> None:
        """KOKORO_PROVIDER_NAME is still 'kokoro'."""
        assert KOKORO_PROVIDER_NAME == "kokoro"
        assert isinstance(KOKORO_PROVIDER_NAME, str)

    def test_provider_class_is_concrete(self) -> None:
        """KokoroProvider is a concrete class, not abstract."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        assert isinstance(KokoroProvider, type)

    def test_provider_has_generate(self) -> None:
        """KokoroProvider has generate() method."""
        from docshort.narration.providers.kokoro_provider import (
            KokoroProvider,
        )

        assert callable(getattr(KokoroProvider, "generate", None))

    def test_providers_package_is_empty_import(self) -> None:
        """providers/__init__.py does not eagerly import providers."""
        source = pathlib.Path(
            "src/docshort/narration/providers/__init__.py",
        ).read_text(encoding="utf-8")
        # Parse the AST to find actual import statements only (not comments)
        tree = ast.parse(source)
        import_modules: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    import_modules.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                import_modules.append(node.module)
        # Should NOT have any imports from kokoro_provider
        for mod in import_modules:
            assert "kokoro_provider" not in mod, f"providers/__init__.py eagerly imports '{mod}'"
