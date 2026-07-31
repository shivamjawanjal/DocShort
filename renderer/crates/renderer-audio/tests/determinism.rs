//! Determinism tests for renderer-audio.
//!
//! These tests verify that every audio operation is deterministic:
//! identical inputs always produce identical outputs.
//!
//! For each operation, we run it multiple times with the same inputs
//! and compare metadata (duration, sample rate, channels) and output
//! file hashes.
//!
//! All tests require FFmpeg to be installed on the system PATH.

use renderer_audio::engine::AudioEngine;
use renderer_audio::format::{DuckConfig, FadeSpec, GainSpec, TimeRange};
use std::collections::hash_map::DefaultHasher;
use std::hash::{Hash, Hasher};
use std::path::{Path, PathBuf};

/// Generates a test audio file of the given duration using FFmpeg.
fn generate_test_audio(dir: &Path, duration_secs: f64) -> PathBuf {
    let path = dir.join(format!("determ_{duration_secs}s.wav"));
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

/// Compute hash of file contents for comparison.
fn file_hash(path: &Path) -> u64 {
    let data = std::fs::read(path).expect("read file for hashing");
    let mut hasher = DefaultHasher::new();
    data.hash(&mut hasher);
    hasher.finish()
}

/// Helper: create engine for testing.
fn engine() -> AudioEngine {
    AudioEngine::new().expect("FFmpeg not found on system PATH")
}

/// Struct for comparing audio metadata.
#[derive(Debug)]
struct AudioSnapshot {
    duration_secs: f64,
    sample_rate: u32,
    channels: u32,
    _codec: String,
    file_hash: u64,
}

impl AudioSnapshot {
    fn capture(path: &Path) -> Self {
        let eng = engine();
        let meta = eng.probe(path).expect("probe for snapshot");
        let hash = file_hash(path);
        Self {
            duration_secs: meta.duration_secs,
            sample_rate: meta.sample_rate,
            channels: meta.channels,
            _codec: meta.codec,
            file_hash: hash,
        }
    }

    fn assert_matches(&self, other: &Self, label: &str) {
        let dur_diff = (self.duration_secs - other.duration_secs).abs();
        assert!(
            dur_diff < 0.02,
            "{label}: duration mismatch: {} vs {} (diff {})",
            self.duration_secs,
            other.duration_secs,
            dur_diff
        );
        assert_eq!(
            self.sample_rate, other.sample_rate,
            "{label}: sample_rate mismatch"
        );
        assert_eq!(self.channels, other.channels, "{label}: channels mismatch");
        // For WAV output (lossless operations), hashes should match
        assert_eq!(
            self.file_hash, other.file_hash,
            "{label}: output file hash mismatch — output is NOT deterministic"
        );
    }
}

// ---------------------------------------------------------------
// PROBE DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_probe() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 3.0);
    let eng = engine();

    let meta1 = eng.probe(&input).expect("probe 1");
    let meta2 = eng.probe(&input).expect("probe 2");
    let meta3 = eng.probe(&input).expect("probe 3");

    assert_eq!(meta1.duration_secs, meta2.duration_secs);
    assert_eq!(meta2.duration_secs, meta3.duration_secs);
    assert_eq!(meta1.sample_rate, meta2.sample_rate);
    assert_eq!(meta1.sample_rate, meta3.sample_rate);
    assert_eq!(meta1.channels, meta2.channels);
    assert_eq!(meta1.channels, meta3.channels);
    assert_eq!(meta1.codec, meta2.codec);
    assert_eq!(meta1.codec, meta3.codec);
}

// ---------------------------------------------------------------
// TRIM DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_trim() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 10.0);
    let eng = engine();
    let range = TimeRange::new(2.0, 6.0).expect("valid range");

    let out1 = dir.path().join("trim1.wav");
    let out2 = dir.path().join("trim2.wav");

    eng.trim(&input, &range, &out1).expect("trim 1");
    eng.trim(&input, &range, &out2).expect("trim 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "trim");
}

// ---------------------------------------------------------------
// CONCAT DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_concat() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let a = generate_test_audio(dir.path(), 2.0);
    let b = generate_test_audio(dir.path(), 3.0);

    let out1 = dir.path().join("concat1.wav");
    let out2 = dir.path().join("concat2.wav");

    eng.concat(&[&a, &b], &out1).expect("concat 1");
    eng.concat(&[&a, &b], &out2).expect("concat 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "concat");
}

