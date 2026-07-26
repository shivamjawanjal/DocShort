//! Golden snapshot / regression tests.
//!
//! Verifies known-good numeric values for preset evaluation,
//! linear interpolation midpoints, composition rules, and matrix operations.

use super::*;

/// Golden snapshot: ken-burns-slow-in at frame 0 → scale should be 1.0.
#[test]
fn golden_ken_burns_slow_in_frame_0() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "ken-burns-slow-in".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 0, 720, 24).unwrap();
    assert!(
        (result.scale_x - 1.0).abs() < 1e-6,
        "expected scale_x ≈ 1.0, got {}",
        result.scale_x
    );
    assert!(
        (result.scale_y - 1.0).abs() < 1e-6,
        "expected scale_y ≈ 1.0, got {}",
        result.scale_y
    );
}

/// Golden snapshot: ken-burns-slow-in at frame 360 → scale should be mid-range.
#[test]
fn golden_ken_burns_slow_in_frame_360() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "ken-burns-slow-in".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 360, 720, 24).unwrap();
    // EaseInOut at t=0.5 → 0.5, so scale = 1.0 + 0.15 * 0.5 = 1.075
    assert!(
        (result.scale_x - 1.075).abs() < 1e-6,
        "expected scale_x ≈ 1.075, got {}",
        result.scale_x
    );
}

/// Golden snapshot: ken-burns-slow-in at frame 720 → scale should be 1.15.
#[test]
fn golden_ken_burns_slow_in_frame_720() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "ken-burns-slow-in".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 720, 720, 24).unwrap();
    assert!(
        (result.scale_x - 1.15).abs() < 1e-6,
        "expected scale_x ≈ 1.15, got {}",
        result.scale_x
    );
    assert!(
        (result.scale_y - 1.15).abs() < 1e-6,
        "expected scale_y ≈ 1.15, got {}",
        result.scale_y
    );
}

/// Golden snapshot: ken-burns-pan-right at frame 720 → translate_x should be 0.1.
#[test]
fn golden_ken_burns_pan_right_frame_720() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "ken-burns-pan-right".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 720, 720, 24).unwrap();
    assert!(
        (result.translate_x - 0.1).abs() < 1e-6,
        "expected translate_x ≈ 0.1, got {}",
        result.translate_x
    );
}

/// Golden snapshot: ken-burns-pan-left at frame 720 → translate_x should be -0.1.
#[test]
fn golden_ken_burns_pan_left_frame_720() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "ken-burns-pan-left".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 720, 720, 24).unwrap();
    assert!(
        (result.translate_x - (-0.1)).abs() < 1e-6,
        "expected translate_x ≈ -0.1, got {}",
        result.translate_x
    );
}

/// Golden snapshot: push-in at frame 720 → scale should be 1.3.
#[test]
fn golden_push_in_frame_720() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "push-in".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 720, 720, 24).unwrap();
    assert!(
        (result.scale_x - 1.3).abs() < 1e-6,
        "expected scale_x ≈ 1.3, got {}",
        result.scale_x
    );
}

/// Golden snapshot: push-out at frame 0 → scale should be 1.3.
#[test]
fn golden_push_out_frame_0() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "push-out".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 0, 720, 24).unwrap();
    assert!(
        (result.scale_x - 1.3).abs() < 1e-6,
        "expected scale_x ≈ 1.3, got {}",
        result.scale_x
    );
}

/// Golden snapshot: push-out at frame 720 → scale should be 1.0.
#[test]
fn golden_push_out_frame_720() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "push-out".into(),
        easing: None,
        keyframes: None,
    };
    let result = crate::compute::compute_frame_transform(&motion, 720, 720, 24).unwrap();
    assert!(
        (result.scale_x - 1.0).abs() < 1e-6,
        "expected scale_x ≈ 1.0, got {}",
        result.scale_x
    );
}

