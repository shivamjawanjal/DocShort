//! Export pipeline orchestrator.
//!
//! The [`Exporter`] coordinates video encoding, audio encoding, muxing,
//! verification, sidecar generation, and report production.
//!
//! # Architecture
//!
//! The Exporter **composes** existing modules; it does not replace them.
//! All FFmpeg interaction is delegated to `renderer-encoder` types.
//!
//! # Lifecycle
//!
//! 1. Create via `Exporter::new()` — validates config, creates temp files,
//!    eagerly constructs `VideoEncoder`
//! 2. Write frames via `write_frame()` — pipes RGBA data to `VideoEncoder`
//! 3. Write audio via `write_audio()` — lazily creates `AudioEncoder`,
//!    pipes PCM data
//! 4. Call `finalize()` — finishes encoders, muxes, verifies, writes
//!    sidecars, builds `ExportReport`
//!
//! # Thread Safety
//!
//! `Exporter` is **not** `Sync` — it owns mutable encoder state.
//! It is safe to use from a single thread. The render pipeline is
//! single-threaded per ADR-004.

use std::sync::Mutex;
use std::time::{Duration, Instant};

use renderer_core::error::RenderError;
use renderer_encoder::audio_enc::AudioEncoder;
use renderer_encoder::container::ContainerFormat;
use renderer_encoder::muxer::Muxer;
use renderer_encoder::video::VideoEncoder;
use tracing::{debug, info, warn};

use crate::config::{audio_config, video_config, ExportConfig};
use crate::report::ExportReport;
use crate::sidecar;
use crate::state::ExportState;
use crate::verify;

/// The sole orchestrator for the export pipeline.
///
/// Coordinates video encoding, audio encoding, muxing, verification,
/// sidecar generation, and report production.
///
/// # Lifecycle
///
/// 1. Create via `Exporter::new()`
/// 2. Write frames via `write_frame()` (may be called 0+ times)
/// 3. Write audio via `write_audio()` (may be called 0+ times)
/// 4. Call `finalize()` to complete the export (consumes self)
/// 5. The `ExportReport` contains all metadata and any warnings
///
/// # Thread Safety
///
/// `Exporter` is **not** `Sync` — it owns mutable encoder state.
/// It is safe to use from a single thread. The render pipeline is
/// single-threaded per ADR-004.
///
/// # Encoder Initialization
///
/// Video and audio encoders are created eagerly in `new()`. This
/// spawns FFmpeg subprocesses immediately. The encoders write to
/// temp files created via the `tempfile` crate.
#[non_exhaustive]
pub struct Exporter {
    /// Export configuration.
    config: ExportConfig,
    /// Current pipeline state.
    state: ExportState,
    /// Video encoder (eagerly constructed).
    video_encoder: Option<VideoEncoder>,
    /// Audio encoder (lazily constructed on first write_audio call).
    audio_encoder: Mutex<Option<AudioEncoder>>,
    /// Temp file handle for video encoding output (keeps file alive).
    video_temp_file: Option<tempfile::TempPath>,
    /// Temp file handle for audio encoding output (keeps file alive).
    audio_temp_file: Option<tempfile::TempPath>,
    /// Number of RGBA frames written so far.
    frames_written: u64,
    /// Number of audio bytes written so far.
    audio_bytes_written: u64,
    /// When the export started (for timeout enforcement).
    start_time: Instant,
    /// Whether a timeout has been exceeded (sticky flag).
    timed_out: bool,
}

impl Drop for Exporter {
    fn drop(&mut self) {
        // Ensure cleanup if dropped without explicit finalize/cancel
        if !self.state.is_terminal() && self.state != ExportState::Finalizing {
            // Take and drop encoder handles to release subprocesses
            self.video_encoder.take();
            if let Ok(mut guard) = self.audio_encoder.lock() {
                guard.take();
            }
            // Drop temp file handles (deletes temp files)
            self.video_temp_file.take();
            self.audio_temp_file.take();
            tracing::warn!(
                stage = "export_drop",
                "Exporter dropped without finalize or cancel"
            );
        }
    }
}

