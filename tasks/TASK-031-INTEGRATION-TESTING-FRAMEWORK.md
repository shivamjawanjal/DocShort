# TASK-031 v1.0: Integration Testing Framework — Engineering Specification

**Document Version**: 1.0  
**Created**: 2026-07-29  
**Status**: Draft Specification  
**Architecture Compliance**: ADR-003 (module boundaries), ADR-004 (FFmpeg subprocess model)  

---

## Revision History

| Version | Date | Status | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-07-29 | Draft | Initial specification |

---

## 1. Purpose

TASK-031 exists for one reason: **the IPC contract between Python and Rust is defined twice, in two languages, with no shared validation, and the definitions have already diverged.**

Specifically, `IpcRequestOptions` in Python (`src/docshort/renderer/ipc/messages.py`) and `RequestOptions` in Rust (`renderer/crates/renderer-core/src/config.rs`) use different field names for the same data:

| Concept | Python field | Rust field | Status |
|---------|-------------|------------|--------|
| Resolution width | `resolution_width` | `resolution.width` (nested) | **MISMATCH** |
| Resolution height | `resolution_height` | `resolution.height` (nested) | **MISMATCH** |
| FPS | `fps` | `fps` | ✅ Match |
| Video codec | `video_codec` | `video_codec` | ✅ Match |
| Audio codec | `audio_codec` | `audio_codec` | ✅ Match |
| Quality | `quality` | `quality` | ✅ Match |
| Threads | `threads` | `threads` | ✅ Match |

The Python serializer produces `{"resolution_width": 1920, "resolution_height": 1080}` but the Rust deserializer expects `{"resolution": {"width": 1920, "height": 1080}}`. This means the Python→Rust IPC path is **currently broken** for resolution overrides. This is the critical defect TASK-031 must fix.

Beyond this defect, the existing integration test coverage is **already extensive** (5000+ Python integration test lines, ~3500 Rust tests including cross-crate tests). TASK-031 is **not** a blank-sheet integration test framework — it is a targeted effort to:

1. Fix the IPC contract mismatch
2. Add a shared IPC schema so mismatches cannot recur
3. Add cross-language IPC contract tests
4. Add the few genuinely missing integration seams

---

## 2. Scope

### 2.1 In Scope

| Item | Rationale |
|------|-----------|
| IPC contract schema file (JSON Schema) | Both sides need one source of truth for the wire format |
| Fix Python `IpcRequestOptions` field names | Currently broken for resolution fields |
| Cross-language IPC contract test | Validates Python ↔ Rust message format compatibility |
| IPC progress stage enumeration alignment | Python `RendererStage` and Rust `Stage` must match |
| Full Python pipeline seam test (Workflow → AI Director → generators) | Currently mocked, no real-combination test |
| IPC error propagation seam test | Error messages must survive the Python↔Rust boundary |
| IPC progress reporting seam test | Progress lines must be parseable by both sides |
| Documentation of IPC wire format | Single source of truth |

### 2.2 Out of Scope

| Item | Rationale |
|------|-----------|
| New Python unit tests for existing modules | Already covered (121 test files) |
| New Rust unit tests for existing crates | Already covered (~3500 tests) |
| New Rust integration tests for existing crates | Already covered (cross-crate tests in renderer-cli) |
| Full end-to-end test with real LLM providers | Requires API keys, not suitable for CI |
| Real media file generation | Covered by Rust golden tests |
| Performance benchmarks | Covered by existing criterion benchmarks |
| CI pipeline changes | Not an integration testing concern |
| UI/E2E tests | No UI exists for the library |
| New test framework or harness | pytest + cargo test already sufficient |
| Plugin system integration tests | Plugin tests already cover this |
| Template system integration tests | Template tests already cover this |

---

## 3. Current Repository Analysis

### 3.1 Existing Integration Tests

All paths are relative to repository root.

**Python (D:\DocShort.v1\src\tests\):**

