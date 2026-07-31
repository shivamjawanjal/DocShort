# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.1.0-rc1] — 2026-07-31

### Release Candidate 1 — DocShort v0.1.0

First release candidate of DocShort AI: **a topic prompt becomes a documentary-style short MP4 in one automated pass** — scripting, narration, visuals, captions, music, and rendering.

Full release notes: [docs/releases/v0.1.0-rc1.md](docs/releases/v0.1.0-rc1.md)

**Highlights**
- End-to-end pipeline: `docshort generate --prompt "..."` → MP4 (h264 + aac) via the Rust renderer
- Golden E2E test renders a real MP4 through the real binary and verifies it with ffprobe
- Log-based telemetry (`docshort.telemetry` logger), benchmark gate, release check scripts
- 9,445 Python tests + ~2,900 Rust tests, 0 failures; all lint/format/type gates clean

**Bug fixes since last internal release (0.58.0 / TASK-043)**
- AssetStatus comparison — real assets no longer fail timeline validation on Python 3.11+
- AITL wire format — FINALIZING now emits `Project.1` (matching the Rust renderer)
- Renderer process state machine — renderer failures now surface the real error

> Note: internal development changelog numbering (0.4.0–0.58.0, below) is historical; the public release version is **0.1.0**.

## [0.58.0] — 2026-07-31

### Added — TASK-043 — Release Hardening: Golden E2E Test, Telemetry, Benchmark & Release Gates

**Prepared DocShort v0.1.0 for release: a real end-to-end golden test that renders an actual MP4 through the Rust renderer binary, log-based telemetry, and two release gate scripts. The golden test immediately caught and fixed three real production bugs.**

- `src/tests/test_golden_e2e.py` — golden E2E: drives the full pipeline (AIDirector → ScriptGenerator → ScenePlanner → TimelineGenerator → WorkflowEngine → real Rust `docshort-renderer` binary) and verifies the output with `ffprobe` (h264 video + aac audio streams, sane duration) plus deterministic stream metadata across two identical renders. Skips cleanly when the binary or `ffprobe` is absent.
- **Bug fix — AssetStatus comparison** (`timeline_generator/generator.py`): `str(AssetStatus.READY).upper() != "READY"` was always true on Python 3.11+ (`"AssetStatus.READY"`); real assets failed `_check_asset_reference`. Now compares the enum directly, with a legacy plain-string fallback for test fakes.
- **Bug fix — AITL wire-format mismatch** (`timeline/serializer.py`, `workflow/engine.py`): Python emitted `Timeline.1` documents while the Rust renderer parses `Project.1`. Added `aitl_project_to_dict()` converter (`timeline` wrapper, `track_type`, `clip.asset_ref`, `caption.text`, `effects[].effect_type/params`, float time ranges) and switched FINALIZING to it. Camera-motion presets and track-level effects are dropped (`ponytail:` noted) — renderer applies default static framing.
- **Bug fix — process state machine** (`renderer/process/renderer_process.py`): `communicate()` reported renderer failures as a confusing "Invalid state transition: completed → failed"; it now transitions to FAILED (valid) on non-zero return codes so the real renderer error surfaces.
- `src/tests/test_timeline_project_serializer.py` — 6 tests pinning the Project.1 wire shape.
- `src/docshort/telemetry.py` — log-based telemetry: `emit_metric`, `timed_emit`, `track` (log line via `docshort.telemetry` logger with `extra={metric, value, unit, labels}`). Hooks in `workflow/engine.py` (workflow duration, cache hits/misses), `workflow/narration.py`, `timeline_generator/music_step.py`, `assets/resolver.py`, `renderer/renderer.py`. `src/tests/test_telemetry.py` (6 tests).
- `scripts/benchmark_gate.py` — runs `test_performance.py` thresholds (100 scenes < 2s, 500 scenes < 10s) plus optional shortened Rust Criterion smoke (`--rust`); exit code gates the release.
- `scripts/release_check.py` — fresh-venv `pip install`, `docshort version` == 0.1.0, expected subcommands present, `docshort-renderer` binary discoverable.
- Full suite: 9,445 passed / 1 skipped / 0 failed; ruff, mypy --strict clean on changed files.

## [0.57.0] — 2026-07-31

### Added — TASK-041 — Music Source + MusicClip Producer (L3 closed)

**Added documentary background music to the generation pipeline via the existing asset-search infrastructure (TASK-035/036/037), closing the last missing PRD feature.**

- `src/docshort/timeline_generator/music_step.py` — new M4 music step: `MusicSearchService` Protocol, `attach_music_plans()`, deterministic `music_asset_id(url)` (`music-<sha256(url)[:16]>`), per-scene search/registration with failure degradation (no music, logged warning), `_music_query()` scene-name heuristic (fallback `"ambient"`)
- `src/docshort/timeline_generator/generator.py` — optional `music_search_service:` constructor param; music step runs after validation; cache key includes music-active flag; asset references, scene preview, and track kinds include music
- `src/docshort/timeline_generator/track_allocator.py` — `_compute_audio_track_count()` allocates 2 audio tracks (Narration + Music) when a scene has both, fixing track-overlap
- `src/docshort/timeline_generator/segment_factory.py` — `_populate_audio_tracks()` places narration on track 0, music on track 1
- `src/docshort/cli/commands/generate.py` — `_create_music_search_service(cfg)` builds `AssetSearchService` + `FreesoundProviderAdapter` (deferred imports); env `FREESOUND_API_KEY` overrides config; disabled/keyless → narration-only
- `src/docshort/config/models.py` — `_StockSources.freesound` added; `provider_priority` default includes `freesound` before `ai_image`
- `src/tests/test_music_step.py` (11 tests), `src/tests/test_generator_music.py` (7 tests), `src/tests/test_pipeline_seam.py` (2 E2E music tests) — 20 new tests; `test_full_flow_multiple_managers` updated for discovery-order change
- Full suite: 9,431 passed / 1 skipped / 0 failed; ruff, mypy --strict, cargo fmt/clippy/test all clean

## [0.56.0] — 2026-07-31

### Added — TASK-038 M1 — Wire compositor into CLI pipeline

**Replaced black-frame placeholder in renderer-cli with actual compositor calls, producing per-scene colored visual output instead of solid black.**

- Added `renderer-compositor` dependency to `renderer-cli/Cargo.toml`
- Replaced `vec![0u8; frame_size]` with `FrameComposer::compose_with_background()` in `handle_render()`
- Added `scene_color()` helper — deterministic DJB2 hash of `scene_id` produces distinct colors per scene
- Removed unused `frame_size` variable
- Frame entries now use `entry.frame_index` and `entry.scene_id` from schedule data
- All 165 Rust tests pass (no regressions); all Python gates green

## [0.55.0] — 2026-07-31

### Added — TASK-037 — Multi-Provider Asset Expansion

**Extended the asset provider ecosystem with UnsplashProvider and PixabayProvider, normalized metadata across all providers, added health metrics tracking, and implemented automatic fallback from unhealthy providers.**

- `src/docshort/assets/sources/unsplash.py` — UnsplashAsset, UnsplashProvider with cache integration and `remote://` URIs
- `src/docshort/assets/sources/pixabay.py` — PixabayAsset, PixabayProvider with image+video search and `remote://` URIs
- `src/docshort/assets/search/unsplash_adapter.py` — UnsplashProviderAdapter (normalizes to AssetSearchResult)
- `src/docshort/assets/search/pixabay_adapter.py` — PixabayProviderAdapter (normalizes to AssetSearchResult)
- `src/docshort/assets/search/health.py` — ProviderHealthData, ProviderHealthTracker (thread-safe health metrics)
- `src/docshort/assets/providers/unsplash/plugin.toml` — plugin descriptor
- `src/docshort/assets/providers/pixabay/plugin.toml` — plugin descriptor
- 44 tests in `test_provider_expansion.py` covering: provider search, adapters, metadata normalization, health tracker, plugin discovery, provider fallback
- All quality gates pass: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` (90/90 across both test files)

## [0.54.0] — 2026-07-30

### Added — TASK-036 — Multi-Provider Asset Orchestration

**Implemented a multi-provider asset search orchestration layer that discovers providers through the plugin framework, searches concurrently, deduplicates, and ranks results deterministically.**

- `src/docshort/assets/search/` — new package with `models.py` (SearchQuery, AssetSearchResult, RankingConfig), `provider_protocol.py` (AssetProviderProtocol), `pexels_adapter.py` (PexelsProviderAdapter), `ranking_engine.py` (9-dimension deterministic scoring), `service.py` (AssetSearchService with ThreadPoolExecutor concurrency, dedup, cache, provider priority tiebreaker)
- `src/docshort/config/models.py` — added `AssetSearchConfig` with provider_priority, ranking_weights, max_workers, timeout_seconds, max_assets, cache_ttl_seconds; wired into `AssetConfig.search`
- 46 tests in `test_asset_search.py` covering: basic search, multi-provider, provider failure, duplicate removal, ranking, deterministic ordering, provider priority, cache, empty results, timeout, config reload, RankingConfig validation, provider discovery, SearchQuery/AssetSearchResult models
- All quality gates pass: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` (46/46)

## [0.53.0] — 2026-07-30

### Added — TASK-035 M2.1 — Asset Provider Plugin Registration

**Integrated PexelsProvider into the existing plugin framework so providers are discoverable through PluginManager/PluginRegistry with zero hardcoded provider construction.**

- `pexels.py` — `PexelsProvider.initialize()` signature changed: `api_key: str` → `api_key: str = ""` for lifecycle compatibility (PluginLoader calls `initialize()` with no args).
- `src/docshort/assets/providers/pexels/plugin.toml` — plugin descriptor (id=`pexels-provider`, capability=`asset_loader`, entry_point=`docshort.assets.sources.pexels:PexelsProvider`).
- 52 tests in `test_provider_plugin_registration.py` covering: auto-discovery, registration, duplicate prevention, lookup by capability/id, capability filtering, provider enumeration, load/enable/unload/reload lifecycle, full end-to-end flow, error handling, architecture boundary (no direct PexelsProvider construction through the pipeline).
- All quality gates pass on changed files: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` (52/52).

## [0.52.0] — 2026-07-30

### Added — TASK-034 — Renderer Integration into WorkflowEngine

**Wired the Renderer into the WorkflowEngine FINALIZING stage so the full pipeline (CLI → AIDirector → TimelineGenerator → Renderer → MP4) executes end-to-end.**

- `WorkflowResult.renderer_result` field — stores `RendererResult`, serialized in `to_dict`/`from_dict`, omitted when `None`.
- `WorkflowEngine.__init__` accepts optional `renderer` parameter; `renderer` property exposed.
- `_execute_finalizing` implemented — extracts `director_result.timeline_result.timeline`, serializes to AITL JSON via `aitl_timeline_to_dict()` + temp `.aitl.json` file, invokes `Renderer.render()`, returns `RendererResult`.
- FINALIZING stage in `execute()` and `resume()` passes `(director_result, self._renderer)` as dependencies.
- CLI `cmd_generate()` constructs `Renderer(RustRendererProvider())`, injects via `WorkflowEngine(renderer=renderer)`.
- CLI distinguishes renderer failures (exit code `ERROR_RENDERER = 3`) from pipeline failures (exit code 2) by checking `WorkflowExecutionError.stage == "finalizing"`.
- Temp AITL file cleaned up in `finally` block; output MP4 goes to `./exports/<project_id>.mp4`.
- Architecture boundary tests updated to reflect new renderer dependency — engine.py now allows lazy renderer imports inside `_execute_finalizing` and file I/O for the AITL bridge.
- 19 new focused tests + 587 total workflow tests passing.

### Changed

- Architecture boundary tests updated:
  - `TestArchitectureBoundaries::test_no_renderer_imports` — exempts engine.py (lazy import OK)
  - `TestArchitectureBoundariesM2::test_engine_no_renderer` — removed (superseded)
  - `TestM2ArchitectureAudit::test_engine_no_forbidden_imports` — removed `renderer`, `timeline` from forbidden list
  - `TestM3ArchitectureAudit::test_engine_no_top_level_rendering_imports` — renamed, checks only top-level imports
  - `TestM3ForbiddenImports::test_no_renderer_imports` — exempts engine.py
  - `TestM4ArchitectureCompliance::test_engine_no_ai_director_internal_imports` — removed `from docshort.renderer` from forbidden list
  - `TestM4ArchitectureCompliance::test_no_os_sys_file_operations` — allows file I/O inside `_execute_finalizing` only

## [0.49.0] — 2026-07-28

### Added — TASK-029 — FFmpeg Encoder Engine: Multi-Codec, Multi-Container, Validation & Integration Tests

**Complete rewrite of `renderer-encoder` with multi-codec video/audio encoding, multi-container muxing, codec/container validation, output probing, and 51 integration tests.**

- **New modules** (`renderer-encoder/src/`):
  - `codec.rs` — `VideoCodec` (H264/H265/VP9/AV1), `AudioCodec` (AAC/Opus), FFmpeg encoder names, CRF defaults/ranges, preset mapping (VP9→cpu-used, AV1→svtav1-params), `parse_video_codec()`, `parse_audio_codec()`
  - `container.rs` — `ContainerFormat` (MP4/MOV/WebM/GIF), extensions, MIME types, faststart flags, `parse_container_format()`, `container_from_extension()`
  - `config.rs` — `EncoderConfig`, `VideoEncodeConfig`, `AudioEncodeConfig`, `ContainerConfig` with codec-aware defaults and `validate()`
  - `validation.rs` — `validate_encoding_params()` (13 rules), `validate_codec_container_compat()` (full matrix), `validate_output()`, `OutputExpectation`

- **Rewritten modules**:
  - `video.rs` — `VideoConfig` with `codec`, `pixel_format`, `thread_count`, `movflags` fields; `VideoEncoder::new()` builds codec-specific FFmpeg args for all 4 codecs
  - `audio_enc.rs` — `AudioConfig` with `codec` field; `AudioEncoder::new()` builds codec-specific args for AAC/Opus
  - `muxer.rs` — all methods (`mux()`, `mux_with_size()`, `mux_video_only()`) take `ContainerFormat` parameter; applies container-specific flags (faststart for MP4/MOV, webm behavior for WebM)
  - `ffmpeg.rs` — `ProbeResult` struct, `probe_file()` (ffprobe wrapper), `find_ffprobe()`, `parse_probe_output()` with robust JSON parsing, `once_cell` path caching

- **Integration tests** (`renderer-encoder/tests/`):
  - `common/mod.rs` — shared test utilities (encode_test_video, encode_test_audio, require_video_encoder, require_audio_encoder)
  - `encode_video_tests.rs` — 14 tests (H.264, H.265, VP9, AV1, streaming, error handling)
  - `encode_audio_tests.rs` — 10 tests (AAC, Opus, streaming, error handling)
  - `mux_tests.rs` — 9 tests (MP4/MOV/WebM muxing, video-only, faststart, error handling)
  - `golden_tests.rs` — 8 tests (metadata verification, determinism)
  - `pipeline_tests.rs` — 10 tests (full pipeline, validation, probe)

- **Dependencies**: Added `once_cell`, `serde`, `serde_json` workspace deps; `tempfile` as workspace dev-dep

- **Tests**: 255 total (199 unit + 51 integration + 5 doc) — up from 40 in M2.6
- **Quality gates**: `cargo fmt` clean, `cargo clippy` zero warnings, 255/255 tests pass

---

## [0.50.0] — 2026-07-28

### Added — TASK-030 M4 — Pipeline & CLI Integration

**Wired `renderer-exporter` as the sole orchestration layer in `renderer-cli`. Replaced all stub encode/mux/verify stages with the real Exporter pipeline.**

- **CLI integration** (`renderer-cli/src/main.rs`):
  - `handle_render()` now builds `ExportConfig` via `ExportConfig::from_render_config()`, creates `Exporter`, feeds RGBA frames and PCM audio, calls `finalize()`, and converts `ExportReport` into structured `SuccessResult`
  - Progress reporting with 10 pipeline stages: Parse → Schedule → Export → Encode → Mux → Verify → Sidecar → Report
  - Removed direct dependency on `VideoEncoder`, `AudioEncoder`, `Muxer` — all orchestration goes through `renderer-exporter`

- **Dependency wiring** (`renderer-cli/Cargo.toml`):
  - Added `renderer-exporter = { path = "../renderer-exporter" }` dependency
  - No dependency cycles introduced

- **Stage enum extended** (`renderer-core/src/progress.rs`):
  - Added `Export`, `Sidecar`, `Report` variants for fine-grained progress tracking

- **Integration tests** (`renderer-cli/tests/exporter_pipeline.rs`):
  - 19 tests covering ExportConfig bridge (codec parsing, quality presets, container inference), ExportReport format (JSON, setters, stage timings, warnings, round-trip, determinism), Exporter lifecycle (with/without FFmpeg), error type integration, architecture compliance

- **Documentation**: Updated CURRENT_STATE.md, ROADMAP_STATUS.md, MODULES.md §18 (Exporter), ARCHITECTURE.md (§5 crate responsibilities, §6 dependency graph, test counts), CHANGELOG.md, SESSION_LOG.md

- **Quality gates**: `cargo fmt --all -- --check` clean, `cargo clippy --workspace --all-targets -- -D warnings` clean, `cargo test --workspace` (40+ suites, 0 failures), no unwrap/expect/unsafe/TODO in production code

---

## [0.52.0] — 2026-07-29

### Added — Ponytail Lazy Senior Dev Mode for OpenCode Agents

**Integrated [Ponytail](https://github.com/DietrichGebert/ponytail) v4.8.4 — the YAGNI/minimalist coding ladder for AI agents. Reduces code volume by ~54%, tokens by ~22%, cost by ~20%, latency by ~27% (measured on agentic benchmarks).**

- **`AGENTS.md`** at project root — OpenCode auto-loads this as always-on context. Contains the 7-rung Ponytail ladder:
  1. Does this need to exist? (YAGNI)
  2. Already in this codebase? Reuse.
  3. Stdlib does it? Use it.
  4. Native platform feature? Use it.
  5. Installed dependency? Use it.
  6. One line? Make it one line.
  7. Minimum code that works.
  Rules for bug fixes (root cause, not symptom), no abstractions without request, no new deps, deletion over addition, `ponytail:` comment convention for deliberate simplifications.
- **`opencode.json`** — registers the ponytail plugin for full feature support (mode switching, commands, subagent injection).
- **npm package** `@dietrichgebert/ponytail@4.8.4` installed in `.opencode/node_modules`.
- **Relationship documented**: Ponytail ladder refines DocShort's existing engineering rules — rung 1 catches scope creep, rungs 3-6 enforce reuse before building, rung 7 produces focused functions naturally.

### Added — TASK-030 Post-Release Documentation Synchronization

- **ADR-005** — ffprobe probing consolidation proposal (duplicated `probe_file()` across exporter/encoder → TASK-032 recommended).
- **MODULES.md §18** — synchronized with actual exporter API.
- **docs/ARCHITECTURE.md §5** — synchronized with timeout enforcement, Drop safety, full API list.
- **renderer/README.md** — removed all `(stub)` labels, milestones through TASK-030.
- **renderer-encoder/README.md** — multi-codec/multi-container documentation.

### Fixed

- **`.gitignore` corruption** — file had UTF-16-LE data appended to UTF-8 content, causing `*` null-byte pattern to incorrectly match all files. Repaired by stripping null-byte corruption and preserving intended encoder artifact rules.

---

## [0.51.0] — 2026-07-28

### Added — TASK-030 M5 — Export Production Hardening

**Completed Phase 5 of the Exporter: Drop safety, configurable timeout, Criterion benchmarks, stress/concurrency tests, expanded architecture compliance, and determinism verification.**

- **Drop safety** (`renderer-exporter/src/exporter.rs`):
  - `Exporter` implements `Drop` — takes encoder/handle ownership, drops temp files, logs warning if dropped without `finalize()` or `cancel()`
  - Panic safety: drop is called during unwinding; cleanup still happens

- **Timeout protection** (`renderer-exporter/src/exporter.rs`, `config.rs`):
  - `ExportConfig.timeout_seconds` field (default 300)
  - `check_timeout()` helper compares wall-clock elapsed vs timeout
  - Sticky `timed_out` flag — once exceeded, all subsequent ops return `RenderError::Timeout` immediately
  - Wired into `write_frame()`, `write_audio()`, `finalize()`
  - `RenderError::Timeout` variant with full Display/stage/path support

- **Criterion benchmarks** (`renderer-exporter/benches/exporter_benchmarks.rs`):
  - 7 benchmark groups: exporter_new, write_frame, write_audio, finalize, verify_output, sidecar, report_serialization
  - 12 benchmark functions covering Exporter API surface
  - Configurable via `cargo bench --package renderer-exporter`

- **Stress tests** (`renderer-exporter/tests/stress_tests.rs`):
  - 50 sequential create/drop cycles, repeated cancel (10×), rapid write (100 ops)
  - Large frame count (100 frames 16×16), parallel exports (8 threads), cancel-one-while-another-runs
  - Rapid create/finalize cycles — validates temp directory isolation

- **Concurrency tests** (in stress_tests.rs):
  - 8 simultaneous exporters — validates independent temp directories, no shared mutable globals, no race conditions
  - Thread-safe Exporter creation and lifecycle

- **Architecture compliance** (`renderer-exporter/tests/architecture_compliance_tests.rs`):
  - Extended to 18 tests: no `unsafe`, `unwrap`, `expect`, `println!`, `eprintln!`, `dbg!`, `todo!`, `unimplemented!`, `FIXME`, `HACK`, `static mut`, `Box<dyn Error>`, `anyhow`; no direct FFmpeg spawning; no thread spawning; `Exporter` implements `Drop`
  - Prohibited patterns checked across all modules

- **Determinism** (`renderer-exporter/tests/determinism_tests.rs`):
  - Sidecar render log JSON is deterministic (sorted keys)

- **Documentation**: Updated CURRENT_STATE.md (v0.51.0, TASK-030 COMPLETE), ROADMAP_STATUS.md (TASK-030 row complete), CHANGELOG.md, SESSION_LOG.md, exporter README.md (full features/benchmarks/compliance list)

- **Tests**: 96 new (8 cleanup + 13 timeout + 11 stress + 18 compliance + 46 extended coverage) — 255 unit + 96 integration = 351 total
- **Quality gates**: `cargo fmt --all -- --check` clean, `cargo clippy --workspace --all-targets -- -D warnings` clean, `cargo test --workspace` (40+ suites, 0 failures)

---

## [0.47.0] — 2026-07-28

### Added — TASK-028 M5 — Audio Engine: Production Hardening

**Completed Phase 5 of the audio engine: stress testing, determinism verification, Criterion benchmarks, expanded architecture compliance, and API stability verification.**

- **Stress tests** (`renderer-audio/tests/stress.rs`):
  - 30 stress tests covering all 9 operations (probe, trim, concat, gain, silence, resample, mix, duck, fade)
  - 1s and 60s file operations, 100+ sequential operations (gain/trim/silence/resample), 50+ repeated operations (mix/concat/fade/duck/gain/resample)
  - 5-track mix, 10-file concat, chained pipeline, mixed alternating operations
  - Temp file cleanup verification, very short file edge cases

- **Determinism tests** (`renderer-audio/tests/determinism.rs`):
  - 21 determinism tests: per-operation determinism for all 9 operations
  - 5-iteration rigor tests for each operation
  - Cross-operation pipeline determinism (trim→resample, gain→fade)
  - Engine construction determinism, input independence verification
  - `AudioSnapshot` struct with file hash comparison for byte-identical output verification

- **Criterion benchmarks** (`renderer-audio/benches/audio_benchmarks.rs`):
  - 27 benchmarks across all 9 operations with small/medium/large file variants
  - Criterion `criterion_group!` / `criterion_main!` integration

- **Expanded architecture compliance** (`renderer-audio/src/lib.rs`):
  - 15 new comprehensive tests: `no_dbg!`, `no_todo`, `no_mutable_statics`, `no_println_eprintln`, `tracing_used_correctly`, `subprocess_only_architecture`, `render_error_used_consistently`, `ffmpeg_commands_built_via_centralized_api`, `api_stability_public_exports`, `no_unsafe_in_any_production_module`, `no_unwrap_in_any_production_module`, `no_expect_in_any_production_module`
  - Helper functions: `production_code()`, `production_lines_with_numbers()`

- **Dependencies**: Added `criterion` workspace dev-dependency with `html_reports` feature

- **Tests**: 69 new tests (30 stress + 21 determinism + 18 expanded compliance) — **392 total** in renderer-audio (up from 323)
- **Quality gates**: `cargo fmt` clean, `cargo clippy` zero warnings, 392/392 tests pass, benchmarks compile

---

## [0.46.0] — 2026-07-28

### Added — TASK-028 M4 — Audio Engine: Mix, Duck, Fade & Engine Orchestration

**Completed Phase 4 of the audio engine: multi-track mixing, sidechain compression ducking, fade in/out, and full engine orchestration.**

- **New module** (`renderer-audio/src/mix.rs`):
  - `mix_audio(inputs, output_path)` — convenience wrapper for multi-track mixing
  - `mix_audio_with_options(inputs, duration_policy, output_path)` — advanced mixing with `DurationPolicy` control
  - `DurationPolicy` enum — `FirstTrack`, `LongestTrack`, `Explicit(Duration)` for amix duration control
  - FFmpeg `amix` filter with per-track volume, `duration=first` default
  - Architecture compliance tests (no unsafe, unwrap, expect, println, fixme)

- **New module** (`renderer-audio/src/duck.rs`):
  - `duck_audio(target, sidechain, config, output)` — sidechain compression ducking
  - FFmpeg `sidechaincompress` filter with linear threshold conversion from `threshold_db` (dB → linear: `10^(db/20)`)
  - `apad` filter for sidechain padding when shorter than target
  - Empty sidechain copy-unchanged path for no-op ducking
  - Architecture compliance tests

- **New module** (`renderer-audio/src/fade.rs`):
  - `fade_audio(input, spec, output)` — fade in/out using `FadeSpec` from format.rs
  - FFmpeg `afade` filter with overlap proportional reduction
  - Zero-duration no-op and long-fade clamping edge cases
  - Architecture compliance tests

- **Engine integration** (`renderer-audio/src/engine.rs`):
  - `AudioEngine::mix()` — multi-track mixing delegation
  - `AudioEngine::duck()` — sidechain compression delegation
  - `AudioEngine::fade()` — fade in/out delegation
  - 9 new engine-level tests

- **Crate root** (`renderer-audio/src/lib.rs`):
  - `pub mod mix`, `pub mod duck`, `pub mod fade` registrations
  - 6 architecture compliance tests

- **Tests**: 63 new tests (18 mix, 20 duck, 18 fade, 9 engine) — **323 total** in renderer-audio
- **Quality gates**: `cargo fmt` clean, `cargo clippy -D warnings` zero warnings, 323/323 tests pass
- **Bug fixes during implementation**:
  - `sidechaincompress` threshold parameter expects linear value, not dB — added dB-to-linear conversion
  - `sidechaincompress` outputs shorter input duration — added `apad` filter to pad sidechain

---

## [0.45.0] — 2026-07-27

### Added — TASK-027.3 — Subtitle Engine M3: Pipeline Integration

**Wired `renderer-subtitle` into `renderer-compositor` via compositor-owned caches, `render_caption_with_options()` routing, and full pipeline integration.**

- **New module** (`renderer-compositor/src/subtitle.rs`):
  - `SubtitleRenderContext` — owns `CachedFont`, `GlyphCache`, and `LayoutCache`; created once per render session
  - `SubtitleRenderParams` — owns `Caption` (not borrowed), with builder pattern (`with_time`, `with_dpi`)
  - `SubtitleRenderOptions<'a>` — wraps `PillStyle`, `FadeAnimation`, `ColourAnimation` references
  - `render_subtitle_layer()` — primary integration: creates RGBA buffer → `render_caption_with_options()` → `Layer`
  - `render_subtitle_layer_with_options()` — advanced rendering with animations and custom pill
  - `render_subtitle_onto_layer()` / `render_subtitle_onto_layer_with_options()` — composites onto existing layer
  - `create_subtitle_layer()` — convenience function returning z-ordered layer for `FrameComposer`

