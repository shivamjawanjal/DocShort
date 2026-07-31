//! Integration tests for the M5 audio pipeline (TASK-038).
//!
//! These tests exercise the real cross-crate flow that `renderer-cli`
//! `handle_render()` uses for narration/music/sfx tracks:
//!
//! ```text
//! project (AITL) → audio_pipeline::build_mix_pcm
//!              → renderer-audio (trim / silence / concat / mix / duck)
//!              → f32le PCM → Exporter::write_audio
//! ```
//!
//! They use only public APIs — the same seams `main.rs` calls — so they
//! verify observable behavior without duplicating pipeline internals.
//!
//! All tests require FFmpeg on the system PATH (mirrors
//! renderer-audio/tests/determinism.rs). Audio fixtures are generated
//! with FFmpeg's `sine` source.
//!
//! Run with: cargo test --test audio_pipeline

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use renderer_audio::{AudioEngine, FadeSpec};
use renderer_cli::audio_pipeline::{build_mix_pcm, build_mix_pcm_with_options, TrackOptions};
use renderer_core::project::{
    Asset, Clip, Project, RationalTime, RenderConfig, Resolution, Scene, Segment, TimeRange,
    Timeline, Track,
};
use renderer_exporter::config::ExportConfig;
use renderer_exporter::exporter::Exporter;

/// Generates a sine-wave test audio file of the given duration.
fn generate_sine(dir: &Path, duration_secs: f64, stem: &str) -> PathBuf {
    let path = dir.join(format!("{stem}.wav"));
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
        .expect("spawn ffmpeg");
    assert!(status.success(), "ffmpeg sine generation failed");
    path
}

/// Creates an audio engine; fails loudly when FFmpeg is absent.
fn engine() -> AudioEngine {
    AudioEngine::new().expect("FFmpeg not found on system PATH")
}

/// Builds a project with one scene of `scene_duration` seconds.
///
/// `tracks` maps `(track_type, track_id, segments)` where each segment is
/// `(start_secs, duration_secs, asset_ref)`. `assets` maps `asset_ref` →
/// file path (serialized as a `file:///` URL).
type TrackSpec = (&'static str, &'static str, Vec<(f64, f64, &'static str)>);
fn project_with_audio(
    scene_duration: f64,
    tracks: Vec<TrackSpec>,
    assets: Vec<(&'static str, &Path)>,
) -> Project {
    let project_assets: Vec<Asset> = assets
        .iter()
        .map(|(id, path)| Asset {
            id: (*id).into(),
            url: format!("file:///{}", path.display()),
            asset_type: None,
        })
        .collect();

    let scene_tracks: Vec<Track> = tracks
        .iter()
        .map(|(track_type, track_id, segments)| Track {
            id: (*track_id).into(),
            track_type: (*track_type).into(),
            z_order: 0,
            segments: segments
                .iter()
                .map(|(start, duration, asset_ref)| Segment {
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: *start,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: *duration,
                            rate: 1.0,
                        },
                    },
                    clip: Some(Clip {
                        asset_ref: (*asset_ref).into(),
                        camera_motion: None,
                    }),
                    caption: None,
                    effects: vec![],
                })
                .collect(),
        })
        .collect();

    Project {
        aitl_schema: "1.0".into(),
        timeline: Timeline {
            scenes: vec![Scene {
                id: "scene-1".into(),
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: scene_duration,
                        rate: 1.0,
                    },
                },
                tracks: scene_tracks,
            }],
        },
        assets: project_assets,
        render: RenderConfig::default(),
    }
}

/// Duration of the mixed PCM in seconds.
fn pcm_duration(mix: &renderer_cli::audio_pipeline::MixPcm) -> f64 {
    mix.bytes.len() as f64 / (mix.sample_rate as f64 * mix.channels as f64 * 4.0)
}

/// Root-mean-square of the interleaved f32le PCM over a time window.
fn window_rms(mix: &renderer_cli::audio_pipeline::MixPcm, start_secs: f64, end_secs: f64) -> f64 {
    let ch = mix.channels as usize;
    // Total frame count: one interleaved frame per time step.
    let total_frames = mix.bytes.len() / (ch * 4);
    let start_frame = ((start_secs * mix.sample_rate as f64) as usize).min(total_frames);
    let end_frame = ((end_secs * mix.sample_rate as f64) as usize).min(total_frames);
    let mut sum = 0.0f64;
    let mut count = 0usize;
    let mut frame = start_frame.min(end_frame);
    while frame < end_frame {
        let mut s = 0.0f64;
        for c in 0..ch {
            let off = (frame * ch + c) * 4;
            let bytes: [u8; 4] = mix.bytes[off..off + 4].try_into().expect("pcm frame");
            s += f32::from_le_bytes(bytes) as f64;
        }
        s /= ch as f64;
        sum += s * s;
        count += 1;
        frame += 1;
    }
    if count == 0 {
        return 0.0;
    }
    (sum / count as f64).sqrt()
}

