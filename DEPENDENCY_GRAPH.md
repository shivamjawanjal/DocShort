# DocShort AI — Dependency Graph

**Version 1.2**
**Date:** 2026-07-27
**Changes:** ADR-004 — FFmpeg subprocess replaces C++ FFI as canonical media backend

---

## 1. Legend

```
A ──► B     = A depends on B (B must exist/init before A)
A ──► B     = A calls B at runtime
A ══► B     = Cross-language boundary (A spawns subprocess B)
A ⇢ B       = Plugin hook (A fires hook that B may handle)
```

---

## 2. Complete Dependency Graph

```
                                                     ┌────────────┐
                                                     │   Config   │
                                                     │  (Python)  │
                                                     └─────┬──────┘
                                                           │
            ┌──────────────────────────────────────────────┼──────────────────────────────┐
            │                                              │                              │
            ▼                                              ▼                              ▼
     ┌──────────┐                                   ┌────────────┐               ┌──────────────┐
     │   CLI    │                                   │   Cache    │               │   Logging    │
     │ (Python) │                                   │  (Python)  │               │  (Python)    │
     └────┬─────┘                                   └────────────┘               └──────────────┘
          │                                                                                   ▲
          ▼                                                                                   │
     ┌────────────┐                                                                     ┌───────────┐
     │  Project   │                                                                     │  Plugin   │
     │  Manager   │                                                                     │  Manager  │
     │  (Python)  │                                                                     │  (Python) │
     └─────┬──────┘                                                                     └─────┬─────┘
           │                                                                               │
           ▼                                                                               ▼
     ┌────────────────┐                                                            ┌──────────────┐
     │  Workflow      │───────────────────────────────────────────────────────────►│   AITL       │
     │  Engine        │                                                            │   Validator  │
     │  (Python)      │                                                            │  (Python)    │
     └─────┬──────────┘                                                            └──────────────┘
          │                                                                              ▲
          │                                                                              │
          │                              ┌───────────────────────────────────────────────┘
          │                              │
          ▼                              ▼
    ┌─────────────┐              ┌──────────────┐
    │  Template   │              │  AI Director │
    │  Manager    │              │  (Python)    │
    │  (Python)   │              └──────┬───────┘
    └─────────────┘                     │
                                        │
                     ┌──────────────────┼──────────────────┐
                     │                  │                  │
                     ▼                  ▼                  ▼
              ┌────────────┐    ┌──────────────┐   ┌──────────────┐
              │  Script    │    │    Scene     │   │  Narration   │
              │  Generator │    │   Planner    │   │    Gen       │
              │  (Python)  │    │  (Python)    │   │  (Python)    │
              └──────┬─────┘    └──────┬───────┘   └──────┬───────┘
                     │                 │                   │
                     └─────────────────┼───────────────────┘
                                       │
                                       ▼
                                 ┌────────────┐
                                 │   Asset    │
                                 │  Manager   │
                                 │  (Python)  │
                                 └──────┬─────┘
                                        │
                                        ▼
                                 ┌──────────────┐
                                 │   Timeline   │
                                 │  Generator   │
                                 │  (Python)    │
                                 └──────┬───────┘
                                        │
                                        ▼
                                 ┌──────────────┐
                                 │   Timeline   │
                                 │   Engine     │
                                 │  (Python)    │
                                 └──────┬───────┘
                                        │
                                        ▼
                                  ╔═══════════════════════════════════════════════╗
                                  ║  Rust Renderer (subprocess)
                                  ║  ┌──────────────────────────────────────┐
                                  ║  │           Renderer                   │
                                  ║  │           (Rust)                     │
                                  ║  └──┬───────┬───────┬───────┬───────────┘
                                  ║     │       │       │       │
                                  ║     ▼       ▼       ▼       ▼
                                  ║  ┌────┐ ┌────┐ ┌────┐ ┌──────┐
                                  ║  │ Mo-│ │Cam-│ │ Ef-│ │Subti-│
                                  ║  │tion│ │era │ │fect│ │ tle  │
                                  ║  └────┘ └────┘ └────┘ └──────┘
                                  ║     │       │       │
                                  ║     ▼       ▼       ▼
                                  ║  ┌──────────────────────┐     ══════════════╗
                                  ║  │       Exporter       │                  ║
                                  ║  │       (Rust)         │                  ║
                                  ║  └──────────────────────┘                  ║
                                  ╚════════════════════════════════════════════╝
                                                                               ║
                                    ═══════════════════════════════════════════╝
                                    ║  FFmpeg subprocess (stdin/stdout pipes)
                                    ║  ┌──────────────────┐  ┌────────────────┐
                                    ║  │  renderer-audio   │  │renderer-encoder│
                                    ║  │  (Rust)           │  │  (Rust)        │
                                    ║  │                   │  │                │
                                    ║  │  ┌──────────────┐│  │ ┌────────────┐ │
                                    ║  │  │ AudioMixer   ││  │ │VideoEncoder│ │
                                    ║  │  ├──────────────┤│  │ ├────────────┤ │
                                    ║  │  │ ffmpeg.rs    ││  │ │AudioEncoder│ │
                                    ║  │  └──────────────┘│  │ ├────────────┤ │
                                    ║  └──────────────────┘  │ │   Muxer    │ │
                                    ║                         │ └────────────┘ │
                                    ║                         └────────────────┘
                                    ╚═══════════════════════════════════════════
                                              │
                                              ▼
                                    ┌──────────────────┐
                                    │     FFmpeg       │
                                    │  (external bin)  │
                                    └──────────────────┘
```

