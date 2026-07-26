//! Determinism verification tests.
//!
//! Verifies that identical inputs always produce identical outputs,
//! that batch and individual evaluation agree, and that cross-frame
//! continuity is maintained.

use super::*;

/// Run 1000 evaluations of the same animation at the same time.
/// Every result must be bit-identical.
#[test]
fn determinism_1000_run_equality_opacity() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let reference = MotionEngine::evaluate(std::slice::from_ref(&anim), 0.42).unwrap();
    for _ in 0..1000 {
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), 0.42).unwrap();
        assert_eq!(reference, result);
    }
}

#[test]
fn determinism_1000_run_equality_scale() {
    let anim = scale_anim(0.0, 1.0, 1.0, 2.0, 2.0, 3.0);
    let reference = MotionEngine::evaluate(std::slice::from_ref(&anim), 0.7).unwrap();
    for _ in 0..1000 {
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), 0.7).unwrap();
        assert_eq!(reference, result);
    }
}

#[test]
fn determinism_1000_run_equality_position() {
    let anim = position_anim(0.0, 0.0, 0.0, 2.0, 1.0, 0.5);
    let reference = MotionEngine::evaluate(std::slice::from_ref(&anim), 1.3).unwrap();
    for _ in 0..1000 {
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), 1.3).unwrap();
        assert_eq!(reference, result);
    }
}

#[test]
fn determinism_1000_run_equality_rotation() {
    let anim = rotation_anim(0.0, 0.0, 3.0, 360.0);
    let reference = MotionEngine::evaluate(std::slice::from_ref(&anim), 1.5).unwrap();
    for _ in 0..1000 {
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), 1.5).unwrap();
        assert_eq!(reference, result);
    }
}

/// Determinism across all easing modes.
#[test]
fn determinism_all_easing_modes() {
    let modes = [
        AnimationType::Linear,
        AnimationType::EaseIn,
        AnimationType::EaseOut,
        AnimationType::EaseInOut,
    ];
    let times = [0.0, 0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1.0];

    for mode in &modes {
        for &t in &times {
            let anim = Animation::new(
                *mode,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            );
            let r1 = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
            let r2 = MotionEngine::evaluate(&[anim], t).unwrap();
            assert_eq!(r1, r2, "determinism failure: mode={mode}, t={t}");
        }
    }
}

/// Determinism of batch evaluation matches individual evaluation.
#[test]
fn determinism_batch_matches_individual() {
    let animations = vec![
        opacity_anim(0.0, 0.0, 1.0, 1.0),
        rotation_anim(0.0, 0.0, 1.0, 90.0),
        scale_anim(0.0, 1.0, 1.0, 1.0, 1.5, 1.5),
    ];
    let times: Vec<f64> = (0..=100).map(|i| i as f64 / 100.0).collect();
    let batch = MotionEngine::evaluate_many(&animations, &times).unwrap();
    assert_eq!(batch.len(), 101);

    for (i, &t) in times.iter().enumerate() {
        let individual = MotionEngine::evaluate(&animations, t).unwrap();
        assert_eq!(
            batch[i], individual,
            "batch[{i}] differs from individual at t={t}"
        );
    }
}

/// Determinism: composition order doesn't affect reproducibility.
#[test]
fn determinism_composition_reproducible() {
    let transforms: Vec<Transform> = (0..20)
        .map(|i| Transform {
            translate_x: i as f64 * 0.01,
            scale_x: 1.0 + i as f64 * 0.05,
            rotation: i as f64 * 5.0,
            opacity: 1.0 - i as f64 * 0.04,
            ..Transform::default()
        })
        .collect();

    let r1 = TransformComposer::compose_chain(&transforms);
    let r2 = TransformComposer::compose_chain(&transforms);
    let r3 = TransformComposer::compose_chain(&transforms);
    assert_eq!(r1, r2);
    assert_eq!(r2, r3);
}

/// Determinism: evaluate_easing produces same result across calls.
#[test]
fn determinism_easing_functions_1000_runs() {
    let functions = [
        EasingFunction::Linear,
        EasingFunction::EaseIn,
        EasingFunction::EaseOut,
        EasingFunction::EaseInOut,
    ];
    let t_values = [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0];

    for func in &functions {
        for &t in &t_values {
            let ref_val = evaluate_easing(*func, t);
            for _ in 0..1000 {
                assert_eq!(
                    ref_val,
                    evaluate_easing(*func, t),
                    "easing determinism failure: func={func:?}, t={t}"
                );
            }
        }
    }
}

/// Determinism: TransformMatrix multiplication is deterministic.
#[test]
fn determinism_matrix_multiplication() {
    let a = TransformMatrix::rotation(45.0);
    let b = TransformMatrix::scaling(2.0, 3.0);
    let r1 = a.multiply(&b);
    let r2 = a.multiply(&b);
    let r3 = a.multiply(&b);
    assert_eq!(r1, r2);
    assert_eq!(r2, r3);
}

/// Determinism: Transform::from_transform produces identical matrices.
#[test]
fn determinism_transform_to_matrix() {
    let t = Transform {
        translate_x: 0.1,
        translate_y: 0.2,
        scale_x: 1.5,
        scale_y: 2.0,
        rotation: 30.0,
        opacity: 0.8,
        ..Transform::default()
    };
    let m1 = TransformMatrix::from_transform(&t);
    let m2 = TransformMatrix::from_transform(&t);
    assert_eq!(m1, m2);
}

/// Cross-frame continuity: linear opacity is continuous at every 0.01 step.
#[test]
fn determinism_cross_frame_continuity_linear() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let mut prev_val = 0.0_f64;
    for i in 1..=100 {
        let t = i as f64 / 100.0;
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
        let diff = (result.opacity - prev_val - 0.01).abs();
        assert!(
            diff < 1e-10,
            "discontinuity at t={t}: prev={prev_val}, cur={}",
            result.opacity
        );
        prev_val = result.opacity;
    }
}

/// Cross-frame continuity: eased animations are monotonically increasing.
#[test]
fn determinism_cross_frame_continuity_eased() {
    for mode in &[
        AnimationType::EaseIn,
        AnimationType::EaseOut,
        AnimationType::EaseInOut,
    ] {
        let anim = Animation::new(
            *mode,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let mut prev = -1.0_f64;
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let result = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
            assert!(
                result.opacity > prev,
                "{mode:?} not monotonic at t={t}: prev={prev}, cur={}",
                result.opacity
            );
            prev = result.opacity;
        }
    }
}
