//! Criterion benchmarks for `render_caption`.
//!
//! Measures complete subtitle rendering performance, including
//! M2 glyph cache and layout cache benchmarks.
//! Run with: `cargo bench -p renderer-subtitle --bench render_caption`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_core::project::{Caption, CaptionStyle, RationalTime, WordTiming};
use renderer_subtitle::font::{FontCache, GlyphCache};
use renderer_subtitle::layout::LayoutCache;
use renderer_subtitle::render::{
    render_caption, render_caption_with_options, RenderOptions, RenderParams,
};

// ── Constants ─────────────────────────────────────────────────────────

const FRAME_WIDTH: u32 = 1920;
const FRAME_HEIGHT: u32 = 1080;
const FONT_SIZE_PT: f32 = 32.0;
const DPI: f32 = 96.0;

// ── Embedded Font ─────────────────────────────────────────────────────

// Use a bundled font to ensure deterministic benchmarks.
// This is a system font bundled for reproducibility.
static FONT_DATA: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

// ── Helpers ───────────────────────────────────────────────────────────

fn create_frame_buffer() -> Vec<u8> {
    vec![0u8; (FRAME_WIDTH * FRAME_HEIGHT * 4) as usize]
}

fn make_caption(text: &str) -> Caption {
    Caption {
        text: text.into(),
        words: None,
        style: None,
    }
}

fn make_caption_with_style(text: &str, stroke_width: Option<u32>) -> Caption {
    Caption {
        text: text.into(),
        words: None,
        style: Some(CaptionStyle {
            font_path: None,
            font_size: FONT_SIZE_PT as u32,
            color: "#FFFFFF".into(),
            highlight_color: "#FFD700".into(),
            stroke_color: stroke_width.map(|_| "#000000".into()),
            stroke_width,
            position: "bottom".into(),
            margin_bottom: 40,
            margin_sides: 40,
        }),
    }
}

fn make_caption_with_words() -> Caption {
    let words = vec![
        "The",
        "quick",
        "brown",
        "fox",
        "jumps",
        "over",
        "the",
        "lazy",
        "dog",
        "in",
        "the",
        "morning",
        "sunlight",
        "while",
        "birds",
        "sing",
        "their",
        "melodious",
        "songs",
        "above",
    ];
    let word_timings: Vec<WordTiming> = words
        .iter()
        .enumerate()
        .map(|(i, w)| WordTiming {
            word: w.to_string(),
            start_time: RationalTime {
                value: i as f64,
                rate: 24.0,
            },
            end_time: RationalTime {
                value: (i + 1) as f64,
                rate: 24.0,
            },
        })
        .collect();

    Caption {
        text: words.join(" "),
        words: Some(word_timings),
        style: None,
    }
}

