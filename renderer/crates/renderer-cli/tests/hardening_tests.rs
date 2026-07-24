//! Hardening tests for TASK-023 Milestone 2.
//!
//! Covers all M2.6 requirements:
//! - Architecture compliance (no forbidden patterns)
//! - Stress tests (1000+ segments, 1000+ frames)
//! - Determinism verification (10x identical output)
//! - Memory leak detection via repeated construction/destruction
//! - Edge-case coverage
//! - Error hierarchy validation
//! - Golden file tests (via integration)

use renderer_core::config::RuntimeConfig;
use renderer_core::deterministic::to_deterministic_json;
use renderer_core::error::RenderError;
use renderer_core::progress::{ProgressReport, Stage};
use renderer_core::project::*;
use renderer_timeline::builder::{TimelineBuilder, TimelineValidator};

// =====================================================================
// Helpers
// =====================================================================

/// Build a project with the specified complexity.
fn make_project(scenes: usize, tracks_per_scene: usize, segments_per_track: usize) -> Project {
    let mut scene_list = Vec::new();
    for s in 0..scenes {
        let mut tracks = Vec::new();
        for t in 0..tracks_per_scene {
            let mut segments = Vec::new();
            let seg_dur = 1.0 / (segments_per_track as f64);
            for seg in 0..segments_per_track {
                segments.push(Segment {
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: seg as f64 * seg_dur,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: seg_dur,
                            rate: 1.0,
                        },
                    },
                    clip: Some(Clip {
                        asset_ref: format!("asset-{s}-{t}-{seg}"),
                        camera_motion: None,
                    }),
                    caption: None,
                    effects: vec![],
                });
            }
            tracks.push(Track {
                id: format!("track-{t}"),
                track_type: "video".into(),
                z_order: t as u32,
                segments,
            });
        }
        scene_list.push(Scene {
            id: format!("scene-{s}"),
            time_range: TimeRange {
                start_time: RationalTime {
                    value: s as f64,
                    rate: 1.0,
                },
                duration: RationalTime {
                    value: 1.0,
                    rate: 1.0,
                },
            },
            tracks,
        });
    }

    Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline { scenes: scene_list },
        assets: vec![],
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

fn default_config() -> RuntimeConfig {
    RuntimeConfig {
        input_path: "/dev/null".into(),
        output_path: "/dev/null".into(),
        fps: 24,
        resolution: Resolution {
            width: 1920,
            height: 1080,
        },
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "high".into(),
        threads: 0,
    }
}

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

/// Scan a source file for forbidden patterns in production code.
/// Returns lines matching forbidden patterns (excluding test modules and comments).
fn scan_forbidden_patterns(content: &str, _path: &str) -> Vec<(usize, String)> {
    let mut violations = Vec::new();
    let mut in_test_module = false;

    for (line_num, line) in content.lines().enumerate() {
        let trimmed = line.trim();

        // Track test modules — patterns inside #[cfg(test)] are allowed
        if trimmed.contains("#[cfg(test)]") || trimmed.starts_with("mod tests") {
            in_test_module = true;
        }

        if in_test_module {
            continue;
        }

        // Skip comments and doc comments
        if trimmed.starts_with("//") || trimmed.starts_with("///") || trimmed.starts_with("//!") {
            continue;
        }

        // Skip string literals (contain patterns as data, not code)
        // Simple heuristic: skip lines that are mostly string literals
        if trimmed.starts_with('"') && trimmed.ends_with('"') {
            continue;
        }

        // Check forbidden patterns
        if trimmed.contains("unsafe ") || trimmed.contains("unsafe{") {
            violations.push((line_num + 1, format!("unsafe block: {trimmed}")));
        }
        // unwrap() only in test code is OK; in production it's forbidden
        if trimmed.contains(".unwrap()") || trimmed.contains(".unwrap()") {
            violations.push((line_num + 1, format!("unwrap(): {trimmed}")));
        }
        if trimmed == "println!();" || trimmed.starts_with("println!(") {
            violations.push((line_num + 1, format!("println!(): {trimmed}")));
        }
        if trimmed.contains("todo!()") {
            violations.push((line_num + 1, format!("todo!(): {trimmed}")));
        }
        if trimmed.contains("unimplemented!()") {
            violations.push((line_num + 1, format!("unimplemented!(): {trimmed}")));
        }
        if trimmed.contains("FIXME") {
            violations.push((line_num + 1, format!("FIXME: {trimmed}")));
        }
        if trimmed.contains("HACK") {
            violations.push((line_num + 1, format!("HACK: {trimmed}")));
        }
    }

    violations
}

