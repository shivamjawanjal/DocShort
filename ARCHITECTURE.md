# DocShort AI — System Architecture

**Version 1.0**  
**Status:** Approved  
**Date:** 2026-07-12  
**Author:** Chief Software Architect  

---

## 1. System Philosophy

DocShort AI is a **pipeline of isolated stages** connected by a single data format: **AITL** (AI Timeline Language). No stage communicates via prompts, scripts, or any format other than AITL. This guarantees replaceability — swap any stage without touching the others.

### 1.1 Language Responsibility Boundary

| Language | Responsibility | Rationale |
|---|---|---|
| **Python** | AI, planning, workflow, timeline generation, asset management | Rich ecosystem for LLM integration, ML models (Whisper, TTS, Stable Diffusion), and web scraping |
| **Rust** | Rendering, motion, camera, effects, compositing | Zero-cost abstractions, memory safety, SIMD for pixel processing, cross-compilation |
| **C++** | FFmpeg bindings, audio processing, codec interfaces, hardware encoding | FFmpeg's native API is C; C++ provides the thinnest safe wrapper with RAII |

### 1.2 AITL as the Universal Contract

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

### 1.3 Design Objectives

| Objective | How It Is Achieved |
|---|---|
| **Modular** | Every module has a single responsibility, well-defined interface, and no shared mutable state |
| **Scalable** | Modules are horizontally scaleable — swap single-thread for thread-pool; replace local LLM with API; no architectural changes needed |
| **Replaceable** | Any module can be replaced with an alternative implementation as long as it respects the AITL contract |
| **Testable** | Each module accepts AITL as input and produces AITL as output — golden-file testing is trivial |
| **Maintainable** | Strict language boundaries, no cross-language function calls, no FFI except between Rust and C++ |
| **Plugin Friendly** | Plugin system at the Workflow Engine level allows inserting custom stages |
| **CLI First** | The primary interface is `docushort` — a single binary entry point |
| **Cross Platform** | Python runs everywhere; Rust compiles to all targets; C++ uses standard FFmpeg |

---

## 2. Module Map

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
| Renderer | Rust | Master render orchestrator — reads AITL, dispatches work to sub-engines |
| Motion Engine | Rust | Ken Burns, pan, zoom, easing interpolation |
| Camera Engine | Rust | Virtual camera, frame-of-reference transforms, multi-layer compositing |
| Effects Engine | Rust | Drop shadow, glow, blur, color grade, chroma key, custom shaders |
| Subtitle Engine | Rust | Caption rendering, word-level highlighting, font rasterization |
| Audio Engine | C++ | Audio decoding, mixing, ducking, fade in/out, sample rate conversion |
| FFmpeg Engine | C++ | FFmpeg codec bindings, hardware acceleration, muxing, encoding |
| Exporter | Rust | Final MP4 assembly, metadata embedding, output verification |

### 2.1 Module Communication

```
┌──────────────────┐     AITL JSON     ┌──────────────────┐
│  Python Modules  │ ────────────────► │   Rust Modules   │
│  (AI & Planning) │   (filesystem)    │   (Rendering)    │
└──────────────────┘                   └────────┬─────────┘
                                                │
                                         AITL JSON (parsed)
                                                │
                                                ▼
                                        ┌──────────────────┐
                                        │   C++ Modules     │
                                        │ (Audio & Codecs)  │
                                        └──────────────────┘
```

Modules within the same language communicate via in-process function calls. Cross-language communication happens exclusively through AITL JSON files on the filesystem.

---

## 3. Folder Structure

