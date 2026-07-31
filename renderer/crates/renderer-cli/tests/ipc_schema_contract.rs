//! IPC Schema Contract Tests
//!
//! Verifies that every IPC message exchanged between Python and Rust
//! conforms to the canonical schema defined in ``docs/ipc-schema.json``.
//!
//! The golden fixture files are shared with the Python test suite
//! (``src/tests/fixtures/ipc/``). Both languages validate against the
//! same fixtures — no duplicates.
//!
//! Fixture paths are relative to the repository root, resolved via
//! ``include_str!`` from the Rust crate directory.

use std::collections::HashSet;

use renderer_core::config::{Request, RequestOptions};
use renderer_core::progress::{ErrorDetail, ErrorResult, ProgressReport, Stage, SuccessResult};
use renderer_core::project::Resolution;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/// Load a golden fixture file via ``include_str!``.
///
/// The path is relative to this source file (``renderer/crates/renderer-cli/tests/``).
macro_rules! load_fixture {
    ($name:expr) => {{
        include_str!(concat!("../../../../src/tests/fixtures/ipc/", $name))
    }};
}

/// Validate a parsed JSON value against the expected field types / schema.
///
/// This is a lightweight structural validator that checks field presence,
/// types, and basic constraints without importing a JSON Schema library.
struct SchemaValidator {
    errors: Vec<String>,
}

impl SchemaValidator {
    fn new() -> Self {
        Self { errors: Vec::new() }
    }

    fn ok(&self) -> bool {
        self.errors.is_empty()
    }

    fn check_field<'a>(
        &mut self,
        value: &'a serde_json::Value,
        field: &str,
        expected_type: &str,
    ) -> Option<&'a serde_json::Value> {
        let val = value.get(field);
        match val {
            None => {
                self.errors
                    .push(format!("missing required field '{field}'"));
                None
            }
            Some(v) => {
                let actual = type_str(v);
                if actual != expected_type {
                    self.errors.push(format!(
                        "field '{field}': expected {expected_type}, got {actual}"
                    ));
                }
                Some(v)
            }
        }
    }

    fn check_optional_field(
        &mut self,
        value: &serde_json::Value,
        field: &str,
        expected_type: &str,
    ) {
        if let Some(val) = value.get(field) {
            let actual = type_str(val);
            if actual != expected_type {
                self.errors.push(format!(
                    "optional field '{field}': expected {expected_type}, got {actual}"
                ));
            }
        }
    }

    fn check_boolean_const(&mut self, value: &serde_json::Value, field: &str, expected: bool) {
        if let Some(v) = value.get(field) {
            if v.as_bool() != Some(expected) {
                self.errors.push(format!(
                    "field '{field}': expected {expected}, got {:?}",
                    v.as_bool()
                ));
            }
        } else {
            self.errors
                .push(format!("missing required field '{field}'"));
        }
    }

    fn check_minimum(&mut self, value: &serde_json::Value, field: &str, min: f64) {
        if let Some(v) = value.get(field) {
            if let Some(n) = v.as_f64() {
                if n < min {
                    self.errors
                        .push(format!("field '{field}': {n} < minimum {min}"));
                }
            }
        }
    }
}

fn type_str(v: &serde_json::Value) -> &'static str {
    match v {
        serde_json::Value::Null => "null",
        serde_json::Value::Bool(_) => "boolean",
        serde_json::Value::Number(_) => "number",
        serde_json::Value::String(_) => "string",
        serde_json::Value::Array(_) => "array",
        serde_json::Value::Object(_) => "object",
    }
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

#[test]
fn request_basic_parse() {
    let json = load_fixture!("request_basic.json");
    let req: Request = serde_json::from_str(json).expect("basic request should parse");
    assert_eq!(req.input_path, "/project/test.aitl");
    assert_eq!(req.output_path, "/output/test.mp4");
    assert!(req.options.is_none());
}

#[test]
fn request_resolution_override_parse() {
    let json = load_fixture!("request_resolution_override.json");
    let req: Request =
        serde_json::from_str(json).expect("resolution override request should parse");
    assert_eq!(req.input_path, "/project/test.aitl");
    assert_eq!(req.output_path, "/output/test.mp4");
    let opts = req.options.expect("options should be present");
    let res = opts.resolution.expect("resolution should be present");
    assert_eq!(res.width, 1280);
    assert_eq!(res.height, 720);
}

#[test]
fn request_audio_parse() {
    let json = load_fixture!("request_audio.json");
    let req: Request = serde_json::from_str(json).expect("audio request should parse");
    assert_eq!(req.input_path, "/project/test.aitl");
    assert_eq!(req.output_path, "/output/test.mp4");
    let opts = req.options.expect("options should be present");
    assert_eq!(opts.audio_codec, Some("opus".into()));
    assert_eq!(opts.video_codec, Some("h264".into()));
}