- **Compositor integration**:
  - `renderer-subtitle` dependency added to `renderer-compositor/Cargo.toml`
  - Module registered as `pub mod subtitle` in `renderer-compositor/src/lib.rs`
  - Architecture: `SubtitleRenderContext` → `render_caption_with_options` → caches → animation → `Layer` → `FrameComposer`

- **Tests**: 82 integration tests (up from 30 in previous session)
  - Construction: 10 tests (new, invalid font, different sizes/DPI, accessors, idempotent clear, edge cases)
  - Parameters: 14 tests (builder chaining, overwrites, from_caption, edge cases)
  - Basic rendering: 11 tests (dimensions, pixel count, empty/single/long/special text, DPI)
  - Cache integration: 6 tests (populate, reuse, grow, clear-repopulate, independent contexts)
  - Layer compositing: 6 tests (z-order, asset ID, multi-layer composition, over existing)
  - Render-onto: 5 tests (transparent, dimensions, with options, multiple overlays)
  - Animation: 11 tests (fade, colour, combined, pill, boundaries, full-opacity identity)
  - Determinism: 5 tests (same input, 10 runs, with animation, with options)
  - Scene boundary: 3 tests (clear between scenes, same output after clear, 10 transitions)
  - Stress: 6 tests (100/1000 frames, 10 captions, 100 sizes, 50 animation, 50 onto)
  - Regression: 1 test (compositor matches `render_caption_with_options` directly)
  - Architecture compliance: 7 tests (no unwrap/expect/println/unsafe/tokio/anyhow)

- **Benchmarks**: 11 Criterion benchmarks (`renderer-compositor/benches/subtitle_compositor.rs`)
  - `compositor_cold_render` — fresh context: single word, 10 words, 1080p
  - `compositor_warm_render` — cached context: single word, 10 words, 1080p
  - `compositor_cache_reuse` — 24-frame sequence, 10 different captions
  - `compositor_compositing` — compose with subtitle layer, render onto existing layer
  - `compositor_scene_transitions` — clear and re-render

- **Quality gates**: fmt, clippy -D warnings, all 308 tests pass, 11 benchmarks compile
- **API additive only** — `render_caption` preserved, `SubtitleRenderContext` added (ADR-012)
- **No new dependencies** — uses existing `renderer-subtitle` crate

---

## [0.44.0] — 2026-07-27

### Added — TASK-027.2 — Subtitle Engine M2: Performance & Feature Expansion

**Glyph cache, layout cache, fade/colour animation, configurable pill, and Criterion benchmarks for renderer-subtitle.**

- **Glyph cache** (`font.rs`):
  - `CachedGlyph` struct — stores glyph bounds, width, height, and pre-rasterized coverage bitmap
  - `GlyphCache` struct — `HashMap<u64, CachedGlyph>` with deterministic key: `(GlyphId << 32) | font_size_bits`
  - `rasterize_cached_glyph()` — replays cached coverage at target offset (sub-pixel approximation)
  - `get_or_insert()` — caches on first access, returns `None` for glyphs not in font
  - `GlyphCache::new()`, `with_capacity()`, `clear()`, `len()`, `is_empty()`

- **Layout cache** (`layout.rs`):
  - `LayoutCacheKey` (pub(crate)) — FNV-1a hash of words + bit-exact f32 fields
  - `LayoutCache` struct — `HashMap<LayoutCacheKey, CaptionLayout>`
  - `layout_caption_cached()` — cache-aware layout computation, falls back to uncached path
  - `LayoutCache::new()`, `with_capacity()`, `clear()`, `len()`, `is_empty()`

- **Animation module** (`animation.rs`):
  - `FadeAnimation` — start/end time + start/end opacity with linear interpolation
  - `ColourAnimation` — start/end time + start/end RGBA colour with per-channel lerp
  - `AnimationState` — computed (opacity, colour) tuple
  - `evaluate_fade()`, `evaluate_colour()`, `evaluate_animations()`, `apply_animation_to_colour()`
  - Zero-duration edge case: `start == end == time` → returns start value

- **Configurable pill** (`render.rs`):
  - `PillStyle` struct — colour, padding_x, padding_y, radius (with Default impl)
  - `RenderOptions` — composable options: glyph_cache, layout_cache, fade_animation, colour_animation, pill_style
  - `render_caption_with_options()` — advanced entry point, identical to `render_caption` when all options `None`
  - `render_words_with_cache()` — glyph-cached word rendering
  - `render_words_with_animation()` — animation-aware word rendering without cache
  - `render_word_text_cached()` — per-word cached glyph rendering with stroke support
  - `recompute_pill_rect()` — recomputes pill bounds with custom padding

- **Tests**: 216 unit + 7 doc tests (103 new for M2, up from 113 in M1)
  - Stress tests: 100-word caption, 1000-frame sequence, 1000 glyph entries, 100 layout entries
  - Cache correctness: warm-hit same-as-cold, key determinism, cross-call determinism
  - Animation: boundary conditions, clamping, zero-duration, deterministic evaluation
  - Architecture compliance: no unsafe/unwrap/expect in production code

- **Benchmarks**: 5 Criterion benchmarks
  - `render_caption` — single/10/50 word, highlighted, stroke, pill
  - `render_with_cache` — glyph cache cold/warm, layout cache cold/warm, both caches warm
  - `layout` — 10/50/100 words, cached cold/warm
  - `animation` — fade, colour, combined, none
  - `glyph_rasterize` — ASCII/Unicode, various sizes, stroke
  - `stroke_render` — width 1/2/4

- **No new dependencies** — all features use existing `ab_glyph` + `HashMap`
- **API additive only** — `render_caption` preserved, new `render_caption_with_options` added (ADR-012)
- **Quality gates clean** — fmt, clippy -D warnings, all tests pass

---

## [0.42.0] — 2026-07-26

### Added — TASK-026.1 — Effects Engine Production Hardening (Phase 1)

**Centralized architecture compliance testing and test module reorganization for renderer-effects.**

- **New test module** (`renderer/crates/renderer-effects/src/tests/mod.rs`):
  - `ALL_MODULES` const — all 13 production source modules via `include_str!()`
  - `production_code()` helper — strips `#[cfg(test)]` and doc comments for architecture analysis
  - Shared test helpers: `solid_frame()`, `test_context()`, `test_frame()`, 16 per-effect factory functions
- **New architecture compliance tests** (`src/tests/architecture.rs`):
  - 14 centralized tests: no unsafe, no unwrap/expect, no println/dbg/eprintln, no TODO/FIXME/HACK, no todo!/unimplemented!/panic!, no mutable statics, no thread_rng/rand, no forbidden dependencies, stateless engine checks, public re-exports verification
- **Migrated engine tests** from inline `mod tests` in `lib.rs` to `tests/mod.rs::engine` submodule (20 tests)
- **Removed 39 redundant architecture tests** across all 13 modules (each had `no_unwrap`, `no_println`, `no_unsafe`)
- **Registered test module**: `#[cfg(test)] pub mod tests;` in `lib.rs`
- **Test count**: 249 unit tests + 8 doc tests (previously 273 scattered tests, now centralized)
- **Quality gates clean** — rustfmt, clippy, all workspace tests pass

### Added — TASK-026 — Effects Engine Production Hardening (Phase 2)

**Determinism verification, stress testing, boundary/edge case, and golden snapshot regression tests for renderer-effects.**

- **New test modules** (`renderer/crates/renderer-effects/src/tests/`):
  - `boundary.rs` — 21 edge case tests: zero/single/large frames, all 16 effect boundary values, pipeline boundaries, error variant display
  - `determinism.rs` — 18 determinism tests: 1000-run equality for all 16 effect types, pipeline determinism, order-matters verification
  - `stress.rs` — 10 stress tests: 50-effect pipelines, large frames, rapid alternation, maximum blur radius
  - `regression.rs` — 30 golden snapshot tests: exact numeric outputs for all effect types (brightness, contrast, grayscale, invert, sepia, opacity, gamma, blur, border, crop, color overlay, drop shadow, glow, tint, pipeline composition)
- **Bug fix**: `color::apply_color_overlay()` — removed incorrect `* 255.0` scaling on RGB channels (values were already in [0, 255] range from Porter-Duff compositing; only alpha needed the scale factor)
- **Test count**: 336 unit tests + 8 doc tests (up from 249)
- **Quality gates clean** — rustfmt, clippy, all 2,438+ workspace tests pass

---

## [0.41.0] — 2026-07-26

### Added — TASK-025.1B — Cross-Crate Validation Consolidation

**Shared validation utilities extracted from renderer-motion, renderer-camera, renderer-effects, and renderer-compositor into renderer-core.**

- **New module** (`renderer/crates/renderer-core/src/validation.rs`):
  - `validate_finite(value, name)` — validates value is not NaN or infinity
  - `validate_non_negative(value, name)` — validates value is >= 0.0
  - `validate_positive(value, name)` — validates value is > 0.0
  - `validate_in_range(value, min, max, name)` — validates value is within inclusive range
  - `validate_opacity(opacity, context)` — validates opacity is in [0.0, 1.0]
  - `validate_dimensions(width, height, context)` — validates dimensions are non-zero
  - `validate_frame_index(frame_index, max_frames)` — validates frame index is within valid range
  - `validate_not_nan(value, name)` — validates value is not NaN
  - `validate_not_infinite(value, name)` — validates value is not infinite
  - 17 unit tests + 3 architecture compliance tests
- **Modified crates**:
  - `renderer-motion/validator.rs` — `validate_opacity`, `validate_scale`, `validate_rotation` now use shared utilities
  - `renderer-camera/validator.rs` — `validate_position`, `validate_zoom`, `validate_rotation` now use shared utilities
  - `renderer-effects/validator.rs` — All effect validators now use shared utilities
  - `renderer-compositor/validator.rs` — `validate_canvas`, `validate_dimensions`, `validate_frame_index`, `validate_layer` now use shared utilities
- **API compatibility** — All public APIs preserved; validation behavior identical
- **No new dependencies** — utilities use only standard Rust features
- **Quality gates clean** — rustfmt, clippy, all tests pass

---

## [0.40.0] — 2026-07-26

### Added — TASK-025.1A — Cross-Crate AffineMatrix2D Extraction

**Shared affine matrix implementation extracted from renderer-motion and renderer-camera into renderer-core via `#[macro_export]` macro.**

- **New module** (`renderer/crates/renderer-core/src/math.rs`):
  - `impl_affine_matrix!` macro — generates 7 shared methods (`identity`, `translation`, `scaling`, `rotation`, `apply_point`, `multiply`, `determinant`) plus `Default` trait implementation for any struct with `a,b,c,d,e,f` fields
  - 14 unit tests covering all macro-generated methods
  - 3 architecture compliance tests (macro exists, generates methods, no unsafe)
- **Modified crates**:
  - `renderer-motion/transform.rs` — `TransformMatrix` now uses `impl_affine_matrix!` macro; domain-specific `from_transform` constructor preserved as separate `impl` block
  - `renderer-camera/models.rs` — `CameraMatrix` now uses `impl_affine_matrix!` macro; domain-specific `from_state` constructor preserved as separate `impl` block
- **API compatibility** — All public APIs preserved; both structs retain identical method signatures
- **No new dependencies** — macro uses only standard Rust features
- **Benchmark results** — No regression: motion matrix multiply ~904ps (baseline ~1059ps), camera matrix multiply ~502ps (baseline ~506ps)
- **Quality gates clean** — rustfmt, clippy, 730 motion tests + 258 camera tests + 14 core tests, all green

---

## [0.39.0] — 2026-07-26

### Added — TASK-025 — Camera Engine

**Deterministic camera transform engine with interpolation, composition, presets, and validation for the renderer-camera crate.**

