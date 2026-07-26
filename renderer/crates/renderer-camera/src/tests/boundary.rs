//! Boundary condition tests.
//!
//! These tests verify correct behavior at the edges of valid input
//! ranges: minimum/maximum zoom, rotation extremes, zero time,
//! maximum keyframe count, etc.

use crate::engine::CameraEngine;
use crate::models::{CameraKeyframe, CameraMovementType, CameraPath, CameraState};
use crate::presets::CameraPresets;
use crate::validator::{CameraValidator, MAX_KEYFRAMES, MAX_ROTATION, MAX_ZOOM, MIN_ZOOM};

// ------------------------------------------------------------------
// Zoom boundaries
// ------------------------------------------------------------------

#[test]
fn zoom_at_minimum_boundary() {
    let path = CameraPath::new(
        CameraMovementType::Zoom,
        vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], MIN_ZOOM, 0.0),
            CameraKeyframe::new(1.0, [0.5, 0.5], MIN_ZOOM, 0.0),
        ],
    );
    let state = CameraEngine::evaluate(&path, 0.5).unwrap();
    assert!((state.zoom - MIN_ZOOM).abs() < f64::EPSILON);
}

#[test]
fn zoom_at_maximum_boundary() {
    let path = CameraPath::new(
        CameraMovementType::Zoom,
        vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], MAX_ZOOM, 0.0),
            CameraKeyframe::new(1.0, [0.5, 0.5], MAX_ZOOM, 0.0),
        ],
    );
    let state = CameraEngine::evaluate(&path, 0.5).unwrap();
    assert!((state.zoom - MAX_ZOOM).abs() < f64::EPSILON);
}

#[test]
fn zoom_below_minimum_fails() {
    let result = CameraValidator::validate_zoom(MIN_ZOOM - 0.01, 0);
    assert!(result.is_err());
}

#[test]
fn zoom_above_maximum_fails() {
    let result = CameraValidator::validate_zoom(MAX_ZOOM + 0.01, 0);
    assert!(result.is_err());
}

// ------------------------------------------------------------------
// Rotation boundaries
// ------------------------------------------------------------------

#[test]
fn rotation_at_360_boundary() {
    let path = CameraPath::new(
        CameraMovementType::Custom,
        vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, MAX_ROTATION),
            CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, MAX_ROTATION),
        ],
    );
    let state = CameraEngine::evaluate(&path, 0.5).unwrap();
    assert!((state.rotation - MAX_ROTATION).abs() < f64::EPSILON);
}

#[test]
fn rotation_at_negative_360_boundary() {
    let path = CameraPath::new(
        CameraMovementType::Custom,
        vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, -MAX_ROTATION),
            CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, -MAX_ROTATION),
        ],
    );
    let state = CameraEngine::evaluate(&path, 0.5).unwrap();
    assert!((state.rotation - (-MAX_ROTATION)).abs() < f64::EPSILON);
}

#[test]
fn rotation_beyond_360_fails() {
    let result = CameraValidator::validate_rotation(MAX_ROTATION + 0.1, 0);
    assert!(result.is_err());
}

#[test]
fn rotation_beyond_negative_360_fails() {
    let result = CameraValidator::validate_rotation(-MAX_ROTATION - 0.1, 0);
    assert!(result.is_err());
}

// ------------------------------------------------------------------
// Time boundaries
// ------------------------------------------------------------------

#[test]
fn time_zero() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    let state = CameraEngine::evaluate(&path, 0.0).unwrap();
    assert!((state.zoom - 1.0).abs() < f64::EPSILON);
}

#[test]
fn time_negative_fails() {
    let path = CameraPresets::static_preset();
    assert!(CameraEngine::evaluate(&path, -0.001).is_err());
}

#[test]
fn time_very_large() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    let state = CameraEngine::evaluate(&path, 1_000_000.0).unwrap();
    // Should clamp to end keyframe
    assert!((state.zoom - 1.3).abs() < f64::EPSILON);
}

#[test]
fn time_exactly_at_keyframe() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    let state = CameraEngine::evaluate(&path, 3.0).unwrap();
    assert!((state.zoom - 1.3).abs() < f64::EPSILON);
}

