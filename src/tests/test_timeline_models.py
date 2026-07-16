"""Comprehensive tests for Timeline Engine Milestone 1 — Foundation models.

Tests cover:

    - RationalTime construction, validation, arithmetic, comparison,
      conversion, serialization
    - TimeRange construction, validation, overlap, containment, serialization
    - generate_id format and uniqueness
    - Exception hierarchy correctness and nested catchability
"""

from __future__ import annotations

import uuid

import pytest

from docshort.timeline.exceptions import (
    RationalTimeError,
    TimelineDuplicateError,
    TimelineError,
    TimelineNotFoundError,
    TimelineOverlapError,
    TimelineTrackError,
    TimelineValidationError,
    TimeRangeError,
    TrackError,
    TransitionError,
)
from docshort.timeline.models import (
    TRACK_KIND_AUDIO,
    TRACK_KIND_CAPTION,
    TRACK_KIND_EFFECTS,
    TRACK_KIND_VIDEO,
    TRANSITION_TYPES,
    Animation,
    CameraMotion,
    CameraSegment,
    CaptionSegment,
    Effect,
    EffectSegment,
    Gap,
    ImageClip,
    MotionSegment,
    MusicClip,
    NarrationClip,
    RationalTime,
    Scene,
    SFXClip,
    SubtitleSegment,
    Timeline,
    TimeRange,
    Track,
    Transform,
    Transition,
    VideoClip,
    _segment_from_dict,
    generate_id,
)

# ===================================================================
# generate_id tests
# ===================================================================


class TestGenerateID:
    """UUID4 ID generation."""

    def test_returns_string(self) -> None:
        """ID must be a string."""
        oid = generate_id()
        assert isinstance(oid, str)

    def test_uuid4_format(self) -> None:
        """ID must match UUID4 format."""
        oid = generate_id()
        parsed = uuid.UUID(oid)
        assert parsed.version == 4

    def test_lowercase_hex(self) -> None:
        """ID must be lowercase hex."""
        oid = generate_id()
        assert oid == oid.lower()

    def test_in_standard_format(self) -> None:
        """ID must be 36 characters with 4 hyphens."""
        oid = generate_id()
        assert len(oid) == 36
        assert oid.count("-") == 4

    def test_uniqueness(self) -> None:
        """Multiple calls must produce unique IDs."""
        ids = {generate_id() for _ in range(100)}
        assert len(ids) == 100


# ===================================================================
# RationalTime tests
# ===================================================================


class TestRationalTimeConstruction:
    """RationalTime construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction with positive value and rate."""
        t = RationalTime(value=2400, rate=24)
        assert t.value == 2400
        assert t.rate == 24

    def test_construct_zero_value(self) -> None:
        """Zero value is allowed."""
        t = RationalTime(value=0, rate=24)
        assert t.value == 0
        assert t.is_zero()

    def test_construct_rate_1(self) -> None:
        """Rate of 1 is allowed (seconds precision)."""
        t = RationalTime(value=30, rate=1)
        assert t.to_seconds() == 30.0

    def test_construct_high_rate(self) -> None:
        """High rate (e.g. 90000 for NTSC) is allowed."""
        t = RationalTime(value=90000 * 10, rate=90000)
        assert t.to_seconds() == 10.0

    def test_negative_value_raises(self) -> None:
        """Negative value must raise RationalTimeError."""
        with pytest.raises(RationalTimeError, match=r"value.*>= 0"):
            RationalTime(value=-1, rate=24)

    def test_zero_rate_raises(self) -> None:
        """Zero rate must raise RationalTimeError."""
        with pytest.raises(RationalTimeError, match=r"rate.*> 0"):
            RationalTime(value=0, rate=0)

    def test_negative_rate_raises(self) -> None:
        """Negative rate must raise RationalTimeError."""
        with pytest.raises(RationalTimeError, match=r"rate.*> 0"):
            RationalTime(value=0, rate=-24)

    def test_frozen_immutability(self) -> None:
        """RationalTime must be a frozen dataclass (immutable)."""
        t = RationalTime(value=100, rate=24)
        with pytest.raises(AttributeError):
            # noinspection PyDataclass
            t.value = 200  # type: ignore[misc]


class TestRationalTimeEquality:
    """RationalTime equality comparisons."""

    def test_equal_same_rate(self) -> None:
        """Equal values at the same rate."""
        assert RationalTime(value=100, rate=24) == RationalTime(value=100, rate=24)

    def test_equal_cross_rate(self) -> None:
        """Equal durations at different rates (cross-rate comparison)."""
        # 1 second at 24fps = 24 ticks; 1 second at 48fps = 48 ticks
        assert RationalTime(value=24, rate=24) == RationalTime(value=48, rate=48)

    def test_not_equal_same_rate(self) -> None:
        """Different values at the same rate."""
        assert RationalTime(value=100, rate=24) != RationalTime(value=200, rate=24)

    def test_not_equal_cross_rate(self) -> None:
        """Different durations at different rates."""
        assert RationalTime(value=24, rate=24) != RationalTime(value=24, rate=48)

    def test_not_equal_other_type(self) -> None:
        """Equality with non-RationalTime returns NotImplemented (False)."""
        assert RationalTime(value=24, rate=24) != 24

    def test_equality_zero_values(self) -> None:
        """Zero-time values should be equal regardless of rate."""
        assert RationalTime(value=0, rate=24) == RationalTime(value=0, rate=1)


class TestRationalTimeOrdering:
    """RationalTime ordered comparisons."""

    def test_less_than(self) -> None:
        """Less-than at same rate."""
        assert RationalTime(value=24, rate=24) < RationalTime(value=48, rate=24)

    def test_less_than_equal(self) -> None:
        """Less-than-or-equal at same rate."""
        assert RationalTime(value=24, rate=24) <= RationalTime(value=48, rate=24)
        assert RationalTime(value=24, rate=24) <= RationalTime(value=24, rate=24)

    def test_greater_than(self) -> None:
        """Greater-than at same rate."""
        assert RationalTime(value=48, rate=24) > RationalTime(value=24, rate=24)

    def test_greater_than_equal(self) -> None:
        """Greater-than-or-equal at same rate."""
        assert RationalTime(value=48, rate=24) >= RationalTime(value=24, rate=24)
        assert RationalTime(value=48, rate=24) >= RationalTime(value=48, rate=24)

    def test_rate_mismatch_comparison_raises(self) -> None:
        """Comparing across rates must raise RationalTimeError."""
        with pytest.raises(RationalTimeError, match="different rates"):
            _ = RationalTime(value=24, rate=24) < RationalTime(value=1, rate=1)

    def test_comparison_with_non_rationaltime_raises(self) -> None:
        """Comparing with non-RationalTime must raise TypeError."""
        with pytest.raises(TypeError, match="Cannot compare"):
            _ = RationalTime(value=24, rate=24) < 24

    def test_hashing(self) -> None:
        """RationalTime must be hashable (for use in sets/dicts)."""
        s = {RationalTime(value=24, rate=24), RationalTime(value=48, rate=24)}
        assert len(s) == 2

    def test_hashing_cross_rate(self) -> None:
        """Cross-rate different times must hash differently."""
        t1 = RationalTime(value=24, rate=24)
        t2 = RationalTime(value=24, rate=48)
        assert hash(t1) != hash(t2)


class TestRationalTimeArithmetic:
    """RationalTime addition and subtraction."""

    def test_add_same_rate(self) -> None:
        """Addition at the same rate."""
        t1 = RationalTime(value=2400, rate=24)
        t2 = RationalTime(value=48, rate=24)
        result = t1 + t2
        assert result == RationalTime(value=2448, rate=24)
        assert result.to_seconds() == 102.0

    def test_add_example_from_spec(self) -> None:
        """Example from TASK-012 §15.1."""
        t1 = RationalTime(value=2400, rate=24)  # 100s at 24fps
        t2 = RationalTime(value=48, rate=24)  # 2s at 24fps
        t3 = t1 + t2
        assert t3 == RationalTime(value=2448, rate=24)
        assert t3.to_seconds() == 102.0
        assert t3.to_frames(fps=24) == 2448

    def test_add_rate_mismatch_raises(self) -> None:
        """Addition across rates must raise RationalTimeError."""
        with pytest.raises(RationalTimeError, match="different rates"):
            _ = RationalTime(value=2400, rate=24) + RationalTime(value=1, rate=1)

    def test_add_non_rationaltime_returns_not_implemented(self) -> None:
        """Addition with non-RationalTime returns NotImplemented."""
        result = RationalTime(value=24, rate=24).__add__(24)
        assert result is NotImplemented

    def test_sub_same_rate(self) -> None:
        """Subtraction at the same rate."""
        t1 = RationalTime(value=2448, rate=24)
        t2 = RationalTime(value=48, rate=24)
        result = t1 - t2
        assert result == RationalTime(value=2400, rate=24)

    def test_sub_rate_mismatch_raises(self) -> None:
        """Subtraction across rates must raise RationalTimeError."""
        with pytest.raises(RationalTimeError, match="different rates"):
            _ = RationalTime(value=2400, rate=24) - RationalTime(value=1, rate=1)

    def test_sub_negative_result_raises(self) -> None:
        """Subtraction that would go negative must raise."""
        with pytest.raises(RationalTimeError, match="negative"):
            _ = RationalTime(value=48, rate=24) - RationalTime(value=100, rate=24)

    def test_sub_non_rationaltime_returns_not_implemented(self) -> None:
        """Subtraction with non-RationalTime returns NotImplemented."""
        result = RationalTime(value=24, rate=24).__sub__(24)
        assert result is NotImplemented

    def test_add_zero(self) -> None:
        """Adding zero returns the same value."""
        t = RationalTime(value=2400, rate=24)
        zero = RationalTime(value=0, rate=24)
        assert (t + zero) == t

    def test_sub_same_time_is_zero(self) -> None:
        """Subtracting a time from itself produces zero."""
        t = RationalTime(value=2400, rate=24)
        assert (t - t) == RationalTime(value=0, rate=24)
        assert (t - t).is_zero()


