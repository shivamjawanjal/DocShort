//! Error types for the image asset system.
//!
//! [`ImageError`] covers every failure mode encountered during image
//! validation, decoding, caching, and resizing.  Each variant is
//! intentionally granular so the IPC layer can map it to the correct
//! [`renderer_core::error::RenderError`] variant with full context.

use std::path::PathBuf;

use thiserror::Error;

/// Errors produced by the image asset system.
///
/// # Variants
///
/// | Variant | Meaning |
/// |---------|---------|
/// | `Asset` | File not found or unreadable |
/// | `Decode` | Decoding failed (corrupt / truncated) |
/// | `Validation` | Input violates constraints |
/// | `Io` | OS-level I/O failure |
/// | `UnsupportedFormat` | Format not in the supported set |
/// | `DimensionsOutOfBounds` | Width or height outside the allowed range |
/// | `CorruptedFile` | File opened but content is corrupt |
#[derive(Debug, Error)]
pub enum ImageError {
    /// The image asset was not found or is unreadable.
    #[error("asset error: {message} (path: {path:?})")]
    Asset {
        message: String,
        path: Option<PathBuf>,
    },

    /// Decoding the image bytes failed.
    #[error("decode error: {message} (path: {path:?})")]
    Decode {
        message: String,
        path: Option<PathBuf>,
    },

    /// Input violates a structural constraint.
    #[error("validation error: {message}")]
    Validation { message: String },

    /// An OS I/O error occurred.
    #[error("io error: {message} (path: {path:?})")]
    Io {
        message: String,
        path: Option<PathBuf>,
        source: Option<std::io::Error>,
    },

    /// The file extension or magic bytes indicate an unsupported format.
    #[error("unsupported format: {format} (path: {path:?})")]
    UnsupportedFormat {
        format: String,
        path: Option<PathBuf>,
    },

    /// Image dimensions are outside the allowed range.
    #[error("dimensions out of bounds: {width}x{height} (max {max}x{max})")]
    DimensionsOutOfBounds { width: u32, height: u32, max: u32 },

    /// The file could be opened but its content is corrupt or truncated.
    #[error("corrupted file: {message} (path: {path:?})")]
    CorruptedFile {
        message: String,
        path: Option<PathBuf>,
    },

    /// An unexpected internal error (logic bug).
    #[error("internal error: {message}")]
    Internal { message: String },
}

impl ImageError {
    /// Returns the filesystem path associated with this error, if any.
    pub fn path(&self) -> Option<&PathBuf> {
        match self {
            Self::Asset { path, .. }
            | Self::Decode { path, .. }
            | Self::Io { path, .. }
            | Self::UnsupportedFormat { path, .. }
            | Self::CorruptedFile { path, .. } => path.as_ref(),
            Self::Validation { .. }
            | Self::DimensionsOutOfBounds { .. }
            | Self::Internal { .. } => None,
        }
    }

    /// Returns the error kind as a short identifier string.
    pub fn kind(&self) -> &'static str {
        match self {
            Self::Asset { .. } => "asset",
            Self::Decode { .. } => "decode",
            Self::Validation { .. } => "validation",
            Self::Io { .. } => "io",
            Self::UnsupportedFormat { .. } => "unsupported_format",
            Self::DimensionsOutOfBounds { .. } => "dimensions_out_of_bounds",
            Self::CorruptedFile { .. } => "corrupted_file",
            Self::Internal { .. } => "internal",
        }
    }
}

impl From<std::io::Error> for ImageError {
    fn from(err: std::io::Error) -> Self {
        Self::Io {
            message: err.to_string(),
            path: None,
            source: Some(err),
        }
    }
}

impl From<image::ImageError> for ImageError {
    fn from(err: image::ImageError) -> Self {
        match err {
            image::ImageError::IoError(io) => Self::Io {
                message: io.to_string(),
                path: None,
                source: Some(io),
            },
            image::ImageError::Decoding(dec) => Self::Decode {
                message: dec.to_string(),
                path: None,
            },
            image::ImageError::Limits(lim) => Self::Validation {
                message: lim.to_string(),
            },
            image::ImageError::Unsupported(unsup) => Self::UnsupportedFormat {
                format: unsup.to_string(),
                path: None,
            },
            other => Self::Decode {
                message: other.to_string(),
                path: None,
            },
        }
    }
}

