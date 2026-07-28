//! Video/audio encoding and muxing via external FFmpeg.
//!
//! This crate provides encoding primitives for the DocShort rendering
//! pipeline. Raw RGBA frames are piped to FFmpeg for video encoding
//! (H.264, H.265, VP9, AV1), PCM audio is piped for audio encoding
//! (AAC, Opus), and the streams are muxed into a container (MP4, MOV,
//! WebM, GIF).
//!
//! # Architecture
//!
//! - [`ffmpeg`] — FFmpeg binary discovery, caching, probing, and process management.
//! - [`codec`] — Video and audio codec definitions with FFmpeg flag mapping.
//! - [`container`] — Container format definitions and mux flag mapping.
//! - [`config`] — Centralized encoder configuration types.
//! - [`validation`] — Pre-flight and post-encode parameter validation.
//! - [`video`] — Video encoder (RGBA frames → compressed video).
//! - [`audio_enc`] — Audio encoder (PCM f32le → compressed audio).
//! - [`muxer`] — Combines encoded video + audio into a container.
//!
//! All encoding is done via external FFmpeg subprocesses (no FFI).
//! No `unsafe` code is used anywhere in this crate.
//!
//! # Codec Support
//!
//! | Codec | FFmpeg Encoder | Default CRF | CRF Range |
//! |-------|---------------|-------------|-----------|
//! | H.264 | libx264       | 23          | 0–51      |
//! | H.265 | libx265       | 28          | 0–51      |
//! | VP9   | libvpx-vp9    | 31          | 0–63      |
//! | AV1   | libsvtav1     | 50          | 0–63      |
//!
//! # Container Support
//!
//! | Container | Video Codecs      | Audio Codecs | Faststart |
//! |-----------|------------------|--------------|-----------|
//! | MP4       | H.264, H.265, AV1 | AAC          | Yes       |
//! | MOV       | H.264, H.265     | AAC          | No        |
//! | WebM      | VP9, AV1         | Opus         | No        |
//! | GIF       | (any)            | (none)       | No        |
//!
//! # FFmpeg Path Caching
//!
//! The [`ffmpeg`] module caches the discovered FFmpeg binary path for the
//! process lifetime. All modules that need FFmpeg go through
//! [`ffmpeg::ffmpeg_command()`], which uses the cached path. This avoids
//! repeated `which::which()` lookups per encoding operation.

pub mod audio_enc;
pub mod codec;
pub mod config;
pub mod container;
pub mod ffmpeg;
pub mod muxer;
pub mod validation;
pub mod video;

pub use renderer_core;

/// Architecture compliance: ensure no forbidden patterns exist in production
/// source across all modules.
///
/// These tests are the single source of truth for architecture compliance.
/// When new source files are added to this crate, add them to
/// [`PRODUCTION_FILES`] and to the `source_for` function so they are
/// automatically included in all checks.
#[cfg(test)]
mod arch_tests {
    /// All production source files in this crate.
    ///
    /// Used by architecture compliance tests to dynamically scan every file
    /// without maintaining a hardcoded per-test list.
    const PRODUCTION_FILES: &[&str] = &[
        "src/lib.rs",
        "src/ffmpeg.rs",
        "src/codec.rs",
        "src/container.rs",
        "src/config.rs",
        "src/validation.rs",
        "src/video.rs",
        "src/audio_enc.rs",
        "src/muxer.rs",
    ];

    /// Extracts only the production (non-test) portion of a source file.
    ///
    /// Everything from the first `#[cfg(test)]` line onward is considered
    /// test code and excluded from compliance checks.
    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }

    /// Returns the embedded source content for a given file path.
    ///
    /// Uses `include_str!` to embed source at compile time.
    fn source_for(file: &str) -> &'static str {
        match file {
            "src/lib.rs" => include_str!("lib.rs"),
            "src/ffmpeg.rs" => include_str!("ffmpeg.rs"),
            "src/codec.rs" => include_str!("codec.rs"),
            "src/container.rs" => include_str!("container.rs"),
            "src/config.rs" => include_str!("config.rs"),
            "src/validation.rs" => include_str!("validation.rs"),
            "src/video.rs" => include_str!("video.rs"),
            "src/audio_enc.rs" => include_str!("audio_enc.rs"),
            "src/muxer.rs" => include_str!("muxer.rs"),
            _ => panic!("Unknown source file in PRODUCTION_FILES: {file}"),
        }
    }

    /// Asserts that a production source file does not contain a given pattern.
    ///
    /// Skips everything from `#[cfg(test)]` onward.
    fn assert_no_pattern(pattern: &str, file: &str) {
        let source = source_for(file);
        let prod = production_code(source);
        assert!(
            !prod.contains(pattern),
            "{file} contains '{pattern}' in production code"
        );
    }

    /// Checks all production source files for `unsafe` usage.
    #[test]
    fn no_unsafe_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("unsafe ", file);
        }
    }

    /// Checks all production source files for `.unwrap()` usage.
    #[test]
    fn no_unwrap_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern(".unwrap()", file);
        }
    }

    /// Checks all production source files for `.expect()` usage.
    #[test]
    fn no_expect_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern(".expect(", file);
        }
    }

    /// Checks all production source files for `println!` usage.
    #[test]
    fn no_println_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("println!", file);
        }
    }

    /// Checks all production source files for `dbg!` usage.
    #[test]
    fn no_dbg_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("dbg!", file);
        }
    }

    /// Checks all production source files for `eprintln!` usage.
    #[test]
    fn no_eprintln_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("eprintln!", file);
        }
    }

    /// Checks all production source files for `todo!()` usage.
    #[test]
    fn no_todo_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("todo!", file);
        }
    }

    /// Checks all production source files for `unimplemented!()` usage.
    #[test]
    fn no_unimplemented_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("unimplemented!", file);
        }
    }

    /// Checks all production source files for `FIXME` comments.
    #[test]
    fn no_fixme_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("FIXME", file);
        }
    }

    /// Checks all production source files for mutable static declarations.
    #[test]
    fn no_mutable_statics_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("static mut ", file);
        }
    }

    /// Ensures all FFmpeg subprocess creation goes through `ffmpeg_command()`.
    ///
    /// No module except `ffmpeg.rs` should call `Command::new` directly.
    #[test]
    fn no_direct_command_new_in_non_ffmpeg_files() {
        for file in PRODUCTION_FILES {
            if *file == "src/ffmpeg.rs" {
                continue;
            }
            assert_no_pattern("Command::new", file);
        }
    }

    /// Ensures no untyped error returns (`Box<dyn Error>`, `anyhow`).
    #[test]
    fn no_untyped_error_returns() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("Box<dyn", file);
            assert_no_pattern("anyhow::", file);
        }
    }
}