class TestRationalTimeConversion:
    """RationalTime conversion helpers."""

    def test_to_seconds(self) -> None:
        """to_seconds returns value / rate as float."""
        t = RationalTime(value=2400, rate=24)
        assert t.to_seconds() == 100.0

    def test_to_seconds_fractional(self) -> None:
        """to_seconds with fractional result."""
        t = RationalTime(value=12, rate=24)
        assert t.to_seconds() == 0.5

    def test_to_frames_same_rate(self) -> None:
        """to_frames at the same rate returns value."""
        t = RationalTime(value=2400, rate=24)
        assert t.to_frames(fps=24) == 2400

    def test_to_frames_different_rate(self) -> None:
        """to_frames at a different rate."""
        t = RationalTime(value=2400, rate=24)  # 100s
        # 100s at 30fps = 3000 frames
        assert t.to_frames(fps=30) == 3000

    def test_to_frames_zero_fps_raises(self) -> None:
        """to_frames with fps <= 0 must raise."""
        with pytest.raises(RationalTimeError, match="Frames-per-second"):
            RationalTime(value=2400, rate=24).to_frames(fps=0)

    def test_convert_rate_same(self) -> None:
        """convert_rate to the same rate returns equal value."""
        t = RationalTime(value=2400, rate=24)
        c = t.convert_rate(24)
        assert c == t
        assert c.rate == 24

    def test_convert_rate_higher(self) -> None:
        """convert_rate to a higher rate using cross-multiplication."""
        t = RationalTime(value=24, rate=24)  # 1s
        c = t.convert_rate(48)
        assert c == RationalTime(value=48, rate=48)
        assert c.to_seconds() == 1.0

    def test_convert_rate_lower(self) -> None:
        """convert_rate to a lower rate (rounding down)."""
        t = RationalTime(value=48, rate=48)  # 1s
        c = t.convert_rate(24)
        assert c == RationalTime(value=24, rate=24)
        assert c.to_seconds() == 1.0

    def test_convert_rate_rounding(self) -> None:
        """Cross-multiplication rounding: 1 tick at 24fps → 0 ticks at 48fps."""
        # 1/24 of a second at 48fps = 48/24 = 2 ticks? Wait: 1*48//24 = 2
        t = RationalTime(value=1, rate=24)
        c = t.convert_rate(48)
        assert c.value == 2  # 1 * 48 // 24 = 2

    def test_convert_rate_zero_new_rate_raises(self) -> None:
        """convert_rate with rate <= 0 must raise."""
        with pytest.raises(RationalTimeError, match="Target rate"):
            RationalTime(value=2400, rate=24).convert_rate(0)

    def test_is_zero_true(self) -> None:
        """is_zero returns True for value=0."""
        assert RationalTime(value=0, rate=24).is_zero()

    def test_is_zero_false(self) -> None:
        """is_zero returns False for value > 0."""
        assert not RationalTime(value=24, rate=24).is_zero()


class TestRationalTimeSerialization:
    """RationalTime to_dict / from_dict roundtrip."""

    def test_to_dict(self) -> None:
        """to_dict must produce alphabetically sorted keys."""
        t = RationalTime(value=2400, rate=24)
        d = t.to_dict()
        assert d == {"rate": 24, "value": 2400}
        # Keys must be alphabetically sorted: rate < value
        assert list(d.keys()) == ["rate", "value"]

    def test_from_dict(self) -> None:
        """from_dict must reconstruct the same value."""
        d = {"rate": 24, "value": 2400}
        t = RationalTime.from_dict(d)
        assert t == RationalTime(value=2400, rate=24)

    def test_roundtrip(self) -> None:
        """Serialization roundtrip must produce the same value."""
        t = RationalTime(value=2400, rate=24)
        d = t.to_dict()
        t2 = RationalTime.from_dict(d)
        assert t == t2
        assert t.value == t2.value
        assert t.rate == t2.rate

    def test_from_dict_missing_key_raises(self) -> None:
        """from_dict with missing keys must raise."""
        with pytest.raises(RationalTimeError, match="Cannot deserialize"):
            RationalTime.from_dict({"value": 2400})

    def test_from_dict_invalid_type_raises(self) -> None:
        """from_dict with invalid value types must raise."""
        with pytest.raises(RationalTimeError, match="Cannot deserialize"):
            RationalTime.from_dict({"value": "abc", "rate": 24})

    def test_string_representation(self) -> None:
        """String representation must be value/rate + 's'."""
        t = RationalTime(value=2400, rate=24)
        assert str(t) == "2400/24s"


# ===================================================================
# TimeRange tests
# ===================================================================


class TestTimeRangeConstruction:
    """TimeRange construction and validation."""

    def test_construct_valid(self) -> None:
        """Valid construction."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert tr.start_time == RationalTime(value=240, rate=24)
        assert tr.duration == RationalTime(value=480, rate=24)

    def test_construct_zero_duration(self) -> None:
        """Zero duration is allowed."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=0, rate=24),
        )
        assert tr.duration.is_zero()

    def test_rate_mismatch_raises(self) -> None:
        """Rate mismatch between start and duration must raise."""
        with pytest.raises(TimeRangeError, match="same rate"):
            TimeRange(
                start_time=RationalTime(value=240, rate=24),
                duration=RationalTime(value=480, rate=48),
            )

    def test_negative_duration_raises(self) -> None:
        """Negative duration must raise."""
        neg_duration = RationalTime(value=0, rate=24)
        object.__setattr__(neg_duration, "value", -1)
        with pytest.raises(TimeRangeError, match=r"duration.*>= 0"):
            TimeRange(
                start_time=RationalTime(value=240, rate=24),
                duration=neg_duration,
            )

    def test_frozen_immutability(self) -> None:
        """TimeRange must be a frozen dataclass."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        with pytest.raises(AttributeError):
            # noinspection PyDataclass
            tr.start_time = RationalTime(value=0, rate=24)  # type: ignore[misc]


class TestTimeRangeProperties:
    """TimeRange end_time property."""

    def test_end_time(self) -> None:
        """end_time must be start_time + duration."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert tr.end_time == RationalTime(value=720, rate=24)

    def test_end_time_zero_duration(self) -> None:
        """With zero duration, end_time == start_time."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=0, rate=24),
        )
        assert tr.end_time == RationalTime(value=240, rate=24)

    def test_example_from_spec(self) -> None:
        """Example from TASK-012 §15.2."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert tr.end_time == RationalTime(value=720, rate=24)


class TestTimeRangeOverlap:
    """TimeRange overlap detection."""

    def test_overlapping_ranges(self) -> None:
        """Two overlapping ranges must return True."""
        tr1 = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=480, rate=24),
            duration=RationalTime(value=240, rate=24),
        )
        assert tr1.overlaps(tr2)

    def test_non_overlapping_ranges(self) -> None:
        """Non-overlapping ranges must return False."""
        tr1 = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=240, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=480, rate=24),
            duration=RationalTime(value=240, rate=24),
        )
        assert not tr1.overlaps(tr2)

    def test_touching_at_start(self) -> None:
        """Ranges that touch at end_time / start_time are NOT overlapping."""
        tr1 = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=240, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=480, rate=24),
            duration=RationalTime(value=240, rate=24),
        )
        # tr1 ends at 480, tr2 starts at 480 — no overlap
        assert not tr1.overlaps(tr2)

    def test_one_contains_other(self) -> None:
        """When one range fully contains another, they overlap."""
        tr1 = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=1000, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert tr1.overlaps(tr2)

    def test_rate_mismatch_overlap_raises(self) -> None:
        """Overlap detection across rates must raise."""
        tr1 = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=1, rate=1),
            duration=RationalTime(value=2, rate=1),
        )
        with pytest.raises(TimeRangeError, match="different rates"):
            tr1.overlaps(tr2)


class TestTimeRangeContainment:
    """TimeRange containment checks."""

    def test_contains_time_inside(self) -> None:
        """Contains must return True for points inside the range."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert tr.contains(RationalTime(value=360, rate=24))

    def test_contains_time_at_start(self) -> None:
        """Contains must return True at start (inclusive)."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert tr.contains(RationalTime(value=240, rate=24))

    def test_contains_time_at_end_exclusive(self) -> None:
        """Contains must return False at end (exclusive)."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        # end_time = 720
        assert not tr.contains(RationalTime(value=720, rate=24))

    def test_contains_time_before(self) -> None:
        """Contains must return False before start."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert not tr.contains(RationalTime(value=0, rate=24))

    def test_contains_time_after(self) -> None:
        """Contains must return False after end."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert not tr.contains(RationalTime(value=720, rate=24))

    def test_contains_range_inside(self) -> None:
        """Full containment of a sub-range."""
        outer = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=1000, rate=24),
        )
        inner = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert outer.contains_range(inner)

    def test_contains_range_partial(self) -> None:
        """Partial overlap is not containment."""
        outer = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=240, rate=24),
        )
        inner = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert not outer.contains_range(inner)

    def test_contains_rate_mismatch_raises(self) -> None:
        """Containment across rates must raise."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        with pytest.raises(TimeRangeError, match="across rates"):
            tr.contains(RationalTime(value=10, rate=1))


