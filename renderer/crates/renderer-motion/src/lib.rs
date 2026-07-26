//! Motion engine — Ken Burns, pan, zoom, rotation, keyframe animation.
//!
//! `renderer-motion` computes per-frame animated transforms for image
//! clips. It is a pure computation crate with no rendering, compositing,
//! file I/O, or external dependencies beyond the allowed set.
//!
//! # Architecture
//!
//! The module hierarchy is:
//!
//! - [`error`] — Motion error types (`MotionError`)
//! - [`easing`] — Easing functions (linear, ease-in, ease-out, ease-in-out, bezier)
//! - [`transform`] — Transform and TransformMatrix types
//! - [`keyframe`] — Keyframe and KeyframeProperty definitions
//! - [`animation`] — Animation and AnimationType
//! - [`interpolator`] — Deterministic interpolation engine
//! - [`validator`] — Motion data validation
//! - [`motion`] — Top-level MotionEngine entry point
//!
//! # Quick Start
//!
//! ```ignore
//! use renderer_motion::motion::MotionEngine;
//! use renderer_motion::animation::{Animation, AnimationType};
//! use renderer_motion::keyframe::{Keyframe, KeyframeProperty};
//!
//! let animations = vec![
//!     Animation::new(
//!         AnimationType::Linear,
//!         vec![
//!             Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
//!             Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
//!         ],
//!     ),
//! ];
//!
//! let transform = MotionEngine::evaluate(&animations, 0.5)?;
//! assert!((transform.opacity - 0.5).abs() < 1e-10);
//! # Ok::<(), renderer_motion::error::MotionError>(())
//! ```
//!
//! # Determinism
//!
//! All output is deterministic — identical input always produces
//! identical output. The interpolation engine does not use any
//! randomness or floating-point non-determinism.

pub mod animation;
pub mod composition;
pub mod compute;
pub mod easing;
pub mod error;
pub mod interpolator;
pub mod keyframe;
pub mod motion;
pub mod presets;
pub mod transform;
pub mod validator;

#[cfg(test)]
mod tests;

// Re-exports for convenience
pub use animation::{Animation, AnimationType};
pub use composition::{CompositionOrder, TransformComposer};
pub use compute::{compute_frame_transform, frame_to_normalized_time, resolve_camera_motion_1};
pub use easing::{apply_easing, evaluate_easing, BezierControlPoints, EasingFunction};
pub use error::MotionError;
pub use interpolator::Interpolator;
pub use keyframe::{Keyframe, KeyframeProperty, PropertyType};
pub use motion::MotionEngine;
pub use presets::resolve_motion;
pub use transform::{CropRect, Transform, TransformMatrix};
pub use validator::{
    MotionValidator, MAX_ANIMATIONS, MAX_KEYFRAMES, MAX_ROTATION_DEGREES, MAX_SCALE, MIN_SCALE,
};
