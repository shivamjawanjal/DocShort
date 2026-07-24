//! Integration tests for the DocShort renderer pipeline.
//!
//! These tests exercise the full pipeline across crates:
//! renderer-core → renderer-timeline → renderer-cli orchestration.
//!
//! Run with: cargo test --workspace --test pipeline_integration

use renderer_core::config::{Request, RequestOptions, RuntimeConfig};
use renderer_core::error::RenderError;
use renderer_core::progress::{ProgressReport, Stage, SuccessResult};
use renderer_core::project::{
    Asset, Caption, CaptionStyle, Clip, Project, RationalTime, RenderConfig, Resolution, Scene,
    Segment, TimeRange, Timeline, Track, WordTiming,
};
use renderer_timeline::builder::{TimelineBuilder, TimelineError, TimelineValidator};

// ------------------------------------------------------------------
// Helper: build a minimal valid project
// ------------------------------------------------------------------

fn minimal_project() -> Project {
    Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline { scenes: vec![] },
        assets: vec![],
        render: RenderConfig::default(),
    }
}

fn single_scene_project(duration_secs: f64) -> Project {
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
                        value: duration_secs,
                        rate: 1.0,
                    },
                },
                tracks: vec![],
            }],
        },
        assets: vec![],
        render: RenderConfig::default(),
    }
}

fn project_with_video_segment(duration_secs: f64) -> Project {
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
                        value: duration_secs,
                        rate: 1.0,
                    },
                },
                tracks: vec![Track {
                    id: "track-1".into(),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: vec![Segment {
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: duration_secs,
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
            url: "file:///test.png".into(),
            asset_type: Some("image".into()),
        }],
        render: RenderConfig::default(),
    }
}

fn default_config() -> RuntimeConfig {
    RuntimeConfig {
        input_path: "test.aitl".into(),
        output_path: "out.mp4".into(),
        fps: 24,
        resolution: Resolution::default(),
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "high".into(),
        threads: 0,
    }
}

// ------------------------------------------------------------------
// Full pipeline: parse → validate → schedule
// ------------------------------------------------------------------

#[test]
fn pipeline_empty_project() {
    let project = minimal_project();
    let config = default_config();

    // Validate
    TimelineValidator::validate(&project).expect("validation");

    // Build schedule
    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert_eq!(schedule.total_frames, 0);
    assert!(schedule.entries.is_empty());
}

#[test]
fn pipeline_single_scene_no_tracks() {
    let project = single_scene_project(5.0);
    let config = default_config();

    TimelineValidator::validate(&project).expect("validation");

    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert_eq!(schedule.total_frames, 120); // 5s * 24fps
}

#[test]
fn pipeline_with_video_segment() {
    let project = project_with_video_segment(3.0);
    let config = default_config();

    TimelineValidator::validate(&project).expect("validation");

    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert_eq!(schedule.total_frames, 72); // 3s * 24fps
    assert_eq!(schedule.segments.len(), 1);

    // Verify segment has asset reference
    assert_eq!(schedule.segments[0].asset_ref.as_deref(), Some("img-1"));
}

#[test]
fn pipeline_two_scenes_contiguous() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![
                Scene {
                    id: "scene-a".into(),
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
                    tracks: vec![],
                },
                Scene {
                    id: "scene-b".into(),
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
                    tracks: vec![],
                },
            ],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };
    let config = default_config();

    TimelineValidator::validate(&project).expect("validation");

    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert_eq!(schedule.total_frames, 240); // 10s * 24fps
    assert_eq!(schedule.boundaries.len(), 2);

    // Verify scene IDs in frame entries
    for entry in &schedule.entries[0..120] {
        assert_eq!(entry.scene_id, "scene-a");
    }
    for entry in &schedule.entries[120..240] {
        assert_eq!(entry.scene_id, "scene-b");
    }
}

