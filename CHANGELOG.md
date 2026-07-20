# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.16.0] — 2026-07-20

### Added — Renderer Frame Composition Engine (TASK-022 Milestone 3)

- **Frame Composition Engine** (`src/docshort/renderer/`) — 5 new source modules:
  - **Frame Models** (`src/docshort/renderer/frame_models.py`) — `LayerType` (5 types: BACKGROUND, IMAGE, TEXT, SUBTITLE, OVERLAY), `LayerOrder` (IntEnum: BACKGROUND=0, FOREGROUND=1000, OVERLAY=2000), `FrameLayer`, `TextLayout`, `SubtitleLayout`, `FrameComposition`, `RenderedFrame` — all frozen dataclasses with `__post_init__` validation, `to_dict()`/`from_dict()` serialization.
  - **Layer Engine** (`src/docshort/renderer/layer_engine.py`) — `composite_layers()` with PIL alpha compositing, `validate_layer_order()` (no duplicate z_index/layer_type pairs, BACKGROUND z_index < FOREGROUND), `apply_opacity()` (alpha multiplier with RGBA conversion), `sort_layers()` (deterministic by z_index + layer_type).
  - **Text Renderer** (`src/docshort/renderer/text_renderer.py`) — `draw_text()` with font loading (TTF/OTF), word-wrapping, left/center/right alignment, stroke/outline, opacity via RGBA conversion, `load_font()` (falls back to default Pillow font), `wrap_text()` (whitespace-boundary word-wrap), `measure_text()`.
  - **Subtitle Renderer** (`src/docshort/renderer/subtitle_renderer.py`) — `draw_subtitles()` with multiline support, centre alignment, bottom/top positioning, safe margins (margin_bottom, margin_sides), stroke/outline, opacity, `calculate_subtitle_position()`.
  - **Frame Composer** (`src/docshort/renderer/frame_composer.py`) — `FrameComposer` class (stateless orchestration), pipeline: validate layers → composite image layers → draw text → draw subtitles → `RenderedFrame`. `create_blank_frame()` convenience function, `compose_frame()` convenience function.

- **Updated Renderer Orchestration** (`src/docshort/renderer/renderer.py`) — `Renderer` now accepts optional `AssetLoader` and `FrameComposer`. When `FrameComposer` is provided, the pipeline becomes: validate → compose frames → return. Backward compatible: provider-only pipeline unchanged.
- **Updated `__init__.py`** — `__all__` sorted alphabetically, 36 exports including all M3 symbols.

- **Frame Composition Tests** (5 test files, 225 tests):
  - `test_frame_models.py` — 57 tests: enums, FrameLayer/TextLayout/SubtitleLayout/FrameComposition/RenderedFrame construction, validation, serialization round-trips, immutability, architecture boundaries
  - `test_layer_engine.py` — 56 tests: background creation, layer compositing (basic, ordering, opacity, types), validate_layer_order, apply_opacity, sort_layers, determinism, edge cases
  - `test_text_renderer.py` — 48 tests: draw_text (basic, alignment, wrapping, stroke, opacity), load_font, wrap_text, measure_text, internal helpers, determinism, error handling
  - `test_subtitle_renderer.py` — 39 tests: draw_subtitles (basic, multiline, positioning, alignment, margins, opacity, stroke), calculate_subtitle_position, error handling, determinism
  - `test_frame_composer.py` — 25 tests: compose_frame (basic, multi-element, repeated calls, state), convenience function, determinism, error handling, public API, architecture boundaries (AST-based forbidden import checks)

### Changed

- `__init__.py` — Added M3 exports, sorted `__all__` alphabetically
- `renderer.py` — Added `asset_loader` and `frame_composer` constructor params, composition pipeline path
- `CURRENT_STATE.md` — Updated to v0.16.0; Renderer Frame Composition Engine (TASK-022 M3) complete; stats updated (+5 source, +5 test files, +225 tests)
- `ROADMAP_STATUS.md` — Renderer Python Module updated to Milestones 1, 2, 3 complete
- `CHANGELOG.md` — This entry

## [0.15.0] — 2026-07-20

### Added — Renderer Asset Loader Subsystem (TASK-022 Milestone 2)

- **Asset Loader Subsystem** (`src/docshort/renderer/`) — 4 new source modules:
  - **Exception Hierarchy** (`src/docshort/renderer/asset_exceptions.py`) — `AssetLoadError(RendererError)` base with 4 subtypes: `AssetNotFoundError`, `AssetValidationError`, `UnsupportedAssetError`, `CorruptAssetError`. All with optional `stage`/`path` attributes.
  - **Asset Models** (`src/docshort/renderer/asset_models.py`) — `AssetKind`/`AssetStatus` str enums, `AssetMetadata`, `ImageAsset`, `VideoAsset`, `AudioAsset`, `FontAsset`, `LoadedAsset` frozen dataclasses. All with `__post_init__` validation, `to_dict`/`from_dict` serialization. `LoadedAsset.from_specific()` creates from specific asset types.
  - **Asset Validator** (`src/docshort/renderer/asset_validator.py`) — `validate_asset()` with first-failure semantics: file existence → extension check → non-empty check. `SUPPORTED_EXTENSIONS` dict maps 12 extensions to `AssetKind`.
  - **Asset Loader** (`src/docshort/renderer/asset_loader.py`) — `AssetLoader` class with `load()` (generic dispatch by extension) + `load_image()` (Pillow), `load_video()` (OpenCV with graceful fallback), `load_audio()` (wave for WAV, header parsing for MP3/OGG), `load_font()` (binary name table parsing). Helper functions for codec extraction, file size, stem parsing. Convenience `load_asset()` function.

