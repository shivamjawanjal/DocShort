//! Criterion benchmarks for the Exporter crate.
//!
//! Benchmarks measure latency and throughput of:
//! - `Exporter::new()` — construction and encoder initialization
//! - `write_frame()` — frame encoding throughput
//! - `write_audio()` — audio encoding throughput
//! - `finalize()` — full pipeline finalization
//! - `verify_output()` — file verification (ffprobe)
//! - Sidecar generation (AITL copy, render log write)
//! - `ExportReport` serialization (JSON)
//!
//! All benchmarks attempt to use real FFmpeg when available, but
//! gracefully handle its absence by benchmarking only the structural
//! code paths.

use std::path::{Path, PathBuf};
use std::time::Duration;

use criterion::{black_box, criterion_group, criterion_main, BatchSize, Criterion, SamplingMode};

// We use the test common module for frame/PCM generation
use renderer_encoder::codec::{AudioCodec, VideoCodec};
use renderer_encoder::config::EncoderConfig;
use renderer_encoder::container::ContainerFormat;
use renderer_exporter::config::ExportConfig;
use renderer_exporter::exporter::Exporter;
use renderer_exporter::report::{ExportReport, RenderReport};
use renderer_exporter::sidecar;
use renderer_exporter::verify;

fn ffmpeg_available() -> bool {
    which::which("ffmpeg").is_ok()
}

fn test_export_config(output_path: &Path) -> ExportConfig {
    let mut encoder = EncoderConfig::new(VideoCodec::H264, AudioCodec::AAC, ContainerFormat::MP4);
    encoder.video.width = 320;
    encoder.video.height = 240;
    encoder.video.fps = 10;
    encoder.video.crf = 30;
    ExportConfig::with_encoder(encoder, output_path.to_path_buf())
}

fn generate_rgba_frame(width: u32, height: u32, color: [u8; 4]) -> Vec<u8> {
    let pixel_count = (width as usize).checked_mul(height as usize).unwrap();
    let size = pixel_count.checked_mul(4).unwrap();
    let mut buf = Vec::with_capacity(size);
    for _ in 0..pixel_count {
        buf.extend_from_slice(&color);
    }
    buf
}

fn generate_test_pcm(
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    frequency: f64,
) -> Vec<u8> {
    let total_samples = (duration_secs * sample_rate as f64).ceil() as usize;
    let num_frames = total_samples.max(1);
    let mut buf = Vec::with_capacity(num_frames * channels as usize * 4);
    for i in 0..num_frames {
        let t = i as f64 / sample_rate as f64;
        let sample = (2.0 * std::f64::consts::PI * frequency * t).sin() as f32;
        let bytes = sample.to_le_bytes();
        for _ in 0..channels {
            buf.extend_from_slice(&bytes);
        }
    }
    buf
}

// ===========================================================================
// Exporter::new() benchmark
// ===========================================================================

fn bench_exporter_new(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");

    let mut group = c.benchmark_group("exporter_new");
    group.sampling_mode(SamplingMode::Auto);
    group.measurement_time(Duration::from_secs(5));
    group.warm_up_time(Duration::from_secs(2));

    if ffmpeg_available() {
        group.bench_function("with_ffmpeg", |b| {
            b.iter_batched(
                || {
                    let output = dir.path().join("bench_new_ff.mp4");
                    test_export_config(&output)
                },
                |config| {
                    let exporter = Exporter::new(config);
                    black_box(exporter)
                },
                BatchSize::SmallInput,
            )
        });
    } else {
        group.bench_function("without_ffmpeg", |b| {
            b.iter_batched(
                || {
                    let output = dir.path().join("bench_new_noff.mp4");
                    test_export_config(&output)
                },
                |config| {
                    let exporter = Exporter::new(config);
                    black_box(exporter)
                },
                BatchSize::SmallInput,
            )
        });
    }
    group.finish();
}

// ===========================================================================
// write_frame() benchmark
// ===========================================================================

fn bench_write_frame(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");

    let mut group = c.benchmark_group("write_frame");
    group.sampling_mode(SamplingMode::Auto);
    group.measurement_time(Duration::from_secs(5));
    group.warm_up_time(Duration::from_secs(2));

    if ffmpeg_available() {
        group.bench_function("single_frame_320x240", |b| {
            b.iter_batched(
                || {
                    let output = dir.path().join("bench_frame.mp4");
                    let config = test_export_config(&output);
                    let exporter = Exporter::new(config).expect("new");
                    let frame = generate_rgba_frame(320, 240, [0; 4]);
                    (exporter, frame)
                },
                |(mut exporter, frame)| {
                    let result = exporter.write_frame(&frame);
                    // Cancel to clean up
                    exporter.cancel();
                    black_box(result)
                },
                BatchSize::SmallInput,
            )
        });
    }

    group.finish();
}

// ===========================================================================
// write_audio() benchmark
// ===========================================================================

fn bench_write_audio(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");

    let mut group = c.benchmark_group("write_audio");
    group.sampling_mode(SamplingMode::Auto);
    group.measurement_time(Duration::from_secs(5));
    group.warm_up_time(Duration::from_secs(2));

    if ffmpeg_available() {
        group.bench_function("short_audio_0_1s", |b| {
            b.iter_batched(
                || {
                    let output = dir.path().join("bench_audio.mp4");
                    let config = test_export_config(&output);
                    let exporter = Exporter::new(config).expect("new");
                    let pcm = generate_test_pcm(0.1, 44100, 2, 440.0);
                    (exporter, pcm)
                },
                |(mut exporter, pcm)| {
                    let result = exporter.write_audio(&pcm);
                    exporter.cancel();
                    black_box(result)
                },
                BatchSize::SmallInput,
            )
        });
    }

    group.finish();
}

