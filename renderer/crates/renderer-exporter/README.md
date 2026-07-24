# renderer-exporter

Output file verification, sidecar file generation, and render report creation for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `verify` | `verify_output()` — file existence, size check, FFmpeg probe for metadata |
| `report` | `RenderReport` — structured timing, stage durations, frame counts |
| `sidecar` | AITL copy and render log sidecar file generation |

## Features

- Output file verification (existence, size, optional FFmpeg probe)
- Structured render reports with per-stage timing
- Deterministic JSON serialization
- AITL sidecar copy alongside output
- Render log sidecar with full timing metadata

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Uses `tracing` for logging
- Uses `RenderError` from `renderer-core`
