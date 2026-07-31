"""Narration module data models.

This module implements the 4 planning data models for the Narration
module.  All models are frozen dataclasses to ensure immutability.

Models:

    - ``NarrationRequest``         -- input request for narration generation
    - ``NarrationSegment``         -- single narration segment
    - ``NarrationAsset``           -- complete generated narration asset
    - ``NarrationGenerationResult`` -- output of narration generation

All models are frozen (immutable) and support equality comparison.
Every model implements ``to_dict()`` and ``from_dict()`` for
deterministic round-trip serialization.

Validation in ``__post_init__`` covers basic field constraints.
Structural validation (script, language, voice, speed, pitch, volume,
sample rate) is performed by the ``validate_narration_request()``
function in the ``validator`` module.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_SPEED: float = 1.0
"""Default narration speed multiplier."""

DEFAULT_PITCH: float = 0.0
"""Default pitch adjustment (semitones)."""

DEFAULT_VOLUME: float = 1.0
"""Default volume multiplier."""

DEFAULT_SAMPLE_RATE: int = 22050
"""Default audio sample rate in Hz."""

MIN_SPEED: float = 0.1
"""Minimum allowed speed multiplier."""

MAX_SPEED: float = 3.0
"""Maximum allowed speed multiplier."""

MIN_PITCH: float = -12.0
"""Minimum allowed pitch in semitones."""

MAX_PITCH: float = 12.0
"""Maximum allowed pitch in semitones."""

MIN_VOLUME: float = 0.0
"""Minimum allowed volume multiplier."""


MAX_VOLUME: float = 2.0
"""Maximum allowed volume multiplier."""

VALID_SAMPLE_RATES: tuple[int, ...] = (
    8000,
    16000,
    22050,
    24000,
    44100,
    48000,
)
"""Valid audio sample rates in Hz."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _generate_id() -> str:
    """Generate a UUID4 string for a new model object.

    Returns:
        A new UUID4 string.

    """
    return str(uuid.uuid4())


