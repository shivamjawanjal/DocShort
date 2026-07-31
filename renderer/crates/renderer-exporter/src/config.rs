//! Export configuration.
//!
//! Defines [`ExportConfig`] — the top-level configuration for the export
//! pipeline — and provides conversion functions from [`RenderConfig`] to
//! encoder-specific types.

use std::path::PathBuf;

use renderer_core::error::RenderError;
use renderer_core::project::RenderConfig;
use renderer_encoder::codec::{parse_audio_codec, parse_video_codec, AudioCodec, VideoCodec};
use renderer_encoder::config::EncoderConfig;
use renderer_encoder::container::ContainerFormat;

/// Configuration for the export pipeline.
///
/// Contains an [`EncoderConfig`] for encoding parameters plus
/// exporter-specific settings (output path, sidecar options).
///
/// Constructed from a [`RenderConfig`] via [`ExportConfig::from_render_config`]
/// or directly with an [`EncoderConfig`].
#[derive(Debug, Clone)]
#[non_exhaustive]
pub struct ExportConfig {
    /// Encoder configuration (video codec, audio codec, container,
    /// encoding quality parameters).
    pub encoder: EncoderConfig,
    /// Output file path.
    pub output_path: PathBuf,
    /// AITL source file path (optional, for sidecar copy).
    pub aitl_path: Option<PathBuf>,
    /// Whether to write sidecar files after finalization.
    pub write_sidecars: bool,
    /// Whether to write the render log after finalization.
    pub write_render_log: bool,
    /// Maximum wall-clock time in seconds for the entire export.
    ///
    /// If the export exceeds this duration, operations will return
    /// `RenderError::Timeout` and resources will be cleaned up.
    /// Default: 300 (5 minutes).
    pub timeout_seconds: u64,
}

impl ExportConfig {
    /// Create an `ExportConfig` from a `RenderConfig` and output path.
    ///
    /// Parses codec name strings into typed codec enums, infers the
    /// container format from the codec combination, and applies
    /// quality-based defaults for encoding parameters.
    ///
    /// The `quality` field in `RenderConfig` maps as follows:
    /// - `"low"` → CRF 28 (video), 128kbps (audio)
    /// - `"medium"` → CRF 23 (video), 192kbps (audio)
    /// - `"high"` → CRF 18 (video), 256kbps (audio)
    /// - unrecognized → defaults to `"medium"`
    pub fn from_render_config(
        config: &RenderConfig,
        output_path: PathBuf,
    ) -> Result<Self, RenderError> {
        let video_codec = parse_video_codec(&config.video_codec)?;
        let audio_codec = parse_audio_codec(&config.audio_codec)?;
        let container = infer_container(video_codec, Some(audio_codec))?;

        let mut encoder = EncoderConfig::new(video_codec, audio_codec, container);

        // Apply resolution from RenderConfig
        encoder.video.width = config.resolution.width;
        encoder.video.height = config.resolution.height;
        encoder.video.fps = config.fps;

        apply_quality_preset(&mut encoder, &config.quality);

        Ok(Self {
            encoder,
            output_path,
            aitl_path: None,
            write_sidecars: true,
            write_render_log: true,
            timeout_seconds: 300,
        })
    }

    /// Validate the export configuration.
    ///
    /// Delegates to [`renderer_encoder::validation::validate_encoding_params`]
    /// for codec/container compatibility and parameter range checks.
    ///
    /// Also verifies that the output path has a parent directory.
    pub fn validate(&self) -> Result<(), RenderError> {
        // Validate output path has a parent directory
        if self.output_path.parent().is_none() {
            return Err(RenderError::Validation {
                message: "Output path has no parent directory".into(),
                stage: "export_config".into(),
                path: Some(self.output_path.display().to_string()),
            });
        }

        // Delegate to encoder validation
        self.encoder.validate()
    }

    /// Create an `ExportConfig` with the given encoder config and output path.
    ///
    /// Sets sidecar and render log options to their defaults (`true`).
    pub fn with_encoder(encoder: EncoderConfig, output_path: PathBuf) -> Self {
        Self {
            encoder,
            output_path,
            aitl_path: None,
            write_sidecars: true,
            write_render_log: true,
            timeout_seconds: 300,
        }
    }
}

