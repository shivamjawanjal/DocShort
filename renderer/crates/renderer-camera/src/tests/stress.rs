//! Stress tests.
//!
//! These tests verify that the camera engine handles large inputs,
//! rapid evaluations, and high-frequency operations without
//! panics or excessive resource usage.

use crate::engine::CameraEngine;
use crate::interpolation::CameraInterpolation;
use crate::models::{CameraKeyframe, CameraMovementType, CameraPath};
use crate::presets::CameraPresets;
use crate::validator::{CameraValidator, MAX_KEYFRAMES};

#[test]
fn evaluate_at_maximum_keyframes() {
    let keyframes: Vec<CameraKeyframe> = (0..MAX_KEYFRAMES)
        .map(|i| CameraKeyframe::new(i as f64 * 0.1, [0.5, 0.5], 1.0 + (i as f64 * 0.001), 0.0))
        .collect();
    let path = CameraPath::new(CameraMovementType::Custom, keyframes);
    let state = CameraEngine::evaluate(&path, 5.0).unwrap();
    assert!(state.zoom > 1.0);
}

#[test]
fn evaluate_many_large_batch() {
    let path = CameraPresets::ken_burns_slow_in(10.0);
    let times: Vec<f64> = (0..1000).map(|i| i as f64 * 0.01).collect();
    let states = CameraEngine::evaluate_many(&path, &times).unwrap();
    assert_eq!(states.len(), 1000);
    // Verify monotonic zoom increase
    for window in states.windows(2) {
        assert!(window[0].zoom <= window[1].zoom + f64::EPSILON);
    }
}

#[test]
fn evaluate_repeated_same_time() {
    let path = CameraPresets::drift(5.0);
    for _ in 0..1000 {
        let state = CameraEngine::evaluate(&path, 2.5).unwrap();
        assert!(state.position[0] > 0.0);
    }
}

#[test]
fn interpolation_rapid_fire() {
    let path = CameraPresets::push_in(2.0);
    for i in 0..10000 {
        let time = (i as f64) * 0.0002;
        let state = CameraInterpolation::interpolate(&path, time).unwrap();
        assert!(state.zoom >= 1.0);
        assert!(state.zoom <= 1.3);
    }
}

#[test]
fn validate_large_keyframe_set() {
    let keyframes: Vec<CameraKeyframe> = (0..MAX_KEYFRAMES)
        .map(|i| CameraKeyframe::new(i as f64, [0.5, 0.5], 1.0, 0.0))
        .collect();
    let path = CameraPath::new(CameraMovementType::Custom, keyframes);
    assert!(CameraValidator::validate_camera_path(&path).is_ok());
}

#[test]
fn evaluate_all_presets_stress() {
    let presets = [
        "static",
        "ken-burns-slow-in",
        "ken-burns-slow-out",
        "ken-burns-pan-right",
        "ken-burns-pan-left",
        "push-in",
        "push-out",
        "drift",
    ];
    for name in &presets {
        let path = CameraPresets::resolve(name, 10.0, 60.0).unwrap();
        // Evaluate at 600 time points (10s * 60fps)
        for frame in 0..600 {
            let time = frame as f64 / 60.0;
            let state = CameraEngine::evaluate(&path, time).unwrap();
            assert!(state.zoom >= 0.1 && state.zoom <= 10.0);
        }
    }
}

#[test]
fn compose_many_states() {
    let states: Vec<crate::models::CameraState> = (0..100)
        .map(|i| {
            crate::models::CameraState::new([0.5, 0.5], 1.0 + (i as f64 * 0.01), i as f64 * 0.1)
        })
        .collect();
    let composed = crate::transforms::TransformBuilder::compose(&states);
    // Composed zoom should be the product of all zooms
    let expected_zoom: f64 = (0..100).fold(1.0, |acc, i| acc * (1.0 + (i as f64 * 0.01)));
    assert!((composed.zoom - expected_zoom).abs() < 1e-10);
}

#[test]
fn evaluate_extreme_time_values() {
    let path = CameraPresets::ken_burns_slow_in(1.0);
    // Very small time
    let state = CameraEngine::evaluate(&path, 0.000001).unwrap();
    assert!(state.zoom >= 1.0);

    // Very large time
    let state = CameraEngine::evaluate(&path, 1e10).unwrap();
    assert!((state.zoom - 1.3).abs() < f64::EPSILON);
}

#[test]
fn matrix_multiplication_chain() {
    let mut result = crate::models::CameraMatrix::identity();
    for i in 0..100 {
        let state =
            crate::models::CameraState::new([0.5, 0.5], 1.0 + (i as f64 * 0.01), i as f64 * 0.1);
        let m = crate::models::CameraMatrix::from_state(&state);
        result = m.multiply(&result);
    }
    // Should not panic, determinant should be finite
    let det = result.determinant();
    assert!(det.is_finite());
}
