//! Export pipeline orchestration for the DocShort rendering system.
//!
//! The exporter crate coordinates the final stage of the rendering
//! pipeline: video/audio encoding, muxing, output verification,
//! sidecar file generation, and structured export reporting.
//!
//! # Modules
//!
//! - [`config`] — [`ExportConfig`](config::ExportConfig) and configuration bridge functions
//! - [`state`] — [`ExportState`](state::ExportState) pipeline state machine
//! - [`exporter`] — [`Exporter`](exporter::Exporter) pipeline orchestrator
//! - [`verify`] — output file verification (ffprobe-based)
//! - [`report`] — [`ExportReport`](report::ExportReport) and [`RenderReport`](report::RenderReport)
//! - [`sidecar`] — AITL copy and render log sidecar generation
//!
//! # Architecture Compliance
//!
//! - No `unsafe` code
//! - No panicking calls in production paths
//! - No print macros (only `tracing`)
//! - No mutable global state
//! - All errors use `RenderError` variants

pub mod config;
pub mod exporter;
pub mod report;
pub mod sidecar;
pub mod state;
pub mod verify;

/// Re-export of the core error type for convenience.
pub use renderer_core;

#[cfg(test)]
mod arch_tests {
    use super::*;
    /// All production source files in this crate.
    ///
    /// Every file listed here is scanned for prohibited patterns
    /// (unsafe, unwrap, expect, println, dbg, etc.). Add new
    /// production source files to this list when creating modules.
    const PRODUCTION_FILES: &[&str] = &[
        "src/lib.rs",
        "src/config.rs",
        "src/state.rs",
        "src/exporter.rs",
        "src/verify.rs",
        "src/report.rs",
        "src/sidecar.rs",
    ];

    /// Extract only the production (non-test) portion of a source file.
    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }

    /// Return the source content for a given file path.
    fn source_for(file: &str) -> &'static str {
        match file {
            "src/lib.rs" => include_str!("lib.rs"),
            "src/config.rs" => include_str!("config.rs"),
            "src/state.rs" => include_str!("state.rs"),
            "src/exporter.rs" => include_str!("exporter.rs"),
            "src/verify.rs" => include_str!("verify.rs"),
            "src/report.rs" => include_str!("report.rs"),
            "src/sidecar.rs" => include_str!("sidecar.rs"),
            _ => panic!("Unknown source file in PRODUCTION_FILES: {file}"),
        }
    }

    /// Assert that a file does not contain a given pattern in production code.
    fn assert_no_pattern(pattern: &str, file: &str) {
        let source = source_for(file);
        let prod = production_code(source);
        assert!(
            !prod.contains(pattern),
            "{file} contains '{pattern}' in production code"
        );
    }

    // ------------------------------------------------------------------
    // Prohibited pattern checks
    // ------------------------------------------------------------------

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
    fn no_dbg_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("dbg!", file);
        }
    }

    #[test]
    fn no_eprintln_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("eprintln!", file);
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
    fn no_mutable_statics_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("static mut ", file);
        }
    }

    #[test]
    fn no_untyped_error_returns() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("Box<dyn", file);
            assert_no_pattern("anyhow::", file);
        }
    }

    #[test]
    fn no_hack_in_any_production_file() {
        for file in PRODUCTION_FILES {
            assert_no_pattern("HACK", file);
        }
    }

    // ------------------------------------------------------------------
    // Module availability tests
    // ------------------------------------------------------------------

    #[test]
    fn verify_module_exists() {
        let _ = std::any::TypeId::of::<verify::OutputInfo>();
    }

    #[test]
    fn report_module_exists() {
        let _ = std::any::TypeId::of::<report::RenderReport>();
        let _ = std::any::TypeId::of::<report::ExportReport>();
    }

    #[test]
    fn sidecar_module_exists() {
        let _ = std::any::TypeId::of::<sidecar::SidecarConfig>();
    }

    #[test]
    fn config_module_exists() {
        let _ = std::any::TypeId::of::<config::ExportConfig>();
    }

    #[test]
    fn state_module_exists() {
        let _ = std::any::TypeId::of::<state::ExportState>();
    }

    #[test]
    fn exporter_module_exists() {
        let _ = std::any::TypeId::of::<exporter::Exporter>();
    }
}
