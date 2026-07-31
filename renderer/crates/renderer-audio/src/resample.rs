//! Audio resampling via external FFmpeg subprocess.
//!
//! This module provides the [`resample_audio`] function which converts
//! between sample rates, channel counts, and sample formats using
//! canonical FFmpeg filters.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - Stateless, deterministic output
//!
//! # Strategy
//!
//! Uses FFmpeg's `aresample` filter for sample rate conversion,
//! channel layout for channel conversion, and sample format flags
//! for format conversion. These are applied in a single FFmpeg pass.

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::AudioMetadata;

/// Stage identifier for resample errors.
const STAGE: &str = "audio_resample";

/// Resamples an audio file to a target sample rate.
///
/// Uses FFmpeg's `aresample` filter to convert the audio sample rate.
/// Other properties (channels, format) are preserved.
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `target_sample_rate` - Target sample rate in Hz (must be > 0).
/// * `output_path` - Path for the resampled output file.
///
/// # Errors
///
/// Returns [`RenderError::Asset`] if the input file does not exist,
/// [`RenderError::Validation`] if `target_sample_rate` is zero,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn resample_audio(
    input_path: &Path,
    target_sample_rate: u32,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    resample_audio_full(input_path, target_sample_rate, None, None, output_path)
}

/// Resamples an audio file with full parameter control.
///
/// Converts sample rate, channel count, and sample format in a single
/// FFmpeg pass. Any `None` parameter preserves the original value.
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `target_sample_rate` - Target sample rate in Hz (must be > 0).
/// * `target_channels` - Target number of channels (optional, `None` = preserve).
/// * `target_format` - Target sample format string, e.g. `"s16"` (optional, `None` = preserve).
/// * `output_path` - Path for the resampled output file.
///
/// # Errors
///
/// Returns [`RenderError::Asset`] if the input file does not exist,
/// [`RenderError::Validation`] if `target_sample_rate` is zero,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn resample_audio_full(
    input_path: &Path,
    target_sample_rate: u32,
    target_channels: Option<u32>,
    target_format: Option<&str>,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    if !input_path.exists() {
        return Err(RenderError::Asset {
            message: format!("Audio file not found: {}", input_path.display()),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    if target_sample_rate == 0 {
        return Err(RenderError::Validation {
            message: "target_sample_rate must be positive".into(),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    if let Some(channels) = target_channels {
        if channels == 0 {
            return Err(RenderError::Validation {
                message: "target_channels must be positive".into(),
                stage: STAGE.into(),
                path: Some(input_path.display().to_string()),
            });
        }
    }

    debug!(
        input = %input_path.display(),
        target_sample_rate,
        target_channels = ?target_channels,
        target_format = ?target_format,
        output = %output_path.display(),
        "Resampling audio"
    );

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y")
        .arg("-i")
        .arg(input_path)
        .arg("-ar")
        .arg(target_sample_rate.to_string());

    if let Some(channels) = target_channels {
        cmd.arg("-ac").arg(channels.to_string());
    }

    if let Some(fmt) = target_format {
        cmd.arg("-sample_fmt").arg(fmt);
    }

    cmd.arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg resample process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg resample failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let metadata = crate::probe::probe_audio(output_path)?;

    info!(
        input = %input_path.display(),
        output = %output_path.display(),
        target_sample_rate,
        actual_sample_rate = metadata.sample_rate,
        actual_channels = metadata.channels,
        duration = metadata.duration_secs,
        "Audio resampled"
    );
    Ok(metadata)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("resample.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "resample.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("resample.rs");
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
                "resample.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("resample.rs");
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
                "resample.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("resample.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "resample.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("resample.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "resample.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Validation tests — resample_audio
    // ---------------------------------------------------------------

    #[test]
    fn resample_missing_file_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("resampled.wav");
        let result = resample_audio(Path::new("/nonexistent/audio.wav"), 48000, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    #[test]
    fn resample_zero_sample_rate_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);
        let output = dir.path().join("resampled.wav");
        let result = resample_audio(&input, 0, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("sample_rate"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Validation tests — resample_audio_full
    // ---------------------------------------------------------------

    #[test]
    fn resample_full_zero_channels_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);
        let output = dir.path().join("resampled.wav");
        let result = resample_audio_full(&input, 44100, Some(0), None, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("channels"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn resample_full_missing_file_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("resampled.wav");
        let result = resample_audio_full(
            Path::new("/nonexistent/audio.wav"),
            44100,
            None,
            None,
            &output,
        );
        assert!(result.is_err());
    }

    // ---------------------------------------------------------------
    // Determinism tests
    // ---------------------------------------------------------------

    #[test]
    fn resample_is_deterministic() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output1 = dir.path().join("resampled1.wav");
        let output2 = dir.path().join("resampled2.wav");

        let meta1 = resample_audio(&input, 48000, &output1).expect("first resample");
        let meta2 = resample_audio(&input, 48000, &output2).expect("second resample");

        let rate_diff = (meta1.sample_rate as i64 - meta2.sample_rate as i64).unsigned_abs();
        let dur_diff = (meta1.duration_secs - meta2.duration_secs).abs();
        assert_eq!(rate_diff, 0, "Sample rates should match exactly");
        assert!(dur_diff < 0.02, "Durations should match closely");
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_resample");
    }

    // ---------------------------------------------------------------
    // Integration tests (require FFmpeg)
    // ---------------------------------------------------------------

    /// Generates a test audio file of the given duration using FFmpeg.
    fn generate_test_audio(dir: &std::path::Path, duration_secs: f64) -> std::path::PathBuf {
        let path = dir.join("test_input.wav");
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
    fn resample_upsample_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("resampled.wav");

        let metadata = resample_audio(&input, 48000, &output).expect("resample failed");

        // Duration should be approximately preserved
        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Resampled duration should be ~3.0s, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn resample_upsample_changes_sample_rate() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("resampled.wav");

        let metadata = resample_audio(&input, 48000, &output).expect("resample failed");
        assert_eq!(metadata.sample_rate, 48000);
    }

    #[test]
    fn resample_downsample_changes_sample_rate() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("resampled.wav");

        let metadata = resample_audio(&input, 22050, &output).expect("resample failed");
        assert_eq!(metadata.sample_rate, 22050);
    }

    #[test]
    fn resample_downsample_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("resampled.wav");

        let metadata = resample_audio(&input, 22050, &output).expect("resample failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Downsampled duration should be ~3.0s, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn resample_same_rate_preserves() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("resampled.wav");

        let metadata = resample_audio(&input, 44100, &output).expect("resample failed");

        assert_eq!(metadata.sample_rate, 44100);
        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.1,
            "Same-rate resample duration should be ~2.0s, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn resample_stereo_to_mono() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("resampled_mono.wav");

        let metadata =
            resample_audio_full(&input, 44100, Some(1), None, &output).expect("resample failed");

        assert_eq!(metadata.channels, 1);
    }

    #[test]
    fn resample_mono_to_stereo() {
        let dir = tempfile::tempdir().expect("temp dir");
        // Generate mono input
        let mono_input = dir.path().join("mono_input.wav");
        let status = std::process::Command::new("ffmpeg")
            .args([
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=2.0",
                "-ar",
                "44100",
                "-ac",
                "1",
                &mono_input.to_string_lossy(),
            ])
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .status()
            .expect("Failed to generate mono test audio");
        assert!(status.success(), "Mono test audio generation failed");

        let output = dir.path().join("resampled_stereo.wav");

        let metadata = resample_audio_full(&mono_input, 44100, Some(2), None, &output)
            .expect("resample failed");

        assert_eq!(metadata.channels, 2);
    }

    #[test]
    fn resample_file_is_created() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);
        let output = dir.path().join("resampled_exists.wav");

        resample_audio(&input, 48000, &output).expect("resample failed");
        assert!(output.exists(), "Output file should exist");
    }

    #[test]
    fn resample_large_rate_change() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);
        let output = dir.path().join("resampled_96k.wav");

        let metadata = resample_audio(&input, 96000, &output).expect("resample failed");
        assert_eq!(metadata.sample_rate, 96000);

        let diff = (metadata.duration_secs - 1.0).abs();
        assert!(
            diff < 0.1,
            "Duration should be ~1.0s, got {}s",
            metadata.duration_secs
        );
    }
}
