# TASK-029 Phase 2: FFmpeg Encoder Engine Engineering Specification

**Document Version**: 1.0
**Created**: 2026-07-28
**Status**: Phase 2 Specification
**Architecture Compliance**: ADR-004 (FFmpeg subprocess model)

---

## 1. Executive Summary

The FFmpeg Encoder Engine extends the `renderer-encoder` crate to provide complete video/audio encoding and container muxing for DocShort video rendering. It handles multi-codec encoding, multi-container muxing, progress reporting, output validation, and production hardening via FFmpeg subprocess operations (per ADR-004).

**Current State**: `renderer-encoder` contains `VideoEncoder` (H.264 only), `AudioEncoder` (AAC only), `Muxer` (MP4 only), and `ffmpeg.rs` (discovery + process management) totaling 1,334 lines across 5 source files with 36 tests.

**Target State**: Full encoder engine with multi-codec support (H.264, H.265, VP9, AV1), multi-container muxing (MP4, MOV, WebM, GIF), codec/container validation, progress reporting integration, output validation via FFmpeg probing, configuration management, and production-grade error handling.

### 1.1 Goals

1. Extend `renderer-encoder` to support H.264, H.265, VP9, and AV1 video codecs
2. Extend `renderer-encoder` to support AAC and Opus audio codecs
3. Extend `renderer-encoder` to mux into MP4, MOV, WebM, and GIF containers
4. Add pre-flight validation for codec/container compatibility
5. Add post-encode output validation via FFmpeg probing
6. Integrate progress reporting into the encoding pipeline
7. Add FFmpeg path caching to eliminate redundant `which` calls
8. Produce ≥256 tests covering unit, integration, architecture, and golden test categories
9. Maintain full backward compatibility with existing public API
10. Comply with ADR-004 (subprocess-only, no C++ FFI)

### 1.2 Scope

| In Scope | Description |
|----------|-------------|
| Multi-codec video encoding | H.264, H.265, VP9, AV1 via FFmpeg CLI flags |
| Multi-codec audio encoding | AAC, Opus via FFmpeg CLI flags |
| Multi-container muxing | MP4, MOV, WebM, GIF |
| Codec/container validation | Pre-flight compatibility checks |
| Output validation | Post-encode ffprobe verification |
| Configuration management | `EncoderConfig` centralized config type |
| Progress reporting | `ProgressReport` emission during encoding |
| FFmpeg path caching | `once_cell`-based binary path cache |
| Architecture compliance | ≥256 tests, no unsafe/unwrap/println |

### 1.3 Non-Goals

- Real-time video playback or streaming
- Hardware-accelerated encoding (NVENC, QSV) — deferred to future ADR
- Two-pass bitrate-targeted encoding — deferred to future phase
- Video effects, filters, or transforms (compositor responsibility)
- Audio effects, mixing, or ducking (audio engine responsibility)
- Sidecar file generation or render reports (exporter responsibility)
- HLS/DASH segmented output — deferred to future phase
- Subtitle embedding during encode (post-encode concern)
- Chapter marker embedding (exporter concern)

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
Encoder (renderer-encoder) ← THIS CRATE
  ↓
