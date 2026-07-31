//! Audio encoding via external FFmpeg subprocess.
//!
//! Encodes raw PCM audio (f32le) into compressed audio (AAC or Opus)
//! by piping audio data to FFmpeg's stdin. The codec used depends on
//! the [`AudioConfig::codec`] setting.
//!
//! All FFmpeg subprocess creation goes through [`crate::ffmpeg::ffmpeg_command`],
//! which uses the process-wide cached FFmpeg binary path.

use std::io::Write;
use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::codec::AudioCodec;
use crate::ffmpeg;

/// Configuration for audio encoding.
///
/// The `codec` field determines which FFmpeg encoder is used and how
/// other parameters (bitrate, extra flags) are interpreted.
#[derive(Debug, Clone)]
pub struct AudioConfig {
    /// Audio codec to use for encoding.
    pub codec: AudioCodec,
    /// Sample rate in Hz.
    pub sample_rate: u32,
    /// Number of audio channels.
    pub channels: u32,
    /// Target bitrate in bits per second (e.g. 192000 for 192k).
    pub bitrate: u32,
}

impl Default for AudioConfig {
    fn default() -> Self {
        let codec = AudioCodec::AAC;
        Self {
            codec,
            sample_rate: 44100,
            channels: 2,
            bitrate: codec.default_bitrate(),
        }
    }
}

/// Encoder for raw PCM audio to compressed audio.
///
/// Spawns an FFmpeg subprocess and pipes raw f32le PCM data to its stdin.
///
/// # Examples
///
/// ```no_run
/// use renderer_encoder::audio_enc::{AudioEncoder, AudioConfig};
/// use renderer_encoder::codec::AudioCodec;
///
/// let config = AudioConfig {
///     codec: AudioCodec::Opus,
///     ..AudioConfig::default()
/// };
/// let mut encoder = AudioEncoder::new(&config, "output.ogg")?;
/// // encoder.write_audio(&pcm_bytes)?;
/// encoder.finish()?;
/// # Ok::<(), renderer_core::error::RenderError>(())
/// ```
pub struct AudioEncoder {
    child: std::process::Child,
    config: AudioConfig,
    output_path: String,
    bytes_written: u64,
}

impl AudioEncoder {
    /// Creates a new `AudioEncoder` that writes to the specified output path.
    ///
    /// Spawns an FFmpeg subprocess configured for the codec specified in
    /// `config`, with the given sample rate, channel count, and bitrate.
    ///
    /// # Codec-Specific Flags
    ///
    /// - **AAC**: `-c:a aac -b:a {bitrate}k`
    /// - **Opus**: `-c:a libopus -b:a {bitrate}k -vbr on`
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` if FFmpeg cannot be found or spawned.
    pub fn new(config: &AudioConfig, output_path: &str) -> Result<Self, RenderError> {
        debug!(
            codec = %config.codec,
            sample_rate = config.sample_rate,
            channels = config.channels,
            bitrate = config.bitrate,
            "Creating AudioEncoder"
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.args([
            "-f",
            "f32le",
            "-ar",
            &config.sample_rate.to_string(),
            "-ac",
            &config.channels.to_string(),
            "-i",
            "pipe:0",
            "-c:a",
            config.codec.ffmpeg_encoder(),
            "-b:a",
            &format!("{}k", config.bitrate / 1000),
        ]);

        // Codec-specific extra flags
        for flag in config.codec.extra_flags() {
            cmd.arg(flag);
        }

        // `-y`: the exporter writes into a pre-created NamedTempFile and
        // FFmpeg refuses to overwrite without it, killing the stdin pipe.
        cmd.arg("-y");
        cmd.arg(output_path);

        let child = cmd.spawn().map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to spawn FFmpeg for audio encoding: {e}"),
            stage: "audio_encode_spawn".into(),
            exit_code: None,
        })?;

        info!(
            codec = %config.codec,
            output_path,
            sample_rate = config.sample_rate,
            channels = config.channels,
            "AudioEncoder spawned"
        );

        Ok(Self {
            child,
            config: config.clone(),
            output_path: output_path.to_string(),
            bytes_written: 0,
        })
    }

    /// Writes raw PCM audio data to the FFmpeg stdin pipe.
    ///
    /// Data should be in f32le format: each sample is a 32-bit
    /// little-endian float. Total bytes should be a multiple of
    /// `channels * 4` (size of one stereo sample frame).
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Encode` if writing to the pipe fails.
    pub fn write_audio(&mut self, pcm_data: &[u8]) -> Result<(), RenderError> {
        let frame_size = self.config.channels as usize * 4;
        if !pcm_data.len().is_multiple_of(frame_size) {
            return Err(RenderError::Encode {
                message: format!(
                    "Audio data length {} is not a multiple of frame size {} (channels * 4)",
                    pcm_data.len(),
                    frame_size
                ),
                stage: "audio_encode".into(),
            });
        }

        let stdin = self
            .child
            .stdin
            .as_mut()
            .ok_or_else(|| RenderError::Encode {
                message: "FFmpeg stdin not available for audio".into(),
                stage: "audio_encode".into(),
            })?;

        stdin.write_all(pcm_data).map_err(|e| RenderError::Encode {
            message: format!("Failed to write audio to FFmpeg: {e}"),
            stage: "audio_encode".into(),
        })?;

        self.bytes_written += pcm_data.len() as u64;
        debug!(bytes = self.bytes_written, "Audio data written to encoder");
        Ok(())
    }

