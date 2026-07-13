# TASK-012 — Timeline Engine Specification (Revision 2)

> **IMPORTANT**: This is a **specification-only task**. No implementation is permitted until CTO Architecture Review approves this document. All references to existing systems are frozen and must not be redesigned.

> **Revision History**: R1 (original draft) → R2 (all CTO conditions C1–C5 resolved, recommended improvements included)

---

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-012` |
| **Sprint** | Sprint-3 |
| **Priority** | High |
| **Status** | REVIEW (Revision 2) |
| **Owner** | Platform Engineer |
| **Dependencies** | TASK-010 (Project Manager), TASK-011 (Asset Manager) |
| **Estimated Complexity** | X-Large |

---

## 2. Executive Summary

The Timeline Engine is the canonical data model and manipulation API for all timeline operations in DocShort. It manages the hierarchical structure of documentary timelines — scenes, tracks, clips, layers, and temporal ordering — providing the single source of truth that downstream systems (Timeline Generator, Renderer, AITL Validator) consume. The Timeline Engine does NOT generate scripts, does NOT generate scenes, and does NOT render media. It provides the structured data model, temporal arithmetic, validation, persistence, and editing primitives that make timeline construction, editing, and serialization reliable and deterministic.

Revision 2 resolves all five mandatory CTO architecture conditions (C1–C5) from the first review: timeline versioning with independent schema tracking and migration strategy; stable object identity with immutable IDs, uniqueness enforcement, and serialization guarantees; a complete 13-method editing API with full contracts; a transaction model with atomic mutations and rollback semantics; and a timeline event model for downstream system integration. Recommended improvements are also included: deterministic serialization, stable ordering, validation modes, complexity targets, and ADR-003.

---

## 3. Background

The DocShort pipeline produces documentary videos through a sequence of AI-driven stages: Script Generation, Scene Planning, Narration Generation, Asset Selection, Timeline Generation, and Rendering. Every stage from Scene Planning onward operates on timeline data — scenes with timing, tracks with clips, segments with transforms, audio with ducking configuration.

The AITL specification (AITL_SPEC.md) defines the canonical JSON format for this data: `RationalTime`, `TimeRange`, `Scene.1`, `Track.1`, `VideoClip.1`, `ImageClip.1`, `Caption.1`, `NarrationClip.1`, `MusicClip.1`, and 12+ segment types. This format is the universal contract between Python modules and the Rust Renderer.

Currently, no Python module provides a structured, typed representation of this data. The Timeline Generator (MODULES.md §9) assembles the final AITL document, but it operates on raw dictionaries. The Scene Planner produces timing data, but there is no shared data model for temporal arithmetic, overlap detection, or duration calculation. Without a canonical Timeline Engine, every module that touches timeline data must reimplement parsing, validation, and temporal logic — leading to inconsistencies and fragile interactions.

The Asset Manager (TASK-011) provides asset lifecycle management. The Project Manager (TASK-010) provides project structure. The Timeline Engine builds on both by providing the data model that references assets by ID and persists within the project's `timeline/` directory.

---

## 4. Business Goal

A user (or AI pipeline stage) should be able to construct, inspect, edit, validate, and persist a documentary timeline with precise temporal ordering, correct layer compositing, and complete asset references — without worrying about floating-point accumulation errors, segment overlaps, or AITL format compliance. The Timeline Engine ensures that every timeline operation is deterministic, validated, and serializable to the AITL format consumed by the Renderer.

---

## 5. Technical Goal

Build the canonical `TimelineEngine` class and its associated data models (`RationalTime`, `TimeRange`, `Scene`, `Track`, `Clip`, `Layer`) that provide a single, authoritative API for all timeline data model operations within a DocShort project. The Timeline Engine owns the in-memory timeline representation, enforces temporal constraints, validates segment-track compatibility, computes durations, detects overlaps, serializes to/from AITL JSON, integrates with the Project Manager for persistence and the Asset Manager for asset reference resolution, provides a complete editing API with transactional safety, and emits events for downstream system integration.

---

## 6. Current State

- `src/docshort/timeline/` exists as an empty package with an empty `__init__.py`.
- `AITL_SPEC.md` defines the complete AITL format: `RationalTime.1`, `TimeRange.1`, `Scene.1`, `Track.1`, 12 segment types, `Transition.1`, `Effect.1`, `Transform.1`, `CameraMotion.1`, `Animation.1`, `RenderConfig.1`.
- `MODULES.md §9` (Timeline Generator) specifies the pipeline stage that assembles the final AITL. The Timeline Engine is the underlying data model that the Generator builds upon.
- `src/docshort/project/manager.py` provides `ProjectContext` with `timeline/` directory management and path resolution.
- `src/docshort/assets/manager.py` provides `AssetManager` with asset lookup by ID, URI resolution, and metadata management.
- No typed Python representation of AITL timeline objects exists.
- No temporal arithmetic (RationalTime addition, subtraction, comparison) exists.
- No segment overlap detection exists.
- No scene/track/clip construction API exists.
- No timeline serialization to/from AITL JSON exists.
- No timeline validation (segment-track compatibility, temporal bounds) exists.

---

## 7. Problem Statement

The platform lacks a canonical, typed data model for documentary timelines. Every module that constructs, inspects, or modifies timeline data operates on raw dictionaries, reimplementing parsing, validation, and temporal arithmetic. This leads to:

1. **Floating-point accumulation errors** — duration calculations using `float` seconds drift over long timelines.
2. **Segment-track type mismatches** — placing a `NarrationClip` on a `"video"` track passes silently but crashes the Renderer.
3. **Temporal overlap bugs** — two clips on the same track occupying the same time range go undetected until render time.
4. **Duplicated AITL parsing** — every module that reads AITL must independently parse `RationalTime`, `TimeRange`, and segment schemas.
5. **Inconsistent validation** — some modules validate AITL before producing it; others do not.
6. **No editing API** — modifying a timeline requires manual dictionary surgery with no safety guarantees.
7. **No versioning** — no way to detect or migrate incompatible timeline data model changes.
8. **No event model** — downstream systems cannot react to timeline changes.
9. **No transaction safety** — failed mutations can leave the timeline in an inconsistent state.

Without a Timeline Engine, the pipeline is fragile, inconsistent, and difficult to extend.

---

## 8. Scope

This specification defines:

- The **TimelineEngine** class and its public API
- The **RationalTime** data model (tick-based time representation)
- The **TimeRange** data model (start + duration)
- The **Scene** data model (narrative unit with tracks and transitions)
- The **Track** data model (stack of segments with kind enforcement)
- The **Segment** data models (12 types: VideoClip, ImageClip, Caption, Subtitle, NarrationClip, MusicClip, SFXClip, EffectSegment, CameraSegment, MotionSegment, Gap, plus a base SegmentProtocol)
- The **Transform** data model (spatial properties)
- The **Transition** data model (scene-to-scene blending)
- The **Effect** data model (visual/audio post-processing)
- The **CameraMotion** data model (Ken Burns-style motion)
- The **Animation** data model (keyframe sequences)
- **Temporal arithmetic** (RationalTime add, subtract, compare, convert)
- **Overlap detection** (segments on the same track)
- **Duration calculation** (scene total, timeline total, track total)
- **Timeline versioning** with independent schema tracking and migration strategy
- **Object identity** with immutable IDs, uniqueness enforcement, and serialization guarantees
- **Editing API** with 13 mutation methods and full contracts
- **Transaction model** with atomic mutations and rollback semantics
- **Timeline event model** for downstream system integration
- **Validation rules** (17 rules for segment-track compatibility, temporal bounds, required fields)
- **Validation modes** (Fast, Structural, Strict)
- **Exception hierarchy** (`TimelineError` and subtypes, consistent with `ProjectError`)
- **Persistence format** (AITL JSON serialization/deserialization with deterministic output)
- **Integration with Project Manager** (timeline directory, save/load)
- **Integration with Asset Manager** (asset reference validation)
- **Integration with AITL Validator** (pre-serialization validation)
- **CLI commands** (timeline inspect, validate, export)
- **Security considerations**, **performance targets**, and **future extensibility points**

---

## 9. Out of Scope

The following are explicitly out of scope for this specification:

- **Timeline generation** — assembling the timeline from script, narration, and asset data (handled by the Timeline Generator, MODULES.md §9)
- **Script generation** — producing narration text and scene descriptions (handled by the Script Generator)
- **Scene planning** — dividing scripts into scenes with timing (handled by the Scene Planner)
- **Media rendering** — compositing, effects application, encoding (handled by the Renderer)
- **AI interaction** — LLM calls, prompt management (handled by the AI Director)
- **Asset sourcing** — downloading, generating, or caching media (handled by the Asset Manager)
- **Audio processing** — mixing, ducking, fade computation (handled by the Audio Engine)
- **Plugin-based custom segments** — the data model supports extensibility, but plugin segment registration is out of scope
- **Multi-timeline support** — one project has one active timeline (future extension)
- **Undo/redo** — editing history is not tracked (future extension; the transaction model provides rollback for failed operations, not user-facing undo)
- **Collaborative editing** — single-user, single-process model (consistent with PROJECT_MODEL)

---

## 10. Repository Files to Read

| File | Reason |
|---|---|
| `AITL_SPEC.md` | Authoritative AITL format specification — all data models must match exactly |
| `AITL_SCHEMA.md` | JSON Schema for AITL validation — used for validation rules |
| `AITL_EXAMPLES.md` | Example AITL documents — used for test fixtures |
| `src/docshort/project/manager.py` | ProjectManager — integration for timeline directory, save/load |
| `src/docshort/project/context.py` | ProjectContext — path resolution, register hooks |
| `src/docshort/project/models.py` | ProjectMetadata, AssetEntry — data models to reference |
| `src/docshort/assets/manager.py` | AssetManager — integration for asset reference validation |
| `src/docshort/assets/types.py` | AssetType, AssetStatus — shared type definitions |
| `src/docshort/config/models.py` | Config, RenderConfig — configuration integration |
| `src/docshort/cli/app.py` | CLI entry point — integration for timeline commands |
| `MODULES.md §9` | Timeline Generator spec — downstream consumer |
| `MODULES.md §10` | AITL Validator spec — integration point |
| `MODULES.md §24` | Timeline Engine — this specification's canonical module definition |
| `DEPENDENCY_GRAPH.md` | Module dependency and init order |
| `SYSTEM_LIFECYCLE.md` | Startup/shutdown sequences |
| `DATA_FLOW.md` | Pipeline data flow between stages |

---

## 11. Existing Code Analysis

### 11.1 Project Manager Integration

The `ProjectManager` (TASK-010) creates a `timeline/` directory on project creation:

```
project-root/
├── project.yaml        ← ProjectMetadata (includes asset index)
├── project.lock        ← Advisory lock
├── assets/             ← Asset Manager directory
├── timeline/           ← Timeline Engine directory (NEW)
│   └── timeline.json   ← Persisted AITL timeline
├── exports/
├── cache/
└── checkpoints/
```

The `ProjectContext` provides:
- `resolve_path(relative)` — resolves paths relative to project root, with traversal protection
- `register_hook(event, callback)` — registers lifecycle hooks
- `is_path_safe(path)` — validates paths stay within project root
- `save()` / `close()` — persists project metadata

The Timeline Engine will use `ProjectContext` for:
- Resolving the `timeline/timeline.json` path
- Registering a close hook to auto-save the timeline
- Validating that serialized paths stay within the project

### 11.2 Asset Manager Integration

The `AssetManager` (TASK-011) provides:
- `find_asset(id=..., path=..., hash=...)` — lookup by ID, path, or content hash
- `list_assets(type=..., status=...)` — filtered listing
- `verify_checksum(asset_id)` — integrity check

The Timeline Engine will use `AssetManager` for:
- Validating that `asset_id` references in clips point to existing, READY assets
- Resolving asset paths for the Renderer's consumption
- Checking asset types match clip types (ImageAsset for ImageClip, etc.)

### 11.3 AITL Specification Alignment

The Timeline Engine data models MUST align exactly with AITL_SPEC.md:

| AITL Object | Timeline Engine Model | Alignment |
|---|---|---|
| `RationalTime.1` | `RationalTime` | Exact match: `value` (int) + `rate` (int) |
| `TimeRange.1` | `TimeRange` | Exact match: `start_time` + `duration` (both RationalTime) |
| `Scene.1` | `Scene` | Exact match: `id`, `name`, `duration`, `start_time`, `tracks`, `transitions`, `metadata` |
| `Track.1` | `Track` | Exact match: `id`, `name`, `kind`, `segments`, `effects`, `metadata` |
| `VideoClip.1` | `VideoClip` | Exact match: `id`, `asset_id`, `source_range`, `timeline_range`, `transform`, `speed`, `effects` |
| `ImageClip.1` | `ImageClip` | Exact match: `id`, `asset_id`, `timeline_range`, `transform`, `camera_motion`, `effects` |
| `Caption.1` | `CaptionSegment` | Exact match: `id`, `text`, `timeline_range`, `words`, `style`, `playback_behavior` |
| `Subtitle.1` | `SubtitleSegment` | Exact match: `id`, `text`, `timeline_range`, `style` |
| `NarrationClip.1` | `NarrationClip` | Exact match: `id`, `asset_id`, `source_range`, `timeline_range`, `voice`, `volume`, `effects` |
| `MusicClip.1` | `MusicClip` | Exact match: `id`, `asset_id`, `source_range`, `timeline_range`, `volume`, `duck_groups`, `fade_in`, `fade_out` |
| `SFXClip.1` | `SFXClip` | Exact match: `id`, `asset_id`, `source_range`, `timeline_range`, `volume` |
| `EffectSegment.1` | `EffectSegment` | Exact match: `id`, `effect`, `timeline_range` |
| `CameraSegment.1` | `CameraSegment` | Exact match: `id`, `camera_motion`, `timeline_range` |
| `MotionSegment.1` | `MotionSegment` | Exact match: `id`, `animation`, `timeline_range` |
| `Gap.1` | `Gap` | Exact match: `id`, `timeline_range`, `metadata` |
| `Transition.1` | `Transition` | Exact match: `id`, `transition_type`, `duration`, `direction`, `parameters` |
| `Effect.1` | `Effect` | Exact match: `id`, `effect_type`, `enabled`, `parameters`, `timeline_range` |
| `Transform.1` | `Transform` | Exact match: `position`, `scale`, `rotation`, `opacity`, `anchor`, `size` |
| `CameraMotion.1` | `CameraMotion` | Exact match: `start_frame`, `end_frame`, `easing`, `motion_type` |
| `Animation.1` | `Animation` | Exact match: `keyframes`, `loop` |

---

## 12. Architecture References

| Reference | Relevance |
|---|---|
| `AITL_SPEC.md` | Authoritative format specification — all data models must serialize to/from this format exactly |
| `ARCHITECTURE.md §1.2` | AITL as the universal contract — Timeline Engine produces/consumes AITL |
| `ARCHITECTURE.md §2` | Module Map — Timeline Engine is a Python module in Layer 3 (Intelligence), added as module #24 |
| `MODULES.md §9` | Timeline Generator — downstream consumer of the Timeline Engine data model |
| `MODULES.md §24` | Timeline Engine — this specification's canonical module definition |
| `MODULES.md §10` | AITL Validator — integration for pre-serialization validation |
| `DEPENDENCY_GRAPH.md §3` | Init order — Timeline Engine initializes after Asset Manager (order 10) |
| `SYSTEM_LIFECYCLE.md §5` | Project directory structure — timeline/ directory creation |
| `ADR-001` | Three-language architecture — Timeline Engine is Python (not Rust) |
| `ADR-002` | AITL as universal contract — Timeline Engine data models map 1:1 to AITL schemas |
| `ADR-003` | Timeline Engine as canonical data model — explains separation from Timeline Generator |

---

## 13. Functional Requirements

1. **FR-1**: The Timeline Engine SHALL provide a `RationalTime` dataclass representing time as integer ticks at a given tick rate, matching `RationalTime.1` from AITL_SPEC.md.
2. **FR-2**: The Timeline Engine SHALL provide `RationalTime` arithmetic: addition, subtraction, comparison, and rate conversion, with no floating-point accumulation errors.
3. **FR-3**: The Timeline Engine SHALL provide a `TimeRange` dataclass consisting of a `start_time` and `duration`, both `RationalTime`.
4. **FR-4**: The Timeline Engine SHALL provide a `Scene` dataclass containing `id`, `name`, `duration`, `start_time`, `tracks[]`, `transitions[]`, and `metadata`, matching `Scene.1`.
5. **FR-5**: The Timeline Engine SHALL provide a `Track` dataclass containing `id`, `name`, `kind`, `segments[]`, `effects[]`, and `metadata`, matching `Track.1`.
6. **FR-6**: The Track `kind` field SHALL be restricted to `"video"`, `"caption"`, `"audio"`, or `"effects"`.
7. **FR-7**: The Timeline Engine SHALL provide 12 segment dataclasses (VideoClip, ImageClip, CaptionSegment, SubtitleSegment, NarrationClip, MusicClip, SFXClip, EffectSegment, CameraSegment, MotionSegment, Gap, plus a base SegmentProtocol), each matching its AITL_SPEC.md schema exactly.
8. **FR-8**: The Timeline Engine SHALL enforce track-kind/segment-type compatibility: `"video"` tracks accept only VideoClip, ImageClip, Gap; `"caption"` tracks accept only CaptionSegment, SubtitleSegment, Gap; `"audio"` tracks accept only NarrationClip, MusicClip, SFXClip, Gap; `"effects"` tracks accept only EffectSegment, CameraSegment, MotionSegment, Gap.
9. **FR-9**: The Timeline Engine SHALL detect segment overlaps within a track: two non-Gap segments on the same track SHALL NOT have overlapping `timeline_range` values.
10. **FR-10**: The Timeline Engine SHALL compute scene total duration as the maximum end time across all tracks within the scene.
11. **FR-11**: The Timeline Engine SHALL compute timeline total duration as the sum of all scene durations (scenes are sequential).
12. **FR-12**: The Timeline Engine SHALL provide a `TimelineEngine` class with methods to create, inspect, modify, validate, serialize, and deserialize timelines.
13. **FR-13**: The Timeline Engine SHALL serialize timelines to AITL JSON format, producing output that conforms to `AITL_SPEC.md` exactly.
14. **FR-14**: The Timeline Engine SHALL deserialize AITL JSON into typed Python dataclasses, validating required fields and types during deserialization.
15. **FR-15**: The Timeline Engine SHALL validate timelines before serialization, checking: required fields, type constraints, segment-track compatibility, temporal bounds, and asset reference existence.
16. **FR-16**: The Timeline Engine SHALL integrate with the Project Manager to persist timelines to `timeline/timeline.json` within the project directory.
17. **FR-17**: The Timeline Engine SHALL integrate with the Asset Manager to validate that `asset_id` references in clips point to existing assets.
18. **FR-18**: The Timeline Engine SHALL provide a `TimelineEngine` class that operates through `ProjectContext` for path resolution and lifecycle management.
19. **FR-19**: The Timeline Engine SHALL provide CLI commands to inspect, validate, and export timelines.
20. **FR-20**: The Timeline Engine SHALL use `from __future__ import annotations` for Python 3.10+ compatibility.
21. **FR-21**: The Timeline Engine SHALL provide a `timeline_version` field on the `Timeline` dataclass, independent of `project_version`, following SemVer conventions.
22. **FR-22**: The Timeline Engine SHALL enforce stable object identity: all Timeline, Scene, Track, and Segment objects carry immutable, globally unique IDs that persist across serialization roundtrips and are never reused after deletion.
23. **FR-23**: The Timeline Engine SHALL provide a complete editing API with 13 mutation methods: `insert_scene`, `remove_scene`, `move_scene`, `duplicate_scene`, `create_track`, `remove_track`, `reorder_track`, `insert_segment`, `remove_segment`, `move_segment`, `split_segment`, `trim_segment`, `replace_segment`.
24. **FR-24**: The Timeline Engine SHALL enforce transactional semantics: all mutations operate on a snapshot, validation runs before commit, and failed mutations leave the timeline unchanged.
25. **FR-25**: The Timeline Engine SHALL emit timeline events for all state changes, enabling downstream systems and plugins to react to timeline modifications.
26. **FR-26**: The Timeline Engine SHALL support three validation modes: Fast (required fields only), Structural (field types + temporal bounds), and Strict (full AITL compliance + asset references).
27. **FR-27**: The Timeline Engine SHALL produce deterministic serialization: identical timeline state produces identical JSON output (sorted keys, stable array ordering).

---

## 14. Non-Functional Requirements

1. **NFR-1**: All public APIs SHALL be fully typed with type hints and pass `mypy --strict`.
2. **NFR-2**: All code SHALL pass `ruff` lint checks with the project's configuration.
3. **NFR-3**: RationalTime arithmetic SHALL use only integer operations — no floating-point for time calculations.
4. **NFR-4**: Timeline serialization to AITL JSON SHALL produce human-readable, indented output (2-space indent).
5. **NFR-5**: Timeline deserialization SHALL reject malformed AITL with specific, actionable error messages.
6. **NFR-6**: The Timeline Engine SHALL handle timelines with up to 1,000 scenes and 10,000 segments without performance degradation.
7. **NFR-7**: All exception classes SHALL inherit from `TimelineError`, which SHALL inherit from `ProjectError`, making all timeline errors catchable by `except ProjectError:`.
8. **NFR-8**: All public APIs SHALL be documented with docstrings including purpose, parameters, returns, and raises.
9. **NFR-9**: The Timeline Engine SHALL be deterministic: the same operations on the same input SHALL produce the same output. Serialization with identical state SHALL produce byte-identical JSON.
10. **NFR-10**: The Timeline Engine SHALL NOT depend on any AI services, LLM APIs, or network calls.
11. **NFR-11**: The test suite SHALL achieve ≥90% line coverage on all new source files.
12. **NFR-12**: The Timeline Engine SHALL log operations at appropriate levels (DEBUG for internal operations, INFO for public API calls, WARNING for validation issues, ERROR for failures).
13. **NFR-13**: Object IDs SHALL be generated using UUID4 format (`xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx`) and SHALL be unique across all Timeline, Scene, Track, and Segment objects within a project.
14. **NFR-14**: Serialization key ordering SHALL be deterministic: dictionary keys are sorted alphabetically in JSON output, and arrays preserve insertion order.

---

## 15. Public API Requirements

### 15.1 RationalTime

```python
@dataclass(frozen=True)
class RationalTime:
    """Tick-based time representation matching AITL RationalTime.1."""

    value: int      # ticks (non-negative)
    rate: int       # ticks per second (positive)

    def __add__(self, other: RationalTime) -> RationalTime: ...
    def __sub__(self, other: RationalTime) -> RationalTime: ...
    def __lt__(self, other: RationalTime) -> bool: ...
    def __le__(self, other: RationalTime) -> bool: ...
    def __gt__(self, other: RationalTime) -> bool: ...
    def __ge__(self, other: RationalTime) -> bool: ...
    def __eq__(self, other: object) -> bool: ...

    def to_seconds(self) -> float: ...
    def to_frames(self, fps: int) -> int: ...
    def convert_rate(self, new_rate: int) -> RationalTime: ...
    def is_zero(self) -> bool: ...

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RationalTime: ...
```

**Parameters (constructor):**
- `value: int` — Number of ticks. Must be ≥ 0.
- `rate: int` — Ticks per second. Must be > 0.

**Returns:** Immutable `RationalTime` instance.

**Raises:** `TimelineValidationError` if `value < 0` or `rate <= 0`.

**Arithmetic rules:**
- Addition: both operands must have the same rate. Result has the same rate.
- Subtraction: both operands must have the same rate. Result has the same rate. Result is ≥ 0.
- Comparison: both operands must have the same rate.
- Rate conversion: converts ticks to the new rate using cross-multiplication (`value * new_rate // old_rate`), rounding down.