/// Silence and content thresholds for a mixed 440 Hz sine track
/// (amix with `normalize` scales a single track by ~1/2, so a present
/// track RMS is ≈ 0.04 and absent regions are exactly 0).
const PRESENT_RMS: f64 = 0.01;
const ABSENT_RMS: f64 = 0.001;

// ---------------------------------------------------------------
// 1. Narration only
// ---------------------------------------------------------------

#[test]
fn narration_only_places_audio_at_offset() {
    let dir = tempfile::tempdir().expect("temp dir");
    let narration = generate_sine(dir.path(), 2.5, "narration");
    let project = project_with_audio(
        4.0,
        vec![("narration", "track-n", vec![(1.0, 2.0, "a1")])],
        vec![("a1", &narration)],
    );

    let mix = build_mix_pcm(&project, &engine()).expect("mix");

    assert!(
        (pcm_duration(&mix) - 4.0).abs() < 0.1,
        "mix duration should span the scene, got {}",
        pcm_duration(&mix)
    );
    // Silence before the segment.
    assert!(
        window_rms(&mix, 0.1, 0.9) < ABSENT_RMS,
        "pre-segment must be silent"
    );
    // Content during the segment.
    assert!(
        window_rms(&mix, 1.2, 1.8) > PRESENT_RMS,
        "segment must contain audio"
    );
    // Silence after the segment.
    assert!(
        window_rms(&mix, 3.2, 3.9) < ABSENT_RMS,
        "post-segment must be silent"
    );
}

// ---------------------------------------------------------------
// 2. Music only
// ---------------------------------------------------------------

#[test]
fn music_only_matches_scene_duration() {
    let dir = tempfile::tempdir().expect("temp dir");
    let music = generate_sine(dir.path(), 2.5, "music");
    let project = project_with_audio(
        2.0,
        vec![("music", "track-m", vec![(0.0, 2.0, "a1")])],
        vec![("a1", &music)],
    );

    let mix = build_mix_pcm(&project, &engine()).expect("mix");

    assert!(
        (pcm_duration(&mix) - 2.0).abs() < 0.1,
        "music mix duration should match the scene, got {}",
        pcm_duration(&mix)
    );
    assert!(
        window_rms(&mix, 0.5, 1.5) > PRESENT_RMS,
        "music must be present"
    );
}

// ---------------------------------------------------------------
// 3. Narration + music (ducking path)
// ---------------------------------------------------------------

#[test]
fn narration_and_music_mix_with_ducking() {
    let dir = tempfile::tempdir().expect("temp dir");
    let narration = generate_sine(dir.path(), 2.5, "narration");
    let music = generate_sine(dir.path(), 4.5, "music");
    let project = project_with_audio(
        4.0,
        vec![
            ("narration", "track-n", vec![(1.0, 2.0, "a1")]),
            ("music", "track-m", vec![(0.0, 4.0, "a2")]),
        ],
        vec![("a1", &narration), ("a2", &music)],
    );

    let mix = build_mix_pcm(&project, &engine()).expect("mix");

    assert!(
        (pcm_duration(&mix) - 4.0).abs() < 0.1,
        "mixed duration should span the scene, got {}",
        pcm_duration(&mix)
    );
    // Music alone before narration starts.
    assert!(
        window_rms(&mix, 0.3, 0.9) > PRESENT_RMS,
        "music before narration must be present"
    );
    // Music + narration region.
    assert!(
        window_rms(&mix, 1.2, 1.8) > PRESENT_RMS,
        "narration region must be present"
    );
}

// ---------------------------------------------------------------
// 4. Overlapping clips (both contribute)
// ---------------------------------------------------------------

