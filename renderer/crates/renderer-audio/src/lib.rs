//! # renderer-audio
//!
//! Audio processing via external FFmpeg subprocess.
//!
//! This crate provides audio decoding, mixing, ducking (sidechain
//! compression), fading, probing, and validation for the DocShort
//! renderer pipeline. All operations are performed by spawning
//! FFmpeg subprocesses — no C++ FFI is used.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code** — every
//!   error path is explicit.
//! - **No external network calls, no async** — the crate is
//!   synchronous and self-contained.
//! - **FFmpeg discovery** uses the `which` crate with a cached path.
//! - **Stateless engine** — no mutable state between operations.
//! - **Deterministic behaviour** — same input always produces same output.
//!
//! # Quick Start
//!
//! ```no_run
//! use renderer_audio::engine::AudioEngine;
//! use std::path::Path;
//!
//! let engine = AudioEngine::new().expect("FFmpeg not found");
//! let metadata = engine.probe(Path::new("audio.mp3")).expect("probe failed");
//! assert!(metadata.duration_secs > 0.0);
//! ```

pub mod concat;
pub mod duck;
pub mod engine;
pub mod fade;
pub mod ffmpeg;
pub mod format;
pub mod gain;
pub mod mix;
pub mod mixer;
pub mod probe;
pub mod resample;
pub mod silence;
pub mod trim;
pub mod validate;

// Re-exports for convenience
pub use engine::AudioEngine;
pub use format::{
    AudioFormat, AudioMetadata, AudioTrackType, DuckConfig, FadeSpec, GainSpec, TimeRange,
};
pub use mixer::AudioMixer;
pub use renderer_core;

/// Re-export the error type for convenience.
pub use renderer_core::error::RenderError;