---

## 3. Init Order (Topological Sort)

Modules must be initialized in this order:

| Order | Module | Language | Init Reason |
|---|---|---|---|
| 1 | Configuration | Python | No dependencies; all others need it |
| 2 | Logging | Python | Depends only on Config |
| 3 | Cache | Python | Depends only on Config |
| 4 | Project Manager | Python | Depends only on Config |
| 5 | AITL Validator | Python | Self-contained (schema only) |
| 6 | Template Manager | Python | Depends on Config |
| 7 | Plugin Manager | Python | Depends on Config |
| 8 | AI Director | Python | Depends on Config, Cache |
| 9 | Workflow Engine | Python | Depends on Config, Validator, Plugin Manager |
| 10 | Asset Manager | Python | Depends on Config, Cache, AI Director |
| 11 | Timeline Engine | Python | Depends on Config, Project Manager, Asset Manager |
| 12 | Timeline Generator | Python | Depends on Timeline Engine, Asset Manager, Config, Logging |
| 13 | CLI | Python | Depends on Config, Project Manager, Workflow Engine |

Pipeline stages execute in this order (managed by Workflow Engine):

| Order | Stage | Module | Language |
|---|---|---|---|
| 1 | Script Generation | Script Generator | Python |
| 2 | Scene Planning | Scene Planner | Python |
| 3 | Narration Generation | Narration Gen / TTS | Python |
| 4 | Asset Selection | Asset Manager | Python |
| 5 | Timeline Generation | Timeline Generator | Python |
| 6 | Validation (pre-render) | AITL Validator | Python |
| 7 | Render | Renderer | Rust |

---

## 4. Module Dependency Table

### Python Modules (Layer 1–3)

| Module | Depends On | Used By |
|---|---|---|
| CLI | Config, Project Manager, Workflow Engine | (none — entry point) |
| Configuration | (none) | All Python modules |
| Project Manager | Config | CLI, Workflow Engine |
| Logging | Config | All Python modules |
| Cache | Config | AI Director, Asset Manager |
| Workflow Engine | Config, AITL Validator, Plugin Manager | CLI |
| Plugin Manager | Config | Workflow Engine |
| Template Manager | Config | Workflow Engine (via stages) |
| AITL Validator | (none) | All stages, Workflow Engine, Renderer (via CLI) |
| AI Director | Config, Cache | Script Gen, Scene Planner, Asset Manager |
| Script Generator | AI Director, AITL Validator | Workflow Engine |
| Scene Planner | AI Director, AITL Validator | Workflow Engine |
| Asset Manager | Config, Cache, AI Director | Workflow Engine, Timeline Generator |
| Timeline Engine | Config, Project Manager, Asset Manager | Timeline Generator, CLI |
| Timeline Generator | Timeline Engine, Asset Manager, Config, Logging | Workflow Engine |

### Rust Modules (Layer 4)

