//! Shared test utilities for renderer-encoder integration tests.
//!
//! Provides helpers for:
//! - Generating synthetic RGBA frames and PCM audio
//! - Managing temporary directories
//! - Probing output files with ffprobe
//! - Checking FFmpeg/codec availability
//! - Asserting metadata properties
//!
//! `dead_code` is allowed because each integration test binary compiles
//! this module independently; functions used only by other test files
//! appear unused here.

#![allow(dead_code)]

use std::path::Path;

use renderer_encoder::codec::{AudioCodec, VideoCodec};
use renderer_encoder::ffmpeg::{probe_file, ProbeResult};
use renderer_encoder::validation::OutputExpectation;

/// Result type for test helpers.
type TestResult<T> = Result<T, String>;

/// Returns Ok(()) if FFmpeg is available, Err("skip") otherwise.
///
/// Use in tests that require FFmpeg:
/// ```ignore
/// require_ffmpeg().unwrap();
/// ```
pub fn require_ffmpeg() -> TestResult<()> {
    match renderer_encoder::ffmpeg::find_ffmpeg() {
        Ok(_) => Ok(()),
        Err(_) => Err("skip: FFmpeg not found on PATH".into()),
    }
}

/// Returns Ok(()) if the specific video encoder is available, Err("skip") otherwise.
///
/// Checks if FFmpeg has the required encoder compiled in.
pub fn require_video_encoder(codec: VideoCodec) -> TestResult<()> {
    require_ffmpeg()?;
    let encoder_name = codec.ffmpeg_encoder();
    let status = std::process::Command::new("ffmpeg")
        .args(["-hide_banner", "-encoders"])
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .output()
        .map_err(|e| format!("Failed to run ffmpeg -encoders: {e}"))?;
    let stdout = String::from_utf8_lossy(&status.stdout);
    if stdout.contains(encoder_name) {
        Ok(())
    } else {
        Err(format!(
            "skip: encoder {encoder_name} not available in FFmpeg build"
        ))
    }
}

/// Returns Ok(()) if the specific audio encoder is available, Err("skip") otherwise.
pub fn require_audio_encoder(codec: AudioCodec) -> TestResult<()> {
    require_ffmpeg()?;
    let encoder_name = codec.ffmpeg_encoder();
    let status = std::process::Command::new("ffmpeg")
        .args(["-hide_banner", "-encoders"])
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .output()
        .map_err(|e| format!("Failed to run ffmpeg -encoders: {e}"))?;
    let stdout = String::from_utf8_lossy(&status.stdout);
    if stdout.contains(encoder_name) {
        Ok(())
    } else {
        Err(format!(
            "skip: encoder {encoder_name} not available in FFmpeg build"
        ))
    }
}

/// Returns Ok(()) if ffprobe is available, Err("skip") otherwise.
pub fn require_ffprobe() -> TestResult<()> {
    let status = std::process::Command::new("ffprobe")
        .arg("-version")
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status();
    match status {
        Ok(s) if s.success() => Ok(()),
        _ => Err("skip: ffprobe not found on PATH".into()),
    }
}

/// Creates a temporary directory for test outputs.
///
/// The directory is automatically cleaned up when the returned
/// `TempDir` is dropped.
pub fn create_test_dir() -> TestResult<tempfile::TempDir> {
    tempfile::tempdir().map_err(|e| format!("Failed to create temp dir: {e}"))
}

/// Generates a solid-color RGBA frame buffer.
///
/// Returns `width * height * 4` bytes in RGBA order.
pub fn generate_rgba_frame(width: u32, height: u32, color: [u8; 4]) -> Vec<u8> {
    let pixel_count = (width as usize) * (height as usize);
    let mut frame = Vec::with_capacity(pixel_count * 4);
    for _ in 0..pixel_count {
        frame.extend_from_slice(&color);
    }
    frame
}

/// Generates a gradient RGBA frame buffer.
///
/// The red channel ramps from 0 to 255 across the width,
/// the green channel ramps from 0 to 255 across the height,
/// blue is fixed at 128, alpha is 255.
pub fn generate_gradient_frame(width: u32, height: u32) -> Vec<u8> {
    let mut frame = Vec::with_capacity((width as usize) * (height as usize) * 4);
    for y in 0..height {
        for x in 0..width {
            let r = (x * 255 / width.max(1)) as u8;
            let g = (y * 255 / height.max(1)) as u8;
            frame.extend_from_slice(&[r, g, 128, 255]);
        }
    }
    frame
}