**Example:**
```python
t1 = RationalTime(value=2400, rate=24)   # 100 seconds at 24fps
t2 = RationalTime(value=48, rate=24)     # 2 seconds at 24fps
t3 = t1 + t2                              # 2448 ticks = 102 seconds
assert t3 == RationalTime(value=2448, rate=24)
assert t3.to_seconds() == 102.0
assert t3.to_frames(fps=24) == 2448
```

### 15.2 TimeRange

```python
@dataclass(frozen=True)
class TimeRange:
    """Time range with start time and duration, matching AITL TimeRange.1."""

    start_time: RationalTime
    duration: RationalTime

    @property
    def end_time(self) -> RationalTime: ...

    def overlaps(self, other: TimeRange) -> bool: ...
    def contains(self, time: RationalTime) -> bool: ...
    def contains_range(self, other: TimeRange) -> bool: ...
    def intersects(self, other: TimeRange) -> bool: ...

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimeRange: ...
```

**Parameters:**
- `start_time: RationalTime` — Start of the range.
- `duration: RationalTime` — Duration of the range. Must be ≥ 0.

**Properties:**
- `end_time: RationalTime` — Computed as `start_time + duration`.

**Validation:**
- Both `start_time` and `duration` must have the same rate.
- `duration.value` must be ≥ 0.

