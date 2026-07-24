# TASK-023 Milestone 2: Rust Renderer Core — Engineering Specification

**Status:** DRAFT
**Date:** 2026-07-22
**Author:** Platform Engineer
**Version:** 1.0

---

## 1. Executive Summary

This milestone implements the core Rust rendering engine that receives a complete AITL document from the Python platform via stdin/stdout JSON, resolves assets, builds an internal frame schedule, composites every frame, applies motion and effects, renders subtitles, mixes audio, encodes the result via external FFmpeg, and produces the final MP4. The Rust binary runs as an isolated subprocess. The Python platform remains the sole orchestrator. Communication is JSON over stdin/stdout. There is no FFI, no Python bindings, and no embedded Python in this milestone.

---

## 2. Goals

- Implement the complete rendering pipeline in Rust as a Cargo workspace of focused crates.
- Accept AITL JSON from stdin, produce a valid MP4, and report structured progress on stdout.
- Resolve all asset references (images, video, audio, fonts) from the local filesystem.
- Apply motion transforms (Ken Burns, pan, zoom, rotation) to image clips.
- Composite multiple video tracks in z-order with alpha blending.
- Apply visual effects (drop shadow, glow, blur, color grade, chroma key).
- Render animated captions with word-level highlighting using `ab_glyph`.
- Mix audio tracks with ducking via external FFmpeg subprocess.
- Encode frames and mux the final output via external FFmpeg subprocess.
- Report deterministic progress via stdout JSON lines.
- Translate all internal errors into a structured `RenderError` hierarchy that maps 1:1 to Python `RendererProviderError`.
- Achieve cold startup under 250 ms, single-frame 1080p render under 50 ms, and IPC overhead under 10 ms.
- Pass all quality gates: `cargo fmt`, `cargo clippy`, `cargo test`, `cargo bench`, architecture audit.

---

## 3. Non-Goals

- GPU-accelerated rendering (Vulkan, OpenGL, Metal, WebGPU) — future milestone.
- Distributed rendering across multiple machines.
- Real-time preview mode.
- Python bindings or PyO3 integration.
- FFI to C++ Audio Engine or FFmpeg Engine (deferred to Milestone 3).
- Plugin loading or WASM execution.
- Network asset fetching.
- Hardware-accelerated encoding (NVENC, QSV, AMF).
- LUT-based color grading from `.cube` files.
- ASS/SSA subtitle format import.
- Multiple output format support (only MP4 in this milestone).

---

## 4. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Python Platform                              │
│                                                                     │
│   RustRendererProvider (M1)                                         │
│       │                                                             │
│       ▼                                                             │
│   stdin JSON ──────── subprocess ──────── stdout JSON               │
│                          │                                          │
└──────────────────────────┼──────────────────────────────────────────┘
                           │
┌──────────────────────────┼──────────────────────────────────────────┐
│                     renderer-cli                                     │
│                     (binary entry point)                             │
│                          │                                          │
│                          ▼                                          │
│                  ┌──────────────┐                                   │
│                  │   IPC Layer  │  stdin parse, stdout progress,    │
│                  └──────┬───────┘  exit codes                       │
│                         │                                           │
│              ┌──────────┼──────────┐                                │
│              ▼          ▼          ▼                                 │
│         ┌────────┐ ┌────────┐ ┌────────┐                           │
│         │ parser │ │assets  │ │timeline│                           │
│         │  (AITL)│ │ loader │ │builder │                           │
│         └───┬────┘ └───┬────┘ └───┬────┘                           │
│             │          │          │                                  │
│             ▼          ▼          ▼                                  │
│         ┌─────────────────────────────────┐                        │
│         │         Frame Scheduler          │                        │
│         │   (frame timing, scene bounds)   │                        │
│         └──────────────┬──────────────────┘                        │
│                        │                                            │
│    ┌───────────────────┼───────────────────┐                       │
│    ▼                   ▼                   ▼                        │
│ ┌────────┐      ┌──────────┐        ┌──────────┐                   │
│ │ motion │      │ effects  │        │ subtitle │                   │
│ │ engine │      │  engine  │        │  engine  │                   │
│ └───┬────┘      └────┬─────┘        └────┬─────┘                   │
│     │                │                   │                          │
│     └────────┬───────┴───────────────────┘                          │
│              ▼                                                      │
│         ┌────────┐                                                  │
│         │ camera │  (compositor — z-order, alpha blend)             │
│         └───┬────┘                                                  │
│             │                                                       │
│             ▼                                                       │
│         ┌──────────┐                                                │
│         │ encoder  │  (external FFmpeg subprocess)                  │
│         └────┬─────┘                                                │
│              │                                                      │
│              ▼                                                      │
│         ┌──────────┐                                                │
│         │ exporter │  (output verification, sidecar)                │
│         └──────────┘                                                │
└─────────────────────────────────────────────────────────────────────┘
```

### 4.1 Communication Flow

```
Python                         Rust
  │                              │
  │  stdin: JSON request         │
  │  ──────────────────────►     │
  │                              │  parse AITL
  │                              │  resolve assets
  │  stdout: {"stage":"assets",  │
  │           "current":N,       │
  │           "total":M}         │
  │  ◄──────────────────────     │
  │                              │
  │                              │  render frames (rayon parallel)
  │  stdout: {"stage":"render",  │
  │           "current":N,       │
  │           "total":M}         │
  │  ◄──────────────────────     │
  │                              │
  │                              │  encode via FFmpeg
  │  stdout: {"stage":"encode",  │
  │           "current":N,       │
  │           "total":M}         │
  │  ◄──────────────────────     │
  │                              │
  │  stdout: {"success":true,    │
  │           "output_path":..., │
  │           "total_frames":N,  │
  │           "duration":...,    │
  │           "metadata":{...}}  │
  │  ◄──────────────────────     │
  │                              │
  │  exit code: 0                │
