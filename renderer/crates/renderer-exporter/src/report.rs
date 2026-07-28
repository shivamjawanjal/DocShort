//! Render report generation.
//!
//! Captures timing data, stage durations, and output metadata
//! into serialisable report structs.
//!
//! - [`RenderReport`] — backward-compatible timing report
//! - [`ExportReport`] — comprehensive export pipeline report with
//!   bitrate, duration, warnings, and full metadata

use std::path::PathBuf;

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};

use renderer_core::error::RenderError;

/// A structured report of a rendering operation.
///
/// Collects per-stage timing, frame counts, and output metadata.
/// Serialisable to deterministic JSON via [`RenderReport::to_json`].
#[derive(Debug, Clone, PartialEq, serde::Serialize, serde::Deserialize)]
pub struct RenderReport {
    /// Total wall-clock duration in milliseconds.
    pub total_duration_ms: u64,
    /// Per-stage duration in milliseconds (ordered by execution).
    pub stage_durations: IndexMap<String, u64>,
    /// Number of frames rendered.
    pub frame_count: u64,
    /// Output resolution as `"WIDTHxHEIGHT"`.
    pub resolution: String,
    /// Peak memory usage in bytes (if measured).
    pub memory_peak_bytes: Option<u64>,
    /// Path to the output file.
    pub output_path: String,
    /// ISO-8601 UTC timestamp of when the render completed.
    pub timestamp: String,
}

impl RenderReport {
    /// Create a new, empty render report for the given output path.
    ///
    /// All durations and frame counts default to zero.
    pub fn new(output_path: &str) -> Self {
        Self {
            total_duration_ms: 0,
            stage_durations: IndexMap::new(),
            frame_count: 0,
            resolution: String::new(),
            memory_peak_bytes: None,
            output_path: output_path.to_string(),
            timestamp: iso8601_utc_now(),
        }
    }

    /// Record the duration of a pipeline stage.
    pub fn record_stage(&mut self, stage: &str, duration_ms: u64) {
        self.stage_durations.insert(stage.to_string(), duration_ms);
    }

    /// Serialize the report to deterministic JSON.
    ///
    /// Keys are sorted alphabetically; compact separators are used.
    pub fn to_json(&self) -> Result<String, RenderError> {
        // Serialize to a serde_json::Value with sorted keys
        let value = serde_json::to_value(self).map_err(|e| RenderError::Internal {
            message: format!("Failed to serialize render report: {e}"),
            stage: "report".into(),
        })?;

        // Use sorted_map serialization for determinism
        let sorted_value = sort_json_keys(&value);
        serde_json::to_string(&sorted_value).map_err(|e| RenderError::Internal {
            message: format!("Failed to serialize render report JSON: {e}"),
            stage: "report".into(),
        })
    }
}

/// Recursively sort all JSON object keys for deterministic output.
fn sort_json_keys(value: &serde_json::Value) -> serde_json::Value {
    match value {
        serde_json::Value::Object(map) => {
            // Collect into a BTreeMap to get sorted keys, then convert to serde_json::Map
            let mut sorted: Vec<(&String, &serde_json::Value)> = map.iter().collect();
            sorted.sort_by(|(a, _), (b, _)| a.as_str().cmp(b.as_str()));
            let sorted_map: serde_json::Map<String, serde_json::Value> = sorted
                .into_iter()
                .map(|(k, v)| (k.clone(), sort_json_keys(v)))
                .collect();
            serde_json::Value::Object(sorted_map)
        }
        serde_json::Value::Array(arr) => {
            serde_json::Value::Array(arr.iter().map(sort_json_keys).collect())
        }
        other => other.clone(),
    }
}

