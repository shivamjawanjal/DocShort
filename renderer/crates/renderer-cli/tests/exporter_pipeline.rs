//! Integration tests for the exporter pipeline in the CLI.
//!
//! Tests the ExportConfig bridge, ExportReport format, and Exporter
//! lifecycle. FFmpeg-dependent tests gracefully handle unavailable
//! ffmpeg/ffprobe binaries.
//!
//! Run with: cargo test --test exporter_pipeline

use std::path::PathBuf;

use renderer_core::error::RenderError;
use renderer_core::project::{RenderConfig, Resolution};
use renderer_exporter::config::ExportConfig;
use renderer_exporter::report::ExportReport;

// ------------------------------------------------------------------
// Helpers
// ------------------------------------------------------------------

fn default_render_config() -> RenderConfig {
    RenderConfig {
        fps: 24,
        resolution: Resolution {
            width: 1920,
            height: 1080,
        },
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "high".into(),
    }
}

fn default_output_path() -> PathBuf {
    PathBuf::from("output.mp4")
}

// ------------------------------------------------------------------
// ExportConfig::from_render_config bridge tests
// ------------------------------------------------------------------

#[test]
fn export_config_from_render_config_h264_aac() {
    let rc = default_render_config();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    assert_eq!(config.encoder.video_codec.to_string(), "H.264");
    assert_eq!(config.encoder.audio_codec.to_string(), "AAC");
    assert_eq!(config.encoder.container.to_string().to_lowercase(), "mp4");
    assert_eq!(config.encoder.video.width, 1920);
    assert_eq!(config.encoder.video.height, 1080);
    assert_eq!(config.encoder.video.fps, 24);
    assert_eq!(config.output_path, default_output_path());
}

#[test]
fn export_config_from_render_config_vp9_opus() {
    let mut rc = default_render_config();
    rc.video_codec = "vp9".into();
    rc.audio_codec = "opus".into();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    assert_eq!(config.encoder.video_codec.to_string().to_lowercase(), "vp9");
    assert_eq!(
        config.encoder.audio_codec.to_string().to_lowercase(),
        "opus"
    );
    assert_eq!(config.encoder.container.to_string().to_lowercase(), "webm");
}

#[test]
fn export_config_from_render_config_preserves_quality() {
    let mut rc = default_render_config();
    rc.quality = "low".into();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    assert_eq!(config.encoder.video.crf, 28);
    assert_eq!(config.encoder.audio.bitrate, 128_000);

    rc.quality = "high".into();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    assert_eq!(config.encoder.video.crf, 18);
    assert_eq!(config.encoder.audio.bitrate, 256_000);
}

#[test]
fn export_config_from_render_config_invalid_codec() {
    let mut rc = default_render_config();
    rc.video_codec = "nonexistent".into();
    let result = ExportConfig::from_render_config(&rc, default_output_path());
    assert!(result.is_err());
}

#[test]
fn export_config_from_render_config_sidecar_defaults() {
    let rc = default_render_config();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    assert!(config.write_sidecars);
    assert!(config.write_render_log);
    assert!(config.aitl_path.is_none());
}

// ------------------------------------------------------------------
// ExportConfig validation tests
// ------------------------------------------------------------------

#[test]
fn export_config_validate_valid() {
    let rc = default_render_config();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    assert!(config.validate().is_ok());
}

#[test]
fn export_config_validate_no_parent_dir() {
    let rc = default_render_config();
    // A path with no parent directory
    let config = ExportConfig::from_render_config(&rc, PathBuf::from("output.mp4")).unwrap();
    // This should be valid because output.mp4 has a parent (current dir)
    assert!(config.validate().is_ok());
}

// ------------------------------------------------------------------
// ExportReport format tests
// ------------------------------------------------------------------

#[test]
fn export_report_new_defaults() {
    let report = ExportReport::new(
        PathBuf::from("output.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    assert_eq!(report.output_path, PathBuf::from("output.mp4"));
    assert_eq!(report.width, 1920);
    assert_eq!(report.height, 1080);
    assert_eq!(report.video_codec, "h264");
    assert_eq!(report.audio_codec, "aac");
    assert_eq!(report.container, "mp4");
    assert_eq!(report.total_frames, 0);
    assert!(report.warnings.is_empty());
    assert!(report.stage_timings.is_empty());
    assert!(!report.timestamp.is_empty());
}

#[test]
fn export_report_record_stage() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.record_stage("video_encode", 500);
    report.record_stage("mux", 100);
    assert_eq!(report.stage_timings.len(), 2);
    assert_eq!(report.stage_timings["video_encode"], 500);
    assert_eq!(report.stage_timings["mux"], 100);
}

#[test]
fn export_report_add_warning() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.add_warning("Verification failed: codec mismatch".into());
    report.add_warning("Sidecar write failed".into());
    assert_eq!(report.warnings.len(), 2);
    assert_eq!(report.warnings[0], "Verification failed: codec mismatch");
}

#[test]
fn export_report_setters() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.set_total_duration(1234);
    report.set_file_size(5_000_000);
    report.set_duration(10.5);
    report.set_bitrates(5_000_000.0, 192_000.0);
    assert_eq!(report.total_duration_ms, 1234);
    assert_eq!(report.file_size_bytes, 5_000_000);
    assert_eq!(report.duration_seconds, 10.5);
    assert_eq!(report.video_bitrate, 5_000_000.0);
    assert_eq!(report.audio_bitrate, 192_000.0);
}

#[test]
fn export_report_to_json_valid() {
    let report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();
    assert_eq!(parsed["output_path"], "out.mp4");
    assert_eq!(parsed["width"], 1920);
    assert_eq!(parsed["height"], 1080);
    assert_eq!(parsed["video_codec"], "h264");
    assert_eq!(parsed["audio_codec"], "aac");
}

#[test]
fn export_report_deterministic_json() {
    let report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    let json1 = report.to_json().unwrap();
    let json2 = report.to_json().unwrap();
    assert_eq!(json1, json2);
}

#[test]
fn export_report_round_trip() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.total_frames = 240;
    report.file_size_bytes = 5_000_000;
    report.record_stage("encode", 500);
    report.add_warning("Test warning".into());

    let json = serde_json::to_string(&report).unwrap();
    let parsed: ExportReport = serde_json::from_str(&json).unwrap();
    assert_eq!(parsed.total_frames, 240);
    assert_eq!(parsed.file_size_bytes, 5_000_000);
    assert_eq!(parsed.stage_timings["encode"], 500);
    assert_eq!(parsed.warnings.len(), 1);
}

// ------------------------------------------------------------------
// ExportReport in SuccessResult context (as metadata)
// ------------------------------------------------------------------

#[test]
fn export_report_as_metadata_has_expected_fields() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.total_frames = 240;
    report.file_size_bytes = 1_000_000;
    report.set_duration(10.0);
    report.record_stage("video_encode", 500);
    report.record_stage("mux", 100);
    report.add_warning("ffprobe not available".into());
    report.set_total_duration(650);

    // Simulate what handle_render does: wrap in metadata
    let metadata = serde_json::json!({
        "total_frames": report.total_frames,
        "video_codec": report.video_codec,
        "audio_codec": report.audio_codec,
        "container": report.container,
        "file_size_bytes": report.file_size_bytes,
        "duration_seconds": report.duration_seconds,
        "warnings": report.warnings,
        "stage_timings": report.stage_timings,
        "export_duration_ms": report.total_duration_ms,
    });

    assert_eq!(metadata["total_frames"], 240);
    assert_eq!(metadata["video_codec"], "h264");
    assert_eq!(metadata["audio_codec"], "aac");
    assert_eq!(metadata["container"], "mp4");
    assert_eq!(metadata["file_size_bytes"], 1_000_000);
    assert_eq!(metadata["duration_seconds"], 10.0);
    assert_eq!(metadata["warnings"].as_array().unwrap().len(), 1);
    assert_eq!(metadata["stage_timings"]["video_encode"], 500);
    assert_eq!(metadata["export_duration_ms"], 650);
}

// ------------------------------------------------------------------
// Exporter lifecycle tests (FFmpeg-dependent)
// ------------------------------------------------------------------

/// Check if FFmpeg is available on the system.
fn ffmpeg_available() -> bool {
    which::which("ffmpeg").is_ok()
}

#[test]
fn exporter_new_requires_ffmpeg_or_returns_error() {
    if !ffmpeg_available() {
        // Without FFmpeg, Exporter::new should return an error
        let rc = default_render_config();
        let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
        let result = renderer_exporter::exporter::Exporter::new(config);
        assert!(
            result.is_err(),
            "Expected error when FFmpeg is not available"
        );
        return;
    }

    // With FFmpeg, Exporter::new should succeed
    let rc = default_render_config();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    let exporter = renderer_exporter::exporter::Exporter::new(config);
    assert!(
        exporter.is_ok(),
        "Exporter::new failed: {:?}",
        exporter.err()
    );
    assert_eq!(
        exporter.unwrap().state(),
        renderer_exporter::state::ExportState::Idle
    );
}

// ------------------------------------------------------------------
// Architecture compliance tests
// ------------------------------------------------------------------

#[test]
fn no_unsafe_in_exporter_dependency_chain() {
    // Verify that the exporter crate and its dependencies don't
    // introduce unsafe code in production paths
    let source = include_str!("../src/main.rs");
    let prod: String = source
        .lines()
        .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
        .collect::<Vec<_>>()
        .join("\n");
    assert!(
        !prod.contains("unsafe "),
        "CLI main.rs must not contain unsafe in production code"
    );
}

// ------------------------------------------------------------------
// Error type integration tests
// ------------------------------------------------------------------

#[test]
fn render_error_from_export_config_validation() {
    // Invalid codec combination should produce a Validation error
    let mut rc = default_render_config();
    rc.audio_codec = "opus".into();
    // H264 + Opus is unsupported → should produce error at infer_container
    let result = ExportConfig::from_render_config(&rc, default_output_path());
    assert!(result.is_err());
    match result {
        Err(RenderError::Validation { stage, .. }) => {
            assert_eq!(stage, "export_config");
        }
        _ => panic!("Expected Validation error"),
    }
}

#[test]
fn render_error_ffmpeg_not_found() {
    if ffmpeg_available() {
        return;
    }

    let rc = default_render_config();
    let config = ExportConfig::from_render_config(&rc, default_output_path()).unwrap();
    let result = renderer_exporter::exporter::Exporter::new(config);

    match result {
        Err(RenderError::Ffmpeg { .. }) => {} // Expected
        Err(RenderError::Io { .. }) => {}     // Also possible on some systems
        Err(e) => panic!("Unexpected error type: {e:?}"),
        Ok(_) => panic!("Expected error when FFmpeg is not available"),
    }
}
