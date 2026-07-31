# TASK-039 — Repository Audit: End-to-End Documentary Generation Pipeline (Audio)

**Date:** 2026-07-31
**Author:** Principal Platform Engineer
**Scope:** Complete repository audit of the audio flow before implementation.
**Rule:** Every statement references actual repository code. "Not found in repository" is written when a component does not exist.

---

## 1. Current Audio Flow (as built)

### Python orchestration (`docshort generate`)

1. `src/docshort/cli/commands/generate.py:44-53` — `cmd_generate` builds a `WorkflowRequest` and runs `WorkflowEngine` (thin wrapper, no orchestration duplication).
2. `src/docshort/workflow/engine.py:347-431` — three stages: `VALIDATION` → `AI_DIRECTOR` → `FINALIZING`.
3. `src/docshort/workflow/engine.py:1140-1241` — `_execute_finalizing`:
   - `:1203` serializes the timeline to AITL JSON (`aitl_timeline_to_dict`),
   - `:1207` resolves every `asset_id` via `AssetManager` and injects the `assets` array (`_resolve_timeline_assets`, `:1270-1336`),
   - `:1214` writes a temp `.aitl.json`,
   - `:1228-1234` invokes `renderer.render(RendererRequest(input_path=temp_path, output_path=exports/<project_id>.mp4))`.
4. `src/docshort/renderer/providers/rust_provider.py:204,276,343` — provider spawns the Rust binary with `--render`, AITL path on stdin (`ipc/messages.py:12-26`).

### Rust rendering (renderer-cli)

5. `renderer/crates/renderer-cli/src/main.rs` — `--render` reads AITL JSON, builds the timeline, renders frames (images → camera motion → effects → subtitles → compositor), then the audio block: `AudioEngine::new()?` → `build_mix_pcm` → `write_audio`.
6. `renderer/crates/renderer-cli/src/audio_pipeline.rs` — M5 glue: `collect_tracks` (AITL audio-track segments → `AudioTrackType::{Narration,Music,Sfx}` with `TrackOptions{volume,fade_in,fade_out}`), `source_range` (clamps to asset end), `build_track_file` (lead silence + pieces + tail via `engine.concat`, then `engine.fade`), `silence_file`, `build_mix_pcm` / `build_mix_pcm_with_options` (per-asset probe cache + `probe_count`, duck music under narration via `engine.duck` with default `DuckConfig`, final `engine.mix` with leading silence, one `AudioMixer::decode_audio`).
7. `renderer/crates/renderer-encoder/src/audio_enc.rs` — encodes mixed PCM to AAC (`-y`, temp file `.m4a`).
8. `renderer/crates/renderer-exporter/src/exporter.rs` — muxes video + audio temps into final MP4, verifies via ffprobe, returns `ExportReport` with ffprobe `codec_name` values.
9. Verified end-to-end (Session 036): `docshort-renderer --render` on a narration AITL produced an MP4 with h264 video (2.0s) + aac audio (2.0s), exit 0. `docs/history/SESSION_LOG.md:4355`.

### What the renderer supports (proven by tests)

10. `renderer/crates/renderer-cli/tests/audio_pipeline.rs` — 10 integration tests: narration_only, music_only, missing_asset (warn+skip, never panic), narration+music ducking, deterministic byte-identical output, fade_in, fade_out, decoder cache reuse, overlapping clips, full AITL→MP4→ffprobe pipeline.

## 2. Missing Links

### L1 — Renderer binary name mismatch (release blocker, breaks every real `docshort generate`)

- Cargo builds `renderer`: `renderer/crates/renderer-cli/Cargo.toml:10` (`[[bin]] name = "renderer"`).
- Python looks for `docshort-renderer`: `src/docshort/renderer/providers/base.py:32` (`DEFAULT_EXECUTABLE_NAME: str = "docshort-renderer"`); discovery `rust_provider.py:397-443` (config `executable_path` → `search_paths` → `shutil.which`); `generate.py:122-126` constructs `RustRendererProvider()` with no config, so only PATH is searched.
- Consequence: real `docshort generate` fails at FINALIZING with `RendererProviderError` → CLI exit code 3. Tests do not catch this because the subprocess layer is fully mocked (`test_renderer_rust_provider.py:395` `mock_which.return_value = "/usr/bin/docshort-renderer"`).
- Every doc agrees on `docshort-renderer`: `ARCHITECTURE.md:204,499`, `docs/DEVELOPER_HANDBOOK.md:191`.