| File | Lines | Coverage |
|------|-------|----------|
| `test_integration_pipeline.py` | 1,130 | Timeline Generator full pipeline: planning data → validated Timeline. Tests TimelineBuilder, ValidationAdapter, validate_plan, serialization, determinism |
| `test_cache_generator_integration.py` | 2,133 | Cache × 3 generators (ScriptGenerator, ScenePlanner, TimelineGenerator). Hit/miss, eviction, TTL, deep copy, namespace isolation |
| `test_renderer_integration.py` | 1,361 | Python→Rust bridge: RendererManager → RustRendererProvider → IpcClient → RendererProcess. Subprocess mocked. Covers render, validate, inspect, progress, cancel, timeout, restart/recovery |
| `test_timeline_integration.py` | 639 | TimelineEngine × ProjectManager. Create/open/save/close with persistence, CLI commands, events |
| `test_asset_integration.py` | 1,162 | CLI × AssetManager × ProjectManager × ConfigManager. Full lifecycle, state machine, checksum |
| `test_validate_pipeline.py` | 249 | ValidationPipeline construction and execution |
| `test_validate_milestone2.py` | 1,313 | Milestone 2 validation stages (Workflow, Script, Scene, Timeline, Narration) |
| `test_validate_milestone3.py` | 1,195 | Milestone 3 validation stages (Asset, Renderer, CrossReference, Export) |
| `test_validate_milestone4.py` | 1,877 | Milestone 4: summary statistics, determinism, end-to-end, large document |
| `test_validate_comprehensive.py` | 1,616 | Cross-cutting: forbidden imports, exception chaining, determinism, public API |
| `test_determinism.py` | 2,084 | Determinism verification for every component |
| `test_production_hardening.py` | 3,850 | Stress, stability, recovery, performance, logging audit |
| `test_error_cases.py` | 629 | Error propagation for every public component |
| `test_architecture_compliance.py` | 297 | AST-based forbidden patterns |
| `test_workflow/test_workflow.py` | 4,262 | WorkflowEngine: execute, resume, checkpoint, cancel, progress, determinism |
| `test_workflow/test_workflow_production.py` | 2,000 | Production hardening: stress, determinism, API stability, architecture |
| 6 AI Director test classes | 3,534 | Director pipeline orchestration |
| 6 Script Generator test files | ~2,000 | Script generation, models, providers, validation |
| 8 Scene Planner test files | ~3,000 | Scene planning, models, providers, validation |
| 6 Narration test files | ~2,000 | Narration generation, builders, providers |
| 12 Renderer test files | ~5,000 | Renderer models, IPC, process, providers, exceptions |
| 12 Template test files | ~3,000 | Template system |
| 8 Plugin test files | ~3,000 | Plugin system |
| 9 Validate test files | ~7,000 | AITL validation suite |
| **Total Python tests** | **121 files, ~50,000+ lines** | |

**Rust (D:\DocShort.v1\renderer\):**

| Crate | Test count | Cross-crate tests? |
|-------|-----------|-------------------|
| renderer-motion | 730 | No |
| renderer-audio | 386 | No |
| renderer-effects | 336 | No |
| renderer-compositor | 308 | No |
| renderer-exporter | 263 | `tests/exporter_pipeline_tests.rs` (exporter + encoder) |
| renderer-camera | 258 | No |
| renderer-image | 253 | No |
| renderer-encoder | 250 | `tests/pipeline_tests.rs` (video + audio + mux) |
| renderer-subtitle | 216 | No |
| renderer-timeline | 212 | No |
| renderer-cli | 146 | `tests/basic_pipeline.rs` (core + timeline), `tests/pipeline_integration.rs` (core + timeline + IPC), `tests/exporter_pipeline.rs` (core + exporter) |
| renderer-core | 145 | IPC round-trips, deterministic JSON |
| **Total** | **~3,500** | 4 cross-crate test files |

### 3.2 Existing IPC Tests

**Python side:**
- `test_ipc_client.py` (199 lines) — Tests `IpcClient` construction, `send_request()` with mock subprocess
- `test_ipc_messages.py` — Tests message dataclass construction
- `test_ipc_parser.py` — Tests `IpcParser` stdout parsing
- `test_ipc_serializer.py` (208 lines) — Tests deterministic JSON serialization

