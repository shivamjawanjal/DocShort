//! Video and audio codec definitions with FFmpeg flag mapping.
//!
//! Provides type-safe codec selection via [`VideoCodec`] and [`AudioCodec`]
//! enums. Each codec variant knows its FFmpeg encoder name, default CRF
//! value, CRF range, and compatible pixel formats.
//!
//! This module is standalone — it imports nothing from other encoder
//! modules.

use renderer_core::error::RenderError;

/// Supported video codecs.
///
/// Each variant maps to an FFmpeg encoder and carries codec-specific
/// configuration (CRF defaults, flag requirements).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum VideoCodec {
    /// H.264 / AVC — broadest compatibility.
    H264,
    /// H.265 / HEVC — better compression, requires `hvc1` tag for MOV.
    H265,
    /// VP9 — native WebM codec, good for web delivery.
    VP9,
    /// AV1 — next-generation codec, best compression.
    AV1,
}

impl VideoCodec {
    /// Returns the FFmpeg encoder name for this codec.
    pub fn ffmpeg_encoder(&self) -> &'static str {
        match self {
            VideoCodec::H264 => "libx264",
            VideoCodec::H265 => "libx265",
            VideoCodec::VP9 => "libvpx-vp9",
            VideoCodec::AV1 => "libsvtav1",
        }
    }

    /// Returns the FFmpeg pixel format string for the output.
    ///
    /// All codecs currently target `yuv420p` for broad compatibility.
    pub fn output_pix_fmt(&self) -> &'static str {
        match self {
            VideoCodec::H264 | VideoCodec::H265 | VideoCodec::VP9 | VideoCodec::AV1 => "yuv420p",
        }
    }

    /// Returns the default CRF value for this codec.
    pub fn default_crf(&self) -> u32 {
        match self {
            VideoCodec::H264 => 23,
            VideoCodec::H265 => 28,
            VideoCodec::VP9 => 31,
            VideoCodec::AV1 => 50,
        }
    }

    /// Returns the maximum valid CRF value for this codec.
    pub fn max_crf(&self) -> u32 {
        match self {
            VideoCodec::H264 | VideoCodec::H265 => 51,
            VideoCodec::VP9 | VideoCodec::AV1 => 63,
        }
    }

    /// Returns the FFmpeg flag required for this codec, if any.
    ///
    /// - H.265 requires `-tag:v hvc1` for Apple QuickTime compatibility.
    /// - VP9 requires `-b:v 0` for CRF mode.
    /// - AV1 requires `-svtav1-params preset=N` for quality control.
    pub fn required_video_flags(&self) -> Vec<&'static str> {
        match self {
            VideoCodec::H264 => vec![],
            VideoCodec::H265 => vec!["-tag:v", "hvc1"],
            VideoCodec::VP9 => vec!["-b:v", "0", "-row-mt", "1"],
            VideoCodec::AV1 => vec!["-movflags", "+faststart"],
        }
    }

    /// Maps a user-facing preset name to the FFmpeg codec-specific flag.
    ///
    /// For H.264/H.265, the preset name is passed directly to `-preset`.
    /// For VP9, it maps to `-cpu-used` (inverse scale).
    /// For AV1, it maps to SVT-AV1 `-preset` (inverse scale).
    pub fn preset_to_flags(&self, preset: &str) -> Vec<String> {
        match self {
            VideoCodec::H264 | VideoCodec::H265 => {
                vec![preset.to_string()]
            }
            VideoCodec::VP9 => {
                let cpu_used = preset_name_to_cpu_used(preset);
                vec![cpu_used.to_string()]
            }
            VideoCodec::AV1 => {
                let svt_preset = preset_name_to_svt_preset(preset);
                vec![format!("preset={svt_preset}")]
            }
        }
    }

    /// Returns the FFmpeg `-preset` flag name for this codec.
    ///
    /// - H.264/H.265: `-preset`
    /// - VP9: `-cpu-used`
    /// - AV1: (passed inside `-svtav1-params`)
    pub fn preset_flag_name(&self) -> &'static str {
        match self {
            VideoCodec::H264 | VideoCodec::H265 => "-preset",
            VideoCodec::VP9 => "-cpu-used",
            VideoCodec::AV1 => "-preset", // used inside -svtav1-params
        }
    }

    /// Returns whether this codec requires the `-movflags +faststart` flag.
    pub fn requires_faststart(&self) -> bool {
        matches!(self, VideoCodec::H264 | VideoCodec::H265 | VideoCodec::AV1)
    }
}

