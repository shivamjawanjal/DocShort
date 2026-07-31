//! Full pipeline integration tests.
//!
//! Exercises the complete renderer-encoder pipeline:
//! VideoEncoder → AudioEncoder → Muxer → Validation
//!
//! Uses real FFmpeg only — no mocks.
//! All tests skip gracefully if FFmpeg is not available.

mod common;

use std::path::Path;

use renderer_encoder::audio_enc::{AudioConfig, AudioEncoder};
use renderer_encoder::codec::{AudioCodec, VideoCodec};
use renderer_encoder::config::{AudioEncodeConfig, VideoEncodeConfig};
use renderer_encoder::container::ContainerFormat;
use renderer_encoder::ffmpeg::probe_file;
use renderer_encoder::muxer::Muxer;
use renderer_encoder::validation::{validate_encoding_params, OutputExpectation};
use renderer_encoder::video::{VideoConfig, VideoEncoder};

use common::{
    assert_file_exists_and_non_empty, assert_metadata_matches, create_test_dir,
    generate_rgba_frame, generate_silence_pcm, probe, require_audio_encoder, require_video_encoder,
};

// ---------------------------------------------------------------------------
// Full Pipeline: H.264 + AAC → MP4
// ---------------------------------------------------------------------------

#[test]
fn pipeline_h264_aac_mp4_full() {
    require_video_encoder(VideoCodec::H264).unwrap();
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();

    // Step 1: Validate encoding parameters
    let video_enc_config = VideoEncodeConfig {
        width: 320,
        height: 240,
        fps: 24,
        crf: 23,
        preset: "medium".into(),
        pixel_format: "rgba".into(),
    };
    let audio_enc_config = AudioEncodeConfig {
        sample_rate: 44100,
        channels: 2,
        bitrate: 192_000,
    };
    validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::H264,
        Some(AudioCodec::AAC),
        ContainerFormat::MP4,
    )
    .unwrap();

    // Step 2: Encode video
    let video_path = dir.path().join("pipeline_video.mp4");
    let video_config = VideoConfig {
        codec: VideoCodec::H264,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let mut encoder = VideoEncoder::new(&video_config, video_path.to_str().unwrap()).unwrap();
    for i in 0..48 {
        let r = ((i * 7) % 256) as u8;
        let frame = generate_rgba_frame(320, 240, [r, 100, 200, 255]);
        encoder.write_frame(&frame).unwrap();
    }
    let video_frames = encoder.finish().unwrap();
    assert_eq!(video_frames, 48);
    assert_file_exists_and_non_empty(&video_path, "pipeline video");

    // Step 3: Encode audio
    let audio_path = dir.path().join("pipeline_audio.aac");
    let audio_config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 44100,
        channels: 2,
        bitrate: 192_000,
    };
    let pcm = generate_silence_pcm(2.0, 44100, 2);
    let mut audio_encoder = AudioEncoder::new(&audio_config, audio_path.to_str().unwrap()).unwrap();
    audio_encoder.write_audio(&pcm).unwrap();
    let audio_bytes = audio_encoder.finish().unwrap();
    assert!(audio_bytes > 0);
    assert_file_exists_and_non_empty(&audio_path, "pipeline audio");

    // Step 4: Mux
    let output = dir.path().join("pipeline_output.mp4");
    Muxer::mux(&video_path, &audio_path, &output, ContainerFormat::MP4).unwrap();
    assert_file_exists_and_non_empty(&output, "pipeline output");

    // Step 5: Validate output
    let result = probe(&output);
    let expected = OutputExpectation {
        video_codec: VideoCodec::H264,
        width: 320,
        height: 240,
        audio_codec: Some(AudioCodec::AAC),
        duration_secs: 2.0,
    };
    assert_metadata_matches(&result, &expected, "pipeline h264+aac→mp4");
}

// ---------------------------------------------------------------------------
// Full Pipeline: VP9 + Opus → WebM
// ---------------------------------------------------------------------------

