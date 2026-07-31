//! Integration tests for the M3 effects pipeline.
//!
//! These tests exercise the real cross-crate flow that `renderer-cli`
//! `handle_render()` uses for effects:
//!
//! ```text
//! AITL Effect (string type + JSON params)
//!   → renderer_effects::from_aitl (typed conversion, skips invalid)
//!   → EffectsEngine::apply_pipeline (real pixel processing)
//!   → Layer → FrameComposer
//! ```
//!
//! Real renderer-effects processing is used end to end — no mocks.
//!
//! Run with: cargo test --workspace --test effects_pipeline

use renderer_compositor::compositor::FrameComposer;
use renderer_compositor::layer::Layer;
use renderer_core::config::RuntimeConfig;
use renderer_core::project::{
    Asset, Clip, Effect as AitlEffect, Project, RationalTime, RenderConfig, Resolution, Scene,
    Segment, TimeRange, Timeline, Track,
};
use renderer_effects::{from_aitl, EffectContext, EffectsEngine};
use renderer_timeline::builder::TimelineBuilder;
use serde_json::json;

// ------------------------------------------------------------------
// Helpers
// ------------------------------------------------------------------

/// Builds an AITL effect definition from a type name and JSON params.
fn aitl_effect(effect_type: &str, params: serde_json::Value) -> AitlEffect {
    serde_json::from_value(serde_json::json!({
        "effect_type": effect_type,
        "params": params,
    }))
    .unwrap()
}

/// Builds a solid RGBA pixel buffer.
fn solid_pixels(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
    let mut pixels = vec![0u8; (w * h * 4) as usize];
    for chunk in pixels.chunks_exact_mut(4) {
        chunk.copy_from_slice(&color);
    }
    pixels
}