- **Camera engine crate** (`renderer/crates/renderer-camera/`) — 8 source modules, 258 unit tests + 8 doc tests:
  - **errors.rs** — `CameraError` enum (12 variants: InvalidKeyframe, DuplicateTimestamp, BrokenTimeRange, InvalidTransform, InvalidZoom, InvalidRotation, InvalidPosition, NaNValue, InfinityValue, TooManyKeyframes, UnknownPreset, Internal), `Display` impl, `From<CameraError> for RenderError`
  - **models.rs** — `CameraKeyframe` (time, position, zoom, rotation), `CameraMovementType` (Static/Pan/Zoom/Dolly/Orbit/Tracking/Custom), `CameraPath` (movement_type + keyframes), `CameraState` (position, zoom, rotation + is_identity + to_matrix), `CameraMatrix` (3×3 affine: identity/translation/scaling/rotation/from_state/apply_point/multiply/determinant), `CameraTransform` (position, zoom, rotation, opacity, visible)
  - **interpolation.rs** — `CameraInterpolation` engine: `interpolate`, `interpolate_at_frame`, `interpolate_many`, linear lerp with clamping
  - **transforms.rs** — `TransformBuilder`: `from_camera_state`, `state_to_transform`, `compose`, `identity_transform`, `with_opacity`, `hidden`
  - **presets.rs** — `CameraPresets` registry (8 named presets: static, ken-burns-slow-in, ken-burns-slow-out, ken-burns-pan-right, ken-burns-pan-left, push-in, push-out, drift), `resolve()`, `is_known_preset()`, `known_preset_names()`
  - **validator.rs** — `CameraValidator`: `validate_camera_path`, `validate_keyframe_count`, `validate_keyframe_timestamps`, `validate_no_duplicate_timestamps`, `validate_keyframe_values`, `validate_position`, `validate_zoom`, `validate_rotation`, `validate_camera_state`; constants: MAX_KEYFRAMES=100, MIN_ZOOM=0.1, MAX_ZOOM=10.0, MAX_ROTATION=360.0
  - **engine.rs** — `CameraEngine` (stateless entry point): `evaluate`, `evaluate_many`, `evaluate_transform`, `compose`, `state_to_transform`
  - **lib.rs** — module declarations, re-exports
- **Test structure** (`src/tests/` — 6 files):
  - `architecture.rs` — 13 tests (no unsafe, no unwrap, no println, no duplicates)
  - `determinism.rs` — 10 tests (same-input-same-output for engine, interpolation, presets, transforms, compose)
  - `boundary.rs` — 26 tests (zoom/rotation/time/keyframe-count/position/matrix boundaries, NaN/Infinity rejection)
  - `stress.rs` — 10 tests (100 keyframes, 1000-point batch, 10000-iteration rapid-fire, all presets 60fps, matrix chain)
  - `regression.rs` — 15 tests (REQ-CAM-001 through REQ-CAM-015)
- **Criterion benchmarks** (`benches/camera_benchmarks.rs`) — 9 benchmark groups:
  - `camera_engine_evaluate` — ken_burns_slow_in, drift, static
  - `camera_engine_evaluate_many` — 10/100/1000 points
  - `camera_interpolation` — interpolate, interpolate_at_frame, 50 keyframes
  - `camera_interpolation_many` — 10/100/1000 points
  - `camera_transforms` — from_camera_state, state_to_transform, compose 3/10 states
  - `camera_presets` — resolve single, resolve all
  - `camera_validation` — validate path, 50 keyframes, validate state
  - `camera_matrix_operations` — multiply, apply_point, determinant, from_state
  - `camera_evaluate_transform` — evaluate_transform
- **Key benchmark results**: evaluate 8–13ns, interpolation 2.6ns, matrix multiply 507ps, compose 3 states 1.9ns
- **Quality gates clean** — rustfmt, clippy, 258 unit tests + 8 doc tests, all green

---

## [0.38.0] — 2026-07-26

### Added — TASK-024 Milestone 4.5 — Production Hardening

**Architecture compliance, determinism verification, stress testing, boundary/edge case tests, golden snapshot regression tests, and Criterion benchmarks for the renderer-motion crate.**

- **Production hardening test module** (`tests/` — split from monolithic `production_hardening.rs`) — 89 production hardening tests across 5 categories + 3 legacy architecture tests:
  - **Architecture compliance** (15 tests) — no unsafe, no unwrap/expect, no TODO/FIXME/HACK, no println/dbg/eprintln, no mutable statics, no non-deterministic patterns, allowed dependencies only, no duplicate easing/transform logic outside designated modules, all public types have Debug/Clone, all re-exports resolve, validator constants correct, zero-sized stateless engines verified
  - **Determinism verification** (12 tests) — 1000-run equality for opacity/scale/position/rotation, all easing modes, batch-vs-individual consistency, composition reproducibility, easing function determinism, matrix multiplication determinism, transform-to-matrix determinism, cross-frame continuity (linear and eased)
  - **Stress testing** (7 tests) — 100-segment animation (101 keyframes), 10000-point batch evaluation, 10-transform composition chain, 1000-identity composition with one real transform, MAX_KEYFRAMES (100) animation, MAX_ANIMATIONS (10) simultaneous properties, rapid time oscillation (1000 evaluations), deep identity composition (1000 identities)
  - **Boundary/edge case** (28 tests) — time extremes (0, 1, 1e10, negative, epsilon), empty animations, single keyframe, opacity/scale/rotation boundaries, frame-to-normalized-time boundary, CropRect identity/non-identity, Transform/TransformMatrix defaults, single/empty composition, animation set validation, easing endpoints/midpoints, BezierControlPoints identity, all error variants display, IPC conversion, all known presets resolve
  - **Golden snapshot regression** (27 tests) — ken-burns-slow-in at frames 0/360/720, pan-right/pan-left at frame 720, push-in/push-out at frames 0/720, static motion identity, linear opacity/rotation/scale/position midpoints, ease-in/ease-out opacity midpoints, composition rules (translation additive, scale multiplicative, rotation additive, opacity multiplicative, visibility AND), matrix operations (identity multiply, translation, rotation 90°, scaling), preset keyframe values match spec
- **Criterion benchmarks** (`benches/motion_benchmarks.rs`) — 7 benchmark groups:
  - `motion_engine_evaluate` — single property opacity + three-property evaluation
  - `motion_engine_evaluate_many` — batch evaluation at 10/100/1000 time points
  - `interpolator` — interpolate_property + interpolate_transform
  - `easing` — Linear/EaseIn/EaseOut/EaseInOut at t=0.5
  - `composition` — compose_chain (3/10/50 transforms), compose_parent_child, compose_skipping_identities (51 items)
  - `matrix_operations` — multiply, from_transform
  - `compute_frame_transform` — ken-burns-slow-in + static motion
- **README update** — complete module table, architecture compliance, test coverage summary, benchmark documentation
- **Test suite total** — 730 unit tests + 21 doc tests in `renderer-motion` crate (89 new from M4.5, from 641); all quality gates green

### Refactored — TASK-024.1 — Maintainability Refactor

**Split monolithic test file into focused module structure; removed unused dependency; synchronised documentation.**

- **Test module restructuring** — `production_hardening.rs` (1,532 lines) split into `src/tests/` directory with 6 focused files:
  - `mod.rs` — shared imports, helpers, `ALL_MODULES` const (updated relative paths)
  - `architecture.rs` — 15 new architecture tests + 3 legacy tests relocated from inline `mod tests` in `lib.rs`
  - `determinism.rs` — 12 determinism verification tests
  - `stress.rs` — 7 stress tests
  - `boundary.rs` — 28 boundary/edge case tests
  - `regression.rs` — 27 golden snapshot regression tests
- **Dead dependency removed** — `insta` removed from `[dev-dependencies]` (confirmed unused)
- **`lib.rs` simplified** — inline `mod tests` block removed, replaced by `#[cfg(test)] mod tests;`
- **Test counts preserved** — 730 unit tests + 21 doc tests (zero regression)
- **Quality gates clean** — rustfmt, clippy, cargo test, all green

---

## [0.37.0] — 2026-07-26

### Added — TASK-024 Milestone 4.4 — Transform Composition

**Deterministic transform composition engine with parent-child hierarchy support, identity optimization, batch processing, and composition ordering rules.**

- **Composition module** (`composition.rs`) — new module with `TransformComposer` and `CompositionOrder`
  - `TransformComposer` — stateless, deterministic transform composition engine
  - `CompositionOrder` — enum: `LeftToRight` (default, root-first), `RightToLeft` (leaf-first)
  - `compose(transforms, order) -> Transform` — compose transforms in specified order
  - `compose_parent_child(parent, child) -> Transform` — compose a parent-child pair (core primitive)
  - `compose_chain(transforms) -> Transform` — compose root-to-leaf chain (root first)
  - `compose_skipping_identities(transforms) -> Transform` — identity-optimized composition
  - `compose_skipping_identities_refs(transforms) -> Transform` — reference variant
  - `compose_to_matrix(transforms) -> TransformMatrix` — compose to affine matrix for pixel ops
  - `batch_compose(pairs) -> Vec<Transform>` — compose N (parent, child) pairs independently
  - `batch_compose_into(pairs, output)` — in-place batch compose (zero allocation)
  - `is_identity(t) -> bool` — detect no-op transforms (excludes anchor per spec)
  - `identity() -> Transform` — convenience identity constructor
  - Composition rules: translation=additive, rotation=additive, scale=multiplicative, opacity=multiplicative, visibility=AND, anchor=crop=last-non-default-wins
  - Serde roundtrip verified, deterministic JSON output
- **lib.rs updates** — `pub mod composition`, re-exports for `CompositionOrder` + `TransformComposer`, test additions for `no_forbidden_patterns`, `public_types_have_debug_clone`, `re_exports_resolve`
- **Test suite** — 108 new composition tests: identity equivalence, per-property composition (translation/rotation/scale/opacity/visibility/anchor/crop), ordering (LeftToRight/RightToLeft), identity optimization (skip identity transforms), batch composition, matrix output, determinism (100-run), golden snapshots (3), floating-point stability (epsilon boundary, near-zero scale, very small values, very large scale), edge cases (empty/single/many identities), regression (negative translation, rotation wraparound, boundary values), commutativity/associativity, architecture safety (no unsafe/unwrap/expect/println/TODO/FIXME/easing/interpolation), serde roundtrip, nested scene graph (root→group→element), layer compositing, 1000-pair batch, 100-identity chain, depth-5/10/20/100 chains
- **Test suite total** — 641 tests in `renderer-motion` crate (from 533); ~2,000+ workspace tests (from ~1,920)

---

## [0.36.0] — 2026-07-25

### Added — TASK-024 Milestone 4.3 — Easing Application

**Easing functions applied throughout the compute pipeline: Hold animation type, Cubic Bezier evaluation with Newton-Raphson solver, canonical `apply_easing()` function, easing override for keyframe motions, and `bezier_points` on Animation.**

- **Easing module** (`easing.rs`) — new `Hold` variant + Cubic Bezier evaluation
  - `EasingFunction::Hold` — constant value (last keyframe) for entire segment, returns 0.0 for t < 1.0 and 1.0 at t = 1.0
  - `BezierControlPoints::evaluate(t)` — cubic Bezier evaluation via Newton-Raphson (8 iterations + binary search fallback) for parameter inversion
  - `apply_easing(t, function, bezier_points) -> f64` — canonical easing dispatcher, used by interpolator; clamps input to [0.0, 1.0]
  - Serde `Serialize`/`Deserialize` derived for `BezierControlPoints`
  - 40 new tests: Hold endpoints/clamping/serde, Bezier evaluation for linear/ease/ease-in/ease-out/ease-in-out/overshoot/clamping/determinism/monotonicity, `apply_easing` canonical for all types
- **Animation module** (`animation.rs`) — `Hold` + Bezier points
  - `AnimationType::Hold` variant added with `as_str`, `from_name`, `to_easing_function` support
  - `Animation::bezier_points: Option<BezierControlPoints>` field (skipped in serde when `None`)
  - `Animation::new_bezier(keyframes, p1, p2) -> Self` — convenience constructor bundling control points
  - `Animation::with_bezier_points(self, points) -> Self` — builder method
  - 10 new tests: Hold type serialization, Bezier point construction, serde roundtrip with/without points
- **Interpolator module** (`interpolator.rs`) — canonical easing path
  - Replaced inline easing dispatch with `apply_easing()` call; now passes `animation.bezier_points()` through
  - 20 new tests: Hold interpolation (constant at quarter/99%/end, multi-segment, position/scale/rotation), Bezier interpolation (CSS ease/endpoints/position/monotonicity), easing types through full transform pipeline, determinism
- **Compute module** (`compute.rs`) — easing override for keyframe motions
  - `resolve_keyframe_motion()` now accepts `easing_override: Option<AnimationType>` parameter; applies override to all generated animations (position, scale, rotation)
  - Unknown easing returns `MotionError::UnsupportedEasing` (does not fall back silently)
  - 15 new tests: linear/ease-in/ease-out/ease-in-out/hold override, hold at 99% still initial, unknown easing error, first-frame identity, end-frame reach target, determinism, rotation/zoom preservation
- **Presets module** (`presets.rs`) — easing override propagated to keyframe motions
  - `resolve_motion()` now calls `resolve_easing_override()` before `resolve_keyframe_motion()` for keyframe-based CameraMotions
- **Re-exports** (`lib.rs`) — `apply_easing` added to public API
- **Test suite** — 533 tests in `renderer-motion` (from 453); ~1,920 workspace tests (from 1,840)

### Added — TASK-024 Milestone 4.2 — Compute Transform

**Per-frame transform computation pipeline: `compute_frame_transform()` resolves CameraMotion to Transform at any frame, with batch evaluation via `MotionEngine::evaluate_many()`.**

- **Compute module** (`compute.rs`) — new module with primary render-pipeline entry point
  - `compute_frame_transform(motion, frame_index, total_frames, fps) -> Result<Transform, MotionError>` — converts CameraMotion + frame position to a Transform for rendering
  - `resolve_camera_motion_1(motion, total_frames, fps) -> Result<Vec<Animation>, MotionError>` — named alias for `resolve_motion()` in compute pipeline
  - `frame_to_normalized_time(frame_index, total_frames) -> f64` — frame-to-[0.0, 1.0] conversion utility
  - Edge cases: `total_frames == 0` → identity, `frame_index > total_frames` → clamped, `fps == 0` → time defaults to 0.0
  - 46 unit tests covering presets, keyframe interpolation, edge cases, determinism, and transform correctness
- **Batch evaluation** (`motion.rs`) — `MotionEngine::evaluate_many(animations, times) -> Result<Vec<Transform>, MotionError>`
  - Validates animation set once, evaluates all time points, returns `Vec<Transform>`
  - 6 new tests: empty inputs, batch-vs-individual equivalence, 720-frame batch, determinism, empty times
- **Bug fix** — `resolve_keyframe_motion()` no longer normalizes keyframe times to [0.0, 1.0]; keyframes are kept in raw seconds to match preset animation time domain and evaluator expectations
- **Re-exports** (`lib.rs`) — `compute_frame_transform`, `frame_to_normalized_time`, `resolve_camera_motion_1`
- **Test suite** — 1,840 Rust workspace tests (from 1,747); 453 tests in renderer-motion (from 389)

### Added — TASK-024 Milestone 4.1 — Preset Registry and Resolve

**Preset registry mapping 8 AITL CameraMotion named presets to animation curves, with `resolve_motion()` public API, CameraMotion.1 keyframe support, and comprehensive validation.**

- **Preset Registry** (`presets.rs`) — new module with `PRESET_REGISTRY` immutable HashMap (`once_cell::sync::Lazy`)
  - 8 named presets: `push-in`, `push-out`, `slow-in`, `slow-out`, `pan-left`, `pan-right`, `static`, `drift`
  - `resolve_motion(motion, total_frames, fps) -> Result<Vec<Animation>, MotionError>` — converts `CameraMotion` to animation curves
  - `resolve_keyframe_motion(motion) -> Result<Vec<Animation>, MotionError>` — CameraMotion.1 keyframe support with validation
  - `build_preset_animation(preset_name, total_frames, fps, easing_override) -> Result<Vec<Animation>, MotionError>` — preset construction
  - `resolve_easing_override(override_name, default) -> Result<EasingFunction, MotionError>` — easing override support
  - `is_known_preset(name) -> bool` — fast lookup
  - `known_preset_names() -> Vec<&str>` — test-only sorted name list
  - `MAX_PRESET_ZOOM` constant (1.3)
- **Error variants** (`error.rs`) — 3 new variants: `UnknownPreset(String)`, `InvalidDimensions { width, height }`, `DegenerateTransform`
  - `Display` implementations for all new variants
  - `From<MotionError> for RenderError` updated with new variant arms
- **Validator extensions** (`validator.rs`) — new constants and validation methods:
  - Constants: `MAX_KEYFRAMES` (100), `MAX_ANIMATIONS` (10), `MAX_ROTATION_DEGREES` (360.0), `MAX_SCALE` (10.0), `MIN_SCALE` (0.1)
  - `validate_camera_motion(motion)` — validates type, keyframe count/order/zoom/rotation
  - `validate_preset(name)` — validates preset name against registry
- **Re-exports** (`lib.rs`) — new public API items: `resolve_motion`, validation constants, `presets::is_known_preset`, `presets::known_preset_names`, `presets::MAX_PRESET_ZOOM`
- **Dependencies** (`Cargo.toml`) — added `once_cell.workspace`, `image.workspace`, dev-dependencies: `criterion.workspace`, `insta.workspace`
- **Test suite** — 389 tests in `renderer-motion` (from 292):
  - `presets.rs` — 57 tests covering all presets, resolve_motion, keyframe resolution, easing overrides, determinism, drift combination, error cases, serde roundtrips
  - `error.rs` — 10 new tests for UnknownPreset, InvalidDimensions, DegenerateTransform Display and conversion
  - `validator.rs` — 25 new tests for CameraMotion validation, preset validation, boundary conditions
  - `lib.rs` — architecture audit and re-export tests updated

### Changed

- All 1,840 Rust workspace tests pass — zero regressions

## [0.35.0] — 2026-07-25

### Added — TASK-023 Milestone 3.5 — Production Hardening

**Comprehensive production hardening test suite (315 tests) validating stress, stability, determinism, recovery, performance, logging, architecture audit, and API stability of the Python–Rust rendering pipeline.**

- **Production hardening test suite** — 315 tests across 20 sections covering the full `docshort.renderer` module
  - **WI-1: Stress Testing** — 100 sequential renders, 500 sequential renders, concurrent renders, 50 startup/shutdown cycles, register/unregister 100 cycles, repeated recovery
  - **WI-2: Long-running Stability** — no thread/resource leaks after 100 renders, cancellation token cleanup, health monitor lifecycle
  - **WI-3: Determinism** — IPC message serialization, deterministic JSON keys/separators, progress parsing, serialization round-trips
  - **WI-4: Failure Recovery** — crash propagation, retry logic, broken pipe, executable disappears, timeout, forced cancellation, repeated recovery, zero-retries policy
  - **WI-5: Performance Benchmarks** — manager creation <10ms, provider registration <5ms, render <10ms, validate <1ms, serialization <1ms, parsing <2ms, manager overhead <10ms
  - **WI-6: Logging Audit** — no print statements, all modules use logging, correct log levels, exception context preserved, structured logging
  - **WI-7: Architecture Audit** — no forbidden imports (asyncio/aiohttp/fastapi/flask/django), no mutable globals, frozen dataclasses, deterministic serialization, no shell=True, no TODO/FIXME/HACK, dependency direction enforced, exception hierarchy, type annotations, cross-module consistency, module docstrings
  - **WI-8: API Stability** — public exports verified, protocol methods, model fields, process state values, manager enums, exception stage/path, process state transitions
  - **WI-9: IPC Serialization Deep-Dive** — unicode paths, nested options, newline termination, sorted keys, None omission, compact separators, large strings, special characters, nested dicts, lists, booleans, floats, non-ASCII
  - **WI-10: Parser Deep-Dive** — multiple progress lines, empty lines, whitespace, malformed lines, no callback, last result wins, error parsing, progress_line edge cases (empty, non-JSON, arrays, missing fields, negative values, wrong types, extra keys)
  - **WI-11: Manager Lifecycle Deep-Dive** — default state, provider registration/unregistration, default provider, shutdown idempotency, health status tracking, restart, statistics, cancellation, validation errors
  - **WI-12: Recovery Policy Validation** — default values, custom values, negative validation, frozen immutability
  - **WI-13: CancellationToken Deep-Dive** — initial state, cancel/reset idempotency, thread safety, independence
  - **WI-14: Validator Deep-Dive** — valid requests, dataclass-level validation, options handling
  - **WI-15: Process State Machine Deep-Dive** — all states, terminal states, valid/invalid transitions
  - **WI-16: TimeoutConfig Deep-Dive** — default values, custom values, frozen immutability, validation
  - **WI-17: IPC Messages Deep-Dive** — all message types, to_dict, frozen immutability, default values
  - **WI-18: Exception Deep-Dive** — message storage, stage/path attributes, hierarchy inheritance, cause chaining
  - **WI-19: Stress Concurrent Manager** — concurrent registers, health checks, renders, shutdown
  - **WI-20: Model Defaults** — request/result/progress defaults, from_dict round-trips, validation edge cases

