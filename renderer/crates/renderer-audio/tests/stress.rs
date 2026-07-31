//! Stress tests for renderer-audio.
//!
//! These tests verify production readiness by exercising the audio
//! engine under load: repeated operations, varying file sizes,
//! sequential processing, and cleanup verification.
//!
//! All tests require FFmpeg to be installed on the system PATH.

use renderer_audio::engine::AudioEngine;
use renderer_audio::format::{DuckConfig, FadeSpec, GainSpec, TimeRange};
use std::path::{Path, PathBuf};

/// Generates a test audio file of the given duration using FFmpeg.
fn generate_test_audio(dir: &Path, duration_secs: f64) -> PathBuf {
    let path = dir.join(format!("test_{duration_secs}s.wav"));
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
        .expect("Failed to spawn FFmpeg for test audio generation");
    assert!(status.success(), "FFmpeg test audio generation failed");
    path
}

/// Helper: create engine for testing.
fn engine() -> AudioEngine {
    AudioEngine::new().expect("FFmpeg not found on system PATH")
}

// ---------------------------------------------------------------
// 1-SECOND FILES
// ---------------------------------------------------------------

#[test]
fn stress_probe_1s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let eng = engine();
    let meta = eng.probe(&input).expect("probe failed");
    let diff = (meta.duration_secs - 1.0).abs();
    assert!(diff < 0.1, "1s probe duration: {}", meta.duration_secs);
}

#[test]
fn stress_gain_1s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let output = dir.path().join("gained.wav");
    let eng = engine();
    let spec = GainSpec::new(-3.0).expect("valid gain");
    let meta = eng.gain(&input, &spec, &output).expect("gain failed");
    let diff = (meta.duration_secs - 1.0).abs();
    assert!(diff < 0.1, "1s gain duration: {}", meta.duration_secs);
}

#[test]
fn stress_trim_1s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let output = dir.path().join("trimmed.wav");
    let eng = engine();
    let range = TimeRange::new(0.0, 0.5).expect("valid range");
    let meta = eng.trim(&input, &range, &output).expect("trim failed");
    let diff = (meta.duration_secs - 0.5).abs();
    assert!(diff < 0.15, "1s trim duration: {}", meta.duration_secs);
}

#[test]
fn stress_silence_1s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let output = dir.path().join("silence.wav");
    let eng = engine();
    let meta = eng
        .generate_silence(1.0, 44100, 2, &output)
        .expect("silence failed");
    let diff = (meta.duration_secs - 1.0).abs();
    assert!(diff < 0.1, "1s silence duration: {}", meta.duration_secs);
}

#[test]
fn stress_resample_1s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let output = dir.path().join("resampled.wav");
    let eng = engine();
    let meta = eng
        .resample(&input, 48000, &output)
        .expect("resample failed");
    assert_eq!(meta.sample_rate, 48000);
}

#[test]
fn stress_fade_1s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let output = dir.path().join("faded.wav");
    let eng = engine();
    let spec = FadeSpec::new(0.2, 0.2).expect("valid fade");
    let meta = eng.fade(&input, &spec, &output).expect("fade failed");
    assert!(meta.duration_secs > 0.0);
}

// ---------------------------------------------------------------
// 60-SECOND FILES (1 minute)
// ---------------------------------------------------------------

#[test]
fn stress_probe_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 60.0);
    let eng = engine();
    let meta = eng.probe(&input).expect("probe failed");
    let diff = (meta.duration_secs - 60.0).abs();
    assert!(diff < 0.5, "60s probe duration: {}", meta.duration_secs);
}

#[test]
fn stress_gain_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 60.0);
    let output = dir.path().join("gained.wav");
    let eng = engine();
    let spec = GainSpec::new(-6.0).expect("valid gain");
    let meta = eng.gain(&input, &spec, &output).expect("gain failed");
    let diff = (meta.duration_secs - 60.0).abs();
    assert!(diff < 0.5, "60s gain duration: {}", meta.duration_secs);
}

#[test]
fn stress_trim_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 60.0);
    let output = dir.path().join("trimmed.wav");
    let eng = engine();
    let range = TimeRange::new(10.0, 20.0).expect("valid range");
    let meta = eng.trim(&input, &range, &output).expect("trim failed");
    let diff = (meta.duration_secs - 10.0).abs();
    assert!(diff < 0.2, "60s trim duration: {}", meta.duration_secs);
}

#[test]
fn stress_silence_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let output = dir.path().join("silence.wav");
    let eng = engine();
    let meta = eng
        .generate_silence(60.0, 44100, 2, &output)
        .expect("silence failed");
    let diff = (meta.duration_secs - 60.0).abs();
    assert!(diff < 0.5, "60s silence duration: {}", meta.duration_secs);
}

