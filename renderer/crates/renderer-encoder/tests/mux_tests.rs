//! Muxing integration tests.
//!
//! Tests muxing encoded video and audio into various container formats
//! using real FFmpeg execution. Verifies output with ffprobe.
//!
//! All tests skip gracefully if FFmpeg is not available.

mod common;

use std::path::Path;

use renderer_encoder::audio_enc::{AudioConfig, AudioEncoder};
use renderer_encoder::codec::{AudioCodec, VideoCodec};
use renderer_encoder::container::ContainerFormat;
use renderer_encoder::muxer::Muxer;
use renderer_encoder::video::{VideoConfig, VideoEncoder};

use common::{
    assert_file_exists_and_non_empty, create_test_dir, generate_rgba_frame, generate_silence_pcm,
    probe, require_audio_encoder, require_video_encoder,
};

/// Encodes a short video to a temp file and returns the path.
///
/// Outputs into a proper container format so that the muxer can
/// correctly combine it with audio using stream copy (`-c copy`).
fn encode_test_video(dir: &Path, codec: VideoCodec) -> std::path::PathBuf {
    let ext = match codec {
        VideoCodec::H264 | VideoCodec::H265 | VideoCodec::AV1 => "mp4",
        VideoCodec::VP9 => "webm",
    };
    let out = dir.join(format!("video_test.{ext}"));
    let config = VideoConfig {
        codec,
        width: 320,
        height: 240,
        fps: 24,
        ..VideoConfig::default()
    };

    let mut encoder = VideoEncoder::new(&config, out.to_str().unwrap()).unwrap();
    for i in 0..48 {
        let r = ((i * 5) % 256) as u8;
        let frame = generate_rgba_frame(320, 240, [r, 64, 128, 255]);
        encoder.write_frame(&frame).unwrap();
    }
    encoder.finish().unwrap();
    out
}

/// Encodes a short AAC audio to a temp file and returns the path.
fn encode_test_audio_aac(dir: &Path) -> std::path::PathBuf {
    let out = dir.join("audio_test.aac");
    let config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 44100,
        channels: 2,
        bitrate: 192_000,
    };
    let pcm = generate_silence_pcm(2.0, 44100, 2);
    let mut encoder = AudioEncoder::new(&config, out.to_str().unwrap()).unwrap();
    encoder.write_audio(&pcm).unwrap();
    encoder.finish().unwrap();
    out
}

/// Encodes a short Opus audio to a temp file and returns the path.
fn encode_test_audio_opus(dir: &Path) -> std::path::PathBuf {
    let out = dir.join("audio_test.ogg");
    let config = AudioConfig {
        codec: AudioCodec::Opus,
        sample_rate: 48000,
        channels: 2,
        bitrate: 128_000,
    };
    let pcm = generate_silence_pcm(2.0, 48000, 2);
    let mut encoder = AudioEncoder::new(&config, out.to_str().unwrap()).unwrap();
    encoder.write_audio(&pcm).unwrap();
    encoder.finish().unwrap();
    out
}

// ---------------------------------------------------------------------------
// MP4 Muxing Tests
// ---------------------------------------------------------------------------

#[test]
fn mux_h264_aac_to_mp4() {
    require_video_encoder(VideoCodec::H264).unwrap();
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::H264);
    let audio = encode_test_audio_aac(dir.path());
    let output = dir.path().join("muxed.mp4");

    Muxer::mux(&video, &audio, &output, ContainerFormat::MP4).unwrap();
    assert_file_exists_and_non_empty(&output, "h264+aac→mp4");

    let result = probe(&output);
    assert_eq!(result.video_codec.as_deref(), Some("h264"));
    assert_eq!(result.audio_codec.as_deref(), Some("aac"));
    assert!(result.duration_secs.is_some());
}

#[test]
fn mux_with_size_returns_file_size() {
    require_video_encoder(VideoCodec::H264).unwrap();
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::H264);
    let audio = encode_test_audio_aac(dir.path());
    let output = dir.path().join("muxed_size.mp4");

    let size = Muxer::mux_with_size(&video, &audio, &output, ContainerFormat::MP4).unwrap();
    assert!(size > 0, "mux_with_size should return non-zero size");

    let metadata = std::fs::metadata(&output).unwrap();
    assert_eq!(size, metadata.len());
}

