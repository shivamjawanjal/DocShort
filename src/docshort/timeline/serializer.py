"""Timeline serialization to/from AITL-compliant JSON.

This module implements Milestone 4 of TASK-012 — the Timeline Serialization
Layer. It provides deterministic, lossless round-trip serialization between
Timeline model instances and AITL JSON.

Public API:
    serialize_timeline(timeline, indent=2) -> str
    deserialize_timeline(data) -> Timeline

    timeline_to_dict(timeline) -> dict[str, Any]
    timeline_from_dict(data) -> Timeline

    timeline_to_json(timeline, indent=2, ensure_ascii=False) -> str
    timeline_from_json(json_str) -> Timeline

    aitl_timeline_to_dict(timeline) -> dict[str, Any]
    aitl_timeline_from_dict(data) -> Timeline

Version helpers:
    check_schema_version(data, expected_version=None) -> None
    get_schema_version(data) -> str

Internal helpers (reusable):
    _rationaltime_to_aitl(rt) -> dict
    _rationaltime_from_aitl(data) -> RationalTime
    _timerange_to_aitl(tr) -> dict
    _timerange_from_aitl(data) -> TimeRange
    _transform_to_aitl(transform) -> dict
    _transform_from_aitl(data) -> Transform
    _camera_motion_to_aitl(cm) -> dict
    _camera_motion_from_aitl(data) -> CameraMotion
    _animation_to_aitl(anim) -> dict
    _animation_from_aitl(data) -> Animation
    _effect_to_aitl(effect) -> dict
    _effect_from_aitl(data) -> Effect
    _transition_to_aitl(transition) -> dict
    _transition_from_aitl(data) -> Transition
    _segment_to_aitl(segment) -> dict
    _segment_from_aitl(data) -> Any
    _track_to_aitl(track) -> dict
    _track_from_aitl(data) -> Track
    _scene_to_aitl(scene) -> dict
    _scene_from_aitl(data) -> Scene
"""

from __future__ import annotations

import json
from typing import Any

from docshort.timeline.exceptions import (
    TimelineSchemaError,
    TimelineValidationError,
)
from docshort.timeline.models import (
    Animation,
    CameraMotion,
    CaptionSegment,
    Effect,
    ImageClip,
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
)

# ---------------------------------------------------------------------------
# AITL schema version constants
# ---------------------------------------------------------------------------

AITL_SCHEMA_TIMELINE = "Timeline.1"
AITL_SCHEMA_SCENE = "Scene.1"
AITL_SCHEMA_TRACK = "Track.1"
AITL_SCHEMA_TRANSFORM = "Transform.1"
AITL_SCHEMA_CAMERA_MOTION = "CameraMotion.1"
AITL_SCHEMA_ANIMATION = "Animation.1"
AITL_SCHEMA_EFFECT = "Effect.1"
AITL_SCHEMA_TRANSITION = "Transition.1"
AITL_SCHEMA_RATIONAL_TIME = "RationalTime.1"
AITL_SCHEMA_TIME_RANGE = "TimeRange.1"

# The set of all recognized schema versions for the timeline layer.
ALLOWED_TIMELINE_SCHEMAS: frozenset[str] = frozenset(
    {
        "Timeline.1",
    }
)

# Default timeline schema version expected by deserialization.
DEFAULT_EXPECTED_TIMELINE_SCHEMA = "Timeline.1"

# Default indent for pretty-printed JSON.
_DEFAULT_INDENT = 2

# ---------------------------------------------------------------------------
# Schema version helpers
# ---------------------------------------------------------------------------


def get_schema_version(data: dict[str, Any]) -> str:
    """Extract the ``aitl_schema`` version from a serialized dict.

    Args:
        data: A serialized AITL dict (must have an ``aitl_schema`` key).

    Returns:
        The schema version string (e.g. ``"Timeline.1"``).

    Raises:
        TimelineSchemaError: If the ``aitl_schema`` key is missing.

    """
    version = data.get("aitl_schema")
    if version is None:
        raise TimelineSchemaError(
            "Missing 'aitl_schema' field in serialized data",
            path="aitl_schema",
        )
    return str(version)


