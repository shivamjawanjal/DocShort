//! Container format definitions and mux flag mapping.
//!
//! Provides type-safe container selection via [`ContainerFormat`]. Each
//! variant knows its file extension, mux flags, and compatible codecs.
//!
//! This module is standalone — it imports nothing from other encoder
//! modules.

use renderer_core::error::RenderError;

/// Supported container formats for muxing.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ContainerFormat {
    /// MP4 (MPEG-4 Part 14) — most widely supported.
    MP4,
    /// MOV (QuickTime) — Apple ecosystem, ProRes workflows.
    MOV,
    /// WebM — native VP8/VP9 + Opus/Vorbis container.
    WebM,
    /// GIF — animated image format, no audio support.
    GIF,
}

impl ContainerFormat {
    /// Returns the default file extension (with leading dot).
    pub fn extension(&self) -> &'static str {
        match self {
            ContainerFormat::MP4 => ".mp4",
            ContainerFormat::MOV => ".mov",
            ContainerFormat::WebM => ".webm",
            ContainerFormat::GIF => ".gif",
        }
    }

    /// Returns extra FFmpeg mux flags for this container, if any.
    ///
    /// - MP4: `-movflags +faststart` for web streaming.
    /// - MOV: no extra flags.
    /// - WebM: no extra flags.
    /// - GIF: no extra flags (uses filter complex).
    pub fn extra_mux_flags(&self) -> Vec<&'static str> {
        match self {
            ContainerFormat::MP4 => vec!["-movflags", "+faststart"],
            ContainerFormat::MOV => vec![],
            ContainerFormat::WebM => vec![],
            ContainerFormat::GIF => vec![],
        }
    }

    /// Returns whether this container supports audio tracks.
    pub fn supports_audio(&self) -> bool {
        !matches!(self, ContainerFormat::GIF)
    }

    /// Returns the expected MIME type for this container.
    pub fn mime_type(&self) -> &'static str {
        match self {
            ContainerFormat::MP4 => "video/mp4",
            ContainerFormat::MOV => "video/quicktime",
            ContainerFormat::WebM => "video/webm",
            ContainerFormat::GIF => "image/gif",
        }
    }

    /// Returns whether this container is suitable for web streaming.
    pub fn is_web_friendly(&self) -> bool {
        matches!(
            self,
            ContainerFormat::MP4 | ContainerFormat::WebM | ContainerFormat::GIF
        )
    }
}

impl std::fmt::Display for ContainerFormat {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ContainerFormat::MP4 => write!(f, "MP4"),
            ContainerFormat::MOV => write!(f, "MOV"),
            ContainerFormat::WebM => write!(f, "WebM"),
            ContainerFormat::GIF => write!(f, "GIF"),
        }
    }
}

/// Parses a container format name string into a [`ContainerFormat`].
///
/// # Errors
///
/// Returns `RenderError::Validation` if the format is not recognized.
pub fn parse_container_format(name: &str) -> Result<ContainerFormat, RenderError> {
    match name.to_lowercase().as_str() {
        "mp4" => Ok(ContainerFormat::MP4),
        "mov" => Ok(ContainerFormat::MOV),
        "webm" => Ok(ContainerFormat::WebM),
        "gif" => Ok(ContainerFormat::GIF),
        _ => Err(RenderError::Validation {
            message: format!("Unknown container format: {name}"),
            stage: "encode_validate".into(),
            path: None,
        }),
    }
}

