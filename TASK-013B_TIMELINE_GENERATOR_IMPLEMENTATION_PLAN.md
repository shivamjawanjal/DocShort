# TASK-013B — Timeline Generator Implementation Plan

**Task ID:** TASK-013B
**Sprint:** Sprint 3
**Status:** Draft
**Version:** 1.0
**Owner:** Platform Engineer
**Reviewed By:** Platform CTO
**Prerequisite:** TASK-013 (Specification) — Approved

---

# 1. Objective

Implement the Timeline Generator exactly as defined in
`TASK-013_TIMELINE_GENERATOR.md`.

The implementation must provide deterministic timeline assembly from
planning data, using only public Timeline Engine APIs. The module
must be stateless, thread-safe, and produce identical output for
identical input.

No architectural redesign is permitted.

---

# 2. Scope

Included:

- Planning data models (9 frozen dataclasses)
- Output models (6 frozen dataclasses)
- Exception hierarchy (6 exception classes)
- TimelineGenerator class (6 public methods)
- PlanningValidator component (14 PG rules)
- SceneAssembler component
- TrackAllocator component
- SegmentFactory component (11 segment types)
- TimingCalculator component
- TransitionPlanner component (16 AITL transition types)
- TimelineBuilder component (orchestration)
- ValidationAdapter component (delegates to Timeline Engine)
- GenerationReporter component
- Unit tests (all components)
- Integration tests (TE, AM, Config, serialization roundtrip)
- Determinism tests (100-run reproducibility)
- Performance tests (100-scene, 500-scene)

---

# 3. Out of Scope

The following are NOT implemented in TASK-013B:

- Story generation
- AI reasoning
- Prompt engineering
- Script writing
- Image/voice/music generation
- Asset downloading/searching
- Rendering
- Video encoding
- User interface
- Project management
- Timeline persistence (belongs to Timeline Engine)
- Timeline serialization (belongs to Timeline Engine)

---

# 4. Dependencies

Required completed modules:

- Timeline Engine (TASK-012) — Data model construction, validation delegation
- Asset Manager (TASK-011B/C) — Asset reference existence checks
- Platform Configuration — Default frame rate, generation options
- Platform Logging — Structured logging

Required documents:

- TASK-013 specification (v2.0)
- TASK-012 specification (Timeline Engine)
- AITL_SPEC.md
- ADR-003

---

# 5. Module Layout

New package:

```
src/docshort/timeline_generator/
```

Files:

```
timeline_generator/
├── __init__.py              # Module exports, __all__
├── generator.py             # TimelineGenerator class (primary public API)
├── planning_models.py       # All planning data models
├── output_models.py         # Output models
├── exceptions.py            # Exception hierarchy
├── planning_validator.py    # PlanningValidator component
├── scene_assembler.py       # SceneAssembler component
├── track_allocator.py       # TrackAllocator component
├── segment_factory.py       # SegmentFactory component
├── timing_calculator.py     # TimingCalculator component
├── transition_planner.py    # TransitionPlanner component
├── timeline_builder.py      # TimelineBuilder component
├── validation_adapter.py    # ValidationAdapter component
└── generation_reporter.py   # GenerationReporter component
```

Tests:

```
src/tests/test_timeline_generator/
├── __init__.py
├── test_generator.py
├── test_planning_models.py
├── test_output_models.py
├── test_exceptions.py
├── test_planning_validator.py
├── test_scene_assembler.py
├── test_track_allocator.py
├── test_segment_factory.py
├── test_timing_calculator.py
├── test_transition_planner.py
├── test_timeline_builder.py
├── test_validation_adapter.py
├── test_generation_reporter.py
├── test_determinism.py
├── test_error_cases.py
└── test_performance.py
```

---

# 6. Public API

## TimelineGenerator

```python
class TimelineGenerator:
    def __init__(self, asset_manager: AssetManager, config: Config) -> None: ...
    def generate(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> GenerationResult: ...
    def validate_plan(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> PlanningValidationResult: ...
    def estimate_duration(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> RationalTime: ...
    def preview(self, project_plan: ProjectPlan, story_plan: StoryPlan) -> TimelinePreview: ...
    def generate_report(self, project_plan: ProjectPlan, story_plan: StoryPlan, result: GenerationResult) -> GenerationReport: ...
```