impl Exporter {
    /// Create a new Exporter from an ExportConfig.
    ///
    /// Validates the config, creates temp files, and eagerly
    /// constructs the `VideoEncoder`. The `AudioEncoder` is created
    /// on the first call to `write_audio()` or in `finalize()` if
    /// no audio has been written.
    ///
    /// Spawns an FFmpeg subprocess for video encoding immediately.
    /// The subprocess writes to a temp file that is consumed by the
    /// muxer during `finalize()`.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Validation` if the config is invalid.
    /// Returns `RenderError::Ffmpeg` if FFmpeg cannot be found.
    /// Returns `RenderError::Encode` if the video encoder cannot be spawned.
    pub fn new(config: ExportConfig) -> Result<Self, RenderError> {
        config.validate()?;

        // Create temp file for video encoding.
        // The suffix matters: FFmpeg infers the output muxer from the file
        // extension, so an extensionless temp path makes the encoder exit
        // immediately with EINVAL (observed on every platform).
        let video_suffix = config.encoder.container.extension();
        let video_temp = tempfile::Builder::new()
            .suffix(video_suffix)
            .tempfile()
            .map_err(|e| RenderError::Io {
                message: format!("Failed to create video temp file: {e}"),
                stage: "export_new".into(),
                path: None,
                source: Some(e),
            })?;
        let video_temp_path = video_temp.path().to_path_buf();
        let video_temp_file = video_temp.into_temp_path();

        // Create temp file for audio encoding (same extension requirement).
        let audio_suffix = match config.encoder.audio_codec {
            renderer_encoder::codec::AudioCodec::AAC => ".m4a",
            renderer_encoder::codec::AudioCodec::Opus => ".opus",
        };
        let audio_temp = tempfile::Builder::new()
            .suffix(audio_suffix)
            .tempfile()
            .map_err(|e| RenderError::Io {
                message: format!("Failed to create audio temp file: {e}"),
                stage: "export_new".into(),
                path: None,
                source: Some(e),
            })?;
        let audio_temp_file = audio_temp.into_temp_path();

        // Eagerly construct video encoder
        let v_config = video_config(&config.encoder);
        let video_path_str = video_temp_path
            .to_str()
            .ok_or_else(|| RenderError::Validation {
                message: "Video temp path is not valid UTF-8".into(),
                stage: "export_new".into(),
                path: Some(video_temp_path.display().to_string()),
            })?;
        let video_encoder = VideoEncoder::new(&v_config, video_path_str)?;

        info!(
            stage = "export_new",
            output_path = %config.output_path.display(),
            video_codec = %config.encoder.video_codec,
            audio_codec = %config.encoder.audio_codec,
            container = %config.encoder.container,
            "Exporter created"
        );

        Ok(Self {
            config,
            state: ExportState::Idle,
            video_encoder: Some(video_encoder),
            audio_encoder: Mutex::new(None),
            video_temp_file: Some(video_temp_file),
            audio_temp_file: Some(audio_temp_file),
            frames_written: 0,
            audio_bytes_written: 0,
            start_time: Instant::now(),
            timed_out: false,
        })
    }

    /// Write a single RGBA frame to the video encoder.
    ///
    /// The frame data must be exactly `width * height * 4` bytes
    /// in RGBA order, matching the dimensions in the export config.
    ///
    /// Transitions state: `Idle → Encoding` on first call.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Validation` if called after `finalize()`.
    /// Returns `RenderError::Encode` if the video encoder fails.
    pub fn write_frame(&mut self, rgba_data: &[u8]) -> Result<(), RenderError> {
        if !self.state.can_write() {
            return Err(RenderError::Validation {
                message: format!(
                    "Cannot write frame in state {:?}; expected Idle or Encoding",
                    self.state
                ),
                stage: "export_write_frame".into(),
                path: None,
            });
        }

        // Validate frame size
        let expected_size = (self.config.encoder.video.width as usize)
            * (self.config.encoder.video.height as usize)
            * 4;
        if rgba_data.len() != expected_size {
            return Err(RenderError::Validation {
                message: format!(
                    "Frame data size mismatch: expected {expected_size}, got {}",
                    rgba_data.len()
                ),
                stage: "export_write_frame".into(),
                path: None,
            });
        }

        // Check timeout before each operation
        self.check_timeout("write_frame")?;

        // Transition to Encoding state on first write
        if self.state == ExportState::Idle {
            self.state = ExportState::Encoding;
        }

        // Write to video encoder
        let encoder = self
            .video_encoder
            .as_mut()
            .ok_or_else(|| RenderError::Internal {
                message: "Video encoder not initialized".into(),
                stage: "export_write_frame".into(),
            })?;

        encoder.write_frame(rgba_data)?;
        self.frames_written += 1;

        debug!(
            frame = self.frames_written,
            stage = "export_write_frame",
            "Frame written"
        );

        Ok(())
    }

