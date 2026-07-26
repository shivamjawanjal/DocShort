//! Boundary / edge case tests.
//!
//! Verifies correct behaviour at limits and extremes: time boundaries,
//! empty inputs, single keyframes, min/max values, and error conditions.

use super::*;

/// Evaluate at time = 0.0 (animation start).
#[test]
fn boundary_time_zero() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let result = MotionEngine::evaluate(&[anim], 0.0).unwrap();
    assert!((result.opacity).abs() < f64::EPSILON);
}

/// Evaluate at time = 1.0 (animation end).
#[test]
fn boundary_time_one() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let result = MotionEngine::evaluate(&[anim], 1.0).unwrap();
    assert!((result.opacity - 1.0).abs() < f64::EPSILON);
}

/// Evaluate at very large time (1e10) — should clamp to end.
#[test]
fn boundary_time_very_large() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let result = MotionEngine::evaluate(&[anim], 1e10).unwrap();
    assert!((result.opacity - 1.0).abs() < f64::EPSILON);
}

/// Evaluate at negative time (-1000) — should clamp to start.
#[test]
fn boundary_time_negative() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let result = MotionEngine::evaluate(&[anim], -1000.0).unwrap();
    assert!((result.opacity).abs() < f64::EPSILON);
}

/// Evaluate at time = f64::EPSILON (smallest positive).
#[test]
fn boundary_time_epsilon() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    let result = MotionEngine::evaluate(&[anim], f64::EPSILON).unwrap();
    assert!(result.opacity >= 0.0 && result.opacity < 0.01);
}

/// Evaluate empty animations list → identity transform.
#[test]
fn boundary_empty_animations() {
    let result = MotionEngine::evaluate(&[], 0.5).unwrap();
    assert_eq!(result, Transform::default());
}

/// Single keyframe animation returns that value at any time.
#[test]
fn boundary_single_keyframe() {
    let anim = Animation::new(
        AnimationType::Linear,
        vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.42))],
    );
    for t in [0.0, 0.5, 1.0, 100.0, -10.0] {
        let result = MotionEngine::evaluate(std::slice::from_ref(&anim), t).unwrap();
        assert!(
            (result.opacity - 0.42).abs() < f64::EPSILON,
            "single keyframe at t={t}: expected 0.42, got {}",
            result.opacity
        );
    }
}

/// Two identical keyframes (zero duration) are caught by the validator
/// as duplicate timestamps. The Interpolator handles this edge case internally.
#[test]
fn boundary_zero_duration_animation() {
    // Duplicate timestamps are caught by MotionValidator
    let anim = Animation::new(
        AnimationType::Linear,
        vec![
            Keyframe::new(1.0, KeyframeProperty::Opacity(0.7)),
            Keyframe::new(1.0, KeyframeProperty::Opacity(0.7)),
        ],
    );
    // Validator correctly rejects duplicate timestamps
    assert!(
        MotionValidator::validate_animation(&anim).is_err(),
        "zero-duration animation with duplicate timestamps should be rejected by validator"
    );
}

/// Opacity boundary: exactly 0.0 and 1.0.
#[test]
fn boundary_opacity_extremes() {
    let anim_0 = opacity_anim(0.0, 0.0, 1.0, 0.0);
    let anim_1 = opacity_anim(0.0, 1.0, 1.0, 1.0);
    assert!((MotionEngine::evaluate(&[anim_0], 0.5).unwrap().opacity).abs() < f64::EPSILON);
    assert!((MotionEngine::evaluate(&[anim_1], 0.5).unwrap().opacity - 1.0).abs() < f64::EPSILON);
}

/// Scale boundary: MIN_SCALE and MAX_SCALE.
#[test]
fn boundary_scale_extremes() {
    let anim_min = scale_anim(0.0, MIN_SCALE, MIN_SCALE, 1.0, MIN_SCALE, MIN_SCALE);
    let anim_max = scale_anim(0.0, MAX_SCALE, MAX_SCALE, 1.0, MAX_SCALE, MAX_SCALE);

    let r_min = MotionEngine::evaluate(&[anim_min], 0.5).unwrap();
    assert!((r_min.scale_x - MIN_SCALE).abs() < f64::EPSILON);
    assert!((r_min.scale_y - MIN_SCALE).abs() < f64::EPSILON);

    let r_max = MotionEngine::evaluate(&[anim_max], 0.5).unwrap();
    assert!((r_max.scale_x - MAX_SCALE).abs() < f64::EPSILON);
    assert!((r_max.scale_y - MAX_SCALE).abs() < f64::EPSILON);
}

