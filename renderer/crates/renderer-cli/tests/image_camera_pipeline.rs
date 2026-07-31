//! Integration tests for the M2 image + camera motion pipeline.
//!
//! These tests exercise the real cross-crate flow that `renderer-cli`
//! `handle_render()` uses for image segments:
//!
//! ```text
//! project (AITL) → TimelineBuilder → schedule
//!              → ImageLoader (real PNG decode)
//!              → CameraEngine (motion) + Layer
//!              → FrameComposer → frame pixels
//! ```
//!
//! They use only public APIs — the same seams `main.rs` calls — so they
//! verify observable behavior without duplicating renderer internals.
//!
//! Run with: cargo test --workspace --test image_camera_pipeline

use std::path::Path;

use renderer_camera::engine::CameraEngine;
use renderer_camera::models::CameraMovementType;
use renderer_camera::presets::CameraPresets;
use renderer_compositor::compositor::FrameComposer;
use renderer_compositor::layer::Layer;
use renderer_core::config::RuntimeConfig;
use renderer_core::project::{
    Asset, CameraMotion, Clip, Project, RationalTime, RenderConfig, Resolution, Scene, Segment,
    TimeRange, Timeline, Track,
};
use renderer_image::loader::ImageLoader;
use renderer_timeline::builder::TimelineBuilder;

// ------------------------------------------------------------------
// Helpers
// ------------------------------------------------------------------

/// Writes a solid-color PNG to disk and returns its path.
fn write_solid_png(dir: &Path, name: &str, w: u32, h: u32, color: [u8; 4]) -> std::path::PathBuf {
    let path = dir.join(name);
    let img = image::DynamicImage::ImageRgba8(image::RgbaImage::from_pixel(w, h, color.into()));
    img.write_to(
        &mut std::fs::File::create(&path).unwrap(),
        image::ImageFormat::Png,
    )
    .unwrap();
    path
}

/// Builds a single-scene, single-video-segment project referencing `asset_url`.
fn project_with_segment(asset_url: &str, motion: Option<CameraMotion>) -> Project {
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
                        value: 1.0,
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
                                value: 1.0,
                                rate: 1.0,
                            },
                        },
                        clip: Some(Clip {
                            asset_ref: "img-1".into(),
                            camera_motion: motion,
                        }),
                        caption: None,
                        effects: vec![],
                    }],
                }],
            }],
        },
        assets: vec![Asset {
            id: "img-1".into(),
            url: asset_url.into(),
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
// Static image
// ------------------------------------------------------------------

#[test]
fn m2_static_image_renders_to_frame() {
    let dir = tempfile::TempDir::new().unwrap();
    let path = write_solid_png(dir.path(), "red.png", 64, 64, [255, 0, 0, 255]);

    // Real decode through the loader (the exact seam handle_render uses).
    let mut loader = ImageLoader::new();
    let entry = loader.load(&path, "img-1").unwrap();
    assert_eq!(entry.width(), 64);
    assert_eq!(entry.height(), 64);

    // Decoded pixels become a layer; the layer is composited.
    let layer = Layer::from_pixels(
        "img-1",
        entry.width(),
        entry.height(),
        entry.rgba.as_raw().to_vec(),
    );
    let frame =
        FrameComposer::compose_with_background(0, 64, 64, [0, 0, 0, 255], &[layer]).unwrap();
    assert_eq!(frame.get_pixel(32, 32), [255, 0, 0, 255]);
}

// ------------------------------------------------------------------
// Ken Burns motion
// ------------------------------------------------------------------

#[test]
fn m2_ken_burns_produces_motion() {
    // camera_motion_to_path maps "ken-burns" to this exact preset.
    let path = CameraPresets::ken_burns_slow_in(3.0);
    assert_ne!(path.movement_type(), CameraMovementType::Static);

    let start = CameraEngine::evaluate(&path, 0.0).unwrap();
    let end = CameraEngine::evaluate(&path, 3.0).unwrap();
    assert!((start.zoom - 1.0).abs() < f64::EPSILON);
    assert!((end.zoom - 1.3).abs() < f64::EPSILON);
    assert!(
        (start.zoom - end.zoom).abs() > 0.001,
        "motion must change zoom"
    );
    assert_eq!(start.position, end.position, "centered zoom must not drift");
}

// ------------------------------------------------------------------
// Multiple simultaneous layers
// ------------------------------------------------------------------

#[test]
fn m2_multiple_layers_z_order() {
    let dir = tempfile::TempDir::new().unwrap();
    let red = write_solid_png(dir.path(), "red.png", 64, 64, [255, 0, 0, 255]);
    let blue = write_solid_png(dir.path(), "blue.png", 64, 64, [0, 0, 255, 255]);

    let mut loader = ImageLoader::new();
    let red_bytes = loader.load(&red, "red").unwrap().rgba.as_raw().to_vec();
    let blue_bytes = loader.load(&blue, "blue").unwrap().rgba.as_raw().to_vec();

    // Two layers overlapping; higher z-order must win at the overlap.
    let mut bg = Layer::from_pixels("red", 64, 64, red_bytes);
    bg.set_z_order(0);
    let mut fg = Layer::from_pixels("blue", 64, 64, blue_bytes);
    fg.set_z_order(1);

    let frame =
        FrameComposer::compose_with_background(0, 64, 64, [0, 0, 0, 255], &[bg, fg]).unwrap();
    assert_eq!(frame.get_pixel(32, 32), [0, 0, 255, 255]);
}

#[test]
fn m2_schedule_has_multiple_active_segments() {
    // Two overlapping tracks in one scene → both segments active at frame 0.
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
                        id: "track-a".into(),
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
                                asset_ref: "img-a".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    },
                    Track {
                        id: "track-b".into(),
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
                                asset_ref: "img-b".into(),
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
                id: "img-a".into(),
                url: "file:///a.png".into(),
                asset_type: Some("image".into()),
            },
            Asset {
                id: "img-b".into(),
                url: "file:///b.png".into(),
                asset_type: Some("image".into()),
            },
        ],
        render: RenderConfig::default(),
    };

    let schedule = TimelineBuilder::build(&project, &default_config()).unwrap();
    assert_eq!(schedule.active_segment_count_at(0), 2);
}