class TestTimeRangeIntersection:
    """TimeRange intersects (alias for overlaps)."""

    def test_intersects_true(self) -> None:
        """Intersects returns True for overlapping ranges."""
        tr1 = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=50, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        assert tr1.intersects(tr2)

    def test_intersects_false(self) -> None:
        """Intersects returns False for non-overlapping ranges."""
        tr1 = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=200, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        assert not tr1.intersects(tr2)

    def test_intersects_equals_overlaps(self) -> None:
        """Intersects must behave identically to overlaps."""
        tr1 = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        tr2 = TimeRange(
            start_time=RationalTime(value=50, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        assert tr1.intersects(tr2) == tr1.overlaps(tr2)

        tr3 = TimeRange(
            start_time=RationalTime(value=200, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        assert tr1.intersects(tr3) == tr1.overlaps(tr3)


class TestTimeRangeSerialization:
    """TimeRange to_dict / from_dict roundtrip."""

    def test_to_dict(self) -> None:
        """to_dict must produce alphabetically sorted keys."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        d = tr.to_dict()
        assert list(d.keys()) == ["duration", "start_time"]
        assert d["duration"] == {"rate": 24, "value": 480}
        assert d["start_time"] == {"rate": 24, "value": 240}

    def test_from_dict(self) -> None:
        """from_dict must reconstruct the same value."""
        d = {
            "duration": {"rate": 24, "value": 480},
            "start_time": {"rate": 24, "value": 240},
        }
        tr = TimeRange.from_dict(d)
        assert tr.start_time == RationalTime(value=240, rate=24)
        assert tr.duration == RationalTime(value=480, rate=24)

    def test_roundtrip(self) -> None:
        """Serialization roundtrip must produce the same value."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        d = tr.to_dict()
        tr2 = TimeRange.from_dict(d)
        assert tr == tr2

    def test_from_dict_missing_key_raises(self) -> None:
        """from_dict with missing keys must raise."""
        with pytest.raises(TimeRangeError, match="Cannot deserialize"):
            TimeRange.from_dict({"start_time": {"rate": 24, "value": 240}})

    def test_string_representation(self) -> None:
        """String representation must be [start, end)."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=480, rate=24),
        )
        assert str(tr) == "[240/24s, 720/24s)"


# ===================================================================
# Exception hierarchy tests
# ===================================================================


class TestExceptionHierarchy:
    """Timeline exception hierarchy structure."""

    def test_timeline_error_is_exception(self) -> None:
        """TimelineError must inherit from Exception."""
        assert issubclass(TimelineError, Exception)

    def test_validation_error_is_timeline_error(self) -> None:
        """TimelineValidationError must be a TimelineError."""
        assert issubclass(TimelineValidationError, TimelineError)

    def test_overlap_error_is_validation_error(self) -> None:
        """TimelineOverlapError must be a TimelineValidationError."""
        assert issubclass(TimelineOverlapError, TimelineValidationError)

    def test_track_error_is_validation_error(self) -> None:
        """TimelineTrackError must be a TimelineValidationError."""
        assert issubclass(TimelineTrackError, TimelineValidationError)

    def test_not_found_error_catchable_as_timeline_error(self) -> None:
        """TimelineNotFoundError must be catchable by except TimelineError."""
        assert issubclass(TimelineNotFoundError, TimelineError)

    def test_duplicate_error_catchable_as_timeline_error(self) -> None:
        """TimelineDuplicateError must be catchable by except TimelineError."""
        assert issubclass(TimelineDuplicateError, TimelineError)

    def test_rational_time_error_is_validation_error(self) -> None:
        """RationalTimeError must be a TimelineValidationError."""
        assert issubclass(RationalTimeError, TimelineValidationError)

    def test_time_range_error_is_validation_error(self) -> None:
        """TimeRangeError must be a TimelineValidationError."""
        assert issubclass(TimeRangeError, TimelineValidationError)

    def test_rational_time_error_path_is_rational_time(self) -> None:
        """RationalTimeError must have path='RationalTime'."""
        err = RationalTimeError("test")
        assert err.path == "RationalTime"

    def test_time_range_error_path_is_time_range(self) -> None:
        """TimeRangeError must have path='TimeRange'."""
        err = TimeRangeError("test")
        assert err.path == "TimeRange"

    def test_error_message_preserved(self) -> None:
        """Exception message must be preserved."""
        msg = "Custom error message"
        err = TimelineError(msg)
        assert str(err) == msg
        assert err.args[0] == msg

    def test_error_path_preserved(self) -> None:
        """Exception path attribute must be preserved."""
        err = TimelineValidationError("test", path="scenes[0]")
        assert err.path == "scenes[0]"

    def test_error_rule_id_preserved(self) -> None:
        """Exception rule_id attribute must be preserved."""
        err = TimelineValidationError("test", rule_id="TV-001")
        assert err.rule_id == "TV-001"

    def test_overlap_error_segment_ids(self) -> None:
        """TimelineOverlapError must store segment IDs."""
        err = TimelineOverlapError(
            "overlap",
            segment_a_id="seg-001",
            segment_b_id="seg-002",
        )
        assert err.segment_a_id == "seg-001"
        assert err.segment_b_id == "seg-002"

    def test_track_error_attributes(self) -> None:
        """TimelineTrackError must store track_kind and segment_type."""
        err = TimelineTrackError(
            "mismatch",
            track_kind="video",
            segment_type="NarrationClip",
        )
        assert err.track_kind == "video"
        assert err.segment_type == "NarrationClip"

    def test_not_found_error_attributes(self) -> None:
        """TimelineNotFoundError must store object_id and object_type."""
        err = TimelineNotFoundError(
            "not found",
            object_id="scene-001",
            object_type="scene",
        )
        assert err.object_id == "scene-001"
        assert err.object_type == "scene"

    def test_duplicate_error_attributes(self) -> None:
        """TimelineDuplicateError must store object_id and object_type."""
        err = TimelineDuplicateError(
            "duplicate",
            object_id="scene-001",
            object_type="scene",
        )
        assert err.object_id == "scene-001"
        assert err.object_type == "scene"

    def test_overlap_error_has_rule_tv009(self) -> None:
        """TimelineOverlapError must set rule_id='TV-009'."""
        err = TimelineOverlapError("test")
        assert err.rule_id == "TV-009"

    def test_track_error_has_rule_tv008(self) -> None:
        """TimelineTrackError must set rule_id='TV-008'."""
        err = TimelineTrackError("test")
        assert err.rule_id == "TV-008"

    def test_rational_time_error_has_rule_tv013(self) -> None:
        """RationalTimeError must set rule_id='TV-013'."""
        err = RationalTimeError("test")
        assert err.rule_id == "TV-013"

    def test_time_range_error_has_rule_tv014(self) -> None:
        """TimeRangeError must set rule_id='TV-014'."""
        err = TimeRangeError("test")
        assert err.rule_id == "TV-014"


# ===================================================================
# Integration / edge-case tests
# ===================================================================


class TestRationalTimeEdgeCases:
    """Edge-case scenarios for RationalTime."""

    def test_large_values(self) -> None:
        """Very large tick values."""
        t = RationalTime(value=10**9, rate=24)
        assert t.to_seconds() == 10**9 / 24

    def test_rate_conversion_chain(self) -> None:
        """Chained rate conversions must be stable."""
        t = RationalTime(value=2400, rate=24)
        c1 = t.convert_rate(48)
        c2 = c1.convert_rate(24)
        # Roundtrip may lose precision due to truncation
        assert c2.value == t.value

    def test_ordering_chain(self) -> None:
        """Ordering across multiple values."""
        times = [
            RationalTime(value=0, rate=24),
            RationalTime(value=24, rate=24),
            RationalTime(value=48, rate=24),
            RationalTime(value=72, rate=24),
        ]
        for i in range(len(times) - 1):
            assert times[i] < times[i + 1]

    def test_float_seconds_display_only(self) -> None:
        """to_seconds returns float but only for display — internal is int."""
        t = RationalTime(value=12, rate=24)
        seconds = t.to_seconds()
        assert seconds == 0.5
        assert isinstance(seconds, float)

    def test_equality_cross_rate_via_reduction(self) -> None:
        """Cross-rate equality via rational comparison."""
        # 48/48 = 1s and 24/24 = 1s
        assert RationalTime(value=48, rate=48) == RationalTime(value=24, rate=24)
        # 1/24 ≈ 0.0417s and 2/48 = 0.0417s
        assert RationalTime(value=1, rate=24) == RationalTime(value=2, rate=48)


class TestTimeRangeEdgeCases:
    """Edge-case scenarios for TimeRange."""

    def test_empty_range(self) -> None:
        """Zero-duration range."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=0, rate=24),
        )
        assert tr.start_time == tr.end_time
        assert not tr.overlaps(tr)  # End-exclusive: [0,0) overlaps nothing

    def test_full_coverage(self) -> None:
        """Range from 0 to max."""
        tr = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=24 * 3600, rate=24),
        )  # 1 hour
        assert not tr.contains(RationalTime(value=24 * 3600, rate=24))  # exclusive end

    def test_single_tick_range(self) -> None:
        """Range of a single tick (1/24s)."""
        tr = TimeRange(
            start_time=RationalTime(value=240, rate=24),
            duration=RationalTime(value=1, rate=24),
        )
        assert tr.contains(RationalTime(value=240, rate=24))
        assert not tr.contains(RationalTime(value=241, rate=24))

    def test_multiple_overlaps_all_detected(self) -> None:
        """Check multiple overlapping scenarios."""
        base = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=100, rate=24),
        )
        neg_start = RationalTime(value=0, rate=24)
        object.__setattr__(neg_start, "value", -10)
        scenarios: list[tuple[TimeRange, bool]] = [
            # Inside
            (
                TimeRange(
                    start_time=RationalTime(value=10, rate=24),
                    duration=RationalTime(value=10, rate=24),
                ),
                True,
            ),
            # Before
            (
                TimeRange(
                    start_time=RationalTime(value=0, rate=24),
                    duration=RationalTime(value=0, rate=24),
                ),
                False,
            ),
            # After
            (
                TimeRange(
                    start_time=RationalTime(value=100, rate=24),
                    duration=RationalTime(value=0, rate=24),
                ),
                False,
            ),
            # Overlapping start
            (
                TimeRange(
                    start_time=RationalTime(value=50, rate=24),
                    duration=RationalTime(value=100, rate=24),
                ),
                True,
            ),
            # Just after
            (
                TimeRange(
                    start_time=RationalTime(value=100, rate=24),
                    duration=RationalTime(value=10, rate=24),
                ),
                False,
            ),
            # Just before
            (
                TimeRange(
                    start_time=neg_start,
                    duration=RationalTime(value=10, rate=24),
                ),
                False,
            ),
        ]
        for other, expected in scenarios:
            try:
                result = base.overlaps(other)
            except (RationalTimeError, TimeRangeError):
                result = False
            assert result == expected, f"Expected overlaps={expected} for {other}"


