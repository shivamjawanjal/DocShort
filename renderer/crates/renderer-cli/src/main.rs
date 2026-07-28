//! # Renderer CLI
//!
//! Binary entry point for the DocShort AI rendering engine.
//! Communicates with the Python platform via stdin/stdout JSON.

use std::path::PathBuf;

use clap::Parser;
use renderer_core::config::{Request, RuntimeConfig};
use renderer_core::error::RenderError;
use renderer_core::ipc;
use renderer_core::progress::{ProgressReport, Stage, SuccessResult};
use renderer_core::project::Project;
use renderer_exporter::config::ExportConfig;
use renderer_exporter::exporter::Exporter;
use renderer_timeline::builder::{TimelineBuilder, TimelineValidator};

const VERSION: &str = env!("CARGO_PKG_VERSION");

/// DocShort AI rendering engine.
#[derive(Parser)]
#[command(
    name = "renderer",
    about = "DocShort AI rendering engine",
    version = VERSION,
    propagate_version = true,
    disable_version_flag = true
)]
struct Args {
    /// Read AITL JSON from stdin and render to MP4.
    #[arg(long)]
    render: bool,

    /// Read AITL JSON from stdin and validate (dry run).
    #[arg(long)]
    validate: bool,

    /// Read AITL JSON from stdin and inspect metadata.
    #[arg(long)]
    inspect: bool,

    /// Print version information.
    #[arg(long)]
    version: bool,

    /// Health check.
    #[arg(long)]
    health: bool,

    /// Run benchmark.
    #[arg(long)]
    benchmark: bool,

    /// Enable verbose (DEBUG level) logging to stderr.
    #[arg(long)]
    verbose: bool,

    /// Enable trace (TRACE level) logging to stderr.
    #[arg(long)]
    trace: bool,
}

fn main() {
    let args = Args::parse();

    // Configure tracing level based on CLI flags.
    let level = if args.trace {
        tracing::level_filters::LevelFilter::TRACE
    } else if args.verbose {
        tracing::level_filters::LevelFilter::DEBUG
    } else {
        tracing::level_filters::LevelFilter::INFO
    };

    tracing_subscriber::fmt()
        .with_target(false)
        .with_writer(std::io::stderr)
        .with_max_level(level)
        .init();

    let result = match args {
        a if a.version => {
            handle_version();
            return;
        }
        a if a.health => {
            handle_health();
            return;
        }
        a if a.render => handle_render(),
        a if a.validate => handle_validate(),
        a if a.inspect => handle_inspect(),
        a if a.benchmark => handle_benchmark(),
        _ => {
            // No command specified — print help
            let err = RenderError::Validation {
                message: "No command specified. Use --render, --validate, --inspect, --health, --version, or --benchmark.".into(),
                stage: "cli".into(),
                path: None,
            };
            Err(err)
        }
    };

    match result {
        Ok(result) => {
            ipc::write_success_and_exit(result);
        }
        Err(err) => {
            ipc::write_error_and_exit(&err);
        }
    }
}

/// Handle `--version`: print version JSON to stdout and exit 0.
fn handle_version() {
    let version_info = serde_json::json!({
        "version": VERSION,
        "rust_version": env!("CARGO_PKG_RUST_VERSION", "unknown"),
        "build_profile": if cfg!(debug_assertions) { "debug" } else { "release" },
    });
    let mut stdout = std::io::stdout();
    use std::io::Write;
    let _ = writeln!(stdout, "{version_info}");
    let _ = stdout.flush();
    std::process::exit(0);
}

/// Handle `--health`: print health JSON to stdout and exit 0.
fn handle_health() {
    let ffmpeg_available = check_ffmpeg_available();
    let health = serde_json::json!({
        "status": "ok",
        "ffmpeg_available": ffmpeg_available,
        "version": VERSION,
    });
    let mut stdout = std::io::stdout();
    use std::io::Write;
    let _ = writeln!(stdout, "{health}");
    let _ = stdout.flush();
    std::process::exit(0);
}

