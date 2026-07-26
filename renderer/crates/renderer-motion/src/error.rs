//! Error types for the motion engine.
//!
//! [`MotionError`] captures all validation and computation errors
//! that can occur during motion evaluation. Every variant maps to
//! a project-level [`renderer_core::error::RenderError`] for IPC.

use std::fmt;

use renderer_core::error::RenderError;

/// Error type for motion engine operations.
///
/// All variants carry a human-readable message. Some variants
/// additionally carry a property name or keyframe index for
/// precise diagnostics.
///
/// # Examples
///
/// ```
/// use renderer_motion::error::MotionError;
///
/// let err = MotionError::InvalidOpacity { message: "opacity must be in [0.0, 1.0]".into() };
/// assert_eq!(err.to_string(), "Invalid opacity: opacity must be in [0.0, 1.0]");
/// ```
#[derive(Debug, Clone)]
pub enum MotionError {
    /// Invalid keyframe data (missing keyframes, malformed values).
    InvalidKeyframe { message: String },

    /// Duplicate timestamps in keyframe sequence.
    DuplicateTimestamp { message: String },

    /// Negative scale value detected.
    NegativeScale { message: String },

    /// Opacity value outside valid range [0.0, 1.0].
    InvalidOpacity { message: String },

    /// Animation range is broken or inconsistent.
    BrokenAnimationRange { message: String },

    /// A property value is out of allowed range.
    OutOfRange { message: String },

    /// Unsupported easing function name.
    UnsupportedEasing { message: String },

    /// Unsupported animation type.
    UnsupportedAnimationType { message: String },

    /// Transform composition failed.
    TransformError { message: String },

    /// Internal error (unexpected condition).
    Internal { message: String },

    /// Unknown motion preset name — not found in the preset registry.
    UnknownPreset(String),

    /// Invalid output dimensions — zero or exceeds maximum allowed.
    InvalidDimensions { width: u32, height: u32 },

    /// Degenerate transform — affine matrix has zero determinant.
    DegenerateTransform,
}

impl fmt::Display for MotionError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidKeyframe { message } => write!(f, "Invalid keyframe: {message}"),
            Self::DuplicateTimestamp { message } => {
                write!(f, "Duplicate timestamp: {message}")
            }
            Self::NegativeScale { message } => write!(f, "Negative scale: {message}"),
            Self::InvalidOpacity { message } => write!(f, "Invalid opacity: {message}"),
            Self::BrokenAnimationRange { message } => {
                write!(f, "Broken animation range: {message}")
            }
            Self::OutOfRange { message } => write!(f, "Out of range: {message}"),
            Self::UnsupportedEasing { message } => {
                write!(f, "Unsupported easing: {message}")
            }
            Self::UnsupportedAnimationType { message } => {
                write!(f, "Unsupported animation type: {message}")
            }
            Self::TransformError { message } => write!(f, "Transform error: {message}"),
            Self::Internal { message } => write!(f, "Internal motion error: {message}"),
            Self::UnknownPreset(name) => write!(f, "Unknown motion preset: {name}"),
            Self::InvalidDimensions { width, height } => {
                write!(f, "Invalid dimensions: {width}x{height}")
            }
            Self::DegenerateTransform => {
                write!(f, "Degenerate transform: zero determinant")
            }
        }
    }
}

impl std::error::Error for MotionError {}