/// Rotation boundary: 0°, 90°, 180°, 270°, 360°.
#[test]
fn boundary_rotation_cardinal_angles() {
    for angle in [0.0, 90.0, 180.0, 270.0, 360.0] {
        let anim = rotation_anim(0.0, 0.0, 1.0, angle);
        let result = MotionEngine::evaluate(&[anim], 0.5).unwrap();
        assert!(
            (result.rotation - angle / 2.0).abs() < 1e-10,
            "rotation at midpoint: expected {}, got {}",
            angle / 2.0,
            result.rotation
        );
    }
}

/// Frame-to-time conversion boundary cases.
#[test]
fn boundary_frame_to_normalized_time() {
    assert!((crate::frame_to_normalized_time(0, 720)).abs() < f64::EPSILON);
    assert!((crate::frame_to_normalized_time(360, 720) - 0.5).abs() < f64::EPSILON);
    assert!((crate::frame_to_normalized_time(720, 720) - 1.0).abs() < f64::EPSILON);
    assert!((crate::frame_to_normalized_time(800, 720) - 1.0).abs() < f64::EPSILON);
    assert!((crate::frame_to_normalized_time(0, 0)).abs() < f64::EPSILON);
}

/// CropRect identity check at boundary values.
#[test]
fn boundary_crop_rect_identity() {
    let identity = CropRect::identity();
    assert!(identity.is_identity());
    assert_eq!(identity.x, 0.0);
    assert_eq!(identity.y, 0.0);
    assert_eq!(identity.width, 1.0);
    assert_eq!(identity.height, 1.0);
}

/// CropRect non-identity detection.
#[test]
fn boundary_crop_rect_non_identity() {
    let cases = [
        CropRect {
            x: 0.1,
            y: 0.0,
            width: 1.0,
            height: 1.0,
        },
        CropRect {
            x: 0.0,
            y: 0.1,
            width: 1.0,
            height: 1.0,
        },
        CropRect {
            x: 0.0,
            y: 0.0,
            width: 0.9,
            height: 1.0,
        },
        CropRect {
            x: 0.0,
            y: 0.0,
            width: 1.0,
            height: 0.9,
        },
    ];
    for crop in &cases {
        assert!(!crop.is_identity(), "should not be identity: {crop:?}");
    }
}

/// Transform default (identity) values.
#[test]
fn boundary_transform_default_values() {
    let t = Transform::default();
    assert_eq!(t.translate_x, 0.0);
    assert_eq!(t.translate_y, 0.0);
    assert_eq!(t.scale_x, 1.0);
    assert_eq!(t.scale_y, 1.0);
    assert_eq!(t.rotation, 0.0);
    assert_eq!(t.opacity, 1.0);
    assert_eq!(t.anchor_x, 0.5);
    assert_eq!(t.anchor_y, 0.5);
    assert!(t.visible);
    assert!(t.crop.is_identity());
}

/// TransformMatrix identity values.
#[test]
fn boundary_transform_matrix_identity() {
    let m = TransformMatrix::identity();
    assert_eq!(m.a, 1.0);
    assert_eq!(m.b, 0.0);
    assert_eq!(m.c, 0.0);
    assert_eq!(m.d, 1.0);
    assert_eq!(m.e, 0.0);
    assert_eq!(m.f, 0.0);
}

/// Composition of single transform returns that transform.
#[test]
fn boundary_single_transform_composition() {
    let t = Transform {
        translate_x: 0.5,
        scale_x: 2.0,
        rotation: 45.0,
        opacity: 0.7,
        ..Transform::default()
    };
    let result = TransformComposer::compose_chain(std::slice::from_ref(&t));
    assert_eq!(result, t);
}

/// Composition of empty slice returns identity.
#[test]
fn boundary_empty_composition() {
    let result = TransformComposer::compose_chain(&[]);
    assert_eq!(result, Transform::default());
}

/// Validator: empty animation set is valid.
#[test]
fn boundary_empty_animation_set_valid() {
    assert!(MotionValidator::validate_animation_set(&[]).is_ok());
}

/// Validator: single animation in set is valid.
#[test]
fn boundary_single_animation_set_valid() {
    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    assert!(MotionValidator::validate_animation_set(&[anim]).is_ok());
}

/// Easing: evaluate_easing at endpoints for all functions.
#[test]
fn boundary_easing_endpoints() {
    let functions = [
        EasingFunction::Linear,
        EasingFunction::EaseIn,
        EasingFunction::EaseOut,
        EasingFunction::EaseInOut,
    ];
    for func in &functions {
        let at_0 = evaluate_easing(*func, 0.0);
        let at_1 = evaluate_easing(*func, 1.0);
        assert!(
            at_0.abs() < 1e-10,
            "{func:?} at t=0 should be 0.0, got {at_0}"
        );
        assert!(
            (at_1 - 1.0).abs() < 1e-10,
            "{func:?} at t=1 should be 1.0, got {at_1}"
        );
    }
}

