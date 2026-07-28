# ADR-005: Consolidate ffprobe Probing into renderer-encoder

**Status:** Proposed
**Date:** 2026-07-28
**Related:** ADR-004 (FFmpeg Subprocess), TASK-030

---

## Context

The TASK-030 final release audit (2026-07-28) identified a code duplication:
ffprobe binary discovery, execution, and JSON output parsing exists in two
separate crates with slightly different output types.

## Current Implementation

### Duplicated Components

| Component | `renderer-encoder/src/ffmpeg.rs` | `renderer-exporter/src/verify.rs` |
|---|---|---|
| **Output type** | `ProbeResult` (all `Option` fields) | `OutputInfo` (all concrete fields with defaults) |
| **Binary discovery** | `find_ffprobe() -> Result<PathBuf>` | `find_ffprobe() -> Option<PathBuf>` |
| **Path caching** | Via `ONCE_FFMPEG` + `find_ffmpeg()` | Via `once_cell::sync::Lazy<Option<PathBuf>>` |
| **Execution** | `Command::new(ffprobe_path)` with args `-v quiet -print_format json -show_format -show_streams` | Same args, same pattern |
| **JSON parsing** | `parse_probe_output()` — extracts video_codec, audio_codec, dimensions, duration, file_size | `probe_with_ffprobe()` — extracts width, height, duration, fps, codec, audio_codec, sample_rate, channels |
| **Error handling** | Returns `RenderError::Ffmpeg` | Returns `RenderError::Ffmpeg` |
| **Consumer** | `renderer_encoder::validation::validate_output()` | `verify_output()` / `verify_output_with_config()` in exporter |

### Architecture rule violated

TASK-030 specification §1.5 states:

> "The exporter consumes outputs from the encoder. It never constructs
> FFmpeg commands. All FFmpeg interaction goes through renderer-encoder."

The exporter's verify module directly calls `Command::new(ffprobe_path)`,
which violates this direction rule. While the audit deemed this non-blocking,
it is a design smell that should be corrected.

## Proposed Implementation

1. **Extend `ProbeResult`** in `renderer-encoder/src/ffmpeg.rs` with fields:
   - `audio_sample_rate: Option<u32>`
   - `audio_channels: Option<u32>`
   - `frame_rate: Option<f64>`

2. **Update `parse_probe_output()`** to populate the new fields from the
   existing ffprobe JSON stream parsing (the data is already available in
   the ffprobe output but is not captured).

3. **Make `ProbeResult` public** (it already is) and ensure all fields are
   documented.

4. **Refactor `renderer-exporter/src/verify.rs`**:
   - Remove `CACHED_FFPROBE`, `find_ffprobe()`, `find_ffprobe_cached()`,
     and `probe_with_ffprobe()`.
   - Replace the ffprobe call with `renderer_encoder::ffmpeg::probe_file()`.
   - Convert `ProbeResult` → `OutputInfo` via a `From<ProbeResult>` impl
     or a helper function.
   - Preserve the higher-level verification logic (file existence, size
     check, codec/resolution validation against `ExportConfig`).

### Migration of `OutputInfo`

The current `OutputInfo` has these fields not present in `ProbeResult`:

```rust
pub audio_sample_rate: u32,  // MISSING from ProbeResult
pub audio_channels: u32,     // MISSING from ProbeResult
pub frame_count: u64,        // computed from duration_secs * fps
pub codec: String,           // ProbeResult has Option<String>
pub audio_codec: String,     // ProbeResult has Option<String>
```

`ProbeResult` has `file_size: Option<u64>` while `OutputInfo` has
`file_size_bytes: u64` — these are semantically equivalent.

After extending `ProbeResult`, all fields can be mapped. `frame_count`
is computed (duration * fps), so it stays in the conversion layer.

## Advantages

1. **Single source of truth** for ffprobe interaction — one crate to fix,
   test, and audit if ffprobe CLI changes.
2. **No `Command::new` in exporter** — restores the architecture rule that
   the exporter never constructs subprocess commands.
3. **Richer probe data** available to all consumers (e.g., `validate_output()`
   in encoder could use sample_rate/channels for stricter validation).
4. **Reduced binary size** — eliminates duplicate `once_cell` dependency
   usage for caching in the exporter.
5. **Cleaner architecture compliance tests** — the exporter's
   `no_direct_ffmpeg_spawning` test would no longer need to exempt ffprobe.

## Risks

1. **API breakage** — `ProbeResult` is a public type in `renderer-encoder`.
   Adding fields is backward-compatible (existing code that pattern-matches
   on `ProbeResult` fields continues to compile). The exporter's `OutputInfo`
   remains public — only its internal probing changes.
2. **New `renderer-encoder` dependency for tests** — the exporter's verify
   tests that test ffprobe behavior (e.g., `find_ffprobe_does_not_panic`)
   would need to be moved or adapted.
3. **`which` dependency removed from exporter** — the exporter currently
   uses `which` for ffprobe discovery. After migration, only
   `renderer-encoder` needs `which`. The exporter's `Cargo.toml` can drop
   `which` if no other module uses it (currently only `verify.rs` does).
4. **`once_cell` dependency removed from exporter** — currently used only
   for `CACHED_FFPROBE`. Can be dropped if no other module uses it.

## Estimated Migration Effort

| Step | Files | Effort |
|---|---|---|
| Extend `ProbeResult` with 3 new fields | `renderer-encoder/src/ffmpeg.rs` | Small (~20 LOC) |
| Update `parse_probe_output()` to populate new fields | `renderer-encoder/src/ffmpeg.rs` | Small (~15 LOC) |
| Add unit tests for new probe fields | `renderer-encoder/src/ffmpeg.rs` (tests) | Small (~30 LOC) |
| Remove ffprobe code from exporter verify.rs | `renderer-exporter/src/verify.rs` | Medium (~50 LOC removed) |
| Add `ProbeResult` → `OutputInfo` conversion | `renderer-exporter/src/verify.rs` | Small (~25 LOC) |
| Update exporter architecture compliance tests | `renderer-exporter/tests/architecture_compliance_tests.rs` | Small (~5 LOC) |
| Clean up unused deps in exporter Cargo.toml | `renderer-exporter/Cargo.toml` | Small |
| Update tests that relied on old ffprobe paths | `renderer-exporter/tests/` | Small-medium |
| Re-run full test suite | — | One-time |
| **Total** | **~8 files changed** | **~1-2 hours** |

## Recommendation

**Create a new TASK (TASK-032) for this refactor.**

Rationale:
- The change spans two crates and has test implications.
- It is a pure refactor with no feature changes — it should be tracked
  as technical debt, not bundled with feature work.
- Estimated effort (~1-2 hours) fits a single milestone.
- Priority: **Low** — the duplication has no correctness impact;
  both implementations produce the same ffprobe result.

If TASK-032 is not created, the work should be documented as technical
debt in the project backlog and performed before any future work that
touches either `verify.rs` or `ffmpeg.rs` probe logic.

## Alternatives Considered

### Alternative A: Accept duplication as-is
The `OutputInfo` type in exporter is richer than `ProbeResult`, and
the duplication is small (~100 LOC). The cost of refactoring may
outweigh the benefit.

**Verdict:** Rejected — the architecture rule is explicit, and the
duplication creates a maintenance hazard if ffprobe CLI changes.

### Alternative B: Move all verification into renderer-encoder
Move `verify_output()` and `verify_output_with_config()` into
`renderer-encoder` entirely.

**Verdict:** Rejected — verification is an exporter concern. The
encoder should provide probing primitives; the exporter should
orchestrate them into higher-level verification.