### Changed

- All 9,131 project tests pass — zero regressions

- **End-to-end integration test suite** — 102 tests across 10 sections covering the full `RendererManager → RustRendererProvider → IpcClient → RendererProcess → Rust CLI` pipeline (subprocess boundary mocked)
  - **WI-1: Full render pipeline** — success, failure, metadata, options propagation, command construction, stdin JSON, sequential renders
  - **WI-2: End-to-end validate flow** — success, failure, command flag, stdin data
  - **WI-3: End-to-end inspect flow** — success, failure, metadata extraction, command flag
  - **WI-4: Progress propagation** — single/multiple callbacks, stage values, ordering, progress before success/error
  - **WI-5: Cancellation propagation** — token thread-safety, provider cancel, cleanup
  - **WI-6: Timeout handling** — exception wrapping through IPC layer, cause-chain verification, recovery trigger
  - **WI-7: Restart and recovery** — exception-triggered recovery, exhausted retries, restart counting, health checks
  - **WI-8: Cross-layer integration** — full lifecycle, multi-provider, statistics accuracy, concurrent renders, status transitions, serialization roundtrip, IPC parser, health monitor
  - **Architecture compliance** — no subprocess/json imports in manager, no async, no print, docstrings, mutable globals, no TODO/FIXME/HACK
- **Test helper infrastructure** — `_req()`, `_ok_json()`, `_err_json()`, `_prog_json()`, `_lines()`, `_mock_popen()`, `_mock_popen_raising()`, `_mock_run()`, `_mock_path()`, `_provider()`, `_manager_and_provider()`, `_sub()` context manager
- **Architecture findings documented** — IpcClient type-erasure of RendererTimeoutError, error JSON vs exception distinction for recovery, Windows Path normalization

### Changed

- All 8,898 project tests pass — zero regressions

---

## [0.33.0] — 2026-07-24

### Added — TASK-023 Milestone 3.3 — RendererManager

**Top-level orchestration layer coordinating multiple RendererProviders with thread-safe dispatch, health monitoring, recovery, and statistics.**

- **RendererManager** — Orchestration class managing a registry of named `RendererProvider` instances
  - Provider registration, unregistration, retrieval, listing, and default selection
  - Thread-safe render dispatch via `threading.Lock` — concurrent callers are serialised
  - Recovery policy with configurable max retries, backoff, and auto-restart
  - Background daemon health monitor thread (configurable interval, enable/disable at runtime)
  - `validate()` and `inspect()` via duck-typed provider calls
  - `cancel_all()` — cancels all active renders across all providers
  - `restart_provider()` — stops, re-registers, health-checks, and validates a provider
  - `shutdown()` — stops monitor, cancels renders, clears registry (idempotent)
  - `statistics` property — render counts, success/failure, durations, health checks
- **RecoveryPolicy** — Frozen dataclass controlling recovery behaviour (max retries, backoff, auto-restart)
- **RenderStatistics** — Mutable dataclass tracking render counts, durations, errors, health checks with `to_dict()` and `average_render_duration()`
- **ProviderEntry** — Internal bookkeeping for registered providers (provider, health, uptime, error count)
- **164 unit tests** covering all enums, dataclasses, registration, dispatch, recovery, health monitoring, cancellation, shutdown, statistics, thread safety, architecture compliance, and API surface
- **All 8,796 project tests pass** — zero regressions

### Changed

- `renderer/manager/__init__.py` — Exports ProviderEntry, RecoveryPolicy, RendererManager, RenderStatistics, RenderStatus
- `renderer/__init__.py` — Added manager types to `__all__`

---

## [0.32.0] — 2026-07-24

### Added — TASK-023 Milestone 3.2 — RustRendererProvider Refactor

**Refactored RustRendererProvider to delegate all IPC to RendererProcess + IpcClient, fixed --input/--output bug, added validate(), inspect(), is_healthy.**

- **Bug Fix** — Fixed `_build_command()` to spawn `[exe, --render]` (flag only); request JSON now goes via stdin through `RendererProcess.communicate()`, not as `--input`/`--output` CLI args
- **IPC Delegation** — All render/validate/inspect communication delegated to `RendererProcess` + `IpcClient`; provider no longer parses stdout, serialises JSON, or manages subprocess lifecycle
- **New Methods**:
  - `validate(request)` — validates a request via `--validate` flag + IPC
  - `inspect(request)` — inspects a request via `--inspect` flag + IPC, returns metadata dict
  - `is_healthy` property — checks executable discoverability without spawning a subprocess
- **Exception Translation** — All IPC errors (`RendererTimeoutError`, `RendererProcessError`, generic exceptions) mapped to `RendererProviderError` hierarchy; never leaked
- **CancellationToken** — Replaced `threading.Event` with `CancellationToken` from `process/` package
- **Removed** — `_deterministic_json()`, `_SubprocessResult`, `_execute_subprocess()`, `_parse_response()`, `_process_progress_lines()`, `_extract_last_json()`, `_build_result()` (superseded by M3.1 `ipc/` and `process/` packages)
- **136 unit tests** covering constructor, config, discovery, validation, version, health, render (success/errors/timeout/cancellation), command construction, IPC request building, validate, inspect, is_healthy, architecture compliance, public API, and edge cases
- **All 8,632 tests pass** — zero regressions

### Changed

- `providers/rust_provider.py` — Complete refactor (712 → ~777 lines, net new functionality)
- `providers/__init__.py` — Removed `_deterministic_json` export; cleaned up docstring

---

## [0.31.0] — 2026-07-24

### Added — TASK-023 Milestone 3.1 — IPC Layer (Python Integration)

**Python-side IPC protocol, subprocess lifecycle management, and exception hierarchy for Rust renderer communication.**

- **Exception Hierarchy** — 3 new exception classes:
  - `RendererTimeoutError(RendererProviderError)` — subprocess timeout (stage="timeout")
  - `RendererProcessError(RendererProviderError)` — process lifecycle error (stage="subprocess")
  - `RendererResponseError(RendererProviderError)` — invalid IPC response (stage="response_parse")
- **`ipc/` sub-package** — Typed IPC messages and communication:
  - `IpcRequest`, `IpcRequestOptions`, `IpcProgress`, `IpcSuccessResult`, `IpcErrorResult` — frozen dataclasses matching Rust wire format
  - `serialize_request()` — deterministic JSON serialisation (sorted keys, compact separators)
  - `IpcStdoutParser` — stdout line parser with progress callback forwarding
  - `IpcClient` — stateless typed IPC client (serialize → communicate → parse)
- **`process/` sub-package** — Subprocess lifecycle management:
  - `ProcessState` — 9-state lifecycle enum with validated transitions
  - `RendererProcess` — subprocess manager (start, communicate, shutdown, kill)
  - `CancellationToken` — thread-safe cancellation token
  - `TimeoutConfig` — configurable timeouts (render, health check, version, shutdown grace)
- **`RustProviderConfig` extended** — 6 new fields: `render_timeout_seconds`, `validate_flag`, `inspect_flag`, `verbose`, `trace`, `max_recovery_attempts`
- **223 unit tests** across 10 test files covering IPC messages, serialisation, parsing, client, state machine, process lifecycle, timeout, exceptions, config, and architecture compliance

### Changed

- Extended `renderer/__init__.py` with 15 new M3.1 exports in `__all__`

---

## [0.30.0] — 2026-07-24

### Added — TASK-023 Milestone 2 Complete — Rust Renderer Core (Production Ready)

**All 6 milestones (M2.1–M2.6) complete. 11 Rust crates, 1,679 Rust tests, 0 failures.**

- **M2.1 Core Infrastructure** — `renderer-core`: 6 modules (error, config, project, ipc, progress, deterministic), 91 tests
- **M2.2 Timeline & Frame Scheduler** — `renderer-timeline`: 6 modules (builder, schedule, segment, interpolation, frame_schedule), 212 tests
- **M2.3 Asset System** — 4 crates:
  - `renderer-image`: 9 modules (decode, cache, resize, validate, metadata, formats, loader, error), 253 tests
  - `renderer-motion`: 8 modules (transform, easing, motion, interpolator, keyframe, animation, validator, error), 292 tests
  - `renderer-effects`: 14 modules (blur, shadow, glow, color, opacity, crop, border, pipeline, validator, etc.), 273 tests
  - `renderer-compositor`: 9 modules (canvas, compositor, layer, frame, blend, pipeline, validator, error), 226 tests
- **M2.4 Frame Scheduler Integration** — TimelineBuilder produces FrameSchedule from Project+RuntimeConfig
- **M2.5 IPC & CLI** — `renderer-cli`: 8-stage pipeline, `--render/--validate/--inspect/--version/--health/--benchmark/--verbose/--trace`, 40 unit tests, 29 integration tests, 7 golden snapshots
- **M2.6 Production Hardening**:
  - `renderer-subtitle`: 4 modules (font, layout, render), 54 tests
  - `renderer-audio`: 3 modules (ffmpeg discovery, mixer), 42 tests
  - `renderer-encoder`: 5 modules (video, audio_enc, muxer, ffmpeg), 40 tests
  - `renderer-exporter`: 4 modules (verify, report, sidecar), 32 tests
  - 60 hardening tests (architecture compliance, stress 1000–5000 segments, determinism 10x, memory leak detection, edge cases)
  - 6 criterion benchmarks (validate, build, roundtrip)
  - CI pipeline (`.github/workflows/ci.yml`): Python lint/test + Rust fmt/clippy/test/build + AITL validation
  - 11 per-crate README.md files + workspace README

### Changed

- Removed `expect()` calls from `builder.rs` production code (replaced with `safe_f64_cmp`)
- Changed `convert_segment()` return type to `Result<TimelineSegment, TimelineError>`
- Added `--verbose` (DEBUG) and `--trace` (TRACE) CLI flags

---

## [0.29.0] — 2026-07-23

### Added — Rust Renderer Effects Engine Milestone 2.6 (TASK-023)

- **renderer-effects Crate** — 14 modules, 273 Rust tests + 8 doc-tests:
  - `error.rs`: `EffectError` enum (5 variants: InvalidParameter, UnsupportedEffect, MissingParameter, InvalidDimensions, Internal) with `From<EffectError> for RenderError` (maps to ValidationError with stage="effects")
  - `context.rs`: `EffectContext` — frame dimensions (width, height), `pixel_count()`, `byte_len()`, `dimensions()`, `Default` derive
  - `effect.rs`: `EffectType` enum (16 variants: Brightness, Contrast, Saturation, Gamma, Opacity, GaussianBlur, BoxBlur, DropShadow, Glow, ColorOverlay, Tint, Border, Crop, Grayscale, Invert, Sepia) with `from_name()` (case-insensitive, underscore-tolerant, "blur" shorthand), `all_names()`, `Display`, `as_str()`, serde; `Effect` struct with `EffectParams` tagged enum; 13 parameter structs (BrightnessParams, ContrastParams, SaturationParams, GammaParams, OpacityParams, BlurParams, BlurType, DropShadowParams, GlowParams, ColorOverlayParams, TintParams, BorderParams, CropParams); serde roundtrip for all types
  - `blur.rs`: Separable two-pass Gaussian and Box blur with binomial-weighted kernel, normalized, clamped boundary handling
  - `shadow.rs`: Drop shadow with alpha extraction → tint → blur → offset → Porter-Duff over compositing
  - `glow.rs`: Glow/bloom with luminance threshold → extract bright → blur → scale → screen blend
  - `color.rs`: 9 color effects — brightness, contrast, saturation, gamma, color_overlay, tint, grayscale, invert, sepia; all with f64 arithmetic and round()+clamp() for u8 output
  - `opacity.rs`: Alpha channel multiplier with factor clamped to [0.0, 1.0], preserves RGB
  - `crop.rs`: Crop with `CropResult { width, height, pixels }`, clamped coordinates, out-of-bounds handling
  - `border.rs`: Solid-color border with top/bottom/left/right drawing, center preservation
  - `pipeline.rs`: `EffectsPipeline` — ordered effect chain with `apply()`, `apply_with_context()` for dimension-changing effects (crop), type/params mismatch detection
  - `validator.rs`: `EffectValidator` — stateless pre-flight validation: finite checks, range checks, dimension checks for all 16 effects; `validate_effect()`, `validate_params()`, `validate_pipeline()`
  - `lib.rs`: `EffectsEngine` — high-level API: `validate()`, `validate_pipeline()`, `apply_single()`, `apply_single_with_context()`, `apply_pipeline()`, `apply_pipeline_with_context()`; wraps Validator → Pipeline; module declarations and public re-exports

- **Production Hardening**:
  - Fixed `pipeline.apply()` bug: crop effect referenced original `pixels`/`ctx` instead of current state — now correctly updates intermediate context
  - Architecture audit tests per module: no `unwrap()`, no `println!`, no `unsafe` in production code
  - Determinism tests: 10-run identical output for all effects and pipelines
  - Edge cases: empty frames, 1×1 frames, undersized pixel buffers, clamped crop coordinates
  - Clippy clean (-D warnings), rustfmt clean

- **Test Suite** — 273 Rust tests + 8 doc-tests in renderer-effects, ~1367+ total Rust tests across workspace

---

## [0.28.0] — 2026-07-22

### Added — Rust Renderer Compositor Milestone 2.5 (TASK-023)

- **renderer-compositor Crate** — 7 modules, 226 Rust tests + 10 doc-tests:
  - `error.rs`: `CompositionError` enum (7 variants: MissingAsset, InvalidLayer, InvalidDimensions, InvalidBlendMode, TransformFailure, FrameOverflow, Internal) with `From<CompositionError> for RenderError` (maps to ValidationError with stage="composition")
  - `blend.rs`: `BlendMode` enum (Normal, Multiply, Screen, Overlay, Darken, Lighten) with `from_name()` (case-insensitive, underscore-tolerant), `blend_pixel()` (Porter-Duff alpha compositing with correct blend math), `blend_buffers()`, serde, `all_names()`
  - `canvas.rs`: `Canvas` struct — RGBA8 framebuffer with `new()`/`try_new()`/`with_background()`, `set_pixel()`/`get_pixel()`, `clear()`, `resize()`, `copy_region()`, `pixels_mut()`/`into_pixels()`, `MAX_CANVAS_DIMENSION` (10,000), `MAX_CANVAS_BYTES` (400 MB)
  - `layer.rs`: `Layer` struct — `asset_id`, `pixels`, `blend_mode`, `opacity`, `z_order`, `offset_x/y`, `visible`, `set_pixel()`/`get_pixel()`, `apply_opacity_in_place()`, `fill()`, serde roundtrip
  - `frame.rs`: `FrameBuffer` struct — `frame_index` + Canvas wrapper, `with_background()`, `from_canvas()`, `set_pixel()`/`get_pixel()`
  - `pipeline.rs`: `CompositionPipeline` — deterministic z-order sorting (`(z_order, insertion_index)`), per-layer compositing with offset/opacity/blend, negative offset support, source/destination boundary clamping, invisible layer skip
  - `validator.rs`: `CompositionValidator` — stateless pre-flight checks: `validate_composition()`, `validate_canvas()`, `validate_layer()`, `validate_blend_mode()`, `validate_dimensions()`, `validate_frame_index()`, layer count scaling (100/500/1000 layers)
  - `compositor.rs`: `FrameComposer` — high-level API: `compose()`, `compose_with_background()`, `compose_into()`, `compose_unchecked()`, orchestrates Validator → Pipeline

- **Production Hardening**:
  - Fixed `blend_pixel()` bug: blended colors `br/bg/bb` were computed but Porter-Duff used raw source `sr/sg/sb` — now correctly uses blended colors
  - Negative offset compositing with source/destination boundary clamping
  - 10-run determinism tests for both `CompositionPipeline` and `FrameComposer`
  - Architecture audit tests per module: no `unwrap()`, no `println!`, no `unsafe` in production code
  - Stress tests: 100/500/1000 layers compose without error
  - `FrameBuffer::default()` uses `Canvas::default()` (no panic on 0×0)
  - `CompositionError` derives `PartialEq` + `Eq` for test assertions

- **Bug Fix**:
  - `blend_pixel()`: Porter-Duff "over" compositing was using raw source colors instead of blended colors for non-Normal blend modes. Multiply, Screen, Overlay, Darken, Lighten now produce correct output.

- **Test Suite** — 226 Rust tests + 10 doc-tests in renderer-compositor, 1094+ total Rust tests across workspace

---

## [0.27.0] — 2026-07-22

### Added — Rust Renderer Motion Engine Milestone 2.4 (TASK-023)

- **renderer-motion Crate** — 7 modules, 292 Rust tests:
  - `error.rs`: `MotionError` enum (10 variants: UnsupportedAnimationType, UnsupportedEasing, InvalidKeyframe, BrokenAnimationRange, DuplicateTimestamp, OutOfRange, TransformError, InvalidOpacity, NegativeScale, Internal) with `From<MotionError> for RenderError` (maps to ValidationError with stage="motion")
  - `keyframe.rs`: `Keyframe<T>` generic struct, `KeyframeProperty` enum (Opacity, Position, Rotation, Scale, AnchorPoint, Crop, Visible) with `property_type()`, `KeyframePropertyType` enum, serde support
  - `animation.rs`: `Animation` (AnimationType + keyframes + PropertyType), `AnimationType` enum (Linear, Static, EaseIn, EaseOut, EaseInOut, Bezier) with `from_name()` (case-insensitive, underscore-tolerant), `to_easing_function()`, `Display`
  - `easing.rs`: `EasingFunction` with `evaluate()` (Linear/Static/EaseIn/EaseOut/EaseInOut/Bezier with clamping), `BezierControlPoints`, `from_name()`, deterministic monotonic output
  - `interpolator.rs`: `Interpolator` — stateless keyframe interpolation with segment finding, linear/eased interpolation for all 7 property types (opacity f64, position f64×2, rotation f64, scale f64×2, anchor_point, crop, visible bool), time clamping before/after, error on empty animations
  - `transform.rs`: `Transform` (translate_x/y, scale_x/y, rotation, opacity, visible, anchor_point, crop), `TransformMatrix` (column-vector affine: [a,b; c,d] + [e,f], `multiply()`, `apply_point()`, `from_transform()`), `CropRect`, `AnchorPoint`
  - `motion.rs`: `MotionEngine` — stateless orchestrator with `evaluate()` (interpolate → merge → compose), `evaluate_at_frame()`, `compose()` (scale→rotate→translate compose order), `identity()` transform
  - `validator.rs`: `MotionValidator` — `validate_animation()` (ascending timestamps, non-empty keyframes, no duplicates) and `validate_animation_set()` (property type uniqueness), `ValidationError` detail model

- **Public API (frozen)**:
  - `Transform`, `TransformMatrix`, `CropRect`, `AnchorPoint`
  - `Keyframe<T>`, `KeyframeProperty`, `KeyframePropertyType`
  - `Animation`, `AnimationType`, `EasingFunction`, `BezierControlPoints`
  - `Interpolator::interpolate_property()`, `Interpolator::interpolate_transform()`
  - `MotionEngine::evaluate()`, `MotionEngine::evaluate_at_frame()`, `MotionEngine::compose()`, `MotionEngine::identity()`
  - `MotionValidator::validate_animation()`, `MotionValidator::validate_animation_set()`
  - `MotionError` (10 variants), `From<MotionError> for RenderError`

