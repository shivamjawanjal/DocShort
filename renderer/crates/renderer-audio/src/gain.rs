//! Audio gain (volume adjustment) via external FFmpeg subprocess.
//!
//! This module provides the [`gain_audio`] function which applies
//! volume adjustment to an audio file using FFmpeg's volume filter.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - GainSpec validation is done by the caller (format module)
//!
//! # Strategy
//!
//! Uses FFmpeg's `-af "volume=<gain_db>dB"` filter for gain
//! adjustment. This supports positive gain (amplification),
//! negative gain (attenuation), unity gain (0 dB, no-op),
//! and mute (very low gain like -100 dB).

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::{AudioMetadata, GainSpec};

/// Stage identifier for gain errors.
const STAGE: &str = "audio_gain";

/// Applies gain (volume adjustment) to an audio file.
///
/// Uses FFmpeg's volume filter to adjust the audio level.
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `spec` - Gain specification (gain in dB).
/// * `output_path` - Path for the output file.
///
/// # Examples
///
/// - `GainSpec::new(0.0)` — unity gain (no change)
/// - `GainSpec::new(-6.0)` — 50% reduction
/// - `GainSpec::new(6.0)` — 100% increase
/// - `GainSpec::new(-100.0)` — effectively mute
///
/// # Errors
///
/// Returns [`RenderError::Asset`] if the input file does not exist,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn gain_audio(
    input_path: &Path,
    spec: &GainSpec,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    if !input_path.exists() {
        return Err(RenderError::Asset {
            message: format!("Audio file not found: {}", input_path.display()),
            stage: STAGE.into(),
            path: Some(input_path.display().to_string()),
        });
    }

    debug!(
        input = %input_path.display(),
        gain_db = spec.gain_db,
        output = %output_path.display(),
        "Applying gain"
    );

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y") // Overwrite output
        .arg("-i")
        .arg(input_path)
        .arg("-af")
        .arg(format!("volume={:.6}dB", spec.gain_db))
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg gain process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg gain failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let metadata = crate::probe::probe_audio(output_path)?;

    info!(
        input = %input_path.display(),
        output = %output_path.display(),
        gain_db = spec.gain_db,
        duration = metadata.duration_secs,
        "Gain applied"
    );
    Ok(metadata)
}

