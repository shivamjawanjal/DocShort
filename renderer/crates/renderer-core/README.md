# renderer-core

Core types, error hierarchy, IPC protocol, configuration, and project model for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `error` | `RenderError` hierarchy with 9 variants (Validation, Asset, Timeline, Decode, Encode, Io, Ipc, Ffmpeg, Internal) |
| `config` | `Request`, `RuntimeConfig`, `Resolution` — CLI/request configuration |
| `project` | AITL project model: `Project`, `Timeline`, `Scene`, `Track`, `Segment`, `Clip`, `Caption`, `Asset` |
| `progress` | `ProgressReport`, `Stage` enum — structured progress via stdout |
| `ipc` | stdin JSON parsing, stdout JSON writing, exit code management |
| `deterministic` | Deterministic JSON serialization (sorted keys, compact separators) |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- No mutable global state
- All errors use `RenderError` variants