#[test]
fn pipeline_different_fps() {
    let project = single_scene_project(2.0);
    let mut config = default_config();
    config.fps = 30;

    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert_eq!(schedule.total_frames, 60); // 2s * 30fps
}

#[test]
fn pipeline_deterministic() {
    let project = project_with_video_segment(2.0);
    let config = default_config();

    let s1 = TimelineBuilder::build(&project, &config).expect("build 1");
    let s2 = TimelineBuilder::build(&project, &config).expect("build 2");

    assert_eq!(s1.total_frames, s2.total_frames);
    assert_eq!(s1.segments.len(), s2.segments.len());
    assert_eq!(s1.entries.len(), s2.entries.len());
    assert_eq!(s1.boundaries, s2.boundaries);
}

// ------------------------------------------------------------------
// Validation error cases
// ------------------------------------------------------------------

#[test]
fn pipeline_rejects_overlapping_scenes() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![
                Scene {
                    id: "scene-1".into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: 0.0,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: 10.0,
                            rate: 1.0,
                        },
                    },
                    tracks: vec![],
                },
                Scene {
                    id: "scene-2".into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: 5.0,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: 10.0,
                            rate: 1.0,
                        },
                    },
                    tracks: vec![],
                },
            ],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };

    let result = TimelineValidator::validate(&project);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(err.to_string().contains("overlap"));
}

#[test]
fn pipeline_rejects_non_positive_duration() {
    let mut project = single_scene_project(5.0);
    project.timeline.scenes[0].time_range.duration.value = 0.0;

    let result = TimelineValidator::validate(&project);
    assert!(result.is_err());
}

#[test]
fn pipeline_rejects_negative_start() {
    let mut project = single_scene_project(5.0);
    project.timeline.scenes[0].time_range.start_time.value = -1.0;

    let result = TimelineValidator::validate(&project);
    assert!(result.is_err());
}

#[test]
fn pipeline_rejects_duplicate_scene_ids() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![
                Scene {
                    id: "same-id".into(),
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
                    tracks: vec![],
                },
                Scene {
                    id: "same-id".into(),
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
                    tracks: vec![],
                },
            ],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };

    let result = TimelineValidator::validate(&project);
    assert!(result.is_err());
    assert!(result.unwrap_err().to_string().contains("Duplicate"));
}

// ------------------------------------------------------------------
// IPC protocol tests
// ------------------------------------------------------------------

#[test]
fn ipc_request_round_trip() {
    let request = Request {
        input_path: "/project/test.aitl".into(),
        output_path: "/output/test.mp4".into(),
        options: Some(RequestOptions {
            fps: Some(30),
            resolution: Some(Resolution {
                width: 1280,
                height: 720,
            }),
            video_codec: Some("h265".into()),
            audio_codec: Some("opus".into()),
            quality: Some("medium".into()),
            threads: Some(4),
        }),
    };

    let json = serde_json::to_string(&request).expect("serialize");
    let parsed: Request = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(request, parsed);
}

#[test]
fn ipc_progress_report_format() {
    let report = ProgressReport::new(Stage::Render, 150, 300);
    let json = report.to_json();
    let parsed: serde_json::Value = serde_json::from_str(&json).expect("parse");
    assert_eq!(parsed["stage"], "render");
    assert_eq!(parsed["current"], 150);
    assert_eq!(parsed["total"], 300);
}

#[test]
fn ipc_success_result_serialization() {
    let result = SuccessResult {
        success: true,
        output_path: "/out.mp4".into(),
        duration_seconds: 12.5,
        total_frames: 300,
        metadata: Some(serde_json::json!({"fps": 24})),
    };
    let json = serde_json::to_string(&result).expect("serialize");
    let parsed: SuccessResult = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(result, parsed);
}

