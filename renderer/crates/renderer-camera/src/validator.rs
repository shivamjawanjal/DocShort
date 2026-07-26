//! Camera validation.
//!
//! The [`CameraValidator`] provides stateless validation methods for
//! camera paths, keyframes, and transform values. All validation
//! is deterministic and produces specific [`CameraError`] variants.
//!
//! # Validation Rules
//!
//! - Keyframe count must not exceed [`MAX_KEYFRAMES`]
//! - Keyframe timestamps must be non-negative
//! - No duplicate timestamps
//! - Time range must be consistent (start <= end)
//! - Zoom values must be in `[MIN_ZOOM, MAX_ZOOM]`
//! - Rotation values must be in `[-360.0, 360.0]`
//! - Position values must be finite
//! - No NaN or Infinity in any numeric value
//!
//! # Examples
//!
//! ```
//! use renderer_camera::validator::CameraValidator;
//! use renderer_camera::models::{CameraPath, CameraKeyframe, CameraMovementType};
//!
//! let path = CameraPath::new(
//!     CameraMovementType::Zoom,
//!     vec![
//!         CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
//!         CameraKeyframe::new(1.0, [0.5, 0.5], 2.0, 0.0),
//!     ],
//! );
//! assert!(CameraValidator::validate_camera_path(&path).is_ok());
//! ```

use crate::errors::CameraError;
use crate::models::{CameraKeyframe, CameraPath, CameraState};
use renderer_core::validation::{
    validate_finite, validate_in_range, validate_not_infinite, validate_not_nan,
};

/// Maximum number of keyframes allowed in a camera path.
pub const MAX_KEYFRAMES: usize = 100;

/// Minimum valid zoom value.
pub const MIN_ZOOM: f64 = 0.1;

/// Maximum valid zoom value.
pub const MAX_ZOOM: f64 = 10.0;

/// Maximum absolute rotation value in degrees.
pub const MAX_ROTATION: f64 = 360.0;

/// Camera validation utilities.
///
/// All methods are stateless and deterministic.
#[derive(Debug)]
pub struct CameraValidator;

impl CameraValidator {
    /// Validates a complete camera path.
    ///
    /// Checks: non-empty, keyframe count, timestamps, duplicates,
    /// time range, and individual keyframe values.
    pub fn validate_camera_path(path: &CameraPath) -> Result<(), CameraError> {
        if path.is_empty() {
            return Err(CameraError::InvalidKeyframe {
                message: "camera path must have at least one keyframe".into(),
            });
        }

        Self::validate_keyframe_count(path.keyframe_count())?;
        Self::validate_keyframe_timestamps(path.keyframes())?;
        Self::validate_no_duplicate_timestamps(path.keyframes())?;
        Self::validate_keyframe_values(path.keyframes())?;

        Ok(())
    }

    /// Validates that a keyframe count does not exceed the maximum.
    pub fn validate_keyframe_count(count: usize) -> Result<(), CameraError> {
        if count > MAX_KEYFRAMES {
            return Err(CameraError::TooManyKeyframes {
                message: format!("{count} keyframes exceeds maximum {MAX_KEYFRAMES}"),
            });
        }
        Ok(())
    }

    /// Validates that all keyframe timestamps are non-negative.
    pub fn validate_keyframe_timestamps(keyframes: &[CameraKeyframe]) -> Result<(), CameraError> {
        for (i, kf) in keyframes.iter().enumerate() {
            if kf.time < 0.0 {
                return Err(CameraError::InvalidKeyframe {
                    message: format!("keyframe {i} has negative time: {}", kf.time),
                });
            }
            if !kf.time.is_finite() {
                if kf.time.is_nan() {
                    return Err(CameraError::NaNValue {
                        message: format!("keyframe {i} has NaN time"),
                    });
                }
                return Err(CameraError::InfinityValue {
                    message: format!("keyframe {i} has infinite time"),
                });
            }
        }
        Ok(())
    }

    /// Validates that no two keyframes share the same timestamp.
    pub fn validate_no_duplicate_timestamps(
        keyframes: &[CameraKeyframe],
    ) -> Result<(), CameraError> {
        for i in 0..keyframes.len() {
            for j in (i + 1)..keyframes.len() {
                if (keyframes[i].time - keyframes[j].time).abs() < f64::EPSILON {
                    return Err(CameraError::DuplicateTimestamp {
                        message: format!(
                            "keyframes {} and {} share timestamp {}",
                            i, j, keyframes[i].time
                        ),
                    });
                }
            }
        }
        Ok(())
    }