/// Golden snapshot: static motion returns identity at all frames.
#[test]
fn golden_static_motion_identity() {
    use renderer_core::project::CameraMotion;

    let motion = CameraMotion {
        motion_type: "static".into(),
        easing: None,
        keyframes: None,
    };
    for frame in [0, 100, 360, 720] {
        let result = crate::compute::compute_frame_transform(&motion, frame, 720, 24).unwrap();
        let identity = Transform::default();
        assert_eq!(
            result, identity,
            "static motion at frame {frame} should be identity"
        );
    }
}

/// Golden snapshot: linear opacity at mid-point = 0.5.
#[test]
fn golden_linear_opacity_midpoint() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
    assert!((result.opacity - 0.5).abs() < 1e-10);
}

/// Golden snapshot: linear rotation at mid-point = 45.0.
#[test]
fn golden_linear_rotation_midpoint() {
    let anim = rotation_anim(0.0, 0.0, 1.0, 90.0);
    let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
    assert!((result.rotation - 45.0).abs() < 1e-10);
}

/// Golden snapshot: linear scale at mid-point.
#[test]
fn golden_linear_scale_midpoint() {
    let anim = scale_anim(0.0, 1.0, 1.0, 1.0, 2.0, 4.0);
    let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
    assert!((result.scale_x - 1.5).abs() < 1e-10);
    assert!((result.scale_y - 2.5).abs() < 1e-10);
}

/// Golden snapshot: linear position at mid-point.
#[test]
fn golden_linear_position_midpoint() {
    let anim = position_anim(0.0, 0.0, 0.0, 1.0, 1.0, 0.5);
    let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
    assert!((result.translate_x - 0.5).abs() < 1e-10);
    assert!((result.translate_y - 0.25).abs() < 1e-10);
}

/// Golden snapshot: ease-in opacity at t=0.5 = 0.125.
#[test]
fn golden_ease_in_opacity_midpoint() {
    let anim = Animation::new(
        AnimationType::EaseIn,
        vec![
            Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
            Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
        ],
    );
    let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
    assert!((result.opacity - 0.125).abs() < 1e-10);
}

/// Golden snapshot: ease-out opacity at t=0.5 = 0.875.
#[test]
fn golden_ease_out_opacity_midpoint() {
    let anim = Animation::new(
        AnimationType::EaseOut,
        vec![
            Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
            Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
        ],
    );
    let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
    assert!((result.opacity - 0.875).abs() < 1e-10);
}

/// Golden snapshot: composition of parent + child translation is additive.
#[test]
fn golden_composition_translation_additive() {
    let parent = Transform {
        translate_x: 0.1,
        translate_y: 0.2,
        ..Transform::default()
    };
    let child = Transform {
        translate_x: 0.3,
        translate_y: 0.4,
        ..Transform::default()
    };
    let result = TransformComposer::compose_parent_child(&parent, &child);
    assert!((result.translate_x - 0.4).abs() < 1e-10);
    assert!((result.translate_y - 0.6).abs() < 1e-10);
}

/// Golden snapshot: composition of parent + child scale is multiplicative.
#[test]
fn golden_composition_scale_multiplicative() {
    let parent = Transform {
        scale_x: 2.0,
        scale_y: 3.0,
        ..Transform::default()
    };
    let child = Transform {
        scale_x: 4.0,
        scale_y: 5.0,
        ..Transform::default()
    };
    let result = TransformComposer::compose_parent_child(&parent, &child);
    assert!((result.scale_x - 8.0).abs() < 1e-10);
    assert!((result.scale_y - 15.0).abs() < 1e-10);
}

/// Golden snapshot: composition of parent + child rotation is additive.
#[test]
fn golden_composition_rotation_additive() {
    let parent = Transform {
        rotation: 30.0,
        ..Transform::default()
    };
    let child = Transform {
        rotation: 45.0,
        ..Transform::default()
    };
    let result = TransformComposer::compose_parent_child(&parent, &child);
    assert!((result.rotation - 75.0).abs() < 1e-10);
}

