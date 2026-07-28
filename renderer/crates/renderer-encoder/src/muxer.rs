//! Muxing encoded video and audio into a container.
//!
//! Combines separately encoded video and audio streams into a single
//! container file using FFmpeg's stream copy mode for efficiency.
//! Supports MP4, MOV, WebM, and GIF container formats.
//!
//! All FFmpeg subprocess creation goes through [`crate::ffmpeg::ffmpeg_command`],
//! which uses the process-wide cached FFmpeg binary path.

use std::path::Path;

use renderer_core::error::RenderError;
use tracing::{debug, info};

use crate::container::ContainerFormat;
use crate::ffmpeg;

/// Muxer that combines encoded video and audio files into a container.
///
/// Uses FFmpeg with `-c copy` (stream copy) to avoid re-encoding,
/// making the mux operation nearly instant.
///
/// # Container Support
///
/// | Container | Video Codecs     | Audio Codecs | Faststart |
/// |-----------|-----------------|--------------|-----------|
/// | MP4       | H.264, H.265, AV1 | AAC          | Yes       |
/// | MOV       | H.264, H.265    | AAC          | No        |
/// | WebM      | VP9, AV1        | Opus         | No        |
/// | GIF       | (any)           | (none)       | No        |
///
/// # Examples
///
/// ```no_run
/// use std::path::Path;
/// use renderer_encoder::muxer::Muxer;
/// use renderer_encoder::container::ContainerFormat;
///
/// Muxer::mux(
///     Path::new("video.h264"),
///     Path::new("audio.aac"),
///     Path::new("output.mp4"),
///     ContainerFormat::MP4,
/// )?;
/// # Ok::<(), renderer_core::error::RenderError>(())
/// ```
pub struct Muxer;