- **Production Hardening**:
  - `TransformMatrix::from_transform(&Transform)` — builds affine matrix via scale→rotate→translate compose order
  - Golden/snapshot tests — deterministic output for identity, translate, rotate 90/180, scale, scale+rotate, translate+rotate, nested compose, 1000-frame determinism, interpolation curves, matrix construction
  - Performance/scale benchmarks — 10/100/1000/10000 objects with correctness verification, order-independence determinism, compose order
  - Architecture audit tests — no forbidden patterns (TODO/FIXME/HACK/todo!/unimplemented!/println!) in production code, public types implement Debug+Clone, re-exports resolve
  - All `Interpolator`, `MotionValidator`, `MotionEngine` structs implement `Debug`

- **Test Suite** — 292 Rust tests + 10 doc-tests in renderer-motion, 868 total Rust tests across workspace
  - Animation (creation, duration, time coverage, static, serde round-trip, type parsing, Display)
  - Easing (all 6 modes, clamping, monotonicity, boundary values, determinism, FromStr parsing, Bezier defaults)
  - Keyframe (construction, clone, all 7 property types, serde round-trip, property_type)
  - Interpolator (all property types, time clamping, empty/mismatched errors, multi-segment, static/hold, determinism, 10x stability)
  - Transform (default identity, custom values, CropRect, serde round-trip, JSON key order, TransformMatrix operations — identity, multiply, rotation 90/180/360, scaling, determinant, apply_point, from_transform for identity/translate/scale/rotate/composition)
  - MotionEngine (evaluate at start/end/half/last, clamp before/after, empty returns identity, compose (empty/single/multiple translations/scales/rotations/opacity/visibility), deterministic 10x, 1000-frame animation, frame-based evaluation, ease_in/ease_out/ease_in_out, static animation, golden tests)
  - Validator (valid/invalid animations, timestamps, property ranges — opacity [0,1], rotation finite, scale > 0, NaN/infinity, property type uniqueness, error variants, Display formatting)
  - Architecture compliance (no unsafe, no unwrap in production, no println!, no TODO/FIXME across all 7 modules; Debug+Clone for all public types; re-exports resolve)
  - Performance benchmarks (10→10000 objects, compose correctness, order independence)

## [0.24.0] — 2026-07-22

### Added — Rust Renderer Core Infrastructure Milestone 2.1 (TASK-023)

- **Rust Workspace** (`renderer/`) — Cargo workspace with 10 member crates, edition 2021:
  - `renderer-core`: Error hierarchy, project model, config, IPC, progress, deterministic JSON
  - `renderer-cli`: Binary entry point with clap CLI (6 commands: --render, --validate, --inspect, --version, --health, --benchmark)
  - 8 stub crates (timeline, image, motion, effects, subtitle, audio, encoder, exporter)

- **renderer-core Crate** — 6 modules, 91 tests:
  - `error.rs`: `RenderError` enum (9 variants: Validation, Asset, Timeline, Decode, Encode, Io, Ipc, Ffmpeg, Internal), `Display`, `Error` trait, `From<std::io::Error>`, helper methods (stage, path, exit_code, variant_name, process_exit_code)
  - `project.rs`: Full AITL model (Project, Timeline, Scene, Track, Segment, Clip, CameraMotion, CameraKeyframe, Caption, WordTiming, CaptionStyle, Effect, TimeRange, RationalTime, Asset, RenderConfig, Resolution)
  - `config.rs`: RuntimeConfig, RequestOptions, Request (IPC input), `from_request()` builder
  - `progress.rs`: Stage enum (7 variants), ProgressReport, SuccessResult, ErrorResult, IpcOutput
  - `ipc.rs`: stdin/stdout IPC (read_request, write_progress, write_result, write_error_and_exit, write_success_and_exit)
  - `deterministic.rs`: Sorted-key JSON serialization (recursive key sorting, compact formatting)

- **renderer-cli Crate** — 10 tests:
  - Clap-based CLI with 6 flags (--render, --validate, --inspect, --version, --health, --benchmark)
  - Health check (FFmpeg subprocess), tracing to stderr, version JSON output
  - Skeleton render/validate/inspect handlers for M2.1

- **Test Suite** — 101 Rust tests (91 core + 10 CLI), 2 doc-tests, all passing
  - Architecture compliance (no unsafe, no unwrap in production, no TODO/FIXME/HACK)
  - Deterministic behavior (JSON serialization, project model round-trip)
  - Error hierarchy (construction, display, source chain, exit codes)
  - IPC protocol (request parsing, progress output, result serialization)

## [0.25.0] — 2026-07-22

### Added — Rust Renderer Timeline Engine Milestone 2.2 (TASK-023)

- **renderer-timeline Crate** — 5 modules, 212 Rust tests:
  - `interpolation.rs`: `InterpolationMode` enum (Linear, Hold, EaseIn, EaseOut, EaseInOut) with `apply()`, `interpolate_f64()`, `interpolate_position()`, `FromStr`, serde (kebab-case), deterministic monotonic evaluation
  - `segment.rs`: `TimelineSegment` — frame-accurate segment representation with frame coordinates, local frame mapping, normalized time, transition frames, z-order, asset references
  - `schedule.rs`: `FrameSchedule`, `FrameEntry`, `ActiveSegment`, `SceneBoundary`, `TrackSchedule` — full frame schedule data model with IndexMap for deterministic iteration
  - `frame_schedule.rs`: `FrameCursor` (range-aware iterator with seek, peek, reset) and `FrameRange` (bounded sub-range iteration)
  - `builder.rs`: `TimelineBuilder::build(Project, RuntimeConfig) → FrameSchedule` with `TimelineValidator` (scene overlap detection, segment bounds validation, scene continuity, 10K segment safety limit)

- **Test Suite** — 212 Rust tests + 2 doc-tests in renderer-timeline, 313 total Rust tests across workspace
  - Timeline validation (empty project, scene overlaps, segment bounds, duplicate IDs, negative start)
  - Frame schedule construction (empty, single scene, multi-scene, scene boundaries, local frames, FPS variants)
  - Interpolation (all 5 modes, clamping, determinism, monotonicity, serialization, FromStr parsing)
  - Cursor iteration (seek, range, peek, reset, determinism)
  - Architecture compliance (no unsafe, no unwrap, no TODO/FIXME across all 5 modules)

## [0.26.0] — 2026-07-22

### Added — Rust Renderer Image Asset System Milestone 2.3 (TASK-023)

- **renderer-image Crate** — 8 modules, 253 Rust tests:
  - `error.rs`: `ImageError` enum (8 variants: Asset, Decode, Validation, Io, UnsupportedFormat, DimensionsOutOfBounds, CorruptedFile, Internal) with `From<image::ImageError>`, `From<ImageError> for RenderError`, thiserror derives
  - `formats.rs`: `ImageFormat` (PNG, JPEG, WebP, BMP, TIFF) with magic-byte detection, extension detection, `to_image_format()`, MIME types, alpha support; `ColorSpace` (Luma, LumaAlpha, Rgb, Rgba, Bgr, Bgra) with `from_color_type()` mapping
  - `metadata.rs`: `ImageMetadata` (width, height, format, color_space, has_alpha, file_size) with `from_dynamic_image()`, `from_file()`, aspect_ratio, pixel_count, rgba_byte_size, dimensions_valid, serde round-trip
  - `decoder.rs`: `ImageDecoder` (file decode, bytes decode, format detection from extension and magic bytes), `DecodedImage` wrapping RgbaImage + metadata
  - `cache.rs`: `ImageCache` (HashMap-based, keyed by asset_id, stale detection via file_size), `CacheEntry`, `CacheKey` (path + file_size)
  - `resize.rs`: `ResizeEngine` with 4 modes (Fit, Fill, Stretch, Original) — center-crop for Fill, black-bar padding for Fit
  - `validator.rs`: `ImageValidator` (existence, non-empty, format, header, dimensions) with file and bytes validation
  - `loader.rs`: `ImageLoader` orchestrating validate → decode → cache → optional resize, with cache hit, staleness detection, batch loading

- **Test Suite** — 253 Rust tests + 6 doc-tests in renderer-image, 566 total Rust tests across workspace
  - Format detection (magic bytes, extension, all 5 formats, unknown, edge cases)
  - Decoder (PNG/JPEG/BMP decode, pixel data integrity, metadata extraction, corrupt data, empty data, max dimensions)
  - Cache (insert, get, remove, clear, staleness, overwrite, memory tracking, multiple assets)
  - Resize (all 4 modes, aspect ratio preservation, zero dimensions, 1x1 image, content center preservation)
  - Validator (file/bytes validation, non-existent, empty, corrupt, unsupported, dimensions, directory)
  - Loader (load, cache hit, staleness re-decode, load_and_resize, load_bytes, batch loading, memory tracking)
  - Error hierarchy (construction, Display, From conversions to RenderError, source chain)
  - Serialization (serde round-trip for ImageFormat, ColorSpace, ResizeMode, ImageMetadata)
  - Architecture compliance (no unsafe, no unwrap in production, no println!, no TODO/FIXME across all 8 modules)

## [0.23.0] — 2026-07-22

### Added — Rust Renderer Provider Milestone 1 Architecture & Subprocess Bridge (TASK-023)

- **Rust Renderer Provider** (`src/docshort/renderer/providers/`) — Python↔Rust subprocess bridge:
  - `base.py`: `RustProviderConfig` frozen dataclass (executable_path, timeout_seconds, search_paths, version_flag, health_flag, render_flag) + module constants
  - `rust_provider.py`: `RustRendererProvider` implementing `RendererProvider` protocol:
    - Executable discovery (explicit path → search_paths → system PATH, cached result)
    - Executable validation (file existence check)
    - Version detection (subprocess `--version` flag, stdout JSON parsing)
    - Health check (subprocess `--health` flag, stdout JSON parsing)
    - Render pipeline (stdin JSON → subprocess `--render` → stdout JSON, progress line extraction)
    - Cancellation (`threading.Event`-based cancel/reset)
    - Deterministic JSON serialization (sorted keys, compact separators)
    - Multi-line stdout parsing (finds last valid JSON line, progress lines skipped)
  - `__init__.py`: Package exports

- **Test Suite** (`src/tests/test_renderer_rust_provider.py`) — 148 tests across 35 test classes:
  - Constructor, RustProviderConfig frozen dataclass, config serialization (to_dict deterministic)
  - Executable discovery (explicit path, search_paths, system PATH, caching, not-found)
  - Executable validation (exists, missing file)
  - Version detection (success, error, timeout, OS error)
  - Health check (success, failure, timeout, OS error)
  - Render (returns RendererResult, output path, total frames, duration, metadata, options)
  - Subprocess errors (non-zero exit, file not found, OS error, cause preserved, stage metadata)
  - JSON parsing (invalid JSON, cause preserved, response_parse stage)
  - Timeout (provider error, cause preserved, correct stage)
  - Cancellation (cancel event, prevents render, reset, is_cancelled property)
  - Command construction (basic, with options, no options)
  - Deterministic JSON (sorted keys, no whitespace, nested sorted keys)
  - Progress callbacks (called, no callback, malformed line skipped, multiple lines)
  - Error translation (OS errors → RendererProviderError, never leaks subprocess/timeout/OS/JSON errors)
  - Deep copy (config, result metadata), immutability (frozen config, read-only executable)
  - Architecture compliance (no forbidden imports, no mutable globals, no print, no TODO/FIXME/HACK)
  - Public API (all methods/properties accessible), protocol compliance (satisfies RendererProvider)
  - Edge cases (empty stderr, large options, unicode paths, missing fields, zero exit + error JSON, None config)
  - Threading (cancel event thread-safe, cancel/reset from another thread)
  - Metadata deep-copy (independence, dict independence)

## [0.22.0] — 2026-07-22

### Added — Template Manager Milestone 4 Production Readiness (TASK-016)

- **Production Verification Test Suite** (`src/tests/test_template_production.py`) — 260 tests across 30 test classes:
  - End-to-end integration (registration, validation, discovery, load, search, export round-trip)
  - Discovery + loader integration (mixed format loading, metadata extraction, large collections)
  - Search integration (text search, filtering, pagination)
  - Import/export round-trip (YAML, JSON, all template types, large templates, special characters)
  - Built-in template loading (all 13 presets, IDs, types, metadata, structure)
  - Version compatibility (range validation, duplicates, schema checks)
  - Registry consistency (instance isolation, concurrent reads, duplicate prevention, clear)
  - Deterministic behavior (discovery ordering, search results, export, pagination)
  - Serialization round-trip (all 7 template types: dataclass, dict, JSON, YAML, metadata, summary, collection)
  - Deep-copy verification (every get_template/get_metadata returns independent copy)
  - Object immutability (frozen dataclasses resist mutation)
  - Performance benchmarks (100/500/1000 template load + search, all within thresholds)
  - Architecture compliance (no forbidden imports, no mutable globals, no print statements, no TODO/FIXME/HACK, no file I/O in core)
  - Public API stability (method signatures, property existence, return types)
  - Regression tests (no side-effects, no hidden caches, no global state mutation)
  - Large template collections (500 templates, 2000+ fields validated)
  - Invalid input robustness (bad YAML, bad JSON, empty files, malformed data)

### Added — Template Manager Milestone 3 Import/Export, Version Compatibility & Built-in Templates (TASK-016)

- **Version Checker** (`src/docshort/templates/versioning.py`) — VersionChecker class, semver range validation using `packaging` library, npm-style caret (`^1.0.0`) and tilde (`~1.2.0`) specifier conversion to PEP 440, exact version matching, duplicate version detection, schema compatibility checking
- **Template Import/Export** (`src/docshort/templates/import_export.py`) — TemplateImportExport class, YAML/JSON import from bytes/file, YAML/JSON export with deterministic sorted-key serialization, round-trip fidelity, pre-import validation, deep-copy isolation, auto-format detection from file extension
- **Built-in Templates** (`src/docshort/templates/builtin/`) — 13 preset YAML templates (youtube-short, documentary, educational, motivational, storytelling, news, tutorial, product-review, podcast, cinematic, slideshow, presentation, blank), all with `source=builtin` and valid metadata/content
- **BuiltinTemplates Manager** (`src/docshort/templates/builtin.py`) — BuiltinTemplates class, read-only discovery and loading of built-in presets, schema version compatibility checking, user templates override built-ins
- **Template Manager Extended** (`src/docshort/templates/template_manager.py`) — Added import_template(), import_file(), export_template(), export_file(), validate_file() methods; wired TemplateImportExport component
- **Package Exports Updated** (`src/docshort/templates/__init__.py`) — Added VersionChecker, TemplateImportExport, BuiltinTemplates to exports and sorted `__all__`
- **Test Suite** (3 new test files, 131 new tests, 455 total for Template Manager):
  - `test_template_import_export.py` — 50 tests: YAML/JSON import, file import, YAML/JSON export, file export, round-trip, validation, deep-copy isolation
  - `test_template_versioning.py` — 38 tests: version parsing, compatibility checking, caret/tilde conversion, range checking, duplicate detection
  - `test_template_builtin.py` — 43 tests: discovery, listing, metadata, loading, path resolution, integration

- **Template Discovery** (`src/docshort/templates/discovery.py`) — TemplateDiscovery class, non-recursive filesystem scanning for YAML/JSON template files, metadata extraction, hidden file skipping, file size limits, multi-directory discovery, deterministic ordering, first-discovered-wins for duplicate IDs
- **Template Loader** (`src/docshort/templates/loader.py`) — TemplateLoader class, YAML/JSON parsing via yaml.safe_load/json.loads, file loading with validation and registration, safe loading with error recording, directory batch loading, format detection from file extension
- **Template Search Engine** (`src/docshort/templates/search_engine.py`) — TemplateSearchEngine class, case-insensitive text search across name/description/tags/author, structured filtering by type/source/tags/status/visibility/version range, pagination with limit/offset, deterministic result ordering
- **Template Manager Extended** (`src/docshort/templates/template_manager.py`) — Added discover(), discover_from(), search(), search_text(), filter(), refresh() methods; wired Discovery, Loader, and SearchEngine components
- **Package Exports Updated** (`src/docshort/templates/__init__.py`) — Added TemplateDiscovery, TemplateLoader, TemplateSearchEngine to exports and sorted `__all__`
- **Test Suite** (3 new test files, 109 new tests, 324 total for Template Manager):
  - `test_template_discovery.py` — 27 tests: directory scanning, file detection, YAML/JSON/mixed formats, hidden files, edge cases, idempotency
  - `test_template_loader.py` — 25 tests: YAML/JSON parsing, file loading, safe loading, directory loading, error handling
  - `test_template_search.py` — 45 tests: text search, structured queries, filtering, pagination, determinism, edge cases
  - `test_template_manager.py` — 12 new tests: discover(), discover_from(), search(), search_text(), filter(), refresh() orchestration

### Changed

- `CURRENT_STATE.md` — Updated to v0.22.0; TASK-016 M4 complete; 8273 total tests
- `ROADMAP_STATUS.md` — Template Manager updated to Complete
- `SESSION_LOG.md` — Session 034 (TASK-016 M4)

### Added — Template Manager Milestone 1 Core Infrastructure (TASK-016)

- **Template Models** (`src/docshort/templates/models.py`) — 5 enums (TemplateType, TemplateSource, TemplateStatus, TemplateVisibility, CompatibilityLevel), 7 frozen dataclasses (TemplateMetadata, Template, TemplateSummary, TemplateCollection, TemplateSearchQuery, TemplateSearchResult, TemplateValidationResult, TemplateValidationIssue), TemplateState (mutable), 10 module-level constants, ContentStructureByType mapping
- **Template Exceptions** (`src/docshort/templates/exceptions.py`) — 7 exception classes (TemplateError base, TemplateNotFoundError, TemplateValidationError, TemplateDuplicateError, TemplateImportError, TemplateExportError, TemplateIOError, TemplateCompatibilityError), single `except TemplateError` catches all
- **Template Validator** (`src/docshort/templates/validator.py`) — TemplateValidator class with 17 rule codes (TV-001 through TV-017), metadata validation, content validation, variables validation, examples validation, side-effect-free, deterministic
- **Template Registry** (`src/docshort/templates/registry.py`) — TemplateRegistry class, instance-scoped in-memory storage, add/get/remove/has/clear/count/all_ids/all_states, by_type/by_source/by_tag filters, duplicate detection
- **Template Manager** (`src/docshort/templates/template_manager.py`) — TemplateManager orchestration class, register/unregister/get_template/get_metadata/validate_template/list_templates/has/count/clear, config integration, deep-copy returns, side-effect-free validation
- **Package Exports** (`src/docshort/templates/__init__.py`) — Sorted `__all__` with 35 public names
- **Test Suite** (5 test files, 215 tests):
  - `test_template_models.py` — 95 tests: enum values, frozen dataclasses, deep copy, deterministic serialization, architecture boundary checks
  - `test_template_exceptions.py` — 35 tests: construction, hierarchy, catchable by base
  - `test_template_validator.py` — 50 tests: all 17 rule codes, content/variables/examples validation, side-effect-free
  - `test_template_registry.py` — 30 tests: CRUD, filters, duplicate detection, instance-scoped
  - `test_template_manager.py` — 45 tests: orchestration, config, deep-copy isolation, deterministic listing, architecture compliance

### Changed

- `CURRENT_STATE.md` — Updated to v0.22.0; TASK-016 M1 complete; 7773 total tests
- `ROADMAP_STATUS.md` — Template Manager updated to Milestone 1
- `SESSION_LOG.md` — Session 001 (TASK-016 M1)

---

## [0.21.0] — 2026-07-21

### Added — Plugin Manager Production Readiness (TASK-015 Milestone 4)

