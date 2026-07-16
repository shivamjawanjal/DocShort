"""Foundational data models for the Timeline Engine.

This module implements the complete Timeline object model per TASK-012 R2:

Milestone 1 (Foundation):
    - ``RationalTime`` — tick-based time representation (no floating-point)
    - ``TimeRange``    — start + duration range
    - ``generate_id``  — UUID4-based immutable object identity

Milestone 2 (Object Model):
    - ``Transform``, ``Transition``, ``Effect``, ``CameraMotion``, ``Animation``
    - 12 segment dataclasses (``VideoClip`` through ``Gap``)
    - ``Track`` — kind enforcement, overlap detection, segment management
    - ``Scene`` — track management, duration computation
    - ``Timeline`` — top-level container, versioning, scene management

All models include ``to_dict`` / ``from_dict`` for AITL-compatible
serialization with deterministic key ordering.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, ClassVar

# ---------------------------------------------------------------------------
# Optional-deserialization helpers (avoid E501 line-length violations)
# ---------------------------------------------------------------------------


def _opt_dict(data: dict[str, Any], key: str) -> dict[str, Any] | None:
    """Return dict(value) if *key* exists and is not None, else None."""
    val = data.get(key)
    return dict(val) if val is not None else None


def _opt_str(data: dict[str, Any], key: str, default: str = "") -> str:
    """Return str(value) if *key* exists, else *default*."""
    val = data.get(key)
    return str(val) if val is not None else default


def _opt_float(data: dict[str, Any], key: str, default: float = 1.0) -> float:
    """Return float(value) if *key* exists, else *default*."""
    val = data.get(key)
    return float(val) if val is not None else default


def _opt_list(data: dict[str, Any], key: str) -> list[Any] | None:
    """Return list(value) if *key* exists and is not None, else None."""
    val = data.get(key)
    return list(val) if val is not None else None


def _opt_tr(data: dict[str, Any], key: str) -> TimeRange | None:
    """Deserialize optional TimeRange from *key*."""
    val = data.get(key)
    return TimeRange.from_dict(val) if val is not None else None


def _opt_rt(data: dict[str, Any], key: str) -> RationalTime | None:
    """Deserialize optional RationalTime from *key*."""
    val = data.get(key)
    return RationalTime.from_dict(val) if val is not None else None


def _opt_transform(data: dict[str, Any], key: str) -> Transform | None:
    """Deserialize optional Transform from *key*."""
    val = data.get(key)
    return Transform.from_dict(val) if val is not None else None


def _opt_effect(data: dict[str, Any], key: str) -> Effect | None:
    """Deserialize optional Effect from *key*."""
    val = data.get(key)
    return Effect.from_dict(val) if val is not None else None


def _opt_effects(data: dict[str, Any], key: str) -> list[Effect] | None:
    """Deserialize optional list of Effect from *key*."""
    val = data.get(key)
    if val is None:
        return None
    return [Effect.from_dict(e) for e in val]


def _opt_camera_motion(data: dict[str, Any], key: str) -> CameraMotion | None:
    """Deserialize optional CameraMotion from *key*."""
    val = data.get(key)
    return CameraMotion.from_dict(val) if val is not None else None


def _opt_animation(data: dict[str, Any], key: str) -> Animation | None:
    """Deserialize optional Animation from *key*."""
    val = data.get(key)
    return Animation.from_dict(val) if val is not None else None


def _opt_transitions(data: dict[str, Any], key: str) -> list[Transition] | None:
    """Deserialize optional list of Transition from *key*."""
    val = data.get(key)
    if val is None:
        return None
    return [Transition.from_dict(t) for t in val]


# ---------------------------------------------------------------------------
# ID generation (C2 — Object Identity)
# ---------------------------------------------------------------------------


def generate_id() -> str:
    """Generate a UUID4 string for a new timeline object.

    IDs are 36-character lowercase hex strings in the standard UUID4 format:
    ``xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx``.

    Returns:
        A new UUID4 string.

    """
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# RationalTime
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RationalTime:
    """Tick-based time representation matching AITL ``RationalTime.1``.

    Time is represented as an integer number of ticks at a given tick rate
    (ticks per second). No floating-point values are used for internal
    arithmetic — all operations are integer-based.

    Attributes:
        value: Number of ticks. Must be ≥ 0.
        rate:  Ticks per second. Must be > 0.

    Raises:
        RationalTimeError: If ``value < 0`` or ``rate <= 0``.

    """

    value: int = field()
    rate: int = field()

    # Sentinel for comparison with non-RationalTime objects
    _TYPE_TAG: ClassVar[str] = "RationalTime"

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        # We import here to avoid circular imports at module level
        from docshort.timeline.exceptions import RationalTimeError

        if self.value < 0:
            raise RationalTimeError(
                f"RationalTime value must be >= 0, got {self.value}"
            )
        if self.rate <= 0:
            raise RationalTimeError(
                f"RationalTime rate must be > 0, got {self.rate}"
            )

    # -- Arithmetic ---------------------------------------------------------

    def __add__(self, other: object) -> RationalTime:
        """Add two RationalTime values of the same rate.

        Args:
            other: Another ``RationalTime`` with the same rate.

        Returns:
            A new ``RationalTime`` whose value is the sum of the two.

        Raises:
            TypeError: If ``other`` is not a ``RationalTime``.
            RationalTimeError: If rates differ.

        """
        from docshort.timeline.exceptions import RationalTimeError

        if not isinstance(other, RationalTime):
            return NotImplemented
        if self.rate != other.rate:
            raise RationalTimeError(
                f"Cannot add RationalTime values with different rates: "
                f"{self.rate} != {other.rate}"
            )
        return RationalTime(value=self.value + other.value, rate=self.rate)

    def __sub__(self, other: object) -> RationalTime:
        """Subtract two RationalTime values of the same rate.

        Args:
            other: Another ``RationalTime`` with the same rate.

        Returns:
            A new ``RationalTime`` whose value is the difference.

        Raises:
            TypeError: If ``other`` is not a ``RationalTime``.
            RationalTimeError: If rates differ or result would be negative.

        """
        from docshort.timeline.exceptions import RationalTimeError

        if not isinstance(other, RationalTime):
            return NotImplemented
        if self.rate != other.rate:
            raise RationalTimeError(
                f"Cannot subtract RationalTime values with different rates: "
                f"{self.rate} != {other.rate}"
            )
        new_value = self.value - other.value
        if new_value < 0:
            raise RationalTimeError(
                f"Subtraction would produce a negative RationalTime: "
                f"{self.value} - {other.value} = {new_value}"
            )
        return RationalTime(value=new_value, rate=self.rate)

    # -- Comparison ---------------------------------------------------------

    def _check_comparable(self, other: object) -> RationalTime:
        """Validate that ``other`` is a same-rate RationalTime."""
        from docshort.timeline.exceptions import RationalTimeError

        if not isinstance(other, RationalTime):
            raise TypeError(
                f"Cannot compare RationalTime with {type(other).__name__}"
            )
        if self.rate != other.rate:
            raise RationalTimeError(
                f"Cannot compare RationalTime values with different rates: "
                f"{self.rate} != {other.rate}"
            )
        return other

    def __lt__(self, other: object) -> bool:
        """Less-than comparison (same rate required)."""
        rhs = self._check_comparable(other)
        return self.value < rhs.value

    def __le__(self, other: object) -> bool:
        """Less-than-or-equal comparison (same rate required)."""
        rhs = self._check_comparable(other)
        return self.value <= rhs.value

    def __gt__(self, other: object) -> bool:
        """Greater-than comparison (same rate required)."""
        rhs = self._check_comparable(other)
        return self.value > rhs.value

    def __ge__(self, other: object) -> bool:
        """Greater-than-or-equal comparison (same rate required)."""
        rhs = self._check_comparable(other)
        return self.value >= rhs.value

    def __eq__(self, other: object) -> bool:
        """Equality comparison.

        Unlike ordered comparisons, equality allows cross-rate comparison.
        Two RationalTime values are equal if they represent the same
        duration in seconds (value / rate).
        """
        if not isinstance(other, RationalTime):
            return NotImplemented
        # Cross-rate equality: compare the rational values
        return self.value * other.rate == other.value * self.rate

    def __ne__(self, other: object) -> bool:
        """Inequality."""
        result = self.__eq__(other)
        if result is NotImplemented:
            return True
        return not result

    def __hash__(self) -> int:
        """Hash based on value and rate (cross-rate stable)."""
        return hash((self.value, self.rate))

    # -- Conversion helpers -------------------------------------------------

    def to_seconds(self) -> float:
        """Convert to floating-point seconds.

        Returns:
            Time in seconds as a float (for display / external use only).

        """
        return self.value / self.rate

    def to_frames(self, fps: int) -> int:
        """Convert to frames at the given *fps* rate.

        Args:
            fps: Frames per second (must be > 0).

        Returns:
            Number of frames (integer).

        Raises:
            RationalTimeError: If ``fps <= 0``.

        """
        from docshort.timeline.exceptions import RationalTimeError

        if fps <= 0:
            raise RationalTimeError(
                f"Frames-per-second must be > 0, got {fps}"
            )
        return self.convert_rate(fps).value

    def convert_rate(self, new_rate: int) -> RationalTime:
        """Convert to a different tick rate using cross-multiplication.

        Conversion uses the formula: ``new_value = value * new_rate // rate``
        (rounding down toward zero).

        Args:
            new_rate: Target tick rate (must be > 0).

        Returns:
            A new ``RationalTime`` at the target rate.

        Raises:
            RationalTimeError: If ``new_rate <= 0``.

        """
        from docshort.timeline.exceptions import RationalTimeError

        if new_rate <= 0:
            raise RationalTimeError(
                f"Target rate must be > 0, got {new_rate}"
            )
        new_value = self.value * new_rate // self.rate
        return RationalTime(value=new_value, rate=new_rate)

    def is_zero(self) -> bool:
        """Check whether this RationalTime represents zero time.

        Returns:
            ``True`` if the tick value is zero.

        """
        return self.value == 0

    # -- Serialization ------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dictionary suitable for AITL JSON output.

        Returns:
            Dict with ``value`` and ``rate`` keys (alphabetically sorted).

        """
        return {"rate": self.rate, "value": self.value}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RationalTime:
        """Deserialize from a dictionary (AITL JSON input).

        Args:
            data: Dict with ``value`` (int) and ``rate`` (int) keys.

        Returns:
            A new ``RationalTime`` instance.

        Raises:
            RationalTimeError: If required keys are missing or invalid.

        """
        from docshort.timeline.exceptions import RationalTimeError

        try:
            value = int(data["value"])
            rate = int(data["rate"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RationalTimeError(
                f"Cannot deserialize RationalTime from {data!r}: {exc}"
            ) from exc
        return cls(value=value, rate=rate)

    # -- String representation ----------------------------------------------

    def __str__(self) -> str:
        """Human-readable representation: ``{value}/{rate}s``."""
        return f"{self.value}/{self.rate}s"


# ---------------------------------------------------------------------------
# TimeRange
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TimeRange:
    """Time range consisting of a start time and a duration.

    Both ``start_time`` and ``duration`` are ``RationalTime`` values and
    must share the same tick rate.

    Attributes:
        start_time: The start of the range.
        duration:   The duration of the range (must be ≥ 0).

    Raises:
        TimeRangeError: If rates differ or duration is negative.

    """

    start_time: RationalTime = field()
    duration: RationalTime = field()

    def __post_init__(self) -> None:
        """Validate construction parameters."""
        from docshort.timeline.exceptions import TimeRangeError

        if self.start_time.rate != self.duration.rate:
            raise TimeRangeError(
                f"TimeRange start_time and duration must have the same rate: "
                f"{self.start_time.rate} != {self.duration.rate}"
            )
        if self.duration.value < 0:
            raise TimeRangeError(
                f"TimeRange duration must be >= 0, got {self.duration.value}"
            )

    # -- Properties ---------------------------------------------------------

    @property
    def end_time(self) -> RationalTime:
        """The end time of the range (``start_time + duration``)."""
        return self.start_time + self.duration

    # -- Geometric operations -----------------------------------------------

    def overlaps(self, other: TimeRange) -> bool:
        """Check whether this range overlaps with *other*.

        Two ranges overlap if they share any time in common. Ranges that
        merely touch at a boundary (end_time == other.start_time) are NOT
        considered overlapping.

        Args:
            other: Another ``TimeRange`` (must have the same rate).

        Returns:
            ``True`` if the ranges overlap.

        Raises:
            TimeRangeError: If rates differ.

        """
        self._check_rate(other)
        return self.start_time < other.end_time and other.start_time < self.end_time

    def contains(self, time: RationalTime) -> bool:
        """Check whether a specific *time* falls within this range.

        The range is considered inclusive of start and exclusive of end:
        ``[start_time, end_time)``.

        Args:
            time: A ``RationalTime`` value.

        Returns:
            ``True`` if the time is within the range.

        Raises:
            TimeRangeError: If rates differ.

        """
        from docshort.timeline.exceptions import TimeRangeError

        if self.start_time.rate != time.rate:
            raise TimeRangeError(
                f"Cannot check containment across rates: "
                f"{self.start_time.rate} != {time.rate}"
            )
        return self.start_time <= time < self.end_time

    def contains_range(self, other: TimeRange) -> bool:
        """Check whether this range fully contains *other*.

        Args:
            other: Another ``TimeRange`` (must have the same rate).

        Returns:
            ``True`` if ``other`` is fully inside this range.

        Raises:
            TimeRangeError: If rates differ.

        """
        self._check_rate(other)
        return self.start_time <= other.start_time and other.end_time <= self.end_time

    def intersects(self, other: TimeRange) -> bool:
        """Alias for ``overlaps()``.

        Args:
            other: Another ``TimeRange`` (must have the same rate).

        Returns:
            ``True`` if the ranges overlap.

        """
        return self.overlaps(other)

    # -- Internal validation ------------------------------------------------

    def _check_rate(self, other: TimeRange) -> None:
        """Ensure this range and another share the same rate."""
        from docshort.timeline.exceptions import TimeRangeError

        if self.start_time.rate != other.start_time.rate:
            raise TimeRangeError(
                f"Cannot operate on TimeRange values with different rates: "
                f"{self.start_time.rate} != {other.start_time.rate}"
            )

    # -- Serialization ------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dictionary suitable for AITL JSON output.

        Returns:
            Dict with ``start_time`` and ``duration`` keys (alphabetically
            sorted), each containing serialized RationalTime dicts.

        """
        return {
            "duration": self.duration.to_dict(),
            "start_time": self.start_time.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimeRange:
        """Deserialize from a dictionary (AITL JSON input).

        Args:
            data: Dict with ``start_time`` and ``duration`` keys, each
                  containing a valid RationalTime dict.

        Returns:
            A new ``TimeRange`` instance.

        Raises:
            TimeRangeError: If required keys are missing or invalid.

        """
        from docshort.timeline.exceptions import TimeRangeError

        try:
            start = RationalTime.from_dict(data["start_time"])
            duration = RationalTime.from_dict(data["duration"])
        except (KeyError, TypeError) as exc:
            raise TimeRangeError(
                f"Cannot deserialize TimeRange from {data!r}: {exc}"
            ) from exc
        return cls(start_time=start, duration=duration)

    # -- String representation ----------------------------------------------

    def __str__(self) -> str:
        """Human-readable representation: ``[{start}, {end})``."""
        return f"[{self.start_time}, {self.end_time})"


# ===================================================================
# Shared data models (Milestone 2)
# ===================================================================
# These models are referenced by segments, tracks, and scenes.
# They are NOT frozen — they carry mutable configuration data.
# ===================================================================


@dataclass
class Transform:
    """Spatial properties for a clip or text segment, matching AITL ``Transform.1``.

    Attributes:
        position: ``{"x": float, "y": float}`` — position in pixels.
        scale:    ``{"x": float, "y": float}`` — scale multipliers (default ``None``).
        rotation: Rotation in degrees clockwise (default ``0.0``).
        opacity:  Opacity from 0.0 to 1.0 (default ``1.0``).
        anchor:   ``{"x": float, "y": float}`` — normalized anchor (default ``None``).
        size:     ``{"width": int, "height": int}`` — frame size in pixels (default ``None``).

    """

    position: dict[str, float]
    scale: dict[str, float] | None = None
    rotation: float = 0.0
    opacity: float = 1.0
    anchor: dict[str, float] | None = None
    size: dict[str, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {"position": dict(self.position)}
        if self.scale is not None:
            d["scale"] = dict(self.scale)
        if self.rotation != 0.0:
            d["rotation"] = self.rotation
        if self.opacity != 1.0:
            d["opacity"] = self.opacity
        if self.anchor is not None:
            d["anchor"] = dict(self.anchor)
        if self.size is not None:
            d["size"] = dict(self.size)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transform:
        """Deserialize from a dictionary."""
        return cls(
            position=dict(data.get("position", {"x": 0.0, "y": 0.0})),
            scale=dict(data["scale"]) if "scale" in data and data["scale"] is not None else None,
            rotation=float(data.get("rotation", 0.0)),
            opacity=float(data.get("opacity", 1.0)),
            anchor=_opt_dict(data, "anchor"),
            size=_opt_dict(data, "size"),
        )

    def __eq__(self, other: object) -> bool:
        """Equality comparison for Transform."""
        if not isinstance(other, Transform):
            return NotImplemented
        return (
            self.position == other.position
            and self.scale == other.scale
            and abs(self.rotation - other.rotation) < 1e-9
            and abs(self.opacity - other.opacity) < 1e-9
            and self.anchor == other.anchor
            and self.size == other.size
        )


# Allowed transition type values per TASK-012 §15.4
TRANSITION_TYPES: tuple[str, ...] = (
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


@dataclass
class Transition:
    """Scene-to-scene or clip-to-clip transition, matching AITL ``Transition.1``.

    Attributes:
        id:              Immutable unique identifier (UUID4 string).
        transition_type: One of the 16 allowed transition types.
        duration:        Duration of the transition effect.
        direction:       ``"in-out"``, ``"in"``, or ``"out"`` (default ``"in-out"``).
        parameters:      Optional dict of transition-specific parameters.
        metadata:        Optional metadata dict.

    """

    id: str = field()
    transition_type: str = field()
    duration: RationalTime = field()
    direction: str = "in-out"
    parameters: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate transition_type and direction."""
        from docshort.timeline.exceptions import TransitionError

        if self.transition_type not in TRANSITION_TYPES:
            raise TransitionError(
                f"Invalid transition_type: '{self.transition_type}'. "
                f"Must be one of: {', '.join(TRANSITION_TYPES)}"
            )
        if self.direction not in ("in-out", "in", "out"):
            raise TransitionError(
                f"Invalid direction: '{self.direction}'. "
                f"Must be 'in-out', 'in', or 'out'."
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "direction": self.direction,
            "duration": self.duration.to_dict(),
            "id": self.id,
            "transition_type": self.transition_type,
        }
        if self.parameters is not None:
            d["parameters"] = dict(self.parameters)
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transition:
        """Deserialize from a dictionary."""
        from docshort.timeline.exceptions import TransitionError

        try:
            tid = data["id"]
            tt = data["transition_type"]
            dur = RationalTime.from_dict(data["duration"])
            direc = data.get("direction", "in-out")
            params = _opt_dict(data, "parameters")
            meta = _opt_dict(data, "metadata")
            return cls(
            id=tid, transition_type=tt, duration=dur,
            direction=direc, parameters=params, metadata=meta,
        )
        except KeyError as exc:
            raise TransitionError(f"Missing required field: {exc}") from exc


@dataclass
class Effect:
    """Visual or audio post-processing operation, matching AITL ``Effect.1``.

    Attributes:
        id:            Immutable unique identifier (UUID4 string).
        effect_type:   Effect type (e.g. ``"drop-shadow"``, ``"blur"``).
        enabled:       Whether the effect is active (default ``True``).
        parameters:    Optional dict of effect-specific parameters.
        timeline_range: Optional time range for the effect's active window.
        metadata:       Optional metadata dict.

    """

    id: str = field()
    effect_type: str = field()
    enabled: bool = True
    parameters: dict[str, Any] | None = None
    timeline_range: TimeRange | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "effect_type": self.effect_type,
            "enabled": self.enabled,
            "id": self.id,
        }
        if self.parameters is not None:
            d["parameters"] = dict(self.parameters)
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Effect:
        """Deserialize from a dictionary."""
        tid = data["id"]
        et = data["effect_type"]
        enabled = data.get("enabled", True)
        params = _opt_dict(data, "parameters")
        tr = _opt_tr(data, "timeline_range")
        meta = _opt_dict(data, "metadata")
        return cls(
            id=tid, effect_type=et, enabled=enabled,
            parameters=params, timeline_range=tr, metadata=meta,
        )


@dataclass
class CameraMotion:
    """Ken Burns-style camera motion, matching AITL ``CameraMotion.1``.

    Attributes:
        start_frame: Dict describing the start frame (position, scale, rotation).
        end_frame:   Dict describing the end frame (position, scale, rotation).
        easing:      Easing function name (default ``"linear"``).
        motion_type: Optional preset name.

    """

    start_frame: dict[str, Any]
    end_frame: dict[str, Any]
    easing: str = "linear"
    motion_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "easing": self.easing,
            "end_frame": dict(self.end_frame),
            "start_frame": dict(self.start_frame),
        }
        if self.motion_type is not None:
            d["motion_type"] = self.motion_type
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CameraMotion:
        """Deserialize from a dictionary."""
        return cls(
            start_frame=dict(data["start_frame"]),
            end_frame=dict(data["end_frame"]),
            easing=data.get("easing", "linear"),
            motion_type=data.get("motion_type"),
        )


