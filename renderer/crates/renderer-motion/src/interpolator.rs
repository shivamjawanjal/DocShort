//! Deterministic interpolation engine for motion keyframes.
//!
//! The [`Interpolator`] resolves animated property values at any
//! point in time by finding the surrounding keyframes and computing
//! the interpolated value using the configured easing function.
//!
//! # Interpolation Rules
//!
//! 1. **Determinism** — identical input always produces identical output.
//! 2. **Clamping** — times before the first keyframe use the first
//!    keyframe's value; times after the last keyframe use the last
//!    keyframe's value.
//! 3. **Type safety** — only keyframes of the same property type can
//!    be interpolated together.
//! 4. **Static** — animations with 0–1 keyframes return the single
//!    value (or identity) without interpolation.
//!
//! # Examples
//!
//! ```
//! use renderer_motion::interpolator::Interpolator;
//! use renderer_motion::animation::{Animation, AnimationType};
//! use renderer_motion::keyframe::{Keyframe, KeyframeProperty};
//!
//! let anim = Animation::new(
//!     AnimationType::Linear,
//!     vec![
//!         Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
//!         Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
//!     ],
//! );
//!
//! let value = Interpolator::interpolate_property(&anim, 0.5).unwrap();
//! ```

use crate::animation::Animation;
use crate::easing::apply_easing;
use crate::error::MotionError;
use crate::keyframe::KeyframeProperty;
use crate::transform::{CropRect, Transform};

/// The interpolation engine.
///
/// All methods are stateless and deterministic. No configuration
/// is stored — interpolation behavior is determined entirely by
/// the animation and the evaluation time.
#[derive(Debug)]
pub struct Interpolator;

impl Interpolator {
    /// Interpolates a property value at the given time.
    ///
    /// Returns the interpolated [`KeyframeProperty`] or an error if
    /// the animation is invalid.
    ///
    /// # Arguments
    ///
    /// * `animation` — The animation to evaluate.
    /// * `time` — Evaluation time in seconds.
    pub fn interpolate_property(
        animation: &Animation,
        time: f64,
    ) -> Result<KeyframeProperty, MotionError> {
        let kfs = animation.keyframes();

        if kfs.is_empty() {
            return Err(MotionError::InvalidKeyframe {
                message: "animation has no keyframes".into(),
            });
        }

        // Static: use first keyframe
        if animation.is_static() {
            return Ok(kfs[0].property.clone());
        }

        // Clamp to range
        if time <= kfs[0].time {
            return Ok(kfs[0].property.clone());
        }
        if time >= kfs[kfs.len() - 1].time {
            return Ok(kfs[kfs.len() - 1].property.clone());
        }

        // Find the two surrounding keyframes
        let (kf_before, kf_after) =
            Self::find_bracketing_keyframes(kfs, time).ok_or_else(|| MotionError::Internal {
                message: "failed to find bracketing keyframes".into(),
            })?;

        // Compute normalized t
        let t = if (kf_after.time - kf_before.time).abs() < f64::EPSILON {
            0.0
        } else {
            (time - kf_before.time) / (kf_after.time - kf_before.time)
        };

        // Apply easing via canonical path
        let easing_fn = animation.animation_type().to_easing_function();
        let bezier_pts = animation.bezier_points();
        let eased_t = apply_easing(t, easing_fn, bezier_pts);

        Self::interpolate_values(&kf_before.property, &kf_after.property, eased_t)
    }

    /// Interpolates all animation properties and produces a single
    /// merged [`Transform`].
    ///
    /// Takes a slice of animations (each targeting a different property)
    /// and evaluates them all at the given time, merging the results
    /// into a single [`Transform`].
    ///
    /// # Arguments
    ///
    /// * `animations` — Slice of animations for different properties.
    /// * `time` — Evaluation time in seconds.
    pub fn interpolate_transform(
        animations: &[Animation],
        time: f64,
    ) -> Result<Transform, MotionError> {
        let mut transform = Transform::default();

        for animation in animations {
            let prop = Self::interpolate_property(animation, time)?;
            Self::apply_property_to_transform(&mut transform, &prop);
        }

        Ok(transform)
    }

