//! Silence generation via external FFmpeg subprocess.
//!
//! This module provides the [`generate_silence`] function which creates
//! silent audio of a specified duration using FFmpeg's `anullsrc` filter.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - Stateless, deterministic output
//!
//! # Strategy
//!
//! Uses FFmpeg's `-f lavfi -i "anullsrc=..."` to generate silence
//! of the specified duration, sample rate, and channel count.

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::AudioMetadata;

/// Stage identifier for silence generation errors.
const STAGE: &str = "audio_silence";

/// Default sample rate for silence generation (44100 Hz).
const DEFAULT_SAMPLE_RATE: u32 = 44100;

/// Default channel count for silence generation (stereo).
const DEFAULT_CHANNELS: u32 = 2;

/// Generates a silent audio file of the specified duration.
///
/// Uses FFmpeg's `anullsrc` filter to create silent audio.
/// Output is written to `output_path` in WAV format.
///
/// # Arguments
///
/// * `duration_secs` - Duration of silence in seconds (must be > 0).
/// * `output_path` - Path for the output silent audio file.
///
/// # Defaults
///
/// - Sample rate: 44100 Hz
/// - Channels: 2 (stereo)
/// - Format: WAV
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if `duration_secs` is not positive
/// or not finite, or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn generate_silence(
    duration_secs: f64,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    generate_silence_with_params(
        duration_secs,
        DEFAULT_SAMPLE_RATE,
        DEFAULT_CHANNELS,
        output_path,
    )
}