```
DocShort/
├── Cargo.toml                        ← Rust workspace root
├── pyproject.toml                    ← Python project root
├── CMakeLists.txt                    ← C++ project root
│
├── src/                              ← Python source (Layer 1–3)
│   ├── docshort/                     ← main package
│   │   ├── __init__.py
│   │   ├── __main__.py               ← entry point: python -m docshort
│   │   ├── cli/                      ← CLI module
│   │   │   ├── __init__.py
│   │   │   ├── app.py                ← main CLI app (click/argparse)
│   │   │   └── commands/
│   │   │       ├── __init__.py
│   │   │       ├── generate.py       ← docushort generate
│   │   │       ├── serve.py          ← docushort serve (future)
│   │   │       ├── validate.py       ← docushort validate
│   │   │       └── cache.py          ← docushort cache
│   │   ├── config/                   ← Configuration module
│   │   │   ├── __init__.py
│   │   │   ├── loader.py
│   │   │   ├── schema.py
│   │   │   └── defaults.yaml
│   │   ├── project/                  ← Project Manager
│   │   │   ├── __init__.py
│   │   │   ├── manager.py
│   │   │   └── artifacts.py
│   │   ├── workflow/                 ← Workflow Engine
│   │   │   ├── __init__.py
│   │   │   ├── engine.py
│   │   │   ├── stage.py
│   │   │   ├── graph.py
│   │   │   └── hooks.py
│   │   ├── plugins/                  ← Plugin Manager
│   │   │   ├── __init__.py
│   │   │   ├── manager.py
│   │   │   ├── registry.py
│   │   │   └── hook_points.py
│   │   ├── templates/                ← Template Manager
│   │   │   ├── __init__.py
│   │   │   ├── manager.py
│   │   │   └── presets/
│   │   │       ├── documentary.yaml
│   │   │       ├── educational.yaml
│   │   │       └── cinematic.yaml
│   │   ├── director/                 ← AI Director
│   │   │   ├── __init__.py
│   │   │   ├── director.py
│   │   │   └── context.py
│   │   ├── script/                   ← Script Generator
│   │   │   ├── __init__.py
│   │   │   ├── generator.py
│   │   │   ├── prompts/
│   │   │   └── parsers.py
│   │   ├── planner/                  ← Scene Planner
│   │   │   ├── __init__.py
│   │   │   ├── planner.py
│   │   │   └── timing.py
│   │   ├── assets/                   ← Asset Manager
│   │   │   ├── __init__.py
│   │   │   ├── manager.py
│   │   │   ├── sources/
│   │   │   │   ├── pexels.py
│   │   │   │   ├── unsplash.py
│   │   │   │   └── stable_diffusion.py
│   │   │   └── cache.py
│   │   ├── timeline/                 ← Timeline Engine (TASK-012)
│   │   │   ├── __init__.py
│   │   │   ├── time.py
│   │   │   ├── models.py
│   │   │   ├── segment.py
│   │   │   ├── track.py
│   │   │   ├── scene.py
│   │   │   ├── timeline.py
│   │   │   ├── validator.py
│   │   │   ├── serializer.py
│   │   │   ├── transaction.py
│   │   │   ├── events.py
│   │   │   └── engine.py
│   │   ├── timeline_generator/       ← Timeline Generator (TASK-013)
│   │   │   ├── __init__.py
│   │   │   ├── generator.py
│   │   │   ├── planning_models.py
│   │   │   ├── output_models.py
│   │   │   ├── exceptions.py
│   │   │   ├── planning_validator.py
│   │   │   ├── scene_assembler.py
│   │   │   ├── track_allocator.py
│   │   │   ├── segment_factory.py
│   │   │   ├── timing_calculator.py
│   │   │   ├── transition_planner.py
│   │   │   ├── timeline_builder.py
│   │   │   ├── validation_adapter.py
│   │   │   └── generation_reporter.py
│   │   ├── validate/                 ← AITL Validator
│   │   │   ├── __init__.py
│   │   │   ├── validator.py
│   │   │   ├── schema.py
│   │   │   └── rules.py
│   │   ├── audio/                    ← Audio orchestration (Python side)
│   │   │   ├── __init__.py
│   │   │   ├── narration.py
│   │   │   └── music.py
│   │   ├── tts/                      ← Text-to-Speech
│   │   │   ├── __init__.py
│   │   │   ├── engine.py
│   │   │   └── voices.py
│   │   ├── logging/                  ← Logging module
│   │   │   ├── __init__.py
│   │   │   ├── logger.py
│   │   │   └── formatters.py
│   │   └── cache/                    ← Cache module
│   │       ├── __init__.py
│   │       ├── manager.py
│   │       └── stores/
│   │           ├── lru.py
│   │           └── disk.py
│   └── tests/                        ← Python test suite
│       ├── conftest.py
│       ├── test_cli/
│       ├── test_config/
│       ├── test_workflow/
│       ├── test_director/
│       ├── test_script/
│       ├── test_planner/
│       ├── test_assets/
│       ├── test_timeline/
│       └── test_validator/
│
├── renderer/                         ← Rust crate (Layer 4)
│   ├── Cargo.toml
│   ├── src/
│   │   ├── main.rs                   ← CLI bridge (reads AITL, calls render)
│   │   ├── lib.rs                    ← public API
│   │   ├── renderer.rs               ← master orchestrator
│   │   ├── ali.rs                    ← AITL parsing & model types
│   │   ├── motion/                   ← Motion Engine
│   │   │   ├── mod.rs
│   │   │   ├── ken_burns.rs
│   │   │   ├── easing.rs
│   │   │   └── presets.rs
│   │   ├── camera/                   ← Camera Engine
│   │   │   ├── mod.rs
│   │   │   ├── transform.rs
│   │   │   └── compositor.rs
│   │   ├── effects/                  ← Effects Engine
│   │   │   ├── mod.rs
│   │   │   ├── drop_shadow.rs
│   │   │   ├── glow.rs
│   │   │   ├── blur.rs
│   │   │   ├── color_grade.rs
│   │   │   └── shader.rs
│   │   ├── subtitle/                 ← Subtitle Engine
│   │   │   ├── mod.rs
│   │   │   ├── renderer.rs
│   │   │   ├── word_highlight.rs
│   │   │   └── font_rasterizer.rs
│   │   ├── exporter/                 ← Exporter
│   │   │   ├── mod.rs
│   │   │   ├── muxer.rs
│   │   │   └── verify.rs
│   │   └── bridge/                   ← C++ FFI bridge
│   │       ├── mod.rs
│   │       └── ffi.rs
│   └── tests/
│
├── audio-engine/                     ← C++ crate (Layer 4)
│   ├── CMakeLists.txt
│   ├── include/
│   │   ├── audio_engine.h
│   │   ├── mixer.h
│   │   ├── ducking.h
│   │   └── codec.h
│   ├── src/
│   │   ├── audio_engine.cpp
│   │   ├── mixer.cpp
│   │   ├── ducking.cpp
│   │   ├── decoder.cpp
│   │   └── encoder.cpp
│   └── tests/
│
├── ffmpeg-engine/                    ← C++ crate (Layer 4)
│   ├── CMakeLists.txt
│   ├── include/
│   │   ├── ffmpeg_engine.h
│   │   ├── transcoder.h
│   │   ├── hwaccel.h
│   │   └── muxer.h
│   ├── src/
│   │   ├── ffmpeg_engine.cpp
│   │   ├── transcoder.cpp
│   │   ├── hwaccel.cpp
│   │   └── muxer.cpp
│   └── tests/
│
├── .okf/                             ← Open Knowledge Framework
│   ├── config.yaml
│   ├── registry.yaml
│   ├── schemas/
│   └── scripts/
│
├── knowledge/                        ← Domain knowledge (OKF)
│   ├── index.md
│   ├── editing/
│   ├── documentary/
│   ├── storytelling/
│   ├── cinematography/
│   ├── typography/
│   ├── subtitles/
│   ├── motion/
│   ├── camera/
│   ├── audio/
│   ├── ffmpeg/
│   ├── rust/
│   ├── cpp/
│   └── ai/
│
├── skills/                           ← Skill definitions (OKF)
├── agents/                           ← Agent configurations (OKF)
├── prompts/                          ← Prompt templates (OKF)
│
├── PRD.md
├── OKF_ARCHITECTURE.md
├── OKF_CONVENTIONS.md
├── OKF_REGISTRY_SPEC.md
├── OKF_STYLE_GUIDE.md
├── AITL_SPEC.md
├── AITL_SCHEMA.md
├── AITL_EXAMPLES.md
├── AITL_VALIDATION.md
├── ARCHITECTURE.md                   ← this file
├── MODULES.md
├── DATA_FLOW.md
├── SYSTEM_LIFECYCLE.md
├── DEPENDENCY_GRAPH.md
├── AGENTS.md
├── README.md
└── log.md
```