- **Asset Loader Tests** (4 test files, 239 tests):
  - `test_asset_exceptions.py` — 34 tests: hierarchy, catchability, stage/path attributes, architecture boundaries
  - `test_asset_models.py` — 86 tests: enums, all 6 dataclass types (construction, validation, immutability, serialization, from_specific), architecture boundaries
  - `test_asset_validator.py` — 38 tests: extension mapping, supported check, file existence, extension validation, non-empty check, full validation, edge cases, architecture boundaries
  - `test_asset_loader.py` — 81 tests: constructor, generic dispatch, image/video/audio/font loading, error handling, metadata correctness, immutability, serialization, determinism, repeated calls, public API, architecture separation, forbidden imports, helpers, edge cases

### Changed

- `__init__.py` — Updated with Asset Loader exports, `__all__` extended to 29 names
- `CURRENT_STATE.md` — Updated to v0.15.0; Renderer Asset Loader (TASK-022 M2) complete; stats updated (+4 source, +4 test files, +239 tests)
- `ROADMAP_STATUS.md` — Renderer Python Module updated to Milestone 2 complete
- `CHANGELOG.md` — This entry

## [0.14.0] — 2026-07-20

### Added — Renderer Python Module (TASK-022 Milestone 1)

- **Renderer Package** (`src/docshort/renderer/`) — Minimal Python control interface for the Rust rendering engine. Mirrors Narration module structure exactly (exceptions, models, provider, validator, orchestration).
  - **Exception Hierarchy** (`src/docshort/renderer/exceptions.py`) — `RendererError` base with three subtypes: `RendererValidationError` (with `stage`, `path`), `RendererProviderError` (with `stage`, `path`), `RendererInternalError` (with `stage`, `path`). All accept optional `stage` and `path` attributes for error context.
  - **Immutable Models** (`src/docshort/renderer/models.py`) — `RendererRequest` (frozen, `input_path`, `output_path`, `options`, `to_dict`/`from_dict`), `RendererProgress` (frozen, `stage`, `current`, `total`, `to_dict`/`from_dict`), `RendererResult` (frozen, `success`, `output_path`, `duration_seconds`, `total_frames`, `metadata`, `to_dict`/`from_dict`). All with `__post_init__` validation and `FrozenInstanceError` on mutation attempts.
  - **RendererProvider Protocol** (`src/docshort/renderer/provider.py`) — `@runtime_checkable` protocol with single method `render(request, progress_callback=None) -> RendererResult`. Supports structural subtyping via `isinstance()`.
  - **Validator** (`src/docshort/renderer/validator.py`) — `validate_renderer_request()` validates `input_path` (non-empty), `output_path` (non-empty), `options` (None or dict). First-failure semantics — raises `RendererValidationError` with `stage="validation"` and `path` set to the failing field name.
  - **Renderer** (`src/docshort/renderer/renderer.py`) — Orchestration class implementing the pipeline: `validate_renderer_request()` → `provider.render()`. Constructor validates provider via protocol check. `render()` delegates to validator then provider, wraps unexpected exceptions in `RendererInternalError` with `__cause__` preserved, builds result metadata from request. Satisfies `RendererProvider` protocol.

- **Renderer Tests** (5 test files, 207 tests):
  - `test_renderer_exceptions.py` — 15 tests: exception hierarchy, attributes, architecture boundaries
  - `test_renderer_models.py` — 44 tests: construction, validation, immutability, serialization round-trips, architecture boundaries
  - `test_renderer_provider.py` — 11 tests: protocol definition, method signature, `isinstance` checking, architecture boundaries
  - `test_renderer_validator.py` — 17 tests: field validation, first-failure semantics, exception attributes, architecture boundaries
  - `test_renderer.py` — 120 tests: constructor, protocol compliance, validator/provider delegation, pipeline success, metadata, repeated calls, determinism, object identity, exception chaining, timing, serialization, architecture separation, forbidden imports, code quality, edge cases

### Changed

- `CURRENT_STATE.md` — Updated to v0.14.0; Renderer Python module (TASK-022 M1) complete; stats updated (120 source files, 5,742 tests)
- `ROADMAP_STATUS.md` — Renderer Python module added with Milestone 1 complete
- `CHANGELOG.md` — This entry

## [0.13.0] — 2026-07-20

### Added — Narration Generator Orchestration (TASK-021 Milestone 4)

- **NarrationGenerator** (`src/docshort/narration/narration_generator.py`) — Public orchestration API coordinating `validate_narration_request()`, `NarrationBuilder.build()`, and `NarrationProvider.generate()` into a single deterministic pipeline.
  - **Pipeline Flow**: `NarrationRequest` → `validate_narration_request()` → `NarrationBuilder.build()` → `NarrationProvider.generate()` → `NarrationGenerationResult`
  - **Provider Validation**: Constructor validates provider is non-None and satisfies `NarrationProvider` protocol via `isinstance()` check (Structural subtyping, `@runtime_checkable`)
  - **Exception Handling**: `NarrationValidationError` and `NarrationProviderError` propagate unchanged; all other exceptions wrapped in `NarrationInternalError` with `__cause__` preserved
  - **Timing**: `time.perf_counter()` for wall-clock measurement; stored in `NarrationGenerationResult.generation_time` as seconds
  - **Metadata**: Built from request fields (`language`, `voice`, `speed`, `pitch`, `volume`, `sample_rate`) deep-copied from `request.metadata`; never mutates input
  - **Architecture**: No TTS library imports, no Kokoro/Provider internals, no Renderer/Workflow/Timeline/AIDirector/Cache knowledge, no file I/O, no async, no threading

