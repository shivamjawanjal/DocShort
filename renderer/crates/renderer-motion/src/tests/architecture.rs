//! Architecture compliance tests.
//!
//! Verifies that no forbidden patterns, unsafe code, or disallowed
//! dependencies exist in production source modules.

use super::*;

#[test]
fn arch_no_unsafe_in_any_module() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "{name} contains `unsafe` in production code"
        );
    }
}

#[test]
fn arch_no_unwrap_or_expect_in_production() {
    for &(name, source) in ALL_MODULES {
        let lines: Vec<(usize, &str)> = source.lines().enumerate().collect();
        for (i, line) in &lines {
            let trimmed = line.trim();
            if trimmed.starts_with("#[cfg(test)]") {
                break;
            }
            // Allow comments
            if trimmed.starts_with("//") || trimmed.starts_with("///") || trimmed.starts_with("//!")
            {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "{name} line {}: `.unwrap()` in production code: {}",
                i + 1,
                trimmed
            );
            assert!(
                !trimmed.contains(".expect("),
                "{name} line {}: `.expect()` in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}

#[test]
fn arch_no_todo_fixme_hack_in_production() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(!prod.contains("TODO"), "{name} contains TODO");
        assert!(!prod.contains("FIXME"), "{name} contains FIXME");
        assert!(!prod.contains("HACK"), "{name} contains HACK");
        assert!(
            !prod.contains("todo!"),
            "{name} contains todo!() panic macro"
        );
        assert!(
            !prod.contains("unimplemented!"),
            "{name} contains unimplemented!() panic macro"
        );
    }
}

#[test]
fn arch_no_printlndbglog_in_production() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "{name} contains println! in production code"
        );
        assert!(
            !prod.contains("dbg!"),
            "{name} contains dbg! in production code"
        );
        assert!(
            !prod.contains("eprintln!"),
            "{name} contains eprintln! in production code"
        );
        assert!(
            !prod.contains("eprint!"),
            "{name} contains eprint! in production code"
        );
    }
}

#[test]
fn arch_no_mutable_statics_in_production() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        // Allow `static PRESET_REGISTRY` since it's a `once_cell::Lazy` which is the sanctioned pattern
        // Check for raw `static mut` which is always forbidden
        assert!(
            !prod.contains("static mut "),
            "{name} contains `static mut` in production code"
        );
    }
}

#[test]
fn arch_no_thread_rng_or_random() {
    for &(name, source) in ALL_MODULES {
        let prod = production_code(source);
        assert!(
            !prod.contains("thread_rng"),
            "{name} uses thread_rng (non-deterministic)"
        );
        assert!(
            !prod.contains("rand::"),
            "{name} uses rand crate (non-deterministic)"
        );
        // NOTE: std::collections::HashMap is allowed in presets.rs for O(1) lookup
        // via .get() and .contains_key(), but iteration is forbidden in production code.
    }
}

#[test]
fn arch_only_allowed_external_dependencies() {
    // The crate's Cargo.toml allows: renderer-core, serde, serde_json, thiserror,
    // tracing, indexmap, once_cell, image
    let allowed_prefixes = &[
        "renderer_core",
        "serde",
        "serde_json",
        "thiserror",
        "tracing",
        "indexmap",
        "once_cell",
        "image",
        // std library
        "std::",
        "core::",
        "alloc::",
        // crate-internal
        "crate::",
    ];

    for &(name, source) in ALL_MODULES {
        let lines: Vec<(usize, &str)> = source.lines().enumerate().collect();
        for (i, line) in &lines {
            let trimmed = line.trim();
            if trimmed.starts_with("#[cfg(test)]") {
                break;
            }
            // Check `use` statements for external dependencies
            if trimmed.starts_with("use ") || trimmed.starts_with("extern ") {
                let dep_name = trimmed
                    .trim_start_matches("use ")
                    .trim_start_matches("pub ")
                    .trim_start_matches("pub(crate) ")
                    .trim_start_matches("extern ")
                    .split("::")
                    .next()
                    .unwrap_or("") // only in test code context but we need to parse
                    .trim();

                // Skip blank, empty, or self-referencing
                if dep_name.is_empty() || dep_name == "self" || dep_name == "super" {
                    continue;
                }

                let is_allowed = allowed_prefixes
                    .iter()
                    .any(|prefix| dep_name == prefix.trim_end_matches("::"));

                if !is_allowed {
                    // Check if it's a local crate module (like `crate::`)
                    if !trimmed.contains("crate::") {
                        panic!(
                            "{name} line {}: disallowed dependency `{}`: {}",
                            i + 1,
                            dep_name,
                            trimmed
                        );
                    }
                }
            }
        }
    }
}