```

---

## 5. Workspace Layout

```
renderer/
  Cargo.toml                    # workspace root
  crates/
    renderer-cli/               # binary entry point (clap CLI, IPC, main loop)
      Cargo.toml
      src/
        main.rs                 # CLI argument parsing, stdin/stdout IPC, dispatch
    renderer-core/              # core types, error hierarchy, config, project model
      Cargo.toml
      src/
        lib.rs                  # re-exports
        error.rs                # RenderError hierarchy (thiserror)
        config.rs               # RenderConfig, VideoConfig, AudioConfig
        project.rs              # Project, Timeline, Scene, Track, Segment, Clip, Caption
        progress.rs             # ProgressReport, Stage enum
        ipc.rs                  # stdin JSON parse, stdout JSON write, exit codes
        deterministic.rs        # deterministic JSON serialization (sorted keys)
    renderer-image/             # image decoding, resizing, pixel buffer management
      Cargo.toml
      src/
        lib.rs                  # re-exports
        decoder.rs              # decode images from bytes/file (PNG, JPEG, WebP, BMP, TIFF)
        cache.rs                # image cache (asset_id → RgbaImage)
        resize.rs               # resize/crop to target resolution
    renderer-timeline/          # timeline analysis, frame schedule, scene boundaries
      Cargo.toml
      src/
        lib.rs                  # re-exports
        builder.rs              # build FrameSchedule from Project
        schedule.rs             # FrameSchedule, FrameEntry, SceneBoundary
        timing.rs               # frame timing arithmetic (RationalTime → frame index)
    renderer-motion/            # motion engine (Ken Burns, pan, zoom, rotation)
      Cargo.toml
      src/
        lib.rs                  # re-exports
        transform.rs            # FrameTransform, AffineMatrix
        compute.rs              # compute_frame_transform (interpolation, easing)
        apply.rs                # apply_motion (affine warp on RgbaImage)
        easing.rs               # easing functions (linear, ease-in, ease-out, ease-in-out, cubic)
    renderer-effects/           # visual effects (shadow, glow, blur, color grade, chroma key)
      Cargo.toml
      src/
        lib.rs                  # re-exports
        types.rs                # Effect, EffectParams, ColorGradeParams, ChromaKeyParams
        shadow.rs               # drop shadow
        glow.rs                 # glow/bloom
        blur.rs                 # gaussian blur, box blur
        color_grade.rs          # lift/gamma/gain, contrast, saturation, temperature
        chroma_key.rs           # chroma key with spill suppression
        pipeline.rs             # apply_effects (dispatch to individual effect processors)
    renderer-subtitle/          # subtitle rendering with word-level highlighting
      Cargo.toml
      src/
        lib.rs                  # re-exports
        font.rs                 # font loading via ab_glyph, font cache
        layout.rs               # word positioning, line breaking, background pill
        render.rs               # render_caption onto frame buffer
    renderer-audio/             # audio mixing via external FFmpeg subprocess
      Cargo.toml
      src/
        lib.rs                  # re-exports
        mixer.rs                # AudioMixer: decode, mix, duck, fade via FFmpeg
        ffmpeg.rs               # FFmpeg process discovery (which crate), command building
    renderer-encoder/           # video encoding via external FFmpeg subprocess
      Cargo.toml
      src/
        lib.rs                  # re-exports
        video.rs                # VideoEncoder: RGBA → H.264 packets via FFmpeg
        audio_enc.rs            # AudioEncoder: PCM → AAC packets via FFmpeg
        muxer.rs                # Muxer: combine video + audio into MP4 via FFmpeg
        ffmpeg.rs               # FFmpeg process management, probe, format detection
    renderer-exporter/          # output verification, sidecar files, render report
      Cargo.toml
      src/
        lib.rs                  # re-exports
        verify.rs               # verify output (duration, resolution, frame count)
        report.rs               # RenderReport struct
        sidecar.rs              # write AITL copy, render log
  tests/
    integration/                # integration tests (golden files, full pipeline)
    fixtures/                   # test AITL files, test images, test audio
```

### 5.1 Crate Responsibilities

| Crate | Responsibility | Depends On |
|---|---|---|
| `renderer-cli` | Binary entry point, clap CLI, IPC orchestration, main render loop | `renderer-core`, `renderer-timeline`, `renderer-image`, `renderer-motion`, `renderer-effects`, `renderer-subtitle`, `renderer-audio`, `renderer-encoder`, `renderer-exporter` |
| `renderer-core` | Error types, config, project model, progress reporting, deterministic JSON, IPC protocol | `serde`, `serde_json`, `thiserror`, `indexmap` |
| `renderer-image` | Image decode/encode, pixel buffer, image cache, resize | `image`, `renderer-core` |
| `renderer-timeline` | Timeline analysis, frame schedule construction, scene boundary detection | `renderer-core` |
| `renderer-motion` | Motion transforms, easing, affine warp | `renderer-core`, `renderer-image` |
| `renderer-effects` | Visual effects pipeline | `renderer-core`, `renderer-image` |
| `renderer-subtitle` | Caption rendering with word-level highlighting | `renderer-core`, `renderer-image`, `ab_glyph` |
| `renderer-audio` | Audio decode/mix/duck via external FFmpeg | `renderer-core`, `which` |
| `renderer-encoder` | Video/audio encode and mux via external FFmpeg | `renderer-core`, `which` |
| `renderer-exporter` | Output verification, sidecar files, render report | `renderer-core` |

---

## 6. Python ↔ Rust Architecture

### 6.1 Full Pipeline

```
1. Python discovers Rust executable (RustRendererProvider.discover_executable)
2. Python serializes RendererRequest to JSON (deterministic: sorted keys, compact)
3. Python spawns subprocess: renderer --render
4. Python writes JSON to subprocess stdin
5. Rust reads JSON from stdin
6. Rust parses AITL into Project struct
7. Rust resolves all asset references (images, video, audio, fonts)
8. Rust builds FrameSchedule (scene boundaries, frame indices, layer assignments)
9. Rust renders each frame in parallel (rayon):
   a. Load/cache image pixels
   b. Compute motion transform
   c. Apply motion (affine warp)
   d. Apply effects (shadow, glow, blur, color grade, chroma key)
   e. Composite tracks (z-order, alpha blend)
   f. Render subtitles (word-level highlighting)
10. Rust encodes frames via external FFmpeg subprocess
11. Rust mixes audio via external FFmpeg subprocess
12. Rust muxes video + audio into MP4
13. Rust writes progress lines to stdout (JSON per line)
14. Rust writes final result JSON to stdout
15. Rust exits with code 0 (success) or non-zero (error)
16. Python reads stdout, parses progress lines, parses final result
17. Python returns RendererResult to caller
```

### 6.2 JSON IPC Contract

The Python side (`RustRendererProvider`) already implements this contract in M1. The Rust side must conform to it exactly.

**Key rules:**
- Request JSON is written to stdin as a single line.
- Progress updates are written to stdout, one JSON object per line.
- The final result is the last JSON object on stdout.
- All JSON is serialized with sorted keys and compact separators `(",", ":")`.
- Error JSON includes `success: false`, `error.message`, `error.stage`, and optionally `error.cause`.

---

## 7. Public CLI API

### 7.1 Commands

```bash
# Render an AITL document to MP4
renderer --render
  Reads JSON from stdin
  Writes progress + result to stdout
  Exit code: 0 = success, 1 = error

# Validate an AITL document (dry run)
renderer --validate
  Reads JSON from stdin
  Writes validation result to stdout
  Exit code: 0 = valid, 1 = invalid

# Inspect an AITL document (metadata only)
renderer --inspect
  Reads JSON from stdin
  Writes project metadata to stdout
  Exit code: 0 = success

# Print version
renderer --version
  Writes JSON to stdout: {"version": "0.1.0", "rust_version": "...", "build_profile": "..."}
  Exit code: 0

# Health check
renderer --health
  Writes JSON to stdout: {"status": "ok", "ffmpeg_available": true, ...}
  Exit code: 0

# Benchmark (internal use)
renderer --benchmark
  Reads JSON from stdin
  Writes benchmark results to stdout
  Exit code: 0
```

### 7.2 CLI Arguments (clap derive)

```rust
#[derive(Parser)]
#[command(name = "renderer", about = "DocShort AI rendering engine")]
struct Args {
    /// Read AITL JSON from stdin and render to MP4
    #[arg(long)]
    render: bool,

    /// Read AITL JSON from stdin and validate (dry run)
    #[arg(long)]
    validate: bool,

    /// Read AITL JSON from stdin and inspect metadata
    #[arg(long)]
    inspect: bool,

    /// Print version information
    #[arg(long)]
    version: bool,

    /// Health check
    #[arg(long)]
    health: bool,

