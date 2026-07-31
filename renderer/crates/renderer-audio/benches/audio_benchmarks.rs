//! Criterion benchmarks for `renderer-audio`.
//!
//! Run with: `cargo bench -p renderer-audio`

use criterion::{criterion_group, criterion_main, Criterion};
use renderer_audio::engine::AudioEngine;
use renderer_audio::format::{DuckConfig, FadeSpec, GainSpec, TimeRange};
use std::path::{Path, PathBuf};

// ── Helpers ──────────────────────────────────────────────────────────

/// Generates a test audio file using FFmpeg.
fn generate_test_audio(dir: &Path, duration_secs: f64) -> PathBuf {
    let path = dir.join(format!("bench_{duration_secs}s.wav"));
    let status = std::process::Command::new("ffmpeg")
        .args([
            "-y",
            "-f",
            "lavfi",
            "-i",
            &format!("sine=frequency=440:duration={duration_secs}"),
            "-ar",
            "44100",
            "-ac",
            "2",
            &path.to_string_lossy(),
        ])
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .expect("Failed to spawn FFmpeg for benchmark audio generation");
    assert!(status.success(), "FFmpeg benchmark audio generation failed");
    path
}

/// Create engine (panics if FFmpeg not available — benchmarks require it).
fn engine() -> AudioEngine {
    AudioEngine::new().expect("FFmpeg not found on system PATH")
}

// ── Probe Benchmarks ─────────────────────────────────────────────────

fn bench_probe(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small = generate_test_audio(dir.path(), 1.0);
    let medium = generate_test_audio(dir.path(), 10.0);
    let large = generate_test_audio(dir.path(), 60.0);

    c.bench_function("probe_small_1s", |b| {
        b.iter(|| eng.probe(&small).expect("probe failed"));
    });

    c.bench_function("probe_medium_10s", |b| {
        b.iter(|| eng.probe(&medium).expect("probe failed"));
    });

    c.bench_function("probe_large_60s", |b| {
        b.iter(|| eng.probe(&large).expect("probe failed"));
    });
}

// ── Trim Benchmarks ──────────────────────────────────────────────────

fn bench_trim(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small = generate_test_audio(dir.path(), 1.0);
    let medium = generate_test_audio(dir.path(), 10.0);
    let large = generate_test_audio(dir.path(), 60.0);

    c.bench_function("trim_small_1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("trim_bench_{}", rand_id()));
            let range = TimeRange::new(0.0, 0.5).expect("valid range");
            eng.trim(&small, &range, &out).expect("trim failed");
        });
    });

    c.bench_function("trim_medium_10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("trim_bench_{}", rand_id()));
            let range = TimeRange::new(2.0, 7.0).expect("valid range");
            eng.trim(&medium, &range, &out).expect("trim failed");
        });
    });

    c.bench_function("trim_large_60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("trim_bench_{}", rand_id()));
            let range = TimeRange::new(10.0, 50.0).expect("valid range");
            eng.trim(&large, &range, &out).expect("trim failed");
        });
    });
}

// ── Concat Benchmarks ────────────────────────────────────────────────

fn bench_concat(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small_a = generate_test_audio(dir.path(), 1.0);
    let small_b = generate_test_audio(dir.path(), 1.0);
    let medium_a = generate_test_audio(dir.path(), 5.0);
    let medium_b = generate_test_audio(dir.path(), 5.0);
    let large_a = generate_test_audio(dir.path(), 30.0);
    let large_b = generate_test_audio(dir.path(), 30.0);

    c.bench_function("concat_small_2x1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("concat_bench_{}", rand_id()));
            eng.concat(&[&small_a, &small_b], &out)
                .expect("concat failed");
        });
    });

    c.bench_function("concat_medium_2x5s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("concat_bench_{}", rand_id()));
            eng.concat(&[&medium_a, &medium_b], &out)
                .expect("concat failed");
        });
    });

    c.bench_function("concat_large_2x30s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("concat_bench_{}", rand_id()));
            eng.concat(&[&large_a, &large_b], &out)
                .expect("concat failed");
        });
    });
}

// ── Gain Benchmarks ──────────────────────────────────────────────────

fn bench_gain(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small = generate_test_audio(dir.path(), 1.0);
    let medium = generate_test_audio(dir.path(), 10.0);
    let large = generate_test_audio(dir.path(), 60.0);

    let spec = GainSpec::new(-6.0).expect("valid gain");

    c.bench_function("gain_small_1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("gain_bench_{}", rand_id()));
            eng.gain(&small, &spec, &out).expect("gain failed");
        });
    });

    c.bench_function("gain_medium_10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("gain_bench_{}", rand_id()));
            eng.gain(&medium, &spec, &out).expect("gain failed");
        });
    });

    c.bench_function("gain_large_60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("gain_bench_{}", rand_id()));
            eng.gain(&large, &spec, &out).expect("gain failed");
        });
    });
}

// ── Silence Benchmarks ───────────────────────────────────────────────

