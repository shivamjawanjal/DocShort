# DocShort AI — Dependency Graph

**Version 1.0**
**Date:** 2026-07-12

---

## 1. Legend

```
A ──► B     = A depends on B (B must exist/init before A)
A ──► B     = A calls B at runtime
A ══► B     = Cross-language boundary (A spawns / FFI calls B)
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
            ┌─────────────────────────────────────────────┼──────────────────────────────┐
            │                                             │                              │
            ▼                                             ▼                              ▼
     ┌──────────┐                                  ┌────────────┐               ┌──────────────┐
     │   CLI    │                                  │   Cache    │               │   Logging    │
     │ (Python) │                                  │  (Python)  │               │  (Python)    │
     └────┬─────┘                                  └────────────┘               └──────────────┘
          │                                                                             ▲
          ▼                                                                             │
     ┌────────────┐                                                              ┌───────────┐
     │  Project   │                                                              │  Plugin   │
     │  Manager   │                                                              │  Manager  │
     │  (Python)  │                                                              │  (Python) │
     └─────┬──────┘                                                              └─────┬─────┘
           │                                                                            │
           ▼                                                                            ▼
     ┌────────────────┐                                                         ┌──────────────┐
     │  Workflow      │────────────────────────────────────────────────────────►│   AITL       │
     │  Engine        │                                                         │   Validator  │
     │  (Python)      │                                                         │  (Python)    │
     └─────┬──────────┘                                                         └──────────────┘
           │                                                                           ▲
           │                                                                           │
           │                              ┌────────────────────────────────────────────┘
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
                                  ┌──────────────┐      ═══════════════════════════╗
                                  │   AITL       │                                ║
                                  │  Validator   │                                ║
                                  │  (Python)    │                                ║
                                  └──────┬───────┘                                ║
                                         │                                        ║
                                         │ (writes final .aitl.json to disk)      ║
                                         ▼                                        ║
                                  ╔═══════════════════════════════════════════════╝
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
                                    ║  C++ (FFI via .so/.dll)
                                    ║  ┌──────────────────┐  ┌────────────────┐
                                    ║  │   Audio Engine    │  │  FFmpeg Engine │
                                    ║  │     (C++)        │  │    (C++)       │
                                    ║  │                  │  │                │
                                    ║  │  ┌──────────────┐│  │ ┌────────────┐ │
                                    ║  │  │    Mixer     ││  │ │  Encoder   │ │
                                    ║  │  ├──────────────┤│  │ ├────────────┤ │
                                    ║  │  │   Ducking    ││  │ │  Muxer     │ │
                                    ║  │  ├──────────────┤│  │ ├────────────┤ │
                                    ║  │  │   Fade       ││  │ │ HWAccel    │ │
                                    ║  │  └──────────────┘│  │ └────────────┘ │
                                    ║  └──────────────────┘  └────────────────┘
                                    ╚═══════════════════════════════════════════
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
| 10 | Timeline Engine | Python | Depends on Config, Project Manager, Asset Manager |
| 11 | CLI | Python | Depends on Config, Project Manager, Workflow Engine |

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
| Asset Manager | Config, Cache, AI Director | Workflow Engine |
| Timeline Engine | Config, Project Manager, Asset Manager | Timeline Generator, CLI |
| Timeline Generator | AITL Validator, Config, Timeline Engine | Workflow Engine |

### Rust Modules (Layer 4)

| Module | Depends On | Used By |
|---|---|---|
| Renderer | Motion, Camera, Effects, Subtitle, Exporter, Audio Engine (C++), FFmpeg Engine (C++) | (none — CLI entry point) |
| Motion Engine | (none) | Renderer |
| Camera Engine | Effects Engine | Renderer |
| Effects Engine | (none) | Camera Engine, Renderer |
| Subtitle Engine | (none) | Renderer |
| Exporter | FFmpeg Engine (C++), Audio Engine (C++) | Renderer |

### C++ Modules (Layer 4)

| Module | Depends On | Used By |
|---|---|---|
| Audio Engine | FFmpeg Engine (for decode/encode) | Renderer (via FFI), Exporter (via FFI) |
| FFmpeg Engine | external: FFmpeg libavcodec, libavformat, libavutil, libswscale | Audio Engine, Exporter |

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
    ├── libc                      ← FFI support (dlopen, etc.)
    └── walkdir                   ← Asset directory walking (future)

  [build-dependencies]
    └── cc                        ← C++ compilation via build.rs
```

### C++