- **M4 Tests** (`src/tests/test_narration_generator.py`) — 144 tests across 34 test classes:
  - `TestConstructor` (15 tests) — Valid/invalid providers, custom names, no extra state, validation errors
  - `TestProtocolCompliance` (3 tests) — Structural subtyping via `NarrationProvider` protocol
  - `TestValidatorDelegation` (3 tests) — Delegation to `validate_narration_request()`, propagation & pipeline stop
  - `TestBuilderDelegation` (3 tests) — Delegation to `NarrationBuilder.build()`, error propagation & pipeline stop
  - `TestProviderDelegation` (3 tests) — Provider call, error propagation, exact request identity
  - `TestSuccessfulPipeline` (6 tests) — Full pipeline, asset, provider/model names, timing, pipeline order
  - `TestMetadataPreservation` (3 tests) — Request fields, metadata preservation, base key presence
  - `TestDeepCopyVerification` (3 tests) — Deep-copy isolation, no mutation, independent calls
  - `TestRepeatedCalls` (3 tests) — Repeated execution, provider call count
  - `TestDeterminism` (2 tests) — Identical requests, metadata determinism
  - `TestObjectIdentity` (2 tests) — New result per call, asset identity
  - `TestExceptionChaining` (8 tests) — Wrapping, cause preservation, non-double-wrapping
  - `TestTimingAccuracy` (4 tests) — Non-negative, perf_counter, float type, real delay
  - `TestSerialization` (2 tests) — to_dict round-trip, expected keys
  - `TestPublicAPI` (3 tests) — Method existence, public attribute names
  - `TestArchitectureSeparation` (9 tests) — Forbidden TTS/network/file/JSON/cache/renderer/workflow/timeline/director imports
  - `TestForbiddenImports` (1 test) — No specific provider implementations
  - `TestNoGlobals`, `TestNoMutation`, `TestNoTodoFixmeHack` (7 tests) — Code quality
  - `TestValidateProviderHelper` (8 tests) — Validation helper edge cases
  - `TestBuildResultMetadata` (12 tests) — Metadata builder field inclusion
  - `TestEdgeCases` (4 tests) — Empty/nested/large/special metadata
  - `TestProviderMockBehavior` (3 tests) — Call counts, no-call on error
  - `TestModuleDocstring` (3 tests) — Documentation standards
  - `TestConstructorEdgeCases` (7 tests) — Edge cases for constructor params
  - `TestAdditionalPipelineBehavior` (4 tests) — Asset segment/duration/language/voice preservation
  - `TestMetadataMergeEdgeCases` (5 tests) — Key overwrite, None/list/bool values
  - `TestProviderErrorDetails` (3 tests) — Stage/path/None in errors
  - `TestTimingPrecision` (2 tests) — Full pipeline timing, seconds not ms
  - `TestNarrationGeneratorAsProvider` (2 tests) — Protocol satisfaction
  - `TestMetadataSpecialValues` (4 tests) — Float/tuple/set/mixed type metadata
  - `TestProviderResultMetadataIsolation` (1 test) — Generator metadata replaces provider metadata
  - `TestErrorEdgeCases` (6 tests) — TypeError/IndexError/AttributeError/ZeroDivisionError/OSError wrapping

## [0.12.0] — 2026-07-18

### Added — AI Director Orchestration Pipeline (TASK-018 Milestone 2)

- **Full Pipeline Implementation** (`src/docshort/ai_director/director.py`) — Complete AIDirector orchestration pipeline wiring ScriptGenerator, ScenePlanner, and TimelineGenerator into a deterministic end-to-end pipeline.
  - **Pipeline Flow**: DirectorRequest → validate_director_request() → ScriptGenerator.generate() → ScenePlanner.plan() → TimelineGenerator.generate() → DirectorResult
  - **Data Transformation**: Director bridges public model types between stages: DirectorRequest → ScriptGenerationRequest, ScriptGenerationResult → ScenePlanRequest, StoryPlanningResult (planner) → StoryPlan (timeline), DirectorRequest → ProjectPlan (defaults)
  - **Progress Reporting**: Deterministic progress at milestones 0→20→50→80→100% (7 updates: stage start/end pairs + COMPLETE)
  - **Cancellation**: Cooperative cancellation checked before each stage; cancelled=True returns CANCELLED result with zero stages
  - **Exception Handling**: Validation errors propagate unchanged; downstream errors wrapped as AIDirectorExecutionError with __cause__ preserved
  - **Timing**: time.perf_counter() for total and per-stage timing; stored in DirectorResult.total_time_ms and ExecutionSummary.duration_ms
  - **Metadata**: Deep-copied at all pipeline boundaries to prevent mutation; None metadata stays None
  - **Architecture**: Only public model imports from downstream modules; no business logic, no provider imports, no file I/O, no async, no threading

- **M2 Tests** (`src/tests/test_ai_director.py`) — 53 new tests across 7 new test classes (328 total AI Director tests):
  - `TestDeterminism` (6 tests) — 100x identical runs, same generation_id format, same stage summaries, same progress updates, same serialization, same downstream calls
  - `TestMetadataDeepCopy` (6 tests) — Metadata not mutated, script/scene/project receive copies, None stays None, nested deep-copied
  - `TestCooperativeCancellation` (6 tests) — No calls when cancelled, zero stages, None downstream, frozen result, request identity preserved
  - `TestObjectIdentityProtection` (6 tests) — Request identity, downstream identity, tuple immutability, multiple directors independent, frozen result
  - `TestExceptionPropagation` (12 tests) — Exact type preservation, __cause__ chaining, stage in exception, failure stops downstream
  - `TestTiming` (5 tests) — Non-negative time, total includes stages, perf_counter usage, cancelled timing
  - `TestArchitectureCompliance` (7 tests) — No business logic, no global state, public APIs only, no file I/O, no JSON ops, constructor doesn't start pipeline

- **Bug Fixes**:
  - `_copy_metadata()` now uses `copy.deepcopy()` instead of `dict()` to prevent nested dict mutation through shared references
  - Progress values corrected from 0→33→66→100 to spec-required 0→20→50→80→100

### Changed

- `CURRENT_STATE.md` — Updated to v0.12.0; AI Director Milestone 2 complete; stats updated (4,973 tests)
- `ROADMAP_STATUS.md` — AI Director updated to Milestone 2
- `CHANGELOG.md` — This entry

---

## [0.11.0] — 2026-07-17

### Added — Workflow Engine Production Readiness (TASK-017 Milestone 4)

