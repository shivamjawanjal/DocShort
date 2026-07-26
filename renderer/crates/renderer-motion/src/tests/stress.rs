//! Stress tests.
//!
//! Verifies correct behaviour under high load: many keyframes,
//! large batch evaluations, deep composition chains, and rapid oscillation.

use super::*;

/// Stress test: 100-segment animation chain (101 keyframes).
#[test]
fn stress_100_segment_animation() {
    let mut keyframes = Vec::new();
    for i in 0..101 {
        keyframes.push(Keyframe::new(
            i as f64 * 0.01,
            KeyframeProperty::Opacity(i as f64 / 100.0),
        ));
    }
    let anim = Animation::new(AnimationType::Linear, keyframes);

    // Evaluate at every segment midpoint
    for i in 0..100 {
        let t = (i as f64 + 0.5) * 0.01;
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
        assert!(
            result.opacity >= 0.0 && result.opacity <= 1.0,
            "opacity out of range at t={t}: {}",
            result.opacity
        );
    }
}

/// Stress test: evaluate_many with 10000 time points.
#[test]
fn stress_evaluate_many_10000_points() {
    let animations = vec![
        opacity_anim(0.0, 0.0, 10.0, 1.0),
        rotation_anim(0.0, 0.0, 10.0, 720.0),
        scale_anim(0.0, 1.0, 1.0, 10.0, 2.0, 2.0),
    ];
    let times: Vec<f64> = (0..10_000).map(|i| i as f64 * 0.001).collect();

    let results = MotionEngine::evaluate_many(&animations, &times).unwrap();
    assert_eq!(results.len(), 10_000);

    // All results should be valid transforms
    for (i, r) in results.iter().enumerate() {
        assert!(
            r.opacity >= -1e-10 && r.opacity <= 1.0 + 1e-10,
            "opacity out of range at index {i}: {}",
            r.opacity
        );
        assert!(
            r.scale_x > -1e-10 && r.scale_y > -1e-10,
            "scale negative at index {i}: sx={}, sy={}",
            r.scale_x,
            r.scale_y
        );
    }
}

/// Stress test: 10-transform composition chain.
#[test]
fn stress_10_transform_composition_chain() {
    let transforms: Vec<Transform> = (0..10)
        .map(|i| Transform {
            translate_x: 0.01 * i as f64,
            translate_y: 0.005 * i as f64,
            scale_x: 1.0 + 0.1 * i as f64,
            scale_y: 1.0 + 0.1 * i as f64,
            rotation: 10.0 * i as f64,
            opacity: 1.0 - 0.05 * i as f64,
            ..Transform::default()
        })
        .collect();

    let result = TransformComposer::compose_chain(&transforms);

    // Verify reasonable output
    assert!(result.scale_x > 1.0, "scale should be compounded");
    assert!(result.scale_y > 1.0, "scale should be compounded");
    assert!(
        result.opacity > 0.0 && result.opacity <= 1.0,
        "opacity should be in (0, 1]"
    );
}

/// Stress test: identity skip optimization under heavy identity content.
#[test]
fn stress_compose_skipping_identities_heavy() {
    // 1000 identities + 1 real transform
    let mut transforms: Vec<Transform> = (0..1000).map(|_| Transform::default()).collect();
    transforms.push(Transform {
        translate_x: 0.5,
        ..Transform::default()
    });

    let result = TransformComposer::compose_skipping_identities(&transforms);
    assert!((result.translate_x - 0.5).abs() < 1e-10);
}

/// Stress test: batch evaluation with MAX_KEYFRAMES (100) keyframes.
#[test]
fn stress_max_keyframes_animation() {
    let mut keyframes = Vec::new();
    for i in 0..MAX_KEYFRAMES {
        keyframes.push(Keyframe::new(
            i as f64,
            KeyframeProperty::Opacity(i as f64 / MAX_KEYFRAMES as f64),
        ));
    }
    let anim = Animation::new(AnimationType::Linear, keyframes);

    // Evaluate at 50 random-ish positions
    for i in 0..50 {
        let t = i as f64 * 2.0;
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
        assert!(
            result.opacity >= -1e-10 && result.opacity <= 1.0 + 1e-10,
            "opacity out of range at t={t}"
        );
    }
}

/// Stress test: MAX_ANIMATIONS (10) simultaneous property animations.
#[test]
fn stress_max_animations_simultaneous() {
    let animations = vec![
        opacity_anim(0.0, 0.0, 1.0, 1.0),
        rotation_anim(0.0, 0.0, 1.0, 360.0),
        scale_anim(0.0, 1.0, 1.0, 1.0, 2.0, 3.0),
        position_anim(0.0, 0.0, 0.0, 1.0, 0.5, 0.3),
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::AnchorPoint { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::AnchorPoint { x: 1.0, y: 1.0 }),
            ],
        ),
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(
                    0.0,
                    KeyframeProperty::Crop {
                        x: 0.0,
                        y: 0.0,
                        width: 1.0,
                        height: 1.0,
                    },
                ),
                Keyframe::new(
                    1.0,
                    KeyframeProperty::Crop {
                        x: 0.25,
                        y: 0.25,
                        width: 0.5,
                        height: 0.5,
                    },
                ),
            ],
        ),
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Visible(true)),
                Keyframe::new(1.0, KeyframeProperty::Visible(false)),
            ],
        ),
    ];

    let result = MotionEngine::evaluate(&animations, 0.5).unwrap();
    // Should not panic and should produce a valid transform
    assert!(result.opacity >= 0.0 && result.opacity <= 1.0);
}

/// Stress test: rapid time oscillation (0, 1, 0, 1, ...) across 1000 evaluations.
#[test]
fn stress_rapid_time_oscillation() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    for i in 0..1000 {
        let t = if i % 2 == 0 { 0.0 } else { 1.0 };
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
        let expected = if i % 2 == 0 { 0.0 } else { 1.0 };
        assert!(
            (result.opacity - expected).abs() < f64::EPSILON,
            "oscillation failure at i={i}: expected={expected}, got={}",
            result.opacity
        );
    }
}

/// Stress test: deeply nested composition (identity chain of 1000).
#[test]
fn stress_deep_identity_composition() {
    let chain: Vec<Transform> = (0..1000).map(|_| Transform::default()).collect();
    let result = TransformComposer::compose_chain(&chain);
    assert_eq!(result, Transform::default());
}
