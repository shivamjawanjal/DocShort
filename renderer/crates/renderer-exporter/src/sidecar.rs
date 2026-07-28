//! Sidecar file generation.
//!
//! Writes companion files alongside the output video:
//! - AITL source copy
//! - Render log (timing and metadata)

use std::path::{Path, PathBuf};

use renderer_core::error::RenderError;

use crate::report::RenderReport;

/// Configuration for sidecar file generation.
#[derive(Debug, Clone)]
pub struct SidecarConfig {
    /// Directory where the output video is written.
    pub output_dir: PathBuf,
    /// Path to the original AITL source file (optional).
    pub aitl_path: Option<PathBuf>,
}

impl SidecarConfig {
    /// Create a new sidecar config from an output path.
    pub fn for_output(output_path: &Path) -> Self {
        Self {
            output_dir: output_path
                .parent()
                .map(Path::to_path_buf)
                .unwrap_or_else(|| PathBuf::from(".")),
            aitl_path: None,
        }
    }

    /// Set the AITL source path.
    pub fn with_aitl(mut self, aitl_path: PathBuf) -> Self {
        self.aitl_path = Some(aitl_path);
        self
    }
}

/// Copy the AITL source file alongside the output video.
///
/// The sidecar file is placed in the same directory as the output,
/// with the same base name but `.aitl.json` extension.
///
/// # Errors
///
/// Returns [`RenderError::Io`] if the source file cannot be read
/// or the copy fails.
pub fn write_aitl_sidecar(output_path: &Path, aitl_path: &Path) -> Result<PathBuf, RenderError> {
    let sidecar_path = output_path.with_extension("aitl.json");

    std::fs::copy(aitl_path, &sidecar_path).map_err(|e| RenderError::Io {
        message: format!("Failed to copy AITL sidecar: {e}"),
        stage: "export_sidecar".into(),
        path: Some(aitl_path.display().to_string()),
        source: Some(e),
    })?;

    tracing::info!("Wrote AITL sidecar: {}", sidecar_path.display());
    Ok(sidecar_path)
}

/// Write the render log as a JSON sidecar file.
///
/// The log file is placed in the same directory as the output,
/// with the same base name but `.render-log.json` extension.
///
/// # Errors
///
/// Returns [`RenderError::Io`] if the file cannot be written.
pub fn write_render_log(output_path: &Path, report: &RenderReport) -> Result<PathBuf, RenderError> {
    let sidecar_path = output_path.with_extension("render-log.json");

    let json = report.to_json()?;

    std::fs::write(&sidecar_path, json).map_err(|e| RenderError::Io {
        message: format!("Failed to write render log: {e}"),
        stage: "export_sidecar".into(),
        path: Some(sidecar_path.display().to_string()),
        source: Some(e),
    })?;

    tracing::info!("Wrote render log: {}", sidecar_path.display());
    Ok(sidecar_path)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sidecar_config_for_output() {
        let config = SidecarConfig::for_output(Path::new("/tmp/output/video.mp4"));
        assert_eq!(config.output_dir, Path::new("/tmp/output"));
        assert!(config.aitl_path.is_none());
    }

    #[test]
    fn sidecar_config_with_aitl() {
        let config = SidecarConfig::for_output(Path::new("/tmp/out.mp4"))
            .with_aitl(PathBuf::from("/data/project.aitl.json"));
        assert_eq!(
            config.aitl_path,
            Some(PathBuf::from("/data/project.aitl.json"))
        );
    }

    #[test]
    fn write_aitl_sidecar_copies_file() {
        let dir = tempfile::tempdir().unwrap();
        let output = dir.path().join("video.mp4");
        let aitl = dir.path().join("project.aitl.json");
        std::fs::write(&aitl, r#"{"aitl_schema":"1.0"}"#).unwrap();

        let sidecar = write_aitl_sidecar(&output, &aitl).unwrap();
        assert!(sidecar.exists());
        assert_eq!(sidecar, dir.path().join("video.aitl.json"));

        let content = std::fs::read_to_string(&sidecar).unwrap();
        assert!(content.contains("aitl_schema"));
    }

    #[test]
    fn write_aitl_sidecar_nonexistent_source() {
        let dir = tempfile::tempdir().unwrap();
        let output = dir.path().join("video.mp4");
        let aitl = dir.path().join("nonexistent.aitl.json");

        let result = write_aitl_sidecar(&output, &aitl);
        assert!(result.is_err());
    }

    #[test]
    fn write_render_log_creates_file() {
        let dir = tempfile::tempdir().unwrap();
        let output = dir.path().join("video.mp4");

        let mut report = RenderReport::new("video.mp4");
        report.frame_count = 100;
        report.record_stage("render", 500);

        let log_path = write_render_log(&output, &report).unwrap();
        assert!(log_path.exists());
        assert_eq!(log_path, dir.path().join("video.render-log.json"));

        let content = std::fs::read_to_string(&log_path).unwrap();
        assert!(content.contains("frame_count"));
        assert!(content.contains("render"));
    }

    // ------------------------------------------------------------------
    // Architecture compliance
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_sidecar_production() {
        let source = include_str!("sidecar.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_sidecar_production() {
        let source = include_str!("sidecar.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains(".unwrap()"),
            "no unwrap() in production code"
        );
    }

    #[test]
    fn no_println_in_sidecar_production() {
        let source = include_str!("sidecar.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