- **Production Verification Tests** (`src/tests/test_workflow/test_workflow_production.py`) — 124 tests across 12 test classes verifying production-readiness of the Workflow Engine. No new features or API changes — comprehensive verification only.
  - **End-to-End Integration** (10 tests): Full execute() pipeline, request preservation, unique workflow IDs, timing, metadata handling, director invocation count.
  - **Checkpoint-Resume Integration** (10 tests): Full execute→checkpoint→resume cycle, request data preservation in checkpoints, resume from each stage, terminal checkpoint recovery, request reconstruction from checkpoint data.
  - **Cancellation Integration** (6 tests): Cancellation before execute, after validation, between director and finalizing, during resume, summary preservation, director_result preservation.
  - **Progress Reporting Integration** (8 tests): Full progress sequence, monotonic percentages, start at 0/100, WorkflowProgress type verification, resume progress from checkpoint.
  - **Exception Propagation** (13 tests): Director exceptions wrapped as WorkflowExecutionError with __cause__ preserved, validation errors propagated unchanged with stage/path, checkpoint resume validation errors, exception hierarchy catchability.
  - **Performance Benchmarks** (7 tests): execute <100ms, 100 requests <5s, resume <100ms, checkpoint creation <10ms, large metadata handling, 1000-execution memory leak check, checkpoint serialization <10ms.
  - **Deterministic Behavior** (6 tests): Identical structure from identical inputs, deterministic validation rejection, deterministic _next_stage/_is_terminal/_stage_progress_percent.
  - **Serialization Roundtrip** (12 tests): WorkflowRequest/StageSummary/Checkpoint/Summary/Result to_dict/from_dict and JSON encode/decode, sorted key determinism, None director_result, checkpoint data payload.
  - **Object Immutability** (8 tests): All frozen dataclasses reject mutation, metadata shared reference (not deep-copied in __post_init__), deep-copied in to_dict().
  - **Architecture Compliance** (8 tests): No forbidden imports, no domain imports in models, AI Director models-only import, no async, no print() in executable code, no bare except, no file I/O, no random.
  - **API Stability** (14 tests): __all__ exports match imports (AST parsing for both Assign and AnnAssign), all public methods/properties exist, WorkflowStage/WorkflowStatus member completeness, to_dict support, exception/model importability.
  - **Regression Guards** (22 tests): Edge cases for empty metadata, default request fields, checkpoint progress bounds, None director rejection, whitespace-only field validation, negative/zero duration, language code validation, multiple engine instances, empty stages, checkpoint without data.

### Added — Workflow Engine Checkpoints, Resume & Recovery (TASK-017 Milestone 3)

- **Checkpoint Creation** (`src/docshort/workflow/engine.py`) — `create_checkpoint()` builds a `WorkflowCheckpoint` from a `WorkflowResult`, embedding the original `WorkflowRequest` in `checkpoint.data["request"]` for faithful resume. Propagates `error_message` and `error_type` from failed stage summaries to checkpoint fields.
- **Resume Orchestration** (`src/docshort/workflow/engine.py`) — `resume(checkpoint)` continues from the next incomplete stage without re-running completed stages. Uses `_next_stage()` pure function with `_STAGE_ORDER` for stage sequencing. `_rebuild_request_from_checkpoint()` faithfully reconstructs `WorkflowRequest` from checkpoint data or falls back to minimal defaults.
- **Recovery Results** (`src/docshort/workflow/engine.py`) — `_build_recovery_result()` constructs `WorkflowResult` from terminal checkpoints (COMPLETED/FAILED/CANCELLED). Resume progress starts from checkpoint value, never restarts.
- **Pure Functions** (`src/docshort/workflow/engine.py`) — `_next_stage()` (deterministic stage progression), `_is_terminal()` (terminal status check), `_STAGE_ORDER` (single source of truth for stage ordering).
- **Checkpoint Model Enhancement** (`src/docshort/workflow/models.py`) — `WorkflowCheckpoint` gained `status`, `progress_percent`, `stage_summaries`, `director_result`, `error_message`, `error_type` fields. `__post_init__` validates `progress_percent` in [0.0, 100.0]. Full `to_dict()`/`from_dict()` serialization with stage_summaries roundtrip.
- **M3 Tests** — 16 new test classes (Sections 38-53): TestM3CheckpointCreation, TestM3ResumeAfterValidation, TestM3ResumeAfterAIDirector, TestM3CompletedWorkflowResume, TestM3FailedWorkflowResume, TestM3CancelledWorkflowResume, TestM3DeterministicCheckpoints, TestM3ImmutableCheckpoints, TestM3RepeatedResume, TestM3ObjectIdentity, TestM3ExceptionChaining, TestM3ArchitectureAudit, TestM3ForbiddenImports, TestM3PublicAPI, TestM3ProgressAfterResume, TestM3CheckpointDataPayload.

### Changed

- `CURRENT_STATE.md` — Updated to v0.10.0; Workflow Engine Milestone 3 complete; stats updated (114 source files, 4,589 tests)
- `ROADMAP_STATUS.md` — Updated Workflow Engine status to complete with M3
- `CHANGELOG.md` — This entry

---

## [0.9.0] — 2026-07-17

### Added — Workflow Engine Public API & Architecture (TASK-017 Milestone 1)

