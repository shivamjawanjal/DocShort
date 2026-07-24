//! Criterion benchmarks for the DocShort renderer pipeline.
//!
//! Run with: cargo bench -p renderer-cli

use criterion::{black_box, criterion_group, criterion_main, Criterion};
use renderer_core::config::RuntimeConfig;
use renderer_core::project::{
    Asset, Clip, Project, RationalTime, RenderConfig, Resolution, Scene, Segment, TimeRange,
    Timeline, Track,
};
use renderer_timeline::builder::{TimelineBuilder, TimelineValidator};

fn default_config() -> RuntimeConfig {
    RuntimeConfig {
        input_path: "bench.aitl".into(),
        output_path: "bench.mp4".into(),
        fps: 24,
        resolution: Resolution::default(),
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "high".into(),
        threads: 0,
    }
}

fn empty_project() -> Project {
    Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline { scenes: vec![] },
        assets: vec![],
        render: RenderConfig::default(),
    }
}

fn single_scene_project(segments: usize) -> Project {
    let segs: Vec<Segment> = (0..segments)
        .map(|i| {
            let start = i as f64;
            Segment {
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: start,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: 1.0,
                        rate: 1.0,
                    },
                },
                clip: Some(Clip {
                    asset_ref: format!("asset-{i}"),
                    camera_motion: None,
                }),
                caption: None,
                effects: vec![],
            }
        })
        .collect();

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
                        value: segments as f64,
                        rate: 1.0,
                    },
                },
                tracks: vec![Track {
                    id: "track-1".into(),
                    track_type: "video".into(),
                    z_order: 0,
                    segments: segs,
                }],
            }],
        },
        assets: (0..segments)
            .map(|i| Asset {
                id: format!("asset-{i}"),
                url: format!("file:///img-{i}.png"),
                asset_type: Some("image".into()),
            })
            .collect(),
        render: RenderConfig::default(),
    }
}

fn bench_validate_empty(c: &mut Criterion) {
    let project = empty_project();
    c.bench_function("validate_empty_project", |b| {
        b.iter(|| {
            TimelineValidator::validate(black_box(&project)).expect("valid");
        });
    });
}

fn bench_build_empty(c: &mut Criterion) {
    let project = empty_project();
    let config = default_config();
    c.bench_function("build_empty_project", |b| {
        b.iter(|| {
            TimelineBuilder::build(black_box(&project), black_box(&config)).expect("build");
        });
    });
}

fn bench_build_10_segments(c: &mut Criterion) {
    let project = single_scene_project(10);
    let config = default_config();
    c.bench_function("build_10_segments", |b| {
        b.iter(|| {
            TimelineBuilder::build(black_box(&project), black_box(&config)).expect("build");
        });
    });
}

fn bench_build_100_segments(c: &mut Criterion) {
    let project = single_scene_project(100);
    let config = default_config();
    c.bench_function("build_100_segments", |b| {
        b.iter(|| {
            TimelineBuilder::build(black_box(&project), black_box(&config)).expect("build");
        });
    });
}

fn bench_build_1000_segments(c: &mut Criterion) {
    let project = single_scene_project(1000);
    let config = default_config();
    c.bench_function("build_1000_segments", |b| {
        b.iter(|| {
            TimelineBuilder::build(black_box(&project), black_box(&config)).expect("build");
        });
    });
}

fn bench_project_json_roundtrip(c: &mut Criterion) {
    let project = single_scene_project(50);
    c.bench_function("project_json_roundtrip_50_segs", |b| {
        b.iter(|| {
            let json = serde_json::to_string(black_box(&project)).expect("serialize");
            let _: Project = serde_json::from_str(&json).expect("deserialize");
        });
    });
}

criterion_group!(
    benches,
    bench_validate_empty,
    bench_build_empty,
    bench_build_10_segments,
    bench_build_100_segments,
    bench_build_1000_segments,
    bench_project_json_roundtrip,
);
criterion_main!(benches);
