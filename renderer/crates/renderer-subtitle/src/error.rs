//! Domain-specific error type for subtitle rendering.
//!
//! [`SubtitleError`] covers all failure modes in the subtitle pipeline.
//! It converts into [`renderer_core::error::RenderError`] at the public API boundary.

use std::fmt;

/// Errors specific to subtitle rendering.
///
/// Each variant represents a distinct failure mode. All variants carry a
/// human-readable `message` for diagnostics. Some carry additional context.
///
/// `SubtitleError` converts into [`renderer_core::error::RenderError`] via
/// the [`From`] implementation, allowing subtitle functions to return
/// `Result<_, SubtitleError>` internally while preserving API compatibility.
#[derive(Debug, Clone)]
pub enum SubtitleError {
    /// Font loading or parsing failed.
    Font {
        /// Human-readable description of the failure.
        message: String,
        /// Path to the font file that failed to load, if available.
        font_path: String,
    },

    /// Caption layout (line breaking, positioning) failed.
    Layout {
        /// Human-readable description of the failure.
        message: String,
    },

    /// Glyph rasterization or rendering failed.
    Render {
        /// Human-readable description of the failure.
        message: String,
    },

    /// Pre-flight validation failed.
    Validation {
        /// Human-readable description of the failure.
        message: String,
    },
}

impl fmt::Display for SubtitleError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Font { message, font_path } => {
                write!(f, "font error for '{font_path}': {message}")
            }
            Self::Layout { message } => write!(f, "layout error: {message}"),
            Self::Render { message } => write!(f, "render error: {message}"),
            Self::Validation { message } => write!(f, "validation error: {message}"),
        }
    }
}

impl std::error::Error for SubtitleError {}

impl From<SubtitleError> for renderer_core::error::RenderError {
    fn from(e: SubtitleError) -> Self {
        match &e {
            SubtitleError::Font { font_path, .. } => renderer_core::error::RenderError::Asset {
                message: e.to_string(),
                stage: "subtitle_font".into(),
                path: Some(font_path.clone()),
            },
            SubtitleError::Validation { .. } => renderer_core::error::RenderError::Validation {
                message: e.to_string(),
                stage: "subtitle".into(),
                path: None,
            },
            SubtitleError::Layout { .. } | SubtitleError::Render { .. } => {
                renderer_core::error::RenderError::Internal {
                    message: e.to_string(),
                    stage: "subtitle".into(),
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn font_error_display() {
        let err = SubtitleError::Font {
            message: "parse failed".into(),
            font_path: "/fonts/test.ttf".into(),
        };
        let msg = err.to_string();
        assert!(msg.contains("/fonts/test.ttf"));
        assert!(msg.contains("parse failed"));
    }

    #[test]
    fn layout_error_display() {
        let err = SubtitleError::Layout {
            message: "line too long".into(),
        };
        assert!(err.to_string().contains("line too long"));
    }

    #[test]
    fn render_error_display() {
        let err = SubtitleError::Render {
            message: "glyph missing".into(),
        };
        assert!(err.to_string().contains("glyph missing"));
    }

    #[test]
    fn validation_error_display() {
        let err = SubtitleError::Validation {
            message: "invalid dpi".into(),
        };
        assert!(err.to_string().contains("invalid dpi"));
    }

    #[test]
    fn subtitle_error_is_std_error() {
        let err = SubtitleError::Font {
            message: "test".into(),
            font_path: "test.ttf".into(),
        };
        let _: &dyn std::error::Error = &err;
    }

    #[test]
    fn conversion_font_to_render_error() {
        let err = SubtitleError::Font {
            message: "load failed".into(),
            font_path: "/bad/font.ttf".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        assert_eq!(render_err.stage(), "subtitle_font");
        assert_eq!(render_err.path(), Some("/bad/font.ttf"));
    }

    #[test]
    fn conversion_validation_to_render_error() {
        let err = SubtitleError::Validation {
            message: "bad dpi".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        assert_eq!(render_err.stage(), "subtitle");
    }

    #[test]
    fn conversion_layout_to_render_error() {
        let err = SubtitleError::Layout {
            message: "overflow".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        assert_eq!(render_err.stage(), "subtitle");
        assert_eq!(
            render_err.variant_name(),
            "internal",
            "Layout maps to Internal"
        );
    }

    #[test]
    fn conversion_render_to_render_error() {
        let err = SubtitleError::Render {
            message: "raster fail".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        assert_eq!(render_err.stage(), "subtitle");
        assert_eq!(
            render_err.variant_name(),
            "internal",
            "Render maps to Internal"
        );
    }

    #[test]
    fn font_error_deterministic() {
        let a = SubtitleError::Font {
            message: "same".into(),
            font_path: "same.ttf".into(),
        };
        let b = SubtitleError::Font {
            message: "same".into(),
            font_path: "same.ttf".into(),
        };
        assert_eq!(a.to_string(), b.to_string());
    }
}