# ===================================================================
# Response tests (RationalTime as key in dicts)
# ===================================================================


class TestRationalTimeAsDictKey:
    """RationalTime must be usable as a dictionary key."""

    def test_in_dict(self) -> None:
        """RationalTime can be used as a dict key."""
        d: dict[RationalTime, str] = {
            RationalTime(value=0, rate=24): "start",
            RationalTime(value=2400, rate=24): "end",
        }
        assert d[RationalTime(value=0, rate=24)] == "start"
        assert d[RationalTime(value=2400, rate=24)] == "end"

    def test_in_set(self) -> None:
        """RationalTime can be used in a set."""
        s = {
            RationalTime(value=0, rate=24),
            RationalTime(value=24, rate=24),
            RationalTime(value=48, rate=24),
        }
        assert len(s) == 3
        assert RationalTime(value=24, rate=24) in s


# ===================================================================
# Milestone 2 — Transform tests
# ===================================================================


class TestTransform:
    """Transform construction, serialization, equality."""

    def test_construct_minimal(self) -> None:
        """Construct with only required position."""
        t = Transform(position={"x": 100.0, "y": 200.0})
        assert t.position == {"x": 100.0, "y": 200.0}
        assert t.scale is None
        assert t.rotation == 0.0
        assert t.opacity == 1.0
        assert t.anchor is None
        assert t.size is None

    def test_construct_full(self) -> None:
        """Construct with all fields."""
        t = Transform(
            position={"x": 100.0, "y": 200.0},
            scale={"x": 2.0, "y": 2.0},
            rotation=45.0,
            opacity=0.5,
            anchor={"x": 0.5, "y": 0.5},
            size={"width": 1920, "height": 1080},
        )
        assert t.position == {"x": 100.0, "y": 200.0}
        assert t.scale == {"x": 2.0, "y": 2.0}
        assert t.rotation == 45.0
        assert t.opacity == 0.5

    def test_to_dict(self) -> None:
        """to_dict produces alphabetically sorted keys."""
        t = Transform(position={"x": 100.0, "y": 200.0}, opacity=0.5)
        d = t.to_dict()
        assert d["opacity"] == 0.5
        assert d["position"] == {"x": 100.0, "y": 200.0}
        assert list(d.keys()) == sorted(d.keys())

    def test_from_dict(self) -> None:
        """from_dict reconstructs the same Transform."""
        d = {"position": {"x": 100.0, "y": 200.0}, "opacity": 0.5}
        t = Transform.from_dict(d)
        assert t.position == {"x": 100.0, "y": 200.0}
        assert t.opacity == 0.5

    def test_roundtrip(self) -> None:
        """Serialization roundtrip produces equal instance."""
        orig = Transform(position={"x": 100.0, "y": 200.0}, scale={"x": 2.0, "y": 2.0})
        assert Transform.from_dict(orig.to_dict()) == orig

    def test_equality(self) -> None:
        """Equal Transforms compare equal."""
        a = Transform(position={"x": 0.0, "y": 0.0})
        b = Transform(position={"x": 0.0, "y": 0.0})
        assert a == b

    def test_inequality(self) -> None:
        """Different Transforms compare not equal."""
        a = Transform(position={"x": 0.0, "y": 0.0})
        b = Transform(position={"x": 100.0, "y": 0.0})
        assert a != b


# ===================================================================
# Milestone 2 — Transition tests
# ===================================================================


class TestTransition:
    """Transition construction, validation, serialization."""

    def test_construct_valid(self) -> None:
        """Construct with valid transition_type and direction."""
        t = Transition(
            id="tran-001",
            transition_type="crossfade",
            duration=RationalTime(value=24, rate=24),
        )
        assert t.transition_type == "crossfade"
        assert t.direction == "in-out"

    def test_invalid_transition_type_raises(self) -> None:
        """Invalid transition_type must raise TransitionError."""
        with pytest.raises(TransitionError, match="Invalid transition_type"):
            Transition(
                id="tran-x",
                transition_type="invalid-type",
                duration=RationalTime(value=24, rate=24),
            )

    def test_invalid_direction_raises(self) -> None:
        """Invalid direction must raise TransitionError."""
        with pytest.raises(TransitionError, match="Invalid direction"):
            Transition(
                id="tran-x",
                transition_type="crossfade",
                duration=RationalTime(value=24, rate=24),
                direction="invalid",
            )

    def test_all_transition_types_valid(self) -> None:
        """All TRANSITION_TYPES must be accepted."""
        for tt in TRANSITION_TYPES:
            t = Transition(
                id=f"tran-{tt}",
                transition_type=tt,
                duration=RationalTime(value=24, rate=24),
            )
            assert t.transition_type == tt

    def test_to_dict(self) -> None:
        """to_dict produces alphabetically sorted keys."""
        t = Transition(
            id="tran-001",
            transition_type="crossfade",
            duration=RationalTime(value=24, rate=24),
            direction="in",
        )
        d = t.to_dict()
        assert d["transition_type"] == "crossfade"
        assert d["duration"] == {"rate": 24, "value": 24}
        assert list(d.keys()) == sorted(d.keys())

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = Transition(
            id="tran-001",
            transition_type="wipe-left",
            duration=RationalTime(value=12, rate=24),
            direction="out",
            parameters={"angle": 90},
        )
        assert Transition.from_dict(orig.to_dict()) == orig


# ===================================================================
# Milestone 2 — Effect tests
# ===================================================================


class TestEffect:
    """Effect construction and serialization."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        e = Effect(id="eff-001", effect_type="drop-shadow")
        assert e.enabled is True
        assert e.parameters is None
        assert e.timeline_range is None

    def test_construct_full(self) -> None:
        """Construct with all optional fields."""
        tr = TimeRange(
            start_time=RationalTime(value=0, rate=24),
            duration=RationalTime(value=48, rate=24),
        )
        e = Effect(
            id="eff-002",
            effect_type="blur",
            enabled=False,
            parameters={"radius": 5},
            timeline_range=tr,
            metadata={"author": "test"},
        )
        assert e.enabled is False
        assert e.parameters == {"radius": 5}

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = Effect(
            id="eff-001",
            effect_type="custom",
            enabled=True,
            parameters={"intensity": 0.8},
        )
        assert Effect.from_dict(orig.to_dict()) == orig


# ===================================================================
# Milestone 2 — CameraMotion tests
# ===================================================================


class TestCameraMotion:
    """CameraMotion construction and serialization."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        cm = CameraMotion(
            start_frame={"x": 0.0, "y": 0.0, "scale": 1.0},
            end_frame={"x": 100.0, "y": 100.0, "scale": 1.5},
        )
        assert cm.easing == "linear"
        assert cm.motion_type is None

    def test_construct_full(self) -> None:
        """Construct with all fields."""
        cm = CameraMotion(
            start_frame={"x": 0.0, "y": 0.0},
            end_frame={"x": 100.0, "y": 100.0},
            easing="ease-in-out",
            motion_type="ken-burns-in",
        )
        assert cm.easing == "ease-in-out"
        assert cm.motion_type == "ken-burns-in"

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = CameraMotion(
            start_frame={"x": 0.0, "y": 0.0},
            end_frame={"x": 100.0, "y": 100.0},
            easing="ease-out",
        )
        assert CameraMotion.from_dict(orig.to_dict()) == orig


# ===================================================================
# Milestone 2 — Animation tests
# ===================================================================


class TestAnimation:
    """Animation construction and serialization."""

    def test_construct_minimal(self) -> None:
        """Construct with only required keyframes."""
        anim = Animation(keyframes=[])
        assert anim.loop is False
        assert anim.keyframes == []

    def test_construct_with_keyframes(self) -> None:
        """Construct with keyframe data."""
        anim = Animation(
            keyframes=[
                {"time": RationalTime(0, 24), "values": {"x": 0}, "easing": "linear"},
                {"time": RationalTime(24, 24), "values": {"x": 100}, "easing": "linear"},
            ],
            loop=True,
        )
        assert anim.loop is True
        assert len(anim.keyframes) == 2

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = Animation(
            keyframes=[
                {"time": RationalTime(0, 24), "values": {"x": 0}},
                {"time": RationalTime(24, 24), "values": {"x": 100}},
            ],
            loop=True,
        )
        restored = Animation.from_dict(orig.to_dict())
        assert restored.loop == orig.loop
        assert len(restored.keyframes) == 2