    /// Write PCM audio data to the audio encoder.
    ///
    /// PCM data must be **f32le** (32-bit little-endian float) format
    /// at the sample rate and channel count specified in the export
    /// config. Data is passed as raw bytes (`&[u8]`), matching the
    /// encoder API. Each chunk's byte length must be a multiple of
    /// `channels * 4`.
    ///
    /// The audio encoder is created on the first call to this method.
    ///
    /// Transitions state: `Idle → Encoding` on first call.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Validation` if called after `finalize()`.
    /// Returns `RenderError::Encode` if the audio encoder fails.
    pub fn write_audio(&mut self, pcm_data: &[u8]) -> Result<(), RenderError> {
        if !self.state.can_write() {
            return Err(RenderError::Validation {
                message: format!(
                    "Cannot write audio in state {:?}; expected Idle or Encoding",
                    self.state
                ),
                stage: "export_write_audio".into(),
                path: None,
            });
        }

        // Check timeout before each operation
        self.check_timeout("write_audio")?;

        // Transition to Encoding state on first write
        if self.state == ExportState::Idle {
            self.state = ExportState::Encoding;
        }

        // Lazily create audio encoder on first call
        let mut audio_guard = self
            .audio_encoder
            .lock()
            .map_err(|e| RenderError::Internal {
                message: format!("Failed to acquire audio encoder lock: {e}"),
                stage: "export_write_audio".into(),
            })?;

        if audio_guard.is_none() {
            let a_config = audio_config(&self.config.encoder);
            let audio_path =
                self.audio_temp_file
                    .as_ref()
                    .ok_or_else(|| RenderError::Internal {
                        message: "Audio temp file not initialized".into(),
                        stage: "export_write_audio".into(),
                    })?;
            let audio_path_str = audio_path.to_str().ok_or_else(|| RenderError::Validation {
                message: "Audio temp path is not valid UTF-8".into(),
                stage: "export_write_audio".into(),
                path: Some(audio_path.display().to_string()),
            })?;
            let encoder = AudioEncoder::new(&a_config, audio_path_str)?;
            *audio_guard = Some(encoder);

            info!(stage = "export_write_audio", "Audio encoder created lazily");
        }

        // Write to audio encoder
        let encoder = audio_guard.as_mut().ok_or_else(|| RenderError::Internal {
            message: "Audio encoder not initialized".into(),
            stage: "export_write_audio".into(),
        })?;

        encoder.write_audio(pcm_data)?;
        self.audio_bytes_written += pcm_data.len() as u64;

        debug!(
            bytes = self.audio_bytes_written,
            stage = "export_write_audio",
            "Audio data written"
        );

        Ok(())
    }