**Raises:** `TimelineValidationError` if rates differ or duration is negative.

**Example:**
```python
tr = TimeRange(
    start_time=RationalTime(value=240, rate=24),
    duration=RationalTime(value=480, rate=24),
)
assert tr.end_time == RationalTime(value=720, rate=24)
assert tr.overlaps(TimeRange(
    start_time=RationalTime(value=480, rate=24),
    duration=RationalTime(value=240, rate=24),
))  # True: 480-720 overlaps 480-720
```

### 15.3 Transform

```python
@dataclass
class Transform:
    """Spatial properties for a clip or text segment, matching AITL Transform.1."""

    position: dict[str, float]          # {"x": float, "y": float} in pixels
    scale: dict[str, float] | None = None      # {"x": float, "y": float} multipliers
    rotation: float = 0.0               # degrees clockwise
    opacity: float = 1.0                # 0.0 to 1.0
    anchor: dict[str, float] | None = None     # {"x": float, "y": float} normalized [0,1]
    size: dict[str, int] | None = None         # {"width": int, "height": int} in pixels

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transform: ...
```

### 15.4 Transition

```python
@dataclass
class Transition:
    """Scene-to-scene or clip-to-clip transition, matching AITL Transition.1."""

    id: str
    transition_type: str    # one of AITL transition types
    duration: RationalTime
    direction: str = "in-out"  # "in-out", "in", "out"
    parameters: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transition: ...
```

**Allowed `transition_type` values:**
`"crossfade"`, `"fade-to-black"`, `"fade-from-black"`, `"dip-to-black"`, `"push-left"`, `"push-right"`, `"push-up"`, `"push-down"`, `"wipe-left"`, `"wipe-right"`, `"zoom-in"`, `"zoom-out"`, `"slide-left"`, `"slide-right"`, `"luma-wipe"`, `"custom"`.

### 15.5 Effect

```python
@dataclass
class Effect:
    """Visual or audio post-processing operation, matching AITL Effect.1."""

    id: str
    effect_type: str       # "drop-shadow", "glow", "blur", "color-grade", etc.
    enabled: bool = True
    parameters: dict[str, Any] | None = None
    timeline_range: TimeRange | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Effect: ...
```

### 15.6 CameraMotion

```python
@dataclass
class CameraMotion:
    """Ken Burns-style camera motion, matching AITL CameraMotion.1."""

    start_frame: dict[str, Any]   # {"position": {...}, "scale": float, "rotation": float}
    end_frame: dict[str, Any]
    easing: str = "linear"
    motion_type: str | None = None  # preset name

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CameraMotion: ...
```

### 15.7 Animation

```python
@dataclass
class Animation:
    """Keyframe animation sequence, matching AITL Animation.1."""

    keyframes: list[dict[str, Any]]  # each: {"time": RationalTime, "values": {...}, "easing": str}
    loop: bool = False

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Animation: ...
```

### 15.8 Segment Dataclasses

All segments follow a common pattern:

```python
@dataclass
class VideoClip:
    aitl_schema: str = "VideoClip.1"
    id: str = ""
    name: str = ""
    asset_id: str = ""
    source_range: TimeRange | None = None
    timeline_range: TimeRange | None = None
    transform: Transform | None = None
    speed: float = 1.0
    effects: list[Effect] | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VideoClip: ...
```

**Complete segment type list (12 types):**

| Class | `aitl_schema` | Required Fields | Track Kind |
|---|---|---|---|
| `VideoClip` | `VideoClip.1` | `id`, `asset_id`, `source_range`, `timeline_range` | `"video"` |
| `ImageClip` | `ImageClip.1` | `id`, `asset_id`, `timeline_range` | `"video"` |
| `CaptionSegment` | `Caption.1` | `id`, `text`, `timeline_range` | `"caption"` |
| `SubtitleSegment` | `Subtitle.1` | `id`, `text`, `timeline_range`, `style` | `"caption"` |
| `NarrationClip` | `NarrationClip.1` | `id`, `asset_id`, `source_range`, `timeline_range` | `"audio"` |
| `MusicClip` | `MusicClip.1` | `id`, `asset_id`, `source_range`, `timeline_range` | `"audio"` |
| `SFXClip` | `SFXClip.1` | `id`, `asset_id`, `source_range`, `timeline_range` | `"audio"` |
| `EffectSegment` | `EffectSegment.1` | `id`, `effect`, `timeline_range` | `"effects"` |
| `CameraSegment` | `CameraSegment.1` | `id`, `camera_motion`, `timeline_range` | `"effects"` |
| `MotionSegment` | `MotionSegment.1` | `id`, `animation`, `timeline_range` | `"effects"` |
| `Gap` | `Gap.1` | `id`, `timeline_range` | Any |
| *(base)* | — | — | — |

### 15.9 Track

```python
@dataclass
class Track:
    """Stack of segments arranged along the timeline, matching AITL Track.1."""

    id: str
    kind: str       # "video", "caption", "audio", "effects"
    name: str = ""
    segments: list[Any] = field(default_factory=list)  # segment dataclasses
    effects: list[Effect] | None = None
    metadata: dict[str, Any] | None = None

    def add_segment(self, segment: Any) -> None: ...
    def remove_segment(self, segment_id: str) -> None: ...
    def get_segment(self, segment_id: str) -> Any | None: ...
    def total_duration(self) -> RationalTime: ...
    def has_overlaps(self) -> bool: ...

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track: ...
```

**Validation:**
- `kind` must be one of `"video"`, `"caption"`, `"audio"`, `"effects"`.
- `add_segment()` rejects segments incompatible with the track kind.
- `add_segment()` rejects segments that overlap with existing segments on the same track.

**Raises:** `TimelineValidationError` for kind mismatch; `TimelineOverlapError` for overlap.

### 15.10 Scene

```python
@dataclass
class Scene:
    """One narrative beat in the documentary, matching AITL Scene.1."""

    id: str
    name: str = ""
    duration: RationalTime | None = None   # computed if None
    start_time: RationalTime | None = None  # computed from position in timeline
    tracks: list[Track] = field(default_factory=list)
    transitions: list[Transition] | None = None
    metadata: dict[str, Any] | None = None

    def add_track(self, track: Track) -> None: ...
    def remove_track(self, track_id: str) -> None: ...
    def get_track(self, track_id: str) -> Track | None: ...
    def compute_duration(self) -> RationalTime: ...
    def total_segments(self) -> int: ...

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene: ...
```

**Duration computation:** Scene `duration` is computed as the maximum `end_time` across all tracks within the scene. If all tracks are empty, duration is zero.

### 15.11 Timeline

```python
@dataclass
class Timeline:
    """Top-level timeline container, matching AITL Timeline.1."""

    timeline_version: str = "1.0.0"   # SemVer for data model versioning (C1)
    scenes: list[Scene] = field(default_factory=list)
    metadata: dict[str, Any] | None = None

    def add_scene(self, scene: Scene) -> None: ...
    def remove_scene(self, scene_id: str) -> None: ...
    def get_scene(self, scene_id: str) -> Scene | None: ...
    def total_duration(self) -> RationalTime: ...
    def total_scenes(self) -> int: ...
    def total_segments(self) -> int: ...
    def recompute_start_times(self) -> None: ...

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Timeline: ...
```

**Scene ordering:** Scenes are sequential. Scene `start_time` is computed from the sum of preceding scene durations. `recompute_start_times()` recalculates all scene start times after modification.

**Versioning (C1):** The `timeline_version` field follows SemVer:
- **Major** (e.g., `2.0.0`): Breaking change to the data model. Migration required.
- **Minor** (e.g., `1.1.0`): Additive change (new optional fields, new segment types). Backward compatible.
- **Patch** (e.g., `1.0.1`): Bug fix in serialization/deserialization. No data model change.

### 15.12 TimelineEngine

```python
class TimelineEngine:
    """Canonical timeline data model and manipulation API."""

    def __init__(self, ctx: ProjectContext) -> None: ...

    # --- Lifecycle ---
    def create(self) -> Timeline: ...
    def load(self) -> Timeline: ...
    def save(self, timeline: Timeline) -> None: ...
    def close(self) -> None: ...

    # --- Inspection ---
    def get_timeline(self) -> Timeline | None: ...
    def scene_count(self) -> int: ...
    def segment_count(self) -> int: ...
    def total_duration(self) -> RationalTime | None: ...

    # --- Scene Editing (C3) ---
    def insert_scene(self, scene: Scene, index: int | None = None) -> None: ...
    def remove_scene(self, scene_id: str) -> Scene: ...
    def move_scene(self, scene_id: str, new_index: int) -> None: ...
    def duplicate_scene(self, scene_id: str, new_id: str | None = None) -> Scene: ...

    # --- Track Editing (C3) ---
    def create_track(self, scene_id: str, track: Track, index: int | None = None) -> None: ...
    def remove_track(self, scene_id: str, track_id: str) -> Track: ...
    def reorder_track(self, scene_id: str, track_id: str, new_index: int) -> None: ...

    # --- Segment Editing (C3) ---
    def insert_segment(self, scene_id: str, track_id: str, segment: Any, index: int | None = None) -> None: ...
    def remove_segment(self, scene_id: str, track_id: str, segment_id: str) -> Any: ...
    def move_segment(self, scene_id: str, track_id: str, segment_id: str, new_range: TimeRange) -> None: ...
    def split_segment(self, scene_id: str, track_id: str, segment_id: str, split_point: RationalTime) -> tuple[Any, Any]: ...
    def trim_segment(self, scene_id: str, track_id: str, segment_id: str, new_range: TimeRange) -> None: ...
    def replace_segment(self, scene_id: str, track_id: str, old_segment_id: str, new_segment: Any) -> Any: ...

    # --- Validation ---
    def validate(self, mode: str = "structural") -> TimelineValidationResult: ...
    def validate_scene(self, scene: Scene) -> list[TimelineIssue]: ...

    # --- Serialization ---
    def to_aitl(self) -> dict[str, Any]: ...
    @classmethod
    def from_aitl(cls, ctx: ProjectContext, aitl: dict[str, Any]) -> Timeline: ...
    def export_aitl(self, output_path: Path) -> None: ...
    @classmethod
    def import_aitl(cls, ctx: ProjectContext, input_path: Path) -> Timeline: ...

    # --- Asset Validation ---
    def validate_asset_refs(self, asset_manager: Any) -> list[TimelineIssue]: ...

    # --- Events (C5) ---
    def on_event(self, callback: Callable[[TimelineEvent], None]) -> str: ...
    def off_event(self, listener_id: str) -> None: ...

    # --- Transaction (C4) ---
    def begin(self) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...

    # --- CLI ---
    def info(self) -> dict[str, Any]: ...
```

**Parameters:**
- `ctx: ProjectContext` — Initialized project context for path resolution and lifecycle.

**Raises:** `TimelineError` (or subtypes) for all error conditions.

---

## 16. Object Identity (C2)

### 16.1 Identity Rules

Every Timeline, Scene, Track, and Segment object carries an `id: str` field that serves as its unique identity. The following rules are enforced:

| Rule | Description |
|---|---|
| **Immutable after creation** | The `id` field MUST NOT be modified after object construction. Dataclass instances are constructed with the ID and it is never reassigned. |
| **Globally unique** | No two objects of the same type (Scene, Track, or Segment) may share the same ID within a single Timeline. Cross-type uniqueness is NOT required (a Scene and a Track may share an ID). |
| **UUID4 format** | Auto-generated IDs use UUID4: `xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx` (lowercase hex). |
| **Never reused** | Once an ID is deleted from a Timeline, it MUST NOT be assigned to a new object. The Timeline Engine maintains a set of "retired" IDs that are checked during insertion. |
| **Serialization stable** | IDs are preserved across `to_dict()` / `from_dict()` roundtrips. The serialized `id` field is always a string. |
| **Caller-provided on import** | When deserializing from AITL, the `id` field is taken from the AITL JSON. The Engine validates uniqueness but does not regenerate IDs. |

