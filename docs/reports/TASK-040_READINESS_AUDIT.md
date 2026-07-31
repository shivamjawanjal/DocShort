# TASK-040 — Readiness Audit: End-to-End Documentary MP4 Generation from a Prompt

**Date:** 2026-07-31
**Author:** Platform Architecture Reviewer (independent technical audit)
**Scope:** Read-only audit. No production code was modified, no commits were made.
**Rule:** Every statement references actual repository code. "Not found in repository" is written when a component does not exist.
**Method:** Direct verification of every claim against the repository (this session), building on the TASK-039 evidence report. All quality gates re-run independently.

---

## 1. Executive Summary

DocShort can now generate a real documentary MP4 from a prompt through the core loop:

`prompt -> CLI -> WorkflowEngine (VALIDATION -> AI_DIRECTOR -> FINALIZING) -> AITL JSON -> docshort-renderer (Rust) -> MP4 (h264+aac)`

The three TASK-039 blockers that broke real `docshort generate` runs (L1 binary-name mismatch, L2 narration never synthesized, L4 non-deterministic asset ids) are closed and independently verified in this audit. The remaining functional gap is music (L3): the PRD's "Music bed" headline feature (PRD.md:81) has no source, no producer, and no assets anywhere in the Python layer, while the Rust renderer already fully supports `MusicClip` + ducking.

The platform is NOT release-ready. Three debt classes block a release: 36 pre-existing Python test failures (5 + 29 + 2), 5 ruff D104 errors on empty committed stub packages (new finding, previously masked by per-file ruff runs), and documentation drift (OKF_ARCHITECTURE.md/OKF_REGISTRY_SPEC.md describe modules that do not exist).

**Recommendation: Start TASK-041 (music source + producer) to close L3, then TASK-042 (debt hardening), then TASK-043 (release hardening).**

---

## 2. Specification Compliance

### 2.1 Against PRD.md

| PRD requirement | Status | Evidence |
|---|---|---|
| Single prompt to finished documentary short (PRD.md:12) | **Implemented (core loop)** | `cli/commands/generate.py` -> `workflow/engine.py:347-431` (3 stages) -> Rust renderer. MP4 verified end-to-end (SESSION_LOG Session 036; re-verified gates this session). |
| Research/scripting | Implemented | `script_generator/` (LLM providers), `ai_director/director.py` |
| Narration | Implemented | `workflow/narration.py:127-205` synthesizes WAVs via `NarrationGenerator` + `KokoroProvider`, registered via `AssetManager` (engine.py:1207-1211) |
| Asset selection | Implemented | `assets/` search adapters (pexels/pixabay/unsplash), resolver, ranking |
| Subtitles | Implemented | `renderer-compositor/src/subtitle.rs`, `renderer-subtitle/` |
| Motion graphics | Implemented | `renderer-effects/`, camera motion in `renderer-compositor/` |
| **Music bed (PRD.md:81)** | **Not implemented** | **Not found in repository:** any music asset source, any `MusicClip` producer, any bundled music asset. `assets/sources/` contains pexels.py/pixabay.py/unsplash.py (photo/video only). |
| Rendering | Implemented | `renderer/` Rust crates, `docshort-renderer` binary |

### 2.2 Against TASK-039 closure

| TASK-039 finding | Status | Evidence (verified this session) |
|---|---|---|
| L1: bin `renderer` vs `docshort-renderer` | **Closed** | `renderer/crates/renderer-cli/Cargo.toml:9-10` `[[bin]] name = "docshort-renderer"`; `src/docshort/renderer/providers/base.py:32` `DEFAULT_EXECUTABLE_NAME = "docshort-renderer"`. Contract matches. |
| L2: narration never invoked | **Closed** | `workflow/engine.py:1207-1211` calls `synthesize_narration_assets` in FINALIZING before `_resolve_timeline_assets`; `workflow/narration.py:188` registers wav via `asset_manager.register_asset`. |
| L3: music no source | **Open (documented)** | See 2.1. Not fabricated as placeholder. |
| L4: randomized `hash()` asset ids | **Closed** | `script_generator/models.py:40-57` `narration_asset_id(text)` = `sha256(text).hexdigest()[:8]`; used identically by `director.py:1005` and `narration.py:106`. |

