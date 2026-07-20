"""Tests for Narration module data models.

This test file covers NarrationRequest, NarrationSegment,
NarrationAsset, and NarrationGenerationResult.

Sections:
    1.  Module structure
    2.  NarrationRequest construction
    3.  NarrationRequest validation
    4.  NarrationRequest immutability
    5.  NarrationRequest serialization
    6.  NarrationSegment construction
    7.  NarrationSegment validation
    8.  NarrationSegment immutability
    9.  NarrationSegment serialization
    10. NarrationAsset construction
    11. NarrationAsset immutability
    12. NarrationAsset serialization
    13. NarrationGenerationResult construction
    14. NarrationGenerationResult immutability
    15. NarrationGenerationResult serialization
    16. Deterministic serialization
    17. Object identity
    18. Docstrings
    19. Architecture boundaries
    20. Public API
"""

from __future__ import annotations

import ast
import copy
import json
import pathlib
from typing import Any, ClassVar

import pytest

from docshort.narration import (
    DEFAULT_PITCH,
    DEFAULT_SAMPLE_RATE,
    DEFAULT_SPEED,
    DEFAULT_VOLUME,
    MAX_PITCH,
    MAX_SPEED,
    MAX_VOLUME,
    MIN_PITCH,
    MIN_SPEED,
    MIN_VOLUME,
    VALID_SAMPLE_RATES,
    NarrationAsset,
    NarrationGenerationResult,
    NarrationRequest,
    NarrationSegment,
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


def _make_segment(
    scene_id: str = "scene-001",
    text: str = "Hello world.",
    start_time: float = 0.0,
    end_time: float = 2.5,
    duration: float = 2.5,
) -> NarrationSegment:
    """Create a minimal NarrationSegment."""
    return NarrationSegment(
        scene_id=scene_id,
        text=text,
        start_time=start_time,
        end_time=end_time,
        duration=duration,
    )


def _make_asset(
    num_segments: int = 2,
) -> NarrationAsset:
    """Create a minimal NarrationAsset."""
    segments = tuple(
        NarrationSegment(
            scene_id=f"scene-{i:03d}",
            text=f"Segment {i} text.",
            start_time=float(i * 5),
            end_time=float((i + 1) * 5),
            duration=5.0,
        )
        for i in range(num_segments)
    )
    return NarrationAsset(
        id="asset-001",
        segments=segments,
        total_duration=float(num_segments * 5),
        sample_rate=22050,
        voice="default",
        language="en",
    )


def _make_request(
    script: Script | None = None,
    **kwargs: Any,
) -> NarrationRequest:
    """Create a minimal NarrationRequest."""
    if script is None:
        script = _make_script()
    return NarrationRequest(script=script, **kwargs)


def _make_result(
    asset: NarrationAsset | None = None,
    **kwargs: Any,
) -> NarrationGenerationResult:
    """Create a minimal NarrationGenerationResult."""
    if asset is None:
        asset = _make_asset()
    return NarrationGenerationResult(asset=asset, **kwargs)


# ============================================================================
# Section 1: Module structure
# ============================================================================


class TestModuleStructure:
    """Verify narration package files exist."""

    _PACKAGE_DIR: ClassVar[str] = "src/docshort/narration"

    def test_package_exists(self) -> None:
        """Narration package directory exists."""
        assert pathlib.Path(self._PACKAGE_DIR).is_dir()

    def test_init_file_exists(self) -> None:
        """__init__.py exists."""
        assert pathlib.Path(self._PACKAGE_DIR, "__init__.py").is_file()

    def test_exceptions_file_exists(self) -> None:
        """exceptions.py exists."""
        assert pathlib.Path(self._PACKAGE_DIR, "exceptions.py").is_file()

    def test_models_file_exists(self) -> None:
        """models.py exists."""
        assert pathlib.Path(self._PACKAGE_DIR, "models.py").is_file()

    def test_validator_file_exists(self) -> None:
        """validator.py exists."""
        assert pathlib.Path(self._PACKAGE_DIR, "validator.py").is_file()

    def test_provider_file_exists(self) -> None:
        """provider.py exists."""
        assert pathlib.Path(self._PACKAGE_DIR, "provider.py").is_file()


# ============================================================================
# Section 2: NarrationRequest construction
# ============================================================================


class TestNarrationRequestConstruction:
    """Test NarrationRequest construction with valid inputs."""

    def test_basic_construction(self) -> None:
        """NarrationRequest constructs with all required fields."""
        req = _make_request()
        assert req.script is not None
        assert req.language == "en"
        assert req.voice == "default"

    def test_default_speed(self) -> None:
        """Default speed is 1.0."""
        req = _make_request()
        assert req.speed == 1.0

    def test_default_pitch(self) -> None:
        """Default pitch is 0.0."""
        req = _make_request()
        assert req.pitch == 0.0

    def test_default_volume(self) -> None:
        """Default volume is 1.0."""
        req = _make_request()
        assert req.volume == 1.0

    def test_default_sample_rate(self) -> None:
        """Default sample rate is 22050."""
        req = _make_request()
        assert req.sample_rate == 22050

    def test_default_metadata_is_none(self) -> None:
        """Default metadata is None."""
        req = _make_request()
        assert req.metadata is None

    def test_default_voice_profile_id_is_none(self) -> None:
        """Default voice_profile_id is None."""
        req = _make_request()
        assert req.voice_profile_id is None

    def test_default_reference_audio_is_none(self) -> None:
        """Default reference_audio is None."""
        req = _make_request()
        assert req.reference_audio is None

    def test_default_enable_voice_clone(self) -> None:
        """Default enable_voice_clone is False."""
        req = _make_request()
        assert req.enable_voice_clone is False

    def test_custom_fields(self) -> None:
        """NarrationRequest accepts all custom fields."""
        script = _make_script(num_scenes=3, language="fr")
        req = NarrationRequest(
            script=script,
            language="fr",
            voice="kore",
            speed=1.5,
            pitch=2.0,
            volume=0.8,
            sample_rate=44100,
            metadata={"key": "value"},
            voice_profile_id="profile-123",
            reference_audio="https://example.com/audio.wav",
            enable_voice_clone=True,
        )
        assert req.language == "fr"
        assert req.voice == "kore"
        assert req.speed == 1.5
        assert req.pitch == 2.0
        assert req.volume == 0.8
        assert req.sample_rate == 44100
        assert req.metadata == {"key": "value"}
        assert req.voice_profile_id == "profile-123"
        assert req.reference_audio == "https://example.com/audio.wav"
        assert req.enable_voice_clone is True

    def test_boundary_speed_min(self) -> None:
        """NarrationRequest accepts minimum speed."""
        req = _make_request(speed=MIN_SPEED)
        assert req.speed == MIN_SPEED

    def test_boundary_speed_max(self) -> None:
        """NarrationRequest accepts maximum speed."""
        req = _make_request(speed=MAX_SPEED)
        assert req.speed == MAX_SPEED

    def test_boundary_pitch_min(self) -> None:
        """NarrationRequest accepts minimum pitch."""
        req = _make_request(pitch=MIN_PITCH)
        assert req.pitch == MIN_PITCH

    def test_boundary_pitch_max(self) -> None:
        """NarrationRequest accepts maximum pitch."""
        req = _make_request(pitch=MAX_PITCH)
        assert req.pitch == MAX_PITCH

    def test_boundary_volume_min(self) -> None:
        """NarrationRequest accepts minimum volume."""
        req = _make_request(volume=MIN_VOLUME)
        assert req.volume == MIN_VOLUME

    def test_boundary_volume_max(self) -> None:
        """NarrationRequest accepts maximum volume."""
        req = _make_request(volume=MAX_VOLUME)
        assert req.volume == MAX_VOLUME


# ============================================================================
# Section 3: NarrationRequest validation
# ============================================================================


class TestNarrationRequestValidation:
    """Test NarrationRequest __post_init__ validation."""

    def test_none_script_raises(self) -> None:
        """NarrationRequest raises ValueError for None script."""
        with pytest.raises(ValueError, match="must not be None"):
            NarrationRequest(script=None)  # type: ignore[arg-type]

    def test_empty_language_raises(self) -> None:
        """NarrationRequest raises ValueError for empty language."""
        with pytest.raises(ValueError, match="language"):
            _make_request(language="")

    def test_empty_voice_raises(self) -> None:
        """NarrationRequest raises ValueError for empty voice."""
        with pytest.raises(ValueError, match="voice"):
            _make_request(voice="")

    def test_speed_too_low_raises(self) -> None:
        """NarrationRequest raises ValueError for speed < MIN_SPEED."""
        with pytest.raises(ValueError, match="speed"):
            _make_request(speed=0.0)

    def test_speed_too_high_raises(self) -> None:
        """NarrationRequest raises ValueError for speed > MAX_SPEED."""
        with pytest.raises(ValueError, match="speed"):
            _make_request(speed=4.0)

    def test_pitch_too_low_raises(self) -> None:
        """NarrationRequest raises ValueError for pitch < MIN_PITCH."""
        with pytest.raises(ValueError, match="pitch"):
            _make_request(pitch=-13.0)

    def test_pitch_too_high_raises(self) -> None:
        """NarrationRequest raises ValueError for pitch > MAX_PITCH."""
        with pytest.raises(ValueError, match="pitch"):
            _make_request(pitch=13.0)

    def test_volume_too_low_raises(self) -> None:
        """NarrationRequest raises ValueError for volume < MIN_VOLUME."""
        with pytest.raises(ValueError, match="volume"):
            _make_request(volume=-0.1)

    def test_volume_too_high_raises(self) -> None:
        """NarrationRequest raises ValueError for volume > MAX_VOLUME."""
        with pytest.raises(ValueError, match="volume"):
            _make_request(volume=3.0)

    def test_zero_sample_rate_raises(self) -> None:
        """NarrationRequest raises ValueError for sample_rate = 0."""
        with pytest.raises(ValueError, match="sample_rate"):
            _make_request(sample_rate=0)

    def test_negative_sample_rate_raises(self) -> None:
        """NarrationRequest raises ValueError for sample_rate < 0."""
        with pytest.raises(ValueError, match="sample_rate"):
            _make_request(sample_rate=-1)


# ============================================================================
# Section 4: NarrationRequest immutability
# ============================================================================


class TestNarrationRequestImmutability:
    """Test NarrationRequest frozen dataclass."""

    def test_frozen(self) -> None:
        """NarrationRequest rejects attribute assignment."""
        req = _make_request()
        with pytest.raises(AttributeError):
            req.language = "fr"  # type: ignore[misc]

    def test_frozen_speed(self) -> None:
        """NarrationRequest rejects speed assignment."""
        req = _make_request()
        with pytest.raises(AttributeError):
            req.speed = 2.0  # type: ignore[misc]

    def test_frozen_metadata(self) -> None:
        """NarrationRequest rejects metadata assignment."""
        req = _make_request()
        with pytest.raises(AttributeError):
            req.metadata = {}  # type: ignore[misc]


# ============================================================================
# Section 5: NarrationRequest serialization
# ============================================================================


class TestNarrationRequestSerialization:
    """Test NarrationRequest to_dict / from_dict."""

    def test_to_dict(self) -> None:
        """to_dict returns a dictionary with all fields."""
        req = _make_request()
        d = req.to_dict()
        assert "script" in d
        assert "language" in d
        assert "voice" in d
        assert "speed" in d
        assert "pitch" in d
        assert "volume" in d
        assert "sample_rate" in d

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns keys in sorted order."""
        req = _make_request()
        d = req.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_with_metadata(self) -> None:
        """to_dict includes metadata when present."""
        req = _make_request(metadata={"key": "value"})
        d = req.to_dict()
        assert d["metadata"] == {"key": "value"}

    def test_to_dict_without_metadata(self) -> None:
        """to_dict excludes metadata when None."""
        req = _make_request()
        d = req.to_dict()
        assert "metadata" not in d

    def test_from_dict(self) -> None:
        """from_dict reconstructs a NarrationRequest."""
        req = _make_request(
            voice="kore",
            speed=1.2,
            metadata={"test": True},
        )
        d = req.to_dict()
        req2 = NarrationRequest.from_dict(d)
        assert req2.voice == req.voice
        assert req2.speed == req.speed
        assert req2.language == req.language
        assert req2.metadata == req.metadata

    def test_round_trip(self) -> None:
        """to_dict -> from_dict produces equal object."""
        req = _make_request(
            speed=1.5,
            pitch=3.0,
            volume=0.9,
            metadata={"round_trip": True},
        )
        d = req.to_dict()
        req2 = NarrationRequest.from_dict(d)
        assert req.to_dict() == req2.to_dict()

    def test_metadata_deep_copied(self) -> None:
        """Metadata is deep-copied on serialization."""
        meta = {"nested": {"key": "value"}}
        req = _make_request(metadata=meta)
        d = req.to_dict()
        d["metadata"]["nested"]["key"] = "mutated"
        assert req.metadata["nested"]["key"] == "value"

    def test_to_dict_future_fields(self) -> None:
        """to_dict includes future-ready fields."""
        req = _make_request(
            voice_profile_id="vp-001",
            reference_audio="https://example.com/ref.wav",
            enable_voice_clone=True,
        )
        d = req.to_dict()
        assert d["voice_profile_id"] == "vp-001"
        assert d["reference_audio"] == "https://example.com/ref.wav"
        assert d["enable_voice_clone"] is True


# ============================================================================
# Section 6: NarrationSegment construction
# ============================================================================


class TestNarrationSegmentConstruction:
    """Test NarrationSegment construction with valid inputs."""

    def test_basic_construction(self) -> None:
        """NarrationSegment constructs with all fields."""
        seg = _make_segment()
        assert seg.scene_id == "scene-001"
        assert seg.text == "Hello world."
        assert seg.start_time == 0.0
        assert seg.end_time == 2.5
        assert seg.duration == 2.5

    def test_defaults_require_scene_id(self) -> None:
        """NarrationSegment() with empty defaults raises ValueError."""
        with pytest.raises(ValueError, match="scene_id"):
            NarrationSegment()


# ============================================================================
# Section 7: NarrationSegment validation
# ============================================================================


class TestNarrationSegmentValidation:
    """Test NarrationSegment __post_init__ validation."""

    def test_empty_scene_id_raises(self) -> None:
        """NarrationSegment raises ValueError for empty scene_id."""
        with pytest.raises(ValueError, match="scene_id"):
            NarrationSegment(scene_id="")

    def test_negative_start_time_raises(self) -> None:
        """NarrationSegment raises ValueError for negative start_time."""
        with pytest.raises(ValueError, match="start_time"):
            NarrationSegment(scene_id="s1", start_time=-1.0)

    def test_negative_end_time_raises(self) -> None:
        """NarrationSegment raises ValueError for negative end_time."""
        with pytest.raises(ValueError, match="end_time"):
            NarrationSegment(scene_id="s1", end_time=-1.0)

    def test_negative_duration_raises(self) -> None:
        """NarrationSegment raises ValueError for negative duration."""
        with pytest.raises(ValueError, match="duration"):
            NarrationSegment(scene_id="s1", duration=-1.0)


# ============================================================================
# Section 8: NarrationSegment immutability
# ============================================================================


class TestNarrationSegmentImmutability:
    """Test NarrationSegment frozen dataclass."""

    def test_frozen(self) -> None:
        """NarrationSegment rejects attribute assignment."""
        seg = _make_segment()
        with pytest.raises(AttributeError):
            seg.text = "new text"  # type: ignore[misc]


# ============================================================================
# Section 9: NarrationSegment serialization
# ============================================================================


class TestNarrationSegmentSerialization:
    """Test NarrationSegment to_dict / from_dict."""

    def test_to_dict(self) -> None:
        """to_dict returns all fields."""
        seg = _make_segment()
        d = seg.to_dict()
        assert d["scene_id"] == "scene-001"
        assert d["text"] == "Hello world."
        assert d["start_time"] == 0.0
        assert d["end_time"] == 2.5
        assert d["duration"] == 2.5

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns keys in sorted order."""
        seg = _make_segment()
        d = seg.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_from_dict(self) -> None:
        """from_dict reconstructs a NarrationSegment."""
        seg = _make_segment(text="Test text", duration=3.0)
        d = seg.to_dict()
        seg2 = NarrationSegment.from_dict(d)
        assert seg2.scene_id == seg.scene_id
        assert seg2.text == seg.text

    def test_round_trip(self) -> None:
        """to_dict -> from_dict produces equal object."""
        seg = _make_segment()
        d = seg.to_dict()
        seg2 = NarrationSegment.from_dict(d)
        assert seg.to_dict() == seg2.to_dict()


# ============================================================================
# Section 10: NarrationAsset construction
# ============================================================================


class TestNarrationAssetConstruction:
    """Test NarrationAsset construction with valid inputs."""

    def test_basic_construction(self) -> None:
        """NarrationAsset constructs with all fields."""
        asset = _make_asset()
        assert asset.id == "asset-001"
        assert len(asset.segments) == 2
        assert asset.total_duration == 10.0
        assert asset.sample_rate == 22050
        assert asset.voice == "default"
        assert asset.language == "en"

    def test_defaults(self) -> None:
        """NarrationAsset defaults are sensible."""
        asset = NarrationAsset()
        assert asset.id  # UUID generated
        assert asset.segments == ()
        assert asset.total_duration == 0.0
        assert asset.sample_rate == DEFAULT_SAMPLE_RATE
        assert asset.voice == "default"
        assert asset.language == "en"
        assert asset.metadata is None

    def test_segments_are_tuple(self) -> None:
        """Segments are stored as a tuple."""
        asset = _make_asset()
        assert isinstance(asset.segments, tuple)

    def test_empty_segments(self) -> None:
        """NarrationAsset accepts empty segments."""
        asset = NarrationAsset(segments=())
        assert len(asset.segments) == 0

    def test_unique_ids(self) -> None:
        """Auto-generated IDs are unique across instances."""
        a1 = NarrationAsset()
        a2 = NarrationAsset()
        assert a1.id != a2.id

    def test_empty_id_raises(self) -> None:
        """NarrationAsset raises ValueError for empty id."""
        with pytest.raises(ValueError, match="id"):
            NarrationAsset(id="")


# ============================================================================
# Section 11: NarrationAsset immutability
# ============================================================================


class TestNarrationAssetImmutability:
    """Test NarrationAsset frozen dataclass."""

    def test_frozen(self) -> None:
        """NarrationAsset rejects attribute assignment."""
        asset = _make_asset()
        with pytest.raises(AttributeError):
            asset.voice = "new_voice"  # type: ignore[misc]

    def test_frozen_segments(self) -> None:
        """NarrationAsset rejects segments assignment."""
        asset = _make_asset()
        with pytest.raises(AttributeError):
            asset.segments = ()  # type: ignore[misc]


# ============================================================================
# Section 12: NarrationAsset serialization
# ============================================================================


class TestNarrationAssetSerialization:
    """Test NarrationAsset to_dict / from_dict."""

    def test_to_dict(self) -> None:
        """to_dict returns all fields."""
        asset = _make_asset()
        d = asset.to_dict()
        assert "id" in d
        assert "segments" in d
        assert "total_duration" in d
        assert "sample_rate" in d
        assert "voice" in d
        assert "language" in d

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns keys in sorted order."""
        asset = _make_asset()
        d = asset.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_with_metadata(self) -> None:
        """to_dict includes metadata when present."""
        asset = _make_asset()
        asset_with_meta = NarrationAsset(
            id=asset.id,
            segments=asset.segments,
            total_duration=asset.total_duration,
            sample_rate=asset.sample_rate,
            voice=asset.voice,
            language=asset.language,
            metadata={"key": "value"},
        )
        d = asset_with_meta.to_dict()
        assert d["metadata"] == {"key": "value"}

    def test_to_dict_without_metadata(self) -> None:
        """to_dict excludes metadata when None."""
        asset = _make_asset()
        d = asset.to_dict()
        assert "metadata" not in d

    def test_from_dict(self) -> None:
        """from_dict reconstructs a NarrationAsset."""
        asset = _make_asset(num_segments=3)
        d = asset.to_dict()
        asset2 = NarrationAsset.from_dict(d)
        assert asset2.id == asset.id
        assert len(asset2.segments) == 3
        assert asset2.total_duration == asset.total_duration

    def test_round_trip(self) -> None:
        """to_dict -> from_dict produces equal object."""
        asset = _make_asset()
        d = asset.to_dict()
        asset2 = NarrationAsset.from_dict(d)
        assert asset.to_dict() == asset2.to_dict()

    def test_segments_round_trip(self) -> None:
        """Segments survive round-trip."""
        asset = _make_asset(num_segments=2)
        d = asset.to_dict()
        asset2 = NarrationAsset.from_dict(d)
        for s1, s2 in zip(asset.segments, asset2.segments, strict=False):
            assert s1.to_dict() == s2.to_dict()


# ============================================================================
# Section 13: NarrationGenerationResult construction
# ============================================================================


class TestNarrationGenerationResultConstruction:
    """Test NarrationGenerationResult construction."""

    def test_basic_construction(self) -> None:
        """NarrationGenerationResult constructs with asset."""
        result = _make_result()
        assert result.asset is not None
        assert result.provider == "unknown"
        assert result.model == "unknown"
        assert result.generation_time == 0.0
        assert result.metadata is None

    def test_defaults(self) -> None:
        """NarrationGenerationResult defaults are sensible."""
        result = NarrationGenerationResult()
        assert result.asset.id  # Auto-generated
        assert result.provider == "unknown"
        assert result.model == "unknown"
        assert result.generation_time == 0.0

    def test_custom_fields(self) -> None:
        """NarrationGenerationResult accepts all custom fields."""
        asset = _make_asset()
        result = NarrationGenerationResult(
            asset=asset,
            provider="kokoro",
            model="kokoro-v1",
            generation_time=1.5,
            metadata={"custom": True},
        )
        assert result.provider == "kokoro"
        assert result.model == "kokoro-v1"
        assert result.generation_time == 1.5
        assert result.metadata == {"custom": True}


# ============================================================================
# Section 14: NarrationGenerationResult immutability
# ============================================================================


class TestNarrationGenerationResultImmutability:
    """Test NarrationGenerationResult frozen dataclass."""

    def test_frozen(self) -> None:
        """NarrationGenerationResult rejects attribute assignment."""
        result = _make_result()
        with pytest.raises(AttributeError):
            result.provider = "new_provider"  # type: ignore[misc]


# ============================================================================
# Section 15: NarrationGenerationResult serialization
# ============================================================================


class TestNarrationGenerationResultSerialization:
    """Test NarrationGenerationResult to_dict / from_dict."""

    def test_to_dict(self) -> None:
        """to_dict returns all fields."""
        result = _make_result()
        d = result.to_dict()
        assert "asset" in d
        assert "provider" in d
        assert "model" in d
        assert "generation_time" in d

    def test_to_dict_sorted_keys(self) -> None:
        """to_dict returns keys in sorted order."""
        result = _make_result()
        d = result.to_dict()
        assert list(d.keys()) == sorted(d.keys())

    def test_to_dict_with_metadata(self) -> None:
        """to_dict includes metadata when present."""
        result = _make_result(metadata={"key": "value"})
        d = result.to_dict()
        assert d["metadata"] == {"key": "value"}

    def test_to_dict_without_metadata(self) -> None:
        """to_dict excludes metadata when None."""
        result = _make_result()
        d = result.to_dict()
        assert "metadata" not in d

    def test_from_dict(self) -> None:
        """from_dict reconstructs a NarrationGenerationResult."""
        result = _make_result(provider="edge-tts", model="edge-v1")
        d = result.to_dict()
        result2 = NarrationGenerationResult.from_dict(d)
        assert result2.provider == result.provider
        assert result2.model == result.model

    def test_round_trip(self) -> None:
        """to_dict -> from_dict produces equal object."""
        result = _make_result(provider="test", model="test-v1")
        d = result.to_dict()
        result2 = NarrationGenerationResult.from_dict(d)
        assert result.to_dict() == result2.to_dict()


# ============================================================================
# Section 16: Deterministic serialization
# ============================================================================


class TestDeterministicSerialization:
    """Verify serialization is deterministic."""

    def test_request_to_dict_deterministic(self) -> None:
        """Multiple to_dict calls produce identical output."""
        req = _make_request(speed=1.5, metadata={"key": "value"})
        d1 = req.to_dict()
        d2 = req.to_dict()
        assert d1 == d2

    def test_asset_to_dict_deterministic(self) -> None:
        """Multiple to_dict calls on asset produce identical output."""
        asset = _make_asset()
        d1 = asset.to_dict()
        d2 = asset.to_dict()
        assert d1 == d2

    def test_result_to_dict_deterministic(self) -> None:
        """Multiple to_dict calls on result produce identical output."""
        result = _make_result()
        d1 = result.to_dict()
        d2 = result.to_dict()
        assert d1 == d2

    def test_request_json_round_trip(self) -> None:
        """to_dict -> JSON encode/decode -> from_dict preserves data."""
        req = _make_request(speed=1.2, pitch=2.5)
        d = req.to_dict()
        json_str = json.dumps(d, sort_keys=True)
        d2 = json.loads(json_str)
        req2 = NarrationRequest.from_dict(d2)
        assert req.to_dict() == req2.to_dict()

    def test_asset_json_round_trip(self) -> None:
        """to_dict -> JSON encode/decode -> from_dict preserves data."""
        asset = _make_asset()
        d = asset.to_dict()
        json_str = json.dumps(d, sort_keys=True)
        d2 = json.loads(json_str)
        asset2 = NarrationAsset.from_dict(d2)
        assert asset.to_dict() == asset2.to_dict()


# ============================================================================
# Section 17: Object identity
# ============================================================================


class TestObjectIdentity:
    """Verify object identity protection."""

    def test_request_deep_copy(self) -> None:
        """Deep copy of request does not share metadata."""
        meta = {"nested": {"key": "value"}}
        req = _make_request(metadata=meta)
        req_copy = copy.deepcopy(req)
        # Metadata is frozen, so deep copy is independent
        assert req.to_dict() == req_copy.to_dict()

    def test_metadata_independence(self) -> None:
        """Metadata on to_dict is independent of original."""
        meta = {"nested": {"key": "value"}}
        req = _make_request(metadata=meta)
        d = req.to_dict()
        d["metadata"]["nested"]["key"] = "mutated"
        assert req.metadata["nested"]["key"] == "value"

    def test_asset_segments_is_tuple(self) -> None:
        """Asset segments is a tuple (immutable)."""
        asset = _make_asset()
        assert isinstance(asset.segments, tuple)

    def test_result_asset_identity(self) -> None:
        """Result stores the same asset object."""
        asset = _make_asset()
        result = _make_result(asset=asset)
        assert result.asset is asset


# ============================================================================
# Section 18: Docstrings
# ============================================================================


class TestDocstrings:
    """Verify modules have docstrings."""

    def test_exceptions_module_docstring(self) -> None:
        """exceptions.py has a module docstring."""
        import docshort.narration.exceptions as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 10

    def test_models_module_docstring(self) -> None:
        """models.py has a module docstring."""
        import docshort.narration.models as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 10

    def test_validator_module_docstring(self) -> None:
        """validator.py has a module docstring."""
        import docshort.narration.validator as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 10

    def test_provider_module_docstring(self) -> None:
        """provider.py has a module docstring."""
        import docshort.narration.provider as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 10

    def test_init_module_docstring(self) -> None:
        """__init__.py has a module docstring."""
        import docshort.narration as mod

        assert mod.__doc__ is not None
        assert len(mod.__doc__) > 10

    def test_narration_request_class_docstring(self) -> None:
        """NarrationRequest has a class docstring."""
        assert NarrationRequest.__doc__ is not None

    def test_narration_asset_class_docstring(self) -> None:
        """NarrationAsset has a class docstring."""
        assert NarrationAsset.__doc__ is not None


# ============================================================================
# Section 19: Architecture boundaries
# ============================================================================


class TestArchitectureBoundaries:
    """Verify no forbidden imports in narration module."""

    _FORBIDDEN_IMPORTS: ClassVar[list[str]] = [
        "openai",
        "google",
        "anthropic",
        "ollama",
        "edge_tts",
        "kokoro",
        "xtts",
        "piper",
        "renderer",
        "timeline",
        "workflow",
        "cache",
        "director",
        "httpx",
        "aiohttp",
        "requests",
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

    @pytest.mark.parametrize(
        "module_file",
        [
            "src/docshort/narration/__init__.py",
            "src/docshort/narration/exceptions.py",
            "src/docshort/narration/models.py",
            "src/docshort/narration/validator.py",
            "src/docshort/narration/provider.py",
        ],
    )
    def test_no_forbidden_imports(self, module_file: str) -> None:
        """Module does not import forbidden packages."""
        imports = self._get_imports_from_file(module_file)
        top_level_imports = [imp.split(".")[0] for imp in imports]
        for forbidden in self._FORBIDDEN_IMPORTS:
            assert forbidden not in top_level_imports, (
                f"{module_file} imports forbidden package '{forbidden}'"
            )

    def test_no_openai_import(self) -> None:
        """Narration package does not import openai."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        assert "openai" not in imports

    def test_no_httpx_import(self) -> None:
        """Narration package does not import httpx."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        assert "httpx" not in imports

    def test_no_requests_import(self) -> None:
        """Narration package does not import requests."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        assert "requests" not in imports

    def test_no_renderer_import(self) -> None:
        """Narration package does not import renderer."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        top_level = [i.split(".")[0] for i in imports]
        assert "renderer" not in top_level

    def test_no_workflow_import(self) -> None:
        """Narration package does not import workflow."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        top_level = [i.split(".")[0] for i in imports]
        assert "workflow" not in top_level

    def test_no_director_import(self) -> None:
        """Narration package does not import director."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        top_level = [i.split(".")[0] for i in imports]
        assert "director" not in top_level

    def test_no_cache_import(self) -> None:
        """Narration package does not import cache."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        top_level = [i.split(".")[0] for i in imports]
        assert "cache" not in top_level

    def test_no_hashlib_direct_use(self) -> None:
        """Narration package does not import hashlib."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        assert "hashlib" not in imports

    def test_no_async_import(self) -> None:
        """Narration package does not import asyncio."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        assert "asyncio" not in imports

    def test_no_threading_import(self) -> None:
        """Narration package does not import threading."""
        imports: list[str] = []
        for f in pathlib.Path("src/docshort/narration").glob("*.py"):
            imports.extend(self._get_imports_from_file(str(f)))
        assert "threading" not in imports

    def test_models_only_imports_script_generator(self) -> None:
        """models.py only imports from script_generator (for Script type)."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/models.py",
        )
        local_imports = [i for i in imports if i.startswith("docshort.")]
        allowed = {"docshort.script_generator.models"}
        for imp in local_imports:
            assert imp in allowed, f"models.py imports unexpected module '{imp}'"

    def test_validator_only_imports_narration_and_re(self) -> None:
        """validator.py only imports from narration and stdlib."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/validator.py",
        )
        local_imports = [i for i in imports if i.startswith("docshort.")]
        for imp in local_imports:
            assert imp.startswith("docshort.narration."), (
                f"validator.py imports unexpected module '{imp}'"
            )

    def test_provider_only_imports_narration(self) -> None:
        """provider.py only imports from narration."""
        imports = self._get_imports_from_file(
            "src/docshort/narration/provider.py",
        )
        local_imports = [i for i in imports if i.startswith("docshort.")]
        for imp in local_imports:
            assert imp.startswith("docshort.narration."), (
                f"provider.py imports unexpected module '{imp}'"
            )