@dataclass
class Animation:
    """Keyframe animation sequence, matching AITL ``Animation.1``.

    Attributes:
        keyframes: List of keyframe dicts, each with ``time``, ``values``, ``easing``.
        loop:      Whether the animation loops (default ``False``).

    """

    keyframes: list[dict[str, Any]]
    loop: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        kfs = []
        for kf in self.keyframes:
            entry: dict[str, Any] = {"values": dict(kf.get("values", {}))}
            time_val = kf.get("time")
            if time_val is not None:
                if isinstance(time_val, RationalTime):
                    entry["time"] = time_val.to_dict()
                else:
                    entry["time"] = dict(time_val)
            if "easing" in kf:
                entry["easing"] = kf["easing"]
            kfs.append(dict(sorted(entry.items())))

        d: dict[str, Any] = {"keyframes": kfs}
        if self.loop:
            d["loop"] = True
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Animation:
        """Deserialize from a dictionary."""
        raw_kfs = data.get("keyframes", [])
        keyframes: list[dict[str, Any]] = []
        for kf in raw_kfs:
            entry: dict[str, Any] = {"values": dict(kf.get("values", {}))}
            if "time" in kf:
                if isinstance(kf["time"], dict) and "value" in kf["time"]:
                    entry["time"] = RationalTime.from_dict(kf["time"])
                else:
                    entry["time"] = kf["time"]
            if "easing" in kf:
                entry["easing"] = kf["easing"]
            keyframes.append(entry)
        return cls(keyframes=keyframes, loop=data.get("loop", False))


