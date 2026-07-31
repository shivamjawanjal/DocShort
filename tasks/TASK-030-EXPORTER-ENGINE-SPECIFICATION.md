# TASK-030 Phase 2: Exporter Engine Engineering Specification

**Document Version**: 2.0
**Created**: 2026-07-28
**Revised**: 2026-07-28 (Post Architecture Review)
**Status**: Phase 2 Specification — Revised
**Previous Version**: 1.0 (Architecture Review: REJECTED — 7 critical issues)
**Architecture Compliance**: ADR-004 (FFmpeg subprocess model)

---

## Revision History

| Version | Date | Status | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-07-28 | REJECTED | Original specification |
| 2.0 | 2026-07-28 | Revised | Fixed 7 critical issues from architecture review |

### Critical Issues Resolved

| ID | Issue | Resolution |
|----|-------|------------|
| CI-1 | `ExportConfig` stores `VideoEncodeConfig`/`AudioEncodeConfig` but encoder constructors require `VideoConfig`/`AudioConfig` | `ExportConfig` now nests `EncoderConfig`; bridge functions `video_config()` / `audio_config()` convert to encoder types |
| CI-2 | References non-existent `VideoCodec::from_name()`, `AudioCodec::from_name()`, `ContainerFormat::for_codecs()` | Replaced with actual APIs: `parse_video_codec()`, `parse_audio_codec()`, and exporter-local `infer_container()` |
| CI-3 | Non-fatal verification failures have no reporting mechanism | Added `warnings: Vec<String>` field to `ExportReport` |
| CI-4 | Diverges from MODULES.md §18 API surface | Documented divergence; specified MODULES.md update requirement |
| CI-5 | `ExportConfig` duplicates `EncoderConfig` fields | `ExportConfig` now contains `encoder: EncoderConfig` |
| CI-6 | Test matrix sums to 177 but claims ≥300 | Reconciled all test sections to consistent ≥300 target |
| CI-7 | `cancel(self)` claimed idempotent but consumes self | Changed to `cancel(&mut self)` with genuine idempotency |

---

## 1. Executive Summary

The Exporter Engine elevates `renderer-exporter` from a post-render utility library into the **final pipeline orchestration stage** of the DocShort rendering system. It coordinates the video encoder, audio encoder, and muxer — all provided by `renderer-encoder` — into a single stateful export workflow. It then validates the output, generates sidecar files, and produces a structured export report.

**Current State**: `renderer-exporter` contains 4 source files (`lib.rs`, `verify.rs`, `sidecar.rs`, `report.rs`) totaling 385 production LOC with 31 unit tests. It implements only post-render utilities: file verification, AITL sidecar copy, and a timing report. The orchestrator responsibilities specified in MODULES.md §18 are entirely absent. The probe function has a correctness bug (uses `ffmpeg` with `ffprobe`-only flags). The crate has zero consumers.

**Target State**: Full exporter engine with a stateful `Exporter` struct that orchestrates the complete encode → mux → verify → report → sidecar pipeline. The Exporter owns the pipeline lifecycle: it accepts frames from the compositor, PCM audio from the audio engine, coordinates encoding through `renderer-encoder`, triggers muxing, verifies the output, and produces a complete `ExportReport`.

### 1.1 Goals

1. Implement `Exporter` struct as the sole pipeline orchestration stage
2. Coordinate video encoding via `renderer_encoder::video::VideoEncoder`
3. Coordinate audio encoding via `renderer_encoder::audio_enc::AudioEncoder`
4. Coordinate muxing via `renderer_encoder::muxer::Muxer`
5. Fix the ffprobe correctness bug in `verify.rs`
6. Implement full verification with `RenderConfig`-based validation
7. Extend `RenderReport` to `ExportReport` with bitrate/duration fields and warnings
8. Implement cancellation support with deterministic cleanup
9. Produce ≥300 tests covering unit, integration, golden, stress, and architecture categories
10. Maintain backward compatibility with existing verify/sidecar/report utility functions
11. Wire into `renderer-cli` as the final pipeline stage
12. Comply with ADR-004 (subprocess-only, no C++ FFI)

### 1.2 Scope

| In Scope | Description |
|----------|-------------|
| `Exporter` orchestrator struct | Stateful pipeline coordinator with `write_frame` / `write_audio` / `finalize` |
| Pipeline state machine | Idle → Encoding → Finalizing → Verified → Done / Cancelled / Error |
| Frame-by-frame video encoding | Compositor RGBA → VideoEncoder stdin → temp video file |
| Audio encoding | AudioEngine PCM → AudioEncoder stdin → temp audio file |
| Muxing | VideoEncoder output + AudioEncoder output → Muxer → final output |
| Output verification | File existence, ffprobe metadata, codec/resolution/duration validation |
| ExportReport | Structured report with timing, bitrate, duration, frame count, warnings |
| Sidecar generation | AITL copy, render log (delegating to existing modules) |
| Cancellation | `cancel()` with temp file cleanup |
| Pipeline integration | Wiring into `renderer-cli` |
| Architecture compliance | ≥300 tests, no unsafe/unwrap/println/expect |

### 1.3 Non-Goals

- Video decoding or rendering (compositor responsibility)
- Audio mixing, ducking, or effects (audio engine responsibility)
- Video/audio encoding primitives (encoder responsibility)
- FFmpeg command construction (encoder responsibility)
- Real-time playback or streaming
- Hardware-accelerated encoding (NVENC, QSV)
- Chapter marker embedding — deferred to future phase
- Thumbnail generation from key frames — deferred to future phase
- Custom metadata embedding (XMTP) — deferred to future phase

### 1.4 Pipeline Position

```
Python
  ↓
Renderer Manager
  ↓
Renderer Process
  ↓
Renderer CLI
  ↓
Compositor (RGBA frames)
  ↓
Audio Engine (PCM audio)
  ↓
Exporter (renderer-exporter) ← THIS CRATE
  ├── VideoEncoder  (renderer-encoder) → temp video
  ├── AudioEncoder  (renderer-encoder) → temp audio
  ├── Muxer         (renderer-encoder) → final output
  ├── verify_output()  (verify.rs)
  ├── write_*_sidecar() (sidecar.rs)
  └── ExportReport  (report.rs)
  ↓
Final Deliverables: MP4 + sidecar files + ExportReport
```

### 1.5 Architecture Relationships

```
renderer-exporter
├── depends on: renderer-core    (error types, RenderConfig, Project)
├── depends on: renderer-encoder (VideoEncoder, AudioEncoder, Muxer, EncoderConfig,
│                                 VideoConfig, AudioConfig, codec/container types,
│                                 parse_video_codec, parse_audio_codec, validate_encoding_params)
├── composes:   verify.rs       (output verification, ffprobe)
├── composes:   sidecar.rs      (AITL copy, render log)
├── composes:   report.rs       (ExportReport with timing)
└── does NOT depend on:
    ├── renderer-audio           (audio mixing is upstream)
    ├── renderer-compositor      (frame rendering is upstream)
    └── renderer-effects         (effects are upstream)
```

**Direction rule**: The exporter **consumes** outputs from the encoder. It never constructs FFmpeg commands. All FFmpeg interaction goes through `renderer-encoder`.

### 1.6 MODULES.md §18 Divergence

This specification intentionally defines a more detailed API surface than MODULES.md §18. The following deviations are intentional and require a MODULES.md update upon completion:

| API Point | MODULES.md §18 | This Specification | Rationale |
|-----------|----------------|--------------------|-----------|
| `Exporter::new` | `new(config: &RenderConfig)` | `new(config: ExportConfig)` | `ExportConfig` provides encoder-specific settings (codec, container, quality) that `RenderConfig` lacks |
| `write_frame` | `write_frame(&mut self, frame: &RenderedFrame)` | `write_frame(&mut self, rgba_data: &[u8])` | `RenderedFrame` type does not exist in `renderer-core`; raw RGBA bytes match encoder API |
| `write_audio` | `write_audio(&mut self, pcm: &[f32])` | `write_audio(&mut self, pcm_data: &[u8])` | Encoder accepts `&[u8]` (f32le bytes); `[f32]` would require conversion |
| Handle types | `VideoEncoderHandle`, `AudioEncoderHandle`, `MuxerHandle` | Concrete `VideoEncoder`, `AudioEncoder` | Handle types do not exist in `renderer-encoder` |
| `ExportReport` fields | 6 fields | 16 fields + warnings | Extended for production-grade metadata |

