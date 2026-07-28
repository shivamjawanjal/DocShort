# renderer-exporter

Final pipeline orchestration stage for the DocShort Rust rendering engine.
Coordinates video/audio encoding, muxing, output verification, sidecar
generation, and structured export reporting.

## Modules

| Module | Description |
|--------|-------------|
| `config` | `ExportConfig` — export pipeline configuration with timeout support |
| `state` | `ExportState` — pipeline state machine (Idle → Encoding → Finalizing → Done) |
| `exporter` | `Exporter` — pipeline orchestrator with Drop safety and timeout enforcement |
| `verify` | `verify_output()` — file existence, size check, FFmpeg probe for metadata |
| `report` | `RenderReport` / `ExportReport` — structured timing, stage durations, frame counts, warnings |
| `sidecar` | AITL copy and render log sidecar file generation |

## Features

- **Pipeline orchestration** — coordinates encoding, muxing, verification, sidecars
- **Timeout protection** — configurable wall-clock timeout (default 300s) enforced on all operations
- **Drop safety** — automatic temp file cleanup on Drop without explicit finalize/cancel
- **Output file verification** — existence, size, optional FFprobe stream metadata
- **Structured export reports** — per-stage timing, bitrate, warnings, deterministic JSON
- **Deterministic JSON** — sorted keys, reproducible output
- **AITL sidecar** — copies source beside output
- **Render log sidecar** — full timing metadata as deterministic JSON

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` / `expect()` in production paths
- No `println!` / `eprintln!` / `dbg!` / `todo!` / `FIXME` / `HACK`
- No mutable global state
- No direct FFmpeg spawning (delegated to `renderer-encoder`)
- Single-threaded per ADR-004
- Uses `tracing` for logging
- Uses `RenderError` from `renderer-core`

## Benchmarks

Criterion benchmarks are available in `benches/exporter_benchmarks.rs`:

| Benchmark | Description |
|-----------|-------------|
| `exporter_new` | Construction with/without FFmpeg |
| `write_frame` | Single frame encoding |
| `write_audio` | Short audio chunk encoding |
| `finalize` | Full pipeline finalization (no frames) |
| `verify_output` | File verification |
| `sidecar` | Render log and AITL sidecar write |
| `report_serialization` | ExportReport/RenderReport JSON serialization |
