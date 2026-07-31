//! Criterion benchmarks for `layout`.
//!
//! Measures layout-only performance (break_into_lines, position_lines, layout_caption),
//! including M2 layout cache benchmarks.
//! Run with: `cargo bench -p renderer-subtitle --bench layout`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_subtitle::font::{CachedFont, FontCache};
use renderer_subtitle::layout::{
    layout_caption, layout_caption_cached, resolve_style, split_words, LayoutCache,
};

// ── Constants ─────────────────────────────────────────────────────────

const FRAME_WIDTH: u32 = 1920;
const FRAME_HEIGHT: u32 = 1080;
const FONT_SIZE_PT: f32 = 32.0;
const DPI: f32 = 96.0;

// ── Embedded Font ─────────────────────────────────────────────────────

static FONT_DATA: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

// ── Helpers ───────────────────────────────────────────────────────────

fn create_cached_font() -> CachedFont {
    FontCache::load_font_bytes(FONT_DATA, FONT_SIZE_PT, DPI).expect("Failed to load embedded font")
}

fn make_words(count: usize) -> Vec<String> {
    let base_words = [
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
        "morning",
        "sunlight",
        "while",
        "birds",
        "sing",
        "melodious",
        "songs",
        "above",
        "dancing",
        "clouds",
        "drift",
        "slowly",
        "across",
        "the",
        "vast",
        "expansive",
        "sky",
        "of",
        "endless",
        "blue",
        "where",
        "stars",
        "will",
        "soon",
        "appear",
        "and",
        "moonlight",
        "takes",
        "its",
        "rightful",
        "place",
        "among",
        "the",
        "constellations",
        "bright",
        "and",
        "true",
        "tonight",
        "we",
        "celebrate",
    ];
    (0..count)
        .map(|i| base_words[i % base_words.len()].to_string())
        .collect()
}

fn bench_layout(c: &mut Criterion) {
    let mut group = c.benchmark_group("layout");
    group.sample_size(50);

    let cached_font = create_cached_font();
    let style = resolve_style(None, DPI).expect("default style resolves");

    // layout_caption with 10 words
    let words_10 = make_words(10);
    group.bench_function("layout_caption_10_words", |b| {
        b.iter(|| {
            layout_caption(
                &words_10,
                &cached_font,
                &style,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                FRAME_WIDTH as f32 * 0.005,
            )
            .expect("layout succeeds")
        })
    });

    // layout_caption with 50 words
    let words_50 = make_words(50);
    group.bench_function("layout_caption_50_words", |b| {
        b.iter(|| {
            layout_caption(
                &words_50,
                &cached_font,
                &style,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                FRAME_WIDTH as f32 * 0.005,
            )
            .expect("layout succeeds")
        })
    });

    // layout_caption with 100 words
    let words_100 = make_words(100);
    group.bench_function("layout_caption_100_words", |b| {
        b.iter(|| {
            layout_caption(
                &words_100,
                &cached_font,
                &style,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                FRAME_WIDTH as f32 * 0.005,
            )
            .expect("layout succeeds")
        })
    });

    // split_words (used internally but useful to measure separately)
    let text_50 = words_50.join(" ");
    group.bench_function("split_words_50", |b| b.iter(|| split_words(&text_50)));

    group.finish();
}

// ── M2 Layout Cache Benchmarks ──────────────────────────────────────

fn bench_layout_cached(c: &mut Criterion) {
    let mut group = c.benchmark_group("layout_cached");
    group.sample_size(50);

    let cached_font = create_cached_font();
    let style = resolve_style(None, DPI).expect("default style resolves");

    // Cold layout cache — first computation, cache misses
    let words_10 = make_words(10);
    group.bench_function("layout_caption_cached_cold_10", |b| {
        b.iter_batched(
            LayoutCache::new,
            |mut cache| {
                layout_caption_cached(
                    &words_10,
                    &cached_font,
                    &style,
                    FRAME_WIDTH,
                    FRAME_HEIGHT,
                    FRAME_WIDTH as f32 * 0.005,
                    Some(&mut cache),
                )
                .expect("layout succeeds")
            },
            criterion::BatchSize::SmallInput,
        )
    });

    // Warm layout cache — same input, cache hit
    group.bench_function("layout_caption_cached_warm_10", |b| {
        let mut warm_cache = LayoutCache::new();
        layout_caption_cached(
            &words_10,
            &cached_font,
            &style,
            FRAME_WIDTH,
            FRAME_HEIGHT,
            FRAME_WIDTH as f32 * 0.005,
            Some(&mut warm_cache),
        )
        .expect("warm-up layout");

        b.iter(|| {
            layout_caption_cached(
                &words_10,
                &cached_font,
                &style,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                FRAME_WIDTH as f32 * 0.005,
                Some(&mut warm_cache),
            )
            .expect("layout succeeds")
        })
    });

    // Warm cache with 50 words
    let words_50 = make_words(50);
    group.bench_function("layout_caption_cached_warm_50", |b| {
        let mut warm_cache = LayoutCache::new();
        layout_caption_cached(
            &words_50,
            &cached_font,
            &style,
            FRAME_WIDTH,
            FRAME_HEIGHT,
            FRAME_WIDTH as f32 * 0.005,
            Some(&mut warm_cache),
        )
        .expect("warm-up layout");

        b.iter(|| {
            layout_caption_cached(
                &words_50,
                &cached_font,
                &style,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                FRAME_WIDTH as f32 * 0.005,
                Some(&mut warm_cache),
            )
            .expect("layout succeeds")
        })
    });

    // Without cache (baseline comparison)
    group.bench_function("layout_caption_no_cache_10", |b| {
        b.iter(|| {
            layout_caption(
                &words_10,
                &cached_font,
                &style,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                FRAME_WIDTH as f32 * 0.005,
            )
            .expect("layout succeeds")
        })
    });

    group.finish();
}

criterion_group!(benches, bench_layout, bench_layout_cached);
criterion_main!(benches);