#[test]
fn request_full_options_parse() {
    let json = load_fixture!("request_full_options.json");
    let req: Request = serde_json::from_str(json).expect("full options request should parse");
    assert_eq!(req.input_path, "/project/test.aitl");
    assert_eq!(req.output_path, "/output/test.mp4");
    let opts = req.options.expect("options should be present");
    assert_eq!(opts.fps, Some(30));
    assert_eq!(opts.video_codec, Some("h264".into()));
    assert_eq!(opts.audio_codec, Some("aac".into()));
    assert_eq!(opts.quality, Some("high".into()));
    assert_eq!(opts.threads, Some(4));
    let res = opts.resolution.expect("resolution should be present");
    assert_eq!(res.width, 1920);
    assert_eq!(res.height, 1080);
}

#[test]
fn success_response_parse() {
    let json = load_fixture!("response_success.json");
    let result: SuccessResult = serde_json::from_str(json).expect("success response should parse");
    assert!(result.success);
    assert_eq!(result.output_path, "/output/test.mp4");
    assert!((result.duration_seconds - 12.5).abs() < f64::EPSILON);
    assert_eq!(result.total_frames, 300);
    let meta = result.metadata.expect("metadata should be present");
    assert_eq!(meta["schema"], "1.0");
    assert_eq!(meta["fps"], 24);
    assert_eq!(meta["scenes"], 5);
}

#[test]
fn success_response_minimal_parse() {
    let json = load_fixture!("response_success_minimal.json");
    let result: SuccessResult =
        serde_json::from_str(json).expect("minimal success response should parse");
    assert!(result.success);
    assert_eq!(result.total_frames, 0);
    assert!(result.metadata.is_none());
}

#[test]
fn error_response_parse() {
    let json = load_fixture!("response_error.json");
    let result: ErrorResult = serde_json::from_str(json).expect("error response should parse");
    assert!(!result.success);
    assert!(result.error.message.contains("Failed to read AITL file"));
    assert_eq!(result.error.stage, "parse");
    let cause = result.error.cause.expect("cause should be present");
    assert!(cause.contains("No such file"));
}

#[test]
fn error_response_minimal_parse() {
    let json = load_fixture!("response_error_minimal.json");
    let result: ErrorResult =
        serde_json::from_str(json).expect("minimal error response should parse");
    assert!(!result.success);
    assert!(result.error.message.contains("not found"));
    assert_eq!(result.error.stage, "assets");
    assert!(result.error.cause.is_none());
}

#[test]
fn progress_parse() {
    let json = load_fixture!("progress.json");
    let progress: ProgressReport = serde_json::from_str(json).expect("progress should parse");
    assert_eq!(progress.stage, "encode");
    assert_eq!(progress.current, 150);
    assert_eq!(progress.total, 300);
}

// ---------------------------------------------------------------------------
// Round-trip tests: deserialize -> serialize -> deserialize
// ---------------------------------------------------------------------------

#[test]
fn request_round_trip() {
    let req = Request {
        input_path: "/project/test.aitl".into(),
        output_path: "/output/test.mp4".into(),
        options: Some(RequestOptions {
            fps: Some(30),
            resolution: Some(Resolution {
                width: 1920,
                height: 1080,
            }),
            video_codec: Some("h264".into()),
            audio_codec: Some("aac".into()),
            quality: Some("high".into()),
            threads: Some(4),
        }),
    };
    let json = serde_json::to_string(&req).expect("serialize request");
    let parsed: Request = serde_json::from_str(&json).expect("deserialize request");
    assert_eq!(req, parsed);
}

#[test]
fn success_result_round_trip() {
    let result = SuccessResult {
        success: true,
        output_path: "/output/test.mp4".into(),
        duration_seconds: 12.5,
        total_frames: 300,
        metadata: Some(serde_json::json!({
            "schema": "1.0",
            "scenes": 5,
        })),
    };
    let json = serde_json::to_string(&result).expect("serialize success");
    let parsed: SuccessResult = serde_json::from_str(&json).expect("deserialize success");
    assert_eq!(result, parsed);
}

#[test]
fn error_result_round_trip() {
    let result = ErrorResult {
        success: false,
        error: ErrorDetail {
            message: "Asset not found".into(),
            stage: "assets".into(),
            cause: Some("File missing".into()),
        },
    };
    let json = serde_json::to_string(&result).expect("serialize error");
    let parsed: ErrorResult = serde_json::from_str(&json).expect("deserialize error");
    assert_eq!(result, parsed);
}

#[test]
fn progress_round_trip() {
    let progress = ProgressReport::new(Stage::Encode, 150, 300);
    let json = serde_json::to_string(&progress).expect("serialize progress");
    let parsed: ProgressReport = serde_json::from_str(&json).expect("deserialize progress");
    assert_eq!(progress.stage, parsed.stage);
    assert_eq!(progress.current, parsed.current);
    assert_eq!(progress.total, parsed.total);
}

