//! Audio concatenation via external FFmpeg subprocess.
//!
//! This module provides the [`concat_audio`] function which joins
//! multiple audio files sequentially using the PCM-first strategy
//! defined in the TASK-028 specification.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFmpeg subprocess per ADR-004
//! - **PCM-first strategy**: Always decode to PCM, concatenate, then encode
//!   (spec §8.3)
//!
//! # Strategy
//!
//! 1. Decode all inputs to PCM (f32le, 44100 Hz, stereo)
//! 2. Concatenate PCM buffers sequentially
//! 3. Write combined PCM to output file

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::format::AudioMetadata;

/// Stage identifier for concat errors.
const STAGE: &str = "audio_concat";

/// Concatenates multiple audio files sequentially.
///
/// Joins audio files in order, producing a single output file.
/// Uses the PCM-first strategy: decode all inputs to PCM,
/// concatenate the buffers, then write the result.
///
/// # Arguments
///
/// * `input_paths` - Slice of audio file paths to concatenate.
/// * `output_path` - Path for the concatenated output file.
///
/// # Returns
///
/// The metadata of the concatenated output file.
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if `input_paths` is empty,
/// [`RenderError::Asset`] if any input file does not exist,
/// or [`RenderError::Ffmpeg`] if FFmpeg fails.
pub fn concat_audio(
    input_paths: &[&Path],
    output_path: &Path,
) -> Result<AudioMetadata, RenderError> {
    if input_paths.is_empty() {
        return Err(RenderError::Validation {
            message: "Cannot concatenate zero audio files".into(),
            stage: STAGE.into(),
            path: None,
        });
    }

    if input_paths.len() == 1 {
        if !input_paths[0].exists() {
            return Err(RenderError::Asset {
                message: format!("Audio file not found: {}", input_paths[0].display()),
                stage: STAGE.into(),
                path: Some(input_paths[0].display().to_string()),
            });
        }
        // Single file: copy to output
        debug!("Single input, copying to output");
        return copy_audio(input_paths[0], output_path);
    }

    debug!(
        input_count = input_paths.len(),
        output = %output_path.display(),
        "Concatenating audio files (PCM-first strategy)"
    );

    let tmp_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
        message: format!("Failed to create temp dir: {e}"),
        stage: STAGE.into(),
        path: None,
        source: Some(e),
    })?;

    // Step 1: Decode all inputs to PCM
    let mut pcm_buffers: Vec<Vec<u8>> = Vec::with_capacity(input_paths.len());
    for (i, path) in input_paths.iter().enumerate() {
        if !path.exists() {
            return Err(RenderError::Asset {
                message: format!("Audio file not found: {}", path.display()),
                stage: STAGE.into(),
                path: Some(path.display().to_string()),
            });
        }

        debug!(input = %path.display(), index = i, "Decoding input to PCM");
        let pcm = decode_to_pcm(path, tmp_dir.path())?;
        pcm_buffers.push(pcm);
    }

    // Step 2: Concatenate PCM buffers
    let total_bytes: usize = pcm_buffers.iter().map(|b| b.len()).sum();
    let mut combined = Vec::with_capacity(total_bytes);
    for buf in &pcm_buffers {
        combined.extend_from_slice(buf);
    }

    debug!(
        pcm_buffers = pcm_buffers.len(),
        total_bytes = combined.len(),
        "PCM buffers concatenated"
    );

    // Step 3: Write combined PCM to a temp file, then encode to output
    let pcm_path = tmp_dir.path().join("combined.pcm");
    std::fs::write(&pcm_path, &combined).map_err(|e| RenderError::Io {
        message: format!("Failed to write combined PCM: {e}"),
        stage: STAGE.into(),
        path: Some(pcm_path.display().to_string()),
        source: Some(e),
    })?;

    // Probe the first input to determine output format
    let first_metadata = crate::probe::probe_audio(input_paths[0])?;

    // Encode combined PCM to the same format as the input
    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-y")
        .arg("-f")
        .arg("f32le")
        .arg("-ar")
        .arg(first_metadata.sample_rate.to_string())
        .arg("-ac")
        .arg(first_metadata.channels.to_string())
        .arg("-i")
        .arg(&pcm_path)
        .arg("-c:a")
        .arg(&first_metadata.codec)
        .arg(output_path);

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg concat encode: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg concat encode failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    // Probe the output
    let metadata = crate::probe::probe_audio(output_path)?;

    info!(
        input_count = input_paths.len(),
        output = %output_path.display(),
        duration = metadata.duration_secs,
        "Audio concatenated"
    );

    Ok(metadata)
}