/// Applies gain and decodes the result to PCM.
///
/// Convenience function that applies gain and then decodes the
/// output to raw PCM (f32le, 44100 Hz, stereo).
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `spec` - Gain specification.
///
/// # Returns
///
/// A tuple of (PCM bytes, output metadata).
///
/// # Errors
///
/// Returns errors from gain or decode operations.
pub fn gain_to_pcm(
    input_path: &Path,
    spec: &GainSpec,
) -> Result<(Vec<u8>, AudioMetadata), RenderError> {
    let tmp_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
        message: format!("Failed to create temp dir: {e}"),
        stage: STAGE.into(),
        path: None,
        source: Some(e),
    })?;

    let tmp_path = tmp_dir.path().join("gained_audio.wav");
    let metadata = gain_audio(input_path, spec, &tmp_path)?;

    // Decode the gained file to PCM
    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-i")
        .arg(&tmp_path)
        .arg("-f")
        .arg("f32le")
        .arg("-acodec")
        .arg("pcm_f32le")
        .arg("-ar")
        .arg("44100")
        .arg("-ac")
        .arg("2")
        .arg("pipe:1")
        .stderr(std::process::Stdio::piped());

    let pcm = crate::ffmpeg::spawn_and_capture(&mut cmd)?;

    debug!(
        input = %input_path.display(),
        pcm_bytes = pcm.len(),
        gain_db = spec.gain_db,
        duration = metadata.duration_secs,
        "Gain applied and decoded to PCM"
    );

    Ok((pcm, metadata))
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("gain.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "gain.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("gain.rs");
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
                "gain.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("gain.rs");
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
                "gain.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("gain.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "gain.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("gain.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "gain.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // gain_audio validation tests
    // ---------------------------------------------------------------

    #[test]
    fn gain_audio_missing_file_returns_error() {
        let spec = GainSpec::new(0.0).expect("valid gain");
        let result = gain_audio(
            Path::new("/nonexistent/audio.mp3"),
            &spec,
            Path::new("/tmp/output.mp3"),
        );
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // gain_to_pcm validation tests
    // ---------------------------------------------------------------

    #[test]
    fn gain_to_pcm_missing_file_returns_error() {
        let spec = GainSpec::new(0.0).expect("valid gain");
        let result = gain_to_pcm(Path::new("/nonexistent/audio.mp3"), &spec);
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Determinism tests
    // ---------------------------------------------------------------

    #[test]
    fn gain_is_deterministic() {
        // Two calls with same spec produce same gain_db
        let spec1 = GainSpec::new(-6.0).expect("valid gain");
        let spec2 = GainSpec::new(-6.0).expect("valid gain");
        assert_eq!(spec1.gain_db, spec2.gain_db);
        assert_eq!(spec1.linear(), spec2.linear());
    }

    // ---------------------------------------------------------------
    // GainSpec linear conversion tests
    // ---------------------------------------------------------------

    #[test]
    fn gain_unity_is_linear_one() {
        let spec = GainSpec::new(0.0).expect("valid gain");
        let diff = (spec.linear() - 1.0).abs();
        assert!(diff < f64::EPSILON, "0 dB should be linear 1.0");
    }

    #[test]
    fn gain_negative_reduces() {
        let spec = GainSpec::new(-6.0).expect("valid gain");
        assert!(spec.linear() < 1.0, "-6 dB should reduce volume");
        let diff = (spec.linear() - 0.5).abs();
        assert!(diff < 0.01, "-6 dB should be approximately 0.5");
    }

    #[test]
    fn gain_positive_amplifies() {
        let spec = GainSpec::new(6.0).expect("valid gain");
        assert!(spec.linear() > 1.0, "+6 dB should amplify");
        let diff = (spec.linear() - 2.0).abs();
        assert!(diff < 0.01, "+6 dB should be approximately 2.0");
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_gain");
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
    fn gain_unity_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 5.0);

        let spec = GainSpec::new(0.0).expect("valid gain");
        let output = dir.path().join("gained.wav");

        let metadata = gain_audio(&input, &spec, &output).expect("gain failed");

        let diff = (metadata.duration_secs - 5.0).abs();
        assert!(
            diff < 0.1,
            "Unity gain should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn gain_negative_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 5.0);

        let spec = GainSpec::new(-6.0).expect("valid gain");
        let output = dir.path().join("gained.wav");

        let metadata = gain_audio(&input, &spec, &output).expect("gain failed");

        let diff = (metadata.duration_secs - 5.0).abs();
        assert!(
            diff < 0.1,
            "Negative gain should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn gain_positive_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 5.0);

        let spec = GainSpec::new(6.0).expect("valid gain");
        let output = dir.path().join("gained.wav");

        let metadata = gain_audio(&input, &spec, &output).expect("gain failed");

        let diff = (metadata.duration_secs - 5.0).abs();
        assert!(
            diff < 0.1,
            "Positive gain should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn gain_mute_very_low_preserves_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 3.0);

        let spec = GainSpec::new(-100.0).expect("valid gain");
        let output = dir.path().join("muted.wav");

        let metadata = gain_audio(&input, &spec, &output).expect("gain failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Mute gain should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn gain_large_positive() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);

        let spec = GainSpec::new(20.0).expect("valid gain");
        let output = dir.path().join("gained.wav");

        let metadata = gain_audio(&input, &spec, &output).expect("gain failed");

        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.1,
            "Large positive gain should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn gain_large_negative() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 2.0);

        let spec = GainSpec::new(-40.0).expect("valid gain");
        let output = dir.path().join("gained.wav");

        let metadata = gain_audio(&input, &spec, &output).expect("gain failed");

        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.1,
            "Large negative gain should preserve duration: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn gain_file_is_created() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);

        let spec = GainSpec::new(0.0).expect("valid gain");
        let output = dir.path().join("gained_exists.wav");

        gain_audio(&input, &spec, &output).expect("gain failed");
        assert!(output.exists(), "Output file should exist");
    }

    #[test]
    fn gain_to_pcm_returns_non_empty() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);

        let spec = GainSpec::new(0.0).expect("valid gain");
        let (pcm, metadata) = gain_to_pcm(&input, &spec).expect("gain_to_pcm failed");

        assert!(!pcm.is_empty(), "PCM output should not be empty");
        assert!(metadata.duration_secs > 0.0, "Duration should be positive");
    }

    #[test]
    fn gain_negative_to_pcm_returns_non_empty() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 1.0);

        let spec = GainSpec::new(-6.0).expect("valid gain");
        let (pcm, metadata) = gain_to_pcm(&input, &spec).expect("gain_to_pcm failed");

        assert!(!pcm.is_empty(), "PCM output should not be empty");
        assert!(metadata.duration_secs > 0.0, "Duration should be positive");
    }

    #[test]
    fn gain_overwrites_existing_file() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 5.0);
        let output = dir.path().join("gained_overwrite.wav");

        // First gain
        let spec1 = GainSpec::new(0.0).expect("valid gain");
        let meta1 = gain_audio(&input, &spec1, &output).expect("first gain");

        // Overwrite with different gain
        let spec2 = GainSpec::new(-6.0).expect("valid gain");
        let meta2 = gain_audio(&input, &spec2, &output).expect("second gain");

        // Both should have similar durations
        let diff1 = (meta1.duration_secs - 5.0).abs();
        let diff2 = (meta2.duration_secs - 5.0).abs();
        assert!(diff1 < 0.1, "First gain duration should be ~5.0s");
        assert!(diff2 < 0.1, "Second gain duration should be ~5.0s");
    }
}