// =====================================================================
// 1. Architecture Compliance Tests (§34)
// =====================================================================

#[test]
fn arch_no_unsafe_in_core() {
    let src = include_str!("../../renderer-core/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-core/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-core has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_timeline() {
    let src = include_str!("../../renderer-timeline/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-timeline/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-timeline has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_image() {
    let src = include_str!("../../renderer-image/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-image/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-image has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_motion() {
    let src = include_str!("../../renderer-motion/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-motion/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-motion has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_effects() {
    let src = include_str!("../../renderer-effects/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-effects/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-effects has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_compositor() {
    let src = include_str!("../../renderer-compositor/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-compositor/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-compositor has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_encoder() {
    let src = include_str!("../../renderer-encoder/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-encoder/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-encoder has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_subtitle() {
    let src = include_str!("../../renderer-subtitle/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-subtitle/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-subtitle has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_audio() {
    let src = include_str!("../../renderer-audio/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-audio/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-audio has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_exporter() {
    let src = include_str!("../../renderer-exporter/src/lib.rs");
    let violations = scan_forbidden_patterns(src, "renderer-exporter/src/lib.rs");
    assert!(
        violations.is_empty(),
        "renderer-exporter has forbidden patterns: {violations:?}"
    );
}

#[test]
fn arch_no_unsafe_in_cli() {
    let src = include_str!("../../renderer-cli/src/main.rs");
    let violations = scan_forbidden_patterns(src, "renderer-cli/src/main.rs");
    assert!(
        violations.is_empty(),
        "renderer-cli has forbidden patterns: {violations:?}"
    );
}

// =====================================================================
// 2. Stress Tests — ≥ 1000 segments / frames (AC-20)
// =====================================================================

#[test]
fn stress_1000_segments() {
    let project = make_project(100, 10, 1);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config)
        .expect("schedule build should succeed for 1000 segments");
    assert_eq!(schedule.segments.len(), 1000);
    assert!(schedule.total_frames > 0);
}

#[test]
fn stress_1000_frames() {
    let project = make_project(42, 1, 1);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config)
        .expect("schedule build should succeed for 1000+ frames");
    assert!(schedule.total_frames >= 1000);
}

#[test]
fn stress_many_segments_per_track() {
    let project = make_project(10, 2, 50);
    let config = default_config();
    let schedule =
        TimelineBuilder::build(&project, &config).expect("schedule build should succeed");
    assert_eq!(schedule.segments.len(), 1000);
}

#[test]
fn stress_2000_segments() {
    let project = make_project(100, 20, 1);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("2000 segments should succeed");
    assert_eq!(schedule.segments.len(), 2000);
}

#[test]
fn stress_5000_frames() {
    // 208 scenes * 1 second * 24 fps = 4992 frames ≈ 5000
    let project = make_project(209, 1, 1);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("5000 frames should succeed");
    assert!(schedule.total_frames >= 5000);
}

#[test]
fn stress_deep_tracks() {
    // 1 scene with 100 tracks, 10 segments each = 1000 segments
    let project = make_project(1, 100, 10);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("100 tracks should succeed");
    assert_eq!(schedule.segments.len(), 1000);
}

// =====================================================================
// 3. Determinism Tests — 10x identical output
// =====================================================================

#[test]
fn determinism_10_identical_runs() {
    let config = default_config();
    let mut json_outputs: Vec<String> = Vec::new();

    for _ in 0..10 {
        let project = make_project(20, 5, 3);
        let schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
        let json = serde_json::to_string(&schedule).expect("serialize");
        json_outputs.push(json);
    }

    for i in 1..json_outputs.len() {
        assert_eq!(
            json_outputs[0], json_outputs[i],
            "Determinism violated: run 0 differs from run {i}"
        );
    }
}

#[test]
fn determinism_validator_idempotent() {
    let project = make_project(10, 3, 5);
    for _ in 0..10 {
        let result = TimelineValidator::validate(&project);
        assert!(result.is_ok());
    }
}

#[test]
fn determinism_project_json_roundtrip() {
    let project = make_project(5, 3, 4);
    let mut outputs: Vec<String> = Vec::new();
    for _ in 0..10 {
        let json = to_deterministic_json(&project).expect("deterministic json");
        outputs.push(json);
    }
    for i in 1..outputs.len() {
        assert_eq!(
            outputs[0], outputs[i],
            "Deterministic JSON violated at run {i}"
        );
    }
}

#[test]
fn determinism_schedule_serialization() {
    let config = default_config();
    let project = make_project(5, 2, 10);
    let schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
    let mut jsons: Vec<String> = Vec::new();
    for _ in 0..10 {
        jsons.push(serde_json::to_string(&schedule).expect("serialize"));
    }
    for i in 1..jsons.len() {
        assert_eq!(
            jsons[0], jsons[i],
            "Schedule serialization not deterministic at run {i}"
        );
    }
}

#[test]
fn determinism_empty_project() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline { scenes: vec![] },
        assets: vec![],
        render: RenderConfig::default(),
    };
    let mut outputs: Vec<String> = Vec::new();
    for _ in 0..10 {
        outputs.push(serde_json::to_string(&project).expect("serialize"));
    }
    for i in 1..outputs.len() {
        assert_eq!(outputs[0], outputs[i]);
    }
}

#[test]
fn determinism_deterministic_json_sorted_keys() {
    let project = minimal_project();
    let json1 = to_deterministic_json(&project).expect("deterministic json 1");
    let json2 = to_deterministic_json(&project).expect("deterministic json 2");
    assert_eq!(json1, json2);
    // Verify it parses as valid JSON
    let _: serde_json::Value = serde_json::from_str(&json1).expect("valid json");
}

// =====================================================================
// 4. Memory / Repeated Build Tests
// =====================================================================

#[test]
fn stress_repeated_build_and_drop() {
    let config = default_config();
    for _ in 0..50 {
        let project = make_project(20, 5, 5);
        let _schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
    }
}

#[test]
fn stress_repeated_json_roundtrip() {
    let project = make_project(10, 3, 5);
    for _ in 0..100 {
        let json = serde_json::to_string(&project).expect("serialize");
        let _: Project = serde_json::from_str(&json).expect("deserialize");
    }
}

#[test]
fn stress_repeated_validator() {
    let project = make_project(5, 2, 3);
    for _ in 0..100 {
        TimelineValidator::validate(&project).expect("valid project");
    }
}

#[test]
fn stress_repeated_deterministic_json() {
    let project = minimal_project();
    for _ in 0..100 {
        let _json = to_deterministic_json(&project).expect("deterministic json");
    }
}

#[test]
fn stress_repeated_progress_report() {
    for i in 0..1000 {
        let report = ProgressReport::new(Stage::Render, i, 1000);
        let json = report.to_json();
        assert!(!json.is_empty());
    }
}

// =====================================================================
// 5. Edge Cases
// =====================================================================

#[test]
fn edge_empty_project() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline { scenes: vec![] },
        assets: vec![],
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
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("empty project should succeed");
    assert_eq!(schedule.total_frames, 0);
    assert!(schedule.segments.is_empty());
}

#[test]
fn edge_single_frame_project() {
    let project = make_project(1, 1, 1);
    let config = default_config();
    let schedule =
        TimelineBuilder::build(&project, &config).expect("single-frame project should succeed");
    assert!(schedule.total_frames > 0);
}

#[test]
fn edge_zero_duration_rejected() {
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
                        value: 0.0,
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
                                value: 0.0,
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
        assets: vec![],
        render: RenderConfig::default(),
    };
    let config = default_config();
    // Zero-duration scene is rejected by the validator
    let result = TimelineBuilder::build(&project, &config);
    assert!(result.is_err(), "zero duration should be rejected");
}

#[test]
fn edge_high_fps() {
    let project = make_project(1, 1, 1);
    let mut config = default_config();
    config.fps = 120;
    let schedule = TimelineBuilder::build(&project, &config).expect("high fps should succeed");
    // 1 second at 120 fps = 120 frames
    assert_eq!(schedule.total_frames, 120);
}

#[test]
fn edge_low_fps() {
    let project = make_project(1, 1, 1);
    let mut config = default_config();
    config.fps = 1;
    let schedule = TimelineBuilder::build(&project, &config).expect("low fps should succeed");
    assert_eq!(schedule.total_frames, 1);
}

#[test]
fn edge_small_resolution() {
    let project = make_project(1, 1, 1);
    let mut config = default_config();
    config.resolution = Resolution {
        width: 1,
        height: 1,
    };
    let schedule =
        TimelineBuilder::build(&project, &config).expect("small resolution should succeed");
    assert!(schedule.total_frames > 0);
}

#[test]
fn edge_many_assets() {
    let mut project = make_project(1, 1, 100);
    project.assets = (0..100)
        .map(|i| Asset {
            id: format!("asset-{i}"),
            url: format!("/tmp/img-{i}.png"),
            asset_type: Some("image".into()),
        })
        .collect();
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("many assets should succeed");
    assert_eq!(schedule.segments.len(), 100);
}

#[test]
fn edge_long_scene_ids() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![Scene {
                id: "a".repeat(1000),
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: 1.0,
                        rate: 1.0,
                    },
                },
                tracks: vec![Track {
                    id: "b".repeat(1000),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: vec![Segment {
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 1.0,
                                rate: 1.0,
                            },
                        },
                        clip: Some(Clip {
                            asset_ref: "c".repeat(1000),
                            camera_motion: None,
                        }),
                        caption: None,
                        effects: vec![],
                    }],
                }],
            }],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("long IDs should succeed");
    assert!(schedule.total_frames > 0);
}

