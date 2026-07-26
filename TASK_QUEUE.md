# DocShort AI — Task Queue

**Last Updated:** 2026-07-26 (TASK-027 M1 COMPLETE)

---

## completed

| ID | Task | Module | Assignee | Status |
|---|---|---|---|---|
| TASK-012 | Timeline Engine Specification | Timeline | Platform Engineer | **APPROVED** (CTO Architecture Review) |
| TASK-013 | Timeline Generator Specification | Timeline | Platform Engineer | **APPROVED** (CTO Architecture Review) |

---

## Sprint 3 Backlog (Priority Order)

| ID | Task | Module | Dependencies | Est. Effort | Status |
|---|---|---|---|---|---|
| TASK-013B | Timeline Generator Implementation | Timeline | TASK-013 | 3d | PLANNED |
| TASK-014 | Cache System | Cache | TASK-007 | 2d | PLANNED |
| TASK-015 | Plugin Manager | Plugins | TASK-007, TASK-008 | 2d | PLANNED |
| TASK-016 | Template Manager | Templates | TASK-007 | 1d | PLANNED |

## Sprint 4 Backlog (Priority Order)

| ID | Task | Module | Dependencies | Est. Effort | Status |
|---|---|---|---|---|---|
| TASK-017 | Workflow Engine | Workflow | TASK-013B, TASK-015 | 3d | PLANNED |
| TASK-018 | AI Director | Director | TASK-007, TASK-014 | 2d | PLANNED |
| TASK-019 | Script Generator | Script | TASK-018, TASK-013B | 2d | PLANNED |
| TASK-020 | Scene Planner | Planner | TASK-018, TASK-013B | 2d | PLANNED |
| TASK-021 | TTS / Narration | TTS | TASK-018 | 2d | PLANNED |

## Future Sprints (Unsorted)

| ID | Task | Module | Dependencies | Est. Effort |
|---|---|---|---|---|
| TASK-023 | Renderer (Rust) | Renderer | TASK-022 | 5d |
| TASK-024 | Motion Engine | Motion | None | 2d |
| TASK-025 | Camera Engine | Camera | TASK-026 | 2d |
| TASK-026 | Effects Engine | Effects | None | 3d |
| TASK-027 | Subtitle Engine | Subtitle | None | 8d |
| TASK-028 | Audio Engine (C++) | Audio | FFmpeg libs | 3d |
| TASK-029 | FFmpeg Engine (C++) | FFmpeg | FFmpeg libs | 3d |
| TASK-030 | Exporter | Exporter | TASK-028, TASK-029 | 2d |

### TASK-027 — Subtitle Engine Implementation Plan

**Architecture:** ADR-012 (accepted 2026-07-26)
**Total Estimate:** 8 days across 3 milestones
**Classification:** Production Hardening + Controlled Feature Expansion

#### M1 — Bug Fixes & Production Infrastructure (3 Days) ✅ COMPLETE

* Replace `expect()` with proper error propagation in font.rs ✅
* Remove silent `unwrap_or(0.0)` measurement failures in layout.rs ✅
* Fix word spacing mismatch between `break_into_lines` and `position_lines` ✅
* Introduce `SubtitleError` (4 variants: Font, Layout, Render, Validation) ✅
* Add `SubtitleValidator` (6 validation methods) ✅
* Add `no_expect` architecture compliance tests ✅
* Remove unused dependencies (`serde`, `tracing`) ✅
* Reduce `render_words` visibility from `pub` to `pub(crate)` ✅
* Reorganize tests to modern `tests/` subdirectory pattern (architecture, boundary, determinism, regression, stress)

**Deliverable:** Production-hardened subtitle renderer with no functional changes to public API. ✅ DELIVERED

#### M2 — Performance & Animation (3 Days)

* Glyph cache (HashMap, manual clear)
* Layout cache (HashMap, manual clear)
* Eliminate repeated font parsing in `measure_text_width`
* Fade animation (opacity interpolation)
* Colour animation (per-channel lerp)
* Configurable pill colour
* Criterion benchmarks (render_caption, layout, glyph_rasterize, stroke_render)
* Stress tests (100-word caption, 1000-frame sequence)

**Deliverable:** Performance improvements and animation support without breaking API compatibility.

#### M3 — Advanced Features (2 Days)

* Karaoke rendering (sweep highlight across word width)
* Typewriter mode (progressive word reveal)
* Font fallback chain (primary → fallback on missing glyph)
* Extended integration tests

**Deliverable:** Advanced subtitle rendering capabilities.

#### Quality Gates

Each milestone must pass before merge:

* `cargo fmt --all -- --check`
* `cargo clippy --workspace --all-targets -- -D warnings`
* All tests passing (`cargo test -p renderer-subtitle`)
* No public API regressions (existing `render_caption` signature unchanged)

#### Merge Strategy

```
M1 → main
M2 → main
M3 → main
```

Each milestone is independently releasable. M1 is purely bug fixes and infrastructure — zero regression risk. M2 adds features behind existing API. M3 adds features behind existing API.

#### Deferred Work

Subtitle format parsers are **not** part of TASK-027. They belong to TASK-027.1.

| Feature | Task | Notes |
|---|---|---|
| SRT parser | TASK-027.1 | Parse SRT files → Vec of Caption |
| WebVTT parser | TASK-027.1 | Parse WebVTT files → Vec of Caption |
| SubtitleParser trait | TASK-027.1 | Common interface for all format parsers |

## Completed

| ID | Task | Completed | Sprint | Notes |
|---|---|---|---|---|
| TASK-001 | PRD | Sprint 1 | Sprint 1 | Product Requirements Document |
| TASK-002 | OKF Architecture | Sprint 1 | Sprint 1 | Knowledge framework structure |
| TASK-003 | AITL Spec & Schema | Sprint 1 | Sprint 1 | AI Timeline Language specification |
| TASK-004 | System Architecture | Sprint 2 | Sprint 1 | 23 modules, 4 layers, cross-language |
| TASK-005 | Module Specifications | Sprint 2 | Sprint 1 | All module APIs defined |
| TASK-006 | Repository Bootstrap | Sprint 2 | Sprint 1 | Config, CI, workspaces, docs |
| TASK-007 | Configuration System | Sprint 2 | Sprint 2 | 7 Pydantic models, 6-layer merge, 77 tests |
| TASK-008 | Logging Framework | Sprint 2 | Sprint 2 | Structured logging, SUCCESS level, 9 tests |
| TASK-009 | CLI Framework | Sprint 2 | Sprint 2 | argparse CLI, project/asset commands |
| TASK-010 | Project Manager | Sprint 2 | Sprint 2 | Lifecycle, advisory locking, AITL-aware |
| TASK-011A | Asset Mgmt Spec | Sprint 2 | Sprint 2 | 37-section specification |
| TASK-011B | Asset Manager Impl | Sprint 2 | Sprint 2 | 10 modules, 146 tests |
| TASK-011C | Asset Manager Integration | Sprint 2 | Sprint 2 | CLI commands, 38 integration tests |

## Future (Post-MVP)

| ID | Task | Module |
|---|---|---|
| TASK-031 | Integration testing | Tests |
| TASK-032 | Golden-file render tests | Tests |
| TASK-033 | Documentation pass | Docs |
| TASK-034 | CLI polish (progress bars, colors) | CLI |
| TASK-035 | Plugin system examples | Plugins |
| TASK-036 | Performance benchmarks | All |
| TASK-037 | Multi-language support | Script |
| TASK-038 | Cloud deployment config | DevOps |
