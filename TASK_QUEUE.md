# DocShort AI — Task Queue

**Last Updated:** 2026-07-31 (TASK-045 COMPLETE — Open Source Readiness; TASK-044 v0.1.0-rc1 ready to tag)

---

## Completed

| ID | Task | Sprint | Notes |
|---|---|---|---|
| TASK-001 | PRD | Sprint 1 | Product Requirements Document |
| TASK-002 | OKF Architecture | Sprint 1 | Knowledge framework structure |
| TASK-003 | AITL Spec & Schema | Sprint 1 | AI Timeline Language specification |
| TASK-004 | System Architecture | Sprint 1 | 24 modules, 4 layers, cross-language |
| TASK-005 | Module Specifications | Sprint 1 | All module APIs defined |
| TASK-006 | Repository Bootstrap | Sprint 1 | Config, CI, workspaces, docs |
| TASK-007 | Configuration System | Sprint 2 | 7 Pydantic models, 6-layer merge, 77 tests |
| TASK-008 | Logging Framework | Sprint 2 | Structured logging, SUCCESS level, 9 tests |
| TASK-009 | CLI Framework | Sprint 2 | argparse CLI, project/asset/timeline commands |
| TASK-010 | Project Manager | Sprint 2 | Lifecycle, advisory locking, AITL-aware |
| TASK-011 | Asset Manager | Sprint 2 | Spec, implementation, integration — 184 tests |
| TASK-012 | Timeline Engine | Sprint 3 | Specification + implementation |
| TASK-013 | Timeline Generator + AITL Validator | Sprint 3 | 14 source modules, 316+ tests (12A/12B/12C) |
| TASK-014 | Cache System | Sprint 4 | 7 source modules, 267 tests (M1 + M2) |
| TASK-015 | Plugin Manager | Sprint 4 | 10 source modules, 592 tests (M1-M4) |
| TASK-016 | Template Manager | Sprint 4 | 12 source modules, 715 tests (M1-M4) |
| TASK-017 | Workflow Engine | Sprint 4 | 4 source modules, 569 tests (M1-M4) |
| TASK-018 | AI Director | Sprint 4 | 4 source modules, 328 tests (M1, M2) |
| TASK-019 | Script Generator | Sprint 4 | 10 source modules, 873 tests; wired into CLI |
| TASK-020 | Scene Planner | Sprint 4 | 5 source modules, 330+ tests (M3A, M3B, M4) |
| TASK-021 | TTS / Narration | Sprint 4 | M1-M4: 144+ tests |
| TASK-022 | Renderer Python Module | Sprint 5 | 15 source modules, 671 tests (M1, M2, M3) |
| TASK-023 | Renderer (Rust) | Sprint 5-6 | 11 Rust crates, 1679+ Rust + 148 Python tests, milestones M1-M3.5 |
| TASK-024 | Motion Engine | Sprint 6 | 730+ tests, crate frozen, 8 presets |
| TASK-025 | Camera Engine | Sprint 6 | 8 source modules, 258+ unit + 8 doc tests |
| TASK-026 | Effects Engine | Sprint 6 | 13 source modules, 336+ unit + 8 doc tests |
| TASK-027 | Subtitle Engine | Sprint 6 | M1-M3: 308 tests, 11 benchmarks |
| TASK-028 | Audio Engine | Sprint 7 | FFmpeg subprocess, M1-M5: 392 tests |
| TASK-029 | FFmpeg Engine | Sprint 7 | Multi-codec, multi-container: 255 tests |
| TASK-030 | Exporter | Sprint 7 | M3-M5: 351 tests (unit + integration) |
| TASK-031 | Integration Testing | Sprint 8 | IPC schema contract, pipeline seam tests |
| TASK-032 M1 | `generate` CLI Command | Sprint 8 | `docshort generate --prompt` — 11 tests |
| TASK-035 | Remote Asset Resolution | Sprint 8 | Pexels provider, plugin registration, asset workflow |
| TASK-036 | Multi-Provider Asset Orchestration | Sprint 8 | AssetSearchService, RankingEngine, concurrent search |
| TASK-037 | Multi-Provider Asset Expansion | Sprint 8 | Unsplash, Pixabay, metadata normalization, health tracking, fallback |
| TASK-038 M1 | Wire Compositor into CLI Pipeline | Sprint 9 | Per-scene colored frames via FrameComposer |
| TASK-038 M2 | Wire image loading & camera motion | Sprint 9 | Images + Ken Burns via renderer-image/renderer-motion |
| TASK-038 M3 | Wire effects into pipeline | Sprint 9 | Effects on every compositor layer |
| TASK-038 M4 | Wire subtitles into pipeline | Sprint 9 | Caption rendering + word highlighting |
| TASK-038 M5 | Wire audio into pipeline | Sprint 9 | MP4 with synchronized mixed audio (10 integration tests) |
| TASK-039 | `docshort generate` end-to-end MP4 | Sprint 9 | Audit + L1/L2/L4 closed (bin name, narration synthesis wiring, deterministic ids); L3 music documented as missing; duck determinism fix |
| TASK-040 | Readiness Audit: end-to-end MP4 from prompt | Sprint 9 | `docs/reports/TASK-040_READINESS_AUDIT.md`: architecture 8.0 / pipeline 7.5 / release readiness 6.0; 36 pre-existing Python test failures; 5 ruff D104 errors on stub packages; music (L3) confirmed as only missing PRD feature; verdict: start TASK-041 |
| TASK-042 | Debt hardening: 36 Python test failures, ruff D104 stubs, dead config, docs sync | Sprint 9 | `docs/reports/TASK-042_STABILIZATION_REPORT.md`: all 36 failures fixed (9384 passed / 0 failed / 1 skipped); 5 D104 resolved (4 stubs deleted, root `__init__.py` docstring); 5 mypy --strict errors fixed; dead config audited/classified; health 8.9/10 — ready for TASK-041 |
| TASK-041 | Music source + `MusicClip` producer (close L3) | Sprint 9 | `docs/reports/TASK-041_MUSIC_IMPLEMENTATION.md`: Freesound via existing provider infra (TASK-035/036/037); `music_step.py` deterministic ids, per-scene degradation; track allocator 2-audio-track fix; CLI `_create_music_search_service`; 20 new tests; full suite 9431 passed / 0 failed / 1 skipped; L3 closed — all PRD features now implemented |
| TASK-043 | Release hardening: golden E2E test, telemetry, benchmark CI gate | Sprint 9 | `docs/reports/TASK-043_RELEASE_REPORT.md`: golden E2E (`test_golden_e2e.py`, real Rust renderer + ffprobe, 2 tests) caught 3 production bugs (AssetStatus enum compare, Timeline.1→Project.1 wire converter, process state machine); log telemetry (`telemetry.py`, 6 tests); `scripts/benchmark_gate.py` + `scripts/release_check.py` both PASSED; full suite 9445 passed / 0 failed / 1 skipped; v0.1.0 release candidate |
| TASK-044 | Release Freeze & Version Tag (v0.1.0-rc1) | Sprint 9 | `docs/releases/v0.1.0-rc1.md` (release notes, checklist, regression baseline, git tag commands) + `docs/releases/RELEASE_FREEZE.md` (freeze rules); verdict: READY TO TAG; all deliverables complete |

---

## Backlog

| ID | Task | Module | Dependencies | Priority |
|---|---|---|---|---|
| TASK-038 M6 | Per-track volume/fade/loop in AITL | Renderer | TASK-038 M5 | Medium |
| TASK-032 M2+ | Golden-file render tests | Renderer | TASK-038 M5 | Medium |
| TASK-034 | CLI polish (progress bars, colors) | CLI | TASK-032 M1 | Low |
| TASK-038 | Cloud deployment config | DevOps | — | Low |

---

## Deferred Work

| Feature | Task | Notes |
|---|---|---|
| SRT parser | TASK-027.1 | Parse SRT files → Vec of Caption |
| WebVTT parser | TASK-027.1 | Parse WebVTT files → Vec of Caption |
| SubtitleParser trait | TASK-027.1 | Common interface for all format parsers |
| `docshort serve` HTTP API | TASK-046 | HTTP API gateway mode (renumbered from TASK-044 — TASK-044 reassigned to Release Freeze & Version Tag) |
| `docshort batch` | TASK-047 | Batch processing CSV (renumbered from TASK-042 by TASK-040 audit roadmap; renumbered from TASK-045 — TASK-045 reassigned to Open Source Readiness & Repository Hygiene) |