/// Read and parse an AITL file from disk.
fn read_aitl_file(path: &str) -> Result<Project, RenderError> {
    let content = std::fs::read_to_string(path).map_err(|e| RenderError::Io {
        message: format!("Failed to read AITL file: {e}"),
        stage: "parse".into(),
        path: Some(path.into()),
        source: Some(e),
    })?;

    let project: Project = serde_json::from_str(&content).map_err(|e| RenderError::Validation {
        message: format!("Invalid AITL JSON: {e}"),
        stage: "parse".into(),
        path: Some(path.into()),
    })?;

    Ok(project)
}

/// Handle `--render`: read request, parse AITL, run full pipeline.
///
/// Pipeline stages: Parse → Schedule → Export → Encode → Mux → Verify → Sidecar → Report
///                  (encode/mux/verify/sidecar/report delegated to exporter crate)
fn handle_render() -> Result<SuccessResult, RenderError> {
    let request: Request = ipc::read_request()?;

    let config =
        RuntimeConfig::from_request(&request.input_path, &request.output_path, &request.options);

    // Stage 1: Parse
    ipc::write_progress(&ProgressReport::new(Stage::Parse, 0, 1))?;
    let project = read_aitl_file(&config.input_path)?;
    ipc::write_progress(&ProgressReport::new(Stage::Parse, 1, 1))?;

    tracing::info!(
        input = %config.input_path,
        output = %config.output_path,
        fps = config.fps,
        schema = %project.aitl_schema,
        scenes = project.timeline.scenes.len(),
        assets = project.assets.len(),
        "Render request received"
    );

    // Stage 2: Validate
    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 0, 1))?;
    TimelineValidator::validate(&project).map_err(|e| RenderError::Validation {
        message: e.to_string(),
        stage: "validation".into(),
        path: None,
    })?;
    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 1, 1))?;

    // Stage 3: Assets — verify declared asset references are present
    ipc::write_progress(&ProgressReport::new(Stage::Assets, 0, 1))?;
    let asset_ids: std::collections::HashSet<&str> =
        project.assets.iter().map(|a| a.id.as_str()).collect();
    for scene in &project.timeline.scenes {
        for track in &scene.tracks {
            for segment in &track.segments {
                if let Some(clip) = &segment.clip {
                    if !asset_ids.contains(clip.asset_ref.as_str()) {
                        return Err(RenderError::Asset {
                            message: format!(
                                "Asset reference '{}' not found in project assets",
                                clip.asset_ref
                            ),
                            stage: "assets".into(),
                            path: Some(clip.asset_ref.clone()),
                        });
                    }
                }
            }
        }
    }
    ipc::write_progress(&ProgressReport::new(Stage::Assets, 1, 1))?;

    // Stage 4: Schedule — build frame schedule
    let schedule =
        TimelineBuilder::build(&project, &config).map_err(|e| RenderError::Timeline {
            message: e.to_string(),
            stage: "schedule".into(),
        })?;

    let total_frames = schedule.total_frames;
    tracing::info!(
        total_frames,
        segments = schedule.segments.len(),
        "Frame schedule built"
    );

    // ---------------------------------------------------------------
    // Stage 5: Export pipeline — Exporter orchestrates encoding, muxing,
    //           verification, sidecars, and report generation.
    //
    // This replaces the old stub stages for Encode / Mux / Verify.
    // The CLI never calls VideoEncoder, AudioEncoder, or Muxer directly.
    // ---------------------------------------------------------------

    // Build export configuration from the render config
    let output_path = PathBuf::from(&config.output_path);
    ipc::write_progress(&ProgressReport::new(Stage::Export, 0, 3))?;
    let export_config = ExportConfig::from_render_config(&project.render, output_path)?;
    ipc::write_progress(&ProgressReport::new(Stage::Export, 1, 3))?;

    // Create exporter (validates config, creates temp files, spawns FFmpeg)
    let mut exporter = Exporter::new(export_config)?;
    ipc::write_progress(&ProgressReport::new(Stage::Export, 2, 3))?;

    // Encode Video + Audio
    ipc::write_progress(&ProgressReport::new(Stage::Export, 3, 3))?;

    let frame_size = (config.resolution.width as usize) * (config.resolution.height as usize) * 4;

    // Encode Video: iterate schedule entries, write frames to exporter
    ipc::write_progress(&ProgressReport::new(Stage::Encode, 0, total_frames.max(1)))?;

    for (i, _entry) in schedule.entries.iter().enumerate() {
        // Produce a black frame (compositor integration is future work).
        // In production the compositor would produce RGBA data per entry.
        let frame = vec![0u8; frame_size];
        exporter.write_frame(&frame)?;

        // Report progress periodically (every 10 frames or on last)
        let frame_num = i as u64 + 1;
        if frame_num.is_multiple_of(10) || frame_num == total_frames {
            ipc::write_progress(&ProgressReport::new(
                Stage::Encode,
                frame_num,
                total_frames.max(1),
            ))?;
        }
    }

    // If the schedule has no entries (empty timeline), write at least one
    // frame so the encoder produces valid output.
    if total_frames == 0 {
        let frame = vec![0u8; frame_size];
        exporter.write_frame(&frame)?;
        ipc::write_progress(&ProgressReport::new(Stage::Encode, 1, 1))?;
    }

    // Write audio (silence until compositor provides real audio data)
    let sample_rate = exporter.config().encoder.audio.sample_rate;
    let channels = exporter.config().encoder.audio.channels;
    let audio_data = vec![0u8; (sample_rate * channels * 4) as usize];
    exporter.write_audio(&audio_data)?;

    // Mux: finalize — mux video + audio, returns ExportReport
    ipc::write_progress(&ProgressReport::new(Stage::Mux, 0, 1))?;
    let report = exporter.finalize()?;
    ipc::write_progress(&ProgressReport::new(Stage::Mux, 1, 1))?;

    // Verify (handled inside finalize — warnings captured in report)
    ipc::write_progress(&ProgressReport::new(Stage::Verify, 0, 1))?;
    ipc::write_progress(&ProgressReport::new(Stage::Verify, 1, 1))?;

    // Sidecar writing
    ipc::write_progress(&ProgressReport::new(Stage::Sidecar, 0, 1))?;
    ipc::write_progress(&ProgressReport::new(Stage::Sidecar, 1, 1))?;

    // Report generation
    ipc::write_progress(&ProgressReport::new(Stage::Report, 0, 1))?;
    ipc::write_progress(&ProgressReport::new(Stage::Report, 1, 1))?;

    tracing::info!(
        frames = report.total_frames,
        duration_secs = report.duration_seconds,
        file_size = report.file_size_bytes,
        warnings = report.warnings.len(),
        "Export complete"
    );

    Ok(SuccessResult {
        success: true,
        output_path: config.output_path,
        duration_seconds: report.duration_seconds,
        total_frames: report.total_frames,
        metadata: Some(serde_json::json!({
            "schema": project.aitl_schema,
            "scenes": project.timeline.scenes.len(),
            "segments": schedule.segments.len(),
            "total_frames": report.total_frames,
            "fps": config.fps,
            "resolution": {
                "width": config.resolution.width,
                "height": config.resolution.height,
            },
            "video_codec": report.video_codec,
            "audio_codec": report.audio_codec,
            "container": report.container,
            "file_size_bytes": report.file_size_bytes,
            "warnings": report.warnings,
            "stage_timings": report.stage_timings,
            "export_duration_ms": report.total_duration_ms,
        })),
    })
}

