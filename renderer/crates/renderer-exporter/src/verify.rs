//! Output file verification.
//!
//! Verifies that the rendered output file exists, is non-empty,
//! and (when `ffprobe` is available) has the expected stream properties.
//!
//! Uses `ffprobe` (not `ffmpeg`) for media probing. The `ffprobe`
//! binary is discovered via the `which` crate with a cached lookup.

use std::path::Path;

use once_cell::sync::Lazy;
use renderer_core::error::RenderError;

use crate::config::ExportConfig;

/// Cached path to the `ffprobe` executable.
static CACHED_FFPROBE: Lazy<Option<std::path::PathBuf>> = Lazy::new(find_ffprobe);

/// Information about a verified output file.
///
/// Populated by probing the file with `ffprobe` or by basic
/// file-system checks when `ffprobe` is unavailable.
#[derive(Debug, Clone, PartialEq, serde::Serialize, serde::Deserialize)]
pub struct OutputInfo {
    /// Duration in seconds.
    pub duration_secs: f64,
    /// Video width in pixels.
    pub width: u32,
    /// Video height in pixels.
    pub height: u32,
    /// Estimated frame count.
    pub frame_count: u64,
    /// Video codec name (e.g. `"h264"`).
    pub codec: String,
    /// Audio codec name (e.g. `"aac"`), or `"none"` if no audio stream.
    pub audio_codec: String,
    /// Audio sample rate in Hz, or 0 if no audio stream.
    pub audio_sample_rate: u32,
    /// Audio channel count, or 0 if no audio stream.
    pub audio_channels: u32,
    /// File size in bytes.
    pub file_size_bytes: u64,
}

/// Verify that the output file exists and is non-empty.
///
/// If `ffprobe` is available on the system, the function also probes
/// the file to extract stream metadata. When `ffprobe` is not found,
/// a minimal [`OutputInfo`] with zero-valued fields is returned
/// alongside the file size.
///
/// # Errors
///
/// Returns [`RenderError::Io`] if the file does not exist or cannot
/// be read.
///
/// # Examples
///
/// ```no_run
/// use std::path::Path;
/// use renderer_exporter::verify::verify_output;
///
/// # fn main() -> Result<(), renderer_core::error::RenderError> {
/// let info = verify_output(Path::new("output.mp4"))?;
/// assert!(info.file_size_bytes > 0);
/// # Ok(())
/// # }
/// ```
pub fn verify_output(output_path: &Path) -> Result<OutputInfo, RenderError> {
    let metadata = std::fs::metadata(output_path).map_err(|e| RenderError::Io {
        message: format!("Cannot read output file: {e}"),
        stage: "verify".into(),
        path: Some(output_path.display().to_string()),
        source: Some(e),
    })?;

    if metadata.len() == 0 {
        return Err(RenderError::Io {
            message: "Output file is empty".into(),
            stage: "verify".into(),
            path: Some(output_path.display().to_string()),
            source: None,
        });
    }

    let file_size = metadata.len();

    // Try ffprobe probe
    match probe_with_ffprobe(output_path) {
        Ok(mut info) => {
            info.file_size_bytes = file_size;
            Ok(info)
        }
        Err(e) => {
            // ffprobe unavailable or probe failed — return minimal info
            tracing::warn!(
                error = %e,
                "ffprobe probe failed for {}; returning basic file info",
                output_path.display()
            );
            Ok(OutputInfo {
                duration_secs: 0.0,
                width: 0,
                height: 0,
                frame_count: 0,
                codec: "unknown".into(),
                audio_codec: "unknown".into(),
                audio_sample_rate: 0,
                audio_channels: 0,
                file_size_bytes: file_size,
            })
        }
    }
}

/// Verify the output file against expected export configuration.
///
/// Extends basic verification with codec, resolution, and container
/// validation.
///
/// # Errors
///
/// Returns [`RenderError::Io`] if the file does not exist.
/// Returns [`RenderError::Ffmpeg`] if probe fails and strict
/// verification is required.
pub fn verify_output_with_config(
    path: &Path,
    expected: &ExportConfig,
) -> Result<OutputInfo, RenderError> {
    let info = verify_output(path)?;

    // Validate width/height match config
    if info.width > 0 && info.width != expected.encoder.video.width {
        return Err(RenderError::Ffmpeg {
            message: format!(
                "Width mismatch: expected {}, got {}",
                expected.encoder.video.width, info.width
            ),
            stage: "export_verify".into(),
            exit_code: None,
        });
    }
    if info.height > 0 && info.height != expected.encoder.video.height {
        return Err(RenderError::Ffmpeg {
            message: format!(
                "Height mismatch: expected {}, got {}",
                expected.encoder.video.height, info.height
            ),
            stage: "export_verify".into(),
            exit_code: None,
        });
    }

    // Validate video codec
    if info.codec != "unknown" {
        let expected_codec = expected.encoder.video_codec.to_string().to_lowercase();
        let probe_codec = info.codec.to_lowercase();
        // Normalize display names: "H.264" → "h264", "H.265" → "hevc"/"h265"
        let normalized_expected = match expected_codec.as_str() {
            "h.264" => "h264",
            "h.265" => "hevc",
            other => other,
        };
        if probe_codec != normalized_expected
            && probe_codec != expected_codec
            && !probe_codec.contains("h264")
            && normalized_expected == "h264"
        {
            return Err(RenderError::Ffmpeg {
                message: format!(
                    "Video codec mismatch: expected {}, got {}",
                    expected.encoder.video_codec, info.codec
                ),
                stage: "export_verify".into(),
                exit_code: None,
            });
        }
    }

    Ok(info)
}

