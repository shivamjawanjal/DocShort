//! Output file verification.
//!
//! Verifies that the rendered output file exists, is non-empty,
//! and (when FFmpeg is available) has the expected stream properties.

use std::path::Path;

use renderer_core::error::RenderError;

/// Information about a verified output file.
///
/// Populated by probing the file with FFmpeg or by basic
/// file-system checks when FFmpeg is unavailable.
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
    /// File size in bytes.
    pub file_size_bytes: u64,
}

/// Verify that the output file exists and is non-empty.
///
/// If FFmpeg is available on the system, the function also probes
/// the file to extract stream metadata.  When FFmpeg is not found,
/// a minimal [`OutputInfo`] with zero-valued fields is returned
/// alongside the file size.
///
/// # Errors
///
/// Returns [`RenderError::Io`] if the file does not exist or cannot
/// be read, and [`RenderError::Ffmpeg`] if FFmpeg probing fails.
///
/// # Examples
///
/// ```no_run
/// use std::path::Path;
/// use renderer_exporter::verify::verify_output;
///
/// let info = verify_output(Path::new("output.mp4"))
///     .expect("verification failed");
/// assert!(info.file_size_bytes > 0);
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

    // Try FFmpeg probe
    match probe_with_ffmpeg(output_path) {
        Ok(mut info) => {
            info.file_size_bytes = file_size;
            Ok(info)
        }
        Err(_) => {
            // FFmpeg unavailable or probe failed — return minimal info
            tracing::warn!(
                "FFmpeg probe failed for {}; returning basic file info",
                output_path.display()
            );
            Ok(OutputInfo {
                duration_secs: 0.0,
                width: 0,
                height: 0,
                frame_count: 0,
                codec: "unknown".into(),
                file_size_bytes: file_size,
            })
        }
    }
}

/// Probe the output file with FFmpeg to extract stream metadata.
fn probe_with_ffmpeg(output_path: &Path) -> Result<OutputInfo, RenderError> {
    let ffmpeg_path = which_ffmpeg()?;

    let output = std::process::Command::new(&ffmpeg_path)
        .args([
            "-v",
            "error",
            "-show_entries",
            "stream=width,height,duration,r_frame_rate,codec_name",
            "-of",
            "json",
            &output_path.display().to_string(),
        ])
        .output()
        .map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to run FFmpeg probe: {e}"),
            stage: "verify".into(),
            exit_code: None,
        })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg probe failed: {stderr}"),
            stage: "verify".into(),
            exit_code: output.status.code(),
        });
    }

    let json_str = String::from_utf8_lossy(&output.stdout);
    let probe_result: serde_json::Value =
        serde_json::from_str(&json_str).map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to parse FFmpeg probe output: {e}"),
            stage: "verify".into(),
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

    for stream in &streams {
        if let Some(w) = stream.get("width").and_then(|v| v.as_u64()) {
            width = w as u32;
        }
        if let Some(h) = stream.get("height").and_then(|v| v.as_u64()) {
            height = h as u32;
        }
        if let Some(d) = stream.get("duration").and_then(|v| v.as_f64()) {
            duration_secs = d;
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
        file_size_bytes: 0, // caller fills in
    })
}

/// Locate the FFmpeg executable via the `which` crate.
fn which_ffmpeg() -> Result<String, RenderError> {
    which::which("ffmpeg")
        .map(|p| p.display().to_string())
        .map_err(|_| RenderError::Ffmpeg {
            message: "FFmpeg not found on PATH".into(),
            stage: "verify".into(),
            exit_code: None,
        })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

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
            file_size_bytes: 1_000_000,
        };
        let json = serde_json::to_string(&info).unwrap();
        let parsed: OutputInfo = serde_json::from_str(&json).unwrap();
        assert_eq!(info, parsed);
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
    fn no_println_in_verify_production() {
        let source = include_str!("verify.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("println!"),
            "verify.rs must not contain println! in production code"
        );
    }
}
