//! End-to-end video encoding integration tests.
//!
//! Tests encoding of synthetic RGBA frames into various video codecs
//! using real FFmpeg execution. Verifies output with ffprobe.
//!
//! All tests skip gracefully if FFmpeg or the required encoder
//! is not available on the system.

mod common;

use renderer_encoder::codec::VideoCodec;
use renderer_encoder::validation::OutputExpectation;
use renderer_encoder::video::{encode_video, VideoConfig};

use common::{
    assert_file_exists_and_non_empty, assert_metadata_matches, create_test_dir,
    generate_gradient_frame, generate_varying_frames, probe, require_video_encoder,
};

// ---------------------------------------------------------------------------
// H.264 Tests
// ---------------------------------------------------------------------------

#[test]
fn h264_encode_single_frame() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("single_frame.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frame = generate_gradient_frame(320, 240);
    let frames = vec![frame];

    let count = encode_video(frames, &out, &config).unwrap();
    assert_eq!(count, 1);
    assert_file_exists_and_non_empty(&out, "h264 single frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::H264,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 0.042, // 1 frame at 24fps ≈ 0.042s
    };
    assert_metadata_matches(&result, &expected, "h264 single frame");
}

#[test]
fn h264_encode_multiple_frames() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("multi_frame.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frames = generate_varying_frames(320, 240, 48); // 2 seconds at 24fps

    let count = encode_video(frames, &out, &config).unwrap();
    assert_eq!(count, 48);
    assert_file_exists_and_non_empty(&out, "h264 multi frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::H264,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 2.0,
    };
    assert_metadata_matches(&result, &expected, "h264 multi frame");
}

#[test]
fn h264_encode_720p() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("720p.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 1280,
        height: 720,
        fps: 30,
        ..VideoConfig::default()
    };
    let frames = generate_varying_frames(1280, 720, 30); // 1 second at 30fps

    let count = encode_video(frames, &out, &config).unwrap();
    assert_eq!(count, 30);
    assert_file_exists_and_non_empty(&out, "h264 720p");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::H264,
        width: 1280,
        height: 720,
        audio_codec: None,
        duration_secs: 1.0,
    };
    assert_metadata_matches(&result, &expected, "h264 720p");
}

#[test]
fn h264_encode_with_movflags() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("faststart.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 320,
        height: 240,
        fps: 24,
        movflags: true,
        ..VideoConfig::default()
    };
    let frames = generate_varying_frames(320, 240, 24);

    encode_video(frames, &out, &config).unwrap();
    assert_file_exists_and_non_empty(&out, "h264 faststart");
}

// ---------------------------------------------------------------------------
// H.265 Tests
// ---------------------------------------------------------------------------

