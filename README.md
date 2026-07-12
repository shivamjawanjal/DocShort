# DocShort AI

**Generate documentary-style short videos (30s–2min) from a single topic using AI.**

DocShort AI is an open-source, offline-first pipeline that turns a topic into a finished documentary MP4 with zero manual editing. The system handles everything — scripting, narration, visuals, captions, motion graphics, music, and rendering — in a single automated pass.

---

## Quick Start

```bash
# Prerequisites: Python 3.11+, Rust 1.75+, CMake 3.20+, FFmpeg libraries

# Clone and install
git clone https://github.com/shivamjawanjal/DocShort.git
cd DocShort

# Install Python dependencies
pip install -e .

# Build Rust renderer
cd renderer && cargo build --release && cd ..

# Build C++ engines
cmake --build build

# Generate your first documentary
docushort generate --topic "History of Computing" --duration 120 --tone educational
```

---

## Project Status

| Component | Status |
|---|---|---|
| Architecture & Specs | Complete |
| Repository Bootstrap | Complete |
| Configuration System | Complete |
| Python Workspace | Scaffolded |
| Rust Workspace | Scaffolded |
| C++ Workspace | Scaffolded |
| Renderer | Pending |
| CLI | Sprint 3 |

See [ROADMAP_STATUS.md](ROADMAP_STATUS.md) for full roadmap.

---

## Architecture Overview

DocShort uses a three-language architecture connected by a single data format — **AITL** (AI Timeline Language):

```
┌──────────────┐     AITL JSON     ┌──────────────┐
│ Python       │ ────────────────► │ Rust          │
│ (AI + Plan)  │   (filesystem)    │ (Render)      │
└──────────────┘                   └──────┬────────┘
                                          │ C FFI
                                          ▼
                                   ┌──────────────┐
                                   │ C++           │
                                   │ (Audio+Codec) │
                                   └──────────────┘
```

- **Python** — AI, planning, workflow, timeline generation, asset management
- **Rust** — Rendering, motion, camera, effects, subtitles, compositing
- **C++** — FFmpeg bindings, audio processing, hardware encoding

All cross-language communication uses AITL JSON over the filesystem or stable C FFI. No prompts, scripts, or shared mutable state cross language boundaries.

---

## Documentation

| Document | Purpose |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | System architecture, language boundaries, module map |
| [MODULES.md](MODULES.md) | Full specifications for all 23 modules |
| [DATA_FLOW.md](DATA_FLOW.md) | Data flow diagrams for pipeline stages and rendering |
| [SYSTEM_LIFECYCLE.md](SYSTEM_LIFECYCLE.md) | Startup/shutdown, error handling, recovery |
| [DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | Module dependency graph and init ordering |
| [PRD.md](PRD.md) | Product requirements and user personas |
| [AITL_SPEC.md](AITL_SPEC.md) | AI Timeline Language specification |
| [AITL_SCHEMA.md](AITL_SCHEMA.md) | JSON Schema for AITL documents |
| [CONVENTIONS.md](engineering/CONVENTIONS.md) | Coding conventions and standards |
| [Tasks README](tasks/README.md) | Engineering task management system |

---

## Repository Structure

```
DocShort/
├── src/docshort/          ← Python source (AI, planning, workflow)
├── renderer/              ← Rust crate (rendering engine)
├── audio-engine/          ← C++ library (audio mixing)
├── ffmpeg-engine/         ← C++ library (codec + muxing)
│
├── docs/                  ← Architecture, ADRs, guides
├── knowledge/             ← Domain knowledge (OKF)
├── prompts/               ← AI prompt templates
├── skills/                ← Skill definitions
├── agents/                ← Agent configurations
├── examples/              ← Sample AITL documents and outputs
├── tests/                 ← Integration and golden-file tests
├── assets/                ← Sample media assets
│
├── tasks/                 ← Engineering task specifications (Sprint, Backlog, Archive)
├── engineering/           ← Conventions, workflow, standards
├── scripts/               ← Build and utility scripts
└── .github/               ← CI/CD, issue/PR templates
```

---

## Language Versions

| Language | Version | Notes |
|---|---|---|
| Python | 3.11+ | Uses `asyncio` for I/O concurrency |
| Rust | 1.75+ | Edition 2024, uses rayon for parallelism |
| C++ | C++20 | RAII throughout, no raw `new`/`delete` |
| CMake | 3.20+ | For C++ builds |

---

## License

MIT — see [LICENSE](LICENSE).

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