**Rust side:**
- `renderer-core/src/ipc.rs` (lines 123-338) — Tests `read_request`, `write_success_and_exit`, `write_error_and_exit`, `write_progress` round-trips
- `renderer-cli/tests/pipeline_integration.rs` (lines 354-436) — IPC protocol integration tests

**Neither side validates against the other.** Python tests use mock subprocess. Rust tests use mock stdin. No shared schema.

### 3.3 Identified Defect: IPC Resolution Field Mismatch

**Python** (`src/docshort/renderer/ipc/messages.py`, `IpcRequestOptions`):
```python
resolution_width: int | None = None
resolution_height: int | None = None
```

Serializes to: `{"resolution_width": 1920, "resolution_height": 1080}`

**Rust** (`renderer/crates/renderer-core/src/config.rs`, `RequestOptions`):
```rust
pub resolution: Option<Resolution>,
// Resolution { width: u32, height: u32 }
```

Deserializes from: `{"resolution": {"width": 1920, "height": 1080}}`

**Effect:** Any IPC request with resolution options is silently corrupted. The Rust side will not parse `resolution_width`/`resolution_height` and will use default resolution instead.

---

## 4. Gap Analysis

Only four genuine gaps exist. All others are either already covered or would duplicate existing work.

### Gap 1 — IPC Contract Mismatch (CRITICAL)
Python and Rust define the same IPC protocol in two places with no shared schema. The resolution field naming has already diverged. See §3.3.

**Fix:** Align Python field names to match Rust format, then define a shared JSON Schema.

### Gap 2 — No Cross-Language IPC Contract Test (HIGH)
Python and Rust test IPC independently. No test validates that a Python-serialized request is parseable by Rust, or that a Rust-serialized response is parseable by Python.

**Fix:** One test that serializes an `IpcRequest` on the Python side, writes it to a file, and has the Rust side parse it (or vice versa via a golden JSON fixture).

### Gap 3 — No Full Python Pipeline Seam Test (MEDIUM)
The Workflow Engine and AI Director mock downstream generators. Individual generators are tested standalone. No test exercises the real pipe: `WorkflowEngine → AIDirector → ScriptGenerator → ScenePlanner → TimelineGenerator` with all components real (providers still mocked at LLM API level).

**Existing coverage that nearly covers this:**
- `test_workflow/test_workflow.py` tests `WorkflowEngine.execute()` — but mocks the `ai_director`
- `test_ai_director.py` tests `AIDirector.generate()` — but mocks `script_generator`, `scene_planner`, `timeline_generator`
- `test_cache_generator_integration.py` tests generators with cache — but uses mock providers

**What's actually missing:** A test that creates real `ScriptGenerator`, `ScenePlanner`, and `TimelineGenerator` instances (with mocked LLM providers) and passes them through `AIDirector` then `WorkflowEngine`. This is a simple wiring test — no new logic, just connecting real objects.

### Gap 4 — IPC Progress Stage Enum Divergence Risk (MEDIUM)
Python defines `RendererStage` in `renderer/models.py`. Rust defines `Stage` in `renderer-core/src/progress.rs`. These enums define the same concept but are maintained separately.

Python `RendererStage` (from `src/docshort/renderer/models.py`, approx):
```
idle, parsing, scheduling, rendering, encoding, muxing, verifying, complete, error
```

Rust `Stage` (from `renderer-core/src/progress.rs`):
```
Parse, Assets, Schedule, Render, Encode, Mux, Verify, Export, Sidecar, Report
```

These have already diverged — Rust has `Export`, `Sidecar`, `Report`, `Assets` which Python doesn't list, and Python has `idle`, `error` which Rust doesn't.

**Fix:** No action now (both sides handle unknown stages gracefully via progress reporting). But document the divergence and monitor.

---

## 5. Architecture

### 5.1 Python Pipeline (Existing)