/// Generates a silent audio file with specified sample rate and channels.
///
/// Uses FFmpeg's `anullsrc` filter to create silent audio with
/// configurable sample rate and channel count.
///
/// # Arguments
///
/// * `duration_secs` - Duration of silence in seconds (must be > 0).
/// * `sample_rate` - Sample rate in Hz (must be > 0).
/// * `channels` - Number of audio channels (must be > 0).
/// * `output_path` - Path for the output silent audio file.
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if parameters are invalid,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn generate_silence_with_params(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    // Validate parameters
    if !duration_secs.is_finite() {
        return Err(RenderError::Validation {
            message: format!("duration_secs must be finite, got {duration_secs}"),
            stage: STAGE.into(),
            path: Some(output_path.display().to_string()),
        });
    }

    if duration_secs <= 0.0 {
        return Err(RenderError::Validation {
            message: format!("duration_secs must be positive, got {duration_secs}"),
            stage: STAGE.into(),
            path: Some(output_path.display().to_string()),
        });
    }

    if sample_rate == 0 {
        return Err(RenderError::Validation {
            message: "sample_rate must be positive".into(),
            stage: STAGE.into(),
            path: Some(output_path.display().to_string()),
        });
    }

    if channels == 0 {
        return Err(RenderError::Validation {
            message: "channels must be positive".into(),
            stage: STAGE.into(),
            path: Some(output_path.display().to_string()),
        });
    }

    // Determine channel layout string (mono vs stereo+)
    let channel_layout = match channels {
        1 => "mono",
        _ => "stereo",
    };

    let filter = format!("anullsrc=r={sample_rate}:cl={channel_layout}");

    debug!(
        duration = duration_secs,
        sample_rate,
        channels,
        output = %output_path.display(),
        "Generating silence"
    );

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y")
        .arg("-f")
        .arg("lavfi")
        .arg("-i")
        .arg(&filter)
        .arg("-t")
        .arg(format!("{duration_secs:.6}"))
        .arg("-c:a")
        .arg("pcm_s16le")
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg silence process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg silence generation failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let metadata = crate::probe::probe_audio(output_path)?;

    info!(
        duration = duration_secs,
        sample_rate,
        channels,
        output = %output_path.display(),
        actual_duration = metadata.duration_secs,
        "Silence generated"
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
        let source = include_str!("silence.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "silence.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("silence.rs");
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
                "silence.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("silence.rs");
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
                "silence.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("silence.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "silence.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("silence.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "silence.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Validation tests — generate_silence
    // ---------------------------------------------------------------

    #[test]
    fn silence_zero_duration_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");
        let result = generate_silence(0.0, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("positive"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn silence_negative_duration_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");
        let result = generate_silence(-1.0, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("positive"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn silence_nan_duration_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");
        let result = generate_silence(f64::NAN, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn silence_infinite_duration_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");
        let result = generate_silence(f64::INFINITY, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Validation tests — generate_silence_with_params
    // ---------------------------------------------------------------

    #[test]
    fn silence_zero_sample_rate_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");
        let result = generate_silence_with_params(1.0, 0, 2, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("sample_rate"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn silence_zero_channels_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");
        let result = generate_silence_with_params(1.0, 44100, 0, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("channels"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Determinism tests
    // ---------------------------------------------------------------

    #[test]
    fn silence_generation_is_deterministic() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output1 = dir.path().join("silence1.wav");
        let output2 = dir.path().join("silence2.wav");

        let meta1 = generate_silence(1.0, &output1).expect("first silence");
        let meta2 = generate_silence(1.0, &output2).expect("second silence");

        let diff = (meta1.duration_secs - meta2.duration_secs).abs();
        assert!(
            diff < 0.02,
            "Silence generation should be deterministic: {} vs {}",
            meta1.duration_secs,
            meta2.duration_secs
        );
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_silence");
    }

    #[test]
    fn default_sample_rate() {
        assert_eq!(DEFAULT_SAMPLE_RATE, 44100);
    }

    #[test]
    fn default_channels() {
        assert_eq!(DEFAULT_CHANNELS, 2);
    }

    // ---------------------------------------------------------------
    // Integration tests (require FFmpeg)
    // ---------------------------------------------------------------

    #[test]
    fn generate_silence_produces_correct_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence.wav");

        let metadata = generate_silence(3.0, &output).expect("generate silence failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Expected ~3.0s silence, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn generate_silence_short_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_short.wav");

        let metadata = generate_silence(0.5, &output).expect("generate silence failed");

        let diff = (metadata.duration_secs - 0.5).abs();
        assert!(
            diff < 0.1,
            "Expected ~0.5s silence, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn generate_silence_longer_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_long.wav");

        let metadata = generate_silence(10.0, &output).expect("generate silence failed");

        let diff = (metadata.duration_secs - 10.0).abs();
        assert!(
            diff < 0.1,
            "Expected ~10.0s silence, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn generate_silence_with_params_stereo() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_stereo.wav");

        let metadata =
            generate_silence_with_params(2.0, 44100, 2, &output).expect("generate silence failed");

        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.1,
            "Expected ~2.0s silence, got {}s",
            metadata.duration_secs
        );
        assert_eq!(metadata.channels, 2);
    }

    #[test]
    fn generate_silence_with_params_mono() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_mono.wav");

        let metadata =
            generate_silence_with_params(2.0, 44100, 1, &output).expect("generate silence failed");

        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.1,
            "Expected ~2.0s silence, got {}s",
            metadata.duration_secs
        );
        assert_eq!(metadata.channels, 1);
    }

    #[test]
    fn generate_silence_with_params_different_sample_rate() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_48k.wav");

        let metadata =
            generate_silence_with_params(1.0, 48000, 2, &output).expect("generate silence failed");

        let diff = (metadata.duration_secs - 1.0).abs();
        assert!(
            diff < 0.1,
            "Expected ~1.0s silence, got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn generate_silence_file_is_created() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_exists.wav");

        generate_silence(1.0, &output).expect("generate silence failed");
        assert!(output.exists(), "Output file should exist");
    }

    #[test]
    fn generate_silence_overwrites_existing_file() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("silence_overwrite.wav");

        // Create initial file
        generate_silence(5.0, &output).expect("first generate");
        let meta1 = crate::probe::probe_audio(&output).expect("probe first");

        // Overwrite with different duration
        generate_silence(2.0, &output).expect("second generate");
        let meta2 = crate::probe::probe_audio(&output).expect("probe second");

        let diff1 = (meta1.duration_secs - 5.0).abs();
        let diff2 = (meta2.duration_secs - 2.0).abs();
        assert!(diff1 < 0.1, "First generation should be ~5.0s");
        assert!(diff2 < 0.1, "Second generation should be ~2.0s");
    }
}
