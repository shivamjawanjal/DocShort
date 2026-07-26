# renderer-motion

Camera motion transforms (Ken Burns, pan, zoom, rotation), easing functions, keyframe interpolation, and deterministic transform composition for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `transform` | `Transform`, `TransformMatrix`, `CropRect` — per-frame transform representation and affine matrix |
| `easing` | Easing functions: linear, ease-in, ease-out, ease-in-out, hold, cubic Bezier (Newton-Raphson solver) |
| `keyframe` | `Keyframe`, `KeyframeProperty` — keyframe definitions for all animatable properties |
| `animation` | `Animation`, `AnimationType` — animation clips grouping keyframes with interpolation type |
| `interpolator` | `Interpolator` — deterministic property interpolation engine (all property types) |
| `validator` | `MotionValidator` — motion data validation (keyframes, scales, rotation, opacity, presets) |
| `presets` | `PRESET_REGISTRY`, `resolve_motion()` — 8 named AITL presets (Ken Burns, push, drift, static) |
| `compute` | `compute_frame_transform()` — primary pipeline entry point (CameraMotion → Transform) |
| `motion` | `MotionEngine` — top-level stateless engine (evaluate, evaluate_many, compose) |
| `composition` | `TransformComposer`, `CompositionOrder` — deterministic parent-child transform composition |
| `error` | `MotionError` — motion-specific error types with IPC conversion |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` or `expect()` in production paths
- No `TODO`, `FIXME`, `HACK`, `todo!()`, `unimplemented!()` in production code
- No `println!`, `dbg!`, `eprintln!` in production code
- No mutable statics
- All output is deterministic (same input → same transform)
- Zero-sized stateless engines (`MotionEngine`, `Interpolator`, `MotionValidator`, `TransformComposer`)
- Allowed dependencies only: `renderer-core`, `serde`, `serde_json`, `thiserror`, `tracing`, `indexmap`, `once_cell`, `image`

## Test Coverage

**730 unit tests + 21 doc tests** covering:
- Architecture compliance (forbidden patterns, unsafe, unwrap, imports, statelessness)
- Determinism (1000-run equality, cross-frame continuity, batch consistency)
- Stress testing (100-segment chains, 10000-point batches, 10-transform composition)
- Boundary conditions (time extremes, scale limits, rotation boundaries, empty inputs)
- Golden snapshots (all presets at frame 0/mid/end, composition rules, matrix operations)
- All easing modes (linear, ease-in, ease-out, ease-in-out, hold, Bezier)

## Benchmarks

Criterion benchmarks available via `cargo bench -p renderer-motion`:
- `motion_engine_evaluate` — single and multi-property evaluation
- `motion_engine_evaluate_many` — batch evaluation (10/100/1000 points)
- `interpolator` — property and transform interpolation
- `easing` — all easing function variants
- `composition` — chain composition (3/10/50 transforms), parent-child, identity skip
- `matrix_operations` — multiplication, from_transform
- `compute_frame_transform` — full pipeline (ken-burns, static)

### Running Benchmarks

```bash
# Run all benchmarks
cargo bench -p renderer-motion

# Run a specific benchmark group
cargo bench -p renderer-motion -- motion_engine_evaluate
cargo bench -p renderer-motion -- easing
cargo bench -p renderer-motion -- composition

# Generate HTML reports (auto-generated in target/criterion/)
cargo bench -p renderer-motion
# Open target/criterion/report/index.html
```

### Establishing a Baseline

```bash
# First run establishes the baseline (saved to target/criterion/)
cargo bench -p renderer-motion

# Subsequent runs compare against the baseline
# Criterion automatically shows percentage change and statistical significance
```

### Interpreting Results

Criterion output shows:
- **Time** — median execution time with confidence interval
- **Change** — percentage change from previous run (↓ = faster, ↑ = slower)
- **Threshold** — statistical significance (default: improvements <5% are noise)

Example output:
```
motion_engine_evaluate/opacity_single
                        time:   [226.12 ns 226.45 ns 226.81 ns]
                        change: [+0.12% +0.34% +0.58%] (p = 0.02 < 0.05)
                        Change within noise threshold.
```

### Test Structure

```
src/tests/
├── mod.rs           — shared imports, helpers, ALL_MODULES const
├── architecture.rs  — architecture compliance tests (no unsafe, no unwrap, etc.)
├── determinism.rs   — determinism verification (1000-run equality, cross-frame continuity)
├── stress.rs        — stress tests (100-segment chains, 10000-point batches)
├── boundary.rs      — boundary/edge case tests (time extremes, scale limits)
└── regression.rs    — golden snapshot regression tests (preset values, composition rules)
```

## Test Commands

```bash
# Run all renderer-motion tests (unit + doc)
cargo test -p renderer-motion

# Run only unit tests
cargo test -p renderer-motion --lib

# Run only doc tests
cargo test -p renderer-motion --doc

# Run architecture compliance tests only
cargo test -p renderer-motion -- tests::architecture

# Run determinism tests only
cargo test -p renderer-motion -- tests::determinism

# Run stress tests only
cargo test -p renderer-motion -- tests::stress

# Run all workspace tests
cargo test --workspace
```
