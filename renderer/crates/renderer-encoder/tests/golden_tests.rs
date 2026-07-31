//! Golden output tests.
//!
//! Tests that verify encoding produces deterministic metadata for
//! known inputs. Compares metadata (codec, resolution, duration,
//! frame count) against expected values — never binary equality.
//!
//! All tests skip gracefully if FFmpeg is not available.

mod common;

use renderer_encoder::audio_enc::{encode_audio, AudioConfig};
use renderer_encoder::codec::{AudioCodec, VideoCodec};
use renderer_encoder::container::ContainerFormat;
use renderer_encoder::muxer::Muxer;
use renderer_encoder::validation::OutputExpectation;
use renderer_encoder::video::{encode_video, VideoConfig};

use common::{
    assert_file_exists_and_non_empty, assert_metadata_matches, create_test_dir,
    generate_silence_pcm, probe, require_audio_encoder, require_video_encoder,
};

/// Test parameters for golden tests.
struct GoldenParams {
    label: &'static str,
    video_codec: VideoCodec,
    audio_codec: Option<AudioCodec>,
    container: ContainerFormat,
    width: u32,
    height: u32,
    fps: u32,
    video_frames: usize,
    audio_duration_secs: f64,
    expected_duration_secs: f64,
}

/// Runs a golden test with the given parameters.
///
/// Encodes video and optionally audio, muxes them, and verifies
/// the output metadata matches expectations.
fn run_golden_test(params: &GoldenParams) {
    require_video_encoder(params.video_codec).unwrap();
    if let Some(ac) = params.audio_codec {
        require_audio_encoder(ac).unwrap();
    }

    let dir = create_test_dir().unwrap();
    let ext = params.container.extension();

    // Encode video
    let video_path = dir.path().join(format!("golden_video{ext}"));
    let video_config = VideoConfig {
        codec: params.video_codec,
        width: params.width,
        height: params.height,
        fps: params.fps,
        ..VideoConfig::default()
    };
    let frames = common::generate_varying_frames(params.width, params.height, params.video_frames);
    encode_video(frames, &video_path, &video_config).unwrap();
    assert_file_exists_and_non_empty(&video_path, &format!("{}: video", params.label));

    // Encode audio (if present)
    let audio_path = if let Some(ac) = params.audio_codec {
        let path = dir.path().join(format!(
            "golden_audio{}",
            match ac {
                AudioCodec::AAC => ".aac",
                AudioCodec::Opus => ".ogg",
            }
        ));
        let audio_config = AudioConfig {
            codec: ac,
            sample_rate: match ac {
                AudioCodec::AAC => 44100,
                AudioCodec::Opus => 48000,
            },
            channels: 2,
            bitrate: ac.default_bitrate(),
        };
        let sample_rate = audio_config.sample_rate;
        let pcm = generate_silence_pcm(params.audio_duration_secs, sample_rate, 2);
        encode_audio(&pcm, &path, &audio_config).unwrap();
        Some(path)
    } else {
        None
    };

    // Mux
    let output = dir.path().join(format!("golden_output{ext}"));
    if let Some(ref audio) = audio_path {
        Muxer::mux(&video_path, audio, &output, params.container).unwrap();
    } else {
        Muxer::mux_video_only(&video_path, &output, params.container).unwrap();
    }
    assert_file_exists_and_non_empty(&output, params.label);

    // Verify metadata
    let result = probe(&output);
    let expected = OutputExpectation {
        video_codec: params.video_codec,
        width: params.width,
        height: params.height,
        audio_codec: params.audio_codec,
        duration_secs: params.expected_duration_secs,
    };
    assert_metadata_matches(&result, &expected, params.label);
}

/// Runs a golden test twice and verifies metadata matches.
///
/// This tests deterministic output: same parameters should produce
/// the same metadata (though we don't compare binary equality).
fn run_determinism_test(params: &GoldenParams) {
    require_video_encoder(params.video_codec).unwrap();
    if let Some(ac) = params.audio_codec {
        require_audio_encoder(ac).unwrap();
    }

    let dir = create_test_dir().unwrap();
    let ext = params.container.extension();

    let make_output = |suffix: &str| -> std::path::PathBuf {
        let video_path = dir.path().join(format!("golden_det_video_{suffix}{ext}"));
        let video_config = VideoConfig {
            codec: params.video_codec,
            width: params.width,
            height: params.height,
            fps: params.fps,
            ..VideoConfig::default()
        };
        let frames =
            common::generate_varying_frames(params.width, params.height, params.video_frames);
        encode_video(frames, &video_path, &video_config).unwrap();

        let output = dir.path().join(format!("golden_det_{suffix}{ext}"));
        if let Some(ac) = params.audio_codec {
            let audio_path = dir.path().join(format!(
                "golden_det_audio_{suffix}{}",
                match ac {
                    AudioCodec::AAC => ".aac",
                    AudioCodec::Opus => ".ogg",
                }
            ));
            let audio_config = AudioConfig {
                codec: ac,
                sample_rate: match ac {
                    AudioCodec::AAC => 44100,
                    AudioCodec::Opus => 48000,
                },
                channels: 2,
                bitrate: ac.default_bitrate(),
            };
            let pcm = generate_silence_pcm(params.audio_duration_secs, audio_config.sample_rate, 2);
            encode_audio(&pcm, &audio_path, &audio_config).unwrap();
            Muxer::mux(&video_path, &audio_path, &output, params.container).unwrap();
        } else {
            Muxer::mux_video_only(&video_path, &output, params.container).unwrap();
        }
        output
    };

    let out1 = make_output("run1");
    let out2 = make_output("run2");

    let result1 = probe(&out1);
    let result2 = probe(&out2);

    // Compare durations (within tolerance)
    if let (Some(d1), Some(d2)) = (result1.duration_secs, result2.duration_secs) {
        let diff = (d1 - d2).abs();
        assert!(
            diff < 0.05,
            "{}: determinism failed — duration mismatch: {:.3}s vs {:.3}s",
            params.label,
            d1,
            d2
        );
    }

    // Compare dimensions
    assert_eq!(
        result1.dimensions, result2.dimensions,
        "{}: determinism failed — dimensions mismatch",
        params.label
    );

    // Compare codecs
    assert_eq!(
        result1.video_codec, result2.video_codec,
        "{}: determinism failed — video codec mismatch",
        params.label
    );
    assert_eq!(
        result1.audio_codec, result2.audio_codec,
        "{}: determinism failed — audio codec mismatch",
        params.label
    );
}

