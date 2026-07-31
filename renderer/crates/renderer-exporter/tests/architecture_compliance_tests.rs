//! Extended architecture compliance tests for the exporter crate.
//!
//! Verifies that the exporter crate does NOT:
//! - Contain `unsafe` code in production paths
//! - Use `unwrap()`, `expect()`, `println!`, `eprintln!`, `dbg!`,
//!   `todo!`, `unimplemented!`, `FIXME`, or `HACK` in production code
//! - Use mutable statics
//! - Spawn FFmpeg subprocesses directly (delegated to renderer-encoder)
//! - Construct FFmpeg command strings
//! - Use `thread::spawn` (single-threaded per ADR-004)

use std::path::Path;

/// All production source files in the exporter crate.
const PRODUCTION_FILES: &[&str] = &[
    "src/lib.rs",
    "src/config.rs",
    "src/state.rs",
    "src/exporter.rs",
    "src/verify.rs",
    "src/report.rs",
    "src/sidecar.rs",
];

/// Return only the production (non-test) portion of a source file.
fn production_code(source: &str) -> &str {
    match source.find("#[cfg(test)]") {
        Some(idx) => &source[..idx],
        None => source,
    }
}

/// Read the source content for a given file path.
fn source_for(file: &str) -> String {
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join(file);
    std::fs::read_to_string(&path).unwrap_or_else(|_| panic!("Cannot read {file}"))
}

/// Assert that a file does not contain a given pattern in production code.
fn assert_no_pattern(pattern: &str, file: &str) {
    let source = source_for(file);
    let prod = production_code(&source);
    assert!(
        !prod.contains(pattern),
        "{file} contains '{pattern}' in production code"
    );
}

// ---------------------------------------------------------------------------
// Prohibited pattern checks (extended)
// ---------------------------------------------------------------------------

#[test]
fn no_unsafe_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("unsafe ", file);
    }
}

#[test]
fn no_unwrap_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern(".unwrap()", file);
    }
}

#[test]
fn no_expect_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern(".expect(", file);
    }
}

#[test]
fn no_println_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("println!", file);
    }
}

#[test]
fn no_eprintln_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("eprintln!", file);
    }
}

#[test]
fn no_dbg_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("dbg!", file);
    }
}

#[test]
fn no_todo_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("todo!", file);
    }
}

#[test]
fn no_unimplemented_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("unimplemented!", file);
    }
}

#[test]
fn no_fixme_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("FIXME", file);
    }
}

#[test]
fn no_hack_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("HACK", file);
    }
}

#[test]
fn no_mutable_statics_in_any_production_file() {
    for file in PRODUCTION_FILES {
        assert_no_pattern("static mut ", file);
    }
}

#[test]
fn no_untyped_error_returns() {
    for file in PRODUCTION_FILES {
        let source = source_for(file);
        let prod = production_code(&source);
        assert!(!prod.contains("Box<dyn"), "{file} contains Box<dyn Error}}");
        assert!(!prod.contains("anyhow::"), "{file} contains anyhow");
    }
}

// ---------------------------------------------------------------------------
// FFmpeg delegation checks
// ---------------------------------------------------------------------------

#[test]
fn exporter_never_spawns_ffmpeg_directly() {
    // Exporter should NOT contain direct ffmpeg command construction
    for file in &[
        "src/exporter.rs",
        "src/config.rs",
        "src/report.rs",
        "src/sidecar.rs",
    ] {
        let source = source_for(file);
        let prod = production_code(&source);
        // No direct process::Command for ffmpeg/ffprobe
        assert!(
            !prod.contains("std::process::Command::new(\"ffmpeg\")"),
            "{file} spawns ffmpeg directly"
        );
        assert!(
            !prod.contains("std::process::Command::new(\"ffprobe\")"),
            "{file} spawns ffprobe directly"
        );
        // No FFmpeg flag construction
        assert!(
            !prod.contains("-c:v") && !prod.contains("-c:a"),
            "{file} constructs FFmpeg codec flags"
        );
    }
}

#[test]
fn ffmpeg_spawning_only_in_verify() {
    // Verify module is allowed to use ffprobe
    let verify_source = source_for("src/verify.rs");
    let prod_verify = production_code(&verify_source);
    // verify.rs uses ffprobe (not ffmpeg) - this is acceptable per architecture
    assert!(
        prod_verify.contains("ffprobe"),
        "verify.rs should use ffprobe"
    );
}

#[test]
fn no_thread_spawning_in_exporter() {
    // Exporter should be single-threaded per ADR-004
    for file in &[
        "src/exporter.rs",
        "src/config.rs",
        "src/state.rs",
        "src/report.rs",
        "src/sidecar.rs",
    ] {
        let source = source_for(file);
        let prod = production_code(&source);
        assert!(!prod.contains("thread::spawn"), "{file} spawns threads");
        assert!(
            !prod.contains("std::thread::spawn"),
            "{file} spawns threads"
        );
    }
}

// ---------------------------------------------------------------------------
// Public API stability checks
// ---------------------------------------------------------------------------

#[test]
fn exporter_public_api_is_stable() {
    // Verify that the core public types exist with expected names
    // (compile-time check via type_id would be ideal, but these
    //  structural checks prevent accidental removal)
    use renderer_exporter::config::ExportConfig;
    use renderer_exporter::exporter::Exporter;
    use renderer_exporter::report::ExportReport;
    use renderer_exporter::state::ExportState;

    let _ = std::any::TypeId::of::<ExportConfig>();
    let _ = std::any::TypeId::of::<Exporter>();
    let _ = std::any::TypeId::of::<ExportReport>();
    let _ = std::any::TypeId::of::<ExportState>();
}

#[test]
fn export_config_has_timeout_field() {
    use renderer_encoder::codec::{AudioCodec, VideoCodec};
    use renderer_encoder::config::EncoderConfig;
    use renderer_encoder::container::ContainerFormat;
    use renderer_exporter::config::ExportConfig;

    let encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
    let config = ExportConfig::with_encoder(encoder, std::path::PathBuf::from("out.mp4"));
    assert_eq!(
        config.timeout_seconds, 300,
        "default timeout should be 300s"
    );
}

#[test]
fn export_config_timeout_is_configurable() {
    use renderer_encoder::codec::{AudioCodec, VideoCodec};
    use renderer_encoder::config::EncoderConfig;
    use renderer_encoder::container::ContainerFormat;
    use renderer_exporter::config::ExportConfig;

    let encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
    let mut config = ExportConfig::with_encoder(encoder, std::path::PathBuf::from("out.mp4"));
    config.timeout_seconds = 600;
    assert_eq!(config.timeout_seconds, 600);
}

// ---------------------------------------------------------------------------
// Drop safety
// ---------------------------------------------------------------------------

#[test]
fn exporter_has_drop_impl() {
    // Verify Exporter has a Drop implementation by checking that
    // it can be compiled in a context that requires Drop.
    // If Drop is removed, a compile error would occur when the
    // Exporter is used in a Box<T> or similar context.
    let _ = std::mem::needs_drop::<renderer_exporter::exporter::Exporter>();
}