```
WorkflowRequest
    │
    ▼
WorkflowEngine
    │
    ▼
AIDirector
    │
    ├──► ScriptGenerator ──► ScriptGenerationResult
    │
    ├──► ScenePlanner ──► StoryPlanningResult
    │
    └──► TimelineGenerator ──► GenerationResult
    │
    ▼
DirectorResult ──► WorkflowResult
```

**Note:** Narration and Rendering stages exist as modules but are NOT wired into the AIDirector pipeline. They are separate paths. The AIDirector currently orchestrates only Script → Scene → Timeline. This is correct per the architecture — rendering is a separate step triggered after AI generation completes.

### 5.2 Rust Pipeline (Existing)

```
stdin JSON (Request)
    │
    ▼
Parse AITL ──► Validate ──► Assets ──► Schedule
    │
    ▼
Export ──► Encode (video + audio) ──► Mux ──► Verify
    │
    ▼
Sidecar ──► Report
    │
    ▼
stdout JSON (SuccessResult | ErrorResult)
    │
    ▼
Progress lines written to stdout during execution
```

### 5.3 Cross-Language Bridge (Existing)

```
Python: RendererManager
    │
    ▼
Python: RustRendererProvider
    │
    ▼
Python: IpcClient ──► builds Request JSON
    │
    ▼
subprocess.stdin ──► Rust binary stdin
    │
    ▼
Rust: ipc::read_request() ──► parse Request JSON
    │
    ▼
Rust: run pipeline (Parse → ... → Report)
    │
    ▼
Rust: ipc::write_progress() ──► stdout JSON lines
    │
    ▼
Rust: ipc::write_result() ──► stdout final JSON line
    │
    ▼
Python: IpcParser ──► parse stdout lines
    │
    ▼
Python: progress callbacks + final result
```

### 5.4 TASK-031 Additions (New)

**IPC Contract Schema** (new file, shared):
```
docs/ipc-schema.json
    ↑
    ├── Python validates against it in IPC serializer/parser
    └── Rust validates against it in ipc.rs (optional at runtime, required in tests)
```

**Cross-language IPC test** (new):
```
IPC Contract Test:
    Golden JSON request file
        │
        ├── Python: deserialize → verify field types
        │
        └── Rust: deserialize → verify field types
```

**Full Python pipeline seam test** (new, 1 file):
```
test_full_pipeline_seam.py:
    WorkflowEngine.execute()
    with real AIDirector, real ScriptGenerator, real ScenePlanner, real TimelineGenerator
    (LLM providers mocked at API level)
```

---

## 6. Milestones

### Milestone 1 — IPC Contract Alignment

**Purpose:** Fix the critical resolution field mismatch and prevent recurrence.

**Deliverables:**
- Fix Python `IpcRequestOptions.resolution_width`/`resolution_height` → `IpcRequestOptions.resolution` (nested dict or typed dataclass matching Rust `Resolution`)
- Fix Python IPC serializer to produce `{"resolution": {"width": ..., "height": ...}}`
- Fix Python IPC parser to handle Rust's error response format if needed
- Fix all Python test fixtures that construct `IpcRequestOptions` with the old field names
- Verify the fix with a cross-language IPC contract test (see M2)

**Acceptance Criteria:**
1. Python serializer produces `{"resolution": {"width": 1920, "height": 1080}}` instead of `{"resolution_width": 1920, "resolution_height": 1080}`
2. All existing `test_ipc_*.py` tests pass with updated field names
3. All existing `test_renderer_*.py` tests pass with updated field names
4. `ruff` clean, `mypy --strict` clean on modified files

**Dependencies:** None

**Estimated Effort:** 0.5 day

---

### Milestone 2 — IPC Contract Schema + Cross-Language Test

**Purpose:** Create a single source of truth for the IPC wire format.

**Deliverables:**
- `docs/ipc-schema.json` — JSON Schema for the IPC protocol (request, progress, success result, error result)
- Python test validates IPC messages against schema
- Rust test validates IPC messages against schema (load and validate at test time)
- Cross-language contract test: golden JSON request fixture that both Python and Rust can parse
- Cross-language contract test: golden JSON response fixture that both sides can parse

