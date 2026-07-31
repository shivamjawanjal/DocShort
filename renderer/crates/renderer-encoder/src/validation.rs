//! Encoding parameter validation and output verification.
//!
//! Provides pre-flight validation of encoding parameters (codec/container
//! compatibility, CRF ranges, resolution constraints) and post-encode
//! output validation via FFmpeg probing.
//!
//! # Architecture
//!
//! - [`validate_encoding_params`] catches errors before spawning FFmpeg.
//! - [`validate_output`] verifies the output file after encoding.
//! - The codec/container compatibility matrix is the single source of
//!   truth for which combinations are valid.

use std::path::Path;

use crate::codec::{AudioCodec, VideoCodec};
use crate::config::{AudioEncodeConfig, VideoEncodeConfig};
use crate::container::ContainerFormat;
use renderer_core::error::RenderError;

/// Validates encoding parameters before spawning FFmpeg.
///
/// Checks:
/// - Width and height are > 0
/// - Width and height are even (for H.264/H.265)
/// - FPS > 0 and ≤ 240
/// - CRF within valid range for the codec
/// - Preset name is recognized
/// - Audio sample rate > 0
/// - Audio channels > 0 and ≤ 8
/// - Audio bitrate > 0
/// - Codec/container compatibility (e.g., Opus in MP4 is invalid)
/// - GIF container has no audio
///
/// # Errors
///
/// Returns `RenderError::Validation` with a descriptive message.
pub fn validate_encoding_params(
    video: &VideoEncodeConfig,
    audio: &AudioEncodeConfig,
    video_codec: VideoCodec,
    audio_codec: Option<AudioCodec>,
    container: ContainerFormat,
) -> Result<(), RenderError> {
    // --- Resolution validation ---
    if video.width == 0 {
        return Err(RenderError::Validation {
            message: "Video width must be greater than 0".into(),
            stage: "encode_validate".into(),
            path: None,
        });
    }
    if video.height == 0 {
        return Err(RenderError::Validation {
            message: "Video height must be greater than 0".into(),
            stage: "encode_validate".into(),
            path: None,
        });
    }

    // H.264/H.265 require even dimensions (YCbCr 4:2:0)
    if matches!(video_codec, VideoCodec::H264 | VideoCodec::H265) {
        if !video.width.is_multiple_of(2) {
            return Err(RenderError::Validation {
                message: format!(
                    "Width {} is not even. H.264/H.265 require even dimensions for YCbCr 4:2:0",
                    video.width
                ),
                stage: "encode_validate".into(),
                path: None,
            });
        }
        if !video.height.is_multiple_of(2) {
            return Err(RenderError::Validation {
                message: format!(
                    "Height {} is not even. H.264/H.265 require even dimensions for YCbCr 4:2:0",
                    video.height
                ),
                stage: "encode_validate".into(),
                path: None,
            });
        }
    }

    // --- FPS validation ---
    if video.fps == 0 {
        return Err(RenderError::Validation {
            message: "Frame rate must be greater than 0".into(),
            stage: "encode_validate".into(),
            path: None,
        });
    }
    if video.fps > 240 {
        return Err(RenderError::Validation {
            message: format!(
                "Frame rate {} exceeds maximum supported value of 240 fps",
                video.fps
            ),
            stage: "encode_validate".into(),
            path: None,
        });
    }

    // --- CRF validation ---
    if video.crf > video_codec.max_crf() {
        return Err(RenderError::Validation {
            message: format!(
                "CRF {} exceeds maximum {} for {}",
                video.crf,
                video_codec.max_crf(),
                video_codec
            ),
            stage: "encode_validate".into(),
            path: None,
        });
    }

    // --- Preset validation ---
    if !is_valid_preset(&video.preset) {
        return Err(RenderError::Validation {
            message: format!(
                "Unknown preset '{}'. Valid presets: ultrafast, superfast, veryfast, \
                 faster, fast, medium, slow, slower, veryslow",
                video.preset
            ),
            stage: "encode_validate".into(),
            path: None,
        });
    }

    // --- Audio validation ---
    if audio_codec.is_some() {
        if container == ContainerFormat::GIF {
            return Err(RenderError::Validation {
                message: "GIF container does not support audio tracks".into(),
                stage: "encode_validate".into(),
                path: None,
            });
        }

        if audio.sample_rate == 0 {
            return Err(RenderError::Validation {
                message: "Audio sample rate must be greater than 0".into(),
                stage: "encode_validate".into(),
                path: None,
            });
        }
        if audio.channels == 0 {
            return Err(RenderError::Validation {
                message: "Audio channels must be greater than 0".into(),
                stage: "encode_validate".into(),
                path: None,
            });
        }
        if audio.channels > 8 {
            return Err(RenderError::Validation {
                message: format!("Audio channels {} exceeds maximum of 8", audio.channels),
                stage: "encode_validate".into(),
                path: None,
            });
        }
        if audio.bitrate == 0 {
            return Err(RenderError::Validation {
                message: "Audio bitrate must be greater than 0".into(),
                stage: "encode_validate".into(),
                path: None,
            });
        }
    }

    // --- Codec/container compatibility ---
    validate_codec_container_compat(video_codec, audio_codec, container)?;

    Ok(())
}