    /// Run benchmark
    #[arg(long)]
    benchmark: bool,
}
```

---

## 8. JSON IPC Specification

### 8.1 Input Schema (Request)

```json
{
  "input_path": "/path/to/aitl.json",
  "output_path": "/path/to/output.mp4",
  "options": {
    "fps": 24,
    "resolution": { "width": 1920, "height": 1080 },
    "video_codec": "h264",
    "audio_codec": "aac",
    "quality": "high",
    "threads": 0
  }
}
```

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `input_path` | string | yes | — | Path to AITL JSON file |
| `output_path` | string | yes | — | Path for output MP4 |
| `options` | object | no | `{}` | Rendering options |
| `options.fps` | u32 | no | `24` | Frames per second |
| `options.resolution.width` | u32 | no | `1920` | Output width in pixels |
| `options.resolution.height` | u32 | no | `1080` | Output height in pixels |
| `options.video_codec` | string | no | `"h264"` | Video codec (`h264`, `h265`) |
| `options.audio_codec` | string | no | `"aac"` | Audio codec (`aac`, `mp3`) |
| `options.quality` | string | no | `"high"` | Quality preset (`low`, `medium`, `high`) |
| `options.threads` | u32 | no | `0` | Thread count (0 = auto) |

### 8.2 Output Schema (Result)

**Success:**
```json
{
  "success": true,
  "output_path": "/path/to/output.mp4",
  "duration_seconds": 12.5,
  "total_frames": 300,
  "metadata": {
    "render_time_ms": 8500,
    "frames_per_second": 35.3,
    "resolution": "1920x1080",
    "video_codec": "h264",
    "audio_codec": "aac"
  }
}
```

**Error:**
```json
{
  "success": false,
  "error": {
    "message": "Asset not found: image_001.png",
    "stage": "asset_load",
    "cause": "No such file or directory (os error 2)"
  }
}
```

### 8.3 Progress Messages

One JSON object per line on stdout, emitted during rendering:

```json
{"stage": "parse",    "current": 0,  "total": 0}
{"stage": "assets",   "current": 5,  "total": 20}
{"stage": "assets",   "current": 20, "total": 20}
{"stage": "schedule", "current": 0,  "total": 0}
{"stage": "render",   "current": 0,  "total": 300}
{"stage": "render",   "current": 150,"total": 300}
{"stage": "render",   "current": 300,"total": 300}
{"stage": "encode",   "current": 0,  "total": 300}
{"stage": "encode",   "current": 300,"total": 300}
{"stage": "mux",      "current": 0,  "total": 0}
```

| Stage | Meaning |
|---|---|
| `parse` | AITL JSON parsing |
| `assets` | Asset resolution and loading |
| `schedule` | Frame schedule construction |
| `render` | Frame rendering (compositing) |
| `encode` | Video/audio encoding via FFmpeg |
| `mux` | Final muxing into MP4 |

### 8.4 Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | General error (parse, asset, encode, IO) |
| `2` | Invalid input (validation failure) |
| `3` | FFmpeg not found |
| `4` | Resource limit exceeded |

### 8.5 Deterministic Serialization Rules

- JSON keys are always sorted alphabetically.
- No trailing whitespace.
- Compact separators: `(",", ":")`.
- Numbers are serialized without unnecessary decimal points (e.g. `300` not `300.0`).
- Null fields are omitted from output.
- Strings use no escaping beyond JSON standard.

---

## 9. Renderer Pipeline

### 9.1 Stage Overview

```
AITL JSON (stdin)
    │
    ▼
┌─────────────┐
│ 1. Parse    │  Deserialize JSON → Project struct
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 2. Validate │  Validate project structure, asset refs, time ranges
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 3. Resolve  │  Load images, probe video/audio, load fonts → AssetCache
│    Assets   │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 4. Build    │  Compute frame schedule from timeline + FPS
│   Schedule  │  (scene boundaries, frame indices, active segments)
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────────┐
│ 5. Render Frames (rayon parallel iterator)  │
│                                             │
│  for each frame_entry in schedule:          │
│    a. Load/cache image pixels               │
│    b. Compute motion transform              │
│    c. Apply motion (affine warp)            │
│    d. Apply effects pipeline                │
│    e. Composite tracks (z-order, alpha)     │
│    f. Render subtitles (word highlighting)  │
│    → RgbaImage (1920×1080)                  │
│                                             │
└──────┬──────────────────────────────────────┘
       │
       ▼
┌─────────────┐
│ 6. Encode   │  RGBA frames → H.264 packets (FFmpeg subprocess)
│   Video     │  PCM audio → AAC packets (FFmpeg subprocess)
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 7. Mux      │  Video + Audio packets → MP4 container (FFmpeg subprocess)
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ 8. Verify   │  Check output file (duration, resolution, frame count)
│   Output    │  Write sidecar files (AITL copy, render log)
└──────┬──────┘
       │
       ▼
  Result JSON (stdout)
  Exit code 0
```

### 9.2 Stage Details

**Stage 1 — Parse:**
- Read AITL JSON file from `input_path`.
- Deserialize into `Project` struct using `serde_json`.
- Validate schema version (`aitl_schema` field).

**Stage 2 — Validate:**
- Verify all `asset_ref` values in segments reference declared assets.
- Verify time ranges are contiguous within scenes.
- Verify FPS and resolution are positive.
- Fail fast with `RenderError::Validation` on any issue.

**Stage 3 — Resolve Assets:**
- For each asset in `project.assets`:
  - Resolve `url` to filesystem path.
  - Decode images into `RgbaImage` buffers (via `renderer-image`).
  - Probe video/audio files for metadata (via FFmpeg `-i` flag).
  - Load fonts from declared paths (via `ab_glyph`).
- Store all resolved data in `AssetCache`.
- Report progress: `{"stage":"assets", "current":N, "total":M}`.

**Stage 4 — Build Schedule:**
- Convert scene time ranges to frame indices using FPS.
- For each frame, determine which segments are active on which tracks.
- Build `FrameSchedule`: ordered list of `FrameEntry` structs.
- Each `FrameEntry` contains: frame_index, scene_id, active segments per track, layer assignments.

**Stage 5 — Render Frames:**
- Use `rayon::par_iter()` over the frame schedule.
- For each frame:
  1. **Image cache lookup:** Retrieve decoded `RgbaImage` for each active segment's asset.
  2. **Motion compute:** Call `renderer_motion::compute_frame_transform()` with camera motion config, frame index, and total frames.
  3. **Motion apply:** Call `renderer_motion::apply_motion()` to affine-warp the source image.
  4. **Effects apply:** Call `renderer_effects::apply_effects()` with the warped pixels and segment effects list.
  5. **Track compositing:** Layer all track buffers in z-order using alpha blending (renderer-camera logic, inlined in encoder crate or separate).
  6. **Subtitle rendering:** Call `renderer_subtitle::render_caption()` to overlay word-highlighted captions.
- Produce `Vec<u8>` RGBA pixel buffer (1920×1080×4 bytes).
- Report progress periodically (not every frame — batched to avoid IPC overhead).

**Stage 6 — Encode:**
- Pipe RGBA frames to FFmpeg stdin for H.264 encoding.
- Pipe mixed PCM audio to FFmpeg stdin for AAC encoding.
- Use `-f rawvideo -pix_fmt rgba` for video input.
- Use `-f f32le -ar 44100 -ac 2` for audio input.

**Stage 7 — Mux:**
- Combine encoded video and audio streams into MP4 container.
- Use FFmpeg `-c copy` for stream copy when possible.
- Write output to `output_path`.

**Stage 8 — Verify:**
- Probe output file with FFmpeg to verify duration, resolution, frame count.
- Write AITL copy as sidecar file.
- Write render log (timing, stage durations, memory peak).

---

## 10. Internal Modules

### 10.1 `renderer-core/src/error.rs`

```rust
use thiserror::Error;