/// Return an ISO-8601 UTC timestamp string.
///
/// Format: `YYYY-MM-DDTHH:MM:SSZ`
/// Falls back to `"unknown"` if the system clock is unavailable.
fn iso8601_utc_now() -> String {
    match std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH) {
        Ok(dur) => {
            let secs = dur.as_secs();
            // Convert epoch seconds to YMD HMS manually
            let days = secs / 86400;
            let remaining = secs % 86400;
            let hours = remaining / 3600;
            let minutes = (remaining % 3600) / 60;
            let seconds = remaining % 60;

            // Compute year/month/day from days since epoch (1970-01-01)
            // Using a simplified algorithm
            let mut y = 1970i64;
            let mut d = days as i64;
            loop {
                let days_in_year = if is_leap_year(y) { 366 } else { 365 };
                if d < days_in_year {
                    break;
                }
                d -= days_in_year;
                y += 1;
            }
            let leap = is_leap_year(y);
            let month_days: [(u32, u32); 12] = [
                (31, 31),
                (28, if leap { 29 } else { 28 }),
                (31, 31),
                (30, 30),
                (31, 31),
                (30, 30),
                (31, 31),
                (31, 31),
                (30, 30),
                (31, 31),
                (30, 30),
                (31, 31),
            ];
            let mut m = 1u32;
            let mut day_of_month = d as u32;
            for &(prev_month_days, _) in &month_days[..m as usize - 1] {
                let _ = prev_month_days;
            }
            for &(total_days, _) in &month_days {
                if day_of_month < total_days {
                    break;
                }
                day_of_month -= total_days;
                m += 1;
            }

            format!(
                "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
                y,
                m,
                day_of_month + 1,
                hours,
                minutes,
                seconds
            )
        }
        Err(_) => "unknown".into(),
    }
}

/// Check if a year is a leap year.
fn is_leap_year(year: i64) -> bool {
    (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0)
}

// =========================================================================
// ExportReport — comprehensive export pipeline report
// =========================================================================

/// Structured export report with comprehensive metadata.
///
/// Produced by [`Exporter::finalize`](crate::exporter::Exporter::finalize)
/// containing timing data, bitrate measurements, output file metadata,
/// and any non-fatal warnings encountered during the export pipeline.
///
/// # Serialization
///
/// Serialises to deterministic JSON via [`ExportReport::to_json`].
/// Keys are sorted alphabetically for reproducible output.
///
/// # Examples
///
/// ```
/// use renderer_exporter::report::ExportReport;
/// use std::path::PathBuf;
///
/// let report = ExportReport::new(
///     PathBuf::from("output.mp4"),
///     1920, 1080, 24,
///     "h264".into(), "aac".into(), "mp4".into(),
/// );
/// assert_eq!(report.total_frames, 0);
/// assert!(report.warnings.is_empty());
/// ```
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[non_exhaustive]
pub struct ExportReport {
    /// Absolute path to the final output file.
    pub output_path: PathBuf,
    /// Duration of the output video in seconds.
    pub duration_seconds: f64,
    /// Total number of video frames written.
    pub total_frames: u64,
    /// Output file size in bytes.
    pub file_size_bytes: u64,
    /// Video bitrate in bits per second.
    pub video_bitrate: f64,
    /// Audio bitrate in bits per second.
    pub audio_bitrate: f64,
    /// Output width in pixels.
    pub width: u32,
    /// Output height in pixels.
    pub height: u32,
    /// Video codec name used for encoding (e.g. `"h264"`).
    pub video_codec: String,
    /// Audio codec name used for encoding (e.g. `"aac"`).
    pub audio_codec: String,
    /// Container format name (e.g. `"mp4"`).
    pub container: String,
    /// Total wall-clock export duration in milliseconds.
    pub total_duration_ms: u64,
    /// Per-stage timing in milliseconds (ordered by execution).
    pub stage_timings: IndexMap<String, u64>,
    /// Peak memory usage in bytes (if measured).
    pub memory_peak_bytes: Option<u64>,
    /// ISO-8601 UTC timestamp of export completion.
    pub timestamp: String,
    /// Non-fatal warnings accumulated during export.
    ///
    /// Verification failures, sidecar write failures, and other
    /// non-critical issues are recorded here. The export may still
    /// be usable despite warnings.
    pub warnings: Vec<String>,
}

impl ExportReport {
    /// Create a new `ExportReport` with default values.
    ///
    /// Timing, bitrate, and warning fields default to zero/empty.
    /// The `timestamp` is set to the current UTC time.
    pub fn new(
        output_path: PathBuf,
        width: u32,
        height: u32,
        fps: u32,
        video_codec: String,
        audio_codec: String,
        container: String,
    ) -> Self {
        let _ = fps; // fps available for future duration estimation
        Self {
            output_path,
            duration_seconds: 0.0,
            total_frames: 0,
            file_size_bytes: 0,
            video_bitrate: 0.0,
            audio_bitrate: 0.0,
            width,
            height,
            video_codec,
            audio_codec,
            container,
            total_duration_ms: 0,
            stage_timings: IndexMap::new(),
            memory_peak_bytes: None,
            timestamp: iso8601_utc_now(),
            warnings: Vec::new(),
        }
    }

