# DocShort — System Architecture

**Version:** 1.0
**Status:** Approved
**Date:** 2026-07-27
**Author:** Platform Engineering

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Architecture Principles](#2-architecture-principles)
3. [Language Responsibility Boundary](#3-language-responsibility-boundary)
4. [Module Map](#4-module-map)
5. [Rust Workspace Structure](#5-rust-workspace-structure)
6. [Inter-Crate Dependency Graph](#6-inter-crate-dependency-graph)
7. [Python ↔ Rust Bridge (IPC)](#7-python--rust-bridge-ipc)
8. [C++ Integration (FFmpeg)](#8-c-integration-ffmpeg)
9. [Data Flow](#9-data-flow)
10. [Frozen Subsystems](#10-frozen-subsystems)
11. [Extension Points](#11-extension-points)
12. [Quality Gates](#12-quality-gates)
13. [Testing Strategy](#13-testing-strategy)
14. [Build and Release Process](#14-build-and-release-process)
15. [Future Considerations](#15-future-considerations)

---

## 1. System Overview

DocShort is an AI-powered documentary video generator. It takes a user-provided topic and produces a complete short-form documentary video with narration, music, camera motion, visual effects, and word-level highlighted captions.

The system is a **pipeline of isolated stages** connected by a single data format: **AITL** (AI Timeline Language). No stage communicates via prompts, scripts, or any format other than AITL. This guarantees replaceability — swap any stage without touching the others.

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        DocShort Pipeline                             │
│                                                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐│
│  │   CLI     │→ │  AI      │→ │ Timeline │→ │      Renderer        ││
│  │ (Python)  │  │ Director │  │ Generator│  │  (Rust subprocess)   ││
│  │           │  │ (Python) │  │ (Python) │  │                      ││
│  └──────────┘  └──────────┘  └──────────┘  │  ┌────────────────┐  ││
│                                             │  │ Motion Engine  │  ││
│                                             │  │ Camera Engine  │  ││
│                                             │  │ Effects Engine │  ││
│                                             │  │ Subtitle Engine│  ││
│                                             │  │ Compositor     │  ││
│                                             │  │ Encoder/Exporter│  ││
│                                             │  └────────────────┘  ││
│                                             │         ↓             ││
│                                             │  ┌────────────────┐  ││
│                                             │  │ FFmpeg (C++/   │  ││
│                                             │  │ subprocess)    │  ││
│                                             │  └────────────────┘  ││
│                                             └──────────────────────┘│
│                                                                      │
│  All communication between Python and Rust passes through AITL JSON   │
│  on the filesystem. No FFI between Python and Rust.                  │
└─────────────────────────────────────────────────────────────────────┘
```

### Key Design Goals

| Goal | How It Is Achieved |
|---|---|
| **Modularity** | Every module has a single responsibility, well-defined interface, no shared mutable state |
| **Replaceability** | Any module can be replaced as long as it respects the AITL contract |
| **Testability** | Each module accepts AITL as input and produces AITL as output — golden-file testing is trivial |
| **Determinism** | All rendering engines produce identical output for identical input (verified by 1000-run determinism tests) |
| **Safety** | Rust enforces memory safety and type safety; no unsafe in rendering engines |
| **Performance** | Rust for pixel-level processing; FFmpeg for codec operations; thread-pool parallelism via rayon |

---

## 2. Architecture Principles

### 2.1 AITL as the Universal Contract

AITL (AI Timeline Language) is the single data format that crosses all language boundaries:

```
┌─────────────────────────────────────────────────────────────────┐
│                    ONLY AITL crosses boundaries                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  [AI Director] ──AITL──► [Timeline Gen] ──AITL──► [Renderer]    │
│       (Python)                  (Python)              (Rust)     │
│                                                                  │
│  No prompts are passed to the renderer.                          │
│  No scripts are passed to the renderer.                          │
│  Only AITL JSON.                                                 │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Stateless Engines

All rendering engines (Motion, Camera, Effects, Subtitle) are **stateless**. They accept input parameters and return results with no side effects. This enables:

- Deterministic output
- Easy testing (no setup/teardown)
- Safe parallelism
- Simple composition

### 2.3 No Shared Mutable State

- **Python modules** share no mutable state across stages. Each stage reads AITL, processes, writes AITL.
- **Rust modules** pass immutable references to frame data. Effects receive `&[u8]` pixel buffers.
- **C++ functions** are reentrant. All state is passed as parameters, not globals.

### 2.4 Deterministic Serialization

Both Python and Rust use **deterministic JSON serialization** (sorted keys, compact separators, `None` stripping) to ensure identical output for identical input. This is critical for:

- IPC message integrity
- Golden-file testing
- Reproducible renders

---

## 3. Language Responsibility Boundary

| Language | Responsibility | Rationale |
|---|---|---|
| **Python** | AI, planning, workflow, timeline generation, asset management, renderer orchestration | Rich ecosystem for LLM integration, ML models (Whisper, TTS, Stable Diffusion), and web scraping |
| **Rust** | Rendering, motion, camera, effects, compositing, subtitle rendering, encoding, audio mixing (via FFmpeg subprocess) | Zero-cost abstractions, memory safety, SIMD for pixel processing, cross-compilation |
| **C++** | *(reserved — stub code only)* | Preserved as potential future reference; currently unused (see ADR-004) |

### Cross-Language Communication Rules

| Boundary | Mechanism | Format |
|---|---|---|
| Python → Rust | Subprocess invocation + stdin/stdout | AITL JSON |
| Rust → Python | stdout JSON lines (progress, result) | JSON |
| Rust → FFmpeg | Subprocess invocation via `std::process::Command` | stdin/stdout pipes, temp files |
| Rust → Rust | In-process function calls | Typed structs |
| Python → Python | In-process function calls | Typed dataclasses |

---

## 4. Module Map

The system consists of 24 modules organized into four layers:

### Layer 1: Foundation (Infrastructure)

| Module | Language | Purpose |
|---|---|---|
| CLI | Python | Argument parsing, command dispatch, user interaction |
| Configuration | Python | Load, merge, validate config from YAML files and CLI flags |
| Project Manager | Python | Session lifecycle, working directory management, artifact tracking |
| Logging | Python | Structured logging with severity levels and file output |
| Cache | Python | Asset cache, model cache, download cache with LRU eviction |

### Layer 2: Orchestration (Pipeline Control)

| Module | Language | Purpose |
|---|---|---|
| Workflow Engine | Python | Stage graph execution, parallelism, error recovery, checkpoint/resume |
| Plugin Manager | Python | Load, register, invoke plugin modules at hook points |
| Template Manager | Python | Load and apply documentary templates (structure presets) |
| AITL Validator | Python | Validate AITL documents against schema and semantic rules |

### Layer 3: Intelligence (AI & Planning)

| Module | Language | Purpose |
|---|---|---|
| AI Director | Python | Coordinate AI stages, manage LLM context, enforce tone/style |
| Script Generator | Python | Call Grok API to produce documentary script from topic |
| Scene Planner | Python | Divide script into scenes, assign visual hints, compute timing |
| Asset Manager | Python | Search/download stock media, generate images via SD, maintain asset cache |
| Timeline Engine | Python | Canonical timeline data model: scenes, tracks, clips, layers, temporal ordering |
| Timeline Generator | Python | Assemble complete AITL from script + narration + assets |

### Layer 4: Rendering (Media Processing)

| Module | Language | Purpose |
|---|---|---|
| Renderer (CLI) | Rust | Master render orchestrator — reads AITL, dispatches work to sub-engines |
| Motion Engine | Rust | Ken Burns, pan, zoom, easing interpolation (730 tests, FROZEN v0.38.0) |
| Camera Engine | Rust | Virtual camera, frame-of-reference transforms (258 tests, FROZEN v0.39.0) |
| Effects Engine | Rust | 16 visual effects: blur, glow, color grade, etc. (336 tests, FROZEN v0.42.0) |
| Subtitle Engine | Rust | Caption rendering, word-level highlighting, font rasterization (113 tests) |
| Compositor | Rust | Multi-layer frame composition with blend modes (226 tests) |
| Audio Engine | Rust | Audio mixing, ducking, fade via FFmpeg subprocess (392 tests) |
| Encoder | Rust | Multi-codec video/audio encoding + multi-container muxing via FFmpeg (255 tests) |
| Exporter | Rust | Output verification, sidecar files, render reports (32 tests) |

---

## 5. Rust Workspace Structure

The Rust renderer is a Cargo workspace with 12 crates:

```
renderer/
├── Cargo.toml                          ← Workspace root
├── crates/
│   ├── renderer-core/                  ← Foundation: types, errors, IPC, validation
│   ├── renderer-cli/                   ← Binary entry point (docshort-renderer)
│   ├── renderer-timeline/              ← Frame schedule construction
│   ├── renderer-image/                 ← Image decoding, caching, resizing
│   ├── renderer-motion/                ← Ken Burns, pan, zoom, rotation, keyframes [FROZEN]
│   ├── renderer-camera/                ← Camera transforms and presets [FROZEN]
│   ├── renderer-effects/               ← 16 visual effects [FROZEN]
│   ├── renderer-subtitle/              ← Caption rendering with word highlighting
│   ├── renderer-compositor/            ← Multi-layer frame composition
│   ├── renderer-audio/                 ← Audio mixing via FFmpeg subprocess
│   ├── renderer-encoder/               ← Video/audio encoding + muxing via FFmpeg
│   └── renderer-exporter/              ← Output verification, sidecar files
```

### Crate Responsibilities

#### renderer-core (Foundation)

**Purpose:** Shared types, error hierarchy, IPC protocol, configuration, project model, validation utilities.

**Public API:**
- `RenderError` — 9-variant error hierarchy
- `Request`, `RuntimeConfig`, `Resolution` — IPC and configuration types
- `Project`, `Timeline`, `Scene`, `Track`, `Segment`, `Clip`, `Caption`, `Asset` — project model
- `RenderProgress` — progress reporting
- `impl_affine_matrix!` macro — deterministic matrix serialization
- Validation utilities: `validate_finite`, `validate_non_negative`, `validate_in_range`, etc.

**Dependencies:** `serde`, `serde_json`, `thiserror`, `tracing`, `indexmap`

#### renderer-cli (Binary Entry Point)

**Purpose:** CLI interface for the renderer. Parses commands, dispatches to the render pipeline.

**Commands:**
- `--render` — render AITL to MP4
- `--validate` — validate AITL document
- `--inspect` — inspect AITL structure
- `--version` — print version
- `--health` — health check
- `--benchmark` — run performance benchmarks

**Pipeline stages:** Parse → Schedule → Export → Encode → Mux → Verify → Sidecar → Report

**Dependencies:** `renderer-core`, `renderer-timeline`, `renderer-exporter`

#### renderer-timeline (Frame Schedule)

**Purpose:** Construct frame-accurate render schedules from AITL timeline data.

**Public API:**
- `TimelineBuilder` — build frame schedule from project model
- `TimelineValidator` — validate schedule consistency
- `FrameSchedule`, `FrameEntry`, `ActiveSegment` — schedule data structures
- `InterpolationMode` — linear, ease-in, ease-out, ease-in-out, cubic
- `FrameCursor` — iterative frame traversal

**Dependencies:** `renderer-core`

#### renderer-image (Image Processing)

**Purpose:** Decode, cache, resize, and validate images.

**Public API:**
- `ImageDecoder` — decode PNG, JPEG, WebP, BMP, TIFF
- `ImageCache` — LRU cache for decoded images
- `ResizeEngine` — resize with multiple modes
- `ImageValidator` — validate image dimensions and format
- `ImageLoader` — unified loading interface

**Constraints:** Max dimensions 10,000×10,000. No global mutable state.

**Dependencies:** `renderer-core`, `image`

#### renderer-motion (Motion Engine) — FROZEN

**Purpose:** Apply Ken Burns, pan, zoom, rotation, and keyframe-based animation.

**Public API:**
- `MotionEngine` — stateless entry point
- `Interpolator` — keyframe interpolation with easing
- `TransformComposer` — compose multiple transforms
- `MotionValidator` — validate motion parameters
- `apply_easing` — 6 easing functions (linear, ease-in, ease-out, ease-in-out, hold, cubic Bezier)
- 8 named AITL presets

**Constraints:** 730 tests. Deterministic. No unsafe. No unwrap/expect in production code.

**Dependencies:** `renderer-core`

#### renderer-camera (Camera Engine) — FROZEN

**Purpose:** Virtual camera transforms and presets.

**Public API:**
- `CameraEngine` — stateless entry point
- `CameraInterpolation` — linear + clamped keyframe interpolation
- `TransformBuilder` — matrix composition
- `CameraPresets` — 8 named presets (static, ken-burns-slow-in/out, ken-burns-pan-right/left, push-in/out, drift)
- `CameraValidator` — validate camera parameters

**Movement types:** static, pan, zoom, dolly, orbit, tracking, custom

**Dependencies:** `renderer-core`

#### renderer-effects (Effects Engine) — FROZEN

**Purpose:** Apply 16 visual effects to pixel buffers.

**Supported effects:** brightness, contrast, saturation, gamma, opacity, Gaussian blur, box blur, drop shadow, glow, color overlay, tint, border, crop, grayscale, invert, sepia

**Public API:**
- `EffectsEngine` — stateless primary entry point
- `EffectsPipeline` — chain effects in sequence
- `EffectValidator` — validate effect parameters
- Pure functions: `(image, params) → image`

**Constraints:** 336 tests. Deterministic. No unsafe.

**Dependencies:** `renderer-core`

#### renderer-subtitle (Subtitle Engine)

**Purpose:** Render captions with word-level highlighting onto frames.

**Public API:**
- `render_caption` — render a caption onto a frame buffer
- `FontCache` — DPI-aware font loading via `ab_glyph`
- `CaptionLayout` — word positioning and line breaking
- `SubtitleValidator` — validate subtitle parameters

**Features:** Background pill rendering, word-level highlight coloring, font caching by path.

**Dependencies:** `renderer-core`, `ab_glyph`

#### renderer-compositor (Compositor)

**Purpose:** Compose multiple layers into a single frame.

**Public API:**
- `Compositor` — orchestrate multi-layer frame composition
- `Canvas` — RGBA pixel buffer
- `Layer` — compositing layer with transform and blend mode
- `CompositorPipeline` — chain of compositing operations
- `BlendMode` — normal, multiply, screen, overlay, etc.

**Pipeline:** FrameComposer → Validator → Pipeline → Blend

**Dependencies:** `renderer-core`, `renderer-motion`

#### renderer-audio (Audio Engine)

**Purpose:** Audio mixing, ducking, and fade via FFmpeg subprocess.

**Public API:**
- `AudioMixer` — decode, mix, duck, fade
- FFmpeg discovery with caching

**Operations:** Multi-track mixing (`amix`), ducking (`sidechaincompress`), fade-in/fade-out (`afade`)

**Dependencies:** `renderer-core`, `which`, `tempfile`

#### renderer-encoder (Encoder)

**Purpose:** Multi-codec video/audio encoding and multi-container muxing via FFmpeg subprocess.

**Public API:**
- `VideoEncoder` — RGBA → H.264/H.265/VP9/AV1 via FFmpeg pipe
- `AudioEncoder` — PCM f32le → AAC/Opus via FFmpeg pipe
- `Muxer` — combine video + audio into MP4/MOV/WebM/GIF containers
- `VideoCodec`, `AudioCodec` — codec enumerations with encoder names, CRF defaults, preset mapping
- `ContainerFormat` — container enumerations with extensions, MIME types, faststart flags
- `VideoEncodeConfig`, `AudioEncodeConfig`, `ContainerConfig` — codec-aware configuration
- `validate_encoding_params()`, `validate_codec_container_compat()` — pre-flight validation
- `probe_file()` — post-encode output verification via ffprobe

**Features:** Multi-codec (H.264, H.265, VP9, AV1), multi-container (MP4, MOV, WebM, GIF), codec/container validation, output probing, interleaved encoding to prevent OOM, FFmpeg path caching.

**Dependencies:** `renderer-core`, `which`, `tempfile`, `once_cell`, `serde`, `serde_json`

#### renderer-exporter (Exporter)

**Purpose:** Export pipeline orchestrator — coordinates video encoding, audio encoding, muxing, verification, sidecar generation, and report production. Serves as the single orchestration layer between the CLI and the encoder crate.

**Public API:**
- `ExportConfig` — configuration bridge from `RenderConfig`, with `from_render_config()` and `with_encoder()` constructors. Includes configurable wall-clock timeout (`timeout_seconds`, default 300).
- `Exporter` — stateful pipeline orchestrator (`new`, `write_frame`, `write_audio`, `finalize`, `cancel`, `state`, `frames_written`, `audio_bytes_written`, `config`). Implements `Drop` for automatic temp file cleanup.
- `ExportReport` — structured report with stage timings, video/audio bitrates, warnings, codec info, file metadata, memory peak, and deterministic JSON.
- `ExportState` — pipeline state machine (`Idle → Encoding → Finalizing → Verified → Done/Cancelled/Error`).

**Key Behaviours:**
- **Timeout enforcement** — wall-clock timeout checked before every `write_frame`, `write_audio`, and at `finalize` starts; sticky `timed_out` flag returns `RenderError::Timeout` on all subsequent calls.
- **Drop safety** — if `Exporter` is dropped without `finalize()` or `cancel()`, encoder handles are released and temp files are cleaned up. Logs a warning.
- **Non-fatal verification** — verification and sidecar failures are recorded as warnings in `ExportReport`; the output file is still returned.

**Dependencies:** `renderer-core`, `renderer-encoder`, `serde_json`, `which`, `once_cell`, `tempfile`, `indexmap`

---

## 6. Inter-Crate Dependency Graph

```
                    renderer-core
                   (foundation)
                         │
        ┌───────┬───────┼───────┬───────┬───────┬───────┬───────┬───────┐
        │       │       │       │       │       │       │       │       │
        ▼       ▼       ▼       ▼       ▼       ▼       ▼       ▼       ▼
   timeline  image  motion  camera  effects  subtitle  audio  encoder  exporter
        │       │       │       │       │       │       │       │
        │       │       │       │       │       │       │       │
        ▼       │       │       │       │       │       │       │
      cli ──────┼───────┼───────┼───────┼───────┼───────┼───────┘
                │       │       │       │       │
                │       │       │       │       │
                ▼       ▼       ▼       ▼       ▼
           compositor
           (also depends
            on motion)
```

### Dependency Rules

1. **All crates depend on `renderer-core`** — it is the root dependency.
2. **`renderer-compositor` depends on `renderer-motion`** — the only cross-crate dependency between rendering engines.
3. **`renderer-cli` depends on `renderer-timeline` and `renderer-exporter`** — the binary entry point depends on the frame schedule and the export orchestrator.
4. **`renderer-exporter` depends on `renderer-encoder`** — the orchestrator delegates encoding/muxing to the encoder crate.
5. **No circular dependencies** — the graph is a DAG.
6. **No crate depends on `renderer-cli`** — it is a leaf (binary only).

### Workspace Dependencies

All shared third-party dependencies are managed at the workspace level:

```toml
[workspace.dependencies]
serde = { version = "1.0", features = ["derive"] }
serde_json = "1.0"
thiserror = "2.0"
tracing = "0.1"
indexmap = "2.0"
once_cell = "1.0"
image = "0.25"
ab_glyph = "0.2"
clap = { version = "4.0", features = ["derive"] }
tempfile = "3.0"
criterion = { version = "0.5", features = ["html_reports"] }
insta = { version = "1.0", features = ["json"] }
which = "7.0"
```

---

## 7. Python ↔ Rust Bridge (IPC)

### Communication Mechanism

Python communicates with the Rust renderer via **stdin/stdout JSON line protocol** over a subprocess:

```
┌─────────────────────────────────────────────────────────────┐
│                      IPC Protocol                            │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Python ──(stdin)──► Rust                                    │
│    Request: {"input_path":"...","output_path":"...","options":{...}}  │
│                                                              │
│  Rust ──(stdout)──► Python                                   │
│    Progress: {"stage":"parse","current":0,"total":1}         │
│    Progress: {"stage":"render","current":150,"total":300}    │
│    Result: {"success":true,"output_path":"...","duration":...}│
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### Python Renderer Architecture

```
Application / CLI
      │
      ▼
  RendererManager          (top-level orchestration, provider registry)
      │
      ▼
  Renderer                 (pipeline: validate → load → compose → render)
      │
      ▼
  RendererProvider         (Protocol / interface)
      │
      ▼
  RustRendererProvider     (concrete implementation)
      │
      ├── RendererProcess  (subprocess lifecycle: spawn, communicate, shutdown)
      └── IpcClient        (serialize, send, parse)
      │
      ▼
  Rust binary ("docshort-renderer")   ← invoked via subprocess.Popen
```

### IPC Components

| Component | File | Responsibility |
|---|---|---|
| `IpcRequest` / `IpcSuccessResult` / `IpcErrorResult` / `IpcProgress` | `ipc/messages.py` | Frozen dataclasses for wire-format messages |
| `serialize_request()` | `ipc/serializer.py` | Deterministic JSON serialization (sorted keys, compact separators) |
| `IpcStdoutParser` | `ipc/parser.py` | Stateless line-by-line parser for Rust stdout |
| `IpcClient` | `ipc/client.py` | Stateless orchestrator: serialize → send → parse → return |
| `RendererProcess` | `process/renderer_process.py` | Subprocess lifecycle manager with state machine |
| `CancellationToken` | `process/renderer_process.py` | Thread-safe cancellation token |
| `ProcessState` | `process/state.py` | Lifecycle enum with validated transition table |
| `TimeoutConfig` | `process/timeout.py` | Frozen dataclass: render (1800s), health (30s), version (10s) |

### Key Design Properties

- **Stateless** components (IpcClient, IpcStdoutParser, serializer)
- **Synchronous** only — no asyncio
- **No mutable globals** — all state is per-instance
- **No external dependencies** — only stdlib (`json`, `subprocess`, `threading`, `dataclasses`)
- **Deterministic serialization** ensures Python and Rust produce identical JSON
- **Thread-safe** via `threading.Lock` in RendererProcess and RendererManager

### Exception Hierarchy

```
RendererError (base)
├── RendererValidationError
├── RendererProviderError
│   ├── RendererTimeoutError
│   ├── RendererProcessError
│   └── RendererResponseError
└── RendererInternalError
```

---

## 8. FFmpeg Integration (Subprocess)

### Integration Model

The Rust renderer invokes FFmpeg via **subprocess** (not FFI). This was a deliberate architectural decision (see [ADR-004](adr/ADR-004-media-backend.md)) to:

- Avoid complex C++ build integration
- Enable FFmpeg version flexibility
- Simplify cross-platform compilation
- Maintain process isolation

```
┌─────────────────────────────────────────────────────────────┐
│                      FFmpeg Integration                      │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Rust Encoder Crate                                          │
│  ├── VideoEncoder ──(pipe)──► ffmpeg -i pipe:0 -c:v libx264 │
│  ├── AudioEncoder ──(pipe)──► ffmpeg -i pipe:0 -c:a aac     │
│  └── Muxer ──(file)──► ffmpeg -i video -i audio -c copy     │
│                                                              │
│  Rust Audio Mixer                                            │
│  └── AudioMixer ──(files)──► ffmpeg -i ... -filter_complex   │
│                                                              │
│  All FFmpeg invocation via std::process::Command              │
│  No FFI, no C++ build dependencies                           │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### FFmpeg Operations

| Operation | FFmpeg Command Pattern |
|---|---|
| Video encoding | `ffmpeg -f rawvideo -pix_fmt rgba -i pipe:0 -c:v libx264 -pix_fmt yuv420p output.mp4` |
| Audio encoding | `ffmpeg -f f32le -ar 44100 -ac 2 -i pipe:0 -c:a aac output.aac` |
| Muxing | `ffmpeg -i video.mp4 -i audio.aac -c copy -shortest output.mp4` |
| Audio mixing | `ffmpeg -i narration.mp3 -i music.mp3 -filter_complex amix=inputs=2 output.mp3` |
| Ducking | `ffmpeg -i music.mp3 -i narration.mp3 -filter_complex sidechaincompress output.mp3` |
| Fade | `ffmpeg -i input.mp3 -af afade=t=in:st=0:d=2 output.mp3` |

---

## 9. Data Flow

### End-to-End Pipeline

```
User Input (topic, duration, tone)
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. CLI (Python)                                              │
│    Parse arguments, load config                              │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. AI Director (Python)                                      │
│    Generate script via LLM API                               │
│    Output: AITL with scenes + narration text                 │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. Scene Planner (Python)                                    │
│    Assign timing, visual hints, transitions                  │
│    Output: AITL with timing + visual metadata                │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. Asset Manager (Python)                                    │
│    Search/download/generate media assets                     │
│    Output: AITL with resolved asset paths                    │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. Timeline Generator (Python)                               │
│    Assemble complete AITL document                           │
│    Output: Final AITL JSON file                              │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│ 6. Renderer (Rust subprocess)                                │
│    a. Parse AITL JSON                                        │
│    b. Validate AITL structure                                │
│    c. Load and cache image assets                            │
│    d. Build frame schedule (renderer-timeline)               │
│    e. For each frame:                                        │
│       - Apply motion transforms (renderer-motion)            │
│       - Apply camera transforms (renderer-camera)            │
│       - Apply visual effects (renderer-effects)              │
│       - Composite layers (renderer-compositor)               │
│       - Render subtitles (renderer-subtitle)                 │
│    f. Mix audio tracks (renderer-audio via FFmpeg)           │
│    g. Encode video frames (renderer-encoder via FFmpeg)      │
│    h. Mux video + audio (renderer-encoder via FFmpeg)        │
│    i. Verify output (renderer-exporter)                      │
│    j. Generate render report                                 │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
Output: MP4 file + render report + sidecar files
```

### Per-Frame Rendering Pipeline

```
For each frame index (0..total_frames):
    │
    ├── 1. Resolve active segments for this frame
    │
    ├── 2. For each video layer:
    │   ├── Load source image (renderer-image)
    │   ├── Compute motion transform (renderer-motion)
    │   ├── Compute camera transform (renderer-camera)
    │   ├── Apply visual effects (renderer-effects)
    │   └── Apply subtitle overlay (renderer-subtitle)
    │
    ├── 3. Composite all layers (renderer-compositor)
    │   ├── Z-order stacking
    │   ├── Blend modes
    │   └── Alpha blending
    │
    └── 4. Output RGBA frame buffer
```

### Audio Pipeline

```
1. Decode audio assets (FFmpeg subprocess)
2. Apply per-segment fades (FFmpeg afade)
3. Mix narration + music tracks (FFmpeg amix)
4. Apply ducking (FFmpeg sidechaincompress)
5. Output mixed PCM buffer
6. Encode to AAC (FFmpeg)
```

---

## 10. Frozen Subsystems

The following subsystems are **frozen** and must not be modified without explicit approval:

| Subsystem | Crate | Frozen Since | Test Count | Rationale |
|---|---|---|---|---|
| **Motion Engine** | `renderer-motion` | v0.38.0 | 730 | Production-hardened, all quality gates pass |
| **Camera Engine** | `renderer-camera` | v0.39.0 | 258 | Production-hardened, all quality gates pass |
| **Effects Engine** | `renderer-effects` | v0.42.0 | 336 | Production-hardened, all quality gates pass |

### Freeze Rules

1. **No code changes** without Platform CTO approval
2. **No dependency updates** without full regression testing
3. **No API changes** without version bump and ADR
4. **New tests may be added** but existing tests must not be modified
5. **Bug fixes** require ADR documenting the fix

### How to Work Around Frozen Subsystems

If you need to extend functionality that touches a frozen subsystem:

1. **Wrap it** — create a new crate that depends on the frozen crate
2. **Extend via composition** — add a new module in a non-frozen crate
3. **Propose a new version** — request Platform CTO approval for a new version

---

## 11. Extension Points

### Python Layer

| Extension Point | Mechanism | Hook |
|---|---|---|
| **Custom plugins** | Plugin Manager | `before_pipeline`, `after_script_generation`, `before_render`, `after_render` |
| **Custom templates** | Template Manager | Load custom YAML from `templates/presets/` |
| **Custom asset sources** | Asset Manager | Implement source adapter in `assets/sources/` |
| **Custom AI models** | AI Director | Swap LLM backend via config |

### Rust Layer

| Extension Point | Mechanism | Location |
|---|---|---|
| **New effects** | Add module to `renderer-effects` | `renderer/crates/renderer-effects/src/` |
| **New motion presets** | Add to preset registry | `renderer/crates/renderer-motion/src/presets.rs` |
| **New camera presets** | Add to camera presets | `renderer/crates/renderer-camera/src/presets.rs` |
| **New subtitle styles** | Extend `ResolvedStyle` | `renderer/crates/renderer-subtitle/src/layout.rs` |
| **New blend modes** | Extend `BlendMode` enum | `renderer/crates/renderer-compositor/src/blend.rs` |
| **New export formats** | Add to `renderer-exporter` | `renderer/crates/renderer-exporter/src/` |

### Configuration

| Extension Point | Mechanism |
|---|---|
| **Custom render settings** | Extend `RenderConfig` in `renderer-core` |
| **Custom validation rules** | Add to `validation.rs` in `renderer-core` |
| **Custom IPC messages** | Extend `ipc` module in `renderer-core` |

---

## 12. Quality Gates

All code must pass these gates before merge:

### Rust Quality Gates

| Gate | Tool | Command |
|---|---|---|
| **Formatting** | rustfmt | `cargo fmt --all -- --check` |
| **Linting** | clippy | `cargo clippy --workspace --all-targets -- -D warnings` |
| **Tests** | cargo test | `cargo test --workspace` |
| **Doc tests** | cargo test | `cargo test --doc --workspace` |
| **No unsafe** | clippy/architecture tests | Verified by architecture compliance tests |
| **No unwrap/expect** | clippy/architecture tests | Verified by architecture compliance tests |
| **No println/dbg** | clippy/architecture tests | Verified by architecture compliance tests |
| **Determinism** | 1000-run tests | Verified by determinism test modules |

### Python Quality Gates

| Gate | Tool | Command |
|---|---|---|
| **Formatting** | black | `black --check src/ tests/` |
| **Linting** | ruff | `ruff check src/ tests/` |
| **Type checking** | mypy | `mypy src/` |
| **Tests** | pytest | `pytest tests/ -v` |

### Current Test Counts

| Crate | Unit Tests | Doc/Integration Tests | Total |
|---|---|---|---|---|
| renderer-core | ~120 | 0 | ~120 |
| renderer-cli | 30 | 19 integration | 49 |
| renderer-timeline | 212 | 0 | 212 |
| renderer-image | 253 | 0 | 253 |
| renderer-motion | 730 | 21 | 751 |
| renderer-camera | 258 | 0 | 258 |
| renderer-effects | 336 | 8 | 344 |
| renderer-subtitle | 113 | 0 | 113 |
| renderer-compositor | 226 | 0 | 226 |
| renderer-audio | 392 | 0 | 392 |
| renderer-encoder | 199 | 56 | 255 |
| renderer-exporter | 158 | 59 integration | 217 |
| **Total** | **3,027** | **163** | **~3,190** |

---

## 13. Testing Strategy

### Test Types

| Type | Location | Purpose |
|---|---|---|
| **Unit tests** | `src/tests/` in each crate | Test individual functions and modules |
| **Architecture compliance** | `src/tests/architecture.rs` | Verify no unsafe, no unwrap, no println, etc. |
| **Determinism tests** | `src/tests/determinism.rs` | Verify identical output across 1000 runs |
| **Boundary/edge case** | `src/tests/boundary.rs` | Test zero/large frames, boundary values |
| **Stress tests** | `src/tests/stress.rs` | Test 50-effect pipelines, large frames |
| **Regression (golden snapshot)** | `src/tests/regression.rs` | Exact numeric outputs for all effects |
| **Integration tests** | `tests/` in each crate | End-to-end crate functionality |
| **Doc tests** | Inline `///` examples | Verify documentation examples compile and run |
| **Criterion benchmarks** | `benches/` in motion, camera, subtitle, cli | Performance regression detection |

### Test Conventions

- **Shared test helpers** in `src/tests/mod.rs` for each crate
- **Factory functions** for common test data (e.g., `solid_frame()`, `test_context()`)
- **Architecture compliance tests** are centralized in `src/tests/architecture.rs`
- **No test-specific code in production modules** — all tests in `#[cfg(test)]` modules or `tests/` directories

### Golden File Testing

Each integration test:
1. Takes a sample `.aitl.json` from `tests/fixtures/`
2. Runs the renderer
3. Compares output against known-good reference
4. Fails if output differs

---

## 14. Build and Release Process

### Version History

| Version | Date | Milestone |
|---|---|---|
| v0.30.0 | 2026-07-20 | M1.1 — Core Renderer Foundation |
| v0.31.0 | 2026-07-20 | M1.2 — Timeline Engine + Frame Scheduling |
| v0.32.0 | 2026-07-20 | M1.3 — Image Processing + Asset Loading |
| v0.33.0 | 2026-07-21 | M2.1 — Motion Engine v1 |
| v0.34.0 | 2026-07-21 | M2.2 — Camera Engine v1 |
| v0.35.0 | 2026-07-21 | M2.3 — Effects Engine v1 |
| v0.36.0 | 2026-07-22 | M3.1 — Compositor + Subtitle Engine |
| v0.37.0 | 2026-07-22 | M3.2 — Audio + Encoder + Exporter |
| v0.38.0 | 2026-07-22 | M4.5 — Motion Engine Production Hardening [FROZEN] |
| v0.39.0 | 2026-07-23 | M4.6 — Camera Engine Production Hardening [FROZEN] |
| v0.40.0 | 2026-07-23 | M4.7 — Compositor Production Hardening |
| v0.41.0 | 2026-07-24 | Cross-Crate Validation Consolidation |
| v0.42.0 | 2026-07-26 | Effects Engine Production Hardening [FROZEN] |
| v0.43.0 | 2026-07-27 | Subtitle Engine M1 — Foundation |

### Release Process

1. All quality gates pass (fmt, clippy, tests, architecture compliance)
2. Update `CHANGELOG.md` with version and changes
3. Create annotated git tag: `git tag -a v<version> -m "Release v<version>"`
4. Update `CURRENT_STATE.md` with new version
5. Update `docs/RELEASE_HISTORY.md` with entry

### Git Tag Convention

- Format: `v<major>.<minor>.<patch>` (e.g., `v0.38.0`)
- All tags are annotated (not lightweight)
- Tags are created after all quality gates pass

---

## 15. Future Considerations

### Short-Term (Next Sprint)

- **Subtitle Engine M2**: Multi-style rendering (pop-on, karaoke, typewriter)
- **Subtitle Engine M3**: Production hardening (determinism, boundary, stress, regression tests)
- **Subtitle Engine M4**: Font cache optimization

### Medium-Term

- **GPU-accelerated rendering**: WGSL compute shaders for pixel operations
- **Real-time preview**: Partial render for preview during editing
- **Distributed rendering**: Split frames across multiple machines

### Long-Term

- **Cloud deployment**: Package renderer as container; replace CLI with HTTP API
- **Plugin system**: WASM-based plugins for custom effects
- **Hardware encoding**: NVIDIA NVENC, Intel QSV, AMD AMF integration
- **HDR support**: 10-bit color pipeline, Dolby Vision metadata

### Architecture Decision Records

All significant architectural decisions are documented in `docs/architecture/adr/`. Before making changes that affect:

- Module boundaries
- IPC protocol
- Frozen subsystems
- Language responsibility boundaries

Consult existing ADRs and create new ones as needed.

---

## Appendix A: Crate README Index

| Crate | README |
|---|---|
| renderer-core | `renderer/crates/renderer-core/README.md` |
| renderer-cli | `renderer/crates/renderer-cli/README.md` |
| renderer-timeline | `renderer/crates/renderer-timeline/README.md` |
| renderer-image | `renderer/crates/renderer-image/README.md` |
| renderer-motion | `renderer/crates/renderer-motion/README.md` |
| renderer-camera | `renderer/crates/renderer-camera/README.md` |
| renderer-effects | `renderer/crates/renderer-effects/README.md` |
| renderer-subtitle | `renderer/crates/renderer-subtitle/README.md` |
| renderer-compositor | `renderer/crates/renderer-compositor/README.md` |
| renderer-audio | `renderer/crates/renderer-audio/README.md` |
| renderer-encoder | `renderer/crates/renderer-encoder/README.md` |
| renderer-exporter | `renderer/crates/renderer-exporter/README.md` |

## Appendix B: Related Documents

| Document | Location | Purpose |
|---|---|---|
| Root ARCHITECTURE.md | `ARCHITECTURE.md` | Python-side architecture (AITL contract, 4-layer Python stack) |
| MODULES.md | `MODULES.md` | Detailed module specifications for all 24 modules |
| AITL_SPEC.md | `AITL_SPEC.md` | AITL format specification |
| PRD.md | `PRD.md` | Product requirements document |
| CHANGELOG.md | `CHANGELOG.md` | Detailed change log |
| CURRENT_STATE.md | `CURRENT_STATE.md` | Current project state |
| RELEASE_HISTORY.md | `docs/RELEASE_HISTORY.md` | High-level release index |
| Session Log | `docs/history/SESSION_LOG.md` | Development session history |
| ADRs | `docs/architecture/adr/` | Architecture Decision Records |