#[derive(Error, Debug)]
pub enum RenderError {
    #[error("Validation error: {message}")]
    Validation {
        message: String,
        stage: String,
        path: Option<String>,
    },

    #[error("Asset error: {message}")]
    Asset {
        message: String,
        stage: String,
        path: Option<String>,
    },

    #[error("Timeline error: {message}")]
    Timeline {
        message: String,
        stage: String,
    },

    #[error("Decode error: {message}")]
    Decode {
        message: String,
        stage: String,
        path: Option<String>,
    },

    #[error("Encode error: {message}")]
    Encode {
        message: String,
        stage: String,
    },

    #[error("IO error: {message}")]
    Io {
        message: String,
        stage: String,
        path: Option<String>,
        #[source]
        source: Option<std::io::Error>,
    },

    #[error("IPC error: {message}")]
    Ipc {
        message: String,
        stage: String,
    },

    #[error("FFmpeg error: {message}")]
    Ffmpeg {
        message: String,
        stage: String,
        exit_code: Option<i32>,
    },

    #[error("Internal error: {message}")]
    Internal {
        message: String,
        stage: String,
    },
}
```

### 10.2 `renderer-core/src/project.rs`

Mirrors the existing `ali.rs` types but with full AITL schema coverage:

```rust
pub struct Project {
    pub aitl_schema: String,
    pub timeline: Timeline,
    pub assets: Vec<Asset>,
    pub render: RenderConfig,
}

pub struct Timeline {
    pub scenes: Vec<Scene>,
}

pub struct Scene {
    pub id: String,
    pub time_range: TimeRange,
    pub tracks: Vec<Track>,
}

pub struct Track {
    pub id: String,
    pub track_type: TrackType,  // video | audio | caption | effects
    pub z_order: u32,
    pub segments: Vec<Segment>,
}

pub struct Segment {
    pub time_range: TimeRange,
    pub clip: Option<Clip>,
    pub caption: Option<Caption>,
    pub effects: Vec<Effect>,
}

pub struct Clip {
    pub asset_ref: String,
    pub camera_motion: Option<CameraMotion>,
}

pub struct CameraMotion {
    pub motion_type: String,  // ken-burns, pan, zoom, static
    pub easing: Option<String>,
    pub keyframes: Option<Vec<CameraKeyframe>>,
}

pub struct CameraKeyframe {
    pub time: RationalTime,
    pub position: [f64; 2],
    pub zoom: f64,
    pub rotation: f64,
}

pub struct Caption {
    pub text: String,
    pub words: Option<Vec<WordTiming>>,
    pub style: Option<CaptionStyle>,
}

pub struct WordTiming {
    pub word: String,
    pub start_time: RationalTime,
    pub end_time: RationalTime,
}

pub struct CaptionStyle {
    pub font_path: Option<String>,
    pub font_size: u32,
    pub color: String,
    pub highlight_color: String,
    pub stroke_color: Option<String>,
    pub stroke_width: Option<u32>,
    pub position: String,  // bottom | top
    pub margin_bottom: u32,
    pub margin_sides: u32,
}

pub struct TimeRange {
    pub start_time: RationalTime,
    pub duration: RationalTime,
}

pub struct RationalTime {
    pub value: f64,
    pub rate: f64,
}

pub struct Asset {
    pub id: String,
    pub url: String,
    pub asset_type: Option<String>,
}

pub struct RenderConfig {
    pub fps: u32,
    pub resolution: Resolution,
    pub video_codec: String,
    pub audio_codec: String,
    pub quality: String,
}

pub struct Resolution {
    pub width: u32,
    pub height: u32,
}
```

### 10.3 `renderer-core/src/config.rs`

Runtime configuration derived from CLI args + request options:

```rust
pub struct RuntimeConfig {
    pub input_path: PathBuf,
    pub output_path: PathBuf,
    pub fps: u32,
    pub resolution: Resolution,
    pub video_codec: String,
    pub audio_codec: String,
    pub quality: String,
    pub threads: usize,
}
```

### 10.4 `renderer-core/src/progress.rs`

```rust
pub enum Stage {
    Parse,
    Assets,
    Schedule,
    Render,
    Encode,
    Mux,
    Verify,
}

pub struct ProgressReport {
    pub stage: Stage,
    pub current: u64,
    pub total: u64,
}

impl ProgressReport {
    pub fn to_json(&self) -> String {
        // Deterministic JSON: sorted keys, compact
    }
}
```

### 10.5 `renderer-core/src/ipc.rs`

```rust
/// Read the full request JSON from stdin.
pub fn read_request() -> Result<Request, RenderError> {
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input)
        .map_err(|e| RenderError::Ipc { ... })?;
    let request: Request = serde_json::from_str(&input)
        .map_err(|e| RenderError::Ipc { ... })?;
    Ok(request)
}

/// Write a progress line to stdout.
pub fn write_progress(progress: &ProgressReport) -> Result<(), RenderError> {
    let json = progress.to_json();
    println!("{}", json);
    Ok(())
}

/// Write the final result to stdout.
pub fn write_result(result: &Result<SuccessResult, RenderError>) -> Result<(), RenderError> {
    // Deterministic JSON output
}

/// Exit with the appropriate code.
pub fn exit_with_code(result: &Result<SuccessResult, RenderError>) -> ! {
    match result {
        Ok(_) => std::process::exit(0),
        Err(RenderError::Validation { .. }) => std::process::exit(2),
        Err(RenderError::Ffmpeg { .. }) => std::process::exit(3),
        Err(_) => std::process::exit(1),
    }
}
```

### 10.6 `renderer-core/src/deterministic.rs`

```rust
/// Serialize any Serialize type to deterministic JSON.
/// - Keys sorted alphabetically
/// - Compact separators (",", ":")
/// - No trailing whitespace
pub fn to_deterministic_json<T: serde::Serialize>(value: &T) -> Result<String, RenderError> {
    // Use indexmap::IndexMap for key ordering if needed
    // Or sort keys via serde_json::Value manipulation
}
```

---

## 11. Frame Scheduler

### 11.1 FPS & Frame Timing

```
FPS = render_config.fps  (default: 24)
Frame duration = 1.0 / FPS seconds
Scene start frame = floor(scene.time_range.start_time.value * FPS / scene.time_range.start_time.rate)
Scene end frame = floor((scene.time_range.start_time.value + scene.time_range.duration.value) * FPS / scene.time_range.start_time.rate)
Scene frame count = end_frame - start_frame
```

### 11.2 Frame Entry

```rust
pub struct FrameEntry {
    pub frame_index: u64,          // global frame index
    pub scene_index: usize,        // which scene
    pub local_frame: u64,          // frame within scene (0-based)
    pub scene_start_frame: u64,    // first frame of this scene
    pub scene_end_frame: u64,      // last frame of this scene (exclusive)
    pub active_video: Vec<ActiveSegment>,  // video segments active at this frame
    pub active_audio: Vec<ActiveSegment>,  // audio segments active at this frame
    pub active_caption: Vec<ActiveSegment>, // caption segments active at this frame
}

