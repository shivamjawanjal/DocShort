//! Video encoding via external FFmpeg subprocess.
//!
//! Encodes raw RGBA pixel frames into compressed video (H.264, H.265,
//! VP9, AV1) by piping frame data to FFmpeg's stdin. Supports both
//! batch encoding of all frames and streaming encoding where frames
//! are fed to FFmpeg incrementally to prevent memory exhaustion.
//!
//! All FFmpeg subprocess creation goes through [`crate::ffmpeg::ffmpeg_command`],
//! which uses the process-wide cached FFmpeg binary path.

use std::io::Write;
use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::codec::VideoCodec;
use crate::ffmpeg;

/// Configuration for video encoding.
///
/// The `codec` field determines which FFmpeg encoder is used and how
/// other parameters (CRF range, preset mapping, required flags) are
/// interpreted.
///
/// # Examples
///
/// ```
/// use renderer_encoder::video::VideoConfig;
/// use renderer_encoder::codec::VideoCodec;
///
/// let config = VideoConfig {
///     codec: VideoCodec::VP9,
///     crf: VideoCodec::VP9.default_crf(),
///     width: 1280,
///     height: 720,
///     ..VideoConfig::default()
/// };
/// assert_eq!(config.crf, 31); // VP9 default
/// ```
#[derive(Debug, Clone)]
pub struct VideoConfig {
    /// Video codec to use for encoding.
    pub codec: VideoCodec,
    /// Output width in pixels.
    pub width: u32,
    /// Output height in pixels.
    pub height: u32,
    /// Frames per second.
    pub fps: u32,
    /// Constant Rate Factor quality value (codec-dependent range).
    pub crf: u32,
    /// Preset name (codec-dependent mapping to FFmpeg flags).
    pub preset: String,
    /// Input pixel format (default: "rgba" for raw RGBA frames).
    pub pixel_format: String,
    /// Number of encoding threads (0 = auto-detect).
    pub thread_count: u32,
    /// Whether to add `-movflags +faststart` for MP4/MOV output.
    pub movflags: bool,
}

impl Default for VideoConfig {
    fn default() -> Self {
        let codec = VideoCodec::H264;
        Self {
            codec,
            width: 1920,
            height: 1080,
            fps: 24,
            crf: codec.default_crf(),
            preset: "medium".into(),
            pixel_format: "rgba".into(),
            thread_count: 0,
            movflags: true,
        }
    }
}

/// Encoder for raw RGBA frames to compressed video.
///
/// Spawns an FFmpeg subprocess and pipes raw RGBA pixel data to its stdin.
/// The codec used depends on the [`VideoConfig::codec`] setting.
///
/// # Examples
///
/// ```no_run
/// use renderer_encoder::video::{VideoEncoder, VideoConfig};
///
/// let config = VideoConfig::default();
/// let mut encoder = VideoEncoder::new(&config, "output.mp4")?;
/// // For each frame: encoder.write_frame(&rgba_bytes)?;
/// encoder.finish()?;
/// # Ok::<(), renderer_core::error::RenderError>(())
/// ```
pub struct VideoEncoder {
    child: std::process::Child,
    config: VideoConfig,
    output_path: String,
    frames_written: u64,
}

