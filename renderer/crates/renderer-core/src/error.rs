//! Error hierarchy for the rendering engine.
//!
//! All errors produced by the renderer are represented as variants
//! of [`RenderError`]. Each variant carries a human-readable message,
//! a stage identifier, and optional context (path, exit code, source).
//!
//! The error hierarchy maps 1:1 to the Python `RendererProviderError`
//! via the IPC layer — every `RenderError` is serialized to JSON and
//! translated by the Python `RustRendererProvider`.

use std::fmt;

/// The central error type for the rendering engine.
///
/// Every variant carries:
/// - `message`: human-readable description
/// - `stage`: pipeline stage where the error occurred
/// - optional context: path, exit code, or underlying IO error
///
/// # Examples
///
/// ```rust
/// use renderer_core::error::RenderError;
///
/// let err = RenderError::Validation {
///     message: "input_path must be non-empty".into(),
///     stage: "validation".into(),
///     path: Some("input_path".into()),
/// };
/// assert!(err.to_string().contains("input_path must be non-empty"));
/// ```
#[derive(Debug)]
pub enum RenderError {
    /// Validation failure (invalid input, bad AITL structure).
    Validation {
        message: String,
        stage: String,
        path: Option<String>,
    },

    /// Asset error (not found, corrupt, unsupported format).
    Asset {
        message: String,
        stage: String,
        path: Option<String>,
    },

    /// Timeline error (bad time ranges, frame arithmetic).
    Timeline { message: String, stage: String },

    /// Decode error (image, video, audio decoding failure).
    Decode {
        message: String,
        stage: String,
        path: Option<String>,
    },

    /// Encode error (video/audio encoding failure).
    Encode { message: String, stage: String },

    /// IO error (file not found, permission denied, disk full).
    Io {
        message: String,
        stage: String,
        path: Option<String>,
        source: Option<std::io::Error>,
    },

    /// IPC error (stdin/stdout communication failure).
    Ipc { message: String, stage: String },

    /// FFmpeg error (subprocess failure, not found, bad exit code).
    Ffmpeg {
        message: String,
        stage: String,
        exit_code: Option<i32>,
    },

    /// Timeout error (operation exceeded configured duration).
    Timeout { message: String, stage: String },

    /// Internal error (unexpected condition, bug).
    Internal { message: String, stage: String },
}

impl fmt::Display for RenderError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Validation { message, .. } => write!(f, "Validation error: {message}"),
            Self::Asset { message, .. } => write!(f, "Asset error: {message}"),
            Self::Timeline { message, .. } => write!(f, "Timeline error: {message}"),
            Self::Decode { message, .. } => write!(f, "Decode error: {message}"),
            Self::Encode { message, .. } => write!(f, "Encode error: {message}"),
            Self::Io { message, .. } => write!(f, "IO error: {message}"),
            Self::Ipc { message, .. } => write!(f, "IPC error: {message}"),
            Self::Ffmpeg { message, .. } => write!(f, "FFmpeg error: {message}"),
            Self::Timeout { message, .. } => write!(f, "Timeout error: {message}"),
            Self::Internal { message, .. } => write!(f, "Internal error: {message}"),
        }
    }
}

impl std::error::Error for RenderError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Io {
                source: Some(err), ..
            } => Some(err),
            _ => None,
        }
    }
}

impl From<std::io::Error> for RenderError {
    fn from(err: std::io::Error) -> Self {
        Self::Io {
            message: err.to_string(),
            stage: "io".into(),
            path: None,
            source: Some(err),
        }
    }
}

impl RenderError {
    /// Returns the stage identifier for this error.
    pub fn stage(&self) -> &str {
        match self {
            Self::Validation { stage, .. }
            | Self::Asset { stage, .. }
            | Self::Timeline { stage, .. }
            | Self::Decode { stage, .. }
            | Self::Encode { stage, .. }
            | Self::Io { stage, .. }
            | Self::Ipc { stage, .. }
            | Self::Ffmpeg { stage, .. }
            | Self::Timeout { stage, .. }
            | Self::Internal { stage, .. } => stage,
        }
    }

    /// Returns the path associated with this error, if any.
    pub fn path(&self) -> Option<&str> {
        match self {
            Self::Validation { path, .. }
            | Self::Asset { path, .. }
            | Self::Decode { path, .. }
            | Self::Io { path, .. } => path.as_deref(),
            _ => None,
        }
    }

    /// Returns the exit code for process-level errors.
    pub fn exit_code(&self) -> Option<i32> {
        match self {
            Self::Ffmpeg { exit_code, .. } => *exit_code,
            _ => None,
        }
    }

