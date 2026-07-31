"""Unit tests for the Project.1 AITL document converter (TASK-043 M1).

Covers ``aitl_project_to_dict`` — the wire format consumed by the Rust
renderer (``renderer-core::project::Project``). The golden E2E test
exercises the converter end-to-end against the real binary; these tests
pin the document shape so contract drift fails fast.
"""

from __future__ import annotations

import json

from docshort.timeline.models import (
    CaptionSegment,
    Effect,
    NarrationClip,
    RationalTime,
    Scene,
    SubtitleSegment,
    Timeline,
    TimeRange,
    Track,
    VideoClip,
)
from docshort.timeline.serializer import aitl_project_to_dict


def _tr(start: int, duration: int, rate: int = 24) -> TimeRange:
    return TimeRange(
        start_time=RationalTime(value=start, rate=rate),
        duration=RationalTime(value=duration, rate=rate),
    )


def _timeline() -> Timeline:
    video = VideoClip(id="clip-1", name="shot-1", asset_id="asset-video", timeline_range=_tr(0, 72))
    narr = NarrationClip(
        id="narr-1", name="narration-1", asset_id="narration-abc", timeline_range=_tr(0, 72)
    )
    cap = CaptionSegment(id="cap-1", name="caption-1", text="Hello", timeline_range=_tr(0, 48))
    sub = SubtitleSegment(id="sub-1", name="subtitle-1", text="Bye", timeline_range=_tr(48, 24))
    scene = Scene(
        id="scene-1",
        tracks=[
            Track(id="track-video", kind="video", segments=[video]),
            Track(id="track-audio", kind="audio", segments=[narr]),
            Track(id="track-caption", kind="caption", segments=[cap, sub]),
        ],
    )
    return Timeline(scenes=[scene])


def test_project_document_shape() -> None:
    """Document is wrapped as ``timeline.scenes`` with ``Project.1`` schema."""
    doc = aitl_project_to_dict(_timeline())
    assert doc["aitl_schema"] == "Project.1"
    assert "scenes" not in doc  # scenes live under the timeline key
    assert doc["timeline"]["scenes"][0]["id"] == "scene-1"


def test_video_track_uses_track_type_and_clip() -> None:
    """Project.1 renames ``kind`` -> ``track_type`` and wraps asset as clip."""
    doc = aitl_project_to_dict(_timeline())
    track = doc["timeline"]["scenes"][0]["tracks"][0]
    assert track["track_type"] == "video"
    segment = track["segments"][0]
    assert segment["clip"] == {"asset_ref": "asset-video"}
    assert segment["time_range"]["duration"] == {"value": 72.0, "rate": 24.0}


def test_audio_and_caption_segments() -> None:
    """Audio clips and caption text map to Project.1 segments."""
    doc = aitl_project_to_dict(_timeline())
    tracks = doc["timeline"]["scenes"][0]["tracks"]
    audio_seg = tracks[1]["segments"][0]
    assert audio_seg["clip"] == {"asset_ref": "narration-abc"}
    caption_segs = tracks[2]["segments"]
    assert caption_segs[0]["caption"] == {"text": "Hello"}
    assert caption_segs[1]["caption"] == {"text": "Bye"}


def test_segment_effects_map_to_params() -> None:
    """Segment effects convert to Project.1 ``effect_type``/``params``."""
    clip = VideoClip(
        id="clip-1",
        asset_id="asset-video",
        timeline_range=_tr(0, 72),
        effects=[Effect(id="e1", effect_type="blur", parameters={"radius": 5})],
    )
    scene = Scene(id="scene-1", tracks=[Track(id="t1", kind="video", segments=[clip])])
    doc = aitl_project_to_dict(Timeline(scenes=[scene]))
    segment = doc["timeline"]["scenes"][0]["tracks"][0]["segments"][0]
    assert segment["effects"] == [{"effect_type": "blur", "params": {"radius": 5}}]


def test_scene_time_range_derived_from_segments() -> None:
    """A scene without explicit timing derives time_range from segments."""
    clip = VideoClip(id="clip-1", asset_id="asset-video", timeline_range=_tr(0, 72))
    scene = Scene(id="scene-1", tracks=[Track(id="t1", kind="video", segments=[clip])])
    doc = aitl_project_to_dict(Timeline(scenes=[scene]))
    time_range = doc["timeline"]["scenes"][0]["time_range"]
    assert time_range["start_time"] == {"value": 0.0, "rate": 1.0}
    assert time_range["duration"]["value"] == 3.0  # 72 ticks @ 24fps


def test_output_is_serializable() -> None:
    """The document serializes to JSON without loss (wire compatibility)."""
    doc = aitl_project_to_dict(_timeline())
    decoded = json.loads(json.dumps(doc))
    assert decoded == doc