// ------------------------------------------------------------------
// Keyframe count boundaries
// ------------------------------------------------------------------

#[test]
fn keyframe_count_at_maximum() {
    let keyframes: Vec<CameraKeyframe> = (0..MAX_KEYFRAMES)
        .map(|i| CameraKeyframe::new(i as f64, [0.5, 0.5], 1.0, 0.0))
        .collect();
    let path = CameraPath::new(CameraMovementType::Custom, keyframes);
    assert!(CameraValidator::validate_camera_path(&path).is_ok());
}

#[test]
fn keyframe_count_exceeds_maximum() {
    let keyframes: Vec<CameraKeyframe> = (0..=MAX_KEYFRAMES)
        .map(|i| CameraKeyframe::new(i as f64, [0.5, 0.5], 1.0, 0.0))
        .collect();
    let path = CameraPath::new(CameraMovementType::Custom, keyframes);
    assert!(CameraValidator::validate_camera_path(&path).is_err());
}

// ------------------------------------------------------------------
// Position boundaries
// ------------------------------------------------------------------

#[test]
fn position_at_origin() {
    let path = CameraPath::new(
        CameraMovementType::Pan,
        vec![
            CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
            CameraKeyframe::new(1.0, [0.0, 0.0], 1.0, 0.0),
        ],
    );
    let state = CameraEngine::evaluate(&path, 0.5).unwrap();
    assert!((state.position[0]).abs() < f64::EPSILON);
    assert!((state.position[1]).abs() < f64::EPSILON);
}

#[test]
fn position_at_one_one() {
    let path = CameraPath::new(
        CameraMovementType::Pan,
        vec![
            CameraKeyframe::new(0.0, [1.0, 1.0], 1.0, 0.0),
            CameraKeyframe::new(1.0, [1.0, 1.0], 1.0, 0.0),
        ],
    );
    let state = CameraEngine::evaluate(&path, 0.5).unwrap();
    assert!((state.position[0] - 1.0).abs() < f64::EPSILON);
    assert!((state.position[1] - 1.0).abs() < f64::EPSILON);
}

// ------------------------------------------------------------------
// Matrix boundary tests
// ------------------------------------------------------------------

#[test]
fn matrix_determinant_near_zero() {
    // Very small zoom gives very small determinant
    let state = CameraState::new([0.5, 0.5], MIN_ZOOM, 0.0);
    let m = state.to_matrix();
    let det = m.determinant();
    assert!(det > 0.0, "determinant should be positive");
    assert!((det - MIN_ZOOM * MIN_ZOOM).abs() < 1e-10);
}

#[test]
fn matrix_determinant_at_max_zoom() {
    let state = CameraState::new([0.5, 0.5], MAX_ZOOM, 0.0);
    let m = state.to_matrix();
    let det = m.determinant();
    assert!((det - MAX_ZOOM * MAX_ZOOM).abs() < 1e-6);
}

// ------------------------------------------------------------------
// Edge case: NaN and Infinity rejection
// ------------------------------------------------------------------

#[test]
fn nan_zoom_rejected() {
    let result = CameraValidator::validate_zoom(f64::NAN, 0);
    assert!(result.is_err());
}

#[test]
fn infinite_zoom_rejected() {
    let result = CameraValidator::validate_zoom(f64::INFINITY, 0);
    assert!(result.is_err());
}

#[test]
fn nan_rotation_rejected() {
    let result = CameraValidator::validate_rotation(f64::NAN, 0);
    assert!(result.is_err());
}

#[test]
fn infinite_rotation_rejected() {
    let result = CameraValidator::validate_rotation(f64::NEG_INFINITY, 0);
    assert!(result.is_err());
}

#[test]
fn nan_position_rejected() {
    let result = CameraValidator::validate_position([f64::NAN, 0.5], 0);
    assert!(result.is_err());
}

#[test]
fn infinite_position_rejected() {
    let result = CameraValidator::validate_position([0.5, f64::INFINITY], 0);
    assert!(result.is_err());
}
