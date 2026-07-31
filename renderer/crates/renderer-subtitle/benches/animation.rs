//! Criterion benchmarks for animation evaluation.
//!
//! Measures the cost of fade and colour animation interpolation.
//! Run with: `cargo bench -p renderer-subtitle --bench animation`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_subtitle::animation::{
    evaluate_animations, evaluate_colour, evaluate_fade, ColourAnimation, FadeAnimation,
};

fn bench_fade(c: &mut Criterion) {
    let mut group = c.benchmark_group("animation_fade");
    group.sample_size(200);

    let fade = FadeAnimation {
        start_time_secs: 0.0,
        end_time_secs: 2.0,
        start_opacity: 0.0,
        end_opacity: 1.0,
    };

    group.bench_function("evaluate_fade_midpoint", |b| {
        b.iter(|| evaluate_fade(&fade, 1.0))
    });

    group.bench_function("evaluate_fade_start", |b| {
        b.iter(|| evaluate_fade(&fade, 0.0))
    });

    group.bench_function("evaluate_fade_outside_range", |b| {
        b.iter(|| evaluate_fade(&fade, 5.0))
    });

    group.finish();
}

fn bench_colour(c: &mut Criterion) {
    let mut group = c.benchmark_group("animation_colour");
    group.sample_size(200);

    let colour = ColourAnimation {
        start_time_secs: 0.0,
        end_time_secs: 2.0,
        start_colour: [255, 255, 255, 255],
        end_colour: [255, 0, 0, 255],
    };

    group.bench_function("evaluate_colour_midpoint", |b| {
        b.iter(|| evaluate_colour(&colour, 1.0))
    });

    group.bench_function("evaluate_colour_start", |b| {
        b.iter(|| evaluate_colour(&colour, 0.0))
    });

    group.finish();
}

fn bench_combined_animations(c: &mut Criterion) {
    let mut group = c.benchmark_group("animation_combined");
    group.sample_size(200);

    let fade = FadeAnimation {
        start_time_secs: 0.0,
        end_time_secs: 1.0,
        start_opacity: 0.0,
        end_opacity: 1.0,
    };
    let colour = ColourAnimation {
        start_time_secs: 0.0,
        end_time_secs: 1.0,
        start_colour: [255, 255, 255, 255],
        end_colour: [255, 0, 0, 255],
    };

    group.bench_function("evaluate_both_midpoint", |b| {
        b.iter(|| evaluate_animations(Some(&fade), Some(&colour), 0.5))
    });

    group.bench_function("evaluate_fade_only", |b| {
        b.iter(|| evaluate_animations(Some(&fade), None, 0.5))
    });

    group.bench_function("evaluate_colour_only", |b| {
        b.iter(|| evaluate_animations(None, Some(&colour), 0.5))
    });

    group.bench_function("evaluate_none", |b| {
        b.iter(|| evaluate_animations(None, None, 0.5))
    });

    group.finish();
}

criterion_group!(benches, bench_fade, bench_colour, bench_combined_animations);
criterion_main!(benches);