**Acceptance Criteria:**
1. JSON Schema file covers all 4 message types: Request, Progress, SuccessResult, ErrorResult
2. Python `test_ipc_schema_contract.py` passes (validates golden fixtures against schema)
3. Rust `tests/ipc_schema_contract.rs` passes (validates golden fixtures against schema)
4. `ruff` clean, `cargo clippy -D warnings` clean on new files

**Dependencies:** M1

**Estimated Effort:** 1 day

---

### Milestone 3 — Full Python Pipeline Seam Test

**Purpose:** Verify the wiring between WorkflowEngine → AIDirector → generators is correct with all components real (providers still mocked).

**Deliverables:**
- `src/tests/test_pipeline_seam.py` — one test file, approximately 200-300 lines
- Tests `WorkflowEngine.execute()` with a real `AIDirector` (and real generators inside)
- LLM providers are mocked at the provider protocol boundary (existing `MagicMock` pattern)
- Covers: successful full pipeline, error propagation, cancellation propagation, determinism

**Acceptance Criteria:**
1. Test passes with all generators real (not mocked)
2. Existing configuration/cache wiring is exercised
3. Same provider mock can be shared across all 3 generators
4. Determinism holds (same request → same result across 10 runs)
5. Error in any stage propagates correctly through the full pipeline
6. `ruff` clean, `mypy --strict` clean

**Dependencies:** None (no code changes needed — only new test file)

**Estimated Effort:** 0.5 day

---

### Milestone 4 (Deferred) — IPC Progress Stage Enum Alignment

**Purpose:** Align Python `RendererStage` and Rust `Stage` enums.

**Status:** **DEFERRED** — not actionable right now. Both sides handle unknown stages gracefully. The progress protocol is string-based and tolerant. Revisit when either side adds a new stage that the other side needs to handle semantically (e.g., progress bar display).

**Acceptance Criteria (future):**
1. Python `RendererStage` and Rust `Stage` enums share the same variant names
2. Both sides handle all variants
3. Test validates round-trip of every stage value

**Dependencies:** None (documentation only)

**Estimated Effort:** 0 days (deferred)

---

## 7. Directory Structure

Only new/modified files are listed. No existing files are overwritten.

```
docs/
  ipc-schema.json                          [NEW] IPC JSON Schema (M2)

src/docshort/renderer/ipc/
  messages.py                              [MODIFY] Fix resolution fields (M1)
  serializer.py                            [VERIFY] Ensure new field format works

src/tests/
  test_ipc_schema_contract.py              [NEW] IPC schema validation + cross-language test (M2)
  test_pipeline_seam.py                    [NEW] Full Python pipeline seam test (M3)

tests/                                     (renderer/tests/ root — in renderer workspace)
  NOT APPLICABLE — Rust tests are crate-local

renderer/crates/renderer-core/src/
  config.rs                                [NO CHANGE] Already correct — the Rust side is the reference
  ipc.rs                                   [VERIFY] No change needed

renderer/crates/renderer-cli/tests/
  ipc_schema_contract.rs                   [NEW] Rust-side IPC schema validation test (M2)
```

Total new files: 4 (1 schema, 2 test files, 1 Rust test)
Total modified files: 1 (messages.py)

---

## 8. Public APIs

### 8.1 IPC Schema File

**File:** `docs/ipc-schema.json`

A single JSON Schema (draft-07) defining 4 message types:

1. **Request** — `{"input_path": "...", "output_path": "...", "options": {...}}`
2. **Progress** — `{"stage": "...", "current": N, "total": N}`
3. **SuccessResult** — `{"success": true, "output_path": "...", "duration_seconds": N, "total_frames": N, "metadata": {...}}`
4. **ErrorResult** — `{"success": false, "error": {"message": "...", "stage": "...", "cause": "..."}}`

This file is the **single source of truth** for the IPC wire format. Python and Rust tests validate against it. The schema file is READ ONLY — it documents the contract, it is not imported at runtime (no schema validation dependency in production).