#[test]
fn ipc_error_result_serialization() {
    let err = RenderError::Asset {
        message: "not found".into(),
        stage: "assets".into(),
        path: Some("/missing.png".into()),
    };
    assert_eq!(err.stage(), "assets");
    assert_eq!(err.path(), Some("/missing.png"));
    assert_eq!(err.process_exit_code(), 1);
}

#[test]
fn ipc_validation_error_exit_code() {
    let err = RenderError::Validation {
        message: "bad".into(),
        stage: "validation".into(),
        path: None,
    };
    assert_eq!(err.process_exit_code(), 2);
}

#[test]
fn ipc_ffmpeg_error_exit_code() {
    let err = RenderError::Ffmpeg {
        message: "not found".into(),
        stage: "encode".into(),
        exit_code: Some(127),
    };
    assert_eq!(err.process_exit_code(), 3);
}

// ------------------------------------------------------------------
// Project model integration tests
// ------------------------------------------------------------------

#[test]
fn project_full_aitl_round_trip() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![Scene {
                id: "intro".into(),
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 24.0,
                    },
                    duration: RationalTime {
                        value: 120.0,
                        rate: 24.0,
                    },
                },
                tracks: vec![Track {
                    id: "video-track".into(),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: vec![Segment {
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 24.0,
                            },
                            duration: RationalTime {
                                value: 120.0,
                                rate: 24.0,
                            },
                        },
                        clip: Some(Clip {
                            asset_ref: "hero-image".into(),
                            camera_motion: None,
                        }),
                        caption: Some(Caption {
                            text: "Welcome to DocShort".into(),
                            words: Some(vec![
                                WordTiming {
                                    word: "Welcome".into(),
                                    start_time: RationalTime {
                                        value: 0.0,
                                        rate: 24.0,
                                    },
                                    end_time: RationalTime {
                                        value: 24.0,
                                        rate: 24.0,
                                    },
                                },
                                WordTiming {
                                    word: "to".into(),
                                    start_time: RationalTime {
                                        value: 24.0,
                                        rate: 24.0,
                                    },
                                    end_time: RationalTime {
                                        value: 36.0,
                                        rate: 24.0,
                                    },
                                },
                                WordTiming {
                                    word: "DocShort".into(),
                                    start_time: RationalTime {
                                        value: 36.0,
                                        rate: 24.0,
                                    },
                                    end_time: RationalTime {
                                        value: 60.0,
                                        rate: 24.0,
                                    },
                                },
                            ]),
                            style: Some(CaptionStyle {
                                font_path: None,
                                font_size: 48,
                                color: "#FFFFFF".into(),
                                highlight_color: "#FFD700".into(),
                                stroke_color: Some("#000000".into()),
                                stroke_width: Some(2),
                                position: "bottom".into(),
                                margin_bottom: 40,
                                margin_sides: 40,
                            }),
                        }),
                        effects: vec![],
                    }],
                }],
            }],
        },
        assets: vec![Asset {
            id: "hero-image".into(),
            url: "file:///assets/hero.png".into(),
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
    };

    // Serialize and deserialize
    let json = serde_json::to_string_pretty(&project).expect("serialize");
    let parsed: Project = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(project, parsed);

    // Validate
    TimelineValidator::validate(&parsed).expect("validation");

    // Build schedule
    let config = default_config();
    let schedule = TimelineBuilder::build(&parsed, &config).expect("build");

    // 120 frames / 24fps = 5 seconds
    assert_eq!(schedule.total_frames, 120);
    assert_eq!(schedule.segments.len(), 1);
    assert_eq!(
        schedule.segments[0].asset_ref.as_deref(),
        Some("hero-image")
    );
}

// ------------------------------------------------------------------
// RenderError integration tests
// ------------------------------------------------------------------