### 16.2 ID Generation

```python
import uuid

def generate_id() -> str:
    """Generate a UUID4 ID for a new timeline object."""
    return str(uuid.uuid4())
```

### 16.3 Uniqueness Enforcement

The following operations enforce uniqueness:

| Operation | Check |
|---|---|
| `Timeline.add_scene(scene)` | `scene.id` must not duplicate any existing scene ID or any retired scene ID |
| `Scene.add_track(track)` | `track.id` must not duplicate any existing track ID in this scene |
| `Track.add_segment(segment)` | `segment.id` must not duplicate any existing segment ID in this track |
| `Timeline.insert_scene(scene, index)` | Same as `add_scene` |
| `TimelineEngine.duplicate_scene(scene_id)` | New scene gets a fresh UUID4; all child tracks and segments also get fresh UUID4s |

**Raises:** `TimelineDuplicateError` if a uniqueness violation is detected.

### 16.4 Cloning and Duplication

| Operation | Behavior |
|---|---|
| `duplicate_scene(scene_id)` | Deep-copies the Scene and all its Tracks and Segments. All IDs are regenerated (UUID4). The original object is unchanged. Returns the new Scene. |
| `replace_segment(old_id, new_segment)` | The new segment may have any ID (caller-provided or auto-generated). The old segment's ID is retired. |

### 16.5 Deletion and ID Retirement

When an object is removed from the hierarchy:

| Operation | ID Behavior |
|---|---|
| `remove_scene(scene_id)` | Scene ID and all descendant Track and Segment IDs are added to the retired set. |
| `remove_track(track_id)` | Track ID and all descendant Segment IDs are added to the retired set. |
| `remove_segment(segment_id)` | Segment ID is added to the retired set. |

The retired set is stored in `Timeline.metadata["_retired_ids"]` (a list of strings) and persisted across save/load. This prevents accidental ID reuse.

### 16.6 Serialization Identity

During `to_dict()` serialization:
- The `id` field is written as-is (string).
- The `aitl_schema` field is written by the serialization layer (not stored on the dataclass — see §25).
- `_retired_ids` is persisted in `metadata["_retired_ids"]` and excluded from AITL output (stripped during `to_aitl()`).

During `from_dict()` deserialization:
- The `id` field is read from JSON and validated as a non-empty string.
- Duplicate IDs within the same collection raise `TimelineDuplicateError`.
- Unknown fields are preserved in `metadata` for forward compatibility.

---

## 17. Editing API Contracts (C3)

All editing methods operate through the Transaction Model (§18). Each method:
1. Takes a deep copy of the current timeline state.
2. Performs the mutation on the copy.
3. Validates the result.
4. If validation passes, atomically replaces the internal state.
5. If validation fails, the original state is unchanged (rollback).
6. Emits the appropriate timeline event.

### 17.1 Scene Editing

#### `insert_scene(scene: Scene, index: int | None = None) -> None`

**Purpose:** Add a new scene to the timeline.

**Parameters:**
- `scene: Scene` — The scene to insert. Must have a unique `id`.
- `index: int | None` — Position to insert at (0-based). If `None`, appends to the end.

**Returns:** `None`

**Raises:**
- `TimelineDuplicateError` — Scene ID already exists in the timeline.
- `TimelineValidationError` — Scene fails structural validation.
- `TimelineStateError` — Timeline is not loaded (no active timeline).
- `IndexError` — `index` is out of bounds (< 0 or > scene count).

**Preconditions:**
- Timeline is loaded (`get_timeline() is not None`).
- `scene.id` is unique across all scenes in the timeline.
- `scene.id` is not in the retired IDs set.

**Postconditions:**
- Timeline scene count increases by 1.
- Scene is at position `index` (or at the end).
- All scene `start_time` values are recomputed.
- `SceneAdded` event is emitted.

**Complexity:** O(n) where n = scene count (due to start_time recomputation).

---

#### `remove_scene(scene_id: str) -> Scene`

**Purpose:** Remove a scene from the timeline by ID.

**Parameters:**
- `scene_id: str` — The ID of the scene to remove.

**Returns:** The removed `Scene` object (for inspection or re-insertion).

**Raises:**
- `TimelineNotFoundError` — No scene with the given ID exists.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene with `scene_id` exists.

**Postconditions:**
- Scene is removed from the timeline.
- Scene ID and all descendant Track/Segment IDs are added to the retired set.
- Timeline scene count decreases by 1.
- All scene `start_time` values are recomputed.
- `SceneRemoved` event is emitted with the removed scene's data.

**Complexity:** O(n) where n = scene count.

---

#### `move_scene(scene_id: str, new_index: int) -> None`

**Purpose:** Change the position of a scene within the timeline.

**Parameters:**
- `scene_id: str` — The ID of the scene to move.
- `new_index: int` — Target position (0-based).

**Returns:** `None`

**Raises:**
- `TimelineNotFoundError` — No scene with the given ID exists.
- `IndexError` — `new_index` is out of bounds.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene with `scene_id` exists.
- `new_index` is within `[0, scene_count - 1]`.

**Postconditions:**
- Scene is at position `new_index`.
- All scene `start_time` values are recomputed.
- `SceneMoved` event is emitted.

**Complexity:** O(n) where n = scene count.

---

#### `duplicate_scene(scene_id: str, new_id: str | None = None) -> Scene`

**Purpose:** Create a deep copy of a scene with all new IDs.

**Parameters:**
- `scene_id: str` — The ID of the scene to duplicate.
- `new_id: str | None` — Optional ID for the new scene. If `None`, auto-generated (UUID4).

**Returns:** The newly created `Scene` (with all new IDs for scene, tracks, and segments).

**Raises:**
- `TimelineNotFoundError` — No scene with the given ID exists.
- `TimelineDuplicateError` — `new_id` conflicts with an existing scene ID.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene with `scene_id` exists.

**Postconditions:**
- A new Scene exists in the timeline, inserted immediately after the original.
- The new Scene has a new ID (auto-generated or caller-provided).
- All Tracks in the new Scene have new UUID4 IDs.
- All Segments in the new Scene have new UUID4 IDs.
- The original Scene and its descendants are unchanged.
- `SceneAdded` event is emitted for the new scene.

**Complexity:** O(t × s) where t = track count, s = avg segment count per track (deep copy).

---

### 17.2 Track Editing

#### `create_track(scene_id: str, track: Track, index: int | None = None) -> None`

**Purpose:** Add a new track to a scene.

**Parameters:**
- `scene_id: str` — The scene to add the track to.
- `track: Track` — The track to insert. Must have a unique `id` within the scene.
- `index: int | None` — Position to insert at. If `None`, appends to the end.

**Returns:** `None`

**Raises:**
- `TimelineNotFoundError` — Scene with `scene_id` not found.
- `TimelineDuplicateError` — Track ID already exists in the scene.
- `TimelineValidationError` — Track fails validation (invalid `kind`).
- `IndexError` — `index` out of bounds.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene with `scene_id` exists.
- `track.id` is unique within the scene.

**Postconditions:**
- Scene track count increases by 1.
- Track is at position `index` (or at the end).
- `TrackCreated` event is emitted.

**Complexity:** O(t) where t = track count in scene.

---

#### `remove_track(scene_id: str, track_id: str) -> Track`

**Purpose:** Remove a track from a scene.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The ID of the track to remove.

**Returns:** The removed `Track` object.

**Raises:**
- `TimelineNotFoundError` — Scene or track not found.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene and track exist.

**Postconditions:**
- Track is removed from the scene.
- Track ID and all descendant Segment IDs are added to the retired set.
- Scene duration is recomputed.
- `TrackRemoved` event is emitted.

**Complexity:** O(t) where t = track count in scene.

---

#### `reorder_track(scene_id: str, track_id: str, new_index: int) -> None`

**Purpose:** Change the Z-order position of a track within a scene.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The ID of the track to reorder.
- `new_index: int` — Target position (0-based).

**Returns:** `None`

**Raises:**
- `TimelineNotFoundError` — Scene or track not found.
- `IndexError` — `new_index` out of bounds.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene and track exist.
- `new_index` is within `[0, track_count - 1]`.

**Postconditions:**
- Track is at position `new_index` (affects Z-order: last = top).
- `TrackReordered` event is emitted.

**Complexity:** O(t) where t = track count.

---

### 17.3 Segment Editing

#### `insert_segment(scene_id: str, track_id: str, segment: Any, index: int | None = None) -> None`

**Purpose:** Add a new segment to a track.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The track to insert the segment into.
- `segment: Any` — The segment dataclass to insert. Must be compatible with the track kind.
- `index: int | None` — Position to insert at. If `None`, appends to the end.

**Returns:** `None`

**Raises:**
- `TimelineNotFoundError` — Scene or track not found.
- `TimelineTrackError` — Segment type is incompatible with track kind.
- `TimelineOverlapError` — Segment overlaps with an existing segment on the same track.
- `TimelineDuplicateError` — Segment ID already exists in the track.
- `TimelineValidationError` — Segment fails structural validation.
- `IndexError` — `index` out of bounds.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene and track exist.
- Segment type is compatible with track kind (FR-8).
- Segment `timeline_range` does not overlap with any existing segment on the track (FR-9).
- Segment `id` is unique within the track.

**Postconditions:**
- Track segment count increases by 1.
- Segment is at position `index` (or at the end, maintaining temporal order).
- Track duration is recomputed.
- Scene duration is recomputed.
- `SegmentInserted` event is emitted.

**Complexity:** O(s log s) where s = segment count in track (for overlap detection sort).

---

#### `remove_segment(scene_id: str, track_id: str, segment_id: str) -> Any`

**Purpose:** Remove a segment from a track.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The track containing the segment.
- `segment_id: str` — The ID of the segment to remove.

**Returns:** The removed segment dataclass.

**Raises:**
- `TimelineNotFoundError` — Scene, track, or segment not found.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene, track, and segment exist.

**Postconditions:**
- Segment is removed from the track.
- Segment ID is added to the retired set.
- Track duration is recomputed.
- Scene duration is recomputed.
- `SegmentRemoved` event is emitted.

**Complexity:** O(s) where s = segment count in track.

---

#### `move_segment(scene_id: str, track_id: str, segment_id: str, new_range: TimeRange) -> None`

**Purpose:** Change the timeline placement of a segment without altering its content.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The track containing the segment.
- `segment_id: str` — The ID of the segment to move.
- `new_range: TimeRange` — The new `timeline_range` for the segment.

**Returns:** `None`

**Raises:**
- `TimelineNotFoundError` — Scene, track, or segment not found.
- `TimelineOverlapError` — New range overlaps with another segment on the same track.
- `TimelineValidationError` — `new_range` is invalid (negative duration, rate mismatch).
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene, track, and segment exist.
- `new_range` does not overlap with any other segment on the track.

**Postconditions:**
- Segment's `timeline_range` is updated to `new_range`.
- Track duration is recomputed.
- Scene duration is recomputed.
- `SegmentMoved` event is emitted.

**Complexity:** O(s log s) where s = segment count (overlap detection).

---

#### `split_segment(scene_id: str, track_id: str, segment_id: str, split_point: RationalTime) -> tuple[Any, Any]`

**Purpose:** Split a single segment into two segments at the given time point.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The track containing the segment.
- `segment_id: str` — The ID of the segment to split.
- `split_point: RationalTime` — The time point (relative to segment start) at which to split.

**Returns:** A tuple of `(left_segment, right_segment)` — the two resulting segments.

**Raises:**
- `TimelineNotFoundError` — Scene, track, or segment not found.
- `TimelineValidationError` — `split_point` is outside the segment's `timeline_range`, or at the start/end.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene, track, and segment exist.
- Segment has a `timeline_range`.
- `split_point` is strictly within the segment's range (not at start, not at end).
- Segment type supports splitting (Gap, VideoClip, ImageClip, NarrationClip, MusicClip, SFXClip support splitting; CaptionSegment and SubtitleSegment do not).