/// Returns a human-readable name for the codec.
impl std::fmt::Display for VideoCodec {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            VideoCodec::H264 => write!(f, "H.264"),
            VideoCodec::H265 => write!(f, "H.265"),
            VideoCodec::VP9 => write!(f, "VP9"),
            VideoCodec::AV1 => write!(f, "AV1"),
        }
    }
}

/// Parses a codec name string into a [`VideoCodec`].
///
/// # Errors
///
/// Returns `RenderError::Validation` if the name is not recognized.
pub fn parse_video_codec(name: &str) -> Result<VideoCodec, RenderError> {
    match name.to_lowercase().as_str() {
        "h264" | "h.264" | "avc" | "libx264" => Ok(VideoCodec::H264),
        "h265" | "h.265" | "hevc" | "libx265" => Ok(VideoCodec::H265),
        "vp9" | "libvpx-vp9" => Ok(VideoCodec::VP9),
        "av1" | "libsvtav1" => Ok(VideoCodec::AV1),
        _ => Err(RenderError::Validation {
            message: format!("Unknown video codec: {name}"),
            stage: "encode_validate".into(),
            path: None,
        }),
    }
}

/// Supported audio codecs.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum AudioCodec {
    /// AAC — default for MP4/MOV containers.
    AAC,
    /// Opus — optimized for web, required for WebM audio.
    Opus,
}

impl AudioCodec {
    /// Returns the FFmpeg encoder name for this codec.
    pub fn ffmpeg_encoder(&self) -> &'static str {
        match self {
            AudioCodec::AAC => "aac",
            AudioCodec::Opus => "libopus",
        }
    }

    /// Returns the default bitrate in bits per second for this codec.
    pub fn default_bitrate(&self) -> u32 {
        match self {
            AudioCodec::AAC => 192_000,
            AudioCodec::Opus => 128_000,
        }
    }

    /// Returns additional FFmpeg flags for this codec, if any.
    pub fn extra_flags(&self) -> Vec<&'static str> {
        match self {
            AudioCodec::AAC => vec![],
            AudioCodec::Opus => vec!["-vbr", "on"],
        }
    }
}

impl std::fmt::Display for AudioCodec {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            AudioCodec::AAC => write!(f, "AAC"),
            AudioCodec::Opus => write!(f, "Opus"),
        }
    }
}

/// Parses an audio codec name string into an [`AudioCodec`].
///
/// # Errors
///
/// Returns `RenderError::Validation` if the name is not recognized.
pub fn parse_audio_codec(name: &str) -> Result<AudioCodec, RenderError> {
    match name.to_lowercase().as_str() {
        "aac" | "libfdk_aac" => Ok(AudioCodec::AAC),
        "opus" | "libopus" => Ok(AudioCodec::Opus),
        _ => Err(RenderError::Validation {
            message: format!("Unknown audio codec: {name}"),
            stage: "encode_validate".into(),
            path: None,
        }),
    }
}

/// Converts a human-readable preset name to VP9 `-cpu-used` value.
///
/// VP9 speed scale is inverted: `ultrafast` maps to 8 (fastest),
/// `veryslow` maps to 0 (slowest, best quality).
fn preset_name_to_cpu_used(preset: &str) -> u32 {
    match preset.to_lowercase().as_str() {
        "ultrafast" => 8,
        "superfast" => 7,
        "veryfast" => 6,
        "faster" => 5,
        "fast" => 4,
        "medium" => 3,
        "slow" => 2,
        "slower" => 1,
        "veryslow" => 0,
        _ => 3, // default to medium-equivalent
    }
}