```
audio-engine/CMakeLists.txt:
  ├── AUDIO_ENGINE_SOURCES:     audio_engine.cpp, mixer.cpp, ducking.cpp, decoder.cpp, encoder.cpp
  └── LINK_LIBRARIES:           FFmpeg::libavcodec, FFmpeg::libavformat, FFmpeg::libavutil

ffmpeg-engine/CMakeLists.txt:
  ├── FFMPEG_ENGINE_SOURCES:    ffmpeg_engine.cpp, transcoder.cpp, hwaccel.cpp, muxer.cpp
  └── LINK_LIBRARIES:           FFmpeg::libavcodec, FFmpeg::libavformat, FFmpeg::libavutil, FFmpeg::libswscale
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
        └── video_encoder_send_frame(enc, rgba, pts)         ══► C++ FFmpeg Engine
        └── video_encoder_receive_packet(enc, buf, size, pts) ══► C++ FFmpeg Engine
```

Interleaved Audio/Video rendering path (per frame):

```
Renderer::render_frame(scene, frame_idx)
  │
  ├── [Video compositing and caption overlay as above...]
  ├── video_encoder_send_frame(enc, rgba, pts)                        ══► C++ FFmpeg Engine
  ├── video_encoder_receive_packet(enc, out_packet, max_sz, &sz, pts) ══► C++ FFmpeg Engine
  │
  ├── audio_engine_mix_and_duck_span(tracks, start_sample, samples)   ══► C++ Audio Engine
  │   ├── audio_engine_duck(target, target_cap, ..., sidechain, ...)  ══► C++ Audio Engine
  │   ├── audio_engine_fade(buffer, buffer_cap, ...)                  ══► C++ Audio Engine
  │   └── audio_engine_mix(engine, buffers, gains, ..., out_mixed)    ══► C++ Audio Engine
  │
  └── audio_encoder_send_samples(enc, out_mixed, samples)             ══► C++ FFmpeg Engine
      └── audio_encoder_receive_packet(enc, out_packet, max_sz, pts)  ══► C++ FFmpeg Engine
```

---

## 7. Cross-Language FFI Surface

### Rust → C++ (C ABI - Statically Linked & Capacity-Bounded)

These functions are the complete FFI surface between Rust and C++. All dynamic buffer writes specify capacities to ensure memory safety.

```
// Audio Engine (audio_engine.h)
int   audio_engine_create(int sample_rate, int channels, void** out_engine);
int   audio_engine_decode(void* engine, const char* path, float* out_buffer, int max_capacity, int* out_samples, int* out_channels, int* out_sr);
int   audio_engine_mix(void* engine, const float** buffers, const int* buffer_lengths, const float* gains, int count, float* out_mixed, int max_capacity, int* out_written_samples);
int   audio_engine_duck(float* target, int target_capacity, int target_samples, const float* sidechain, int sidechain_capacity, int sidechain_samples, float reduction_db, float attack_ms, float release_ms, float threshold_db, int sample_rate);
int   audio_engine_fade(float* buffer, int buffer_capacity, int num_samples, int fade_samples, bool fade_in);
void  audio_engine_destroy(void* engine);

// FFmpeg Engine (ffmpeg_engine.h)
int   video_encoder_create(int width, int height, int fps, const VideoConfig* config, void** out_enc);
int   video_encoder_send_frame(void* enc, const uint8_t* rgba, int64_t pts);
int   video_encoder_receive_packet(void* enc, uint8_t* out_data, int max_size, int* out_size, int64_t* out_pts);
void  video_encoder_destroy(void* enc);

int   audio_encoder_create(int sample_rate, int channels, const AudioConfig* config, void** out_enc);
int   audio_encoder_send_samples(void* enc, const float* pcm, int num_samples);
int   audio_encoder_receive_packet(void* enc, uint8_t* out_data, int max_size, int* out_size, int64_t* out_pts);
void  audio_encoder_destroy(void* enc);

int   muxer_create(const char* path, const VideoConfig* vcfg, const AudioConfig* acfg, void** out_mux);
int   muxer_write_video_packet(void* mux, const uint8_t* data, int size, int64_t pts, int64_t dts);
int   muxer_write_audio_packet(void* mux, const uint8_t* data, int size, int64_t pts, int64_t dts);
void  muxer_close(void* mux);
```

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
| Rust ↔ C++ | C FFI (extern "C" functions). Opaque void* handles. |
| Python ↔ Python | In-process function calls. Single AITL dict passed. |

### Potential Coupling Concerns

| Concern | Mitigation |
|---|---|
| Camera Engine depends on Effects Engine | Interface is generic `apply_effect(pixels, effect) → pixels` — no shared state |
| Exporter depends on both C++ engines | Wrapped behind `EncoderHandle` and `MuxerHandle` traits — swapable |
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
