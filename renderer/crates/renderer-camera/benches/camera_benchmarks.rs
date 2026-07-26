//! Criterion benchmarks for `renderer-camera`.
//!
//! Run with: `cargo bench -p renderer-camera`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_camera::engine::CameraEngine;
use renderer_camera::interpolation::CameraInterpolation;
use renderer_camera::models::{CameraKeyframe, CameraMovementType, CameraPath, CameraState};
use renderer_camera::presets::CameraPresets;
use renderer_camera::transforms::TransformBuilder;
use renderer_camera::validator::CameraValidator;

// ── Helpers ──────────────────────────────────────────────────────────

fn ken_burns_path(duration: f64) -> CameraPath {
    CameraPresets::ken_burns_slow_in(duration)
}

fn drift_path(duration: f64) -> CameraPath {
    CameraPresets::drift(duration)
}

fn multi_keyframe_path(count: usize) -> CameraPath {
    let keyframes: Vec<CameraKeyframe> = (0..count)
        .map(|i| {
            CameraKeyframe::new(
                i as f64 * 0.1,
                [0.5 + (i as f64 * 0.001), 0.5 - (i as f64 * 0.001)],
                1.0 + (i as f64 * 0.005),
                i as f64 * 0.5,
            )
        })
        .collect();
    CameraPath::new(CameraMovementType::Custom, keyframes)
}

fn states_chain(n: usize) -> Vec<CameraState> {
    (0..n)
        .map(|i| CameraState::new([0.5, 0.5], 1.0 + (i as f64 * 0.02), i as f64 * 2.0))
        .collect()
}

// ── Benchmarks ───────────────────────────────────────────────────────

fn bench_engine_evaluate(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_engine_evaluate");

    let path = ken_burns_path(3.0);
    group.bench_function("ken_burns_slow_in", |b| {
        b.iter(|| CameraEngine::evaluate(&path, 1.5))
    });

    let path = drift_path(5.0);
    group.bench_function("drift", |b| b.iter(|| CameraEngine::evaluate(&path, 2.5)));

    let path = CameraPresets::static_preset();
    group.bench_function("static", |b| b.iter(|| CameraEngine::evaluate(&path, 0.0)));

    group.finish();
}

fn bench_engine_evaluate_many(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_engine_evaluate_many");
    let path = ken_burns_path(10.0);

    for count in [10, 100, 1000] {
        let times: Vec<f64> = (0..count).map(|i| i as f64 / count as f64 * 10.0).collect();
        group.bench_with_input(format!("{count}_points"), &times, |b, times| {
            b.iter(|| CameraEngine::evaluate_many(&path, times))
        });
    }

    group.finish();
}

fn bench_interpolation(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_interpolation");

    let path = ken_burns_path(3.0);
    group.bench_function("interpolate", |b| {
        b.iter(|| CameraInterpolation::interpolate(&path, 1.5))
    });

    group.bench_function("interpolate_at_frame", |b| {
        b.iter(|| CameraInterpolation::interpolate_at_frame(&path, 36, 24.0))
    });

    let path = multi_keyframe_path(50);
    group.bench_function("interpolate_50_keyframes", |b| {
        b.iter(|| CameraInterpolation::interpolate(&path, 2.5))
    });

    group.finish();
}

fn bench_interpolation_many(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_interpolation_many");
    let path = ken_burns_path(10.0);

    for count in [10, 100, 1000] {
        let times: Vec<f64> = (0..count).map(|i| i as f64 / count as f64 * 10.0).collect();
        group.bench_with_input(format!("{count}_points"), &times, |b, times| {
            b.iter(|| CameraInterpolation::interpolate_many(&path, times))
        });
    }

    group.finish();
}

fn bench_transforms(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_transforms");

    let state = CameraState::new([0.5, 0.5], 2.0, 45.0);
    group.bench_function("from_camera_state", |b| {
        b.iter(|| TransformBuilder::from_camera_state(&state))
    });

    group.bench_function("state_to_transform", |b| {
        b.iter(|| TransformBuilder::state_to_transform(&state))
    });

    let states_3 = states_chain(3);
    group.bench_function("compose_3_states", |b| {
        b.iter(|| TransformBuilder::compose(&states_3))
    });

    let states_10 = states_chain(10);
    group.bench_function("compose_10_states", |b| {
        b.iter(|| TransformBuilder::compose(&states_10))
    });

    group.finish();
}

fn bench_presets(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_presets");

    group.bench_function("resolve_ken_burns", |b| {
        b.iter(|| CameraPresets::resolve("ken-burns-slow-in", 3.0, 24.0))
    });

    group.bench_function("resolve_all_presets", |b| {
        b.iter(|| {
            for name in CameraPresets::known_preset_names() {
                let _ = CameraPresets::resolve(name, 3.0, 24.0);
            }
        })
    });

    group.finish();
}

fn bench_validation(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_validation");

    let path = ken_burns_path(3.0);
    group.bench_function("validate_camera_path", |b| {
        b.iter(|| CameraValidator::validate_camera_path(&path))
    });

    let path = multi_keyframe_path(50);
    group.bench_function("validate_50_keyframes", |b| {
        b.iter(|| CameraValidator::validate_camera_path(&path))
    });

    let state = CameraState::new([0.5, 0.5], 2.0, 45.0);
    group.bench_function("validate_camera_state", |b| {
        b.iter(|| CameraValidator::validate_camera_state(&state))
    });

    group.finish();
}

fn bench_matrix_operations(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_matrix_operations");

    let m1 = renderer_camera::models::CameraMatrix::rotation(45.0);
    let m2 = renderer_camera::models::CameraMatrix::scaling(2.0, 3.0);
    group.bench_function("multiply", |b| b.iter(|| m1.multiply(&m2)));

    let m = renderer_camera::models::CameraMatrix::rotation(30.0);
    group.bench_function("apply_point", |b| b.iter(|| m.apply_point(0.5, 0.5)));

    group.bench_function("determinant", |b| b.iter(|| m.determinant()));

    let state = CameraState::new([0.3, 0.7], 1.5, 30.0);
    group.bench_function("from_state", |b| {
        b.iter(|| renderer_camera::models::CameraMatrix::from_state(&state))
    });

    group.finish();
}

fn bench_evaluate_transform(c: &mut Criterion) {
    let mut group = c.benchmark_group("camera_evaluate_transform");

    let path = ken_burns_path(3.0);
    group.bench_function("evaluate_transform", |b| {
        b.iter(|| CameraEngine::evaluate_transform(&path, 1.5))
    });

    group.finish();
}

criterion_group!(
    benches,
    bench_engine_evaluate,
    bench_engine_evaluate_many,
    bench_interpolation,
    bench_interpolation_many,
    bench_transforms,
    bench_presets,
    bench_validation,
    bench_matrix_operations,
    bench_evaluate_transform,
);

criterion_main!(benches);