    /// Finds the two keyframes that bracket the given time.
    ///
    /// Returns `(keyframe_before, keyframe_after)`.
    fn find_bracketing_keyframes(
        kfs: &[crate::keyframe::Keyframe],
        time: f64,
    ) -> Option<(&crate::keyframe::Keyframe, &crate::keyframe::Keyframe)> {
        if kfs.len() < 2 {
            return None;
        }

        for i in 0..kfs.len() - 1 {
            if time >= kfs[i].time && time <= kfs[i + 1].time {
                return Some((&kfs[i], &kfs[i + 1]));
            }
        }

        None
    }

    /// Interpolates between two property values.
    ///
    /// `t` is the eased interpolation parameter in `[0.0, 1.0]`.
    fn interpolate_values(
        a: &KeyframeProperty,
        b: &KeyframeProperty,
        t: f64,
    ) -> Result<KeyframeProperty, MotionError> {
        match (a, b) {
            (
                KeyframeProperty::Position { x: ax, y: ay },
                KeyframeProperty::Position { x: bx, y: by },
            ) => Ok(KeyframeProperty::Position {
                x: lerp(*ax, *bx, t),
                y: lerp(*ay, *by, t),
            }),
            (
                KeyframeProperty::Scale {
                    scale_x: asx,
                    scale_y: asy,
                },
                KeyframeProperty::Scale {
                    scale_x: bsx,
                    scale_y: bsy,
                },
            ) => Ok(KeyframeProperty::Scale {
                scale_x: lerp(*asx, *bsx, t),
                scale_y: lerp(*asy, *bsy, t),
            }),
            (KeyframeProperty::Rotation(a_rot), KeyframeProperty::Rotation(b_rot)) => {
                Ok(KeyframeProperty::Rotation(lerp(*a_rot, *b_rot, t)))
            }
            (KeyframeProperty::Opacity(a_op), KeyframeProperty::Opacity(b_op)) => {
                Ok(KeyframeProperty::Opacity(lerp(*a_op, *b_op, t)))
            }
            (
                KeyframeProperty::AnchorPoint { x: ax, y: ay },
                KeyframeProperty::AnchorPoint { x: bx, y: by },
            ) => Ok(KeyframeProperty::AnchorPoint {
                x: lerp(*ax, *bx, t),
                y: lerp(*ay, *by, t),
            }),
            (
                KeyframeProperty::Crop {
                    x: ax,
                    y: ay,
                    width: aw,
                    height: ah,
                },
                KeyframeProperty::Crop {
                    x: bx,
                    y: by,
                    width: bw,
                    height: bh,
                },
            ) => Ok(KeyframeProperty::Crop {
                x: lerp(*ax, *bx, t),
                y: lerp(*ay, *by, t),
                width: lerp(*aw, *bw, t),
                height: lerp(*ah, *bh, t),
            }),
            (KeyframeProperty::Visible(a_vis), KeyframeProperty::Visible(_b_vis)) => {
                // Visibility switches at midpoint
                Ok(KeyframeProperty::Visible(if t < 0.5 {
                    *a_vis
                } else {
                    *_b_vis
                }))
            }
            _ => Err(MotionError::TransformError {
                message: "mismatched property types for interpolation".into(),
            }),
        }
    }

    /// Applies a keyframe property value to a transform.
    pub(crate) fn apply_property_to_transform(transform: &mut Transform, prop: &KeyframeProperty) {
        match prop {
            KeyframeProperty::Position { x, y } => {
                transform.translate_x = *x;
                transform.translate_y = *y;
            }
            KeyframeProperty::Scale { scale_x, scale_y } => {
                transform.scale_x = *scale_x;
                transform.scale_y = *scale_y;
            }
            KeyframeProperty::Rotation(angle) => {
                transform.rotation = *angle;
            }
            KeyframeProperty::Opacity(opacity) => {
                transform.opacity = *opacity;
            }
            KeyframeProperty::AnchorPoint { x, y } => {
                transform.anchor_x = *x;
                transform.anchor_y = *y;
            }
            KeyframeProperty::Crop {
                x,
                y,
                width,
                height,
            } => {
                transform.crop = CropRect {
                    x: *x,
                    y: *y,
                    width: *width,
                    height: *height,
                };
            }
            KeyframeProperty::Visible(visible) => {
                transform.visible = *visible;
            }
        }
    }
}