/// Validates that a video/audio codec combination is compatible with
/// the target container format.
///
/// # Codec/Container Compatibility Matrix
///
/// | Container | Video Codecs        | Audio Codecs  |
/// |-----------|---------------------|---------------|
/// | MP4       | H.264, H.265, AV1   | AAC           |
/// | MOV       | H.264, H.265        | AAC           |
/// | WebM      | VP9, AV1            | Opus          |
/// | GIF       | (any)               | (none)        |
///
/// # Errors
///
/// Returns `RenderError::Validation` if the combination is invalid.
fn validate_codec_container_compat(
    video_codec: VideoCodec,
    audio_codec: Option<AudioCodec>,
    container: ContainerFormat,
) -> Result<(), RenderError> {
    // Video codec compatibility
    let video_ok = match container {
        ContainerFormat::MP4 => matches!(
            video_codec,
            VideoCodec::H264 | VideoCodec::H265 | VideoCodec::AV1
        ),
        ContainerFormat::MOV => matches!(video_codec, VideoCodec::H264 | VideoCodec::H265),
        ContainerFormat::WebM => matches!(video_codec, VideoCodec::VP9 | VideoCodec::AV1),
        ContainerFormat::GIF => true, // GIF accepts any video codec (re-encodes via filter)
    };

    if !video_ok {
        return Err(RenderError::Validation {
            message: format!(
                "{} video codec is not compatible with {} container",
                video_codec, container
            ),
            stage: "encode_validate".into(),
            path: None,
        });
    }

    // Audio codec compatibility
    if let Some(ac) = audio_codec {
        let audio_ok = match container {
            ContainerFormat::MP4 => matches!(ac, AudioCodec::AAC),
            ContainerFormat::MOV => matches!(ac, AudioCodec::AAC),
            ContainerFormat::WebM => matches!(ac, AudioCodec::Opus),
            ContainerFormat::GIF => false, // GIF has no audio
        };

        if !audio_ok {
            return Err(RenderError::Validation {
                message: format!(
                    "{} audio codec is not compatible with {} container",
                    ac, container
                ),
                stage: "encode_validate".into(),
                path: None,
            });
        }
    }

    Ok(())
}

/// Expected properties of the output file for validation.
#[derive(Debug, Clone)]
pub struct OutputExpectation {
    /// Expected video codec.
    pub video_codec: VideoCodec,
    /// Expected video width.
    pub width: u32,
    /// Expected video height.
    pub height: u32,
    /// Expected audio codec (None for video-only output).
    pub audio_codec: Option<AudioCodec>,
    /// Expected duration in seconds.
    pub duration_secs: f64,
}