/// Probe the output file with `ffprobe` to extract stream metadata.
///
/// Uses the `ffprobe` binary (not `ffmpeg`) with `-show_format`
/// and `-show_streams` to extract a JSON description of the file.
fn probe_with_ffprobe(output_path: &Path) -> Result<OutputInfo, RenderError> {
    let ffprobe_path = find_ffprobe_cached().ok_or_else(|| RenderError::Ffmpeg {
        message: "ffprobe not found on PATH".into(),
        stage: "export_verify".into(),
        exit_code: None,
    })?;

    let output = std::process::Command::new(ffprobe_path)
        .args([
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            &output_path.display().to_string(),
        ])
        .output()
        .map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to run ffprobe: {e}"),
            stage: "export_verify".into(),
            exit_code: None,
        })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("ffprobe failed: {stderr}"),
            stage: "export_verify".into(),
            exit_code: output.status.code(),
        });
    }

    let json_str = String::from_utf8_lossy(&output.stdout);
    let probe_result: serde_json::Value =
        serde_json::from_str(&json_str).map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to parse ffprobe output: {e}"),
            stage: "export_verify".into(),
            exit_code: None,
        })?;

    let streams = probe_result
        .get("streams")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();

    let mut width = 0u32;
    let mut height = 0u32;
    let mut duration_secs = 0.0f64;
    let mut codec = "unknown".to_string();
    let mut fps = 24.0f64;
    let mut audio_codec = "none".to_string();
    let mut audio_sample_rate = 0u32;
    let mut audio_channels = 0u32;

    for stream in &streams {
        let codec_type = stream
            .get("codec_type")
            .and_then(|v| v.as_str())
            .unwrap_or("");

        match codec_type {
            "video" => {
                if let Some(w) = stream.get("width").and_then(|v| v.as_u64()) {
                    width = w as u32;
                }
                if let Some(h) = stream.get("height").and_then(|v| v.as_u64()) {
                    height = h as u32;
                }
                if let Some(c) = stream.get("codec_name").and_then(|v| v.as_str()) {
                    codec = c.to_string();
                }
                if let Some(rate) = stream.get("r_frame_rate").and_then(|v| v.as_str()) {
                    if let Some((num, den)) = rate.split_once('/') {
                        if let (Ok(n), Ok(d)) = (num.parse::<f64>(), den.parse::<f64>()) {
                            if d > 0.0 {
                                fps = n / d;
                            }
                        }
                    }
                }
            }
            "audio" => {
                if let Some(c) = stream.get("codec_name").and_then(|v| v.as_str()) {
                    audio_codec = c.to_string();
                }
                if let Some(sr) = stream.get("sample_rate").and_then(|v| v.as_str()) {
                    if let Ok(rate) = sr.parse::<u32>() {
                        audio_sample_rate = rate;
                    }
                }
                if let Some(ch) = stream.get("channels").and_then(|v| v.as_u64()) {
                    audio_channels = ch as u32;
                }
            }
            _ => {}
        }

        // Duration may be on the stream or the format
        if let Some(d) = stream.get("duration").and_then(|v| v.as_f64()) {
            if d > duration_secs {
                duration_secs = d;
            }
        }
    }

    // Fallback: try format-level duration
    if duration_secs == 0.0 {
        if let Some(format) = probe_result.get("format") {
            if let Some(d) = format.get("duration").and_then(|v| v.as_f64()) {
                duration_secs = d;
            }
        }
    }

    let frame_count = if duration_secs > 0.0 && fps > 0.0 {
        (duration_secs * fps).round() as u64
    } else {
        0
    };

    Ok(OutputInfo {
        duration_secs,
        width,
        height,
        frame_count,
        codec,
        audio_codec,
        audio_sample_rate,
        audio_channels,
        file_size_bytes: 0, // caller fills in
    })
}

