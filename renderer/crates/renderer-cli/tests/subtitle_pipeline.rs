//! Integration tests for the M4 subtitle rendering pipeline.
//!
//! These tests exercise the real cross-crate flow that `renderer-cli`
//! `handle_render()` uses for caption segments:
//!
//! ```text
//! project (AITL) → TimelineBuilder → schedule (caption copied)
//!              → renderer-subtitle (FontCache / GlyphCache / LayoutCache)
//!              → subtitle Layer
//!              → FrameComposer → frame pixels
//! ```
//!
//! They use only public APIs — the same seams `main.rs` calls — so they
//! verify observable behavior without duplicating renderer internals.
//!
//! Run with: cargo test --workspace --test subtitle_pipeline

use renderer_compositor::compositor::FrameComposer;
use renderer_compositor::layer::Layer;
use renderer_core::config::RuntimeConfig;
use renderer_core::project::{
    Asset, Caption, CaptionStyle, Clip, Project, RationalTime, RenderConfig, Resolution, Scene,
    Segment, TimeRange, Timeline, Track,
};
use renderer_subtitle::font::{FontCache, GlyphCache};
use renderer_subtitle::layout::{CaptionStyleDefaults, LayoutCache};
use renderer_subtitle::{render_caption_with_options, RenderOptions, RenderParams};
use renderer_timeline::builder::TimelineBuilder;
use renderer_timeline::schedule::FrameEntry;
use renderer_timeline::segment::TimelineSegment;

const DEFAULT_FONT_BYTES: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
const DPI: f32 = 96.0;

// ------------------------------------------------------------------
// Helpers
// ------------------------------------------------------------------

fn caption(text: &str) -> Caption {
    Caption {
        text: text.into(),
        words: None,
        style: None,
    }
}

fn styled_caption(text: &str, style: CaptionStyle) -> Caption {
    Caption {
        text: text.into(),
        words: None,
        style: Some(style),
    }
}

/// Font size in points used for a caption (mirrors main.rs resolution).
fn font_size_pt(caption: &Caption) -> f32 {
    caption
        .style
        .as_ref()
        .map(|s| s.font_size)
        .unwrap_or(CaptionStyleDefaults::DEFAULT_FONT_SIZE) as f32
}

/// Renders one caption into a fresh transparent layer — the exact seam
/// `render_subtitles_for_frame` in main.rs uses (shared glyph/layout caches,
/// bundled default font).
fn render_caption_layer(
    caption: &Caption,
    width: u32,
    height: u32,
    glyph_cache: &mut GlyphCache,
    layout_cache: &mut LayoutCache,
) -> Layer {
    let font =
        FontCache::load_font_bytes(DEFAULT_FONT_BYTES, font_size_pt(caption), DPI).expect("font");
    let mut layer = Layer::new("subtitle", width, height);
    let params = RenderParams {
        caption,
        current_time_secs: 0.0,
        frame_width: width,
        frame_height: height,
        dpi: DPI,
    };
    let mut options = RenderOptions {
        glyph_cache: Some(glyph_cache),
        layout_cache: Some(layout_cache),
        ..RenderOptions::none()
    };
    render_caption_with_options(&params, layer.pixels_mut(), &font, &mut options)
        .expect("caption renders");
    layer
}

fn ink_pixel_count(layer: &Layer) -> usize {
    layer
        .pixels()
        .chunks_exact(4)
        .filter(|px| px[3] > 0)
        .count()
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

/// Builds a 2-second project with a full-length video track and one caption
/// track over `caption_start`..`caption_start + caption_duration` seconds.
fn project_with_caption(caption: Caption, caption_start: f64, caption_duration: f64) -> Project {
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
                        value: 2.0,
                        rate: 1.0,
                    },
                },
                tracks: vec![
                    Track {
                        id: "track-video".into(),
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
                                asset_ref: "img-1".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    },
                    Track {
                        id: "track-caption".into(),
                        track_type: "caption".into(),
                        z_order: 1,
                        segments: vec![Segment {
                            time_range: TimeRange {
                                start_time: RationalTime {
                                    value: caption_start,
                                    rate: 1.0,
                                },
                                duration: RationalTime {
                                    value: caption_duration,
                                    rate: 1.0,
                                },
                            },
                            clip: None,
                            caption: Some(caption),
                            effects: vec![],
                        }],
                    },
                ],
            }],
        },
        assets: vec![Asset {
            id: "img-1".into(),
            url: "file:///a.png".into(),
            asset_type: Some("image".into()),
        }],
        render: RenderConfig::default(),
    }
}

