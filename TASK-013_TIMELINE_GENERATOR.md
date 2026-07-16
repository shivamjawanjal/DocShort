# TASK-013_TIMELINE_GENERATOR.md

# TASK-013 — Timeline Generator

**Task ID:** TASK-013

**Module:** Timeline Generator

**Status:** Draft (Revision 2 — Post Architecture Review)

**Version:** 2.0

**Phase:** Specification

**Priority:** High

**Owner:** Platform CTO

**Architecture Status:** Approved

**Implementation Status:** Not Started

**Last Updated:** 2026-07-14

**Revision History:** R1 (original draft) → R2 (all Architecture Review conditions C1–C8 resolved)

---

# 1. Executive Summary

The Timeline Generator is a deterministic platform module responsible for transforming structured planning data into a fully validated Timeline object.

It acts as the bridge between planning systems (such as the Story Planner and Scene Planner) and the Timeline Engine.

Unlike AI modules, the Timeline Generator performs no creative reasoning. Its sole responsibility is to assemble planning data into a technically correct timeline using the public APIs of the Timeline Engine.

The generated timeline must satisfy all validation rules, preserve architectural boundaries, and produce identical output for identical input.

This module forms the execution boundary between intelligent planning and deterministic media assembly.

---

# 2. Background

DocShort is designed as a layered architecture where creative reasoning is isolated from deterministic engineering.

Planning modules decide **what** should appear in a video.

The Timeline Engine defines **how** a valid timeline is represented.

A missing layer currently exists between these systems.

Without a Timeline Generator:

* Planning modules would need direct knowledge of Timeline Engine internals.
* Timeline construction logic would become duplicated.
* Validation behavior would become inconsistent.
* Future AI systems would become tightly coupled to timeline implementation details.

The Timeline Generator resolves this architectural gap by providing a dedicated assembly layer responsible for constructing valid Timeline objects.

---

# 3. Problem Statement

The Timeline Engine provides the data structures and validation required to represent a timeline but intentionally avoids making decisions about how timelines should be assembled.

Future planning modules—including the AI Director, Story Planner, and Scene Planner—will generate structured planning data describing scenes, narration, assets, transitions, subtitles, and timing constraints.

These planning modules require a deterministic mechanism for converting planning output into Timeline Engine objects without exposing Timeline Engine internals.

The absence of this module would force multiple systems to implement timeline assembly independently, increasing maintenance costs, introducing inconsistent behavior, and weakening the platform architecture.

The Timeline Generator exists to centralize timeline construction while preserving clear module boundaries.

---

# 4. Objectives

The Timeline Generator shall:

* Transform structured planning data into Timeline Engine objects.
* Assemble complete timelines using only public Timeline Engine APIs.
* Generate deterministic output for identical input.
* Automatically allocate tracks and organize segments.
* Calculate timeline timing information.
* Insert approved transitions.
* Validate generated timelines before returning them.
* Produce generation diagnostics and reports.
* Remain independent from AI reasoning and rendering systems.
* Serve as the single supported mechanism for timeline construction within the platform.

---

# 5. Scope

This task includes:

* Timeline assembly.
* Scene creation.
* Track allocation.
* Segment generation.
* Timeline timing calculations.
* Transition insertion.
* Timeline validation.
* Generation reporting.
* Planning data validation.
* Duration estimation.
* Timeline preview generation.
* Integration with the Timeline Engine.
* Integration with the Asset Manager where asset references are required.

---

# 6. Out of Scope

The following capabilities are explicitly excluded from this task:

* Story generation.
* AI reasoning.
* Prompt engineering.
* Script writing.
* Image generation.
* Voice generation.
* Music generation.
* Asset downloading.
* Asset searching.
* Rendering.
* Video encoding.
* User interface implementation.
* Project management logic.
* Timeline persistence (belongs to Timeline Engine).
* Timeline serialization (belongs to Timeline Engine).

These responsibilities belong to separate platform modules.

---

# 7. Architecture Placement

**Layer:** Layer 3 — Intelligence

**Language:** Python

**Module Position:**

```
                AI Director
                      │
          ┌───────────┴───────────┐
          │                       │
    Story Planner          Scene Planner
          │                       │
          └───────────┬───────────┘
                      │
              Timeline Generator
                      │
              Timeline Engine
                      │
      Asset Manager / Project Manager
                      │
                  Renderer
```

The Timeline Generator is a deterministic assembly layer positioned between planning systems (upstream) and the Timeline Engine (downstream).

It receives structured planning data from upstream planning modules and produces validated Timeline objects suitable for editing, serialization, validation, and rendering.

The module shall not contain business logic related to creative decisions. Its responsibility begins only after planning has been completed.

**Consistent with:** ARCHITECTURE.md §2 (Module Map), ADR-003 (Timeline Engine separation), DEPENDENCY_GRAPH.md §3 (init order).

---

# 8. System Context

### Upstream Modules

* AI Director
* Story Planner
* Scene Planner
* Future Planning Systems

### Downstream Modules

* Timeline Engine

### Lateral References

* Asset Manager (for asset reference validation only)

### External APIs Consumed

* Timeline Engine Public API (data model construction)
* Timeline Engine Validation Layer (via ValidationAdapter)
* Asset Manager Public API (asset existence checks)

No dependency on internal Timeline Engine implementation is permitted.

---

# 9. Design Principles

The Timeline Generator adheres to the following principles:

### Deterministic

Identical input must always produce identical output. No randomness, no non-deterministic ordering, no environment-dependent behavior.

---

### Stateless

No hidden runtime state. No persistent internal cache. No configuration mutations. Each call to a public method is independent.

---

### Pure

Generation must not modify external modules. Planning inputs are never mutated. The generator creates new Timeline Engine objects only.

---

### Modular

Each responsibility belongs to a dedicated internal component. Components are independently testable and replaceable.

---

### Engine Agnostic

The generator constructs timelines using public Timeline Engine APIs only. It never depends on Timeline Engine internals. The Timeline Engine can be replaced without modifying the Generator.

---

### Extensible

Future planning modules (Motion Planner, Camera Planner, Music Planner, Subtitle Planner) should integrate without architectural changes. New segment types and planning models are added without modifying the assembly pipeline.

---

### Testable

Every component shall be independently testable. Determinism guarantees reproducible test results. Stateless design eliminates test ordering dependencies.

---

# 10. Dependencies

## Required Dependencies

| Module | Purpose | Rationale |
|--------|---------|-----------|
| **Timeline Engine** | Data model construction, validation delegation | The Generator builds Timeline Engine objects using its public API. Delegates validation to the Engine's validation layer. |
| **Asset Manager** | Asset reference existence checks | The ValidationAdapter verifies that `asset_id` references in planning data point to existing, READY assets. |
| **Platform Configuration** | Default frame rate, generation options | Reads `Config.render.fps` for default tick rate and generation configuration. No configuration is written. |
| **Platform Logging** | Structured logging | Logs generation lifecycle events, validation failures, and performance metrics. |

## Removed Dependencies

| Dependency | Reason for Removal |
|-----------|-------------------|
| **Project Manager** | The Generator does not persist files, create projects, or manage artifacts. Persistence belongs to the Timeline Engine via `TimelineEngine.save()`. |
| **Timeline Serialization Layer** | The Generator does not serialize timelines. Serialization belongs to the Timeline Engine via `TimelineEngine.to_aitl()`. |

## Dependency Direction

```
Planning Modules
        │
        ▼
Timeline Generator
        │
        ▼
Timeline Engine
```

**Reverse dependencies are strictly prohibited.**

The Timeline Engine shall never depend upon the Timeline Generator (ADR-003).

Planning modules shall never bypass the Timeline Generator to construct Timeline objects directly.

## Dependency Status

| Module | Status |
|--------|--------|
| Timeline Engine | Specification Approved (TASK-012) |
| Asset Manager | Specification Approved (TASK-011) |
| Platform Configuration | Implemented |
| Platform Logging | Implemented |

---

# 11. Public API

The Timeline Generator shall expose a minimal, stable, and deterministic public API.

The public API represents the only supported interface for constructing Timeline objects from planning data.

Internal implementation details shall remain private.

No additional public methods shall be exposed without Platform CTO approval.

---

## 11.1 TimelineGenerator Class

```python
class TimelineGenerator:
    """Deterministic timeline assembly from planning data.

    The Timeline Generator transforms structured planning models
    into validated Timeline Engine objects. It contains no AI reasoning,
    no rendering logic, and no persistence operations.

    The module is stateless. Each method call is independent and
    idempotent for identical inputs.
    """

    def __init__(
        self,
        asset_manager: AssetManager,
        config: Config,
    ) -> None:
        """Initialize the Timeline Generator.

        Parameters:
            asset_manager: Asset Manager instance for asset reference validation.
            config: Platform configuration for default values.

        Returns:
            None.

        Raises:
            TimelineGeneratorConfigurationError: If required dependencies are None.

        Preconditions:
            asset_manager is initialized and operational.
            config is loaded and validated.

        Postconditions:
            Generator is ready to accept planning data.

        Side Effects:
            None.
        """
        ...
```