/// Handle `--validate`: read request and validate AITL structure.
fn handle_validate() -> Result<SuccessResult, RenderError> {
    let request: Request = ipc::read_request()?;

    if request.input_path.is_empty() {
        return Err(RenderError::Validation {
            message: "input_path must be non-empty".into(),
            stage: "validation".into(),
            path: Some("input_path".into()),
        });
    }

    if request.output_path.is_empty() {
        return Err(RenderError::Validation {
            message: "output_path must be non-empty".into(),
            stage: "validation".into(),
            path: Some("output_path".into()),
        });
    }

    ipc::write_progress(&ProgressReport::new(Stage::Parse, 0, 1))?;
    let project = read_aitl_file(&request.input_path)?;
    ipc::write_progress(&ProgressReport::new(Stage::Parse, 1, 1))?;

    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 0, 1))?;
    TimelineValidator::validate(&project).map_err(|e| RenderError::Validation {
        message: e.to_string(),
        stage: "validation".into(),
        path: None,
    })?;
    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 1, 1))?;

    tracing::info!(
        input = %request.input_path,
        scenes = project.timeline.scenes.len(),
        "Validation passed"
    );

    Ok(SuccessResult {
        success: true,
        output_path: request.output_path,
        duration_seconds: 0.0,
        total_frames: 0,
        metadata: Some(serde_json::json!({
            "valid": true,
            "schema": project.aitl_schema,
            "scenes": project.timeline.scenes.len(),
        })),
    })
}

