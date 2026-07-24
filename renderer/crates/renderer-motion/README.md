# renderer-motion

Camera motion transforms (Ken Burns, pan, zoom, rotation), easing functions, and keyframe interpolation for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `transform` | `FrameTransform`, `AffineMatrix` — per-frame transform representation |
| `easing` | Easing functions: linear, ease-in, ease-out, ease-in-out, cubic-in-out |
| `motion` | `MotionEngine` — evaluates motion at a given time |
| `interpolator` | Property interpolation (opacity, rotation, position, scale, anchor, crop, visibility) |
| `keyframe` | `KeyframeTrack` — keyframe-based animation with interpolation |
| `animation` | `AnimationClip`, `MotionProperties` — high-level animation composition |
| `validator` | Motion configuration validation |
| `error` | `MotionError` — motion-specific error types |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- All output is deterministic (same input → same transform)
