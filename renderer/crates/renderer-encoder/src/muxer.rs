//! Muxing encoded video and audio into an MP4 container.
//!
//! Combines separately encoded H.264 video and AAC audio streams into
//! a single MP4 file using FFmpeg's stream copy mode for efficiency.

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::ffmpeg;

/// Muxer that combines encoded video and audio files into an MP4 container.
///
/// Uses FFmpeg with `-c copy` (stream copy) to avoid re-encoding,
/// making the mux operation nearly instant.
///
/// # Examples
///
/// ```no_run
/// use renderer_encoder::muxer::Muxer;
///
/// let output = Muxer::mux("video.h264", "audio.aac", "output.mp4")?;
/// # Ok::<(), renderer_core::error::RenderError>(())
/// ```
pub struct Muxer;

impl Muxer {
    /// Combines a video file and an audio file into a single MP4.
    ///
    /// Uses FFmpeg stream copy mode (`-c copy`) and `-shortest` to
    /// match the duration of the shorter stream.
    ///
    /// # Arguments
    ///
    /// * `video_path` - Path to the encoded H.264 video file.
    /// * `audio_path` - Path to the encoded AAC audio file.
    /// * `output_path` - Path for the combined MP4 output.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` if FFmpeg fails or exits with an error.
    /// Returns `RenderError::Encode` if paths are invalid.
    pub fn mux(video_path: &str, audio_path: &str, output_path: &str) -> Result<(), RenderError> {
        debug!(
            video_path,
            audio_path, output_path, "Starting mux operation"
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.args([
            "-i",
            video_path,
            "-i",
            audio_path,
            "-c",
            "copy",
            "-shortest",
            output_path,
        ]);

        let stderr = ffmpeg::execute_ffmpeg(&mut cmd)?;

        // Verify the output file exists
        let output = Path::new(output_path);
        if !output.exists() {
            return Err(RenderError::Ffmpeg {
                message: format!("Muxing completed but output file not found: {output_path}"),
                stage: "mux".into(),
                exit_code: None,
            });
        }

        let file_size = std::fs::metadata(output).map(|m| m.len()).unwrap_or(0);
        info!(output_path, file_size, "Muxing complete");
        let _ = stderr;
        Ok(())
    }

    /// Muxes video and audio, returning the output file size.
    ///
    /// Same as [`Muxer::mux`] but also returns the size of the
    /// resulting file in bytes.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` or `RenderError::Encode` on failure.
    pub fn mux_with_size(
        video_path: &str,
        audio_path: &str,
        output_path: &str,
    ) -> Result<u64, RenderError> {
        Self::mux(video_path, audio_path, output_path)?;
        let metadata = std::fs::metadata(output_path).map_err(|e| RenderError::Io {
            message: format!("Cannot stat mux output: {output_path}: {e}"),
            stage: "mux".into(),
            path: Some(output_path.into()),
            source: Some(e),
        })?;
        Ok(metadata.len())
    }

    /// Muxes video-only (no audio track) into an MP4.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` on failure.
    pub fn mux_video_only(video_path: &str, output_path: &str) -> Result<(), RenderError> {
        debug!(video_path, output_path, "Starting video-only mux");

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.args(["-i", video_path, "-c", "copy", output_path]);

        let stderr = ffmpeg::execute_ffmpeg(&mut cmd)?;

        let output = Path::new(output_path);
        if !output.exists() {
            return Err(RenderError::Ffmpeg {
                message: format!("Video-only mux completed but output not found: {output_path}"),
                stage: "mux".into(),
                exit_code: None,
            });
        }

        info!(output_path, "Video-only mux complete");
        let _ = stderr;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mux_fails_with_missing_files() {
        let result = Muxer::mux(
            "nonexistent_video.mp4",
            "nonexistent_audio.aac",
            "output.mp4",
        );
        match result {
            Ok(()) => panic!("Expected error for missing files"),
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert!(stage == "mux" || stage == "ffmpeg_exec" || stage == "ffmpeg_discovery");
            }
            Err(e) => panic!("Unexpected error variant: {e:?}"),
        }
    }

    #[test]
    fn mux_with_size_fails_with_missing_files() {
        let result = Muxer::mux_with_size("nonexistent.mp4", "nonexistent.aac", "out.mp4");
        match result {
            Ok(_) => panic!("Expected error"),
            Err(RenderError::Ffmpeg { .. }) => {}
            Err(RenderError::Io { .. }) => {}
            Err(e) => panic!("Unexpected error: {e:?}"),
        }
    }

    #[test]
    fn mux_video_only_fails_with_missing_file() {
        let result = Muxer::mux_video_only("nonexistent.mp4", "output.mp4");
        match result {
            Ok(()) => panic!("Expected error"),
            Err(RenderError::Ffmpeg { stage, .. }) => {
                assert!(stage == "mux" || stage == "ffmpeg_exec" || stage == "ffmpeg_discovery");
            }
            Err(e) => panic!("Unexpected error variant: {e:?}"),
        }
    }

    #[test]
    fn muxer_struct_is_unit_type() {
        // Muxer is a unit struct with only static methods
        let _ = Muxer;
    }

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "muxer.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("muxer.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "muxer.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("muxer.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains("println!"),
                "muxer.rs line {}: println! in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}
