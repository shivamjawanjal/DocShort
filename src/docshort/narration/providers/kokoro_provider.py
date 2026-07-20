"""Kokoro-82M TTS provider for the Narration module.

This module implements the ``NarrationProvider`` protocol for the
Kokoro-82M text-to-speech model via the official ``kokoro`` package.

Design:

    - Uses the official ``kokoro`` Python package (by hexgrad).
    - Creates a single ``KPipeline`` per instance, reused across
      calls (lazy initialization on first ``generate()`` call).
    - Accepts a ``NarrationRequest``, builds normalized text via
      ``NarrationBuilder``, and generates speech audio.
    - Returns a ``NarrationGenerationResult`` with audio bytes
      stored in ``metadata["audio_bytes"]``.
    - Translates all exceptions into ``NarrationProviderError``.
    - No retries, no caching, no file I/O, no disk writes.
    - Model weights are NOT downloaded during ``__init__()``.
      First ``generate()`` triggers lazy pipeline creation which
      may download weights from HuggingFace Hub.

Kokoro-82M Reference:

    - Model: https://huggingface.co/hexgrad/Kokoro-82M
    - Package: ``pip install kokoro``
    - Audio sample rate: 24000 Hz (native)
    - Supports: American English, British English, Spanish,
      French, Hindi, Italian, Japanese, Portuguese, Chinese

Public API:

    - ``KokoroProvider`` -- concrete ``NarrationProvider`` for
      Kokoro-82M
"""

from __future__ import annotations

import io
import time
import wave
from typing import Any

