# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