/// Infer the container format from codec combination.
///
/// Returns the most appropriate container for the given codec pair.
/// Returns an error for unsupported combinations (e.g., Opus in MP4).
pub(crate) fn infer_container(
    video: VideoCodec,
    audio: Option<AudioCodec>,
) -> Result<ContainerFormat, RenderError> {
    match (video, audio) {
        // H.264/H.265 with AAC → MP4
        (VideoCodec::H264 | VideoCodec::H265, Some(AudioCodec::AAC)) => Ok(ContainerFormat::MP4),
        // VP9 with Opus → WebM
        (VideoCodec::VP9, Some(AudioCodec::Opus)) => Ok(ContainerFormat::WebM),
        // AV1 with Opus → WebM
        (VideoCodec::AV1, Some(AudioCodec::Opus)) => Ok(ContainerFormat::WebM),
        // AV1 with AAC → MP4
        (VideoCodec::AV1, Some(AudioCodec::AAC)) => Ok(ContainerFormat::MP4),
        // Any video with no audio → GIF
        (_, None) => Ok(ContainerFormat::GIF),
        // Unsupported combinations
        _ => Err(RenderError::Validation {
            message: format!(
                "Unsupported codec combination: video={} audio={}",
                video,
                audio
                    .map(|a| a.to_string())
                    .unwrap_or_else(|| "none".into())
            ),
            stage: "export_config".into(),
            path: None,
        }),
    }
}

/// Apply quality-based defaults to the encoder configuration.
///
/// Maps the `quality` string from `RenderConfig` to encoding parameters:
/// - `"low"` → CRF 28, 128kbps audio
/// - `"medium"` or unrecognized → defaults from `EncoderConfig::new()`
/// - `"high"` → CRF 18, 256kbps audio
fn apply_quality_preset(encoder: &mut EncoderConfig, quality: &str) {
    match quality.to_lowercase().as_str() {
        "low" => {
            encoder.video.crf = 28;
            encoder.audio.bitrate = 128_000;
        }
        "high" => {
            encoder.video.crf = 18;
            encoder.audio.bitrate = 256_000;
        }
        // "medium" and unrecognized values use encoder defaults
        _ => {}
    }
}

/// Convert [`EncoderConfig`] fields to [`VideoConfig`](renderer_encoder::video::VideoConfig)
/// for `VideoEncoder::new()`.
///
/// Used by the Exporter in M2 to construct the video encoder.
#[allow(dead_code)]
pub(crate) fn video_config(encoder: &EncoderConfig) -> renderer_encoder::video::VideoConfig {
    renderer_encoder::video::VideoConfig {
        codec: encoder.video_codec,
        width: encoder.video.width,
        height: encoder.video.height,
        fps: encoder.video.fps,
        crf: encoder.video.crf,
        preset: encoder.video.preset.clone(),
        pixel_format: encoder.video.pixel_format.clone(),
        thread_count: encoder.thread_count,
        movflags: matches!(encoder.container, ContainerFormat::MP4),
    }
}