Exporter (renderer-exporter)
```

### 1.5 Relationship with renderer-compositor

The compositor produces raw RGBA pixel frames. The encoder consumes these frames as stdin input to FFmpeg for video encoding. No direct coupling — the compositor produces `Vec<u8>` RGBA buffers, the encoder accepts `&[u8]` RGBA data.

### 1.6 Relationship with renderer-audio

The audio engine produces mixed PCM audio (f32le). The encoder consumes this PCM data for audio encoding. The audio engine may also call the encoder's `AudioEncoder` for the final PCM→AAC conversion step. No circular dependency — the encoder does not import from `renderer-audio`.

### 1.7 Relationship with renderer-exporter

The exporter runs after the encoder. It verifies the encoder's output file, generates sidecar files, and produces render reports. The exporter imports from `renderer-encoder` only for probe/verification utilities if needed. The encoder does not import from `renderer-exporter`.

---

## 2. Current State

### 2.1 Existing Modules

| Module | Lines | Purpose | Status |
|--------|-------|---------|--------|
| `lib.rs` | 107 | Crate root, module declarations, 6 architecture compliance tests | Complete |
| `ffmpeg.rs` | 225 | FFmpeg binary discovery (`which`), `Command` builder, `execute_ffmpeg()`, `verify_ffmpeg()` | Functional, needs caching |
| `video.rs` | 412 | `VideoEncoder` struct — pipes RGBA to FFmpeg for H.264 encoding, 9 tests | H.264 only |
| `audio_enc.rs` | 342 | `AudioEncoder` struct — pipes f32le PCM to FFmpeg for AAC encoding, 8 tests | AAC only |
| `muxer.rs` | 233 | `Muxer` unit struct — MP4 mux via `-c copy -shortest`, 6 tests | MP4 only |

**Total**: ~1,334 lines, 36 tests.

### 2.2 Existing APIs

**Public API Surface** (all currently exported):
- `ffmpeg::find_ffmpeg() -> Result<PathBuf, RenderError>`
- `ffmpeg::ffmpeg_command() -> Result<Command, RenderError>`
- `ffmpeg::execute_ffmpeg(cmd) -> Result<String, RenderError>`
- `ffmpeg::verify_ffmpeg() -> Result<String, RenderError>`
- `video::VideoEncoder` (new, write_frame, write_frames, finish, frames_written, output_path)
- `video::VideoConfig` (width, height, fps, crf, preset + Default)
- `video::encode_video()` convenience function
- `audio_enc::AudioEncoder` (new, write_audio, finish, bytes_written, output_path)
- `audio_enc::AudioConfig` (sample_rate, channels, bitrate + Default)
- `audio_enc::encode_audio()` convenience function
- `muxer::Muxer` (mux, mux_with_size, mux_video_only)

### 2.3 Existing Tests

| Module | Happy Path | Error Path | Architecture | Total |
|--------|-----------|------------|--------------|-------|
| `lib.rs` | 0 | 0 | 6 | 6 |
| `ffmpeg.rs` | 4 | 0 | 3 | 7 |
| `video.rs` | 4 | 2 | 3 | 9 |
| `audio_enc.rs` | 3 | 2 | 3 | 8 |
| `muxer.rs` | 1 | 3 | 2 | 6 |
| **Total** | **12** | **7** | **17** | **36** |

### 2.4 Current Strengths

1. **Clean subprocess architecture** — All FFmpeg interaction is via `std::process::Command`, zero `unsafe` code.
2. **Streaming encode pattern** — `VideoEncoder` and `AudioEncoder` pipe data via stdin, avoiding temp files for frame data.
3. **Architecture compliance tests** — Every source file has `no_unsafe`, `no_unwrap`, `no_println` guards.
4. **Consistent error model** — All errors use `RenderError` variants with descriptive stage strings.
5. **Clear module separation** — video, audio, mux, and ffmpeg management are cleanly separated.
6. **No external C++ dependency** — Fully compliant with ADR-004.

### 2.5 Current Weaknesses

1. **H.264-only video encoding** — No support for H.265, VP9, AV1.
2. **AAC-only audio encoding** — No support for Opus, Vorbis, MP3.
3. **MP4-only muxing** — No support for MOV, WebM, GIF, MKV.
4. **No FFmpeg path caching** — `find_ffmpeg()` calls `which::which()` on every invocation (unlike `renderer-audio` which uses `once_cell::Lazy<Mutex>`).
5. **No progress reporting** — Encoder does not emit `ProgressReport` via IPC; CLI has placeholder stubs.
6. **No output validation** — No probing of output file to verify codec, resolution, duration.
7. **No codec/container validation** — Invalid combinations (VP9 in MP4, AV1 in MOV) are not caught before spawning FFmpeg.
8. **No input parameter validation** — CRF range (0–51), preset names, even dimensions, bitrate bounds are not checked.
9. **No timeout/watchdog** — FFmpeg subprocesses can hang indefinitely.
10. **No `-movflags +faststart`** — MP4 output is not optimized for web streaming.
11. **`Muxer` uses `str` parameters** — Inconsistent with the rest of the codebase which uses `&Path`.

### 2.6 Technical Debt

| Item | Location | Impact | Priority |
|------|----------|--------|----------|
| No FFmpeg path caching | `ffmpeg.rs:18-30` | Redundant `which` calls per operation | High |
| `Muxer` takes `&str` not `&Path` | `muxer.rs:44,88,108` | API inconsistency, forced `.to_str()` by callers | Medium |
| `tempfile` declared but unused | `Cargo.toml:13` | Dead dependency | Low |
| `unwrap_or` in production stderr line extraction | `ffmpeg.rs:78` | Minor — acceptable for display-only fallback | Low |
| Architecture tests use `include_str!` with hardcoded file list | `lib.rs:31-86` | Must be updated when new files added | Medium |
| No `dev-dependencies` declared | `Cargo.toml` | Test-only dependencies not separated | Low |

---

## 3. Architecture

### 3.1 Encoder Responsibilities

The encoder crate is responsible for:

1. **Video encoding** — Converting raw RGBA pixel frames into compressed video bitstreams (H.264, H.265, VP9, AV1) via FFmpeg subprocess stdin piping.
2. **Audio encoding** — Converting raw PCM audio (f32le) into compressed audio (AAC, Opus) via FFmpeg subprocess stdin piping.
3. **Container muxing** — Combining encoded video and audio streams into a container format (MP4, MOV, WebM) via FFmpeg stream copy.
4. **FFmpeg management** — Binary discovery, path caching, subprocess lifecycle, version verification.
5. **Codec/container validation** — Rejecting invalid combinations before spawning FFmpeg.
6. **Progress reporting** — Emitting `ProgressReport` to the IPC layer during encoding.
7. **Output validation** — Probing the output file to verify it matches expected properties.

### 3.2 What Belongs Inside renderer-encoder

- All FFmpeg command construction for encoding and muxing
- All FFmpeg subprocess lifecycle management (spawn, pipe, wait)
- Codec and container configuration types
- Codec/container compatibility validation
- Output file probing (via `ffprobe`)
- Progress reporting during encoding
- Output validation (duration, resolution, codec verification)

### 3.3 What Belongs Inside renderer-exporter

- Post-encoding output verification (file exists, non-empty)
- Sidecar file generation (AITL copy, render log)
- Render report generation (timing, frame counts, metadata)
- Output file checksum computation

**Boundary Rule**: The encoder **produces** the media file. The exporter **validates and augments** it after production. The encoder never writes sidecar files or render reports. The exporter never invokes FFmpeg for encoding.

### 3.4 Dependency Rules

```
renderer-encoder
├── renderer-core (error types, progress types)
├── tracing (structured logging)
├── which (FFmpeg discovery)
├── once_cell (FFmpeg path caching — NEW)
├── tempfile (temp files for intermediate streams)
├── serde, serde_json (probe output parsing — NEW)
```

**Forbidden dependencies**:
- No `renderer-audio` (would create circular dependency)
- No `renderer-exporter` (encoder must not know about post-encoding)
- No `renderer-compositor` (encoder receives raw frames, not composited scenes)
- No C++ FFI crates
- No `unsafe` crates

### 3.5 Pipeline Placement

```
┌──────────────────────────────────────────────────────────────────┐
│                     Renderer CLI (main.rs)                        │
│                                                                   │
│  Stage 5: Render   → RGBA frames + PCM audio (in memory/temp)    │
│  Stage 6: Encode   → renderer-encoder (THIS CRATE)               │
│  Stage 7: Mux      → renderer-encoder::Muxer                     │
│  Stage 8: Verify   → renderer-exporter                           │
└──────────────────────────────────────────────────────────────────┘
         │                        │                     │
         ▼                        ▼                     ▼
   Compositor             Encoder Module            Exporter
   (RGBA frames)          (encode + mux)           (verify + report)