# ===================================================================
# Milestone 2 — Segment tests (construction + serialization)
# ===================================================================


class TestVideoClip:
    """VideoClip dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        vc = VideoClip(id="vc-001")
        assert vc.id == "vc-001"
        assert vc.asset_id == ""
        assert vc.speed == 1.0
        assert vc.aitl_schema == "VideoClip.1"

    def test_construct_full(self) -> None:
        """Construct with all fields."""
        vc = VideoClip(
            id="vc-002",
            name="Intro",
            asset_id="asset-001",
            source_range=TimeRange(
                start_time=RationalTime(0, 24),
                duration=RationalTime(2400, 24),
            ),
            timeline_range=TimeRange(
                start_time=RationalTime(0, 24),
                duration=RationalTime(2400, 24),
            ),
            transform=Transform(position={"x": 0.0, "y": 0.0}),
            speed=2.0,
            effects=[Effect(id="eff-001", effect_type="blur")],
            metadata={"key": "value"},
        )
        assert vc.asset_id == "asset-001"
        assert vc.speed == 2.0
        assert vc.effects is not None and len(vc.effects) == 1

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = VideoClip(
            id="vc-003",
            name="Test",
            asset_id="asset-002",
            timeline_range=TimeRange(
                start_time=RationalTime(0, 24),
                duration=RationalTime(100, 24),
            ),
        )
        restored = VideoClip.from_dict(orig.to_dict())
        assert restored.id == orig.id
        assert restored.name == orig.name
        assert restored.asset_id == orig.asset_id


class TestImageClip:
    """ImageClip dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        ic = ImageClip(id="ic-001")
        assert ic.aitl_schema == "ImageClip.1"
        assert ic.camera_motion is None

    def test_with_camera_motion(self) -> None:
        """Construct with camera motion."""
        ic = ImageClip(
            id="ic-002",
            asset_id="img-001",
            camera_motion=CameraMotion(
                start_frame={"x": 0.0, "y": 0.0},
                end_frame={"x": 100.0, "y": 100.0},
            ),
        )
        assert ic.camera_motion is not None

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = ImageClip(
            id="ic-003",
            asset_id="img-002",
            transform=Transform(position={"x": 100.0, "y": 200.0}),
        )
        restored = ImageClip.from_dict(orig.to_dict())
        assert restored.transform == orig.transform


class TestCaptionSegment:
    """CaptionSegment dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        cs = CaptionSegment(id="cap-001")
        assert cs.aitl_schema == "Caption.1"
        assert cs.text == ""
        assert cs.playback_behavior == "sequential"

    def test_with_text(self) -> None:
        """Construct with text."""
        cs = CaptionSegment(id="cap-002", text="Hello, world!")
        assert cs.text == "Hello, world!"

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = CaptionSegment(
            id="cap-003",
            text="Test caption",
            timeline_range=TimeRange(
                start_time=RationalTime(0, 24),
                duration=RationalTime(48, 24),
            ),
        )
        restored = CaptionSegment.from_dict(orig.to_dict())
        assert restored.text == orig.text


class TestSubtitleSegment:
    """SubtitleSegment dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        ss = SubtitleSegment(id="sub-001")
        assert ss.aitl_schema == "Subtitle.1"

    def test_with_style(self) -> None:
        """Construct with style."""
        ss = SubtitleSegment(
            id="sub-002",
            text="Subtitle text",
            style={"fontSize": 24, "color": "#FFFFFF"},
        )
        assert ss.style == {"fontSize": 24, "color": "#FFFFFF"}

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = SubtitleSegment(id="sub-003", text="Test")
        restored = SubtitleSegment.from_dict(orig.to_dict())
        assert restored.text == orig.text


class TestNarrationClip:
    """NarrationClip dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        nc = NarrationClip(id="nar-001")
        assert nc.aitl_schema == "NarrationClip.1"
        assert nc.volume == 1.0

    def test_with_voice(self) -> None:
        """Construct with voice."""
        nc = NarrationClip(id="nar-002", asset_id="audio-001", voice="en-US-Wavenet-D")
        assert nc.voice == "en-US-Wavenet-D"

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = NarrationClip(id="nar-003", asset_id="audio-002", volume=0.8)
        restored = NarrationClip.from_dict(orig.to_dict())
        assert restored.volume == 0.8


class TestMusicClip:
    """MusicClip dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        mc = MusicClip(id="mus-001")
        assert mc.aitl_schema == "MusicClip.1"
        assert mc.duck_groups is None

    def test_with_duck_groups(self) -> None:
        """Construct with duck groups."""
        mc = MusicClip(id="mus-002", asset_id="music-001", duck_groups=["voice"])
        assert mc.duck_groups == ["voice"]

    def test_with_fades(self) -> None:
        """Construct with fade in/out."""
        mc = MusicClip(
            id="mus-003",
            asset_id="music-002",
            fade_in=RationalTime(12, 24),
            fade_out=RationalTime(24, 24),
        )
        assert mc.fade_in == RationalTime(12, 24)
        assert mc.fade_out == RationalTime(24, 24)

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = MusicClip(id="mus-004", asset_id="music-003", volume=0.5)
        restored = MusicClip.from_dict(orig.to_dict())
        assert restored.volume == 0.5


class TestSFXClip:
    """SFXClip dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        sfx = SFXClip(id="sfx-001")
        assert sfx.aitl_schema == "SFXClip.1"
        assert sfx.volume == 1.0

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = SFXClip(id="sfx-002", asset_id="sfx-001", volume=0.3)
        restored = SFXClip.from_dict(orig.to_dict())
        assert restored.volume == 0.3


class TestEffectSegment:
    """EffectSegment dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        es = EffectSegment(id="efs-001")
        assert es.aitl_schema == "EffectSegment.1"

    def test_with_effect(self) -> None:
        """Construct with an effect."""
        es = EffectSegment(
            id="efs-002",
            effect=Effect(id="eff-inner", effect_type="blur"),
        )
        assert es.effect is not None
        assert es.effect.effect_type == "blur"

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = EffectSegment(
            id="efs-003",
            effect=Effect(id="eff-inner-2", effect_type="drop-shadow"),
        )
        restored = EffectSegment.from_dict(orig.to_dict())
        assert restored.effect is not None
        assert restored.effect.effect_type == "drop-shadow"


class TestCameraSegment:
    """CameraSegment dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        cs = CameraSegment(id="cms-001")
        assert cs.aitl_schema == "CameraSegment.1"

    def test_with_camera_motion(self) -> None:
        """Construct with camera motion."""
        cs = CameraSegment(
            id="cms-002",
            camera_motion=CameraMotion(
                start_frame={"x": 0.0, "y": 0.0},
                end_frame={"x": 100.0, "y": 100.0},
            ),
        )
        assert cs.camera_motion is not None

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = CameraSegment(
            id="cms-003",
            camera_motion=CameraMotion(
                start_frame={"x": 0.0, "y": 0.0},
                end_frame={"x": 100.0, "y": 0.0},
            ),
        )
        restored = CameraSegment.from_dict(orig.to_dict())
        assert restored.camera_motion is not None


class TestMotionSegment:
    """MotionSegment dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        ms = MotionSegment(id="mts-001")
        assert ms.aitl_schema == "MotionSegment.1"

    def test_with_animation(self) -> None:
        """Construct with animation."""
        ms = MotionSegment(
            id="mts-002",
            animation=Animation(keyframes=[{"values": {"x": 0}}]),
        )
        assert ms.animation is not None

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = MotionSegment(
            id="mts-003",
            animation=Animation(
                keyframes=[{"values": {"x": 0}}, {"values": {"x": 100}}],
                loop=True,
            ),
        )
        restored = MotionSegment.from_dict(orig.to_dict())
        assert restored.animation is not None
        assert restored.animation.loop is True


class TestGap:
    """Gap dataclass."""

    def test_construct_minimal(self) -> None:
        """Construct with only required fields."""
        g = Gap(id="gap-001")
        assert g.aitl_schema == "Gap.1"

    def test_with_timeline_range(self) -> None:
        """Construct with timeline range."""
        g = Gap(
            id="gap-002",
            timeline_range=TimeRange(
                start_time=RationalTime(0, 24),
                duration=RationalTime(48, 24),
            ),
        )
        assert g.timeline_range is not None

    def test_roundtrip(self) -> None:
        """Serialization roundtrip."""
        orig = Gap(id="gap-003", name="silence")
        restored = Gap.from_dict(orig.to_dict())
        assert restored.name == "silence"


# ===================================================================
# Milestone 2 — Segment deserialization dispatcher tests
# ===================================================================