---

## 11.2 generate()

```python
def generate(
    self,
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
) -> GenerationResult:
    """Generate a complete Timeline from structured planning data.

    Assembles a fully validated Timeline Engine object from the provided
    planning data. The generated Timeline satisfies all Timeline Engine
    validation rules and is suitable for persistence, editing, and rendering.

    The operation is deterministic: identical inputs always produce
    identical outputs.

    Parameters:
        project_plan: Project-wide planning information including frame rate,
            resolution, and generation options. Must not be None.
        story_plan: Complete story structure containing ordered scenes,
            each with shots, narration, subtitles, transitions, and timing
            targets. Must not be None.

    Returns:
        GenerationResult containing:
            - timeline: The generated Timeline Engine object.
            - report: GenerationReport with statistics and diagnostics.
            - validation_result: TimelineValidationResult from post-generation
              validation.

    Raises:
        TimelineGeneratorPlanningError: If planning data is invalid,
            incomplete, or structurally inconsistent.
        TimelineGeneratorValidationError: If the generated Timeline fails
            Timeline Engine validation after assembly.
        TimelineGeneratorAssetError: If required asset references cannot
            be resolved against the Asset Manager.
        TimelineGeneratorInternalError: If an unexpected internal failure
            occurs during generation.

    Preconditions:
        project_plan is valid (passes validate_plan()).
        story_plan is valid (passes validate_plan()).
        All asset references in planning data point to existing assets.

    Postconditions:
        Returned Timeline satisfies Timeline Engine Structural validation.
        No partial timelines are returned on failure.
        Planning input objects are not modified.

    Side Effects:
        None. The generator is pure.
    """
    ...
```

---

## 11.3 validate_plan()

```python
def validate_plan(
    self,
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
) -> PlanningValidationResult:
    """Validate planning data before generation.

    Performs structural validation of the planning data without
    constructing a Timeline. Detects missing fields, invalid references,
    timing inconsistencies, and structural errors early.

    Parameters:
        project_plan: Project-wide planning information to validate.
        story_plan: Story structure to validate.

    Returns:
        PlanningValidationResult containing:
            - valid: bool indicating whether planning data passes validation.
            - errors: list of PlanningIssue objects with severity "fatal".
            - warnings: list of PlanningIssue objects with severity "warning".

    Raises:
        None. This method never raises. All issues are returned in the
            result object.

    Preconditions:
        project_plan and story_plan are non-None objects.

    Postconditions:
        No state is modified. No Timeline is constructed.
        The result accurately reflects the validation status.

    Side Effects:
        None.
    """
    ...
```

---

## 11.4 estimate_duration()

```python
def estimate_duration(
    self,
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
) -> RationalTime:
    """Estimate the total timeline duration without generating a Timeline.

    Computes the expected total duration of the timeline that would be
    generated from the provided planning data. This is a lightweight
    operation that does not construct Timeline Engine objects.

    The estimate accounts for scene durations, transition overlaps,
    and timing targets from the planning data.

    Parameters:
        project_plan: Project-wide planning information (used for frame rate).
        story_plan: Story structure with scene timing targets.

    Returns:
        RationalTime representing the estimated total duration.
        The rate matches the project's frame rate from project_plan.

    Raises:
        TimelineGeneratorPlanningError: If planning data is invalid or
            contains timing information that cannot be estimated.

    Preconditions:
        project_plan is non-None and contains a valid frame rate.
        story_plan is non-None and contains at least one scene.

    Postconditions:
        The returned duration is a close approximation of what generate()
            would produce. Actual duration may vary by up to ±5% due to
            transition overlap calculations.

    Side Effects:
        None.
    """
    ...
```

---

## 11.5 preview()

```python
def preview(
    self,
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
) -> TimelinePreview:
    """Produce a lightweight preview of the generated timeline.

    Generates a summary representation of the timeline without
    constructing full Timeline Engine objects. Useful for fast
    inspection, UI previews, and planning validation.

    The preview includes per-scene summaries, track counts, segment
    counts, estimated duration, and validation status.

    Parameters:
        project_plan: Project-wide planning information.
        story_plan: Story structure to preview.

    Returns:
        TimelinePreview containing:
            - scene_count: Number of scenes.
            - total_duration: Estimated RationalTime duration.
            - scenes: list of ScenePreview objects, each with name,
              estimated duration, track count, and segment count.
            - estimated_track_kinds: set of track kinds that would be
              created (e.g., {"video", "audio", "caption"}).
            - estimated_segment_count: Total segments across all scenes.
            - validation_status: "valid", "warnings", or "errors".
            - issues: list of PlanningIssue objects if validation issues exist.

    Raises:
        TimelineGeneratorPlanningError: If planning data is structurally
            invalid such that even a preview cannot be produced.

    Preconditions:
        project_plan is non-None.
        story_plan is non-None.

    Postconditions:
        The preview is a lightweight summary. No full Timeline is constructed.
        The preview does not guarantee exact output — it is advisory.

    Side Effects:
        None.
    """
    ...
```

---

## 11.6 generate_report()

```python
def generate_report(
    self,
    project_plan: ProjectPlan,
    story_plan: StoryPlan,
    result: GenerationResult,
) -> GenerationReport:
    """Return detailed generation statistics and diagnostics.

    Produces a comprehensive report from a completed generation result.
    Includes timing breakdown, component statistics, validation details,
    and performance metrics.

    Parameters:
        project_plan: The original project planning data.
        story_plan: The original story planning data.
        result: The GenerationResult from a prior generate() call.

    Returns:
        GenerationReport containing:
            - total_duration: RationalTime of the generated timeline.
            - scene_count: Number of scenes generated.
            - segment_count: Total segments generated.
            - track_count: Total tracks generated.
            - timing_breakdown: dict mapping component names to durations.
            - validation_summary: Summary of validation results.
            - warnings: list of diagnostic warnings.
            - statistics: dict of generation statistics (e.g., segments
              per second, scenes per track distribution).

    Raises:
        TimelineGeneratorInternalError: If report generation fails.

    Preconditions:
        result is a valid GenerationResult from generate().

    Postconditions:
        The report is a complete diagnostic summary.

    Side Effects:
        None.
    """
    ...
```

---

## 11.7 API Summary

| Operation | Purpose | Returns | Raises |
|-----------|---------|---------|--------|
| `__init__(asset_manager, config)` | Initialize generator | None | ConfigurationError |
| `generate(project_plan, story_plan)` | Full timeline generation | GenerationResult | PlanningError, ValidationError, AssetError, InternalError |
| `validate_plan(project_plan, story_plan)` | Pre-generation validation | PlanningValidationResult | Never |
| `estimate_duration(project_plan, story_plan)` | Duration estimation | RationalTime | PlanningError |
| `preview(project_plan, story_plan)` | Lightweight preview | TimelinePreview | PlanningError |
| `generate_report(project_plan, story_plan, result)` | Detailed diagnostics | GenerationReport | InternalError |

---

# 12. Planning Data Models

The Timeline Generator introduces planning-side models only.

Timeline Engine models (RationalTime, TimeRange, Scene, Track, segments) remain owned by the Timeline Engine (TASK-012).

Planning models are defined as frozen dataclasses to ensure immutability during generation.

---

## 12.1 ProjectPlan

```python
@dataclass(frozen=True)
class ProjectPlan:
    """Project-wide planning information.

    Contains configuration and metadata that applies to the entire
    timeline generation process. Does not contain scene-level details.
    """

    frame_rate: int = 24
    """Ticks per second for RationalTime. Must be one of: 24, 25, 30, 48, 50, 60."""

    resolution_width: int = 1920
    """Output width in pixels. Must be positive and even."""

    resolution_height: int = 1080
    """Output height in pixels. Must be positive and even."""

    default_transition: str = "crossfade"
    """Default transition type for scenes without explicit transitions.
    Must be one of the 16 AITL transition types."""

    default_transition_duration_seconds: float = 0.5
    """Default transition duration in seconds. Must be >= 0."""

    generation_options: dict[str, Any] | None = None
    """Optional generation flags (e.g., insert_gaps, pad_to_duration)."""

    metadata: dict[str, Any] | None = None
    """Optional project metadata preserved in the generated timeline."""
```

---

## 12.2 StoryPlan

```python
@dataclass(frozen=True)
class StoryPlan:
    """Complete story structure for timeline generation.

    Contains an ordered list of scene plans representing the narrative
    flow of the documentary. This is the primary input to generate().
    """

    scenes: list[ScenePlan]
    """Ordered list of scene plans. Must contain at least one scene."""

    title: str = ""
    """Optional story title for metadata."""

    target_duration_seconds: float | None = None
    """Optional target total duration in seconds. If set, the generator
    will attempt to match this duration through timing adjustments."""

    metadata: dict[str, Any] | None = None
    """Optional story metadata."""
```

---

## 12.3 ScenePlan

