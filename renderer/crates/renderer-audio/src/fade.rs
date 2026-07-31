//! Audio fade in/out via external FFmpeg subprocess.
//!
//! This module provides the [`fade_audio`] function which applies
//! fade-in and/or fade-out to an audio file using FFmpeg's `afade` filter.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - Stateless, deterministic output
//!
//! # Strategy
//!
//! Uses FFmpeg's `afade` filter to apply fade-in and/or fade-out.
//! The input is probed to determine its duration, which is used to
//! calculate the fade-out start time and handle edge cases like
//! overlapping fades.

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::{AudioMetadata, FadeSpec};

/// Stage identifier for fade errors.
const STAGE: &str = "audio_fade";

/// Applies fade-in and/or fade-out to an audio file.
///
/// Uses FFmpeg's `afade` filter to apply fade effects.
/// The input file is probed to determine its duration for
/// calculating fade-out timing.
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `spec` - Fade specification (fade-in and fade-out durations).
/// * `output_path` - Path for the faded output file.
///
/// # Edge Cases
///
/// - **Fade longer than clip**: Fade duration is clamped to the clip duration.
/// - **Overlapping fades**: If `fade_in + fade_out > duration`, both are
///   reduced proportionally to fit within the clip.
/// - **Zero duration**: No fade applied (no-op, file is copied).
/// - **Invalid values**: Returns `Validation` error.
///
/// # Errors
///
/// Returns [`RenderError::Asset`] if the input file does not exist,
/// [`RenderError::Validation`] if fade parameters are invalid,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn fade_audio(
    input_path: &Path,
    spec: &FadeSpec,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    if !input_path.exists() {
        return Err(RenderError::Asset {
            message: format!("Audio file not found: {}", input_path.display()),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    // Validate spec parameters
    if !spec.fade_in_secs.is_finite() {
        return Err(RenderError::Validation {
            message: format!("fade_in_secs must be finite, got {}", spec.fade_in_secs),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    if !spec.fade_out_secs.is_finite() {
        return Err(RenderError::Validation {
            message: format!("fade_out_secs must be finite, got {}", spec.fade_out_secs),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    if spec.fade_in_secs < 0.0 {
        return Err(RenderError::Validation {
            message: format!(
                "fade_in_secs must be non-negative, got {}",
                spec.fade_in_secs
            ),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    if spec.fade_out_secs < 0.0 {
        return Err(RenderError::Validation {
            message: format!(
                "fade_out_secs must be non-negative, got {}",
                spec.fade_out_secs
            ),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    // No-op: if both are zero, copy the file
    if spec.fade_in_secs <= 0.0 && spec.fade_out_secs <= 0.0 {
        debug!(
            input = %input_path.display(),
            "No fade requested, copying file"
        );
        let mut cmd = crate::ffmpeg::ffmpeg_command()?;
        cmd.arg("-y")
            .arg("-i")
            .arg(input_path)
            .arg("-c")
            .arg("copy")
            .arg(output_path);

        let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to spawn FFmpeg copy process: {e}"),
            stage: STAGE.into(),
            exit_code: None,
        })?;

        if !output.status.success() {
            let stderr = String::from_utf8_lossy(&output.stderr);
            return Err(RenderError::Ffmpeg {
                message: format!("FFmpeg copy failed: {stderr}"),
                stage: STAGE.into(),
                exit_code: output.status.code(),
            });
        }

        return crate::probe::probe_audio(output_path);
    }

    // Probe input to get duration
    let metadata = crate::probe::probe_audio(input_path)?;
    let duration = metadata.duration_secs;

    if duration <= 0.0 {
        return Err(RenderError::Validation {
            message: format!("Input audio has non-positive duration: {duration}"),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    // Calculate effective fade durations, handling overlaps
    let mut fade_in = spec.fade_in_secs;
    let mut fade_out = spec.fade_out_secs;

    // Clamp individual fades to duration
    fade_in = fade_in.min(duration);
    fade_out = fade_out.min(duration);

    // Handle overlapping fades: reduce proportionally
    if fade_in + fade_out > duration {
        let total = fade_in + fade_out;
        fade_in = fade_in * duration / total;
        fade_out = fade_out * duration / total;
    }

    debug!(
        input = %input_path.display(),
        duration,
        fade_in,
        fade_out,
        output = %output_path.display(),
        "Applying fade"
    );

    // Build afade filter chain
    let mut filters: Vec<String> = Vec::new();

    if fade_in > 0.0 {
        filters.push(format!("afade=t=in:st=0:d={fade_in:.6}"));
    }

    if fade_out > 0.0 {
        let fade_out_start = duration - fade_out;
        filters.push(format!(
            "afade=t=out:st={fade_out_start:.6}:d={fade_out:.6}"
        ));
    }

    let filter = filters.join(",");

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y")
        .arg("-i")
        .arg(input_path)
        .arg("-af")
        .arg(&filter)
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg fade process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg fade failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let out_metadata = crate::probe::probe_audio(output_path)?;

    info!(
        input = %input_path.display(),
        output = %output_path.display(),
        duration,
        fade_in = spec.fade_in_secs,
        fade_out = spec.fade_out_secs,
        actual_duration = out_metadata.duration_secs,
        "Fade applied"
    );
    Ok(out_metadata)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("fade.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "fade.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("fade.rs");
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
                "fade.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("fade.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "fade.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("fade.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "fade.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("fade.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "fade.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Validation tests
    // ---------------------------------------------------------------

    #[test]
    fn fade_missing_file_returns_error() {
        let spec = FadeSpec::new(1.0, 1.0).expect("valid fade");
        let result = fade_audio(
            Path::new("/nonexistent/audio.wav"),
            &spec,
            Path::new("/tmp/output.wav"),
        );
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    #[test]
    fn fade_negative_fade_in_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec {
            fade_in_secs: -1.0,
            fade_out_secs: 1.0,
        };
        let result = fade_audio(&input, &spec, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("non-negative"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn fade_negative_fade_out_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec {
            fade_in_secs: 1.0,
            fade_out_secs: -1.0,
        };
        let result = fade_audio(&input, &spec, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("non-negative"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn fade_nan_fade_in_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec {
            fade_in_secs: f64::NAN,
            fade_out_secs: 1.0,
        };
        let result = fade_audio(&input, &spec, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn fade_infinite_fade_out_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec {
            fade_in_secs: 1.0,
            fade_out_secs: f64::INFINITY,
        };
        let result = fade_audio(&input, &spec, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_fade");
    }

    // ---------------------------------------------------------------
    // Determinism tests
    // ---------------------------------------------------------------

    #[test]
    fn fade_is_deterministic() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let spec = FadeSpec::new(0.5, 0.5).expect("valid fade");

        let output1 = dir.path().join("faded1.wav");
        let output2 = dir.path().join("faded2.wav");

        let meta1 = fade_audio(&input, &spec, &output1).expect("first fade");
        let meta2 = fade_audio(&input, &spec, &output2).expect("second fade");

        let diff = (meta1.duration_secs - meta2.duration_secs).abs();
        assert!(
            diff < 0.02,
            "Fade should be deterministic: {} vs {}",
            meta1.duration_secs,
            meta2.duration_secs
        );
    }

    // ---------------------------------------------------------------
    // Integration tests (require FFmpeg)
    // ---------------------------------------------------------------

    /// Generates a test audio file of the given duration using FFmpeg.
    fn generate_test_audio(dir: &std::path::Path, duration_secs: f64) -> std::path::PathBuf {
        let path = dir.join(format!("test_{duration_secs}s.wav"));
        let status = std::process::Command::new("ffmpeg")
            .args([
                "-y",
                "-f",
                "lavfi",
                "-i",
                &format!("sine=frequency=440:duration={duration_secs}"),
                "-ar",
                "44100",
                "-ac",
                "2",
                &path.to_string_lossy(),
            ])
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .status()
            .expect("Failed to spawn FFmpeg for test audio generation");
        assert!(status.success(), "FFmpeg test audio generation failed");
        path
    }

    #[test]
    fn fade_noop_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec::new(0.0, 0.0).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "No-op fade should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn fade_in_only_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec::new(1.0, 0.0).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Fade-in should preserve duration: got {}s",
            metadata.duration_secs
        );
        assert!(output.exists());
    }

    #[test]
    fn fade_out_only_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec::new(0.0, 1.0).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Fade-out should preserve duration: got {}s",
            metadata.duration_secs
        );
        assert!(output.exists());
    }

    #[test]
    fn fade_both_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 4.0);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec::new(1.0, 1.0).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        let diff = (metadata.duration_secs - 4.0).abs();
        assert!(
            diff < 0.1,
            "Fade-in+out should preserve duration: got {}s",
            metadata.duration_secs
        );
        assert!(output.exists());
    }

    #[test]
    fn fade_longer_than_clip_is_clamped() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("faded.wav");
        // Fade-in longer than clip — should be clamped
        let spec = FadeSpec::new(5.0, 0.0).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        // Duration should still be approximately 2.0s
        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.2,
            "Clamped fade should preserve duration: got {}s",
            metadata.duration_secs
        );
        assert!(output.exists());
    }

    #[test]
    fn fade_overlapping_proportionally_reduced() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("faded.wav");
        // Fade-in + fade-out > duration (1.5 + 1.5 = 3.0 > 2.0)
        let spec = FadeSpec::new(1.5, 1.5).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        // Duration should still be approximately 2.0s
        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.2,
            "Overlapping fade should preserve duration: got {}s",
            metadata.duration_secs
        );
        assert!(output.exists());
    }

    #[test]
    fn fade_short_clip() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 0.5);
        let output = dir.path().join("faded.wav");
        let spec = FadeSpec::new(0.1, 0.1).expect("valid fade");

        let metadata = fade_audio(&input, &spec, &output).expect("fade failed");

        let diff = (metadata.duration_secs - 0.5).abs();
        assert!(
            diff < 0.1,
            "Short clip fade should work: got {}s",
            metadata.duration_secs
        );
        assert!(output.exists());
    }
}
