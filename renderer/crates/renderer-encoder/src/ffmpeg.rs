//! FFmpeg discovery, caching, and process management.
//!
//! Uses the `which` crate to locate the FFmpeg binary on the system PATH,
//! caches the result for the process lifetime, and provides utilities for
//! building and executing FFmpeg subprocesses.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code** — every error path
//!   is explicit via [`RenderError`].
//! - **FFmpeg discovery** uses the `which` crate with a cached result via
//!   [`once_cell::sync::Lazy`].
//! - **All subprocess spawning** flows through this module. No other module
//!   calls [`Command::new("ffmpeg")]` directly.

use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Mutex;

use once_cell::sync::Lazy;
use renderer_core::error::RenderError;
use tracing::{debug, info};

/// Stage identifier for ffprobe errors.
const STAGE_PROBE: &str = "encode_output_validate";

/// Default FFmpeg executable name.
const FFMPEG_BINARY: &str = "ffmpeg";

/// Stage identifier for FFmpeg discovery errors.
const STAGE_DISCOVERY: &str = "ffmpeg_discovery";

/// Stage identifier for FFmpeg execution errors.
const STAGE_EXEC: &str = "ffmpeg_exec";

/// Stage identifier for FFmpeg verification errors.
const STAGE_VERIFY: &str = "ffmpeg_verify";

/// Cached path to the FFmpeg binary.
///
/// Populated lazily on first access via [`find_ffmpeg`]. Thread-safe via
/// `Mutex`. The cache is process-scoped and never cleared during normal
/// operation.
static CACHED_PATH: Lazy<Mutex<Option<PathBuf>>> = Lazy::new(|| Mutex::new(None));

/// Discovers the FFmpeg binary on the system PATH.
///
/// Uses a process-wide cache to avoid repeated `which` lookups.
/// On first call, searches PATH via the `which` crate and caches the
/// result. Subsequent calls return the cached path immediately.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if FFmpeg is not found on PATH.
pub fn find_ffmpeg() -> Result<PathBuf, RenderError> {
    {
        let cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
            message: format!("FFmpeg path lock poisoned: {e}"),
            stage: STAGE_DISCOVERY.into(),
        })?;
        if let Some(ref path) = *cache {
            debug!(path = %path.display(), "Using cached FFmpeg path");
            return Ok(path.clone());
        }
    }

    let path = which::which(FFMPEG_BINARY).map_err(|_| RenderError::Ffmpeg {
        message: format!(
            "{FFMPEG_BINARY} not found on system PATH. \
             Install FFmpeg and ensure it is accessible."
        ),
        stage: STAGE_DISCOVERY.into(),
        exit_code: None,
    })?;

    info!(path = %path.display(), "Discovered FFmpeg");

    let mut cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
        message: format!("FFmpeg path lock poisoned: {e}"),
        stage: STAGE_DISCOVERY.into(),
    })?;
    *cache = Some(path.clone());

    Ok(path)
}

/// Overrides the cached FFmpeg path.
///
/// Useful for testing or when the caller has an explicit path to the
/// FFmpeg binary.
///
/// # Errors
///
/// Returns `RenderError::Internal` if the cache lock is poisoned.
pub fn set_ffmpeg_path(path: PathBuf) -> Result<(), RenderError> {
    let mut cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
        message: format!("FFmpeg path lock poisoned: {e}"),
        stage: STAGE_DISCOVERY.into(),
    })?;
    info!(path = %path.display(), "Overriding FFmpeg path");
    *cache = Some(path);
    Ok(())
}

/// Resets the cached FFmpeg path, forcing re-discovery on the next call.
///
/// Primarily used in tests to ensure isolation between test cases.
///
/// # Errors
///
/// Returns `RenderError::Internal` if the cache lock is poisoned.
pub fn reset_ffmpeg_path() -> Result<(), RenderError> {
    let mut cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
        message: format!("FFmpeg path lock poisoned: {e}"),
        stage: STAGE_DISCOVERY.into(),
    })?;
    *cache = None;
    Ok(())
}

/// Creates a base [`Command`] for FFmpeg with the discovered binary.
///
/// Sets up stdin/stderr/stdout pipes for subprocess communication.
/// Uses the cached FFmpeg path to avoid redundant PATH lookups.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if FFmpeg binary cannot be located.
pub fn ffmpeg_command() -> Result<Command, RenderError> {
    let path = find_ffmpeg()?;
    debug!(path = %path.display(), "Creating FFmpeg command");
    let mut cmd = Command::new(path);
    cmd.stdin(Stdio::piped())
        .stderr(Stdio::piped())
        .stdout(Stdio::piped());
    Ok(cmd)
}