```python
@dataclass(frozen=True)
class ScenePlan
    """One logical scene in the documentary structure.

    Contains the shots, narration, subtitles, transitions, and timing
    targets for a single narrative beat.
    """

    id: str
    """Stable scene identifier. Must be unique within the StoryPlan."""

    name: str = ""
    """Human-readable scene name."""

    shot_plans: list[ShotPlan] = field(default_factory=list)
    """Ordered list of visual shots in this scene."""

    narration: NarrationPlan | None = None
    """Optional narration for this scene."""

    subtitle_plans: list[SubtitlePlan] = field(default_factory=list)
    """Optional subtitle segments for this scene."""

    transition_in: TransitionPlan | None = None
    """Optional transition into this scene (from the previous scene)."""

    transition_out: TransitionPlan | None = None
    """Optional transition out of this scene (to the next scene)."""

    timing_target_seconds: float | None = None
    """Optional target duration for this scene in seconds.
    If set, the generator attempts to match this duration."""

    metadata: dict[str, Any] | None = None
    """Optional scene metadata preserved in the generated Timeline."""
```

---

## 12.4 ShotPlan

```python
@dataclass(frozen=True)
class ShotPlan:
    """One visual shot within a scene.

    Defines the visual content, duration, effects, and camera
    instructions for a single shot.
    """

    id: str
    """Stable shot identifier. Must be unique within the ScenePlan."""

    asset: AssetReference | None = None
    """Reference to the visual asset (image or video). None for
    placeholder shots that will use Gap segments."""

    duration_seconds: float
    """Target duration in seconds. Must be > 0."""

    effects: list[str] = field(default_factory=list)
    """List of effect type names to apply (e.g., "drop-shadow", "blur")."""

    camera_motion_preset: str | None = None
    """Optional Ken Burns motion preset name (e.g., "ken-burns-slow-in")."""

    transform_overrides: dict[str, Any] | None = None
    """Optional transform overrides (position, scale, rotation)."""

    metadata: dict[str, Any] | None = None
    """Optional shot metadata."""
```

---

## 12.5 NarrationPlan

```python
@dataclass(frozen=True)
class NarrationPlan:
    """Narration timing and asset reference for a scene.

    Contains the narration text, audio asset reference, word-level
    timing data, and voice configuration.
    """

    text: str
    """Narration text for this scene."""

    asset: AssetReference
    """Reference to the narration audio asset (WAV, MP3)."""

    word_timings: list[WordTiming] = field(default_factory=list)
    """Optional word-level timing data for animated captions.
    Each entry maps a word to its start and end time."""

    voice_id: str | None = None
    """Optional voice identifier for metadata."""

    volume: float = 1.0
    """Narration volume multiplier. Must be >= 0.0 and <= 2.0."""

    metadata: dict[str, Any] | None = None
    """Optional narration metadata."""
```

---

## 12.6 WordTiming

```python
@dataclass(frozen=True)
class WordTiming:
    """Timing data for a single word in narration.

    Used for animated caption synchronization.
    """

    word: str
    """The word text."""

    start_seconds: float
    """Start time in seconds relative to narration start. Must be >= 0."""

    end_seconds: float
    """End time in seconds relative to narration start. Must be > start_seconds."""
```

---

## 12.7 SubtitlePlan

```python
@dataclass(frozen=True)
class SubtitlePlan:
    """Subtitle or caption segment for a scene.

    Defines the text content, timing, and display style for a
    single subtitle/caption segment.
    """

    id: str
    """Stable subtitle identifier. Must be unique within the ScenePlan."""

    text: str
    """Subtitle text content."""

    start_seconds: float
    """Start time in seconds relative to scene start. Must be >= 0."""

    end_seconds: float
    """End time in seconds relative to scene start. Must be > start_seconds."""

    style: str = "default"
    """Subtitle style preset name (e.g., "default", "emphasis", "title")."""

    word_timings: list[WordTiming] = field(default_factory=list)
    """Optional word-level timing for animated highlighting."""

    playback_behavior: str = "pop-on"
    """Playback behavior: "pop-on", "karaoke", "typewriter", "fade-in-out"."""

    metadata: dict[str, Any] | None = None
    """Optional subtitle metadata."""
```

---

## 12.8 TransitionPlan

```python
@dataclass(frozen=True)
class TransitionPlan:
    """Transition requirement between scenes.

    Defines the type, duration, and direction of a transition.
    No creative decisions are made — this is a direct specification.
    """

    transition_type: str
    """Transition type name. Must be one of the 16 AITL transition types:
    "crossfade", "fade-to-black", "fade-from-black", "dip-to-black",
    "push-left", "push-right", "push-up", "push-down", "wipe-left",
    "wipe-right", "zoom-in", "zoom-out", "slide-left", "slide-right",
    "luma-wipe", "custom"."""

    duration_seconds: float = 0.5
    """Transition duration in seconds. Must be >= 0."""

    direction: str = "in-out"
    """Transition direction: "in-out", "in", "out"."""

    parameters: dict[str, Any] | None = None
    """Optional transition-specific parameters (e.g., custom wipe shape)."""
```

---

## 12.9 AssetReference

```python
@dataclass(frozen=True)
class AssetReference:
    """Reference to an asset managed by the Asset Manager.

    The Timeline Generator never owns, downloads, or manages assets.
    It only references them by ID and validates existence.
    """

    asset_id: str
    """Unique asset identifier in the Asset Manager registry."""

    asset_type: str
    """Asset type: "image", "video", "audio", "music"."""

    source_path: str | None = None
    """Optional resolved file path. If None, the generator validates
    that the asset_id exists but does not resolve the path."""

    metadata: dict[str, Any] | None = None
    """Optional asset metadata."""
```

---

# 13. Output Models

## 13.1 GenerationResult

```python
@dataclass(frozen=True)
class GenerationResult:
    """Complete result of a timeline generation operation.

    Returned by generate(). Contains the generated Timeline, the
    generation report, and the validation result.
    """

    timeline: Timeline
    """The generated Timeline Engine object. Satisfies Structural validation."""

    report: GenerationReport
    """Generation statistics, diagnostics, and timing breakdown."""

    validation_result: TimelineValidationResult
    """Result of post-generation Timeline Engine validation."""

    generation_id: str
    """Unique identifier for this generation run (UUID4)."""

    duration_ms: float
    """Wall-clock time for the generation operation in milliseconds."""
```

---

## 13.2 GenerationReport

```python
@dataclass(frozen=True)
class GenerationReport
    """Detailed report from a timeline generation operation.

    Contains statistics, diagnostics, timing breakdown, and warnings.
    """

    total_duration: RationalTime
    """Total duration of the generated timeline."""

    scene_count: int
    """Number of scenes generated."""

    segment_count: int
    """Total segments across all scenes and tracks."""

    track_count: int
    """Total tracks across all scenes."""

    segment_type_counts: dict[str, int]
    """Count of each segment type (e.g., {"VideoClip": 5, "NarrationClip": 3})."""

    timing_breakdown_ms: dict[str, float]
    """Wall-clock time for each generation phase in milliseconds.
    Keys include: "validation", "scene_assembly", "track_allocation",
    "segment_generation", "timing_calculation", "transition_insertion",
    "timeline_validation", "total"."""

    validation_summary: str
    """Summary of validation result: "passed", "passed_with_warnings", "failed"."""

    warnings: list[str]
    """Diagnostic warnings generated during the process."""

    statistics: dict[str, Any]
    """Additional generation statistics (e.g., segments_per_scene_average,
    track_distribution, gap_count)."""
```

---

## 13.3 TimelinePreview

```python
@dataclass(frozen=True)
class TimelinePreview:
    """Lightweight preview of a planned timeline.

    Returned by preview(). Does not contain full Timeline Engine objects.
    """

    scene_count: int
    """Number of scenes that would be generated."""

    total_duration: RationalTime
    """Estimated total duration."""

    scenes: list[ScenePreview]
    """Per-scene preview summaries."""

    estimated_track_kinds: frozenset[str]
    """Set of track kinds that would be created (e.g., frozenset({"video", "audio", "caption"}))."""

    estimated_segment_count: int
    """Total estimated segments across all scenes."""

    validation_status: str
    """"valid", "warnings", or "errors"."""

    issues: list[PlanningIssue]
    """Validation issues found during preview, if any."""
```

---

## 13.4 ScenePreview

```python
@dataclass(frozen=True)
class ScenePreview:
    """Lightweight preview of a single scene."""

    scene_id: str
    """Scene identifier."""

    scene_name: str
    """Scene name."""

    estimated_duration: RationalTime
    """Estimated scene duration."""

    shot_count: int
    """Number of shots in this scene."""

    estimated_track_count: int
    """Estimated tracks that would be created."""

    estimated_segment_count: int
    """Estimated segments in this scene."""

    has_narration: bool
    """Whether this scene includes narration."""

    has_subtitles: bool
    """Whether this scene includes subtitles."""

    has_transition: bool
    """Whether this scene includes a transition."""
```

---

## 13.5 PlanningValidationResult

```python
@dataclass(frozen=True)
class PlanningValidationResult:
    """Result of planning data validation.

    Returned by validate_plan(). Never raises exceptions.
    """

    valid: bool
    """True if planning data passes all fatal validation checks."""

    errors: list[PlanningIssue]
    """Fatal validation issues that prevent generation."""

    warnings: list[PlanningIssue]
    """Non-fatal validation issues that may affect output quality."""

    checked_rules: list[str]
    """List of validation rule IDs that were checked (e.g., ["PG-001", "PG-002"])."""
```