- **Workflow Package** (`src/docshort/workflow/`) — Highest orchestration layer for the DocShort platform. Milestone 1 provides the public architecture skeleton with no implementation logic.
- **Exception Hierarchy** (`src/docshort/workflow/exceptions.py`) — `WorkflowError` base with three subtypes: `WorkflowValidationError` (with `path`), `WorkflowExecutionError` (with `path`, preserves `__cause__`), `WorkflowInternalError` (no `path`). Clean, documented hierarchy.
- **Immutable Models** (`src/docshort/workflow/models.py`) — `WorkflowRequest` (frozen dataclass, `to_dict`/`from_dict`), `WorkflowResult` (frozen, auto-generated `workflow_id`, `stages_completed` tuple, `stage_summaries` tuple), `WorkflowStageSummary` (frozen), `WorkflowProgress` (frozen), `WorkflowCheckpoint` (frozen, auto-generated `checkpoint_id`), `WorkflowSummary` (frozen), `WorkflowStage` enum (2 members), `WorkflowStatus` enum (5 members). All models support deterministic serialization roundtrip.
- **WorkflowEngine Class** (`src/docshort/workflow/engine.py`) — Constructor requires 1 mandatory dep (`ai_director`) and 2 optional (`asset_manager=None`, `cache=None`). Validates non-None required deps at construction time. `execute()` validates request, checks cancellation, runs AI Director stage, emits progress callbacks, wraps downstream errors as `WorkflowExecutionError` with `__cause__` preserved, returns `WorkflowResult`.
- **validate_workflow_request()** (`src/docshort/workflow/engine.py`) — Workflow-level validation: non-empty `project_id`, `prompt`, `style`, `audience`, `tone`; valid ISO 639-1 `language`; positive `target_duration_seconds`. Whitespace-only strings pass `__post_init__` but fail validation here.
- **Workflow Tests** (`src/tests/test_workflow/test_workflow.py`) — 254 tests across 24 test classes covering: module structure, exception hierarchy, enums, WorkflowRequest (construction, validation, immutability, serialization), WorkflowStageSummary, WorkflowProgress, WorkflowCheckpoint, WorkflowSummary, WorkflowResult (construction, immutability, serialization), WorkflowEngine constructor, dependency validation, validate_workflow_request, architecture boundaries, module exports, deterministic serialization, object identity, docstrings, pipeline execution, error handling, cancellation, progress reporting, deterministic output, public API, architecture boundaries M2, no technical debt.

### Added — Workflow Engine Orchestration Pipeline (TASK-017 Milestone 2)

- **State Transitions** (`src/docshort/workflow/models.py`) — `WorkflowStatus` expanded: CREATED → VALIDATING → RUNNING → COMPLETED/FAILED/CANCELLED. `WorkflowStage` expanded: VALIDATION → AI_DIRECTOR → FINALIZING → COMPLETE. `WorkflowSummary` model added to `WorkflowResult` for summary snapshot in result.
- **Orchestration Pipeline** (`src/docshort/workflow/engine.py`) — Full 3-stage pipeline: validation → AI Director → finalizing → complete marker. `_execute_validation()` calls `validate_workflow_request()`. `_execute_ai_director()` converts `WorkflowRequest` → `DirectorRequest`, calls `ai_director.generate()`. `_execute_finalizing()` is a no-op placeholder for M3+ aggregation.
- **Progress Reporting** — Deterministic progress: VALIDATION start=0%, end=25%; AI_DIRECTOR start=25%, end=75%; FINALIZING start=75%, end=100%; COMPLETE marker. `_stage_progress_percent()` implements the mapping.
- **Cancellation Propagation** — Cooperative cancellation checked after validation and after AI Director stages. Never interrupts downstream modules. `_build_cancelled_result()` and `_build_failed_result()` construct typed results.
- **Result Aggregation** — `WorkflowResult` now includes `summary: WorkflowSummary` field with workflow_id, status, current_stage, progress_percent, started_at_ms, elapsed_ms. `from_dict` properly deserializes `WorkflowSummary` enums.
- **Error Handling** — All downstream errors wrapped as `WorkflowExecutionError` with `__cause__` preserved. Stage failures produce `FAILED` status with descriptive messages.
- **M2 Tests** — 362 tests across 37 test classes. New M2 classes: TestStateTransitions, TestValidationStage, TestFinalizingStage, TestWorkflowSummaryInResult, TestM2ProgressPercentages, TestM2Cancellation, TestM2WorkflowStage, TestM2WorkflowStatus, TestM2ResultAggregation, TestM2DeterministicExecution, TestM2ErrorHandling, TestM2ArchitectureAudit, TestM2PublicAPI. Architecture audit: all 18 criteria PASS.

### Changed

- `CURRENT_STATE.md` — Updated to v0.9.0; Workflow Engine Milestone 2 complete; stats updated (114 source files, 4,589 tests)
- `ROADMAP_STATUS.md` — Updated Workflow Engine, AI Director, Scene Planner, Cache System statuses
- `CHANGELOG.md` — This entry

---

## [0.8.0] — 2026-07-17

### Added — AI Director Public API & Architecture (TASK-018 Milestone 1)

- **AI Director Package** (`src/docshort/ai_director/`) — Orchestration layer for the generation pipeline. Milestone 1 provides the public architecture skeleton with no implementation logic.
- **Exception Hierarchy** (`src/docshort/ai_director/exceptions.py`) — `AIDirectorError` base with three subtypes: `AIDirectorValidationError` (with `path`), `AIDirectorExecutionError` (with `path`, preserves `__cause__`), `AIDirectorInternalError` (no `path`). Clean, documented hierarchy.
- **Immutable Models** (`src/docshort/ai_director/models.py`) — `DirectorRequest` (frozen dataclass, `to_dict`/`from_dict`), `DirectorResult` (frozen, auto-generated `generation_id`, `stages_completed` tuple, `stage_summaries` tuple), `ExecutionSummary` (frozen), `ProgressUpdate` (frozen), `DirectorStage` enum (4 members), `DirectorStatus` enum (5 members). All models support deterministic serialization roundtrip.
- **AIDirector Class** (`src/docshort/ai_director/director.py`) — Constructor requires 3 mandatory deps (`script_generator`, `scene_planner`, `timeline_generator`) and 2 optional (`asset_manager=None`, `cache=None`). Validates non-None required deps at construction time. `generate()` validates request then raises `NotImplementedError` (skeleton). Properties expose all dependency references.
- **validate_director_request()** (`src/docshort/ai_director/director.py`) — Director-level validation: non-empty `project_id`, `prompt`, `style`, `audience`, `tone`; valid ISO 639-1 `language`; positive `duration`. Whitespace-only strings pass `__post_init__` but fail validation here.
- **AI Director Tests** (`src/tests/test_ai_director.py`) — 151 tests across 15 test classes covering: module structure, exception hierarchy, enums, DirectorRequest (construction, validation, immutability, serialization), ExecutionSummary, ProgressUpdate, DirectorResult, AIDirector constructor, `generate()` skeleton, `validate_director_request`, architecture boundaries (no domain imports, no provider/cache/rendering/prompt logic), module exports, deterministic serialization, object identity, docstrings.