// ------------------------------------------------------------------
// Missing asset fallback
// ------------------------------------------------------------------

#[test]
fn m2_missing_asset_falls_back_to_background() {
    let mut loader = ImageLoader::new();

    // The exact error the renderer catches → warns and continues (no layer).
    let result = loader.load(Path::new("definitely-missing.png"), "ghost");
    assert!(result.is_err(), "missing file must surface a load error");

    // Fallback path: no layers → frame still valid, filled with background.
    let frame = FrameComposer::compose_with_background(0, 64, 64, [10, 20, 30, 255], &[]).unwrap();
    assert_eq!(frame.get_pixel(32, 32), [10, 20, 30, 255]);
}

// ------------------------------------------------------------------
// Deterministic output
// ------------------------------------------------------------------

#[test]
fn m2_deterministic_frames() {
    let dir = tempfile::TempDir::new().unwrap();
    let path = write_solid_png(dir.path(), "red.png", 64, 64, [200, 100, 50, 255]);

    let render_once = || {
        let mut loader = ImageLoader::new();
        let entry = loader.load(&path, "img-1").unwrap();
        let layer = Layer::from_pixels(
            "img-1",
            entry.width(),
            entry.height(),
            entry.rgba.as_raw().to_vec(),
        );
        let frame =
            FrameComposer::compose_with_background(0, 64, 64, [0, 0, 0, 255], &[layer]).unwrap();
        frame.pixels().to_vec()
    };

    assert_eq!(render_once(), render_once());
}

// ------------------------------------------------------------------
// Image cache reuse
// ------------------------------------------------------------------

#[test]
fn m2_image_cache_reused_across_frames() {
    let dir = tempfile::TempDir::new().unwrap();
    let path = write_solid_png(dir.path(), "red.png", 64, 64, [255, 0, 0, 255]);

    let mut loader = ImageLoader::new();
    let first = loader.load(&path, "img-1").unwrap();
    let first_bytes = first.rgba.as_raw().to_vec();
    let first_memory = loader.cached_memory_bytes();

    // Second load (the next frame) must hit the cache, not re-decode.
    let second_bytes = loader.load(&path, "img-1").unwrap().rgba.as_raw().to_vec();
    assert_eq!(loader.cache().len(), 1, "no new cache entry on cache hit");
    assert_eq!(second_bytes, first_bytes, "cached pixels must be identical");
    assert_eq!(
        loader.cached_memory_bytes(),
        first_memory,
        "no growth on cache hit"
    );
}

// ------------------------------------------------------------------
// AITL → schedule: camera_motion is copied to the schedule segment
// ------------------------------------------------------------------

#[test]
fn m2_schedule_copies_camera_motion_from_clip() {
    let motion = CameraMotion {
        motion_type: "ken-burns".into(),
        easing: Some("ease-in-out".into()),
        keyframes: None,
    };
    let project = project_with_segment("file:///a.png", Some(motion.clone()));

    let schedule = TimelineBuilder::build(&project, &default_config()).unwrap();
    assert_eq!(schedule.segments.len(), 1);
    let segment = &schedule.segments[0];
    let copied = segment
        .camera_motion
        .as_ref()
        .expect("camera motion must reach the schedule segment");
    assert_eq!(copied.motion_type, "ken-burns");
    assert_eq!(copied.easing, Some("ease-in-out".into()));
}