pub struct ActiveSegment {
    pub segment_index: usize,
    pub track_id: String,
    pub z_order: u32,
    pub asset_ref: Option<String>,
    pub local_offset: u64,         // frame offset within segment
    pub segment_duration_frames: u64,
    pub camera_motion: Option<CameraMotion>,
    pub effects: Vec<Effect>,
    pub caption: Option<Caption>,
}
```

### 11.3 Scene Boundaries

- Each scene has a `time_range` with `start_time` and `duration`.
- Frame indices are computed relative to the project start (time 0).
- Transitions between scenes are hard cuts (no cross-fade in this milestone).

### 11.4 Transition Timing

- Transitions are not implemented in M2. Each scene is a hard cut.
- Future milestone: cross-fade, wipe, dissolve between scenes.

### 11.5 Layer Ordering

- Video tracks have `z_order` (higher = on top).
- Tracks are sorted by `z_order` before compositing.
- Equal `z_order` values are sorted by `track_id` for determinism.

---

## 12. Asset System

### 12.1 Images

- Supported formats: PNG, JPEG, WebP, BMP, TIFF (via `image` crate).
- Decoded into `image::RgbaImage` (8-bit per channel, 4 channels).
- Cached by `asset_id` in `AssetCache`.
- Resized to output resolution on first access if needed.

### 12.2 Videos

- Probed via FFmpeg `-v error -select_streams v:0 -show_entries stream=width,height,duration,r_frame_rate -of json`.
- Individual frames extracted via FFmpeg `-f image2pipe -vcodec png`.
- Decoded frames cached by `(asset_id, frame_index)`.
- Frame extraction is lazy (on demand during render).

### 12.3 Audio

- Probed via FFmpeg `-v error -select_streams a:0 -show_entries stream=sample_rate,channels,duration -of json`.
- Decoded to PCM via FFmpeg `-f f32le -acodec pcm_f32le`.
- Mixed via `renderer-audio::AudioMixer`.
- Ducking applied per AITL duck_group configuration.

### 12.4 Subtitles / Captions

- Captions are defined inline in AITL segments (not external subtitle files).
- Word-level timing extracted from TTS output (provided in AITL).
- Font loaded from `CaptionStyle.font_path` or system default.
- Rendered via `ab_glyph` onto frame buffer.

### 12.5 Fonts

- Loaded via `ab_glyph::FontRef::try_from_slice()`.
- Cached by path in `once_cell::sync::Lazy<HashMap<String, FontRef>>`.
- Default font: bundled Noto Sans (or fallback to system font).
- Font size in pixels, converted from point size using DPI.

### 12.6 Asset Cache

```rust
pub struct AssetCache {
    images: HashMap<String, RgbaImage>,
    image_metadata: HashMap<String, ImageInfo>,
    video_metadata: HashMap<String, VideoInfo>,
    audio_metadata: HashMap<String, AudioInfo>,
    fonts: HashMap<String, FontRef>,
}

pub struct ImageInfo {
    pub width: u32,
    pub height: u32,
    pub format: String,
}

pub struct VideoInfo {
    pub width: u32,
    pub height: u32,
    pub duration_secs: f64,
    pub fps: f64,
    pub codec: String,
}

pub struct AudioInfo {
    pub sample_rate: u32,
    pub channels: u32,
    pub duration_secs: f64,
    pub codec: String,
}
```

### 12.7 Validation

- File existence check before decode.
- Extension-based format detection.
- Non-empty file check.
- Image dimensions sanity check (width/height > 0, < 10000).
- Corrupt file handling: return `RenderError::Asset` with descriptive message.

---

## 13. Motion Engine

### 13.1 Architecture

The motion engine computes per-frame affine transforms for image clips. It supports:

- **Ken Burns:** Slow pan + zoom on static images.
- **Pan:** Horizontal/vertical translation.
- **Zoom:** Scale factor interpolation.
- **Rotation:** Angle interpolation.
- **Static:** No motion (identity transform).
- **Keyframe-based:** Custom keyframes with interpolation between them.

### 13.2 Transform Model

```rust
pub struct FrameTransform {
    pub scale_x: f64,
    pub scale_y: f64,
    pub translate_x: f64,
    pub translate_y: f64,
    pub rotation: f64,  // radians
}

pub struct AffineMatrix {
    pub a: f64, pub b: f64, pub c: f64,
    pub d: f64, pub e: f64, pub f: f64,
}
```

### 13.3 Easing Functions

- `linear`, `ease_in`, `ease_out`, `ease_in_out`, `cubic_in_out`
- Applied to the interpolation parameter `t ∈ [0.0, 1.0]`.

### 13.4 Application

- Source image is cropped/warped using the affine transform.
- Output is an `RgbaImage` of the target resolution.
- Bilinear interpolation for quality.

---

## 14. Effects Engine

### 14.1 Architecture

The effects engine applies a chain of visual effects to pixel buffers. Each effect is a pure function `(RgbaImage, EffectParams) -> RgbaImage`.

### 14.2 Effects

| Effect | Parameters | Description |
|---|---|---|
| `drop_shadow` | offset_x, offset_y, blur_radius, color, opacity | Drop shadow behind layer |
| `glow` | radius, threshold, intensity | Bloom/glow effect |
| `blur` | radius, blur_type (gaussian, box) | Blur filter |
| `color_grade` | lift, gamma, gain, contrast, saturation, temperature | Color correction |
| `chroma_key` | key_color, spill_suppression, similarity, blend | Green/blue screen removal |

### 14.3 Pipeline

```rust
pub fn apply_effects(image: &RgbaImage, effects: &[Effect], size: (u32, u32)) -> RgbaImage {
    let mut result = image.clone();
    for effect in effects {
        result = match effect.effect_type.as_str() {
            "drop_shadow" => apply_shadow(&result, &effect.params, size),
            "glow" => apply_glow(&result, &effect.params, size),
            "blur" => apply_blur(&result, &effect.params, size),
            "color_grade" => apply_color_grade(&result, &effect.params),
            "chroma_key" => apply_chroma_key(&result, &effect.params, size),
            _ => result,  // unknown effects are no-ops
        };
    }
    result
}
```

---

## 15. Subtitle Engine

### 15.1 Architecture

The subtitle engine renders animated captions with word-level highlighting onto frame buffers.

### 15.2 Pipeline

1. **Word positioning:** Compute x/y coordinates for each word based on font metrics, alignment, and max width.
2. **Line breaking:** Split words into lines at whitespace boundaries.
3. **Background pill:** Optional semi-transparent background rectangle behind text.
4. **Text rendering:** Rasterize glyphs via `ab_glyph`, composite onto frame buffer.
5. **Word highlighting:** Render currently spoken word in accent color; other words in default color.

### 15.3 Font Handling

- Font loaded via `ab_glyph::FontRef::try_from_slice()`.
- Font metrics: ascent, descent, line gap, glyph advance.
- DPI-aware sizing: `font_size_px = font_size_pt * dpi / 72.0`.

---

## 16. Audio Mixer

### 16.1 Architecture

Audio mixing is performed via external FFmpeg subprocess. This milestone does NOT use C++ FFI.

### 16.2 Pipeline

1. **Decode:** FFmpeg decodes audio assets to PCM (`-f f32le`).
2. **Mix:** FFmpeg amix filter combines multiple audio tracks.
3. **Duck:** FFmpeg sidechaincompress filter reduces music volume during narration.
4. **Fade:** FFmpeg afade filter applies fade-in/fade-out.
5. **Output:** Mixed PCM buffer for encoding.

### 16.3 FFmpeg Commands

```bash
# Decode audio asset to PCM
ffmpeg -i <input> -f f32le -acodec pcm_f32le -ar 44100 -ac 2 pipe:1

# Mix multiple audio tracks
ffmpeg -i <track1> -i <track2> -filter_complex "amix=inputs=2:duration=first" -f f32le pipe:1

