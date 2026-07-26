//! Error types for the camera engine.
//!
//! [`CameraError`] captures all validation and computation errors
//! that can occur during camera evaluation. Every variant maps to
//! a project-level [`renderer_core::error::RenderError`] for IPC.

use std::fmt;

use renderer_core::error::RenderError;

/// Error type for camera engine operations.
///
/// All variants carry a human-readable message. Some variants
/// additionally carry contextual information for precise diagnostics.
///
/// # Examples
///
/// ```
/// use renderer_camera::errors::CameraError;
///
/// let err = CameraError::InvalidZoom { message: "zoom must be >= 0.1".into() };
/// assert_eq!(err.to_string(), "Invalid zoom: zoom must be >= 0.1");
/// ```
#[derive(Debug, Clone)]
pub enum CameraError {
    /// Invalid keyframe data (missing keyframes, malformed values).
    InvalidKeyframe { message: String },

    /// Duplicate timestamps in keyframe sequence.
    DuplicateTimestamp { message: String },

    /// Time range is broken or inconsistent (start > end).
    BrokenTimeRange { message: String },

    /// Invalid transform computation result.
    InvalidTransform { message: String },

    /// Zoom value outside valid range.
    InvalidZoom { message: String },

    /// Rotation value outside valid range.
    InvalidRotation { message: String },

    /// Position value is NaN or Infinity.
    InvalidPosition { message: String },

    /// A numeric value is NaN where a finite value is required.
    NaNValue { message: String },

    /// A numeric value is Infinity where a finite value is required.
    InfinityValue { message: String },

    /// Too many keyframes (exceeds maximum allowed).
    TooManyKeyframes { message: String },

    /// Unknown camera preset name.
    UnknownPreset(String),

    /// Internal error (unexpected condition).
    Internal { message: String },
}

impl fmt::Display for CameraError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidKeyframe { message } => write!(f, "Invalid keyframe: {message}"),
            Self::DuplicateTimestamp { message } => {
                write!(f, "Duplicate timestamp: {message}")
            }
            Self::BrokenTimeRange { message } => write!(f, "Broken time range: {message}"),
            Self::InvalidTransform { message } => write!(f, "Invalid transform: {message}"),
            Self::InvalidZoom { message } => write!(f, "Invalid zoom: {message}"),
            Self::InvalidRotation { message } => write!(f, "Invalid rotation: {message}"),
            Self::InvalidPosition { message } => write!(f, "Invalid position: {message}"),
            Self::NaNValue { message } => write!(f, "NaN value: {message}"),
            Self::InfinityValue { message } => write!(f, "Infinity value: {message}"),
            Self::TooManyKeyframes { message } => write!(f, "Too many keyframes: {message}"),
            Self::UnknownPreset(name) => write!(f, "Unknown camera preset: {name}"),
            Self::Internal { message } => write!(f, "Internal camera error: {message}"),
        }
    }
}

impl std::error::Error for CameraError {}