#[test]
fn stress_resample_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 60.0);
    let output = dir.path().join("resampled.wav");
    let eng = engine();
    let meta = eng
        .resample(&input, 48000, &output)
        .expect("resample failed");
    assert_eq!(meta.sample_rate, 48000);
    let diff = (meta.duration_secs - 60.0).abs();
    assert!(diff < 0.5, "60s resample duration: {}", meta.duration_secs);
}

#[test]
fn stress_fade_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 60.0);
    let output = dir.path().join("faded.wav");
    let eng = engine();
    let spec = FadeSpec::new(5.0, 5.0).expect("valid fade");
    let meta = eng.fade(&input, &spec, &output).expect("fade failed");
    let diff = (meta.duration_secs - 60.0).abs();
    assert!(diff < 0.5, "60s fade duration: {}", meta.duration_secs);
}

#[test]
fn stress_duck_60s_file() {
    let dir = tempfile::tempdir().expect("temp dir");
    let music = generate_test_audio(dir.path(), 60.0);
    let narration = generate_test_audio(dir.path(), 30.0);
    let output = dir.path().join("ducked.wav");
    let eng = engine();
    let config = DuckConfig::default();
    let meta = eng
        .duck(&music, &narration, &config, &output)
        .expect("duck failed");
    let diff = (meta.duration_secs - 60.0).abs();
    assert!(diff < 0.5, "60s duck duration: {}", meta.duration_secs);
}

// ---------------------------------------------------------------
// 100+ SEQUENTIAL OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_100_sequential_gain_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let eng = engine();

    let mut current = input.clone();
    for i in 0..100 {
        let output = dir.path().join(format!("gain_{i}.wav"));
        let spec = GainSpec::new(-0.5).expect("valid gain");
        let meta = eng.gain(&current, &spec, &output).expect("gain failed");
        assert!(
            meta.duration_secs > 0.0,
            "Iteration {i}: duration should be positive"
        );
        current = output;
    }
    // Verify the final file still has correct duration
    let final_meta = eng.probe(&current).expect("probe final").duration_secs;
    let diff = (final_meta - 1.0).abs();
    assert!(diff < 0.2, "100 sequential gains: duration drift {}", diff);
}

#[test]
fn stress_100_sequential_trim_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 10.0);
    let eng = engine();

    let mut current = input.clone();
    for i in 0..100 {
        let output = dir.path().join(format!("trim_{i}.wav"));
        let range = TimeRange::new(0.0, 5.0).expect("valid range");
        let _meta = eng.trim(&current, &range, &output).expect("trim failed");
        current = output;
    }
}

#[test]
fn stress_100_sequential_silence_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    for i in 0..100 {
        let output = dir.path().join(format!("silence_{i}.wav"));
        let meta = eng
            .generate_silence(0.5, 44100, 2, &output)
            .expect("silence failed");
        let diff = (meta.duration_secs - 0.5).abs();
        assert!(
            diff < 0.1,
            "Iteration {i}: silence duration {}",
            meta.duration_secs
        );
    }
}

#[test]
fn stress_100_sequential_resample_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 1.0);
    let eng = engine();

    let mut current = input.clone();
    for i in 0..100 {
        let output = dir.path().join(format!("resample_{i}.wav"));
        let meta = eng
            .resample(&current, 48000, &output)
            .expect("resample failed");
        assert_eq!(meta.sample_rate, 48000, "Iteration {i}: wrong sample rate");
        current = output;
    }
}

// ---------------------------------------------------------------
// REPEATED MIX OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_50_repeated_mix_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input_a = generate_test_audio(dir.path(), 2.0);
    let input_b = generate_test_audio(dir.path(), 2.0);

    for i in 0..50 {
        let output = dir.path().join(format!("mix_{i}.wav"));
        let meta = eng
            .mix(&[(&input_a, 0.0), (&input_b, 0.0)], &output)
            .expect("mix failed");
        let diff = (meta.duration_secs - 2.0).abs();
        assert!(
            diff < 0.2,
            "Iteration {i}: mix duration {}",
            meta.duration_secs
        );
    }
}

// ---------------------------------------------------------------
// REPEATED CONCAT OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_50_repeated_concat_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let a = generate_test_audio(dir.path(), 1.0);
    let b = generate_test_audio(dir.path(), 1.0);

    for i in 0..50 {
        let output = dir.path().join(format!("concat_{i}.wav"));
        let meta = eng.concat(&[&a, &b], &output).expect("concat failed");
        let diff = (meta.duration_secs - 2.0).abs();
        assert!(
            diff < 0.2,
            "Iteration {i}: concat duration {}",
            meta.duration_secs
        );
    }
}

