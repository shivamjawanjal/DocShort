//! Progress reporting for the rendering pipeline.
//!
//! Progress updates are serialized to JSON and written to stdout
//! during rendering. Each update identifies the current pipeline
//! stage and a counter.

use serde::{Deserialize, Serialize};

/// Pipeline stages that report progress.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Stage {
    /// AITL JSON parsing.
    Parse,

    /// Asset resolution and loading.
    Assets,

    /// Frame schedule construction.
    Schedule,

    /// Frame rendering (compositing).
    Render,

    /// Video/audio encoding via FFmpeg.
    Encode,

    /// Final muxing into MP4.
    Mux,

    /// Output verification.
    Verify,

    /// Export pipeline preparation (config, encoder setup).
    Export,

    /// Sidecar file writing.
    Sidecar,

    /// Report generation.
    Report,
}

impl std::fmt::Display for Stage {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Parse => write!(f, "parse"),
            Self::Assets => write!(f, "assets"),
            Self::Schedule => write!(f, "schedule"),
            Self::Render => write!(f, "render"),
            Self::Encode => write!(f, "encode"),
            Self::Mux => write!(f, "mux"),
            Self::Verify => write!(f, "verify"),
            Self::Export => write!(f, "export"),
            Self::Sidecar => write!(f, "sidecar"),
            Self::Report => write!(f, "report"),
        }
    }
}

/// A single progress report.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ProgressReport {
    /// Current stage name.
    pub stage: String,

    /// Current progress counter.
    pub current: u64,

    /// Total items in this stage.
    pub total: u64,
}

impl ProgressReport {
    /// Create a new progress report.
    pub fn new(stage: Stage, current: u64, total: u64) -> Self {
        Self {
            stage: stage.to_string(),
            current,
            total,
        }
    }

    /// Serialize to a single-line JSON string.
    pub fn to_json(&self) -> String {
        serde_json::to_string(self)
            .unwrap_or_else(|_| r#"{"stage":"unknown","current":0,"total":0}"#.into())
    }
}

/// The result structure written to stdout on completion.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SuccessResult {
    /// Whether rendering succeeded (always true for this type).
    pub success: bool,

    /// Path to the output file.
    pub output_path: String,

    /// Wall-clock rendering duration in seconds.
    pub duration_seconds: f64,

    /// Total frames rendered.
    pub total_frames: u64,

    /// Additional metadata.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub metadata: Option<serde_json::Value>,
}

/// The error structure written to stdout on failure.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ErrorResult {
    /// Always false for error results.
    pub success: bool,

    /// Error details.
    pub error: ErrorDetail,
}

/// Error details in the IPC response.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ErrorDetail {
    /// Human-readable error message.
    pub message: String,

    /// Pipeline stage where the error occurred.
    pub stage: String,

    /// Optional underlying cause.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cause: Option<String>,
}

/// Union type for IPC output — either success or error.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(untagged)]
pub enum IpcOutput {
    /// Successful render result.
    Success(SuccessResult),
    /// Failed render result.
    Error(ErrorResult),
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stage_display() {
        assert_eq!(Stage::Parse.to_string(), "parse");
        assert_eq!(Stage::Assets.to_string(), "assets");
        assert_eq!(Stage::Schedule.to_string(), "schedule");
        assert_eq!(Stage::Render.to_string(), "render");
        assert_eq!(Stage::Encode.to_string(), "encode");
        assert_eq!(Stage::Mux.to_string(), "mux");
        assert_eq!(Stage::Verify.to_string(), "verify");
        assert_eq!(Stage::Export.to_string(), "export");
        assert_eq!(Stage::Sidecar.to_string(), "sidecar");
        assert_eq!(Stage::Report.to_string(), "report");
    }

    #[test]
    fn stage_serialization() {
        let json = serde_json::to_string(&Stage::Parse).unwrap();
        assert_eq!(json, r#""parse""#);
    }

    #[test]
    fn stage_deserialization() {
        let stage: Stage = serde_json::from_str(r#""render""#).unwrap();
        assert_eq!(stage, Stage::Render);
    }

    #[test]
    fn progress_report_construction() {
        let pr = ProgressReport::new(Stage::Render, 50, 100);
        assert_eq!(pr.stage, "render");
        assert_eq!(pr.current, 50);
        assert_eq!(pr.total, 100);
    }

    #[test]
    fn progress_report_to_json() {
        let pr = ProgressReport::new(Stage::Assets, 10, 20);
        let json = pr.to_json();
        let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed["stage"], "assets");
        assert_eq!(parsed["current"], 10);
        assert_eq!(parsed["total"], 20);
    }

    #[test]
    fn progress_report_round_trip() {
        let pr = ProgressReport::new(Stage::Encode, 0, 300);
        let json = serde_json::to_string(&pr).unwrap();
        let parsed: ProgressReport = serde_json::from_str(&json).unwrap();
        assert_eq!(pr, parsed);
    }

    #[test]
    fn success_result_construction() {
        let sr = SuccessResult {
            success: true,
            output_path: "/out.mp4".into(),
            duration_seconds: 12.5,
            total_frames: 300,
            metadata: None,
        };
        assert!(sr.success);
        assert_eq!(sr.output_path, "/out.mp4");
        assert!((sr.duration_seconds - 12.5).abs() < f64::EPSILON);
        assert_eq!(sr.total_frames, 300);
    }

    #[test]
    fn success_result_round_trip() {
        let sr = SuccessResult {
            success: true,
            output_path: "/out.mp4".into(),
            duration_seconds: 1.0,
            total_frames: 24,
            metadata: Some(serde_json::json!({"fps": 24})),
        };
        let json = serde_json::to_string(&sr).unwrap();
        let parsed: SuccessResult = serde_json::from_str(&json).unwrap();
        assert_eq!(sr, parsed);
    }

    #[test]
    fn success_result_minimal_metadata() {
        let sr = SuccessResult {
            success: true,
            output_path: "/out.mp4".into(),
            duration_seconds: 0.0,
            total_frames: 0,
            metadata: None,
        };
        let json = serde_json::to_string(&sr).unwrap();
        assert!(!json.contains("metadata"));
    }

    #[test]
    fn error_result_construction() {
        let er = ErrorResult {
            success: false,
            error: ErrorDetail {
                message: "Asset not found".into(),
                stage: "asset_load".into(),
                cause: None,
            },
        };
        assert!(!er.success);
        assert_eq!(er.error.stage, "asset_load");
    }

    #[test]
    fn error_result_round_trip() {
        let er = ErrorResult {
            success: false,
            error: ErrorDetail {
                message: "fail".into(),
                stage: "encode".into(),
                cause: Some("FFmpeg crashed".into()),
            },
        };
        let json = serde_json::to_string(&er).unwrap();
        let parsed: ErrorResult = serde_json::from_str(&json).unwrap();
        assert_eq!(er, parsed);
    }

    #[test]
    fn error_result_no_cause() {
        let er = ErrorResult {
            success: false,
            error: ErrorDetail {
                message: "err".into(),
                stage: "x".into(),
                cause: None,
            },
        };
        let json = serde_json::to_string(&er).unwrap();
        assert!(!json.contains("cause"));
    }

    #[test]
    fn no_unsafe_in_progress_module() {
        let source = include_str!("progress.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "progress.rs must not contain unsafe in production code"
        );
    }
}
