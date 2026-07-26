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
| `math` | `impl_affine_matrix!` macro — shared 3×3 affine matrix implementation for renderer-motion and renderer-camera |
| `validation` | Shared validation utilities (finite, non-negative, positive, range, opacity, dimensions, frame index) |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- No mutable global state
- All errors use `RenderError` variants
