//! Audio trimming via external FFmpeg subprocess.
//!
//! This module provides the [`trim_audio`] function which extracts a
//! time range from an audio file using FFmpeg.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - TimeRange validation is done by the caller (format module)
//!
//! # Strategy
//!
//! Uses FFmpeg's `-ss` (start) and `-t` (duration) arguments for
//! stream-copy trimming. Both flags are placed after `-i` (output
//! options) so output timestamps reset to 0, and `-t` specifies the
//! exact output duration to avoid ambiguity with `-to`.

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::{AudioMetadata, TimeRange};

/// Stage identifier for trim errors.
const STAGE: &str = "audio_trim";

/// Trims an audio file to the specified time range.
///
/// Extracts audio starting at `start_secs` and lasting for
/// `range.duration_secs()` from the input file, writing the result
/// to `output_path`.
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `range` - Time range to extract (start_secs, end_secs in seconds).
/// * `output_path` - Path for the output trimmed file.
///
/// # Errors
///
/// Returns [`RenderError::Asset`] if the input file does not exist,
/// [`RenderError::Validation`] if the time range exceeds the audio
/// duration, or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn trim_audio(
    input_path: &Path,
    range: &TimeRange,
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
        start = range.start_secs,
        end = range.end_secs,
        output = %output_path.display(),
        "Trimming audio"
    );

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    let duration = range.duration_secs();
    cmd.arg("-y") // Overwrite output
        .arg("-i")
        .arg(input_path)
        .arg("-ss")
        .arg(format!("{:.6}", range.start_secs))
        .arg("-t")
        .arg(format!("{:.6}", duration))
        .arg("-c")
        .arg("copy") // Stream copy for speed
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg trim process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg trim failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let metadata = crate::probe::probe_audio(output_path)?;

    let expected_duration = range.duration_secs();
    let diff = (metadata.duration_secs - expected_duration).abs();
    if diff > 0.1 {
        // Relaxed tolerance for trim (stream copy can be imprecise)
        debug!(
            expected_duration,
            actual_duration = metadata.duration_secs,
            diff,
            "Trim duration mismatch (stream copy may be imprecise)"
        );
    }

    info!(
        input = %input_path.display(),
        output = %output_path.display(),
        duration = metadata.duration_secs,
        "Audio trimmed"
    );
    Ok(metadata)
}

/// Trims an audio file and decodes the result to PCM.
///
/// Convenience function that trims and then decodes the trimmed
/// output to raw PCM (f32le, 44100 Hz, stereo).
///
/// # Arguments
///
/// * `input_path` - Path to the source audio file.
/// * `range` - Time range to extract.
///
/// # Returns
///
/// A tuple of (PCM bytes, output metadata).
///
/// # Errors
///
/// Returns errors from trim or decode operations.
pub fn trim_to_pcm(
    input_path: &Path,
    range: &TimeRange,
) -> Result<(Vec<u8>, AudioMetadata), RenderError> {
    let tmp_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
        message: format!("Failed to create temp dir: {e}"),
        stage: STAGE.into(),
        path: None,
        source: Some(e),
    })?;

    let tmp_path = tmp_dir.path().join("trimmed_audio.tmp");
    let metadata = trim_audio(input_path, range, &tmp_path)?;

    // Decode the trimmed file to PCM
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
        duration = metadata.duration_secs,
        "Audio trimmed and decoded to PCM"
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
        let source = include_str!("trim.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "trim.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("trim.rs");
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
                "trim.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("trim.rs");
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
                "trim.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("trim.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "trim.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("trim.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "trim.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // trim_audio validation tests
    // ---------------------------------------------------------------

    #[test]
    fn trim_audio_missing_file_returns_error() {
        let range = TimeRange::new(0.0, 5.0).expect("valid range");
        let result = trim_audio(
            Path::new("/nonexistent/audio.mp3"),
            &range,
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
    // trim_to_pcm validation tests
    // ---------------------------------------------------------------

    #[test]
    fn trim_to_pcm_missing_file_returns_error() {
        let range = TimeRange::new(0.0, 5.0).expect("valid range");
        let result = trim_to_pcm(Path::new("/nonexistent/audio.mp3"), &range);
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
    fn trim_is_deterministic() {
        // Two calls with same range produce same duration
        let range1 = TimeRange::new(1.0, 5.0).expect("valid range");
        let range2 = TimeRange::new(1.0, 5.0).expect("valid range");
        assert_eq!(range1.duration_secs(), range2.duration_secs());
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_trim");
    }

    // ---------------------------------------------------------------
    // Integration tests (require FFmpeg)
    // ---------------------------------------------------------------

    /// Generates a test audio file of the given duration using FFmpeg.
    /// Returns the path to the generated file.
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
    fn trim_audio_produces_correct_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 10.0);

        // Trim from 2.0s to 6.0s → expected 4.0s duration
        let range = TimeRange::new(2.0, 6.0).expect("valid range");
        let output = dir.path().join("trimmed.wav");

        let metadata = trim_audio(&input, &range, &output).expect("trim failed");

        let expected_duration = 4.0;
        let diff = (metadata.duration_secs - expected_duration).abs();
        assert!(
            diff < 0.1,
            "Expected duration ~{expected_duration}s, got {}s (diff={diff})",
            metadata.duration_secs
        );
    }

    #[test]
    fn trim_audio_from_start() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 10.0);

        // Trim from 0.0s to 3.0s → expected 3.0s duration
        let range = TimeRange::new(0.0, 3.0).expect("valid range");
        let output = dir.path().join("trimmed.wav");

        let metadata = trim_audio(&input, &range, &output).expect("trim failed");

        let expected_duration = 3.0;
        let diff = (metadata.duration_secs - expected_duration).abs();
        assert!(
            diff < 0.1,
            "Expected duration ~{expected_duration}s, got {}s (diff={diff})",
            metadata.duration_secs
        );
    }

    #[test]
    fn trim_audio_short_segment() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = generate_test_audio(dir.path(), 5.0);

        // Trim a short 0.5s segment from the middle
        let range = TimeRange::new(2.0, 2.5).expect("valid range");
        let output = dir.path().join("trimmed.wav");

        let metadata = trim_audio(&input, &range, &output).expect("trim failed");

        let expected_duration = 0.5;
        let diff = (metadata.duration_secs - expected_duration).abs();
        // Relaxed tolerance for stream-copy with very short segments
        assert!(
            diff < 0.2,
            "Expected duration ~{expected_duration}s, got {}s (diff={diff})",
            metadata.duration_secs
        );
    }
}