impl From<MotionError> for RenderError {
    fn from(err: MotionError) -> Self {
        match err {
            MotionError::UnknownPreset(_) => RenderError::Validation {
                message: err.to_string(),
                stage: "motion".into(),
                path: None,
            },
            MotionError::InvalidDimensions { .. } | MotionError::DegenerateTransform => {
                RenderError::Internal {
                    message: err.to_string(),
                    stage: "motion".into(),
                }
            }
            _ => RenderError::Validation {
                message: err.to_string(),
                stage: "motion".into(),
                path: None,
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn invalid_keyframe_construction() {
        let err = MotionError::InvalidKeyframe {
            message: "no keyframes".into(),
        };
        assert_eq!(err.to_string(), "Invalid keyframe: no keyframes");
    }

    #[test]
    fn duplicate_timestamp_construction() {
        let err = MotionError::DuplicateTimestamp {
            message: "t=0.5 appears twice".into(),
        };
        assert_eq!(err.to_string(), "Duplicate timestamp: t=0.5 appears twice");
    }

    #[test]
    fn negative_scale_construction() {
        let err = MotionError::NegativeScale {
            message: "scale_x = -1.0".into(),
        };
        assert_eq!(err.to_string(), "Negative scale: scale_x = -1.0");
    }

    #[test]
    fn invalid_opacity_construction() {
        let err = MotionError::InvalidOpacity {
            message: "opacity = 1.5".into(),
        };
        assert_eq!(err.to_string(), "Invalid opacity: opacity = 1.5");
    }

    #[test]
    fn broken_animation_range_construction() {
        let err = MotionError::BrokenAnimationRange {
            message: "start > end".into(),
        };
        assert_eq!(err.to_string(), "Broken animation range: start > end");
    }

    #[test]
    fn out_of_range_construction() {
        let err = MotionError::OutOfRange {
            message: "value too large".into(),
        };
        assert_eq!(err.to_string(), "Out of range: value too large");
    }

    #[test]
    fn unsupported_easing_construction() {
        let err = MotionError::UnsupportedEasing {
            message: "elastic".into(),
        };
        assert_eq!(err.to_string(), "Unsupported easing: elastic");
    }

    #[test]
    fn unsupported_animation_type_construction() {
        let err = MotionError::UnsupportedAnimationType {
            message: "spring".into(),
        };
        assert_eq!(err.to_string(), "Unsupported animation type: spring");
    }

    #[test]
    fn transform_error_construction() {
        let err = MotionError::TransformError {
            message: "singular matrix".into(),
        };
        assert_eq!(err.to_string(), "Transform error: singular matrix");
    }

    #[test]
    fn internal_error_construction() {
        let err = MotionError::Internal {
            message: "unexpected".into(),
        };
        assert_eq!(err.to_string(), "Internal motion error: unexpected");
    }

    #[test]
    fn error_is_std_error() {
        let err = MotionError::InvalidKeyframe {
            message: "test".into(),
        };
        let display = format!("{err}");
        assert!(display.contains("test"));
    }

    #[test]
    fn error_is_debug() {
        let err = MotionError::NegativeScale {
            message: "x".into(),
        };
        let debug = format!("{err:?}");
        assert!(debug.contains("NegativeScale"));
    }

    #[test]
    fn motion_error_to_render_error() {
        let err = MotionError::InvalidOpacity {
            message: "bad".into(),
        };
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "motion");
    }

    #[test]
    fn motion_error_to_render_error_preserves_message() {
        let err = MotionError::DuplicateTimestamp {
            message: "dup".into(),
        };
        let render_err: RenderError = err.into();
        assert!(render_err.to_string().contains("dup"));
    }

    // ------------------------------------------------------------------
    // New error variant tests (TASK-024 M4.1)
    // ------------------------------------------------------------------

    #[test]
    fn unknown_preset_display() {
        let err = MotionError::UnknownPreset("spring".into());
        assert_eq!(err.to_string(), "Unknown motion preset: spring");
    }

    #[test]
    fn unknown_preset_is_debug() {
        let err = MotionError::UnknownPreset("test".into());
        let debug = format!("{err:?}");
        assert!(debug.contains("UnknownPreset"));
    }

    #[test]
    fn unknown_preset_to_render_error() {
        let err = MotionError::UnknownPreset("bad".into());
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "motion");
    }

    #[test]
    fn invalid_dimensions_display() {
        let err = MotionError::InvalidDimensions {
            width: 0,
            height: 1080,
        };
        assert_eq!(err.to_string(), "Invalid dimensions: 0x1080");
    }

    #[test]
    fn invalid_dimensions_is_debug() {
        let err = MotionError::InvalidDimensions {
            width: 1920,
            height: 0,
        };
        let debug = format!("{err:?}");
        assert!(debug.contains("InvalidDimensions"));
    }

    #[test]
    fn invalid_dimensions_to_render_error() {
        let err = MotionError::InvalidDimensions {
            width: 0,
            height: 0,
        };
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "motion");
    }

    #[test]
    fn degenerate_transform_display() {
        let err = MotionError::DegenerateTransform;
        assert_eq!(err.to_string(), "Degenerate transform: zero determinant");
    }

    #[test]
    fn degenerate_transform_is_debug() {
        let err = MotionError::DegenerateTransform;
        let debug = format!("{err:?}");
        assert!(debug.contains("DegenerateTransform"));
    }

    #[test]
    fn degenerate_transform_to_render_error() {
        let err = MotionError::DegenerateTransform;
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "motion");
    }

    #[test]
    fn all_error_variants_display_not_empty() {
        let errors = vec![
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
            assert!(!s.is_empty(), "error display must not be empty");
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_error_module() {
        let source = include_str!("error.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "error.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("error.rs");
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
                "error.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("error.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "error.rs must not contain println! in production code"
        );
    }
}
