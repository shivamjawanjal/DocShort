# DocShort AI

**Generate documentary-style short videos (30s–2min) from a single topic using AI.**

DocShort AI is an open-source, offline-first pipeline that turns a topic into a finished documentary MP4 with zero manual editing. The system handles everything — scripting, narration, visuals, captions, motion graphics, music, and rendering — in a single automated pass.

[![CI](https://github.com/shivamjawanjal/DocShort/actions/workflows/ci.yml/badge.svg)](https://github.com/shivamjawanjal/DocShort/actions/workflows/ci.yml)
[![Release](https://github.com/shivamjawanjal/DocShort/actions/workflows/release.yml/badge.svg)](https://github.com/shivamjawanjal/DocShort/actions/workflows/release.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](#language-versions)
[![Rust 1.75+](https://img.shields.io/badge/rust-1.75%2B-orange)](#language-versions)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Release: v0.1.0-rc1](https://img.shields.io/badge/release-v0.1.0--rc1-lightgrey)](docs/releases/v0.1.0-rc1.md)

---

## Features

- **One command to video** — `docshort generate --prompt "..."` produces a finished MP4 (h264 + aac)
- **AI pipeline** — script generation, scene planning, narration, and timeline generation (OpenAI, Gemini, or Ollama)
- **Multi-provider assets** — Pexels, Unsplash, Pixabay images/video; Freesound music; per-provider fallback
- **Rust rendering engine** — timeline scheduling, Ken Burns motion, camera presets, effects, captions, audio mixing, encoding
- **AITL (`Project.1`)** — one deterministic JSON format connects the AI layer to the renderer
- **Offline-first** — no cloud dependency; your API keys and local assets stay on your machine

## Quick Start

```bash
# Prerequisites: Python 3.10+, Rust 1.75+ (FFmpeg optional, for inspecting output)

# Clone and install
git clone https://github.com/shivamjawanjal/DocShort.git
cd DocShort

# Install Python dependencies
pip install -e .

# Build Rust renderer
cd renderer && cargo build --release && cd ..

# Generate your first documentary
docshort generate --prompt "History of Computing" --duration 120 --tone educational
```

## CLI Examples

| Command | Purpose |
|---|---|
| `docshort init <name>` | Create a new project |
| `docshort project list` / `info` | List projects / show project details |
| `docshort asset import <url>` | Import an asset into a project |
| `docshort timeline validate <file>` | Validate an AITL document |
| `docshort doctor` | Check environment (renderer binary, config) |
| `docshort generate --prompt "..." [--duration 120] [--tone educational] [--lang en]` | Full pipeline: prompt → MP4 |
| `docshort version` | Print the version (`DocShort AI v0.1.0`) |

Output MP4s land in `exports/<project_id>.mp4`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Rust renderer executable 'docshort-renderer' not found` | Build it: `cargo build --release --manifest-path renderer/Cargo.toml`, or put the binary on `PATH` |
| Narration/TTS not working with `kokoro` | Install the optional extra: `pip install -e ".[tts]"` |
| Music is missing from the output | Set `FREESOUND_API_KEY`; without it the pipeline runs narration-only |
| `ffprobe` unavailable | FFmpeg is optional; only used to inspect output |

## Roadmap

See [ROADMAP_STATUS.md](ROADMAP_STATUS.md) for the full roadmap, completed milestones,
and v1.0 release criteria.

## Acknowledgements

- [Contributor Covenant](https://www.contributor-covenant.org/) for the [Code of Conduct](CODE_OF_CONDUCT.md)
- The open-source Rust crates and Python packages listed in
  [renderer/Cargo.toml](renderer/Cargo.toml) and [pyproject.toml](pyproject.toml)

---

## Project Status

| Component | Status |
|---|---|
| Architecture & Specs | Complete |
| Python Workspace (AI, planning, workflow) | Complete |
| Rust Workspace (rendering) | Complete |
| CLI | Complete |
| Golden E2E Pipeline | Complete (real renderer, v0.1.0) |
| C++ Workspace | Stub only — see ADR-004 (not part of v0.1.0) |

See [ROADMAP_STATUS.md](ROADMAP_STATUS.md) for full roadmap.

---

## Architecture Overview

DocShort uses a two-language architecture connected by a single data format — **AITL** (AI Timeline Language):

```
┌──────────────┐     AITL JSON     ┌──────────────┐
│ Python       │ ────────────────► │ Rust          │
│ (AI + Plan)  │   (filesystem)    │ (Render)      │
└──────────────┘                   └──────────────┘
```

- **Python** — AI, planning, workflow, timeline generation, asset management
- **Rust** — Rendering, motion, camera, effects, subtitles, audio, muxing

All cross-language communication uses AITL JSON over the filesystem (the Rust renderer is driven as a subprocess). No prompts, scripts, or shared mutable state cross language boundaries.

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
| [USAGE.md](docs/USAGE.md) | Practical usage guide (install, commands, troubleshooting) |
| [AITL_SPEC.md](AITL_SPEC.md) | AI Timeline Language specification |
| [AITL_SCHEMA.md](AITL_SCHEMA.md) | JSON Schema for AITL documents |
| [CONVENTIONS.md](engineering/CONVENTIONS.md) | Coding conventions and standards |
| [Tasks README](tasks/README.md) | Engineering task management system |

---

## Repository Structure

```
DocShort/
├── src/docshort/          ← Python source (AI, planning, workflow)
├── src/tests/             ← Python unit, integration and E2E tests
├── renderer/              ← Rust crate (rendering engine)
├── audio-engine/          ← C++ library, stub only (ADR-004)
├── ffmpeg-engine/         ← C++ library, stub only (ADR-004)
│
├── docs/                  ← Architecture, ADRs, guides
├── examples/              ← Sample AITL documents and outputs
├── assets/                ← Sample media assets
│
├── tasks/                 ← Engineering task specifications (Sprint, Backlog, Archive)
├── engineering/           ← Conventions, workflow, standards
├── scripts/               ← Build, test, benchmark and release-check scripts
└── .github/               ← CI/CD, issue/PR templates
```

---

## Language Versions

| Language | Version | Notes |
|---|---|---|
| Python | 3.10+ | Uses `asyncio` for I/O concurrency |
| Rust | 1.75+ | Edition 2021, uses rayon for parallelism |

---

## License

MIT — see [LICENSE](LICENSE).

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and
[SECURITY.md](SECURITY.md). Release candidate docs: [v0.1.0-rc1](docs/releases/v0.1.0-rc1.md).