**Action required**: Update MODULES.md §18 to match this specification after implementation.

---

## 2. Current State

### 2.1 Existing Modules

| Module | LOC | Purpose | Status |
|--------|-----|---------|--------|
| `lib.rs` | 104 | Crate root, module declarations, 8 architecture compliance tests | Complete (needs update) |
| `verify.rs` | 287 | Output file verification (existence, size, FFmpeg probe) | **BUG**: ffprobe flags passed to `ffmpeg` binary |
| `sidecar.rs` | 182 | AITL copy + render log sidecar file generation | Complete, minor stage tag issue |
| `report.rs` | 190 | Structured render report with per-stage timing | Incomplete (missing ExportReport fields) |

**Total**: ~763 lines (385 production / 378 test), 31 tests.

### 2.2 Existing APIs

**Public API Surface** (all currently exported):
- `verify::OutputInfo` — verified output metadata struct
- `verify::verify_output(path)` — file existence + size + ffprobe
- `sidecar::SidecarConfig` — sidecar generation config
- `sidecar::SidecarConfig::for_output(path)` — create from output path
- `sidecar::SidecarConfig::with_aitl(path)` — set AITL source
- `sidecar::write_aitl_sidecar(output, aitl)` — copy AITL alongside output
- `sidecar::write_render_log(output, report)` — write render log JSON
- `report::RenderReport` — structured timing report
- `report::RenderReport::new(path)` — create empty report
- `report::RenderReport::record_stage(name, ms)` — record stage timing
- `report::RenderReport::to_json()` — serialize to deterministic JSON

### 2.3 Encoder API Reference

The following types and functions from `renderer-encoder` are consumed by the exporter. All signatures are verified against the production codebase.

**Types**:
```rust
// renderer_encoder::video
pub struct VideoConfig {
    pub codec: VideoCodec,
    pub width: u32,
    pub height: u32,
    pub fps: u32,
    pub crf: u32,
    pub preset: String,
    pub pixel_format: String,
    pub thread_count: u32,
    pub movflags: bool,
}

pub struct VideoEncoder { /* ... */ }
impl VideoEncoder {
    pub fn new(config: &VideoConfig, output_path: &str) -> Result<Self, RenderError>;
    pub fn write_frame(&mut self, rgba_data: &[u8]) -> Result<(), RenderError>;
    pub fn finish(self) -> Result<u64, RenderError>;  // consumes self
    pub fn frames_written(&self) -> u64;
    pub fn output_path(&self) -> &str;
}

// renderer_encoder::audio_enc
pub struct AudioConfig {
    pub codec: AudioCodec,
    pub sample_rate: u32,
    pub channels: u32,
    pub bitrate: u32,
}

pub struct AudioEncoder { /* ... */ }
impl AudioEncoder {
    pub fn new(config: &AudioConfig, output_path: &str) -> Result<Self, RenderError>;
    pub fn write_audio(&mut self, pcm_data: &[u8]) -> Result<(), RenderError>;
    pub fn finish(self) -> Result<u64, RenderError>;  // consumes self
    pub fn bytes_written(&self) -> u64;
    pub fn output_path(&self) -> &str;
}

// renderer_encoder::muxer
pub struct Muxer;
impl Muxer {
    pub fn mux(video_path: &Path, audio_path: &Path, output_path: &Path,
               container: ContainerFormat) -> Result<(), RenderError>;
    pub fn mux_video_only(video_path: &Path, output_path: &Path,
                           container: ContainerFormat) -> Result<(), RenderError>;
}

// renderer_encoder::config
pub struct EncoderConfig {
    pub video_codec: VideoCodec,
    pub audio_codec: AudioCodec,
    pub container: ContainerFormat,
    pub video: VideoEncodeConfig,
    pub audio: AudioEncodeConfig,
    pub thread_count: u32,
}

pub struct VideoEncodeConfig {
    pub width: u32, pub height: u32, pub fps: u32,
    pub crf: u32, pub preset: String, pub pixel_format: String,
}

pub struct AudioEncodeConfig {
    pub sample_rate: u32, pub channels: u32, pub bitrate: u32,
}
```

**Free functions**:
```rust
// renderer_encoder::codec
pub fn parse_video_codec(name: &str) -> Result<VideoCodec, RenderError>;
pub fn parse_audio_codec(name: &str) -> Result<AudioCodec, RenderError>;

// renderer_encoder::container
pub fn parse_container_format(name: &str) -> Result<ContainerFormat, RenderError>;
pub fn container_from_extension(path: &str) -> Result<ContainerFormat, RenderError>;

// renderer_encoder::validation
pub fn validate_encoding_params(
    video: &VideoEncodeConfig, audio: &AudioEncodeConfig,
    video_codec: VideoCodec, audio_codec: Option<AudioCodec>,
    container: ContainerFormat,
) -> Result<(), RenderError>;
```

### 2.4 Missing Orchestrator

| MODULES.md §18 API | Status |
|---------------------|--------|
| `pub struct Exporter` | **Missing** |
| `Exporter::new(config: &RenderConfig)` | **Missing** (spec uses `ExportConfig` — see §1.6) |
| `Exporter::write_frame(&mut self, frame: &RenderedFrame)` | **Missing** (spec uses `&[u8]` — see §1.6) |
| `Exporter::write_audio(&mut self, pcm: &[f32])` | **Missing** (spec uses `&[u8]` — see §1.6) |
| `Exporter::finalize(self) -> Result<ExportReport>` | **Missing** |
| `pub struct ExportReport` | **Missing** (exists as partial `RenderReport`) |

### 2.5 Known Probe Bug

`verify.rs:96-113` — `probe_with_ffmpeg()` calls the `ffmpeg` binary with `ffprobe`-only arguments (`-show_entries`, `-of json`). These are `ffprobe` flags, not `ffmpeg` flags. The call always fails, and `verify_output()` silently degrades to a zeroed `OutputInfo`. This must be fixed to call `ffprobe` or parse `ffmpeg -i` stderr.

### 2.6 Current Test Coverage

| Category | Count | Quality |
|----------|-------|---------|
| Functional unit tests | 12 | Fair — basic happy/sad paths |
| Architecture compliance | 19 | Partial — per-file scans, no centralized PRODUCTION_FILES |
| Integration tests | 0 | Missing |
| Doc tests | 0 | Missing |
| Golden-file tests | 0 | Missing |
| Stress tests | 0 | Missing |
| Determinism tests | 0 | Missing |
| **Total** | **31** | **~10% of target** |

---

## 3. Architecture

### 3.1 Exporter Responsibilities

The Exporter is the **sole pipeline orchestrator** for the final stage of video rendering.

**Exporter SHALL:**

1. Accept `ExportConfig` (containing `EncoderConfig` + exporter-specific settings) at construction
2. Construct and own `VideoEncoder`, `AudioEncoder`, and coordinate `Muxer`
3. Accept RGBA frames from the compositor and pipe them to `VideoEncoder`
4. Accept PCM audio from the audio engine and pipe it to `AudioEncoder`
5. On `finalize()`: finalize both encoders, trigger muxing, verify output
6. Generate `ExportReport` with comprehensive metadata and warnings
7. Write sidecar files (AITL copy, render log)
8. Support cancellation with deterministic temp file cleanup
9. Track per-stage timing for the export report
10. Validate the output against `RenderConfig` expectations

**Exporter SHALL NOT:**

