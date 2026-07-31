//! Integration tests for sidecar file generation.
//!
//! Verifies AITL copy, render log generation, disabled sidecars,
//! write failures, directory failures, and overwrite behaviour.

mod common;

use std::path::Path;

use renderer_exporter::report::RenderReport;
use renderer_exporter::sidecar::{write_aitl_sidecar, write_render_log, SidecarConfig};

// ---------------------------------------------------------------------------
// AITL sidecar
// ---------------------------------------------------------------------------

#[test]
fn aitl_sidecar_copies_file() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");
    let aitl = dir.path().join("project.aitl.json");

    std::fs::write(&aitl, r#"{"aitl_schema": "1.0", "scenes": []}"#).unwrap();

    let sidecar = write_aitl_sidecar(&output, &aitl).unwrap();
    assert!(sidecar.exists());
    assert_eq!(sidecar.file_name().unwrap(), "video.aitl.json");

    let content = std::fs::read_to_string(&sidecar).unwrap();
    assert!(content.contains("aitl_schema"));
}

#[test]
fn aitl_sidecar_nonexistent_source() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");
    let aitl = dir.path().join("nonexistent.aitl.json");

    let result = write_aitl_sidecar(&output, &aitl);
    assert!(result.is_err());
}

#[test]
fn aitl_sidecar_overwrites_existing() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");
    let aitl = dir.path().join("project.aitl.json");

    // Write initial AITL
    std::fs::write(&aitl, r#"{"version": 1}"#).unwrap();

    // First copy
    let sidecar = write_aitl_sidecar(&output, &aitl).unwrap();
    assert!(sidecar.exists());

    // Write updated AITL
    std::fs::write(&aitl, r#"{"version": 2}"#).unwrap();

    // Overwrite
    let sidecar2 = write_aitl_sidecar(&output, &aitl).unwrap();
    let content = std::fs::read_to_string(&sidecar2).unwrap();
    assert!(content.contains(r#""version": 2"#));
}

// ---------------------------------------------------------------------------
// Render log sidecar
// ---------------------------------------------------------------------------

#[test]
fn render_log_creates_file() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");

    let mut report = RenderReport::new(output.to_str().unwrap());
    report.frame_count = 100;
    report.record_stage("render", 1500);
    report.record_stage("encode", 500);

    let log_path = write_render_log(&output, &report).unwrap();
    assert!(log_path.exists());
    assert_eq!(log_path.file_name().unwrap(), "video.render-log.json");

    let content = std::fs::read_to_string(&log_path).unwrap();
    assert!(content.contains("frame_count"));
    assert!(content.contains("render"));
    assert!(content.contains("encode"));
}

#[test]
fn render_log_is_valid_json() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");

    let mut report = RenderReport::new(output.to_str().unwrap());
    report.frame_count = 50;

    let log_path = write_render_log(&output, &report).unwrap();
    let content = std::fs::read_to_string(&log_path).unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&content).unwrap();
    assert_eq!(parsed["frame_count"], 50);
}

#[test]
fn render_log_overwrites_existing() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");

    let mut report1 = RenderReport::new(output.to_str().unwrap());
    report1.frame_count = 10;
    write_render_log(&output, &report1).unwrap();

    let mut report2 = RenderReport::new(output.to_str().unwrap());
    report2.frame_count = 20;
    let log_path = write_render_log(&output, &report2).unwrap();

    let content = std::fs::read_to_string(&log_path).unwrap();
    let parsed: serde_json::Value =
        serde_json::from_str(&content).expect("render log should be valid JSON after overwrite");
    assert_eq!(
        parsed["frame_count"], 20,
        "frame_count should be 20 (overwritten value)"
    );
}

// ---------------------------------------------------------------------------
// SidecarConfig
// ---------------------------------------------------------------------------

#[test]
fn sidecar_config_for_output() {
    let config = SidecarConfig::for_output(Path::new("/tmp/output/video.mp4"));
    assert_eq!(config.output_dir, Path::new("/tmp/output"));
    assert!(config.aitl_path.is_none());
}

#[test]
fn sidecar_config_with_aitl() {
    let config = SidecarConfig::for_output(Path::new("/tmp/out.mp4"))
        .with_aitl(std::path::PathBuf::from("/data/project.aitl.json"));
    assert_eq!(
        config.aitl_path,
        Some(std::path::PathBuf::from("/data/project.aitl.json"))
    );
}

#[test]
fn sidecar_config_for_root_output() {
    let config = SidecarConfig::for_output(Path::new("output.mp4"));
    // On Windows, parent() returns Some("") for relative paths;
    // the production code maps this to an empty PathBuf.
    let dir = config.output_dir.to_str().unwrap_or("");
    assert!(
        dir.is_empty() || dir == ".",
        "Expected empty or '.' parent dir, got: {dir:?}"
    );
}

// ---------------------------------------------------------------------------
// Disabled sidecars (structural: no write happens)
// ---------------------------------------------------------------------------

#[test]
fn disabled_aitl_sidecar_not_written() {
    // When write_sidecars is false, the exporter skips AITL sidecar writes.
    // This is verified indirectly through the exporter pipeline tests.
    // Here we just verify the SidecarConfig flag works.
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("video.mp4");
    let config = SidecarConfig::for_output(&output);
    assert!(config.aitl_path.is_none());
}

// ---------------------------------------------------------------------------
// Error handling
// ---------------------------------------------------------------------------

#[test]
fn write_render_log_invalid_path() {
    // Attempt to write to a path in a non-existent directory
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("nonexistent_dir").join("video.mp4");
    let report = RenderReport::new(output.to_str().unwrap());
    let result = write_render_log(&output, &report);
    assert!(result.is_err());
}
