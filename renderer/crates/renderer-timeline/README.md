# renderer-timeline

Frame schedule construction, scene boundary detection, and timeline analysis for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `builder` | `TimelineBuilder` and `TimelineValidator` — primary entry points for schedule construction |
| `schedule` | `FrameSchedule`, `FrameEntry`, `ActiveSegment`, `SceneBoundary`, `TrackSchedule` |
| `segment` | `TimelineSegment` — frame-accurate segment representation |
| `interpolation` | `InterpolationMode` — linear, ease-in, ease-out, ease-in-out, cubic |
| `frame_schedule` | `FrameCursor` — iterative frame traversal |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths (uses `safe_f64_cmp` for NaN-safe sorting)
- Deterministic output: same input always produces identical frame schedule