// ---------------------------------------------------------------
// GAIN DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_gain() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 3.0);
    let eng = engine();
    let spec = GainSpec::new(-6.0).expect("valid gain");

    let out1 = dir.path().join("gain1.wav");
    let out2 = dir.path().join("gain2.wav");

    eng.gain(&input, &spec, &out1).expect("gain 1");
    eng.gain(&input, &spec, &out2).expect("gain 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "gain");
}

// ---------------------------------------------------------------
// SILENCE DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_silence() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let out1 = dir.path().join("silence1.wav");
    let out2 = dir.path().join("silence2.wav");

    eng.generate_silence(3.0, 44100, 2, &out1)
        .expect("silence 1");
    eng.generate_silence(3.0, 44100, 2, &out2)
        .expect("silence 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "silence");
}

// ---------------------------------------------------------------
// RESAMPLE DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_resample() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 3.0);
    let eng = engine();

    let out1 = dir.path().join("resample1.wav");
    let out2 = dir.path().join("resample2.wav");

    eng.resample(&input, 48000, &out1).expect("resample 1");
    eng.resample(&input, 48000, &out2).expect("resample 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "resample");
}

// ---------------------------------------------------------------
// MIX DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_mix() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let a = generate_test_audio(dir.path(), 3.0);
    let b = generate_test_audio(dir.path(), 3.0);

    let out1 = dir.path().join("mix1.wav");
    let out2 = dir.path().join("mix2.wav");

    eng.mix(&[(&a, 0.0), (&b, -3.0)], &out1).expect("mix 1");
    eng.mix(&[(&a, 0.0), (&b, -3.0)], &out2).expect("mix 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "mix");
}

// ---------------------------------------------------------------
// DUCK DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_duck() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let music = generate_test_audio(dir.path(), 5.0);
    let narration = generate_test_audio(dir.path(), 3.0);
    let config = DuckConfig::default();

    let out1 = dir.path().join("duck1.wav");
    let out2 = dir.path().join("duck2.wav");

    eng.duck(&music, &narration, &config, &out1)
        .expect("duck 1");
    eng.duck(&music, &narration, &config, &out2)
        .expect("duck 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "duck");
}

// ---------------------------------------------------------------
// FADE DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_fade() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let input = generate_test_audio(dir.path(), 5.0);
    let spec = FadeSpec::new(1.0, 1.0).expect("valid fade");

    let out1 = dir.path().join("fade1.wav");
    let out2 = dir.path().join("fade2.wav");

    eng.fade(&input, &spec, &out1).expect("fade 1");
    eng.fade(&input, &spec, &out2).expect("fade 2");

    let snap1 = AudioSnapshot::capture(&out1);
    let snap2 = AudioSnapshot::capture(&out2);
    snap1.assert_matches(&snap2, "fade");
}

// ---------------------------------------------------------------
// 5-ITERATION DETERMINISM (more rigorous)
// ---------------------------------------------------------------

#[test]
fn determinism_gain_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 3.0);
    let eng = engine();
    let spec = GainSpec::new(-6.0).expect("valid gain");

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("gain_{i}.wav"));
            eng.gain(&input, &spec, &out).expect("gain failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("gain iter {i}"));
    }
}

#[test]
fn determinism_trim_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 10.0);
    let eng = engine();
    let range = TimeRange::new(2.0, 6.0).expect("valid range");

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("trim_{i}.wav"));
            eng.trim(&input, &range, &out).expect("trim failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("trim iter {i}"));
    }
}

#[test]
fn determinism_silence_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("silence_{i}.wav"));
            eng.generate_silence(2.0, 44100, 2, &out)
                .expect("silence failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("silence iter {i}"));
    }
}

#[test]
fn determinism_fade_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 5.0);
    let eng = engine();
    let spec = FadeSpec::new(1.0, 1.0).expect("valid fade");

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("fade_{i}.wav"));
            eng.fade(&input, &spec, &out).expect("fade failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("fade iter {i}"));
    }
}

#[test]
fn determinism_duck_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let music = generate_test_audio(dir.path(), 5.0);
    let narration = generate_test_audio(dir.path(), 3.0);
    let config = DuckConfig::default();

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("duck_{i}.wav"));
            eng.duck(&music, &narration, &config, &out)
                .expect("duck failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("duck iter {i}"));
    }
}