```

---

## 4. Public API

### 4.1 API Review

| Existing API | Decision | Justification |
|---|---|---|
| `ffmpeg::find_ffmpeg()` | **Keep** | Core utility; add caching internally |
| `ffmpeg::ffmpeg_command()` | **Keep** | Used by all modules; unchanged signature |
| `ffmpeg::execute_ffmpeg(cmd)` | **Keep** | Batch execute pattern used by muxer |
| `ffmpeg::verify_ffmpeg()` | **Keep** | Health check; useful for `--health` CLI command |
| `video::VideoEncoder` | **Keep + Extend** | Add codec selection, pixel format config |
| `video::VideoConfig` | **Extend** | Add `codec`, `pixel_format`, `thread_count`, `movflags` |
| `video::encode_video()` | **Keep** | Convenience function; unchanged |
| `audio_enc::AudioEncoder` | **Keep + Extend** | Add codec selection |
| `audio_enc::AudioConfig` | **Extend** | Add `codec` field |
| `audio_enc::encode_audio()` | **Keep** | Convenience function; unchanged |
| `muxer::Muxer::mux()` | **Extend** | Add container parameter, change `&str` to `&Path` |
| `muxer::Muxer::mux_with_size()` | **Extend** | Same changes as `mux()` |
| `muxer::Muxer::mux_video_only()` | **Extend** | Same changes as `mux()` |

### 4.2 New Public APIs

| New API | Purpose | Justification |
|---|---|---|
| `config::EncoderConfig` | Centralized encoding configuration | Eliminates scattered config parameters; enables CLI-driven codec selection |
| `config::CodecConfig` | Video + audio codec selection | Required for multi-codec support |
| `config::ContainerConfig` | Container format + mux flags | Required for multi-container support |
| `container::ContainerFormat` enum | MP4, MOV, WebM, GIF | Type-safe container selection |
| `codec::VideoCodec` enum | H264, H265, VP9, AV1 | Type-safe codec selection |
| `codec::AudioCodec` enum | AAC, Opus | Type-safe audio codec selection |
| `validation::validate_encoding_params()` | Pre-flight validation | Catch invalid combos before spawning FFmpeg |
| `validation::validate_output()` | Post-encode output check | Verify output matches expectations |
| `encoding::encode_frames()` | High-level encode orchestrator | Combines video + audio encode + mux in one call |
| `progress::EncodingProgress` | Progress event type | Enables IPC progress reporting |
| `ffmpeg::probe_file()` | ffprobe wrapper | Parse media metadata from output |

### 4.3 Backward Compatibility

All existing public APIs remain unchanged in their signatures. Extensions are additive (new fields with defaults, new enum variants, new functions). No breaking changes to existing callers.

The `Muxer::mux()` signature change from `&str` to `&Path` is a **minor breaking change** but is justified because:
- No external consumers exist yet (the crate has no downstream dependents beyond the placeholder CLI stubs)
- `&Path` is the correct Rust idiom and matches the rest of the codebase
- The `&str` form required callers to do `.to_str()` and lose non-UTF-8 paths
- This is the last opportunity to fix this before the API is consumed

---

## 5. Module Layout

### 5.1 Target File Layout

```
renderer/crates/renderer-encoder/
├── Cargo.toml
├── README.md
├── src/
│   ├── lib.rs              # Crate root, re-exports, architecture tests
│   ├── ffmpeg.rs           # FFmpeg discovery, caching, process management (EXTEND)
│   ├── config.rs           # EncoderConfig, CodecConfig, ContainerConfig (NEW)
│   ├── codec.rs            # VideoCodec, AudioCodec enums + FFmpeg flag mapping (NEW)
│   ├── container.rs        # ContainerFormat enum + mux flag mapping (NEW)
│   ├── encoding.rs         # High-level encode orchestrator (NEW)
│   ├── video.rs            # VideoEncoder (EXTEND — codec support, pixel format)
│   ├── audio_enc.rs        # AudioEncoder (EXTEND — codec support)
│   ├── muxer.rs            # Muxer (EXTEND — container support, &Path params)
│   ├── progress.rs         # EncodingProgress, progress callback type (NEW)
│   ├── validation.rs       # Input/output validation functions (NEW)
│   └── engine.rs           # EncoderEngine orchestrator (NEW)
├── tests/
│   ├── integration/
│   │   ├── encode_video_tests.rs    # End-to-end video encoding tests
│   │   ├── encode_audio_tests.rs    # End-to-end audio encoding tests
│   │   ├── mux_tests.rs             # Container muxing tests
│   │   ├── validation_tests.rs      # Validation logic tests
│   │   ├── engine_tests.rs          # EncoderEngine integration tests
│   │   ├── progress_tests.rs        # Progress reporting tests
│   │   └── golden_tests.rs          # Golden output comparison tests
│   └── common/
│       └── fixtures.rs              # Test frame/audio generators
└── benches/
    └── encode_benchmarks.rs         # Criterion benchmarks (NEW)
```

### 5.2 Dependency Graph

```
lib.rs
├── ffmpeg.rs          (standalone — no crate imports)
├── config.rs          (imports: codec.rs, container.rs)
├── codec.rs           (standalone — pure enums + mapping)
├── container.rs       (standalone — pure enums + mapping)
├── validation.rs      (imports: codec.rs, container.rs, ffmpeg.rs)
├── progress.rs        (standalone — pure types)
├── video.rs           (imports: ffmpeg.rs, codec.rs, config.rs, progress.rs)
├── audio_enc.rs       (imports: ffmpeg.rs, codec.rs, config.rs, progress.rs)
├── muxer.rs           (imports: ffmpeg.rs, container.rs, progress.rs)
├── encoding.rs        (imports: video.rs, audio_enc.rs, muxer.rs, config.rs)
└── engine.rs          (imports: encoding.rs, config.rs, validation.rs, progress.rs, ffmpeg.rs)
```

### 5.3 New Dependencies

```toml
[dependencies]
renderer-core = { path = "../renderer-core" }
tracing.workspace = true
which.workspace = true
tempfile.workspace = true
once_cell = "1"              # FFmpeg path caching
serde = { version = "1", features = ["derive"] }  # Probe output parsing
serde_json = "1"             # Probe output parsing

[dev-dependencies]
tempfile.workspace = true    # Test temp directories
criterion = { version = "0.5", features = ["html_reports"] }  # Benchmarks

[[bench]]
name = "encode_benchmarks"
harness = false
```

---

## 6. FFmpeg Operations

### 6.1 Video Encoding

#### H.264 (Current, Extend)

```bash
ffmpeg -f rawvideo -vcodec rawvideo -pix_fmt rgba -s {W}x{H} -r {FPS} -i pipe:0
       -c:v libx264 -preset {PRESET} -crf {CRF} -pix_fmt yuv420p
       -movflags +faststart
       -threads {THREADS}
       {OUTPUT}
```

**Flags**:
- `-movflags +faststart` — Moves moov atom to beginning for web streaming
- `-threads {N}` — Thread count (0 = auto, default)
- `-pix_fmt yuv420p` — Required for broad player compatibility

#### H.265 / HEVC

```bash
ffmpeg -f rawvideo -vcodec rawvideo -pix_fmt rgba -s {W}x{H} -r {FPS} -i pipe:0
       -c:v libx265 -preset {PRESET} -crf {CRF} -pix_fmt yuv420p
       -tag:v hvc1
       -movflags +faststart
       -threads {THREADS}
       {OUTPUT}
```

**Notes**:
- `-tag:v hvc1` — Required for Apple QuickTime/MOV compatibility
- HEVC CRF range: 0–51 (same as H.264, but quality is different per unit)
- Default CRF for HEVC: 28 (perceptually equivalent to H.264 CRF 23)

#### VP9

```bash
ffmpeg -f rawvideo -vcodec rawvideo -pix_fmt rgba -s {W}x{H} -r {FPS} -i pipe:0
       -c:v libvpx-vp9 -b:v 0 -crf {CRF} -pix_fmt yuv420p
       -row-mt 1
       -threads {THREADS}
       {OUTPUT}
```

**Notes**:
- `-b:v 0` — Required for CRF mode in VP9
- VP9 CRF range: 0–63 (default: 31)
- `-row-mt 1` — Enable row-level multithreading
- VP9 is native to WebM; works in MP4 but not universally supported

#### AV1

```bash
ffmpeg -f rawvideo -vcodec rawvideo -pix_fmt rgba -s {W}x{H} -r {FPS} -i pipe:0
       -c:v libsvtav1 -crf {CRF} -pix_fmt yuv420p
       -svtav1-params preset={SVT_PRESET}
       -movflags +faststart
       -threads {THREADS}
       {OUTPUT}