- **Production Test Suite** (`src/tests/test_plugin_production.py`) — 161 tests across 10 production verification test classes:
  - `TestM4LifecycleOrchestration` (12 tests) — Full lifecycle: initialize → register → load → enable → disable → unload → shutdown. Covers lifecycle hooks, capability/dependency integration, health reports, unregistration, error recovery, and error-state shutdown behavior.
  - `TestM4DeterministicBehavior` (9 tests) — Deterministic plugin ordering, capability lookup (100x repeat), dependency resolution, statistics output, empty-manager determinism, and consistent list output across calls.
  - `TestM4FailureIsolation` (7 tests) — Invalid entry points don't corrupt registry, cascading failures don't spread, ERROR status isolation, error metadata preservation, clean unload after failure, health reports for failed plugins, multiple concurrent failures.
  - `TestM4APIStability` (12 tests) — `__all__` exports match sorted expectations, all names importable, public method surface stable, PluginRegistration/PluginHealthReport immutability, all PluginStatus/PluginHealthStatus enum members present, no private attributes in `__all__`.
  - `TestM4ThreadSafety` (8 tests) — Concurrent register, get, statistics, list_plugins, get_by_capability, and unregister from 8 threads simultaneously.
  - `TestM4PerformanceBenchmarks` (5 tests) — Bulk registration (1000 plugins <500ms), capability lookup (100 plugins, 100 lookups <100ms), chain resolution, deterministic sorting (200 plugins), list operations.
  - `TestM4SerializationRoundTrip` (10 tests) — PluginRegistration, PluginDescriptor, PluginHealthReport, PluginStatistics all survive to_dict/from_dict round-trips.
  - `TestM4ObjectImmutability` (7 tests) — PluginRegistration/PluginDescriptor/PluginMetadata are frozen dataclasses; deep-copy independence; metadata shallow-referenced in `__post_init__`, deep-copied in `to_dict()`.
  - `TestM4ArchitectureCompliance` (5 tests) — No forbidden imports (script_generator, ai_director, renderer, etc.), no `importlib` in plugin code, allowed imports only, `__all__` is sorted ASCII, no bare `except:`.
  - `TestM4RegressionCriticalPaths` (16 tests) — Unregistered plugin health, double-load idempotent, disable-while-disabled, enable-while-enabled, bulk register + load, unregister nonexistent plugin, state transitions, metadata preservation through lifecycle, statistics accuracy, registrations snapshots, exception hierarchy correctness, architecture audit of production tests.
  - `TestM4ExceptionHierarchy` (7 tests) — All 8 exception classes catchable by PluginManagerError, hierarchy verification, no stray exceptions.

### Changed

- `CURRENT_STATE.md` — Updated to v0.21.0; TASK-015 Plugin Manager M4 complete; 7558 total tests
- `ROADMAP_STATUS.md` — Plugin Manager updated to Milestone 4 (Complete)
- `CHANGELOG.md` — This entry

## [0.20.0] — 2026-07-21

### Added — Plugin Manager Dependencies & Versioning (TASK-015 Milestone 3)

