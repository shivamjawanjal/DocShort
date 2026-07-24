//! Video/audio encoding and muxing via external FFmpeg.
//!
//! This crate provides encoding primitives for the DocShort rendering
//! pipeline. Raw RGBA frames are piped to FFmpeg for H.264 video encoding,
//! PCM audio is piped for AAC encoding, and the two streams are muxed into
//! an MP4 container.
//!
//! # Architecture
//!
//! - [`ffmpeg`] — FFmpeg binary discovery and process management.
//! - [`video`] — H.264 video encoder (RGBA frames → MP4).
//! - [`audio_enc`] — AAC audio encoder (PCM f32le → AAC).
//! - [`muxer`] — Combines encoded video + audio into MP4.
//!
//! All encoding is done via external FFmpeg subprocesses (no FFI).
//! No `unsafe` code is used anywhere in this crate.

pub mod audio_enc;
pub mod ffmpeg;
pub mod muxer;
pub mod video;

pub use renderer_core;

/// Architecture compliance: ensure no `unsafe` exists in production source.
#[cfg(test)]
mod arch_tests {
    /// Checks all production source files for `unsafe` usage.
    #[test]
    fn no_unsafe_in_any_production_file() {
        check_no_pattern("unsafe ", "src/lib.rs");
        check_no_pattern("unsafe ", "src/ffmpeg.rs");
        check_no_pattern("unsafe ", "src/video.rs");
        check_no_pattern("unsafe ", "src/audio_enc.rs");
        check_no_pattern("unsafe ", "src/muxer.rs");
    }

    /// Checks all production source files for `unwrap()` usage.
    #[test]
    fn no_unwrap_in_any_production_file() {
        check_no_pattern(".unwrap()", "src/lib.rs");
        check_no_pattern(".unwrap()", "src/ffmpeg.rs");
        check_no_pattern(".unwrap()", "src/video.rs");
        check_no_pattern(".unwrap()", "src/audio_enc.rs");
        check_no_pattern(".unwrap()", "src/muxer.rs");
    }

    /// Checks all production source files for `println!` usage.
    #[test]
    fn no_println_in_any_production_file() {
        check_no_pattern("println!", "src/lib.rs");
        check_no_pattern("println!", "src/ffmpeg.rs");
        check_no_pattern("println!", "src/video.rs");
        check_no_pattern("println!", "src/audio_enc.rs");
        check_no_pattern("println!", "src/muxer.rs");
    }

    /// Checks all production source files for `todo!()` usage.
    #[test]
    fn no_todo_in_any_production_file() {
        check_no_pattern("todo!", "src/lib.rs");
        check_no_pattern("todo!", "src/ffmpeg.rs");
        check_no_pattern("todo!", "src/video.rs");
        check_no_pattern("todo!", "src/audio_enc.rs");
        check_no_pattern("todo!", "src/muxer.rs");
    }

    /// Checks all production source files for `unimplemented!()` usage.
    #[test]
    fn no_unimplemented_in_any_production_file() {
        check_no_pattern("unimplemented!", "src/lib.rs");
        check_no_pattern("unimplemented!", "src/ffmpeg.rs");
        check_no_pattern("unimplemented!", "src/video.rs");
        check_no_pattern("unimplemented!", "src/audio_enc.rs");
        check_no_pattern("unimplemented!", "src/muxer.rs");
    }

    /// Checks all production source files for `FIXME` comments.
    #[test]
    fn no_fixme_in_any_production_file() {
        check_no_pattern("FIXME", "src/lib.rs");
        check_no_pattern("FIXME", "src/ffmpeg.rs");
        check_no_pattern("FIXME", "src/video.rs");
        check_no_pattern("FIXME", "src/audio_enc.rs");
        check_no_pattern("FIXME", "src/muxer.rs");
    }

    fn check_no_pattern(pattern: &str, file: &str) {
        let source = match file {
            "src/lib.rs" => include_str!("lib.rs"),
            "src/ffmpeg.rs" => include_str!("ffmpeg.rs"),
            "src/video.rs" => include_str!("video.rs"),
            "src/audio_enc.rs" => include_str!("audio_enc.rs"),
            "src/muxer.rs" => include_str!("muxer.rs"),
            _ => return,
        };
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains(pattern),
            "{file} contains '{pattern}' in production code"
        );
    }
}