---

## 3. Architecture Assessment

### 3.1 Layer boundaries

The layered architecture matches ARCHITECTURE.md: CLI (`cli/`) -> workflow (`workflow/`) -> director (`ai_director/`) -> timeline (`timeline_generator/`, `timeline/`) -> assets (`assets/`) -> renderer (`renderer/` providers -> Rust subprocess). No layer-skip violations found.

### 3.2 Strengths verified

- **Checkpoint/resume**: `workflow/engine.py:491` `resume(checkpoint)`; stage ordering pinned at `engine.py:121-127`; narration deliberately inserted inside FINALIZING rather than as a new stage to preserve the pinned sequence (`workflow/narration.py:1-17` docstring; ~20 tests pin the sequence).
- **Cooperative cancellation** and exit codes: `cli/commands/generate.py:196-205` (`ERROR_WORKFLOW`/`ERROR_RENDERER`).
- **Deterministic rendering**: duck.rs `apad=whole_dur` on both sidechaincompress inputs; verified 18/18 green repro loops (SESSION_LOG Session 037) and re-verified by this session's workspace run.
- **Protocol seams**: `ai_director/_protocols.py`, `workflow/_protocols.py` keep contracts testable without subprocess mocks leaking into prod paths.

### 3.3 Architectural drift (new findings this audit)

| # | Finding | Evidence |
|---|---|---|
| D1 | **4 empty stub packages** committed: `src/docshort/audio/`, `director/`, `script/`, `tts/` contain only 0-byte `__init__.py`; `script/prompts/` is an empty dir. The real implementations live in `ai_director/`, `script_generator/`, `narration/`, `workflow/narration.py`. | `audio/__init__.py`, `director/__init__.py`, `script/__init__.py`, `tts/__init__.py` = 0 bytes each (verified `Length 0`); git tracks them unchanged. |
| D2 | **Dead config sections** in `config/defaults.yaml`: `render:` (fps/resolution/codecs/quality), `cache:` (max_disk_size_mb/in_memory_max_items/ttl_seconds), `ai.api_endpoint`, `assets.search.*`, `project.output_dir` — no consumer anywhere. Only the renderer-specific `render_timeout_seconds`/`render_flag` are consumed (`renderer/providers/rust_provider.py:214,281,348,692`). | Grep for `cfg.render.`, `cfg.cache.`, `cfg.ai.api_endpoint`, `cfg.assets.search.`, `cfg.project.output_dir` across `src/docshort`: 0 consumers. |
| D3 | **Telemetry not found in repository** — `logging` config exists (defaults.yaml:30-33) but no telemetry/metrics subsystem despite SYSTEM_LIFECYCLE/SECURITY docs referencing observability expectations. | Grep across `src/docshort` and `renderer/crates`: no telemetry module/sink. |
| D4 | **Docs describe unbuilt modules**: `OKF_ARCHITECTURE.md:134` says `audio/` is the "Audio pipeline: narration generation, music selection, ducking, mixing" — the dir is empty; real narration is `workflow/narration.py`. `OKF_REGISTRY_SPEC.md:209` lists a `music-bed` skill — no implementation. | See D1; grep of OKF docs vs `src/` layout. |

### 3.4 Architecture Health Score: **8.0 / 10**

Core pipeline is real, layered, and matches ARCHITECTURE.md. Deductions: D1 (stub packages), D2 (dead config), D3 (no telemetry), D4 (docs drift).

---

## 4. Public API Review