// ---------------------------------------------------------------------------
// Schema structural validation
// ---------------------------------------------------------------------------

#[test]
fn fixture_structure_request_basic() {
    let json = load_fixture!("request_basic.json");
    let v: serde_json::Value = serde_json::from_str(json).expect("valid JSON");
    let mut s = SchemaValidator::new();
    s.check_field(&v, "input_path", "string");
    s.check_field(&v, "output_path", "string");
    // options is optional, should be absent
    assert!(
        v.get("options").is_none(),
        "basic request should have no options"
    );
    assert!(s.ok(), "schema errors: {:?}", s.errors);
}

#[test]
fn fixture_structure_request_full_options() {
    let json = load_fixture!("request_full_options.json");
    let v: serde_json::Value = serde_json::from_str(json).expect("valid JSON");
    let mut s = SchemaValidator::new();
    s.check_field(&v, "input_path", "string");
    s.check_field(&v, "output_path", "string");
    let opts = s
        .check_field(&v, "options", "object")
        .expect("options present");
    s.check_field(opts, "fps", "number");
    s.check_optional_field(opts, "video_codec", "string");
    s.check_optional_field(opts, "audio_codec", "string");
    s.check_optional_field(opts, "quality", "string");
    s.check_optional_field(opts, "threads", "number");
    // Resolution should be a nested object
    let res = s
        .check_field(opts, "resolution", "object")
        .expect("resolution present");
    s.check_field(res, "width", "number");
    s.check_field(res, "height", "number");
    assert!(s.ok(), "schema errors: {:?}", s.errors);
}

#[test]
fn fixture_structure_success() {
    let json = load_fixture!("response_success.json");
    let v: serde_json::Value = serde_json::from_str(json).expect("valid JSON");
    let mut s = SchemaValidator::new();
    s.check_boolean_const(&v, "success", true);
    s.check_field(&v, "output_path", "string");
    s.check_field(&v, "duration_seconds", "number");
    s.check_field(&v, "total_frames", "number");
    s.check_minimum(&v, "duration_seconds", 0.0);
    s.check_minimum(&v, "total_frames", 0.0);
    s.check_optional_field(&v, "metadata", "object");
    assert!(s.ok(), "schema errors: {:?}", s.errors);
}

#[test]
fn fixture_structure_error() {
    let json = load_fixture!("response_error.json");
    let v: serde_json::Value = serde_json::from_str(json).expect("valid JSON");
    let mut s = SchemaValidator::new();
    s.check_boolean_const(&v, "success", false);

    let err = s.check_field(&v, "error", "object").expect("error present");
    s.check_field(err, "message", "string");
    s.check_field(err, "stage", "string");
    s.check_optional_field(err, "cause", "string");
    assert!(s.ok(), "schema errors: {:?}", s.errors);
}

#[test]
fn fixture_structure_progress() {
    let json = load_fixture!("progress.json");
    let v: serde_json::Value = serde_json::from_str(json).expect("valid JSON");
    let mut s = SchemaValidator::new();
    s.check_field(&v, "stage", "string");
    s.check_field(&v, "current", "number");
    s.check_field(&v, "total", "number");
    // Stage must be a known value
    let stage = v.get("stage").and_then(|x| x.as_str()).unwrap_or("");
    let known_stages: HashSet<&str> = [
        "parse", "assets", "schedule", "render", "encode", "mux", "verify", "export", "sidecar",
        "report",
    ]
    .iter()
    .cloned()
    .collect();
    assert!(
        known_stages.contains(stage),
        "unknown progress stage: '{stage}'"
    );
    assert!(s.ok(), "schema errors: {:?}", s.errors);
}

// ---------------------------------------------------------------------------
// Everything round-trips
// ---------------------------------------------------------------------------

#[test]
fn all_fixtures_deserialize_to_rust_types() {
    // This test ensures every fixture parses without error.
    // Individual tests above validate the parsed values.
    let _: Request = serde_json::from_str(load_fixture!("request_basic.json")).unwrap();
    let _: Request =
        serde_json::from_str(load_fixture!("request_resolution_override.json")).unwrap();
    let _: Request = serde_json::from_str(load_fixture!("request_audio.json")).unwrap();
    let _: Request = serde_json::from_str(load_fixture!("request_full_options.json")).unwrap();
    let _: SuccessResult = serde_json::from_str(load_fixture!("response_success.json")).unwrap();
    let _: SuccessResult =
        serde_json::from_str(load_fixture!("response_success_minimal.json")).unwrap();
    let _: ErrorResult = serde_json::from_str(load_fixture!("response_error.json")).unwrap();
    let _: ErrorResult =
        serde_json::from_str(load_fixture!("response_error_minimal.json")).unwrap();
    let _: ProgressReport = serde_json::from_str(load_fixture!("progress.json")).unwrap();
}
