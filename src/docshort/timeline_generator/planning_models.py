"""Planning data models for the Timeline Generator.

This module implements the 9 planning data models defined in
TASK-013 §12. All models are frozen dataclasses to ensure
immutability during generation.

Planning models are the input to the Timeline Generator. They represent
structured data from upstream planning modules (Story Planner, Scene
Planner, etc.) and are consumed by the ``TimelineGenerator.generate()``
method.

Models:

    - ``AssetReference``    — reference to an asset in Asset Manager
    - ``WordTiming``        — word-level timing for animated captions
    - ``TransitionPlan``    — transition specification
    - ``NarrationPlan``     — narration timing and asset reference
    - ``MusicPlan``         — background music specification
    - ``SubtitlePlan``      — subtitle or caption segment
    - ``ShotPlan``          — single visual shot
    - ``ScenePlan``         — single scene definition
    - ``StoryPlan``         — complete story structure
    - ``ProjectPlan``       — project-wide configuration

All models are frozen (immutable) and support equality comparison.
Validation in ``__post_init__`` covers basic field constraints.
Structural validation (PG-001 through PG-014) is performed by the
``PlanningValidator`` component (Milestone 7).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VALID_FRAME_RATES: tuple[int, ...] = (24, 25, 30, 48, 50, 60)
"""Accepted frame rates for RationalTime tick rates."""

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
"""The 16 AITL transition types accepted by the Timeline Generator."""

VALID_ASSET_TYPES: tuple[str, ...] = ("image", "video", "audio", "music")
"""Accepted asset type values for ``AssetReference.asset_type``."""

VALID_SUBTITLE_PLAYBACK_BEHAVIORS: tuple[str, ...] = (
    "pop-on",
    "karaoke",
    "typewriter",
    "fade-in-out",
)
"""Accepted playback behavior values for ``SubtitlePlan``."""


# ---------------------------------------------------------------------------
# Planning data models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssetReference:
    """Reference to an asset managed by the Asset Manager.

    The Timeline Generator never owns, downloads, or manages assets.
    It only references them by ID and validates existence.

    Attributes:
        asset_id:    Unique asset identifier in the Asset Manager registry.
        asset_type:  Asset type: ``"image"``, ``"video"``, ``"audio"``,
                     ``"music"``.
        source_path: Optional resolved file path. If ``None``, the generator
                     validates that the ``asset_id`` exists but does not
                     resolve the path.
        metadata:    Optional asset metadata.

    Raises:
        ValueError: If ``asset_id`` is empty or ``asset_type`` is invalid.

    """

    asset_id: str = field()
    asset_type: str = field()
    source_path: str | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.asset_id:
            raise ValueError("AssetReference.asset_id must be a non-empty string.")
        if self.asset_type not in VALID_ASSET_TYPES:
            msg = (
                f"AssetReference.asset_type must be one of "
                f"{VALID_ASSET_TYPES!r}, got {self.asset_type!r}."
            )
            raise ValueError(msg)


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


@dataclass(frozen=True)
class TransitionPlan:
    """Transition requirement between scenes.

    Defines the type, duration, and direction of a transition.
    No creative decisions are made — this is a direct specification.

    Attributes:
        transition_type:   Transition type name. Must be one of the 16
                           AITL transition types.
        duration_seconds:  Transition duration in seconds. Must be >= 0.
        direction:         Transition direction: ``"in-out"``, ``"in"``,
                           ``"out"``.
        parameters:        Optional transition-specific parameters
                           (e.g., custom wipe shape).

    Raises:
        ValueError: If transition parameters are invalid.

    """

    transition_type: str = field()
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


@dataclass(frozen=True)
class NarrationPlan:
    """Narration timing and asset reference for a scene.

    Contains the narration text, audio asset reference, word-level
    timing data, and voice configuration.

    Attributes:
        text:          Narration text for this scene.
        asset:         Reference to the narration audio asset (WAV, MP3).
        word_timings:  Optional word-level timing data for animated captions.
                       Each entry maps a word to its start and end time.
        voice_id:      Optional voice identifier for metadata.
        volume:        Narration volume multiplier. Must be >= 0.0 and
                       <= 2.0.
        metadata:      Optional narration metadata.

    Raises:
        ValueError: If narration parameters are invalid.

    """

    text: str = field()
    asset: AssetReference = field()
    word_timings: list[WordTiming] = field(default_factory=list)
    voice_id: str | None = None
    volume: float = 1.0
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.text:
            raise ValueError("NarrationPlan.text must be a non-empty string.")
        if self.volume < 0.0 or self.volume > 2.0:
            msg = f"NarrationPlan.volume must be >= 0.0 and <= 2.0, got {self.volume}."
            raise ValueError(msg)


@dataclass(frozen=True)
class MusicPlan:
    """Background music specification for a scene.

    Contains the search query used to discover music plus playback
    settings.  The ``asset`` reference is populated by the Timeline
    Generator music step after a successful search and registration —
    it is ``None`` before that so callers can build plans without
    knowing the selected track.

    Attributes:
        query:     Music search query (e.g. ``"ambient piano"``).
        volume:    Music volume multiplier. Must be >= 0.0 and <= 1.0.
        fade_in:   Fade-in duration in seconds. Must be >= 0.0.
        fade_out:  Fade-out duration in seconds. Must be >= 0.0.
        duck:      When ``True``, the music is ducked under narration.
        asset:     Reference to the selected music asset. Set by the
                   music step after search; ``None`` before.
        metadata:  Optional music metadata.

    Raises:
        ValueError: If music parameters are invalid.

    """

    query: str = field()
    volume: float = 1.0
    fade_in: float = 0.5
    fade_out: float = 0.5
    duck: bool = True
    asset: AssetReference | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.query:
            raise ValueError("MusicPlan.query must be a non-empty string.")
        if self.volume < 0.0 or self.volume > 1.0:
            msg = f"MusicPlan.volume must be >= 0.0 and <= 1.0, got {self.volume}."
            raise ValueError(msg)
        if self.fade_in < 0.0:
            msg = f"MusicPlan.fade_in must be >= 0.0, got {self.fade_in}."
            raise ValueError(msg)
        if self.fade_out < 0.0:
            msg = f"MusicPlan.fade_out must be >= 0.0, got {self.fade_out}."
            raise ValueError(msg)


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
        style:             Subtitle style preset name (e.g., ``"default"``,
                           ``"emphasis"``, ``"title"``).
        word_timings:      Optional word-level timing for animated
                           highlighting.
        playback_behavior: Playback behavior: ``"pop-on"``, ``"karaoke"``,
                           ``"typewriter"``, ``"fade-in-out"``.
        metadata:          Optional subtitle metadata.

    Raises:
        ValueError: If subtitle parameters are invalid.

    """

    id: str = field()
    text: str = field()
    start_seconds: float = field()
    end_seconds: float = field()
    style: str = "default"
    word_timings: list[WordTiming] = field(default_factory=list)
    playback_behavior: str = "pop-on"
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