/// True if any active segment in this entry carries a caption.
fn has_active_caption(entry: &FrameEntry, segments: &[TimelineSegment]) -> bool {
    entry.tracks.values().any(|active| {
        active
            .iter()
            .any(|a| segments[a.segment_index].caption.is_some())
    })
}

// ------------------------------------------------------------------
// AITL → schedule: caption is copied to the schedule segment
// ------------------------------------------------------------------

#[test]
fn m4_caption_copied_to_schedule_segment() {
    let project = project_with_caption(caption("Hello world"), 0.0, 2.0);

    let schedule = TimelineBuilder::build(&project, &default_config()).expect("build");
    let caption_segment = schedule
        .segments
        .iter()
        .find(|s| s.caption.is_some())
        .expect("caption must reach the schedule segment");
    assert_eq!(
        caption_segment.caption.as_ref().expect("caption").text,
        "Hello world"
    );
    assert_eq!(caption_segment.track_type, "caption");
}

// ------------------------------------------------------------------
// Single subtitle
// ------------------------------------------------------------------

#[test]
fn m4_single_subtitle_renders_visible_pixels() {
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let layer = render_caption_layer(
        &caption("Hello world"),
        400,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );

    assert!(
        ink_pixel_count(&layer) > 0,
        "caption must produce visible pixels on the subtitle layer"
    );
}

// ------------------------------------------------------------------
// Multiple subtitles (two captions into one layer)
// ------------------------------------------------------------------

#[test]
fn m4_multiple_subtitles_both_visible() {
    let a = caption("Hello world");
    let b = caption("Goodbye moon");

    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let alone_a = render_caption_layer(&a, 400, 200, &mut glyph_cache, &mut layout_cache);
    let alone_b = render_caption_layer(&b, 400, 200, &mut glyph_cache, &mut layout_cache);

    let mut both = Layer::new("subtitle", 400, 200);
    let params_a = RenderParams {
        caption: &a,
        current_time_secs: 0.0,
        frame_width: 400,
        frame_height: 200,
        dpi: DPI,
    };
    let params_b = RenderParams {
        caption: &b,
        current_time_secs: 0.0,
        frame_width: 400,
        frame_height: 200,
        dpi: DPI,
    };
    let font = FontCache::load_font_bytes(DEFAULT_FONT_BYTES, font_size_pt(&a), DPI).expect("font");
    let mut options = RenderOptions {
        glyph_cache: Some(&mut glyph_cache),
        layout_cache: Some(&mut layout_cache),
        ..RenderOptions::none()
    };
    render_caption_with_options(&params_a, both.pixels_mut(), &font, &mut options).expect("a");
    render_caption_with_options(&params_b, both.pixels_mut(), &font, &mut options).expect("b");

    assert_ne!(
        both.pixels(),
        alone_a.pixels(),
        "second caption must add ink to the layer"
    );
    assert_ne!(
        both.pixels(),
        alone_b.pixels(),
        "first caption must still be present"
    );
}

// ------------------------------------------------------------------
// Overlapping subtitles (two caption tracks active at the same frame)
// ------------------------------------------------------------------