/// Concatenates audio by writing all PCM data to a single output file.
///
/// This is the low-level concatenation that takes pre-decoded PCM
/// buffers and joins them sequentially.
///
/// # Arguments
///
/// * `pcm_buffers` - Slice of PCM buffers to concatenate.
/// * `output_path` - Path for the output PCM file.
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if `pcm_buffers` is empty,
/// or [`RenderError::Io`] if writing fails.
pub fn concat_pcm(pcm_buffers: &[Vec<u8>], output_path: &Path) -> Result<(), RenderError> {
    if pcm_buffers.is_empty() {
        return Err(RenderError::Validation {
            message: "Cannot concatenate zero PCM buffers".into(),
            stage: STAGE.into(),
            path: None,
        });
    }

    if pcm_buffers.len() == 1 {
        std::fs::write(output_path, &pcm_buffers[0]).map_err(|e| RenderError::Io {
            message: format!("Failed to write PCM output: {e}"),
            stage: STAGE.into(),
            path: Some(output_path.display().to_string()),
            source: Some(e),
        })?;
        return Ok(());
    }

    // Calculate total size for pre-allocation
    let total_size: usize = pcm_buffers.iter().map(|b| b.len()).sum();

    let mut combined = Vec::with_capacity(total_size);
    for buffer in pcm_buffers {
        combined.extend_from_slice(buffer);
    }

    std::fs::write(output_path, &combined).map_err(|e| RenderError::Io {
        message: format!("Failed to write concatenated PCM: {e}"),
        stage: STAGE.into(),
        path: Some(output_path.display().to_string()),
        source: Some(e),
    })?;

    debug!(
        buffer_count = pcm_buffers.len(),
        total_bytes = combined.len(),
        "PCM buffers concatenated to file"
    );

    Ok(())
}

/// Copies an audio file to the output path.
fn copy_audio(input_path: &Path, output_path: &Path) -> Result<AudioMetadata, RenderError> {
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

    crate::probe::probe_audio(output_path)
}