# Apply ducking
ffmpeg -i <music> -i <narration> -filter_complex "[0:a][1:a]sidechaincompress=threshold=0.01:ratio=4" -f f32le pipe:1
```

### 16.4 FFmpeg Discovery

- Use `which` crate to locate FFmpeg executable.
- Discovery order: explicit config → search paths → system PATH.
- Cache result in `once_cell::sync::Lazy`.
- Health check: `ffmpeg -version` returns 0.

---

## 17. Encoder

### 17.1 Architecture

Video and audio encoding is performed via external FFmpeg subprocess.

### 17.2 Video Encoding

```bash
# RGBA frames → H.264 MP4
ffmpeg -f rawvideo -vcodec rawvideo -pix_fmt rgba -s 1920x1080 -r 24 \
  -i pipe:0 \
  -c:v libx264 -preset medium -crf 23 \
  -pix_fmt yuv420p \
  output.mp4
```

### 17.3 Audio Encoding

```bash
# PCM → AAC
ffmpeg -f f32le -ar 44100 -ac 2 \
  -i pipe:0 \
  -c:a aac -b:a 192k \
  output.aac
```

### 17.4 Muxing

```bash
# Combine video + audio into MP4
ffmpeg -i video.mp4 -i audio.aac \
  -c copy \
  -shortest \
  output.mp4
```

### 17.5 Interleaved Encoding

To avoid massive memory buffering, the encoder employs interleaved packet flow:
- Process frame → encode to H.264 → write to muxer → process next frame.
- Audio samples are encoded in sync with video frames.
- This prevents OOM on long renders.

---

## 18. Error Hierarchy

```
RenderError
├── Validation     { message, stage, path }
├── Asset          { message, stage, path }
├── Timeline       { message, stage }
├── Decode         { message, stage, path }
├── Encode         { message, stage }
├── Io             { message, stage, path, source }
├── Ipc            { message, stage }
├── Ffmpeg         { message, stage, exit_code }
└── Internal       { message, stage }
```

### 18.1 Mapping to Python

| Rust Error | Python Exception | Stage |
|---|---|---|
| `RenderError::Validation` | `RendererProviderError(stage="validation")` | IPC response |
| `RenderError::Asset` | `RendererProviderError(stage="asset_load")` | IPC response |
| `RenderError::Timeline` | `RendererProviderError(stage="timeline")` | IPC response |
| `RenderError::Decode` | `RendererProviderError(stage="decode")` | IPC response |
| `RenderError::Encode` | `RendererProviderError(stage="encode")` | IPC response |
| `RenderError::Io` | `RendererProviderError(stage="io")` | IPC response |
| `RenderError::Ipc` | `RendererProviderError(stage="ipc")` | IPC response |
| `RenderError::Ffmpeg` | `RendererProviderError(stage="ffmpeg")` | IPC response |
| `RenderError::Internal` | `RendererProviderError(stage="internal")` | IPC response |

---

## 19. Performance Targets

| Metric | Target | Measurement |
|---|---|---|
| Cold renderer startup | < 250 ms | Time from subprocess spawn to first progress output |
| Python ↔ Rust IPC overhead | < 10 ms | Time to write request JSON + read first progress line |
| JSON serialization/deserialization | < 5 ms | Time to parse request + serialize result |
| Baseline 1080p single-frame render | < 50 ms | Time to render one frame (no effects, single image) |
| Maximum timeline segments | ≥ 1,000 | Render completes without instability |
| Memory bounded | No leaks | Valgrind/sanitizer clean during long renders |
| Frame render throughput | ≥ 20 fps | Frames rendered per second (1080p, single image, no effects) |
| Full 30-second render | < 30 s | 30s @ 24fps = 720 frames, 1080p, moderate complexity |

---

## 20. Threading Model

### 20.1 Rayon

- Frame rendering uses `rayon::par_iter()` over the frame schedule.
- Default thread count: `num_cpus::get()`.
- Configurable via `options.threads` in request JSON (0 = auto).
- Rayon manages the work-stealing thread pool.

### 20.2 Deterministic Execution

- Despite parallel execution, output must be deterministic.
- Frame rendering order does not affect output (each frame is independent).
- Frame schedule order is deterministic (sorted by frame_index).
- Progress reporting uses atomic counters (no locks on hot path).

### 20.3 Worker Pools

- Image decoding: sequential (file I/O bound, limited by disk).
- Frame rendering: parallel (CPU bound, rayon).
- FFmpeg encoding: sequential (subprocess bound).
- FFmpeg muxing: sequential (file I/O bound).

---

## 21. Memory Management

### 21.1 Streaming

- Frames are rendered and encoded in sequence (not all buffered in memory).
- Encoded frames are written to FFmpeg stdin immediately after rendering.
- Audio samples are mixed and encoded in sync with video.

### 21.2 Buffer Reuse

- Frame buffers are allocated once and reused across frames via `Vec::clear()` + `resize()`.
- Image cache stores decoded images for the duration of the render.
- Total memory target: < 2 GB for 1000-frame 1080p render.

### 21.3 Borrowing

- Rust's ownership model prevents data races in parallel frame rendering.
- `AssetCache` is `&self` (immutable reference) during render phase.
- No `unsafe` code in the render pipeline.

---

## 22. Logging

### 22.1 tracing

- Use `tracing` crate for structured logging.
- Use `tracing-subscriber` for output formatting.
- Log levels: `ERROR` (failures), `WARN` (recoverable issues), `INFO` (milestones), `DEBUG` (detailed progress), `TRACE` (verbose).

### 22.2 Structured Fields

```rust
tracing::info!(
    stage = "render",
    frame = frame_index,
    scene = scene_id,
    "Rendering frame"
);
```

### 22.3 Verbosity

- Default: `INFO` level.
- `--verbose` flag: `DEBUG` level.
- `--trace` flag: `TRACE` level.
- Logs go to stderr (not stdout, which is reserved for JSON IPC).

---

## 23. Security

### 23.1 Input Validation

- All input JSON is deserialized with `serde` (type-safe).
- File paths are validated before access.
- No shell expansion of paths.
- No command injection via asset URLs.

### 23.2 Path Traversal Protection

- Resolve all paths to canonical form before access.
- Reject paths containing `..` components.
- Reject paths outside the project directory (configurable sandbox).

### 23.3 Resource Limits

- Maximum image dimensions: 10000 × 10000 pixels.
- Maximum frame buffer size: 400 MB (10000 × 10000 × 4 bytes).
- Maximum concurrent FFmpeg processes: 2 (video + audio).
- Maximum render duration: configurable (default: 3600 seconds).
- Memory usage monitored and logged.

---

## 24. Testing Strategy

### 24.1 Unit Tests

- Every public function has at least one unit test.
- Error paths tested with `#[should_panic]` or `Result` assertions.
- Edge cases: empty input, zero frames, missing assets, corrupt files.
- Target: ≥ 200 unit tests across all crates.

### 24.2 Integration Tests

- Full pipeline tests: AITL JSON → MP4 output.
- Golden file tests: compare rendered frame metadata against expected values.
- Cross-crate tests: verify module interactions.
- Target: ≥ 30 integration tests.

### 24.3 Golden Files

- Use `insta` crate for snapshot testing.
- Capture: frame metadata, render result JSON, progress output, error messages.
- Detect unintended changes via `cargo insta review`.

### 24.4 Stress Tests

- 1000+ segments: verify no instability.
- Large images (4K): verify memory bounds.
- Long renders (1000 frames): verify no leaks.

### 24.5 Performance Tests

- Use `criterion` crate for benchmarking.
- Benchmarks: cold startup, single-frame render, full 30s render.
- Regression detection via `cargo bench`.

### 24.6 Regression Tests

