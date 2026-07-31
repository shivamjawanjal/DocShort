# DocShort — Developer Handbook

**Version:** 1.0
**Date:** 2026-07-27
**Status:** Approved

> **This is the first document a new contributor reads.**
> It is a index to the project — not a replacement for any single document.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Getting Started](#2-getting-started)
3. [Repository Guide](#3-repository-guide)
4. [Engineering Workflow](#4-engineering-workflow)
5. [Coding Standards](#5-coding-standards)
6. [Quality Gates](#6-quality-gates)
7. [Testing Guide](#7-testing-guide)
8. [Documentation Guide](#8-documentation-guide)
9. [Release Process](#9-release-process)
10. [Frozen Module Policy](#10-frozen-module-policy)
11. [Contribution Guide](#11-contribution-guide)
12. [Project Roadmap](#12-project-roadmap)
13. [Architecture References](#13-architecture-references)
14. [Troubleshooting](#14-troubleshooting)
15. [Quick Reference](#15-quick-reference)
16. [Developer Checklist](#16-developer-checklist)

---

## 1. Project Overview

DocShort AI is an open-source, offline-first pipeline that generates documentary-style short videos (30s–2min) from a single topic using AI. It handles scripting, narration, visuals, captions, motion graphics, music, and rendering in a single automated pass.

### Key Facts

| Attribute | Value |
|---|---|
| **License** | MIT |
| **Current Version** | v0.43.0 |
| **Current Sprint** | 7 |
| **Total Tests** | 11,786+ (9,131 Python + 2,581 Rust + 74 doc-tests) |
| **Test Pass Rate** | 100% |
| **Languages** | Python 3.11+, Rust (Edition 2021) |
| **Target Platforms** | Linux, macOS, Windows |

### Technologies

| Language | Role | Key Libraries |
|---|---|---|
| **Python** | AI, planning, workflow, orchestration | Pydantic, httpx, Rich, pytest |
| **Rust** | Rendering, motion, effects, compositing, audio/encoding (FFmpeg subprocess) | serde, tracing, image, ab_glyph, criterion, which |
| **C++** | *(reserved — stub code only)* | Preserved as potential future reference; currently unused |

### Cross-Language Contract

All communication between Python and Rust passes through **AITL (AI Timeline Language)** JSON on the filesystem. No FFI between Python and Rust. No prompts or scripts cross language boundaries.

### Reference Documents

| Document | Location | Purpose |
|---|---|---|
| README.md | [`README.md`](../README.md) | Project introduction, quick start |
| Architecture | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) | System architecture, all 12 Rust crates, IPC, data flow |
| Root Architecture | [`ARCHITECTURE.md`](../ARCHITECTURE.md) | Python-side architecture, 4-layer stack, AITL contract |
| Module Specs | [`MODULES.md`](../MODULES.md) | Detailed specifications for all 24 modules |
| Release History | [`docs/RELEASE_HISTORY.md`](RELEASE_HISTORY.md) | Version index with dates and milestones |

---

## 2. Getting Started

### Prerequisites

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.11+ | AI pipeline, orchestration |
| Rust | 1.75+ (stable) | Renderer, engines |
| CMake | 3.20+ | C++ builds |
| FFmpeg | 6.0+ | Audio/video encoding (subprocess) |
| Git | 2.30+ | Version control |

### Repository Clone

```bash
git clone https://github.com/shivamjawanjal/DocShort.git
cd DocShort
```

### Rust Toolchain

```bash
# Install Rust (if not installed)
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# Verify
rustc --version    # 1.75+
cargo --version

# Build the workspace
cd renderer
cargo build --workspace

# Run all tests
cargo test --workspace
```

### Python Environment

```bash
# Create virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/macOS

# Install dependencies
pip install -e ".[tts]"

# Verify
docshort --version
```

### C++ Prerequisites (Optional — For Reference Stubs Only)

```bash
# C++ compilation is NOT required for development.
# C++ engine directories contain stub code only (see ADR-004).
# Only needed if working on the C++ reference implementation:
cmake --version    # 3.20+
```

### Development Environment

```bash
# Install pre-commit hooks
pip install pre-commit
pre-commit install

# Verify all quality gates pass
cd renderer && cargo fmt --all -- --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace
cd .. && ruff check src/ && mypy src/ --strict && pytest src/tests/ -v
```

---

## 3. Repository Guide

### Root Directory

```
DocShort/
├── src/docshort/          ← Python source (AI, planning, workflow, orchestration)
├── renderer/              ← Rust workspace (12 crates, rendering engine)
├── audio-engine/          ← C++ stub code (reserved, not built — see ADR-004)
├── ffmpeg-engine/         ← C++ stub code (reserved, not built — see ADR-004)
├── docs/                  ← Architecture, ADRs, engineering standards
├── tasks/                 ← Task specifications organized by sprint
├── engineering/           ← (legacy) Conventions, workflow
├── scripts/               ← Build and utility scripts
├── assets/                ← Sample media assets
├── examples/              ← Sample AITL documents
├── config/                ← Configuration files
├── knowledge/             ← Domain knowledge (OKF)
├── prompts/               ← AI prompt templates
├── skills/                ← Skill definitions
├── agents/                ← Agent configurations
└── .github/               ← CI/CD, issue/PR templates
```

### Key Directories

| Directory | Contents | When to Read |
|---|---|---|
| `renderer/crates/` | All 12 Rust crates | Working on rendering engine |
| `src/docshort/` | Python modules (cli, config, director, renderer, timeline, etc.) | Working on Python pipeline |
| `tasks/Sprint-N/` | Task specifications for sprint N | Starting a new task |
| `docs/standards/` | Engineering standards (quality gates, testing, release, versioning) | Understanding project standards |
| `docs/adr/` | Architecture Decision Records | Understanding design decisions |
| `docs/architecture/adr/` | Crate-specific ADRs | Designing new crates |
| `docs/history/` | Session log, founding decisions, project timeline | Project history |
| `docs/engineering/` | Benchmarking guide, architecture review template | Performance work, new crates |
| `docs/templates/` | Task spec, CTO review, implementation plan templates | Creating new task specifications |

### Rust Workspace Structure

```
renderer/crates/
├── renderer-core/        ← Foundation: types, errors, IPC, validation
├── renderer-cli/         ← Binary entry point (docshort-renderer)
├── renderer-timeline/    ← Frame schedule construction
├── renderer-image/       ← Image decoding, caching, resizing
├── renderer-motion/      ← Ken Burns, pan, zoom [FROZEN v0.38.0]
├── renderer-camera/      ← Camera transforms [FROZEN v0.39.0]
├── renderer-effects/     ← 16 visual effects [FROZEN v0.42.0]
├── renderer-subtitle/    ← Caption rendering, word highlighting
├── renderer-compositor/  ← Multi-layer frame composition
├── renderer-audio/       ← Audio mixing via FFmpeg subprocess
├── renderer-encoder/     ← Video/audio encoding + muxing
└── renderer-exporter/    ← Output verification, render reports
```

---

## 4. Engineering Workflow

### Development Lifecycle

```
┌─────────────────────────────────────────────────────────────────────┐
│                     Engineering Lifecycle                            │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────┐                                                       │
│  │ Planning │  Read task spec → CTO review → Implementation plan    │
│  └────┬─────┘                                                       │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────────┐                                                   │
│  │Implementation│  Write code → Follow coding standards             │
│  └────┬─────────┘                                                   │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────┐                                                       │
│  │  Tests   │  Unit tests → Integration tests → Regression tests    │
│  └────┬─────┘                                                       │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────────────┐                                               │
│  │Architecture Audit│  Verify boundaries, patterns, frozen modules  │
│  └────┬─────────────┘                                               │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────────┐                                                   │
│  │Quality Gates │  fmt → clippy → tests → ruff → mypy              │
│  └────┬─────────┘                                                   │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────────┐                                                   │
│  │Documentation │  Update CHANGELOG, SESSION_LOG, CURRENT_STATE     │
│  └────┬─────────┘                                                   │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────┐                                                       │
│  │ Release  │  Version bump → Git tag → Release history             │
│  └────┬─────┘                                                       │
│       │                                                              │
│       ▼                                                              │
│  ┌──────────┐                                                       │
│  │  Freeze  │  Mark subsystem as frozen (if applicable)             │
│  └──────────┘                                                       │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### Task Lifecycle

Every task follows this sequence:

1. **Task Specification** — Create using [`docs/templates/TASK_SPEC_TEMPLATE.md`](templates/TASK_SPEC_TEMPLATE.md)
2. **CTO Review** — Review using [`docs/templates/CTO_REVIEW_TEMPLATE.md`](templates/CTO_REVIEW_TEMPLATE.md)
3. **Implementation Plan** — Create using [`docs/templates/IMPLEMENTATION_PLAN_TEMPLATE.md`](templates/IMPLEMENTATION_PLAN_TEMPLATE.md)
4. **Implementation** — Write code per the plan
5. **Testing** — Write tests per the testing strategy
6. **Quality Gates** — All gates must pass
7. **Documentation** — Update all required documents
8. **Release** — Version bump and tag
9. **Freeze** — If applicable, mark subsystem as frozen

### Sprint Structure

Tasks are organized in `tasks/Sprint-N/` directories. Each sprint has a goal and a set of tasks. See [`ROADMAP_STATUS.md`](../ROADMAP_STATUS.md) for current sprint status.

---

## 5. Coding Standards

### Global Rules

| Rule | Value |
|---|---|
| **Indentation** | Spaces (no tabs) |
| **Line endings** | LF |
| **Encoding** | UTF-8 |
| **Trailing whitespace** | Trimmed (except Markdown) |
| **Final newline** | Always |
| **Max line width** | 100 characters |

### Rust Standards

| Aspect | Standard |
|---|---|
| **Edition** | 2021 |
| **Formatter** | `cargo fmt` (rustfmt.toml: 100 chars, 4 spaces, field init shorthand) |
| **Linter** | `cargo clippy` (thresholds: 10 args, 150 lines per function) |
| **Error handling** | `thiserror` for library errors, `Result<T, E>` everywhere |
| **No unwrap/expect** | In production code (verified by architecture tests) |
| **No unsafe** | In rendering engines (verified by architecture tests) |
| **No println/dbg** | In production code (use `tracing`) |
| **Validation** | Pure functions from `renderer-core::validation` |
| **Naming** | `snake_case` functions/variables, `PascalCase` types, `SCREAMING_SNAKE_CASE` constants |
| **Documentation** | `///` doc comments on all public items |

**Reference:** [`renderer/rustfmt.toml`](../renderer/rustfmt.toml), [`renderer/clippy.toml`](../renderer/clippy.toml)

### Python Standards

| Aspect | Standard |
|---|---|
| **Target version** | 3.11 (minimum 3.10) |
| **Formatter** | `ruff format` (double quotes, 100 chars) |
| **Linter** | `ruff check` (rules: E, F, I, N, W, D, UP, B, SIM, ARG, RUF) |
| **Type checker** | `mypy --strict` |
| **Testing** | `pytest` with `pytest-asyncio` (auto mode) |
| **Docstrings** | Required on all public functions (Google style) |
| **Naming** | `snake_case` functions/variables, `PascalCase` classes, `UPPER_SNAKE_CASE` constants |
| **Imports** | Sorted by isort (via ruff) |

**Reference:** [`pyproject.toml`](../pyproject.toml) `[tool.ruff]` and `[tool.mypy]` sections

### C++ Standards (Reserved — For Reference Stubs Only)

| Aspect | Standard |
|---|---|
| **Standard** | C++20 |
| **Style** | RAII throughout, no raw `new`/`delete` |
| **Naming** | `snake_case` functions/variables, `PascalCase` classes |
| **Memory** | Smart pointers, no manual memory management |

> **Note:** C++ engine directories contain stub code only. No C++ compilation
> is required for standard development. See [ADR-004](adr/ADR-004-media-backend.md).

### Documentation Standards

| Element | Requirement |
|---|---|
| **Public functions** | `///` doc comment with description, parameters, returns |
| **Public types** | `///` doc comment with description and field explanations |
| **Modules** | Module-level doc comment explaining purpose |
| **Examples** | `/// # Examples` section where helpful |
| **Panics** | Document conditions that cause panics (if any) |
| **Errors** | Document error conditions |

**Reference:** [`docs/standards/DOCUMENTATION_STANDARD.md`](standards/DOCUMENTATION_STANDARD.md)

---

## 6. Quality Gates

All code must pass these gates before merge.

### Rust Quality Gates

| Gate | Command | Requirement |
|---|---|---|
| **Formatting** | `cargo fmt --all -- --check` | Zero diff |
| **Linting** | `cargo clippy --workspace --all-targets -- -D warnings` | Zero warnings |
| **Tests** | `cargo test --workspace` | All pass |
| **Doc tests** | `cargo test --doc --workspace` | All pass |
| **Architecture** | Architecture compliance tests in each crate | All pass |

### Python Quality Gates

| Gate | Command | Requirement |
|---|---|---|
| **Linting** | `ruff check src/ tests/` | Zero errors |
| **Formatting** | `ruff format --check src/ tests/` | Zero diff |
| **Type checking** | `mypy src/ --strict` | Zero errors |
| **Tests** | `pytest src/tests/ -v` | All pass |
| **Coverage** | `pytest --cov=docshort src/tests/` | Per-module thresholds |

### Release Requirements

Before any release, **all** of the following must be true:

- [ ] `cargo fmt --all -- --check` passes
- [ ] `cargo clippy --workspace --all-targets -- -D warnings` passes
- [ ] `cargo test --workspace` passes (all tests green)
- [ ] `ruff check src/` passes
- [ ] `ruff format --check src/` passes
- [ ] `mypy src/ --strict` passes
- [ ] `pytest src/tests/ -v` passes
- [ ] CHANGELOG.md updated with version and changes
- [ ] CURRENT_STATE.md updated with new version
- [ ] Session log updated
- [ ] Annotated git tag created

**Reference:** [`docs/standards/QUALITY_GATES.md`](standards/QUALITY_GATES.md)

---

## 7. Testing Guide

### Test Types

| Type | Location | When to Write |
|---|---|---|
| **Unit tests** | `src/tests/` in each Rust crate; `src/tests/` in Python | Always — every public function |
| **Architecture compliance** | `src/tests/architecture.rs` | Every new crate — verify no unsafe, no unwrap, no println |
| **Determinism** | `src/tests/determinism.rs` | Every rendering engine — verify 1000-run identical output |
| **Boundary/edge case** | `src/tests/boundary.rs` | Every rendering engine — zero/large frames, boundary values |
| **Stress** | `src/tests/stress.rs` | Every rendering engine — large pipelines, large frames |
| **Regression (golden snapshot)** | `src/tests/regression.rs` | Every rendering engine — exact numeric outputs |
| **Integration** | `tests/` in each crate | End-to-end crate functionality |
| **Doc tests** | Inline `///` examples | Where examples are provided |
| **Criterion benchmarks** | `benches/` in motion, camera, subtitle, cli | Performance-critical code |
| **Golden-file** | `tests/fixtures/` | Renderer output verification |

### Rust Test Conventions

- **Shared helpers** in `src/tests/mod.rs` for each crate (e.g., `solid_frame()`, `test_context()`)
- **Factory functions** for common test data
- **Architecture compliance tests** centralized in `src/tests/architecture.rs`
- **No test code in production modules** — all in `#[cfg(test)]` modules or `tests/` directories
- **Snapshot testing** via `insta` crate for regression tests

### Python Test Conventions

- **pytest** with `asyncio_mode = "auto"` — async tests run without explicit markers
- **Fixture generators** for sample AITL documents
- **Test files** named `test_*.py` in `src/tests/`

### When to Write Each Test Type

```
New function/module:
  └── Write unit tests (always)

New rendering engine:
  ├── Write unit tests
  ├── Write architecture compliance tests
  ├── Write determinism tests (1000-run)
  ├── Write boundary/edge case tests
  ├── Write stress tests
  ├── Write golden snapshot regression tests
  └── Write Criterion benchmarks

New Python module:
  ├── Write unit tests
  ├── Write integration tests
  └── Update coverage thresholds

Production hardening:
  ├── Add determinism tests
  ├── Add boundary tests
  ├── Add stress tests
  ├── Add regression snapshots
  └── Run full quality gate suite
```

**Reference:** [`docs/engineering/BENCHMARKING.md`](engineering/BENCHMARKING.md) for benchmark policy

---

## 8. Documentation Guide

### Document Map

| Document | Location | Purpose | When to Update |
|---|---|---|---|
| **README.md** | [`README.md`](../README.md) | Project introduction, quick start | Feature changes, new commands |
| **ARCHITECTURE.md** | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) | System architecture, all crates, IPC, data flow | New crates, new dependencies, IPC changes |
| **ARCHITECTURE.md** (root) | [`ARCHITECTURE.md`](../ARCHITECTURE.md) | Python-side architecture, AITL contract | Python module changes |
| **MODULES.md** | [`MODULES.md`](../MODULES.md) | Detailed specs for all 24 modules | New modules, API changes |
| **CHANGELOG.md** | [`CHANGELOG.md`](../CHANGELOG.md) | Detailed change log per version | Every release |
| **CURRENT_STATE.md** | [`CURRENT_STATE.md`](../CURRENT_STATE.md) | Current version, sprint, test counts | Every release |
| **ROADMAP_STATUS.md** | [`ROADMAP_STATUS.md`](../ROADMAP_STATUS.md) | Phase/sprint progress | Sprint completion |
| **RELEASE_HISTORY.md** | [`docs/RELEASE_HISTORY.md`](RELEASE_HISTORY.md) | High-level version index | Every release |
| **SESSION_LOG.md** | [`docs/history/SESSION_LOG.md`](history/SESSION_LOG.md) | Development session history | End of each session |
| **COMPLETED_TASKS.md** | [`COMPLETED_TASKS.md`](../COMPLETED_TASKS.md) | Task completion record | Task completion |
| **CONTRIBUTING.md** | [`CONTRIBUTING.md`](../CONTRIBUTING.md) | Contribution workflow | Process changes |
| **AITL_SPEC.md** | [`AITL_SPEC.md`](../AITL_SPEC.md) | AITL format specification | AITL format changes |
| **AITL_SCHEMA.md** | [`AITL_SCHEMA.md`](../AITL_SCHEMA.md) | JSON Schema for AITL | AITL schema changes |
| **DATA_FLOW.md** | [`DATA_FLOW.md`](../DATA_FLOW.md) | Data flow diagrams | Pipeline changes |
| **SYSTEM_LIFECYCLE.md** | [`SYSTEM_LIFECYCLE.md`](../SYSTEM_LIFECYCLE.md) | Startup/shutdown, error handling | Lifecycle changes |
| **DEPENDENCY_GRAPH.md** | [`DEPENDENCY_GRAPH.md`](../DEPENDENCY_GRAPH.md) | Module dependency graph | New dependencies |

### ADRs (Architecture Decision Records)

| ADR | Location | Topic |
|---|---|---|
| ADR-001 | [`docs/adr/ADR-001-three-language-architecture.md`](adr/ADR-001-three-language-architecture.md) | Three-language architecture decision |
| ADR-002 | [`docs/adr/ADR-002-aitl-universal-contract.md`](adr/ADR-002-aitl-universal-contract.md) | AITL as universal contract |
| ADR-003 | [`docs/adr/ADR-003-timeline-engine-canonical-model.md`](adr/ADR-003-timeline-engine-canonical-model.md) | Timeline engine canonical model |
| ADR-012 | [`docs/architecture/adr/ADR-012-subtitle-engine-architecture.md`](architecture/adr/ADR-012-subtitle-engine-architecture.md) | Subtitle engine architecture |

### Documentation Rules

1. **Never duplicate content** — reference the source document instead
2. **Every public API** must have doc comments
3. **Every ADR** must follow the template in [`docs/templates/ADR_TEMPLATE.md`](templates/ADR_TEMPLATE.md)
4. **Every task** must have a spec following [`docs/templates/TASK_SPEC_TEMPLATE.md`](templates/TASK_SPEC_TEMPLATE.md)
5. **Links must be relative** — use `../` for root-level docs, `./` for same-directory

---

## 9. Release Process

### Versioning Policy

DocShort follows [Semantic Versioning](https://semver.org/):

| Change Type | Version Bump | Example |
|---|---|---|
| New feature | Minor (0.X.0) | v0.38.0 → v0.39.0 |
| Bug fix | Patch (0.0.X) | v0.38.0 → v0.38.1 |
| Breaking API change | Major (X.0.0) | v0.38.0 → v1.0.0 |

Currently in pre-release (0.x.y), so minor bumps may include breaking changes.

### Release Checklist

```bash
# 1. Verify all quality gates pass
cd renderer && cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
cd .. && ruff check src/ && mypy src/ --strict && pytest src/tests/ -v

# 2. Update CHANGELOG.md
# Add entry under ## [vX.Y.Z] — YYYY-MM-DD

# 3. Update CURRENT_STATE.md
# Update version number, sprint, test counts

# 4. Update COMPLETED_TASKS.md
# Add completed task entry

# 5. Update docs/RELEASE_HISTORY.md
# Add version entry with date and milestone

# 6. Create annotated git tag
git tag -a v0.44.0 -m "Release v0.44.0 — <description>"

# 7. Verify tag
git tag -v v0.44.0
```

### Git Tag Convention

- Format: `v<major>.<minor>.<patch>` (e.g., `v0.38.0`)
- All tags are **annotated** (not lightweight)
- Tags are created **after** all quality gates pass

**Reference:** [`docs/standards/VERSIONING_STANDARD.md`](standards/VERSIONING_STANDARD.md), [`docs/standards/RELEASE_PROCESS.md`](standards/RELEASE_PROCESS.md)

---

## 10. Frozen Module Policy

### What "FROZEN" Means

A frozen subsystem is **production-hardened and locked**. It has:

- 100% test pass rate
- All quality gates clean
- Architecture compliance verified
- Determinism verified (1000-run tests)
- Boundary, stress, and regression tests complete
- Annotated git tag marking the freeze point

### Current Frozen Subsystems

| Subsystem | Crate | Frozen Since | Tests |
|---|---|---|---|
| Motion Engine | `renderer-motion` | v0.38.0 | 730 |
| Camera Engine | `renderer-camera` | v0.39.0 | 258 |
| Effects Engine | `renderer-effects` | v0.42.0 | 336 |

### Rules

| Activity | Allowed? |
|---|---|
| **Bug fixes** | Only with Platform CTO approval and ADR |
| **New tests** | Yes — adding tests is always allowed |
| **Dependency updates** | No — without full regression testing |
| **API changes** | No — without version bump and ADR |
| **Refactoring** | No — unless fixing a bug |
| **New features** | No — wrap or extend via composition |

### Bug-Fix Process for Frozen Modules

1. **File an issue** describing the bug
2. **Get CTO approval** for the fix
3. **Write an ADR** documenting the fix and its rationale
4. **Add a regression test** that reproduces the bug
5. **Fix the bug** with minimal changes
6. **Run full quality gates** including determinism tests
7. **Create a new version tag** (patch bump)

### How to Extend Functionality

If you need new functionality that touches a frozen subsystem:

- **Wrap it** — create a new crate that depends on the frozen crate
- **Extend via composition** — add a new module in a non-frozen crate
- **Propose a new version** — request CTO approval for a new frozen version

---

## 11. Contribution Guide

### Branch Strategy

| Branch | Purpose |
|---|---|
| `master` | Production-ready, released code |
| `develop` | Integration branch for features |
| `feature/<name>` | Individual feature work |
| `fix/<name>` | Bug fixes |
| `docs/<name>` | Documentation changes |
| `chore/<name>` | Tooling, CI, config changes |

Branches merge into `develop`, which merges into `master` at release time.

### Commit Message Format

```
<type>(<scope>): <description>

[optional body]
```

**Types:** `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`, `style`

**Examples:**
```
feat(renderer-subtitle): add multi-style rendering support
fix(renderer-motion): correct frame offset in ken-burns interpolation
docs(architecture): update module dependency diagram
test(renderer-effects): add determinism tests for blur effect
```

### Pull Request Process

1. Create a PR from your branch into `develop`
2. Fill out the PR template
3. Ensure all CI checks pass (fmt, clippy, tests, ruff, mypy)
4. Request review from at least one maintainer
5. Address review feedback
6. Squash-merge on approval

### Review Checklist

- [ ] Code follows coding standards (Section 5)
- [ ] All quality gates pass (Section 6)
- [ ] Tests are written for new code (Section 7)
- [ ] Documentation is updated (Section 8)
- [ ] No changes to frozen modules without approval (Section 10)
- [ ] AITL schema changes include spec updates
- [ ] Performance-sensitive changes include benchmarks

### Architecture Review

For new crates or significant changes, a mandatory architecture review is required:

1. Complete the review template in [`docs/engineering/ENGINE_ARCHITECTURE_REVIEW.md`](engineering/ENGINE_ARCHITECTURE_REVIEW.md)
2. Get CTO approval using [`docs/templates/CTO_REVIEW_TEMPLATE.md`](templates/CTO_REVIEW_TEMPLATE.md)
3. No production code may be written before this review is approved

**Reference:** [`CONTRIBUTING.md`](../CONTRIBUTING.md), [`docs/standards/CODE_REVIEW_STANDARD.md`](standards/CODE_REVIEW_STANDARD.md)

---

## 12. Project Roadmap

### Phase Overview

| Phase | Sprints | Status | Description |
|---|---|---|---|
| **Phase 1: Foundation** | 1–2 | Complete | Specs, architecture, config, logging, CLI, project manager |
| **Phase 2: Intelligence Pipeline** | 3–4 | Complete | Timeline, AI director, asset manager, plugins, workflow |
| **Phase 3: Rendering Engine** | 5–7 | In Progress | Rust renderer, motion, camera, effects, subtitle engines |
| **Phase 4: Media Backend** | 7–8 | Pending | Audio engine, FFmpeg engine, exporter (Rust, FFmpeg subprocess — ADR-004) |
| **Phase 5: Integration & Polish** | 8–9 | Planned | Golden-file tests, CLI polish, performance optimization |

### Sprint Progression

| Sprint | Goal | Status |
|---|---|---|
| Sprint 1 | Specifications & Architecture | Complete |
| Sprint 2 | Foundation Modules | Complete |
| Sprint 3 | Timeline Engine + Generator | Complete |
| Sprint 4 | AI Services + Workflow + Plugin + Renderer M1 | Complete |
| Sprint 5 | Rendering Foundation (Rust Core + M2) | Complete |
| Sprint 6–7 | Rendering Orchestration + Media Backend | In Progress |
| Sprint 8–9 | Integration & Polish | Planned |

### v1.0 Release Criteria

- End-to-end pipeline produces 30s documentary MP4
- 24fps output at 1920×1080
- Narration with word-level caption highlighting
- Ken Burns motion on still images
- Music ducking during narration
- CLI: `docshort generate --topic "X" --duration 120`
- AITL validation enforced at every stage
- Plugin system functional with at least one example plugin

### Reference Documents

| Document | Purpose |
|---|---|
| [`ROADMAP_STATUS.md`](../ROADMAP_STATUS.md) | Current phase/sprint status |
| [`CURRENT_STATE.md`](../CURRENT_STATE.md) | Current version and metrics |
| [`SPRINTS.md`](../SPRINTS.md) | Sprint details |
| [`TASK_QUEUE.md`](../TASK_QUEUE.md) | Open tasks |

---

## 13. Architecture References

This handbook does not duplicate architecture content. For detailed architecture, consult:

### Primary Architecture Documents

| Document | Location | What It Covers |
|---|---|---|
| **System Architecture** | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) | All 12 Rust crates, dependency graph, IPC, data flow, frozen subsystems |
| **Root Architecture** | [`ARCHITECTURE.md`](../ARCHITECTURE.md) | Python-side 4-layer stack, AITL contract, language boundaries |
| **Module Specifications** | [`MODULES.md`](../MODULES.md) | Detailed specs for all 24 modules |
| **Data Flow** | [`DATA_FLOW.md`](../DATA_FLOW.md) | Pipeline data flow diagrams |
| **System Lifecycle** | [`SYSTEM_LIFECYCLE.md`](../SYSTEM_LIFECYCLE.md) | Startup, shutdown, error handling, recovery |
| **Dependency Graph** | [`DEPENDENCY_GRAPH.md`](../DEPENDENCY_GRAPH.md) | Module dependency graph and init ordering |

### Architecture Decision Records

| ADR | Topic |
|---|---|
| [`ADR-001`](adr/ADR-001-three-language-architecture.md) | Three-language architecture |
| [`ADR-002`](adr/ADR-002-aitl-universal-contract.md) | AITL as universal contract |
| [`ADR-003`](adr/ADR-003-timeline-engine-canonical-model.md) | Timeline engine canonical model |
| [`ADR-012`](architecture/adr/ADR-012-subtitle-engine-architecture.md) | Subtitle engine architecture |

### Task Specifications

All task specifications are in `tasks/Sprint-N/` directories. Each task spec includes:

- Purpose and problem statement
- Functional and non-functional requirements
- Data model and public API
- Validation rules
- Error handling
- Testing strategy
- Acceptance criteria

### Templates

| Template | Purpose |
|---|---|
| [`TASK_SPEC_TEMPLATE.md`](templates/TASK_SPEC_TEMPLATE.md) | Creating new task specifications |
| [`CTO_REVIEW_TEMPLATE.md`](templates/CTO_REVIEW_TEMPLATE.md) | Architecture review |
| [`IMPLEMENTATION_PLAN_TEMPLATE.md`](templates/IMPLEMENTATION_PLAN_TEMPLATE.md) | Implementation planning |

---

## 14. Troubleshooting

### Build Failures

| Symptom | Cause | Fix |
|---|---|---|
| `cargo build` fails with dependency errors | Stale lock file | `cd renderer && cargo update` |
| `cargo build` fails with edition errors | Rust version too old | `rustup update stable` |
| `pip install -e .` fails | Missing build deps | `pip install setuptools wheel` |
| CMake fails | Missing FFmpeg | Install FFmpeg dev libraries |

### Clippy Failures

| Symptom | Cause | Fix |
|---|---|---|
| `too many arguments` | Function has >10 params | Refactor to use struct parameter |
| `too many lines` | Function has >150 lines | Split into smaller functions |
| `unwrap() used` | Unsafe unwrap in production | Replace with `?` or `.ok_or()?` |
| `println! used` | Debug output in production | Replace with `tracing::info!` |

### Formatting Failures

| Symptom | Cause | Fix |
|---|---|---|
| `cargo fmt` diff | Code not formatted | `cargo fmt --all` |
| `ruff format` diff | Python not formatted | `ruff format src/ tests/` |
| Trailing whitespace | Editor config issue | Enable "trim trailing whitespace" in editor |

### Test Failures

| Symptom | Cause | Fix |
|---|---|---|
| `cargo test` fails | Test code issue | Read error message, check test setup |
| `cargo test --doc` fails | Doc example outdated | Update example to match current API |
| `pytest` fails | Python test issue | Check fixtures, mock setup |
| Snapshot mismatch | Intentional output change | `cargo insta review` to accept new snapshots |

### Dependency Issues

| Symptom | Cause | Fix |
|---|---|---|
| `Cargo.lock` conflicts | Branch divergence | `cargo update` on your branch |
| Python import errors | Package not installed | `pip install -e ".[tts]"` |
| Missing `tracing` | Workspace dep issue | Verify `Cargo.toml` workspace deps |

---

## 15. Quick Reference

### Common Commands

```bash
# ── Rust ──────────────────────────────────────────────
cargo fmt --all                          # Format all crates
cargo fmt --all -- --check               # Check formatting (CI)
cargo clippy --workspace --all-targets   # Lint all crates
cargo clippy --workspace --all-targets -- -D warnings  # Lint (CI)
cargo test --workspace                   # Run all tests
cargo test --doc --workspace             # Run doc tests only
cargo test -p renderer-motion            # Test single crate
cargo test <test_name>                   # Run specific test
cargo bench --workspace                  # Run all benchmarks
cargo clean                              # Clean build artifacts

# ── Python ────────────────────────────────────────────
ruff check src/ tests/                   # Lint Python
ruff format src/ tests/                  # Format Python
ruff format --check src/ tests/          # Check formatting (CI)
mypy src/ --strict                       # Type check Python
pytest src/tests/ -v                     # Run all Python tests
pytest src/tests/ -v --tb=short          # Run tests (short output)
pytest --cov=docshort src/tests/         # Run with coverage

# ── Git ───────────────────────────────────────────────
git status                               # Check working tree
git diff                                 # See unstaged changes
git diff --cached                        # See staged changes
git log --oneline -10                    # Recent commits
git tag -a v0.44.0 -m "Release v0.44.0" # Create annotated tag
git tag -l                               # List all tags
```

### Useful Aliases

```bash
# Add to your shell profile for convenience
alias check='cd renderer && cargo fmt --all -- --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace && cd .. && ruff check src/ && mypy src/ --strict && pytest src/tests/ -v'
alias fmt='cd renderer && cargo fmt --all && cd .. && ruff format src/ tests/'
```

### Documentation Links

| Document | Quick Link |
|---|---|
| Project README | [`README.md`](../README.md) |
| Architecture (Rust) | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) |
| Architecture (Python) | [`ARCHITECTURE.md`](../ARCHITECTURE.md) |
| Module Specs | [`MODULES.md`](../MODULES.md) |
| Current State | [`CURRENT_STATE.md`](../CURRENT_STATE.md) |
| Roadmap | [`ROADMAP_STATUS.md`](../ROADMAP_STATUS.md) |
| Changelog | [`CHANGELOG.md`](../CHANGELOG.md) |
| Contributing | [`CONTRIBUTING.md`](../CONTRIBUTING.md) |
| AITL Spec | [`AITL_SPEC.md`](../AITL_SPEC.md) |
| This Handbook | [`docs/DEVELOPER_HANDBOOK.md`](DEVELOPER_HANDBOOK.md) |

---

## 16. Developer Checklist

### New Task Checklist

- [ ] Task spec reviewed ([`TASK_SPEC_TEMPLATE.md`](templates/TASK_SPEC_TEMPLATE.md))
- [ ] CTO review completed ([`CTO_REVIEW_TEMPLATE.md`](templates/CTO_REVIEW_TEMPLATE.md))
- [ ] Implementation plan created ([`IMPLEMENTATION_PLAN_TEMPLATE.md`](templates/IMPLEMENTATION_PLAN_TEMPLATE.md))
- [ ] Implementation complete
- [ ] Unit tests added
- [ ] Integration tests added (if applicable)
- [ ] Architecture compliance tests pass
- [ ] Benchmarks updated (if performance-sensitive)
- [ ] `cargo fmt --all -- --check` clean
- [ ] `cargo clippy --workspace --all-targets -- -D warnings` clean
- [ ] `cargo test --workspace` green
- [ ] `ruff check src/` clean
- [ ] `mypy src/ --strict` clean
- [ ] `pytest src/tests/ -v` green
- [ ] Documentation updated
- [ ] CHANGELOG.md updated
- [ ] CURRENT_STATE.md updated
- [ ] Session log updated
- [ ] Architecture review passed (if new crate)
- [ ] CTO approval obtained

### Release Checklist

- [ ] All quality gates pass (see Section 6)
- [ ] All task checklists above complete
- [ ] CHANGELOG.md updated with version and changes
- [ ] CURRENT_STATE.md updated with new version
- [ ] COMPLETED_TASKS.md updated
- [ ] docs/RELEASE_HISTORY.md updated
- [ ] Annotated git tag created: `git tag -a vX.Y.Z -m "Release vX.Y.Z"`
- [ ] Tag verified: `git tag -v vX.Y.Z`
- [ ] Frozen modules marked (if applicable)
- [ ] ADRs created for significant decisions

### New Crate Checklist

- [ ] Architecture review completed ([`ENGINE_ARCHITECTURE_REVIEW.md`](engineering/ENGINE_ARCHITECTURE_REVIEW.md))
- [ ] CTO review approved
- [ ] README.md created for the crate
- [ ] Architecture compliance tests in `src/tests/architecture.rs`
- [ ] Determinism tests (if rendering engine)
- [ ] Boundary tests
- [ ] Stress tests
- [ ] Regression/golden snapshot tests
- [ ] Criterion benchmarks (if performance-sensitive)
- [ ] Doc comments on all public items
- [ ] Added to workspace `Cargo.toml`
- [ ] Added to `docs/ARCHITECTURE.md`

---

*This handbook is maintained by the Platform Engineering team. Last updated: 2026-07-27.*