### L2 — Narration TTS never invoked; narration plans fail hard

- `src/docshort/narration/` package is complete (M1–M4: models, validator, builder, generator, KokoroProvider) but **nothing outside the package imports it** (verified by grep across `cli/`, `workflow/`, `planner/`, `timeline_generator/`, `renderer/`). Test-only subsystem.
- The AI Director chain DOES produce narration plans: planner `response_parser.py:721` builds `NarrationPlan`; `ai_director/director.py:908-912` converts to TG plans and `:1003` assigns `asset_id = f"narration-{hash(text) & 0xFFFFFFFF:08x}"`; `timeline_generator/segment_factory.py:301-315` emits `NarrationClip(asset_id=...)`; `timing_calculator.py:394-414` assigns per-scene `timeline_range`.
- **No code ever creates the narration wav file.** Therefore `_resolve_timeline_assets` (`engine.py:1313-1318`) raises `WorkflowExecutionError("Asset 'narration-...' referenced in timeline not found in AssetManager registry")` — i.e. **a scene plan with narration today makes `docshort generate` fail**.

### L3 — Music has no source anywhere

- Renderer side supports `MusicClip` fully (M5: music_only, ducking tests). Python side: `MusicClip` model exists (`timeline/models.py:1217-1236`) but no producer populates it; `generation_reporter.py:68` counts it, `track_allocator.py` only allocates audio tracks for narration.
- No music provider/source: `assets/sources/pexels.py:39-40` and `pixabay.py:43-44` are photo/video only; `unsplash.py` images only. **Not found in repository: any music asset source, any MusicClip producer, any bundled music asset.**

### L4 — Asset-id non-determinism (latent)

- `director.py:1003` uses Python's randomized `hash()` for the narration asset id — differs across processes (PYTHONHASHSEED). Consistent within one run, unstable across runs; blocks cross-run cache reuse of narration wavs.

## 3. Existing Reusable APIs

| API | Location |
|---|---|
| `AudioEngine` (probe/trim/concat/silence/mix/duck/fade/gain/resample) | `renderer/crates/renderer-audio/src/engine.rs` (+11 sibling modules, 392 tests per `ROADMAP_STATUS.md:55`) |
| `build_mix_pcm`, `build_mix_pcm_with_options`, `TrackOptions`, `AudioTrackType`, `collect_tracks` | `renderer/crates/renderer-cli/src/audio_pipeline.rs` |
| `VideoEncoder`, `AudioEncoder` (`-y`, temp suffixes) | `renderer/crates/renderer-encoder/src/video.rs`, `audio_enc.rs` |
| `Exporter`, `ExportReport` | `renderer/crates/renderer-exporter/src/exporter.rs` |
| `NarrationGenerator`, `NarrationRequest`, `NarrationBuilder`, `NarrationProvider` protocol, `KokoroProvider` | `src/docshort/narration/` |
| `AssetManager.register_asset` (`local://` relative URIs), `find_asset`, `ensure_directories` | `src/docshort/assets/manager.py:153,401,784`; pattern `import_asset` `:661-665` |
| `_resolve_timeline_assets` | `src/docshort/workflow/engine.py:1270` |
| `aitl_timeline_to_dict` | `src/docshort/timeline/serializer.py` |

## 4. Renderer APIs (Rust)

- `renderer-cli` bin `--render` (stdin request JSON `{"input_path","output_path","options"}`): `main.rs`; IPC contract `docs/ipc-schema.json:89-112`.
- Audio crate public API: `renderer-audio/src/lib.rs`; engine operations per `MODULES.md:850-911` (decode → mix `amix` → duck `sidechaincompress` → fade `afade`, output f32le 44100 Hz stereo PCM).
- Encoder/Exporter: PCM→AAC, mux, ffprobe verify.

## 5. Timeline APIs

- Timeline generator narration path: `planning_models.py:198-231` (`NarrationPlan` with `voice_id`, `volume` validated [0.0,2.0]); `segment_factory.py:301-315` (`_create_narration_clip`); `timing_calculator.py:394-414` (per-scene narration timing spanning the scene).
- AITL models: `timeline/models.py:1144-1173` (`NarrationClip`, "Allowed on `audio` tracks only"), `:1217-1236` (`MusicClip`), `:1294-1310` (`SFXClip`), `:1572` (`TRACK_KIND_AUDIO`).
- Serializer: `timeline/serializer.py` (`aitl_timeline_to_dict`).
- AITL schema: `AITL_SCHEMA.md:485-540` (NarrationClip/MusicClip $defs); `AITL_SPEC.md:653-707` (narration/music/ducking model); `AITL_VALIDATION.md:262` ("Output has audio stream if any audio segments were in the timeline").