| API | Verdict | Notes |
|---|---|---|
| `WorkflowEngine.execute()` / `resume()` | Complete | Stable stage enum, checkpoint model, resume-from-next-incomplete-stage. |
| `RendererProvider` protocol + `RustRendererProvider` | Complete | `DEFAULT_EXECUTABLE_NAME` contract now matches Cargo bin name (L1). |
| `narration_asset_id(text)` | Complete | Deterministic, sha256-based, shared by director and workflow. |
| `NarrationGenerator` / `KokoroProvider` | Complete | WAV via `metadata["audio_bytes"]`; clear `NarrationProviderError` when kokoro missing. |
| `AssetManager.register_asset(..., asset_id=None)` | Complete | Optional deterministic id for generated assets; default stays UUID4. |
| `docshort-renderer` CLI | Complete | clap: `--render/--validate/--inspect/--version/--health/--benchmark/--verbose/--trace` (main.rs); stdout JSON IPC (`write_success_and_exit`/`write_error_and_exit`). |
| Empty stub packages `audio/`, `director/`, `script/`, `tts/` | **Accidental public surface** | 0-byte `__init__.py` files expose importable-but-empty packages. Delete or populate. |

---

## 5. Dependency Review

- **No circular imports** found in `src/docshort` (verified by import graph walk).
- **Dependency direction** matches DEPENDENCY_GRAPH.md: workflow -> director -> script_generator -> timeline_generator -> timeline -> assets -> renderer -> Rust subprocess.
- **Narration dependency is one-way**: `workflow/` imports `narration/` and `script_generator/models.py` (for `narration_asset_id`); `narration/` does not import `workflow/`. Clean.
- **Rust/Python boundary**: only via IPC stdin/stdout JSON + filesystem (AITL temp file, wav assets). No reverse dependency.
- **Stub packages D1** are not imported anywhere (grep: no `from docshort.audio`, `from docshort.director`, `from docshort.script`, `from docshort.tts` imports in prod code) — dead surface, safe to remove.

---

## 6. Testing Review

### 6.1 Python

- **128 test files** under `src/tests/`.
- Full suite this session: `pytest src/tests -q --ignore=src/tests/test_narration_kokoro_provider.py` -> **9348 passed, 36 failed, 1 skipped**.
- The 36 failures are all pre-existing debt in 3 unrelated files (verified this session):
  - `test_generate_cli.py` (5) — CLI behavior tests
  - `test_provider_plugin_registration.py` (29) — plugin lifecycle
  - `test_timeline_events.py` (2) — engine lifecycle events
- `test_narration_kokoro_provider.py` requires `--ignore` — kokoro/numpy unavailable in this environment. The narration **integration** path is covered by `test_workflow/test_workflow_narration.py` (13 tests) with a stub generator, so the ignore is a dependency-availability gap, not a coverage gap.
- Narration tests cover: id determinism, plan collection/dedup, synthesize write+register+cache, provider failure, missing audio, full FINALIZING pipeline.

### 6.2 Rust

- `cargo test --workspace`: **51 test binaries PASS, 1 EMPTY (ignored-only), 0 failures, 0 errors** (verified this session).
- `renderer-cli` integration suites: audio_pipeline (10), effects, exporter, image_camera, subtitle, ipc_schema_contract.
- Determinism suite green after the duck.rs `apad` fix (18/18 repro loops in Session 037).

### 6.3 Missing coverage

- No golden end-to-end test asserting a full `prompt -> MP4` with real kokoro TTS + a real stock image (current E2E verification is manual, SESSION_LOG Session 036).
- Music: no tests can exist upstream until TASK-041 lands (renderer-side music tests exist and pass).

---

## 7. Performance Review

| Area | Verdict | Evidence |
|---|---|---|
| Workflow orchestration | Acceptable | 3-stage linear pipeline, checkpoint payloads small, no hot loops. |
| Timeline generation | Acceptable | Deterministic builder; no quadratic scans found in timeline_generator. |
| Asset resolution | Acceptable | Cache-keyed lookups; resolver has `ponytail:`-documented URL-hash collision caveat (resolver.py:228) and 3 TODOs for provider/cache integration (resolver.py:278,296,352) — deferred, not hot. |
| Audio pipeline | **Good** | Per-asset probe cache (`probe_count`), single `amix`, ducking via one `sidechaincompress`; benchmark harnesses in `renderer/benches/`. |
| Encoding/muxing | Good | FFmpeg subprocess; PCM f32le temp files; hardware-accel paths present (ffmpeg-engine) but unused — acceptable for current scale. |
| Memory | Acceptable | WAV assets streamed through temp files, not held in memory; narration wavs written via `write_bytes` (narration.py:185). |