/// Golden snapshot: composition of parent + child opacity is multiplicative.
#[test]
fn golden_composition_opacity_multiplicative() {
    let parent = Transform {
        opacity: 0.5,
        ..Transform::default()
    };
    let child = Transform {
        opacity: 0.8,
        ..Transform::default()
    };
    let result = TransformComposer::compose_parent_child(&parent, &child);
    assert!((result.opacity - 0.4).abs() < 1e-10);
}

/// Golden snapshot: composition of parent hidden + child visible = hidden.
#[test]
fn golden_composition_visibility_and() {
    let parent = Transform {
        visible: false,
        ..Transform::default()
    };
    let child = Transform {
        visible: true,
        ..Transform::default()
    };
    let result = TransformComposer::compose_parent_child(&parent, &child);
    assert!(!result.visible);
}

/// Golden snapshot: TransformMatrix identity * identity = identity.
#[test]
fn golden_matrix_identity_times_identity() {
    let i = TransformMatrix::identity();
    let result = i.multiply(&i);
    assert_eq!(result, TransformMatrix::identity());
}

/// Golden snapshot: TransformMatrix translation matrix.
#[test]
fn golden_matrix_translation() {
    let m = TransformMatrix::translation(5.0, 10.0);
    assert_eq!(m.a, 1.0);
    assert_eq!(m.d, 1.0);
    assert_eq!(m.e, 5.0);
    assert_eq!(m.f, 10.0);
}

/// Golden snapshot: TransformMatrix rotation 90°.
#[test]
fn golden_matrix_rotation_90() {
    let m = TransformMatrix::rotation(90.0);
    // cos(90°) ≈ 0, sin(90°) ≈ 1
    assert!((m.a).abs() < 1e-10, "a should be ≈ 0, got {}", m.a);
    assert!(
        (m.b - (-1.0)).abs() < 1e-10,
        "b should be ≈ -1, got {}",
        m.b
    );
    assert!((m.c - 1.0).abs() < 1e-10, "c should be ≈ 1, got {}", m.c);
    assert!((m.d).abs() < 1e-10, "d should be ≈ 0, got {}", m.d);
}

/// Golden snapshot: TransformMatrix scaling.
#[test]
fn golden_matrix_scaling() {
    let m = TransformMatrix::scaling(3.0, 5.0);
    assert_eq!(m.a, 3.0);
    assert_eq!(m.d, 5.0);
    assert_eq!(m.b, 0.0);
    assert_eq!(m.c, 0.0);
}

/// Golden snapshot: known preset animation keyframes match spec.
#[test]
fn golden_preset_keyframes_match_spec() {
    use renderer_core::project::CameraMotion;

    // ken-burns-slow-in: scale 1.0 → 1.15
    let motion = CameraMotion {
        motion_type: "ken-burns-slow-in".into(),
        easing: None,
        keyframes: None,
    };
    let animations = crate::presets::resolve_motion(&motion, 720, 24).unwrap();
    assert_eq!(animations.len(), 1);
    let anim = &animations[0];
    assert_eq!(anim.keyframes().len(), 2);

    // First keyframe: t=0, scale=1.0
    match &anim.keyframes()[0].property {
        KeyframeProperty::Scale { scale_x, scale_y } => {
            assert!((*scale_x - 1.0).abs() < f64::EPSILON);
            assert!((*scale_y - 1.0).abs() < f64::EPSILON);
        }
        other => panic!("expected Scale, got {other:?}"),
    }

    // Second keyframe: t=1.0, scale=1.15
    match &anim.keyframes()[1].property {
        KeyframeProperty::Scale { scale_x, scale_y } => {
            assert!((*scale_x - 1.15).abs() < f64::EPSILON);
            assert!((*scale_y - 1.15).abs() < f64::EPSILON);
        }
        other => panic!("expected Scale, got {other:?}"),
    }
}