---

## 13.6 PlanningIssue

```python
@dataclass(frozen=True)
class PlanningIssue:
    """A single validation issue found in planning data."""

    severity: str
    """"fatal" or "warning"."""

    path: str
    """Path to the issue location (e.g., "story_plan.scenes[0].shot_plans[1]")."""

    message: str
    """Human-readable description of the issue."""

    rule_id: str
    """Validation rule ID that was violated (e.g., "PG-001")."""
```

---

# 14. Core Data Models — Timeline Engine Ownership

The following models are **owned by the Timeline Engine** (TASK-012).

The Timeline Generator imports and uses them but does not define, modify, or extend them.

| Model | Owner | Generator Usage |
|-------|-------|----------------|
| RationalTime | Timeline Engine | Used for all timing calculations |
| TimeRange | Timeline Engine | Used for segment timeline ranges |
| Scene | Timeline Engine | Created during assembly |
| Track | Timeline Engine | Created during track allocation |
| VideoClip | Timeline Engine | Created by SegmentFactory |
| ImageClip | Timeline Engine | Created by SegmentFactory |
| CaptionSegment | Timeline Engine | Created by SegmentFactory |
| SubtitleSegment | Timeline Engine | Created by SegmentFactory |
| NarrationClip | Timeline Engine | Created by SegmentFactory |
| MusicClip | Timeline Engine | Created by SegmentFactory |
| SFXClip | Timeline Engine | Created by SegmentFactory |
| EffectSegment | Timeline Engine | Created by SegmentFactory |
| CameraSegment | Timeline Engine | Created by SegmentFactory |
| MotionSegment | Timeline Engine | Created by SegmentFactory |
| Gap | Timeline Engine | Created by SegmentFactory for padding |
| Transition | Timeline Engine | Created by TransitionPlanner |
| Transform | Timeline Engine | Created by SegmentFactory |
| Effect | Timeline Engine | Created by SegmentFactory |
| CameraMotion | Timeline Engine | Created by SegmentFactory |
| Animation | Timeline Engine | Created by SegmentFactory |
| Timeline | Timeline Engine | Assembled by TimelineBuilder |

The Generator never imports from `timeline/exceptions.py`, `timeline/serialization.py`, `timeline/engine.py`, or any internal Timeline Engine module.

The Generator uses only the public data model classes and the `TimelineEngine` class public API.

---

# 15. Exception Hierarchy

The Timeline Generator defines a dedicated exception hierarchy.

All exceptions inherit from `ProjectError` (consistent with the platform exception pattern).

```python
class TimelineGeneratorError(ProjectError):
    """Base exception for all Timeline Generator errors.

    Catchable by: except TimelineGeneratorError, except ProjectError.
    """

class TimelineGeneratorPlanningError(TimelineGeneratorError):
    """Invalid, incomplete, or structurally inconsistent planning data.

    Raised when:
        - Required fields are missing from planning models.
        - Scene list is empty.
        - Shot durations are zero or negative.
        - Timing information is inconsistent.
        - Transition types are unsupported.
    """

class TimelineGeneratorValidationError(TimelineGeneratorError):
    """Generated Timeline fails Timeline Engine validation.

    Raised when:
        - Post-generation Timeline Engine Structural validation fails.
        - Segment-track compatibility violations exist.
        - Temporal overlap violations exist.
        - Required Timeline fields are missing.
    """

class TimelineGeneratorAssetError(TimelineGeneratorError):
    """Asset reference validation failure.

    Raised when:
        - An asset_id in planning data does not exist in Asset Manager.
        - An asset referenced as READY is not actually available.
        - Asset type does not match the expected segment type.
    """

class TimelineGeneratorConfigurationError(TimelineGeneratorError):
    """Configuration value is invalid or missing.

    Raised when:
        - Required configuration values are not present.
        - Configuration values are outside valid ranges.
        - Asset Manager or Config dependencies are None.
    """

class TimelineGeneratorInternalError(TimelineGeneratorError):
    """Unexpected internal generation failure.

    Raised when:
        - An internal component raises an unexpected exception.
        - An invariant is violated during generation.
        - A component produces unexpected output.

    This exception indicates a bug. It should be reported.
    """
```

### Exception Rules

1. **All errors are TimelineGeneratorError subtypes** — catchable by `except TimelineGeneratorError:` or `except ProjectError:`.
2. **validate_plan() never raises** — all issues are returned in PlanningValidationResult.
3. **No silent failures** — every error produces an exception or a validation issue.
4. **Every exception includes** an error code, human-readable message, generation stage, and diagnostic information where appropriate.
5. **Partial timelines are never returned** — generation is atomic.

---

# 16. Functional Requirements

Functional requirements define observable system behavior.

Each requirement shall be independently testable.

---

## Generation

### FR-001

The Timeline Generator shall generate a complete Timeline from valid planning data.

### FR-002

Generation shall be deterministic. Identical planning input shall always produce identical Timeline output.

### FR-003

Generation shall fail atomically. Partial timelines shall never be returned.

### FR-004

The Timeline Generator shall use only public Timeline Engine APIs.

### FR-005

The Timeline Generator shall never duplicate validation logic owned by the Timeline Engine.

### FR-006

The Timeline Generator shall never duplicate serialization logic owned by the Timeline Engine.

---

## Scene Assembly

### FR-010

Scenes shall be assembled in the order provided by the StoryPlan.

### FR-011

Scene identifiers from ScenePlan.id shall be preserved as Scene.id in the generated Timeline.

### FR-012

Scene metadata from ScenePlan.metadata shall be preserved in the generated Scene.

### FR-013

Scene durations shall be computed automatically as the maximum end time across all tracks within the scene.

### FR-014

The generator shall create exactly one Scene per ScenePlan in the StoryPlan.

---

## Track Allocation

### FR-020

Tracks shall be allocated automatically based on the content of each scene.

### FR-021

Track ordering shall be deterministic: video tracks first, then audio tracks, then caption tracks, then effects tracks.

### FR-022

Track compatibility rules defined by the Timeline Engine (FR-8 from TASK-012) shall be enforced.

### FR-023

Illegal track assignments shall cause generation to fail with TimelineGeneratorValidationError.

### FR-024

Each scene shall have at minimum one video track.

### FR-025

Narration assets shall be placed on audio tracks.

### FR-026

Subtitle and caption plans shall produce segments on caption tracks.

---

## Segment Generation

### FR-030

Segments shall be created using Timeline Engine segment dataclasses.

### FR-031

Supported segment types include: VideoClip, ImageClip, CaptionSegment, SubtitleSegment, NarrationClip, MusicClip, SFXClip, EffectSegment, CameraSegment, MotionSegment, Gap.

### FR-032

Generated segment identifiers (segment.id) shall be unique within their parent track.

### FR-033

Segment ordering within a track shall follow temporal order based on timeline_range.start_time.

### FR-034

VideoClip segments shall be created for ShotPlan entries with video AssetReferences.

### FR-035

ImageClip segments shall be created for ShotPlan entries with image AssetReferences.

### FR-036

Gap segments shall be created for ShotPlan entries with no AssetReference (placeholder shots).

### FR-037

NarrationClip segments shall be created from NarrationPlan entries.

### FR-038

CaptionSegment segments shall be created from SubtitlePlan entries with word_timings.

### FR-039

SubtitleSegment segments shall be created from SubtitlePlan entries with style information.

---

## Timing

### FR-040

Timeline timing shall be calculated automatically using RationalTime arithmetic from the Timeline Engine.

### FR-041

Segment overlaps shall not occur on the same track unless explicitly permitted (only Gap segments may overlap).

### FR-042

Scene start_time values shall be computed automatically based on sequential ordering of scenes.

### FR-043

Timeline total_duration shall equal the sum of all scene durations.

### FR-044

All timing calculations shall use integer RationalTime arithmetic. No floating-point accumulation errors are permitted.

### FR-045

Scene duration shall be computed as the maximum end_time across all tracks within the scene.

### FR-046

Gap segments shall be inserted when there is temporal space between segments on a track.

---

## Transitions

### FR-050

Transitions shall be inserted according to TransitionPlan data from ScenePlan.transition_in and ScenePlan.transition_out.

### FR-051

Transition validation shall be delegated to the Timeline Engine. The generator does not validate transition types.

### FR-052

If no TransitionPlan is provided, the project default transition from ProjectPlan shall be used.

### FR-053

Transition duration shall be converted from seconds to RationalTime using the project frame rate.

---

## Planning Validation

### FR-060

Planning data shall be validated before generation by validate_plan().

### FR-061

validate_plan() shall check all rules defined in §19 (PG-001 through PG-014).

### FR-062

validate_plan() shall return a PlanningValidationResult without raising exceptions.

---

## Timeline Validation

### FR-070

Generated timelines shall pass Timeline Engine Structural validation before being returned.

### FR-071