from docshort.narration.builder import (
    NarrationBuilder,
)
from docshort.narration.exceptions import (
    NarrationProviderError,
    NarrationValidationError,
)
from docshort.narration.models import (
    NarrationAsset,
    NarrationGenerationResult,
    NarrationRequest,
    NarrationSegment,
)
from docshort.narration.providers.base import (
    KOKORO_PROVIDER_NAME,
    translate_provider_error,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_VOICE: str = "af_heart"
"""Default Kokoro voice identifier."""

_DEFAULT_SPEED: float = 1.0
"""Default speech speed multiplier."""

_DEFAULT_LANG_CODE: str = "a"
"""Default Kokoro language code (American English)."""

_DEFAULT_TIMEOUT: float = 120.0
"""Default timeout in seconds for generation."""

_KOKORO_NATIVE_SAMPLE_RATE: int = 24000
"""Kokoro-82M native output sample rate in Hz."""

_KOKORO_SPLIT_PATTERN: str = r"\n+"
"""Split pattern for Kokoro pipeline — splits on newlines,
matching the NarrationBuilder's ``\\n\\n`` scene separator."""

_KOKORO_SAMPLES_PER_SECOND: float = 24000.0
"""Conversion factor: Kokoro outputs 24000 samples per second."""


# ---------------------------------------------------------------------------
# Language code mapping (ISO 639-1 → Kokoro lang_code)
# ---------------------------------------------------------------------------

_LANG_CODE_MAP: dict[str, str] = {
    "en": "a",  # American English (default for English)
    "es": "e",  # Spanish
    "fr": "f",  # French
    "hi": "h",  # Hindi
    "it": "i",  # Italian
    "ja": "j",  # Japanese
    "pt": "p",  # Brazilian Portuguese
    "zh": "z",  # Mandarin Chinese
}
"""Mapping from ISO 639-1 language codes to Kokoro lang_code values.

Kokoro-82M supports these languages via the ``misaki`` G2P library.
British English (``"b"``) is excluded from this mapping because the
ISO 639-1 code ``"en"`` maps to American English by default.  Users
who need British English should set ``lang_code="b"`` directly via
constructor kwargs if we extend the API in the future.

"""


# ---------------------------------------------------------------------------
# Audio conversion
# ---------------------------------------------------------------------------


def _numpy_to_wav_bytes(
    audio: Any,
    sample_rate: int,
) -> bytes:
    """Convert a numpy audio array to WAV format bytes.

    Expects ``audio`` to be a 1-D numpy float32 array with values
    in the range ``[-1.0, 1.0]``.  Converts to 16-bit PCM WAV.

    Args:
        audio: A 1-D numpy array of float32 audio samples.
        sample_rate: The audio sample rate in Hz.

    Returns:
        WAV-encoded bytes.

    Raises:
        NarrationProviderError: If the audio array is empty or
            has an unexpected shape.

    """
    import numpy as np

    if not isinstance(audio, np.ndarray):
        raise NarrationProviderError(
            f"Kokoro returned non-array audio: {type(audio).__name__}.",
            stage="provider_call",
            path="audio",
        )
    if audio.size == 0:
        raise NarrationProviderError(
            "Kokoro returned an empty audio array.",
            stage="provider_call",
            path="audio",
        )
    if audio.ndim != 1:
        raise NarrationProviderError(
            f"Kokoro returned audio with {audio.ndim} dimensions, expected 1.",
            stage="provider_call",
            path="audio",
        )

    # Clip to [-1.0, 1.0] and convert to 16-bit PCM
    clipped: Any = np.clip(audio, -1.0, 1.0)
    pcm: Any = (clipped * 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------------------
# KokoroProvider
# ---------------------------------------------------------------------------


class KokoroProvider:
    """TTS provider for the Kokoro-82M model.

    Communicates with the local Kokoro-82M inference engine to
    generate speech from narration text.  This provider requires
    the ``kokoro`` Python package and its dependencies (``torch``,
    ``transformers``, ``misaki``).

    This class:

        - Accepts configuration via constructor parameters
        - Lazy-initializes the ``KPipeline`` on first ``generate()``
          call (no model download during ``__init__()``)
        - Reuses a single pipeline instance across all calls
        - Translates all exceptions into ``NarrationProviderError``

    It does NOT:

        - Write audio files to disk
        - Perform retries or caching
        - Manage timelines or orchestrations
        - Access the AI Director, Renderer, or Cache

    Usage::

        provider = KokoroProvider(voice="af_heart")
        result = provider.generate(narration_request)
        audio_bytes = result.metadata["audio_bytes"]

    Args:
        voice: Kokoro voice identifier.
            Defaults to ``af_heart``.
        speed: Speech speed multiplier (0.1--3.0).
            Defaults to ``1.0``.
        lang_code: Kokoro language code.
            Defaults to ``a`` (American English).
        timeout: Maximum generation time in seconds.
            Defaults to ``120.0``.

    Raises:
        NarrationProviderError: If *voice* or *speed* are invalid.

    """

    def __init__(
        self,
        *,
        voice: str = _DEFAULT_VOICE,
        speed: float = _DEFAULT_SPEED,
        lang_code: str = _DEFAULT_LANG_CODE,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the Kokoro provider.

        Model weights are NOT downloaded during construction.
        The ``KPipeline`` is lazily created on the first
        ``generate()`` call.

        Args:
            voice: Kokoro voice identifier.
            speed: Speech speed multiplier.
            lang_code: Kokoro language code.
            timeout: Maximum generation time in seconds.

        Raises:
            NarrationProviderError: If configuration is invalid.

        """
        if not voice or not isinstance(voice, str):
            raise NarrationProviderError(
                "KokoroProvider requires a non-empty voice string.",
                stage="provider_init",
                path="voice",
            )
        if not (0.1 <= speed <= 3.0):
            raise NarrationProviderError(
                f"KokoroProvider requires speed in [0.1, 3.0], got {speed}.",
                stage="provider_init",
                path="speed",
            )
        if not lang_code or not isinstance(lang_code, str):
            raise NarrationProviderError(
                "KokoroProvider requires a non-empty lang_code string.",
                stage="provider_init",
                path="lang_code",
            )
        if timeout <= 0:
            raise NarrationProviderError(
                f"KokoroProvider requires timeout > 0, got {timeout}.",
                stage="provider_init",
                path="timeout",
            )

        self._voice = voice
        self._speed = speed
        self._lang_code = lang_code
        self._timeout = timeout
        self._pipeline: Any | None = None

    # ------------------------------------------------------------------
    # Lazy pipeline initialization
    # ------------------------------------------------------------------

    def _get_pipeline(self) -> Any:
        """Return the ``KPipeline``, creating it if necessary.

        On first call, imports ``kokoro`` and creates the pipeline.
        This may trigger model weight download from HuggingFace Hub.
        The pipeline is cached for subsequent calls.

        Returns:
            The initialized ``KPipeline`` instance.

        Raises:
            NarrationProviderError: If the pipeline cannot be
                created (e.g. ``kokoro`` not installed, or
                dependencies missing).

        """
        if self._pipeline is not None:
            return self._pipeline

        try:
            from kokoro import KPipeline
        except ImportError as exc:
            raise NarrationProviderError(
                "kokoro package is not installed. Install with: pip install kokoro",
                stage="provider_init",
                path="kokoro",
            ) from exc

        try:
            self._pipeline = KPipeline(lang_code=self._lang_code)
        except Exception as exc:
            raise translate_provider_error(
                exc,
                KOKORO_PROVIDER_NAME,
                stage="provider_init",
            ) from exc

        return self._pipeline

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        request: NarrationRequest,
    ) -> NarrationGenerationResult:
        """Generate narration audio from the given request.

        Builds normalized text via ``NarrationBuilder``, generates
        speech via the Kokoro-82M pipeline, and returns a
        ``NarrationGenerationResult`` with audio bytes in
        ``metadata["audio_bytes"]``.

        Args:
            request: The narration request containing the script,
                language, voice, speed, and other parameters.

        Returns:
            A ``NarrationGenerationResult`` with the generated
            audio asset and metadata.

        Raises:
            NarrationProviderError: If generation fails.
            NarrationValidationError: If the request is invalid.

        """
        start_time = time.monotonic()

        # 1. Build normalized text
        try:
            text = NarrationBuilder.build(request)
        except NarrationValidationError:
            raise
        except Exception as exc:
            raise NarrationProviderError(
                f"Failed to build narration text: {exc}",
                stage="text_build",
            ) from exc

        if not text.strip():
            raise NarrationProviderError(
                "NarrationBuilder produced empty text — all scenes may have empty narration.",
                stage="text_build",
                path="text",
            )

        # 2. Resolve voice (request voice overrides provider default)
        voice = request.voice if request.voice else self._voice

        # 3. Resolve speed (request speed overrides provider default)
        speed = request.speed

        # 4. Resolve language code
        lang_code = _resolve_lang_code(request.language)

        # 5. Generate audio via Kokoro pipeline
        try:
            audio_bytes, segment_data = self._generate_audio(
                text=text,
                voice=voice,
                speed=speed,
            )
        except NarrationProviderError:
            raise
        except Exception as exc:
            raise translate_provider_error(
                exc,
                KOKORO_PROVIDER_NAME,
                stage="provider_call",
            ) from exc

        # 6. Build segments
        segments = _build_segments(segment_data)

        # 7. Calculate total duration from audio bytes
        total_duration = _estimate_duration_from_bytes(audio_bytes)

        # 8. Build NarrationAsset
        asset = NarrationAsset(
            segments=segments,
            total_duration=total_duration,
            sample_rate=_KOKORO_NATIVE_SAMPLE_RATE,
            voice=voice,
            language=request.language,
        )

        generation_time = time.monotonic() - start_time

        # 9. Build result with audio bytes in metadata
        metadata: dict[str, Any] = {
            "audio_bytes": audio_bytes,
            "audio_format": "wav",
            "actual_sample_rate": _KOKORO_NATIVE_SAMPLE_RATE,
            "lang_code": lang_code,
        }

        return NarrationGenerationResult(
            asset=asset,
            provider=KOKORO_PROVIDER_NAME,
            model="kokoro-82m",
            generation_time=generation_time,
            metadata=metadata,
        )

    # ------------------------------------------------------------------
    # Internal audio generation
    # ------------------------------------------------------------------

    def _generate_audio(
        self,
        *,
        text: str,
        voice: str,
        speed: float,
    ) -> tuple[bytes, list[tuple[str, float]]]:
        """Generate audio from text via the Kokoro pipeline.

        Args:
            text: The normalized narration text.
            voice: The Kokoro voice identifier.
            speed: Speech speed multiplier.

        Returns:
            A tuple of (wav_bytes, segment_data) where
            segment_data is a list of (grapheme_text, duration).

        Raises:
            NarrationProviderError: If generation fails.

        """
        pipeline = self._get_pipeline()

        try:
            import numpy as np
        except ImportError as exc:
            raise NarrationProviderError(
                "numpy package is not installed. Install with: pip install numpy",
                stage="provider_init",
                path="numpy",
            ) from exc

        # Generate audio chunks via pipeline
        chunks: list[Any] = []
        segment_data: list[tuple[str, float]] = []

        generator = pipeline(
            text,
            voice=voice,
            speed=speed,
            split_pattern=_KOKORO_SPLIT_PATTERN,
        )

        for gs, _ps, audio_chunk in generator:
            if audio_chunk is None or (hasattr(audio_chunk, "size") and audio_chunk.size == 0):
                continue

            chunks.append(audio_chunk)
            # Calculate duration from chunk length
            duration = len(audio_chunk) / _KOKORO_SAMPLES_PER_SECOND
            segment_data.append((gs, duration))

        if not chunks:
            raise NarrationProviderError(
                "Kokoro pipeline produced no audio output.",
                stage="provider_call",
                path="audio",
            )

        # Concatenate all chunks
        combined: Any = np.concatenate(chunks)

        # Convert to WAV bytes
        audio_bytes = _numpy_to_wav_bytes(combined, _KOKORO_NATIVE_SAMPLE_RATE)

        return audio_bytes, segment_data


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve_lang_code(language: str) -> str:
    """Resolve an ISO 639-1 language code to a Kokoro lang_code.

    Falls back to American English (``"a"``) for unmapped codes.

    Args:
        language: ISO 639-1 language code (e.g. ``"en"``).

    Returns:
        The corresponding Kokoro lang_code.

    """
    return _LANG_CODE_MAP.get(language, _DEFAULT_LANG_CODE)


def _build_segments(
    segment_data: list[tuple[str, float]],
) -> tuple[NarrationSegment, ...]:
    """Build ``NarrationSegment`` objects from pipeline output.

    Args:
        segment_data: List of (grapheme_text, duration) tuples
            from the Kokoro pipeline.

    Returns:
        A tuple of ``NarrationSegment`` objects with computed
        timing.

    """
    segments: list[NarrationSegment] = []
    current_time = 0.0

    for i, (text, duration) in enumerate(segment_data):
        segment = NarrationSegment(
            scene_id=f"scene-{i:03d}",
            text=text,
            start_time=current_time,
            end_time=current_time + duration,
            duration=duration,
        )
        segments.append(segment)
        current_time += duration

    return tuple(segments)


def _estimate_duration_from_bytes(audio_bytes: bytes) -> float:
    """Estimate audio duration from WAV bytes.

    Reads the WAV header to determine the actual duration rather
    than relying on segment timing.

    Args:
        audio_bytes: WAV-encoded audio bytes.

    Returns:
        Duration in seconds.

    """
    try:
        buf = io.BytesIO(audio_bytes)
        with wave.open(buf, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate == 0:
                return 0.0
            return frames / rate
    except Exception:
        # Fallback: estimate from file size
        # WAV header is typically 44 bytes
        # Each sample is 2 bytes (16-bit)
        data_size = len(audio_bytes) - 44
        if data_size <= 0:
            return 0.0
        return data_size / (2 * _KOKORO_NATIVE_SAMPLE_RATE)