### Changed

- `CURRENT_STATE.md` — Updated to v0.8.0; AI Director Milestone 1 complete; stats updated (110 source files, 4,227 tests)
- `CHANGELOG.md` — This entry

---

## [0.7.0] — 2026-07-17

### Added — Cache System Foundation (TASK-014 Milestone 1)

- **Cache Class** (`src/docshort/cache/manager.py`) — Main public API with get/put/contains/remove/clear/stats. Thread-safe, supports TTL, LRU eviction, namespace prefixing, and custom CacheStore backends.
- **MemoryStore** (`src/docshort/cache/memory_store.py`) — In-memory LRU cache using OrderedDict with O(1) access and eviction. Thread-safe via threading.Lock.
- **CacheStore Protocol** (`src/docshort/cache/store.py`) — Runtime-checkable protocol enabling future disk/Redis/cloud backends without changing the Cache API.
- **Cache Key Generation** (`src/docshort/cache/key.py`) — Deterministic SHA-256 key computation with optional namespace prefixing.
- **CacheEntry Model** (`src/docshort/cache/models.py`) — Frozen dataclass wrapping cached values with metadata (TTL, timestamps, size). Supports to_dict/from_dict serialization.
- **CacheStats Model** (`src/docshort/cache/models.py`) — Frozen dataclass tracking hits, misses, insertions, evictions, current_size, max_size. Supports to_dict/from_dict serialization.
- **Cache Exceptions** (`src/docshort/cache/exceptions.py`) — CacheError hierarchy: CacheError → CacheKeyError, CacheStoreError.
- **Cache Tests** (`src/tests/test_cache.py`) — 140 tests covering: module structure (9), public API (11), exception hierarchy (10), key generation (12), CacheEntry model (12), CacheStats model (5), MemoryStore operations (13), MemoryStore thread safety (3), Cache basic operations (11), Cache statistics (8), Cache TTL (7), Cache namespaces (5), Cache value types (8), Cache LRU eviction (3), Cache determinism (2), Cache custom store (1), Cache error handling (3), architecture boundaries (7), estimate_size (4), integration (4).

### Added — Cache Generator Integration (TASK-014 Milestone 2)

- **ScriptGenerator Cache Integration** (`src/docshort/script_generator/script_generator.py`) — Optional `Cache` parameter in constructor; deterministic cache key from `ScriptGenerationRequest.to_dict()`; cache check before pipeline; cache store on success only; deep-copy on cache hit. Namespace: `"script_generator"`.
- **ScenePlanner Cache Integration** (`src/docshort/planner/scene_planner.py`) — Optional `Cache` parameter in constructor; deterministic cache key from `ScenePlanRequest.to_dict()`; same cache-hit/store pattern. Namespace: `"scene_planner"`.
- **TimelineGenerator Cache Integration** (`src/docshort/timeline_generator/generator.py`) — Optional `Cache` parameter in constructor; deterministic cache key from `dataclasses.asdict()` on `ProjectPlan` and `StoryPlan`; same cache-hit/store pattern. Namespace: `"timeline_generator"`.
- **Cache + Generator Integration Tests** (`src/tests/test_cache_generator_integration.py`) — 127 tests across 40 test classes covering: basic cache hit/miss, repeated generation (provider called once), cache expiration, cache invalidation, statistics tracking, deterministic cache keys, immutable cached objects (deep copy), object identity, provider not called on cache hit, no caching on validation/provider/internal error, no duplicated cache logic, architecture boundaries (Cache module isolation, generator imports).

### Changed

- `CURRENT_STATE.md` — Updated to v0.7.0; Cache System Milestone 2 complete; stats updated (108 source files, 4,076 tests)
- `CHANGELOG.md` — This entry

---

## [0.6.0] — 2026-07-17

### Added — Scene Planner Orchestration Integration (TASK-020 Milestone 4)

- **ScenePlanner Orchestration** (`src/docshort/planner/scene_planner.py`) — Full end-to-end pipeline: validate → prompt builder → LLM provider → response parser → validate → StoryPlanningResult. Stateless orchestrator with dependency injection via LLMProvider protocol.
- **StoryPlanningResult** (`src/docshort/planner/models.py`) — Frozen dataclass wrapping StoryPlan with metadata (provider, model, generation_time_ms, request, raw_response); full to_dict/from_dict serialization roundtrip.
- **Orchestration Tests** (`src/tests/test_scene_planner.py`) — 169 tests covering: module structure (6), public API (12), LLMProvider protocol (6), legacy ScenePlanningProvider (5), exception hierarchy (14), forbidden imports (2), no markers (3), architecture separation (8), model conformance (5), constructor (6), protocol compliance (4), validator delegation (5), prompt builder delegation (4), provider delegation (2), response parser delegation (3), story validator delegation (2), successful pipeline (12), validation failure (5), provider failure (5), metadata preservation (3), immutable inputs (2), deterministic behavior (2), repeated calls (3), object identity (3), exception chaining (3), serialization (7), orchestration public API (12), architecture separation orchestration (22), pipeline integration (7), StoryPlanningResult (5)

### Added — LLM Provider Implementations (TASK-020 Milestone 3B)

- **LLMProvider Protocol** (`src/docshort/planner/llm_provider.py`) — Single-method protocol: `generate(prompt: str) -> str`
- **OllamaProvider** (`src/docshort/planner/providers/ollama_provider.py`) — httpx POST to `/api/generate`, stream=false, ScenePlannerProviderError translation
- **OpenAIProvider** (`src/docshort/planner/providers/openai_provider.py`) — openai.OpenAI() client, chat completions, ScenePlannerProviderError translation
- **GeminiProvider** (`src/docshort/planner/providers/gemini_provider.py`) — genai.Client(api_key=...), generate_content(), ScenePlannerProviderError translation
- **Provider Base** (`src/docshort/planner/providers/base.py`) — validate_prompt(), translate_provider_error(), provider name constants
- **Provider Tests** — 263 tests: Ollama (76), OpenAI (94), Gemini (93)