# ============================================================================
# Section 20: Public API
# ============================================================================


class TestPublicAPI:
    """Verify public API exports are consistent."""

    def test_all_defined(self) -> None:
        """__all__ is defined in __init__.py."""
        from docshort.narration import __all__ as exports

        assert isinstance(exports, list)

    def test_all_is_list(self) -> None:
        """__all__ contains strings."""
        from docshort.narration import __all__ as exports

        for name in exports:
            assert isinstance(name, str)

    def test_all_contains_models(self) -> None:
        """__all__ contains model names."""
        from docshort.narration import __all__ as exports

        assert "NarrationRequest" in exports
        assert "NarrationSegment" in exports
        assert "NarrationAsset" in exports
        assert "NarrationGenerationResult" in exports

    def test_all_contains_exceptions(self) -> None:
        """__all__ contains exception names."""
        from docshort.narration import __all__ as exports

        assert "NarrationError" in exports
        assert "NarrationValidationError" in exports
        assert "NarrationProviderError" in exports
        assert "NarrationInternalError" in exports

    def test_all_contains_provider(self) -> None:
        """__all__ contains provider name."""
        from docshort.narration import __all__ as exports

        assert "NarrationProvider" in exports

    def test_all_contains_validator(self) -> None:
        """__all__ contains validator function."""
        from docshort.narration import __all__ as exports

        assert "validate_narration_request" in exports

    def test_all_contains_constants(self) -> None:
        """__all__ contains constant names."""
        from docshort.narration import __all__ as exports

        assert "DEFAULT_SPEED" in exports
        assert "DEFAULT_PITCH" in exports
        assert "DEFAULT_VOLUME" in exports
        assert "DEFAULT_SAMPLE_RATE" in exports
        assert "MIN_SPEED" in exports
        assert "MAX_SPEED" in exports

    def test_all_matches_imports(self) -> None:
        """All names in __all__ are importable."""
        from docshort import narration

        for name in narration.__all__:
            assert hasattr(narration, name), f"__all__ exports '{name}' but it is not importable"