#[test]
fn determinism_mix_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let a = generate_test_audio(dir.path(), 3.0);
    let b = generate_test_audio(dir.path(), 3.0);

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("mix_{i}.wav"));
            eng.mix(&[(&a, 0.0), (&b, -3.0)], &out).expect("mix failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("mix iter {i}"));
    }
}

#[test]
fn determinism_resample_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let input = generate_test_audio(dir.path(), 3.0);
    let eng = engine();

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("resample_{i}.wav"));
            eng.resample(&input, 48000, &out).expect("resample failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("resample iter {i}"));
    }
}

#[test]
fn determinism_concat_5_iterations() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let a = generate_test_audio(dir.path(), 2.0);
    let b = generate_test_audio(dir.path(), 1.5);

    let snapshots: Vec<AudioSnapshot> = (0..5)
        .map(|i| {
            let out = dir.path().join(format!("concat_{i}.wav"));
            eng.concat(&[&a, &b], &out).expect("concat failed");
            AudioSnapshot::capture(&out)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("concat iter {i}"));
    }
}

// ---------------------------------------------------------------
// CROSS-OPERATION DETERMINISM (same pipeline produces same output)
// ---------------------------------------------------------------

#[test]
fn determinism_pipeline_gain_then_fade() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let input = generate_test_audio(dir.path(), 5.0);
    let spec = GainSpec::new(-3.0).expect("valid gain");
    let fade = FadeSpec::new(1.0, 1.0).expect("valid fade");

    let snapshots: Vec<AudioSnapshot> = (0..3)
        .map(|i| {
            let gained = dir.path().join(format!("gained_{i}.wav"));
            eng.gain(&input, &spec, &gained).expect("gain");

            let faded = dir.path().join(format!("faded_{i}.wav"));
            eng.fade(&gained, &fade, &faded).expect("fade");

            AudioSnapshot::capture(&faded)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("pipeline iter {i}"));
    }
}

#[test]
fn determinism_pipeline_trim_then_resample() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let input = generate_test_audio(dir.path(), 10.0);
    let range = TimeRange::new(2.0, 6.0).expect("valid range");

    let snapshots: Vec<AudioSnapshot> = (0..3)
        .map(|i| {
            let trimmed = dir.path().join(format!("trimmed_{i}.wav"));
            eng.trim(&input, &range, &trimmed).expect("trim");

            let resampled = dir.path().join(format!("resampled_{i}.wav"));
            eng.resample(&trimmed, 48000, &resampled).expect("resample");

            AudioSnapshot::capture(&resampled)
        })
        .collect();

    for i in 1..snapshots.len() {
        snapshots[0].assert_matches(&snapshots[i], &format!("pipeline iter {i}"));
    }
}

// ---------------------------------------------------------------
// ENGINE CONSTRUCTION DETERMINISM
// ---------------------------------------------------------------

#[test]
fn determinism_engine_construction() {
    let eng1 = engine();
    let eng2 = engine();
    assert_eq!(eng1.ffmpeg_path(), eng2.ffmpeg_path());
}

// ---------------------------------------------------------------
// INPUT INDEPENDENCE (order of operations doesn't affect result)
// ---------------------------------------------------------------

#[test]
fn determinism_independent_gain_and_fade() {
    let dir = tempfile::tempdir().expect("temp dir");
    let eng = engine();
    let input = generate_test_audio(dir.path(), 5.0);
    let gain_spec = GainSpec::new(-3.0).expect("valid gain");
    let fade_spec = FadeSpec::new(1.0, 1.0).expect("valid fade");

    // Path A: gain then fade
    let gained = dir.path().join("gained_a.wav");
    eng.gain(&input, &gain_spec, &gained).expect("gain a");
    let out_a = dir.path().join("out_a.wav");
    eng.fade(&gained, &fade_spec, &out_a).expect("fade a");

    // Path B: fade then gain
    let faded = dir.path().join("faded_b.wav");
    eng.fade(&input, &fade_spec, &faded).expect("fade b");
    let out_b = dir.path().join("out_b.wav");
    eng.gain(&faded, &gain_spec, &out_b).expect("gain b");

    // Both paths should produce valid output (different order = different result is OK)
    let meta_a = eng.probe(&out_a).expect("probe a");
    let meta_b = eng.probe(&out_b).expect("probe b");
    assert!(meta_a.duration_secs > 0.0, "Path A output valid");
    assert!(meta_b.duration_secs > 0.0, "Path B output valid");
}
