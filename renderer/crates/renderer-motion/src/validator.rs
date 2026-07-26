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
use crate::presets::is_known_preset;

/// Maximum keyframes per animation.
pub const MAX_KEYFRAMES: usize = 100;

/// Maximum animations per motion.
pub const MAX_ANIMATIONS: usize = 10;

/// Maximum rotation angle in degrees.
pub const MAX_ROTATION_DEGREES: f64 = 360.0;

/// Maximum scale factor.
pub const MAX_SCALE: f64 = 10.0;

/// Minimum scale factor.
pub const MIN_SCALE: f64 = 0.1;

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

    /// Validates a CameraMotion definition from AITL.
    ///
    /// Checks:
    /// - Motion type is non-empty (or static)
    /// - Either a known preset or keyframes are provided
    /// - Keyframe count within bounds
    /// - Keyframes are ordered by time (ascending)
    /// - No duplicate timestamps
    /// - Scale and rotation values within bounds
    pub fn validate_camera_motion(
        motion: &renderer_core::project::CameraMotion,
    ) -> Result<(), MotionError> {
        let motion_type = motion.motion_type.trim();

        // If keyframes are provided, validate them
        if let Some(ref keyframes) = motion.keyframes {
            if keyframes.is_empty() {
                // Empty keyframes is OK — means static
                return Ok(());
            }

            // Keyframe count bounds
            if keyframes.len() < 2 {
                return Err(MotionError::InvalidKeyframe {
                    message: format!(
                        "CameraMotion keyframes require at least 2 keyframes, got {}",
                        keyframes.len()
                    ),
                });
            }
            if keyframes.len() > MAX_KEYFRAMES {
                return Err(MotionError::OutOfRange {
                    message: format!(
                        "too many keyframes: {} exceeds maximum {}",
                        keyframes.len(),
                        MAX_KEYFRAMES
                    ),
                });
            }

            // Validate ordering and duplicates
            for i in 1..keyframes.len() {
                let prev_secs = keyframes[i - 1].time.value / keyframes[i - 1].time.rate;
                let curr_secs = keyframes[i].time.value / keyframes[i].time.rate;
                if curr_secs < prev_secs - f64::EPSILON {
                    return Err(MotionError::BrokenAnimationRange {
                        message: format!(
                            "CameraKeyframe at index {} has time {} < previous time {}",
                            i, curr_secs, prev_secs
                        ),
                    });
                }
                if (curr_secs - prev_secs).abs() < f64::EPSILON {
                    return Err(MotionError::DuplicateTimestamp {
                        message: format!(
                            "CameraKeyframes at index {} and {} share time {}",
                            i - 1,
                            i,
                            curr_secs
                        ),
                    });
                }
            }

            // Validate scale bounds
            for (i, kf) in keyframes.iter().enumerate() {
                if kf.zoom < MIN_SCALE || kf.zoom > MAX_SCALE {
                    return Err(MotionError::OutOfRange {
                        message: format!(
                            "keyframe index {i}: zoom {} out of bounds [{MIN_SCALE}, {MAX_SCALE}]",
                            kf.zoom
                        ),
                    });
                }

                // Validate rotation bounds
                if kf.rotation.abs() > MAX_ROTATION_DEGREES {
                    return Err(MotionError::OutOfRange {
                        message: format!(
                            "keyframe index {i}: rotation {} degrees exceeds ±{MAX_ROTATION_DEGREES}",
                            kf.rotation
                        ),
                    });
                }
            }

            return Ok(());
        }

        // No keyframes — check if it's a known preset or static
        if motion_type.is_empty() || motion_type == "static" {
            return Ok(());
        }

        if !is_known_preset(motion_type) {
            return Err(MotionError::UnknownPreset(motion_type.to_owned()));
        }

        Ok(())
    }

    /// Validates that a preset name is known in the registry.
    pub fn validate_preset(name: &str) -> Result<(), MotionError> {
        let trimmed = name.trim();
        if trimmed.is_empty() || trimmed == "static" {
            return Ok(());
        }
        if !is_known_preset(trimmed) {
            return Err(MotionError::UnknownPreset(trimmed.to_owned()));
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

    // ==================================================================
    // validate_preset tests
    // ==================================================================

    #[test]
    fn validate_preset_known_returns_ok() {
        assert!(MotionValidator::validate_preset("ken-burns-slow-in").is_ok());
        assert!(MotionValidator::validate_preset("push-in").is_ok());
        assert!(MotionValidator::validate_preset("drift").is_ok());
    }

    #[test]
    fn validate_preset_static_returns_ok() {
        assert!(MotionValidator::validate_preset("static").is_ok());
    }

    #[test]
    fn validate_preset_empty_returns_ok() {
        assert!(MotionValidator::validate_preset("").is_ok());
    }

    #[test]
    fn validate_preset_unknown_returns_error() {
        let result = MotionValidator::validate_preset("spring");
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::UnknownPreset(name) => assert_eq!(name, "spring"),
            other => panic!("expected UnknownPreset, got {other:?}"),
        }
    }

    #[test]
    fn validate_preset_whitespace_only_returns_ok() {
        assert!(MotionValidator::validate_preset("   ").is_ok());
    }

    #[test]
    fn validate_all_known_presets() {
        let names = [
            "ken-burns-slow-in",
            "ken-burns-slow-out",
            "ken-burns-pan-right",
            "ken-burns-pan-left",
            "push-in",
            "push-out",
            "drift",
            "static",
        ];
        for name in &names {
            assert!(
                MotionValidator::validate_preset(name).is_ok(),
                "preset '{name}' should be valid"
            );
        }
    }

    // ==================================================================
    // validate_camera_motion tests
    // ==================================================================

    fn make_cam_motion(motion_type: &str) -> renderer_core::project::CameraMotion {
        renderer_core::project::CameraMotion {
            motion_type: motion_type.to_owned(),
            easing: None,
            keyframes: None,
        }
    }

    fn make_cam_motion_with_keyframes(
        keyframes: Vec<renderer_core::project::CameraKeyframe>,
    ) -> renderer_core::project::CameraMotion {
        renderer_core::project::CameraMotion {
            motion_type: "custom".to_owned(),
            easing: None,
            keyframes: Some(keyframes),
        }
    }

    fn make_cam_keyframe(
        time_secs: f64,
        zoom: f64,
        rotation: f64,
    ) -> renderer_core::project::CameraKeyframe {
        renderer_core::project::CameraKeyframe {
            time: renderer_core::project::RationalTime {
                value: time_secs,
                rate: 1.0,
            },
            position: [0.0, 0.0],
            zoom,
            rotation,
        }
    }

    #[test]
    fn validate_camera_motion_known_preset() {
        let motion = make_cam_motion("ken-burns-slow-in");
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_static() {
        let motion = make_cam_motion("static");
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_empty_type() {
        let motion = make_cam_motion("");
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_unknown_preset() {
        let motion = make_cam_motion("spring");
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::UnknownPreset(name) => assert_eq!(name, "spring"),
            other => panic!("expected UnknownPreset, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_valid_keyframes() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 1.2, 15.0),
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_single_keyframe_error() {
        let keyframes = vec![make_cam_keyframe(0.0, 1.0, 0.0)];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::InvalidKeyframe { .. } => {}
            other => panic!("expected InvalidKeyframe, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_empty_keyframes_ok() {
        let motion = make_cam_motion_with_keyframes(vec![]);
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_out_of_order_keyframes() {
        let keyframes = vec![
            make_cam_keyframe(2.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 1.0, 0.0),
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::BrokenAnimationRange { .. } => {}
            other => panic!("expected BrokenAnimationRange, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_duplicate_timestamps() {
        let keyframes = vec![
            make_cam_keyframe(1.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 1.2, 0.0),
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::DuplicateTimestamp { .. } => {}
            other => panic!("expected DuplicateTimestamp, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_zoom_too_low() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 0.05, 0.0), // below MIN_SCALE (0.1)
            make_cam_keyframe(1.0, 1.0, 0.0),
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::OutOfRange { message } => {
                assert!(message.contains("zoom"));
            }
            other => panic!("expected OutOfRange, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_zoom_too_high() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 15.0, 0.0), // above MAX_SCALE (10.0)
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::OutOfRange { message } => {
                assert!(message.contains("zoom"));
            }
            other => panic!("expected OutOfRange, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_zoom_boundary_min() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 0.1, 0.0), // exactly MIN_SCALE
            make_cam_keyframe(1.0, 1.0, 0.0),
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_zoom_boundary_max() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 10.0, 0.0), // exactly MAX_SCALE
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_rotation_exceeds_max() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 1.0, 400.0), // > 360
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::OutOfRange { message } => {
                assert!(message.contains("rotation"));
            }
            other => panic!("expected OutOfRange, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_rotation_negative_exceeds_max() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, -400.0),
            make_cam_keyframe(1.0, 1.0, 0.0),
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
    }

    #[test]
    fn validate_camera_motion_rotation_boundary() {
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, -360.0), // exactly -360
            make_cam_keyframe(1.0, 1.0, 360.0),  // exactly +360
        ];
        let motion = make_cam_motion_with_keyframes(keyframes);
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_many_keyframes() {
        let keyframes: Vec<_> = (0..50)
            .map(|i| make_cam_keyframe(i as f64, 1.0, 0.0))
            .collect();
        let motion = make_cam_motion_with_keyframes(keyframes);
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    #[test]
    fn validate_camera_motion_too_many_keyframes() {
        let keyframes: Vec<_> = (0..101)
            .map(|i| make_cam_keyframe(i as f64, 1.0, 0.0))
            .collect();
        let motion = make_cam_motion_with_keyframes(keyframes);
        let result = MotionValidator::validate_camera_motion(&motion);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::OutOfRange { message } => {
                assert!(message.contains("too many keyframes"));
            }
            other => panic!("expected OutOfRange, got {other:?}"),
        }
    }

    #[test]
    fn validate_camera_motion_keyframes_with_unknown_preset_uses_keyframes() {
        // When keyframes are provided, preset name doesn't matter
        let keyframes = vec![
            make_cam_keyframe(0.0, 1.0, 0.0),
            make_cam_keyframe(1.0, 1.0, 0.0),
        ];
        let mut motion = make_cam_motion_with_keyframes(keyframes);
        motion.motion_type = "unknown-preset".to_owned();
        assert!(MotionValidator::validate_camera_motion(&motion).is_ok());
    }

    // ==================================================================
    // Constants tests
    // ==================================================================

    #[test]
    fn constants_have_expected_values() {
        assert_eq!(MAX_KEYFRAMES, 100);
        assert_eq!(MAX_ANIMATIONS, 10);
        assert!((MAX_ROTATION_DEGREES - 360.0).abs() < f64::EPSILON);
        assert!((MAX_SCALE - 10.0).abs() < f64::EPSILON);
        assert!((MIN_SCALE - 0.1).abs() < f64::EPSILON);
    }
}