# ===================================================================
# Segment dataclasses (Milestone 2)
# ===================================================================
# All 12 segment types per TASK-012 §15.8.
# Each has an ``aitl_schema`` class-level attribute (not serialized per
# instance — the serialization layer injects it).
# ===================================================================


SEGMENT_BASE_FIELDS = """
Each segment type carries:
    id:       Immutable unique identifier (UUID4 string).
    name:     Optional human-readable name.
    metadata: Optional dict of user-defined metadata.
"""


@dataclass
class VideoClip:
    """Video clip referencing an asset, matching AITL ``VideoClip.1``.

    Allowed on ``"video"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        asset_id:       Asset ID (UUID4) referencing a video asset.
        source_range:   Time range within the source asset.
        timeline_range: Time range on the timeline.
        transform:      Optional spatial transform.
        speed:          Playback speed multiplier (default ``1.0``).
        effects:        Optional list of effects.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "VideoClip.1"

    id: str = field()
    name: str = ""
    asset_id: str = ""
    source_range: TimeRange | None = None
    timeline_range: TimeRange | None = None
    transform: Transform | None = None
    speed: float = 1.0
    effects: list[Effect] | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "asset_id": self.asset_id,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.source_range is not None:
            d["source_range"] = self.source_range.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.transform is not None:
            d["transform"] = self.transform.to_dict()
        if self.speed != 1.0:
            d["speed"] = self.speed
        if self.effects:
            d["effects"] = [e.to_dict() for e in self.effects]
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VideoClip:
        """Deserialize from a dictionary."""
        effects: list[Effect] | None = None
        effects = _opt_effects(data, "effects")
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            asset_id=_opt_str(data, "asset_id"),
            source_range=_opt_tr(data, "source_range"),
            timeline_range=_opt_tr(data, "timeline_range"),
            transform=_opt_transform(data, "transform"),
            speed=_opt_float(data, "speed"),
            effects=effects,
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class ImageClip:
    """Image clip referencing an asset, matching AITL ``ImageClip.1``.

    Allowed on ``"video"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        asset_id:       Asset ID referencing an image asset.
        timeline_range: Time range on the timeline.
        transform:      Optional spatial transform.
        camera_motion:  Optional Ken Burns-style camera motion.
        effects:        Optional list of effects.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "ImageClip.1"

    id: str = field()
    name: str = ""
    asset_id: str = ""
    timeline_range: TimeRange | None = None
    transform: Transform | None = None
    camera_motion: CameraMotion | None = None
    effects: list[Effect] | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "asset_id": self.asset_id,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.transform is not None:
            d["transform"] = self.transform.to_dict()
        if self.camera_motion is not None:
            d["camera_motion"] = self.camera_motion.to_dict()
        if self.effects:
            d["effects"] = [e.to_dict() for e in self.effects]
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImageClip:
        """Deserialize from a dictionary."""
        effects: list[Effect] | None = None
        effects = _opt_effects(data, "effects")
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            asset_id=_opt_str(data, "asset_id"),
            timeline_range=_opt_tr(data, "timeline_range"),
            transform=_opt_transform(data, "transform"),
            camera_motion=_opt_camera_motion(data, "camera_motion"),
            effects=effects,
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class CaptionSegment:
    """On-screen caption text, matching AITL ``Caption.1``.

    Allowed on ``"caption"`` tracks only.

    Attributes:
        id:                Immutable unique identifier.
        name:              Optional human-readable name.
        text:              The caption text content.
        timeline_range:    Time range on the timeline.
        words:             Optional list of word-level timing data.
        style:             Optional styling dict.
        playback_behavior: Playback behavior (default ``"sequential"``).
        metadata:          Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "Caption.1"

    id: str = field()
    name: str = ""
    text: str = ""
    timeline_range: TimeRange | None = None
    words: list[dict[str, Any]] | None = None
    style: dict[str, Any] | None = None
    playback_behavior: str = "sequential"
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "id": self.id,
            "text": self.text,
        }
        if self.name:
            d["name"] = self.name
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.words:
            d["words"] = [dict(w) for w in self.words]
        if self.style is not None:
            d["style"] = dict(self.style)
        if self.playback_behavior != "sequential":
            d["playback_behavior"] = self.playback_behavior
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CaptionSegment:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            text=str(data.get("text", "")),
            timeline_range=_opt_tr(data, "timeline_range"),
            words=_opt_list(data, "words"),
            style=_opt_dict(data, "style"),
            playback_behavior=_opt_str(data, "playback_behavior", "sequential"),
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class SubtitleSegment:
    """Subtitle text, matching AITL ``Subtitle.1``.

    Allowed on ``"caption"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        text:           The subtitle text content.
        timeline_range: Time range on the timeline.
        style:          Required styling dict (font, size, color, etc.).
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "Subtitle.1"

    id: str = field()
    name: str = ""
    text: str = ""
    timeline_range: TimeRange | None = None
    style: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "id": self.id,
            "text": self.text,
        }
        if self.name:
            d["name"] = self.name
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.style is not None:
            d["style"] = dict(self.style)
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubtitleSegment:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            text=str(data.get("text", "")),
            timeline_range=_opt_tr(data, "timeline_range"),
            style=_opt_dict(data, "style"),
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class NarrationClip:
    """Narration audio clip referencing an asset, matching AITL ``NarrationClip.1``.

    Allowed on ``"audio"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        asset_id:       Asset ID referencing an audio asset.
        source_range:   Time range within the source asset.
        timeline_range: Time range on the timeline.
        voice:          Optional voice identifier.
        volume:         Volume level 0.0-1.0 (default ``1.0``).
        effects:        Optional list of effects.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "NarrationClip.1"

    id: str = field()
    name: str = ""
    asset_id: str = ""
    source_range: TimeRange | None = None
    timeline_range: TimeRange | None = None
    voice: str | None = None
    volume: float = 1.0
    effects: list[Effect] | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "asset_id": self.asset_id,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.source_range is not None:
            d["source_range"] = self.source_range.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.voice is not None:
            d["voice"] = self.voice
        if self.volume != 1.0:
            d["volume"] = self.volume
        if self.effects:
            d["effects"] = [e.to_dict() for e in self.effects]
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NarrationClip:
        """Deserialize from a dictionary."""
        effects: list[Effect] | None = None
        effects = _opt_effects(data, "effects")
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            asset_id=_opt_str(data, "asset_id"),
            source_range=_opt_tr(data, "source_range"),
            timeline_range=_opt_tr(data, "timeline_range"),
            voice=str(data.get("voice")) if data.get("voice") else None,
            volume=float(data.get("volume", 1.0)),
            effects=effects,
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class MusicClip:
    """Music audio clip referencing an asset, matching AITL ``MusicClip.1``.

    Allowed on ``"audio"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        asset_id:       Asset ID referencing an audio asset.
        source_range:   Time range within the source asset.
        timeline_range: Time range on the timeline.
        volume:         Volume level 0.0-1.0 (default ``1.0``).
        duck_groups:    Optional list of duck group names.
        fade_in:        Optional fade-in duration.
        fade_out:       Optional fade-out duration.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "MusicClip.1"

    id: str = field()
    name: str = ""
    asset_id: str = ""
    source_range: TimeRange | None = None
    timeline_range: TimeRange | None = None
    volume: float = 1.0
    duck_groups: list[str] | None = None
    fade_in: RationalTime | None = None
    fade_out: RationalTime | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "asset_id": self.asset_id,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.source_range is not None:
            d["source_range"] = self.source_range.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.volume != 1.0:
            d["volume"] = self.volume
        if self.duck_groups:
            d["duck_groups"] = list(self.duck_groups)
        if self.fade_in is not None:
            d["fade_in"] = self.fade_in.to_dict()
        if self.fade_out is not None:
            d["fade_out"] = self.fade_out.to_dict()
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MusicClip:
        """Deserialize from a dictionary."""
        fade_in = _opt_rt(data, "fade_in")
        fade_out = _opt_rt(data, "fade_out")
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            asset_id=_opt_str(data, "asset_id"),
            source_range=_opt_tr(data, "source_range"),
            timeline_range=_opt_tr(data, "timeline_range"),
            volume=float(data.get("volume", 1.0)),
            duck_groups=_opt_list(data, "duck_groups"),
            fade_in=fade_in,
            fade_out=fade_out,
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class SFXClip:
    """Sound effect clip referencing an asset, matching AITL ``SFXClip.1``.

    Allowed on ``"audio"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        asset_id:       Asset ID referencing an audio asset.
        source_range:   Time range within the source asset.
        timeline_range: Time range on the timeline.
        volume:         Volume level 0.0-1.0 (default ``1.0``).
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "SFXClip.1"

    id: str = field()
    name: str = ""
    asset_id: str = ""
    source_range: TimeRange | None = None
    timeline_range: TimeRange | None = None
    volume: float = 1.0
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "asset_id": self.asset_id,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.source_range is not None:
            d["source_range"] = self.source_range.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.volume != 1.0:
            d["volume"] = self.volume
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SFXClip:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            asset_id=_opt_str(data, "asset_id"),
            source_range=_opt_tr(data, "source_range"),
            timeline_range=_opt_tr(data, "timeline_range"),
            volume=float(data.get("volume", 1.0)),
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class EffectSegment:
    """Standalone effect on the timeline, matching AITL ``EffectSegment.1``.

    Allowed on ``"effects"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        effect:         The effect instance.
        timeline_range: Time range on the timeline.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "EffectSegment.1"

    id: str = field()
    name: str = ""
    effect: Effect | None = None
    timeline_range: TimeRange | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.effect is not None:
            d["effect"] = self.effect.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EffectSegment:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            effect=_opt_effect(data, "effect"),
            timeline_range=_opt_tr(data, "timeline_range"),
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class CameraSegment:
    """Camera motion effect segment, matching AITL ``CameraSegment.1``.

    Allowed on ``"effects"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        camera_motion:  The camera motion instance.
        timeline_range: Time range on the timeline.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "CameraSegment.1"

    id: str = field()
    name: str = ""
    camera_motion: CameraMotion | None = None
    timeline_range: TimeRange | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.camera_motion is not None:
            d["camera_motion"] = self.camera_motion.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CameraSegment:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            camera_motion=_opt_camera_motion(data, "camera_motion"),
            timeline_range=_opt_tr(data, "timeline_range"),
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class MotionSegment:
    """Animation motion segment, matching AITL ``MotionSegment.1``.

    Allowed on ``"effects"`` tracks only.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        animation:      The animation instance.
        timeline_range: Time range on the timeline.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "MotionSegment.1"

    id: str = field()
    name: str = ""
    animation: Animation | None = None
    timeline_range: TimeRange | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.animation is not None:
            d["animation"] = self.animation.to_dict()
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MotionSegment:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            animation=_opt_animation(data, "animation"),
            timeline_range=_opt_tr(data, "timeline_range"),
            metadata=_opt_dict(data, "metadata"),
        )


