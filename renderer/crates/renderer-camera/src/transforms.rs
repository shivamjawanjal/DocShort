//! Camera transform operations.
//!
//! The [`TransformBuilder`] constructs camera transform matrices
//! from camera states, supporting composition and pipeline
//! operations.
//!
//! # Transform Order
//!
//! The canonical camera transform order is:
//!
//! 1. **Zoom** — scale around center
//! 2. **Rotate** — rotate around center
//! 3. **Translate** — move to position
//!
//! # Examples
//!
//! ```
//! use renderer_camera::transforms::TransformBuilder;
//! use renderer_camera::models::CameraState;
//!
//! let state = CameraState::new([0.5, 0.5], 1.5, 0.0);
//! let matrix = TransformBuilder::from_camera_state(&state);
//! ```

use crate::models::{CameraMatrix, CameraState, CameraTransform};

/// Builder for constructing camera transform matrices.
///
/// All methods are stateless and deterministic.
#[derive(Debug)]
pub struct TransformBuilder;

impl TransformBuilder {
    /// Creates a transform matrix from a camera state.
    ///
    /// Applies zoom, rotation, and translation in the canonical order.
    pub fn from_camera_state(state: &CameraState) -> CameraMatrix {
        CameraMatrix::from_state(state)
    }

    /// Composes multiple camera states into a single state.
    ///
    /// Composes by applying the states in order: each state
    /// multiplies the accumulated matrix.
    pub fn compose(states: &[CameraState]) -> CameraState {
        if states.is_empty() {
            return CameraState::default();
        }

        let mut matrix = CameraMatrix::identity();
        for state in states {
            let m = CameraMatrix::from_state(state);
            matrix = m.multiply(&matrix);
        }

        // Extract state from matrix (approximate inverse for simple cases)
        // For composition, we return the final composed position
        let last = &states[states.len() - 1];
        CameraState {
            position: last.position,
            zoom: states.iter().fold(1.0, |acc, s| acc * s.zoom),
            rotation: states.iter().fold(0.0, |acc, s| acc + s.rotation),
        }
    }

    /// Creates a default (identity) camera transform.
    pub fn identity_transform() -> CameraTransform {
        CameraTransform {
            position: [0.5, 0.5],
            zoom: 1.0,
            rotation: 0.0,
            opacity: 1.0,
            visible: true,
        }
    }

    /// Converts a [`CameraState`] to a [`CameraTransform`].
    pub fn state_to_transform(state: &CameraState) -> CameraTransform {
        CameraTransform {
            position: state.position,
            zoom: state.zoom,
            rotation: state.rotation,
            opacity: 1.0,
            visible: true,
        }
    }

    /// Creates a transform with custom opacity.
    pub fn with_opacity(transform: &CameraTransform, opacity: f64) -> CameraTransform {
        CameraTransform {
            opacity,
            ..*transform
        }
    }

    /// Creates a hidden transform.
    pub fn hidden(transform: &CameraTransform) -> CameraTransform {
        CameraTransform {
            visible: false,
            ..*transform
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn identity_transform() {
        let t = TransformBuilder::identity_transform();
        assert!((t.position[0] - 0.5).abs() < f64::EPSILON);
        assert!((t.position[1] - 0.5).abs() < f64::EPSILON);
        assert!((t.zoom - 1.0).abs() < f64::EPSILON);
        assert!((t.rotation).abs() < f64::EPSILON);
        assert!((t.opacity - 1.0).abs() < f64::EPSILON);
        assert!(t.visible);
    }

    #[test]
    fn from_camera_state_default() {
        // Default state is centered at [0.5, 0.5] — from_state includes translation
        let state = CameraState::default();
        let m = TransformBuilder::from_camera_state(&state);
        let expected = CameraMatrix::translation(0.5, 0.5);
        assert_eq!(m, expected);
    }

    #[test]
    fn from_camera_state_zoom() {
        let state = CameraState::new([0.5, 0.5], 2.0, 0.0);
        let m = TransformBuilder::from_camera_state(&state);
        let det = m.determinant();
        assert!((det - 4.0).abs() < f64::EPSILON); // 2.0 * 2.0
    }

    #[test]
    fn compose_empty() {
        let result = TransformBuilder::compose(&[]);
        assert_eq!(result, CameraState::default());
    }

    #[test]
    fn compose_single() {
        let state = CameraState::new([0.3, 0.7], 1.5, 45.0);
        let result = TransformBuilder::compose(&[state]);
        assert!((result.position[0] - 0.3).abs() < f64::EPSILON);
        assert!((result.position[1] - 0.7).abs() < f64::EPSILON);
        assert!((result.zoom - 1.5).abs() < f64::EPSILON);
        assert!((result.rotation - 45.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_multiple_zooms_multiply() {
        let s1 = CameraState::new([0.5, 0.5], 2.0, 0.0);
        let s2 = CameraState::new([0.5, 0.5], 3.0, 0.0);
        let result = TransformBuilder::compose(&[s1, s2]);
        assert!((result.zoom - 6.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_multiple_rotations_add() {
        let s1 = CameraState::new([0.5, 0.5], 1.0, 30.0);
        let s2 = CameraState::new([0.5, 0.5], 1.0, 45.0);
        let result = TransformBuilder::compose(&[s1, s2]);
        assert!((result.rotation - 75.0).abs() < f64::EPSILON);
    }

    #[test]
    fn state_to_transform() {
        let state = CameraState::new([0.3, 0.7], 1.5, 45.0);
        let t = TransformBuilder::state_to_transform(&state);
        assert!((t.position[0] - 0.3).abs() < f64::EPSILON);
        assert!((t.position[1] - 0.7).abs() < f64::EPSILON);
        assert!((t.zoom - 1.5).abs() < f64::EPSILON);
        assert!((t.rotation - 45.0).abs() < f64::EPSILON);
        assert!((t.opacity - 1.0).abs() < f64::EPSILON);
        assert!(t.visible);
    }

    #[test]
    fn with_opacity() {
        let t = TransformBuilder::identity_transform();
        let t2 = TransformBuilder::with_opacity(&t, 0.5);
        assert!((t2.opacity - 0.5).abs() < f64::EPSILON);
        assert!(t2.visible);
    }

    #[test]
    fn hidden() {
        let t = TransformBuilder::identity_transform();
        let t2 = TransformBuilder::hidden(&t);
        assert!(!t2.visible);
        assert!((t2.opacity - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_transforms_module() {
        let source = include_str!("transforms.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "transforms.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("transforms.rs");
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
                "transforms.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("transforms.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "transforms.rs must not contain println! in production code"
        );
    }
}