### 8.2 No New Runtime Dependencies

- No `jsonschema` Python package. Schema validation is test-only using Python's built-in `json` module + structural assertions.
- No `jsonschema` Rust crate. Schema validation is test-only using structural assertions against the JSON Schema file.
- The most `ponytail:` way to validate: load the golden JSON, parse it on both sides, assert field presence and types match the schema.

---

## 9. Testing Strategy

### 9.1 Unit Tests (Existing)
- No new unit tests. All modules have comprehensive unit coverage.

### 9.2 Integration Tests (New)
| Test | File | Type | What it covers |
|------|------|------|----------------|
| IPC schema contract (Python) | `test_ipc_schema_contract.py` | Golden fixture | Python can parse and serialize every IPC message type per schema |
| IPC schema contract (Rust) | `ipc_schema_contract.rs` | Golden fixture | Rust can parse and serialize every IPC message type per schema |
| Full pipeline seam | `test_pipeline_seam.py` | Wiring | WorkflowEngine → AIDirector → generators all real |

### 9.3 Cross-Module Tests
Covered by `test_pipeline_seam.py` — exercises WorkflowEngine → AIDirector → ScriptGenerator → ScenePlanner → TimelineGenerator with real objects.

### 9.4 Cross-Language Tests
Covered by the IPC schema contract tests:
- Python serializes a `IpcRequest` to JSON → assert it matches schema → Rust deserializes equivalent JSON (tested independently via golden fixture)
- Rust serializes a `SuccessResult` to JSON → assert it matches schema → Python deserializes equivalent JSON (tested independently via golden fixture)

### 9.5 End-to-End Tests
Not in scope (see §2.2). The cross-language IPC contract test is the closest approximation — it validates the wire format without requiring a running subprocess.

### 9.6 Performance Tests
Not in scope. Existing criterion benchmarks cover performance.

### 9.7 Stress Tests
Not in scope. Existing `test_production_hardening.py`, `renderer-exporter/tests/stress_tests.rs` cover stress.

### 9.8 Recovery Tests
Not in scope. Existing `test_renderer_integration.py` (WI-7 restart/recovery), `test_workflow` (checkpoint resume) cover recovery.

### 9.9 Failure Tests
Covered by `test_pipeline_seam.py` — error propagation through the full pipeline.

### 9.10 Determinism Tests
Covered by `test_pipeline_seam.py` — 10 runs, identical output.

---

## 10. Quality Gates

| Gate | M1 | M2 | M3 |
|------|----|----|----|
| `ruff` (Python) | ✅ | ✅ | ✅ |
| `mypy --strict` (Python) | ✅ | ✅ | ✅ |
| All existing pytest tests | ✅ | ✅ | ✅ |
| `cargo fmt --all -- --check` | — | ✅ | — |
| `cargo clippy --workspace --all-targets -- -D warnings` | — | ✅ | — |
| All existing cargo tests | — | ✅ | — |
| New IPC schema tests pass | — | ✅ | — |
| New pipeline seam test passes | — | — | ✅ |
| No regression in existing test counts | ✅ | ✅ | ✅ |

No coverage or benchmark expectations — all existing thresholds already met.

---

## 11. Architecture Rules

### Explicitly Forbidden

1. **No duplicate IPC message definitions.** After M1, Python `IpcRequestOptions` and Rust `RequestOptions` must use the same field structure. The `docs/ipc-schema.json` is the single source of truth.

2. **No new test framework.** pytest for Python, `#[test]` for Rust. No `pytest-asyncio`, no `proptest`, no `quickcheck`.

3. **No new runtime dependencies.** Schema validation is test-only and uses structural assertions (no `jsonschema` lib).

4. **No modification to Rust config.rs.** The Rust side is the reference for the correct field structure. Python aligns to Rust, not vice versa.

5. **No mock changes.** The pipeline seam test reuses the existing `MagicMock` pattern for LLM providers. No new mock infrastructure.

6. **No duplication of existing coverage.** Every test in TASK-031 must cover something not already covered by existing test files.

---