#[test]
fn overlapping_clips_both_contribute() {
    let dir = tempfile::tempdir().expect("temp dir");
    let a = generate_sine(dir.path(), 3.0, "a");
    let b = generate_sine(dir.path(), 3.0, "b");
    let project = project_with_audio(
        4.0,
        vec![
            ("narration", "track-1", vec![(1.0, 2.0, "a1")]),
            ("narration", "track-2", vec![(2.0, 2.0, "a2")]),
        ],
        vec![("a1", &a), ("a2", &b)],
    );

    let mix = build_mix_pcm(&project, &engine()).expect("mix");

    // 2.5s..3.0s is covered by BOTH clips (1..3 and 2..4 overlap at 2..3);
    // the two in-phase sines sum to ~2x amplitude.
    let single = window_rms(&mix, 1.3, 1.8);
    let overlap = window_rms(&mix, 2.5, 2.9);
    assert!(single > PRESENT_RMS, "single-clip region must have audio");
    assert!(
        overlap > single * 1.5,
        "overlap region should be louder than a single clip (single={single:.4}, overlap={overlap:.4})"
    );
}

// ---------------------------------------------------------------
// 5. Fade in
// ---------------------------------------------------------------

#[test]
fn fade_in_ramps_from_silence() {
    let dir = tempfile::tempdir().expect("temp dir");
    let narration = generate_sine(dir.path(), 4.5, "narration");
    let project = project_with_audio(
        4.0,
        vec![("narration", "track-n", vec![(0.0, 4.0, "a1")])],
        vec![("a1", &narration)],
    );

    let mut options: HashMap<String, TrackOptions> = HashMap::new();
    options.insert(
        "track-n".into(),
        TrackOptions {
            volume_db: 0.0,
            fade: FadeSpec::new(1.0, 0.0).expect("fade spec"),
            repeat: false,
        },
    );

    let mix = build_mix_pcm_with_options(&project, &engine(), &options).expect("mix");

    let head = window_rms(&mix, 0.0, 0.25);
    let mid = window_rms(&mix, 2.0, 3.0);
    assert!(mid > PRESENT_RMS, "steady region must have audio");
    assert!(
        head < mid * 0.4,
        "fade-in should ramp from silence (head={head:.4}, mid={mid:.4})"
    );
}

// ---------------------------------------------------------------
// 6. Fade out
// ---------------------------------------------------------------

#[test]
fn fade_out_ramps_to_silence() {
    let dir = tempfile::tempdir().expect("temp dir");
    let narration = generate_sine(dir.path(), 4.5, "narration");
    let project = project_with_audio(
        4.0,
        vec![("narration", "track-n", vec![(0.0, 4.0, "a1")])],
        vec![("a1", &narration)],
    );

    let mut options: HashMap<String, TrackOptions> = HashMap::new();
    options.insert(
        "track-n".into(),
        TrackOptions {
            volume_db: 0.0,
            fade: FadeSpec::new(0.0, 1.0).expect("fade spec"),
            repeat: false,
        },
    );

    let mix = build_mix_pcm_with_options(&project, &engine(), &options).expect("mix");

    let tail = window_rms(&mix, 3.75, 3.99);
    let mid = window_rms(&mix, 2.0, 3.0);
    assert!(mid > PRESENT_RMS, "steady region must have audio");
    assert!(
        tail < mid * 0.4,
        "fade-out should ramp to silence (tail={tail:.4}, mid={mid:.4})"
    );
}

// ---------------------------------------------------------------
// 7. Missing asset: warn + skip, never fail
// ---------------------------------------------------------------

#[test]
fn missing_asset_is_skipped_without_error() {
    let dir = tempfile::tempdir().expect("temp dir");
    let good = generate_sine(dir.path(), 2.5, "good");
    let missing = dir.path().join("does_not_exist.wav");
    let project = project_with_audio(
        4.0,
        vec![(
            "narration",
            "track-n",
            vec![(1.0, 1.0, "a1"), (2.5, 1.0, "a2")],
        )],
        vec![("a1", &good), ("a2", &missing)],
    );

    let mix = build_mix_pcm(&project, &engine()).expect("mix must not fail on a missing asset");

    assert!(
        (pcm_duration(&mix) - 4.0).abs() < 0.1,
        "missing asset must not truncate the mix, got {}",
        pcm_duration(&mix)
    );
    // The good segment plays…
    assert!(
        window_rms(&mix, 1.2, 1.8) > PRESENT_RMS,
        "good segment must be present"
    );
    // …and the missing one is silent.
    assert!(
        window_rms(&mix, 2.7, 3.3) < ABSENT_RMS,
        "missing segment must be silent"
    );
}