    /// Record the duration of a pipeline stage.
    pub fn record_stage(&mut self, stage: &str, duration_ms: u64) {
        self.stage_timings.insert(stage.to_string(), duration_ms);
    }

    /// Add a non-fatal warning to the report.
    pub fn add_warning(&mut self, warning: String) {
        self.warnings.push(warning);
    }

    /// Set the wall-clock export duration.
    pub fn set_total_duration(&mut self, duration_ms: u64) {
        self.total_duration_ms = duration_ms;
    }

    /// Set the output file size.
    pub fn set_file_size(&mut self, bytes: u64) {
        self.file_size_bytes = bytes;
    }

    /// Set the video duration from probe results.
    pub fn set_duration(&mut self, seconds: f64) {
        self.duration_seconds = seconds;
    }

    /// Set the video and audio bitrates.
    pub fn set_bitrates(&mut self, video_bps: f64, audio_bps: f64) {
        self.video_bitrate = video_bps;
        self.audio_bitrate = audio_bps;
    }

    /// Serialize the report to deterministic JSON.
    ///
    /// Keys are sorted alphabetically; compact separators are used.
    pub fn to_json(&self) -> Result<String, RenderError> {
        let value = serde_json::to_value(self).map_err(|e| RenderError::Internal {
            message: format!("Failed to serialize export report: {e}"),
            stage: "export_report".into(),
        })?;

        let sorted_value = sort_json_keys(&value);
        serde_json::to_string(&sorted_value).map_err(|e| RenderError::Internal {
            message: format!("Failed to serialize export report JSON: {e}"),
            stage: "export_report".into(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn new_report_defaults() {
        let report = RenderReport::new("output.mp4");
        assert_eq!(report.output_path, "output.mp4");
        assert_eq!(report.total_duration_ms, 0);
        assert_eq!(report.frame_count, 0);
        assert!(report.stage_durations.is_empty());
        assert!(report.memory_peak_bytes.is_none());
        assert!(!report.timestamp.is_empty());
    }

    #[test]
    fn record_stage() {
        let mut report = RenderReport::new("out.mp4");
        report.record_stage("parse", 15);
        report.record_stage("render", 5000);
        assert_eq!(report.stage_durations.len(), 2);
        assert_eq!(report.stage_durations["parse"], 15);
        assert_eq!(report.stage_durations["render"], 5000);
    }

    #[test]
    fn to_json_produces_valid_json() {
        let mut report = RenderReport::new("out.mp4");
        report.record_stage("encode", 200);
        report.frame_count = 300;
        report.resolution = "1920x1080".into();

        let json = report.to_json().unwrap();
        let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed["output_path"], "out.mp4");
        assert_eq!(parsed["frame_count"], 300);
        assert_eq!(parsed["resolution"], "1920x1080");
    }

    #[test]
    fn report_round_trip() {
        let mut report = RenderReport::new("out.mp4");
        report.record_stage("render", 1000);
        report.frame_count = 240;
        report.resolution = "1280x720".into();
        report.memory_peak_bytes = Some(500_000_000);

        let json = serde_json::to_string(&report).unwrap();
        let parsed: RenderReport = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed.output_path, "out.mp4");
        assert_eq!(parsed.frame_count, 240);
        assert_eq!(parsed.memory_peak_bytes, Some(500_000_000));
    }

    #[test]
    fn deterministic_json_output() {
        let mut report = RenderReport::new("out.mp4");
        report.record_stage("a", 1);
        report.record_stage("b", 2);

        let json1 = report.to_json().unwrap();
        let json2 = report.to_json().unwrap();
        assert_eq!(json1, json2);
    }

    // ------------------------------------------------------------------
    // ISO-8601 timestamp tests
    // ------------------------------------------------------------------

    #[test]
    fn timestamp_is_iso8601_format() {
        let report = RenderReport::new("out.mp4");
        // Should match pattern: YYYY-MM-DDTHH:MM:SSZ
        assert!(report.timestamp.ends_with('Z'));
        assert_eq!(report.timestamp.len(), 20);
        assert_eq!(&report.timestamp[4..5], "-");
        assert_eq!(&report.timestamp[7..8], "-");
        assert_eq!(&report.timestamp[10..11], "T");
        assert_eq!(&report.timestamp[13..14], ":");
        assert_eq!(&report.timestamp[16..17], ":");
    }

    #[test]
    fn iso8601_now_does_not_panic() {
        let _ = iso8601_utc_now();
    }

    #[test]
    fn is_leap_year_works() {
        assert!(is_leap_year(2000));
        assert!(!is_leap_year(1900));
        assert!(is_leap_year(2024));
        assert!(!is_leap_year(2023));
        assert!(is_leap_year(2000));
    }

    // ------------------------------------------------------------------
    // PartialEq tests
    // ------------------------------------------------------------------

    #[test]
    fn reports_are_equal() {
        let mut r1 = RenderReport::new("out.mp4");
        r1.record_stage("render", 100);
        let mut r2 = RenderReport::new("out.mp4");
        r2.record_stage("render", 100);
        // Timestamps will differ, so clone for comparison
        let mut r3 = r1.clone();
        r3.timestamp = r1.timestamp.clone();
        r2.timestamp = r1.timestamp.clone();
        assert_eq!(r1, r2);
    }

    #[test]
    fn reports_are_not_equal_different_frames() {
        let mut r1 = RenderReport::new("out.mp4");
        r1.frame_count = 100;
        let mut r2 = RenderReport::new("out.mp4");
        r2.frame_count = 200;
        r2.timestamp = r1.timestamp.clone();
        assert_ne!(r1, r2);
    }

    // ------------------------------------------------------------------
    // sort_json_keys tests
    // ------------------------------------------------------------------

    #[test]
    fn sort_json_keys_sorts_object_keys() {
        let json_str = r#"{"z": 1, "a": 2, "m": 3}"#;
        let value: serde_json::Value = serde_json::from_str(json_str).unwrap();
        let sorted = sort_json_keys(&value);
        let result = serde_json::to_string(&sorted).unwrap();
        assert_eq!(result, r#"{"a":2,"m":3,"z":1}"#);
    }

    #[test]
    fn sort_json_keys_handles_nested() {
        let json_str = r#"{"b": {"z": 1, "a": 2}, "a": 1}"#;
        let value: serde_json::Value = serde_json::from_str(json_str).unwrap();
        let sorted = sort_json_keys(&value);
        let result = serde_json::to_string(&sorted).unwrap();
        assert_eq!(result, r#"{"a":1,"b":{"a":2,"z":1}}"#);
    }

    // ------------------------------------------------------------------
    // Architecture compliance
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains(".unwrap()"),
            "no unwrap() in production code"
        );
    }

    #[test]
    fn no_expect_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains(".expect("), "no expect() in production code");
    }

