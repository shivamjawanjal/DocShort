//! # renderer-camera
//!
//! Camera engine crate for the DocShort renderer.
//!
//! Computes deterministic camera transforms from AITL camera motion
//! descriptions. Supports static, pan, zoom, dolly, orbit, tracking,
//! and custom keyframed camera movements.
//!
//! # Architecture
//!
//! The crate follows a **stateless engine** pattern:
//!
//! - **Engine** — top-level entry point, no internal state
//! - **Interpolation** — keyframe interpolation (linear + eased)
//! - **Transforms** — matrix composition and pipeline operations
//! - **Presets** — named camera motion presets
//! - **Validator** — input validation and sanity checks
//! - **Models** — data types (keyframes, paths, states, matrices)
//! - **Errors** — error types with IPC conversion
//!
//! # Determinism
//!
//! All evaluation functions are **pure deterministic** — the same
//! inputs always produce the same outputs. No randomness, no time
//! sources, no environment dependency.
//!
//! # Examples
//!
//! ```rust
//! use renderer_camera::engine::CameraEngine;
//! use renderer_camera::presets::CameraPresets;
//!
//! // Resolve a preset
//! let path = CameraPresets::ken_burns_slow_in(3.0);
//!
//! // Evaluate at a specific time
//! let state = CameraEngine::evaluate(&path, 1.5).unwrap();
//! assert!(state.zoom > 1.0 && state.zoom < 1.3);
//!
//! // Get the transform matrix
//! let transform = CameraEngine::evaluate_transform(&path, 0.0).unwrap();
//! assert!(transform.visible);
//! ```

pub mod engine;
pub mod errors;
pub mod interpolation;
pub mod models;
pub mod presets;
pub mod transforms;
pub mod validator;

#[cfg(test)]
mod tests;

/// Re-export key types for convenience.
pub use engine::CameraEngine;
pub use errors::CameraError;
pub use interpolation::CameraInterpolation;
pub use models::{
    CameraKeyframe, CameraMatrix, CameraMovementType, CameraPath, CameraState, CameraTransform,
};
pub use presets::CameraPresets;
pub use transforms::TransformBuilder;
pub use validator::CameraValidator;