def check_schema_version(
    data: dict[str, Any],
    expected_version: str | None = None,
) -> None:
    """Validate that *data* has an allowed ``aitl_schema`` version.

    Args:
        data: A serialized AITL dict.
        expected_version: If given, check for this exact version.
                          If ``None``, check against ``ALLOWED_TIMELINE_SCHEMAS``.

    Raises:
        TimelineSchemaError: If the version is missing or unsupported.

    """
    found = get_schema_version(data)
    if expected_version is not None:
        allowed: frozenset[str] = frozenset({expected_version})
    else:
        allowed = ALLOWED_TIMELINE_SCHEMAS

    if found not in allowed:
        raise TimelineSchemaError(
            f"Unsupported schema version '{found}'. Expected one of: {', '.join(sorted(allowed))}",
            found_version=found,
            expected_version=", ".join(sorted(allowed)),
        )


# ---------------------------------------------------------------------------
# RationalTime ↔ AITL dict
# ---------------------------------------------------------------------------


def _rationaltime_to_aitl(rt: RationalTime) -> dict[str, Any]:
    """Serialize a ``RationalTime`` to its AITL dict representation.

    The AITL format includes an ``aitl_schema`` field.
    """
    return {
        "aitl_schema": AITL_SCHEMA_RATIONAL_TIME,
        "rate": rt.rate,
        "value": rt.value,
    }


def _rationaltime_from_aitl(data: dict[str, Any]) -> RationalTime:
    """Deserialize a ``RationalTime`` from its AITL dict representation."""
    return RationalTime.from_dict(data)


# ---------------------------------------------------------------------------
# TimeRange ↔ AITL dict
# ---------------------------------------------------------------------------


def _timerange_to_aitl(tr: TimeRange) -> dict[str, Any]:
    """Serialize a ``TimeRange`` to its AITL dict representation."""
    return {
        "aitl_schema": AITL_SCHEMA_TIME_RANGE,
        "duration": _rationaltime_to_aitl(tr.duration),
        "start_time": _rationaltime_to_aitl(tr.start_time),
    }


def _timerange_from_aitl(data: dict[str, Any]) -> TimeRange:
    """Deserialize a ``TimeRange`` from its AITL dict representation."""
    return TimeRange.from_dict(data)


# ---------------------------------------------------------------------------
# Transform ↔ AITL dict
# ---------------------------------------------------------------------------


def _transform_to_aitl(transform: Transform) -> dict[str, Any]:
    """Serialize a ``Transform`` to its AITL dict representation."""
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_TRANSFORM,
        "position": dict(transform.position),
    }
    if transform.scale is not None:
        d["scale"] = dict(transform.scale)
    if transform.rotation != 0.0:
        d["rotation"] = transform.rotation
    if transform.opacity != 1.0:
        d["opacity"] = transform.opacity
    if transform.anchor is not None:
        d["anchor"] = dict(transform.anchor)
    if transform.size is not None:
        d["size"] = dict(transform.size)
    return dict(sorted(d.items()))


def _transform_from_aitl(data: dict[str, Any]) -> Transform:
    """Deserialize a ``Transform`` from its AITL dict representation."""
    return Transform.from_dict(data)


# ---------------------------------------------------------------------------
# CameraMotion ↔ AITL dict
# ---------------------------------------------------------------------------


def _camera_motion_to_aitl(cm: CameraMotion) -> dict[str, Any]:
    """Serialize a ``CameraMotion`` to its AITL dict representation."""
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_CAMERA_MOTION,
        "easing": cm.easing,
        "end_frame": dict(cm.end_frame),
        "start_frame": dict(cm.start_frame),
    }
    if cm.motion_type is not None:
        d["motion_type"] = cm.motion_type
    return dict(sorted(d.items()))


def _camera_motion_from_aitl(data: dict[str, Any]) -> CameraMotion:
    """Deserialize a ``CameraMotion`` from its AITL dict representation."""
    return CameraMotion.from_dict(data)