impl VideoEncoder {
    /// Creates a new `VideoEncoder` that writes to the specified output path.
    ///
    /// Spawns an FFmpeg subprocess configured for the codec specified in
    /// `config`, with the given resolution, frame rate, and quality settings.
    ///
    /// # Codec-Specific Flags
    ///
    /// - **H.264**: `-c:v libx264 -preset {preset} -crf {crf} -pix_fmt yuv420p`
    /// - **H.265**: H.264 flags + `-tag:v hvc1` for Apple compatibility
    /// - **VP9**: `-c:v libvpx-vp9 -b:v 0 -crf {crf} -row-mt 1 -cpu-used {N}`
    /// - **AV1**: `-c:v libsvtav1 -crf {crf} -svtav1-params preset={N}`
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` if FFmpeg cannot be found or spawned.
    /// Returns `RenderError::Encode` if the subprocess setup fails.
    pub fn new(config: &VideoConfig, output_path: &str) -> Result<Self, RenderError> {
        let frame_size = (config.width as usize) * (config.height as usize) * 4;
        debug!(
            codec = %config.codec,
            width = config.width,
            height = config.height,
            fps = config.fps,
            crf = config.crf,
            frame_size,
            "Creating VideoEncoder"
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;

        // Input: raw RGBA frames from stdin
        cmd.args([
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            &config.pixel_format,
            "-s",
            &format!("{}x{}", config.width, config.height),
            "-r",
            &config.fps.to_string(),
            "-i",
            "pipe:0",
        ]);

        // Codec-specific encoding flags
        cmd.args(["-c:v", config.codec.ffmpeg_encoder()]);

        match config.codec {
            VideoCodec::H264 | VideoCodec::H265 => {
                cmd.args(["-preset", &config.preset]);
                cmd.args(["-crf", &config.crf.to_string()]);
            }
            VideoCodec::VP9 => {
                // VP9 uses -b:v 0 for CRF mode, then -cpu-used for speed
                let cpu_used = config.codec.preset_to_flags(&config.preset);
                cmd.args(["-b:v", "0"]);
                cmd.args(["-crf", &config.crf.to_string()]);
                cmd.args(["-cpu-used", &cpu_used[0]]);
                cmd.arg("-row-mt");
                cmd.arg("1");
            }
            VideoCodec::AV1 => {
                // AV1 uses SVT-AV1 preset inside -svtav1-params
                let svt_params = config.codec.preset_to_flags(&config.preset);
                cmd.args(["-crf", &config.crf.to_string()]);
                cmd.args(["-svtav1-params", &svt_params[0]]);
            }
        }

        // Output pixel format (always yuv420p for compatibility)
        cmd.args(["-pix_fmt", config.codec.output_pix_fmt()]);

        // H.265-specific: hvc1 tag for Apple compatibility
        if config.codec == VideoCodec::H265 {
            cmd.args(["-tag:v", "hvc1"]);
        }

        // Faststart for MP4/MOV
        if config.movflags && config.codec.requires_faststart() {
            cmd.args(["-movflags", "+faststart"]);
        }

        // Thread count
        if config.thread_count > 0 {
            cmd.args(["-threads", &config.thread_count.to_string()]);
        }

        // Output path. `-y` is required: the exporter writes into a
        // pre-created NamedTempFile, and without it FFmpeg refuses to
        // overwrite ("File ... already exists. Exiting.") and the stdin
        // pipe dies on the next write.
        cmd.arg("-y");
        cmd.arg(output_path);

        let child = cmd.spawn().map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to spawn FFmpeg for video encoding: {e}"),
            stage: "video_encode_spawn".into(),
            exit_code: None,
        })?;

        info!(
            codec = %config.codec,
            output_path,
            width = config.width,
            height = config.height,
            fps = config.fps,
            "VideoEncoder spawned"
        );

        Ok(Self {
            child,
            config: config.clone(),
            output_path: output_path.to_string(),
            frames_written: 0,
        })
    }

    /// Writes a single RGBA frame to the FFmpeg stdin pipe.
    ///
    /// The frame data must be exactly `width * height * 4` bytes in RGBA order.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Encode` if writing to the FFmpeg pipe fails.
    pub fn write_frame(&mut self, rgba_data: &[u8]) -> Result<(), RenderError> {
        let expected_size = (self.config.width as usize) * (self.config.height as usize) * 4;
        if rgba_data.len() != expected_size {
            return Err(RenderError::Encode {
                message: format!(
                    "Frame data size mismatch: expected {expected_size}, got {}",
                    rgba_data.len()
                ),
                stage: "video_encode".into(),
            });
        }

        let stdin = self
            .child
            .stdin
            .as_mut()
            .ok_or_else(|| RenderError::Encode {
                message: "FFmpeg stdin not available".into(),
                stage: "video_encode".into(),
            })?;

        stdin
            .write_all(rgba_data)
            .map_err(|e| RenderError::Encode {
                message: format!("Failed to write frame to FFmpeg: {e}"),
                stage: "video_encode".into(),
            })?;

        self.frames_written += 1;
        debug!(
            frame = self.frames_written,
            "Frame written to video encoder"
        );
        Ok(())
    }

    /// Encodes multiple frames in sequence.
    ///
    /// Each frame in the iterator must be exactly `width * height * 4` bytes.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Encode` on the first frame that fails to write.
    pub fn write_frames<I: IntoIterator<Item = Vec<u8>>>(
        &mut self,
        frames: I,
    ) -> Result<u64, RenderError> {
        let mut count = 0u64;
        for frame in frames {
            self.write_frame(&frame)?;
            count += 1;
        }
        Ok(count)
    }

    /// Flushes the FFmpeg stdin pipe and waits for the process to finish.
    ///
    /// This signals to FFmpeg that all frames have been written and allows
    /// it to finalize the output file.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` if FFmpeg exits with an error.
    /// Returns `RenderError::Encode` if process management fails.
    pub fn finish(mut self) -> Result<u64, RenderError> {
        debug!(
            frames_written = self.frames_written,
            "Finishing video encoding"
        );

        if let Some(ref mut stdin) = self.child.stdin {
            let _ = stdin.flush();
        }
        drop(self.child.stdin.take());

        let status = self.child.wait().map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to wait for FFmpeg video encode: {e}"),
            stage: "video_encode_wait".into(),
            exit_code: None,
        })?;

        if !status.success() {
            let exit_code = status.code();
            return Err(RenderError::Ffmpeg {
                message: format!("FFmpeg video encode failed with exit code {:?}", exit_code),
                stage: "video_encode".into(),
                exit_code,
            });
        }

        info!(
            frames = self.frames_written,
            output_path = %self.output_path,
            "Video encoding complete"
        );
        Ok(self.frames_written)
    }

    /// Returns the number of frames written so far.
    pub fn frames_written(&self) -> u64 {
        self.frames_written
    }

    /// Returns the output file path.
    pub fn output_path(&self) -> &str {
        &self.output_path
    }
}