**Postconditions:**
- Original segment is removed.
- Two new segments are inserted in its place, both with fresh UUID4 IDs.
- Left segment: `timeline_range` from original start to `split_point`.
- Right segment: `timeline_range` from `split_point` to original end.
- For asset-backed segments (VideoClip, NarrationClip, etc.), `source_range` is split proportionally.
- Track duration is unchanged (sum of splits = original duration).
- `SegmentRemoved` event emitted for original; `SegmentInserted` events emitted for both new segments.

**Complexity:** O(s) where s = segment count (re-indexing).

---

#### `trim_segment(scene_id: str, track_id: str, segment_id: str, new_range: TimeRange) -> None`

**Purpose:** Shorten or extend a segment's timeline placement without creating new segments.

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The track containing the segment.
- `segment_id: str` — The ID of the segment to trim.
- `new_range: TimeRange` — The new `timeline_range` (must be within or equal to the original range, or extended with a Gap fill).

**Returns:** `None`

**Raises:**
- `TimelineNotFoundError` — Scene, track, or segment not found.
- `TimelineOverlapError` — New range overlaps with another segment.
- `TimelineValidationError` — `new_range` is invalid.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene, track, and segment exist.
- `new_range` is a valid TimeRange.
- `new_range` does not cause overlap with other segments.

**Postconditions:**
- Segment's `timeline_range` is updated to `new_range`.
- For asset-backed segments, `source_range` is adjusted proportionally (trim from head/tail).
- Track duration is recomputed.
- Scene duration is recomputed.
- `SegmentTrimmed` event is emitted.

**Complexity:** O(s log s) where s = segment count (overlap detection).

---

#### `replace_segment(scene_id: str, track_id: str, old_segment_id: str, new_segment: Any) -> Any`

**Purpose:** Replace a segment with a different segment (potentially different type).

**Parameters:**
- `scene_id: str` — The scene containing the track.
- `track_id: str` — The track containing the segment.
- `old_segment_id: str` — The ID of the segment to replace.
- `new_segment: Any` — The replacement segment. Must be compatible with the track kind.

**Returns:** The original segment (for inspection).

**Raises:**
- `TimelineNotFoundError` — Scene, track, or segment not found.
- `TimelineTrackError` — New segment type is incompatible with track kind.
- `TimelineOverlapError` — New segment overlaps with another segment.
- `TimelineValidationError` — New segment fails validation.
- `TimelineStateError` — Timeline is not loaded.

**Preconditions:**
- Timeline is loaded.
- Scene, track, and old segment exist.
- New segment type is compatible with track kind.
- New segment `timeline_range` does not overlap with other segments.

**Postconditions:**
- Old segment is removed; old segment ID is retired.
- New segment is inserted in the same position.
- If `new_segment.id` is not provided, a UUID4 is auto-generated.
- Track duration is recomputed.
- Scene duration is recomputed.
- `SegmentRemoved` event emitted for old; `SegmentInserted` event emitted for new.

**Complexity:** O(s log s) where s = segment count (overlap detection).

---

## 18. Transaction Model (C4)

### 18.1 Atomic Mutations

Every editing method in §17 is atomic. The transaction lifecycle is:

```
1. snapshot = deep_copy(timeline)       # take snapshot
2. apply_mutation(snapshot, args)       # mutate the snapshot
3. result = validate(snapshot)          # validate the mutated snapshot
4. if result.valid:
     self._timeline = snapshot          # commit: replace internal state
     self._emit_event(event)            # emit event
   else:
     # rollback: original state unchanged
     raise TimelineValidationError(...)
```

### 18.2 Validation Before Commit

Every mutation validates the resulting timeline state before committing:

| Validation Level | Check |
|---|---|
| **Structural** (default) | Field types, required fields, ID uniqueness, temporal bounds |
| **Strict** | Full AITL compliance, segment-track compatibility, overlap detection, asset reference existence |

The validation level used during transactions is the **Structural** level by default. Full Strict validation is available via `validate(mode="strict")` and is called explicitly before `save()`.

### 18.3 Rollback Semantics

If any step in the transaction fails:
- The original `_timeline` reference is unchanged.
- A `TimelineTransactionError` is raised with the specific failure reason.
- No event is emitted.
- No partial state is visible to callers.

### 18.4 Nested Transaction Policy

The Timeline Engine does **not** support nested transactions. Calling `begin()` while already in a transaction raises `TimelineStateError`. This is intentional: nested transactions add complexity with minimal benefit for a single-user, single-process system.

### 18.5 Partial Mutation Policy

Mutations are **atomic** — not partial. If a batch operation (e.g., inserting multiple scenes) is required, the caller must either:
1. Use individual `insert_scene()` calls (each is a separate transaction), or
2. Build the complete timeline offline and use `save()` to persist it atomically.

Partial mutations (apply some changes, check, apply more) are not supported within a single transaction.

### 18.6 Persistence Guarantees

| Operation | Persistence Behavior |
|---|---|
| `save(timeline)` | Atomic write to `timeline/timeline.json` using temp-then-replace pattern. If the write fails, the original file is preserved. |
| `load()` | Reads `timeline/timeline.json`. If the file is corrupted, raises `TimelinePersistenceError`. The in-memory state is not modified until the load completes successfully. |
| `close()` | If the timeline is dirty (modified since last save), auto-saves before closing. Close hooks are fired in registration order. |

### 18.7 Explicit Transaction API

For multi-step operations that require a consistent intermediate state:

```python
engine.begin()        # snapshot current state
try:
    engine.insert_scene(scene_a)
    engine.insert_scene(scene_b)
    engine.create_track(scene_a.id, track)
    engine.commit()   # validate and apply all changes atomically
except Exception:
    engine.rollback()  # restore snapshot
    raise
```

The `begin()` / `commit()` / `rollback()` methods provide explicit control:
- `begin()` — Takes a deep copy of the current timeline state and stores it as the rollback target.
- `commit()` — Validates the current state against the rollback target. If valid, clears the rollback target. If invalid, restores the rollback target.
- `rollback()` — Restores the timeline to the state at `begin()`. Clears the rollback target.

---

## 19. Timeline Event Model (C5)

### 19.1 Event Hierarchy

```python
@dataclass(frozen=True)
class TimelineEvent:
    """Base class for all timeline events."""
    event_type: str           # e.g., "scene.added"
    timestamp: float          # time.time() at emission
    payload: dict[str, Any]   # event-specific data

# Concrete event types (all frozen dataclasses inheriting TimelineEvent):
# TimelineCreated, TimelineLoaded, TimelineSaved, TimelineValidated,
# SceneAdded, SceneRemoved, SceneMoved, SceneDuplicated,
# TrackCreated, TrackRemoved, TrackReordered,
# SegmentInserted, SegmentRemoved, SegmentMoved, SegmentTrimmed, SegmentSplit, SegmentReplaced
```

### 19.2 Event Types and Payloads

| Event | Payload | When Emitted |
|---|---|---|
| `timeline.created` | `{timeline_version, scene_count}` | After `create()` |
| `timeline.loaded` | `{timeline_version, scene_count, total_duration_ticks}` | After `load()` |
| `timeline.saved` | `{path, scene_count, segment_count}` | After `save()` |
| `timeline.validated` | `{valid, fatal_count, warning_count, mode}` | After `validate()` |
| `scene.added` | `{scene_id, scene_index, scene_count}` | After `insert_scene()` or `duplicate_scene()` |
| `scene.removed` | `{scene_id, scene_name, scene_count}` | After `remove_scene()` |
| `scene.moved` | `{scene_id, old_index, new_index}` | After `move_scene()` |
| `scene.duplicated` | `{source_scene_id, new_scene_id}` | After `duplicate_scene()` |
| `track.created` | `{scene_id, track_id, track_kind, track_index}` | After `create_track()` |
| `track.removed` | `{scene_id, track_id, track_kind}` | After `remove_track()` |
| `track.reordered` | `{scene_id, track_id, old_index, new_index}` | After `reorder_track()` |
| `segment.inserted` | `{scene_id, track_id, segment_id, segment_type, timeline_range}` | After `insert_segment()` |
| `segment.removed` | `{scene_id, track_id, segment_id, segment_type}` | After `remove_segment()` |
| `segment.moved` | `{scene_id, track_id, segment_id, old_range, new_range}` | After `move_segment()` |
| `segment.trimmed` | `{scene_id, track_id, segment_id, old_range, new_range}` | After `trim_segment()` |
| `segment.split` | `{scene_id, track_id, original_id, left_id, right_id, split_point}` | After `split_segment()` |
| `segment.replaced` | `{scene_id, track_id, old_id, new_id, old_type, new_type}` | After `replace_segment()` |

### 19.3 Registration Mechanism

```python
def on_event(self, callback: Callable[[TimelineEvent], None]) -> str:
    """Register an event listener. Returns a listener ID for removal."""
    ...

def off_event(self, listener_id: str) -> None:
    """Remove a previously registered event listener."""
    ...
```

- Listeners are stored in an internal list: `list[tuple[str, Callable]]`.
- Listeners are called synchronously in registration order.
- Listener exceptions are caught and logged (WARN level) — they do NOT abort the mutation.
- The `on_event()` return value is a UUID4 string used to unregister.

### 19.4 Dispatch Order

Events are dispatched **after** the mutation is committed (state is already updated). The order is:

1. Mutation is applied to internal state.
2. Events are dispatched synchronously to all registered listeners.
3. The editing method returns.

This ensures that listeners always see a consistent, post-mutation state.

### 19.5 Event Lifecycle

| Phase | Behavior |
|---|---|
| **Emission** | Event is created with `event_type`, `timestamp = time.time()`, and `payload`. |
| **Dispatch** | Listeners are called in registration order. |
| **Error handling** | Listener exceptions are caught, logged at WARNING level, and swallowed. The mutation is NOT rolled back due to listener failures. |
| **Persistence** | Events are NOT persisted to disk. They are in-memory only. |

### 19.6 Naming Convention

Event types use dot-separated lowercase names: `{entity}.{action}`.

- Entity: `timeline`, `scene`, `track`, `segment`
- Action: `created`, `loaded`, `saved`, `validated`, `added`, `removed`, `moved`, `duplicated`, `created`, `reordered`, `inserted`, `trimmed`, `split`, `replaced`

### 19.7 Future Plugin Compatibility

The event model is designed to support future Plugin Manager integration:
- Plugins can register event listeners via `on_event()`.
- The Plugin Manager can wrap `TimelineEngine.on_event()` to route events to plugin hooks.
- Event payloads are `dict[str, Any]` — extensible without breaking existing listeners.
- Unknown event types are ignored by listeners that do not register for them.

---

## 20. Internal Module Design

### 20.1 Module Structure

```
src/docshort/timeline/
├── __init__.py          # Module exports, __all__
├── types.py             # RationalTime, TimeRange, enums (TransitionType, EasingType, MotionPreset)
├── models.py            # Transform, Transition, Effect, CameraMotion, Animation
├── segments.py          # All 12 segment dataclasses + SegmentProtocol
├── track.py             # Track dataclass with kind enforcement and overlap detection
├── scene.py             # Scene dataclass with duration computation
├── timeline.py          # Timeline dataclass (top-level container with versioning and identity)
├── identity.py          # ID generation, uniqueness validation, retired ID tracking
├── validation.py        # TimelineValidator, TimelineValidationResult, TimelineIssue, validation modes
├── exceptions.py        # TimelineError hierarchy
├── engine.py            # TimelineEngine class (orchestrator with transactions and events)
├── serialization.py     # AITL JSON serialization/deserialization (deterministic output)
├── temporal.py          # RationalTime arithmetic operations
├── events.py            # TimelineEvent, event dispatch, listener management
└── transactions.py      # Snapshot, rollback, atomic mutation support
```

### 20.2 Module Responsibilities