1. Decode any media format
2. Render or composite frames
3. Process visual effects or camera transforms
4. Mix, duck, or edit audio
5. Construct FFmpeg commands directly
6. Spawn FFmpeg subprocesses directly
7. Duplicate encoder logic (video encoding, audio encoding, muxing)
8. Duplicate renderer-audio logic
9. Duplicate compositor logic
10. Maintain mutable global state

### 3.2 Composition Pattern

The Exporter **composes** existing modules, it does not replace them:

```
Exporter (orchestrator)
├── constructs VideoEncoder  (from renderer-encoder)
├── constructs AudioEncoder  (from renderer-encoder)
├── calls Muxer::mux()       (from renderer-encoder)
├── calls verify_output()    (from verify.rs)
├── calls write_*_sidecar()  (from sidecar.rs)
└── builds ExportReport      (from report.rs)
```

### 3.3 Subprocess Architecture (ADR-004 Compliant)

```
┌──────────────────────────────────────────────────────────────────────┐
│                        renderer-exporter                             │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                     Exporter (orchestrator)                   │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌──────────────────┐    │   │
│  │  │ write_frame()│  │write_audio()│  │   finalize()     │    │   │
│  │  └──────┬──────┘  └──────┬──────┘  └────────┬─────────┘    │   │
│  │         │                │                   │               │   │
│  │         ▼                ▼                   ▼               │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌──────────────────┐    │   │
│  │  │VideoEncoder │  │AudioEncoder │  │    Muxer          │    │   │
│  │  │(encoder)    │  │(encoder)    │  │   (encoder)       │    │   │
│  │  └──────┬──────┘  └──────┬──────┘  └────────┬─────────┘    │   │
│  └─────────┼────────────────┼──────────────────┼───────────────┘   │
│            │                │                  │                    │
│            └────────────────┴──────────────────┘                    │
│                           │                                         │
│                           ▼                                         │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  Post-Finalize (inline, no FFmpeg needed)                    │  │
│  │  ├── verify_output() → verify.rs                             │  │
│  │  ├── write_aitl_sidecar() → sidecar.rs                      │  │
│  │  ├── write_render_log() → sidecar.rs                         │  │
│  │  └── ExportReport → report.rs                                │  │
│  └──────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
              ┌─────────────────────────┐
              │  renderer-encoder       │
              │  FFmpeg subprocesses    │
              └─────────────────────────┘
```

### 3.4 No C++ FFI

Per ADR-004, all encoding is done via FFmpeg subprocess calls through `renderer-encoder`. The exporter never spawns FFmpeg directly — it delegates to encoder types that use `ffmpeg::ffmpeg_command()`.

---

## 4. Module Layout

### 4.1 File Layout

```
renderer/crates/renderer-exporter/
├── Cargo.toml
├── README.md
├── src/
│   ├── lib.rs              # Crate root, re-exports, centralized arch tests
│   ├── exporter.rs         # Exporter orchestrator (NEW)
│   ├── state.rs            # Pipeline state machine (NEW)
│   ├── config.rs           # ExportConfig, config bridge functions (NEW)
│   ├── verify.rs           # Output verification (FIXED + EXTENDED)
│   ├── report.rs           # ExportReport (EXTENDED from RenderReport)
│   └── sidecar.rs          # Sidecar generation (PRESERVED + minor fix)
└── tests/
    ├── integration/
    │   ├── exporter_tests.rs     # End-to-end pipeline tests
    │   ├── verify_tests.rs       # Verification integration tests
    │   ├── report_tests.rs       # Report generation tests
    │   └── sidecar_tests.rs      # Sidecar generation tests
    └── common/
        └── fixtures.rs           # Test frame/audio generators
```

### 4.2 New Modules

#### `exporter.rs` — Orchestrator

**Responsibility**: The `Exporter` struct — owns the complete export lifecycle.

#### `state.rs` — Pipeline State Machine

**Responsibility**: Manages the Exporter lifecycle transitions.

**States**: `Idle → Encoding → Finalizing → Verified → Done` / `Cancelled` / `Error`

#### `config.rs` — Configuration Bridge

**Responsibility**: Defines `ExportConfig` and provides conversion functions from `RenderConfig` to encoder-specific types.

**Key functions**:
- `ExportConfig::from_render_config()` — create from project-level config
- `video_config()` — convert `EncoderConfig` fields to `VideoConfig` for encoder
- `audio_config()` — convert `EncoderConfig` fields to `AudioConfig` for encoder
- `infer_container()` — determine container format from codec pair

### 4.3 Preserved Modules

#### `verify.rs` — Output Verification

**Responsibility**: Verifies the output file exists, is non-empty, and has expected metadata.

**Changes**:
- Fix ffprobe bug: call `ffprobe` instead of `ffmpeg` with ffprobe flags
- Add `verify_output_with_config(path, expected: &RenderConfig)` for config-based validation
- Add audio stream verification
- Extend `OutputInfo` with audio metadata fields

#### `report.rs` — Export Report

**Responsibility**: Structured report with timing, bitrate, and metadata.

**Changes**:
- Add `ExportReport` as a new struct alongside `RenderReport`
- `RenderReport` is **preserved unchanged** for backward compatibility
- Add `video_bitrate`, `audio_bitrate`, `duration_seconds`, `file_size_bytes`, `warnings` fields
- Fix timestamp format to ISO-8601 UTC
- Fix determinism claim (explicit key sorting)
- Add `PartialEq` derive

#### `sidecar.rs` — Sidecar Generation

**Responsibility**: AITL copy and render log sidecar files.

**Changes**:
- Fix stage tag: `"verify"` → `"sidecar"` in error variants
- No other changes — this module is complete

### 4.4 Dependency Graph

```
renderer-exporter
├── renderer-core     (error types, RenderConfig, Project, Resolution)
├── renderer-encoder  (VideoEncoder, AudioEncoder, Muxer, EncoderConfig,
│                       VideoConfig, AudioConfig, parse_video_codec,
│                       parse_audio_codec, validate_encoding_params)
├── serde             (Serialize/Deserialize derives)
├── serde_json        (JSON serialization for reports)
├── tracing           (structured logging)
├── indexmap          (ordered map for stage durations)
├── which             (ffprobe binary discovery for verification)
└── tempfile          (temp file management for video/audio intermediates)

dev-dependencies:
├── criterion          (benchmarks)
└── insta              (golden-file snapshots)
```

**New dependencies**: `renderer-encoder` (encoder types), `which` (ffprobe discovery), `tempfile` (temp file management).

**Note**: `once_cell` is removed — `which` crate handles binary discovery. `tempfile` is promoted from dev-dependency to production dependency for temp file management.

---

## 5. Public API

### 5.1 Core Types