# ---------------------------------------------------------------------------
# Animation ↔ AITL dict
# ---------------------------------------------------------------------------


def _animation_to_aitl(anim: Animation) -> dict[str, Any]:
    """Serialize an ``Animation`` to its AITL dict representation."""
    kfs: list[dict[str, Any]] = []
    for kf in anim.keyframes:
        entry: dict[str, Any] = {"values": dict(kf.get("values", {}))}
        time_val = kf.get("time")
        if time_val is not None:
            if isinstance(time_val, RationalTime):
                entry["time"] = _rationaltime_to_aitl(time_val)
            else:
                entry["time"] = dict(time_val)
        if "easing" in kf:
            entry["easing"] = kf["easing"]
        kfs.append(dict(sorted(entry.items())))

    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_ANIMATION,
        "keyframes": kfs,
    }
    if anim.loop:
        d["loop"] = True
    return dict(sorted(d.items()))


def _animation_from_aitl(data: dict[str, Any]) -> Animation:
    """Deserialize an ``Animation`` from its AITL dict representation."""
    return Animation.from_dict(data)


# ---------------------------------------------------------------------------
# Effect ↔ AITL dict
# ---------------------------------------------------------------------------


def _effect_to_aitl(effect: Effect) -> dict[str, Any]:
    """Serialize an ``Effect`` to its AITL dict representation."""
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_EFFECT,
        "effect_type": effect.effect_type,
        "enabled": effect.enabled,
        "id": effect.id,
    }
    if effect.parameters is not None:
        d["parameters"] = dict(effect.parameters)
    if effect.timeline_range is not None:
        d["timeline_range"] = _timerange_to_aitl(effect.timeline_range)
    if effect.metadata is not None:
        d["metadata"] = dict(effect.metadata)
    return dict(sorted(d.items()))


def _effect_from_aitl(data: dict[str, Any]) -> Effect:
    """Deserialize an ``Effect`` from its AITL dict representation."""
    return Effect.from_dict(data)


# ---------------------------------------------------------------------------
# Transition ↔ AITL dict
# ---------------------------------------------------------------------------


def _transition_to_aitl(transition: Transition) -> dict[str, Any]:
    """Serialize a ``Transition`` to its AITL dict representation."""
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_TRANSITION,
        "direction": transition.direction,
        "duration": _rationaltime_to_aitl(transition.duration),
        "id": transition.id,
        "transition_type": transition.transition_type,
    }
    if transition.parameters is not None:
        d["parameters"] = dict(transition.parameters)
    if transition.metadata is not None:
        d["metadata"] = dict(transition.metadata)
    return dict(sorted(d.items()))


def _transition_from_aitl(data: dict[str, Any]) -> Transition:
    """Deserialize a ``Transition`` from its AITL dict representation."""
    return Transition.from_dict(data)


# ---------------------------------------------------------------------------
# Segment ↔ AITL dict
# ---------------------------------------------------------------------------


def _segment_to_aitl(segment: Any) -> dict[str, Any]:
    """Serialize any segment type to its AITL dict representation.

    Delegates to the segment's own ``to_dict()`` method which already
    produces the correct AITL-compatible format (including ``aitl_schema``
    as a ClassVar-written field).
    """
    result = segment.to_dict()
    return dict(result)


def _segment_from_aitl(data: dict[str, Any]) -> Any:
    """Deserialize any segment type from its AITL dict representation.

    Uses the shared ``_segment_from_dict`` dispatcher from models.py.

    Raises:
        TimelineValidationError: If the segment type is unknown.

    """
    return _segment_from_dict(data)


# ---------------------------------------------------------------------------
# Track ↔ AITL dict
# ---------------------------------------------------------------------------