/// Validates an output file against expected properties.
///
/// Uses `ffprobe` to probe the output file and compares:
/// - File exists and is non-empty
/// - Video codec matches expected
/// - Resolution matches expected
/// - Audio codec matches expected (if present)
/// - Duration is within tolerance (±0.02s)
///
/// # Errors
///
/// Returns `RenderError::Io` if the file doesn't exist or can't be read.
/// Returns `RenderError::Ffmpeg` if probing fails or properties don't match.
pub fn validate_output(
    output_path: &Path,
    expected: &OutputExpectation,
) -> Result<(), RenderError> {
    // File existence check
    let metadata = std::fs::metadata(output_path).map_err(|e| RenderError::Io {
        message: format!(
            "Output file not found or inaccessible: {}",
            output_path.display()
        ),
        stage: "encode_output_validate".into(),
        path: Some(output_path.display().to_string()),
        source: Some(e),
    })?;

    if metadata.len() == 0 {
        return Err(RenderError::Io {
            message: format!("Output file is empty: {}", output_path.display()),
            stage: "encode_output_validate".into(),
            path: Some(output_path.display().to_string()),
            source: None,
        });
    }

    // Probe the file
    let probe = crate::ffmpeg::probe_file(output_path)?;

    // Validate video codec
    if let Some(ref stream) = probe.video_codec {
        if stream != &expected.video_codec.ffmpeg_encoder().replace("lib", "") {
            // Allow partial match (e.g., "h264" matches "libx264")
            let expected_name = match expected.video_codec {
                VideoCodec::H264 => "h264",
                VideoCodec::H265 => "hevc",
                VideoCodec::VP9 => "vp9",
                VideoCodec::AV1 => "av1",
            };
            if stream != expected_name {
                return Err(RenderError::Ffmpeg {
                    message: format!(
                        "Output video codec mismatch: expected {}, got {}",
                        expected_name, stream
                    ),
                    stage: "encode_output_validate".into(),
                    exit_code: None,
                });
            }
        }
    }

    // Validate resolution
    if let Some((w, h)) = probe.dimensions {
        if w != expected.width || h != expected.height {
            return Err(RenderError::Ffmpeg {
                message: format!(
                    "Output resolution mismatch: expected {}x{}, got {}x{}",
                    expected.width, expected.height, w, h
                ),
                stage: "encode_output_validate".into(),
                exit_code: None,
            });
        }
    }

    // Validate audio codec
    if let Some(expected_ac) = expected.audio_codec {
        if let Some(ref stream) = probe.audio_codec {
            let expected_name = match expected_ac {
                AudioCodec::AAC => "aac",
                AudioCodec::Opus => "opus",
            };
            if stream != expected_name {
                return Err(RenderError::Ffmpeg {
                    message: format!(
                        "Output audio codec mismatch: expected {}, got {}",
                        expected_name, stream
                    ),
                    stage: "encode_output_validate".into(),
                    exit_code: None,
                });
            }
        }
    }

    // Validate duration (within ±0.02s tolerance)
    if let Some(duration) = probe.duration_secs {
        let diff = (duration - expected.duration_secs).abs();
        if diff > 0.02 {
            return Err(RenderError::Ffmpeg {
                message: format!(
                    "Output duration mismatch: expected {:.3}s, got {:.3}s (diff: {:.3}s)",
                    expected.duration_secs, duration, diff
                ),
                stage: "encode_output_validate".into(),
                exit_code: None,
            });
        }
    }

    Ok(())
}