| Module | Purpose | Key Classes |
|---|---|---|
| `types.py` | Time primitives and enums | `RationalTime`, `TimeRange`, `TransitionType`, `EasingType`, `MotionPreset` |
| `models.py` | Shared data models | `Transform`, `Transition`, `Effect`, `CameraMotion`, `Animation` |
| `segments.py` | Segment type definitions | `VideoClip`, `ImageClip`, `CaptionSegment`, `SubtitleSegment`, `NarrationClip`, `MusicClip`, `SFXClip`, `EffectSegment`, `CameraSegment`, `MotionSegment`, `Gap` |
| `track.py` | Track with enforcement | `Track` (kind validation, overlap detection, duration computation) |
| `scene.py` | Scene container | `Scene` (track management, duration computation) |
| `timeline.py` | Top-level container | `Timeline` (scene management, total duration, start time recomputation, versioning) |
| `identity.py` | Object identity | `generate_id()`, `validate_uniqueness()`, `RetiredIDSet` |
| `validation.py` | Validation engine | `TimelineValidator`, `TimelineValidationResult`, `TimelineIssue`, validation mode enum |
| `exceptions.py` | Error hierarchy | `TimelineError` and subtypes |
| `engine.py` | Public API orchestrator | `TimelineEngine` (lifecycle, editing, validation, serialization, events, transactions) |
| `serialization.py` | AITL format conversion | `to_aitl_dict()`, `from_aitl_dict()`, `to_aitl_file()`, `from_aitl_file()` — deterministic output |
| `temporal.py` | Time arithmetic helpers | `add_rational()`, `subtract_rational()`, `compare_rational()`, `convert_rate()` |
| `events.py` | Event model | `TimelineEvent`, `EventListener`, `EventDispatcher` |
| `transactions.py` | Transaction support | `TransactionSnapshot`, `begin()`, `commit()`, `rollback()` |

### 20.3 Internal Interfaces

```
TimelineEngine
  ├── uses ProjectContext (path resolution, lifecycle hooks)
  ├── uses Timeline (data model)
  │   ├── contains Scene[]
  │   │   ├── contains Track[]
  │   │   │   ├── contains Segment[] (typed)
  │   │   │   └── contains Effect[]
  │   │   └── contains Transition[]
  │   └── contains metadata
  ├── uses IdentityManager (ID generation, uniqueness, retired IDs)
  ├── uses TimelineValidator (validation)
  │   ├── checks segment-track compatibility
  │   ├── checks temporal bounds
  │   ├── checks required fields
  │   └── checks asset references
  ├── uses serialization module (AITL conversion)
  ├── uses EventDispatcher (event emission)
  ├── uses TransactionManager (snapshot, rollback)
  └── uses AssetManager (asset reference validation)
```

---

## 21. Directory Structure

New files this task will create:

```
src/docshort/timeline/
├── __init__.py          # Module exports
├── types.py             # RationalTime, TimeRange, enums
├── models.py            # Transform, Transition, Effect, CameraMotion, Animation
├── segments.py          # 12 segment dataclasses
├── track.py             # Track dataclass
├── scene.py             # Scene dataclass
├── timeline.py          # Timeline dataclass
├── identity.py          # ID generation and uniqueness (NEW — C2)
├── validation.py        # TimelineValidator + modes
├── exceptions.py        # TimelineError hierarchy
├── engine.py            # TimelineEngine class
├── serialization.py     # AITL JSON conversion
├── temporal.py          # RationalTime arithmetic
├── events.py            # TimelineEvent model (NEW — C5)
└── transactions.py      # Transaction support (NEW — C4)

src/tests/
├── test_timeline_types.py       # RationalTime, TimeRange tests
├── test_timeline_models.py      # Transform, Transition, Effect tests
├── test_timeline_segments.py    # Segment dataclass tests
├── test_timeline_track.py       # Track validation, overlap tests
├── test_timeline_scene.py       # Scene duration, track management tests
├── test_timeline_identity.py    # ID generation, uniqueness, retirement tests (NEW)
├── test_timeline_validation.py  # Validator rule tests + mode tests (UPDATED)
├── test_timeline_serialization.py  # AITL roundtrip tests + deterministic output (UPDATED)
├── test_timeline_engine.py      # Integration tests
├── test_timeline_editing.py     # Editing API tests (NEW — C3)
├── test_timeline_transactions.py  # Transaction/rollback tests (NEW — C4)
├── test_timeline_events.py      # Event model tests (NEW — C5)
└── test_timeline_cli.py         # CLI command tests (if applicable)
```

Modified files:

```
src/docshort/cli/commands/asset.py  → may reference timeline for asset usage reporting
src/docshort/cli/app.py             → add timeline subparser
```

---

## 22. Error Handling Strategy

### 22.1 Exception Hierarchy

```
TimelineError (ProjectError)
├── TimelineValidationError      # Failed validation rules
├── TimelineOverlapError         # Segments overlap on the same track
├── TimelineTrackError           # Track kind / segment type mismatch
├── TimelineNotFoundError        # Scene, track, or segment not found by ID
├── TimelineDuplicateError       # Duplicate ID detected (C2)
├── TimelinePersistenceError     # Save/load/serialization failure
├── TimelineAssetError           # Asset reference validation failure
├── TimelineSecurityError        # Path traversal or unsafe operation
├── TimelineStateError           # Invalid operation for current state
├── TimelineSchemaError          # AITL schema version mismatch
├── TimelineConfigError          # Configuration value invalid
└── TimelineTransactionError     # Transaction failure / rollback (C4)
```

### 22.2 Error Rules

1. **All errors are TimelineError subtypes** — catchable by `except TimelineError:` or `except ProjectError:`.
2. **Validation errors collect multiple issues** — `TimelineValidationResult` contains a list of `TimelineIssue` objects, not a single exception.
3. **Fatal errors raise immediately** — structural errors (missing required fields, type mismatches) raise during construction.
4. **Non-fatal warnings are collected** — deprecated fields, unknown metadata keys, and optional field inconsistencies are logged as warnings.
5. **Error messages include context** — every error includes the path to the offending object (e.g., `scenes[0].tracks[1].segments[2]`).

### 22.3 Error Model

```python
@dataclass
class TimelineIssue:
    severity: str       # "fatal" | "warning" | "info"
    path: str           # JSON path to the issue
    message: str
    rule: str | None = None  # rule identifier (e.g., "TV-001")

@dataclass
class TimelineValidationResult:
    valid: bool
    fatal_errors: list[TimelineIssue]
    warnings: list[TimelineIssue]
```

---

## 23. Logging Requirements

| Level | Event | Data |
|---|---|---|
| DEBUG | Timeline created | `timeline_id`, `project_path` |
| DEBUG | Scene added | `scene_id`, `scene_count` |
| DEBUG | Track added | `track_id`, `scene_id`, `kind` |
| DEBUG | Segment added | `segment_id`, `track_id`, `segment_type` |
| DEBUG | Segment removed | `segment_id`, `track_id` |
| DEBUG | Duration computed | `scene_id`, `duration_ticks`, `duration_seconds` |
| DEBUG | Start times recomputed | `scene_count` |
| DEBUG | Transaction began | `snapshot_id` |
| DEBUG | Transaction committed | `mutation_count` |
| DEBUG | Transaction rolled back | `reason` |
| INFO | Timeline loaded | `scene_count`, `total_duration_ticks` |
| INFO | Timeline saved | `path`, `scene_count`, `segment_count` |
| INFO | Validation passed | `issue_count` (warnings only), `mode` |
| INFO | Event emitted | `event_type`, `listener_count` |
| WARNING | Overlap detected | `track_id`, `segment_a`, `segment_b` |
| WARNING | Unknown segment type | `schema`, `segment_id` |
| WARNING | Deprecated field used | `field`, `schema` |
| WARNING | Event listener failed | `event_type`, `listener_id`, `error` |
| ERROR | Validation failed | `fatal_count`, `warning_count` |
| ERROR | Save failed | `path`, `error` |
| ERROR | Load failed | `path`, `error` |
| ERROR | Identity violation | `object_type`, `duplicate_id` |

---

## 24. Configuration Requirements

The Timeline Engine uses existing configuration values from `Config`:

| Config Key | Type | Used For | Default |
|---|---|---|---|
| `render.fps` | int | Default tick rate for RationalTime | 24 |
| `render.resolution.width` | int | Default frame size for Transform | 1920 |
| `render.resolution.height` | int | Default frame size for Transform | 1080 |

No new configuration keys are added by this specification. The Timeline Engine reads `Config.render` for default values but does not modify the configuration schema.

---

## 25. Deterministic Serialization (Recommended)

### 25.1 Key Ordering

All `to_dict()` methods produce dictionaries with **alphabetically sorted keys**. This ensures that `json.dumps(result, sort_keys=False)` produces the same output regardless of Python's internal dict ordering.

### 25.2 Array Ordering

Arrays (`scenes`, `tracks`, `segments`, `keyframes`) preserve insertion order. The `recompute_start_times()` method sorts scenes by their computed `start_time`. Track and segment arrays maintain the order in which they were added.

### 25.3 aitl_schema Handling

The `aitl_schema` field is **not** stored on dataclass instances. It is injected by the serialization layer during `to_dict()` and stripped during `from_dict()`. This keeps the data model clean and ensures the serialization layer controls schema versioning.

### 25.4 JSON Output

```python
json.dumps(aitl_dict, indent=2, ensure_ascii=False, sort_keys=False)
```

- 2-space indent (matching AITL_SPEC.md §3).
- `ensure_ascii=False` for Unicode support.
- `sort_keys=False` because keys are already sorted by `to_dict()`.

### 25.5 Roundtrip Guarantee

For any Timeline `T`:
```python
T2 = TimelineEngine.from_dict(T.to_dict())
assert T.to_dict() == T2.to_dict()  # byte-identical JSON
```

---

## 26. Stable Ordering Guarantees (Recommended)

| Collection | Ordering Rule |
|---|---|
| `Timeline.scenes` | Ordered by `start_time` (sequential). After mutation, `recompute_start_times()` is called automatically. |
| `Scene.tracks` | Ordered by insertion order. Z-order is last-in-array = top. `reorder_track()` changes position. |
| `Track.segments` | Ordered by `timeline_range.start_time` (temporal). After insertion, segments are sorted by start time. |
| `Transition` within a Scene | Ordered by insertion order. |
| `Effect` within a Track | Ordered by insertion order. |
| `Animation.keyframes` | Ordered by `time` (RationalTime). |

---

## 27. Validation Modes (Recommended)

### 27.1 Fast Mode

**Purpose:** Quick sanity check. Minimal computation.

**Checks:**
- All required fields are present and non-null.
- `id` fields are non-empty strings.
- `timeline_version` is a valid SemVer string.

**Skips:**
- Type coercion checks.
- Overlap detection.
- Asset reference validation.
- AITL schema field validation.

**Target:** < 5ms for 100 scenes.

### 27.2 Structural Mode (Default)

**Purpose:** Full data model validation without external dependencies.

**Checks (superset of Fast):**
- All field types are correct.
- `TimelineValidationError` is raised for type mismatches.
- Segment-track kind compatibility (FR-8).
- Temporal bounds (segments within scene duration).
- Overlap detection within tracks (FR-9).
- Duplicate ID detection.
- Required AITL schema fields present.

**Skips:**
- Asset reference validation (requires AssetManager).
- AITL JSON Schema validation.

**Target:** < 100ms for 100 scenes, 1000 segments.

### 27.3 Strict Mode

**Purpose:** Full AITL compliance validation.

**Checks (superset of Structural):**
- Everything in Structural mode.
- Asset reference validation (requires AssetManager instance).
- AITL-compatible JSON output validation.
- Transition type validation against allowed values.
- Effect type validation.

**Requires:**
- An `AssetManager` instance (or a mock for testing).

**Target:** < 500ms for 100 scenes, 1000 segments, 500 assets.

### 27.4 Validation Mode Selection

```python
result = engine.validate(mode="fast")      # fastest, least thorough
result = engine.validate(mode="structural") # default, no external deps
result = engine.validate(mode="strict")     # full compliance, requires AssetManager
```

---

## 28. Complexity Targets (Recommended)

| Operation | Target | Algorithm |
|---|---|---|
| `insert_scene` | O(n) | Array insertion + start_time recomputation |
| `remove_scene` | O(n) | Array removal + start_time recomputation |
| `move_scene` | O(n) | Array reindex + start_time recomputation |
| `duplicate_scene` | O(t × s) | Deep copy of scene with all tracks and segments |
| `create_track` | O(t) | Array insertion in scene |
| `remove_track` | O(t) | Array removal in scene |
| `reorder_track` | O(t) | Array reindex in scene |
| `insert_segment` | O(s log s) | Array insertion + overlap detection (sort + scan) |
| `remove_segment` | O(s) | Array removal |
| `move_segment` | O(s log s) | Overlap detection for new range |
| `split_segment` | O(s) | Replace one segment with two |
| `trim_segment` | O(s log s) | Overlap detection for new range |
| `replace_segment` | O(s log s) | Overlap detection for new range |
| `validate` (structural) | O(n × t × s) | Full traversal |
| `validate` (fast) | O(n × t × s) | Full traversal, minimal checks per node |
| `to_aitl` | O(n × t × s) | Full traversal + JSON serialization |
| `from_aitl` | O(n × t × s) | JSON parsing + construction |
| `save` | O(n × t × s) | Serialize + atomic write |
| `load` | O(n × t × s) | Read + deserialize + construct |

