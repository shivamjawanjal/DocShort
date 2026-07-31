# DocShort AI — System Architecture

**Version 1.2**  
**Status:** Approved  
**Date:** 2026-07-30  
**Author:** Chief Software Architect  
**Changes:** ADR-004 — FFmpeg subprocess replaces C++ FFI as canonical media backend; TASK-032 M1 — `generate` CLI command added; documentation synchronized with repository state

---

## 1. System Philosophy

DocShort AI is a **pipeline of isolated stages** connected by a single data format: **AITL** (AI Timeline Language). No stage communicates via prompts, scripts, or any format other than AITL. This guarantees replaceability — swap any stage without touching the others.

### 1.1 Language Responsibility Boundary

| Language | Responsibility | Rationale |
|---|---|---|
| **Python** | AI, planning, workflow, timeline generation, asset management | Rich ecosystem for LLM integration, ML models (Whisper, TTS, Stable Diffusion), and web scraping |
| **Rust** | Rendering, motion, camera, effects, compositing | Zero-cost abstractions, memory safety, SIMD for pixel processing, cross-compilation |
| **C++** | *(reserved — stub code in `audio-engine/`, `ffmpeg-engine/`)* | Preserved as potential future C++ FFI reference implementation; currently unused (see ADR-004) |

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
| **Maintainable** | Strict language boundaries, no cross-language function calls, no FFI — Rust invokes FFmpeg as subprocesses |
| **Plugin Friendly** | Plugin system at the Workflow Engine level allows inserting custom stages |
| **CLI First** | The primary interface is `docshort` — a single binary entry point |
| **Cross Platform** | Python runs everywhere; Rust compiles to all targets; FFmpeg subprocess works identically on all platforms |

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
| Testing | Python, Rust | Test infrastructure, golden-file testing, architecture compliance, fixture generators |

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
| AI Director | Python | Coordinate AI stages (ScriptGenerator → ScenePlanner → TimelineGenerator), manage LLM context, enforce tone/style |
| Script Generator | Python | Call LLM provider (OpenAI, Ollama, Gemini) to produce documentary script from topic |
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
| Audio Engine | Rust | Audio decoding, mixing, ducking, fade in/out, sample rate conversion (via FFmpeg subprocess) |
| FFmpeg Engine | Rust | Video/audio encoding, muxing (via FFmpeg subprocess) |
| Exporter | Rust | Final MP4 assembly, metadata embedding, output verification |

### 2.1 Module Communication

```
┌──────────────────┐     AITL JSON     ┌──────────────────┐
│  Python Modules  │ ────────────────► │   Rust Modules   │
│  (AI & Planning) │   (filesystem)    │   (Rendering)    │
└──────────────────┘                   └──────────────────┘
                                                │
                                         subprocess (stdin/stdout)
                                                │
                                                ▼
                                        ┌──────────────────┐
                                        │     FFmpeg       │
                                        │  (external bin)  │
                                        └──────────────────┘
```

Modules within the same language communicate via in-process function calls. The Rust renderer invokes FFmpeg as external subprocesses for all audio/video operations (see [ADR-004](docs/adr/ADR-004-media-backend.md)).

---

## 3. Folder Structure

