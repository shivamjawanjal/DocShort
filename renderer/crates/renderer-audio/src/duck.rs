//! Audio ducking (sidechain compression) via external FFmpeg subprocess.
//!
//! This module provides the [`duck_audio`] function which applies
//! sidechain compression to a music track based on a narration signal,
//! using FFmpeg's `sidechaincompress` filter.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - Stateless, deterministic output
//!
//! # Strategy
//!
//! Uses FFmpeg's `sidechaincompress` filter to reduce the volume of
//! a target audio track (music) when a sidechain signal (narration)
//! is present. The reduction is controlled by threshold, ratio,
//! attack, and release parameters from [`DuckConfig`].

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::{AudioMetadata, DuckConfig};

/// Stage identifier for duck errors.
const STAGE: &str = "audio_duck";

/// Applies sidechain compression (ducking) to an audio file.
///
/// The target audio (e.g., music) volume is reduced when the sidechain
/// signal (e.g., narration) is present, using FFmpeg's
/// `sidechaincompress` filter.
///
/// # Arguments
///
/// * `target_path` - Path to the audio file to be ducked (e.g., music).
/// * `sidechain_path` - Path to the sidechain signal (e.g., narration).
/// * `config` - Ducking configuration (threshold, ratio, attack, release).
/// * `output_path` - Path for the ducked output file.
///
/// # Edge Cases
///
/// - **Empty sidechain**: If the sidechain file is empty or very short,
///   the target is returned unchanged (no ducking applied).
/// - **Shorter narration**: Ducking stops when the sidechain signal ends;
///   the target continues at full volume.
/// - **Delayed narration**: Ducking activates only when the sidechain
///   signal exceeds the threshold.
///
/// # Errors
///
/// Returns [`RenderError::Asset`] if the target or sidechain file does
/// not exist, [`RenderError::Validation`] if parameters are invalid,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn duck_audio(
    target_path: &Path,
    sidechain_path: &Path,
    config: &DuckConfig,
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    // Validate input files exist
    if !target_path.exists() {
        return Err(RenderError::Asset {
            message: format!("Target audio file not found: {}", target_path.display()),
            stage: STAGE.into(),
            path: Some(target_path.display().to_string()),
        });
    }

    if !sidechain_path.exists() {
        return Err(RenderError::Asset {
            message: format!(
                "Sidechain audio file not found: {}",
                sidechain_path.display()
            ),
            stage: STAGE.into(),
            path: Some(sidechain_path.display().to_string()),
        });
    }

    // Validate config parameters are finite
    if !config.threshold_db.is_finite() {
        return Err(RenderError::Validation {
            message: format!("threshold_db must be finite, got {}", config.threshold_db),
            stage: STAGE.into(),
            path: Some(target_path.display().to_string()),
        });
    }

    if !config.reduction_db.is_finite() {
        return Err(RenderError::Validation {
            message: format!("reduction_db must be finite, got {}", config.reduction_db),
            stage: STAGE.into(),
            path: Some(target_path.display().to_string()),
        });
    }

    if !config.attack_ms.is_finite() || config.attack_ms < 0.0 {
        return Err(RenderError::Validation {
            message: format!(
                "attack_ms must be non-negative and finite, got {}",
                config.attack_ms
            ),
            stage: STAGE.into(),
            path: Some(target_path.display().to_string()),
        });
    }

    if !config.release_ms.is_finite() || config.release_ms < 0.0 {
        return Err(RenderError::Validation {
            message: format!(
                "release_ms must be non-negative and finite, got {}",
                config.release_ms
            ),
            stage: STAGE.into(),
            path: Some(target_path.display().to_string()),
        });
    }

    // Check if sidechain is empty (zero duration) — if so, copy target unchanged
    let sidechain_meta = crate::probe::probe_audio(sidechain_path)?;
    if sidechain_meta.duration_secs <= 0.0 {
        debug!(
            sidechain = %sidechain_path.display(),
            "Sidechain is empty, copying target unchanged"
        );
        // Copy target to output using FFmpeg stream copy
        let mut cmd = crate::ffmpeg::ffmpeg_command()?;
        cmd.arg("-y")
            .arg("-i")
            .arg(target_path)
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

    // Probe target to get duration for sidechain padding
    let target_meta = crate::probe::probe_audio(target_path)?;

    // Derive compression ratio from reduction_db
    // ratio = 10^(-reduction_db/20) maps:
    //   -6dB → 2.0, -10dB → 3.16, -15dB → 5.62, -20dB → 10.0
    let ratio = 10.0_f64.powf(-config.reduction_db / 20.0);
    // Clamp ratio to reasonable range [2.0, 50.0]
    let ratio = ratio.clamp(2.0, 50.0);

    // Convert threshold from dB to linear for FFmpeg sidechaincompress
    // FFmpeg sidechaincompress expects threshold in range [0.000976563, 1]
    let threshold_linear = 10.0_f64.powf(config.threshold_db / 20.0);
    // Clamp to FFmpeg's valid range
    let threshold_linear = threshold_linear.clamp(0.000976563, 1.0);

    // Pad sidechain with silence to match target duration.
    // sidechaincompress outputs the duration of the shorter input,
    // so we must ensure the sidechain is at least as long as the target.
    let sidechain_duration = sidechain_meta.duration_secs;
    let target_duration = target_meta.duration_secs;

    debug!(
        target = %target_path.display(),
        sidechain = %sidechain_path.display(),
        threshold_db = config.threshold_db,
        threshold_linear,
        reduction_db = config.reduction_db,
        ratio,
        attack_ms = config.attack_ms,
        release_ms = config.release_ms,
        target_duration,
        sidechain_duration,
        output = %output_path.display(),
        "Applying ducking"
    );

    // Build filter_complex:
    // [0:a] is target (music), [1:a] is sidechain (narration).
    // Pad BOTH inputs to a common duration before sidechaincompress:
    // its dual-input tail handling is otherwise scheduling-dependent
    // when the inputs end at different times (track files end at
    // frame-padded, slightly unequal durations), which makes the output
    // vary run-to-run under load and breaks the byte-identical
    // determinism contract. Equal lengths make the EOS deterministic;
    // the downstream amix (duration=first) truncates the excess.
    let padded_duration = target_duration + 0.1;
    let filter = format!(
        "[0:a]apad=whole_dur={padded_duration:.6}[t];[1:a]apad=whole_dur={padded_duration:.6}[sc];[t][sc]sidechaincompress=threshold={threshold_linear}:ratio={ratio}:attack={attack}:release={release}",
        padded_duration = padded_duration,
        threshold_linear = threshold_linear,
        ratio = ratio,
        attack = config.attack_ms,
        release = config.release_ms,
    );

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y")
        .arg("-i")
        .arg(target_path)
        .arg("-i")
        .arg(sidechain_path)
        .arg("-filter_complex")
        .arg(&filter)
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg duck process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg duck failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output to get metadata
    let metadata = crate::probe::probe_audio(output_path)?;

    info!(
        target = %target_path.display(),
        sidechain = %sidechain_path.display(),
        output = %output_path.display(),
        threshold_db = config.threshold_db,
        reduction_db = config.reduction_db,
        duration = metadata.duration_secs,
        "Ducking applied"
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
        let source = include_str!("duck.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "duck.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("duck.rs");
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
                "duck.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("duck.rs");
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
                "duck.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("duck.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "duck.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("duck.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "duck.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Validation tests
    // ---------------------------------------------------------------

    #[test]
    fn duck_missing_target_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let sidechain = dir.path().join("narration.wav");
        std::fs::write(&sidechain, b"fake").expect("create file");
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig::default();
        let result = duck_audio(
            Path::new("/nonexistent/music.wav"),
            &sidechain,
            &config,
            &output,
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
    fn duck_missing_sidechain_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let target = dir.path().join("music.wav");
        std::fs::write(&target, b"fake").expect("create file");
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig::default();
        let result = duck_audio(
            &target,
            Path::new("/nonexistent/narration.wav"),
            &config,
            &output,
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
    fn duck_non_finite_threshold_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let target = dir.path().join("music.wav");
        let sidechain = dir.path().join("narration.wav");
        std::fs::write(&target, b"fake").expect("create file");
        std::fs::write(&sidechain, b"fake").expect("create file");
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig {
            threshold_db: f64::NAN,
            ..DuckConfig::default()
        };
        let result = duck_audio(&target, &sidechain, &config, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn duck_non_finite_reduction_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let target = dir.path().join("music.wav");
        let sidechain = dir.path().join("narration.wav");
        std::fs::write(&target, b"fake").expect("create file");
        std::fs::write(&sidechain, b"fake").expect("create file");
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig {
            reduction_db: f64::NAN,
            ..DuckConfig::default()
        };
        let result = duck_audio(&target, &sidechain, &config, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("finite"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn duck_negative_attack_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let target = dir.path().join("music.wav");
        let sidechain = dir.path().join("narration.wav");
        std::fs::write(&target, b"fake").expect("create file");
        std::fs::write(&sidechain, b"fake").expect("create file");
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig {
            attack_ms: -10.0,
            ..DuckConfig::default()
        };
        let result = duck_audio(&target, &sidechain, &config, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("non-negative"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn duck_negative_release_returns_error() {
        let dir = tempfile::tempdir().expect("temp dir");
        let target = dir.path().join("music.wav");
        let sidechain = dir.path().join("narration.wav");
        std::fs::write(&target, b"fake").expect("create file");
        std::fs::write(&sidechain, b"fake").expect("create file");
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig {
            release_ms: -10.0,
            ..DuckConfig::default()
        };
        let result = duck_audio(&target, &sidechain, &config, &output);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("non-negative"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_duck");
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
    fn duck_basic_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let music = generate_test_audio(dir.path(), 3.0);
        let narration = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig::default();

        let metadata = duck_audio(&music, &narration, &config, &output).expect("duck failed");

        assert!(metadata.duration_secs > 0.0);
        assert!(output.exists());
    }

    #[test]
    fn duck_preserves_target_duration() {
        let dir = tempfile::tempdir().expect("temp dir");
        let music = generate_test_audio(dir.path(), 5.0);
        let narration = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig::default();

        let metadata = duck_audio(&music, &narration, &config, &output).expect("duck failed");

        // Output duration should approximately match target (music)
        let diff = (metadata.duration_secs - 5.0).abs();
        assert!(
            diff < 0.2,
            "Duration should match target: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn duck_short_narration_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let music = generate_test_audio(dir.path(), 5.0);
        let narration = generate_test_audio(dir.path(), 0.5);
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig::default();

        let metadata = duck_audio(&music, &narration, &config, &output).expect("duck failed");

        let diff = (metadata.duration_secs - 5.0).abs();
        assert!(
            diff < 0.2,
            "Duration should match target: got {}s",
            metadata.duration_secs
        );
    }

    #[test]
    fn duck_custom_config_produces_output() {
        let dir = tempfile::tempdir().expect("temp dir");
        let music = generate_test_audio(dir.path(), 3.0);
        let narration = generate_test_audio(dir.path(), 2.0);
        let output = dir.path().join("ducked.wav");
        let config = DuckConfig {
            threshold_db: -25.0,
            reduction_db: -20.0,
            attack_ms: 100.0,
            release_ms: 300.0,
            ..DuckConfig::default()
        };

        let metadata = duck_audio(&music, &narration, &config, &output).expect("duck failed");

        assert!(metadata.duration_secs > 0.0);
    }
}