/// Applies an AITL effect list to pixels through the real pipeline.
fn apply(effects: &[AitlEffect], pixels: &[u8], w: u32, h: u32) -> Vec<u8> {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(w, h);
    engine
        .apply_pipeline(pixels, &ctx, &from_aitl(effects))
        .unwrap()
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
// Brightness
// ------------------------------------------------------------------

#[test]
fn m3_brightness_effect() {
    let pixels = solid_pixels(2, 2, [100, 100, 100, 255]);
    let out = apply(
        &[aitl_effect("brightness", json!({"factor": 2.0}))],
        &pixels,
        2,
        2,
    );
    assert_eq!(&out[0..3], &[200, 200, 200]);
    assert_eq!(out[3], 255, "brightness must not change alpha");
}

// ------------------------------------------------------------------
// Contrast
// ------------------------------------------------------------------

#[test]
fn m3_contrast_effect() {
    let pixels = solid_pixels(1, 1, [51, 204, 127, 255]);
    let out = apply(
        &[aitl_effect("contrast", json!({"factor": 2.0}))],
        &pixels,
        1,
        1,
    );
    // (51/255 - 0.5) * 2 + 0.5 → negative → clamped to 0
    assert_eq!(out[0], 0, "dark input crushed to black");
    // (204/255 - 0.5) * 2 + 0.5 → above 1 → clamped to 255
    assert_eq!(out[1], 255, "bright input pushed to white");
    // 127/255 rounds back to itself through the midpoint formula
    assert_eq!(out[2], 127, "midpoint unchanged");
    assert_eq!(out[3], 255, "contrast must not change alpha");
}

// ------------------------------------------------------------------
// Blur
// ------------------------------------------------------------------

#[test]
fn m3_blur_effect() {
    // 8x8: left half black, right half white — a sharp vertical edge.
    let mut pixels = vec![0u8; 8 * 8 * 4];
    for y in 0..8u32 {
        for x in 4..8u32 {
            let i = ((y * 8 + x) * 4) as usize;
            pixels[i] = 255;
            pixels[i + 1] = 255;
            pixels[i + 2] = 255;
            pixels[i + 3] = 255;
        }
    }
    let out = apply(
        &[aitl_effect("blur", json!({"radius": 3.0}))],
        &pixels,
        8,
        8,
    );
    assert_ne!(out, pixels, "blur must change the image");

    // Edge pixels must be averaged between black and white.
    let mut saw_middle = false;
    for y in 0..8u32 {
        let i = ((y * 8 + 4) * 4) as usize; // first white column
        let v = out[i];
        if v > 0 && v < 255 {
            saw_middle = true;
        }
    }
    assert!(
        saw_middle,
        "edge pixels must be smoothed toward the average"
    );
}

// ------------------------------------------------------------------
// Opacity
// ------------------------------------------------------------------

#[test]
fn m3_opacity_effect() {
    let pixels = solid_pixels(1, 1, [10, 20, 30, 255]);
    let out = apply(
        &[aitl_effect("opacity", json!({"factor": 0.5}))],
        &pixels,
        1,
        1,
    );
    assert_eq!(&out[0..3], &[10, 20, 30], "opacity must not change RGB");
    assert_eq!(out[3], 128, "alpha halved and rounded");
}

// ------------------------------------------------------------------
// Multiple stacked effects
// ------------------------------------------------------------------

#[test]
fn m3_multiple_stacked_effects() {
    let pixels = solid_pixels(1, 1, [100, 100, 100, 255]);
    let out = apply(
        &[
            aitl_effect("brightness", json!({"factor": 2.0})),
            aitl_effect("opacity", json!({"factor": 0.5})),
        ],
        &pixels,
        1,
        1,
    );
    assert_eq!(&out[0..3], &[200, 200, 200], "brightness applied first");
    assert_eq!(out[3], 128, "opacity applied second");
}

// ------------------------------------------------------------------
// Invalid effect fallback
// ------------------------------------------------------------------

#[test]
fn m3_invalid_effect_falls_back_to_original() {
    let pixels = solid_pixels(1, 1, [77, 88, 99, 255]);
    let out = apply(&[aitl_effect("neon_glow", json!({}))], &pixels, 1, 1);
    assert_eq!(out, pixels, "unknown effect skipped, pixels unchanged");
}

#[test]
fn m3_invalid_effect_between_valid_ones() {
    let pixels = solid_pixels(1, 1, [100, 100, 100, 255]);
    let out = apply(
        &[
            aitl_effect("brightness", json!({"factor": 1.5})),
            aitl_effect("not_an_effect", json!({})),
            aitl_effect("opacity", json!({"factor": 1.0})),
        ],
        &pixels,
        1,
        1,
    );
    assert_eq!(
        &out[0..3],
        &[150, 150, 150],
        "valid effects still applied around the invalid one"
    );
}

// ------------------------------------------------------------------
// Deterministic rendering
// ------------------------------------------------------------------

#[test]
fn m3_deterministic_rendering() {
    let effects = [
        aitl_effect("brightness", json!({"factor": 1.3})),
        aitl_effect("contrast", json!({"factor": 1.2})),
        aitl_effect("opacity", json!({"factor": 0.8})),
    ];
    let pixels = solid_pixels(4, 4, [120, 90, 60, 255]);

    let first = apply(&effects, &pixels, 4, 4);
    let second = apply(&effects, &pixels, 4, 4);
    assert_eq!(
        first, second,
        "identical input must produce identical output"
    );
}

// ------------------------------------------------------------------
// Pipeline reuse across frames (performance)
// ------------------------------------------------------------------

#[test]
fn m3_converted_pipeline_reused_across_frames() {
    let effects = vec![aitl_effect("brightness", json!({"factor": 1.5}))];

    // Conversion happens once; the converted pipeline is applied to
    // every frame of the segment.
    let engine = EffectsEngine::new();
    let converted = from_aitl(&effects);
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_pixels(4, 4, [100, 100, 100, 255]);

    let mut frames = Vec::new();
    for _ in 0..3 {
        frames.push(engine.apply_pipeline(&pixels, &ctx, &converted).unwrap());
    }
    assert!(
        frames.iter().all(|f| *f == frames[0]),
        "reused pipeline is stable across frames"
    );

    // Conversion is deterministic — safe to precompute once.
    assert_eq!(
        serde_json::to_string(&converted).unwrap(),
        serde_json::to_string(&from_aitl(&effects)).unwrap()
    );
}

// ------------------------------------------------------------------
// Full flow: Layer → Effects → FrameComposer
// ------------------------------------------------------------------

#[test]
fn m3_effect_applied_before_compositing() {
    let pixels = solid_pixels(4, 4, [100, 100, 100, 255]);

    // Brighten the layer pixels through the real effect engine, then
    // build the compositor layer from the result (the render path:
    // image → camera → effects → layer → compositor).
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let effects = from_aitl(&[aitl_effect("brightness", json!({"factor": 2.0}))]);
    let processed = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();

    let layer = Layer::from_pixels("img-1", 4, 4, processed);
    let frame = FrameComposer::compose_with_background(0, 4, 4, [0, 0, 0, 255], &[layer]).unwrap();
    assert_eq!(frame.get_pixel(2, 2), [200, 200, 200, 255]);
}

// ------------------------------------------------------------------
// AITL → schedule: effects reach the schedule segment
// ------------------------------------------------------------------

#[test]
fn m3_effects_reach_schedule_segment() {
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
                            camera_motion: None,
                        }),
                        caption: None,
                        effects: vec![
                            aitl_effect("brightness", json!({"factor": 1.5})),
                            aitl_effect("blur", json!({"radius": 2.0})),
                        ],
                    }],
                }],
            }],
        },
        assets: vec![Asset {
            id: "img-1".into(),
            url: "file:///a.png".into(),
            asset_type: Some("image".into()),
        }],
        render: RenderConfig::default(),
    };

    let schedule = TimelineBuilder::build(&project, &default_config()).unwrap();
    assert_eq!(schedule.segments.len(), 1);
    let effects = &schedule.segments[0].effects;
    assert_eq!(
        effects.len(),
        2,
        "effects must be copied to the schedule segment"
    );
    assert_eq!(effects[0].effect_type, "brightness");
    assert_eq!(effects[1].effect_type, "blur");
}
