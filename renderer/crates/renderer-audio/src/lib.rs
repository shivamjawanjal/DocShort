//! # renderer-audio
//!
//! Audio mixing via external FFmpeg subprocess.
//!
//! This crate provides audio decoding, mixing, ducking (sidechain
//! compression), and fading for the DocShort renderer pipeline.
//! All operations are performed by spawning FFmpeg subprocesses —
//! no C++ FFI is used.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code** — every
//!   error path is explicit.
//! - **No external network calls, no async** — the crate is
//!   synchronous and self-contained.
//! - **FFmpeg discovery** uses the `which` crate with a cached path.
//!
//! # Quick Start
//!
//! ```no_run
//! use renderer_audio::mixer::{AudioMixer, AudioFormat};
//! use std::path::Path;
//!
//! let mixer = AudioMixer::new();
//! let pcm = mixer.decode_audio(Path::new("narration.wav")).unwrap();
//! ```

pub mod ffmpeg;
pub mod mixer;

pub use mixer::{AudioFormat, AudioMixer};
pub use renderer_core;

/// Re-export the error type for convenience.
pub use renderer_core::error::RenderError;

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_lib_module() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "lib.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("lib.rs");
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
                "lib.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "lib.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "lib.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // Re-export tests
    // ---------------------------------------------------------------

    #[test]
    fn audio_mixer_reexported() {
        let _mixer = AudioMixer::new();
    }

    #[test]
    fn audio_format_reexported() {
        let _format = AudioFormat::default();
    }

    #[test]
    fn render_error_reexported() {
        let err = RenderError::Ffmpeg {
            message: "test".into(),
            stage: "test".into(),
            exit_code: None,
        };
        assert_eq!(err.variant_name(), "ffmpeg");
    }

    // ---------------------------------------------------------------
    // Architecture tests for sub-modules
    // ---------------------------------------------------------------

    #[test]
    fn ffmpeg_module_no_unsafe() {
        let source = include_str!("ffmpeg.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "ffmpeg.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn ffmpeg_module_no_unwrap() {
        let source = include_str!("ffmpeg.rs");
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
                "ffmpeg.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn mixer_module_no_unsafe() {
        let source = include_str!("mixer.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "mixer.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn mixer_module_no_unwrap() {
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
}