The ValidationAdapter shall delegate to TimelineEngine.validate(mode="structural").

### FR-072

If post-generation validation fails, the generator shall raise TimelineGeneratorValidationError with the full validation issues.

### FR-073

Generation shall never return a Timeline that fails validation.

---

## Reporting

### FR-080

Every generate() call shall produce a GenerationReport.

### FR-081

Warnings from internal components shall be preserved in the GenerationReport.

### FR-082

Generation statistics (segment counts, track counts, timing breakdown) shall be included in the report.

### FR-083

generate_report() shall produce a detailed report from an existing GenerationResult.

---

## Integration

### FR-090

The Timeline Generator shall construct Timeline Engine objects using TimelineEngine's public data model classes.

### FR-091

The Timeline Generator shall validate asset references against the AssetManager public API.

### FR-092

The Timeline Generator shall read configuration from Config.render for default frame rate and resolution.

### FR-093

The Timeline Generator shall be the single supported mechanism for constructing Timeline objects from planning data. Planning modules shall not construct Timeline objects directly.

---

# 17. Non-Functional Requirements

### NFR-001

Generation shall be deterministic. Given identical planning data, the generator shall produce byte-identical Timeline Engine objects.

### NFR-002

The module shall be stateless. No persistent runtime state shall exist between method calls.

### NFR-003

The module shall be thread-safe by design. Thread safety is achieved through statelessness, immutable inputs (frozen dataclasses), and the creation of new output objects on each call. No locks are required.

### NFR-004

Public APIs shall be fully typed with type hints and pass `mypy --strict`.

### NFR-005

All code shall pass `ruff` lint checks with the project's configuration.

### NFR-006

All code shall pass `mypy --strict` with no errors.

### NFR-007

The test suite shall achieve ≥90% line coverage on all new source files.

### NFR-008

No internal Timeline Engine implementation details shall be accessed. Only public data model classes and the TimelineEngine public API are used.

### NFR-009

The module shall remain independent from AI providers, LLM APIs, and network calls.

### NFR-010

The module shall support generation of timelines with up to 500 scenes and 5000 segments without performance degradation.

### NFR-011

Memory usage for generation shall not exceed 100MB for timelines with up to 500 scenes and 5000 segments.

### NFR-012

All public APIs shall be documented with docstrings including purpose, parameters, returns, and raises.

### NFR-013

Planning input objects (ProjectPlan, StoryPlan, ScenePlan, etc.) shall never be mutated during generation.

### NFR-014

The module shall be suitable for future parallel generation pipelines where multiple scenes could be assembled concurrently.

---

# 18. Internal Architecture

The Timeline Generator is composed of specialized internal components.

```text
TimelineGenerator
│
├── PlanningValidator
├── SceneAssembler
├── TrackAllocator
├── SegmentFactory
├── TimingCalculator
├── TransitionPlanner
├── TimelineBuilder
├── ValidationAdapter
└── GenerationReporter
```

---

## 18.1 PlanningValidator

Validates incoming planning data before timeline construction begins.

Responsibilities:

* Required field validation (PG-001 through PG-005)
* Structural validation (PG-006 through PG-009)
* Planning consistency (PG-010 through PG-012)
* Reference validation (PG-013, PG-014)

---

## 18.2 SceneAssembler

Builds Timeline Engine Scene objects from ScenePlan data.

Responsibilities:

* Scene ordering (follows StoryPlan.scenes order)
* Scene creation using Timeline Engine Scene dataclass
* Scene metadata preservation
* Scene duration computation

Uses: `Scene` from Timeline Engine.

---

## 18.3 TrackAllocator

Allocates Timeline Engine Track objects within each scene.

Responsibilities:

* Video track creation (for image/video shot plans)
* Audio track creation (for narration, music, SFX)
* Caption track creation (for subtitles, captions)
* Effects track creation (for camera motion, effects)
* Track kind enforcement (delegates to Timeline Engine Track validation)

Uses: `Track` from Timeline Engine.

---

## 18.4 SegmentFactory

Creates Timeline Engine segment objects from planning data.

Responsibilities:

* VideoClip creation from ShotPlan with video assets
* ImageClip creation from ShotPlan with image assets
* CaptionSegment creation from SubtitlePlan
* SubtitleSegment creation from SubtitlePlan with style
* NarrationClip creation from NarrationPlan
* MusicClip creation from music asset references
* Gap creation for empty timeline regions
* Transform and CameraMotion creation from ShotPlan overrides

Uses: All 11 segment types from Timeline Engine.

---

## 18.5 TimingCalculator

Computes deterministic timing using Timeline Engine RationalTime arithmetic.

Responsibilities:

* Segment start times and end times (RationalTime)
* Scene duration computation (max end time across tracks)
* Timeline total duration computation (sum of scene durations)
* Gap insertion for empty temporal regions
* Transition overlap adjustment
* Synchronization of narration timing with visual segments

Uses: `RationalTime`, `TimeRange` from Timeline Engine.

---

## 18.6 TransitionPlanner

Constructs Timeline Engine Transition objects from TransitionPlan data.

Responsibilities:

* Transition creation from TransitionPlan
* Default transition application from ProjectPlan
* Transition duration conversion (seconds → RationalTime)
* Transition type pass-through to Timeline Engine

Uses: `Transition` from Timeline Engine.

---

## 18.7 TimelineBuilder

Coordinates all assembly stages and produces the final Timeline object.

Responsibilities:

* Orchestrate: PlanningValidator → SceneAssembler → TrackAllocator → SegmentFactory → TimingCalculator → TransitionPlanner
* Create Timeline object using Timeline Engine API
* Attach all assembled scenes to the timeline
* Finalize timeline metadata
* Return complete Timeline to the caller

Uses: `Timeline` from Timeline Engine.

---

## 18.8 ValidationAdapter

Delegates timeline validation to the Timeline Engine validation layer.

**Validation mode:** STRUCTURAL

**Rationale:** Structural validation is the correct mode for the Timeline Generator because:

1. **Fast mode** is too permissive — it skips segment-track compatibility and overlap detection, which the Generator must verify.
2. **Strict mode** requires an AssetManager instance and performs asset reference validation. The Generator validates asset references separately during planning validation (PG-013), not during timeline validation.
3. **Structural mode** provides the right balance: it verifies field types, required fields, segment-track compatibility, overlap detection, temporal bounds, and ID uniqueness — all without external dependencies.

The ValidationAdapter calls:
```python
result = timeline_engine.validate(mode="structural")
```

This ensures no validation logic is duplicated. The Timeline Engine owns all validation rules.

---

## 18.9 GenerationReporter

Produces GenerationReport and TimelinePreview objects.

Responsibilities:

* Collect timing breakdown from each generation phase
* Count segments, tracks, and scenes
* Aggregate segment type distribution
* Collect warnings from all components
* Compute validation summary
* Build scene-level preview summaries

---

# 19. Validation Rules

## 19.1 Planning Validation Rules

The following rules are checked by the PlanningValidator during validate_plan() and before generate().

| ID | Rule | Stage | Severity | Failure Behavior | Exception |
|----|------|-------|----------|------------------|-----------|
| PG-001 | StoryPlan.scenes must contain at least one ScenePlan | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-002 | All ScenePlan.id values must be unique within the StoryPlan | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-003 | All ShotPlan.id values must be unique within their ScenePlan | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-004 | All SubtitlePlan.id values must be unique within their ScenePlan | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-005 | ProjectPlan.frame_rate must be a positive integer (24, 25, 30, 48, 50, or 60) | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-006 | All ShotPlan.duration_seconds must be > 0 | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-007 | All SubtitlePlan.end_seconds must be > SubtitlePlan.start_seconds | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-008 | All WordTiming.end_seconds must be > WordTiming.start_seconds | Pre-generation | Warning | Include warning in result | None |
| PG-009 | NarrationPlan.volume must be >= 0.0 and <= 2.0 | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-010 | TransitionPlan.transition_type must be one of the 16 AITL transition types | Pre-generation | Warning | Use project default | None |
| PG-011 | TransitionPlan.duration_seconds must be >= 0 | Pre-generation | Fatal | Reject planning data | PlanningError |
| PG-012 | If ScenePlan has timing_target_seconds, it must be > 0 | Pre-generation | Warning | Ignore timing target | None |
| PG-013 | All AssetReference.asset_id values must exist in AssetManager and have READY status | Pre-generation | Fatal | Reject planning data | AssetError |
| PG-014 | AssetReference.asset_type must match the expected type for the context (image/video/audio) | Pre-generation | Warning | Include warning in result | None |

---

## 19.2 Timeline Validation Rules

After generation, the ValidationAdapter delegates to the Timeline Engine for Structural validation (TASK-012 TV-001 through TV-017). The Generator does not define additional timeline validation rules.

The Generator checks the following post-generation assertions:

| ID | Assertion | Stage | Failure Behavior |
|----|-----------|-------|------------------|
| PG-100 | Timeline Engine Structural validation passes | Post-generation | Raise ValidationError |
| PG-101 | Generated Timeline has at least one Scene | Post-generation | Raise ValidationError |
| PG-102 | All generated Scene objects have non-zero duration | Post-generation | Raise ValidationError |
| PG-103 | Total timeline duration matches computed sum of scene durations | Post-generation | Raise ValidationError |