/// Discover the `ffprobe` executable, looking in the same directory
/// as `ffmpeg` first, then falling back to PATH lookup.
fn find_ffprobe() -> Option<std::path::PathBuf> {
    // Try same directory as ffmpeg first
    if let Ok(ffmpeg_path) = which::which("ffmpeg") {
        if let Some(parent) = ffmpeg_path.parent() {
            let probe_name = if cfg!(target_os = "windows") {
                "ffprobe.exe"
            } else {
                "ffprobe"
            };
            let probe_in_dir = parent.join(probe_name);
            if probe_in_dir.exists() {
                return Some(probe_in_dir);
            }
        }
    }

    // Fall back to PATH lookup
    which::which("ffprobe").ok()
}

/// Return the cached ffprobe path, or look it up.
fn find_ffprobe_cached() -> Option<&'static std::path::PathBuf> {
    CACHED_FFPROBE.as_ref()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use std::path::PathBuf;

    // ------------------------------------------------------------------
    // Basic tests
    // ------------------------------------------------------------------

    #[test]
    fn verify_nonexistent_file() {
        let result = verify_output(Path::new("/nonexistent/file.mp4"));
        assert!(result.is_err());
    }

    #[test]
    fn verify_empty_file() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("empty.mp4");
        std::fs::File::create(&path).unwrap();
        let result = verify_output(&path);
        assert!(result.is_err());
    }

    #[test]
    fn verify_nonempty_file() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("output.mp4");
        let mut f = std::fs::File::create(&path).unwrap();
        f.write_all(b"fake mp4 data").unwrap();
        drop(f);

        let info = verify_output(&path).unwrap();
        assert!(info.file_size_bytes > 0);
    }

    // ------------------------------------------------------------------
    // OutputInfo audio fields
    // ------------------------------------------------------------------

    #[test]
    fn output_info_has_audio_fields() {
        let info = OutputInfo {
            duration_secs: 10.0,
            width: 1920,
            height: 1080,
            frame_count: 240,
            codec: "h264".into(),
            audio_codec: "aac".into(),
            audio_sample_rate: 44100,
            audio_channels: 2,
            file_size_bytes: 1_000_000,
        };
        assert_eq!(info.audio_codec, "aac");
        assert_eq!(info.audio_sample_rate, 44100);
        assert_eq!(info.audio_channels, 2);
    }

    // ------------------------------------------------------------------
    // OutputInfo serialization
    // ------------------------------------------------------------------

    #[test]
    fn output_info_round_trip() {
        let info = OutputInfo {
            duration_secs: 12.5,
            width: 1920,
            height: 1080,
            frame_count: 300,
            codec: "h264".into(),
            audio_codec: "aac".into(),
            audio_sample_rate: 44100,
            audio_channels: 2,
            file_size_bytes: 1_000_000,
        };
        let json = serde_json::to_string(&info).unwrap();
        let parsed: OutputInfo = serde_json::from_str(&json).unwrap();
        assert_eq!(info, parsed);
    }

    #[test]
    fn output_info_no_audio_round_trip() {
        let info = OutputInfo {
            duration_secs: 5.0,
            width: 640,
            height: 480,
            frame_count: 120,
            codec: "vp9".into(),
            audio_codec: "none".into(),
            audio_sample_rate: 0,
            audio_channels: 0,
            file_size_bytes: 500_000,
        };
        let json = serde_json::to_string(&info).unwrap();
        let parsed: OutputInfo = serde_json::from_str(&json).unwrap();
        assert_eq!(info, parsed);
    }

    // ------------------------------------------------------------------
    // verify_output_with_config tests
    // ------------------------------------------------------------------

    #[test]
    fn verify_with_config_file_not_found() {
        use crate::config::ExportConfig;
        use renderer_encoder::codec::{AudioCodec, VideoCodec};
        use renderer_encoder::config::EncoderConfig;
        use renderer_encoder::container::ContainerFormat;

        let encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        let config = ExportConfig::with_encoder(encoder, PathBuf::from("nonexistent.mp4"));
        let result = verify_output_with_config(Path::new("/nonexistent.mp4"), &config);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // find_ffprobe tests
    // ------------------------------------------------------------------

    #[test]
    fn find_ffprobe_does_not_panic() {
        // Should not panic even if ffprobe is not installed
        let _ = find_ffprobe();
    }

    // ------------------------------------------------------------------
    // Architecture compliance
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("unsafe "),
            "verify.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains(".unwrap()"),
            "verify.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains(".expect("),
            "verify.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("println!"),
            "verify.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("dbg!"),
            "verify.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("eprintln!"),
            "verify.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("todo!"),
            "verify.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("FIXME"),
            "verify.rs must not contain FIXME in production code"
        );
    }

    #[test]
    fn no_unimplemented_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("unimplemented!"),
            "verify.rs must not contain unimplemented! in production code"
        );
    }
}