- **Capability Registry** (`src/docshort/plugins/capability_registry.py`) — `CapabilityRegistry` class for capability-based plugin lookup. Methods: `register()`, `unregister()`, `unregister_capability()`, `get_by_capability()` (returns sorted plugin IDs), `get_all_capabilities()`, `has_capability()`, `has_plugin_capability()`, `clear()`, `count_plugins()`, `capability_types()`, `plugin_capabilities()`. Stores `CapabilityType → set[PluginID]` mapping. Deterministic ordering via `sorted()` on all lookups.
- **Dependency Resolver** (`src/docshort/plugins/dependency_resolver.py`) — `PluginDependencyResolver` class for topological sort of plugin dependency graphs. Methods: `resolve()` (Kahn's algorithm with deterministic tie-breaking), `detect_cycles()` (DFS-based cycle detection), `get_load_order()` (subset-aware loading). Raises `PluginDependencyError` on missing/unknown/circular dependencies. `PluginDependencyResolverError` extends `PluginManagerError`.
- **Updated Exceptions** (`src/docshort/plugins/exceptions.py`) — Added `PluginDependencyError` (with `dependency` attribute), `PluginCompatibilityError` (with `required`/`actual` attributes), `PluginIsolationError`. 8 exception classes total.
- **Updated Manager** (`src/docshort/plugins/manager.py`) — `PluginManager` constructor now accepts `api_version: str | None` for version compatibility checking. New methods: `get_by_capability()` (delegates to CapabilityRegistry), `register_capabilities()` (bulk capability registration), `resolve_dependencies()` (delegates to PluginDependencyResolver), `check_compatibility()` (checks all registered plugins against host API version), `initialize()` / `shutdown()` lifecycle hooks. `_check_compatibility()` standalone helper uses `packaging.specifiers.SpecifierSet` for semver range parsing.
- **Updated Exports** (`src/docshort/plugins/__init__.py`) — `__all__` expanded from 23 to 28 names: added `CapabilityRegistry`, `PluginDependencyResolver`, `PluginDependencyError`, `PluginCompatibilityError`, `PluginIsolationError`.

- **Plugin Manager Tests** (2 new test files, ~116 new M3 tests):
  - `test_capability_registry.py` — 49 tests: construction, register (single/multiple/duplicates), unregister, unregister_capability, get_by_capability (sorted, empty, non-existent), get_all_capabilities, has_capability, has_plugin_capability, clear, count_plugins, capability_types, plugin_capabilities, edge cases (many capabilities, re-register, single-plugin multi-capability)
  - `test_dependency_resolver.py` — 54 tests: construction, resolve (linear/diamond/tree/empty/single/circular/self-ref), detect_cycles (single/diamond/chain/no-cycle), get_load_order (subset/all), missing/unknown dependencies, large graphs (100 plugins), architecture boundaries (no forbidden imports, no importlib, allowed imports only)
  - Updated `test_plugin_manager.py` — ~13 new M3 tests: TestCapabilityLookup (single/multiple/non-existent), TestDependencyResolution (linear/empty/circular), TestVersionCompatibility (compatible/incompatible/no-version/unparseable), architecture boundaries for new files

### Changed

- `CURRENT_STATE.md` — Updated to v0.20.0; TASK-015 Plugin Manager M3 complete; 7397 total tests
- `ROADMAP_STATUS.md` — Plugin Manager updated to Milestone 3
- `CHANGELOG.md` — This entry

## [0.19.0] — 2026-07-21

### Added — Plugin Manager Discovery & Loading (TASK-015 Milestone 2)

- **Plugin Discovery** (`src/docshort/plugins/discovery.py`) — Filesystem scanning for plugin descriptors. `PluginDiscovery` class with `discover()`, `discover_all()`, `scan_directory()`. TOML parsing via `tomli`/`tomllib` compatibility shim. `_parse_toml()`, `_parse_descriptor_file()`, `_build_descriptor()`, `_sort_descriptors()` internal helpers. Discovers `plugin.toml` files, parses into `PluginDescriptor` objects, skips invalid descriptors with warnings, deterministic ordering (sorted by ID, then version). No plugin modules imported during discovery. Python 3.10+ compatible.
- **Plugin Loading** (`src/docshort/plugins/loader.py`) — Importlib-based plugin module loading. `PluginLoader` class with `load()`, `load_all()`, `unload()`, `enable()`, `disable()`, `health_check()`. `_parse_entry_point()` for module:Class parsing. `_validate_plugin_class()` for concrete class + zero-arg `__init__` validation. `_validate_transition()` for lifecycle state machine enforcement. Uses `importlib.import_module()`, `time.perf_counter()` for load timing, `contextlib.suppress` for isolation. Lifecycle hooks: `initialize()` on enable, `shutdown()` on unload, `health_check()` for health reports. Plugin isolation: failures wrapped in error state, never crash the loader.
- **Updated Models** (`src/docshort/plugins/models.py`) — Added `PluginHealthReport` (frozen dataclass: plugin_id, status, healthy, load_time_ms, error_message, memory_mb, capabilities, dependencies_met; with `to_dict()`/`from_dict()` roundtrip) and `CompatibilityReport` (frozen dataclass: plugin_id, compatible, required, actual, reason; with `to_dict()`/`from_dict()` roundtrip).
- **Updated Registry** (`src/docshort/plugins/registry.py`) — Added `update_state(plugin_id, state)` method for modifying plugin state post-registration.
- **Updated Manager** (`src/docshort/plugins/manager.py`) — Added discovery/loading delegation methods: `discover_from()`, `discover_all()`, `load()`, `load_all()`, `unload()`, `enable()`, `disable()`, `health()`, `health_all()`, `list_enabled()`. Delegates to `PluginDiscovery` and `PluginLoader` instances.
- **Updated Exports** (`src/docshort/plugins/__init__.py`) — `__all__` expanded from 18 to 23 names: added `CompatibilityReport`, `PLUGIN_DESCRIPTOR_FILE`, `PluginDiscovery`, `PluginHealthReport`, `PluginLoader`, `validate_plugin_descriptor`.

- **Plugin Manager Tests** (2 new test files, 1 new helper module, 120 new M2 tests):
  - `test_plugin_discovery.py` — 42 tests: construction, discover (valid/empty/nonexistent/deterministic/sorted/invalid TOML), discover_all (multiple dirs/deduplication/sorting), scan_directory, TOML parsing, `_parse_descriptor_file`, `_build_descriptor` (capabilities/dependencies/tags), `_sort_descriptors`, integration (roundtrip/idempotent/complex TOML), constants, architecture boundaries (forbidden imports, no direct domain imports)
  - `test_plugin_loader.py` — 78 tests: construction, `_parse_entry_point` (valid/single-level/invalid format), `_validate_plugin_class` (valid/abstract/protocol/required args), `_validate_transition` (all valid/invalid transitions), load (valid/module/class errors/load time/enabled flag/traceback/already-loaded), load_all, unload (shutdown hooks/failing shutdown), enable (initialize hooks/failing initialize), disable, health_check (hooks/failing hooks), lifecycle (full cycle/error isolation), architecture boundaries (importlib usage), edge cases (many loads/error isolation/concurrent loads)
  - `test_valid_plugin.py` — 8 test plugin classes: `ValidPlugin`, `RequiresArgPlugin`, `LifecyclePlugin`, `HealthCheckPlugin`, `FailingShutdownPlugin`, `FailingInitializePlugin`, `FailingHealthCheckPlugin`, `AbstractPlugin`
  - Updated `conftest.py` — Added `sys.path` insertion for `src/tests` to support importlib-based test plugin loading
  - Updated `test_plugin_manager.py` — Modified `test_no_importlib_in_plugins` to exempt `loader.py` from the importlib ban

### Changed

- `CURRENT_STATE.md` — Updated to v0.19.0; TASK-015 Plugin Manager M2 complete; 7281 total tests
- `ROADMAP_STATUS.md` — Plugin Manager updated to Milestone 2
- `CHANGELOG.md` — This entry

## [0.18.0] — 2026-07-21

### Added — Plugin Manager Core Infrastructure (TASK-015 Milestone 1)

- **Plugin Manager Package** (`src/docshort/plugins/`) — Generic, domain-agnostic plugin infrastructure. Protocol-Deferred design: validates only concrete class and zero-arg `__init__`, NOT capability protocols. No singleton, no global registry, deterministic ordering.
  - **Exception Hierarchy** (`src/docshort/plugins/exceptions.py`) — `PluginManagerError` base with `PluginValidationError` (with `field`, `plugin_id`), `PluginRegistrationError` (with `plugin_id`), `PluginLoadError` (with `plugin_id`, preserves `__cause__`), `PluginStateError` (with `plugin_id`). Clean hierarchy, documented attributes.
  - **Immutable Models** (`src/docshort/plugins/models.py`) — `PluginStatus` enum (6 members: DISCOVERED, LOADED, ENABLED, DISABLED, ERROR, UNLOADED), `PluginCapabilityType` enum (10 members), `PluginMetadata` (frozen, 15 fields, `__post_init__` validation, `to_dict`/`from_dict`), `PluginCapability` (frozen, informational `protocol` field), `PluginDescriptor` (frozen, `to_metadata()` conversion), `PluginRegistration` (frozen), `PluginStatistics` (frozen), `PluginState` (mutable, `to_registration()` snapshot). All support deterministic serialization roundtrip. Metadata dict deep-copied to prevent aliasing.
  - **Validator** (`src/docshort/plugins/validator.py`) — `validate_plugin_metadata()` with structural checks: required fields (non-empty), ID format (lowercase, hyphens/underscores, max 64 chars), version format (semver MAJOR.MINOR.PATCH, no leading zeros), entry point format (`module.path:ClassName`). `validate_plugin_descriptor()` converts descriptor to metadata bypassing `__post_init__` to produce proper `PluginValidationError`. `validate_plugin_registration()` checks status/error_message consistency. Capability types NOT validated (domain-specific, deferred to consumers).
  - **Registry** (`src/docshort/plugins/registry.py`) — `PluginRegistry` class with `register()`, `unregister()`, `get()`, `contains()`, `all_plugins()` (deterministic sorted by ID), `count()`, `clear()`, `statistics()`, `sorted_ids()`, `registrations()`, `ids_by_status()`. Thread-safe registration, raises `PluginRegistrationError` on duplicates.
  - **Manager** (`src/docshort/plugins/manager.py`) — `PluginManager` orchestration class with `register()`, `unregister()`, `get()`, `list_plugins()`, `statistics()`, `clear()`, `contains()`, `count()`, `registrations()`, `list_by_status()`, `validate_registration()`. Delegates to `PluginRegistry` for storage, runs full validation pipeline on register.
  - **Module Exports** (`src/docshort/plugins/__init__.py`) — `__all__` sorted alphabetically with 18 names covering all public types.

- **Plugin Manager Tests** (4 test files, 249 tests):
  - `test_plugin_models.py` — 73 tests: enums (PluginStatus, PluginCapabilityType), PluginMetadata (construction, validation, immutability, serialization, round-trip, deep copy), PluginCapability, PluginDescriptor (to_metadata, serialization), PluginRegistration, PluginStatistics, PluginState (mutable fields, to_registration), architecture boundaries (AST-based forbidden imports for all 5 source files), module exports
  - `test_plugin_validator.py` — 57 tests: validate_plugin_metadata (required fields, ID format, version format, entry point format, error attributes), validate_plugin_descriptor (empty fields, invalid ID, error propagation), validate_plugin_registration (status consistency, error_message rules, metadata delegation), edge cases (all optional fields, first-failure semantics)
  - `test_plugin_registry.py` — 53 tests: register/unregister/get/contains/all_plugins/count/clear/sorted_ids/statistics/registrations/ids_by_status, deterministic ordering (100x identical), object identity, edge cases
  - `test_plugin_manager.py` — 66 tests: full manager API, exception hierarchy, architecture boundaries (forbidden imports, no importlib, no singleton), public API, repeated calls, clear, statistics

### Changed

- `CURRENT_STATE.md` — Updated to v0.18.0; TASK-015 Plugin Manager M1 complete; 7161 total tests
- `ROADMAP_STATUS.md` — Plugin Manager updated to Milestone 1
- `CHANGELOG.md` — This entry

## [0.17.0] — 2026-07-21

### Added — AITL Validator Production Hardening (TASK-013 Milestone 4)

- **AITL Validator Production Verification** (`src/docshort/validate/`) — Milestone 4: production hardening, performance benchmarks, full documentation
  - `test_validate_milestone4.py` — 175 new production verification tests covering:
    - Summary statistics: aggregation correctness, by_severity/by_category/by_module sums, sorted keys, frozen dataclass (20 tests)
    - validated_items and checked_rules tracking across all modes (15 tests)
    - schema_version detection for all variants (10 tests)
    - Execution timing accuracy (5 tests)
    - End-to-end validation: full AITL through all stages, typed models, convenience functions (15 tests)
    - Large document performance: 50/100 scenes, 200+ segments, <5s validation (10 tests)
    - Plugin hooks: add_stage with start/end/before/after, error handling, ordering (15 tests)
    - Error propagation: exception hierarchy, catchability, I/O errors (10 tests)
    - Public API contract: __all__ sorted, complete, importable (9 tests)
    - Module docstring verification (3 tests)
    - No TODO/FIXME/HACK in source files (5 tests)
    - Architecture audit: forbidden imports for ALL modules (10 tests)
    - Determinism: 10x/50x/100x identical reports (8 tests)
    - Export readiness edge cases for each level (11 tests)
    - Object counts correctness (8 tests)
    - Full regression: Milestone 1-3 stages still working (15 tests)

### Changed

- `CURRENT_STATE.md` — Updated to v0.17.0; TASK-013 AITL Validator Milestone 4 complete; 6912 total tests
- `ROADMAP_STATUS.md` — AITL Validator updated to Complete (TASK-013)
- `CHANGELOG.md` — This entry

## [0.16.0] — 2026-07-21

### Added — Renderer Frame Composition Engine (TASK-022 Milestone 3)

- **Frame Composition Engine** (`src/docshort/renderer/`) — 5 new source modules:
  - **Frame Models** (`src/docshort/renderer/frame_models.py`) — `LayerType` (5 types: BACKGROUND, IMAGE, TEXT, SUBTITLE, OVERLAY), `LayerOrder` (IntEnum: BACKGROUND=0, FOREGROUND=1000, OVERLAY=2000), `FrameLayer`, `TextLayout`, `SubtitleLayout`, `FrameComposition`, `RenderedFrame` — all frozen dataclasses with `__post_init__` validation, `to_dict()`/`from_dict()` serialization.
  - **Layer Engine** (`src/docshort/renderer/layer_engine.py`) — `composite_layers()` with PIL alpha compositing, `validate_layer_order()` (no duplicate z_index/layer_type pairs, BACKGROUND z_index < FOREGROUND), `apply_opacity()` (alpha multiplier with RGBA conversion), `sort_layers()` (deterministic by z_index + layer_type).
  - **Text Renderer** (`src/docshort/renderer/text_renderer.py`) — `draw_text()` with font loading (TTF/OTF), word-wrapping, left/center/right alignment, stroke/outline, opacity via RGBA conversion, `load_font()` (falls back to default Pillow font), `wrap_text()` (whitespace-boundary word-wrap), `measure_text()`.
  - **Subtitle Renderer** (`src/docshort/renderer/subtitle_renderer.py`) — `draw_subtitles()` with multiline support, centre alignment, bottom/top positioning, safe margins (margin_bottom, margin_sides), stroke/outline, opacity, `calculate_subtitle_position()`.
  - **Frame Composer** (`src/docshort/renderer/frame_composer.py`) — `FrameComposer` class (stateless orchestration), pipeline: validate layers → composite image layers → draw text → draw subtitles → `RenderedFrame`. `create_blank_frame()` convenience function, `compose_frame()` convenience function.

- **Updated Renderer Orchestration** (`src/docshort/renderer/renderer.py`) — `Renderer` now accepts optional `AssetLoader` and `FrameComposer`. When `FrameComposer` is provided, the pipeline becomes: validate → compose frames → return. Backward compatible: provider-only pipeline unchanged.
- **Updated `__init__.py`** — `__all__` sorted alphabetically, 36 exports including all M3 symbols.

- **Frame Composition Tests** (5 test files, 225 tests):
  - `test_frame_models.py` — 57 tests: enums, FrameLayer/TextLayout/SubtitleLayout/FrameComposition/RenderedFrame construction, validation, serialization round-trips, immutability, architecture boundaries
  - `test_layer_engine.py` — 56 tests: background creation, layer compositing (basic, ordering, opacity, types), validate_layer_order, apply_opacity, sort_layers, determinism, edge cases
  - `test_text_renderer.py` — 48 tests: draw_text (basic, alignment, wrapping, stroke, opacity), load_font, wrap_text, measure_text, internal helpers, determinism, error handling
  - `test_subtitle_renderer.py` — 39 tests: draw_subtitles (basic, multiline, positioning, alignment, margins, opacity, stroke), calculate_subtitle_position, error handling, determinism
  - `test_frame_composer.py` — 25 tests: compose_frame (basic, multi-element, repeated calls, state), convenience function, determinism, error handling, public API, architecture boundaries (AST-based forbidden import checks)

### Changed

- `__init__.py` — Added M3 exports, sorted `__all__` alphabetically
- `renderer.py` — Added `asset_loader` and `frame_composer` constructor params, composition pipeline path
- `CURRENT_STATE.md` — Updated to v0.16.0; Renderer Frame Composition Engine (TASK-022 M3) complete; stats updated (+5 source, +5 test files, +225 tests)
- `ROADMAP_STATUS.md` — Renderer Python Module updated to Milestones 1, 2, 3 complete
- `CHANGELOG.md` — This entry

## [0.15.0] — 2026-07-20

### Added — Renderer Asset Loader Subsystem (TASK-022 Milestone 2)

- **Asset Loader Subsystem** (`src/docshort/renderer/`) — 4 new source modules:
  - **Exception Hierarchy** (`src/docshort/renderer/asset_exceptions.py`) — `AssetLoadError(RendererError)` base with 4 subtypes: `AssetNotFoundError`, `AssetValidationError`, `UnsupportedAssetError`, `CorruptAssetError`. All with optional `stage`/`path` attributes.
  - **Asset Models** (`src/docshort/renderer/asset_models.py`) — `AssetKind`/`AssetStatus` str enums, `AssetMetadata`, `ImageAsset`, `VideoAsset`, `AudioAsset`, `FontAsset`, `LoadedAsset` frozen dataclasses. All with `__post_init__` validation, `to_dict`/`from_dict` serialization. `LoadedAsset.from_specific()` creates from specific asset types.
  - **Asset Validator** (`src/docshort/renderer/asset_validator.py`) — `validate_asset()` with first-failure semantics: file existence → extension check → non-empty check. `SUPPORTED_EXTENSIONS` dict maps 12 extensions to `AssetKind`.
  - **Asset Loader** (`src/docshort/renderer/asset_loader.py`) — `AssetLoader` class with `load()` (generic dispatch by extension) + `load_image()` (Pillow), `load_video()` (OpenCV with graceful fallback), `load_audio()` (wave for WAV, header parsing for MP3/OGG), `load_font()` (binary name table parsing). Helper functions for codec extraction, file size, stem parsing. Convenience `load_asset()` function.

- **Asset Loader Tests** (4 test files, 239 tests):
  - `test_asset_exceptions.py` — 34 tests: hierarchy, catchability, stage/path attributes, architecture boundaries
  - `test_asset_models.py` — 86 tests: enums, all 6 dataclass types (construction, validation, immutability, serialization, from_specific), architecture boundaries
  - `test_asset_validator.py` — 38 tests: extension mapping, supported check, file existence, extension validation, non-empty check, full validation, edge cases, architecture boundaries
  - `test_asset_loader.py` — 81 tests: constructor, generic dispatch, image/video/audio/font loading, error handling, metadata correctness, immutability, serialization, determinism, repeated calls, public API, architecture separation, forbidden imports, helpers, edge cases

### Changed

- `__init__.py` — Updated with Asset Loader exports, `__all__` extended to 29 names
- `CURRENT_STATE.md` — Updated to v0.15.0; Renderer Asset Loader (TASK-022 M2) complete; stats updated (+4 source, +4 test files, +239 tests)
- `ROADMAP_STATUS.md` — Renderer Python Module updated to Milestone 2 complete
- `CHANGELOG.md` — This entry

## [0.14.0] — 2026-07-20

### Added — Renderer Python Module (TASK-022 Milestone 1)

- **Renderer Package** (`src/docshort/renderer/`) — Minimal Python control interface for the Rust rendering engine. Mirrors Narration module structure exactly (exceptions, models, provider, validator, orchestration).
  - **Exception Hierarchy** (`src/docshort/renderer/exceptions.py`) — `RendererError` base with three subtypes: `RendererValidationError` (with `stage`, `path`), `RendererProviderError` (with `stage`, `path`), `RendererInternalError` (with `stage`, `path`). All accept optional `stage` and `path` attributes for error context.
  - **Immutable Models** (`src/docshort/renderer/models.py`) — `RendererRequest` (frozen, `input_path`, `output_path`, `options`, `to_dict`/`from_dict`), `RendererProgress` (frozen, `stage`, `current`, `total`, `to_dict`/`from_dict`), `RendererResult` (frozen, `success`, `output_path`, `duration_seconds`, `total_frames`, `metadata`, `to_dict`/`from_dict`). All with `__post_init__` validation and `FrozenInstanceError` on mutation attempts.
  - **RendererProvider Protocol** (`src/docshort/renderer/provider.py`) — `@runtime_checkable` protocol with single method `render(request, progress_callback=None) -> RendererResult`. Supports structural subtyping via `isinstance()`.
  - **Validator** (`src/docshort/renderer/validator.py`) — `validate_renderer_request()` validates `input_path` (non-empty), `output_path` (non-empty), `options` (None or dict). First-failure semantics — raises `RendererValidationError` with `stage="validation"` and `path` set to the failing field name.
  - **Renderer** (`src/docshort/renderer/renderer.py`) — Orchestration class implementing the pipeline: `validate_renderer_request()` → `provider.render()`. Constructor validates provider via protocol check. `render()` delegates to validator then provider, wraps unexpected exceptions in `RendererInternalError` with `__cause__` preserved, builds result metadata from request. Satisfies `RendererProvider` protocol.

- **Renderer Tests** (5 test files, 207 tests):
  - `test_renderer_exceptions.py` — 15 tests: exception hierarchy, attributes, architecture boundaries
  - `test_renderer_models.py` — 44 tests: construction, validation, immutability, serialization round-trips, architecture boundaries
  - `test_renderer_provider.py` — 11 tests: protocol definition, method signature, `isinstance` checking, architecture boundaries
  - `test_renderer_validator.py` — 17 tests: field validation, first-failure semantics, exception attributes, architecture boundaries
  - `test_renderer.py` — 120 tests: constructor, protocol compliance, validator/provider delegation, pipeline success, metadata, repeated calls, determinism, object identity, exception chaining, timing, serialization, architecture separation, forbidden imports, code quality, edge cases

### Changed

- `CURRENT_STATE.md` — Updated to v0.14.0; Renderer Python module (TASK-022 M1) complete; stats updated (120 source files, 5,742 tests)
- `ROADMAP_STATUS.md` — Renderer Python module added with Milestone 1 complete
- `CHANGELOG.md` — This entry

## [0.13.0] — 2026-07-20

### Added — Narration Generator Orchestration (TASK-021 Milestone 4)

- **NarrationGenerator** (`src/docshort/narration/narration_generator.py`) — Public orchestration API coordinating `validate_narration_request()`, `NarrationBuilder.build()`, and `NarrationProvider.generate()` into a single deterministic pipeline.
  - **Pipeline Flow**: `NarrationRequest` → `validate_narration_request()` → `NarrationBuilder.build()` → `NarrationProvider.generate()` → `NarrationGenerationResult`
  - **Provider Validation**: Constructor validates provider is non-None and satisfies `NarrationProvider` protocol via `isinstance()` check (Structural subtyping, `@runtime_checkable`)
  - **Exception Handling**: `NarrationValidationError` and `NarrationProviderError` propagate unchanged; all other exceptions wrapped in `NarrationInternalError` with `__cause__` preserved
  - **Timing**: `time.perf_counter()` for wall-clock measurement; stored in `NarrationGenerationResult.generation_time` as seconds
  - **Metadata**: Built from request fields (`language`, `voice`, `speed`, `pitch`, `volume`, `sample_rate`) deep-copied from `request.metadata`; never mutates input
  - **Architecture**: No TTS library imports, no Kokoro/Provider internals, no Renderer/Workflow/Timeline/AIDirector/Cache knowledge, no file I/O, no async, no threading

- **M4 Tests** (`src/tests/test_narration_generator.py`) — 144 tests across 34 test classes:
  - `TestConstructor` (15 tests) — Valid/invalid providers, custom names, no extra state, validation errors
  - `TestProtocolCompliance` (3 tests) — Structural subtyping via `NarrationProvider` protocol
  - `TestValidatorDelegation` (3 tests) — Delegation to `validate_narration_request()`, propagation & pipeline stop
  - `TestBuilderDelegation` (3 tests) — Delegation to `NarrationBuilder.build()`, error propagation & pipeline stop
  - `TestProviderDelegation` (3 tests) — Provider call, error propagation, exact request identity
  - `TestSuccessfulPipeline` (6 tests) — Full pipeline, asset, provider/model names, timing, pipeline order
  - `TestMetadataPreservation` (3 tests) — Request fields, metadata preservation, base key presence
  - `TestDeepCopyVerification` (3 tests) — Deep-copy isolation, no mutation, independent calls
  - `TestRepeatedCalls` (3 tests) — Repeated execution, provider call count
  - `TestDeterminism` (2 tests) — Identical requests, metadata determinism
  - `TestObjectIdentity` (2 tests) — New result per call, asset identity
  - `TestExceptionChaining` (8 tests) — Wrapping, cause preservation, non-double-wrapping
  - `TestTimingAccuracy` (4 tests) — Non-negative, perf_counter, float type, real delay
  - `TestSerialization` (2 tests) — to_dict round-trip, expected keys
  - `TestPublicAPI` (3 tests) — Method existence, public attribute names
  - `TestArchitectureSeparation` (9 tests) — Forbidden TTS/network/file/JSON/cache/renderer/workflow/timeline/director imports
  - `TestForbiddenImports` (1 test) — No specific provider implementations
  - `TestNoGlobals`, `TestNoMutation`, `TestNoTodoFixmeHack` (7 tests) — Code quality
  - `TestValidateProviderHelper` (8 tests) — Validation helper edge cases
  - `TestBuildResultMetadata` (12 tests) — Metadata builder field inclusion
  - `TestEdgeCases` (4 tests) — Empty/nested/large/special metadata
  - `TestProviderMockBehavior` (3 tests) — Call counts, no-call on error
  - `TestModuleDocstring` (3 tests) — Documentation standards
  - `TestConstructorEdgeCases` (7 tests) — Edge cases for constructor params
  - `TestAdditionalPipelineBehavior` (4 tests) — Asset segment/duration/language/voice preservation
  - `TestMetadataMergeEdgeCases` (5 tests) — Key overwrite, None/list/bool values
  - `TestProviderErrorDetails` (3 tests) — Stage/path/None in errors
  - `TestTimingPrecision` (2 tests) — Full pipeline timing, seconds not ms
  - `TestNarrationGeneratorAsProvider` (2 tests) — Protocol satisfaction
  - `TestMetadataSpecialValues` (4 tests) — Float/tuple/set/mixed type metadata
  - `TestProviderResultMetadataIsolation` (1 test) — Generator metadata replaces provider metadata
  - `TestErrorEdgeCases` (6 tests) — TypeError/IndexError/AttributeError/ZeroDivisionError/OSError wrapping

## [0.12.0] — 2026-07-18

### Added — AI Director Orchestration Pipeline (TASK-018 Milestone 2)

- **Full Pipeline Implementation** (`src/docshort/ai_director/director.py`) — Complete AIDirector orchestration pipeline wiring ScriptGenerator, ScenePlanner, and TimelineGenerator into a deterministic end-to-end pipeline.
  - **Pipeline Flow**: DirectorRequest → validate_director_request() → ScriptGenerator.generate() → ScenePlanner.plan() → TimelineGenerator.generate() → DirectorResult
  - **Data Transformation**: Director bridges public model types between stages: DirectorRequest → ScriptGenerationRequest, ScriptGenerationResult → ScenePlanRequest, StoryPlanningResult (planner) → StoryPlan (timeline), DirectorRequest → ProjectPlan (defaults)
  - **Progress Reporting**: Deterministic progress at milestones 0→20→50→80→100% (7 updates: stage start/end pairs + COMPLETE)
  - **Cancellation**: Cooperative cancellation checked before each stage; cancelled=True returns CANCELLED result with zero stages
  - **Exception Handling**: Validation errors propagate unchanged; downstream errors wrapped as AIDirectorExecutionError with __cause__ preserved
  - **Timing**: time.perf_counter() for total and per-stage timing; stored in DirectorResult.total_time_ms and ExecutionSummary.duration_ms
  - **Metadata**: Deep-copied at all pipeline boundaries to prevent mutation; None metadata stays None
  - **Architecture**: Only public model imports from downstream modules; no business logic, no provider imports, no file I/O, no async, no threading

- **M2 Tests** (`src/tests/test_ai_director.py`) — 53 new tests across 7 new test classes (328 total AI Director tests):
  - `TestDeterminism` (6 tests) — 100x identical runs, same generation_id format, same stage summaries, same progress updates, same serialization, same downstream calls
  - `TestMetadataDeepCopy` (6 tests) — Metadata not mutated, script/scene/project receive copies, None stays None, nested deep-copied
  - `TestCooperativeCancellation` (6 tests) — No calls when cancelled, zero stages, None downstream, frozen result, request identity preserved
  - `TestObjectIdentityProtection` (6 tests) — Request identity, downstream identity, tuple immutability, multiple directors independent, frozen result
  - `TestExceptionPropagation` (12 tests) — Exact type preservation, __cause__ chaining, stage in exception, failure stops downstream
  - `TestTiming` (5 tests) — Non-negative time, total includes stages, perf_counter usage, cancelled timing
  - `TestArchitectureCompliance` (7 tests) — No business logic, no global state, public APIs only, no file I/O, no JSON ops, constructor doesn't start pipeline

- **Bug Fixes**:
  - `_copy_metadata()` now uses `copy.deepcopy()` instead of `dict()` to prevent nested dict mutation through shared references
  - Progress values corrected from 0→33→66→100 to spec-required 0→20→50→80→100

### Changed

- `CURRENT_STATE.md` — Updated to v0.12.0; AI Director Milestone 2 complete; stats updated (4,973 tests)
- `ROADMAP_STATUS.md` — AI Director updated to Milestone 2
- `CHANGELOG.md` — This entry

---

## [0.11.0] — 2026-07-17

### Added — Workflow Engine Production Readiness (TASK-017 Milestone 4)

- **Production Verification Tests** (`src/tests/test_workflow/test_workflow_production.py`) — 124 tests across 12 test classes verifying production-readiness of the Workflow Engine. No new features or API changes — comprehensive verification only.
  - **End-to-End Integration** (10 tests): Full execute() pipeline, request preservation, unique workflow IDs, timing, metadata handling, director invocation count.
  - **Checkpoint-Resume Integration** (10 tests): Full execute→checkpoint→resume cycle, request data preservation in checkpoints, resume from each stage, terminal checkpoint recovery, request reconstruction from checkpoint data.
  - **Cancellation Integration** (6 tests): Cancellation before execute, after validation, between director and finalizing, during resume, summary preservation, director_result preservation.
  - **Progress Reporting Integration** (8 tests): Full progress sequence, monotonic percentages, start at 0/100, WorkflowProgress type verification, resume progress from checkpoint.
  - **Exception Propagation** (13 tests): Director exceptions wrapped as WorkflowExecutionError with __cause__ preserved, validation errors propagated unchanged with stage/path, checkpoint resume validation errors, exception hierarchy catchability.
  - **Performance Benchmarks** (7 tests): execute <100ms, 100 requests <5s, resume <100ms, checkpoint creation <10ms, large metadata handling, 1000-execution memory leak check, checkpoint serialization <10ms.
  - **Deterministic Behavior** (6 tests): Identical structure from identical inputs, deterministic validation rejection, deterministic _next_stage/_is_terminal/_stage_progress_percent.
  - **Serialization Roundtrip** (12 tests): WorkflowRequest/StageSummary/Checkpoint/Summary/Result to_dict/from_dict and JSON encode/decode, sorted key determinism, None director_result, checkpoint data payload.
  - **Object Immutability** (8 tests): All frozen dataclasses reject mutation, metadata shared reference (not deep-copied in __post_init__), deep-copied in to_dict().
  - **Architecture Compliance** (8 tests): No forbidden imports, no domain imports in models, AI Director models-only import, no async, no print() in executable code, no bare except, no file I/O, no random.
  - **API Stability** (14 tests): __all__ exports match imports (AST parsing for both Assign and AnnAssign), all public methods/properties exist, WorkflowStage/WorkflowStatus member completeness, to_dict support, exception/model importability.
  - **Regression Guards** (22 tests): Edge cases for empty metadata, default request fields, checkpoint progress bounds, None director rejection, whitespace-only field validation, negative/zero duration, language code validation, multiple engine instances, empty stages, checkpoint without data.

### Added — Workflow Engine Checkpoints, Resume & Recovery (TASK-017 Milestone 3)

- **Checkpoint Creation** (`src/docshort/workflow/engine.py`) — `create_checkpoint()` builds a `WorkflowCheckpoint` from a `WorkflowResult`, embedding the original `WorkflowRequest` in `checkpoint.data["request"]` for faithful resume. Propagates `error_message` and `error_type` from failed stage summaries to checkpoint fields.
- **Resume Orchestration** (`src/docshort/workflow/engine.py`) — `resume(checkpoint)` continues from the next incomplete stage without re-running completed stages. Uses `_next_stage()` pure function with `_STAGE_ORDER` for stage sequencing. `_rebuild_request_from_checkpoint()` faithfully reconstructs `WorkflowRequest` from checkpoint data or falls back to minimal defaults.
- **Recovery Results** (`src/docshort/workflow/engine.py`) — `_build_recovery_result()` constructs `WorkflowResult` from terminal checkpoints (COMPLETED/FAILED/CANCELLED). Resume progress starts from checkpoint value, never restarts.
- **Pure Functions** (`src/docshort/workflow/engine.py`) — `_next_stage()` (deterministic stage progression), `_is_terminal()` (terminal status check), `_STAGE_ORDER` (single source of truth for stage ordering).
- **Checkpoint Model Enhancement** (`src/docshort/workflow/models.py`) — `WorkflowCheckpoint` gained `status`, `progress_percent`, `stage_summaries`, `director_result`, `error_message`, `error_type` fields. `__post_init__` validates `progress_percent` in [0.0, 100.0]. Full `to_dict()`/`from_dict()` serialization with stage_summaries roundtrip.
- **M3 Tests** — 16 new test classes (Sections 38-53): TestM3CheckpointCreation, TestM3ResumeAfterValidation, TestM3ResumeAfterAIDirector, TestM3CompletedWorkflowResume, TestM3FailedWorkflowResume, TestM3CancelledWorkflowResume, TestM3DeterministicCheckpoints, TestM3ImmutableCheckpoints, TestM3RepeatedResume, TestM3ObjectIdentity, TestM3ExceptionChaining, TestM3ArchitectureAudit, TestM3ForbiddenImports, TestM3PublicAPI, TestM3ProgressAfterResume, TestM3CheckpointDataPayload.

### Changed

- `CURRENT_STATE.md` — Updated to v0.10.0; Workflow Engine Milestone 3 complete; stats updated (114 source files, 4,589 tests)
- `ROADMAP_STATUS.md` — Updated Workflow Engine status to complete with M3
- `CHANGELOG.md` — This entry

---

## [0.9.0] — 2026-07-17

### Added — Workflow Engine Public API & Architecture (TASK-017 Milestone 1)

- **Workflow Package** (`src/docshort/workflow/`) — Highest orchestration layer for the DocShort platform. Milestone 1 provides the public architecture skeleton with no implementation logic.
- **Exception Hierarchy** (`src/docshort/workflow/exceptions.py`) — `WorkflowError` base with three subtypes: `WorkflowValidationError` (with `path`), `WorkflowExecutionError` (with `path`, preserves `__cause__`), `WorkflowInternalError` (no `path`). Clean, documented hierarchy.
- **Immutable Models** (`src/docshort/workflow/models.py`) — `WorkflowRequest` (frozen dataclass, `to_dict`/`from_dict`), `WorkflowResult` (frozen, auto-generated `workflow_id`, `stages_completed` tuple, `stage_summaries` tuple), `WorkflowStageSummary` (frozen), `WorkflowProgress` (frozen), `WorkflowCheckpoint` (frozen, auto-generated `checkpoint_id`), `WorkflowSummary` (frozen), `WorkflowStage` enum (2 members), `WorkflowStatus` enum (5 members). All models support deterministic serialization roundtrip.
- **WorkflowEngine Class** (`src/docshort/workflow/engine.py`) — Constructor requires 1 mandatory dep (`ai_director`) and 2 optional (`asset_manager=None`, `cache=None`). Validates non-None required deps at construction time. `execute()` validates request, checks cancellation, runs AI Director stage, emits progress callbacks, wraps downstream errors as `WorkflowExecutionError` with `__cause__` preserved, returns `WorkflowResult`.
- **validate_workflow_request()** (`src/docshort/workflow/engine.py`) — Workflow-level validation: non-empty `project_id`, `prompt`, `style`, `audience`, `tone`; valid ISO 639-1 `language`; positive `target_duration_seconds`. Whitespace-only strings pass `__post_init__` but fail validation here.
- **Workflow Tests** (`src/tests/test_workflow/test_workflow.py`) — 254 tests across 24 test classes covering: module structure, exception hierarchy, enums, WorkflowRequest (construction, validation, immutability, serialization), WorkflowStageSummary, WorkflowProgress, WorkflowCheckpoint, WorkflowSummary, WorkflowResult (construction, immutability, serialization), WorkflowEngine constructor, dependency validation, validate_workflow_request, architecture boundaries, module exports, deterministic serialization, object identity, docstrings, pipeline execution, error handling, cancellation, progress reporting, deterministic output, public API, architecture boundaries M2, no technical debt.

### Added — Workflow Engine Orchestration Pipeline (TASK-017 Milestone 2)

- **State Transitions** (`src/docshort/workflow/models.py`) — `WorkflowStatus` expanded: CREATED → VALIDATING → RUNNING → COMPLETED/FAILED/CANCELLED. `WorkflowStage` expanded: VALIDATION → AI_DIRECTOR → FINALIZING → COMPLETE. `WorkflowSummary` model added to `WorkflowResult` for summary snapshot in result.
- **Orchestration Pipeline** (`src/docshort/workflow/engine.py`) — Full 3-stage pipeline: validation → AI Director → finalizing → complete marker. `_execute_validation()` calls `validate_workflow_request()`. `_execute_ai_director()` converts `WorkflowRequest` → `DirectorRequest`, calls `ai_director.generate()`. `_execute_finalizing()` is a no-op placeholder for M3+ aggregation.
- **Progress Reporting** — Deterministic progress: VALIDATION start=0%, end=25%; AI_DIRECTOR start=25%, end=75%; FINALIZING start=75%, end=100%; COMPLETE marker. `_stage_progress_percent()` implements the mapping.
- **Cancellation Propagation** — Cooperative cancellation checked after validation and after AI Director stages. Never interrupts downstream modules. `_build_cancelled_result()` and `_build_failed_result()` construct typed results.
- **Result Aggregation** — `WorkflowResult` now includes `summary: WorkflowSummary` field with workflow_id, status, current_stage, progress_percent, started_at_ms, elapsed_ms. `from_dict` properly deserializes `WorkflowSummary` enums.
- **Error Handling** — All downstream errors wrapped as `WorkflowExecutionError` with `__cause__` preserved. Stage failures produce `FAILED` status with descriptive messages.
- **M2 Tests** — 362 tests across 37 test classes. New M2 classes: TestStateTransitions, TestValidationStage, TestFinalizingStage, TestWorkflowSummaryInResult, TestM2ProgressPercentages, TestM2Cancellation, TestM2WorkflowStage, TestM2WorkflowStatus, TestM2ResultAggregation, TestM2DeterministicExecution, TestM2ErrorHandling, TestM2ArchitectureAudit, TestM2PublicAPI. Architecture audit: all 18 criteria PASS.

### Changed

- `CURRENT_STATE.md` — Updated to v0.9.0; Workflow Engine Milestone 2 complete; stats updated (114 source files, 4,589 tests)
- `ROADMAP_STATUS.md` — Updated Workflow Engine, AI Director, Scene Planner, Cache System statuses
- `CHANGELOG.md` — This entry

---

## [0.8.0] — 2026-07-17

### Added — AI Director Public API & Architecture (TASK-018 Milestone 1)

- **AI Director Package** (`src/docshort/ai_director/`) — Orchestration layer for the generation pipeline. Milestone 1 provides the public architecture skeleton with no implementation logic.
- **Exception Hierarchy** (`src/docshort/ai_director/exceptions.py`) — `AIDirectorError` base with three subtypes: `AIDirectorValidationError` (with `path`), `AIDirectorExecutionError` (with `path`, preserves `__cause__`), `AIDirectorInternalError` (no `path`). Clean, documented hierarchy.
- **Immutable Models** (`src/docshort/ai_director/models.py`) — `DirectorRequest` (frozen dataclass, `to_dict`/`from_dict`), `DirectorResult` (frozen, auto-generated `generation_id`, `stages_completed` tuple, `stage_summaries` tuple), `ExecutionSummary` (frozen), `ProgressUpdate` (frozen), `DirectorStage` enum (4 members), `DirectorStatus` enum (5 members). All models support deterministic serialization roundtrip.
- **AIDirector Class** (`src/docshort/ai_director/director.py`) — Constructor requires 3 mandatory deps (`script_generator`, `scene_planner`, `timeline_generator`) and 2 optional (`asset_manager=None`, `cache=None`). Validates non-None required deps at construction time. `generate()` validates request then raises `NotImplementedError` (skeleton). Properties expose all dependency references.
- **validate_director_request()** (`src/docshort/ai_director/director.py`) — Director-level validation: non-empty `project_id`, `prompt`, `style`, `audience`, `tone`; valid ISO 639-1 `language`; positive `duration`. Whitespace-only strings pass `__post_init__` but fail validation here.
- **AI Director Tests** (`src/tests/test_ai_director.py`) — 151 tests across 15 test classes covering: module structure, exception hierarchy, enums, DirectorRequest (construction, validation, immutability, serialization), ExecutionSummary, ProgressUpdate, DirectorResult, AIDirector constructor, `generate()` skeleton, `validate_director_request`, architecture boundaries (no domain imports, no provider/cache/rendering/prompt logic), module exports, deterministic serialization, object identity, docstrings.

### Changed

- `CURRENT_STATE.md` — Updated to v0.8.0; AI Director Milestone 1 complete; stats updated (110 source files, 4,227 tests)
- `CHANGELOG.md` — This entry

---

## [0.7.0] — 2026-07-17

### Added — Cache System Foundation (TASK-014 Milestone 1)

- **Cache Class** (`src/docshort/cache/manager.py`) — Main public API with get/put/contains/remove/clear/stats. Thread-safe, supports TTL, LRU eviction, namespace prefixing, and custom CacheStore backends.
- **MemoryStore** (`src/docshort/cache/memory_store.py`) — In-memory LRU cache using OrderedDict with O(1) access and eviction. Thread-safe via threading.Lock.
- **CacheStore Protocol** (`src/docshort/cache/store.py`) — Runtime-checkable protocol enabling future disk/Redis/cloud backends without changing the Cache API.
- **Cache Key Generation** (`src/docshort/cache/key.py`) — Deterministic SHA-256 key computation with optional namespace prefixing.
- **CacheEntry Model** (`src/docshort/cache/models.py`) — Frozen dataclass wrapping cached values with metadata (TTL, timestamps, size). Supports to_dict/from_dict serialization.
- **CacheStats Model** (`src/docshort/cache/models.py`) — Frozen dataclass tracking hits, misses, insertions, evictions, current_size, max_size. Supports to_dict/from_dict serialization.
- **Cache Exceptions** (`src/docshort/cache/exceptions.py`) — CacheError hierarchy: CacheError → CacheKeyError, CacheStoreError.
- **Cache Tests** (`src/tests/test_cache.py`) — 140 tests covering: module structure (9), public API (11), exception hierarchy (10), key generation (12), CacheEntry model (12), CacheStats model (5), MemoryStore operations (13), MemoryStore thread safety (3), Cache basic operations (11), Cache statistics (8), Cache TTL (7), Cache namespaces (5), Cache value types (8), Cache LRU eviction (3), Cache determinism (2), Cache custom store (1), Cache error handling (3), architecture boundaries (7), estimate_size (4), integration (4).

### Added — Cache Generator Integration (TASK-014 Milestone 2)

- **ScriptGenerator Cache Integration** (`src/docshort/script_generator/script_generator.py`) — Optional `Cache` parameter in constructor; deterministic cache key from `ScriptGenerationRequest.to_dict()`; cache check before pipeline; cache store on success only; deep-copy on cache hit. Namespace: `"script_generator"`.
- **ScenePlanner Cache Integration** (`src/docshort/planner/scene_planner.py`) — Optional `Cache` parameter in constructor; deterministic cache key from `ScenePlanRequest.to_dict()`; same cache-hit/store pattern. Namespace: `"scene_planner"`.
- **TimelineGenerator Cache Integration** (`src/docshort/timeline_generator/generator.py`) — Optional `Cache` parameter in constructor; deterministic cache key from `dataclasses.asdict()` on `ProjectPlan` and `StoryPlan`; same cache-hit/store pattern. Namespace: `"timeline_generator"`.
- **Cache + Generator Integration Tests** (`src/tests/test_cache_generator_integration.py`) — 127 tests across 40 test classes covering: basic cache hit/miss, repeated generation (provider called once), cache expiration, cache invalidation, statistics tracking, deterministic cache keys, immutable cached objects (deep copy), object identity, provider not called on cache hit, no caching on validation/provider/internal error, no duplicated cache logic, architecture boundaries (Cache module isolation, generator imports).

### Changed

- `CURRENT_STATE.md` — Updated to v0.7.0; Cache System Milestone 2 complete; stats updated (108 source files, 4,076 tests)
- `CHANGELOG.md` — This entry

---

## [0.6.0] — 2026-07-17

### Added — Scene Planner Orchestration Integration (TASK-020 Milestone 4)

- **ScenePlanner Orchestration** (`src/docshort/planner/scene_planner.py`) — Full end-to-end pipeline: validate → prompt builder → LLM provider → response parser → validate → StoryPlanningResult. Stateless orchestrator with dependency injection via LLMProvider protocol.
- **StoryPlanningResult** (`src/docshort/planner/models.py`) — Frozen dataclass wrapping StoryPlan with metadata (provider, model, generation_time_ms, request, raw_response); full to_dict/from_dict serialization roundtrip.
- **Orchestration Tests** (`src/tests/test_scene_planner.py`) — 169 tests covering: module structure (6), public API (12), LLMProvider protocol (6), legacy ScenePlanningProvider (5), exception hierarchy (14), forbidden imports (2), no markers (3), architecture separation (8), model conformance (5), constructor (6), protocol compliance (4), validator delegation (5), prompt builder delegation (4), provider delegation (2), response parser delegation (3), story validator delegation (2), successful pipeline (12), validation failure (5), provider failure (5), metadata preservation (3), immutable inputs (2), deterministic behavior (2), repeated calls (3), object identity (3), exception chaining (3), serialization (7), orchestration public API (12), architecture separation orchestration (22), pipeline integration (7), StoryPlanningResult (5)

### Added — LLM Provider Implementations (TASK-020 Milestone 3B)

- **LLMProvider Protocol** (`src/docshort/planner/llm_provider.py`) — Single-method protocol: `generate(prompt: str) -> str`
- **OllamaProvider** (`src/docshort/planner/providers/ollama_provider.py`) — httpx POST to `/api/generate`, stream=false, ScenePlannerProviderError translation
- **OpenAIProvider** (`src/docshort/planner/providers/openai_provider.py`) — openai.OpenAI() client, chat completions, ScenePlannerProviderError translation
- **GeminiProvider** (`src/docshort/planner/providers/gemini_provider.py`) — genai.Client(api_key=...), generate_content(), ScenePlannerProviderError translation
- **Provider Base** (`src/docshort/planner/providers/base.py`) — validate_prompt(), translate_provider_error(), provider name constants
- **Provider Tests** — 263 tests: Ollama (76), OpenAI (94), Gemini (93)

### Added — Scene Planner Prompt Builder & Response Parser (TASK-020 Milestone 3A)

- **ScenePromptBuilder** (`src/docshort/planner/prompt_builder.py`) — Deterministic prompt construction from ScenePlanRequest; 10-section prompt structure; zero randomness
- **SceneResponseParser** (`src/docshort/planner/response_parser.py`) — Deterministic JSON parsing with field normalization, type coercion, defaults, and error recovery
- **Parser & Builder Tests** — 177 tests: prompt builder (76), response parser (101)

### Changed

- `src/docshort/planner/prompt_builder.py` — Eliminated duplicated constant definitions; imports canonical constants from models.py
- `src/docshort/planner/exceptions.py` — Added `ScenePlannerProviderError` (with path/stage attributes)
- `src/docshort/planner/__init__.py` — Updated with StoryPlanningResult, LLMProvider, and provider exports
- `CURRENT_STATE.md` — Updated to v0.6.0; Scene Planner marked complete; stats updated (101 source files, 3,810 tests)
- `CHANGELOG.md` — This entry

---

## [0.5.0] — 2026-07-16

### Added — Timeline Generator Production Readiness (TASK-013B Milestone 12C)

- **End-to-End Integration Tests** (`src/tests/test_integration_pipeline.py`) — 48 tests covering full pipeline: minimal project, single/multi-scene, narration, subtitles, captions, transitions, multiple EFFECT tracks, unicode, empty optional fields, large project (100 scenes), serialization roundtrip, serialization stability, public API stability, determinism, architecture compliance
- **Error Propagation Tests** (`src/tests/test_error_cases.py`) — 47 tests covering exception hierarchy, `__init__` errors, `generate()` errors, `validate_plan()` never-raises guarantee, `TimelineBuilder` errors, `ValidationAdapter` errors, exception chaining, planning validator rules, `GenerationReporter` errors
- **Performance Benchmarks** (`src/tests/test_performance.py`) — 10 tests covering 10/50/100/500 scenes, complex scenes, multiple shots, linear scaling validation, memory usage boundedness, no-randomness verification

### Added — Multi-Effect Track Support (TASK-013B Milestone 12B)

- **Multi-Effect Track Tests** (`src/tests/test_multi_effect_verification.py`) — 66 tests verifying multiple `EFFECT` track types (drop-shadow, glow, color-grade, blur, chroma-key), round-robin distribution, overlap prevention, performance characteristics, edge cases
- **Track Allocation** (`src/docshort/timeline_generator/track_allocator.py`) — Modified to handle multiple `EFFECT` track types with round-robin distribution across `drop-shadow`, `glow`, `color-grade`, `blur`, `chroma-key`
- **Segment Factory** (`src/docshort/timeline_generator/segment_factory.py`) — Modified to assign effect segments to correct tracks using round-robin

### Changed

- `CURRENT_STATE.md` — Updated to v0.5.0; Timeline Generator marked production-ready; stats updated (105 source files, 2,244+ tests)
- `ROADMAP_STATUS.md` — Timeline Generator marked complete; Sprint 3 marked complete; Phase 2 updated
- `CHANGELOG.md` — This entry

### Added — Timeline Generator Specification (TASK-013)

- **Timeline Generator Specification** (`TASK-013_TIMELINE_GENERATOR.md`) — 37-section specification, v2.0, approved by CTO Architecture Review
- **Architecture Discovery** (`TASK-013_ARCHITECTURE_DISCOVERY.md`) — Initial architecture analysis and placement decisions

### Changed

- `TASK_QUEUE.md` — Updated TASK-013 from "AITL Validator" to "Timeline Generator"; added TASK-013B; removed TASK-022 (merged into TASK-013)
- `CURRENT_STATE.md` — Updated to v0.4.0; Sprint 3 status; TASK-012 and TASK-013 marked complete
- `CHANGELOG.md` — This entry

---

## [0.3.0] — 2026-07-13

### Added — Asset Manager Implementation (TASK-011B)

- **Asset Types & Models** (`src/docshort/assets/types.py`) — `AssetType`, `AssetStatus`, `OwnerType` enums; MIME/extension mappings; `ResolverProtocol`; state transition table
- **Asset Dataclass** (`src/docshort/assets/models.py`) — Immutable + mutable field separation; `to_dict()`/`from_dict()` serialization; 12-field constructor
- **Asset Exceptions** (`src/docshort/assets/exceptions.py`) — 12 exception classes: `AssetError` → `ProjectError`; covers validation, security, duplicate, state, not-found, checksum, type, size, URI, import, export, registry errors
- **Checksum Verification** (`src/docshort/assets/checksum.py`) — SHA-256 computation, verification, content hashing
- **Asset Validation** (`src/docshort/assets/validator.py`) — URI validation (6 schemes), MIME type validation, filename security, path traversal prevention
- **URI Resolution** (`src/docshort/assets/resolver.py`) — `ResolverRegistry` with typed resolvers; `LocalResolver` (path safety), `RemoteResolver` (HTTPS-only)
- **Asset Discovery** (`src/docshort/assets/discovery.py`) — Unregistered file discovery, classification, asset info preparation
- **Asset Registry** (`src/docshort/assets/registry.py`) — `asset_index.json` CRUD with atomic save, write-through persistence, deduplication
- **Asset Manager** (`src/docshort/assets/manager.py`) — Full lifecycle API: import, export, list, find, validate, remove, discover; state machine enforcement; close hook; ~1030 lines
- **Asset Tests** (`src/tests/test_assets.py`) — 146 unit tests covering all 10 modules: types, models, exceptions, checksum, validator, resolver, discovery, registry, manager, end-to-end

### Added — Asset Manager Integration (TASK-011C)

- **CLI Asset Commands** (`src/docshort/cli/commands/asset.py`) — 7 commands: `import`, `list`, `info`, `validate`, `export`, `remove`, `discover`; JSON + human-readable output; `_get_asset_manager()` helper
- **CLI Wiring** (`src/docshort/cli/app.py`) — Asset subparser with 7 subcommands; `_dispatch_asset()` function; updated docstring and imports
- **Integration Tests** (`src/tests/test_asset_integration.py`) — 38 tests across 8 classes: full lifecycle, ProjectManager integration, ConfigManager integration, CLI integration, error handling, state machine, checksum verification, serialization

### Added — Configuration Extensions (TASK-011A)

- **AssetConfig Extensions** (`src/docshort/config/models.py`) — 4 new fields: `supported_mime_types`, `dedup_mode`, `max_file_size_mb`, `strict_mime_check`; validator for `dedup_mode` enum
- **Source URI Schemes** (`src/docshort/project/models.py`) — Extended `source_uri` allowed schemes to include all AITL URI types

### Changed

- `CURRENT_STATE.md` — Updated to reflect Sprint 2 completion (v0.3.0)
- `ROADMAP_STATUS.md` — Updated all phase statuses; Phase 1 marked complete
- `TASK_QUEUE.md` — Rebuilt with accurate task dependencies, sprint assignments, completion status
- `COMPLETED_TASKS.md` — Added all Sprint 2 tasks (TASK-007 through TASK-011C)
- `SPRINTS.md` — Added Sprint 2 summary; Sprint 3 planned
- `CHANGELOG.md` — This entry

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
- Timeline Engine
- Timeline Validation
- Timeline Serialization
- Timeline Events
- Timeline Editing API
- Platform Integration

### Fixed

- **FFI Buffer Overflow (P0):** Added explicit capacity bounds to all video and audio FFI buffer-write interfaces in specifications.
- **Track Model & Overlaps (P0):** Enforced four strict track kinds (`video`, `caption`, `audio`, `effects`) and updated JSON Schema validator to restrict segment schemas allowed on each.
- **Audio/Video Mux Interleaving (P1):** Redesigned frame rendering loop to process and mux video packets and audio frame samples sequentially (interleaved) to prevent OOM errors.
- **FFI Contract & Threading (P1):** Specified compile-time static linking (.a/.lib) of C++ components into the Rust binary, along with reentrancy, lifetimes, thread safety (under Rayon), and explicit integer error codes.
- **Checkpoint/Resume (P2):** Documented cascading invalidation rules (mtime and config checks) and parallel stage execution deep merge protocol.
- **Asset Portability (P1):** Replaced hardcoded `file://` assumptions with extensible URI resolution schema (`local://`, `remote://`, `package://`, `provider://`).
- Timeline validation issues
- CLI integration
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
- `Project lifecycle`
- `Module dependency graph`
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