---

# 20. Package Structure

## 20.1 Module Location

The Timeline Generator lives in a dedicated Python package:

```
src/docshort/timeline_generator/
```

This is separate from the Timeline Engine package (`src/docshort/timeline/`) to maintain clear module boundaries. The Generator imports from the Timeline Engine but they are distinct packages.

## 20.2 File Layout

```
src/docshort/timeline_generator/
├── __init__.py              # Module exports, __all__
├── generator.py             # TimelineGenerator class (primary public API)
├── planning_models.py       # All planning data models (ProjectPlan, StoryPlan, etc.)
├── output_models.py         # Output models (GenerationResult, GenerationReport, etc.)
├── exceptions.py            # Exception hierarchy (TimelineGeneratorError and subtypes)
├── planning_validator.py    # PlanningValidator component
├── scene_assembler.py       # SceneAssembler component
├── track_allocator.py       # TrackAllocator component
├── segment_factory.py       # SegmentFactory component
├── timing_calculator.py     # TimingCalculator component
├── transition_planner.py    # TransitionPlanner component
├── timeline_builder.py      # TimelineBuilder component
├── validation_adapter.py    # ValidationAdapter component
└── generation_reporter.py   # GenerationReporter component

src/tests/
├── test_timeline_generator/
│   ├── __init__.py
│   ├── test_generator.py            # TimelineGenerator integration tests
│   ├── test_planning_models.py      # Planning model construction and validation tests
│   ├── test_output_models.py        # Output model tests
│   ├── test_exceptions.py           # Exception hierarchy tests
│   ├── test_planning_validator.py   # PlanningValidator unit tests (all PG rules)
│   ├── test_scene_assembler.py      # SceneAssembler unit tests
│   ├── test_track_allocator.py      # TrackAllocator unit tests
│   ├── test_segment_factory.py      # SegmentFactory unit tests
│   ├── test_timing_calculator.py    # TimingCalculator unit tests
│   ├── test_transition_planner.py   # TransitionPlanner unit tests
│   ├── test_timeline_builder.py     # TimelineBuilder integration tests
│   ├── test_validation_adapter.py   # ValidationAdapter tests
│   ├── test_generation_reporter.py  # GenerationReporter tests
│   ├── test_determinism.py          # Determinism regression tests
│   ├── test_error_cases.py          # Error handling tests
│   └── test_performance.py          # Performance benchmark tests
```

## 20.3 File Responsibilities

| File | Purpose | Key Classes |
|------|---------|-------------|
| `__init__.py` | Module exports | `__all__` list |
| `generator.py` | Primary public API | `TimelineGenerator` |
| `planning_models.py` | Planning data models | `ProjectPlan`, `StoryPlan`, `ScenePlan`, `ShotPlan`, `NarrationPlan`, `SubtitlePlan`, `TransitionPlan`, `AssetReference`, `WordTiming` |
| `output_models.py` | Generation output models | `GenerationResult`, `GenerationReport`, `TimelinePreview`, `ScenePreview`, `PlanningValidationResult`, `PlanningIssue` |
| `exceptions.py` | Exception hierarchy | `TimelineGeneratorError` and 5 subtypes |
| `planning_validator.py` | Pre-generation validation | `PlanningValidator` |
| `scene_assembler.py` | Scene construction | `SceneAssembler` |
| `track_allocator.py` | Track allocation | `TrackAllocator` |
| `segment_factory.py` | Segment creation | `SegmentFactory` |
| `timing_calculator.py` | Timing computation | `TimingCalculator` |
| `transition_planner.py` | Transition construction | `TransitionPlanner` |
| `timeline_builder.py` | Assembly orchestration | `TimelineBuilder` |
| `validation_adapter.py` | TE validation delegation | `ValidationAdapter` |
| `generation_reporter.py` | Report and preview generation | `GenerationReporter` |

---

# 21. Complexity Targets

| Operation | Time Complexity | Notes |
|-----------|----------------|-------|
| validate_plan() | O(s × r) | s = scene count, r = max rules checked per scene |
| estimate_duration() | O(s) | Sum of scene durations |
| preview() | O(s × q) | q = max shots per scene |
| SceneAssembler | O(s) | One Scene per ScenePlan |
| TrackAllocator | O(s × t) | t = max tracks per scene |
| SegmentFactory | O(s × q) | q = max shots per scene |
| TimingCalculator | O(s × t × seg) | seg = max segments per track |
| TransitionPlanner | O(s) | One transition per scene boundary |
| TimelineBuilder | O(s × t × seg) | Full assembly pass |
| ValidationAdapter | O(s × t × seg) | Delegates to Timeline Engine |
| **Overall generate()** | **O(s × t × seg)** | **Linear in total segment count** |

| Resource | Target |
|----------|--------|
| Memory (generate) | < 100MB for 500 scenes, 5000 segments |
| Memory (preview) | < 10MB for 500 scenes |
| Memory (validate_plan) | < 1MB |
| Wall-clock (generate) | < 2 seconds for 100 scenes, 1000 segments |
| Wall-clock (validate_plan) | < 100ms for 100 scenes |
| Wall-clock (preview) | < 50ms for 100 scenes |
| Wall-clock (estimate_duration) | < 10ms for 100 scenes |

---

# 22. State Model

The Timeline Generator is **stateless**.

```
[Initialized] ──generate()──► [Returns Result]
                              │
[Initialized] ──validate()──► [Returns Validation]
                              │
[Initialized] ──preview()───► [Returns Preview]
```

**Initialization:** The `__init__()` method receives dependencies (AssetManager, Config) and stores them as instance attributes. No initialization side effects occur.

**Execution:** Each public method is independent and idempotent for identical inputs. No method modifies the generator's internal state.

**Completion:** Each method returns a result object. No cleanup is required.

**No persistent runtime state exists.** The generator has no caches, no counters, no accumulated data between calls. Multiple calls to generate() with the same inputs produce independent but identical results.

---

# 23. Persistence Model

The Timeline Generator **never persists files**.

The Timeline Generator **never writes to the project directory**.

The Timeline Generator **never creates, modifies, or deletes files on disk**.

The Timeline Generator returns **in-memory Timeline Engine objects only**.

**Persistence belongs to the Timeline Engine.** After the caller receives a Timeline from generate(), persistence is handled by:

```python
timeline_engine.save(timeline)  # Timeline Engine API
```

**Serialization belongs to the Timeline Engine.** The caller uses:

```python
aitl_dict = timeline_engine.to_aitl()  # Timeline Engine API
```

The Generator does not call save(), to_aitl(), or any serialization method. It constructs in-memory objects and returns them.

---

# 24. Configuration

The Timeline Generator reads configuration from the Platform Configuration module.

| Config Key | Type | Used For | Default |
|------------|------|----------|---------|
| `render.fps` | int | Default frame rate for RationalTime construction | 24 |
| `render.resolution.width` | int | Default output width | 1920 |
| `render.resolution.height` | int | Default output height | 1080 |
| `project.default_tone` | str | Metadata preservation | "educational" |

**Configuration is never hard-coded.** All values are read from the Config object passed to the constructor.

**Configuration is never written.** The Generator is a read-only consumer of configuration.

---

# 25. Logging & Events

## 25.1 Logging

The Timeline Generator shall integrate with the Platform Logging module.

| Level | Event | Data |
|-------|-------|------|
| INFO | Generation started | `generation_id`, `scene_count`, `frame_rate` |
| INFO | Generation completed | `generation_id`, `scene_count`, `segment_count`, `duration_ms` |
| WARNING | Planning validation warnings | `rule_id`, `issue_count`, `path` |
| WARNING | Asset reference warning | `asset_id`, `reason` |
| ERROR | Generation failed | `generation_id`, `error_type`, `stage`, `duration_ms` |
| ERROR | Validation failed | `generation_id`, `fatal_count`, `warning_count` |
| DEBUG | Scene assembled | `scene_id`, `track_count`, `segment_count` |
| DEBUG | Track allocated | `scene_id`, `track_kind`, `track_id` |
| DEBUG | Segment created | `segment_type`, `track_id`, `timeline_range` |
| DEBUG | Timing computed | `scene_id`, `total_duration_ticks` |

Sensitive project information (full narration text, asset paths) shall not be logged at INFO or above.

---

## 25.2 Event Publishing

The generator may emit events including:

| Event | Payload | When |
|-------|---------|------|
| `generation.started` | `{generation_id, scene_count}` | Before generation begins |
| `generation.scene_completed` | `{generation_id, scene_id, segment_count}` | After each scene is assembled |
| `generation.completed` | `{generation_id, total_duration_ms, segment_count}` | After successful generation |
| `generation.failed` | `{generation_id, error_type, stage}` | After generation failure |

Event publication shall use the platform event system if available. Events are advisory and do not affect generation behavior.

---

# 26. Scalability

The Timeline Generator shall support:

| Dimension | Minimum Support |
|-----------|----------------|
| Scenes per timeline | Up to 500 |
| Segments per timeline | Up to 5000 |
| Tracks per scene | Up to 10 |
| Segments per track | Up to 500 |
| Subtitles per scene | Up to 100 |
| Shots per scene | Up to 50 |

without architectural changes, performance degradation exceeding 2x, or memory usage exceeding 100MB.

The design is suitable for future parallel generation pipelines where scenes could be assembled concurrently (NFR-014).

---

# 27. Security Considerations

## 27.1 Input Validation

All planning data is validated by the PlanningValidator before generation begins. Invalid data is rejected with specific error messages.

## 27.2 Defensive Programming

The generator rejects:

* Malformed planning objects (None, wrong types)
* Missing required fields
* Invalid timing (negative durations, zero rates)
* Unsupported transition types
* Incompatible asset references

## 27.3 Exception Safety

Unexpected failures never leave partially constructed timelines visible to callers. Generation is atomic: it either succeeds completely or fails completely.

## 27.4 Serialization Safety

Generated timelines use only Timeline Engine data model classes. No custom serialization logic bypasses the Timeline Engine.

## 27.5 Dependency Isolation

The generator communicates only through public APIs of the Timeline Engine and Asset Manager. No private module internals are accessed.

## 27.6 Resource Limits

Planning data sizes are bounded by the scalability targets in §26. No unbounded allocations are performed.

---

# 28. Performance Requirements

### PR-001

Timeline generation shall complete in O(n) time where n is the total number of segments across all scenes.

### PR-002

Generation complexity shall scale linearly with the number of scenes and segments.

### PR-003

Repeated generation of identical planning data shall produce byte-identical results.

### PR-004

The generator shall avoid unnecessary recomputation. Each segment is created exactly once.

### PR-005

Memory usage shall remain proportional to the generated timeline size, not the input planning data size.

### PR-006

validate_plan() shall complete in O(s × r) time where s = scene count and r = rules per scene.

### PR-007

preview() shall complete in O(s × q) time without constructing Timeline Engine objects.

### PR-008

estimate_duration() shall complete in O(s) time.

---

# 29. Extension Points

The Timeline Generator is designed to support future planning modules without architectural changes.

## 29.1 Future Planning Modules

| Module | Integration Point | Segment Types |
|--------|-------------------|---------------|
| Motion Planner | ShotPlan.camera_motion_preset, Transform | MotionSegment, CameraSegment |
| Camera Planner | ShotPlan.transform_overrides | CameraSegment |
| Music Planner | MusicClip asset references | MusicClip, SFXClip |
| Subtitle Planner | SubtitlePlan entries | SubtitleSegment, CaptionSegment |
| Animation Planner | ShotPlan metadata | MotionSegment |
| Effects Planner | ShotPlan.effects list | EffectSegment |

## 29.2 Extension Mechanism

New planning modules integrate by:

1. Adding fields to existing planning models (frozen dataclasses with optional fields and metadata dicts)
2. Adding new SegmentFactory logic for new segment types
3. No changes to the TimelineBuilder, ValidationAdapter, or public API

## 29.3 Plugin-Based Planning Adapters (Future)

Future versions may support plugin-based planning adapters where external modules register custom planning model types and assembly logic. This is outside the scope of TASK-013.

---

# 30. Testing Requirements

## 30.1 Unit Tests

Every public class and function shall have unit tests.

### PlanningValidator Tests

* Test each PG rule (PG-001 through PG-014) with pass and fail cases
* Test empty story plan
* Test duplicate scene IDs
* Test duplicate shot IDs
* Test invalid frame rates
* Test zero/negative durations
* Test invalid transition types
* Test missing asset references
* Test valid planning data passes all rules

### SceneAssembler Tests

* Test single scene assembly
* Test multiple scene assembly
* Test scene metadata preservation
* Test scene ordering follows StoryPlan order
* Test scene duration computation

### TrackAllocator Tests

* Test video track creation from shot plans
* Test audio track creation from narration
* test caption track creation from subtitles
* Test effects track creation from camera motion
* Test track kind enforcement

### SegmentFactory Tests

* Test VideoClip creation from video AssetReference
* Test ImageClip creation from image AssetReference
* Test Gap creation from null AssetReference
* Test NarrationClip creation from NarrationPlan
* Test CaptionSegment creation from SubtitlePlan
* Test SubtitleSegment creation with style
* Test segment ID uniqueness
* Test segment metadata preservation

### TimingCalculator Tests

* Test RationalTime arithmetic for timing
* Test scene duration = max end time across tracks
* Test gap insertion for empty temporal regions
* Test transition overlap adjustment
* Test zero-duration segments

### TransitionPlanner Tests

* Test transition creation from TransitionPlan
* Test default transition application
* Test transition duration conversion
* Test all 16 transition types

### ValidationAdapter Tests

* Test delegation to TimelineEngine.validate(mode="structural")
* Test valid timeline passes
* Test invalid timeline fails
* Test validation issues are captured

### GenerationReporter Tests

* Test report generation from GenerationResult
* Test timing breakdown accuracy
* Test segment type counting
* Test warning aggregation

## 30.2 Integration Tests

### Full Pipeline Integration

* Construct ProjectPlan + StoryPlan → generate() → verify Timeline
* Verify generated Timeline passes TimelineEngine.validate()
* Verify generated Timeline can be serialized via TimelineEngine.to_aitl()
* Verify serialized AITL can be deserialized back via TimelineEngine.from_aitl()

### Asset Manager Integration

* Generate timeline with valid asset references → verify no errors
* Generate timeline with invalid asset reference → verify AssetError

### Configuration Integration

* Generate with frame_rate=24 → verify RationalTime rates
* Generate with frame_rate=30 → verify RationalTime rates
* Verify default values from Config are applied

### End-to-End Pipeline

* 3-scene documentary with mixed segment types → validate → serialize → deserialize → verify roundtrip

## 30.3 Determinism Tests

* Generate same timeline 100 times → verify all outputs are identical
* Verify segment IDs are deterministic for same inputs
* Verify scene ordering is deterministic
* Verify timing values are deterministic

## 30.4 Regression Tests

* Verify all acceptance criteria (§31) are covered by tests
* Verify all PG rules (§19.1) are covered by tests
* Verify all FR requirements (§16) are covered by tests

## 30.5 Error Tests

* Verify invalid planning data raises PlanningError
* Verify missing asset raises AssetError
* Verify validation failure raises ValidationError
* Verify internal error raises InternalError
* Verify no partial timelines are returned on failure
* Verify validate_plan() never raises

## 30.6 Performance Tests

* Generate 100-scene timeline → verify < 2 seconds
* Generate 500-scene timeline → verify < 10 seconds
* validate_plan() with 100 scenes → verify < 100ms
* preview() with 100 scenes → verify < 50ms
* Memory usage for 500 scenes → verify < 100MB

## 30.7 Test Data Fixtures

| Fixture | Description |
|---------|-------------|
| `minimal_project_plan` | Single scene, single shot, single asset |
| `three_scene_plan` | 3-scene documentary with mixed segment types |
| `large_plan` | 100-scene plan for performance testing |
| `plan_with_invalid_assets` | Planning data with missing asset references |
| `plan_with_timing_conflicts` | Planning data with overlapping subtitles |
| `plan_with_all_segment_types` | Planning data that produces all 11 segment types |
| `plan_with_transitions` | Planning data with all 16 transition types |
| `empty_story_plan` | StoryPlan with no scenes (error case) |

## 30.8 Coverage Target

Minimum **90% line coverage** on all new source files in `src/docshort/timeline_generator/`.

---

# 31. Acceptance Criteria

TASK-013 shall be considered complete when:

### Generation

* AC-001: generate() produces a complete Timeline from valid planning data.
* AC-002: Generation is deterministic — 100 identical runs produce identical output.
* AC-003: Partial timelines are never returned on failure.
* AC-004: Only public Timeline Engine APIs are used (verified by import analysis).

### Planning Validation

* AC-005: validate_plan() returns PlanningValidationResult without raising.
* AC-006: All 14 PG rules (PG-001 through PG-014) are tested with pass and fail cases.
* AC-007: Empty StoryPlan produces a fatal PlanningError.
* AC-008: Duplicate IDs produce a fatal PlanningError.
* AC-009: Missing asset references produce a fatal AssetError.

### Scene Assembly

* AC-010: ScenePlan.id is preserved as Scene.id.
* AC-011: Scene ordering matches StoryPlan.scenes order.
* AC-012: Scene duration is computed as max end time across tracks.

### Track Allocation

* AC-013: Video tracks are created for video/image shot plans.
* AC-014: Audio tracks are created for narration plans.
* AC-015: Caption tracks are created for subtitle plans.
* AC-016: Track kind enforcement matches Timeline Engine FR-8.

### Segment Generation

* AC-017: VideoClip segments have correct asset_id, source_range, timeline_range.
* AC-018: ImageClip segments have correct asset_id, timeline_range.
* AC-019: Gap segments are created for null asset references.
* AC-020: NarrationClip segments have correct asset_id and volume.
* AC-021: CaptionSegment segments have correct text and word timings.
* AC-022: Segment IDs are unique within each track.