#[test]
fn h265_encode_single_frame() {
    require_video_encoder(VideoCodec::H265).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("h265_single.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H265,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frame = generate_gradient_frame(320, 240);

    let count = encode_video(vec![frame], &out, &config).unwrap();
    assert_eq!(count, 1);
    assert_file_exists_and_non_empty(&out, "h265 single frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::H265,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 0.042,
    };
    assert_metadata_matches(&result, &expected, "h265 single frame");
}

#[test]
fn h265_encode_multiple_frames() {
    require_video_encoder(VideoCodec::H265).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("h265_multi.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H265,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frames = generate_varying_frames(320, 240, 48); // 2 seconds

    let count = encode_video(frames, &out, &config).unwrap();
    assert_eq!(count, 48);
    assert_file_exists_and_non_empty(&out, "h265 multi frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::H265,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 2.0,
    };
    assert_metadata_matches(&result, &expected, "h265 multi frame");
}

// ---------------------------------------------------------------------------
// VP9 Tests
// ---------------------------------------------------------------------------

#[test]
fn vp9_encode_single_frame() {
    require_video_encoder(VideoCodec::VP9).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("vp9_single.webm");

    let config = VideoConfig {
        codec: VideoCodec::VP9,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frame = generate_gradient_frame(320, 240);

    let count = encode_video(vec![frame], &out, &config).unwrap();
    assert_eq!(count, 1);
    assert_file_exists_and_non_empty(&out, "vp9 single frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::VP9,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 0.042,
    };
    assert_metadata_matches(&result, &expected, "vp9 single frame");
}

#[test]
fn vp9_encode_multiple_frames() {
    require_video_encoder(VideoCodec::VP9).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("vp9_multi.webm");

    let config = VideoConfig {
        codec: VideoCodec::VP9,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frames = generate_varying_frames(320, 240, 48);

    let count = encode_video(frames, &out, &config).unwrap();
    assert_eq!(count, 48);
    assert_file_exists_and_non_empty(&out, "vp9 multi frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::VP9,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 2.0,
    };
    assert_metadata_matches(&result, &expected, "vp9 multi frame");
}

// ---------------------------------------------------------------------------
// AV1 Tests
// ---------------------------------------------------------------------------

#[test]
fn av1_encode_single_frame() {
    if let Err(skip) = require_video_encoder(VideoCodec::AV1) {
        eprintln!("{skip}");
        return;
    }
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("av1_single.mp4");

    let config = VideoConfig {
        codec: VideoCodec::AV1,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frame = generate_gradient_frame(320, 240);

    let count = encode_video(vec![frame], &out, &config).unwrap();
    assert_eq!(count, 1);
    assert_file_exists_and_non_empty(&out, "av1 single frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::AV1,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 0.042,
    };
    assert_metadata_matches(&result, &expected, "av1 single frame");
}

#[test]
fn av1_encode_multiple_frames() {
    if let Err(skip) = require_video_encoder(VideoCodec::AV1) {
        eprintln!("{skip}");
        return;
    }
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("av1_multi.mp4");

    let config = VideoConfig {
        codec: VideoCodec::AV1,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };
    let frames = generate_varying_frames(320, 240, 48);

    let count = encode_video(frames, &out, &config).unwrap();
    assert_eq!(count, 48);
    assert_file_exists_and_non_empty(&out, "av1 multi frame");

    let result = probe(&out);
    let expected = OutputExpectation {
        video_codec: VideoCodec::AV1,
        width: 320,
        height: 240,
        audio_codec: None,
        duration_secs: 2.0,
    };
    assert_metadata_matches(&result, &expected, "av1 multi frame");
}

// ---------------------------------------------------------------------------
// Streaming Encoder Tests (VideoEncoder API)
// ---------------------------------------------------------------------------

#[test]
fn h264_streaming_encoder() {
    use renderer_encoder::video::{VideoConfig, VideoEncoder};
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("streaming.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 160,
        height: 120,
        fps: 24,
        ..VideoConfig::default()
    };

    let mut encoder = VideoEncoder::new(&config, out.to_str().unwrap()).unwrap();

    for i in 0..24 {
        let r = ((i * 11) % 256) as u8;
        let frame = common::generate_rgba_frame(160, 120, [r, 128, 64, 255]);
        encoder.write_frame(&frame).unwrap();
    }

    let count = encoder.finish().unwrap();
    assert_eq!(count, 24);
    assert_file_exists_and_non_empty(&out, "h264 streaming");

    let result = probe(&out);
    assert_eq!(result.video_codec.as_deref(), Some("h264"));
    assert_eq!(result.dimensions, Some((160, 120)));
}

#[test]
fn h264_streaming_encoder_write_frames() {
    use renderer_encoder::video::{VideoConfig, VideoEncoder};
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("streaming_batch.mp4");

    let config = VideoConfig {
        codec: VideoCodec::H264,
        width: 160,
        height: 120,
        fps: 30,
        ..VideoConfig::default()
    };

    let mut encoder = VideoEncoder::new(&config, out.to_str().unwrap()).unwrap();
    let frames = common::generate_varying_frames(160, 120, 30);
    let count = encoder.write_frames(frames).unwrap();
    assert_eq!(count, 30);

    let total = encoder.finish().unwrap();
    assert_eq!(total, 30);
    assert_file_exists_and_non_empty(&out, "h264 streaming batch");
}

// ---------------------------------------------------------------------------
// Error Handling Tests
// ---------------------------------------------------------------------------

#[test]
fn encode_video_empty_frames_produces_empty_or_fails() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("empty.mp4");

    let config = VideoConfig::default();
    let result = encode_video(vec![], &out, &config);

    // Empty frames may fail (FFmpeg error) or succeed with 0 frames
    // Empty frames may fail (FFmpeg error) or succeed with 0 frames
    if let Ok(count) = result {
        assert_eq!(count, 0);
    }
}

#[test]
fn encode_video_wrong_frame_size_fails() {
    use renderer_encoder::video::{VideoConfig, VideoEncoder};
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("wrong_size.mp4");

    let config = VideoConfig {
        width: 320,
        height: 240,
        ..VideoConfig::default()
    };

    let mut encoder = VideoEncoder::new(&config, out.to_str().unwrap()).unwrap();
    let wrong_frame = vec![0u8; 100]; // Wrong size
    let result = encoder.write_frame(&wrong_frame);
    assert!(result.is_err());
}