```

**Notes**:
- SVT-AV1 preset range: 0–13 (lower = slower, better quality)
- AV1 CRF range: 0–63 (default: 50)
- `-svtav1-params preset=` maps from the user-facing preset

### 6.2 Image Sequence Encoding

#### PNG Sequence

```bash
# Not used for encoding — PNG sequences are input to the compositor.
# The encoder receives RGBA frames via stdin.
```

#### Image Sequence to Video

```bash
ffmpeg -f rawvideo -vcodec rawvideo -pix_fmt rgba -s {W}x{H} -r {FPS} -i pipe:0
       -c:v libx264 -pix_fmt yuv420p -crf {CRF} -preset {PRESET}
       -movflags +faststart
       {OUTPUT}
```

This is the standard path. The compositor produces RGBA frames; the encoder receives them via stdin. There is no separate "image sequence" path — the rawvideo pipe IS the image sequence mechanism.

### 6.3 Audio Encoding

#### AAC (Current, Extend)

```bash
ffmpeg -f f32le -ar {RATE} -ac {CHANNELS} -i pipe:0
       -c:a aac -b:a {BITRATE}k
       {OUTPUT}
```

#### Opus

```bash
ffmpeg -f f32le -ar {RATE} -ac {CHANNELS} -i pipe:0
       -c:a libopus -b:a {BITRATE}k -vbr on
       {OUTPUT}
```

**Notes**:
- Opus requires WebM or MKV container (not MP4)
- `-vbr on` — Enable variable bitrate (default for Opus)
- Opus optimal bitrate: 64–256 kbps for speech/music

### 6.4 Audio Mux

```bash
# Standard A+V mux (stream copy, no re-encoding)
ffmpeg -i {VIDEO} -i {AUDIO} -c copy -shortest {OUTPUT}

# With faststart for MP4
ffmpeg -i {VIDEO} -i {AUDIO} -c copy -shortest -movflags +faststart {OUTPUT}
```

### 6.5 Container Formats

#### MP4

```bash
ffmpeg -i {VIDEO} -i {AUDIO} -c copy -shortest -movflags +faststart {OUTPUT}
```

**Requirements**: Video must be H.264 or H.265; Audio must be AAC.

#### MOV

```bash
ffmpeg -i {VIDEO} -i {AUDIO} -c copy -shortest {OUTPUT}
```

**Requirements**: Video must be H.264, H.265 (with `hvc1` tag), or ProRes; Audio must be AAC.

#### WebM

```bash
ffmpeg -i {VIDEO} -i {AUDIO} -c copy -shortest {OUTPUT}
```

**Requirements**: Video must be VP8 or VP9; Audio must be Vorbis or Opus.

#### GIF (Video-only, No Audio)

```bash
ffmpeg -i {VIDEO}
       -vf "fps={FPS},split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
       {OUTPUT}
```

**Notes**:
- GIF encoding requires a two-pass approach (palette generation + dithering)
- No audio support
- Significantly larger file size than video codecs
- Limited to 256 colors
- Used for social media preview clips

### 6.6 Metadata Embedding

```bash
# Title and comment metadata
ffmpeg -i {INPUT} -metadata title="{TITLE}" -metadata comment="{COMMENT}" -c copy {OUTPUT}
```

**Note**: Metadata embedding is an exporter concern, not an encoder concern. The encoder handles codec-level metadata (via container format). Custom metadata (title, description, chapters) belongs in the exporter.

### 6.7 Faststart

```bash
-movflags +faststart
```

**Applied to**: All MP4 and MOV outputs by default.

**Purpose**: Moves the moov atom to the beginning of the file, enabling progressive download and web streaming without downloading the entire file first.

### 6.8 CRF (Constant Rate Factor)

| Codec | CRF Range | Default | Quality Scale |
|-------|-----------|---------|---------------|
| H.264 | 0–51 | 23 | 0=lossless, 51=worst |
| H.265 | 0–51 | 28 | 0=lossless, 51=worst |
| VP9 | 0–63 | 31 | 0=lossless, 63=worst |
| AV1 | 0–63 | 50 | 0=lossless, 63=worst |

**Policy**: Use CRF by default. Bitrate mode available as override (§6.9).

### 6.9 Bitrate Mode

When bitrate mode is selected instead of CRF:

```bash
# H.264/H.265 with target bitrate
-c:v libx264 -b:v {BITRATE}k -maxrate {BITRATE}k -bufsize {BITRATE}k

# VP9 with target bitrate
-c:v libvpx-vp9 -b:v {BITRATE}k

# AV1 with target bitrate
-c:v libsvtav1 -b:v {BITRATE}k
```

**Two-pass encoding** (optional, for precise bitrate targeting):

```bash
# Pass 1
ffmpeg -f rawvideo ... -i pipe:0 -c:v libx264 -b:v {BITRATE}k -pass 1 -f null /dev/null