@dataclass
class Gap:
    """Empty gap/space on any track, matching AITL ``Gap.1``.

    Allowed on all track kinds.

    Attributes:
        id:             Immutable unique identifier.
        name:           Optional human-readable name.
        timeline_range: Time range on the timeline.
        metadata:       Optional user-defined metadata.

    """

    aitl_schema: ClassVar[str] = "Gap.1"

    id: str = field()
    name: str = ""
    timeline_range: TimeRange | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "aitl_schema": self.aitl_schema,
            "id": self.id,
        }
        if self.name:
            d["name"] = self.name
        if self.timeline_range is not None:
            d["timeline_range"] = self.timeline_range.to_dict()
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Gap:
        """Deserialize from a dictionary."""
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            timeline_range=_opt_tr(data, "timeline_range"),
            metadata=_opt_dict(data, "metadata"),
        )


# ===================================================================
# Track kind / segment compatibility matrix (FR-8)
# ===================================================================

TRACK_KIND_VIDEO = "video"
TRACK_KIND_CAPTION = "caption"
TRACK_KIND_AUDIO = "audio"
TRACK_KIND_EFFECTS = "effects"

TRACK_KINDS: tuple[str, ...] = (
    TRACK_KIND_VIDEO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_AUDIO,
    TRACK_KIND_EFFECTS,
)