/// Convert [`EncoderConfig`] fields to [`AudioConfig`](renderer_encoder::audio_enc::AudioConfig)
/// for `AudioEncoder::new()`.
///
/// Used by the Exporter in M2 to construct the audio encoder.
#[allow(dead_code)]
pub(crate) fn audio_config(encoder: &EncoderConfig) -> renderer_encoder::audio_enc::AudioConfig {
    renderer_encoder::audio_enc::AudioConfig {
        codec: encoder.audio_codec,
        sample_rate: encoder.audio.sample_rate,
        channels: encoder.audio.channels,
        bitrate: encoder.audio.bitrate,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::project::Resolution;

    // ------------------------------------------------------------------
    // from_render_config tests
    // ------------------------------------------------------------------

    fn default_render_config() -> RenderConfig {
        RenderConfig {
            fps: 24,
            resolution: Resolution {
                width: 1920,
                height: 1080,
            },
            video_codec: "h264".into(),
            audio_codec: "aac".into(),
            quality: "medium".into(),
        }
    }

    #[test]
    fn from_render_config_h264_aac() {
        let rc = default_render_config();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("output.mp4")).unwrap();
        assert_eq!(config.encoder.video_codec, VideoCodec::H264);
        assert_eq!(config.encoder.audio_codec, AudioCodec::AAC);
        assert_eq!(config.encoder.container, ContainerFormat::MP4);
        assert_eq!(config.encoder.video.width, 1920);
        assert_eq!(config.encoder.video.height, 1080);
        assert_eq!(config.encoder.video.fps, 24);
        assert_eq!(config.output_path, PathBuf::from("output.mp4"));
    }

    #[test]
    fn from_render_config_quality_low() {
        let mut rc = default_render_config();
        rc.quality = "low".into();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        assert_eq!(config.encoder.video.crf, 28);
        assert_eq!(config.encoder.audio.bitrate, 128_000);
    }

    #[test]
    fn from_render_config_quality_high() {
        let mut rc = default_render_config();
        rc.quality = "high".into();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        assert_eq!(config.encoder.video.crf, 18);
        assert_eq!(config.encoder.audio.bitrate, 256_000);
    }

    #[test]
    fn from_render_config_quality_medium_uses_defaults() {
        let mut rc = default_render_config();
        rc.quality = "medium".into();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        // H.264 default CRF is 23
        assert_eq!(config.encoder.video.crf, 23);
        // AAC default bitrate is 192_000
        assert_eq!(config.encoder.audio.bitrate, 192_000);
    }

    #[test]
    fn from_render_config_unrecognized_quality_uses_defaults() {
        let mut rc = default_render_config();
        rc.quality = "production".into();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        assert_eq!(config.encoder.video.crf, 23);
        assert_eq!(config.encoder.audio.bitrate, 192_000);
    }

    #[test]
    fn from_render_config_vp9_opus() {
        let mut rc = default_render_config();
        rc.video_codec = "vp9".into();
        rc.audio_codec = "opus".into();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.webm")).unwrap();
        assert_eq!(config.encoder.video_codec, VideoCodec::VP9);
        assert_eq!(config.encoder.audio_codec, AudioCodec::Opus);
        assert_eq!(config.encoder.container, ContainerFormat::WebM);
    }

    #[test]
    fn from_render_config_invalid_codec() {
        let mut rc = default_render_config();
        rc.video_codec = "invalid_codec".into();
        let result = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4"));
        assert!(result.is_err());
    }

    #[test]
    fn from_render_config_sidecar_defaults() {
        let rc = default_render_config();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        assert!(config.write_sidecars);
        assert!(config.write_render_log);
        assert!(config.aitl_path.is_none());
    }

    // ------------------------------------------------------------------
    // validate tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_valid_config() {
        let rc = default_render_config();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        assert!(config.validate().is_ok());
    }

    #[test]
    fn validate_invalid_codec_container() {
        // Manually construct an invalid config: Opus in MP4
        // (from_render_config would fail at infer_container, so use with_encoder)
        let encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::Opus, ContainerFormat::MP4);
        let config = ExportConfig::with_encoder(encoder, PathBuf::from("out.mp4"));
        assert!(config.validate().is_err());
    }

    // ------------------------------------------------------------------
    // infer_container tests
    // ------------------------------------------------------------------

    #[test]
    fn infer_container_h264_aac() {
        let result = infer_container(VideoCodec::H264, Some(AudioCodec::AAC));
        assert_eq!(result.unwrap(), ContainerFormat::MP4);
    }

    #[test]
    fn infer_container_h265_aac() {
        let result = infer_container(VideoCodec::H265, Some(AudioCodec::AAC));
        assert_eq!(result.unwrap(), ContainerFormat::MP4);
    }

    #[test]
    fn infer_container_vp9_opus() {
        let result = infer_container(VideoCodec::VP9, Some(AudioCodec::Opus));
        assert_eq!(result.unwrap(), ContainerFormat::WebM);
    }

    #[test]
    fn infer_container_av1_opus() {
        let result = infer_container(VideoCodec::AV1, Some(AudioCodec::Opus));
        assert_eq!(result.unwrap(), ContainerFormat::WebM);
    }

    #[test]
    fn infer_container_av1_aac() {
        let result = infer_container(VideoCodec::AV1, Some(AudioCodec::AAC));
        assert_eq!(result.unwrap(), ContainerFormat::MP4);
    }

    #[test]
    fn infer_container_no_audio() {
        let result = infer_container(VideoCodec::H264, None);
        assert_eq!(result.unwrap(), ContainerFormat::GIF);
    }

    #[test]
    fn infer_container_unsupported() {
        // VP9 + AAC is unsupported
        let result = infer_container(VideoCodec::VP9, Some(AudioCodec::AAC));
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // apply_quality_preset tests
    // ------------------------------------------------------------------

    #[test]
    fn quality_low_sets_crf_28() {
        let mut encoder =
            EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        apply_quality_preset(&mut encoder, "low");
        assert_eq!(encoder.video.crf, 28);
        assert_eq!(encoder.audio.bitrate, 128_000);
    }

    #[test]
    fn quality_high_sets_crf_18() {
        let mut encoder =
            EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        apply_quality_preset(&mut encoder, "high");
        assert_eq!(encoder.video.crf, 18);
        assert_eq!(encoder.audio.bitrate, 256_000);
    }

    #[test]
    fn quality_medium_keeps_defaults() {
        let mut encoder =
            EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        let default_crf = encoder.video.crf;
        let default_bitrate = encoder.audio.bitrate;
        apply_quality_preset(&mut encoder, "medium");
        assert_eq!(encoder.video.crf, default_crf);
        assert_eq!(encoder.audio.bitrate, default_bitrate);
    }

    #[test]
    fn quality_case_insensitive() {
        let mut encoder =
            EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        apply_quality_preset(&mut encoder, "HIGH");
        assert_eq!(encoder.video.crf, 18);
    }

    // ------------------------------------------------------------------
    // video_config / audio_config bridge tests
    // ------------------------------------------------------------------

    #[test]
    fn video_config_bridge() {
        let mut rc = default_render_config();
        rc.resolution.width = 1280;
        rc.resolution.height = 720;
        rc.fps = 30;
        let export_config =
            ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        let vc = video_config(&export_config.encoder);
        assert_eq!(vc.width, 1280);
        assert_eq!(vc.height, 720);
        assert_eq!(vc.fps, 30);
        assert_eq!(vc.codec, VideoCodec::H264);
        assert!(vc.movflags); // MP4 → movflags = true
    }

    #[test]
    fn video_config_movflags_false_for_webm() {
        let mut rc = default_render_config();
        rc.video_codec = "vp9".into();
        rc.audio_codec = "opus".into();
        let export_config =
            ExportConfig::from_render_config(&rc, PathBuf::from("out.webm")).unwrap();
        let vc = video_config(&export_config.encoder);
        assert!(!vc.movflags); // WebM → movflags = false
    }

    #[test]
    fn audio_config_bridge() {
        let rc = default_render_config();
        let export_config =
            ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        let ac = audio_config(&export_config.encoder);
        assert_eq!(ac.codec, AudioCodec::AAC);
        assert_eq!(ac.sample_rate, 44100);
        assert_eq!(ac.channels, 2);
        assert_eq!(ac.bitrate, 192_000);
    }

    // ------------------------------------------------------------------
    // with_encoder tests
    // ------------------------------------------------------------------

    #[test]
    fn with_encoder_creates_config() {
        let encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        let config = ExportConfig::with_encoder(encoder, PathBuf::from("out.mp4"));
        assert_eq!(config.output_path, PathBuf::from("out.mp4"));
        assert!(config.write_sidecars);
        assert!(config.write_render_log);
    }

    // ------------------------------------------------------------------
    // ExportConfig is Clone and Debug
    // ------------------------------------------------------------------

    #[test]
    fn export_config_is_clone() {
        let rc = default_render_config();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        let cloned = config.clone();
        assert_eq!(cloned.output_path, config.output_path);
    }

    #[test]
    fn export_config_is_debug() {
        let rc = default_render_config();
        let config = ExportConfig::from_render_config(&rc, PathBuf::from("out.mp4")).unwrap();
        let debug = format!("{:?}", config);
        assert!(debug.contains("ExportConfig"));
    }

    // ------------------------------------------------------------------
    // Architecture compliance
    // ------------------------------------------------------------------

    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }

    #[test]
    fn no_unsafe_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "config.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "config.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "config.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "config.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "config.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "config.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "config.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "config.rs must not contain FIXME in production code"
        );
    }

    #[test]
    fn no_unimplemented_in_config_production() {
        let source = include_str!("config.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unimplemented!"),
            "config.rs must not contain unimplemented! in production code"
        );
    }
}