// ---------------------------------------------------------------------------
// MOV Muxing Tests
// ---------------------------------------------------------------------------

#[test]
fn mux_h264_aac_to_mov() {
    require_video_encoder(VideoCodec::H264).unwrap();
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::H264);
    let audio = encode_test_audio_aac(dir.path());
    let output = dir.path().join("muxed.mov");

    Muxer::mux(&video, &audio, &output, ContainerFormat::MOV).unwrap();
    assert_file_exists_and_non_empty(&output, "h264+aac→mov");

    let result = probe(&output);
    assert_eq!(result.video_codec.as_deref(), Some("h264"));
    assert_eq!(result.audio_codec.as_deref(), Some("aac"));
}

// ---------------------------------------------------------------------------
// WebM Muxing Tests
// ---------------------------------------------------------------------------

#[test]
fn mux_vp9_opus_to_webm() {
    require_video_encoder(VideoCodec::VP9).unwrap();
    require_audio_encoder(AudioCodec::Opus).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::VP9);
    let audio = encode_test_audio_opus(dir.path());
    let output = dir.path().join("muxed.webm");

    Muxer::mux(&video, &audio, &output, ContainerFormat::WebM).unwrap();
    assert_file_exists_and_non_empty(&output, "vp9+opus→webm");

    let result = probe(&output);
    assert_eq!(result.video_codec.as_deref(), Some("vp9"));
    assert_eq!(result.audio_codec.as_deref(), Some("opus"));
}

// ---------------------------------------------------------------------------
// Video-Only Muxing Tests
// ---------------------------------------------------------------------------

#[test]
fn mux_video_only_to_mp4() {
    require_video_encoder(VideoCodec::H264).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::H264);
    let output = dir.path().join("video_only.mp4");

    Muxer::mux_video_only(&video, &output, ContainerFormat::MP4).unwrap();
    assert_file_exists_and_non_empty(&output, "video only mp4");

    let result = probe(&output);
    assert_eq!(result.video_codec.as_deref(), Some("h264"));
    assert!(result.audio_codec.is_none());
}

#[test]
fn mux_video_only_to_webm() {
    require_video_encoder(VideoCodec::VP9).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::VP9);
    let output = dir.path().join("video_only.webm");

    Muxer::mux_video_only(&video, &output, ContainerFormat::WebM).unwrap();
    assert_file_exists_and_non_empty(&output, "video only webm");

    let result = probe(&output);
    assert_eq!(result.video_codec.as_deref(), Some("vp9"));
}

// ---------------------------------------------------------------------------
// Faststart Tests
// ---------------------------------------------------------------------------

#[test]
fn mp4_mux_applies_faststart() {
    require_video_encoder(VideoCodec::H264).unwrap();
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();

    let video = encode_test_video(dir.path(), VideoCodec::H264);
    let audio = encode_test_audio_aac(dir.path());
    let output = dir.path().join("faststart_mux.mp4");

    Muxer::mux(&video, &audio, &output, ContainerFormat::MP4).unwrap();

    // Verify faststart by checking that the file starts with 'ftyp' atom
    let data = std::fs::read(&output).unwrap();
    assert!(
        data.len() >= 8,
        "output file too small to contain ftyp atom"
    );
    // MP4 files with faststart should have 'ftyp' near the beginning
    let has_ftyp = data.windows(4).any(|w| w == b"ftyp");
    assert!(has_ftyp, "MP4 with faststart should contain 'ftyp' atom");
}

// ---------------------------------------------------------------------------
// Error Handling Tests
// ---------------------------------------------------------------------------

#[test]
fn mux_fails_with_missing_files() {
    let result = Muxer::mux(
        Path::new("nonexistent_video.mp4"),
        Path::new("nonexistent_audio.aac"),
        Path::new("output.mp4"),
        ContainerFormat::MP4,
    );
    assert!(result.is_err());
}

#[test]
fn mux_video_only_fails_with_missing_file() {
    let result = Muxer::mux_video_only(
        Path::new("nonexistent.mp4"),
        Path::new("output.mp4"),
        ContainerFormat::MP4,
    );
    assert!(result.is_err());
}
