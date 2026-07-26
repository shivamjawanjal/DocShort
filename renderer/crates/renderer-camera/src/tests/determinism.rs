//! Determinism tests.
//!
//! These tests verify that camera evaluation is fully deterministic:
//! same inputs always produce the same outputs, regardless of
//! call order, timing, or external state.

use crate::engine::CameraEngine;
use crate::interpolation::CameraInterpolation;
use crate::presets::CameraPresets;
use crate::transforms::TransformBuilder;

#[test]
fn engine_evaluate_deterministic() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    let s1 = CameraEngine::evaluate(&path, 1.5).unwrap();
    let s2 = CameraEngine::evaluate(&path, 1.5).unwrap();
    let s3 = CameraEngine::evaluate(&path, 1.5).unwrap();
    assert_eq!(s1, s2);
    assert_eq!(s2, s3);
}

#[test]
fn engine_evaluate_many_deterministic() {
    let path = CameraPresets::drift(2.0);
    let times = [0.0, 0.5, 1.0, 1.5, 2.0];
    let r1 = CameraEngine::evaluate_many(&path, &times).unwrap();
    let r2 = CameraEngine::evaluate_many(&path, &times).unwrap();
    assert_eq!(r1, r2);
}

#[test]
fn interpolation_deterministic() {
    let path = CameraPresets::push_in(2.0);
    let s1 = CameraInterpolation::interpolate(&path, 0.7).unwrap();
    let s2 = CameraInterpolation::interpolate(&path, 0.7).unwrap();
    assert_eq!(s1, s2);
}

#[test]
fn interpolation_at_frame_deterministic() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    let s1 = CameraInterpolation::interpolate_at_frame(&path, 36, 24.0).unwrap();
    let s2 = CameraInterpolation::interpolate_at_frame(&path, 36, 24.0).unwrap();
    assert_eq!(s1, s2);
}

#[test]
fn presets_deterministic() {
    let p1 = CameraPresets::resolve("ken-burns-slow-in", 3.0, 24.0).unwrap();
    let p2 = CameraPresets::resolve("ken-burns-slow-in", 3.0, 24.0).unwrap();
    assert_eq!(p1, p2);
}

#[test]
fn transform_builder_deterministic() {
    let state = CameraEngine::evaluate(&CameraPresets::ken_burns_slow_in(3.0), 1.5).unwrap();
    let m1 = TransformBuilder::from_camera_state(&state);
    let m2 = TransformBuilder::from_camera_state(&state);
    assert_eq!(m1, m2);
}

#[test]
fn compose_deterministic() {
    let states = [
        CameraEngine::evaluate(&CameraPresets::ken_burns_slow_in(3.0), 0.5).unwrap(),
        CameraEngine::evaluate(&CameraPresets::drift(2.0), 1.0).unwrap(),
    ];
    let r1 = TransformBuilder::compose(&states);
    let r2 = TransformBuilder::compose(&states);
    assert_eq!(r1, r2);
}

#[test]
fn evaluation_independent_of_order() {
    let path = CameraPresets::ken_burns_slow_in(3.0);
    // Evaluate times in different orders
    let t1 = CameraEngine::evaluate(&path, 1.0).unwrap();
    let t2 = CameraEngine::evaluate(&path, 2.0).unwrap();
    // Re-evaluate in reverse order
    let t2b = CameraEngine::evaluate(&path, 2.0).unwrap();
    let t1b = CameraEngine::evaluate(&path, 1.0).unwrap();
    assert_eq!(t1, t1b);
    assert_eq!(t2, t2b);
}

#[test]
fn static_path_always_identity() {
    let path = CameraPresets::static_preset();
    for time in [0.0, 0.5, 1.0, 5.0, 100.0] {
        let state = CameraEngine::evaluate(&path, time).unwrap();
        assert!(
            state.is_identity(),
            "static path at t={time} should be identity"
        );
    }
}

#[test]
fn empty_times_evaluate_many() {
    let path = CameraPresets::static_preset();
    let r1 = CameraEngine::evaluate_many(&path, &[]).unwrap();
    let r2 = CameraEngine::evaluate_many(&path, &[]).unwrap();
    assert_eq!(r1, r2);
    assert!(r1.is_empty());
}