#[test]
fn error_display_all_variants() {
    let errors: Vec<Box<dyn std::error::Error>> = vec![
        Box::new(RenderError::Validation {
            message: "bad".into(),
            stage: "s".into(),
            path: None,
        }),
        Box::new(RenderError::Asset {
            message: "missing".into(),
            stage: "s".into(),
            path: None,
        }),
        Box::new(RenderError::Timeline {
            message: "bad".into(),
            stage: "s".into(),
        }),
        Box::new(RenderError::Decode {
            message: "corrupt".into(),
            stage: "s".into(),
            path: None,
        }),
        Box::new(RenderError::Encode {
            message: "fail".into(),
            stage: "s".into(),
        }),
        Box::new(RenderError::Ipc {
            message: "broken".into(),
            stage: "s".into(),
        }),
        Box::new(RenderError::Ffmpeg {
            message: "not found".into(),
            stage: "s".into(),
            exit_code: None,
        }),
        Box::new(RenderError::Internal {
            message: "bug".into(),
            stage: "s".into(),
        }),
    ];

    for err in &errors {
        let display = format!("{err}");
        assert!(!display.is_empty());
    }
}

#[test]
fn error_variant_names() {
    let cases: Vec<(RenderError, &str)> = vec![
        (
            RenderError::Validation {
                message: "".into(),
                stage: "".into(),
                path: None,
            },
            "validation",
        ),
        (
            RenderError::Asset {
                message: "".into(),
                stage: "".into(),
                path: None,
            },
            "asset",
        ),
        (
            RenderError::Ipc {
                message: "".into(),
                stage: "".into(),
            },
            "ipc",
        ),
        (
            RenderError::Ffmpeg {
                message: "".into(),
                stage: "".into(),
                exit_code: None,
            },
            "ffmpeg",
        ),
        (
            RenderError::Internal {
                message: "".into(),
                stage: "".into(),
            },
            "internal",
        ),
    ];

    for (err, expected_name) in cases {
        assert_eq!(err.variant_name(), expected_name);
    }
}

// ------------------------------------------------------------------
// Timeline error conversion tests
// ------------------------------------------------------------------

#[test]
fn timeline_error_display() {
    let err = TimelineError::Validation("scene overlap".into());
    assert_eq!(err.to_string(), "Validation error: scene overlap");

    let err = TimelineError::Construction("build failed".into());
    assert_eq!(err.to_string(), "Construction error: build failed");
}

#[test]
fn timeline_error_is_std_error() {
    let err = TimelineError::Validation("test".into());
    let _: &dyn std::error::Error = &err;
}

// ------------------------------------------------------------------
// Multi-track, multi-segment pipeline
// ------------------------------------------------------------------