impl From<CameraError> for RenderError {
    fn from(err: CameraError) -> Self {
        match err {
            CameraError::UnknownPreset(_) => RenderError::Validation {
                message: err.to_string(),
                stage: "camera".into(),
                path: None,
            },
            CameraError::Internal { .. } => RenderError::Internal {
                message: err.to_string(),
                stage: "camera".into(),
            },
            _ => RenderError::Validation {
                message: err.to_string(),
                stage: "camera".into(),
                path: None,
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn invalid_keyframe_display() {
        let err = CameraError::InvalidKeyframe {
            message: "no keyframes".into(),
        };
        assert_eq!(err.to_string(), "Invalid keyframe: no keyframes");
    }

    #[test]
    fn duplicate_timestamp_display() {
        let err = CameraError::DuplicateTimestamp {
            message: "t=0.5 appears twice".into(),
        };
        assert_eq!(err.to_string(), "Duplicate timestamp: t=0.5 appears twice");
    }

    #[test]
    fn broken_time_range_display() {
        let err = CameraError::BrokenTimeRange {
            message: "start > end".into(),
        };
        assert_eq!(err.to_string(), "Broken time range: start > end");
    }

    #[test]
    fn invalid_transform_display() {
        let err = CameraError::InvalidTransform {
            message: "singular matrix".into(),
        };
        assert_eq!(err.to_string(), "Invalid transform: singular matrix");
    }

    #[test]
    fn invalid_zoom_display() {
        let err = CameraError::InvalidZoom {
            message: "zoom = 0.01".into(),
        };
        assert_eq!(err.to_string(), "Invalid zoom: zoom = 0.01");
    }

    #[test]
    fn invalid_rotation_display() {
        let err = CameraError::InvalidRotation {
            message: "rotation = NaN".into(),
        };
        assert_eq!(err.to_string(), "Invalid rotation: rotation = NaN");
    }

    #[test]
    fn invalid_position_display() {
        let err = CameraError::InvalidPosition {
            message: "position is NaN".into(),
        };
        assert_eq!(err.to_string(), "Invalid position: position is NaN");
    }

    #[test]
    fn nan_value_display() {
        let err = CameraError::NaNValue {
            message: "expected finite value".into(),
        };
        assert_eq!(err.to_string(), "NaN value: expected finite value");
    }

    #[test]
    fn infinity_value_display() {
        let err = CameraError::InfinityValue {
            message: "value overflow".into(),
        };
        assert_eq!(err.to_string(), "Infinity value: value overflow");
    }

    #[test]
    fn too_many_keyframes_display() {
        let err = CameraError::TooManyKeyframes {
            message: "200 exceeds maximum 100".into(),
        };
        assert_eq!(
            err.to_string(),
            "Too many keyframes: 200 exceeds maximum 100"
        );
    }

    #[test]
    fn unknown_preset_display() {
        let err = CameraError::UnknownPreset("spring".into());
        assert_eq!(err.to_string(), "Unknown camera preset: spring");
    }

    #[test]
    fn internal_error_display() {
        let err = CameraError::Internal {
            message: "unexpected".into(),
        };
        assert_eq!(err.to_string(), "Internal camera error: unexpected");
    }

    #[test]
    fn error_is_debug() {
        let err = CameraError::InvalidZoom {
            message: "test".into(),
        };
        let debug = format!("{err:?}");
        assert!(debug.contains("InvalidZoom"));
    }

    #[test]
    fn camera_error_to_render_error() {
        let err = CameraError::InvalidZoom {
            message: "bad zoom".into(),
        };
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "camera");
    }

    #[test]
    fn camera_error_to_render_error_preserves_message() {
        let err = CameraError::DuplicateTimestamp {
            message: "dup".into(),
        };
        let render_err: RenderError = err.into();
        assert!(render_err.to_string().contains("dup"));
    }

    #[test]
    fn unknown_preset_to_render_error() {
        let err = CameraError::UnknownPreset("bad".into());
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "camera");
    }

    #[test]
    fn internal_to_render_error() {
        let err = CameraError::Internal {
            message: "internal".into(),
        };
        let render_err: RenderError = err.into();
        assert_eq!(render_err.stage(), "camera");
    }

    #[test]
    fn all_error_variants_display_not_empty() {
        let errors = vec![
            CameraError::InvalidKeyframe {
                message: "test".into(),
            },
            CameraError::DuplicateTimestamp {
                message: "test".into(),
            },
            CameraError::BrokenTimeRange {
                message: "test".into(),
            },
            CameraError::InvalidTransform {
                message: "test".into(),
            },
            CameraError::InvalidZoom {
                message: "test".into(),
            },
            CameraError::InvalidRotation {
                message: "test".into(),
            },
            CameraError::InvalidPosition {
                message: "test".into(),
            },
            CameraError::NaNValue {
                message: "test".into(),
            },
            CameraError::InfinityValue {
                message: "test".into(),
            },
            CameraError::TooManyKeyframes {
                message: "test".into(),
            },
            CameraError::UnknownPreset("test".into()),
            CameraError::Internal {
                message: "test".into(),
            },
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
    fn no_unsafe_in_errors_module() {
        let source = include_str!("errors.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "errors.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("errors.rs");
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
                "errors.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("errors.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "errors.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("errors.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("dbg!"),
            "errors.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_todo_fixme_hack_in_production_code() {
        let source = include_str!("errors.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("TODO"),
            "errors.rs must not contain TODO in production code"
        );
        assert!(
            !prod.contains("FIXME"),
            "errors.rs must not contain FIXME in production code"
        );
        assert!(
            !prod.contains("HACK"),
            "errors.rs must not contain HACK in production code"
        );
    }
}
