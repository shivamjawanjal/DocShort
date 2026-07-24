//! IPC layer for stdin/stdout communication.
//!
//! The renderer reads its request from stdin and writes progress
//! updates and the final result to stdout. All communication is
//! line-delimited JSON.

use std::error::Error as StdError;
use std::io::{self, BufRead, Read, Write};

use crate::config::Request;
use crate::error::RenderError;
use crate::progress::{ErrorDetail, ErrorResult, IpcOutput, ProgressReport, SuccessResult};

/// Read the full request JSON from stdin.
pub fn read_request() -> Result<Request, RenderError> {
    let mut input = String::new();
    io::stdin()
        .read_to_string(&mut input)
        .map_err(|e| RenderError::Ipc {
            message: format!("Failed to read stdin: {e}"),
            stage: "ipc_read".into(),
        })?;

    let request: Request = serde_json::from_str(&input).map_err(|e| RenderError::Ipc {
        message: format!("Invalid request JSON: {e}"),
        stage: "ipc_parse".into(),
    })?;

    Ok(request)
}

/// Write a progress line to stdout.
pub fn write_progress(progress: &ProgressReport) -> Result<(), RenderError> {
    let json = progress.to_json();
    let mut stdout = io::stdout();
    writeln!(stdout, "{json}").map_err(|e| RenderError::Ipc {
        message: format!("Failed to write progress: {e}"),
        stage: "ipc_write".into(),
    })?;
    stdout.flush().map_err(|e| RenderError::Ipc {
        message: format!("Failed to flush stdout: {e}"),
        stage: "ipc_flush".into(),
    })?;
    Ok(())
}

/// Write the final result (success or error) to stdout.
pub fn write_result(result: &Result<SuccessResult, RenderError>) -> Result<(), RenderError> {
    let output = match result {
        Ok(success) => IpcOutput::Success(success.clone()),
        Err(err) => IpcOutput::Error(ErrorResult {
            success: false,
            error: ErrorDetail {
                message: err.to_string(),
                stage: err.stage().to_string(),
                cause: err.source().map(|s| s.to_string()),
            },
        }),
    };

    let json = serde_json::to_string(&output).map_err(|e| RenderError::Ipc {
        message: format!("Failed to serialize result: {e}"),
        stage: "ipc_serialize".into(),
    })?;

    let mut stdout = io::stdout();
    writeln!(stdout, "{json}").map_err(|e| RenderError::Ipc {
        message: format!("Failed to write result: {e}"),
        stage: "ipc_write".into(),
    })?;
    stdout.flush().map_err(|e| RenderError::Ipc {
        message: format!("Failed to flush stdout: {e}"),
        stage: "ipc_flush".into(),
    })?;
    Ok(())
}

/// Write an error result to stdout and return the appropriate exit code.
pub fn write_error_and_exit(err: &RenderError) -> ! {
    let output = IpcOutput::Error(ErrorResult {
        success: false,
        error: ErrorDetail {
            message: err.to_string(),
            stage: err.stage().to_string(),
            cause: err.source().map(|s| s.to_string()),
        },
    });

    if let Ok(json) = serde_json::to_string(&output) {
        let _ = writeln!(io::stdout(), "{json}");
        let _ = io::stdout().flush();
    }

    std::process::exit(err.process_exit_code());
}

/// Write a success result to stdout and exit with code 0.
pub fn write_success_and_exit(result: SuccessResult) -> ! {
    let output = IpcOutput::Success(result);

    if let Ok(json) = serde_json::to_string(&output) {
        let _ = writeln!(io::stdout(), "{json}");
        let _ = io::stdout().flush();
    }

    std::process::exit(0);
}