Where: n = scene count, t = track count per scene, s = segment count per track.

---

## 29. Validation Rules

The following 17 validation rules are checked during `validate()`:

| ID | Rule | Mode | Severity |
|---|---|---|---|
| TV-001 | Timeline has at least one scene | Structural | Fatal |
| TV-002 | All scene IDs are unique | Structural | Fatal |
| TV-003 | All scene `id` fields are non-empty strings | Fast | Fatal |
| TV-004 | All scene `duration` values are non-null RationalTime | Structural | Fatal |
| TV-005 | Scene `start_time` matches computed sequential order | Structural | Warning |
| TV-006 | All track `kind` values are one of: "video", "caption", "audio", "effects" | Structural | Fatal |
| TV-007 | All track IDs within a scene are unique | Structural | Fatal |
| TV-008 | Segment types are compatible with track kind (FR-8 matrix) | Structural | Fatal |
| TV-009 | No two non-Gap segments overlap on the same track (FR-9) | Structural | Fatal |
| TV-010 | All segment `timeline_range` values are within the parent scene's `duration` | Structural | Warning |
| TV-011 | All segment IDs within a track are unique | Structural | Fatal |
| TV-012 | Required fields are present for each segment type (§15.8 table) | Fast | Fatal |
| TV-013 | `RationalTime.value` is ≥ 0 and `rate` is > 0 | Fast | Fatal |
| TV-014 | `TimeRange.start_time` and `duration` have the same rate | Structural | Fatal |
| TV-015 | `timeline_version` is a valid SemVer string | Fast | Fatal |
| TV-016 | All `asset_id` references point to existing assets in AssetManager | Strict | Warning |
| TV-017 | Transition `transition_type` is one of the 16 allowed values | Strict | Fatal |

---

## 30. Security Considerations

1. **Path traversal** — Timeline persistence paths are resolved through `ProjectContext.resolve_path()`, which validates paths stay within the project root.
2. **Asset reference validation** — `asset_id` values are validated against the Asset Manager's registry. Unknown asset IDs produce validation warnings (not fatal errors, to allow partial timeline construction).
3. **Schema version checking** — AITL deserialization checks `aitl_schema` version compatibility. Unknown major versions raise `TimelineSchemaError`.
4. **Input sanitization** — All string fields (scene names, segment text, metadata keys) are passed through without interpretation. No SQL, no shell commands, no template injection.
5. **No secrets in timeline** — Timeline data contains no API keys, tokens, or credentials. Sensitive metadata (if any) is stored in the `extensions` namespace.
6. **ID generation** — UUID4 provides 122 bits of randomness, making accidental collisions astronomically unlikely.
7. **Retired ID tracking** — Prevents ID reuse even across save/load cycles.

---

## 31. Performance Requirements

| Operation | Target | Notes |
|---|---|---|
| Create empty timeline | < 1ms | Object allocation only |
| Add scene with 10 tracks, 50 segments | < 10ms | Construction + validation |
| Validate timeline (100 scenes, 1000 segments) | < 100ms | Full validation pass |
| Serialize to AITL JSON (100 scenes) | < 50ms | JSON serialization |
| Deserialize from AITL JSON (100 scenes) | < 50ms | JSON parsing + construction |
| Detect overlaps (1000 segments per track) | < 10ms | O(n log n) sort + scan |
| Compute total duration (1000 scenes) | < 1ms | Sum of RationalTime values |
| Duplicate scene (10 tracks, 50 segments) | < 5ms | Deep copy |
| Transaction begin/commit (no mutation) | < 1ms | Snapshot only |
| Event dispatch (10 listeners) | < 0.1ms | Synchronous callback |
| Memory: timeline with 1000 scenes, 10K segments | < 50MB | Dataclass instances |
| Memory: serialized AITL JSON (100 scenes) | < 1MB | String representation |

---

## 32. Testing Requirements

### 32.1 Unit Tests

- **RationalTime**: arithmetic (+, -, ==, <, >, <=, >=), rate conversion, to_seconds, to_frames, validation (negative value, zero rate), to_dict/from_dict roundtrip
- **TimeRange**: end_time computation, overlaps, contains, intersects, rate mismatch rejection, to_dict/from_dict roundtrip
- **Transform**: default values, custom values, to_dict/from_dict roundtrip
- **Transition**: all 16 transition types, direction validation, to_dict/from_dict roundtrip
- **Effect**: enabled/disabled, timeline_range, to_dict/from_dict roundtrip
- **CameraMotion**: start/end frames, easing presets, motion_type, to_dict/from_dict roundtrip
- **Animation**: keyframes, loop, to_dict/from_dict roundtrip
- **Segments**: all 12 types, required fields, optional fields, to_dict/from_dict roundtrip for each
- **Track**: kind enforcement (reject wrong segment type), overlap detection, add/remove/get segment, total_duration, to_dict/from_dict roundtrip
- **Scene**: add/remove/get track, compute_duration, total_segments, to_dict/from_dict roundtrip
- **Timeline**: add/remove/get scene, total_duration, total_scenes, recompute_start_times, to_dict/from_dict roundtrip
- **Identity**: UUID4 generation format, uniqueness validation, retired ID tracking, serialization stability, duplicate_scene ID regeneration
- **Validation**: all 17 rules tested with pass/fail cases, all 3 modes tested
- **Exceptions**: hierarchy verification, message content, ProjectError catchability
- **Serialization**: AITL roundtrip (serialize → deserialize → compare), schema version checking, malformed input rejection, deterministic key ordering, byte-identical output

### 32.2 Integration Tests

- **ProjectManager integration**: create project → create timeline → save → close → reopen → load → verify
- **AssetManager integration**: create timeline with asset refs → validate against AssetManager → verify validation catches missing assets
- **AITL Validator integration**: generate timeline → serialize to AITL → validate with AITL Validator → verify pass
- **CLI integration**: `docshort timeline info` → verify JSON output
- **End-to-end**: construct full 3-scene documentary timeline → validate → serialize → deserialize → verify roundtrip

### 32.3 Editing API Tests (C3)

- **Scene editing**: insert at head/tail/middle, remove existing/nonexistent, move to head/tail/middle, duplicate with auto-ID and custom-ID
- **Track editing**: create in scene, remove, reorder Z-order
- **Segment editing**: insert compatible/incompatible, remove, move, split (valid point, boundary, invalid), trim, replace same-type/different-type
- **Edge cases**: insert at index 0, index == len, index > len, remove last scene, remove only segment

### 32.4 Transaction Tests (C4)

- **Atomicity**: begin → mutate → commit → verify state changed
- **Rollback**: begin → mutate → rollback → verify state unchanged
- **Validation failure**: begin → invalid mutate → verify rollback automatic
- **Nested transaction**: begin → begin → verify TimelineStateError
- **Persistence**: save after commit, auto-save on close

### 32.5 Event Tests (C5)

- **Registration**: on_event → verify listener called
- **Unregistration**: on_event → off_event → verify listener NOT called
- **Multiple listeners**: 3 listeners → verify all called in order
- **Listener exception**: listener raises → verify mutation NOT rolled back, warning logged
- **Event payloads**: verify payload contains expected fields for each event type

### 32.6 Test Data

- 3-scene documentary timeline with mixed segment types (video, image, narration, music, caption)
- Large timeline (100 scenes) for performance testing
- Malformed AITL files for error handling tests
- Overlapping segments for overlap detection tests
- Missing asset references for validation tests
- Transaction rollback scenarios
- Event listener registration/removal scenarios

---

## 33. Documentation Requirements

- [ ] `__init__.py` — Module docstring and `__all__` exports
- [ ] All public classes — Class-level docstrings with purpose and usage
- [ ] All public methods — Method-level docstrings with parameters, returns, raises
- [ ] `MODULES.md` — Update Timeline Generator section to reference Timeline Engine
- [ ] `CHANGELOG.md` — Add Timeline Engine entry
- [ ] `SESSION_LOG.md` — Add session entries for spec and implementation
- [ ] `README.md` — Update project status (if applicable)
- [ ] `ADR-003` — Timeline Engine as canonical data model

---

## 34. Acceptance Criteria

1. **AC-1**: `RationalTime(value=2400, rate=24)` represents 100 seconds; `to_seconds()` returns `102.0` after adding `RationalTime(48, 24)`.
2. **AC-2**: `RationalTime` addition, subtraction, and comparison use only integer operations — no floating-point accumulation.
3. **AC-3**: `TimeRange.overlaps()` correctly detects overlapping and non-overlapping ranges.
4. **AC-4**: `Track(kind="video")` rejects `NarrationClip` with `TimelineTrackError`.
5. **AC-5**: `Track(kind="audio")` rejects `VideoClip` with `TimelineTrackError`.
6. **AC-6**: `Track(kind="caption")` rejects `MusicClip` with `TimelineTrackError`.
7. **AC-7**: `Track(kind="effects")` rejects `ImageClip` with `TimelineTrackError`.
8. **AC-8**: `Gap` segments can be placed on any track kind without error.
9. **AC-9**: `Track.has_overlaps()` returns `True` when two non-Gap segments overlap on the same track.
10. **AC-10**: `Track.has_overlaps()` returns `False` when all segments are non-overlapping.
11. **AC-11**: `Scene.compute_duration()` returns the maximum `end_time` across all tracks.
12. **AC-12**: `Timeline.total_duration()` returns the sum of all scene durations.
13. **AC-13**: `Timeline.recompute_start_times()` recalculates all scene `start_time` values based on sequential ordering.
14. **AC-14**: `TimelineEngine.to_aitl()` produces a dict matching the AITL `Project.1` schema with `timeline`, `assets`, and `render` keys.
15. **AC-15**: `TimelineEngine.from_aitl()` deserializes a valid AITL dict into typed Python dataclasses.
16. **AC-16**: `TimelineEngine.validate()` returns `TimelineValidationResult` with `valid=True` for a correctly constructed timeline.
17. **AC-17**: `TimelineEngine.validate()` returns `valid=False` with specific `TimelineIssue` objects for each validation failure.
18. **AC-18**: `TimelineEngine.save()` persists the timeline to `timeline/timeline.json` via `ProjectContext`.
19. **AC-19**: `TimelineEngine.load()` restores the timeline from `timeline/timeline.json` via `ProjectContext`.
20. **AC-20**: `TimelineEngine.validate_asset_refs()` reports unknown `asset_id` values as validation warnings.
21. **AC-21**: All 12 segment types serialize to their exact AITL schema and deserialize back without data loss.
22. **AC-22**: `RationalTime(0, 24)` is considered zero; `RationalTime(24, 24)` is not.
23. **AC-23**: `Transition` validates `transition_type` against the 16 allowed values; rejects unknown types.
24. **AC-24**: `TimelineEngine` errors are catchable by both `except TimelineError:` and `except ProjectError:`.
25. **AC-25**: All public APIs are documented with docstrings including purpose, parameters, returns, and raises.
26. **AC-26**: Ruff passes on all new code.
27. **AC-27**: mypy --strict passes on all new code.
28. **AC-28**: 200+ tests covering all public APIs, validation rules, serialization, editing, transactions, events, edge cases, and integration.
29. **AC-29**: Timeline serialization produces human-readable, 2-space-indented JSON with deterministic key ordering.
30. **AC-30**: No floating-point used for time calculations — all temporal arithmetic is integer-based.
31. **AC-31**: `Timeline.timeline_version` defaults to `"1.0.0"` and is persisted across save/load.
32. **AC-32**: All auto-generated IDs match UUID4 format and are unique within their collection.
33. **AC-33**: Deleted object IDs are retired and never reused within the same Timeline.
34. **AC-34**: `duplicate_scene()` produces a scene with all new UUID4 IDs; original is unchanged.
35. **AC-35**: All 13 editing APIs raise `TimelineStateError` when the timeline is not loaded.
36. **AC-36**: Failed mutations (validation failure) leave the timeline unchanged (transaction rollback).
37. **AC-37**: `begin()` → `rollback()` restores the exact pre-mutation state.
38. **AC-38**: Event listeners receive correct payloads for all 17 event types.
39. **AC-39**: Event listener exceptions do not abort the mutation.
40. **AC-40**: `validate(mode="fast")` completes in < 5ms for 100 scenes.
41. **AC-41**: `validate(mode="structural")` completes in < 100ms for 100 scenes, 1000 segments.
42. **AC-42**: Deterministic serialization: `T.to_dict() == T2.to_dict()` for two Timelines loaded from the same JSON.
43. **AC-43**: `split_segment()` produces two segments whose combined duration equals the original.
44. **AC-44**: `replace_segment()` retires the old ID and inserts the new segment.

