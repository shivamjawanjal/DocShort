# DocShort AI — Rust Rendering Engine

The DocShort rendering engine is a Rust-based pipeline that converts AITL (AI Timeline) JSON documents into video output. It communicates with the Python platform via stdin/stdout JSON IPC.

## Architecture

```
renderer-cli          — CLI binary, IPC protocol, pipeline orchestration
renderer-core         — Shared types, error hierarchy, config, project model
renderer-timeline     — Frame schedule construction, scene analysis
renderer-image        — Image decoding, caching, resizing
renderer-motion       — Camera motion, easing, keyframe interpolation
renderer-compositor   — Frame compositing, layer blending
renderer-effects      — 16 visual effects (blur, shadow, color grade, etc.)
renderer-subtitle     — Caption rendering (subtitle engine, glyph cache, word-level highlighting)
renderer-audio        — Audio processing (probe, trim, concat, gain, silence, resample, mix, duck, fade)
renderer-encoder      — FFmpeg encoding (H.264/H.265/VP9/AV1, AAC/Opus, MP4/MOV/WebM/GIF)
renderer-exporter     — Export pipeline orchestrator (encode, mux, verify, sidecar, report)
```

## Pipeline Stages

1. **Parse** — Read AITL JSON, deserialize into `Project`
2. **Validate** — Check timeline structure, scene continuity, segment bounds
3. **Assets** — Verify asset references are declared
4. **Schedule** — Build per-frame schedule with active segments
5. **Render** — Compose frames with motion, effects, and layers
6. **Encode** — Video/audio encoding via FFmpeg
7. **Mux** — Combine into MP4 container
8. **Verify** — Validate output file

## Usage

```bash
# Health check (FFmpeg availability)
renderer --health

# Version information
renderer --version

# Render a project
echo '{"input_path":"project.aitl","output_path":"output.mp4"}' | renderer --render

# Validate without rendering
echo '{"input_path":"project.aitl","output_path":"output.mp4"}' | renderer --validate

# Inspect project metadata
echo '{"input_path":"project.aitl","output_path":"output.mp4"}' | renderer --inspect
```

## Development

```bash
# Build
cargo build --workspace

# Test
cargo test --workspace

# Lint
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings

# Benchmarks
cargo bench -p renderer-cli
```

## Milestones

| Milestone | Scope | Status |
|-----------|-------|--------|
| M2.1–M2.6 | Rust rendering foundation (core, timeline, image, motion, compositor, effects, subtitle, audio, encoder, exporter) | Complete |
| M3.3–M3.5 | RendererManager, End-to-End Integration, Production Hardening | Complete |
| TASK-024 | Motion Engine (4.5 milestones including Production Hardening) | Complete |
| TASK-025 | Camera Engine (affine transforms, presets, interpolation) | Complete |
| TASK-026 | Effects Engine (production hardening) | Complete |
| TASK-027 | Subtitle Engine (3 milestones) | Complete |
| TASK-028 | Audio Engine (5 milestones, 392 tests) | Complete |
| TASK-029 | FFmpeg Encoder Engine (multi-codec, multi-container, 255 tests) | Complete |
| TASK-030 | Exporter Pipeline (5 milestones, Drop safety, timeout, benchmarks, 351 tests) | Complete |
