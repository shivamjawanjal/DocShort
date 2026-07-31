# Release History

This document summarizes all official releases of the project.

---

## v0.47.0

**Release Date:** 2026-07-28

### Milestone

TASK-028 — Audio Engine M5: Production Hardening

### Highlights

- 30 stress tests (all 9 operations, sequential/repeated/pipeline scenarios)
- 21 determinism tests (per-operation, 5-iteration rigor, cross-operation pipeline)
- 27 Criterion benchmarks (9 operations × 3 file sizes)
- 15 expanded architecture compliance tests
- API stability verification

### Statistics

- 392 renderer-audio tests (up from 323)
- 2,900+ workspace tests

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy (zero warnings)
- ✅ cargo test (392/392 pass)
- ✅ cargo bench --no-run (benchmarks compile)

Status: **RELEASED**

---

## v0.46.0

**Release Date:** 2026-07-27

### Milestone

TASK-027 — Subtitle Engine M1

### Highlights

- SubtitleError (4 variants)
- SubtitleValidator (6 methods)
- expect()/unwrap() removal
- Dependency cleanup

### Statistics

- 113 subtitle tests
- 2,628+ workspace tests

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **IN PROGRESS** (M2–M3 pending)

---

## v0.42.0

**Release Date:** 2026-07-26

### Milestone

TASK-026 — Effects Engine Production Hardening

### Highlights

- Centralized architecture compliance tests (14)
- Determinism/stress/boundary/regression tests (87 new)
- Color overlay bug fix
- Shared test helpers

### Statistics

- 336 renderer-effects tests (up from 249)
- 2,438+ workspace tests

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.41.0

**Release Date:** 2026-07-26

### Milestone

TASK-025.1B — Cross-Crate Validation Consolidation

### Highlights

- Shared validation utilities in renderer-core (9 functions)
- Updated renderer-motion, renderer-camera, renderer-effects, renderer-compositor
- API compatibility preserved

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.40.0

**Release Date:** 2026-07-26

### Milestone

TASK-025.1A — Cross-Crate AffineMatrix2D Extraction

### Highlights

- `impl_affine_matrix!` macro in renderer-core
- Shared 7 methods across TransformMatrix and CameraMatrix
- No API changes, no regression

### Benchmark Results

- Motion matrix multiply: ~904ps
- Camera matrix multiply: ~502ps

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.39.0

**Release Date:** 2026-07-26

### Milestone

TASK-025 — Camera Engine

### Highlights

- 8 source modules, 258 unit tests + 8 doc tests
- CameraEngine, CameraInterpolation, TransformBuilder
- CameraPresets (8 named presets)
- CameraValidator, CameraMatrix (3×3 affine)
- 9 Criterion benchmark groups

### Statistics

- evaluate: 8–13ns
- interpolation: 2.6ns
- matrix multiply: 507ps
- compose 3 states: 1.9ns

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.38.0

**Release Date:** 2026-07-26

### Milestone

TASK-024 — Motion Engine M4.5 Production Hardening

### Highlights

- Architecture compliance (15 tests)
- Determinism verification (12 tests)
- Stress testing (7 tests)
- Boundary/edge case (28 tests)
- Golden snapshot regression (27 tests)
- Criterion benchmarks (7 groups)
- Test module restructuring (TASK-024.1)

### Statistics

- 730 renderer-motion tests
- 2,628 workspace tests
- Zero warnings, zero failures

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.37.0

**Release Date:** 2026-07-26

### Milestone

TASK-024 — Motion Engine M4.4 Transform Composition

### Highlights

- TransformComposer (stateless, deterministic)
- CompositionOrder (LeftToRight, RightToLeft)
- Parent-child composition
- Identity optimization
- Batch composition
- 108 new composition tests

### Statistics

- 641 renderer-motion tests
- ~2,000+ workspace tests

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.36.0

**Release Date:** 2026-07-25

### Milestone

TASK-024 — Motion Engine M4.1–M4.3

### Highlights

- M4.1: Preset Registry (8 named presets), resolve_motion()
- M4.2: compute_frame_transform(), evaluate_many()
- M4.3: Easing (Hold, Bezier, apply_easing())

### Statistics

- 533 renderer-motion tests
- ~1,920 workspace tests

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## v0.35.0

**Release Date:** 2026-07-25

### Milestone

TASK-023 — Production Hardening (M3.5)

### Highlights

- 315 production hardening tests (20 sections)
- Stress testing, determinism, recovery, performance
- Logging audit, architecture audit, API stability
- End-to-end integration (102 tests)

### Statistics

- 9,131 project tests
- Zero regressions

### Quality Gates

- ✅ ruff
- ✅ mypy
- ✅ pytest

Status: **FROZEN**

---

## v0.33.0

**Release Date:** 2026-07-24

### Milestone

TASK-023 — RendererManager (M3.3)

### Highlights

- Thread-safe render dispatch
- Recovery policy with auto-restart
- Background health monitor
- 164 unit tests

Status: **FROZEN**

---

## v0.30.0

**Release Date:** 2026-07-24

### Milestone

TASK-023 — Rust Renderer Core (M2 Complete)

### Highlights

- 11 Rust crates completed
- 1,679 Rust tests
- Performance benchmarks
- Golden snapshot tests
- CI pipeline
- 11 per-crate READMEs

### Quality Gates

- ✅ cargo fmt
- ✅ cargo clippy
- ✅ cargo test

Status: **FROZEN**

---

## Future Releases

| Version | Task | Status |
|---|---|---|
| v0.43.0+ | TASK-027 Subtitle Engine M2–M3 | In Progress |
| v0.44.0 | TASK-028 Audio Engine (C++) | Pending (FFmpeg libs) |
| v0.45.0 | TASK-029 FFmpeg Engine (C++) | Pending (FFmpeg libs) |
| v0.46.0 | TASK-030 Exporter | Pending (depends on 028/029) |
