//! Criterion benchmarks for `renderer-motion`.
//!
//! Run with: `cargo bench -p renderer-motion`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_motion::animation::{Animation, AnimationType};
use renderer_motion::composition::TransformComposer;
use renderer_motion::easing::{evaluate_easing, EasingFunction};
use renderer_motion::interpolator::Interpolator;
use renderer_motion::keyframe::{Keyframe, KeyframeProperty};
use renderer_motion::motion::MotionEngine;
use renderer_motion::transform::{Transform, TransformMatrix};

// ── Helpers ──────────────────────────────────────────────────────────

fn opacity_anim(start: f64, start_val: f64, end: f64, end_val: f64) -> Animation {
    Animation::new(
        AnimationType::Linear,
        vec![
            Keyframe::new(start, KeyframeProperty::Opacity(start_val)),
            Keyframe::new(end, KeyframeProperty::Opacity(end_val)),
        ],
    )
}

fn multi_property_animations() -> Vec<Animation> {
    vec![
        opacity_anim(0.0, 0.0, 1.0, 1.0),
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
            ],
        ),
        Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(
                    0.0,
                    KeyframeProperty::Scale {
                        scale_x: 1.0,
                        scale_y: 1.0,
                    },
                ),
                Keyframe::new(
                    1.0,
                    KeyframeProperty::Scale {
                        scale_x: 2.0,
                        scale_y: 2.0,
                    },
                ),
            ],
        ),
    ]
}

fn transforms_chain(n: usize) -> Vec<Transform> {
    (0..n)
        .map(|i| Transform {
            translate_x: 0.01 * i as f64,
            translate_y: 0.005 * i as f64,
            scale_x: 1.0 + 0.05 * i as f64,
            scale_y: 1.0 + 0.05 * i as f64,
            rotation: 5.0 * i as f64,
            opacity: 1.0 - 0.03 * i as f64,
            ..Transform::default()
        })
        .collect()
}

// ── Benchmarks ───────────────────────────────────────────────────────

fn bench_motion_engine_evaluate(c: &mut Criterion) {
    let mut group = c.benchmark_group("motion_engine_evaluate");

    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    group.bench_function("single_property_opacity", |b| {
        b.iter(|| MotionEngine::evaluate(std::slice::from_ref(&anim), 0.5))
    });

    let animations = multi_property_animations();
    group.bench_function("three_properties", |b| {
        b.iter(|| MotionEngine::evaluate(&animations, 0.5))
    });

    group.finish();
}

fn bench_motion_engine_evaluate_many(c: &mut Criterion) {
    let mut group = c.benchmark_group("motion_engine_evaluate_many");
    let animations = multi_property_animations();

    for count in [10, 100, 1000] {
        let times: Vec<f64> = (0..count).map(|i| i as f64 / count as f64).collect();
        group.bench_with_input(format!("{count}_points"), &times, |b, times| {
            b.iter(|| MotionEngine::evaluate_many(&animations, times))
        });
    }

    group.finish();
}

fn bench_interpolator(c: &mut Criterion) {
    let mut group = c.benchmark_group("interpolator");

    let anim = opacity_anim(0.0, 0.0, 1.0, 1.0);
    group.bench_function("interpolate_property", |b| {
        b.iter(|| Interpolator::interpolate_property(&anim, 0.5))
    });

    let animations = multi_property_animations();
    group.bench_function("interpolate_transform", |b| {
        b.iter(|| Interpolator::interpolate_transform(&animations, 0.5))
    });

    group.finish();
}

fn bench_easing(c: &mut Criterion) {
    let mut group = c.benchmark_group("easing");

    let functions = [
        EasingFunction::Linear,
        EasingFunction::EaseIn,
        EasingFunction::EaseOut,
        EasingFunction::EaseInOut,
    ];

    for func in &functions {
        group.bench_function(format!("{func:?}"), |b| {
            b.iter(|| evaluate_easing(*func, 0.5))
        });
    }

    group.finish();
}

fn bench_composition(c: &mut Criterion) {
    let mut group = c.benchmark_group("composition");

    let transforms_3 = transforms_chain(3);
    group.bench_function("compose_chain_3", |b| {
        b.iter(|| TransformComposer::compose_chain(&transforms_3))
    });

    let transforms_10 = transforms_chain(10);
    group.bench_function("compose_chain_10", |b| {
        b.iter(|| TransformComposer::compose_chain(&transforms_10))
    });

    let transforms_50 = transforms_chain(50);
    group.bench_function("compose_chain_50", |b| {
        b.iter(|| TransformComposer::compose_chain(&transforms_50))
    });

    let parent = Transform {
        translate_x: 0.1,
        scale_x: 2.0,
        rotation: 30.0,
        opacity: 0.5,
        ..Transform::default()
    };
    let child = Transform {
        translate_x: 0.2,
        scale_x: 3.0,
        rotation: 45.0,
        opacity: 0.8,
        ..Transform::default()
    };
    group.bench_function("compose_parent_child", |b| {
        b.iter(|| TransformComposer::compose_parent_child(&parent, &child))
    });

    // Identity skip
    let mut id_chain: Vec<Transform> = (0..50).map(|_| Transform::default()).collect();
    id_chain.push(Transform {
        translate_x: 0.5,
        ..Transform::default()
    });
    group.bench_function("compose_skipping_identities_51", |b| {
        b.iter(|| TransformComposer::compose_skipping_identities(&id_chain))
    });

    group.finish();
}

fn bench_matrix_operations(c: &mut Criterion) {
    let mut group = c.benchmark_group("matrix_operations");

    let m1 = TransformMatrix::rotation(45.0);
    let m2 = TransformMatrix::scaling(2.0, 3.0);
    group.bench_function("multiply", |b| b.iter(|| m1.multiply(&m2)));

    let t = Transform {
        translate_x: 0.1,
        translate_y: 0.2,
        scale_x: 1.5,
        scale_y: 2.0,
        rotation: 30.0,
        opacity: 0.8,
        ..Transform::default()
    };
    group.bench_function("from_transform", |b| {
        b.iter(|| TransformMatrix::from_transform(&t))
    });

    group.finish();
}

fn bench_compute_frame_transform(c: &mut Criterion) {
    use renderer_core::project::CameraMotion;

    let mut group = c.benchmark_group("compute_frame_transform");

    let motion = CameraMotion {
        motion_type: "ken-burns-slow-in".into(),
        easing: None,
        keyframes: None,
    };
    group.bench_function("ken_burns_slow_in", |b| {
        b.iter(|| renderer_motion::compute::compute_frame_transform(&motion, 360, 720, 24))
    });

    let static_motion = CameraMotion {
        motion_type: "static".into(),
        easing: None,
        keyframes: None,
    };
    group.bench_function("static_motion", |b| {
        b.iter(|| renderer_motion::compute::compute_frame_transform(&static_motion, 360, 720, 24))
    });

    group.finish();
}

criterion_group!(
    benches,
    bench_motion_engine_evaluate,
    bench_motion_engine_evaluate_many,
    bench_interpolator,
    bench_easing,
    bench_composition,
    bench_matrix_operations,
    bench_compute_frame_transform,
);

criterion_main!(benches);
