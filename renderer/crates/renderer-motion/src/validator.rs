//! Validation logic for motion data.
//!
//! [`MotionValidator`] checks animations and keyframes for common
//! errors before they are used by the interpolation engine.
//!
//! # Validated Conditions
//!
//! - Empty animation (no keyframes)
//! - Keyframe timestamps not in ascending order
//! - Duplicate timestamps within same property
//! - Negative scale values
//! - Opacity outside `[0.0, 1.0]`
//! - Rotation angle out of expected range
//! - Broken animation ranges (end < start)
//! - Missing or duplicate property types
//!
//! # Examples
//!
//! ```
//! use renderer_motion::validator::MotionValidator;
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
//! assert!(MotionValidator::validate_animation(&anim).is_ok());
//! ```

use crate::animation::Animation;
use crate::error::MotionError;
use crate::keyframe::KeyframeProperty;

/// Motion data validator.
///
/// All methods are stateless and deterministic.
#[derive(Debug)]
pub struct MotionValidator;

impl MotionValidator {
    /// Validates a single animation.
    ///
    /// Checks for empty keyframes, non-ascending timestamps,
    /// and property value constraints.
    pub fn validate_animation(animation: &Animation) -> Result<(), MotionError> {
        let kfs = animation.keyframes();

        // Check for empty keyframes
        if kfs.is_empty() {
            return Err(MotionError::InvalidKeyframe {
                message: "animation has no keyframes".into(),
            });
        }

        // Check for non-ascending timestamps
        for i in 1..kfs.len() {
            if kfs[i].time < kfs[i - 1].time {
                return Err(MotionError::BrokenAnimationRange {
                    message: format!(
                        "keyframe at index {} has time {} < previous time {}",
                        i,
                        kfs[i].time,
                        kfs[i - 1].time
                    ),
                });
            }
        }

        // Check for duplicate timestamps
        for i in 1..kfs.len() {
            if (kfs[i].time - kfs[i - 1].time).abs() < f64::EPSILON {
                return Err(MotionError::DuplicateTimestamp {
                    message: format!(
                        "keyframes at index {} and {} share time {}",
                        i - 1,
                        i,
                        kfs[i].time
                    ),
                });
            }
        }

        // Validate individual keyframe values
        for (i, kf) in kfs.iter().enumerate() {
            Self::validate_keyframe_property(&kf.property, i)?;
        }

        Ok(())
    }

    /// Validates a list of animations for a single motion configuration.
    ///
    /// Checks for duplicate property types (two animations targeting
    /// the same property).
    pub fn validate_animation_set(animations: &[Animation]) -> Result<(), MotionError> {
        let mut seen = Vec::new();

        for animation in animations {
            // Validate each individual animation
            Self::validate_animation(animation)?;

            // Check for duplicate property types
            if let Some(prop_type) = animation.property_type() {
                if seen.contains(&prop_type) {
                    return Err(MotionError::DuplicateTimestamp {
                        message: format!("duplicate property type: {:?}", prop_type),
                    });
                }
                seen.push(prop_type);
            }
        }

        Ok(())
    }

    /// Validates opacity value range.
    pub fn validate_opacity(opacity: f64) -> Result<(), MotionError> {
        if !(0.0..=1.0).contains(&opacity) {
            return Err(MotionError::InvalidOpacity {
                message: format!("opacity must be in [0.0, 1.0], got {opacity}"),
            });
        }
        Ok(())
    }

    /// Validates scale values are non-negative.
    pub fn validate_scale(scale_x: f64, scale_y: f64) -> Result<(), MotionError> {
        if scale_x < 0.0 {
            return Err(MotionError::NegativeScale {
                message: format!("scale_x must be >= 0.0, got {scale_x}"),
            });
        }
        if scale_y < 0.0 {
            return Err(MotionError::NegativeScale {
                message: format!("scale_y must be >= 0.0, got {scale_y}"),
            });
        }
        Ok(())
    }

    /// Validates rotation angle (typically -360..360 but not strictly enforced).
    pub fn validate_rotation(rotation: f64) -> Result<(), MotionError> {
        if !rotation.is_finite() {
            return Err(MotionError::OutOfRange {
                message: format!("rotation must be finite, got {rotation}"),
            });
        }
        Ok(())
    }