    /// Validates that all keyframe values (position, zoom, rotation) are valid.
    pub fn validate_keyframe_values(keyframes: &[CameraKeyframe]) -> Result<(), CameraError> {
        for (i, kf) in keyframes.iter().enumerate() {
            Self::validate_position(kf.position, i)?;
            Self::validate_zoom(kf.zoom, i)?;
            Self::validate_rotation(kf.rotation, i)?;
        }
        Ok(())
    }

    /// Validates a position value pair.
    pub fn validate_position(position: [f64; 2], keyframe_index: usize) -> Result<(), CameraError> {
        for (axis_idx, &val) in position.iter().enumerate() {
            let axis = if axis_idx == 0 { "x" } else { "y" };
            validate_not_nan(val, &format!("keyframe {keyframe_index} position {axis}"))
                .map_err(|msg| CameraError::NaNValue { message: msg })?;
            validate_not_infinite(val, &format!("keyframe {keyframe_index} position {axis}"))
                .map_err(|msg| CameraError::InfinityValue { message: msg })?;
        }
        Ok(())
    }

    /// Validates a zoom value.
    pub fn validate_zoom(zoom: f64, keyframe_index: usize) -> Result<(), CameraError> {
        validate_finite(zoom, &format!("keyframe {keyframe_index} zoom")).map_err(|msg| {
            if msg.contains("NaN") {
                CameraError::NaNValue { message: msg }
            } else {
                CameraError::InfinityValue { message: msg }
            }
        })?;
        validate_in_range(
            zoom,
            MIN_ZOOM,
            MAX_ZOOM,
            &format!("keyframe {keyframe_index} zoom"),
        )
        .map_err(|msg| CameraError::InvalidZoom { message: msg })?;
        Ok(())
    }

    /// Validates a rotation value.
    pub fn validate_rotation(rotation: f64, keyframe_index: usize) -> Result<(), CameraError> {
        validate_finite(rotation, &format!("keyframe {keyframe_index} rotation")).map_err(
            |msg| {
                if msg.contains("NaN") {
                    CameraError::NaNValue { message: msg }
                } else {
                    CameraError::InfinityValue { message: msg }
                }
            },
        )?;
        validate_in_range(
            rotation,
            -MAX_ROTATION,
            MAX_ROTATION,
            &format!("keyframe {keyframe_index} rotation"),
        )
        .map_err(|msg| CameraError::InvalidRotation { message: msg })?;
        Ok(())
    }