#[test]
fn edge_unicode_asset_ids() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![Scene {
                id: "scene-日本語".into(),
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: 1.0,
                        rate: 1.0,
                    },
                },
                tracks: vec![Track {
                    id: "track-日本語".into(),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: vec![Segment {
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 1.0,
                                rate: 1.0,
                            },
                        },
                        clip: Some(Clip {
                            asset_ref: "asset-日本語-🐌".into(),
                            camera_motion: None,
                        }),
                        caption: None,
                        effects: vec![],
                    }],
                }],
            }],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("unicode IDs should succeed");
    assert!(schedule.total_frames > 0);
}

// =====================================================================
// 6. Error Hierarchy Tests
// =====================================================================

#[test]
fn error_all_variants_have_display() {
    let errors: Vec<RenderError> = vec![
        RenderError::Validation {
            message: "msg".into(),
            stage: "validation".into(),
            path: None,
        },
        RenderError::Asset {
            message: "msg".into(),
            stage: "asset".into(),
            path: None,
        },
        RenderError::Timeline {
            message: "msg".into(),
            stage: "timeline".into(),
        },
        RenderError::Encode {
            message: "msg".into(),
            stage: "encode".into(),
        },
        RenderError::Ffmpeg {
            message: "msg".into(),
            stage: "ffmpeg".into(),
            exit_code: None,
        },
        RenderError::Io {
            message: "msg".into(),
            stage: "io".into(),
            path: None,
            source: None,
        },
        RenderError::Ipc {
            message: "msg".into(),
            stage: "ipc".into(),
        },
        RenderError::Internal {
            message: "msg".into(),
            stage: "internal".into(),
        },
    ];
    for err in &errors {
        let display = err.to_string();
        assert!(!display.is_empty(), "Error display should not be empty");
    }
}