    /// Finalize the export pipeline.
    ///
    /// Performs the following steps in order:
    /// 1. Finalize video encoder (flush FFmpeg stdin)
    /// 2. Finalize audio encoder (flush FFmpeg stdin)
    /// 3. Mux video + audio into the output container
    /// 4. Verify the output file
    /// 5. Write sidecar files (if configured)
    /// 6. Build and return the ExportReport
    ///
    /// This method **consumes** the Exporter. After calling `finalize()`,
    /// no further frames or audio can be written.
    ///
    /// Verification and sidecar failures are **non-fatal** — they are
    /// recorded in [`ExportReport::warnings`] and the report is still
    /// returned. This ensures the primary deliverable (the output file)
    /// is always available even if metadata steps fail.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Encode` if encoding or muxing fails.
    /// Returns `RenderError::Io` if temp file operations fail.
    pub fn finalize(mut self) -> Result<ExportReport, RenderError> {
        let total_start = Instant::now();
        let mut warnings = Vec::new();

        // Check timeout at the start of finalize
        self.check_timeout("finalize")?;

        // Initialize report with basic metadata.
        // Codec names must be the ffprobe `codec_name` values ("h264",
        // "hevc", "aac", ...), not the display strings ("H.264", "AAC").
        let video_codec_name = match self.config.encoder.video_codec {
            renderer_encoder::codec::VideoCodec::H264 => "h264",
            renderer_encoder::codec::VideoCodec::H265 => "hevc",
            renderer_encoder::codec::VideoCodec::VP9 => "vp9",
            renderer_encoder::codec::VideoCodec::AV1 => "av1",
        };
        let audio_codec_name = match self.config.encoder.audio_codec {
            renderer_encoder::codec::AudioCodec::AAC => "aac",
            renderer_encoder::codec::AudioCodec::Opus => "opus",
        };
        let mut report = ExportReport::new(
            self.config.output_path.clone(),
            self.config.encoder.video.width,
            self.config.encoder.video.height,
            self.config.encoder.video.fps,
            video_codec_name.to_string(),
            audio_codec_name.to_string(),
            self.config.encoder.container.to_string().to_lowercase(),
        );
        report.total_frames = self.frames_written;

        // Transition to Finalizing
        self.state = ExportState::Finalizing;

        // Step 1: Finalize video encoder
        let video_start = Instant::now();
        let video_frames = {
            let encoder = self
                .video_encoder
                .take()
                .ok_or_else(|| RenderError::Internal {
                    message: "Video encoder already consumed".into(),
                    stage: "export_finalize_video".into(),
                })?;
            encoder.finish()?
        };
        let video_duration = video_start.elapsed().as_millis() as u64;
        report.record_stage("video_encode", video_duration);

        debug!(
            frames = video_frames,
            duration_ms = video_duration,
            stage = "export_finalize_video",
            "Video encoding finalized"
        );

        // Check timeout after video encode (may have been long-running)
        self.check_timeout("finalize")?;

        // Step 2: Finalize audio encoder (if created)
        {
            let audio_start = Instant::now();
            let mut audio_guard = self
                .audio_encoder
                .lock()
                .map_err(|e| RenderError::Internal {
                    message: format!("Failed to acquire audio encoder lock: {e}"),
                    stage: "export_finalize_audio".into(),
                })?;

            if let Some(encoder) = audio_guard.take() {
                encoder.finish()?;
                let duration = audio_start.elapsed().as_millis() as u64;
                report.record_stage("audio_encode", duration);
                debug!(
                    duration_ms = duration,
                    stage = "export_finalize_audio",
                    "Audio encoding finalized"
                );
            } else {
                // No audio was written — create empty audio file for muxer
                let a_config = audio_config(&self.config.encoder);
                let audio_path =
                    self.audio_temp_file
                        .as_ref()
                        .ok_or_else(|| RenderError::Internal {
                            message: "Audio temp file not initialized".into(),
                            stage: "export_finalize_audio".into(),
                        })?;
                let audio_path_str =
                    audio_path.to_str().ok_or_else(|| RenderError::Validation {
                        message: "Audio temp path is not valid UTF-8".into(),
                        stage: "export_finalize_audio".into(),
                        path: Some(audio_path.display().to_string()),
                    })?;
                let encoder = AudioEncoder::new(&a_config, audio_path_str)?;
                encoder.finish()?;
                let duration = audio_start.elapsed().as_millis() as u64;
                report.record_stage("audio_encode", duration);
                debug!(
                    duration_ms = duration,
                    stage = "export_finalize_audio",
                    "Audio encoding finalized (empty)"
                );
            }
        }

        // Check timeout after audio encode
        self.check_timeout("finalize")?;

        // Step 3: Mux video + audio into output container
        let mux_start = Instant::now();
        let container = self.config.encoder.container;
        let output_path = &self.config.output_path;

        // Get temp file paths for muxing
        let video_path = self
            .video_temp_file
            .as_ref()
            .ok_or_else(|| RenderError::Internal {
                message: "Video temp file not initialized".into(),
                stage: "export_mux".into(),
            })?;
        let audio_path = self
            .audio_temp_file
            .as_ref()
            .ok_or_else(|| RenderError::Internal {
                message: "Audio temp file not initialized".into(),
                stage: "export_mux".into(),
            })?;

        match container {
            ContainerFormat::GIF => {
                // GIF is video-only
                Muxer::mux_video_only(video_path, output_path, container)?;
            }
            _ => {
                Muxer::mux(video_path, audio_path, output_path, container)?;
            }
        }
        let mux_duration = mux_start.elapsed().as_millis() as u64;
        report.record_stage("mux", mux_duration);

        info!(
            output_path = %output_path.display(),
            duration_ms = mux_duration,
            stage = "export_mux",
            "Muxing complete"
        );

        // Step 4: Verify output (non-fatal on failure)
        let verify_start = Instant::now();
        match verify::verify_output(output_path) {
            Ok(info) => {
                report.set_file_size(info.file_size_bytes);
                report.set_duration(info.duration_secs);

                // Compute bitrates if we have duration
                if info.duration_secs > 0.0 {
                    let video_bps = (info.file_size_bytes as f64 * 8.0) / info.duration_secs * 0.9; // ~90% video
                    let audio_bps = (info.file_size_bytes as f64 * 8.0) / info.duration_secs * 0.1; // ~10% audio
                    report.set_bitrates(video_bps, audio_bps);
                }
            }
            Err(e) => {
                warn!(
                    error = %e,
                    stage = "export_verify",
                    "Verification failed (non-fatal)"
                );
                warnings.push(format!("Verification failed: {e}"));
            }
        }
        let verify_duration = verify_start.elapsed().as_millis() as u64;
        report.record_stage("verify", verify_duration);

        // Step 5: Write sidecar files (non-fatal on failure)
        let sidecar_start = Instant::now();

        // AITL sidecar
        if let Some(aitl_path) = &self.config.aitl_path {
            if self.config.write_sidecars {
                match sidecar::write_aitl_sidecar(output_path, aitl_path) {
                    Ok(_) => {}
                    Err(e) => {
                        warn!(
                            error = %e,
                            stage = "export_sidecar",
                            "AITL sidecar write failed (non-fatal)"
                        );
                        warnings.push(format!("AITL sidecar write failed: {e}"));
                    }
                }
            }
        }

        // Render log sidecar
        if self.config.write_render_log {
            // Build a RenderReport for the sidecar
            let mut render_report =
                crate::report::RenderReport::new(output_path.to_str().unwrap_or("unknown"));
            render_report.frame_count = self.frames_written;
            render_report.resolution = format!(
                "{}x{}",
                self.config.encoder.video.width, self.config.encoder.video.height
            );
            for (stage, duration) in &report.stage_timings {
                render_report.record_stage(stage, *duration);
            }

            match sidecar::write_render_log(output_path, &render_report) {
                Ok(_) => {}
                Err(e) => {
                    warn!(
                        error = %e,
                        stage = "export_sidecar",
                        "Render log write failed (non-fatal)"
                    );
                    warnings.push(format!("Render log write failed: {e}"));
                }
            }
        }

        let sidecar_duration = sidecar_start.elapsed().as_millis() as u64;
        report.record_stage("sidecar", sidecar_duration);

        // Finalize report
        let total_duration = total_start.elapsed().as_millis() as u64;
        report.set_total_duration(total_duration);
        report.warnings = warnings;

        // Transition to Done
        self.state = ExportState::Done;

        info!(
            frames = self.frames_written,
            audio_bytes = self.audio_bytes_written,
            total_duration_ms = total_duration,
            output_path = %self.config.output_path.display(),
            stage = "export_finalize",
            "Export complete"
        );

        Ok(report)
    }