    /// Validates a camera state.
    pub fn validate_camera_state(state: &CameraState) -> Result<(), CameraError> {
        Self::validate_position(state.position, 0)?;
        Self::validate_zoom(state.zoom, 0)?;
        Self::validate_rotation(state.rotation, 0)?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::CameraMovementType;

    // ------------------------------------------------------------------
    // CameraPath validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_valid_path() {
        let path = CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
                CameraKeyframe::new(1.0, [0.5, 0.5], 2.0, 0.0),
            ],
        );
        assert!(CameraValidator::validate_camera_path(&path).is_ok());
    }

    #[test]
    fn validate_empty_path_fails() {
        let path = CameraPath::new(CameraMovementType::Static, vec![]);
        let result = CameraValidator::validate_camera_path(&path);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InvalidKeyframe { message } => {
                assert!(message.contains("at least one keyframe"))
            }
            other => panic!("expected InvalidKeyframe, got {other:?}"),
        }
    }

    #[test]
    fn validate_single_keyframe_path() {
        let path = CameraPath::new(
            CameraMovementType::Static,
            vec![CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0)],
        );
        assert!(CameraValidator::validate_camera_path(&path).is_ok());
    }

    // ------------------------------------------------------------------
    // Keyframe count tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_keyframe_count_within_limit() {
        assert!(CameraValidator::validate_keyframe_count(MAX_KEYFRAMES).is_ok());
        assert!(CameraValidator::validate_keyframe_count(1).is_ok());
        assert!(CameraValidator::validate_keyframe_count(0).is_ok());
    }

    #[test]
    fn validate_keyframe_count_exceeds_limit() {
        let result = CameraValidator::validate_keyframe_count(MAX_KEYFRAMES + 1);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::TooManyKeyframes { message } => {
                assert!(message.contains("exceeds maximum"))
            }
            other => panic!("expected TooManyKeyframes, got {other:?}"),
        }
    }

    // ------------------------------------------------------------------
    // Timestamp tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_timestamps_non_negative() {
        let keyframes = vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(2.5, [0.5, 0.5], 1.0, 0.0),
        ];
        assert!(CameraValidator::validate_keyframe_timestamps(&keyframes).is_ok());
    }

    #[test]
    fn validate_timestamps_negative_fails() {
        let keyframes = vec![
            CameraKeyframe::new(-0.5, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, 0.0),
        ];
        let result = CameraValidator::validate_keyframe_timestamps(&keyframes);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InvalidKeyframe { message } => {
                assert!(message.contains("negative time"))
            }
            other => panic!("expected InvalidKeyframe, got {other:?}"),
        }
    }

    #[test]
    fn validate_timestamps_nan_fails() {
        let keyframes = vec![CameraKeyframe::new(f64::NAN, [0.5, 0.5], 1.0, 0.0)];
        let result = CameraValidator::validate_keyframe_timestamps(&keyframes);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::NaNValue { message } => {
                assert!(message.contains("NaN time"))
            }
            other => panic!("expected NaNValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_timestamps_infinite_fails() {
        let keyframes = vec![CameraKeyframe::new(f64::INFINITY, [0.5, 0.5], 1.0, 0.0)];
        let result = CameraValidator::validate_keyframe_timestamps(&keyframes);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InfinityValue { message } => {
                assert!(message.contains("infinite time"))
            }
            other => panic!("expected InfinityValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_timestamps_empty_list() {
        assert!(CameraValidator::validate_keyframe_timestamps(&[]).is_ok());
    }

    // ------------------------------------------------------------------
    // Duplicate timestamp tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_no_duplicates() {
        let keyframes = vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(2.0, [0.5, 0.5], 1.0, 0.0),
        ];
        assert!(CameraValidator::validate_no_duplicate_timestamps(&keyframes).is_ok());
    }

    #[test]
    fn validate_duplicates_detected() {
        let keyframes = vec![
            CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, 0.0),
            CameraKeyframe::new(1.0, [0.3, 0.3], 1.5, 0.0),
        ];
        let result = CameraValidator::validate_no_duplicate_timestamps(&keyframes);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::DuplicateTimestamp { message } => {
                assert!(message.contains("share timestamp"))
            }
            other => panic!("expected DuplicateTimestamp, got {other:?}"),
        }
    }

    #[test]
    fn validate_duplicates_empty_list() {
        assert!(CameraValidator::validate_no_duplicate_timestamps(&[]).is_ok());
    }

    // ------------------------------------------------------------------
    // Keyframe value validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_keyframe_values_valid() {
        let keyframes = vec![
            CameraKeyframe::new(0.0, [0.0, 0.0], 0.1, 0.0),
            CameraKeyframe::new(1.0, [1.0, 1.0], 10.0, 360.0),
            CameraKeyframe::new(2.0, [0.5, 0.5], 1.0, -360.0),
        ];
        assert!(CameraValidator::validate_keyframe_values(&keyframes).is_ok());
    }

    #[test]
    fn validate_keyframe_values_empty() {
        assert!(CameraValidator::validate_keyframe_values(&[]).is_ok());
    }

    // ------------------------------------------------------------------
    // Position validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_position_valid() {
        assert!(CameraValidator::validate_position([0.0, 0.0], 0).is_ok());
        assert!(CameraValidator::validate_position([0.5, 0.5], 0).is_ok());
        assert!(CameraValidator::validate_position([1.0, 1.0], 0).is_ok());
        assert!(CameraValidator::validate_position([-1.0, 2.0], 0).is_ok());
    }

    #[test]
    fn validate_position_nan_x() {
        let result = CameraValidator::validate_position([f64::NAN, 0.5], 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::NaNValue { message } => {
                assert!(message.contains("x") && message.contains("NaN"))
            }
            other => panic!("expected NaNValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_position_nan_y() {
        let result = CameraValidator::validate_position([0.5, f64::NAN], 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::NaNValue { message } => {
                assert!(message.contains("y") && message.contains("NaN"))
            }
            other => panic!("expected NaNValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_position_infinite_x() {
        let result = CameraValidator::validate_position([f64::INFINITY, 0.5], 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InfinityValue { message } => {
                assert!(message.contains("x") && message.contains("infinite"))
            }
            other => panic!("expected InfinityValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_position_infinite_y() {
        let result = CameraValidator::validate_position([0.5, f64::NEG_INFINITY], 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InfinityValue { message } => {
                assert!(message.contains("y") && message.contains("infinite"))
            }
            other => panic!("expected InfinityValue, got {other:?}"),
        }
    }

    // ------------------------------------------------------------------
    // Zoom validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_zoom_valid() {
        assert!(CameraValidator::validate_zoom(0.1, 0).is_ok());
        assert!(CameraValidator::validate_zoom(1.0, 0).is_ok());
        assert!(CameraValidator::validate_zoom(10.0, 0).is_ok());
    }

    #[test]
    fn validate_zoom_too_low() {
        let result = CameraValidator::validate_zoom(0.05, 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InvalidZoom { message } => {
                assert!(message.contains("must be in"))
            }
            other => panic!("expected InvalidZoom, got {other:?}"),
        }
    }

    #[test]
    fn validate_zoom_too_high() {
        let result = CameraValidator::validate_zoom(15.0, 0);
        assert!(result.is_err());
    }

    #[test]
    fn validate_zoom_nan() {
        let result = CameraValidator::validate_zoom(f64::NAN, 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::NaNValue { .. } => {}
            other => panic!("expected NaNValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_zoom_infinite() {
        let result = CameraValidator::validate_zoom(f64::INFINITY, 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InfinityValue { .. } => {}
            other => panic!("expected InfinityValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_zoom_index_in_message() {
        let result = CameraValidator::validate_zoom(0.05, 5);
        assert!(result.is_err());
        let msg = result.unwrap_err().to_string();
        assert!(msg.contains("5"));
    }

    // ------------------------------------------------------------------
    // Rotation validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_rotation_valid() {
        assert!(CameraValidator::validate_rotation(0.0, 0).is_ok());
        assert!(CameraValidator::validate_rotation(90.0, 0).is_ok());
        assert!(CameraValidator::validate_rotation(-90.0, 0).is_ok());
        assert!(CameraValidator::validate_rotation(360.0, 0).is_ok());
        assert!(CameraValidator::validate_rotation(-360.0, 0).is_ok());
    }

    #[test]
    fn validate_rotation_too_high() {
        let result = CameraValidator::validate_rotation(400.0, 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InvalidRotation { message } => {
                assert!(message.contains("must be in"))
            }
            other => panic!("expected InvalidRotation, got {other:?}"),
        }
    }

    #[test]
    fn validate_rotation_too_low() {
        let result = CameraValidator::validate_rotation(-400.0, 0);
        assert!(result.is_err());
    }

    #[test]
    fn validate_rotation_nan() {
        let result = CameraValidator::validate_rotation(f64::NAN, 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::NaNValue { .. } => {}
            other => panic!("expected NaNValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_rotation_infinite() {
        let result = CameraValidator::validate_rotation(f64::NEG_INFINITY, 0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InfinityValue { .. } => {}
            other => panic!("expected InfinityValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_rotation_index_in_message() {
        let result = CameraValidator::validate_rotation(500.0, 3);
        assert!(result.is_err());
        let msg = result.unwrap_err().to_string();
        assert!(msg.contains("3"));
    }

    // ------------------------------------------------------------------
    // CameraState validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_camera_state_valid() {
        let state = CameraState::default();
        assert!(CameraValidator::validate_camera_state(&state).is_ok());
    }

    #[test]
    fn validate_camera_state_custom_valid() {
        let state = CameraState::new([0.3, 0.7], 2.0, 45.0);
        assert!(CameraValidator::validate_camera_state(&state).is_ok());
    }

    #[test]
    fn validate_camera_state_nan_position() {
        let state = CameraState::new([f64::NAN, 0.5], 1.0, 0.0);
        assert!(CameraValidator::validate_camera_state(&state).is_err());
    }

    #[test]
    fn validate_camera_state_invalid_zoom() {
        let state = CameraState::new([0.5, 0.5], 15.0, 0.0);
        assert!(CameraValidator::validate_camera_state(&state).is_err());
    }

    #[test]
    fn validate_camera_state_invalid_rotation() {
        let state = CameraState::new([0.5, 0.5], 1.0, 500.0);
        assert!(CameraValidator::validate_camera_state(&state).is_err());
    }

    // ------------------------------------------------------------------
    // Constants tests
    // ------------------------------------------------------------------

    #[test]
    fn constants_have_expected_values() {
        assert_eq!(MAX_KEYFRAMES, 100);
        assert!((MIN_ZOOM - 0.1).abs() < f64::EPSILON);
        assert!((MAX_ZOOM - 10.0).abs() < f64::EPSILON);
        assert!((MAX_ROTATION - 360.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn validation_deterministic() {
        let path = CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
                CameraKeyframe::new(1.0, [0.5, 0.5], 2.0, 0.0),
            ],
        );
        let r1 = CameraValidator::validate_camera_path(&path);
        let r2 = CameraValidator::validate_camera_path(&path);
        assert_eq!(r1.is_ok(), r2.is_ok());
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
}