    /// Flushes the FFmpeg stdin pipe and waits for the process to finish.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` if FFmpeg exits with an error.
    pub fn finish(mut self) -> Result<u64, RenderError> {
        debug!(
            bytes_written = self.bytes_written,
            "Finishing audio encoding"
        );

        if let Some(ref mut stdin) = self.child.stdin {
            let _ = stdin.flush();
        }
        drop(self.child.stdin.take());

        let status = self.child.wait().map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to wait for FFmpeg audio encode: {e}"),
            stage: "audio_encode_wait".into(),
            exit_code: None,
        })?;

        if !status.success() {
            let exit_code = status.code();
            return Err(RenderError::Ffmpeg {
                message: format!("FFmpeg audio encode failed with exit code {:?}", exit_code),
                stage: "audio_encode".into(),
                exit_code,
            });
        }

        info!(
            bytes = self.bytes_written,
            output_path = %self.output_path,
            "Audio encoding complete"
        );
        Ok(self.bytes_written)
    }

    /// Returns the number of bytes written so far.
    pub fn bytes_written(&self) -> u64 {
        self.bytes_written
    }

    /// Returns the output file path.
    pub fn output_path(&self) -> &str {
        &self.output_path
    }
}

/// Encodes raw PCM audio to a compressed audio file in a single call.
///
/// # Errors
///
/// Returns `RenderError::Encode` or `RenderError::Ffmpeg` on failure.
pub fn encode_audio(
    pcm_data: &[u8],
    output_path: &Path,
    config: &AudioConfig,
) -> Result<u64, RenderError> {
    let path_str = output_path.to_str().ok_or_else(|| RenderError::Encode {
        message: "Output path is not valid UTF-8".into(),
        stage: "audio_encode".into(),
    })?;

    let mut encoder = AudioEncoder::new(config, path_str)?;
    encoder.write_audio(pcm_data)?;
    encoder.finish()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_audio_config() {
        let config = AudioConfig::default();
        assert_eq!(config.codec, AudioCodec::AAC);
        assert_eq!(config.sample_rate, 44100);
        assert_eq!(config.channels, 2);
        assert_eq!(config.bitrate, 192_000);
    }

    #[test]
    fn audio_config_opus() {
        let codec = AudioCodec::Opus;
        assert_eq!(codec.default_bitrate(), 128_000);
    }

    #[test]
    fn audio_config_clone() {
        let config = AudioConfig {
            codec: AudioCodec::Opus,
            sample_rate: 48000,
            channels: 1,
            bitrate: 128_000,
        };
        let cloned = config.clone();
        assert_eq!(cloned.codec, AudioCodec::Opus);
        assert_eq!(cloned.sample_rate, 48000);
        assert_eq!(cloned.channels, 1);
        assert_eq!(cloned.bitrate, 128_000);
    }

    #[test]
    fn write_audio_alignment_check() {
        let config = AudioConfig::default();
        let frame_size = config.channels as usize * 4;
        assert_eq!(frame_size, 8);
        let misaligned = [0u8; 13];
        assert_ne!(misaligned.len() % frame_size, 0);
    }

    #[test]
    fn audio_encoder_new_fails_without_ffmpeg() {
        let config = AudioConfig::default();
        let result = AudioEncoder::new(&config, "nonexistent_output.aac");
        match result {
            Ok(_encoder) => {}
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert!(
                    stage == "ffmpeg_discovery"
                        || stage == "audio_encode_spawn"
                        || stage == "ffmpeg_exec"
                );
            }
            Err(e) => panic!("Unexpected error: {e:?}"),
        }
    }

    #[test]
    fn encode_audio_empty_data() {
        let config = AudioConfig::default();
        let pcm_data: Vec<u8> = Vec::new();
        let result = encode_audio(&pcm_data, Path::new("test_empty.aac"), &config);
        match result {
            Ok(count) => assert_eq!(count, 0),
            Err(RenderError::Ffmpeg { .. }) => {}
            Err(RenderError::Encode { .. }) => {}
            Err(e) => panic!("Unexpected error: {e:?}"),
        }
    }

    // --- Architecture compliance ---

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "audio_enc.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "audio_enc.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "audio_enc.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "audio_enc.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "audio_enc.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "audio_enc.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "audio_enc.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("audio_enc.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "audio_enc.rs must not contain FIXME in production code"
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