# Segment types allowed per track kind (any type can also include Gap)
_TRACK_KIND_SEGMENT_TYPES: dict[str, tuple[type, ...]] = {
    TRACK_KIND_VIDEO: (VideoClip, ImageClip),
    TRACK_KIND_CAPTION: (CaptionSegment, SubtitleSegment),
    TRACK_KIND_AUDIO: (NarrationClip, MusicClip, SFXClip),
    TRACK_KIND_EFFECTS: (EffectSegment, CameraSegment, MotionSegment),
}


def _get_segment_type_name(segment: object) -> str:
    """Return the class name of a segment."""
    return type(segment).__name__


def _validate_segment_kind(segment: object, track_kind: str) -> None:
    """Validate that a segment type is compatible with a track kind.

    Raises:
        TimelineTrackError: If the segment type is incompatible.

    """
    from docshort.timeline.exceptions import TimelineTrackError

    if isinstance(segment, Gap):
        return  # Gap is allowed on any track
    allowed = _TRACK_KIND_SEGMENT_TYPES.get(track_kind, ())
    for allowed_type in allowed:
        if isinstance(segment, allowed_type):
            return
    raise TimelineTrackError(
        f"Segment type '{_get_segment_type_name(segment)}' is not allowed "
        f"on '{track_kind}' track",
        track_kind=track_kind,
        segment_type=_get_segment_type_name(segment),
    )


