# DocShort AI — Architecture Conformance Audit

**Version:** 1.0  
**Date:** 2026-07-29  
**Scope:** MODULES.md, ARCHITECTURE.md, DATA_FLOW.md, DEPENDENCY_GRAPH.md vs actual Python/Rust source tree  
**Auditor:** Platform Engineer  

---

## Executive Summary

**Health Score: 86/100 (🟢 Good)**

The codebase broadly conforms to the specified architecture. All 24 modules specified in MODULES.md are accounted for, 12 Rust crates match the specification, and the layered architecture (Foundation → Orchestration → Intelligence → Rendering) is strictly respected.

However, 11 conformance issues were found — mostly empty placeholder directories, a missing CLI command, and legacy dead stub code. None are blocking for v0.51.0 but should be addressed before v1.0.

---

## Score Breakdown

| Category | Score | Status |
|---|---|---|
| Module existence (all 24 modules present) | 10/10 | ✅ |
| Layer boundaries respected | 10/10 | ✅ |
| Public API conformance | 7/10 | ⚠️ |
| Directory structure matches ARCHITECTURE.md | 7/10 | ⚠️ |
| Dead code / stubs | 7/10 | ⚠️ |
| Dependency graph correctness | 9/10 | ✅ |
| Test organization | 8/10 | ✅ |
| Cross-language boundaries clean | 10/10 | ✅ |
| ADR conformance | 9/10 | ✅ |
| Documentation freshness | 9/10 | ✅ |

---

## Finding 1 — CLI Missing `generate` Command (HIGH)

**Spec:** MODULES.md §1 defines:
```
docushort generate --topic <str> [--duration <int>] [--tone <str>] [--config <path>] [--output <path>] [--verbose]
```

**Actual:** CLI has `init`, `project`, `asset`, `timeline`, `doctor`, `version` — no `generate` command.

**Impact:** This is the primary user-facing pipeline entry point. Without it, users cannot trigger the full pipeline from CLI. WorkflowEngine exists and is tested, but it has no CLI binding.

**Remediation:** Add `generate` subparser in `cli/app.py` wired to `WorkflowEngine.execute()`. Effort: ~0.5 day.

---

## Finding 2 — Empty Placeholder Directories (MEDIUM)

Three directories listed in ARCHITECTURE.md §3 exist but contain only empty `__init__.py`:

| Directory | Spec Says | Actual | Status |
|---|---|---|---|
| `src/docshort/script/` | Script Generator (generator.py, prompts/, parsers.py) | Empty + empty `prompts/` dir | 🔴 Dead placeholder |
| `src/docshort/director/` | AI Director (director.py, context.py) | Empty | 🔴 Dead placeholder |
| `src/docshort/audio/` | Audio orchestration (narration.py, music.py) | Empty | 🔴 Dead placeholder |
| `src/docshort/tts/` | Text-to-Speech (engine.py, voices.py) | Empty | 🔴 Dead placeholder |

**Impact:** Confusing for new developers. The real implementations are in:
- `script_generator/` (not `script/`)
- `ai_director/` (not `director/`)
- `narration/` (not `audio/` or `tts/`)

**Remediation:** Delete empty placeholders or add `__init__.py` deprecation warnings pointing to the real module. Effort: ~30 min.

---

## Finding 3 — Empty `assets/sources/` Directory (MEDIUM)

**Spec:** ARCHITECTURE.md §3 lists:
```
assets/sources/
├── pexels.py
├── unsplash.py
└── stable_diffusion.py
```

**Actual:** `assets/sources/` exists but is completely empty (no files).

**Impact:** Asset sourcing (search stock sites, generate via SD) is unimplemented. The AssetManager exists with full state machine, URI resolution, and validation — but cannot actually search or download media.

**Remediation:** Implement or document as deferred. TASK-031 or TASK-032 candidate.

---

## Finding 4 — Missing Templates `presets/` Directory (LOW)

**Spec:** ARCHITECTURE.md §3 lists `templates/presets/` with `documentary.yaml`, `educational.yaml`, `cinematic.yaml`.

**Actual:** Templates live in `templates/builtin/` with 13 YAML files — more comprehensive than spec but in a different directory.

**Impact:** Minor. The implementation exceeds the spec.

**Remediation:** Update ARCHITECTURE.md to reflect actual directory structure.

---

## Finding 5 — Missing ADR-007 (LOW)

**Context:** Previous session notes reference ADR-001 through ADR-007 as "all Accepted". Only ADR-001 through ADR-006 exist as files in `docs/adr/`.

**Impact:** Minor — possibly not written yet or was lost.

**Remediation:** Check if ADR-007 was captured elsewhere or create it.

---

## Finding 6 — C++ Stub Dead Code (LOW)

**Spec:** ARCHITECTURE.md §1.1 and ADR-004 clearly state C++ is reserved/stub status and FFmpeg subprocess is the canonical backend.

**Actual:** `audio-engine/` (5 .cpp + 3 .h stubs) and `ffmpeg-engine/` (4 .cpp + 4 .h stubs) exist with stub implementations. They compile but are never called. ~8.5 KB of dead code.

**Impact:** No runtime impact. Adds ~55 KB to repo size.

**Remediation:** Delete or add `// ponytail:` comment acknowledging they're dead. Effort: ~10 min.

---

## Finding 7 — Empty Test Subdirectories (LOW)

**Spec:** ARCHITECTURE.md §3 lists test subdirectories:
```
test_director/
test_script/
test_planner/
test_timeline/
test_validator/
```

**Actual:** These directories exist but are empty. Only `test_cli/` and `test_workflow/` have actual test files.