#[test]
fn pipeline_vp9_opus_webm_full() {
    if let Err(skip) = require_video_encoder(VideoCodec::VP9) {
        eprintln!("{skip}");
        return;
    }
    require_audio_encoder(AudioCodec::Opus).unwrap();
    let dir = create_test_dir().unwrap();

    // Step 1: Validate
    let video_enc_config = VideoEncodeConfig {
        width: 320,
        height: 240,
        fps: 24,
        crf: 31,
        preset: "medium".into(),
        pixel_format: "rgba".into(),
    };
    let audio_enc_config = AudioEncodeConfig {
        sample_rate: 48000,
        channels: 2,
        bitrate: 128_000,
    };
    validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::VP9,
        Some(AudioCodec::Opus),
        ContainerFormat::WebM,
    )
    .unwrap();

    // Step 2: Encode video
    let video_path = dir.path().join("pipeline_video.webm");
    let video_config = VideoConfig {
        codec: VideoCodec::VP9,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let mut encoder = VideoEncoder::new(&video_config, video_path.to_str().unwrap()).unwrap();
    for i in 0..24 {
        let g = ((i * 11) % 256) as u8;
        let frame = generate_rgba_frame(320, 240, [50, g, 150, 255]);
        encoder.write_frame(&frame).unwrap();
    }
    encoder.finish().unwrap();
    assert_file_exists_and_non_empty(&video_path, "pipeline vp9 video");

    // Step 3: Encode audio
    let audio_path = dir.path().join("pipeline_audio.ogg");
    let audio_config = AudioConfig {
        codec: AudioCodec::Opus,
        sample_rate: 48000,
        channels: 2,
        bitrate: 128_000,
    };
    let pcm = generate_silence_pcm(1.0, 48000, 2);
    let mut audio_encoder = AudioEncoder::new(&audio_config, audio_path.to_str().unwrap()).unwrap();
    audio_encoder.write_audio(&pcm).unwrap();
    audio_encoder.finish().unwrap();
    assert_file_exists_and_non_empty(&audio_path, "pipeline opus audio");

    // Step 4: Mux
    let output = dir.path().join("pipeline_output.webm");
    Muxer::mux(&video_path, &audio_path, &output, ContainerFormat::WebM).unwrap();
    assert_file_exists_and_non_empty(&output, "pipeline webm output");

    // Step 5: Validate
    let result = probe(&output);
    let expected = OutputExpectation {
        video_codec: VideoCodec::VP9,
        width: 320,
        height: 240,
        audio_codec: Some(AudioCodec::Opus),
        duration_secs: 1.0,
    };
    assert_metadata_matches(&result, &expected, "pipeline vp9+opus→webm");
}

// ---------------------------------------------------------------------------
// Full Pipeline: H.264 only → MP4 (no audio)
// ---------------------------------------------------------------------------

#[test]
fn pipeline_h264_only_mp4() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();

    // Step 1: Validate (no audio)
    let video_enc_config = VideoEncodeConfig {
        width: 160,
        height: 120,
        fps: 30,
        crf: 28,
        preset: "fast".into(),
        pixel_format: "rgba".into(),
    };
    let audio_enc_config = AudioEncodeConfig::default();
    validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::H264,
        None,
        ContainerFormat::MP4,
    )
    .unwrap();

    // Step 2: Encode video
    let video_path = dir.path().join("pipeline_video_only.mp4");
    let video_config = VideoConfig {
        codec: VideoCodec::H264,
        width: 160,
        height: 120,
        fps: 30,
        crf: 28,
        preset: "fast".into(),
        ..VideoConfig::default()
    };
    let mut encoder = VideoEncoder::new(&video_config, video_path.to_str().unwrap()).unwrap();
    for i in 0..30 {
        let b = ((i * 9) % 256) as u8;
        let frame = generate_rgba_frame(160, 120, [200, 200, b, 255]);
        encoder.write_frame(&frame).unwrap();
    }
    encoder.finish().unwrap();
    assert_file_exists_and_non_empty(&video_path, "pipeline video only");

    // Step 3: Mux (video only)
    let output = dir.path().join("pipeline_video_only_out.mp4");
    Muxer::mux_video_only(&video_path, &output, ContainerFormat::MP4).unwrap();
    assert_file_exists_and_non_empty(&output, "pipeline video only output");

    // Step 4: Validate
    let result = probe(&output);
    assert_eq!(result.video_codec.as_deref(), Some("h264"));
    assert_eq!(result.dimensions, Some((160, 120)));
    assert!(result.audio_codec.is_none());
}

// ---------------------------------------------------------------------------
// Validation Integration Tests
// ---------------------------------------------------------------------------

