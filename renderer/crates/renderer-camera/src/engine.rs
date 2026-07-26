//! Camera engine.
//!
//! The [`CameraEngine`] is the top-level entry point for computing
//! camera transforms. It is entirely **stateless** — each call takes
//! a path and a time point and returns a deterministic result.
//!
//! # Architecture
//!
//! ```text
//! CameraPath ──→ CameraEngine::evaluate() ──→ CameraState
//!                     │
//!                     ├── CameraInterpolation (keyframe interpolation)
//!                     ├── TransformBuilder   (matrix composition)
//!                     └── CameraValidator    (pre-flight checks)
//! ```
//!
//! # Examples
//!
//! ```
//! use renderer_camera::engine::CameraEngine;
//! use renderer_camera::presets::CameraPresets;
//!
//! let path = CameraPresets::ken_burns_slow_in(3.0);
//! let state = CameraEngine::evaluate(&path, 1.5).unwrap();
//! assert!(state.zoom >= 1.0 && state.zoom <= 1.3);
//! ```

use crate::errors::CameraError;
use crate::interpolation::CameraInterpolation;
use crate::models::{CameraPath, CameraState, CameraTransform};
use crate::transforms::TransformBuilder;
use crate::validator::CameraValidator;

/// Top-level camera evaluation engine.
///
/// All methods are stateless and deterministic. The engine validates
/// inputs before evaluation and returns specific errors for invalid data.
#[derive(Debug)]
pub struct CameraEngine;

impl CameraEngine {
    /// Evaluates a camera path at a specific time.
    ///
    /// Returns the [`CameraState`] at the given time by interpolating
    /// between keyframes.
    ///
    /// # Errors
    ///
    /// Returns [`CameraError`] if the path is invalid or the time
    /// is negative.
    pub fn evaluate(path: &CameraPath, time: f64) -> Result<CameraState, CameraError> {
        if time < 0.0 {
            return Err(CameraError::InvalidKeyframe {
                message: format!("evaluation time must be non-negative, got {time}"),
            });
        }

        CameraValidator::validate_camera_path(path)?;
        let state = CameraInterpolation::interpolate(path, time)?;
        Ok(state)
    }

    /// Evaluates a camera path for multiple time points.
    ///
    /// Returns a vector of [`CameraState`] values, one per input time.
    /// All times must be non-negative.
    pub fn evaluate_many(
        path: &CameraPath,
        times: &[f64],
    ) -> Result<Vec<CameraState>, CameraError> {
        CameraValidator::validate_camera_path(path)?;

        let mut states = Vec::with_capacity(times.len());
        for &t in times {
            if t < 0.0 {
                return Err(CameraError::InvalidKeyframe {
                    message: format!("evaluation time must be non-negative, got {t}"),
                });
            }
            states.push(CameraInterpolation::interpolate(path, t)?);
        }
        Ok(states)
    }

    /// Converts a camera state to a [`CameraTransform`].
    pub fn state_to_transform(state: &CameraState) -> CameraTransform {
        TransformBuilder::state_to_transform(state)
    }

    /// Evaluates a camera path and returns the transform directly.
    pub fn evaluate_transform(
        path: &CameraPath,
        time: f64,
    ) -> Result<CameraTransform, CameraError> {
        let state = Self::evaluate(path, time)?;
        Ok(Self::state_to_transform(&state))
    }

    /// Composes multiple camera states into a single state.
    pub fn compose(states: &[CameraState]) -> CameraState {
        TransformBuilder::compose(states)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::CameraMovementType;
    use crate::presets::CameraPresets;

    // ------------------------------------------------------------------
    // evaluate tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_static_path() {
        let path = CameraPresets::static_preset();
        let state = CameraEngine::evaluate(&path, 0.0).unwrap();
        assert!(state.is_identity());
    }

    #[test]
    fn evaluate_at_start() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let state = CameraEngine::evaluate(&path, 0.0).unwrap();
        assert!((state.zoom - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_at_end() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let state = CameraEngine::evaluate(&path, 3.0).unwrap();
        assert!((state.zoom - 1.3).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_at_midpoint() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let state = CameraEngine::evaluate(&path, 1.5).unwrap();
        assert!(state.zoom > 1.0 && state.zoom < 1.3);
    }

    #[test]
    fn evaluate_beyond_duration_clamps() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let state = CameraEngine::evaluate(&path, 10.0).unwrap();
        assert!((state.zoom - 1.3).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_negative_time_fails() {
        let path = CameraPresets::static_preset();
        let result = CameraEngine::evaluate(&path, -1.0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InvalidKeyframe { message } => {
                assert!(message.contains("non-negative"))
            }
            other => panic!("expected InvalidKeyframe, got {other:?}"),
        }
    }

    #[test]
    fn evaluate_empty_path_fails() {
        let path = CameraPath::new(CameraMovementType::Static, vec![]);
        let result = CameraEngine::evaluate(&path, 0.0);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // evaluate_many tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_many_multiple_times() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let times = [0.0, 1.0, 2.0, 3.0];
        let states = CameraEngine::evaluate_many(&path, &times).unwrap();
        assert_eq!(states.len(), 4);
        // States should be monotonically increasing zoom
        assert!(states[0].zoom < states[1].zoom);
        assert!(states[1].zoom < states[2].zoom);
        assert!(states[2].zoom < states[3].zoom);
    }

    #[test]
    fn evaluate_many_empty_times() {
        let path = CameraPresets::static_preset();
        let states = CameraEngine::evaluate_many(&path, &[]).unwrap();
        assert!(states.is_empty());
    }

    #[test]
    fn evaluate_many_negative_time_fails() {
        let path = CameraPresets::static_preset();
        let result = CameraEngine::evaluate_many(&path, &[0.0, -1.0]);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // transform tests
    // ------------------------------------------------------------------

    #[test]
    fn state_to_transform() {
        let state = CameraState::new([0.3, 0.7], 1.5, 45.0);
        let t = CameraEngine::state_to_transform(&state);
        assert!((t.position[0] - 0.3).abs() < f64::EPSILON);
        assert!((t.position[1] - 0.7).abs() < f64::EPSILON);
        assert!((t.zoom - 1.5).abs() < f64::EPSILON);
        assert!((t.rotation - 45.0).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_transform() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let t = CameraEngine::evaluate_transform(&path, 0.0).unwrap();
        assert!((t.zoom - 1.0).abs() < f64::EPSILON);
        assert!(t.visible);
    }

    // ------------------------------------------------------------------
    // compose tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_empty() {
        let result = CameraEngine::compose(&[]);
        assert_eq!(result, CameraState::default());
    }

    #[test]
    fn compose_single() {
        let state = CameraState::new([0.3, 0.7], 1.5, 45.0);
        let result = CameraEngine::compose(&[state]);
        assert_eq!(result, state);
    }

    // ------------------------------------------------------------------
    // determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_deterministic() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        let s1 = CameraEngine::evaluate(&path, 1.5).unwrap();
        let s2 = CameraEngine::evaluate(&path, 1.5).unwrap();
        assert_eq!(s1, s2);
    }

    #[test]
    fn evaluate_many_deterministic() {
        let path = CameraPresets::drift(2.0);
        let times = [0.0, 0.5, 1.0, 1.5, 2.0];
        let r1 = CameraEngine::evaluate_many(&path, &times).unwrap();
        let r2 = CameraEngine::evaluate_many(&path, &times).unwrap();
        assert_eq!(r1, r2);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_engine_module() {
        let source = include_str!("engine.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "engine.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("engine.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "engine.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("engine.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "engine.rs must not contain println! in production code"
        );
    }
}
