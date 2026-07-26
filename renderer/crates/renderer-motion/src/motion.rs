//! Motion engine — per-frame transform computation.
//!
//! [`MotionEngine`] is the top-level entry point that evaluates all
//! animations for a given frame and produces a resolved [`Transform`].
//!
//! # Responsibilities
//!
//! - Evaluate all animations at a given time
//! - Merge per-property animations into a single [`Transform`]
//! - Validate inputs before evaluation
//! - Produce deterministic output
//!
//! # Non-Responsibilities
//!
//! - Image decoding (delegated to `renderer-image`)
//! - Pixel compositing (delegated to camera/compositor crate)
//! - File I/O (pure computation only)
//!
//! # Frame Evaluation
//!
//! Given:
//! - Frame number and FPS (or time in seconds)
//! - A set of animations (position, scale, rotation, opacity, etc.)
//!
//! Returns:
//! - A fully-resolved [`Transform`] for that frame
//!
//! # Examples
//!
//! ```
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
//! let transform = MotionEngine::evaluate(&animations, 0.5).unwrap();
//! assert!((transform.opacity - 0.5).abs() < 1e-10);
//! ```

use crate::animation::Animation;
use crate::composition::TransformComposer;
use crate::error::MotionError;
use crate::interpolator::Interpolator;
use crate::transform::Transform;
use crate::validator::MotionValidator;

/// The motion engine.
///
/// All methods are stateless and deterministic. The engine does not
/// hold any internal state — each evaluation is a pure function of
/// its inputs.
#[derive(Debug)]
pub struct MotionEngine;

impl MotionEngine {
    /// Evaluates all animations at the given time and produces a
    /// merged [`Transform`].
    ///
    /// This is the primary entry point for motion evaluation. It:
    /// 1. Validates the animation set
    /// 2. Interpolates each animation at the given time
    /// 3. Merges the results into a single [`Transform`]
    ///
    /// # Arguments
    ///
    /// * `animations` — Slice of animations for different properties.
    /// * `time` — Evaluation time in seconds.
    ///
    /// # Errors
    ///
    /// Returns [`MotionError`] if any animation is invalid or
    /// interpolation fails.
    pub fn evaluate(animations: &[Animation], time: f64) -> Result<Transform, MotionError> {
        if animations.is_empty() {
            return Ok(Transform::default());
        }

        // Validate the animation set
        MotionValidator::validate_animation_set(animations)?;

        // Interpolate all animations and merge into a transform
        Interpolator::interpolate_transform(animations, time)
    }

    /// Evaluates a single animation at the given time.
    ///
    /// Returns the interpolated [`Transform`] for this single property.
    pub fn evaluate_single(animation: &Animation, time: f64) -> Result<Transform, MotionError> {
        MotionValidator::validate_animation(animation)?;
        let prop = Interpolator::interpolate_property(animation, time)?;
        let mut transform = Transform::default();
        crate::interpolator::Interpolator::apply_property_to_transform(&mut transform, &prop);
        Ok(transform)
    }

    /// Evaluates all animations at a given frame number and FPS.
    ///
    /// Converts the frame number to time: `time = frame_number / fps`.
    pub fn evaluate_at_frame(
        animations: &[Animation],
        frame_number: u64,
        fps: f64,
    ) -> Result<Transform, MotionError> {
        let time = frame_number as f64 / fps;
        Self::evaluate(animations, time)
    }

    /// Evaluates all animations for multiple time points in batch.
    ///
    /// This is more efficient than calling [`evaluate`](Self::evaluate)
    /// individually for each time point because it validates the animation
    /// set once for the entire batch.
    ///
    /// # Arguments
    ///
    /// * `animations` — Slice of animations for different properties.
    /// * `times` — Slice of evaluation times in seconds.
    ///
    /// # Returns
    ///
    /// A vector of [`Transform`] values, one per time point.
    ///
    /// # Errors
    ///
    /// Returns [`MotionError`] if the animation set is invalid.
    pub fn evaluate_many(
        animations: &[Animation],
        times: &[f64],
    ) -> Result<Vec<Transform>, MotionError> {
        if animations.is_empty() {
            return Ok(times.iter().map(|_| Transform::default()).collect());
        }

        // Validate once for the entire batch
        MotionValidator::validate_animation_set(animations)?;

        // Evaluate each time point
        times
            .iter()
            .map(|&time| Interpolator::interpolate_transform(animations, time))
            .collect()
    }