**Impact:** Tests for these modules exist as flat files (e.g., `test_script_generator.py`, `test_scene_planner.py`, `test_ai_director.py`) — just not in the subdirectories the ARCHITECTURE.md says.

**Remediation:** Either move tests into subdirectories or update ARCHITECTURE.md.

---

## Finding 8 — `audio-engine/include/` Missing `codec.h` (LOW)

**Spec:** ARCHITECTURE.md §3 (C++ crate structure) lists `codec.h` under `audio-engine/include/`.

**Actual:** Only `audio_engine.h`, `mixer.h`, `ducking.h` exist. `codec.h` is missing.

**Impact:** Zero — both crates are dead stubs. Still a spec mismatch.

**Remediation:** Delete `codec.h` from ARCHITECTURE.md or add the file.

---

## Finding 9 — Renderer Codec Stub Crate Removed (INFO)

**Previous context:** Mentioned `renderer/crates/renderer-codec/` as empty stub crate. It no longer exists.

**Status:** Already cleaned up. Good.

---

## Finding 10 — `test_timeline_events.py` Pre-existing Failure (INFO)

**Status:** 1 test fails on Windows: `test_timeline_events.py` — the pipeline seam test notes this as pre-existing. Not blocking.

**Remediation:** Track separately (Windows CI issue).

---

## Positive Findings

| Item | Status |
|---|---|
| All 24 modules from MODULES.md exist in source | ✅ |
| Foundation layer modules (Config, Logging, CLI, Project, Cache) — all implemented | ✅ |
| Orchestration layer (Workflow Engine, Plugin Manager, Template Manager, AITL Validator) — all implemented | ✅ |
| Intelligence layer (AI Director, Script Generator, Scene Planner, Asset Manager, Timeline Engine/Generator) — all implemented | ✅ |
| Rendering layer (Renderer, Motion, Camera, Effects, Subtitle, Audio, FFmpeg Engine, Exporter — 12 Rust crates) — all implemented | ✅ |
| AITL is the universal contract between layers | ✅ |
| No Python ↔ Rust FFI (clean subprocess boundary) | ✅ |
| No C++ calls from Rust (all FFmpeg via subprocess) | ✅ |
| ADR-004 (FFmpeg subprocess) respected — no Python/Rust bindings to C++ stubs | ✅ |
| mypy --strict: 0 errors | ✅ |
| ruff: all clean | ✅ |
| All ADRs (1-6 confirmed on disk) | ✅ |
| 13 builtin templates exceed spec minimum | ✅ |
| 12 Rust crates match MODULES.md spec | ✅ |
| `renderer-codec` stub already cleaned up | ✅ |

---

## Ranked Remediation Priority

| Priority | Finding | Effort | Risk |
|---|---|---|---|
| P0 | Missing `generate` CLI command | 0.5d | 🔴 Blocks user pipeline |
| P1 | Delete empty placeholder dirs (`script/`, `director/`, `audio/`, `tts/`) | 30 min | 🟡 Confuses devs |
| P2 | Implement `assets/sources/` or formally defer | 3-5d | 🟡 Blocks asset sourcing |
| P3 | Update ARCHITECTURE.md directory listing | 30 min | 🟢 Docs drift |
| P4 | Delete C++ stubs or add ponytail annotations | 10 min | 🟢 Repo bloat |
| P5 | Empty test dirs cleanup | 15 min | 🟢 Cosmetics |
| P6 | ADR-007 check/create | 10 min | 🟢 Records |
| P7 | `codec.h` mismatch | 5 min | 🟢 Trivial |

---

## Recommended Next Milestone

**TASK-031 — Integration Testing (Pipeline Completion)**

After the audit, the highest-value next task is completing the pipeline by adding the `generate` CLI command (P0). This is the capstone that turns all the implemented modules into a working end-to-end product:

1. Add `generate` CLI command in `cli/app.py` (wired to `WorkflowEngine`)
2. Clean up empty placeholder directories
3. Implement `assets/sources/` (or document as deferred)
4. Documentation pass to resolve ARCHITECTURE.md drift

This aligns with the existing TASK-031 entry in TASK_QUEUE.md (Integration testing).

---

## Appendix: Module Mapping

| MODULES.md § | Module | Source Dir | Status |
|---|---|---|---|
| 1 | CLI | `cli/` | ✅ (missing generate cmd) |
| 2 | Configuration | `config/` | ✅ |
| 3 | Project Manager | `project/` | ✅ |
| 4 | Workflow Engine | `workflow/` | ✅ |
| 5 | AI Director | `ai_director/` | ✅ (+empty `director/`) |
| 6 | Script Generator | `script_generator/` | ✅ (+empty `script/`) |
| 7 | Scene Planner | `planner/` | ✅ |
| 8 | Asset Manager | `assets/` | ✅ (empty `sources/`) |
| 9 | Timeline Generator | `timeline_generator/` | ✅ |
| 10 | AITL Validator | `validate/` | ✅ |
| 11 | Renderer (Python) | `renderer/` | ✅ |
| 12-18 | Rust crates | `renderer/crates/` | ✅ (12 crates) |
| 19 | Template Manager | `templates/` | ✅ |
| 20 | Plugin Manager | `plugins/` | ✅ |
| 21 | Logging | `logging/` | ✅ |
| 22 | Testing | `../tests/` | ✅ |
| 23 | Cache | `cache/` | ✅ |
| 24 | Timeline Engine | `timeline/` | ✅ |
| — | Narration (TTS) | `narration/` | ✅ (spec-future) |
