//! FFmpeg subprocess discovery and command execution.
//!
//! This module locates the FFmpeg binary, verifies it is functional,
//! and provides utilities for building and executing FFmpeg commands.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code** — every
//!   error path is explicit.
//! - **FFmpeg discovery** uses the `which` crate with a cached result.
//! - **Health check** verifies `ffmpeg -version` returns exit code 0.

use std::path::PathBuf;
use std::process::{Command, Output};

use once_cell::sync::Lazy;
use renderer_core::error::RenderError;
use tracing::{debug, info, warn};

use std::sync::Mutex;

/// Cached path to the FFmpeg binary.
///
/// Populated lazily on first access via [`ffmpeg_path`].
static CACHED_PATH: Lazy<Mutex<Option<PathBuf>>> = Lazy::new(|| Mutex::new(None));

/// Default FFmpeg executable name.
const FFMPEG_BINARY: &str = "ffmpeg";

/// Stage identifier for FFmpeg-related errors.
const STAGE: &str = "ffmpeg";

/// Returns the path to the FFmpeg executable.
///
/// Discovery order:
/// 1. Cached result from a previous call.
/// 2. System PATH via `which`.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if FFmpeg cannot be found.
pub fn ffmpeg_path() -> Result<PathBuf, RenderError> {
    {
        let cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
            message: format!("FFmpeg path lock poisoned: {e}"),
            stage: STAGE.into(),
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
        stage: STAGE.into(),
        exit_code: None,
    })?;

    info!(path = %path.display(), "Discovered FFmpeg");

    let mut cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
        message: format!("FFmpeg path lock poisoned: {e}"),
        stage: STAGE.into(),
    })?;
    *cache = Some(path.clone());

    Ok(path)
}

/// Overrides the cached FFmpeg path.
///
/// Useful for testing or when the user provides an explicit path.
///
/// # Errors
///
/// Returns [`RenderError::Internal`] if the lock is poisoned.
pub fn set_ffmpeg_path(path: PathBuf) -> Result<(), RenderError> {
    let mut cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
        message: format!("FFmpeg path lock poisoned: {e}"),
        stage: STAGE.into(),
    })?;
    info!(path = %path.display(), "Overriding FFmpeg path");
    *cache = Some(path);
    Ok(())
}

/// Resets the cached FFmpeg path, forcing re-discovery on the next call.
///
/// # Errors
///
/// Returns [`RenderError::Internal`] if the lock is poisoned.
pub fn reset_ffmpeg_path() -> Result<(), RenderError> {
    let mut cache = CACHED_PATH.lock().map_err(|e| RenderError::Internal {
        message: format!("FFmpeg path lock poisoned: {e}"),
        stage: STAGE.into(),
    })?;
    *cache = None;
    Ok(())
}

/// Runs `ffmpeg -version` to verify FFmpeg is installed and functional.
///
/// # Returns
///
/// `Ok(())` if the health check passes, `Err` otherwise.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if FFmpeg is not found or
/// the health check fails.
pub fn health_check() -> Result<(), RenderError> {
    let path = ffmpeg_path()?;
    debug!(path = %path.display(), "Running FFmpeg health check");

    let output = Command::new(&path)
        .arg("-version")
        .output()
        .map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to execute FFmpeg health check: {e}"),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    if output.status.success() {
        info!("FFmpeg health check passed");
        Ok(())
    } else {
        let stderr = String::from_utf8_lossy(&output.stderr);
        warn!(stderr = %stderr, "FFmpeg health check failed");
        Err(RenderError::Ffmpeg {
            message: format!("FFmpeg health check failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        })
    }
}

/// Builds a [`Command`] pre-configured with the FFmpeg executable path.
///
/// This is a convenience function that creates a new `Command` for
/// the discovered FFmpeg binary.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if FFmpeg cannot be found.
pub fn ffmpeg_command() -> Result<Command, RenderError> {
    let path = ffmpeg_path()?;
    Ok(Command::new(path))
}

/// Spawns an FFmpeg command and captures its stdout output.
///
/// The command's stderr is also captured for error reporting.
/// The caller is responsible for providing the correct arguments.
///
/// # Arguments
///
/// * `cmd` - A pre-configured FFmpeg `Command`.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if the process fails to start
/// or exits with a non-zero code.
pub fn spawn_and_capture(cmd: &mut Command) -> Result<Vec<u8>, RenderError> {
    let output: Output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if output.status.success() {
        debug!(
            stdout_len = output.stdout.len(),
            "FFmpeg process completed successfully"
        );
        Ok(output.stdout)
    } else {
        let stderr = String::from_utf8_lossy(&output.stderr);
        Err(RenderError::Ffmpeg {
            message: format!("FFmpeg process failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains("unsafe "),
                "ffmpeg.rs line {i}: unsafe in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "ffmpeg.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "ffmpeg.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("ffmpeg.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "ffmpeg.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Unit tests for path management
    // ---------------------------------------------------------------

    #[test]
    fn reset_ffmpeg_path_succeeds() {
        reset_ffmpeg_path().expect("reset should not fail");
    }

    #[test]
    fn set_and_get_ffmpeg_path() {
        let fake = PathBuf::from("/fake/ffmpeg");
        set_ffmpeg_path(fake.clone()).expect("set should not fail");
        let got = ffmpeg_path().expect("get should not fail");
        assert_eq!(got, fake);
        reset_ffmpeg_path().expect("reset should not fail");
    }

    #[test]
    fn cached_path_returns_same_value() {
        let fake = PathBuf::from("/cached/ffmpeg");
        set_ffmpeg_path(fake.clone()).expect("set should not fail");
        let first = ffmpeg_path().expect("first get");
        let second = ffmpeg_path().expect("second get");
        assert_eq!(first, second);
        reset_ffmpeg_path().expect("reset should not fail");
    }

    // ---------------------------------------------------------------
    // Unit tests for ffmpeg_command
    // ---------------------------------------------------------------

    #[test]
    fn ffmpeg_command_uses_cached_path() {
        let fake = PathBuf::from("/cmd/ffmpeg");
        set_ffmpeg_path(fake.clone()).expect("set should not fail");
        let cmd = ffmpeg_command().expect("command should build");
        // We cannot inspect the Command internals directly, but
        // ensuring it does not error is sufficient.
        drop(cmd);
        reset_ffmpeg_path().expect("reset should not fail");
    }
}