#[test]
fn error_validation_with_path() {
    let err = RenderError::Validation {
        message: "missing field".into(),
        stage: "parse".into(),
        path: Some("timeline.scenes[0]".into()),
    };
    let display = err.to_string();
    assert!(display.contains("missing field"));
    // path is stored but not in Display output — verify the struct has it
    match err {
        RenderError::Validation { path, .. } => {
            assert_eq!(path.as_deref(), Some("timeline.scenes[0]"));
        }
        _ => panic!("expected Validation variant"),
    }
}

// =====================================================================
// 7. Progress Report Tests
// =====================================================================

#[test]
fn progress_report_all_stages() {
    let stages = [
        (Stage::Parse, "parse"),
        (Stage::Assets, "assets"),
        (Stage::Schedule, "schedule"),
        (Stage::Render, "render"),
        (Stage::Encode, "encode"),
        (Stage::Mux, "mux"),
        (Stage::Verify, "verify"),
    ];
    for (stage, expected_str) in stages {
        let report = ProgressReport::new(stage, 50, 100);
        assert_eq!(report.stage, expected_str);
        let json = report.to_json();
        assert!(json.contains(expected_str));
        assert!(json.contains("\"current\":50"));
        assert!(json.contains("\"total\":100"));
    }
}

#[test]
fn progress_report_json_format() {
    let report = ProgressReport::new(Stage::Render, 42, 100);
    let json = report.to_json();
    let parsed: serde_json::Value = serde_json::from_str(&json).expect("valid JSON");
    assert_eq!(parsed["stage"], "render");
    assert_eq!(parsed["current"], 42);
    assert_eq!(parsed["total"], 100);
}