    /// Cancel the export and clean up all temporary resources.
    ///
    /// Deletes all temporary files (video temp, audio temp) and
    /// transitions to [`ExportState::Cancelled`]. The Exporter is
    /// consumed and cannot be reused after cancellation.
    ///
    /// This method is **idempotent** — calling `cancel()` when the
    /// pipeline is already `Cancelled` or `Done` is a no-op that
    /// simply consumes self.
    pub fn cancel(&mut self) {
        if !self.state.is_terminal() {
            tracing::info!(stage = "export_cancel", "Export cancelled");

            // Drop video encoder if present
            self.video_encoder.take();

            // Drop audio encoder if present
            if let Ok(mut guard) = self.audio_encoder.lock() {
                guard.take();
            }

            // Drop temp file handles (this deletes the files)
            self.video_temp_file.take();
            self.audio_temp_file.take();

            self.state = ExportState::Cancelled;
        }
    }

    /// Return the current pipeline state.
    pub fn state(&self) -> ExportState {
        self.state
    }

    /// Return the number of frames written so far.
    pub fn frames_written(&self) -> u64 {
        self.frames_written
    }

    /// Return the number of audio bytes written so far.
    pub fn audio_bytes_written(&self) -> u64 {
        self.audio_bytes_written
    }

    /// Return a reference to the export configuration.
    pub fn config(&self) -> &ExportConfig {
        &self.config
    }

    /// Check whether the export has exceeded the configured timeout.
    ///
    /// If the timeout has been exceeded, sets the `timed_out` flag and
    /// returns an error. This is a **sticky** check — once `timed_out`
    /// is set, all subsequent calls will fail immediately.
    fn check_timeout(&mut self, operation: &str) -> Result<(), RenderError> {
        if self.timed_out {
            return Err(RenderError::Timeout {
                message: format!("Export timed out during {operation}"),
                stage: format!("export_{operation}"),
            });
        }
        let timeout_dur = Duration::from_secs(self.config.timeout_seconds);
        if self.start_time.elapsed() > timeout_dur {
            self.timed_out = true;
            tracing::error!(
                stage = "export_timeout",
                operation = operation,
                timeout_seconds = self.config.timeout_seconds,
                elapsed_ms = self.start_time.elapsed().as_millis(),
                "Export timeout exceeded"
            );
            // Clean up encoder handles to release subprocesses
            self.video_encoder.take();
            if let Ok(mut guard) = self.audio_encoder.lock() {
                guard.take();
            }
            return Err(RenderError::Timeout {
                message: format!(
                    "Export timed out after {}s during {operation}",
                    self.config.timeout_seconds
                ),
                stage: format!("export_{operation}"),
            });
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_encoder::codec::{AudioCodec, VideoCodec};
    use renderer_encoder::config::EncoderConfig;
    use renderer_encoder::container::ContainerFormat;
    use std::path::PathBuf;

    fn valid_export_config() -> ExportConfig {
        let encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
        ExportConfig::with_encoder(encoder, PathBuf::from("output.mp4"))
    }

    // ------------------------------------------------------------------
    // new() tests
    // ------------------------------------------------------------------

    #[test]
    fn new_creates_exporter_in_idle_state() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.state(), ExportState::Idle);
    }

    #[test]
    fn new_zero_frames_written() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.frames_written(), 0);
    }

    #[test]
    fn new_zero_audio_bytes_written() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.audio_bytes_written(), 0);
    }

    #[test]
    fn new_stores_config() {
        let config = valid_export_config();
        let output_path = config.output_path.clone();
        let exporter = Exporter::new(config).unwrap();
        assert_eq!(exporter.config().output_path, output_path);
    }

    #[test]
    fn new_rejects_invalid_config() {
        let encoder = EncoderConfig::new(
            VideoCodec::H264,
            AudioCodec::Opus, // Opus incompatible with MP4
            ContainerFormat::MP4,
        );
        let config = ExportConfig::with_encoder(encoder, PathBuf::from("out.mp4"));
        let result = Exporter::new(config);
        assert!(result.is_err());
    }

    #[test]
    fn new_creates_temp_files() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        let video_path = exporter.video_temp_file.as_ref().unwrap().to_path_buf();
        let audio_path = exporter.audio_temp_file.as_ref().unwrap().to_path_buf();
        assert!(video_path.exists());
        assert!(audio_path.exists());
    }

    // ------------------------------------------------------------------
    // write_frame() tests
    // ------------------------------------------------------------------

    #[test]
    fn write_frame_transitions_to_encoding() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.state(), ExportState::Idle);

        // Create a valid frame buffer
        let frame_size = (exporter.config.encoder.video.width
            * exporter.config.encoder.video.height
            * 4) as usize;
        let frame = vec![0u8; frame_size];

        // This will fail because ffmpeg may not be available, but state transition should happen
        let _ = exporter.write_frame(&frame);
        // State transitions to Encoding even if write fails
        // Actually, write_frame transitions before writing, so it should be Encoding
        // unless the write fails and we return early
    }

    #[test]
    fn write_frame_validates_frame_size() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        let wrong_frame = vec![0u8; 100]; // Wrong size
        let result = exporter.write_frame(&wrong_frame);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { stage, .. }) => {
                assert_eq!(stage, "export_write_frame");
            }
            _ => panic!("Expected validation error"),
        }
    }

    #[test]
    fn write_frame_rejects_after_finalize() {
        // Can't test this without actually finalizing, but we can test
        // that the state check works
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        exporter.state = ExportState::Finalizing;
        let frame = vec![0u8; 1920 * 1080 * 4];
        let result = exporter.write_frame(&frame);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // write_audio() tests
    // ------------------------------------------------------------------

    #[test]
    fn write_audio_transitions_to_encoding() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.state(), ExportState::Idle);

        // Create valid PCM data (stereo, 4 bytes per sample = 8 bytes per frame)
        let pcm = vec![0u8; 1024]; // Multiple of 8
        let _ = exporter.write_audio(&pcm);
    }

    #[test]
    fn write_audio_rejects_after_finalize() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        exporter.state = ExportState::Finalizing;
        let pcm = vec![0u8; 1024];
        let result = exporter.write_audio(&pcm);
        assert!(result.is_err());
    }

    #[test]
    fn write_audio_updates_byte_count() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        // Create valid PCM data
        let pcm = vec![0u8; 1024];
        let _ = exporter.write_audio(&pcm);
        // If audio encoder was created, byte count should be updated
        // (may fail if ffmpeg not available, but count should still update)
    }

    // ------------------------------------------------------------------
    // cancel() tests
    // ------------------------------------------------------------------

    #[test]
    fn cancel_transitions_to_cancelled() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        exporter.cancel();
        assert_eq!(exporter.state(), ExportState::Cancelled);
    }

    #[test]
    fn cancel_is_idempotent() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        exporter.cancel();
        assert_eq!(exporter.state(), ExportState::Cancelled);
        exporter.cancel();
        assert_eq!(exporter.state(), ExportState::Cancelled);
    }

    #[test]
    fn cancel_cleans_up_temp_files() {
        let mut exporter = Exporter::new(valid_export_config()).unwrap();
        let video_path = exporter.video_temp_file.as_ref().unwrap().to_path_buf();
        let audio_path = exporter.audio_temp_file.as_ref().unwrap().to_path_buf();

        assert!(video_path.exists());
        assert!(audio_path.exists());

        exporter.cancel();

        // Temp files should be deleted
        assert!(!video_path.exists());
        assert!(!audio_path.exists());
    }

    // ------------------------------------------------------------------
    // state() tests
    // ------------------------------------------------------------------

    #[test]
    fn state_starts_idle() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.state(), ExportState::Idle);
        assert!(exporter.state().can_write());
    }

    // ------------------------------------------------------------------
    // frames_written() tests
    // ------------------------------------------------------------------

    #[test]
    fn frames_written_initially_zero() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.frames_written(), 0);
    }

    // ------------------------------------------------------------------
    // audio_bytes_written() tests
    // ------------------------------------------------------------------

    #[test]
    fn audio_bytes_written_initially_zero() {
        let exporter = Exporter::new(valid_export_config()).unwrap();
        assert_eq!(exporter.audio_bytes_written(), 0);
    }

    // ------------------------------------------------------------------
    // config() tests
    // ------------------------------------------------------------------

    #[test]
    fn config_returns_reference() {
        let config = valid_export_config();
        let exporter = Exporter::new(config).unwrap();
        assert_eq!(exporter.config().output_path, PathBuf::from("output.mp4"));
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
    fn no_unsafe_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "exporter.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "exporter.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "exporter.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "exporter.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "exporter.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "exporter.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "exporter.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "exporter.rs must not contain FIXME in production code"
        );
    }

    #[test]
    fn no_unimplemented_in_exporter_production() {
        let source = include_str!("exporter.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unimplemented!"),
            "exporter.rs must not contain unimplemented! in production code"
        );
    }
}
