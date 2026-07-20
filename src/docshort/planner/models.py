"""Scene Planner planning data models.

This module defines the Scene Planner's own planning models. These
represent the structured output of scene planning -- dividing a Script
into scenes with precise timing, visual assignments, camera motion,
effects, and narrative flow.

Models:

    - CameraPlan      -- virtual camera motion specification
    - EffectPlan      -- visual effect specification
    - WordTiming      -- word-level timing for captions
    - NarrationPlan   -- narration text and voice configuration
    - SubtitlePlan    -- subtitle/caption segment specification
    - TransitionPlan  -- transition between scenes
    - ShotPlan        -- single visual shot within a scene
    - ScenePlan       -- single logical scene
    - StoryPlan       -- complete story structure
    - ScenePlanRequest -- input request for scene planning

All models are frozen (immutable) and support equality comparison.
Every model implements to_dict() and from_dict() for deterministic
round-trip serialization.

Architecture:
    Scene Planner owns: Script -> StoryPlan.
    The StoryPlan produced here is consumed by the Timeline Generator.
    No Timeline Generator, Renderer, CLI, Workflow, Cache, or AI
    provider imports are allowed in this module.

Constants:

    - VALID_CAMERA_MOTIONS  -- accepted camera motion presets
    - VALID_EFFECT_TYPES    -- accepted effect type names
    - VALID_TRANSITION_TYPES -- accepted AITL transition types
    - VALID_SUBTITLE_PLAYBACK_BEHAVIORS -- accepted playback modes
    - VALID_EASING_FUNCTIONS -- accepted easing curve names
    - VALID_ASSET_TYPES     -- accepted asset type values
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VALID_CAMERA_MOTIONS: tuple[str, ...] = (
    "static",
    "ken-burns-slow-in",
    "ken-burns-slow-out",
    "ken-burns-slow-in-out",
    "pan-left",
    "pan-right",
    "pan-up",
    "pan-down",
    "zoom-in",
    "zoom-out",
    "dolly-in",
    "dolly-out",
    "custom",
)
"""Accepted camera motion preset names for ``CameraPlan.motion_preset``."""

VALID_EFFECT_TYPES: tuple[str, ...] = (
    "drop-shadow",
    "glow",
    "blur",
    "color-grade",
    "chroma-key",
    "vignette",
    "film-grain",
)
"""Accepted effect type names for ``EffectPlan.effect_type``."""

VALID_TRANSITION_TYPES: tuple[str, ...] = (
    "crossfade",
    "fade-to-black",
    "fade-from-black",
    "dip-to-black",
    "push-left",
    "push-right",
    "push-up",
    "push-down",
    "wipe-left",
    "wipe-right",
    "zoom-in",
    "zoom-out",
    "slide-left",
    "slide-right",
    "luma-wipe",
    "custom",
)
"""The 16 AITL transition types accepted by the Scene Planner."""

VALID_SUBTITLE_PLAYBACK_BEHAVIORS: tuple[str, ...] = (
    "pop-on",
    "karaoke",
    "typewriter",
    "fade-in-out",
)
"""Accepted playback behavior values for ``SubtitlePlan``."""

VALID_EASING_FUNCTIONS: tuple[str, ...] = (
    "linear",
    "ease-in",
    "ease-out",
    "ease-in-out",
    "cubic-in",
    "cubic-out",
    "cubic-in-out",
    "quadratic-in",
    "quadratic-out",
    "quadratic-in-out",
)
"""Accepted easing function names for ``CameraPlan.easing``."""

VALID_ASSET_TYPES: tuple[str, ...] = (
    "image",
    "video",
    "audio",
    "music",
)
"""Accepted asset type values for shot and narration asset hints."""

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


def _deep_copy_list(items: list[Any]) -> list[Any]:
    """Return a deep copy of a list.

    Ensures callers cannot mutate internal state through shared
    references.

    """
    return copy.deepcopy(items)


# ---------------------------------------------------------------------------
# Planning models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CameraPlan:
    """Virtual camera motion specification for a shot.

    Defines the camera motion type, easing, and positional parameters.
    The camera operates in a normalized coordinate space where
    ``(0.0, 0.0)`` is the top-left corner and ``(1.0, 1.0)`` is the
    bottom-right corner.

    Attributes:
        motion_preset:  Camera motion preset name. Must be one of
                        ``VALID_CAMERA_MOTIONS``.
        easing:         Easing function name. Must be one of
                        ``VALID_EASING_FUNCTIONS``.
        zoom_start:     Starting zoom level. Must be > 0.
        zoom_end:       Ending zoom level. Must be > 0.
        pan_start_x:    Starting horizontal position (0.0--1.0).
        pan_start_y:    Starting vertical position (0.0--1.0).
        pan_end_x:      Ending horizontal position (0.0--1.0).
        pan_end_y:      Ending vertical position (0.0--1.0).
        metadata:       Optional metadata.

    Raises:
        ValueError: If camera parameters are invalid.

    """

    motion_preset: str = "static"
    easing: str = "linear"
    zoom_start: float = 1.0
    zoom_end: float = 1.0
    pan_start_x: float = 0.5
    pan_start_y: float = 0.5
    pan_end_x: float = 0.5
    pan_end_y: float = 0.5
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if self.motion_preset not in VALID_CAMERA_MOTIONS:
            msg = (
                f"CameraPlan.motion_preset must be one of "
                f"{VALID_CAMERA_MOTIONS!r}, got {self.motion_preset!r}."
            )
            raise ValueError(msg)
        if self.easing not in VALID_EASING_FUNCTIONS:
            msg = (
                f"CameraPlan.easing must be one of {VALID_EASING_FUNCTIONS!r}, got {self.easing!r}."
            )
            raise ValueError(msg)
        if self.zoom_start <= 0:
            msg = f"CameraPlan.zoom_start must be > 0, got {self.zoom_start}."
            raise ValueError(msg)
        if self.zoom_end <= 0:
            msg = f"CameraPlan.zoom_end must be > 0, got {self.zoom_end}."
            raise ValueError(msg)
        for attr_name in ("pan_start_x", "pan_start_y", "pan_end_x", "pan_end_y"):
            val: float = getattr(self, attr_name)
            if not (0.0 <= val <= 1.0):
                msg = f"CameraPlan.{attr_name} must be in [0.0, 1.0], got {val}."
                raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Keys are alphabetically sorted.  Mutable metadata is
        deep-copied to prevent aliasing.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "easing": self.easing,
            "motion_preset": self.motion_preset,
            "pan_end_x": self.pan_end_x,
            "pan_end_y": self.pan_end_y,
            "pan_start_x": self.pan_start_x,
            "pan_start_y": self.pan_start_y,
            "zoom_end": self.zoom_end,
            "zoom_start": self.zoom_start,
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CameraPlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with camera plan fields.

        Returns:
            A new ``CameraPlan`` instance.

        """
        return cls(
            motion_preset=str(data.get("motion_preset", "static")),
            easing=str(data.get("easing", "linear")),
            zoom_start=float(data.get("zoom_start", 1.0)),
            zoom_end=float(data.get("zoom_end", 1.0)),
            pan_start_x=float(data.get("pan_start_x", 0.5)),
            pan_start_y=float(data.get("pan_start_y", 0.5)),
            pan_end_x=float(data.get("pan_end_x", 0.5)),
            pan_end_y=float(data.get("pan_end_y", 0.5)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class EffectPlan:
    """Visual effect specification for a shot.

    Defines the effect type and its parameters. Effects are applied
    in the order they appear in the shot's effect list.

    Attributes:
        effect_type:  Effect type name. Must be one of
                      ``VALID_EFFECT_TYPES``.
        parameters:   Effect-specific parameters (e.g., blur radius,
                      shadow offset, color grade settings).
        intensity:    Effect intensity multiplier. Must be in
                      [0.0, 2.0].  ``1.0`` is default (full effect).
        metadata:     Optional metadata.

    Raises:
        ValueError: If effect parameters are invalid.

    """

    effect_type: str = field()
    parameters: dict[str, Any] = field(default_factory=dict)
    intensity: float = 1.0
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if self.effect_type not in VALID_EFFECT_TYPES:
            msg = (
                f"EffectPlan.effect_type must be one of "
                f"{VALID_EFFECT_TYPES!r}, got {self.effect_type!r}."
            )
            raise ValueError(msg)
        if self.intensity < 0.0 or self.intensity > 2.0:
            msg = f"EffectPlan.intensity must be in [0.0, 2.0], got {self.intensity}."
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Keys are alphabetically sorted.  Mutable fields are
        deep-copied to prevent aliasing.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "effect_type": self.effect_type,
            "intensity": self.intensity,
            "parameters": _deep_copy_metadata(self.parameters) or {},
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EffectPlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with effect plan fields.

        Returns:
            A new ``EffectPlan`` instance.

        """
        return cls(
            effect_type=str(data["effect_type"]),
            parameters=_deep_copy_metadata(data.get("parameters")) or {},
            intensity=float(data.get("intensity", 1.0)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class WordTiming:
    """Timing data for a single word in narration.

    Used for animated caption synchronization.

    Attributes:
        word:          The word text.
        start_seconds: Start time in seconds relative to narration start.
                       Must be >= 0.
        end_seconds:   End time in seconds relative to narration start.
                       Must be > ``start_seconds``.

    Raises:
        ValueError: If timing values are invalid.

    """

    word: str = field()
    start_seconds: float = field()
    end_seconds: float = field()

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if self.start_seconds < 0:
            msg = f"WordTiming.start_seconds must be >= 0, got {self.start_seconds}."
            raise ValueError(msg)
        if self.end_seconds <= self.start_seconds:
            msg = (
                f"WordTiming.end_seconds must be > start_seconds "
                f"({self.start_seconds}), got {self.end_seconds}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        return dict(
            sorted(
                {
                    "end_seconds": self.end_seconds,
                    "start_seconds": self.start_seconds,
                    "word": self.word,
                }.items()
            )
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WordTiming:
        """Deserialize from a dictionary.

        Args:
            data: Dict with word timing fields.

        Returns:
            A new ``WordTiming`` instance.

        """
        return cls(
            word=str(data["word"]),
            start_seconds=float(data["start_seconds"]),
            end_seconds=float(data["end_seconds"]),
        )


@dataclass(frozen=True)
class NarrationPlan:
    """Narration configuration for a scene.

    Contains the narration text and voice settings. The audio asset
    is not yet resolved at this stage -- only voice identity and
    volume are specified.

    Attributes:
        text:       Narration text for this scene. Must be non-empty.
        voice_id:   Optional voice identifier for TTS generation.
        volume:     Narration volume multiplier. Must be in [0.0, 2.0].
        metadata:   Optional metadata.

    Raises:
        ValueError: If narration parameters are invalid.

    """

    text: str = field()
    voice_id: str | None = None
    volume: float = 1.0
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.text:
            raise ValueError("NarrationPlan.text must be a non-empty string.")
        if self.volume < 0.0 or self.volume > 2.0:
            msg = f"NarrationPlan.volume must be in [0.0, 2.0], got {self.volume}."
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "text": self.text,
            "volume": self.volume,
        }
        if self.voice_id is not None:
            d["voice_id"] = self.voice_id
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NarrationPlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with narration plan fields.

        Returns:
            A new ``NarrationPlan`` instance.

        """
        return cls(
            text=str(data["text"]),
            voice_id=data.get("voice_id"),
            volume=float(data.get("volume", 1.0)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class SubtitlePlan:
    """Subtitle or caption segment for a scene.

    Defines the text content, timing, and display style for a
    single subtitle/caption segment.

    Attributes:
        id:                Stable subtitle identifier. Must be unique
                           within the ScenePlan.
        text:              Subtitle text content.
        start_seconds:     Start time in seconds relative to scene start.
                           Must be >= 0.
        end_seconds:       End time in seconds relative to scene start.
                           Must be > ``start_seconds``.
        style:             Subtitle style preset name.
        playback_behavior: Playback behavior.
        word_timings:      Optional word-level timing for animated
                           highlighting.
        metadata:          Optional metadata.

    Raises:
        ValueError: If subtitle parameters are invalid.

    """

    id: str = field()
    text: str = field()
    start_seconds: float = field()
    end_seconds: float = field()
    style: str = "default"
    playback_behavior: str = "pop-on"
    word_timings: list[WordTiming] = field(default_factory=list)
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("SubtitlePlan.id must be a non-empty string.")
        if not self.text:
            raise ValueError("SubtitlePlan.text must be a non-empty string.")
        if self.start_seconds < 0:
            msg = f"SubtitlePlan.start_seconds must be >= 0, got {self.start_seconds}."
            raise ValueError(msg)
        if self.end_seconds <= self.start_seconds:
            msg = (
                f"SubtitlePlan.end_seconds must be > start_seconds "
                f"({self.start_seconds}), got {self.end_seconds}."
            )
            raise ValueError(msg)
        if self.playback_behavior not in VALID_SUBTITLE_PLAYBACK_BEHAVIORS:
            msg = (
                f"SubtitlePlan.playback_behavior must be one of "
                f"{VALID_SUBTITLE_PLAYBACK_BEHAVIORS!r}, "
                f"got {self.playback_behavior!r}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "end_seconds": self.end_seconds,
            "id": self.id,
            "playback_behavior": self.playback_behavior,
            "start_seconds": self.start_seconds,
            "style": self.style,
            "text": self.text,
            "word_timings": [wt.to_dict() for wt in self.word_timings],
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubtitlePlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with subtitle plan fields.

        Returns:
            A new ``SubtitlePlan`` instance.

        """
        word_timings_data = data.get("word_timings", [])
        return cls(
            id=str(data["id"]),
            text=str(data["text"]),
            start_seconds=float(data["start_seconds"]),
            end_seconds=float(data["end_seconds"]),
            style=str(data.get("style", "default")),
            playback_behavior=str(data.get("playback_behavior", "pop-on")),
            word_timings=[WordTiming.from_dict(wt) for wt in word_timings_data],
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class TransitionPlan:
    """Transition requirement between scenes.

    Defines the type, duration, and direction of a transition.

    Attributes:
        transition_type:   Transition type name. Must be one of the 16
                           AITL transition types.
        duration_seconds:  Transition duration in seconds. Must be >= 0.
        direction:         Transition direction.
        parameters:        Optional transition-specific parameters.

    Raises:
        ValueError: If transition parameters are invalid.

    """

    transition_type: str = "crossfade"
    duration_seconds: float = 0.5
    direction: str = "in-out"
    parameters: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if self.transition_type not in VALID_TRANSITION_TYPES:
            msg = (
                f"TransitionPlan.transition_type must be one of "
                f"{VALID_TRANSITION_TYPES!r}, got {self.transition_type!r}."
            )
            raise ValueError(msg)
        if self.duration_seconds < 0:
            msg = f"TransitionPlan.duration_seconds must be >= 0, got {self.duration_seconds}."
            raise ValueError(msg)
        if self.direction not in ("in-out", "in", "out"):
            msg = (
                f"TransitionPlan.direction must be one of "
                f"('in-out', 'in', 'out'), got {self.direction!r}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "direction": self.direction,
            "duration_seconds": self.duration_seconds,
            "transition_type": self.transition_type,
        }
        if self.parameters is not None:
            d["parameters"] = _deep_copy_metadata(self.parameters) or {}
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TransitionPlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with transition plan fields.

        Returns:
            A new ``TransitionPlan`` instance.

        """
        params = data.get("parameters")
        return cls(
            transition_type=str(data.get("transition_type", "crossfade")),
            duration_seconds=float(data.get("duration_seconds", 0.5)),
            direction=str(data.get("direction", "in-out")),
            parameters=_deep_copy_metadata(params) if params is not None else None,
        )


@dataclass(frozen=True)
class ShotPlan:
    """One visual shot within a scene.

    Defines the visual content, duration, camera motion, effects,
    and asset hints for a single shot.

    Attributes:
        id:                  Stable shot identifier. Must be unique
                             within the ScenePlan.
        duration_seconds:    Target duration in seconds. Must be > 0.
        visual_description:  Description of what the viewer should see.
        asset_hint:          Optional hint for asset search (e.g.,
                             search query or keywords).
        asset_type:          Optional expected asset type.
        camera:              Optional camera motion specification.
        effects:             List of effect specifications.
        metadata:            Optional metadata.

    Raises:
        ValueError: If shot parameters are invalid.

    """

    id: str = field()
    duration_seconds: float = field()
    visual_description: str = ""
    asset_hint: str | None = None
    asset_type: str | None = None
    camera: CameraPlan | None = None
    effects: list[EffectPlan] = field(default_factory=list)
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("ShotPlan.id must be a non-empty string.")
        if self.duration_seconds <= 0:
            msg = f"ShotPlan.duration_seconds must be > 0, got {self.duration_seconds}."
            raise ValueError(msg)
        if self.asset_type is not None and self.asset_type not in VALID_ASSET_TYPES:
            msg = (
                f"ShotPlan.asset_type must be one of "
                f"{VALID_ASSET_TYPES!r}, got {self.asset_type!r}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "duration_seconds": self.duration_seconds,
            "effects": [e.to_dict() for e in self.effects],
            "id": self.id,
            "visual_description": self.visual_description,
        }
        if self.asset_hint is not None:
            d["asset_hint"] = self.asset_hint
        if self.asset_type is not None:
            d["asset_type"] = self.asset_type
        if self.camera is not None:
            d["camera"] = self.camera.to_dict()
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ShotPlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with shot plan fields.

        Returns:
            A new ``ShotPlan`` instance.

        """
        camera_data = data.get("camera")
        effects_data = data.get("effects", [])
        return cls(
            id=str(data["id"]),
            duration_seconds=float(data["duration_seconds"]),
            visual_description=str(data.get("visual_description", "")),
            asset_hint=data.get("asset_hint"),
            asset_type=data.get("asset_type"),
            camera=CameraPlan.from_dict(camera_data) if camera_data is not None else None,
            effects=[EffectPlan.from_dict(e) for e in effects_data],
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class ScenePlan:
    """One logical scene in the documentary structure.

    Contains the shots, narration, subtitles, transitions, and timing
    targets for a single narrative beat.

    Attributes:
        id:                     Stable scene identifier. Must be unique
                                within the StoryPlan.
        name:                   Human-readable scene name.
        shot_plans:             Ordered list of visual shots in this scene.
        narration:              Optional narration for this scene.
        subtitle_plans:         Optional subtitle segments for this scene.
        transition_in:          Optional transition into this scene.
        transition_out:         Optional transition out of this scene.
        timing_target_seconds:  Optional target duration in seconds.
        metadata:               Optional scene metadata.

    Raises:
        ValueError: If scene parameters are invalid.

    """

    id: str = field()
    name: str = ""
    shot_plans: list[ShotPlan] = field(default_factory=list)
    narration: NarrationPlan | None = None
    subtitle_plans: list[SubtitlePlan] = field(default_factory=list)
    transition_in: TransitionPlan | None = None
    transition_out: TransitionPlan | None = None
    timing_target_seconds: float | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("ScenePlan.id must be a non-empty string.")
        if self.timing_target_seconds is not None and self.timing_target_seconds <= 0:
            msg = (
                f"ScenePlan.timing_target_seconds must be > 0 if set, "
                f"got {self.timing_target_seconds}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "shot_plans": [sp.to_dict() for sp in self.shot_plans],
            "subtitle_plans": [st.to_dict() for st in self.subtitle_plans],
        }
        if self.narration is not None:
            d["narration"] = self.narration.to_dict()
        if self.transition_in is not None:
            d["transition_in"] = self.transition_in.to_dict()
        if self.transition_out is not None:
            d["transition_out"] = self.transition_out.to_dict()
        if self.timing_target_seconds is not None:
            d["timing_target_seconds"] = self.timing_target_seconds
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScenePlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with scene plan fields.

        Returns:
            A new ``ScenePlan`` instance.

        """
        narration_data = data.get("narration")
        transition_in_data = data.get("transition_in")
        transition_out_data = data.get("transition_out")
        shots_data = data.get("shot_plans", [])
        subs_data = data.get("subtitle_plans", [])
        timing = data.get("timing_target_seconds")
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            shot_plans=[ShotPlan.from_dict(s) for s in shots_data],
            narration=(
                NarrationPlan.from_dict(narration_data) if narration_data is not None else None
            ),
            subtitle_plans=[SubtitlePlan.from_dict(st) for st in subs_data],
            transition_in=(
                TransitionPlan.from_dict(transition_in_data)
                if transition_in_data is not None
                else None
            ),
            transition_out=(
                TransitionPlan.from_dict(transition_out_data)
                if transition_out_data is not None
                else None
            ),
            timing_target_seconds=float(timing) if timing is not None else None,
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class StoryPlan:
    """Complete story structure for scene planning output.

    Contains an ordered list of scene plans representing the narrative
    flow of the documentary. This is the primary output of the
    Scene Planner and the input to the Timeline Generator.

    Attributes:
        scenes:                Ordered list of scene plans.
        title:                 Optional story title.
        target_duration_seconds: Optional target total duration.
        language:              ISO 639-1 language code.
        metadata:              Optional story metadata.

    """

    scenes: list[ScenePlan] = field(default_factory=list)
    title: str = ""
    target_duration_seconds: float | None = None
    language: str = "en"
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "language": self.language,
            "scenes": [sc.to_dict() for sc in self.scenes],
            "title": self.title,
        }
        if self.target_duration_seconds is not None:
            d["target_duration_seconds"] = self.target_duration_seconds
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StoryPlan:
        """Deserialize from a dictionary.

        Args:
            data: Dict with story plan fields.

        Returns:
            A new ``StoryPlan`` instance.

        """
        scenes_data = data.get("scenes", [])
        target = data.get("target_duration_seconds")
        return cls(
            scenes=[ScenePlan.from_dict(sc) for sc in scenes_data],
            title=str(data.get("title", "")),
            target_duration_seconds=float(target) if target is not None else None,
            language=str(data.get("language", "en")),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class ScenePlanRequest:
    """Input request for scene planning.

    Wraps the upstream Script data with scene-planner-specific
    configuration. The Scene Planner consumes this request and
    produces a StoryPlan.

    Attributes:
        script_id:               Script identifier from Script Generator.
        scenes:                  Raw scene data as list of dicts (each
                                 dict matches SceneScript.to_dict()).
        language:                ISO 639-1 language code.
        target_duration_seconds: Optional target total duration in seconds.
        tone:                    Script tone.
        metadata:                Optional request metadata.

    Raises:
        ValueError: If required fields are missing or invalid.

    """

    script_id: str = field()
    scenes: list[dict[str, Any]] = field(default_factory=list)
    language: str = "en"
    target_duration_seconds: float | None = None
    tone: str = "neutral"
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.script_id:
            raise ValueError("ScenePlanRequest.script_id must be a non-empty string.")
        if self.target_duration_seconds is not None and self.target_duration_seconds <= 0:
            msg = (
                f"ScenePlanRequest.target_duration_seconds must be > 0 "
                f"if set, got {self.target_duration_seconds}."
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "language": self.language,
            "scenes": _deep_copy_list(self.scenes),
            "script_id": self.script_id,
            "tone": self.tone,
        }
        if self.target_duration_seconds is not None:
            d["target_duration_seconds"] = self.target_duration_seconds
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScenePlanRequest:
        """Deserialize from a dictionary.

        Args:
            data: Dict with request fields.

        Returns:
            A new ``ScenePlanRequest`` instance.

        """
        target = data.get("target_duration_seconds")
        return cls(
            script_id=str(data["script_id"]),
            scenes=_deep_copy_list(data.get("scenes", [])),
            language=str(data.get("language", "en")),
            target_duration_seconds=float(target) if target is not None else None,
            tone=str(data.get("tone", "neutral")),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )


@dataclass(frozen=True)
class StoryPlanningResult:
    """Output of a scene planning operation.

    Contains the generated ``StoryPlan``, the original request,
    provider metadata, timing information, and the raw LLM response.

    Attributes:
        story_plan:          The generated ``StoryPlan`` object.
        request:             The original ``ScenePlanRequest``.
        raw_response:        The raw LLM response text.
        provider:            Name of the provider used.
        model:               Model identifier used for generation.
        generation_time_ms:  Wall-clock time for generation in
                             milliseconds.
        metadata:            Optional result metadata.

    Raises:
        ValueError: If ``story_plan`` is ``None``.

    """

    story_plan: StoryPlan = field()
    request: ScenePlanRequest = field()
    raw_response: str = ""
    provider: str = "unknown"
    model: str = "unknown"
    generation_time_ms: float = 0.0
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a deterministic dictionary.

        Returns:
            A dict suitable for JSON serialization.

        """
        d: dict[str, Any] = {
            "generation_time_ms": self.generation_time_ms,
            "model": self.model,
            "provider": self.provider,
            "raw_response": self.raw_response,
            "request": self.request.to_dict(),
            "story_plan": self.story_plan.to_dict(),
        }
        meta = _deep_copy_metadata(self.metadata)
        if meta is not None:
            d["metadata"] = meta
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StoryPlanningResult:
        """Deserialize from a dictionary.

        Args:
            data: Dict with result fields, including ``story_plan``
                and ``request`` dicts.

        Returns:
            A new ``StoryPlanningResult`` instance.

        """
        return cls(
            story_plan=StoryPlan.from_dict(data.get("story_plan", {})),
            request=ScenePlanRequest.from_dict(data.get("request", {})),
            raw_response=str(data.get("raw_response", "")),
            provider=str(data.get("provider", "unknown")),
            model=str(data.get("model", "unknown")),
            generation_time_ms=float(data.get("generation_time_ms", 0.0)),
            metadata=_deep_copy_metadata(data.get("metadata")),
        )