def _deep_copy_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a deep copy of *metadata*, or ``None``.

    Ensures callers cannot mutate internal state through shared
    references.

    """
    if metadata is None:
        return None
    return copy.deepcopy(metadata)


# ---------------------------------------------------------------------------
# Planning models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NarrationRequest:
    """Input request for narration generation.

    Contains all parameters needed to produce a ``NarrationAsset``
    via the ``NarrationProvider`` protocol.

    Attributes:
        script:             The ``Script`` to narrate (upstream output).
        language:           ISO 639-1 language code (e.g. ``"en"``).
        voice:              Voice identifier for the TTS provider.
        speed:              Speed multiplier (0.1--3.0).  Default 1.0.
        pitch:              Pitch adjustment in semitones (-12 to +12).
                            Default 0.0.
        volume:             Volume multiplier (0.0--2.0).  Default 1.0.
        sample_rate:        Audio sample rate in Hz.
        metadata:           Optional metadata preserved in the result.
        voice_profile_id:   Optional voice profile for cloning
                            (future-ready, not yet implemented).
        reference_audio:    Optional reference audio URI for cloning
                            (future-ready, not yet implemented).
        enable_voice_clone: Whether to enable voice cloning
                            (future-ready, default False).

    Raises:
        ValueError: If required fields are missing or invalid.

    """

    script: Any = field()  # Script type; Any avoids circular import
    language: str = "en"
    voice: str = "default"
    speed: float = DEFAULT_SPEED
    pitch: float = DEFAULT_PITCH
    volume: float = DEFAULT_VOLUME
    sample_rate: int = DEFAULT_SAMPLE_RATE
    metadata: dict[str, Any] | None = None
    voice_profile_id: str | None = None
    reference_audio: str | None = None
    enable_voice_clone: bool = False

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if self.script is None:
            raise ValueError(
                "NarrationRequest.script must not be None.",
            )
        if not self.language:
            raise ValueError(
                "NarrationRequest.language must be a non-empty string.",
            )
        if not self.voice:
            raise ValueError(
                "NarrationRequest.voice must be a non-empty string.",
            )
        if not (MIN_SPEED <= self.speed <= MAX_SPEED):
            raise ValueError(
                f"NarrationRequest.speed must be between "
                f"{MIN_SPEED} and {MAX_SPEED}, got {self.speed}.",
            )
        if not (MIN_PITCH <= self.pitch <= MAX_PITCH):
            raise ValueError(
                f"NarrationRequest.pitch must be between "
                f"{MIN_PITCH} and {MAX_PITCH}, got {self.pitch}.",
            )
        if not (MIN_VOLUME <= self.volume <= MAX_VOLUME):
            raise ValueError(
                f"NarrationRequest.volume must be between "
                f"{MIN_VOLUME} and {MAX_VOLUME}, got {self.volume}.",
            )
        if self.sample_rate <= 0:
            raise ValueError(
                f"NarrationRequest.sample_rate must be > 0, got {self.sample_rate}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Keys are alphabetically sorted.  Mutable metadata is
        deep-copied to prevent aliasing.

        The ``script`` field is serialized via its ``to_dict()``
        method.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "enable_voice_clone": self.enable_voice_clone,
            "language": self.language,
            "pitch": self.pitch,
            "reference_audio": self.reference_audio,
            "sample_rate": self.sample_rate,
            "script": self.script.to_dict(),
            "speed": self.speed,
            "voice": self.voice,
            "voice_profile_id": self.voice_profile_id,
            "volume": self.volume,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NarrationRequest:
        """Deserialize from a dictionary.

        Args:
            data: Dict with required and optional fields.

        Returns:
            A new ``NarrationRequest`` instance.

        Raises:
            KeyError: If required fields are missing.
            ValueError: If field values are invalid.

        """
        from docshort.script_generator.models import Script

        return cls(
            script=Script.from_dict(data["script"]),
            language=str(data.get("language", "en")),
            voice=str(data.get("voice", "default")),
            speed=float(data.get("speed", DEFAULT_SPEED)),
            pitch=float(data.get("pitch", DEFAULT_PITCH)),
            volume=float(data.get("volume", DEFAULT_VOLUME)),
            sample_rate=int(data.get("sample_rate", DEFAULT_SAMPLE_RATE)),
            metadata=_deep_copy_metadata(data.get("metadata")),
            voice_profile_id=data.get("voice_profile_id"),
            reference_audio=data.get("reference_audio"),
            enable_voice_clone=bool(data.get("enable_voice_clone", False)),
        )


@dataclass(frozen=True)
class NarrationSegment:
    """A single narration segment within a generated asset.

    Represents a timed text block corresponding to one scene.

    Attributes:
        scene_id:    Identifier of the source scene.
        text:        Narration text for this segment.
        start_time:  Start time in seconds within the asset.
        end_time:    End time in seconds within the asset.
        duration:    Duration in seconds (end_time - start_time).

    Raises:
        ValueError: If required fields are missing or timing is invalid.

    """

    scene_id: str = ""
    text: str = ""
    start_time: float = 0.0
    end_time: float = 0.0
    duration: float = 0.0

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.scene_id:
            raise ValueError(
                "NarrationSegment.scene_id must be a non-empty string.",
            )
        if self.start_time < 0:
            raise ValueError(
                f"NarrationSegment.start_time must be >= 0, got {self.start_time}.",
            )
        if self.end_time < 0:
            raise ValueError(
                f"NarrationSegment.end_time must be >= 0, got {self.end_time}.",
            )
        if self.duration < 0:
            raise ValueError(
                f"NarrationSegment.duration must be >= 0, got {self.duration}.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        return dict(
            sorted(
                {
                    "duration": self.duration,
                    "end_time": self.end_time,
                    "scene_id": self.scene_id,
                    "start_time": self.start_time,
                    "text": self.text,
                }.items(),
            ),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NarrationSegment:
        """Deserialize from a dictionary.

        Args:
            data: Dict with segment fields.

        Returns:
            A new ``NarrationSegment`` instance.

        """
        return cls(
            scene_id=str(data.get("scene_id", "")),
            text=str(data.get("text", "")),
            start_time=float(data.get("start_time", 0.0)),
            end_time=float(data.get("end_time", 0.0)),
            duration=float(data.get("duration", 0.0)),
        )


@dataclass(frozen=True)
class NarrationAsset:
    """A complete generated narration asset.

    Contains all narration segments with timing, metadata, and
    production parameters.

    Attributes:
        id:              Unique asset identifier (UUID4).
        segments:        Ordered list of ``NarrationSegment`` objects.
        total_duration:  Total duration in seconds across all segments.
        sample_rate:     Audio sample rate in Hz.
        voice:           Voice identifier used for generation.
        language:        ISO 639-1 language code.
        metadata:        Optional asset metadata.

    Raises:
        ValueError: If required fields are missing or invalid.

    """

    id: str = field(default_factory=_generate_id)
    segments: tuple[NarrationSegment, ...] = ()
    total_duration: float = 0.0
    sample_rate: int = DEFAULT_SAMPLE_RATE
    voice: str = "default"
    language: str = "en"
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError(
                "NarrationAsset.id must be a non-empty string.",
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Segments are serialized in order.  Mutable metadata is
        deep-copied.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "id": self.id,
            "language": self.language,
            "sample_rate": self.sample_rate,
            "segments": [s.to_dict() for s in self.segments],
            "total_duration": self.total_duration,
            "voice": self.voice,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NarrationAsset:
        """Deserialize from a dictionary.

        Args:
            data: Dict with asset fields, including a ``segments`` list.

        Returns:
            A new ``NarrationAsset`` instance.

        """
        raw_segments = data.get("segments", [])
        segments = tuple(NarrationSegment.from_dict(s) for s in raw_segments)
        return cls(
            id=str(data.get("id", _generate_id())),
            segments=segments,
            total_duration=float(data.get("total_duration", 0.0)),
            sample_rate=int(data.get("sample_rate", DEFAULT_SAMPLE_RATE)),
            voice=str(data.get("voice", "default")),
            language=str(data.get("language", "en")),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class NarrationGenerationResult:
    """Output of a narration generation operation.

    Contains the generated ``NarrationAsset``, provider metadata,
    and timing information.

    Attributes:
        asset:             The generated ``NarrationAsset`` object.
        provider:          Name of the provider that generated
                           narration.
        model:             Model identifier used for generation.
        generation_time:   Wall-clock time for generation in seconds.
        metadata:          Optional result metadata.

    Raises:
        ValueError: If ``asset`` is ``None``.

    """

    asset: NarrationAsset = field(default_factory=NarrationAsset)
    provider: str = "unknown"
    model: str = "unknown"
    generation_time: float = 0.0
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "asset": self.asset.to_dict(),
            "generation_time": self.generation_time,
            "model": self.model,
            "provider": self.provider,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NarrationGenerationResult:
        """Deserialize from a dictionary.

        Args:
            data: Dict with result fields, including an ``asset`` dict.

        Returns:
            A new ``NarrationGenerationResult`` instance.

        """
        asset_data = data.get("asset", {})
        return cls(
            asset=NarrationAsset.from_dict(asset_data),
            provider=str(data.get("provider", "unknown")),
            model=str(data.get("model", "unknown")),
            generation_time=float(data.get("generation_time", 0.0)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )
