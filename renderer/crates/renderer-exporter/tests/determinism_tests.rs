//! Determinism tests for the export pipeline.
//!
//! Verifies that the same input produces the same output every time:
//! - Same ExportReport JSON for identical inputs
//! - Same stage ordering across runs
//! - Stable report fields
//! - Stable warning ordering
//!
//! These tests do NOT require FFmpeg — they operate on the serialization
//! layer which must be deterministic by construction.

mod common;

use std::path::PathBuf;

use renderer_exporter::report::ExportReport;

// ---------------------------------------------------------------------------
// Deterministic JSON serialization
// ---------------------------------------------------------------------------

#[test]
fn identical_reports_produce_identical_json() {
    let report1 = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );

    let report2 = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );

    let json1 = report1.to_json().unwrap();
    let json2 = report2.to_json().unwrap();

    // Timestamps may differ between the two reports, so we need to mask them.
    // Replace the timestamp field before comparing.
    let masked1 = mask_timestamp(&json1);
    let masked2 = mask_timestamp(&json2);
    assert_eq!(masked1, masked2);
}

#[test]
fn repeated_calls_produce_identical_json() {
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
fn repeated_calls_with_warnings_produce_identical_json() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.add_warning("warning A".into());
    report.add_warning("warning B".into());

    let json1 = report.to_json().unwrap();
    let json2 = report.to_json().unwrap();
    assert_eq!(json1, json2);
}

#[test]
fn repeated_calls_with_stage_timings_produce_identical_json() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.record_stage("encode", 500);
    report.record_stage("mux", 100);
    report.record_stage("verify", 50);

    let json1 = report.to_json().unwrap();
    let json2 = report.to_json().unwrap();
    assert_eq!(json1, json2);
}

// ---------------------------------------------------------------------------
// Stable stage ordering
// ---------------------------------------------------------------------------

#[test]
fn stage_ordering_is_stable() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );

    report.record_stage("video_encode", 100);
    report.record_stage("audio_encode", 50);
    report.record_stage("mux", 25);
    report.record_stage("verify", 10);

    let json1 = report.to_json().unwrap();
    let json2 = report.to_json().unwrap();

    // Both serializations should have the same stage ordering
    let parsed1: serde_json::Value = serde_json::from_str(&json1).unwrap();
    let parsed2: serde_json::Value = serde_json::from_str(&json2).unwrap();

    let timings1 = &parsed1["stage_timings"];
    let timings2 = &parsed2["stage_timings"];
    assert_eq!(timings1, timings2);
}

// ---------------------------------------------------------------------------
// Stable warning ordering
// ---------------------------------------------------------------------------

#[test]
fn warning_ordering_is_stable() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.add_warning("first warning".into());
    report.add_warning("second warning".into());
    report.add_warning("third warning".into());

    let json1 = report.to_json().unwrap();
    let json2 = report.to_json().unwrap();

    let parsed1: serde_json::Value = serde_json::from_str(&json1).unwrap();
    let parsed2: serde_json::Value = serde_json::from_str(&json2).unwrap();

    let warns1 = parsed1["warnings"].as_array().unwrap();
    let warns2 = parsed2["warnings"].as_array().unwrap();
    assert_eq!(warns1, warns2);
}

// ---------------------------------------------------------------------------
// Sidecar determinism
// ---------------------------------------------------------------------------

#[test]
fn sidecar_render_log_is_deterministic() {
    use renderer_exporter::report::RenderReport;

    let mut report = RenderReport::new("output.mp4");
    report.record_stage("parse", 10);
    report.record_stage("render", 500);
    report.record_stage("encode", 200);
    report.frame_count = 240;
    report.resolution = "1920x1080".into();

    let json1 = report.to_json().unwrap();
    let json2 = report.to_json().unwrap();
    assert_eq!(json1, json2);
}

#[test]
fn sidecar_json_has_sorted_keys() {
    use renderer_exporter::report::RenderReport;

    let mut report = RenderReport::new("out.mp4");
    report.record_stage("z_stage", 99);
    report.record_stage("a_stage", 10);
    report.frame_count = 100;
    report.resolution = "1280x720".into();

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // Verify keys are sorted in stage_durations
    let stages = parsed["stage_durations"].as_object().unwrap();
    let keys: Vec<&str> = stages.keys().map(|s| s.as_str()).collect();
    assert_eq!(
        keys,
        ["a_stage", "z_stage"],
        "stage_durations keys should be sorted"
    );
}

// ---------------------------------------------------------------------------
// Stable report fields (non-regression)
// ---------------------------------------------------------------------------

#[test]
fn report_field_values_are_stable() {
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
    report.set_duration(10.0);
    report.set_bitrates(4_000_000.0, 192_000.0);

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    assert_eq!(parsed["total_frames"], 240);
    assert_eq!(parsed["file_size_bytes"], 5_000_000);
    assert_eq!(parsed["duration_seconds"], 10.0);
    assert_eq!(parsed["video_bitrate"], 4_000_000.0);
    assert_eq!(parsed["audio_bitrate"], 192_000.0);
    assert_eq!(parsed["width"], 1920);
    assert_eq!(parsed["height"], 1080);
    assert_eq!(parsed["video_codec"], "h264");
    assert_eq!(parsed["audio_codec"], "aac");
    assert_eq!(parsed["container"], "mp4");
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/// Replace the `timestamp` field in a JSON string with a fixed placeholder
/// for comparison purposes, so dynamic timestamps don't break determinism assertions.
fn mask_timestamp(json_str: &str) -> serde_json::Value {
    let mut value: serde_json::Value = serde_json::from_str(json_str).unwrap();
    if let Some(obj) = value.as_object_mut() {
        obj.insert(
            "timestamp".into(),
            serde_json::Value::String("MASKED".into()),
        );
    }
    value
}