/// Decodes an audio file to raw PCM (f32le, 44100 Hz, stereo).
fn decode_to_pcm(input_path: &Path, tmp_dir: &Path) -> Result<Vec<u8>, RenderError> {
    let pcm_path = tmp_dir.join(format!(
        "decode_{}.pcm",
        input_path
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("unknown")
    ));

    let mut cmd = crate::ffmpeg::ffmpeg_command()?;
    cmd.arg("-i")
        .arg(input_path)
        .arg("-f")
        .arg("f32le")
        .arg("-acodec")
        .arg("pcm_f32le")
        .arg("-ar")
        .arg("44100")
        .arg("-ac")
        .arg("2")
        .arg(&pcm_path)
        .stderr(std::process::Stdio::piped());

    let output = cmd.output().map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to spawn FFmpeg decode process: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFmpeg decode failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    let pcm = std::fs::read(&pcm_path).map_err(|e| RenderError::Io {
        message: format!("Failed to read decoded PCM: {e}"),
        stage: STAGE.into(),
        path: Some(pcm_path.display().to_string()),
        source: Some(e),
    })?;

    Ok(pcm)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("concat.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "concat.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("concat.rs");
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
                "concat.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("concat.rs");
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
                "concat.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("concat.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "concat.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("concat.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "concat.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // concat_audio validation tests
    // ---------------------------------------------------------------

    #[test]
    fn concat_audio_empty_inputs_returns_error() {
        let result = concat_audio(&[], Path::new("/tmp/output.mp3"));
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("zero audio files"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn concat_audio_missing_file_returns_error() {
        let paths: Vec<&Path> = vec![Path::new("/nonexistent/audio.mp3")];
        let result = concat_audio(&paths, Path::new("/tmp/output.mp3"));
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // concat_pcm tests
    // ---------------------------------------------------------------

    #[test]
    fn concat_pcm_empty_returns_error() {
        let result = concat_pcm(&[], Path::new("/tmp/output.pcm"));
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("zero PCM buffers"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn concat_pcm_single_buffer() {
        let dir = tempfile::tempdir().expect("temp dir");
        let path = dir.path().join("output.pcm");
        let data = vec![1u8, 2, 3, 4];
        let result = concat_pcm(std::slice::from_ref(&data), &path);
        assert!(result.is_ok());
        let written = std::fs::read(&path).expect("read back");
        assert_eq!(written, data);
    }

    #[test]
    fn concat_pcm_multiple_buffers() {
        let dir = tempfile::tempdir().expect("temp dir");
        let path = dir.path().join("output.pcm");
        let buf1 = vec![1u8, 2, 3, 4];
        let buf2 = vec![5u8, 6, 7, 8];
        let result = concat_pcm(&[buf1, buf2], &path);
        assert!(result.is_ok());
        let written = std::fs::read(&path).expect("read back");
        assert_eq!(written, vec![1u8, 2, 3, 4, 5, 6, 7, 8]);
    }

    #[test]
    fn concat_pcm_preserves_order() {
        let dir = tempfile::tempdir().expect("temp dir");
        let path = dir.path().join("output.pcm");
        let buf1 = vec![10u8, 20];
        let buf2 = vec![30u8, 40];
        let buf3 = vec![50u8, 60];
        let result = concat_pcm(&[buf1, buf2, buf3], &path);
        assert!(result.is_ok());
        let written = std::fs::read(&path).expect("read back");
        assert_eq!(written, vec![10u8, 20, 30, 40, 50, 60]);
    }

    // ---------------------------------------------------------------
    // Stage constant test
    // ---------------------------------------------------------------

    #[test]
    fn stage_constant() {
        assert_eq!(STAGE, "audio_concat");
    }

    // ---------------------------------------------------------------
    // Determinism tests
    // ---------------------------------------------------------------

    #[test]
    fn concat_pcm_is_deterministic() {
        let dir = tempfile::tempdir().expect("temp dir");
        let path1 = dir.path().join("out1.pcm");
        let path2 = dir.path().join("out2.pcm");
        let buf1 = vec![1u8, 2, 3, 4];
        let buf2 = vec![5u8, 6, 7, 8];

        concat_pcm(&[buf1.clone(), buf2.clone()], &path1).expect("first concat");
        concat_pcm(&[buf1, buf2], &path2).expect("second concat");

        let data1 = std::fs::read(&path1).expect("read 1");
        let data2 = std::fs::read(&path2).expect("read 2");
        assert_eq!(data1, data2);
    }

    // ---------------------------------------------------------------
    // Empty buffer handling
    // ---------------------------------------------------------------

    #[test]
    fn concat_pcm_with_empty_buffers() {
        let dir = tempfile::tempdir().expect("temp dir");
        let path = dir.path().join("output.pcm");
        let empty: Vec<u8> = vec![];
        let data = vec![1u8, 2, 3, 4];
        let result = concat_pcm(&[empty, data.clone()], &path);
        assert!(result.is_ok());
        let written = std::fs::read(&path).expect("read back");
        assert_eq!(written, data);
    }
}