## 12. Dependency Graph

```
M1 (IPC Contract Alignment)
  └── (none)

M2 (IPC Schema + Cross-Language Tests)
  └── M1 (requires aligned IPC contract)

M3 (Pipeline Seam Test)
  └── (none — no code changes, only new test file)

M4 (Deferred — Stage Enum Alignment)
  └── M2 (for consistency)
```

The graph is acyclic with no circular dependencies.

```
M1 ──► M2
M3 (independent)
M4 (future, depends on M2)
```

---

## 13. Risk Analysis

### 13.1 Technical Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Python `IpcRequestOptions` has callers beyond the IPC module that use `resolution_width`/`resolution_height` | Low | Medium | Grep all callers before changing; add adapter if needed |
| Rust `RequestOptions` may also be wrong | Low | Low | Confirmed by reading `config.rs` — Rust uses nested `resolution` |
| Golden IPC fixture becomes stale | Medium | Low | Test validates fixture against schema; stale fixture = test failure |
| Pipeline seam test is flaky due to import ordering | Low | Low | Use `conftest.py` style fixtures; no module-level side effects |

### 13.2 Maintenance Risks

| Risk | Severity | Description |
|------|----------|-------------|
| IPC schema file drifts from actual implementation | Low | Tests catch drift — a violation is a test failure |
| New IPC message types not added to schema | Low | Engineering rule: all new IPC types must be documented in schema |
| Pipeline seam test becomes slow as generators grow | Low | Generators with mocked providers are fast (<100ms per test) |

### 13.3 CI Risks

| Risk | Severity | Description |
|------|----------|-------------|
| IPC golden fixture requires binary files | None | All fixtures are JSON text files, stored in git |
| Cross-language test requires Rust compilation in Python CI | None | Rust test is in the Rust workspace, Python test is in the Python workspace. They are independent. Cross-language verification is implicit — both sides parse the same JSON fixture file. |
| Pipeline seam test depends on importable modules | Low | All dependencies are internal; no network required |

### 13.4 Performance Risks

None. New tests add <10 files under 500 lines total.

---

## 14. Implementation Order

### Phase 1 (M1) — ~0.5 day

1. **Grep** all references to `resolution_width` and `resolution_height` in `src/docshort/renderer/`
2. **Modify** `IpcRequestOptions` in `messages.py`:
   - Remove `resolution_width: int | None = None`
   - Remove `resolution_height: int | None = None`  
   - Add `resolution: dict[str, int] | None = None` (or a frozen dataclass)
3. **Update** `IpcRequestOptions.to_dict()` to serialize `resolution` as `{"width": N, "height": N}`
4. **Update** all test fixtures that construct `IpcRequestOptions` with old field names
5. **Run** `ruff`, `mypy`, pytest — all must pass

### Phase 2 (M2) — ~1 day

1. **Create** `docs/ipc-schema.json` covering all 4 message types
2. **Create** Golden JSON fixtures (canonical request, progress, success, error)
3. **Create** `src/tests/test_ipc_schema_contract.py` — validate fixtures + round-trip
4. **Create** `renderer/crates/renderer-cli/tests/ipc_schema_contract.rs` — validate fixtures + round-trip
5. **Run** all quality gates

### Phase 3 (M3) — ~0.5 day

1. **Create** `src/tests/test_pipeline_seam.py` with:
   - Mock provider response data (reuse from `test_script_generator.py` et al.)
   - Real `ScriptGenerator(mock_provider)`, `ScenePlanner(mock_provider)`, `TimelineGenerator(mock_provider)`
   - Real `AIDirector(script_generator, scene_planner, timeline_generator)`
   - Real `WorkflowEngine(ai_director)`
   - Test: successful execute, error propagation, cancellation, determinism
2. **Run** all quality gates

---

## 15. Success Criteria

TASK-031 is **COMPLETE** when all of the following are true:

1. **IPC Contract Fixed:** Python `IpcRequestOptions` uses nested `resolution` field matching Rust `RequestOptions.resolution`. No `resolution_width`/`resolution_height` remain in the codebase.