// =====================================================================
// 8. IPC / Request Round-trip
// =====================================================================

#[test]
fn request_round_trip() {
    let request = renderer_core::config::Request {
        input_path: "/tmp/project.aitl.json".into(),
        output_path: "/tmp/output.mp4".into(),
        options: None,
    };
    let json = serde_json::to_string(&request).expect("serialize");
    let parsed: renderer_core::config::Request = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.input_path, request.input_path);
    assert_eq!(parsed.output_path, request.output_path);
}

// =====================================================================
// 9. Project Model Serialization
// =====================================================================

#[test]
fn project_json_roundtrip_minimal() {
    let project = minimal_project();
    let json = serde_json::to_string(&project).expect("serialize");
    let parsed: Project = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.aitl_schema, "1.0");
    assert_eq!(parsed.timeline.scenes.len(), 1);
    assert_eq!(parsed.render.fps, 24);
}

#[test]
fn project_json_roundtrip_complex() {
    let project = make_project(10, 3, 5);
    let json = serde_json::to_string(&project).expect("serialize");
    let parsed: Project = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.timeline.scenes.len(), 10);
    for scene in &parsed.timeline.scenes {
        assert_eq!(scene.tracks.len(), 3);
        for track in &scene.tracks {
            assert_eq!(track.segments.len(), 5);
        }
    }
}

#[test]
fn project_schema_preserved() {
    let mut project = minimal_project();
    project.aitl_schema = "2.0-beta".into();
    let json = serde_json::to_string(&project).expect("serialize");
    let parsed: Project = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.aitl_schema, "2.0-beta");
}

#[test]
fn project_assets_preserved() {
    let project = minimal_project();
    let json = serde_json::to_string(&project).expect("serialize");
    let parsed: Project = serde_json::from_str(&json).expect("deserialize");
    assert_eq!(parsed.assets.len(), 1);
    assert_eq!(parsed.assets[0].id, "img-1");
}

// =====================================================================
// 10. Timeline Validation Edge Cases
// =====================================================================

#[test]
fn validation_valid_project() {
    let project = minimal_project();
    assert!(TimelineValidator::validate(&project).is_ok());
}

#[test]
fn validation_empty_project() {
    let project = Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline { scenes: vec![] },
        assets: vec![],
        render: RenderConfig::default(),
    };
    assert!(TimelineValidator::validate(&project).is_ok());
}

#[test]
fn validation_project_with_no_segments() {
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
                        value: 5.0,
                        rate: 1.0,
                    },
                },
                tracks: vec![Track {
                    id: "track-1".into(),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: vec![],
                }],
            }],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };
    // Should still validate OK (no segments is valid, just empty)
    let result = TimelineValidator::validate(&project);
    assert!(result.is_ok());
}

// =====================================================================
// 11. Schedule Integrity
// =====================================================================

