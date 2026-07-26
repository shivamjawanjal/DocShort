# TASK-024: Motion Engine — Engineering Specification

**Status:** READY
**Date:** 2026-07-25
**Author:** Platform Engineer
**Version:** 1.1
**Sprint:** 7

---

## 1. Task Metadata

| Field | Value |
|---|---|
| **Task ID** | `TASK-024` |
| **Sprint** | Sprint 7 |
| **Priority** | Critical |
| **Status** | READY |
| **Owner** | Platform Engineer |
| **Dependencies** | TASK-023 (COMPLETE) |
| **Estimated Complexity** | Large |

---

## 2. Executive Summary

TASK-024 completes the Motion Engine (`renderer-motion` crate) by delivering the remaining capabilities required for production rendering: the two MODULES.md public APIs (`compute_frame_transform` and `apply_motion`), AITL CameraMotion preset resolution, timeline-integrated frame-by-frame evaluation, sub-frame pixel-space affine warping, and full integration with the renderer pipeline. The existing crate already provides a solid foundation — stateless `MotionEngine` evaluation, `Interpolator`, `EasingFunction`, `Transform`, `TransformMatrix`, `Animation`, `Keyframe`, and `MotionValidator` — all with 128+ passing tests. This milestone bridges the gap between that mathematical foundation and the production pipeline by adding: (1) a preset registry that maps AITL `motion_type` strings to concrete animation curves, (2) `compute_frame_transform` which converts `CameraMotion` + frame index into a `Transform`, (3) `apply_motion` which warps source pixels through an affine transform, (4) timeline integration for automatic keyframe generation from `CameraMotion` segments, and (5) comprehensive hardening with benchmarks, edge-case tests, and architecture audits. The Motion Engine remains renderer-independent — it produces `Transform` values; the Camera Engine (TASK-025) consumes them for compositing.

---

## 3. Goals

- Deliver `compute_frame_transform(motion, frame, total_frames) -> Transform` as the primary entry point for frame-level motion evaluation.
- Deliver `apply_motion(source_image, transform, output_size) -> RgbaImage` as the pixel-space affine warping function.
- Implement AITL CameraMotion preset registry mapping 8+ named presets to animation curves.
- Implement AITL `CameraMotion.1` schema support (start_frame/end_frame with position, scale, rotation).
- Implement AITL `Animation.1` schema support (keyframes with per-property values and easing).
- Add timeline integration: automatic keyframe generation from `CameraMotion` segment data.
- Ensure full determinism: identical inputs always produce identical `Transform` values and pixel output.
- Achieve single-frame 1080p motion+transform under 5 ms (compute) and under 15 ms (apply).
- Pass all quality gates: `cargo fmt`, `cargo clippy`, `cargo test --release`, architecture audit.
- Achieve ≥ 250 unit tests across the crate (from current 128+).

---

## 4. Non-Goals

- 3D perspective transforms (camera z-axis, vanishing points) — future TASK-025 extension.
- Motion blur simulation — requires multi-sample accumulation, deferred.
- Depth-of-field — depends on depth maps not yet in AITL.
- GPU-accelerated warping (Vulkan, Metal, WebGPU) — future milestone.
- Audio sync during motion (lip-sync, beat-matched motion) — out of scope.
- Dynamic easing curves (user-drawn bezier paths) — static bezier only.
- Network-based asset streaming for motion assets.
- Python-side motion authoring tools — AITL is the contract.
- Sub-pixel anti-aliasing beyond bilinear — future quality pass.

---

## 5. Architecture Overview

### 5.1 Position in the Rendering Pipeline

```
AITL Document
    │
    ▼
┌──────────────────┐
│  renderer-cli     │  parses AITL, builds frame schedule
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────────────┐
│           Per-Frame Render Loop (rayon)       │
│                                              │
│  ┌─────────────┐   ┌──────────────────────┐  │
│  │ frame_schedule│──▶│  renderer-motion     │  │
│  │ (FrameEntry) │   │                      │  │
│  └─────────────┘   │  compute_frame_      │  │
│                     │    transform()       │  │
│                     │         │            │  │
│                     │         ▼            │  │
│                     │  apply_motion()      │  │
│                     │         │            │  │
│                     └─────────┼────────────┘  │
│                               │               │
│                               ▼               │
│                     ┌──────────────────────┐  │
│                     │  renderer-effects    │  │
│                     │  (consumes output)   │  │
│                     └──────────────────────┘  │
│                               │               │
│                               ▼               │
│                     ┌──────────────────────┐  │
│                     │  renderer-compositor │  │
│                     │  (z-order blending)  │  │
│                     └──────────────────────┘  │
└──────────────────────────────────────────────┘
```

### 5.2 Dependency Direction

```
renderer-core ──────────────▶ renderer-motion
                                   │
                                   ├──▶ renderer-compositor (consumes Transform)
                                   ├──▶ renderer-effects (consumes warped pixels)
                                   └──▶ renderer-cli (calls compute + apply)
```

**Rule:** renderer-motion depends ONLY on renderer-core. It never depends on renderer-compositor, renderer-effects, renderer-timeline, or renderer-cli. Downstream crates consume motion output; they never modify motion internals.

### 5.3 Data Flow

```
CameraMotion (AITL)
    │
    ▼
┌─────────────────────┐
│ preset_registry      │  resolve "ken-burns-slow-in" → Animation[]
│ (HashMap<String,     │
│  AnimationDef>)      │
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ compute_frame_       │  Animation[] + frame_index + fps → Transform
│ transform()          │
│                      │  1. Convert frame → time (seconds)
│                      │  2. For each Animation:
│                      │     a. Find bracketing keyframes
│                      │     b. Compute normalized t
│                      │     c. Apply easing
│                      │     d. Interpolate property values
│                      │     e. Apply to Transform accumulator
│                      │  3. Return composed Transform
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ apply_motion()       │  RgbaImage + Transform → RgbaImage
│                      │
│                      │  1. Build AffineMatrix from Transform
│                      │  2. Compute inverse transform for source sampling
│                      │  3. For each output pixel (x, y):
│                      │     a. Map to source coordinates via inverse
│                      │     b. Bilinear sample source at (sx, sy)
│                      │     c. Write to output buffer
│                      │  4. Return warped RgbaImage
└─────────────────────┘
```

---

## 6. Module Layout

### 6.1 Existing Files (Preserved)

```
renderer/crates/renderer-motion/
  Cargo.toml                    # dependencies: renderer-core, serde, serde_json, thiserror, tracing, indexmap, once_cell, image
                                # dev-dependencies: criterion, insta
  src/
    lib.rs                      # module declarations, re-exports, architecture audit tests
    motion.rs                   # MotionEngine: evaluate, evaluate_single, evaluate_at_frame, compose, identity
    animation.rs                # AnimationType enum, Animation struct with keyframes + serde
    keyframe.rs                 # Keyframe, KeyframeProperty enum, PropertyType tag
    interpolator.rs             # Interpolator: interpolate_property, interpolate_transform, lerp
    easing.rs                   # EasingFunction enum, evaluate_easing, bezier, all easing functions
    transform.rs                # Transform struct, CropRect, TransformMatrix (2D affine)
    validator.rs                # MotionValidator: validate_animation, validate_animation_set
    error.rs                    # MotionError enum (10 existing + 3 new variants), From<MotionError> for RenderError
```

### 6.2 New Files

```
renderer/crates/renderer-motion/
  src/
    presets.rs                  # AITL CameraMotion preset registry (NEW)
    compute.rs                  # compute_frame_transform public API (NEW)
    apply.rs                    # apply_motion pixel-space warping (NEW)
    pipeline.rs                 # MotionPipeline orchestrating compute → apply (NEW)
    snapshot.rs                 # Deterministic motion snapshot for debugging (NEW)
```

### 6.3 File Responsibilities

| File | Lines (est.) | Purpose |
|---|---|---|
| `presets.rs` | ~300 | Maps AITL `motion_type` strings to `Animation` definitions. 8+ presets. |
| `compute.rs` | ~250 | `compute_frame_transform()` — the primary public entry point. |
| `apply.rs` | ~400 | `apply_motion()` — bilinear affine warp on `RgbaImage` pixels. |
| `pipeline.rs` | ~150 | `MotionPipeline` — high-level orchestrator for the render loop. |
| `snapshot.rs` | ~100 | `MotionSnapshot` — deterministic debug representation of per-frame state. |
| `motion.rs` | (existing) | Extended with `evaluate_many()` for batch evaluation. |
| `interpolator.rs` | (existing) | Extended with `interpolate_at_frame()` convenience method. |
| `validator.rs` | (existing) | Extended with `validate_preset()` and `validate_camera_motion()`. |

---

## 7. Public API

### 7.1 `compute_frame_transform`