## 6. Narration APIs

- `NarrationRequest` (`narration/models.py:110-148`): `script`, `language`, `voice`, `speed`, `pitch`, `volume`, `sample_rate` — the existing public request.
- `NarrationGenerator(provider, provider_name, model)` (`narration_generator.py:106-111`) → `NarrationGenerationResult` with `metadata["audio_bytes"]` (wav) + `metadata["audio_format"]` (`kokoro_provider.py:410-423`).
- `KokoroProvider(voice="af_heart", speed=1.0, lang_code="a", timeout=120.0)` (`kokoro_provider.py:221-228`); lazy `KPipeline`; clear `NarrationProviderError` when kokoro missing (`:299-306`).
- `NarrationBuilder.build(request)` (`builder.py:300-327`) requires `request.script.scenes[].narration` (duck-typed contract; `:242-273`).

## 7. Audio Asset Handling

- `AssetType.AUDIO`/`MUSIC` (`assets/types.py:27,29`); wav/mp3 → AUDIO (`:99-100`); dirs `assets/audio`, `assets/music` (`:208-210`); scaffolding creates them (`project/manager.py:47`, `project/validator.py:25`).
- Registration: `register_asset("local://assets/audio/<file>.wav", generator=...)` pattern (`manager.py:153-227`, `import_asset:661-665`).
- Renderer side: `_resolve_timeline_assets` injects `{id, url, asset_type}` into AITL; renderer-audio probes, trims, mixes (M5, verified).

## 8. Music Asset Handling

- **Not found in repository:** no music provider/source, no MusicClip producer, no bundled music asset, no music configuration knob. Renderer pipeline supports MusicClip + ducking (proven in `tests/audio_pipeline.rs`), but nothing upstream generates music. Honest conclusion: music cannot be produced without either a provider (e.g. a music API source) or user-supplied assets; wiring a fake/placeholder tone is explicitly out of scope ("No placeholder assets").

## 9. FFmpeg Integration

- Canonical backend per ADR-004 (`docs/adr/ADR-004-media-backend.md:28-30`): all audio decode/mix/duck/fade + video/audio encode + mux via FFmpeg subprocess; zero `unsafe`.
- `renderer-audio` ops: `engine.rs` (probe/trim/concat/silence/mix/duck/fade); `renderer-encoder` (PCM→AAC, RGBA→H.264); `renderer-exporter` (mux + ffprobe verify). All spawn `ffmpeg`/`ffprobe` via `std::process::Command`.
- `ARCHITECTURE.md:504` — "Rust invokes FFmpeg via std::process::Command ... All audio data flows as raw PCM (f32le) through temp files or pipes."

## 10. Export Pipeline

- `renderer-exporter`: `Exporter::new` (temp files with container/codec extensions — Session 036 root-cause fix), encode video+audio, mux, verify, `ExportReport` with canonical ffprobe codec names; 265 tests.
- Python: `generate.py:243` output at `exports/<project_id>.mp4`; `renderer_result.output_path` reported (`:252-258`).

## 11. Exact Architecture Gap

**The Rust renderer-audio pipeline (renderer-audio → renderer-encoder → renderer-exporter) is fully wired and verified (TASK-038 M5). The gap is entirely upstream, in the Python orchestration layer:**

1. **L1 (release blocker):** binary named `renderer` vs `docshort-renderer` — `docshort generate` cannot find the renderer at all.
2. **L2:** narration synthesis is never invoked and narration wavs are never created/registered — a plan with narration makes `generate` fail at asset resolution; without narration there is no audio.
3. **L3:** music is unsupported end-to-end (no source, no producer) — renderer support exists but nothing feeds it.
4. **L4:** narration asset-id uses randomized `hash()` — non-deterministic across runs.

**Implementable now (existing infrastructure only):** L1 (rename bin), L2 (invoke `NarrationGenerator` + register wavs via `AssetManager` in the FINALIZING stage), L4 (deterministic sha256-based asset id shared between director and workflow). L3 is reported as missing capability, not fabricated.
