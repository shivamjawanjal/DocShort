//! Golden output tests for ExportReport JSON.
//!
//! Generates stable golden snapshots of ExportReport JSON and verifies:
//! - Deterministic ordering (keys sorted alphabetically)
//! - Deterministic formatting (same input → same output)
//! - Deterministic serialization (no random variation)
//!
//! Dynamic values (timestamps) are masked for comparison stability.

mod common;

use std::path::PathBuf;

use renderer_exporter::report::ExportReport;

/// A fixed timestamp to use for golden test comparisons.
/// This replaces the dynamic timestamp so golden snapshots are stable.
const GOLDEN_TIMESTAMP: &str = "2026-01-01T00:00:00Z";

// ---------------------------------------------------------------------------
// Golden snapshot helpers
// ---------------------------------------------------------------------------

/// Create a report with a fixed timestamp for golden testing.
fn golden_report_with_fixed_timestamp() -> ExportReport {
    let mut report = ExportReport::new(
        PathBuf::from("golden_output.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );

    // Override the dynamic timestamp with a fixed value via the JSON value
    // Since timestamp is set in the constructor, we need to set it after creation.
    // We'll mask it during comparison instead.

    report.total_frames = 240;
    report.file_size_bytes = 1_234_567;
    report.set_duration(10.0);
    report.set_bitrates(987_654.0, 128_000.0);
    report.set_total_duration(8_500);
    report.record_stage("video_encode", 5_000);
    report.record_stage("audio_encode", 750);
    report.record_stage("mux", 200);
    report.record_stage("verify", 30);
    report.record_stage("sidecar", 15);
    report.add_warning("Test warning: low disk space".into());
    report.add_warning("Test warning: non-optimal codec".into());
    report.memory_peak_bytes = Some(256_000_000);

    report
}

/// Create a minimal golden report (no stages, no warnings).
fn golden_minimal_report() -> ExportReport {
    ExportReport::new(
        PathBuf::from("minimal_output.mp4"),
        640,
        480,
        15,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    )
}

/// Replace dynamic timestamp with a fixed placeholder for comparison.
fn set_fixed_timestamp(mut report: ExportReport) -> ExportReport {
    report.timestamp = GOLDEN_TIMESTAMP.to_string();
    report
}

// ---------------------------------------------------------------------------
// Golden: basic report
// ---------------------------------------------------------------------------

#[test]
fn golden_full_report_json() {
    let report = set_fixed_timestamp(golden_report_with_fixed_timestamp());

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // Verify expected golden structure
    assert_eq!(parsed["output_path"], "golden_output.mp4");
    assert_eq!(parsed["width"], 1920);
    assert_eq!(parsed["height"], 1080);
    assert_eq!(parsed["total_frames"], 240);
    assert_eq!(parsed["file_size_bytes"], 1_234_567);
    assert_eq!(parsed["duration_seconds"], 10.0);
    assert_eq!(parsed["video_bitrate"], 987_654.0);
    assert_eq!(parsed["audio_bitrate"], 128_000.0);
    assert_eq!(parsed["total_duration_ms"], 8_500);

    // Verify stage_timings
    let timings = parsed["stage_timings"].as_object().unwrap();
    assert_eq!(timings["video_encode"], 5_000);
    assert_eq!(timings["audio_encode"], 750);
    assert_eq!(timings["mux"], 200);
    assert_eq!(timings["verify"], 30);
    assert_eq!(timings["sidecar"], 15);

    // Verify warnings
    let warnings = parsed["warnings"].as_array().unwrap();
    assert_eq!(warnings.len(), 2);
    assert_eq!(warnings[0], "Test warning: low disk space");
    assert_eq!(warnings[1], "Test warning: non-optimal codec");

    // Verify memory
    assert_eq!(parsed["memory_peak_bytes"], 256_000_000);

    // Verify timestamp
    assert_eq!(parsed["timestamp"], GOLDEN_TIMESTAMP);

    // Verify deterministic JSON string
    let json2 = report.to_json().unwrap();
    assert_eq!(json, json2);
}

#[test]
fn golden_minimal_report_json() {
    let report = set_fixed_timestamp(golden_minimal_report());

    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // Verify minimal structure
    assert_eq!(parsed["output_path"], "minimal_output.mp4");
    assert_eq!(parsed["width"], 640);
    assert_eq!(parsed["height"], 480);
    assert_eq!(parsed["total_frames"], 0);
    assert_eq!(parsed["file_size_bytes"], 0);
    assert_eq!(parsed["duration_seconds"], 0.0);
    assert_eq!(parsed["video_bitrate"], 0.0);
    assert_eq!(parsed["audio_bitrate"], 0.0);
    assert_eq!(parsed["total_duration_ms"], 0);
    assert!(parsed["warnings"].as_array().unwrap().is_empty());
    assert!(parsed["stage_timings"].as_object().unwrap().is_empty());
    assert_eq!(parsed["memory_peak_bytes"], serde_json::Value::Null);
    assert_eq!(parsed["timestamp"], GOLDEN_TIMESTAMP);

    // Verify deterministic JSON string
    let json2 = report.to_json().unwrap();
    assert_eq!(json, json2);
}

// ---------------------------------------------------------------------------
// Golden: deterministic ordering
// ---------------------------------------------------------------------------

#[test]
fn golden_json_keys_are_alphabetically_sorted() {
    let report = set_fixed_timestamp(golden_report_with_fixed_timestamp());
    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // Recursively verify all object keys are sorted
    verify_keys_sorted(&parsed);
}

/// Recursively verify that all object keys in a JSON value are sorted.
fn verify_keys_sorted(value: &serde_json::Value) {
    match value {
        serde_json::Value::Object(map) => {
            let keys: Vec<&String> = map.keys().collect();
            let mut sorted_keys = keys.clone();
            sorted_keys.sort();
            assert_eq!(
                keys, sorted_keys,
                "Object keys must be sorted: {:?} vs {:?}",
                keys, sorted_keys
            );
            for v in map.values() {
                verify_keys_sorted(v);
            }
        }
        serde_json::Value::Array(arr) => {
            for v in arr {
                verify_keys_sorted(v);
            }
        }
        _ => {}
    }
}

// ---------------------------------------------------------------------------
// Golden: formatting stability
// ---------------------------------------------------------------------------

#[test]
fn golden_formatting_is_compact() {
    let report = set_fixed_timestamp(golden_report_with_fixed_timestamp());
    let json = report.to_json().unwrap();

    // Compact JSON has no whitespace between tokens
    assert!(!json.contains("  "), "JSON must not contain double spaces");
    assert!(
        !json.contains('\n'),
        "JSON must not contain newlines (compact format)"
    );

    // Must start with '{' and end with '}'
    assert!(json.starts_with('{'));
    assert!(json.ends_with('}'));

    // Must be valid JSON
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();
    assert!(parsed.is_object());
}

// ---------------------------------------------------------------------------
// Golden: field type stability
// ---------------------------------------------------------------------------

#[test]
fn golden_field_types_are_consistent() {
    let report = set_fixed_timestamp(golden_report_with_fixed_timestamp());
    let json = report.to_json().unwrap();
    let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();

    // String fields
    assert!(parsed["output_path"].is_string());
    assert!(parsed["video_codec"].is_string());
    assert!(parsed["audio_codec"].is_string());
    assert!(parsed["container"].is_string());
    assert!(parsed["timestamp"].is_string());

    // Number fields (u64)
    assert!(parsed["total_frames"].is_number());
    assert!(parsed["file_size_bytes"].is_number());
    assert!(parsed["width"].is_number());
    assert!(parsed["height"].is_number());
    assert!(parsed["total_duration_ms"].is_number());

    // Float fields
    assert!(parsed["duration_seconds"].is_number());
    assert!(parsed["video_bitrate"].is_number());
    assert!(parsed["audio_bitrate"].is_number());

    // Object/Array fields
    assert!(parsed["stage_timings"].is_object());
    assert!(parsed["warnings"].is_array());

    // Optional field
    assert!(parsed["memory_peak_bytes"].is_number());
}

// ---------------------------------------------------------------------------
// Golden: cross-version compatibility marker
// ---------------------------------------------------------------------------

#[test]
fn golden_json_round_trip_preserves_values() {
    let report = set_fixed_timestamp(golden_report_with_fixed_timestamp());

    // Serialize and deserialize
    let json = report.to_json().unwrap();
    let parsed: ExportReport = serde_json::from_str(&json).unwrap();

    // Verify all fields survive round-trip
    assert_eq!(parsed.total_frames, 240);
    assert_eq!(parsed.file_size_bytes, 1_234_567);
    assert!((parsed.duration_seconds - 10.0).abs() < 0.001);
    assert!((parsed.video_bitrate - 987_654.0).abs() < 0.001);
    assert!((parsed.audio_bitrate - 128_000.0).abs() < 0.001);
    assert_eq!(parsed.total_duration_ms, 8_500);
    assert_eq!(parsed.width, 1920);
    assert_eq!(parsed.height, 1080);
    assert_eq!(parsed.video_codec, "h264");
    assert_eq!(parsed.audio_codec, "aac");
    assert_eq!(parsed.container, "mp4");
    assert_eq!(parsed.warnings.len(), 2);
    assert_eq!(parsed.memory_peak_bytes, Some(256_000_000));
    assert_eq!(parsed.stage_timings.len(), 5);
}
