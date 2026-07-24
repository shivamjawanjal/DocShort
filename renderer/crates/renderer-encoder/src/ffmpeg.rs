//! FFmpeg discovery and process management.
//!
//! Uses the `which` crate to locate the FFmpeg binary on the system PATH,
//! then spawns and manages FFmpeg subprocesses for video/audio encoding
//! and muxing operations.

use std::path::PathBuf;
use std::process::{Command, Stdio};

use renderer_core::error::RenderError;
use tracing::{debug, info};

/// Discovers the FFmpeg binary on the system PATH.
///
/// # Errors
///
/// Returns `RenderError::Ffmpeg` if FFmpeg is not found.
pub fn find_ffmpeg() -> Result<PathBuf, RenderError> {
    match which::which("ffmpeg") {
        Ok(path) => {
            info!(path = %path.display(), "FFmpeg discovered");
            Ok(path)
        }
        Err(_) => Err(RenderError::Ffmpeg {
            message: "FFmpeg not found on PATH".into(),
            stage: "ffmpeg_discovery".into(),
            exit_code: None,
        }),
    }
}

/// Creates a base [`Command`] for FFmpeg with the discovered binary.
///
/// Sets up stdin/stderr/stdout pipes for subprocess communication.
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
        stage: "ffmpeg_exec".into(),
        exit_code: None,
    })?;

    let stderr = String::from_utf8_lossy(&output.stderr).to_string();

    if !output.status.success() {
        let exit_code = output.status.code();
        tracing::error!(
            exit_code = ?exit_code,
            stderr = %stderr,
            "FFmpeg process failed"
        );
        return Err(RenderError::Ffmpeg {
            message: format!(
                "FFmpeg exited with code {:?}: {}",
                exit_code,
                stderr.lines().next().unwrap_or("unknown error")
            ),
            stage: "ffmpeg_exec".into(),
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
        stage: "ffmpeg_verify".into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        return Err(RenderError::Ffmpeg {
            message: "FFmpeg version check failed".into(),
            stage: "ffmpeg_verify".into(),
            exit_code: output.status.code(),
        });
    }

    let version_info = String::from_utf8_lossy(&output.stdout).to_string();
    info!(
        version = %version_info.lines().next().unwrap_or("unknown"),
        "FFmpeg verified"
    );
    Ok(version_info)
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
                assert_eq!(stage, "ffmpeg_discovery");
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
    fn ffmpeg_command_returns_valid_command() {
        let result = ffmpeg_command();
        match result {
            Ok(_cmd) => {}
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert_eq!(stage, "ffmpeg_discovery");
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
}
