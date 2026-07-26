# renderer-camera

Camera engine crate for the DocShort renderer.

Computes deterministic camera transforms from AITL camera motion descriptions.

## Features

- **CameraEngine** — top-level stateless entry point for evaluating camera paths
- **CameraInterpolation** — linear keyframe interpolation with clamping
- **TransformBuilder** — camera transform matrix composition
- **CameraPresets** — 8 named camera motion presets (Ken Burns, pan, drift, etc.)
- **CameraValidator** — input validation for paths, keyframes, and values
- **CameraMatrix** — 3×3 affine transformation matrix for 2D camera operations

## Supported Movement Types

| Type | Description |
|------|-------------|
| `static` | No camera movement |
| `pan` | Horizontal/vertical pan |
| `zoom` | Zoom in/out |
| `dolly` | Forward/backward movement |
| `orbit` | Circular orbit around target |
| `tracking` | Follow a moving subject |
| `custom` | Custom keyframe-based motion |

## Usage

```rust
use renderer_camera::engine::CameraEngine;
use renderer_camera::presets::CameraPresets;

// Resolve a preset
let path = CameraPresets::ken_burns_slow_in(3.0);

// Evaluate at a specific time
let state = CameraEngine::evaluate(&path, 1.5).unwrap();
assert!(state.zoom > 1.0 && state.zoom < 1.3);

// Get the transform matrix
let transform = CameraEngine::evaluate_transform(&path, 0.0).unwrap();
assert!(transform.visible);
```

## Presets

| Preset | Type | Description |
|--------|------|-------------|
| `static` | Static | No movement |
| `ken-burns-slow-in` | Zoom | Gradual zoom in (1.0→1.3) |
| `ken-burns-slow-out` | Zoom | Gradual zoom out (1.3→1.0) |
| `ken-burns-pan-right` | Pan | Slow horizontal pan right |
| `ken-burns-pan-left` | Pan | Slow horizontal pan left |
| `push-in` | Zoom | Faster zoom in |
| `push-out` | Zoom | Faster zoom out |
| `drift` | Custom | Gentle diagonal drift |

## Architecture

- **Stateless engine** — no internal state, pure functions
- **Deterministic** — same inputs always produce same outputs
- **No unsafe** — zero unsafe in production code
- **No unwrap** — all error paths handled explicitly
- **Validated inputs** — pre-flight checks on all public APIs

## Tests

```bash
cargo test -p renderer-camera
```

### Test Structure

- **Unit tests** — inline in each module
- **architecture.rs** — structural compliance (no unsafe, no unwrap, no duplicates)
- **determinism.rs** — same-input-same-output verification
- **boundary.rs** — min/max/edge case validation
- **stress.rs** — large input and rapid evaluation handling
- **regression.rs** — documented requirements as concrete tests

## Benchmarks

```bash
cargo bench -p renderer-camera
```

Benchmarks cover:
- `CameraEngine::evaluate` (single + batch)
- `CameraInterpolation::interpolate` (single + batch)
- Transform composition
- Preset resolution
- Validation
- Matrix operations

## Module Overview

```
errors.rs          — CameraError enum (12 variants) + Display + From<RenderError>
models.rs          — CameraKeyframe, CameraPath, CameraState, CameraMatrix, CameraTransform
interpolation.rs   — CameraInterpolation engine (lerp, clamping, multi-segment)
transforms.rs      — TransformBuilder (matrix composition, state-to-transform)
presets.rs         — CameraPresets registry (8 named presets)
validator.rs       — CameraValidator (path, keyframe, value validation)
engine.rs          — CameraEngine (evaluate, evaluate_many, compose)
lib.rs             — module declarations, re-exports
```