    /// Returns the error variant name as a string.
    pub fn variant_name(&self) -> &'static str {
        match self {
            Self::Validation { .. } => "validation",
            Self::Asset { .. } => "asset",
            Self::Timeline { .. } => "timeline",
            Self::Decode { .. } => "decode",
            Self::Encode { .. } => "encode",
            Self::Io { .. } => "io",
            Self::Ipc { .. } => "ipc",
            Self::Ffmpeg { .. } => "ffmpeg",
            Self::Timeout { .. } => "timeout",
            Self::Internal { .. } => "internal",
        }
    }

    /// Returns the exit code that should be used when this error
    /// causes process termination.
    pub fn process_exit_code(&self) -> i32 {
        match self {
            Self::Validation { .. } => 2,
            Self::Ffmpeg { .. } => 3,
            _ => 1,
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
    fn validation_error_construction() {
        let err = RenderError::Validation {
            message: "bad input".into(),
            stage: "validation".into(),
            path: Some("input_path".into()),
        };
        assert_eq!(err.stage(), "validation");
        assert_eq!(err.path(), Some("input_path"));
        assert_eq!(err.exit_code(), None);
        assert_eq!(err.variant_name(), "validation");
    }

    #[test]
    fn asset_error_construction() {
        let err = RenderError::Asset {
            message: "not found".into(),
            stage: "asset_load".into(),
            path: Some("/img.png".into()),
        };
        assert_eq!(err.stage(), "asset_load");
        assert_eq!(err.path(), Some("/img.png"));
        assert_eq!(err.variant_name(), "asset");
    }

    #[test]
    fn timeline_error_construction() {
        let err = RenderError::Timeline {
            message: "bad range".into(),
            stage: "timeline".into(),
        };
        assert_eq!(err.stage(), "timeline");
        assert_eq!(err.path(), None);
        assert_eq!(err.variant_name(), "timeline");
    }

    #[test]
    fn decode_error_construction() {
        let err = RenderError::Decode {
            message: "corrupt".into(),
            stage: "decode".into(),
            path: Some("/img.png".into()),
        };
        assert_eq!(err.stage(), "decode");
        assert_eq!(err.path(), Some("/img.png"));
        assert_eq!(err.variant_name(), "decode");
    }

    #[test]
    fn encode_error_construction() {
        let err = RenderError::Encode {
            message: "encode failed".into(),
            stage: "encode".into(),
        };
        assert_eq!(err.stage(), "encode");
        assert_eq!(err.path(), None);
        assert_eq!(err.variant_name(), "encode");
    }

    #[test]
    fn io_error_construction() {
        let io_err = std::io::Error::new(std::io::ErrorKind::NotFound, "file missing");
        let err = RenderError::Io {
            message: io_err.to_string(),
            stage: "io".into(),
            path: Some("/file".into()),
            source: Some(io_err),
        };
        assert_eq!(err.stage(), "io");
        assert_eq!(err.path(), Some("/file"));
        assert!(StdError::source(&err).is_some());
        assert_eq!(err.variant_name(), "io");
    }

    #[test]
    fn io_error_from_std() {
        let io_err = std::io::Error::new(std::io::ErrorKind::PermissionDenied, "denied");
        let err: RenderError = io_err.into();
        assert_eq!(err.stage(), "io");
        assert!(StdError::source(&err).is_some());
    }

    #[test]
    fn ipc_error_construction() {
        let err = RenderError::Ipc {
            message: "broken pipe".into(),
            stage: "ipc".into(),
        };
        assert_eq!(err.stage(), "ipc");
        assert_eq!(err.path(), None);
        assert_eq!(err.variant_name(), "ipc");
    }

    #[test]
    fn ffmpeg_error_construction() {
        let err = RenderError::Ffmpeg {
            message: "not found".into(),
            stage: "ffmpeg".into(),
            exit_code: Some(127),
        };
        assert_eq!(err.stage(), "ffmpeg");
        assert_eq!(err.exit_code(), Some(127));
        assert_eq!(err.variant_name(), "ffmpeg");
    }

    #[test]
    fn ffmpeg_error_no_exit_code() {
        let err = RenderError::Ffmpeg {
            message: "timeout".into(),
            stage: "ffmpeg".into(),
            exit_code: None,
        };
        assert_eq!(err.exit_code(), None);
    }

    #[test]
    fn timeout_error_construction() {
        let err = RenderError::Timeout {
            message: "export exceeded 300s".into(),
            stage: "export_finalize".into(),
        };
        assert_eq!(err.stage(), "export_finalize");
        assert_eq!(err.path(), None);
        assert_eq!(err.variant_name(), "timeout");
        assert_eq!(err.exit_code(), None);
        assert_eq!(err.process_exit_code(), 1);
        assert_eq!(err.to_string(), "Timeout error: export exceeded 300s");
    }

    #[test]
    fn internal_error_construction() {
        let err = RenderError::Internal {
            message: "unexpected".into(),
            stage: "internal".into(),
        };
        assert_eq!(err.stage(), "internal");
        assert_eq!(err.path(), None);
        assert_eq!(err.variant_name(), "internal");
    }

    // ------------------------------------------------------------------
    // Display tests
    // ------------------------------------------------------------------

    #[test]
    fn display_validation() {
        let err = RenderError::Validation {
            message: "empty path".into(),
            stage: "v".into(),
            path: None,
        };
        assert_eq!(err.to_string(), "Validation error: empty path");
    }

    #[test]
    fn display_asset() {
        let err = RenderError::Asset {
            message: "missing".into(),
            stage: "a".into(),
            path: None,
        };
        assert_eq!(err.to_string(), "Asset error: missing");
    }

    #[test]
    fn display_timeline() {
        let err = RenderError::Timeline {
            message: "bad".into(),
            stage: "t".into(),
        };
        assert_eq!(err.to_string(), "Timeline error: bad");
    }

    #[test]
    fn display_decode() {
        let err = RenderError::Decode {
            message: "corrupt".into(),
            stage: "d".into(),
            path: None,
        };
        assert_eq!(err.to_string(), "Decode error: corrupt");
    }

    #[test]
    fn display_encode() {
        let err = RenderError::Encode {
            message: "fail".into(),
            stage: "e".into(),
        };
        assert_eq!(err.to_string(), "Encode error: fail");
    }

    #[test]
    fn display_io() {
        let err = RenderError::Io {
            message: "denied".into(),
            stage: "io".into(),
            path: None,
            source: None,
        };
        assert_eq!(err.to_string(), "IO error: denied");
    }

    #[test]
    fn display_ipc() {
        let err = RenderError::Ipc {
            message: "pipe".into(),
            stage: "ipc".into(),
        };
        assert_eq!(err.to_string(), "IPC error: pipe");
    }

    #[test]
    fn display_ffmpeg() {
        let err = RenderError::Ffmpeg {
            message: "crash".into(),
            stage: "f".into(),
            exit_code: None,
        };
        assert_eq!(err.to_string(), "FFmpeg error: crash");
    }

    #[test]
    fn display_internal() {
        let err = RenderError::Internal {
            message: "bug".into(),
            stage: "i".into(),
        };
        assert_eq!(err.to_string(), "Internal error: bug");
    }

    // ------------------------------------------------------------------
    // Exit code tests
    // ------------------------------------------------------------------

    #[test]
    fn process_exit_code_validation() {
        let err = RenderError::Validation {
            message: "x".into(),
            stage: "x".into(),
            path: None,
        };
        assert_eq!(err.process_exit_code(), 2);
    }

    #[test]
    fn process_exit_code_ffmpeg() {
        let err = RenderError::Ffmpeg {
            message: "x".into(),
            stage: "x".into(),
            exit_code: None,
        };
        assert_eq!(err.process_exit_code(), 3);
    }

    #[test]
    fn process_exit_code_other() {
        let err = RenderError::Internal {
            message: "x".into(),
            stage: "x".into(),
        };
        assert_eq!(err.process_exit_code(), 1);
    }

    // ------------------------------------------------------------------
    // Error trait tests
    // ------------------------------------------------------------------

    #[test]
    fn error_trait_display() {
        let err = RenderError::Internal {
            message: "test".into(),
            stage: "s".into(),
        };
        let display = format!("{err}");
        assert!(display.contains("test"));
    }

    #[test]
    fn error_trait_debug() {
        let err = RenderError::Asset {
            message: "debug".into(),
            stage: "s".into(),
            path: None,
        };
        let debug = format!("{err:?}");
        assert!(debug.contains("Asset"));
        assert!(debug.contains("debug"));
    }

    #[test]
    fn io_error_source_chain() {
        let io_err = std::io::Error::other("root cause");
        let err: RenderError = io_err.into();
        let source = StdError::source(&err);
        assert!(source.is_some());
        assert_eq!(source.unwrap().to_string(), "root cause");
    }

    #[test]
    fn non_io_error_no_source() {
        let err = RenderError::Validation {
            message: "x".into(),
            stage: "x".into(),
            path: None,
        };
        assert!(StdError::source(&err).is_none());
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
}
