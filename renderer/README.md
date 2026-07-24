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
renderer-subtitle     — Caption rendering (stub — M2.6+)
renderer-audio        — Audio processing (stub — M2.6+)
renderer-encoder      — FFmpeg encoding (stub — M2.6+)
renderer-exporter     — Output verification (stub — M2.6+)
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
| M2.1 | Core types, error hierarchy, IPC protocol | Complete |
| M2.2 | Timeline engine, frame schedule | Complete |
| M2.3 | Image pipeline, motion engine | Complete |
| M2.4 | Compositor, effects engine | Complete |
| M2.5 | IPC & CLI orchestration | Complete |
| M2.6 | Production hardening | Pending |