### Added — Scene Planner Prompt Builder & Response Parser (TASK-020 Milestone 3A)

- **ScenePromptBuilder** (`src/docshort/planner/prompt_builder.py`) — Deterministic prompt construction from ScenePlanRequest; 10-section prompt structure; zero randomness
- **SceneResponseParser** (`src/docshort/planner/response_parser.py`) — Deterministic JSON parsing with field normalization, type coercion, defaults, and error recovery
- **Parser & Builder Tests** — 177 tests: prompt builder (76), response parser (101)

### Changed

- `src/docshort/planner/prompt_builder.py` — Eliminated duplicated constant definitions; imports canonical constants from models.py
- `src/docshort/planner/exceptions.py` — Added `ScenePlannerProviderError` (with path/stage attributes)
- `src/docshort/planner/__init__.py` — Updated with StoryPlanningResult, LLMProvider, and provider exports
- `CURRENT_STATE.md` — Updated to v0.6.0; Scene Planner marked complete; stats updated (101 source files, 3,810 tests)
- `CHANGELOG.md` — This entry

---

## [0.5.0] — 2026-07-16

### Added — Timeline Generator Production Readiness (TASK-013B Milestone 12C)

- **End-to-End Integration Tests** (`src/tests/test_integration_pipeline.py`) — 48 tests covering full pipeline: minimal project, single/multi-scene, narration, subtitles, captions, transitions, multiple EFFECT tracks, unicode, empty optional fields, large project (100 scenes), serialization roundtrip, serialization stability, public API stability, determinism, architecture compliance
- **Error Propagation Tests** (`src/tests/test_error_cases.py`) — 47 tests covering exception hierarchy, `__init__` errors, `generate()` errors, `validate_plan()` never-raises guarantee, `TimelineBuilder` errors, `ValidationAdapter` errors, exception chaining, planning validator rules, `GenerationReporter` errors
- **Performance Benchmarks** (`src/tests/test_performance.py`) — 10 tests covering 10/50/100/500 scenes, complex scenes, multiple shots, linear scaling validation, memory usage boundedness, no-randomness verification

### Added — Multi-Effect Track Support (TASK-013B Milestone 12B)

- **Multi-Effect Track Tests** (`src/tests/test_multi_effect_verification.py`) — 66 tests verifying multiple `EFFECT` track types (drop-shadow, glow, color-grade, blur, chroma-key), round-robin distribution, overlap prevention, performance characteristics, edge cases
- **Track Allocation** (`src/docshort/timeline_generator/track_allocator.py`) — Modified to handle multiple `EFFECT` track types with round-robin distribution across `drop-shadow`, `glow`, `color-grade`, `blur`, `chroma-key`
- **Segment Factory** (`src/docshort/timeline_generator/segment_factory.py`) — Modified to assign effect segments to correct tracks using round-robin

### Changed

- `CURRENT_STATE.md` — Updated to v0.5.0; Timeline Generator marked production-ready; stats updated (105 source files, 2,244+ tests)
- `ROADMAP_STATUS.md` — Timeline Generator marked complete; Sprint 3 marked complete; Phase 2 updated
- `CHANGELOG.md` — This entry

### Added — Timeline Generator Specification (TASK-013)

- **Timeline Generator Specification** (`TASK-013_TIMELINE_GENERATOR.md`) — 37-section specification, v2.0, approved by CTO Architecture Review
- **Architecture Discovery** (`TASK-013_ARCHITECTURE_DISCOVERY.md`) — Initial architecture analysis and placement decisions

### Changed

- `TASK_QUEUE.md` — Updated TASK-013 from "AITL Validator" to "Timeline Generator"; added TASK-013B; removed TASK-022 (merged into TASK-013)
- `CURRENT_STATE.md` — Updated to v0.4.0; Sprint 3 status; TASK-012 and TASK-013 marked complete
- `CHANGELOG.md` — This entry

---

## [0.3.0] — 2026-07-13

### Added — Asset Manager Implementation (TASK-011B)

- **Asset Types & Models** (`src/docshort/assets/types.py`) — `AssetType`, `AssetStatus`, `OwnerType` enums; MIME/extension mappings; `ResolverProtocol`; state transition table
- **Asset Dataclass** (`src/docshort/assets/models.py`) — Immutable + mutable field separation; `to_dict()`/`from_dict()` serialization; 12-field constructor
- **Asset Exceptions** (`src/docshort/assets/exceptions.py`) — 12 exception classes: `AssetError` → `ProjectError`; covers validation, security, duplicate, state, not-found, checksum, type, size, URI, import, export, registry errors
- **Checksum Verification** (`src/docshort/assets/checksum.py`) — SHA-256 computation, verification, content hashing
- **Asset Validation** (`src/docshort/assets/validator.py`) — URI validation (6 schemes), MIME type validation, filename security, path traversal prevention
- **URI Resolution** (`src/docshort/assets/resolver.py`) — `ResolverRegistry` with typed resolvers; `LocalResolver` (path safety), `RemoteResolver` (HTTPS-only)
- **Asset Discovery** (`src/docshort/assets/discovery.py`) — Unregistered file discovery, classification, asset info preparation
- **Asset Registry** (`src/docshort/assets/registry.py`) — `asset_index.json` CRUD with atomic save, write-through persistence, deduplication
- **Asset Manager** (`src/docshort/assets/manager.py`) — Full lifecycle API: import, export, list, find, validate, remove, discover; state machine enforcement; close hook; ~1030 lines
- **Asset Tests** (`src/tests/test_assets.py`) — 146 unit tests covering all 10 modules: types, models, exceptions, checksum, validator, resolver, discovery, registry, manager, end-to-end

### Added — Asset Manager Integration (TASK-011C)