def _start_time_or_zero(s: object) -> RationalTime:
    """Extract segment start_time or return zero."""
    tr = getattr(s, "timeline_range", None)
    return tr.start_time if tr is not None else RationalTime(0, 24)


def _segments_overlap(segments: list[Any]) -> bool:
    """Check whether any two non-Gap segments overlap in time.

    Args:
        segments: List of segment objects, each with a ``timeline_range``.

    Returns:
        ``True`` if any two non-Gap segments overlap.

    """
    non_gap = [s for s in segments if not isinstance(s, Gap) and s.timeline_range is not None]

    non_gap.sort(key=_start_time_or_zero)
    for i in range(len(non_gap) - 1):
        a = non_gap[i]
        b = non_gap[i + 1]
        if a.timeline_range and b.timeline_range and a.timeline_range.overlaps(b.timeline_range):
            return True
    return False


# ===================================================================
# Track (Milestone 2)
# ===================================================================


@dataclass
class Track:
    """Stack of segments arranged along the timeline, matching AITL ``Track.1``.

    Attributes:
        id:       Immutable unique identifier (UUID4 string).
        kind:     Track kind — ``"video"``, ``"caption"``, ``"audio"``, or ``"effects"``.
        name:     Optional human-readable name.
        segments: Ordered list of segment dataclasses (temporal order).
        effects:  Optional list of track-level effects.
        metadata: Optional user-defined metadata.

    Raises:
        TimelineValidationError: If ``kind`` is invalid.

    """

    id: str = field()
    kind: str = field()
    name: str = ""
    segments: list[Any] = field(default_factory=list)
    effects: list[Effect] | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate track kind."""
        from docshort.timeline.exceptions import TrackError

        if self.kind not in TRACK_KINDS:
            raise TrackError(
                f"Invalid track kind: '{self.kind}'. "
                f"Must be one of: {', '.join(TRACK_KINDS)}"
            )

    def add_segment(self, segment: Any) -> None:
        """Add a segment to this track.

        Validates segment-track kind compatibility and overlap.

        Args:
            segment: The segment instance to add.

        Raises:
            TimelineTrackError: If the segment type is incompatible.
            TimelineValidationError: If the segment lacks a ``timeline_range``.
            TimelineOverlapError: If the segment overlaps an existing segment.

        """
        from docshort.timeline.exceptions import TimelineOverlapError, TimelineValidationError

        _validate_segment_kind(segment, self.kind)
        if segment.timeline_range is None:
            raise TimelineValidationError(
                "Segment must have a timeline_range to be added to a track",
            )
        # Check overlap with existing non-Gap segments
        for existing in self.segments:
            if isinstance(existing, Gap):
                continue
            if existing.timeline_range and segment.timeline_range.overlaps(existing.timeline_range):
                raise TimelineOverlapError(
                    f"Segment overlaps with existing segment "
                    f"'{getattr(existing, 'id', '?')}' on track '{self.id}'",
                    segment_a_id=getattr(segment, "id", None),
                    segment_b_id=getattr(existing, "id", None),
                )
        self.segments.append(segment)
        self._sort_segments()

    def remove_segment(self, segment_id: str) -> Any:
        """Remove a segment by ID.

        Args:
            segment_id: The ID of the segment to remove.

        Returns:
            The removed segment.

        Raises:
            TimelineNotFoundError: If no segment with the given ID exists.

        """
        from docshort.timeline.exceptions import TimelineNotFoundError

        for i, seg in enumerate(self.segments):
            if getattr(seg, "id", None) == segment_id:
                return self.segments.pop(i)
        raise TimelineNotFoundError(
            f"Segment '{segment_id}' not found in track '{self.id}'",
            object_id=segment_id,
            object_type="segment",
        )

    def get_segment(self, segment_id: str) -> Any | None:
        """Look up a segment by ID.

        Args:
            segment_id: The ID to search for.

        Returns:
            The segment if found, ``None`` otherwise.

        """
        for seg in self.segments:
            if getattr(seg, "id", None) == segment_id:
                return seg
        return None

    def total_duration(self) -> RationalTime:
        """Compute the total duration of this track.

        The duration is the maximum ``end_time`` across all segments.
        If the track has no segments, duration is zero (at rate 24).

        Returns:
            A ``RationalTime`` representing total duration.

        """
        if not self.segments:
            return RationalTime(value=0, rate=24)
        max_end = RationalTime(value=0, rate=24)
        for seg in self.segments:
            tr = getattr(seg, "timeline_range", None)
            if tr is not None:
                end = tr.end_time
                if end > max_end:
                    max_end = end
        return max_end

    def has_overlaps(self) -> bool:
        """Check whether any non-Gap segments overlap on this track.

        Returns:
            ``True`` if overlapping segments are found.

        """
        return _segments_overlap(self.segments)

    def _sort_segments(self) -> None:
        """Sort segments by ``timeline_range.start_time`` (temporal order)."""
        self.segments.sort(
            key=lambda s: _start_time_or_zero(s)
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "id": self.id,
            "kind": self.kind,
            "segments": [seg.to_dict() for seg in self.segments],
        }
        if self.name:
            d["name"] = self.name
        if self.effects:
            d["effects"] = [e.to_dict() for e in self.effects]
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track:
        """Deserialize from a dictionary.

        Note: Segment deserialization is handled by ``_segment_from_dict``
        using the ``aitl_schema`` field.
        """
        raw_segments = data.get("segments", [])
        segments = [_segment_from_dict(s) for s in raw_segments]
        effects: list[Effect] | None = None
        effects = _opt_effects(data, "effects")
        return cls(
            id=str(data["id"]),
            kind=str(data["kind"]),
            name=_opt_str(data, "name"),
            segments=segments,
            effects=effects,
            metadata=_opt_dict(data, "metadata"),
        )


# ===================================================================
# Scene (Milestone 2)
# ===================================================================


@dataclass
class Scene:
    """One narrative beat in the documentary, matching AITL ``Scene.1``.

    Attributes:
        id:          Immutable unique identifier (UUID4 string).
        name:        Optional human-readable name.
        duration:    Duration of the scene (computed if ``None``).
        start_time:  Start time on the timeline (computed from position).
        tracks:      Ordered list of tracks (Z-order: last = top).
        transitions: Optional list of scene transitions.
        metadata:    Optional user-defined metadata.

    """

    id: str = field()
    name: str = ""
    duration: RationalTime | None = None
    start_time: RationalTime | None = None
    tracks: list[Track] = field(default_factory=list)
    transitions: list[Transition] | None = None
    metadata: dict[str, Any] | None = None

    def add_track(self, track: Track) -> None:
        """Add a track to this scene.

        Args:
            track: The track to add.

        Raises:
            TimelineDuplicateError: If a track with the same ID already exists.

        """
        from docshort.timeline.exceptions import TimelineDuplicateError

        for existing in self.tracks:
            if existing.id == track.id:
                raise TimelineDuplicateError(
                    f"Track '{track.id}' already exists in scene '{self.id}'",
                    object_id=track.id,
                    object_type="track",
                )
        self.tracks.append(track)

    def remove_track(self, track_id: str) -> Track:
        """Remove a track by ID.

        Args:
            track_id: The ID of the track to remove.

        Returns:
            The removed track.

        Raises:
            TimelineNotFoundError: If the track is not found.

        """
        from docshort.timeline.exceptions import TimelineNotFoundError

        for i, trk in enumerate(self.tracks):
            if trk.id == track_id:
                return self.tracks.pop(i)
        raise TimelineNotFoundError(
            f"Track '{track_id}' not found in scene '{self.id}'",
            object_id=track_id,
            object_type="track",
        )

    def get_track(self, track_id: str) -> Track | None:
        """Look up a track by ID.

        Args:
            track_id: The ID to search for.

        Returns:
            The track if found, ``None`` otherwise.

        """
        for trk in self.tracks:
            if trk.id == track_id:
                return trk
        return None

    def compute_duration(self) -> RationalTime:
        """Compute duration as the maximum end_time across all tracks.

        If all tracks are empty, duration is zero (at the same rate as
        the first track, or rate 24).

        Returns:
            The computed duration.

        """
        if not self.tracks:
            self.duration = RationalTime(value=0, rate=24)
            return self.duration
        max_end = RationalTime(value=0, rate=24)
        for trk in self.tracks:
            td = trk.total_duration()
            if td > max_end:
                max_end = td
        self.duration = max_end
        return max_end

    def total_segments(self) -> int:
        """Count all segments across all tracks.

        Returns:
            Total segment count.

        """
        return sum(len(trk.segments) for trk in self.tracks)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "id": self.id,
            "tracks": [trk.to_dict() for trk in self.tracks],
        }
        if self.name:
            d["name"] = self.name
        if self.duration is not None:
            d["duration"] = self.duration.to_dict()
        if self.start_time is not None:
            d["start_time"] = self.start_time.to_dict()
        if self.transitions:
            d["transitions"] = [t.to_dict() for t in self.transitions]
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene:
        """Deserialize from a dictionary."""
        raw_tracks = data.get("tracks", [])
        tracks = [Track.from_dict(t) for t in raw_tracks]
        transitions: list[Transition] | None = None
        if "transitions" in data and data["transitions"] is not None:
            transitions = [Transition.from_dict(t) for t in data["transitions"]]
        duration: RationalTime | None = None
        if "duration" in data and data["duration"] is not None:
            duration = RationalTime.from_dict(data["duration"])
        start_time: RationalTime | None = None
        if "start_time" in data and data["start_time"] is not None:
            start_time = RationalTime.from_dict(data["start_time"])
        return cls(
            id=str(data["id"]),
            name=_opt_str(data, "name"),
            duration=duration,
            start_time=start_time,
            tracks=tracks,
            transitions=transitions,
            metadata=_opt_dict(data, "metadata"),
        )


# ===================================================================
# Timeline (Milestone 2)
# ===================================================================


@dataclass
class Timeline:
    """Top-level timeline container, matching AITL ``Timeline.1``.

    Attributes:
        timeline_version: SemVer version string for the data model (default ``"1.0.0"``).
        scenes:           Ordered list of scenes (sequential order).
        metadata:         Optional metadata dict (includes ``_retired_ids`` for identity tracking).

    """

    timeline_version: str = "1.0.0"
    scenes: list[Scene] = field(default_factory=list)
    metadata: dict[str, Any] | None = None

    def add_scene(self, scene: Scene) -> None:
        """Add a scene to the end of the timeline.

        Args:
            scene: The scene to add.

        Raises:
            TimelineDuplicateError: If a scene with the same ID already exists.

        """
        from docshort.timeline.exceptions import TimelineDuplicateError

        for existing in self.scenes:
            if existing.id == scene.id:
                raise TimelineDuplicateError(
                    f"Scene '{scene.id}' already exists in timeline",
                    object_id=scene.id,
                    object_type="scene",
                )
        self.scenes.append(scene)
        self.recompute_start_times()

    def remove_scene(self, scene_id: str) -> Scene:
        """Remove a scene by ID.

        Args:
            scene_id: The ID of the scene to remove.

        Returns:
            The removed scene.

        Raises:
            TimelineNotFoundError: If the scene is not found.

        """
        from docshort.timeline.exceptions import TimelineNotFoundError

        for i, sc in enumerate(self.scenes):
            if sc.id == scene_id:
                removed = self.scenes.pop(i)
                self.recompute_start_times()
                return removed
        raise TimelineNotFoundError(
            f"Scene '{scene_id}' not found in timeline",
            object_id=scene_id,
            object_type="scene",
        )

    def get_scene(self, scene_id: str) -> Scene | None:
        """Look up a scene by ID.

        Args:
            scene_id: The ID to search for.

        Returns:
            The scene if found, ``None`` otherwise.

        """
        for sc in self.scenes:
            if sc.id == scene_id:
                return sc
        return None

    def total_duration(self) -> RationalTime:
        """Compute total duration as the sum of all scene durations.

        Returns:
            A ``RationalTime`` representing the total timeline duration.

        """
        total = RationalTime(value=0, rate=24)
        for sc in self.scenes:
            dur = sc.duration if sc.duration is not None else sc.compute_duration()
            # Convert to common rate if needed
            if dur.rate != total.rate:
                dur = dur.convert_rate(total.rate)
            total = RationalTime(value=total.value + dur.value, rate=total.rate)
        return total

    def total_scenes(self) -> int:
        """Count scenes.

        Returns:
            Scene count.

        """
        return len(self.scenes)

    def total_segments(self) -> int:
        """Count all segments across all scenes and tracks.

        Returns:
            Total segment count.

        """
        return sum(sc.total_segments() for sc in self.scenes)

    def recompute_start_times(self) -> None:
        """Recalculate all scene ``start_time`` values.

        Scenes are sequential. Scene *n* starts at the sum of the durations
        of scenes 0 through *n-1*.
        """
        current = RationalTime(value=0, rate=24)
        for sc in self.scenes:
            sc.start_time = current
            dur = sc.duration if sc.duration is not None else sc.compute_duration()
            # Compute start of next scene
            if dur.rate != current.rate:
                dur = dur.convert_rate(current.rate)
            current = RationalTime(value=current.value + dur.value, rate=current.rate)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (alphabetically sorted keys)."""
        d: dict[str, Any] = {
            "scenes": [sc.to_dict() for sc in self.scenes],
            "timeline_version": self.timeline_version,
        }
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return dict(sorted(d.items()))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Timeline:
        """Deserialize from a dictionary."""
        raw_scenes = data.get("scenes", [])
        scenes = [Scene.from_dict(s) for s in raw_scenes]
        return cls(
            timeline_version=str(data.get("timeline_version", "1.0.0")),
            scenes=scenes,
            metadata=_opt_dict(data, "metadata"),
        )