impl Muxer {
    /// Combines a video file and an audio file into a single container.
    ///
    /// Uses FFmpeg stream copy mode (`-c copy`) and `-shortest` to
    /// match the duration of the shorter stream. Container-specific
    /// flags (e.g., `-movflags +faststart` for MP4) are applied
    /// automatically based on the `container` parameter.
    ///
    /// # Arguments
    ///
    /// * `video_path` - Path to the encoded video file.
    /// * `audio_path` - Path to the encoded audio file.
    /// * `output_path` - Path for the combined output container.
    /// * `container` - The target container format.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` if FFmpeg fails or exits with an error.
    /// Returns `RenderError::Validation` if paths cannot be converted to strings.
    pub fn mux(
        video_path: &Path,
        audio_path: &Path,
        output_path: &Path,
        container: ContainerFormat,
    ) -> Result<(), RenderError> {
        let video_str = path_to_str(video_path, "video_path")?;
        let audio_str = path_to_str(audio_path, "audio_path")?;
        let output_str = path_to_str(output_path, "output_path")?;

        debug!(
            video_path = video_str,
            audio_path = audio_str,
            output_path = output_str,
            container = %container,
            "Starting mux operation"
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.args(["-i", video_str, "-i", audio_str, "-c", "copy", "-shortest"]);

        // Container-specific flags
        for flag in container.extra_mux_flags() {
            cmd.arg(flag);
        }

        cmd.arg(output_str);

        let _stderr = ffmpeg::execute_ffmpeg(&mut cmd)?;

        if !output_path.exists() {
            return Err(RenderError::Ffmpeg {
                message: format!("Muxing completed but output file not found: {output_str}"),
                stage: "mux".into(),
                exit_code: None,
            });
        }

        let file_size = std::fs::metadata(output_path).map(|m| m.len()).unwrap_or(0);
        info!(output_path = output_str, file_size, "Muxing complete");
        Ok(())
    }

    /// Muxes video and audio, returning the output file size.
    ///
    /// Same as [`Muxer::mux`] but also returns the size of the
    /// resulting file in bytes.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` or `RenderError::Validation` on failure.
    pub fn mux_with_size(
        video_path: &Path,
        audio_path: &Path,
        output_path: &Path,
        container: ContainerFormat,
    ) -> Result<u64, RenderError> {
        Self::mux(video_path, audio_path, output_path, container)?;
        let output_str = path_to_str(output_path, "output_path")?;
        let metadata = std::fs::metadata(output_path).map_err(|e| RenderError::Io {
            message: format!("Cannot stat mux output: {output_str}: {e}"),
            stage: "mux".into(),
            path: Some(output_str.to_owned()),
            source: Some(e),
        })?;
        Ok(metadata.len())
    }

    /// Muxes video-only (no audio track) into a container.
    ///
    /// Used for video-only containers like GIF, or when audio is absent.
    ///
    /// # Arguments
    ///
    /// * `video_path` - Path to the encoded video file.
    /// * `output_path` - Path for the output container.
    /// * `container` - The target container format.
    ///
    /// # Errors
    ///
    /// Returns `RenderError::Ffmpeg` on failure.
    pub fn mux_video_only(
        video_path: &Path,
        output_path: &Path,
        container: ContainerFormat,
    ) -> Result<(), RenderError> {
        let video_str = path_to_str(video_path, "video_path")?;
        let output_str = path_to_str(output_path, "output_path")?;

        debug!(
            video_path = video_str,
            output_path = output_str,
            container = %container,
            "Starting video-only mux"
        );

        let mut cmd = ffmpeg::ffmpeg_command()?;
        cmd.args(["-i", video_str, "-c", "copy"]);

        // Container-specific flags
        for flag in container.extra_mux_flags() {
            cmd.arg(flag);
        }

        cmd.arg(output_str);

        let stderr = ffmpeg::execute_ffmpeg(&mut cmd)?;

        if !output_path.exists() {
            return Err(RenderError::Ffmpeg {
                message: format!("Video-only mux completed but output not found: {output_str}"),
                stage: "mux".into(),
                exit_code: None,
            });
        }

        info!(output_path = output_str, "Video-only mux complete");
        let _ = stderr;
        Ok(())
    }
}

/// Converts a `&Path` to `&str`, returning an error if the path is not
/// valid UTF-8.
fn path_to_str<'a>(path: &'a Path, field_name: &str) -> Result<&'a str, RenderError> {
    path.to_str().ok_or_else(|| RenderError::Validation {
        message: format!("{field_name} is not valid UTF-8: {}", path.display()),
        stage: "mux".into(),
        path: Some(path.display().to_string()),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mux_fails_with_missing_files() {
        let result = Muxer::mux(
            Path::new("nonexistent_video.mp4"),
            Path::new("nonexistent_audio.aac"),
            Path::new("output.mp4"),
            ContainerFormat::MP4,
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
        let result = Muxer::mux_with_size(
            Path::new("nonexistent.mp4"),
            Path::new("nonexistent.aac"),
            Path::new("out.mp4"),
            ContainerFormat::MP4,
        );
        match result {
            Ok(_) => panic!("Expected error"),
            Err(RenderError::Ffmpeg { .. }) => {}
            Err(RenderError::Io { .. }) => {}
            Err(e) => panic!("Unexpected error: {e:?}"),
        }
    }

    #[test]
    fn mux_video_only_fails_with_missing_file() {
        let result = Muxer::mux_video_only(
            Path::new("nonexistent.mp4"),
            Path::new("output.mp4"),
            ContainerFormat::MP4,
        );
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
        let _ = Muxer;
    }

    // --- Architecture compliance ---

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "muxer.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "muxer.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".expect("),
            "muxer.rs must not contain expect() in production code"
        );
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "muxer.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_dbg_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("dbg!"),
            "muxer.rs must not contain dbg! in production code"
        );
    }

    #[test]
    fn no_eprintln_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("eprintln!"),
            "muxer.rs must not contain eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("todo!"),
            "muxer.rs must not contain todo! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("muxer.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("FIXME"),
            "muxer.rs must not contain FIXME in production code"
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