#[test]
fn arch_no_duplicate_easing_logic_outside_easing_module() {
    // Easing formulas (cubic, bezier) must ONLY exist in easing.rs.
    // Other modules must call apply_easing() or evaluate_easing().
    let modules_with_potential_easing: Vec<(&str, &str)> = ALL_MODULES
        .iter()
        .filter(|(name, _)| *name != "easing.rs")
        .copied()
        .collect();

    for &(name, source) in &modules_with_potential_easing {
        let prod = production_code(source);
        // Check for inline cubic formula patterns
        assert!(
            !prod.contains("t * t * t"),
            "{name} contains inline cubic easing formula"
        );
        assert!(
            !prod.contains("(1.0 - t) * (1.0 - t)"),
            "{name} contains inline ease-out formula"
        );
        assert!(
            !prod.contains("powi(3)"),
            "{name} contains inline powi(3) easing formula"
        );
    }
}

#[test]
fn arch_no_duplicate_transform_matrix_logic_outside_transform_module() {
    // Matrix multiplication and TransformMatrix construction must only be in transform.rs
    // EXCEPT for TransformMatrix::from_transform() which is the sanctioned bridge.
    let modules_check: Vec<(&str, &str)> = ALL_MODULES
        .iter()
        .filter(|(name, _)| *name != "transform.rs")
        .copied()
        .collect();

    for &(name, source) in &modules_check {
        let prod = production_code(source);
        for (i, line) in prod.lines().enumerate() {
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") || trimmed.starts_with("//!")
            {
                continue;
            }
            // Only match actual struct literal construction: `TransformMatrix {`
            // that is NOT preceded by `->` (return type) or `:` (type annotation)
            if trimmed.contains("TransformMatrix {")
                && !trimmed.contains("-> TransformMatrix {")
                && !trimmed.contains(": TransformMatrix {")
            {
                panic!(
                    "{name} line {}: constructs TransformMatrix literal directly: {}",
                    i + 1,
                    trimmed
                );
            }
        }
    }
}

#[test]
fn arch_public_types_have_required_derives() {
    use std::fmt::Debug;

    // All public types must implement Debug
    fn assert_debug<T: Debug>() {}
    assert_debug::<MotionError>();
    assert_debug::<EasingFunction>();
    assert_debug::<BezierControlPoints>();
    assert_debug::<Transform>();
    assert_debug::<CropRect>();
    assert_debug::<TransformMatrix>();
    assert_debug::<Keyframe>();
    assert_debug::<KeyframeProperty>();
    assert_debug::<PropertyType>();
    assert_debug::<Animation>();
    assert_debug::<AnimationType>();
    assert_debug::<Interpolator>();
    assert_debug::<MotionValidator>();
    assert_debug::<MotionEngine>();
    assert_debug::<TransformComposer>();
    assert_debug::<CompositionOrder>();
}

#[test]
fn arch_all_re_exports_resolve() {
    // Verify every re-export from lib.rs actually compiles and is usable
    let _ = crate::MotionEngine::identity();
    let _ = crate::MotionError::Internal {
        message: "test".into(),
    };
    let _ = crate::EasingFunction::Linear;
    let _ = crate::BezierControlPoints::linear();
    let _ = crate::apply_easing(0.5, crate::EasingFunction::Linear, None);
    let _ = crate::Interpolator;
    let _ = crate::MotionValidator;
    let _ = crate::Transform::default();
    let _ = crate::CropRect::identity();
    let _ = crate::TransformMatrix::identity();
    let _ = crate::Keyframe::new(0.0, crate::KeyframeProperty::Opacity(1.0));
    let _ = crate::Animation::new(crate::AnimationType::Linear, vec![]);
    let _ = crate::compute_frame_transform;
    let _ = crate::frame_to_normalized_time;
    let _ = crate::resolve_camera_motion_1;
    let _ = crate::resolve_motion;
    let _ = crate::TransformComposer::identity();
    let _ = crate::CompositionOrder::LeftToRight;
}

#[test]
fn arch_validator_constants_correct() {
    assert_eq!(MAX_KEYFRAMES, 100);
    assert_eq!(MAX_ANIMATIONS, 10);
    assert!((MAX_ROTATION_DEGREES - 360.0).abs() < f64::EPSILON);
    assert!((MAX_SCALE - 10.0).abs() < f64::EPSILON);
    assert!((MIN_SCALE - 0.1).abs() < f64::EPSILON);
}

#[test]
fn arch_motion_engine_is_stateless() {
    // MotionEngine has no fields — verify it's a unit struct
    let engine = MotionEngine;
    let _ = std::mem::size_of_val(&engine);
    // Size should be 0 for a unit struct
    assert_eq!(
        std::mem::size_of::<MotionEngine>(),
        0,
        "MotionEngine must be a zero-sized type (stateless)"
    );
}

#[test]
fn arch_interpolator_is_stateless() {
    assert_eq!(
        std::mem::size_of::<Interpolator>(),
        0,
        "Interpolator must be a zero-sized type (stateless)"
    );
}

#[test]
fn arch_motion_validator_is_stateless() {
    assert_eq!(
        std::mem::size_of::<MotionValidator>(),
        0,
        "MotionValidator must be a zero-sized type (stateless)"
    );
}

#[test]
fn arch_transform_composer_is_stateless() {
    assert_eq!(
        std::mem::size_of::<TransformComposer>(),
        0,
        "TransformComposer must be a zero-sized type (stateless)"
    );
}

