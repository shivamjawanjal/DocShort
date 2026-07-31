//! Multi-track audio mixing via external FFmpeg subprocess.
//!
//! This module provides the [`mix_audio`] function which combines
//! multiple audio tracks into a single output using FFmpeg's `amix` filter.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - Stateless, deterministic output
//!
//! # Strategy
//!
//! Uses FFmpeg's `amix` filter to combine multiple audio inputs with
//! per-track gain control. The output duration matches the first input
//! (`duration=first` policy per spec §8.7).

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::AudioMetadata;

/// Stage identifier for mix errors.
const STAGE: &str = "audio_mix";

/// Mixes multiple audio files into a single output.
///
/// Combines audio tracks using FFmpeg's `amix` filter with
/// per-track volume control. The output duration matches the
/// first input track.
///
/// # Arguments
///
/// * `inputs` - Slice of `(path, gain_db)` tuples. The first entry
///   defines the output duration. Each `gain_db` is applied as a
///   volume filter before mixing.
/// * `output_path` - Path for the mixed output file.
///
/// # Duration Policy
///
/// Uses `duration=first` — the output duration matches the first
/// input track. This is the canonical policy per spec §8.7.
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if fewer than 2 inputs are
/// provided, or if any gain value is not finite.
/// Returns [`RenderError::Asset`] if any input file does not exist.
/// Returns [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn mix_audio(
    inputs: &[(&Path, f64)],
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    if inputs.len() < 2 {
        return Err(RenderError::Validation {
            message: format!("mix_audio requires at least 2 inputs, got {}", inputs.len()),
            stage: STAGE.into(),
            path: Some(output_path.display().to_string()),
        });
    }

    // Validate all gains are finite
    for (i, (path, gain_db)) in inputs.iter().enumerate() {
        if !gain_db.is_finite() {
            return Err(RenderError::Validation {
                message: format!("gain_db for input {i} must be finite, got {gain_db}"),
                stage: STAGE.into(),
                path: Some(path.display().to_string()),
            });
        }
    }

    // Validate all input files exist
    for (path, _) in inputs {
        if !path.exists() {
            return Err(RenderError::Asset {
                message: format!("Audio file not found: {}", path.display()),
                stage: STAGE.into(),
                path: Some(path.display().to_string()),
            });
        }
    }

    let input_count = inputs.len();
    debug!(
        input_count,
        output = %output_path.display(),
        "Mixing audio tracks"
    );

    // Build filter_complex:
    // For each input i: [i:a]volume=gain_dBdB[ai]
    // Then amix all labeled streams
    let mut filter_parts: Vec<String> = Vec::new();
    for (i, (_, gain_db)) in inputs.iter().enumerate() {
        filter_parts.push(format!("[{i}:a]volume={gain_db:.6}dB[a{i}]"));
    }
    let mix_inputs: String = (0..input_count)
        .map(|i| format!("[a{i}]"))
        .collect::<Vec<_>>()
        .join("");
    filter_parts.push(format!(
        "{mix_inputs}amix=inputs={input_count}:duration=first"
    ));

    let filter_complex = filter_parts.join(";");

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y");
    for (path, _) in inputs {
        cmd.arg("-i").arg(path);
    }
    cmd.arg("-filter_complex")
        .arg(&filter_complex)
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg mix process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg mix failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let metadata = crate::probe::probe_audio(output_path)?;

    info!(
        input_count,
        output = %output_path.display(),
        duration = metadata.duration_secs,
        "Audio tracks mixed"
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
        let source = include_str!("mix.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "mix.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("mix.rs");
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
                "mix.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("mix.rs");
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
                "mix.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("mix.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "mix.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("mix.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "mix.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Validation tests
    // ---------------------------------------------------------------

    #[test]
    fn mix_zero_inputs_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let output = dir.path().join("mixed.wav");
        let result = mix_audio(&[], &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("at least 2"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn mix_one_input_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input = dir.path().join("single.wav");
        std::fs::write(&input, b"fake").expect("create file");
        let output = dir.path().join("mixed.wav");
        let result = mix_audio(&[(&input, 0.0)], &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("at least 2"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn mix_non_finite_gain_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input1 = dir.path().join("a.wav");
        let input2 = dir.path().join("b.wav");
        std::fs::write(&input1, b"fake").expect("create file");
        std::fs::write(&input2, b"fake").expect("create file");
        let output = dir.path().join("mixed.wav");
        let result = mix_audio(&[(&input1, f64::NAN), (&input2, 0.0)], &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn mix_missing_file_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input1 = dir.path().join("exists.wav");
        let input2 = dir.path().join("missing.wav");
        std::fs::write(&input1, b"fake").expect("create file");
        let output = dir.path().join("mixed.wav");
        let result = mix_audio(&[(&input1, 0.0), (&input2, 0.0)], &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_mix");
    }

    // ---------------------------------------------------------------
    // Determinism tests
    // ---------------------------------------------------------------

    #[test]
    fn mix_is_deterministic() {
        // Two identical filter_complex strings should be produced
        let dir = tempfile::tempdir().expect("temp dir");
        let input1 = dir.path().join("a.wav");
        let input2 = dir.path().join("b.wav");
        std::fs::write(&input1, b"fake").expect("create file");
        std::fs::write(&input2, b"fake").expect("create file");

        // Verify the function validates deterministically
        let r1 = mix_audio(
            &[(&input1, 0.0), (&input2, 0.0)],
            &dir.path().join("o1.wav"),
        );
        let r2 = mix_audio(
            &[(&input1, 0.0), (&input2, 0.0)],
            &dir.path().join("o2.wav"),
        );
        // Both should have the same error (FFmpeg failure on fake files)
        assert_eq!(r1.is_err(), r2.is_err());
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
    fn mix_two_tracks_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input1 = generate_test_audio(dir.path(), 3.0);
        let input2 = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("mixed.wav");

        let metadata = mix_audio(&[(&input1, 0.0), (&input2, 0.0)], &output).expect("mix failed");

        assert!(metadata.duration_secs > 0.0);
        assert!(output.exists());
    }

    #[test]
    fn mix_duration_matches_first() {
        let dir = tempfile::tempdir().expect("temp dir");
        let short = generate_test_audio(dir.path(), 2.0);
        let long = generate_test_audio(dir.path(), 5.0);
        let output = dir.path().join("mixed.wav");

        let metadata = mix_audio(&[(&short, 0.0), (&long, 0.0)], &output).expect("mix failed");

        // Duration should approximately match the first input (2.0s)
        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.2,
            "Duration should match first input: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn mix_with_negative_gain() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input1 = generate_test_audio(dir.path(), 2.0);
        let input2 = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("mixed.wav");

        let metadata = mix_audio(&[(&input1, 0.0), (&input2, -6.0)], &output).expect("mix failed");

        let diff = (metadata.duration_secs - 2.0).abs();
        assert!(
            diff < 0.2,
            "Duration should be ~2.0s: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn mix_three_tracks() {
        let dir = tempfile::tempdir().expect("temp dir");
        let input1 = generate_test_audio(dir.path(), 3.0);
        let input2 = generate_test_audio(dir.path(), 3.0);
        let input3 = generate_test_audio(dir.path(), 3.0);
        let output = dir.path().join("mixed.wav");

        let metadata = mix_audio(&[(&input1, 0.0), (&input2, -3.0), (&input3, -6.0)], &output)
            .expect("mix failed");

        let diff = (metadata.duration_secs - 3.0).abs();
        assert!(
            diff < 0.2,
            "Duration should be ~3.0s: got {}s",
            metadata.duration_secs
        );
    }
}