def _track_to_aitl(track: Track) -> dict[str, Any]:
    """Serialize a ``Track`` to its AITL dict representation.

    The AITL format includes ``aitl_schema`` at the track level and
    recursively serializes all segments.
    """
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_TRACK,
        "id": track.id,
        "kind": track.kind,
        "segments": [_segment_to_aitl(seg) for seg in track.segments],
    }
    if track.name:
        d["name"] = track.name
    if track.effects:
        d["effects"] = [_effect_to_aitl(e) for e in track.effects]
    if track.metadata is not None:
        d["metadata"] = dict(track.metadata)
    return dict(sorted(d.items()))


def _track_from_aitl(data: dict[str, Any]) -> Track:
    """Deserialize a ``Track`` from its AITL dict representation.

    Raises:
        TimelineSchemaError: If the ``aitl_schema`` is missing or unsupported.
        TimelineValidationError: If the track kind is unknown.

    """
    check_schema_version(data, AITL_SCHEMA_TRACK)
    return Track.from_dict(data)


# ---------------------------------------------------------------------------
# Scene ↔ AITL dict
# ---------------------------------------------------------------------------


def _scene_to_aitl(scene: Scene) -> dict[str, Any]:
    """Serialize a ``Scene`` to its AITL dict representation."""
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_SCENE,
        "id": scene.id,
        "tracks": [_track_to_aitl(trk) for trk in scene.tracks],
    }
    if scene.name:
        d["name"] = scene.name
    if scene.duration is not None:
        d["duration"] = _rationaltime_to_aitl(scene.duration)
    if scene.start_time is not None:
        d["start_time"] = _rationaltime_to_aitl(scene.start_time)
    if scene.transitions:
        d["transitions"] = [_transition_to_aitl(t) for t in scene.transitions]
    if scene.metadata is not None:
        d["metadata"] = dict(scene.metadata)
    return dict(sorted(d.items()))


def _scene_from_aitl(data: dict[str, Any]) -> Scene:
    """Deserialize a ``Scene`` from its AITL dict representation.

    Raises:
        TimelineSchemaError: If the ``aitl_schema`` is missing or unsupported.

    """
    check_schema_version(data, AITL_SCHEMA_SCENE)
    return Scene.from_dict(data)


# ---------------------------------------------------------------------------
# Timeline ↔ AITL dict (full AITL-compatible structure)
# ---------------------------------------------------------------------------


def aitl_timeline_to_dict(timeline: Timeline) -> dict[str, Any]:
    """Serialize a ``Timeline`` to a full AITL-compatible dictionary.

    The output includes ``aitl_schema`` at all required levels, making it
    suitable for direct JSON serialization as an AITL timeline document.

    Args:
        timeline: The ``Timeline`` instance to serialize.

    Returns:
        A dict containing the full AITL timeline structure.

    """
    d: dict[str, Any] = {
        "aitl_schema": AITL_SCHEMA_TIMELINE,
        "scenes": [_scene_to_aitl(sc) for sc in timeline.scenes],
    }
    if timeline.metadata is not None:
        d["metadata"] = dict(timeline.metadata)
    return dict(sorted(d.items()))


def aitl_timeline_from_dict(data: dict[str, Any]) -> Timeline:
    """Deserialize a full AITL-compatible dictionary into a ``Timeline``.

    Args:
        data: A dict containing the full AITL timeline structure with
              ``aitl_schema`` at all required levels.

    Returns:
        A reconstructed ``Timeline`` instance.

    Raises:
        TimelineSchemaError: If the timeline-level ``aitl_schema`` is
                             missing or not a supported version.

    """
    check_schema_version(data)
    return Timeline.from_dict(data)


# ---------------------------------------------------------------------------
# Dict-level convenience wrappers
# ---------------------------------------------------------------------------


def timeline_to_dict(timeline: Timeline) -> dict[str, Any]:
    """Serialize a ``Timeline`` to a dict (AITL-compatible format).

    This is an alias for ``aitl_timeline_to_dict``.

    Args:
        timeline: The ``Timeline`` instance to serialize.

    Returns:
        A dict suitable for JSON serialization.

    """
    return aitl_timeline_to_dict(timeline)


# ---------------------------------------------------------------------------
# AITL Project.1 document (Rust renderer wire format)
# ---------------------------------------------------------------------------