---

## 4. Cross-Language Boundaries

### 4.1 Python ↔ Rust

The Python pipeline writes the final AITL JSON to a known path. It then spawns the Rust renderer as a subprocess:

```bash
renderer --input final.aitl.json --output output.mp4
```

The renderer is a standalone binary. No Python → Rust FFI. No GIL concerns. The renderer reads the AITL, resolves assets, renders frames, encodes audio, and muxes the final MP4.

### 4.2 Rust ↔ C++

The Rust renderer calls into C++ for audio processing and FFmpeg encoding via a thin C FFI layer using compile-time static linking:

```
┌────────────────────────────────────────────┐
│              Rust Renderer                  │
│                                              │
│  ┌──────────┐   ┌───────────────────────┐   │
│  │ Subtitle │   │   C++ FFI Bridge      │   │
│  │ Engine   │   │                       │   │
│  │ (pure    │   │  audio_engine_decode() │   │
│  │  Rust)   │   │  audio_engine_mix()    │   │
│  │          │   │  audio_engine_duck()   │   │
│  └──────────┘   │  ffmpeg_encode_frame() │   │
│  ┌──────────┐   │  ffmpeg_mux_packet()   │   │
│  │ Motion   │   └───────────┬───────────┘   │
│  │ Engine   │               │               │
│  │ (pure    │               ▼               │
│  │  Rust)   │        ┌──────────────┐       │
│  └──────────┘        │  C++ Static  │       │
│  ┌──────────┐        │   Library    │       │
│  │  Effects │        │  (.a / .lib) │       │
│  │  Engine  │        └──────────────┘       │
│  └──────────┘                                │
└────────────────────────────────────────────┘
```

