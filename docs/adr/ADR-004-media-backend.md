# ADR-004: FFmpeg Subprocess as Canonical Media Backend

**Status:** Accepted
**Date:** 2026-07-27
**Supersedes:** ADR-001 Section "Rust↔C++ communicate via C FFI (.so/.dll)"
**Related:** ADR-001 (Three-Language Architecture), TASK-028

---

## Context

ADR-001 established a three-language architecture (Python + Rust + C++) with Rust calling into C++ for audio processing and FFmpeg codec operations via C FFI (static linking, `extern "C"` blocks). This was based on the assumption that C++ provides "the thinnest safe wrapper" around FFmpeg's native C API.

However, during implementation (TASK-027 Subtitle Engine, TASK-028 Audio Engine audit), the actual codebase evolved differently:

1. **Rust crates `renderer-audio` and `renderer-encoder` already implement all FFmpeg operations** — audio mixing/ducking/fading, video encoding (H.264), audio encoding (AAC), and muxing — by spawning FFmpeg as a subprocess via `std::process::Command`.

2. **The C++ engine directories (`audio-engine/`, `ffmpeg-engine/`) contain only stub code** — every function returns `nullptr` or `-1`. None of them call FFmpeg APIs. They are skeleton scaffolding with no real implementation.

3. **No C++ tests exist** — 0 Google Test files. The Rust subprocess crates have full unit and architecture compliance tests.

4. **The C++ FFI bridge (`renderer/src/bridge/ffi.rs`) was never wired** — no `#[link]` attributes, no `extern "C"` blocks calling into C++ functions.

The divergence between the documented architecture (C++ FFI) and the implemented architecture (Rust subprocess) creates confusion for contributors and AI agents, and risks incorrect implementation decisions.

## Decision

**Formalize the FFmpeg subprocess approach as the canonical media backend for DocShort.**

The Rust renderer invokes FFmpeg as external subprocesses (`std::process::Command`) for all media operations: audio decoding, mixing, ducking, fading, video encoding, audio encoding, and muxing. This replaces the originally specified C++ FFI approach.

### Architecture

```
┌──────────────────────────────────────────────────┐
│                Rust Renderer                      │
│                                                    │
│  ┌──────────────┐  ┌──────────────────────────┐   │
│  │ renderer-audio│  │   renderer-encoder        │   │
│  │              │  │                            │   │
│  │ AudioMixer   │  │  VideoEncoder             │   │
│  │ ffmpeg.rs    │  │  AudioEncoder             │   │
│  │ mixer.rs     │  │  Muxer                    │   │
│  └──────┬───────┘  └───────────┬────────────────┘   │
│         │                      │                    │
│         ▼                      ▼                    │
│  ┌──────────────────────────────────────────────┐   │
│  │     std::process::Command (subprocess)        │   │
│  └──────────────────┬───────────────────────────┘   │
└─────────────────────┼────────────────────────────────┘
                      │ stdin/stdout pipes
                      ▼
              ┌──────────────┐
              │   FFmpeg     │
              │  (external)  │
              └──────────────┘
```

### What This Replaces

| Original (ADR-001) | Now (ADR-004) |
|---|---|
| Rust → C++ FFI via `extern "C"` | Rust → FFmpeg subprocess via `std::process::Command` |
| C++ static library (`.a`/`.lib`) linked at compile time | FFmpeg binary on system PATH |
| `unsafe` extern blocks | Zero `unsafe` code in production |
| C++ Audio Engine (`audio-engine/`) | `renderer-audio` crate (Rust) |
| C++ FFmpeg Engine (`ffmpeg-engine/`) | `renderer-encoder` crate (Rust) |
| Google Test for C++ | Rust unit tests + architecture compliance tests |
| Compile-time static linking | Runtime subprocess spawning |

### What This Preserves

| Aspect | Status |
|---|---|
| Three-language architecture (Python + Rust + C++) | **Preserved** — Python and Rust boundaries unchanged |
| Python → Rust via subprocess CLI | **Preserved** — unchanged |
| AITL JSON as universal contract | **Preserved** — unchanged |
| Rust crate architecture | **Preserved** — all Rust crates unchanged |
| C++ source directories | **Preserved** — kept as potential future C++ FFI reference implementation |

## Consequences

### Advantages

1. **Zero `unsafe` code** — Subprocess communication uses `std::process::Command`, not FFI. No memory safety risk at the language boundary.

2. **No compile-time C++ dependency** — Contributors and CI only need Rust toolchain + FFmpeg binary. No C++ compiler, CMake, or FFmpeg dev headers required for development.

3. **Cross-platform simplicity** — FFmpeg subprocess works identically on Windows, macOS, and Linux without platform-specific static linking.

4. **Easier debugging** — FFmpeg command-line arguments are inspectable. Errors come from FFmpeg's stderr, not from opaque FFI returns.

5. **Testable without FFmpeg** — All Rust code tests pass without FFmpeg installed (subprocess failures are tested via error paths).

6. **No C++ maintenance burden** — No C++ code to maintain, compile, or link.

### Trade-offs

1. **Process spawning overhead** — Each FFmpeg invocation forks a new process. Mitigated by batching operations (e.g., single `amix` command for all tracks) and piping stdin/stdout for streaming data.

2. **No hardware acceleration API control** — The C++ FFI approach could directly call `av_hwdevice_ctx_create()`. The subprocess approach uses FFmpeg CLI flags (`-hwaccel auto`). Mitigated by FFmpeg's CLI hardware acceleration support.

3. **FFmpeg must be installed** — The renderer requires FFmpeg on the system PATH. Mitigated by clear error messages (`RenderError::Ffmpeg` with actionable guidance).

### Future Considerations

- **C++ FFI may be revisited** for latency-critical paths if profiling shows subprocess overhead is significant. The `audio-engine/` and `ffmpeg-engine/` stubs are preserved as reference.
- **Hardware acceleration** may warrant FFI for direct NVENC/QSV access in a future optimization sprint.
- The subprocess approach is the **default and canonical** path. Any future FFI work requires a new ADR.

## References

- `renderer/crates/renderer-audio/` — Audio mixing via FFmpeg subprocess (production code)
- `renderer/crates/renderer-encoder/` — Video/audio encoding via FFmpeg subprocess (production code)
- `audio-engine/` — C++ stubs (preserved, not used)
- `ffmpeg-engine/` — C++ stubs (preserved, not used)
- `renderer/src/bridge/ffi.rs` — Empty FFI bridge (preserved, not used)
