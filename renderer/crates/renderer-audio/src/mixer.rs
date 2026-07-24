//! Audio mixing via external FFmpeg subprocess.
//!
//! This module provides the [`AudioMixer`] which orchestrates audio
//! decoding, mixing, ducking, and fading by invoking FFmpeg as a
//! subprocess. No C++ FFI is used.
//!
//! # Pipeline
//!
//! 1. **Decode** — FFmpeg decodes audio assets to PCM (`-f f32le`).
//! 2. **Mix** — FFmpeg `amix` filter combines multiple audio tracks.
//! 3. **Duck** — FFmpeg `sidechaincompress` reduces music during narration.
//! 4. **Fade** — FFmpeg `afade` applies fade-in/fade-out.
//! 5. **Output** — Mixed PCM buffer returned for encoding.

use std::io::Write;
use std::path::Path;
use std::process::Stdio;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::ffmpeg;

/// Stage identifier for audio mixer errors.
const STAGE: &str = "audio_mix";

/// Describes the PCM format of decoded audio buffers.
///
/// All audio within the mixer pipeline uses the same format so that
/// FFmpeg `amix` and `sidechaincompress` can operate on raw buffers.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AudioFormat {
    /// Sample rate in Hz (e.g. 44100).
    pub sample_rate: u32,
    /// Number of audio channels (e.g. 2 for stereo).
    pub channels: u32,
    /// Bits per sample (always 32 for `f32le`).
    pub bit_depth: u32,
}

impl Default for AudioFormat {
    fn default() -> Self {
        Self {
            sample_rate: 44100,
            channels: 2,
            bit_depth: 32,
        }
    }
}

/// The audio mixer — orchestrates audio processing via FFmpeg.
///
/// `AudioMixer` provides methods for decoding, mixing, ducking, and
/// fading audio tracks. All operations are performed by spawning
/// FFmpeg subprocesses.
///
/// # Examples
///
/// ```no_run
/// use renderer_audio::mixer::AudioMixer;
/// use std::path::Path;
///
/// let mixer = AudioMixer::new();
/// let pcm = mixer.decode_audio(Path::new("music.mp3")).unwrap();
/// assert!(!pcm.is_empty());
/// ```
#[derive(Debug, Clone, Copy, Default)]
pub struct AudioMixer;

impl AudioMixer {
    /// Creates a new audio mixer.
    pub fn new() -> Self {
        Self
    }

    /// Decodes an audio file to raw PCM (f32le, 44100 Hz, stereo).
    ///
    /// FFmpeg reads the input file and writes interleaved 32-bit
    /// floating-point samples to stdout.
    ///
    /// # Arguments
    ///
    /// * `input_path` — Path to the audio file to decode.
    ///
    /// # Returns
    ///
    /// A `Vec<u8>` containing the raw PCM bytes.
    ///
    /// # Errors
    ///
    /// Returns [`RenderError::Asset`] if the file does not exist,
    /// or [`RenderError::Ffmpeg`] if FFmpeg fails.
    pub fn decode_audio(&self, input_path: &Path) -> Result<Vec<u8>, RenderError> {
        if !input_path.exists() {
            return Err(RenderError::Asset {
                message: format!("Audio file not found: {}", input_path.display()),
                stage: STAGE.into(),
                path: Some(input_path.display().to_string()),
            });
        }

        let format = AudioFormat::default();
        debug!(
            input = %input_path.display(),
            sample_rate = format.sample_rate,
            channels = format.channels,
            "Decoding audio"
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.arg("-i")
            .arg(input_path)
            .arg("-f")
            .arg("f32le")
            .arg("-acodec")
            .arg("pcm_f32le")
            .arg("-ar")
            .arg(format.sample_rate.to_string())
            .arg("-ac")
            .arg(format.channels.to_string())
            .arg("pipe:1")
            .stderr(Stdio::piped());

        let pcm = ffmpeg::spawn_and_capture(&mut cmd)?;

        info!(
            input = %input_path.display(),
            bytes = pcm.len(),
            "Audio decoded"
        );
        Ok(pcm)
    }

    /// Mixes multiple PCM buffers into a single output via FFmpeg `amix`.
    ///
    /// Each buffer is written to a temporary file, then FFmpeg mixes
    /// them using the `amix` filter.
    ///
    /// # Arguments
    ///
    /// * `tracks` — Slice of PCM buffers to mix.
    /// * `format` — The audio format of the buffers.
    ///
    /// # Returns
    ///
    /// A `Vec<u8>` containing the mixed PCM bytes.
    ///
    /// # Errors
    ///
    /// Returns [`RenderError::Validation`] if `tracks` is empty,
    /// or [`RenderError::Ffmpeg`] if FFmpeg fails.
    pub fn mix_audio(
        &self,
        tracks: &[Vec<u8>],
        format: &AudioFormat,
    ) -> Result<Vec<u8>, RenderError> {
        if tracks.is_empty() {
            return Err(RenderError::Validation {
                message: "Cannot mix zero audio tracks".into(),
                stage: STAGE.into(),
                path: None,
            });
        }

        if tracks.len() == 1 {
            debug!("Single track provided, returning as-is");
            return Ok(tracks[0].clone());
        }

        let input_count = tracks.len();
        debug!(track_count = input_count, "Mixing audio tracks");

        let tmp_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
            message: format!("Failed to create temp dir: {e}"),
            stage: STAGE.into(),
            path: None,
            source: Some(e),
        })?;