---

## 35. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| RationalTime rate mismatch across segments | Arithmetic errors, validation failures | Enforce same-rate requirement at `TimeRange` construction; provide `convert_rate()` for explicit conversion |
| AITL schema evolves after implementation | Serialization breaks | `aitl_schema` version check on deserialization; unknown fields are preserved (forward compatibility) |
| Large timelines (1000+ scenes) exceed memory | OOM on consumer hardware | Dataclasses are lightweight; 1000 scenes ≈ 5MB. No unbounded caches. Performance target: < 50MB for 10K segments |
| Segment type enum grows unmanageably | Maintenance burden | Enum is additive-only; new segment types do not change existing code |
| Overlap detection performance degrades | Slow validation on large tracks | O(n log n) sort + scan algorithm; performance target: < 10ms for 1000 segments |
| Timeline Engine couples too tightly to ProjectManager | Reduces reusability | Engine accepts `ProjectContext` as a parameter, not a global; can be used without PM in tests |
| Asset Manager not yet integrated at test time | Cannot validate asset refs in unit tests | Use mock AssetManager in unit tests; real integration in integration tests |
| AITL JSON format ambiguity (optional fields) | Deserialization produces incomplete objects | All optional fields default to `None` or empty collections; deserialization never fails on missing optional fields |
| Transaction snapshot memory overhead | Large timelines duplicate in memory during transaction | Snapshots are deep copies; for 10K segments ≈ 5MB overhead. Acceptable for single-user model. |
| Event listener performance | Slow listeners block mutations | Listeners are synchronous but short-lived. Document that listeners must not perform I/O. |
| Retired ID set grows unbounded | Memory overhead for long-lived timelines | Retired IDs are stored as strings in metadata; 10K retired IDs ≈ 500KB. Acceptable. |

---

## 36. Assumptions

1. The `ProjectContext` instance passed to `TimelineEngine` is already initialized, open, and pointing to a valid project root.
2. The Project Manager's `timeline/` directory exists at the time `TimelineEngine` is constructed.
3. A single user operates on a single project at a time — no multi-user or multi-process concurrent timeline operations.
4. The timeline is stored as a single AITL JSON file — no chunked or distributed storage.
5. The Rust Renderer reads AITL JSON from the filesystem — it does not import Python timeline objects.
6. All segment types are known at implementation time — plugin-defined segments are a future extension.
7. The default tick rate is 24 (matching `render.fps` default) — configurable via `Config.render.fps`.
8. Scenes are always sequential — no parallel or overlapping scenes (tracks within scenes can overlap in Z-order, but scenes are sequential in time).
9. The transaction model uses deep-copy snapshots — acceptable memory overhead for the expected timeline sizes (1000 scenes, 10K segments).
10. Events are synchronous and in-memory only — persistence of events is a future extension.

---

## 37. Open Questions

1. **Should the Timeline Engine support partial timeline loading (lazy deserialization) for very large timelines?** Not needed for MVP (v0.3 targets < 1000 scenes). Lazy loading can be added to `load()` via offset/limit parameters without API breakage.

2. **Should `TimelineEngine` provide undo/redo capability?** Editing history adds significant complexity (command pattern, snapshot storage). The transaction model provides rollback for failed operations, but user-facing undo is deferred to a future "timeline editing" feature.

3. **Should segment IDs be auto-generated or caller-provided?** The spec supports both: auto-generated UUID4 for new objects, caller-provided for AITL deserialization. Auto-generation can be the default with caller-provided as an override.

4. **Should the Timeline Engine validate against the AITL JSON Schema file (`AITL_SCHEMA.md`) or against its own internal rules?** The spec uses internal validation rules for now. JSON Schema validation can be added as an optional Strictness mode without changing the core API.

5. **Should the Timeline Engine support multiple timelines per project?** The current spec assumes one active timeline per project. Multi-timeline support (e.g., draft vs. final) can be added later by extending `TimelineEngine` with a timeline ID parameter.

---

## 38. Future Extension Points

1. **Plugin-defined segment types** — The `SegmentProtocol` base allows custom segment types to be registered via the Plugin Manager.
2. **Multi-timeline support** — `TimelineEngine` can be extended with a `timeline_id` parameter for multiple timelines per project.
3. **Partial rendering** — `TimelineEngine` can expose scene/track/segment slicing for render subsets.
4. **Timeline diff** — Compare two timelines to identify changes (useful for versioning and undo).
5. **Preview-quality fast renders** — Timeline Engine can generate low-resolution preview metadata.
6. **Collaborative editing** — Operational transforms on the timeline data model (requires conflict resolution).
7. **Timeline templates** — Reusable timeline structures (e.g., "5-scene documentary", "3-act structure") via the Template Manager.
8. **Performance validation** — Estimate render time from timeline complexity before committing to render.
9. **Async events** — Extend the event model with async dispatch for I/O-bound listeners.
10. **Nested transactions** — If multi-step batch operations require intermediate validation, nested transactions can be added without breaking the flat transaction model.

---

## 39. Deliverables

- `tasks/Sprint-3/TASK-012_TIMELINE_ENGINE.md` — This specification document (Revision 2)
- `docs/adr/ADR-003-timeline-engine-canonical-model.md` — Architecture Decision Record explaining Timeline Engine separation
- No implementation code is part of this deliverable

---

## 40. Definition of Done

- [x] All sections of the specification are complete
- [x] All 44 acceptance criteria are documented and verifiable
- [x] All 27 functional requirements are documented
- [x] All 14 non-functional requirements are documented
- [x] All 13 editing APIs are specified with purpose, parameters, returns, raises, preconditions, and postconditions
- [x] All 12 segment types are specified with AITL alignment
- [x] Temporal arithmetic model is defined (integer-based, rate-enforced)
- [x] Validation rules are defined (17 rules with IDs)
- [x] Validation modes are defined (Fast, Structural, Strict)
- [x] Exception hierarchy consistent with ProjectError is defined (12 subtypes)
- [x] Integration with Project Manager, Asset Manager, AITL Validator, and Renderer is documented
- [x] Timeline versioning is defined with migration strategy (C1)
- [x] Object identity is defined with immutable IDs, uniqueness, and retirement (C2)
- [x] Editing API is complete with 13 methods and full contracts (C3)
- [x] Transaction model is defined with atomicity and rollback (C4)
- [x] Timeline event model is defined with 17 event types and payloads (C5)
- [x] Deterministic serialization is specified (C25)
- [x] Stable ordering is specified (C26)
- [x] Complexity targets are documented (C28)
- [x] Security threats and mitigations are documented
- [x] Performance considerations are documented
- [x] Future extensibility points are documented
- [x] Risks and assumptions are documented
- [x] Open questions are identified
- [x] No implementation code has been written
- [x] No existing architecture has been redesigned
- [x] ADR-003 is created

---

## 41. Self Review Checklist

- [x] All functional requirements defined (FR-1 through FR-27)
- [x] Non-functional requirements addressed (performance, security, extensibility)
- [x] No TODOs, placeholders, or ambiguous sections left
- [x] All existing architecture references are respected
- [x] All AITL data models are mapped 1:1 to Timeline Engine dataclasses
- [x] Exception hierarchy mirrors ProjectError/AssetError pattern
- [x] Public APIs are complete with signatures, parameters, returns, and raises
- [x] Editing APIs include preconditions and postconditions
- [x] Transaction model is formally defined
- [x] Event model is formally defined with payloads
- [x] Validation rules are formally defined (17 rules with IDs)
- [x] Validation modes are defined (3 modes)
- [x] Identity rules are formally defined
- [x] Deterministic serialization is formally defined
- [x] Complexity targets are documented
- [x] Security threats and mitigations documented
- [x] Integration with all 4 target systems documented
- [x] Acceptance criteria are objective and testable (44 criteria)
- [x] Risks and assumptions documented
- [x] Open questions clearly identified
- [x] No contradictions with AITL_SPEC.md, ARCHITECTURE.md, MODULES.md, FOUNDING_DECISIONS.md, ADR-001, or ADR-002

---

## 42. Consistency Verification

| Document | Consistent? | Notes |
|---|---|---|
| `ARCHITECTURE.md` | ✅ | Timeline Engine is Module #24 in Layer 3 (Intelligence). Python language. Matches §2 module map. |
| `MODULES.md §24` | ✅ | Purpose, responsibilities, and API match this specification. |
| `MODULES.md §9` | ✅ | Timeline Generator is downstream consumer. Timeline Engine is data model; Generator is assembler. No overlap. |
| `AITL_SPEC.md` | ✅ | All 19 data models map 1:1. `RationalTime.1`, `Scene.1`, `Track.1`, segment types, `Transition.1`, `Effect.1`, `Transform.1`, `CameraMotion.1`, `Animation.1` all aligned. |
| `ADR-001` | ✅ | Timeline Engine is Python (Layer 3). No Rust or C++ involvement. |
| `ADR-002` | ✅ | AITL is the universal contract. Timeline Engine produces/consumes AITL. No other format crosses boundaries. |
| `ADR-003` | ✅ | Created as part of this deliverable. Formalizes Timeline Engine vs Generator separation. |
| `FOUNDING_DECISIONS.md` | ✅ | Documentation-first (spec exists before code). Modular architecture (Timeline Engine is replaceable). Testability (200+ tests). |
| `SYSTEM_LIFECYCLE.md` | ✅ | `timeline/` directory is created by ProjectManager. Timeline Engine initializes after Asset Manager (order 10). |
| `DEPENDENCY_GRAPH.md` | ✅ | Timeline Engine depends on Config, ProjectManager, AssetManager. No circular dependencies. |
| `PROJECT_MODEL.md` | ✅ | Single-user, single-process model. No concurrent access. |

---

## 43. Session Log Update Requirements

Before implementation, add an entry to `docs/history/SESSION_LOG.md`:

```
### YYYY-MM-DD: TASK-012 - Timeline Engine Specification (Revision 2)

- **Files created**: tasks/Sprint-3/TASK-012_TIMELINE_ENGINE.md (revision), docs/adr/ADR-003-timeline-engine-canonical-model.md
- **Files modified**: None (specification only)
- **Key decisions**: Timeline versioning (SemVer), immutable UUID4 IDs, 13-method editing API, transaction model with deep-copy rollback, event model with 17 event types, 3 validation modes, deterministic serialization
- **Status**: DONE (specification — Revision 2)
```

---

## 44. Suggested Commit Message

```
docs(task): revise TASK-012 Timeline Engine specification (R2)

- Resolve C1: timeline_version with SemVer, migration strategy, compatibility rules
- Resolve C2: immutable UUID4 IDs, uniqueness enforcement, retired ID tracking
- Resolve C3: 13 editing APIs with full contracts (pre/post-conditions, complexity)
- Resolve C4: transaction model with atomic mutations, deep-copy rollback, begin/commit/rollback
- Resolve C5: event model with 17 event types, payloads, registration API, dispatch order
- Add ADR-003: Timeline Engine as canonical data model (separation from Generator)
- Add deterministic serialization: sorted keys, stable arrays, byte-identical roundtrip
- Add stable ordering: scenes by start_time, segments by temporal order
- Add 3 validation modes: Fast, Structural, Strict
- Add 17 validation rules with IDs (TV-001 through TV-017)
- Add complexity targets for all major operations
- 44 acceptance criteria, 27 functional requirements, 14 non-functional requirements
- Exception hierarchy: TimelineError → ProjectError (12 subtypes)
- No implementation code; specification only
```

---

*End of TASK-012 specification (Revision 2).*