- Every fixed bug gets a test case.
- Architecture compliance tests (no forbidden imports, no unsafe in render pipeline).
- Determinism tests (same input → same output, 10x runs).

---

## 25. Quality Gates

### 25.1 cargo fmt

```bash
cargo fmt --check --all
```

All code must be formatted with `rustfmt`.

### 25.2 cargo clippy

```bash
cargo clippy --all-targets -- -D warnings
```

Zero warnings. All clippy lints must pass.

### 25.3 cargo test

```bash
cargo test --all --release
```

All tests must pass.

### 25.4 cargo bench

```bash
cargo bench --all
```

Benchmarks must complete within performance targets.

### 25.5 Architecture Audit

- No `unsafe` in render pipeline crates (only in FFI bridge for C++ audio, deferred to M3).
- No `unwrap()` in production code paths (only in tests and `main` error handling).
- No `println!` (only `tracing` for logging).
- No `todo!()`, `unimplemented!()`, or `FIXME` in source.
- No mutable global state.
- No randomness (no `rand` crate in render pipeline).

---

## 26. Milestones

### M2.1 — Core Infrastructure

**Scope:** `renderer-core` crate.

- Error hierarchy (`RenderError` with 9 variants)
- Project model (all AITL types with serde Deserialize)
- Config model (RuntimeConfig)
- Progress reporting (Stage enum, ProgressReport)
- IPC layer (read_request, write_progress, write_result, exit codes)
- Deterministic JSON serialization
- Unit tests for all core types

**Deliverables:** `renderer-core` crate with ≥ 40 tests.

### M2.2 — Timeline & Frame Scheduler

**Scope:** `renderer-timeline` crate.

- FrameSchedule builder from Project + RenderConfig
- FrameEntry struct with active segments
- Scene boundary detection
- Frame timing arithmetic (RationalTime → frame index)
- Deterministic frame ordering
- Unit tests for schedule construction

**Deliverables:** `renderer-timeline` crate with ≥ 25 tests.

### M2.3 — Asset System

**Scope:** `renderer-image` crate.

- Image decode (PNG, JPEG, WebP, BMP, TIFF) via `image` crate
- Image cache (asset_id → RgbaImage)
- Image resize/crop to target resolution
- Image validation (dimensions, format)
- Unit tests for decode, cache, resize

**Deliverables:** `renderer-image` crate with ≥ 30 tests.

### M2.4 — Frame Scheduler Integration

**Scope:** Integration of timeline + image + core.

- Full pipeline: AITL parse → schedule → image load → frame buffer
- Progress reporting through pipeline
- Error propagation across crates
- Integration tests

**Deliverables:** Integration tests ≥ 15 tests.

### M2.5 — IPC & CLI

**Scope:** `renderer-cli` crate.

- Clap CLI with all 6 commands
- stdin/stdout JSON IPC
- Main render loop (parse → validate → assets → schedule → render → encode → mux → verify)
- Exit codes
- Health check (FFmpeg detection via `which`)
- Version output
- Unit + integration tests

**Deliverables:** `renderer-cli` crate with ≥ 20 tests.

### M2.6 — Production Hardening

**Scope:** All crates.

- Architecture compliance tests (no forbidden patterns)
- Determinism verification (10x identical output)
- Performance benchmarks (criterion)
- Golden file tests (insta)
- Stress tests (1000 segments, 1000 frames)
- Memory leak verification
- Documentation (README, rustdoc)
- CI integration (cargo fmt, clippy, test, bench)

**Deliverables:** ≥ 70 hardening tests, benchmark suite, CI passing.

---

## 27. Acceptance Criteria

### Functional

1. **AC-1:** Renderer parses valid AITL JSON from stdin without errors.
2. **AC-2:** Renderer validates AITL structure and reports clear error on invalid input.
3. **AC-3:** Renderer resolves all image assets and decodes them into RGBA buffers.
4. **AC-4:** Renderer builds a correct frame schedule from AITL timeline and FPS.
5. **AC-5:** Renderer renders each frame with correct motion transforms (Ken Burns, pan, zoom).
6. **AC-6:** Renderer applies effects pipeline (shadow, glow, blur, color grade, chroma key).
7. **AC-7:** Renderer composites video tracks in z-order with alpha blending.
8. **AC-8:** Renderer renders captions with word-level highlighting.
9. **AC-9:** Renderer encodes frames to H.264 via external FFmpeg.
10. **AC-10:** Renderer produces valid MP4 output playable by standard media players.
11. **AC-11:** Renderer reports structured progress via stdout JSON lines.
12. **AC-12:** Renderer returns structured result JSON on stdout.
13. **AC-13:** Renderer exits with correct exit codes (0=success, 1=error, 2=invalid, 3=no ffmpeg).
14. **AC-14:** Renderer supports `--version`, `--health`, `--validate`, `--inspect`, `--benchmark` commands.
15. **AC-15:** Renderer discovers FFmpeg via `which` crate with configurable search paths.

### Non-Functional

16. **AC-16:** Cold startup time < 250 ms (measured by criterion benchmark).
17. **AC-17:** Single-frame 1080p render < 50 ms (measured by criterion benchmark).
18. **AC-18:** IPC overhead < 10 ms (measured by integration test).
19. **AC-19:** JSON serialization/deserialization < 5 ms (measured by criterion benchmark).
20. **AC-20:** Renderer handles ≥ 1,000 timeline segments without instability.
21. **AC-21:** No memory leaks during 1000-frame render (valgrind clean).
22. **AC-22:** Same input produces identical output across 10 runs (determinism verified).

### Quality

23. **AC-23:** `cargo fmt --check` passes with zero changes.
24. **AC-24:** `cargo clippy -- -D warnings` passes with zero warnings.
25. **AC-25:** `cargo test --all` passes (≥ 200 unit tests, ≥ 30 integration tests).
26. **AC-26:** `cargo bench` completes within performance targets.
27. **AC-27:** No `unsafe` in render pipeline crates (only in FFI bridge, deferred to M3).
28. **AC-28:** No `unwrap()` in production code paths.
29. **AC-29:** No `println!`, `todo!()`, `unimplemented!()`, or `FIXME` in source.
30. **AC-30:** No mutable global state.
31. **AC-31:** All public APIs documented with rustdoc.
32. **AC-32:** README.md with build instructions, usage examples, architecture overview.

---

## 28. Deliverables

### Source Files

| Crate | Files |
|---|---|
| `renderer-core` | `lib.rs`, `error.rs`, `config.rs`, `project.rs`, `progress.rs`, `ipc.rs`, `deterministic.rs` |
| `renderer-timeline` | `lib.rs`, `builder.rs`, `schedule.rs`, `timing.rs` |
| `renderer-image` | `lib.rs`, `decoder.rs`, `cache.rs`, `resize.rs` |
| `renderer-motion` | `lib.rs`, `transform.rs`, `compute.rs`, `apply.rs`, `easing.rs` |
| `renderer-effects` | `lib.rs`, `types.rs`, `shadow.rs`, `glow.rs`, `blur.rs`, `color_grade.rs`, `chroma_key.rs`, `pipeline.rs` |
| `renderer-subtitle` | `lib.rs`, `font.rs`, `layout.rs`, `render.rs` |
| `renderer-audio` | `lib.rs`, `mixer.rs`, `ffmpeg.rs` |
| `renderer-encoder` | `lib.rs`, `video.rs`, `audio_enc.rs`, `muxer.rs`, `ffmpeg.rs` |
| `renderer-exporter` | `lib.rs`, `verify.rs`, `report.rs`, `sidecar.rs` |
| `renderer-cli` | `main.rs` |