The C++ static library compiles directly into the Rust renderer binary, exposing a C-compatible API defined in `ffi.rs` / `audio_engine.h` / `ffmpeg_engine.h`. Rust links statically at compile time and calls these via `unsafe` extern blocks. All audio data is passed as raw float buffers (`*mut f32`, length, sample rate, channels) along with explicit capacity bounds.

---

## 5. Threading Strategy

| Module | Threading Model | Rationale |
|---|---|---|
| Python CLI/Main | Single-threaded async (asyncio) | I/O bound: LLM calls, downloads, file I/O |
| Python Workflow Engine | Single-threaded stage graph | Stages are sequential by design; parallelizable in future |
| Rust Renderer | Thread pool (rayon) | Pixel-level parallelism for compositing and effects |
| Rust Motion Engine | Single-threaded per frame | Simple curve interpolation — not a bottleneck |
| Rust Effects Engine | Thread pool per frame | Each effect on each segment can run in parallel |
| C++ Audio Engine | Single-threaded | Audio buffers are small; mixing is cheap |
| C++ FFmpeg Engine | Single-threaded per stream | FFmpeg manages its own threading internally |

### 5.1 Thread Safety

- Python modules share no mutable state across stages. Each stage reads AITL, processes, writes AITL.
- Rust modules pass immutable references to frame data. Effects receive `&[u8]` pixel buffers.
- C++ functions are reentrant. All state is passed as parameters, not globals.
- The Rust thread pool (rayon) is used only for embarrassingly parallel pixel operations.

---

## 6. Future Cloud Compatibility

The architecture supports cloud deployment with zero module changes:

| Component | Cloud Adaptation |
|---|---|
| CLI | Replace with HTTP API gateway (FastAPI → same underlying modules) |
| Workflow Engine | Replace in-process stage graph with distributed task queue (Celery, Temporal) |
| Asset Manager | Add cloud storage backends (S3, GCS) alongside local filesystem |
| Cache | Add Redis/Memcached layer alongside LRU |
| Renderer | Package as container — same binary, no changes |
| Plugin Manager | Same — plugins are loaded at startup from a directory |

The AITL contract ensures that cloud and local modes are interchangeable. A user can plan locally and render in the cloud by copying a single AITL JSON file.