// ---------------------------------------------------------------
// 8. Deterministic output
// ---------------------------------------------------------------

#[test]
fn deterministic_output_byte_identical() {
    let dir = tempfile::tempdir().expect("temp dir");
    let narration = generate_sine(dir.path(), 2.5, "narration");
    let music = generate_sine(dir.path(), 4.5, "music");
    let project = project_with_audio(
        4.0,
        vec![
            ("narration", "track-n", vec![(1.0, 2.0, "a1")]),
            ("music", "track-m", vec![(0.0, 4.0, "a2")]),
        ],
        vec![("a1", &narration), ("a2", &music)],
    );

    let eng = engine();
    let first = build_mix_pcm(&project, &eng).expect("first mix");
    let second = build_mix_pcm(&project, &eng).expect("second mix");

    assert_eq!(
        first.bytes, second.bytes,
        "identical inputs must produce byte-identical mixed PCM"
    );
}

// ---------------------------------------------------------------
// 9. Decoder cache reuse (probe once per distinct asset)
// ---------------------------------------------------------------

#[test]
fn decoder_cache_reuses_probe_for_repeated_asset() {
    let dir = tempfile::tempdir().expect("temp dir");
    let asset = generate_sine(dir.path(), 2.5, "shared");
    // One asset referenced by two segments in the same track.
    let project = project_with_audio(
        4.0,
        vec![(
            "narration",
            "track-n",
            vec![(0.5, 1.0, "a1"), (2.0, 1.0, "a1")],
        )],
        vec![("a1", &asset)],
    );

    let mix = build_mix_pcm(&project, &engine()).expect("mix");

    assert_eq!(
        mix.probe_count, 1,
        "one distinct asset must be probed exactly once, got {}",
        mix.probe_count
    );
    assert!(
        window_rms(&mix, 0.7, 1.3) > PRESENT_RMS,
        "first placement must have audio"
    );
    assert!(
        window_rms(&mix, 2.2, 2.8) > PRESENT_RMS,
        "second placement must have audio"
    );
}

// ---------------------------------------------------------------
// 10. Full render pipeline (AITL → MP4 with audio)
// ---------------------------------------------------------------

#[test]
fn full_render_pipeline_produces_mp4_with_audio() {
    let dir = tempfile::tempdir().expect("temp dir");
    let narration = generate_sine(dir.path(), 2.5, "narration");
    let project = project_with_audio(
        2.0,
        vec![("narration", "track-n", vec![(0.5, 1.0, "a1")])],
        vec![("a1", &narration)],
    );

    // Video side: 2s at 24 fps of solid black.
    let render_config = RenderConfig {
        fps: 24,
        resolution: Resolution {
            width: 320,
            height: 240,
        },
        video_codec: "h264".into(),
        audio_codec: "aac".into(),
        quality: "low".into(),
    };
    let output_path = dir.path().join("out.mp4");
    let export_config = ExportConfig::from_render_config(&render_config, output_path.clone())
        .expect("export config");
    let mut exporter = Exporter::new(export_config).expect("exporter");

    use renderer_compositor::compositor::FrameComposer;
    let total_frames = 48u64;
    for i in 0..total_frames {
        let frame = FrameComposer::compose_with_background(i, 320, 240, [0, 0, 0, 255], &[])
            .expect("frame");
        exporter.write_frame(frame.pixels()).expect("frame write");
    }

    // Audio side: the M5 pipeline, handed to the exporter's audio encoder.
    let mix = build_mix_pcm(&project, &engine()).expect("mix");
    exporter.write_audio(&mix.bytes).expect("audio write");

    let report = exporter.finalize().expect("finalize");
    assert!(output_path.exists(), "MP4 must exist");

    // Probe the MP4: an audio stream of ≈ the scene duration must exist.
    let probe = std::process::Command::new("ffprobe")
        .args([
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            &output_path.to_string_lossy(),
        ])
        .output()
        .expect("spawn ffprobe");
    assert!(
        probe.status.success(),
        "ffprobe failed: {}",
        String::from_utf8_lossy(&probe.stderr)
    );
    let duration_text = String::from_utf8_lossy(&probe.stdout);
    let audio_duration: f64 = duration_text
        .trim()
        .parse()
        .expect("parse audio stream duration");
    assert!(
        (audio_duration - 2.0).abs() < 0.3,
        "audio stream duration should match the scene, got {audio_duration}"
    );
    let _ = report;
}