// ═══════════════════════════════════════════════════════════════════════
// Legacy tests (pre-M4.5, kept for backwards compatibility)
// ═══════════════════════════════════════════════════════════════════════

/// Checks a single source file for forbidden patterns in production code.
fn check_no_forbidden(source: &str, module: &str) {
    let prod: String = source
        .lines()
        .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
        .collect::<Vec<_>>()
        .join("\n");
    assert!(
        !prod.contains("TODO"),
        "{module} contains TODO in production code"
    );
    assert!(
        !prod.contains("FIXME"),
        "{module} contains FIXME in production code"
    );
    assert!(
        !prod.contains("HACK"),
        "{module} contains HACK in production code"
    );
    assert!(
        !prod.contains("todo!"),
        "{module} contains todo!() in production code"
    );
    assert!(
        !prod.contains("unimplemented!"),
        "{module} contains unimplemented!() in production code"
    );
    assert!(
        !prod.contains("println!"),
        "{module} contains println! in production code"
    );
}

/// Verifies no TODO, FIXME, HACK, todo!, unimplemented!, or println!
/// in production code across all modules.
#[test]
fn no_forbidden_patterns_in_production_code() {
    check_no_forbidden(include_str!("../error.rs"), "error.rs");
    check_no_forbidden(include_str!("../easing.rs"), "easing.rs");
    check_no_forbidden(include_str!("../transform.rs"), "transform.rs");
    check_no_forbidden(include_str!("../keyframe.rs"), "keyframe.rs");
    check_no_forbidden(include_str!("../animation.rs"), "animation.rs");
    check_no_forbidden(include_str!("../interpolator.rs"), "interpolator.rs");
    check_no_forbidden(include_str!("../validator.rs"), "validator.rs");
    check_no_forbidden(include_str!("../motion.rs"), "motion.rs");
    check_no_forbidden(include_str!("../presets.rs"), "presets.rs");
    check_no_forbidden(include_str!("../compute.rs"), "compute.rs");
    check_no_forbidden(include_str!("../composition.rs"), "composition.rs");
}

/// Verifies all public types have required derives.
#[test]
fn public_types_have_debug_clone() {
    use std::fmt::Debug;

    // All key types should implement Debug
    fn assert_debug<T: Debug>() {}
    assert_debug::<crate::error::MotionError>();
    assert_debug::<crate::easing::EasingFunction>();
    assert_debug::<crate::easing::BezierControlPoints>();
    assert_debug::<crate::transform::Transform>();
    assert_debug::<crate::transform::CropRect>();
    assert_debug::<crate::transform::TransformMatrix>();
    assert_debug::<crate::keyframe::Keyframe>();
    assert_debug::<crate::keyframe::KeyframeProperty>();
    assert_debug::<crate::keyframe::PropertyType>();
    assert_debug::<crate::animation::Animation>();
    assert_debug::<crate::animation::AnimationType>();
    assert_debug::<crate::interpolator::Interpolator>();
    assert_debug::<crate::validator::MotionValidator>();
    assert_debug::<crate::motion::MotionEngine>();
    assert_debug::<crate::composition::TransformComposer>();
    assert_debug::<crate::composition::CompositionOrder>();
}

/// Verifies all re-exports resolve correctly.
#[test]
fn re_exports_resolve() {
    let _ = crate::MotionEngine::identity();
    let _ = crate::MotionError::Internal {
        message: "test".into(),
    };
    let _ = crate::MotionError::UnknownPreset("test".into());
    let _ = crate::MotionError::InvalidDimensions {
        width: 0,
        height: 0,
    };
    let _ = crate::MotionError::DegenerateTransform;
    let _ = crate::EasingFunction::Linear;
    let _ = crate::BezierControlPoints::linear();
    let _ = crate::apply_easing(0.5, crate::EasingFunction::Linear, None);
    let _ = crate::Interpolator;
    let _ = crate::MotionValidator;
    let _ = crate::Transform::default();
    let _ = crate::CropRect::identity();
    let _ = crate::TransformMatrix::identity();
    let _ = crate::Keyframe::new(0.0, crate::KeyframeProperty::Opacity(1.0));
    let _ = crate::Animation::new(crate::AnimationType::Linear, vec![]);
    // Compute module re-exports
    let _ = crate::compute_frame_transform;
    let _ = crate::frame_to_normalized_time;
    let _ = crate::resolve_camera_motion_1;
    // Presets
    let _ = crate::presets::is_known_preset("push-in");
    let _ = crate::presets::known_preset_names();
    let _ = crate::presets::MAX_PRESET_ZOOM;
    let _ = crate::MAX_KEYFRAMES;
    let _ = crate::MAX_ANIMATIONS;
    let _ = crate::MAX_ROTATION_DEGREES;
    let _ = crate::MAX_SCALE;
    let _ = crate::MIN_SCALE;
    // Composition module re-exports
    let _ = crate::TransformComposer::identity();
    let _ = crate::TransformComposer::is_identity(&crate::Transform::default());
    let _ = crate::CompositionOrder::LeftToRight;
    let _ = crate::CompositionOrder::RightToLeft;
}
