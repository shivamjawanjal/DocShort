# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