/// Infers the container format from a file extension.
///
/// # Errors
///
/// Returns `RenderError::Validation` if the extension is not recognized.
pub fn container_from_extension(path: &str) -> Result<ContainerFormat, RenderError> {
    let ext = std::path::Path::new(path)
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("");
    match ext.to_lowercase().as_str() {
        "mp4" => Ok(ContainerFormat::MP4),
        "mov" => Ok(ContainerFormat::MOV),
        "webm" => Ok(ContainerFormat::WebM),
        "gif" => Ok(ContainerFormat::GIF),
        _ => Err(RenderError::Validation {
            message: format!(
                "Cannot infer container format from extension: '.{ext}'. \
                 Supported: .mp4, .mov, .webm, .gif"
            ),
            stage: "encode_validate".into(),
            path: Some(path.to_string()),
        }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // --- ContainerFormat extension tests ---

    #[test]
    fn mp4_extension() {
        assert_eq!(ContainerFormat::MP4.extension(), ".mp4");
    }

    #[test]
    fn mov_extension() {
        assert_eq!(ContainerFormat::MOV.extension(), ".mov");
    }

    #[test]
    fn webm_extension() {
        assert_eq!(ContainerFormat::WebM.extension(), ".webm");
    }

    #[test]
    fn gif_extension() {
        assert_eq!(ContainerFormat::GIF.extension(), ".gif");
    }

    // --- ContainerFormat feature tests ---

    #[test]
    fn mp4_supports_audio() {
        assert!(ContainerFormat::MP4.supports_audio());
    }

    #[test]
    fn mov_supports_audio() {
        assert!(ContainerFormat::MOV.supports_audio());
    }

    #[test]
    fn webm_supports_audio() {
        assert!(ContainerFormat::WebM.supports_audio());
    }

    #[test]
    fn gif_no_audio() {
        assert!(!ContainerFormat::GIF.supports_audio());
    }

    #[test]
    fn mp4_has_faststart() {
        let flags = ContainerFormat::MP4.extra_mux_flags();
        assert!(flags.contains(&"-movflags"));
        assert!(flags.contains(&"+faststart"));
    }

    #[test]
    fn mov_no_extra_flags() {
        assert!(ContainerFormat::MOV.extra_mux_flags().is_empty());
    }

    #[test]
    fn webm_no_extra_flags() {
        assert!(ContainerFormat::WebM.extra_mux_flags().is_empty());
    }

    #[test]
    fn mime_types() {
        assert_eq!(ContainerFormat::MP4.mime_type(), "video/mp4");
        assert_eq!(ContainerFormat::MOV.mime_type(), "video/quicktime");
        assert_eq!(ContainerFormat::WebM.mime_type(), "video/webm");
        assert_eq!(ContainerFormat::GIF.mime_type(), "image/gif");
    }

    #[test]
    fn web_friendly() {
        assert!(ContainerFormat::MP4.is_web_friendly());
        assert!(!ContainerFormat::MOV.is_web_friendly());
        assert!(ContainerFormat::WebM.is_web_friendly());
        assert!(ContainerFormat::GIF.is_web_friendly());
    }

    // --- parse_container_format tests ---

    #[test]
    fn parse_mp4() {
        assert_eq!(parse_container_format("mp4").unwrap(), ContainerFormat::MP4);
    }

    #[test]
    fn parse_mov() {
        assert_eq!(parse_container_format("mov").unwrap(), ContainerFormat::MOV);
    }

    #[test]
    fn parse_webm() {
        assert_eq!(
            parse_container_format("webm").unwrap(),
            ContainerFormat::WebM
        );
    }

    #[test]
    fn parse_gif() {
        assert_eq!(parse_container_format("gif").unwrap(), ContainerFormat::GIF);
    }

    #[test]
    fn parse_unknown_format_fails() {
        let result = parse_container_format("mkv");
        assert!(result.is_err());
    }

    // --- container_from_extension tests ---

    #[test]
    fn infer_from_mp4() {
        assert_eq!(
            container_from_extension("output.mp4").unwrap(),
            ContainerFormat::MP4
        );
    }

    #[test]
    fn infer_from_mov() {
        assert_eq!(
            container_from_extension("output.MOV").unwrap(),
            ContainerFormat::MOV
        );
    }

    #[test]
    fn infer_from_webm() {
        assert_eq!(
            container_from_extension("clip.webm").unwrap(),
            ContainerFormat::WebM
        );
    }

    #[test]
    fn infer_from_gif() {
        assert_eq!(
            container_from_extension("preview.gif").unwrap(),
            ContainerFormat::GIF
        );
    }

    #[test]
    fn infer_unknown_extension_fails() {
        let result = container_from_extension("video.mkv");
        assert!(result.is_err());
    }

    // --- Display ---

    #[test]
    fn container_format_display() {
        assert_eq!(ContainerFormat::MP4.to_string(), "MP4");
        assert_eq!(ContainerFormat::MOV.to_string(), "MOV");
        assert_eq!(ContainerFormat::WebM.to_string(), "WebM");
        assert_eq!(ContainerFormat::GIF.to_string(), "GIF");
    }

    // --- Architecture compliance ---

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "container.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "container.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "container.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "container.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "container.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "container.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "container.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("container.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "container.rs must not contain FIXME in production code"
        );
    }

    /// Helper: extract production code (before #[cfg(test)]).
    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }
}
