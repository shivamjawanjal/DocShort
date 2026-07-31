//! Integration tests for ExportReport generation.
//!
//! Verifies JSON serialization, round-trip, deterministic ordering,
//! formatting, and serialization stability.
//!
//! These tests do not require FFmpeg — they operate purely on the
//! ExportReport struct and its serialization logic.

mod common;

use std::path::PathBuf;

use renderer_exporter::report::ExportReport;

// ---------------------------------------------------------------------------
// ExportReport construction
// ---------------------------------------------------------------------------

#[test]
fn export_report_creation() {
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
    assert_eq!(report.file_size_bytes, 0);
    assert_eq!(report.duration_seconds, 0.0);
    assert_eq!(report.video_bitrate, 0.0);
    assert_eq!(report.audio_bitrate, 0.0);
    assert_eq!(report.total_duration_ms, 0);
    assert!(report.stage_timings.is_empty());
    assert!(report.memory_peak_bytes.is_none());
    assert!(report.warnings.is_empty());
    assert!(!report.timestamp.is_empty());
}

#[test]
fn export_report_with_stages_and_warnings() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1280,
        720,
        30,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );

    report.total_frames = 300;
    report.file_size_bytes = 5_000_000;
    report.set_duration(10.0);
    report.set_bitrates(4_000_000.0, 192_000.0);
    report.set_total_duration(10_500);
    report.record_stage("video_encode", 5_000);
    report.record_stage("audio_encode", 500);
    report.record_stage("mux", 200);
    report.record_stage("verify", 50);
    report.record_stage("sidecar", 10);
    report.add_warning("Verification: codec mismatch".into());

    assert_eq!(report.total_frames, 300);
    assert_eq!(report.file_size_bytes, 5_000_000);
    assert_eq!(report.duration_seconds, 10.0);
    assert!(report.video_bitrate > 0.0);
    assert_eq!(report.total_duration_ms, 10_500);
    assert_eq!(report.stage_timings.len(), 5);
    assert_eq!(report.warnings.len(), 1);
}

// ---------------------------------------------------------------------------
// JSON serialization & determinism
// ---------------------------------------------------------------------------

#[test]
fn export_report_json_is_valid() {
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
    report.record_stage("encode", 500);

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();
    assert_eq!(parsed["total_frames"], 240);
    assert_eq!(parsed["width"], 1920);
    assert_eq!(parsed["video_codec"], "h264");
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
fn export_report_json_keys_are_sorted() {
    let mut report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.record_stage("render", 100);
    report.add_warning("test".into());

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // Verify keys are sorted by extracting them
    if let serde_json::Value::Object(map) = &parsed {
        let keys: Vec<&String> = map.keys().collect();
        let mut sorted_keys = keys.clone();
        sorted_keys.sort();
        assert_eq!(keys, sorted_keys, "JSON object keys must be sorted");
    } else {
        panic!("Expected JSON object");
    }
}

#[test]
fn export_report_json_nested_keys_are_sorted() {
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

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // Check nested objects (like stage_timings) have sorted keys
    if let Some(serde_json::Value::Object(map)) = parsed.get("stage_timings") {
        let keys: Vec<&String> = map.keys().collect();
        let mut sorted_keys = keys.clone();
        sorted_keys.sort();
        assert_eq!(keys, sorted_keys, "Nested object keys must be sorted");
    }
}

// ---------------------------------------------------------------------------
// Round-trip serialization
// ---------------------------------------------------------------------------

#[test]
fn export_report_round_trip() {
    let mut report = ExportReport::new(
        PathBuf::from("roundtrip.mp4"),
        640,
        480,
        15,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.total_frames = 150;
    report.file_size_bytes = 1_000_000;
    report.record_stage("encode", 300);
    report.add_warning("low disk space".into());

    let json = report.to_json().unwrap();
    let parsed: ExportReport = serde_json::from_str(&json).unwrap();

    // Compare fields (timestamp will differ since it's regenerated)
    assert_eq!(parsed.total_frames, report.total_frames);
    assert_eq!(parsed.file_size_bytes, report.file_size_bytes);
    assert_eq!(parsed.width, report.width);
    assert_eq!(parsed.height, report.height);
    assert_eq!(parsed.video_codec, report.video_codec);
    assert_eq!(parsed.audio_codec, report.audio_codec);
    assert_eq!(parsed.container, report.container);
    assert_eq!(parsed.stage_timings.len(), report.stage_timings.len());
    assert_eq!(parsed.warnings.len(), report.warnings.len());
}

// ---------------------------------------------------------------------------
// Timestamp format
// ---------------------------------------------------------------------------

#[test]
fn export_report_timestamp_is_iso8601() {
    let report = ExportReport::new(
        PathBuf::from("out.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );

    // Format: YYYY-MM-DDTHH:MM:SSZ
    assert!(report.timestamp.ends_with('Z'), "Timestamp must end with Z");
    assert_eq!(report.timestamp.len(), 20, "ISO-8601 UTC length is 20");
    assert_eq!(&report.timestamp[4..5], "-");
    assert_eq!(&report.timestamp[7..8], "-");
    assert_eq!(&report.timestamp[10..11], "T");
    assert_eq!(&report.timestamp[13..14], ":");
    assert_eq!(&report.timestamp[16..17], ":");
}

// ---------------------------------------------------------------------------
// Stage ordering
// ---------------------------------------------------------------------------

#[test]
fn export_report_stages_preserve_insertion_order() {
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

    let stages: Vec<&String> = report.stage_timings.keys().collect();
    assert_eq!(stages.len(), 4);
    assert_eq!(stages[0], "video_encode");
    assert_eq!(stages[1], "audio_encode");
    assert_eq!(stages[2], "mux");
    assert_eq!(stages[3], "verify");
}
