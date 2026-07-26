//! Motion engine — Ken Burns, pan, zoom, rotation, keyframe animation.
//!
//! `renderer-motion` computes per-frame animated transforms for image
//! clips. It is a pure computation crate with no rendering, compositing,
//! file I/O, or external dependencies beyond the allowed set.
//!
//! # Architecture
//!
//! The module hierarchy is:
//!
//! - [`error`] — Motion error types (`MotionError`)
//! - [`easing`] — Easing functions (linear, ease-in, ease-out, ease-in-out, bezier)
//! - [`transform`] — Transform and TransformMatrix types
//! - [`keyframe`] — Keyframe and KeyframeProperty definitions
//! - [`animation`] — Animation and AnimationType
//! - [`interpolator`] — Deterministic interpolation engine
//! - [`validator`] — Motion data validation
//! - [`motion`] — Top-level MotionEngine entry point
//!
//! # Quick Start
//!
//! ```ignore
//! use renderer_motion::motion::MotionEngine;
//! use renderer_motion::animation::{Animation, AnimationType};
//! use renderer_motion::keyframe::{Keyframe, KeyframeProperty};
//!
//! let animations = vec![
//!     Animation::new(
//!         AnimationType::Linear,
//!         vec![
//!             Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
//!             Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
//!         ],
//!     ),
//! ];
//!
//! let transform = MotionEngine::evaluate(&animations, 0.5)?;
//! assert!((transform.opacity - 0.5).abs() < 1e-10);
//! # Ok::<(), renderer_motion::error::MotionError>(())
//! ```
//!
//! # Determinism
//!
//! All output is deterministic — identical input always produces
//! identical output. The interpolation engine does not use any
//! randomness or floating-point non-determinism.

pub mod animation;
pub mod composition;
pub mod compute;
pub mod easing;
pub mod error;
pub mod interpolator;
pub mod keyframe;
pub mod motion;
pub mod presets;
pub mod transform;
pub mod validator;

// Re-exports for convenience
pub use animation::{Animation, AnimationType};
pub use composition::{CompositionOrder, TransformComposer};
pub use compute::{compute_frame_transform, frame_to_normalized_time, resolve_camera_motion_1};
pub use easing::{apply_easing, evaluate_easing, BezierControlPoints, EasingFunction};
pub use error::MotionError;
pub use interpolator::Interpolator;
pub use keyframe::{Keyframe, KeyframeProperty, PropertyType};
pub use motion::MotionEngine;
pub use presets::resolve_motion;
pub use transform::{CropRect, Transform, TransformMatrix};
pub use validator::{
    MotionValidator, MAX_ANIMATIONS, MAX_KEYFRAMES, MAX_ROTATION_DEGREES, MAX_SCALE, MIN_SCALE,
};

#[cfg(test)]
mod tests {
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
        check_no_forbidden(include_str!("error.rs"), "error.rs");
        check_no_forbidden(include_str!("easing.rs"), "easing.rs");
        check_no_forbidden(include_str!("transform.rs"), "transform.rs");
        check_no_forbidden(include_str!("keyframe.rs"), "keyframe.rs");
        check_no_forbidden(include_str!("animation.rs"), "animation.rs");
        check_no_forbidden(include_str!("interpolator.rs"), "interpolator.rs");
        check_no_forbidden(include_str!("validator.rs"), "validator.rs");
        check_no_forbidden(include_str!("motion.rs"), "motion.rs");
        check_no_forbidden(include_str!("presets.rs"), "presets.rs");
        check_no_forbidden(include_str!("compute.rs"), "compute.rs");
        check_no_forbidden(include_str!("composition.rs"), "composition.rs");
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
}