```rust
/// Configuration for the export pipeline.
///
/// Contains an [`EncoderConfig`] for encoding parameters plus
/// exporter-specific settings (output path, sidecar options).
///
/// Constructed from a [`RenderConfig`] via [`ExportConfig::from_render_config`]
/// or directly with an [`EncoderConfig`].
#[derive(Debug, Clone)]
#[non_exhaustive]
pub struct ExportConfig {
    /// Encoder configuration (video codec, audio codec, container,
    /// encoding quality parameters).
    pub encoder: EncoderConfig,
    /// Output file path.
    pub output_path: PathBuf,
    /// AITL source file path (optional, for sidecar copy).
    pub aitl_path: Option<PathBuf>,
    /// Whether to write sidecar files after finalization.
    pub write_sidecars: bool,
    /// Whether to write the render log after finalization.
    pub write_render_log: bool,
}

impl ExportConfig {
    /// Create an ExportConfig from a RenderConfig and output path.
    ///
    /// Parses codec name strings into typed codec enums, infers the
    /// container format from the codec combination, and applies
    /// quality-based defaults for encoding parameters.
    ///
    /// The `quality` field in `RenderConfig` maps as follows:
    /// - `"low"` → CRF 28 (video), 128kbps (audio)
    /// - `"medium"` → CRF 23 (video), 192kbps (audio)
    /// - `"high"` → CRF 18 (video), 256kbps (audio)
    /// - unrecognized → defaults to `"medium"`
    pub fn from_render_config(
        config: &RenderConfig,
        output_path: PathBuf,
    ) -> Result<Self, RenderError>;

    /// Validate the export configuration.
    ///
    /// Delegates to [`renderer_encoder::validation::validate_encoding_params`]
    /// for codec/container compatibility and parameter range checks.
    pub fn validate(&self) -> Result<(), RenderError>;
}

/// Structured export report with comprehensive metadata.
///
/// Produced by [`Exporter::finalize`] containing timing data,
/// bitrate measurements, output file metadata, and any non-fatal
/// warnings encountered during the export pipeline.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[non_exhaustive]
pub struct ExportReport {
    /// Absolute path to the final output file.
    pub output_path: PathBuf,
    /// Duration of the output video in seconds.
    pub duration_seconds: f64,
    /// Total number of video frames written.
    pub total_frames: u64,
    /// Output file size in bytes.
    pub file_size_bytes: u64,
    /// Video bitrate in bits per second.
    pub video_bitrate: f64,
    /// Audio bitrate in bits per second.
    pub audio_bitrate: f64,
    /// Output width in pixels.
    pub width: u32,
    /// Output height in pixels.
    pub height: u32,
    /// Video codec name used for encoding.
    pub video_codec: String,
    /// Audio codec name used for encoding.
    pub audio_codec: String,
    /// Container format name.
    pub container: String,
    /// Total wall-clock export duration in milliseconds.
    pub total_duration_ms: u64,
    /// Per-stage timing in milliseconds (ordered by execution).
    pub stage_timings: IndexMap<String, u64>,
    /// Peak memory usage in bytes (if measured).
    pub memory_peak_bytes: Option<u64>,
    /// ISO-8601 UTC timestamp of export completion.
    pub timestamp: String,
    /// Non-fatal warnings accumulated during export.
    ///
    /// Verification failures, sidecar write failures, and other
    /// non-critical issues are recorded here. The export may still
    /// be usable despite warnings.
    pub warnings: Vec<String>,
}

/// Lifecycle state of the export pipeline.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ExportState {
    /// Initial state; write_frame/write_audio not yet called.
    Idle,
    /// Frames or audio have been written; finalize not yet called.
    Encoding,
    /// finalize() has been called; encoders finishing, muxing, verifying.
    Finalizing,
    /// Output verified successfully.
    Verified,
    /// Export completed; report available.
    Done,
    /// Export was cancelled; resources cleaned up.
    Cancelled,
    /// An unrecoverable error occurred.
    Error,
}
```

### 5.2 Exporter API

```rust
/// The sole orchestrator for the export pipeline.
///
/// Coordinates video encoding, audio encoding, muxing, verification,
/// sidecar generation, and report production.
///
/// # Lifecycle
///
/// 1. Create via `Exporter::new()`
/// 2. Write frames via `write_frame()` (may be called 0+ times)
/// 3. Write audio via `write_audio()` (may be called 0+ times)
/// 4. Call `finalize()` to complete the export (consumes self)
/// 5. The `ExportReport` contains all metadata and any warnings
///
/// # Thread Safety
///
/// `Exporter` is **not** `Sync` — it owns mutable encoder state.
/// It is safe to use from a single thread. The render pipeline is
/// single-threaded per ADR-004.
///
/// # Encoder Initialization
///
/// Video and audio encoders are created eagerly in `new()`. This
/// spawns FFmpeg subprocesses immediately. The encoders write to
/// temp files created via the `tempfile` crate.
///
/// # Examples
///
/// ```no_run
/// use std::path::Path;
/// use renderer_exporter::{Exporter, ExportConfig};
/// use renderer_exporter::report::ExportReport;
///
/// let config = ExportConfig::from_render_config(
///     &render_config,
///     Path::new("output.mp4").to_path_buf(),
/// )?;
/// let mut exporter = Exporter::new(config)?;
///
/// // For each rendered frame:
/// exporter.write_frame(&rgba_bytes)?;
///
/// // After all frames:
/// let report: ExportReport = exporter.finalize()?;
/// assert!(report.file_size_bytes > 0);
/// # Ok::<(), renderer_core::error::RenderError>(())
/// ```
#[non_exhaustive]
pub struct Exporter {
    config: ExportConfig,
    state: ExportState,
    video_encoder: VideoEncoder,
    audio_encoder: Option<AudioEncoder>,
    video_temp_path: PathBuf,
    audio_temp_path: PathBuf,
    frames_written: u64,
    audio_bytes_written: u64,
    report: ExportReport,
    timing_start: std::time::Instant,
}

impl Exporter {
    /// Create a new Exporter from an ExportConfig.
    ///
    /// Validates the config, creates temp files, and eagerly
    /// constructs the `VideoEncoder`. The `AudioEncoder` is created
    /// on the first call to `write_audio()` or in `finalize()` if
    /// no audio has been written.
    ///
    /// Spawns an FFmpeg subprocess for video encoding immediately.
    /// The subprocess writes to a temp file that is consumed by the
    /// muxer during `finalize()`.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Validation` if the config is invalid.
    /// Returns `RenderError::Ffmpeg` if FFmpeg cannot be found.
    /// Returns `RenderError::Encode` if the video encoder cannot be spawned.
    pub fn new(config: ExportConfig) -> Result<Self, RenderError>;

    /// Write a single RGBA frame to the video encoder.
    ///
    /// The frame data must be exactly `width * height * 4` bytes
    /// in RGBA order, matching the dimensions in the export config.
    ///
    /// Transitions state: `Idle → Encoding` on first call.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Validation` if called after `finalize()`.
    /// Returns `RenderError::Encode` if the video encoder fails.
    pub fn write_frame(&mut self, rgba_data: &[u8]) -> Result<(), RenderError>;

    /// Write PCM audio data to the audio encoder.
    ///
    /// PCM data must be **f32le** (32-bit little-endian float) format
    /// at the sample rate and channel count specified in the export
    /// config. Data is passed as raw bytes (`&[u8]`), matching the
    /// encoder API. Each chunk's byte length must be a multiple of
    /// `channels * 4`.
    ///
    /// The audio encoder is created on the first call to this method.
    ///
    /// Transitions state: `Idle → Encoding` on first call.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Validation` if called after `finalize()`.
    /// Returns `RenderError::Encode` if the audio encoder fails.
    pub fn write_audio(&mut self, pcm_data: &[u8]) -> Result<(), RenderError>;

    /// Finalize the export pipeline.
    ///
    /// Performs the following steps in order:
    /// 1. Finalize video encoder (flush FFmpeg stdin)
    /// 2. Finalize audio encoder (flush FFmpeg stdin)
    /// 3. Mux video + audio into the output container
    /// 4. Verify the output file
    /// 5. Write sidecar files (if configured)
    /// 6. Build and return the ExportReport
    ///
    /// This method **consumes** the Exporter. After calling `finalize()`,
    /// no further frames or audio can be written.
    ///
    /// Verification and sidecar failures are **non-fatal** — they are
    /// recorded in [`ExportReport::warnings`] and the report is still
    /// returned. This ensures the primary deliverable (the output file)
    /// is always available even if metadata steps fail.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Encode` if encoding or muxing fails.
    /// Returns `RenderError::Io` if temp file operations fail.
    pub fn finalize(self) -> Result<ExportReport, RenderError>;

    /// Cancel the export and clean up all temporary resources.
    ///
    /// Deletes all temporary files (video temp, audio temp) and
    /// transitions to `ExportState::Cancelled`. The Exporter is
    /// still consumed and cannot be reused after cancellation.
    ///
    /// This method is **idempotent** — calling `cancel()` when the
    /// pipeline is already `Cancelled` or `Done` is a no-op that
    /// simply consumes self.
    pub fn cancel(&mut self);

    /// Return the current pipeline state.
    pub fn state(&self) -> ExportState;

    /// Return the number of frames written so far.
    pub fn frames_written(&self) -> u64;