### Timing

* AC-023: All timing uses RationalTime (integer ticks).
* AC-024: No floating-point accumulation errors in timing.
* AC-025: Scene start_time values are computed automatically.
* AC-026: Timeline total_duration equals sum of scene durations.

### Transitions

* AC-027: Transitions from TransitionPlan are inserted.
* AC-028: Default transition from ProjectPlan is used when none specified.
* AC-029: All 16 AITL transition types are supported.

### Timeline Validation

* AC-030: Generated timelines pass Timeline Engine Structural validation.
* AC-031: ValidationAdapter delegates to TimelineEngine.validate(mode="structural").
* AC-032: Validation failures raise TimelineGeneratorValidationError.

### Reporting

* AC-033: generate() returns GenerationResult with report and validation_result.
* AC-034: GenerationReport contains accurate segment and track counts.
* AC-035: generate_report() produces detailed diagnostics.

### Preview & Estimation

* AC-036: preview() returns TimelinePreview without constructing Timeline objects.
* AC-037: estimate_duration() returns RationalTime within ±5% of actual.

### Output Models

* AC-038: All planning models are frozen dataclasses.
* AC-039: All output models are frozen dataclasses.
* AC-040: Planning input objects are not mutated during generation.

### Code Quality

* AC-041: All code passes ruff lint checks.
* AC-042: All code passes mypy --strict.
* AC-043: Test suite achieves ≥90% line coverage.
* AC-044: ≥180 tests covering all public APIs, all PG rules, all FRs, edge cases, and integration.

### Integration

* AC-045: Integration test: generate → validate → serialize → deserialize → verify roundtrip.
* AC-046: Integration test: generate with invalid assets → verify AssetError.
* AC-047: Documentation is updated (MODULES.md, CHANGELOG, Session Log).

---

# 32. Milestone Breakdown

Implementation shall be completed in the following milestones.

---

## Milestone 1 — Planning Models & Exceptions

**Dependencies:** None

**Deliverables:**

* `planning_models.py` — All 9 planning data models
* `output_models.py` — All 6 output models
* `exceptions.py` — Complete exception hierarchy
* Unit tests for all models and exceptions

**Estimated Tests:** 40–50

---

## Milestone 2 — Scene Assembly

**Dependencies:** Milestone 1

**Deliverables:**

* `scene_assembler.py` — SceneAssembler component
* Scene ordering, creation, metadata preservation
* Scene duration calculation
* Unit tests for SceneAssembler

**Estimated Tests:** 15–20

---

## Milestone 3 — Track Allocation

**Dependencies:** Milestone 2

**Deliverables:**

* `track_allocator.py` — TrackAllocator component
* Automatic track creation (video, audio, caption, effects)
* Track kind enforcement (delegates to Timeline Engine)
* Unit tests for TrackAllocator

**Estimated Tests:** 15–20

---

## Milestone 4 — Segment Factory

**Dependencies:** Milestone 3

**Deliverables:**

* `segment_factory.py` — SegmentFactory component
* All 11 segment type creation
* Segment metadata preservation
* Unit tests for SegmentFactory

**Estimated Tests:** 30–40

---

## Milestone 5 — Timing Calculator

**Dependencies:** Milestone 4

**Deliverables:**

* `timing_calculator.py` — TimingCalculator component
* RationalTime-based timing computation
* Gap insertion
* Scene and timeline duration calculation
* Unit tests for TimingCalculator

**Estimated Tests:** 20–25

---

## Milestone 6 — Transition Planner & Validation Adapter

**Dependencies:** Milestone 5

**Deliverables:**

* `transition_planner.py` — TransitionPlanner component
* `validation_adapter.py` — ValidationAdapter component
* Transition creation and default application
* Validation delegation to Timeline Engine
* Unit tests for both components

**Estimated Tests:** 15–20

---

## Milestone 7 — Planning Validator & Generation Reporter

**Dependencies:** Milestone 6

**Deliverables:**

* `planning_validator.py` — PlanningValidator component (all PG rules)
* `generation_reporter.py` — GenerationReporter component
* Unit tests for all PG rules and report generation

**Estimated Tests:** 25–30

---

## Milestone 8 — Timeline Builder & Generator

**Dependencies:** Milestone 7

**Deliverables:**

* `timeline_builder.py` — TimelineBuilder component
* `generator.py` — TimelineGenerator class (primary API)
* Full assembly pipeline integration
* `__init__.py` — Module exports

**Estimated Tests:** 20–25

---

## Milestone 9 — Integration, Performance & Documentation

**Dependencies:** Milestone 8

**Deliverables:**

* Integration tests (TE, AM, Config, serialization roundtrip)
* Determinism tests (100-run reproducibility)
* Performance tests (100-scene, 500-scene)
* Error case tests
* MODULES.md §9 update
* CHANGELOG update
* Session Log update
* Final architecture review

**Estimated Tests:** 20–25

---

# 33. Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Planning model evolution breaks existing generators | Medium | Medium | Frozen dataclasses with optional metadata dicts for forward compatibility |
| Timing synchronization errors across tracks | High | Low | Use Timeline Engine RationalTime arithmetic exclusively; test with known-good fixtures |
| Large timeline performance degradation | Medium | Low | Complexity targets defined (§21); performance tests validate scalability |
| Timeline Engine validation mode changes | Low | Low | ValidationAdapter uses "structural" mode; mode is configurable if needed |
| Transition type incompatibilities | Low | Medium | Delegates validation to Timeline Engine; supports all 16 AITL types |
| Asset reference validation latency | Low | Low | AssetManager lookup is O(1) by ID; batch validation not required |
| Future planning model expansion | Low | Medium | Extension points documented (§29); optional fields and metadata dicts |
| MODULES.md §9 API mismatch confusion | Medium | Low | Reconciliation documented (§35); updated API in this specification |

---

# 34. Future Enhancements

Potential future capabilities include:

* Incremental timeline generation (update existing timeline without full regeneration)
* Parallel scene generation (concurrent assembly of independent scenes)
* Streaming generation (progressive timeline construction)
* Plugin-based planning adapters (external modules register custom assembly logic)
* Timeline optimization (automatic pacing adjustments)
* Collaborative generation (multiple planning modules contributing concurrently)
* Multi-project generation (batch processing)

These features are outside the scope of TASK-013.

---

# 35. Documentation Reconciliation

The following documents require updates after TASK-013 is implemented:

| Document | Required Change | Reason |
|----------|----------------|--------|
| **MODULES.md §9** | Update public API from `compose(aitl: dict) -> dict` to the 6-method API defined in §11 | API evolved with architecture |
| **DEPENDENCY_GRAPH.md** | Add Timeline Engine as a dependency of Timeline Generator. Remove Project Manager dependency. | Dependency correction per §10 |
| **MODULES.md §9** | Update Dependencies list to include Timeline Engine, Asset Manager, Config, Logging | Dependency correction per §10 |
| **ARCHITECTURE.md §3** | Update folder structure for `timeline_generator/` package | New package layout per §20 |
| **CHANGELOG.md** | Add TASK-013 Timeline Generator entry | New module |

No changes are required to:

* ARCHITECTURE.md §1–§2 (module map, language boundaries)
* ADR-001, ADR-002, ADR-003
* FOUNDING_DECISIONS.md
* PRD.md
* TASK-012 (Timeline Engine)

---

# 36. Open Questions

| ID | Question | Owner | Status |
|----|----------|-------|--------|
| OQ-001 | Should the generator support batch generation (multiple StoryPlans in a single call)? | Platform CTO | Deferred to future enhancement |
| OQ-002 | Should preview() support a "dry run" mode that constructs but discards Timeline objects for accuracy? | Platform CTO | Deferred — current advisory preview is sufficient for MVP |
| OQ-003 | Should the generator emit events directly, or should events be emitted by the Timeline Engine during construction? | Platform CTO | Recommend: Generator emits generation-level events; Timeline Engine emits object-level events |
| OQ-004 | Should MusicClip and SFXClip creation be moved to a separate AudioPlanner component? | Platform CTO | Deferred — SegmentFactory handles all segment types for simplicity |

---

# 37. References

This specification shall be implemented in accordance with:

* PRD.md
* ARCHITECTURE.md
* MODULES.md
* FOUNDING_DECISIONS.md
* DEPENDENCY_GRAPH.md
* ADR-001 (Three-Language Architecture)
* ADR-002 (AITL Universal Contract)
* ADR-003 (Timeline Engine Canonical Model)
* TASK-013_ARCHITECTURE_DISCOVERY.md
* TASK-012_TIMELINE_ENGINE.md (Timeline Engine Specification)
* TASK_SPEC_TEMPLATE.md
* IMPLEMENTATION_PLAN_TEMPLATE.md

---

# End of Specification

**Specification Status:** Draft v2.0 (Post Architecture Review)

**Next Stage:** Platform CTO Review → Implementation Plan (TASK-013B)

**Implementation Status:** Not Started

**Owner:** Platform CTO

**Architecture Review:** Approved with Conditions (all conditions resolved in R2)