/// Linear interpolation between two values.
///
/// `t` should be in `[0.0, 1.0]` but is not clamped by this function.
fn lerp(a: f64, b: f64, t: f64) -> f64 {
    a + (b - a) * t
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::animation::AnimationType;
    use crate::keyframe::{Keyframe, KeyframeProperty};

    // ------------------------------------------------------------------
    // Helper
    // ------------------------------------------------------------------

    fn opacity_anim(start_time: f64, start_val: f64, end_time: f64, end_val: f64) -> Animation {
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(start_time, KeyframeProperty::Opacity(start_val)),
                Keyframe::new(end_time, KeyframeProperty::Opacity(end_val)),
            ],
        )
    }

    // ------------------------------------------------------------------
    // Linear interpolation tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_opacity_at_start() {
        let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
        let prop = Interpolator::interpolate_property(&anim, 0.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn interpolate_opacity_at_end() {
        let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
        let prop = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 1.0).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn interpolate_opacity_at_half() {
        let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.5).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn interpolate_opacity_clamp_before() {
        let anim = opacity_anim(1.0, 0.0, 2.0, 1.0);
        let prop = Interpolator::interpolate_property(&anim, 0.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn interpolate_opacity_clamp_after() {
        let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
        let prop = Interpolator::interpolate_property(&anim, 2.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 1.0).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn interpolate_rotation_at_half() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Rotation(v) => assert!((v - 45.0).abs() < 1e-10),
            _ => panic!("expected Rotation"),
        }
    }

    #[test]
    fn interpolate_position_at_quarter() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.25).unwrap();
        match prop {
            KeyframeProperty::Position { x, y } => {
                assert!((x - 0.25).abs() < 1e-10);
                assert!((y - 0.25).abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn interpolate_scale_at_half() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(
                    0.0,
                    KeyframeProperty::Scale {
                        scale_x: 1.0,
                        scale_y: 1.0,
                    },
                ),
                Keyframe::new(
                    1.0,
                    KeyframeProperty::Scale {
                        scale_x: 2.0,
                        scale_y: 3.0,
                    },
                ),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Scale { scale_x, scale_y } => {
                assert!((scale_x - 1.5).abs() < 1e-10);
                assert!((scale_y - 2.0).abs() < 1e-10);
            }
            _ => panic!("expected Scale"),
        }
    }

    #[test]
    fn interpolate_anchor_point_at_half() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::AnchorPoint { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::AnchorPoint { x: 1.0, y: 1.0 }),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::AnchorPoint { x, y } => {
                assert!((x - 0.5).abs() < 1e-10);
                assert!((y - 0.5).abs() < 1e-10);
            }
            _ => panic!("expected AnchorPoint"),
        }
    }

    #[test]
    fn interpolate_crop_at_half() {
        let anim = Animation::new(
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
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Crop {
                x,
                y,
                width,
                height,
            } => {
                assert!((x - 0.125).abs() < 1e-10);
                assert!((y - 0.125).abs() < 1e-10);
                assert!((width - 0.75).abs() < 1e-10);
                assert!((height - 0.75).abs() < 1e-10);
            }
            _ => panic!("expected Crop"),
        }
    }

    #[test]
    fn interpolate_visible_switches_at_midpoint() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Visible(true)),
                Keyframe::new(1.0, KeyframeProperty::Visible(false)),
            ],
        );
        let prop_before = Interpolator::interpolate_property(&anim, 0.49).unwrap();
        let prop_after = Interpolator::interpolate_property(&anim, 0.51).unwrap();
        match prop_before {
            KeyframeProperty::Visible(v) => assert!(v),
            _ => panic!("expected Visible"),
        }
        match prop_after {
            KeyframeProperty::Visible(v) => assert!(!v),
            _ => panic!("expected Visible"),
        }
    }

    // ------------------------------------------------------------------
    // Error cases
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_empty_animation_returns_error() {
        let anim: Animation = Animation::new(AnimationType::Linear, vec![]);
        let result = Interpolator::interpolate_property(&anim, 0.0);
        assert!(result.is_err());
    }

    #[test]
    fn interpolate_mismatched_property_types() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
            ],
        );
        let result = Interpolator::interpolate_property(&anim, 0.5);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Static animation tests
    // ------------------------------------------------------------------

    #[test]
    fn static_animation_returns_first_keyframe() {
        let anim = Animation::new(
            AnimationType::Static,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.7))],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.7).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn single_keyframe_animation_returns_value() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Rotation(45.0))],
        );
        let prop = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match prop {
            KeyframeProperty::Rotation(v) => assert!((v - 45.0).abs() < f64::EPSILON),
            _ => panic!("expected Rotation"),
        }
    }

    // ------------------------------------------------------------------
    // Easing interpolation tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_in_interpolation() {
        let anim = Animation::new(
            AnimationType::EaseIn,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            // ease_in(0.5) = 0.5^3 = 0.125
            KeyframeProperty::Opacity(v) => assert!((v - 0.125).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn ease_out_interpolation() {
        let anim = Animation::new(
            AnimationType::EaseOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            // ease_out(0.5) = 1 - (1-0.5)^3 = 0.875
            KeyframeProperty::Opacity(v) => assert!((v - 0.875).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn ease_in_out_interpolation() {
        let anim = Animation::new(
            AnimationType::EaseInOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            // ease_in_out(0.5) = 4 * 0.5^3 = 0.5
            KeyframeProperty::Opacity(v) => assert!((v - 0.5).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    // ------------------------------------------------------------------
    // Transform interpolation tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_transform_multiple_properties() {
        let animations = vec![
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                    Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
                ],
            ),
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
        ];
        let transform = Interpolator::interpolate_transform(&animations, 0.5).unwrap();
        assert!((transform.translate_x - 0.5).abs() < 1e-10);
        assert!((transform.translate_y - 0.5).abs() < 1e-10);
        assert!((transform.opacity - 0.5).abs() < 1e-10);
    }

    #[test]
    fn interpolate_transform_empty() {
        let transform = Interpolator::interpolate_transform(&[], 0.5).unwrap();
        assert_eq!(transform, Transform::default());
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolation_deterministic() {
        let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
        for t in [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0] {
            let r1 = Interpolator::interpolate_property(&anim, t).unwrap();
            let r2 = Interpolator::interpolate_property(&anim, t).unwrap();
            assert_eq!(r1, r2);
        }
    }

    #[test]
    fn interpolation_same_input_same_output_10x() {
        let anim = Animation::new(
            AnimationType::EaseInOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(2.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let reference = Interpolator::interpolate_property(&anim, 0.7).unwrap();
        for _ in 0..10 {
            let result = Interpolator::interpolate_property(&anim, 0.7).unwrap();
            assert_eq!(reference, result);
        }
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_zero_duration() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(1.0, KeyframeProperty::Opacity(0.5)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(0.5)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.5).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_interpolator_module() {
        let source = include_str!("interpolator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "interpolator.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("interpolator.rs");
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
                "interpolator.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("interpolator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "interpolator.rs must not contain println! in production code"
        );
    }

    // ==================================================================
    // Comprehensive interpolation mode verification
    // ==================================================================

    /// Verifies endpoint correctness: t=0.0 and t=1.0 must always
    /// return exact keyframe values for non-static interpolation modes.
    #[test]
    fn interpolation_endpoints_all_modes() {
        let modes = [
            AnimationType::Linear,
            AnimationType::EaseIn,
            AnimationType::EaseOut,
            AnimationType::EaseInOut,
        ];

        for mode in &modes {
            let anim = Animation::new(
                *mode,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            );
            let at_start = Interpolator::interpolate_property(&anim, 0.0).unwrap();
            let at_end = Interpolator::interpolate_property(&anim, 1.0).unwrap();
            match at_start {
                KeyframeProperty::Opacity(v) => assert!(
                    v.abs() < f64::EPSILON,
                    "mode={mode} at t=0: expected 0.0, got {v}"
                ),
                _ => panic!("expected Opacity"),
            }
            match at_end {
                KeyframeProperty::Opacity(v) => assert!(
                    (v - 1.0).abs() < f64::EPSILON,
                    "mode={mode} at t=1: expected 1.0, got {v}"
                ),
                _ => panic!("expected Opacity"),
            }
        }
    }

    /// Static animation returns first keyframe value at all times.
    #[test]
    fn interpolation_static_returns_first_keyframe() {
        let anim = Animation::new(
            AnimationType::Static,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.3)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let at_end = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match at_end {
            KeyframeProperty::Opacity(v) => assert!(
                (v - 0.3).abs() < f64::EPSILON,
                "static at t=1 should return first keyframe value 0.3, got {v}"
            ),
            _ => panic!("expected Opacity"),
        }
    }

    /// Verifies that linear interpolation produces continuous output
    /// at every 0.01 step.
    #[test]
    fn interpolation_linear_continuous() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let mut prev = 0.0_f64;
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            let val = match prop {
                KeyframeProperty::Opacity(v) => v,
                _ => panic!("expected Opacity"),
            };
            // Max step size in linear is 0.01
            assert!(
                (val - prev - 0.01).abs() < 1e-10,
                "linear discontinuity at t={t}: prev={prev}, val={val}"
            );
            prev = val;
        }
    }

    /// Verifies ease-in produces strictly increasing values
    /// (strictly monotonic: each value > previous).
    #[test]
    fn interpolation_ease_in_strictly_increasing() {
        let anim = Animation::new(
            AnimationType::EaseIn,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let mut prev = -1.0_f64;
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            let val = match prop {
                KeyframeProperty::Opacity(v) => v,
                _ => panic!("expected Opacity"),
            };
            assert!(
                val > prev,
                "ease-in not strictly increasing at t={t}: prev={prev}, val={val}"
            );
            prev = val;
        }
    }

    /// Verifies ease-out produces strictly increasing values.
    #[test]
    fn interpolation_ease_out_strictly_increasing() {
        let anim = Animation::new(
            AnimationType::EaseOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let mut prev = -1.0_f64;
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            let val = match prop {
                KeyframeProperty::Opacity(v) => v,
                _ => panic!("expected Opacity"),
            };
            assert!(
                val > prev,
                "ease-out not strictly increasing at t={t}: prev={prev}, val={val}"
            );
            prev = val;
        }
    }

    /// Verifies ease-in-out produces strictly increasing values.
    #[test]
    fn interpolation_ease_in_out_strictly_increasing() {
        let anim = Animation::new(
            AnimationType::EaseInOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let mut prev = -1.0_f64;
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            let val = match prop {
                KeyframeProperty::Opacity(v) => v,
                _ => panic!("expected Opacity"),
            };
            assert!(
                val > prev,
                "ease-in-out not strictly increasing at t={t}: prev={prev}, val={val}"
            );
            prev = val;
        }
    }

    /// Verifies hold (static) mode returns constant value at all times.
    #[test]
    fn interpolation_hold_constant_value() {
        let anim = Animation::new(
            AnimationType::Static,
            vec![Keyframe::new(0.5, KeyframeProperty::Opacity(0.42))],
        );
        for t in [0.0, 0.25, 0.5, 0.75, 1.0, 5.0] {
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            match prop {
                KeyframeProperty::Opacity(v) => assert!(
                    (v - 0.42).abs() < f64::EPSILON,
                    "hold at t={t}: expected 0.42, got {v}"
                ),
                _ => panic!("expected Opacity"),
            }
        }
    }

    /// Verifies interpolation produces values within [0.0, 1.0]
    /// when keyframe values are within [0.0, 1.0] for linear.
    #[test]
    fn interpolation_bounded_output_linear() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.2)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(0.8)),
            ],
        );
        for i in 0..=100 {
            let t = i as f64 / 100.0;
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            match prop {
                KeyframeProperty::Opacity(v) => {
                    assert!(v >= 0.2 - 1e-10, "below lower bound at t={t}: {v}");
                    assert!(v <= 0.8 + 1e-10, "above upper bound at t={t}: {v}");
                }
                _ => panic!("expected Opacity"),
            }
        }
    }

    // ==================================================================
    // Animation edge case tests
    // ==================================================================

    /// Zero-duration animation (same start and end time) returns the
    /// keyframe value at that exact time.
    #[test]
    fn animation_zero_duration_at_exact_time() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(1.0, KeyframeProperty::Opacity(0.7)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(0.7)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.7).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    /// Single keyframe animation returns that value regardless of time.
    #[test]
    fn animation_single_keyframe_any_time() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(5.0, KeyframeProperty::Rotation(42.0))],
        );
        for t in [0.0, 2.5, 5.0, 10.0, 100.0] {
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            match prop {
                KeyframeProperty::Rotation(v) => assert!(
                    (v - 42.0).abs() < f64::EPSILON,
                    "single keyframe at t={t}: expected 42.0, got {v}"
                ),
                _ => panic!("expected Rotation"),
            }
        }
    }

    /// Multi-segment animation (3+ keyframes) interpolates correctly
    /// within each segment.
    #[test]
    fn animation_multi_segment() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.5)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        // In first segment: 0.0 → 0.5
        let prop1 = Interpolator::interpolate_property(&anim, 0.25).unwrap();
        match prop1 {
            KeyframeProperty::Opacity(v) => assert!((v - 0.25).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
        // In second segment: 0.5 → 1.0
        let prop2 = Interpolator::interpolate_property(&anim, 0.75).unwrap();
        match prop2 {
            KeyframeProperty::Opacity(v) => assert!((v - 0.75).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    /// Time exactly at a keyframe boundary returns that keyframe's value.
    #[test]
    fn animation_at_keyframe_boundary() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.0).unwrap();
        match prop {
            KeyframeProperty::Position { x, y } => {
                assert!((x).abs() < f64::EPSILON);
                assert!((y).abs() < f64::EPSILON);
            }
            _ => panic!("expected Position"),
        }
    }

    /// Non-zero start time: clamping before start returns first keyframe.
    #[test]
    fn animation_clamp_before_nonzero_start() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(2.0, KeyframeProperty::Opacity(0.3)),
                Keyframe::new(4.0, KeyframeProperty::Opacity(0.9)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.3).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    /// Non-zero start time: clamping after end returns last keyframe.
    #[test]
    fn animation_clamp_after_nonzero_end() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(2.0, KeyframeProperty::Opacity(0.3)),
                Keyframe::new(4.0, KeyframeProperty::Opacity(0.9)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 100.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.9).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    /// Two-segment animation with non-linear easing at the boundary.
    #[test]
    fn animation_eased_multi_segment_boundary() {
        let anim = Animation::new(
            AnimationType::EaseIn,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.5)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        // At exact boundary t=0.5, should get 0.5
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!((v - 0.5).abs() < 1e-10),
            _ => panic!("expected Opacity"),
        }
    }

    // ==================================================================
    // Hold interpolation tests
    // ==================================================================

    #[test]
    fn hold_interpolation_constant_at_quarter() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.25).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!(
                v.abs() < f64::EPSILON,
                "hold at t=0.25 should be 0.0, got {v}"
            ),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn hold_interpolation_constant_at_99_percent() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.99).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!(
                v.abs() < f64::EPSILON,
                "hold at t=0.99 should be 0.0, got {v}"
            ),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn hold_interpolation_at_end_returns_end() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => assert!(
                (v - 1.0).abs() < f64::EPSILON,
                "hold at t=1.0 should be 1.0, got {v}"
            ),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn hold_interpolation_position() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Position { x, y } => {
                assert!(x.abs() < f64::EPSILON, "hold position x should be 0.0");
                assert!(y.abs() < f64::EPSILON, "hold position y should be 0.0");
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn hold_interpolation_scale() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(
                    0.0,
                    KeyframeProperty::Scale {
                        scale_x: 1.0,
                        scale_y: 1.0,
                    },
                ),
                Keyframe::new(
                    1.0,
                    KeyframeProperty::Scale {
                        scale_x: 2.0,
                        scale_y: 3.0,
                    },
                ),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.75).unwrap();
        match prop {
            KeyframeProperty::Scale { scale_x, scale_y } => {
                assert!((scale_x - 1.0).abs() < f64::EPSILON);
                assert!((scale_y - 1.0).abs() < f64::EPSILON);
            }
            _ => panic!("expected Scale"),
        }
    }

    #[test]
    fn hold_interpolation_rotation() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
            ],
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Rotation(v) => assert!(
                v.abs() < f64::EPSILON,
                "hold rotation should be 0.0, got {v}"
            ),
            _ => panic!("expected Rotation"),
        }
    }

    #[test]
    fn hold_interpolation_multi_segment() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.5)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        // In first segment: should hold at 0.0
        let prop1 = Interpolator::interpolate_property(&anim, 0.25).unwrap();
        match prop1 {
            KeyframeProperty::Opacity(v) => assert!(v.abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
        // At boundary t=0.5: clamp returns 0.5 (boundary)
        let prop2 = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop2 {
            KeyframeProperty::Opacity(v) => assert!((v - 0.5).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
        // In second segment: should hold at 0.5
        let prop3 = Interpolator::interpolate_property(&anim, 0.75).unwrap();
        match prop3 {
            KeyframeProperty::Opacity(v) => assert!((v - 0.5).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    // ==================================================================
    // Bezier interpolation tests with control points
    // ==================================================================

    #[test]
    fn bezier_interpolation_with_css_ease() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.25, 0.1),
            (0.25, 1.0),
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Opacity(v) => {
                // CSS ease: at t=0.5, the value should differ from 0.5
                assert!(v > 0.0 && v < 1.0, "bezier opacity out of range: {v}");
                assert!(
                    (v - 0.5).abs() > 0.01,
                    "CSS ease should differ from linear at t=0.5"
                );
            }
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn bezier_interpolation_endpoints() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.42, 0.0),
            (0.58, 1.0),
        );
        let at_start = Interpolator::interpolate_property(&anim, 0.0).unwrap();
        let at_end = Interpolator::interpolate_property(&anim, 1.0).unwrap();
        match at_start {
            KeyframeProperty::Opacity(v) => assert!(v.abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
        match at_end {
            KeyframeProperty::Opacity(v) => assert!((v - 1.0).abs() < f64::EPSILON),
            _ => panic!("expected Opacity"),
        }
    }

    #[test]
    fn bezier_interpolation_position() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
            ],
            (0.0, 0.0),
            (1.0, 1.0), // linear bezier
        );
        let prop = Interpolator::interpolate_property(&anim, 0.5).unwrap();
        match prop {
            KeyframeProperty::Position { x, y } => {
                assert!(
                    (x - 0.5).abs() < 1e-6,
                    "linear bezier position x should be 0.5"
                );
                assert!(
                    (y - 0.5).abs() < 1e-6,
                    "linear bezier position y should be 0.5"
                );
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn bezier_interpolation_through_transform() {
        let animations = vec![Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.42, 0.0),
            (0.58, 1.0),
        )];
        let transform = Interpolator::interpolate_transform(&animations, 0.5).unwrap();
        assert!(transform.opacity > 0.0 && transform.opacity < 1.0);
    }

    #[test]
    fn bezier_interpolation_monotonic() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.25, 0.1),
            (0.25, 1.0),
        );
        let mut prev = -1.0_f64;
        for i in 1..=50 {
            let t = i as f64 / 50.0;
            let prop = Interpolator::interpolate_property(&anim, t).unwrap();
            let val = match prop {
                KeyframeProperty::Opacity(v) => v,
                _ => panic!("expected Opacity"),
            };
            assert!(
                val >= prev,
                "bezier interpolation not monotonic at t={t}: prev={prev}, val={val}"
            );
            prev = val;
        }
    }

    // ==================================================================
    // Easing override integration tests
    // ==================================================================

    #[test]
    fn easing_types_through_full_transform() {
        let easing_types = [
            AnimationType::Linear,
            AnimationType::EaseIn,
            AnimationType::EaseOut,
            AnimationType::EaseInOut,
        ];

        for atype in &easing_types {
            let animations = vec![Animation::new(
                *atype,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            )];
            let transform = Interpolator::interpolate_transform(&animations, 0.5).unwrap();
            assert!(
                transform.opacity >= 0.0 && transform.opacity <= 1.0,
                "type={atype} opacity out of range: {}",
                transform.opacity
            );
        }
    }

    #[test]
    fn hold_through_full_transform() {
        let animations = vec![
            Animation::new(
                AnimationType::Hold,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                    Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
                ],
            ),
            Animation::new(
                AnimationType::Hold,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
        ];
        let transform = Interpolator::interpolate_transform(&animations, 0.5).unwrap();
        assert!(transform.translate_x.abs() < f64::EPSILON);
        assert!(transform.translate_y.abs() < f64::EPSILON);
        assert!(transform.opacity.abs() < f64::EPSILON);
    }

    #[test]
    fn bezier_with_different_control_points() {
        let configs = [
            ((0.25, 0.1, 0.25, 1.0), "CSS ease"),
            ((0.42, 0.0, 1.0, 1.0), "CSS ease-in"),
            ((0.0, 0.0, 0.58, 1.0), "CSS ease-out"),
            ((0.42, 0.0, 0.58, 1.0), "CSS ease-in-out"),
        ];

        for ((x1, y1, x2, y2), name) in &configs {
            let anim = Animation::new_bezier(
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
                (*x1, *y1),
                (*x2, *y2),
            );
            let at_zero = Interpolator::interpolate_property(&anim, 0.0).unwrap();
            let at_one = Interpolator::interpolate_property(&anim, 1.0).unwrap();
            match at_zero {
                KeyframeProperty::Opacity(v) => {
                    assert!(v.abs() < 1e-6, "{name}: expected 0.0 at t=0, got {v}")
                }
                _ => panic!("expected Opacity"),
            }
            match at_one {
                KeyframeProperty::Opacity(v) => assert!(
                    (v - 1.0).abs() < 1e-6,
                    "{name}: expected 1.0 at t=1, got {v}"
                ),
                _ => panic!("expected Opacity"),
            }
        }
    }

    #[test]
    fn hold_deterministic() {
        let anim = Animation::new(
            AnimationType::Hold,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.3)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(0.9)),
            ],
        );
        for t in [0.0, 0.25, 0.5, 0.75, 0.99] {
            let r1 = Interpolator::interpolate_property(&anim, t).unwrap();
            let r2 = Interpolator::interpolate_property(&anim, t).unwrap();
            assert_eq!(r1, r2, "Hold not deterministic at t={t}");
        }
    }

    #[test]
    fn bezier_deterministic_interpolation() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.25, 0.1),
            (0.25, 1.0),
        );
        for t in [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0] {
            let r1 = Interpolator::interpolate_property(&anim, t).unwrap();
            let r2 = Interpolator::interpolate_property(&anim, t).unwrap();
            assert_eq!(r1, r2, "Bezier not deterministic at t={t}");
        }
    }
}