    /// Return the number of audio bytes written so far.
    pub fn audio_bytes_written(&self) -> u64;
}
```

### 5.3 Standalone Functions

Verification, sidecar, and report operations are exposed as standalone
module-level functions, not as `Exporter` methods. This keeps the API
surface honest — these functions do not require an `Exporter` instance.

```rust
// verify.rs — extended API
/// Verify the output file against expected configuration.
pub fn verify_output_with_config(
    path: &Path,
    expected: &ExportConfig,
) -> Result<OutputInfo, RenderError>;

// sidecar.rs — existing API, no changes
pub fn write_aitl_sidecar(output_path: &Path, aitl_path: &Path) -> Result<PathBuf, RenderError>;
pub fn write_render_log(output_path: &Path, report: &ExportReport) -> Result<PathBuf, RenderError>;

// report.rs — new ExportReport constructor
impl ExportReport {
    /// Create a new ExportReport from an ExportConfig.
    pub fn new(config: &ExportConfig) -> Self;
}
```

### 5.4 Backward Compatibility

The existing public API remains available:

| Existing API | Status | Action |
|-------------|--------|--------|
| `verify::OutputInfo` | **Keep** | Extend with audio fields |
| `verify::verify_output(path)` | **Keep** | Fix ffprobe bug |
| `sidecar::SidecarConfig` | **Keep** | No changes |
| `sidecar::write_aitl_sidecar()` | **Keep** | No changes |
| `sidecar::write_render_log()` | **Keep** | No changes |
| `report::RenderReport` | **Keep** | Preserved unchanged for backward compatibility |
| `report::ExportReport` | **New** | Separate struct, not an alias |

**Breaking changes**: None for existing consumers. The `Exporter` struct, `ExportConfig`, and `ExportReport` are purely additive. `RenderReport` is retained unchanged.

### 5.5 Error Model

All errors use `RenderError` from `renderer-core`:

| Error Variant | Export Stage |
|---------------|-------------|
| `Validation` | Invalid config, wrong frame size, wrong state transition |
| `Encode` | VideoEncoder or AudioEncoder failure |
| `Ffmpeg` | Muxer failure (delegated from encoder) |
| `Io` | Temp file creation, output verification, sidecar writing |
| `Internal` | Unexpected conditions (state machine violation) |

Every error includes:
- `stage`: Operation name (e.g., `"export_write_frame"`, `"export_finalize"`, `"export_mux"`)
- `message`: Human-readable description
- `path`: Optional file path involved

---

## 6. Pipeline Flow

### 6.1 Complete Export Pipeline

```
┌───────────────────────────────────────────────────────────────────┐
│                     renderer-cli main loop                        │
│                                                                   │
│  For each frame index (0..total_frames):                         │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  compositor.composite() → rgba_frame                      │    │
│  │  exporter.write_frame(&rgba_frame)                        │    │
│  └──────────────────────────────────────────────────────────┘    │
│                                                                   │
│  After all frames:                                               │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  audio_engine.mix() → pcm_audio                           │    │
│  │  exporter.write_audio(&pcm_audio_bytes)                   │    │
│  └──────────────────────────────────────────────────────────┘    │
│                                                                   │
│  Finalize:                                                       │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  let report = exporter.finalize()?;                       │    │
│  │  // Internally:                                          │    │
│  │  //   video_encoder.finish() → temp_video.h264            │    │
│  │  //   audio_encoder.finish() → temp_audio.aac             │    │
│  │  //   Muxer::mux(video, audio, output.mp4)                │    │
│  │  //   verify_output(output.mp4, &config)                  │    │
│  │  //   write_aitl_sidecar(output.mp4, aitl_path)           │    │
│  │  //   write_render_log(output.mp4, &report)               │    │
│  └──────────────────────────────────────────────────────────┘    │
└───────────────────────────────────────────────────────────────────┘
```

### 6.2 Scene Boundaries

**Rule**: The Exporter operates on a single continuous render — it does not know about scenes.

**Rationale**:
- The timeline renderer handles scene iteration and produces frames sequentially
- The Exporter is a linear pipeline (frames in → output out)
- Scene boundaries are a timeline concern, not an export concern
- This keeps the Exporter simple and testable

### 6.3 Temporary Files

| Temp File | Created By | Consumed By | Cleaned By |
|-----------|-----------|-------------|------------|
| `video_XXXXXX.h264` | `Exporter::new()` via `tempfile::NamedTempFile` | `Muxer::mux()` in `finalize()` | `tempfile` crate (auto-drop) |
| `audio_XXXXXX.aac` | `Exporter::new()` via `tempfile::NamedTempFile` | `Muxer::mux()` in `finalize()` | `tempfile` crate (auto-drop) |

**Rationale**: Video and audio are encoded to temp files, then muxed via stream copy. This avoids piping both streams simultaneously through a single FFmpeg process.

**Ownership**: `Exporter` holds `NamedTempFile` handles that persist until `finalize()` or `cancel()`. The `tempfile` crate guarantees cleanup on drop, even during panics.

### 6.4 Failure Behavior

| Failure Point | Behavior |
|---------------|----------|
| `write_frame()` fails | Encoder error propagated; temp files cleaned up on drop |
| `write_audio()` fails | Encoder error propagated; temp files cleaned up on drop |
| `finalize()` — video encoder fails | Error propagated; audio temp cleaned up |
| `finalize()` — audio encoder fails | Error propagated; video temp cleaned up |
| `finalize()` — muxer fails | Error propagated; all temps cleaned up |
| `finalize()` — verification fails | **Non-fatal**; recorded in `ExportReport::warnings`; report still returned |
| `finalize()` — sidecar fails | **Non-fatal**; recorded in `ExportReport::warnings`; report still returned |
| `cancel()` called | All temps deleted; state → Cancelled |

**Design decision**: Verification and sidecar failures are non-fatal during `finalize()`. The primary deliverable is the output file. If verification fails, the report notes the failure in `warnings`. This matches real-world usage where partial output is better than no output.

### 6.5 Cancellation

```rust
// Caller cancels during frame loop:
if should_cancel {
    exporter.cancel();  // Cleans up all temps, consumes self
    return Ok(());
}
```

**Guarantees**:
- All temporary files are deleted
- No partial output file is left on disk (the output path is only written by Muxer on success)
- `cancel()` is idempotent — safe to call on an already-cancelled or completed exporter
- After `cancel()`, the Exporter is consumed and cannot be reused

### 6.6 Progress Reporting

The Exporter emits progress through `tracing` structured logging:

```rust
tracing::info!(
    frame = frame_index,
    total = total_frames,
    stage = "export_encode",
    "Encoding frame"
);

tracing::info!(
    stage = "export_mux",
    output = %output_path.display(),
    "Muxing output"
);
```

**Future**: `ProgressReport` via IPC channel (deferred to CLI integration phase).

---

## 7. Configuration Bridge

### 7.1 ExportConfig Construction

`ExportConfig::from_render_config()` maps the project-level `RenderConfig` to encoder-specific types:

```rust
use renderer_encoder::codec::{parse_video_codec, parse_audio_codec};
use renderer_encoder::config::EncoderConfig;
use renderer_encoder::container::ContainerFormat;