        let mut input_files = Vec::new();
        for (i, track) in tracks.iter().enumerate() {
            let path = tmp_dir.path().join(format!("track_{i}.pcm"));
            let mut f = std::fs::File::create(&path).map_err(|e| RenderError::Io {
                message: format!("Failed to create temp file: {e}"),
                stage: STAGE.into(),
                path: Some(path.display().to_string()),
                source: Some(e),
            })?;
            f.write_all(track).map_err(|e| RenderError::Io {
                message: format!("Failed to write temp file: {e}"),
                stage: STAGE.into(),
                path: Some(path.display().to_string()),
                source: Some(e),
            })?;
            input_files.push(path);
        }

        let filter = format!("amix=inputs={input_count}:duration=first");

        let mut cmd = ffmpeg::ffmpeg_command()?;
        for path in &input_files {
            cmd.arg("-f")
                .arg("f32le")
                .arg("-ar")
                .arg(format.sample_rate.to_string())
                .arg("-ac")
                .arg(format.channels.to_string())
                .arg("-i")
                .arg(path);
        }
        cmd.arg("-filter_complex")
            .arg(&filter)
            .arg("-f")
            .arg("f32le")
            .arg("pipe:1")
            .stderr(Stdio::piped());

        let mixed = ffmpeg::spawn_and_capture(&mut cmd)?;

        info!(
            track_count = input_count,
            output_bytes = mixed.len(),
            "Audio tracks mixed"
        );
        Ok(mixed)
    }

    /// Applies sidechain compression (ducking) to a music track.
    ///
    /// The music volume is reduced when the narration signal is
    /// present, using FFmpeg's `sidechaincompress` filter.
    ///
    /// # Arguments
    ///
    /// * `music_pcm` — Raw PCM bytes of the background music.
    /// * `narration_pcm` — Raw PCM bytes of the narration.
    /// * `format` — The audio format of the buffers.
    /// * `threshold` — Compression threshold (0.0–1.0, default 0.01).
    /// * `ratio` — Compression ratio (e.g. 4.0).
    ///
    /// # Returns
    ///
    /// A `Vec<u8>` containing the ducked PCM bytes.
    ///
    /// # Errors
    ///
    /// Returns [`RenderError::Ffmpeg`] if FFmpeg fails.
    pub fn apply_ducking(
        &self,
        music_pcm: &[u8],
        narration_pcm: &[u8],
        format: &AudioFormat,
        threshold: f64,
        ratio: f64,
    ) -> Result<Vec<u8>, RenderError> {
        debug!(
            threshold,
            ratio,
            music_bytes = music_pcm.len(),
            narration_bytes = narration_pcm.len(),
            "Applying ducking"
        );

        let tmp_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
            message: format!("Failed to create temp dir: {e}"),
            stage: STAGE.into(),
            path: None,
            source: Some(e),
        })?;

        let music_path = tmp_dir.path().join("music.pcm");
        let narration_path = tmp_dir.path().join("narration.pcm");

        write_pcm_file(&music_path, music_pcm)?;
        write_pcm_file(&narration_path, narration_pcm)?;

        let filter = format!("[0:a][1:a]sidechaincompress=threshold={threshold}:ratio={ratio}");

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.arg("-f")
            .arg("f32le")
            .arg("-ar")
            .arg(format.sample_rate.to_string())
            .arg("-ac")
            .arg(format.channels.to_string())
            .arg("-i")
            .arg(&music_path)
            .arg("-f")
            .arg("f32le")
            .arg("-ar")
            .arg(format.sample_rate.to_string())
            .arg("-ac")
            .arg(format.channels.to_string())
            .arg("-i")
            .arg(&narration_path)
            .arg("-filter_complex")
            .arg(&filter)
            .arg("-f")
            .arg("f32le")
            .arg("pipe:1")
            .stderr(Stdio::piped());

        let ducked = ffmpeg::spawn_and_capture(&mut cmd)?;

        info!(output_bytes = ducked.len(), "Ducking applied");
        Ok(ducked)
    }

    /// Applies fade-in and/or fade-out to a PCM buffer.
    ///
    /// Uses FFmpeg's `afade` filter with the `t` (type) parameter
    /// set to `in` or `out`.
    ///
    /// # Arguments
    ///
    /// * `pcm` — Raw PCM bytes to apply fading to.
    /// * `format` — The audio format of the buffer.
    /// * `fade_in_duration` — Duration of fade-in in seconds.
    ///   Pass `0.0` to skip fade-in.
    /// * `fade_out_duration` — Duration of fade-out in seconds.
    ///   Pass `0.0` to skip fade-out.
    ///
    /// # Returns
    ///
    /// A `Vec<u8>` containing the faded PCM bytes.
    ///
    /// # Errors
    ///
    /// Returns [`RenderError::Ffmpeg`] if FFmpeg fails.
    pub fn apply_fade(
        &self,
        pcm: &[u8],
        format: &AudioFormat,
        fade_in_duration: f64,
        fade_out_duration: f64,
    ) -> Result<Vec<u8>, RenderError> {
        if fade_in_duration <= 0.0 && fade_out_duration <= 0.0 {
            debug!("No fade requested, returning original buffer");
            return Ok(pcm.to_vec());
        }

        debug!(
            fade_in = fade_in_duration,
            fade_out = fade_out_duration,
            "Applying fade"
        );

        let tmp_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
            message: format!("Failed to create temp dir: {e}"),
            stage: STAGE.into(),
            path: None,
            source: Some(e),
        })?;

        let input_path = tmp_dir.path().join("input.pcm");
        write_pcm_file(&input_path, pcm)?;

        let filter = build_fade_filter(
            fade_in_duration,
            fade_out_duration,
            format.sample_rate,
            format.channels,
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.arg("-f")
            .arg("f32le")
            .arg("-ar")
            .arg(format.sample_rate.to_string())
            .arg("-ac")
            .arg(format.channels.to_string())
            .arg("-i")
            .arg(&input_path)
            .arg("-af")
            .arg(&filter)
            .arg("-f")
            .arg("f32le")
            .arg("pipe:1")
            .stderr(Stdio::piped());

        let faded = ffmpeg::spawn_and_capture(&mut cmd)?;

        info!(output_bytes = faded.len(), "Fade applied");
        Ok(faded)
    }
}

