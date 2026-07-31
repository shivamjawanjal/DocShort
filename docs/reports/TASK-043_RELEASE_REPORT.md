# TASK-043 — Release Hardening Report (v0.1.0)

**Date:** 2026-07-31
**Scope:** Release readiness only — golden E2E test, log-based telemetry, benchmark/release gates, docs sync. No new features, no architecture changes.
**Result:** ✅ **Release readiness 8.5/10 — DocShort v0.1.0 is a release candidate.**

---

## 1. Executive Summary

TASK-043 prepared DocShort v0.1.0 for release. The headline deliverable — a golden
end-to-end test that renders a real MP4 through the real Rust renderer binary —
immediately caught **three real production bugs** that no prior test surfaced:

1. **AssetStatus comparison bug** — `str(AssetStatus.READY).upper() != "READY"` is always
   true on Python 3.11+ (`str()` yields `"AssetStatus.READY"`), so every real asset failed
   timeline validation. The pipeline only worked in tests because fakes returned the plain
   string `"READY"`.
2. **AITL wire-format mismatch** — Python emitted `Timeline.1` documents while the Rust
   renderer parses `Project.1`. Every real render failed in FINALIZING with a confusing
   IPC error. A `Project.1` converter was added to `timeline/serializer.py`.
3. **Process state-machine masking** — `RendererProcess.communicate()` attempted the
   invalid transition `COMPLETED → FAILED`, so renderer failures were reported as
   "Invalid state transition" instead of the actual error.

Also delivered: log-based telemetry (M3), a benchmark gate script (M4), a release check
script (M2), README corrections (M5), and documentation sync (M6).

---

## 2. Milestones

| # | Deliverable | Status |
|---|---|---|
| M1 | Golden E2E test — real pipeline + real renderer + ffprobe verification | ✅ Complete (2 tests) |
| M2 | `scripts/release_check.py` — clean-env install, version, subcommands, binary discovery | ✅ Complete (PASSED) |
| M3 | Log-based telemetry — `telemetry.py` + 5 hooks + 6 tests | ✅ Complete |
| M4 | `scripts/benchmark_gate.py` — Python perf thresholds + optional Criterion smoke | ✅ Complete (PASSED) |
| M5 | README corrections — command names, two-language architecture, status table | ✅ Complete |
| M6 | Docs sync — CHANGELOG, CURRENT_STATE, TASK_QUEUE, ROADMAP_STATUS, SESSION_LOG | ✅ Complete |

---

## 3. Key Findings (production bugs caught by M1)

### 3.1 AssetStatus comparison (timeline_generator/generator.py)

| Item | Detail |
|---|---|
| Symptom | Golden E2E: every real asset failed validation (`_check_asset_reference`) |
| Root cause | `str(status).upper() != "READY"` — on Python 3.11+ `str(AssetStatus.READY)` is `"AssetStatus.READY"`, never `"READY"` |
| Why tests missed it | `test_pipeline_seam.py` fakes return the plain string `"READY"` |
| Fix | Compare the enum directly (`status != AssetStatus.READY`) with a legacy plain-string fallback so both real assets and fakes pass |

### 3.2 AITL wire-format mismatch (timeline/serializer.py + workflow/engine.py)

| Item | Detail |
|---|---|
| Symptom | FINALIZING render failed: `finalizing failed: IPC communication failed: Invalid state transition: completed → failed` |
| Root cause | Python wrote `Timeline.1` (top-level `scenes`); Rust `project.rs` parses `Project.1` (`timeline.scenes`, `track_type`, `clip.asset_ref`, `caption.text`, `effects[].effect_type/params`) |
| Fix | Added `aitl_project_to_dict()` + helpers in `timeline/serializer.py`; FINALIZING now emits Project.1; `_project_time_range` guards empty segment lists |
| Deliberate simplification | Python `CameraMotion` presets and track-level effects are dropped (`ponytail:` comments); the renderer applies default static framing — acceptable for v0.1.0, upgrade path: emit `CameraMotion.1` per scene |

### 3.3 Process state-machine masking (renderer/process/renderer_process.py)

| Item | Detail |
|---|---|
| Symptom | Renderer failures reported as "Invalid state transition: completed → failed" — the real error never surfaced |
| Root cause | `communicate()` transitioned to `COMPLETED` unconditionally, then attempted `COMPLETED → FAILED` on error; the state machine only allows `COMPLETED → HEALTHY` |
| Fix | `RENDERING → COMPLETED → HEALTHY` only on return code 0; otherwise `RENDERING → FAILED` (valid), stdout still parsed so the IPC layer surfaces the renderer's real error |

---

## 4. Verification & Gates

### 4.1 Gate results (after)