fn bench_render_caption(c: &mut Criterion) {
    let mut group = c.benchmark_group("render_caption");
    group.sample_size(50);

    let cached_font = FontCache::load_font_bytes(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads");

    // Single word subtitle
    let caption_single = make_caption("Hello");
    let mut buffer = create_frame_buffer();
    group.bench_function("single_word", |b| {
        b.iter(|| {
            let params = RenderParams {
                caption: &caption_single,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            render_caption(&params, &mut buffer, &cached_font).expect("renders");
        })
    });

    // 10-word subtitle
    let caption_10 = make_caption("The quick brown fox jumps over the lazy dog");
    let mut buffer = create_frame_buffer();
    group.bench_function("ten_words", |b| {
        b.iter(|| {
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            render_caption(&params, &mut buffer, &cached_font).expect("renders");
        })
    });

    // 50-word wrapped subtitle
    let long_text = "The quick brown fox jumps over the lazy dog. \
        Pack my box with five dozen liquor jugs. \
        How vexingly quick daft zebras jump. \
        The five boxing wizards jump quickly. \
        Sphinx of black quartz judge my vow.";
    let caption_50 = make_caption(long_text);
    let mut buffer = create_frame_buffer();
    group.bench_function("fifty_words_wrapped", |b| {
        b.iter(|| {
            let params = RenderParams {
                caption: &caption_50,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            render_caption(&params, &mut buffer, &cached_font).expect("renders");
        })
    });

    // Highlighted word (word-level timing)
    let caption_highlighted = make_caption_with_words();
    let mut buffer = create_frame_buffer();
    group.bench_function("highlighted_word", |b| {
        b.iter(|| {
            let params = RenderParams {
                caption: &caption_highlighted,
                current_time_secs: 5.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            render_caption(&params, &mut buffer, &cached_font).expect("renders");
        })
    });

    // Stroke enabled
    let caption_stroke =
        make_caption_with_style("The quick brown fox jumps over the lazy dog", Some(2));
    let mut buffer = create_frame_buffer();
    group.bench_function("stroke_enabled", |b| {
        b.iter(|| {
            let params = RenderParams {
                caption: &caption_stroke,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            render_caption(&params, &mut buffer, &cached_font).expect("renders");
        })
    });

    // Pill enabled (default style has no stroke, pill is computed from layout)
    // The pill is always computed when words are present, so we benchmark
    // a standard caption which will have the pill drawn.
    let caption_pill = make_caption("Background pill enabled caption");
    let mut buffer = create_frame_buffer();
    group.bench_function("pill_enabled", |b| {
        b.iter(|| {
            let params = RenderParams {
                caption: &caption_pill,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            render_caption(&params, &mut buffer, &cached_font).expect("renders");
        })
    });

    group.finish();
}

// ── M2 Cache Benchmarks ──────────────────────────────────────────────

fn bench_render_with_cache(c: &mut Criterion) {
    let mut group = c.benchmark_group("render_with_cache");
    group.sample_size(50);

    let cached_font = FontCache::load_font_bytes(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads");

    // 10-word caption — glyph cache cold vs warm
    let caption_10 = make_caption("The quick brown fox jumps over the lazy dog");
    group.bench_function("glyph_cache_cold_10_words", |b| {
        b.iter_batched(
            GlyphCache::new,
            |mut gc| {
                let mut buffer = create_frame_buffer();
                let params = RenderParams {
                    caption: &caption_10,
                    current_time_secs: 0.0,
                    frame_width: FRAME_WIDTH,
                    frame_height: FRAME_HEIGHT,
                    dpi: DPI,
                };
                let mut options = RenderOptions {
                    glyph_cache: Some(&mut gc),
                    ..RenderOptions::none()
                };
                render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                    .expect("renders");
            },
            criterion::BatchSize::SmallInput,
        )
    });

    // Glyph cache warm — same caption, cache pre-populated
    group.bench_function("glyph_cache_warm_10_words", |b| {
        // Pre-populate cache
        let mut warm_cache = GlyphCache::new();
        {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut warm_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("warm-up render");
        }

        b.iter(|| {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut warm_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("renders");
        })
    });

    // Layout cache cold vs warm — same caption
    group.bench_function("layout_cache_cold_10_words", |b| {
        b.iter_batched(
            LayoutCache::new,
            |mut lc| {
                let mut buffer = create_frame_buffer();
                let params = RenderParams {
                    caption: &caption_10,
                    current_time_secs: 0.0,
                    frame_width: FRAME_WIDTH,
                    frame_height: FRAME_HEIGHT,
                    dpi: DPI,
                };
                let mut options = RenderOptions {
                    layout_cache: Some(&mut lc),
                    ..RenderOptions::none()
                };
                render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                    .expect("renders");
            },
            criterion::BatchSize::SmallInput,
        )
    });

    group.bench_function("layout_cache_warm_10_words", |b| {
        // Pre-populate cache
        let mut warm_cache = LayoutCache::new();
        {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                layout_cache: Some(&mut warm_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("warm-up render");
        }

        b.iter(|| {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                layout_cache: Some(&mut warm_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("renders");
        })
    });

    // Both caches warm — repeated frame rendering simulation
    group.bench_function("both_caches_warm_repeated_frame", |b| {
        let mut glyph_cache = GlyphCache::new();
        let mut layout_cache = LayoutCache::new();
        // Pre-populate
        {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut glyph_cache),
                layout_cache: Some(&mut layout_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("warm-up render");
        }

        b.iter(|| {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_10,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut glyph_cache),
                layout_cache: Some(&mut layout_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("renders");
        })
    });

    // 50-word caption with glyph cache — shows cache benefit at scale
    let long_text = "The quick brown fox jumps over the lazy dog. \
        Pack my box with five dozen liquor jugs. \
        How vexingly quick daft zebras jump. \
        The five boxing wizards jump quickly. \
        Sphinx of black quartz judge my vow.";
    let caption_50 = make_caption(long_text);
    group.bench_function("glyph_cache_warm_50_words", |b| {
        let mut warm_cache = GlyphCache::new();
        {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_50,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut warm_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("warm-up render");
        }

        b.iter(|| {
            let mut buffer = create_frame_buffer();
            let params = RenderParams {
                caption: &caption_50,
                current_time_secs: 0.0,
                frame_width: FRAME_WIDTH,
                frame_height: FRAME_HEIGHT,
                dpi: DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut warm_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .expect("renders");
        })
    });

    group.finish();
}

criterion_group!(benches, bench_render_caption, bench_render_with_cache);
criterion_main!(benches);