/// Generates multiple frames with varying colors for temporal encoding tests.
///
/// Each frame has a slightly different hue to allow visual/encoding
/// distinction. Returns `frame_count` frames.
pub fn generate_varying_frames(width: u32, height: u32, frame_count: usize) -> Vec<Vec<u8>> {
    (0..frame_count)
        .map(|i| {
            let r = ((i * 37) % 256) as u8;
            let g = ((i * 73) % 256) as u8;
            let b = ((i * 113) % 256) as u8;
            generate_rgba_frame(width, height, [r, g, b, 255])
        })
        .collect()
}

/// Generates silence PCM buffer (f32le format).
///
/// Returns `duration_secs * sample_rate * channels * 4` bytes of zeros.
pub fn generate_silence_pcm(duration_secs: f64, sample_rate: u32, channels: u32) -> Vec<u8> {
    let sample_count = (duration_secs * sample_rate as f64) as usize;
    let bytes_per_sample = channels as usize * 4; // f32le = 4 bytes per channel
    vec![0u8; sample_count * bytes_per_sample]
}

/// Generates a sine wave PCM buffer (f32le format).
///
/// Returns `duration_secs * sample_rate * channels * 4` bytes
/// containing a sine wave at the given frequency.
pub fn generate_sine_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    frequency: f64,
) -> Vec<u8> {
    let sample_count = (duration_secs * sample_rate as f64) as usize;
    let bytes_per_sample = channels as usize * 4;
    let mut buffer = vec![0u8; sample_count * bytes_per_sample];

    for i in 0..sample_count {
        let t = i as f64 / sample_rate as f64;
        let value = (2.0 * std::f64::consts::PI * frequency * t).sin() as f32;
        let offset = i * bytes_per_sample;
        for ch in 0..channels as usize {
            let bytes = value.to_le_bytes();
            let start = offset + ch * 4;
            buffer[start..start + 4].copy_from_slice(&bytes);
        }
    }
    buffer
}

/// Probes a file and returns the `ProbeResult`.
///
/// Panics if probing fails (useful in tests where probe failure
/// indicates a real problem).
pub fn probe(path: &Path) -> ProbeResult {
    probe_file(path).unwrap_or_else(|e| panic!("Failed to probe {}: {e}", path.display()))
}

/// Asserts that a probe result matches expected properties.
///
/// Checks video codec, audio codec, dimensions, and duration
/// with appropriate tolerances.
pub fn assert_metadata_matches(actual: &ProbeResult, expected: &OutputExpectation, label: &str) {
    // Video codec
    if let Some(ref codec) = actual.video_codec {
        let expected_name = match expected.video_codec {
            VideoCodec::H264 => "h264",
            VideoCodec::H265 => "hevc",
            VideoCodec::VP9 => "vp9",
            VideoCodec::AV1 => "av1",
        };
        assert!(
            codec == expected_name,
            "{label}: video codec mismatch: expected {expected_name}, got {codec}"
        );
    }

    // Dimensions
    if let Some((w, h)) = actual.dimensions {
        assert_eq!(
            w, expected.width,
            "{label}: width mismatch: expected {}, got {w}",
            expected.width
        );
        assert_eq!(
            h, expected.height,
            "{label}: height mismatch: expected {}, got {h}",
            expected.height
        );
    }

    // Audio codec
    if let Some(expected_ac) = expected.audio_codec {
        if let Some(ref codec) = actual.audio_codec {
            let expected_name = match expected_ac {
                AudioCodec::AAC => "aac",
                AudioCodec::Opus => "opus",
            };
            assert!(
                codec == expected_name,
                "{label}: audio codec mismatch: expected {expected_name}, got {codec}"
            );
        }
    }

    // Duration (within tolerance)
    if let Some(duration) = actual.duration_secs {
        let diff = (duration - expected.duration_secs).abs();
        assert!(
            diff < 0.1,
            "{label}: duration mismatch: expected {:.3}s, got {:.3}s (diff: {:.3}s)",
            expected.duration_secs,
            duration,
            diff
        );
    }
}

/// Asserts that a file exists and is non-empty.
pub fn assert_file_exists_and_non_empty(path: &Path, label: &str) {
    assert!(
        path.exists(),
        "{label}: output file does not exist: {}",
        path.display()
    );
    let metadata =
        std::fs::metadata(path).unwrap_or_else(|e| panic!("{label}: failed to stat {path:?}: {e}"));
    assert!(
        metadata.len() > 0,
        "{label}: output file is empty: {}",
        path.display()
    );
}

/// Returns the probe result for a file, or None if probing fails.
///
/// Useful for tests that want to check properties but handle
/// probe failures gracefully.
pub fn try_probe(path: &Path) -> Option<ProbeResult> {
    probe_file(path).ok()
}
