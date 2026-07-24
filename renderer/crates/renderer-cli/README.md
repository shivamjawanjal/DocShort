# renderer-cli

CLI binary entry point for the DocShort Rust rendering engine. Handles stdin/stdout JSON IPC, pipeline orchestration, and all rendering commands.

## Commands

| Flag | Description |
|------|-------------|
| `--render` | Read AITL JSON from stdin, render to MP4 |
| `--validate` | Validate AITL document (dry run) |
| `--inspect` | Inspect project metadata |
| `--version` | Print version information as JSON |
| `--health` | Check FFmpeg availability |
| `--benchmark` | Run internal benchmarks |
| `--verbose` | Enable DEBUG level logging |
| `--trace` | Enable TRACE level logging |

## Pipeline Stages

1. Parse — Deserialize AITL JSON into `Project`
2. Validate — Check timeline structure
3. Assets — Verify asset references
4. Schedule — Build per-frame schedule
5. Render — Compose frames with motion, effects, layers
6. Encode — Video/audio encoding via FFmpeg
7. Mux — Combine into MP4
8. Verify — Validate output file

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Logs to stderr via `tracing` (stdout reserved for JSON IPC)
