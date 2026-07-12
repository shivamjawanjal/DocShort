# ADR-001: Three-Language Architecture

**Status:** Accepted
**Date:** 2026-07-12

## Context

DocShort AI must handle AI/ML orchestration, real-time pixel rendering, and low-level codec integration. No single language excels at all three.

## Decision

Use three languages with strict boundaries:

- **Python** — AI, planning, workflow (rich ecosystem for LLMs, Whisper, TTS, SD)
- **Rust** — Rendering, motion, effects (zero-cost abstractions, SIMD, memory safety)
- **C++** — Audio processing, FFmpeg codecs (only viable FFmpeg binding layer)

## Consequences

- Python↔Rust communicate via filesystem (AITL JSON, subprocess CLI)
- Rust↔C++ communicate via C FFI (.so/.dll)
- No cross-language function calls between Python and Rust
- Each language can be developed, tested, and optimized independently
- Slightly higher build complexity (three build systems) but dramatically cleaner code
