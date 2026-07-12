# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
- **Configuration Models** — All validation rules match spec: fps ∈ {24,25,30,48,50,60}, resolution even, tone ∈ allowed set, quality ∈ allowed set, codec ∈ allowed set, duration 15–3600s, etc.

### Fixed

- **FFI Buffer Overflow (P0):** Added explicit capacity bounds to all video and audio FFI buffer-write interfaces in specifications.
- **Track Model & Overlaps (P0):** Enforced four strict track kinds (`video`, `caption`, `audio`, `effects`) and updated JSON Schema validator to restrict segment schemas allowed on each.
- **Audio/Video Mux Interleaving (P1):** Redesigned frame rendering loop to process and mux video packets and audio frame samples sequentially (interleaved) to prevent OOM errors.
- **FFI Contract & Threading (P1):** Specified compile-time static linking (.a/.lib) of C++ components into the Rust binary, along with reentrancy, lifetimes, thread safety (under Rayon), and explicit integer error codes.
- **Checkpoint/Resume (P2):** Documented cascading invalidation rules (mtime and config checks) and parallel stage execution deep merge protocol.
- **Asset Portability (P1):** Replaced hardcoded `file://` assumptions with extensible URI resolution schema (`local://`, `remote://`, `package://`, `provider://`).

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
- `README.md` — Added tasks/ to repository structure diagram and references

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
