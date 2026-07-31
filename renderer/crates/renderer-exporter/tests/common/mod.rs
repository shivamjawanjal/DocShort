//! Shared test utilities for renderer-exporter integration tests.
//!
//! Provides helpers for generating test frames, PCM audio, and
//! export configurations used by all integration test modules.
//!
//! # Note
//!
//! `#[allow(dead_code)]` is required because each test file is compiled
//! as a separate crate and only sees its own usage of these public helpers.

#![allow(dead_code)]

use std::path::Path;

use renderer_encoder::codec::{AudioCodec, VideoCodec};
use renderer_encoder::config::EncoderConfig;
use renderer_encoder::container::ContainerFormat;

// ---------------------------------------------------------------------------
// Frame generators
// ---------------------------------------------------------------------------

/// Generate a solid-color RGBA frame buffer.
///
/// # Panics
///
/// Panics if `width * height` overflows `usize`.
pub fn generate_rgba_frame(width: u32, height: u32, color: [u8; 4]) -> Vec<u8> {
    let pixel_count = (width as usize).checked_mul(height as usize).unwrap();
    let size = pixel_count.checked_mul(4).unwrap();
    let mut buf = Vec::with_capacity(size);
    for _ in 0..pixel_count {
        buf.extend_from_slice(&color);
    }
    buf
}

/// Generate a gradient RGBA frame buffer.
///
/// The gradient varies from top-left (red-ish) to bottom-right (blue-ish).
///
/// # Panics
///
/// Panics if `width * height` overflows `usize`.
pub fn generate_gradient_frame(width: u32, height: u32) -> Vec<u8> {
    let pixel_count = (width as usize).checked_mul(height as usize).unwrap();
    let size = pixel_count.checked_mul(4).unwrap();
    let mut buf = Vec::with_capacity(size);
    for y in 0..height {
        for x in 0..width {
            let r = (x as f32 / width.max(1) as f32 * 255.0) as u8;
            let g = (y as f32 / height.max(1) as f32 * 255.0) as u8;
            let b = ((x + y) as f32 / (width + height).max(1) as f32 * 255.0) as u8;
            buf.extend_from_slice(&[r, g, b, 255]);
        }
    }
    buf
}

// ---------------------------------------------------------------------------
// PCM audio generator
// ---------------------------------------------------------------------------

/// Generate f32le PCM audio (sine wave) as raw bytes.
///
/// Each sample is a 32-bit little-endian float. The returned `Vec<u8>`
/// has length `duration_secs * sample_rate * channels * 4`.
pub fn generate_test_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    frequency: f64,
) -> Vec<u8> {
    let total_samples = (duration_secs * sample_rate as f64).ceil() as usize;
    let num_frames = total_samples.max(1);
    let mut buf = Vec::with_capacity(num_frames * channels as usize * 4);

    for i in 0..num_frames {
        let t = i as f64 / sample_rate as f64;
        let sample = (2.0 * std::f64::consts::PI * frequency * t).sin() as f32;
        let bytes = sample.to_le_bytes();
        for _ in 0..channels {
            buf.extend_from_slice(&bytes);
        }
    }
    buf
}

// ---------------------------------------------------------------------------
// ExportConfig helpers
// ---------------------------------------------------------------------------

/// Create a minimal `ExportConfig` suitable for integration testing.
///
/// Uses H.264 + AAC + MP4 at 320×240, 10 fps — small and fast to encode.
pub fn test_export_config(output_path: &Path) -> renderer_exporter::config::ExportConfig {
    let mut encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
    encoder.video.width = 320;
    encoder.video.height = 240;
    encoder.video.fps = 10;
    encoder.video.crf = 30; // fast encode
    renderer_exporter::config::ExportConfig::with_encoder(encoder, output_path.to_path_buf())
}

/// Create a test export config that disables sidecar generation.
pub fn test_export_config_no_sidecars(
    output_path: &Path,
) -> renderer_exporter::config::ExportConfig {
    let mut cfg = test_export_config(output_path);
    cfg.write_sidecars = false;
    cfg.write_render_log = false;
    cfg
}

// ---------------------------------------------------------------------------
// Environment checks
// ---------------------------------------------------------------------------

/// Returns `true` if the `ffmpeg` binary is available on the system PATH.
pub fn ffmpeg_available() -> bool {
    which::which("ffmpeg").is_ok()
}

/// Returns `true` if the `ffprobe` binary is available on the system PATH.
pub fn ffprobe_available() -> bool {
    which::which("ffprobe").is_ok()
}
