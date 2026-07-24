//! Integration tests at the workspace level.
//!
//! Tests cross-crate interactions: core types, timeline validation,
//! deterministic serialization, and error propagation.

use renderer_core::config::{Request, RuntimeConfig};
use renderer_core::deterministic::to_deterministic_json;
use renderer_core::error::RenderError;
use renderer_core::progress::{ProgressReport, Stage};
use renderer_core::project::*;
use renderer_timeline::builder::{TimelineBuilder, TimelineValidator};

/// Helper to create a minimal valid project.
fn minimal_project() -> Project {
    Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![Scene {
                id: "scene-1".into(),
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: 5.0,
                        rate: 1.0,
                    },
                },
                tracks: vec![Track {
                    id: "video-1".into(),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: vec![Segment {
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        clip: Some(Clip {
                            asset_ref: "img-1".into(),
                            camera_motion: None,
                        }),
                        caption: None,
                        effects: vec![],
                    }],
                }],
            }],
        },
        assets: vec![Asset {
            id: "img-1".into(),
            url: "/tmp/test.png".into(),
            asset_type: Some("image".into()),
        }],
        render: RenderConfig {
            fps: 24,
            resolution: Resolution {
                width: 1920,
                height: 1080,
            },
            video_codec: "h264".into(),
            audio_codec: "aac".into(),
            quality: "high".into(),
        },
    }
}

// ------------------------------------------------------------------
// Cross-crate: Core + Timeline
// ------------------------------------------------------------------

#[test]
fn integration_project_round_trip() {
    let project = minimal_project();
    let json = serde_json::to_string(&project).expect("serialize");
    let parsed: Project = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.aitl_schema, "1.0");
    assert_eq!(parsed.timeline.scenes.len(), 1);
    assert_eq!(parsed.render.fps, 24);
}

#[test]
fn integration_timeline_validation() {
    let project = minimal_project();
    let result = TimelineValidator::validate(&project);
    assert!(result.is_ok());
}

#[test]
fn integration_timeline_build() {
    let project = minimal_project();
    let config = RuntimeConfig {
        input_path: "/dev/null".into(),
        output_path: "/dev/null".into(),
        fps: 24,
        resolution: renderer_core::project::Resolution {
            width: 1920,
            height: 1080,
        },
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "high".into(),
        threads: 0,
    };
    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert!(schedule.total_frames > 0);
    assert!(!schedule.segments.is_empty());
}

// ------------------------------------------------------------------
// Cross-crate: Core + IPC
// ------------------------------------------------------------------

#[test]
fn integration_request_round_trip() {
    let request = Request {
        input_path: "/tmp/project.aitl.json".into(),
        output_path: "/tmp/output.mp4".into(),
        options: None,
    };
    let json = serde_json::to_string(&request).expect("serialize");
    let parsed: Request = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.input_path, request.input_path);
    assert_eq!(parsed.output_path, request.output_path);
}

#[test]
fn integration_deterministic_json() {
    let project = minimal_project();
    let json1 = to_deterministic_json(&project).expect("deterministic json 1");
    let json2 = to_deterministic_json(&project).expect("deterministic json 2");
    assert_eq!(json1, json2);
    // Verify it's valid JSON
    let _: serde_json::Value = serde_json::from_str(&json1).expect("valid json");
}

#[test]
fn integration_progress_report_json() {
    let report = ProgressReport::new(Stage::Render, 150, 300);
    let json = report.to_json();
    let parsed: serde_json::Value = serde_json::from_str(&json).expect("valid json");
    assert_eq!(parsed["stage"], "render");
    assert_eq!(parsed["current"], 150);
    assert_eq!(parsed["total"], 300);
}

// ------------------------------------------------------------------
// Cross-crate: Error hierarchy
// ------------------------------------------------------------------

#[test]
fn integration_error_display() {
    let errors = vec![
        RenderError::Validation {
            message: "test".into(),
            stage: "validation".into(),
            path: None,
        },
        RenderError::Asset {
            message: "test".into(),
            stage: "asset".into(),
            path: None,
        },
        RenderError::Encode {
            message: "test".into(),
            stage: "encode".into(),
        },
        RenderError::Ffmpeg {
            message: "test".into(),
            stage: "ffmpeg".into(),
            exit_code: Some(1),
        },
    ];
    for err in errors {
        let display = err.to_string();
        assert!(!display.is_empty());
    }
}

// ------------------------------------------------------------------
// Multi-scene timeline
// ------------------------------------------------------------------

#[test]
fn integration_multi_scene_timeline() {
    let mut project = minimal_project();
    project.timeline.scenes.push(Scene {
        id: "scene-2".into(),
        time_range: TimeRange {
            start_time: RationalTime {
                value: 5.0,
                rate: 1.0,
            },
            duration: RationalTime {
                value: 5.0,
                rate: 1.0,
            },
        },
        tracks: vec![Track {
            id: "video-1".into(),
            track_type: "video".into(),
            z_order: 0,
            segments: vec![Segment {
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: 5.0,
                        rate: 1.0,
                    },
                },
                clip: Some(Clip {
                    asset_ref: "img-2".into(),
                    camera_motion: None,
                }),
                caption: None,
                effects: vec![],
            }],
        }],
    });

    let config = RuntimeConfig {
        input_path: "/dev/null".into(),
        output_path: "/dev/null".into(),
        fps: 24,
        resolution: renderer_core::project::Resolution {
            width: 1920,
            height: 1080,
        },
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "high".into(),
        threads: 0,
    };

    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    // 10 seconds * 24 fps = 240 frames
    assert_eq!(schedule.total_frames, 240);
}