_AITL_PROJECT_SCHEMA = "Project.1"

# Segment types that carry an asset reference on the Project.1 wire format.
_CLIP_SEGMENT_TYPES: tuple[type[Any], ...] = (
    VideoClip,
    ImageClip,
    NarrationClip,
    MusicClip,
    SFXClip,
)

# Segment types that carry caption text on the Project.1 wire format.
_CAPTION_SEGMENT_TYPES: tuple[type[Any], ...] = (
    CaptionSegment,
    SubtitleSegment,
)


def _project_rt(rt: RationalTime) -> dict[str, Any]:
    """Serialize a ``RationalTime`` for Project.1 (floating seconds)."""
    return {"value": float(rt.value), "rate": float(rt.rate)}


def _project_time_range(
    start_time: RationalTime | None,
    duration: RationalTime | None,
    segments: list[Any] | None = None,
) -> dict[str, Any]:
    """Serialize a scene/segment time range, deriving from segments if absent."""
    if start_time is None or duration is None:
        starts: list[float] = []
        ends: list[float] = []
        for seg in segments or []:
            tr = getattr(seg, "timeline_range", None)
            if tr is None:
                continue
            start_secs = tr.start_time.value / tr.start_time.rate
            starts.append(start_secs)
            ends.append(start_secs + tr.duration.value / tr.duration.rate)
        if start_time is None:
            start_secs = min(starts) if starts else 0.0
            start_time = RationalTime(value=int(start_secs), rate=1)
        if duration is None:
            duration_secs = (max(ends) if ends else 0.0) - (min(starts) if starts else 0.0)
            duration = RationalTime(value=int(duration_secs), rate=1)
    return {
        "start_time": _project_rt(start_time),
        "duration": _project_rt(duration),
    }


def _segment_to_project(segment: Any) -> dict[str, Any]:
    """Serialize a timeline segment to its Project.1 representation."""
    tr = getattr(segment, "timeline_range", None)
    if tr is not None:
        time_range: dict[str, Any] = {
            "start_time": _project_rt(tr.start_time),
            "duration": _project_rt(tr.duration),
        }
    else:
        time_range = _project_time_range(None, None, [segment])
    d: dict[str, Any] = {"time_range": time_range}
    if isinstance(segment, _CLIP_SEGMENT_TYPES):
        asset_id = getattr(segment, "asset_id", "") or ""
        # ponytail: camera-motion presets are not synthesized into Project.1
        # keyframes — the renderer applies default static framing.
        if asset_id:
            d["clip"] = {"asset_ref": asset_id}
    elif isinstance(segment, _CAPTION_SEGMENT_TYPES):
        d["caption"] = {"text": getattr(segment, "text", "") or ""}
    effects = getattr(segment, "effects", None) or []
    if effects:
        d["effects"] = [
            {
                "effect_type": effect.effect_type,
                "params": dict(effect.parameters or {}),
            }
            for effect in effects
        ]
    return d


def _track_to_project(track: Track) -> dict[str, Any]:
    """Serialize a timeline track to its Project.1 representation."""
    d: dict[str, Any] = {
        "id": track.id,
        "track_type": track.kind,
        "segments": [_segment_to_project(seg) for seg in track.segments],
    }
    # ponytail: track-level effects are not representable in Project.1 —
    # only segment-level effects are.
    return d


def _scene_to_project(scene: Scene) -> dict[str, Any]:
    """Serialize a timeline scene to its Project.1 representation."""
    d: dict[str, Any] = {
        "id": scene.id,
        "time_range": _project_time_range(
            scene.start_time,
            scene.duration,
            [seg for trk in scene.tracks for seg in trk.segments],
        ),
        "tracks": [_track_to_project(trk) for trk in scene.tracks],
    }
    if scene.name:
        d["name"] = scene.name
    return d