```rust
/// Compute the motion transform for a single frame.
///
/// This is the primary entry point for the rendering pipeline. Given a
/// `CameraMotion` definition, the current frame index, and the total
/// frame count, it returns the `Transform` that should be applied to
/// the source image for this frame.
///
/// # Arguments
///
/// * `motion` - Camera motion definition from AITL segment.
/// * `frame_index` - Current frame (0-based).
/// * `total_frames` - Total frames in this segment.
/// * `fps` - Frames per second (from render config).
///
/// # Returns
///
/// A `Transform` representing the motion state at this frame. The
/// transform is in normalized coordinates `[-1, 1]` relative to the
/// image center.
///
/// # Errors
///
/// Returns `MotionError` if the motion definition is invalid, contains
/// unknown presets, or has keyframes out of order.
///
/// # Determinism
///
/// This function is pure and deterministic. Given identical inputs,
/// it always returns identical outputs on any platform.
pub fn compute_frame_transform(
    motion: &CameraMotion,
    frame_index: u64,
    total_frames: u64,
    fps: u32,
) -> Result<Transform, MotionError>;
```

### 7.2 `apply_motion`

```rust
/// Apply a motion transform to a source image via affine warping.
///
/// Takes the source image pixels and a `Transform`, produces a new
/// image of the specified output size. Uses bilinear interpolation
/// for sub-pixel sampling quality.
///
/// # Arguments
///
/// * `source` - Source image as `RgbaImage` (decoded, full resolution).
/// * `transform` - Motion transform from `compute_frame_transform`.
/// * `output_size` - Target (width, height) in pixels.
///
/// # Returns
///
/// A new `RgbaImage` of `output_size` dimensions with the motion
/// transform applied. The source image is cropped/warped to fill the
/// output frame according to the transform parameters.
///
/// # Errors
///
/// Returns `MotionError` if the transform is degenerate (zero
/// determinant) or if output dimensions are zero.
///
/// # Performance
///
/// Target: < 15 ms for 1920×1080 output on a single core.
/// Uses bilinear interpolation (4 samples per output pixel).
pub fn apply_motion(
    source: &RgbaImage,
    transform: &Transform,
    output_size: (u32, u32),
) -> Result<RgbaImage, MotionError>;
```

### 7.3 `MotionPipeline`

```rust
/// High-level motion pipeline for the render loop.
///
/// Wraps preset resolution, transform computation, and pixel warping
/// into a single call suitable for the per-frame render loop.
pub struct MotionPipeline {
    fps: u32,
}

impl MotionPipeline {
    /// Create a new pipeline with the given FPS.
    pub fn new(fps: u32) -> Self;

    /// Process a single frame: resolve motion → compute transform → apply.
    pub fn process_frame(
        &self,
        motion: &CameraMotion,
        source: &RgbaImage,
        frame_index: u64,
        total_frames: u64,
        output_size: (u32, u32),
    ) -> Result<RgbaImage, MotionError>;

    /// Batch-evaluate transforms for a range of frames (useful for
    /// debugging, profiling, and snapshot generation).
    pub fn evaluate_range(
        &self,
        motion: &CameraMotion,
        frame_start: u64,
        frame_end: u64,
        total_frames: u64,
    ) -> Result<Vec<Transform>, MotionError>;
}
```

### 7.4 `resolve_preset`

```rust
/// Resolve an AITL motion_type string to a list of Animations.
///
/// Supports both named presets ("ken-burns-slow-in", "push-in", etc.)
/// and inline CameraMotion.1 definitions (start_frame/end_frame).
///
/// # Arguments
///
/// * `motion` - The CameraMotion from the AITL segment.
/// * `total_frames` - Total frames in the segment (for relative time).
/// * `fps` - Frames per second.
///
/// # Returns
///
/// A vector of `Animation` objects representing the resolved motion
/// curves. Empty vector means static (no motion).
pub fn resolve_motion(
    motion: &CameraMotion,
    total_frames: u64,
    fps: u32,
) -> Result<Vec<Animation>, MotionError>;
```

### 7.5 `MotionSnapshot`

```rust
/// Deterministic snapshot of motion state at a single frame.
///
/// Useful for debugging, golden-file testing, and progress tracking.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct MotionSnapshot {
    pub frame_index: u64,
    pub time_secs: f64,
    pub transform: Transform,
    pub preset_name: Option<String>,
    pub animation_count: usize,
    pub keyframe_indices: Vec<usize>,
}
```

---

## 8. Internal APIs

### 8.1 `presets.rs` — Preset Registry

```rust
use std::collections::HashMap;
use once_cell::sync::Lazy;

use crate::animation::{Animation, AnimationType};
use crate::easing::EasingFunction;
use crate::keyframe::{Keyframe, KeyframeProperty};

/// Internal definition for building an Animation from a preset.
struct AnimationDef {
    property_extractor: fn(f64) -> KeyframeProperty, // maps scalar value to property
    keyframes: Vec<(f64, f64)>,                       // (time, scalar_value) pairs
    animation_type: AnimationType,
}

/// Pre-defined animation curves for AITL named presets.
/// Each preset maps to one or more Animation objects with specific
/// keyframes and easing.
static PRESET_REGISTRY: Lazy<HashMap<&'static str, Vec<AnimationDef>>> = Lazy::new(|| {
    let mut m = HashMap::new();

    // ken-burns-slow-in: scale 1.0 → 1.15 over full duration
    m.insert("ken-burns-slow-in", vec![AnimationDef {
        property_extractor: |v| KeyframeProperty::Scale { scale_x: v, scale_y: v },
        keyframes: vec![(0.0, 1.0), (1.0, 1.15)],
        animation_type: AnimationType::EaseInOut,
    }]);

    // ken-burns-slow-out: scale 1.15 → 1.0
    m.insert("ken-burns-slow-out", vec![AnimationDef {
        property_extractor: |v| KeyframeProperty::Scale { scale_x: v, scale_y: v },
        keyframes: vec![(0.0, 1.15), (1.0, 1.0)],
        animation_type: AnimationType::EaseInOut,
    }]);

    // ken-burns-pan-right: translate_x 0.0 → 0.1
    m.insert("ken-burns-pan-right", vec![AnimationDef {
        property_extractor: |v| KeyframeProperty::Position { x: v, y: 0.0 },
        keyframes: vec![(0.0, 0.0), (1.0, 0.1)],
        animation_type: AnimationType::EaseInOut,
    }]);

    // ken-burns-pan-left: translate_x 0.0 → -0.1
    m.insert("ken-burns-pan-left", vec![AnimationDef {
        property_extractor: |v| KeyframeProperty::Position { x: v, y: 0.0 },
        keyframes: vec![(0.0, 0.0), (1.0, -0.1)],
        animation_type: AnimationType::EaseInOut,
    }]);

    // push-in: scale 1.0 → 1.3
    m.insert("push-in", vec![AnimationDef {
        property_extractor: |v| KeyframeProperty::Scale { scale_x: v, scale_y: v },
        keyframes: vec![(0.0, 1.0), (1.0, 1.3)],
        animation_type: AnimationType::EaseIn,
    }]);

    // push-out: scale 1.3 → 1.0
    m.insert("push-out", vec![AnimationDef {
        property_extractor: |v| KeyframeProperty::Scale { scale_x: v, scale_y: v },
        keyframes: vec![(0.0, 1.3), (1.0, 1.0)],
        animation_type: AnimationType::EaseOut,
    }]);

    // drift: translate_x 0.0 → 0.05, translate_y 0.0 → 0.03
    m.insert("drift", vec![
        AnimationDef {
            property_extractor: |v| KeyframeProperty::Position { x: v, y: 0.0 },
            keyframes: vec![(0.0, 0.0), (1.0, 0.05)],
            animation_type: AnimationType::EaseInOut,
        },
        AnimationDef {
            property_extractor: |v| KeyframeProperty::Position { x: 0.0, y: v },
            keyframes: vec![(0.0, 0.0), (1.0, 0.03)],
            animation_type: AnimationType::EaseInOut,
        },
    ]);

    // static: empty — no motion
    m.insert("static", vec![]);

    m
});
```

### 8.2 `compute.rs` — Transform Computation

```rust
/// Internal: convert frame_index to normalized time [0.0, 1.0].
fn frame_to_normalized_time(frame_index: u64, total_frames: u64) -> f64;

/// Internal: resolve CameraMotion.1 start_frame/end_frame to Animations.
fn resolve_camera_motion_1(
    motion: &CameraMotion,
    total_frames: u64,
    fps: u32,
) -> Result<Vec<Animation>, MotionError>;

/// Internal: apply easing to a normalized parameter.
fn apply_easing(t: f64, easing: &EasingFunction) -> f64;
```

### 8.3 `apply.rs` — Pixel Warping

```rust
/// Internal: build the 3×3 affine matrix from a Transform.
fn transform_to_matrix(
    transform: &Transform,
    source_size: (u32, u32),
    output_size: (u32, u32),
) -> [[f64; 3]; 3];

/// Internal: compute the inverse of a 3×3 matrix.
fn inverse_matrix(m: &[[f64; 3]; 3]) -> Result<[[f64; 3]; 3], MotionError>;

/// Internal: bilinear sample a pixel at floating-point coordinates.
fn bilinear_sample(
    source: &RgbaImage,
    x: f64,
    y: f64,
) -> [u8; 4];

/// Internal: clamp coordinates to image bounds.
fn clamp_coord(val: f64, max: u32) -> f64;
```