---

# 7. Data Models

## Planning Models (9)

- ProjectPlan
- StoryPlan
- ScenePlan
- ShotPlan
- NarrationPlan
- WordTiming
- SubtitlePlan
- TransitionPlan
- AssetReference

All frozen dataclasses.

## Output Models (6)

- GenerationResult
- GenerationReport
- TimelinePreview
- ScenePreview
- PlanningValidationResult
- PlanningIssue

All frozen dataclasses.

## Timeline Engine Models (imported, not owned)

- RationalTime
- TimeRange
- Scene
- Track
- All 11 segment types
- Transition
- Transform, Effect, CameraMotion, Animation
- Timeline

---

# 8. Exception Hierarchy

```python
TimelineGeneratorError(ProjectError)
├── TimelineGeneratorPlanningError
├── TimelineGeneratorValidationError
├── TimelineGeneratorAssetError
├── TimelineGeneratorConfigurationError
└── TimelineGeneratorInternalError
```

---

# 9. Internal Components

## PlanningValidator

Validates planning data before generation.

Rules: PG-001 through PG-014.

## SceneAssembler

Builds Timeline Engine Scene objects from ScenePlan data.

- Scene ordering follows StoryPlan.scenes order
- Scene IDs preserved from ScenePlan.id
- Scene metadata preserved

## TrackAllocator

Allocates Timeline Engine Track objects within each scene.

- Video tracks for image/video shot plans
- Audio tracks for narration
- Caption tracks for subtitles
- Effects tracks for camera motion

## SegmentFactory

Creates Timeline Engine segment objects from planning data.

Supports all 11 segment types:
- VideoClip, ImageClip, Gap
- NarrationClip
- CaptionSegment, SubtitleSegment
- MusicClip, SFXClip
- EffectSegment, CameraSegment, MotionSegment

## TimingCalculator

Computes deterministic timing using Timeline Engine RationalTime arithmetic.

- Segment start/end times
- Scene duration = max end time across tracks
- Gap insertion for empty temporal regions
- Transition overlap adjustment

## TransitionPlanner

Constructs Timeline Engine Transition objects from TransitionPlan data.

Supports all 16 AITL transition types.

## TimelineBuilder

Coordinates all assembly stages and produces the final Timeline object.

Orchestration order:
1. PlanningValidator
2. SceneAssembler
3. TrackAllocator
4. SegmentFactory
5. TimingCalculator
6. TransitionPlanner

## ValidationAdapter

Delegates timeline validation to Timeline Engine.

Mode: STRUCTURAL

```python
result = timeline_engine.validate(mode="structural")
```

## GenerationReporter

Produces GenerationReport and TimelinePreview objects.

---

# 10. Validation Rules

## Planning Rules (PG-001 to PG-014)

| ID | Rule | Severity |
|----|------|----------|
| PG-001 | StoryPlan.scenes must contain at least one ScenePlan | Fatal |
| PG-002 | All ScenePlan.id values must be unique | Fatal |
| PG-003 | All ShotPlan.id values must be unique within ScenePlan | Fatal |
| PG-004 | All SubtitlePlan.id values must be unique within ScenePlan | Fatal |
| PG-005 | ProjectPlan.frame_rate must be valid (24, 25, 30, 48, 50, 60) | Fatal |
| PG-006 | All ShotPlan.duration_seconds must be > 0 | Fatal |
| PG-007 | All SubtitlePlan.end_seconds must be > start_seconds | Fatal |
| PG-008 | All WordTiming.end_seconds must be > start_seconds | Warning |
| PG-009 | NarrationPlan.volume must be >= 0.0 and <= 2.0 | Fatal |
| PG-010 | TransitionPlan.transition_type must be one of 16 AITL types | Warning |
| PG-011 | TransitionPlan.duration_seconds must be >= 0 | Fatal |
| PG-012 | ScenePlan.timing_target_seconds must be > 0 if set | Warning |
| PG-013 | All AssetReference.asset_id must exist in AssetManager (READY) | Fatal |
| PG-014 | AssetReference.asset_type must match expected type | Warning |

## Post-Generation Assertions (PG-100 to PG-103)