impl ExportConfig {
    pub fn from_render_config(
        config: &RenderConfig,
        output_path: PathBuf,
    ) -> Result<Self, RenderError> {
        let video_codec = parse_video_codec(&config.video_codec)?;
        let audio_codec = parse_audio_codec(&config.audio_codec)?;
        let container = infer_container(video_codec, Some(audio_codec))?;

        let mut encoder = EncoderConfig::new(video_codec, audio_codec, container);

        // Apply quality-based defaults
        apply_quality_preset(&mut encoder, &config.quality);

        Ok(Self {
            encoder,
            output_path,
            aitl_path: None,
            write_sidecars: true,
            write_render_log: true,
        })
    }
}
```

### 7.2 Container Inference

Since `renderer-encoder` does not provide a container-from-codec-pair inference
function, the exporter implements this logic locally:

```rust
/// Infer the container format from codec combination.
///
/// Returns the most appropriate container for the given codec pair.
/// Returns an error for unsupported combinations (e.g., Opus in MP4).
fn infer_container(
    video: VideoCodec,
    audio: Option<AudioCodec>,
) -> Result<ContainerFormat, RenderError> {
    match (video, audio) {
        // H.264/H.265 with AAC → MP4
        (VideoCodec::H264 | VideoCodec::H265, Some(AudioCodec::AAC)) => {
            Ok(ContainerFormat::MP4)
        }
        // VP9 with Opus → WebM
        (VideoCodec::VP9, Some(AudioCodec::Opus)) => Ok(ContainerFormat::WebM),
        // AV1 with Opus → WebM
        (VideoCodec::AV1, Some(AudioCodec::Opus)) => Ok(ContainerFormat::WebM),
        // AV1 with AAC → MP4
        (VideoCodec::AV1, Some(AudioCodec::AAC)) => Ok(ContainerFormat::MP4),
        // Any video with no audio → GIF
        (_, None) => Ok(ContainerFormat::GIF),
        // Unsupported combinations
        _ => Err(RenderError::Validation {
            message: format!(
                "Unsupported codec combination: video={} audio={}",
                video,
                audio.map(|a| a.to_string()).unwrap_or_else(|| "none".into())
            ),
            stage: "export_config".into(),
            path: None,
        }),
    }
}
```

### 7.3 Quality Mapping

The `quality` string from `RenderConfig` maps to encoding parameters:

```rust
fn apply_quality_preset(encoder: &mut EncoderConfig, quality: &str) {
    match quality.to_lowercase().as_str() {
        "low" => {
            encoder.video.crf = 28;
            encoder.audio.bitrate = 128_000;
        }
        "medium" | _ => {
            // "medium" and unrecognized values use encoder defaults
            // EncoderConfig::new() already sets codec-specific defaults
        }
        "high" => {
            encoder.video.crf = 18;
            encoder.audio.bitrate = 256_000;
        }
    }
}
```

### 7.4 Encoder Config Bridge

When constructing `VideoEncoder` and `AudioEncoder`, the exporter converts
`EncoderConfig` fields to the encoder-specific types:

```rust
use renderer_encoder::video::VideoConfig;
use renderer_encoder::audio_enc::AudioConfig;

/// Convert EncoderConfig fields to VideoConfig for VideoEncoder::new().
fn video_config(encoder: &EncoderConfig) -> VideoConfig {
    VideoConfig {
        codec: encoder.video_codec,
        width: encoder.video.width,
        height: encoder.video.height,
        fps: encoder.video.fps,
        crf: encoder.video.crf,
        preset: encoder.video.preset.clone(),
        pixel_format: encoder.video.pixel_format.clone(),
        thread_count: encoder.thread_count,
        movflags: matches!(encoder.container, ContainerFormat::MP4),
    }
}

/// Convert EncoderConfig fields to AudioConfig for AudioEncoder::new().
fn audio_config(encoder: &EncoderConfig) -> AudioConfig {
    AudioConfig {
        codec: encoder.audio_codec,
        sample_rate: encoder.audio.sample_rate,
        channels: encoder.audio.channels,
        bitrate: encoder.audio.bitrate,
    }
}
```

---

## 8. Error Model

### 8.1 Error Context

Every error includes a `stage` field identifying the pipeline stage:

| Stage String | Meaning |
|-------------|---------|
| `"export_config"` | Configuration validation |
| `"export_new"` | Exporter construction |
| `"export_write_frame"` | Frame write to video encoder |
| `"export_write_audio"` | Audio write to audio encoder |
| `"export_finalize_video"` | Video encoder finalization |
| `"export_finalize_audio"` | Audio encoder finalization |
| `"export_mux"` | Muxing video + audio |
| `"export_verify"` | Output verification |
| `"export_sidecar"` | Sidecar file generation |
| `"export_report"` | Report serialization |

### 8.2 Error Recovery Rules

1. **No retries** — All errors are terminal. The caller decides whether to retry.
2. **No panics** — All errors propagate via `Result`.
3. **No `unwrap()` in production code** — Checked by architecture compliance tests.
4. **No `expect()` in production code** — Checked by architecture compliance tests.
5. **Temp files cleaned up via `Drop`** — `tempfile::NamedTempFile` auto-deletes.

---

## 9. Validation

### 9.1 Configuration Validation (at Exporter::new)

| Rule | Error | Stage |
|------|-------|-------|
| `output_path` parent directory exists | `Validation` | `export_config` |
| `video_codec` is supported | `Validation` | `export_config` |
| `audio_codec` is supported | `Validation` | `export_config` |
| `video_codec` + `container` compatible | `Validation` | `export_config` |
| `audio_codec` + `container` compatible | `Validation` | `export_config` |
| `width > 0` | `Validation` | `export_config` |
| `height > 0` | `Validation` | `export_config` |
| `width` and `height` are even | `Validation` | `export_config` |
| `fps > 0` | `Validation` | `export_config` |

Delegates to `renderer_encoder::validation::validate_encoding_params()`.

### 9.2 Runtime Validation (during write_frame/write_audio)

| Rule | Error | Stage |
|------|-------|-------|
| State must be `Idle` or `Encoding` | `Validation` | `export_write_*` |
| `rgba_data.len() == width * height * 4` | `Validation` | `export_write_frame` |
| `pcm_data.len() % (channels * 4) == 0` | `Encode` | `export_write_audio` |

### 9.3 Output Verification (during finalize)

| Check | Tolerance | Source |
|-------|-----------|--------|
| File exists | Exact | `std::fs::metadata` |
| File size > 0 | Exact | `std::fs::metadata` |
| Duration within expected | ±0.02s | `ffprobe` |
| Width matches config | Exact | `ffprobe` |
| Height matches config | Exact | `ffprobe` |
| Video codec matches config | Exact | `ffprobe` |
| Audio stream present | Boolean | `ffprobe` |

### 9.4 Verification Tolerance

**Duration tolerance**: ±0.02 seconds (half a frame at 24fps).

**Rationale**: Matches the tolerance established by `renderer-audio` (§7.3 of TASK-028 spec).

---

## 10. Test Strategy

### 10.1 Test Categories

| Category | Target | Description |
|----------|--------|-------------|
| Unit Tests | 130+ | Each module's public API (config, state, exporter, verify, report, sidecar) |
| Integration Tests | 78+ | End-to-end pipeline with real/mocked encoders |
| Architecture Tests | 30+ | Centralized `PRODUCTION_FILES` pattern |
| Golden-File Tests | 32+ | Snapshot comparison of ExportReport JSON |
| Error Recovery Tests | 55+ | Every error path at every stage |
| Edge Case Tests | 68+ | Zero frames, zero audio, very large frames, cancellation |
| Determinism Tests | 14+ | Same input → same output |
| Stress Tests | 28+ | 1000+ frames, large audio streams, 4K resolution |
| Benchmarks | 5+ | Startup latency, finalize throughput |
| **Total** | **≥300** | |

### 10.2 Test Fixtures

```rust
/// Generate a solid-color RGBA frame buffer.
pub fn generate_rgba_frame(width: u32, height: u32, color: [u8; 4]) -> Vec<u8>;

/// Generate a gradient RGBA frame buffer.
pub fn generate_gradient_frame(width: u32, height: u32) -> Vec<u8>;

/// Generate f32le PCM audio (sine wave) as raw bytes.
///
/// Each sample is a 32-bit little-endian float. The returned `Vec<u8>`
/// has length `duration_secs * sample_rate * channels * 4`.
pub fn generate_test_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    frequency: f64,
) -> Vec<u8>;

/// Create a minimal ExportConfig for testing.
pub fn test_export_config(output_path: &Path) -> ExportConfig;