def aitl_project_to_dict(timeline: Timeline) -> dict[str, Any]:
    """Serialize a ``Timeline`` to an AITL ``Project.1`` document.

    The Rust renderer consumes ``Project.1`` documents
    (``renderer-core::project::Project``): the timeline is wrapped under a
    ``timeline`` key and tracks/segments use Project.1 field names
    (``track_type``, ``time_range``, ``clip.asset_ref``).

    Args:
        timeline: The ``Timeline`` instance to serialize.

    Returns:
        A dict matching the Project.1 wire format.

    """
    doc: dict[str, Any] = {
        "aitl_schema": _AITL_PROJECT_SCHEMA,
        "timeline": {"scenes": [_scene_to_project(sc) for sc in timeline.scenes]},
    }
    if timeline.metadata is not None:
        doc["metadata"] = dict(timeline.metadata)
    return doc


def timeline_from_dict(data: dict[str, Any]) -> Timeline:
    """Deserialize a dict into a ``Timeline`` (AITL-compatible format).

    This is an alias for ``aitl_timeline_from_dict``.

    Args:
        data: A dict with full AITL timeline structure.

    Returns:
        A reconstructed ``Timeline`` instance.

    """
    return aitl_timeline_from_dict(data)


# ---------------------------------------------------------------------------
# JSON-level serialization
# ---------------------------------------------------------------------------


def timeline_to_json(
    timeline: Timeline,
    indent: int | None = _DEFAULT_INDENT,
    ensure_ascii: bool = False,
    sort_keys: bool = True,
) -> str:
    """Serialize a ``Timeline`` to a deterministic AITL JSON string.

    The output JSON is:
    * deterministic (sorted keys, stable ordering)
    * human-readable (indented by default)
    * UTF-8 (ASCII escaping disabled by default)
    * schema-versioned (includes ``aitl_schema`` at all levels)

    Args:
        timeline:    The ``Timeline`` instance to serialize.
        indent:      Indent level for pretty-printing (``None`` for compact).
        ensure_ascii: If ``True``, escape non-ASCII characters.
        sort_keys:   If ``True`` (default), sort dictionary keys.

    Returns:
        A JSON string.

    """
    data = aitl_timeline_to_dict(timeline)
    return json.dumps(data, indent=indent, ensure_ascii=ensure_ascii, sort_keys=sort_keys)


def timeline_from_json(json_str: str) -> Timeline:
    """Deserialize an AITL JSON string into a ``Timeline``.

    Args:
        json_str: A JSON string containing the AITL timeline structure.

    Returns:
        A reconstructed ``Timeline`` instance.

    Raises:
        TimelineValidationError: If the JSON is malformed.
        TimelineSchemaError: If the schema version is unsupported.

    """
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as exc:
        raise TimelineValidationError(
            f"Malformed JSON: {exc}",
        ) from exc

    if not isinstance(data, dict):
        raise TimelineValidationError(
            f"Expected a JSON object, got {type(data).__name__}",
        )

    return aitl_timeline_from_dict(data)


# ---------------------------------------------------------------------------
# Top-level serialize / deserialize wrappers
# ---------------------------------------------------------------------------


def serialize_timeline(
    timeline: Timeline,
    indent: int | None = _DEFAULT_INDENT,
    ensure_ascii: bool = False,
) -> str:
    """Serialize a ``Timeline`` to an AITL JSON string.

    This is the primary serialization entry point. It produces deterministic,
    schema-versioned AITL JSON.

    Args:
        timeline:    The ``Timeline`` instance to serialize.
        indent:      Indent level (default 2, ``None`` for compact).
        ensure_ascii: If ``True``, escape non-ASCII characters.

    Returns:
        An AITL JSON string.

    """
    return timeline_to_json(timeline, indent=indent, ensure_ascii=ensure_ascii)


def deserialize_timeline(json_str: str) -> Timeline:
    """Deserialize an AITL JSON string into a ``Timeline``.

    This is the primary deserialization entry point.

    Args:
        json_str: An AITL JSON string.

    Returns:
        A reconstructed ``Timeline`` instance.

    Raises:
        TimelineValidationError: If the JSON is malformed.
        TimelineSchemaError: If the schema version is unsupported.

    """
    return timeline_from_json(json_str)