| ID | Assertion | Failure |
|----|-----------|---------|
| PG-100 | Timeline Engine Structural validation passes | Raise ValidationError |
| PG-101 | Generated Timeline has at least one Scene | Raise ValidationError |
| PG-102 | All generated Scenes have non-zero duration | Raise ValidationError |
| PG-103 | Total duration matches computed sum | Raise ValidationError |

---

# 11. Complexity Targets

| Operation | Time Complexity |
|-----------|----------------|
| validate_plan() | O(s × r) |
| estimate_duration() | O(s) |
| preview() | O(s × q) |
| SceneAssembler | O(s) |
| TrackAllocator | O(s × t) |
| SegmentFactory | O(s × q) |
| TimingCalculator | O(s × t × seg) |
| TransitionPlanner | O(s) |
| TimelineBuilder | O(s × t × seg) |
| ValidationAdapter | O(s × t × seg) |
| **Overall generate()** | **O(s × t × seg)** |

---

# 12. Performance Targets

| Metric | Target |
|--------|--------|
| Memory (generate) | < 100MB for 500 scenes, 5000 segments |
| Memory (preview) | < 10MB for 500 scenes |
| Memory (validate_plan) | < 1MB |
| Wall-clock (generate) | < 2s for 100 scenes, 1000 segments |
| Wall-clock (validate_plan) | < 100ms for 100 scenes |
| Wall-clock (preview) | < 50ms for 100 scenes |
| Wall-clock (estimate_duration) | < 10ms for 100 scenes |

---

# 13. Testing Strategy

## Unit Tests (~80-100)

- PlanningValidator: All 14 PG rules with pass/fail cases
- SceneAssembler: Scene ordering, creation, metadata, duration
- TrackAllocator: Track creation, kind enforcement
- SegmentFactory: All 11 segment types, ID uniqueness
- TimingCalculator: RationalTime arithmetic, gap insertion
- TransitionPlanner: All 16 transition types, defaults
- ValidationAdapter: Delegation to TE, pass/fail
- GenerationReporter: Report generation, statistics

## Integration Tests (~15-20)

- Full pipeline: ProjectPlan + StoryPlan → generate() → verify Timeline
- TE integration: validate(), to_aitl(), from_aitl() roundtrip
- AM integration: valid/invalid asset references
- Config integration: frame rate, resolution

## Determinism Tests (~5)

- Generate same timeline 100 times → identical output
- Segment IDs deterministic
- Scene ordering deterministic
- Timing values deterministic

## Performance Tests (~5)

- 100-scene generation < 2s
- 500-scene generation < 10s
- validate_plan() 100 scenes < 100ms
- preview() 100 scenes < 50ms
- Memory 500 scenes < 100MB

## Error Tests (~10)

- Invalid planning data → PlanningError
- Missing asset → AssetError
- Validation failure → ValidationError
- Internal error → InternalError
- No partial timelines on failure
- validate_plan() never raises

**Target: 180+ tests total**

---

# 14. Test Fixtures

| Fixture | Description |
|---------|-------------|
| minimal_project_plan | Single scene, single shot, single asset |
| three_scene_plan | 3-scene documentary with mixed segment types |
| large_plan | 100-scene plan for performance testing |
| plan_with_invalid_assets | Planning data with missing asset references |
| plan_with_timing_conflicts | Planning data with overlapping subtitles |
| plan_with_all_segment_types | Planning data that produces all 11 segment types |
| plan_with_transitions | Planning data with all 16 transition types |
| empty_story_plan | StoryPlan with no scenes (error case) |

---

# 15. Implementation Order

## Milestone 1 — Planning Models & Exceptions

**Files:**
- `planning_models.py`
- `output_models.py`
- `exceptions.py`

**Tests:**
- `test_planning_models.py`
- `test_output_models.py`
- `test_exceptions.py`

**Est. Tests:** 40-50

---

## Milestone 2 — Scene Assembly

**Files:**
- `scene_assembler.py`

**Tests:**
- `test_scene_assembler.py`

**Est. Tests:** 15-20

---

## Milestone 3 — Track Allocation

**Files:**
- `track_allocator.py`

**Tests:**
- `test_track_allocator.py`

**Est. Tests:** 15-20

---