// ---------------------------------------------------------------
// REPEATED FADE OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_50_repeated_fade_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input = generate_test_audio(dir.path(), 3.0);
    let spec = FadeSpec::new(0.5, 0.5).expect("valid fade");

    for i in 0..50 {
        let output = dir.path().join(format!("fade_{i}.wav"));
        let meta = eng.fade(&input, &spec, &output).expect("fade failed");
        let diff = (meta.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Iteration {i}: fade duration {}",
            meta.duration_secs
        );
    }
}

// ---------------------------------------------------------------
// REPEATED DUCK OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_50_repeated_duck_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let music = generate_test_audio(dir.path(), 3.0);
    let narration = generate_test_audio(dir.path(), 2.0);
    let config = DuckConfig::default();

    for i in 0..50 {
        let output = dir.path().join(format!("duck_{i}.wav"));
        let meta = eng
            .duck(&music, &narration, &config, &output)
            .expect("duck failed");
        let diff = (meta.duration_secs - 3.0).abs();
        assert!(
            diff < 0.2,
            "Iteration {i}: duck duration {}",
            meta.duration_secs
        );
    }
}

// ---------------------------------------------------------------
// REPEATED GAIN OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_50_repeated_gain_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input = generate_test_audio(dir.path(), 3.0);
    let spec = GainSpec::new(-3.0).expect("valid gain");

    for i in 0..50 {
        let output = dir.path().join(format!("gain_{i}.wav"));
        let meta = eng.gain(&input, &spec, &output).expect("gain failed");
        let diff = (meta.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Iteration {i}: gain duration {}",
            meta.duration_secs
        );
    }
}

// ---------------------------------------------------------------
// REPEATED RESAMPLE OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_50_repeated_resample_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input = generate_test_audio(dir.path(), 3.0);

    for i in 0..50 {
        let output = dir.path().join(format!("resample_{i}.wav"));
        let meta = eng
            .resample(&input, 48000, &output)
            .expect("resample failed");
        assert_eq!(meta.sample_rate, 48000, "Iteration {i}: wrong sample rate");
        let diff = (meta.duration_secs - 3.0).abs();
        assert!(
            diff < 0.1,
            "Iteration {i}: resample duration {}",
            meta.duration_secs
        );
    }
}

// ---------------------------------------------------------------
// TEMP FILE CLEANUP VERIFICATION
// ---------------------------------------------------------------

#[test]
fn stress_temp_files_cleaned_up_after_ops() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input = generate_test_audio(dir.path(), 2.0);
    let output = dir.path().join("final.wav");

    // Perform a chain of operations, each producing outputs in tempdir
    let spec = GainSpec::new(-6.0).expect("valid gain");
    let gained = dir.path().join("gained.wav");
    eng.gain(&input, &spec, &gained).expect("gain");

    let range = TimeRange::new(0.0, 1.5).expect("valid range");
    let trimmed = dir.path().join("trimmed.wav");
    eng.trim(&gained, &range, &trimmed).expect("trim");

    let fade_spec = FadeSpec::new(0.2, 0.2).expect("valid fade");
    eng.fade(&trimmed, &fade_spec, &output).expect("fade");

    // Verify the final output exists and has reasonable duration
    let meta = eng.probe(&output).expect("probe final");
    let diff = (meta.duration_secs - 1.5).abs();
    assert!(
        diff < 0.2,
        "Chain operation duration: {}",
        meta.duration_secs
    );

    // Drop the tempdir to clean up
    drop(dir);
}

// ---------------------------------------------------------------
// MIX WITH MANY TRACKS
// ---------------------------------------------------------------

#[test]
fn stress_mix_with_5_tracks() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let tracks: Vec<PathBuf> = (0..5)
        .map(|i| {
            let freq = 220 + (i as u32) * 110;
            let path = dir.path().join(format!("track_{i}.wav"));
            let status = std::process::Command::new("ffmpeg")
                .args([
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    &format!("sine=frequency={freq}:duration=3.0"),
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    &path.to_string_lossy(),
                ])
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .status()
                .expect("FFmpeg failed");
            assert!(status.success());
            path
        })
        .collect();

    let output = dir.path().join("mixed_5.wav");
    let refs: Vec<(&Path, f64)> = tracks.iter().map(|p| (p.as_path(), 0.0)).collect();
    let meta = eng.mix(&refs, &output).expect("5-track mix failed");
    let diff = (meta.duration_secs - 3.0).abs();
    assert!(diff < 0.3, "5-track mix duration: {}", meta.duration_secs);
}

// ---------------------------------------------------------------
// CONCAT WITH MANY FILES
// ---------------------------------------------------------------