# Pass 2
ffmpeg -f rawvideo ... -i pipe:0 -c:v libx264 -b:v {BITRATE}k -pass 2 {OUTPUT}
```

**Note**: Two-pass encoding is deferred to a future phase. Single-pass CRF is the default. Bitrate mode without two-pass is available for non-critical paths.

### 6.10 Preset

| Preset | Speed | Quality | Use Case |
|--------|-------|---------|----------|
| `ultrafast` | Fastest | Lowest | Preview/draft |
| `superfast` | Very fast | Low | Quick preview |
| `veryfast` | Fast | Medium-low | Development |
| `faster` | Fast | Medium | General use |
| `fast` | Moderate | Medium-high | Balanced |
| `medium` | Default | High | **Default** |
| `slow` | Slow | Higher | Production |
| `slower` | Very slow | Very high | High quality |
| `veryslow` | Slowest | Highest | Archival |

**Codec mapping**:
- H.264/H.265: Maps directly to `-preset` flag
- VP9: Maps to `-cpu-used` (inverse: `ultrafast`→8, `veryslow`→0)
- AV1: Maps to SVT-AV1 `-preset` (inverse: `ultrafast`→12, `veryslow`→0)

### 6.11 Pixel Format

| Input | Output (H.264/H.265) | Output (VP9) | Output (AV1) |
|-------|----------------------|--------------|--------------|
| RGBA (pipe) | yuv420p | yuv420p | yuv420p |

**yuv420p** is the required output pixel format for broad compatibility:
- Required by H.264 Baseline/Main/High profiles
- Required by most hardware decoders
- Required for Apple QuickTime compatibility
- Required for web browser playback

### 6.12 Thread Count

```bash
-threads {N}
```

| Value | Behavior |
|-------|----------|
| 0 | Auto-detect (FFmpeg default) |
| 1 | Single-threaded (for determinism testing) |
| N | N threads |

**Default**: 0 (auto-detect).

**Override**: Configurable via `EncoderConfig::thread_count`.

### 6.13 Progress Reporting

FFmpeg outputs progress information to stderr in the format:

```
frame=  120 fps=60 q=28.0 size=    1024kB time=00:00:05.00 bitrate=1677.7kbits/s speed=2.5x
```

**Parsing strategy**:
1. Read stderr line by line during encoding
2. Parse `frame=` and `time=` fields
3. Map to `ProgressReport { stage: Encode, current: frame_count, total: expected_frames }`
4. Emit via `ipc::write_progress()` or callback

**Note**: Parsing FFmpeg stderr progress is a best-effort feature. If parsing fails, encoding continues without progress updates. Progress is informational, not critical.

### 6.14 Output Validation

```bash
# Probe the output file
ffprobe -v quiet -print_format json -show_format -show_streams {OUTPUT}
```

**Validated fields**:
- `streams[0].codec_name` matches expected video codec
- `streams[0].width` matches expected width
- `streams[0].height` matches expected height
- `streams[1].codec_name` matches expected audio codec (if audio present)
- `format.duration` within ±0.02s of expected duration
- `format.size` > 0

---

## 7. Error Model

### 7.1 RenderError Usage

All encoder errors use `RenderError` from `renderer-core`:

| Error Variant | Usage in Encoder |
|---------------|------------------|
| `Validation` | Invalid parameters (bad CRF, unsupported codec, mismatched dimensions, even dimension requirement) |
| `Asset` | Input file not found or unreadable |
| `Encode` | FFmpeg stdin pipe write failure, frame size mismatch, audio alignment error |
| `Ffmpeg` | FFmpeg process spawn failure, non-zero exit, stderr captured |
| `Io` | Temp file creation, output file stat, output validation file read |
| `Internal` | Unexpected state (e.g., encoder used after `finish()`) |

### 7.2 Failure Stages

Every error includes a `stage` string identifying the failure point:

| Stage String | Module | Meaning |
|---|---|---|
| `ffmpeg_discovery` | `ffmpeg.rs` | FFmpeg binary not found on PATH |
| `ffmpeg_exec` | `ffmpeg.rs` | FFmpeg subprocess returned non-zero exit |
| `ffmpeg_verify` | `ffmpeg.rs` | FFmpeg version check failed |
| `video_encode_spawn` | `video.rs` | Failed to spawn FFmpeg for video encoding |
| `video_encode` | `video.rs` | FFmpeg video encode failed (pipe write or exit) |
| `video_encode_wait` | `video.rs` | Failed to wait for FFmpeg video process |
| `audio_encode_spawn` | `audio_enc.rs` | Failed to spawn FFmpeg for audio encoding |
| `audio_encode` | `audio_enc.rs` | FFmpeg audio encode failed (pipe write or exit) |
| `audio_encode_wait` | `audio_enc.rs` | Failed to wait for FFmpeg audio process |
| `mux` | `muxer.rs` | Muxing failed |
| `encode_validate` | `validation.rs` | Pre-encode validation failed |
| `encode_output_validate` | `validation.rs` | Post-encode output validation failed |
| `encode_config` | `config.rs` | Configuration validation failed |

### 7.3 Validation

Pre-flight validation catches errors before spawning FFmpeg:

```rust
/// Validate encoding parameters before spawning FFmpeg.
pub fn validate_encoding_params(
    video_config: &VideoConfig,
    audio_config: Option<&AudioConfig>,
    container: &ContainerFormat,
) -> Result<(), RenderError>;
```

**Checks**:
- Width and height are even (H.264/H.265 requirement)
- Width and height are > 0
- FPS > 0
- CRF in valid range for codec
- Preset is valid for codec
- Codec is compatible with container
- Audio codec is compatible with container
- Bitrate > 0 (if bitrate mode)
- Sample rate > 0
- Channels > 0

### 7.4 Recovery

| Failure Stage | Recovery Strategy |
|---|---|
| `ffmpeg_discovery` | Return `RenderError::Ffmpeg` with actionable message: "FFmpeg not found. Install FFmpeg and add to PATH." |
| `video_encode_spawn` | Return `RenderError::Ffmpeg`; no retry (system configuration issue) |
| `video_encode` (pipe write) | Return `RenderError::Encode`; child process is terminated on drop |
| `video_encode` (non-zero exit) | Return `RenderError::Ffmpeg` with stderr diagnostics; no retry |
| `audio_encode_spawn` | Same as video_encode_spawn |
| `audio_encode` | Same as video_encode |
| `mux` (missing input) | Return `RenderError::Ffmpeg`; caller should ensure inputs exist |
| `encode_validate` | Return `RenderError::Validation`; caller corrects parameters |

### 7.5 Retry Policy

**No automatic retries.** FFmpeg encoding failures are deterministic — the same input with the same parameters will produce the same failure. Retrying wastes resources without changing the outcome.

**Exception**: Future support for transient I/O errors (disk full → free space → retry) is noted but not implemented in this phase.

---

## 8. Validation Rules

### 8.1 Input Validation

| Rule | Error Variant | Stage | Applies To |
|------|--------------|-------|------------|
| `width > 0` | `Validation` | `encode_validate` | Video encoding |
| `height > 0` | `Validation` | `encode_validate` | Video encoding |
| `width % 2 == 0` | `Validation` | `encode_validate` | H.264, H.265 |
| `height % 2 == 0` | `Validation` | `encode_validate` | H.264, H.265 |
| `fps > 0` | `Validation` | `encode_validate` | Video encoding |
| `crf <= max_crf(codec)` | `Validation` | `encode_validate` | All codecs |
| `preset` is valid name | `Validation` | `encode_validate` | All codecs |
| `bitrate > 0` | `Validation` | `encode_validate` | Bitrate mode |
| `sample_rate > 0` | `Validation` | `encode_validate` | Audio encoding |
| `channels > 0` | `Validation` | `encode_validate` | Audio encoding |
| `channels <= 8` | `Validation` | `encode_validate` | Audio encoding |
| `bitrate > 0` (audio) | `Validation` | `encode_validate` | Audio encoding |

### 8.2 Codec Validation

| Rule | Error Variant | Stage |
|------|--------------|-------|
| Video codec is one of: H264, H265, VP9, AV1 | `Validation` | `encode_validate` |
| Audio codec is one of: AAC, Opus | `Validation` | `encode_validate` |
| Pixel format is supported by codec | `Validation` | `encode_validate` |

### 8.3 Container Validation

| Rule | Error Variant | Stage |
|------|--------------|-------|
| Container format is one of: MP4, MOV, WebM, GIF | `Validation` | `encode_validate` |
| H.264 + MP4: OK | — | — |
| H.265 + MP4: OK | — | — |
| H.265 + MOV: OK (requires hvc1 tag) | — | — |
| VP9 + WebM: OK | — | — |
| VP9 + MP4: WARNING (limited support) | — | — |
| AV1 + MP4: OK (with mp4a.40.2f brand) | — | — |
| AV1 + WebM: OK | — | — |
| AAC + MP4: OK | — | — |
| AAC + MOV: OK | — | — |
| AAC + WebM: ERROR | `Validation` | `encode_validate` |
| Opus + MP4: ERROR | `Validation` | `encode_validate` |
| Opus + WebM: OK | — | — |
| Opus + MOV: ERROR | `Validation` | `encode_validate` |
| GIF: No audio allowed | `Validation` | `encode_validate` |

### 8.4 Resolution Validation

| Rule | Applies To |
|------|------------|
| Width must be > 0 | All video codecs |
| Height must be > 0 | All video codecs |
| Width must be even | H.264, H.265 (required by YCbCr 4:2:0) |
| Height must be even | H.264, H.265 (required by YCbCr 4:2:0) |
| VP9: Width must be divisible by 2 | VP9 (minimum) |
| AV1: Width must be divisible by 8 for best performance | AV1 (optimal, not required) |
| Maximum resolution: 7680×4320 (8K) | All codecs |

### 8.5 Frame Rate Validation

| Rule | Error |
|------|-------|
| `fps > 0` | Validation error |
| `fps <= 240` | Validation error (beyond standard range) |
| Common values: 23.976, 24, 25, 29.97, 30, 50, 59.94, 60 | Logged as info if outside common range |

### 8.6 Bitrate Validation

| Rule | Error |
|------|-------|
| Video bitrate > 0 kbps | Validation error |
| Video bitrate <= 100,000 kbps (100 Mbps) | Warning if exceeded |
| Audio bitrate > 0 kbps | Validation error |
| Audio bitrate <= 640 kbps | Validation error (AAC max) |

### 8.7 Output Validation

After encoding completes, validate the output file:

```rust
pub fn validate_output(
    output_path: &Path,
    expected: &OutputExpectation,
) -> Result<(), RenderError>;
```

| Check | Tolerance | Error |
|-------|-----------|-------|
| File exists | Exact | `Io` |
| File size > 0 | Exact | `Io` |
| Duration matches expected | ±0.02s | `Ffmpeg` |
| Video codec matches expected | Exact | `Ffmpeg` |
| Video resolution matches expected | Exact | `Ffmpeg` |
| Audio codec matches expected (if present) | Exact | `Ffmpeg` |
| Container format matches expected | Exact | `Ffmpeg` |

---

## 9. Test Strategy

### 9.1 Test Categories

| Category | Count Target | Description |
|----------|--------------|-------------|
| Unit Tests | 120+ | Each module's public API, config defaults, enum mappings |
| Integration Tests | 50+ | End-to-end FFmpeg encode/mux operations (requires FFmpeg) |
| Architecture Tests | 30+ | `no_unsafe`, `no_unwrap`, `no_println`, `no_todo`, `no_fixme` |
| Validation Tests | 25+ | Input validation, codec/container compatibility, edge cases |
| Golden Tests | 10+ | Output file comparison against known-good references |
| Stress Tests | 8+ | Large frame counts, high resolution, extended duration |
| Determinism Tests | 5+ | Same input → same output (bit-exact where possible) |
| Benchmark Suite | 8+ | Encoding throughput, mux speed, memory usage |
| **Total** | **≥256** | |

### 9.2 Test Fixtures

```rust
/// Generate a solid-color RGBA frame buffer.
pub fn generate_rgba_frame(
    width: u32,
    height: u32,
    color: [u8; 4],  // RGBA
) -> Vec<u8>;