class TestSegmentFromDict:
    """_segment_from_dict dispatch."""

    def test_video_clip_dispatch(self) -> None:
        """Dispatch to VideoClip."""
        data = {"aitl_schema": "VideoClip.1", "id": "vc-001"}
        seg = _segment_from_dict(data)
        assert isinstance(seg, VideoClip)
        assert seg.id == "vc-001"

    def test_image_clip_dispatch(self) -> None:
        """Dispatch to ImageClip."""
        seg = _segment_from_dict({"aitl_schema": "ImageClip.1", "id": "ic-001"})
        assert isinstance(seg, ImageClip)

    def test_caption_dispatch(self) -> None:
        """Dispatch to CaptionSegment."""
        seg = _segment_from_dict({"aitl_schema": "Caption.1", "id": "cap-001"})
        assert isinstance(seg, CaptionSegment)

    def test_subtitle_dispatch(self) -> None:
        """Dispatch to SubtitleSegment."""
        seg = _segment_from_dict({"aitl_schema": "Subtitle.1", "id": "sub-001"})
        assert isinstance(seg, SubtitleSegment)

    def test_narration_clip_dispatch(self) -> None:
        """Dispatch to NarrationClip."""
        seg = _segment_from_dict({"aitl_schema": "NarrationClip.1", "id": "nar-001"})
        assert isinstance(seg, NarrationClip)

    def test_music_clip_dispatch(self) -> None:
        """Dispatch to MusicClip."""
        seg = _segment_from_dict({"aitl_schema": "MusicClip.1", "id": "mus-001"})
        assert isinstance(seg, MusicClip)

    def test_sfx_clip_dispatch(self) -> None:
        """Dispatch to SFXClip."""
        seg = _segment_from_dict({"aitl_schema": "SFXClip.1", "id": "sfx-001"})
        assert isinstance(seg, SFXClip)

    def test_effect_segment_dispatch(self) -> None:
        """Dispatch to EffectSegment."""
        seg = _segment_from_dict({"aitl_schema": "EffectSegment.1", "id": "efs-001"})
        assert isinstance(seg, EffectSegment)

    def test_camera_segment_dispatch(self) -> None:
        """Dispatch to CameraSegment."""
        seg = _segment_from_dict({"aitl_schema": "CameraSegment.1", "id": "cms-001"})
        assert isinstance(seg, CameraSegment)

    def test_motion_segment_dispatch(self) -> None:
        """Dispatch to MotionSegment."""
        seg = _segment_from_dict({"aitl_schema": "MotionSegment.1", "id": "mts-001"})
        assert isinstance(seg, MotionSegment)

    def test_gap_dispatch(self) -> None:
        """Dispatch to Gap."""
        seg = _segment_from_dict({"aitl_schema": "Gap.1", "id": "gap-001"})
        assert isinstance(seg, Gap)

    def test_unknown_schema_raises(self) -> None:
        """Unknown schema raises TimelineValidationError."""
        with pytest.raises(TimelineValidationError, match="Unknown segment schema"):
            _segment_from_dict({"aitl_schema": "Unknown.1", "id": "x"})


# ===================================================================
# Milestone 2 — Track tests
# ===================================================================


class _TestHelpers:
    """Helper factory methods for Track/Scene/Timeline tests."""

    @staticmethod
    def make_tr(start: int = 0, duration: int = 100) -> TimeRange:
        """Create a TimeRange at 24fps."""
        return TimeRange(
            start_time=RationalTime(start, 24),
            duration=RationalTime(duration, 24),
        )

    @staticmethod
    def make_video_segment(
        seg_id: str = "seg-v",
        start: int = 0,
        duration: int = 100,
    ) -> VideoClip:
        """Create a VideoClip with timeline_range."""
        return VideoClip(
            id=seg_id,
            asset_id="asset-v",
            timeline_range=_TestHelpers.make_tr(start, duration),
        )

    @staticmethod
    def make_audio_segment(
        seg_id: str = "seg-a",
        start: int = 0,
        duration: int = 100,
    ) -> NarrationClip:
        """Create a NarrationClip with timeline_range."""
        return NarrationClip(
            id=seg_id,
            asset_id="asset-a",
            timeline_range=_TestHelpers.make_tr(start, duration),
        )

    @staticmethod
    def make_gap(seg_id: str = "seg-g", start: int = 0, duration: int = 50) -> Gap:
        """Create a Gap with timeline_range."""
        return Gap(
            id=seg_id,
            timeline_range=_TestHelpers.make_tr(start, duration),
        )

    @staticmethod
    def make_track(
        track_id: str = "trk-001",
        kind: str = TRACK_KIND_VIDEO,
    ) -> Track:
        """Create an empty Track."""
        return Track(id=track_id, kind=kind)