/// Executes an FFmpeg command and returns stderr diagnostics.
///
/// Waits for the process to complete, then checks the exit status.
/// On failure, reads stderr for diagnostic information.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if the process fails or exits with non-zero.
pub fn execute_ffmpeg(cmd: &mut Command) -> Result<String, RenderError> {
    debug!("Executing FFmpeg command");
    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to execute FFmpeg: {e}"),
        stage: STAGE_EXEC.into(),
        exit_code: None,
    })?;

    let stderr = String::from_utf8_lossy(&output.stderr).to_string();

    if !output.status.success() {
        let exit_code = output.status.code();
        let first_error = stderr.lines().next().unwrap_or("unknown error");
        tracing::error!(
            exit_code = ?exit_code,
            stderr = %stderr,
            "FFmpeg process failed"
        );
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg exited with code {exit_code:?}: {first_error}"),
            stage: STAGE_EXEC.into(),
            exit_code,
        });
    }

    info!("FFmpeg process completed successfully");
    Ok(stderr)
}

/// Verifies FFmpeg is available and functional by running `ffmpeg -version`.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if FFmpeg is not found or returns an error.
pub fn verify_ffmpeg() -> Result<String, RenderError> {
    let mut cmd = ffmpeg_command()?;
    cmd.arg("-version");
    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to run FFmpeg version check: {e}"),
        stage: STAGE_VERIFY.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        return Err(RenderError::Ffmpeg {
            message: "FFmpeg version check failed".into(),
            stage: STAGE_VERIFY.into(),
            exit_code: output.status.code(),
        });
    }

    let version_info = String::from_utf8_lossy(&output.stdout).to_string();
    let first_line = version_info.lines().next().unwrap_or("unknown");
    info!(version = %first_line, "FFmpeg verified");
    Ok(version_info)
}

/// Result of probing a media file with `ffprobe`.
///
/// Contains the parsed metadata from `ffprobe -print_format json -show_format -show_streams`.
#[derive(Debug, Clone, Default)]
pub struct ProbeResult {
    /// Video stream codec name (e.g., "h264", "hevc", "vp9", "av1").
    pub video_codec: Option<String>,
    /// Audio stream codec name (e.g., "aac", "opus").
    pub audio_codec: Option<String>,
    /// Video dimensions (width, height).
    pub dimensions: Option<(u32, u32)>,
    /// Duration in seconds.
    pub duration_secs: Option<f64>,
    /// File size in bytes.
    pub file_size: Option<u64>,
}

/// Probes a media file with `ffprobe` and returns parsed metadata.
///
/// Runs `ffprobe -v quiet -print_format json -show_format -show_streams`
/// on the given file and parses the JSON output into a [`ProbeResult`].
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if `ffprobe` fails or the output
/// cannot be parsed.
/// Returns `RenderError::Io` if `ffprobe` cannot be found.
pub fn probe_file(path: &Path) -> Result<ProbeResult, RenderError> {
    let path_str = path.to_str().ok_or_else(|| RenderError::Validation {
        message: format!("Probe path is not valid UTF-8: {}", path.display()),
        stage: STAGE_PROBE.into(),
        path: Some(path.display().to_string()),
    })?;

    debug!(path = path_str, "Probing media file with ffprobe");

    // Find ffprobe binary (usually alongside ffmpeg)
    let ffprobe_path = find_ffprobe()?;

    let output = Command::new(&ffprobe_path)
        .args([
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            path_str,
        ])
        .output()
        .map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to execute ffprobe: {e}"),
            stage: STAGE_PROBE.into(),
            exit_code: None,
        })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("ffprobe failed for {}: {}", path_str, stderr),
            stage: STAGE_PROBE.into(),
            exit_code: output.status.code(),
        });
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_probe_output(&stdout)
}

