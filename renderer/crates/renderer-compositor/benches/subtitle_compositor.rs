//! Criterion benchmarks for subtitle compositor integration.
//!
//! Measures end-to-end subtitle rendering through the compositor
//! pipeline, including cold start, warm cache, and cache reuse.
//!
//! Run with: `cargo bench -p renderer-compositor --bench subtitle_compositor`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_compositor::compositor::FrameComposer;
use renderer_compositor::layer::Layer;
use renderer_compositor::subtitle::{SubtitleRenderContext, SubtitleRenderParams};

// ── Constants ─────────────────────────────────────────────────────────

const FRAME_WIDTH: u32 = 1920;
const FRAME_HEIGHT: u32 = 1080;
const SMALL_WIDTH: u32 = 400;
const SMALL_HEIGHT: u32 = 200;
const FONT_SIZE_PT: f32 = 32.0;
const DPI: f32 = 96.0;

// ── Embedded Font ─────────────────────────────────────────────────────

static FONT_DATA: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

// ── Helpers ───────────────────────────────────────────────────────────

fn bench_cold_render(c: &mut Criterion) {
    let mut group = c.benchmark_group("compositor_cold_render");
    group.sample_size(50);

    // Cold render — fresh context each iteration (no caches)
    group.bench_function("fresh_context_single_word", |b| {
        b.iter_batched(
            || SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads"),
            |mut ctx| {
                let params = SubtitleRenderParams::new("Hello");
                ctx.render_subtitle_layer(&params, SMALL_WIDTH, SMALL_HEIGHT)
                    .unwrap();
            },
            criterion::BatchSize::SmallInput,
        )
    });

    group.bench_function("fresh_context_10_words", |b| {
        b.iter_batched(
            || SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads"),
            |mut ctx| {
                let params =
                    SubtitleRenderParams::new("The quick brown fox jumps over the lazy dog");
                ctx.render_subtitle_layer(&params, FRAME_WIDTH, FRAME_HEIGHT)
                    .unwrap();
            },
            criterion::BatchSize::SmallInput,
        )
    });

    group.bench_function("fresh_context_1080p", |b| {
        b.iter_batched(
            || SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads"),
            |mut ctx| {
                let params = SubtitleRenderParams::new("Full HD subtitle test");
                ctx.render_subtitle_layer(&params, FRAME_WIDTH, FRAME_HEIGHT)
                    .unwrap();
            },
            criterion::BatchSize::SmallInput,
        )
    });

    group.finish();
}

fn bench_warm_render(c: &mut Criterion) {
    let mut group = c.benchmark_group("compositor_warm_render");
    group.sample_size(100);

    // Warm render — context with pre-populated caches
    let mut ctx = SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads");
    // Pre-warm caches
    let warmup = SubtitleRenderParams::new("warmup");
    ctx.render_subtitle_layer(&warmup, FRAME_WIDTH, FRAME_HEIGHT)
        .unwrap();

    group.bench_function("cached_single_word", |b| {
        let params = SubtitleRenderParams::new("Hello");
        b.iter(|| {
            ctx.render_subtitle_layer(&params, SMALL_WIDTH, SMALL_HEIGHT)
                .unwrap();
        })
    });

    group.bench_function("cached_10_words", |b| {
        let params = SubtitleRenderParams::new("The quick brown fox jumps over the lazy dog");
        b.iter(|| {
            ctx.render_subtitle_layer(&params, FRAME_WIDTH, FRAME_HEIGHT)
                .unwrap();
        })
    });

    group.bench_function("cached_1080p", |b| {
        let params = SubtitleRenderParams::new("Full HD subtitle test");
        b.iter(|| {
            ctx.render_subtitle_layer(&params, FRAME_WIDTH, FRAME_HEIGHT)
                .unwrap();
        })
    });

    group.finish();
}

fn bench_cache_reuse(c: &mut Criterion) {
    let mut group = c.benchmark_group("compositor_cache_reuse");
    group.sample_size(100);

    // Cache reuse — same caption repeated (simulates frame sequence)
    let mut ctx = SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads");

    group.bench_function("same_caption_24_frames", |b| {
        b.iter(|| {
            for frame in 0..24u32 {
                let p = SubtitleRenderParams::new("Frame sequence caption")
                    .with_time(frame as f64 / 24.0);
                ctx.render_subtitle_layer(&p, FRAME_WIDTH, FRAME_HEIGHT)
                    .unwrap();
            }
        })
    });

    group.bench_function("different_captions_same_session", |b| {
        b.iter(|| {
            for i in 0..10 {
                let text = format!("Different caption number {i}");
                let params = SubtitleRenderParams::new(&text);
                ctx.render_subtitle_layer(&params, FRAME_WIDTH, FRAME_HEIGHT)
                    .unwrap();
            }
        })
    });

    group.finish();
}

fn bench_compositing(c: &mut Criterion) {
    let mut group = c.benchmark_group("compositor_compositing");
    group.sample_size(100);

    let mut ctx = SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads");

    // Full composition: background + subtitle layer
    group.bench_function("compose_with_subtitle_layer", |b| {
        let params = SubtitleRenderParams::new("Composited subtitle");
        b.iter(|| {
            let subtitle_layer = renderer_compositor::subtitle::create_subtitle_layer(
                &mut ctx,
                &params,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                1,
            )
            .unwrap();

            let mut bg = Layer::new("bg", FRAME_WIDTH, FRAME_HEIGHT);
            bg.fill([0, 0, 0, 255]);
            bg.set_z_order(0);

            let _frame =
                FrameComposer::compose(0, FRAME_WIDTH, FRAME_HEIGHT, &[bg, subtitle_layer])
                    .unwrap();
        })
    });

    // Render onto existing layer
    group.bench_function("render_onto_existing_layer", |b| {
        let params = SubtitleRenderParams::new("Onto layer");
        b.iter(|| {
            let mut layer = Layer::new("bg", FRAME_WIDTH, FRAME_HEIGHT);
            layer.fill([0, 0, 0, 255]);
            ctx.render_subtitle_onto_layer(&mut layer, &params).unwrap();
        })
    });

    group.finish();
}

fn bench_scene_transitions(c: &mut Criterion) {
    let mut group = c.benchmark_group("compositor_scene_transitions");
    group.sample_size(50);

    // Scene transition: clear caches then re-render
    group.bench_function("clear_and_re_render", |b| {
        b.iter_batched(
            || {
                let mut ctx =
                    SubtitleRenderContext::new(FONT_DATA, FONT_SIZE_PT, DPI).expect("font loads");
                // Pre-warm
                let p = SubtitleRenderParams::new("warmup");
                ctx.render_subtitle_layer(&p, FRAME_WIDTH, FRAME_HEIGHT)
                    .unwrap();
                ctx
            },
            |mut ctx| {
                ctx.clear_caches();
                let params = SubtitleRenderParams::new("New scene after clear");
                ctx.render_subtitle_layer(&params, FRAME_WIDTH, FRAME_HEIGHT)
                    .unwrap();
            },
            criterion::BatchSize::SmallInput,
        )
    });

    group.finish();
}

criterion_group!(
    benches,
    bench_cold_render,
    bench_warm_render,
    bench_cache_reuse,
    bench_compositing,
    bench_scene_transitions,
);
criterion_main!(benches);