#[test]
fn validate_and_encode_rejects_invalid_params() {
    let video_enc_config = VideoEncodeConfig {
        width: 0, // Invalid
        height: 240,
        fps: 24,
        crf: 23,
        preset: "medium".into(),
        pixel_format: "rgba".into(),
    };
    let audio_enc_config = AudioEncodeConfig::default();

    let result = validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::H264,
        Some(AudioCodec::AAC),
        ContainerFormat::MP4,
    );
    assert!(result.is_err());
}

#[test]
fn validate_and_encode_rejects_odd_dimensions_for_h264() {
    let video_enc_config = VideoEncodeConfig {
        width: 321, // Odd
        height: 240,
        fps: 24,
        crf: 23,
        preset: "medium".into(),
        pixel_format: "rgba".into(),
    };
    let audio_enc_config = AudioEncodeConfig::default();

    let result = validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::H264,
        Some(AudioCodec::AAC),
        ContainerFormat::MP4,
    );
    assert!(result.is_err());
}

#[test]
fn validate_and_encode_rejects_opus_in_mp4() {
    let video_enc_config = VideoEncodeConfig::default();
    let audio_enc_config = AudioEncodeConfig::default();

    let result = validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::H264,
        Some(AudioCodec::Opus),
        ContainerFormat::MP4,
    );
    assert!(result.is_err());
}

#[test]
fn validate_and_encode_rejects_aac_in_webm() {
    let video_enc_config = VideoEncodeConfig::default();
    let audio_enc_config = AudioEncodeConfig::default();

    let result = validate_encoding_params(
        &video_enc_config,
        &audio_enc_config,
        VideoCodec::VP9,
        Some(AudioCodec::AAC),
        ContainerFormat::WebM,
    );
    assert!(result.is_err());
}

#[test]
fn validate_accepts_all_valid_combinations() {
    let combos: &[(VideoCodec, Option<AudioCodec>, ContainerFormat)] = &[
        (
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        ),
        (
            VideoCodec::H265,
            Some(AudioCodec::AAC),
            ContainerFormat::MP4,
        ),
        (VideoCodec::AV1, Some(AudioCodec::AAC), ContainerFormat::MP4),
        (
            VideoCodec::H264,
            Some(AudioCodec::AAC),
            ContainerFormat::MOV,
        ),
        (
            VideoCodec::H265,
            Some(AudioCodec::AAC),
            ContainerFormat::MOV,
        ),
        (
            VideoCodec::VP9,
            Some(AudioCodec::Opus),
            ContainerFormat::WebM,
        ),
        (
            VideoCodec::AV1,
            Some(AudioCodec::Opus),
            ContainerFormat::WebM,
        ),
        (VideoCodec::H264, None, ContainerFormat::MP4),
        (VideoCodec::VP9, None, ContainerFormat::WebM),
    ];

    for &(vc, ac, container) in combos {
        let video_enc_config = VideoEncodeConfig::default_for(vc);
        let audio_enc_config = ac.map(|_| AudioEncodeConfig::default()).unwrap_or_default();

        let result =
            validate_encoding_params(&video_enc_config, &audio_enc_config, vc, ac, container);
        assert!(
            result.is_ok(),
            "Expected valid: {:?} + {:?} in {:?}, got error: {:?}",
            vc,
            ac,
            container,
            result.err()
        );
    }
}

// ---------------------------------------------------------------------------
// Probe Integration Tests
// ---------------------------------------------------------------------------

#[test]
fn probe_h264_output() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("probe_test.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 640,
        height: 480,
        fps: 24,
        ..VideoConfig::default()
    };
    let frames = common::generate_varying_frames(640, 480, 24);
    renderer_encoder::video::encode_video(frames, &out, &config).unwrap();

    let result = probe_file(&out).unwrap();
    assert_eq!(result.video_codec.as_deref(), Some("h264"));
    assert_eq!(result.dimensions, Some((640, 480)));
    assert!(result.audio_codec.is_none());
    assert!(result.file_size.is_some());
    assert!(result.file_size.unwrap() > 0);
    let dur = result.duration_secs.unwrap();
    assert!(
        (dur - 1.0).abs() < 0.1,
        "Expected ~1.0s duration, got {dur}"
    );
}

#[test]
fn probe_nonexistent_file_fails() {
    let result = probe_file(Path::new("nonexistent_file_for_probe_test.mp4"));
    assert!(result.is_err());
}