// ===========================================================================
// finalize() benchmark
// ===========================================================================

fn bench_finalize(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");

    let mut group = c.benchmark_group("finalize");
    group.sampling_mode(SamplingMode::Auto);
    group.measurement_time(Duration::from_secs(5));
    group.warm_up_time(Duration::from_secs(2));

    if ffmpeg_available() {
        group.bench_function("zero_frames", |b| {
            b.iter_batched(
                || {
                    let output = dir.path().join("bench_finalize.mp4");
                    let config = test_export_config(&output);
                    Exporter::new(config).expect("new")
                },
                |exporter| {
                    let result = exporter.finalize();
                    black_box(result)
                },
                BatchSize::SmallInput,
            )
        });
    }

    group.finish();
}

// ===========================================================================
// verify_output() benchmark
// ===========================================================================

fn bench_verify_output(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");
    let existing_file = dir.path().join("existing.mp4");
    std::fs::write(&existing_file, b"fake video data for benchmarking").unwrap();

    let mut group = c.benchmark_group("verify_output");
    group.sampling_mode(SamplingMode::Auto);
    group.measurement_time(Duration::from_secs(5));
    group.warm_up_time(Duration::from_secs(2));

    group.bench_function("existing_nonempty_file", |b| {
        b.iter(|| {
            let result = verify::verify_output(black_box(&existing_file));
            black_box(result)
        })
    });

    group.bench_function("without_ffprobe", |b| {
        // Creating a temp file and verifying it
        b.iter_batched(
            || {
                let f = dir.path().join("verify_no_probe.mp4");
                std::fs::write(&f, b"some data").unwrap();
                f
            },
            |path| {
                let result = verify::verify_output(black_box(&path));
                black_box(result)
            },
            BatchSize::SmallInput,
        )
    });

    group.finish();
}

// ===========================================================================
// Sidecar generation benchmarks
// ===========================================================================

fn bench_sidecar(c: &mut Criterion) {
    let dir = tempfile::tempdir().expect("temp dir");

    let mut group = c.benchmark_group("sidecar");

    group.bench_function("write_render_log", |b| {
        let mut report = RenderReport::new("output.mp4");
        report.frame_count = 240;
        report.resolution = "1920x1080".into();
        report.record_stage("parse", 10);
        report.record_stage("render", 500);
        report.record_stage("encode", 200);

        let output_path = dir.path().join("video.mp4");
        b.iter(|| {
            let result = sidecar::write_render_log(black_box(&output_path), black_box(&report));
            let _ = std::fs::remove_file(output_path.with_extension("render-log.json"));
            black_box(result)
        })
    });

    group.bench_function("write_aitl_sidecar", |b| {
        let aitl_path = dir.path().join("source.aitl.json");
        std::fs::write(&aitl_path, r#"{"project":"test"}"#).unwrap();
        let output_path = dir.path().join("video.mp4");

        b.iter(|| {
            let result =
                sidecar::write_aitl_sidecar(black_box(&output_path), black_box(&aitl_path));
            let _ = std::fs::remove_file(output_path.with_extension("aitl.json"));
            black_box(result)
        })
    });

    group.finish();
}

// ===========================================================================
// Report serialization benchmarks
// ===========================================================================

fn bench_report_serialization(c: &mut Criterion) {
    let mut group = c.benchmark_group("report_serialization");

    // Build a populated ExportReport
    let mut report = ExportReport::new(
        PathBuf::from("output.mp4"),
        1920,
        1080,
        24,
        "h264".into(),
        "aac".into(),
        "mp4".into(),
    );
    report.total_frames = 240;
    report.file_size_bytes = 5_000_000;
    report.set_duration(10.0);
    report.set_bitrates(4_000_000.0, 192_000.0);
    report.record_stage("video_encode", 500);
    report.record_stage("audio_encode", 200);
    report.record_stage("mux", 100);
    report.record_stage("verify", 50);
    report.record_stage("sidecar", 20);
    report.add_warning("Verification probe unavailable".into());
    report.add_warning("Sidecar write skipped: read-only".into());

    group.bench_function("export_report_to_json", |b| {
        b.iter(|| {
            let json = report.to_json();
            black_box(json)
        })
    });

    group.bench_function("export_report_serialize", |b| {
        b.iter(|| {
            let json = serde_json::to_string(black_box(&report));
            black_box(json)
        })
    });

    // Build a populated RenderReport
    let mut render_report = RenderReport::new("output.mp4");
    render_report.frame_count = 240;
    render_report.resolution = "1920x1080".into();
    render_report.record_stage("parse", 10);
    render_report.record_stage("render", 500);

    group.bench_function("render_report_to_json", |b| {
        b.iter(|| {
            let json = render_report.to_json();
            black_box(json)
        })
    });

    group.finish();
}

// ===========================================================================
// Criterion configuration
// ===========================================================================

criterion_group!(
    name = exporter_benches;
    config = Criterion::default()
        .significance_level(0.05)
        .sample_size(10)
        .noise_threshold(0.1);
    targets =
        bench_exporter_new,
        bench_write_frame,
        bench_write_audio,
        bench_finalize,
        bench_verify_output,
        bench_sidecar,
        bench_report_serialization,
);

criterion_main!(exporter_benches);