@dataclass(frozen=True)
class ShotPlan:
    """One visual shot within a scene.

    Defines the visual content, duration, effects, and camera
    instructions for a single shot.

    Attributes:
        id:                   Stable shot identifier. Must be unique
                              within the ScenePlan.
        duration_seconds:     Target duration in seconds. Must be > 0.
        asset:                Reference to the visual asset (image or
                              video). ``None`` for placeholder shots that
                              will use Gap segments.
        effects:              List of effect type names to apply (e.g.,
                              ``"drop-shadow"``, ``"blur"``).
        camera_motion_preset: Optional Ken Burns motion preset name (e.g.,
                              ``"ken-burns-slow-in"``).
        transform_overrides:  Optional transform overrides (position, scale,
                              rotation).
        metadata:             Optional shot metadata.

    Raises:
        ValueError: If shot parameters are invalid.

    """

    id: str = field()
    duration_seconds: float = field()
    asset: AssetReference | None = None
    effects: list[str] = field(default_factory=list)
    camera_motion_preset: str | None = None
    transform_overrides: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("ShotPlan.id must be a non-empty string.")
        if self.duration_seconds <= 0:
            msg = f"ShotPlan.duration_seconds must be > 0, got {self.duration_seconds}."
            raise ValueError(msg)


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
        music:                  Optional background music for this scene.
        subtitle_plans:         Optional subtitle segments for this scene.
        transition_in:          Optional transition into this scene (from
                                the previous scene).
        transition_out:         Optional transition out of this scene (to
                                the next scene).
        timing_target_seconds:  Optional target duration for this scene in
                                seconds. If set, the generator attempts to
                                match this duration.
        metadata:               Optional scene metadata preserved in the
                                generated Timeline.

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
    music: MusicPlan | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if not self.id:
            raise ValueError("ScenePlan.id must be a non-empty string.")