# ---------------------------------------------------------------------------
# Helper: Script round-trip for NarrationRequest
# ---------------------------------------------------------------------------


class TestScriptRoundTrip:
    """NarrationRequest correctly round-trips Script objects."""

    def test_script_preserved_in_to_dict(self) -> None:
        """Script data is included in to_dict output."""
        script = _make_script(num_scenes=3)
        req = _make_request(script=script)
        d = req.to_dict()
        assert d["script"]["id"] == "script-001"
        assert len(d["script"]["scenes"]) == 3

    def test_script_round_trip(self) -> None:
        """Script survives to_dict/from_dict round-trip."""
        script = _make_script(num_scenes=2)
        req = _make_request(script=script)
        d = req.to_dict()
        req2 = NarrationRequest.from_dict(d)
        assert req2.script.id == script.id
        assert len(req2.script.scenes) == 2

    def test_script_scenes_preserved(self) -> None:
        """Scene data is preserved in round-trip."""
        script = _make_script(num_scenes=1)
        req = _make_request(script=script)
        d = req.to_dict()
        req2 = NarrationRequest.from_dict(d)
        scene = req2.script.scenes[0]
        assert scene.narration == "Narration text for scene 1."
        assert scene.visual_description == "Visual for scene 1."


# ---------------------------------------------------------------------------
# Helper: NarrationAsset segment details
# ---------------------------------------------------------------------------