/// Create a minimal RenderConfig for testing.
pub fn test_render_config() -> RenderConfig;
```

### 10.3 Test Matrix

| Module | Happy | Edge | Error | Arch | Golden | Stress | Determ. | **Total** |
|--------|-------|------|-------|------|--------|--------|---------|-----------|
| `config.rs` | 10 | 6 | 5 | 4 | 2 | 0 | 0 | **27** |
| `state.rs` | 12 | 8 | 8 | 4 | 0 | 0 | 0 | **32** |
| `exporter.rs` | 25 | 15 | 12 | 4 | 6 | 5 | 4 | **71** |
| `verify.rs` | 14 | 10 | 8 | 4 | 4 | 3 | 0 | **43** |
| `report.rs` | 12 | 8 | 5 | 4 | 6 | 3 | 4 | **42** |
| `sidecar.rs` | 10 | 6 | 5 | 4 | 4 | 2 | 0 | **31** |
| `lib.rs` | 0 | 0 | 0 | 10 | 0 | 0 | 0 | **10** |
| `integration/` | 25 | 15 | 12 | 0 | 10 | 10 | 6 | **78** |
| `benches/` | 0 | 0 | 0 | 0 | 0 | 5 | 0 | **5** |
| **Total** | **108** | **68** | **55** | **30** | **32** | **28** | **14** | **339** |

### 10.4 Architecture Compliance Tests

All tests use the centralized `PRODUCTION_FILES` pattern from `renderer-encoder`:

```rust
#[cfg(test)]
mod arch_tests {
    const PRODUCTION_FILES: &[&str] = &[
        "src/lib.rs",
        "src/exporter.rs",
        "src/state.rs",
        "src/config.rs",
        "src/verify.rs",
        "src/report.rs",
        "src/sidecar.rs",
    ];

    fn production_code(source: &str) -> &str { /* ... */ }
    fn source_for(file: &str) -> &'static str { /* ... */ }
    fn assert_no_pattern(pattern: &str, file: &str) { /* ... */ }

    #[test]
    fn no_unsafe_in_any_production_file() { /* ... */ }
    #[test]
    fn no_unwrap_in_any_production_file() { /* ... */ }
    #[test]
    fn no_expect_in_any_production_file() { /* ... */ }
    #[test]
    fn no_println_in_any_production_file() { /* ... */ }
    #[test]
    fn no_dbg_in_any_production_file() { /* ... */ }
    #[test]
    fn no_eprintln_in_any_production_file() { /* ... */ }
    #[test]
    fn no_todo_in_any_production_file() { /* ... */ }
    #[test]
    fn no_unimplemented_in_any_production_file() { /* ... */ }
    #[test]
    fn no_fixme_in_any_production_file() { /* ... */ }
    #[test]
    fn no_mutable_statics_in_any_production_file() { /* ... */ }
    #[test]
    fn no_direct_command_new_in_non_encoder_files() { /* ... */ }
    #[test]
    fn no_untyped_error_returns() { /* ... */ }
}
```

### 10.5 Golden-File Tests

```rust
#[test]
fn export_report_matches_snapshot() {
    let report = create_test_export_report();
    let json = report.to_json().unwrap();
    insta::assert_snapshot!("export_report_basic", json);
}
```

### 10.6 Stress Tests

```rust
#[test]
fn export_1000_frames() {
    // Write 1000 frames and verify output
}

#[test]
fn export_large_audio_stream() {
    // Write 60 seconds of PCM audio and verify output
}

#[test]
fn export_zero_frames_with_audio_only() {
    // Audio-only export (valid for GIF-less pipelines)
}
```

---

## 11. Performance Targets

### 11.1 Latency

| Operation | Target | Measurement |
|-----------|--------|-------------|
| Exporter construction | < 10ms | `ExportConfig` validation + temp file creation + encoder spawn |
| `write_frame()` per frame | < 5ms overhead | Time in exporter code (excluding encoder) |
| `write_audio()` per chunk | < 2ms overhead | Time in exporter code (excluding encoder) |
| `finalize()` | < 500ms overhead | Time in exporter code (excluding encode/mux) |
| Total pipeline overhead | < 1% of total render time | Exporter orchestration overhead |

### 11.2 Memory

| Resource | Limit |
|----------|-------|
| Exporter struct | < 1 KB |
| Frame buffer (single) | `width * height * 4` bytes |
| Audio buffer (chunk) | 64 KB (configurable) |
| Temp files | Bounded by output size |
| Report data | < 10 KB |

### 11.3 Disk

| Resource | Behavior |
|----------|----------|
| Temp video file | Created at construction, deleted after mux |
| Temp audio file | Created at construction, deleted after mux |
| Output file | Created by Muxer on success |
| Sidecar files | Created after verification |

### 11.4 Benchmark Goals

| Benchmark | Target |
|-----------|--------|
| `Exporter::new()` | < 10ms |
| `write_frame()` (1920x1080) | < 5ms |
| `write_audio()` (44100Hz stereo, 1s chunk) | < 2ms |
| `finalize()` (100 frames, 1s audio) | < 500ms |

---

## 12. Milestones

### M1: Cleanup & Foundation

**Scope**: Fix known bugs, establish architecture, clean up existing code.

**Tasks**:
1. Fix ffprobe bug in `verify.rs` — call `ffprobe` instead of `ffmpeg`
2. Create centralized `arch_tests` module with `PRODUCTION_FILES` array
3. Replace per-file arch compliance tests with centralized tests
4. Fix sidecar stage tags (`"verify"` → `"sidecar"`)
5. Fix report timestamp format (ISO-8601 UTC)
6. Fix determinism claim (explicit sorted JSON serialization)
7. Add `PartialEq` derive to `RenderReport`
8. Create `config.rs` with `ExportConfig`, `from_render_config()`, config bridge functions, `infer_container()`, `apply_quality_preset()`
9. Create `state.rs` with `ExportState` enum and transition logic
10. Add `OutputInfo` audio metadata fields
11. Create `tests/common/fixtures.rs` with test generators
12. Add `#[non_exhaustive]` to `ExportConfig`, `ExportReport`, `Exporter`
13. Add `tempfile` as production dependency
14. Add `which` as production dependency (for ffprobe discovery)

**Files changed**: verify.rs, report.rs, sidecar.rs, lib.rs, Cargo.toml (modify); config.rs, state.rs, tests/common/fixtures.rs (create)

**Estimated LOC**: ~250 added, ~50 removed
**Estimated tests**: ~88

### M2: Exporter Orchestration

**Scope**: Implement the core `Exporter` struct and pipeline.

**Tasks**:
1. Implement `Exporter::new()` with config validation, temp file creation, and eager video encoder construction
2. Implement `Exporter::write_frame()` — RGBA → VideoEncoder pipe
3. Implement `Exporter::write_audio()` — PCM → AudioEncoder pipe (lazy audio encoder creation)
4. Implement `Exporter::finalize()` — finish encoders, mux, verify, sidecar, report
5. Implement `Exporter::cancel(&mut self)` — idempotent temp file cleanup
6. Add `renderer-encoder` dependency to `Cargo.toml`
7. Implement ExportReport construction in `finalize()`
8. Add per-stage timing to ExportReport
9. Add warning accumulation for non-fatal failures
10. Implement `ExportReport::new()` constructor

**Files changed**: exporter.rs (create); Cargo.toml (modify); lib.rs (modify)

**Estimated LOC**: ~600
**Estimated tests**: ~128

### M3: Integration Tests & Golden Outputs

**Scope**: End-to-end pipeline testing with real FFmpeg.

**Tasks**:
1. Create `tests/integration/exporter_tests.rs` — full pipeline tests
2. Create `tests/integration/verify_tests.rs` — verification integration
3. Create `tests/integration/report_tests.rs` — report generation
4. Create `tests/integration/sidecar_tests.rs` — sidecar generation
5. Add golden-file snapshot tests for ExportReport JSON
6. Add error recovery tests for every failure point
7. Add edge case tests (zero frames, zero audio, large frames)
8. Add determinism tests (same input → same output)
9. Validate against real FFmpeg binary (skip if unavailable)
10. Add stress tests (1000+ frames)