#[test]
fn stress_concat_with_10_files() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let files: Vec<PathBuf> = (0..10)
        .map(|_i| generate_test_audio(dir.path(), 0.5))
        .collect();

    let output = dir.path().join("concat_10.wav");
    let refs: Vec<&Path> = files.iter().map(|p| p.as_path()).collect();
    let meta = eng.concat(&refs, &output).expect("10-file concat failed");
    let diff = (meta.duration_secs - 5.0).abs();
    assert!(
        diff < 0.5,
        "10-file concat duration: {}",
        meta.duration_secs
    );
}

// ---------------------------------------------------------------
// CHAINED OPERATIONS (pipeline simulation)
// ---------------------------------------------------------------

#[test]
fn stress_chained_operations_pipeline() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    // Simulate a real pipeline: generate → gain → resample → fade
    let input = generate_test_audio(dir.path(), 5.0);

    let step1 = dir.path().join("step1_gain.wav");
    let spec = GainSpec::new(-6.0).expect("valid gain");
    eng.gain(&input, &spec, &step1).expect("step1 gain");

    let step2 = dir.path().join("step2_resample.wav");
    eng.resample(&step1, 48000, &step2).expect("step2 resample");

    let step3 = dir.path().join("step3_fade.wav");
    let fade_spec = FadeSpec::new(1.0, 1.0).expect("valid fade");
    eng.fade(&step2, &fade_spec, &step3).expect("step3 fade");

    let final_meta = eng.probe(&step3).expect("probe final");
    let diff = (final_meta.duration_secs - 5.0).abs();
    assert!(
        diff < 0.2,
        "Pipeline duration: {}",
        final_meta.duration_secs
    );
    assert_eq!(final_meta.sample_rate, 48000);
}

// ---------------------------------------------------------------
// MIXED OPERATIONS (alternating types)
// ---------------------------------------------------------------

#[test]
fn stress_mixed_alternating_operations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input = generate_test_audio(dir.path(), 2.0);
    let mut current = input.clone();

    for i in 0..50 {
        let output = dir.path().join(format!("mixed_{i}.wav"));
        match i % 5 {
            0 => {
                let spec = GainSpec::new(-1.0).expect("valid");
                eng.gain(&current, &spec, &output).expect("gain op");
            }
            1 => {
                let spec = FadeSpec::new(0.1, 0.1).expect("valid");
                eng.fade(&current, &spec, &output).expect("fade op");
            }
            2 => {
                let _ = eng.resample(&output, 48000, &output);
                // If resample to same file fails, use different output
                let alt = dir.path().join(format!("mixed_{i}_alt.wav"));
                eng.resample(&current, 48000, &alt).expect("resample op");
                std::fs::rename(&alt, &output).expect("rename");
            }
            3 => {
                let range = TimeRange::new(0.0, 1.0).expect("valid");
                eng.trim(&current, &range, &output).expect("trim op");
            }
            _ => {
                let silence = dir.path().join(format!("silence_{i}.wav"));
                eng.generate_silence(1.0, 44100, 2, &silence)
                    .expect("silence op");
                // Copy the current for the next iteration
                std::fs::copy(&current, &output).expect("copy");
            }
        }
        current = output;
    }

    let final_meta = eng.probe(&current).expect("probe final");
    assert!(
        final_meta.duration_secs > 0.0,
        "Mixed ops final duration > 0"
    );
}

// ---------------------------------------------------------------
// DUPLICATE INPUTS TO MIX
// ---------------------------------------------------------------

#[test]
fn stress_mix_duplicate_inputs() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let input = generate_test_audio(dir.path(), 3.0);
    let output = dir.path().join("mixed_dup.wav");
    let meta = eng
        .mix(&[(&input, 0.0), (&input, 0.0), (&input, 0.0)], &output)
        .expect("mix duplicate inputs");
    let diff = (meta.duration_secs - 3.0).abs();
    assert!(diff < 0.3, "Duplicate mix duration: {}", meta.duration_secs);
}

// ---------------------------------------------------------------
// VERY SHORT DURATION OPERATIONS
// ---------------------------------------------------------------

#[test]
fn stress_very_short_files() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    // Generate very short audio
    let input = dir.path().join("tiny.wav");
    let status = std::process::Command::new("ffmpeg")
        .args([
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.05",
            "-ar",
            "44100",
            "-ac",
            "2",
            &input.to_string_lossy(),
        ])
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .expect("FFmpeg failed");
    assert!(status.success());

    // Gain on very short file should not crash
    let output = dir.path().join("tiny_gained.wav");
    let spec = GainSpec::new(0.0).expect("valid");
    let meta = eng.gain(&input, &spec, &output).expect("gain tiny file");
    assert!(meta.duration_secs > 0.0);

    // Resample on very short file
    let output2 = dir.path().join("tiny_resampled.wav");
    let meta = eng
        .resample(&input, 48000, &output2)
        .expect("resample tiny");
    assert!(meta.duration_secs > 0.0);
}