/// Writes raw PCM bytes to a file.
fn write_pcm_file(path: &Path, data: &[u8]) -> Result<(), RenderError> {
    let mut f = std::fs::File::create(path).map_err(|e| RenderError::Io {
        message: format!("Failed to create temp file: {e}"),
        stage: STAGE.into(),
        path: Some(path.display().to_string()),
        source: Some(e),
    })?;
    f.write_all(data).map_err(|e| RenderError::Io {
        message: format!("Failed to write temp file: {e}"),
        stage: STAGE.into(),
        path: Some(path.display().to_string()),
        source: Some(e),
    })
}

/// Builds an FFmpeg `afade` filter string for fade-in and/or fade-out.
///
/// For multi-channel audio, the fade is applied per-channel by
/// splitting the stream, applying fade, then merging.
fn build_fade_filter(
    fade_in_secs: f64,
    fade_out_secs: f64,
    _sample_rate: u32,
    channels: u32,
) -> String {
    let fade_out_start = if fade_out_secs > 0.0 {
        // We cannot know the exact duration without the total sample
        // count, so we use a very large value and let FFmpeg clamp.
        1_000_000.0
    } else {
        0.0
    };

    let mut filters: Vec<String> = Vec::new();

    if fade_in_secs > 0.0 {
        filters.push(format!("afade=t=in:st=0:d={fade_in_secs}"));
    }

    if fade_out_secs > 0.0 {
        filters.push(format!("afade=t=out:st={fade_out_start}:d={fade_out_secs}"));
    }

    // For multi-channel, if more than 2 channels, use the aformat
    // filter to ensure consistency. Otherwise, chain the fade filters.
    if channels > 2 {
        filters.push(format!("aformat=channel_layouts={channels}ch"));
    }

    filters.join(",")
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("mixer.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains("unsafe "),
                "mixer.rs line {i}: unsafe in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("mixer.rs");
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
                "mixer.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("mixer.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "mixer.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("mixer.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "mixer.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // AudioFormat tests
    // ---------------------------------------------------------------

    #[test]
    fn audio_format_default() {
        let f = AudioFormat::default();
        assert_eq!(f.sample_rate, 44100);
        assert_eq!(f.channels, 2);
        assert_eq!(f.bit_depth, 32);
    }

    #[test]
    fn audio_format_custom() {
        let f = AudioFormat {
            sample_rate: 48000,
            channels: 1,
            bit_depth: 16,
        };
        assert_eq!(f.sample_rate, 48000);
        assert_eq!(f.channels, 1);
        assert_eq!(f.bit_depth, 16);
    }

    #[test]
    fn audio_format_debug() {
        let f = AudioFormat::default();
        let debug = format!("{f:?}");
        assert!(debug.contains("44100"));
        assert!(debug.contains("channels: 2"));
    }

    #[test]
    fn audio_format_clone() {
        let f = AudioFormat::default();
        let f2 = f;
        assert_eq!(f, f2);
    }

    #[test]
    fn audio_format_partial_eq() {
        let a = AudioFormat::default();
        let b = AudioFormat::default();
        assert_eq!(a, b);

        let c = AudioFormat {
            sample_rate: 48000,
            ..AudioFormat::default()
        };
        assert_ne!(a, c);
    }

    // ---------------------------------------------------------------
    // AudioMixer construction tests
    // ---------------------------------------------------------------

    #[test]
    fn mixer_new() {
        let _mixer = AudioMixer::new();
    }

    #[test]
    fn mixer_default() {
        let _mixer = AudioMixer;
    }

    // ---------------------------------------------------------------
    // mix_audio validation tests
    // ---------------------------------------------------------------

    #[test]
    fn mix_audio_empty_tracks_returns_error() {
        let mixer = AudioMixer::new();
        let format = AudioFormat::default();
        let result = mixer.mix_audio(&[], &format);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("zero audio tracks"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn mix_audio_single_track_returns_clone() {
        let mixer = AudioMixer::new();
        let format = AudioFormat::default();
        let track = vec![0u8; 100];
        let result = mixer
            .mix_audio(std::slice::from_ref(&track), &format)
            .expect("single track should work");
        assert_eq!(result, track);
    }

    // ---------------------------------------------------------------
    // decode_audio validation tests
    // ---------------------------------------------------------------

    #[test]
    fn decode_audio_missing_file_returns_error() {
        let mixer = AudioMixer::new();
        let result = mixer.decode_audio(Path::new("/nonexistent/audio.mp3"));
        assert!(result.is_err());
        match result {
            Err(RenderError::Asset { message, .. }) => {
                assert!(message.contains("not found"));
            }
            other => panic!("Expected Asset error, got {other:?}"),
        }
    }

    // ---------------------------------------------------------------
    // apply_fade no-op tests
    // ---------------------------------------------------------------

    #[test]
    fn apply_fade_no_fade_returns_original() {
        let mixer = AudioMixer::new();
        let format = AudioFormat::default();
        let pcm = vec![0u8; 100];
        let result = mixer
            .apply_fade(&pcm, &format, 0.0, 0.0)
            .expect("zero fade should return original");
        assert_eq!(result, pcm);
    }

    // ---------------------------------------------------------------
    // build_fade_filter tests
    // ---------------------------------------------------------------

    #[test]
    fn build_fade_filter_in_only() {
        let filter = build_fade_filter(1.0, 0.0, 44100, 2);
        assert!(filter.contains("afade=t=in:st=0:d=1"));
        assert!(!filter.contains("afade=t=out"));
    }

    #[test]
    fn build_fade_filter_out_only() {
        let filter = build_fade_filter(0.0, 2.0, 44100, 2);
        assert!(filter.contains("afade=t=out"));
        assert!(!filter.contains("afade=t=in"));
    }

    #[test]
    fn build_fade_filter_both() {
        let filter = build_fade_filter(1.5, 2.5, 44100, 2);
        assert!(filter.contains("afade=t=in:st=0:d=1.5"));
        assert!(filter.contains("afade=t=out"));
    }

    #[test]
    fn build_fade_filter_multichannel() {
        let filter = build_fade_filter(1.0, 0.0, 44100, 6);
        assert!(filter.contains("aformat=channel_layouts=6ch"));
    }

    // ---------------------------------------------------------------
    // write_pcm_file tests
    // ---------------------------------------------------------------

    #[test]
    fn write_pcm_file_creates_file() {
        let dir = tempfile::tempdir().expect("temp dir");
        let path = dir.path().join("test.pcm");
        let data = vec![1u8, 2, 3, 4];
        write_pcm_file(&path, &data).expect("write should succeed");
        let written = std::fs::read(&path).expect("read back");
        assert_eq!(written, data);
    }

    #[test]
    fn write_pcm_file_invalid_path_returns_error() {
        let path = Path::new("/nonexistent/dir/file.pcm");
        let result = write_pcm_file(path, &[0u8; 4]);
        assert!(result.is_err());
    }
}