@dataclass(frozen=True)
class StoryPlan:
    """Complete story structure for timeline generation.

    Contains an ordered list of scene plans representing the narrative
    flow of the documentary. This is the primary input to ``generate()``.

    Attributes:
        scenes:                Ordered list of scene plans. Must contain
                               at least one scene.
        title:                 Optional story title for metadata.
        target_duration_seconds: Optional target total duration in seconds.
                               If set, the generator will attempt to match
                               this duration through timing adjustments.
        metadata:              Optional story metadata.

    Note:
        Empty-scenes validation (PG-001) is performed by the
        PlanningValidator (Milestone 7). The dataclass allows
        empty lists for flexibility during construction.

    """

    scenes: list[ScenePlan] = field()
    title: str = ""
    target_duration_seconds: float | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class ProjectPlan:
    """Project-wide planning information.

    Contains configuration and metadata that applies to the entire
    timeline generation process. Does not contain scene-level details.

    Attributes:
        frame_rate:                          Ticks per second for
                                             RationalTime. Must be one of:
                                             24, 25, 30, 48, 50, 60.
        resolution_width:                    Output width in pixels. Must
                                             be positive and even.
        resolution_height:                   Output height in pixels. Must
                                             be positive and even.
        default_transition:                  Default transition type for
                                             scenes without explicit
                                             transitions. Must be one of
                                             the 16 AITL transition types.
        default_transition_duration_seconds: Default transition duration
                                             in seconds. Must be >= 0.
        generation_options:                  Optional generation flags
                                             (e.g., ``insert_gaps``,
                                             ``pad_to_duration``).
        metadata:                            Optional project metadata
                                             preserved in the generated
                                             timeline.

    Raises:
        ValueError: If project parameters are invalid.

    """

    frame_rate: int = 24
    resolution_width: int = 1920
    resolution_height: int = 1080
    default_transition: str = "crossfade"
    default_transition_duration_seconds: float = 0.5
    generation_options: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        if self.frame_rate not in VALID_FRAME_RATES:
            msg = (
                f"ProjectPlan.frame_rate must be one of "
                f"{VALID_FRAME_RATES!r}, got {self.frame_rate}."
            )
            raise ValueError(msg)
        if self.resolution_width <= 0:
            msg = f"ProjectPlan.resolution_width must be > 0, got {self.resolution_width}."
            raise ValueError(msg)
        if self.resolution_height <= 0:
            msg = f"ProjectPlan.resolution_height must be > 0, got {self.resolution_height}."
            raise ValueError(msg)
        if self.default_transition not in VALID_TRANSITION_TYPES:
            msg = (
                f"ProjectPlan.default_transition must be one of "
                f"{VALID_TRANSITION_TYPES!r}, "
                f"got {self.default_transition!r}."
            )
            raise ValueError(msg)
        if self.default_transition_duration_seconds < 0:
            msg = (
                f"ProjectPlan.default_transition_duration_seconds "
                f"must be >= 0, "
                f"got {self.default_transition_duration_seconds}."
            )
            raise ValueError(msg)