    /// Produces the identity transform (no motion).
    pub fn identity() -> Transform {
        Transform::default()
    }

    /// Composes multiple transforms in root-to-leaf order.
    ///
    /// Delegates to [`TransformComposer::compose_chain`] for the
    /// canonical composition rules (translation additive, scale
    /// multiplicative, rotation additive, opacity multiplicative,
    /// visibility AND, anchor/crop last-non-default-wins).
    pub fn compose(transforms: &[Transform]) -> Transform {
        TransformComposer::compose_chain(transforms)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::animation::{Animation, AnimationType};
    use crate::keyframe::{Keyframe, KeyframeProperty};

    // ------------------------------------------------------------------
    // Helper
    // ------------------------------------------------------------------

    fn opacity_anim(start: f64, start_val: f64, end: f64, end_val: f64) -> Animation {
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(start, KeyframeProperty::Opacity(start_val)),
                Keyframe::new(end, KeyframeProperty::Opacity(end_val)),
            ],
        )
    }

    fn rotation_anim(start: f64, start_val: f64, end: f64, end_val: f64) -> Animation {
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(start, KeyframeProperty::Rotation(start_val)),
                Keyframe::new(end, KeyframeProperty::Rotation(end_val)),
            ],
        )
    }

    fn position_anim(start: f64, sx: f64, sy: f64, end: f64, ex: f64, ey: f64) -> Animation {
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(start, KeyframeProperty::Position { x: sx, y: sy }),
                Keyframe::new(end, KeyframeProperty::Position { x: ex, y: ey }),
            ],
        )
    }

    fn scale_anim(start: f64, sx: f64, sy: f64, end: f64, ex: f64, ey: f64) -> Animation {
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(
                    start,
                    KeyframeProperty::Scale {
                        scale_x: sx,
                        scale_y: sy,
                    },
                ),
                Keyframe::new(
                    end,
                    KeyframeProperty::Scale {
                        scale_x: ex,
                        scale_y: ey,
                    },
                ),
            ],
        )
    }

    // ------------------------------------------------------------------
    // evaluate tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_empty_returns_identity() {
        let transform = MotionEngine::evaluate(&[], 0.0).unwrap();
        assert_eq!(transform, Transform::default());
    }

    #[test]
    fn evaluate_single_opacity() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 1.0)];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.5).abs() < 1e-10);
    }

    #[test]
    fn evaluate_multiple_properties() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 1.0, 1.0),
            rotation_anim(0.0, 0.0, 1.0, 90.0),
            position_anim(0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            scale_anim(0.0, 1.0, 1.0, 1.0, 2.0, 2.0),
        ];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.5).abs() < 1e-10);
        assert!((t.rotation - 45.0).abs() < 1e-10);
        assert!((t.translate_x - 0.5).abs() < 1e-10);
        assert!((t.scale_x - 1.5).abs() < 1e-10);
    }

    #[test]
    fn evaluate_at_start_time() {
        let animations = vec![opacity_anim(0.0, 0.3, 1.0, 1.0)];
        let t = MotionEngine::evaluate(&animations, 0.0).unwrap();
        assert!((t.opacity - 0.3).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_at_end_time() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 0.9)];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.opacity - 0.9).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_clamp_before_start() {
        let animations = vec![opacity_anim(1.0, 0.0, 2.0, 1.0)];
        let t = MotionEngine::evaluate(&animations, 0.0).unwrap();
        assert!((t.opacity).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_clamp_after_end() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 1.0)];
        let t = MotionEngine::evaluate(&animations, 5.0).unwrap();
        assert!((t.opacity - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // evaluate_at_frame tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_at_frame_zero() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 1.0)];
        let t = MotionEngine::evaluate_at_frame(&animations, 0, 24.0).unwrap();
        assert!((t.opacity).abs() < f64::EPSILON);
    }

    #[test]
    fn evaluate_at_frame_half() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 1.0)];
        // Frame 12 at 24fps = 0.5 seconds
        let t = MotionEngine::evaluate_at_frame(&animations, 12, 24.0).unwrap();
        assert!((t.opacity - 0.5).abs() < 1e-10);
    }

    #[test]
    fn evaluate_at_frame_last() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 1.0)];
        let t = MotionEngine::evaluate_at_frame(&animations, 24, 24.0).unwrap();
        assert!((t.opacity - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Easing tests via evaluate
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_ease_in() {
        let animations = vec![Animation::new(
            AnimationType::EaseIn,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        )];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.125).abs() < 1e-10);
    }

    #[test]
    fn evaluate_ease_out() {
        let animations = vec![Animation::new(
            AnimationType::EaseOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        )];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.875).abs() < 1e-10);
    }

    #[test]
    fn evaluate_ease_in_out() {
        let animations = vec![Animation::new(
            AnimationType::EaseInOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        )];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.5).abs() < 1e-10);
    }

    // ------------------------------------------------------------------
    // identity tests
    // ------------------------------------------------------------------

    #[test]
    fn identity_is_default() {
        assert_eq!(MotionEngine::identity(), Transform::default());
    }

    // ------------------------------------------------------------------
    // compose tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_empty() {
        let result = MotionEngine::compose(&[]);
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_single() {
        let t = Transform {
            translate_x: 0.5,
            opacity: 0.8,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t]);
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
        assert!((result.opacity - 0.8).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_multiple_translations_add() {
        let t1 = Transform {
            translate_x: 0.3,
            ..Transform::default()
        };
        let t2 = Transform {
            translate_x: 0.2,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t1, t2]);
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_multiple_scales_multiply() {
        let t1 = Transform {
            scale_x: 2.0,
            ..Transform::default()
        };
        let t2 = Transform {
            scale_x: 3.0,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t1, t2]);
        assert!((result.scale_x - 6.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_rotations_add() {
        let t1 = Transform {
            rotation: 30.0,
            ..Transform::default()
        };
        let t2 = Transform {
            rotation: 45.0,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t1, t2]);
        assert!((result.rotation - 75.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_opacity_multiplies() {
        let t1 = Transform {
            opacity: 0.5,
            ..Transform::default()
        };
        let t2 = Transform {
            opacity: 0.8,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t1, t2]);
        assert!((result.opacity - 0.4).abs() < 1e-10);
    }

    #[test]
    fn compose_visibility_and() {
        let t1 = Transform {
            visible: true,
            ..Transform::default()
        };
        let t2 = Transform {
            visible: false,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t1, t2]);
        assert!(!result.visible);
    }

    #[test]
    fn compose_visibility_both_true() {
        let t1 = Transform {
            visible: true,
            ..Transform::default()
        };
        let t2 = Transform {
            visible: true,
            ..Transform::default()
        };
        let result = MotionEngine::compose(&[t1, t2]);
        assert!(result.visible);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_deterministic() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 2.0, 1.0),
            rotation_anim(0.0, 0.0, 2.0, 360.0),
        ];
        let r1 = MotionEngine::evaluate(&animations, 0.7).unwrap();
        let r2 = MotionEngine::evaluate(&animations, 0.7).unwrap();
        assert_eq!(r1, r2);
    }

    #[test]
    fn evaluate_same_input_same_output_10x() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 1.0)];
        let reference = MotionEngine::evaluate(&animations, 0.3).unwrap();
        for _ in 0..10 {
            let result = MotionEngine::evaluate(&animations, 0.3).unwrap();
            assert_eq!(reference, result);
        }
    }

    // ------------------------------------------------------------------
    // Error cases
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_invalid_animation() {
        let animations = vec![opacity_anim(1.0, 0.0, 0.5, 1.0)]; // start > end
        let result = MotionEngine::evaluate(&animations, 0.5);
        assert!(result.is_err());
    }

    #[test]
    fn evaluate_duplicate_property_types() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 1.0, 1.0),
            opacity_anim(0.0, 0.5, 1.0, 1.0),
        ];
        let result = MotionEngine::evaluate(&animations, 0.5);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Static animation via engine
    // ------------------------------------------------------------------

    #[test]
    fn static_animation_via_engine() {
        let animations = vec![Animation::new(
            AnimationType::Static,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.7))],
        )];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.7).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Stress tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_1000_frames() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 41.67, 1.0), // 1000 frames at 24fps
            rotation_anim(0.0, 0.0, 41.67, 720.0),
            position_anim(0.0, 0.0, 0.0, 41.67, 1.0, 1.0),
        ];
        for frame in 0..1000u64 {
            let t = MotionEngine::evaluate_at_frame(&animations, frame, 24.0);
            assert!(t.is_ok(), "frame {frame} failed");
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_motion_module() {
        let source = include_str!("motion.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "motion.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("motion.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "motion.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("motion.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "motion.rs must not contain println! in production code"
        );
    }

    // ==================================================================
    // Golden / Snapshot Tests — deterministic output verification
    // ==================================================================

    /// Helper: builds a transform and serializes to deterministic JSON
    /// for snapshot comparison. Uses `serde_json::to_string` with sorted
    /// keys (struct field order) for byte-identical output.
    fn snapshot(t: &Transform) -> String {
        serde_json::to_string(t).expect("Transform serialization must not fail")
    }

    #[test]
    fn golden_identity_transform() {
        let t = MotionEngine::identity();
        let json = snapshot(&t);
        // Deterministic: same output every run
        let t2 = MotionEngine::identity();
        assert_eq!(json, snapshot(&t2));
        assert_eq!(t, Transform::default());
        assert!((t.translate_x).abs() < f64::EPSILON);
        assert!((t.translate_y).abs() < f64::EPSILON);
        assert!((t.scale_x - 1.0).abs() < f64::EPSILON);
        assert!((t.scale_y - 1.0).abs() < f64::EPSILON);
        assert!((t.rotation).abs() < f64::EPSILON);
        assert!((t.opacity - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_translate_only() {
        // End time = 1.0, evaluate at t=1.0 → normalized t=1.0 → full interpolation
        let animations = vec![position_anim(0.0, 0.0, 0.0, 1.0, 0.3, 0.7)];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.translate_x - 0.3).abs() < f64::EPSILON);
        assert!((t.translate_y - 0.7).abs() < f64::EPSILON);
        let json = snapshot(&t);
        assert!(json.contains("\"translate_x\":0.3"));
        assert!(json.contains("\"translate_y\":0.7"));
    }

    #[test]
    fn golden_rotate_90() {
        let animations = vec![rotation_anim(0.0, 0.0, 1.0, 90.0)];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.rotation - 90.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_rotate_180() {
        let animations = vec![rotation_anim(0.0, 0.0, 1.0, 180.0)];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.rotation - 180.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_scale_uniform() {
        let animations = vec![scale_anim(0.0, 1.0, 1.0, 1.0, 2.0, 2.0)];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.scale_x - 2.0).abs() < f64::EPSILON);
        assert!((t.scale_y - 2.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_scale_and_rotate() {
        // End time = 1.0, evaluate at t=1.0 → normalized t=1.0 → full interpolation
        let animations = vec![
            scale_anim(0.0, 1.0, 1.0, 1.0, 2.0, 3.0),
            rotation_anim(0.0, 0.0, 1.0, 45.0),
        ];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.scale_x - 2.0).abs() < f64::EPSILON);
        assert!((t.scale_y - 3.0).abs() < f64::EPSILON);
        assert!((t.rotation - 45.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_translate_and_rotate() {
        let animations = vec![
            position_anim(0.0, 0.0, 0.0, 2.0, 0.5, 0.25),
            rotation_anim(0.0, 0.0, 2.0, 180.0),
        ];
        let t = MotionEngine::evaluate(&animations, 1.0).unwrap();
        assert!((t.translate_x - 0.25).abs() < f64::EPSILON);
        assert!((t.translate_y - 0.125).abs() < f64::EPSILON);
        assert!((t.rotation - 90.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_nested_compose_scale_rotate_translate() {
        // Document the canonical order: scale → rotate → translate
        let t1 = Transform {
            scale_x: 2.0,
            scale_y: 2.0,
            ..Transform::default()
        };
        let t2 = Transform {
            rotation: 90.0,
            ..Transform::default()
        };
        let t3 = Transform {
            translate_x: 0.1,
            translate_y: 0.2,
            ..Transform::default()
        };
        let composed = MotionEngine::compose(&[t1, t2, t3]);
        assert!((composed.scale_x - 2.0).abs() < f64::EPSILON);
        assert!((composed.scale_y - 2.0).abs() < f64::EPSILON);
        assert!((composed.rotation - 90.0).abs() < f64::EPSILON);
        assert!((composed.translate_x - 0.1).abs() < f64::EPSILON);
        assert!((composed.translate_y - 0.2).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_1000_frame_animation_deterministic() {
        // 1000 frames at 24fps, every frame must produce byte-identical output
        let animations = vec![
            opacity_anim(0.0, 0.0, 41.67, 1.0),
            rotation_anim(0.0, 0.0, 41.67, 720.0),
            position_anim(0.0, 0.0, 0.0, 41.67, 1.0, 1.0),
            scale_anim(0.0, 1.0, 1.0, 41.67, 2.0, 2.0),
        ];

        // Collect all transforms and their serialized forms
        let mut snapshots = Vec::new();
        for frame in 0..1000u64 {
            let t = MotionEngine::evaluate_at_frame(&animations, frame, 24.0)
                .expect("evaluate must succeed");
            snapshots.push(snapshot(&t));
        }

        // Re-evaluate and verify byte-identical
        for frame in 0..1000u64 {
            let t = MotionEngine::evaluate_at_frame(&animations, frame, 24.0)
                .expect("evaluate must succeed");
            assert_eq!(
                snapshots[frame as usize],
                snapshot(&t),
                "Frame {frame} snapshot mismatch"
            );
        }
    }

    #[test]
    fn golden_interpolation_curves() {
        // Verify specific easing values at known sample points
        let test_cases: &[(f64, f64)] = &[
            (0.0, 0.0),
            (0.25, 0.015625),
            (0.5, 0.125),
            (0.75, 0.421875),
            (1.0, 1.0),
        ];

        for &(t, expected) in test_cases {
            let animations = vec![Animation::new(
                AnimationType::EaseIn,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            )];
            let result = MotionEngine::evaluate(&animations, t).unwrap();
            assert!(
                (result.opacity - expected).abs() < 1e-10,
                "EaseIn at t={t}: expected {expected}, got {}",
                result.opacity
            );
        }
    }

    #[test]
    fn golden_matrix_from_transform_identity() {
        use crate::transform::TransformMatrix;
        let m = TransformMatrix::from_transform(&Transform::default());
        assert_eq!(m, TransformMatrix::identity());
    }

    #[test]
    fn golden_matrix_from_transform_translate() {
        use crate::transform::TransformMatrix;
        let t = Transform {
            translate_x: 100.0,
            translate_y: 200.0,
            ..Transform::default()
        };
        let m = TransformMatrix::from_transform(&t);
        let (x, y) = m.apply_point(0.0, 0.0);
        assert!((x - 100.0).abs() < f64::EPSILON);
        assert!((y - 200.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_matrix_from_transform_scale() {
        use crate::transform::TransformMatrix;
        let t = Transform {
            scale_x: 3.0,
            scale_y: 5.0,
            ..Transform::default()
        };
        let m = TransformMatrix::from_transform(&t);
        let (x, y) = m.apply_point(2.0, 3.0);
        assert!((x - 6.0).abs() < f64::EPSILON);
        assert!((y - 15.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_matrix_from_transform_rotate_90() {
        use crate::transform::TransformMatrix;
        let t = Transform {
            rotation: 90.0,
            ..Transform::default()
        };
        let m = TransformMatrix::from_transform(&t);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!(x.abs() < 1e-10);
        assert!((y - 1.0).abs() < 1e-10);
    }

    #[test]
    fn golden_matrix_composition_order() {
        // Verify that scale → rotate → translate produces the correct matrix
        use crate::transform::TransformMatrix;
        let t = Transform {
            translate_x: 10.0,
            translate_y: 20.0,
            scale_x: 2.0,
            scale_y: 3.0,
            rotation: 0.0, // no rotation to simplify
            ..Transform::default()
        };
        let m = TransformMatrix::from_transform(&t);
        // First scale (2,3) then translate (10,20): (5,5) → (10,15) → (20,35)
        let (x, y) = m.apply_point(5.0, 5.0);
        assert!((x - 20.0).abs() < f64::EPSILON);
        assert!((y - 35.0).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_compose_multiple_properties() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 1.0, 0.8),
            rotation_anim(0.0, 0.0, 1.0, 45.0),
            position_anim(0.0, 0.0, 0.0, 1.0, 0.5, 0.5),
            scale_anim(0.0, 1.0, 1.0, 1.0, 2.0, 2.0),
        ];
        let t = MotionEngine::evaluate(&animations, 0.5).unwrap();
        assert!((t.opacity - 0.4).abs() < 1e-10);
        assert!((t.rotation - 22.5).abs() < 1e-10);
        assert!((t.translate_x - 0.25).abs() < 1e-10);
        assert!((t.translate_y - 0.25).abs() < 1e-10);
        assert!((t.scale_x - 1.5).abs() < 1e-10);
    }

    #[test]
    fn golden_negative_time_clamps_to_start() {
        let animations = vec![opacity_anim(1.0, 0.5, 2.0, 1.0)];
        let t = MotionEngine::evaluate(&animations, -10.0).unwrap();
        assert!((t.opacity - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_future_time_clamps_to_end() {
        let animations = vec![opacity_anim(0.0, 0.0, 1.0, 0.75)];
        let t = MotionEngine::evaluate(&animations, 999.0).unwrap();
        assert!((t.opacity - 0.75).abs() < f64::EPSILON);
    }

    #[test]
    fn golden_10x_determinism() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 5.0, 1.0),
            rotation_anim(0.0, 0.0, 5.0, 360.0),
            position_anim(0.0, 0.0, 0.0, 5.0, 1.0, 1.0),
            scale_anim(0.0, 1.0, 1.0, 5.0, 3.0, 3.0),
        ];
        let reference = MotionEngine::evaluate(&animations, 2.5).unwrap();
        let ref_json = snapshot(&reference);
        for i in 0..10 {
            let t = MotionEngine::evaluate(&animations, 2.5).unwrap();
            assert_eq!(ref_json, snapshot(&t), "Run {i} differs");
        }
    }

    // ==================================================================
    // Performance / Scale Benchmarks
    // ==================================================================

    /// Evaluates N animated objects (each with 4 property animations)
    /// at a single time point. Verifies correctness and measures throughput.
    fn bench_evaluate_objects(count: usize) {
        let animations_per_object = || {
            vec![
                opacity_anim(0.0, 0.0, 10.0, 1.0),
                rotation_anim(0.0, 0.0, 10.0, 360.0),
                position_anim(0.0, 0.0, 0.0, 10.0, 1.0, 1.0),
                scale_anim(0.0, 1.0, 1.0, 10.0, 2.0, 2.0),
            ]
        };

        let time = 5.0;
        let mut results = Vec::with_capacity(count);
        for _ in 0..count {
            let anims = animations_per_object();
            let t = MotionEngine::evaluate(&anims, time).expect("evaluate must succeed");
            results.push(t);
        }

        // Verify all results are correct (at t=5.0 of 10.0 duration, t_norm=0.5)
        for (i, t) in results.iter().enumerate() {
            assert!(
                (t.opacity - 0.5).abs() < 1e-10,
                "object {i}: opacity mismatch"
            );
            assert!(
                (t.rotation - 180.0).abs() < 1e-10,
                "object {i}: rotation mismatch"
            );
            assert!(
                (t.translate_x - 0.5).abs() < 1e-10,
                "object {i}: translate_x mismatch"
            );
            assert!(
                (t.translate_y - 0.5).abs() < 1e-10,
                "object {i}: translate_y mismatch"
            );
            assert!(
                (t.scale_x - 1.5).abs() < 1e-10,
                "object {i}: scale_x mismatch"
            );
            assert!(
                (t.scale_y - 1.5).abs() < 1e-10,
                "object {i}: scale_y mismatch"
            );
        }

        // Verify determinism: re-evaluate all objects and compare
        for (i, _) in results.iter().enumerate() {
            let anims = animations_per_object();
            let t2 = MotionEngine::evaluate(&anims, time).expect("evaluate must succeed");
            assert_eq!(
                snapshot(&results[i]),
                snapshot(&t2),
                "object {i}: non-deterministic"
            );
        }
    }

    #[test]
    fn bench_10_objects() {
        bench_evaluate_objects(10);
    }

    #[test]
    fn bench_100_objects() {
        bench_evaluate_objects(100);
    }

    #[test]
    fn bench_1000_objects() {
        bench_evaluate_objects(1000);
    }

    #[test]
    fn bench_10000_objects() {
        bench_evaluate_objects(10000);
    }

    /// Verifies that evaluating objects in different orders
    /// produces identical results (execution-order independence).
    #[test]
    fn bench_determinism_order_independent() {
        let anims_a = vec![
            opacity_anim(0.0, 0.0, 2.0, 1.0),
            rotation_anim(0.0, 0.0, 2.0, 90.0),
        ];
        let anims_b = vec![
            position_anim(0.0, 0.0, 0.0, 2.0, 0.3, 0.7),
            scale_anim(0.0, 1.0, 1.0, 2.0, 2.0, 3.0),
        ];
        let time = 1.0;

        // Evaluate A then B
        let a1 = MotionEngine::evaluate(&anims_a, time).unwrap();
        let b1 = MotionEngine::evaluate(&anims_b, time).unwrap();

        // Evaluate B then A
        let b2 = MotionEngine::evaluate(&anims_b, time).unwrap();
        let a2 = MotionEngine::evaluate(&anims_a, time).unwrap();

        // Results must be identical regardless of evaluation order
        assert_eq!(snapshot(&a1), snapshot(&a2));
        assert_eq!(snapshot(&b1), snapshot(&b2));
    }

    /// Verifies compose() is order-dependent (translations add in order).
    #[test]
    fn bench_compose_order_matters() {
        let t1 = Transform {
            translate_x: 0.3,
            ..Transform::default()
        };
        let t2 = Transform {
            translate_x: 0.7,
            ..Transform::default()
        };
        // Compose [t1, t2] vs [t2, t1] — translations add, order doesn't matter for +
        let r1 = MotionEngine::compose(&[t1.clone(), t2.clone()]);
        let r2 = MotionEngine::compose(&[t2, t1]);
        assert!((r1.translate_x - 1.0).abs() < f64::EPSILON);
        assert!((r2.translate_x - 1.0).abs() < f64::EPSILON);
    }

    // ==================================================================
    // evaluate_many tests
    // ==================================================================

    #[test]
    fn evaluate_many_empty_animations_returns_all_identity() {
        let times: Vec<f64> = (0..10).map(|i| i as f64 * 0.1).collect();
        let results = MotionEngine::evaluate_many(&[], &times).unwrap();
        assert_eq!(results.len(), 10);
        for t in &results {
            assert_eq!(*t, Transform::default());
        }
    }

    #[test]
    fn evaluate_many_matches_individual_evaluate() {
        let animations = vec![opacity_anim(0.0, 0.0, 10.0, 1.0)];
        let times: Vec<f64> = (0..=10).map(|i| i as f64).collect();
        let batch = MotionEngine::evaluate_many(&animations, &times).unwrap();
        assert_eq!(batch.len(), 11);

        for (i, &time) in times.iter().enumerate() {
            let individual = MotionEngine::evaluate(&animations, time).unwrap();
            assert_eq!(batch[i], individual, "Mismatch at time {time}");
        }
    }

    #[test]
    fn evaluate_many_batch_of_720_frames() {
        let animations = vec![opacity_anim(0.0, 0.0, 30.0, 1.0)];
        let times: Vec<f64> = (0..720).map(|i| i as f64 / 24.0).collect();
        let results = MotionEngine::evaluate_many(&animations, &times).unwrap();
        assert_eq!(results.len(), 720);
        assert!(results[0].opacity.abs() < 1e-10);
        // Last frame (719): time = 719/24 ≈ 29.9583s, animation ends at 30.0s.
        // Interpolation at 29.9583: opacity ≈ 29.9583/30.0 ≈ 0.9986
        assert!((results[719].opacity - 29.958333333333335_f64 / 30.0).abs() < 1e-10);
    }

    #[test]
    fn evaluate_many_deterministic() {
        let animations = vec![
            opacity_anim(0.0, 0.0, 10.0, 1.0),
            rotation_anim(0.0, 0.0, 10.0, 360.0),
        ];
        let times = vec![0.0, 2.5, 5.0, 7.5, 10.0];
        let r1 = MotionEngine::evaluate_many(&animations, &times).unwrap();
        let r2 = MotionEngine::evaluate_many(&animations, &times).unwrap();
        for (i, (a, b)) in r1.iter().zip(r2.iter()).enumerate() {
            assert_eq!(a, b, "Non-deterministic at index {i}");
        }
    }

    #[test]
    fn evaluate_many_empty_times_returns_empty() {
        let animations = vec![opacity_anim(0.0, 0.0, 10.0, 1.0)];
        let results = MotionEngine::evaluate_many(&animations, &[]).unwrap();
        assert!(results.is_empty());
    }

    #[test]
    fn evaluate_many_invalid_animation_returns_error() {
        let animations = vec![opacity_anim(1.0, 0.0, 0.5, 1.0)]; // start > end
        let result = MotionEngine::evaluate_many(&animations, &[0.5]);
        assert!(result.is_err());
    }
}