/// Checks if a preset name is valid.
fn is_valid_preset(preset: &str) -> bool {
    matches!(
        preset.to_lowercase().as_str(),
        "ultrafast"
            | "superfast"
            | "veryfast"
            | "faster"
            | "fast"
            | "medium"
            | "slow"
            | "slower"
            | "veryslow"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    // --- validate_encoding_params tests ---

    fn valid_video() -> VideoEncodeConfig {
        VideoEncodeConfig {
            width: 1920,
            height: 1080,
            fps: 24,
            crf: 23,
            preset: "medium".into(),
            pixel_format: "rgba".into(),
        }
    }

    fn valid_audio() -> AudioEncodeConfig {
        AudioEncodeConfig {
            sample_rate: 44100,
            channels: 2,
            bitrate: 192_000,
        }
    }

    #[test]
    fn valid_h264_aac_mp4() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_ok());
    }

    #[test]
    fn valid_h265_aac_mov() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::H265,
            Some(AudioCodec::AAC),
            ContainerFormat::MOV,
        );
        assert!(result.is_ok());
    }

    #[test]
    fn valid_vp9_opus_webm() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::VP9,
            Some(AudioCodec::Opus),
            ContainerFormat::WebM,
        );
        assert!(result.is_ok());
    }

    #[test]
    fn valid_av1_aac_mp4() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::AV1,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_ok());
    }

    // --- Error cases ---

    #[test]
    fn zero_width_fails() {
        let mut video = valid_video();
        video.width = 0;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn zero_height_fails() {
        let mut video = valid_video();
        video.height = 0;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn odd_width_h264_fails() {
        let mut video = valid_video();
        video.width = 1921;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn odd_height_h265_fails() {
        let mut video = valid_video();
        video.height = 1081;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H265,
            Some(AudioCodec::AAC),
            ContainerFormat::MOV,
        );
        assert!(result.is_err());
    }

    #[test]
    fn odd_dimensions_vp9_ok() {
        // VP9 only requires dimensions divisible by 2 (minimum),
        // but our validation doesn't enforce that for VP9
        let mut video = valid_video();
        video.width = 1921;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::VP9,
            Some(AudioCodec::Opus),
            ContainerFormat::WebM,
        );
        assert!(result.is_ok());
    }

    #[test]
    fn zero_fps_fails() {
        let mut video = valid_video();
        video.fps = 0;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn excessive_fps_fails() {
        let mut video = valid_video();
        video.fps = 300;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn crf_out_of_range_fails() {
        let mut video = valid_video();
        video.crf = 60; // H.264 max is 51
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn crf_at_max_h264_ok() {
        let mut video = valid_video();
        video.crf = 51;
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_ok());
    }

    #[test]
    fn invalid_preset_fails() {
        let mut video = valid_video();
        video.preset = "turbo".into();
        let result = validate_encoding_params(
            &video,
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn opus_in_mp4_fails() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::Opus),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn aac_in_webm_fails() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::VP9,
            Some(AudioCodec::AAC),
            ContainerFormat::WebM,
        );
        assert!(result.is_err());
    }

    #[test]
    fn vp9_in_mp4_video_incompatible() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::VP9,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn h264_in_webm_video_incompatible() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::Opus),
            ContainerFormat::WebM,
        );
        assert!(result.is_err());
    }

    #[test]
    fn gif_with_audio_fails() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::GIF,
        );
        assert!(result.is_err());
    }

    #[test]
    fn zero_sample_rate_fails() {
        let mut audio = valid_audio();
        audio.sample_rate = 0;
        let result = validate_encoding_params(
            &valid_video(),
            &audio,
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn zero_channels_fails() {
        let mut audio = valid_audio();
        audio.channels = 0;
        let result = validate_encoding_params(
            &valid_video(),
            &audio,
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn too_many_channels_fails() {
        let mut audio = valid_audio();
        audio.channels = 16;
        let result = validate_encoding_params(
            &valid_video(),
            &audio,
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    #[test]
    fn zero_audio_bitrate_fails() {
        let mut audio = valid_audio();
        audio.bitrate = 0;
        let result = validate_encoding_params(
            &valid_video(),
            &audio,
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_err());
    }

    // --- validate_codec_container_compat edge cases ---

    #[test]
    fn h265_in_mp4_ok() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::H265,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        );
        assert!(result.is_ok());
    }

    #[test]
    fn av1_in_webm_ok() {
        let result = validate_encoding_params(
            &valid_video(),
            &valid_audio(),
            VideoCodec::AV1,
            Some(AudioCodec::Opus),
            ContainerFormat::WebM,
        );
        assert!(result.is_ok());
    }

    // --- Architecture compliance ---

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "validation.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "validation.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "validation.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "validation.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "validation.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "validation.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "validation.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("validation.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "validation.rs must not contain FIXME in production code"
        );
    }

    /// Helper: extract production code (before #[cfg(test)]).
    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }
}