/// Converts a human-readable preset name to SVT-AV1 preset value.
///
/// SVT-AV1 speed scale is inverted: `ultrafast` maps to 12 (fastest),
/// `veryslow` maps to 0 (slowest, best quality).
fn preset_name_to_svt_preset(preset: &str) -> u32 {
    match preset.to_lowercase().as_str() {
        "ultrafast" => 12,
        "superfast" => 11,
        "veryfast" => 10,
        "faster" => 8,
        "fast" => 6,
        "medium" => 5,
        "slow" => 4,
        "slower" => 3,
        "veryslow" => 0,
        _ => 5, // default to medium-equivalent
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // --- VideoCodec tests ---

    #[test]
    fn h264_encoder_name() {
        assert_eq!(VideoCodec::H264.ffmpeg_encoder(), "libx264");
    }

    #[test]
    fn h265_encoder_name() {
        assert_eq!(VideoCodec::H265.ffmpeg_encoder(), "libx265");
    }

    #[test]
    fn vp9_encoder_name() {
        assert_eq!(VideoCodec::VP9.ffmpeg_encoder(), "libvpx-vp9");
    }

    #[test]
    fn av1_encoder_name() {
        assert_eq!(VideoCodec::AV1.ffmpeg_encoder(), "libsvtav1");
    }

    #[test]
    fn all_codecs_output_yuv420p() {
        let codecs = [
            VideoCodec::H264,
            VideoCodec::H265,
            VideoCodec::VP9,
            VideoCodec::AV1,
        ];
        for codec in &codecs {
            assert_eq!(codec.output_pix_fmt(), "yuv420p");
        }
    }

    #[test]
    fn default_crf_values() {
        assert_eq!(VideoCodec::H264.default_crf(), 23);
        assert_eq!(VideoCodec::H265.default_crf(), 28);
        assert_eq!(VideoCodec::VP9.default_crf(), 31);
        assert_eq!(VideoCodec::AV1.default_crf(), 50);
    }

    #[test]
    fn max_crf_values() {
        assert_eq!(VideoCodec::H264.max_crf(), 51);
        assert_eq!(VideoCodec::H265.max_crf(), 51);
        assert_eq!(VideoCodec::VP9.max_crf(), 63);
        assert_eq!(VideoCodec::AV1.max_crf(), 63);
    }

    #[test]
    fn h265_requires_hvc1_tag() {
        let flags = VideoCodec::H265.required_video_flags();
        assert!(flags.contains(&"-tag:v"));
        assert!(flags.contains(&"hvc1"));
    }

    #[test]
    fn vp9_requires_bv0() {
        let flags = VideoCodec::VP9.required_video_flags();
        assert!(flags.contains(&"-b:v"));
        assert!(flags.contains(&"0"));
    }

    #[test]
    fn preset_mapping_h264() {
        let flags = VideoCodec::H264.preset_to_flags("slow");
        assert_eq!(flags, vec!["slow"]);
    }

    #[test]
    fn preset_mapping_vp9() {
        let flags = VideoCodec::VP9.preset_to_flags("medium");
        assert_eq!(flags, vec!["3"]);
    }

    #[test]
    fn preset_mapping_av1() {
        let flags = VideoCodec::AV1.preset_to_flags("medium");
        assert_eq!(flags, vec!["preset=5"]);
    }

    #[test]
    fn h264_h265_av1_require_faststart() {
        assert!(VideoCodec::H264.requires_faststart());
        assert!(VideoCodec::H265.requires_faststart());
        assert!(!VideoCodec::VP9.requires_faststart());
        assert!(VideoCodec::AV1.requires_faststart());
    }

    // --- AudioCodec tests ---

    #[test]
    fn aac_encoder_name() {
        assert_eq!(AudioCodec::AAC.ffmpeg_encoder(), "aac");
    }

    #[test]
    fn opus_encoder_name() {
        assert_eq!(AudioCodec::Opus.ffmpeg_encoder(), "libopus");
    }

    #[test]
    fn aac_default_bitrate() {
        assert_eq!(AudioCodec::AAC.default_bitrate(), 192_000);
    }

    #[test]
    fn opus_default_bitrate() {
        assert_eq!(AudioCodec::Opus.default_bitrate(), 128_000);
    }

    #[test]
    fn opus_extra_flags_include_vbr() {
        let flags = AudioCodec::Opus.extra_flags();
        assert!(flags.contains(&"-vbr"));
        assert!(flags.contains(&"on"));
    }

    #[test]
    fn aac_no_extra_flags() {
        let flags = AudioCodec::AAC.extra_flags();
        assert!(flags.is_empty());
    }

    // --- parse_video_codec tests ---

    #[test]
    fn parse_h264_variants() {
        assert_eq!(parse_video_codec("h264").unwrap(), VideoCodec::H264);
        assert_eq!(parse_video_codec("H.264").unwrap(), VideoCodec::H264);
        assert_eq!(parse_video_codec("avc").unwrap(), VideoCodec::H264);
        assert_eq!(parse_video_codec("libx264").unwrap(), VideoCodec::H264);
    }

    #[test]
    fn parse_h265_variants() {
        assert_eq!(parse_video_codec("h265").unwrap(), VideoCodec::H265);
        assert_eq!(parse_video_codec("H.265").unwrap(), VideoCodec::H265);
        assert_eq!(parse_video_codec("hevc").unwrap(), VideoCodec::H265);
    }

    #[test]
    fn parse_vp9_variants() {
        assert_eq!(parse_video_codec("vp9").unwrap(), VideoCodec::VP9);
        assert_eq!(parse_video_codec("libvpx-vp9").unwrap(), VideoCodec::VP9);
    }

    #[test]
    fn parse_av1_variants() {
        assert_eq!(parse_video_codec("av1").unwrap(), VideoCodec::AV1);
        assert_eq!(parse_video_codec("libsvtav1").unwrap(), VideoCodec::AV1);
    }

    #[test]
    fn parse_unknown_video_codec_fails() {
        let result = parse_video_codec("mpeg2");
        assert!(result.is_err());
    }

    // --- parse_audio_codec tests ---

    #[test]
    fn parse_aac() {
        assert_eq!(parse_audio_codec("aac").unwrap(), AudioCodec::AAC);
    }

    #[test]
    fn parse_opus() {
        assert_eq!(parse_audio_codec("opus").unwrap(), AudioCodec::Opus);
        assert_eq!(parse_audio_codec("libopus").unwrap(), AudioCodec::Opus);
    }

    #[test]
    fn parse_unknown_audio_codec_fails() {
        let result = parse_audio_codec("mp3");
        assert!(result.is_err());
    }

    // --- Display tests ---

    #[test]
    fn video_codec_display() {
        assert_eq!(VideoCodec::H264.to_string(), "H.264");
        assert_eq!(VideoCodec::H265.to_string(), "H.265");
        assert_eq!(VideoCodec::VP9.to_string(), "VP9");
        assert_eq!(VideoCodec::AV1.to_string(), "AV1");
    }

    #[test]
    fn audio_codec_display() {
        assert_eq!(AudioCodec::AAC.to_string(), "AAC");
        assert_eq!(AudioCodec::Opus.to_string(), "Opus");
    }

    // --- Architecture compliance ---

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "codec.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "codec.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "codec.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "codec.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "codec.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "codec.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "codec.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("codec.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "codec.rs must not contain FIXME in production code"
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
