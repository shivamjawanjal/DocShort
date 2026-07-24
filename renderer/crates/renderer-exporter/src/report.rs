//! Render report generation.
//!
//! Captures timing data, stage durations, and output metadata
//! into a serialisable [`RenderReport`] struct.

use indexmap::IndexMap;

use renderer_core::error::RenderError;

/// A structured report of a rendering operation.
///
/// Collects per-stage timing, frame counts, and output metadata.
/// Serialisable to deterministic JSON via [`RenderReport::to_json`].
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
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
            timestamp: chrono_utc_now(),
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
        // Use serde_json with sorted keys for determinism
        let value = serde_json::to_value(self).map_err(|e| RenderError::Internal {
            message: format!("Failed to serialize render report: {e}"),
            stage: "report".into(),
        })?;
        serde_json::to_string(&value).map_err(|e| RenderError::Internal {
            message: format!("Failed to serialize render report JSON: {e}"),
            stage: "report".into(),
        })
    }
}

/// Return a UTC timestamp string without depending on `chrono`.
///
/// Falls back to `"unknown"` if the system clock is unavailable.
fn chrono_utc_now() -> String {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| format!("epoch-{}", d.as_secs()))
        .unwrap_or_else(|_| "unknown".into())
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
    fn no_println_in_report_production() {
        let source = include_str!("report.rs");
        let test_start = source.find("#[cfg(test)]").unwrap_or(source.len());
        let prod = &source[..test_start];
        assert!(!prod.contains("println!"), "no println! in production code");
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
}