class TestTrack:
    """Track construction, segment management, validation."""

    def test_construct_valid(self) -> None:
        """Construct a valid track."""
        t = Track(id="trk-001", kind=TRACK_KIND_VIDEO, name="Main Video")
        assert t.kind == TRACK_KIND_VIDEO
        assert t.segments == []

    def test_invalid_kind_raises(self) -> None:
        """Invalid track kind must raise TrackError."""
        with pytest.raises(TrackError, match="Invalid track kind"):
            Track(id="trk-x", kind="invalid")

    def test_add_video_segment_to_video_track(self) -> None:
        """VideoClip can be added to a video track."""
        t = _TestHelpers.make_track()
        seg = _TestHelpers.make_video_segment()
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_add_audio_segment_to_video_track_raises(self) -> None:
        """NarrationClip on video track must raise TimelineTrackError."""
        t = _TestHelpers.make_track()
        seg = _TestHelpers.make_audio_segment()
        with pytest.raises(TimelineTrackError, match="not allowed"):
            t.add_segment(seg)

    def test_add_segment_without_timeline_range_raises(self) -> None:
        """Segment without timeline_range must raise TimelineValidationError."""
        t = _TestHelpers.make_track()
        seg = VideoClip(id="seg-no-tr", asset_id="a")
        with pytest.raises(TimelineValidationError, match="timeline_range"):
            t.add_segment(seg)

    def test_gap_on_any_track_kind(self) -> None:
        """Gap can be added to any track kind."""
        for kind in (TRACK_KIND_VIDEO, TRACK_KIND_CAPTION, TRACK_KIND_AUDIO, TRACK_KIND_EFFECTS):
            t = _TestHelpers.make_track(track_id=f"trk-{kind}", kind=kind)
            gap = _TestHelpers.make_gap()
            t.add_segment(gap)  # Should not raise

    def test_overlapping_segments_raises(self) -> None:
        """Overlapping segments must raise TimelineOverlapError."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 100))
        with pytest.raises(TimelineOverlapError, match="overlap"):
            t.add_segment(_TestHelpers.make_video_segment("seg-2", 50, 100))

    def test_non_overlapping_segments_allowed(self) -> None:
        """Non-overlapping segments can coexist."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 100))
        t.add_segment(_TestHelpers.make_video_segment("seg-2", 100, 100))
        assert len(t.segments) == 2

    def test_gap_does_not_count_as_overlap(self) -> None:
        """Gap does not cause overlap with adjacent segments."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        t.add_segment(_TestHelpers.make_gap("gap-1", 50, 50))
        t.add_segment(_TestHelpers.make_video_segment("seg-2", 100, 50))
        assert not t.has_overlaps()

    def test_remove_segment(self) -> None:
        """Remove segment by ID returns the segment."""
        t = _TestHelpers.make_track()
        seg = _TestHelpers.make_video_segment("seg-to-remove")
        t.add_segment(seg)
        removed = t.remove_segment("seg-to-remove")
        assert removed == seg
        assert len(t.segments) == 0

    def test_remove_nonexistent_segment_raises(self) -> None:
        """Removing nonexistent segment must raise TimelineNotFoundError."""
        t = _TestHelpers.make_track()
        with pytest.raises(TimelineNotFoundError, match="not found"):
            t.remove_segment("nonexistent")

    def test_get_segment_found(self) -> None:
        """get_segment returns the segment when found."""
        t = _TestHelpers.make_track()
        seg = _TestHelpers.make_video_segment("seg-find")
        t.add_segment(seg)
        assert t.get_segment("seg-find") == seg

    def test_get_segment_not_found(self) -> None:
        """get_segment returns None when not found."""
        t = _TestHelpers.make_track()
        assert t.get_segment("nonexistent") is None

    def test_total_duration_empty(self) -> None:
        """Empty track has zero duration."""
        t = _TestHelpers.make_track()
        assert t.total_duration().is_zero()

    def test_total_duration_with_segments(self) -> None:
        """Total duration is max end_time across segments."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        t.add_segment(_TestHelpers.make_video_segment("seg-2", 100, 200))
        # max end_time = 100 + 200 = 300
        assert t.total_duration() == RationalTime(300, 24)

    def test_has_overlaps_true(self) -> None:
        """has_overlaps returns True for overlapping segments in list."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 100))
        # Directly append overlapping segment to bypass add_segment validation
        overlapper = _TestHelpers.make_video_segment("seg-2", 50, 100)
        t.segments.append(overlapper)
        assert t.has_overlaps()

    def test_has_overlaps_false(self) -> None:
        """has_overlaps returns False for non-overlapping segments."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        t.add_segment(_TestHelpers.make_video_segment("seg-2", 50, 50))
        assert not t.has_overlaps()

    def test_serialization_roundtrip(self) -> None:
        """Track to_dict/from_dict roundtrip."""
        t = _TestHelpers.make_track(track_id="trk-rt", kind=TRACK_KIND_VIDEO)
        t.add_segment(_TestHelpers.make_video_segment("seg-rt-1", 0, 100))
        t.add_segment(_TestHelpers.make_video_segment("seg-rt-2", 100, 100))
        restored = Track.from_dict(t.to_dict())
        assert restored.id == t.id
        assert restored.kind == t.kind
        assert len(restored.segments) == 2

    def test_segments_sorted_after_add(self) -> None:
        """Segments must be in temporal order after add."""
        t = _TestHelpers.make_track()
        t.add_segment(_TestHelpers.make_video_segment("seg-late", 100, 50))
        t.add_segment(_TestHelpers.make_video_segment("seg-early", 0, 50))
        assert t.segments[0].id == "seg-early"
        assert t.segments[1].id == "seg-late"

    def test_caption_track_allows_caption(self) -> None:
        """CaptionSegment can be added to a caption track."""
        t = _TestHelpers.make_track(track_id="cap-trk", kind=TRACK_KIND_CAPTION)
        seg = CaptionSegment(
            id="cap-seg",
            text="Hello",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_caption_track_allows_subtitle(self) -> None:
        """SubtitleSegment can be added to a caption track."""
        t = _TestHelpers.make_track(track_id="sub-trk", kind=TRACK_KIND_CAPTION)
        seg = SubtitleSegment(
            id="sub-seg",
            text="Sub",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_audio_track_allows_narration(self) -> None:
        """NarrationClip can be added to an audio track."""
        t = _TestHelpers.make_track(track_id="aud-trk", kind=TRACK_KIND_AUDIO)
        seg = _TestHelpers.make_audio_segment("nar-seg", 0, 100)
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_audio_track_allows_music(self) -> None:
        """MusicClip can be added to an audio track."""
        t = _TestHelpers.make_track(track_id="mus-trk", kind=TRACK_KIND_AUDIO)
        seg = MusicClip(
            id="mus-seg",
            asset_id="music-a",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_audio_track_allows_sfx(self) -> None:
        """SFXClip can be added to an audio track."""
        t = _TestHelpers.make_track(track_id="sfx-trk", kind=TRACK_KIND_AUDIO)
        seg = SFXClip(
            id="sfx-seg",
            asset_id="sfx-a",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_effects_track_allows_effect_segment(self) -> None:
        """EffectSegment can be added to an effects track."""
        t = _TestHelpers.make_track(track_id="eff-trk", kind=TRACK_KIND_EFFECTS)
        seg = EffectSegment(
            id="efs-seg",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_effects_track_allows_camera_segment(self) -> None:
        """CameraSegment can be added to an effects track."""
        t = _TestHelpers.make_track(track_id="cam-trk", kind=TRACK_KIND_EFFECTS)
        seg = CameraSegment(
            id="cms-seg",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1

    def test_effects_track_allows_motion_segment(self) -> None:
        """MotionSegment can be added to an effects track."""
        t = _TestHelpers.make_track(track_id="mot-trk", kind=TRACK_KIND_EFFECTS)
        seg = MotionSegment(
            id="mts-seg",
            timeline_range=_TestHelpers.make_tr(0, 100),
        )
        t.add_segment(seg)
        assert len(t.segments) == 1


# ===================================================================
# Milestone 2 — Scene tests
# ===================================================================


class TestScene:
    """Scene construction, track management, serialization."""

    def test_construct_empty(self) -> None:
        """Construct an empty scene."""
        s = Scene(id="scene-001", name="Opening")
        assert s.tracks == []
        assert s.transitions is None

    def test_add_track(self) -> None:
        """Add a track to a scene."""
        s = Scene(id="scene-001")
        trk = _TestHelpers.make_track()
        s.add_track(trk)
        assert len(s.tracks) == 1

    def test_add_duplicate_track_raises(self) -> None:
        """Adding a track with a duplicate ID must raise TimelineDuplicateError."""
        s = Scene(id="scene-001")
        trk1 = _TestHelpers.make_track(track_id="trk-001")
        trk2 = _TestHelpers.make_track(track_id="trk-001")
        s.add_track(trk1)
        with pytest.raises(TimelineDuplicateError, match="already exists"):
            s.add_track(trk2)

    def test_remove_track(self) -> None:
        """Remove a track by ID."""
        s = Scene(id="scene-001")
        trk = _TestHelpers.make_track(track_id="trk-to-remove")
        s.add_track(trk)
        removed = s.remove_track("trk-to-remove")
        assert removed.id == "trk-to-remove"
        assert len(s.tracks) == 0

    def test_remove_nonexistent_track_raises(self) -> None:
        """Removing nonexistent track must raise TimelineNotFoundError."""
        s = Scene(id="scene-001")
        with pytest.raises(TimelineNotFoundError, match="not found"):
            s.remove_track("nonexistent")

    def test_get_track_found(self) -> None:
        """get_track returns the track when found."""
        s = Scene(id="scene-001")
        trk = _TestHelpers.make_track(track_id="trk-find")
        s.add_track(trk)
        assert s.get_track("trk-find") == trk

    def test_get_track_not_found(self) -> None:
        """get_track returns None when not found."""
        s = Scene(id="scene-001")
        assert s.get_track("nonexistent") is None

    def test_compute_duration_empty(self) -> None:
        """Empty scene has zero duration."""
        s = Scene(id="scene-001")
        assert s.compute_duration().is_zero()
        assert s.duration is not None and s.duration.is_zero()

    def test_compute_duration_with_tracks(self) -> None:
        """Duration is the max end_time across all tracks."""
        s = Scene(id="scene-001")
        t1 = _TestHelpers.make_track(track_id="trk-1")
        t1.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        t2 = _TestHelpers.make_track(track_id="trk-2")
        t2.add_segment(_TestHelpers.make_video_segment("seg-2", 100, 200))
        s.add_track(t1)
        s.add_track(t2)
        assert s.compute_duration() == RationalTime(300, 24)

    def test_total_segments(self) -> None:
        """total_segments counts segments across all tracks."""
        s = Scene(id="scene-001")
        t1 = _TestHelpers.make_track(track_id="trk-1")
        t1.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        t1.add_segment(_TestHelpers.make_video_segment("seg-2", 50, 50))
        t2 = _TestHelpers.make_track(track_id="trk-2")
        t2.add_segment(_TestHelpers.make_video_segment("seg-3", 0, 100))
        s.add_track(t1)
        s.add_track(t2)
        assert s.total_segments() == 3

    def test_serialization_roundtrip(self) -> None:
        """Scene to_dict/from_dict roundtrip."""
        s = Scene(id="scene-rt", name="Roundtrip Scene")
        trk = _TestHelpers.make_track(track_id="trk-rt", kind=TRACK_KIND_VIDEO)
        trk.add_segment(_TestHelpers.make_video_segment("seg-rt", 0, 100))
        s.add_track(trk)
        restored = Scene.from_dict(s.to_dict())
        assert restored.id == s.id
        assert restored.name == s.name
        assert len(restored.tracks) == 1

    def test_serialization_with_transitions(self) -> None:
        """Scene with transitions roundtrips."""
        s = Scene(
            id="scene-tran",
            transitions=[
                Transition(
                    id="tran-001",
                    transition_type="crossfade",
                    duration=RationalTime(12, 24),
                ),
            ],
        )
        restored = Scene.from_dict(s.to_dict())
        assert restored.transitions is not None
        assert len(restored.transitions) == 1
        assert restored.transitions[0].transition_type == "crossfade"

    def test_with_empty_tracks_list(self) -> None:
        """Scene with explicit empty track list."""
        s = Scene(id="scene-empty-trks", tracks=[])
        assert s.total_segments() == 0
        assert s.compute_duration().is_zero()


# ===================================================================
# Milestone 2 — Timeline tests
# ===================================================================


class TestTimeline:
    """Timeline construction, scene management, serialization."""

    def test_construct_empty(self) -> None:
        """Construct an empty timeline."""
        tl = Timeline()
        assert tl.timeline_version == "1.0.0"
        assert tl.scenes == []
        assert tl.metadata is None

    def test_add_scene(self) -> None:
        """Add a scene to the timeline."""
        tl = Timeline()
        s = Scene(id="scene-001")
        tl.add_scene(s)
        assert tl.total_scenes() == 1

    def test_add_duplicate_scene_raises(self) -> None:
        """Adding a scene with a duplicate ID must raise TimelineDuplicateError."""
        tl = Timeline()
        s1 = Scene(id="scene-001")
        s2 = Scene(id="scene-001")
        tl.add_scene(s1)
        with pytest.raises(TimelineDuplicateError, match="already exists"):
            tl.add_scene(s2)

    def test_remove_scene(self) -> None:
        """Remove a scene by ID."""
        tl = Timeline()
        s = Scene(id="scene-to-remove")
        tl.add_scene(s)
        removed = tl.remove_scene("scene-to-remove")
        assert removed.id == "scene-to-remove"
        assert tl.total_scenes() == 0

    def test_remove_nonexistent_scene_raises(self) -> None:
        """Removing nonexistent scene must raise TimelineNotFoundError."""
        tl = Timeline()
        with pytest.raises(TimelineNotFoundError, match="not found"):
            tl.remove_scene("nonexistent")

    def test_get_scene_found(self) -> None:
        """get_scene returns the scene when found."""
        tl = Timeline()
        s = Scene(id="scene-find")
        tl.add_scene(s)
        assert tl.get_scene("scene-find") == s

    def test_get_scene_not_found(self) -> None:
        """get_scene returns None when not found."""
        tl = Timeline()
        assert tl.get_scene("nonexistent") is None

    def test_total_duration_empty(self) -> None:
        """Empty timeline has zero duration."""
        tl = Timeline()
        assert tl.total_duration().is_zero()

    def test_total_duration_with_scenes(self) -> None:
        """Total duration sums scene durations."""
        tl = Timeline()
        s1 = Scene(id="scene-1")
        t1 = _TestHelpers.make_track(track_id="trk-1")
        t1.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 100))
        s1.add_track(t1)
        s1.compute_duration()

        s2 = Scene(id="scene-2")
        t2 = _TestHelpers.make_track(track_id="trk-2")
        t2.add_segment(_TestHelpers.make_video_segment("seg-2", 0, 200))
        s2.add_track(t2)
        s2.compute_duration()

        tl.add_scene(s1)
        tl.add_scene(s2)
        # total = 100 + 200 = 300
        assert tl.total_duration() == RationalTime(300, 24)

    def test_total_scenes(self) -> None:
        """total_scenes returns the correct count."""
        tl = Timeline()
        tl.add_scene(Scene(id="s1"))
        tl.add_scene(Scene(id="s2"))
        tl.add_scene(Scene(id="s3"))
        assert tl.total_scenes() == 3

    def test_total_segments_empty(self) -> None:
        """Empty timeline has zero segments."""
        tl = Timeline()
        assert tl.total_segments() == 0

    def test_total_segments_with_scenes(self) -> None:
        """Total segments counts across all scenes/tracks."""
        tl = Timeline()
        s1 = Scene(id="s1")
        t1 = _TestHelpers.make_track(track_id="trk-1")
        t1.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        t1.add_segment(_TestHelpers.make_video_segment("seg-2", 50, 50))
        s1.add_track(t1)
        tl.add_scene(s1)

        s2 = Scene(id="s2")
        t2 = _TestHelpers.make_track(track_id="trk-2")
        t2.add_segment(_TestHelpers.make_video_segment("seg-3", 0, 100))
        s2.add_track(t2)
        tl.add_scene(s2)
        assert tl.total_segments() == 3

    def test_recompute_start_times(self) -> None:
        """recompute_start_times sets sequential start times."""
        tl = Timeline()
        s1 = Scene(id="s1")
        t1 = _TestHelpers.make_track(track_id="trk-1")
        t1.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 100))
        s1.add_track(t1)
        s1.compute_duration()

        s2 = Scene(id="s2")
        t2 = _TestHelpers.make_track(track_id="trk-2")
        t2.add_segment(_TestHelpers.make_video_segment("seg-2", 0, 200))
        s2.add_track(t2)
        s2.compute_duration()

        s3 = Scene(id="s3")
        t3 = _TestHelpers.make_track(track_id="trk-3")
        t3.add_segment(_TestHelpers.make_video_segment("seg-3", 0, 50))
        s3.add_track(t3)
        s3.compute_duration()

        tl.add_scene(s1)
        tl.add_scene(s2)
        tl.add_scene(s3)
        tl.recompute_start_times()

        assert s1.start_time == RationalTime(0, 24)
        assert s2.start_time == RationalTime(100, 24)
        assert s3.start_time == RationalTime(300, 24)

    def test_add_scene_triggers_recompute(self) -> None:
        """add_scene triggers recompute_start_times."""
        tl = Timeline()
        s1 = Scene(id="s1")
        t1 = _TestHelpers.make_track(track_id="trk-1")
        t1.add_segment(_TestHelpers.make_video_segment("seg-1", 0, 50))
        s1.add_track(t1)
        s1.compute_duration()
        tl.add_scene(s1)
        assert s1.start_time == RationalTime(0, 24)

    def test_serialization_roundtrip(self) -> None:
        """Timeline to_dict/from_dict roundtrip."""
        tl = Timeline(timeline_version="1.0.0", metadata={"author": "test"})
        s = Scene(id="scene-rt")
        trk = _TestHelpers.make_track(track_id="trk-rt", kind=TRACK_KIND_VIDEO)
        trk.add_segment(_TestHelpers.make_video_segment("seg-rt", 0, 100))
        s.add_track(trk)
        s.compute_duration()
        tl.add_scene(s)

        restored = Timeline.from_dict(tl.to_dict())
        assert restored.timeline_version == tl.timeline_version
        assert len(restored.scenes) == 1
        assert restored.scenes[0].id == "scene-rt"

    def test_serialization_with_metadata(self) -> None:
        """Timeline serialization preserves metadata."""
        tl = Timeline(metadata={"project": "test", "version": 2})
        d = tl.to_dict()
        assert "metadata" in d
        assert d["metadata"]["project"] == "test"

    def test_serialization_empty_timeline(self) -> None:
        """Empty timeline serialization."""
        tl = Timeline()
        d = tl.to_dict()
        assert d["timeline_version"] == "1.0.0"
        assert d["scenes"] == []


# ===================================================================
# Milestone 2 — Integration: full timeline with nested structures
# ===================================================================


class TestTimelineIntegration:
    """Full end-to-end timeline with scenes, tracks, and segments."""

    def _build_complex_timeline(self) -> Timeline:
        """Build a multi-scene, multi-track timeline for testing."""
        tl = Timeline(timeline_version="1.0.0")

        # Scene 1: Opening
        s1 = Scene(id="scene-1", name="Opening")
        # Video track
        vt1 = Track(id="vt-1", kind=TRACK_KIND_VIDEO, name="Main Video")
        vt1.add_segment(VideoClip(
            id="vc-1",
            asset_id="asset-v-1",
            source_range=_TestHelpers.make_tr(0, 200),
            timeline_range=_TestHelpers.make_tr(0, 200),
            transform=Transform(position={"x": 0.0, "y": 0.0}),
        ))
        vt1.add_segment(VideoClip(
            id="vc-2",
            asset_id="asset-v-2",
            source_range=_TestHelpers.make_tr(0, 100),
            timeline_range=_TestHelpers.make_tr(200, 100),
        ))
        s1.add_track(vt1)
        # Audio track
        at1 = Track(id="at-1", kind=TRACK_KIND_AUDIO, name="Narration")
        at1.add_segment(NarrationClip(
            id="nar-1",
            asset_id="asset-a-1",
            source_range=_TestHelpers.make_tr(0, 300),
            timeline_range=_TestHelpers.make_tr(0, 300),
            volume=0.9,
        ))
        s1.add_track(at1)
        s1.compute_duration()

        # Scene 2: Main content
        s2 = Scene(id="scene-2", name="Main Content")
        vt2 = Track(id="vt-2", kind=TRACK_KIND_VIDEO, name="B-Roll")
        vt2.add_segment(ImageClip(
            id="ic-1",
            asset_id="asset-i-1",
            timeline_range=_TestHelpers.make_tr(0, 150),
            camera_motion=CameraMotion(
                start_frame={"x": 0.0, "y": 0.0, "scale": 1.0},
                end_frame={"x": 100.0, "y": 100.0, "scale": 1.5},
            ),
        ))
        s2.add_track(vt2)
        ct2 = Track(id="ct-2", kind=TRACK_KIND_CAPTION, name="Captions")
        ct2.add_segment(CaptionSegment(
            id="cap-1",
            text="Welcome to the documentary",
            timeline_range=_TestHelpers.make_tr(0, 150),
        ))
        s2.add_track(ct2)
        s2.compute_duration()

        tl.add_scene(s1)
        tl.add_scene(s2)
        return tl

    def test_full_roundtrip(self) -> None:
        """Full timeline roundtrip preserves all data."""
        tl = self._build_complex_timeline()
        data = tl.to_dict()
        restored = Timeline.from_dict(data)

        # Structure
        assert len(restored.scenes) == 2
        assert restored.scenes[0].name == "Opening"
        assert restored.scenes[1].name == "Main Content"

        # Scene 1 details
        s1 = restored.scenes[0]
        assert len(s1.tracks) == 2
        assert s1.tracks[0].kind == TRACK_KIND_VIDEO
        assert s1.tracks[1].kind == TRACK_KIND_AUDIO
        assert len(s1.tracks[0].segments) == 2
        assert len(s1.tracks[1].segments) == 1

        # Scene 2 details
        s2 = restored.scenes[1]
        assert len(s2.tracks) == 2
        assert s2.tracks[0].kind == TRACK_KIND_VIDEO
        assert s2.tracks[1].kind == TRACK_KIND_CAPTION

        # Verify segment types preserved
        assert isinstance(s2.tracks[0].segments[0], ImageClip)
        assert isinstance(s2.tracks[1].segments[0], CaptionSegment)

    def test_durations_integrated(self) -> None:
        """Durations computed correctly in complex timeline."""
        tl = self._build_complex_timeline()
        # Scene 1: max track duration = 300 (audio track)
        # Scene 2: max track duration = 150 (video track)
        # Total: 300 + 150 = 450
        assert tl.total_duration() == RationalTime(450, 24)

    def test_start_times_integrated(self) -> None:
        """Start times computed correctly."""
        tl = self._build_complex_timeline()
        tl.recompute_start_times()
        assert tl.scenes[0].start_time == RationalTime(0, 24)
        assert tl.scenes[1].start_time == RationalTime(300, 24)

    def test_total_segments_integrated(self) -> None:
        """Total segment count correct."""
        tl = self._build_complex_timeline()
        # Scene 1: 2 video + 1 audio = 3
        # Scene 2: 1 image + 1 caption = 2
        # Total: 5
        assert tl.total_segments() == 5


# ===================================================================
# Milestone 2 — TransitionError hierarchy test
# ===================================================================


class TestTransitionError:
    """TransitionError must be part of the exception hierarchy."""

    def test_is_validation_error(self) -> None:
        """TransitionError must inherit from TimelineValidationError."""
        assert issubclass(TransitionError, TimelineValidationError)

    def test_is_catchable_as_timeline_error(self) -> None:
        """TransitionError must be catchable by except TimelineError."""
        assert issubclass(TransitionError, TimelineError)

    def test_default_rule_id(self) -> None:
        """TransitionError must have rule_id='TV-017'."""
        err = TransitionError("test")
        assert err.rule_id == "TV-017"