- **CLI Asset Commands** (`src/docshort/cli/commands/asset.py`) — 7 commands: `import`, `list`, `info`, `validate`, `export`, `remove`, `discover`; JSON + human-readable output; `_get_asset_manager()` helper
- **CLI Wiring** (`src/docshort/cli/app.py`) — Asset subparser with 7 subcommands; `_dispatch_asset()` function; updated docstring and imports
- **Integration Tests** (`src/tests/test_asset_integration.py`) — 38 tests across 8 classes: full lifecycle, ProjectManager integration, ConfigManager integration, CLI integration, error handling, state machine, checksum verification, serialization

### Added — Configuration Extensions (TASK-011A)

- **AssetConfig Extensions** (`src/docshort/config/models.py`) — 4 new fields: `supported_mime_types`, `dedup_mode`, `max_file_size_mb`, `strict_mime_check`; validator for `dedup_mode` enum
- **Source URI Schemes** (`src/docshort/project/models.py`) — Extended `source_uri` allowed schemes to include all AITL URI types

### Changed

- `CURRENT_STATE.md` — Updated to reflect Sprint 2 completion (v0.3.0)
- `ROADMAP_STATUS.md` — Updated all phase statuses; Phase 1 marked complete
- `TASK_QUEUE.md` — Rebuilt with accurate task dependencies, sprint assignments, completion status
- `COMPLETED_TASKS.md` — Added all Sprint 2 tasks (TASK-007 through TASK-011C)
- `SPRINTS.md` — Added Sprint 2 summary; Sprint 3 planned
- `CHANGELOG.md` — This entry

---

## [0.2.0] — 2026-07-12

### Added

- **Configuration System** — Production-ready config module with 7 source files:
  - `models.py` — 7 Pydantic models (Config, ProjectConfig, AIConfig, AssetConfig, RenderConfig, LoggingConfig, CacheConfig) with field validation, frozen root config
  - `exceptions.py` — 5 custom exceptions (ConfigError, ConfigFileNotFoundError, ConfigParseError, ConfigValidationError, ConfigMergeError, ConfigTypeError)
  - `defaults.py` — Packaged defaults.yaml loader with caching via importlib.resources
  - `loader.py` — YAML/JSON file loading with format detection, deep merge utility
  - `schema.py` — Pydantic-based validation, partial validate (returns error, no raise), value coercion for env vars
  - `environment.py` — DOCSHORT__ prefixed env var reading with type coercion (int, bool, list)
  - `manager.py` — ConfigManager with 6-layer precedence (defaults → user → project → env → CLI → runtime)
- **Configuration Tests** — 55 test cases covering models, loading, merging, validation, environment overrides, precedence, edge cases, error messages
- Timeline Engine
- Timeline Validation
- Timeline Serialization
- Timeline Events
- Timeline Editing API
- Platform Integration

### Fixed

- **FFI Buffer Overflow (P0):** Added explicit capacity bounds to all video and audio FFI buffer-write interfaces in specifications.
- **Track Model & Overlaps (P0):** Enforced four strict track kinds (`video`, `caption`, `audio`, `effects`) and updated JSON Schema validator to restrict segment schemas allowed on each.
- **Audio/Video Mux Interleaving (P1):** Redesigned frame rendering loop to process and mux video packets and audio frame samples sequentially (interleaved) to prevent OOM errors.
- **FFI Contract & Threading (P1):** Specified compile-time static linking (.a/.lib) of C++ components into the Rust binary, along with reentrancy, lifetimes, thread safety (under Rayon), and explicit integer error codes.
- **Checkpoint/Resume (P2):** Documented cascading invalidation rules (mtime and config checks) and parallel stage execution deep merge protocol.
- **Asset Portability (P1):** Replaced hardcoded `file://` assumptions with extensible URI resolution schema (`local://`, `remote://`, `package://`, `provider://`).
- Timeline validation issues
- CLI integration
### Changed

- `README.md` — Updated project status table (Configuration System: Complete)
- `MODULES.md` — Rewritten Configuration module spec with complete public API, exception hierarchy, loading examples
- `engineering/DEV_SETUP.md` — Added config verification step to setup workflow
- **Engineering Task Management System** — New `tasks/` directory with:
  - `TEMPLATE.md` — 30-section engineering specification template
  - `README.md` — Task lifecycle, status definitions, sprint organization, review workflow
  - `Sprint-1/` — Placeholder specs for TASK-007 through TASK-013
  - `Sprint-2/`, `Backlog/`, `Archive/` — Sprint and archive directories
- `PROJECT_MANIFEST.md` — Updated to reflect Sprint 1 task table and tasks structure
- `engineering/CONTRIBUTING.md` — Added task specification workflow section
- `Project lifecycle`
- `Module dependency graph`
---

## [0.1.0] — 2026-07-12

### Added

- **PRD** — Product Requirements Document for DocShort AI MVP
- **OKF** — Open Knowledge Framework: architecture, conventions, registry, style guide
- **AITL Specification** — AI Timeline Language spec, JSON Schema, examples, validation rules
- **System Architecture** — ARCHITECTURE.md with module map, language boundaries, threading strategy
- **Module Specifications** — MODULES.md with all 23 module specs (public API, dependencies, internal API)
- **Data Flow** — DATA_FLOW.md with pipeline stage evolution, asset resolution, frame rendering loop
- **System Lifecycle** — SYSTEM_LIFECYCLE.md with startup/shutdown sequences, error handling, recovery
- **Dependency Graph** — DEPENDENCY_GRAPH.md with module dependency table, init order, FFI surface

### Infrastructure

- Repository bootstrap: `.gitignore`, `.editorconfig`, `.gitattributes`, `.pre-commit-config.yaml`
- GitHub templates: issue templates, PR template, labels, CI placeholder
- Language workspace stubs: Python (`pyproject.toml`), Rust (`Cargo.toml`), C++ (`CMakeLists.txt`)
- Documentation structure: `docs/`, `adr/`, `engineering/`, `knowledge/`, `examples/`, `assets/`
- Project management: `TASK_QUEUE.md`, `COMPLETED_TASKS.md`, `ROADMAP_STATUS.md`