| Module | Depends On | Used By |
|---|---|---|
| Renderer | Motion, Camera, Effects, Subtitle, Exporter, Audio Engine (Rust), FFmpeg Engine (Rust) | (none — CLI entry point) |
| Motion Engine | (none) | Renderer |
| Camera Engine | Effects Engine | Renderer |
| Effects Engine | (none) | Camera Engine, Renderer |
| Subtitle Engine | (none) | Renderer |
| Audio Engine (`renderer-audio`) | FFmpeg subprocess | Renderer, Exporter |
| FFmpeg Engine (`renderer-encoder`) | FFmpeg subprocess | Renderer, Exporter |
| Exporter | FFmpeg Engine (`renderer-encoder`), Audio Engine (`renderer-audio`) | Renderer |

### C++ Modules (Layer 4) — Preserved Stubs

> **Note:** These directories contain stub code only. They are preserved as potential
> future reference implementations but are NOT used in the current architecture.
> See [ADR-004](docs/adr/ADR-004-media-backend.md).

| Module | Status | Used By |
|---|---|---|
| Audio Engine (`audio-engine/`) | Stub only — no real FFmpeg calls | (none) |
| FFmpeg Engine (`ffmpeg-engine/`) | Stub only — no real FFmpeg calls | (none) |

---

## 5. Compile-Time Dependencies

### Python

```
pyproject.toml dependencies (direct):
  ├── httpx              ← HTTP client for API calls
  ├── pydantic           ← Config validation
  ├── pyyaml             ← YAML config loading
  └── (optional) openai  ← GPT model support (future)

Dev dependencies:
  ├── pytest
  ├── pytest-asyncio
  └── pytest-cov
```

### Rust (renderer/Cargo.toml)

```
renderer/
  Cargo.toml dependencies:
    ├── serde / serde_json        ← AITL JSON parsing
    ├── clap                      ← CLI argument parsing
    ├── rayon                     ← Thread pool for pixel ops
    ├── image                     ← Image loading and basic transforms
    ├── ab_glyph                  ← Font rasterization for captions
    ├── which                     ← FFmpeg binary discovery on PATH
    ├── once_cell                 ← Cached FFmpeg path (lazy static)
    ├── tempfile                  ← Temp files for FFmpeg pipe operations
    └── walkdir                   ← Asset directory walking (future)
```

### FFmpeg (External Binary)

```
FFmpeg must be installed on the system PATH.
Required: ffmpeg binary (any recent version, 5.x+ recommended)
No FFmpeg development headers or libraries are required.
No C++ compiler is required for development.

Optional FFmpeg features (auto-detected at runtime):
  ├── libx264      — H.264 video encoding (required)
  ├── libfdk_aac   — AAC audio encoding (preferred, falls back to native aac)
  └── libsvtav1    — AV1 encoding (future use)
```

### C++ (Preserved Stubs — Not Built by Default)

```
audio-engine/CMakeLists.txt:
  ├── AUDIO_ENGINE_SOURCES:     audio_engine.cpp, mixer.cpp, ducking.cpp, decoder.cpp, encoder.cpp
  └── LINK_LIBRARIES:           FFmpeg::libavcodec, FFmpeg::libavformat, FFmpeg::libavutil

ffmpeg-engine/CMakeLists.txt:
  ├── FFMPEG_ENGINE_SOURCES:    ffmpeg_engine.cpp, transcoder.cpp, hwaccel.cpp, muxer.cpp
  └── LINK_LIBRARIES:           FFmpeg::libavcodec, FFmpeg::libavformat, FFmpeg::libavutil, FFmpeg::libswscale

Note: These CMakeLists.txt files exist for reference but are not built by the
standard `cargo build`. The C++ code is stub-only and unused. See ADR-004.
```

---

## 6. Runtime Call Graph (Rendering Hot Path)

The critical rendering path for a single frame:

```
Renderer::render_scene(scene)
  │
  ├── resolve_assets(scene) ──► AssetCache::get()
  │
  ├── for each video track:
  │   ├── compute_frame_transform(motion, frame, total) ──► Motion Engine
  │   └── apply_motion(image, transform, size)              ──► Motion Engine
  │
  ├── composite_frame(layers, size)                          ──► Camera Engine
  │   ├── apply_transform(pixels, transform)                 ──► [internal]
  │   └── blend(a, b, mode)                                 ──► [internal]
  │       └── apply_effect(pixels, effect, size)             ──► Effects Engine
  │           ├── gaussian_blur(src, radius, size)            ──► [internal]
  │           ├── color_grade(src, params)                   ──► [internal]
  │           ├── drop_shadow(src, params, size)             ──► [internal]
  │           └── chroma_key(src, key, params, size)         ──► [internal]
  │
  ├── for each caption track:
  │   └── render_caption(frame, caption, frame_index)        ──► Subtitle Engine
  │
  └── exporter.write_frame(frame)
        └── video_encoder.write_frame(rgba)                  ══► FFmpeg subprocess
        └── video_encoder.finish()                           ══► FFmpeg subprocess
```