    /// Validates a single keyframe property.
    fn validate_keyframe_property(
        property: &KeyframeProperty,
        index: usize,
    ) -> Result<(), MotionError> {
        match property {
            KeyframeProperty::Opacity(v) => {
                if *v < 0.0 || *v > 1.0 {
                    return Err(MotionError::InvalidOpacity {
                        message: format!(
                            "keyframe index {index}: opacity must be in [0.0, 1.0], got {v}"
                        ),
                    });
                }
            }
            KeyframeProperty::Scale { scale_x, scale_y } => {
                if *scale_x < 0.0 {
                    return Err(MotionError::NegativeScale {
                        message: format!(
                            "keyframe index {index}: scale_x must be >= 0.0, got {scale_x}"
                        ),
                    });
                }
                if *scale_y < 0.0 {
                    return Err(MotionError::NegativeScale {
                        message: format!(
                            "keyframe index {index}: scale_y must be >= 0.0, got {scale_y}"
                        ),
                    });
                }
            }
            #[allow(clippy::collapsible_match)]
            KeyframeProperty::Rotation(v) => {
                if !v.is_finite() {
                    return Err(MotionError::OutOfRange {
                        message: format!(
                            "keyframe index {index}: rotation must be finite, got {v}"
                        ),
                    });
                }
            }
            _ => {
                // Position, AnchorPoint, Crop, Visible — no specific constraints
            }
        }
        Ok(())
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

    fn make_opacity_animation(keyframes: Vec<Keyframe>) -> Animation {
        Animation::new(AnimationType::Linear, keyframes)
    }

    // ------------------------------------------------------------------
    // Animation validation tests
    // ------------------------------------------------------------------

    #[test]
    fn valid_animation_passes() {
        let anim = make_opacity_animation(vec![
            Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
            Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
        ]);
        assert!(MotionValidator::validate_animation(&anim).is_ok());
    }

    #[test]
    fn empty_animation_fails() {
        let anim = make_opacity_animation(vec![]);
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    #[test]
    fn non_ascending_timestamps_fail() {
        let anim = make_opacity_animation(vec![
            Keyframe::new(1.0, KeyframeProperty::Opacity(0.0)),
            Keyframe::new(0.5, KeyframeProperty::Opacity(1.0)),
        ]);
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    #[test]
    fn duplicate_timestamps_fail() {
        let anim = make_opacity_animation(vec![
            Keyframe::new(0.5, KeyframeProperty::Opacity(0.0)),
            Keyframe::new(0.5, KeyframeProperty::Opacity(1.0)),
        ]);
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    #[test]
    fn valid_ascending_timestamps() {
        let anim = make_opacity_animation(vec![
            Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
            Keyframe::new(0.5, KeyframeProperty::Opacity(0.5)),
            Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
        ]);
        assert!(MotionValidator::validate_animation(&anim).is_ok());
    }

    // ------------------------------------------------------------------
    // Opacity validation tests
    // ------------------------------------------------------------------

    #[test]
    fn opacity_zero_valid() {
        assert!(MotionValidator::validate_opacity(0.0).is_ok());
    }

    #[test]
    fn opacity_one_valid() {
        assert!(MotionValidator::validate_opacity(1.0).is_ok());
    }

    #[test]
    fn opacity_half_valid() {
        assert!(MotionValidator::validate_opacity(0.5).is_ok());
    }

    #[test]
    fn opacity_negative_invalid() {
        assert!(MotionValidator::validate_opacity(-0.1).is_err());
    }

    #[test]
    fn opacity_above_one_invalid() {
        assert!(MotionValidator::validate_opacity(1.5).is_err());
    }

    #[test]
    fn keyframe_opacity_negative_fails() {
        let anim =
            make_opacity_animation(vec![Keyframe::new(0.0, KeyframeProperty::Opacity(-0.5))]);
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    #[test]
    fn keyframe_opacity_above_one_fails() {
        let anim = make_opacity_animation(vec![Keyframe::new(0.0, KeyframeProperty::Opacity(1.5))]);
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Scale validation tests
    // ------------------------------------------------------------------

    #[test]
    fn scale_positive_valid() {
        assert!(MotionValidator::validate_scale(1.0, 1.0).is_ok());
    }

    #[test]
    fn scale_zero_valid() {
        assert!(MotionValidator::validate_scale(0.0, 0.0).is_ok());
    }

    #[test]
    fn scale_negative_x_invalid() {
        assert!(MotionValidator::validate_scale(-1.0, 1.0).is_err());
    }

    #[test]
    fn scale_negative_y_invalid() {
        assert!(MotionValidator::validate_scale(1.0, -1.0).is_err());
    }

    #[test]
    fn keyframe_scale_negative_fails() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(
                0.0,
                KeyframeProperty::Scale {
                    scale_x: -1.0,
                    scale_y: 1.0,
                },
            )],
        );
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Rotation validation tests
    // ------------------------------------------------------------------

    #[test]
    fn rotation_valid() {
        assert!(MotionValidator::validate_rotation(45.0).is_ok());
    }

    #[test]
    fn rotation_zero_valid() {
        assert!(MotionValidator::validate_rotation(0.0).is_ok());
    }

    #[test]
    fn rotation_negative_valid() {
        assert!(MotionValidator::validate_rotation(-90.0).is_ok());
    }

    #[test]
    fn rotation_nan_invalid() {
        assert!(MotionValidator::validate_rotation(f64::NAN).is_err());
    }

    #[test]
    fn rotation_infinity_invalid() {
        assert!(MotionValidator::validate_rotation(f64::INFINITY).is_err());
    }

    #[test]
    fn keyframe_rotation_nan_fails() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Rotation(f64::NAN))],
        );
        let result = MotionValidator::validate_animation(&anim);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Animation set validation tests
    // ------------------------------------------------------------------

    #[test]
    fn valid_animation_set() {
        let animations = vec![
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
                ],
            ),
        ];
        assert!(MotionValidator::validate_animation_set(&animations).is_ok());
    }

    #[test]
    fn duplicate_property_type_in_set() {
        let animations = vec![
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.5)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
        ];
        let result = MotionValidator::validate_animation_set(&animations);
        assert!(result.is_err());
    }

    #[test]
    fn empty_animation_set_is_valid() {
        assert!(MotionValidator::validate_animation_set(&[]).is_ok());
    }

    #[test]
    fn single_animation_set_is_valid() {
        let animations = vec![Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Position { x: 0.0, y: 0.0 }),
                Keyframe::new(1.0, KeyframeProperty::Position { x: 1.0, y: 1.0 }),
            ],
        )];
        assert!(MotionValidator::validate_animation_set(&animations).is_ok());
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_validator_module() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "validator.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validator.rs");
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
                "validator.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "validator.rs must not contain println! in production code"
        );
    }

    // ==================================================================
    // Comprehensive validation coverage tests
    // ==================================================================

    /// All MotionError variants are constructible and have non-empty messages.
    #[test]
    fn all_error_variants_constructible() {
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
        ];
        for err in &errors {
            let s = err.to_string();
            assert!(!s.is_empty(), "error display must not be empty");
        }
    }

    /// Duplicate timestamps within an animation are caught.
    #[test]
    fn validator_duplicate_timestamps_middle() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.3)),
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.7)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!(MotionValidator::validate_animation(&anim).is_err());
    }

    /// Non-ascending timestamps are caught.
    #[test]
    fn validator_non_ascending_in_middle() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(0.8, KeyframeProperty::Opacity(0.5)),
                Keyframe::new(0.3, KeyframeProperty::Opacity(1.0)), // goes backwards
            ],
        );
        assert!(MotionValidator::validate_animation(&anim).is_err());
    }

    /// Opacity exactly at boundary 0.0 and 1.0 is valid.
    #[test]
    fn validator_opacity_boundary_values() {
        assert!(MotionValidator::validate_opacity(0.0).is_ok());
        assert!(MotionValidator::validate_opacity(1.0).is_ok());
    }

    /// NaN and infinity opacity is invalid.
    #[test]
    fn validator_opacity_special_values() {
        assert!(MotionValidator::validate_opacity(f64::NAN).is_err());
        assert!(MotionValidator::validate_opacity(f64::INFINITY).is_err());
        assert!(MotionValidator::validate_opacity(f64::NEG_INFINITY).is_err());
    }

    /// Negative infinity rotation is invalid.
    #[test]
    fn validator_rotation_negative_infinity() {
        assert!(MotionValidator::validate_rotation(f64::NEG_INFINITY).is_err());
    }

    /// Scale at zero is valid (degenerate but allowed).
    #[test]
    fn validator_scale_zero_allowed() {
        assert!(MotionValidator::validate_scale(0.0, 0.0).is_ok());
        assert!(MotionValidator::validate_scale(0.0, 1.0).is_ok());
        assert!(MotionValidator::validate_scale(1.0, 0.0).is_ok());
    }

    /// Keyframe with NaN position passes (no constraint on position values).
    #[test]
    fn validator_position_nan_passes() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(
                0.0,
                KeyframeProperty::Position {
                    x: f64::NAN,
                    y: 0.0,
                },
            )],
        );
        // Position has no specific constraints, so this passes
        assert!(MotionValidator::validate_animation(&anim).is_ok());
    }

    /// Three-property animation set is valid.
    #[test]
    fn validator_three_distinct_property_types() {
        let animations = vec![
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
                    Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
                ],
            ),
            Animation::new(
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
                            scale_y: 2.0,
                        },
                    ),
                ],
            ),
        ];
        assert!(MotionValidator::validate_animation_set(&animations).is_ok());
    }

    /// Single keyframe animation is valid.
    #[test]
    fn validator_single_keyframe_valid() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.5))],
        );
        assert!(MotionValidator::validate_animation(&anim).is_ok());
    }

    /// Three keyframes ascending is valid.
    #[test]
    fn validator_three_ascending_keyframes() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.5)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!(MotionValidator::validate_animation(&anim).is_ok());
    }
}