#[test]
fn m4_overlapping_subtitles_same_frame() {
    let mut project = project_with_caption(caption("Track one"), 0.0, 2.0);
    // Add a second caption track overlapping the first over the whole scene.
    project.timeline.scenes[0].tracks.push(Track {
        id: "track-caption-2".into(),
        track_type: "caption".into(),
        z_order: 2,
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
            clip: None,
            caption: Some(caption("Track two")),
            effects: vec![],
        }],
    });

    let schedule = TimelineBuilder::build(&project, &default_config()).expect("build");
    assert_eq!(schedule.segments.len(), 3);

    // Both caption segments must be active at frame 0 (overlap).
    let entry = &schedule.entries[0];
    let caption_segments: Vec<&TimelineSegment> = entry
        .tracks
        .values()
        .flatten()
        .map(|a| &schedule.segments[a.segment_index])
        .filter(|s| s.caption.is_some())
        .collect();
    assert_eq!(
        caption_segments.len(),
        2,
        "both caption tracks active at frame 0"
    );
    assert!(caption_segments
        .iter()
        .any(|s| s.caption.as_ref().expect("caption").text == "Track one"));
    assert!(caption_segments
        .iter()
        .any(|s| s.caption.as_ref().expect("caption").text == "Track two"));
}

// ------------------------------------------------------------------
// Multiline wrapping
// ------------------------------------------------------------------

#[test]
fn m4_long_caption_wraps_to_multiple_lines() {
    use renderer_subtitle::layout::{layout_caption, resolve_style};

    let words: Vec<String> = "This caption wraps onto several lines"
        .split_whitespace()
        .map(|w| w.into())
        .collect();
    let font = FontCache::load_font_bytes(DEFAULT_FONT_BYTES, 32.0, DPI).expect("font");
    let style = resolve_style(None, DPI).expect("style");

    // A narrow frame forces wrapping.
    let layout = layout_caption(&words, &font, &style, 120, 200, 120.0 * 0.005).expect("layout");
    assert!(
        layout.lines.len() > 1,
        "long caption in a narrow frame must wrap (got {} lines)",
        layout.lines.len()
    );

    // The wrapped caption also renders visible ink on the layer.
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let layer = render_caption_layer(
        &caption("This caption wraps onto several lines"),
        120,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );
    assert!(ink_pixel_count(&layer) > 0);
}

// ------------------------------------------------------------------
// Timing boundaries
// ------------------------------------------------------------------

#[test]
fn m4_timing_boundaries_caption_only_in_active_range() {
    // Caption runs 0.5s..1.5s of a 2s scene at 24 fps → frames 12..36.
    let project = project_with_caption(caption("Timed caption"), 0.5, 1.0);
    let schedule = TimelineBuilder::build(&project, &default_config()).expect("build");

    assert!(
        !has_active_caption(&schedule.entries[0], &schedule.segments),
        "caption must not render before its start frame"
    );
    assert!(
        has_active_caption(&schedule.entries[24], &schedule.segments),
        "caption must render inside its active range"
    );
    assert!(
        !has_active_caption(&schedule.entries[47], &schedule.segments),
        "caption must not render after its end frame"
    );
}

// ------------------------------------------------------------------
// Style rendering
// ------------------------------------------------------------------

#[test]
fn m4_style_renders_custom_color() {
    let style = CaptionStyle {
        font_path: None,
        font_size: 48,
        color: "#FF0000".into(),
        highlight_color: "#FFD700".into(),
        stroke_color: None,
        stroke_width: None,
        position: "bottom".into(),
        margin_bottom: 40,
        margin_sides: 40,
    };
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let layer = render_caption_layer(
        &styled_caption("RED", style),
        400,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );

    let red = layer
        .pixels()
        .chunks_exact(4)
        .any(|px| px[3] > 0 && px[0] > 200 && px[1] < 80 && px[2] < 80);
    assert!(red, "styled caption must render red text pixels");
}

// ------------------------------------------------------------------
// Default fallback for invalid style
// ------------------------------------------------------------------