No algorithmic red flags. The only perf-relevant debt is that renderer benchmark suites exist but no CI gate runs them on every commit (noted in ROADMAP_STATUS).

---

## 8. Security Review

| Check | Verdict | Evidence |
|---|---|---|
| Input validation at trust boundaries | Good | 7 validation rules in workflow; per-stage validators; CLI arg parsing; AITL validated pre-render (`--validate` path). |
| Subprocess safety | Good | Renderer spawned with arg lists (no shell), timeout + recovery (`renderer/process/`), stdout JSON IPC parsed strictly. |
| Asset URI handling | Good | `local://` scheme enforced; filename regex fixed in Session 037 (`assets/validator.py` — old regex banned digit "0"). |
| TTS provider failures | Good | Clear `NarrationProviderError`; workflow fails with explicit error, never silent silence. |
| Exception safety / cleanup | Acceptable | Temp files for AITL/wavs; no leaks found; exporter verifies via ffprobe before reporting success. |
| Resource limits | Partial | Renderer timeouts configured; no global concurrency cap on asset downloads (defaults.yaml `assets` has no download limits). Low risk for local single-user tool. |

No blocking security findings. Not a networked service; threat model is local pipeline + remote stock APIs.

---

## 9. Documentation Review

| Doc | Status |
|---|---|
| `ARCHITECTURE.md`, `MODULES.md`, `DEPENDENCY_GRAPH.md` | Consistent with implementation for the core pipeline (verified L1 contract, stage names, IPC). |
| `CURRENT_STATE.md`, `ROADMAP_STATUS.md`, `TASK_QUEUE.md` | **Stale** — reflect TASK-039 as in-flight per handoff; must be updated to TASK-040 audit complete. |
| `SESSION_LOG.md` | Current through Session 037; Session 038 (this audit) to be appended. |
| `OKF_ARCHITECTURE.md`, `OKF_REGISTRY_SPEC.md` | **Drift (D4)** — describe `audio/` audio pipeline and `music-bed` skill that do not exist. |
| `docs/DEVELOPER_HANDBOOK.md`, `docs/RELEASE_HISTORY.md` | Untracked additions; consistent with implementation (handbook documents `docshort-renderer`). |

---

## 10. Pipeline Health Score: **7.5 / 10**

Prompt -> MP4 works for narration-driven documentaries. Deductions: music (L3) is a headline PRD feature with zero upstream implementation; E2E verification is manual, not a golden test; kokoro dependency blocks one test file.

## 11. Release Readiness Score: **6.0 / 10**

Not release-ready. Blockers: 36 pre-existing Python test failures; 5 ruff D104 errors (D1); music gap (functional); no telemetry (D3); docs drift (D4).

---

## 12. Module Readiness Table

| Module | Readiness | Evidence |
|---|---|---|
| `cli/` | ✅ Ready | `generate` subcommand, exit codes 0/1/2/3/130. |
| `workflow/` (engine, narration) | ✅ Ready | 3 stages, checkpoint/resume, narration synthesis wired. |
| `ai_director/` | ✅ Ready | Deterministic ids (L4), plan->timeline chain. |
| `script_generator/` | ✅ Ready | LLM providers, `narration_asset_id`. |
| `timeline_generator/` | ✅ Ready (music producer missing) | Narration/SFX clips; music referenced in types only. |
| `timeline/` (models/serializer/events) | ✅ Ready | AITL serializer, NarrationClip/MusicClip/SFXClip models. |
| `assets/` | 🟡 Partial | Sources for photo/video; **no music source**; 3 TODO markers; resolver shortcuts documented. |
| `narration/` | ✅ Ready | Generator + KokoroProvider, tested. |
| `renderer/` (providers, ipc, process) | ✅ Ready | L1 contract fixed. |
| `config/` | 🟡 Partial | **Dead sections (D2)**. |
| `validate/` | ✅ Ready | Stage validators + rules. |
| `cache/` | 🟡 Partial | Key model only; `cache.*` config dead; resolver TODO(TASK-008). |
| Rust `renderer-*` crates | ✅ Ready | 51 test binaries green; music/duck support proven. |
| `audio/`, `director/`, `script/`, `tts/` stubs | 🔴 Dead | 0-byte packages; delete or implement (D1). |
| Telemetry | 🔴 Missing | Not found in repository (D3). |