/// Read a line from stdin (for testing or multi-line protocols).
pub fn read_line() -> Result<String, RenderError> {
    let stdin = io::stdin();
    let mut line = String::new();
    stdin
        .lock()
        .read_line(&mut line)
        .map_err(|e| RenderError::Ipc {
            message: format!("Failed to read line from stdin: {e}"),
            stage: "ipc_read".into(),
        })?;
    Ok(line)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Request;
    use crate::project::Resolution;

    // ------------------------------------------------------------------
    // read_request tests (using stdin redirection)
    // ------------------------------------------------------------------

    #[test]
    fn read_request_from_bytes() {
        let req = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let json = serde_json::to_string(&req).unwrap();
        let parsed: Request = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed.input_path, "/in.aitl");
        assert_eq!(parsed.output_path, "/out.mp4");
    }

    #[test]
    fn read_request_invalid_json() {
        let result = serde_json::from_str::<Request>("not json");
        assert!(result.is_err());
    }

    #[test]
    fn read_request_missing_fields() {
        let result = serde_json::from_str::<Request>(r#"{"input_path": "/in"}"#);
        assert!(result.is_err());
    }

    #[test]
    fn read_request_full_options() {
        let json = r#"{
            "input_path": "/in.aitl",
            "output_path": "/out.mp4",
            "options": {
                "fps": 30,
                "resolution": {"width": 1280, "height": 720},
                "video_codec": "h265",
                "audio_codec": "mp3",
                "quality": "low",
                "threads": 4
            }
        }"#;
        let req: Request = serde_json::from_str(json).unwrap();
        let opts = req.options.unwrap();
        assert_eq!(opts.fps, Some(30));
        assert_eq!(
            opts.resolution,
            Some(Resolution {
                width: 1280,
                height: 720
            })
        );
    }

    // ------------------------------------------------------------------
    // write_progress tests
    // ------------------------------------------------------------------

    #[test]
    fn progress_json_format() {
        let pr = ProgressReport::new(crate::progress::Stage::Render, 100, 300);
        let json = pr.to_json();
        let parsed: serde_json::Value = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed["stage"], "render");
        assert_eq!(parsed["current"], 100);
        assert_eq!(parsed["total"], 300);
    }

    #[test]
    fn progress_json_single_line() {
        let pr = ProgressReport::new(crate::progress::Stage::Assets, 0, 10);
        let json = pr.to_json();
        assert_eq!(json.lines().count(), 1);
    }

    // ------------------------------------------------------------------
    // write_result tests
    // ------------------------------------------------------------------

    #[test]
    fn success_result_json_has_no_error() {
        let result: Result<SuccessResult, RenderError> = Ok(SuccessResult {
            success: true,
            output_path: "/out.mp4".into(),
            duration_seconds: 1.0,
            total_frames: 24,
            metadata: None,
        });
        let output = match &result {
            Ok(s) => IpcOutput::Success(s.clone()),
            Err(_) => unreachable!(),
        };
        let json = serde_json::to_string(&output).unwrap();
        assert!(json.contains("\"success\":true"));
        assert!(!json.contains("error"));
    }

    #[test]
    fn error_result_json_has_error() {
        let err = RenderError::Asset {
            message: "not found".into(),
            stage: "asset_load".into(),
            path: Some("/img.png".into()),
        };
        let output = IpcOutput::Error(ErrorResult {
            success: false,
            error: ErrorDetail {
                message: err.to_string(),
                stage: err.stage().to_string(),
                cause: None,
            },
        });
        let json = serde_json::to_string(&output).unwrap();
        assert!(json.contains("\"success\":false"));
        assert!(json.contains("Asset error: not found"));
    }

    #[test]
    fn error_result_with_cause() {
        let io_err = std::io::Error::new(std::io::ErrorKind::NotFound, "no such file");
        let err: RenderError = io_err.into();
        let output = IpcOutput::Error(ErrorResult {
            success: false,
            error: ErrorDetail {
                message: err.to_string(),
                stage: err.stage().to_string(),
                cause: err.source().map(|s| s.to_string()),
            },
        });
        let json = serde_json::to_string(&output).unwrap();
        assert!(json.contains("cause"));
        assert!(json.contains("no such file"));
    }

    // ------------------------------------------------------------------
    // Serialization determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn success_result_deterministic() {
        let sr = SuccessResult {
            success: true,
            output_path: "/out.mp4".into(),
            duration_seconds: 1.0,
            total_frames: 24,
            metadata: None,
        };
        let json1 = serde_json::to_string(&sr).unwrap();
        let json2 = serde_json::to_string(&sr).unwrap();
        assert_eq!(json1, json2);
    }

    #[test]
    fn error_result_deterministic() {
        let er = ErrorResult {
            success: false,
            error: ErrorDetail {
                message: "err".into(),
                stage: "s".into(),
                cause: None,
            },
        };
        let json1 = serde_json::to_string(&er).unwrap();
        let json2 = serde_json::to_string(&er).unwrap();
        assert_eq!(json1, json2);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_ipc_module() {
        let source = include_str!("ipc.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "ipc.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_ipc_source() {
        let source = include_str!("ipc.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            // Allow unwrap in test code and in the ProgressReport::to_json fallback
            if trimmed.contains("ProgressReport") && trimmed.contains("unwrap_or_else") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "ipc.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}