class TestAssetSegmentDetails:
    """NarrationAsset segment interactions."""

    def test_segments_preserve_order(self) -> None:
        """Segments maintain their original order."""
        asset = _make_asset(num_segments=3)
        for i, seg in enumerate(asset.segments):
            assert seg.scene_id == f"scene-{i:03d}"

    def test_segments_immutable(self) -> None:
        """Asset segments tuple cannot be modified."""
        asset = _make_asset()
        with pytest.raises(AttributeError):
            asset.segments = ()  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Helper: Default constant values
# ---------------------------------------------------------------------------


class TestDefaultConstants:
    """Verify default constants are correct."""

    def test_default_speed_value(self) -> None:
        """DEFAULT_SPEED is 1.0."""
        assert DEFAULT_SPEED == 1.0

    def test_default_pitch_value(self) -> None:
        """DEFAULT_PITCH is 0.0."""
        assert DEFAULT_PITCH == 0.0

    def test_default_volume_value(self) -> None:
        """DEFAULT_VOLUME is 1.0."""
        assert DEFAULT_VOLUME == 1.0

    def test_default_sample_rate_value(self) -> None:
        """DEFAULT_SAMPLE_RATE is 22050."""
        assert DEFAULT_SAMPLE_RATE == 22050

    def test_min_speed_value(self) -> None:
        """MIN_SPEED is 0.1."""
        assert MIN_SPEED == 0.1

    def test_max_speed_value(self) -> None:
        """MAX_SPEED is 3.0."""
        assert MAX_SPEED == 3.0

    def test_valid_sample_rates(self) -> None:
        """VALID_SAMPLE_RATES contains standard rates."""
        assert 22050 in VALID_SAMPLE_RATES
        assert 44100 in VALID_SAMPLE_RATES
        assert 48000 in VALID_SAMPLE_RATES