/// Generate a gradient RGBA frame buffer.
pub fn generate_gradient_frame(
    width: u32,
    height: u32,
) -> Vec<u8>;

/// Generate silence PCM buffer.
pub fn generate_silence_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
) -> Vec<u8>;

/// Generate sine wave PCM buffer.
pub fn generate_sine_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    frequency: f64,
) -> Vec<u8>;

/// Create a temporary directory for test outputs.
pub fn create_test_dir() -> Result<tempfile::TempDir, RenderError>;

/// Check if FFmpeg is available (skip test if not).
pub fn require_ffmpeg() -> Result<(), RenderError>;
```

### 9.3 Test Matrix

| Module | Happy Path | Edge Cases | Error Paths | Architecture |
|--------|-----------|------------|-------------|--------------|
| `config.rs` | 8 | 4 | 3 | 4 |
| `codec.rs` | 10 | 3 | 2 | 4 |
| `container.rs` | 8 | 4 | 2 | 4 |
| `validation.rs` | 15 | 8 | 5 | 4 |
| `ffmpeg.rs` (existing) | 4 | 2 | 2 | 3 |
| `video.rs` (extended) | 12 | 6 | 4 | 3 |
| `audio_enc.rs` (extended) | 8 | 4 | 3 | 3 |
| `muxer.rs` (extended) | 10 | 6 | 4 | 3 |
| `encoding.rs` | 10 | 5 | 4 | 4 |
| `engine.rs` | 8 | 4 | 3 | 4 |
| `progress.rs` | 5 | 2 | 2 | 4 |
| `lib.rs` | 0 | 0 | 0 | 6 |
| **Total** | **98** | **48** | **34** | **46** |

### 9.4 Architecture Compliance Tests

Every module file must include:

```rust
#[cfg(test)]
mod tests {
    #[test]
    fn no_unsafe_in_production_code() { /* scan source */ }

    #[test]
    fn no_unwrap_in_production_code() { /* scan source line-by-line */ }

    #[test]
    fn no_println_in_production_code() { /* scan source line-by-line */ }

