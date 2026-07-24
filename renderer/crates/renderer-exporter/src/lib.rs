//! Output verification, sidecar files, and render reports.
//!
//! The exporter crate is responsible for the final stage of the
//! rendering pipeline: verifying the output file, writing companion
//! sidecar files (AITL copy, render log), and generating structured
//! render reports.
//!
//! # Modules
//!
//! - [`verify`] — output file verification (existence, size, FFmpeg probe)
//! - [`report`] — [`RenderReport`](report::RenderReport) with timing and metadata
//! - [`sidecar`] — AITL copy and render log sidecar generation
//!
//! # Architecture Compliance
//!
//! - No `unsafe` code
//! - No panicking calls in production paths
//! - No print macros (only `tracing`)
//! - No mutable global state
//! - All errors use `RenderError` variants

pub mod report;
pub mod sidecar;
pub mod verify;

/// Re-export of the core error type for convenience.
pub use renderer_core;

#[cfg(test)]
mod tests {
    use super::*;

    /// Extract only the production (non-test) portion of a source file.
    fn production_code(source: &str) -> &str {
        match source.find("#[cfg(test)]") {
            Some(idx) => &source[..idx],
            None => source,
        }
    }

    #[test]
    fn no_unsafe_in_lib_production() {
        let source = include_str!("lib.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("unsafe "),
            "lib.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_lib_production() {
        let source = include_str!("lib.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains(".unwrap()"),
            "lib.rs must not contain unwrap() in production code"
        );
    }

    #[test]
    fn no_println_in_lib_production() {
        let source = include_str!("lib.rs");
        let prod = production_code(source);
        assert!(
            !prod.contains("println!"),
            "lib.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_todo_or_fixme_in_lib_production() {
        let source = include_str!("lib.rs");
        let prod = production_code(source);
        let upper = prod.to_uppercase();
        assert!(
            !upper.contains("TODO"),
            "TODO found in lib.rs production code"
        );
        assert!(
            !upper.contains("FIXME"),
            "FIXME found in lib.rs production code"
        );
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
    }

    #[test]
    fn sidecar_module_exists() {
        let _ = std::any::TypeId::of::<sidecar::SidecarConfig>();
    }
}
