//! Regression tests.
//!
//! These tests capture specific behaviors that must be preserved
//! across refactors. Each test documents a concrete requirement.

use crate::engine::CameraEngine;
use crate::interpolation::CameraInterpolation;
use crate::models::{CameraKeyframe, CameraMovementType, CameraPath, CameraState};
use crate::presets::CameraPresets;
use crate::transforms::TransformBuilder;
use crate::validator::CameraValidator;

// ------------------------------------------------------------------
// REQ-CAM-001: Static path produces identity state
// ------------------------------------------------------------------

#[test]
fn req_cam_001_static_path_is_identity() {
    let path = CameraPresets::static_preset();
    let state = CameraEngine::evaluate(&path, 0.0).unwrap();
    assert!(
        state.is_identity(),
        "static path must produce identity state"
    );
}

#[test]
fn req_cam_001_static_path_identity_at_any_time() {
    let path = CameraPresets::static_preset();
    for t in [0.0, 1.0, 5.0, 100.0] {
        let state = CameraEngine::evaluate(&path, t).unwrap();
        assert!(state.is_identity());
    }
}

// ------------------------------------------------------------------
// REQ-CAM-002: Ken Burns slow-in zoom range
// ------------------------------------------------------------------

#[test]
fn req_cam_002_ken_burns_in_zoom_range() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    for t in 0..=30 {
        let time = t as f64 * 0.1;
        let state = CameraEngine::evaluate(&path, time).unwrap();
        assert!(
            state.zoom >= 1.0 && state.zoom <= 1.3,
            "t={time} zoom={} out of range",
            state.zoom
        );
    }
}

// ------------------------------------------------------------------
// REQ-CAM-003: Ken Burns slow-out zoom range
// ------------------------------------------------------------------

#[test]
fn req_cam_003_ken_burns_out_zoom_range() {
    let path = CameraPresets::ken_burns_slow_out(3.0);
    for t in 0..=30 {
        let time = t as f64 * 0.1;
        let state = CameraEngine::evaluate(&path, time).unwrap();
        assert!(state.zoom >= 1.0 && state.zoom <= 1.3);
    }
}

// ------------------------------------------------------------------
// REQ-CAM-004: Pan-right position range
// ------------------------------------------------------------------

#[test]
fn req_cam_004_pan_right_position_range() {
    let path = CameraPresets::ken_burns_pan_right(3.0);
    let start = CameraEngine::evaluate(&path, 0.0).unwrap();
    let end = CameraEngine::evaluate(&path, 3.0).unwrap();
    assert!(
        start.position[0] < end.position[0],
        "pan-right should move right"
    );
}

// ------------------------------------------------------------------
// REQ-CAM-005: Pan-left position range
// ------------------------------------------------------------------

#[test]
fn req_cam_005_pan_left_position_range() {
    let path = CameraPresets::ken_burns_pan_left(3.0);
    let start = CameraEngine::evaluate(&path, 0.0).unwrap();
    let end = CameraEngine::evaluate(&path, 3.0).unwrap();
    assert!(
        start.position[0] > end.position[0],
        "pan-left should move left"
    );
}

// ------------------------------------------------------------------
// REQ-CAM-006: Empty path rejected
// ------------------------------------------------------------------

#[test]
fn req_cam_006_empty_path_rejected() {
    let path = CameraPath::new(CameraMovementType::Static, vec![]);
    let result = CameraEngine::evaluate(&path, 0.0);
    assert!(result.is_err());
}

// ------------------------------------------------------------------
// REQ-CAM-007: Negative time rejected
// ------------------------------------------------------------------

#[test]
fn req_cam_007_negative_time_rejected() {
    let path = CameraPresets::static_preset();
    assert!(CameraEngine::evaluate(&path, -1.0).is_err());
}

// ------------------------------------------------------------------
// REQ-CAM-008: Duplicate timestamps rejected
// ------------------------------------------------------------------

#[test]
fn req_cam_008_duplicate_timestamps_rejected() {
    let path = CameraPath::new(
        CameraMovementType::Custom,
        vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
        ],
    );
    assert!(CameraValidator::validate_camera_path(&path).is_err());
}

// ------------------------------------------------------------------
// REQ-CAM-009: Exceeding max keyframes rejected
// ------------------------------------------------------------------

#[test]
fn req_cam_009_too_many_keyframes_rejected() {
    let keyframes: Vec<CameraKeyframe> = (0..=100)
        .map(|i| CameraKeyframe::new(i as f64, [0.5, 0.5], 1.0, 0.0))
        .collect();
    let path = CameraPath::new(CameraMovementType::Custom, keyframes);
    assert!(CameraValidator::validate_camera_path(&path).is_err());
}

// ------------------------------------------------------------------
// REQ-CAM-010: Transform matrix from state with zero offset
// ------------------------------------------------------------------

#[test]
fn req_cam_010_zero_offset_state_produces_translation_matrix() {
    // A state at position [0.0, 0.0] with zoom=1.0, rotation=0.0
    // produces a pure translation matrix
    let state = CameraState::new([0.0, 0.0], 1.0, 0.0);
    let m = state.to_matrix();
    let expected = crate::models::CameraMatrix::translation(0.0, 0.0);
    assert_eq!(m, expected);
}

// ------------------------------------------------------------------
// REQ-CAM-011: Interpolation at frame boundary
// ------------------------------------------------------------------

#[test]
fn req_cam_011_interpolation_at_frame_start() {
    let path = CameraPresets::ken_burns_slow_in(1.0);
    let state = CameraInterpolation::interpolate_at_frame(&path, 0, 24.0).unwrap();
    assert!((state.zoom - 1.0).abs() < 1e-6);
}

#[test]
fn req_cam_011_interpolation_at_frame_end() {
    let path = CameraPresets::ken_burns_slow_in(1.0);
    let state = CameraInterpolation::interpolate_at_frame(&path, 24, 24.0).unwrap();
    assert!((state.zoom - 1.3).abs() < 1e-6);
}

// ------------------------------------------------------------------
// REQ-CAM-012: Unknown preset returns error
// ------------------------------------------------------------------

#[test]
fn req_cam_012_unknown_preset_returns_error() {
    let result = CameraPresets::resolve("spring", 2.0, 24.0);
    assert!(result.is_err());
}

// ------------------------------------------------------------------
// REQ-CAM-013: Compose preserves deterministic output
// ------------------------------------------------------------------

#[test]
fn req_cam_013_compose_deterministic() {
    let s1 = CameraState::new([0.3, 0.7], 1.5, 30.0);
    let s2 = CameraState::new([0.5, 0.5], 2.0, 45.0);
    let r1 = TransformBuilder::compose(&[s1, s2]);
    let r2 = TransformBuilder::compose(&[s1, s2]);
    assert_eq!(r1, r2);
}

// ------------------------------------------------------------------
// REQ-CAM-014: CameraTransform visibility preserved
// ------------------------------------------------------------------

#[test]
fn req_cam_014_transform_visibility() {
    let t = TransformBuilder::identity_transform();
    assert!(t.visible);

    let hidden = TransformBuilder::hidden(&t);
    assert!(!hidden.visible);
}

// ------------------------------------------------------------------
// REQ-CAM-015: Drift preset produces non-identity state
// ------------------------------------------------------------------

#[test]
fn req_cam_015_drift_non_identity() {
    let path = CameraPresets::drift(3.0);
    let state = CameraEngine::evaluate(&path, 1.5).unwrap();
    assert!(
        !state.is_identity(),
        "drift should produce non-identity state"
    );
}