## Milestone 4 — Segment Factory

**Files:**
- `segment_factory.py`

**Tests:**
- `test_segment_factory.py`

**Est. Tests:** 30-40

---

## Milestone 5 — Timing Calculator

**Files:**
- `timing_calculator.py`

**Tests:**
- `test_timing_calculator.py`

**Est. Tests:** 20-25

---

## Milestone 6 — Transition Planner & Validation Adapter

**Files:**
- `transition_planner.py`
- `validation_adapter.py`

**Tests:**
- `test_transition_planner.py`
- `test_validation_adapter.py`

**Est. Tests:** 15-20

---

## Milestone 7 — Planning Validator & Generation Reporter

**Files:**
- `planning_validator.py`
- `generation_reporter.py`

**Tests:**
- `test_planning_validator.py`
- `test_generation_reporter.py`

**Est. Tests:** 25-30

---

## Milestone 8 — Timeline Builder & Generator

**Files:**
- `timeline_builder.py`
- `generator.py`
- `__init__.py`

**Tests:**
- `test_timeline_builder.py`
- `test_generator.py`

**Est. Tests:** 20-25

---

## Milestone 9 — Integration, Performance & Documentation

**Tests:**
- `test_determinism.py`
- `test_error_cases.py`
- `test_performance.py`

**Documentation:**
- MODULES.md §9 update
- DEPENDENCY_GRAPH.md update
- ARCHITECTURE.md §3 update
- CHANGELOG.md update
- Session Log update

**Est. Tests:** 20-25

---

# 16. Acceptance Criteria

Implementation is complete when:

- [ ] All specification requirements implemented
- [ ] All 9 milestones completed
- [ ] All 6 public methods implemented with full contracts
- [ ] All 14 PG rules tested with pass/fail cases
- [ ] All 4 post-generation assertions tested
- [ ] All 11 segment types supported
- [ ] All 16 transition types supported
- [ ] Determinism verified (100-run test)
- [ ] Performance targets met
- [ ] Memory targets met
- [ ] ≥90% line coverage
- [ ] ≥180 tests passing
- [ ] ruff lint clean
- [ ] mypy --strict clean
- [ ] Documentation updated
- [ ] Session Log updated
- [ ] Platform CTO approves the implementation

---

# 17. Risks

| Risk | Mitigation |
|------|------------|
| Deterministic ID generation conflicts with TE UUID4 | Use seeded UUID4 or hash-based IDs for generation; document strategy |
| Timing synchronization errors | Use TE RationalTime arithmetic exclusively; test with known-good fixtures |
| Large timeline performance | Complexity targets defined; performance tests validate scalability |
| TE validation mode changes | ValidationAdapter uses "structural" mode; configurable if needed |
| Transition type incompatibilities | Delegates validation to TE; supports all 16 AITL types |
| Asset reference validation latency | AM lookup is O(1) by ID; batch validation not required |

---

# 18. Deliverables

Implementation must produce:

- Timeline Generator module (14 source files)
- Timeline Generator test suite (16 test files, 180+ tests)
- Updated MODULES.md §9
- Updated DEPENDENCY_GRAPH.md
- Updated ARCHITECTURE.md §3
- Updated CHANGELOG.md
- Updated Session Log
- Implementation Summary

---

# 19. Definition of Done

A task is considered complete only if:

- All specification requirements are implemented.
- No undocumented behavior exists.
- No TODO placeholders remain.
- Production code passes Ruff.
- Production code passes mypy --strict.
- All tests pass (180+).
- Integration tests pass.
- Determinism tests pass (100-run).
- Performance tests pass.
- ≥90% line coverage achieved.
- Documentation is updated.
- Platform CTO approves the implementation.

Only after these conditions are met may TASK-013B be marked as complete.

---

# 20. Open Questions

| ID | Question | Resolution |
|----|----------|------------|
| OQ-001 | Batch generation support | Deferred to future enhancement |
| OQ-002 | preview() dry run mode | Deferred — advisory preview sufficient for MVP |
| OQ-003 | Event emission model | Generator emits generation-level events; TE emits object-level events |
| OQ-004 | AudioPlanner component | Deferred — SegmentFactory handles all segment types for simplicity |

---

**End of Implementation Plan**