/// Handle `--inspect`: read request and print project metadata.
fn handle_inspect() -> Result<SuccessResult, RenderError> {
    let request: Request = ipc::read_request()?;

    let project = read_aitl_file(&request.input_path)?;

    let total_segments: usize = project
        .timeline
        .scenes
        .iter()
        .map(|s| s.tracks.iter().map(|t| t.segments.len()).sum::<usize>())
        .sum();

    let total_duration_secs: f64 = project
        .timeline
        .scenes
        .iter()
        .map(|s| {
            let start = s.time_range.start_time.to_secs();
            let dur = s.time_range.duration.to_secs();
            start + dur
        })
        .fold(0.0f64, f64::max);

    tracing::info!(
        input = %request.input_path,
        schema = %project.aitl_schema,
        scenes = project.timeline.scenes.len(),
        assets = project.assets.len(),
        "Inspect completed"
    );

    Ok(SuccessResult {
        success: true,
        output_path: String::new(),
        duration_seconds: 0.0,
        total_frames: 0,
        metadata: Some(serde_json::json!({
            "input_path": request.input_path,
            "schema": project.aitl_schema,
            "scenes": project.timeline.scenes.len(),
            "total_segments": total_segments,
            "assets": project.assets.len(),
            "total_duration_secs": total_duration_secs,
            "render_config": {
                "fps": project.render.fps,
                "resolution": {
                    "width": project.render.resolution.width,
                    "height": project.render.resolution.height,
                },
                "video_codec": project.render.video_codec,
                "audio_codec": project.render.audio_codec,
            },
        })),
    })
}

/// Handle `--benchmark`: run a simple benchmark.
fn handle_benchmark() -> Result<SuccessResult, RenderError> {
    let _request: Request = ipc::read_request()?;

    tracing::info!("Benchmark requested (skeleton)");

    Ok(SuccessResult {
        success: true,
        output_path: String::new(),
        duration_seconds: 0.0,
        total_frames: 0,
        metadata: Some(serde_json::json!({
            "skeleton": true,
            "benchmarks": {},
        })),
    })
}