# ===================================================================
# Segment deserialization dispatcher
# ===================================================================

_SEGMENT_TYPE_REGISTRY: dict[str, type[Any]] = {
    "VideoClip.1": VideoClip,
    "ImageClip.1": ImageClip,
    "Caption.1": CaptionSegment,
    "Subtitle.1": SubtitleSegment,
    "NarrationClip.1": NarrationClip,
    "MusicClip.1": MusicClip,
    "SFXClip.1": SFXClip,
    "EffectSegment.1": EffectSegment,
    "CameraSegment.1": CameraSegment,
    "MotionSegment.1": MotionSegment,
    "Gap.1": Gap,
}


def _segment_from_dict(data: dict[str, Any]) -> Any:
    """Deserialize a segment from its AITL dict representation.

    Looks up the segment class via the ``aitl_schema`` field and delegates
    to the class's ``from_dict``.

    Args:
        data: AITL dict with at least an ``aitl_schema`` field.

    Returns:
        A segment dataclass instance.

    Raises:
        TimelineValidationError: If the ``aitl_schema`` is unknown.

    """
    from docshort.timeline.exceptions import TimelineValidationError

    schema = data.get("aitl_schema", "")
    cls = _SEGMENT_TYPE_REGISTRY.get(schema)
    if cls is None:
        raise TimelineValidationError(
            f"Unknown segment schema: '{schema}'",
        )
    return cls.from_dict(data)