2. **IPC Schema Documented:** `docs/ipc-schema.json` defines all 4 IPC message types.

3. **Cross-Language Contract Tested:** Both Python and Rust can parse golden IPC message fixtures and validate them against the schema.

4. **Full Pipeline Wiring Verified:** A test exists that executes `WorkflowEngine.execute()` with real `AIDirector`, real `ScriptGenerator`, real `ScenePlanner`, and real `TimelineGenerator` (providers mocked at API boundary).

5. **All Quality Gates Pass:**
   - `ruff` clean on all modified/new Python files
   - `mypy --strict` clean on all modified/new Python files
   - All existing pytest tests pass (no regressions)
   - `cargo fmt --all -- --check` clean
   - `cargo clippy --workspace --all-targets -- -D warnings` clean
   - All existing cargo tests pass (no regressions)
   - All new tests pass

6. **Zero New Dependencies:** No new Python packages, no new Rust crates, no new CI infrastructure.

---

## Appendix A — IPC Message Formats

### Request (Python → Rust stdin)

```json
{
  "input_path": "/path/to/project.aitl",
  "output_path": "/path/to/output.mp4",
  "options": {
    "fps": 30,
    "resolution": {"width": 1920, "height": 1080},
    "video_codec": "h264",
    "audio_codec": "aac",
    "quality": "high",
    "threads": 4
  }
}
```

### Progress (Rust → Python stdout, one per line)

```json
{"stage": "parse", "current": 0, "total": 1}
{"stage": "schedule", "current": 0, "total": 1}
{"stage": "encode", "current": 10, "total": 300}
```

### Success Result (Rust → Python stdout, final line)

```json
{
  "success": true,
  "output_path": "/path/to/output.mp4",
  "duration_seconds": 60.0,
  "total_frames": 1800,
  "metadata": {
    "schema": "Project.1",
    "scenes": 5,
    "video_codec": "h264",
    "container": "mp4",
    "warnings": []
  }
}
```

### Error Result (Rust → Python stdout, final line)

```json
{
  "success": false,
  "error": {
    "message": "Failed to parse AITL JSON: missing field `scenes`",
    "stage": "parse",
    "cause": "missing field `scenes` at line 1 column 100"
  }
}
```

---

## Appendix B — Existing Coverage Summary

| Module | Unit tests | Integration tests | Cross-language | Notes |
|--------|-----------|------------------|----------------|-------|
| Script Generator | ✅ Comprehensive | ✅ Cache integration | — | Providers mocked |
| Scene Planner | ✅ Comprehensive | ✅ Cache integration | — | Providers mocked |
| Timeline Generator | ✅ Comprehensive | ✅ Pipeline integration | — | |
| AI Director | ✅ Comprehensive | ✅ Workflow integration | — | Downstream generators mocked |
| Workflow Engine | ✅ Comprehensive | ✅ Production hardening | — | AI Director mocked |
| Narration | ✅ Comprehensive | — | — | |
| Renderer | ✅ Comprehensive | ✅ Python↔Rust bridge | 🟡 Mock only | Subprocess mocked |
| Exporter | ✅ Comprehensive | ✅ Rust pipeline | — | |
| Encoder | ✅ Comprehensive | ✅ Rust pipeline | — | |
| IPC | ✅ Comprehensive | ✅ Python + Rust | ❌ No cross-language | **This is the gap** |
| Cache | ✅ Comprehensive | ✅ Generator integration | — | |
| Config | ✅ Comprehensive | ✅ Asset integration | — | |
| CLI | ✅ Comprehensive | ✅ Asset integration | — | |
| Assets | ✅ Comprehensive | ✅ Full lifecycle | — | |
| Templates | ✅ Comprehensive | — | — | |
| Plugins | ✅ Comprehensive | — | — | |
| Validate | ✅ Comprehensive | ✅ Pipeline | — | |
| Timeline models | ✅ Comprehensive | ✅ Project integration | — | |

Legend: ✅ = covered, 🟡 = partially covered, ❌ = not covered, — = not applicable