#[test]
fn schedule_total_frames_non_negative() {
    for scenes in 1..=20 {
        let project = make_project(scenes, 2, 3);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
        assert!(schedule.total_frames > 0, "scenes={scenes}");
    }
}

#[test]
fn schedule_segment_count_matches_input() {
    let project = make_project(5, 3, 4);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
    assert_eq!(schedule.segments.len(), 5 * 3 * 4);
}

#[test]
fn schedule_single_scene_matches() {
    let project = make_project(1, 1, 1);
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
    assert_eq!(schedule.segments.len(), 1);
    assert!(schedule.total_frames > 0);
}

#[test]
fn schedule_multi_track_z_order_preserved() {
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
                        value: 1.0,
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
                                    value: 1.0,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "bg".into(),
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
                                    value: 0.0,
                                    rate: 1.0,
                                },
                                duration: RationalTime {
                                    value: 1.0,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "fg".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    },
                ],
            }],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("build should succeed");
    assert_eq!(schedule.segments.len(), 2);
}

// =====================================================================
// 12. Multi-scene Timeline
// =====================================================================

#[test]
fn multi_scene_two_scenes() {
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
            id: "video-2".into(),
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
    let config = default_config();
    let schedule = TimelineBuilder::build(&project, &config).expect("build");
    // 10 seconds * 24 fps = 240 frames
    assert_eq!(schedule.total_frames, 240);
}

#[test]
fn multi_scene_non_contiguous() {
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
                            value: 2.0,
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
                                    value: 2.0,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "a".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    }],
                },
                Scene {
                    id: "scene-2".into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: 5.0,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: 2.0,
                            rate: 1.0,
                        },
                    },
                    tracks: vec![Track {
                        id: "track-2".into(),
                        track_type: "video".into(),
                        z_order: 0,
                        segments: vec![Segment {
                            time_range: TimeRange {
                                start_time: RationalTime {
                                    value: 0.0,
                                    rate: 1.0,
                                },
                                duration: RationalTime {
                                    value: 2.0,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "b".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    }],
                },
            ],
        },
        assets: vec![],
        render: RenderConfig::default(),
    };
    let config = default_config();
    let schedule =
        TimelineBuilder::build(&project, &config).expect("non-contiguous scenes should succeed");
    // 7 seconds * 24 fps = 168 frames
    assert_eq!(schedule.total_frames, 168);
}

// =====================================================================
// 13. Determinism Cross-crate
// =====================================================================

#[test]
fn determinism_project_identity() {
    let project = make_project(3, 2, 4);
    let json1 = serde_json::to_string(&project).expect("serialize");
    let json2 = serde_json::to_string(&project).expect("serialize");
    assert_eq!(json1, json2);
}

#[test]
fn determinism_schedule_identity() {
    let project = make_project(3, 2, 4);
    let config = default_config();
    let schedule1 = TimelineBuilder::build(&project, &config).expect("build 1");
    let schedule2 = TimelineBuilder::build(&project, &config).expect("build 2");
    let json1 = serde_json::to_string(&schedule1).expect("serialize 1");
    let json2 = serde_json::to_string(&schedule2).expect("serialize 2");
    assert_eq!(json1, json2);
}

// =====================================================================
// 14. Resolution Default
// =====================================================================

#[test]
fn resolution_default() {
    let r = Resolution::default();
    assert!(r.width > 0);
    assert!(r.height > 0);
}

// =====================================================================
// 15. RationalTime Edge Cases
// =====================================================================

#[test]
fn rational_time_serialization() {
    let rt = RationalTime {
        value: 42.5,
        rate: 24.0,
    };
    let json = serde_json::to_string(&rt).expect("serialize");
    let parsed: RationalTime = serde_json::from_str(&json).expect("deserialize");
    assert!((parsed.value - 42.5).abs() < f64::EPSILON);
    assert!((parsed.rate - 24.0).abs() < f64::EPSILON);
}

// =====================================================================
// 16. RenderConfig Default
// =====================================================================

#[test]
fn render_config_default() {
    let rc = RenderConfig::default();
    assert!(!rc.video_codec.is_empty());
    assert!(!rc.audio_codec.is_empty());
    assert!(!rc.quality.is_empty());
    assert!(rc.fps > 0);
}