    #[test]
    fn no_fixme_in_production_code() { /* scan source */ }
}
```

The `lib.rs` architecture tests must scan ALL production source files (including new files: `config.rs`, `codec.rs`, `container.rs`, `encoding.rs`, `progress.rs`, `validation.rs`, `engine.rs`).

### 9.5 Golden Test Strategy

Golden tests compare encoder output against known-good reference files:

1. **Encode a fixed RGBA sequence** with deterministic parameters
2. **Probe the output** with `ffprobe` to extract metadata
3. **Compare metadata** against expected values (codec, resolution, duration, frame count)
4. **Compare file checksum** against stored golden hash

**Golden test fixtures**:
- `tests/fixtures/golden_h264_1s.mp4` — 1-second H.264, 320×240, 24fps, CRF 23
- `tests/fixtures/golden_h264_aac_1s.mp4` — 1-second H.264+AAC, 320×240, 24fps
- `tests/fixtures/golden_h265_1s.mp4` — 1-second H.265, 320×240, 24fps
- `tests/fixtures/golden_vp9_1s.webm` — 1-second VP9, 320×240, 24fps

---

## 10. Performance Targets

### 10.1 Encoding Throughput

| Metric | Target | Condition |
|--------|--------|-----------|
| H.264 encoding (1080p, CRF 23, medium) | ≥ 30 fps | Software encoding, modern CPU |
| H.265 encoding (1080p, CRF 28, medium) | ≥ 15 fps | Software encoding, modern CPU |
| VP9 encoding (1080p, CRF 31) | ≥ 10 fps | Software encoding, modern CPU |
| AV1 encoding (1080p, CRF 50) | ≥ 5 fps | Software encoding, modern CPU |
| AAC encoding (44100 Hz, stereo, 192k) | ≥ 100× realtime | Audio is trivial relative to video |

### 10.2 Mux Speed

| Metric | Target |
|--------|--------|
| MP4 mux (H.264+AAC, 60s file) | < 500ms |
| WebM mux (VP9+Opus, 60s file) | < 500ms |
| MOV mux (H.265+AAC, 60s file) | < 500ms |

### 10.3 Memory

| Metric | Target |
|--------|--------|
| Video encoder memory overhead | < 50 MB (excluding FFmpeg process) |
| Audio encoder memory overhead | < 10 MB |
| Peak FFmpeg process memory (1080p) | < 500 MB |
| Temporary storage per encode | < frame_count × frame_size (streaming, not buffered) |

### 10.4 Temporary Storage

| Metric | Target |
|--------|--------|
| Temp file usage during encode | 0 bytes (streaming via stdin pipe) |
| Temp file during mux | 0 bytes (stream copy) |
| Temp file for two-pass encode (future) | 1× output size |

### 10.5 Benchmark Goals

| Benchmark | Criterion Target |
|-----------|-----------------|
| `bench_encode_1s_h264_720p` | < 100ms |
| `bench_encode_1s_h264_1080p` | < 200ms |
| `bench_encode_1s_h265_1080p` | < 400ms |
| `bench_mux_mp4_60s` | < 500ms |
| `bench_mux_webm_60s` | < 500ms |
| `bench_validate_output` | < 100ms |
| `bench_ffprobe_parse` | < 50ms |
| `bench_config_creation` | < 1µs |

---

## 11. Production Hardening Plan

### 11.1 M1: Cleanup and Architecture Compliance

**Duration**: 1 day
**Goal**: Clean up existing code, ensure architecture compliance, fix known issues.

**Tasks**:
1. Add FFmpeg path caching to `ffmpeg.rs` using `once_cell::Lazy<Mutex<Option<PathBuf>>>`
2. Change `Muxer` method signatures from `&str` to `&Path`
3. Remove test artifact files from `renderer-encoder/` root (`.aac`, `.mp4` files)
4. Add `tempfile` as `dev-dependency` only (remove from `[dependencies]`)
5. Update `lib.rs` architecture tests to use dynamic file discovery instead of hardcoded list
6. Add `no_todo_in_production_code` and `no_fixme_in_production_code` to per-file tests
7. Ensure `cargo clippy --workspace` is clean
8. Ensure `cargo fmt --check` is clean

**Acceptance Criteria**:
- All 36 existing tests pass
- Architecture tests scan all production files
- No clippy warnings
- No fmt deviations
- No dead dependencies

### 11.2 M2: Multi-Codec Support and Validation

**Duration**: 2 days
**Goal**: Add codec/container enums, validation, and configuration.

**Tasks**:
1. Create `codec.rs` with `VideoCodec` and `AudioCodec` enums
2. Create `container.rs` with `ContainerFormat` enum
3. Create `config.rs` with `EncoderConfig`, `CodecConfig`, `ContainerConfig`
4. Create `validation.rs` with `validate_encoding_params()` and `validate_output()`
5. Extend `VideoConfig` with `codec`, `pixel_format`, `thread_count`, `movflags`
6. Extend `AudioConfig` with `codec`
7. Extend `video.rs` to support H.265, VP9, AV1 via codec flag mapping
8. Extend `audio_enc.rs` to support Opus via codec flag mapping
9. Extend `muxer.rs` to support MP4, MOV, WebM, GIF
10. Implement codec/container compatibility matrix
11. Add output validation via `ffprobe` parsing
12. Write unit tests for all new modules
13. Write validation tests for all codec/container combinations

**Acceptance Criteria**:
- All new modules have unit tests
- Codec/container validation catches invalid combinations
- Output validation verifies codec, resolution, duration
- Existing API consumers (if any) continue to work with defaults

### 11.3 M3: Integration Tests and Golden Outputs

**Duration**: 2 days
**Goal**: End-to-end FFmpeg encoding tests, golden output comparison.

**Tasks**:
1. Create test fixtures (generate reference RGBA frames and PCM audio)
2. Write integration tests for H.264 encoding (various resolutions, CRF values)
3. Write integration tests for H.265 encoding
4. Write integration tests for VP9 encoding
5. Write integration tests for AV1 encoding
6. Write integration tests for AAC encoding
7. Write integration tests for Opus encoding
8. Write integration tests for MP4 muxing
9. Write integration tests for WebM muxing
10. Write integration tests for MOV muxing
11. Write integration tests for GIF encoding
12. Create golden test outputs and checksums
13. Write golden comparison tests
14. Write `EncoderEngine` integration test (full pipeline: encode → mux → validate)

**Acceptance Criteria**:
- All integration tests pass on CI (FFmpeg installed)
- Tests gracefully skip when FFmpeg is unavailable
- Golden outputs are stable (deterministic parameters)
- All codec/container combinations tested

### 11.4 M4: Stress Testing and Performance

**Duration**: 1 day
**Goal**: Stress testing, determinism verification, performance benchmarking.

**Tasks**:
1. Write stress tests: large frame counts (10,000+ frames)
2. Write stress tests: high resolution (4K, 8K)
3. Write stress tests: extended duration (5+ minutes)
4. Write determinism tests: same input → same output (checksum comparison)
5. Write determinism tests: no random elements in encoding
6. Set up Criterion benchmarks for encoding throughput
7. Set up Criterion benchmarks for mux speed
8. Set up Criterion benchmarks for probe/validate speed
9. Profile memory usage during encoding
10. Identify and document performance bottlenecks

**Acceptance Criteria**:
- Stress tests pass without OOM or timeout
- Determinism tests verify checksum stability
- Benchmark baselines established
- Performance meets targets in §10

### 11.5 M5: Production Hardening and API Freeze

**Duration**: 1 day
**Goal**: Final production hardening, API freeze, documentation.

**Tasks**:
1. Create `encoding.rs` high-level encode orchestrator
2. Create `engine.rs` `EncoderEngine` with lifecycle management
3. Create `progress.rs` progress reporting types and callback integration
4. Wire progress reporting into encoding pipeline
5. Add FFmpeg stderr progress parsing (best-effort)
6. Add timeout support for FFmpeg subprocesses (configurable, default 300s)
7. Add comprehensive error messages with actionable guidance
8. Update `lib.rs` module documentation with usage examples
9. Update `README.md` with API overview and examples
10. Final API review — freeze public API surface
11. Run full test suite: `cargo test --workspace`
12. Run clippy: `cargo clippy --workspace`
13. Run fmt: `cargo fmt --check`

**Acceptance Criteria**:
- All tests pass (target: ≥256 encoder tests)
- All architecture compliance tests pass
- No `unsafe`, `unwrap()`, `println!`, `TODO`, `FIXME` in production code
- Public API is frozen and documented
- Progress reporting works via IPC
- Documentation is complete

---

## 12. Documentation Updates

The following documentation files require updates after implementation:

| File | Update Required |
|------|----------------|
| `renderer/crates/renderer-encoder/README.md` | Rewrite with full API overview, codec/container support matrix, usage examples |
| `renderer/crates/renderer-encoder/src/lib.rs` | Module-level documentation with architecture diagram and usage examples |
| `ARCHITECTURE.md` | Update FFmpeg Engine (Module #17) section with new capabilities |
| `MODULES.md` | Update FFmpeg Engine module specification with new API, codec support, validation |
| `CHANGELOG.md` | Add TASK-029 entry with all changes |
| `docs/adr/ADR-004-media-backend.md` | Add reference to TASK-029 as implementation validation |
| `renderer/crates/renderer-cli/src/main.rs` | Replace encode/mux placeholder stubs with real encoder calls |
| `tasks/TASK_QUEUE.md` | Mark TASK-029 as complete |

---

## 13. Risks

### 13.1 Architecture Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| New modules increase crate complexity | Medium | High | Strict module boundaries; each module has single responsibility |
| `engine.rs` may become a "god module" | High | Medium | Keep `engine.rs` as thin orchestrator; delegate to sub-modules |
| FFmpeg path caching introduces shared mutable state | Low | Low | Use `once_cell::Lazy<Mutex>` — already proven in `renderer-audio` |

### 13.2 Performance Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| AV1 encoding is very slow on software | Medium | High | Document as expected; hardware acceleration deferred |
| Progress parsing adds overhead to stderr reading | Low | Medium | Parse only progress lines; skip non-progress output |
| Multi-codec support increases FFmpeg spawn overhead | Low | Low | Single subprocess per encode; no additional spawns |

### 13.3 Compatibility Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| FFmpeg version differences affect codec availability | High | Medium | Version detection in `verify_ffmpeg()`; feature flags per codec |
| VP9 in MP4 has limited player support | Medium | Low | Validation warns; documentation notes limitation |
| AV1 encoder (libsvtav1) may not be compiled in all FFmpeg builds | Medium | Medium | Feature detection via `ffmpeg -encoders | grep av1` |

### 13.4 Pipeline Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Encoder changes break CLI integration | High | Low | API is additive; existing methods unchanged |
| Compositor output format changes (e.g., YUV instead of RGBA) | Medium | Low | Encoder accepts RGBA only; YUV support requires new input path |
| Audio engine output format changes | Medium | Low | Encoder accepts f32le PCM only; format negotiation at pipeline level |

### 13.5 Future Maintenance

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| New FFmpeg codecs require encoder updates | Medium | High | Enum-based codec system; adding new codecs is additive |
| Container format changes (e.g., new MP4 brands) | Low | Low | Container flags are configurable |
| Two-pass encoding complexity | Medium | Medium | Deferred to future phase; CRF default is sufficient |

---

## 14. Acceptance Criteria

### 14.1 Functional Requirements

| Requirement | Acceptance Test |
|-------------|-----------------|
| H.264 video encoding | Encode RGBA → H.264 MP4, verify with ffprobe |
| H.265 video encoding | Encode RGBA → H.265 MP4/MOV, verify with ffprobe |
| VP9 video encoding | Encode RGBA → VP9 WebM, verify with ffprobe |
| AV1 video encoding | Encode RGBA → AV1 MP4, verify with ffprobe |
| AAC audio encoding | Encode PCM → AAC, verify with ffprobe |
| Opus audio encoding | Encode PCM → Opus WebM, verify with ffprobe |
| MP4 muxing | Mux H.264+AAC → MP4, verify streams |
| MOV muxing | Mux H.265+AAC → MOV, verify streams |
| WebM muxing | Mux VP9+Opus → WebM, verify streams |
| GIF encoding | Encode RGBA → GIF, verify output |
| Codec validation | Reject VP9+AAC in MP4 before spawning FFmpeg |
| Container validation | Reject Opus in MP4 before spawning FFmpeg |
| Resolution validation | Reject odd dimensions for H.264/H.265 |
| Output validation | Probe output file, verify codec/resolution/duration |
| Faststart | MP4 output has moov atom at beginning |

### 14.2 Non-Functional Requirements

| Requirement | Target |
|-------------|--------|
| Test count | ≥256 tests |
| Architecture compliance | 0 violations (unsafe, unwrap, println, TODO, FIXME) |
| Clippy | 0 warnings |
| Formatting | `cargo fmt --check` clean |
| No C++ FFI | All operations via `std::process::Command` |
| Determinism | Same input → same output (checksum-stable) |
| Memory | < 50 MB encoder overhead |
| Progress reporting | Emit ProgressReport during encoding |

### 14.3 Quality Gates

- [ ] `cargo build --workspace` succeeds
- [ ] `cargo test --workspace` passes (≥256 encoder tests)
- [ ] `cargo clippy --workspace` clean
- [ ] `cargo fmt --check` clean
- [ ] No `unsafe` in production code
- [ ] No `.unwrap()` in production code
- [ ] No `println!` in production code
- [ ] No `TODO`/`FIXME` in production code
- [ ] All FFmpeg operations use subprocess (no FFI)
- [ ] Error messages include stage and context
- [ ] Documentation examples compile
- [ ] Golden tests pass
- [ ] Stress tests pass (10K+ frames, 4K resolution)
- [ ] Benchmarks meet targets (§10)

### 14.4 Architecture Compliance

- [ ] ADR-004 fully followed (subprocess only, no C++ FFI)
- [ ] Module boundaries respected (no circular dependencies)
- [ ] `RenderError` used consistently with stage strings
- [ ] No shared mutable state (except `once_cell` path cache)
- [ ] Encoder does not import from `renderer-exporter`
- [ ] Exporter does not import from `renderer-encoder` (except shared types)
- [ ] All new modules have architecture compliance tests

### 14.5 Definition of Done

The TASK-029 implementation is complete when:

1. **All milestones (M1–M5) are complete** and verified
2. **All acceptance criteria in §14.1–§14.4 are satisfied**
3. **The full test suite passes** on CI (Windows, macOS, Linux)
4. **The public API is frozen** and documented in `README.md`
5. **The CLI integration** in `renderer-cli/src/main.rs` is wired (replace placeholder stubs)
6. **CHANGELOG.md** is updated with all changes
7. **Architecture review** confirms compliance with ADR-004 and MODULES.md

---

## References

- ADR-004: FFmpeg Subprocess as Canonical Media Backend
- TASK-028: Audio Engine Engineering Specification (template reference)
- Existing: `renderer-encoder/src/lib.rs` (107 lines, 6 arch tests)
- Existing: `renderer-encoder/src/ffmpeg.rs` (225 lines, 7 tests)
- Existing: `renderer-encoder/src/video.rs` (412 lines, 9 tests)
- Existing: `renderer-encoder/src/audio_enc.rs` (342 lines, 8 tests)
- Existing: `renderer-encoder/src/muxer.rs` (233 lines, 6 tests)
- Existing: `renderer-core/src/error.rs` (RenderError)
- Existing: `renderer-core/src/progress.rs` (ProgressReport, Stage)
- Existing: `renderer-exporter/src/verify.rs` (OutputInfo, probe_with_ffmpeg)
- Existing: `renderer-cli/src/main.rs` (placeholder encode/mux stubs at lines 244–257)
- MODULES.md: FFmpeg Engine (Module #17) and Exporter (Module #18) specifications
- ARCHITECTURE.md: System architecture and module communication patterns

---

**Document Version**: 1.0
**Created**: 2026-07-28
**Status**: Phase 2 Specification
**Architecture Compliance**: ADR-004 verified