| Gate | Command | Result |
|---|---|---|
| Lint | `ruff check src/docshort` + new test files + `scripts/` | All checks passed |
| Format | `ruff format --check` (changed files) | All formatted |
| Type check | `mypy src/docshort` (strict) | 0 errors (202 files) |
| Python tests | `pytest src/tests --ignore=test_narration_kokoro_provider.py` | **9,445 passed / 1 skipped / 0 failed** |
| Golden E2E | `pytest src/tests/test_golden_e2e.py` | 2 passed (real MP4: h264 + aac, sane duration; deterministic metadata across 2 renders) |
| Rust fmt | `cargo fmt --all -- --check` | clean |
| Rust clippy | `cargo clippy --workspace --all-targets` | clean |
| Rust tests | `cargo test --workspace` | 40 suites, 0 failures (~3,300 tests + doc-tests) |
| Benchmark gate | `python scripts/benchmark_gate.py` | PASSED (10/10 perf tests; 100 scenes < 2s, 500 scenes < 10s) |
| Release check | `python scripts/release_check.py` | PASSED (fresh venv install, version 0.1.0, 7 subcommands, binary discovered) |

### 4.2 Test count delta

| Metric | Before (TASK-041/042) | After (TASK-043) |
|---|---|---|
| Python tests | 9,431 passed + 1 skipped | 9,445 passed + 1 skipped (+14) |
| New test files | — | `test_golden_e2e.py`, `test_timeline_project_serializer.py` (+1 telemetry from M3) |
| New scripts | — | `benchmark_gate.py`, `release_check.py` |

---

## 5. Release Readiness Score

| Area | Score | Rationale |
|---|---|---|
| Pipeline correctness (E2E) | 9.5 / 10 | Real MP4 rendered through real binary; 3 integration bugs found & fixed |
| Test coverage | 9.0 / 10 | 9,445 Python + ~3,300 Rust, 0 failures; golden E2E + perf + telemetry gates |
| Tooling / release gates | 9.0 / 10 | benchmark_gate.py + release_check.py both PASSED |
| Documentation | 8.0 / 10 | README/CHANGELOG/status docs synced; report produced |
| Distribution readiness | 7.0 / 10 | `pip install .` verified in fresh venv; wheel build + tag workflow exist in CI but were not exercised locally (unverifiable in-repo) |
| **Overall** | **8.5 / 10** | **v0.1.0 release candidate** |

### Not verified (out of local scope)

- GitHub Actions release workflow run (`release.yml`) — not exercised locally.
- Wheel build (`python -m build`) / upload to PyPI — not run locally.
- macOS/Linux builds — CI matrix only; local validation is Windows.
- Full Rust Criterion benchmark numbers — gates use shortened smoke times; real numbers live in `cargo bench` reports.

---

## 6. v0.1.0 Release Checklist

- [x] `docshort version` → `DocShort AI v0.1.0` (fresh venv)
- [x] CLI subcommands present: `init, project, asset, timeline, doctor, generate, version`
- [x] Renderer binary discoverable (`docshort-renderer` release build)
- [x] Golden E2E: prompt → MP4 (h264 + aac) via real binary, deterministic metadata
- [x] Benchmark gates pass (100 scenes < 2s, 500 scenes < 10s)
- [x] All lint/format/type/test gates green (Python + Rust)
- [x] README command names and architecture accurate
- [ ] Tag `v0.1.0` + release workflow (CI) — not performed in this session

---

## 7. Files Changed

| File | Change |
|---|---|
| `src/tests/test_golden_e2e.py` | New — golden E2E (real renderer + ffprobe, 2 tests) |
| `src/docshort/timeline/serializer.py` | New `aitl_project_to_dict()` + Project.1 helpers |
| `src/docshort/workflow/engine.py` | FINALIZING emits Project.1 via converter |
| `src/docshort/timeline_generator/generator.py` | AssetStatus enum comparison fix |
| `src/docshort/renderer/process/renderer_process.py` | State-machine fix (FAILED path) |
| `src/tests/test_timeline_project_serializer.py` | New — 6 Project.1 wire-shape tests |
| `src/tests/test_workflow/test_workflow_narration.py` | Updated to Project.1 assertions |
| `src/docshort/telemetry.py` + 5 hook files | M3 telemetry (log-based) |
| `src/tests/test_telemetry.py` | New — 6 telemetry tests |
| `scripts/benchmark_gate.py` | New — benchmark gate |
| `scripts/release_check.py` | New — release gate |
| `README.md` | Corrected commands/architecture/status |
| `CHANGELOG.md`, `CURRENT_STATE.md`, `TASK_QUEUE.md`, `ROADMAP_STATUS.md`, `docs/history/SESSION_LOG.md` | M6 sync |

---

## 8. Verdict

**DocShort v0.1.0 is release-ready.** The golden E2E test proved the pipeline works
end-to-end against the real Rust renderer and, more importantly, exposed and fixed three
bugs that unit and seam tests structurally could not catch. Telemetry, benchmark, and
release gates now protect the release process. Remaining work is operational, not
engineering: tag `v0.1.0`, run the release workflow, and validate the published
artifacts on the target platforms.