/// Easing: evaluate_easing at midpoint for known values.
#[test]
fn boundary_easing_midpoint_known_values() {
    // linear(0.5) = 0.5
    assert!((evaluate_easing(EasingFunction::Linear, 0.5) - 0.5).abs() < 1e-10);
    // ease_in(0.5) = 0.5^3 = 0.125
    assert!((evaluate_easing(EasingFunction::EaseIn, 0.5) - 0.125).abs() < 1e-10);
    // ease_out(0.5) = 1 - (1-0.5)^3 = 0.875
    assert!((evaluate_easing(EasingFunction::EaseOut, 0.5) - 0.875).abs() < 1e-10);
    // ease_in_out(0.5) = 4 * 0.5^3 = 0.5
    assert!((evaluate_easing(EasingFunction::EaseInOut, 0.5) - 0.5).abs() < 1e-10);
}

/// BezierControlPoints: linear is identity.
#[test]
fn boundary_bezier_linear_is_identity() {
    let bp = BezierControlPoints::linear();
    assert!((bp.p1.0).abs() < f64::EPSILON);
    assert!((bp.p1.1).abs() < f64::EPSILON);
    assert!((bp.p2.0 - 1.0).abs() < f64::EPSILON);
    assert!((bp.p2.1 - 1.0).abs() < f64::EPSILON);
}

/// MotionEngine::identity returns default transform.
#[test]
fn boundary_motion_engine_identity() {
    let t = MotionEngine::identity();
    assert_eq!(t, Transform::default());
}

/// Preset resolution for all known presets produces valid animations.
#[test]
fn boundary_all_known_presets_resolve() {
    use renderer_core::project::CameraMotion;

    let presets = crate::presets::known_preset_names();
    assert!(!presets.is_empty());

    for name in &presets {
        let motion = CameraMotion {
            motion_type: name.to_string(),
            easing: None,
            keyframes: None,
        };
        let result = crate::presets::resolve_motion(&motion, 720, 24);
        assert!(
            result.is_ok(),
            "preset '{name}' failed to resolve: {:?}",
            result.unwrap_err()
        );
        let animations = result.unwrap();
        // Note: 'static' preset correctly resolves to empty animations (no motion)
        if *name == "static" {
            assert!(
                animations.is_empty(),
                "static preset should resolve to empty animations"
            );
        } else {
            assert!(
                !animations.is_empty(),
                "preset '{name}' resolved to empty animations"
            );
        }
    }
}

/// Validator: preset name validation for all known presets.
#[test]
fn boundary_validate_all_known_presets() {
    let presets = crate::presets::known_preset_names();
    for name in &presets {
        assert!(
            MotionValidator::validate_preset(name).is_ok(),
            "preset '{name}' should pass validation"
        );
    }
}

/// Error type: all variants produce non-empty display strings.
#[test]
fn boundary_all_error_variants_display() {
    let errors = [
        MotionError::InvalidKeyframe {
            message: "test".into(),
        },
        MotionError::DuplicateTimestamp {
            message: "test".into(),
        },
        MotionError::NegativeScale {
            message: "test".into(),
        },
        MotionError::InvalidOpacity {
            message: "test".into(),
        },
        MotionError::BrokenAnimationRange {
            message: "test".into(),
        },
        MotionError::OutOfRange {
            message: "test".into(),
        },
        MotionError::UnsupportedEasing {
            message: "test".into(),
        },
        MotionError::UnsupportedAnimationType {
            message: "test".into(),
        },
        MotionError::TransformError {
            message: "test".into(),
        },
        MotionError::Internal {
            message: "test".into(),
        },
        MotionError::UnknownPreset("test".into()),
        MotionError::InvalidDimensions {
            width: 0,
            height: 0,
        },
        MotionError::DegenerateTransform,
    ];
    for err in &errors {
        let s = err.to_string();
        assert!(!s.is_empty(), "error display must not be empty: {err:?}");
    }
}

/// MotionError: conversion to RenderError for IPC transport.
#[test]
fn boundary_error_ipc_conversion() {
    use renderer_core::error::RenderError;
    let errors = [
        MotionError::InvalidKeyframe {
            message: "test".into(),
        },
        MotionError::UnknownPreset("test".into()),
        MotionError::DegenerateTransform,
    ];
    for err in &errors {
        let render_err: RenderError = err.clone().into();
        let s = render_err.to_string();
        assert!(!s.is_empty(), "IPC error display must not be empty");
    }
}