### Test Files

| Location | Count |
|---|---|
| Unit tests (per crate, in `src/`) | ≥ 200 |
| Integration tests (`tests/integration/`) | ≥ 30 |
| Golden files (`tests/fixtures/`) | ≥ 10 |
| Benchmarks (`benches/`) | ≥ 5 |

### Configuration Files

| File | Description |
|---|---|
| `renderer/Cargo.toml` | Workspace root |
| `renderer/crates/*/Cargo.toml` | Per-crate dependencies |
| `renderer/rustfmt.toml` | Formatting config |
| `renderer/clippy.toml` | Clippy config |

### Documentation Files

| File | Description |
|---|---|
| `renderer/README.md` | Build instructions, usage, architecture |
| `renderer/crates/*/README.md` | Per-crate documentation |
| Rustdoc | All public items documented |

---

## 29. Definition of Done

- [ ] All 32 acceptance criteria met
- [ ] All 200+ unit tests pass
- [ ] All 30+ integration tests pass
- [ ] `cargo fmt --check` passes
- [ ] `cargo clippy -- -D warnings` passes
- [ ] `cargo bench` within performance targets
- [ ] Golden file tests pass (`cargo insta review`)
- [ ] No `unsafe` in render pipeline crates
- [ ] No `unwrap()` in production paths
- [ ] No `println!`, `todo!()`, `unimplemented!()`, `FIXME`
- [ ] All public APIs documented with rustdoc
- [ ] README.md complete
- [ ] CI pipeline green (fmt, clippy, test, bench)
- [ ] Determinism verified (10x identical output)
- [ ] Memory leak check clean

---

## 30. Self Review Checklist

Before requesting review, the implementer must verify:

- [ ] All functional requirements implemented
- [ ] All non-functional requirements addressed
- [ ] No TODOs, placeholders, or dead code left in source files
- [ ] No `unwrap()` in production code paths
- [ ] No `println!` (only `tracing`)
- [ ] All error paths handled with `RenderError`
- [ ] Progress reporting works correctly
- [ ] IPC protocol matches Python `RustRendererProvider` expectations
- [ ] Exit codes match specification
- [ ] All public APIs documented
- [ ] Tests cover happy path, error paths, and edge cases
- [ ] Golden files updated
- [ ] Benchmarks within targets
- [ ] Documentation updated

---

## 31. Session Log Update Requirements

Before committing, add an entry to `docs/history/SESSION_LOG.md`:

```
### YYYY-MM-DD: TASK-023 M2 — Rust Renderer Core

- **Files created**: (list all Rust source and test files)
- **Files modified**: (list)
- **Key decisions**: (brief)
- **Status**: DONE
```

---

## 32. Suggested Commit Message

```
feat(renderer): implement Rust renderer core (TASK-023 M2)

- Add renderer-core: error hierarchy, project model, IPC, config
- Add renderer-timeline: frame schedule, scene boundaries, timing
- Add renderer-image: image decode, cache, resize
- Add renderer-motion: Ken Burns, pan, zoom, rotation, easing
- Add renderer-effects: shadow, glow, blur, color grade, chroma key
- Add renderer-subtitle: caption rendering with word-level highlighting
- Add renderer-audio: FFmpeg-based audio mix/duck
- Add renderer-encoder: FFmpeg-based video/audio encode and mux
- Add renderer-exporter: output verification, sidecar files
- Add renderer-cli: clap CLI, stdin/stdout JSON IPC
- Add ≥ 200 unit tests, ≥ 30 integration tests, ≥ 5 benchmarks
- All quality gates pass: fmt, clippy, test, bench
```

---

## 33. Future Extensions

| Extension | Milestone | Notes |
|---|---|---|
| GPU-accelerated rendering | M4+ | Vulkan, WebGPU compute shaders |
| Distributed rendering | M5+ | Network-based frame distribution |
| Real-time preview | M5+ | Streaming frames to UI |
| C++ Audio Engine FFI | M3 | Static linking, reentrant, thread-safe |
| C++ FFmpeg Engine FFI | M3 | Static linking, bounded packets |
| Plugin-loaded effects | M4+ | WASM or .so dynamic loading |
| LUT-based color grading | M3+ | Load .cube files |
| ASS/SSA subtitle import | M3+ | External subtitle file support |
| HEVC/AV1 encoding | M3+ | Additional codec support |
| Hardware encoding | M4+ | NVENC, QSV, AMF detection |
| Multi-output format | M3+ | MOV, WebM, MKV |
| 3D camera transforms | M5+ | Perspective projection |
| Motion blur | M4+ | Temporal anti-aliasing |

---

## 34. Architecture Rules

### 34.1 Absolute Rules

1. **No mutable globals.** All state is passed via function parameters or struct fields.
2. **No hidden state.** Every function's behavior is determined by its inputs.
3. **No randomness.** No `rand` crate in render pipeline. All output is deterministic.
4. **No Python code.** This is a pure Rust crate.
5. **No business logic.** The renderer executes the render plan. It does not decide what to render.
6. **No AI.** No LLM calls, no prompt construction, no response parsing.
7. **Renderer only.** The renderer reads AITL, produces MP4. Nothing else.
8. **No `unsafe` in render pipeline.** Only in FFI bridge (deferred to M3).
9. **No `unwrap()` in production paths.** Use `?` or `match` for error handling.
10. **No `println!`.** Only `tracing` for logging (to stderr).
11. **No `todo!()`, `unimplemented!()`, or `FIXME`.** All code must be complete.
12. **No external network calls.** All assets must be local filesystem.
13. **Deterministic output.** Same input → same output, always.
14. **Structured errors.** All errors use `RenderError` variants with stage metadata.

### 34.2 Forbidden Imports

Render pipeline crates must NOT import:
- `tokio`, `async-std` (no async runtime)
- `parking_lot` (std::sync sufficient)
- `anyhow` (typed errors only)
- `ffmpeg-next`, `ffmpeg-sys` (external subprocess only)
- `rusttype` (use `ab_glyph` instead)
- `rand` (no randomness)
- `reqwest`, `hyper` (no network)
- Any Python bindings (PyO3, pyo3)

---

## 35. Risks

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| FFmpeg not installed on user system | Medium | High | Health check reports missing FFmpeg; clear error message; install instructions in README |
| FFmpeg version incompatibility | Medium | Medium | Test with FFmpeg 5.x and 6.x; detect version in health check |
| Large image memory pressure | Low | Medium | Stream frames; memory limit checks; target < 2 GB |
| Non-deterministic parallel rendering | Low | High | Frame rendering is independent; deterministic schedule; 10x determinism test |
| IPC protocol mismatch with Python | Low | High | Match M1 Python provider contract exactly; integration tests with Python side |
| Performance targets not met | Medium | Medium | Criterion benchmarks from M2.1; optimize hot paths; profile with flamegraph |
| Audio sync issues | Medium | Medium | Interleaved encoding; frame-accurate audio sample counts |
| Font rendering quality | Low | Low | Use `ab_glyph` with hinting; test with common fonts |

---

## 36. Recommended Next Step

Begin with **M2.1 — Core Infrastructure**. This milestone establishes the error hierarchy, project model, IPC layer, and config. All subsequent milestones depend on these foundations.

After M2.1 is complete and all tests pass, proceed to M2.2 (Timeline), then M2.3 (Assets), then M2.4 (Integration), then M2.5 (CLI/IPC), and finally M2.6 (Production Hardening).