impl From<ImageError> for renderer_core::error::RenderError {
    fn from(err: ImageError) -> Self {
        match err {
            ImageError::Asset { message, path } => Self::Asset {
                message,
                stage: "asset_load".into(),
                path: path.map(|p| p.to_string_lossy().into_owned()),
            },
            ImageError::Decode { message, path } => Self::Decode {
                message,
                stage: "decode".into(),
                path: path.map(|p| p.to_string_lossy().into_owned()),
            },
            ImageError::Validation { message } => Self::Validation {
                message,
                stage: "asset_load".into(),
                path: None,
            },
            ImageError::Io {
                message,
                path,
                source,
            } => Self::Io {
                message,
                stage: "asset_load".into(),
                path: path.map(|p| p.to_string_lossy().into_owned()),
                source,
            },
            ImageError::UnsupportedFormat { format, path } => Self::Asset {
                message: format!("unsupported image format: {format}"),
                stage: "asset_load".into(),
                path: path.map(|p| p.to_string_lossy().into_owned()),
            },
            ImageError::DimensionsOutOfBounds { width, height, max } => Self::Validation {
                message: format!("dimensions {width}x{height} exceed max {max}x{max}"),
                stage: "asset_load".into(),
                path: None,
            },
            ImageError::CorruptedFile { message, path } => Self::Asset {
                message,
                stage: "asset_load".into(),
                path: path.map(|p| p.to_string_lossy().into_owned()),
            },
            ImageError::Internal { message } => Self::Internal {
                message,
                stage: "asset_load".into(),
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn asset_error_construction() {
        let err = ImageError::Asset {
            message: "not found".into(),
            path: Some(PathBuf::from("/img.png")),
        };
        assert_eq!(err.kind(), "asset");
        assert_eq!(err.path(), Some(&PathBuf::from("/img.png")));
        assert!(err.to_string().contains("not found"));
    }

    #[test]
    fn decode_error_construction() {
        let err = ImageError::Decode {
            message: "corrupt header".into(),
            path: Some(PathBuf::from("/img.png")),
        };
        assert_eq!(err.kind(), "decode");
        assert!(err.to_string().contains("corrupt header"));
    }

    #[test]
    fn validation_error_construction() {
        let err = ImageError::Validation {
            message: "empty file".into(),
        };
        assert_eq!(err.kind(), "validation");
        assert!(err.path().is_none());
    }

    #[test]
    fn io_error_construction() {
        let err = ImageError::Io {
            message: "permission denied".into(),
            path: Some(PathBuf::from("/img.png")),
            source: None,
        };
        assert_eq!(err.kind(), "io");
        assert!(err.to_string().contains("permission denied"));
    }

    #[test]
    fn unsupported_format_error_construction() {
        let err = ImageError::UnsupportedFormat {
            format: "gif".into(),
            path: Some(PathBuf::from("/anim.gif")),
        };
        assert_eq!(err.kind(), "unsupported_format");
        assert!(err.to_string().contains("gif"));
    }

    #[test]
    fn dimensions_out_of_bounds_error_construction() {
        let err = ImageError::DimensionsOutOfBounds {
            width: 20000,
            height: 15000,
            max: 10000,
        };
        assert_eq!(err.kind(), "dimensions_out_of_bounds");
        assert!(err.to_string().contains("20000x15000"));
        assert!(err.path().is_none());
    }

    #[test]
    fn corrupted_file_error_construction() {
        let err = ImageError::CorruptedFile {
            message: "truncated data".into(),
            path: Some(PathBuf::from("/bad.png")),
        };
        assert_eq!(err.kind(), "corrupted_file");
        assert!(err.path().is_some());
    }

    // ------------------------------------------------------------------
    // Conversion tests
    // ------------------------------------------------------------------

    #[test]
    fn from_io_error() {
        let io_err = std::io::Error::new(std::io::ErrorKind::NotFound, "gone");
        let err: ImageError = io_err.into();
        assert_eq!(err.kind(), "io");
    }

    #[test]
    fn from_image_decode_error() {
        let err = image::ImageError::Decoding(image::error::DecodingError::from_format_hint(
            image::error::ImageFormatHint::Exact(image::ImageFormat::Png),
        ));
        let img_err: ImageError = err.into();
        assert_eq!(img_err.kind(), "decode");
    }

    #[test]
    fn from_image_unsupported_error() {
        let err =
            image::ImageError::Unsupported(image::error::UnsupportedError::from_format_and_kind(
                image::error::ImageFormatHint::Exact(image::ImageFormat::Gif),
                image::error::UnsupportedErrorKind::GenericFeature("not supported".into()),
            ));
        let img_err: ImageError = err.into();
        assert_eq!(img_err.kind(), "unsupported_format");
    }

    #[test]
    fn from_image_limits_error() {
        let err = image::ImageError::Limits(image::error::LimitError::from_kind(
            image::error::LimitErrorKind::DimensionError,
        ));
        let img_err: ImageError = err.into();
        assert_eq!(img_err.kind(), "validation");
    }

    // ------------------------------------------------------------------
    // RenderError conversion tests
    // ------------------------------------------------------------------

    #[test]
    fn asset_error_to_render_error() {
        let err = ImageError::Asset {
            message: "missing".into(),
            path: Some(PathBuf::from("/a.png")),
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "asset_load");
        assert_eq!(re.path(), Some("/a.png"));
    }

    #[test]
    fn decode_error_to_render_error() {
        let err = ImageError::Decode {
            message: "bad".into(),
            path: Some(PathBuf::from("/a.png")),
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "decode");
    }

    #[test]
    fn validation_error_to_render_error() {
        let err = ImageError::Validation {
            message: "bad input".into(),
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "asset_load");
        assert_eq!(re.process_exit_code(), 2);
    }

    #[test]
    fn io_error_to_render_error() {
        let err = ImageError::Io {
            message: "denied".into(),
            path: Some(PathBuf::from("/f")),
            source: None,
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "asset_load");
    }

    #[test]
    fn io_error_with_source_to_render_error() {
        let io_err = std::io::Error::other("root cause");
        let err = ImageError::Io {
            message: "io fail".into(),
            path: None,
            source: Some(io_err),
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "asset_load");
        assert!(std::error::Error::source(&re).is_some());
    }

    #[test]
    fn unsupported_format_to_render_error() {
        let err = ImageError::UnsupportedFormat {
            format: "gif".into(),
            path: Some(PathBuf::from("/a.gif")),
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "asset_load");
        assert!(re.to_string().contains("gif"));
    }

    #[test]
    fn dimensions_out_of_bounds_to_render_error() {
        let err = ImageError::DimensionsOutOfBounds {
            width: 99999,
            height: 99999,
            max: 10000,
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.process_exit_code(), 2);
    }

    #[test]
    fn corrupted_file_to_render_error() {
        let err = ImageError::CorruptedFile {
            message: "truncated".into(),
            path: Some(PathBuf::from("/a.png")),
        };
        let re: renderer_core::error::RenderError = err.into();
        assert_eq!(re.stage(), "asset_load");
    }

    // ------------------------------------------------------------------
    // Display tests
    // ------------------------------------------------------------------

    #[test]
    fn display_asset() {
        let err = ImageError::Asset {
            message: "gone".into(),
            path: None,
        };
        assert!(err.to_string().contains("gone"));
    }

    #[test]
    fn display_decode() {
        let err = ImageError::Decode {
            message: "bad".into(),
            path: None,
        };
        assert!(err.to_string().contains("bad"));
    }

    #[test]
    fn display_validation() {
        let err = ImageError::Validation {
            message: "invalid".into(),
        };
        assert!(err.to_string().contains("invalid"));
    }

    #[test]
    fn display_io() {
        let err = ImageError::Io {
            message: "fail".into(),
            path: None,
            source: None,
        };
        assert!(err.to_string().contains("fail"));
    }

    #[test]
    fn display_unsupported() {
        let err = ImageError::UnsupportedFormat {
            format: "svg".into(),
            path: None,
        };
        assert!(err.to_string().contains("svg"));
    }

    #[test]
    fn display_dimensions() {
        let err = ImageError::DimensionsOutOfBounds {
            width: 500,
            height: 600,
            max: 100,
        };
        assert!(err.to_string().contains("500x600"));
    }

    #[test]
    fn display_corrupted() {
        let err = ImageError::CorruptedFile {
            message: "trunc".into(),
            path: None,
        };
        assert!(err.to_string().contains("trunc"));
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
            if trimmed.starts_with("//") || trimmed.starts_with("#[") || trimmed.is_empty() {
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
            "error.rs must not contain println!"
        );
    }
}