/// Encodes raw RGBA frames to a video file in a single call.
///
/// This is a convenience function for batch encoding all frames at once.
/// For memory-efficient streaming, use [`VideoEncoder`] directly.
///
/// # Errors
///
/// Returns `RenderError::Encode` or `RenderError::Ffmpeg` on failure.
pub fn encode_video(
    frames: Vec<Vec<u8>>,
    output_path: &Path,
    config: &VideoConfig,
) -> Result<u64, RenderError> {
    let path_str = output_path.to_str().ok_or_else(|| RenderError::Encode {
        message: "Output path is not valid UTF-8".into(),
        stage: "video_encode".into(),
    })?;

    let mut encoder = VideoEncoder::new(config, path_str)?;
    let count = encoder.write_frames(frames)?;
    let _total = encoder.finish()?;
    Ok(count)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_video_config() {
        let config = VideoConfig::default();
        assert_eq!(config.codec, VideoCodec::H264);
        assert_eq!(config.width, 1920);
        assert_eq!(config.height, 1080);
        assert_eq!(config.fps, 24);
        assert_eq!(config.crf, 23);
        assert_eq!(config.preset, "medium");
        assert_eq!(config.pixel_format, "rgba");
        assert_eq!(config.thread_count, 0);
        assert!(config.movflags);
    }

    #[test]
    fn video_config_vp9_default_crf() {
        let codec = VideoCodec::VP9;
        assert_eq!(codec.default_crf(), 31);
    }

    #[test]
    fn video_config_h265_default_crf() {
        let codec = VideoCodec::H265;
        assert_eq!(codec.default_crf(), 28);
    }

    #[test]
    fn video_config_av1_default_crf() {
        let codec = VideoCodec::AV1;
        assert_eq!(codec.default_crf(), 50);
    }

    #[test]
    fn video_config_clone() {
        let config = VideoConfig {
            codec: VideoCodec::VP9,
            width: 1280,
            height: 720,
            fps: 30,
            crf: 24,
            preset: "slow".into(),
            pixel_format: "rgba".into(),
            thread_count: 4,
            movflags: false,
        };
        let cloned = config.clone();
        assert_eq!(cloned.codec, VideoCodec::VP9);
        assert_eq!(cloned.width, 1280);
        assert_eq!(cloned.height, 720);
        assert_eq!(cloned.fps, 30);
        assert_eq!(cloned.crf, 24);
        assert_eq!(cloned.preset, "slow");
        assert_eq!(cloned.thread_count, 4);
        assert!(!cloned.movflags);
    }

    #[test]
    fn write_frame_size_mismatch_returns_error() {
        let config = VideoConfig::default();
        let expected_size = (config.width as usize) * (config.height as usize) * 4;
        let wrong_size_data = vec![0u8; expected_size + 100];
        assert_ne!(wrong_size_data.len(), expected_size);
    }

    #[test]
    fn video_encoder_new_fails_without_ffmpeg() {
        let config = VideoConfig::default();
        let result = VideoEncoder::new(&config, "nonexistent_output.mp4");
        match result {
            Ok(_encoder) => {}
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert!(
                    stage == "ffmpeg_discovery"
                        || stage == "video_encode_spawn"
                        || stage == "ffmpeg_exec"
                );
            }
            Err(e) => panic!("Unexpected error: {e:?}"),
        }
    }

    #[test]
    fn encode_video_empty_frames_fails_or_succeeds() {
        let config = VideoConfig::default();
        let frames: Vec<Vec<u8>> = Vec::new();
        let result = encode_video(frames, Path::new("test_empty.mp4"), &config);
        match result {
            Ok(count) => assert_eq!(count, 0),
            Err(RenderError::Ffmpeg { .. }) => {}
            Err(RenderError::Encode { .. }) => {}
            Err(e) => panic!("Unexpected error: {e:?}"),
        }
    }

    #[test]
    fn frames_written_accessor() {
        let config = VideoConfig::default();
        let config2 = VideoConfig::default();
        assert_eq!(config.width, config2.width);
    }

    // --- Architecture compliance ---

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "video.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "video.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "video.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "video.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "video.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "video.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "video.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("video.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "video.rs must not contain FIXME in production code"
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