**Files changed**: tests/integration/*.rs (create)

**Estimated LOC**: ~350
**Estimated tests**: ~78

### M4: CLI Integration & Reporting

**Scope**: Wire into `renderer-cli`, finalize reporting.

**Tasks**:
1. Add `renderer-exporter` as dependency of `renderer-cli`
2. Create CLI render loop integration point
3. Add `ExportReport` serialization for IPC
4. Add `ProgressReport` emission during export
5. Update sidecar generation for CLI output directory
6. Add render log format versioning

**Files changed**: renderer-cli (modify); sidecar.rs, report.rs (extend)

**Estimated LOC**: ~150
**Estimated tests**: ~25

### M5: Production Hardening & Benchmarks

**Scope**: Stress tests, determinism verification, API freeze.

**Tasks**:
1. Add Criterion benchmarks for all public APIs
2. Add stress tests for large exports (4K resolution, 10-minute video)
3. Add determinism verification (serialized report byte-identical)
4. Add memory profiling tests
5. Add regression test suite
6. Documentation: doc tests for all public APIs

**Files changed**: benches/ (create); tests/stress/ (create)

**Estimated LOC**: ~200
**Estimated tests**: ~20

---

## 13. Documentation Updates

| Document | Update Required |
|----------|----------------|
| `MODULES.md` §18 | Update with new API signatures (Exporter, ExportReport) — **required per §1.6** |
| `ARCHITECTURE.md` §8 | Update renderer-exporter description and dependency graph |
| `README.md` (crate) | Rewrite with Exporter as primary API |
| `CHANGELOG.md` | Add TASK-030 entry |
| `CURRENT_STATE.md` | Update renderer-exporter test count and capabilities |
| `ROADMAP_STATUS.md` | Mark TASK-030 complete |
| `TASK_QUEUE.md` | Mark TASK-030 complete |
| Doc comments | All public APIs must have `///` doc comments with examples |

---

## 14. Risks

### 14.1 Architecture Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Exporter becomes a "God object" | High | Low | Strict composition pattern; Exporter delegates to encoder/verify/sidecar/report |
| Circular dependency with encoder | High | Low | Exporter depends on encoder, not vice versa; enforced by Cargo.toml |
| State machine complexity | Medium | Low | Simple 7-state enum with explicit transitions; fully tested |

### 14.2 Pipeline Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Encoder API changes break Exporter | High | Low | Depend on stable encoder public API; version pinning |
| Temp file cleanup on panic | Medium | Low | `tempfile` crate handles cleanup on drop; no manual cleanup in Drop impl |
| Large file temp storage | Medium | Low | Temp files use system temp directory; auto-cleaned |

### 14.3 Performance Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Exporter overhead degrades render time | High | Low | Overhead target < 1%; benchmark gate in M5 |
| Memory spike during muxing | Medium | Low | Muxer uses stream copy, not re-encoding; low memory |

### 14.4 Compatibility Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| FFmpeg probe output format changes | Medium | Low | Robust JSON parsing with fallback; ffprobe is stable |
| Cross-platform temp file paths | Low | Low | `tempfile` crate handles OS differences |

### 14.5 CI Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Tests require real FFmpeg | Medium | Medium | Integration tests skip if FFmpeg unavailable; unit tests use mocks |
| Golden-file snapshots differ across platforms | Low | Low | Use `insta` with `--force-update` on first run |

---

## 15. Acceptance Criteria

### 15.1 Functional

- [ ] `Exporter::new(ExportConfig)` creates a valid exporter with eager video encoder
- [ ] `Exporter::write_frame()` pipes RGBA to VideoEncoder
- [ ] `Exporter::write_audio()` creates audio encoder on first call, pipes PCM f32le bytes
- [ ] `Exporter::finalize()` completes the full pipeline
- [ ] `Exporter::cancel(&mut self)` is idempotent and cleans up all resources
- [ ] `ExportReport` contains all specified fields including `warnings`
- [ ] Non-fatal verification/sidecar failures are recorded in `ExportReport::warnings`
- [ ] `verify_output()` correctly calls `ffprobe` (not `ffmpeg` with ffprobe flags)
- [ ] `verify_output_with_config()` validates against RenderConfig
- [ ] Sidecar files are generated correctly
- [ ] Render log JSON is valid and deterministic
- [ ] `ExportConfig::from_render_config()` correctly maps codec strings to enums
- [ ] Container format is correctly inferred from codec combination
- [ ] Quality preset maps to appropriate CRF/bitrate defaults

### 15.2 Non-Functional

- [ ] ≥300 tests passing (see §10.3: 339 target)
- [ ] Zero `unsafe` in production code
- [ ] Zero `.unwrap()` in production code
- [ ] Zero `.expect()` in production code
- [ ] Zero `println!` in production code
- [ ] Zero `dbg!` in production code
- [ ] Zero `eprintln!` in production code
- [ ] Zero `todo!()` / `unimplemented!()` in production code
- [ ] Zero `FIXME` / `TODO` comments in production code
- [ ] `cargo clippy --workspace` clean
- [ ] `cargo fmt --check` clean
- [ ] `cargo build --workspace` succeeds
- [ ] All doc tests compile and pass
- [ ] Exporter overhead < 1% of total render time

### 15.3 Architecture

- [ ] Exporter does NOT construct FFmpeg commands
- [ ] Exporter does NOT spawn FFmpeg subprocesses directly
- [ ] All FFmpeg interaction goes through `renderer-encoder`
- [ ] No circular dependencies
- [ ] Exporter depends on: `renderer-core`, `renderer-encoder`, `which`, `tempfile`
- [ ] No dependency on `renderer-audio`, `renderer-compositor`, `renderer-effects`
- [ ] Centralized `PRODUCTION_FILES` architecture test pattern

### 15.4 Testing

- [ ] Unit tests for every public function
- [ ] Integration tests with real/mocked FFmpeg
- [ ] Golden-file snapshot tests for ExportReport
- [ ] Error recovery tests for every failure stage
- [ ] Edge case tests (zero frames, zero audio, large frames)
- [ ] Determinism tests (same input → same output)
- [ ] Stress tests (1000+ frames)
- [ ] Architecture compliance tests (centralized pattern)

### 15.5 Quality Gates

- [ ] All acceptance criteria above satisfied
- [ ] No regressions in existing renderer-exporter tests
- [ ] No regressions in renderer-encoder tests
- [ ] Documentation updated for all changed documents
- [ ] MODULES.md §18 updated to match new API
- [ ] CHANGELOG updated
- [ ] Session log updated

### 15.6 Definition of Done

- [ ] All M1–M5 milestones complete
- [ ] All acceptance criteria satisfied
- [ ] All quality gates passing
- [ ] Platform CTO review approved
- [ ] Ready for TASK-030 Phase 4 (Production Hardening)

---

## 16. References

- MODULES.md §18 — Exporter specification
- ARCHITECTURE.md §8 — renderer-exporter description
- ADR-004 — FFmpeg subprocess architecture
- TASK-028 — Audio Engine specification (pattern reference)
- TASK-029 — FFmpeg Encoder Engine specification (pattern reference)
- `renderer-encoder/src/lib.rs` — Centralized arch test pattern
- `renderer-encoder/src/video.rs` — VideoEncoder API, VideoConfig type
- `renderer-encoder/src/audio_enc.rs` — AudioEncoder API, AudioConfig type
- `renderer-encoder/src/muxer.rs` — Muxer API
- `renderer-encoder/src/config.rs` — EncoderConfig, VideoEncodeConfig, AudioEncodeConfig
- `renderer-encoder/src/codec.rs` — parse_video_codec(), parse_audio_codec()
- `renderer-encoder/src/container.rs` — ContainerFormat, parse_container_format()
- `renderer-encoder/src/validation.rs` — validate_encoding_params()
- `renderer-core/src/error.rs` — RenderError variants
- `renderer-core/src/project.rs` — RenderConfig, Resolution

---

**Document Version**: 2.0
**Created**: 2026-07-28
**Revised**: 2026-07-28 (Post Architecture Review)
**Status**: Phase 2 Specification — Revised
**Architecture Compliance**: ADR-004 (FFmpeg subprocess model)