#[test]
fn m4_invalid_style_falls_back_to_default() {
    let invalid = styled_caption(
        "Broken colour",
        CaptionStyle {
            font_path: None,
            font_size: 32,
            color: "#ZZZZZZ".into(),
            highlight_color: "#FFD700".into(),
            stroke_color: None,
            stroke_width: None,
            position: "bottom".into(),
            margin_bottom: 40,
            margin_sides: 40,
        },
    );
    let font = FontCache::load_font_bytes(DEFAULT_FONT_BYTES, 32.0, DPI).expect("font");
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let mut layer = Layer::new("subtitle", 400, 200);
    let params = RenderParams {
        caption: &invalid,
        current_time_secs: 0.0,
        frame_width: 400,
        frame_height: 200,
        dpi: DPI,
    };
    let mut options = RenderOptions {
        glyph_cache: Some(&mut glyph_cache),
        layout_cache: Some(&mut layout_cache),
        ..RenderOptions::none()
    };
    assert!(
        render_caption_with_options(&params, layer.pixels_mut(), &font, &mut options).is_err(),
        "malformed colour must surface an error (main.rs then falls back)"
    );

    // The fallback path: same caption with default style renders fine.
    let fallback = render_caption_layer(
        &caption("Broken colour"),
        400,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );
    assert!(
        ink_pixel_count(&fallback) > 0,
        "default-style fallback must render"
    );
}

// ------------------------------------------------------------------
// Deterministic output
// ------------------------------------------------------------------

#[test]
fn m4_deterministic_output() {
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let first = render_caption_layer(
        &caption("Deterministic"),
        400,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );
    let second = render_caption_layer(
        &caption("Deterministic"),
        400,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );
    assert_eq!(first.pixels(), second.pixels());
}

// ------------------------------------------------------------------
// Cache reuse across frames
// ------------------------------------------------------------------

#[test]
fn m4_cache_reuse_across_frames() {
    let caption = caption("Cached caption");
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();

    // Three "frames" share one glyph cache and one layout cache, exactly
    // like main.rs reuses them across the whole encode.
    let frame1 = render_caption_layer(&caption, 400, 200, &mut glyph_cache, &mut layout_cache);
    let layout_len_after_frame1 = layout_cache.len();
    let frame2 = render_caption_layer(&caption, 400, 200, &mut glyph_cache, &mut layout_cache);
    let frame3 = render_caption_layer(&caption, 400, 200, &mut glyph_cache, &mut layout_cache);

    assert_eq!(frame1.pixels(), frame2.pixels());
    assert_eq!(frame2.pixels(), frame3.pixels());
    assert!(!glyph_cache.is_empty(), "glyph cache must be populated");
    assert!(!layout_cache.is_empty(), "layout cache must be populated");
    // The layout for this caption was computed once; subsequent frames reuse it.
    assert_eq!(
        layout_cache.len(),
        layout_len_after_frame1,
        "repeated frames must not rebuild layouts"
    );
}

// ------------------------------------------------------------------
// Full render pipeline: image + subtitle composite
// ------------------------------------------------------------------

#[test]
fn m4_full_render_pipeline_with_caption() {
    // Image layer: solid red.
    let mut image_layer = Layer::new("img-1", 400, 200);
    for px in image_layer.pixels_mut().chunks_exact_mut(4) {
        px.copy_from_slice(&[255, 0, 0, 255]);
    }
    image_layer.set_z_order(0);

    // Subtitle layer rendered exactly as main.rs does.
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();
    let mut subtitle_layer = render_caption_layer(
        &caption("Subtitle over image"),
        400,
        200,
        &mut glyph_cache,
        &mut layout_cache,
    );
    subtitle_layer.set_z_order(1);

    let with_caption = FrameComposer::compose_with_background(
        0,
        400,
        200,
        [0, 0, 0, 255],
        &[image_layer.clone(), subtitle_layer.clone()],
    )
    .expect("compose");

    // A subtitle ink pixel must differ from the pure image frame.
    let ink_index = subtitle_layer
        .pixels()
        .chunks_exact(4)
        .position(|px| px[3] > 0)
        .expect("subtitle ink exists");
    let ink_x = (ink_index as u32) % 400;
    let ink_y = (ink_index as u32) / 400;

    let image_only =
        FrameComposer::compose_with_background(0, 400, 200, [0, 0, 0, 255], &[image_layer])
            .expect("compose");
    assert_eq!(
        image_only.get_pixel(ink_x, ink_y),
        [255, 0, 0, 255],
        "image layer unchanged"
    );
    assert_ne!(
        with_caption.get_pixel(ink_x, ink_y),
        image_only.get_pixel(ink_x, ink_y),
        "subtitle must composite over the image layer"
    );
}