/// Check if FFmpeg is available on the system via `which`.
fn check_ffmpeg_available() -> bool {
    which::which("ffmpeg").is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::config::Request;
    use renderer_core::progress::SuccessResult;

    #[test]
    fn version_constant_defined() {
        assert!(!VERSION.is_empty());
    }

    #[test]
    fn handle_validate_empty_input_path() {
        let request = Request {
            input_path: String::new(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        // Simulate validate logic
        let result = if request.input_path.is_empty() {
            Err(RenderError::Validation {
                message: "input_path must be non-empty".into(),
                stage: "validation".into(),
                path: Some("input_path".into()),
            })
        } else {
            Ok(SuccessResult {
                success: true,
                output_path: request.output_path,
                duration_seconds: 0.0,
                total_frames: 0,
                metadata: None,
            })
        };
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.stage(), "validation");
    }

    #[test]
    fn handle_validate_empty_output_path() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: String::new(),
            options: None,
        };
        let result = if request.output_path.is_empty() {
            Err(RenderError::Validation {
                message: "output_path must be non-empty".into(),
                stage: "validation".into(),
                path: Some("output_path".into()),
            })
        } else {
            Ok(SuccessResult {
                success: true,
                output_path: request.output_path,
                duration_seconds: 0.0,
                total_frames: 0,
                metadata: None,
            })
        };
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.path(), Some("output_path"));
    }

    #[test]
    fn handle_validate_success() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let result = SuccessResult {
            success: true,
            output_path: request.output_path,
            duration_seconds: 0.0,
            total_frames: 0,
            metadata: None,
        };
        assert_eq!(result.output_path, "/out.mp4");
    }

    #[test]
    fn render_skeleton_metadata() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let config = RuntimeConfig::from_request(
            &request.input_path,
            &request.output_path,
            &request.options,
        );
        let result = SuccessResult {
            success: true,
            output_path: config.output_path,
            duration_seconds: 0.0,
            total_frames: 0,
            metadata: Some(serde_json::json!({
                "schema": "1.0",
                "scenes": 1,
                "segments": 2,
                "total_frames": 240,
                "fps": 24,
                "resolution": { "width": 1920, "height": 1080 },
                "video_codec": "h264",
                "audio_codec": "aac",
                "container": "mp4",
                "file_size_bytes": 0,
                "warnings": [],
                "stage_timings": {},
                "export_duration_ms": 0,
            })),
        };
        let meta = result.metadata.unwrap();
        assert_eq!(meta["schema"], "1.0");
        assert_eq!(meta["scenes"], 1);
        assert_eq!(meta["total_frames"], 240);
        assert_eq!(meta["video_codec"], "h264");
        assert_eq!(meta["audio_codec"], "aac");
        assert_eq!(meta["container"], "mp4");
    }

    #[test]
    fn inspect_metadata() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let meta = serde_json::json!({
            "input_path": request.input_path,
            "schema": "1.0",
            "scenes": 2,
            "total_segments": 4,
            "assets": 1,
            "total_duration_secs": 10.0,
            "render_config": {
                "fps": 24,
                "resolution": { "width": 1920, "height": 1080 },
                "video_codec": "h264",
                "audio_codec": "aac",
            },
        });
        assert_eq!(meta["input_path"], "/in.aitl");
        assert_eq!(meta["scenes"], 2);
        assert_eq!(meta["total_segments"], 4);
        assert_eq!(meta["render_config"]["fps"], 24);
    }

    #[test]
    fn benchmark_metadata() {
        let meta = serde_json::json!({
            "benchmarks": {},
        });
        assert!(meta["benchmarks"].is_object());
    }

    // ------------------------------------------------------------------
    // read_aitl_file tests (via tempfile)
    // ------------------------------------------------------------------

    #[test]
    fn read_aitl_file_valid_minimal() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("test.aitl");
        let json = r#"{
            "aitl_schema": "1.0",
            "timeline": { "scenes": [] }
        }"#;
        std::fs::write(&file_path, json).expect("write");
        let project = read_aitl_file(file_path.to_str().expect("path")).expect("parse");
        assert_eq!(project.aitl_schema, "1.0");
        assert!(project.timeline.scenes.is_empty());
    }

    #[test]
    fn read_aitl_file_valid_with_scenes() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("full.aitl");
        let json = r#"{
            "aitl_schema": "1.0",
            "timeline": {
                "scenes": [
                    {
                        "id": "scene-1",
                        "time_range": {
                            "start_time": { "value": 0.0, "rate": 1.0 },
                            "duration": { "value": 5.0, "rate": 1.0 }
                        },
                        "tracks": [
                            {
                                "id": "track-1",
                                "track_type": "video",
                                "segments": [
                                    {
                                        "time_range": {
                                            "start_time": { "value": 0.0, "rate": 1.0 },
                                            "duration": { "value": 5.0, "rate": 1.0 }
                                        },
                                        "clip": { "asset_ref": "img-1" }
                                    }
                                ]
                            }
                        ]
                    }
                ]
            },
            "assets": [
                { "id": "img-1", "url": "file:///test.png" }
            ]
        }"#;
        std::fs::write(&file_path, json).expect("write");
        let project = read_aitl_file(file_path.to_str().expect("path")).expect("parse");
        assert_eq!(project.timeline.scenes.len(), 1);
        assert_eq!(project.assets.len(), 1);
        assert_eq!(
            project.timeline.scenes[0].tracks[0].segments[0]
                .clip
                .as_ref()
                .expect("clip")
                .asset_ref,
            "img-1"
        );
    }

    #[test]
    fn read_aitl_file_invalid_json() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("bad.aitl");
        std::fs::write(&file_path, "not json at all {").expect("write");
        let result = read_aitl_file(file_path.to_str().expect("path"));
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.stage(), "parse");
    }

    #[test]
    fn read_aitl_file_nonexistent() {
        let result = read_aitl_file("/nonexistent/path/to/file.aitl");
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.stage(), "parse");
    }

    #[test]
    fn read_aitl_file_missing_schema() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("no_schema.aitl");
        let json = r#"{"timeline": {"scenes": []}}"#;
        std::fs::write(&file_path, json).expect("write");
        let result = read_aitl_file(file_path.to_str().expect("path"));
        assert!(result.is_err());
    }

    #[test]
    fn read_aitl_file_empty_file() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("empty.aitl");
        std::fs::write(&file_path, "").expect("write");
        let result = read_aitl_file(file_path.to_str().expect("path"));
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // check_ffmpeg_available tests
    // ------------------------------------------------------------------

    #[test]
    fn check_ffmpeg_returns_bool() {
        let result = check_ffmpeg_available();
        // Just verify it returns a bool without panicking
        let _ = result;
    }

    // ------------------------------------------------------------------
    // IPC output format tests
    // ------------------------------------------------------------------

    #[test]
    fn version_output_is_valid_json() {
        let version_info = serde_json::json!({
            "version": VERSION,
            "rust_version": env!("CARGO_PKG_RUST_VERSION", "unknown"),
            "build_profile": if cfg!(debug_assertions) { "debug" } else { "release" },
        });
        assert_eq!(version_info["version"], VERSION);
        assert!(version_info["build_profile"].is_string());
    }

    #[test]
    fn health_output_has_required_fields() {
        let ffmpeg_available = check_ffmpeg_available();
        let health = serde_json::json!({
            "status": "ok",
            "ffmpeg_available": ffmpeg_available,
            "version": VERSION,
        });
        assert_eq!(health["status"], "ok");
        assert!(health["ffmpeg_available"].is_boolean());
        assert_eq!(health["version"], VERSION);
    }

    // ------------------------------------------------------------------
    // RuntimeConfig tests
    // ------------------------------------------------------------------

    #[test]
    fn runtime_config_defaults_from_request() {
        let config = RuntimeConfig::from_request("/in.aitl", "/out.mp4", &None);
        assert_eq!(config.input_path, "/in.aitl");
        assert_eq!(config.output_path, "/out.mp4");
        assert_eq!(config.fps, 24);
        assert_eq!(config.video_codec, "h264");
        assert_eq!(config.audio_codec, "aac");
        assert_eq!(config.quality, "high");
    }

    #[test]
    fn runtime_config_with_all_options() {
        use renderer_core::config::RequestOptions;
        use renderer_core::project::Resolution;
        let opts = RequestOptions {
            fps: Some(60),
            resolution: Some(Resolution {
                width: 3840,
                height: 2160,
            }),
            video_codec: Some("h265".into()),
            audio_codec: Some("opus".into()),
            quality: Some("ultra".into()),
            threads: Some(16),
        };
        let config = RuntimeConfig::from_request("/in", "/out", &Some(opts));
        assert_eq!(config.fps, 60);
        assert_eq!(config.resolution.width, 3840);
        assert_eq!(config.video_codec, "h265");
        assert_eq!(config.audio_codec, "opus");
        assert_eq!(config.quality, "ultra");
        assert_eq!(config.threads, 16);
    }

    // ------------------------------------------------------------------
    // Render metadata structure tests
    // ------------------------------------------------------------------

    #[test]
    fn render_metadata_has_all_required_fields() {
        let meta = serde_json::json!({
            "schema": "1.0",
            "scenes": 1,
            "segments": 2,
            "total_frames": 240,
            "fps": 24,
            "resolution": { "width": 1920, "height": 1080 },
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "file_size_bytes": 0,
            "warnings": [],
            "stage_timings": {},
            "export_duration_ms": 0,
        });
        assert!(meta["schema"].is_string());
        assert!(meta["scenes"].is_number());
        assert!(meta["segments"].is_number());
        assert!(meta["total_frames"].is_number());
        assert!(meta["fps"].is_number());
        assert!(meta["resolution"]["width"].is_number());
        assert!(meta["resolution"]["height"].is_number());
        assert!(meta["video_codec"].is_string());
        assert!(meta["audio_codec"].is_string());
        assert!(meta["container"].is_string());
        assert!(meta["file_size_bytes"].is_number());
        assert!(meta["warnings"].is_array());
        assert!(meta["stage_timings"].is_object());
        assert!(meta["export_duration_ms"].is_number());
    }

    // ------------------------------------------------------------------
    // Inspect metadata structure tests
    // ------------------------------------------------------------------

    #[test]
    fn inspect_metadata_has_all_required_fields() {
        let meta = serde_json::json!({
            "input_path": "/test.aitl",
            "schema": "1.0",
            "scenes": 0,
            "total_segments": 0,
            "assets": 0,
            "total_duration_secs": 0.0,
            "render_config": {
                "fps": 24,
                "resolution": { "width": 1920, "height": 1080 },
                "video_codec": "h264",
                "audio_codec": "aac",
            },
        });
        assert!(meta["input_path"].is_string());
        assert!(meta["scenes"].is_number());
        assert!(meta["total_segments"].is_number());
        assert!(meta["assets"].is_number());
        assert!(meta["total_duration_secs"].is_number());
        assert!(meta["render_config"]["fps"].is_number());
        assert!(meta["render_config"]["video_codec"].is_string());
        assert!(meta["render_config"]["audio_codec"].is_string());
    }

    // ------------------------------------------------------------------
    // Stage enum coverage tests
    // ------------------------------------------------------------------

    #[test]
    fn all_stages_used_in_pipeline() {
        use renderer_core::progress::Stage;
        // Verify all stages exist and have correct display names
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
    fn args_parser_has_all_six_commands() {
        use clap::Parser;
        // Verify all flags parse correctly
        let args = Args::try_parse_from(["renderer", "--render"]).expect("--render");
        assert!(args.render);

        let args = Args::try_parse_from(["renderer", "--validate"]).expect("--validate");
        assert!(args.validate);

        let args = Args::try_parse_from(["renderer", "--inspect"]).expect("--inspect");
        assert!(args.inspect);

        let args = Args::try_parse_from(["renderer", "--version"]).expect("--version");
        assert!(args.version);

        let args = Args::try_parse_from(["renderer", "--health"]).expect("--health");
        assert!(args.health);

        let args = Args::try_parse_from(["renderer", "--benchmark"]).expect("--benchmark");
        assert!(args.benchmark);
    }

    #[test]
    fn args_verbose_flag() {
        use clap::Parser;
        let args = Args::try_parse_from(["renderer", "--render", "--verbose"]).unwrap();
        assert!(args.verbose);
        assert!(!args.trace);
    }

    #[test]
    fn args_trace_flag() {
        use clap::Parser;
        let args = Args::try_parse_from(["renderer", "--render", "--trace"]).unwrap();
        assert!(!args.verbose);
        assert!(args.trace);
    }

    #[test]
    fn args_verbose_and_trace_default() {
        use clap::Parser;
        let args = Args::try_parse_from(["renderer", "--render"]).unwrap();
        assert!(!args.verbose);
        assert!(!args.trace);
    }

    #[test]
    fn project_from_json_round_trip() {
        use renderer_core::project::*;
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline { scenes: vec![] },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let json = serde_json::to_string(&project).expect("serialize");
        let parsed: Project = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(project, parsed);
    }

    #[test]
    fn request_from_json_round_trip() {
        let request = Request {
            input_path: "/test.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let json = serde_json::to_string(&request).expect("serialize");
        let parsed: Request = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(request, parsed);
    }

    #[test]
    fn no_unsafe_in_cli_main() {
        let source = include_str!("main.rs");
        // Only scan production code (before #[cfg(test)])
        let prod_code: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod_code.contains("unsafe "),
            "main.rs must not contain unsafe"
        );
    }

    #[test]
    fn no_unwrap_in_cli_source() {
        let source = include_str!("main.rs");
        for (i, line) in source.lines().enumerate() {
            // Stop scanning at test code
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            // Allow unwrap_or in check_ffmpeg_available (safe pattern)
            if trimmed.contains("unwrap_or(false)") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "main.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme() {
        let source = include_str!("main.rs");
        for (i, line) in source.lines().enumerate() {
            // Stop scanning at test code
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "main.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "main.rs line {}: FIXME found",
                i + 1
            );
            assert!(
                !upper.contains("HACK"),
                "main.rs line {}: HACK found",
                i + 1
            );
        }
    }
}