// ---------------------------------------------------------------------------
// Golden Tests: H.264 + AAC → MP4
// ---------------------------------------------------------------------------

#[test]
fn golden_h264_aac_mp4_1s() {
    run_golden_test(&GoldenParams {
        label: "H.264+AAC MP4 1s",
        video_codec: VideoCodec::H264,
        audio_codec: Some(AudioCodec::AAC),
        container: ContainerFormat::MP4,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 24,
        audio_duration_secs: 1.0,
        expected_duration_secs: 1.0,
    });
}

#[test]
fn golden_h264_aac_mp4_2s() {
    run_golden_test(&GoldenParams {
        label: "H.264+AAC MP4 2s",
        video_codec: VideoCodec::H264,
        audio_codec: Some(AudioCodec::AAC),
        container: ContainerFormat::MP4,
        width: 320,
        height: 240,
        fps: 30,
        video_frames: 60,
        audio_duration_secs: 2.0,
        expected_duration_secs: 2.0,
    });
}

#[test]
fn golden_h264_only_mp4() {
    run_golden_test(&GoldenParams {
        label: "H.264 only MP4",
        video_codec: VideoCodec::H264,
        audio_codec: None,
        container: ContainerFormat::MP4,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 48,
        audio_duration_secs: 0.0,
        expected_duration_secs: 2.0,
    });
}

// ---------------------------------------------------------------------------
// Golden Tests: H.265 + AAC → MOV
// ---------------------------------------------------------------------------

#[test]
fn golden_h265_aac_mov_1s() {
    if let Err(skip) = require_video_encoder(VideoCodec::H265) {
        eprintln!("{skip}");
        return;
    }
    require_audio_encoder(AudioCodec::AAC).unwrap();

    run_golden_test(&GoldenParams {
        label: "H.265+AAC MOV 1s",
        video_codec: VideoCodec::H265,
        audio_codec: Some(AudioCodec::AAC),
        container: ContainerFormat::MOV,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 24,
        audio_duration_secs: 1.0,
        expected_duration_secs: 1.0,
    });
}

// ---------------------------------------------------------------------------
// Golden Tests: VP9 + Opus → WebM
// ---------------------------------------------------------------------------

#[test]
fn golden_vp9_opus_webm_1s() {
    if let Err(skip) = require_video_encoder(VideoCodec::VP9) {
        eprintln!("{skip}");
        return;
    }
    require_audio_encoder(AudioCodec::Opus).unwrap();

    run_golden_test(&GoldenParams {
        label: "VP9+Opus WebM 1s",
        video_codec: VideoCodec::VP9,
        audio_codec: Some(AudioCodec::Opus),
        container: ContainerFormat::WebM,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 24,
        audio_duration_secs: 1.0,
        expected_duration_secs: 1.0,
    });
}

// ---------------------------------------------------------------------------
// Determinism Tests
// ---------------------------------------------------------------------------

#[test]
fn determinism_h264_aac_mp4() {
    run_determinism_test(&GoldenParams {
        label: "H.264+AAC MP4 determinism",
        video_codec: VideoCodec::H264,
        audio_codec: Some(AudioCodec::AAC),
        container: ContainerFormat::MP4,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 24,
        audio_duration_secs: 1.0,
        expected_duration_secs: 1.0,
    });
}

#[test]
fn determinism_h264_only_mp4() {
    run_determinism_test(&GoldenParams {
        label: "H.264 only MP4 determinism",
        video_codec: VideoCodec::H264,
        audio_codec: None,
        container: ContainerFormat::MP4,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 24,
        audio_duration_secs: 0.0,
        expected_duration_secs: 1.0,
    });
}

#[test]
fn determinism_vp9_opus_webm() {
    if let Err(skip) = require_video_encoder(VideoCodec::VP9) {
        eprintln!("{skip}");
        return;
    }
    require_audio_encoder(AudioCodec::Opus).unwrap();

    run_determinism_test(&GoldenParams {
        label: "VP9+Opus WebM determinism",
        video_codec: VideoCodec::VP9,
        audio_codec: Some(AudioCodec::Opus),
        container: ContainerFormat::WebM,
        width: 320,
        height: 240,
        fps: 24,
        video_frames: 24,
        audio_duration_secs: 1.0,
        expected_duration_secs: 1.0,
    });
}