#[test]
fn pipeline_multi_track_project() {
    let project = Project {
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
                        value: 10.0,
                        rate: 1.0,
                    },
                },
                tracks: vec![
                    Track {
                        id: "bg".into(),
                        track_type: "video".into(),
                        z_order: 0,
                        segments: vec![Segment {
                            time_range: TimeRange {
                                start_time: RationalTime {
                                    value: 0.0,
                                    rate: 1.0,
                                },
                                duration: RationalTime {
                                    value: 10.0,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "bg-img".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    },
                    Track {
                        id: "fg".into(),
                        track_type: "video".into(),
                        z_order: 1,
                        segments: vec![Segment {
                            time_range: TimeRange {
                                start_time: RationalTime {
                                    value: 2.0,
                                    rate: 1.0,
                                },
                                duration: RationalTime {
                                    value: 6.0,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "fg-img".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    },
                ],
            }],
        },
        assets: vec![
            Asset {
                id: "bg-img".into(),
                url: "file:///bg.png".into(),
                asset_type: Some("image".into()),
            },
            Asset {
                id: "fg-img".into(),
                url: "file:///fg.png".into(),
                asset_type: Some("image".into()),
            },
        ],
        render: RenderConfig::default(),
    };

    let config = default_config();
    TimelineValidator::validate(&project).expect("validation");

    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    assert_eq!(schedule.total_frames, 240); // 10s * 24fps

    // Verify that both tracks are in the schedule
    assert!(schedule.tracks.contains_key("bg"));
    assert!(schedule.tracks.contains_key("fg"));

    // First 2 seconds (48 frames): only bg track active
    for entry in &schedule.entries[0..48] {
        assert!(
            entry.tracks.contains_key("bg"),
            "Frame {} should have bg",
            entry.frame_index
        );
        assert!(
            !entry.tracks.contains_key("fg"),
            "Frame {} should not have fg",
            entry.frame_index
        );
    }

    // Seconds 2-8 (frames 48-192): both tracks active
    for entry in &schedule.entries[48..192] {
        assert!(
            entry.tracks.contains_key("bg"),
            "Frame {} should have bg",
            entry.frame_index
        );
        assert!(
            entry.tracks.contains_key("fg"),
            "Frame {} should have fg",
            entry.frame_index
        );
    }
}

// ------------------------------------------------------------------
// Golden / insta snapshot tests
// ------------------------------------------------------------------

#[test]
fn golden_minimal_project_json() {
    let project = minimal_project();
    let json = serde_json::to_string_pretty(&project).expect("serialize");
    insta::assert_snapshot!("golden_minimal_project", json);
}

#[test]
fn golden_single_scene_project_json() {
    let project = single_scene_project(5.0);
    let json = serde_json::to_string_pretty(&project).expect("serialize");
    insta::assert_snapshot!("golden_single_scene_project", json);
}

#[test]
fn golden_video_segment_project_json() {
    let project = project_with_video_segment(3.0);
    let json = serde_json::to_string_pretty(&project).expect("serialize");
    insta::assert_snapshot!("golden_video_segment_project", json);
}

#[test]
fn golden_request_json() {
    let request = Request {
        input_path: "/project/test.aitl".into(),
        output_path: "/output/test.mp4".into(),
        options: Some(RequestOptions {
            fps: Some(30),
            resolution: Some(Resolution {
                width: 1280,
                height: 720,
            }),
            video_codec: Some("h265".into()),
            audio_codec: Some("opus".into()),
            quality: Some("medium".into()),
            threads: Some(4),
        }),
    };
    let json = serde_json::to_string_pretty(&request).expect("serialize");
    insta::assert_snapshot!("golden_request", json);
}

#[test]
fn golden_progress_report_json() {
    let report = ProgressReport::new(Stage::Render, 150, 300);
    let json = report.to_json();
    let pretty: serde_json::Value = serde_json::from_str(&json).expect("parse");
    let formatted = serde_json::to_string_pretty(&pretty).expect("pretty");
    insta::assert_snapshot!("golden_progress_report", formatted);
}

#[test]
fn golden_success_result_json() {
    let result = SuccessResult {
        success: true,
        output_path: "/out/test.mp4".into(),
        duration_seconds: 12.5,
        total_frames: 300,
        metadata: Some(serde_json::json!({
            "milestone": "M2.5",
            "schema": "1.0",
            "scenes": 3,
            "segments": 8,
            "fps": 24,
        })),
    };
    let json = serde_json::to_string_pretty(&result).expect("serialize");
    insta::assert_snapshot!("golden_success_result", json);
}

#[test]
fn golden_schedule_snapshot() {
    let project = project_with_video_segment(2.0);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("build");

    // Snapshot the schedule summary (not all entries, too large)
    let summary = serde_json::json!({
        "total_frames": schedule.total_frames,
        "fps": schedule.fps,
        "segments": schedule.segments.len(),
        "boundaries": schedule.boundaries.len(),
        "tracks": schedule.tracks.keys().collect::<Vec<_>>(),
        "first_entry_scene": schedule.entries.first().map(|e| &e.scene_id),
        "last_entry_scene": schedule.entries.last().map(|e| &e.scene_id),
    });
    let json = serde_json::to_string_pretty(&summary).expect("serialize");
    insta::assert_snapshot!("golden_schedule_snapshot", json);
}