```
DocShort/
├── Cargo.toml                        ← Rust workspace root (12 crates)
├── pyproject.toml                    ← Python project root
├── CMakeLists.txt                    ← C++ build root (see ADR-004 — currently unused)
│
├── src/                              ← Python source (Layer 1–3)
│   ├── docshort/                     ← main package
│   │   ├── __init__.py
│   │   ├── __main__.py               ← entry point: python -m docshort
│   │   ├── cli/                      ← CLI module
│   │   │   ├── __init__.py
│   │   │   ├── app.py                ← main CLI app (argparse)
│   │   │   └── commands/
│   │   │       ├── __init__.py
│   │   │       ├── asset.py          ← docshort asset <subcommand>
│   │   │       ├── generate.py       ← docshort generate
│   │   │       ├── project.py        ← docshort init, project info, doctor
│   │   │       └── timeline.py       ← docshort timeline <subcommand>
│   │   ├── config/                   ← Configuration module
│   │   │   ├── __init__.py
│   │   │   ├── defaults.py
│   │   │   ├── environment.py
│   │   │   ├── exceptions.py
│   │   │   ├── loader.py
│   │   │   ├── manager.py
│   │   │   ├── models.py
│   │   │   ├── schema.py
│   │   │   └── defaults.yaml
│   │   ├── project/                  ← Project Manager
│   │   │   ├── __init__.py
│   │   │   └── manager.py
│   │   ├── workflow/                 ← Workflow Engine
│   │   │   ├── __init__.py
│   │   │   ├── engine.py
│   │   │   ├── stage.py
│   │   │   ├── graph.py
│   │   │   └── hooks.py
│   │   ├── plugins/                  ← Plugin Manager
│   │   │   ├── __init__.py
│   │   │   ├── capability_registry.py
│   │   │   ├── dependency_resolver.py
│   │   │   ├── discovery.py
│   │   │   ├── exceptions.py
│   │   │   ├── hook_points.py
│   │   │   ├── loader.py
│   │   │   ├── manager.py
│   │   │   ├── models.py
│   │   │   ├── registry.py
│   │   │   └── validator.py
│   │   ├── templates/                ← Template Manager
│   │   │   ├── __init__.py
│   │   │   ├── template_manager.py   ← main entry
│   │   │   ├── models.py
│   │   │   ├── registry.py
│   │   │   ├── builtin.py
│   │   │   ├── builtin/
│   │   │   ├── discovery.py
│   │   │   ├── loader.py
│   │   │   ├── search_engine.py
│   │   │   ├── validator.py
│   │   │   ├── exceptions.py
│   │   │   ├── import_export.py
│   │   │   ├── versioning.py
│   │   │   └── presets/
│   │   │       ├── documentary.yaml
│   │   │       ├── educational.yaml
│   │   │       └── cinematic.yaml
│   │   ├── ai_director/              ← AI Director (active)
│   │   │   ├── __init__.py
│   │   │   ├── director.py
│   │   │   ├── exceptions.py
│   │   │   ├── models.py
│   │   │   └── validate.py
│   │   ├── script_generator/         ← Script Generator (active)
│   │   │   ├── __init__.py
│   │   │   ├── script_generator.py   ← main entry
│   │   │   ├── models.py
│   │   │   ├── llm_provider.py
│   │   │   ├── prompt_builder.py
│   │   │   ├── response_parser.py
│   │   │   ├── exceptions.py
│   │   │   ├── validator.py
│   │   │   ├── providers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── gemini_provider.py
│   │   │   │   ├── ollama_provider.py
│   │   │   │   └── openai_provider.py
│   │   │   └── prompts/
│   │   ├── planner/                  ← Scene Planner
│   │   │   ├── __init__.py
│   │   │   ├── scene_planner.py      ← main entry
│   │   │   ├── models.py
│   │   │   ├── llm_provider.py
│   │   │   ├── prompt_builder.py
│   │   │   ├── response_parser.py
│   │   │   ├── exceptions.py
│   │   │   ├── validator.py
│   │   │   ├── providers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── gemini_provider.py
│   │   │   │   ├── ollama_provider.py
│   │   │   │   └── openai_provider.py
│   │   │   └── timing.py
│   │   ├── assets/                   ← Asset Manager
│   │   │   ├── __init__.py
│   │   │   ├── cache.py
│   │   │   ├── exceptions.py
│   │   │   ├── manager.py
│   │   │   ├── models.py
│   │   │   ├── resolver.py
│   │   │   ├── validator.py
│   │   │   └── sources/
│   │   │       ├── pexels.py
│   │   │       ├── unsplash.py
│   │   │       └── stable_diffusion.py
│   │   ├── timeline/                 ← Timeline Engine
│   │   │   ├── __init__.py
│   │   │   ├── engine.py
│   │   │   ├── events.py
│   │   │   ├── exceptions.py
│   │   │   ├── models.py
│   │   │   ├── scene.py
│   │   │   ├── segment.py
│   │   │   ├── serializer.py
│   │   │   ├── time.py
│   │   │   ├── timeline.py
│   │   │   ├── track.py
│   │   │   ├── transaction.py
│   │   │   └── validator.py
│   │   ├── timeline_generator/       ← Timeline Generator
│   │   │   ├── __init__.py
│   │   │   ├── exceptions.py
│   │   │   ├── generation_reporter.py
│   │   │   ├── generator.py
│   │   │   ├── output_models.py
│   │   │   ├── planning_models.py
│   │   │   ├── planning_validator.py
│   │   │   ├── scene_assembler.py
│   │   │   ├── segment_factory.py
│   │   │   ├── timeline_builder.py
│   │   │   ├── timing_calculator.py
│   │   │   ├── track_allocator.py
│   │   │   ├── transition_planner.py
│   │   │   └── validation_adapter.py
│   │   ├── validate/                 ← AITL Validator
│   │   │   ├── __init__.py
│   │   │   ├── exceptions.py
│   │   │   ├── models.py
│   │   │   ├── rules.py
│   │   │   ├── schema.py
│   │   │   ├── stages.py
│   │   │   └── validator.py
│   │   ├── narration/                ← Narration / TTS
│   │   │   ├── __init__.py
│   │   │   ├── builder.py
│   │   │   ├── exceptions.py
│   │   │   ├── models.py
│   │   │   ├── narration_generator.py
│   │   │   ├── provider.py
│   │   │   ├── providers/
│   │   │   │   ├── __init__.py
│   │   │   │   └── kokoro_provider.py
│   │   │   └── validator.py
│   │   ├── audio/                    ← Audio orchestration (stub)
│   │   │   └── __init__.py
│   │   ├── tts/                      ← Text-to-Speech (stub)
│   │   │   └── __init__.py
│   │   ├── logging/                  ← Logging module
│   │   │   ├── __init__.py
│   │   │   ├── manager.py            ← main entry
│   │   │   ├── formatter.py
│   │   │   ├── context.py
│   │   │   └── timer.py
│   │   ├── cache/                    ← Cache module
│   │   │   ├── __init__.py
│   │   │   ├── manager.py
│   │   │   └── stores/
│   │   │       ├── disk.py
│   │   │       └── lru.py
│   │   └── renderer/                 ← Renderer Python control
│   │       ├── __init__.py
│   │       ├── asset_exceptions.py
│   │       ├── asset_loader.py
│   │       ├── asset_models.py
│   │       ├── asset_validator.py
│   │       ├── exceptions.py
│   │       ├── frame_composer.py
│   │       ├── frame_models.py
│   │       ├── ipc/
│   │       ├── layer_engine.py
│   │       ├── manager/
│   │       ├── models.py
│   │       ├── process/
│   │       ├── provider.py
│   │       ├── providers/
│   │       ├── renderer.py
│   │       ├── subtitle_renderer.py
│   │       ├── text_renderer.py
│   │       └── validator.py
│   └── tests/                        ← Python test suite (110 test files)
│       ├── conftest.py
│       ├── fixtures/
│       ├── test_assets/
│       ├── test_cli/                 ← CLI test directory (may be empty; tests live in test_*.py files)
│       ├── test_config/
│       ├── test_director/
│       ├── test_planner/
│       ├── test_script/
│       ├── test_timeline/
│       ├── test_validator/
│       ├── test_workflow/
│       ├── test_generate_cli.py      ← generate command tests
│       ├── test_integration_pipeline.py
│       ├── test_pipeline_seam.py
│       ├── test_script_generator.py
│       ├── ... (110+ test files total)
│       └── test_architecture_compliance.py
│
├── renderer/                         ← Rust workspace (Layer 4, 12 crates)
│   ├── Cargo.toml                    ← workspace root
│   ├── Cargo.lock
│   ├── clippy.toml
│   ├── rustfmt.toml
│   ├── README.md
│   ├── benches/
│   └── crates/
│       ├── renderer-core/            ← Core types, error, config, IPC, progress, project
│       ├── renderer-cli/             ← CLI bridge (main.rs)
│       ├── renderer-timeline/        ← Timeline & frame scheduler
│       ├── renderer-image/           ← Image decoding, caching, resizing
│       ├── renderer-motion/          ← Motion engine (Ken Burns, easing)
│       ├── renderer-camera/          ← Camera engine (transform, compositing)
│       ├── renderer-compositor/      ← Multi-layer compositing
│       ├── renderer-effects/         ← Visual effects (blur, glow, color grade, chroma key)
│       ├── renderer-subtitle/        ← Subtitle rendering
│       ├── renderer-audio/           ← Audio via FFmpeg subprocess
│       ├── renderer-encoder/         ← Video/audio encoding via FFmpeg subprocess
│       └── renderer-exporter/        ← Final MP4 assembly, verification, sidecar
│
├── audio-engine/                     ← C++ stub (unused, see ADR-004 — FFmpeg subprocess overrides)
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
├── ffmpeg-engine/                    ← C++ stub (unused, see ADR-004 — FFmpeg subprocess overrides)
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
├── .opencode/                        ← OpenCode agent configuration
│   ├── agents/
│   ├── workflows/
│   ├── prompts/
│   └── node_modules/
│
├── .agents/                          ← Agent skill definitions
│   └── skills/
│
├── docs/                             ← Documentation
│   ├── adr/
│   ├── history/
│   └── reports/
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
├── tasks/                            ← Task specifications
│   ├── Sprint-4/
│   └── TASK-031-INTEGRATION-TESTING-FRAMEWORK.md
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
├── CURRENT_STATE.md
├── ROADMAP_STATUS.md
├── TASK_QUEUE.md
├── DATA_FLOW.md
├── SYSTEM_LIFECYCLE.md
├── DEPENDENCY_GRAPH.md
├── AGENTS.md
├── CHANGELOG.md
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

### 4.2 Rust ↔ FFmpeg (Subprocess)

The Rust renderer calls FFmpeg as an external subprocess for all audio processing and video/audio encoding. There is no C++ FFI — no `unsafe` blocks, no static linking, no C headers. (See [ADR-004](docs/adr/ADR-004-media-backend.md) for the full rationale.)

```
┌────────────────────────────────────────────┐
│              Rust Renderer                  │
│                                              │
│  ┌──────────┐   ┌───────────────────────┐   │
│  │ Subtitle │   │   renderer-audio      │   │
│  │ Engine   │   │   (AudioMixer)        │   │
│  │ (pure    │   │                       │   │
│  │  Rust)   │   │   renderer-encoder    │   │
│  └──────────┘   │   (VideoEncoder,      │   │
│  ┌──────────┐   │    AudioEncoder,      │   │
│  │ Motion   │   │    Muxer)             │   │
│  │ Engine   │   └───────────┬───────────┘   │
│  │ (pure    │               │               │
│  │  Rust)   │               ▼               │
│  └──────────┘     std::process::Command     │
│  ┌──────────┐               │               │
│  │  Effects │               │ stdin/stdout  │
│  │  Engine  │               │ pipes         │
│  └──────────┘               ▼               │
│                       ┌──────────────┐       │
│                       │   FFmpeg     │       │
│                       │  (external)  │       │
│                       └──────────────┘       │
└────────────────────────────────────────────┘
```

Rust invokes FFmpeg via `std::process::Command`, piping raw audio/video data through stdin and reading results from stdout. All audio data flows as raw PCM (`f32le`) through temp files or pipes. FFmpeg discovery uses the `which` crate with a cached path. The subprocess model eliminates all `unsafe` code from the media backend.

---

## 5. Threading Strategy

| Module | Threading Model | Rationale |
|---|---|---|
| Python CLI/Main | Single-threaded async (asyncio) | I/O bound: LLM calls, downloads, file I/O |
| Python Workflow Engine | Single-threaded stage graph | Stages are sequential by design; parallelizable in future |
| Rust Renderer | Thread pool (rayon) | Pixel-level parallelism for compositing and effects |
| Rust Motion Engine | Single-threaded per frame | Simple curve interpolation — not a bottleneck |
| Rust Effects Engine | Thread pool per frame | Each effect on each segment can run in parallel |
| Rust Audio Engine | Subprocess (batch) | Audio batches are processed in single FFmpeg invocations |
| Rust FFmpeg Engine | Subprocess (streaming) | FFmpeg manages its own threading internally |

### 5.1 Thread Safety

- Python modules share no mutable state across stages. Each stage reads AITL, processes, writes AITL.
- Rust modules pass immutable references to frame data. Effects receive `&[u8]` pixel buffers.
- FFmpeg operations run as subprocesses — no shared memory, no reentrancy concerns.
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