fn bench_silence(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    c.bench_function("silence_small_1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("silence_bench_{}", rand_id()));
            eng.generate_silence(1.0, 44100, 2, &out)
                .expect("silence failed");
        });
    });

    c.bench_function("silence_medium_10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("silence_bench_{}", rand_id()));
            eng.generate_silence(10.0, 44100, 2, &out)
                .expect("silence failed");
        });
    });

    c.bench_function("silence_large_60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("silence_bench_{}", rand_id()));
            eng.generate_silence(60.0, 44100, 2, &out)
                .expect("silence failed");
        });
    });
}

// ── Resample Benchmarks ──────────────────────────────────────────────

fn bench_resample(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small = generate_test_audio(dir.path(), 1.0);
    let medium = generate_test_audio(dir.path(), 10.0);
    let large = generate_test_audio(dir.path(), 60.0);

    c.bench_function("resample_small_1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("resample_bench_{}", rand_id()));
            eng.resample(&small, 48000, &out).expect("resample failed");
        });
    });

    c.bench_function("resample_medium_10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("resample_bench_{}", rand_id()));
            eng.resample(&medium, 48000, &out).expect("resample failed");
        });
    });

    c.bench_function("resample_large_60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("resample_bench_{}", rand_id()));
            eng.resample(&large, 48000, &out).expect("resample failed");
        });
    });
}

// ── Mix Benchmarks ───────────────────────────────────────────────────

fn bench_mix(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small_a = generate_test_audio(dir.path(), 1.0);
    let small_b = generate_test_audio(dir.path(), 1.0);
    let medium_a = generate_test_audio(dir.path(), 10.0);
    let medium_b = generate_test_audio(dir.path(), 10.0);
    let large_a = generate_test_audio(dir.path(), 60.0);
    let large_b = generate_test_audio(dir.path(), 60.0);

    c.bench_function("mix_small_2x1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("mix_bench_{}", rand_id()));
            eng.mix(&[(&small_a, 0.0), (&small_b, -3.0)], &out)
                .expect("mix failed");
        });
    });

    c.bench_function("mix_medium_2x10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("mix_bench_{}", rand_id()));
            eng.mix(&[(&medium_a, 0.0), (&medium_b, -3.0)], &out)
                .expect("mix failed");
        });
    });

    c.bench_function("mix_large_2x60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("mix_bench_{}", rand_id()));
            eng.mix(&[(&large_a, 0.0), (&large_b, -3.0)], &out)
                .expect("mix failed");
        });
    });
}

// ── Duck Benchmarks ──────────────────────────────────────────────────

fn bench_duck(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let config = DuckConfig::default();

    let small_music = generate_test_audio(dir.path(), 1.0);
    let small_narration = generate_test_audio(dir.path(), 0.5);
    let medium_music = generate_test_audio(dir.path(), 10.0);
    let medium_narration = generate_test_audio(dir.path(), 5.0);
    let large_music = generate_test_audio(dir.path(), 60.0);
    let large_narration = generate_test_audio(dir.path(), 30.0);

    c.bench_function("duck_small_1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("duck_bench_{}", rand_id()));
            eng.duck(&small_music, &small_narration, &config, &out)
                .expect("duck failed");
        });
    });

    c.bench_function("duck_medium_10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("duck_bench_{}", rand_id()));
            eng.duck(&medium_music, &medium_narration, &config, &out)
                .expect("duck failed");
        });
    });

    c.bench_function("duck_large_60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("duck_bench_{}", rand_id()));
            eng.duck(&large_music, &large_narration, &config, &out)
                .expect("duck failed");
        });
    });
}

// ── Fade Benchmarks ──────────────────────────────────────────────────

fn bench_fade(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let small = generate_test_audio(dir.path(), 1.0);
    let medium = generate_test_audio(dir.path(), 10.0);
    let large = generate_test_audio(dir.path(), 60.0);

    let spec = FadeSpec::new(0.5, 0.5).expect("valid fade");
    let large_spec = FadeSpec::new(5.0, 5.0).expect("valid fade");

    c.bench_function("fade_small_1s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("fade_bench_{}", rand_id()));
            eng.fade(&small, &spec, &out).expect("fade failed");
        });
    });

    c.bench_function("fade_medium_10s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("fade_bench_{}", rand_id()));
            eng.fade(&medium, &spec, &out).expect("fade failed");
        });
    });

    c.bench_function("fade_large_60s", |b| {
        b.iter(|| {
            let out = dir.path().join(format!("fade_bench_{}", rand_id()));
            eng.fade(&large, &large_spec, &out).expect("fade failed");
        });
    });
}

// ── Utility ──────────────────────────────────────────────────────────

/// Simple counter for unique output filenames.
use std::sync::atomic::{AtomicU64, Ordering};
static COUNTER: AtomicU64 = AtomicU64::new(0);

fn rand_id() -> u64 {
    COUNTER.fetch_add(1, Ordering::Relaxed)
}

// ── Criterion Groups ─────────────────────────────────────────────────

criterion_group!(
    benches,
    bench_probe,
    bench_trim,
    bench_concat,
    bench_gain,
    bench_silence,
    bench_resample,
    bench_mix,
    bench_duck,
    bench_fade,
);

criterion_main!(benches);