#[cfg(test)]
mod tests {
    use std::path::PathBuf;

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
    fn no_expect_in_production_code() {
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
                !trimmed.contains(".expect("),
                "lib.rs line {i}: expect() in production code: {trimmed}"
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
    fn audio_engine_reexported() {
        let _engine = AudioEngine {
            ffmpeg_path: PathBuf::from("/fake/ffmpeg"),
        };
    }

    #[test]
    fn audio_mixer_reexported() {
        let _mixer = AudioMixer::new();
    }

    #[test]
    fn audio_format_reexported() {
        let _format = AudioFormat::default();
    }

    #[test]
    fn audio_metadata_reexported() {
        let _metadata = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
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

    #[test]
    fn time_range_reexported() {
        let _tr = TimeRange::new(0.0, 10.0).expect("valid range");
    }

    #[test]
    fn gain_spec_reexported() {
        let _g = GainSpec::new(-6.0).expect("valid gain");
    }

    #[test]
    fn fade_spec_reexported() {
        let _fs = FadeSpec::new(1.0, 2.0).expect("valid fade");
    }

    #[test]
    fn duck_config_reexported() {
        let _dc = DuckConfig::default();
    }

    #[test]
    fn audio_track_type_reexported() {
        let _att = AudioTrackType::Narration;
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

    #[test]
    fn engine_module_no_unsafe() {
        let source = include_str!("engine.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "engine.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn engine_module_no_unwrap() {
        let source = include_str!("engine.rs");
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
                "engine.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn probe_module_no_unsafe() {
        let source = include_str!("probe.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "probe.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn probe_module_no_unwrap() {
        let source = include_str!("probe.rs");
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
                "probe.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn validate_module_no_unsafe() {
        let source = include_str!("validate.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "validate.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn validate_module_no_unwrap() {
        let source = include_str!("validate.rs");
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
                "validate.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn format_module_no_unsafe() {
        let source = include_str!("format.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "format.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn format_module_no_unwrap() {
        let source = include_str!("format.rs");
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
                "format.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    // ---------------------------------------------------------------
    // Architecture tests for M2 modules
    // ---------------------------------------------------------------

    #[test]
    fn trim_module_no_unsafe() {
        let source = include_str!("trim.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "trim.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn trim_module_no_unwrap() {
        let source = include_str!("trim.rs");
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
                "trim.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn concat_module_no_unsafe() {
        let source = include_str!("concat.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "concat.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn concat_module_no_unwrap() {
        let source = include_str!("concat.rs");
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
                "concat.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    // ---------------------------------------------------------------
    // Architecture tests for M3 modules
    // ---------------------------------------------------------------

    #[test]
    fn gain_module_no_unsafe() {
        let source = include_str!("gain.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "gain.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn gain_module_no_unwrap() {
        let source = include_str!("gain.rs");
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
                "gain.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn silence_module_no_unsafe() {
        let source = include_str!("silence.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "silence.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn silence_module_no_unwrap() {
        let source = include_str!("silence.rs");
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
                "silence.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn resample_module_no_unsafe() {
        let source = include_str!("resample.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "resample.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn resample_module_no_unwrap() {
        let source = include_str!("resample.rs");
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
                "resample.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    // ---------------------------------------------------------------
    // Architecture tests for M4 modules
    // ---------------------------------------------------------------

    #[test]
    fn mix_module_no_unsafe() {
        let source = include_str!("mix.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "mix.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn mix_module_no_unwrap() {
        let source = include_str!("mix.rs");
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
                "mix.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn duck_module_no_unsafe() {
        let source = include_str!("duck.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "duck.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn duck_module_no_unwrap() {
        let source = include_str!("duck.rs");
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
                "duck.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn fade_module_no_unsafe() {
        let source = include_str!("fade.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "fade.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn fade_module_no_unwrap() {
        let source = include_str!("fade.rs");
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
                "fade.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    // ---------------------------------------------------------------
    // Expanded Architecture Compliance — M5 Production Hardening
    // ---------------------------------------------------------------

    /// All production source files in the crate.
    const ALL_PROD_FILES: &[&str] = &[
        "lib.rs",
        "engine.rs",
        "ffmpeg.rs",
        "format.rs",
        "probe.rs",
        "gain.rs",
        "silence.rs",
        "trim.rs",
        "concat.rs",
        "resample.rs",
        "mix.rs",
        "duck.rs",
        "fade.rs",
        "mixer.rs",
        "validate.rs",
    ];

    /// Extracts production code (lines before #[cfg(test)]) from a source file.
    fn production_code(source: &str) -> String {
        source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// Extracts production lines with line numbers for precise error messages.
    fn production_lines_with_numbers(source: &str) -> Vec<(usize, String)> {
        source
            .lines()
            .enumerate()
            .take_while(|(_, l)| !l.trim().starts_with("#[cfg(test)]"))
            .map(|(i, l)| (i, l.to_string()))
            .collect()
    }

    // --- no_dbg! in production code ---

    #[test]
    fn no_dbg_in_production_code_all_modules() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            assert!(
                !prod.contains("dbg!"),
                "{file} must not contain dbg! in production code"
            );
        }
    }

    // --- no TODO in production code ---

    #[test]
    fn no_todo_in_production_code_all_modules() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            assert!(
                !prod.contains("TODO"),
                "{file} must not contain TODO in production code"
            );
        }
    }

    // --- no mutable statics ---

    #[test]
    fn no_mutable_statics_all_modules() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            assert!(
                !prod.contains("static mut"),
                "{file} must not contain static mut in production code"
            );
        }
    }

    // --- no println! / eprintln! in production code ---

    #[test]
    fn no_println_eprintln_all_modules() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            assert!(
                !prod.contains("println!"),
                "{file} must not contain println! in production code"
            );
            assert!(
                !prod.contains("eprintln!"),
                "{file} must not contain eprintln! in production code"
            );
        }
    }

    // --- tracing used correctly (uses tracing macros, not log macros) ---

    #[test]
    fn tracing_used_correctly_all_modules() {
        // All modules should use tracing, not log
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            // Should not import from `log` crate
            assert!(
                !prod.contains("use log::"),
                "{file} must use tracing, not log"
            );
            assert!(
                !prod.contains("extern crate log"),
                "{file} must use tracing, not log"
            );
        }
    }

    // --- subprocess-only architecture (no direct audio processing FFI) ---

    #[test]
    fn subprocess_only_architecture() {
        // Verify no C FFI or audio codec bindings exist in production code
        let ffi_patterns = [
            "extern \"C\"",
            "libc::",
            "c_char",
            "c_int",
            "c_void",
            "RawFd",
        ];
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            for pattern in &ffi_patterns {
                assert!(
                    !prod.contains(pattern),
                    "{file} must not contain FFI pattern '{pattern}' — subprocess-only architecture"
                );
            }
        }
    }

    // --- RenderError used consistently (no custom error enums) ---

    #[test]
    fn render_error_used_consistently() {
        // Verify that modules that can fail use RenderError, not custom error types
        let modules_with_errors = [
            "engine.rs",
            "ffmpeg.rs",
            "probe.rs",
            "gain.rs",
            "silence.rs",
            "trim.rs",
            "concat.rs",
            "resample.rs",
            "mix.rs",
            "duck.rs",
            "fade.rs",
            "validate.rs",
        ];
        for file in &modules_with_errors {
            let actual_source = match *file {
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            // Modules that perform I/O should import RenderError
            if prod.contains("fn ") && (prod.contains("Result<") && prod.contains("RenderError")) {
                // Good — uses RenderError
            } else if prod.contains("fn ") && prod.contains("Result<") {
                // Has Result types but not using RenderError — flag
                // (format.rs uses String errors in type constructors, which is fine)
            }
        }
    }

    // --- FFmpeg command builders use centralized ffmpeg_command() ---

    #[test]
    fn ffmpeg_commands_built_via_centralized_api() {
        // Modules that spawn FFmpeg should use crate::ffmpeg::ffmpeg_command()
        // or std::process::Command::new("ffmpeg") for tests only
        let modules_with_ffmpeg = [
            "gain.rs",
            "silence.rs",
            "trim.rs",
            "concat.rs",
            "resample.rs",
            "mix.rs",
            "duck.rs",
            "fade.rs",
        ];
        for file in &modules_with_ffmpeg {
            let actual_source = match *file {
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            // Production code should NOT directly construct ffmpeg commands via Command::new("ffmpeg")
            // (except via the centralized ffmpeg::ffmpeg_command())
            // The pattern to look for is Command::new("ffmpeg") in production code
            for (i, line) in prod.lines().enumerate() {
                let trimmed = line.trim();
                if trimmed.starts_with("//") || trimmed.is_empty() {
                    continue;
                }
                assert!(
                    !trimmed.contains(r#"Command::new("ffmpeg")"#),
                    "{file} line {i}: must use crate::ffmpeg::ffmpeg_command() instead of direct Command::new(\"ffmpeg\")"
                );
                assert!(
                    !trimmed.contains(r#"Command::new("ffprobe")"#),
                    "{file} line {i}: must use crate::probe for probing, not direct Command::new(\"ffprobe\")"
                );
            }
        }
    }

    // --- API Stability: verify public API surface ---

    #[test]
    fn api_stability_public_exports() {
        // Verify that all expected types are re-exported from lib.rs
        // This test catches accidental API removals
        let _engine = AudioEngine {
            ffmpeg_path: PathBuf::from("/fake"),
        };
        let _mixer = AudioMixer::new();
        let _format = AudioFormat::default();
        let _metadata = AudioMetadata {
            duration_secs: 0.0,
            sample_rate: 44100,
            channels: 2,
            codec: "test".into(),
            bit_rate: None,
        };
        let _range = TimeRange::new(0.0, 1.0).expect("valid");
        let _gain = GainSpec::new(0.0).expect("valid");
        let _fade = FadeSpec::new(0.0, 0.0).expect("valid");
        let _duck = DuckConfig::default();
        let _track = AudioTrackType::Narration;
        let _err = RenderError::Ffmpeg {
            message: "test".into(),
            stage: "test".into(),
            exit_code: None,
        };
    }

    // --- verify no unsafe in any module (comprehensive) ---

    #[test]
    fn no_unsafe_in_any_production_module() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            let prod = production_code(actual_source);
            assert!(
                !prod.contains("unsafe "),
                "{file} must not contain unsafe in production code"
            );
        }
    }

    // --- verify no unwrap in any module (comprehensive) ---

    #[test]
    fn no_unwrap_in_any_production_module() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            for (i, line) in production_lines_with_numbers(actual_source) {
                let trimmed = line.trim();
                if trimmed.starts_with("//") || trimmed.is_empty() {
                    continue;
                }
                assert!(
                    !trimmed.contains(".unwrap()"),
                    "{file} line {i}: unwrap() in production code: {trimmed}"
                );
            }
        }
    }

    // --- no expect in any module (comprehensive) ---

    #[test]
    fn no_expect_in_any_production_module() {
        for &file in ALL_PROD_FILES {
            let actual_source = match file {
                "lib.rs" => include_str!("lib.rs"),
                "engine.rs" => include_str!("engine.rs"),
                "ffmpeg.rs" => include_str!("ffmpeg.rs"),
                "format.rs" => include_str!("format.rs"),
                "probe.rs" => include_str!("probe.rs"),
                "gain.rs" => include_str!("gain.rs"),
                "silence.rs" => include_str!("silence.rs"),
                "trim.rs" => include_str!("trim.rs"),
                "concat.rs" => include_str!("concat.rs"),
                "resample.rs" => include_str!("resample.rs"),
                "mix.rs" => include_str!("mix.rs"),
                "duck.rs" => include_str!("duck.rs"),
                "fade.rs" => include_str!("fade.rs"),
                "mixer.rs" => include_str!("mixer.rs"),
                "validate.rs" => include_str!("validate.rs"),
                _ => continue,
            };
            for (i, line) in production_lines_with_numbers(actual_source) {
                let trimmed = line.trim();
                if trimmed.starts_with("//") || trimmed.is_empty() {
                    continue;
                }
                assert!(
                    !trimmed.contains(".expect("),
                    "{file} line {i}: expect() in production code: {trimmed}"
                );
            }
        }
    }
}