/// Discovers the ffprobe binary on the system PATH.
///
/// First checks the same directory as the cached FFmpeg binary, then
/// falls back to a PATH lookup.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if ffprobe cannot be found.
fn find_ffprobe() -> Result<PathBuf, RenderError> {
    // Try the same directory as ffmpeg first
    if let Ok(ffmpeg_path) = find_ffmpeg() {
        if let Some(parent) = ffmpeg_path.parent() {
            #[cfg(target_os = "windows")]
            let ffprobe_in_dir = parent.join("ffprobe.exe");
            #[cfg(not(target_os = "windows"))]
            let ffprobe_in_dir = parent.join("ffprobe");
            if ffprobe_in_dir.exists() {
                return Ok(ffprobe_in_dir);
            }
        }
    }

    // Fall back to PATH lookup
    which::which("ffprobe").map_err(|_| RenderError::Ffmpeg {
        message: "ffprobe not found. Install FFmpeg (includes ffprobe) and add to PATH.".into(),
        stage: STAGE_PROBE.into(),
        exit_code: None,
    })
}

/// Parses the JSON output from `ffprobe` into a [`ProbeResult`].
///
/// Handles missing fields gracefully — partial probe results are valid
/// if the file is readable.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if the JSON cannot be parsed.
fn parse_probe_output(json: &str) -> Result<ProbeResult, RenderError> {
    let parsed: serde_json::Value =
        serde_json::from_str(json).map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to parse ffprobe JSON output: {e}"),
            stage: STAGE_PROBE.into(),
            exit_code: None,
        })?;

    let mut result = ProbeResult::default();

    // Parse streams
    if let Some(streams) = parsed.get("streams").and_then(|s| s.as_array()) {
        for stream in streams {
            let codec_type = stream
                .get("codec_type")
                .and_then(|v| v.as_str())
                .unwrap_or("");

            match codec_type {
                "video" if result.video_codec.is_none() => {
                    result.video_codec = stream
                        .get("codec_name")
                        .and_then(|v| v.as_str())
                        .map(|s| s.to_string());
                    // ffprobe may return width/height as integers or strings
                    let width = stream.get("width").and_then(|v| {
                        v.as_u64()
                            .or_else(|| v.as_str().and_then(|s| s.parse().ok()))
                    });
                    let height = stream.get("height").and_then(|v| {
                        v.as_u64()
                            .or_else(|| v.as_str().and_then(|s| s.parse().ok()))
                    });
                    if let (Some(w), Some(h)) = (width, height) {
                        result.dimensions = Some((w as u32, h as u32));
                    }
                }
                "audio" if result.audio_codec.is_none() => {
                    result.audio_codec = stream
                        .get("codec_name")
                        .and_then(|v| v.as_str())
                        .map(|s| s.to_string());
                }
                _ => {}
            }
        }
    }

    // Parse format
    if let Some(format) = parsed.get("format") {
        // ffprobe may return duration as string or number
        result.duration_secs = format.get("duration").and_then(|v| {
            v.as_f64()
                .or_else(|| v.as_str().and_then(|s| s.parse().ok()))
        });
        // ffprobe may return size as string or number
        result.file_size = format.get("size").and_then(|v| {
            v.as_u64()
                .or_else(|| v.as_str().and_then(|s| s.parse().ok()))
        });
    }

    debug!(
        video_codec = ?result.video_codec,
        audio_codec = ?result.audio_codec,
        dimensions = ?result.dimensions,
        duration = ?result.duration_secs,
        "Probe result parsed"
    );

    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn find_ffmpeg_returns_path_or_error() {
        let result = find_ffmpeg();
        match result {
            Ok(path) => {
                assert!(path.to_str().is_some());
            }
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert_eq!(stage, STAGE_DISCOVERY);
            }
            Err(other) => panic!("Unexpected error variant: {other:?}"),
        }
    }

    #[test]
    fn find_ffmpeg_consistent_results() {
        let r1 = find_ffmpeg();
        let r2 = find_ffmpeg();
        match (&r1, &r2) {
            (Ok(p1), Ok(p2)) => assert_eq!(p1, p2),
            (Err(_), Err(_)) => {}
            _ => panic!("Inconsistent FFmpeg discovery results"),
        }
    }

    #[test]
    fn find_ffmpeg_uses_cache() {
        // First call populates cache; second call should hit cache path
        let r1 = find_ffmpeg();
        let r2 = find_ffmpeg();
        match (&r1, &r2) {
            (Ok(p1), Ok(p2)) => assert_eq!(p1, p2),
            (Err(_), Err(_)) => {}
            _ => panic!("Cache inconsistency"),
        }
    }

    #[test]
    fn ffmpeg_command_returns_valid_command() {
        let result = ffmpeg_command();
        match result {
            Ok(_cmd) => {}
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert_eq!(stage, STAGE_DISCOVERY);
            }
            Err(other) => panic!("Unexpected error: {other:?}"),
        }
    }

    #[test]
    fn verify_ffmpeg_returns_version_or_error() {
        let result = verify_ffmpeg();
        match result {
            Ok(version) => {
                assert!(version.contains("ffmpeg") || version.contains("FFmpeg"));
            }
            Err(RenderError::Ffmpeg { .. }) => {}
            Err(other) => panic!("Unexpected error: {other:?}"),
        }
    }

    #[test]
    fn reset_ffmpeg_path_forces_rediscovery() {
        // Save current cached state
        let _ = reset_ffmpeg_path();
        // After reset, next find_ffmpeg should do a fresh lookup
        let result = find_ffmpeg();
        match result {
            Ok(path) => assert!(path.to_str().is_some()),
            Err(RenderError::Ffmpeg { .. }) => {}
            Err(other) => panic!("Unexpected error: {other:?}"),
        }
    }

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "ffmpeg.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "ffmpeg.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "ffmpeg.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains("println!"),
                "ffmpeg.rs line {}: println! in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains("dbg!"),
                "ffmpeg.rs line {}: dbg! in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains("eprintln!"),
                "ffmpeg.rs line {}: eprintln! in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    // --- Probe tests ---

    #[test]
    fn parse_probe_output_h264_aac() {
        let json = r#"{
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": "1920",
                    "height": "1080"
                },
                {
                    "codec_type": "audio",
                    "codec_name": "aac"
                }
            ],
            "format": {
                "duration": "5.000000",
                "size": "1024000"
            }
        }"#;
        let result = parse_probe_output(json).unwrap();
        assert_eq!(result.video_codec.as_deref(), Some("h264"));
        assert_eq!(result.audio_codec.as_deref(), Some("aac"));
        assert_eq!(result.dimensions, Some((1920, 1080)));
        assert!((result.duration_secs.unwrap() - 5.0).abs() < 0.001);
        assert_eq!(result.file_size, Some(1_024_000));
    }

    #[test]
    fn parse_probe_output_vp9_opus() {
        let json = r#"{
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "vp9",
                    "width": "1280",
                    "height": "720"
                },
                {
                    "codec_type": "audio",
                    "codec_name": "opus"
                }
            ],
            "format": {
                "duration": "10.500000",
                "size": "2048000"
            }
        }"#;
        let result = parse_probe_output(json).unwrap();
        assert_eq!(result.video_codec.as_deref(), Some("vp9"));
        assert_eq!(result.audio_codec.as_deref(), Some("opus"));
        assert_eq!(result.dimensions, Some((1280, 720)));
    }

    #[test]
    fn parse_probe_output_video_only() {
        let json = r#"{
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": "320",
                    "height": "240"
                }
            ],
            "format": {
                "duration": "1.000000",
                "size": "50000"
            }
        }"#;
        let result = parse_probe_output(json).unwrap();
        assert_eq!(result.video_codec.as_deref(), Some("h264"));
        assert!(result.audio_codec.is_none());
    }

    #[test]
    fn parse_probe_output_empty() {
        let json = r#"{
            "streams": [],
            "format": {}
        }"#;
        let result = parse_probe_output(json).unwrap();
        assert!(result.video_codec.is_none());
        assert!(result.audio_codec.is_none());
        assert!(result.dimensions.is_none());
        assert!(result.duration_secs.is_none());
    }

    #[test]
    fn parse_probe_output_invalid_json() {
        let result = parse_probe_output("not json at all");
        assert!(result.is_err());
    }

    #[test]
    fn parse_probe_output_av1() {
        let json = r#"{
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "av1",
                    "width": "3840",
                    "height": "2160"
                }
            ],
            "format": {
                "duration": "2.500000",
                "size": "4096000"
            }
        }"#;
        let result = parse_probe_output(json).unwrap();
        assert_eq!(result.video_codec.as_deref(), Some("av1"));
        assert_eq!(result.dimensions, Some((3840, 2160)));
    }

    #[test]
    fn probe_result_default() {
        let result = ProbeResult::default();
        assert!(result.video_codec.is_none());
        assert!(result.audio_codec.is_none());
        assert!(result.dimensions.is_none());
        assert!(result.duration_secs.is_none());
        assert!(result.file_size.is_none());
    }
}