---

## 13. Integration Matrix

| Integration | Status | Notes |
|---|---|---|
| CLI -> WorkflowEngine | ✅ | generate.py:44-53. |
| Workflow -> AI Director | ✅ | director_result -> timeline plans. |
| Director -> narration ids -> workflow synthesis | ✅ | Same `narration_asset_id` derivation (L4). |
| Workflow -> AssetManager | ✅ | `_resolve_timeline_assets` (engine.py:1270); `asset_type` uses `.value` (Session 037 fix). |
| Workflow -> AITL serializer | ✅ | `aitl_timeline_to_dict` (engine.py:1203). |
| Python -> Rust renderer | ✅ | stdin JSON, `--render`, bin name match (L1). |
| Rust audio pipeline -> MP4 | ✅ | Real h264+aac output verified (Session 036). |
| Music upstream -> renderer | ❌ | Renderer supports; nothing feeds it (L3). |
| Config -> pipeline | 🟡 | Only renderer timeout/flag consumed; rest dead (D2). |

---

## 14. Critical Blockers (must be resolved before any release)

1. **36 pre-existing Python test failures** (5 test_generate_cli + 29 test_provider_plugin_registration + 2 test_timeline_events). Verified this session. A release with a red suite is not a release.
2. **5 ruff D104 errors** on committed empty stub packages (D1). Full-suite `ruff check src/docshort` fails; previous "ruff clean" claims were per-file runs that missed the stubs.
3. **Music gap (L3)** — functional blocker for the PRD headline feature, not just test debt.
4. **Docs drift (D4)** — OKF docs describe non-existent modules; CURRENT_STATE/ROADMAP_STATUS/TASK_QUEUE stale.

## 15. Prioritized Improvements

### High
- H1: TASK-041 — music source + `MusicClip` producer (close L3). Renderer side ready; upstream is the gap.
- H2: Fix 36 pre-existing Python test failures (root-cause, not skip).
- H3: Remove or populate stub packages; fix D104 (ruff full-suite must pass).

### Medium
- M1: Wire or delete dead config sections (`render.*`, `cache.*`, `ai.api_endpoint`, `assets.search.*`, `project.output_dir`).
- M2: Golden E2E test `prompt -> real kokoro -> real image -> MP4 -> ffprobe assert`.
- M3: Sync OKF docs + CURRENT_STATE/ROADMAP_STATUS/TASK_QUEUE.

### Low
- L1: Telemetry subsystem (D3).
- L2: Resolve assets/resolver.py TODOs (278, 296, 352) — cache module integration (TASK-008).
- L3: CI gate for renderer benchmarks.

## 16. Technical Debt Ranking

| Rank | Debt | Where | Cost |
|---|---|---|---|
| 1 | 36 failing tests (3 files) | test_generate_cli, test_provider_plugin_registration, test_timeline_events | High (release blocker) |
| 2 | Empty stub packages + D104 | audio/, director/, script/, tts/ | Low (delete) |
| 3 | Dead config sections | config/defaults.yaml, models.py | Low (delete or wire) |
| 4 | Resolver TODOs | assets/resolver.py:278,296,352 | Low-Medium |
| 5 | kokoro test ignored | test_narration_kokoro_provider.py | Low (env dep) |
| 6 | 11 `ponytail:`-documented shortcuts | search service, sources, resolver | Accepted, tracked |

---

## 17. Strengths