Interleaved Audio/Video rendering path (per frame):

```
Renderer::render_frame(scene, frame_idx)
  │
  ├── [Video compositing and caption overlay as above...]
  ├── video_encoder.write_frame(rgba)                               ══► FFmpeg subprocess
  │
  ├── audio_mixer.mix_audio(tracks, format)                         ══► FFmpeg subprocess
  │   ├── audio_mixer.apply_ducking(music, narration, format, ...)  ══► FFmpeg subprocess
  │   └── audio_mixer.apply_fade(pcm, format, in, out)             ══► FFmpeg subprocess
  │
  └── audio_encoder.write_audio(pcm)                                ══► FFmpeg subprocess
      └── audio_encoder.finish()                                    ══► FFmpeg subprocess
```

---

## 7. Cross-Language Boundaries

### Rust → FFmpeg (Subprocess via stdin/stdout)

All media operations (audio decode/mix/duck/fade, video encode, audio encode, mux) are performed by spawning FFmpeg as a subprocess. Data is piped through stdin/stdout as raw bytes.

**Discovery:** `which::which("ffmpeg")` with cached path (via `once_cell::Lazy<Mutex<Option<PathBuf>>>`)

**Data formats:**
- Audio PCM: `f32le` (32-bit float, little-endian), 44100 Hz, stereo
- Video frames: `rawvideo` RGBA, piped to stdin
- Encoded output: H.264 video (libx264), AAC audio

**Error handling:** All FFmpeg failures produce `RenderError::Ffmpeg { message, stage, exit_code }`

**Architecture compliance:** All Rust code in `renderer-audio` and `renderer-encoder` crates is tested for:
- No `unsafe` in production code
- No `unwrap()` in production code
- No `println!` in production code
- No `FIXME` in production code

### Python → Rust (Subprocess CLI)

The only Python-to-Rust boundary is spawning the renderer:

```python
# Python side
subprocess.run([
    "renderer",
    "--input", final_aitl_path,
    "--output", output_mp4_path
], check=True, capture_output=True)
```

```bash
# Rust side (CLI interface)
renderer --input <path> --output <path>
```

---

## 8. Cohesion & Coupling Notes

### High Cohesion (Good)

| Module | Cohesion Rationale |
|---|---|
| Motion Engine | All functions transform pixel buffers using motion algorithms |
| Effects Engine | All functions apply visual effects to pixel buffers |
| Audio Engine | All functions decode, mix, and process audio |
| AITL Validator | All functions validate AITL documents |

### Low Coupling (Good)

| Boundary | Coupling Method |
|---|---|
| Python ↔ Rust | Filesystem (AITL JSON file). Zero coupling at code level. |
| Rust ↔ FFmpeg | Subprocess (stdin/stdout pipes). Zero coupling at code level. |
| Python ↔ Python | In-process function calls. Single AITL dict passed. |

### Potential Coupling Concerns

| Concern | Mitigation |
|---|---|
| Camera Engine depends on Effects Engine | Interface is generic `apply_effect(pixels, effect) → pixels` — no shared state |
| Exporter depends on both media engines | Wrapped behind `VideoEncoder`, `AudioEncoder`, and `Muxer` traits — swappable |
| AI Director used by 3 stages | Director is a stateless orchestrator — each call is independent |

---

## 9. Plugin Hook Points in Dependency Context

```
before_pipeline
    ├── Fires before any stage runs
    ├── Context: Config, topic, duration, tone
    └── Plugins may: modify config, inject initial AITL fields

after_script_generation
    ├── Fires after Script Generator produces AITL
    ├── Context: AITL (scenes only)
    └── Plugins may: add custom scenes, modify narration text

after_asset_selection
    ├── Fires after Asset Manager resolves assets
    ├── Context: AITL (with assets)
    └── Plugins may: add custom assets, replace selected images

before_render
    ├── Fires before Rust renderer is invoked
    ├── Context: Final AITL (complete)
    └── Plugins may: add extensions, modify render config

after_render
    ├── Fires after MP4 is produced
    ├── Context: Output path, render report
    └── Plugins may: post-process MP4, upload to cloud
```