    #[test]
    fn no_println_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains("println!"), "no println! in production code");
    }

    #[test]
    fn no_dbg_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains("dbg!"), "no dbg! in production code");
    }

    #[test]
    fn no_eprintln_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(
            !prod.contains("eprintln!"),
            "no eprintln! in production code"
        );
    }

    #[test]
    fn no_todo_fixme_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        let upper = prod.to_uppercase();
        assert!(
            !upper.contains("TODO"),
            "TODO found in report.rs production code"
        );
        assert!(
            !upper.contains("FIXME"),
            "FIXME found in report.rs production code"
        );
    }

    // ====================================================================
    // ExportReport tests
    // ====================================================================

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
    fn export_report_partial_eq() {
        let r1 = ExportReport::new(
            PathBuf::from("out.mp4"),
            1920,
            1080,
            24,
            "h264".into(),
            "aac".into(),
            "mp4".into(),
        );
        let mut r2 = ExportReport::new(
            PathBuf::from("out.mp4"),
            1920,
            1080,
            24,
            "h264".into(),
            "aac".into(),
            "mp4".into(),
        );
        r2.timestamp = r1.timestamp.clone();
        assert_eq!(r1, r2);
    }

    #[test]
    fn export_report_not_equal_different_frames() {
        let r1 = ExportReport::new(
            PathBuf::from("out.mp4"),
            1920,
            1080,
            24,
            "h264".into(),
            "aac".into(),
            "mp4".into(),
        );
        let mut r2 = ExportReport::new(
            PathBuf::from("out.mp4"),
            1920,
            1080,
            24,
            "h264".into(),
            "aac".into(),
            "mp4".into(),
        );
        r2.timestamp = r1.timestamp.clone();
        r2.total_frames = 100;
        assert_ne!(r1, r2);
    }
}