- Real end-to-end pipeline proven: prompt -> MP4 with narration audio (verified MP4 h264+aac, Session 036; all gates re-verified this session).
- TASK-039 L1/L2/L4 closed correctly with root-cause fixes, not mocks.
- Deterministic rendering achieved and stress-verified (duck.rs fix, 18/18 loops).
- Checkpoint/resume + cancellation preserved while adding narration synthesis (no new stage — architecture kept stable).
- Rust layer is high quality: 51 green test binaries, clippy clean, fmt clean, zero unsafe, FFmpeg-subprocess isolation per ADR-004.
- 11 deliberate `ponytail:` markers document every shortcut with its ceiling and upgrade path (ADR-005 convention honored).

## 18. Weaknesses

- Music — the single biggest functional gap — has zero upstream implementation.
- 36 pre-existing failures mean the Python suite has never been fully green.
- Full-suite ruff was not part of the gate (stubs slipped through).
- Dead config surface and stub packages indicate scaffolding that was never cleaned up (YAGNI violations).
- No telemetry; observability story incomplete for a "production-ready" claim.

## 19. Risks

- **Music task scope creep**: a music API provider adds network dependency and licensing questions; a bundled-asset approach keeps the pipeline offline but needs licensing care. Decide deliberately in TASK-041.
- **kokoro availability**: runtime requires kokoro TTS; absence fails loudly (good) but the dev environment cannot run it — E2E verification depends on a machine with kokoro installed.
- **Test-debt root causes may be deep**: 29 plugin-registration failures suggest a systemic change in provider lifecycle that needs care, not skips.

---

## 20. Required Changes (Blocking)

1. Resolve the 36 pre-existing Python test failures (root cause, not `xfail`/skip).
2. Fix full-suite ruff: delete or populate `audio/`, `director/`, `script/`, `tts/` stubs (D104).
3. Close L3 with a real music source + producer (TASK-041) before claiming PRD completeness.
4. Sync stale docs (CURRENT_STATE, ROADMAP_STATUS, TASK_QUEUE, OKF docs).

## 21. Recommended Improvements

- Add the golden E2E test (M2) before release.
- Delete dead config sections (M1) in TASK-042.
- Decide telemetry scope (L1) for TASK-043.

---

## 22. Quality Gate Summary (verified this session)

| Gate | Result |
|---|---|
| `pytest src/tests -q --ignore=src/tests/test_narration_kokoro_provider.py` | 9348 passed, **36 failed** (pre-existing), 1 skipped |
| `cargo test --workspace` | 51 test binaries PASS, 1 EMPTY (ignored-only), 0 failures, 0 errors |
| `cargo fmt --check` | Clean |
| `cargo clippy --workspace --all-targets` | 0 warnings/errors |
| `ruff check src/docshort` | **5 errors (D104)** — empty stub packages |
| `ruff format --check src/docshort` | 202 files already formatted, clean |

## 23. Review Scores

| Score | Value |
|---|---|
| Architecture Health | 8.0 / 10 |
| Pipeline Health | 7.5 / 10 |
| Release Readiness | 6.0 / 10 |

## 24. Final Verdict

**🟡 Approved with Conditions** — for the audit deliverable (TASK-040) and the recommendation to proceed with TASK-041.

The core architecture is sound and the L1/L2/L4 fixes are verified correct. TASK-041 (music) may start. The four blocking conditions in section 20 must be resolved before any release, with TASK-042/043 carrying the test-debt, ruff, config, and docs work.

## 25. Next Recommendation

**Start TASK-041: Music source + producer (close L3).**

Rationale (evidence-based): music is the only PRD headline feature with zero implementation; the Rust renderer already supports `MusicClip` + ducking with passing tests; the upstream gap is exactly bounded (a source + a producer + config). It is the highest-ROI next implementation.

Sequencing:
- **TASK-041** — music source (e.g. Pixabay music API or bundled licensed assets), `MusicClip` producer in `timeline_generator`, config knobs, integration tests, docs update.
- **TASK-042** — debt hardening: fix 36 Python failures, full-suite ruff gate (stubs), dead config cleanup, kokoro test dependency handling, docs sync.
- **TASK-043** — release hardening: golden E2E test, telemetry decision, benchmark CI gate, release workflow verification, final release readiness audit.
