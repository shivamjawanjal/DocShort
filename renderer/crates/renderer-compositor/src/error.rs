//! Error types for the composition engine.
//!
//! [`CompositionError`] covers all failure modes during frame
//! composition — missing assets, invalid dimensions, invalid blend
//! modes, transform failures, and frame overflow. Every variant
//! maps to [`renderer_core::error::RenderError`] for transport
//! through the IPC layer.

use std::fmt;

/// Errors produced during frame composition.
///
/// Every variant carries:
/// - `message`: human-readable description
/// - `stage`: always `"composition"` for compositor errors
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::error::CompositionError;
///
/// let err = CompositionError::MissingAsset {
///     message: "asset 'img_001' not found".into(),
///     asset_id: "img_001".into(),
/// };
/// assert!(err.to_string().contains("img_001"));
/// ```
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CompositionError {
    /// Required asset not found in the asset store.
    MissingAsset { message: String, asset_id: String },

    /// Layer is invalid (missing pixel data, bad dimensions, etc.).
    InvalidLayer { message: String, layer_index: usize },

    /// Canvas dimensions are invalid (zero width/height or exceeding limits).
    InvalidDimensions {
        message: String,
        width: u32,
        height: u32,
    },

    /// Unsupported or unknown blend mode string.
    InvalidBlendMode { message: String, mode_name: String },

    /// Transform computation or application failed.
    TransformFailure { message: String, layer_index: usize },

    /// Frame index is outside the valid range for the composition.
    FrameOverflow {
        message: String,
        frame_index: u64,
        max_frames: u64,
    },

    /// Internal error — unexpected condition.
    Internal { message: String },
}

impl fmt::Display for CompositionError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::MissingAsset { message, .. } => write!(f, "Missing asset: {message}"),
            Self::InvalidLayer { message, .. } => write!(f, "Invalid layer: {message}"),
            Self::InvalidDimensions { message, .. } => {
                write!(f, "Invalid dimensions: {message}")
            }
            Self::InvalidBlendMode { message, .. } => write!(f, "Invalid blend mode: {message}"),
            Self::TransformFailure { message, .. } => {
                write!(f, "Transform failure: {message}")
            }
            Self::FrameOverflow { message, .. } => write!(f, "Frame overflow: {message}"),
            Self::Internal { message } => write!(f, "Internal error: {message}"),
        }
    }
}

impl std::error::Error for CompositionError {}

impl From<CompositionError> for renderer_core::error::RenderError {
    fn from(err: CompositionError) -> Self {
        renderer_core::error::RenderError::Validation {
            message: err.to_string(),
            stage: "composition".into(),
            path: None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::error::Error as StdError;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn missing_asset_construction() {
        let err = CompositionError::MissingAsset {
            message: "not found".into(),
            asset_id: "img_001".into(),
        };
        assert!(err.to_string().contains("not found"));
        // asset_id is available via pattern matching, not Display
        match &err {
            CompositionError::MissingAsset { asset_id, .. } => {
                assert_eq!(asset_id, "img_001");
            }
            _ => panic!("Expected MissingAsset"),
        }
    }

    #[test]
    fn invalid_layer_construction() {
        let err = CompositionError::InvalidLayer {
            message: "empty pixels".into(),
            layer_index: 3,
        };
        assert_eq!(format!("{err}"), "Invalid layer: empty pixels");
    }

    #[test]
    fn invalid_dimensions_construction() {
        let err = CompositionError::InvalidDimensions {
            message: "zero width".into(),
            width: 0,
            height: 1080,
        };
        assert!(err.to_string().contains("zero width"));
    }

    #[test]
    fn invalid_blend_mode_construction() {
        let err = CompositionError::InvalidBlendMode {
            message: "unknown mode".into(),
            mode_name: "NeonGlow".into(),
        };
        assert!(err.to_string().contains("unknown mode"));
        match &err {
            CompositionError::InvalidBlendMode { mode_name, .. } => {
                assert_eq!(mode_name, "NeonGlow");
            }
            _ => panic!("Expected InvalidBlendMode"),
        }
    }

    #[test]
    fn transform_failure_construction() {
        let err = CompositionError::TransformFailure {
            message: "singular matrix".into(),
            layer_index: 1,
        };
        match &err {
            CompositionError::TransformFailure { layer_index, .. } => {
                assert_eq!(*layer_index, 1);
            }
            _ => panic!("Expected TransformFailure"),
        }
    }

    #[test]
    fn frame_overflow_construction() {
        let err = CompositionError::FrameOverflow {
            message: "frame 300 exceeds max 240".into(),
            frame_index: 300,
            max_frames: 240,
        };
        match &err {
            CompositionError::FrameOverflow {
                frame_index,
                max_frames,
                ..
            } => {
                assert_eq!(*frame_index, 300);
                assert_eq!(*max_frames, 240);
            }
            _ => panic!("Expected FrameOverflow"),
        }
    }

    #[test]
    fn internal_error_construction() {
        let err = CompositionError::Internal {
            message: "unexpected state".into(),
        };
        assert_eq!(format!("{err}"), "Internal error: unexpected state");
    }

    // ------------------------------------------------------------------
    // Error trait tests
    // ------------------------------------------------------------------

    #[test]
    fn error_trait_display() {
        let err = CompositionError::Internal {
            message: "test".into(),
        };
        let display = format!("{}", &err as &dyn StdError);
        assert!(display.contains("test"));
    }

    #[test]
    fn error_trait_debug() {
        let err = CompositionError::MissingAsset {
            message: "debug".into(),
            asset_id: "a".into(),
        };
        let debug = format!("{err:?}");
        assert!(debug.contains("MissingAsset"));
        assert!(debug.contains("debug"));
    }

    #[test]
    fn error_is_std_error() {
        let err = CompositionError::InvalidDimensions {
            message: "bad".into(),
            width: 0,
            height: 0,
        };
        let _: &dyn StdError = &err;
    }

    // ------------------------------------------------------------------
    // From conversion tests
    // ------------------------------------------------------------------

    #[test]
    fn composition_error_to_render_error() {
        let err = CompositionError::MissingAsset {
            message: "gone".into(),
            asset_id: "x".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        assert_eq!(render_err.stage(), "composition");
    }

    #[test]
    fn composition_error_to_render_error_preserves_message() {
        let err = CompositionError::InvalidLayer {
            message: "bad layer".into(),
            layer_index: 0,
        };
        let render_err: renderer_core::error::RenderError = err.into();
        let msg = render_err.to_string();
        assert!(msg.contains("bad layer"));
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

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
}