---

## 9. Data Models

### 9.1 `Transform` (Existing, Extended)

```rust
/// Motion state at a single point in time.
/// Translation in normalized coordinates relative to output frame.
/// Scale of 1.0 means no zoom. Rotation in degrees (positive = clockwise).
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
pub struct Transform {
    pub translate_x: f64,   // horizontal offset, normalized
    pub translate_y: f64,   // vertical offset, normalized
    pub scale_x: f64,       // horizontal scale (1.0 = identity)
    pub scale_y: f64,       // vertical scale (1.0 = identity)
    pub rotation: f64,      // rotation in degrees (positive = clockwise)
    pub opacity: f64,       // 0.0 = transparent, 1.0 = opaque
    pub anchor_x: f64,      // anchor point X, normalized [0, 1]
    pub anchor_y: f64,      // anchor point Y, normalized [0, 1]
    pub crop: CropRect,     // sub-region to extract
    pub visible: bool,      // visibility flag
}
```

> **Note:** `Transform` derives `Clone` but NOT `Copy` (because `CropRect` doesn't derive `Copy`). Pass by reference or `.clone()`.

### 9.2 `CameraMotion` (AITL, from renderer-core)

```rust
/// AITL CameraMotion definition. Comes from segment.clip.camera_motion.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CameraMotion {
    pub motion_type: String,                    // "ken-burns-slow-in", "static", etc.
    pub easing: Option<String>,                 // default easing override
    pub keyframes: Option<Vec<CameraKeyframe>>, // CameraMotion.1 keyframes
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CameraKeyframe {
    pub time: RationalTime,
    pub position: [f64; 2],
    pub zoom: f64,
    pub rotation: f64,
}
```

### 9.3 `Animation` (Existing)

```rust
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Animation {
    #[serde(rename = "type")]
    animation_type: AnimationType,   // interpolation type (Linear, EaseIn, etc.)
    keyframes: Vec<Keyframe>,        // ordered keyframes for one property
}
```

> **Note:** Easing is determined by `AnimationType` (e.g., `EaseInOut` maps to `EasingFunction::EaseInOut`).
> Each `Animation` holds keyframes for a **single property** (e.g., one `Animation` for Scale, another for Position).
> The property type is derived from the first keyframe's `KeyframeProperty` variant.

### 9.4 `Keyframe` (Existing)

```rust
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Keyframe {
    pub time: f64,                    // time in seconds (>= 0.0)
    pub property: KeyframeProperty,   // property value at this time
}
```

> **Note:** Easing is NOT per-keyframe. It is per-Animation via `AnimationType`.

### 9.5 `EasingFunction` (Existing)

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum EasingFunction {
    Linear,
    EaseIn,
    EaseOut,
    EaseInOut,
    Bezier,       // unit variant; control points passed separately
}
```

> **Note:** The existing `EasingFunction::Bezier` is a unit variant. The `BezierControlPoints` struct exists
> in the module but is not embedded in the enum. For TASK-024 presets, only `Linear`, `EaseIn`, `EaseOut`,
> and `EaseInOut` are needed. Bezier support in presets is a future extension.

### 9.6 `TransformMatrix` (Existing)

```rust
/// 2D affine transformation matrix.
/// | a  b  0 |
/// | c  d  0 |
/// | e  f  1 |
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct TransformMatrix {
    pub a: f64, pub b: f64,
    pub c: f64, pub d: f64,
    pub e: f64, pub f: f64,
}
```

### 9.7 `MotionError` (Existing + Extensions)

The existing `MotionError` has 10 variants. TASK-024 adds 3 new variants for the production pipeline.

**Existing variants (preserved):**

```rust
#[derive(Debug, Clone)]
pub enum MotionError {
    InvalidKeyframe { message: String },
    DuplicateTimestamp { message: String },
    NegativeScale { message: String },
    InvalidOpacity { message: String },
    BrokenAnimationRange { message: String },
    OutOfRange { message: String },
    UnsupportedEasing { message: String },
    UnsupportedAnimationType { message: String },
    TransformError { message: String },
    Internal { message: String },

    // --- NEW variants added by TASK-024 ---

    /// motion_type not in preset registry and no keyframes provided.
    UnknownPreset(String),

    /// Output dimensions have zero width or height, or exceed maximum.
    InvalidDimensions { width: u32, height: u32 },

    /// The affine transform matrix has zero determinant (degenerate).
    DegenerateTransform,
}
```

---

## 10. Motion Pipeline

### 10.1 Per-Frame Pipeline

```
Input:
  CameraMotion { motion_type, easing, keyframes }
  source_image: RgbaImage (full resolution)
  frame_index: u64 (0-based within segment)
  total_frames: u64 (segment duration in frames)
  fps: u32
  output_size: (u32, u32)

Step 1: Resolve Motion
  ┌─────────────────────────────┐
  │ resolve_motion(motion, ...) │
  │                             │
  │ if motion.keyframes:        │
  │   → use CameraMotion.1      │
  │     keyframe interpolation  │
  │ else:                       │
  │   → lookup motion_type in   │
  │     PRESET_REGISTRY         │
  │   → convert to Animation[]  │
  └──────────────┬──────────────┘
                 │ Vec<Animation>
                 ▼
Step 2: Compute Transform
  ┌─────────────────────────────┐
  │ MotionEngine::evaluate(     │
  │   animations, time)         │
  │                             │
  │ for each animation:         │
  │   interpolate_property()    │
  │   apply_property_to_        │
  │     transform()             │
  │ compose(transforms)         │
  └──────────────┬──────────────┘
                 │ Transform
                 ▼
Step 3: Apply Motion
  ┌─────────────────────────────┐
  │ apply_motion(               │
  │   source, transform, size)  │
  │                             │
  │ build affine matrix         │
  │ compute inverse matrix      │
  │ for each output pixel:      │
  │   map to source coords      │
  │   bilinear sample           │
  │   write to output           │
  └──────────────┬──────────────┘
                 │ RgbaImage
                 ▼
Output: warped RgbaImage (output_size)
```

### 10.2 Pipeline Error Propagation

```
resolve_motion() → UnknownPreset | UnsupportedAnimationType | OutOfRange
compute_frame_transform() → InvalidKeyframe | TransformError | OutOfRange
apply_motion() → DegenerateTransform | InvalidDimensions | TransformError
```

All errors propagate upward as `Result<T, MotionError>`. The caller (renderer-cli) maps `MotionError` to `RenderError` via the `From` trait (see §20.1).

---

## 11. Keyframe System

### 11.1 Keyframe Model

Each keyframe represents the value of a single animated property at a specific point in time (in seconds).

```rust
Keyframe::new(0.0, KeyframeProperty::Scale { scale_x: 1.0, scale_y: 1.0 })
```

The `KeyframeProperty` enum determines which Transform field is affected:
- `Position { x, y }` → `translate_x`, `translate_y`
- `Scale { scale_x, scale_y }` → `scale_x`, `scale_y`
- `Rotation(f64)` → `rotation` (degrees)
- `Opacity(f64)` → `opacity`
- `AnchorPoint { x, y }` → `anchor_x`, `anchor_y`
- `Crop { x, y, width, height }` → `crop`
- `Visible(bool)` → `visible`

### 11.2 Keyframe Properties

| Property | Variant | Transform Field(s) | Range | Identity |
|---|---|---|---|---|
| `Position` | `Position { x, y }` | `(translate_x, translate_y)` | `[-1.0, 1.0]` | `(0.0, 0.0)` |
| `Scale` | `Scale { scale_x, scale_y }` | `(scale_x, scale_y)` | `[0.1, 10.0]` | `(1.0, 1.0)` |
| `Rotation` | `Rotation(f64)` | `rotation` (degrees) | `[-360.0, 360.0]` | `0.0` |
| `Opacity` | `Opacity(f64)` | `opacity` | `[0.0, 1.0]` | `1.0` |
| `AnchorPoint` | `AnchorPoint { x, y }` | `(anchor_x, anchor_y)` | `[0.0, 1.0]` | `(0.5, 0.5)` |
| `Crop` | `Crop { x, y, width, height }` | `crop` | normalized | `(0, 0, 1, 1)` |
| `Visible` | `Visible(bool)` | `visible` | bool | `true` |

### 11.3 Keyframe Ordering Rules

1. Keyframes MUST be sorted by `time` in ascending order (seconds).
2. No two keyframes may have the same `time` (determinism requirement).
3. First keyframe `time` should be `0.0` (animation start).
4. Last keyframe `time` should represent the animation duration.
5. Values outside the keyframe time range are clamped to the nearest keyframe.

### 11.4 Keyframe Count Limits

| Limit | Value | Rationale |
|---|---|---|
| Minimum keyframes per animation | 1 | Single value (constant) |
| Maximum keyframes per animation | 100 | Prevent combinatorial explosion |
| Minimum keyframes for interpolation | 2 | Need start and end |
| Maximum animations per motion | 10 | Cover all 7 properties + margin |

---

## 12. Interpolation System

### 12.1 Interpolation Algorithm

For a given time `t ∈ [0.0, 1.0]`:

1. **Find bracketing keyframes:** Locate `k[i]` and `k[i+1]` such that `k[i].time ≤ t ≤ k[i+1].time`.
2. **Compute normalized parameter:** `local_t = (t - k[i].time) / (k[i+1].time - k[i].time)`.
3. **Apply easing:** `eased_t = apply_easing(local_t, animation.animation_type().to_easing_function())`.
4. **Interpolate property values:** Use `KeyframeProperty`-aware interpolation (see interpolator).
5. **Apply to transform:** Map the interpolated property to the appropriate `Transform` field.

### 12.2 Easing Functions

| Function | Formula | Curve Shape |
|---|---|---|
| `Linear` | `t` | Straight line |
| `EaseIn` | `t²` | Slow start, fast end |
| `EaseOut` | `1 - (1-t)²` | Fast start, slow end |
| `EaseInOut` | `2t²` for `t<0.5`, else `1 - (-2t+2)²/2` | Slow start+end |
| `EaseInCubic` | `t³` | Very slow start |
| `EaseOutCubic` | `1 - (1-t)³` | Very slow end |
| `EaseInOutCubic` | Cubic ease in-out | Smooth S-curve |
| `EaseInBack` | Overshoot start | Anticipation |
| `EaseOutBack` | Overshoot end | Release |
| `EaseInOutBack` | Overshoot both | Spring-like |
| `EaseInElastic` | Elastic bounce start | Bouncy start |
| `EaseOutElastic` | Elastic bounce end | Bouncy end |
| `Bezier(p0, p1)` | Cubic bezier | Custom curve |

### 12.3 Multi-Property Interpolation

When a CameraMotion has multiple properties (position + scale + rotation), each property is interpolated independently through its own Animation, then all results are composed into a single Transform via `MotionEngine::compose()`.

### 12.4 Compose Rules

```rust
pub fn compose(transforms: &[Transform]) -> Transform {
    // translate: ADD (cumulative)
    // scale: MULTIPLY (cumulative)
    // rotation: ADD (cumulative)
    // opacity: MULTIPLY (cumulative)
    // visible: AND (all must be true)
    // crop: INTERSECT (logical AND of regions)
    // anchor: LAST WINS (most specific)
}
```

---

## 13. Animation Graph

### 13.1 Preset Registry

The preset registry is a static `HashMap` mapping AITL `motion_type` strings to `Vec<AnimationDef>`. Each `AnimationDef` specifies a property, keyframes, and easing.

| Preset Name | Properties | Description |
|---|---|---|
| `ken-burns-slow-in` | Scale (1.0→1.15) | Slow zoom in over clip duration |
| `ken-burns-slow-out` | Scale (1.15→1.0) | Slow zoom out over clip duration |
| `ken-burns-pan-right` | Position X (0.0→0.1) | Slow pan right with slight zoom |
| `ken-burns-pan-left` | Position X (0.0→-0.1) | Slow pan left with slight zoom |
| `push-in` | Scale (1.0→1.3) | Faster zoom in |
| `push-out` | Scale (1.3→1.0) | Faster zoom out |
| `drift` | Position X+Y (gentle) | Slow diagonal drift |
| `static` | (none) | No motion — identity transform |

### 13.2 Preset Parameters

All presets use `EaseInOut` as default easing unless overridden by the AITL `easing` field.

Preset zoom ranges are intentionally conservative (1.0→1.15 for slow-in) to avoid visible pixel degradation. The maximum scale factor across all presets is 1.3× (push-in).

### 13.3 CameraMotion.1 Interpolation

When `CameraMotion.keyframes` is `Some`, the engine ignores the preset registry and interpolates directly between the provided keyframes:

```
For each frame f in [0, total_frames):
    t = f / max(total_frames - 1, 1)                    // normalized time [0.0, 1.0]
    position = lerp(kf[i].position, kf[i+1].position, eased_t)
    zoom = lerp(kf[i].zoom, kf[i+1].zoom, eased_t)
    rotation = lerp(kf[i].rotation, kf[i+1].rotation, eased_t)  // degrees

    transform.translate_x = position[0]
    transform.translate_y = position[1]
    transform.scale_x = zoom
    transform.scale_y = zoom
    transform.rotation = rotation
```

---

## 14. Timeline Integration

### 14.1 Segment-to-Motion Mapping

Each AITL segment may contain a `clip.camera_motion` field. The renderer-cli extracts this field and passes it to the motion engine:

```
for each FrameEntry in frame_schedule:
    for each ActiveSegment in frame_entry.active_video:
        if segment.clip.camera_motion is Some(motion):
            transform = compute_frame_transform(
                &motion,
                segment.local_frame,
                segment.duration_frames,
                fps,
            )
            warped = apply_motion(source_image, &transform, output_size)
        else:
            warped = source_image  // no motion, passthrough
```

### 14.2 Frame Index Semantics

| Index | Meaning |
|---|---|
| `frame_index` | Global frame index across entire render |
| `local_frame` | Frame within the current segment (0-based) |
| `total_frames` | Total frames in the current segment |

The motion engine uses `local_frame` and `total_frames` for time normalization. This ensures each segment's motion is independent of its position in the timeline.

### 14.3 Edge Cases

| Case | Behavior |
|---|---|
| `total_frames == 0` | Return identity transform (no motion) |
| `total_frames == 1` | Return transform at `t = 0.0` (first keyframe) |
| `frame_index >= total_frames` | Clamp to last frame transform |
| `frame_index == 0` | Return transform at `t = 0.0` |
| No `camera_motion` field | Return identity transform |
| Empty keyframes | Return identity transform |

### 14.4 Cross-Segment Continuity

Motion is per-segment. There is no cross-segment interpolation. At scene boundaries, the transform resets to the new segment's initial state. Cross-segment transitions (dissolve, wipe) are handled by the Compositor (TASK-025), not the Motion Engine.

---

## 15. Transform Composition

### 15.1 Coordinate Spaces

```
┌─────────────────────────────────────────────────────────┐
│ Source Image Space                                       │
│ (0,0)───────────────────(width, 0)                      │
│ │                                                     │  │
│ │  (anchor_x, anchor_y)                               │  │
│ │       ◆                                             │  │
│ │                                                     │  │
│ (0,height)──────────────(width, height)                 │
└─────────────────────────────────────────────────────────┘
                        │
                        │  Transform (normalized [-1,1])
                        │  translate, scale, rotate
                        ▼
┌─────────────────────────────────────────────────────────┐
│ Output Frame Space                                      │
│ (0,0)───────────────────(output_width, 0)               │
│ │                                                     │  │
│ │  Center of frame                                     │  │
│ │       ◆                                             │  │
│ │                                                     │  │
│ (0,output_height)───────(output_width, output_height)   │
└─────────────────────────────────────────────────────────┘
```

### 15.2 Transform Application Order

1. **Anchor offset:** Translate origin to anchor point.
2. **Scale:** Apply scale factors around anchor.
3. **Rotation:** Apply rotation around anchor.
4. **Translation:** Apply normalized translation.
5. **Crop:** Extract sub-region if crop is set.

### 15.3 Normalized Coordinates

All `Transform` fields use normalized coordinates:
- Translation: `[-1.0, 1.0]` where `0.0` = center, `-1.0` = left/top edge, `1.0` = right/bottom edge.
- Scale: `1.0` = identity (no zoom), values > 1.0 = zoom in, < 1.0 = zoom out.
- Rotation: radians, positive = clockwise.
- Anchor: `[0.0, 1.0]` where `(0.5, 0.5)` = image center.

### 15.4 Pixel-Space Conversion

To convert normalized coordinates to pixel coordinates:

```
pixel_x = (normalized_x + 1.0) / 2.0 * width
pixel_y = (normalized_y + 1.0) / 2.0 * height
```

---

## 16. Camera Independence

### 16.1 Separation Principle

The Motion Engine computes `Transform` values. It does NOT:
- Read pixel data (that's `apply_motion`'s job, called by the pipeline).
- Know about Z-order, blending, or compositing.
- Know about effects, subtitles, or audio.
- Know about the output format or codec.

### 16.2 Camera Engine Consumption

The Camera Engine (TASK-025) consumes motion output:
1. Calls `compute_frame_transform()` to get the `Transform`.
2. Calls `apply_motion()` to warp the source image.
3. Passes the warped image to the compositor for Z-order blending.

### 16.3 Effects Engine Consumption

The Effects Engine (TASK-026) consumes motion output:
1. Receives the already-warped image from the Camera Engine.
2. Applies effects (shadow, blur, color grade) to the warped pixels.
3. Never modifies the `Transform` or the motion pipeline.

### 16.4 No Backward Dependencies

```
renderer-motion ──▶ renderer-core (ONLY)
     ▲
     │
renderer-cli calls compute_frame_transform + apply_motion
renderer-compositor consumes Transform
renderer-effects consumes warped RgbaImage
```

The Motion Engine has no knowledge of who calls it or what happens to its output.

---

## 17. Performance Targets

| Metric | Target | Measurement Method |
|---|---|---|
| `compute_frame_transform` (single call) | < 1 ms | Criterion benchmark, 1000 iterations, P99 |
| `apply_motion` 1080p (single call) | < 15 ms | Criterion benchmark, 100 iterations, P99 |
| `compute_frame_transform` batch (720 frames) | < 500 ms | Criterion benchmark, wall clock |
| `apply_motion` batch (720 × 1080p) | < 10 s | Criterion benchmark, wall clock |
| Memory per frame (apply_motion) | < 10 MB | Peak RSS delta measurement |
| Memory for 720-frame transform set | < 1 MB | `std::mem::size_of` on Vec<Transform> |
| Preset resolution (single call) | < 10 µs | Criterion benchmark |
| Zero-copy where possible | Yes | Code review — no unnecessary allocations |
| Bilinear sampling accuracy | ≤ 1/256 error per channel | Unit test with known inputs |

---

## 18. Threading Model

### 18.1 Thread Safety

- `compute_frame_transform()` is `&self`-free (takes only references). Safe to call from any thread.
- `apply_motion()` is `&self`-free. Safe to call from any thread.
- `MotionPipeline` is `&self`-safe. Safe to share via `&MotionPipeline` across rayon threads.
- No internal locks, mutexes, or atomics in the motion engine.
- No global mutable state (the preset registry is `Lazy<HashMap>`, initialized once, read-only thereafter).

### 18.2 Rayon Integration

```rust
// In renderer-cli, the render loop uses rayon:
let results: Vec<RgbaImage> = frame_schedule
    .par_iter()
    .map(|entry| {
        let transform = compute_frame_transform(
            &entry.camera_motion,
            entry.local_frame,
            entry.segment_duration_frames,
            fps,
        )?;
        apply_motion(&entry.source_image, &transform, output_size)
    })
    .collect::<Result<Vec<_>, _>>()?;
```

### 18.3 No Mutation

The motion engine never mutates its inputs. `CameraMotion`, `Transform`, `Animation`, `Keyframe` — all passed by `&` reference. Output is always a new value.

---

## 19. Memory Management

### 19.1 Allocation Strategy

- `compute_frame_transform`: Zero heap allocation (stack-only computation). Returns `Transform` by value (40 bytes on stack).
- `apply_motion`: Allocates one output `RgbaImage` (width × height × 4 bytes). For 1080p: 8,294,400 bytes ≈ 7.9 MB. Source image is borrowed, not cloned.
- `MotionPipeline::evaluate_range`: Allocates `Vec<Transform>` (40 bytes × frame_count). For 720 frames: 28,800 bytes ≈ 28 KB.
- Preset registry: `Lazy` static, allocated once. ~2 KB for all presets.

### 19.2 No Leaks

- All allocations are owned by the caller.
- No `Box`, `Arc`, or `Rc` in the hot path.
- No `String` allocations in `compute_frame_transform`.
- The `apply_motion` output is the only heap allocation, and it's returned to the caller.

### 19.3 Buffer Reuse

Callers may reuse the output buffer across frames:

```rust
let mut output = RgbaImage::new(width, height);
for frame in 0..total_frames {
    let transform = compute_frame_transform(&motion, frame, total_frames, fps)?;
    apply_motion_into(&source, &transform, &mut output)?;  // write into existing buffer
}
```

`apply_motion_into()` is an optional optimization variant that writes into a pre-allocated buffer, avoiding per-frame allocation.

---

## 20. Error Hierarchy

```
MotionError
├── InvalidKeyframe { message }         — malformed keyframe data
├── DuplicateTimestamp { message }      — duplicate timestamps in keyframes
├── NegativeScale { message }           — negative scale value detected
├── InvalidOpacity { message }          — opacity outside [0.0, 1.0]
├── BrokenAnimationRange { message }    — animation range inconsistent
├── OutOfRange { message }              — property value out of allowed range
├── UnsupportedEasing { message }       — unknown easing function name
├── UnsupportedAnimationType { message }— unknown animation type
├── TransformError { message }          — transform composition failed
├── UnknownPreset(String) [NEW]         — motion_type not in registry
├── InvalidDimensions { w, h } [NEW]    — zero or excessive output dimensions
├── DegenerateTransform [NEW]           — zero determinant in affine matrix
└── Internal { message }               — unexpected internal state
```

### 20.1 Error Mapping to RenderError

```rust
impl From<MotionError> for RenderError {
    fn from(err: MotionError) -> Self {
        match err {
            // Validation errors → RenderError::Validation
            MotionError::UnknownPreset(_) |
            MotionError::InvalidKeyframe { .. } |
            MotionError::DuplicateTimestamp { .. } |
            MotionError::NegativeScale { .. } |
            MotionError::InvalidOpacity { .. } |
            MotionError::BrokenAnimationRange { .. } |
            MotionError::OutOfRange { .. } |
            MotionError::UnsupportedEasing { .. } |
            MotionError::UnsupportedAnimationType { .. } => {
                RenderError::Validation {
                    message: err.to_string(),
                    stage: "motion_validation".into(),
                    path: None,
                }
            }
            // Transform errors → RenderError::Internal
            MotionError::DegenerateTransform |
            MotionError::InvalidDimensions { .. } |
            MotionError::TransformError { .. } => {
                RenderError::Internal {
                    message: err.to_string(),
                    stage: "motion_transform".into(),
                }
            }
            // Catch-all → RenderError::Internal
            MotionError::Internal { .. } => {
                RenderError::Internal {
                    message: err.to_string(),
                    stage: "motion".into(),
                }
            }
        }
    }
}
```

---

## 21. Validation Rules

### 21.1 CameraMotion Validation

| Rule | Condition | Error |
|---|---|---|
| Motion type required | `motion_type` is empty | `UnsupportedAnimationType` |
| Preset OR keyframes | Neither preset nor keyframes provided | `UnsupportedAnimationType` (treated as static) |
| Unknown preset | `motion_type` not in registry AND no keyframes | `UnknownPreset` |
| Keyframe count | `keyframes.len() < 2` for interpolation | `InvalidKeyframe` |
| Keyframe count max | `keyframes.len() > 100` | `OutOfRange` |
| Keyframe time range | Any `time < 0.0` or `time > 1.0` | `OutOfRange` |
| Keyframe ordering | `kf[i].time > kf[i+1].time` | `BrokenAnimationRange` |
| Keyframe uniqueness | `kf[i].time == kf[i+1].time` | `DuplicateTimestamp` |
| Scale bounds | `zoom < 0.1` or `zoom > 10.0` | `OutOfRange` |
| Rotation bounds | `rotation.abs() > 360.0` (degrees) | `OutOfRange` |

### 21.2 Transform Validation

| Rule | Condition | Error |
|---|---|---|
| Non-negative scale | `scale_x <= 0.0` or `scale_y <= 0.0` | `NegativeScale` |
| Finite values | Any field is NaN or Infinity | `TransformError` |
| Determinant check | `TransformMatrix.determinant() == 0.0` | `DegenerateTransform` |

### 21.3 Output Validation

| Rule | Condition | Error |
|---|---|---|
| Non-zero dimensions | `width == 0` or `height == 0` | `InvalidDimensions` |
| Maximum dimensions | `width > 10000` or `height > 10000` | `InvalidDimensions` |

### 21.4 Easing Validation

| Rule | Condition | Error |
|---|---|---|
| Known easing name | String not matching any variant | `UnsupportedEasing` |

---

## 22. Determinism Requirements

### 22.1 Core Guarantee

**Given identical inputs, `compute_frame_transform()` and `apply_motion()` MUST produce bit-identical outputs on any platform (Linux, macOS, Windows), any CPU architecture (x86_64, aarch64), and any Rust version.**

### 22.2 Determinism Rules

| Rule | Implementation |
|---|---|
| No floating-point randomness | No `rand` crate usage |
| No platform-dependent math | Use `f64` operations only, no SIMD intrinsics that vary by platform |
| No HashMap iteration order | Preset registry uses `Lazy<HashMap>` but only for lookup, not iteration |
| Sorted keyframes | Keyframes are always sorted by `time` before interpolation |
| No global mutable state | `PRESET_REGISTRY` is `Lazy` (immutable after init) |
| Deterministic serde | All types use `#[derive(Serialize, Deserialize)]` with sorted keys |
| No timing dependencies | No `Instant::now()`, `SystemTime`, or wall-clock in compute/apply |

### 22.3 Determinism Tests

```rust
#[test]
fn compute_transform_deterministic_across_runs() {
    let motion = test_camera_motion();
    let t1 = compute_frame_transform(&motion, 100, 720, 24).unwrap();
    let t2 = compute_frame_transform(&motion, 100, 720, 24).unwrap();
    assert_eq!(t1, t2);
}

#[test]
fn apply_motion_deterministic_across_runs() {
    let source = test_image_1080p();
    let transform = test_transform();
    let out1 = apply_motion(&source, &transform, (1920, 1080)).unwrap();
    let out2 = apply_motion(&source, &transform, (1920, 1080)).unwrap();
    assert_eq!(out1.pixels(), out2.pixels());
}
```

### 22.4 Cross-Platform Verification

The CI pipeline runs tests on:
- Ubuntu (x86_64)
- Windows (x86_64)
- macOS (aarch64, when available)

Golden file snapshots are compared across platforms to detect any divergence.

---

## 23. Logging

### 23.1 Structured Logging

Use `tracing` crate (already a dependency).

```rust
// At INFO level — pipeline milestones
tracing::info!(
    stage = "motion",
    frame = frame_index,
    total = total_frames,
    preset = ?motion.motion_type,
    "Computing frame transform"
);

// At DEBUG level — detailed interpolation state
tracing::debug!(
    stage = "motion",
    frame = frame_index,
    time = normalized_time,
    easing = ?easing,
    "Interpolated transform"
);

// At WARN level — recoverable issues
tracing::warn!(
    stage = "motion",
    issue = "keyframe_clamp",
    frame = frame_index,
    "Frame index outside keyframe range, clamping"
);

// At ERROR level — should never happen in production
tracing::error!(
    stage = "motion",
    error = %err,
    "Motion computation failed"
);
```

### 23.2 Log Levels

| Level | When |
|---|---|
| `ERROR` | Internal error, should never happen |
| `WARN` | Degenerate input clamped, unknown preset falls back to static |
| `INFO` | Pipeline start/end, preset resolution summary |
| `DEBUG` | Per-frame transform values (only in debug builds) |
| `TRACE` | Bilinear sample coordinates (never in production) |

### 23.3 Log Output

Logs go to stderr (stdout is reserved for JSON IPC in the renderer-cli).

---

## 24. Configuration

### 24.1 Render Config (Inherited)

The motion engine reads FPS and resolution from the `RenderConfig` already passed by the renderer-cli. It does NOT read its own configuration file.

| Config Key | Source | Default | Description |
|---|---|---|---|
| `fps` | `RenderConfig.fps` | 24 | Frames per second |
| `resolution.width` | `RenderConfig.resolution.width` | 1920 | Output width |
| `resolution.height` | `RenderConfig.resolution.height` | 1080 | Output height |

### 24.2 Motion-Specific Constants

| Constant | Value | Location | Description |
|---|---|---|---|
| `MAX_PRESET_ZOOM` | `1.3` | `presets.rs` | Maximum zoom factor in any preset |
| `MIN_SCALE` | `0.1` | `validator.rs` | Minimum allowed scale factor |
| `MAX_SCALE` | `10.0` | `validator.rs` | Maximum allowed scale factor |
| `MAX_ROTATION` | `360.0` | `validator.rs` | Maximum allowed rotation (degrees) |
| `MAX_KEYFRAMES` | `100` | `validator.rs` | Maximum keyframes per animation |
| `MAX_ANIMATIONS` | `10` | `validator.rs` | Maximum animations per motion |
| `MAX_DIMENSION` | `10000` | `validator.rs` | Maximum output dimension (pixels) |

---

## 25. Security Considerations

### 25.1 Input Validation

All inputs from AITL are validated before use:
- `motion_type` strings are checked against the preset registry (`UnknownPreset` if not found).
- Keyframe values are bounds-checked (`OutOfRange` for out of bounds).
- Output dimensions are validated (`InvalidDimensions` for zero-size or excessive allocation).
- Rotation values are checked against `MAX_ROTATION` degrees.

### 25.2 Resource Limits

| Resource | Limit | Enforcement |
|---|---|---|
| Output pixel count | 10000 × 10000 = 100M pixels | `InvalidDimensions` error |
| Output memory | 100M × 4 bytes = 400 MB | Bounded by dimension check |
| Keyframe count | 100 per animation | `OutOfRange` error |
| Animation count | 10 per motion | `OutOfRange` error |
| Transform matrix inversion | Determinant > ε | `DegenerateTransform` |

### 25.3 No Unsafe Code

The motion engine contains zero `unsafe` blocks. All operations use safe Rust.

### 25.4 No Secrets

The motion engine handles no secrets, credentials, or PII.

---

## 26. Testing Strategy

### 26.1 Unit Tests (Target: ≥ 250)

| Module | Test Categories | Est. Count |
|---|---|---|
| `presets.rs` | All 8 presets resolve, unknown preset error, preset keyframe values, easing application | 30 |
| `compute.rs` | Frame 0, last frame, mid-frame, out-of-range clamp, zero frames, single frame, all presets, CameraMotion.1, easing per-preset | 40 |
| `apply.rs` | Identity transform, zoom in/out, pan, rotation, bilinear accuracy, edge pixels, zero determinant, zero dimensions, oversized output, pixel comparison | 35 |
| `pipeline.rs` | End-to-end per frame, batch evaluation, static motion, error propagation | 20 |
| `motion.rs` | (existing 128+ tests) compose, evaluate, evaluate_at_frame, golden values | 128 |
| `interpolator.rs` | (existing tests) property interpolation, bracketing, edge cases | 30 |
| `easing.rs` | (existing tests) all easing functions, bezier, boundary values | 20 |
| `transform.rs` | (existing tests) matrix operations, from_transform, determinant | 20 |
| `validator.rs` | (existing tests + new) animation validation, preset validation, camera motion validation | 20 |
| `error.rs` | (existing tests) error display, conversion to RenderError | 5 |
| **Total** | | **≥ 348** |

### 26.2 Integration Tests

| Test | Description |
|---|---|
| Full pipeline: static → warped | CameraMotion("static") → identity → pixel-exact |
| Full pipeline: ken-burns-in → warped | Known input → known transform → known output |
| Full pipeline: CameraMotion.1 → warped | Keyframe interpolation → pixel comparison |
| Multi-preset batch | All 8 presets → verify no panics, valid transforms |
| Error propagation | Invalid input → MotionError → RenderError |
| Cross-frame continuity | Frame N and N+1 transforms are smooth (no jumps) |

### 26.3 Golden File Tests

Use `insta` crate for snapshot testing:

```rust
#[test]
fn ken_burns_slow_in_frame_360_snapshot() {
    let motion = CameraMotion { motion_type: "ken-burns-slow-in".into(), .. };
    let transform = compute_frame_transform(&motion, 360, 720, 24).unwrap();
    insta::assert_debug_snapshot!(transform);
}
```

Snapshot files stored in `renderer/crates/renderer-motion/tests/snapshots/`.

### 26.4 Determinism Tests

| Test | Description |
|---|---|
| `compute_deterministic_same_input` | Same inputs → same Transform (100 runs) |
| `compute_deterministic_cross_call` | Two separate MotionEngine instances → same result |
| `apply_deterministic_same_input` | Same inputs → same pixel buffer (100 runs) |
| `batch_deterministic_order` | Sequential and batch evaluation → same results |
| `golden_file_deterministic` | Snapshot matches across test runs |

### 26.5 Performance Tests

Use `criterion` crate for benchmarking:

```rust
fn bench_compute_single_frame(c: &mut Criterion) {
    let motion = ken_burns_slow_in();
    c.bench_function("compute_frame_transform_1080p", |b| {
        b.iter(|| compute_frame_transform(&motion, 360, 720, 24))
    });
}

fn bench_apply_motion_1080p(c: &mut Criterion) {
    let source = load_test_image_1080p();
    let transform = test_transform();
    c.bench_function("apply_motion_1080p", |b| {
        b.iter(|| apply_motion(&source, &transform, (1920, 1080)))
    });
}
```

### 26.6 Edge Case Tests

| Edge Case | Expected Behavior |
|---|---|
| `total_frames == 0` | Return identity transform |
| `total_frames == 1` | Return transform at t=0.0 |
| `frame_index > total_frames` | Clamp to last frame |
| Empty keyframes vector | Return identity transform |
| Single keyframe | Return that keyframe's value (constant) |
| Scale == 0.0 | `NegativeScale` error |
| NaN in keyframe value | `TransformError` error |
| Infinity in keyframe value | `TransformError` error |
| All keyframes at same time | `DuplicateTimestamp` error |
| Rotation > 360° | `OutOfRange` error |
| Scale == 10.0 (max) | Accept (boundary) |
| Scale == 10.1 (over max) | `OutOfRange` error |

### 26.7 Architecture Tests

Following the project convention, architecture compliance tests verify:

```rust
#[test]
fn no_forbidden_imports() {
    // Verify renderer-motion does not import:
    // - renderer-compositor, renderer-effects, renderer-cli
    // - Any C++ FFI
    // - Any async runtime
    // - Any network crate
    // - Any randomness crate
}

#[test]
fn no_todo_fixme_hack() {
    // Scan source for TODO, FIXME, HACK, todo!, unimplemented!, println!
}

#[test]
fn all_public_types_debug() {
    // Verify all public types implement Debug
}

#[test]
fn no_unsafe_in_hot_path() {
    // Verify no unsafe blocks in compute.rs and apply.rs
}

#[test]
fn no_global_mutable_state() {
    // Verify no static mut or lazy_static with interior mutability
}
```

---

## 27. Benchmark Strategy

### 27.1 Benchmarks

| Benchmark | Target | Crate |
|---|---|---|
| `compute_frame_transform` (single) | < 1 ms | `criterion` |
| `apply_motion` (1920×1080) | < 15 ms | `criterion` |
| `apply_motion` (3840×2160) | < 60 ms | `criterion` |
| `resolve_motion` (preset lookup) | < 10 µs | `criterion` |
| `MotionPipeline::process_frame` (end-to-end) | < 20 ms | `criterion` |
| `MotionPipeline::evaluate_range` (720 frames) | < 700 ms | `criterion` |

### 27.2 Benchmark Configuration

```rust
// Criterion configuration
criterion_group! {
    name = benches;
    config = Criterion::default()
        .measurement_time(Duration::from_secs(10))
        .sample_size(100);
    targets = bench_compute, bench_apply, bench_resolve, bench_pipeline
}
```

### 27.3 Regression Detection

Benchmarks run in CI on every PR. Results are compared against the baseline. A regression > 20% fails the CI check.

---

## 28. Quality Gates

### 28.1 Rust Quality Gates

```bash
# Format check
cargo fmt --check --all

# Lint (zero warnings)
cargo clippy --all-targets -- -D warnings

# Tests (all pass)
cargo test --manifest-path renderer/Cargo.toml --release

# Benchmarks (within targets)
cargo bench --manifest-path renderer/Cargo.toml

# Architecture audit (no forbidden patterns)
# Verified by unit tests in lib.rs
```

### 28.2 Architecture Audit Rules

| Rule | Enforcement |
|---|---|
| No `unsafe` in compute/apply | Compile-time + test |
| No `unwrap()` in production paths | clippy `unwrap_used` lint |
| No `println!` | clippy `print_stdout` lint |
| No `todo!()`, `unimplemented!()` | clippy + source scan test |
| No mutable global state | Source scan test |
| No forbidden crate imports | Source scan test |
| No TODO/FIXME/HACK in source | Source scan test |
| All public types `Debug` | Compile-time derive + test |
| All public items documented | `#![warn(missing_docs)]` |
| Deterministic output | Cross-run equality test |

### 28.3 Python Quality Gates (N/A)

This milestone is pure Rust. No Python code is modified.

---

## 29. Milestones

### M4.1 — Preset Registry and Resolve

**Scope:** `presets.rs`, `validator.rs` extensions.

- Implement `PRESET_REGISTRY` with all 8 AITL named presets.
- Implement `resolve_motion()` public function.
- Implement CameraMotion.1 keyframe-to-Animation conversion.
- Implement `validate_camera_motion()` and `validate_preset()`.
- Unit tests for all presets, error cases, and edge cases.

**Deliverables:** `presets.rs` with ≥ 30 tests. Existing tests still pass.

### M4.2 — Compute Transform

**Scope:** `compute.rs`, `motion.rs` extensions.

- Implement `compute_frame_transform()` public function.
- Implement `frame_to_normalized_time()` helper.
- Implement `resolve_camera_motion_1()` for keyframe-based motion.
- Extend `MotionEngine` with `evaluate_many()` for batch evaluation.
- Unit tests for all frame positions, edge cases, and all presets.
- Golden file snapshots for preset transform values.

**Deliverables:** `compute.rs` with ≥ 40 tests. Snapshot files.

### M4.3 — Apply Motion (Pixel Warping)

**Scope:** `apply.rs`, `transform.rs` extensions.

- Implement `apply_motion()` public function.
- Implement `apply_motion_into()` for buffer reuse.
- Implement `transform_to_matrix()` and `inverse_matrix()`.
- Implement `bilinear_sample()` for sub-pixel accuracy.
- Implement `clamp_coord()` for boundary handling.
- Unit tests for identity, zoom, pan, rotation, edge pixels, accuracy.
- Criterion benchmarks for 1080p and 4K.

**Deliverables:** `apply.rs` with ≥ 35 tests. Benchmarks within targets.

### M4.4 — Pipeline Integration

**Scope:** `pipeline.rs`, `snapshot.rs`.

- Implement `MotionPipeline` struct.
- Implement `process_frame()` end-to-end.
- Implement `evaluate_range()` for batch evaluation.
- Implement `MotionSnapshot` for debugging.
- Integration tests: full pipeline per-frame evaluation.
- Determinism tests: cross-run equality, cross-call equality.
- Error propagation tests: invalid input → MotionError → RenderError.

**Deliverables:** `pipeline.rs` with ≥ 20 tests. `snapshot.rs` with tests.

### M4.5 — Production Hardening

**Scope:** All files, comprehensive testing, benchmarks.

- Architecture audit tests (forbidden imports, unsafe, TODO/FIXME, global state).
- Determinism tests (100-run equality, cross-frame continuity).
- Stress tests (1000-segment batch, maximum keyframe counts).
- Performance benchmarks (all targets met).
- Edge case tests (all boundary conditions).
- Golden file snapshots (all presets, key frame positions).
- Documentation (README, docstrings on all public items).
- CHANGELOG and SESSION_LOG updates.

**Deliverables:** ≥ 250 total tests across crate. All quality gates green.

---

## 30. Acceptance Criteria

### Functional

1. **AC-1:** `compute_frame_transform` returns correct `Transform` for each of the 8 named presets at frame 0, mid-frame, and last frame.
2. **AC-2:** `compute_frame_transform` returns correct `Transform` for CameraMotion.1 keyframe-based definitions.
3. **AC-3:** `apply_motion` produces a valid `RgbaImage` of the specified output size for any valid `Transform`.
4. **AC-4:** `apply_motion` with identity transform produces pixel-identical output to the source (within crop/scale bounds).
5. **AC-5:** `resolve_motion` correctly resolves all 8 named presets and returns `UnknownPreset` for unknown strings.
6. **AC-6:** `MotionPipeline::process_frame` completes end-to-end: CameraMotion → Transform → warped RgbaImage.
7. **AC-7:** `MotionPipeline::evaluate_range` returns the correct number of transforms for any frame range.
8. **AC-8:** Unknown `motion_type` with no keyframes returns `MotionError::UnknownPreset`.
9. **AC-9:** Empty keyframes returns an identity `Transform` (no motion).
10. **AC-10:** `total_frames == 0` returns identity transform without error.
11. **AC-11:** Frame index clamping works correctly (beyond range → last frame).
12. **AC-12:** All `MotionError` variants map correctly to `RenderError` via `From` trait.

### Non-Functional

13. **AC-13:** `compute_frame_transform` completes in < 1 ms for a single call (measured via criterion).
14. **AC-14:** `apply_motion` completes in < 15 ms for 1920×1080 output (measured via criterion).
15. **AC-15:** `apply_motion` completes in < 60 ms for 3840×2160 output (measured via criterion).
16. **AC-16:** Memory per `apply_motion` call is < 10 MB for 1080p (measured via peak RSS delta).
17. **AC-17:** Bilinear sampling error is ≤ 1/256 per channel against nearest-neighbor reference (verified by unit test).

### Quality

18. **AC-18:** `cargo fmt --check --all` produces zero changes.
19. **AC-19:** `cargo clippy --all-targets -- -D warnings` produces zero warnings.
20. **AC-20:** `cargo test --manifest-path renderer/Cargo.toml --release` — all tests pass (0 failures).
21. **AC-21:** Total test count across `renderer-motion` crate is ≥ 250.
22. **AC-22:** No `unsafe` blocks in `compute.rs` or `apply.rs` (verified by architecture audit test).
23. **AC-23:** No `TODO`, `FIXME`, `HACK`, `todo!()`, `unimplemented!()`, or `println!()` in production source (verified by source scan test).
24. **AC-24:** No forbidden crate imports (`rand`, `reqwest`, `tokio`, `async-std`) (verified by source scan test).
25. **AC-25:** All public functions and types have doc comments (verified by `#![warn(missing_docs)]`).
26. **AC-26:** Determinism test passes: 100 consecutive calls produce identical `Transform` values.
27. **AC-27:** All golden file snapshots match (verified by `cargo insta test`).

---

## 31. Deliverables

### Source Files

| File | Status | Lines (est.) |
|---|---|---|
| `renderer/crates/renderer-motion/src/presets.rs` | NEW | ~300 |
| `renderer/crates/renderer-motion/src/compute.rs` | NEW | ~250 |
| `renderer/crates/renderer-motion/src/apply.rs` | NEW | ~400 |
| `renderer/crates/renderer-motion/src/pipeline.rs` | NEW | ~150 |
| `renderer/crates/renderer-motion/src/snapshot.rs` | NEW | ~100 |
| `renderer/crates/renderer-motion/src/motion.rs` | EXTENDED | +50 |
| `renderer/crates/renderer-motion/src/interpolator.rs` | EXTENDED | +30 |
| `renderer/crates/renderer-motion/src/validator.rs` | EXTENDED | +80 |
| `renderer/crates/renderer-motion/src/lib.rs` | EXTENDED | +40 |
| **Total new/modified** | | **~1,400** |

### Test Files

| File | Status | Tests (est.) |
|---|---|---|
| `renderer/crates/renderer-motion/src/presets.rs` (inline) | NEW | 30 |
| `renderer/crates/renderer-motion/src/compute.rs` (inline) | NEW | 40 |
| `renderer/crates/renderer-motion/src/apply.rs` (inline) | NEW | 35 |
| `renderer/crates/renderer-motion/src/pipeline.rs` (inline) | NEW | 20 |
| `renderer/crates/renderer-motion/src/motion.rs` (existing) | EXISTING | 128 |
| Other existing inline tests | EXISTING | 70 |
| Architecture audit tests | NEW | 5 |
| **Total tests** | | **≥ 348** |

### Snapshot Files

| File | Purpose |
|---|---|
| `tests/snapshots/presets__ken_burns_slow_in_frame_0.snap` | Preset transform at frame 0 |
| `tests/snapshots/presets__ken_burns_slow_in_frame_360.snap` | Preset transform at mid-frame |
| `tests/snapshots/presets__ken_burns_slow_in_frame_719.snap` | Preset transform at last frame |
| `tests/snapshots/compute__camera_motion_1_keyframes.snap` | Keyframe interpolation |
| `tests/snapshots/compute__static_motion.snap` | Static motion identity |

### Documentation

| File | Change |
|---|---|
| `CHANGELOG.md` | Add TASK-024 entry |
| `CURRENT_STATE.md` | Update version, sprint, milestones |
| `ROADMAP_STATUS.md` | Update Motion Engine status |
| `docs/history/SESSION_LOG.md` | Add session entries per milestone |
| `renderer/crates/renderer-motion/README.md` | Update with new APIs |

---

## 32. Definition of Done

This task is considered **DONE** when all of the following are true:

- [ ] All 27 acceptance criteria met
- [ ] All ≥ 250 tests pass (`cargo test --release`)
- [ ] `cargo fmt --check --all` — zero changes
- [ ] `cargo clippy --all-targets -- -D warnings` — zero warnings
- [ ] `cargo bench` — all benchmarks within performance targets
- [ ] All golden file snapshots match
- [ ] No `unsafe` in compute/apply hot paths
- [ ] No `TODO`, `FIXME`, `HACK`, `todo!()`, `unimplemented!()`, `println!()` in production source
- [ ] All public API functions have doc comments
- [ ] `MODULES.md` updated (Motion Engine section)
- [ ] `CHANGELOG.md` updated with TASK-024 entry
- [ ] `CURRENT_STATE.md` updated
- [ ] `ROADMAP_STATUS.md` updated
- [ ] `SESSION_LOG.md` updated with milestone entries
- [ ] `README.md` updated for `renderer-motion` crate
- [ ] Task spec status set to DONE
- [ ] Changes pushed to remote with `v0.37.0` tag (or appropriate version)

---

## 33. Self Review Checklist

Before requesting review, the implementer must verify:

- [ ] All functional requirements (FR-1 through FR-12) implemented
- [ ] All non-functional requirements (NFR-13 through NFR-17) addressed
- [ ] No TODOs, placeholders, or dead code left in source files
- [ ] No `print()` or debug statements left
- [ ] All exceptions handled appropriately (no silent failures)
- [ ] Logging added at appropriate levels
- [ ] Input validation complete (all CameraMotion fields validated)
- [ ] Edge cases considered (empty, zero, max, boundary values)
- [ ] Documentation updated (CHANGELOG, MODULES.md, SESSION_LOG, README)
- [ ] Test coverage adequate (≥ 250 tests, all public functions covered)
- [ ] Tests pass on clean build
- [ ] Code follows project conventions (Rust Edition 2021, thiserror, serde, tracing)
- [ ] Benchmarks within performance targets
- [ ] Determinism verified (cross-run equality tests)
- [ ] Architecture audit tests pass
- [ ] No backward dependencies created

---

## 34. Session Log Update Requirements

Before committing each milestone, add an entry to `docs/history/SESSION_LOG.md` using this format:

```
# Session 0XX

**Date:** YYYY-MM-DD

## Sprint
Sprint 7

## Goal
TASK-024 Milestone M4.X — (milestone name)

## Completed
- (bullet list of what was implemented)
- (test counts, quality gate results)

## Key Decisions
- (any architectural or implementation decisions)

## Quality Gates
| Gate | Result |
|---|---|
| cargo fmt | Clean |
| cargo clippy | Clean |
| cargo test | N passed, 0 failed |
| cargo bench | Within targets |

## Files Modified
| File | Change |
|---|---|
| (file) | (description) |

## Current Status
TASK-024 M4.X — COMPLETE. (summary).
```

---

## 35. Suggested Commit Message

```
v0.37.0: complete TASK-024 — Motion Engine

- Implement compute_frame_transform() and apply_motion() public APIs
- Implement AITL CameraMotion preset registry (8 presets)
- Implement CameraMotion.1 keyframe interpolation
- Implement MotionPipeline for per-frame orchestration
- Implement bilinear affine warping with sub-pixel accuracy
- Add MotionSnapshot for deterministic debugging
- 348+ tests covering presets, computation, warping, pipeline, determinism
- All quality gates clean (fmt, clippy, test, bench)
- Determinism verified across 100-run equality tests
```

---

## 36. Risks

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| Bilinear interpolation performance at 4K | Medium | High | Optimize with SIMD (f32x4) if needed; 1080p is primary target |
| Floating-point precision loss in long animations | Low | Medium | Use `f64` throughout; clamp accumulated rotation |
| Preset curve values may need tuning after visual review | High | Low | Presets are data, not code — easy to adjust |
| `apply_motion` may be bottleneck in render pipeline | Medium | Medium | Profile early; consider `apply_motion_into` for buffer reuse |
| Cross-platform determinism divergence in bilinear math | Low | Critical | Use only `f64` ops; avoid platform-specific intrinsics |
| CameraMotion.1 schema ambiguity in AITL spec | Low | Medium | Follow AITL_SPEC.md §11 exactly; add validation tests |

---

## 37. Architecture Rules

### Absolute Rules

1. `renderer-motion` depends ONLY on `renderer-core`. No other crate dependencies.
2. No `unsafe` code in `compute.rs` or `apply.rs`.
3. No global mutable state. `PRESET_REGISTRY` is `Lazy` (immutable after init).
4. No randomness (`rand` crate forbidden).
5. No network access (`reqwest`, `hyper` forbidden).
6. No async runtime (`tokio`, `async-std` forbidden).
7. No Python bindings or FFI.
8. All public functions return `Result<T, MotionError>` or values (never panic).
9. All public types implement `Debug`, `Clone`, `Serialize`, `Deserialize`.
10. All public items have doc comments.

### Forbidden Imports (in renderer-motion)

| Crate | Reason |
|---|---|
| `rand` | Determinism requirement |
| `reqwest` / `hyper` / `ureq` | No network |
| `tokio` / `async-std` / `smol` | No async |
| `pyo3` / `rustpython` | No Python bindings |
| `renderer-compositor` | Dependency direction |
| `renderer-effects` | Dependency direction |
| `renderer-cli` | Dependency direction |
| `renderer-timeline` | Dependency direction |
| `renderer-subtitle` | Dependency direction |
| `renderer-audio` | Dependency direction |
| `renderer-encoder` | Dependency direction |
| `renderer-exporter` | Dependency direction |

### Allowed Imports

| Crate | Purpose |
|---|---|
| `renderer-core` | Error types, project model, config |
| `serde` / `serde_json` | Serialization |
| `thiserror` | Error derivation |
| `tracing` | Structured logging |
| `indexmap` | Deterministic map iteration |
| `once_cell` | Lazy static initialization (preset registry) |
| `image` | RgbaImage type (from workspace, used by apply_motion) |
| `criterion` | Benchmarks (dev-dependency only) |
| `insta` | Snapshot testing (dev-dependency only) |

---

## 38. Future Extensions

| Extension | Depends On | Priority | Notes |
|---|---|---|---|
| 3D perspective transforms | Depth maps in AITL | Low | Camera z-axis, vanishing points |
| Motion blur | Multi-sample accumulation | Medium | 4-8 sub-samples per frame |
| Depth-of-field | Depth maps + blur kernel | Low | Bokeh simulation |
| GPU-accelerated warping | Vulkan/Metal/WebGPU | Low | CUDA/Metal compute shaders |
| Bezier easing preview | UI tooling | Low | Visual curve editor |
| Physics-based easing | Spring simulation | Low | Mass, stiffness, damping |
| Per-pixel velocity field | Optical flow | Low | Advanced motion effects |
| Easing function library | Community contributions | Low | Plugin-style easing registration |

---

## 39. Recommended Next Step

**Start with M4.1 — Preset Registry and Resolve.**

This milestone is the foundation for all subsequent work. It establishes:
- The preset data structures that M4.2 consumes.
- The `resolve_motion()` function that M4.2's `compute_frame_transform()` calls.
- The validation extensions that all later milestones rely on.
- The test infrastructure (fixtures, helpers) that M4.2–M4.5 reuse.

M4.1 has no external dependencies beyond what already exists in the crate. It can be implemented and tested in isolation. Estimated effort: 1–2 days.

---

*End of specification.*
